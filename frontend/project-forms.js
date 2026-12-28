const projectForms = {
  projectId: null,
  request: null,
  downloading: false,

  sync() {
    $('submissions-open').disabled = busy || !currentProject?.version;
    if ($('submissions-dialog').open && this.projectId !== currentProject?.id) $('submissions-dialog').close();
  },

  async submit(context, page, channel, message) {
    const {node_id, name, email, message: text} = message;
    if (!Number.isInteger(node_id) || [name,email,text].some(value=>typeof value!=='string'||value.length>1000)) return;
    const reply = (ok, text) => {
      if (visualEditor.channel !== channel) return;
      $('site-frame').contentWindow.postMessage({vavicraft:channel,type:'form-result',node_id,ok,text}, '*');
    };
    if (busy || projectIsLocked() || previewVersion || currentProject?.id!==context.projectId ||
      currentProject.version?.id!==context.versionId) {
      reply(false, 'Дождитесь сохранения и повторите отправку в актуальном предпросмотре.');
      return;
    }
    try {
      await api(`/api/projects/${context.projectId}/submissions`,{method:'POST',body:JSON.stringify({
        version_id:context.versionId, page, node_id, name, email, message:text,
      })});
      reply(true, 'Тестовая заявка сохранена.');
    } catch (error) {
      reply(false, error.status===422?'Проверьте имя, email и длину сообщения.':error.message);
    }
  },

  async open() {
    if ($('submissions-open').disabled) return;
    const projectId = currentProject.id;
    this.projectId = projectId;
    this.request?.abort();
    const request = new AbortController();
    this.request = request;
    const dialog = $('submissions-dialog'), status = $('submissions-status');
    const download = $('submissions-download'), list = $('submissions-list');
    $('preview-more').open = false;
    list.replaceChildren();
    status.textContent = 'Загружаем заявки…';
    download.disabled = true;
    if (!dialog.open) dialog.showModal();
    try {
      const {submissions} = await api(`/api/projects/${projectId}/submissions`, {signal:request.signal});
      if (request.signal.aborted || this.projectId!==projectId || !dialog.open) return;
      for (const submission of submissions) {
        const row = document.createElement('li');
        const name = document.createElement('strong');
        name.textContent = submission.name;
        const email = document.createElement('span');
        email.textContent = submission.email;
        const source = document.createElement('span');
        source.textContent = new Date(submission.created_at*1000).toLocaleString('ru-RU')+' · '+submission.page;
        row.append(name,email,source);
        if (submission.message) {
          const message = document.createElement('span');
          message.className = 'submission-message';
          message.textContent = submission.message;
          row.append(message);
        }
        list.append(row);
      }
      status.textContent = submissions.length?`Тестовых заявок: ${submissions.length}.`:
        'Заявок пока нет. Вставьте форму из библиотеки блоков и заполните её в режиме «Просмотр».';
      download.disabled = !submissions.length;
    } catch (error) {
      if (!request.signal.aborted) status.textContent = error.message;
    }
  },

  async download() {
    const projectId = this.projectId, button = $('submissions-download');
    if (!projectId || projectId!==currentProject?.id || button.disabled || this.downloading) return;
    this.downloading = true;
    button.disabled = true;
    const request = this.request;
    try {
      const csv = await api(`/api/projects/${projectId}/submissions/csv`, {signal:request.signal}, 'blob');
      if (request.signal.aborted || this.projectId!==projectId || !$('submissions-dialog').open) return;
      const url = URL.createObjectURL(csv);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'submissions.csv';
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    } catch (error) {
      if (!request.signal.aborted) $('submissions-status').textContent = error.message;
    } finally {
      this.downloading = false;
      if (!request.signal.aborted) button.disabled = false;
    }
  },

  init() {
    $('submissions-open').addEventListener('click',()=>this.open());
    $('submissions-download').addEventListener('click',()=>this.download());
    $('submissions-close').addEventListener('click',()=>$('submissions-dialog').close());
    $('submissions-dialog').addEventListener('close',()=>{
      if (!$('submissions-dialog').open) {
        this.request?.abort();
        this.projectId = null;
        $('submissions-list').replaceChildren();
      }
    });
  },
};
