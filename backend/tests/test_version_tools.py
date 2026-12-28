import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
import test_accounts
from test_images import ENCODED, PNG
from app import storage
from app.services.ai_engine import GeneratedProject
from app.services.visual_editor import Document
from app.services.version_tools import compare_versions, new_file


class VersionToolTests(unittest.TestCase):
    setUp=test_accounts.AccountTests.setUp
    register=test_accounts.AccountTests.register
    generate=test_accounts.AccountTests.generate

    def setup_project(self):
        self.register()
        page='<html><head><title>Test</title></head><body><picture><source srcset="old.webp"><img src="old.png" srcset="old2.png 2x" alt="Photo"></picture><p>First</p></body></html>'
        self.engine.return_value=GeneratedProject(project_name='Tools',files={'index.html':page,'pages/about.html':page,'styles.css':'body{}'})
        project=self.generate();self.engine.reset_mock();self.catalog.reset_mock()
        storage.finish_operation(project['id'],'stopped');self.docker.reset_mock()
        return project,'/api/projects/'+project['id']

    def test_delete_saved_version_protects_active_and_retains_project(self):
        project, base = self.setup_project()
        original = project['version']['id']
        saved = self.client.post(base+'/source', json={
            'base_version_id': original, 'files': {'styles.css': 'body { color: red }'},
        })
        self.assertEqual(saved.status_code, 200, saved.text)
        active = saved.json()['version']['id']
        with storage.connection() as db:
            path = Path(db.execute('SELECT disk_path FROM versions WHERE id=?', (original,)).fetchone()[0])
        with patch('app.api.projects.docker_orchestrator.remove_project') as remove:
            self.assertEqual(self.client.delete(f'{base}/versions/{active}').status_code, 409)
            remove.assert_not_called()
            removed = self.client.delete(f'{base}/versions/{original}')
            self.assertEqual(removed.status_code, 200, removed.text)
            remove.assert_called_once()
            self.assertEqual([version['id'] for version in remove.call_args.args[1]], [original])
            self.assertEqual(self.client.delete(f'{base}/versions/{original}').status_code, 404)
        self.assertFalse(path.exists())
        self.assertEqual(removed.json()['status'], 'stopped')
        self.assertEqual(removed.json()['version']['id'], active)
        self.assertIsNone(removed.json()['version']['undo_version_id'])
        self.assertEqual(self.client.get(base+'/files').json()['files']['styles.css'], 'body { color: red }')

    def test_code_and_ai_share_history_without_another_generation(self):
        project, base = self.setup_project()
        first = project['version']['id']
        source = self.client.post(base + '/source', json={
            'base_version_id': first, 'files': {'styles.css': 'body { color: red }'},
        })
        self.assertEqual(source.status_code, 200, source.text)
        edited = source.json()['version']
        self.assertEqual(edited['undo_version_id'], first)
        self.engine.return_value = GeneratedProject(project_name='Generated', files={'index.html': '<p>AI</p>'})
        response = self.client.post('/api/projects/generate', json={
            'project_id': project['id'], 'prompt': 'Change the site',
        })
        self.assertEqual(response.status_code, 200, response.text)
        generated = response.json()['version']
        self.assertEqual(generated['undo_version_id'], edited['id'])
        with storage.connection() as db:
            db.execute('UPDATE versions SET undo_version_id=NULL WHERE id=?', (generated['id'],))
        storage.initialize()
        self.assertEqual(self.client.get(base).json()['version']['undo_version_id'], edited['id'])

        def step(direction, current):
            result = self.client.post(base + '/' + direction + '-visual', json={'base_version_id': current})
            self.assertEqual(result.status_code, 200, result.text)
            return result.json()['version']['id']

        current = step('undo', generated['id'])
        self.assertEqual(self.client.get(base + '/files').json()['files']['styles.css'], 'body { color: red }')
        current = step('undo', current)
        self.assertEqual(self.client.get(base + '/files').json()['files']['styles.css'], 'body{}')
        current = step('redo', current)
        current = step('redo', current)
        self.assertEqual(self.client.get(base + '/files').json()['files']['index.html'], '<p>AI</p>')
        self.engine.assert_awaited_once()

    def test_version_snapshot_loads_saved_assets_and_does_not_activate_version(self):
        project, base = self.setup_project()
        version = project['version']['id']
        upload = self.client.post(base + '/images', json={
            'base_version_id': version, 'name': 'photo.png', 'content': ENCODED,
        }).json()
        picture = upload['path']
        version = upload['project']['version']['id']
        response = self.client.post(base + '/source', json={'base_version_id': version, 'files': {
            'pages/about.html': '<link rel="stylesheet" href="../styles.css">'
                f'<img src="../{picture}"><script>dynamicContent()</script><a href="other.html">Link</a>',
            'styles.css': f'body {{ background: url("{picture}"); }}',
        }})
        self.assertEqual(response.status_code, 200, response.text)
        saved = response.json()['version']['id']
        url = base + f'/versions/{saved}/snapshot'
        snapshot = self.client.get(url, params={'page': 'pages/about.html'})
        self.assertEqual(snapshot.status_code, 200, snapshot.text)
        html = snapshot.json()['html']
        self.assertIn('data:text/css;base64,', html)
        self.assertIn('data:image/png;base64,' + ENCODED, html)
        self.assertNotIn('dynamicContent()', html)
        self.assertNotIn('href="other.html"', html)
        self.assertEqual(self.client.get(url, params={'page': 'missing.html'}).status_code, 404)
        self.assertEqual(self.client.get(base).json()['version']['id'], saved)
        self.docker.assert_not_called()

    def test_create_files_pages_zip_limits_stale_and_conflicts(self):
        project,base=self.setup_project();version=project['version']['id']
        for name in ('../x.html','C:/x.js','/x.css','images/a.png','.env','x/../a.html','con.js','aux/test.js','index.html','INDEX.html','styles.css/child.js'):
            response=self.client.post(base+'/files',json={'base_version_id':version,'name':name})
            self.assertEqual(response.status_code,422,(name,response.text))
            self.assertEqual(self.client.get(base).json()['status'],'stopped')
        response=self.client.post(base+'/files',json={'base_version_id':version,'name':'pages/contact.html'})
        self.assertEqual(response.status_code,200,response.text)
        created=response.json();self.assertEqual(created['status'],'stopped')
        files=self.client.get(base+'/files').json()['files'];self.assertIn('<title>contact</title>',files['pages/contact.html'])
        self.assertIn('pages/contact.html',[page['path'] for page in self.client.get(base+'/editor').json()['pages']])
        self.assertNotIn('pages/contact.html',self.client.get(base+f'/files?version_id={version}').json()['files'])
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:self.assertIn('pages/contact.html',archive.namelist())
        self.assertEqual(self.client.post(base+'/files',json={'base_version_id':version,'name':'new.js'}).status_code,409)
        for name in ('new.js','css/new.css'):
            response=self.client.post(base+'/files',json={'base_version_id':created['version']['id'],'name':name})
            self.assertEqual(response.status_code,200,response.text);created=response.json()
        self.docker.assert_not_called();self.engine.assert_not_awaited();self.catalog.assert_not_awaited()
        with self.assertRaises(ValueError):new_file('extra.js',{f'{i}.js':'' for i in range(50)},{})

    def test_replace_nested_picture_undo_and_compare(self):
        project,base=self.setup_project();usage=self.client.get(base+'/usage').json()
        upload=self.client.post(base+'/images',json={'base_version_id':project['version']['id'],'name':'photo.png','content':ENCODED}).json()
        name=upload['path'];version=upload['project']['version']['id']
        files=self.client.get(base+'/files').json()['files'];node=next(n['id'] for n in Document(files['pages/about.html']).nodes if n['tag']=='img')
        changed=self.client.post(base+'/elements',json={'base_version_id':version,'page':'pages/about.html','node_id':node,'image_path':name})
        self.assertEqual(changed.status_code,200,changed.text)
        current=changed.json()['version'];self.assertEqual(current['undo_version_id'],version)
        after=self.client.get(base+'/files').json()['files']
        self.assertIn(f'src="../{name}"',after['pages/about.html']);self.assertNotIn('srcset=',after['pages/about.html'])
        self.assertIn('alt="Photo"',after['pages/about.html']);self.assertEqual(after['index.html'],files['index.html'])
        comparison=self.client.get(base+'/compare',params={'from_version':version,'to_version':current['id']})
        self.assertEqual(comparison.status_code,200,comparison.text)
        self.assertEqual([item['path'] for item in comparison.json()['files']],['pages/about.html'])
        self.assertNotIn(ENCODED,comparison.text)
        stale=self.client.post(base+'/undo-visual',json={'base_version_id':version});self.assertEqual(stale.status_code,409)
        undone=self.client.post(base+'/undo-visual',json={'base_version_id':current['id']})
        self.assertEqual(undone.status_code,200,undone.text);self.assertNotEqual(undone.json()['version']['id'],version)
        self.assertEqual(self.client.get(base+'/files').json()['files'],files)
        self.assertEqual(undone.json()['version']['undo_version_id'],project['version']['id'])
        self.assertEqual(self.client.get(base+'/images').json()['images'][0]['path'],name)
        self.assertEqual(self.client.get(base+'/usage').json(),usage)
        previous=self.client.post(base+'/undo-visual',json={'base_version_id':undone.json()['version']['id']})
        self.assertEqual(previous.status_code,200,previous.text)
        self.assertEqual(self.client.get(base+'/images').json()['images'],[])
        self.assertIsNone(previous.json()['version']['undo_version_id'])
        self.engine.assert_not_awaited();self.docker.assert_not_called()

    def test_delete_used_image_requires_confirmation_preserves_history(self):
        project,base=self.setup_project()
        upload=self.client.post(base+'/images',json={'base_version_id':project['version']['id'],'name':'photo.png','content':ENCODED}).json()
        name=upload['path'];version=upload['project']['version']['id']
        source=self.client.post(base+'/source',json={'base_version_id':version,'files':{'styles.css':f'body{{background:url("{name}?v=1")}}'}}).json()
        version=source['version']['id'];payload={'base_version_id':version,'path':name}
        warning=self.client.request('DELETE',base+'/images',json=payload)
        self.assertEqual(warning.status_code,409,warning.text)
        self.assertEqual(warning.json()['detail']['references'],['styles.css'])
        self.assertEqual(self.client.get(base).json()['status'],'stopped')
        deleted=self.client.request('DELETE',base+'/images',json={**payload,'confirm_used':True})
        self.assertEqual(deleted.status_code,200,deleted.text)
        self.assertEqual(self.client.get(base+'/images').json()['images'],[])
        self.assertEqual(self.client.get(base+'/image',params={'version_id':version,'path':name}).content,PNG)
        comparison=self.client.get(base+'/compare',params={'from_version':version,'to_version':deleted.json()['version']['id']}).json()
        self.assertEqual(comparison['images'],[{'path':name,'kind':'deleted'}])
        self.assertEqual(comparison['files'],[])

    def test_design_history_persists_and_file_creation_can_be_undone(self):
        project,base=self.setup_project();version=project['version']['id']
        design=self.client.post(base+'/design',json={'base_version_id':version,'background':'#ffffff'}).json()
        self.assertEqual(design['version']['undo_version_id'],version)
        storage.initialize()
        self.assertEqual(self.client.get(base).json()['version']['undo_version_id'],version)
        result=self.client.post(base+'/undo-visual',json={'base_version_id':design['version']['id']})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(self.client.get(base+'/editor').json()['design'],{})
        create=self.client.post(base+'/files',json={'base_version_id':result.json()['version']['id'],'name':'new.js'}).json()
        self.assertEqual(create['version']['undo_version_id'],result.json()['version']['id'])

    def test_compare_private_version_scope_and_literal_code(self):
        project,base=self.setup_project();version=project['version']['id']
        self.assertEqual(self.client.get(base+'/compare',params={'from_version':version,'to_version':version+999}).status_code,404)
        other=self.generate();foreign_version=other['version']['id']
        self.assertEqual(self.client.get(base+'/compare',params={'from_version':version,'to_version':foreign_version}).status_code,404)
        self.client.post('/api/auth/logout');self.register('other@example.com')
        self.assertEqual(self.client.get(base+'/compare',params={'from_version':version,'to_version':version}).status_code,404)
        for endpoint,payload in [('/files',{'name':'x.js'}),('/undo-visual',{}),('/elements',{'page':'index.html','node_id':0,'image_path':'images/x.png'})]:
            self.assertEqual(self.client.post(base+endpoint,json={'base_version_id':version,**payload}).status_code,404)
        self.assertEqual(self.client.request('DELETE',base+'/images',json={'base_version_id':version,'path':'images/x.png'}).status_code,404)
        diff=compare_versions({'files':{'index.html':'<script>alert(1)</script>'}},{'files':{'index.html':'<b>Safe</b>','x.js':''}})
        self.assertEqual(len(diff['files']),2);self.assertIn('<script>',diff['files'][0]['diff'])
        self.assertIn('\n+<b>Safe</b>',diff['files'][0]['diff'])
