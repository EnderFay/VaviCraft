import base64
import json
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
import test_accounts
from app import storage
from app.services.ai_engine import GeneratedProject
from app.services.images import asset_entries, decode_image

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
ENCODED = base64.b64encode(PNG).decode()


class ImageTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    register = test_accounts.AccountTests.register
    generate = test_accounts.AccountTests.generate

    def setup_project(self):
        self.register()
        project = self.generate()
        self.engine.reset_mock(); self.catalog.reset_mock()
        return project, '/api/projects/'+project['id']

    def upload(self, base, version, **changes):
        return self.client.post(base+'/images', json={'base_version_id':version,'name':'Моё фото.png','content':ENCODED,**changes})

    def test_upload_zip_disk_history_source_design_restore_and_privacy(self):
        project,base=self.setup_project();old=project['version']['id']
        usage=self.client.get(base+'/usage').json()
        response=self.upload(base,old)
        self.assertEqual(response.status_code,200,response.text)
        uploaded=response.json();version=uploaded['project']['version']['id'];name=uploaded['path']
        listed=self.client.get(base+'/images').json()
        self.assertEqual(listed['images'],[{'path':name,'size':len(PNG),'references':[]}])
        self.assertEqual(self.client.get(base+f'/images?version_id={old}').json()['images'],[])
        raw=self.client.get(base+'/image',params={'path':name,'version_id':version})
        self.assertEqual(raw.content,PNG);self.assertEqual(raw.headers['content-type'],'image/png')
        with storage.connection() as db:
            disk=db.execute('SELECT disk_path FROM versions WHERE id=?',(version,)).fetchone()[0]
        self.assertEqual((Path(disk)/name).read_bytes(),PNG)
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:self.assertEqual(archive.read(name),PNG)
        source=self.client.post(base+'/source',json={'base_version_id':version,'files':{'index.html':f'<html><body><img src="{name}"></body></html>'}})
        self.assertEqual(source.status_code,200,source.text)
        design=self.client.post(base+'/design',json={'base_version_id':source.json()['version']['id'],'background':'#ffffff'})
        self.assertEqual(design.status_code,200,design.text)
        self.assertEqual(self.client.get(base+'/images').json()['images'],[{'path':name,'size':len(PNG),'references':['index.html']}])
        self.assertEqual(self.client.get(base+'/usage').json(),usage)
        self.engine.assert_not_awaited();self.catalog.assert_not_awaited()
        self.assertEqual(self.client.post(base+f'/versions/{old}/restore').status_code,200)
        self.assertEqual(self.client.get(base+'/images').json()['images'],[])
        self.client.post('/api/auth/logout');self.register('other@example.com')
        self.assertEqual(self.client.get(base+'/images').status_code,404)
        self.assertEqual(self.client.get(base+'/image',params={'path':name,'version_id':version}).status_code,404)
        self.assertEqual(self.upload(base,version).status_code,404)

    def test_invalid_stale_stopped_and_docker_failure(self):
        project,base=self.setup_project();version=project['version']['id']
        for content in ('bad!',base64.b64encode(b'<svg onload="alert(1)"></svg>').decode(),''):
            self.assertEqual(self.upload(base,version,content=content).status_code,422)
            self.assertEqual(self.client.get(base).json()['status'],'ready')
        self.assertEqual(self.upload(base,version+1).status_code,409)
        storage.finish_operation(project['id'],'stopped');self.docker.reset_mock()
        response=self.upload(base,version)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['project']['status'],'stopped');self.docker.assert_not_called()
        storage.finish_operation(project['id'],'ready');self.docker.side_effect=RuntimeError('Docker offline')
        response=self.upload(base,response.json()['project']['version']['id'])
        self.assertEqual(response.status_code,503)
        self.assertEqual(len(self.client.get(base+'/images').json()['images']),2)
        self.assertEqual(self.client.get(base+'/download').status_code,200)

    def test_followup_ai_receives_paths_preserves_assets_without_base64(self):
        project,base=self.setup_project()
        uploaded=self.upload(base,project['version']['id']).json()
        self.engine.return_value=GeneratedProject(project_name='Next',files={'index.html':'<html>Next</html>'})
        self.generate(project_id=project['id'])
        history=self.engine.call_args.args[1]
        context=json.loads(history[1]['content'])
        self.assertEqual(context['available_images'],[uploaded['path']]);self.assertNotIn(ENCODED,json.dumps(history))
        self.assertNotIn('assets',context)
        self.assertEqual(self.client.get(base+'/images').json()['images'][0]['path'],uploaded['path'])

    def test_limits_and_paths(self):
        for assets,files in [({'../x.png':ENCODED},{}),({'images/x.png':ENCODED},{'images\\x.png':'text'}),({'images/x.png':ENCODED},{'images':'text'}),({f'images/x{i}.png':ENCODED for i in range(51)}, {})]:
            with self.assertRaises(ValueError):asset_entries(assets,files)
        with self.assertRaises(ValueError):decode_image(base64.b64encode(PNG+b'x'*5_000_000).decode())
        with patch('app.services.images.MAX_ASSET_BYTES',len(PNG)-1):
            with self.assertRaises(ValueError):asset_entries({'images/x.png':ENCODED})
