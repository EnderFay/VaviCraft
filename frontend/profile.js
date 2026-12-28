const profileMenu = {
  saving: false,
  file: null,
  removePhoto: false,
  previewUrl: null,

  avatar(id, name, source) {
    const element = $(id);
    const initials = name.trim().split(/\s+/).slice(0,2).map(word=>Array.from(word)[0] || '').join('').toLocaleUpperCase('ru');
    element.textContent = initials;
    if (source) {
      const image = document.createElement('img');
      image.alt = '';
      image.addEventListener('error',()=>image.remove(),{once:true});
      image.src = source;
      element.append(image);
    }
  },
  avatarUrl() {
    return user?.avatar_version ? `/api/auth/avatar?v=${encodeURIComponent(user.avatar_version)}` : null;
  },
  render() {
    $('account-label').textContent = user?.name || 'Войти';
    $('account-button').title = user ? 'Открыть профиль' : 'Вход и регистрация';
    $('account-button').setAttribute('aria-label', user ? 'Профиль, ' + user.name : 'Войти');
    $('profile-avatar').hidden = !user;
    $('profile-chevron').hidden = !user;
    if (!user) {
      this.toggle(false);
      $('account-button').removeAttribute('aria-controls');
      $('account-button').removeAttribute('aria-expanded');
      for (const id of ['profile-dialog','help-dialog']) $(id).close();
      return;
    }
    $('account-button').setAttribute('aria-controls','profile-menu');
    $('account-button').setAttribute('aria-expanded',String(!$('profile-menu').hidden));
    $('profile-name').textContent = user.name;
    $('profile-email').textContent = user.email;
    $('profile-tokens').textContent = tokenNumber(user.tokens_remaining);
    this.avatar('profile-avatar',user.name,this.avatarUrl());
    this.avatar('profile-menu-avatar',user.name,this.avatarUrl());
  },
  toggle(open) {
    $('profile-menu').hidden = !open;
    if (user) $('account-button').setAttribute('aria-expanded',String(open));
  },
  async open() {
    const snapshot = user;
    this.toggle(true);
    try {
      const data = await api('/api/auth/me');
      if (snapshot === user && !$('profile-menu').hidden) {
        user = data.user;
        this.render();
      }
    } catch (error) {
      if (error.status === 401 && snapshot === user) {
        user = null;
        resetWorkspace();
        renderAccount();
        showAuth();
      }
    }
  },
  clearPhotoDraft() {
    if (this.previewUrl) URL.revokeObjectURL(this.previewUrl);
    this.previewUrl = null;
    this.file = null;
    this.removePhoto = false;
    $('profile-photo-file').value = '';
  },
  refreshPhoto() {
    this.avatar('profile-photo',$('profile-display-name').value || user.name,
      this.removePhoto ? null : this.previewUrl || this.avatarUrl());
    $('profile-remove-photo').hidden = this.removePhoto || !(this.file || user.avatar_version);
  },
  settings() {
    if (!user) return;
    this.toggle(false);
    this.clearPhotoDraft();
    $('profile-display-name').value = user.name;
    $('profile-error').hidden = true;
    this.refreshPhoto();
    $('profile-dialog').showModal();
  },
  error(message) {
    $('profile-error').textContent = message;
    $('profile-error').hidden = false;
  },
  async save(event) {
    event.preventDefault();
    if (!user || this.saving) return;
    const name = $('profile-display-name').value.trim();
    if (!name) { this.error('Введите имя.'); return; }
    this.saving = true;
    $('profile-error').hidden = true;
    const fields = ['profile-save','profile-close','profile-remove-photo','profile-photo-file','profile-display-name'];
    fields.forEach(id=>$(id).disabled=true);
    try {
      const payload = {name};
      if (this.removePhoto) payload.avatar = null;
      else if (this.file) payload.avatar = await readImage(this.file);
      const data = await api('/api/auth/me',{method:'PATCH',body:JSON.stringify(payload)});
      user = data.user;
      this.render();
      $('profile-dialog').close();
      notify('Профиль сохранён');
    } catch (error) {
      this.error(error.message);
    } finally {
      this.saving = false;
      fields.forEach(id=>$(id).disabled=false);
    }
  },
  init() {
    $('account-button').addEventListener('click',()=>{
      if (!user) { setAuthMode('login'); showAuth(); }
      else if ($('profile-menu').hidden) this.open();
      else this.toggle(false);
    });
    document.addEventListener('click',event=>{
      if (!$('profile-menu').hidden && !$('profile').contains(event.target)) this.toggle(false);
    });
    document.addEventListener('keydown',event=>{
      if (event.key==='Escape' && !$('profile-menu').hidden) {
        this.toggle(false);
        $('account-button').focus();
      }
    });
    $('profile-settings').addEventListener('click',()=>this.settings());
    $('profile-help').addEventListener('click',()=>{this.toggle(false);$('help-dialog').showModal();});
    $('help-close').addEventListener('click',()=>$('help-dialog').close());
    $('help-dialog').addEventListener('close',()=>$('account-button').focus());
    $('profile-close').addEventListener('click',()=>{if (!this.saving) $('profile-dialog').close();});
    $('profile-dialog').addEventListener('cancel',event=>{if (this.saving) event.preventDefault();});
    $('profile-dialog').addEventListener('close',()=>{this.clearPhotoDraft();$('account-button').focus();});
    $('profile-form').addEventListener('submit',event=>this.save(event));
    $('profile-display-name').addEventListener('input',()=>{if (!this.previewUrl && !this.avatarUrl()) this.refreshPhoto();});
    $('profile-photo-file').addEventListener('change',event=>{
      const file = event.target.files[0];
      if (!file) return;
      if (!file.size || file.size > 500_000) {
        event.target.value = '';
        this.error('Выберите непустое фото до 500 КБ.');
        return;
      }
      this.clearPhotoDraft();
      this.file = file;
      this.previewUrl = URL.createObjectURL(file);
      $('profile-error').hidden = true;
      this.refreshPhoto();
    });
    $('profile-remove-photo').addEventListener('click',()=>{
      this.clearPhotoDraft();
      this.removePhoto = true;
      this.refreshPhoto();
    });
  },
};
