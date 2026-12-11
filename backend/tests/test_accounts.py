import base64
import json
from io import BytesIO
from zipfile import ZipFile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from app import storage, job_storage
from app.config import settings
from app.main import app
from app.api.auth import attempts, COOKIE_NAME
from app.services.ai_engine import AIEngine, GeneratedProject

HEADERS = {'X-VaviCraft': '1'}
DEPLOYMENT = {'url': 'http://localhost:45678', 'port': 45678, 'container_id': 'fake-container'}
CATALOG = {'provider': 'ollama', 'models': ['phi3:mini', 'second:model'], 'default_model': 'phi3:mini', 'is_demo': True}

class AccountTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings_patch = patch.object(settings, 'SQLITE_PATH', str(Path(self.temp.name) / 'test.db'))
        self.settings_patch.start(); self.addCleanup(self.settings_patch.stop)
        attempts.clear()
        self.catalog = patch('app.api.projects.list_models', new=AsyncMock(return_value=CATALOG)).start()
        self.engine = patch('app.api.projects.ai_engine.generate_code', new=AsyncMock(return_value=AIEngine.demo_project('test'))).start()
        self.project_root = Path(self.temp.name)/'generated'
        patch('app.services.project_resources.PROJECTS_ROOT',self.project_root).start()
        self.save = patch('app.api.projects.ai_engine.save_project_to_disk',side_effect=lambda project: AIEngine().save_project_to_disk(project,str(self.project_root))).start()
        self.docker = patch('app.api.projects.docker_orchestrator.start_container', return_value=DEPLOYMENT).start()
        self.restart = patch('app.api.projects.docker_orchestrator.ensure_container', return_value=DEPLOYMENT).start()
        self.addCleanup(patch.stopall)
        self.client = TestClient(app, headers=HEADERS)
        self.client.__enter__(); self.addCleanup(self.client.__exit__, None, None, None)

    def register(self, email='one@example.com'):
        response = self.client.post('/api/auth/register', json={'name': 'Tester', 'email': email, 'password': 'Test-password-2026'})
        self.assertEqual(response.status_code, 201, response.text)
        return response

    def generate(self, **kwargs):
        response = self.client.post('/api/projects/generate', json={'prompt': 'Create coffee site', 'model': 'phi3:mini', **kwargs})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_guest_cannot_access_projects_models_or_generate(self):
        for path in ['/api/projects', '/api/models']:
            self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.post('/api/projects/generate', json={'prompt':'test'}).status_code, 401)

    def test_register_login_cookie_and_logout_revokes_session(self):
        response = self.register('ONE@Example.com')
        self.assertEqual(response.json()['user']['email'], 'one@example.com')
        self.assertIn('HttpOnly', response.headers['set-cookie'])
        self.assertIn('SameSite=strict', response.headers['set-cookie'])
        token = self.client.cookies.get(COOKIE_NAME)
        with storage.connection() as db:
            encoded = db.execute('SELECT password_hash FROM users').fetchone()[0]
            self.assertNotIn('Test-password-2026', encoded)
            self.assertTrue(storage.verify_password('Test-password-2026', encoded))
            self.assertNotEqual(db.execute('SELECT token_hash FROM sessions').fetchone()[0], token)
        self.client.post('/api/auth/logout')
        self.assertEqual(self.client.get('/api/auth/me', headers={'Cookie':f'{COOKIE_NAME}={token}'}).status_code, 401)
        self.assertEqual(self.client.post('/api/auth/login', json={'email':'one@example.com','password':'wrong-password'}).status_code,401)
        self.assertEqual(self.client.post('/api/auth/login', json={'email':'one@example.com','password':'Test-password-2026'}).status_code,200)

    def test_duplicate_and_invalid_registration(self):
        self.register()
        self.assertEqual(self.client.post('/api/auth/register', json={'name':'Other','email':'one@example.com','password':'Test-password-2026'}).status_code,409)
        self.assertEqual(self.client.post('/api/auth/register', json={'name':'  ','email':'bad','password':'short'}).status_code,422)

    def test_profile_photo_and_token_balance(self):
        account = self.register().json()['user']
        self.assertEqual(account['tokens_remaining'], 1_000_000)
        image = base64.b64decode('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')
        update = self.client.patch('/api/auth/me', json={
            'name': ' Новый владелец ', 'avatar': base64.b64encode(image).decode(),
        })
        self.assertEqual(update.status_code, 200, update.text)
        self.assertEqual(update.json()['user']['name'], 'Новый владелец')
        self.assertTrue(update.json()['user']['avatar_version'])
        self.assertEqual(self.client.get('/api/auth/avatar').content, image)
        project = self.generate()
        with storage.connection() as db:
            job_id = db.execute('SELECT id FROM generation_jobs WHERE project_id=?', (project['id'],)).fetchone()[0]
        usage = {'state': 'reported', 'total_tokens': 123}
        job_storage.usage(job_id, usage)
        job_storage.usage(job_id, usage)
        job_storage.usage(job_id, {'state': 'unknown'})
        self.assertEqual(self.client.get('/api/auth/me').json()['user']['tokens_remaining'], 999_877)
        with storage.connection() as db:
            db.execute('DELETE FROM generation_jobs WHERE id=?', (job_id,))
        result = self.client.patch('/api/auth/me', json={'name': 'С фото'})
        self.assertEqual(result.json()['user']['tokens_remaining'], 999_877)
        self.assertEqual(self.client.get('/api/auth/avatar').content, image)
        removed = self.client.patch('/api/auth/me', json={'name': 'Без фото', 'avatar': None})
        self.assertIsNone(removed.json()['user']['avatar_version'])
        self.assertEqual(self.client.get('/api/auth/avatar').status_code, 404)
        self.client.post('/api/auth/logout')
        self.assertEqual(self.client.get('/api/auth/avatar').status_code, 401)
        self.assertEqual(self.client.patch('/api/auth/me', json={'name': 'Другой'}).status_code, 401)

    def test_csrf_header_and_origin(self):
        data = {'name':'Tester','email':'one@example.com','password':'Test-password-2026'}
        with TestClient(app) as untrusted:
            self.assertEqual(untrusted.post('/api/auth/register',json=data).status_code,403)
        self.assertEqual(self.client.post('/api/auth/register',json=data,headers={'Origin':'http://malicious.example'}).status_code,403)
        self.assertEqual(self.client.post('/api/auth/register',json=data,headers={'Origin':'http://testserver'}).status_code,201)

    def test_projects_and_history_are_private(self):
        self.register(); project = self.generate()
        self.client.post('/api/auth/logout'); self.register('two@example.com')
        self.assertEqual(self.client.get('/api/projects').json()['projects'], [])
        self.assertEqual(self.client.get('/api/projects/'+project['id']).status_code,404)
        self.assertEqual(self.client.get('/api/projects/'+project['id']+'/download').status_code,404)
        self.assertEqual(self.client.post('/api/projects/'+project['id']+'/deploy').status_code,404)
        self.assertEqual(self.client.post('/api/projects/generate',json={'prompt':'edit','project_id':project['id']}).status_code,404)
        self.assertEqual(self.engine.await_count,1)

    def test_continuation_uses_server_history_and_selected_model(self):
        self.register(); first = self.generate()
        second = self.generate(project_id=first['id'],model='second:model',prompt='Make green')
        self.assertEqual(first['id'],second['id'])
        self.assertEqual(second['model'],'second:model')
        self.assertEqual(len(second['messages']),4)
        self.assertEqual(self.engine.call_args.kwargs['model'],'second:model')
        self.assertEqual(self.engine.call_args.args[1][0]['content'],'Create coffee site')
        self.assertIn('index.html',json.loads(self.engine.call_args.args[1][1]['content'])['files'])
        with storage.connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM versions').fetchone()[0],2)

    def test_unknown_model_does_not_create_project(self):
        self.register()
        response=self.client.post('/api/projects/generate',json={'prompt':'test','model':'not-installed'})
        self.assertEqual(response.status_code,422)
        self.assertEqual(self.client.get('/api/projects').json()['projects'],[])
        self.engine.assert_not_awaited()

    def test_docker_failure_preserves_files_and_can_redeploy(self):
        self.register(); self.docker.side_effect=RuntimeError('Docker unavailable')
        response=self.client.post('/api/projects/generate',json={'prompt':'Create','model':'phi3:mini'})
        self.assertEqual(response.status_code,503)
        project_id=response.json()['detail']['project_id']
        saved=self.client.get('/api/projects/'+project_id).json()
        self.assertEqual(saved['status'],'failed'); self.assertIsNotNone(saved['version'])
        self.assertIsNone(saved['version']['deployment'])
        recovered=self.client.post('/api/projects/'+project_id+'/deploy')
        self.assertEqual(recovered.status_code,200,recovered.text)
        self.assertEqual(recovered.json()['status'],'ready')
        self.assertEqual(self.engine.await_count,1)

    def test_ai_failure_is_saved_in_conversation(self):
        self.register(); self.engine.side_effect=RuntimeError('Model unavailable')
        response=self.client.post('/api/projects/generate',json={'prompt':'Create','model':'phi3:mini'})
        project=self.client.get('/api/projects/'+response.json()['detail']['project_id']).json()
        self.assertEqual(project['messages'][-1]['role'],'error')
        self.assertIsNone(project['version'])

    def test_database_survives_server_restart(self):
        self.register(); project=self.generate()
        self.client.post('/api/auth/logout')
        with TestClient(app,headers=HEADERS) as restarted:
            login=restarted.post('/api/auth/login',json={'email':'one@example.com','password':'Test-password-2026'})
            self.assertEqual(login.status_code,200)
            restored=restarted.get('/api/projects/'+project['id']).json()
            self.assertEqual(restored['messages'],project['messages'])
            self.assertEqual(restored['version'],project['version'])

    def test_concurrent_generation_is_rejected(self):
        user=self.register().json()['user']
        project_id,_=storage.begin_generation(user['id'],None,'Create','phi3:mini')
        response=self.client.post('/api/projects/generate',json={'prompt':'Edit','model':'phi3:mini','project_id':project_id})
        self.assertEqual(response.status_code,409)
        self.engine.assert_not_awaited()

    def test_expired_session_and_interrupted_job(self):
        user=self.register().json()['user']
        project_id,_=storage.begin_generation(user['id'],None,'Create','phi3:mini')
        with storage.connection() as db:
            db.execute('UPDATE sessions SET expires_at=0')
        self.assertEqual(self.client.get('/api/auth/me').status_code,401)
        storage.initialize()
        self.assertEqual(storage.detail(project_id,user['id'])['status'],'failed')

    def test_gigachat_provider_is_stored_with_version_and_reused(self):
        self.register()
        catalog = {'provider':'gigachat','models':['GigaChat'],'default_model':'GigaChat','is_demo':False}
        with patch('app.api.projects.gigachat_service.list_models', new=AsyncMock(return_value=catalog)):
            project=self.generate(provider='gigachat',model='GigaChat')
            self.assertEqual(project['provider'],'gigachat')
            self.assertEqual(project['version']['provider'],'gigachat')
            self.assertEqual(self.engine.call_args.kwargs['provider'],'gigachat')
            # Legacy clients may omit provider: continue with the stored one.
            response=self.client.post('/api/projects/generate',json={'prompt':'edit','project_id':project['id']})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['provider'],'gigachat')
            self.assertEqual(self.engine.call_args.kwargs['model'],'GigaChat')

    def test_gigachat_configuration_error_does_not_log_user_out(self):
        self.register()
        with patch('app.api.projects.gigachat_service.list_models',new=AsyncMock(side_effect=RuntimeError('GigaChat не настроен'))):
            self.assertEqual(self.client.get('/api/models?provider=gigachat').status_code,503)
            self.assertEqual(self.client.get('/api/auth/me').status_code,200)
        self.assertEqual(self.client.get('/api/models?provider=unknown').status_code,422)

    def test_provider_migration_preserves_existing_history(self):
        # Remove the new columns to recreate the previous schema, keeping actual data.
        self.register()
        project=self.generate()
        with storage.connection() as db:
            db.execute('ALTER TABLE projects DROP COLUMN provider')
            db.execute('ALTER TABLE versions DROP COLUMN provider')
        storage.initialize()
        storage.initialize()
        restored=storage.detail(project['id'],project['user_id'])
        self.assertEqual(restored['provider'],'ollama')
        self.assertEqual(restored['version']['provider'],'ollama')
        self.assertEqual(restored['messages'],project['messages'])
        self.assertEqual(restored['version']['deployment'],project['version']['deployment'])

    def test_archive_contains_only_latest_files_with_utf8_and_nested_paths(self):
        self.register()
        self.engine.return_value=GeneratedProject(project_name='Old',files={'index.html':'old','old.css':'old'})
        project=self.generate()
        files={'index.html':'<html>Привет</html>','assets/style.css':'body {color: green;}','assets/app.js':'console.log("Тест");','тексты/описание.txt':'Описание'}
        self.engine.return_value=GeneratedProject(project_name='Current',files=files)
        project=self.generate(project_id=project['id'])
        before=self.client.get('/api/projects/'+project['id']).json()
        response=self.client.get('/api/projects/'+project['id']+'/download')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.headers['content-type'],'application/zip')
        self.assertIn('attachment; filename="vavicraft-',response.headers['content-disposition'])
        self.assertEqual(response.headers['cache-control'],'no-store')
        with ZipFile(BytesIO(response.content)) as archive:
            self.assertEqual(set(archive.namelist()),set(files))
            self.assertIsNone(archive.testzip())
            for name,content in files.items():
                self.assertEqual(archive.read(name).decode('utf-8'),content)
        self.assertEqual(self.client.get('/api/projects/'+project['id']).json(),before)
        self.assertEqual(self.engine.await_count,2)
        self.assertEqual(self.docker.call_count,2)

    def test_archive_is_available_after_docker_failure_without_another_generation(self):
        self.register()
        self.docker.side_effect=RuntimeError('Docker offline')
        response=self.client.post('/api/projects/generate',json={'prompt':'Create','model':'phi3:mini'})
        project_id=response.json()['detail']['project_id']
        download=self.client.get('/api/projects/'+project_id+'/download')
        self.assertEqual(download.status_code,200)
        with ZipFile(BytesIO(download.content)) as archive:
            self.assertIn('index.html',archive.namelist())
        self.assertEqual(self.engine.await_count,1)
        self.assertEqual(self.docker.call_count,1)

    def test_archive_requires_session_and_a_saved_version(self):
        self.assertEqual(self.client.get('/api/projects/unknown/download').status_code,401)
        user=self.register().json()['user']
        project_id,_=storage.begin_generation(user['id'],None,'New','phi3:mini')
        self.assertEqual(self.client.get('/api/projects/'+project_id+'/download').status_code,409)
        self.assertEqual(self.client.get('/api/projects/missing/download').status_code,404)

    def test_archive_rejects_unsafe_stored_entries(self):
        self.register()
        project=self.generate()
        with storage.connection() as db:
            db.execute('UPDATE versions SET files=? WHERE project_id=?',(json.dumps({'files':{'index.html':'ok','../outside.txt':'unsafe'}}),project['id']))
        response=self.client.get('/api/projects/'+project['id']+'/download')
        self.assertEqual(response.status_code,409)
        self.assertNotEqual(response.headers['content-type'],'application/zip')

if __name__ == '__main__':
    unittest.main()
