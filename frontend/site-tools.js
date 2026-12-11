const siteTools = {
  outline: [],
  ready: false,
  selectedNode: null,
  paletteContext: null,
  deleteTarget: null,
  reportRequest: 0,
  issueTarget: null,
  draggedNode: null,
  moveTargets: {},

  sync() {
    const version = currentProject?.version;
    $('check-site').disabled = busy || !version;
    $('site-palette').disabled = busy || projectIsLocked() || !version || !!previewVersion;
    $('import-project').disabled = busy;
    $('element-tree').disabled = busy || !visualEditor.context?.editable || !visualEditor.context?.url;
    $('palette-save').disabled = busy || !this.paletteContext;
    $('import-save').disabled = busy;
    $('element-move').disabled = busy || projectIsLocked();
  },

  resetOutline(close) {
    this.ready = false;
    this.draggedNode = null;
    this.issueTarget = null;
    this.selectedNode = null;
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

  markSelection(nodeId) {
    if (this.issueTarget?.node_id === nodeId) this.issueTarget = null;
    this.selectedNode = nodeId;
    for (const button of $('outline-list').querySelectorAll('button')) {
      button.setAttribute('aria-current', String(Number(button.dataset.node) === nodeId));
    }
    this.loadMoveTargets(nodeId);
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
      button.setAttribute('aria-current', String(node.id === this.selectedNode));
      button.addEventListener('click', () => {
        if (busy || !this.ready || !visualEditor.channel) return;
        if (node.id === visualEditor.selection?.node_id && !$('element-panel').hidden) return;
        $('site-frame').contentWindow.postMessage({vavicraft:visualEditor.channel,type:'select-node',node_id:node.id}, '*');
        if ($('outline-panel').parentElement.clientWidth <= 620) this.closeOutline();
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
      if(channel!==visualEditor.channel||nodeId!==this.selectedNode)return;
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
      if(project.version.id!==context.versionId)notify('Блок перемещён. Действие можно отменить.');
    }catch(error){notify(error.message);await refreshCurrentAfterError(context.projectId);}
    finally{setBusy(false);}
  },

  async check() {
    const project = currentProject;
    if (busy || !project?.version) return;
    const version = previewVersion?.id || project.version.id;
    const request = ++this.reportRequest;
    $('preview-more').open = false;
    if(!$('site-check-dialog').open)$('site-check-dialog').showModal();
    $('site-check-list').replaceChildren();
    $('site-check-status').textContent = 'Проверяем сохранённую версию…';
    $('site-check-download').disabled = true;
    try {
      const result = await api(`/api/projects/${project.id}/check?version_id=${version}`);
      if (request !== this.reportRequest || !$('site-check-dialog').open) return;
      $('site-check-status').textContent = result.total
        ? `Замечаний: ${result.total}${result.total > result.issues.length ? '. Показаны первые ' + result.issues.length : ''}.`
        : 'В проверенных категориях замечаний нет.';
      for (const item of result.issues) {
        const issue = document.createElement('li');
        const file = document.createElement('strong');
        file.textContent = item.file + (item.line ? ' · строка ' + item.line : '');
        const detail = document.createElement('span');
        detail.textContent = item.value + ' · ' + item.message;
        const open = document.createElement('button');
        open.type = 'button';
        open.className = 'button';
        open.textContent = 'Открыть';
        open.addEventListener('click', () => this.openIssue(item, project.id, version));
        issue.append(file, detail, open);
        if(item.fix&&!previewVersion&&version===project.version.id){
          const fix=document.createElement('button');
          fix.className='button';
          fix.type='button';
          fix.textContent=item.fix==='alt'?'Добавить alt':'Заменить ссылку';
          fix.addEventListener('click',()=>this.fixForm(issue,fix,item,project.id,version));
          issue.append(fix);
        }
        $('site-check-list').append(issue);
      }
    } catch(error) {
      if (request === this.reportRequest) $('site-check-status').textContent = error.message;
    } finally {
      if (request === this.reportRequest) $('site-check-download').disabled = false;
    }
  },

  async fixForm(row,button,item,projectId,versionId){
    if(busy||row.querySelector('form'))return;
    const form=document.createElement('form');
    form.className='report-fix';
    const label=document.createElement('label');
    const status=document.createElement('span');
    status.setAttribute('role','status');
    const field=document.createElement(item.fix==='alt'?'input':'select');
    label.textContent=item.fix==='alt'?'Описание картинки':'Новая страница';
    if(item.fix==='alt'){
      field.maxLength=300;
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
      setBusy(true,'Исправляем замечание…');
      let saved=false;
      try{
        const project=await api(`/api/projects/${projectId}/check/fix`,{method:'POST',body:JSON.stringify({
          base_version_id:versionId,page:item.file,node_id:item.node_id,kind:item.fix,value:field.value,
        })});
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

  async openIssue(item, projectId, versionId) {
    if (busy || currentProject?.id !== projectId || (previewVersion?.id || currentProject.version?.id) !== versionId) return;
    if (visualEditor.hasDrafts()) {
      $('site-check-status').textContent = 'Сначала сохраните или отмените правки выбранного элемента.';
      return;
    }
    $('site-check-dialog').close();
    const context = visualEditor.context;
    if (!Number.isInteger(item.node_id) || !context?.editable || !context.url || !visualEditor.pages.some(page => page.path === item.file)) {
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

  async openPalette() {
    if (busy || $('site-palette').disabled) return;
    const project = currentProject;
    const context = {projectId:project.id, versionId:project.version.id};
    $('project-more').open = false;
    $('palette-dialog').showModal();
    $('palette-status').textContent = 'Загружаем страницы…';
    $('palette-form').hidden = true;
    try {
      const data = await api(`/api/projects/${context.projectId}/palette?version_id=${context.versionId}`);
      if (!$('palette-dialog').open || currentProject?.version?.id !== context.versionId) return;
      const initial = data.pages.find(page => page.path === visualEditor.page)?.palette || {};
      $('palette-pages').replaceChildren();
      for (const page of data.pages) {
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
    if (codeEditor.changed().length || visualEditor.hasDrafts()) {
      $('palette-status').textContent = 'Сохраните или отмените текущие правки перед изменением палитры.';
      return;
    }
    const pages = [...$('palette-pages').querySelectorAll('input:checked')].map(input => input.value);
    if (!pages.length) {
      $('palette-status').textContent = 'Выберите хотя бы одну страницу.';
      return;
    }
    const payload = {base_version_id:context.versionId, pages, font:$('palette-font').value || null};
    for (const key of ['background','text','accent']) {
      if ($('palette-'+key+'-enabled').checked) payload[key] = $('palette-'+key).value;
    }
    setBusy(true, 'Сохраняем палитру…');
    try {
      const project = await api(`/api/projects/${context.projectId}/palette`, {method:'POST',body:JSON.stringify(payload)});
      $('palette-dialog').close();
      renderProject(project);
      notify('Палитра применена к выбранным страницам.');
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
    $('site-check-dialog').addEventListener('close', () => { this.reportRequest++; });
    $('site-check-download').addEventListener('click', () => {
      $('site-check-dialog').close();
      $('download-site').click();
    });
    $('site-palette').addEventListener('click', () => this.openPalette());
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
