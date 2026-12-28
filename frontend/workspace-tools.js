const responsiveWidths = {desktop:1280, tablet:768, mobile:390};
const responsiveDeviceNames = {desktop:'компьютер', tablet:'планшет', mobile:'телефон'};
const responsiveGridTags = new Set(['body','div','section','article','main','header','footer','aside','figure','form','ul','ol','li']);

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
    this.variants={};
    this.el('element-link-page').replaceChildren(new Option('Выберите страницу…',''));
    for(const page of visualEditor.pages)this.el('element-link-page').add(new Option(page.title+' · '+page.path,page.path));
    for (const panel of this.responsivePanels) {
      panel.querySelector('[data-responsive-columns]').hidden = !responsiveGridTags.has(element.tag);
      panel.querySelector('[data-responsive-navigation]').hidden = element.tag !== 'nav';
      for (const field of panel.querySelectorAll('[data-responsive-key]')) {
        if (field.type === 'checkbox') field.checked = false;
        else field.value = '';
      }
    }
    this.el('element-states').hidden=!['a','button'].includes(element.tag);
    this.el('element-structure').hidden=['html','head','script','style'].includes(element.tag);
    for(const mode of ['hover','focus'])for(const prop of ['background','color','border_color']){this.el(`${mode}-${prop}-on`).checked=false;this.el(`${mode}-${prop}`).value='#ffffff';}
    this.el('element-advanced').disabled=true;
    visualEditor.restoreDraftFields();
    this.renderResponsive();
    try{
      const [values,images]=await Promise.all([api(`/api/projects/${context.projectId}/element-options?version_id=${context.versionId}&page=${encodeURIComponent(visualEditor.page)}&node_id=${element.node_id}`),api(`/api/projects/${context.projectId}/images?version_id=${context.versionId}`)]);
      if(request!==this.request||visualEditor.context?.versionId!==context.versionId)return;
      this.variants=values;
      for (const panel of this.responsivePanels) {
        const settings = values[panel.dataset.responsiveDevice];
        for (const field of panel.querySelectorAll('[data-responsive-key]')) {
          const value = settings[field.dataset.responsiveKey];
          if (field.type === 'checkbox') field.checked = !!value;
          else field.value = value ?? '';
        }
      }
      for(const mode of ['hover','focus'])for(const prop of ['background','color','border_color']){this.el(`${mode}-${prop}-on`).checked=!!values[mode][prop];this.el(`${mode}-${prop}`).value=values[mode][prop]||'#ffffff';}
      this.el('insert-image').replaceChildren(new Option('Выберите изображение…',''));images.images.forEach(image=>this.el('insert-image').add(new Option(image.path,image.path)));
      this.el('element-advanced').disabled=false;
      visualEditor.restoreDraftFields();
      this.renderResponsive();
    }catch(error){if(request===this.request){this.el('advanced-status').textContent=error.message;}}
    this.sync();
  },
  renderResponsive(){
    const nodeId=visualEditor.selection?.node_id;
    const device=this.el('responsive-device').value;
    const report=this.responsiveReport;
    const current=report?.node_id===nodeId && report?.channel===visualEditor.channel &&
      report?.request===visualEditor.previewRequest ? report : null;
    const status=this.el('responsive-measurement');
    status.textContent=current
      ? `Предпросмотр · ${current.width} px · ${responsiveDeviceNames[current.device]}`+
        (current.device===device?'':' · другой диапазон')
      : 'Измеряем предпросмотр…';
    const warning=this.el('responsive-overflow');
    const notes=[];
    if(current){
      if(current.pageOverflow)notes.push(`Страница шире области просмотра на ${current.pageOverflow} px.`);
      const {left=0,right=0}=current.edges||{};
      const sides=[];
      if(left)sides.push(`слева на ${left} px`);
      if(right)sides.push(`справа на ${right} px`);
      if(sides.length)notes.push(`Элемент за краем ${sides.join(', ')}.`);
      if(!sides.length&&!current.pageOverflow)notes.push('Горизонтального переполнения нет.');
      if(!current.edges)notes.push('У элемента нет видимой рамки.');
    }
    warning.textContent=notes.join(' ');
    warning.classList.toggle('has-overflow',!!(current?.pageOverflow||current?.edges?.left||current?.edges?.right));

    const panel=this.responsivePanels.find(panel=>panel.dataset.responsiveDevice===device);
    const settings=visualEditor.drafts.get(nodeId)?.payload[device] ?? this.variants[device];
    const measured=current?.device===device ? current : null;
    const padding=(first,second)=>first===second ? first : first+' / '+second;
    const directions={row:'В ряд','row-reverse':'В обратный ряд',column:'В столбец','column-reverse':'В обратный столбец'};
    const wraps={wrap:', с переносом','wrap-reverse':', с обратным переносом',nowrap:''};
    const values=measured ? {
      font_size:measured.fontSize,
      padding_x:padding(measured.padding[0],measured.padding[1]),
      padding_y:padding(measured.padding[2],measured.padding[3]),
      columns:measured.columns ?? (measured.grid?'':'Без сетки'),
      navigation:measured.direction?directions[measured.direction]+wraps[measured.wrap]:'Без flex-раскладки',
      hidden:measured.display==='none'?'Скрыт':measured.edges?'В раскладке':'',
    } : {};
    for(const source of panel.querySelectorAll('[data-responsive-source]')){
      const key=source.dataset.responsiveSource;
      const origin=settings ? (Object.hasOwn(settings,key)?'Переопределено':'Из стилей страницы') : '';
      source.textContent=[origin,values[key]].filter(Boolean).join(' · ');
    }
  },
  enrich(payload){
    const dirty=visualEditor.dirty;
    const previous = visualEditor.drafts.get(payload.node_id)?.payload;
    if (this.el('element-advanced').disabled) {
      for (const mode of [...Object.keys(responsiveWidths),'hover','focus']) {
        if (previous?.[mode]) payload[mode] = previous[mode];
      }
      return;
    }
    for (const panel of this.responsivePanels) {
      const mode = panel.dataset.responsiveDevice;
      const fields = [...panel.querySelectorAll('[data-responsive-key]')].filter(field => dirty.has(field.id));
      if (!fields.length) continue;
      const settings = {...this.variants[mode]};
      for (const field of fields) {
        const key = field.dataset.responsiveKey;
        if (!field.validity.valid) {
          if (previous?.[mode] && !Object.hasOwn(previous[mode],key)) delete settings[key];
          else if (previous?.[mode]) settings[key] = previous[mode][key];
        } else if (field.type === 'checkbox') {
          if (field.checked) settings[key] = true;
          else delete settings[key];
        } else if (field.value === '') {
          delete settings[key];
        } else {
          settings[key] = field.type === 'number' ? field.valueAsNumber : field.value;
        }
      }
      payload[mode] = settings;
    }
    for(const mode of ['hover','focus'])if([...dirty].some(id=>id.startsWith(mode+'-'))){
      const values={...this.variants[mode]};for(const prop of ['background','color','border_color']){if(this.el(`${mode}-${prop}-on`).checked)values[prop]=this.el(`${mode}-${prop}`).value;else delete values[prop];}payload[mode]=values;
    }
  },
  async structure(action, confirmed=false, kind=this.el('insert-kind').value){
    const context=visualEditor.context,selection=visualEditor.selection;
    if(busy||!context?.editable||!selection)return;
    if(visualEditor.hasDrafts()||codeEditor.changed().length){notify('Сначала сохраните или отмените текущие правки.');return;}
    if(action==='delete'&&!confirmed)return;
    setBusy(true,'Изменяем структуру…');
    try{const project=await api(`/api/projects/${context.projectId}/structure`,{method:'POST',body:JSON.stringify({base_version_id:context.versionId,page:visualEditor.page,node_id:selection.node_id,action,confirm:confirmed,kind,image_path:this.el('insert-image').value||null})});renderProject(project);}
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
    const device = this.el('responsive-device');
    this.responsivePanels = [...document.querySelectorAll('[data-responsive-device]')];
    for(const field of document.querySelectorAll('[data-responsive-key]')){
      const source=document.createElement('span');
      source.id=field.id+'-source';
      source.dataset.responsiveSource=field.dataset.responsiveKey;
      const label=field.closest('label');
      if(field.type==='checkbox'){
        label.after(source);
        field.setAttribute('aria-describedby',source.id);
      }else label.append(source);
    }
    device.addEventListener('change', () => {
      for (const panel of this.responsivePanels) {
        const selected = panel.dataset.responsiveDevice === device.value;
        panel.hidden = !selected;
        for (const field of panel.querySelectorAll('[data-responsive-key]')) field.disabled = !selected;
      }
      this.renderResponsive();
    });
    device.dispatchEvent(new Event('change'));
    this.el('responsive-preview').addEventListener('click', () => previewSize.set(responsiveWidths[device.value]));
    const ids = [...document.querySelectorAll('[data-responsive-key]')].map(field => field.id);
    for(const mode of ['hover','focus'])for(const prop of ['background','color','border_color'])ids.push(`${mode}-${prop}`,`${mode}-${prop}-on`);
    for(const id of ids)this.el(id).addEventListener('input',()=>{visualEditor.dirty.add(id);visualEditor.draftChanged();});
  },
};
