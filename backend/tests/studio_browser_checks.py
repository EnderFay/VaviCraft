"""Profile and fast insertion through the isolated Chrome workspace."""


def check_studio(driver, result):
    checks = driver.evaluate(r"""(async()=>{
      const checks={};
      async function wait(test,label){
        for(let step=0;step<85;step++){
          if(test())return;
          await new Promise(resolve=>setTimeout(resolve,60));
        }
        throw new Error('Timed out: '+label);
      }
      try {
        const original = user.name;
        const account = $('account-button');
        const menu = $('profile-menu');
        const gif = new File([Uint8Array.from(atob('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'),char=>char.charCodeAt(0))], 'qa-image.gif', {type:'image/gif'});
        checks['sign out starts hidden under the account button'] = menu.hidden && !$('logout').getClientRects().length;
        account.click();
        await wait(()=>!menu.hidden && $('profile-tokens').textContent.replace(/\s/g,'')==='1000000','profile menu and balance');
        const rect=menu.getBoundingClientRect();
        checks['profile fits in the viewport'] = rect.left>=0 && rect.right<=innerWidth && $('logout').getClientRects().length>0;
        checks['account is to the right of the theme control'] = account.getBoundingClientRect().right>$('theme-toggle').getBoundingClientRect().right;
        $('profile-help').click();
        checks['help opens from the profile'] = $('help-dialog').open && menu.hidden;
        $('help-close').click();
        account.click();
        $('profile-settings').click();
        $('profile-display-name').value='Алексей из QA';
        const photo = new DataTransfer();
        photo.items.add(gif);
        $('profile-photo-file').files = photo.files;
        $('profile-photo-file').dispatchEvent(new Event('change'));
        $('profile-form').requestSubmit();
        await wait(()=>!$('profile-dialog').open && $('account-label').textContent==='Алексей из QA','profile saved');
        const saved = (await api('/api/auth/me')).user;
        checks['name and photo persist on the server'] = saved.name==='Алексей из QA' && !!saved.avatar_version;
        const restore = await api('/api/auth/me',{method:'PATCH',body:JSON.stringify({name:original,avatar:null})});
        user = restore.user;
        renderAccount();

        $('mode-edit').click();
        await wait(()=>!$('quick-insert-bar').hidden && !!visualEditor.channel,'quick insert bar');
        const path = '/api/projects/'+currentProject.id;
        const html = ()=>api(path+'/files').then(data=>data.files['index.html']);
        async function insert(label){
          const previous = currentProject.version.id;
          $('quick-insert-form').requestSubmit();
          await wait(()=>!busy && currentProject.version.id!==previous && !$('quick-insert-bar').hidden,label);
        }
        $('add-text').click();
        $('quick-text').value='Заголовок без шаблона';
        $('quick-text-tag').value='h2';
        await insert('heading inserted');
        checks['heading inserted without selecting a block'] = (await html()).includes('>Заголовок без шаблона</h2>');
        const count = (await api(path+'/versions')).versions.length;
        $('add-image').click();
        const transfer = new DataTransfer();
        transfer.items.add(gif);
        if (innerWidth<600) $('quick-image-drop').dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:transfer}));
        else $('insert-dialog').dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:transfer}));
        checks['new image previews before insertion'] = !$('quick-image-picked').hidden;
        $('quick-image-alt').value='Фото из окна вставки';
        await insert('image inserted');
        checks['file and image markup save in one version'] = (await html()).includes('alt="Фото из окна вставки"') &&
          (await api(path+'/versions')).versions.length===count+1;
        $('add-image').click();
        await wait(()=>$('quick-image-library').querySelector('button'),'image library loaded');
        $('quick-image-library').querySelector('button').click();
        await insert('existing image inserted');
        checks['saved image can be reused'] = (await api(path+'/images')).images.length===1 &&
          (await html()).match(/src="images\/qa-image-[^"]+\.gif"/g)?.length===2;
        $('add-block').click();
        $('quick-block-kind').value='cards';
        await insert('cards inserted');
        checks['block can be added from toolbar'] = (await html()).includes('<h2>Карточки</h2>');

        $('element-tree').click();
        const node = siteTools.outline.find(item=>item.tag==='main');
        await wait(()=>siteTools.ready && $('outline-list').querySelector('button[data-node="'+node.id+'"]'),'block in tree');
        $('outline-list').querySelector('button[data-node="'+node.id+'"]').click();
        await wait(()=>visualEditor.selection?.tag==='main','block selected');
        for (const [id,value] of [['element-layout','grid'],['element-width','80'],['element-gap','20'],['element-shadow','soft']]) {
          $(id).closest('details').open=true;
          $(id).value=value;
          $(id).dispatchEvent(new Event('input'));
        }
        const previous=currentProject.version.id;
        $('apply-visual-drafts').click();
        await wait(()=>!busy && currentProject.version.id!==previous,'block styles saved');
        const source=await html();
        checks['block styling saves through visual drafts'] = source.includes('display: grid') && source.includes('width: 80%') &&
          source.includes('gap: 20px') && source.includes('box-shadow:');
        $('outline-close').click();
        account.click();
        if (innerWidth>=600) {
          $('logout').click();
          await wait(()=>!user && $('account-label').textContent==='Войти','sign out');
          account.click();
          checks['account button opens sign in after logout'] = $('auth-dialog').open && menu.hidden;
          $('close-auth').click();
        }
      } catch(error) {
        checks['completed workflow: '+error.message]=false;
      }
      return checks;
    })()""")
    result.setdefault('checks',{}).update(checks)
    result['errors'].extend(label for label,value in checks.items() if not value)
