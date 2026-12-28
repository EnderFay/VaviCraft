// The gallery renders the same bundled HTML that the server copies into a version.
const templateGallery = {
  selected: null,
  waitingForLogin: false,
  saving: false,
  templates: [],

  render() {
    const grid = $('template-grid');
    grid.replaceChildren();
    for (const template of this.templates) {
      const card = document.createElement('button');
      card.className = 'template-card';
      card.setAttribute('aria-label', 'Посмотреть шаблон «' + template.name + '» · ' + template.category);
      const cover = document.createElement('img');
      cover.className = 'template-cover';
      cover.alt = '';
      cover.src = '/app/covers/' + encodeURIComponent(template.id) + '.webp';
      const caption = document.createElement('span');
      caption.className = 'template-caption';
      const title = document.createElement('strong');
      title.textContent = template.name;
      const label = document.createElement('span');
      label.textContent = template.category;
      caption.append(title, label);
      card.append(cover, caption);
      card.addEventListener('click', () => this.open(template));
      grid.append(card);
    }
  },

  async load() {
    $('gallery-status').textContent = 'Загружаем шаблоны…';
    $('gallery-retry').hidden = true;
    try {
      this.templates = await api('/api/templates');
      this.render();
      if(typeof pulse!=='undefined')pulse.gallery();
      $('gallery-status').textContent = '';
    } catch {
      $('gallery-status').textContent = 'Не удалось загрузить шаблоны. Проверьте подключение к серверу.';
      $('gallery-retry').hidden = false;
    }
  },

  open(template) {
    if (busy) return;
    this.selected = template;
    $('template-title').textContent = template.name;
    $('template-name').value = template.name + ' — ' + template.category.toLowerCase();
    $('template-frame').srcdoc = template.html.replace('<head>', '<head><base href="about:srcdoc">');
    this.setPhone(false);
    this.show();
  },

  show() {
    $('template-create').textContent = user ? 'Создать проект' : 'Войти и продолжить';
    $('template-status').textContent = '';
    if(!$('template-dialog').open)$('template-dialog').showModal();
  },

  setPhone(phone) {
    $('template-frame').classList.toggle('phone', phone);
    $('template-phone').setAttribute('aria-pressed', String(phone));
  },

  async create(event) {
    event.preventDefault();
    if (this.saving || busy || !this.selected) return;
    const name = $('template-name').value.trim();
    const status = $('template-status');
    if (!name) {
      status.textContent = 'Введите название проекта.';
      $('template-name').focus();
      return;
    }
    if (!user) {
      this.waitingForLogin = true;
      $('template-dialog').close();
      showAuth();
      return;
    }
    if (visualEditor.hasDrafts() || codeEditor.changed().length) {
      status.textContent = 'Сохраните или отмените правки в открытом проекте.';
      return;
    }
    this.saving = true;
    $('template-prev').disabled = $('template-next').disabled = $('template-create').disabled = $('template-close').disabled = $('template-name').disabled = true;
    status.textContent = 'Сохраняем первую версию…';
    setBusy(true, 'Создаём проект…');
    try {
      const project = await api('/api/projects/from-template', {
        method: 'POST', body: JSON.stringify({template: this.selected.id, name}),
      });
      clearTimeout(pollTimer);
      pollEpoch++;
      $('template-dialog').close();
      selectTab('site');
      renderProject(project);
    } catch (error) {
      if (error.status === 401) {
        this.waitingForLogin = true;
        $('template-dialog').close();
      } else {
        status.textContent = error.message;
      }
      return;
    } finally {
      this.saving = false;
      $('template-prev').disabled = $('template-next').disabled = $('template-create').disabled = $('template-close').disabled = $('template-name').disabled = false;
      setBusy(false);
    }
    // Deployment is separate: the saved project is available even if Docker is offline.
    await projectAction('deploy', 'Открываем проект…');
    if (siteUrl) {
      if (innerWidth <= 820 && typeof pulse!=='undefined') pulse.fold(true);
      visualEditor.setMode('edit');
      $('mode-edit').focus({preventScroll: true});
    }
    if (innerWidth <= 820) $('preview-canvas').closest('.preview-panel').scrollIntoView();
  },

  resume() {
    if (!this.waitingForLogin) return false;
    this.waitingForLogin = false;
    this.show();
    return true;
  },

  filterProjects() {
    const query = $('project-search').value.trim().toLocaleLowerCase('ru');
    const cards = [...$('project-list').querySelectorAll('.project-item')];
    for (const card of cards) card.hidden = !card.textContent.toLocaleLowerCase('ru').includes(query);
    $('project-no-results').hidden = !cards.length || cards.some(card => !card.hidden);
  },

  init() {
    $('gallery-retry').addEventListener('click', () => this.load());
    $('gallery-import').addEventListener('click', () => siteTools.openImport());
    $('jump-templates').addEventListener('click', () => {
      $('start-gallery').focus({preventScroll: true});
      $('start-gallery').scrollIntoView({block: 'start'});
    });
    $('template-phone').addEventListener('click', () => this.setPhone(!$('template-frame').classList.contains('phone')));
    $('template-form').addEventListener('submit', event => this.create(event));
    $('template-close').addEventListener('click', () => $('template-dialog').close());
    $('template-dialog').addEventListener('close', () => {
      if (!this.waitingForLogin && !$('template-dialog').open) $('template-frame').removeAttribute('srcdoc');
    });
    $('template-dialog').addEventListener('cancel', event => { if (this.saving) event.preventDefault(); });
    $('auth-dialog').addEventListener('close', () => {
      if (!user) this.waitingForLogin = false;
    });
    $('project-search').addEventListener('input', () => this.filterProjects());
    $('project-drawer').addEventListener('close', () => {
      $('project-search').value = '';
      this.filterProjects();
    });
    this.load();
  },
};
