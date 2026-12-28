import json
import unittest
from unittest.mock import patch
from io import BytesIO
from zipfile import ZipFile
import test_accounts
from app import storage
from app.services.ai_engine import GeneratedProject
from app.services.visual_editor import Document, edit_element, inspect_page, validate_link

PAGE='''<html><body><form><button id="one" type="submit" class="cta" onclick="window.original=true"><span>First</span></button><button id="two">Second</button></form><a href="old.html" id="link">Link</a><p>Paragraph</p></body></html>'''


class ElementFormatTests(unittest.TestCase):
    setUp=test_accounts.AccountTests.setUp
    register=test_accounts.AccountTests.register
    generate=test_accounts.AccountTests.generate

    def setup_project(self):
        self.register();self.engine.return_value=GeneratedProject(project_name='Format',files={'index.html':PAGE,'pages/other.html':PAGE})
        project=self.generate();self.engine.reset_mock();self.catalog.reset_mock()
        storage.finish_operation(project['id'],'stopped');self.docker.reset_mock()
        return project,'/api/projects/'+project['id']

    def test_ai_element_suggestion_changes_only_target_and_records_usage(self):
        project, base = self.setup_project()
        version = project['version']['id']
        target = {'base_version_id': version, 'page': 'index.html', 'node_id': 5}
        request = {**target, 'prompt': 'Change the text and make this button purple.',
                   'provider': 'ollama', 'model': 'phi3:mini'}

        async def respond(messages, model, on_usage, **options):
            self.assertEqual(model, 'phi3:mini')
            self.assertIn('Second', messages[1]['content'])
            self.assertNotIn('First', messages[1]['content'])
            self.assertNotIn('window.original', messages[1]['content'])
            self.assertNotIn('layout', str(options['schema']))
            await on_usage({'state': 'reported', 'input_tokens': 10, 'output_tokens': 6, 'total_tokens': 16})
            return '{"text":"<New>","styles":{"background":"#9050da"}}'

        with (
            patch('app.api.projects.settings.DEMO_MODE', False),
            patch('app.api.projects.ai_engine.ollama_response', side_effect=respond) as adapter,
        ):
            proposal = self.client.post(base + '/element-suggestion', json=request)
        self.assertEqual(proposal.status_code, 200, proposal.text)
        adapter.assert_awaited_once()
        data = proposal.json()
        self.assertIn('&lt;New&gt;', data['html'])
        self.assertEqual(self.client.get(base).json()['version']['id'], version)
        self.assertEqual(self.client.get(base + '/files').json()['files']['index.html'], PAGE)
        self.assertEqual(self.client.get(base + '/usage').json()['summary']['total_tokens'], 16)
        apply_url = base + '/element-suggestion/apply'
        invalid = self.client.post(apply_url, json={**target, 'changes': {'styles': {'layout': 'grid'}}})
        self.assertEqual(invalid.status_code, 422, invalid.text)
        apply = self.client.post(apply_url, json={**target, 'changes': data['changes']})
        self.assertEqual(apply.status_code, 200, apply.text)
        after = self.client.get(base + '/files').json()['files']
        expected = PAGE.replace('<button id="two">Second</button>',
                                '<button id="two" style="background: #9050da !important">&lt;New&gt;</button>')
        self.assertEqual(after['index.html'], expected)
        self.assertEqual(after['pages/other.html'], PAGE)
        self.assertEqual(apply.json()['version']['undo_version_id'], version)
        retry = self.client.post(apply_url, json={**target, 'changes': data['changes']})
        self.assertEqual(retry.status_code, 409, retry.text)

    def test_section_suggestion_batches_targets_and_rejects_outside_or_duplicate_edits(self):
        project, base = self.setup_project()
        page = ('<html><body><section><h1>Hero</h1><p>Lead</p><button>Open</button></section>'
                '<section><h2>Outside scope</h2></section></body></html>')
        changed = self.client.post(base + '/source', json={
            'base_version_id': project['version']['id'], 'files': {'index.html': page},
        })
        self.assertEqual(changed.status_code, 200, changed.text)
        version = changed.json()['version']['id']
        nodes = Document(page).nodes
        root = next(node for node in nodes if node['tag'] == 'section')['id']
        heading = next(node for node in nodes if node['tag'] == 'h1')['id']
        button = next(node for node in nodes if node['tag'] == 'button')['id']
        outside = next(node for node in nodes if node['tag'] == 'h2')['id']
        target = {'base_version_id': version, 'page': 'index.html', 'node_id': root, 'scope': 'section'}
        request = {**target, 'prompt': 'Change the heading and button', 'provider': 'gigachat', 'model': 'test'}
        memory = self.client.put(base + '/memory', json={'revision': 0, 'memory': {'style': 'Quiet typography'}})
        self.assertEqual(memory.status_code, 200, memory.text)
        async def respond(messages, model, on_usage, **options):
            self.assertIn('Quiet typography', messages[1]['content'])
            self.assertNotIn('Outside scope', messages[1]['content'])
            self.assertIn('Open', messages[1]['content'])
            allowed = options['schema']['properties']['edits']['items']['properties']['node_id']['enum']
            self.assertIn(button, allowed)
            self.assertNotIn(outside, allowed)
            return json.dumps({'edits': [{'node_id': heading, 'text': 'New Hero'},
                                         {'node_id': button, 'styles': {'background': '#9050da'}}]})

        with (
            patch('app.api.projects.settings.DEMO_MODE', False),
            patch('app.api.projects.provider_models', return_value={'models': ['test']}),
            patch('app.api.projects.gigachat_service.generate', side_effect=respond),
        ):
            proposal = self.client.post(base + '/element-suggestion', json=request)
        self.assertEqual(proposal.status_code, 200, proposal.text)
        self.assertEqual(self.client.get(base).json()['version']['id'], version)
        self.assertIn('New Hero', proposal.json()['html'])
        apply_url = base + '/element-suggestion/apply'
        legitimate = proposal.json()['changes']['edits']
        for blocked in ([*legitimate, {'node_id': outside, 'text': 'Unexpected'}], [*legitimate, legitimate[0]]):
            response = self.client.post(apply_url, json={**target, 'changes': {'edits': blocked}})
            self.assertEqual(response.status_code, 422, response.text)
            self.assertEqual(self.client.get(base + '/files').json()['files']['index.html'], page)
        response = self.client.post(apply_url, json={**target, 'changes': proposal.json()['changes']})
        self.assertEqual(response.status_code, 200, response.text)
        files = self.client.get(base + '/files').json()['files']
        expected = page.replace('>Hero<', '>New Hero<').replace(
            '<button>', '<button style="background: #9050da !important">')
        self.assertEqual(files['index.html'], expected)
        self.assertEqual(files['pages/other.html'], PAGE)
        self.assertEqual(response.json()['version']['undo_version_id'], version)

    def test_formatting_link_zip_undo_and_unmodified_neighbors(self):
        project,base=self.setup_project();version=project['version']['id'];usage=self.client.get(base+'/usage').json()
        styles={'font_weight':'bold','font_style':'italic','text_decoration':'underline','text_align':'center','line_height':1.6,'padding_x':24,'padding_y':12,'border_width':2,'border_style':'dashed','border_color':'#123456'}
        changed=self.client.post(base+'/elements',json={'base_version_id':version,'page':'index.html','node_id':3,'styles':styles,'link':'pages/other.html?x=1&y=2#top'})
        self.assertEqual(changed.status_code,200,changed.text)
        files=self.client.get(base+'/files').json()['files'];page=files['index.html']
        for style in ('font-weight: bold','font-style: italic','text-decoration: underline','text-align: center','line-height: 1.6','padding-left: 24px','padding-bottom: 12px','border-width: 2px','border-style: dashed','border-color: #123456'):
            self.assertIn(style,page)
        self.assertIn('data-vavicraft-href="pages/other.html?x=1&amp;y=2#top"',page)
        self.assertIn('onclick="window.original=true"',page);self.assertIn('type="submit"',page);self.assertIn('class="cta"',page)
        self.assertIn('<button id="two">Second</button>',page);self.assertEqual(files['pages/other.html'],PAGE)
        doc=Document(page);span=next(node for node in doc.nodes if node['tag']=='span');self.assertNotIn('padding',dict(span['attrs'])['style'])
        with ZipFile(BytesIO(self.client.get(base+'/download').content)) as archive:self.assertEqual(archive.read('index.html').decode(),page)
        undone=self.client.post(base+'/undo-visual',json={'base_version_id':changed.json()['version']['id']})
        self.assertEqual(undone.status_code,200,undone.text);self.assertEqual(self.client.get(base+'/files').json()['files']['index.html'],PAGE)
        self.assertEqual(self.client.get(base+'/usage').json(),usage);self.engine.assert_not_awaited();self.docker.assert_not_called()

    def test_invalid_values_urls_and_unsupported_targets_do_not_change_version(self):
        project,base=self.setup_project();version=project['version']['id']
        for link in ('javascript:alert(1)','data:text/html,hello','vbscript:x','file:///C:/x','//evil.example','https://x\\bad','https://x\nfoo','https:example.com'):
            response=self.client.post(base+'/elements',json={'base_version_id':version,'page':'index.html','node_id':3,'link':link})
            self.assertEqual(response.status_code,422,(link,response.text))
        for styles in ({'width_percent': 50.03}, {'width_percent': 100.1}, {'width_percent': True}, {'font_weight':'url(x)'},{'line_height':0},{'line_height':5},{'padding_x':201},{'padding_y':-1},{'border_width':31},{'border_color':'red'},{'border_style':'url(x)'},{'offset':{'x':301,'y':0}},{'offset':{'x':1.5,'y':0}}):
            response=self.client.post(base+'/elements',json={'base_version_id':version,'page':'index.html','node_id':3,'styles':styles})
            self.assertEqual(response.status_code,422,(styles,response.text))
        paragraph=next(node['id'] for node in Document(PAGE).nodes if node['tag']=='p')
        response=self.client.post(base+'/elements',json={'base_version_id':version,'page':'index.html','node_id':paragraph,'link':'#top'})
        self.assertEqual(response.status_code,422,response.text)
        self.assertEqual(self.client.get(base).json()['version']['id'],version);self.assertEqual(self.client.get(base).json()['status'],'stopped')

    def test_fractional_width_and_min_height_share_the_offset_version(self):
        project,base=self.setup_project()
        request={'base_version_id':project['version']['id'],'page':'index.html','node_id':3,
                 'styles':{'width_percent':42.7,'min_height':80,'offset':{'x':4,'y':-3}}}
        saved=self.client.post(base+'/elements',json=request)
        self.assertEqual(saved.status_code,200,saved.text)
        page=self.client.get(base+'/files').json()['files']['index.html']
        for part in ('width: 42.7%', 'box-sizing: border-box', 'min-height: 80px',
                     '--vavicraft-offset: 4px -3px', '<span>First</span>'):
            self.assertIn(part,page)

    def test_offset_preserves_existing_transform_and_clears_with_zero(self):
        source = PAGE.replace('class="cta"', 'class="cta" style="transform: rotate(3deg); color: red"')
        changed = edit_element(source, 3, {'offset': {'x': 12, 'y': -8}})
        self.assertIn('--vavicraft-offset: 12px -8px', changed)
        self.assertIn('translate: var(--vavicraft-offset)', changed)
        restored = edit_element(changed, 3, {'offset': {'x': 0, 'y': 0}})
        self.assertEqual(dict(Document(restored).nodes[3]['attrs']), dict(Document(source).nodes[3]['attrs']))
        authored = source.replace('color: red', 'translate: 1em; color: red')
        with self.assertRaises(ValueError):
            edit_element(authored, 3, {'offset': {'x': 12, 'y': -8}})

    def test_clear_button_link_preserves_original_behavior_and_script_is_single(self):
        first=edit_element(PAGE,3,{},link='pages/other.html')
        second=edit_element(first,3,{'font_weight':'bold'},link='#details')
        self.assertEqual(second.count('<script data-vavicraft-navigation="1">'),1)
        cleared=edit_element(second,3,{},link='')
        button=next(node for node in Document(cleared).nodes if dict(node['attrs']).get('id')=='one')
        attrs=dict(button['attrs']);self.assertNotIn('data-vavicraft-href',attrs);self.assertEqual(attrs['onclick'],'window.original=true');self.assertEqual(attrs['type'],'submit')
        self.assertIn('type="application/x-vavicraft-disabled"',inspect_page(first,True))
        tricky=PAGE.replace('<body>','<body><script>const sample="</body>";</script>')
        button_id=next(node['id'] for node in Document(tricky).nodes if dict(node['attrs']).get('id')=='one')
        self.assertIn('<script>const sample="</body>";</script>',edit_element(tricky,button_id,{},link='#details'))

    def test_anchor_links_clear_and_text_only_changes_do_not_add_navigation(self):
        anchor=next(node['id'] for node in Document(PAGE).nodes if node['tag']=='a')
        changed=edit_element(PAGE,anchor,{},link='https://example.com/?a=1&b=2')
        self.assertIn('href="https://example.com/?a=1&amp;b=2"',changed);self.assertNotIn('data-vavicraft-navigation',changed)
        cleared=edit_element(changed,anchor,{},link='')
        self.assertNotIn('href',dict(Document(cleared).nodes[anchor]['attrs']))
        paragraph=next(node['id'] for node in Document(PAGE).nodes if node['tag']=='p')
        formatted=edit_element(PAGE,paragraph,{'text_align':'right','line_height':1.25},'New')
        self.assertIn('>New</p>',formatted);self.assertNotIn('data-vavicraft-navigation',formatted)
        for link in ('#top','../index.html','https://example.com','http://localhost:1234/','mailto:person@example.com','tel:+79991234567',''):
            self.assertEqual(validate_link(link),link)
