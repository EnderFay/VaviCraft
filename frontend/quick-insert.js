const quickInsert = {
  pageContext: null,
  context: null,
  kind: null,
  file: null,
  path: null,
  previewUrl: null,

  setPage(data, context, mode) {
    if (mode==='edit' && context.editable) {
      this.pageContext = {projectId:context.projectId,versionId:context.versionId,page:data.page,
        nodes:new Map((data.outline || []).map(item=>[item.id,item]))};
    }
    this.sync();
  },
  reset() {
    this.pageContext = null;
    this.sync();
  },
  sync() {
    $('quick-insert-bar').hidden = !this.pageContext || selectedTab!=='site';
    for (const id of ['add-text','add-image','add-block','quick-insert-save','quick-insert-close']) {
      $(id).disabled = busy || projectIsLocked();
    }
  },
  status(message) {
    $('quick-insert-status').textContent = message;
    $('quick-insert-status').hidden = !message;
  },
  preview(source, name='') {
    $('quick-image-picked').hidden = !source;
    if (source) $('quick-image-preview').src = source;
    else $('quick-image-preview').removeAttribute('src');
    $('quick-image-name').textContent = name;
  },
  clearImage() {
    if (this.previewUrl) URL.revokeObjectURL(this.previewUrl);
    this.previewUrl = null;
    this.file = null;
    this.path = null;
    $('quick-image-file').value = '';
    this.preview(null);
    $('quick-image-library').querySelectorAll('button').forEach(button=>button.setAttribute('aria-pressed','false'));
  },
  chooseFile(file) {
    if (!file || busy) return;
    if (!file.size || file.size>5_000_000) {
      this.status('Выберите непустое изображение до 5 МБ.');
      return;
    }
    if (file.type && !['image/png','image/jpeg','image/webp','image/gif'].includes(file.type)) {
      this.status('Поддерживаются PNG, JPEG, WebP и GIF.');
      return;
    }
    this.clearImage();
    this.file = file;
    this.previewUrl = URL.createObjectURL(file);
    this.preview(this.previewUrl,file.name || 'Изображение из буфера');
    this.status('');
  },
  async loadImages(context) {
    try {
      const {projectId,versionId} = context;
      const {images} = await api(`/api/projects/${projectId}/images?version_id=${versionId}`);
      if (this.context!==context || !$('insert-dialog').open || !images.length) return;
      const heading = document.createElement('strong');
      heading.textContent = 'Из проекта';
      $('quick-image-library').append(heading);
      for (const item of images) {
        const button = document.createElement('button');
        button.type = 'button';
        button.title = item.path;
        button.setAttribute('aria-label',item.path);
        button.setAttribute('aria-pressed','false');
        const thumbnail = document.createElement('img');
        thumbnail.alt = '';
        thumbnail.loading = 'lazy';
        const source = `/api/projects/${projectId}/image?version_id=${versionId}&path=${encodeURIComponent(item.path)}`;
        thumbnail.src = source;
        button.append(thumbnail);
        button.addEventListener('click',()=>{
          if (busy) return;
          this.clearImage();
          this.path = item.path;
          this.preview(source,item.path);
          this.status('');
          button.setAttribute('aria-pressed','true');
        });
        $('quick-image-library').append(button);
      }
    } catch (error) {
      if (this.context===context && $('insert-dialog').open) this.status(error.message);
    }
  },
  open(kind) {
    if (!this.pageContext || busy || projectIsLocked() || visualEditor.guardDrafts()) return;
    if (codeEditor.changed().length) { notify('Сначала сохраните или отмените черновики кода.'); return; }
    const node = this.pageContext.nodes.get(visualEditor.selection?.node_id);
    this.context = {...this.pageContext,nodeId:node?.id};
    this.kind = kind;
    const form = $('quick-insert-form');
    form.reset();
    this.clearImage();
    this.status('');
    $('quick-image-library').replaceChildren();
    for (const type of ['text','image','block']) $(`quick-insert-${type}-fields`).hidden = type!==kind;
    $('quick-insert-title').textContent = {text:'Добавить текст',image:'Вставить изображение',block:'Добавить блок'}[kind];
    $('quick-text').required = kind==='text';
    const placement = $('quick-insert-placement');
    placement.replaceChildren();
    const options = {before:'Перед выбранным элементом',after:'После выбранного элемента',inside:'Внутри выбранного блока'};
    for (const value of node?.insert_positions || []) placement.add(new Option(options[value],value));
    placement.add(new Option('В конец страницы','page'));
    placement.value = node?.insert_positions?.includes('after') ? 'after' : 'page';
    $('insert-dialog').showModal();
    if (kind==='image') this.loadImages(this.context);
    if (kind==='text') $('quick-text').focus();
  },
  async save(event) {
    event.preventDefault();
    const context = this.context;
    if (busy || projectIsLocked() || !context) return;
    if (context.projectId!==currentProject?.id || context.versionId!==currentProject.version?.id ||
        context.page!==visualEditor.page || visualEditor.mode!=='edit' || previewVersion) {
      this.status('Страница или версия изменилась. Откройте вставку заново.');
      return;
    }
    if (visualEditor.guardDrafts() || codeEditor.changed().length) {
      this.status('Сначала сохраните или отмените текущие черновики.');
      return;
    }
    if (this.kind==='image' && !this.file && !this.path) { this.status('Выберите изображение.'); return; }
    const payload = {base_version_id:context.versionId,page:context.page,node_id:context.nodeId,
      action:'insert',kind:this.kind==='block' ? $('quick-block-kind').value : this.kind,placement:$('quick-insert-placement').value};
    setBusy(true,'Вставляем на страницу…');
    this.status('');
    try {
      if (this.kind==='text') {
        payload.text = $('quick-text').value;
        payload.text_tag = $('quick-text-tag').value;
      }
      if (this.kind==='image') {
        payload.alt = $('quick-image-alt').value;
        if (this.file) payload.upload = {name:this.file.name || 'image',content:await readImage(this.file)};
        else payload.image_path = this.path;
      }
      const project = await api(`/api/projects/${context.projectId}/structure`,{method:'POST',body:JSON.stringify(payload)});
      $('insert-dialog').close();
      renderProject(project);
      notify('Вставлено на страницу. Правку можно отменить.');
    } catch (error) {
      this.status(error.message);
      if (error.status===409 || error.status===503) await refreshCurrentAfterError(context.projectId);
    } finally {
      setBusy(false);
      await loadProjects();
    }
  },
  init() {
    for (const kind of ['text','image','block']) $(`add-${kind}`).addEventListener('click',()=>this.open(kind));
    $('quick-insert-form').addEventListener('submit',event=>this.save(event));
    $('quick-insert-close').addEventListener('click',()=>{if (!busy) $('insert-dialog').close();});
    $('insert-dialog').addEventListener('cancel',event=>{if (busy) event.preventDefault();});
    $('insert-dialog').addEventListener('close',()=>{
      this.context = null;
      this.clearImage();
      $('quick-image-library').replaceChildren();
    });
    $('quick-image-file').addEventListener('change',event=>this.chooseFile(event.target.files[0]));
    $('quick-image-clear').addEventListener('click',()=>{if (!busy) this.clearImage();});
    const drop = $('quick-image-drop');
    drop.addEventListener('dragover',event=>{event.preventDefault();drop.classList.add('is-over');});
    drop.addEventListener('dragleave',()=>drop.classList.remove('is-over'));
    drop.addEventListener('drop',event=>{
      event.preventDefault();
      drop.classList.remove('is-over');
      this.chooseFile(event.dataTransfer.files[0]);
    });
    $('insert-dialog').addEventListener('paste',event=>{
      const file = this.kind==='image' && Array.from(event.clipboardData?.files || []).find(item=>item.type.startsWith('image/'));
      if (!file) return;
      event.preventDefault();
      this.chooseFile(file);
    });
  },
};
