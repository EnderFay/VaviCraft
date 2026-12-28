// Local preference only; resizing never changes a generated site.
(() => {
  const workspace=document.getElementById('workspace');
  const chat=workspace.querySelector('.chat-panel'),preview=workspace.querySelector('.preview-panel'),code=document.getElementById('code-dialog');
  let saved={};
  try {const value=JSON.parse(localStorage.getItem('vavicraft.panels')||'{}');for(const key of ['chat','code'])if(Number.isFinite(value?.[key])&&value[key]>=264&&value[key]<=2000)saved[key]=value[key];} catch(_) {}
  let active=null,frame=null;
  const handles={};
  const persist=()=>{try{localStorage.setItem('vavicraft.panels',JSON.stringify(saved));}catch(_) {}};
  function layout(){
    const stacked=innerWidth<=820,three=innerWidth>1180&&workspace.classList.contains('code-open')&&!workspace.classList.contains('code-focused');
    const style=getComputedStyle(workspace),gap=parseFloat(style.columnGap)||0;
    const available=workspace.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)-gap*(three?2:1);
    const minChat=three?264:280,minCode=320,minPreview=three?360:300;
    let chatWidth=workspace.classList.contains("chat-folded")?0:Math.min(Math.max(saved.chat??(three?300:340),minChat),available-minPreview-(three?minCode:0));
    const codeWidth=three?Math.min(Math.max(saved.code??380,minCode),available-minPreview-chatWidth):0;
    workspace.style.setProperty('--chat-width',chatWidth+'px');
    workspace.style.setProperty('--code-width',codeWidth+'px');
    const rect=workspace.getBoundingClientRect(),rtl=style.direction==='rtl';
    for(const [key,panel] of [['chat',chat],['code',preview]]){
      const handle=handles[key];handle.hidden=stacked||workspace.classList.contains('is-start')||workspace.classList.contains('site-wide')||(key==='chat'&&!chatWidth)||(key==='code'&&!three);
      if(handle.hidden)continue;
      const panelRect=panel.getBoundingClientRect();
      handle.style.left=((rtl?panelRect.left-gap/2:panelRect.right+gap/2)-rect.left-7)+'px';
      handle.style.top=(panelRect.top-rect.top)+'px';handle.style.height=panelRect.height+'px';
      const width=Math.round(key==='chat'?chatWidth:codeWidth);
      handle.setAttribute('aria-valuenow',width);handle.setAttribute('aria-valuemin',key==='chat'?minChat:minCode);
      handle.setAttribute('aria-valuemax',Math.round(key==='chat'?available-minPreview-(three?minCode:0):available-minPreview-chatWidth));
    }
  }
  function schedule(){if(frame!==null)return;frame=requestAnimationFrame(()=>{frame=null;layout();});}
  function finish(){if(!active)return;active=null;workspace.classList.remove('resizing');persist();}
  for(const key of ['chat','code']){
    const handle=document.createElement('div');handles[key]=handle;handle.className='panel-resizer';handle.tabIndex=0;
    handle.setAttribute('role','separator');handle.setAttribute('aria-orientation','vertical');
    handle.setAttribute('aria-label',key==='chat'?'Ширина чата':'Ширина редактора кода');
    handle.setAttribute('aria-controls',key==='chat'?'messages':'code-dialog');
    handle.title='Перетащите для изменения ширины. Двойной щелчок — сброс. Стрелки ← → — изменить с клавиатуры.';
    workspace.append(handle);
    handle.addEventListener('pointerdown',event=>{
      if(event.button!==0)return;event.preventDefault();handle.focus();
      active={key,x:event.clientX,width:(key==='chat'?chat:code).getBoundingClientRect().width,sign:(getComputedStyle(workspace).direction==='rtl'?-1:1)*(key==='chat'?1:-1)};
      handle.setPointerCapture(event.pointerId);workspace.classList.add('resizing');
    });
    handle.addEventListener('pointermove',event=>{
      if(active?.key!==key)return;
      saved[key]=Math.max(Number(handle.getAttribute('aria-valuemin')),Math.min(Number(handle.getAttribute('aria-valuemax')),active.width+(event.clientX-active.x)*active.sign));layout();
    });
    handle.addEventListener('pointerup',finish);handle.addEventListener('pointercancel',finish);handle.addEventListener('lostpointercapture',finish);
    handle.addEventListener('dblclick',()=>{delete saved[key];persist();layout();});
    handle.addEventListener('keydown',event=>{
      if(event.key==='Home'){event.preventDefault();delete saved[key];persist();layout();return;}
      if(!['ArrowLeft','ArrowRight'].includes(event.key))return;event.preventDefault();
      const sign=(getComputedStyle(workspace).direction==='rtl'?-1:1)*(key==='chat'?1:-1);
      saved[key]=Math.max(Number(handle.getAttribute('aria-valuemin')),Math.min(Number(handle.getAttribute('aria-valuemax')),Number(handle.getAttribute('aria-valuenow'))+(event.key==='ArrowRight'?1:-1)*sign*(event.shiftKey?40:10)));persist();layout();
    });
  }
  new ResizeObserver(schedule).observe(workspace);
  new MutationObserver(schedule).observe(workspace,{attributes:true,attributeFilter:['class','dir']});
  window.addEventListener('resize',()=>{finish();schedule();});
  layout();
})();
