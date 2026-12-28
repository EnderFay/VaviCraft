"""GigaChat REST adapter. Credentials and OAuth tokens never leave the backend."""
import asyncio
import ssl
import time
from uuid import uuid4
from urllib.parse import urlsplit

import httpx
from app.config import settings
from app.services.provider_error import ProviderError
from app.services.project_format import PROJECT_SCHEMA
from app.services.token_usage import normalize_usage, publish_usage


class GigaChatService:
    def __init__(self):
        self._token = None
        self._expires_at = 0
        self._identity = None
        self._token_lock = asyncio.Lock()

    def _client(self):
        # Keep verification enabled; add a user-supplied CA to the default trust store.
        context = ssl.create_default_context()
        if settings.GIGACHAT_CA_BUNDLE_FILE:
            try:
                context.load_verify_locations(cafile=settings.GIGACHAT_CA_BUNDLE_FILE)
            except (OSError, ssl.SSLError) as error:
                raise ProviderError('configuration', 'Не удалось прочитать сертификат GigaChat. Проверьте GIGACHAT_CA_BUNDLE_FILE.') from error
        return httpx.AsyncClient(verify=context, timeout=httpx.Timeout(settings.AI_TIMEOUT, connect=10), trust_env=False)

    def _credentials(self):
        credentials = settings.GIGACHAT_CREDENTIALS.get_secret_value().strip()
        if not credentials:
            raise ProviderError('configuration', 'GigaChat не настроен. Добавьте GIGACHAT_CREDENTIALS в backend/.env и перезапустите backend.')
        for url in (settings.GIGACHAT_AUTH_URL, settings.GIGACHAT_BASE_URL):
            if urlsplit(url).scheme != 'https' or urlsplit(url).username or urlsplit(url).password:
                raise ProviderError('configuration', 'Адреса GigaChat должны использовать HTTPS без логина и пароля в URL.')
        return credentials

    async def _access_token(self, client):
        credentials = self._credentials()
        identity = (credentials, settings.GIGACHAT_SCOPE, settings.GIGACHAT_AUTH_URL, settings.GIGACHAT_BASE_URL)
        async with self._token_lock:
            if identity == self._identity and self._token and self._expires_at > time.time() + 30:
                return self._token
            response = await client.post(settings.GIGACHAT_AUTH_URL, headers={
                'Authorization': f'Basic {credentials}', 'RqUID': str(uuid4()), 'Accept': 'application/json',
            }, data={'scope': settings.GIGACHAT_SCOPE})
            self._raise_status(response)
            body = response.json()
            token = body.get('access_token')
            expires_at = float(body.get('expires_at', 0))
            # GigaChat normally returns milliseconds; also accept epoch seconds.
            if expires_at > 100_000_000_000:
                expires_at /= 1000
            if not isinstance(token, str) or not token or expires_at <= time.time():
                raise ProviderError('response', 'GigaChat вернул некорректный токен доступа.')
            self._token, self._expires_at, self._identity = token, expires_at, identity
            return token

    @staticmethod
    def _raise_status(response):
        if response.is_success:
            return
        code = response.status_code
        if code in (401, 403):
            raise ProviderError('authorization', 'GigaChat отклонил авторизацию. Проверьте ключ, GIGACHAT_SCOPE и доступ к API.')
        if code == 402:
            raise ProviderError('balance', 'GigaChat: недостаточно токенов. Проверьте баланс в личном кабинете провайдера.')
        if code == 429:
            raise ProviderError('limit', 'GigaChat: превышен лимит запросов или токенов. Проверьте лимиты и баланс провайдера.')
        if code in (400, 404, 413, 422):
            raise ProviderError('request', 'GigaChat отклонил запрос. Проверьте доступность модели и размер контекста.')
        raise ProviderError('unavailable', 'GigaChat временно недоступен. Повторите запрос позже.')

    async def _request(self, method, path, payload=None):
        self._credentials()
        try:
            async with self._client() as client:
                token = await self._access_token(client)
                for attempt in range(2):
                    response = await client.request(method, settings.GIGACHAT_BASE_URL.rstrip('/') + path,
                                                    headers={'Authorization': f'Bearer {token}', 'Accept': 'application/json'},
                                                    **({'json': payload} if payload is not None else {}))
                    if response.status_code == 401 and attempt == 0:
                        # Retry only an unauthorized request, never a paid generation after a timeout.
                        if self._token == token:
                            self._token = None
                        token = await self._access_token(client)
                        continue
                    self._raise_status(response)
                    data = response.json()
                    if not isinstance(data, dict):
                        raise ValueError('Invalid response object')
                    return data
        except httpx.TimeoutException as error:
            raise ProviderError('timeout', 'GigaChat не ответил вовремя. Повторный запрос не отправлялся; проверьте результат и расход в личном кабинете.') from error
        except httpx.ConnectError as error:
            raise ProviderError('connection', 'Не удалось подключиться к GigaChat. Проверьте сеть и доверенные сертификаты; при необходимости задайте GIGACHAT_CA_BUNDLE_FILE.') from error
        except httpx.HTTPError as error:
            raise ProviderError('connection', 'Ошибка соединения с GigaChat. Проверьте сеть и настройки API.') from error
        except (ValueError, TypeError, KeyError) as error:
            raise ProviderError('response', 'GigaChat вернул некорректный ответ API.') from error

    async def list_models(self):
        if settings.DEMO_MODE:
            return {'provider': 'gigachat', 'models': [settings.GIGACHAT_MODEL], 'default_model': settings.GIGACHAT_MODEL, 'is_demo': True}
        data = await self._request('GET', '/models')
        try:
            names = sorted({item['id'] for item in data['data']
                            if isinstance(item.get('id'), str) and item['id'].startswith('GigaChat')})
        except (KeyError, TypeError, AttributeError) as error:
            raise ProviderError('response', 'GigaChat вернул некорректный список моделей.') from error
        return {'provider': 'gigachat', 'models': names, 'default_model': settings.GIGACHAT_MODEL, 'is_demo': False}

    async def generate(self, messages, model, on_usage=None, *, schema=PROJECT_SCHEMA, max_tokens=4096):
        payload = {'model': model, 'messages': messages, 'temperature': 0.1, 'max_tokens': max_tokens, 'stream': False}
        if schema is not None:
            payload['response_format'] = {'type': 'json_schema', 'schema': schema, 'strict': True}
        body = await self._request('POST', '/chat/completions', payload)
        await publish_usage(on_usage,normalize_usage(body,'gigachat'))
        try:
            choice = body['choices'][0]
            reason = choice.get('finish_reason')
            if reason == 'length':
                raise ValueError('GigaChat не завершил ответ в пределах лимита. Попробуйте сократить запрос.')
            if reason in ('black_list', 'content_filter'):
                raise ValueError('GigaChat отказался выполнять запрос. Измените описание сайта.')
            content = choice['message']['content']
        except (KeyError, IndexError, TypeError) as error:
            raise ProviderError('response', 'GigaChat вернул ответ без текста.') from error
        if not isinstance(content, str) or not content.strip():
            raise ValueError('GigaChat вернул пустой ответ. Повторите запрос.')
        return content


gigachat_service = GigaChatService()
