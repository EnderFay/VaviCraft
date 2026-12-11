"""Isolated localhost:8001 fixture for manual visual-editor QA; no AI calls."""
import json
import sys
from pathlib import Path
from uuid import uuid4
from pydantic import SecretStr

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.config import settings
ROOT=Path(__file__).resolve().parents[1]/'data'/'browser-editor-fixture'
settings.SQLITE_PATH=str(ROOT/'test.db')
settings.DEMO_MODE=True
settings.GIGACHAT_CREDENTIALS=SecretStr('')
from app import storage
from app.main import app
from app.api.auth import COOKIE_NAME
from app.services.ai_engine import AIEngine,GeneratedProject
from app.services.docker_ops import DockerOrchestrator
from app.services.project_resources import deletion_paths,remove_project_files
from fastapi.responses import RedirectResponse


def cleanup():
    if not (ROOT/'manifest.json').exists():
        return
    manifest=json.loads((ROOT/'manifest.json').read_text())
    project,versions,_=storage.begin_operation(manifest['project_id'],manifest['user_id'],'deleting')
    paths=deletion_paths(versions)
    DockerOrchestrator().remove_project(project['id'],versions)
    remove_project_files(paths)
    storage.delete_project_records(project['id'],manifest['user_id'])
    (ROOT/'manifest.json').unlink()
    print('Fixture project, versions and containers removed; isolated test DB retained.')


def main():
    if '--cleanup' in sys.argv:
        cleanup();return
    ROOT.mkdir(parents=True,exist_ok=True)
    if (ROOT/'manifest.json').exists():
        raise RuntimeError('Previous browser fixture exists; run --cleanup first.')
    storage.initialize()
    user=storage.register('Проверка редактора',uuid4().hex+'@example.invalid',uuid4().hex)
    style='<style>body{font:18px Arial;background:#f8fbfa;color:#244434;margin:0;padding:40px}button,a{font:inherit;padding:15px 24px;border:1px solid #aacabb;border-radius:4px;background:white;color:#244434;cursor:pointer;margin:8px}h1{font-size:36px}section{height:1200px;background:linear-gradient(#eef7f1,white);padding:20px;margin-top:30px}</style>'
    first='<html><head><meta charset="utf-8"><title>Главная</title>'+style+'</head><body><h1>Проверка визуального редактора</h1><button id="counter" onclick="this.textContent=\'Нажатий: \'+(++window.count)">Нажатий: 0</button><button id="sibling">Соседняя кнопка</button><p>Текст можно изменить отдельно.</p><a href="second.html">На вторую страницу →</a><section><h2>Длинная страница</h2><p>Прокрутите вниз.</p></section><button id="bottom">Кнопка внизу страницы</button><script>window.count=0</script></body></html>'
    second='<html><head><meta charset="utf-8"><title>Вторая страница</title>'+style+'</head><body><h1>Вторая страница</h1><button id="second-button">Кнопка второй страницы</button><a href="index.html">← На главную</a><section><p>Свой дизайн этой страницы.</p></section><button>Нижняя кнопка второй страницы</button></body></html>'
    data=GeneratedProject(project_name='Проверка редактора — тест',files={'index.html':first,'second.html':second})
    project_id,_=storage.begin_generation(user['id'],None,'Изолированная проверка редактора без AI','fixture')
    path=AIEngine().save_project_to_disk(data)
    version=storage.save_version(project_id,'Тестовая страница без AI',data,path,'fixture',design={})
    deployment=DockerOrchestrator().start_container(path,data.project_name,project_id=project_id)
    storage.complete(project_id,version,deployment)
    (ROOT/'manifest.json').write_text(json.dumps({'project_id':project_id,'user_id':user['id']}))

    @app.get('/fixture')
    def fixture_session():
        response=RedirectResponse('/app/')
        response.set_cookie(COOKIE_NAME,storage.create_session(user['id']),httponly=True,samesite='strict',path='/api')
        return response

    import uvicorn
    print('Visual fixture ready: http://localhost:8001/fixture',flush=True)
    uvicorn.run(app,host='127.0.0.1',port=8001)


if __name__=='__main__':
    main()
