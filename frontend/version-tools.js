const versionTools={
  request:0,
  restoreTarget:null,
  comparison:null,
  snapshotRequest:null,
  labelTarget:null,
  el:id=>document.getElementById(id),
  sync(){
    const locked=busy||projectIsLocked()||!!previewVersion||visualEditor.mode!=='edit';
    this.el('undo-visual').disabled=locked||!visualEditor.undoEdits.length;
    this.el('redo-visual').disabled=locked||!visualEditor.redoEdits.length;
  },
  openDelete(version){
    if(busy||projectIsLocked()||!currentProject||version.is_active)return;
    this.deleteTarget={projectId:currentProject.id,version};
    this.el('delete-version-name').textContent='Версия '+version.number+(version.label?' · '+version.label:'');
    this.el('delete-version-error').textContent='';
    this.el('delete-version-dialog').showModal();
  },
  async deleteVersion(){
    const target=this.deleteTarget;
    if(busy||!target||currentProject?.id!==target.projectId)return;
    const dialog=this.el('delete-version-dialog'), confirm=this.el('confirm-version-delete');
    setBusy(true,'Удаляем версию…',false);
    confirm.disabled=true;
    let deleted=false;
    try{
      const project=await api('/api/projects/'+target.projectId+'/versions/'+target.version.id,{method:'DELETE'});
      if(previewVersion?.id===target.version.id)renderProject(project);
      dialog.close();
      this.clear();
      deleted=true;
    } catch(error) {
      this.el('delete-version-error').textContent=error.message;
    } finally {
      confirm.disabled=false;
      setBusy(false);
    }
    if(deleted)await loadVersionHistory();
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
      const visual=this.el('visual-compare');
      if(visual && data.pages?.length){
        this.comparison={projectId,before:version.id,after:toVersion};
        const pages=this.el('compare-page');
        pages.replaceChildren(...data.pages.map(page=>new Option(page,page)));
        pages.value=data.pages.includes(visualEditor.page)?visualEditor.page:data.pages[0];
        visual.hidden=false;
      }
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
  clearSnapshots(){
    this.snapshotRequest?.abort();
    this.snapshotRequest=null;
    for(const side of ['before','after']){
      const frame=this.el('snapshot-'+side);
      frame.hidden=true;
      frame.removeAttribute('srcdoc');
      this.el('snapshot-'+side+'-status').textContent='';
    }
  },
  async showSnapshots(){
    const comparison=this.comparison;
    if(!comparison||!this.el('visual-compare').open)return;
    this.clearSnapshots();
    const controller=new AbortController();
    this.snapshotRequest=controller;
    const page=encodeURIComponent(this.el('compare-page').value);
    const load=async side=>{
      const frame=this.el('snapshot-'+side),status=this.el('snapshot-'+side+'-status');
      status.textContent='Загружаем страницу…';
      try{
        const data=await api('/api/projects/'+comparison.projectId+'/versions/'+comparison[side]+'/snapshot?page='+page,
          {signal:controller.signal});
        if(controller.signal.aborted)return;
        frame.srcdoc=data.html;
        frame.hidden=false;
        status.textContent=data.limited?'Часть ресурсов недоступна в статическом виде.':'';
      }catch(error){
        if(!controller.signal.aborted)status.textContent=error.status===404?'Страницы нет в этой версии.':error.message;
      }
    };
    await Promise.all(['before','after'].map(load));
  },
  clear(){
    const visual=this.el('visual-compare');
    if(visual){
      this.comparison=null;
      visual.open=false;
      visual.hidden=true;
      this.clearSnapshots();
    }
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
      notify('Файл восстановлен.');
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
    document.addEventListener('keydown',event=>{
      if(event.defaultPrevented||event.isComposing||event.repeat||event.altKey||
        !(event.ctrlKey||event.metaKey)||!currentProject||document.querySelector('dialog[open]'))return;
      if(event.code==='KeyS'&&!event.shiftKey){
        event.preventDefault();
        if(codeEditor.changed().length&&(event.target.closest?.('#code-form')||!visualEditor.hasDrafts()))codeEditor.save(event);
        else visualEditor.save();
      }else if(event.code==='KeyZ'&&
        !event.target.closest?.('textarea,input:not([type]),input[type=text],input[type=search],input[type=url],[contenteditable]:not([contenteditable=false])')){
        event.preventDefault();
        visualEditor.stepDraft(event.shiftKey);
      }
    });
    this.el('undo-visual').addEventListener('click',()=>visualEditor.stepDraft(false));
    this.el('redo-visual').addEventListener('click',()=>visualEditor.stepDraft(true));
    this.el('confirm-version-delete').addEventListener('click',()=>this.deleteVersion());
    this.el('cancel-version-delete').addEventListener('click',()=>{if(!busy)this.el('delete-version-dialog').close();});
    this.el('delete-version-dialog').addEventListener('cancel',event=>{if(busy)event.preventDefault();});
    this.el('delete-version-dialog').addEventListener('close',()=>{this.deleteTarget=null;});
    this.el('visual-compare')?.addEventListener('toggle',event=>{
      if(event.target.open)this.showSnapshots();
      else this.clearSnapshots();
    });
    this.el('compare-page')?.addEventListener('change',()=>this.showSnapshots());
    this.el('versions-dialog').addEventListener('close',()=>this.clear());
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
