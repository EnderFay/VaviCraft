// Pulse is a view layer. Project data, draft protection and versioning stay in the existing editors.
const pulse = {
  tabs: [],
  fileKey: '',
  colorKey: null,
  project: null,
  init() {
    this.workspace = $('workspace');
    this.wave();
    this.initStudio();
    $('signup').onclick = () => { setAuthMode('register'); showAuth(); };
    $('recent-all').onclick = () => $('projects-toggle').click();
    $('toggle-chat').setAttribute('aria-controls','chat-panel');
    $('toggle-chat').onclick = () => this.fold(!this.workspace.classList.contains('chat-folded'));
    $('jump-chat').addEventListener('click', () => this.fold(false),true);
    $('jump-preview').addEventListener('click', () => {if(innerWidth<=820)this.fold(true);},true);
    $('focus-site').onclick = () => this.expand(!this.workspace.classList.contains('site-wide'));
    $('split-code').onclick = () => this.focusCode(!this.workspace.classList.contains('code-focused'));
    $('reference').onclick = () => this.reference();
    $('brief').onclick = () => $('brief-file').click();
    $('brief-file').onchange = () => this.readBrief();
    document.addEventListener('keydown', event => {
      if(event.key==='Escape'&&!document.querySelector('dialog[open]'))this.expand(false);
    });
    const grid=$('template-grid');
    for(const [suffix,step] of [['prev',-1],['next',1]]){
      $('gallery-'+suffix).onclick = () => {
        const first=grid.firstElementChild;
        if(!first)return;
        const delta=first.offsetWidth+parseFloat(getComputedStyle(grid).columnGap);
        grid.scrollBy({left:step*delta*(getComputedStyle(grid).direction==='rtl'?-1:1),
          behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
      };
      $('template-'+suffix).onclick = () => {
        const {selected,templates,saving}=templateGallery;
        if(!saving&&selected&&templates.length){
          const index=(templates.indexOf(selected)+step+templates.length)%templates.length;
          const phone=$('template-frame').classList.contains('phone');
          templateGallery.open(templates[index]);
          templateGallery.setPhone(phone);
        }
      };
    }
    new ResizeObserver(()=>this.gallery()).observe(grid);
    grid.onscroll=()=>this.gallery();
    this.fold(false);
  },
  initStudio(){
    // Reuse the same controls across the landing page and the compact editor.
    const compact=matchMedia('(max-width: 700px)');
    const placeSite=()=>{
      const slot=$(compact.matches?'mobile-open-slot':'open-slot');
      slot.append($('deploy-site'),$('open-site'));
    };
    compact.addEventListener('change',placeSite);
    placeSite();
    const updateDevice=()=>{
      const current=document.querySelector('.device-switch .active')||$('desktop');
      $('device-icon').replaceChildren(current.querySelector('svg').cloneNode(true));
      $('device-label').textContent=$('canvas-width').textContent;
    };
    new MutationObserver(updateDevice).observe($('canvas-width'),{childList:true});
    updateDevice();
    const menus=[...document.querySelectorAll('details.action-menu')];
    const closeOthers=except=>{
      for(const menu of menus)if(menu!==except&&menu.open)menu.open=false;
    };
    for(const menu of menus){
      menu.addEventListener('toggle',()=>{
        if(!menu.open)return;
        closeOthers(menu);
        if(menu.id==='new-file-menu')$('code-new-name').focus();
      });
    }
    document.addEventListener('click',event=>{
      const menu=event.target.closest?.('details.action-menu');
      closeOthers(menu);
      if(!menu?.open||!event.target.closest('button,a')||menu.id==='new-file-menu'||menu.id==='model-menu')return;
      menu.open=false;
      menu.querySelector('summary').focus({preventScroll:true});
    },true);
    document.addEventListener('keydown',event=>{
      if(event.key!=='Escape')return;
      const menu=menus.find(item=>item.open);
      if(!menu)return;
      event.stopImmediatePropagation();
      menu.open=false;
      menu.querySelector('summary').focus({preventScroll:true});
    },true);
    window.addEventListener('blur',()=>{if(document.activeElement===$('site-frame'))closeOthers();});
    $('page-select').addEventListener('change',()=>{$('page-more').open=false;$('page-more-trigger').focus();});
  },
  studioNav(home,project){
    const settings=$('studio-settings');
    if(home&&settings.childElementCount){
      $('projects-toggle').before($('commands-open'));
      $('signup').before($('theme-toggle'));
    }else if(!home&&!settings.childElementCount){
      settings.append($('commands-open'),$('theme-toggle'));
    }
    $('studio-name').textContent=project?.name||'Мои проекты';
    $('projects-toggle').title=home?'Мои проекты':$('studio-name').textContent+' · Мои проекты';
    if(home)$('preview-more').open=false;
  },
  wave(){
    const container=$('pulse-wave'), reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
    const anchors=[[-50,95,2.7,8],[190,615,-5,27],[260,54,8,23],[574,335,3,17],
      [995,520,-3,28],[1140,250,3,33],[1360,-115,7,30],[1500,160,2,16]];
    const strandCount=66;
    const lines=Array.from({length:strandCount},(_,line)=>{
      const [start,a,b,c,d,e,f,g]=anchors.map(([x,y,spacing])=>x+' '+(y+line*spacing).toFixed(2));
      return `<path d="M${start} C${a},${b},${c} S${d},${e} S${f},${g}" opacity="${.16+line*.005}"/>`;
    });
    container.innerHTML=`<svg viewBox="0 0 1440 600" preserveAspectRatio="none"><defs><linearGradient id="wave"><stop stop-color="#7e6aff"/><stop offset=".35" stop-color="#675aff" stop-opacity="0"/><stop offset=".62" stop-color="#5270de" stop-opacity="0"/><stop offset="1" stop-color="#6387ff"/></linearGradient></defs><g stroke="url(#wave)" fill="none" stroke-width=".85">${lines.join('')}</g></svg>`;

    if(typeof Worker==='undefined'||!HTMLCanvasElement.prototype.transferControlToOffscreen)return;
    const staticWave=container.firstElementChild;
    let visible=false, scrolling=false, scrollTimer, worker, canvas, ready=false, unavailable=false;
    const fallback=()=>{
      unavailable=true;
      worker?.terminate();
      worker=null;
      canvas?.remove();
      staticWave.removeAttribute('hidden');
    };

    const sync=()=>{
      const reduced=reducedMotion.matches;
      const active=visible&&!reduced&&!document.hidden;
      if(!worker&&active&&!unavailable){
        try {
          canvas=document.createElement('canvas');
          canvas.hidden=true;
          container.append(canvas);
          const surface=canvas.transferControlToOffscreen();
          worker=new Worker('/app/wave-renderer.js?v=2');
          worker.addEventListener('error',fallback);
          worker.addEventListener('message',({data})=>{
            if(data==='ready'){
              ready=true;
              sync();
            }else if(data==='unavailable')fallback();
          });
          worker.postMessage({surface,anchors,strandCount},[surface]);
        }catch{
          fallback();
        }
      }
      if(!worker)return;
      staticWave.toggleAttribute('hidden',ready&&!reduced);
      canvas.hidden=!ready||reduced;
      const {clientWidth,clientHeight}=container;
      const maxWidth=scrolling?900:1536, maxHeight=scrolling?384:640;
      const scale=Math.min(devicePixelRatio||1,maxWidth/clientWidth,maxHeight/clientHeight);
      worker.postMessage({
        active, fps:scrolling?16:30,
        width:Math.round(clientWidth*scale)||0,
        height:Math.round(clientHeight*scale)||0,
      });
    };
    reducedMotion.addEventListener('change',sync);
    document.addEventListener('visibilitychange',sync);
    new ResizeObserver(sync).observe(container);
    new IntersectionObserver(([entry])=>{
      visible=entry.isIntersecting;
      sync();
    }).observe(container);
    window.addEventListener('scroll',()=>{
      if(!visible)return;
      if(!scrolling){
        scrolling=true;
        container.classList.add('is-scrolling');
        sync();
      }
      clearTimeout(scrollTimer);
      scrollTimer=setTimeout(()=>{
        scrolling=false;
        container.classList.remove('is-scrolling');
        sync();
      },180);
    },{passive:true});
  },
  account(){
    $('signup').hidden=!!user;
    document.body.classList.toggle('guest',!user);
    if(!user)this.recent([]);
  },
  recent(projects){
    $('recent').hidden=!projects.length;
    const items=[...projects].sort((a,b)=>b.updated_at-a.updated_at).slice(0,4);
    $('recent-list').replaceChildren(...items.map(project=>{
      const button=document.createElement('button');
      button.type='button';
      button.className='recent-project';
      const name=document.createElement('strong');
      name.textContent=project.name;
      const date=document.createElement('span');
      date.textContent=new Date(project.updated_at*1000).toLocaleDateString('ru-RU',{day:'numeric',month:'short'});
      button.append(name,date);
      button.onclick=()=>loadProject(project.id);
      return button;
    }));
  },
  gallery(){
    const grid=$('template-grid');
    const end=grid.scrollWidth-grid.clientWidth;
    $('gallery-prev').disabled=Math.abs(grid.scrollLeft)<2;
    $('gallery-next').disabled=Math.abs(grid.scrollLeft)>=end-2;
  },
  sync(project){
    const home=this.workspace.classList.contains('is-start');
    this.studioNav(home,project);
    $('toggle-chat').hidden=home;
    $('brief').disabled=$('prompt').disabled;
    if(typeof elementAI==='undefined')$('prompt').placeholder=project?'Что изменить в проекте?':'Опишите сайт, который хотите создать…';
    if(home||this.project!==project?.id){
      this.fold(!home&&!!siteUrl&&innerWidth<=820);
      this.expand(false);
      this.project=project?.id;
    }
  },
  fold(value){
    if(value)$('model-menu').open=false;
    this.workspace.classList.toggle('chat-folded',value);
    const button=$('toggle-chat');
    button.setAttribute('aria-expanded',String(!value));
    button.title=value?'Показать чат':'Свернуть чат';
    button.setAttribute('aria-label',button.title);
  },
  expand(value){
    this.workspace.classList.toggle('site-wide',value);
    const button=$('focus-site');
    button.title=value?'Вернуть панели (Esc)':'Развернуть предпросмотр';
    button.setAttribute('aria-label',button.title);
    button.setAttribute('aria-pressed',String(value));
  },
  async readBrief(){
    const input=$('brief-file'),file=input.files[0],project=currentProject,owner=user;
    input.value='';
    if(!file)return;
    const prompt=$('prompt');
    if(!/\.(txt|md)$/i.test(file.name)||file.size>prompt.maxLength*4){
      notify('Выберите текстовый файл .txt или .md до 12 000 символов.');return;
    }
    try{
      const text=(await file.text()).trim();
      if(owner!==user||project!==currentProject||prompt.disabled)return;
      const next=[prompt.value.trim(),text].filter(Boolean).join('\n\n');
      if(!text||text.includes('\0')||next.length>prompt.maxLength){
        notify('Проверьте текст. Запрос должен содержать от 1 до 12 000 символов.');return;
      }
      prompt.value=next;
      updateSend();prompt.focus();
      notify('Текст добавлен в запрос. Проверьте его перед отправкой.');
    }catch{notify('Не удалось прочитать файл.');}
  },
  syncComposer(){
    const menu=$('model-menu'), list=$('model-list');
    const locked=!user||busy||projectIsLocked();
    const provider=providerName(selectedProvider);
    menu.hidden=!user;
    if(!user)menu.open=false;
    $('model-label').textContent=modelsLoading ? 'Загрузка моделей…'
      : `${provider} · ${selectedModel||'Выбрать модель'}`;
    if(this.modelCatalog!==modelNames){
      this.modelCatalog=modelNames;
      list.replaceChildren(...modelNames.map(name=>{
        const button=document.createElement('button');
        button.type='button';
        button.textContent=name;
        button.onclick=()=>{
          selectedModel=name;
          updateSend();
          menu.open=false;
          menu.querySelector('summary').focus({preventScroll:true});
        };
        return button;
      }));
      list.scrollTop=0;
    }
    for(const button of list.children){
      button.disabled=locked||modelsLoading;
      button.setAttribute('aria-pressed',String(button.textContent===selectedModel));
    }
    $('reload-models').disabled=locked||modelsLoading;
    const row=$('prompt-images');
    for(const chip of [...row.children]){
      if(chip.dataset.project!==currentProject?.id||!$('prompt').value.includes(chip.dataset.path))chip.remove();
    }
    row.hidden=!row.childElementCount;
  },
  mentionImage(path,src){
    const prompt=$('prompt'),row=$('prompt-images');
    if(prompt.disabled||previewVersion||!currentProject?.version)return;
    const phrase='Используй изображение «'+path+'». ';
    if(!prompt.value.includes(path)&&prompt.value.length+phrase.length>prompt.maxLength){
      projectImages.error('Сократите запрос перед вставкой пути.');return;
    }
    if(!prompt.value.includes(path))prompt.value=phrase+prompt.value;
    if(![...row.children].some(node=>node.dataset.path===path)){
      const chip=document.createElement('button'),thumb=document.createElement('img');
      chip.type='button';chip.dataset.project=currentProject.id;chip.dataset.path=path;
      chip.title='Убрать из запроса '+path;chip.setAttribute('aria-label',chip.title);
      thumb.alt='';thumb.src=src;chip.append(thumb,'×');
      chip.onclick=()=>{
        if(prompt.disabled)return;
        prompt.value=prompt.value.replace(prompt.value.includes(phrase)?phrase:path,'');
        chip.remove();updateSend();prompt.focus();
      };
      row.append(chip);
    }
    $('images-dialog').close();
    this.expand(false);this.fold(false);
    updateSend();prompt.focus();
    notify('В запрос добавлен путь к файлу. Сама картинка модели не отправляется.');
  },
  reference(){
    const el=visualEditor.selection,prompt=$('prompt');
    if(!el||prompt.disabled)return;
    if(typeof elementAI==='undefined'){
      notify('Не удалось открыть правку элемента. Обновите страницу.');
      return;
    }
    elementAI.select(el);
  },
  view(mode){
    const show=()=>{
      if(selectedTab!=='site')selectTab('site');
      if(visualEditor.mode!==mode)visualEditor.setMode(mode);
    };
    if(this.workspace.classList.contains('code-focused'))codeEditor.close(show);
    else show();
  },
  confirmNavigation(after){
    if(!codeEditor.isOpen||!codeEditor.changed().length)return false;
    $('project-drawer').close();
    this.expand(false);
    this.focusCode(true);
    codeEditor.close(after);
    $('code-keep').focus();
    return true;
  },
  openCode(){
    if(codeEditor.isOpen){this.expand(false);this.focusCode(true);return;}
    if(visualEditor.guardDrafts())return;
    this.expand(false);
    codeEditor.open();
    if(codeEditor.isOpen)this.focusCode(true);
  },
  codeState(value){
    if(!value)this.focusCode(false);
    $('code-project').setAttribute('aria-pressed',String(value));
  },
  focusCode(value){
    this.workspace.classList.toggle('code-focused',value);
    if(!value)$('new-file-menu').open=false;
    const button=$('split-code');
    button.title=value?'Показать рядом с сайтом':'Развернуть редактор кода';
    button.setAttribute('aria-label',button.title);
    button.setAttribute('aria-pressed',String(!value));
    if(value&&innerWidth<=820)this.fold(true);
  },
  resetFiles(){
    this.tabs=[];this.fileKey='';this.colorKey=null;
    $('source-tabs').replaceChildren();$('source-list').replaceChildren();
    $('source-colors').replaceChildren();
  },
  files(){
    const {file,drafts,saving,loading}=codeEditor;
    if(!file||!Object.hasOwn(drafts,file))return;
    if(!this.tabs.includes(file))this.tabs.push(file);
    const changed=new Set(codeEditor.changed());
    const key=JSON.stringify([file,this.tabs,[...changed],Object.keys(drafts),saving,loading]);
    if(key===this.fileKey)return;
    this.fileKey=key;
    const select=name=>{
      const button=document.createElement('button');
      button.type='button';button.title=name;button.disabled=saving||loading;
      button.textContent=(changed.has(name)?'● ':'')+name;
      button.setAttribute('aria-pressed',String(file===name));
      button.onclick=()=>{codeEditor.showFile(name);$('code-content').focus();};
      return button;
    };
    $('source-list').replaceChildren(...Object.keys(drafts).sort().map(select));
    $('source-tabs').replaceChildren(...this.tabs.map((name,i)=>{
      const tab=document.createElement('div');
      tab.append(select(name));
      if(this.tabs.length>1){
        const close=document.createElement('button');
        close.type='button';close.disabled=saving||loading;close.textContent='×';close.setAttribute('aria-label','Закрыть вкладку '+name);
        close.onclick=()=>{
          this.tabs.splice(i,1);
          if(file===name)codeEditor.showFile(this.tabs[Math.max(i-1,0)]);
          else this.files();
        };
        tab.append(close);
      }
      return tab;
    }));
    const active=$('source-tabs').querySelector('[aria-pressed=true]');
    if(active)active.parentElement.scrollIntoView({block:'nearest',inline:'nearest'});
  },
  highlight(input,gutter){
    const layer=$('source-colors'),value=input.value;
    const enabled=value.length<150000&&!matchMedia('(forced-colors: active)').matches;
    input.classList.toggle('colored',enabled);
    layer.hidden=!enabled;
    if(!enabled)return;
    layer.style.left=gutter.offsetWidth+'px';
    layer.style.width=input.clientWidth+'px';
    layer.style.height=input.clientHeight+'px';
    layer.classList.toggle('no-wrap',!codeEditor.wrap);
    if(this.colorKey!==value){
      this.colorKey=value;
      const parts=document.createDocumentFragment();
      const tokens=/(?:\/\/[^\n]*|<!--.*?-->)|<\/?[\w-]+|\/?>|#[\da-f]{3,8}\b|\b(?:const|let|var|function|return|class|if|else|import|from|export|true|false)\b|"[^"\n]*"|'[^'\n]*'|\b[\w-]+(?=[:=])|\b\d+(?:px|em|rem|vh|vw|%)?/gi;
      let pos=0;
      for(const token of value.matchAll(tokens)){
        const text=token[0],span=document.createElement('span');
        span.className=/^["'#\d]/.test(text)?'literal':/^(\/\/|<!--)/.test(text)?'comment':/^[<>]/.test(text)?'tag':'keyword';
        span.textContent=text;
        parts.append(value.slice(pos,token.index),span);
        pos=token.index+text.length;
      }
      parts.append(value.slice(pos)+'\u200b');
      layer.replaceChildren(parts);
    }
    this.scrollCode();
  },
  scrollCode(){
    const layer=$('source-colors'),input=$('code-content');
    layer.scrollTop=input.scrollTop;layer.scrollLeft=input.scrollLeft;
  }
};
