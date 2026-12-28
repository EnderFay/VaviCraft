const assert=require('assert').strict;
const fs=require('fs');
const path=require('path');
const vm=require('vm');

function setup(mode){
  const messages=[],documentEvents={},windowEvents={},created=[];
  class Element {
    constructor(tag){this.tagName=tag.toUpperCase();this.children=[];this.style={};this.dataset={};this.events={};this.textContent='Click';}
    append(...children){this.children.push(...children);}
    attachShadow(){const root=new Element('shadow');this.shadow=root;return root;}
    addEventListener(name,handler){this.events[name]=handler;}
    setAttribute(name,value){this[name]=value;}
    hasAttribute(){return false;}
    getBoundingClientRect(){return {left:40,top:120,right:180,width:140,height:40};}
    closest(selector){return selector==='[data-vavicraft-node]'?this:selector==='a[href]'&&this.tagName==='A'?this:selector==='button[data-vavicraft-href]'&&this.tagName==='BUTTON'&&this['data-vavicraft-href']?this:null;}
    getAttribute(name){return this[name];}
    contains(node){return this===node||this.children.includes(node);}
  }
  const document={readyState:'complete',body:new Element('body'),createElement:tag=>{const node=new Element(tag);created.push(node);return node;},addEventListener:(name,handler)=>documentEvents[name]=handler,getElementById:()=>null};
  const context=vm.createContext({document,window:{addEventListener:(name,handler)=>windowEvents[name]=handler,scrollTo(){}},parent:{postMessage:message=>messages.push(message)},URL,innerWidth:900,innerHeight:700,scrollX:0,scrollY:0,requestAnimationFrame:()=>1,getComputedStyle:()=>({backgroundColor:'rgb(255, 255, 255)',color:'rgb(0, 0, 0)',borderRadius:'4px',fontSize:'16px'})});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../editor.js'),'utf8'),context);
  vm.runInContext(`vaviPreviewBridge(${JSON.stringify({mode,channel:'test-channel',page:'index.html',pageUrl:'http://localhost:45678/index.html',pages:['index.html','pages/other.html']})})`,context);
  const event=target=>({target,preventDefault(){this.prevented=true;},stopImmediatePropagation(){this.stopped=true;},stopPropagation(){},composedPath:()=>[target]});
  return {context,messages,documentEvents,windowEvents,created,Element,event};
}

{
  const test=setup('edit');
  const button=new test.Element('button');button.dataset.vavicraftNode='7';
  const event=test.event(button);test.documentEvents.click(event);
  assert.equal(event.prevented,true);assert.equal(event.stopped,true);
  assert.equal(test.messages[test.messages.length-1].type,'select');assert.equal(test.messages[test.messages.length-1].open,false);assert.equal(test.messages[test.messages.length-1].element.node_id,7);
  const gear=test.created.find(node=>node.tagName==='BUTTON');
  assert.ok(gear.style.cssText.includes('left:164px'));
  gear.events.click(test.event(gear));
  assert.equal(test.messages[test.messages.length-1].open,true);
  vm.runInContext('scrollY=850',test.context);test.windowEvents.scroll();
  assert.equal(test.messages[test.messages.length-1].type,'scroll');assert.equal(test.messages[test.messages.length-1].y,850);
  const submit=test.event(button);test.documentEvents.submit(submit);assert.equal(submit.prevented,true);
  console.log('PASS: edit clicks select one element, gear opens its menu, scrolling remains available and forms do not submit');
}
{
  const test=setup('edit');
  const container=new test.Element('div');container.dataset.vavicraftNode='6';
  const button=new test.Element('button');button.dataset.vavicraftNode='7';button.textContent='Перейти';
  container.children=[button];container.childNodes=[{nodeType:3,textContent:'Главная страница'},button];container.textContent='Главная страницаПерейти';
  container.querySelectorAll=()=>[button];test.context.document.querySelector=()=>button;
  test.documentEvents.click(test.event(container));
  let selection=test.messages[test.messages.length-1].element;
  assert.equal(selection.can_text,true);assert.equal(selection.own_text,true);assert.equal(selection.text,'Главная страница');
  assert.equal(selection.text_targets[0].node_id,7);
  test.windowEvents.message({source:{},data:{vavicraft:'test-channel',type:'choose-text',node_id:7}});
  assert.equal(test.messages[test.messages.length-1].element.node_id,6);
  test.windowEvents.message({source:test.context.parent,data:{vavicraft:'test-channel',type:'choose-text',node_id:7}});
  assert.equal(test.messages[test.messages.length-1].element.node_id,7);assert.equal(test.messages[test.messages.length-1].open,true);
  console.log('PASS: container text excludes its nested button and child-text selection opens the correct element');
}
{
  const test=setup('test');
  const button=new test.Element('button');const click=test.event(button);test.documentEvents.click(click);
  assert.equal(click.prevented,undefined);
  const link=new test.Element('a');link.href='pages/other.html';const navigation=test.event(link);test.documentEvents.click(navigation);
  assert.equal(navigation.prevented,true);assert.equal(test.messages[test.messages.length-1].type,'navigate');assert.equal(test.messages[test.messages.length-1].page,'pages/other.html');
  const external=new test.Element('a');external.href='https://example.invalid/';const outside=test.event(external);test.documentEvents.click(outside);assert.equal(outside.prevented,undefined);
  assert.equal(test.created.length,0);
  const navigationButton=new test.Element('button');navigationButton['data-vavicraft-href']='pages/other.html';const buttonLink=test.event(navigationButton);test.documentEvents.click(buttonLink);
  assert.equal(buttonLink.prevented,true);assert.equal(test.messages[test.messages.length-1].page,'pages/other.html');
  console.log('PASS: test mode preserves button behavior, routes saved-page links and never creates editing controls');
}
{
  const python=fs.readFileSync(path.join(__dirname,'../../backend/app/services/visual_editor.py'),'utf8');
  const script=python.match(/NAVIGATION_SCRIPT='''<script[^>]*>\n([\s\S]*?)\n<\/script>'''/)[1];
  let handler,location;
  const button={disabled:false,getAttribute:()=> 'second.html'};
  const document={baseURI:'http://localhost:8001/index.html',addEventListener:(_,fn)=>handler=fn};
  vm.runInNewContext(script,{document,URL,window:{location:{assign:url=>location=url}}});
  const event={target:{closest:()=>button},preventDefault(){this.prevented=true;},stopImmediatePropagation(){this.stopped=true;}};
  handler(event);assert.equal(location,'http://localhost:8001/second.html');assert.ok(event.prevented&&event.stopped);
  button.disabled=true;location=null;handler(event);assert.equal(location,null);
  button.disabled=false;button.getAttribute=()=> 'javascript:alert(1)';handler(event);assert.equal(location,null);
  console.log('PASS: saved button navigation preserves the tag, overrides its action only while configured and rejects unsafe schemes');
}
