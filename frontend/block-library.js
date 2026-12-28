const blockLibrary = {
  request: 0,

  sync(){
    $('block-library-open').disabled=busy||projectIsLocked()||!!previewVersion||!currentProject?.version;
    $('block-library-close').disabled=busy;
    $('block-library-capture').disabled=busy;
  },

  async open(){
    if($('block-library-open').disabled||visualEditor.guardDrafts())return;
    const context=visualEditor.context;
    const node=visualEditor.selection;
    $('block-library-dialog').showModal();
    $('block-library-name').value='';
    $('block-library-linked').checked=false;
    $('block-library-form').hidden=!node||node.tag==='body';
    $('block-library-status').textContent=node?'Вставка после выбранного элемента. Для body блок добавляется в конец страницы.':'Выберите элемент или body в дереве, чтобы вставить блок.';
    await this.load(context);
  },

  async load(context){
    const request=++this.request;
    $('block-library-list').replaceChildren();
    try{
      const data=await api(`/api/projects/${context.projectId}/blocks?version_id=${context.versionId}`);
      if(request!==this.request||!$('block-library-dialog').open)return;
      const formRow=document.createElement('li');
      const formTitle=document.createElement('strong');
      formTitle.textContent='Форма заявки';
      const insertForm=document.createElement('button');
      insertForm.type='button';
      insertForm.className='button';
      insertForm.textContent='Вставить форму';
      insertForm.disabled=!visualEditor.selection;
      insertForm.addEventListener('click',()=>{
        $('block-library-dialog').close();
        workspaceTools.structure('insert',false,'contact-form');
      });
      formRow.append(formTitle,insertForm);
      $('block-library-list').append(formRow);
      const items=[...data.blocks.map(block=>({...block,linked:false})),...data.components.map(block=>({...block,linked:true}))];
      for(const item of items){
        const row=document.createElement('li');
        const heading=document.createElement('strong');
        heading.textContent=item.label;
        const type=document.createElement('span');
        type.textContent=item.linked?'Связанный компонент · '+item.page:'Свой блок';
        row.append(heading,type);
        const insert=document.createElement('button');
        insert.type='button';
        insert.className='button';
        insert.textContent=item.linked?'Вставить связанную копию':'Вставить блок';
        insert.disabled=!visualEditor.selection;
        insert.addEventListener('click',()=>this.place(item));
        row.append(insert);
        if(item.linked){
          const replace=document.createElement('button');
          replace.type='button';
          replace.className='button';
          replace.textContent='Заменить выбранный';
          replace.disabled=!visualEditor.selection||visualEditor.selection.tag==='body';
          replace.addEventListener('click',()=>this.place(item,true));
          row.append(replace);
          const source=document.createElement('button');
          source.type='button';
          source.className='button';
          source.textContent='Открыть источник';
          source.addEventListener('click',()=>this.openSource(item.id,item));
          row.append(source);
        }
        $('block-library-list').append(row);
      }
    }catch(error){$('block-library-status').textContent=error.message;}
  },

  async openSource(identifier,known=null){
    if(busy||visualEditor.guardDrafts())return;
    const context=visualEditor.context;
    try{
      const source=known||(await api(`/api/projects/${context.projectId}/blocks?version_id=${context.versionId}`)).components.find(item=>item.id===identifier);
      if(!source)throw new Error('Источник компонента не найден в этой версии.');
      $('block-library-dialog').close();
      await siteTools.openIssue({file:source.page,node_id:source.node_id},context.projectId,context.versionId);
    }catch(error){notify(error.message);}
  },

  async capture(event){
    event.preventDefault();
    const context=visualEditor.context,node=visualEditor.selection;
    const label=$('block-library-name').value.trim();
    if(busy||!node||!label||visualEditor.guardDrafts())return;
    const linked=$('block-library-linked').checked;
    if(linked&&codeEditor.changed().length){
      $('block-library-status').textContent='Сохраните или отмените черновик кода.';
      return;
    }
    setBusy(true,'Сохраняем блок…');
    try{
      const result=await api(`/api/projects/${context.projectId}/blocks`,{method:'POST',body:JSON.stringify({
        base_version_id:context.versionId,page:visualEditor.page,node_id:node.node_id,label,linked,
      })});
      if(result.project){
        $('block-library-dialog').close();
        renderProject(result.project);
        notify('Источник компонента сохранён.');
      }else{
        $('block-library-name').value='';
        $('block-library-status').textContent='Блок добавлен в библиотеку.';
        await this.load(context);
      }
    }catch(error){$('block-library-status').textContent=error.message;}
    finally{setBusy(false);}
  },

  async place(item,replace=false){
    const context=visualEditor.context,node=visualEditor.selection;
    if(busy||!node||visualEditor.guardDrafts())return;
    if(codeEditor.changed().length){
      $('block-library-status').textContent='Сохраните или отмените черновик кода.';
      return;
    }
    setBusy(true,'Вставляем блок…');
    try{
      const project=await api(`/api/projects/${context.projectId}/blocks/place`,{method:'POST',body:JSON.stringify({
        base_version_id:context.versionId,page:visualEditor.page,node_id:node.node_id,block_id:item.id,linked:item.linked,replace,
      })});
      $('block-library-dialog').close();
      renderProject(project);
      notify(item.linked?'Связанная копия вставлена.':'Блок вставлен.');
    }catch(error){$('block-library-status').textContent=error.message;}
    finally{setBusy(false);}
  },

  init(){
    $('block-library-open').addEventListener('click',()=>this.open());
    $('element-library-open').addEventListener('click',()=>this.open());
    $('element-component-source').addEventListener('click',()=>this.openSource(visualEditor.selection?.component_id));
    $('block-library-close').addEventListener('click',()=>{if(!busy)$('block-library-dialog').close();});
    $('block-library-dialog').addEventListener('cancel',event=>{if(busy)event.preventDefault();});
    $('block-library-form').addEventListener('submit',event=>this.capture(event));
  },
};
