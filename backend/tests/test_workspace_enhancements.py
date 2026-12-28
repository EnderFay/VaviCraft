from io import BytesIO
import unittest
from zipfile import ZipFile

import test_accounts
from test_site_tools import make_zip


MAIN = '''<!doctype html><html><body>
<section id="first"><h1 id="heading">Главная</h1><a href="#heading">Якорь</a><img src="a.png"></section>
<section id="second"><a id="broken" href="missing.html">Открыть</a></section>
<section id="third">Третья секция</section></body></html>'''
OTHER = '<!doctype html><html><body><main>Другая страница</main></body></html>'


class WorkspaceEnhancementTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    register = test_accounts.AccountTests.register

    def site(self):
        self.register()
        response = self.client.post('/api/projects/import?name=QA',content=make_zip([
            ('index.html',MAIN),('nested/about.html',OTHER),
        ]))
        self.assertEqual(response.status_code,201,response.text)
        project = response.json()
        return '/api/projects/'+project['id'],project['version']['id']

    def node(self, base, page, name=None, tag=None):
        response = self.client.get(base+'/editor',params={'page':page,'mode':'edit'})
        self.assertEqual(response.status_code,200,response.text)
        return next(item['id'] for item in response.json()['outline']
                    if (item['name']==name if name is not None else item['tag']==tag))

    def files(self, base):
        return self.client.get(base+'/files').json()['files']

    def test_project_styles_follow_a_linked_component_after_reset(self):
        base,version=self.site()
        version=self.save_block(base,version,True)['project']['version']['id']
        components=self.client.get(base+'/blocks',params={'version_id':version}).json()['components']
        version=self.place(base,version,components[0]['id'],True)
        version=self.client.post(base+'/project-styles',json={
            'base_version_id':version,'heading_sizes':{'h1':36},
        }).json()['version']['id']
        node_id=self.node(base,'index.html','heading')
        edited=self.client.post(base+'/elements',json={
            'base_version_id':version,'page':'index.html','node_id':node_id,'styles':{'font_size':42},
        })
        self.assertEqual(edited.status_code,200,edited.text)
        for source in self.files(base).values():
            self.assertIn('font-size: 42px !important',source)
            self.assertIn('--vavicraft-project-h1-size: 36px',source)
        reset=self.client.post(base+'/elements',json={
            'base_version_id':edited.json()['version']['id'],'page':'index.html','node_id':node_id,
            'reset_styles':['font_size'],
        })
        self.assertEqual(reset.status_code,200,reset.text)
        updated=self.client.post(base+'/project-styles',json={
            'base_version_id':reset.json()['version']['id'],'heading_sizes':{'h1':48},
        })
        self.assertEqual(updated.status_code,200,updated.text)
        for source in self.files(base).values():
            self.assertNotIn('font-size: 42px !important',source)
            self.assertIn('--vavicraft-project-h1-size: 48px',source)

    def save_block(self, base, version, linked):
        response = self.client.post(base+'/blocks',json={
            'base_version_id':version,'page':'index.html','node_id':self.node(base,'index.html','first'),
            'label':'Карточка','linked':linked,
        })
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def place(self, base, version, identifier, linked, page='nested/about.html', tag='body', replace=False):
        response = self.client.post(base+'/blocks/place',json={
            'base_version_id':version,'page':page,'node_id':self.node(base,page,tag=tag),
            'block_id':identifier,'linked':linked,'replace':replace,
        })
        self.assertEqual(response.status_code,200,response.text)
        return response.json()['version']['id']

    def test_tree_move_preserves_children_and_rejects_incompatible_target(self):
        base,version = self.site()
        request = {'base_version_id':version,'page':'index.html','action':'move','position':'after',
                   'node_id':self.node(base,'index.html','first'),'target_id':self.node(base,'index.html','third')}
        invalid = {**request,'position':'inside','target_id':self.node(base,'index.html','broken')}
        self.assertEqual(self.client.post(base+'/structure',json=invalid).status_code,422)
        moved = self.client.post(base+'/structure',json=request)
        self.assertEqual(moved.status_code,200,moved.text)
        result = self.files(base)['index.html']
        self.assertLess(result.index('id="third"'),result.index('id="first"'))
        self.assertIn('<h1 id="heading">Главная</h1><a href="#heading">',result)

    def test_move_across_containers_is_one_reversible_version(self):
        base, version = self.site()
        source = self.node(base, 'index.html', 'first')
        target = self.node(base, 'index.html', 'second')
        descendant = self.node(base, 'index.html', 'heading')
        destinations = self.client.get(base+'/move-targets', params={
            'version_id': version, 'page': 'index.html', 'node_id': source,
        }).json()
        self.assertIn('inside', destinations[str(target)])
        self.assertNotIn(str(source), destinations)
        self.assertNotIn(str(descendant), destinations)
        request = {'base_version_id': version, 'page': 'index.html', 'action': 'move',
                   'position': 'inside', 'node_id': source, 'target_id': target}
        for invalid in (source, descendant):
            self.assertEqual(self.client.post(base+'/structure', json={**request, 'target_id': invalid}).status_code, 422)
        moved = self.client.post(base+'/structure', json=request)
        self.assertEqual(moved.status_code, 200, moved.text)
        markup = '<section id="first"><h1 id="heading">Главная</h1><a href="#heading">Якорь</a><img src="a.png"></section>'
        expected = MAIN.replace(markup, '').replace('Открыть</a></section>', 'Открыть</a>'+markup+'</section>')
        self.assertEqual(self.files(base), {'index.html': expected, 'nested/about.html': OTHER})
        self.assertEqual(len(self.client.get(base+'/versions').json()['versions']), 2)
        self.assertEqual(self.client.post(base+'/structure', json=request).status_code, 409)
        undone = self.client.post(base+'/undo-visual', json={'base_version_id': moved.json()['version']['id']})
        self.assertEqual(undone.status_code, 200, undone.text)
        self.assertEqual(self.files(base)['index.html'], MAIN)
        redone = self.client.post(base+'/redo-visual', json={'base_version_id': undone.json()['version']['id']})
        self.assertEqual(redone.status_code, 200, redone.text)
        self.assertEqual(self.files(base)['index.html'], expected)

    def test_library_snapshot_is_independent_and_uses_relative_paths(self):
        base,version = self.site()
        block = self.save_block(base,version,False)['block']
        self.assertEqual(len(self.client.get(base+'/versions').json()['versions']),1)
        self.place(base,version,block['id'],False)
        result = self.files(base)['nested/about.html']
        self.assertIn('src="../a.png"',result)
        self.assertIn('href="#heading-copy-',result)
        self.assertNotIn('data-vavicraft-component',result)
        self.assertEqual(self.files(base)['index.html'],MAIN)

    def test_quick_insert_saves_text_and_upload_as_undoable_edits(self):
        base, version = self.site()
        page = 'nested/about.html'
        parent = self.node(base, page, tag='main')
        insert = {'base_version_id': version, 'page': page, 'action': 'insert'}
        added = self.client.post(base+'/structure', json={
            **insert, 'kind': 'text', 'node_id': parent, 'placement': 'inside', 'text_tag': 'h2', 'text': '<Новый>\nтекст',
        })
        self.assertEqual(added.status_code, 200, added.text)
        text_version = added.json()['version']['id']
        source = self.files(base)[page]
        self.assertIn('<h2 style="white-space:pre-wrap">&lt;Новый&gt;\nтекст</h2>\n</main>', source)
        payload = {
            **insert, 'base_version_id': text_version, 'kind': 'image', 'placement': 'page', 'alt': 'Лого "1"',
            'upload': {'name': 'logo.gif','content': 'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'},
        }
        self.assertEqual(self.client.post(base+'/structure',json={**payload,'base_version_id':version}).status_code,409)
        uploaded = self.client.post(base+'/structure', json=payload)
        self.assertEqual(uploaded.status_code, 200, uploaded.text)
        image_version = uploaded.json()['version']['id']
        assets = self.client.get(base+'/images').json()['images']
        self.assertEqual(len(assets), 1)
        html = self.files(base)[page]
        self.assertIn(f'src="../{assets[0]["path"]}" alt="Лого &quot;1&quot;"', html)
        self.assertLess(html.index('</main>'), html.index('<img '))
        self.assertEqual(len(self.client.get(base+'/versions').json()['versions']),3)
        styled = self.client.post(base+'/elements',json={
            'base_version_id':image_version, 'page':page, 'node_id':self.node(base,page,tag='img'),
            'alt':'', 'styles':{'width_percent':65,'margin_y':20,'shadow':'soft','opacity':80,'object_fit':'cover'},
        })
        self.assertEqual(styled.status_code,200,styled.text)
        html = self.files(base)[page]
        for part in ('width: 65%','margin-top: 20px','box-shadow:','opacity: 0.8','object-fit: cover','alt=""'):
            self.assertIn(part,html)
        undone = self.client.post(base+'/undo-visual',json={'base_version_id':styled.json()['version']['id']})
        self.assertEqual(undone.status_code,200,undone.text)
        undone = self.client.post(base+'/undo-visual',json={'base_version_id':undone.json()['version']['id']})
        self.assertEqual(undone.status_code,200,undone.text)
        self.assertEqual(self.files(base)[page],source)
        self.assertEqual(self.client.get(base+'/images').json()['images'],[])

    def test_source_updates_linked_copies_and_undo_on_both_pages(self):
        base,version = self.site()
        version = self.save_block(base,version,True)['project']['version']['id']
        listed = self.client.get(base+'/blocks',params={'version_id':version}).json()['components']
        version = self.place(base,version,listed[0]['id'],True,tag='main',replace=True)
        before = self.files(base)['nested/about.html']
        self.assertNotIn('Другая страница',before)
        payload = {'base_version_id':version,'page':'index.html','node_id':self.node(base,'index.html','heading'),'text':'Общий заголовок'}
        changed = self.client.post(base+'/elements',json=payload)
        self.assertEqual(changed.status_code,200,changed.text)
        self.assertIn('Общий заголовок',self.files(base)['index.html'])
        child = self.files(base)['nested/about.html']
        self.assertIn('Общий заголовок',child)
        self.assertIn('src="../a.png"',child)
        current = changed.json()['version']['id']
        readonly = self.client.post(base+'/elements',json={
            'base_version_id':current,'page':'nested/about.html',
            'node_id':self.node(base,'nested/about.html',tag='h1'),'text':'Direct',
        })
        self.assertEqual(readonly.status_code,422,readonly.text)
        direct_code = self.client.post(base+'/source',json={
            'base_version_id':current,'files':{'nested/about.html':child.replace('Общий заголовок','Direct')},
        })
        self.assertEqual(direct_code.status_code,422,direct_code.text)
        deleted = self.client.post(base+'/structure',json={
            'base_version_id':current,'page':'index.html','action':'delete','confirm':True,'node_id':self.node(base,'index.html','first'),
        })
        self.assertEqual(deleted.status_code,422,deleted.text)
        undone = self.client.post(base+'/undo-visual',json={'base_version_id':current})
        self.assertEqual(undone.status_code,200,undone.text)
        self.assertEqual(self.files(base)['nested/about.html'],before)
        self.assertIn('Главная',self.files(base)['index.html'])

        restored = undone.json()['version']['id']
        moves = {'base_version_id': restored, 'action': 'move', 'position': 'inside'}
        copy_edit = self.client.post(base+'/structure', json={
            **moves, 'page': 'nested/about.html',
            'node_id': self.node(base, 'nested/about.html', tag='h1'),
            'target_id': self.node(base, 'nested/about.html', tag='body'),
        })
        self.assertEqual(copy_edit.status_code, 422, copy_edit.text)
        moved = self.client.post(base+'/structure', json={
            **moves, 'page': 'index.html', 'node_id': self.node(base, 'index.html', 'first'),
            'target_id': self.node(base, 'index.html', 'third'),
        })
        self.assertEqual(moved.status_code, 200, moved.text)
        version = moved.json()['version']['id']
        components = self.client.get(base+'/blocks', params={'version_id': version}).json()['components']
        self.assertEqual(components[0]['node_id'], self.node(base, 'index.html', 'first'))
        self.assertEqual(self.files(base)['nested/about.html'], before)

    def test_report_fixes_and_version_label(self):
        base,original = self.site()
        items = self.client.get(base+'/check').json()['issues']
        alt = next(item for item in items if item.get('fix')=='alt')
        saved = self.client.post(base+'/check/fix',json={
            'base_version_id':original,'page':alt['file'],'node_id':alt['node_id'],'kind':'alt','value':'Картинка <1>',
        })
        self.assertEqual(saved.status_code,200,saved.text)
        version = saved.json()['version']['id']
        report = self.client.get(base+'/check').json()['issues']
        self.assertFalse(any(item['kind']=='missing_alt' for item in report))
        issue = next(item for item in report if item.get('fix')=='link')
        fixed = self.client.post(base+'/check/fix',json={
            'base_version_id':version,'page':issue['file'],'node_id':issue['node_id'],'kind':'link','value':'nested/about.html',
        })
        self.assertEqual(fixed.status_code,200,fixed.text)
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            source = archive.read('index.html').decode()
        self.assertIn('href="nested/about.html"',source)
        self.assertIn('alt="Картинка &lt;1&gt;"',source)
        tagged = self.client.patch(base+f'/versions/{original}',json={'label':'  Перед редизайном  '})
        self.assertEqual(tagged.json(),{'label':'Перед редизайном'})
        history = self.client.get(base+'/versions').json()['versions']
        self.assertEqual(len(history),3)
        self.assertEqual(history[-1]['label'],'Перед редизайном')
        self.client.post('/api/auth/logout')
        self.register('other@example.com')
        self.assertEqual(self.client.patch(base+f'/versions/{original}',json={'label':'Чужая'}).status_code,404)
