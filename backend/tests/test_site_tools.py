import base64
from io import BytesIO
import stat
import unittest
from zipfile import ZipFile, ZipInfo

import test_accounts
from test_images import PNG
from app.services.site_check import HEAVY_IMAGE_BYTES, check_site
from app.services.page_tools import metadata, set_metadata
from app.services.site_import import import_site


def make_zip(entries):
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return stream.getvalue()


def page_with_metadata(title, content):
    return ('<!doctype html><html lang="ru"><head><title>'+title+'</title>'
            '<meta name="description" content="Описание страницы"></head><body>'+content+'</body></html>')


class SiteToolsTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    register = test_accounts.AccountTests.register

    def import_project(self, entries, name='Мой сайт'):
        return self.client.post('/api/projects/import', params={'name': name}, content=make_zip(entries))

    def test_import_remains_stopped_and_round_trips_nested_paths(self):
        self.register()
        page = page_with_metadata('Главная', '<link rel="stylesheet" href="css/main.css"><img src="media/Моё фото.PNG" alt="Пример"><a href="pages/details.html">Перейти</a>')
        entries = [('site/index.html', page), ('site/pages/details.html', page_with_metadata('Детали', '')),
                   ('site/css/main.css', 'body{background:url("../media/Моё фото.PNG")}'), ('site/media/Моё фото.PNG', PNG)]
        response = self.import_project(entries)
        self.assertEqual(response.status_code, 201, response.text)
        project = response.json()
        self.assertEqual(project['status'], 'stopped')
        base = '/api/projects/' + project['id']
        version = project['version']['id']
        self.assertEqual(self.client.get(base+'/check').json(), {'total': 0, 'issues': []})
        report = self.client.get(base+'/check', params={'version_id': version, 'include_pages': True}).json()
        self.assertEqual(report, {'total': 0, 'issues': [], 'pages': ['index.html', 'pages/details.html']})
        image = self.client.get(base+'/image', params={'version_id': version, 'path': 'media/Моё фото.PNG'})
        self.assertEqual(image.content, PNG)
        self.assertEqual(image.headers['Content-Type'], 'image/png')
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            self.assertEqual(archive.read('media/Моё фото.PNG'), PNG)
            self.assertEqual(archive.read('index.html').decode(), page)
        self.docker.assert_not_called()
        self.engine.assert_not_awaited()

    def test_invalid_import_does_not_create_project(self):
        self.register()
        link = ZipInfo('symlink.html')
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for entry in [('..\\escape.js', ''), ('../escape.js', ''), ('INDEX.HTML', ''),
                      ('index.html/file.js', ''), (link, 'index.html'), ('picture.png', b'not a PNG')]:
            with self.subTest(entry=entry[0]):
                response = self.import_project([('index.html', '<h1>Test</h1>'), entry])
                self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.client.get('/api/projects').json(), {'projects': []})
        self.save.assert_not_called()
        self.assertRaises(ValueError, import_site, make_zip([('site', ''), ('site/index.html', '<html></html>')]))

    def test_outline_hidden_nodes_palette_block_delete_and_undo(self):
        self.register()
        page = '<html><body><main id="root"><p id="hidden" hidden>Hidden</p></main></body></html>'
        project = self.import_project([('index.html', page), ('other.html', page), ('unselected.html', page)]).json()
        base = '/api/projects/' + project['id']
        start = project['version']['id']
        nodes = self.client.get(base+'/editor?mode=edit').json()['outline']
        self.assertEqual([(node['tag'], node['depth']) for node in nodes], [('body', 0), ('main', 1), ('p', 2)])
        result = self.client.post(base+'/palette', json={'base_version_id': start, 'pages': ['index.html','other.html'],
                                                       'background': '#ddeecc', 'text': '#221144', 'accent': '#6600aa', 'font': 'georgia'})
        self.assertEqual(result.status_code, 200, result.text)
        palette_version = result.json()['version']['id']
        files = self.client.get(base+'/files').json()['files']
        self.assertEqual(files['index.html'], files['other.html'])
        self.assertEqual(files['unselected.html'], page)
        self.assertIn('data-vavicraft-palette', files['index.html'])
        payload = {'base_version_id': palette_version, 'page': 'index.html', 'node_id': nodes[-1]['id'], 'action': 'delete'}
        self.assertEqual(self.client.post(base+'/structure', json=payload).status_code, 422)
        removed = self.client.post(base+'/structure', json={**payload,'confirm':True})
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertNotIn('Hidden', self.client.get(base+'/files').json()['files']['index.html'])
        undo = self.client.post(base+'/undo-visual', json={'base_version_id':removed.json()['version']['id']})
        self.assertEqual(undo.status_code, 200, undo.text)
        self.assertIn('Hidden', self.client.get(base+'/files').json()['files']['index.html'])
        inserted = self.client.post(base+'/structure', json={**payload,'action':'insert','kind':'gallery','base_version_id':undo.json()['version']['id']})
        self.assertEqual(inserted.status_code, 200, inserted.text)
        self.assertIn('alt="Фото 1"', self.client.get(base+'/files').json()['files']['index.html'])

    def test_check_reports_broken_files_anchors_and_duplicate_ids(self):
        files = {
            'index.html': page_with_metadata('Главная', '<a href="pages/about.html#ok">Good</a><a href="pages/about.html#wrong">Anchor</a>'
                          '<a href="missing.html">Bad</a><a href="https://example.invalid/">Skip</a>'
                          '<img src="missing.png" srcset="media/ok.png 1x, missing-2x.png 2x" alt="">'),
            'pages/about.html': page_with_metadata('О нас', '<h1 id="ok">Hello</h1><p id="ok">Again</p>'),
            'css/main.css': 'p{background:url(../media/ok.png)}a{background:url(missing.svg)}'
        }
        result = check_site(files, {'media/ok.png': ''})
        self.assertEqual(result['total'], 6)
        self.assertEqual({item['value'] for item in result['issues']},
                         {'ok','pages/about.html#wrong','missing.html','missing.png','missing-2x.png','missing.svg'})

    def test_check_expands_accessibility_seo_and_image_findings(self):
        source = ('<!doctype html><html><head><title> Главная </title></head><body>'
                  '<input placeholder="Без подписи"><label for="person">Имя</label><input id="person">'
                  '<label>Город<select><option>Москва</option></select></label>'
                  '<input type="hidden"><label><select><option>Это не подпись</option></select></label>'
                  '<img srcset="small.png 1x, big.png 2x" alt=""><img src="big.png" alt=""></body></html>')
        files = {'index.html':source, 'other.html':page_with_metadata('главная', ''),
                 'css/main.css':'body{background:url(../big.png)}'}
        images = {name:base64.b64encode(bytes(size)).decode() for name, size in
                  [('small.png', HEAVY_IMAGE_BYTES), ('big.png', HEAVY_IMAGE_BYTES+1), ('unused.png', HEAVY_IMAGE_BYTES+2)]}
        issues = check_site(files, images)['issues']
        self.assertCountEqual([issue['kind'] for issue in issues],
                              ['missing_language', 'unnamed_field', 'unnamed_field', 'seo_description',
                               'seo_duplicate_title', 'heavy_image', 'heavy_image'])
        self.assertEqual({issue['file'] for issue in issues if issue['kind']=='heavy_image'}, {'index.html','css/main.css'})
        self.assertEqual({issue['value'] for issue in issues if issue['kind']=='heavy_image'}, {'big.png'})

    def test_page_metadata_fix_leaves_svg_title_and_preserves_doctype(self):
        svg = '<svg><title>Иконка</title></svg>'
        source = '<!doctype html>' + svg
        issue = next(item for item in check_site({'index.html': source}, {})['issues'] if item['kind']=='seo_title')
        self.assertEqual(issue['fix'], 'title')
        fixed = set_metadata(source, {'title': 'Заголовок <1>'})
        self.assertTrue(fixed.startswith('<!doctype html>'))
        self.assertIn(svg, fixed)
        self.assertEqual(metadata(fixed)['title'], 'Заголовок <1>')
