const workspaceTools={
  request:0,variants:{},metadataContext:null,metaDirty:new Set(),
  el:id=>document.getElementById(id),
  relative(from,to){const a=from.split('/');a.pop();const b=to.split('/');while(a.length&&b.length&&a[0]===b[0]){a.shift();b.shift();}return '../'.repeat(a.length)+b.map(encodeURIComponent).join('/');},
  sync(){
    this.el('page-properties').disabled=busy||projectIsLocked()||!!previewVersion||!currentProject?.version;
    this.el('metadata-save').disabled=busy;this.el('metadata-close').disabled=busy;
    for(const id of ['element-duplicate','element-up','element-down','element-insert','element-delete']){
      const button=this.el(id);
      button.disabled=busy||!visualEditor.context?.editable||(id!=='element-insert'&&visualEditor.selection?.tag==='body');
    }
  },
  async loadElement(element){
    const context=visualEditor.context,request=++this.request;if(!context)return;
    this.el('advanced-status').textContent='';
    this.variants={mobile:{},hover:{},focus:{}};
    this.el('element-link-page').replaceChildren(new Option('Выберите страницу…',''));
    for(const page of visualEditor.pages)this.el('element-link-page').add(new Option(page.title+' · '+page.path,page.path));
    for(const id of ['mobile-size','mobile-x','mobile-y'])this.el(id).value='';this.el('mobile-hidden').checked=false;
    this.el('element-states').hidden=!['a','button'].includes(element.tag);
    this.el('element-structure').hidden=['html','head','script','style'].includes(element.tag);
    for(const mode of ['hover','focus'])for(const prop of ['background','color','border_color']){this.el(`${mode}-${prop}-on`).checked=false;this.el(`${mode}-${prop}`).value='#ffffff';}
    this.el('element-advanced').disabled=true;
    visualEditor.restoreDraftFields();
    try{
      const [values,images]=await Promise.all([api(`/api/projects/${context.projectId}/element-options?version_id=${context.versionId}&page=${encodeURIComponent(visualEditor.page)}&node_id=${element.node_id}`),api(`/api/projects/${context.projectId}/images?version_id=${context.versionId}`)]);
      if(request!==this.request||visualEditor.context?.versionId!==context.versionId)return;
      this.variants=values;
      this.el('mobile-size').value=values.mobile.font_size??'';this.el('mobile-x').value=values.mobile.padding_x??'';this.el('mobile-y').value=values.mobile.padding_y??'';this.el('mobile-hidden').checked=!!values.mobile.hidden;
      for(const mode of ['hover','focus'])for(const prop of ['background','color','border_color']){this.el(`${mode}-${prop}-on`).checked=!!values[mode][prop];this.el(`${mode}-${prop}`).value=values[mode][prop]||'#ffffff';}
      this.el('insert-image').replaceChildren(new Option('Выберите изображение…',''));images.images.forEach(image=>this.el('insert-image').add(new Option(image.path,image.path)));
      this.el('element-advanced').disabled=false;
      visualEditor.restoreDraftFields();
    }catch(error){if(request===this.request){this.el('advanced-status').textContent=error.message;}}
    this.sync();
  },
  enrich(payload){
    const dirty=visualEditor.dirty;
    if(['mobile-size','mobile-x','mobile-y','mobile-hidden'].some(id=>dirty.has(id))){
      const mobile={...this.variants.mobile};
      for(const [key,id] of [['font_size','mobile-size'],['padding_x','mobile-x'],['padding_y','mobile-y']]){const value=this.el(id).value;if(value==='')delete mobile[key];else mobile[key]=Number(value);}
      if(this.el('mobile-hidden').checked)mobile.hidden=true;else delete mobile.hidden;payload.mobile=mobile;
    }
    for(const mode of ['hover','focus'])if([...dirty].some(id=>id.startsWith(mode+'-'))){
      const values={...this.variants[mode]};for(const prop of ['background','color','border_color']){if(this.el(`${mode}-${prop}-on`).checked)values[prop]=this.el(`${mode}-${prop}`).value;else delete values[prop];}payload[mode]=values;
    }
  },
  async structure(action, confirmed=false){
    const context=visualEditor.context,selection=visualEditor.selection;
    if(busy||!context?.editable||!selection)return;
    if(visualEditor.hasDrafts()||codeEditor.changed().length){notify('Сначала сохраните или отмените текущие правки.');return;}
    if(action==='delete'&&!confirmed)return;
    setBusy(true,'Изменяем структуру…');
    try{const project=await api(`/api/projects/${context.projectId}/structure`,{method:'POST',body:JSON.stringify({base_version_id:context.versionId,page:visualEditor.page,node_id:selection.node_id,action,confirm:confirmed,kind:this.el('insert-kind').value,image_path:this.el('insert-image').value||null})});renderProject(project);notify(action==='delete'?'Элемент удалён. Действие можно отменить.':'Структура сохранена новой версией. Действие можно отменить.');}
    catch(error){notify(error.message);await refreshCurrentAfterError(context.projectId);}
    finally{setBusy(false);await loadProjects();}
  },
  async openMetadata(){
    if(busy||projectIsLocked()||previewVersion||!currentProject?.version)return;
    const context={projectId:currentProject.id,versionId:currentProject.version.id,page:visualEditor.page};this.metadataContext=context;this.metaDirty.clear();
    this.el('metadata-error').hidden=true;this.el('metadata-dialog').showModal();this.el('metadata-form').hidden=true;
    try{
      const [data,images]=await Promise.all([api(`/api/projects/${context.projectId}/editor?version_id=${context.versionId}&page=${encodeURIComponent(context.page)}`),api(`/api/projects/${context.projectId}/images?version_id=${context.versionId}`)]);
      if(this.metadataContext!==context||currentProject?.id!==context.projectId)return;
      this.el('metadata-page').textContent=context.page;this.el('metadata-title').value=data.metadata.title;this.el('metadata-description').value=data.metadata.description;
      this.el('metadata-icon').replaceChildren(new Option(data.metadata.favicon?'Сохранить текущий favicon':'Без favicon','keep'),new Option('Убрать favicon',''));
      images.images.forEach(image=>this.el('metadata-icon').add(new Option(image.path,image.path)));this.el('metadata-icon').value='keep';this.el('metadata-form').hidden=false;
    }catch(error){this.el('metadata-error').textContent=error.message;this.el('metadata-error').hidden=false;}
  },
  async saveMetadata(event){
    event.preventDefault();const context=this.metadataContext;if(busy||!context||!this.metaDirty.size)return;
    if(codeEditor.changed().length||visualEditor.hasDrafts()){this.el('metadata-error').textContent='Сначала сохраните или отмените текущие правки.';this.el('metadata-error').hidden=false;return;}
    const payload={base_version_id:context.versionId,page:context.page};for(const [key,id] of [['title','metadata-title'],['description','metadata-description'],['favicon','metadata-icon']])if(this.metaDirty.has(id)&&this.el(id).value!=='keep')payload[key]=this.el(id).value;
    setBusy(true,'Сохраняем параметры страницы…');
    try{const project=await api(`/api/projects/${context.projectId}/metadata`,{method:'POST',body:JSON.stringify(payload)});this.el('metadata-dialog').close();renderProject(project);notify('Параметры страницы сохранены.');}
    catch(error){this.el('metadata-error').textContent=error.message;this.el('metadata-error').hidden=false;await refreshCurrentAfterError(context.projectId);}
    finally{setBusy(false);await loadProjects();}
  },
  init(){
    this.el('page-properties').addEventListener('click',()=>this.openMetadata());this.el('metadata-close').addEventListener('click',()=>{if(!busy)this.el('metadata-dialog').close();});
    this.el('metadata-dialog').addEventListener('cancel',event=>{if(busy)event.preventDefault();});this.el('metadata-dialog').addEventListener('close',()=>{this.metadataContext=null;});
    this.el('metadata-form').addEventListener('submit',event=>this.saveMetadata(event));for(const id of ['metadata-title','metadata-description','metadata-icon'])this.el(id).addEventListener('input',()=>this.metaDirty.add(id));
    for(const [id,action] of [['element-duplicate','duplicate'],['element-up','up'],['element-down','down'],['element-insert','insert']])this.el(id).addEventListener('click',()=>this.structure(action));
    this.el('insert-kind').addEventListener('change',()=>{this.el('insert-image').hidden=this.el('insert-kind').value!=='image';});
    this.el('element-link-page').addEventListener('change',()=>{const page=this.el('element-link-page').value;if(page){this.el('element-link').value=this.relative(visualEditor.page,page);this.el('element-link').dispatchEvent(new Event('input'));}});
    const ids=['mobile-size','mobile-x','mobile-y','mobile-hidden'];for(const mode of ['hover','focus'])for(const prop of ['background','color','border_color'])ids.push(`${mode}-${prop}`,`${mode}-${prop}-on`);
    for(const id of ids)this.el(id).addEventListener('input',()=>{visualEditor.dirty.add(id);visualEditor.draftChanged();});
  },
};
