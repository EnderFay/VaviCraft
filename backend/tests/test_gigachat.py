import asyncio
import json
import ssl
import time
import unittest
from unittest.mock import AsyncMock, patch
from uuid import UUID

import httpx
from pydantic import SecretStr
from app.config import settings
from app.services.ai_engine import AIEngine
from app.services.gigachat import GigaChatService

KEY = 'test-authorization-key'


class GigaChatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for name, value in {
            'GIGACHAT_CREDENTIALS': SecretStr(KEY), 'GIGACHAT_SCOPE': 'GIGACHAT_API_PERS',
            'GIGACHAT_BASE_URL': 'https://api.giga.chat/v1',
            'GIGACHAT_AUTH_URL': 'https://ngw.devices.sberbank.ru:9443/api/v2/oauth',
            'GIGACHAT_MODEL': 'GigaChat', 'GIGACHAT_CA_BUNDLE_FILE': None, 'DEMO_MODE': False,
        }.items():
            handle = patch.object(settings, name, value)
            handle.start(); self.addCleanup(handle.stop)
        self.service = GigaChatService()
        self.requests = []

    def transport(self, handler):
        async def send(request):
            self.requests.append(request)
            return handler(request)
        transport = httpx.MockTransport(send)
        self.service._client = lambda: httpx.AsyncClient(transport=transport, trust_env=False)

    def oauth(self):
        return httpx.Response(200, json={'access_token': 'test-token', 'expires_at': (time.time() + 1800) * 1000})

    async def test_oauth_headers_models_and_cached_token(self):
        def handler(request):
            if request.url.path == '/api/v2/oauth':
                self.assertEqual(request.headers['Authorization'], 'Basic ' + KEY)
                self.assertEqual(UUID(request.headers['RqUID']).version, 4)
                self.assertEqual(request.content.decode(), 'scope=GIGACHAT_API_PERS')
                return self.oauth()
            self.assertEqual(request.headers['Authorization'], 'Bearer test-token')
            self.assertEqual(request.url.path, '/v1/models')
            return httpx.Response(200, json={'data': [{'id': 'GigaChat'}, {'id': 'GigaChat-2-Max'}, {'id': 'Embeddings'}]})
        self.transport(handler)
        result = await self.service.list_models()
        self.assertEqual(result['models'], ['GigaChat', 'GigaChat-2-Max'])
        await self.service.list_models()
        self.assertEqual(sum(r.url.path == '/api/v2/oauth' for r in self.requests), 1)

    async def test_concurrent_model_requests_reuse_token(self):
        self.transport(lambda request: self.oauth() if request.url.path == '/api/v2/oauth' else httpx.Response(200, json={'data': []}))
        await asyncio.gather(*(self.service.list_models() for _ in range(4)))
        self.assertEqual(sum(r.url.path == '/api/v2/oauth' for r in self.requests), 1)

    async def test_token_refresh_on_expiry_and_401(self):
        unauthorized = True
        def handler(request):
            nonlocal unauthorized
            if request.url.path == '/api/v2/oauth':
                return self.oauth()
            if unauthorized:
                unauthorized = False
                return httpx.Response(401, json={})
            return httpx.Response(200, json={'data': []})
        self.transport(handler)
        await self.service.list_models()
        self.assertEqual(sum(r.url.path == '/api/v2/oauth' for r in self.requests), 2)
        self.service._expires_at = 0
        await self.service.list_models()
        self.assertEqual(sum(r.url.path == '/api/v2/oauth' for r in self.requests), 3)

    async def test_generates_with_selected_model_and_history(self):
        messages = [{'role': 'user', 'content': 'previous'}, {'role': 'assistant', 'content': 'old files'}, {'role': 'user', 'content': 'Make green'}]
        output = json.dumps({'project_name': 'Website', 'files': {'index.html': '<html></html>'}})
        def handler(request):
            if request.url.path == '/api/v2/oauth':
                return self.oauth()
            self.assertEqual(request.url.path, '/v1/chat/completions')
            body = json.loads(request.content)
            self.assertEqual(body['messages'], messages)
            self.assertEqual(body['model'], 'GigaChat-2-Max')
            self.assertFalse(body['stream'])
            self.assertEqual(body['response_format']['type'], 'json_schema')
            self.assertTrue(body['response_format']['strict'])
            schema = body['response_format']['schema']
            self.assertEqual(set(schema['required']), {'project_name', 'files'})
            self.assertIn('index.html', schema['properties']['files']['required'])
            self.assertEqual(schema['properties']['files']['additionalProperties'], {'type':'string'})
            return httpx.Response(200, json={'choices': [{'message': {'content': output}, 'finish_reason': 'stop'}]})
        self.transport(handler)
        self.assertEqual(await self.service.generate(messages, 'GigaChat-2-Max'), output)

    async def test_lite_request_requires_the_same_website_schema(self):
        output = '{"project_name":"Test","files":{"index.html":"<!doctype html><html><body>ok</body></html>"}}'
        with patch.object(self.service, '_request', new=AsyncMock(return_value={'choices':[{'message':{'content':output},'finish_reason':'stop'}]})) as request:
            result = await self.service.generate([{'role':'user','content':'Create a site'}], 'GigaChat-2')
            payload = request.call_args.args[2]
            self.assertEqual(payload['model'], 'GigaChat-2')
            self.assertTrue(payload['response_format']['strict'])
            self.assertEqual(AIEngine.parse_response(result).files['index.html'], json.loads(output)['files']['index.html'])

    async def test_missing_credentials_does_not_send_request(self):
        self.transport(lambda request: self.fail('No request should be sent'))
        with patch.object(settings, 'GIGACHAT_CREDENTIALS', SecretStr('')):
            with self.assertRaisesRegex(RuntimeError, 'GIGACHAT_CREDENTIALS'):
                await self.service.list_models()
        self.assertEqual(self.requests, [])

    async def test_api_errors_are_sanitized_and_do_not_repeat_paid_request(self):
        for status in (402, 403, 429, 500):
            with self.subTest(status=status):
                self.requests.clear()
                self.transport(lambda request: self.oauth() if request.url.path == '/api/v2/oauth' else httpx.Response(status, json={'message': 'private response ' + KEY}))
                with self.assertRaises(RuntimeError) as caught:
                    await self.service.generate([{'role': 'user', 'content': 'test'}], 'GigaChat')
                self.assertNotIn(KEY, str(caught.exception))
                self.assertEqual(sum(r.url.path == '/v1/chat/completions' for r in self.requests), 1)

    async def test_authentication_failure_is_bounded(self):
        self.transport(lambda request: self.oauth() if request.url.path == '/api/v2/oauth' else httpx.Response(401))
        with self.assertRaisesRegex(RuntimeError, 'авторизацию'):
            await self.service.list_models()
        self.assertEqual(len(self.requests), 4)

    async def test_timeout_does_not_repeat_generation(self):
        def handler(request):
            if request.url.path == '/api/v2/oauth':
                return self.oauth()
            raise httpx.ReadTimeout('test timeout')
        self.transport(handler)
        with self.assertRaisesRegex(RuntimeError, 'Повторный запрос не отправлялся'):
            await self.service.generate([], 'GigaChat')
        self.assertEqual(sum(r.url.path == '/v1/chat/completions' for r in self.requests), 1)

    async def test_truncated_and_filtered_generation_is_not_saved_as_html(self):
        for reason in ('length', 'black_list', 'content_filter'):
            with self.subTest(reason=reason), patch.object(self.service, '_request', new=AsyncMock(return_value={'choices':[{'finish_reason': reason, 'message': {'content': '<html>incomplete'}}]})):
                with self.assertRaises(ValueError):
                    await self.service.generate([], 'GigaChat')

    async def test_engine_routes_gigachat_without_calling_ollama(self):
        output = '{"project_name":"Test","files":{"index.html":"<html></html>"}}'
        with patch('app.services.ai_engine.gigachat_service.generate', new=AsyncMock(return_value=output)) as generate, \
             patch('app.services.ai_engine.httpx.AsyncClient.post', new=AsyncMock()) as ollama:
            result = await AIEngine().generate_code('test', model='GigaChat', provider='gigachat')
            self.assertEqual(result.project_name, 'Test')
            generate.assert_awaited_once()
            ollama.assert_not_awaited()

    def test_credentials_are_redacted_and_tls_verification_is_enabled(self):
        self.assertNotIn(KEY, repr(settings.GIGACHAT_CREDENTIALS))
        with patch('app.services.gigachat.httpx.AsyncClient') as client:
            self.service._client()
            self.assertEqual(client.call_args.kwargs['verify'].verify_mode, ssl.CERT_REQUIRED)

    async def test_insecure_endpoint_is_rejected_before_credentials_are_sent(self):
        self.transport(lambda request: self.fail('No request should be sent'))
        with patch.object(settings, 'GIGACHAT_BASE_URL', 'http://api.giga.chat/v1'):
            with self.assertRaisesRegex(RuntimeError, 'HTTPS'):
                await self.service.list_models()
        self.assertEqual(self.requests, [])
