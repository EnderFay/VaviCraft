const assert=require('assert').strict;
const fs=require('fs');
const path=require('path');
const vm=require('vm');
const script=fs.readFileSync(path.join(__dirname,'../theme.js'),'utf8');
function setup({stored=null,systemDark=false,blocked=false}={}){
  const storage=new Map(stored==null?[]:[['vavicraft.theme',stored]]);
  const root={dataset:{},style:{},offsetHeight:1};
  const button={attributes:{},setAttribute(key,value){this.attributes[key]=value;},addEventListener(name,handler){this[name]=handler;}};
  const meta={setAttribute(key,value){this[key]=value;}};
  const system={matches:systemDark,addEventListener(name,handler){this[name]=handler;}};
  const events={};let ready;
  const context=vm.createContext({
    document:{documentElement:root,readyState:'loading',getElementById:()=>button,querySelector:()=>meta,addEventListener:(name,handler)=>{ready=handler;}},
    window:{matchMedia:()=>system,addEventListener:(name,handler)=>{events[name]=handler;}},
    localStorage:{getItem:key=>{if(blocked)throw Error('blocked');return storage.get(key)||null;},setItem:(key,value)=>{if(blocked)throw Error('blocked');storage.set(key,value);}},
    requestAnimationFrame:callback=>callback(),
  });
  vm.runInContext(script,context);
  return {root,button,meta,system,events,storage,context,ready:()=>ready()};
}
{
  const theme=setup({stored:'dark'});
  assert.equal(theme.root.dataset.theme,'dark');assert.equal(theme.meta.content,'#121b16');
  theme.ready();assert.equal(theme.button.attributes['aria-pressed'],'true');
  theme.button.click();assert.equal(theme.root.dataset.theme,'light');assert.equal(theme.storage.get('vavicraft.theme'),'light');
  assert.equal(theme.button.attributes['aria-pressed'],'false');assert.equal(theme.root.dataset.themeSwitching,undefined);
  assert.equal(setup({stored:theme.storage.get('vavicraft.theme'),systemDark:true}).root.dataset.theme,'light');
  console.log('PASS: saved palette applies before DOM ready, toggle persists and accessible state updates');
}
{
  const theme=setup({systemDark:true});theme.ready();assert.equal(theme.root.dataset.theme,'dark');
  theme.system.matches=false;theme.system.change();assert.equal(theme.root.dataset.theme,'light');
  theme.button.click();theme.system.change();assert.equal(theme.root.dataset.theme,'dark');
  theme.events.storage({key:'vavicraft.theme',newValue:'light'});assert.equal(theme.root.dataset.theme,'light');
  console.log('PASS: follows system until a manual choice and synchronizes changes from another tab');
}
{
  const theme=setup({stored:'invalid',systemDark:true});assert.equal(theme.root.dataset.theme,'dark');
  const blocked=setup({blocked:true});blocked.ready();blocked.button.click();assert.equal(blocked.root.dataset.theme,'dark');
  console.log('PASS: invalid preferences and unavailable browser storage do not break theme switching');
}
