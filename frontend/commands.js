// The iframe keeps its real viewport width. Scale the rendered result to fit the panel.
const previewSize = {
  width: 0,
  presets: {desktop: 0, tablet: 768, mobile: 390},

  set(width) {
    if (!Number.isInteger(width) || (width !== 0 && (width < 280 || width > 2560))) return;
    this.width = width;
    for (const [id, value] of Object.entries(this.presets)) {
      $(id).classList.toggle('active', value === width);
      $(id).setAttribute('aria-pressed', String(value === width));
    }
    $('preview-canvas').classList.toggle('fixed-width', !!width);
    this.layout();
  },

  layout() {
    const canvas = $('preview-canvas');
    const frame = $('site-frame');
    if (!canvas.clientWidth || !canvas.clientHeight) return;
    const available = canvas.clientWidth;
    const scale = this.width ? Math.min(1, available / this.width) : 1;
    const label = (this.width || available) + ' px';
    const zoom = scale < 1 ? ' · ' + Math.round(100 * scale) + '%' : '';
    $('canvas-width').textContent = label + zoom;
    $('canvas-width').setAttribute('aria-label', 'Ширина предпросмотра ' + label + zoom + '. Настроить');
    frame.style.width = this.width ? this.width + 'px' : '';
    frame.style.height = this.width ? Math.ceil(canvas.clientHeight / scale) + 'px' : '';
    frame.style.transform = this.width ? 'scale(' + scale + ')' : '';
    frame.style.left = this.width ? Math.max(0, (available - this.width * scale) / 2) + 'px' : '';
  },

  init() {
    for (const [id, width] of Object.entries(this.presets)) {
      $(id).addEventListener('click', () => this.set(width));
    }
    $('canvas-width').addEventListener('click', () => {
      $('width-input').value = Math.max(280, Math.min(2560, this.width || $('preview-canvas').clientWidth));
      $('width-dialog').showModal();
      $('width-input').select();
    });
    $('width-cancel').addEventListener('click', () => $('width-dialog').close());
    $('width-form').addEventListener('submit', event => {
      event.preventDefault();
      this.set($('width-input').valueAsNumber);
      $('width-dialog').close();
    });
    for (const button of document.querySelectorAll('[data-width]')) {
      button.addEventListener('click', () => {
        $('width-input').value = button.dataset.width;
        $('width-form').requestSubmit();
      });
    }
    new ResizeObserver(() => this.layout()).observe($('preview-canvas'));
  },
};

const commandMenu = {
  matches: [],
  index: 0,

  available() {
    const items = [];
    function add(id, title, words = '', keys = '', needsPreview = false) {
      const control = $(id);
      if (!control || control.disabled || control.hidden) return;
      items.push({id, title, words, keys, needsPreview});
    }
    add('projects-toggle', 'Мои проекты', 'список поиск');
    add('new-project', 'Новый проект', 'создать шаблоны главная');
    add('import-project', 'Импортировать ZIP', 'загрузить архив');
    if (currentProject?.version) {
      if (siteUrl) {
        add('mode-edit', 'Редактировать страницу', 'режим редактирование текст', '', true);
        add('mode-test', 'Проверить интерактивность', 'режим тест', '', true);
        add('apply-visual-drafts', 'Сохранить правки', 'черновик');
        add('undo-visual', 'Отменить правку', 'отмена назад undo');
        add('redo-visual', 'Повторить правку', 'повтор вперёд redo');
        add('element-tree', 'Дерево элементов', 'блоки структура', '', true);
        add('block-library-open', 'Библиотека блоков', 'компоненты', '', true);
        add('desktop', 'Экран по ширине окна', 'компьютер desktop', 'Alt + 1', true);
        add('tablet', 'Планшет · 768 px', 'экран tablet', 'Alt + 2', true);
        add('mobile', 'Телефон · 390 px', 'экран мобильный mobile', 'Alt + 3', true);
        add('canvas-width', 'Своя ширина экрана', 'размер px разрешение', '', true);
      }
      add('code-project', 'Редактор кода', 'html css js исходники');
      add('files-tab', 'Файлы сайта', 'исходники');
      add('site-tab', 'Предпросмотр сайта', 'вернуться');
      add('manage-pages', 'Все страницы', 'добавить');
      add('page-properties', 'Параметры страницы', 'seo описание');
      add('page-design', 'Дизайн страницы', 'фон шрифт');
      add('site-palette', 'Палитра сайта', 'цвета');
      add('images-project', 'Изображения', 'картинки загрузить');
      add('check-site', 'Проверить сайт', 'ошибки ссылки');
      add('history-project', 'История версий', 'восстановить сравнить');
      add('rename-project', 'Переименовать проект', 'название');
      add('download-site', 'Скачать ZIP', 'экспорт архив');
      add('deploy-site', 'Запустить сайт', 'docker');
    }
    add('theme-toggle', VaviTheme.get() === 'dark' ? 'Включить светлую тему' : 'Включить тёмную тему', 'цвет оформление тема');
    return items;
  },

  run(item) {
    if (!item || !this.available().some(option => option.id === item.id)) return;
    $('commands-dialog').close();
    if (item.needsPreview && selectedTab !== 'site') selectTab('site');
    $(item.id).click();
    if (innerWidth <= 820 && item.needsPreview) $('preview-canvas').closest('.preview-panel').scrollIntoView();
  },

  highlight(index) {
    const list = $('command-list');
    const field = $('command-search');
    if (!this.matches.length) {
      field.removeAttribute('aria-activedescendant');
      return;
    }
    this.index = (index + this.matches.length) % this.matches.length;
    Array.from(list.children).forEach((row, i) => row.setAttribute('aria-selected', String(i === this.index)));
    const current = list.children[this.index];
    field.setAttribute('aria-activedescendant', current.id);
    current.scrollIntoView({block: 'nearest'});
  },

  filter() {
    const normalize = text => text.toLowerCase().replace(/ё/g, 'е');
    const query = normalize($('command-search').value).trim().split(/\s+/);
    this.matches = this.available().filter(item => {
      const label = normalize(item.title + ' ' + item.words);
      return query.every(word => label.includes(word));
    });
    const list = $('command-list');
    list.replaceChildren();
    $('commands-empty').hidden = !!this.matches.length;
    this.matches.forEach((item, index) => {
      const row = document.createElement('div');
      row.id = 'command-' + item.id;
      row.setAttribute('role', 'option');
      row.textContent = item.title;
      const hint = document.createElement('kbd');
      hint.textContent = item.keys || '↵';
      row.append(hint);
      row.addEventListener('click', () => this.run(item));
      list.append(row);
    });
    this.highlight(0);
  },

  open() {
    if (document.querySelector('dialog[open]')) return;
    $('command-search').value = '';
    $('commands-dialog').showModal();
    this.filter();
    $('command-search').focus();
  },

  init() {
    previewSize.init();
    $('commands-open').addEventListener('click', () => this.open());
    $('commands-close').addEventListener('click', () => $('commands-dialog').close());
    $('command-search').addEventListener('input', () => this.filter());
    $('command-search').addEventListener('keydown', event => {
      if (event.isComposing || !['ArrowUp', 'ArrowDown', 'Enter'].includes(event.key)) return;
      event.preventDefault();
      if (event.key === 'Enter') this.run(this.matches[this.index]);
      else this.highlight(this.index + (event.key === 'ArrowDown' ? 1 : -1));
    });
    document.addEventListener('keydown', event => {
      if (event.defaultPrevented || event.isComposing || event.shiftKey || event.repeat) return;
      if ((event.ctrlKey || event.metaKey) && !event.altKey && event.code === 'KeyK') {
        if (document.querySelector('dialog[open]:not(#commands-dialog)')) return;
        event.preventDefault();
        if ($('commands-dialog').open) $('commands-dialog').close();
        else this.open();
      } else if (event.altKey && !event.ctrlKey && !event.metaKey && siteUrl && !document.querySelector('dialog[open]')) {
        const device = {Digit1:'desktop', Digit2:'tablet', Digit3:'mobile'}[event.code];
        if (!device) return;
        event.preventDefault();
        this.run(this.available().find(item => item.id === device));
      }
    });
  },
};
