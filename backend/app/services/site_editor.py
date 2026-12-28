"""Block templates, element outlines and project-wide palette overrides."""
import html
import re

from app.services.design import FONTS, PROJECT_STYLES, SHADOWS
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
    if kind == 'contact-form':
        field = 'display:block;box-sizing:border-box;width:100%;margin-top:5px;padding:8px;font:inherit'
        return f'''<form method="post" data-vavicraft-form="contact" style="{panel}">
  <h2>Оставить заявку</h2>
  <p>Оставьте контакты, чтобы обсудить детали.</p>
  <fieldset disabled data-vavicraft-form-fields style="display:grid;gap:12px;border:0;padding:0;min-width:0;margin:16px 0">
    <legend style="padding:0 0 8px">Контактные данные</legend>
    <label>Имя<input name="name" required maxlength="80" autocomplete="off" style="{field}"></label>
    <label>Email<input name="email" type="email" required maxlength="254" autocomplete="off" style="{field}"></label>
    <label>Сообщение<textarea name="message" rows="3" maxlength="1000" style="{field}"></textarea></label>
    <button type="submit" data-vavicraft-form-submit style="justify-self:start">Отправить заявку</button>
  </fieldset>
  <p role="status" data-vavicraft-form-status>Приём заявок доступен в предпросмотре студии.</p>
</form>'''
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
PROJECT_STYLE_MARKER = 'data-vavicraft-project-styles'


def accent_ink(accent):
    rgb = [int(accent[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    luminance = sum(weight * (channel / 12.92 if channel <= .04045 else ((channel + .055) / 1.055) ** 2.4)
                    for weight, channel in zip((.2126, .7152, .0722), rgb))
    return '#111111' if luminance > .19 else '#ffffff'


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
        rules.append(f'body a {{ color: {accent} !important; }}')
        rules.append(f'body :is(button,.btn,.button,[role="button"]) {{ background: {accent} !important; color: {accent_ink(accent)} !important; border-color: {accent} !important; }}')
    if 'font' in options:
        rules.append('body, body :where(h1,h2,h3,h4,h5,h6,p,a,button,label,li,input,select,textarea) { font-family: '+FONTS[options['font']]+' !important; }')
    if rules:
        attrs = [('data-vavicraft-palette', '1')] + [('data-'+key, options[key]) for key in PALETTE_KEYS if key in options]
        block = start_tag({'tag': 'style'}, attrs)+'\n'+'\n'.join(rules)+'\n</style>'
        body = next((node for node in doc.nodes if node['tag'] == 'body' and node['end'] is not None), None)
        position = body['end'] if body else len(source)
        changes.append((position, position, block))
    return patches(source, changes)


def project_style_block(options):
    tokens, rules = {}, []
    buttons = 'body :is(button,input[type="button"],input[type="submit"],.btn,.button,[role="button"])'

    def token(name, value):
        name = f'--vavicraft-project-{name}'
        tokens[name] = value
        return f'var({name})'

    def add(selector, declarations):
        # Zero specificity lets existing page settings and inline element edits win.
        block = ' '.join(f'{name}: {value} !important;' for name, value in declarations.items())
        rules.append(f':where({selector}) {{ {block} }}')

    if 'background' in options:
        add('html, body, body > :is(main,header,footer,section)', {
            'background': token('background', options['background']),
        })
    if 'text' in options:
        add('body, body :is(h1,h2,h3,h4,h5,h6,p,li,label,summary,figcaption)', {
            'color': token('text', options['text']),
        })
    if 'font' in options:
        add('body, body :is(p,a,li,label,input,textarea,select,button,blockquote,small,strong,span,div,h1,h2,h3,h4,h5,h6)', {
            'font-family': token('font', FONTS[options['font']]),
        })
    if 'heading_font' in options:
        add('body :is(h1,h2,h3,h4,h5,h6), body :is(h1,h2,h3,h4,h5,h6) *', {
            'font-family': token('heading-font', FONTS[options['heading_font']]),
        })
    sizes = options.get('heading_sizes', {})
    for level in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
        if level in sizes:
            add(f'body {level}', {'font-size': token(f'{level}-size', f'{sizes[level]}px')})
    if 'section_padding' in options:
        add('body section', {'padding-block': token('section-padding', f"{options['section_padding']}px")})
    if 'gap' in options:
        add('body :is(main,section,article,.card,.cards,.grid)', {'gap': token('gap', f"{options['gap']}px")})
    if 'radius' in options:
        add(f'body :is(input,textarea,select,img,.card), {buttons}', {
            'border-radius': token('radius', f"{options['radius']}px"),
        })
    if 'shadow' in options:
        add(f'body :is(.card,article), {buttons}', {'box-shadow': token('shadow', SHADOWS[options['shadow']])})
    if 'accent' in options or 'button_style' in options:
        color = options.get('accent', '#168269')
        accent = token('accent', color)
        if 'accent' in options:
            add('body a', {'color': accent})
        if options.get('button_style') == 'outline':
            add(buttons, {'background': 'transparent', 'color': accent, 'border': f'1px solid {accent}'})
        else:
            add(buttons, {'background': accent, 'color': accent_ink(color), 'border-color': accent})
    if not rules:
        return ''
    variables = [f'  {key}: {value};' for key, value in tokens.items()]
    css = '\n'.join([':root {', *variables, '}', *rules])
    return f'<style {PROJECT_STYLE_MARKER}="1">\n{css}\n</style>'


def apply_project_styles(files, design):
    if PROJECT_STYLES not in design:
        return files
    block = project_style_block(design[PROJECT_STYLES])
    result = dict(files)
    for page, source in files.items():
        if not page.lower().endswith(('.html', '.htm')) or (not block and PROJECT_STYLE_MARKER not in source):
            continue
        doc = Document(source)
        owned = [node for node in doc.nodes if node['tag'] == 'style' and node['close_end'] is not None
                 and dict(node['attrs']).get(PROJECT_STYLE_MARKER) == '1']
        if owned:
            changes = [(node['start'], node['close_end'], block if index == 0 else '')
                       for index, node in enumerate(owned)]
        else:
            position = next((node['end'] for node in doc.nodes
                             if node['tag'] == 'body' and node['end'] is not None), len(source))
            changes = [(position, position, block)]
        result[page] = patches(source, changes)
    return result
