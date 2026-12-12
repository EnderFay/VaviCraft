# Offline contracts for the public gallery, private copies and API defaults.
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import test_accounts
from app.services.ai_engine import AIEngine, GeneratedProject
from app.services.archive import project_archive
from app.services.site_import import import_site


class StudioStartTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    register = test_accounts.AccountTests.register

    def test_gallery_and_private_copy(self):
        templates = self.client.get('/api/templates').json()
        self.assertEqual(len(templates), 4)
        endpoint = '/api/projects/from-template'
        payload = {'name': 'Мой проект', 'template': 'north'}
        self.assertEqual(self.client.post(endpoint, json=payload).status_code, 401)
        self.register()
        for template in templates:
            with self.subTest(template=template['id']):
                self.assertIn('name="viewport"', template['html'])
                result = self.client.post(endpoint, json={**payload, 'template': template['id']})
                self.assertEqual(result.status_code, 201, result.text)
                project = result.json()
                self.assertEqual(project['name'], payload['name'])
                self.assertEqual(project['status'], 'stopped')
                self.assertIsNone(project['job'])
                base = '/api/projects/' + project['id']
                self.assertEqual(len(self.client.get(base + '/versions').json()['versions']), 1)
                self.assertEqual(self.client.get(base + '/check').json()['total'], 0)
                cover = self.client.get('/app/covers/' + template['id'] + '.webp')
                self.assertEqual(cover.headers['content-type'], 'image/webp')
                editor = self.client.get(base + '/editor?mode=edit').json()
                self.assertIn('h1', {node['tag'] for node in editor['outline']})
                archive = self.client.get(base + '/download')
                with ZipFile(BytesIO(archive.content)) as exported:
                    self.assertEqual(exported.read('index.html').decode(), template['html'])
                self.assertEqual(import_site(archive.content)[0], {'index.html': template['html']})
        self.engine.assert_not_called()
        self.docker.assert_not_called()
        self.catalog.assert_not_called()
        self.client.post('/api/auth/logout')
        self.register('another@example.com')
        self.assertEqual(self.client.get(base).status_code, 404)
        self.assertEqual(self.client.get('/api/templates').json(), templates)

    def test_only_bundled_templates_can_be_copied(self):
        self.register()
        for payload, expected in [
            ({'template': 'other', 'name': 'Название'}, 404),
            ({'template': 'coffee', 'name': '  '}, 422),
            ({'template': 'takt', 'name': 'Название', 'html': 'unused'}, 422),
        ]:
            self.assertEqual(self.client.post('/api/projects/from-template', json=payload).status_code, expected)
        self.save.assert_not_called()
        self.assertEqual(self.client.get('/api/projects').json()['projects'], [])

    def test_https_cookie_uses_secure_flag(self):
        self.client.base_url = 'https://testserver'
        session = self.register()
        self.assertIn('Secure', session.headers['set-cookie'])
        self.assertEqual(self.client.get('/api/auth/me').status_code, 200)

    def test_validation_does_not_return_values(self):
        response = self.client.post('/api/auth/login', json={'email': 'abc@example.com', 'password': 'short'})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn('abc@example.com', response.text)
        self.assertNotIn('"short"', response.text)
        issue = response.json()['detail'][0]
        self.assertEqual(set(issue), {'type', 'loc'})
        self.assertEqual(issue['loc'], ['body', 'password'])

    def test_response_policy_includes_errors_and_frontend(self):
        for path in ('/app/', '/api/projects', '/api/templates'):
            response = self.client.get(path)
            self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
            self.assertEqual(response.headers['Referrer-Policy'], 'no-referrer')
            self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
            if path.startswith('/api/'):
                self.assertIn('no-store', response.headers['Cache-Control'])
        self.assertIn('javascript', self.client.get('/app/app.js').headers['Content-Type'])

    def test_size_limits_apply_to_streams_and_fixed_length(self):
        for data in (b' ' * 17000, iter([b' ' * 9000, b' ' * 8000])):
            response = self.client.post('/api/auth/login', content=data, headers={'Content-Type': 'application/json'})
            self.assertEqual(response.status_code, 413, response.text)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')


class SourceLayoutTests(unittest.TestCase):
    def test_disk_and_archive_use_same_layout(self):
        for names in [('Readme.txt', 'README.TXT'), ('style.css', 'Style.css/file.js'), ('nul.txt',), ('file. ',)]:
            with self.subTest(names=names), tempfile.TemporaryDirectory() as root:
                files = {'index.html': 'ok', **dict.fromkeys(names, 'text')}
                with self.assertRaises(ValueError):
                    project_archive(files)
                with self.assertRaises(ValueError):
                    AIEngine().save_project_to_disk(GeneratedProject(project_name='demo', files=files), root)
                self.assertEqual(list(Path(root).iterdir()), [])
