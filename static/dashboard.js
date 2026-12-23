'use strict';
// 상황판 v3.9.0 — 시안 H1 「밤의 상황판」. v3.5.0의 상황 요약·숫자·하이라이트·지도/목록 구조와 기능은 그대로.
// 상태 변경은 기존 엔드포인트만 쓴다(승인·발신·중지·배정·도착 확인의 역할·CSRF·승인 검사 그대로). 실제 발신은 꺼져 있다.
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])).replace(/'/g,'&#39;');
const fmt=s=>s?new Date(s).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}):'—';
const ago=s=>{if(!s)return '기록 없음';const m=Math.max(0,Math.round((Date.now()-new Date(s))/60000));return m<1?'방금 전':m<60?m+'분 전':m<1440?Math.round(m/60)+'시간 전':Math.round(m/1440)+'일 전'};
const ROLE={operator:'운영 담당자',approver:'승인 책임자',field:'현장 확인자',helper:'조력자 01'};
const CONTACT={NOT_STARTED:'발신 전',WAITING:'발신 대기',RESPONDED:'전화 응답',NO_ANSWER:'미응답',FAILED:'연결 실패'};
const EVAC={UNCONFIRMED:'대피 미확인',DEPARTED:'대피 시작',ARRIVAL_CONFIRMED:'도착 확인'};
const TIER={1:'1차 · 마을 이웃·이장',2:'2차 · 읍면 자율방재단 등',3:'3차 · 읍면 담당자'};
const SUPPORT={NONE:'요청 없음',REQUESTED:'도움 요청',ASSIGNED:'조력자 배정',ACCEPTED:'조력자 이동 중',DECLINED:'재배정 필요',COMPLETED:'지원 완료'};
const P=d=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+d+'</svg>';
const ICON={report:P('<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4h6v3H9zM9 11h6M9 15h6"/>'),people:P('<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a5 5 0 0 1 10 0v2M16 5a3 3 0 0 1 0 6M21 20v-2a5 5 0 0 0-3-4.5"/>'),
 phone:P('<path d="M6 3h3l2 5-2.5 1.5a11 11 0 0 0 6 6L16 13l5 2v3a3 3 0 0 1-3 3A16 16 0 0 1 3 6a3 3 0 0 1 3-3z"/>'),wait:P('<path d="M7 3h10M7 21h10M8 3c0 5 8 5 8 9s-8 4-8 9M16 3c0 5-8 5-8 9"/>'),
 alert:P('<path d="M12 3 22 20H2z"/><path d="M12 10v4M12 17v.5"/>'),check:P('<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>')};
let session=null,list=null,cid=null,data=null,sat=null,view='dashboard',scope='current',openForm=null,busy=false,timer=null;
let lf={q:'',show:{HELP:true,UNANSWERED:true,RESPONDED:true,ARRIVED:true,OTHER:true},sort:'priority',dir:1,preset:null};
let mapSide='legend',layers={firms:true,gk2a:true};
const REDUCE=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let shown={key:null,nums:{}};
let panel={hid:null,events:{},detail:{},ver:{},from:null,open:{}};
function placeInk(){const ink=$('.tab-ink'),a=$('.mainnav a[aria-current=page]');if(!ink)return;if(!a){ink.style.width='0';return}ink.style.width=a.offsetWidth+'px';ink.style.transform='translateX('+a.offsetLeft+'px)'}
window.addEventListener('resize',placeInk);
async function api(path,method='GET',body){
 const h={'Content-Type':'application/json','X-CSRF-Token':session?.csrf||''};
 if(path==='/api/demo-login')h['X-Demo-Login']='synthetic';
 let r;try{r=await fetch(path,{method,headers:h,body:body?JSON.stringify(body):undefined})}catch(e){throw Error('서버에 연결할 수 없습니다. 화면 내용은 그대로 둡니다.')}
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'요청을 처리하지 못했습니다.');
 return d;
}
function toast(m){const t=$('#toast');t.textContent=m;t.hidden=false;clearTimeout(window._t);window._t=setTimeout(()=>t.hidden=true,4500)}
function eid(){return 'dash-'+Array.from(crypto.getRandomValues(new Uint8Array(12)),v=>v.toString(16).padStart(2,'0')).join('')}
async function login(role){session=await api('/api/demo-login','POST',{role});$('#role').value=role}
function bucket(p){return p.evacuation==='ARRIVAL_CONFIRMED'?'ARRIVED':['REQUESTED','ASSIGNED','ACCEPTED','DECLINED'].includes(p.support)?'HELP':['NO_ANSWER','FAILED'].includes(p.contact)?'UNANSWERED':p.contact==='RESPONDED'?'RESPONDED':'OTHER'}
function setUrl(){const u=new URL(location.href);if(cid)u.searchParams.set('c',cid);u.hash=view;history.replaceState(null,'',u)}
async function loadList(){
 list=await api('/api/dashboard');
 const want0=new URL(location.href).searchParams.get('c'),want=(list.redirects||{})[want0]||want0;   // 옛 시연 주소는 최신판으로
 if(!cid||!list.campaigns.some(c=>c.id===cid))cid=list.campaigns.some(c=>c.id===want)?want:list.default_id;
 $('#campaign').innerHTML=list.campaigns.map(c=>'<option value="'+esc(c.id)+'"'+(c.id===cid?' selected':'')+'>'+esc(c.title.length>40?c.title.slice(0,40)+'…':c.title)+' · '+esc(c.status_label)+' · '+c.total+'명 · '+esc(new Date(c.created_at).toLocaleDateString('ko-KR',{month:'numeric',day:'numeric'}))+'</option>').join('');
}
async function load(){
 if(cid)data=await api('/api/dashboard/'+cid);else data=null;
 if(data&&(ai.cid!==data.campaign.id||ai.role!==session.role)){await loadAI();ai.role=session.role}
 setUrl();render();
 clearTimeout(timer);timer=setTimeout(refresh,3000);   // v4.2: 체험 응답이 발표 화면에 바로 보이도록 항상 3초
}
async function refresh(){if(busy||openForm||document.hidden){clearTimeout(timer);timer=setTimeout(refresh,3000);return}try{await loadList();await load()}catch(e){toast(e.message)}}
async function loadSat(){try{sat=await api('/api/satellite-hotspots?limit=100')}catch(e){sat=null}if(!data)return;const el=$('#sat-line');if(view==='dashboard'&&el){el.innerHTML=satHtml();return}render()}
const HZ={WILDFIRE:['산불','가람마을 훈련 대피소','[모의 훈련] 산불 대피 확인 안내입니다. 대피를 시작하셨다면 1번, 도움이 필요하시면 2번을 눌러 주세요. 실제 재난 지시가 아닌 훈련입니다.'],FLOOD:['호우·침수','가람마을 훈련 대피소','[모의 훈련] 호우·침수 대피 확인 안내입니다. 높은 곳이나 대피소로 이동을 시작하셨다면 1번, 도움이 필요하시면 2번을 눌러 주세요. 실제 재난 지시가 아닌 훈련입니다.'],HEAT:['폭염','가람마을 무더위쉼터','[모의 훈련] 폭염 안부 확인입니다. 시원한 곳에 계시거나 쉼터로 가셨다면 1번, 어지럽거나 도움이 필요하시면 2번을 눌러 주세요. 실제 재난 지시가 아닌 훈련입니다.'],COLD:['한파','가람마을 한파쉼터','[모의 훈련] 한파 안부 확인입니다. 따뜻한 곳에 계시거나 쉼터로 가셨다면 1번, 난방이 끊겼거나 도움이 필요하시면 2번을 눌러 주세요. 실제 재난 지시가 아닌 훈련입니다.'],CHECK:['평시 연락 점검','가람마을 마을회관','[평시 점검] 재난 때 이 번호로 대피 확인 전화를 드립니다. 이 전화를 받으셨다면 1번, 연락처가 바뀌었거나 도움이 필요하시면 2번을 눌러 주세요.']};
function outageBanner(){
 if(scope!=='current'||!data||!(data.outages||[]).length)return '';
 return '<section class="outage reveal" role="alert" aria-labelledby="og-title"><h2 id="og-title">통신 두절 의심 '+data.outages.length+'곳 — 현장 확인 우선 추천</h2><ul>'+data.outages.map(o=>'<li><b>'+esc(o.label)+'</b> · '+esc(o.reason)+' · 미확인 <b>'+o.open+'</b>명</li>').join('')+'</ul><p>같은 반에서 연결 실패가 몰리면 기지국 소실·정전으로 전화가 닿지 않을 가능성이 큽니다. 재발신도 같은 이유로 실패하기 쉬우므로 현장 확인자·이장에게 넘기는 것을 추천합니다. 직접 도움을 요청한 분이 먼저입니다.</p></section>';
}
function rescueBanner(){
 if(scope!=='current'||!data||!(data.rescues||[]).length)return '';
 return '<section class="outage rescue reveal" role="alert"><h2>119 구조 이관(모의) '+data.rescues.length+'명 — 도착 확인 전까지 계속 추적</h2><ul>'+data.rescues.map(r=>'<li><b>'+esc(r.label)+'</b>'+(r.household_label?' · '+esc(r.household_label):'')+' · '+fmt(r.at)+'</li>').join('')+'</ul><p>도움 요청이 '+(data.escalation_minutes||10)+'분 안에 수락되지 않아 규칙에 따라 1·2차 → 다른 2차 → 읍면 담당자 → 119로 넘겼거나, 담당자가 직접 이관했습니다. 실제 신고·발신은 하지 않습니다.</p></section>';
}
function shortageBanner(){
 const cv=scope==='current'&&data&&data.coverage;if(!cv)return '';
 const sh=cv.areas.filter(a=>a.shortage>0),asm=cv.areas.filter(a=>a.assembly);
 if(!sh.length&&!asm.length)return '';
 return '<section class="outage shortage reveal" role="alert"><h2>'+(sh.length?'조력자 부족 '+cv.shortage+'명 ('+sh.map(a=>esc(a.area)).join('·')+')':'집결 이동 필요')+'</h2><ul>'+sh.map(a=>'<li><b>'+esc(a.area)+'</b> · 직접 방문 필요 '+a.need+'명 / 방문 가능 '+a.capacity+'명(이미 배정 '+a.covered+' + 마을 이웃 남은 자리 '+a.local+' + 읍면 2차 남은 자리 '+a.pool_used+') · 부족 <b>'+a.shortage+'</b>명</li>').join('')+asm.map(a=>'<li><b>'+esc(a.area)+' 마을회관 집결 · 차량 '+a.vehicles+'대 필요</b> (차량 1대 '+cv.vehicle_capacity+'명 기준) · 진행 중 도움 요청 '+a.help_open+'명 &gt; 방문 가능 '+a.capacity+'명</li>').join('')+'</ul><p>사람 수로 셉니다(부부 둘 = 2자리). 이미 배정된 자리는 다시 세지 않고, 읍면 2차 조력자의 남은 자리는 모든 반에 한 번만 나눕니다. 부족 반의 가구는 발신 순서 맨 앞에 둡니다. 표시만 하며 배정·발신을 자동으로 하지 않습니다.</p></section>';
}
function principles(){
 if(scope!=='current'||!data||!data.principles)return '';
 return '<details class="principles"><summary>판정 원칙 '+data.principles.length+'가지 — AI는 주민 상태를 바꾸지 않습니다</summary><ol>'+data.principles.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ol></details>';
}
function openNewTraining(){
 let d=$('#nt-dialog');
 if(!d){d=document.createElement('dialog');d.id='nt-dialog';d.className='nt-dialog';d.setAttribute('aria-labelledby','nt-title');document.body.appendChild(d)}
 d.innerHTML='<form id="nt-form"><h2 id="nt-title">새 훈련 만들기</h2><label>재난 유형<select name="hazard">'+Object.entries(HZ).map(([k,v])=>'<option value="'+k+'">'+v[0]+'</option>').join('')+'</select></label><label class="nt-check"><input type="checkbox" name="outage"> 통신 두절 시나리오 (3반 전화 연결 실패)</label><p class="nt-note">합성 주민 40명 · 실제 전화번호를 쓰지 않습니다. 폭염·한파·평시 점검은 1번 응답을 「안전·연락 확인」으로 읽습니다. 만든 뒤 승인 책임자의 승인이 필요합니다.</p><div class="nt-row"><button type="button" class="btn" data-nt="cancel">취소</button><button type="submit" class="btn btn-gold">만들기</button></div></form>';
 d.showModal();
}
function render(){
 document.querySelectorAll('.mainnav a[data-view]').forEach(a=>{if(a.dataset.view===view)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});
 document.querySelectorAll('[data-scope]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scope===scope)));
 placeInk();
 $('#page-title').textContent={dashboard:(scope==='current'&&data&&data.hazard&&data.hazard!=='WILDFIRE'?data.hazard_label+' 확인 상황판':'산불 대피 상황판'),map:'지도',list:'주민 목록',settings:'연결 설정'}[view];
 renderStatus();
 if(!data&&scope==='current'){$('#view').innerHTML='<p class="empty">진행 중인 훈련이 없습니다. 운영 담당자 역할로 [＋ 새 훈련]을 눌러 시작하세요.</p>';return}
 if(view==='dashboard')renderDashboard();else if(view==='list')renderList();else if(view==='map')renderMap();else renderSettings();
 renderPanel(false);
}
function renderStatus(){
 if(!data){$('#badges').innerHTML='';$('#actions').innerHTML='';return}
 const c=data.campaign,can=data.can,st=c.status;
 const cls=st==='RUNNING'?' run':(st==='PAUSED'||st==='CANCELLED')?' stop':'';
 $('#badges').innerHTML=(data.is_try?'<span class="badge mode">주민 체험 · 휴대폰 응답</span>':'')+'<span class="badge hz">'+esc(data.hazard_label||'산불')+'</span><span class="badge mode">'+esc(data.mode_label)+'</span><span class="badge off">'+esc(data.real_dialing_label)+'</span><span class="badge state'+cls+'" id="state-badge">'+esc(c.status_label)+'</span>';
 const need=r=>' title="'+esc(ROLE[r])+' 역할에서 할 수 있습니다"';
 let a='';
 if(st==='DRAFT')a+='<button class="btn btn-gold" id="btn-approve"'+(can.approve?'':' disabled'+need('approver'))+'>발신 승인</button>';
 if(st==='APPROVED'||st==='PAUSED')a+='<button class="btn btn-gold" id="btn-dispatch"'+(can.dispatch?'':' disabled'+need('operator'))+'>'+(st==='PAUSED'?'모의 발신 재개':'모의 발신 시작')+'</button>';
 if(st==='COMPLETE')a+='<button class="btn btn-gold" id="btn-retry"'+(can.retry?'':' disabled'+need('operator'))+'>미응답 재확인</button>';
 if(data.is_try)a+='<button class="btn" id="btn-try-reset"'+(session.role==='operator'?'':' disabled title="운영 담당자 역할에서 초기화합니다"')+'>체험 초기화</button>';
 const openHelp=data.people.some(p=>['REQUESTED','ASSIGNED','DECLINED'].includes(p.support)&&!p.rescue_119&&p.evacuation!=='ARRIVAL_CONFIRMED');
 if(!data.is_try&&!['DRAFT','CANCELLED'].includes(st)&&openHelp)a+='<button class="btn" id="btn-simtime"'+(session.role==='operator'?'':' disabled title="운영 담당자 역할에서 할 수 있습니다"')+' title="훈련용: 자동 인계 시계만 '+(data.escalation_minutes||10)+'분 앞당깁니다">모의 시간 '+(data.escalation_minutes||10)+'분 경과</button>';
 a+='<button class="btn btn-stop" id="btn-pause"'+(can.pause?'':' disabled title="발신 중일 때 운영 담당자·승인 책임자가 중지합니다"')+'>전체 중지</button>';
 const note=data.is_try?'심사위원이 휴대폰(/try)에서 받은 모의 전화 응답이 3초마다 반영됩니다. 실제 전화는 걸리지 않습니다.':st==='DRAFT'?(can.approve?'대상·장소·안내문을 확인하고 승인합니다. 생성자와 승인자는 달라야 합니다.':'발신 승인은 승인 책임자만 합니다(오른쪽 위 시연 역할에서 변경).'):'실제 전화는 걸리지 않습니다. 모의 발신만 동작합니다.';
 $('#actions').innerHTML=a+'<p class="action-note">'+esc(note)+'</p>';
}
function satLine(){
 if(!sat)return '위성 참고: 불러오는 중이거나 받지 못했습니다(자료 없음 ≠ 안전).';
 const gk=(sat.providers||[]).find(p=>p.id==='KMA_GK2A_FF')||{},fr=sat.fire_risk||{};
 return '위성 참고(참고용·발신 근거 아님): NASA FIRMS 남한 열점 '+sat.count+'건(최신 '+fmt(sat.newest_acquired_at_kst)+'), 천리안2A 탐지 '+(gk.count??'—')+'건, 산불위험도 남한 p90 '+(fr.distribution&&fr.distribution.p90!=null?fr.distribution.p90:'—')+'(상대값).';
}
function reportText(){
 if(scope==='all'){const t=list.totals;return ['훈련·작업 '+list.campaign_count+'개, 대상 합계 '+t.total+'명입니다.','전화 응답 '+t.responded+'명, 미응답·연결 실패 '+t.unanswered+'명, 도움 요청 '+t.help+'명(배정 필요 '+t.help_unassigned+'명), 도착 확인 '+t.arrived+'명입니다.','캠페인별 숫자는 아래 표에서 확인하세요.']}
 const c=data.campaign,t=data.tiles,ppl=data.people;
 const s={DRAFT:'승인 대기 중입니다. 승인 책임자가 대상 '+t.total+'명·대피 장소·안내문을 확인하면 모의 발신을 시작할 수 있습니다.',APPROVED:'발신이 승인되었습니다(24시간 유효). 아직 모의 발신 전입니다.',RUNNING:'모의 발신 중입니다. 대상 '+t.total+'명 중 '+(t.total-t.waiting)+'명 처리되었습니다.',PAUSED:'담당자가 발신을 중지했습니다. 다시 시작하기 전까지 남은 발신은 멈춰 있습니다.',COMPLETE:'1차 발신을 마쳤습니다. 발신 종료는 주민 전원의 도착을 뜻하지 않습니다.',CANCELLED:'취소된 캠페인입니다.'}[c.status];
 const retry=ppl.filter(p=>['NO_ANSWER','FAILED'].includes(p.contact)&&callsLeft(p)).length;
 return [s,'도움 요청 '+t.help+'명 중 '+(t.help-t.help_unassigned)+'명은 조력자 배정 중이고, '+t.help_unassigned+'명은 배정이 필요합니다.',
  '미응답·연결 실패 '+t.unanswered+'명 — 재확인 가능 '+retry+'명(집 전화·휴대폰 각 2회), 시도 한도 '+(t.unanswered-retry)+'명은 현장 확인으로 넘깁니다.',
  '도착 확인 '+t.arrived+'명 / 대피 시작 응답 '+t.departed+'명. 전화 응답은 도착이 아닙니다.'];
}
function tile(k,cls,label,num,sub){return '<button class="tile '+cls+'" data-goto="'+k+'" aria-label="'+esc(label)+' '+num+'명, '+esc(sub)+', 목록에서 보기"><span class="t-label">'+label+'</span><span class="n-wrap"><span class="t-num" data-count="'+k+'">'+num+'</span><span class="n-run" aria-hidden="true"></span><span class="t-unit">명</span></span><span class="t-sub">'+sub+'</span></button>'}
const HOUSE={go:'대피 시작 응답',etc:'그 밖의 응답',help:'도움 요청',none:'미응답·연결 실패',late:'대피 시작 · 도착 지연',review:'말 응답 · 확인 필요',done:'도착 확인',wait:'발신 전·대기'};
const GROUP={act:{label:'조치 필요',parts:['help','none','late','review']},evac:{label:'대피 중',parts:['go','etc']},done:{label:'도착 확인',parts:['done']},wait:{label:'발신 전·대기',parts:['wait']}};
const GROUP_OF={help:'act',none:'act',late:'act',review:'act',go:'evac',etc:'evac',done:'done',wait:'wait'};
function houseState(p){return p.priority==='DELAYED'?'late':p.priority==='REVIEW'?'review':p.evacuation==='ARRIVAL_CONFIRMED'?'done':['REQUESTED','ASSIGNED','ACCEPTED','DECLINED'].includes(p.support)||p.rescue_119?'help':['NO_ANSWER','FAILED'].includes(p.contact)?'none':p.contact==='RESPONDED'?(p.evacuation==='DEPARTED'?'go':'etc'):'wait'}
// v4.3 가구: 집 한 채 = 한 가구, 집 아래 작은 원 = 주민 1명. 집 상태 = 가장 급한 식구, 모두 도착해야 도착 확인.
const URG=['help','none','late','review','wait','etc','go','done'];
const byId=()=>Object.fromEntries(data.people.map(p=>[p.id,p]));
function homeOf(hh,ix){const ms=hh.member_ids.map(i=>ix[i]).filter(Boolean).sort((a,b)=>URG.indexOf(houseState(a))-URG.indexOf(houseState(b))||a.label.localeCompare(b.label));return {hh,ms,st:ms.length?houseState(ms[0]):'wait'}}
function homes(){const ix=byId();return (data.households||[]).map(h=>homeOf(h,ix))}
function dotsHtml(ms){return '<span class="pdots" aria-hidden="true">'+ms.slice(0,4).map(p=>'<i class="pdot '+houseState(p)+'"></i>').join('')+(ms.length>4?'<span class="more">+'+(ms.length-4)+'</span>':'')+'</span>'}
function homeTip(h){return h.hh.label+' · '+h.ms.length+'명 · '+h.ms.map(p=>p.label+' '+HOUSE[houseState(p)]).join(', ')}
function houseSvg(st){return '<svg viewBox="0 0 40 40" class="house '+st+'" data-state="'+st+'" aria-hidden="true" focusable="false"><path class="walls" d="M10 17V33H30V17"/><path class="roof" d="M6 20 20 8 34 20"/><rect class="win" x="16" y="21" width="8" height="7" rx="0.8"/><g class="bdg bdg-act"><circle cx="33" cy="9" r="5.5"/><path d="M33 6.2v3.4M33 11.7v.3"/></g><g class="bdg bdg-done"><circle cx="33" cy="9" r="5.5"/><path d="M30.6 9.1l1.7 1.7 3.2-3.4"/></g></svg>'}
function counts(){
 const cnt=Object.fromEntries(URG.map(k=>[k,0]));data.people.forEach(p=>cnt[houseState(p)]++);
 const H=homes(),act=['help','none','late','review'];
 return {cnt,H,act:act.reduce((a,k)=>a+cnt[k],0),actH:H.filter(h=>act.includes(h.st)).length,doneH:H.filter(h=>h.st==='done').length};
}
function village(){
 const ppl=data.people,{cnt,H,actH,doneH}=counts();
 const hs=H.map(h=>{const tip=homeTip(h);return '<button type="button" class="house-btn'+(panel.hid===h.hh.id?' sel':'')+'" data-house="'+esc(h.hh.id)+'" title="'+esc(tip)+'" aria-label="'+esc(tip)+', 상세 보기">'+houseSvg(h.st)+dotsHtml(h.ms)+'</button>'}).join('');
 const desc='조치 필요 '+actH+'가구 · 식구 모두 도착 '+doneH+'가구';
 const legend='<div class="hlegend"><span class="legend-title">● 작은 원 = 주민 1명 (색과 모양으로 상태 구분)</span><ul>'+URG.map(k=>'<li><i class="pdot '+k+'"></i>'+HOUSE[k]+' <b>'+cnt[k]+'명</b></li>').join('')+'</ul></div><p class="legend-note">집 색은 그 집에서 가장 급한 사람을 따릅니다. 식구가 모두 도착해야 집이 「도착 확인」이 됩니다. 원은 4개까지 그리고, 그보다 많으면 「+n」으로 줄입니다. 대피 시작 뒤 '+(data.arrival_delay_minutes||30)+'분이 지나도 도착 확인이 없으면 「도착 지연」으로 표시합니다(표시만, 상태는 그대로). 집을 누르면 식구별 상태와 조치가 열립니다.</p>';
 return '<section class="village reveal" aria-labelledby="v-title"><div class="sec-head"><h2 id="v-title">주민 '+ppl.length+'명 · '+H.length+'가구</h2><span class="sec-sub">'+esc(desc)+'</span></div><div class="houses" role="group" aria-label="'+esc('주민 '+ppl.length+'명 '+H.length+'가구 집 격자: '+desc)+'">'+hs+'</div>'+legend+'</section>';
}
function satHtml(){return esc(satLine())+' <a href="/workspace#sources">위성 참고 자세히</a>'}
function summary(){
 const upd=scope==='all'?(list.campaigns[0]||{}).created_at:data.updated_at;
 const lines=reportText().map(x=>'<li>'+esc(x).replace(/^(도움 요청 \d+명)/,'<em class="hl-help">$1</em>')+'</li>').join('');
 return '<section class="report summary reveal" aria-labelledby="rep-title"><div class="sec-head"><h2 id="rep-title">상황 요약</h2><span class="updated">'+ago(upd)+' 갱신 · '+fmt(upd)+'</span></div><ol class="lines">'+lines+'</ol><p class="sat ref" id="sat-line">'+satHtml()+'</p><div class="legend-line"><p class="neq-big">전화 응답 <span class="neq-sign">≠</span> 도착</p><p class="neq-txt">'+esc(scope==='all'?'전화 응답은 대피 시작 신호이고, 도착은 현장 확인자가 근거로 확인합니다(응답 ≠ 도착).':data.legend)+'</p>'+principles()+'</div></section>';
}
function renderDashboard(){
 const t=scope==='all'?list.totals:data.tiles;
 const key=scope==='all'?'all':cid,fresh=shown.key!==key;shown.key=key;
 const go=(scope==='current'&&data&&data.go_label)||'대피 시작';
 let tiles;
 if(scope==='all')tiles='<section class="tiles reveal" aria-label="대피 확인 숫자">'+tile('all','','대상',t.total,'발신 대기 '+t.waiting+'명 · 합성 주민')+tile('RESPONDED','','응답('+go+')',t.responded,go+' '+t.departed+'명 · 도착 아님')+tile('UNANSWERED','','미응답',t.unanswered,'미응답·연결 실패')+tile('HELP','help','도움 요청 · 긴급',t.help,'배정 필요 '+t.help_unassigned+'명')+tile('ARRIVED','done','도착 확인',t.arrived,'현장 확인자가 근거로 확인')+'</section>';
 else{const k=counts();   // v4.3 사람·가구 함께
  tiles='<section class="tiles reveal" aria-label="대피 확인 숫자">'+tile('all','','대상',t.total,(t.households||k.H.length)+'가구 · 합성 주민')+tile('RESPONDED','','대피 중',k.cnt.go+k.cnt.etc,go+' 응답 · 도착 아님'+(t.delayed?' · 도착 지연 '+t.delayed+'명':''))+tile('HELP','help','도움 요청',k.cnt.help,'배정 필요 '+t.help_unassigned+'명'+(t.rescue?' · 119 이관 '+t.rescue+'명':''))+tile('ACT','act','조치 필요',k.act,k.actH+'가구 · 미응답 '+t.unanswered+'명')+tile('ARRIVED','done','도착 확인',t.arrived,'식구 모두 도착 '+k.doneH+'가구')+'</section>'}
 let low='';
 if(scope==='all')low='<section class="highlights reveal"><h2>캠페인별 기록</h2><p class="sub">조직의 모든 훈련·작업. 행을 누르면 그 캠페인의 상황판으로 갑니다.</p><table class="res"><thead><tr><th>캠페인</th><th>상태</th><th>대상</th><th>응답</th><th>미응답</th><th>도움 요청</th><th>도착 확인</th><th>생성</th></tr></thead><tbody>'+list.campaigns.map(c=>'<tr><td data-label="캠페인"><a href="?c='+esc(c.id)+'#dashboard" data-open="'+esc(c.id)+'">'+esc(c.title)+'</a></td><td data-label="상태">'+esc(c.status_label)+'</td><td data-label="대상">'+c.tiles.total+'</td><td data-label="응답">'+c.tiles.responded+'</td><td data-label="미응답">'+c.tiles.unanswered+'</td><td data-label="도움 요청">'+c.tiles.help+'</td><td data-label="도착 확인">'+c.tiles.arrived+'</td><td data-label="생성">'+fmt(c.created_at)+'</td></tr>').join('')+'</tbody></table></section>';
 else{
  const urgent=data.people.filter(p=>['OUTAGE','HELP','CONFLICT','UNANSWERED','DELAYED','REVIEW','IDENTITY'].includes(p.priority));
  low='<section class="highlights urgent reveal" aria-labelledby="hl-title"><h2 id="hl-title">긴급 확인 대상</h2><p class="sub">'+((data.outages||[]).length?'통신 두절 구역·':'')+'도움 요청·미응답 주민부터 · '+urgent.length+'명'+(urgent.length>6?' 중 일부 — 전체는 목록에서':'')+'</p><div class="hl-row">'+(urgent.length?urgent.slice(0,12).map(personCard).join(''):'<p class="empty">지금 긴급 확인 대상이 없습니다. 자료 없음 ≠ 안전 — 미발신·미확인 주민은 목록에서 확인하세요.</p>')+'</div></section>';
 }
 $('#view').innerHTML=rescueBanner()+outageBanner()+shortageBanner()+tiles+(scope==='all'?'<div class="grid2 single">'+summary()+'</div>':'<div class="grid2">'+village()+summary()+'</div><div id="ai-slot"></div>')+low;
 if(scope!=='all')renderAICard();
 animate(fresh);
}
function animate(fresh){
 const v=$('#view'),rv=[...v.querySelectorAll('.reveal')],hs=[...v.querySelectorAll('.house')],cards=[...v.querySelectorAll('.hl')],tl=[...v.querySelectorAll('.tile')];
 if(!fresh||REDUCE){rv.forEach(r=>r.classList.add('in'));hs.forEach(h=>h.classList.add('show','on'));countUp(tl,false);return}
 cards.forEach(c=>c.classList.add('rv'));
 requestAnimationFrame(()=>{
  rv.forEach((r,k)=>{r.style.transitionDelay=(k*0.12)+'s';r.classList.add('in')});
  hs.forEach((h,k)=>{h.style.transitionDelay=(0.35+k*0.018)+'s';h.classList.add('show')});
  const rank={go:0,etc:1,none:2,wait:2,late:2,review:2,help:3,done:4};
  hs.map((h,i)=>[rank[h.dataset.state]*1000+i,h]).sort((a,b)=>a[0]-b[0]).forEach((x,k)=>setTimeout(()=>x[1].classList.add('on'),1300+k*55+(k-3*Math.floor(k/3))*40));
  cards.forEach((c,k)=>{c.style.transitionDelay=(0.9+k*0.07)+'s';c.classList.add('in')});
  countUp(tl,true);
 });
}
function countUp(tl,fresh){
 tl.forEach(b=>{
  const n=b.querySelector('.t-num'),w=b.querySelector('.n-wrap'),run=b.querySelector('.n-run');if(!n||!w||!run)return;
  const to=Number(n.textContent),sk=shown.key+':'+n.dataset.count,prev=shown.nums[sk],from=fresh?0:(prev===undefined?to:prev);shown.nums[sk]=to;
  if(REDUCE||from===to||isNaN(to))return;
  w.classList.add('counting');run.textContent=String(from);const t0=performance.now(),dur=fresh?1400:700;
  const tick=now=>{const p=Math.min(1,(now-t0)/dur),e=1-Math.pow(1-p,3);run.textContent=String(Math.round(from+(to-from)*e));if(p<1&&w.isConnected)requestAnimationFrame(tick);else w.classList.remove('counting')};
  requestAnimationFrame(tick);
 });
}
function callsLeft(p){return (p.has_home&&(p.home_attempts||0)<2)||((p.has_mobile||!p.has_home)&&p.attempts<2)}   // v4.3 집 전화 2회 · 휴대폰 각 2회
function canRetry(p){const c=data.campaign;return data.can.retry&&c.status==='COMPLETE'&&!(c.expires_at&&new Date(c.expires_at)<new Date())&&['NO_ANSWER','FAILED'].includes(p.contact)&&!p.conflict&&callsLeft(p)}
function retryWhy(p){const c=data.campaign;return !data.can.retry?'운영 담당자 역할에서 할 수 있습니다.':!['NO_ANSWER','FAILED'].includes(p.contact)?(p.contact==='WAITING'?'재확인 전화가 이미 대기 중입니다.':'미응답·연결 실패 주민에게만 겁니다.'):!callsLeft(p)?'집 전화·휴대폰 시도 한도(각 2회)에 도달했습니다 — 현장 확인으로 넘겨 주세요.':c.status!=='COMPLETE'?'현재 발신 차수를 마친 뒤 걸 수 있습니다.':(c.expires_at&&new Date(c.expires_at)<new Date())?'발신 승인 유효기간(24시간)이 지났습니다 — 승인 책임자의 재승인이 필요합니다.':p.conflict?'기록 충돌을 먼저 해소해 주세요.':''}
function canAssign(p){const st=data.campaign.status;return data.can.assign&&!p.conflict&&p.evacuation!=='ARRIVAL_CONFIRMED'&&!['ASSIGNED','ACCEPTED'].includes(p.support)&&(['REQUESTED','DECLINED'].includes(p.support)||['NO_ANSWER','FAILED'].includes(p.contact))&&!['DRAFT','CANCELLED'].includes(st)}
function canArrive(p){const st=data.campaign.status;return data.can.arrive&&!p.conflict&&p.evacuation!=='ARRIVAL_CONFIRMED'&&!['DRAFT','CANCELLED'].includes(st)}
function buttons(p,where){
 return '<div class="row-btns"><button data-act="assign" data-pid="'+esc(p.id)+'"'+(where?' data-where="'+where+'"':'')+(canAssign(p)?'':' disabled title="'+(data.can.assign?'도움 요청·미응답 주민에게 배정합니다':'운영 담당자·현장 확인자 역할에서 배정합니다')+'"')+'>조력자 배정</button><button data-act="arrive" data-pid="'+esc(p.id)+'"'+(where?' data-where="'+where+'"':'')+(canArrive(p)?'':' disabled title="'+(data.can.arrive?'이미 확인됐거나 확인할 수 없는 상태입니다':'현장 확인자 역할에서 확인합니다')+'"')+'>도착 확인</button></div>'+form(p,where);
}
function form(p,where){
 if(!openForm||openForm.pid!==p.id||(openForm.where||'')!==(where||''))return '';
 if(openForm.kind==='assign'){const hs=data.helpers.filter(h=>h.zone===p.zone&&h.can_visit&&(h.tier!==1||!h.area||h.area===p.area));return '<form class="iform" data-form="assign"><select name="helper" aria-label="같은 권역 방문 가능 조력자">'+hs.map(h=>'<option value="'+esc(h.id)+'"'+(h.load>=h.capacity?' disabled':'')+'>'+esc(h.label)+' · '+esc(TIER[h.tier]||'')+(h.area?' '+esc(h.area):'')+' · 담당 '+h.load+'/'+h.capacity+'명</option>').join('')+'</select><button type="submit">배정</button><button type="button" class="cancel" data-act="close">취소</button></form>'}
 return '<form class="iform" data-form="arrive"><input name="evidence" maxlength="300" aria-label="확인 근거" placeholder="확인 근거(예: 대피소에서 본인 직접 확인)" required><button type="submit">도착 확인 저장</button><button type="button" class="cancel" data-act="close">취소</button></form>';
}
function steps(p){
 const c=p.contact,e=p.evacuation,su=p.support,arr=e==='ARRIVAL_CONFIRMED';
 const st=(cls,x,y)=>'<li'+(cls?' class="'+cls+'"':'')+'><i></i>'+x+'<br>'+y+'</li>';
 return '<ol class="steps" aria-label="진행 단계">'+
  st(c==='RESPONDED'?'ok':['NO_ANSWER','FAILED'].includes(c)?'alert':'','전화',esc(CONTACT[c]||c)+(p.attempts?' '+p.attempts+'회':''))+
  st(arr||e==='DEPARTED'?'ok':'','대피',esc(EVAC[e]||e))+
  st(['REQUESTED','DECLINED'].includes(su)?'alert':['ASSIGNED','ACCEPTED','COMPLETED'].includes(su)?'ok':'','지원',esc(SUPPORT[su]||su))+
  st(p.helper_name?'ok':'','조력자',p.helper_name?esc(p.helper_name):'배정 전')+
  st(arr?'done':'','도착',arr?'확인':'확인 전')+'</ol>';
}
function personCard(p){
 return '<article class="hl '+p.priority+'" data-pid="'+esc(p.id)+'"><span class="prio '+p.priority+'">'+esc(p.priority_label)+'</span><h3>'+esc(p.label)+'</h3><p class="meta">'+(p.household_label?esc(p.household_label)+' · ':'')+esc(p.zone)+(p.need?' · '+esc(p.need):'')+(p.shared?' · 공동 연락처':'')+' · '+ago(p.last_event_at)+'</p>'+steps(p)+buttons(p)+'</article>';
}
const CALL={DTMF_1:'전화 응답 · 1번(대피 시작)',DTMF_2:'전화 응답 · 2번(도움 요청)',NO_ANSWER:'미응답',CALL_FAILED:'연결 실패',IDENTITY_REVIEW:'공동 연락처 · 응답 대상 확인 필요'};
const REC={RETRY_QUEUED:'재확인 전화 등록(모의)',ASSIGN:'조력자 배정',ACCEPT:'조력자 수락',DECLINE:'조력자 거절',COMPLETE:'지원 완료',ARRIVE:'도착 확인',OFFLINE:'종이 기록 대조',RESOLVE:'충돌 해소',VERIFY_IDENTITY:'응답 대상 확인'};
function openPanel(hid){panel.hid=hid;panel.from=hid;panel.open={};renderPanel(true)}
function closePanel(){
 const el=$('#rp'),from=panel.from;panel.hid=null;if(openForm&&openForm.where==='panel')openForm=null;
 el.classList.remove('open');document.querySelectorAll('.house-btn.sel').forEach(b=>b.classList.remove('sel'));
 setTimeout(()=>{if(!panel.hid)el.hidden=true},REDUCE?0:300);
 const f=from&&[...document.querySelectorAll('[data-house]')].find(b=>b.dataset.house===from);if(f)f.focus();
}
async function loadEvents(pid){try{const d=await api('/api/dashboard/'+cid+'/people/'+pid);panel.events[pid]=d.events;panel.detail[pid]=d}catch(e){panel.events[pid]=null;panel.detail[pid]=null}if(panel.hid&&data.households.some(h=>h.id===panel.hid&&h.member_ids.includes(pid)))renderPanel(false)}
function canRescue(p){const st=data.campaign.status;return ['operator','field'].includes(session.role)&&!p.rescue_119&&p.evacuation!=='ARRIVAL_CONFIRMED'&&!p.conflict&&!['DRAFT','CANCELLED'].includes(st)}
function memberBody(p){
 const ev=panel.events[p.id],d=panel.detail[p.id];
 const hold=ev==='loading'?'<p class="rp-note">불러오는 중입니다.</p>':ev===null?'<p class="rp-note">기록을 불러오지 못했습니다.</p>':null;
 const why=[];
 if(!canRetry(p))why.push('재확인 전화 — '+retryWhy(p));
 if(!canAssign(p))why.push('조력자 배정 — '+(data.can.assign?(['ASSIGNED','ACCEPTED'].includes(p.support)?'이미 조력자가 배정되었습니다.':'도움 요청·미응답 주민에게만 배정합니다.'):'운영 담당자·현장 확인자 역할에서 할 수 있습니다.'));
 if(!canArrive(p))why.push('도착 확인 — '+(data.can.arrive?(p.evacuation==='ARRIVAL_CONFIRMED'?'이미 도착이 확인되었습니다.':'지금 상태에서는 확인할 수 없습니다.'):'현장 확인자 역할에서 할 수 있습니다.'));
 const g=d&&d!=='loading'&&d.guardian_alerts&&d.guardian_alerts.length?'<p class="rp-guard">보호자 알림(모의) '+d.guardian_alerts.map(x=>esc(x.guardian_id)+' · '+esc(x.reason_label)+' · '+fmt(x.created_at)).join(' / ')+' — 실제 발송 없음</p>':'';
 const r=p.rescue_119?'<p class="rp-rescue"><b>119 구조 이관(모의)</b> · '+fmt(p.rescue_119_at)+' · 도착 확인 전까지 추적</p>':p.esc_stage?'<p class="rp-guard">자동 인계 '+p.esc_stage+'단계 · '+esc(TIER[p.helper_tier]||'')+'</p>':'';
 return insightTop(p,d)+r+g+'<dl class="rp-axes"><dt>연락</dt><dd>'+esc(CONTACT[p.contact]||p.contact)+' · '+(p.has_mobile?'휴대폰 '+p.attempts+'회':'휴대폰 없음')+(p.has_home?' · 집 전화 '+(p.home_attempts||0)+'회':'')+'</dd><dt>대피</dt><dd>'+esc(EVAC[p.evacuation]||p.evacuation)+(p.arrived_at?' · '+fmt(p.arrived_at):'')+'</dd><dt>지원</dt><dd>'+esc(SUPPORT[p.support]||p.support)+'</dd><dt>조력자</dt><dd>'+(p.helper_name?esc(p.helper_name)+(p.helper_tier?' · '+esc(TIER[p.helper_tier]):''):'배정 전')+'</dd></dl>'+
  '<h4>조치</h4><div class="row-btns rp-retry"><button data-act="retry-person" data-pid="'+esc(p.id)+'"'+(canRetry(p)?'':' disabled')+'>재확인 전화(모의)</button><button data-act="rescue" data-pid="'+esc(p.id)+'" class="b119"'+(canRescue(p)?'':' disabled title="'+(p.rescue_119?'이미 119 이관됨':'운영 담당자·현장 확인자 역할에서 할 수 있습니다')+'"')+'>119 이관(모의)</button></div>'+buttons(p,'panel')+(why.length?'<ul class="rp-why">'+why.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>':'')+
  insight(p,d,hold);
}
function renderPanel(focus){
 const el=$('#rp');if(!el)return;
 const hh=panel.hid&&data&&scope==='current'?(data.households||[]).find(h=>h.id===panel.hid):null;
 if(!hh){if(panel.hid)closePanel();return}
 const h=homeOf(hh,byId());
 h.ms.forEach(p=>{const vk=p.version+'|'+p.priority_label;if(panel.ver[p.id]!==vk){const first=panel.ver[p.id]===undefined;panel.ver[p.id]=vk;if(first)panel.events[p.id]='loading';loadEvents(p.id)}});
 const g=GROUP_OF[h.st],all=h.ms.every(p=>houseState(p)==='done');
 if(!Object.keys(panel.open).length&&h.ms[0])panel.open[h.ms[0].id]=true;
 const phone=hh.has_home?'집 전화 1대'+(h.ms.some(p=>p.has_mobile)?' · 휴대폰 '+h.ms.filter(p=>p.has_mobile).length+'대':''):h.ms.length>1?'공동 연락처':'휴대폰 1대';
 el.innerHTML='<div class="rp-head"><div><span class="rp-grp g-'+g+'">'+GROUP[g].label+(GROUP[g].label!==HOUSE[h.st]?' · '+HOUSE[h.st]:'')+'</span><h2 id="rp-title" tabindex="-1">'+esc(hh.label)+'</h2><p class="rp-meta">'+h.ms.length+'명 · '+esc(phone)+(hh.area?' · '+esc(hh.area):'')+'</p></div><button type="button" class="rp-close" data-rp-close aria-label="상세 닫기">×</button></div>'+
  '<p class="p-state">집 표시: <b>'+HOUSE[h.st]+'</b>'+(all?' — 식구 모두 도착':' — 가장 급한 식구 기준')+'</p>'+
  '<ul class="members">'+h.ms.map(p=>{const d=panel.detail[p.id],st=houseState(p);return '<li><i class="pdot '+st+'"></i><div><b>'+esc(p.label)+'</b><span>'+esc(p.priority_label)+'</span><small>'+(d&&d!=='loading'?'현재 상태 '+esc(dur(d.since_minutes))+'째 · ':'')+(p.has_mobile?'휴대폰 있음':'집 전화로만')+(p.need?' · '+esc(p.need):'')+'</small></div></li>'}).join('')+'</ul>'+
  h.ms.map(p=>'<details class="rp-member" data-member="'+esc(p.id)+'"'+(panel.open[p.id]?' open':'')+'><summary><i class="pdot '+houseState(p)+'"></i><b>'+esc(p.label)+'</b> · '+esc(p.priority_label)+'</summary>'+memberBody(p)+'</details>').join('')+
  '<p class="rp-note">재확인 전화는 모의 발신으로만 처리하며 실제 전화는 걸리지 않습니다. 집 전화 최대 2회 · 휴대폰 각 최대 2회.</p>';
 if(el.hidden){el.hidden=false;requestAnimationFrame(()=>el.classList.add('open'))}else el.classList.add('open');
 document.querySelectorAll('.house-btn').forEach(b=>b.classList.toggle('sel',b.dataset.house===hh.id));
 if(focus)$('#rp-title').focus();
 const f=el.querySelector('form input,form select');if(f&&openForm&&openForm.where==='panel')f.focus();
}
document.addEventListener('toggle',e=>{const d=e.target;if(d.classList&&d.classList.contains('rp-member'))panel.open[d.dataset.member]=d.open},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&panel.hid)closePanel()});
// ---------------- v4.2 주민 상세: 경과·도착 지연 경고·AI 판단 근거·타임라인(읽기 전용 API) ----------------
const dur=m=>m==null?'기록 없음':m<120?m+'분':m<2880?Math.floor(m/60)+'시간':Math.floor(m/1440)+'일';
function insightTop(p,d){
 if(!d||d==='loading')return '';
 return '<p class="rp-since">현재 상태 <b>'+esc(dur(d.since_minutes))+'</b>째'+(d.since?' · 마지막 기록 '+fmt(d.since):'')+'</p>'+(d.warning?'<div class="rp-warn" role="alert"><b>'+esc(d.warning.text)+'</b><span>'+esc(d.warning.detail)+'</span></div>':'');
}
function basisHtml(d){
 const b=d.basis,na='<span class="na">기록 없음</span>',v=x=>x?esc(x):na;
 return '<h4>AI 판단 근거</h4><dl class="rp-basis"><dt>응답 원문</dt><dd>'+(b.utterance?'「'+esc(b.utterance)+'」':na)+'</dd><dt>분류 결과</dt><dd>'+v(b.classification)+(b.rule?' <small>키워드 규칙: '+esc(b.rule)+'</small>':'')+'</dd><dt>판단 주체</dt><dd>'+v(b.source)+'</dd><dt>담당자 확인</dt><dd>'+(b.needs_human?'<b class="need">필요</b>':'필요 없음')+(b.needs_reason?' <small>'+esc(b.needs_reason)+'</small>':'')+'</dd><dt>우선순위 이유</dt><dd>'+esc(d.priority_reason)+'</dd>'+(d.attributes&&d.attributes.length?'<dt>명단 속성</dt><dd>'+d.attributes.map(esc).join(' · ')+'</dd>':'')+'</dl><p class="rp-note">AI는 분류만 하고 상태를 바꾸지 않습니다. 상태는 숫자 버튼 응답과 담당자 기록으로만 바뀝니다.</p>';
}
function timelineHtml(d){
 return '<h4>타임라인</h4>'+(d.timeline.length?'<ol class="rp-list rp-tl">'+d.timeline.map(x=>'<li class="k-'+esc(x.kind)+'"><span>'+esc(x.label)+'</span><small>'+fmt(x.at)+(x.detail?' · '+esc(x.detail):'')+'</small></li>').join('')+'</ol>':'<p class="rp-note">기록이 없습니다.</p>');
}
function insight(p,d,hold){
 if(hold)return '<h4>AI 판단 근거 · 타임라인</h4>'+hold;
 if(!d)return '<p class="rp-note">상세를 불러오지 못했습니다.</p>';
 return basisHtml(d)+timelineHtml(d);
}


const BUCKET={HELP:'도움 요청',UNANSWERED:'미응답',RESPONDED:'응답',ARRIVED:'도착 확인',OTHER:'발신 전·대기'};
const COLS=[['priority','우선순위'],['label','주민'],['household_label','가구'],['zone','권역'],['contact','연락'],['evacuation','대피'],['support','지원'],['helper_name','조력자'],['last_event_at','최근 기록']];
function rowsForList(){
 const rank=Object.fromEntries(data.priority_order.map((x,i)=>[x.key,i]));
 let r=data.people.filter(p=>lf.show[bucket(p)]&&(p.label+p.contact_id+p.zone+(p.household_label||'')).includes(lf.q));
 const key=lf.sort,val=p=>key==='priority'?rank[p.priority]:(p[key]??'');
 return r.sort((a,b)=>(val(a)>val(b)?1:val(a)<val(b)?-1:0)*lf.dir||a.label.localeCompare(b.label));
}
function renderList(){
 if(scope==='all'){scope='current'}
 const rows=rowsForList();
 const head=COLS.map(([k,l])=>'<th aria-sort="'+(lf.sort===k?(lf.dir>0?'ascending':'descending'):'none')+'"><button data-sort="'+k+'">'+l+(lf.sort===k?(lf.dir>0?' ▲':' ▼'):'')+'</button></th>').join('')+'<th>조치</th>';
 $('#view').innerHTML='<div class="list-tools"><input class="search" id="q" type="search" placeholder="주민·가구·연락 식별자·권역 검색" aria-label="검색" value="'+esc(lf.q)+'"><div class="checks" role="group" aria-label="상태 거르기">'+Object.keys(BUCKET).map(k=>'<label><input type="checkbox" data-bucket="'+k+'"'+(lf.show[k]?' checked':'')+'><span class="dot '+k+'"></span>'+BUCKET[k]+'</label>').join('')+'</div></div><p class="results"><span id="result-count">'+rows.length+'</span>명 표시 / 전체 '+data.people.length+'명</p>'+
 (rows.length?'<table class="res"><thead><tr>'+head+'</tr></thead><tbody>'+rows.map(p=>'<tr data-pid="'+esc(p.id)+'" data-bucket="'+bucket(p)+'"><td data-label="우선순위"><span class="prio '+p.priority+'">'+esc(p.priority_label)+'</span></td><td data-label="주민"><b>'+esc(p.label)+'</b><small>'+esc(p.contact_id)+(p.shared?' · 공동':'')+'</small></td><td data-label="가구">'+(p.household_id?'<button type="button" class="hh-link" data-house="'+esc(p.household_id)+'">'+esc(p.household_label)+'</button>':'<button type="button" class="hh-link" data-house="p:'+esc(p.id)+'">1인</button>')+(p.has_home?'<small>집 전화 '+(p.home_attempts||0)+'회</small>':'')+'</td><td data-label="권역">'+esc(p.zone)+(p.area?' '+esc(p.area):'')+'</td><td data-label="연락">'+esc(CONTACT[p.contact]||p.contact)+'<small>발신 '+p.attempts+'회</small></td><td data-label="대피">'+esc(EVAC[p.evacuation]||p.evacuation)+(p.arrived_at?'<small>'+fmt(p.arrived_at)+'</small>':'')+'</td><td data-label="지원">'+esc(SUPPORT[p.support]||p.support)+(p.rescue_119?'<small class="t119">119 이관</small>':'')+'</td><td data-label="조력자">'+esc(p.helper_name||'—')+'</td><td data-label="최근 기록">'+fmt(p.last_event_at)+'<small>'+ago(p.last_event_at)+'</small></td><td data-label="조치">'+buttons(p)+'</td></tr>').join('')+'</tbody></table>':'<p class="empty">조건에 맞는 주민이 없습니다.</p>');
 const q=$('#q');q.addEventListener('input',e=>{lf.q=e.target.value;const pos=e.target.selectionStart;renderList();const n=$('#q');n.focus();n.setSelectionRange(pos,pos)});
 const f=$('#view form input,#view form select');if(f)f.focus();
}
const ANCHOR=[['서울',37.566,126.978],['인천',37.456,126.705],['대전',36.35,127.385],['대구',35.871,128.601],['광주',35.16,126.851],['부산',35.18,129.075],['울산',35.539,129.311],['세종',36.48,127.289],['춘천',37.88,127.73],['강릉',37.75,128.9],['청주',36.64,127.49],['전주',35.82,127.15],['포항',36.03,129.36],['안동',36.57,128.73],['창원',35.23,128.68],['목포',34.8,126.39],['제주',33.5,126.53]];
function renderMap(){
 const W=800,H=754,x=lon=>(lon-124.5)/7.4*W,y=lat=>(38.65-lat)/5.65*H;
 let g='';for(let lo=125;lo<=131;lo++)g+='<line x1="'+x(lo)+'" y1="0" x2="'+x(lo)+'" y2="'+H+'" stroke="#1a273b"/><text x="'+(x(lo)+3)+'" y="'+(H-6)+'" font-size="12" fill="#7d8aa0">'+lo+'°E</text>';
 for(let la=34;la<=38;la++)g+='<line x1="0" y1="'+y(la)+'" x2="'+W+'" y2="'+y(la)+'" stroke="#1a273b"/><text x="4" y="'+(y(la)-4)+'" font-size="12" fill="#7d8aa0">'+la+'°N</text>';
 g+=ANCHOR.map(a=>'<circle cx="'+x(a[2])+'" cy="'+y(a[1])+'" r="3" fill="#aab4c3"/><text x="'+(x(a[2])+6)+'" y="'+(y(a[1])+4)+'" font-size="13" fill="#aab4c3">'+a[0]+'</text>').join('');
 const firms=sat&&layers.firms?(sat.items||[]):[],gk=sat&&layers.gk2a?(((sat.providers||[]).find(p=>p.id==='KMA_GK2A_FF')||{}).items||[]):[];
 g+=firms.map(p=>'<circle cx="'+x(p.lon).toFixed(1)+'" cy="'+y(p.lat).toFixed(1)+'" r="5.5" fill="#f2a516" stroke="#7a4b00" stroke-width="1.2"><title>FIRMS '+esc(p.satellite)+' '+esc(fmt(p.acquired_at_kst))+'</title></circle>').join('');
 g+=gk.map(p=>'<rect x="'+(x(p.lon)-6).toFixed(1)+'" y="'+(y(p.lat)-6).toFixed(1)+'" width="12" height="12" fill="#d64036" stroke="#6d140f" stroke-width="1.2"><title>천리안2A 탐지 '+esc(fmt(p.acquired_at_kst))+'</title></rect>').join('');
 const fr=sat&&sat.fire_risk;
 const side=mapSide==='legend'?'<h3>위성 참고 층 (참고용 · 발신 근거 아님)</h3><div class="lg"><svg class="sym" viewBox="0 0 16 16"><circle cx="8" cy="8" r="6" fill="#f2a516" stroke="#7a4b00"/></svg>NASA FIRMS 열점 · '+(sat?sat.count:'—')+'건</div><div class="lg"><svg class="sym" viewBox="0 0 16 16"><rect x="2" y="2" width="12" height="12" fill="#d64036" stroke="#6d140f"/></svg>천리안2A 탐지 · '+(sat?(((sat.providers||[]).find(p=>p.id==='KMA_GK2A_FF')||{}).count??'—'):'—')+'건</div><div class="lg"><svg class="sym" viewBox="0 0 16 16"><circle cx="8" cy="8" r="3" fill="#aab4c3"/></svg>시·도 중심점(위치 참고)</div>'+
  (fr&&fr.top_regions_by_p90?'<h3>산불위험도 상위 권역 (상대값)</h3>'+fr.top_regions_by_p90.map(r=>'<div class="lg">'+esc(r.region)+' · p90 '+r.p90+'</div>').join(''):'')+
  '<h3>주민·권역 위치</h3><p class="map-note">이 훈련의 주민과 권역에는 좌표가 없어 지도에 표시하지 않습니다. 범례 옆 [목록] 탭에서 권역별 현황을 보세요.</p>'
  :'<h3>권역별 현황</h3>'+data.zones.map(z=>'<div class="zone-row"><b>'+esc(z.zone)+'</b><span>'+z.total+'명 · '+(data.households||[]).length+'가구</span><span>응답 '+z.responded+' · 미응답 '+z.unanswered+' · 도움 '+z.help+' · 도착 '+z.arrived+'</span></div>').join('')+
  '<h3>반별 가구</h3>'+[...new Set(homes().map(h=>h.hh.area||'—'))].sort().map(a=>{const H=homes().filter(h=>(h.hh.area||'—')===a),n=H.reduce((x,h)=>x+h.ms.length,0),cv=(data.coverage&&data.coverage.areas.find(r=>r.area===a))||null;return '<div class="zone-row"><b>'+esc(a)+'</b><span>'+H.length+'가구 '+n+'명</span><span>조치 필요 '+H.filter(h=>['help','none','late','review'].includes(h.st)).length+'가구 · 식구 모두 도착 '+H.filter(h=>h.st==='done').length+'가구'+(cv&&cv.shortage?' · 조력자 부족 '+cv.shortage+'명':'')+'</span></div>'}).join('');
 $('#view').innerHTML='<div class="map-wrap"><aside class="map-side"><div class="side-tabs" role="tablist"><button role="tab" data-side="legend" aria-selected="'+(mapSide==='legend')+'">범례</button><button role="tab" data-side="list" aria-selected="'+(mapSide==='list')+'">목록</button></div>'+side+'</aside><section class="map-main"><div class="layer-pills" role="group" aria-label="표시 층"><button data-layer="firms" aria-pressed="'+layers.firms+'">● FIRMS 열점</button><button data-layer="gk2a" aria-pressed="'+layers.gk2a+'">■ 천리안2A 탐지</button></div><svg class="coord" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="남한 범위 위경도 격자 위 위성 탐지 위치">'+g+'</svg><p class="map-note">기본 지도 없음 — 외부 지도 타일을 쓰지 않고 위경도 격자와 시·도 중심점만 그립니다. 위성 탐지 위치는 실제 좌표이며 오탐·지연이 있습니다. 자료 없음 ≠ 안전.</p></section></div>';
}
let plan=null;
async function renderSettings(){
 $('#view').innerHTML='<section class="card settings"><h2>연결 설정</h2><p>불러오는 중입니다.</p></section>';
 try{plan=plan||await api('/api/integrations/selection')}catch(e){$('#view').innerHTML='<p class="empty">'+esc(e.message)+'</p>';return}
 if(view!=='settings')return;
 const s=plan.selection;
 $('#view').innerHTML='<section class="card settings"><h2>연결 설정 · 발신 조건</h2><dl class="kv"><dt>실제 발신</dt><dd><b>꺼짐</b> · 시험 모드 판정(⑦) 전에는 열지 않습니다</dd><dt>현재 계획</dt><dd>'+esc(plan.title)+'</dd><dt>CSP</dt><dd>'+esc(s.csp_application)+'</dd><dt>전화 회선</dt><dd>미정 · '+s.phone_line.priority.map(esc).join(' · ')+'</dd><dt>안내·응답</dt><dd>'+esc(s.voice)+'</dd><dt>문자 대체</dt><dd>'+esc(s.sms)+'</dd></dl><h3>확정 순서</h3><ol>'+plan.decision_sequence.map(x=>'<li>'+esc(x.when)+' · '+esc(x.text)+'</li>').join('')+'</ol><h3>확인할 조건 '+plan.conditions.length+'개</h3><ul>'+plan.blockers.map(b=>'<li>'+esc(b)+'</li>').join('')+'</ul><p><a href="/workspace">AI 도우미 작업공간</a>의 연결 설정에서 관리 인증·자세한 근거를 볼 수 있습니다.</p></section>';
}
async function act(fn,ok){
 if(busy)return;busy=true;
 try{await fn();if(ok)toast(ok);openForm=null;await loadList();await load()}
 catch(e){toast(e.message)}finally{busy=false}
}
function go(v){view=v;openForm=null;setUrl();render()}
document.addEventListener('click',e=>{
 const nav=e.target.closest('.mainnav a[data-view]');if(nav){e.preventDefault();go(nav.dataset.view);return}
 const aiNav=e.target.closest('[data-ai-nav]');if(aiNav){e.preventDefault();scope='current';go('dashboard');const el=$('#ai-card');if(el)el.scrollIntoView({block:'start'});return}
 const open=e.target.closest('[data-open]');if(open){e.preventDefault();cid=open.dataset.open;scope='current';act(async()=>{},null);return}
 const hb=e.target.closest('[data-house]');if(hb){if(view!=='dashboard'&&view!=='list')go('dashboard');openPanel(hb.dataset.house);return}
 if(e.target.closest('[data-rp-close]')){closePanel();return}
 const b=e.target.closest('button');if(!b)return;
 if(b.dataset.scope){scope=b.dataset.scope;if(scope==='all'&&view!=='dashboard')view='dashboard';setUrl();render();return}
 if(b.dataset.goto){const k=b.dataset.goto;Object.keys(lf.show).forEach(x=>lf.show[x]=k==='all'||x===k||(k==='ACT'&&['HELP','UNANSWERED'].includes(x)));lf.sort='priority';lf.dir=1;scope='current';go('list');return}
 if(b.dataset.sort){if(lf.sort===b.dataset.sort)lf.dir=-lf.dir;else{lf.sort=b.dataset.sort;lf.dir=1}renderList();return}
 if(b.dataset.side){mapSide=b.dataset.side;renderMap();return}
 if(b.dataset.layer){layers[b.dataset.layer]=!layers[b.dataset.layer];renderMap();return}
 const a=b.dataset.act;
 if(a==='assign'||a==='arrive'){openForm={pid:b.dataset.pid,kind:a,where:b.dataset.where||''};render();return}
 if(a==='close'){openForm=null;render();return}
 if(b.id==='btn-approve'){if(!confirm('대상 '+data.tiles.total+'명 · '+data.campaign.destination+' · 안내문을 확인했습니까? 승인 후 24시간 동안 내용이 고정됩니다.'))return;act(()=>api('/api/campaigns/'+cid+'/approve','POST'),'발신을 승인했습니다. 운영 담당자가 모의 발신을 시작할 수 있습니다.')}
 if(b.id==='btn-dispatch')act(()=>api('/api/campaigns/'+cid+'/dispatch','POST'),'모의 발신을 시작했습니다. 실제 전화는 걸리지 않습니다.');
 if(a==='rescue'){if(!confirm('이 주민을 119 구조 이관(모의)으로 기록합니다. 실제 신고는 하지 않습니다. 계속할까요?'))return;act(()=>api('/api/campaigns/'+cid+'/people/'+b.dataset.pid+'/events','POST',{kind:'rescue_119',event_id:eid(),evidence:'담당자 판단 · 119 구조 이관(모의) · 실제 신고 없음'}),'119 구조 이관(모의)으로 기록했습니다.');return}
 if(b.id==='btn-simtime'){act(async()=>{const r=await api('/api/campaigns/'+cid+'/simulate-time','POST',{});toast('모의 시간 '+r.minutes+'분을 앞당겼습니다 · 자동 인계 '+r.escalated+'건')},null);return}
 if(a==='retry-person'){act(()=>api('/api/campaigns/'+cid+'/people/'+b.dataset.pid+'/retry','POST'),'재확인 전화(모의)를 등록했습니다. 실제 전화는 걸리지 않습니다.');return}
 if(b.id==='btn-try-reset'){if(!confirm('주민 체험 캠페인의 응답·기록을 모두 지우고 처음 상태로 되돌립니다. 계속할까요?'))return;act(()=>api('/api/try/reset','POST'),'주민 체험을 초기화했습니다.');return}
 if(b.id==='btn-retry')act(()=>api('/api/campaigns/'+cid+'/retry','POST'),'미응답 주민 재확인을 등록했습니다.');
 if(b.id==='btn-pause'){const r=prompt('전체 중지 사유를 적어 주세요.','담당자 판단으로 전체 중지');if(!r)return;act(()=>api('/api/campaigns/'+cid+'/pause','POST',{reason:r}),'남은 발신을 중지했습니다.')}
 if(b.dataset.nt==='cancel'){$('#nt-dialog').close();return}
 if(b.id==='new-training'){
  if(session.role!=='operator'){toast('새 훈련은 운영 담당자 역할에서 만듭니다.');return}
  openNewTraining();
 }
});
document.addEventListener('submit',e=>{
 if(e.target.id!=='nt-form')return;e.preventDefault();
 const f=e.target,hz=f.hazard.value,v=HZ[hz],out=f.outage.checked;$('#nt-dialog').close();
 const now=new Date().toLocaleString('ko-KR',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
 act(async()=>{const r=await api('/api/campaigns','POST',{title:v[0]+(hz==='CHECK'?' ':' 대피 ')+'합성 훈련 '+now+(out?' · 통신 두절':''),count:40,hazard:hz,scenario:out?'OUTAGE':'STANDARD',destination:v[1],message:v[2]});cid=r.id;scope='current';view='dashboard'},'새 훈련을 만들었습니다. 승인 책임자의 승인이 필요합니다.');
});
document.addEventListener('change',e=>{
 if(e.target.dataset.bucket){lf.show[e.target.dataset.bucket]=e.target.checked;renderList();return}
 if(e.target.id==='campaign'){cid=e.target.value;scope='current';openForm=null;act(async()=>{},null);return}
 if(e.target.id==='role')act(()=>login(e.target.value),ROLE[e.target.value]+' 역할로 바꿨습니다.');
});
document.addEventListener('submit',e=>{
 const f=e.target.closest('form[data-form]');if(!f)return;e.preventDefault();const pid=openForm.pid;
 if(f.dataset.form==='assign')act(()=>api('/api/campaigns/'+cid+'/people/'+pid+'/events','POST',{kind:'assign',event_id:eid(),helper_id:f.helper.value}),'조력자를 배정했습니다.');
 else{const ev=f.evidence.value.trim();if(ev.length<3){toast('확인 근거를 3자 이상 적어 주세요.');return}act(()=>api('/api/campaigns/'+cid+'/people/'+pid+'/events','POST',{kind:'arrive',event_id:eid(),evidence:ev}),'도착 확인을 저장했습니다.')}
});
window.addEventListener('hashchange',()=>{const v=location.hash.slice(1);if(['dashboard','map','list','settings'].includes(v)&&v!==view)go(v)});
(async()=>{
 const h=location.hash.slice(1);if(['dashboard','map','list','settings'].includes(h))view=h;
 try{try{session=await api('/api/me');$('#role').value=session.role}catch{await login('operator')}
  await loadList();await load();loadSat();
 }catch(e){$('#view').innerHTML='<p class="empty">상황판을 불러오지 못했습니다. '+esc(e.message)+'</p>'}
})();
// ---------------- AI 도우미 카드 (v3.6.0): 초안·추천만, 상태 변경 없음 ----------------
const AI_ICON=P('<path d="M12 3v3M12 18v3M3 12h3M18 12h3"/><rect x="7" y="7" width="10" height="10" rx="2"/><path d="M10 11h.01M14 11h.01M10 14h4"/>');
const INTENT={HELP:'도움 필요',DEPARTED:'대피 시작',UNCLEAR:'모름(재확인 필요)'};
let ai={cid:null,runs:{},model:'로컬 AI',timeout:60,polls:{}};
function aiAllowed(){return session&&['operator','approver','field'].includes(session.role)}
async function loadAI(){
 if(!data||!aiAllowed()){ai={...ai,cid:data?data.campaign.id:null,runs:{}};return}
 try{const d=await api('/api/assistant/'+data.campaign.id+'/latest');ai.cid=data.campaign.id;ai.runs=d.runs;ai.model=d.model;ai.timeout=d.timeout_seconds;
  Object.values(d.runs).forEach(r=>{if(r&&r.status==='RUNNING')pollAI(r.id)})}catch(e){ai.runs={}}
}
function aiMeta(r){
 if(!r)return '<p class="ai-meta">아직 실행하지 않았습니다.</p>';
 if(r.status==='RUNNING')return '<p class="ai-meta running" role="status">⏳ 로컬 AI 작성 중(최대 '+Math.round(ai.timeout)+'초) · 그동안 임시 결과(규칙)를 보여 줍니다</p>';
 const why=r.note?(r.note.startsWith('TIMEOUT')?'AI 시간 초과':r.note.startsWith('VALIDATION')?'AI 결과 검증 불통과 — '+r.note.replace('VALIDATION:',''):r.note.startsWith('CAP')?'하루 사용 한도':r.note.startsWith('NO_CANDIDATES')?'추천할 주민 없음':'AI 오류'):'';
 return '<p class="ai-meta">'+(r.source==='AI'?'<span class="src ai">✦ AI 작성</span>'+(r.duration!=null?' · '+r.duration+'초':''):'<span class="src rule">▣ 규칙 기반</span> '+esc(why))+(r.source==='AI'&&r.note?' · '+esc(r.note.replace('VALIDATION:','')):'')+' · '+fmt(r.finished_at||r.created_at)+'</p>';
}
function aiBody(kind,r){
 if(!r)return '';const x=r.result;
 if(kind==='briefing')return '<ol class="ai-list">'+x.sentences.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ol>';
 if(kind==='draft')return '<h4>전화 안내문 · 초안</h4><p class="draft">'+esc(x.call_script)+'</p>'+(x.slots?'<details class="slots"><summary>칸별 보기(인사·상황·행동 1번·도움 2번·대피 장소)</summary><dl class="kv">'+Object.entries(x.slots).map(([k,v])=>'<dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl></details>':'')+'<h4>문자 대체 · 초안</h4><p class="draft">'+esc(x.sms_text)+'</p><p class="ai-note">자동으로 쓰이지 않습니다. 쓰려면 승인 전 운영 담당자가 안내문을 수정하고 승인 책임자가 승인합니다.</p>';
 if(kind==='priority')return (x.items.length?'<ol class="ai-list prio-list">'+x.items.map(p=>'<li><b>'+esc(p.label)+'</b> <span class="score">점수 '+p.score+'</span><span class="facs">'+p.factors.map(f=>'<span class="fac">'+esc(f.label)+' +'+f.points+'</span>').join('')+'</span><span class="why">'+(p.reason_source==='AI'?'✦ ':'▣ ')+esc(p.reason)+'</span></li>').join('')+'</ol>':'<p>추천할 미응답·도움 요청 주민이 없습니다.</p>')+'<p class="ai-note">추천일 뿐 자동 배정하지 않습니다 · 대상 '+x.candidates+'명 중 상위 '+x.items.length+'명 · 규칙: 도움 요청 100 · 보행 지원 40 · 연결 실패 반복 30 · 공동전화 10 · 경과 시간 30분당 1(최대 20)</p>';
 return '<p class="intent-out">'+(x.method==='로컬 AI'?'✦ AI 분류: ':'▣ 키워드 규칙: ')+'<b>'+esc(INTENT[x.intent])+'</b>'+(x.rule_intent&&x.method==='로컬 AI'?' · 키워드 규칙: '+esc(INTENT[x.rule_intent]):'')+(x.rule_intent&&x.method==='로컬 AI'&&x.rule_intent!==x.intent?' · <b>두 결과가 달라 담당자 확인 필요</b>':'')+'</p><p class="ai-note">입력 '+(x.input_chars||'?')+'자 · 입력 문장은 저장하지 않습니다 · 최종 상태는 숫자 버튼 응답으로 확인합니다.</p>';
}
function renderAICard(){
 const slot=$('#ai-slot');if(!slot)return;
 if(!aiAllowed()){slot.innerHTML='<section class="card ai-card" id="ai-card"><h2>AI 도우미</h2><p class="ai-note">조력자 역할에서는 AI 도우미를 쓰지 않습니다.</p></section>';return}
 const R=ai.cid===data.campaign.id?ai.runs:{};
 const panel=(k,t)=>'<article class="ai-out" data-ai-panel="'+k+'"><h3>'+t+'</h3>'+aiMeta(R[k])+aiBody(k,R[k])+'</article>';
 slot.innerHTML='<section class="card ai-card" id="ai-card" aria-labelledby="ai-title"><div class="ai-head"><span class="round">'+AI_ICON+'</span><div><h2 id="ai-title">AI 도우미</h2><p class="ai-label">AI 초안·추천 — 담당자 확인 필요</p><p class="ai-note">로컬 AI가 이 캠페인의 DB 값만으로 작성합니다. 발신·승인·배정은 하지 않습니다. 실패하거나 '+Math.round(ai.timeout)+'초를 넘기면 규칙 기반 결과를 보여 줍니다.</p></div><a class="ws-link" href="/workspace#'+esc(data.campaign.id)+'">AI 도우미 작업공간 ↗</a></div>'+
  '<div class="ai-actions"><button class="btn outline" data-ai="briefing">✦ AI 상황 브리핑</button><button class="btn outline" data-ai="draft">✦ 안내 문안 초안</button><button class="btn outline" data-ai="priority">✦ 확인 우선순위 추천</button></div>'+
  '<div class="ai-grid">'+panel('briefing','AI 상황 브리핑')+panel('priority','확인 우선순위 추천')+panel('draft','안내 문안 초안')+'</div>'+
  '<details class="ai-intent"'+(R.intent?' open':'')+'><summary>응답 의도 분류 · 시험용 입력</summary><form data-ai-form="intent"><label for="ai-text" class="ai-note">주민 응답 문장(음성 인식 결과라고 가정한 시험 문장)</label><div class="ai-row"><input id="ai-text" name="text" maxlength="200" placeholder="예: 다리를 다쳐서 혼자서는 못 나가요" required><button class="btn outline" type="submit">분류</button></div></form>'+(R.intent?aiMeta(R.intent)+aiBody('intent',R.intent):'')+'</details></section>';
}
async function pollAI(id){
 if(ai.polls[id])return;ai.polls[id]=1;
 for(let n=0;n<Math.ceil((ai.timeout+30)/2);n++){
  await new Promise(r=>setTimeout(r,2000));
  try{const r=await api('/api/assistant/runs/'+id);ai.runs[r.kind]=r;if(view==='dashboard'&&scope==='current')renderAICard();if(r.status==='DONE')break}catch(e){break}
 }
 delete ai.polls[id];
}
async function runAI(kind,body){
 if(!data)return;
 try{const r=await api('/api/assistant/'+data.campaign.id+'/'+kind,'POST',body);ai.cid=data.campaign.id;ai.runs[kind]=r;renderAICard();if(r.status==='RUNNING')pollAI(r.id)}
 catch(e){toast(e.message)}
}
document.addEventListener('click',e=>{const b=e.target.closest('[data-ai]');if(b){e.preventDefault();runAI(b.dataset.ai)}});
document.addEventListener('submit',e=>{const f=e.target.closest('form[data-ai-form]');if(!f)return;e.preventDefault();e.stopImmediatePropagation();runAI('intent',{text:f.text.value.trim()})},true);
