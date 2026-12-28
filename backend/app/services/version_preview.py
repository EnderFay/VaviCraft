"""Build a static snapshot from the resources saved in one project version."""
import base64
import re

from app.services.images import MIME_TYPES, image_extension
from app.services.site_urls import local_url, page_base, target_file
from app.services.visual_editor import Document, start_tag


POLICY = (
    "default-src 'none'; script-src 'none'; style-src 'unsafe-inline' data:; "
    "img-src data:; font-src data:; form-action 'none'; base-uri 'none'"
)
CSS_URL = re.compile(r"url\(\s*(?:\"([^\"]*)\"|'([^']*)'|([^)]*))\s*\)", re.I)
MAX_EMBEDDED_CHARS = 29_000_000


def render_version_preview(files, assets, page):
    source = files[page]
    document = Document(source)
    base = page_base(page, document)
    remaining = MAX_EMBEDDED_CHARS
    limited = False

    def image_url(value, context):
        nonlocal remaining, limited
        if not value:
            return ''
        if value.startswith('#') or value.lower().startswith(('data:image/', 'data:font/')):
            return value
        url = local_url(context, value)
        path = target_file(url, assets) if url else ''
        extension = image_extension(path)
        if path in assets and extension:
            mime = MIME_TYPES[extension]
            encoded = assets[path]
            if len(encoded) <= remaining:
                remaining -= len(encoded)
                return f'data:{mime};base64,{encoded}'
        limited = True
        return ''

    def css(value, context):
        nonlocal limited
        if re.search(r'@import\b', value, re.I):
            limited = True

        def replace(match):
            raw = next(item for item in match.groups() if item is not None).strip()
            address = image_url(raw, context)
            # Quoting also keeps CSS syntax intact for URLs containing whitespace.
            return 'url("' + address.replace('"', '%22').replace('\r', '').replace('\n', '') + '")'

        return CSS_URL.sub(replace, value)

    changes = []
    skipped_until = 0
    for node in document.nodes:
        tag, start, end = node['tag'], node['start'], node['start_end']
        if start < skipped_until:
            continue
        attributes = dict(node['attrs'])
        if tag in {'script', 'iframe', 'object', 'embed', 'frame', 'portal', 'fencedframe'}:
            skipped_until = node['close_end'] or (end if tag in {'embed', 'frame'} else len(source))
            changes.append((start, skipped_until, ''))
            continue
        if tag == 'base' or (tag == 'meta' and 'http-equiv' in attributes):
            changes.append((start, end, ''))
            continue
        if tag == 'link':
            href = attributes.get('href')
            url = local_url(base, href)
            path = target_file(url, files) if url else ''
            stylesheet = 'stylesheet' in (attributes.get('rel') or '').lower().split()
            replacement = ''
            if stylesheet and path in files and path.lower().endswith('.css'):
                rendered = css(files[path], url.geturl()).encode('utf-8')
                encoded = base64.b64encode(rendered).decode('ascii')
                if len(encoded) <= remaining:
                    remaining -= len(encoded)
                    replacement = start_tag(node, [('rel', 'stylesheet'), ('href', 'data:text/css;base64,' + encoded),
                                                   ('media', attributes.get('media') or 'all')])
                else:
                    limited = True
            elif stylesheet:
                limited = True
            changes.append((start, end, replacement))
            continue
        if tag == 'style' and node['end'] is not None:
            changes.append((end, node['end'], css(source[end:node['end']], base)))
        rewritten = []
        for name, value in node['attrs']:
            if name in {'action', 'formaction', 'ping', 'srcdoc', 'background', 'srcset'} or name.startswith('on'):
                if name == 'srcset':
                    limited = True
                continue
            if name in {'href', 'xlink:href'} and not (tag == 'use' and (value or '').startswith('#')):
                if tag == 'image':
                    rewritten.append((name, image_url(value, base)))
                continue
            if name in {'src', 'poster'}:
                if tag == 'img' or name == 'poster':
                    rewritten.append((name, image_url(value, base)))
                continue
            if name == 'style' and value:
                value = css(value, base)
            rewritten.append((name, value))
        if rewritten != node['attrs']:
            changes.append((start, end, start_tag(node, rewritten)))

    chunks = []
    cursor = 0
    for start, end, value in sorted(changes):
        chunks.extend((source[cursor:start], value))
        cursor = end
    chunks.append(source[cursor:])
    result = ''.join(chunks)
    doctype = re.match(r'^\s*<!doctype\s+html\s*>', result, re.I)
    prefix = doctype.end() if doctype else 0
    policy = f'<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{POLICY}">'
    return result[:prefix] + policy + result[prefix:], limited
