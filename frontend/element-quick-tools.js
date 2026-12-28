const elementQuickTools = {
  bounds:null, nodeId:null, layoutFrame:0,
  el:id=>document.getElementById(id),

  reset(){
    this.bounds=null;
    this.nodeId=null;
    this.el('element-quick-tools').hidden=true;
    this.toggleLink(false);
  },
  toggleLink(open){
    this.el('quick-link').setAttribute('aria-expanded',String(open));
    this.el('quick-link-row').hidden=!open;
    if(open)this.el('quick-link-value').focus({preventScroll:true});
    this.schedule();
  },
  sync(){
    const {selection,context,mode}=visualEditor;
    const panel=this.el('element-quick-tools');
    const eligible=mode==='edit'&&context?.editable&&selection&&!selection.component_copy;
    const link=eligible&&['a','button'].includes(selection.tag);
    const text=eligible&&(link||(selection.can_text&&selection.text.trim()));
    const image=eligible&&selection.tag==='img';
    const nodeId=selection?.node_id??null;
    if(nodeId!==this.nodeId){
      this.nodeId=nodeId;
      this.toggleLink(false);
    }
    panel.hidden=!(text||image);
    panel.inert=busy||projectIsLocked();
    this.el('quick-text-tools').hidden=!text;
    this.el('quick-photo-tools').hidden=!image;
    this.el('quick-link').hidden=!link;
    if(!link)this.toggleLink(false);
    if(panel.hidden)return;
    for(const input of panel.querySelectorAll('[data-field]')){
      const {value}=this.el(input.dataset.field);
      if(input.value!==value)input.value=value;
    }
    for(const button of panel.querySelectorAll('[data-toggle]')){
      button.setAttribute('aria-pressed',String(this.el(button.dataset.toggle).value===button.value));
    }
    this.schedule();
  },
  setBounds(bounds){
    this.bounds=bounds;
    if(bounds.node_id===this.nodeId)this.schedule();
  },
  schedule(){
    if(this.layoutFrame)return;
    this.layoutFrame=requestAnimationFrame(()=>{
      this.layoutFrame=0;
      this.position();
    });
  },
  position(){
    const panel=this.el('element-quick-tools'), canvas=this.el('preview-canvas'), frame=this.el('site-frame');
    if(panel.hidden)return;
    const bounds=this.bounds;
    const dock=()=>panel.classList.remove('floating');
    if(canvas.clientWidth<600||bounds?.node_id!==this.nodeId||!bounds.width||!bounds.height||!frame.offsetWidth)return dock();
    const scene=canvas.getBoundingClientRect(), viewport=frame.getBoundingClientRect();
    const scale=viewport.width/frame.offsetWidth;
    const left=viewport.left+bounds.left*scale, top=viewport.top+bounds.top*scale;
    const right=left+bounds.width*scale, bottom=top+bounds.height*scale;
    if(left>=scene.right||right<=scene.left||top>=scene.bottom||bottom<=scene.top)return dock();
    const width=panel.offsetWidth, height=panel.offsetHeight;
    const maxX=scene.right-width-8, maxY=scene.bottom-height-8;
    const x=Math.max(scene.left+8,Math.min(left,maxX));
    const y=Math.max(scene.top+8,Math.min(top,maxY));
    const place=[
      [x,bottom+12],[x,top-height-36],[right+36,y],[left-width-12,y],
    ].find(([px,py])=>px>=scene.left+8&&px<=maxX&&py>=scene.top+8&&py<=maxY);
    if(!place)return dock();
    const parent=panel.closest('.preview-panel');
    const origin=parent.getBoundingClientRect();
    panel.style.left=`${place[0]-origin.left-parent.clientLeft}px`;
    panel.style.top=`${place[1]-origin.top-parent.clientTop}px`;
    panel.classList.add('floating');
  },
  init(){
    const panel=this.el('element-quick-tools');
    const crop=this.el('quick-crop');
    crop.replaceChildren(...Array.from(this.el('element-crop').options,option=>option.cloneNode(true)));
    panel.addEventListener('input',event=>{
      const input=event.target;
      if(!input.dataset.field||!input.validity.valid||panel.inert)return;
      const source=this.el(input.dataset.field);
      if(source.value===input.value)return;
      source.value=input.value;
      source.dispatchEvent(new Event('input'));
    });
    panel.addEventListener('click',event=>{
      const button=event.target.closest('button');
      if(!button||panel.inert)return;
      if(button.dataset.toggle){
        const source=this.el(button.dataset.toggle);
        source.value=source.value===button.value?'normal':button.value;
        source.dispatchEvent(new Event('input'));
        visualEditor.editGroup=null;
      }
      if(button.id==='quick-link')this.toggleLink(this.el('quick-link-row').hidden);
      if(button.id==='quick-replace')this.el('element-image').click();
    });
    panel.addEventListener('focusout',()=>{visualEditor.editGroup=null;});
    this.el('quick-link-value').addEventListener('keydown',event=>{
      if(event.key!=='Enter'&&event.key!=='Escape')return;
      event.preventDefault();
      this.toggleLink(false);
      this.el('quick-link').focus();
    });
    const observer=new ResizeObserver(()=>this.schedule());
    observer.observe(panel);
    observer.observe(this.el('preview-canvas'));
  },
};
