const pagesPanel = {
  context: null,
  pages: [],
  referencesRequest: 0,

  sync() {
    $('manage-pages').disabled = busy || projectIsLocked() || !!previewVersion || !currentProject?.version;
    for (const id of ['pages-save','pages-close','shared-save','shared-close']) $(id).disabled = busy;
  },

  async open(preferred = visualEditor.page) {
    if ($('manage-pages').disabled) return;
    const project = currentProject;
    const context = {id: project.id, version: project.version.id};
    this.context = context;
    $('pages-dialog').showModal();
    $('pages-form').hidden = true;
    $('pages-status').textContent = 'Загружаем страницы…';
    try {
      const data = await api(`/api/projects/${context.id}/pages?version_id=${context.version}`);
      if (this.context !== context || !$('pages-dialog').open) return;
      this.pages = data.pages;
      $('manage-page-source').replaceChildren(...this.pages.map(page => new Option(page.title+' · '+page.path, page.path)));
      if (this.pages.some(page => page.path === preferred)) $('manage-page-source').value = preferred;
      $('page-action').value = 'create';
      $('page-template').value = 'blank';
      $('pages-status').textContent = '';
      $('pages-form').hidden = false;
      await this.actionChanged();
    } catch(error) { $('pages-status').textContent = error.message; }
  },

  async actionChanged() {
    const context = this.context;
    const page = $('manage-page-source').value;
    const action = $('page-action');
    const request = ++this.referencesRequest;
    for (const item of action.options) {
      item.disabled = page === 'index.html' && ['rename','delete'].includes(item.value);
    }
    if (action.selectedOptions[0]?.disabled) action.value = 'create';
    const deleting = action.value === 'delete';
    $('manage-page-new-wrap').hidden = deleting;
    $('manage-page-new').required = !deleting;
    $('manage-page-new').value = '';
    $('manage-page-new').placeholder = action.value === 'create' ? 'pages/about.html' : 'about.html';
    const creating = action.value === 'create';
    $('page-template-options').hidden = !creating;
    const source = this.pages.find(item => item.path === page);
    $('page-template-shared').disabled = !creating || !source?.regions.length;
    $('page-template-shared').checked = creating && !!source?.regions.length && $('page-template').value !== 'blank';
    $('pages-confirm').checked = false;
    $('pages-delete-note').hidden = !deleting;
    $('pages-delete-note').disabled = deleting;
    $('pages-save').textContent = {create:'Создать страницу',duplicate:'Дублировать страницу',rename:'Переименовать страницу',delete:'Удалить страницу'}[action.value];
    $('pages-status').textContent = '';
    if (!deleting || !context) return;
    $('pages-references').replaceChildren();
    $('pages-links-status').textContent = 'Ищем входящие ссылки…';
    try {
      const result = await api(`/api/projects/${context.id}/pages/references?version_id=${context.version}&page=${encodeURIComponent(page)}`);
      if (request !== this.referencesRequest || context !== this.context || !$('pages-dialog').open) return;
      $('pages-links-status').textContent = result.references.length ? 'После удаления ссылки с этих страниц перестанут работать.' : 'Статические ссылки с других страниц не найдены.';
      for (const reference of result.references) {
        const row = document.createElement('li');
        row.textContent = reference.page + ' · ' + reference.count;
        $('pages-references').append(row);
      }
      $('pages-delete-note').disabled = false;
    } catch (error) {
      if (request === this.referencesRequest && context === this.context) $('pages-links-status').textContent = error.message;
    }
  },

  async save(event) {
    event.preventDefault();
    const context = this.context;
    if (busy || !context) return;
    if (codeEditor.changed().length || visualEditor.hasDrafts()) {
      $('pages-status').textContent = 'Сначала сохраните или отмените текущие правки.';
      return;
    }
    const action = $('page-action').value;
    const confirmed = !$('pages-delete-note').disabled && $('pages-confirm').checked;
    if (action === 'delete' && !confirmed) {
      $('pages-status').textContent = 'Подтвердите удаление страницы.';
      return;
    }
    const payload = {base_version_id:context.version,action,page:$('manage-page-source').value,
                     name:$('manage-page-new').value.trim(),confirm:confirmed};
    if (action === 'create') {
      payload.template = $('page-template').value;
      if ($('page-template-shared').checked) payload.shared_source = payload.page;
    }
    setBusy(true, 'Сохраняем страницы…');
    try {
      const result = await api(`/api/projects/${context.id}/pages`, {method:'POST',body:JSON.stringify(payload)});
      $('pages-dialog').close();
      visualEditor.page = result.page;
      visualEditor.hash = visualEditor.search = '';
      visualEditor.scroll = {x:0,y:0};
      renderProject(result.project);
      notify(action === 'rename' ? `Страница переименована. Обновлено входящих ссылок: ${result.updated_links}.` : 'Страницы сохранены. Действие можно отменить.');
    } catch (error) { $('pages-status').textContent = error.message; }
    finally { setBusy(false); }
  },

  openShared() {
    if (busy || !this.context || this.pages.length < 2) {
      $('pages-status').textContent = 'Для общих блоков нужно хотя бы две страницы.';
      return;
    }
    const source = this.pages.find(page => page.path === $('manage-page-source').value);
    if (!source?.regions.length) {
      $('pages-status').textContent = 'На выбранной странице не найдены общая шапка или подвал. Выберите другую страницу.';
      return;
    }
    this.sharedSource = source.path;
    $('shared-source').textContent = 'Источник · '+source.path;
    $('shared-status').textContent = '';
    for (const region of ['header','footer']) {
      $('shared-'+region).disabled = !source.regions.includes(region);
      $('shared-'+region).checked = source.regions.includes(region);
    }
    $('shared-targets').replaceChildren();
    for (const page of this.pages.filter(page => page.path !== source.path)) {
      const label = document.createElement('label');
      const checkbox = document.createElement('input');
      checkbox.type = 'checkbox';
      checkbox.value = page.path;
      label.append(checkbox, document.createTextNode(page.title+' · '+page.path));
      $('shared-targets').append(label);
    }
    $('shared-dialog').showModal();
  },

  async saveShared(event) {
    event.preventDefault();
    const context = this.context;
    if (busy || !context) return;
    const regions = ['header','footer'].filter(region => $('shared-'+region).checked);
    const pages = [...$('shared-targets').querySelectorAll('input:checked')].map(input => input.value);
    if (!regions.length || !pages.length) {
      $('shared-status').textContent = 'Выберите блоки и хотя бы одну целевую страницу.';
      return;
    }
    if (codeEditor.changed().length || visualEditor.hasDrafts()) {
      $('shared-status').textContent = 'Сначала сохраните или отмените текущие правки.';
      return;
    }
    setBusy(true, 'Обновляем общие блоки…');
    try {
      const project = await api(`/api/projects/${context.id}/shared-regions`, {
        method:'POST', body:JSON.stringify({base_version_id:context.version,source:this.sharedSource,pages,regions}),
      });
      $('shared-dialog').close();
      $('pages-dialog').close();
      renderProject(project);
      notify('Общие блоки применены к выбранным страницам.');
    } catch (error) { $('shared-status').textContent = error.message; }
    finally { setBusy(false); }
  },

  init() {
    $('manage-pages').addEventListener('click', () => this.open());
    $('manage-page-source').addEventListener('change', () => this.actionChanged());
    $('page-action').addEventListener('change', () => this.actionChanged());
    $('page-template').addEventListener('change', () => {
      $('page-template-shared').checked = !$('page-template-shared').disabled && $('page-template').value !== 'blank';
    });
    $('pages-form').addEventListener('submit', event => this.save(event));
    $('pages-share').addEventListener('click', () => this.openShared());
    $('shared-form').addEventListener('submit', event => this.saveShared(event));
    for (const id of ['pages','shared']) {
      $(id+'-close').addEventListener('click', () => { if (!busy) $(id+'-dialog').close(); });
      $(id+'-dialog').addEventListener('cancel', event => { if (busy) event.preventDefault(); });
    }
    $('pages-dialog').addEventListener('close', () => {
      if (!$('pages-dialog').open) this.context = null;
    });
  },
};
