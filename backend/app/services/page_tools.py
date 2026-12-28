"""Static structure, page metadata and CSS variants. No model calls."""
import html
import json
import posixpath
import re
from uuid import uuid4
from app.services.visual_editor import (
    Document, VOID, BLOCKED, PROJECT_STYLE_FIELDS, patches, start_tag,
)
from app.services.site_editor import block_markup

COMPONENT_ATTRS = {'data-vavicraft-component','data-vavicraft-component-name','data-vavicraft-instance'}

RULES=re.compile(r'<style\b[^>]*data-vavicraft-variants="1"[^>]*>.*?</style\s*>',re.I|re.S)
DEVICE_QUERIES = {
    'desktop': '(min-width:1024px)',
    'tablet': '(600px < width < 1024px)',
    'mobile': '(max-width:600px)',
}
VARIANTS = (*DEVICE_QUERIES, 'hover', 'focus')
GRID_CONTAINERS = {'body','div','section','article','main','header','footer','aside','figure','form','ul','ol','li'}
LAYOUT_PROPERTIES = {'display', 'grid', 'grid-template', 'grid-template-columns', 'grid-auto-flow',
                     'flex-flow', 'flex-direction', 'flex-wrap'}
BASE_PROPERTIES = re.compile(
    r'color|background(?:-color)?|font(?:-size)?|'
    r'padding(?:-(?:left|right|top|bottom|inline|block)(?:-start|-end)?)?|'
    r'border(?:-(?:color|top|right|bottom|left)(?:-color)?)?'
)
NUMBERS={'font_size':('font-size',8,200,'px'),'padding_x':('padding',0,200,'px'),'padding_y':('padding',0,200,'px')}


def declarations(values):
    result={}
    for key,value in values.items():
        if key in ('background','color','border_color'):
            if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',value):raise ValueError('Некорректный цвет состояния.')
            result[key.replace('_','-')]=value
        elif key in NUMBERS:
            prop,low,high,unit=NUMBERS[key]
            if type(value) not in (int,float) or not low<=value<=high:raise ValueError('Некорректный размер состояния.')
            if key.startswith('padding_'):
                for side in (('left','right') if key=='padding_x' else ('top','bottom')):result['padding-'+side]=str(value)+unit
            else:result[prop]=str(value)+unit
        elif key=='hidden' and type(value) is bool:
            if value:result['display']='none'
        elif key == 'columns' and type(value) is int and 1 <= value <= 12:
            result.update({'display': 'grid', 'grid-template-columns': f'repeat({value},minmax(0,1fr))',
                           'grid-auto-flow': 'row'})
        elif key == 'navigation' and value in ('row', 'column'):
            result.update(display='flex', **{'flex-direction': value,
                                             'flex-wrap': 'wrap' if value == 'row' else 'nowrap'})
        else:raise ValueError('Неизвестная настройка состояния.')
    if values.get('hidden') is True:
        result['display'] = 'none'
    return result


def config(node,key):
    raw=dict(node['attrs']).get('data-vavicraft-'+key,'{}')
    try:
        value=json.loads(raw)
        if not isinstance(value,dict):raise ValueError()
        if key!='base':declarations(value)
        return value
    except (ValueError,TypeError):raise ValueError('Не удалось прочитать настройки элемента. Проверьте его исходный код.')


def rebuild_rules(source):
    source=RULES.sub('',source);doc=Document(source);rules=[]
    for node in doc.nodes:
        attrs=dict(node['attrs']);token=attrs.get('data-vavicraft-style')
        if not token or not re.fullmatch(r'[0-9a-f]{16}',token):continue
        selector=f':is(#vavicraft-specificity:not(*),[data-vavicraft-style="{token}"])'
        base=config(node,'base')
        safe_base = {
            key: value for key, value in base.items()
            if (key in LAYOUT_PROPERTIES or BASE_PROPERTIES.fullmatch(key))
            and isinstance(value,str) and re.fullmatch(r'[^{}<>;]+',value)
        }
        if safe_base:rules.append(selector+'{'+''.join(f'{key}:{value} !important;' for key,value in safe_base.items())+'}')
        for mode in VARIANTS:
            values=config(node,mode)
            props=declarations(values)
            if not props:continue
            query=DEVICE_QUERIES.get(mode)
            state=selector if query else selector+':'+mode
            css=state+'{'+''.join(f'{key}:{value} !important;' for key,value in props.items())+'}'
            if 'navigation' in values:
                layout = {key: value for key, value in props.items() if key.startswith('flex-')}
                css += state+' > :where(ul,ol):only-child{display:flex !important;'+''.join(
                    f'{key}:{value} !important;' for key,value in layout.items())+'}'
            text={key:value for key,value in props.items() if key in ('color','font-size')}
            if text:css+=state+' :where(span,strong,em,b,i,small){'+''.join(f'{key}:{value} !important;' for key,value in text.items())+'}'
            if query:css='@media'+query+'{'+css+'}'
            rules.append(css)
    if not rules:return source
    block='<style data-vavicraft-variants="1">\n'+'\n'.join(rules)+'\n</style>'
    body=next((node for node in doc.nodes if node['tag']=='body' and node['end'] is not None),None)
    position=body['end'] if body else len(source)
    return source[:position]+block+source[position:]


def set_variants(source,node_id,variants,*,reset_styles=()):
    doc=Document(source)
    if node_id>=len(doc.nodes) or doc.nodes[node_id]['tag'] in BLOCKED:raise ValueError('Элемент не найден.')
    node=doc.nodes[node_id];attrs=dict(node['attrs']);base=config(node,'base');properties=set()
    for field in reset_styles:
        for prop in PROJECT_STYLE_FIELDS[field]:
            base.pop(prop,None)
    for mode,values in variants.items():
        if values is None:continue
        if mode in ('hover','focus') and node['tag'] not in ('a','button'):raise ValueError('Состояния доступны для кнопки или ссылки.')
        if 'columns' in values and (mode not in DEVICE_QUERIES or node['tag'] not in GRID_CONTAINERS):
            raise ValueError('Число колонок задаётся для контейнера в настройках устройства.')
        if 'navigation' in values and (mode not in DEVICE_QUERIES or node['tag'] != 'nav'):
            raise ValueError('Раскладка навигации доступна для элемента nav в настройках устройства.')
        properties.update(declarations(values));attrs['data-vavicraft-'+mode]=json.dumps(values,separators=(',',':'))
    if any(prop.startswith('padding-') for prop in properties):
        properties.update(('padding','padding-inline','padding-block',
                           'padding-inline-start','padding-inline-end','padding-block-start','padding-block-end'))
    if 'grid-template-columns' in properties:properties.update(('grid','grid-template'))
    if 'flex-direction' in properties:properties.add('flex-flow')
    if 'font-size' in properties:properties.add('font')
    if 'background' in properties:properties.add('background-color')
    if 'border-color' in properties:properties.update(['border',*(f'border-{side}' for side in ('top','right','bottom','left')),*(f'border-{side}-color' for side in ('top','right','bottom','left'))])
    attrs.setdefault('data-vavicraft-style',uuid4().hex[:16])
    # A stylesheet state cannot override author inline !important. Preserve its
    # normal value as a base rule, then allow the state rule to win.
    changes=[]
    targets=[node]+[item for item in doc.nodes if node['start_end']<=item['start']<(node['end'] or node['start_end'])]
    for target in targets:
        current=attrs if target is node else dict(target['attrs'])
        inline=current.get('style','')
        ordered=[]
        target_properties = properties if target is node else properties & {'color','font-size','font'}
        for prop in target_properties:
            found=re.search(r'(^|;)\s*'+re.escape(prop)+r'\s*:\s*([^;]+)',inline,re.I)
            if found:ordered.append((found.start(),prop))
        for _,prop in sorted(ordered):
            pattern=r'(^|;)\s*'+re.escape(prop)+r'\s*:\s*([^;]+)'
            match=re.search(pattern,inline,re.I)
            if match:
                value=re.sub(r'\s*!important\s*$','',match[2],flags=re.I).strip()
                if target is node and re.fullmatch(r'[^{}<>;]+',value):base.pop(prop,None);base[prop]=value
                inline=re.sub(pattern,lambda m:m[1]+prop+':'+re.sub(r'\s*!important\s*$','',m[2],flags=re.I),inline,flags=re.I)
        if 'style' in current:current['style']=inline
        if target is node:current['data-vavicraft-base']=json.dumps(base,separators=(',',':'))
        changes.append((target['start'],target['start_end'],start_tag(target,list(current.items()))))
    return rebuild_rules(patches(source,changes))


def node_end(node):
    if node['tag'] in VOID:return node['start_end']
    if node['close_end'] is None:raise ValueError('Для изменения структуры нужен элемент с явным закрывающим тегом.')
    return node['close_end']


INSERT_CONTAINERS = {'body','div','section','article','main','header','footer','nav','aside','li','td','th','form','figure','blockquote'}

MOVE_POSITIONS = ('before', 'after', 'inside')
FLOW_CONTAINERS = INSERT_CONTAINERS | {'dialog', 'fieldset', 'details', 'dd', 'figcaption', 'search'}
RESTRICTED_CHILDREN = {
    'ul': {'li'}, 'ol': {'li'}, 'menu': {'li'}, 'dl': {'dt', 'dd'},
    'thead': {'tr'}, 'tbody': {'tr'}, 'tfoot': {'tr'}, 'tr': {'td', 'th'},
    'select': {'option', 'optgroup'}, 'optgroup': {'option'},
}
CONTEXTUAL_TAGS = set().union(*RESTRICTED_CHILDREN.values(), {
    'caption', 'col', 'colgroup', 'thead', 'tbody', 'tfoot', 'summary', 'legend',
    'figcaption', 'source', 'track', 'area', 'param', 'rp', 'rt',
})
# These children have position-dependent HTML rules or move with their parent.
FIXED_CHILDREN = {'summary', 'legend', 'figcaption', 'caption', 'colgroup', 'thead', 'tfoot'}
UNSUPPORTED_ANCESTORS = BLOCKED - {'html'} | {'math', 'iframe'}
HTML_WHITESPACE = ' \t\r\n\f'


def ancestors(doc, node):
    while node is not None:
        yield node
        parent = node['parent']
        node = doc.nodes[parent] if parent is not None else None


def component_ancestor(doc, node, skip_self=False):
    chain = ancestors(doc, node)
    if skip_self:
        next(chain, None)
    for item in chain:
        attrs = dict(item['attrs'])
        if attrs.get('data-vavicraft-component'):
            return attrs
    return {}


class BlockMove:
    def __init__(self, doc, node):
        if (node['tag'] in FIXED_CHILDREN | {'body'} or node['parent'] is None
                or any(item['tag'] in UNSUPPORTED_ANCESTORS for item in ancestors(doc, node))):
            raise ValueError('Выберите отдельный элемент страницы.')
        self.doc = doc
        self.node = node
        self.end = node_end(node)
        if component_ancestor(doc, node, skip_self=True).get('data-vavicraft-instance'):
            raise ValueError('Выберите связанную копию целиком или откройте её источник.')
        subtree = [item for item in doc.nodes if node['start'] <= item['start'] < self.end]
        self.tags = {item['tag'] for item in subtree}
        self.contains_component = any(dict(item['attrs']).get('data-vavicraft-component') for item in subtree)
        # Adjacent indentation alone never changes the order.
        self.unchanged_start = node['start']
        self.unchanged_end = self.end
        source = doc.source
        while self.unchanged_start and source[self.unchanged_start - 1] in HTML_WHITESPACE:
            self.unchanged_start -= 1
        while self.unchanged_end < len(source) and source[self.unchanged_end] in HTML_WHITESPACE:
            self.unchanged_end += 1

    def destination(self, target, position):
        if (target is self.node or self.node['start'] <= target['start'] < self.end
                or target['tag'] in BLOCKED or position not in MOVE_POSITIONS):
            return None
        if position == 'inside':
            parent = target
            if parent['tag'] not in FLOW_CONTAINERS | RESTRICTED_CHILDREN.keys():
                return None
            offset = parent['end']
        else:
            if target['parent'] is None or target['tag'] == 'body':
                return None
            parent = self.doc.nodes[target['parent']]
            if target['tag'] not in VOID and target['close_end'] is None:
                return None
            offset = target['start'] if position == 'before' else node_end(target)
        if offset is None:
            return None
        chain_tags = {item['tag'] for item in ancestors(self.doc, parent)}
        if chain_tags & UNSUPPORTED_ANCESTORS:
            return None
        component = component_ancestor(self.doc, parent)
        if component.get('data-vavicraft-instance') or (component and self.contains_component):
            return None
        tag, parent_tag = self.node['tag'], parent['tag']
        same_parent = parent['id'] == self.node['parent']
        if parent_tag in RESTRICTED_CHILDREN:
            if tag not in RESTRICTED_CHILDREN[parent_tag]:
                return None
        elif not same_parent and (parent_tag not in FLOW_CONTAINERS or tag in CONTEXTUAL_TAGS):
            return None
        if (position == 'before' and target['tag'] in {'summary', 'legend'}
                or (parent_tag == 'picture' and (tag == 'img' or target['tag'] == 'img'))):
            return None
        if parent_tag == 'table' and (tag != 'tbody' or target['tag'] != 'tbody'):
            return None
        if parent_tag == 'figure' and parent['children']:
            first = self.doc.nodes[parent['children'][0]]
            last = self.doc.nodes[parent['children'][-1]]
            if ((position == 'before' and target is first and first['tag'] == 'figcaption')
                    or (last is not first and last['tag'] == 'figcaption'
                        and (position == 'inside' or (position == 'after' and target is last)))):
                return None
        if not same_parent:
            if chain_tags & self.tags & {'form', 'label', 'main'} or chain_tags & {'button', 'a', 'label'}:
                return None
            if 'main' in self.tags and chain_tags & {'article', 'aside', 'footer', 'header', 'nav'}:
                return None
            if self.tags & {'header', 'footer'} and chain_tags & {'address', 'header', 'footer'}:
                return None
        return offset

    def changes_order(self, offset):
        return not self.unchanged_start <= offset <= self.unchanged_end


def insertion_point(doc,node):
    parent = node if node['tag']=='body' else doc.nodes[node['parent']] if node['parent'] is not None else None
    if not parent or parent['tag'] not in INSERT_CONTAINERS:
        raise ValueError('Выберите блок или элемент внутри раздела страницы.')
    return node['end'] if node['tag']=='body' else node_end(node)


def insert_positions(doc, node):
    if node['tag'] == 'body' or node['tag'] in BLOCKED:
        return []
    parent = doc.nodes[node['parent']] if node['parent'] is not None else None
    positions = []
    if parent and parent['tag'] in INSERT_CONTAINERS and (node['tag'] in VOID or node['close_end'] is not None):
        positions.extend(('before', 'after'))
    if node['tag'] in INSERT_CONTAINERS and node['end'] is not None:
        positions.append('inside')
    return positions


def insert_markup(kind, image_path, text, text_tag, alt):
    if kind == 'text' and text is not None:
        if not text.strip():
            raise ValueError('Введите текст.')
        if text_tag not in ('p', 'h2', 'h3', 'blockquote'):
            raise ValueError('Выберите вид текста.')
        return f'<{text_tag} style="white-space:pre-wrap">{html.escape(text)}</{text_tag}>'
    if kind == 'image':
        if not image_path:
            raise ValueError('Выберите изображение из галереи.')
        description = 'Новое изображение' if alt is None else alt
        return f'<img src="{html.escape(image_path,quote=True)}" alt="{html.escape(description,quote=True)}" style="max-width:100%;height:auto">'
    templates = {'text': '<p>Новый текст</p>', 'button': '<button type="button">Новая кнопка</button>',
                 'section': '<section><h2>Новый раздел</h2><p>Добавьте описание.</p></section>'}
    return templates[kind] if kind in templates else block_markup(kind)


def detach_components(source):
    if 'data-vavicraft-component' not in source:
        return source
    changes = []
    for node in Document(source).nodes:
        attrs = [(key,value) for key,value in node['attrs'] if key not in COMPONENT_ATTRS]
        if attrs != node['attrs']:
            changes.append((node['start'],node['start_end'],start_tag(node,attrs)))
    return patches(source,changes)


def structure(source,node_id,action,kind='text',image_path=None,target_id=None,position='before',
              *,placement=None,text=None,text_tag='p',alt=None):
    doc=Document(source)
    if action == 'insert' and placement == 'page':
        body = next((node for node in doc.nodes if node['tag'] == 'body'), None)
        root = next((node for node in doc.nodes if node['tag'] == 'html'), None)
        end = next((node['end'] for node in (body, root) if node and node['end'] is not None), len(source))
        content = insert_markup(kind, image_path, text, text_tag, alt)
        return rebuild_rules(source[:end]+'\n'+content+'\n'+source[end:])
    if node_id is None:
        raise ValueError('Выберите элемент.')
    if node_id<0 or node_id>=len(doc.nodes):raise ValueError('Элемент не найден.')
    node=doc.nodes[node_id]
    if node['tag'] in BLOCKED or node['tag']=='body' and action!='insert':raise ValueError('Этот элемент нельзя удалить, переместить или копировать.')
    if action=='insert':
        if placement is None:
            destination = insertion_point(doc, node)
        else:
            if placement not in insert_positions(doc, node):
                raise ValueError('Выберите другое место для вставки.')
            destination = {'before': node['start'], 'after': node['close_end'] or node['start_end'], 'inside': node['end']}[placement]
        if destination is None:
            raise ValueError('У элемента нет закрывающего тега.')
        content = insert_markup(kind, image_path, text, text_tag, alt)
        return rebuild_rules(source[:destination]+'\n'+content+'\n'+source[destination:])
    if action=='move':
        if target_id is None or not 0<=target_id<len(doc.nodes):
            raise ValueError('Место вставки не найдено.')
        move = BlockMove(doc, node)
        destination = move.destination(doc.nodes[target_id], position)
        if destination is None:
            raise ValueError('В это место нельзя переместить выбранный элемент.')
        if not move.changes_order(destination):
            return source
        return patches(source,[(node['start'],move.end,''),(destination,destination,source[node['start']:move.end])])
    end=node_end(node)
    if action=='delete':
        # picture sources belong to the image and are useless on their own.
        if node['tag']=='img' and node['parent'] is not None:
            parent=doc.nodes[node['parent']]
            if parent['tag']=='picture' and sum(doc.nodes[child]['tag']=='img' for child in parent['children'])==1:
                node=parent
                end=node_end(parent)
        return rebuild_rules(source[:node['start']]+source[end:])
    if action=='duplicate':
        subtree=[item for item in doc.nodes if node['start']<=item['start']<end]
        if any(item['tag'] in ('script','iframe','style') for item in subtree):raise ValueError('Блок со скриптом, стилем или iframe копируйте через код.')
        mapping={dict(item['attrs'])['id']:dict(item['attrs'])['id']+'-copy-'+uuid4().hex[:8] for item in subtree if dict(item['attrs']).get('id')}
        edits=[]
        for item in subtree:
            attrs={key:value for key,value in item['attrs'] if key not in COMPONENT_ATTRS}
            if attrs.get('id') in mapping:attrs['id']=mapping[attrs['id']]
            for key in ('for','aria-labelledby','aria-describedby','aria-controls','aria-owns','aria-activedescendant','headers'):
                if key in attrs:attrs[key]=' '.join(mapping.get(part,part) for part in attrs[key].split())
            for key in ('href','xlink:href','data-vavicraft-href'):
                if attrs.get(key,'').startswith('#') and attrs[key][1:] in mapping:attrs[key]='#'+mapping[attrs[key][1:]]
            for key,value in list(attrs.items()):
                if value and 'url(' in value:attrs[key]=re.sub(r'url\(\s*([\'"]?)#([^\s)\'\"]+)\1\s*\)',lambda match:'url('+match[1]+'#'+mapping.get(match[2],match[2])+match[1]+')',value)
            if 'data-vavicraft-style' in attrs:attrs['data-vavicraft-style']=uuid4().hex[:16]
            edits.append((item['start']-node['start'],item['start_end']-node['start'],start_tag(item,list(attrs.items()))))
        copied=patches(source[node['start']:end],edits)
        return rebuild_rules(source[:end]+'\n'+copied+source[end:])
    siblings=[item for item in doc.nodes if item['parent']==node['parent'] and item['tag'] not in BLOCKED]
    index=next(index for index,item in enumerate(siblings) if item['id']==node_id);other=index+(-1 if action=='up' else 1)
    if not 0<=other<len(siblings):raise ValueError('В этом направлении нет соседнего элемента.')
    neighbor=siblings[other];neighbor_end=node_end(neighbor)
    return patches(source,[(node['start'],end,source[neighbor['start']:neighbor_end]),(neighbor['start'],neighbor_end,source[node['start']:end])])


def page_metadata_nodes(doc):
    """Find document metadata, including when the HTML or head tag is omitted."""
    for node in doc.nodes:
        parent = node['parent']
        if parent is None or doc.nodes[parent]['tag'] in ('head', 'html'):
            if node['tag'] in ('title', 'meta', 'link'):
                yield node


def metadata(source):
    doc=Document(source);result={'title':'','description':'','favicon':''}
    for node in page_metadata_nodes(doc):
        attrs=dict(node['attrs'])
        if node['tag']=='title' and node['end'] is not None:result['title']=html.unescape(source[node['start_end']:node['end']])
        if node['tag']=='meta' and (attrs.get('name') or '').strip().lower()=='description':result['description']=attrs.get('content') or ''
        if node['tag']=='meta' and (attrs.get('name') or '').strip().lower()=='vavicraft-preview-storage':
            key=attrs.get('content') or ''
            if re.fullmatch(r'[a-z0-9][a-z0-9-]{0,47}',key):
                result.setdefault('preview_storage',key)
        if node['tag']=='link' and 'icon' in (attrs.get('rel') or '').lower().split():result['favicon']=attrs.get('href') or ''
    return result


def set_metadata(source,values):
    doc=Document(source);changes=[];extra=[]
    for key,value in values.items():
        nodes=[]
        for node in page_metadata_nodes(doc):
            attrs=dict(node['attrs'])
            if key=='title' and node['tag']=='title' or key=='description' and node['tag']=='meta' and (attrs.get('name') or '').strip().lower()=='description' or key=='favicon' and node['tag']=='link' and 'icon' in (attrs.get('rel') or '').lower().split():nodes.append(node)
        markup='<title>'+html.escape(value)+'</title>' if key=='title' else '<meta name="description" content="'+html.escape(value,quote=True)+'">' if key=='description' else '<link rel="icon" href="'+html.escape(value,quote=True)+'">' if value else ''
        for index,node in enumerate(nodes):changes.append((node['start'],node_end(node),markup if index==0 else ''))
        if not nodes and markup:extra.append(markup)
    if extra:
        head=next((node for node in doc.nodes if node['tag']=='head'),None)
        if head:
            position=head['end'] if head['end'] is not None else head['start_end']
            changes.append((position,position,'\n'+'\n'.join(extra)+'\n'))
        else:
            root=next((node for node in doc.nodes if node['tag']=='html'),None)
            doctype=re.match(r'^\s*<!doctype\s+html[^>]*>',source,re.I)
            position=root['start_end'] if root else doctype.end() if doctype else 0
            changes.append((position,position,'<head>'+'\n'.join(extra)+'</head>'))
    return patches(source,changes)
