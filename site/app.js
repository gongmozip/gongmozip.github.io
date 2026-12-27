// 날짜는 보는 사람의 위치와 상관없이 한국 시간 기준
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const kst=o=>new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',...o}).format(new Date());
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul'}).format(new Date()),thisM=today.slice(0,7);
const esc=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const pad=n=>String(n).padStart(2,'0');
const left=d=>Math.round((Date.parse(d)-Date.parse(today))/864e5);
const dl=d=>left(d)?'D-'+left(d):'오늘 마감';
const dot=d=>d.slice(5).replace('-','.');
const kday=d=>{const [,m,a]=d.split('-').map(Number);return `${m}월 ${a}일`};
const shift=(s,n)=>{const [y,m]=s.split('-').map(Number),t=new Date(Date.UTC(y,m-1+n,1));return t.getUTCFullYear()+'-'+pad(t.getUTCMonth()+1)};
const who=c=>{
  if(!c.who.length)return '';
  if(c.who.includes('누구나'))return '전 국민';
  const has=x=>c.who.some(w=>w.includes(x)),r=[];
  if(has('대학생')&&has('대학원생'))r.push('대학(원)생');else if(has('대학생'))r.push('대학생');else if(has('대학원생'))r.push('대학원생');
  c.who.forEach(w=>{if(!w.includes('대학')&&!['어린이','초등학생','중학생','고등학생','청소년'].includes(w))r.push(w)});
  if(['중학생','고등학생','청소년'].some(has))r.push('청소년');
  return r.join(' · ');
};

// all은 작품이나 아이디어를 내는 공모전, etc는 상시·기타. 달력, 한눈에 보기, 마감 알림은 all만 쓴다
const FIELDS=['전체','영상·사진','디자인','기획·마케팅','글·논문','IT·과학','기타'];
// NEW: 올라온 지 3일 안인 공모전. born은 공고가 처음 올라온 날이고, 정말 새것이 있을 때만 버튼과 표시가 나온다
const fresh=c=>!!c.born&&left(c.born)>=-3;
let all=[],etc=[],ym=thisM,last=thisM,day='',field='전체',view='home',tab='calendar',ready=false,failed=false;

// 즐겨찾기는 이 기기에만 저장한다. 저장이 막힌 브라우저에서도 화면은 그대로 돈다
let fav=new Set();
try{fav=new Set(JSON.parse(localStorage.getItem('fav')||'[]'))}catch{}
const keep=()=>{try{localStorage.setItem('fav',JSON.stringify([...fav]))}catch{}};

const row=(c,when)=>{
  const w=who(c),none=!w&&!c.prize;
  return `<article class="row"><span class="pic">${c.img?`<img src="posters/${c.id}.webp" alt="" loading="lazy">`:''}${fresh(c)?'<em class="new">NEW</em>':''}</span><div>
<p class="top"><b class="dd">${dl(c.end)}</b>${esc(c.host)}</p>
<h4><a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.title)}</a></h4>
${none?'<p class="unk">대상·상금은 공고에서 확인</p>':`<p class="${w?'':'unk'}">${w?esc(w):'대상은 공고에서 확인'}</p><p class="${c.prize?'won':'unk'}">${c.prize?'상금 '+esc(c.prize):'상금은 공고에서 확인'}</p>`}
<p class="per">${c.start?dot(c.start)+' ~ '+dot(c.end):dot(c.end)+'까지'}${when&&c.born?' · '+posted(c.born):''}</p></div>
<button class="fav" data-fav="${c.id}" aria-pressed="${fav.has(c.id)}" aria-label="${esc(c.title)} 즐겨찾기"><svg viewBox="0 0 24 24"><path d="M12 2.6l2.7 6.500 7 .5-5.400 4.500 1.700 6.800L12 17.200l-6 3.700 1.700-6.800L2.300 9.600l7-.5z"/></svg></button></article>`;
};
const isIn=(c,f)=>f==='전체'||(f==='NEW'?fresh(c):c.field.includes(f)),inField=c=>isIn(c,field);
const cmp=(k,s)=>(a,b)=>{const x=a[k]||'',y=b[k]||'';return x<y?-s:x>y?s:b.pop-a.pop},byEnd=cmp('end',1);
// 목록 순서. 마감 빠른 순은 달력에 펴 둔 달만, 나머지 둘은 누르면 달과 상관없이 전부 세운다. 고른 순서는 칸마다 따로 기억한다
const SORTS={end:['마감 빠른 순',byEnd],long:['기간 많이 남은 순',cmp('end',-1)],born:['최신순',cmp('born',-1)]};
let sorts={},whole=true;
const posted=d=>({0:'오늘',[-1]:'어제'}[left(d)]||dot(d))+' 올라옴';
const src=()=>tab==='etc'?etc:tab==='favorites'?[...all,...etc].sort(byEnd):all;
const pool=()=>src().filter(tab==='calendar'?inField:c=>tab==='etc'||fav.has(c.id));   // 분야는 공모전에서만 고른다
const group=L=>{const by={};L.forEach(c=>(by[c.end]??=[]).push(c));return by};
const span=s=>{const [y,m]=s.split('-').map(Number);return [y,m,new Date(Date.UTC(y,m-1,1)).getUTCDay(),new Date(Date.UTC(y,m,0)).getUTCDate()]};

const FAIL='<p class="none">목록을 불러오지 못했어요.<br>새로고침해 주세요.</p>';
function drawMini(){
  const by=group(pool()),[,m,first,n]=span(ym);let h='<i></i>'.repeat(first);
  for(let d=1;d<=n;d++){
    const k=`${ym}-${pad(d)}`,c=(by[k]||[]).length,w=(first+d-1)%7,cls=[w===0&&'sun',w===6&&'sat',k===today&&'now'].filter(Boolean).join(' ');
    h+=c?`<button class="${cls}" data-d="${k}" aria-pressed="${k===day}" aria-label="${m}월 ${d}일 마감 ${c}건"><span>${d}</span><b>${c}</b></button>`:`<span class="${cls}"><span>${d}</span></span>`;
  }
  $('#mini').innerHTML=h;
}
function drawList(){
  const q=$('#q').value.trim().toLowerCase(),f=tab==='favorites',o=tab==='etc',s=sorts[tab]||'end',month=s==='end'||!whole,hit=c=>q.split(/\s+/).every(w=>(c.title+' '+c.host).toLowerCase().includes(w));let L=pool().sort(SORTS[s][1]),t,more='',part=false;
  if(q){L=L.filter(hit);t=`검색 결과 ${L.length}건`;const n=!f&&!o&&etc.filter(hit).length;if(n)more=`<p class="more"><a class="btn" href="#etc">상시·기타에서 ${n}건 보기</a></p>`}
  else if(day){L=L.filter(c=>c.end===day);t=`${kday(day)} 마감 ${L.length}건`}
  else if(f||o)t=`${f?'즐겨찾기':'상시·기타'} ${L.length}건`;
  else if(field==='NEW')t=`새로 올라온 공모전 ${L.length}건`;   // 새것은 달과 상관없이 전부
  else if(month){L=L.filter(c=>c.end.startsWith(ym));t=`${+ym.slice(5)}월 마감 ${L.length}건`;part=s!=='end'}
  else t=`${field==='전체'?'공모전 전체':field==='기타'?'기타 분야':field} ${L.length}건`;
  $$('.sort button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.s===s));
  $('#clear').hidden=!(day||part)||!!q;$('#lfields').hidden=f||o;$('#hint').hidden=!o;$('#q').placeholder=o?'상시·기타 검색':'공모전 검색';
  if(!ready){$('#lt').textContent=failed?'':'불러오는 중';$('#rows').innerHTML=failed?FAIL:'';return}
  $('#lt').textContent=t;
  $('#rows').innerHTML=(L.map(c=>row(c,s==='born')).join('')||`<p class="none">${q?`찾는 ${o?'공고가':'공모전이'} 없어요.<br>다른 단어로 검색해 보세요.`:o?'지금은 모아 둔 공고가 없어요.':f?'아직 담아 둔 공모전이 없어요.<br>목록에서 별을 누르면 여기에 모여요.':`${month?'이 달에 마감하는':'지금은'} ${field==='전체'?'':field==='기타'?'기타 분야 ':field+' '}공모전이 ${month?'아직 ':''}없어요.`}</p>`)+more;
}

// 한눈에 보기: 주 단위로 빈칸 없이 이어서 채운다. 이번 달은 이번 주부터 시작하고, 남은 주가 적으면 다음 달 끝까지 보여 준다
const DAY=864e5,iso=t=>new Date(t).toISOString().slice(0,10);
let wide='';
function drawWall(){
  if(failed){$('#wall').innerHTML=FAIL;return}
  const by=group(all.filter(inField)),[y,m]=span(ym);
  let a=Date.UTC(y,m-1,1),z=Date.UTC(y,m,0);wide='';
  if(ym===thisM)a=Math.max(a,Date.parse(today));
  a-=new Date(a).getUTCDay()*DAY;
  if((z-a)/DAY<21&&ym<last){z=Date.UTC(y,m+1,0);wide=shift(ym,1)}
  z+=(6-new Date(z).getUTCDay())*DAY;
  let h='';
  for(let t=a;t<=z;t+=DAY){
    const k=iso(t),d=+k.slice(8),mm=+k.slice(5,7),L=(by[k]||[]).slice().sort((p,q)=>q.img-p.img||fresh(q)-fresh(p)||q.pop-p.pop),w=new Date(t).getUTCDay();
    const cls=[w===0&&'sun',w===6&&'sat',k===today&&'now',k<today&&'past',L.some(c=>c.img&&fresh(c))&&'has'].filter(Boolean).join(' '),n=`<span>${d===1?mm+'/':t===a?`<i>${mm}/</i>`:''}${d}</span>`;
    h+=L.length?`<button class="${cls}" data-d="${k}" aria-label="${mm}월 ${d}일 마감 ${L.length}건">${n}<b>${L.length}건</b><span class="ps">${L.filter(c=>c.img).slice(0,4).map(c=>`<img src="posters/${c.id}.webp" alt="" loading="lazy">`).join('')}</span></button>`:`<span class="${cls}">${n}</span>`;
  }
  $('#wall').innerHTML=`<div class="days">${h}</div>`;
  if(wide)$('.ymt').textContent=`${m}월 · ${+wide.slice(5)}월`;
}
function draw(){
  const S=src();last=S.length?S[S.length-1].end.slice(0,7):thisM;if(ym>last)ym=last;
  const [y,m]=span(ym);
  $('.ymt').innerHTML=`<i>${y}년 </i>${m}월`;
  $$('[data-go="-1"]').forEach(b=>b.disabled=ym<=thisM);$$('[data-go="1"]').forEach(b=>b.disabled=ym>=last);
  if(view==='cal'){drawMini();drawList()}
  if(view==='big')drawWall();
}

// 컴퓨터에서는 창 위쪽 바를 잡고 끌 수 있고, 달력 창은 오른쪽 아래 모서리로 크기를 바꾼다. 누른 창이 맨 앞으로 온다. 폰은 창이 위아래로 쌓여 있어서 움직이지 않는다
const pc=matchMedia('(min-width:860px)'),at=new Map();let z=1;
function front(w){w.style.zIndex=++z;if(w.closest('.side'))$('.side').style.zIndex=z}
function move(w,x,y){   // 바가 화면 밖이나 작업 표시줄 아래로 사라지지 않게. 왼쪽으로는 버튼 옆에 다시 잡을 자리까지 남긴다
  const [a,b]=at.get(w)||[0,0],r=w.getBoundingClientRect(),l=r.left-a,t=r.top-b,low=innerHeight-$('.task').offsetHeight-46;
  x=Math.round(Math.min(innerWidth-120-l,Math.max(220-r.width-l,x)));y=Math.round(Math.max(-t,Math.min(low-t,y)));
  at.set(w,[x,y]);w.style.translate=`${x}px ${y}px`;
}
// 오른쪽 아래 모서리를 끌면 왼쪽 위는 그대로 두고 크기만 바뀐다. 창이 세로 가운데에 놓이므로 달라진 높이의 반만큼 옮겨 준다
function size(w,wd,ht){
  const [x,y]=at.get(w)||[0,0],r=w.getBoundingClientRect(),lim=(v,lo,hi)=>Math.max(lo,Math.min(v,hi));
  wd=Math.round(lim(wd,800,innerWidth-r.left));const half=Math.round((lim(ht,460,innerHeight-$('.task').offsetHeight-r.top)-r.height)/2);
  w.style.setProperty('--ww',wd+'px');w.style.setProperty('--hh',r.height+half*2+'px');
  at.set(w,[x,y+half]);w.style.translate=`${x}px ${y+half}px`;
}
function fit(){if(pc.matches)at.forEach(([x,y],w)=>{if(!w.offsetWidth||w.classList.contains('full'))return;move(w,x,y);
  if(w.style.getPropertyValue('--ww')){const r=w.getBoundingClientRect();size(w,r.width,r.height)}})}
addEventListener('resize',fit);
document.addEventListener('pointerdown',e=>{
  const w=e.target.closest('.win:not(.menu)'),grip=e.target.closest('.grip'),bar=grip||e.target.closest('.bar');
  if(!w||!pc.matches)return;
  front(w);
  if(!bar||e.button||e.target.closest('a,button')||w.classList.contains('full'))return;
  const [a,b]=at.get(w)||[0,0],r=w.getBoundingClientRect(),off=new AbortController(),o={signal:off.signal};let far=false;
  bar.setPointerCapture(e.pointerId);w.classList.add('drag');
  bar.addEventListener('pointermove',v=>{const x=v.clientX-e.clientX,y=v.clientY-e.clientY;if(far||Math.hypot(x,y)>3){far=true;grip?size(w,r.width+x,r.height+y):move(w,a+x,b+y)}},o);
  const end=()=>{off.abort();w.classList.remove('drag');
    if(far){const no=v=>v.stopPropagation();addEventListener('click',no,true);setTimeout(()=>removeEventListener('click',no,true))}};   // 끌고 놓은 것을 누른 것으로 치지 않는다
  bar.addEventListener('pointerup',end,o);bar.addEventListener('pointercancel',end,o);
});

// 창 열고 닫기는 주소의 # 뒤로 정해서, 폰의 뒤로 가기로도 닫힌다
// #all은 포스터로 채운 한눈에 보기(기본), #calendar는 숫자 달력과 목록. 같은 창 안에서 노란 버튼으로 오간다
let carry=false;   // carry: 검색어를 들고 다른 칸으로 넘어간다
function route(){
  const h=location.hash.slice(1),was=view+tab,t=h==='all'?'calendar':h;
  view=h==='all'?'big':['calendar','etc','favorites'].includes(h)?'cal':'home';
  if(view!=='home'&&tab!==t){tab=t;day='';if(!carry)$('#q').value=''}carry=false;
  document.body.dataset.view=view;document.body.dataset.tab=tab;
  $$('dialog[open]').forEach(d=>d.close());menu(false);
  $$('.tabs a[data-tab]').forEach(a=>a.toggleAttribute('aria-current',a.dataset.tab===tab));
  if(view!=='home'){
    const big=view==='big',s=$('#swap');
    s.href=big?'#calendar':'#all';s.firstElementChild.src=`a/${big?'calendar':'posters'}.svg`;s.lastElementChild.textContent=big?'달력으로 보기':'한눈에 보기';
    $('[data-task=cal]').href='#'+h;if(tab==='calendar')$('.tabs [data-tab=calendar]').href='#'+h;   // 내렸다 열거나 다른 칸에 다녀와도 보던 화면 그대로
  }
  tasks();
  draw();if(was!==view+tab){scrollTo(0,0);$('#rows').scrollTop=0}
  front($(view==='home'?'.home':'#cal'));fit();
}
function menu(on){$('#menu').hidden=!on;$('#start').setAttribute('aria-expanded',on)}
// 날짜 창은 최소화하면 작업 표시줄에 남고, 거기서 누르면 보던 자리 그대로 다시 열린다
let dayw=null;   // {k:날짜, f:분야, top:보던 자리, min:최소화}
function openDay(k){dayw={k,f:field,top:0};showDay()}
function showDay(){
  const {k,f,top}=dayw,L=all.filter(c=>c.end===k&&isIn(c,f));dayw.min=false;
  $('#dayt').textContent=`${kday(k)} 마감 ${L.length}건`;$('#dayl').innerHTML=L.map(c=>row(c)).join('');
  if(!$('#dayd').open)$('#dayd').showModal();$('#dayl').scrollTop=top;tasks();fit();
}
function tasks(){
  $$('[data-task]').forEach(a=>{const t=a.dataset.task;a.toggleAttribute('aria-current',t==='day'?!!dayw&&!dayw.min:view!=='home');
    if(t==='day'){a.hidden=!dayw;if(dayw)a.querySelector('span').textContent=kday(dayw.k)+' 마감'}});
  $('.task').dataset.n=$$('[data-task]:not([hidden])').length;
}
$('#daymin').onclick=()=>{dayw.top=$('#dayl').scrollTop;dayw.min=true;$('#dayd').close();tasks();$('[data-task=day]').focus()};
$('[data-task=day]').onclick=()=>dayw&&showDay();
$('#dayd').addEventListener('close',()=>{if(dayw&&!dayw.min&&!$('#dayd').open)dayw=null;tasks()});

$$('[data-go]').forEach(b=>b.onclick=()=>{ym=shift(ym,+b.dataset.go);day='';whole=false;draw();$('#rows').scrollTop=$('.wall').scrollTop=0});
$('#now').onclick=()=>{ym=thisM;day='';whole=false;$('#q').value='';draw();$('#rows').scrollTop=0};
$('#clear').onclick=()=>{day='';whole=true;draw();$('#rows').scrollTop=0};
// 순서 버튼과 크기 손잡이는 여기서 만든다. 새로 올린 직후 예전 index.html 을 들고 있는 사람에게도 똑같이 나온다
$('#rows').insertAdjacentHTML('beforebegin',`<div class="sort" role="group" aria-label="목록 순서">${Object.entries(SORTS).map(([k,[n]])=>`<button data-s="${k}">${n}</button>`).join('')}</div>`);
$('.sort').onclick=e=>{const b=e.target.closest('button');if(!b)return;sorts[tab]=b.dataset.s;whole=true;if(b.dataset.s==='long')day='';   // 한 날짜 안에서는 남은 기간이 다 같다
  draw();$('#rows').scrollTop=0};
$('#cal').insertAdjacentHTML('beforeend','<i class="grip" title="끌어서 창 크기 바꾸기" aria-hidden="true"></i>');
$('#q').oninput=drawList;
$('#mini').onclick=e=>{const b=e.target.closest('[data-d]');if(!b)return;const k=b.dataset.d;day=day===k?'':k;$('#q').value='';draw();$('#rows').scrollTop=0;
  $(`#mini [data-d="${k}"]`)?.focus({preventScroll:true});
  if(day&&matchMedia('(max-width:859px)').matches)$('.find').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})};
$('#wall').onclick=e=>{const b=e.target.closest('[data-d]');if(b)openDay(b.dataset.d)};
// 분야 버튼은 목록과 한눈에 보기에 똑같이 있고, 한쪽에서 고르면 다른 쪽에도 이어진다
const chips=n=>$$('.fields').forEach(e=>e.innerHTML=FIELDS.map((f,i)=>`<button class="btn" data-f="${f}" aria-pressed="${f===field}">${f}</button>`+(i||!n?'':`<button class="btn nw" data-f="NEW" aria-pressed="false" aria-label="새로 올라온 공모전 ${n}건">NEW ${n}</button>`)).join(''));
chips(0);
$$('.fields').forEach(e=>e.onclick=v=>{const b=v.target.closest('button');if(!b)return;field=b.dataset.f;
  $$('.fields button').forEach(x=>x.setAttribute('aria-pressed',x.dataset.f===field));
  if(day&&!pool().some(c=>c.end===day))day='';   // 고른 날짜에 그 분야가 없으면 달 전체로
  draw();$('#rows').scrollTop=0;
  $$('.fields').forEach(r=>{const x=r.querySelector('[aria-pressed=true]');r.scrollLeft=x.offsetLeft-r.offsetLeft-(r.clientWidth-x.offsetWidth)/2})});
document.addEventListener('click',e=>{
  const s=e.target.closest('[data-fav]');
  if(s){const id=s.dataset.fav;fav.has(id)?fav.delete(id):fav.add(id);keep();$$(`[data-fav="${CSS.escape(id)}"]`).forEach(x=>x.setAttribute('aria-pressed',fav.has(id)));if(tab==='favorites'&&view==='cal'){if(day&&!pool().some(c=>c.end===day))day='';draw()}return}
  if(e.target.closest('.more a'))carry=true;
  if(e.target.closest('#start'))return menu($('#menu').hidden);
  if(e.target.closest('#menu a')||!e.target.closest('#menu'))menu(false);
  if(e.target.closest('[data-close]')||e.target.matches('dialog'))e.target.closest('dialog').close();
});
document.addEventListener('keydown',e=>{if(e.key==='Escape')menu(false)});
document.addEventListener('touchstart',()=>{},{passive:true});   // 이게 있어야 아이폰에서도 버튼이 눌려 들어가 보인다
$$('.cap.max').forEach(b=>b.onclick=()=>b.setAttribute('aria-pressed',b.closest('.win').classList.toggle('full')));
$('#help').onclick=()=>$('#helpd').showModal();
let put=0;
$('#later').onclick=()=>{if(put++)$('#alert').remove();else{$('#alert-t').innerHTML='나중에 보면<br>마감이던데요..';$('#later').textContent='그래도 나중에'}};
$('#alert-x').onclick=()=>$('#alert').remove();
addEventListener('hashchange',route);
const tick=()=>$('#clock').textContent=kst({hour:'numeric',minute:'2-digit',hour12:true});tick();setInterval(tick,5000);
route();

fetch('data/contests.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw r.status;return r.json()}).then(d=>{
  const live=d.items.filter(c=>c.end>=today).sort(byEnd);all=live.filter(c=>!c.etc);etc=live.filter(c=>c.etc);ready=true;chips(all.filter(fresh).length);
  const [dd,tt]=d.updated.split(' ');$$('.when').forEach(e=>e.textContent=`${dd.replaceAll('-','.')} ${tt} 확인`);
  const wk=all.filter(c=>left(c.end)<=7).length;
  if(wk)$('#alert-t').innerHTML=`일주일 안에 마감하는<br>공모전이 <b>${wk}개</b> 있어요.`;else $('#alert')?.remove();
  // 곧 마감: 내일부터 사흘 안에 닫히는 것 중 관심이 많은 두 개
  const near=all.filter(c=>c.img&&left(c.end)>0),top=near.filter(c=>left(c.end)<=3).sort((a,b)=>b.pop-a.pop);
  const two=[...top,...near.filter(c=>!top.includes(c))].slice(0,2).sort((a,b)=>a.end<b.end?-1:1);
  if(two.length)$('#soon-l').innerHTML=two.map(c=>`<a href="${esc(c.url)}" target="_blank" rel="noopener"><img src="posters/${c.id}.webp" alt=""><b class="dd">${dl(c.end)}</b><span>${esc(c.title)}</span></a>`).join('');else $('#soon').remove();
  draw();
}).catch(()=>{failed=true;$('#alert')?.remove();$('#soon')?.remove();draw()});
