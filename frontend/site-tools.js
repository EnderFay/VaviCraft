const reportFixFields = {
  alt: {button:'Добавить alt', label:'Описание картинки', limit:300},
  link: {button:'Заменить ссылку', label:'Новая страница'},
  title: {button:'Изменить заголовок', label:'Заголовок страницы', limit:200, metadata:true},
  description: {button:'Добавить описание', label:'Описание страницы', limit:500, metadata:true},
};

const siteTools = {
  outline: [],
  ready: false,
  selectedNode: null,
  selectedNodes: new Set(),
  paletteContext: null,
  deleteTarget: null,
  reportController: null,
  lastReportFix: null,
  issueTarget: null,
  draggedNode: null,
  moveTargets: {},

  sync() {
    const version = currentProject?.version;
    $('check-site').disabled = busy || !version;
    $('site-palette').disabled = busy || projectIsLocked() || !version || !!previewVersion;
    $('project-styles-open').disabled = $('site-palette').disabled;
    $('import-project').disabled = busy;
    $('element-tree').disabled = busy || !visualEditor.context?.editable || !visualEditor.context?.url;
    $('palette-save').disabled = busy || !this.paletteContext;
    $('import-save').disabled = busy;
    $('element-move').disabled = busy || projectIsLocked();
    const undo = $('site-check-undo');
    undo.hidden = !!previewVersion || !this.lastReportFix || this.lastReportFix.projectId !== currentProject?.id ||
      this.lastReportFix.versionId !== version?.id;
    undo.disabled = busy || projectIsLocked();
  },

  resetOutline(close) {
    this.ready = false;
    this.draggedNode = null;
    this.issueTarget = null;
    this.selectedNode = null;
    this.selectedNodes.clear();
    $('outline-multiple').setAttribute('aria-pressed','false');
    $('outline-selection').textContent='';
    this.moveTargets = {};
    $('element-move').hidden = true;
    $('element-move-dialog').close();
    this.setOutline([]);
    if (close) this.closeOutline();
  },

  setOutline(nodes) {
    this.outline = nodes;
    if (!$('outline-panel').hidden) this.renderOutline();
  },

  previewReady() {
    this.ready = true;
    if (!$('outline-panel').hidden) this.renderOutline();
    this.selectIssueNode();
  },

  markSelection(nodeId,nodeIds) {
    if (this.issueTarget?.node_id === nodeId) this.issueTarget = null;
    const previous=this.selectedNodes.size===1?this.selectedNode:null;
    this.selectedNode = nodeId;
    this.selectedNodes=new Set(nodeIds);
    for (const button of $('outline-list').querySelectorAll('button')) this.markOutlineButton(button);
    $('outline-selection').textContent=nodeIds.length?`Выбрано: ${nodeIds.length}`:'';
    const movable=nodeIds.length===1?nodeId:null;
    if(previous!==movable)this.loadMoveTargets(movable);
  },

  markOutlineButton(button) {
    const id=Number(button.dataset.node);
    button.setAttribute('aria-current',String(id===this.selectedNode));
    button.setAttribute('aria-pressed',String(this.selectedNodes.has(id)));
  },

  closeOutline() {
    $('outline-panel').hidden = true;
    $('element-tree').setAttribute('aria-expanded', 'false');
    $('outline-filter').value = '';
  },

  async toggleOutline() {
    if (!$('outline-panel').hidden) {
      this.closeOutline();
      return;
    }
    if (busy || !visualEditor.context?.editable || !visualEditor.context?.url) return;
    if (visualEditor.mode !== 'edit') visualEditor.setMode('edit');
    $('outline-panel').hidden = false;
    $('element-tree').setAttribute('aria-expanded', 'true');
    this.renderOutline();
    $('outline-filter').focus();
  },

  renderOutline() {
    const query = $('outline-filter').value.trim().toLowerCase();
    const list = $('outline-list');
    list.replaceChildren();
    const matches = this.outline.filter(node => [node.tag,node.name,node.text].some(value => value.toLowerCase().includes(query)));
    for (const node of matches.slice(0, 600)) {
      const row = document.createElement('li');
      row.style.paddingInlineStart = Math.min(node.depth, 10) * 11 + 'px';
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.node = String(node.id);
      button.draggable = node.movable;
      button.addEventListener('dragstart',event=>{
        if(!node.movable||busy||visualEditor.hasDrafts()){event.preventDefault();return;}
        this.draggedNode=node;
        event.dataTransfer.effectAllowed='move';
        event.dataTransfer.setData('text/plain',String(node.id));
      });
      button.addEventListener('dragend',()=>{
        this.draggedNode=null;
        for(const marked of list.querySelectorAll('[data-drop]'))delete marked.dataset.drop;
      });
      const side=event=>{
        const box=row.getBoundingClientRect();
        return event.clientY<box.top+box.height/2?'before':'after';
      };
      const allowed=()=>this.draggedNode&&node.movable&&this.draggedNode.id!==node.id&&this.draggedNode.parent===node.parent;
      row.addEventListener('dragover',event=>{
        if(!allowed())return;
        event.preventDefault();
        event.dataTransfer.dropEffect='move';
        row.dataset.drop=side(event);
      });
      row.addEventListener('dragleave',()=>{delete row.dataset.drop;});
      row.addEventListener('drop',event=>{
        if(!allowed())return;
        event.preventDefault();
        delete row.dataset.drop;
        const dragged=this.draggedNode;
        this.draggedNode=null;
        this.moveBlock(dragged.id,node.id,side(event));
      });
      button.textContent = '<' + node.tag + '>' + (node.name ? ' #' + node.name : '') + (node.text ? ' · ' + node.text : '');
      this.markOutlineButton(button);
      button.addEventListener('click', event => {
        if (busy || !this.ready || !visualEditor.channel) return;
        const toggle=event.ctrlKey||event.metaKey||$('outline-multiple').getAttribute('aria-pressed')==='true';
        if (!toggle&&node.id === visualEditor.selection?.node_id && !$('element-panel').hidden) return;
        $('site-frame').contentWindow.postMessage({vavicraft:visualEditor.channel,type:'select-node',node_id:node.id,toggle}, '*');
        if (!toggle&&$('outline-panel').parentElement.clientWidth <= 620) this.closeOutline();
      });
      row.append(button);
      list.append(row);
    }
    $('outline-status').textContent = !this.ready ? 'Загружаем структуру…' : !matches.length ? 'Элементы не найдены.' :
      matches.length > 600 ? 'Показаны первые 600 элементов. Уточните поиск.' : '';
  },

  async loadMoveTargets(nodeId){
    this.moveTargets={};
    $('element-move').hidden=true;
    if(!this.outline.some(node=>node.id===nodeId&&node.movable))return;
    const channel=visualEditor.channel;
    const {projectId,versionId}=visualEditor.context;
    const page=encodeURIComponent(visualEditor.page);
    try{
      const targets=await api(`/api/projects/${projectId}/move-targets?version_id=${versionId}&page=${page}&node_id=${nodeId}`);
      if(channel!==visualEditor.channel||nodeId!==this.selectedNode||this.selectedNodes.size!==1)return;
      this.moveTargets=targets;
      $('element-move').hidden=!Object.keys(targets).length;
    }catch(error){
      if(channel===visualEditor.channel&&nodeId===this.selectedNode)notify(error.message);
    }
  },

  updateMovePositions(){
    const positions=this.moveTargets[$('move-target').value]||[];
    const labels={before:'Перед элементом',after:'После элемента',inside:'В конец контейнера'};
    $('move-position').replaceChildren(...positions.map(position=>new Option(labels[position],position)));
    $('move-confirm').disabled=!positions.length;
  },

  openMove(nodeId){
    if(busy||nodeId!==this.selectedNode||!Object.keys(this.moveTargets).length||visualEditor.guardDrafts())return;
    if(codeEditor.changed().length){notify('Сохраните или отмените черновик кода.');return;}
    const field=$('move-target');
    field.replaceChildren(new Option('Выберите элемент…',''));
    this.outline.forEach((node,index)=>{
      if(!this.moveTargets[node.id])return;
      const label=node.name?' #'+node.name:node.text?' · '+node.text:'';
      const line='  '.repeat(Math.min(5,node.depth))+`<${node.tag}>${label}`;
      field.add(new Option(node.name?line:line+` · элемент ${index+1}`,node.id));
    });
    this.updateMovePositions();
    $('element-move-dialog').showModal();
    field.focus();
  },

  async moveBlock(sourceId,targetId,position){
    const context=visualEditor.context,page=visualEditor.page;
    if(busy||!context?.editable||visualEditor.guardDrafts())return;
    if(codeEditor.changed().length){notify('Сохраните или отмените черновик кода.');return;}
    setBusy(true,'Перемещаем блок…');
    try{
      const project=await api(`/api/projects/${context.projectId}/structure`,{method:'POST',body:JSON.stringify({
        base_version_id:context.versionId,page,node_id:sourceId,target_id:targetId,position,action:'move',
      })});
      renderProject(project);
    }catch(error){notify(error.message);await refreshCurrentAfterError(context.projectId);}
    finally{setBusy(false);}
  },

  async check() {
    const project = currentProject;
    if (busy || !project?.version) return;
    const version = previewVersion?.id || project.version.id;
    this.reportController?.abort();
    const controller = new AbortController();
    this.reportController = controller;
    const {signal} = controller;
    $('preview-more').open = false;
    if(!$('site-check-dialog').open)$('site-check-dialog').showModal();
    siteReadiness.resetReport();
    $('site-check-list').replaceChildren();
    $('site-check-status').textContent = 'Проверяем сохранённую версию…';
    $('site-check-download').disabled = true;
    try {
      const result = await api(`/api/projects/${project.id}/check?version_id=${version}&include_pages=true`, {signal});
      if (signal.aborted || !$('site-check-dialog').open) return;
      $('site-check-status').textContent = result.total
        ? `Замечаний: ${result.total}${result.total > result.issues.length ? '. Показаны первые ' + result.issues.length : ''}.`
        : 'В проверенных категориях замечаний нет.';
      $('site-check-list').replaceChildren(...result.issues.map(item=>this.issueRow(item,project.id,version)));
      $('site-check-download').disabled = false;
      await siteReadiness.check(project.id, version, result.pages, signal);
    } catch(error) {
      if (!signal.aborted) {
        $('site-check-status').textContent = error.message;
        $('site-check-mobile-status').textContent = 'Не удалось подготовить проверку страниц.';
      }
    } finally {
      if (!signal.aborted) $('site-check-download').disabled = false;
    }
  },

  issueRow(item, projectId, versionId) {
    const issue = document.createElement('li');
    const file = document.createElement('strong');
    file.textContent = item.file + (item.line ? ' · строка ' + item.line : '');
    const detail = document.createElement('span');
    detail.textContent = item.value ? item.value + ' · ' + item.message : item.message;
    const open = document.createElement('button');
    open.type = 'button';
    open.className = 'button';
    open.textContent = 'Открыть';
    open.addEventListener('click', () => this.openIssue(item, projectId, versionId));
    issue.append(file, detail, open);
    if(reportFixFields[item.fix]&&!previewVersion&&versionId===currentProject?.version?.id){
      const fix=document.createElement('button');
      fix.className='button';
      fix.type='button';
      fix.textContent=reportFixFields[item.fix].button;
      fix.addEventListener('click',()=>this.fixForm(issue,fix,item,projectId,versionId));
      issue.append(fix);
    }
    return issue;
  },

  async fixForm(row,button,item,projectId,versionId){
    if(busy||row.querySelector('form'))return;
    const form=document.createElement('form');
    form.className='report-fix';
    const label=document.createElement('label');
    const status=document.createElement('span');
    status.setAttribute('role','status');
    const fix=reportFixFields[item.fix];
    const field=document.createElement(item.fix==='link'?'select':'input');
    label.textContent=fix.label;
    if(fix.limit)field.maxLength=fix.limit;
    if(fix.metadata)field.required=true;
    if(item.fix==='alt'){
      field.placeholder='Оставьте пустым для декоративной картинки';
    }
    label.append(field);
    const save=document.createElement('button');
    save.type='submit';
    save.className='button primary-button';
    save.textContent='Сохранить';
    const cancel=document.createElement('button');
    cancel.type='button';
    cancel.className='button';
    cancel.textContent='Отмена';
    cancel.addEventListener('click',()=>{form.remove();button.hidden=false;});
    form.append(label,save,cancel,status);
    form.addEventListener('submit',async event=>{
      event.preventDefault();
      if(busy||currentProject?.id!==projectId||currentProject.version?.id!==versionId)return;
      if(codeEditor.changed().length||visualEditor.hasDrafts()){
        status.textContent='Сохраните или отмените текущие правки.';
        return;
      }
      const value=fix.metadata?field.value.trim():field.value;
      if(fix.metadata&&!value){status.textContent='Введите текст.';field.focus();return;}
      setBusy(true,'Исправляем замечание…');
      let saved=false;
      try{
        const path=fix.metadata?'metadata':'check/fix';
        const changes=fix.metadata?{[item.fix]:value}:{node_id:item.node_id,kind:item.fix,value};
        const project=await api(`/api/projects/${projectId}/${path}`,{method:'POST',body:JSON.stringify({
          base_version_id:versionId,page:item.file,...changes,
        })});
        this.lastReportFix={projectId,versionId:project.version.id};
        renderProject(project);
        saved=true;
      }catch(error){status.textContent=error.message;}
      finally{setBusy(false);}
      if(saved)await this.check();
    });
    row.append(form);
    button.hidden=true;
    if(item.fix==='link'){
      save.disabled=true;
      try{
        const data=await api(`/api/projects/${projectId}/pages?version_id=${versionId}`);
        field.replaceChildren(...data.pages.map(page=>new Option(page.title+' · '+page.path,page.path)));
        save.disabled=!data.pages.length;
      }catch(error){status.textContent=error.message;}
    }
    field.focus();
  },

  async undoReportFix() {
    const fix=this.lastReportFix;
    if(!fix||busy||previewVersion||projectIsLocked()||fix.projectId!==currentProject?.id||
      fix.versionId!==currentProject.version?.id)return;
    if(codeEditor.changed().length||visualEditor.hasDrafts()){
      $('site-check-status').textContent='Сохраните или отмените текущие правки.';
      return;
    }
    setBusy(true,'Отменяем исправление…');
    let restored=false;
    try {
      const project=await api(`/api/projects/${fix.projectId}/undo-visual`,{method:'POST',
        body:JSON.stringify({base_version_id:fix.versionId})});
      this.lastReportFix=null;
      renderProject(project);
      restored=true;
    } catch(error) {
      $('site-check-status').textContent=error.message;
    } finally {setBusy(false);}
    if(restored)await this.check();
  },

  async openIssue(item, projectId, versionId) {
    if (busy || currentProject?.id !== projectId || (previewVersion?.id || currentProject.version?.id) !== versionId) return;
    if (visualEditor.hasDrafts()) {
      $('site-check-status').textContent = 'Сначала сохраните или отмените правки выбранного элемента.';
      return;
    }
    $('site-check-dialog').close();
    const context = visualEditor.context;
    const pageAvailable = context?.url && visualEditor.pages.some(page => page.path === item.file);
    if (pageAvailable && (item.kind === 'preview_overflow' || item.kind === 'preview_js')) {
      selectTab('site');
      visualEditor.mode = 'test';
      if (item.kind === 'preview_overflow') previewSize.set(previewSize.presets.mobile);
      await visualEditor.go(item.file);
      return;
    }
    if (!Number.isInteger(item.node_id) || !context?.editable || !pageAvailable) {
      selectTab('files', item);
      return;
    }
    selectTab('site');
    visualEditor.mode = 'edit';
    await visualEditor.go(item.file);
    if (visualEditor.context?.projectId !== projectId || visualEditor.context?.versionId !== versionId || visualEditor.page !== item.file) return;
    if (!visualEditor.channel || !this.outline.some(node => node.id === item.node_id)) {
      selectTab('files', item);
      return;
    }
    this.issueTarget = item;
    this.selectIssueNode();
  },

  selectIssueNode() {
    if (!this.issueTarget || !this.ready || !visualEditor.channel) return;
    $('site-frame').contentWindow.postMessage({vavicraft:visualEditor.channel,type:'select-node',node_id:this.issueTarget.node_id}, '*');
  },

  missingIssueNode(nodeId) {
    if (this.issueTarget?.node_id !== nodeId) return;
    const item = this.issueTarget;
    this.issueTarget = null;
    selectTab('files', item);
  },

  async openPalette(projectWide=false) {
    if (busy || $('site-palette').disabled) return;
    const project = currentProject;
    const context = {projectId:project.id, versionId:project.version.id, projectWide};
    const title = projectWide?'Общие стили проекта':'Палитра страниц';
    $('palette-title').textContent=title;
    $('palette-description').textContent=projectWide
      ? 'Настройки действуют на всех страницах проекта. Пустые поля оставляют оформление сайта.'
      : 'Выберите страницы и задайте их цвета и шрифт.';
    $('palette-cancel').setAttribute('aria-label',`Закрыть: ${title}`);
    $('palette-save').textContent=projectWide?'Сохранить стили':'Применить палитру';
    $('palette-page-fields').hidden=projectWide;
    $('project-style-fields').hidden=!projectWide;
    $('project-style-fields').disabled=!projectWide;
    $('project-more').open = false;
    $('palette-dialog').showModal();
    $('palette-status').textContent = projectWide?'':'Загружаем страницы…';
    $('palette-form').hidden = true;
    try {
      const pages=projectWide?[]:(await api(`/api/projects/${context.projectId}/palette?version_id=${context.versionId}`)).pages;
      if (!$('palette-dialog').open || currentProject?.version?.id !== context.versionId) return;
      const initial=(projectWide?project.version.design?._project_styles:pages.find(page=>page.path===visualEditor.page)?.palette)||{};
      $('palette-pages').replaceChildren();
      for (const page of pages) {
        const label = document.createElement('label');
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.value = page.path;
        checkbox.checked = true;
        label.append(checkbox, document.createTextNode(page.title + ' · ' + page.path));
        $('palette-pages').append(label);
      }
      for (const [key,fallback] of [['background','#ffffff'],['text','#24332b'],['accent','#168269']]) {
        $('palette-'+key+'-enabled').checked = !!initial[key];
        $('palette-'+key).value = initial[key] || fallback;
      }
      $('palette-font').value = initial.font || '';
      if(projectWide){
        for(const field of $('project-style-fields').querySelectorAll('[data-project-style]')){
          field.value=initial[field.dataset.projectStyle]??'';
        }
        for(const field of $('project-style-fields').querySelectorAll('[data-heading-size]')){
          field.value=initial.heading_sizes?.[field.dataset.headingSize]??'';
        }
      }
      this.paletteContext = context;
      $('palette-form').hidden = false;
      $('palette-status').textContent = '';
      this.sync();
    } catch(error) { $('palette-status').textContent = error.message; }
  },

  async savePalette(event) {
    event.preventDefault();
    const context = this.paletteContext;
    if (busy || !context) return;
    if(currentProject?.id!==context.projectId||currentProject.version?.id!==context.versionId){
      $('palette-status').textContent='Версия изменилась. Откройте настройки заново.';
      return;
    }
    if (codeEditor.changed().length || visualEditor.hasDrafts()) {
      $('palette-status').textContent = 'Сохраните или отмените текущие правки перед изменением оформления.';
      return;
    }
    const pages = [...$('palette-pages').querySelectorAll('input:checked')].map(input => input.value);
    if (!context.projectWide && !pages.length) {
      $('palette-status').textContent = 'Выберите хотя бы одну страницу.';
      return;
    }
    const payload = {base_version_id:context.versionId, font:$('palette-font').value || null};
    if(context.projectWide){
      for(const field of $('project-style-fields').querySelectorAll('[data-project-style]')){
        if(field.value!=='')payload[field.dataset.projectStyle]=field.type==='number'?field.valueAsNumber:field.value;
      }
      payload.heading_sizes={};
      for(const field of $('project-style-fields').querySelectorAll('[data-heading-size]')){
        if(field.value!=='')payload.heading_sizes[field.dataset.headingSize]=field.valueAsNumber;
      }
    }else{
      payload.pages=pages;
    }
    for (const key of ['background','text','accent']) {
      if ($('palette-'+key+'-enabled').checked) payload[key] = $('palette-'+key).value;
    }
    const endpoint=context.projectWide?'project-styles':'palette';
    setBusy(true, 'Сохраняем оформление…');
    try {
      const project = await api(`/api/projects/${context.projectId}/${endpoint}`, {method:'POST',body:JSON.stringify(payload)});
      $('palette-dialog').close();
      renderProject(project);
      notify(context.projectWide?'Общие стили проекта сохранены.':'Палитра применена к выбранным страницам.');
    } catch(error) {
      $('palette-status').textContent = error.message;
      await refreshCurrentAfterError(context.projectId);
    } finally { setBusy(false); }
  },

  openImport() {
    if (busy || visualEditor.guardDrafts()) return;
    if (!user) { showAuth(); return; }
    $('project-drawer').close();
    $('projects-toggle').setAttribute('aria-expanded','false');
    $('import-form').reset();
    $('import-status').textContent = '';
    $('import-dialog').showModal();
  },

  async importSite(event) {
    event.preventDefault();
    if (busy || !user) return;
    const file = $('import-file').files[0];
    const name = $('import-name').value.trim();
    if (!name || !file || file.size > 25_000_000) {
      $('import-status').textContent = 'Укажите название и выберите ZIP до 25 МБ.';
      return;
    }
    setBusy(true, 'Импортируем ZIP…');
    $('import-status').textContent = 'Читаем файлы…';
    try {
      const project = await api('/api/projects/import?name='+encodeURIComponent(name), {
        method:'POST', headers:{'Content-Type':'application/zip'}, body:file,
      });
      clearTimeout(pollTimer);
      pollEpoch++;
      $('import-dialog').close();
      renderProject(project);
      $('prompt').value = '';
      notify('Сайт импортирован. Нажмите «Запустить сайт», чтобы открыть предпросмотр.');
      await loadProjects();
    } catch(error) { $('import-status').textContent = error.message; }
    finally { setBusy(false); }
  },

  init() {
    $('element-tree').addEventListener('click', () => this.toggleOutline());
    $('element-move').addEventListener('click', () => this.openMove(visualEditor.selection?.node_id));
    $('move-target').addEventListener('change', () => this.updateMovePositions());
    $('move-cancel').addEventListener('click', () => $('element-move-dialog').close());
    $('move-form').addEventListener('submit', event => {
      event.preventDefault();
      const target=Number($('move-target').value),position=$('move-position').value;
      $('element-move-dialog').close();
      if(this.selectedNode!==null&&this.moveTargets[target]?.includes(position)){
        this.moveBlock(this.selectedNode,target,position);
      }
    });
    $('outline-close').addEventListener('click', () => this.closeOutline());
    $('outline-multiple').addEventListener('click',event=>{
      const button=event.currentTarget;
      button.setAttribute('aria-pressed',String(button.getAttribute('aria-pressed')!=='true'));
    });
    $('outline-filter').addEventListener('input', () => this.renderOutline());
    $('element-delete').addEventListener('click', () => {
      const selected = visualEditor.selection;
      if (busy || !selected || selected.tag === 'body') return;
      if (visualEditor.hasDrafts() || codeEditor.changed().length) {
        notify('Сохраните или отмените текущие правки.');
        return;
      }
      this.deleteTarget = selected;
      $('element-delete-label').textContent = '<' + selected.tag + '> · ' + visualEditor.page;
      $('element-delete-dialog').showModal();
    });
    $('element-delete-confirm').addEventListener('click', () => {
      $('element-delete-dialog').close();
      if (this.deleteTarget === visualEditor.selection) workspaceTools.structure('delete', true);
    });
    $('element-delete-dialog').addEventListener('close', () => { this.deleteTarget = null; });
    $('check-site').addEventListener('click', () => this.check());
    $('site-check-undo').addEventListener('click', () => this.undoReportFix());
    $('site-check-dialog').addEventListener('close', () => {
      if ($('site-check-dialog').open) return;
      this.reportController?.abort();
      this.reportController = null;
    });
    $('site-check-download').addEventListener('click', () => {
      $('site-check-dialog').close();
      $('download-site').click();
    });
    $('site-palette').addEventListener('click', () => this.openPalette());
    $('project-styles-open').addEventListener('click', () => this.openPalette(true));
    $('palette-dialog').addEventListener('close', () => { this.paletteContext = null; });
    $('palette-form').addEventListener('submit', event => this.savePalette(event));
    for (const key of ['background','text','accent']) {
      $('palette-'+key).addEventListener('input', () => { $('palette-'+key+'-enabled').checked = true; });
    }
    $('import-project').addEventListener('click', () => this.openImport());
    $('import-file').addEventListener('change', () => {
      if (!$('import-name').value) $('import-name').value = ($('import-file').files[0]?.name || '').replace(/\.zip$/i,'').slice(0,100);
    });
    $('import-form').addEventListener('submit', event => this.importSite(event));
    for (const id of ['element-delete','site-check','palette','import']) {
      $(id+'-cancel').addEventListener('click', () => { if (!busy) $(id+'-dialog').close(); });
      $(id+'-dialog').addEventListener('cancel', event => { if (busy) event.preventDefault(); });
    }
  },
};
