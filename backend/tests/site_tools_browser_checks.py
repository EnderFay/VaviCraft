"""Check the new editor actions through the localhost UI in Chrome."""
import base64
from io import BytesIO
from zipfile import ZipFile


def check_project_styles(driver, result):
    checks = driver.evaluate("""(async () => {
      const checks = {};
      async function until(test) {
        for(let attempt=0;attempt<70;attempt++){
          if(test())return;
          await new Promise(resolve=>setTimeout(resolve,70));
        }
        throw new Error('Timeout waiting for '+String(test));
      }
      try {
        const id=currentProject.id, version=currentProject.version.id;
        const input=(key,value)=>{document.querySelector('[data-project-style="'+key+'"]').value=value;};
        $('project-styles-open').click();
        await until(()=>!$('palette-form').hidden);
        const panel=$('palette-dialog').getBoundingClientRect();
        checks['project style form fits the viewport and has project scope']=
          panel.left>=0 && panel.right<=innerWidth && panel.top>=0 && panel.bottom<=innerHeight &&
          $('palette-page-fields').hidden && !$('project-style-fields').disabled;
        for(const [key,value] of [['background','#f0eedd'],['text','#222222'],['accent','#385578']]){
          $('palette-'+key).value=value;
          $('palette-'+key).dispatchEvent(new Event('input'));
        }
        $('palette-font').value='arial';
        document.querySelector('[data-heading-size=h1]').value=42;
        for(const [key,value] of Object.entries({heading_font:'georgia',section_padding:24,gap:12,radius:14,shadow:'soft',button_style:'outline'})){
          input(key,value);
        }
        $('palette-form').requestSubmit();
        await until(()=>!busy && currentProject.version.id!==version && siteTools.ready);
        const {files}=await api('/api/projects/'+id+'/files');
        checks['all existing pages share the saved styles']=['index.html','second.html'].every(page=>
          files[page].includes('data-vavicraft-project-styles="1"') &&
          files[page].includes('--vavicraft-project-h1-size: 42px'));
        $('project-styles-open').click();
        await until(()=>!$('palette-form').hidden);
        checks['reopening restores the saved controls']=document.querySelector('[data-project-style=button_style]').value==='outline' &&
          document.querySelector('[data-project-style=gap]').value==='12' && $('palette-accent-enabled').checked;
        $('palette-cancel').click();
        await until(()=>$('site-frame').srcdoc.includes('--vavicraft-project-h1-size: 42px'));
      } catch(error) {
        checks[String(error)]=false;
      }
      return checks;
    })()""")
    if all(checks.values()):
        targets = driver.call('Target.getTargets')['targetInfos']
        target = next((item for item in targets if item['type']=='iframe' and item['url']=='about:srcdoc'),None)
        params = {'expression': """(() => {
            const heading=getComputedStyle(document.querySelector('h1'));
            const button=getComputedStyle(document.querySelector('button'));
            return [heading.fontSize,heading.fontFamily,button.borderRadius,button.borderTopColor,
                button.backgroundColor,getComputedStyle(document.body).backgroundColor];
        })()""", 'returnByValue': True}
        if target:
            session = driver.call('Target.attachToTarget',{'targetId':target['targetId'],'flatten':True})['sessionId']
        else:
            frame = driver.call('Page.getFrameTree')['frameTree']['childFrames'][0]['frame']
            params['contextId'] = driver.call('Page.createIsolatedWorld',{'frameId':frame['id'],'worldName':'global-styles-qa'})['executionContextId']
            session = None
        applied = driver.call('Runtime.evaluate',params,session_id=session).get('result',{}).get('value',[])
        checks['live preview renders shared typography and button styles'] = (
            len(applied)==6 and applied[0]=='42px' and 'Georgia' in applied[1] and
            applied[2:]==['14px','rgb(56, 85, 120)','rgba(0, 0, 0, 0)','rgb(240, 238, 221)'])
    result['checks'].update(checks)
    result['errors'].extend(label for label, passed in checks.items() if not passed)


def check_site_tools(driver, result):
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        archive.writestr('demo/index.html', '<title>Imported</title><p>Imported ZIP</p>')
        archive.writestr('demo/css/main.css', 'p { color: green }')
    encoded = base64.b64encode(stream.getvalue()).decode()
    checks = driver.evaluate(r"""(async () => {
      let checks = {};
      async function until(test) {
        for(let attempt=0;attempt<70;attempt++){
          if(test()) return;
          await new Promise(resolve=>setTimeout(resolve,70));
        }
        throw new Error('Timeout waiting for '+String(test));
      }
      try {
        const id=currentProject.id;
        const fixtureNode='invisible-qa-'+Date.now();
        const missingLink=fixtureNode+'.html';
        const accent=innerWidth<=600?'#456789':'#765432';
        const files=()=>api('/api/projects/'+id+'/files');
        const original=(await files()).files['index.html'];
        const source=original.replace('</body>', '<p id="'+fixtureNode+'" hidden>Скрытый элемент</p><a href="'+missingLink+'">Проверка</a></body>');
        const changed=await api('/api/projects/'+id+'/source', {method:'POST',body:JSON.stringify({
          base_version_id:currentProject.version.id, files:{'index.html':source}
        })});
        renderProject(changed);
        $('element-tree').click();
        await until(()=>siteTools.ready && $('outline-list').children.length>0);
        $('outline-filter').value=fixtureNode;
        $('outline-filter').dispatchEvent(new Event('input'));
        checks['tree searches saved HTML and includes hidden elements']=$('outline-list').children.length===1;
        $('outline-list').querySelector('button').click();
        await until(()=>!$('element-panel').hidden);
        checks['hidden element opens its settings']=$('element-text').value==='Скрытый элемент';
        $('element-structure').open=true;
        $('element-delete').click();
        checks['deletion asks for confirmation']=$('element-delete-dialog').open;
        $('element-delete-cancel').click();
        await new Promise(resolve=>setTimeout(resolve,100));
        checks['cancelling keeps element']=(await files()).files['index.html'].includes('id="'+fixtureNode+'"');
        $('element-delete').click();
        $('element-delete-confirm').click();
        await until(()=>!busy && currentProject.version.id!==changed.version.id);
        checks['confirmed removal deletes the correct element']=!(await files()).files['index.html'].includes('id="'+fixtureNode+'"');
        await restoreVersion(changed.version.id);
        checks['previous version restores deleted markup']=(await files()).files['index.html'].includes('id="'+fixtureNode+'"');
        if($('outline-panel').hidden)$('element-tree').click();
        await until(()=>siteTools.ready && $('outline-list').children.length>0);
        $('outline-filter').value=fixtureNode;
        $('outline-filter').dispatchEvent(new Event('input'));
        $('outline-list').querySelector('button').click();
        await until(()=>!$('element-panel').hidden);
        const beforeInsert=currentProject.version.id;
        $('insert-kind').value='pricing';
        $('element-insert').click();
        await until(()=>!busy && currentProject.version.id!==beforeInsert);
        checks['block library inserts editable template']=(await files()).files['index.html'].includes('Расширенный');
        $('site-palette').click();
        await until(()=>!$('palette-form').hidden);
        $('palette-accent').value=accent;
        $('palette-accent').dispatchEvent(new Event('input'));
        const beforePalette=currentProject.version.id;
        $('palette-form').requestSubmit();
        await until(()=>!busy && currentProject.version.id!==beforePalette);
        const themed=(await files()).files;
        checks['palette applies to selected pages']=themed['index.html'].includes('data-accent="'+accent+'"') && themed['second.html'].includes('data-accent="'+accent+'"');
        $('check-site').click();
        await until(()=>$('site-check-list').textContent.includes(missingLink));
        checks['export check shows missing links and allows download']=!$('site-check-download').disabled;
        const descriptionRow=()=>[...$('site-check-list').children].find(row=>
          row.firstElementChild.textContent.startsWith('index.html')&&row.textContent.includes('Добавить описание'));
        descriptionRow().querySelectorAll('button')[1].click();
        const seoForm=descriptionRow().querySelector('form');
        seoForm.querySelector('input').value='Описание студии и её проектов';
        seoForm.requestSubmit();
        await until(()=>!busy&&!$('site-check-undo').hidden&&!descriptionRow()&&
          $('site-check-list').textContent.includes(missingLink));
        checks['report saves and rechecks the SEO fix']=(await files()).files['index.html'].includes('Описание студии и её проектов');
        $('site-check-undo').click();
        await until(()=>!busy&&$('site-check-undo').hidden&&descriptionRow());
        checks['report undo restores the metadata issue and original source']=
          !(await files()).files['index.html'].includes('Описание студии и её проектов');
        $('site-check-cancel').click();

        const runtime=(await files()).files;
        const homepage=runtime['index.html'].replace('</body>',
          '<script>throw new Error("readiness-inline-error")<\/script>' +
          '<script>Promise.reject(new Error("readiness-rejection"))<\/script></body>');
        const second=runtime['second.html'].replace('</body>',
          '<style>@media(max-width:450px){.qa-wide{width:650px}}</style><div class="qa-wide">Wide</div>' +
          '<script>throw new Error("readiness-secondary-page")<\/script></body>');
        const readinessVersion=await api('/api/projects/'+id+'/source',{method:'POST',body:JSON.stringify({
          base_version_id:currentProject.version.id,files:{'index.html':homepage,'second.html':second}
        })});
        renderProject(readinessVersion);
        visualEditor.mode='test';
        await visualEditor.go('index.html');
        $('check-site').click();
        await until(()=>$('site-check-mobile-status').textContent.includes('2 из 2') &&
          $('site-check-js-list').textContent.includes('readiness-rejection'));
        const mobile=$('site-check-mobile-list');
        const js=$('site-check-js-list');
        checks['mobile scan measures the second page without visiting it']=mobile.children.length===1 &&
          mobile.textContent.includes('second.html') && mobile.textContent.includes('на 260 px');
        checks['JavaScript report contains startup errors and unhandled rejections only for opened pages']=
          js.textContent.includes('readiness-inline-error') && js.textContent.includes('readiness-rejection') &&
          !js.textContent.includes('readiness-secondary-page') && $('site-check-js-status').textContent.includes('1 из 2');
        mobile.querySelector('button').click();
        await until(()=>!$('site-check-dialog').open && visualEditor.page==='second.html' && siteTools.ready);
        checks['mobile issue opens the page at the measured width']=previewSize.width===390&&visualEditor.mode==='test';
        $('check-site').click();
        await until(()=>$('site-check-js-list').textContent.includes('readiness-secondary-page'));
        checks['clicking through adds JavaScript coverage for the newly opened page']=
          $('site-check-js-status').textContent.includes('2 из 2') && $('site-check-next-page').hidden;
        $('site-check-cancel').click();
        $('import-project').click();
        checks['import form opens']=$('import-dialog').open;
        const transfer=new DataTransfer();
        const bytes=Uint8Array.from(atob('ARCHIVE'),char=>char.charCodeAt(0));
        transfer.items.add(new File([bytes],'qa-site.zip',{type:'application/zip'}));
        $('import-file').files=transfer.files;
        $('import-file').dispatchEvent(new Event('change'));
        checks['import proposes an archive name']=$('import-name').value==='qa-site';
        $('import-form').requestSubmit();
        await until(()=>!busy && currentProject.id!==id);
        const imported=await api('/api/projects/'+currentProject.id+'/files');
        checks['import creates a stopped project with its files']=currentProject.status==='stopped' && imported.files['css/main.css']==='p { color: green }';
      } catch(error) {
        checks[String(error)]=false;
      }
      return checks;
    })()""".replace('ARCHIVE', encoded))
    result['checks'].update(checks)
    result['errors'].extend(label for label, passed in checks.items() if not passed)
