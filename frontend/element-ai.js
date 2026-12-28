const elementAI = {
  target: null,
  suggestion: null,
  applying: false,
  sectionTags: new Set(['section', 'article', 'header', 'footer', 'aside', 'nav', 'div']),

  select(selection) {
    if (!user || busy || previewVersion || !currentProject?.version || visualEditor.guardDrafts()) return;
    if (selection.component_copy) {
      notify('Выберите элемент вне связанного компонента.');
      return;
    }
    this.target = {
      project: currentProject.id,
      base_version_id: currentProject.version.id,
      page: visualEditor.page,
      node_id: selection.node_id,
      scope: 'element',
      tag: selection.tag,
      label: '<' + selection.tag + '> · ' + String(selection.text || '').trim().slice(0, 60),
    };
    if(discussionMode)$('chat-create').click();
    pulse.expand(false);
    pulse.fold(false);
    $('element-panel').hidden = true;
    updateSend();
    $('prompt').focus();
  },

  matches(target) {
    return target && currentProject?.id === target.project &&
      currentProject?.version?.id === target.base_version_id && !previewVersion &&
      visualEditor.page === target.page;
  },

  sync() {
    const target = this.target;
    $('ai-element-target').hidden = !target;
    $('ai-element-clear').disabled = busy;
    const section = target?.scope === 'section';
    const option = $('ai-section-scope');
    $('ai-section-option').hidden = !target || !this.sectionTags.has(target.tag) || !this.matches(target);
    option.checked = section;
    option.disabled = busy;
    $('send').setAttribute('aria-label', target ? (section ? 'Предложить правку секции' : 'Предложить правку элемента') : currentProject ? 'Отправить запрос' : 'Создать сайт');
    $('prompt').placeholder = target ? (section ? 'Что изменить в секции?' : 'Как изменить выбранный элемент?') :
      currentProject ? 'Что изменить в проекте?' : 'Опишите сайт, который хотите создать…';
    if (!target) return;
    $('ai-element-label').textContent = this.matches(target)
      ? (section ? 'Правка секции ' : 'Правка элемента ') + target.label
      : 'Страница или версия изменилась. Выберите элемент заново.';
  },

  ready(target) {
    if (!this.matches(target)) {
      notify('Версия или страница изменилась. Выберите элемент заново.');
      return false;
    }
    if (visualEditor.guardDrafts()) return false;
    if (codeEditor.changed().length) {
      notify('Сначала сохраните или отмените черновики кода.');
      return false;
    }
    return true;
  },

  async request(prompt) {
    const target = this.target;
    if (!this.ready(target)) return;
    const {project, base_version_id, page, node_id, scope} = target;
    setBusy(true, scope === 'section' ? 'Готовим правки секции…' : 'Готовим правку элемента…');
    try {
      const result = await api('/api/projects/' + project + '/element-suggestion', {
        method: 'POST',
        body: JSON.stringify({base_version_id, page, node_id, scope, prompt, provider: selectedProvider, model: selectedModel}),
      });
      if (target !== this.target || !this.matches(target)) {
        notify('Страница или версия изменилась. Выберите элемент заново.');
        return;
      }
      this.suggestion = {target, changes: result.changes};
      const notes = ['После применения появится новая версия сайта.'];
      if (result.demo) notes.unshift('Деморежим показывает пример изменения оформления.');
      if (result.limited) notes.push('Часть ресурсов недоступна в статическом виде.');
      $('ai-element-review-note').textContent = notes.join(' ');
      $('ai-element-error').textContent = '';
      $('ai-element-title').textContent = scope === 'section' ? 'Предложение для секции' : 'Предложение для элемента';
      this.describeChanges(result.changes, result.labels);
      $('ai-element-preview').srcdoc = result.html;
      $('ai-element-review').showModal();
    } catch (error) {
      notify(error.message);
    } finally {
      setBusy(false);
    }
  },

  describeChanges(changes, targets) {
    const labels = {
      color: 'Цвет текста', background: 'Фон', font_size: 'Размер текста',
      font_weight: 'Начертание', text_align: 'Выравнивание', radius: 'Скругление',
      padding_x: 'Отступ по горизонтали', padding_y: 'Отступ по вертикали', width_percent: 'Ширина',
    };
    const words = {normal: 'обычное', bold: 'жирное', left: 'слева', center: 'по центру',
      right: 'справа', justify: 'по ширине'};
    const descriptions = [];
    for (const edit of changes.edits || [changes]) {
      const prefix = targets?.[edit.node_id] ? targets[edit.node_id] + ' · ' : '';
      if (edit.text !== undefined) descriptions.push(prefix + (edit.text ? 'Текст · «' + edit.text + '»' : 'Текст удалён'));
      for (const [name, value] of Object.entries(edit.styles || {})) {
        const shown = typeof value === 'number' ? value + (name === 'width_percent' ? '%' : ' px') : words[value] || value;
        descriptions.push(prefix + labels[name] + ' · ' + shown);
      }
    }
    $('ai-element-changes').replaceChildren(...descriptions.map(text => {
      const item = document.createElement('li');
      item.textContent = text;
      return item;
    }));
  },

  async apply() {
    if (busy || this.applying || !this.suggestion) return;
    const {target, changes} = this.suggestion;
    if (!this.ready(target)) return;
    const {project, base_version_id, page, node_id, scope} = target;
    this.applying = true;
    for (const id of ['apply', 'reject', 'close']) $('ai-element-' + id).disabled = true;
    $('ai-element-error').textContent = '';
    setBusy(true, scope === 'section' ? 'Сохраняем правки секции…' : 'Сохраняем правку элемента…');
    try {
      const projectData = await api('/api/projects/' + project + '/element-suggestion/apply', {
        method: 'POST',
        body: JSON.stringify({base_version_id, page, node_id, scope, changes}),
      });
      this.target = null;
      $('prompt').value = '';
      renderProject(projectData);
      $('ai-element-review').close();
      notify(scope === 'section' ? 'Правки секции сохранены.' : 'Правка элемента сохранена.');
    } catch (error) {
      $('ai-element-error').textContent = error.message;
      if (error.status === 503) await refreshCurrentAfterError(project);
    } finally {
      this.applying = false;
      for (const id of ['apply', 'reject', 'close']) $('ai-element-' + id).disabled = false;
      setBusy(false);
      if (user) await loadProjects();
    }
  },

  init() {
    const dialog = $('ai-element-review');
    for (const action of ['close', 'reject']) $('ai-element-' + action).onclick = () => {
      if (!this.applying) dialog.close();
    };
    $('ai-section-scope').onchange = event => {
      if (!this.target || busy) return;
      this.target = {...this.target, scope: event.target.checked ? 'section' : 'element'};
      updateSend();
    };
    $('ai-element-apply').onclick = () => this.apply();
    $('ai-element-clear').onclick = () => {
      this.target = null;
      updateSend();
      $('prompt').focus();
    };
    dialog.addEventListener('cancel', event => { if (this.applying) event.preventDefault(); });
    dialog.addEventListener('close', () => {
      this.suggestion = null;
      $('ai-element-preview').removeAttribute('srcdoc');
    });
  },
};
