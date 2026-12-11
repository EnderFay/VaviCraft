"""Versioned linked blocks and reusable HTML snapshots."""
from collections import defaultdict
import hashlib
import re
from uuid import uuid4

from app.services.page_management import ensure_navigation, is_page, rebase_region
from app.services.page_tools import component_ancestor, detach_components, insertion_point, node_end, rebuild_rules
from app.services.site_urls import page_base
from app.services.visual_editor import BLOCKED, Document, patches, start_tag


def selected_node(doc, node_id):
    if not 0 <= node_id < len(doc.nodes) or doc.nodes[node_id]['tag'] in BLOCKED:
        raise ValueError('Элемент не найден.')
    return doc.nodes[node_id]


def require_component_source(doc, node, skip_self=False):
    if component_ancestor(doc,node,skip_self).get('data-vavicraft-instance'):
        raise ValueError('Это связанная копия. Измените исходный компонент через библиотеку блоков.')


def capture_block(page, source, node_id):
    doc = Document(source)
    node = selected_node(doc,node_id)
    if node['tag'] == 'body':
        raise ValueError('Выберите отдельный блок внутри страницы.')
    markup = source[node['start']:node_end(node)]
    if len(markup.encode('utf-8')) > 100_000:
        raise ValueError('Размер блока превышает 100 КБ.')
    if any(item['tag'] in ('script','iframe','style') for item in Document(markup).nodes):
        raise ValueError('Блоки со скриптами, iframe и встроенными таблицами стилей сохраняются через код.')
    return doc, node, markup, page_base(page,doc)


def make_component(page, source, node_id, name):
    doc, node, markup, _ = capture_block(page,source,node_id)
    if component_ancestor(doc,node) or 'data-vavicraft-component' in markup:
        raise ValueError('Исходный компонент должен быть отдельным блоком без связанных компонентов внутри.')
    attrs = [*node['attrs'],('data-vavicraft-component',uuid4().hex),('data-vavicraft-component-name',name)]
    return patches(source,[(node['start'],node['start_end'],start_tag(node,attrs))])


def reject_direct_copy_edits(before, after):
    _, originals = component_sources(before)
    _, edited = component_sources(after)
    previous = {item['instance']:item['markup'] for item in originals}
    if any(item['instance'] in previous and item['markup']!=previous[item['instance']] for item in edited):
        raise ValueError('Связанная копия изменилась в коде. Внесите правку в исходный компонент.')


def component_sources(files):
    sources, copies = {}, []
    for page, source in files.items():
        if not is_page(page) or 'data-vavicraft-component' not in source:
            continue
        doc = Document(source)
        base = page_base(page,doc)
        for node in doc.nodes:
            attrs = dict(node['attrs'])
            identifier = attrs.get('data-vavicraft-component')
            if not identifier:
                continue
            if not re.fullmatch(r'[0-9a-f]{32}',identifier) or component_ancestor(doc,node,True):
                raise ValueError('В разметке найден некорректный или вложенный связанный компонент.')
            markup = source[node['start']:node_end(node)]
            item = {'id':identifier,'page':page,'node':node,'markup':markup,'base':base}
            instance = attrs.get('data-vavicraft-instance')
            if instance:
                if not re.fullmatch(r'[0-9a-f]{32}',instance):
                    raise ValueError('Некорректный идентификатор связанной копии.')
                copies.append({**item,'instance':instance})
            else:
                if identifier in sources:
                    raise ValueError('Для компонента найдено несколько источников.')
                sources[identifier] = {**item,'label':attrs.get('data-vavicraft-component-name') or node['tag']}
    return sources, copies


def copy_markup(markup, source_base, destination_base, token, component=None):
    doc = Document(rebase_region(detach_components(markup),source_base,destination_base))
    ids = {
        value:f'{value}-copy-{token}' for node in doc.nodes
        if (value := dict(node['attrs']).get('id'))
    }
    changes = []
    for node in doc.nodes:
        attrs = dict(node['attrs'])
        if attrs.get('id') in ids:
            attrs['id'] = ids[attrs['id']]
        for name in ('for','aria-labelledby','aria-describedby','aria-controls','aria-owns','aria-activedescendant','headers'):
            if attrs.get(name):
                attrs[name] = ' '.join(ids.get(value,value) for value in attrs[name].split())
        for name in ('href','xlink:href','data-vavicraft-href'):
            value = attrs.get(name) or ''
            if value.startswith('#') and value[1:] in ids:
                attrs[name] = '#'+ids[value[1:]]
        for name,value in tuple(attrs.items()):
            if value and 'url(' in value:
                attrs[name] = re.sub(r'''url\(\s*(['"]?)#([^\s)'"]+)\1\s*\)''',
                                     lambda match:'url('+match[1]+'#'+ids.get(match[2],match[2])+match[1]+')',value)
        if attrs.get('data-vavicraft-style'):
            attrs['data-vavicraft-style'] = hashlib.sha256((token+attrs['data-vavicraft-style']).encode()).hexdigest()[:16]
        if node['id'] == 0 and component:
            attrs['data-vavicraft-component'] = component
            attrs['data-vavicraft-instance'] = token
        if list(attrs.items()) != node['attrs']:
            changes.append((node['start'],node['start_end'],start_tag(node,list(attrs.items()))))
    return patches(doc.source,changes)


def place_block(page, source, node_id, block, component=None, replace=False):
    doc = Document(source)
    node = selected_node(doc,node_id)
    require_component_source(doc,node,skip_self=True)
    if component and component_ancestor(doc,node,True):
        raise ValueError('Связанные компоненты нельзя вкладывать друг в друга.')
    markup = copy_markup(block['markup'],block['base'],page_base(page,doc),uuid4().hex,component)
    if replace:
        if node['tag']=='body':
            raise ValueError('Выберите отдельный блок для замены.')
        start,end = node['start'],node_end(node)
    else:
        start = end = insertion_point(doc,node)
        markup = '\n'+markup+'\n'
    return rebuild_rules(ensure_navigation(source[:start]+markup+source[end:]))


def sync_components(files):
    sources, copies = component_sources(files)
    edits = defaultdict(list)
    tokens = set()
    for copy in copies:
        identifier, token = copy['id'],copy['instance']
        if token in tokens:
            raise ValueError('Найдены две связанные копии с одним идентификатором.')
        tokens.add(token)
        if identifier not in sources:
            raise ValueError('Сначала удалите связанные копии. Исходный компонент ещё используется.')
        source = sources[identifier]
        markup = copy_markup(source['markup'],source['base'],copy['base'],token,identifier)
        if markup != copy['markup']:
            node = copy['node']
            edits[copy['page']].append((node['start'],node_end(node),markup))
    return {page:rebuild_rules(ensure_navigation(patches(source,edits[page]))) if page in edits else source
            for page,source in files.items()}
