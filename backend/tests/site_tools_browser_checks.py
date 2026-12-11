"""Check the new editor actions through the localhost UI in Chrome."""
import base64
from io import BytesIO
from zipfile import ZipFile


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
        await versionTools.undo();
        checks['undo restores deleted markup']=(await files()).files['index.html'].includes('id="'+fixtureNode+'"');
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
