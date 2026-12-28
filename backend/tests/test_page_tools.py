import unittest
from io import BytesIO
from zipfile import ZipFile
import test_accounts
from test_images import ENCODED
from app import storage
from app.services.ai_engine import GeneratedProject
from app.services.visual_editor import Document
from app.services.page_tools import structure, set_metadata, metadata, set_variants

PAGE='<html><head><title>Old</title></head><body><section id="first"><h2 id="heading">First</h2><label for="field">Label</label><input id="field" aria-labelledby="heading"><a href="#heading">Jump</a><button id="cta" style="color:#000000 !important;font-size:20px !important"><span style="color:#000000 !important">Go</span></button></section><section id="second"><p>Second</p></section></body></html>'


class PageToolsTests(unittest.TestCase):
    setUp=test_accounts.AccountTests.setUp
    register=test_accounts.AccountTests.register
    generate=test_accounts.AccountTests.generate

    def setup_project(self):
        self.register();self.engine.return_value=GeneratedProject(project_name='Page tools',files={'index.html':PAGE,'pages/about.html':PAGE})
        project=self.generate();self.engine.reset_mock();self.catalog.reset_mock();storage.finish_operation(project['id'],'stopped');self.docker.reset_mock()
        return project,'/api/projects/'+project['id']

    def node(self,source,id):return next(node['id'] for node in Document(source).nodes if dict(node['attrs']).get('id')==id)

    def test_insert_duplicate_move_and_undo_preserve_ids_and_references(self):
        project,base=self.setup_project();version=project['version']['id'];first=self.node(PAGE,'first')
        copied=self.client.post(base+'/structure',json={'base_version_id':version,'page':'index.html','node_id':first,'action':'duplicate'})
        self.assertEqual(copied.status_code,200,copied.text)
        files=self.client.get(base+'/files').json()['files'];doc=Document(files['index.html']);ids=[dict(node['attrs'])['id'] for node in doc.nodes if dict(node['attrs']).get('id')]
        self.assertEqual(len(ids),len(set(ids)));newfield=next(id for id in ids if id.startswith('field-copy-'))
        self.assertIn('for="'+newfield+'"',files['index.html']);self.assertIn('href="#heading-copy-',files['index.html'])
        moved=self.client.post(base+'/structure',json={'base_version_id':copied.json()['version']['id'],'page':'index.html','node_id':self.node(files['index.html'],'second'),'action':'up'})
        self.assertEqual(moved.status_code,200,moved.text)
        inserted=self.client.post(base+'/structure',json={'base_version_id':moved.json()['version']['id'],'page':'index.html','node_id':first,'action':'insert','kind':'button'})
        self.assertEqual(inserted.status_code,200,inserted.text)
        current=self.client.get(base+'/files').json()['files'];self.assertIn('Новая кнопка',current['index.html']);self.assertEqual(current['pages/about.html'],PAGE)
        undone=self.client.post(base+'/undo-visual',json={'base_version_id':inserted.json()['version']['id']})
        self.assertEqual(undone.status_code,200,undone.text);self.assertNotIn('Новая кнопка',self.client.get(base+'/files').json()['files']['index.html'])
        self.docker.assert_not_called();self.engine.assert_not_awaited()

    def test_variants_preserve_normal_base_zip_and_can_be_reset(self):
        project,base=self.setup_project();version=project['version']['id'];node=self.node(PAGE,'cta')
        changed=self.client.post(base+'/elements',json={'base_version_id':version,'page':'index.html','node_id':node,'mobile':{'font_size':12,'padding_x':8,'hidden':True},'hover':{'color':'#ffffff','background':'#112233'},'focus':{'border_color':'#445566'}})
        self.assertEqual(changed.status_code,200,changed.text);newversion=changed.json()['version']['id']
        options=self.client.get(base+'/element-options',params={'page':'index.html','node_id':node,'version_id':newversion}).json();self.assertEqual(options['mobile']['font_size'],12)
        source=self.client.get(base+'/files').json()['files']['index.html']
        self.assertIn('@media(max-width:600px)',source);self.assertIn(':hover',source);self.assertIn(':focus',source);self.assertIn('display:none',source)
        self.assertIn('font-size:20px !important',source);self.assertIn('<section id="second"><p>Second</p></section>',source)
        normal=self.client.post(base+'/elements',json={'base_version_id':newversion,'page':'index.html','node_id':node,'styles':{'font_size':26}})
        self.assertEqual(normal.status_code,200,normal.text)
        source=self.client.get(base+'/files').json()['files']['index.html'];self.assertIn('font-size:26px !important',source)
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:self.assertEqual(archive.read('index.html').decode(),source)
        reset=self.client.post(base+'/elements',json={'base_version_id':normal.json()['version']['id'],'page':'index.html','node_id':node,'mobile':{},'hover':{},'focus':{}})
        self.assertEqual(reset.status_code,200,reset.text)
        source=self.client.get(base+'/files').json()['files']['index.html'];self.assertNotIn('@media(max-width:600px)',source)

    def test_metadata_nested_favicon_and_escaping(self):
        project,base=self.setup_project();upload=self.client.post(base+'/images',json={'base_version_id':project['version']['id'],'name':'icon.png','content':ENCODED}).json()
        changed=self.client.post(base+'/metadata',json={'base_version_id':upload['project']['version']['id'],'page':'pages/about.html','title':'<New> & title','description':'<script>alert(1)</script>','favicon':upload['path']})
        self.assertEqual(changed.status_code,200,changed.text)
        info=self.client.get(base+'/editor',params={'page':'pages/about.html'}).json()['metadata']
        self.assertEqual(info['title'],'<New> & title');self.assertEqual(info['description'],'<script>alert(1)</script>');self.assertEqual(info['favicon'],'../'+upload['path'])
        files=self.client.get(base+'/files').json()['files'];self.assertIn('&lt;script&gt;',files['pages/about.html']);self.assertEqual(files['index.html'],PAGE)
        nohead=set_metadata('<html><body>Hello</body></html>',{'title':'New','description':'Text'});self.assertEqual(metadata(nohead)['title'],'New')

    def test_device_variants_round_trip_and_validate_layout_targets(self):
        project,base=self.setup_project()
        version=project['version']['id']
        node=self.node(PAGE,'first')
        request={'base_version_id':version,'page':'index.html','node_id':node}
        devices={'desktop':{'font_size':32,'columns':4},'tablet':{'padding_y':10,'columns':2},'mobile':{'columns':1}}
        preview=self.client.post(base+'/elements/preview',json={
            'base_version_id':version,'page':'index.html','edits':[{'node_id':node,**devices}],
        })
        self.assertEqual(preview.status_code,200,preview.text)
        self.assertIn('@media(600px < width < 1024px)',preview.json()['html'])
        for invalid in ({'tablet':{'columns':13}},{'desktop':{'navigation':'row'}},{'hover':{'columns':2}}):
            rejected=self.client.post(base+'/elements',json={**request,**invalid})
            self.assertEqual(rejected.status_code,422,rejected.text)
        changed=self.client.post(base+'/elements',json={**request,**devices})
        self.assertEqual(changed.status_code,200,changed.text)
        version=changed.json()['version']['id']
        options=self.client.get(base+'/element-options',params={'page':'index.html','node_id':node,'version_id':version}).json()
        self.assertEqual({device:options[device] for device in devices},devices)
        reset=self.client.post(base+'/elements',json={**request,'base_version_id':version,'tablet':{}})
        self.assertEqual(reset.status_code,200,reset.text)
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:
            source=archive.read('index.html').decode()
        self.assertIn('@media(min-width:1024px)',source)
        self.assertIn('@media(max-width:600px)',source)
        self.assertNotIn('@media(600px < width < 1024px)',source)

    def test_rejections_and_stale_versions_leave_project_idle(self):
        project,base=self.setup_project();version=project['version']['id'];node=self.node(PAGE,'first')
        for endpoint,payload in [('/structure',{'page':'index.html','node_id':node,'action':'up'}),('/structure',{'page':'index.html','node_id':node,'action':'insert','kind':'image','image_path':'../x.png'}),('/metadata',{'page':'index.html','favicon':'https://example.com/x.png'}),('/elements',{'page':'index.html','node_id':node,'mobile':{'font_size':0}}),('/elements',{'page':'index.html','node_id':node,'hover':{'color':'#112233'}})]:
            response=self.client.post(base+endpoint,json={'base_version_id':version,**payload});self.assertEqual(response.status_code,422,(endpoint,response.text));self.assertEqual(self.client.get(base).json()['status'],'stopped')
        self.assertEqual(self.client.post(base+'/metadata',json={'base_version_id':version+10,'page':'index.html','title':'Stale'}).status_code,409)
        self.client.post('/api/auth/logout');self.register('other@example.com')
        self.assertEqual(self.client.post(base+'/structure',json={'base_version_id':version,'page':'index.html','node_id':node,'action':'duplicate'}).status_code,404)
        self.assertEqual(self.client.get(base+'/element-options',params={'page':'index.html','node_id':node,'version_id':version}).status_code,404)

    def test_unsafe_structures_cannot_be_duplicated(self):
        source='<html><body><section><script>window.x=1</script></section></body></html>'
        with self.assertRaises(ValueError):structure(source,2,'duplicate')

    def test_variants_handle_inline_shorthands_and_duplicate_svg_references(self):
        page='<html><body><button style="padding:20px !important;font:16px Arial !important;border:2px solid black !important;background-color:#ffffff !important">Text</button></body></html>'
        updated=set_variants(page,2,{'mobile':{'font_size':12,'padding_x':4},'hover':{'background':'#000000','border_color':'#123456'}})
        attrs=dict(Document(updated).nodes[2]['attrs']);self.assertNotIn('!important',attrs['style'])
        self.assertIn('padding:20px !important',updated);self.assertIn('font:16px Arial !important',updated)
        svg='<html><body><section><svg><defs><linearGradient id="gradient"></linearGradient></defs><rect fill="url(#gradient)"></rect></svg></section></body></html>'
        copied=structure(svg,2,'duplicate');self.assertIn('url(#gradient-copy-',copied)
