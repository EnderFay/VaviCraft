"""Block templates, element outlines and project-wide palette overrides."""
import html
import re

from app.services.design import FONTS
from app.services.visual_editor import BLOCKED, Document, patches, start_tag

BLOCK_NAMES = {
    'header': 'Шапка',
    'cards': 'Карточки',
    'gallery': 'Галерея',
    'pricing': 'Тарифы',
    'contacts': 'Контакты',
    'footer': 'Подвал',
}


def block_markup(kind):
    panel = 'padding:clamp(20px,5vw,48px);margin:20px 0;border:1px solid currentColor;border-radius:16px'
    grid = 'display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));gap:16px'
    card = 'padding:16px;border:1px solid currentColor;border-radius:12px'
    if kind == 'header':
        return f'<header style="{panel}"><strong>Название сайта</strong><p>Напишите, чем вы занимаетесь</p><nav aria-label="Главное меню"><a href="#top">Главная</a></nav></header>'
    if kind == 'footer':
        return f'<footer style="{panel}"><strong>Название сайта</strong><p>Информация о компании</p><p><a href="#top">Наверх ↑</a></p></footer>'
    if kind == 'contacts':
        return f'<section style="{panel}"><h2>Контакты</h2><p>Добавьте адрес и часы работы.</p><a href="mailto:hello@example.com">hello@example.com</a></section>'
    if kind == 'cards':
        content = ''.join(f'<article style="{card}"><h3>{title}</h3><p>Добавьте описание.</p></article>' for title in ('Первая услуга', 'Вторая услуга', 'Третья услуга'))
    elif kind == 'pricing':
        content = ''.join(f'<article style="{card}"><h3>{title}</h3><p>Укажите цену и условия</p><button type="button">Выбрать</button></article>' for title in ('Базовый', 'Расширенный'))
    elif kind == 'gallery':
        placeholder = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'
        content = ''.join(f'<figure style="{card};margin:0"><img src="{placeholder}" alt="Фото {number}" style="display:block;width:100%;aspect-ratio:4/3;object-fit:cover;background:#e4e9e5;border-radius:8px"><figcaption>Фото {number}</figcaption></figure>' for number in range(1, 4))
    else:
        raise ValueError('Блок не найден.')
    return f'<section style="{panel}"><h2>{BLOCK_NAMES[kind]}</h2><div style="{grid}">{content}</div></section>'


def outline(source):
    doc = Document(source)
    excluded = set()
    depths = {}
    result = []
    for node in doc.nodes:
        tag, parent = node['tag'], node['parent']
        if tag in BLOCKED - {'html'} or parent in excluded:
            excluded.add(node['id'])
            continue
        if tag == 'html':
            continue
        depth = depths.get(parent, -1) + 1
        depths[node['id']] = depth
        attrs = dict(node['attrs'])
        own_text = ' '.join(source[start:end][:140] for start, end in node['texts'][:3])
        label = attrs.get('aria-label') or attrs.get('alt') or html.unescape(own_text)
        label = ' '.join(label.split())[:80]
        result.append({'id': node['id'], 'tag': tag, 'name': attrs.get('id') or '', 'text': label, 'depth': depth,
                       'parent': parent, 'movable': tag != 'body' and parent is not None and
                       (node['close_end'] is not None or tag in ('img','input','hr','br'))})
    return result


PALETTE_KEYS = ('background', 'text', 'accent', 'font')


def palette_settings(source):
    for node in Document(source).nodes:
        attrs = dict(node['attrs'])
        if node['tag'] == 'style' and attrs.get('data-vavicraft-palette') == '1':
            result = {}
            for key in PALETTE_KEYS:
                value = attrs.get('data-' + key) or ''
                valid = value in FONTS if key == 'font' else re.fullmatch(r'#[0-9a-fA-F]{6}', value)
                if valid:
                    result[key] = value
            return result
    return {}


def apply_palette(source, options):
    if palette_settings(source) == options:
        return source
    doc = Document(source)
    changes = []
    for node in doc.nodes:
        if node['tag'] == 'style' and node['close_end'] is not None and dict(node['attrs']).get('data-vavicraft-palette') == '1':
            changes.append((node['start'], node['close_end'], ''))
    rules = []
    if 'background' in options:
        rules.append('html body, html body > :where(main,header,footer,section) { background: '+options['background']+' !important; }')
    if 'text' in options:
        rules.append('body, body :where(h1,h2,h3,h4,h5,h6,p,li,label,summary,figcaption) { color: '+options['text']+' !important; }')
    if 'accent' in options:
        accent = options['accent']
        rgb = [int(accent[index:index + 2], 16) / 255 for index in (1, 3, 5)]
        luminance = sum(weight * (channel / 12.92 if channel <= .04045 else ((channel + .055) / 1.055) ** 2.4)
                        for weight, channel in zip((.2126, .7152, .0722), rgb))
        ink = '#111111' if luminance > .19 else '#ffffff'
        rules.append(f'body a {{ color: {accent} !important; }}')
        rules.append(f'body :is(button,.btn,.button,[role="button"]) {{ background: {accent} !important; color: {ink} !important; border-color: {accent} !important; }}')
    if 'font' in options:
        rules.append('body, body :where(h1,h2,h3,h4,h5,h6,p,a,button,label,li,input,select,textarea) { font-family: '+FONTS[options['font']]+' !important; }')
    if rules:
        attrs = [('data-vavicraft-palette', '1')] + [('data-'+key, options[key]) for key in PALETTE_KEYS if key in options]
        block = start_tag({'tag': 'style'}, attrs)+'\n'+'\n'.join(rules)+'\n</style>'
        body = next((node for node in doc.nodes if node['tag'] == 'body' and node['end'] is not None), None)
        position = body['end'] if body else len(source)
        changes.append((position, position, block))
    return patches(source, changes)
