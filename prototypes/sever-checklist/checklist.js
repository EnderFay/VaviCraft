(() => {
  const key = 'sever-checklist';
  const limit = 100;
  const insideStudio = document.documentElement.dataset.vavicraftPreviewStorage === key;
  const form = document.getElementById('add-item');
  const input = document.getElementById('item-text');
  const add = form.querySelector('button');
  const list = document.getElementById('items');
  const progress = document.getElementById('progress');
  const remaining = document.getElementById('remaining');
  const status = document.getElementById('storage-status');
  const plural = new Intl.PluralRules('ru');
  const words = {one:'пункт', few:'пункта', many:'пунктов', other:'пункта'};
  const pending = new Map();
  let requestId = 0, saveId = 0;
  let items = [
    'Проверить время поезда до Сортавалы',
    'Скачать карту маршрута',
    'Упаковать дождевик и тёплую одежду',
    'Положить зарядку и пауэрбанк',
  ].map((text,index) => ({id:'starter-'+index,text,done:false}));

  document.addEventListener('vavicraft-storage-result', event => {
    const request = pending.get(event.detail?.id);
    if (request) request(event.detail);
  });

  async function storage(action, value) {
    if (!insideStudio) {
      try {
        if (action === 'read') return {ok:true,value:localStorage.getItem(key)};
        localStorage.setItem(key,value);
        return {ok:true};
      } catch {
        return {ok:false};
      }
    }
    return new Promise(resolve => {
      const id = ++requestId;
      const finish = result => {
        clearTimeout(timeout);
        pending.delete(id);
        resolve(result);
      };
      const timeout = setTimeout(()=>finish({ok:false}),3000);
      pending.set(id,finish);
      document.dispatchEvent(new CustomEvent('vavicraft-storage-request',{detail:{id,action,value}}));
    });
  }

  function readItems(raw) {
    try {
      const data = JSON.parse(raw);
      if (Array.isArray(data) && data.length <= limit && data.every(item => item &&
        typeof item.id === 'string' && typeof item.text === 'string' && item.text.length <= 100 &&
        item.text.trim() && typeof item.done === 'boolean') &&
        new Set(data.map(item=>item.id)).size === data.length) return data;
    } catch {}
    return null;
  }

  async function save() {
    const id = ++saveId;
    status.textContent = 'Сохраняем список…';
    const result = await storage('write',JSON.stringify(items));
    if (id !== saveId) return;
    status.textContent = result.ok ? 'Сохранено в этом браузере.' :
      result.state === 'conflict' ? 'Список изменился в другой вкладке. Последние правки здесь ещё не сохранены.' :
        'Список открыт, но браузер не смог сохранить правки.';
  }

  function render(focusId, focusControl) {
    const completed = items.filter(item=>item.done).length;
    const left = items.length-completed;
    remaining.textContent = `Осталось ${left} ${words[plural.select(left)]}`;
    progress.max = items.length || 1;
    progress.value = completed;
    progress.setAttribute('aria-valuetext',`Готово ${completed} из ${items.length}`);
    document.getElementById('empty').hidden = !!items.length;
    add.disabled = items.length >= limit;
    const rows = document.createDocumentFragment();
    let focusTarget;
    for (const item of items) {
      const row = document.createElement('li');
      const label = document.createElement('label');
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.checked = item.done;
      const title = document.createElement('span');
      title.textContent = item.text;
      label.append(box,title);
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'remove';
      remove.textContent = 'Удалить';
      remove.setAttribute('aria-label','Удалить пункт «'+item.text+'»');
      box.addEventListener('change',()=>{
        item.done = box.checked;
        render(item.id,'checkbox');
        save();
      });
      remove.addEventListener('click',()=>{
        const index = items.indexOf(item);
        items.splice(index,1);
        render((items[index]||items[index-1])?.id,'remove');
        save();
      });
      if (item.id === focusId) focusTarget = focusControl === 'checkbox' ? box : remove;
      row.append(label,remove);
      rows.append(row);
    }
    list.replaceChildren(rows);
    if (focusControl) (focusTarget||input).focus();
  }

  form.addEventListener('submit',event=>{
    event.preventDefault();
    const text = input.value.trim();
    if (!text || items.length >= limit) return;
    const id = Array.from(crypto.getRandomValues(new Uint32Array(2)), part=>part.toString(36)).join('-');
    items.push({id,text,done:false});
    input.value = '';
    input.focus();
    render();
    save();
  });

  storage('read').then(result=>{
    const restored = result.ok ? readItems(result.value) : null;
    if (restored) items = restored;
    status.textContent = result.ok ? 'Список хранится в этом браузере.' :
      'Хранилище браузера недоступно. Правки могут пропасть после перезагрузки.';
    input.disabled = false;
    render();
  });
})();
