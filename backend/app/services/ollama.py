import httpx
from app.services.provider_error import ProviderError
from app.config import settings

async def list_models():
    if settings.DEMO_MODE:
        return {'provider': 'ollama', 'models': [settings.AI_MODEL], 'default_model': settings.AI_MODEL, 'is_demo': True}
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            response = await client.get(settings.ollama_url + '/api/tags')
            response.raise_for_status()
            names = sorted({item['name'] for item in response.json()['models'] if isinstance(item.get('name'), str)})
        return {'provider': 'ollama', 'models': names, 'default_model': settings.AI_MODEL, 'is_demo': False}
    except httpx.TimeoutException as error:
        raise ProviderError('timeout', 'Ollama не успела вернуть список моделей. Проверьте, запущена ли она, и обновите список.') from error
    except httpx.HTTPError as error:
        raise ProviderError('connection', 'Ollama недоступна. Запустите Ollama и проверьте OLLAMA_URL в .env.') from error
    except (ValueError, KeyError, TypeError) as error:
        raise ProviderError('response', 'Ollama вернула некорректный список моделей. Проверьте OLLAMA_URL и версию Ollama.') from error


async def supports_vision(model: str) -> bool:
    if settings.DEMO_MODE:
        return model == settings.AI_MODEL
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            response = await client.post(settings.ollama_url + '/api/show', json={'model': model})
            if response.status_code == 404:
                return False
            response.raise_for_status()
            details = response.json()
        capabilities = details.get('capabilities') if isinstance(details, dict) else None
        return isinstance(capabilities, list) and 'vision' in capabilities
    except (httpx.HTTPError, ValueError) as error:
        raise ProviderError('connection', 'Не удалось проверить поддержку изображений в Ollama.') from error
