import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi import HTTPException
from app.services.ai_engine import AIEngine, GeneratedProject
from app.services.docker_ops import DockerOrchestrator
from app.config import settings


class ProjectTests(unittest.TestCase):
    def test_json_containing_html_is_not_raw_html(self):
        data = {'project_name': 'Кофейня', 'files': {'index.html': '<html>coffee</html>'}}
        result = AIEngine.parse_response(json.dumps(data))
        self.assertEqual(result.project_name, 'Кофейня')
        self.assertEqual(result.files, data['files'])

    def test_markdown_json_and_html(self):
        for content in ['```json\n{"project_name":"test","files":{"index.html":"ok"}}\n```',
                        '```html\n<!doctype html><html>ok</html>\n```']:
            self.assertIn('index.html', AIEngine.parse_response(content).files)

    def test_explanation_before_json_or_fenced_html(self):
        raw = 'Вот сайт:\n```json\n{"project_name":"test","files":{"index.html":"<html></html>"}}\n```'
        self.assertEqual(AIEngine.parse_response(raw).project_name, 'test')
        raw = 'Готово:\n```html\n<!doctype html><html><body>ok</body></html>\n```'
        self.assertIn('<body>ok</body>', AIEngine.parse_response(raw).files['index.html'])

    def test_incomplete_or_broken_json_is_rejected(self):
        for raw in ['<!doctype html><html><body>unfinished', '{"project_name":"test","files":{"index.html":"<html>broken</html>']:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                AIEngine.parse_response(raw)

    def test_invalid_response_is_error(self):
        with self.assertRaises(ValueError):
            AIEngine.parse_response('Here is your website')

    def test_nested_files_and_independent_versions(self):
        engine = AIEngine()
        project = GeneratedProject(project_name='same', files={'index.html': 'ok', 'css/style.css': 'body{}'})
        with tempfile.TemporaryDirectory() as root:
            first = engine.save_project_to_disk(project, root)
            second = engine.save_project_to_disk(project, root)
            self.assertNotEqual(first, second)
            self.assertEqual((Path(first) / 'css/style.css').read_text(), 'body{}')

    def test_rejects_unsafe_paths_before_writing(self):
        engine = AIEngine()
        for name in ['../outside.txt', '/outside.txt', 'C:\\outside.txt', 'css/../../outside.txt']:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as root:
                with self.assertRaises(ValueError):
                    engine.save_project_to_disk(GeneratedProject(project_name='test', files={'index.html': 'ok', name: 'bad'}), root)
                self.assertEqual(list(Path(root).iterdir()), [])

    def test_requires_index(self):
        with self.assertRaises(ValueError):
            AIEngine().save_project_to_disk(GeneratedProject(project_name='test', files={}))

    def test_demo_escapes_prompt(self):
        result = AIEngine.demo_project('<script>alert(1)</script>')
        self.assertTrue(result.is_demo)
        self.assertIn('&lt;script&gt;', result.files['index.html'])

    def test_docker_reconnects_and_uses_local_port(self):
        client = MagicMock()
        container = client.containers.run.return_value
        container.ports = {'80/tcp': [{'HostPort': '45678'}]}
        container.id = 'test-id'
        container.name = 'vavicraft_app_abc'
        with patch('app.services.docker_ops.docker.DockerClient', return_value=client), \
             patch('app.services.docker_ops.docker.from_env', return_value=client), \
             patch('app.services.docker_ops.urlopen') as request:
            request.return_value.__enter__.return_value.status = 200
            result = DockerOrchestrator().start_container(str(Path('abc').resolve()), 'Сайт с пробелами')
            self.assertEqual(result['port'], 45678)
            self.assertEqual(client.containers.run.call_args.kwargs['name'], 'vavicraft_app_abc')
            self.assertEqual(client.containers.run.call_args.kwargs['ports'], {'80/tcp': ('127.0.0.1', None)})


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_is_passed_to_model(self):
        engine = AIEngine()
        history = [{'role': 'user', 'content': 'old request'}, {'role': 'assistant', 'content': 'previous files'}]
        import httpx
        response = httpx.Response(200, request=httpx.Request('POST','http://localhost:11434/api/chat'), json={'message':{'content':'{"project_name":"test","files":{"index.html":"ok"}}'},'done':True})
        with patch.object(settings, 'DEMO_MODE', False), patch('app.services.ai_engine.httpx.AsyncClient.post', new=AsyncMock(return_value=response)) as create:
            await engine.generate_code('Make green', history, model='second:model')
            payload = create.call_args.kwargs['json']
            self.assertEqual(payload['messages'][1:3], history)
            self.assertEqual(payload['model'], 'second:model')
            self.assertEqual(payload['format']['properties']['files']['required'], ['index.html'])
            self.assertFalse(payload['stream'])

    def test_running_container_is_reused(self):
        orchestrator = DockerOrchestrator()
        orchestrator.client = MagicMock()
        container = orchestrator.client.containers.get.return_value
        container.status = 'running'; container.id = 'saved'; container.name = 'vavicraft_app_site'
        container.ports = {'80/tcp':[{'HostPort':'45678'}]}
        info = {'container_id': 'saved', 'port': 45678, 'url': 'http://localhost:45678'}
        result = orchestrator.ensure_container('site', 'name', json.dumps(info))
        self.assertEqual(result['url'],info['url'])
        self.assertEqual(result['container_id'],info['container_id'])
        orchestrator.client.containers.get.return_value.start.assert_not_called()
        orchestrator.client.containers.run.assert_not_called()

    def test_stopped_container_is_started_with_current_port(self):
        orchestrator = DockerOrchestrator()
        orchestrator.client = MagicMock()
        container = orchestrator.client.containers.get.return_value
        container.status = 'exited'
        container.ports = {'80/tcp':[{'HostPort':'56789'}]}
        info = {'container_id':'saved','port':45678,'url':'http://localhost:45678'}
        result = orchestrator.ensure_container('site','name',json.dumps(info))
        container.start.assert_called_once()
        self.assertEqual(result['url'],'http://localhost:56789')

    def test_removed_container_is_recreated(self):
        import docker
        orchestrator = DockerOrchestrator()
        orchestrator.client = MagicMock()
        orchestrator.client.containers.get.side_effect = docker.errors.NotFound('gone')
        with patch.object(orchestrator,'start_container',return_value={'url':'http://localhost:56789'}) as start:
            result = orchestrator.ensure_container('site','name',json.dumps({'container_id':'saved'}))
            start.assert_called_once_with('site','name')
            self.assertEqual(result['url'],'http://localhost:56789')



if __name__ == '__main__':
    unittest.main()
