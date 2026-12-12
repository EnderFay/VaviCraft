// Injected by the isolated QA fixture only, never by production.
window.addEventListener('load',async()=>{
  const result={case:new URLSearchParams(location.search).get('case'),errors:[],checks:{}};
  const assert=(value,label)=>{result.checks[label]=!!value;if(!value)result.errors.push(label);};
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  try {
    const query=new URLSearchParams(location.search);
    await appReady;
    if(currentProject?.id!=='__PROJECT_ID__')await loadProject('__PROJECT_ID__');
    if(query.get('theme'))VaviTheme.set(query.get('theme'));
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
            assert(document.activeElement===$('project-heading'),'mobile jump to chat');
            $('jump-preview').click();
            assert(document.activeElement===$('site-tab'),'mobile jump to site');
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
          $('undo-visual').click();
          await until(()=>!busy&&currentProject.version.id!==changed&&siteTools.ready,'undo template change');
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
        assert($('commands-dialog').open,'keyboard opens commands');
        const search=$('command-search');
        search.value='планшет';
        search.dispatchEvent(new Event('input'));
        search.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
        assert(!$('commands-dialog').open&&$('site-frame').clientWidth===768,'command changes viewport');
        $('desktop').click();
        if(query.get('commands'))$('commands-open').click();
      }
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
        await codeEditor.save({preventDefault(){}});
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
      $('images-dialog').close();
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
      let files=await api(`/api/projects/${currentProject.id}/files`);
      assert(files.files[page].includes('../'+path)&&!files.files[page].includes('srcset='),'replacement changes nested image and clears competing responsive sources');
      assert(!$('undo-visual').disabled,'undo is available for visual image change');
      const replaced=currentProject.version.id;await versionTools.undo();await wait(200);
      files=await api(`/api/projects/${currentProject.id}/files`);
      assert(files.files[page].includes('old.png')&&currentProject.version.id!==beforeReplace&&currentProject.version.id!==replaced,'undo restores previous source as a new version');
      assert($('undo-visual').disabled,'undo cannot silently roll back unrelated earlier versions');
      select();$('element-image').click();await wait(100);await projectImages.choose(path);await wait(200);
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
      assert(checkBounds(['site-tab','files-tab','desktop','mobile','code-project','images-project','refresh','open-site','preview-more','page-select','page-next','page-prev','page-more-trigger','mode-edit','block-library-open','element-tree','undo-visual','redo-visual']),'preview controls stay within their panel');
      trigger.click();
      assert(menu.open&&inside(menu.querySelector('.action-menu-content')),'page settings menu opens within preview');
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
      $('page-next').click();await wait(150);
      assert(visualEditor.page==='second.html','page navigation still updates the preview');
      $('page-prev').click();await wait(150);
      $('mode-edit').click();await wait(220);
      assert(!$('quick-insert-bar').hidden&&checkBounds(['add-text','add-image','add-block']),'editor keeps quick insertion within preview');
      assert(Math.abs($('add-text').offsetTop-$('add-block').offsetTop)<=1,'insertion actions are on one line');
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
    result.panels={chat:rect('project-heading'),preview:document.querySelector('.preview-panel').getBoundingClientRect().toJSON(),code:rect('code-dialog')};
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
    if(currentProject){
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
