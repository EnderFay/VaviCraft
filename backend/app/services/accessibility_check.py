"""Static accessibility hints for the export report."""
import html
import re


def inline_styles(attrs):
    values = {}
    for declaration in (attrs.get('style') or '').split(';'):
        prop, sep, value = declaration.partition(':')
        if sep:
            values[prop.strip().lower()] = re.sub(r'\s*!important\s*$', '', value, flags=re.I).strip()
    return values


def luminance(color):
    if not re.fullmatch(r'#(?:[0-9a-f]{3}|[0-9a-f]{6})', color or '', re.I):
        return None
    digits = color[1:]
    if len(digits) == 3:
        digits = ''.join(char * 2 for char in digits)
    channels = [int(digits[index:index+2], 16) / 255 for index in (0, 2, 4)]
    linear = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in channels]
    return sum(value * weight for value, weight in zip(linear, (.2126, .7152, .0722)))


def accessibility_issues(doc):
    by_id = {}
    attrs = [dict(node['attrs']) for node in doc.nodes]
    styles = [inline_styles(item) for item in attrs]
    hidden = []
    colors = []
    backgrounds = []
    excluded = {'script', 'style', 'template', 'noscript', 'head', 'title'}
    root = next((node for node in doc.nodes if node['tag'] == 'html' and node['parent'] is None), None)
    if not root or not (attrs[root['id']].get('lang') or '').strip():
        yield root, 'missing_language', 'lang', 'Укажите язык страницы в атрибуте lang элемента html.'

    for node, attributes, style in zip(doc.nodes, attrs, styles):
        index, parent = node['id'], node['parent']
        identifier = attributes.get('id')
        if identifier:
            by_id.setdefault(identifier, index)
        hidden.append(node['tag'] in excluded or (parent is not None and hidden[parent])
                      or 'hidden' in attributes or attributes.get('aria-hidden') == 'true'
                      or style.get('display') == 'none' or style.get('visibility') == 'hidden')
        colors.append(style.get('color', colors[parent] if parent is not None else ''))
        background = style.get('background-color', style.get('background'))
        if style.get('background-image', 'none') != 'none' or style.get('opacity', '1') != '1':
            backgrounds.append(None)
        elif background not in (None, 'transparent'):
            backgrounds.append(luminance(background))
        else:
            backgrounds.append(backgrounds[parent] if parent is not None else None)

    def own_text(node):
        return html.unescape(' '.join(doc.source[start:end] for start, end in node['texts'])).strip()

    labels = {}
    for node in doc.nodes:
        target = attrs[node['id']].get('for')
        if node['tag'] == 'label' and target and not hidden[node['id']]:
            labels.setdefault(target, []).append(node['id'])

    def has_label(index, allow_hidden=False):
        pending = [index]
        while pending:
            current = pending.pop()
            node, attributes = doc.nodes[current], attrs[current]
            if not allow_hidden and hidden[current]:
                continue
            if (attributes.get('aria-label') or '').strip() or own_text(node):
                return True
            if node['tag'] == 'img' and (attributes.get('alt') or '').strip():
                return True
            pending.extend(child for child in node['children']
                           if doc.nodes[child]['tag'] not in ('input', 'textarea', 'select'))
        return False

    for node, attributes, style in zip(doc.nodes, attrs, styles):
        index, tag = node['id'], node['tag']
        if hidden[index]:
            continue
        if tag == 'img' and 'alt' not in attributes:
            yield node, 'missing_alt', 'img', 'Добавьте альтернативный текст или alt="" для декоративной картинки.'
        input_type = (attributes.get('type') or '').lower() if tag == 'input' else ''
        button = tag == 'button' or attributes.get('role') == 'button'
        input_button = tag == 'input' and input_type in ('button', 'image')
        field = tag in ('textarea', 'select') or tag == 'input' and input_type not in (
            'hidden', 'button', 'image', 'submit', 'reset')
        if button or input_button or field:
            references = (attributes.get('aria-labelledby') or '').split()
            named = any(label in by_id and has_label(by_id[label], True) for label in references)
            named = named or bool((attributes.get('aria-label') or '').strip() or (attributes.get('title') or '').strip())
        if button or input_button:
            named = named or has_label(index)
            if tag == 'input':
                named = named or bool((attributes.get('alt') or attributes.get('value') or '').strip())
            if not named:
                yield node, 'unnamed_button', tag, 'У кнопки нет текста или доступной подписи.'
        elif field and not named:
            linked = labels.get(attributes.get('id'), [])
            parent = node['parent']
            while parent is not None:
                ancestor = doc.nodes[parent]
                if ancestor['tag'] == 'label' and 'for' not in attrs[parent]:
                    linked = [*linked, parent]
                    break
                parent = ancestor['parent']
            if not any(has_label(label) for label in linked):
                yield node, 'unnamed_field', tag, 'Добавьте видимую подпись label или доступное имя поля.'
        foreground, background = luminance(colors[index]), backgrounds[index]
        if foreground is None or background is None or not own_text(node):
            continue
        ratio = (max(foreground, background) + .05) / (min(foreground, background) + .05)
        size = re.fullmatch(r'(\d+(?:\.\d+)?)px', style.get('font-size', ''))
        # Report a hint only for explicit colours. Full CSS is resolved in the browser.
        bold = style.get('font-weight') in ('bold', '700', '800', '900')
        threshold = 3 if size and float(size[1]) >= (18.67 if bold else 24) else 4.5
        if ratio < threshold:
            yield node, 'low_contrast', colors[index], f'Возможно, низкий контраст текста ({ratio:.2f}:1). Проверьте в предпросмотре.'
