// This function runs inside the sandboxed preview, never in a published site.
function vaviPreviewBridge(config) {
  const send=(type,data={})=>parent.postMessage({vavicraft:config.channel,type,...data},'*');
  let selected=null,host,box,gear,shadow,inlineInput;
  let drag=null,offsetRevision=0,suppressMoveClick=false;
  const pendingOffsets=new Map();
  const touchedText = new Map();
  const readOffset=(element,style=getComputedStyle(element))=>{
    const tag=element.tagName.toLowerCase();
    if (tag==='body'||['none','contents','table-column','table-column-group'].includes(style.display)
        ||(style.display==='inline'&&!['img','video','canvas','iframe','embed','object'].includes(tag))
        ||element.closest?.('[data-vavicraft-instance]')) return null;
    const translate=element.style?.getPropertyValue?.('translate');
    if (translate==='var(--vavicraft-offset)') {
      const match=element.style.getPropertyValue('--vavicraft-offset').trim().match(/^(-?\d+)px (-?\d+)px$/);
      if (match) return {x:Number(match[1]),y:Number(match[2])};
    }
    return translate||(style.translate&&style.translate!=='none')?null:{x:0,y:0};
  };
  const textInfo=element=>{
    const own=Array.from(element.childNodes||[]).filter(node=>node.nodeType===3&&node.textContent.trim());
    const allowed=/^(button|a|p|span|label|li|h[1-6]|strong|em|small|b|i|option|div|section|article|main|header|footer|nav|aside|figcaption|td|th|summary)$/i.test(element.tagName);
    return {can_text:allowed&&(!element.children.length||own.length===1),text:element.children.length&&own.length===1?own[0].textContent:element.textContent||'',own_text:!!element.children.length&&own.length===1};
  };
  const describe=()=>{
    const style=getComputedStyle(selected);
    const component=selected.closest?.('[data-vavicraft-component]');
    const targets=Array.from(selected.querySelectorAll?.('[data-vavicraft-node]')||[]).filter(element=>textInfo(element).can_text&&textInfo(element).text.trim()).slice(0,30).map(element=>({node_id:Number(element.dataset.vavicraftNode),tag:element.tagName.toLowerCase(),text:textInfo(element).text.slice(0,80)}));
    return {node_id:Number(selected.dataset.vavicraftNode),tag:selected.tagName.toLowerCase(),offset:readOffset(selected,style),...textInfo(selected),text_targets:targets,background:style.backgroundColor,color:style.color,radius:style.borderRadius,font_size:style.fontSize,
      font_weight:style.fontWeight,font_style:style.fontStyle,text_decoration:style.textDecorationLine,text_align:style.textAlign,line_height:style.lineHeight,
      padding_x:style.paddingLeft,padding_y:style.paddingTop,border_width:style.borderTopWidth,border_style:style.borderTopStyle,border_color:style.borderTopColor,
      margin_x:style.marginLeft,margin_y:style.marginTop,width_percent:selected.style?.width?.endsWith('%')?parseFloat(selected.style.width):'',
      min_height:style.minHeight,gap:style.gap,opacity:style.opacity,object_fit:style.objectFit,alt:selected.getAttribute?.('alt')||'',
      link:selected.getAttribute?.(selected.tagName.toLowerCase()==='button'?'data-vavicraft-href':'href')||'',
      component_id:component?.getAttribute('data-vavicraft-component')||null,
      component_copy:!!component?.getAttribute('data-vavicraft-instance')};
  };
  const position=()=>{
    if(!selected||!host) return;
    const rect=selected.getBoundingClientRect();
    box.style.cssText=`position:fixed;pointer-events:none;box-sizing:border-box;border:2px solid #168269;border-radius:3px;left:${rect.left}px;top:${rect.top}px;width:${rect.width}px;height:${rect.height}px`;
    gear.style.cssText=`all:initial;position:fixed;display:grid;place-items:center;width:30px;height:30px;border-radius:7px;background:#168269;color:white;font:20px system-ui;cursor:pointer;box-shadow:0 2px 8px #0003;left:${Math.max(0,Math.min(innerWidth-32,rect.right-16))}px;top:${Math.max(0,Math.min(innerHeight-32,rect.top-15))}px`;
  };
  function select(target, open) {
    if (selected !== target) finishDrag();
    selected = target;
    const visible = !target.getClientRects || target.getClientRects().length > 0;
    if (host) {
      host.hidden = !visible;
      host.style.setProperty?.('display', visible ? 'block' : 'none', 'important');
    }
    if (visible) position();
    send('select', {element: describe(), open});
  }

  function paintOffset(target,{x,y}) {
    if (x||y) {
      target.style.setProperty('--vavicraft-offset',`${x}px ${y}px`,'important');
      target.style.setProperty('translate','var(--vavicraft-offset)','important');
    } else {
      target.style.removeProperty('--vavicraft-offset');
      target.style.removeProperty('translate');
    }
  }

  function restoreStyle(element,style) {
    if (style===null) element.removeAttribute('style');
    else element.setAttribute('style',style);
  }

  function finishDrag(offset) {
    if (!drag) return;
    const {id,target,start,originalStyle,preview}=drag;
    drag=null;
    if (target.hasPointerCapture(id)) target.releasePointerCapture(id);
    if (!preview) return;
    if (offset&&(offset.x!==start.x||offset.y!==start.y)) {
      paintOffset(target,offset);
      const revision=++offsetRevision;
      const node_id=target.dataset.vavicraftNode;
      pendingOffsets.set(node_id,{offset,revision,originalStyle});
      send('offset-draft',{node_id:Number(node_id),offset,revision});
    } else restoreStyle(target,originalStyle);
    position();
  }

  function offsetAt(x,y) {
    const clamp=value=>Math.max(-300,Math.min(300,Math.round(value)));
    return {x:clamp(drag.start.x+x-drag.startX),y:clamp(drag.start.y+y-drag.startY)};
  }

  function bindOffsetDrag() {
    document.addEventListener('pointerdown',event=>{
      if (drag) return;
      suppressMoveClick=false;
      if (!event.shiftKey||event.pointerType!=='mouse'||event.button!==0||event.composedPath().includes(host)) return;
      const hit=event.target.closest?.('[data-vavicraft-node]');
      if (!hit||hit.closest('[data-vavicraft-instance]')) return;
      const target=readOffset(hit)||!selected?.contains(hit)?hit:selected;
      const start=readOffset(target);
      if (!start) return;
      event.preventDefault();
      inlineInput?.blur();
      if (target!==selected) select(target,false);
      drag={id:event.pointerId,target,start,startX:event.clientX,startY:event.clientY,originalStyle:target.getAttribute('style')};
      target.setPointerCapture(event.pointerId);
    },true);
    document.addEventListener('pointermove',event=>{
      if (drag?.id!==event.pointerId) return;
      if (!(event.buttons&1)) {finishDrag();return;}
      if (!drag.preview&&Math.hypot(event.clientX-drag.startX,event.clientY-drag.startY)<3) return;
      suppressMoveClick=true;
      drag.preview=offsetAt(event.clientX,event.clientY);
      paintOffset(drag.target,drag.preview);
      position();
    },true);
    document.addEventListener('pointerup',event=>{
      if (drag?.id!==event.pointerId) return;
      finishDrag(offsetAt(event.clientX,event.clientY));
    },true);
    document.addEventListener('pointercancel',event=>{if(drag?.id===event.pointerId)finishDrag();},true);
    document.addEventListener('dragstart',event=>{if(drag)event.preventDefault();},true);
    window.addEventListener('blur',()=>finishDrag());
    document.addEventListener('keydown',event=>{
      if (event.key==='Escape'&&drag) {
        event.preventDefault();
        finishDrag();
      }
    });
  }
  function applySnapshot(markup, textIds, confirmedOffsetRevision) {
    const snapshot = new DOMParser().parseFromString(markup, 'text/html');
    const incoming = new Map(Array.from(snapshot.querySelectorAll('[data-vavicraft-node]'), node => [node.dataset.vavicraftNode,node]));
    const changes = new Set(textIds.map(String));
    for (const element of document.querySelectorAll('[data-vavicraft-node]')) {
      const id = element.dataset.vavicraftNode;
      const next = incoming.get(id);
      if (!next) continue;
      for (const name of ['style','data-vavicraft-style','href','data-vavicraft-href','alt']) {
        const value = next.getAttribute(name);
        if (value === element.getAttribute(name)) continue;
        if (value === null) element.removeAttribute(name);
        else element.setAttribute(name,value);
      }
      const pending=pendingOffsets.get(id);
      if (pending?.revision>confirmedOffsetRevision) {
        pending.originalStyle=next.getAttribute('style');
        paintOffset(element,pending.offset);
      } else if (pending) pendingOffsets.delete(id);
      if (drag?.target===element) {
        drag.originalStyle=element.getAttribute('style');
        if (drag.preview) paintOffset(element,drag.preview);
      }
      if (changes.has(id) && !touchedText.has(id)) {
        const textNode = Array.from(element.childNodes).find(node=>node.nodeType===3&&node.textContent.trim());
        touchedText.set(id,element.children.length?textNode:element);
      }
      const target = touchedText.get(id);
      if (target) {
        const text = target === element ? next.textContent :
          (Array.from(next.childNodes).find(node=>node.nodeType===3&&node.textContent.trim())?.textContent || '');
        if (target.textContent !== text) target.textContent = text;
      }
      if (!changes.has(id)) touchedText.delete(id);
    }
    for (const selector of ['style[data-vavicraft-variants]','style#vavicraft-quick-design']) {
      const next = snapshot.querySelector(selector);
      const current = document.querySelector(selector);
      if (!next) {
        current?.remove();
      } else if (current) {
        current.textContent = next.textContent;
      } else {
        const style = document.createElement('style');
        if (next.id) style.id = next.id;
        else style.setAttribute('data-vavicraft-variants','1');
        style.textContent = next.textContent;
        document.body.append(style);
      }
    }
    position();
  }

  function editText(target) {
    if (!shadow || inlineInput || !textInfo(target).can_text || target.closest?.('[data-vavicraft-instance]')) return;
    const original = textInfo(target).text.slice(0,4000);
    const nodeId = Number(target.dataset.vavicraftNode);
    const style = getComputedStyle(target);
    const range = document.createRange();
    const textNode = Array.from(target.childNodes).find(node=>node.nodeType===3&&node.textContent.trim());
    if (textNode) range.selectNodeContents(textNode);
    else range.selectNodeContents(target);
    const rangeRect = range.getBoundingClientRect();
    const rect = rangeRect.width ? rangeRect : target.getBoundingClientRect();
    const input = document.createElement('textarea');
    inlineInput = input;
    input.value = original;
    input.maxLength = 4000;
    input.rows = 1;
    input.setAttribute('aria-label','Редактировать текст на странице');
    input.title = 'Enter — закончить ввод, Esc — отменить ввод';
    const left = Math.max(0, Math.min(innerWidth - 90, rect.left));
    const top = Math.max(0, Math.min(innerHeight - 44, rect.top));
    Object.assign(input.style,{
      position:'fixed',left:left+'px',top:top+'px',
      width:Math.min(innerWidth-left-6,Math.max(112,rect.width+48))+'px',
      minHeight:Math.max(34,rect.height+12)+'px',
      boxSizing:'border-box',pointerEvents:'auto',padding:'4px 6px',border:'2px solid #168269',
      borderRadius:'4px',background:'#fff',color:'#111',fontFamily:style.fontFamily,
      fontSize:style.fontSize,fontWeight:style.fontWeight,fontStyle:style.fontStyle,zIndex:'2',
    });
    select(target,false);
    const finish = () => {
      if (inlineInput !== input) return;
      inlineInput = null;
      input.remove();
    };
    input.addEventListener('input',()=>send('inline-text',{node_id:nodeId,text:input.value}));
    input.addEventListener('blur',finish);
    input.addEventListener('keydown',event=>{
      if (event.isComposing || !['Escape','Enter'].includes(event.key) || (event.key==='Enter' && event.shiftKey)) return;
      event.preventDefault();
      if(event.key==='Escape') send('inline-text',{node_id:nodeId,text:original});
      finish();
    });
    shadow.append(input);
    input.focus();
    input.setSelectionRange(input.value.length,input.value.length);
  }
  const ready=()=>{
    if(config.mode==='edit') {
      host=document.createElement('div');
      host.style.cssText='all:initial!important;display:none!important;position:fixed!important;inset:0!important;z-index:2147483647!important;pointer-events:none!important;';
      shadow=host.attachShadow({mode:'closed'});
      box=document.createElement('div'); gear=document.createElement('button'); gear.textContent='⚙'; gear.title='Настройки выбранного элемента'; gear.setAttribute('aria-label',gear.title);
      shadow.append(box,gear); document.body.append(host); host.hidden=true;
      gear.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();if(selected) send('select',{element:describe(),open:true});});
      bindOffsetDrag();
    }
    window.scrollTo(config.scrollX||0,config.scrollY||0);
    if(config.hash) document.getElementById(decodeURIComponent(config.hash.slice(1)))?.scrollIntoView();
    send('ready');
  };
  // Register capture handlers before the page's own scripts in test mode.
  document.addEventListener('click',event=>{
    if (suppressMoveClick&&event.detail) {
      suppressMoveClick=false;
      event.preventDefault();event.stopImmediatePropagation();
      return;
    }
    if(host&&event.composedPath().includes(host)) return;
    if(config.mode==='edit') {
      event.preventDefault(); event.stopImmediatePropagation();
      const target=event.target.closest?.('[data-vavicraft-node]');
      if(!target) return;
      select(target, false);
      return;
    }
    const link=event.target.closest?.('a[href]')||event.target.closest?.('button[data-vavicraft-href]');
    if(!link||event.ctrlKey||event.metaKey||event.shiftKey||link.hasAttribute('download')) return;
    let url;
    try {url=new URL(link.getAttribute('href')??link.getAttribute('data-vavicraft-href'),config.pageUrl);} catch(_){return;}
    if(url.origin!==new URL(config.pageUrl).origin) return;
    let path;
    try {path=decodeURIComponent(url.pathname).replace(/^\//,'');} catch(_){return;}
    if(!path||path.endsWith('/')) path+='index.html';
    if(!config.pages.includes(path)) return;
    event.preventDefault();event.stopImmediatePropagation();
    if(path===config.page&&url.hash) document.getElementById(decodeURIComponent(url.hash.slice(1)))?.scrollIntoView();
    else send('navigate',{page:path,hash:url.hash,search:url.search});
  },true);
  document.addEventListener('dblclick',event=>{
    if(config.mode!=='edit'||event.composedPath().includes(host))return;
    const target=event.target.closest?.('[data-vavicraft-node]');
    if(!target||!textInfo(target).can_text)return;
    event.preventDefault();
    event.stopImmediatePropagation();
    editText(target);
  },true);
  document.addEventListener('submit',event=>{if(config.mode==='edit'){event.preventDefault();event.stopImmediatePropagation();}},true);
  if (config.mode === 'edit') {
    document.addEventListener('keydown', event => {
      if (!event.isTrusted || event.isComposing || event.shiftKey || event.repeat) return;
      if ((event.ctrlKey || event.metaKey) && !event.altKey && event.code === 'KeyK') {
        event.preventDefault();
        send('commands');
      } else if (event.altKey && !event.ctrlKey && !event.metaKey && ['Digit1','Digit2','Digit3'].includes(event.code)) {
        event.preventDefault();
        send('device', {code: event.code});
      }
    });
  }
  window.addEventListener('message',event=>{
    if(config.mode!=='edit'||event.source!==parent||event.data?.vavicraft!==config.channel) return;
    const mode = event.data.type;
    if (mode === 'preview-snapshot' && typeof event.data.html === 'string' && Array.isArray(event.data.textIds)) {
      applySnapshot(event.data.html,event.data.textIds,event.data.offsetRevision||0);
      return;
    }
    if (mode === 'finish-inline') {
      inlineInput?.blur();
      return;
    }
    if (mode === 'offset-rejected') {
      const id=String(event.data.node_id);
      const pending=pendingOffsets.get(id);
      if (pending?.revision===event.data.revision) {
        const element=document.querySelector(`[data-vavicraft-node="${Number(id)}"]`);
        pendingOffsets.delete(id);
        if(element&&drag?.target!==element)restoreStyle(element,pending.originalStyle);
        position();
      }
      return;
    }
    if (!Number.isInteger(event.data.node_id)) return;
    if (mode !== 'choose-text' && mode !== 'select-node') return;
    const target=document.querySelector(`[data-vavicraft-node="${event.data.node_id}"]`);
    if (!target && mode === 'select-node') {
      send('missing-node',{node_id:event.data.node_id});
      return;
    }
    if (!target || (mode === 'choose-text' && (!selected?.contains(target) || !textInfo(target).can_text))) return;
    if (mode === 'select-node' && target.getClientRects().length) target.scrollIntoView({block:'nearest'});
    select(target, true);
  });
  window.addEventListener('scroll',()=>{position();send('scroll',{x:scrollX,y:scrollY});},{passive:true});
  window.addEventListener('resize',position);
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',ready,{once:true}); else ready();
}

const visualStyleFields={
  background:'element-background',color:'element-color',radius:'element-radius',font_size:'element-size',font:'element-font',
  font_weight:'element-weight',font_style:'element-italic',text_decoration:'element-underline',text_align:'element-align',
  line_height:'element-line-height',padding_x:'element-padding-x',padding_y:'element-padding-y',
  border_width:'element-border-width',border_style:'element-border-style',border_color:'element-border-color',
  margin_x:'element-margin-x',margin_y:'element-margin-y',width_percent:'element-width',min_height:'element-height',
  layout:'element-layout',gap:'element-gap',shadow:'element-shadow',opacity:'element-opacity',object_fit:'element-fit',
};
const numericVisualStyles = new Set(['radius','font_size','line_height','padding_x','padding_y','border_width',
  'margin_x','margin_y','width_percent','min_height','gap','opacity']);
const offsetFields = {x:'element-offset-x',y:'element-offset-y'};

const visualEditor={
  page:'index.html',mode:'test',pages:[],design:{},context:null,key:null,request:0,channel:null,selection:null,dirty:new Set(),scroll:{x:0,y:0},hash:'',search:'',
  drafts:new Map(),baseline:'',previewTimer:null,previewRequest:0,offsetRevision:0,
  el:id=>document.getElementById(id),
  hasDrafts(){return this.dirty.size>0||this.drafts.size>0;},
  guardDrafts() {
    if (!this.hasDrafts()) return false;
    notify('Сохраните или отмените пробные правки страницы.');
    return true;
  },
  clearDrafts(){
    clearTimeout(this.previewTimer);
    this.previewRequest++;
    this.dirty.clear();
    this.drafts.clear();
    if (this.el('visual-draft-error')) this.el('visual-draft-error').textContent='';
    this.syncDraftControls();
  },
  syncDraftControls(){
    const bar=this.el('visual-draft-bar');
    if(!bar)return;
    const count=this.drafts.size;
    bar.hidden=!this.hasDrafts();
    this.el('visual-draft-count').textContent='Пробные правки · элементов: '+count;
    this.el('apply-visual-drafts').disabled=busy||projectIsLocked()||!count;
    this.el('discard-visual-drafts').disabled=busy;
    this.el('save-element').disabled=busy||projectIsLocked()||!this.hasDrafts();
  },
  pageUrl() {
    if(!this.context?.url) return null;
    const url=this.context.url;
    return new URL(this.page,url.endsWith('/')?url:url+'/').href+this.search+this.hash;
  },
  clear() {
    this.clearDrafts();
    this.request++;this.key=null;this.context=null;this.page='index.html';this.mode='test';this.pages=[];this.design={};this.selection=null;this.channel=null;this.scroll={x:0,y:0};this.hash='';this.search='';
    this.el('element-panel').hidden=true;this.el('page-toolbar').hidden=true;this.el('site-frame').removeAttribute('srcdoc');
    if(typeof quickInsert!=='undefined')quickInsert.reset();
    if(typeof siteTools!=='undefined')siteTools.resetOutline(true);
  },
  async refresh(context,force=false) {
    if(this.context?.projectId!==context.projectId) this.clear();
    this.context=context;
    const available=!!context.projectId&&!!context.versionId;
    this.el('page-toolbar').hidden=!available||selectedTab==='files';
    this.el('mode-edit').disabled=!context.editable;
    this.el('page-design').disabled=!context.editable;
    if(!available) return;
    if(!context.editable&&this.mode==='edit') this.mode='test';
    const key=[context.projectId,context.versionId,context.url,this.page,this.mode].join(':');
    if(!force&&this.key===key) {
      if(this.pageUrl()) {this.el('address').textContent=this.pageUrl();this.el('open-site').href=this.pageUrl();}
      return;
    }
    if(this.hasDrafts()){
      this.clearDrafts();
      notify('Предпросмотр обновлён. Версия сайта изменилась.');
    }
    this.key=key;this.selection=null;this.channel=null;this.offsetRevision=0;this.el('element-panel').hidden=true;
    if(typeof quickInsert!=='undefined')quickInsert.reset();
    if(typeof siteTools!=='undefined')siteTools.resetOutline(this.mode!=='edit');
    // Avoid a second navigation to about:blank between two sandboxed documents.
    // The old bridge is disconnected until the new version is ready.
    const frame = this.el('site-frame');
    if (!context.url) frame.removeAttribute('srcdoc');
    frame.inert = true;
    const request=++this.request;
    this.el('editor-status').textContent='Загружаем страницу…';
    try {
      const data=await api(`/api/projects/${context.projectId}/editor?version_id=${context.versionId}&page=${encodeURIComponent(this.page)}&mode=${this.mode}`);
      if(request!==this.request) return;
      this.baseline = data.html;
      this.pages=data.pages;this.design=data.design||{};
      if(typeof siteTools!=='undefined')siteTools.setOutline(data.outline||[]);
      if(typeof quickInsert!=='undefined')quickInsert.setPage(data,context,this.mode);
      const select=this.el('page-select');select.replaceChildren();
      data.pages.forEach(page=>select.add(new Option(`${page.title} · ${page.path}`,page.path)));select.value=this.page;
      this.el('page-prev').disabled=data.pages.findIndex(page=>page.path===this.page)<=0;
      this.el('page-next').disabled=data.pages.findIndex(page=>page.path===this.page)>=data.pages.length-1;
      ['test','edit'].forEach(mode=>{this.el(`mode-${mode}`).classList.toggle('active',mode===this.mode);this.el(`mode-${mode}`).setAttribute('aria-pressed',String(mode===this.mode));});
      this.el('editor-status').textContent=this.mode==='edit'?'Зажмите Shift и потяните элемент для сдвига. Двойной щелчок — правка текста.':'';
      if(!context.url) return;
      this.channel=crypto.randomUUID();
      const pageUrl=this.pageUrl();
      const config={channel:this.channel,mode:this.mode,page:this.page,pages:data.pages.map(page=>page.path),pageUrl,scrollX:this.scroll.x,scrollY:this.scroll.y,hash:this.hash};
      const code=`(${vaviPreviewBridge.toString()})(${JSON.stringify(config)})`.replace(/<\/script/gi,'<\\/script');
      const base = pageUrl.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
      // Editing works on the saved DOM. Only our bridge runs here. Test mode runs the site's JS.
      const nonce = this.mode === 'edit' ? crypto.randomUUID().replace(/-/g,'') : '';
      const policy = nonce ? `<meta http-equiv="Content-Security-Policy" content="script-src 'nonce-${nonce}'; frame-src 'none'; connect-src 'none'; form-action 'none'">` : '';
      const injection = `${policy}<base href="${base}"><script${nonce ? ' nonce="'+nonce+'"' : ''}>${code}</script>`;
      const prefix = data.html.match(/^\s*(?:<!doctype\s+html\s*>\s*)?(?:<html\b[^>]*>\s*)?(?:<head\b[^>]*>)?/i)[0];
      const source = prefix + injection + data.html.slice(prefix.length);
      frame.srcdoc=source;
      frame.inert=false;
      this.el('address').textContent=pageUrl;this.el('open-site').href=pageUrl;
    } catch(error) {
      if(request!==this.request) return;
      frame.removeAttribute('srcdoc');
      this.key=null;
      if(error.status===404&&this.page!=='index.html') {this.page='index.html';return this.refresh(context,true);}
      this.el('editor-status').textContent=error.message;
    }
  },
  go(page,hash='',search='') {
    if(!this.pages.some(item=>item.path===page)||busy) return;
    if(this.guardDrafts()){
      this.el('page-select').value=this.page;
      return;
    }
    this.page=page;this.hash=hash;this.search=search;this.scroll={x:0,y:0};this.el('design-dialog').close();
    codeEditor.followPage(page);
    if(this.context) return this.refresh(this.context,true);
  },
  setMode(mode) {
    if(busy||!this.context||(mode==='edit'&&!this.context.editable)||this.guardDrafts()) return;
    this.mode=mode;this.el('design-dialog').close();this.refresh(this.context,true);
  },
  showSelection(element,open) {
    if(!Number.isInteger(element.node_id)||element.node_id<0) return;
    if(this.selection?.node_id===element.node_id){
      if(open)this.el('element-panel').hidden=false;
      return;
    }
    const existingDraft=this.drafts.get(element.node_id);
    element=existingDraft?{...element,...existingDraft.originalText,offset:existingDraft.originalOffset}:element;
    this.selection=element;
    if(this.el('element-component-source'))this.el('element-component-source').hidden=!element.component_copy;
    this.el('element-form').classList.toggle('linked-copy',!!element.component_copy);
    this.dirty.clear();
    if(typeof siteTools!=='undefined')siteTools.markSelection(element.node_id);
    const replace=this.el('element-image');if(replace)replace.hidden=element.tag!=='img';
    this.el('element-panel').hidden=!open;
    this.el('element-title').textContent=`Элемент <${element.tag}> · ${this.page}`;
    this.el('element-text').value=element.text.slice(0,4000);this.el('element-text').disabled=!element.can_text;
    this.el('element-text-hint').hidden=!!element.can_text&&!element.own_text;
    this.el('element-text-hint').textContent=element.own_text?'Меняется только текст контейнера. Вложенные кнопки и ссылки сохранятся.':'Выберите текст ниже или нажмите на него в предпросмотре.';
    this.el('element-text-targets').replaceChildren();
    (element.text_targets||[]).forEach(target=>{
      const button=document.createElement('button');button.type='button';button.className='button';button.textContent=`<${target.tag}> ${target.text}`;
      button.addEventListener('click',()=>{if(!busy&&this.channel)this.el('site-frame').contentWindow.postMessage({vavicraft:this.channel,type:'choose-text',node_id:target.node_id},'*');});
      this.el('element-text-targets').append(button);
    });
    const hex=value=>{const parts=String(value).match(/[\d.]+/g);return parts&&parts.length>=3?'#'+parts.slice(0,3).map(value=>Math.max(0,Math.min(255,Math.round(Number(value)))).toString(16).padStart(2,'0')).join(''):'#ffffff';};
    this.el('element-background').value=hex(element.background);this.el('element-color').value=hex(element.color);
    this.el('element-radius').value=Math.round(parseFloat(element.radius)||0);this.el('element-size').value=Math.round(parseFloat(element.font_size)||16);this.el('element-font').value='';
    const set=(id,value)=>{if(this.el(id))this.el(id).value=value;};
    set('element-weight',element.font_weight==='bold'||Number(element.font_weight)>=600?'bold':'normal');
    set('element-italic',element.font_style==='italic'?'italic':'normal');set('element-underline',String(element.text_decoration).includes('underline')?'underline':'none');
    set('element-align',['left','center','right','justify'].includes(element.text_align)?element.text_align:'left');
    const lineHeight=parseFloat(element.line_height)/parseFloat(element.font_size);
    set('element-line-height',Number.isFinite(lineHeight)&&lineHeight>=0.5&&lineHeight<=4?Math.round(lineHeight*100)/100:'');
    const bounded=(value,max)=>{const number=Math.round(parseFloat(value)||0);return number>=0&&number<=max?number:'';};
    set('element-padding-x',bounded(element.padding_x,200));set('element-padding-y',bounded(element.padding_y,200));
    set('element-border-width',bounded(element.border_width,30));set('element-border-style',['none','solid','dashed','dotted','double'].includes(element.border_style)?element.border_style:'none');set('element-border-color',hex(element.border_color));
    set('element-margin-x',bounded(element.margin_x,300));set('element-margin-y',bounded(element.margin_y,300));
    const offsetSettings=this.el('element-offset-settings');
    if(offsetSettings)offsetSettings.hidden=!element.offset;
    for(const [axis,id] of Object.entries(offsetFields))set(id,element.offset?.[axis]??'');
    set('element-width',element.width_percent??'');set('element-height',bounded(element.min_height,1600));
    set('element-gap',bounded(element.gap,200));set('element-layout','');set('element-shadow','');
    set('element-opacity',element.opacity==null?'':Math.round(Number(element.opacity)*100));
    set('element-alt',element.alt||'');set('element-fit',element.object_fit||'fill');
    if(this.el('element-photo-settings'))this.el('element-photo-settings').hidden=element.tag!=='img';
    if(this.el('element-layout-fields'))this.el('element-layout-fields').hidden=!['div','section','article','main','header','footer','nav','aside','figure','form'].includes(element.tag);
    set('element-link',element.link||'');
    if(this.el('element-button-settings'))this.el('element-button-settings').hidden=!['a','button'].includes(element.tag);
    this.el('element-error').hidden=true;this.el('save-element').disabled=true;
    this.restoreDraftFields();
    if(typeof workspaceTools!=='undefined')workspaceTools.loadElement(element);
    this.syncDraftControls();
  },
  restoreDraftFields(){
    const draft=this.drafts.get(this.selection?.node_id);
    if(!draft)return;
    this.dirty=new Set(Object.keys(draft.values));
    for(const [id,value] of Object.entries(draft.values)){
      const field=this.el(id);
      if(field.type==='checkbox')field.checked=value;
      else field.value=value;
    }
  },
  captureDraft(){
    if(!this.selection||this.selection.component_copy)return;
    const styles={};
    Object.entries(visualStyleFields).forEach(([key,id])=>{if(this.dirty.has(id)&&this.el(id).value!=='') styles[key]=numericVisualStyles.has(key)?Number(this.el(id).value):this.el(id).value;});
    if(this.selection.offset&&Object.values(offsetFields).some(id=>this.dirty.has(id))){
      const fields=Object.values(offsetFields).map(id=>this.el(id));
      if(fields.every(field=>field.validity.valid)){
        const [x,y]=fields.map(field=>Number(field.value));
        if(x!==this.selection.offset.x||y!==this.selection.offset.y)styles.offset={x,y};
      }
    }
    const payload={node_id:this.selection.node_id,styles};
    if(this.dirty.has('element-text')) payload.text=this.el('element-text').value;
    if(this.dirty.has('element-link')) payload.link=this.el('element-link').value;
    if(this.dirty.has('element-alt')) payload.alt=this.el('element-alt').value;
    if(typeof workspaceTools!=='undefined')workspaceTools.enrich(payload);
    const nodeId=this.selection.node_id;
    if(!Object.keys(styles).length&&Object.keys(payload).length===2)this.drafts.delete(nodeId);
    else{
      const values=Object.fromEntries([...this.dirty].map(id=>[id,this.el(id).type==='checkbox'?this.el(id).checked:this.el(id).value]));
      const {text,can_text,own_text}=this.selection;
      this.drafts.set(nodeId,{payload,values,originalText:{text,can_text,own_text},originalOffset:this.selection.offset});
    }
  },
  draftChanged(immediate=false){
    this.captureDraft();
    this.syncDraftControls();
    clearTimeout(this.previewTimer);
    const request=++this.previewRequest;
    if(!this.channel||!this.baseline)return;
    if(immediate)this.updateDraftPreview(request);
    else this.previewTimer=setTimeout(()=>this.updateDraftPreview(request),120);
  },
  async updateDraftPreview(request){
    const context=this.context, channel=this.channel, offsetRevision=this.offsetRevision;
    const edits=[...this.drafts.values()].map(draft=>draft.payload);
    const status=this.el('visual-draft-error');
    if(status) status.textContent='';
    try{
      const result=edits.length?await api(`/api/projects/${context.projectId}/elements/preview`,{method:'POST',body:JSON.stringify({
        base_version_id:context.versionId,page:this.page,edits,
      })}):{html:this.baseline};
      if(request!==this.previewRequest||channel!==this.channel)return;
      this.el('site-frame').contentWindow.postMessage({
        vavicraft:channel,type:'preview-snapshot',html:result.html,offsetRevision,
        textIds:edits.filter(edit=>Object.hasOwn(edit,'text')).map(edit=>edit.node_id),
      },'*');
    }catch(error){
      if(request===this.previewRequest&&status)status.textContent=this.draftError(error);
    }
  },
  inlineText(message){
    if(this.selection?.node_id!==message.node_id||typeof message.text!=='string'||!this.selection.can_text)return;
    this.el('element-text').value=message.text.slice(0,4000);
    if(this.el('element-text').value===this.selection.text.slice(0,4000))this.dirty.delete('element-text');
    else this.dirty.add('element-text');
    this.draftChanged();
  },
  offsetDraft({node_id,offset,revision}){
    if(this.selection?.node_id!==node_id||!this.selection.offset
        ||!Number.isSafeInteger(revision)||revision<=this.offsetRevision)return false;
    for(const [axis,id] of Object.entries(offsetFields)){
      const value=offset?.[axis];
      if(!Number.isInteger(value)||Math.abs(value)>300)return false;
    }
    for(const [axis,id] of Object.entries(offsetFields)){
      this.el(id).value=offset[axis];
      if(offset[axis]===this.selection.offset[axis])this.dirty.delete(id);
      else this.dirty.add(id);
    }
    this.offsetRevision=revision;
    this.draftChanged(true);
    return true;
  },
  draftError(error){
    const unsupportedOffset=error.validation?.some(item=>item.type==='extra_forbidden'&&
      Array.isArray(item.loc)&&item.loc.slice(-2).join('.')==='styles.offset');
    return unsupportedOffset?'Запущенный сервер не поддерживает точный сдвиг. Перезапустите VaviCraft и повторите сохранение в этой вкладке.':error.message;
  },
  discardDrafts(){
    if(busy||!this.hasDrafts())return;
    this.clearDrafts();
    this.refresh(this.context,true);
  },
  async save(event) {
    event.preventDefault();
    if(busy||!this.context?.editable||!this.hasDrafts()) return;
    if(!this.drafts.has(this.selection?.node_id)&&this.dirty.size)this.captureDraft();
    const context=this.context,edits=[...this.drafts.values()].map(draft=>draft.payload);
    if(!edits.length)return;
    if(this.channel)this.el('site-frame').contentWindow.postMessage({vavicraft:this.channel,type:'finish-inline'},'*');
    const version={base_version_id:context.versionId,page:this.page};
    const endpoint=edits.length===1?'elements':'elements/batch';
    const payload=edits.length===1?{...version,...edits[0]}:{...version,edits};
    this.el('element-error').hidden=true;setBusy(true,'Сохраняем элемент…');this.el('save-element').disabled=true;
    try {
      const project=await api(`/api/projects/${context.projectId}/${endpoint}`,{method:'POST',body:JSON.stringify(payload)});
      this.clearDrafts();
      renderProject(project);notify('Пробные правки сохранены одной версией.');
    } catch(error) {
      const status=this.el('visual-draft-error');
      if(status)status.textContent=this.draftError(error);
      if(error.status===503)await refreshCurrentAfterError(context.projectId);
    } finally {setBusy(false);await loadProjects();}
  },
  init() {
    this.el('apply-visual-drafts')?.addEventListener('click',event=>this.save(event));
    this.el('discard-visual-drafts')?.addEventListener('click',()=>this.discardDrafts());
    window.addEventListener('beforeunload',event=>{if(this.hasDrafts()){event.preventDefault();event.returnValue='';}});
    this.el('element-image')?.addEventListener('click',()=>{
      if(busy||!this.context?.editable||this.selection?.tag!=='img'||this.guardDrafts())return;
      projectImages.open({projectId:this.context.projectId,versionId:this.context.versionId,page:this.page,nodeId:this.selection.node_id});
    });
    this.el('page-select').addEventListener('change',()=>this.go(this.el('page-select').value));
    ['prev','next'].forEach((direction,index)=>this.el(`page-${direction}`).addEventListener('click',()=>{const current=this.pages.findIndex(page=>page.path===this.page);const page=this.pages[current+(index?1:-1)];if(page)this.go(page.path);}));
    ['test','edit'].forEach(mode=>this.el(`mode-${mode}`).addEventListener('click',()=>this.setMode(mode)));
    this.el('page-design').addEventListener('click',()=>this.el('design-project').click());
    this.el('close-element').addEventListener('click',()=>{this.el('element-panel').hidden=true;});
    this.el('element-form').addEventListener('submit',event=>this.save(event));
    ['element-text','element-link','element-alt',...Object.values(visualStyleFields),...Object.values(offsetFields)].forEach(id=>this.el(id)?.addEventListener('input',()=>{
      this.dirty.add(id);
      if(id==='element-border-width'&&Number(this.el(id).value)>0&&this.el('element-border-style').value==='none'){this.el('element-border-style').value='solid';this.dirty.add('element-border-style');}
      this.draftChanged();
    }));
    window.addEventListener('message',event=>{
      if(event.source!==this.el('site-frame').contentWindow||!this.channel||event.data?.vavicraft!==this.channel) return;
      const message=event.data;
      if (this.mode === 'edit' && typeof commandMenu !== 'undefined') {
        if (message.type === 'commands') commandMenu.open();
        if (message.type === 'device') {
          const device = {Digit1:'desktop', Digit2:'tablet', Digit3:'mobile'}[message.code];
          if (device) commandMenu.run(commandMenu.available().find(item => item.id === device));
        }
      }
      if(message.type==='ready'&&typeof siteTools!=='undefined')siteTools.previewReady();
      if(message.type==='missing-node'&&typeof siteTools!=='undefined')siteTools.missingIssueNode(message.node_id);
      if(message.type==='navigate'&&this.mode==='test') this.go(message.page,message.hash||'',message.search||'');
      if(message.type==='scroll'&&Number.isFinite(message.x)&&Number.isFinite(message.y)) this.scroll={x:message.x,y:message.y};
      if(message.type==='inline-text'&&this.mode==='edit'&&this.context?.editable&&!busy)this.inlineText(message);
      if(message.type==='select'&&this.mode==='edit'&&this.context?.editable&&!busy&&message.element) this.showSelection(message.element,message.open);
      if(message.type==='offset-draft'&&!(this.mode==='edit'&&this.context?.editable&&!busy&&this.offsetDraft(message))){
        event.source.postMessage({vavicraft:this.channel,type:'offset-rejected',node_id:message.node_id,revision:message.revision},'*');
      }
    });
  },
};
