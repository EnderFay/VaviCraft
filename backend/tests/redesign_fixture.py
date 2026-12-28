"""Offline UI fixture on localhost:8001. Separate DB, no Docker/AI requests."""
import json
import sys
from pathlib import Path
from uuid import uuid4
from pydantic import SecretStr

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.config import settings
ROOT=Path(__file__).resolve().parents[1]/'data'/'redesign-qa'
ROOT.mkdir(parents=True,exist_ok=True)
settings.SQLITE_PATH=str(ROOT/'fixture.db')
settings.DEMO_MODE=True
settings.GIGACHAT_CREDENTIALS=SecretStr('')
from app import storage
from app.main import app
from app.api import projects
from app.api.auth import COOKIE_NAME
from app.services.ai_engine import GeneratedProject
from app.services import project_resources
from fastapi.responses import HTMLResponse


storage.initialize()
actor=storage.register('Алексей',uuid4().hex+'@example.invalid',uuid4().hex)
source='''<!doctype html>
<html lang="ru">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>NORD — пространство для жизни</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#faf9f6;color:#27372b;font:15px Arial,sans-serif}
header{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:24px 32px;border-bottom:1px solid #e3e5dc}header strong{font-size:20px;letter-spacing:4px}nav{display:flex;gap:20px}a{color:inherit;text-decoration:none;font-size:12px}
main{padding:56px 32px}small{font-size:9px;letter-spacing:2px;color:#65785d}h1{font:normal 44px/1.08 Georgia,serif;letter-spacing:-1.6px;max-width:440px;margin:20px 0}p{font-size:13px;line-height:1.8;color:#6d7969;max-width:360px}button{background:#3c523c;color:white;padding:12px 18px;border:0;border-radius:5px;margin-top:18px}
.room{height:200px;margin-top:36px;background:#e6e9dd;position:relative;overflow:hidden;border-radius:4px}.room:before{content:"";display:block;width:36%;height:100%;background:#d1d9c5;position:absolute;left:8%;top:0}.room:after{content:"";display:block;width:65%;height:58px;background:#f7f6ef;border:1px solid #ccd2c0;position:absolute;left:17%;bottom:32px;border-radius:60px 60px 4px 4px}footer{padding:28px 32px;font-size:11px;color:#6d7969}
@media(max-width:500px){header{padding:20px;flex-wrap:wrap}main{padding:40px 20px}h1{font-size:35px}}
</style></head>
<body>
<header><strong>NORD</strong><nav><a href="index.html">Проекты</a><a href="second.html">О студии</a></nav></header>
<main><small>АРХИТЕКТУРА · ИНТЕРЬЕРЫ</small><h1>Пространство,<br>в котором хочется жить.</h1><p>Создаём продуманные интерьеры, которые отражают ваш характер. От первой идеи до последней детали.</p><button>Обсудить проект ↗</button><div class="room" aria-label="Концепция интерьера"></div></main>
<footer>Москва · Работаем с проектами по всей России</footer>
</body></html>'''
data=GeneratedProject(project_name='Nord — студия интерьеров',files={'index.html':source,'second.html':source.replace('Пространство,','Наша студия,'),'styles.css':'/* Общие стили проекта */\nbody { margin: 0; }'})
save_to_disk=projects.ai_engine.save_project_to_disk
projects.ai_engine.save_project_to_disk=lambda project:save_to_disk(project,str(ROOT/'versions'))
project_resources.PROJECTS_ROOT=ROOT/'versions'
deployment={'url':'http://localhost:8001','port':8001,'container_id':'offline-fixture'}
projects.docker_orchestrator.start_container=lambda *args,**kwargs:deployment
projects.docker_orchestrator.ensure_container=lambda *args,**kwargs:deployment
projects.docker_orchestrator.remove_project=lambda *args,**kwargs:None
async def no_generation(*args,**kwargs):
    raise AssertionError('UI fixture must not invoke AI')
projects.ai_engine.generate_code=no_generation
def create_fixture_project():
    project_id,_=storage.begin_generation(actor['id'],None,'Создай сайт студии интерьеров: проекты, информация о студии и контакты. Светлые спокойные цвета.','fixture')
    version_id=storage.save_version(project_id,'Offline UI fixture',data,projects.ai_engine.save_project_to_disk(data),'fixture',design={})
    storage.complete(project_id,version_id,deployment,'Сайт готов. Вы можете проверить страницы, изменить дизайн или открыть код справа.')
    return project_id


project_id=create_fixture_project()

@app.get('/qa')
def qa(case: str = ''):
    fixture_id=create_fixture_project() if case else project_id
    page=(Path(__file__).resolve().parents[2]/'frontend'/'index.html').read_text(encoding='utf-8')
    script=(Path(__file__).with_name('redesign_qa_bootstrap.js')).read_text(encoding='utf-8').replace('__PROJECT_ID__',fixture_id)
    page=page.replace('</body>','<script>'+script+'</script></body>')
    response=HTMLResponse(page)
    if case=='pulse-guest':
        response.delete_cookie(COOKIE_NAME,path='/api')
    else:
        response.set_cookie(COOKIE_NAME,storage.create_session(actor['id']),httponly=True,samesite='strict',path='/api')
    return response

if __name__=='__main__':
    import uvicorn
    print('Offline redesign QA: http://localhost:8001/qa',flush=True)
    uvicorn.run(app,host='127.0.0.1',port=8001)
