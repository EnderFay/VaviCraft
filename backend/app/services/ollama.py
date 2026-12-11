import httpx
from fastapi import HTTPException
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
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(503, 'Ollama недоступна. Запустите Ollama и проверьте OLLAMA_URL в .env.') from error
