"""Exercise page operations and issue navigation through the browser UI."""


def check_page_management(driver, result):
    checks = driver.evaluate(r"""(async () => {
      const checks = {};
      async function until(test) {
        for(let attempt=0;attempt<70;attempt++){
          if(test()) return;
          await new Promise(resolve=>setTimeout(resolve,70));
        }
        throw new Error('Timeout waiting for '+String(test));
      }
      try {
        const id = currentProject.id;
        const name = 'page-' + Date.now();
        const old = 'pages/' + name + '.html';
        const renamed = 'pages/' + name + '-renamed.html';
        const copy = 'pages/' + name + '-copy.html';
        const getFiles = () => api('/api/projects/'+id+'/files');
        async function pageAction(action, source, path) {
          $('manage-pages').click();
          await until(()=>!$('pages-form').hidden);
          $('manage-page-source').value = source;
          $('page-action').value = action;
          $('page-action').dispatchEvent(new Event('change'));
          if (action==='delete') {
            await until(()=>!$('pages-delete-note').disabled);
            checks['deletion lists inbound links before confirmation']=$('pages-references').textContent.includes('index.html');
            $('pages-confirm').checked = true;
          } else $('manage-page-new').value = path;
          const before = currentProject.version.id;
          $('pages-form').requestSubmit();
          await until(()=>!busy && currentProject.version.id!==before);
        }
        await pageAction('create','index.html',old);
        checks['page manager creates a nested page and navigates to it']=visualEditor.page===old;
        const files=(await getFiles()).files;
        const source=files['index.html'].replace('</body>', '<a id="'+name+'" href="'+old+'#bio">QA link</a></body>');
        renderProject(await api('/api/projects/'+id+'/source', {method:'POST',body:JSON.stringify({
          base_version_id: currentProject.version.id,
          files: {'index.html': source,'styles.css':'/* QA */\na{background:url(no-'+name+'.png)}'}
        })}));
        await pageAction('rename',old,name+'-renamed.html');
        checks['renaming updates the link and preserves its fragment']=(await getFiles()).files['index.html'].includes(renamed+'#bio');
        await pageAction('duplicate',renamed,name+'-copy.html');
        checks['duplicating creates a second saved page']=Object.hasOwn((await getFiles()).files,copy);

        $('manage-pages').click();
        await until(()=>!$('pages-form').hidden);
        $('manage-page-source').value='index.html';
        $('pages-share').click();
        await until(()=>$('shared-dialog').open);
        Array.from($('shared-targets').querySelectorAll('input')).find(item=>item.value===copy).checked=true;
        const beforeShared=currentProject.version.id;
        $('shared-form').requestSubmit();
        await until(()=>!busy && currentProject.version.id!==beforeShared);
        const html=(await getFiles()).files[copy];
        checks['common header and footer are applied and links rebased']=html.includes('<header>') && html.includes('<footer>') && html.includes('href="../index.html"');

        await pageAction('delete',renamed);
        checks['deletion removes the selected page']=!Object.hasOwn((await getFiles()).files,renamed);
        await versionTools.undo();
        await versionTools.undo();
        checks['two undo steps restore the page and remove the copied header']=Object.hasOwn((await getFiles()).files,renamed) && !(await getFiles()).files[copy].includes('<header>');
        $('redo-visual').click();
        await until(()=>!busy);
        $('redo-visual').click();
        await until(()=>!busy);
        checks['two redo steps reapply the shared markup and deletion']=!Object.hasOwn((await getFiles()).files,renamed) && (await getFiles()).files[copy].includes('<header>');

        $('check-site').click();
        await until(()=>$('site-check-list').textContent.includes(renamed+'#bio'));
        Array.from($('site-check-list').children).find(issue=>issue.textContent.includes(renamed+'#bio')).querySelector('button').click();
        await until(()=>!$('element-panel').hidden && visualEditor.selection?.tag==='a');
        checks['report opens the broken link in the visual editor']=$('element-link').value===renamed+'#bio';
        $('check-site').click();
        await until(()=>$('site-check-list').textContent.includes('no-'+name+'.png'));
        Array.from($('site-check-list').children).find(issue=>issue.textContent.includes('no-'+name+'.png')).querySelector('button').click();
        await until(()=>$('file-content').querySelector('mark'));
        checks['report opens stylesheet with exact source line highlighted']=$('file-name').textContent==='styles.css' && $('file-content').querySelector('mark').textContent.includes('no-'+name+'.png');
        $('site-tab').click();
        $('manage-pages').click();
        await until(()=>!$('pages-form').hidden);
        checks['page management fits the viewport']=$('pages-dialog').getBoundingClientRect().right<=innerWidth && document.documentElement.scrollWidth<=innerWidth+1;
      } catch(error) { checks[String(error)] = false; }
      return checks;
    })()""")
    result['checks'].update(checks)
    result['errors'].extend(name for name, passed in checks.items() if not passed)
