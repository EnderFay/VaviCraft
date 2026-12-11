// DOM-independent smoke checks of the real frontend provider/request handlers.
const assert = require('assert').strict;
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const root = path.resolve(__dirname, '..');
class Element {
  constructor() { this.value = ''; this.children = []; this.disabled = false; this.hidden = false; this.handlers = {}; this.dataset = {}; this.classList = {toggle(){},add(){},remove(){}}; }
  addEventListener(name, handler) { const previous=this.handlers[name];this.handlers[name]=previous?(...args)=>Promise.all([previous(...args),handler(...args)]):handler; }
  append(...items) { this.children.push(...items); }
  add(item) { this.children.push(item); }
  replaceChildren(...items) { this.children = items; }
  setAttribute(name, value) { this[name] = value; }
  removeAttribute(name) { delete this[name]; }
  contains(target) { return this===target||this.children.some(child=>child?.contains?.(target)); }
  getBoundingClientRect() { return {left:20,top:20,right:320,bottom:420}; }
  focus() {}
  click() { this.clicked = true; return this.handlers.click?.(); }
  remove() { this.removed = true; }
  close() { this.open = false; }
  showModal() { this.open = true; }
}
async function main() {
  const elements = new Map([...fs.readFileSync(path.join(root, 'index.html'), 'utf8').matchAll(/id="([^"]+)"/g)].map(match => [match[1], new Element()]));
  const element = id => { assert.ok(elements.has(id), `Missing HTML element ${id}`); return elements.get(id); };
  const requests = [];
  const removedStorageKeys=[];
  const frameMessages=[];
  element('site-frame').contentWindow={postMessage:message=>frameMessages.push(message)};
  const windowHandlers={};
  const documentHandlers={};
  const downloads = [];
  class BrowserURL extends URL { static createObjectURL() { return 'blob:test-export'; } static revokeObjectURL() {} }
  let delayOllama;
  const response = data => ({ok: true, json: async () => JSON.parse(JSON.stringify(data))});
  const managed = {id:'saved',name:'Saved',provider:'gigachat',model:'GigaChat',messages:[],status:'ready',version:{id:2}};
  const project = {id: 'project1', name: 'Example', provider:'gigachat', model:'GigaChat', messages:[], status:'ready',version:null};
  const context = vm.createContext({
    window:{addEventListener:(name,handler)=>{windowHandlers[name]=handler;}},crypto:{randomUUID:()=>require('crypto').randomBytes(16).toString('hex')},
    document: {body:{appendChild: node => downloads.push(node)},addEventListener:(name,handler)=>documentHandlers[name]=handler,getElementById: element, querySelectorAll: () => [], createElement: () => new Element(), createTextNode: text => text},
    Option: class { constructor(text, value) { this.text = text; this.value = value; } },
    URL: BrowserURL, TextEncoder: require('util').TextEncoder, AbortController: class { constructor() { this.signal = {}; } abort() {} }, console,
    localStorage: {getItem: () => null, setItem(){}, removeItem:key=>removedStorageKeys.push(key)},
    setTimeout: () => 0, clearTimeout(){},
    fetch: async (url, options) => {
      requests.push({url, options});
      if (url === '/api/auth/me') return response({user:{id:'u1',name:'Test',email:'test@example.invalid'}});
      if (url === '/api/projects') return response({projects:[]});
      if (url.startsWith('/api/models')) {
        const provider = new URL(url, 'http://localhost').searchParams.get('provider');
        if (provider === 'ollama' && delayOllama) return delayOllama;
        const model = provider === 'gigachat' ? 'GigaChat' : 'phi3:mini';
        return response({models:[model],default_model:model,is_demo:false});
      }
      if (url.startsWith('/api/projects/saved/download')) return {ok:true, blob:async () => Buffer.from('test zip')};
      if (url.startsWith('/api/projects/saved/files')) return response({version_id:Number(new URL(url,'http://localhost').searchParams.get('version_id')||managed.version.id),files:{'index.html':'<script>window.secret = 1</script>','style.css':'body { color: red; }'}});
      if (url.includes('/editor?')) {
        const query=new URL(url,'http://localhost').searchParams;
        return response({version_id:Number(query.get('version_id')),page:query.get('page'),pages:[{path:'index.html',title:'Главная'},{path:'second.html',title:'Вторая'}],design:{},html:'<html><head><title>Test</title></head><body><button data-vavicraft-node="3">Hello</button></body></html>'});
      }
      if (url === '/api/projects/saved/usage') return response({summary:{total_tokens:30,requests:2,unknown_requests:1},legacy_versions:1,by_model:[{provider:'gigachat',model:'GigaChat',total_tokens:30}],requests:[{provider:'gigachat',model:'GigaChat',status:'failed',created_at:100,usage_state:'unknown',input_tokens:null,output_tokens:null,total_tokens:null,prompt:'Test'}]});
      if (url === '/api/projects/project1') return response(project);
      if (url === '/api/projects/saved') {
        if (options.method === 'PATCH') managed.name = JSON.parse(options.body).name;
        if (options.method === 'DELETE') return response({status:'deleted'});
        return response(managed);
      }
      if (url === '/api/projects/saved/stop') { managed.status='stopped'; return response(managed); }
      if (url === '/api/projects/saved/design') { const design=JSON.parse(options.body); managed.version={...managed.version,id:3,design:{background:design.background,font:design.font,radius:design.radius}}; return response(managed); }
      if (url === '/api/projects/saved/elements') {managed.version={...managed.version,id:4};return response(managed);}
      if (url === '/api/projects/saved/source') {managed.version={...managed.version,id:5};return response(managed);}
      if (url === '/api/projects/saved/deploy') { managed.status='ready'; managed.version.deployment={url:'http://localhost:45678'}; return response(managed); }
      if (url === '/api/projects/saved/versions') return response({versions:[
        {id:2,number:2,is_active:managed.version.id===2,model:'GigaChat',provider:'gigachat',created_at:100,prompt:'Second'},
        {id:1,number:1,is_active:managed.version.id===1,model:'GigaChat',provider:'gigachat',created_at:90,prompt:'First'},
      ]});
      if (url === '/api/projects/saved/versions/1/preview') return response({version_id:1,deployment:{url:'http://localhost:34567'}});
      if (url === '/api/projects/saved/versions/1/restore') { managed.version={id:1,deployment:{url:'http://localhost:34567'}}; return response(managed); }
      if (url === '/api/projects/generate') return response(project);
      throw new Error(`Unexpected URL ${url}`);
    },
  });
  vm.runInContext(fs.readFileSync(path.join(root,'editor.js'),'utf8'),context);
  vm.runInContext(fs.readFileSync(path.join(root,'code-editor.js'),'utf8'),context);
  await vm.runInContext(fs.readFileSync(path.join(root, 'app.js'), 'utf8'), context);
  await vm.runInContext('appReady',context);
  assert.equal(element('model-select').value, 'phi3:mini');
  element('project-more').open=true;documentHandlers.click({target:element('prompt')});assert.equal(element('project-more').open,false);
  element('preview-more').open=true;documentHandlers.keydown({key:'Escape'});assert.equal(element('preview-more').open,false);
  const backdropEvent=(dialog,x=400,y=100,target=dialog)=>({target,button:0,clientX:x,clientY:y,preventDefault(){},stopPropagation(){}});
  for(const id of ['project-drawer','auth-dialog','rename-dialog','delete-dialog','versions-dialog','design-dialog','usage-dialog']){
    const dialog=element(id);dialog.showModal();
    await dialog.handlers.pointerdown(backdropEvent(dialog,30));await dialog.handlers.click(backdropEvent(dialog,30));assert.equal(dialog.open,true);
    await dialog.handlers.pointerdown(backdropEvent(dialog,30));await dialog.handlers.click(backdropEvent(dialog));assert.equal(dialog.open,true);
    vm.runInContext('busy=true',context);
    await dialog.handlers.pointerdown(backdropEvent(dialog));await dialog.handlers.click(backdropEvent(dialog));assert.equal(dialog.open,true);
    vm.runInContext('busy=false',context);
    await dialog.handlers.pointerdown(backdropEvent(dialog));await dialog.handlers.click(backdropEvent(dialog));assert.equal(dialog.open,false);
  }
  assert.equal(element('projects-toggle')['aria-expanded'],'false');
  console.log('PASS: seven modal backdrops dismiss safely, while inside clicks, drags and busy operations do not');

  element('provider-select').value = 'gigachat';
  element('provider-select').handlers.change();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(element('model-select').value, 'GigaChat');
  assert.equal(element('provider-note').hidden, false);
  element('prompt').value = 'Create a website';
  await element('prompt-form').handlers.submit({preventDefault(){}});
  const sent = JSON.parse(requests.find(request => request.url === '/api/projects/generate').options.body);
  assert.equal(sent.provider, 'gigachat');
  assert.equal(sent.model, 'GigaChat');
  assert.equal(sent.prompt, 'Create a website');
  assert.equal(sent.background, true);
  console.log('PASS: provider selection sends the correct provider and model');

  let release;
  delayOllama = new Promise(resolve => { release = resolve; });
  const oldRequest = vm.runInContext("selectedProvider='ollama'; loadModels('');", context);
  await vm.runInContext("selectedProvider='gigachat'; loadModels('');", context);
  release(response({models:['phi3:mini'], default_model:'phi3:mini'}));
  await oldRequest;
  delayOllama = null;
  assert.equal(element('model-select').value, 'GigaChat');
  console.log('PASS: delayed response from another provider does not overwrite the model');

  vm.runInContext("selectedProvider='ollama'; renderProject({id:'saved',name:'Saved',provider:'gigachat',model:'GigaChat',messages:[],version:null});", context);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(element('provider-select').value, 'gigachat');
  assert.equal(element('model-select').value, 'GigaChat');
  console.log('PASS: saved project restores its provider and model');
  assert.equal(element('download-site').hidden, true);
  vm.runInContext("renderProject({id:'saved',name:'Saved',provider:'gigachat',model:'GigaChat',messages:[],version:{id:1}}); setBusy(false);", context);
  assert.equal(element('download-site').hidden, false);
  await element('download-site').handlers.click();
  assert.equal(downloads.length, 1);
  assert.equal(downloads[0].download, 'vavicraft-saved.zip');
  assert.equal(downloads[0].href, 'blob:test-export');
  assert.equal(downloads[0].clicked, true);
  assert.equal(downloads[0].removed, true);
  vm.runInContext("renderProject({id:'saved',name:'Saved',provider:'gigachat',model:'GigaChat',messages:[],status:'ready',version:{id:2}}); setBusy(false);", context);
  element('rename-project').handlers.click();
  assert.equal(element('rename-dialog').open,true);
  element('project-name').value='Renamed';
  await element('rename-form').handlers.submit({preventDefault(){}});
  assert.equal(element('project-heading').textContent,'Renamed');
  assert.equal(element('rename-dialog').open,false);
  console.log('PASS: rename saves the new name and updates the heading');

  await element('stop-site').handlers.click();
  assert.equal(element('site-frame').hidden,true);
  assert.equal(element('empty-preview-heading').textContent,'Сайт остановлен');
  assert.equal(element('deploy-site').hidden,false);
  const startsBefore=requests.filter(item=>item.url==='/api/projects/saved/deploy').length;
  await vm.runInContext("loadProject('saved');",context);
  assert.equal(requests.filter(item=>item.url==='/api/projects/saved/deploy').length,startsBefore);
  await element('deploy-site').handlers.click();
  assert.equal(element('site-frame').hidden,false);
  console.log('PASS: stopped projects stay stopped when selected and start explicitly');

  await element('history-project').handlers.click();
  assert.equal(element('versions-dialog').open,true);
  const older=element('versions-list').children[1];
  await older.children[3].children[0].handlers.click();
  assert.equal(element('version-preview-note').hidden,false);
  assert.equal(element('design-project').disabled,true);
  assert.equal(vm.runInContext('currentProject.version.id',context),2);
  await element('download-site').handlers.click();
  assert.ok(requests.some(item=>item.url==='/api/projects/saved/download?version_id=1'));
  assert.equal(downloads[1].download,'vavicraft-saved-v1.zip');
  console.log('PASS: historical preview and ZIP do not change the active version');
  await element('restore-preview').handlers.click();
  assert.equal(vm.runInContext('currentProject.version.id',context),1);
  assert.equal(element('version-preview-note').hidden,true);
  console.log('PASS: restoring makes the selected historical version current');

  element('files-tab').handlers.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(element('file-content').textContent,'<script>window.secret = 1</script>');
  assert.equal(element('files-panel').hidden,false);
  assert.ok(requests.some(item=>item.url==='/api/projects/saved/files?version_id=1'));
  element('file-list').children[1].handlers.click();
  assert.equal(element('file-content').textContent,'body { color: red; }');
  element('file-content').textContent='Загружаем файлы…';
  await vm.runInContext('loadFiles();',context);
  assert.equal(element('file-content').textContent,'body { color: red; }');
  console.log('PASS: source viewer selects version files and displays HTML as literal text');
  await element('usage-project').handlers.click();
  assert.ok(element('usage-summary').textContent.includes('30'));
  assert.ok(element('usage-disclaimer').textContent.includes('неизвестным расходом: 1'));
  assert.ok(element('usage-requests').children[0].children[1].textContent.includes('Всего: —'));
  element('close-usage').handlers.click();
  console.log('PASS: token journal distinguishes unknown usage from zero');

  const aiBeforeDesign=requests.filter(item=>item.url==='/api/projects/generate').length;
  element('design-project').handlers.click();
  assert.equal(element('design-dialog').open,true);
  element('design-mint').handlers.click();
  element('design-font').value='georgia';
  await element('design-form').handlers.submit({preventDefault(){}});
  const designRequest=JSON.parse(requests.find(item=>item.url==='/api/projects/saved/design').options.body);
  assert.equal(designRequest.base_version_id,1);
  assert.equal(designRequest.background,'#e2f3ea'); assert.equal(designRequest.font,'georgia'); assert.equal(designRequest.page,'index.html'); assert.equal(designRequest.radius,undefined);
  assert.equal(element('design-dialog').open,false);
  assert.equal(requests.filter(item=>item.url==='/api/projects/generate').length,aiBeforeDesign);
  element('design-project').handlers.click();
  assert.equal(element('design-font').value,'georgia');
  element('reset-design').handlers.click();
  assert.equal(element('design-background-enabled').checked,false);
  element('close-design').handlers.click();
  console.log('PASS: quick design submits versioned local changes without AI and restores saved controls');

  await new Promise(resolve=>setImmediate(resolve));
  element('site-tab').handlers.click();
  element('page-select').value='second.html'; element('page-select').handlers.change();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(vm.runInContext('visualEditor.page',context),'second.html');
  assert.equal(typeof element('site-frame').srcdoc,'string',element('editor-status').textContent);
  assert.ok(element('site-frame').srcdoc.includes('vaviPreviewBridge'));
  new vm.Script(element('site-frame').srcdoc.match(/<script>([\s\S]*?)<\/script>/)[1]);
  element('design-project').handlers.click();
  assert.ok(element('design-title').textContent.includes('second.html'));
  element('close-design').handlers.click();
  element('mode-edit').handlers.click();
  await new Promise(resolve=>setImmediate(resolve));
  const channel=vm.runInContext('visualEditor.channel',context);
  const selection={node_id:3,tag:'button',text:'Hello',can_text:true,color:'rgb(0, 0, 0)',background:'rgb(255, 255, 255)',radius:'4px',font_size:'16px'};
  windowHandlers.message({source:element('site-frame').contentWindow,data:{vavicraft:channel,type:'select',element:{...selection,tag:'div',node_id:2,own_text:true,text:'Heading',text_targets:[{node_id:3,tag:'button',text:'Hello'}]},open:true}});
  assert.equal(element('element-text').disabled,false);assert.equal(element('element-text').value,'Heading');
  assert.equal(element('element-text-hint').hidden,false);
  element('element-text-targets').children[0].handlers.click();
  assert.equal(frameMessages[0].type,'choose-text');assert.equal(frameMessages[0].node_id,3);
  element('close-element').handlers.click();
  windowHandlers.message({source:{},data:{vavicraft:channel,type:'select',element:selection,open:true}});
  assert.equal(element('element-panel').hidden,true);
  windowHandlers.message({source:element('site-frame').contentWindow,data:{vavicraft:channel,type:'select',element:selection,open:true}});
  assert.equal(element('element-panel').hidden,false);
  element('element-radius').value='24';element('element-radius').handlers.input();
  element('element-text').value='Updated';element('element-text').handlers.input();
  await element('element-form').handlers.submit({preventDefault(){}});
  const elementRequest=JSON.parse(requests.find(item=>item.url==='/api/projects/saved/elements').options.body);
  assert.equal(elementRequest.page,'second.html');assert.equal(elementRequest.node_id,3);assert.equal(elementRequest.text,'Updated');
  assert.deepEqual(elementRequest.styles,{radius:24});
  assert.equal(requests.filter(item=>item.url==='/api/projects/generate').length,aiBeforeDesign);
  assert.equal(vm.runInContext('visualEditor.mode',context),'edit');
  console.log('PASS: pages, test/edit modes, trusted frame selection and element-only patches work without AI');

  await element('code-project').handlers.click();
  assert.equal(element('code-dialog').hidden,false);
  assert.equal(element('code-project')['aria-expanded'],'true');
  const unwrappedSource=element('code-content').value;
  assert.equal(element('code-content').wrap,'soft');
  element('code-wrap').handlers.click();assert.equal(element('code-content').wrap,'off');
  element('code-wrap').handlers.click();assert.equal(element('code-content').wrap,'soft');
  assert.equal(element('code-content').value,unwrappedSource);
  assert.equal(vm.runInContext('codeEditor.changed().length',context),0);
  element('code-content').value='<h1>Changed code</h1>';element('code-content').handlers.input();
  element('code-file').value='style.css';element('code-file').handlers.change();
  element('code-content').value='body { color: blue; }';element('code-content').handlers.input();
  element('code-file').value='index.html';element('code-file').handlers.change();
  assert.equal(element('code-content').value,'<h1>Changed code</h1>');
  element('code-close').handlers.click();assert.equal(element('code-discard-note').hidden,false);assert.equal(element('code-dialog').hidden,false);
  element('code-keep').handlers.click();
  await element('code-form').handlers.submit({preventDefault(){}});
  const source=JSON.parse(requests.find(item=>item.url==='/api/projects/saved/source').options.body);
  assert.equal(source.base_version_id,4);assert.equal(source.files['index.html'],'<h1>Changed code</h1>');assert.equal(source.files['style.css'],'body { color: blue; }');
  assert.equal(element('code-dialog').hidden,false);assert.equal(element('code-save').disabled,true);
  assert.equal(requests.filter(item=>item.url==='/api/projects/generate').length,aiBeforeDesign);
  element('code-content').value='Uncommitted draft';element('code-content').handlers.input();
  vm.runInContext("renderProject({...currentProject,version:{...currentProject.version,id:99}});",context);
  assert.equal(element('code-content').value,'Uncommitted draft');assert.equal(element('code-save').disabled,true);
  assert.ok(element('code-status').textContent.includes('другая версия'));
  vm.runInContext('globalThis.projectBeforeReset=currentProject;resetWorkspace();',context);
  assert.equal(element('code-dialog').hidden,false);assert.equal(element('code-content').value,'Uncommitted draft');
  vm.runInContext('renderProject(projectBeforeReset);',context);
  element('code-close').handlers.click();element('code-discard').handlers.click();
  assert.equal(element('code-dialog').hidden,true);assert.equal(element('code-project')['aria-expanded'],'false');
  console.log('PASS: code side panel stays open after save, preserves drafts and blocks overwriting a newer version');

  element('delete-project').handlers.click();
  assert.equal(requests.filter(item=>item.options.method==='DELETE').length,0);
  element('cancel-delete').handlers.click();
  assert.equal(element('delete-dialog').open,false);
  element('delete-project').handlers.click();
  await element('confirm-delete').handlers.click();
  const deletion=requests.find(item=>item.options.method==='DELETE');
  assert.equal(JSON.parse(deletion.options.body).confirm,true);
  assert.equal(element('project-actions').hidden,true);
  assert.equal(vm.runInContext('currentProject',context),null);
  console.log('PASS: deletion waits for confirmation and clears the deleted workspace');
  vm.runInContext('resetWorkspace();', context);
  assert.equal(element('download-site').hidden, true);
  console.log('PASS: ZIP export downloads the selected project and resets with the workspace');

  Object.assign(project,{status:'generating',job:{status:'running',stage:'generating',started_at:Date.now()/1000,usage_state:'unknown'}});
  await vm.runInContext("loadProject('project1');",context);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(element('generation-progress').hidden,false);
  assert.equal(element('send').disabled,true);
  assert.equal(element('new-project').disabled,false);
  const generatedBefore=requests.filter(item=>item.url==='/api/projects/generate').length;
  await vm.runInContext("watchProject('project1');",context);
  assert.equal(requests.filter(item=>item.url==='/api/projects/generate').length,generatedBefore);
  await element('home-link').handlers.click({button:0,preventDefault(){}});
  assert.ok(removedStorageKeys.includes('vavicraft.active.u1'));
  assert.equal(vm.runInContext('currentProject',context),null);
  assert.equal(element('suggestions').hidden,false);assert.equal(element('site-frame').hidden,true);
  context.window.location={hash:'#home'};
  assert.equal(vm.runInContext('rememberedProject()',context),null);
  console.log('PASS: logo opens home, clears the remembered project and supports a direct home link');
  await vm.runInContext("watchProject('project1',pollEpoch-1);",context);
  assert.equal(vm.runInContext('currentProject',context),null);
  assert.equal(element('generation-progress').hidden,true);
  console.log('PASS: reopening running jobs resumes polling without generation and allows switching projects');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
