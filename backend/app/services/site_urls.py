"""Resolve static URLs against a project root without accessing the network."""
import posixpath
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

ORIGIN = 'https://vavicraft.invalid'


def page_base(page, document):
    base = ORIGIN + '/' + quote(page)
    for node in document.nodes:
        href = dict(node['attrs']).get('href')
        if node['tag'] == 'base' and href:
            try:
                return urljoin(base, href)
            except ValueError:
                break
    return base


def local_url(base, value):
    if not value or value.startswith('//'):
        return None
    try:
        if urlsplit(value).scheme:
            return None
        resolved = urlsplit(urljoin(base, value))
    except ValueError:
        return None
    if resolved.scheme == 'https' and resolved.netloc == 'vavicraft.invalid':
        return resolved
    return None


def target_file(url, paths):
    target = unquote(url.path).lstrip('/')
    index = (target.rstrip('/') + '/' if target else '') + 'index.html'
    if not target or target.endswith('/') or target not in paths and index in paths:
        return index
    return target


def relative_url(url, base, root_relative=False):
    path = url.path
    if not root_relative:
        folder = posixpath.dirname(unquote(urlsplit(base).path))
        relative = posixpath.relpath(unquote(path), folder or '/')
        path = quote(relative, safe='/')
        if url.path.endswith('/'):
            path += '/'
    return urlunsplit(('', '', path, url.query, url.fragment))
