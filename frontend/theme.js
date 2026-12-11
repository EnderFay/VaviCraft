// Synchronous head script: choose the palette before styles paint the page.
(() => {
  const key='vavicraft.theme';
  const root=document.documentElement;
  const system=window.matchMedia?.('(prefers-color-scheme: dark)');
  const valid=value=>value==='dark'||value==='light';
  let choice=null,revision=0;
  try {const stored=localStorage.getItem(key);if(valid(stored))choice=stored;}catch(_){}
  const preferred=()=>system?.matches?'dark':'light';
  const updateButton=()=>{
    const button=document.getElementById('theme-toggle');
    if(!button)return;
    const dark=root.dataset.theme==='dark';
    button.setAttribute('aria-pressed',String(dark));
    button.title=dark?'Включить светлую тему':'Включить тёмную тему';
  };
  function apply(theme,animateGuard=true){
    if(!valid(theme))return;
    const token=++revision;
    if(animateGuard)root.dataset.themeSwitching='';
    root.dataset.theme=theme;
    root.style.colorScheme=theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content',theme==='dark'?'#121b16':'#f2f5f3');
    updateButton();
    if(animateGuard){
      // Suppress simultaneous color transitions on all UI controls during a swap.
      void root.offsetHeight;
      const next=typeof requestAnimationFrame==='function'?requestAnimationFrame:callback=>callback();
      next(()=>next(()=>{if(token===revision)delete root.dataset.themeSwitching;}));
    }
  }
  function set(theme){
    if(!valid(theme))return;
    choice=theme;
    try {localStorage.setItem(key,theme);}catch(_){}
    apply(theme);
  }
  apply(choice||preferred(),false);
  const initialize=()=>{
    updateButton();
    document.getElementById('theme-toggle')?.addEventListener('click',()=>set(root.dataset.theme==='dark'?'light':'dark'));
  };
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',initialize,{once:true});else initialize();
  system?.addEventListener?.('change',()=>{if(!choice)apply(preferred());});
  window.addEventListener('storage',event=>{
    if(event.key!==key)return;
    choice=valid(event.newValue)?event.newValue:null;apply(choice||preferred());
  });
  window.VaviTheme={set,get:()=>root.dataset.theme};
})();
