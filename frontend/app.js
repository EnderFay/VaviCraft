const $ = id => document.getElementById(id);
let busy = false;
let downloadBusy = false;
let user = null;
let currentProject = null;
let siteUrl = null;
let previewVersion = null;
const busyStatuses = new Set(['generating','starting','stopping','deleting','restoring','previewing','styling']);
let designVersionId=null;
let designPage='index.html';
let selectedModel = '';
const selectedProvider = 'gigachat';
let modelsLoading = false;
let modelRequest = 0;
const providerName = id => id === 'gigachat' ? 'GigaChat' : 'Ollama';
let modelNames = [];
let authMode = 'login';
let toastTimer;
let pollTimer;
let pollEpoch=0;
let progressTimer;
let selectedTab='site';
let fileCache=null;
let filesLoadingKey=null;
let fileRequest=0;
let selectedFile='';
let selectedLine=null;
let renderedMessages='';
const generationDiagnostics={
  configuration:'Нужно настроить провайдера',
  authorization:'Проверьте доступ к провайдеру',
  balance:'Не хватает токенов',
  limit:'Достигнут лимит провайдера',
  connection:'Потеряна связь с провайдером',
  timeout:'Провайдер не ответил вовремя',
  unavailable:'Провайдер временно недоступен',
  model:'Модель недоступна',
  request:'Провайдер отклонил запрос',
  response:'Провайдер вернул некорректный результат',
  interrupted:'Генерация прервана'
};
let catalogFailure=null;
let discussionMode=false;

function discussionPreference(projectId, value) {
  if(!user||!projectId)return false;
  const key='vavicraft.discuss.'+JSON.stringify([user.id,projectId]);
  try{
    if(value!==undefined){
      if(value)localStorage.setItem(key,'1');
      else localStorage.removeItem(key);
    }
    return localStorage.getItem(key)==='1';
  }catch{
    return false;
  }
}

const progressLabels={queued:'В очереди',validating:'Проверяем провайдера и модель',generating:'Генерируем код',saving:'Сохраняем файлы',deploying:'Запускаем сайт',ready:'Сайт готов',failed:'Ошибка генерации',interrupted:'Генерация прервана'};

function notify(text) {
  $('toast').textContent = text; $('toast').hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => $('toast').hidden = true, 4000);
}
async function api(path, options = {}, responseType = 'json') {
  const response = await fetch(path, {...options, credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-VaviCraft': '1', ...(options.headers || {})}});
  if (response.ok && responseType === 'blob') return response.blob();
  const data = await response.json();
  if (!response.ok) {
    const detail = data.detail;
    const error = new Error(typeof detail === 'string' ? detail : detail?.message || 'Проверьте заполненные поля и повторите запрос.');
    error.status = response.status; error.projectId = detail?.project_id;
    error.diagnostic = detail?.diagnostic;
    if (Array.isArray(detail)) {
      error.validation = detail;
      const fields = {
        password: 'Пароль должен содержать от 8 до 256 символов.',
        email: 'Укажите корректный адрес электронной почты.',
        name: 'Проверьте название или имя.',
        prompt: 'Опишите сайт в пределах 12 000 символов.',
      };
      const field = detail[0]?.loc?.at(-1);
      if (Object.hasOwn(fields, field)) error.message = fields[field];
    }
    if (response.status === 401 && !path.includes('/auth/')) {
      user = null; currentProject = null; modelNames = []; selectedModel = '';
      resetWorkspace(); renderAccount(); showAuth();
    }
    throw error;
  }
  return data;
}
function rememberProject(id) {
  if (!user) return;
  try { if (id) localStorage.setItem(`vavicraft.active.${user.id}`, id); else localStorage.removeItem(`vavicraft.active.${user.id}`); } catch (_) {}
}
function rememberedProject() {
  if(window.location?.hash==='#home')return null;
  try { return localStorage.getItem(`vavicraft.active.${user.id}`); } catch (_) { return null; }
}
function projectIsLocked() { return !!currentProject && busyStatuses.has(currentProject.status); }
function updateSend() {
  if(typeof promptDraft!=='undefined')promptDraft.sync();
  renderGenerationRecovery();
  if(typeof elementAI!=='undefined')elementAI.sync();
  if(typeof pulse!=='undefined')pulse.syncComposer();
  syncChatMode();
  if(typeof discussionImages!=='undefined')discussionImages.sync();
  const attachmentsBlocked=typeof discussionImages!=='undefined'&&!discussionImages.canSend();
  $('send').disabled = busy || projectIsLocked() || attachmentsBlocked || !$('prompt').value.trim() || (user && (modelsLoading || !modelNames.includes(selectedModel)));
}
function syncChatMode() {
  const group=$('chat-modes');
  if(!group)return;
  group.hidden=!currentProject;
  $('prompt-form').classList.toggle('is-discussion',discussionMode);
  $('chat-create').setAttribute('aria-pressed',String(!discussionMode));
  $('chat-discuss').setAttribute('aria-pressed',String(discussionMode));
  $('chat-create').disabled=$('chat-discuss').disabled=busy||projectIsLocked();
  if(discussionMode){
    $('prompt').placeholder='Что хочешь обсудить о проекте?';
    $('send').setAttribute('aria-label','Отправить вопрос');
  }
}
function addMessage(text, type = 'assistant', kind = 'site') {
  const article = document.createElement('article'); article.className = `message ${type}`;
  if(kind==='discussion')article.classList.add('discussion-message');
  const label = document.createElement('div'); label.className = 'message-label';
  const avatar = document.createElement('span'); avatar.className = 'small-avatar'; avatar.textContent = type === 'user' ? 'Вы' : '✦';
  label.append(avatar, document.createTextNode(kind==='discussion'&&type==='assistant'?'VaviCraft · Обсуждение':type === 'user' ? 'Вы' : 'VaviCraft'));
  const body = document.createElement('div'); body.className = 'message-body'; body.textContent = text;
  article.append(label, body); $('messages').append(article); $('messages').scrollTop = $('messages').scrollHeight;
}
function setBusy(value,label='Выполняем запрос…',showPreview=true) {
  busy=value; const locked=value||projectIsLocked(); updateSend();
  $('loading-label').textContent = label;
  $('prompt').disabled=locked; $('loading-preview').hidden=!value || !showPreview || selectedTab==='files';
  $('refresh').disabled=value||!siteUrl;
  ['new-project','drawer-new','logout'].forEach(id => $(id).disabled=value);
  $('deploy-site').disabled=locked; $('download-site').disabled=value||downloadBusy||!currentProject?.version;
  document.querySelectorAll('.project-item').forEach(button=>button.disabled=value);
  updateProjectControls();
  $('address-status').textContent=value?label:previewVersion?`Просмотр версии ${previewVersion.number}`:currentProject?.status==='stopped'?'Сайт остановлен':currentProject?.status==='failed'?'Нужен ваш шаг':siteUrl?'Сайт готов':'Ожидание идеи';
  $('address-status').classList.toggle('is-ready',!value&&!previewVersion&&currentProject?.status==='ready'&&!!siteUrl);
  $('preview-status').textContent=value?label:previewVersion?'Историческая версия · текущий вариант не изменён':currentProject?.status==='stopped'?'Сайт остановлен · файлы и история сохранены':currentProject?.status==='failed'?'Есть ошибка · проверьте сообщение в чате':siteUrl?'Сайт готов к просмотру':'Пространство для вашей следующей идеи';
  renderProgress();
}
function setPreview(deployment) {
  siteUrl = null;
  if (deployment?.url) {
    const url = new URL(deployment.url);
    if (url.protocol !== 'http:' || !['localhost','127.0.0.1'].includes(url.hostname)) throw new Error('Некорректный адрес предпросмотра.');
    siteUrl = url.href;
  }
  const stopped = currentProject?.status === 'stopped' && !previewVersion;
  $('empty-preview-heading').textContent = stopped ? 'Сайт остановлен' : 'Ваш сайт начинается с одного сообщения';
  $('empty-preview-description').textContent = stopped ? 'Файлы и переписка сохранены. Нажмите «Запустить сайт», чтобы открыть предпросмотр.' : 'Опишите, что вы задумали, в чате слева. Мы превратим вашу идею в работающий сайт.';
  if (!siteUrl && currentProject?.status === 'failed') {
    $('empty-preview-heading').textContent = currentProject.version ? 'Файлы сайта сохранены' : 'Не удалось создать сайт';
    $('empty-preview-description').textContent = currentProject.version
      ? 'Проверьте Docker и нажмите «Запустить сайт». Файлы и скачивание ZIP доступны уже сейчас.'
      : 'Проверьте сообщение в чате и повторите запрос.';
  }
  if($('preview-recovery')){
    const recoverable = !siteUrl && !!currentProject?.version && (stopped || currentProject.status==='failed');
    $('preview-recovery').hidden = !recoverable;
    $('retry-deploy').textContent = stopped ? 'Запустить сайт' : 'Повторить запуск';
    $('recover-zip').hidden = !recoverable;
    if(!siteUrl && currentProject?.status==='failed' && currentProject.error){
      $('empty-preview-description').textContent = currentProject.error;
    }
  }
  $('site-frame').hidden = !siteUrl; $('empty-preview').hidden = !!siteUrl;
  $('preview-canvas').classList.toggle('has-site', !!siteUrl);
  $('open-site').classList.toggle('disabled', !siteUrl); $('open-site').setAttribute('aria-disabled', String(!siteUrl));
  if (siteUrl) { $('open-site').href = siteUrl; }
  else { $('site-frame').removeAttribute('src'); $('open-site').removeAttribute('href'); }
  $('address').textContent = siteUrl || 'Здесь появится ваш сайт'; $('refresh').disabled = busy || !siteUrl;
  visualEditor.refresh({projectId:currentProject?.id,versionId:previewVersion?.id||currentProject?.version?.id,url:siteUrl,editable:!!user&&!previewVersion&&!projectIsLocked()});
}
function resetWorkspace() {
  if(!user||!codeEditor.changed().length)codeEditor.clear();
  visualEditor.clear();
  clearTimeout(pollTimer); clearTimeout(progressTimer); pollEpoch++; fileRequest++; renderedMessages=''; fileCache=null; filesLoadingKey=null; selectedFile='';
  $('file-content').textContent='Здесь появится код сохранённой версии сайта.'; $('file-list').replaceChildren(); $('file-name').textContent='Выберите файл'; $('file-size').textContent='';
  currentProject = null; previewVersion = null; discussionMode=false;
  if($('discussion-status'))$('discussion-status').textContent='';
  if(typeof promptDraft!=='undefined')promptDraft.open(user?.id,null);
  ['rename-dialog','delete-dialog','versions-dialog','usage-dialog','design-dialog','metadata-dialog','shared-dialog','pages-dialog','project-memory-dialog'].forEach(id => $(id)?.close());
  $('insert-dialog')?.close();
  designVersionId=null;
  selectTab('site');
  document.querySelectorAll('#messages > .message').forEach((node,index) => { if (index > 0) node.remove(); });
  $('suggestions').hidden = false; $('project-heading').textContent = 'Что создадим сегодня?';
  $('welcome-message').hidden=false;
  $('messages').scrollTop = 0;
  $('project-heading').classList.remove('project-heading-active'); $('workspace-label').textContent = 'СОЗДАТЬ С ИИ';
  $('deploy-site').hidden = true; $('download-site').hidden = true;
  setPreview(null); setBusy(false);
}
function renderAccount() {
  if(!user){
    catalogFailure=null;
    if(typeof elementAI!=='undefined')elementAI.target=null;
  }
  if(typeof promptDraft!=='undefined')promptDraft.open(user?.id,currentProject?.id);
  if(typeof pulse!=='undefined')pulse.account();
  if(typeof profileMenu!=='undefined')profileMenu.render();
  if (!user) {
    modelRequest++; modelsLoading = false;
    modelNames = []; selectedModel = '';
    $('model-note').textContent = '';
    $('project-list').replaceChildren(); const text = document.createElement('p'); text.className = 'muted';
    text.textContent = 'Ваши проекты появятся здесь после входа в аккаунт.'; $('project-list').append(text);
  }
  updateSend();
}
async function loadModels(wanted = selectedModel) {
  if (!user) return;
  const owner = user.id;
  const requestId = ++modelRequest;
  modelsLoading = true; catalogFailure=null; modelNames = []; selectedModel = '';
  $('model-note').textContent = 'Загружаем модели…';
  updateSend();
  try {
    const data = await api(`/api/models?provider=${selectedProvider}`);
    if (user?.id !== owner || requestId !== modelRequest) return;
    modelNames = data.models;
    const preferred = wanted || data.default_model;
    selectedModel = modelNames.includes(preferred) ? preferred : modelNames[0] || '';
    $('model-note').textContent = modelNames.length ? '' : 'Проверьте доступ к моделям в личном кабинете GigaChat.';
  } catch (error) {
    if (user?.id !== owner || requestId !== modelRequest) return;
    catalogFailure={kind:error.diagnostic,message:error.message};
    $('model-note').textContent = error.message;
  } finally {
    if (requestId === modelRequest) { modelsLoading = false; updateSend(); }
  }
}
async function loadProjects() {
  if (!user) return;
  const owner = user.id;
  try {
    const data = await api('/api/projects'); if (user?.id !== owner) return; $('project-list').replaceChildren();
    if (!data.projects.length) { const empty = document.createElement('p'); empty.className = 'muted'; empty.textContent = 'Пока здесь чистый лист. Создайте свой первый сайт — он сохранится автоматически.'; $('project-list').append(empty); }
    const labels = {ready:'Сайт запущен', stopped:'Остановлен', generating:'Генерация', starting:'Запуск', stopping:'Остановка', deleting:'Удаление', restoring:'Восстановление',previewing:'Открытие версии',failed:'Нужен ваш шаг',idle:'Новый проект'};
    data.projects.forEach(project => {
      const button = document.createElement('button'); button.className = 'project-item';
      button.classList.toggle('selected', project.id === currentProject?.id); button.disabled = busy;
      const title = document.createElement('strong'); title.textContent = project.name;
      const description = document.createElement('small'); description.textContent = (project.description || '').slice(0,100);
      const meta = document.createElement('small'); meta.textContent = `${providerName(project.provider)} · ${project.model} · ${new Date(project.updated_at * 1000).toLocaleDateString('ru-RU')}`;
      const status = document.createElement('span'); status.className = `project-status ${project.status}`; status.textContent = labels[project.status] || project.status;
      button.append(title,description,meta,status); button.addEventListener('click', () => loadProject(project.id)); $('project-list').append(button);
    });
    if (typeof templateGallery !== 'undefined') templateGallery.filterProjects();
    if (typeof pulse !== 'undefined') pulse.recent(data.projects);
  } catch (error) { notify(error.message); }
}
function renderProjectMessages(project) {
  const messageKey=project.id+JSON.stringify(project.messages);
  if (messageKey!==renderedMessages) {
    document.querySelectorAll('#messages > .message').forEach((node,index) => { if (index > 0) node.remove(); });
    project.messages.forEach(message => addMessage(message.content, message.role, message.kind));
    renderedMessages=messageKey;
  }
  $('suggestions').hidden=project.messages.length>0;
  $('welcome-message').hidden=project.messages.length>0;
}
function renderProject(project) {
  if(currentProject?.id!==project.id){
    discussionMode=discussionPreference(project.id);
    if($('discussion-status'))$('discussion-status').textContent='';
  }
  if(typeof promptDraft!=='undefined')promptDraft.open(user?.id,project.id);
  currentProject = project; previewVersion = null; rememberProject(project.id);
  renderProjectMessages(project);
  $('project-heading').textContent = project.name; $('project-heading').classList.add('project-heading-active');
  $('workspace-label').textContent = 'СОХРАНЁННЫЙ ПРОЕКТ';
  if (project.provider === selectedProvider && modelNames.includes(project.model)) selectedModel = project.model;
  $('deploy-site').hidden = !project.version;
  $('download-site').hidden = !project.version; $('download-site').disabled = busy || downloadBusy;
  setPreview(project.status === 'stopped' ? null : project.version?.deployment); updateProjectControls(); updateSend(); renderProgress();
  if (selectedTab==='files') loadFiles();
}
async function watchProject(id,epoch=pollEpoch) {
  if (!user || currentProject?.id!==id || epoch!==pollEpoch) return;
  try {
    const project=await api(`/api/projects/${id}`);
    if (!user || currentProject?.id!==id || epoch!==pollEpoch) return;
    renderProject(project); setBusy(false);
    if (busyStatuses.has(project.status)) { pollTimer=setTimeout(()=>watchProject(id,epoch),1500); return; }
    await loadProjects();
  } catch (error) {
    if (!user || currentProject?.id!==id || epoch!==pollEpoch) return;
    if (error.status===404) { rememberProject(null); resetWorkspace(); await loadProjects(); return; }
    $('progress-label').textContent='Восстанавливаем связь с сервером…';
    pollTimer=setTimeout(()=>watchProject(id,epoch),5000);
  }
}
async function loadProject(id) {
  if (busy) { notify('Дождитесь завершения текущей операции'); return; }
  if (visualEditor.guardDrafts()) return;
  if (typeof pulse!=='undefined' && pulse.confirmNavigation(()=>loadProject(id))) return;
  clearTimeout(pollTimer); pollEpoch++;
  $('project-drawer').close(); $('projects-toggle').setAttribute('aria-expanded','false'); setBusy(true,'Открываем проект…');
  try {
    const project=await api(`/api/projects/${id}`); renderProject(project); if(typeof promptDraft==='undefined')$('prompt').value='';
    if (busyStatuses.has(project.status)) { watchProject(id); return; }
    if (project.version && project.status!=='stopped') {
      try { renderProject(await api(`/api/projects/${id}/deploy`,{method:'POST'})); }
      catch (error) { renderProject(await api(`/api/projects/${id}`)); notify(error.message); }
    }
  } catch (error) { rememberProject(null); notify(error.message); }
  finally { setBusy(false); await loadProjects(); }
}
function showAuth() { $('project-drawer').close(); $('projects-toggle').setAttribute('aria-expanded','false'); $('auth-error').hidden = true; if (!$('auth-dialog').open) $('auth-dialog').showModal(); }
function setAuthMode(mode) {
  authMode = mode; const registration = mode === 'register';
  $('auth-title').textContent = registration ? 'Начнём с вашей идеи' : 'С возвращением';
  $('auth-description').textContent = registration ? 'Создайте аккаунт, чтобы сохранять и развивать свои сайты.' : 'Войдите, чтобы продолжить работу с вашими сайтами.';
  $('name-field').hidden = !registration; $('auth-name').required = registration;
  $('auth-password').autocomplete = registration ? 'new-password' : 'current-password';
  $('auth-submit').textContent = registration ? 'Создать аккаунт' : 'Войти в аккаунт'; $('auth-error').hidden = true;
  ['login','register'].forEach(id => { $(`${id}-tab`).classList.toggle('active', id === mode); $(`${id}-tab`).setAttribute('aria-pressed',String(id === mode)); });
}
$('login-tab').addEventListener('click', () => setAuthMode('login'));
$('register-tab').addEventListener('click', () => setAuthMode('register'));
$('close-auth').addEventListener('click', () => $('auth-dialog').close());
$('auth-form').addEventListener('submit', async event => {
  event.preventDefault(); $('auth-submit').disabled = true; $('auth-error').hidden = true;
  try {
    const data = await api(`/api/auth/${authMode}`, {method:'POST', body:JSON.stringify({email:$('auth-email').value, password:$('auth-password').value, ...(authMode === 'register' ? {name:$('auth-name').value} : {})})});
    const guestPrompt = $('prompt').value;
    user = data.user;
    if(typeof promptDraft!=='undefined')promptDraft.open(user.id,null,guestPrompt);
    $('auth-password').value = ''; $('auth-dialog').close(); renderAccount();
    await loadModels(); await loadProjects(); notify(`Добро пожаловать, ${user.name}!`);
    if (typeof templateGallery !== 'undefined' && templateGallery.resume()) return;
    const remembered = rememberedProject(); if (!$('prompt').value.trim() && remembered) await loadProject(remembered);
  } catch (error) { $('auth-error').textContent = error.message; $('auth-error').hidden = false; }
  finally { $('auth-submit').disabled = false; }
});
$('logout').addEventListener('click', async () => {
  if (!user || busy || visualEditor.guardDrafts()) return;
  try { await api('/api/auth/logout', {method:'POST'}); user = null; modelNames = []; selectedModel = ''; $('prompt').value = ''; resetWorkspace(); renderAccount(); notify('Вы вышли из аккаунта'); }
  catch (error) { notify(error.message); }
});
$('projects-toggle').addEventListener('click', async () => { $('project-drawer').showModal(); $('projects-toggle').setAttribute('aria-expanded','true'); await loadProjects(); });
$('project-drawer').addEventListener('close', () => $('projects-toggle').setAttribute('aria-expanded','false'));
$('close-drawer').addEventListener('click', () => $('project-drawer').close());
function newProject() {
  if (busy || visualEditor.guardDrafts()) return;
  if (typeof pulse!=='undefined' && pulse.confirmNavigation(newProject)) return;
  rememberProject(null); resetWorkspace(); if(typeof promptDraft==='undefined')$('prompt').value = ''; updateSend();
  $('project-drawer').close(); loadProjects(); $('prompt').focus();
}
$('new-project').addEventListener('click', newProject); $('drawer-new').addEventListener('click', newProject);
$('home-link').addEventListener('click',event=>{
  if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||(event.button!==undefined&&event.button!==0))return;
  event.preventDefault();
  if(busy){notify('Дождитесь завершения текущей операции');return;}
  newProject();
});
$('reload-models').addEventListener('click', () => {
  if (!modelsLoading && !busy && !projectIsLocked()) return loadModels();
});
$('prompt').addEventListener('input', updateSend);
$('prompt').addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); if (!$('send').disabled) $('prompt-form').requestSubmit(); } });
document.querySelectorAll('[data-prompt]').forEach(button => button.addEventListener('click', () => { if (busy) return; $('prompt').value = button.dataset.prompt; updateSend(); $('prompt').focus(); }));
for(const [id,value] of [['chat-create',false],['chat-discuss',true]]){
  $(id)?.addEventListener('click',()=>{
    if(!currentProject||busy||projectIsLocked())return;
    discussionMode=value;
    discussionPreference(currentProject.id,value);
    $('discussion-status').textContent='';
    updateSend();
  });
}

async function sendDiscussion(prompt) {
  const project=currentProject;
  if(!project)return;
  const status=$('discussion-status');
  const attachments=typeof discussionImages==='undefined'?null:discussionImages;
  if(attachments&&!attachments.canSend())return;
  status.textContent='Готовим ответ…';
  setBusy(true,'Обсуждаем проект…',false);
  try{
    const images=attachments?await attachments.encode():[];
    const result=await api('/api/projects/'+project.id+'/discuss',{
      method:'POST',
      body:JSON.stringify({prompt,provider:selectedProvider,model:selectedModel,images}),
    });
    if(currentProject?.id!==project.id)return;
    $('prompt').value='';
    attachments?.clear();
    currentProject.messages=result.messages;
    renderProjectMessages(currentProject);
    status.textContent='';
  }catch(error){
    if(currentProject?.id===project.id)status.textContent=error.message;
  }finally{
    setBusy(false);
    if(currentProject?.id===project.id)$('prompt').focus();
  }
}

$('prompt-form').addEventListener('submit', async event => {
  event.preventDefault(); const prompt = $('prompt').value.trim(); if (!prompt || busy || projectIsLocked()) return;
  if (!user) { showAuth(); return; }
  if (modelsLoading || !modelNames.includes(selectedModel)) { notify('Выберите доступную модель провайдера'); return; }
  if(discussionMode){await sendDiscussion(prompt);return;}
  if(visualEditor.guardDrafts())return;
  if(typeof elementAI!=='undefined'&&elementAI.target){await elementAI.request(prompt);return;}
  addMessage(prompt,'user'); $('suggestions').hidden = true;
  addMessage('Подготовлю новую версию сайта. Результат и переписка сохранятся в этом проекте.');
  clearTimeout(pollTimer); pollEpoch++;
  setBusy(true); const controller = new AbortController(); const timeout = setTimeout(() => controller.abort(),30000);
  try {
    const project = await api('/api/projects/generate', {method:'POST',body:JSON.stringify({prompt,project_id:currentProject?.id || null,model:selectedModel,provider:selectedProvider,background:true}),signal:controller.signal});
    $('prompt').value = '';
    if(typeof promptDraft!=='undefined')promptDraft.sync();
    renderProject(project);
    if (busyStatuses.has(project.status)) watchProject(project.id);
  } catch (error) {
    if (error.projectId && user) {
      try { renderProject(await api(`/api/projects/${error.projectId}`)); } catch (_) { addMessage(error.message,'error'); }
    } else if(!currentProject)notify(error.message || 'Не удалось создать проект. Повторите запрос.');
    else addMessage(error.name === 'AbortError' ? 'Время ожидания истекло. Задача могла продолжиться на сервере — проверьте проект в меню.' : error.message,'error');
    $('prompt').value = prompt;
  } finally { clearTimeout(timeout); setBusy(false); if (user) await loadProjects(); $('prompt').focus(); }
});
$('download-site').addEventListener('click', async () => {
  if (busy || downloadBusy || !currentProject?.version) return;
  const project = currentProject;
  downloadBusy = true; $('download-site').disabled = true; $('download-label').textContent = 'Готовим ZIP…';
  try {
    const selected = previewVersion;
    const query = selected ? `?version_id=${selected.id}` : '';
    const blob = await api(`/api/projects/${project.id}/download${query}`, {}, 'blob');
    const url = URL.createObjectURL(blob);
    try {
      const link = document.createElement('a');
      link.href = url; link.download = `vavicraft-${project.id.slice(0,8)}${selected ? '-v'+selected.number : ''}.zip`;
      document.body.appendChild(link);
      try { link.click(); } finally { link.remove(); }
    } finally { setTimeout(() => URL.revokeObjectURL(url), 1000); }
    notify('Архив передан браузеру для скачивания');
  } catch (error) { notify(error.message); }
  finally {
    downloadBusy = false; $('download-label').textContent = 'Скачать ZIP';
    $('download-site').disabled = busy || !currentProject?.version;
  }
});
function updateProjectControls() {
  const project = currentProject;
  $('workspace').classList.toggle('is-start', !project && !busy);
  if(typeof pulse!=='undefined')pulse.sync(project);
  $('project-actions').hidden = !project;
  $('jump-preview').disabled = busy || !project?.version;
  ['rename-project','delete-project','history-project'].forEach(id => $(id).disabled = busy || projectIsLocked() || !project || (id === 'history-project' && !project.version));
  $('stop-site').hidden = !project?.version || (project.status === 'stopped' && !previewVersion);
  $('stop-site').disabled = busy || projectIsLocked();
  $('deploy-site').disabled=busy||projectIsLocked();
  if($('retry-deploy')){
    $('retry-deploy').disabled=$('deploy-site').disabled;
    $('recover-zip').disabled=busy||downloadBusy;
  }
  $('usage-project').disabled=busy||!project;
  if($('project-memory-open'))$('project-memory-open').disabled=busy||!project;
  $('design-project').disabled=busy||projectIsLocked()||!project?.version||!!previewVersion;
  $('code-project').disabled=busy||projectIsLocked()||!project?.version||!!previewVersion;
  $('design-project').title=previewVersion?'Сначала сделайте эту версию текущей':'Фон, шрифт и скругления без нейросети';
  ['mode-test','page-select','page-prev','page-next'].forEach(id=>$(id).disabled=busy||projectIsLocked());
  const pageIndex=visualEditor.pages.findIndex(page=>page.path===visualEditor.page);
  $('page-prev').disabled=busy||projectIsLocked()||pageIndex<=0;
  $('page-next').disabled=busy||projectIsLocked()||pageIndex>=visualEditor.pages.length-1;
  $('mode-edit').disabled=busy||projectIsLocked()||!!previewVersion;
  $('page-design').disabled=$('design-project').disabled;
  visualEditor.syncDraftControls();
  $('deploy-site').hidden = !project?.version || (project.status === 'ready' && !!siteUrl);
  $('version-preview-note').hidden = !previewVersion;
  $('version-preview-label').textContent = previewVersion ? `Вы смотрите версию ${previewVersion.number}` : '';
  ['return-current','restore-preview'].forEach(id => $(id).disabled = busy || projectIsLocked());
  document.querySelectorAll('.version-action').forEach(button => button.disabled = busy || projectIsLocked() || button.dataset.active === 'true');
  codeEditor.syncContext();
  if(typeof projectImages!=='undefined')projectImages.sync();
  if(typeof versionTools!=='undefined')versionTools.sync();
  if(typeof workspaceTools!=='undefined')workspaceTools.sync();
  if(typeof siteTools!=='undefined')siteTools.sync();
  if(typeof projectForms!=='undefined')projectForms.sync();
  if(typeof pagesPanel!=='undefined')pagesPanel.sync();
  if(typeof blockLibrary!=='undefined')blockLibrary.sync();
  if(typeof quickInsert!=='undefined')quickInsert.sync();
}
async function refreshCurrentAfterError(id) {
  if (!user || !currentProject || currentProject.id !== id) return;
  try { renderProject(await api(`/api/projects/${id}`)); } catch (error) { if (error.status === 404) { rememberProject(null); resetWorkspace(); } }
}
async function projectAction(path,label) {
  if (!currentProject || busy || projectIsLocked() || visualEditor.guardDrafts()) return;
  const id = currentProject.id;
  setBusy(true,label);
  try { renderProject(await api(`/api/projects/${id}/${path}`,{method:'POST'})); }
  catch (error) {
    notify(error.message);
    await refreshCurrentAfterError(id);
    if(path==='deploy'&&currentProject?.id===id&&!siteUrl)$('empty-preview-description').textContent=error.message;
  }
  finally { setBusy(false); await loadProjects(); }
}
$('retry-deploy')?.addEventListener('click',()=>projectAction('deploy','Запускаем сайт…'));
$('recover-zip')?.addEventListener('click',()=>$('download-site').click());
$('deploy-site').addEventListener('click', () => projectAction('deploy','Запускаем сайт…'));
$('stop-site').addEventListener('click', () => projectAction('stop','Останавливаем сайт…'));
$('return-current').addEventListener('click', () => projectAction('deploy','Открываем текущую версию…'));
$('restore-preview').addEventListener('click', () => { if (previewVersion) return restoreVersion(previewVersion.id); });
$('rename-project').addEventListener('click', () => {
  if (!currentProject || busy || projectIsLocked()) return;
  $('project-name').value = currentProject.name; $('rename-error').hidden = true; $('rename-dialog').showModal();
});
$('cancel-rename').addEventListener('click', () => { if (!busy) $('rename-dialog').close(); });
$('rename-form').addEventListener('submit', async event => {
  event.preventDefault(); if (!currentProject || busy || projectIsLocked()) return;
  const name = $('project-name').value.trim();
  if (!name) { $('rename-error').textContent = 'Введите название проекта.'; $('rename-error').hidden = false; return; }
  setBusy(true,'Сохраняем название…'); $('save-name').disabled = true; $('cancel-rename').disabled = true;
  try {
    renderProject(await api(`/api/projects/${currentProject.id}`,{method:'PATCH',body:JSON.stringify({name})}));
    $('rename-dialog').close(); notify('Название проекта сохранено');
  } catch (error) { $('rename-error').textContent = error.message; $('rename-error').hidden = false; }
  finally { $('save-name').disabled = false; $('cancel-rename').disabled = false; setBusy(false); await loadProjects(); }
});
$('delete-project').addEventListener('click', () => {
  if (!currentProject || busy || projectIsLocked()) return;
  $('delete-project-name').textContent = `«${currentProject.name}»`; $('delete-error').hidden = true; $('delete-dialog').showModal();
});
$('cancel-delete').addEventListener('click', () => { if (!busy) $('delete-dialog').close(); });
$('confirm-delete').addEventListener('click', async () => {
  if (!currentProject || busy || projectIsLocked() || visualEditor.guardDrafts()) return;
  const id = currentProject.id;
  setBusy(true,'Удаляем проект…'); $('confirm-delete').disabled = true; $('cancel-delete').disabled = true;
  try {
    await api(`/api/projects/${id}`,{method:'DELETE',body:JSON.stringify({confirm:true})});
    rememberProject(null); resetWorkspace(); if(typeof promptDraft==='undefined')$('prompt').value = ''; notify('Проект удалён');
  } catch (error) { $('delete-error').textContent = error.message; $('delete-error').hidden = false; await refreshCurrentAfterError(id); }
  finally { $('confirm-delete').disabled = false; $('cancel-delete').disabled = false; setBusy(false); await loadProjects(); }
});
async function previewSavedVersion(version) {
  if (!currentProject || busy || projectIsLocked() || visualEditor.guardDrafts()) return;
  const id = currentProject.id; $('versions-dialog').close(); setBusy(true,'Открываем версию…');
  try {
    const result = await api(`/api/projects/${id}/versions/${version.id}/preview`,{method:'POST'});
    previewVersion = version; currentProject.status = 'ready'; setPreview(result.deployment);
    if (selectedTab==='files') loadFiles();
  } catch (error) { notify(error.message); await refreshCurrentAfterError(id); }
  finally { setBusy(false); await loadProjects(); }
}
async function restoreVersion(versionId) {
  if (!currentProject || busy || projectIsLocked()) return;
  $('versions-dialog').close(); await projectAction(`versions/${versionId}/restore`,'Возвращаем сохранённую версию…');
}
async function loadVersionHistory() {
  if (!currentProject || busy || projectIsLocked()) return;
  const id = currentProject.id;
  $('version-name-filter').value='';
  $('versions-list').replaceChildren();
  if(!$('versions-dialog').open)$('versions-dialog').showModal();
  const loading = document.createElement('p'); loading.textContent = 'Загружаем версии…'; $('versions-list').append(loading);
  try {
    const data = await api(`/api/projects/${id}/versions`);
    if (currentProject?.id !== id) return;
    $('versions-list').replaceChildren();
    if (!data.versions.length) { const empty = document.createElement('p'); empty.textContent = 'Сохранённых версий пока нет.'; $('versions-list').append(empty); }
    data.versions.forEach(version => {
      const card = document.createElement('article'); card.className = `version-card${version.is_active ? ' active' : ''}`;
      const title = document.createElement('h3'); title.textContent = `Версия ${version.number}`;
      if(version.label)title.textContent+=' · '+version.label;
      card.dataset.versionLabel=version.label||'';
      if (version.is_active) { const badge = document.createElement('span'); badge.className = 'version-badge'; badge.textContent = 'Текущая'; title.append(badge); }
      const meta = document.createElement('small'); meta.textContent = `${new Date(version.created_at*1000).toLocaleString('ru-RU')} · ${version.design!=null?'Быстрая правка · без AI':`${providerName(version.provider)} · ${version.model}`}`;
      const prompt = document.createElement('p'); prompt.textContent = version.prompt;
      const actions = document.createElement('div'); actions.className = 'dialog-actions';
      const preview = document.createElement('button'); preview.className = 'button version-action'; preview.textContent = 'Смотреть'; preview.addEventListener('click', () => previewSavedVersion(version));
      const restore = document.createElement('button'); restore.className = 'button version-action'; restore.textContent = 'Сделать текущей'; restore.disabled = version.is_active; restore.dataset.active = String(version.is_active); restore.addEventListener('click', () => restoreVersion(version.id));
      const compare=document.createElement('button');compare.className='button version-action';compare.textContent='Сравнить с текущей';compare.disabled=version.is_active;compare.dataset.active=String(version.is_active);compare.addEventListener('click',()=>versionTools.compare(version));
      const label=document.createElement('button');label.type='button';label.className='button version-action';label.textContent='Имя версии';
      label.addEventListener('click',()=>versionTools.openLabel(version,title,card));
      actions.append(preview,restore,compare,label);
      if(!version.is_active){
        const remove=document.createElement('button');
        remove.type='button';remove.className='button version-action';remove.textContent='Удалить';
        remove.addEventListener('click',()=>versionTools.openDelete(version));
        actions.append(remove);
      }
      card.append(title,meta,prompt,actions); $('versions-list').append(card);
    });
    if(typeof versionTools!=='undefined')versionTools.filterHistory();
  } catch (error) { $('versions-list').replaceChildren(); const text = document.createElement('p'); text.textContent = error.message; $('versions-list').append(text); }
}
$('history-project').addEventListener('click',loadVersionHistory);
$('close-versions').addEventListener('click', () => $('versions-dialog').close());
['rename-dialog','delete-dialog','versions-dialog','design-dialog'].forEach(id => $(id).addEventListener('cancel',event => { if (busy) event.preventDefault(); }));
function fillDesign(options={}) {
  $('design-background-enabled').checked=!!options.background;
  $('design-background').value=options.background||'#e2f3ea';
  $('design-font').value=options.font||'';
}
$('design-project').addEventListener('click',()=>{
  if (!currentProject?.version||busy||projectIsLocked()||previewVersion) return;
  designVersionId=currentProject.version.id;
  designPage=visualEditor.page;
  $('design-title').textContent=`Дизайн · ${designPage}`;
  const design=currentProject.version.design||{};
  fillDesign(designPage==='index.html'?design:design._pages?.[designPage]||{});
  $('design-error').hidden=true; $('design-dialog').showModal();
});
$('close-design').addEventListener('click',()=>{if(!busy) $('design-dialog').close();});
$('reset-design').addEventListener('click',()=>{if(!busy) fillDesign();});
['mint','cream','white'].forEach((name,index)=>$(`design-${name}`).addEventListener('click',()=>{
  if(busy) return;
  $('design-background').value=['#e2f3ea','#faf3e5','#ffffff'][index]; $('design-background-enabled').checked=true;
}));
$('design-background').addEventListener('input',()=>{$('design-background-enabled').checked=true;});
$('design-form').addEventListener('submit',async event=>{
  event.preventDefault();
  if(!currentProject?.version||busy||projectIsLocked()||previewVersion) return;
  if(visualEditor.hasDrafts()){
    $('design-error').textContent='Сохраните или отбросьте пробные правки страницы.';
    $('design-error').hidden=false;
    return;
  }
  const id=currentProject.id;
  const options={base_version_id:designVersionId,page:designPage,background:$('design-background-enabled').checked?$('design-background').value:null,font:$('design-font').value||null};
  $('design-error').hidden=true; setBusy(true,'Применяем дизайн…');
  ['save-design','reset-design','close-design'].forEach(name=>$(name).disabled=true);
  try {
    const project=await api(`/api/projects/${id}/design`,{method:'POST',body:JSON.stringify(options)});
    renderProject(project); $('design-dialog').close(); notify('Дизайн сохранён без расхода API-токенов');
  } catch(error) {
    $('design-error').textContent=error.message; $('design-error').hidden=false; await refreshCurrentAfterError(id);
  } finally {
    ['save-design','reset-design','close-design'].forEach(name=>$(name).disabled=false);
    setBusy(false); await loadProjects();
  }
});
function tokenNumber(value) { return typeof value==='number'?value.toLocaleString('ru-RU'):'—'; }
function renderGenerationRecovery() {
  const panel=$('generation-recovery');
  if(!panel)return;
  const job=currentProject?.job;
  const failedJob=job && currentProject.status==='failed' && currentProject.error===job.error &&
    ['failed','interrupted'].includes(job.status) && job.diagnostic!=='preview' && !job.version_id;
  const failure=catalogFailure;
  panel.hidden=!failure&&!failedJob;
  if(panel.hidden)return;
  const legacyFailure=!failure&&!!job?.provider&&job.provider!==selectedProvider;
  const kind=failure?.kind||job?.diagnostic;
  if(legacyFailure){
    $('generation-recovery-title').textContent='Предыдущий запрос не завершён';
    $('generation-recovery-message').textContent='Верните запрос в поле, чтобы отправить его через GigaChat.';
  }else{
    $('generation-recovery-title').textContent=providerName(selectedProvider)+' · '+
      (Object.hasOwn(generationDiagnostics,kind)?generationDiagnostics[kind]:'Не удалось завершить запрос');
    $('generation-recovery-message').textContent=failure?failure.message:job.error;
  }
  $('recover-models').hidden=legacyFailure||(!failure&&!['connection','timeout','unavailable','model','configuration','authorization'].includes(kind));
  $('recover-models').disabled=busy||modelsLoading;
  $('recover-prompt').hidden=!failedJob||!job.prompt;
  $('recover-prompt').disabled=busy||!!$('prompt').value.trim();
}

$('recover-models')?.addEventListener('click',()=>loadModels());
$('recover-prompt')?.addEventListener('click',()=>{
  const job=currentProject?.job;
  if(busy||!job||$('prompt').value.trim())return;
  $('prompt').value=job.prompt;
  updateSend();
  $('prompt').focus();
});

function renderProgress() {
  renderGenerationRecovery();
  clearTimeout(progressTimer);
  const job=currentProject?.job;
  const active=job && ['queued','running'].includes(job.status);
  $('generation-progress').hidden=!active;
  if (!active) return;
  const label=progressLabels[job.stage]||'Обрабатываем задание';
  $('progress-label').textContent=label;
  const seconds=Math.max(0,Math.floor(Date.now()/1000-(job.started_at||job.created_at)));
  $('progress-time').textContent=`${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`;
  const stages=['queued','validating','generating','saving','deploying'];
  document.querySelectorAll('#progress-steps li').forEach(node=>{ const n=stages.indexOf(node.dataset.stage),current=stages.indexOf(job.stage); node.classList.toggle('current',n===current); node.classList.toggle('done',n<current); });
  $('address-status').textContent=label; $('preview-status').textContent=label;
  $('address-status').classList.remove('is-ready');
  if (!siteUrl) { $('empty-preview-heading').textContent='Создаём ваш сайт'; $('empty-preview-description').textContent='Результат сохранится в этом проекте. За ходом работы можно следить выше.'; }
  progressTimer=setTimeout(renderProgress,1000);
}
function selectTab(tab, location=null) {
  if (tab==='files' && visualEditor.guardDrafts()) return;
  if(typeof pulse!=='undefined')pulse.focusCode(false);
  selectedTab=tab;
  $('site-tab').hidden=tab==='site';
  $('preview-canvas').hidden=tab!=='site'; $('files-panel').hidden=tab!=='files';
  $('page-toolbar').hidden=tab!=='site'||!currentProject?.version;
  if(typeof quickInsert!=='undefined')quickInsert.sync();
  if(tab==='files') {
    $('element-panel').hidden=true;
    if(typeof siteTools!=='undefined')siteTools.closeOutline();
  }
  ['site','files'].forEach(id=>{ $(`${id}-tab`).classList.toggle('active',id===tab); $(`${id}-tab`).setAttribute('aria-pressed',String(id===tab)); });
  if (tab==='files') {
    selectedFile=location?.file || visualEditor.page;
    selectedLine=location?.line || null;
    $('loading-preview').hidden=true;
    loadFiles();
  }
}
$('jump-preview').addEventListener('click', () => {
  selectTab('site');
  $('page-more-trigger').focus({preventScroll: true});
  $('preview-canvas').closest('.preview-panel').scrollIntoView({block:'start'});
});
$('jump-chat').addEventListener('click', () => {
  $('assistant-title').focus({preventScroll: true});
  $('workspace').scrollIntoView({block:'start'});
});
$('site-tab').addEventListener('click',()=>selectTab('site'));
$('files-tab').addEventListener('click',()=>selectTab('files'));
async function loadFiles() {
  const project=currentProject, versionId=previewVersion?.id||project?.version?.id;
  if (!user || !project || !versionId) { $('file-content').textContent='В этой версии пока нет файлов.'; $('file-list').replaceChildren(); return; }
  const key=`${project.id}:${versionId}`;
  if (fileCache?.key===key) {
    // Returning to a cached version must also invalidate an in-flight other version.
    fileRequest++; filesLoadingKey=null; renderFiles(fileCache.files); return;
  }
  if (filesLoadingKey===key) return;
  const owner=user.id,request=++fileRequest; filesLoadingKey=key;
  $('file-content').textContent='Загружаем файлы…'; $('file-list').replaceChildren();
  try {
    const data=await api(`/api/projects/${project.id}/files?version_id=${versionId}`);
    if (request!==fileRequest || user?.id!==owner || currentProject?.id!==project.id || (previewVersion?.id||currentProject?.version?.id)!==versionId) return;
    fileCache={key,files:data.files}; renderFiles(data.files);
  } catch (error) { if(request===fileRequest) $('file-content').textContent=error.message; }
  finally { if(request===fileRequest) filesLoadingKey=null; }
}
function renderFiles(files) {
  $('file-list').replaceChildren();
  const names=Object.keys(files).sort();
  if (!names.includes(selectedFile)) selectedFile=names.includes('index.html')?'index.html':names[0];
  names.forEach(name=>{ const button=document.createElement('button'); button.textContent=name; button.classList.toggle('active',name===selectedFile); button.addEventListener('click',()=>{selectedFile=name;selectedLine=null;renderFiles(files);}); $('file-list').append(button); });
  const text=files[selectedFile]||'';
  const content=$('file-content');
  $('file-name').textContent=selectedFile||'Нет файлов';
  if (selectedLine && text) {
    const lines = text.split('\n');
    const mark = document.createElement('mark');
    const index = Math.min(selectedLine-1, lines.length-1);
    mark.textContent = lines[index];
    mark.tabIndex = -1;
    content.replaceChildren(lines.slice(0,index).join('\n')+(index?'\n':''),mark,index+1<lines.length?'\n'+lines.slice(index+1).join('\n'):'');
    mark.focus({preventScroll:true});
    mark.scrollIntoView({block:'center',inline:'nearest'});
  } else content.textContent=text;
  $('file-size').textContent=`${new TextEncoder().encode(text).length.toLocaleString('ru-RU')} байт`;
}
$('usage-project').addEventListener('click',async()=>{
  if (!currentProject || busy) return;
  const id=currentProject.id;
  $('usage-dialog').showModal(); $('usage-summary').textContent='Загружаем статистику…'; $('usage-models').replaceChildren(); $('usage-requests').replaceChildren(); $('usage-disclaimer').textContent='';
  try {
    const data=await api(`/api/projects/${id}/usage`);
    if (currentProject?.id!==id) return;
    $('usage-summary').textContent=`Учтено токенов: ${tokenNumber(data.summary.total_tokens)} · Запросов в журнале: ${data.summary.requests}`;
    $('usage-disclaimer').textContent=`Запросов с неизвестным расходом: ${data.summary.unknown_requests}. Старых версий без учёта: ${data.legacy_versions}. Показаны последние 100 запросов; итог включает весь журнал.`;
    data.by_model.forEach(model=>{const row=document.createElement('div'); row.className='usage-model'; row.textContent=`${providerName(model.provider)} · ${model.model}: ${tokenNumber(model.total_tokens)} учтённых токенов`; $('usage-models').append(row);});
    data.requests.forEach(request=>{
      const row=document.createElement('article');row.className='usage-request';
      const title=document.createElement('strong');title.textContent=`${request.kind==='discussion'?'Обсуждение · ':request.kind==='element'?'Правка элемента · ':''}${providerName(request.provider)} · ${request.actual_model||request.model}`;
      const details=document.createElement('p');details.textContent=`Вход: ${tokenNumber(request.input_tokens)} · Выход: ${tokenNumber(request.output_tokens)} · Всего: ${tokenNumber(request.total_tokens)}`;
      const meta=document.createElement('small');meta.textContent=`${new Date(request.created_at*1000).toLocaleString('ru-RU')} · ${request.status==='ready'&&request.kind==='discussion'?'Ответ готов':request.kind==='element'&&request.status==='ready'?'Предложение готово':progressLabels[request.status]||request.status} · ${request.usage_state==='demo'?'демо':request.usage_state==='reported'?'данные API':request.usage_state==='not_sent'?'не отправлен':'расход неизвестен'}`;
      const prompt=document.createElement('p');prompt.textContent=request.prompt.slice(0,200);
      row.append(title,details,meta,prompt);$('usage-requests').append(row);
    });
  } catch(error) { $('usage-summary').textContent=error.message; }
});
$('close-usage').addEventListener('click',()=>$('usage-dialog').close());
$('refresh').addEventListener('click', () => { if (siteUrl && visualEditor.context && !visualEditor.guardDrafts()) { visualEditor.refresh(visualEditor.context,true); notify('Предпросмотр обновлён'); } });
async function initialize() {
  renderAccount();
  try {
    const data = await api('/api/auth/me'); user = data.user; renderAccount(); await loadModels(); await loadProjects();
    const remembered = rememberedProject(); if (remembered) await loadProject(remembered);
  } catch (error) { if (error.status !== 401) notify('Сервис недоступен. Проверьте запуск backend.'); }
}
if (typeof pulse !== 'undefined') pulse.init();
if (typeof elementAI !== 'undefined') elementAI.init();
if (typeof projectMemory !== 'undefined') projectMemory.init();
if (typeof discussionImages !== 'undefined') discussionImages.init();
if (typeof templateGallery !== 'undefined') templateGallery.init();
if (typeof editorHelp !== 'undefined') editorHelp.init();
visualEditor.init();
if(typeof elementQuickTools!=='undefined')elementQuickTools.init();
codeEditor.init();
if(typeof projectImages!=='undefined')projectImages.init();
if(typeof versionTools!=='undefined')versionTools.init();
if(typeof workspaceTools!=='undefined')workspaceTools.init();
if(typeof siteTools!=='undefined')siteTools.init();
if(typeof projectForms!=='undefined')projectForms.init();
if(typeof pagesPanel!=='undefined')pagesPanel.init();
if(typeof blockLibrary!=='undefined')blockLibrary.init();
if(typeof profileMenu!=='undefined')profileMenu.init();
if(typeof quickInsert!=='undefined')quickInsert.init();
['rename-project','usage-project','delete-project'].forEach(id=>$(id).addEventListener('click',()=>{$('project-more').open=false;}));
['download-site','stop-site'].forEach(id=>$(id).addEventListener('click',()=>{$('preview-more').open=false;}));
const actionMenus = ['project-more','preview-more','page-more','group-position'];
for (const id of ['page-design','page-properties','manage-pages']) {
  $(id)?.addEventListener('click',()=>{
    const menu = $('page-more');
    if (menu?.open) {
      $('page-more-trigger').focus();
      menu.open = false;
    }
  },{capture:true});
}
document.addEventListener('click',event=>{
  for (const id of actionMenus) if ($(id)?.open && !$(id).contains(event.target)) $(id).open=false;
});
document.addEventListener('keydown',event=>{
  if (event.key!=='Escape') return;
  for (const id of actionMenus) {
    const menu = $(id);
    if (menu?.open) {
      menu.open = false;
      if (id==='page-more') $('page-more-trigger').focus();
      if (id==='group-position') menu.querySelector('summary').focus();
    }
  }
});
// A modal backdrop is retargeted to the dialog. Only dismiss a click that both
// started and ended outside its visible rectangle, never a drag from its fields.
['project-drawer','auth-dialog','rename-dialog','delete-dialog','versions-dialog','design-dialog','usage-dialog','images-dialog','metadata-dialog','help-dialog','insert-dialog','template-dialog','commands-dialog','width-dialog'].forEach(id=>{
  const dialog=$(id);let startedOnBackdrop=false;
  const outside=event=>{const rect=dialog.getBoundingClientRect();return event.clientX<rect.left||event.clientX>rect.right||event.clientY<rect.top||event.clientY>rect.bottom;};
  dialog.addEventListener('pointerdown',event=>{startedOnBackdrop=event.button===0&&event.target===dialog&&outside(event);});
  dialog.addEventListener('pointercancel',()=>{startedOnBackdrop=false;});
  dialog.addEventListener('close',()=>{startedOnBackdrop=false;});
  dialog.addEventListener('click',event=>{
    const dismiss=startedOnBackdrop;startedOnBackdrop=false;
    if(!dismiss||!dialog.open||busy||event.target!==dialog||!outside(event))return;
    event.preventDefault();event.stopPropagation();dialog.close();
    if(id==='project-drawer')$('projects-toggle').setAttribute('aria-expanded','false');
  });
});
if(typeof promptDraft!=='undefined')window.addEventListener('beforeunload',event=>{
  if(promptDraft.record?.state && $('prompt').value){
    event.preventDefault();
    event.returnValue='';
  }
});
const appReady=initialize();
