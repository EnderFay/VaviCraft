import json
import unittest
from io import BytesIO
from zipfile import ZipFile
import test_accounts
from app import storage
from app.services.ai_engine import GeneratedProject
from app.services.visual_editor import Document, edit_element, inspect_page

FIRST='<!doctype html><html><head><title>Главная</title></head><body><button id="one" style="padding: 10px">First</button><button id="two">Second</button><a href="pages/other.html">Other</a></body></html>'
SECOND='<html><head><title>Другая &amp; страница</title></head><body><h1>Другая</h1><button>Only here</button></body></html>'


class VisualEditorTests(unittest.TestCase):
    setUp=test_accounts.AccountTests.setUp
    register=test_accounts.AccountTests.register
    generate=test_accounts.AccountTests.generate

    def setup_project(self):
        self.register()
        self.engine.return_value=GeneratedProject(project_name='Pages',files={'index.html':FIRST,'pages/other.html':SECOND,'assets/style.css':'button{color:black}'})
        project=self.generate();self.engine.reset_mock();self.catalog.reset_mock()
        return project,'/api/projects/'+project['id']

    def button_id(self,source=FIRST):
        return next(node['id'] for node in Document(source).nodes if node['tag']=='button')

    def test_pages_listing_modes_and_export_do_not_leak_editor_markup(self):
        project,base=self.setup_project()
        response=self.client.get(base+'/editor?mode=edit&page=pages/other.html')
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertEqual([item['path'] for item in data['pages']],['index.html','pages/other.html'])
        self.assertEqual(data['pages'][1]['title'],'Другая & страница')
        self.assertIn('data-vavicraft-node',data['html'])
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            self.assertNotIn(b'data-vavicraft-node',archive.read('index.html'))
        self.engine.assert_not_awaited();self.catalog.assert_not_awaited()

    def test_page_design_is_independent_and_persists_both_pages(self):
        project,base=self.setup_project()
        first=self.client.post(base+'/design',json={'base_version_id':project['version']['id'],'page':'index.html','background':'#eeeeee'}).json()
        second=self.client.post(base+'/design',json={'base_version_id':first['version']['id'],'page':'pages/other.html','background':'#aabbcc','font':'arial'})
        self.assertEqual(second.status_code,200,second.text)
        files=self.client.get(base+'/files').json()['files']
        self.assertIn('#eeeeee',files['index.html']);self.assertNotIn('#aabbcc',files['index.html'])
        self.assertIn('#aabbcc',files['pages/other.html']);self.assertNotIn('#eeeeee',files['pages/other.html'])
        self.assertEqual(self.client.get(base+'/editor?page=pages/other.html').json()['design']['font'],'arial')
        self.assertEqual(self.client.get(base+'/editor').json()['design']['background'],'#eeeeee')
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            self.assertIn(b'#aabbcc',archive.read('pages/other.html'))
        self.engine.assert_not_awaited();self.catalog.assert_not_awaited()

    def test_selected_element_only_text_escaping_and_history(self):
        project,base=self.setup_project()
        usage=self.client.get(base+'/usage').json()
        response=self.client.post(base+'/elements',json={'base_version_id':project['version']['id'],'page':'index.html','node_id':self.button_id(),'styles':{'radius':24,'background':'#123456','color':'#ffffff'},'text':'Hello <script>alert(1)</script>'})
        self.assertEqual(response.status_code,200,response.text)
        files=self.client.get(base+'/files').json()['files']
        self.assertIn('border-radius: 24px',files['index.html']);self.assertIn('padding: 10px',files['index.html'])
        self.assertIn('&lt;script&gt;',files['index.html'])
        self.assertIn('<button id="two">Second</button>',files['index.html'])
        self.assertEqual(files['pages/other.html'],SECOND)
        self.assertNotIn('data-vavicraft-node',files['index.html'])
        old=self.client.get(base+f"/files?version_id={project['version']['id']}").json()['files']
        self.assertEqual(old['index.html'],FIRST)
        self.assertEqual(self.client.get(base+'/usage').json(),usage)
        self.engine.assert_not_awaited();self.catalog.assert_not_awaited()

    def test_element_on_second_page_and_stale_selection(self):
        project,base=self.setup_project()
        payload={'base_version_id':project['version']['id'],'page':'pages/other.html','node_id':self.button_id(SECOND),'styles':{'font':'georgia','font_size':22}}
        response=self.client.post(base+'/elements',json=payload)
        self.assertEqual(response.status_code,200,response.text)
        files=self.client.get(base+'/files').json()['files']
        self.assertEqual(files['index.html'],FIRST);self.assertIn('Georgia',files['pages/other.html'])
        self.assertEqual(self.client.post(base+'/elements',json=payload).status_code,409)

    def test_legacy_global_rounding_retired_only_on_edited_page(self):
        project,base=self.setup_project()
        legacy=self.client.post(base+'/design',json={'base_version_id':project['version']['id'],'radius':16,'background':'#aabbcc'}).json()
        source=self.client.get(base+'/files').json()['files']['index.html']
        response=self.client.post(base+'/elements',json={'base_version_id':legacy['version']['id'],'page':'index.html','node_id':self.button_id(source),'styles':{'radius':8}})
        self.assertEqual(response.status_code,200,response.text)
        files=self.client.get(base+'/files').json()['files']
        self.assertNotIn('border-radius: 16px',files['index.html'])
        self.assertIn('border-radius: 8px',files['index.html']);self.assertIn('#aabbcc',files['index.html'])
        self.assertIn('<button id="two">Second</button>',files['index.html'])

    def test_private_missing_invalid_and_locked_requests(self):
        project,base=self.setup_project()
        payload={'base_version_id':project['version']['id'],'page':'index.html','node_id':self.button_id(),'styles':{'radius':8}}
        self.assertEqual(self.client.get(base+'/editor?page=../secret.html').status_code,404)
        self.assertEqual(self.client.post(base+'/elements',json={**payload,'node_id':9999}).status_code,422)
        self.assertEqual(self.client.post(base+'/elements',json={**payload,'styles':{'color':'red;display:none'}}).status_code,422)
        self.assertEqual(self.client.get(base).json()['status'],'ready')
        storage.finish_operation(project['id'],'generating')
        self.assertEqual(self.client.post(base+'/elements',json=payload).status_code,409)
        storage.finish_operation(project['id'],'ready')
        self.client.post('/api/auth/logout');self.register('other@example.com')
        self.assertEqual(self.client.get(base+'/editor').status_code,404)
        self.assertEqual(self.client.post(base+'/elements',json=payload).status_code,404)
        self.engine.assert_not_awaited()


class SourceEditorTests(unittest.TestCase):
    def test_container_own_text_changes_without_replacing_nested_button(self):
        source='<div class="page">Главная страница<button onclick="goToSecondPage()">Перейти на вторую страницу</button></div>'
        changed=edit_element(source,0,{},'Новый заголовок')
        self.assertEqual(changed,'<div class="page">Новый заголовок<button onclick="goToSecondPage()">Перейти на вторую страницу</button></div>')

    def test_leaf_div_and_own_text_with_entities_are_editable(self):
        self.assertEqual(edit_element('<div>Hello</div>',0,{},'New & <safe>'),'<div>New &amp; &lt;safe&gt;</div>')
        source='<div>One &amp; two &#33;<a href="second.html">Keep link</a></div>'
        self.assertEqual(edit_element(source,0,{},'New'),'<div>New<a href="second.html">Keep link</a></div>')

    def test_multiple_own_text_fragments_are_not_replaced_as_one(self):
        with self.assertRaises(ValueError):
            edit_element('<div>Before<button>Keep</button>After</div>',0,{},'New')

    def test_edit_preview_disables_javascript_but_test_keeps_it(self):
        source='<html><head><script src="app.js"></script></head><body><button onclick="alert(1)">Click</button></body></html>'
        edit=inspect_page(source,True);test=inspect_page(source,False)
        self.assertNotIn('onclick=',edit);self.assertNotIn('src="app.js"',edit)
        self.assertIn('application/x-vavicraft-disabled',edit)
        self.assertIn('onclick=',test);self.assertIn('src="app.js"',test)
        self.assertEqual([node['tag'] for node in Document(edit).nodes],[node['tag'] for node in Document(source).nodes])

    def test_nested_text_is_preserved_while_button_typography_covers_its_label(self):
        source='<button><span>Label</span></button><button>Sibling</button>'
        changed=edit_element(source,0,{'font':'georgia','radius':8})
        self.assertIn('<span style="font-family: Georgia',changed)
        self.assertIn('<button>Sibling</button>',changed)
        with self.assertRaises(ValueError):
            edit_element(source,0,{},'Replace')
        changed=edit_element(source,1,{},'New label')
        self.assertIn('<span>New label</span>',changed)
