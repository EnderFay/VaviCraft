import asyncio
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock,patch
from uuid import uuid4

import test_accounts
from fastapi.testclient import TestClient
from app import storage,job_storage
from app.main import app
from app.config import settings
from app.services.ai_engine import AIEngine,GeneratedProject


def wait_for(call,predicate,seconds=5):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        value=call()
        if predicate(value):
            return value
        time.sleep(.03)
    raise AssertionError('Background job did not reach expected state')


class BackgroundTests(unittest.TestCase):
    setUp=test_accounts.AccountTests.setUp
    register=test_accounts.AccountTests.register
    generate=test_accounts.AccountTests.generate

    def test_background_returns_immediately_and_keeps_working_after_response(self):
        self.register(); started=threading.Event(); release=threading.Event(); self.addCleanup(release.set)
        async def slow(*args,**kwargs):
            started.set()
            while not release.is_set():
                await asyncio.sleep(.01)
            await kwargs['on_usage']({'input_tokens':10,'output_tokens':20,'total_tokens':30,'state':'reported','actual_model':'phi3:mini'})
            return AIEngine.demo_project('test')
        self.engine.side_effect=slow
        before=time.monotonic()
        response=self.client.post('/api/projects/generate',json={'prompt':'Create','model':'phi3:mini','background':True})
        self.assertEqual(response.status_code,202,response.text)
        self.assertLess(time.monotonic()-before,1)
        project=response.json(); base='/api/projects/'+project['id']
        self.assertIsNotNone(project['job'])
        self.assertTrue(started.wait(3))
        running=self.client.get(base).json()
        self.assertEqual(running['job']['stage'],'generating')
        self.assertEqual(self.client.get('/health').status_code,200)
        self.assertEqual(self.client.patch(base,json={'name':'During generation'}).status_code,409)
        # No long-lived HTTP connection is required for the model call.
        release.set()
        finished=wait_for(lambda:self.client.get(base).json(),lambda value:value['job']['status']=='ready')
        self.assertEqual(finished['status'],'ready')
        self.assertEqual(finished['job']['total_tokens'],30)
        self.assertEqual(self.engine.await_count,1)
        stats=self.client.get(base+'/usage').json()
        self.assertEqual(stats['summary']['total_tokens'],30)

    def test_discussion_persists_advice_without_a_project_version(self):
        self.register()
        project = self.generate()
        base = '/api/projects/' + project['id']
        version = project['version']['id']
        original = self.client.get(base + '/files').json()['files']
        saved = self.client.put(base + '/memory', json={'revision': 0, 'memory': {'goal': 'Private brief'}})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.engine.reset_mock()
        self.docker.reset_mock()
        calls = []

        async def answer(messages, model, usage, *, schema, max_tokens):
            self.assertIsNone(schema)
            calls.append(messages)
            await usage({'state': 'reported', 'input_tokens': 8, 'output_tokens': 2, 'total_tokens': 10})
            return 'Try a single clear primary action.'

        with (
            patch('app.api.projects.settings.DEMO_MODE', False),
            patch('app.api.projects.ai_engine.ollama_response', side_effect=answer),
        ):
            for prompt in ('How can I improve the opening?', 'Where should I put the button?'):
                response = self.client.post(base + '/discuss', json={
                    'prompt': prompt, 'provider': 'ollama', 'model': 'phi3:mini',
                })
                self.assertEqual(response.status_code, 200, response.text)
        self.assertIn('Private brief', calls[0][-1]['content'])
        self.assertEqual(calls[1][1]['content'], 'How can I improve the opening?')
        self.assertEqual(calls[1][2]['content'], 'Try a single clear primary action.')
        self.assertEqual(self.client.get(base).json()['version']['id'], version)
        self.assertEqual(self.client.get(base + '/files').json()['files'], original)
        self.assertEqual(len([row for row in response.json()['messages'] if row['kind'] == 'discussion']), 4)
        self.assertEqual(self.client.get(base + '/usage').json()['summary']['total_tokens'], 20)
        self.engine.assert_not_awaited()
        self.docker.assert_not_called()
        self.register('another@example.com')
        denied = self.client.post(base + '/discuss', json={'prompt': 'test', 'provider': 'ollama', 'model': 'phi3:mini'})
        self.assertEqual(denied.status_code, 404, denied.text)

    def test_reference_image_only_reaches_a_vision_model_and_is_not_in_later_history(self):
        from test_images import ENCODED

        self.register()
        project = self.generate()
        base = '/api/projects/' + project['id']
        prompt = {'prompt': 'Describe the reference', 'model': 'phi3:mini', 'provider': 'ollama'}
        seen = []

        async def answer(messages, *_args, **_kwargs):
            seen.append(messages)
            return 'The reference has a clear focal point.'

        with (
            patch('app.api.projects.settings.DEMO_MODE', False),
            patch('app.api.projects.supports_vision', return_value=False) as vision,
            patch('app.api.projects.ai_engine.ollama_response', side_effect=answer) as model,
        ):
            blocked = self.client.post(base + '/discuss', json={**prompt, 'images': [ENCODED]})
            self.assertEqual(blocked.status_code, 422, blocked.text)
            cloud = self.client.post(base + '/discuss', json={**prompt, 'provider': 'gigachat', 'images': [ENCODED]})
            self.assertEqual(cloud.status_code, 422, cloud.text)
            invalid = self.client.post(base + '/discuss', json={**prompt, 'images': ['invalid payload']})
            self.assertEqual(invalid.status_code, 422, invalid.text)
            self.assertNotIn('invalid payload', invalid.text)
            model.assert_not_awaited()
            vision.return_value = True
            response = self.client.post(base + '/discuss', json={**prompt, 'images': [ENCODED]})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(seen[0][-1]['images'], [ENCODED])
            self.assertNotIn(ENCODED, response.text)
            following = self.client.post(base + '/discuss', json=prompt)
            self.assertEqual(following.status_code, 200, following.text)
            self.assertTrue(all('images' not in message for message in seen[1]))
        self.assertEqual(self.client.get(base).json()['version']['id'], project['version']['id'])

    def test_project_memory_is_private_and_generation_uses_the_queued_snapshot(self):
        self.register()
        project = self.generate()
        base = '/api/projects/' + project['id']
        memory = self.client.get(base + '/memory').json()
        self.assertEqual(memory, {'memory': {}, 'revision': 0})
        version = project['version']['id']
        saved = self.client.put(base + '/memory', json={
            'revision': 0, 'memory': {'goal': '  Initial goal  ', 'constraints': 'Keep the logo'},
        })
        self.assertEqual(saved.json(), {'memory': {'goal': 'Initial goal', 'constraints': 'Keep the logo'}, 'revision': 1})
        self.assertEqual(self.client.get(base).json()['version']['id'], version)
        self.assertEqual(self.client.put(base + '/memory', json={'revision': 0, 'memory': {}}).status_code, 409)
        self.assertEqual(self.client.put(base + '/memory', json={'revision': 1, 'memory': {'goal': 'x' * 801}}).status_code, 422)
        self.engine.reset_mock()
        memory_settings = patch('app.api.projects.settings.DEMO_MODE', False)
        memory_settings.start()
        self.addCleanup(memory_settings.stop)
        with patch.object(job_storage, 'claim_next', return_value=None):
            queued = self.client.post('/api/projects/generate', json={
                'project_id': project['id'], 'prompt': 'Refresh the site', 'background': True,
            })
            self.assertEqual(queued.status_code, 202, queued.text)
            self.assertNotIn('memory', queued.json()['job'])
            changed = self.client.put(base + '/memory', json={
                'revision': 1, 'memory': {'goal': 'Updated goal'},
            })
            self.assertEqual(changed.status_code, 200, changed.text)
            self.engine.assert_not_awaited()
        done = wait_for(lambda: self.client.get(base).json(), lambda data: data['job']['status'] == 'ready')
        self.assertEqual(done['memory'], {'goal': 'Updated goal'})
        sent = self.engine.await_args.args[0]
        self.assertIn('Initial goal', sent)
        self.assertIn('Keep the logo', sent)
        self.assertNotIn('Updated goal', sent)
        self.assertEqual(done['job']['prompt'], 'Refresh the site')
        self.register('another@example.com')
        self.assertEqual(self.client.get(base + '/memory').status_code, 404)
        self.assertEqual(self.client.put(base + '/memory', json={'revision': 2, 'memory': {}}).status_code, 404)

    def test_preserves_provider_diagnostic_with_failed_job(self):
        from app.services.provider_error import ProviderError

        self.register()
        self.engine.side_effect = ProviderError('timeout', 'Provider timed out.')
        response = self.client.post('/api/projects/generate', json={'prompt': 'Coffee', 'background': True})
        self.assertEqual(response.status_code, 202, response.text)
        url = '/api/projects/' + response.json()['id']
        project = wait_for(lambda: self.client.get(url).json(), lambda data: data['job']['status'] == 'failed')
        self.assertEqual(project['job']['diagnostic'], 'timeout')
        self.assertEqual(project['job']['error'], 'Provider timed out.')
        self.engine.assert_awaited_once()

    def test_background_queue_runs_one_model_request_at_a_time(self):
        self.register(); started=threading.Event(); release=threading.Event(); self.addCleanup(release.set)
        async def slow(*args,**kwargs):
            if self.engine.await_count==1:
                started.set()
                while not release.is_set():
                    await asyncio.sleep(.01)
            return AIEngine.demo_project('test')
        self.engine.side_effect=slow
        first=self.client.post('/api/projects/generate',json={'prompt':'First','model':'phi3:mini','background':True}).json()
        self.assertTrue(started.wait(3))
        second=self.client.post('/api/projects/generate',json={'prompt':'Second','model':'phi3:mini','background':True}).json()
        second=self.client.get('/api/projects/'+second['id']).json()
        self.assertEqual(second['job']['status'],'queued')
        self.assertEqual(second['job']['queue_position'],1)
        self.assertEqual(self.engine.await_count,1)
        release.set()
        for project in (first,second):
            wait_for(lambda:self.client.get('/api/projects/'+project['id']).json(),lambda value:value['job']['status']=='ready')
        self.assertEqual(self.engine.await_count,2)

    def test_project_and_job_status_use_one_read_snapshot(self):
        user_id = self.register().json()['user']['id']
        job_id = uuid4().hex
        project_id, _ = storage.begin_generation(user_id, None, 'Create', 'phi3:mini',
                                                 job={'id':job_id,'background':False})
        latest = job_storage.latest

        def fail_before_reading_job(db, requested_project):
            storage.fail(project_id, 'Test failure', job_id)
            return latest(db, requested_project)

        with patch.object(job_storage, 'latest', side_effect=fail_before_reading_job):
            before = storage.detail(project_id, user_id)
        after = storage.detail(project_id, user_id)
        self.assertEqual((before['status'], before['job']['status']), ('generating', 'running'))
        self.assertEqual((after['status'], after['job']['status']), ('failed', 'failed'))

    def test_usage_is_saved_even_when_model_output_is_invalid(self):
        self.register()
        async def invalid(*args,**kwargs):
            await kwargs['on_usage']({'input_tokens':100,'output_tokens':25,'total_tokens':125,'state':'reported'})
            raise ValueError('Invalid output')
        self.engine.side_effect=invalid
        response=self.client.post('/api/projects/generate',json={'prompt':'Create','model':'phi3:mini'})
        self.assertEqual(response.status_code,422)
        project_id=response.json()['detail']['project_id']
        stats=self.client.get('/api/projects/'+project_id+'/usage').json()
        self.assertEqual(stats['summary']['total_tokens'],125)
        self.assertEqual(stats['requests'][0]['status'],'failed')

    def test_unknown_usage_is_not_reported_as_zero_for_a_request(self):
        self.register(); self.engine.side_effect=RuntimeError('Timed out')
        response=self.client.post('/api/projects/generate',json={'prompt':'Create','model':'phi3:mini'})
        project_id=response.json()['detail']['project_id']
        stats=self.client.get('/api/projects/'+project_id+'/usage').json()
        self.assertIsNone(stats['requests'][0]['total_tokens'])
        self.assertEqual(stats['summary']['unknown_requests'],1)

    def test_provider_validation_failure_is_recorded_without_calling_the_model(self):
        self.register()
        response=self.client.post('/api/projects/generate',json={'prompt':'Create','model':'missing','background':True})
        self.assertEqual(response.status_code,202)
        project=wait_for(lambda:self.client.get('/api/projects/'+response.json()['id']).json(),lambda value:value['job']['status']=='failed')
        self.assertEqual(project['job']['usage_state'],'not_sent')
        self.engine.assert_not_awaited()

    def test_files_and_usage_are_private_and_version_scoped(self):
        self.register()
        self.engine.return_value=GeneratedProject(project_name='First',files={'index.html':'<script>example()</script>','css/main.css':'body{}'})
        first=self.generate()
        self.engine.return_value=GeneratedProject(project_name='Second',files={'index.html':'new'})
        current=self.generate(project_id=first['id'])
        base='/api/projects/'+first['id']
        files=self.client.get(base+f"/files?version_id={first['version']['id']}").json()
        self.assertEqual(files['files']['index.html'],'<script>example()</script>')
        self.assertEqual(self.client.get(base+'/files').json()['files']['index.html'],'new')
        other=self.generate()
        self.assertEqual(self.client.get(base+f"/files?version_id={other['version']['id']}").status_code,404)
        self.client.post('/api/auth/logout');self.register('other@example.com')
        self.assertEqual(self.client.get(base+'/files').status_code,404)
        self.assertEqual(self.client.get(base+'/usage').status_code,404)
        self.client.post('/api/auth/logout')
        self.assertEqual(self.client.get(base+'/files').status_code,401)


class QueueRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        handle=patch.object(settings,'SQLITE_PATH',str(Path(self.temp.name)/'test.db'));handle.start();self.addCleanup(handle.stop)
        storage.initialize()
        self.user=storage.register('Test','queue@example.invalid','Test-password-2026')

    def test_queued_job_survives_initialization_and_is_executed_once(self):
        job_id=uuid4().hex
        project_id,_=storage.begin_generation(self.user['id'],None,'Queued','phi3:mini',job={'id':job_id,'background':True})
        storage.initialize()
        self.assertEqual(storage.detail(project_id,self.user['id'])['job']['status'],'queued')
        with patch('app.api.projects.provider_models',new=AsyncMock(return_value={'models':['phi3:mini']})), \
             patch('app.api.projects.ai_engine.generate_code',new=AsyncMock(return_value=AIEngine.demo_project('test'))) as generate, \
             patch('app.api.projects.ai_engine.save_project_to_disk',return_value=str(Path(self.temp.name)/'site')), \
             patch('app.api.projects.docker_orchestrator.start_container',return_value={'url':'http://localhost:45678'}):
            with TestClient(app):
                wait_for(lambda:job_storage.get(job_id),lambda value:value['status']=='ready')
            self.assertEqual(generate.await_count,1)

    def test_interrupted_request_is_not_automatically_repeated(self):
        job_id=uuid4().hex
        project_id,_=storage.begin_generation(self.user['id'],None,'Running','phi3:mini',job={'id':job_id,'background':False})
        job_storage.stage(job_id,'generating')
        storage.initialize()
        self.assertEqual(job_storage.get(job_id)['status'],'interrupted')
        self.assertEqual(storage.detail(project_id,self.user['id'])['status'],'failed')
        self.assertIsNone(job_storage.get(job_id)['total_tokens'])
        with patch('app.api.projects.ai_engine.generate_code',new=AsyncMock()) as generate:
            with TestClient(app):
                time.sleep(.6)
            generate.assert_not_awaited()
