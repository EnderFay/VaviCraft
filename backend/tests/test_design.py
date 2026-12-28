import json
import unittest
from io import BytesIO
from zipfile import ZipFile
from unittest.mock import patch

import test_accounts
from app import storage
from app.services.design import apply_design, PROJECT_STYLES, START
from app.services.site_editor import PROJECT_STYLE_MARKER
from app.services.visual_editor import Document, edit_element


class DesignTests(unittest.TestCase):
    setUp=test_accounts.AccountTests.setUp
    register=test_accounts.AccountTests.register
    generate=test_accounts.AccountTests.generate

    def setup_project(self):
        self.register()
        project=self.generate()
        self.engine.reset_mock(); self.catalog.reset_mock(); self.docker.reset_mock()
        return project,'/api/projects/'+project['id']

    def test_changes_are_versioned_exported_and_used_for_next_ai_context(self):
        first,base=self.setup_project()
        old=self.client.get(base+'/files').json()['files']
        usage=self.client.get(base+'/usage').json()
        response=self.client.post(base+'/design',json={'base_version_id':first['version']['id'],'background':'#E2F3EA','font':'georgia','radius':16})
        self.assertEqual(response.status_code,200,response.text)
        changed=response.json()
        self.assertNotEqual(changed['version']['id'],first['version']['id'])
        self.assertEqual(changed['version']['design'],{'background':'#e2f3ea','font':'georgia','radius':16})
        self.engine.assert_not_awaited(); self.catalog.assert_not_awaited()
        self.assertEqual(self.client.get(base+'/usage').json(),usage)
        self.assertEqual(self.client.get(base+f"/files?version_id={first['version']['id']}").json()['files'],old)
        files=self.client.get(base+'/files').json()['files']
        self.assertIn('background: #e2f3ea !important',files['index.html'])
        self.assertIn('Georgia',files['index.html'])
        self.assertIn('border-radius: 16px',files['index.html'])
        for name,content in old.items():
            if name!='index.html':
                self.assertEqual(files[name],content)
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            self.assertIn(START,archive.read('index.html').decode())
        history=self.client.get(base+'/versions').json()['versions']
        self.assertIsNotNone(history[0]['design'])
        self.generate(project_id=first['id'],prompt='Continue editing')
        self.assertIn(START,self.engine.call_args.args[1][1]['content'])

    def test_reapply_is_noop_reset_and_restore_keep_original(self):
        first,base=self.setup_project()
        edited=self.client.post(base+'/design',json={'base_version_id':first['version']['id'],'background':'#e2f3ea'}).json()
        again=self.client.post(base+'/design',json={'base_version_id':edited['version']['id'],'background':'#e2f3ea'})
        self.assertEqual(again.status_code,200,again.text)
        self.assertEqual(again.json()['version']['id'],edited['version']['id'])
        reset=self.client.post(base+'/design',json={'base_version_id':edited['version']['id']})
        self.assertEqual(reset.status_code,200,reset.text)
        self.assertNotIn(START,self.client.get(base+'/files').json()['files']['index.html'])
        restored=self.client.post(base+f"/versions/{first['version']['id']}/restore")
        self.assertEqual(restored.status_code,200,restored.text)
        self.assertEqual(restored.json()['version']['id'],first['version']['id'])
        self.engine.assert_not_awaited()

    def test_stopped_project_stays_stopped_without_docker(self):
        first,base=self.setup_project()
        storage.finish_operation(first['id'],'stopped')
        response=self.client.post(base+'/design',json={'base_version_id':first['version']['id'],'radius':0})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['status'],'stopped')
        self.assertIsNone(response.json()['version']['deployment'])
        self.docker.assert_not_called(); self.engine.assert_not_awaited()

    def test_docker_failure_keeps_edited_files(self):
        first,base=self.setup_project()
        self.docker.side_effect=RuntimeError('Docker offline')
        response=self.client.post(base+'/design',json={'base_version_id':first['version']['id'],'font':'arial'})
        self.assertEqual(response.status_code,503,response.text)
        self.assertIn('Arial',self.client.get(base+'/files').json()['files']['index.html'])
        self.assertEqual(self.client.get(base).json()['status'],'failed')
        self.engine.assert_not_awaited()

    def test_private_locked_stale_and_invalid_requests_do_not_write(self):
        first,base=self.setup_project()
        version=first['version']['id']
        for fields in ({'background':'red; } body{display:none}'},{'font':'url(https://example.com)'},{'radius':True},{'radius':-1},{'radius':999}):
            response=self.client.post(base+'/design',json={'base_version_id':version,**fields})
            self.assertEqual(response.status_code,422,response.text)
        self.assertEqual(self.client.post(base+'/design',json={'base_version_id':version+1,'font':'arial'}).status_code,409)
        storage.finish_operation(first['id'],'generating')
        self.assertEqual(self.client.post(base+'/design',json={'base_version_id':version,'font':'arial'}).status_code,409)
        storage.finish_operation(first['id'],'ready')
        self.client.post('/api/auth/logout'); self.register('other@example.com')
        self.assertEqual(self.client.post(base+'/design',json={'base_version_id':version,'font':'arial'}).status_code,404)
        with storage.connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM versions').fetchone()[0],1)
        self.engine.assert_not_awaited(); self.docker.assert_not_called()

    def test_project_styles_version_all_pages_and_follow_new_pages(self):
        project,base=self.setup_project()
        version=project['version']['id']
        added=self.client.post(base+'/pages',json={'base_version_id':version,'action':'create','name':'pages/about.html'})
        self.assertEqual(added.status_code,200,added.text)
        version=added.json()['project']['version']['id']
        original=self.client.get(base+'/files').json()['files']
        settings={
            'background':'#F0EEDD','text':'#222222','accent':'#385578','font':'arial','heading_font':'georgia',
            'heading_sizes':{'h1':36,'h6':12},'section_padding':24,'gap':0,'radius':18,
            'shadow':'soft','button_style':'outline',
        }
        changed=self.client.post(base+'/project-styles',json={'base_version_id':version,**settings})
        self.assertEqual(changed.status_code,200,changed.text)
        project_version=changed.json()['version']
        files=self.client.get(base+'/files').json()['files']
        for page in ('index.html','pages/about.html'):
            self.assertEqual(files[page].count(PROJECT_STYLE_MARKER),1)
            for css in ('--vavicraft-project-background: #f0eedd','--vavicraft-project-h1-size: 36px',
                        '--vavicraft-project-gap: 0px','padding-block:', 'box-shadow:', 'background: transparent'):
                self.assertIn(css,files[page])
        self.assertEqual(self.client.get(base+f'/files?version_id={version}').json()['files'],original)
        self.assertEqual(project_version['design'][PROJECT_STYLES]['background'],'#f0eedd')
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            self.assertIn(PROJECT_STYLE_MARKER,archive.read('pages/about.html').decode())
        again=self.client.post(base+'/project-styles',json={'base_version_id':project_version['id'],**settings})
        self.assertEqual(again.json()['version']['id'],project_version['id'])
        local=self.client.post(base+'/design',json={'base_version_id':project_version['id'],'font':'mono'})
        self.assertEqual(local.status_code,200,local.text)
        self.assertIn(PROJECT_STYLES,local.json()['version']['design'])
        added=self.client.post(base+'/pages',json={
            'base_version_id':local.json()['version']['id'],'action':'create','name':'later.html',
        })
        self.assertEqual(added.status_code,200,added.text)
        self.assertIn(PROJECT_STYLE_MARKER,self.client.get(base+'/files').json()['files']['later.html'])
        reset=self.client.post(base+'/project-styles',json={'base_version_id':added.json()['project']['version']['id']})
        self.assertEqual(reset.status_code,200,reset.text)
        files=self.client.get(base+'/files').json()['files']
        self.assertTrue(all(PROJECT_STYLE_MARKER not in source for source in files.values()))
        self.assertEqual(files['pages/about.html'],original['pages/about.html'])
        self.assertIn('Consolas',files['index.html'])
        restored=self.client.post(base+f"/versions/{project_version['id']}/restore")
        self.assertEqual(restored.status_code,200,restored.text)
        self.assertIn(PROJECT_STYLE_MARKER,self.client.get(base+'/files').json()['files']['index.html'])
        self.engine.assert_not_awaited()
        self.generate(project_id=project['id'],prompt='Continue editing')
        self.assertIn(PROJECT_STYLE_MARKER,self.client.get(base+'/files').json()['files']['index.html'])

    def test_project_styles_validate_fields_and_version(self):
        project,base=self.setup_project()
        version=project['version']['id']
        for fields in ({'heading_sizes':{'h7':40}},{'heading_sizes':{'h1':True}},{'section_padding':-1},
                       {'button_style':'solid; color:red'},{'gap':2.5},{'page':'else.html'}):
            rejected=self.client.post(base+'/project-styles',json={'base_version_id':version,**fields})
            self.assertEqual(rejected.status_code,422,rejected.text)
        rejected=self.client.post(base+'/project-styles',json={'base_version_id':version+1,'radius':0})
        self.assertEqual(rejected.status_code,409,rejected.text)
        self.assertEqual(self.client.get(base).json()['version']['id'],version)


class DesignTransformTests(unittest.TestCase):
    def test_reset_preserves_authored_declarations_and_child_overrides(self):
        source = """<h1 style="background-image:url('data:image/svg+xml;svg'); color: red"><span>One</span>
            <em style="font-size: 15px !important">Two</em></h1>"""
        changed = edit_element(source,0,{'font_size':34})
        self.assertIn('font-size: 34px !important',dict(Document(changed).nodes[1]['attrs'])['style'])
        self.assertIn('font-size: 15px !important',dict(Document(changed).nodes[2]['attrs'])['style'])
        reset = edit_element(changed,0,{},reset_styles=['font_size','color'])
        self.assertNotIn('font-size: 34px',reset)
        self.assertIn('font-size: 15px !important',reset)
        self.assertIn('background-image:url(',reset)
        self.assertIn('svg+xml;svg',reset)
        self.assertNotIn('color: red',reset)

    def test_override_replaces_only_own_block_and_reset_restores_styles(self):
        original={'index.html':'<html><head><style>body {color: black}</style></head><body>Hello</body></html>','app.js':'console.log("keep")'}
        first=apply_design(original,{'background':'#e2f3ea'})
        second=apply_design(first,{'font':'system'})
        self.assertEqual(second['index.html'].count(START),1)
        self.assertNotIn('#e2f3ea',second['index.html'])
        reset=apply_design(second,{})
        self.assertNotIn(START,reset['index.html'])
        self.assertIn('<style>body {color: black}</style>',reset['index.html'])
        self.assertEqual(reset['app.js'],original['app.js'])
        self.assertNotIn(START,original['index.html'])
