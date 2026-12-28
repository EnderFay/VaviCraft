const discussionImages = {
  files: [],
  owner: null,
  modelKey: '',
  capability: null,
  checkFailed: false,
  checkId: 0,
  maxBytes: 5_000_000,
  maxFiles: 3,

  active() {
    return !!(discussionMode && currentProject && user && selectedProvider === 'ollama');
  },

  get supported() {
    return selectedProvider === 'ollama' && this.capability?.supported === true &&
      this.modelKey === JSON.stringify([user?.id, selectedModel]);
  },

  canSend() {
    return !this.active() || !this.files.length || this.supported;
  },

  async check(model, id) {
    try {
      const result = await api('/api/models/vision?model=' + encodeURIComponent(model));
      if (id !== this.checkId) return;
      this.capability = result;
    } catch {
      if (id !== this.checkId) return;
      this.checkFailed = true;
    }
    updateSend();
  },

  sync() {
    const owner = JSON.stringify([user?.id, currentProject?.id]);
    if (owner !== this.owner) {
      this.owner = owner;
      this.clear();
    }
    const active = this.active();
    $('discussion-images').hidden = !active;
    const key = active && selectedProvider === 'ollama' && selectedModel
      ? JSON.stringify([user.id, selectedModel]) : '';
    if (key !== this.modelKey) {
      this.modelKey = key;
      this.capability = null;
      this.checkFailed = false;
      const id = ++this.checkId;
      if (key) this.check(selectedModel, id);
    }
    $('discussion-image-add').disabled = busy || projectIsLocked() || !this.supported || this.files.length >= this.maxFiles;
    $('discussion-image-retry').hidden = !this.checkFailed;
    $('discussion-image-retry').disabled = busy || projectIsLocked();
    for (const button of $('discussion-image-list').querySelectorAll('button')) button.disabled = busy || projectIsLocked();
    if (!active) return;

    let hint = 'Выберите модель Ollama с поддержкой изображений.';
    if (key && this.checkFailed) hint = 'Не удалось проверить возможности модели.';
    else if (key && this.capability === null) hint = 'Проверяем поддержку изображений…';
    else if (this.supported) hint = this.capability.demo
      ? 'Деморежим показывает пример. Можно добавить до 3 изображений, всего до 5 МБ.'
      : 'До 3 файлов PNG, JPEG или WebP, всего до 5 МБ. Изображения отправляются только с этим вопросом.';
    else if (this.files.length) hint = 'Выберите совместимую модель или уберите вложения, чтобы отправить вопрос.';
    $('discussion-image-hint').textContent = hint;
  },

  add(files) {
    if (!this.supported || busy || projectIsLocked() || !this.active()) return;
    const total = [...this.files.map(item => item.file), ...files].reduce((sum, file) => sum + file.size, 0);
    if (files.some(file => !file.size || !['image/png', 'image/jpeg', 'image/webp'].includes(file.type))) {
      notify('Укажите непустое изображение PNG, JPEG или WebP.');
      return;
    }
    if (this.files.length + files.length > this.maxFiles || total > this.maxBytes) {
      notify('Можно прикрепить до 3 файлов общим размером до 5 МБ.');
      return;
    }
    for (const file of files) {
      const item = {file, url: URL.createObjectURL(file)};
      this.files.push(item);
      const card = document.createElement('div');
      card.className = 'discussion-image-card';
      const preview = document.createElement('img');
      preview.src = item.url;
      preview.alt = file.name;
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'icon-button';
      remove.textContent = '×';
      remove.setAttribute('aria-label', 'Убрать ' + file.name);
      remove.onclick = () => {
        if (busy) return;
        this.files = this.files.filter(candidate => candidate !== item);
        URL.revokeObjectURL(item.url);
        card.remove();
        updateSend();
        $('discussion-image-add').focus();
      };
      card.append(preview, remove);
      $('discussion-image-list').append(card);
    }
    updateSend();
  },

  encode() {
    return Promise.all(this.files.map(item => readImage(item.file)));
  },

  clear() {
    for (const item of this.files) URL.revokeObjectURL(item.url);
    this.files = [];
    $('discussion-image-list').replaceChildren();
  },

  init() {
    const input = $('discussion-image-input');
    $('discussion-image-add').onclick = () => input.click();
    input.onchange = () => {
      const files = Array.from(input.files);
      input.value = '';
      if (files.length) this.add(files);
    };
    $('discussion-image-retry').onclick = () => {
      this.modelKey = '';
      updateSend();
    };
  },
};
