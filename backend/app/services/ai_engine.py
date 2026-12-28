import html
import json
import logging
import re
import httpx
from pathlib import Path
from uuid import uuid4
from pydantic import BaseModel, Field
from app.config import settings
from app.services.provider_error import ProviderError
from app.services.gigachat import gigachat_service
from app.services.project_format import PROJECT_SCHEMA
from app.services.token_usage import normalize_usage, publish_usage
from app.services.images import asset_entries, source_entries

logger = logging.getLogger(__name__)

class GeneratedProject(BaseModel):
    project_name: str = Field(min_length=1, max_length=200)
    files: dict[str, str]
    is_demo: bool = False
    assets: dict[str, str] = Field(default_factory=dict)

class AIEngine:
    def __init__(self):
        self.system_prompt = (
            'Создавай рабочие статические сайты по описанию пользователя. Используй HTML, CSS и JS. '
            'Ответ — только JSON: {"project_name":"Название","files":{"index.html":"полный код"}}. '
            'Обязательно включи index.html. Используй относительные пути к файлам. '
            'При запросе изменений учитывай предыдущую версию и возвращай все файлы целиком. '
            'available_images содержит пути загруженных пользователем изображений: используй их в HTML/CSS; не создавай файлы по этим путям.'
        )

    @staticmethod
    def parse_response(raw: str) -> GeneratedProject:
        if len(raw) > 4_000_000:
            raise ValueError('Модель вернула слишком большой ответ.')
        raw = raw.strip()
        candidates = [raw]
        candidates.extend(match.group(1).strip() for match in re.finditer(r'```(?:json|html)?[ \t]*\r?\n(.*?)```', raw, re.DOTALL | re.IGNORECASE))
        # Prefer JSON even when its file contents contain HTML tags.
        for candidate in candidates:
            try:
                data = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            project = GeneratedProject.model_validate(data)
            if 'index.html' not in project.files:
                raise ValueError('В ответе модели отсутствует index.html.')
            project.is_demo = False
            project.assets = {}
            return project
        # Accept a JSON object accompanied by explanatory prose.
        decoder = json.JSONDecoder()
        for attempt, match in enumerate(re.finditer(r'\{', raw)):
            if attempt >= 64:
                break
            try:
                data, _ = decoder.raw_decode(raw, match.start())
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and 'project_name' in data and 'files' in data:
                project = GeneratedProject.model_validate(data)
                if 'index.html' not in project.files:
                    raise ValueError('В ответе модели отсутствует index.html.')
                project.is_demo = False
                project.assets = {}
                return project
        for candidate in candidates:
            if candidate.lower().startswith(('<!doctype html', '<html')) and candidate.lower().endswith('</html>'):
                return GeneratedProject(project_name='Новый сайт', files={'index.html': candidate})
        raise ValueError('Модель вернула ответ без корректных файлов сайта. Повторите генерацию. Если ошибка повторяется, выберите другую модель.')

    async def generate_code(self, user_prompt: str, history: list | None = None, model: str | None = None, provider: str = 'ollama', on_usage=None) -> GeneratedProject:
        if provider not in ('ollama', 'gigachat'):
            raise ValueError('Неизвестный AI-провайдер.')
        if settings.DEMO_MODE:
            await publish_usage(on_usage,{'input_tokens':0,'output_tokens':0,'total_tokens':0,'state':'demo'})
            return self.demo_project(user_prompt)
        if provider == 'gigachat':
            content = await gigachat_service.generate(
                [{'role': 'system', 'content': self.system_prompt}, *(history or []),
                 {'role': 'user', 'content': user_prompt}], model or settings.GIGACHAT_MODEL,on_usage=on_usage)
            return self.parse_response(content)
        content = await self.ollama_response(
            [{'role': 'system', 'content': self.system_prompt}, *(history or []),
             {'role': 'user', 'content': user_prompt}],
            model, on_usage, schema=PROJECT_SCHEMA, max_tokens=4096)
        return self.parse_response(content)

    async def ollama_response(self, messages, model, on_usage, *, schema, max_tokens):
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(settings.AI_TIMEOUT, connect=10), trust_env=False) as client:
                payload = {
                    'model': model or settings.AI_MODEL,
                    'messages': messages,
                    'stream': False,
                    'options': {'temperature': 0.1, 'num_predict': max_tokens},
                }
                if schema is not None:
                    payload['format'] = schema
                response = await client.post(settings.ollama_url + '/api/chat', json=payload)
                response.raise_for_status()
                data = response.json()
            await publish_usage(on_usage,normalize_usage(data,'ollama'))
            if data.get('done_reason') == 'length':
                raise ValueError('Модель не завершила ответ в пределах лимита. Попробуйте сократить запрос.')
            content = data.get('message', {}).get('content')
            if not isinstance(content, str) or not content.strip():
                raise ValueError('Модель вернула пустой ответ. Повторите запрос.')
            return content
        except httpx.TimeoutException as error:
            raise ProviderError('timeout', f'Ollama не ответила за {settings.AI_TIMEOUT:g} секунд. Проверьте работу модели или увеличьте AI_TIMEOUT в .env и перезапустите backend.') from error
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                raise ProviderError('model', 'Ollama не нашла модель. Обновите список и выберите установленную модель.') from error
            raise ProviderError('unavailable', 'Ollama отклонила запрос. Проверьте состояние модели в Ollama.') from error
        except httpx.RequestError as error:
            raise ProviderError('connection', 'Связь с Ollama потеряна. Проверьте, запущена ли Ollama, и значение OLLAMA_URL.') from error
        except ValueError:
            raise
        except Exception as error:
            logger.exception('AI generation failed')
            raise RuntimeError('Не удалось получить ответ Ollama. Проверьте OLLAMA_URL и работу модели.') from error

    @staticmethod
    def demo_project(prompt: str) -> GeneratedProject:
        page = '''<!doctype html><html lang="ru"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Ваша идея · VaviCraft</title>
<style>*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;background:#f5f3ed;color:#253b33}nav{display:flex;justify-content:space-between;padding:25px 7%;border-bottom:1px solid #dde3d8;font-size:14px}.logo{font-weight:800}main{max-width:950px;margin:auto;padding:85px 30px}.tag{font-size:12px;letter-spacing:2px;color:#648474}h1{font-size:clamp(36px,7vw,68px);line-height:1.1;letter-spacing:-3px;max-width:650px;margin:20px 0}p{line-height:1.8;color:#718279;max-width:650px;overflow-wrap:anywhere}a{display:inline-block;background:#286d50;color:white;border-radius:30px;padding:14px 24px;text-decoration:none;margin-top:20px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:18px;margin-top:65px}.card{background:#fff9;border:1px solid #dfe5db;border-radius:18px;padding:25px}.card span{font-size:25px;color:#6a937b}.card h2{font-size:17px}.card p{font-size:13px}.demo{font-size:11px;color:#89988d;margin-top:55px}</style>
</head><body><nav><span class="logo">Ваша идея ✦</span><span>Создано в VaviCraft</span></nav><main><span class="tag">МЕСТО ДЛЯ НОВЫХ НАЧИНАНИЙ</span><h1>Большие идеи<br>начинаются здесь.</h1><p>PROMPT_TEXT</p><a href="#details">Узнать больше ↗</a><div class="cards" id="details"><div class="card"><span>◈</span><h2>Продуманный подход</h2><p>Простые решения для ваших больших задач.</p></div><div class="card"><span>✧</span><h2>Внимание к деталям</h2><p>Всё важное — в одном удобном пространстве.</p></div><div class="card"><span>↗</span><h2>Новые возможности</h2><p>Сделайте первый шаг к своей идее.</p></div></div><p class="demo">Демонстрационный шаблон. Подключите AI-модель для создания сайта по вашему описанию.</p></main></body></html>'''
        return GeneratedProject(project_name='Демонстрационный сайт', files={'index.html': page.replace('PROMPT_TEXT', html.escape(prompt))}, is_demo=True)

    def save_project_to_disk(self, project: GeneratedProject, base_dir: str | None = None) -> str:
        sources = source_entries(project.files)
        assets = asset_entries(project.assets, sources)
        root = Path(base_dir) if base_dir else Path(__file__).resolve().parents[2] / 'generated_projects'
        project_path = root.resolve() / uuid4().hex
        project_path.mkdir(parents=True, exist_ok=False)
        for name, content in {**sources, **assets}.items():
            target = project_path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as output:
                output.write(content)
        return str(project_path)
