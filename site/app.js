// 날짜는 보는 사람의 위치와 상관없이 한국 시간 기준
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const kst=o=>new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',...o}).format(new Date());
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul'}).format(new Date()),thisM=today.slice(0,7);
const esc=s=>String(s).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const pad=n=>String(n).padStart(2,'0');
const left=d=>Math.round((Date.parse(d)-Date.parse(today))/864e5);
// ck는 collect.py 가 공고 칸, 공고 글, 포스터를 맞대 본 결과. s 상시 모집, b 마감일이 어디에도 안 적힘, f 선착순. 앞의 둘은 day가 비고 달력에 나오지 않는다
const ck=(c,k)=>(c.ck||'').includes(k),dated=c=>({...c,day:ck(c,'s')||ck(c,'b')?'':c.end});
// at은 밤 12시보다 일찍 닫는 공고의 마감 시각('18:00'). 그 시각이 지나면 '마감됨'
const now=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Seoul',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date()),over=c=>c.day===today&&!!c.at&&c.at<=now;
const hr=c=>{if(!c.at)return '';const [h,m]=c.at.split(':').map(Number);return h===12&&!m?' 낮 12시':` ${h<12?'오전':'오후'} ${h%12||12}시${m?` ${m}분`:''}`};
const far=d=>left(d)>200,dl=c=>ck(c,'s')?'상시 모집':!c.day?'마감일 안 적힘':left(c.end)?'D-'+left(c.end):over(c)?'마감됨':'오늘 마감';
const dot=d=>d.slice(5).replace('-','.');
const kday=d=>{const [,m,a]=d.split('-').map(Number);return `${m}월 ${a}일`};
const shift=(s,n)=>{const [y,m]=s.split('-').map(Number),t=new Date(Date.UTC(y,m-1+n,1));return t.getUTCFullYear()+'-'+pad(t.getUTCMonth()+1)};
const who=c=>{
  if(!c.who.length)return '';
  if(c.few)return c.who[0]+'만';                                            // 환자 가족이나 예술인처럼 특정한 사람만
  if(c.who.includes('누구나'))return c.lim?c.lim+' 누구나':'전 국민';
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
let all=[],etc=[],act=[],ym=thisM,last=thisM,day='',view='home',tab='calendar';
const state={con:0,act:0},on=()=>state[tab==='activity'?'act':'con'],stamp={};   // 0 불러오는 중, 1 다 불러옴, -1 못 불러옴

// 고르는 버튼은 여러 개를 같이 누를 수 있다. 분야(fs)와 활동 종류(ks)는 고른 것 중 하나라도 맞으면 나오고, 대상(ws)은 고른 사람이 다 지원할 수 있는 것만 나온다.
// 대상은 공모전과 대외활동이 같이 쓴다. can은 지원할 수 있는 사람: u 대학생, g 대학원생, j 졸업생과 취준생, a 직장인까지 모두
// g가 없는 것은 둘로 나뉜다. no는 공고에서 대학원생을 뺀 것, 나머지는 되는지 모르는 것(ask). ask는 공고에 대학원생 이야기가 없는 것
// '모두'는 대학생, 대학원생, 직장인이 다 되는 것만. 한 학교 학생만 되는 것(lim)은 대학생 버튼에 두고, 특정한 사람만 되는 것(few)은 '전체'에만 둔다
const WHO={u:'대학생',g:'대학원생',a:'모두'},KINDS=['전체','NEW','서포터즈','마케터','기자단','봉사단','멘토링','해외탐방','체험단','강연','기타'];
const GAINS=['활동비','사은품'],fs=new Set(),ks=new Set(),ws=new Set(),gs=new Set();let maybe=false;   // maybe: 대학원생을 골랐을 때 안 적힌 것도 같이 보기
const flip=(S,x)=>S.has(x)?S.delete(x):S.add(x),ask=c=>c.can.includes('u')&&!/[ga]/.test(c.can)&&!c.no,every=c=>[...'uga'].every(k=>c.can.includes(k));
const isIn=(c,S,key)=>{const L=[...S].filter(x=>x!=='NEW');return (!S.has('NEW')||fresh(c))&&(!L.length||L.some(x=>c[key].includes(x)))};
const isWho=(c,S,m=maybe)=>[...S].every(w=>w==='a'?every(c):c.can.includes(w)||w==='g'&&m&&ask(c));
const isGain=(c,S)=>[...S].every(g=>(c.gain||[]).some(x=>x.includes(g)));   // 둘 다 고르면 둘 다 주는 것만
const reach=c=>{const h=x=>c.who.some(w=>w.includes(x));return c.few?'':h('누구나')||h('일반인')?'uga':(h('대학생')?'u':'')+(h('대학원생')?'g':'')};   // 공모전은 대상 칸에서

// 즐겨찾기는 이 기기에만 저장한다. 저장이 막힌 브라우저에서도 화면은 그대로 돈다
let fav=new Set();
try{fav=new Set(JSON.parse(localStorage.getItem('fav')||'[]'))}catch{}
const keep=()=>{try{localStorage.setItem('fav',JSON.stringify([...fav]))}catch{}};

const mon=s=>+s.slice(5,7)+'월';
const t=(n,k='')=>`<b class="tag ${k}">${n}</b>`,note=c=>(c.lim&&!c.who.includes('누구나')?t(esc(c.lim),'lim'):'')+(c.no?t('대학원생 안 됨','no'):ask(c)?t('대학원생은 안 적힘','ask'):'');
const facts=c=>{   // 대외활동 줄의 대상과 혜택. 조건(lim)이 있으면 '모두 가능'이라고 쓰지 않는다. 광진구 사람만 되는 활동이 아무나 되는 것처럼 보인다
  const has=k=>c.can.includes(k),money=(c.gain||[]).filter(x=>/비$|금$/.test(x)),rest=(c.gain||[]).filter(x=>!money.includes(x));
  return `<p class="tags">${c.few?t(esc(c.few)+'만','lim')+note(c):every(c)?c.lim?t(esc(c.lim),'lim')+t('학생·직장인 가능'):t('모두 가능'):(has('u')?t('대학생'):'')+(has('g')?t('대학원생'):'')+(has('j')?t('졸업생'):'')+(has('a')?t('직장인·일반인'):'')+note(c)}${c.age?`<span>${esc(c.age)}</span>`:''}</p>
<p>${[c.pay&&`<span class="pay">${c.pay===1?'참가비 있음':esc(c.pay)}</span>`,money.length&&`<span class="won">${esc(money.join(' · '))}</span>`,rest.length&&esc(rest.join(' · '))].filter(Boolean).join(' · ')}</p>`};
const ran=([a,b])=>{   // 활동 기간. 꼭 1년이면 '1월 ~ 1월'이 되므로 '1월부터 1년'이라고 적고, 더 길면 끝나는 해를 붙인다. 이미 시작한 것은 끝나는 달만
  if(a<thisM)return b&&'활동 '+(b.slice(0,4)>thisM.slice(0,4)&&b.slice(5)>thisM.slice(5)?b.slice(0,4)+'년 ':'')+mon(b)+'까지';
  const n=b?(b.slice(0,4)-a.slice(0,4))*12+ +b.slice(5,7)-a.slice(5,7):-1;
  return '활동 '+(n<0?mon(a)+'부터':!n?mon(a):n===12?mon(a)+'부터 1년':mon(a)+' ~ '+(n>12?b.slice(0,4)+'년 ':'')+mon(b));
};
// 날짜 줄. 마감일이 없는 것은 첫 줄에 이미 적혀 있으므로 활동 기간과 장소만 적는다
const per=(c,when)=>[c.memo&&esc(c.memo),c.day&&(far(c.end)?(c.start>today?c.start.replaceAll('-','.')+' ~ ':'')+c.end.replaceAll('-','.')+hr(c)+(c.start>today?'':'까지'):c.start?dot(c.start)+' ~ '+dot(c.end)+hr(c):dot(c.end)+hr(c)+'까지')+(ck(c,'f')?' 선착순':''),c.run&&ran(c.run),c.where&&esc(c.where),when&&c.born&&posted(c.born)].filter(Boolean).join(' · ');
// 금액으로 시작하는 말에만 '상금'을 붙인다. '대상 상금 300만 원', '문화상품권 총 100만 원', '12명에게 원고료 30만 원씩'에는 붙이지 않는다
const cash=s=>/^((총|최대|약) )*[\d,]+(억|천만|만|천)?( [\d,]+(만|천)?)? ?((대만|홍콩|호주|캐나다) ?)?(원|달러|엔|유로)/.test(s)?'상금 ':'';
const row=(c,when)=>{
  const w=c.kind?'':who(c);
  return `<article class="row"><span class="pic">${c.img?`<img src="posters/${c.kind?'a/':''}${c.id}.webp" alt="" loading="lazy">`:''}${fresh(c)?'<em class="new">NEW</em>':''}</span><div>
<p class="top"><b class="dd${c.day&&!over(c)?'':' off'}">${dl(c)}</b>${esc(c.host)}</p>
<h4><a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.title)}</a></h4>
${c.kind?facts(c):(w?`<p>${esc(w)+note(c)}</p>`:'')+(c.prize?`<p class="won">${cash(c.prize)}${esc(c.prize)}</p>`:'')}
<p class="per">${per(c,when)}</p></div>
<button class="fav" data-fav="${c.id}" aria-pressed="${fav.has(c.id)}" aria-label="${esc(c.title)} 즐겨찾기"><svg viewBox="0 0 24 24"><path d="M12 2.6l2.7 6.500 7 .5-5.400 4.500 1.700 6.800L12 17.200l-6 3.700 1.700-6.800L2.300 9.600l7-.5z"/></svg></button></article>`;
};
const cmp=(k,s)=>(a,b)=>{const x=a[k]||'',y=b[k]||'';return k==='day'&&!x!==!y?(x?-1:1):x<y?-s:x>y?s:b.pop-a.pop},byEnd=cmp('day',1);   // 마감일이 없는 것은 맨 뒤
// 목록 순서. 마감 빠른 순은 달력에 펴 둔 달만, 나머지 둘은 누르면 달과 상관없이 전부 세운다. 고른 순서는 칸마다 따로 기억한다
const SORTS={end:['마감 빠른 순',byEnd],long:['기간 많이 남은 순',cmp('day',-1)],born:['최신순',cmp('born',-1)]};
let sorts={},whole=true;
const posted=d=>({0:'오늘',[-1]:'어제'}[left(d)]||dot(d))+' 올라옴';
const src=()=>tab==='etc'?etc:tab==='activity'?act:tab==='favorites'?[...all,...etc,...act].sort(byEnd):all;
const want=(c,m)=>tab==='calendar'?isIn(c,fs,'field')&&isWho(c,ws,m):tab==='activity'?isIn(c,ks,'kind')&&isWho(c,ws,m)&&isGain(c,gs):tab==='etc'||fav.has(c.id);
const pool=()=>src().filter(c=>want(c));
// 대학원생을 골랐을 때 목록 끝에 붙는 안내. inside는 지금 보고 있는 달이나 날짜, 검색어 안에 있는지
const askBox=inside=>{const n=ws.has('g')&&/cal|act/.test(tab)?src().filter(c=>ask(c)&&want(c,true)&&inside(c)).length:0,w=tab==='activity'?'활동':'공모전';
  return n?`<p class="more">${maybe?'':`공고에 대학원생 이야기가 없는<br>${w}이 ${n}건 더 있어요.<br>`}<button class="btn" data-maybe>${maybe?`안 적힌 ${w} 빼기`:'같이 보기'}</button></p>`:''};
const group=L=>{const by={};L.forEach(c=>c.day&&(by[c.day]??=[]).push(c));return by};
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
const CARE='지원하기 전에 공식 공고에서 마감과 자격을 꼭 확인하세요.',care=`<p class="care">${CARE}</p>`;
function drawList(){
  const q=$('#q').value.trim().toLowerCase(),f=tab==='favorites',o=tab==='etc',v=tab==='activity',s=sorts[tab]||'end',month=!v&&(s==='end'||!whole),hit=c=>q.split(/\s+/).every(w=>(c.title+' '+c.host).toLowerCase().includes(w));
  const one=[...fs].filter(x=>x!=='NEW'),sel=fs.size+ws.size;let L=pool().sort(SORTS[s][1]),t,more='',part=false,inside=()=>true;
  if(q){inside=hit;L=L.filter(hit);t=`검색 결과 ${L.length}건`;   // 다른 칸에도 있으면 검색어를 들고 넘어갈 수 있게
    if(!f)more=[['calendar','공모전',all],['activity','대외활동',act],['etc','상시·기타',etc]].map(([k,n,M])=>[k,n,k===tab?0:M.filter(hit).length]).filter(x=>x[2]).map(([k,n,m])=>`<a class="btn" href="#${k}">${n}에서 ${m}건 보기</a>`).join('');if(more)more=`<p class="more">${more}</p>`}
  else if(day){inside=c=>c.day===day;L=L.filter(inside);t=`${kday(day)} 마감 ${L.length}건`}
  else if(f||o||v)t=`${f?'즐겨찾기':o?'상시·기타':'대외활동'} ${L.length}건`;
  else if(fs.has('NEW'))t=`새로 올라온 공모전 ${L.length}건`;   // 새것은 달과 상관없이 전부
  else if(month){inside=c=>c.day.startsWith(ym);L=L.filter(inside);t=`${+ym.slice(5)}월 마감 ${L.length}건`;part=s!=='end'}
  else t=`${!sel?'공모전 전체':one.length===1&&!ws.size?(one[0]==='기타'?'기타 분야':one[0]):'고른 공모전'} ${L.length}건`;
  more=askBox(inside)+more;
  $$('.sort [data-s]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.s===s));
  $('#clear').hidden=!(v?ws.size||ks.size||gs.size:day||part)||!!q;$('#lfields').hidden=f||o||v;$('#hint').hidden=!o;$('#q').placeholder=o?'상시·기타 검색':v?'대외활동 검색':'공모전 검색';
  if(on()<1){$('#lt').textContent=on()?'':'불러오는 중';$('#rows').innerHTML=on()?FAIL:'';return}
  $('#lt').textContent=t;
  $('#rows').innerHTML=(L.length?care+L.map(c=>row(c,s==='born')).join(''):'')+(L.length?'':`<p class="none">${q?`찾는 ${o?'공고가':v?'대외활동이':'공모전이'} 없어요.<br>다른 단어로 검색해 보세요.`:o?'지금은 모아 둔 공고가 없어요.':v?'고른 조건에 맞는 활동이 없어요.<br>고른 버튼을 하나 풀어 보세요.':f?'아직 담아 둔 공고가 없어요.<br>목록에서 별을 누르면 여기에 모여요.':sel?`${month?'이 달에는 ':''}고른 조건에 맞는<br>공모전이 없어요.`:`${month?'이 달에 마감하는':'지금은'} 공모전이 ${month?'아직 ':''}없어요.`}</p>`)+more;
}

// 눌린 버튼 표시. 대외활동에는 숫자도 있는데, 다른 쪽에서 고른 것까지 셈한 것이라 눌렀을 때 나올 개수와 같다
function drawPick(){
  $$('.fields button').forEach(b=>{const {f,w}=b.dataset;b.setAttribute('aria-pressed',w?ws.has(w):f==='전체'?!fs.size&&!ws.size:fs.has(f))});
  const n=(K,W,G=gs)=>act.filter(c=>isIn(c,new Set(K),'kind')&&isWho(c,new Set(W))&&isGain(c,G)).length,set=(b,m,sel)=>{b.lastElementChild.textContent=m;b.setAttribute('aria-pressed',sel);b.disabled=!m&&!sel;if(b.dataset.k==='NEW')b.hidden=!m&&!sel},nw=[...ks].filter(k=>k==='NEW');
  $$('.sort [data-g]').forEach(b=>{set(b,n(ks,ws,new Set([...gs,b.dataset.g])),gs.has(b.dataset.g));b.hidden=tab!=='activity'});
  $$('#whos button').forEach(b=>set(b,n(ks,[...ws,b.dataset.w]),ws.has(b.dataset.w)));
  $$('#kinds button').forEach(b=>{const k=b.dataset.k;set(b,n(k==='전체'?[]:k==='NEW'?[...ks,k]:[...nw,k],ws),k==='전체'?!ks.size:ks.has(k))});
}

// 한눈에 보기: 주 단위로 빈칸 없이 이어서 채운다. 이번 달은 이번 주부터 시작하고, 남은 주가 적으면 다음 달 끝까지 보여 준다
const DAY=864e5,iso=t=>new Date(t).toISOString().slice(0,10);
let wide='';
function drawWall(){
  if(on()<0){$('#wall').innerHTML=FAIL;return}
  const by=group(pool()),[y,m]=span(ym);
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
  $('#wall').innerHTML=`<div class="days">${h}</div>`+askBox(c=>c.end>=iso(a)&&c.end<=iso(z));
  if(wide)$('.ymt').textContent=`${m}월 · ${+wide.slice(5)}월`;
}
function draw(){
  drawPick();if(tab==='activity'&&view==='cal'){drawList();return}   // 대외활동에는 달력 대신 고르는 판이 있다
  last=src().reduce((m,c)=>c.day.slice(0,7)>m?c.day.slice(0,7):m,thisM);if(ym>last)ym=last;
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
  view=h==='all'?'big':['calendar','activity','etc','favorites'].includes(h)?'cal':'home';
  if(view!=='home'&&tab!==t){tab=t;day='';whole=true;if(!carry)$('#q').value=''}carry=false;
  document.body.dataset.view=view;document.body.dataset.tab=tab;
  $$('dialog[open]').forEach(d=>d.close());menu(false);
  $$('.tabs a[data-tab]').forEach(a=>a.toggleAttribute('aria-current',a.dataset.tab===tab));
  if(view!=='home'){
    const big=view==='big',s=$('#swap');
    s.href=big?'#calendar':'#all';s.firstElementChild.src=`a/${big?'calendar':'posters'}.svg`;s.lastElementChild.textContent=big?'달력으로 보기':'한눈에 보기';
    $('[data-task=cal]').href='#'+h;if(tab==='calendar')$('.tabs [data-tab=calendar]').href='#'+h;   // 내렸다 열거나 다른 칸에 다녀와도 보던 화면 그대로
  }
  const v=tab==='activity';$('.pick').hidden=!v;$('#t-cal').textContent=v?'대외활동 찾기.exe':'공모전 달력.exe';$('[data-task=cal] span').textContent=v?'대외활동':'공모전 달력';
  $$('#cal>.bar>img,[data-task=cal]>img').forEach(i=>i.src=`a/${v?'mega':'calendar'}.svg`);
  tasks();when();
  draw();if(was!==view+tab){scrollTo(0,0);$('#rows').scrollTop=0}
  front($(view==='home'?'.home':'#cal'));fit();
}
function when(){const t=stamp[tab==='activity'?'act':'con'];if(t)$$('.when').forEach(e=>e.textContent=`${t.replaceAll('-','.')} 확인${view==='big'?' · '+CARE:''}`)}
function menu(on){$('#menu').hidden=!on;$('#start').setAttribute('aria-expanded',on)}
// 날짜 창은 최소화하면 작업 표시줄에 남고, 거기서 누르면 보던 자리 그대로 다시 열린다
let dayw=null;   // {k:날짜, f:열 때 골라 둔 조건, top:보던 자리, min:최소화}
function openDay(k){const [f,w,m]=[new Set(fs),new Set(ws),maybe];dayw={k,f:c=>c.day===k&&isIn(c,f,'field')&&isWho(c,w,m),top:0};showDay()}
function showDay(){
  const {k,f,top}=dayw,L=all.filter(f);dayw.min=false;
  $('#dayt').textContent=`${kday(k)} 마감 ${L.length}건`;$('#dayl').innerHTML=care+L.map(c=>row(c)).join('');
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
$('#clear').onclick=()=>{day='';whole=true;if(tab==='activity'){ws.clear();ks.clear();gs.clear()}draw();$('#rows').scrollTop=0};
// 순서 버튼과 크기 손잡이는 여기서 만든다. 새로 올린 직후 예전 index.html 을 들고 있는 사람에게도 똑같이 나온다
$('#rows').insertAdjacentHTML('beforebegin',`<div class="sort" role="group" aria-label="목록 순서와 혜택">${Object.entries(SORTS).map(([k,[n]])=>`<button data-s="${k}">${n}</button>`).join('')}${GAINS.map(g=>`<button data-g="${g}" aria-pressed="false" hidden>${g}<b></b></button>`).join('')}</div>`);
$('.sort').onclick=e=>{const b=e.target.closest('button');if(!b)return;const {s,g}=b.dataset;if(g)flip(gs,g);else{sorts[tab]=s;whole=true;if(s==='long')day=''}   // 한 날짜 안에서는 남은 기간이 다 같다
  draw();$('#rows').scrollTop=0};
$('#cal').insertAdjacentHTML('beforeend','<i class="grip" title="끌어서 창 크기 바꾸기" aria-hidden="true"></i>');
// 대외활동 고르는 판. 컴퓨터에서는 왼쪽에 목록 상자로, 폰에서는 목록 위에 옆으로 미는 버튼으로 보인다
$('.cols').insertAdjacentHTML('afterbegin',`<div class="pick">${[['누가 지원하나요?','whos','w',Object.entries(WHO)],['활동 종류','kinds','k',KINDS.map(k=>[k,k])]].map(([n,id,a,L])=>`<section><h4>${n}</h4><div class="opts" id="${id}" role="group" aria-label="${n}">${L.map(([k,t])=>`<button data-${a}="${k}" aria-pressed="false">${t}<b></b></button>`).join('')}</div></section>`).join('')}</div>`);
const center=(r,b,behavior)=>r.scrollTo({left:b.offsetLeft-r.offsetLeft-(r.clientWidth-b.offsetWidth)/2,behavior});
$('.pick').onclick=e=>{const b=e.target.closest('button');if(!b)return;const {w,k}=b.dataset;if(w){flip(ws,w);maybe=false}else if(k==='전체')ks.clear();else flip(ks,k);draw();$('#rows').scrollTop=0;center(b.parentElement,b,'smooth')};
$('#q').oninput=drawList;
$('#mini').onclick=e=>{const b=e.target.closest('[data-d]');if(!b)return;const k=b.dataset.d;day=day===k?'':k;$('#q').value='';draw();$('#rows').scrollTop=0;
  $(`#mini [data-d="${k}"]`)?.focus({preventScroll:true});
  if(day&&matchMedia('(max-width:859px)').matches)$('.find').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})};
$('#wall').onclick=e=>{const b=e.target.closest('[data-d]');if(b)openDay(b.dataset.d)};
// 분야와 대상 버튼은 목록과 한눈에 보기에 똑같이 있고, 한쪽에서 고르면 다른 쪽에도 이어진다. '전체'는 고른 것을 다 푼다
const chips=n=>$$('.fields').forEach(e=>e.innerHTML=`<div class="fl" role="group" aria-label="분야">${FIELDS.map((f,i)=>`<button class="btn" data-f="${f}">${f}</button>`+(i||!n?'':`<button class="btn nw" data-f="NEW" aria-label="새로 올라온 공모전 ${n}건">NEW ${n}</button>`)).join('')}</div><div class="whos" role="group" aria-label="지원 대상">${Object.entries(WHO).map(([k,n])=>`<button class="btn" data-w="${k}">${n}</button>`).join('')}</div>`);
chips(0);
$$('.fields').forEach(e=>e.onclick=v=>{const b=v.target.closest('button');if(!b)return;const {f,w}=b.dataset;
  if(w){flip(ws,w);maybe=false}else if(f==='전체'){fs.clear();ws.clear()}else flip(fs,f);
  if(day&&!pool().some(c=>c.day===day))day='';   // 고른 날짜에 맞는 것이 없으면 달 전체로
  draw();$('#rows').scrollTop=0;if(f)$$('.fl').forEach(r=>center(r,r.querySelector(`[data-f="${f}"]`)))});
document.addEventListener('click',e=>{
  const s=e.target.closest('[data-fav]');
  if(s){const id=s.dataset.fav;fav.has(id)?fav.delete(id):fav.add(id);keep();$$(`[data-fav="${CSS.escape(id)}"]`).forEach(x=>x.setAttribute('aria-pressed',fav.has(id)));if(tab==='favorites'&&view==='cal'){if(day&&!pool().some(c=>c.day===day))day='';draw()}return}
  if(e.target.closest('.more a'))carry=true;
  if(e.target.closest('[data-maybe]')){maybe=!maybe;draw();if(!maybe)$('#rows').scrollTop=0}
  if(e.target.closest('#start'))return menu($('#menu').hidden);
  if(e.target.closest('#menu a')||!e.target.closest('#menu'))menu(false);
  if(e.target.closest('[data-close]')||e.target.matches('dialog'))e.target.closest('dialog').close();
});
document.addEventListener('keydown',e=>{if(e.key==='Escape')menu(false)});
document.addEventListener('touchstart',()=>{},{passive:true});   // 이게 있어야 아이폰에서도 버튼이 눌려 들어가 보인다
$$('.cap.max').forEach(b=>b.onclick=()=>b.setAttribute('aria-pressed',b.closest('.win').classList.toggle('full')));
let put=0;
$('#later').onclick=()=>{if(put++)$('#alert').remove();else{$('#alert-t').innerHTML='나중에 보면<br>마감이던데요..';$('#later').textContent='그래도 나중에'}};
$('#alert-x').onclick=()=>$('#alert').remove();
addEventListener('hashchange',route);
const tick=()=>$('#clock').textContent=kst({hour:'numeric',minute:'2-digit',hour12:true});tick();setInterval(tick,5000);
route();

// 인터넷이 잠깐 끊겨 못 받은 포스터는 조금 뒤에 저절로 다시 부른다(세 번까지)
addEventListener('error',e=>{
  const i=e.target,n=+(i.dataset?.re||0);
  if(i.tagName==='IMG'&&n<3){i.dataset.re=n+1;setTimeout(()=>{i.src=i.src.split('?')[0]+'?'+(n+1)},1000*(n+1))}
},true);
const load=n=>fetch(`data/${n}.json`,{cache:'no-cache'}).then(r=>{if(!r.ok)throw r.status;return r.json()});
load('contests').then(d=>{
  const live=d.items.filter(c=>c.end>=today).map(c=>dated({...c,can:reach(c)})).sort(byEnd);all=live.filter(c=>!c.etc);etc=live.filter(c=>c.etc);state.con=1;chips(all.filter(fresh).length);
  stamp.con=d.updated;when();
  const wk=all.filter(c=>left(c.end)<=7).length;
  if(wk)$('#alert-t').innerHTML=`일주일 안에 마감하는<br>공모전이 <b>${wk}개</b> 있어요.`;else $('#alert')?.remove();
  // 곧 마감: 내일부터 사흘 안에 닫히는 것 중 관심이 많은 두 개
  const near=all.filter(c=>c.img&&left(c.end)>0),top=near.filter(c=>left(c.end)<=3).sort((a,b)=>b.pop-a.pop);
  const two=[...top,...near.filter(c=>!top.includes(c))].slice(0,2).sort((a,b)=>a.end<b.end?-1:1);
  if(two.length)$('#soon-l').innerHTML=two.map(c=>`<a href="${esc(c.url)}" target="_blank" rel="noopener"><img src="posters/${c.id}.webp" alt=""><b class="dd">${dl(c)}</b><span>${esc(c.title)}</span></a>`).join('');else $('#soon').remove();
  draw();
}).catch(()=>{state.con=-1;$('#alert')?.remove();$('#soon')?.remove();draw()})
.then(()=>load('activities')).then(d=>{act=d.items.map(c=>dated({can:'',who:'',host:'',pop:0,...c})).filter(c=>c.end>=today).sort(byEnd);state.act=1;stamp.act=d.updated;when();draw()}).catch(()=>{state.act=-1;draw()});
