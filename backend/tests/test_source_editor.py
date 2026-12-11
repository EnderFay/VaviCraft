import unittest
from io import BytesIO
from zipfile import ZipFile
import test_accounts
from app import storage
from app.services.ai_engine import GeneratedProject


class SourceEditorTests(unittest.TestCase):
    setUp=test_accounts.AccountTests.setUp
    register=test_accounts.AccountTests.register
    generate=test_accounts.AccountTests.generate

    def setup_project(self):
        self.register()
        self.engine.return_value=GeneratedProject(project_name='Code',files={'index.html':'<html><body>First</body></html>','second.html':'<html>Second</html>','style.css':'body{color:black}','app.js':'console.log(1)'})
        project=self.generate();self.engine.reset_mock();self.catalog.reset_mock()
        return project,'/api/projects/'+project['id']

    def test_multi_file_save_keeps_history_zip_other_pages_and_usage(self):
        project,base=self.setup_project();usage=self.client.get(base+'/usage').json()
        edits={'index.html':'<html><body>New<script src="app.js"></script></body></html>','app.js':'console.log("New")'}
        response=self.client.post(base+'/source',json={'base_version_id':project['version']['id'],'files':edits})
        self.assertEqual(response.status_code,200,response.text)
        self.assertNotEqual(response.json()['version']['id'],project['version']['id'])
        files=self.client.get(base+'/files').json()['files']
        self.assertEqual(files['index.html'],edits['index.html']);self.assertEqual(files['app.js'],edits['app.js'])
        self.assertEqual(files['second.html'],'<html>Second</html>')
        self.assertEqual(self.client.get(base+f"/files?version_id={project['version']['id']}").json()['files']['index.html'],'<html><body>First</body></html>')
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            self.assertEqual(archive.read('app.js').decode(),edits['app.js'])
        self.assertEqual(self.client.get(base+'/usage').json(),usage)
        self.engine.assert_not_awaited();self.catalog.assert_not_awaited()

    def test_stale_foreign_and_invalid_files_do_not_overwrite(self):
        project,base=self.setup_project();version=project['version']['id']
        for files in ({'../.env':'secret'},{'new.html':'new'},{'index.html':'x'*2_000_001},{}):
            self.assertEqual(self.client.post(base+'/source',json={'base_version_id':version,'files':files}).status_code,422)
        self.assertEqual(self.client.post(base+'/source',json={'base_version_id':version+1,'files':{'index.html':'new'}}).status_code,409)
        self.assertEqual(self.client.get(base).json()['status'],'ready')
        self.client.post('/api/auth/logout');self.register('other@example.com')
        self.assertEqual(self.client.post(base+'/source',json={'base_version_id':version,'files':{'index.html':'new'}}).status_code,404)
        self.engine.assert_not_awaited()

    def test_stopped_save_without_docker_and_noop(self):
        project,base=self.setup_project();storage.finish_operation(project['id'],'stopped');self.docker.reset_mock()
        unchanged=self.client.post(base+'/source',json={'base_version_id':project['version']['id'],'files':{'style.css':'body{color:black}'}})
        self.assertEqual(unchanged.status_code,200,unchanged.text)
        self.assertEqual(unchanged.json()['version']['id'],project['version']['id'])
        changed=self.client.post(base+'/source',json={'base_version_id':project['version']['id'],'files':{'style.css':'body{color:red}'}})
        self.assertEqual(changed.status_code,200,changed.text);self.assertEqual(changed.json()['status'],'stopped')
        self.docker.assert_not_called();self.engine.assert_not_awaited()

    def test_code_override_removal_can_be_followed_by_page_design(self):
        project,base=self.setup_project()
        styled=self.client.post(base+'/design',json={'base_version_id':project['version']['id'],'background':'#e2f3ea'}).json()
        changed=self.client.post(base+'/source',json={'base_version_id':styled['version']['id'],'files':{'index.html':'<html><body>Manual</body></html>'}})
        self.assertEqual(changed.status_code,200,changed.text)
        self.assertEqual(self.client.get(base+'/editor').json()['design'],{})
        applied=self.client.post(base+'/design',json={'base_version_id':changed.json()['version']['id'],'background':'#e2f3ea'})
        self.assertEqual(applied.status_code,200,applied.text)
        self.assertIn('#e2f3ea',self.client.get(base+'/files').json()['files']['index.html'])
