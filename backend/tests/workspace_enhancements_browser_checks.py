"""Exercise workspace enhancements in the isolated Chrome fixture."""


def check_workspace_enhancements(driver, result):
    checks = driver.evaluate(r"""(async()=>{
      const checks={};
      async function wait(test, label){
        for(let i=0;i<90;i++){
          if(test())return;
          await new Promise(resolve=>setTimeout(resolve,60));
        }
        throw new Error('Timed out: '+label);
      }
      const projectId=currentProject.id;
      const files=()=>api('/api/projects/'+projectId+'/files').then(data=>data.files);
      const select=async(name,tag=null)=>{
        if($('outline-panel').hidden)$('element-tree').click();
        await wait(()=>siteTools.ready&&$('outline-list').children.length>0,'outline loaded');
        const node=siteTools.outline.find(item=>tag?item.tag===tag:item.name===name);
        $('outline-list').querySelector('button[data-node="'+node.id+'"]').click();
        await wait(()=>visualEditor.selection?.node_id===node.id&&!$('element-panel').hidden,'outline selection');
      };
      try{
        const source='<!doctype html><html><body><section id="qa-first"><h1 id="qa-heading">Original</h1><img src="qa-poster.png"></section><section id="qa-second"><a href="missing-neighbor.html">Broken link</a></section><section id="qa-third">Last</section></body></html>';
        const response=await api('/api/projects/'+projectId+'/source',{
          method:'POST',body:JSON.stringify({base_version_id:currentProject.version.id,files:{
            'index.html':source,'second.html':'<!doctype html><html><body><main>Other page</main></body></html>',
          }}),
        });
        renderProject(response);
        visualEditor.mode='edit';
        await visualEditor.go('index.html');
        if($('outline-panel').hidden)$('element-tree').click();
        await wait(()=>siteTools.ready&&siteTools.outline.some(node=>node.name==='qa-third'),'drag target');
        const nodeButton=name=>$('outline-list').querySelector('button[data-node="'+siteTools.outline.find(node=>node.name===name).id+'"]');
        const from=nodeButton('qa-first'),to=nodeButton('qa-third').parentElement;
        const before=currentProject.version.id;
        const dataTransfer=new DataTransfer();
        from.dispatchEvent(new DragEvent('dragstart',{bubbles:true,cancelable:true,dataTransfer}));
        const rect=to.getBoundingClientRect();
        const options={bubbles:true,cancelable:true,dataTransfer,clientY:rect.bottom-1};
        to.dispatchEvent(new DragEvent('dragover',options));
        checks['before dropping tree shows an insertion indicator']=to.dataset.drop==='after';
        to.dispatchEvent(new DragEvent('drop',options));
        await wait(()=>!busy&&currentProject.version.id!==before,'move save');
        let page=(await files())['index.html'];
        checks['drag moves selected section with its contents']=page.indexOf('qa-third')<page.indexOf('qa-first')&&page.includes('qa-heading');

        await select('qa-first');
        $('block-library-open').click();
        await wait(()=>$('block-library-dialog').open,'library opened');
        $('block-library-name').value='Обычная карточка';
        $('block-library-form').requestSubmit();
        await wait(()=>!busy&&$('block-library-list').textContent.includes('Обычная карточка'),'block saved');
        $('block-library-name').value='Связанная карточка';
        $('block-library-linked').checked=true;
        $('block-library-form').requestSubmit();
        await wait(()=>!busy&&!$('block-library-dialog').open,'source saved');
        await visualEditor.go('second.html');
        await select('', 'body');
        $('block-library-open').click();
        await wait(()=>$('block-library-list').textContent.includes('Связанная карточка'),'component listed');
        const linkedRow=[...$('block-library-list').children].find(row=>row.textContent.includes('Связанная карточка'));
        [...linkedRow.querySelectorAll('button')].find(button=>button.textContent==='Вставить связанную копию').click();
        await wait(()=>!busy&&!$('block-library-dialog').open,'instance inserted');
        await select('', 'h1');
        checks['linked copy offers navigation to the source']=!$('element-component-source').hidden;
        $('element-component-source').click();
        await wait(()=>visualEditor.page==='index.html'&&visualEditor.selection?.tag==='section','source opened');
        await select('qa-heading');
        $('element-text').value='Shared update';
        $('element-text').dispatchEvent(new Event('input'));
        const saving=currentProject.version.id;
        $('apply-visual-drafts').click();
        await wait(()=>!busy&&currentProject.version.id!==saving,'shared save');
        const updated=await files();
        checks['one save updates all linked pages']=updated['index.html'].includes('Shared update')&&updated['second.html'].includes('Shared update');

        $('check-site').click();
        await wait(()=>$('site-check-list').textContent.includes('Добавить alt'),'accessibility report');
        const row=[...$('site-check-list').children].find(item=>item.textContent.includes('index.html')&&item.textContent.includes('Добавить alt'));
        [...row.querySelectorAll('button')].find(button=>button.textContent==='Добавить alt').click();
        row.querySelector('input').value='Иллюстрация';
        row.querySelector('form').requestSubmit();
        await wait(()=>!busy&&!$('site-check-list').textContent.includes('Добавить alt')&&$('site-check-list').textContent.includes('missing-neighbor.html'),'alt fix refreshed');
        checks['report fix keeps dialog open and applies to linked copies']=$('site-check-dialog').open&&(await files())['second.html'].includes('alt="Иллюстрация"');
        const linkRow=[...$('site-check-list').children].find(item=>item.textContent.includes('missing-neighbor.html'));
        [...linkRow.querySelectorAll('button')].find(button=>button.textContent==='Заменить ссылку').click();
        await wait(()=>linkRow.querySelector('select')?.options.length>1,'page choices');
        linkRow.querySelector('select').value='second.html';
        linkRow.querySelector('form').requestSubmit();
        await wait(()=>!busy&&!$('site-check-list').textContent.includes('missing-neighbor.html'),'link fix refreshed');
        checks['report link fix changes only the selected destination']=(await files())['index.html'].includes('href="second.html"');
        $('site-check-cancel').click();

        $('history-project').click();
        await wait(()=>$('versions-list').querySelector('.version-card'),'history loaded');
        const cardsBefore=$('versions-list').children.length;
        [...$('versions-list').firstElementChild.querySelectorAll('button')].find(button=>button.textContent==='Имя версии').click();
        $('version-label-input').value='Перед редизайном';
        $('version-label-form').requestSubmit();
        await wait(()=>!busy&&!$('version-label-dialog').open,'named version stored');
        $('version-name-filter').value='редизайном';
        $('version-name-filter').dispatchEvent(new Event('input'));
        checks['version name is searchable without creating a version']=(
          $('versions-list').children.length===cardsBefore &&
          [...$('versions-list').children].filter(card=>!card.hidden).length===1 &&
          $('versions-list').firstElementChild.textContent.includes('Перед редизайном')
        );
      }catch(error){checks[String(error)]=false;}
      return checks;
    })()""")
    result['checks'].update(checks)
    result['errors'].extend(label for label, passed in checks.items() if not passed)
