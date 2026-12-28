const codeEditor={
  projectId:null,versionId:null,original:{},drafts:{},file:'',request:0,saving:false,isOpen:false,loading:false,loadError:null,pendingAction:null,wrap:true,lineFrame:null,lineCache:null,
  el:id=>document.getElementById(id),
  draftOwner:null,draftTimer:null,localDraft:null,
  draftKey(){return this.draftOwner&&this.projectId?`vavicraft.draft.${this.draftOwner}.${this.projectId}`:null;},
  persistDraft(){
    clearTimeout(this.draftTimer);const key=this.draftKey(),names=this.changed();if(!key||!names.length)return;
    const value={versionId:this.versionId,files:Object.fromEntries(names.map(name=>[name,this.drafts[name]])),updatedAt:Date.now()};
    if(this.draftRecord){
      const saved=this.draftRecord.write(value);
      this.el('code-autosave-status').textContent=saved?this.draftRecord.message():'';
      if(!saved){
        this.el('code-local-status').textContent=this.draftRecord.message();
        this.el('code-local-note').hidden=false;
      }
      return;
    }
    try{localStorage.setItem(key,JSON.stringify(value));}
    catch(_){this.el('code-local-status').textContent='Не удалось сохранить черновик в браузере.';this.el('code-local-note').hidden=false;}
  },
  queueDraft(){clearTimeout(this.draftTimer);if(!this.changed().length){this.removeDraft();return;}this.draftTimer=setTimeout(()=>this.persistDraft(),250);},
  removeDraft(){clearTimeout(this.draftTimer);if(this.draftRecord)this.draftRecord.write(null);else try{const key=this.draftKey();if(key)localStorage.removeItem(key);}catch(_){}this.localDraft=null;if(this.el('code-local-note'))this.el('code-local-note').hidden=true;if(this.el('code-autosave-status'))this.el('code-autosave-status').textContent='';if(!this.loading&&!this.saving)this.el('code-content').disabled=false;},
  findDraft(){
    this.localDraft=null;
    const key=this.draftKey();
    this.draftRecord=typeof LocalDraft!=='undefined'&&key?new LocalDraft(key):null;
    try{const value=this.draftRecord?this.draftRecord.value:JSON.parse(key?localStorage.getItem(key):null);if(value){if(Number.isInteger(value.versionId)&&value.files&&typeof value.files==='object'&&!Array.isArray(value.files)&&Object.keys(value.files).length>0&&Object.keys(value.files).length<=50&&Object.values(value.files).every(text=>typeof text==='string'))this.localDraft=value;}}catch(_){}
    this.el('code-content').disabled=!!this.localDraft;
    if(this.el('code-local-note'))this.el('code-local-note').hidden=!this.localDraft;
    if(this.localDraft&&this.el('code-local-status'))this.el('code-local-status').textContent=this.localDraft.versionId===this.versionId?'Найден несохранённый черновик в этом браузере.':'Найден черновик старой версии. Его можно открыть для копирования; сохранение будет заблокировано.';
  },
  restoreDraft(){
    if(!this.localDraft||this.saving||busy)return;
    const saved=this.localDraft;
    this.el('code-content').disabled=false;
    for(const [name,text] of Object.entries(saved.files)){if(!Object.prototype.hasOwnProperty.call(this.original,name)){this.original[name]='';this.el('code-file').add(new Option(name,name));}this.drafts[name]=text;}
    this.versionId=saved.versionId;this.el('code-local-note').hidden=true;this.showFile(Object.keys(saved.files)[0]||this.file);
  },
  changed(){return Object.keys(this.original).filter(name=>this.drafts[name]!==this.original[name]);},
  current(){return this.projectId===currentProject?.id&&this.versionId===currentProject?.version?.id&&!previewVersion;},
  setOpen(value){
    this.isOpen=value;this.el('code-dialog').hidden=!value;
    if(typeof pulse!=='undefined')pulse.codeState(value);
    this.el('workspace').classList.toggle('code-open',value);
    this.el('code-project').setAttribute('aria-expanded',String(value));
    this.el('code-project').classList.toggle('active',value);
  },
  update(){
    const count=this.changed().length;
    this.el('code-save').disabled=this.saving||this.loading||busy||projectIsLocked()||!this.current()||!count;
    if(this.el('code-create'))this.el('code-create').disabled=this.saving||this.loading||busy||projectIsLocked()||!this.current();
    this.el('code-status').textContent=this.saving?'Сохраняем новую версию…':this.loading?'Загружаем исходники…':this.loadError?'Код не загружен. Нажмите ↻, чтобы повторить.':!this.current()?'Открыта другая версия. Вернитесь к проекту или обновите код.':count?`Не сохранено файлов: ${count}`:'Все изменения сохранены';
    const lines=(this.el('code-content').value||'').split('\n').length;
    this.queueLines();
    if(typeof pulse!=='undefined')pulse.files();
    this.el('code-line-count').textContent=`Строк: ${lines}`;
  },
  setWrap(value,persist=true){
    this.wrap=value;const input=this.el('code-content');
    input.wrap=value?'soft':'off';input.classList.toggle('no-wrap',!value);
    this.el('code-wrap').setAttribute('aria-pressed',String(value));
    this.el('code-wrap').title=value?'Отключить перенос длинных строк':'Включить перенос длинных строк';
    if(persist)try{localStorage.setItem('vavicraft.code.wrap',value?'on':'off');}catch(_){}
    this.lineCache=null;this.queueLines();
  },
  queueLines(){
    if(typeof requestAnimationFrame!=='function'){this.renderLines();return;}
    if(this.lineFrame!==null)return;
    this.lineFrame=requestAnimationFrame(()=>{this.lineFrame=null;this.renderLines();});
  },
  renderLines(){
    const input=this.el('code-content'),gutter=this.el('code-lines'),value=input.value||'',lines=value.split('\n');
    if(typeof getComputedStyle!=='function'||!input.clientWidth){gutter.textContent=lines.map((_,index)=>index+1).join('\n');return;}
    gutter.style.width=Math.max(40,String(lines.length).length*8+18)+'px';
    const style=getComputedStyle(input),width=input.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight);
    if(typeof pulse!=='undefined')pulse.highlight(input,gutter);
    const key={value,width,font:style.font,wrap:this.wrap};
    if(this.lineCache&&Object.keys(key).every(name=>this.lineCache[name]===key[name])){gutter.scrollTop=input.scrollTop;return;}
    const lineHeight=parseFloat(style.lineHeight)||22;
    const mirror=this.el('code-measure');
    Object.assign(mirror.style,{width:width+'px',font:style.font,lineHeight:style.lineHeight,letterSpacing:style.letterSpacing,tabSize:style.tabSize,whiteSpace:'pre-wrap',overflowWrap:'anywhere',wordBreak:'normal'});
    const measurements=[];
    if(this.wrap){
      const fragment=document.createDocumentFragment();
      lines.forEach(line=>{const node=document.createElement('span');node.style.display='block';node.textContent=line||'\u200b';fragment.append(node);measurements.push(node);});
      mirror.replaceChildren(fragment);
    }
    const rows=document.createDocumentFragment();
    lines.forEach((_,index)=>{const row=document.createElement('span');row.className='code-line';row.textContent=String(index+1);row.style.height=(this.wrap?Math.max(lineHeight,measurements[index].getBoundingClientRect().height):lineHeight)+'px';rows.append(row);});
    gutter.replaceChildren(rows);mirror.replaceChildren();gutter.scrollTop=input.scrollTop;this.lineCache=key;
  },
  showFile(name){
    this.file=name;this.el('code-file').value=name;this.el('code-content').value=this.drafts[name]??'';
    this.el('code-content').setSelectionRange?.(0,0);this.el('code-content').scrollTop=0;this.el('code-content').scrollLeft=0;this.el('code-lines').scrollTop=0;
    this.el('code-file-name').textContent=name;this.update();
  },
  clear(){
    this.persistDraft();
    this.draftRecord=null;
    if(typeof pulse!=='undefined')pulse.resetFiles();
    this.request++;this.projectId=null;this.versionId=null;this.original={};this.drafts={};this.file='';this.loading=false;this.loadError=null;this.pendingAction=null;
    this.el('code-content').value='';this.el('code-file').replaceChildren();this.setOpen(false);
    if(this.el('code-new-name'))this.el('code-new-name').value='';
    if(this.el('code-local-note'))this.el('code-local-note').hidden=true;
    if(this.el('code-autosave-status'))this.el('code-autosave-status').textContent='';
  },
  async open({force=false,focus=true}={}){
    if(!currentProject?.version||busy||projectIsLocked()||previewVersion) return;
    if(this.isOpen&&!force){this.close();return;}
    if(this.changed().length){this.pendingAction=()=>{this.clear();this.open();};this.el('code-discard-note').hidden=false;return;}
    if(typeof pulse!=='undefined')pulse.resetFiles();
    const project=currentProject,request=++this.request;
    this.draftOwner=user?.id||null;
    this.projectId=project.id;this.versionId=project.version.id;this.original={};this.drafts={};
    this.draftRecord=null;
    this.loading=true;this.loadError=null;this.setOpen(true);
    this.el('code-error').hidden=true;this.el('code-discard-note').hidden=true;
    this.el('code-content').value='';this.el('code-file').replaceChildren();this.el('code-file-name').textContent='Загружаем файлы…';
    this.el('code-content').disabled=true;this.el('code-file').disabled=true;this.el('code-save').disabled=true;
    this.el('code-status').textContent='Загружаем исходный код…';
    try {
      const data=await api(`/api/projects/${project.id}/files?version_id=${this.versionId}`);
      if(request!==this.request) return;
      if(data.version_id!==this.versionId) throw new Error('Версия сайта изменилась. Откройте редактор заново.');
      this.original=data.files;this.drafts={...data.files};
      this.loading=false;
      const names=Object.keys(data.files).sort((a,b)=>Number(b===visualEditor.page)-Number(a===visualEditor.page)||a.localeCompare(b));
      names.forEach(name=>this.el('code-file').add(new Option(name,name)));
      this.el('code-content').disabled=false;this.el('code-file').disabled=false;
      this.showFile(names.includes(visualEditor.page)?visualEditor.page:names[0]);
      this.findDraft();
      if(focus){this.el('code-content').focus();if(window.matchMedia?.('(max-width: 1180px)').matches)this.el('code-dialog').scrollIntoView({block:'nearest'});}
    } catch(error){if(request===this.request){this.loading=false;this.loadError=error.message;this.el('code-error').textContent=error.message;this.el('code-error').hidden=false;this.update();}}
  },
  syncContext(){
    if(!this.isOpen||this.saving)return;
    if(!this.current()&&!this.changed().length&&currentProject?.version&&!busy&&!projectIsLocked()&&!previewVersion){this.open({force:true,focus:false});return;}
    this.update();
  },
  followPage(page){if(this.isOpen&&this.current()&&Object.prototype.hasOwnProperty.call(this.drafts,page))this.showFile(page);},
  close(after){
    if(this.saving) return;
    this.pendingAction=()=>{this.clear();this.el('code-project').focus();after?.();};
    if(this.changed().length){this.el('code-discard-note').hidden=false;return;}
    this.pendingAction();
  },
  async save(event){
    event.preventDefault();
    if(visualEditor.guardDrafts?.())return;
    const names=this.changed();
    if(this.saving||busy||!names.length||!this.current()||projectIsLocked())return;
    this.saving=true;setBusy(true,'Сохраняем код…');this.el('code-error').hidden=true;this.el('code-discard-note').hidden=true;
    this.el('code-content').disabled=true;this.el('code-file').disabled=true;this.update();
    try {
      const project=await api(`/api/projects/${this.projectId}/source`,{method:'POST',body:JSON.stringify({base_version_id:this.versionId,files:Object.fromEntries(names.map(name=>[name,this.drafts[name]]))})});
      this.removeDraft();
      this.original={...this.drafts};this.versionId=project.version.id;
      const field=this.el('code-content'), value=field.value;
      const {selectionStart,selectionEnd,selectionDirection,scrollTop,scrollLeft}=field;
      // Start a new browser undo history at the saved text.
      field.value='';
      field.value=value;
      field.setSelectionRange(selectionStart,selectionEnd,selectionDirection);
      field.scrollTop=scrollTop;
      field.scrollLeft=scrollLeft;
      renderProject(project);
    } catch(error){this.el('code-error').textContent=error.message;this.el('code-error').hidden=false;await refreshCurrentAfterError(this.projectId);}
    finally{this.saving=false;this.el('code-content').disabled=false;this.el('code-file').disabled=false;this.update();setBusy(false);await loadProjects();}
  },
  async createFile(){
    if(visualEditor.guardDrafts?.())return;
    if(this.saving||this.loading||busy||projectIsLocked()||!this.current())return;
    this.el('code-error').hidden=true;
    if(this.changed().length){this.el('code-error').textContent='Сначала сохраните или отмените черновики перед созданием файла.';this.el('code-error').hidden=false;return;}
    const name=this.el('code-new-name').value.trim();
    if(!name){this.el('code-error').textContent='Введите имя файла с расширением: pages/about.html, styles.css или script.js.';this.el('code-error').hidden=false;return;}
    const id=this.projectId,version=this.versionId;this.saving=true;setBusy(true,'Создаём файл…');
    try{
      const project=await api(`/api/projects/${id}/files`,{method:'POST',body:JSON.stringify({base_version_id:version,name})});
      renderProject(project);this.el('code-new-name').value='';
      if(this.el('new-file-menu'))this.el('new-file-menu').open=false;
      setBusy(false);await this.open({force:true,focus:false});
      if(this.current()&&Object.prototype.hasOwnProperty.call(this.drafts,name))this.showFile(name);
      notify('Файл создан. Для перехода на новую страницу добавьте ссылку на неё.');
    }catch(error){this.el('code-error').textContent=error.message;this.el('code-error').hidden=false;await refreshCurrentAfterError(id);}
    finally{this.saving=false;setBusy(false);await loadProjects();}
  },
  init(){
    this.el('code-local-restore')?.addEventListener('click',()=>this.restoreDraft());
    this.el('code-local-discard')?.addEventListener('click',()=>this.removeDraft());
    window.addEventListener('pagehide',()=>this.persistDraft());
    this.el('code-create')?.addEventListener('click',()=>this.createFile());
    this.el('code-new-name')?.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();this.createFile();}});
    let wrap=true;try{wrap=localStorage.getItem('vavicraft.code.wrap')!=='off';}catch(_){}
    this.setWrap(wrap,false);
    this.el('code-wrap').addEventListener('click',()=>this.setWrap(!this.wrap));
    if(typeof ResizeObserver==='function'){this.lineObserver=new ResizeObserver(()=>this.queueLines());this.lineObserver.observe(this.el('code-content'));}
    else window.addEventListener('resize',()=>this.queueLines());
    this.el('code-project').addEventListener('click',()=>typeof pulse==='undefined'?this.open():pulse.openCode());
    this.el('code-close').addEventListener('click',()=>this.close());
    this.el('code-reload').addEventListener('click',()=>this.open({force:true}));
    this.el('code-dialog').addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();this.close();}});
    this.el('code-keep').addEventListener('click',()=>{this.el('code-discard-note').hidden=true;});
    this.el('code-discard').addEventListener('click',()=>{if(!this.saving){this.removeDraft();const action=this.pendingAction;this.original={};this.drafts={};if(action)action();else this.clear();}});
    this.el('code-file').addEventListener('change',()=>this.showFile(this.el('code-file').value));
    this.el('code-content').addEventListener('input',()=>{if(this.file){this.drafts[this.file]=this.el('code-content').value;this.update();this.queueDraft();}});
    this.el('code-content').addEventListener('keydown',event=>{
      if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='s'){event.preventDefault();this.save(event);return;}
      if(event.key==='Tab'&&!event.shiftKey){event.preventDefault();const input=this.el('code-content'),start=input.selectionStart,end=input.selectionEnd;input.setRangeText('  ',start,end,'end');this.drafts[this.file]=input.value;this.update();this.queueDraft();}
    });
    this.el('code-content').addEventListener('scroll',()=>{this.el('code-lines').scrollTop=this.el('code-content').scrollTop;if(typeof pulse!=='undefined')pulse.scrollCode();});
    this.el('code-form').addEventListener('submit',event=>this.save(event));
    window.addEventListener('beforeunload',event=>{this.persistDraft();if(this.changed().length){event.preventDefault();event.returnValue='';}});
  },
};
