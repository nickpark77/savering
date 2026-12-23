'use strict';
// v4.2.0 함께 보기 — 로그인 없는 보기 전용 휴대폰 화면. 읽기 전용 API(/api/watch...)만 부르고 상태를 바꾸는 요청은 없다.
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])).replace(/'/g,'&#39;');
const fmt=s=>s?new Date(s).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}):'—';
const ago=s=>{if(!s)return '기록 없음';const m=Math.max(0,Math.round((Date.now()-new Date(s))/60000));return m<1?'방금 전':m<60?m+'분 전':m<1440?Math.round(m/60)+'시간 전':Math.round(m/1440)+'일 전'};
const dur=m=>m==null?'기록 없음':m<120?m+'분':m<2880?Math.floor(m/60)+'시간':Math.floor(m/1440)+'일';
const CONTACT={NOT_STARTED:'발신 전',WAITING:'발신 대기',RESPONDED:'전화 응답',NO_ANSWER:'미응답',FAILED:'연결 실패'};
const EVAC={UNCONFIRMED:'대피 미확인',DEPARTED:'대피 시작',ARRIVAL_CONFIRMED:'도착 확인'};
const SUPPORT={NONE:'요청 없음',REQUESTED:'도움 요청',ASSIGNED:'조력자 배정',ACCEPTED:'조력자 이동 중',DECLINED:'재배정 필요',COMPLETED:'지원 완료'};
const HOUSE={go:'대피 시작 응답',etc:'그 밖의 응답',help:'도움 요청',none:'미응답·연결 실패',late:'대피 시작 · 도착 지연',review:'말 응답 · 확인 필요',done:'도착 확인',wait:'발신 전·대기'};
const GROUP={act:{label:'조치 필요',parts:['help','none','late','review']},evac:{label:'대피 중',parts:['go','etc']},done:{label:'도착 확인',parts:['done']},wait:{label:'발신 전·대기',parts:['wait']}};
const GROUP_OF={help:'act',none:'act',late:'act',review:'act',go:'evac',etc:'evac',done:'done',wait:'wait'};
const ACT=['HELP','OUTAGE','CONFLICT','UNANSWERED','DELAYED','REVIEW','IDENTITY'];
const REDUCE=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let tabs=[],cid=null,data=null,mode='grid',timer=null,pid=null,detail={},detailKey=null,fails=0;   // v4.3 pid = 가구 id, detail = 식구별 상세
const URG=['help','none','late','review','wait','etc','go','done'];
function homes(){const ix=Object.fromEntries(data.people.map(p=>[p.id,p]));return (data.households||[]).map(hh=>{const ms=hh.member_ids.map(i=>ix[i]).filter(Boolean).sort((a,b)=>URG.indexOf(houseState(a))-URG.indexOf(houseState(b))||a.label.localeCompare(b.label));return {hh,ms,st:ms.length?houseState(ms[0]):'wait'}})}
function dotsHtml(ms){return '<span class="pdots" aria-hidden="true">'+ms.slice(0,4).map(p=>'<i class="pdot '+houseState(p)+'"></i>').join('')+(ms.length>4?'<span class="more">+'+(ms.length-4)+'</span>':'')+'</span>'}
function houseState(p){return p.priority==='DELAYED'?'late':p.priority==='REVIEW'?'review':p.evacuation==='ARRIVAL_CONFIRMED'?'done':['REQUESTED','ASSIGNED','ACCEPTED','DECLINED'].includes(p.support)||p.rescue_119?'help':['NO_ANSWER','FAILED'].includes(p.contact)?'none':p.contact==='RESPONDED'?(p.evacuation==='DEPARTED'?'go':'etc'):'wait'}
function houseSvg(st){return '<svg viewBox="0 0 40 40" class="house show on '+st+'" aria-hidden="true" focusable="false"><path class="walls" d="M10 17V33H30V17"/><path class="roof" d="M6 20 20 8 34 20"/><rect class="win" x="16" y="21" width="8" height="7" rx="0.8"/><g class="bdg bdg-act"><circle cx="33" cy="9" r="5.5"/><path d="M33 6.2v3.4M33 11.7v.3"/></g><g class="bdg bdg-done"><circle cx="33" cy="9" r="5.5"/><path d="M30.6 9.1l1.7 1.7 3.2-3.4"/></g></svg>'}
async function get(path){const r=await fetch(path,{headers:{'Accept':'application/json'}});const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'불러오지 못했습니다.');return d}
async function start(){
 try{const d=await get('/api/watch');tabs=d.tabs}catch(e){$('#view').innerHTML='<p class="empty">'+esc(e.message)+'</p>';return}
 const want=new URL(location.href).searchParams.get('c');
 cid=(tabs.find(t=>t.id===want)||tabs.find(t=>t.kind===(new URL(location.href).searchParams.get('tab')||''))||tabs[0]||{}).id;
 renderTabs();await load();
}
function renderTabs(){
 $('#tabs').innerHTML=tabs.map(t=>'<button type="button" role="tab" data-tab="'+esc(t.id)+'" aria-selected="'+(t.id===cid)+'"><b>'+esc(t.label)+'</b><small>'+esc(t.title)+'</small></button>').join('');
}
async function load(){
 clearTimeout(timer);
 if(!cid)return;
 try{data=await get('/api/watch/'+cid);fails=0;render();$('#live').textContent='약 3초마다 자동 갱신 · '+new Date().toLocaleTimeString('ko-KR',{timeZone:'Asia/Seoul',hour12:false})}
 catch(e){fails++;$('#live').textContent='연결이 잠시 끊겼습니다 — 다시 시도 중';}
 if(pid)loadDetail(false);
 timer=setTimeout(load,document.hidden?8000:(fails?5000:2500));
}
function tile(label,num,sub,cls){return '<div class="tile '+(cls||'')+'"><span class="t-label">'+label+'</span><span class="t-num">'+num+'</span><span class="t-sub">'+sub+'</span></div>'}
function render(){
 const c=data.campaign,t=data.tiles,go=data.go_label||'대피 시작';
 $('#title').textContent=c.title;
 $('#sub').textContent=(data.is_try?'심사위원이 휴대폰에서 받은 모의 전화 응답 · ':'')+c.status_label+' · '+data.real_dialing_label+' · 마지막 기록 '+ago(data.updated_at);
 const H=homes(),cnt=Object.fromEntries(URG.map(k=>[k,0]));data.people.forEach(p=>cnt[houseState(p)]++);
 const A=['help','none','late','review'],act=A.reduce((a,k)=>a+cnt[k],0),actH=H.filter(h=>A.includes(h.st)).length,doneH=H.filter(h=>h.st==='done').length;
 const tl='<section class="tiles" aria-label="대피 확인 숫자">'+tile('대상',t.total,H.length+'가구 · 합성 주민')+tile('대피 중',cnt.go+cnt.etc,go+' 응답 · 도착 아님'+(t.delayed?' · 도착 지연 '+t.delayed+'명':''))+tile('도움 요청',cnt.help,'배정 필요 '+t.help_unassigned+'명','help')+tile('조치 필요',act,actH+'가구','act')+tile('도착 확인',t.arrived,'식구 모두 도착 '+doneH+'가구','done')+'</section>';
 const cv=data.coverage,sh=cv?cv.areas.filter(a=>a.shortage>0):[],asm=cv?cv.areas.filter(a=>a.assembly):[];
 const sb=(sh.length||asm.length)?'<section class="outage shortage" role="alert"><h2>'+(sh.length?'조력자 부족 '+cv.shortage+'명 ('+sh.map(a=>esc(a.area)).join('·')+')':'집결 이동 필요')+'</h2><ul>'+sh.map(a=>'<li><b>'+esc(a.area)+'</b> · 방문 필요 '+a.need+'명 / 방문 가능 '+a.capacity+'명</li>').join('')+asm.map(a=>'<li><b>'+esc(a.area)+' 마을회관 집결 · 차량 '+a.vehicles+'대 필요</b> (1대 '+cv.vehicle_capacity+'명 기준)</li>').join('')+'</ul></section>':'';
 const rb=(data.rescues||[]).length?'<section class="outage rescue" role="alert"><h2>119 구조 이관(모의) '+data.rescues.length+'명</h2><ul>'+data.rescues.map(r=>'<li><b>'+esc(r.label)+'</b>'+(r.household_label?' · '+esc(r.household_label):'')+'</li>').join('')+'</ul></section>':'';
 const og=rb+((data.outages||[]).length?'<section class="outage" role="alert"><h2>통신 두절 의심 '+data.outages.length+'곳 — 현장 확인 우선 추천</h2><ul>'+data.outages.map(o=>'<li><b>'+esc(o.label)+'</b> · '+esc(o.reason)+' · 미확인 <b>'+o.open+'</b>명</li>').join('')+'</ul></section>':'')+sb;
 const sw='<div class="w-mode seg" role="group" aria-label="보기 방식"><button type="button" data-mode="grid" aria-pressed="'+(mode==='grid')+'">집 격자</button><button type="button" data-mode="list" aria-pressed="'+(mode==='list')+'">목록</button></div>';
 $('#view').innerHTML=og+tl+'<div class="w-bar"><h2>주민 '+data.people.length+'명 · '+H.length+'가구</h2>'+sw+'</div>'+(mode==='grid'?grid():list())+'<p class="w-neq"><b>전화 응답 <span class="neq-sign">≠</span> 도착</b> '+esc(data.legend)+'</p>';
}
function grid(){
 const cnt=Object.fromEntries(URG.map(k=>[k,0]));data.people.forEach(p=>cnt[houseState(p)]++);
 const hs=homes().map(h=>{const tip=h.hh.label+' · '+h.ms.length+'명 · '+h.ms.map(p=>p.label+' '+HOUSE[houseState(p)]).join(', ');return '<button type="button" class="house-btn'+(pid===h.hh.id?' sel':'')+'" data-house="'+esc(h.hh.id)+'" aria-label="'+esc(tip)+', 상세 보기">'+houseSvg(h.st)+dotsHtml(h.ms)+'</button>'}).join('');
 return '<section class="village in"><div class="houses w-houses" role="group" aria-label="가구 집 격자">'+hs+'</div><div class="hlegend"><span class="legend-title">● 작은 원 = 주민 1명 (색과 모양으로 상태 구분)</span><ul>'+URG.map(k=>'<li><i class="pdot '+k+'"></i>'+HOUSE[k]+' <b>'+cnt[k]+'명</b></li>').join('')+'</ul></div></section>';
}
function list(){
 const sec=(lab,rows)=>rows.length?'<h3 class="w-gh">'+lab+' <b>'+rows.length+'</b></h3><ul class="w-list">'+rows.map(p=>'<li><button type="button" data-house="'+esc(p.household_id||'p:'+p.id)+'"><span class="prio '+esc(p.priority)+'">'+esc(p.priority_label)+'</span><b>'+esc(p.label)+'</b><small>'+(p.household_label?esc(p.household_label)+' · ':'')+esc(CONTACT[p.contact]||p.contact)+' · '+esc(EVAC[p.evacuation]||p.evacuation)+' · '+esc(SUPPORT[p.support]||p.support)+' · '+ago(p.last_event_at)+'</small></button></li>').join('')+'</ul>':'';
 const P=data.people;
 return sec('조치 필요',P.filter(p=>ACT.includes(p.priority)))+sec('대피 중',P.filter(p=>['SUPPORTING','DEPARTED','RESPONDED'].includes(p.priority)))+sec('발신 전·대기',P.filter(p=>p.priority==='WAITING'))+sec('도착 확인',P.filter(p=>p.priority==='ARRIVED'));
}
function curHome(){return pid&&data?homes().find(h=>h.hh.id===pid):null}
async function loadDetail(first){
 const h=curHome();if(!h){closePanel();return}
 const key=h.ms.map(p=>p.priority_label+'|'+p.last_event_at+'|'+p.contact+p.evacuation+p.support).join(';');
 if(!first&&key===detailKey){renderPanel(h,false);return}
 detailKey=key;
 await Promise.all(h.ms.map(async p=>{try{detail[p.id]=await get('/api/watch/'+cid+'/people/'+p.id)}catch(e){detail[p.id]=null}}));
 renderPanel(h,first);
}
function memberHtml(p){
 const d=detail[p.id],na='<span class="na">기록 없음</span>';
 if(!d)return '<p class="rp-note">불러오는 중입니다.</p>';
 const b=d.basis;
 return (d.warning?'<div class="rp-warn" role="alert"><b>'+esc(d.warning.text)+'</b><span>'+esc(d.warning.detail)+'</span></div>':'')+
  (p.rescue_119?'<p class="rp-rescue"><b>119 구조 이관(모의)</b> · '+fmt(p.rescue_119_at)+'</p>':'')+
  ((d.guardian_alerts||[]).length?'<p class="rp-guard">보호자 알림(모의) '+d.guardian_alerts.map(x=>esc(x.guardian_id)+' · '+esc(x.reason_label)).join(' / ')+' — 실제 발송 없음</p>':'')+
  '<dl class="rp-axes"><dt>연락</dt><dd>'+esc(CONTACT[p.contact]||p.contact)+' · '+(p.has_mobile?'휴대폰 '+p.attempts+'회':'휴대폰 없음')+(p.has_home?' · 집 전화 '+(p.home_attempts||0)+'회':'')+'</dd><dt>대피</dt><dd>'+esc(EVAC[p.evacuation]||p.evacuation)+(p.arrived_at?' · '+fmt(p.arrived_at):'')+'</dd><dt>지원</dt><dd>'+esc(SUPPORT[p.support]||p.support)+'</dd><dt>조력자</dt><dd>'+(p.helper_name?esc(p.helper_name):'배정 전')+'</dd></dl>'+
  '<h4>AI 판단 근거</h4><dl class="rp-basis"><dt>응답 원문</dt><dd>'+(b.utterance?'「'+esc(b.utterance)+'」':na)+'</dd><dt>분류 결과</dt><dd>'+(b.classification?esc(b.classification):na)+(b.rule?' <small>키워드 규칙: '+esc(b.rule)+'</small>':'')+'</dd><dt>판단 주체</dt><dd>'+(b.source?esc(b.source):na)+'</dd><dt>담당자 확인</dt><dd>'+(b.needs_human?'<b class="need">필요</b>':'필요 없음')+(b.needs_reason?' <small>'+esc(b.needs_reason)+'</small>':'')+'</dd><dt>우선순위 이유</dt><dd>'+esc(d.priority_reason)+'</dd>'+(d.attributes.length?'<dt>명단 속성</dt><dd>'+d.attributes.map(esc).join(' · ')+'</dd>':'')+'</dl>'+
  '<h4>타임라인</h4>'+(d.timeline.length?'<ol class="rp-list rp-tl">'+d.timeline.map(x=>'<li class="k-'+esc(x.kind)+'"><span>'+esc(x.label)+'</span><small>'+fmt(x.at)+(x.detail?' · '+esc(x.detail):'')+'</small></li>').join('')+'</ol>':'<p class="rp-note">기록이 없습니다.</p>');
}
function renderPanel(h,focus){
 const el=$('#rp'),st=h.st,g=GROUP_OF[st],all=h.ms.every(p=>houseState(p)==='done');
 el.innerHTML='<div class="rp-head"><div><span class="rp-grp g-'+g+'">'+GROUP[g].label+(GROUP[g].label!==HOUSE[st]?' · '+HOUSE[st]:'')+'</span><h2 id="rp-title" tabindex="-1">'+esc(h.hh.label)+'</h2><p class="rp-meta">'+h.ms.length+'명'+(h.hh.has_home?' · 집 전화 1대':'')+(h.hh.area?' · '+esc(h.hh.area):'')+'</p></div><button type="button" class="rp-close" data-rp-close aria-label="상세 닫기">×</button></div>'+
  '<p class="p-state">집 표시: <b>'+HOUSE[st]+'</b>'+(all?' — 식구 모두 도착':' — 가장 급한 식구 기준')+'</p>'+
  '<ul class="members">'+h.ms.map(p=>'<li><i class="pdot '+houseState(p)+'"></i><div><b>'+esc(p.label)+'</b><span>'+esc(p.priority_label)+'</span><small>'+(detail[p.id]?'현재 상태 '+esc(dur(detail[p.id].since_minutes))+'째 · ':'')+(p.has_mobile?'휴대폰 있음':'집 전화로만')+'</small></div></li>').join('')+'</ul>'+
  h.ms.map((p,i)=>'<details class="rp-member"'+(i===0?' open':'')+'><summary><i class="pdot '+houseState(p)+'"></i><b>'+esc(p.label)+'</b> · '+esc(p.priority_label)+'</summary>'+memberHtml(p)+'</details>').join('')+
  '<p class="rp-note">보기 전용 화면입니다. 조치(배정·도착 확인·119 이관)는 담당자 상황판에서만 합니다.</p>';
 if(el.hidden){el.hidden=false;requestAnimationFrame(()=>el.classList.add('open'))}
 if(focus)$('#rp-title').focus();
}
function closePanel(){const el=$('#rp');const from=pid;pid=null;detail={};detailKey=null;el.classList.remove('open');setTimeout(()=>{if(!pid)el.hidden=true},REDUCE?0:300);const f=from&&[...document.querySelectorAll('[data-house]')].find(b=>b.dataset.house===from);if(f)f.focus()}
document.addEventListener('click',e=>{
 const t=e.target.closest('[data-tab]');if(t){cid=t.dataset.tab;pid=null;closePanel();renderTabs();const u=new URL(location.href);u.searchParams.set('c',cid);history.replaceState(null,'',u);load();return}
 const m=e.target.closest('[data-mode]');if(m){mode=m.dataset.mode;render();return}
 if(e.target.closest('[data-rp-close]')){closePanel();return}
 const h=e.target.closest('[data-house]');if(h){pid=h.dataset.house;detail={};detailKey=null;const H=curHome();if(H){renderPanel(H,true);loadDetail(true)}}
});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&pid)closePanel()});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()});
start();
