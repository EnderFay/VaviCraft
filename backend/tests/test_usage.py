import unittest
from unittest.mock import AsyncMock,patch
import httpx
from app.config import settings
from app.services.ai_engine import AIEngine
from app.services.gigachat import GigaChatService
from app.services.token_usage import normalize_usage


class UsageTests(unittest.IsolatedAsyncioTestCase):
    def test_normalization_preserves_unknowns_and_provider_totals(self):
        self.assertEqual(normalize_usage({},'ollama')['total_tokens'],None)
        self.assertEqual(normalize_usage({'prompt_eval_count':10,'eval_count':5},'ollama')['total_tokens'],15)
        invalid=normalize_usage({'prompt_eval_count':True,'eval_count':-1},'ollama')
        self.assertIsNone(invalid['input_tokens']);self.assertIsNone(invalid['output_tokens'])
        reported=normalize_usage({'usage':{'prompt_tokens':10,'completion_tokens':5,'total_tokens':17}},'gigachat')
        self.assertEqual(reported['total_tokens'],17)

    async def test_gigachat_reports_usage_before_rejecting_truncated_output(self):
        service=GigaChatService();callback=AsyncMock()
        body={'model':'GigaChat-version','usage':{'prompt_tokens':100,'completion_tokens':20,'total_tokens':120},
              'choices':[{'finish_reason':'length','message':{'content':'partial'}}]}
        with patch.object(service,'_request',new=AsyncMock(return_value=body)):
            with self.assertRaises(ValueError):
                await service.generate([],'GigaChat',on_usage=callback)
        self.assertEqual(callback.call_args.args[0]['total_tokens'],120)
        self.assertEqual(callback.call_args.args[0]['actual_model'],'GigaChat-version')

    async def test_ollama_reports_usage_even_if_output_is_not_json(self):
        callback=AsyncMock()
        body={'model':'phi3:mini','prompt_eval_count':12,'eval_count':30,'message':{'content':'not a site'}}
        response=httpx.Response(200,request=httpx.Request('POST','http://localhost:11434/api/chat'),json=body)
        with patch.object(settings,'DEMO_MODE',False),patch('app.services.ai_engine.httpx.AsyncClient.post',new=AsyncMock(return_value=response)):
            with self.assertRaises(ValueError):
                await AIEngine().generate_code('test',on_usage=callback)
        self.assertEqual(callback.call_args.args[0]['total_tokens'],42)

    async def test_demo_usage_is_explicitly_zero_without_network(self):
        callback=AsyncMock()
        with patch.object(settings,'DEMO_MODE',True),patch('app.services.ai_engine.httpx.AsyncClient.post',new=AsyncMock()) as post:
            await AIEngine().generate_code('test',on_usage=callback)
        self.assertEqual(callback.call_args.args[0]['state'],'demo')
        self.assertEqual(callback.call_args.args[0]['total_tokens'],0)
        post.assert_not_awaited()
