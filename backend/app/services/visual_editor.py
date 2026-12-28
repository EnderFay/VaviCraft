"""Static HTML inspection and precise source edits, without browser DOM serialization."""
import html
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit
from app.services.design import FONTS, SHADOWS

VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
BLOCKED={'html','head','script','style','meta','link','base','title','noscript','template','svg','path','defs','use'}
TEXT_TAGS={'button','a','p','span','label','li','h1','h2','h3','h4','h5','h6','strong','em','small','b','i','option','div','section','article','main','header','footer','nav','aside','figcaption','td','th','summary'}

PROJECT_STYLE_FIELDS = {
    'background': ('background', 'background-color'),
    'color': ('color',),
    'font': ('font-family',),
    'font_size': ('font-size',),
    'padding_y': ('padding-top', 'padding-bottom', 'padding-block', 'padding-block-start', 'padding-block-end'),
    'gap': ('gap', 'row-gap', 'column-gap'),
    'radius': ('border-radius', 'border-top-left-radius', 'border-top-right-radius',
               'border-bottom-left-radius', 'border-bottom-right-radius'),
    'shadow': ('box-shadow',),
    'button_border': ('border', 'border-width', 'border-style', 'border-color'),
}
INHERITED_TEXT_PROPERTIES = {'color', 'font-family', 'font-size'}
PROPAGATED_STYLES = 'data-vavicraft-inherited-text'
STYLE_TOKENS = re.compile(r'''/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\\.|[;(){}\[\]]''', re.S)


def style_declarations(inline):
    """Split top-level declarations while preserving strings, comments and data URLs."""
    declarations = []
    start = depth = 0
    for token in STYLE_TOKENS.finditer(inline):
        value = token[0]
        if value in ('(', '[', '{'):
            depth += 1
        elif value in (')', ']', '}'):
            depth = max(0, depth - 1)
        elif value == ';' and not depth:
            declarations.append(inline[start:token.start()])
            start = token.end()
    declarations.append(inline[start:])
    return declarations


def declaration_name(declaration):
    match = re.match(r'^\s*(?:/\*.*?\*/\s*)*([\w-]+)\s*:', declaration, re.S)
    if not match:
        return ''
    name = match[1]
    return name if name.startswith('--') else name.lower()

NAVIGATION_SCRIPT='''<script data-vavicraft-navigation="1">
document.addEventListener('click',function(event){
  var button=event.target.closest&&event.target.closest('button[data-vavicraft-href]');
  if(!button||button.disabled||event.defaultPrevented)return;
  var href=button.getAttribute('data-vavicraft-href');if(!href)return;
  var url;try{url=new URL(href,document.baseURI);}catch(error){return;}
  if(!['http:','https:','mailto:','tel:'].includes(url.protocol))return;
  event.preventDefault();event.stopImmediatePropagation();window.location.assign(url.href);
},true);
</script>'''


def validate_link(value):
    if value is None:return None
    if any(ord(char)<32 or ord(char)==127 for char in value) or '\\' in value:
        raise ValueError('Ссылка содержит недопустимые символы.')
    value=value.strip()
    if not value:return ''
    if any(char.isspace() for char in value):
        raise ValueError('В ссылке не должно быть пробелов: используйте %20.')
    parsed=urlsplit(value)
    if (parsed.scheme.lower() not in ('','http','https','mailto','tel') or parsed.netloc and not parsed.scheme
            or parsed.scheme.lower() in ('http','https') and not parsed.netloc):
        raise ValueError('Используйте http(s), mailto, tel, якорь или относительный путь страницы.')
    return value


class Document(HTMLParser):
    def __init__(self,source):
        super().__init__(convert_charrefs=False)
        self.source=source; self.nodes=[]; self.stack=[]
        self.lines=[0]+[match.end() for match in re.finditer('\n',source)]
        self.feed(source); self.close()

    def source_position(self):
        line,column=self.getpos()
        return self.lines[line-1]+column

    def handle_starttag(self,tag,attrs):
        start=self.source_position(); raw=self.get_starttag_text()
        node={'id':len(self.nodes),'tag':tag,'start':start,'start_end':start+len(raw),'end':None,'close_end':None,'parent':self.stack[-1] if self.stack else None,'attrs':attrs,'children':[],'texts':[]}
        if self.stack:
            self.nodes[self.stack[-1]]['children'].append(node['id'])
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(node['id'])

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        self.nodes[-1]['close_end']=self.nodes[-1]['start_end']
        if self.stack and self.nodes[self.stack[-1]]['tag']==tag:
            self.stack.pop()

    def handle_endtag(self,tag):
        for index in range(len(self.stack)-1,-1,-1):
            node=self.nodes[self.stack[index]]
            if node['tag']==tag:
                node['end']=self.source_position()
                ending=re.match(r'</[^>]*>',self.source[node['end']:])
                node['close_end']=node['end']+len(ending[0]) if ending else None
                del self.stack[index:]
                return

    def record_text(self,start,end):
        if self.stack:
            ranges=self.nodes[self.stack[-1]]['texts']
            if ranges and ranges[-1][1]==start:
                ranges[-1]=(ranges[-1][0],end)
            else:
                ranges.append((start,end))

    def handle_data(self,data):
        start=self.source_position()
        self.record_text(start,start+len(data))

    def handle_entityref(self,name):
        start=self.source_position();end=start+1+len(name)
        self.record_text(start,end+(self.source[end:end+1]==';'))

    def handle_charref(self,name):
        start=self.source_position();end=start+2+len(name)
        self.record_text(start,end+(self.source[end:end+1]==';'))


def start_tag(node,attrs):
    return '<'+node['tag']+''.join(' '+key+('="'+html.escape(value,quote=True)+'"' if value is not None else '') for key,value in attrs)+'>'


def patches(source,changes):
    for start,end,value in sorted(changes,reverse=True):
        source=source[:start]+value+source[end:]
    return source


def inspect_page(source,editing=False):
    doc=Document(source); changes=[]
    for node in doc.nodes:
        attrs=[(key,value) for key,value in node['attrs'] if key!='data-vavicraft-node' and not (editing and key.startswith('on'))]
        if editing and node['tag']=='script':
            attrs=[(key,value) for key,value in attrs if key not in ('type','src')]+[('type','application/x-vavicraft-disabled')]
        if editing and node['tag']=='meta' and any(key=='http-equiv' and (value or '').lower()=='refresh' for key,value in attrs):
            attrs=[(key,value) for key,value in attrs if key not in ('http-equiv','content')]
        if node['tag'] not in BLOCKED:
            attrs.append(('data-vavicraft-node',str(node['id'])))
        changes.append((node['start'],node['start_end'],start_tag(node,attrs)))
    return patches(source,changes)


def list_pages(files):
    result=[]
    for name in sorted(files,key=lambda name:(name!='index.html',name)):
        if not name.lower().endswith(('.html','.htm')):
            continue
        title=re.search(r'<title\b[^>]*>(.*?)</title\s*>',files[name],re.IGNORECASE|re.DOTALL)
        label=html.unescape(re.sub('<[^>]*>','',title[1])).strip()[:100] if title else ''
        result.append({'path':name,'title':label or name})
    return result


def edit_element(source,node_id,styles,text=None,image_path=None,link=None,alt=None,*,style_descendants=True,reset_styles=()):
    doc=Document(source)
    if node_id<0 or node_id>=len(doc.nodes) or doc.nodes[node_id]['tag'] in BLOCKED:
        raise ValueError('Элемент не найден. Выберите его заново в режиме редактирования.')
    node=doc.nodes[node_id]
    changes=[]
    if link is not None:
        link=validate_link(link)
        if node['tag'] not in ('a','button'):
            raise ValueError('Ссылка доступна только для элемента <a> или <button>. Выберите саму кнопку.')
    if image_path is not None and node['tag']!='img':
        raise ValueError('Заменить изображение можно только у элемента <img>.')
    if alt is not None and node['tag'] != 'img':
        raise ValueError('Описание доступно только для изображения.')
    if text is not None:
        own_text=[(start,end) for start,end in node['texts'] if html.unescape(source[start:end]).strip()]
        if node['tag'] not in TEXT_TAGS or node['end'] is None or (node['children'] and len(own_text)!=1):
            raise ValueError('У элемента есть вложенная разметка. Выберите сам текст внутри него, чтобы сохранить остальные элементы.')
        start,end=own_text[0] if node['children'] else (node['start_end'],node['end'])
        changes.append((start,end,html.escape(text,quote=False)))
    values={prop: None for field in reset_styles for prop in PROJECT_STYLE_FIELDS[field]}
    for key,value in styles.items():
        if value is None:
            continue
        if key=='font':
            values['font-family']=FONTS[value]
        elif key in ('radius','font_size'):
            values['border-radius' if key=='radius' else 'font-size']=f'{value}px'
        elif key in ('padding_x','padding_y','margin_x','margin_y'):
            prop, axis = key.split('_')
            for side in (('left','right') if axis=='x' else ('top','bottom')):
                values[f'{prop}-{side}']=f'{value}px'
        elif key == 'offset':
            if node['tag'] == 'body':
                raise ValueError('Выберите отдельный элемент страницы для сдвига.')
            inline = dict(node['attrs']).get('style') or ''
            authored = re.findall(r'(?:^|;)\s*translate\s*:\s*([^;]*)', inline, re.IGNORECASE)
            if any(not re.fullmatch(r'var\(--vavicraft-offset\)\s*!important\s*', prop) for prop in authored):
                raise ValueError('У элемента уже задано смещение translate в исходном коде.')
            x, y = value['x'], value['y']
            values['--vavicraft-offset'] = f'{x}px {y}px' if x or y else None
            values['translate'] = 'var(--vavicraft-offset)' if x or y else None
        elif key in ('border_width','min_height','gap'):
            values[key.replace('_','-')]=f'{value}px'
        elif key == 'width_percent':
            values['width'] = f'{value:g}%' if value else 'auto'
            if value:
                values['box-sizing'] = 'border-box'
        elif key == 'layout':
            values['display'] = 'flex' if value in ('row','column') else value
            if value in ('row', 'column'):
                values['flex-direction'] = value
                values['flex-wrap'] = 'wrap' if value == 'row' else 'nowrap'
            if value == 'grid':
                values['grid-template-columns'] = 'repeat(auto-fit,minmax(min(100%,180px),1fr))'
        elif key == 'shadow':
            values['box-shadow'] = SHADOWS[value]
        elif key == 'opacity':
            values['opacity'] = str(value / 100)
        elif key == 'aspect_ratio':
            if node['tag'] != 'img':
                raise ValueError('Кадрирование доступно только для изображения.')
            values['aspect-ratio'] = value
            values['height'] = 'auto'
            if value != 'auto' and not styles.get('object_fit'):
                values['object-fit'] = 'cover'
        elif key in ('font_weight','font_style','text_decoration','text_align','line_height','border_color','border_style','object_fit'):
            values[key.replace('_','-')]=str(value)
        else:
            values[key]=value
    def update_style(target,properties,propagated=()):
        attrs=list(target['attrs'])
        if link is not None and target['id']==node_id:
            attribute='href' if node['tag']=='a' else 'data-vavicraft-href'
            attrs=[(key,value) for key,value in attrs if key!=attribute]
            if link:attrs.append((attribute,link))
        if image_path is not None and target['id']==node_id:
            # srcset and picture sources otherwise take precedence over src.
            attrs=[(key,value) for key,value in attrs if key not in ('src','srcset','sizes')]+[('src',image_path)]
        if alt is not None and target['id'] == node_id:
            attrs=[(key,value) for key,value in attrs if key != 'alt']+[('alt',alt)]
        if properties:
            original=dict(attrs)
            declarations=style_declarations(original.get('style') or '')
            inline=';'.join(part for part in declarations if declaration_name(part) not in properties).strip('; ')
            for key,value in properties.items():
                if value is not None:
                    inline+=('; ' if inline else '')+key+': '+value+' !important'
            inherited=set((original.get(PROPAGATED_STYLES) or '').split())
            inherited.difference_update(properties)
            inherited.update(prop for prop in propagated if properties[prop] is not None)
            attrs=[(key,value) for key,value in attrs if key not in ('style',PROPAGATED_STYLES)]
            if inline:attrs.append(('style',inline))
            if inherited:attrs.append((PROPAGATED_STYLES,' '.join(sorted(inherited))))
        changes.append((target['start'],target['start_end'],start_tag(target,attrs)))
    if values or image_path is not None or link is not None or alt is not None:
        update_style(node,values)
        if image_path is not None:
            for parent in doc.nodes:
                if parent['tag']=='picture' and node_id in parent['children']:
                    for child_id in parent['children']:
                        child=doc.nodes[child_id]
                        if child['tag']=='source':
                            attrs=[(key,value) for key,value in child['attrs'] if key not in ('srcset','sizes')]
                            changes.append((child['start'],child['start_end'],start_tag(child,attrs)))
        typography={key:value for key,value in values.items() if key in ('font-family','font-size','color','font-weight','font-style','text-decoration','line-height')}
        if typography and style_descendants:
            pending=[(child_id,typography) for child_id in node['children']]
            while pending:
                child_id,properties=pending.pop()
                child=doc.nodes[child_id]
                if child['tag'] in BLOCKED:
                    continue
                attrs=dict(child['attrs'])
                inherited=set((attrs.get(PROPAGATED_STYLES) or '').split())
                own={declaration_name(part) for part in style_declarations(attrs.get('style') or '')}-inherited
                continued={prop:value for prop,value in properties.items()
                           if prop not in INHERITED_TEXT_PROPERTIES or prop not in own}
                updates={prop:value for prop,value in continued.items() if value is not None or prop in inherited}
                if updates:
                    update_style(child,updates,updates.keys() & INHERITED_TEXT_PROPERTIES)
                pending.extend((child_id,continued) for child_id in child['children'] if continued)
    if link and node['tag']=='button' and not any(item['tag']=='script' and ('data-vavicraft-navigation','1') in item['attrs'] for item in doc.nodes):
        body=next((item for item in doc.nodes if item['tag']=='body' and item['end'] is not None),None)
        position=body['end'] if body else len(source)
        changes.append((position,position,NAVIGATION_SCRIPT))
    return patches(source,changes)
