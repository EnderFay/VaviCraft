from io import BytesIO
import unittest
from zipfile import ZipFile

import test_accounts
from test_site_tools import make_zip
from app.services.page_management import apply_shared


HOME = '''<!doctype html><html><head><title>Home</title></head><body>
<div><header id="site-head"><a href="pages/team.html?from=home&amp;mode=1#bio">Team</a>
<button data-vavicraft-href="pages/team.html">Team button</button><img src="images/logo.png"></header></div>
<main><article><header>Article only</header></article><a href="/pages/team.html#bio">Absolute</a></main>
<footer><a href="#top">Top</a></footer></body></html>'''
TEAM = '''<!doctype html><html><head><title>Team</title></head><body>
<header>Old header</header><article><header>Keep article header</header></article>
<main id="bio"><a href="#bio">Current anchor</a><a href="team.html?q=one#bio">Self link</a></main></body></html>'''
OTHER = '''<html><head><base href="/pages/"></head><body><a href="team.html#bio">Team</a></body></html>'''


class PageManagementTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    register = test_accounts.AccountTests.register

    def setup_site(self):
        self.register()
        response = self.client.post('/api/projects/import?name=QA', content=make_zip([
            ('index.html', HOME), ('pages/team.html', TEAM), ('other.html', OTHER),
            ('main.css', '/* comment\nwith url(no.png) */\na{background:url(missing.png)}'),
        ]))
        self.assertEqual(response.status_code, 201, response.text)
        return '/api/projects/'+response.json()['id'], response.json()['version']['id']

    def files(self, base):
        return self.client.get(base+'/files').json()['files']

    def page(self, base, version, action, **values):
        return self.client.post(base+'/pages', json={'base_version_id': version,'action':action,**values})

    def step(self, base, version, direction):
        answer = self.client.post(base+'/'+direction+'-visual', json={'base_version_id': version})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()['version']

    def test_page_lifecycle_rewrites_refs_and_lists_referrers(self):
        base, version = self.setup_site()
        self.assertEqual(self.page(base,version,'rename',page='index.html',name='other.htm').status_code,422)
        self.assertEqual(self.page(base,version,'delete',page='pages/team.html').status_code,422)
        renamed = self.page(base,version,'rename',page='pages/team.html',name='people.htm')
        self.assertEqual(renamed.status_code,200,renamed.text)
        self.assertEqual(renamed.json()['updated_links'], 4)
        version = renamed.json()['project']['version']['id']
        files = self.files(base)
        self.assertIn('pages/people.htm?from=home&amp;mode=1#bio', files['index.html'])
        self.assertIn('href="/pages/people.htm#bio"', files['index.html'])
        self.assertIn('data-vavicraft-href="pages/people.htm"', files['index.html'])
        self.assertIn('href="people.htm#bio"', files['other.html'])
        self.assertIn('href="people.htm?q=one#bio"', files['pages/people.htm'])
        self.assertIn('href="#bio"', files['pages/people.htm'])
        refs = self.client.get(base+'/pages/references',params={'version_id':version,'page':'pages/people.htm'}).json()
        self.assertEqual(refs['references'], [{'page':'index.html','count':3},{'page':'other.html','count':1}])
        copy = self.page(base,version,'duplicate',page='pages/people.htm',name='copy.html').json()
        self.assertEqual(self.files(base)['pages/copy.html'],files['pages/people.htm'])
        deleted = self.page(base,copy['project']['version']['id'],'delete',page='pages/people.htm',confirm=True)
        self.assertEqual(deleted.status_code,200,deleted.text)
        self.assertNotIn('pages/people.htm', self.files(base))
        created = self.page(base,deleted.json()['project']['version']['id'],'create',name='new/hello.html')
        self.assertEqual(created.status_code,200,created.text)
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            self.assertIn(b'<h1>hello</h1>',archive.read('new/hello.html'))
        self.docker.assert_not_called()

    def test_shared_regions_rebase_links_and_preserve_article_header(self):
        base, version = self.setup_site()
        response = self.client.post(base+'/shared-regions',json={'base_version_id':version,'source':'index.html',
                                                                  'pages':['pages/team.html'],'regions':['header','footer']})
        self.assertEqual(response.status_code,200,response.text)
        changed = self.files(base)['pages/team.html']
        self.assertIn('id="site-head"',changed)
        self.assertIn('href="team.html?from=home&amp;mode=1#bio"',changed)
        self.assertIn('data-vavicraft-href="team.html"',changed)
        self.assertIn('src="../images/logo.png"',changed)
        self.assertIn('data-vavicraft-navigation="1"',changed)
        self.assertIn('<header>Keep article header</header>',changed)
        self.assertNotIn('Old header',changed)
        self.assertIn('<footer><a href="#top">Top</a></footer>',changed)
        self.assertEqual(self.files(base)['index.html'],HOME)
        self.step(base,response.json()['version']['id'],'undo')
        self.assertEqual(self.files(base)['pages/team.html'],TEAM)

    def test_undo_redo_navigation_and_branching(self):
        base, original = self.setup_site()
        a = self.page(base,original,'create',name='a.html').json()['project']['version']['id']
        b = self.page(base,a,'create',name='b.html').json()['project']['version']['id']
        one = self.step(base,b,'undo')
        two = self.step(base,one['id'],'undo')
        self.assertIsNone(two['undo_version_id'])
        self.assertNotIn('a.html',self.files(base))
        forward = self.step(base,two['id'],'redo')
        self.assertIn('a.html',self.files(base))
        self.assertNotIn('b.html',self.files(base))
        newest = self.step(base,forward['id'],'redo')
        self.assertIsNone(newest['redo_version_id'])
        self.assertIn('b.html',self.files(base))
        back = self.step(base,newest['id'],'undo')
        branch = self.page(base,back['id'],'create',name='c.html').json()['project']['version']
        self.assertIsNone(branch['redo_version_id'])
        self.assertEqual(self.client.post(base+'/undo-visual',json={'base_version_id':back['id']}).status_code,409)
        self.assertIn('c.html',self.files(base))

    def test_report_has_locators_for_page_nodes_and_stylesheet_lines(self):
        base, version = self.setup_site()
        report = self.client.get(base+'/check',params={'version_id':version}).json()['issues']
        css = next(issue for issue in report if issue['file']=='main.css')
        self.assertEqual(css['line'],3)
        self.assertIsNone(css['node_id'])
        image = next(issue for issue in report if issue['kind']=='image')
        tree = self.client.get(base+'/editor',params={'version_id':version,'mode':'edit'}).json()['outline']
        self.assertEqual(next(node for node in tree if node['id']==image['node_id'])['tag'],'img')

    def test_shared_regions_support_fragments_and_external_source_base(self):
        source = '<base href="https://example.invalid/docs/"><header><img src="logo.png"><a href="#top">Top</a></header><footer>End</footer>'
        files = {'index.html':source,'other.html':'<!doctype html><title>Page</title><h1>Article</h1>'}
        updated = apply_shared(files,'index.html',['other.html'],['header','footer'])['other.html']
        self.assertIn('src="https://example.invalid/docs/logo.png"', updated)
        self.assertLess(updated.index('</title>'),updated.index('<header>'))
        self.assertLess(updated.index('</header>'),updated.index('<h1>'))
        self.assertLess(updated.index('</h1>'),updated.index('<footer>'))
