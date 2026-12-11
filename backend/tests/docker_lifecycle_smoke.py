r"""Manual integration check: real Docker, isolated SQLite, no AI requests.

Run from backend: .\venv\Scripts\python.exe tests/docker_lifecycle_smoke.py
"""
import json
import asyncio
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import docker
from fastapi.testclient import TestClient
from app import storage
from app.config import settings
from app.main import app
from app.services.ai_engine import GeneratedProject
from app.services.visual_editor import Document


def ok(response):
    assert response.status_code in (200,201), (response.status_code,response.text)
    return response.json()


def page_contains(url,marker):
    for attempt in range(20):
        try:
            with urlopen(url,timeout=2) as response:
                if marker in response.read().decode('utf-8'):
                    return
        except OSError:
            pass
        time.sleep(.2)
    raise AssertionError('Saved site did not become ready')


def main():
    engine=docker.DockerClient(base_url='npipe:////./pipe/docker_engine') if sys.platform=='win32' else docker.from_env()
    engine.ping()
    engine.images.get('nginx:alpine')  # Do not download an image during this check.
    data_root=Path(__file__).resolve().parents[1]/'data'
    data_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='lifecycle-smoke-',dir=data_root) as temp:
        assert Path(temp).resolve().is_relative_to(data_root.resolve())
        with patch.object(settings,'SQLITE_PATH',str(Path(temp)/'test.db')), \
             patch('app.api.projects.provider_models',new=AsyncMock(return_value={'models':['smoke'],'default_model':'smoke'})), \
             patch('app.api.projects.ai_engine.generate_code',new=AsyncMock()) as generation, \
             patch('app.services.gigachat.gigachat_service._request',new=AsyncMock(side_effect=AssertionError('No external API calls permitted'))):
            with TestClient(app,headers={'X-VaviCraft':'1'}) as client:
                project_id=None
                try:
                    ok(client.post('/api/auth/register',json={'name':'Docker lifecycle test','email':f'{uuid4().hex}@example.invalid','password':uuid4().hex}))
                    generation.return_value=GeneratedProject(project_name='Smoke first',files={'index.html':'<!doctype html><html><body>SMOKE_VERSION_ONE</body></html>','pages/second.html':'<html><body><button>Target</button><button>Sibling</button></body></html>'})
                    first=ok(client.post('/api/projects/generate',json={'prompt':'First offline fixture','model':'smoke'}))
                    project_id=first['id']; base='/api/projects/'+project_id
                    ok(client.patch(base,json={'name':'Lifecycle test'}))
                    async def background_fixture(*args,on_usage=None,**kwargs):
                        await asyncio.sleep(.2)
                        await on_usage({'input_tokens':20,'output_tokens':10,'total_tokens':30,'state':'reported','actual_model':'smoke'})
                        return GeneratedProject(project_name='Smoke second',files={'index.html':'<!doctype html><html><body>SMOKE_VERSION_TWO</body></html>','pages/second.html':'<html><body><button>Target</button><button>Sibling</button></body></html>'})
                    generation.side_effect=background_fixture
                    accepted=client.post('/api/projects/generate',json={'prompt':'Second offline fixture','model':'smoke','project_id':project_id,'background':True})
                    assert accepted.status_code==202, accepted.text
                    assert accepted.json()['job']['status'] in ('queued','running')
                    for attempt in range(200):
                        second=ok(client.get(base))
                        if second['status']!='generating':
                            break
                        time.sleep(.1)
                    assert second['status']=='ready', second
                    assert second['job']['stage']=='ready'
                    assert ok(client.get(base+'/usage'))['summary']['total_tokens']==30
                    files=ok(client.get(base+'/files'))['files']
                    assert 'SMOKE_VERSION_TWO' in files['index.html']
                    assert 'SMOKE_VERSION_ONE' in ok(client.get(base+f"/files?version_id={first['version']['id']}"))['files']['index.html']
                    assert second['name']=='Lifecycle test'
                    page_contains(second['version']['deployment']['url'],'SMOKE_VERSION_TWO')
                    versions=ok(client.get(base+'/versions'))['versions']; assert len(versions)==2
                    preview=ok(client.post(base+f"/versions/{first['version']['id']}/preview"))
                    page_contains(preview['deployment']['url'],'SMOKE_VERSION_ONE')
                    assert ok(client.get(base))['version']['id']==second['version']['id']
                    restored=ok(client.post(base+f"/versions/{first['version']['id']}/restore"))
                    assert restored['version']['id']==first['version']['id']
                    with ZipFile(BytesIO(client.get(base+'/download').content)) as archive:
                        assert b'SMOKE_VERSION_ONE' in archive.read('index.html')
                    stopped=ok(client.post(base+'/stop')); assert stopped['status']=='stopped'
                    for item in engine.containers.list(all=True,filters={'label':f'vavicraft.project_id={project_id}'}):
                        assert item.status not in ('running','restarting','paused')
                    started=ok(client.post(base+'/deploy'))
                    page_contains(started['version']['deployment']['url'],'SMOKE_VERSION_ONE')
                    designed=ok(client.post(base+'/design',json={'base_version_id':started['version']['id'],'background':'#e2f3ea','font':'georgia','radius':16}))
                    page_contains(designed['version']['deployment']['url'],'background: #e2f3ea !important')
                    assert designed['version']['id']!=started['version']['id']
                    assert designed['version']['design']['radius']==16
                    assert ok(client.get(base+'/usage'))['summary']['total_tokens']==30
                    with ZipFile(BytesIO(client.get(base+'/download').content)) as archive:
                        assert b'vavicraft-quick-design' in archive.read('index.html')
                    other=ok(client.post(base+'/design',json={'base_version_id':designed['version']['id'],'page':'pages/second.html','background':'#faf3e5'}))
                    source=ok(client.get(base+'/files'))['files']['pages/second.html']
                    node_id=next(node['id'] for node in Document(source).nodes if node['tag']=='button')
                    edited=ok(client.post(base+'/elements',json={'base_version_id':other['version']['id'],'page':'pages/second.html','node_id':node_id,'styles':{'radius':24,'color':'#123456'},'text':'Edited button'}))
                    page_contains(edited['version']['deployment']['url']+'/pages/second.html','border-radius: 24px')
                    exported=ok(client.get(base+'/files'))['files']
                    assert '<button>Sibling</button>' in exported['pages/second.html']
                    assert '#e2f3ea' in exported['index.html'] and '#faf3e5' not in exported['index.html']
                    inspector=ok(client.get(base+'/editor?page=pages/second.html&mode=edit'))
                    assert len(inspector['pages'])==2 and 'data-vavicraft-node' in inspector['html']
                    assert 'data-vavicraft-node' not in exported['pages/second.html']
                    source_edited=ok(client.post(base+'/source',json={'base_version_id':edited['version']['id'],'files':{'pages/second.html':'<html><body>SOURCE_EDIT_SMOKE</body></html>'}}))
                    page_contains(source_edited['version']['deployment']['url']+'/pages/second.html','SOURCE_EDIT_SMOKE')
                    assert '#e2f3ea' in ok(client.get(base+'/files'))['files']['index.html']
                    with storage.connection() as db:
                        paths=[Path(row['disk_path']) for row in db.execute('SELECT disk_path FROM versions WHERE project_id=?',(project_id,))]
                    ok(client.request('DELETE',base,json={'confirm':True}))
                    assert all(not path.exists() for path in paths)
                    assert not engine.containers.list(all=True,filters={'label':f'vavicraft.project_id={project_id}'})
                    assert client.get(base).status_code==404
                    assert generation.await_count==2
                    print('PASS: real Docker multi-page editor, selected element, page design, background generation, usage, versions, ZIP and lifecycle cleanup')
                finally:
                    if project_id and client.get('/api/projects/'+project_id).status_code==200:
                        with storage.connection() as db:
                            db.execute("UPDATE projects SET status='failed' WHERE id=?",(project_id,))
                        cleanup=client.request('DELETE','/api/projects/'+project_id,json={'confirm':True})
                        assert cleanup.status_code==200, 'Test resource cleanup did not finish'
    engine.close()


if __name__=='__main__':
    main()
