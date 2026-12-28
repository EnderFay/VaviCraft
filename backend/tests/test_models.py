import unittest
from unittest.mock import AsyncMock, patch
import httpx
from app.services.provider_error import ProviderError
from app.config import settings
from app.services.ollama import list_models, supports_vision

class ModelTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_installed_models_from_tags(self):
        response = httpx.Response(200, request=httpx.Request('GET', 'http://ollama.local:11434/api/tags'),
                                  json={'models':[{'name':'second:model'},{'name':'phi3:mini'},{'name':'phi3:mini'}]})
        with patch.object(settings,'DEMO_MODE',False), patch.object(settings,'OLLAMA_URL','http://ollama.local:11434/'), \
             patch('app.services.ollama.httpx.AsyncClient.get',new=AsyncMock(return_value=response)) as get:
            result=await list_models()
            self.assertEqual(result['models'],['phi3:mini','second:model'])
            get.assert_awaited_once_with('http://ollama.local:11434/api/tags')

    async def test_ollama_unavailable_is_clear_error(self):
        with patch.object(settings,'DEMO_MODE',False), patch('app.services.ollama.httpx.AsyncClient.get',new=AsyncMock(side_effect=httpx.ConnectError('offline'))):
            with self.assertRaises(ProviderError) as caught:
                await list_models()
            self.assertEqual(caught.exception.kind,'connection')

    async def test_vision_uses_reported_model_capabilities(self):
        request = httpx.Request('POST', 'http://localhost:11434/api/show')
        response = httpx.Response(200, request=request, json={'capabilities': ['completion', 'vision']})
        text_only = httpx.Response(200, request=request, json={'capabilities': ['completion']})
        with (
            patch.object(settings, 'DEMO_MODE', False),
            patch.object(settings, 'OLLAMA_URL', 'http://localhost:11434'),
            patch('app.services.ollama.httpx.AsyncClient.post', new=AsyncMock(side_effect=[response, text_only])) as show,
        ):
            self.assertTrue(await supports_vision('local-model'))
            self.assertFalse(await supports_vision('other-model'))
            self.assertEqual(show.await_args_list[0].args, ('http://localhost:11434/api/show',))
            self.assertEqual(show.await_args_list[0].kwargs, {'json': {'model': 'local-model'}})

    async def test_empty_catalog_and_demo(self):
        response=httpx.Response(200,request=httpx.Request('GET','http://localhost:11434/api/tags'),json={'models':[]})
        with patch.object(settings,'DEMO_MODE',False), patch('app.services.ollama.httpx.AsyncClient.get',new=AsyncMock(return_value=response)):
            self.assertEqual((await list_models())['models'],[])
        with patch.object(settings,'DEMO_MODE',True):
            self.assertTrue((await list_models())['is_demo'])

    def test_old_base_url_setting_is_supported(self):
        with patch.object(settings,'OLLAMA_URL',None),patch.object(settings,'BASE_URL','http://localhost:12434/v1/'):
            self.assertEqual(settings.ollama_url,'http://localhost:12434')
