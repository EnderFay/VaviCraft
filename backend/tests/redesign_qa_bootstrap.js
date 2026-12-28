// Injected by the isolated QA fixture only, never by production.
window.addEventListener('load',async()=>{
  const result={case:new URLSearchParams(location.search).get('case'),errors:[],checks:{}};
  const assert=(value,label)=>{result.checks[label]=!!value;if(!value)result.errors.push(label);};
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  try {
    const query=new URLSearchParams(location.search);
    await appReady;
    if(query.get('pulse')!=='guest'&&currentProject?.id!=='__PROJECT_ID__')await loadProject('__PROJECT_ID__');
    if(query.get('theme'))VaviTheme.set(query.get('theme'));
    if(query.has('element_ai')){
      const until=async(test)=>{
        for(let i=0;i<100;i++){if(test())return;await wait(50);}
        throw Error('Element suggestion timed out');
      };
      const id=currentProject.id, version=currentProject.version.id;
      const files=async()=>(await api('/api/projects/'+id+'/files')).files;
      const original=await files();
      $('mode-edit').click();
      await until(()=>siteTools.ready);
      $('element-tree').click();
      const button=siteTools.outline.find(node=>node.tag==='button');
      $('outline-list').querySelector('[data-node="'+button.id+'"]').click();
      await until(()=>!$('element-panel').hidden);
      $('reference').click();
      const prompt=$('prompt');
      prompt.value='Сделай кнопку фиолетовой';
      prompt.dispatchEvent(new Event('input'));
      $('send').click();
      await until(()=>$('ai-element-review').open&&!busy);
      assert($('ai-element-preview').srcdoc.includes('#b6a1ff'),'suggestion shown in isolated preview');
      assert(currentProject.version.id===version,'proposal does not create a version');
      $('ai-element-reject').click();
      assert(!$('ai-element-review').open&&prompt.value==='Сделай кнопку фиолетовой','reject preserves prompt');
      assert(JSON.stringify(await files())===JSON.stringify(original),'reject preserves all files');
      $('send').click();
      await until(()=>$('ai-element-review').open&&!busy);
      $('ai-element-apply').click();
      await until(()=>!busy&&currentProject.version.id!==version);
      const saved=await files();
      assert(saved['index.html'].includes('#b6a1ff')&&saved['second.html']===original['second.html'],
        'apply edits only the chosen page');
      assert(currentProject.version.undo_version_id===version,'apply creates one undoable version');
      const changed=currentProject.version.id;
      assert($('undo-visual').disabled,'saved AI edits stay outside draft undo');
      await restoreVersion(version);
      await until(()=>!busy&&currentProject.version.id!==changed);
      assert(JSON.stringify(await files())===JSON.stringify(original),'version history restores original files');
    }
    if(query.has('discussion')){
      const until=async(test)=>{
        for(let i=0;i<80;i++){if(test())return;await wait(50);}
        throw Error('Discussion timed out');
      };
      const project=currentProject.id, version=currentProject.version.id;
      const frame=$('site-frame').srcdoc;
      const before=await api('/api/projects/'+project+'/files');
      if($('workspace').classList.contains('chat-folded'))$('toggle-chat').click();
      $('chat-discuss').click();
      if(query.has('references')){
        assert($('discussion-images').hidden&&$('discussion-image-add').disabled,
          'image attachments are hidden while the local provider is unavailable');
      }
      const prompt=$('prompt');
      prompt.value='Как улучшить первый экран?';
      prompt.dispatchEvent(new Event('input'));
      $('chat-create').click();
      assert(prompt.value==='Как улучшить первый экран?','mode switch preserves the prompt');
      $('chat-discuss').click();
      await until(()=>!$('send').disabled);
      $('send').click();
      await until(()=>!busy&&document.querySelector('.discussion-message.assistant'));
      assert(currentProject.version.id===version&&$('site-frame').srcdoc===frame,'discussion preserves version and preview');
      assert(JSON.stringify((await api('/api/projects/'+project+'/files')).files)===JSON.stringify(before.files),
        'discussion preserves project files');
      resetWorkspace();
      await loadProject(project);
      assert(!!document.querySelector('.discussion-message.assistant'),'discussion restores on reopen');
      assert($('chat-discuss').getAttribute('aria-pressed')==='true','discussion mode restored on reopen');
    }
    if(query.has('project_memory')){
      const until=async(test)=>{
        for(let i=0;i<80;i++){if(test())return;await wait(50);}
        throw Error('Project memory timed out');
      };
      const version=currentProject.version.id;
      const path='/api/projects/'+currentProject.id+'/memory';
      if($('workspace').classList.contains('chat-folded'))$('toggle-chat').click();
      $('project-more').querySelector('summary').click();
      $('project-memory-open').click();
      await until(()=>$('project-memory-dialog').open&&!$('project-memory-fields').disabled);
      const fields=$('project-memory-form').elements;
      fields.namedItem('goal').value='Сайт архитектурной студии';
      $('project-memory-save').click();
      await until(()=>!$('project-memory-dialog').open);
      assert((await api(path)).memory.goal==='Сайт архитектурной студии','memory saved');
      assert(currentProject.version.id===version,'memory does not create a version');
      $('project-memory-open').click();
      await until(()=>!$('project-memory-fields').disabled);
      assert(fields.namedItem('goal').value==='Сайт архитектурной студии','memory is restored');
      const other=await api(path);
      await api(path,{method:'PUT',body:JSON.stringify({revision:other.revision,memory:{goal:'Сохранено в другой вкладке'}})});
      fields.namedItem('goal').value='Локальный черновик';
      $('project-memory-save').click();
      await until(()=>!$('project-memory-reload').hidden&&!$('project-memory-fields').disabled);
      assert(fields.namedItem('goal').value==='Локальный черновик','conflict leaves entered text visible');
      $('project-memory-reload').click();
      await until(()=>!$('project-memory-fields').disabled);
      assert(fields.namedItem('goal').value==='Сохранено в другой вкладке','explicit reload replaces stale fields');
      const dialog=$('project-memory-dialog').getBoundingClientRect();
      assert(dialog.left>=0&&dialog.right<=innerWidth,'memory dialog fits viewport');
      $('project-memory-close').click();
    }
    if(query.has('section_ai')){
      const until=async(test)=>{
        for(let i=0;i<100;i++){if(test())return;await wait(50);}
        throw Error('Section suggestion timed out');
      };
      const projectId=currentProject.id;
      const base='/api/projects/'+projectId;
      const loadFiles=async()=>(await api(base+'/files')).files;
      const files=await loadFiles();
      const page=files['index.html'].replace(/<main[^>]*>/i,tag=>tag+'<section id="qa-section">')
        .replace('</main>','</section><aside>Outside section</aside></main>');
      renderProject(await api(base+'/source',{method:'POST',body:JSON.stringify({
        base_version_id:currentProject.version.id,files:{'index.html':page},
      })}));
      const original=currentProject.version.id;
      $('mode-edit').click();
      await until(()=>siteTools.ready);
      $('element-tree').click();
      const region=siteTools.outline.find(node=>node.name==='qa-section');
      $('outline-list').querySelector('[data-node="'+region.id+'"]').click();
      await until(()=>!$('element-panel').hidden);
      $('reference').click();
      assert(!$('ai-section-option').hidden,'container offers section scope');
      $('ai-section-scope').click();
      assert($('ai-element-label').textContent.includes('Правка секции'),'section scope selected');
      const prompt=$('prompt');
      prompt.value='Измени фон и заголовок';
      prompt.dispatchEvent(new Event('input'));
      $('send').click();
      await until(()=>$('ai-element-review').open&&!busy);
      assert($('ai-element-changes').textContent.includes('<h1>')&&$('ai-element-changes').textContent.includes('<section>'),
        'proposal lists changes on two targets');
      assert(currentProject.version.id===original,'section preview does not save');
      $('ai-element-apply').click();
      await until(()=>!busy&&currentProject.version.id!==original);
      const saved=await loadFiles();
      assert(saved['index.html'].includes('#b6a1ff')&&saved['index.html'].includes('#262044')&&
        saved['index.html'].includes('<aside>Outside section</aside>')&&saved['second.html']===files['second.html'],
        'apply keeps neighbors and other pages intact');
      assert(currentProject.version.undo_version_id===original,'section produces one undoable version');
      const version=currentProject.version.id;
      await restoreVersion(original);
      await until(()=>!busy&&currentProject.version.id!==version);
      assert((await loadFiles())['index.html']===page,'version history restores entire section');
    }
    if(query.has('draft_recovery')){
      const until=async(test)=>{
        for(let i=0;i<80;i++){if(test())return;await wait(50);}
        throw Error('Draft recovery timed out');
      };
      const id=currentProject.id, version=currentProject.version.id;
      const prompt=$('prompt');
      prompt.value='Продолжить работу';
      prompt.dispatchEvent(new Event('input'));
      $('mode-edit').click();
      await until(()=>siteTools.ready);
      $('element-tree').click();
      const heading=siteTools.outline.find(node=>node.tag==='button');
      $('outline-list').querySelector('[data-node="'+heading.id+'"]').click();
      await until(()=>!$('element-panel').hidden);
      $('element-text').value='Локальный черновик';
      $('element-text').dispatchEvent(new Event('input'));
      assert(visualEditor.draftRecord.value.length===1,'visual draft persisted');
      resetWorkspace();
      assert(!prompt.value,'project prompt is scoped');
      await loadProject(id);
      assert(prompt.value==='Продолжить работу','prompt restored');
      await until(()=>!$('visual-recovery').hidden);
      $('recover-visual').click();
      await until(()=>visualEditor.hasDrafts()&&!$('apply-visual-drafts').disabled);
      assert(visualEditor.drafts.get(heading.id).payload.text==='Локальный черновик','visual draft restored');
      assert(currentProject.version.id===version,'autosave creates no server versions');
      const key=visualEditor.draftRecord.key;
      $('apply-visual-drafts').click();
      await until(()=>!busy&&currentProject.version.id!==version);
      assert(localStorage.getItem(key)===null,'saved draft cleared');
      const saved=currentProject.version.id;
      const undo=()=>new KeyboardEvent('keydown',{code:'KeyZ',ctrlKey:true,cancelable:true,bubbles:true});
      const native=undo();
      prompt.dispatchEvent(native);
      assert(!native.defaultPrevented&&currentProject.version.id===saved,'native text undo preserved');
      document.dispatchEvent(undo());
      document.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyZ',ctrlKey:true,shiftKey:true,bubbles:true}));
      assert(!busy&&currentProject.version.id===saved&&$('undo-visual').disabled&&$('redo-visual').disabled,
        'undo and redo leave saved versions unchanged');
      const first=new LocalDraft('qa.conflict'),second=new LocalDraft('qa.conflict');
      first.write('first');
      assert(!second.write('second')&&localStorage.getItem('qa.conflict')==='"first"','another tab cannot silently overwrite a draft');
      first.write(null);
      const project=currentProject;
      renderProject({...project,status:'failed',error:'Контейнер не отвечает.',
        version:{...project.version,deployment:null}});
      assert(!$('preview-recovery').hidden&&$('empty-preview-description').textContent==='Контейнер не отвечает.',
        'preview failure explains recovery');
      assert(!$('recover-zip').hidden,'export remains available after preview failure');
      $('retry-deploy').click();
      await until(()=>!busy&&!!siteUrl);
      assert(currentProject.version.id===project.version.id&&$('preview-recovery').hidden,
        'retry deploys the saved version without generation');
      $('versions-dialog').showModal();
      await versionTools.compare({id:version,number:1});
      $('visual-compare').open=true;
      await until(()=>$('snapshot-before').hasAttribute('srcdoc')&&$('snapshot-after').hasAttribute('srcdoc'));
      assert(!$('snapshot-before').srcdoc.includes('Локальный черновик')&&
        $('snapshot-after').srcdoc.includes('Локальный черновик'),'two distinct versions render together');
      assert(currentProject.version.id===project.version.id,'comparison leaves active version unchanged');
      assert($('snapshot-before').getAttribute('sandbox')===''&&$('snapshot-after').getAttribute('sandbox')==='',
        'version snapshots use sandboxed frames');
      $('versions-dialog').close();
      await until(()=>!$('snapshot-before').hasAttribute('srcdoc'));
      renderProject({...project,status:'failed',error:'Проверьте баланс.',
        job:{status:'failed',provider:'gigachat',diagnostic:'balance',error:'Проверьте баланс.',prompt:'Мой запрос'}});
      assert(!$('generation-recovery').hidden&&$('generation-recovery-title').textContent.includes('Не хватает токенов'),
        'provider diagnosis is visible');
      assert($('recover-prompt').disabled,'recovery does not overwrite existing prompt text');
      prompt.value='';prompt.dispatchEvent(new Event('input'));
      $('recover-prompt').click();
      assert(prompt.value==='Мой запрос','failed request can return to the composer');
      renderProject(project);
      if(query.has('snapshot_screen')){
        $('versions-dialog').showModal();
        await versionTools.compare({id:version,number:1});
        $('visual-compare').open=true;
        await until(()=>$('snapshot-after').hasAttribute('srcdoc'));
        const before=$('snapshot-before').getBoundingClientRect();
        const after=$('snapshot-after').getBoundingClientRect();
        assert(before.width>0&&after.right<=innerWidth+1&&
          (innerWidth<=640?before.bottom<=after.top:before.right<=after.left),
          'snapshots fit the viewport at matching widths');
      }
    }
    if(query.get('theme_test')){
      const expected=query.get('theme'),source=$('site-frame').srcdoc;
      $('theme-toggle').click();assert(VaviTheme.get()!==expected,'theme button switches palette');
      $('theme-toggle').click();assert(VaviTheme.get()===expected,'theme button switches back');
      assert(localStorage.getItem('vavicraft.theme')===expected,'theme preference is persisted');
      assert($('theme-toggle').getAttribute('aria-pressed')===String(expected==='dark'),'theme toggle exposes current state');
      assert($('site-frame').srcdoc===source&&getComputedStyle($('site-frame')).colorScheme==='light','theme does not restyle generated site');
    }
    if(query.get('theme_expected'))assert(VaviTheme.get()===query.get('theme_expected'),'saved palette survives full page navigation');
    if(query.get('empty')){
      resetWorkspace();assert($('code-project').disabled&&!$('empty-preview').hidden,'empty project explains next action');
    }
    if (query.get('empty') && innerWidth<=420) {
      $('jump-templates').click();
      await wait(300);
    }
    if(query.get('template') || query.get('commands')){
      const until=async(test,label)=>{
        for(let i=0;i<100;i++){if(test())return;await wait(50);}
        throw new Error('Timed out: '+label);
      };
      if(query.get('template')){
        await until(()=>$('template-grid').children.length===4,'gallery');
        await until(()=>[...document.querySelectorAll('.template-cover')].every(image=>image.naturalWidth===1000),'cover images');
        const signedIn = user;
        if(query.get('template')==='guest'){
          user=null;
          renderAccount();
        }
        $('template-grid').firstElementChild.click();
        assert($('template-dialog').open && $('template-frame').getAttribute('sandbox')==='', 'template opens without scripts');
        $('template-phone').click();
        assert($('template-frame').offsetWidth<=390, 'phone width in template dialog');
        $('template-phone').click();
        if(query.get('template')==='guest'){
          // Keep the isolated fixture's session. Simulate the login response and offline Docker.
          const originalFetch=window.fetch;
          let copies=0;
          window.fetch=(url,options)=>{
            if(url==='/api/auth/login')return Promise.resolve(Response.json({user:signedIn}));
            if(url==='/api/projects/from-template')copies++;
            if(url.endsWith('/deploy'))return Promise.resolve(Response.json({detail:'Docker недоступен.'},{status:503}));
            return originalFetch(url,options);
          };
          try{
            $('template-name').value='Первый проект';
            $('template-create').click();
            assert($('auth-dialog').open && !copies,'guest must log in before saving');
            $('auth-email').value='fixture@example.invalid';
            $('auth-password').value='fixture-only';
            $('auth-form').requestSubmit();
            await until(()=>$('template-dialog').open,'resume selection after login');
            assert($('template-name').value==='Первый проект'&&!copies,'login keeps the name and waits for confirmation');
            $('template-create').click();
            $('template-create').click();
            await until(()=>!busy&&currentProject?.name==='Первый проект','offline saved copy');
            assert(copies===1&&currentProject.version&&!$('deploy-site').hidden&&!$('download-site').disabled,'one retrievable copy if Docker is offline');
          }finally{window.fetch=originalFetch;}
        }
        if(query.get('template')==='edit'){
          $('template-name').value='Моя Карелия';
          $('template-create').click();
          await until(()=>!busy&&currentProject?.name==='Моя Карелия'&&visualEditor.mode==='edit'&&siteTools.ready,'create and edit');
          assert(!currentProject.job && currentProject.version && siteUrl, 'template has a deployed version without AI');
          if(innerWidth<=820){
            $('jump-chat').click();
            assert(document.activeElement===$('assistant-title'),'mobile jump to chat');
            $('jump-preview').click();
            assert(document.activeElement===$('page-more-trigger'),'mobile jump to site');
          }
          const initial=currentProject.version.id;
          const frame=$('site-frame');
          $('tablet').click();
          assert(frame.clientWidth===768&&frame.getBoundingClientRect().width<=$('preview-canvas').clientWidth+1,'tablet viewport fits canvas');
          $('canvas-width').click();
          $('width-input').value='1170';$('width-form').requestSubmit();
          assert(frame.clientWidth===1170&&!$('width-dialog').open,'custom width');
          document.dispatchEvent(new KeyboardEvent('keydown',{altKey:true,code:'Digit3'}));
          assert(frame.clientWidth===390 && $('mobile').getAttribute('aria-pressed')==='true','mobile key');
          $('desktop').click();
          assert(frame.clientWidth===$('preview-canvas').clientWidth && currentProject.version.id===initial,'fit does not change version');
          const heading=siteTools.outline.find(node=>node.tag==='h1');
          assert(!!heading,'template has editable heading');
          $('element-tree').click();
          const route=siteTools.outline.find(node=>node.tag==='a' && node.text.includes('Смотреть маршрут'));
          $('outline-list').querySelector('[data-node="'+route.id+'"]').click();
          await until(()=>visualEditor.selection?.node_id===route.id && !$('element-panel').hidden,'select template link');
          $('element-text').value='Маршрут поездки';
          $('element-text').dispatchEvent(new Event('input'));
          $('apply-visual-drafts').click();
          await until(()=>!busy&&currentProject.version.id!==initial&&siteTools.ready,'save template change');
          const source=async()=> (await api('/api/projects/'+currentProject.id+'/files')).files['index.html'];
          assert((await source()).includes('Маршрут поездки'),'editing template saves HTML');
          const changed=currentProject.version.id;
          await restoreVersion(initial);
          await until(()=>!busy&&currentProject.version.id!==changed&&siteTools.ready,'restore template version');
          assert((await source()).includes('Смотреть маршрут'),'template keeps history');
          siteTools.closeOutline();
          $('projects-toggle').click();
          await until(()=>$('project-list').textContent.includes('Моя Карелия'),'template in projects');
          $('project-search').value='карелия';$('project-search').dispatchEvent(new Event('input'));
          assert([...document.querySelectorAll('.project-item:not([hidden])')].every(node=>node.textContent.includes('Карелия'))&&$('project-no-results').hidden,'filter projects');
          $('close-drawer').click();
        }
      }
      if(query.get('template')!=='guest')document.dispatchEvent(new KeyboardEvent('keydown',{ctrlKey:true,code:'KeyK'}));
      if(query.get('template')==='preview')assert(!$('commands-dialog').open,'modal blocks workspace shortcuts');
      else if(query.get('template')!=='guest'){
        assert($('commands-dialog').open&&$('commands-dialog').querySelectorAll('details').length>=4,'keyboard opens editor help');
        $('commands-close').click();
        document.dispatchEvent(new KeyboardEvent('keydown',{altKey:true,code:'Digit2'}));
        assert(!$('commands-dialog').open&&$('site-frame').clientWidth===768,'keyboard shortcut changes viewport');
        $('desktop').click();
        if(query.get('commands'))$('commands-open').click();
      }
    }
    if(query.has('inspect')){
      const target=query.get('inspect');
      const reachable=node=>{
        const r=node.getBoundingClientRect();
        return r.width>0&&r.height>0&&r.left>=0&&r.right<=innerWidth+1&&node.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
      };
      const openMenu=async(id,controls)=>{
        const trigger=$(id).querySelector('summary');
        assert(reachable(trigger),id+' trigger reachable');
        trigger.click();await wait(200);
        assert($(id).open&&controls.every(name=>reachable($(name))),id+' items reachable');
      };
      if(target==='menu'){
        await openMenu('preview-more',['images-project','refresh','files-tab','commands-open','theme-toggle','download-site']);
      }else if(target==='model'){
        if($('workspace').classList.contains('chat-folded'))$('toggle-chat').click();
        await openMenu('model-menu',['model-list','reload-models']);
        assert($('model-heading').textContent==='Модели GigaChat'&&
          !$('model-options').querySelector('select,[data-provider]'),'only GigaChat models appear in the model menu');
        const model=$('model-list').querySelector('button');
        assert(model&&reachable(model),'available model is reachable');
        model.focus();
        model.click();
        assert(!$('model-menu').open&&document.activeElement===$('model-menu').querySelector('summary')&&
          $('model-label').textContent.includes(model.textContent),'model selection updates the label and restores focus');
        $('model-menu').querySelector('summary').click();
      }else{
        $('mode-edit').click();
        for(let i=0;i<60&&(!siteTools.ready||$('quick-insert-bar').hidden);i++)await wait(50);
        if(target==='insert'){
          await openMenu('quick-insert-bar',['add-text','add-image','add-block','block-library-open']);
        }else{
          $('element-tree').click();
          const item=siteTools.outline.find(node=>node.tag==='h1');
          $('outline-list').querySelector('[data-node="'+item.id+'"]').click();
          await wait(250);
          assert(reachable($('reference'))&&reachable($('element-text')),'properties visible');
          assert($('element-panel').getBoundingClientRect().bottom<=innerHeight,'properties fit canvas');
        }
      }
      $('toast').hidden=true;
    }
    if(query.has('pulse')){
      const scenario=query.get('pulse');
      const until=async(test,label)=>{
        for(let i=0;i<100;i++){if(test())return;await wait(50);}
        throw new Error('Timed out: '+label);
      };
      if(['home','guest'].includes(scenario)){
        if(scenario==='home'){
          resetWorkspace();
          assert(!$('recent').hidden && $('recent-list').childElementCount>0,'recent projects');
          assert($('recent').getBoundingClientRect().top<$('template-grid').getBoundingClientRect().top,'recent projects precede examples');
          const modelMenu=$('model-menu');
          modelMenu.querySelector('summary').click();
          assert(modelMenu.open&&selectedProvider==='gigachat'&&$('generation-recovery').hidden,'landing page starts with GigaChat');
          modelMenu.open=false;
        }else{
          assert(!user&&!currentProject&&$('toggle-chat').hidden,'guest starts on the landing page');
        }
        const wave=$('pulse-wave').querySelector('svg');
        const strands=wave.querySelectorAll('path');
        assert(strands.length===66,'home wave keeps its original strands');
        const headlineStyle=getComputedStyle($('project-heading'));
        const slogan=$('welcome-message').querySelector('p');
        assert(headlineStyle.backgroundClip==='text'&&getComputedStyle(slogan).fontStyle==='italic'&&
          slogan.textContent.includes('Меняйте детали прямо на странице'),'home headline and slogan use the new typography');
        if(query.has('wave_reduced')){
          assert(matchMedia('(prefers-reduced-motion: reduce)').matches&&!$('pulse-wave').querySelector('canvas'),
            'reduced motion keeps the SVG static without starting the canvas');
          assert(headlineStyle.animationName==='none','reduced motion keeps the text gradient static');
        }else{
          assert(headlineStyle.animationName==='hero-shimmer','headline gradient shimmers');
          const renderedWave=()=>$('pulse-wave').querySelector('canvas:not([hidden])');
          await until(renderedWave,'worker renders the wave on canvas');
          const canvas=renderedWave(), sampler=document.createElement('canvas');
          sampler.width=96;sampler.height=40;
          const context=sampler.getContext('2d',{willReadFrequently:true});
          const sample=()=>{
            context.clearRect(0,0,sampler.width,sampler.height);
            context.drawImage(canvas,0,0,sampler.width,sampler.height);
            return sampler.toDataURL();
          };
          const firstPose=sample();
          await until(()=>sample()!==firstPose,'wave canvas updates over time');
          const idleSize=[canvas.width,canvas.height].join('x');
          window.scrollBy(0,80);
          await until(()=>$('pulse-wave').classList.contains('is-scrolling'),'scroll pauses the headline shimmer');
          const scrollTimer=setInterval(()=>window.scrollTo(0,scrollY>70?60:80),40);
          try{
            await until(()=>canvas.width<=900&&canvas.height<=384,'scroll switches to a smaller wave surface');
            const scrollingPose=sample();
            assert(headlineStyle.animationPlayState==='paused','headline shimmers only between scrolls');
            await until(()=>sample()!==scrollingPose,'wave keeps drawing during a scroll');
          }finally{
            clearInterval(scrollTimer);
          }
          window.scrollTo(0,0);
          await until(()=>!$('pulse-wave').classList.contains('is-scrolling') &&
            [canvas.width,canvas.height].join('x')===idleSize,'wave restores its regular resolution after scrolling');
        }
        await until(()=>$('template-grid').children.length===4,'gallery');
        const transfer=new DataTransfer();
        transfer.items.add(new File(['Сайт студии'], 'brief.md'));
        $('brief-file').files=transfer.files;
        $('brief-file').dispatchEvent(new Event('change'));
        await until(()=>$('prompt').value==='Сайт студии','brief inserted');
        assert(!currentProject&&!busy,'brief requires manual submission');
        $('prompt').value='';updateSend();
        $('template-grid').querySelector('button').click();
        const title=$('template-title').textContent;
        $('template-phone').click();$('template-next').click();
        assert($('template-title').textContent!==title&&$('template-frame').classList.contains('phone'),'next template keeps phone size');
        $('template-prev').click();
        assert($('template-title').textContent===title,'previous template');
        $('template-close').click();
        if(scenario==='guest'){
          assert($('recent').hidden&&!$('recent-list').childElementCount,'guest has no recent projects');
          $('signup').click();
          assert($('auth-dialog').open&&authMode==='register','registration dialog');
          $('close-auth').click();$('account-button').click();
          assert($('auth-dialog').open&&authMode==='login','login dialog');
          $('close-auth').click();
          $('prompt').value='Первый проект';updateSend();$('send').click();
          assert($('auth-dialog').open&&$('prompt').value==='Первый проект','sign in keeps the prompt');
          $('close-auth').click();$('prompt').value='';updateSend();
        }
      }else{
        const workspace=$('workspace');
        if(workspace.classList.contains('chat-folded'))$('toggle-chat').click();
        const modelMenu=$('model-menu');
        modelMenu.querySelector('summary').click();
        const picker=$('model-options').getBoundingClientRect();
        assert(picker.width>0&&picker.left>=0&&picker.right<=innerWidth,'model selector opens inside the viewport');
        document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
        assert(!modelMenu.open&&document.activeElement===modelMenu.querySelector('summary'),'model selector restores keyboard focus');
        $('code-project').click();
        await until(()=>codeEditor.isOpen&&!codeEditor.loading&&codeEditor.file,'focused code');
        assert(workspace.classList.contains('code-focused')&&!$('preview-canvas').offsetWidth,'dedicated code view');
        const create=$('new-file-menu');
        create.querySelector('summary').click();
        await until(()=>document.activeElement===$('code-new-name'),'new file input');
        const dialog=create.querySelector('.code-create').getBoundingClientRect();
        const codeBounds=$('code-dialog').getBoundingClientRect();
        assert(dialog.left>=codeBounds.left&&dialog.right<=codeBounds.right,'new file form fits the editor');
        document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
        assert(!create.open&&codeEditor.isOpen,'Escape closes new file form only');
        const input=$('code-content'),original=input.value;
        input.value+=' ';input.dispatchEvent(new Event('input'));
        $('new-project').click();
        assert(!$('code-discard-note').hidden&&currentProject,'home protects code drafts');
        $('code-keep').click();
        if($('source-list').offsetWidth){
          $('source-list').querySelector('[title="styles.css"]').click();
        }else{
          assert($('code-file').offsetWidth>0,'mobile file selector visible');
          $('code-file').value='styles.css';
          $('code-file').dispatchEvent(new Event('change'));
        }
        assert(codeEditor.file==='styles.css','open a second tab');
        $('source-tabs').querySelector('[title="index.html"]').click();
        assert(input.value===original+' ','tab retains draft');
        await until(()=>$('source-colors').textContent.startsWith(input.value),'draft highlighted');
        input.value=original;input.dispatchEvent(new Event('input'));
        $('split-code').click();
        $('mode-edit').click();
        await until(()=>visualEditor.mode==='edit'&&siteTools.ready,'visual editor');
        assert(codeEditor.isOpen&&$('preview-canvas').offsetWidth>0,'design and source together');
        $('element-tree').click();
        const heading=siteTools.outline.find(node=>node.tag==='h1');
        $('outline-list').querySelector('[data-node="'+heading.id+'"]').click();
        await until(()=>visualEditor.selection?.node_id===heading.id,'selected heading');
        $('reference').click();
        assert($('ai-element-label').textContent.includes('<h1>')&&!workspace.classList.contains('chat-folded'),'selection goes into chat');
        $('ai-element-clear').click();
        $('prompt').value='';updateSend();
        $('focus-site').click();
        assert(workspace.classList.contains('site-wide'),'expand preview');
        document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
        assert(!workspace.classList.contains('site-wide'),'escape restores workspace');
        $('code-project').click();
        if(scenario==='phone'){
          $('mode-edit').click();
          assert(!codeEditor.isOpen&&workspace.classList.contains('chat-folded'),'phone design uses full width');
          $('toggle-chat').click();
          assert(!workspace.classList.contains('chat-folded'),'phone reopens chat');
          $('toggle-chat').click();
        }
      }
      $('toast').hidden=true;
      document.activeElement.blur();
      window.scrollTo(0,0);
    }
    if(result.case==='pulse-design'){
      for(let i=0;i<45&&!$('toast').hidden;i++)await wait(100);
    }
    if(query.get('rtl'))document.documentElement.dir='rtl';
    if(query.get('long')){
      $('new-project').textContent='Neues Projekt erstellen';$('projects-toggle').textContent='Projekte verwalten';$('code-project').textContent='Quellcode bearbeiten';$('code-save').textContent='Änderungen speichern';$('project-heading').textContent='Wohnraumgestaltung und Architekturprojekte';
    }
    if(query.get('code')){
      if(query.get('error')){
        const originalFetch=window.fetch;
        window.fetch=(url,options)=>String(url).includes('/files?')?Promise.resolve(new Response(JSON.stringify({detail:'Тест: файлы временно недоступны.'}),{status:503,headers:{'Content-Type':'application/json'}})):originalFetch(url,options);
        await codeEditor.open();
        assert(!$('code-error').hidden&&!codeEditor.loading,'loading error is visible and recoverable');
        window.fetch=originalFetch;
      }
      await codeEditor.open({force:!!query.get('error')});
      assert(!document.querySelector('dialog#code-dialog'),'code is a non-modal side panel');
      assert(codeEditor.isOpen,'code is open');
      const original=$('code-content').value;
      $('code-content').value=original+'\n<!-- QA draft -->';$('code-content').dispatchEvent(new Event('input'));
      codeEditor.showFile('styles.css');codeEditor.showFile('index.html');
      assert($('code-content').value===original+'\n<!-- QA draft -->','draft survives file switch');
      codeEditor.close();assert(!$('code-discard-note').hidden&&codeEditor.isOpen,'close protects unsaved edits');
      $('code-keep').click();
      if(query.get('save')){
        const version=codeEditor.versionId;
        $('code-content').dispatchEvent(new KeyboardEvent('keydown',{bubbles:true,cancelable:true,ctrlKey:true,code:'KeyS',key:'s'}));
        for(let i=0;i<100&&codeEditor.saving;i++)await wait(50);
        assert(codeEditor.isOpen&&!codeEditor.changed().length&&codeEditor.versionId!==version,'saving updates the site and keeps code panel open');
      }
      // Restore the fixture without producing another version, keep panel open for screenshots.
      $('code-content').value=original;$('code-content').dispatchEvent(new Event('input'));
      if(query.get('save'))await codeEditor.save({preventDefault(){}});
      assert(!codeEditor.changed().length,'draft can return to original');
      if(query.get('wrap_test')){
        const file=codeEditor.file,original=codeEditor.original[file];
        const long='<!DOCTYPE html><html lang="ru"><head><title>Главная</title></head><body>'+('<button>Длинный текст кнопки</button>'.repeat(60))+'</body></html>\nВторая строка';
        codeEditor.original[file]=long;codeEditor.drafts[file]=long;codeEditor.showFile(file);codeEditor.setWrap(true);
        await wait(100);
        assert($('code-content').scrollWidth<=$('code-content').clientWidth+1,'long HTML fits editor width');
        assert($('code-lines').children[0].getBoundingClientRect().height>parseFloat(getComputedStyle($('code-content')).lineHeight)*3,'first logical line gets a multiline gutter row');
        assert(Math.abs($('code-lines').scrollHeight-$('code-content').scrollHeight)<=2,'line numbers align with wrapped source');
        $('code-wrap').click();await wait(100);
        assert($('code-content').scrollWidth>$('code-content').clientWidth,'wrapping can be disabled');
        $('code-wrap').click();await wait(100);
        assert($('code-content').value===long&&!codeEditor.changed().length,'wrapping does not change source or create a draft');
        codeEditor.original[file]=original;codeEditor.drafts[file]=original;codeEditor.showFile(file);
      }
    }
    if(query.get('panels')){
      const handles=[...document.querySelectorAll('.panel-resizer')];await wait(100);
      assert(handles.length===2,'two panel separators are present');
      if(innerWidth>820){
        const handle=handles[0],before=document.querySelector('.chat-panel').getBoundingClientRect().width;
        handle.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));await wait(100);
        const after=document.querySelector('.chat-panel').getBoundingClientRect().width;
        assert(after!==before,'keyboard resizes chat');
        assert(JSON.parse(localStorage.getItem('vavicraft.panels')).chat>0,'panel width is saved locally');
        if(innerWidth>1180){const beforeCode=$('code-dialog').getBoundingClientRect().width;handles[1].dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}));await wait(100);assert($('code-dialog').getBoundingClientRect().width>beforeCode,'code separator changes code width');}
        handle.dispatchEvent(new MouseEvent('dblclick',{bubbles:true}));await wait(100);
        assert(!Object.hasOwn(JSON.parse(localStorage.getItem('vavicraft.panels')),'chat'),'double click resets width');
      }else assert(handles.every(handle=>handle.hidden),'separators are hidden in stacked mobile layout');
    }
    if(query.get('images')){
      await projectImages.open();
      const version=currentProject.version.id;
      const bytes=Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='),char=>char.charCodeAt(0));
      const transfer=new DataTransfer();transfer.items.add(new File([bytes],'photo.png',{type:'image/png'}));$('image-upload').files=transfer.files;
      await projectImages.upload();await wait(250);
      assert(currentProject.version.id!==version,'image upload creates a new version');
      for(let attempt=0;attempt<30&&!$('image-list').querySelector('img')?.naturalWidth;attempt++)await wait(100);
      assert($('image-list').querySelector('img')?.complete&&$('image-list').querySelector('img')?.naturalWidth===1,'uploaded thumbnail is rendered');
      assert($('image-list').querySelector('input')?.value.startsWith('images/photo-'),'image path is available to copy');
      const cards=$('image-list').children.length;
      const bad=new DataTransfer();bad.items.add(new File(['<svg/>'],'bad.svg',{type:'image/svg+xml'}));$('image-upload').files=bad.files;
      await projectImages.upload();await wait(100);
      assert(!$('image-error').hidden&&$('image-list').children.length===cards,'invalid image shows error without losing the gallery');
      const path=$('image-list').querySelector('input').value;
      $('image-list').querySelector('.image-mention').click();
      assert(!$('images-dialog').open && $('prompt').value.includes(path)&&!$('prompt-images').hidden,'image path with a local preview');
      $('prompt-images').querySelector('button').click();
      assert(!$('prompt').value&&$('prompt-images').hidden,'image reference can be removed');
    }
    if(query.get('tools')){
      const page='pages/qa-'+Date.now()+'.html';
      if(!codeEditor.isOpen)await codeEditor.open();
      $('code-new-name').value=page;const beforeCreate=currentProject.version.id;
      await codeEditor.createFile();await wait(200);
      assert(currentProject.version.id!==beforeCreate&&codeEditor.file===page,'new page is versioned and opens in source editor');
      assert(codeEditor.drafts[page].includes('<title>qa-'),'new page has an HTML skeleton');
      $('code-content').value='<html><head><title>QA photo</title></head><body><picture><source srcset="old.webp"><img src="old.png" srcset="old2.png 2x" alt="Photo"></picture><p>Photo page</p></body></html>';
      $('code-content').dispatchEvent(new Event('input'));await codeEditor.save({preventDefault(){}});await wait(200);
      visualEditor.go(page);visualEditor.setMode('edit');await wait(200);
      const html=await api(`/api/projects/${currentProject.id}/editor?page=${encodeURIComponent(page)}&mode=edit`);
      const parsed=new DOMParser().parseFromString(html.html,'text/html'),nodeId=Number(parsed.querySelector('img').dataset.vavicraftNode);
      const select=()=>visualEditor.showSelection({node_id:nodeId,tag:'img',text:'',can_text:false,text_targets:[],background:'rgb(255,255,255)',color:'rgb(0,0,0)',radius:'0px',font_size:'16px'},true);
      select();assert(!$('element-image').hidden,'image settings offer replacement');
      $('element-image').click();await wait(200);
      assert($('images-dialog').open&&projectImages.target?.nodeId===nodeId,'gear replacement opens gallery with selected target');
      const assets=await api(`/api/projects/${currentProject.id}/images`),path=assets.images[0].path,beforeReplace=currentProject.version.id;
      await projectImages.choose(path);await wait(200);
      assert(currentProject.version.id===beforeReplace&&!$('undo-visual').disabled,'image replacement stays in the visual draft until saved');
      await visualEditor.save();await wait(200);
      let files=await api(`/api/projects/${currentProject.id}/files`);
      assert(files.files[page].includes('../'+path)&&!files.files[page].includes('srcset='),'replacement changes nested image and clears competing responsive sources');
      assert($('undo-visual').disabled,'saved image replacement stays outside draft undo');
      await restoreVersion(beforeReplace);await wait(200);
      files=await api(`/api/projects/${currentProject.id}/files`);
      assert(files.files[page].includes('old.png')&&currentProject.version.id===beforeReplace,'version history restores the previous image');
      select();$('element-image').click();await wait(100);await projectImages.choose(path);await wait(200);
      await visualEditor.save();await wait(200);
      await projectImages.open();await wait(100);
      const card=[...$('image-list').children].find(card=>card.querySelector('input').value===path);
      [...card.querySelectorAll('button')].find(button=>button.textContent==='Удалить').click();
      assert(card.querySelector('.image-confirm').textContent.includes(page),'deletion warns about the page that uses the image');
      [...card.querySelector('.image-confirm').querySelectorAll('button')].find(button=>button.textContent==='Отмена').click();
      assert(!card.querySelector('.image-confirm'),'deletion can be cancelled');
      const beforeDelete=currentProject.version.id;await projectImages.remove(path);await wait(200);
      assert(currentProject.version.id!==beforeDelete&&!$('image-list').textContent.includes(path),'confirmed image deletion creates a version and updates gallery');
      $('images-dialog').close();$('element-panel').hidden=true;
      $('history-project').click();await wait(200);
      const history=await api(`/api/projects/${currentProject.id}/versions`),old=history.versions.find(version=>version.id===beforeReplace);
      await versionTools.compare(old);
      assert(!$('compare-panel').hidden&&$('compare-content').textContent.includes('src='),'version comparison displays source changes literally');
      assert($('compare-images').textContent.includes(path),'comparison shows removed images');
    }
    if(query.get('toolbar')){
      const trigger=$('page-more-trigger'),menu=$('page-more');
      const panel=document.querySelector('.preview-panel').getBoundingClientRect();
      const inside=node=>{
        const box=node.getBoundingClientRect();
        return box.width>0&&box.left>=panel.left-1&&box.right<=panel.right+1;
      };
      const checkBounds=ids=>ids.every(id=>inside($(id)));
      assert(checkBounds(['device-menu','page-more-trigger','element-tree','focus-site']),'canvas controls stay within their panel');
      assert(!inside($('images-project'))&&!inside($('page-select'))&&!inside($('desktop')),'secondary controls start collapsed');
      assert(document.querySelector('.studio-tools').offsetHeight<=52,'single compact canvas strip');
      $('device-menu').querySelector('summary').click();
      assert(checkBounds(['desktop','tablet','mobile','canvas-width']),'device selector fits the canvas');
      $('mobile').click();
      assert(!$('device-menu').open&&previewSize.width===390,'device menu changes size and closes');
      $('device-menu').querySelector('summary').click();$('desktop').click();
      $('preview-more').querySelector('summary').click();
      assert(['commands-open','theme-toggle','images-project','refresh','files-tab'].every(id=>$(id).offsetWidth>0),'site menu reveals tools');
      $('preview-more').querySelector('summary').click();
      trigger.click();
      assert(menu.open&&inside(menu.querySelector('.action-menu-content')),'page settings menu opens within preview');
      assert(checkBounds(['page-select','page-prev','page-next']),'page navigation fits the panel');
      $('manage-pages').click();await wait(150);
      assert(!menu.open&&$('pages-dialog').open,'all pages opens from the page settings menu');
      $('pages-close').click();
      trigger.click();$('page-properties').click();await wait(120);
      assert(!menu.open&&$('metadata-dialog').open,'current page properties open from the menu');
      $('metadata-close').click();
      trigger.click();$('page-design').click();await wait(100);
      assert(!menu.open&&$('design-dialog').open,'page design opens from the menu');
      $('design-dialog').close();
      trigger.click();
      document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));
      assert(!menu.open&&document.activeElement===trigger,'Escape closes page settings and restores focus');
      trigger.click();$('page-next').click();await wait(150);
      assert(visualEditor.page==='second.html','page navigation still updates the preview');
      trigger.click();$('page-prev').click();await wait(150);
      $('mode-edit').click();await wait(220);
      const insert=$('quick-insert-bar');
      assert(!insert.hidden&&!insert.open&&inside(insert),'single add button');
      insert.querySelector('summary').click();
      assert(checkBounds(['add-text','add-image','add-block','block-library-open']),'insertion menu fits the canvas');
      $('preview-more').querySelector('summary').click();
      assert(!insert.open,'opening another menu closes the previous one');
      $('files-tab').click();
      assert($('page-toolbar').hidden&&$('quick-insert-bar').hidden,'file view hides editing controls');
      $('site-tab').click();
      assert(!$('page-toolbar').hidden&&!$('quick-insert-bar').hidden,'site view restores editing controls');
      trigger.blur();
      if(innerWidth<=360){
        document.querySelector('.preview-panel').scrollIntoView({block:'start'});
        trigger.click();
      }
    }
    await wait(400);
    const rect=id=>{const r=$(id).getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height,right:r.right,bottom:r.bottom};};
    result.viewport={width:innerWidth,height:innerHeight,dpr:devicePixelRatio};
    result.panels={chat:rect('assistant-title'),preview:document.querySelector('.preview-panel').getBoundingClientRect().toJSON(),code:rect('code-dialog')};
    assert(document.documentElement.scrollWidth<=innerWidth+1,'document has no horizontal overflow');
    for(const id of ['projects-toggle','new-project','theme-toggle','code-project','page-select','code-close','code-save']){
      const node=$(id);if(!node.getClientRects().length)continue;const r=node.getBoundingClientRect();
      assert(r.left>=-1&&r.right<=innerWidth+1,id+' stays within viewport');
    }
    if(query.get('code')&&innerWidth>1180){
      const chat=document.querySelector('.chat-panel').getBoundingClientRect(),preview=document.querySelector('.preview-panel').getBoundingClientRect(),code=$('code-dialog').getBoundingClientRect();
      assert(query.get('rtl')?code.right<=preview.left&&preview.right<=chat.left:chat.right<=preview.left&&preview.right<=code.left,'three panels do not overlap');
      assert(code.width>=320&&preview.width>=360,'code and preview have usable widths');
    }
    if(currentProject&&!query.has('inspect')){
      $('project-more').open=true;
      const menu=document.querySelector('#project-more .action-menu-content').getBoundingClientRect();
      assert(menu.left>=0&&menu.right<=innerWidth+1,'project menu fits viewport');
      $('project-more').open=false;
    }
    if(query.get('code')){$('code-content').focus();$('code-content').setSelectionRange(0,0);$('code-content').scrollTop=0;$('code-lines').scrollTop=0;}
    if(query.get('dialog')){
      $('design-project').click();assert($('design-dialog').open,'page design dialog is visible in dark theme');
      const style=getComputedStyle($('design-dialog'));
      assert(style.backgroundColor!=='rgb(255, 255, 255)','dialog uses dark surface');
      assert(getComputedStyle($('design-form')).backgroundColor!=='rgb(255, 255, 255)','dialog form uses dark surface');
    }
  }catch(error){result.errors.push(error.stack||String(error));}
  const output=document.createElement('pre');output.id='qa-result';output.hidden=true;output.textContent=JSON.stringify(result);document.body.append(output);
});
