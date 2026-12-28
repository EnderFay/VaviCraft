function readImage(file) {
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result.split(',')[1]);
    reader.onerror=()=>reject(new Error('Не удалось прочитать файл.'));
    reader.readAsDataURL(file);
  });
}

const projectImages={
  request:0,context:null,target:null,
  el:id=>document.getElementById(id),
  sync(){
    this.el('images-project').disabled=busy||!currentProject?.version;
    const version=previewVersion?.id||currentProject?.version?.id;
    if(this.el('images-dialog').open&&(this.context?.projectId!==currentProject?.id||this.context?.versionId!==version))this.load();
    this.el('image-upload').disabled=busy||projectIsLocked()||!!previewVersion||!currentProject?.version;
    this.el('close-images').disabled=busy;
    this.el('image-list').querySelectorAll?.('.image-change-action').forEach(button=>{button.disabled=busy||projectIsLocked()||!!previewVersion;});
  },
  async open(target=null){if(busy||!currentProject?.version)return;this.target=target;this.el('images-title').textContent=target?'Выберите новое изображение':'Изображения проекта';this.el('images-dialog').showModal();await this.load();},
  async load(){
    const projectId=currentProject?.id,versionId=previewVersion?.id||currentProject?.version?.id,request=++this.request;
    this.context={projectId,versionId};this.el('image-list').replaceChildren();this.el('image-error').hidden=true;
    if(!user||!versionId){this.el('images-dialog').close();return;}
    this.el('image-status').textContent='Загружаем изображения…';this.sync();
    try{
      const data=await api(`/api/projects/${projectId}/images?version_id=${versionId}`);
      if(request!==this.request||currentProject?.id!==projectId)return;
      this.el('image-status').textContent=data.images.length?`Изображений: ${data.images.length}. Путь указан от корня сайта; HTML-вставка учитывает выбранную страницу.`:'Изображений пока нет. Загрузите первое.';
      data.images.forEach((item,index)=>{
        const card=document.createElement('article');card.className='image-card';
        const image=document.createElement('img');image.alt=item.path;image.loading=index<6?'eager':'lazy';image.src=`/api/projects/${projectId}/image?version_id=${versionId}&path=${encodeURIComponent(item.path)}`;
        const path=document.createElement('input');path.readOnly=true;path.value=item.path;path.setAttribute('aria-label','Путь изображения');path.addEventListener('click',()=>path.select());
        const size=document.createElement('small');size.textContent=`${Math.ceil(item.size/1000)} КБ`;
        const actions=document.createElement('div');actions.className='image-card-actions';
        for(const [label,html] of [['Копировать путь',false],['HTML-вставка',true]]){
          const button=document.createElement('button');button.className='button';button.type='button';button.textContent=label;
          button.addEventListener('click',async()=>{
            const depth=visualEditor.page.split('/').length-1,relative='../'.repeat(depth)+item.path.split('/').map(encodeURIComponent).join('/');
            const text=html?`<img src="${relative}" alt="">`:item.path;
            try{await navigator.clipboard.writeText(text);notify(html?'HTML-вставка скопирована':'Путь скопирован');}
            catch(_){path.value=text;path.focus();path.select();notify('Выделено для копирования: нажмите Ctrl+C');}
          });actions.append(button);
        }
        if(!this.target && !previewVersion && typeof pulse!=='undefined'){
          const mention=document.createElement('button');
          mention.type='button';mention.className='button image-change-action image-mention';
          mention.textContent='В чат';mention.title='Добавить путь к изображению в запрос';
          mention.disabled=busy||projectIsLocked();
          mention.onclick=()=>pulse.mentionImage(item.path,image.src);
          actions.append(mention);
        }
        if(this.target){
          const choose=document.createElement('button');choose.type='button';choose.className='button image-change-action';choose.textContent='Использовать';
          choose.addEventListener('click',()=>this.choose(item.path));actions.append(choose);
        }
        const remove=document.createElement('button');remove.type='button';remove.className='button danger-link image-change-action';remove.textContent='Удалить';
        remove.disabled=busy||projectIsLocked()||!!previewVersion;
        remove.addEventListener('click',()=>{
          if(busy||previewVersion)return;
          if(codeEditor.changed().length){this.error('Сначала сохраните или отмените черновики кода.');return;}
          const confirmation=document.createElement('div');confirmation.className='image-confirm';
          const warning=document.createElement('p');warning.textContent=item.references?.length?`Используется в: ${item.references.join(', ')}. После удаления ссылки перестанут работать. Удалить?`:'Удалить изображение из текущей версии? Динамические ссылки JavaScript могут быть не обнаружены.';
          const yes=document.createElement('button');yes.type='button';yes.className='button danger-button image-change-action';yes.textContent='Да, удалить';yes.addEventListener('click',()=>this.remove(item.path));
          const no=document.createElement('button');no.type='button';no.className='button';no.textContent='Отмена';no.addEventListener('click',()=>confirmation.remove());
          confirmation.append(warning,yes,no);card.querySelector?.('.image-confirm')?.remove();card.append(confirmation);
        });actions.append(remove);
        card.append(image,path,size,actions);this.el('image-list').append(card);
      });
    }catch(error){if(request===this.request){this.el('image-status').textContent='';this.error(error.message);}}
  },
  error(message){this.el('image-error').textContent=message;this.el('image-error').hidden=false;},
  async choose(path){
    const target=this.target;
    if(busy||projectIsLocked()||previewVersion||!target)return;
    if(codeEditor.changed().length){this.error('Сначала сохраните или отмените черновики кода.');return;}
    if(target.projectId!==currentProject?.id||target.versionId!==currentProject?.version?.id){this.error('Версия изменилась. Выберите элемент на странице заново.');return;}
    const error=visualEditor.stageImage(target,path);
    if(error)this.error(error);
    else this.el('images-dialog').close();
  },
  async remove(path){
    if(visualEditor.guardDrafts?.())return;
    if(busy||projectIsLocked()||previewVersion||!this.context)return;
    if(codeEditor.changed().length){this.error('Сначала сохраните или отмените черновики кода.');return;}
    const context=this.context;setBusy(true,'Удаляем изображение…');
    try{
      const project=await api(`/api/projects/${context.projectId}/images`,{method:'DELETE',body:JSON.stringify({base_version_id:context.versionId,path,confirm_used:true})});
      this.target=null;renderProject(project);notify('Изображение удалено. Предыдущие версии сохранены.');
    }catch(error){await refreshCurrentAfterError(context.projectId);this.error(error.message);}
    finally{setBusy(false);await loadProjects();}
  },
  async upload(){
    if(visualEditor.guardDrafts?.())return;
    const input=this.el('image-upload'),file=input.files?.[0];input.value='';
    if(!file||busy||projectIsLocked()||previewVersion||!currentProject?.version)return;
    if(codeEditor.changed().length){this.error('Сначала сохраните или отмените черновики в редакторе кода, затем загрузите изображение.');return;}
    if(file.size>5_000_000||!file.size){this.error('Выберите непустое изображение до 5 МБ.');return;}
    const projectId=currentProject.id,versionId=currentProject.version.id;
    setBusy(true,'Загружаем изображение…');this.el('image-error').hidden=true;
    try{
      const encoded=await readImage(file);
      const data=await api(`/api/projects/${projectId}/images`,{method:'POST',body:JSON.stringify({base_version_id:versionId,name:file.name,content:encoded})});
      if(this.target?.versionId===versionId)this.target.versionId=data.project.version.id;
      renderProject(data.project);notify(this.target?'Изображение добавлено. Нажмите «Использовать».':'Изображение добавлено. Добавьте путь в чат или скопируйте HTML-вставку.');
    }catch(error){await refreshCurrentAfterError(projectId);this.error(error.message);}
    finally{setBusy(false);await loadProjects();}
  },
  init(){
    this.el('images-project').addEventListener('click',()=>this.open());
    this.el('close-images').addEventListener('click',()=>{if(!busy)this.el('images-dialog').close();});
    this.el('image-upload').addEventListener('change',()=>this.upload());
    this.el('images-dialog').addEventListener('cancel',event=>{if(busy)event.preventDefault();});
    this.el('images-dialog').addEventListener('close',()=>{this.request++;this.context=null;this.target=null;this.el('image-list').replaceChildren();this.el('image-upload').value='';});
  },
};
