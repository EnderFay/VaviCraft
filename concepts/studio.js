'use strict';
const $=s=>document.querySelector(s), root=$('#root'), modal=$('#modal');
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const paths={
  add:'M12 5v14M5 12h14',arrow:'M12 20V4m-7 7 7-7 7 7',right:'M4 12h16m-7-7 7 7-7 7',go:'M6 18 18 6M6 6h12v12',
  close:'M6 6l12 12M18 6 6 18',down:'m6 9 6 6 6-6',back:'m15 6-6 6 6 6',next:'m9 6 6 6-6 6',
  paper:'M20 11 11 20a6 6 0 0 1-8-9l9-9a4 4 0 0 1 6 6l-9 9a2 2 0 0 1-3-3l8-8',
  screen:'M4 4h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V6q0-2 2-2M12 17v4M7 21h10',
  tablet:'M5 3h14v18H5zM11 18h2',phone:'M8 2h8q2 0 2 2v16q0 2-2 2H8q-2 0-2-2V4q0-2 2-2M11 19h2',
  full:'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6',exit:'M9 3v6H3m12-6v6h6M3 15h6v6m6 0v-6h6',
  history:'M3 11a9 9 0 1 1 2 7M3 4v7h7m2-4v5l3 2',
  code:'m7 6-6 6 6 6m10-12 6 6-6 6M14 4l-4 16',
  design:'m4 20 1-6L17 2l5 5L10 19zM14 5l5 5M5 14l5 5',
  undo:'M9 5l-6 6 6 6M3 11h11q7 0 7 8',redo:'m15 5 6 6-6 6m6-6H10q-7 0-7 8',
  chat:'M3 5q0-2 2-2h14q2 0 2 2v11q0 2-2 2H9l-6 4zM7 8h10M7 12h6',
  folder:'M2 5h8l2 3h10v12H2z',file:'M5 2h9l5 5v15H5zM14 2v6h5M9 12h6M9 16h4',
  home:'M3 11l9-8 9 8v10h-6v-7H9v7H3z',menu:'M3 6h18M3 12h18M3 18h18',
  cube:'M12 2 2 7v10l10 5 10-5V7zM2 7l10 5 10-5M12 12v10',
  stack:'m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  done:'m4 12 5 5L20 6',side:'M3 4h18v16H3zM9 4v16',search:'M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Zm-2 6 6 6',
  shop:'M4 7h16l1 14H3zM8 10V6a4 4 0 0 1 8 0v4',mount:'M2 19 10 4l9 15zM7 10l3 2 3-2m2 2 3-5 5 12h-4',
  camera:'M2 7h5l2-3h6l2 3h5v13H2zM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
  play:'M7 4v16l13-8z',sun:'M12 1v22M1 12h22M4 4l16 16M20 4 4 20',bot:'M12 2Q12 12 22 12Q12 12 12 22Q12 12 2 12Q12 12 12 2M19 2v5m-2.5-2.5h5',
  publish:'M12 16V2m-5 5 5-5 5 5M4 14v7h16v-7',dot:'M10 12a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
  eye:'M2 12Q12-4 22 12 12 28 2 12M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',music:'M9 17V5l12-3v13M9 17a3.5 3 0 1 1-7 0 3.5 3 0 1 1 7 0m12-2a3.5 3 0 1 1-7 0 3.5 3 0 1 1 7 0',
  left:'M4 6h16M4 10h10M4 14h16M4 18h10',center:'M4 6h16M7 10h10M4 14h16M7 18h10',end:'M4 6h16M10 10h10M4 14h16M10 18h10'
};
const ic=(k,size=17)=>`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[k]}"/></svg>`;
const btn=(a,t,i='',cls='',label='',dis=false)=>`<button type="button" class="${cls} ${t?'':'square'}" data-act="${a}" ${label?'aria-label="'+label+'" title="'+label+'"':''} ${dis?'disabled':''}>${i?ic(i):''}${t}</button>`;
const tool=(a,i,label,cls='',dis=false)=>btn(a,'',i,cls,label,dis);
const concepts=[
  ['pulse','Pulse','Запрос в центре'],
  ['paper','Paper','Старт с примера'],
  ['grid','Grid','Рабочая станция']
];
const samples=[
 {brand:'FJORD',name:'Fjord Expeditions',title:'Beyond North',type:'Путешествия',icon:'mount',desc:'Экспедиции в Исландию небольшими группами. Водопады, ледники и северное сияние.',cta:'Выбрать маршрут',job:'Создай сайт экспедиций по Исландии. Крупный заголовок, горы на весь экран и кнопка выбора маршрута.',list:['Южный берег','Земля льда','Северное сияние']},
 {brand:'mono®',name:'Mono Audio',title:'Pure sound.',type:'Магазин',icon:'music',desc:'Беспроводные наушники M–01. Глубокий звук и до 48 часов любимой музыки.',cta:'Смотреть модели',job:'Сделай витрину для наушников Mono. Добавь крупную фотографию, характеристики и каталог.',list:['Mono M–01','Mono M–02','Mono Max']},
 {brand:'Atelier / 07',name:'Atelier 07',title:'Casa Sol',type:'Портфолио',icon:'camera',desc:'Архитектурное бюро у Средиземного моря. Дома, в которых хочется остаться.',cta:'Смотреть работы',job:'Собери портфолио архитектурного бюро на побережье. Хочу много воздуха, галерею домов и форму связи.',list:['Casa Sol','Villa Terra','Casa Brisa']}
];
const modes=[['preview','Просмотр','eye'],['code','Код','code'],['design','Дизайн','design']];
let concept=0,mode='home',project=0,featured=1,device=0,wide=false,collapsed=false,mobileChat=false;
let refTag='',model='GigaChat',draft='',attached=[],mention='',signed=false,loading=false,timer,toastTimer;
const logo=()=>`<svg class="logo" viewBox="0 0 36 32" width="32" height="30" aria-hidden="true">${concept===0?'<path fill="currentColor" d="M0 3h9l10 21-4 7h-2zM14 3h8l2 5-4 8zM27 3h9L22 31h-5l-1-2z"/>':concept===1?'<path d="M17 1v30M2 16h31M7 5l21 22M28 5 7 27" stroke="currentColor" stroke-width="5"/>':'<path d="M1 4h10l8 16-5 10zm15 0h19L21 30l-4-7 7-13h-5z" fill="currentColor"/>'}</svg>`;
const brand=()=>btn('home',logo()+'VaviCraft','','brand','На главную');
const switcher=()=>btn('switch',`0${concept+1} · ${concepts[concept][1]} ${ic('down',13)}`,'stack','switch','Сравнить концепции · Alt + 1 / 2 / 3');
const sign=()=>signed?btn('account','Анна · Демо','done'):btn('login','Войти','','login')+btn('signup','Регистрация','','signup');
const hint=()=>btn('open:'+concept,'Открыть демо','play','demo');
const prompts=()=>`<div class="prompts">${samples.map((p,n)=>btn('prompt:'+n,['Тур по Исландии','Магазин техники','Портфолио'][n],p.icon)).join('')}</div>`;
const uploads=(items,edit=false)=>items.map((f,i)=>`<span class="asset">${f.url?`<img src="${f.url}" alt="">`:ic('file')}<span>${esc(f.name)}</span>${edit?tool('remove:'+i,'close','Убрать файл'):''}</span>`).join('');
function compose(home=false){
 const name=concept===1?'Создать':concept===2?'Запустить':'';
 return `<div class="compose ${home?'mainInput':''}">
 <div class="uploads">${mention?`<span class="asset">${ic('design')}${esc(mention)}${tool('unref','close','Убрать ссылку')}</span>`:''}${uploads(attached,true)}</div>
 <textarea id="prompt" aria-label="Запрос для ИИ" placeholder="${home?['Опишите сайт или приложение, которое хотите создать…','Например, магазин винила с подборками по жанрам…','Опишите задачу или прикрепите техническое задание…'][concept]:mention?'Что изменить в элементе?':'Что изменить в проекте?'}">${esc(draft)}</textarea>
 <div class="row">${tool('attach','paper','Прикрепить файл или изображение','attach')}
 <label class="model">${ic('bot')}<select id="model" aria-label="Модель ИИ">${['GigaChat','Ollama · Phi-3','Ollama · Qwen'].map(m=>`<option ${model===m?'selected':''}>${m}</option>`).join('')}</select>${ic('down',13)}</label><div class="space"></div>
 ${home&&concept===0?'<kbd>Enter ↵</kbd>':''}${btn('send',home?name:'',''+(home&&name?'right':'arrow'),'primary send','Отправить запрос',loading)}</div></div>`
}
const cover=n=>`<div class="cover p${n}"><div class="photo"></div><div class="mini"><header>${samples[n].brand}<span>☰</span></header><strong>${samples[n].title}</strong><small>${samples[n].cta} ↗</small></div></div>`;
const cards=()=>`<div class="cards">${samples.map((p,i)=>`<button data-act="open:${i}" class="card">${cover(i)}<span>${p.name}<small>${p.type}</small>${ic('go')}</span></button>`).join('')}</div>`;
const links=()=>samples.map((p,i)=>btn('open:'+i,p.name,p.icon)).join('');
function threads(){
 let path='';
 for(let i=0;i<66;i++){
 const y=95+i*2.7;
 path+=`<path d="M-50 ${y} C 190 ${615-i*5}, 260 ${54+i*8}, 574 ${335+i*3} S 995 ${520-i*3}, 1140 ${250+i*3} S 1360 ${-115+i*7}, 1500 ${160+i*2}" opacity="${.16+i*.005}"/>`;
 }
 return `<svg class="threads" viewBox="0 0 1440 600" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="wave"><stop stop-color="#7e6aff"/><stop offset=".35" stop-color="#675aff" stop-opacity="0"/><stop offset=".62" stop-color="#5270de" stop-opacity="0"/><stop offset="1" stop-color="#6387ff"/></linearGradient></defs><g stroke="url(#wave)" fill="none" stroke-width=".85">${path}</g></svg>`;
}
function sculpture(){
 let paths='';
 for(let j=0;j<28;j++){
 const angle=j*.04,pts=[[0,-81],[111,0],[0,81],[-111,0]].map(([x,y])=>[166+x*Math.cos(angle)-y*Math.sin(angle),102+j*4+(x*Math.sin(angle)+y*Math.cos(angle))*.65].join(',')).join(' ');
 paths+=`<polygon points="${pts}" fill="#151516" stroke="hsl(${18+j*.6} 100% ${43+j*.9}%)"/>`
 }
 return `<svg class="sculpt" viewBox="0 0 330 300" aria-hidden="true"><g transform="translate(0 300) scale(1 -1)">${paths}</g><g stroke="#ff9466"><path d="M24 13v12m-6-6h12M298 13v12m-6-6h12M24 273v12m-6-6h12M298 273v12m-6-6h12"/></g></svg>`
}
function landing(){
 const top=`<header class="top">${brand()}${switcher()}<div class="space"></div><nav>${btn('projects','Проекты')}${hint()}</nav>${sign()}</header>`;
 const examples=`<section class="examples"><header><h2>Примеры проектов</h2>${btn('projects','Все проекты '+ic('right'))}</header>${cards()}</section>`;
 if(!concept)return top+`<section class="hero">${threads()}<div class="intro"><h1>Что создадим сегодня?</h1><p>Опишите идею. VaviCraft соберёт сайт или приложение, которое можно менять прямо на странице.</p>${compose(true)}${prompts()}</div></section>${examples}`;
 if(concept===1)return top+`<section class="spread"><div><div class="eyebrow">${ic('sun',23)} Студия сайтов и приложений</div><h1>Сначала<br>была <em>идея.</em></h1><p>Расскажите о ней своими словами. ИИ соберёт первый макет, а вы решите, каким ему быть.</p>${compose(true)}${prompts()}</div>
 <div class="showcase"><button class="poster" data-act="open:${featured}">${cover(featured)}<span class="sticker">${ic('go',36)}Открыть</span></button><footer><div><small>Проект 0${featured+1} / 03</small><h2>${samples[featured].name}</h2></div>${tool('prev','back','Предыдущий пример')+tool('next','next','Следующий пример')}</footer></div></section>${examples}`;
 return `<aside class="navRail">${brand()}${btn('home','Старт','home','active')+btn('projects','Мои проекты','folder')+btn('search','Поиск <kbd>Ctrl K</kbd>','search')}<small>Недавние</small>${links()}<div class="space"></div>${switcher()}</aside>
 <div class="dashboard"><header class="top"><div class="compact">${brand()}${switcher()}</div><span class="crumb">Студия　 /　 Старт</span><div class="space"></div>${hint()}${sign()}</header>
 <section class="launch"><div class="lead"><div class="eyebrow"><b></b> VaviCraft Studio　/　01</div><h1>Новый проект</h1><p>Создайте сайт или приложение по описанию.</p></div>${sculpture()}${compose(true)}${prompts()}</section>
 <section class="recent"><header><h2>Последние проекты</h2>${tool('search','search','Поиск по проектам')}</header>${samples.map((p,i)=>`<button data-act="open:${i}">${cover(i)}<strong>${p.name}</strong><span>${p.type}</span><small>${['12 мин назад','Вчера','8 октября'][i]}</small>${ic('go')}</button>`).join('')}</section></div>`;
}

const fileNames=['index.html','styles.css','about.html'];
function source(n){
 const p=samples[n];
 const head=`<header>
  <b>${p.brand}</b>
  <a href="index.html">Главная</a>
  <a href="about.html">О проекте</a>
</header>`;
 return [`${head}
<main>
  <small>${['ICELAND   /   66° NORTH','MONO  —  M01','MALLORCA   /   2026'][n]}</small>
  <h1>${p.title}</h1>
  <p>${p.desc}</p>
  <button>${p.cta}　↗</button>
</main>
<footer>
  <span>01　—　03</span>
  <a href="about.html">Подробнее　↓</a>
</footer>`,
 `/* ${p.name} */
body {
  color: ${n===1?'#241414':'#ffffff'};
  font-family: ${['Arial','Arial','Georgia'][n]}, sans-serif;
}
main {
  text-align: ${n===0?'center':'left'};
}
h1 {
  font-size: ${[10,11,12][n]}vw;
  font-weight: ${n===1?'700':'400'};
  letter-spacing: -0.07em;
}
button {
  background: ${n===1?'#291a1a':'#ffffff'};
  color: ${n===1?'#ffffff':'#161619'};
  border-radius: ${n===2?3:40}px;
}`,
 `${head}
<main>
  <small>${p.brand}</small>
  <h1>О проекте</h1>
  <p>${p.desc}</p>
  <a href="index.html">← На главную</a>
</main>`]
}
const projects=samples.map((p,n)=>({files:source(n),log:[],versions:[{title:'Первая версия',files:source(n)}],at:0}));
const current=()=>projects[project];
let tab=0,tabs=[0,1],page=0,selected='h1',insOpen=true,tree=innerWidth>=1140;
function push(title){
 const s=current();
 if(s.versions[s.at].files.every((v,i)=>v===s.files[i]))return;
 s.versions.splice(s.at+1);
 s.versions.push({title,files:[...s.files]});
 s.at++;
}
function restore(i){
 const s=current();
 if(!s.versions[i])return;
 s.files=[...s.versions[i].files];s.at=i;draw();toast('Версия '+(i+1));
}
function toast(msg){
 clearTimeout(toastTimer);
 $('#notice').textContent=msg;$('#notice').className='show';
 toastTimer=setTimeout(()=>$('#notice').className='',2600);
}
function popup(title,body){
 modal.innerHTML=`<header class="row"><h2>${title}</h2><div class="space"></div>${tool('close','close','Закрыть')}</header>${body}`;
 if(!modal.open)modal.showModal();
}
const introMsg=()=>({user:true,text:samples[project].job});
function detail(){
 if(concept===1){
   const palette=[['#243340','#8791a0','#f4c2aa','#fbf9f4'],['#231919','#ef5118','#f8b497','#fff3da'],['#673413','#bf995f','#bad3df','#fff9ec']][project];
   return `<div class="palette"><small>Палитра проекта</small><div class="row">${palette.map(c=>`<i style="background:${c}" title="${c}"></i>`).join('')}</div></div>`;
 }
 if(concept===2)return `<div class="changed">${fileNames.map((file,i)=>btn('viewFile:'+i,file,i===1?'design':'code')).join('')}</div>`;
 return '';
}
function chat(){
 const log=current().log;
 return `<aside class="chatbox">
 <header class="row">${logo()}<strong>${['Ассистент','Диалог','Чат с ИИ'][concept]}</strong><div class="space"></div>${tool('history','history','История версий')}${tool('collapse','side','Свернуть чат')}</header>
 <div class="messages">${log.map(m=>m.user?
 `<div class="user">${uploads(m.files||[])}${m.ref?`<small>${ic('design',13)} ${esc(m.ref)}</small>`:''}${esc(m.text)}</div>`:
 `<div class="reply"><strong>${ic('bot',19)} VaviCraft <small>${m.model}</small></strong><div>${esc(m.text)}</div>${m.first?`<div class="steps">${ic('done')} Подобрал палитру и шрифт<br>${ic('done')} Собрал две страницы<br>${ic('done')} Настроил мобильный вид</div>${detail()}`:''}
 ${btn('history','Версия '+m.v+'　'+ic('next',13),'stack','version')}</div>`).join('')}
 ${loading?'<div role="status" class="progress">Собираю макет…<progress></progress></div>':btn('suggest','Предложить правку','bot','suggest')}</div>
 ${compose()}<small class="note">Демо · Ответы ИИ смоделированы</small>
 <div id="divider" role="separator" aria-label="Ширина чата" aria-orientation="vertical" aria-valuenow="350" aria-valuemin="300" aria-valuemax="580" tabindex="0"></div></aside>`
}
const labels={h1:'Заголовок',p:'Описание',button:'Кнопка',small:'Подпись',b:'Логотип',a:'Ссылка',span:'Номер'};
function inspector(){
 return `<aside class="inspector"><header class="row"><strong>Свойства</strong><div class="space"></div>${tool('hideInspector','close','Скрыть свойства')}</header>
 <select aria-label="Элемент" id="target"></select>
 <label>Текст<input id="copy" data-prop="text"></label>
 <div class="duo"><label>Шрифт<select data-prop="fontFamily"><option>Arial</option><option>Georgia</option><option>Segoe UI</option><option>Consolas</option></select></label><label>Размер<input type="number" min="8" max="200" data-prop="fontSize"></label></div>
 <div class="row aligns">${['left','center','right'].map((a,i)=>tool('align:'+a,['left','center','end'][i],['Слева','По центру','Справа'][i])).join('')}
 <label>Цвет<input type="color" data-prop="color"></label></div>
 <div class="duo">${['x','y','width','padding','borderRadius','borderWidth'].map((p,i)=>`<label>${['X','Y','Ширина, %','Отступ','Радиус','Рамка'][i]}<input data-prop="${p}" type="number" min="${i<2?-300:0}" max="${i<2?300:100}"></label>`).join('')}</div>
 <label class="fill">Заливка<input type="color" data-prop="backgroundColor"></label>
 ${btn('ref','Передать в чат','chat','primary')}
 <p>Выберите текст на странице. Тяните с Shift для сдвига или за угол для ширины.</p></aside>`;
}
const fileIcon=i=>ic(i===1?'design':'code',15);
function editor(){
 return `<div class="editor ${tree?'':'noTree'}">
 <aside><div class="caps">Файлы</div>${fileNames.map((name,i)=>btn('tab:'+i,fileIcon(i)+name,'',tab===i?'active':'')).join('')}</aside>
 <section><header class="row">${tool('tree','folder','Файлы проекта')}<div class="tabs">${tabs.map(i=>`<div class="row ${i===tab?'active':''}">${btn('tab:'+i,fileIcon(i)+fileNames[i])}${tool('untab:'+i,'close','Закрыть вкладку')}</div>`).join('')}</div>
 ${btn('save','Применить','done','primary apply','Применить · Ctrl + S')}</header>
 <div class="codearea"><pre aria-hidden="true" id="nums"></pre><div><pre id="highlight" aria-hidden="true"></pre><textarea id="source" aria-label="Исходный код" wrap="off" spellcheck="false">${esc(current().files[tab])}</textarea></div></div>
 <footer class="row"><span id="saveState"></span><div class="space"></div>UTF-8　 ${tab===1?'CSS':'HTML'}</footer></section></div>`;
}
function highlight(){
 const el=$('#source'),lines=el.value.split('\n');
 $('#nums').textContent=lines.map((_,n)=>n+1).join('\n');
 const syntax=tab===1?/\/\*.*?\*\/|[\w-]+(?=:)|#[\w]+|[-.\d]+(?:px|vw|em|%)?|[{}]/g:/<\/?[\w-]+|\/?>|"[^"]*"|\b[\w-]+(?==)/g;
 $('#highlight').innerHTML=lines.map(line=>{
   let piece='',pos=0;
   for(const m of line.matchAll(syntax)){
     const token=m[0],tone=/^["#\d.-]/.test(token)?1:/^[<>/{}]/.test(token)?2:3;
     piece+=esc(line.slice(pos,m.index))+`<span class="t${tone}">${esc(token)}</span>`;
     pos=m.index+token.length;
   }
   return piece+esc(line.slice(pos));
 }).join('\n')+'\n';
 $('#saveState').textContent=current().files[tab]===current().versions[current().at].files[tab]?'Сохранено в демо':'Есть изменения';
 syncScroll();
}
function syncScroll(){
 const el=$('#source');
 $('#nums').style.transform='translateY(-'+el.scrollTop+'px)';
 $('#highlight').style.transform=`translate(${-el.scrollLeft}px,${-el.scrollTop}px)`;
}
function workspace(){
 const s=current(),design=mode==='design',code=mode==='code';
 const tabsBar=`<nav class="modes">${modes.map(([k,t,i])=>btn('mode:'+k,`<span>${t}</span>`,i,mode===k?'active':'',t)).join('')}</nav>`;
 const tools=`<div class="row tools">${tool('undo','undo','Отменить','',s.at===0)}${tool('redo','redo','Повторить','',s.at===s.versions.length-1)}
 ${btn('publish','Публикация','publish','primary publish')}</div>`;
 const bar=`<div class="row viewport">
 <select id="page" aria-label="Страница"><option value="0">/ Главная</option><option value="2" ${page===2?'selected':''}>/ О проекте</option></select>
 <div class="space"></div>${['screen','tablet','phone'].map((k,i)=>tool('device:'+i,k,['Компьютер','Планшет','Телефон'][i],device===i?'active':'')).join('')}
 <div class="space"></div>${design?tool('inspector','design','Показать или скрыть свойства',insOpen?'active':''):''}${tool('full',wide?'exit':'full',wide?'Выйти из полноэкранного режима':'На весь экран')}</div>`;
 return `<div class="bench ${wide?'wide':''} ${collapsed?'fold':''} ${mobileChat?'chatOpen':''} ${mode}">
 <header class="worktop row">${btn('home',logo(),'','brand','На главную')}${switcher()}
 ${btn('projects',samples[project].name+ic('down',14),'','projectName')}
 ${concept===0?tabsBar:''}<div class="space"></div>${tools}</header>
 <div class="workbody">${concept===2?tabsBar:''}
 ${chat()}<section class="canvas">
 <div class="row workspaceBar">${tool('collapse','chat','Развернуть или свернуть чат','chatToggle')}${code?`<span class="caps">Редактор кода</span><div class="space"></div>${tool('full',wide?'exit':'full','Полный экран')}`:bar}</div>
 ${code?editor():`<div class="workarea"><div class="board"><iframe title="Проект" sandbox="allow-same-origin" class="device${device}" id="site"></iframe></div>${design&&insOpen?inspector():''}</div>`}
 ${concept===1?tabsBar:''}
 </section></div>
 ${concept===2?`<footer class="statusline row">${ic('cube',14)} ${samples[project].name}　/　${fileNames[code?tab:page]}<div class="space"></div>Версия ${s.at+1}　·　Демо</footer>`:''}</div>`;
}
function draw(){
 route();
 document.body.className=concepts[concept][0];
 document.documentElement.style.colorScheme=concept===1?'light':'dark';
 root.innerHTML=mode==='home'?landing():workspace();
 if(mode==='code'){
   highlight();$('#source').onscroll=syncScroll;
   $('.tabs .active')?.scrollIntoView({block:'nearest',inline:'nearest'});
 }else if(mode!=='home')loadFrame();
 if($('.messages'))$('.messages').scrollTop=$('.messages').scrollHeight;
 if($('#divider'))bindDivider();
}
function trackPointer(e,move,end){
 const owner=e.target.ownerDocument,win=owner.defaultView;
 const events=new AbortController(),settings={signal:events.signal,capture:true};
 const stop=cancelled=>{events.abort();end(cancelled)};
 const matches=m=>m.pointerId===e.pointerId;
 owner.addEventListener('pointermove',m=>{
   if(!matches(m))return;
   if(!m.buttons)return stop(true);
   move(m);
 },settings);
 owner.addEventListener('pointerup',m=>{if(matches(m))stop(false)},settings);
 owner.addEventListener('pointercancel',m=>{if(matches(m))stop(true)},settings);
 owner.addEventListener('keydown',k=>{if(k.key==='Escape')stop(true)},settings);
 win.addEventListener('blur',()=>stop(true),{signal:events.signal});
 e.target.setPointerCapture(e.pointerId);
}
function bindDivider(){
 const bar=$('#divider');
 function width(v){
   const w=Math.min(580,innerWidth*.46,Math.max(300,v));
   root.style.setProperty('--chat',w+'px');bar.setAttribute('aria-valuenow',Math.round(w));
 }
 bar.onpointerdown=e=>{
   const start=$('.chatbox').offsetWidth;
   e.preventDefault();
   const site=$('#site');
   if(site)site.style.pointerEvents='none';
   trackPointer(e,m=>width(start+m.clientX-e.clientX),cancelled=>{
     if(site)site.style.pointerEvents='';
     if(cancelled)width(start);
   });
 };
 bar.onkeydown=e=>{
   if(['ArrowLeft','ArrowRight'].includes(e.key))width($('.chatbox').offsetWidth+(e.key==='ArrowRight'?12:-12));
 };
}


let picked,frameDoc,ring;
function loadFrame(){
 const frame=$('#site'),p=project;
 frame.onload=()=>{
   if(!frame.isConnected)return;
   const doc=frame.contentDocument;
   frameDoc=doc;
   doc.documentElement.style.scrollbarColor='#8886 transparent';
   doc.documentElement.style.scrollbarWidth='thin';
   const style=doc.createElement('style');
   style.textContent=`*{box-sizing:border-box}body{margin:0;display:flex;flex-direction:column;justify-content:space-between;min-height:100dvh;padding:4.5vw 6vw;isolation:isolate;overflow-wrap:anywhere;background:${['#22323b','#f8b497','#887564'][p]}}
   body:before{content:"";position:fixed;inset:0;z-index:-1;background:linear-gradient(${['#00142d44,#040b165c','#ffbeab00,#ffbeab00','#12090425,#19110c88'][p]}),url("scenes.png") ${['54% 0','72% 50%','52% 100%'][p]} / auto 304% no-repeat}
   ${p===1?'body:before{height:min(76dvh,49vw);margin:auto;mask-image:linear-gradient(transparent,#000 7%,#000 92%,transparent)} header a{background:#ffcfbacc;border-radius:20px;padding:5px 12px}':'header,small,p,footer{text-shadow:0 1px 5px #1118}'}
   a{color:inherit;text-decoration:none;cursor:pointer}
   header,footer{display:flex;align-items:center;gap:3vw;font:500 clamp(12px,1.5vw,17px) 'Segoe UI',sans-serif}
   b{margin-right:auto;letter-spacing:${p===0?'.16em':'-.04em'};font-size:clamp(18px,2.7vw,34px)}
   main{padding-block:52px}
   small,footer span{font:12px Consolas,monospace;letter-spacing:.14em}
   footer{justify-content:space-between}
   h1{line-height:.98;margin:20px 0;${p===1?'width:44%;':''}}
   p{font:clamp(15px,1.9vw,22px)/1.45 'Segoe UI',sans-serif;margin:${p===0?'0 auto':'0'};max-width:${p===1?'40%':'445px'}}
   button{border:0;font:600 clamp(14px,1.4vw,17px) 'Segoe UI';padding:14px 23px;margin-top:30px;cursor:pointer}
   @media(min-width:641px) and (max-height:640px){body{padding-block:3vh}main{padding-block:3vh}main h1{font-size:min(10vw,16vh);margin:2vh 0}main p{font-size:min(17px,3.8vh)}main button{margin-top:3vh}footer{padding-top:2vh}}
   @media(max-width:640px){body{padding:24px 6vw}main h1{font-size:14vw}header{flex-wrap:wrap}header a{padding:4px 6px}
   ${p===1?'body:before{display:none}main:after{content:"";display:block;margin:10px -6vw 0;height:min(40vh,80vw);background:url("scenes.png") 81% 50% / auto 304% no-repeat;mask-image:linear-gradient(transparent,black 12%,black 93%,transparent)} main{padding:34px 0 12px}main h1{width:100%;font-size:12vw}p{max-width:100%}':'body:before{background-position:66% '+(p===0?'0':'100%')+'}'}}`;
   doc.head.append(style);
   const css=doc.createElement('style');
   css.textContent=current().files[1].replace(/@import[^;]*;?|url\s*\([^)]*\)/gi,'');
   doc.head.append(css);
   // Limit the code playground to static, local layout primitives.
   const template=doc.createElement('template');
   template.innerHTML=current().files[page];
   for(const node of template.content.querySelectorAll('*')){
     if(!/^(HEADER|B|SMALL|A|H[1-6]|MAIN|BUTTON|P|SPAN|FOOTER|BR|DIV|SECTION|STRONG|EM|UL|LI|NAV|ARTICLE)$/.test(node.tagName)){node.remove();continue}
     for(const a of [...node.attributes]){
       if(!['class','style','id'].includes(a.name)&&!(a.name==='href'&&['index.html','about.html'].includes(a.value)))node.removeAttribute(a.name);
     }
   }
   doc.body.append(template.content);
   doc.addEventListener('click',e=>{
     e.preventDefault();
     if(mode==='design')return;
     if(e.target.closest('a')){page=e.target.closest('a').getAttribute('href')==='about.html'?2:0;draw()}
     else if(e.target.closest('button'))popup(samples[project].cta,samples[project].list.map(v=>btn('detail',v+' '+ic('go'))).join(''));
   });
   doc.onkeydown=e=>{if(e.key==='Escape'&&wide)toggleFull();if(e.altKey&&['1','2','3'].includes(e.key)){e.preventDefault();pickConcept(+e.key-1)}};
   if(mode==='design')bindSelection(doc);
 };
 frame.srcdoc='<!doctype html><html lang="ru"><head><meta http-equiv="Content-Security-Policy" content="default-src \u0027none\u0027; img-src \u0027self\u0027 file:;style-src \u0027unsafe-inline\u0027"><meta charset="utf-8"></head><body></body></html>';
}
function elements(){
 return [...frameDoc.body.querySelectorAll('*')].filter(el=>el!==ring&&!el.children.length&&el.textContent.trim());
}
function moveRing(){
 if(!picked||!picked.isConnected)return;
 const rect=picked.getBoundingClientRect();
 Object.assign(ring.style,{left:rect.left-3+'px',top:rect.top-3+'px',width:rect.width+6+'px',height:rect.height+6+'px'});
}
function readField(prop){
 const cs=frameDoc.defaultView.getComputedStyle(picked);
 if(prop==='text')return picked.textContent;
 if(prop==='width')return Math.round(picked.offsetWidth/picked.parentElement.clientWidth*100);
 if(prop==='x'||prop==='y')return parseInt(picked.style.translate.split(' ')[prop==='x'?0:1])||0;
 if(prop==='fontFamily')return cs.fontFamily.split(',')[0].replaceAll('"','');
 if(prop==='color'||prop==='backgroundColor')return '#'+cs[prop].match(/\d+/g).slice(0,3).map(v=>(+v).toString(16).padStart(2,'0')).join('');
 return Math.round(parseFloat(cs[prop]))||0;
}
function selectElement(el){
 if(!el)return;
 picked=el;selected=el.tagName.toLowerCase();
 moveRing();
 if(!$('#target'))return;
 $('#target').innerHTML=elements().map((n,i)=>`<option value="${i}" ${n===el?'selected':''}>${labels[n.localName]||n.localName} · ${esc(n.textContent.slice(0,19))}</option>`).join('');
 document.querySelectorAll('[data-prop]').forEach(f=>f.value=readField(f.dataset.prop));
 const align=frameDoc.defaultView.getComputedStyle(el).textAlign;
 document.querySelectorAll('.aligns button').forEach(b=>b.classList.toggle('active',b.dataset.act==='align:'+align));
}
function changeProp(prop,v){
 if(!picked)return;
 const st=picked.style;
 if(prop==='text')picked.textContent=v;
 else if(prop==='x'||prop==='y')st.translate=(prop==='x'?v:readField('x'))+'px '+(prop==='y'?v:readField('y'))+'px';
 else if(prop==='width'){if(frameDoc.defaultView.getComputedStyle(picked).display==='inline')st.display='inline-block';st.width=v+'%'}
 else if(prop==='textAlign'){st.textAlign=v;if(['BUTTON','SMALL','B','A'].includes(picked.tagName))st.display='block',st.width='100%'}
 else{
   if(prop==='borderWidth')st.borderStyle='solid';
   st[prop]=['fontSize','padding','borderRadius','borderWidth'].includes(prop)?v+'px':v;
 }
 moveRing();
}
function snapshot(){
 if(!ring||!frameDoc?.body)return;
 current().files[page]=[...frameDoc.body.childNodes].filter(n=>n!==ring).map(n=>n.outerHTML??esc(n.textContent)).join('');
 push('Оформление · '+(labels[selected]||selected));
 updateUndo();
}
function updateUndo(){
 const s=current();
 for(const [a,d] of [['undo',s.at===0],['redo',s.at===s.versions.length-1]])if($('[data-act="'+a+'"]'))$('[data-act="'+a+'"]').disabled=d;
}
function bindSelection(doc){
 picked=null;
 const color=['#8782ff','#2549ff','#ff862d'][concept];
 ring=doc.createElement('div');
 ring.style.cssText='position:fixed;pointer-events:none;border:2px solid '+color+';box-shadow:0 0 0 1px #fff8;z-index:2000';
 const grip=doc.createElement('i');
 grip.style.cssText='position:absolute;bottom:-8px;right:-8px;width:15px;height:15px;background:'+color+';border:2px solid white;pointer-events:auto;cursor:ew-resize;touch-action:none';
 ring.append(grip);doc.body.append(ring);
 doc.body.style.cursor='crosshair';
 const items=elements();
 selectElement(items.find(e=>e.localName===selected)||items.find(e=>e.localName==='h1')||items[0]);
 doc.addEventListener('scroll',moveRing);
 doc.defaultView.onresize=moveRing;
 doc.onpointerdown=e=>{
   const sizing=e.target===grip;
   if(!sizing&&!elements().includes(e.target))return;
   e.preventDefault();
   if(!sizing)selectElement(e.target);
   if(!sizing&&!e.shiftKey)return;
   const x=readField('x'),y=readField('y'),w=readField('width'),start=picked.style.cssText;
   trackPointer(e,m=>{
     const dx=m.clientX-e.clientX,dy=m.clientY-e.clientY;
     if(sizing)changeProp('width',Math.min(100,Math.max(10,Math.round(w+100*dx/picked.parentElement.clientWidth))));
     else{changeProp('x',Math.min(300,Math.max(-300,x+Math.round(dx))));changeProp('y',Math.min(300,Math.max(-300,y+Math.round(dy))))}
     selectElement(picked);
   },cancelled=>{
     if(cancelled){picked.style.cssText=start;selectElement(picked)}
     else snapshot();
   });
 };
}


function welcome(s,first=true){
 const items=s.log;
 const v=s.at+1;
 items.push({text:first?'Собрал «'+samples[project].name+'». Можно проверить навигацию или выбрать элемент в режиме «Дизайн».':'Обновил оформление выбранного блока. Посмотрите результат и сравните с предыдущей версией.',v,model,first});
}
function finish(){
 if(!loading)return;
 clearTimeout(timer);
 const s=current(),last=s.log.at(-1),first=s.log.length===1;
 if(!first){
   const tone=/оранж|тёпл|ярч/.test(last.text.toLowerCase())?'#ff965a':'#8188fb';
   const tag=last.tag||'button';
   s.files[1]+='\n\n/* Демо-правка */\n'+tag+' {\n  '+(tag==='button'?'background: '+tone+' !important;\n  color: #141414;':'color: '+tone+' !important;\n  font-weight: 700;')+'\n}';
   push('Правка ИИ · '+tag);
 }
 welcome(s,first);
 loading=false;
}
function resetInput(){draft='';attached=[];mention='';refTag=''}
function enter(n,generate=false){
 finish();project=n;
 tab=page=0;device=0;tabs=[0,1];selected='h1';mobileChat=wide=collapsed=false;insOpen=true;
 mode='preview';
 const s=current();
 if(!generate&&!s.log.length){s.log.push(introMsg());welcome(s)}
 if(!generate)resetInput();
 draw();scrollTo(0,0);
}
function send(){
 if(loading)return;
 if(!draft.trim()&&!attached.length){
   $('#prompt').focus();
   toast('Опишите идею или выберите пример');return;
 }
 const message={user:true,text:draft.trim()||'Используй вложение как пример',files:attached,ref:mention,tag:mention?refTag:''};
 if(mode==='home'){
   const n=/науш|магаз|аудио|товар|музык/i.test(draft)?1:/портфол|архит|студи|галере/i.test(draft)?2:0;
   enter(n,true);
 }
 const s=current();
 s.log.push(message);resetInput();loading=true;draw();
 timer=setTimeout(()=>{finish();draw()},1150);
}
function saveCode(){
 if(mode==='code'){
   push('Код · '+fileNames[tab]);
   updateUndo();
   highlight();
 }
}
function toggleFull(){
 wide=!wide;
 document.querySelector('.bench').classList.toggle('wide',wide);
 document.querySelector('[data-act="full"]').outerHTML=tool('full',wide?'exit':'full',wide?'Выйти из полноэкранного режима':'На весь экран');
}
function pickConcept(n){
 if(mode==='code')saveCode();
 modal.close();concept=n;
 draw();
}
function compare(){
 popup('Три концепции',`<p>Переключайте стиль без потери текущего экрана. Быстрый переход — Alt + 1, 2 или 3.</p>
 ${concepts.map(([id,note,sub],i)=>btn('pick:'+i,`<i class="swatch sw${i}">0${i+1}</i><span>${note}<small>${sub}</small></span><div class="space"></div>${ic(i===concept?'done':'right')}`,'','choice')).join('')}
 <p>Открыть экран</p><div class="row destinations">${[['home','Старт','home'],...modes].map(([m,t,i])=>btn('jump:'+m,t,i,m===mode?'active':'')).join('')}</div>
 <small>Локальный прототип. Изменения хранятся до перезагрузки. Вход, ИИ и публикация — демонстрационные.</small><a class="compareLink" href="compare.html" target="_blank" rel="noopener">Все 12 экранов рядом ↗</a>`);
}
function projectsList(){
 popup('Проекты',`<input aria-label="Поиск проектов" placeholder="Поиск по названию" id="find"><div class="results">${samples.map((p,i)=>btn('open:'+i,cover(i)+`<span>${p.name}<small>${p.type}</small></span>`,'','choice')).join('')}</div><p id="empty" hidden>Ничего не найдено</p>${btn('home','Новый проект','add','primary')}`);
 $('#find').focus();
}
function action(a){
 const [k,v]=a.split(':'),n=Number(v);
 if(k!=='switch'&&k!=='pick')modal.close();
 if(mode==='code')saveCode();
 switch(k){
 case 'switch':return compare();
 case 'pick':return pickConcept(n);
 case 'jump':
   if(v==='home')return action('home');
   if(mode==='home')enter(concept);
   mobileChat=wide=false;mode=v;break;
 case 'home':finish();resetInput();mode='home';scrollTo(0,0);break;
 case 'signup':case 'login':
   return popup(k==='login'?'Вход':'Регистрация',`<p>В этом прототипе можно примерить профиль Анны без пароля и передачи данных.</p>${btn('sign','Продолжить как Анна','right','primary')+btn(k==='login'?'signup':'login',k==='login'?'Регистрация':'Войти')}`);
 case 'sign':signed=true;break;
 case 'account':return popup('Анна · Демо',btn('projects','Мои проекты','folder')+btn('logout','Выйти'));
 case 'logout':signed=false;break;
 case 'detail':return toast('Вы выбрали вариант в демонстрационном проекте');
 case 'projects':case 'search':return projectsList();
 case 'next':case 'prev':featured=(featured+(k==='next'?1:2))%3;break;
 case 'prompt':draft=samples[n].job;$('#prompt').value=draft;$('#prompt').focus();return;
 case 'open':return enter(n);
 case 'attach':return $('#files').click();
 case 'remove':attached.splice(n,1);break;
 case 'unref':mention='';break;
 case 'suggest':draft='Сделай кнопку ярче и добавь тёплый акцент';$('#prompt').value=draft;$('#prompt').focus();return;
 case 'send':return send();
 case 'mode':mode=v;mobileChat=false;insOpen=true;break;
 case 'device':device=n;break;
 case 'collapse':
   if(matchMedia('(max-width: 860px)').matches)mobileChat=!mobileChat;
   else collapsed=!collapsed;
   break;
 case 'full':return toggleFull();
 case 'viewFile':mode='code';mobileChat=false;return action('tab:'+n);
 case 'tab':if(!tabs.includes(n))tabs.push(n);tab=n;if(tab!==1)page=tab;if($('.canvas').clientWidth<=730)tree=false;break;
 case 'untab':tabs=tabs.filter(t=>t!==n);if(!tabs.length)tabs=[0];if(tab===n)tab=tabs.at(-1);break;
 case 'tree':tree=!tree;break;
 case 'save':return toast('Изменения применены к макету');
 case 'align':changeProp('textAlign',v);selectElement(picked);snapshot();return;
 case 'hideInspector':insOpen=false;break;
 case 'inspector':insOpen=!insOpen;break;
 case 'ref':
   refTag=selected;mention=(labels[selected]||selected)+' · '+(picked?.textContent||'').slice(0,30);
   collapsed=false;mobileChat=innerWidth<=860;
   draw();$('#prompt').focus();return;
 case 'history':
   return popup('История версий',current().versions.map((x,i)=>btn('restore:'+i,'v'+(i+1)+'　'+esc(x.title),i===current().at?'done':'history',i===current().at?'active':'')).reverse().join(''));
 case 'restore':return restore(n);
 case 'undo':return restore(current().at-1);
 case 'redo':return restore(current().at+1);
 case 'publish':return popup('Публикация',`<p>Предпросмотр публикации. Сайт останется на этом устройстве.</p><code>${concepts[project][0]}.vavicraft.example</code>${btn('confirm','Проверить публикацию','publish','primary')}`);
 case 'confirm':return toast('Демо готово. Сайт не опубликован в интернете.');
 default:return;
 }
 draw();
}
document.addEventListener('click',e=>{
 const button=e.target.closest('button[data-act]');
 if(button)action(button.dataset.act);

});
modal.addEventListener('click',e=>{
 if(e.target!==modal)return;
 const r=modal.getBoundingClientRect();
 if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)modal.close();
});
document.addEventListener('input',e=>{
 const el=e.target;
 if(el.id==='prompt')draft=el.value;
 if(el.id==='source'){
   current().files[tab]=el.value;highlight();
   $('[data-act="undo"]').disabled=false;
 }
 if(el.id==='find'){
   const rows=[...document.querySelectorAll('.results button')];
   rows.forEach(row=>row.hidden=!row.textContent.toLowerCase().includes(el.value.toLowerCase()));
   $('#empty').hidden=rows.some(row=>!row.hidden);
 }
 if(el.dataset.prop&&el.validity.valid&&(el.type!=='number'||el.value!==''))changeProp(el.dataset.prop,el.value);
});
document.addEventListener('change',e=>{
 const el=e.target;
 if(el.id==='model')model=el.value;
 if(el.id==='page'){page=tab=+el.value;if(!tabs.includes(page))tabs.push(page);draw()}
 if(el.id==='target')selectElement(elements()[+el.value]);
 if(el.dataset.prop){snapshot();selectElement(picked)}
 if(el.id==='files'){
   for(const f of el.files)attached.push({name:f.name,url:/^image\/(png|jpeg|webp|gif)$/.test(f.type)?URL.createObjectURL(f):''});
   el.value='';draw();
 }
});
document.addEventListener('keydown',e=>{
 if(e.altKey&&['1','2','3'].includes(e.key)){e.preventDefault();pickConcept(+e.key-1);return}
 if(modal.open)return;
 if(e.key==='Escape'){
   if(wide)toggleFull();
   else if(mobileChat){mobileChat=false;draw()}
 }
 if(e.target.id==='prompt'&&e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();send()}
 if(e.ctrlKey||e.metaKey){
   if(e.code==='KeyK'){e.preventDefault();projectsList()}
   if(e.code==='KeyS'&&mode==='code'){e.preventDefault();action('save')}
 }
});
const [initial,screenMode]=location.hash.slice(1).split('/');
concept=Math.max(0,concepts.findIndex(c=>c[0]===initial));
function route(){
 history.replaceState(null,'','#'+concepts[concept][0]+(mode==='home'?'':'/'+mode));
}
if(modes.some(([name])=>name===screenMode))action('jump:'+screenMode);
else draw();

