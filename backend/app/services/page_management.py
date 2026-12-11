"""Manage static pages and reuse page-level headers and footers."""
from collections import defaultdict
import posixpath
import re
from urllib.parse import quote, urljoin, urlsplit

from app.services.page_tools import detach_components, node_end, rebuild_rules
from app.services.site_urls import ORIGIN, local_url, page_base, relative_url, target_file
from app.services.version_tools import new_file
from app.services.visual_editor import Document, NAVIGATION_SCRIPT, patches, start_tag

LINK_ATTRIBUTES = {
    'a': {'href'}, 'area': {'href'}, 'button': {'data-vavicraft-href', 'formaction'},
    'iframe': {'src'}, 'form': {'action'}, 'input': {'formaction'},
    'link': {'href'}, 'object': {'data'},
}
RESOURCE_ATTRIBUTES = {'href', 'src', 'data', 'poster', 'action', 'formaction', 'data-vavicraft-href'}
URL_IN_STYLE = re.compile(r'''url\(\s*(?:"([^"]*)"|'([^']*)'|([^)'"]+))\s*\)''', re.I)
SRCSET_CANDIDATE = re.compile(r'''(?:^|(?<=,))(\s*)(data:\S+|[^\s,]+)([^,]*)''', re.I)


def is_page(name):
    return name.lower().endswith(('.html', '.htm'))


PAGE_TEMPLATES = {
    'about': ('О компании', '<h2>Наша история</h2><p>Расскажите, с чего всё началось.</p><h2>Команда</h2><p>Представьте людей, которые работают над проектом.</p>'),
    'services': ('Услуги', '<section><h2>Первая услуга</h2><p>Опишите, кому она подходит и что входит в работу.</p></section><section><h2>Вторая услуга</h2><p>Добавьте условия или стоимость.</p></section>'),
    'contacts': ('Контакты', '<address><p>Добавьте адрес, телефон и электронную почту.</p></address><h2>Часы работы</h2><p>Укажите, когда с вами можно связаться.</p>'),
}


def create_from_template(name, files, assets, template):
    if not is_page(name):
        raise ValueError('Укажите путь с расширением .html или .htm.')
    page = new_file(name, files, assets)
    if template == 'blank':
        return page
    title, content = PAGE_TEMPLATES[template]
    page = re.sub(r'<title>.*?</title>', '<title>'+title+'</title>', page)
    return re.sub(r'<h1>.*?</h1>', '<main><h1>'+title+'</h1>'+content+'</main>', page)


def page_references(files, page, replacement=None):
    """Return the referrers and, on rename, only the rewritten files."""
    referrers, edited = [], {}
    for name, source in files.items():
        if not is_page(name):
            continue
        doc = Document(source)
        base = page_base(name, doc)
        document_url = ORIGIN + '/' + quote(name)
        changes = []
        count = 0
        for node in doc.nodes:
            attrs = []
            changed = False
            for key, value in node['attrs']:
                link_base = document_url if node['tag'] == 'base' and key == 'href' else base
                is_link = key in LINK_ATTRIBUTES.get(node['tag'], ()) or (node['tag'] == 'base' and key == 'href')
                url = local_url(link_base, value) if is_link else None
                if url is not None and target_file(url, files) == page:
                    count += 1
                    # A self-fragment or query still points to its own page after the rename.
                    if replacement and not (name == page and link_base == document_url and value.startswith(('#', '?'))):
                        url = url._replace(path='/' + quote(replacement))
                        value = relative_url(url, link_base, value.startswith('/'))
                        changed = True
                attrs.append((key, value))
            if changed:
                changes.append((node['start'], node['start_end'], start_tag(node, attrs)))
        if count and name != page:
            referrers.append({'page': name, 'count': count})
        if changes:
            edited[name] = patches(source, changes)
    return referrers, edited


def page_file(files, assets, page, filename, action):
    """Rename and copy within the existing folder so relative resources still work."""
    if not is_page(filename) or '/' in filename or '\\' in filename:
        raise ValueError('Укажите имя страницы с расширением .html или .htm без папок.')
    destination = posixpath.join(posixpath.dirname(page), filename)
    occupied = files if action != 'rename' else {key: value for key, value in files.items() if key != page}
    new_file(destination, occupied, assets)
    return destination


def shared_regions(source):
    doc = Document(source)
    regions = {}
    for node in doc.nodes:
        if node['tag'] not in ('header', 'footer') or node['close_end'] is None:
            continue
        parent = node['parent']
        while parent is not None and doc.nodes[parent]['tag'] in ('div', 'body', 'html'):
            parent = doc.nodes[parent]['parent']
        if parent is None:
            regions.setdefault(node['tag'], node)
    return regions


def rebase_region(markup, source_base, destination_base):
    if source_base == destination_base:
        return markup
    doc = Document(markup)
    local_ids = {dict(node['attrs']).get('id') for node in doc.nodes}

    def rebase(value):
        if not value or value == '#top' or value.startswith('#') and value[1:] in local_ids:
            return value
        resolved = local_url(source_base, value)
        if resolved:
            if not destination_base.startswith(ORIGIN + '/'):
                raise ValueError('Целевая страница использует внешний <base>.')
            return relative_url(resolved, destination_base, value.startswith('/'))
        if not source_base.startswith(ORIGIN + '/') and not value.startswith('//'):
            try:
                if urlsplit(source_base).scheme in ('http', 'https') and not urlsplit(value).scheme:
                    return urljoin(source_base, value)
            except ValueError:
                pass
        return value

    def rewrite_css(css):
        def replace(match):
            value = next(item for item in match.groups() if item is not None).strip()
            updated = value if value.startswith('#') else rebase(value)
            if updated == value:
                return match[0]
            escaped = updated.replace('\\', '\\\\').replace('"', '\\"')
            return 'url("' + escaped + '")'
        return URL_IN_STYLE.sub(replace, css)

    changes = []
    for node in doc.nodes:
        attrs = []
        for key, value in node['attrs']:
            if key in RESOURCE_ATTRIBUTES:
                value = rebase(value)
            elif key == 'srcset' and value:
                value = SRCSET_CANDIDATE.sub(lambda match: match[1] + rebase(match[2]) + match[3], value)
            elif key == 'style' and value:
                value = rewrite_css(value)
            attrs.append((key, value))
        if attrs != node['attrs']:
            changes.append((node['start'], node['start_end'], start_tag(node, attrs)))
        if node['tag'] == 'style' and node['end'] is not None:
            changes.append((node['start_end'], node['end'], rewrite_css(markup[node['start_end']:node['end']])))
    return patches(markup, changes)


def ensure_navigation(source):
    if 'data-vavicraft-href' not in source:
        return source
    doc = Document(source)
    if any(node['tag']=='script' and dict(node['attrs']).get('data-vavicraft-navigation')=='1' for node in doc.nodes):
        return source
    _, position = _region_positions(doc)
    return source[:position]+NAVIGATION_SCRIPT+source[position:]


def _region_positions(doc):
    body = next((node for node in doc.nodes if node['tag'] == 'body'), None)
    root = next((node for node in doc.nodes if node['tag'] == 'html'), None)
    tail = len(doc.source)
    if root and root['end'] is not None:
        tail = root['end']
    if body:
        return body['start_end'], body['end'] if body['end'] is not None else tail

    # Browsers also accept HTML fragments with an implicit head and body.
    head_tags = {'html', 'head', 'title', 'meta', 'link', 'base', 'style', 'script'}
    start = next((node['start'] for node in doc.nodes if node['tag'] not in head_tags), tail)
    return start, tail


def apply_shared(files, source_page, pages, regions):
    source = files[source_page]
    available = shared_regions(source)
    if any(name not in available for name in regions):
        raise ValueError('На исходной странице отсутствует выбранная шапка или подвал.')
    source_base = page_base(source_page, Document(source))
    result = files.copy()
    for page in pages:
        if page == source_page:
            continue
        dest = files[page]
        doc = Document(dest)
        dest_base = page_base(page, doc)
        existing = shared_regions(dest)
        header_position, footer_position = _region_positions(doc)
        changes, inserted = [], defaultdict(list)
        copied_ids = set()
        for name in regions:
            node = available[name]
            markup = rebase_region(detach_components(source[node['start']:node_end(node)]), source_base, dest_base)
            for child in Document(markup).nodes:
                identifier = dict(child['attrs']).get('id')
                if identifier:
                    if identifier in copied_ids:
                        raise ValueError(f'В общих блоках повторяется ID «{identifier}».')
                    copied_ids.add(identifier)
            if name in existing:
                old = existing[name]
                changes.append((old['start'], node_end(old), markup))
            else:
                position = header_position if name == 'header' else footer_position
                inserted[position].append((name, markup))
        replaced = [(start, end) for start, end, _ in changes]
        for node in doc.nodes:
            identifier = dict(node['attrs']).get('id')
            if identifier in copied_ids and not any(start <= node['start'] < end for start, end in replaced):
                raise ValueError(f'На странице «{page}» уже используется ID «{identifier}».')
        for position, blocks in inserted.items():
            changes.append((position, position, '\n'+'\n'.join(markup for _, markup in sorted(blocks, reverse=True))+'\n'))
        updated = patches(dest, changes)
        result[page] = rebuild_rules(ensure_navigation(updated))
    return result
