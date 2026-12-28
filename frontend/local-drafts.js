// Only the active browser can restore these drafts. Server versions remain explicit.
class LocalDraft {
  constructor(key) {
    this.key = key;
    this.raw = null;
    this.state = '';
    try {
      this.raw = localStorage.getItem(key);
      this.value = this.raw === null ? null : JSON.parse(this.raw);
    } catch {
      this.state = 'error';
    }
  }

  write(value) {
    try {
      const current = localStorage.getItem(this.key);
      const next = value === null ? null : JSON.stringify(value);
      if (current !== this.raw && current !== next) {
        this.state = 'conflict';
        return false;
      }
      if (current !== next) {
        if (next === null) localStorage.removeItem(this.key);
        else localStorage.setItem(this.key, next);
      }
      this.raw = next;
      this.value = value;
      this.state = '';
      return true;
    } catch {
      this.state = 'error';
      return false;
    }
  }

  message() {
    if (this.state === 'conflict') return 'Черновик изменён в другой вкладке. Сохраните текущие правки вручную.';
    if (this.state === 'error') return 'Не удалось сохранить черновик в браузере.';
    return this.raw === null ? '' : 'Черновик сохранён в этом браузере';
  }
}

const promptDraft = {
  record: null,
  scope: undefined,
  text: '',
  open(owner, project, carry = '') {
    const scope = owner ? JSON.stringify([owner, project ?? null]) : null;
    if (scope === this.scope) return;
    this.scope = scope;
    this.record = scope ? new LocalDraft('vavicraft.prompt.' + scope) : null;
    this.text = typeof this.record?.value === 'string' ? this.record.value.slice(0, 12000) : '';
    $('prompt').value = carry || this.text;
    this.sync();
  },
  sync() {
    if (!this.record) {
      $('prompt-draft-status').textContent = '';
      return;
    }
    const value = $('prompt').value;
    if (value !== this.text) {
      this.text = value;
      this.record.write(value || null);
    }
    $('prompt-draft-status').textContent = this.record.message();
  }
};
