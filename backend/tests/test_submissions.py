import csv
from io import BytesIO, StringIO
import unittest
from zipfile import ZipFile

import test_accounts
from app import storage


class SubmissionTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    register = test_accounts.AccountTests.register

    def create_form(self):
        project = self.client.post('/api/projects/from-template', json={'template':'north','name':'Тест'}).json()
        base = '/api/projects/' + project['id']
        outline = self.client.get(base+'/editor?mode=edit').json()['outline']
        body = next(node for node in outline if node['tag']=='body')
        inserted = self.client.post(base+'/structure', json={
            'base_version_id':project['version']['id'], 'node_id':body['id'], 'page':'index.html',
            'action':'insert', 'kind':'contact-form',
        })
        self.assertEqual(inserted.status_code, 200, inserted.text)
        node = next(node for node in self.client.get(base+'/editor?mode=edit').json()['outline'] if node['tag']=='form')
        return base, {'version_id':inserted.json()['version']['id'], 'page':'index.html', 'node_id':node['id'],
                      'name':'  Тест  ', 'email':'test@example.invalid', 'message':'=1+1'}

    def test_submit_validate_rate_limit_and_export(self):
        self.register()
        base, payload = self.create_form()
        route = base+'/submissions'
        self.assertEqual(self.client.post(route,json={**payload,'email':'bad'}).status_code,422)
        self.assertEqual(self.client.post(route,json={**payload,'node_id':9999}).status_code,404)
        self.assertEqual(self.client.post(route,json={**payload,'version_id':payload['version_id']-1}).status_code,409)
        result = self.client.post(route,json=payload)
        self.assertEqual(result.status_code,201,result.text)
        self.assertEqual(self.client.post(route,json=payload).status_code,429)
        rows = self.client.get(route).json()['submissions']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['name'],'Тест')
        exported = self.client.get(route+'/csv')
        [record] = csv.DictReader(StringIO(exported.content.decode('utf-8-sig')))
        self.assertEqual(record['message'],"'=1+1")
        self.assertEqual(record['page'],'index.html')
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            page = archive.read('index.html').decode()
        self.assertIn('<fieldset disabled data-vavicraft-form-fields',page)
        self.assertNotIn('test@example.invalid',page)

    def test_submissions_belong_to_owner_and_are_deleted_with_project(self):
        self.register()
        base, payload = self.create_form()
        route = base+'/submissions'
        self.assertEqual(self.client.post(route,json=payload).status_code,201)
        self.register('another@example.com')
        self.assertEqual(self.client.get(route).status_code,404)
        self.assertEqual(self.client.get(route+'/csv').status_code,404)
        self.assertEqual(self.client.post(route,json=payload).status_code,404)
        self.client.post('/api/auth/login',json={'email':'one@example.com','password':'Test-password-2026'})
        project_id = base.rsplit('/',1)[1]
        owner = self.client.get('/api/auth/me').json()['user']['id']
        storage.begin_operation(project_id,owner,'deleting',None,False)
        storage.delete_project_records(project_id,owner)
        with storage.connection() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM form_submissions').fetchone()[0],0)
