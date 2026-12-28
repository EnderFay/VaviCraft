document.querySelectorAll('nav button').forEach(button=>{
  button.onclick=()=>{
    const mode=button.dataset.mode;
    for(const b of document.querySelectorAll('nav button'))b.setAttribute('aria-pressed',String(b===button));
    for(const card of document.querySelectorAll('article')){
      card.querySelector('img').src='screens/'+card.id+'-'+mode+'.webp';
      card.querySelector('a').href='index.html#'+card.id+'/'+mode;
    }
  };
});
