"""Check saved markup and local resources without opening URLs."""
from bisect import bisect_right
from collections import defaultdict
import re
import html
from urllib.parse import quote, unquote

from app.services.visual_editor import Document
from app.services.site_urls import ORIGIN, local_url, page_base, target_file
from app.services.accessibility_check import accessibility_issues
from app.services.page_tools import page_metadata_nodes
from app.services.images import image_extension

CSS_REFS = re.compile(r'''url\(\s*(?:"([^"]+)"|'([^']+)'|([^)'"]+))\s*\)|@import\s+(?:"([^"]+)"|'([^']+)')''', re.I)
CSS_COMMENTS = re.compile(r'/\*.*?\*/', re.S)
REPORT_LIMIT = 300
HEAVY_IMAGE_BYTES = 512 * 1024


def check_site(files, assets):
    original_names = {name.replace('\\', '/'): name for name in files}
    sources = {name.replace('\\', '/'): content for name, content in files.items()}
    paths = set(sources) | set(assets)
    documents = {name: Document(source) for name, source in sources.items() if name.lower().endswith(('.html', '.htm'))}
    anchors = {}
    issues = []
    total = 0
    title_pages = {}
    image_sizes = {}
    reported_images = set()

    def report(kind, file, value, message, line, node_id=None, fix=None):
        nonlocal total
        total += 1
        if len(issues) < REPORT_LIMIT:
            issue = {'kind':kind,'file':original_names[file],'value':value[:200],'message':message,'line':line,'node_id':node_id}
            if fix:
                issue['fix'] = fix
            elif kind in ('missing_alt','link','anchor') and node_id is not None:
                issue['fix'] = 'alt' if kind=='missing_alt' else 'link'
            issues.append(issue)

    for page, doc in documents.items():
        ids = defaultdict(list)
        named = set()
        for node in doc.nodes:
            attrs = dict(node['attrs'])
            if attrs.get('id'):
                ids[attrs['id']].append(node)
            if node['tag'] == 'a' and attrs.get('name'):
                named.add(attrs['name'])
        anchors[page] = set(ids) | named
        for value, nodes in ids.items():
            if len(nodes) > 1:
                duplicate = nodes[1]
                report('duplicate_id', page, value, f'Идентификатор встречается {len(nodes)} раз.',
                       bisect_right(doc.lines, duplicate['start']), duplicate['id'])

    def verify(page, base, value, kind, line, node_id=None, *, image=False):
        value = (value or '').strip()
        resolved = local_url(base, value)
        if resolved is None:
            return
        target = target_file(resolved, paths)
        if target not in paths:
            report(kind, page, value, 'Файл по этому пути отсутствует.', line, node_id)
        elif kind == 'link' and resolved.fragment and target in anchors:
            anchor = unquote(resolved.fragment).split(':~:text=', 1)[0]
            if anchor and anchor.lower() != 'top' and anchor not in anchors[target]:
                report('anchor', page, value, 'Якорь на этой странице не найден.', line, node_id)
        if not (image or kind == 'image') or (page, target) in reported_images:
            return
        if target not in image_sizes:
            encoded = assets.get(target)
            size = 0
            if isinstance(encoded, str):
                size = len(encoded) * 3 // 4 - (len(encoded) - len(encoded.rstrip('=')))
            elif target in sources and (image_extension(target) or target.lower().endswith('.svg')):
                size = len(sources[target].encode('utf-8'))
            image_sizes[target] = size
        size = image_sizes[target]
        if size > HEAVY_IMAGE_BYTES:
            reported_images.add((page, target))
            report('heavy_image', page, target,
                   f'Изображение занимает {(size+1023)//1024} КиБ. Порог отчёта — 512 КиБ.',
                   line, node_id)

    def css(page, base, content, first_line=1, node_id=None):
        masked = CSS_COMMENTS.sub(lambda match: re.sub(r'[^\n]', ' ', match[0]), content)
        starts = [match.end() for match in re.finditer('\n', masked)]
        for match in CSS_REFS.finditer(masked):
            value = next(group for group in match.groups() if group is not None)
            if not value.startswith('#'):
                verify(page, base, value, 'asset', first_line + bisect_right(starts, match.start()), node_id, image=True)

    for page, doc in documents.items():
        base = page_base(page, doc)
        for node, kind, value, message in accessibility_issues(doc):
            report(kind, page, value, message, bisect_right(doc.lines, node['start']) if node else 1,
                   node['id'] if node else None)
        title_node = description_node = None
        for node in page_metadata_nodes(doc):
            attrs = dict(node['attrs'])
            if node['tag'] == 'title' and title_node is None:
                title_node = node
            if (node['tag'] == 'meta' and (attrs.get('name') or '').strip().lower() == 'description'
                    and description_node is None):
                description_node = node
        title = (' '.join(html.unescape(doc.source[title_node['start_end']:title_node['end']]).split())
                 if title_node and title_node['end'] is not None else '')
        description = (dict(description_node['attrs']).get('content') or '').strip() if description_node else ''
        if not title:
            line = bisect_right(doc.lines, title_node['start']) if title_node else 1
            safe_fix = 'title' if title_node is None or title_node['end'] is not None else None
            report('seo_title', page, 'title', 'Добавьте заголовок страницы.', line, fix=safe_fix)
        elif title.casefold() in title_pages:
            line = bisect_right(doc.lines, title_node['start'])
            report('seo_duplicate_title', page, title,
                   f'Этот заголовок уже используется на странице {title_pages[title.casefold()]}.',
                   line, fix='title')
        else:
            title_pages[title.casefold()] = original_names[page]
        if not description:
            line = bisect_right(doc.lines, description_node['start']) if description_node else 1
            report('seo_description', page, 'description', 'Добавьте краткое описание страницы.', line, fix='description')
        for node in doc.nodes:
            tag, attrs = node['tag'], dict(node['attrs'])
            line = bisect_right(doc.lines, node['start'])
            position = (line, node['id'])
            if tag in ('a', 'area'):
                verify(page, base, attrs.get('href'), 'link', *position)
            if tag == 'button':
                verify(page, base, attrs.get('data-vavicraft-href'), 'link', *position)
            if tag in ('img', 'source', 'script', 'video', 'audio', 'iframe', 'track', 'embed'):
                verify(page, base, attrs.get('src'), 'image' if tag == 'img' else 'asset', *position)
            if tag in ('img', 'source'):
                # A srcset URL is followed by whitespace or a trailing comma.
                # Keep internal commas in data: URLs.
                for candidate in re.finditer(r'(?:^|,\s*)(data:\S+|[^\s,]+)(?:\s+[^,]*)?', attrs.get('srcset') or ''):
                    verify(page, base, candidate[1].rstrip(','), 'image', *position)
            if tag == 'video':
                verify(page, base, attrs.get('poster'), 'image', *position)
            if tag == 'link' and set((attrs.get('rel') or '').lower().split()) & {'stylesheet', 'icon', 'preload', 'modulepreload', 'manifest'}:
                verify(page, base, attrs.get('href'), 'asset', *position,
                       image=attrs.get('as') == 'image' or 'icon' in (attrs.get('rel') or '').lower().split())
            if attrs.get('style'):
                css(page, base, attrs['style'], line, node['id'])
            if tag == 'style' and node['end'] is not None:
                css(page, base, doc.source[node['start_end']:node['end']], bisect_right(doc.lines, node['start_end']))
    for name, content in sources.items():
        if name.lower().endswith('.css'):
            css(name, ORIGIN + '/' + quote(name), content)
    return {'issues': issues, 'total': total}
