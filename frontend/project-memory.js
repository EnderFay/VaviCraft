const projectMemory = {
  project: null,
  revision: null,
  request: 0,
  saving: false,

  setLoading(loading) {
    $('project-memory-fields').disabled = loading || this.revision === null;
    $('project-memory-save').disabled = loading || this.revision === null;
  },

  async load() {
    const project = this.project;
    const request = ++this.request;
    this.revision = null;
    this.setLoading(true);
    $('project-memory-status').textContent = 'Загружаем память проекта…';
    $('project-memory-reload').hidden = true;
    try {
      const data = await api('/api/projects/' + project + '/memory');
      if (request !== this.request) return;
      this.revision = data.revision;
      for (const field of $('project-memory-fields').elements) {
        field.value = data.memory[field.name] || '';
      }
      $('project-memory-status').textContent = '';
    } catch (error) {
      if (request !== this.request) return;
      $('project-memory-status').textContent = error.message;
      $('project-memory-reload').hidden = false;
    } finally {
      if (request === this.request) this.setLoading(false);
    }
  },

  open() {
    if (!currentProject || busy || $('project-memory-dialog').open) return;
    this.project = currentProject.id;
    $('project-memory-form').reset();
    $('project-memory-dialog').showModal();
    this.load();
  },

  async save(event) {
    event.preventDefault();
    if (this.saving || this.revision === null || currentProject?.id !== this.project) return;
    const memory = Object.fromEntries(new FormData($('project-memory-form')));
    this.saving = true;
    this.setLoading(true);
    $('project-memory-status').textContent = 'Сохраняем…';
    $('project-memory-reload').hidden = true;
    try {
      const data = await api('/api/projects/' + this.project + '/memory', {
        method: 'PUT',
        body: JSON.stringify({memory, revision: this.revision}),
      });
      if (currentProject?.id === this.project) {
        currentProject.memory = data.memory;
        currentProject.memory_revision = data.revision;
      }
      $('project-memory-dialog').close();
      notify('Память проекта сохранена.');
    } catch (error) {
      $('project-memory-status').textContent = error.message;
      $('project-memory-reload').hidden = error.status !== 409;
    } finally {
      this.saving = false;
      this.setLoading(false);
    }
  },

  init() {
    const dialog = $('project-memory-dialog');
    $('project-memory-open').onclick = () => this.open();
    $('project-memory-close').onclick = () => { if (!this.saving) dialog.close(); };
    $('project-memory-reload').onclick = () => this.load();
    $('project-memory-form').addEventListener('submit', event => this.save(event));
    dialog.addEventListener('cancel', event => { if (this.saving) event.preventDefault(); });
    dialog.addEventListener('close', () => {
      if (dialog.open) return;
      this.request++;
      this.project = null;
      this.revision = null;
      if(currentProject) $('project-more').querySelector('summary').focus();
    });
  },
};
