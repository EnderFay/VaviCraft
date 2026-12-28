const assert=require('assert').strict,fs=require('fs'),path=require('path'),vm=require('vm');
class Element{
  constructor(){this.value='';this.hidden=true;this.children=[];this.classList={toggle(){}};}
  setAttribute(name,value){this[name]=value;}replaceChildren(){this.children=[];}add(value){this.children.push(value);}focus(){}setSelectionRange(){}
}
async function main(){
  const elements=new Map([...fs.readFileSync(path.join(__dirname,'../index.html'),'utf8').matchAll(/id="([^"]+)"/g)].map(match=>[match[1],new Element()]));
  const storage=new Map(),project={id:'project',version:{id:1}};
  const context=vm.createContext({document:{getElementById:id=>elements.get(id)},user:{id:'alice'},currentProject:project,previewVersion:null,busy:false,projectIsLocked:()=>false,visualEditor:{page:'index.html'},Option:class{constructor(text,value){this.text=text;this.value=value;}},window:{matchMedia:()=>({matches:false})},localStorage:{getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)},api:async()=>({version_id:project.version.id,files:{'index.html':'Original','styles.css':'body{}'}}),setTimeout,clearTimeout});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../local-drafts.js'),'utf8'),context);
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../code-editor.js'),'utf8'),context);const editor=vm.runInContext('codeEditor',context);
  await editor.open();editor.drafts['index.html']='Local draft';editor.persistDraft();
  const key='vavicraft.draft.alice.project';assert.equal(JSON.parse(storage.get(key)).files['index.html'],'Local draft');
  editor.clear();await editor.open();assert.equal(editor.drafts['index.html'],'Original');assert.ok(!elements.get('code-local-note').hidden);
  assert.ok(elements.get('code-content').disabled);
  editor.restoreDraft();assert.equal(editor.drafts['index.html'],'Local draft');assert.ok(editor.current());
  assert.ok(!elements.get('code-content').disabled);
  editor.clear();project.version.id=2;await editor.open();editor.restoreDraft();assert.equal(editor.versionId,1);assert.ok(!editor.current());assert.ok(elements.get('code-save').disabled);
  editor.clear();context.user={id:'bob'};await editor.open();assert.equal(editor.localDraft,null);assert.equal(editor.drafts['index.html'],'Original');assert.ok(storage.has(key));
  editor.clear();context.user={id:'alice'};await editor.open();editor.removeDraft();assert.ok(!storage.has(key));
  editor.drafts['index.html']='Second draft';editor.persistDraft();editor.drafts['index.html']='Original';editor.queueDraft();assert.ok(!storage.has(key));
  context.localStorage.setItem=()=>{throw new Error('quota');};editor.drafts['index.html']='Quota draft';editor.persistDraft();assert.ok(elements.get('code-local-status').textContent.includes('Не удалось'));assert.ok(!elements.get('code-local-note').hidden);
  console.log('PASS: local drafts survive reopening, require restore, block stale saves, isolate accounts and report quota failures');
}
main().catch(error=>{console.error(error);process.exitCode=1;});
