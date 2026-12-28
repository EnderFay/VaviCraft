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

const editorHelp = {
  open() {
    if (!document.querySelector('dialog[open]')) $('commands-dialog').showModal();
  },

  showDevice(code) {
    const device = {Digit1:'desktop', Digit2:'tablet', Digit3:'mobile'}[code];
    if (!device || !siteUrl) return false;
    if (selectedTab !== 'site' || $('workspace').classList.contains('code-focused')) selectTab('site');
    $(device).click();
    if (innerWidth <= 820) $('preview-canvas').closest('.preview-panel').scrollIntoView();
    return true;
  },

  init() {
    previewSize.init();
    $('commands-open').addEventListener('click', () => this.open());
    $('commands-close').addEventListener('click', () => $('commands-dialog').close());
    document.addEventListener('keydown', event => {
      if (event.defaultPrevented || event.isComposing || event.shiftKey || event.repeat) return;
      if ((event.ctrlKey || event.metaKey) && !event.altKey && event.code === 'KeyK') {
        if (document.querySelector('dialog[open]:not(#commands-dialog)')) return;
        event.preventDefault();
        if ($('commands-dialog').open) $('commands-dialog').close();
        else this.open();
      } else if (event.altKey && !event.ctrlKey && !event.metaKey && !document.querySelector('dialog[open]')) {
        if (this.showDevice(event.code)) event.preventDefault();
      }
    });
  },
};
