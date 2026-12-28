import unittest
from io import BytesIO
from zipfile import ZipFile

import test_accounts
from app.services.site_check import check_site
from test_site_tools import make_zip


SOURCE = '''<!doctype html><html><body><header><a href="index.html">Главная</a></header>
<main><h1 id="heading">Старый заголовок</h1><div id="mixed">Старый текст <button>Кнопка</button></div></main>
<footer><a href="#top">Наверх</a></footer></body></html>'''


class EditorUpgradeTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    register = test_accounts.AccountTests.register

    def setup_site(self):
        self.register()
        response = self.client.post('/api/projects/import?name=QA', content=make_zip([
            ('index.html', SOURCE), ('styles.css', 'body{color:black}'), ('other.html', '<h1>Другие правки</h1>'),
        ]))
        self.assertEqual(response.status_code,201,response.text)
        project=response.json()
        return '/api/projects/'+project['id'],project['version']['id']

    def files(self, base):
        return self.client.get(base+'/files').json()['files']

    def test_preview_is_read_only_and_batch_saves_one_version(self):
        base, version = self.setup_site()
        outline = self.client.get(base+'/editor?mode=edit').json()['outline']
        ids = {node['name']: node['id'] for node in outline if node['name']}
        payload = {'base_version_id':version,'page':'index.html','edits':[
            {'node_id':ids['heading'],'text':'Новый <текст>','styles':{'font_size':30},'mobile':{'font_size':20}},
            {'node_id':ids['mixed'],'text':'Оставь кнопку ','styles':{'color':'#181818'}},
        ]}
        preview = self.client.post(base+'/elements/preview',json=payload)
        self.assertEqual(preview.status_code,200,preview.text)
        self.assertIn('Новый &lt;текст&gt;',preview.json()['html'])
        self.assertIn('@media(max-width:600px)',preview.json()['html'])
        self.assertIn('Оставь кнопку <button',preview.json()['html'])
        self.assertEqual(self.files(base)['index.html'],SOURCE)
        self.assertEqual(len(self.client.get(base+'/versions').json()['versions']),1)
        invalid = {**payload,'edits':payload['edits']+[{'node_id':5000,'text':'Bad'}]}
        self.assertEqual(self.client.post(base+'/elements/batch',json=invalid).status_code,422)
        saved = self.client.post(base+'/elements/batch',json=payload)
        self.assertEqual(saved.status_code,200,saved.text)
        materialized = self.files(base)['index.html']
        self.assertIn('Новый &lt;текст&gt;',materialized)
        self.assertIn('Оставь кнопку <button',materialized)
        self.assertNotIn('data-vavicraft-edit-',materialized)
        self.assertNotIn('data-vavicraft-node=',materialized)
        self.assertEqual(len(self.client.get(base+'/versions').json()['versions']),2)
        self.assertEqual(self.client.post(base+'/elements/preview',json=payload).status_code,409)
        self.docker.assert_not_called()

    def test_restore_one_file_preserves_other_changes_and_undo(self):
        base, version = self.setup_site()
        modified = self.client.post(base+'/source',json={'base_version_id':version,'files':{
            'styles.css':'body{color:red}', 'other.html':'<h1>Новая другая страница</h1>',
        }}).json()['version']['id']
        payload={'base_version_id':modified,'source_version_id':version,'path':'styles.css'}
        restored = self.client.post(base+'/restore-file',json=payload)
        self.assertEqual(restored.status_code,200,restored.text)
        self.assertEqual(self.files(base)['styles.css'],'body{color:black}')
        self.assertEqual(self.files(base)['other.html'],'<h1>Новая другая страница</h1>')
        current = restored.json()['version']['id']
        self.assertEqual(self.client.post(base+'/restore-file',json=payload).status_code,409)
        undo = self.client.post(base+'/undo-visual',json={'base_version_id':current})
        self.assertEqual(undo.status_code,200,undo.text)
        self.assertEqual(self.files(base)['styles.css'],'body{color:red}')
        deleted = self.client.post(base+'/pages',json={'base_version_id':undo.json()['version']['id'],
                                                          'action':'delete','page':'other.html','confirm':True})
        self.assertEqual(deleted.status_code,200,deleted.text)
        restored_page = self.client.post(base+'/restore-file',json={
            'base_version_id':deleted.json()['project']['version']['id'],'source_version_id':version,'path':'other.html'})
        self.assertEqual(restored_page.status_code,200,restored_page.text)
        self.assertEqual(self.files(base)['other.html'],'<h1>Другие правки</h1>')

    def test_page_template_copies_shared_regions_with_relative_links(self):
        base, version = self.setup_site()
        created = self.client.post(base+'/pages',json={'base_version_id':version,'action':'create',
            'name':'pages/services.html','template':'services','shared_source':'index.html'})
        self.assertEqual(created.status_code,200,created.text)
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            page = archive.read('pages/services.html').decode()
        self.assertIn('<title>Услуги</title>',page)
        self.assertIn('<h2>Первая услуга</h2>',page)
        self.assertIn('href="../index.html"',page)
        self.assertIn('<footer>',page)

    def test_audit_reports_accessibility_hints_and_ignores_labelled_controls(self):
        html = '''<html lang="ru"><head><title>Проверка</title><meta name="description" content="Проверка"></head>
        <body style="background:#fff;color:#ddd"><p>Проверьте контраст</p>
        <img src="poster.png"><img src="poster.png" alt="">
        <button><svg></svg></button><button aria-label="Закрыть"><svg></svg></button>
        <span hidden id="label">Выбрать</span><button aria-labelledby="label"><svg></svg></button>
        <div hidden><img src="poster.png"><button></button></div></body></html>'''
        result = check_site({'index.html':html}, {'poster.png':None})
        self.assertEqual([issue['kind'] for issue in result['issues']],['low_contrast','missing_alt','unnamed_button'])
        self.assertTrue(all(isinstance(issue['node_id'],int) for issue in result['issues']))
