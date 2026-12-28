// This function runs inside the sandboxed preview, never in a published site.
function vaviPreviewBridge(config) {
  const send=(type,data={})=>parent.postMessage({vavicraft:config.channel,type,...data},'*');
  if(config.previewStorage){
    document.documentElement.dataset.vavicraftPreviewStorage=config.previewStorage;
    document.addEventListener('vavicraft-storage-request',event=>{
      const {id, action, value}=event.detail||{};
      if(Number.isSafeInteger(id)&&id>=0&&['read','write'].includes(action)){
        send('storage-request',{id,action,value});
      }
    });
    window.addEventListener('message',event=>{
      const message=event.data;
      if(event.source===parent&&message?.vavicraft===config.channel&&message.type==='storage-result'){
        document.dispatchEvent(new CustomEvent('vavicraft-storage-result',{detail:message}));
      }
    });
  }
  // Keep the submission capability in this closure before page scripts start.
  if(config.formChannel)document.currentScript?.remove();
  const formSelector='form[data-vavicraft-form="contact"]';
  let pendingSubmission=null;
  const submitContactForm=(event,form)=>{
    event.preventDefault();
    event.stopImmediatePropagation();
    if(!config.formChannel||!event.isTrusted||pendingSubmission||!form.reportValidity())return;
    const nodeId=Number(form.dataset.vavicraftNode);
    const fields=form.querySelector('[data-vavicraft-form-fields]');
    const status=form.querySelector('[data-vavicraft-form-status]');
    if(!Number.isInteger(nodeId)||!fields||!status)return;
    const values=Object.fromEntries(['name','email','message'].map(name=>
      [name,form.elements.namedItem(name)?.value?.slice(0,1000)||'']));
    pendingSubmission={form,fields,status,nodeId};
    fields.disabled=true;
    status.textContent='Сохраняем тестовую заявку…';
    send('form-submit',{formChannel:config.formChannel,node_id:nodeId,...values});
  };
  if(config.formChannel)window.addEventListener('message',event=>{
    const message=event.data;
    if(event.source!==parent||message?.vavicraft!==config.channel||message.type!=='form-result'||
      !pendingSubmission||pendingSubmission.nodeId!==message.node_id)return;
    const {form,fields,status}=pendingSubmission;
    pendingSubmission=null;
    if(message.ok)form.reset();
    fields.disabled=false;
    status.textContent=message.text;
  });
  if(config.mode==='test'){
    window.addEventListener('error',event=>{
      if(event.message)send('preview-js-error',{text:String(event.message).slice(0,300)});
    });
    window.addEventListener('unhandledrejection',event=>{
      const {reason}=event;
      const text=reason instanceof Error?reason.message:typeof reason==='string'?reason:'';
      send('preview-js-error',{text:('Необработанное отклонение Promise'+(text?' · '+text:'')).slice(0,300)});
    });
  }
  let selected=null,host,box,gear,shadow,inlineInput,observer;
  let drag=null,buttonPress=null,geometryRevision=0,suppressMoveClick=false;
  const pendingGeometry=new Map();
  const touchedText = new Map();
  const selectedNodes=new Set(), secondaryOutlines=new Map();
  let publishedBounds='';
  let publishedResponsive='', responsiveFrame, snapshotRequest=config.previewRequest;
  const buttonSelector='button,[role="button"],input[type="button"],input[type="submit"],input[type="reset"]';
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
  function styleSources(element) {
    if(!config.styleFields)return {};
    const project=document.querySelector('style[data-vavicraft-project-styles="1"]');
    if(!project)return {};
    const rules=style=>Array.from(style.sheet?.cssRules||[]).filter(rule=>rule.selectorText);
    const projectRules=rules(project);
    const pageRules=Array.from(document.querySelectorAll('style[data-vavicraft-palette],style#vavicraft-quick-design')).flatMap(rules);
    const matches=(node,properties,items)=>items.some(rule=>node.matches(rule.selectorText)&&
      properties.some(property=>rule.style.getPropertyValue(property)));
    const sources={};
    for(const [field,properties] of Object.entries(config.styleFields)){
      const path=[element];
      if(['color','font','font_size'].includes(field)){
        for(let parent=element.parentElement;parent;parent=parent.parentElement)path.push(parent);
      }
      const inheritedAt=path.findIndex(node=>matches(node,properties,projectRules));
      if(inheritedAt<0)continue;
      sources[field]={source:'project'};
      for(let index=0;index<=inheritedAt;index++){
        const node=path[index], style=node.style;
        const inline=properties.some(property=>style.getPropertyValue(property)&&
          (index<inheritedAt||style.getPropertyPriority(property)==='important'));
        if(inline){
          sources[field]={
            source:'local',reset:index===0&&Array.from(style).some(property=>properties.includes(property)),
            pageFallback:path.slice(index,inheritedAt+1).some(node=>matches(node,properties,pageRules)),
          };
          break;
        }
        if(matches(node,properties,pageRules)){
          sources[field]={source:'page'};
          break;
        }
      }
    }
    return sources;
  }
  function horizontalOverflow(rect, width) {
    return {
      left:Math.max(0,Math.round(-rect.left)),
      right:Math.max(0,Math.round(rect.right-width)),
    };
  }
  function scheduleResponsiveReport() {
    if(responsiveFrame || selectedNodes.size!==1)return;
    responsiveFrame=requestAnimationFrame(()=>{
      responsiveFrame=null;
      if(selectedNodes.size!==1 || !selected)return;
      const style=getComputedStyle(selected), root=document.scrollingElement;
      const width=document.documentElement.clientWidth||innerWidth;
      const rect=selected.getClientRects().length?selected.getBoundingClientRect():null;
      const grid=['grid','inline-grid'].includes(style.display);
      const tracks=grid?style.gridTemplateColumns.replace(/\[[^\]]*\]/g,'').trim().split(/\s+/):[];
      const columns=grid&&tracks.every(track=>/^\d+(?:\.\d+)?px$/.test(track))?tracks.length:null;
      const flex=['flex','inline-flex'].includes(style.display);
      const report={
        node_id:Number(selected.dataset.vavicraftNode), request:snapshotRequest, width:innerWidth,
        device:matchMedia('(max-width:600px)').matches?'mobile':matchMedia('(min-width:1024px)').matches?'desktop':'tablet',
        pageOverflow:Math.max(0,(root?.scrollWidth||0)-width),
        edges:rect?horizontalOverflow(rect,width):null,
        fontSize:style.fontSize, padding:[style.paddingLeft,style.paddingRight,style.paddingTop,style.paddingBottom],
        columns, grid, direction:flex?style.flexDirection:null, wrap:flex?style.flexWrap:null,
        display:style.display,
      };
      const key=JSON.stringify(report);
      if(key===publishedResponsive)return;
      publishedResponsive=key;
      send('responsive-report',report);
    });
  }
  const describe=()=>{
    const style=getComputedStyle(selected);
    const component=selected.closest?.('[data-vavicraft-component]');
    const targets=Array.from(selected.querySelectorAll?.('[data-vavicraft-node]')||[]).filter(element=>textInfo(element).can_text&&textInfo(element).text.trim()).slice(0,30).map(element=>({node_id:Number(element.dataset.vavicraftNode),tag:element.tagName.toLowerCase(),text:textInfo(element).text.slice(0,80)}));
    return {node_id:Number(selected.dataset.vavicraftNode),tag:selected.tagName.toLowerCase(),offset:readOffset(selected,style),...textInfo(selected),text_targets:targets,background:style.backgroundColor,color:style.color,radius:style.borderRadius,font_size:style.fontSize,
      font_weight:style.fontWeight,font_style:style.fontStyle,text_decoration:style.textDecorationLine,text_align:style.textAlign,line_height:style.lineHeight,
      padding_x:style.paddingLeft,padding_y:style.paddingTop,border_width:style.borderTopWidth,border_style:style.borderTopStyle,border_color:style.borderTopColor,
      margin_x:style.marginLeft,margin_y:style.marginTop,width_percent:selected.style?.width?.endsWith('%')?parseFloat(selected.style.width):'',
      min_height:style.minHeight,gap:style.gap,opacity:style.opacity,object_fit:style.objectFit,aspect_ratio:style.aspectRatio,alt:selected.getAttribute?.('alt')||'',
      link:selected.getAttribute?.(selected.tagName.toLowerCase()==='button'?'data-vavicraft-href':'href')||'',
      style_sources:styleSources(selected), component_id:component?.getAttribute('data-vavicraft-component')||null,
      component_copy:!!component?.getAttribute('data-vavicraft-instance')};
  };
  const position=()=>{
    if(!selected||!host) return;
    for(const [element,outline] of secondaryOutlines){
      const bounds=element.getBoundingClientRect();
      outline.hidden=!bounds.width||!bounds.height;
      outline.style.cssText=`left:${bounds.left}px;top:${bounds.top}px;width:${bounds.width}px;height:${bounds.height}px`;
    }
    const rect=selected.getBoundingClientRect();
    box.style.cssText=`left:${rect.left}px;top:${rect.top}px;width:${rect.width}px;height:${rect.height}px`;
    box.style.borderRadius=getComputedStyle(selected).borderRadius||'4px';
    const beside=rect.height<36&&rect.right+40<=innerWidth;
    const gearX=beside?rect.right+9:rect.right-16;
    const gearY=beside?rect.top+rect.height/2-15:rect.top-(rect.height<44?33:15);
    gear.style.cssText=`left:${clamp(gearX,0,innerWidth-32)}px;top:${clamp(gearY,0,innerHeight-32)}px`;
    placeControls(rect);
    if(selectedNodes.size===1){
      const bounds={node_id:Number(selected.dataset.vavicraftNode),left:rect.left,top:rect.top,
        width:rect.width,height:rect.height};
      const key=JSON.stringify(bounds);
      if(key!==publishedBounds){
        publishedBounds=key;
        send('selection-bounds',bounds);
      }
    }
  };
  function select(target, open, toggle=false) {
    if(selected!==target||toggle||selectedNodes.size>1)finishDrag();
    publishedBounds='';
    publishedResponsive='';
    if(!toggle)selectedNodes.clear();
    if(target){
      if(toggle&&selectedNodes.has(target))selectedNodes.delete(target);
      else selectedNodes.add(target);
    }
    selected=selectedNodes.has(target)?target:[...selectedNodes].pop()||null;
    observer?.disconnect();
    observer?.observe(document.documentElement);
    if(document.body && selected!==document.body)observer?.observe(document.body);
    for(const outline of secondaryOutlines.values())outline.remove();
    secondaryOutlines.clear();
    for(const element of selectedNodes){
      observer?.observe(element);
      if(element===selected)continue;
      const outline=document.createElement('span');
      outline.className='selection secondary-selection';
      outline.setAttribute('aria-hidden','true');
      shadow.append(outline);
      secondaryOutlines.set(element,outline);
    }
    const visible=[...selectedNodes].some(element=>!element.getClientRects||element.getClientRects().length>0);
    if (host) {
      host.hidden = !visible;
      host.style.setProperty?.('display', visible ? 'block' : 'none', 'important');
    }
    if (visible) position();
    send('select', {
      element:selected?describe():null, open:open&&!toggle&&selectedNodes.size===1,
      node_ids:[...selectedNodes].map(element=>Number(element.dataset.vavicraftNode)),
    });
    scheduleResponsiveReport();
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

  function positionSelection(action, request) {
    const actions={left:['x','left',0],center:['x','left',.5],right:['x','left',1],
      top:['y','top',0],middle:['y','top',.5],bottom:['y','top',1],
      'distribute-x':['x','left'],'distribute-y':['y','top']};
    if(!Object.hasOwn(actions,action)||selectedNodes.size<2)return;
    const elements=[...selectedNodes];
    const parent=elements[0].parentElement;
    const node_ids=elements.map(element=>Number(element.dataset.vavicraftNode));
    const fail=reason=>send('group-position',{request,node_ids,reason});
    const [axis,edge,factor]=actions[action];
    const distribute=factor===undefined;
    if(distribute&&elements.length<3)return fail('too-few');
    if(!parent||elements.some(element=>element.parentElement!==parent))return fail('container');
    const size=axis==='x'?'width':'height';
    const anchor=rect=>rect[edge]+rect[size]*(factor??0);
    const items=elements.map((element,index)=>({element,node_id:node_ids[index],
      rect:element.getBoundingClientRect(),start:readOffset(element),
      style:element.getAttribute('style')}));
    if(items.some(({element,rect,start})=>!start||!rect.width||!rect.height||
      getComputedStyle(element).visibility!=='visible'))return fail('unsupported');
    if(distribute){
      items.sort((a,b)=>a.rect[edge]-b.rect[edge]||a.node_id-b.node_id);
      const first=items[0].rect, last=items[items.length-1].rect;
      const occupied=items.reduce((sum,{rect})=>sum+rect[size],0);
      const free=last[edge]+last[size]-first[edge]-occupied;
      if(free<-.01)return fail('space');
      const gap=free/(items.length-1);
      let next=first[edge];
      for(const item of items){
        item.target=next;
        next+=item.rect[size]+gap;
      }
    }else{
      const first=Math.min(...items.map(({rect})=>rect[edge]));
      const last=Math.max(...items.map(({rect})=>rect[edge]+rect[size]));
      const target=first+(last-first)*factor;
      for(const item of items)item.target=target;
    }
    const changes=[];
    for(const item of items){
      const value=Math.round(item.start[axis]+item.target-anchor(item.rect));
      if(value!==item.start[axis])changes.push({...item,offset:{...item.start,[axis]:value}});
    }
    if(changes.some(({offset})=>Math.abs(offset[axis])>300))return fail('limit');
    if(changes.length>40)return fail('draft-limit');
    // Test the same translate used in the saved page. An ancestor may scale or rotate it.
    for(const {element,offset} of changes)paintOffset(element,offset);
    const otherEdge=axis==='x'?'top':'left';
    const fits=changes.every(({element,rect,target})=>{
      const moved=element.getBoundingClientRect();
      return Math.abs(anchor(moved)-target)<=.51&&Math.abs(moved[otherEdge]-rect[otherEdge])<=.01;
    });
    const boxes=distribute?items.map(({element})=>element.getBoundingClientRect()):[];
    const overlaps=boxes.some((box,index)=>index>0&&box[edge]<boxes[index-1][edge]+boxes[index-1][size]-.01);
    for(const {element,style} of changes)restoreStyle(element,style);
    if(!fits)return fail('unsupported');
    if(overlaps)return fail('space');
    if(!changes.length)return fail(distribute?'already-distributed':'unchanged');
    send('group-position',{request,node_ids,changes:changes.map(({node_id,start,offset})=>({node_id,start,offset}))});
  }

  function restoreStyle(element,style) {
    if (style===null) element.removeAttribute('style');
    else element.setAttribute('style',style);
  }

  // Guides and controls live only in the preview's closed shadow root.
  const handles=new Map();
  let guideX,guideY,grid,readout,dimensions,overflowWarning,gapLine,gapLabel;
  const clamp=(n,min,max)=>Math.max(min,Math.min(max,n));
  const shift=value=>clamp(Math.round(value),-300,300);
  const px=value=>parseFloat(value)||0;

  function createControls() {
    const css=document.createElement('style');
    css.textContent=`
      .selection { position:fixed; pointer-events:none; box-sizing:border-box; border:1px solid #6959e6; box-shadow:0 0 0 1px #fffd,0 0 0 3px #6959e638; }
      .selection.secondary-selection { border-style:dashed; border-color:#6959e6; border-radius:3px; box-shadow:0 0 0 1px #fffc; }
      .selection.is-overflowing { border-color:#c96a0b; box-shadow:0 0 0 1px #ffdfb4,0 0 0 3px #c96a0b38; }
      .settings { all:initial; position:fixed; display:grid; place-items:center; width:30px; height:30px; border:1px solid #ded9ff; border-radius:10px; background:#25213d; color:#fff; font:18px system-ui; cursor:pointer; box-shadow:0 2px 8px #0004; }
      .settings:hover,.settings:focus-visible { background:#5543c9; }
      .grip,.guide,.grid,.readout { position:fixed; pointer-events:none; }
      .grip { display:grid; place-items:center; width:24px; height:24px; transform:translate(-50%,-50%); pointer-events:auto; touch-action:none; }
      .grip::after { content:""; width:8px; height:8px; border:1px solid #6255dc; background:white; box-shadow:0 1px 4px #25213d55; border-radius:3px; }
      .grip:hover::after { background:#dcd5ff; transform:scale(1.18); }
      .e { cursor:ew-resize; } .s { cursor:ns-resize; } .se { cursor:nwse-resize; }
      .e::after { width:5px; height:13px; } .s::after { width:13px; height:5px; }
      .guide { background:#9936db; box-shadow:0 0 0 1px #ffffff90; }
      .vertical { inset:0 auto 0 0; width:1px; }
      .horizontal { inset:0 0 auto; height:1px; }
      .grid { inset:0; background:radial-gradient(circle,#6556da99 1px,transparent 1.2px) 0 0 / 8px 8px; }
      .readout { white-space:nowrap; padding:5px 9px; border-radius:7px; color:white; background:#25213d; box-shadow:0 2px 8px #081f2244; font:600 12px/16px system-ui; font-variant-numeric:tabular-nums; }
      .geometry-readout { box-sizing:border-box; max-width:calc(100% - 8px); }
      .overflow-warning { display:block; white-space:normal; color:#ffdaa4; }
      .gap-line { position:fixed; pointer-events:none; background:#126d63; box-shadow:0 0 0 1px #fff9; }
      .gap-label { padding:2px 5px; background:#126d63; }
      [hidden] { display:none!important; }
    `;
    shadow.append(css);
    const overlay=className=>{
      const node=document.createElement('span');
      node.className=className;
      node.hidden=true;
      node.setAttribute('aria-hidden','true');
      shadow.append(node);
      return node;
    };
    grid=overlay('grid');
    guideX=overlay('guide vertical');
    guideY=overlay('guide horizontal');
    gapLine=overlay('gap-line');
    gapLabel=overlay('readout gap-label');
    for(const [axis,label] of [['e','Ширина'],['s','Минимальная высота'],['se','Ширина и минимальная высота']]){
      const handle=overlay('grip '+axis);
      handle.title=label;
      handle.addEventListener('pointerdown',event=>beginDrag(event,selected,axis));
      handles.set(axis,handle);
    }
    readout=overlay('readout geometry-readout');
    dimensions=document.createElement('span');
    overflowWarning=document.createElement('span');
    overflowWarning.className='overflow-warning';
    overflowWarning.hidden=true;
    readout.append(dimensions,overflowWarning);
  }

  function placeControls(rect) {
    const resizing=drag?.axis && drag.axis!=='move';
    const grouped=selectedNodes.size>1;
    const available=!grouped && !!selected.parentElement && !!readOffset(selected) && rect.width>0 && rect.height>0;
    const media=/^(img|video|canvas|iframe|embed|object)$/i.test(selected.tagName);
    // Leave room for settings and avoid competing touch targets on small elements.
    const corners=available && !media && rect.height>=16 && rect.width>=24;
    for(const [axis,node] of handles){
      const show=axis==='e'?available&&(media||rect.height>=60||!corners):
        axis==='s'?corners&&rect.width>=58&&rect.height>=36:corners;
      node.hidden=!show || (!!drag?.preview && (!resizing || drag.axis!==axis));
      if(node.hidden)continue;
      node.style.left=(axis==='s'?rect.left+rect.width/2:rect.right)+'px';
      node.style.top=(axis==='e'?rect.top+rect.height/2:rect.bottom)+'px';
    }
    gear.style.visibility=drag?.preview||grouped?'hidden':'visible';
    placeGap(rect);
    readout.hidden=!drag?.preview;
    overflowWarning.hidden=true;
    box.className='selection';
    if(readout.hidden)return;
    const {offset,width_percent}=drag.preview;
    dimensions.textContent=offset
      ? `X ${offset.x}  ·  Y ${offset.y} px`+(drag.grid?'  ·  8 px':'')
      : `${Math.round(rect.width)} × ${Math.round(rect.height)} px`+(width_percent?'  ·  '+width_percent+'%':'');
    const viewportWidth=document.documentElement.clientWidth||innerWidth;
    const {left:leftOverflow,right:rightOverflow}=horizontalOverflow(rect,viewportWidth);
    const sides=[];
    if(leftOverflow)sides.push(`слева ${leftOverflow} px`);
    if(rightOverflow)sides.push(`справа ${rightOverflow} px`);
    if(sides.length){
      overflowWarning.textContent='За краем экрана · '+sides.join(', ');
      overflowWarning.hidden=false;
      box.className='selection is-overflowing';
    }
    const {offsetWidth:width,offsetHeight:height}=readout;
    const left=rect.left+(rect.width-width)/2;
    readout.style.left=clamp(left,4,viewportWidth-width-4)+'px';
    readout.style.top=clamp(rect.top>=height+12?rect.top-height-8:rect.bottom+8,4,innerHeight-height-4)+'px';
  }

  function neighbourRects(target) {
    const rects=[];
    for(const node of target.parentElement?.children||[]){
      if(node===target||node===host||!node.hasAttribute('data-vavicraft-node'))continue;
      const rect=node.getBoundingClientRect();
      if(rect.width<4||rect.height<4||rect.right<0||rect.bottom<0||rect.left>innerWidth||rect.top>innerHeight||
        getComputedStyle(node).visibility!=='visible')continue;
      rects.push(rect);
    }
    return rects;
  }

  function placeGap(rect) {
    gapLine.hidden=gapLabel.hidden=true;
    if(!drag?.preview?.offset)return;
    let nearest;
    for(const neighbour of neighbourRects(drag.target)){
      for(const horizontal of [true,false]){
        const [start,end,acrossStart,acrossEnd,limit,acrossLimit]=horizontal
          ? ['left','right','top','bottom',innerWidth,innerHeight]
          : ['top','bottom','left','right',innerHeight,innerWidth];
        const from=Math.min(rect[end],neighbour[end]);
        const to=Math.max(rect[start],neighbour[start]);
        const distance=to-from;
        const overlapStart=Math.max(rect[acrossStart],neighbour[acrossStart],0);
        const overlapEnd=Math.min(rect[acrossEnd],neighbour[acrossEnd],acrossLimit);
        if(distance<1||from<0||to>limit||overlapStart>=overlapEnd||distance>=(nearest?.distance??Infinity))continue;
        nearest={horizontal,from,distance,cross:(overlapStart+overlapEnd)/2};
      }
    }
    if(!nearest)return;
    const {horizontal,from,distance,cross}=nearest;
    const [left,top,width,height]=horizontal?[from,cross,distance,1]:[cross,from,1,distance];
    gapLine.style.cssText=`left:${left}px;top:${top}px;width:${width}px;height:${height}px`;
    gapLabel.textContent=`${Math.round(distance)} px`;
    gapLine.hidden=gapLabel.hidden=false;
    const labelX=horizontal?left+(width-gapLabel.offsetWidth)/2:left+5;
    const labelY=horizontal?top+5:top+(height-gapLabel.offsetHeight)/2;
    gapLabel.style.left=clamp(labelX,4,innerWidth-gapLabel.offsetWidth-4)+'px';
    gapLabel.style.top=clamp(labelY,4,innerHeight-gapLabel.offsetHeight-4)+'px';
  }

  function alignmentPoints(target) {
    const parent=target.parentElement;
    const points={x:[],y:[]};
    if(!parent)return points;
    const add=(axis,first,last)=>points[axis].push([first,(first+last)/2,last]);
    const r=parent.getBoundingClientRect(), style=getComputedStyle(parent);
    add('x',r.left+px(style.borderLeftWidth)+px(style.paddingLeft),r.right-px(style.borderRightWidth)-px(style.paddingRight));
    add('y',r.top+px(style.borderTopWidth)+px(style.paddingTop),r.bottom-px(style.borderBottomWidth)-px(style.paddingBottom));
    // Measure neighbours once per drag. Skip off-screen and invisible boxes.
    for(const b of neighbourRects(target)){
      add('x',b.left,b.right);
      add('y',b.top,b.bottom);
    }
    return points;
  }

  function snapAxis(axis,delta,free) {
    const {rect,start,points}=drag;
    const vertical=axis==='x';
    const guide=vertical?guideX:guideY;
    guide.hidden=true;
    const value=shift(start[axis]+delta);
    if(free||!delta)return value;
    if(drag.grid)return shift(Math.round(value/8)*8);
    const origin=vertical?rect.left:rect.top;
    const span=vertical?rect.width:rect.height;
    let result=value,distance=4.01,line;
    for(const anchors of points[axis]){
      for(let index=0;index<3;index++){
        const edge=origin+span*index/2;
        for(const target of index===1?[anchors[1]]:[anchors[0],anchors[2]]){
          const desired=start[axis]+target-edge;
          const gap=Math.abs(desired-value);
          // Keep the first few pixels of deliberate movement away from an aligned edge.
          if(gap>=distance||Math.abs(desired)>300||Math.round(desired)===start[axis])continue;
          distance=gap;
          result=shift(desired);
          line=target;
        }
      }
    }
    if(line!==undefined){
      guide.style[vertical?'left':'top']=line+'px';
      guide.hidden=false;
    }
    return result;
  }

  function paintGeometry(target,{offset,width_percent,min_height}) {
    if(offset)paintOffset(target,offset);
    if(width_percent!==undefined){
      target.style.setProperty('width',width_percent+'%','important');
      target.style.setProperty('box-sizing','border-box','important');
    }
    if(min_height!==undefined)target.style.setProperty('min-height',min_height+'px','important');
  }

  function commitGeometry(target,geometry,originalStyle) {
    const revision=++geometryRevision;
    const node_id=target.dataset.vavicraftNode;
    const pending=pendingGeometry.get(node_id);
    // A fast second gesture may precede the server's acknowledgement of the first.
    pendingGeometry.set(node_id,{geometry:{...pending?.geometry,...geometry},revision,originalStyle});
    send('geometry-draft',{node_id:Number(node_id),geometry,revision});
  }

  function finishDrag(commit=false) {
    if(!drag)return;
    const {id,target,originalStyle,preview,start}=drag;
    drag=null;
    if(target.hasPointerCapture(id))target.releasePointerCapture(id);
    guideX.hidden=guideY.hidden=grid.hidden=true;
    if(!preview)return;
    restoreStyle(target,originalStyle);
    const changed=preview.offset
      ? preview.offset.x!==start.x || preview.offset.y!==start.y
      : Object.keys(preview).length>0;
    if(commit&&changed){
      paintGeometry(target,preview);
      commitGeometry(target,preview,originalStyle);
    }
    position();
  }

  function beginDrag(event,target,axis,startX=event.clientX,startY=event.clientY) {
    if(drag||!target||(event.type!=='pointermove'&&event.button!==0))return;
    const start=readOffset(target);
    if(!start)return;
    event.preventDefault();
    inlineInput?.blur();
    if(target!==selected||selectedNodes.size>1)select(target,false);
    const rect=target.getBoundingClientRect();
    const style=getComputedStyle(target);
    const inset=style.boxSizing==='border-box'?0:px(style.paddingTop)+px(style.paddingBottom)+px(style.borderTopWidth)+px(style.borderBottomWidth);
    drag={id:event.pointerId,target,axis,start,rect,inset,
      startX,startY,originalStyle:target.getAttribute('style'),
      points:axis==='move'?alignmentPoints(target):null};
    target.setPointerCapture(event.pointerId);
  }

  function resizeAt(dx,dy) {
    const {target,rect,axis,inset}=drag;
    const size={};
    if(axis.includes('e')&&Math.abs(dx)>=2){
      if(!drag.basis){
        // Ask the browser what 100% resolves to, including the actual grid track.
        const saved=target.getAttribute('style');
        for(const [name,value] of Object.entries({width:'100%','max-width':'none','min-width':'0','box-sizing':'border-box',flex:'none'}))
          target.style.setProperty(name,value,'important');
        drag.basis=target.getBoundingClientRect().width;
        restoreStyle(target,saved);
      }
      if(drag.basis>0){
        const width=clamp(Math.round((rect.width+dx)*1000/drag.basis),1,1000)/10;
        if(Math.abs(width*drag.basis/100-rect.width)>=1)size.width_percent=width;
      }
    }
    if(axis.includes('s')&&Math.abs(dy)>=2){
      const height=rect.height+dy-(size.width_percent===undefined?inset:0);
      size.min_height=clamp(Math.round(height),0,1600);
    }
    return size;
  }

  function previewDrag(event) {
    const {target,axis,start,rect}=drag;
    const dx=event.clientX-drag.startX,dy=event.clientY-drag.startY;
    if(!drag.preview&&Math.hypot(dx,dy)<3)return;
    suppressMoveClick=true;
    if(drag.preview&&axis!=='move')restoreStyle(target,drag.originalStyle);
    target.style.setProperty('transition','none','important');
    if(axis==='move'){
      drag.grid=event.ctrlKey&&!event.altKey;
      grid.hidden=!drag.grid;
      if(drag.grid)grid.style.backgroundPosition=`${rect.left-start.x-4}px ${rect.top-start.y-4}px`;
      drag.preview={offset:{x:snapAxis('x',dx,event.altKey),y:snapAxis('y',dy,event.altKey)}};
    }else drag.preview=resizeAt(dx,dy);
    paintGeometry(target,drag.preview);
    position();
  }

  function bindGeometry() {
    document.addEventListener('pointerdown',event=>{
      if(drag)return;
      buttonPress=null;
      suppressMoveClick=false;
      if(event.pointerType!=='mouse'||event.button!==0||event.composedPath().includes(host))return;
      const hit=event.target.closest?.('[data-vavicraft-node]');
      if(!hit||hit.closest('[data-vavicraft-instance]'))return;
      const button=hit.closest(buttonSelector);
      if(!event.shiftKey){
        if(button?.hasAttribute('data-vavicraft-node')&&readOffset(button)){
          buttonPress={id:event.pointerId,target:button,x:event.clientX,y:event.clientY};
        }
        return;
      }
      const target=readOffset(hit)||!selected?.contains(hit)?hit:selected;
      beginDrag(event,target,'move');
    },true);
    document.addEventListener('pointermove',event=>{
      if(buttonPress?.id===event.pointerId){
        const {target,x,y}=buttonPress;
        if(!(event.buttons&1))buttonPress=null;
        else if(Math.hypot(event.clientX-x,event.clientY-y)>=4){
          buttonPress=null;
          beginDrag(event,target,'move',x,y);
        }
      }
      if(drag?.id!==event.pointerId)return;
      if(event.buttons&1)previewDrag(event);
      else finishDrag();
    },true);
    document.addEventListener('pointerup',event=>{
      if(buttonPress?.id===event.pointerId)buttonPress=null;
      if(drag?.id!==event.pointerId)return;
      if(drag.preview)previewDrag(event);
      finishDrag(true);
    },true);
    document.addEventListener('pointercancel',event=>{
      if(buttonPress?.id===event.pointerId)buttonPress=null;
      if(drag?.id===event.pointerId)finishDrag();
    },true);
    document.addEventListener('dragstart',event=>{if(drag||buttonPress)event.preventDefault();},true);
    window.addEventListener('blur',()=>{buttonPress=null;finishDrag();});
    document.addEventListener('keydown',event=>{
      if(event.key==='Escape'&&drag){
        event.preventDefault();
        finishDrag();
        return;
      }
      if(!selected||selectedNodes.size>1||drag||inlineInput||event.isComposing||event.altKey||event.metaKey||event.ctrlKey||
        event.target.closest?.('input,textarea,select,[contenteditable]')||event.composedPath().includes(host))return;
      const vector={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[event.key];
      if(!vector)return;
      const start=readOffset(selected);
      if(!start)return;
      event.preventDefault();
      const step=event.shiftKey?10:1;
      const offset={x:shift(start.x+step*vector[0]),y:shift(start.y+step*vector[1])};
      if(offset.x===start.x&&offset.y===start.y)return;
      commitGeometry(selected,{offset},selected.getAttribute('style'));
      paintOffset(selected,offset);
      position();
    });
  }
  function applySnapshot(markup, textIds, confirmedGeometryRevision) {
    const snapshot = new DOMParser().parseFromString(markup, 'text/html');
    const incoming = new Map(Array.from(snapshot.querySelectorAll('[data-vavicraft-node]'), node => [node.dataset.vavicraftNode,node]));
    const changes = new Set(textIds.map(String));
    for (const element of document.querySelectorAll('[data-vavicraft-node]')) {
      const id = element.dataset.vavicraftNode;
      const next = incoming.get(id);
      if (!next) continue;
      const attributes=['style','data-vavicraft-style','href','data-vavicraft-href','alt'];
      if(element.matches('img, picture > source'))attributes.push('sizes','srcset','src');
      for (const name of attributes) {
        const value = next.getAttribute(name);
        if (value === element.getAttribute(name)) continue;
        if (value === null) element.removeAttribute(name);
        else element.setAttribute(name,value);
      }
      const pending=pendingGeometry.get(id);
      if (pending?.revision>confirmedGeometryRevision) {
        pending.originalStyle=next.getAttribute('style');
        paintGeometry(element,pending.geometry);
      } else if (pending) pendingGeometry.delete(id);
      if (drag?.target===element) {
        drag.originalStyle=element.getAttribute('style');
        if (drag.preview) {
          element.style.setProperty('transition','none','important');
          paintGeometry(element,drag.preview);
        }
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
      boxSizing:'border-box',pointerEvents:'auto',padding:'4px 6px',border:'2px solid #6255dc',
      borderRadius:'4px',background:'#fff',color:'#111',fontFamily:style.fontFamily,
      fontSize:style.fontSize,fontWeight:style.fontWeight,fontStyle:style.fontStyle,zIndex:'2',
    });
    select(target,false);
    const finish = () => {
      if (inlineInput !== input) return;
      inlineInput = null;
      input.remove();
      send('inline-finish');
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
      host.style.cssText='all:initial!important;display:none!important;position:fixed!important;inset:0!important;overflow:clip!important;z-index:2147483647!important;pointer-events:none!important;';
      shadow=host.attachShadow({mode:'closed'});
      box=document.createElement('div');box.className='selection';
      gear=document.createElement('button');gear.className='settings';gear.textContent='⚙';gear.title='Настройки выбранного элемента';gear.setAttribute('aria-label',gear.title);
      shadow.append(box,gear); document.body.append(host); host.hidden=true;
      gear.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();if(selected) send('select',{element:describe(),open:true});});
      createControls();
      bindGeometry();
      if(typeof ResizeObserver!=='undefined')observer=new ResizeObserver(()=>{
        position();
        scheduleResponsiveReport();
      });
      document.addEventListener('load',scheduleResponsiveReport,true);
      document.fonts?.addEventListener('loadingdone',scheduleResponsiveReport);
    }
    if(config.formChannel){
      for(const form of document.querySelectorAll(formSelector)){
        const fields=form.querySelector('[data-vavicraft-form-fields]');
        const status=form.querySelector('[data-vavicraft-form-status]');
        if(!fields||!status)continue;
        fields.disabled=false;
        status.textContent='Используйте вымышленные данные. Заявка сохранится в студии.';
      }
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
      select(target,false,event.ctrlKey||event.metaKey);
      return;
    }
    const form=event.target.closest?.('[data-vavicraft-form-submit]')?.closest(formSelector);
    if(form){submitContactForm(event,form);return;}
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
    if(!target)return;
    const button=target.closest(buttonSelector);
    if(button&&button.hasAttribute('data-vavicraft-node')){
      const range=document.createRange(), walker=document.createTreeWalker(target,NodeFilter.SHOW_TEXT);
      let textHit=false;
      for(let node=walker.nextNode();node;node=walker.nextNode()){
        if(!node.textContent.trim())continue;
        range.selectNodeContents(node);
        if([...range.getClientRects()].some(rect=>event.clientX>=rect.left&&event.clientX<=rect.right&&
          event.clientY>=rect.top&&event.clientY<=rect.bottom)){textHit=true;break;}
      }
      if(!textHit||!textInfo(target).can_text){
        event.preventDefault();event.stopImmediatePropagation();
        select(button,true);
        return;
      }
    }
    if(!textInfo(target).can_text)return;
    event.preventDefault();
    event.stopImmediatePropagation();
    editText(target);
  },true);
  document.addEventListener('submit',event=>{
    if(config.mode==='edit'||event.target.matches?.(formSelector)){
      event.preventDefault();event.stopImmediatePropagation();
    }
  },true);
  if (config.mode === 'edit') {
    document.addEventListener('keydown', event => {
      if (!event.isTrusted || event.defaultPrevented || event.isComposing || event.repeat) return;
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.code === 'KeyS') {
        event.preventDefault();
        inlineInput?.blur();
        send('save');
        return;
      }
      if (!inlineInput && (event.ctrlKey || event.metaKey) && !event.altKey && event.code === 'KeyZ' &&
          !event.target.closest?.('input,textarea,select,[contenteditable]:not([contenteditable=false])')) {
        event.preventDefault();
        send('history', {redo:event.shiftKey});
        return;
      }
      if(event.shiftKey)return;
      if(event.key==='Escape'){
        if(selectedNodes.size>1)select(null,false);
        send('escape');
      }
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
      applySnapshot(event.data.html,event.data.textIds,event.data.geometryRevision||0);
      snapshotRequest=event.data.request;
      scheduleResponsiveReport();
      if(config.styleFields&&selectedNodes.size===1&&selected){
        send('style-sources',{element:describe(),request:event.data.request});
      }
      return;
    }
    if (mode === 'finish-inline') {
      inlineInput?.blur();
      return;
    }
    if (mode === 'position-selection') {
      positionSelection(event.data.action,event.data.request);
      return;
    }
    if (mode === 'geometry-rejected') {
      const id=String(event.data.node_id);
      const pending=pendingGeometry.get(id);
      if (pending?.revision===event.data.revision) {
        const element=document.querySelector(`[data-vavicraft-node="${Number(id)}"]`);
        pendingGeometry.delete(id);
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
    select(target,true,mode==='select-node'&&event.data.toggle===true);
  });
  window.addEventListener('scroll',()=>{position();scheduleResponsiveReport();send('scroll',{x:scrollX,y:scrollY});},{passive:true});
  window.addEventListener('resize',()=>{position();scheduleResponsiveReport();});
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',ready,{once:true}); else ready();
}

const visualStyleFields={
  background:'element-background',color:'element-color',radius:'element-radius',font_size:'element-size',font:'element-font',
  font_weight:'element-weight',font_style:'element-italic',text_decoration:'element-underline',text_align:'element-align',
  line_height:'element-line-height',padding_x:'element-padding-x',padding_y:'element-padding-y',
  border_width:'element-border-width',border_style:'element-border-style',border_color:'element-border-color',
  margin_x:'element-margin-x',margin_y:'element-margin-y',width_percent:'element-width',min_height:'element-height',
  layout:'element-layout',gap:'element-gap',shadow:'element-shadow',opacity:'element-opacity',object_fit:'element-fit',
  aspect_ratio:'element-crop',
};
const numericVisualStyles = new Set(['radius','font_size','line_height','padding_x','padding_y','border_width',
  'margin_x','margin_y','width_percent','min_height','gap','opacity']);
const offsetFields = {x:'element-offset-x',y:'element-offset-y'};
const projectStyleLabels={
  background:'Фон',color:'Цвет текста',font:'Шрифт',font_size:'Размер текста',padding_y:'Вертикальный отступ',
  gap:'Зазор',radius:'Скругление',shadow:'Тень',button_border:'Рамка кнопки',
};
const projectStyleKeys=field=>field==='button_border'?['border_width','border_style','border_color']:[field];
const colorHex=value=>{
  const parts=String(value).match(/[\d.]+/g);
  return parts&&parts.length>=3?'#'+parts.slice(0,3).map(value=>Math.max(0,Math.min(255,Math.round(Number(value)))).toString(16).padStart(2,'0')).join(''):'#ffffff';
};

const visualEditor={
  page:'index.html',mode:'test',pages:[],design:{},context:null,key:null,request:0,channel:null,selection:null,dirty:new Set(),scroll:{x:0,y:0},hash:'',search:'',
  drafts:new Map(),undoEdits:[],redoEdits:[],editGroup:null,baseline:'',previewTimer:null,previewRequest:0,renderedPreviewRequest:0,geometryRevision:0,
  el:id=>document.getElementById(id),
  openDraftRecord() {
    this.draftRecord = null;
    const recovery = this.el('visual-recovery');
    if (recovery) recovery.hidden = true;
    if (typeof LocalDraft === 'undefined' || !user || !this.context?.editable || !this.context.url) return;
    const {projectId, versionId} = this.context;
    this.draftRecord = new LocalDraft('vavicraft.visual.' + JSON.stringify([user.id, projectId, versionId, this.page]));
    if (recovery) recovery.hidden = !this.draftRecord.value?.length;
  },
  restoreDraftRecord() {
    const saved = this.draftRecord?.value;
    if (!Array.isArray(saved) || !saved.length || this.mode !== 'edit' || this.hasDrafts()) return;
    this.drafts = new Map(saved.map(draft => [draft.payload.node_id, draft]));
    this.el('visual-recovery').hidden = true;
    this.syncDraftControls();
    this.updateDraftPreview(++this.previewRequest);
  },
  persistDraftRecord() {
    if (!this.draftRecord) return;
    const drafts = [...this.drafts.values()];
    this.draftRecord.write(drafts.length ? drafts : null);
  },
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
    this.undoEdits.length=this.redoEdits.length=0;
    this.editGroup=null;
    if (this.el('visual-draft-error')) this.el('visual-draft-error').textContent='';
    this.syncDraftControls();
  },
  syncDraftControls(){
    const bar=this.el('visual-draft-bar');
    if(!bar)return;
    if(typeof versionTools!=='undefined')versionTools.sync();
    if(typeof elementQuickTools!=='undefined')elementQuickTools.sync();
    const count=this.drafts.size;
    bar.hidden=!this.hasDrafts();
    this.el('visual-draft-count').textContent='Пробные правки · элементов: '+count;
    this.el('apply-visual-drafts').disabled=busy||projectIsLocked()||!count;
    this.el('discard-visual-drafts').disabled=busy;
    this.el('save-element').disabled=busy||projectIsLocked()||!this.hasDrafts();
    const status=this.el('visual-autosave-status');
    if(status)status.textContent=count?this.draftRecord?.message()||'':'';
  },
  showGroupPosition(visible){
    const menu=this.el('group-position');
    menu.hidden=!visible;
    if(!visible)menu.open=false;
  },
  pageUrl() {
    if(!this.context?.url) return null;
    const url=this.context.url;
    return new URL(this.page,url.endsWith('/')?url:url+'/').href+this.search+this.hash;
  },
  clear() {
    this.showGroupPosition(false);
    if(typeof siteReadiness!=='undefined')siteReadiness.clearVisits();
    this.draftRecord=null;
    if(this.el('visual-recovery'))this.el('visual-recovery').hidden=true;
    this.clearDrafts();
    this.request++;this.key=null;this.context=null;this.page='index.html';this.mode='test';this.pages=[];this.design={};this.selection=null;this.channel=null;this.previewStorage=null;this.scroll={x:0,y:0};this.hash='';this.search='';
    if(typeof elementQuickTools!=='undefined')elementQuickTools.reset();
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
    }else if(this.undoEdits.length||this.redoEdits.length)this.clearDrafts();
    this.openDraftRecord();
    this.key=key;this.selection=null;this.channel=null;this.previewStorage=null;this.geometryRevision=0;this.el('element-panel').hidden=true;
    if(typeof elementQuickTools!=='undefined')elementQuickTools.reset();
    this.showGroupPosition(false);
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
      this.renderedPreviewRequest=this.previewRequest;
      this.pages=data.pages;this.design=data.design||{};
      if(typeof siteTools!=='undefined')siteTools.setOutline(data.outline||[]);
      if(typeof quickInsert!=='undefined')quickInsert.setPage(data,context,this.mode);
      const select=this.el('page-select');select.replaceChildren();
      data.pages.forEach(page=>select.add(new Option(`${page.title} · ${page.path}`,page.path)));select.value=this.page;
      this.el('page-prev').disabled=data.pages.findIndex(page=>page.path===this.page)<=0;
      this.el('page-next').disabled=data.pages.findIndex(page=>page.path===this.page)>=data.pages.length-1;
      ['test','edit'].forEach(mode=>{this.el(`mode-${mode}`).classList.toggle('active',mode===this.mode);this.el(`mode-${mode}`).setAttribute('aria-pressed',String(mode===this.mode));});
      const hint=window.matchMedia?.('(pointer: coarse)')?.matches
        ? 'Коснитесь элемента. Потяните маркер для изменения размера или откройте настройки ⚙ для сдвига.'
        : 'Кнопки можно перетаскивать мышью. Для других элементов удерживайте Shift.';
      this.el('editor-status').textContent='';
      this.el('edit-hint').textContent=hint;
      const page=data.pages.find(item=>item.path===this.page);
      this.el('page-name').textContent=this.page==='index.html'?'Главная':page?.title||this.page;
      this.el('page-more-trigger').title=this.page+' · Страницы и настройки';
      if(!context.url) return;
      this.channel=crypto.randomUUID();
      this.formChannel=this.mode==='test'&&context.editable?crypto.randomUUID():null;
      const storageKey=data.metadata?.preview_storage;
      if(this.formChannel&&user&&storageKey&&typeof LocalDraft!=='undefined'){
        this.previewStorage=new LocalDraft('vavicraft.preview.'+JSON.stringify([user.id,context.projectId,storageKey]));
      }
      const pageUrl=this.pageUrl();
      const config={channel:this.channel,formChannel:this.formChannel,previewStorage:this.previewStorage?storageKey:null,mode:this.mode,page:this.page,pages:data.pages.map(page=>page.path),pageUrl,scrollX:this.scroll.x,scrollY:this.scroll.y,hash:this.hash,styleFields:data.project_style_fields,previewRequest:this.previewRequest};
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
    element=existingDraft?{...element,...existingDraft.originalText,
      offset:Object.hasOwn(existingDraft,'originalOffset')?existingDraft.originalOffset:element.offset}:element;
    this.selection=element;
    if(this.el('element-component-source'))this.el('element-component-source').hidden=!element.component_copy;
    this.el('element-form').classList.toggle('linked-copy',!!element.component_copy);
    this.showStyleSources(element);
    this.dirty.clear();
    const replace=this.el('element-image');if(replace)replace.hidden=element.tag!=='img';
    this.el('element-panel').hidden=!open;
    const labels={a:'Ссылка',button:'Кнопка',img:'Изображение',p:'Абзац',section:'Раздел',div:'Блок',header:'Шапка',footer:'Подвал'};
    const label=/^h[1-6]$/.test(element.tag)?'Заголовок':labels[element.tag]||'Элемент';
    this.el('element-title').textContent=`${label} <${element.tag}>`;
    this.el('element-title').title=this.page;
    this.el('element-text').value=element.text.slice(0,4000);this.el('element-text').disabled=!element.can_text;
    this.el('element-text-hint').hidden=!!element.can_text&&!element.own_text;
    this.el('element-text-hint').textContent=element.own_text?'Меняется только текст контейнера. Вложенные кнопки и ссылки сохранятся.':element.text_targets?.length?'Выберите текст ниже или нажмите на него в предпросмотре.':'Для редактирования дважды нажмите на текст на странице.';
    this.el('element-text-targets').replaceChildren();
    (element.text_targets||[]).forEach(target=>{
      const button=document.createElement('button');button.type='button';button.className='button';button.textContent=`<${target.tag}> ${target.text}`;
      button.addEventListener('click',()=>{if(!busy&&this.channel)this.el('site-frame').contentWindow.postMessage({vavicraft:this.channel,type:'choose-text',node_id:target.node_id},'*');});
      this.el('element-text-targets').append(button);
    });
    const hex=colorHex;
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
    set('element-crop',['1 / 1','4 / 3','16 / 9'].includes(element.aspect_ratio)?element.aspect_ratio:'auto');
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
  showStyleSources(element,refreshFields=false){
    const section=this.el('element-style-sources');
    if(!section)return;
    const sources=Object.entries(element.style_sources||{});
    section.hidden=!sources.length;
    const list=this.el('element-style-source-list');
    list.replaceChildren();
    const names={project:'Общий стиль',local:'Локально',page:'Стиль страницы'};
    for(const [field,details] of sources){
      const label=projectStyleLabels[field];
      if(!label)continue;
      const row=document.createElement('li');
      const name=document.createElement('span');
      name.textContent=`${label} · ${names[details.source]}`;
      row.append(name);
      if(details.reset&&!element.component_copy){
        const button=document.createElement('button');
        button.type='button';
        button.className='button';
        button.dataset.resetStyle=field;
        button.textContent=details.pageFallback?'К стилю страницы':'Вернуть общий';
        button.setAttribute('aria-label',`${label}: ${details.pageFallback?'вернуть стиль страницы':'вернуть общий стиль'}`);
        row.append(button);
      }
      list.append(row);
    }
    if(!refreshFields)return;
    const fields={background:colorHex(element.background),color:colorHex(element.color),
      radius:Math.round(parseFloat(element.radius)||0),font_size:Math.round(parseFloat(element.font_size)||16),
      padding_y:Math.round(parseFloat(element.padding_y)||0),gap:Math.round(parseFloat(element.gap)||0),
      border_width:Math.round(parseFloat(element.border_width)||0),border_style:element.border_style,
      border_color:colorHex(element.border_color)};
    for(const [field] of sources){
      for(const key of projectStyleKeys(field)){
        const id=visualStyleFields[key];
        if(Object.hasOwn(fields,key)&&!this.dirty.has(id))this.el(id).value=fields[key];
      }
    }
    if(typeof elementQuickTools!=='undefined')elementQuickTools.sync();
  },
  resetProjectStyle(field){
    const selection=this.selection;
    if(!selection||selection.component_copy||busy||projectIsLocked()||!Object.hasOwn(projectStyleLabels,field))return;
    const nodeId=selection.node_id, before=this.drafts.get(nodeId);
    const styles={...before?.payload.styles}, values={...before?.values};
    if(before?.payload.reset_styles?.includes(field)&&!projectStyleKeys(field).some(key=>Object.hasOwn(styles,key)))return;
    for(const key of projectStyleKeys(field)){
      const id=visualStyleFields[key];
      delete styles[key];
      delete values[id];
      this.dirty.delete(id);
    }
    const reset_styles=[...new Set([...(before?.payload.reset_styles||[]),field])];
    const {text,can_text,own_text}=selection;
    const after={...before,values,originalText:before?.originalText||{text,can_text,own_text},
      originalOffset:selection.offset,payload:{...before?.payload,node_id:nodeId,styles,reset_styles}};
    this.drafts.set(nodeId,after);
    this.recordDraftEdit([{nodeId,before,after,selection}]);
    this.refreshDraftPreview(true);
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
    const imagePath=this.drafts.get(this.selection.node_id)?.payload.image_path;
    if(imagePath!==undefined)payload.image_path=imagePath;
    const resets=this.drafts.get(this.selection.node_id)?.payload.reset_styles;
    if(resets?.length)payload.reset_styles=resets;
    if(typeof workspaceTools!=='undefined')workspaceTools.enrich(payload);
    const nodeId=this.selection.node_id;
    if(!Object.keys(styles).length&&Object.keys(payload).length===2)this.drafts.delete(nodeId);
    else{
      const values=Object.fromEntries([...this.dirty].map(id=>[id,this.el(id).type==='checkbox'?this.el(id).checked:this.el(id).value]));
      const {text,can_text,own_text}=this.selection;
      this.drafts.set(nodeId,{payload,values,originalText:{text,can_text,own_text},originalOffset:this.selection.offset});
    }
  },
  draftChanged(group=null){
    const selection=this.selection;
    if(!selection)return;
    const nodeId=selection.node_id, before=this.drafts.get(nodeId);
    this.captureDraft();
    const after=this.drafts.get(nodeId);
    if(JSON.stringify(before)!==JSON.stringify(after)){
      const last=this.undoEdits[this.undoEdits.length-1]?.[0];
      if(group&&this.editGroup===group&&last?.nodeId===nodeId){
        last.after=after;
        if(JSON.stringify(last.before)===JSON.stringify(after))this.undoEdits.pop();
        this.redoEdits.length=0;
      }else{
        this.recordDraftEdit([{nodeId,before,after,selection}]);
      }
      this.editGroup=group;
    }
    this.refreshDraftPreview();
  },
  recordDraftEdit(changes){
    this.undoEdits.push(changes);
    if(this.undoEdits.length>100)this.undoEdits.shift();
    this.redoEdits.length=0;
    this.editGroup=null;
  },
  stageImage({projectId,versionId,page,nodeId},path){
    if(this.mode!=='edit'||!this.context?.editable||this.context.projectId!==projectId||
      this.context.versionId!==versionId||this.page!==page)return 'Страница или версия изменилась. Выберите изображение на странице заново.';
    const before=this.drafts.get(nodeId);
    if(before?.payload.image_path===path)return '';
    if(!before&&this.drafts.size>=40)return 'В черновике можно изменить до 40 элементов. Сохраните текущие правки.';
    const after={values:{},...before,payload:{node_id:nodeId,styles:{},...before?.payload,image_path:path}};
    this.drafts.set(nodeId,after);
    this.recordDraftEdit([{nodeId,before,after}]);
    this.refreshDraftPreview(true);
    return '';
  },
  stepDraft(redo){
    if(busy||projectIsLocked()||!this.context?.editable||this.mode!=='edit')return;
    const from=redo?this.redoEdits:this.undoEdits, to=redo?this.undoEdits:this.redoEdits;
    const changes=from.pop();
    if(!changes)return;
    to.push(changes);
    this.editGroup=null;
    for(const {nodeId,before,after} of changes){
      const draft=redo?after:before;
      if(draft)this.drafts.set(nodeId,draft);
      else this.drafts.delete(nodeId);
    }
    const edit=changes.find(({nodeId})=>this.selection?.node_id===nodeId);
    if(edit){
      const selection=edit.selection||this.selection;
      this.selection=null;
      this.showSelection(selection,!this.el('element-panel').hidden);
    }
    this.refreshDraftPreview(true);
  },
  refreshDraftPreview(immediate=false){
    this.persistDraftRecord();
    this.syncDraftControls();
    clearTimeout(this.previewTimer);
    const request=++this.previewRequest;
    if(typeof workspaceTools!=='undefined')workspaceTools.renderResponsive();
    if(!this.channel||!this.baseline)return;
    if(immediate)this.updateDraftPreview(request);
    else this.previewTimer=setTimeout(()=>this.updateDraftPreview(request),120);
  },
  async updateDraftPreview(request){
    const context=this.context, channel=this.channel, geometryRevision=this.geometryRevision;
    const edits=[...this.drafts.values()].map(draft=>draft.payload);
    const status=this.el('visual-draft-error');
    if(status) status.textContent='';
    try{
      const result=edits.length?await api(`/api/projects/${context.projectId}/elements/preview`,{method:'POST',body:JSON.stringify({
        base_version_id:context.versionId,page:this.page,edits,
      })}):{html:this.baseline};
      if(request!==this.previewRequest||channel!==this.channel)return;
      this.el('site-frame').contentWindow.postMessage({
        vavicraft:channel,type:'preview-snapshot',html:result.html,geometryRevision,request,
        textIds:edits.filter(edit=>Object.hasOwn(edit,'text')).map(edit=>edit.node_id),
      },'*');
      this.renderedPreviewRequest=request;
    }catch(error){
      if(request===this.previewRequest&&status)status.textContent=this.draftError(error);
    }
  },
  applyGroupPosition({request,node_ids,changes,reason}){
    const selected=siteTools.selectedNodes;
    if(request!==this.previewRequest||!Array.isArray(node_ids)||selected.size<2||
      node_ids.length!==selected.size||node_ids.some(id=>!selected.has(id)))return;
    const messages={
      container:'Выберите элементы одного контейнера.',
      unsupported:'Некоторые выбранные элементы нельзя сдвинуть на нужное расстояние.',
      limit:'Для этой правки нужен сдвиг за пределами ±300 px.',
      unchanged:'Элементы уже выровнены.',
      'too-few':'Для распределения выберите три элемента или больше.',
      space:'Между крайними элементами недостаточно места для распределения без наложения.',
      'already-distributed':'Элементы уже распределены равномерно.',
      'draft-limit':'В черновике можно изменить до 40 элементов. Сохраните текущие правки.',
    };
    if(Object.hasOwn(messages,reason))return notify(messages[reason]);
    const validOffset=offset=>offset&&[offset.x,offset.y].every(n=>Number.isInteger(n)&&Math.abs(n)<=300);
    if(!Array.isArray(changes)||!changes.length||changes.length>40||
      new Set(changes.map(item=>item?.node_id)).size!==changes.length||
      changes.some(item=>!item||!selected.has(item.node_id)||
        !validOffset(item.start)||!validOffset(item.offset)))return;
    const edits=changes.map(({node_id:nodeId,start,offset})=>{
      const before=this.drafts.get(nodeId);
      const originalOffset=before?.originalOffset||start;
      const styles={...before?.payload.styles};
      const values={...before?.values};
      for(const [axis,id] of Object.entries(offsetFields)){
        if(offset[axis]===originalOffset[axis])delete values[id];
        else values[id]=String(offset[axis]);
      }
      if(offset.x===originalOffset.x&&offset.y===originalOffset.y)delete styles.offset;
      else styles.offset=offset;
      const payload={...before?.payload,node_id:nodeId,styles};
      const after=Object.keys(styles).length||Object.keys(payload).length>2
        ? {...before,payload,values,originalOffset} : undefined;
      return {nodeId,before,after};
    });
    const count=this.drafts.size+edits.reduce((sum,{before,after})=>sum+Number(!!after)-Number(!!before),0);
    if(count>40)return notify(messages['draft-limit']);
    for(const {nodeId,after} of edits){
      if(after)this.drafts.set(nodeId,after);
      else this.drafts.delete(nodeId);
    }
    this.recordDraftEdit(edits);
    this.refreshDraftPreview(true);
  },
  inlineText(message){
    if(this.selection?.node_id!==message.node_id||typeof message.text!=='string'||!this.selection.can_text)return;
    this.el('element-text').value=message.text.slice(0,4000);
    if(this.el('element-text').value===this.selection.text.slice(0,4000))this.dirty.delete('element-text');
    else this.dirty.add('element-text');
    this.draftChanged('inline');
  },
  geometryDraft({node_id,geometry,revision}){
    if(this.selection?.node_id!==node_id||!this.selection.offset||this.selection.component_copy||
      !Number.isSafeInteger(revision)||revision<=this.geometryRevision||!geometry)return false;
    const {offset,width_percent,min_height}=geometry;
    if(offset===undefined&&width_percent===undefined&&min_height===undefined)return false;
    if(offset!==undefined&&(!offset||![offset.x,offset.y].every(n=>Number.isInteger(n)&&Math.abs(n)<=300)))return false;
    if(width_percent!==undefined&&(typeof width_percent!=='number'||!Number.isInteger(width_percent*10)||width_percent<=0||width_percent>100))return false;
    if(min_height!==undefined&&(!Number.isInteger(min_height)||min_height<0||min_height>1600))return false;
    if(offset){
      for(const [axis,id] of Object.entries(offsetFields)){
        this.el(id).value=offset[axis];
        if(offset[axis]===this.selection.offset[axis])this.dirty.delete(id);
        else this.dirty.add(id);
      }
    }
    for(const [id,value] of [['element-width',width_percent],['element-height',min_height]]){
      if(value===undefined)continue;
      this.el(id).value=value;
      this.dirty.add(id);
    }
    this.geometryRevision=revision;
    // The preview already painted the gesture. Batch rapid arrow presses into one request.
    this.draftChanged();
    return true;
  },
  draftError(error){
    const unsupportedOffset=error.validation?.some(item=>item.type==='extra_forbidden'&&
      Array.isArray(item.loc)&&item.loc.slice(-2).join('.')==='styles.offset');
    if(error.validation?.some(item=>item.type==='int_type'&&Array.isArray(item.loc)&&
        item.loc.slice(-2).join('.')==='styles.width_percent')){
      return 'Перезапустите VaviCraft для поддержки дробной ширины и повторите сохранение в этой вкладке.';
    }
    return unsupportedOffset?'Запущенный сервер не поддерживает точный сдвиг. Перезапустите VaviCraft и повторите сохранение в этой вкладке.':error.message;
  },
  discardDrafts(){
    if(busy||!this.hasDrafts())return;
    this.draftRecord?.write(null);
    this.clearDrafts();
    this.refresh(this.context,true);
  },
  async save(event) {
    event?.preventDefault();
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
      this.draftRecord?.write(null);
      this.clearDrafts();
      renderProject(project);
    } catch(error) {
      const status=this.el('visual-draft-error');
      if(status)status.textContent=this.draftError(error);
      if(error.status===503)await refreshCurrentAfterError(context.projectId);
    } finally {setBusy(false);await loadProjects();}
  },
  init() {
    this.el('group-position').addEventListener('click',event=>{
      const action=event.target.closest('button')?.dataset.position;
      if(!action||busy||projectIsLocked()||!this.channel)return;
      if(this.renderedPreviewRequest!==this.previewRequest)return notify('Дождитесь обновления предпросмотра.');
      this.el('group-position').open=false;
      this.el('group-position').querySelector('summary').focus();
      this.el('site-frame').contentWindow.postMessage({
        vavicraft:this.channel,type:'position-selection',action,request:this.previewRequest,
      },'*');
    });
    this.el('recover-visual')?.addEventListener('click',()=>{
      if(busy||projectIsLocked())return;
      if(this.mode==='edit')this.restoreDraftRecord();
      else this.setMode('edit');
    });
    this.el('apply-visual-drafts')?.addEventListener('click',event=>this.save(event));
    this.el('discard-visual-drafts')?.addEventListener('click',()=>this.discardDrafts());
    window.addEventListener('beforeunload',event=>{
      if(this.hasDrafts()&&(!this.draftRecord||this.draftRecord.state||!this.drafts.size)){
        event.preventDefault();
        event.returnValue='';
      }
    });
    this.el('element-image')?.addEventListener('click',()=>{
      if(busy||projectIsLocked()||!this.context?.editable||this.selection?.tag!=='img'||this.selection.component_copy)return;
      projectImages.open({projectId:this.context.projectId,versionId:this.context.versionId,page:this.page,nodeId:this.selection.node_id});
    });
    this.el('page-select').addEventListener('change',()=>this.go(this.el('page-select').value));
    ['prev','next'].forEach((direction,index)=>this.el(`page-${direction}`).addEventListener('click',()=>{const current=this.pages.findIndex(page=>page.path===this.page);const page=this.pages[current+(index?1:-1)];if(page)this.go(page.path);}));
    ['test','edit'].forEach(mode=>this.el(`mode-${mode}`).addEventListener('click',()=>typeof pulse==='undefined'?this.setMode(mode):pulse.view(mode)));
    this.el('page-design').addEventListener('click',()=>this.el('design-project').click());
    this.el('close-element').addEventListener('click',()=>{this.el('element-panel').hidden=true;});
    this.el('element-form').addEventListener('invalid',event=>{
      const section=event.target.closest('details');
      if(section)section.open=true;
    },true);
    this.el('element-form').addEventListener('submit',event=>this.save(event));
    this.el('element-form').addEventListener('focusout',()=>{this.editGroup=null;});
    this.el('element-style-source-list')?.addEventListener('click',event=>{
      const field=event.target.closest('button')?.dataset.resetStyle;
      if(field)this.resetProjectStyle(field);
    });
    ['element-text','element-link','element-alt',...Object.values(visualStyleFields),...Object.values(offsetFields)].forEach(id=>this.el(id)?.addEventListener('input',()=>{
      if(id==='element-text'&&this.el(id).value===this.selection?.text.slice(0,4000))this.dirty.delete(id);
      else this.dirty.add(id);
      if(id==='element-border-width'&&Number(this.el(id).value)>0&&this.el('element-border-style').value==='none'){this.el('element-border-style').value='solid';this.dirty.add('element-border-style');}
      if(id==='element-crop'&&this.el(id).value!=='auto'){
        this.el('element-fit').value='cover';
        this.dirty.add('element-fit');
      }
      this.draftChanged(id);
    }));
    window.addEventListener('message',event=>{
      if(event.source!==this.el('site-frame').contentWindow||!this.channel||event.data?.vavicraft!==this.channel) return;
      const message=event.data;
      if(message.type==='storage-request'&&this.previewStorage&&Number.isSafeInteger(message.id)&&message.id>=0){
        const record=this.previewStorage;
        const read=message.action==='read';
        const write=message.action==='write'&&typeof message.value==='string'&&message.value.length<=24_000;
        if(read||write){
          const ok=read?record.state!=='error':record.write(message.value);
          event.source.postMessage({vavicraft:this.channel,type:'storage-result',id:message.id,ok,
            value:read?record.value:undefined,state:record.state},'*');
        }
      }
      if(message.type==='form-submit'&&this.mode==='test'&&this.context?.editable&&
        this.formChannel&&message.formChannel===this.formChannel&&typeof projectForms!=='undefined'){
        projectForms.submit(this.context,this.page,this.channel,message);
      }
      if(this.mode==='test'&&this.context&&typeof siteReadiness!=='undefined'&&
        (message.type==='ready'||message.type==='preview-js-error')){
        siteReadiness.observe(this.context,this.page,message);
      }
      if(message.type==='escape'&&typeof pulse!=='undefined')pulse.expand(false);
      if (this.mode === 'edit' && typeof editorHelp !== 'undefined') {
        if (message.type === 'commands') editorHelp.open();
        if (message.type === 'device') editorHelp.showDevice(message.code);
      }
      if(message.type==='ready'){
        this.restoreDraftRecord();
        if(typeof siteTools!=='undefined')siteTools.previewReady();
      }
      if(message.type==='history')this.stepDraft(message.redo===true);
      if(message.type==='save'&&this.mode==='edit')this.save();
      if(message.type==='inline-finish'&&this.editGroup==='inline')this.editGroup=null;
      if(message.type==='missing-node'&&typeof siteTools!=='undefined')siteTools.missingIssueNode(message.node_id);
      if(message.type==='navigate'&&this.mode==='test') this.go(message.page,message.hash||'',message.search||'');
      if(message.type==='scroll'&&Number.isFinite(message.x)&&Number.isFinite(message.y)) this.scroll={x:message.x,y:message.y};
      if(message.type==='style-sources'&&message.request===this.previewRequest&&
        this.selection&&this.selection.node_id===message.element?.node_id){
        this.showStyleSources(message.element,true);
      }
      if(message.type==='selection-bounds'&&typeof elementQuickTools!=='undefined')elementQuickTools.setBounds(message);
      if(message.type==='responsive-report'&&message.node_id===this.selection?.node_id&&
        message.request===this.previewRequest&&typeof workspaceTools!=='undefined'){
        workspaceTools.responsiveReport={...message,channel:this.channel};
        workspaceTools.renderResponsive();
      }
      if(message.type==='inline-text'&&this.mode==='edit'&&this.context?.editable&&!busy)this.inlineText(message);
      if(message.type==='select'&&this.mode==='edit'&&this.context?.editable&&!busy){
        const nodeId=message.element?.node_id??null;
        const nodeIds=Array.isArray(message.node_ids)?message.node_ids:(nodeId===null?[]:[nodeId]);
        if(message.element&&nodeIds.length===1)this.showSelection(message.element,message.open);
        else{
          this.selection=null;
          this.dirty.clear();
          this.syncDraftControls();
        }
        if(nodeIds.length!==1)this.el('element-panel').hidden=true;
        this.showGroupPosition(nodeIds.length>1);
        if(typeof siteTools!=='undefined')siteTools.markSelection(nodeId,nodeIds);
      }
      if(message.type==='group-position'&&this.mode==='edit'&&this.context?.editable&&!busy&&!projectIsLocked()){
        this.applyGroupPosition(message);
      }
      if(message.type==='geometry-draft'&&!(this.mode==='edit'&&this.context?.editable&&!busy&&this.geometryDraft(message))){
        event.source.postMessage({vavicraft:this.channel,type:'geometry-rejected',node_id:message.node_id,revision:message.revision},'*');
      }
    });
  },
};
