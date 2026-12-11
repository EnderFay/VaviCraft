const versionTools={
  request:0,
  restoreTarget:null,
  labelTarget:null,
  el:id=>document.getElementById(id),
  sync(){
    const locked = busy || projectIsLocked() || !!previewVersion;
    this.el('undo-visual').disabled = locked || !currentProject?.version?.undo_version_id;
    this.el('redo-visual').disabled = locked || !currentProject?.version?.redo_version_id;
  },
  async undo(){return this.step('undo');},
  async step(direction){
    const version = currentProject?.version;
    if(busy||projectIsLocked()||previewVersion||!version?.[direction+'_version_id'])return;
    if(codeEditor.changed().length||visualEditor.hasDrafts()){notify('Сначала сохраните или отмените текущие правки.');return;}
    const id=currentProject.id,redo=direction==='redo';
    setBusy(true,redo?'Повторяем визуальную правку…':'Отменяем визуальную правку…');
    try {
      renderProject(await api(`/api/projects/${id}/${direction}-visual`,{method:'POST',body:JSON.stringify({base_version_id:version.id})}));
      notify(redo?'Визуальная правка повторена.':'Визуальная правка отменена.');
    }
    catch(error){notify(error.message);await refreshCurrentAfterError(id);}
    finally{setBusy(false);await loadProjects();}
  },
  async compare(version){
    if(busy||!currentProject?.version)return;
    this.clear();
    const projectId=currentProject.id,toVersion=currentProject.version.id,request=++this.request;
    this.el('compare-panel').hidden=false;this.el('compare-files').replaceChildren();this.el('compare-content').textContent='Загружаем сравнение…';
    this.el('compare-title').textContent=`Изменения: версия ${version.number} → текущая`;
    try{
      const data=await api(`/api/projects/${projectId}/compare?from_version=${version.id}&to_version=${toVersion}`);
      if(request!==this.request||currentProject?.id!==projectId||currentProject?.version?.id!==toVersion)return;
      this.el('compare-content').textContent=data.files.length?'Выберите файл для просмотра изменений.':'Исходники совпадают.';
      const kinds={added:'Добавлен',deleted:'Удалён',modified:'Изменён'};
      for(const file of data.files){
        const button=document.createElement('button');button.type='button';button.className='button';button.textContent=`${kinds[file.kind]}: ${file.path}`;
        button.addEventListener('click',()=>{
          this.el('compare-file-name').textContent=file.path;
          this.el('compare-content').textContent=file.diff||(file.kind==='modified'?'Изменились окончания строк.':'Файл пуст.');
          this.restoreTarget=file.kind==='added'?null:{projectId,toVersion,fromVersion:version.id,path:file.path};
          this.el('compare-restore-file').hidden=!this.restoreTarget;
          this.el('compare-restore-confirmation').hidden=true;
          this.el('compare-restore-status').textContent='';
        });
        this.el('compare-files').append(button);
      }
      this.el('compare-file-name').textContent='Исходники';
      this.el('compare-images').textContent=data.images.length?data.images.map(item=>`${kinds[item.kind]}: ${item.path}`).join('\n'):'Набор изображений совпадает.';
      if(data.files.length)this.el('compare-files').children[0].click();
    }catch(error){if(request===this.request)this.el('compare-content').textContent=error.message;}
  },
  clear(){
    this.request++;
    this.restoreTarget=null;
    this.el('compare-panel').hidden=true;
    this.el('compare-content').textContent='';
    this.el('compare-files').replaceChildren();
    this.el('compare-images').textContent='';
    this.el('compare-restore-file').hidden=true;
    this.el('compare-restore-confirmation').hidden=true;
    this.el('compare-restore-status').textContent='';
  },
  async restoreFile(){
    const target=this.restoreTarget;
    if(busy||!target||currentProject?.id!==target.projectId||currentProject?.version?.id!==target.toVersion)return;
    if(codeEditor.changed().length||visualEditor.hasDrafts()){
      this.el('compare-restore-status').textContent='Сначала сохраните или отмените текущие правки.';
      return;
    }
    setBusy(true,'Восстанавливаем файл…');
    try{
      const project=await api(`/api/projects/${target.projectId}/restore-file`,{method:'POST',body:JSON.stringify({
        source_version_id:target.fromVersion,base_version_id:target.toVersion,path:target.path,
      })});
      this.el('versions-dialog').close();
      renderProject(project);
      notify('Файл восстановлен. Действие можно отменить.');
    }catch(error){this.el('compare-restore-status').textContent=error.message;}
    finally{setBusy(false);}
  },
  filterHistory(){
    const query=this.el('version-name-filter').value.trim().toLowerCase();
    const cards=[...this.el('versions-list').querySelectorAll('.version-card')];
    let visible=0;
    for(const card of cards){
      card.hidden=!!query&&!card.dataset.versionLabel.toLowerCase().includes(query);
      if(!card.hidden)visible++;
    }
    this.el('version-filter-status').textContent=query&&cards.length&&!visible?'Версии с таким именем не найдены.':'';
  },
  openLabel(version,title,card){
    if(busy||!currentProject)return;
    this.labelTarget={project:currentProject.id,version,title,card};
    this.el('version-label-input').value=version.label||'';
    this.el('version-label-status').textContent='';
    this.el('version-label-dialog').showModal();
  },
  async saveLabel(event){
    event.preventDefault();
    const target=this.labelTarget;
    if(!target||busy||currentProject?.id!==target.project)return;
    const label=this.el('version-label-input').value.trim();
    setBusy(true,'Сохраняем имя версии…');
    try{
      const data=await api(`/api/projects/${target.project}/versions/${target.version.id}`,{
        method:'PATCH',body:JSON.stringify({label}),
      });
      target.version.label=data.label;
      target.card.dataset.versionLabel=data.label;
      target.title.firstChild.textContent=`Версия ${target.version.number}`+(data.label?' · '+data.label:'');
      this.el('version-label-dialog').close();
      this.filterHistory();
    }catch(error){this.el('version-label-status').textContent=error.message;}
    finally{setBusy(false);}
  },
  init(){
    this.el('undo-visual').addEventListener('click',()=>this.undo());
    this.el('redo-visual').addEventListener('click',()=>this.step('redo'));
    this.el('compare-close').addEventListener('click',()=>this.clear());
    this.el('compare-restore-file').addEventListener('click',()=>{
      if(!this.restoreTarget)return;
      this.el('compare-restore-path').textContent=this.restoreTarget.path;
      this.el('compare-restore-confirmation').hidden=false;
    });
    this.el('compare-restore-cancel').addEventListener('click',()=>{this.el('compare-restore-confirmation').hidden=true;});
    this.el('compare-restore-confirm').addEventListener('click',()=>this.restoreFile());
    this.el('version-name-filter').addEventListener('input',()=>this.filterHistory());
    this.el('version-label-form').addEventListener('submit',event=>this.saveLabel(event));
    this.el('version-label-close').addEventListener('click',()=>{if(!busy)this.el('version-label-dialog').close();});
    this.el('version-label-dialog').addEventListener('cancel',event=>{if(busy)event.preventDefault();});
    this.el('versions-dialog').addEventListener('close',()=>this.clear());
  },
};
