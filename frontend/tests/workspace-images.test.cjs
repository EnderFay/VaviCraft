const assert=require('assert').strict;
const fs=require('fs');
const path=require('path');
const vm=require('vm');
const source=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
class Element{
  constructor(){this.handlers={};this.children=[];this.attrs={};this.value='';this.hidden=false;this.style={setProperty:(key,value)=>{this.style[key]=value;}};this.classes=new Set();this.classList={contains:key=>this.classes.has(key),add:key=>this.classes.add(key),remove:key=>this.classes.delete(key)};}
  addEventListener(name,fn){this.handlers[name]=fn;}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;}
  setAttribute(key,value){this.attrs[key]=String(value);}
  getAttribute(key){return this.attrs[key];}
  focus(){} select(){} setPointerCapture(){}
  showModal(){this.open=true;} close(){this.open=false;this.handlers.close?.();}
}
function panels(){
  const workspace=new Element(),chat=new Element(),preview=new Element(),code=new Element();
  workspace.clientWidth=1600;workspace.classes.add('code-open');
  const width=()=>parseFloat(workspace.style['--chat-width'])||300;
  workspace.getBoundingClientRect=()=>({left:0,top:69});
  chat.getBoundingClientRect=()=>({left:18,right:18+width(),top:87,height:800,width:width()});
  code.getBoundingClientRect=()=>({width:parseFloat(workspace.style['--code-width'])||380});
  preview.getBoundingClientRect=()=>({left:width()+32,right:1568-code.getBoundingClientRect().width,top:87,height:800});
  workspace.querySelector=()=>chat;
  const storage=new Map(),events={};let queued;
  const context=vm.createContext({innerWidth:1600,document:{getElementById:id=>id==='workspace'?workspace:code,createElement:()=>new Element()},localStorage:{getItem:key=>storage.get(key),setItem:(key,value)=>storage.set(key,value)},getComputedStyle:()=>({columnGap:'14',paddingLeft:'18',paddingRight:'18',direction:'ltr'}),window:{addEventListener:(name,fn)=>events[name]=fn},ResizeObserver:class{observe(){}},MutationObserver:class{observe(){}},requestAnimationFrame:fn=>{queued=fn;return 1;}});
  vm.runInContext(source('workspace-resize.js'),context);
  const [left,right]=workspace.children,event={preventDefault(){},button:0,pointerId:1,clientX:0};
  left.handlers.pointerdown(event);left.handlers.pointermove({...event,clientX:100});left.handlers.pointerup();
  assert.equal(width(),400);assert.equal(JSON.parse(storage.get('vavicraft.panels')).chat,400);
  right.handlers.keydown({...event,key:'ArrowLeft'});assert.equal(code.getBoundingClientRect().width,390);
  left.handlers.pointerdown(event);left.handlers.pointermove({...event,clientX:10000});left.handlers.pointercancel();
  assert.equal(preview.getBoundingClientRect().right-preview.getBoundingClientRect().left,360);
  left.handlers.dblclick();assert.equal(width(),300);
  context.innerWidth=320;workspace.clientWidth=320;events.resize();queued();assert.ok(left.hidden&&right.hidden);
  context.innerWidth=1024;workspace.clientWidth=1024;events.resize();queued();assert.ok(!left.hidden&&right.hidden);
  console.log('PASS: panel drag, keyboard, bounds, persistence, reset and responsive separator visibility');
}
async function images(){
  const elements=new Map([...source('index.html').matchAll(/id="([^"]+)"/g)].map(match=>[match[1],new Element()]));
  const requests=[],copied=[],project={id:'one',version:{id:1}},assets=[];
  let dirty=false;
  const context=vm.createContext({document:{getElementById:id=>elements.get(id),createElement:()=>new Element()},busy:false,user:{id:1},currentProject:project,previewVersion:null,projectIsLocked:()=>false,visualEditor:{page:'pages/about.html'},codeEditor:{changed:()=>dirty?['index.html']:[]},navigator:{clipboard:{writeText:async text=>copied.push(text)}},notify(){},loadProjects:async()=>{},refreshCurrentAfterError:async()=>{},FileReader:class{readAsDataURL(){this.result='data:image/png;base64,aGVsbG8=';this.onload();}},api:async(url,options)=>{
    requests.push({url,options});if(options){const body=JSON.parse(options.body);assert.equal(body.base_version_id,project.version.id);project.version={id:project.version.id+1};assets.push({path:'images/photo-123.png',size:50});return {project,path:assets[0].path};}
    return {version_id:project.version.id,images:assets};
  }});
  vm.runInContext(source('images.js'),context);
  const gallery=vm.runInContext('projectImages',context);
  context.setBusy=value=>{context.busy=value;gallery.sync();};context.renderProject=()=>gallery.sync();
  gallery.init();await gallery.open();assert.equal(elements.get('image-status').textContent,'Изображений пока нет. Загрузите первое.');
  elements.get('image-upload').files=[{name:'photo.png',size:50}];await gallery.upload();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(project.version.id,2);assert.equal(elements.get('image-list').children.length,1);
  const card=elements.get('image-list').children[0];await card.children[3].children[1].handlers.click();assert.equal(copied[0],'<img src="../images/photo-123.png" alt="">');
  const count=requests.length;dirty=true;elements.get('image-upload').files=[{name:'photo.png',size:50}];await gallery.upload();assert.equal(requests.length,count);assert.ok(!elements.get('image-error').hidden);
  dirty=false;elements.get('image-upload').files=[{name:'large.png',size:5_000_001}];await gallery.upload();assert.equal(requests.length,count);
  context.previewVersion={id:1};gallery.sync();assert.ok(elements.get('image-upload').disabled);
  elements.get('images-dialog').close();assert.equal(elements.get('image-list').children.length,0);
  console.log('PASS: image upload version, gallery, relative HTML copy, draft protection, size limit and history mode');
}
panels();images().catch(error=>{console.error(error);process.exitCode=1;});
