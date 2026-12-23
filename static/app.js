
'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icons={
 grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
 layers:'<path d="m12 3 10 5-10 5L2 8Z"/><path d="m2 12 10 5 10-5M2 16l10 5 10-5"/>',
 shield:'<path d="m12 2 9 4v6c0 5-6 9-9 10-3-1-9-5-9-10V6Z"/><path d="m8 12 3 3 5-6"/>',
 arrow:'<path d="M5 12h14m-5-5 5 5-5 5"/>',
 phone:'<path d="M6 3h4l2 5-3 2c2 3 3 4 5 5l2-3 5 2v4c0 2-3 3-5 2C9 17 5 13 3 7c-1-2 1-4 3-4Z"/>',
 check:'<path d="m5 12 4 4L19 6"/>',
 people:'<circle cx="9" cy="7" r="3"/><path d="M3 21v-4a6 6 0 0 1 12 0v4M16 4a3 3 0 0 1 0 6m3 11v-4a6 6 0 0 0-2-4"/>',
 file:'<path d="M14 2H5v20h14V7Z"/><path d="M14 2v6h5M8 12h8m-8 4h6"/>',
 alert:'<path d="m12 3 10 18H2Z"/><path d="M12 9v5m0 3v1"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',
 download:'<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
 sound:'<path d="m11 4-6 5H2v6h3l6 5ZM15 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14"/>',
 close:'<path d="m6 6 12 12M6 18 18 6"/>'
};
const icon=n=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(icons[n]||icons.check)+'</svg>';
$$('[data-icon]').forEach(e=>e.innerHTML=icon(e.dataset.icon));
const labels={DRAFT:'승인 대기',APPROVED:'승인 완료',RUNNING:'확인콜 진행 중',PAUSED:'일시중지',CANCELLED:'취소됨',COMPLETE:'발신 차수 완료',NOT_STARTED:'시작 전',WAITING:'발신 대기',RESPONDED:'응답 확인',NO_ANSWER:'미응답',FAILED:'연결 실패',UNCONFIRMED:'미확인',DEPARTED:'대피 시작',ARRIVAL_CONFIRMED:'도착 확인',NONE:'해당 없음',REQUESTED:'도움 요청',ASSIGNED:'배정 완료',ACCEPTED:'지원 중',DECLINED:'재배정 필요',COMPLETED:'지원 완료'};
const eventLabels={CAMPAIGN_CREATED:'훈련 캠페인 생성',APPROVED:'담당자 승인',DISPATCHED:'모의 발신 시작',DTMF_1:'1번 · 대피 시작 응답',DTMF_2:'2번 · 도움 요청 응답',NO_ANSWER:'모의 통화 미응답',CALL_FAILED:'모의 통화 연결 실패',IDENTITY_REVIEW:'공동 연락처 확인 대기',ARRIVE:'제3자 도착 확인',ASSIGN:'조력자 배정',ACCEPT:'조력자 인수',DECLINE:'조력자 거절',COMPLETE:'지원 완료 보고',ROUND_COMPLETE:'발신 차수 완료',PAUSED:'발신 일시중지',CANCELLED:'캠페인 취소',RETRY_QUEUED:'재확인 큐 등록',OFFLINE:'현장 종이 기록 접수',RESOLVE:'기록 대조 완료',VERIFY_IDENTITY:'응답 대상 확인',EXPORT:'자료 내려받기',APPROVAL_INVALIDATED:'내용 변경 · 승인 해제',ROSTER_IMPORTED:'합성명단 교체',APPROVAL_BLOCKED:'승인 검증 차단'};
let authGeneration=0;
let session=null, campaigns=[], current=null, view='home', tab='preview', filter='all', search='', mobile='result', selectedPerson=null, pollBusy=false, mutationBusy=false;
const main=$('#main');
function date(s){return s?new Date(s).toLocaleString('ko-KR',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}):'—';}
function tag(s){let color=['RESPONDED','ARRIVAL_CONFIRMED','COMPLETED','APPROVED'].includes(s)?'green':['REQUESTED','ASSIGNED','ACCEPTED','NO_ANSWER','DEPARTED'].includes(s)?'warn':['FAILED','DECLINED','CANCELLED'].includes(s)?'red':s==='RUNNING'?'blue':'';return '<span class="tag '+color+'">'+esc(labels[s]||s)+'</span>';}
function toast(msg){$('#toast').textContent=msg;$('#toast').hidden=false;clearTimeout(window.toastTimer);window.toastTimer=setTimeout(()=>$('#toast').hidden=true,4000);}
async function api(path,method='GET',body){
 const headers={'Content-Type':'application/json'};
 if(session) headers['X-CSRF-Token']=session.csrf;
 if(path==='/api/demo-login')headers['X-Demo-Login']='synthetic';
 let r;
 try {r=await fetch(path,{method,headers,body:body?JSON.stringify(body):undefined});}
 catch(e){throw new Error('서버 연결을 확인해 주세요. 입력한 내용은 그대로 유지됩니다.');}
 if(!r.ok){let j=await r.json().catch(()=>({}));throw new Error(Array.isArray(j.detail)?'입력값을 확인해 주세요. 합성명단 형식 또는 필수 항목이 올바르지 않습니다.':j.detail||'요청을 처리하지 못했습니다.');}
 return r.json();
}
async function login(role){authGeneration++;session=await api('/api/demo-login','POST',{role});$('#role').value=role;$('#connection').hidden=true;}
async function loadHistory(){
 campaigns=await api('/api/campaigns');
 $('#history-count').textContent=campaigns.length;
 $('#history').innerHTML=campaigns.length?campaigns.map(c=>'<button data-action="open" data-id="'+c.id+'" class="'+(current?.campaign.id===c.id?'current':'')+'">'+esc(c.title)+'<small>'+date(c.created_at)+' · '+esc(labels[c.status])+'</small></button>').join(''):'<p class="empty-history">첫 확인콜을 준비해 보세요.</p>';
}
function navigate(v,title){view=v;if(v!=='work')history.replaceState(null,'',location.pathname);$('#page-title').textContent=title;$$('.nav').forEach(n=>n.classList.toggle('active',n.id==='nav-'+v));}
function home(){
 current=null;selectedPerson=null;navigate('home','새 확인콜');history.replaceState(null,'',location.pathname);
 main.innerHTML=`<section class="home"><div class="home-hero"><div class="hero-icon"><img src="/static/mark.svg" alt=""></div><span class="eyebrow">EVERY PERSON, SAFELY ACCOUNTED FOR</span><h1>한 통의 확인에서,<br><em>한 사람의 도착까지.</em></h1><p>주민에게 묻고, 필요한 도움을 연결하고, 도착을 확인하세요.</p></div>
 <form id="create-form"><div class="request-box"><div class="request-label">${icon('phone')} 어떤 확인콜을 준비할까요?</div><textarea id="request" maxlength="200" aria-label="훈련 목표" placeholder="예: 가람마을 주민 40명의 대피 여부를 확인하고, 도움이 필요한 분을 조력자에게 연결해 주세요." required></textarea>
 <div class="request-bottom"><button type="button" class="quiet" data-action="config">${icon('plus')} 훈련 설정</button><span class="hint">합성 주민으로 안전하게 흐름을 체험합니다</span><button class="primary" id="create-button">확인콜 준비 ${icon('arrow')}</button></div></div>
 <div id="config" class="config" hidden><div class="config-grid"><label>훈련 이름<input id="title-input" value="가람마을 산불 대피 훈련" maxlength="80" required></label><label>대상 규모<select id="count-input"><option value="40">합성 주민 40명</option><option value="80">합성 주민 80명</option></select></label><label>훈련 장소<input id="destination-input" value="가람마을 훈련 대피소" maxlength="100" required></label></div><p class="hint">훈련 권역: 훈련 가람마을 · 조력자 20명 · 1인당 총 2회 발신 상한</p></div><p id="create-error" class="form-error" role="alert" hidden></p></form>
 <div class="quick-start"><button class="chip" data-action="example" data-count="40">${icon('people')} 40명 훈련</button><button class="chip" data-action="example" data-count="80">80명 확대 훈련</button><button class="chip" data-action="recent">${icon('clock')} 최근 작업 이어가기</button></div>
 <div class="section-head"><h2>대피 확인, 이렇게 이어집니다</h2><span>주민은 앱 설치 없이 · 담당자는 한 화면에서</span></div><div class="feature-grid">
 <button class="feature-card" type="button" data-action="explain" data-kind="call"><span class="go">↗</span><span class="feature-icon">${icon('phone')}</span><b>01. 주민에게 확인</b><p>안내를 듣고 버튼으로 응답합니다.<br>1번 대피 시작 · 2번 도움 요청</p></button>
 <button class="feature-card" type="button" data-action="explain" data-kind="help"><span class="go">↗</span><span class="feature-icon">${icon('people')}</span><b>02. 필요한 도움 연결</b><p>미응답과 도움 요청을 놓치지 않고<br>등록 조력자에게 인계합니다.</p></button>
 <button class="feature-card" type="button" data-action="explain" data-kind="arrival"><span class="go">↗</span><span class="feature-icon">${icon('shield')}</span><b>03. 도착까지 확인</b><p>현장 담당자가 근거를 남겨 확인합니다.<br>전화 응답과 도착은 따로 기록합니다.</p></button></div>
 <p class="home-note">${icon('shield')} 시연에서는 실제 전화번호를 받지 않습니다. 모든 통화 결과는 모의 응답입니다.</p></section>`;
 $('#create-form').addEventListener('submit',createCampaign);
}
async function createCampaign(e){
 e.preventDefault();if(mutationBusy)return;
 if(session.role!=='operator'){toast('운영 담당자 역할로 전환한 뒤 준비해 주세요.');return;}
 const request=$('#request').value.trim();
 if(request.length<3){$('#create-error').hidden=false;$('#create-error').textContent='훈련 목표를 3자 이상 입력해 주세요.';return;}
 mutationBusy=true;$('#create-button').disabled=true;
 try{
 const destination=$('#destination-input').value.trim();
 const requestedCount=request.match(/(40|80)\s*명/);
 const c=await api('/api/campaigns','POST',{title:$('#title-input').value.trim(),count:requestedCount?Number(requestedCount[1]):Number($('#count-input').value),destination,basis:request,
 message:'[모의 훈련] 가람마을 대피 확인 안내입니다. 기관에서 안내한 '+destination+'로 이동을 시작하셨다면 1번, 도움이 필요하시면 2번을 눌러 주세요. 실제 재난 지시가 아닌 훈련입니다.'});
 await loadHistory();await openCampaign(c.id);toast('합성 명단과 안내문을 준비했습니다. 승인 책임자의 검토가 필요합니다.');
 }catch(err){if($('#create-error')){$('#create-error').hidden=false;$('#create-error').textContent=err.message;}else toast(err.message);}
 finally{mutationBusy=false;if($('#create-button'))$('#create-button').disabled=false;}
}
async function openCampaign(id){
 const data=await api('/api/campaigns/'+id);current=data;tab='preview';filter='all';search='';mobile='result';
 navigate('work','확인콜 운영');history.replaceState(null,'','#'+id);renderWork();await loadHistory();
}
function steps(c){
 return [['대상·안내문 준비',current.counts.total+'명의 합성 명단을 등록했습니다.',true],
 ['담당자 승인',c.approved_by?'문안·장소·명단이 고정되었습니다.':'승인 책임자의 검토를 기다립니다.',!!c.approved_by],
 ['주민 응답 확인',c.status==='COMPLETE'?'발신 차수를 마쳤습니다.':c.status==='RUNNING'?'모의 확인콜을 처리하고 있습니다.':'승인 후 모의 발신을 시작합니다.',c.status==='COMPLETE'],
 ['도움 연결·도착 확인',current.counts.arrived+'/'+current.counts.total+'명 도착 확인 · 현장 근거 기록',current.counts.total>0&&current.counts.arrived===current.counts.total]].map((x,i)=>'<li class="'+(x[2]?'done':'')+'"><span class="step-dot">'+(x[2]?'✓':i+1)+'</span><div><b>'+x[0]+'</b><small>'+esc(x[1])+'</small></div></li>').join('');
}
function renderWork(){
 if(!current)return;
 const c=current.campaign, role=session.role;
 let buttons='';
 if(c.status==='DRAFT')buttons=role==='approver'?'<button class="primary" data-action="approve">'+icon('shield')+' 내용 검토·승인</button>':'<button class="secondary" data-action="switch" data-role="approver">승인 책임자로 전환</button>';
 if(['APPROVED','PAUSED'].includes(c.status)) buttons=role==='operator'?'<button class="primary" data-action="dispatch">'+icon('phone')+(c.status==='PAUSED'?' 모의 발신 재개':' 모의 확인콜 시작')+'</button>':'<button class="secondary" data-action="switch" data-role="operator">운영 담당자로 전환</button>';
 if(c.status==='RUNNING'&&['operator','approver'].includes(role))buttons='<button class="danger" data-action="pause">Ⅱ 발신 일시중지</button>';
 if(c.status==='COMPLETE'&&role==='operator')buttons='<button class="secondary" data-action="retry">'+icon('phone')+' 미응답 재확인 · 총 2회 이내</button>';
 if(c.status==='DRAFT'&&role==='operator')buttons+='<button class="secondary" data-action="edit">안내문 수정</button><button class="secondary" data-action="import">'+icon('file')+' 합성명단 CSV 가져오기</button>';
 if(c.status==='APPROVED'&&role==='operator')buttons+='<button class="secondary" data-action="edit">수정 후 재승인</button>';
 if(!['CANCELLED','DRAFT','COMPLETE'].includes(c.status)&&['operator','approver'].includes(role))buttons+='<button class="quiet" data-action="cancel">캠페인 취소</button>';
 main.innerHTML=`<section class="work"><div class="work-heading"><div><span class="eyebrow">TRAINING WORKSPACE</span><h1>${esc(c.title)}</h1><p>${esc(c.zone)} · ${esc(c.destination)} · ${date(c.created_at)} 생성</p></div><button class="secondary" data-action="home">${icon('plus')} 새 훈련</button></div>
 <div class="mobile-switch"><button data-action="mobile" data-view="progress" class="${mobile==='progress'?'active':''}">요청·진행</button><button data-action="mobile" data-view="result" class="${mobile==='result'?'active':''}">결과 보기</button></div>
 <div class="work-layout" data-mobile="${mobile}"><section class="progress-pane"><div class="pane-heading"><span>${icon('shield')} 확인콜 진행</span>${tag(c.status)}</div><div class="progress-body"><div class="request-summary"><b>이번 훈련의 요청</b>${esc(c.basis)}</div><ol class="steps">${steps(c)}</ol><div class="progress-actions">${buttons}</div></div><details class="script-card"><summary>주민에게 들려줄 안내문</summary><p>${esc(c.message)}</p><button class="secondary" data-action="speak">${icon('sound')} 음성 미리듣기</button><p class="hint">브라우저 음성 미리보기 · 실제 전화 아님</p></details><div class="pane-bottom"><i class="dot"></i> 서버에 진행 상황이 저장됩니다</div></section>
 <section class="results"><div class="result-top"><b>${icon('grid')} 대피 확인 현황</b><small id="updated">서버 동기화 ${date(new Date().toISOString())}</small></div><div class="tabs" role="tablist" aria-label="결과 보기"><button role="tab" aria-selected="${tab==='preview'}" class="${tab==='preview'?'active':''}" data-action="tab" data-tab="preview">미리보기</button><button role="tab" aria-selected="${tab==='files'}" class="${tab==='files'?'active':''}" data-action="tab" data-tab="files">결과 파일</button><button role="tab" aria-selected="${tab==='evidence'}" class="${tab==='evidence'?'active':''}" data-action="tab" data-tab="evidence">근거·검수</button></div><div class="result-body" id="result-body"></div></section></div></section>`;
 renderResult();
}
function renderResult(){
 if(tab==='files'){renderFiles();return;}
 if(tab==='evidence'){renderEvidence();return;}
 const k=current.counts,j=current.jobs, total=Object.values(j).reduce((a,b)=>a+b,0), done=j.DONE||0;
 $('#result-body').innerHTML=`<div class="metrics"><div class="metric"><div class="label">확인 대상 ${icon('people')}</div><div class="value">${k.total}<span>명</span></div><small>합성자료</small></div><div class="metric"><div class="label">전화 응답</div><div class="value">${k.responded}<span>명</span></div><small>응답 ≠ 도착</small></div><div class="metric orange"><div class="label">도움·인계 진행</div><div class="value">${k.help}<span>명</span></div><small>담당자 확인 필요</small></div><div class="metric green"><div class="label">제3자 도착 확인</div><div class="value">${k.arrived}<span>명</span></div><small>현장 근거 기록</small></div></div>
 <div class="call-progress"><span>모의 발신 처리</span><span>${done} / ${total}건</span></div><div class="bar"><progress max="${total||1}" value="${done}" aria-label="모의 발신 처리 진행률"></progress></div>
 <div class="hints">${current.hints.slice(0,3).map(h=>'<div class="advice '+h.level+'">'+icon(h.level==='danger'?'alert':'shield')+'<div><b>'+esc(h.title)+'</b><p>'+esc(h.text)+'</p></div></div>').join('')}</div>
 <div class="table-tools"><h3>${session.role==='helper'?'내게 배정된 주민':'주민별 확인 현황'}</h3><input class="search" id="search" type="search" aria-label="주민 검색" placeholder="주민 이름 검색" value="${esc(search)}"></div>
 <div class="filters">${[['all','전체'],['attention','확인 필요'],['help','도움 요청'],['unanswered','미응답'],['arrived','도착 확인'],['conflict','기록 대조']].map(([v,t])=>'<button class="filter '+(filter===v?'active':'')+'" data-action="filter" data-filter="'+v+'">'+t+'</button>').join('')}</div><div id="people-table"></div><p class="table-caption">연락·대피·지원 상태를 각각 기록합니다. 모든 주민명과 연락처는 합성 식별자입니다.</p>`;
 $('#search').addEventListener('input',e=>{search=e.target.value;renderTable();});
 renderTable();
}
function renderTable(){
 let rows=current.people.filter(p=>(p.label+p.contact_id).includes(search));
 if(filter==='attention')rows=rows.filter(p=>p.evacuation!=='ARRIVAL_CONFIRMED');
 if(filter==='help')rows=rows.filter(p=>['REQUESTED','ASSIGNED','ACCEPTED','DECLINED'].includes(p.support));
 if(filter==='unanswered')rows=rows.filter(p=>['NO_ANSWER','FAILED'].includes(p.contact));
 if(filter==='arrived')rows=rows.filter(p=>p.evacuation==='ARRIVAL_CONFIRMED');
 if(filter==='conflict')rows=rows.filter(p=>p.conflict);
 $('#people-table').innerHTML=rows.length?'<div class="table-wrap"><table><thead><tr><th>대상자</th><th>연락</th><th>대피</th><th>지원</th><th>확인</th></tr></thead><tbody>'+rows.map(p=>'<tr><td>'+esc(p.label)+'<small>'+esc(p.contact_id)+(p.shared?' · 공동':'')+'</small></td><td>'+tag(p.contact)+'</td><td>'+tag(p.evacuation)+'</td><td>'+(p.conflict?'<span class="tag red">기록 대조</span>':tag(p.support))+'</td><td><button data-action="person" data-id="'+p.id+'" aria-label="'+esc(p.label)+' 상세 확인">상세 ↗</button></td></tr>').join('')+'</tbody></table></div>':'<div class="empty">이 조건에 해당하는 주민이 없습니다.</div>';
}
function renderFiles(){
 const cid=current.campaign.id;
 $('#result-body').innerHTML=session.role==='helper'?'<div class="empty">조력자는 배정된 대상자만 확인할 수 있습니다.<br>결과 파일은 운영·승인·현장 담당자가 내려받습니다.</div>':`<div class="download-card"><div><b>주민별 확인 결과</b><p>연락·대피·지원 상태, 확인 시각과 근거</p></div><a class="secondary" href="/api/campaigns/${cid}/export/csv">${icon('download')} CSV</a></div><div class="download-card"><div><b>감사기록 포함 전체 결과</b><p>승인 정보와 모든 상태 변경 이력</p></div><a class="secondary" href="/api/campaigns/${cid}/export/json">${icon('download')} JSON</a></div><div class="download-card"><div><b>현장 종이 확인표</b><p>원시각·확인자·근거·회수·파기 기입란</p></div><a class="secondary" href="/api/campaigns/${cid}/export/paper">${icon('download')} CSV</a></div><div class="download-card"><div><b>세이브링 프로그램 전체</b><p>소스 · 실행 안내 · API 계약 · 검증 결과</p></div><a class="secondary" href="/api/package">ZIP ↓</a></div><div class="notice">내려받는 자료는 현재 서버에 저장된 합성훈련 결과입니다. 시연 처리 결과를 실제 주민 대피 성과로 해석하지 마세요.</div><button class="secondary" data-action="template">합성명단 입력 양식 받기</button>`;
}
async function renderEvidence(){
 const c=current.campaign;
 $('#result-body').innerHTML=`<div class="evidence-block"><h3>승인된 실행 조건</h3><dl class="keyval"><dt>승인 주체</dt><dd>${esc(c.approved_by||'승인 대기')}</dd><dt>승인 시각</dt><dd>${date(c.approved_at)}</dd><dt>승인 만료</dt><dd>${date(c.expires_at)}</dd><dt>대상·정책</dt><dd>합성 주민 ${current.counts.total}명 · 총 2회 이내</dd><dt>승인 식별값</dt><dd><small>${esc(c.snapshot_hash||'승인 후 생성됩니다.')}</small></dd></dl></div><div class="evidence-block"><h3>처리 원칙 점검</h3><p class="hint">✓ 응답으로 도착을 자동 판정하지 않음<br>✓ 승인 변경·만료 시 발신 차단<br>✓ 공동전화 응답 대상 확인<br>✓ 중복 이벤트 방지·변경 이력 보존</p></div><div class="evidence-block"><h3>실행 이력</h3><div id="event-list" class="events">불러오는 중…</div></div>`;
 if(session.role==='helper'){$('#event-list').textContent='전체 실행 이력은 운영·승인·현장 담당자에게만 표시됩니다.';return;}
 try{const ev=await api('/api/campaigns/'+c.id+'/events');if($('#event-list'))$('#event-list').innerHTML=eventHtml(ev);}
 catch(err){toast(err.message);}
}
function eventHtml(ev){return ev.length?ev.map(e=>'<div class="event"><b>'+esc(eventLabels[e.kind]||e.kind)+'</b><small>'+date(e.received_at)+' · '+esc(e.actor)+'</small><p>'+esc(e.detail)+'</p></div>').join(''):'<p class="hint">아직 기록이 없습니다.</p>';}
function showDialog(title,subtitle,body){
 $('#detail-content').innerHTML='<div class="dialog-head"><div><h2>'+esc(title)+'</h2><p>'+esc(subtitle)+'</p></div><button data-action="close" aria-label="닫기">'+icon('close')+'</button></div><div class="dialog-body">'+body+'</div>';
 if(!$('#detail').open)$('#detail').showModal();
}
async function personDetail(id){
 const cid=current.campaign.id;
 const [d,helpers]=await Promise.all([api('/api/campaigns/'+cid+'/people/'+id),api('/api/helpers')]);selectedPerson=d.person;
 const p=d.person,r=session.role;
 let actions='';
 if(p.conflict){actions=r==='field'?'<p class="notice">종이 기록과 온라인 기록을 대조해야 합니다. 조정 근거를 남겨 보류를 해제한 뒤 필요한 상태를 별도로 입력해 주세요.</p><button class="primary" data-action="event" data-kind="resolve">기록 대조 완료·보류 해제</button>':'<p class="notice">현장 확인자가 기록 대조를 마치기 전에는 상태를 변경할 수 없습니다.</p>';}
 else{
 if(['operator','field'].includes(r)){
 actions+=`<h3>모의 응답 기록</h3><p class="hint">전화 응답을 시연하는 버튼입니다. 실제 발신이 발생하지 않습니다.</p>${p.shared?'<label class="check-label"><input type="checkbox" id="identity" '+(p.identity_verified?'checked':'')+'> 공동 연락처의 응답 대상자가 이 주민임을 확인했습니다</label>':''}<div class="row"><button class="secondary" data-action="event" data-kind="departed">1번 · 대피 시작</button><button class="secondary" data-action="event" data-kind="help">2번 · 도움 요청</button></div>
 <label>등록 조력자<select id="helper-select">${helpers.filter(h=>h.zone===p.zone).map(h=>'<option value="'+h.id+'" '+(h.load>=h.capacity?'disabled':'')+'>'+esc(h.label)+' · '+h.load+'/'+h.capacity+'명 담당</option>').join('')}</select></label><button class="secondary" data-action="event" data-kind="assign">${icon('people')} 조력자 배정</button>`;
 }
 if(r==='field')actions+='<div class="row"><button class="primary" data-action="event" data-kind="arrive">'+icon('check')+' 현장 도착 확인</button><button class="secondary" data-action="offline">종이 기록 등록</button></div>';
 if(r==='helper')actions+='<div class="row"><button class="primary" data-action="event" data-kind="accept">배정 수락</button><button class="secondary" data-action="event" data-kind="decline">배정 거절</button><button class="secondary" data-action="event" data-kind="complete">지원 완료 보고</button></div><p class="hint">지원 완료 보고는 도착 확인과 별개입니다. 도착은 현장 확인자가 확인합니다.</p>';
 if(r==='approver')actions='<p class="notice">승인 책임자는 조회·승인·중지 권한을 갖습니다. 현장 상태는 담당 역할로 전환해 입력하세요.</p>';
 }
 const conflicts=d.conflicts.map(x=>{let b=JSON.parse(x.payload);return '<div class="event"><b>종이 기록 '+(x.resolved_at?'대조 완료':'대조 대기')+'</b><p>원시각 '+date(b.occurred_at)+' · 기록 버전 '+b.expected_version+'</p><p>'+esc(b.evidence)+'</p>'+(x.resolution?'<p>조정: '+esc(x.resolution)+'</p>':'')+'</div>';}).join('');
 showDialog(p.label,p.contact_id+' · '+p.zone+' · '+(p.need||'추가 지원 정보 없음'),`<div class="axes"><div class="axis"><small>연락</small>${tag(p.contact)}</div><div class="axis"><small>대피</small>${tag(p.evacuation)}</div><div class="axis"><small>지원</small>${tag(p.support)}</div></div><label>확인 근거·처리 사유<textarea id="event-evidence" placeholder="예: 훈련 대피소에서 대상자 직접 확인. 확인자: 현장 담당자." maxlength="300"></textarea></label>${actions}<p id="dialog-error" class="inline-error" role="alert" hidden></p>${conflicts?'<details open><summary>종이 기록 대조</summary>'+conflicts+'</details>':''}<details><summary>이 주민의 변경 이력 · ${d.events.length}건</summary><div class="events">${eventHtml(d.events)}</div></details>`);
}
async function doEvent(kind,extra={}){
 const pid=selectedPerson.id;
 const body={kind,event_id:'ui-'+Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join(''),evidence:$('#event-evidence')?.value.trim()||'',helper_id:$('#helper-select')?.value||null,identity_confirmed:$('#identity')?.checked||false,...extra};
 await api('/api/campaigns/'+current.campaign.id+'/people/'+pid+'/events','POST',body);
 current=await api('/api/campaigns/'+current.campaign.id);renderWork();await personDetail(pid);toast('처리 내용과 근거가 저장되었습니다.');
}
function approveDialog(){
 const c=current.campaign;
 showDialog('발신 전 최종 검토','승인 책임자 · 승인 후 내용 고정',`<dl class="keyval"><dt>훈련명</dt><dd>${esc(c.title)}</dd><dt>대상</dt><dd>합성 주민 ${current.counts.total}명</dd><dt>권역</dt><dd>${esc(c.zone)}</dd><dt>장소</dt><dd>${esc(c.destination)}</dd><dt>발신 정책</dt><dd>총 2회 이내 · 24시간 승인</dd></dl><div class="request-summary"><b>전화 안내문</b>${esc(c.message)}</div><label class="check-label"><input type="checkbox" id="approval-check">위 대상·장소·안내문을 합성훈련 조건으로 확인했습니다.</label><button class="primary" data-action="approve-confirm">검토 완료·승인</button><p id="dialog-error" class="inline-error" hidden></p>`);
}
function editDialog(){
 const c=current.campaign;
 showDialog('훈련 내용 수정','수정하면 기존 승인이 해제됩니다.',`<label>훈련 이름<input id="edit-title" value="${esc(c.title)}" maxlength="80"></label><label>대피 장소<input id="edit-destination" value="${esc(c.destination)}" maxlength="100"></label><label>주민 안내문<textarea id="edit-message" maxlength="1200">${esc(c.message)}</textarea></label><button class="primary" data-action="edit-save">저장·재승인 요청</button><p id="dialog-error" class="inline-error" hidden></p>`);
}
async function sources(){
 navigate('sources','데이터 자료실');
 const items=await api('/api/sources');
 main.innerHTML=`<section class="page-content"><span class="eyebrow">SOURCE LIBRARY</span><h1>근거가 보이는 데이터.</h1><p>수집된 원본을 바탕으로 범위와 한계를 함께 확인합니다.</p><div class="source-grid">${items.map(s=>'<article class="source-card"><span class="tag">'+esc(s.id)+' · 저장된 공개 샘플</span><h2>'+esc(s.title)+'</h2><div class="source-number">'+s.rows+'<small>개 기록</small></div><p>'+esc(s.use)+'</p><dl class="keyval"><dt>자료 기준</dt><dd>'+esc(s.period)+'</dd><dt>수집 일자</dt><dd>'+esc(s.collected)+'</dd><dt>검증 결과</dt><dd>'+esc(s.quality)+'</dd></dl><span class="tag warn">'+esc(s.limit)+'</span></article>').join('')}</div><div class="notice">이 자료는 2026년 10월 8일 저장한 공개 샘플입니다. 실시간 재난 상황·현재 대피소 개방 여부·안전한 이동 경로를 판단하는 데 사용하지 않습니다.</div><div class="evidence-block"><h3>훈련 주민 데이터는 별도로 생성합니다</h3><p class="hint">40명 또는 80명의 합성 주민과 조력자 20명을 생성합니다. 연락처는 SIM-0001 형식의 식별자로만 저장되며, 실제 전화번호를 입력하는 기능은 제공하지 않습니다.</p><div class="row"><button class="secondary" data-action="template">합성명단 CSV 양식 받기</button><button class="primary" data-action="home">새 훈련 준비</button></div></div></section>`;
}
async function readiness(){
 navigate('readiness','운영 점검');
 const d=await api('/api/readiness'),r=d.release;
 main.innerHTML=`<section class="page-content"><span class="eyebrow">READINESS & CONTROL</span><h1>지금 가능한 일, 확인할 일.</h1><p>현재 서버 실행 상태와 검증 결과를 구분해서 보여드립니다.</p><div class="check-grid"><div class="check-card"><span class="tag green">합성훈련 실행</span><h3>대피 확인 흐름 연결</h3><p>명단 → 승인 → 모의 전화 → 도움 인계 → 제3자 도착 확인 → 결과 내보내기</p></div><div class="check-card"><span class="tag ${d.worker.error?'red':'green'}">${d.worker.error?'확인 필요':'모의 발신 처리기'}</span><h3>모의 발신 처리</h3><p>마지막 처리 확인: ${date(d.worker.last_tick)}<br>DB에 저장된 작업을 읽고 처리합니다. 실제 전화는 발신하지 않습니다.</p></div><div class="check-card"><span class="tag">릴리스 검증</span><h3>${esc(r.status||'검증 진행 중')}</h3><p>${esc(r.summary||'검증 결과를 저장하면 여기에 표시됩니다.')}</p></div><div class="check-card"><span class="tag warn">외부 연동 대기</span><h3>실제 운영 전 확인</h3><p>전화사업자·기관 협력·실주민 개인정보·보안·현장 훈련 승인은 아직 확보되지 않았습니다.</p></div></div><div class="evidence-block section-head"><div><h3>점검 도우미의 역할</h3><p class="hint">미응답·도움 요청·공동전화·기록 충돌을 규칙에 따라 집계합니다.<br>${esc(d.manager)}</p></div></div><div class="notice">시연 역할 전환은 훈련을 위한 기능입니다. 실제 운영용 신원 인증·MFA와 통신사 계약 검증을 대체하지 않습니다.</div><button class="primary" data-action="home">훈련 작업공간으로</button></section>`;
}
function template(){
 const txt='대상자,연락처식별자,권역,지원정보\n훈련주민 001,SIM-0001,훈련 가람마을,보행 지원\n훈련주민 002,SIM-0002,훈련 가람마을,\n';
 const url=URL.createObjectURL(new Blob(['\ufeff'+txt],{type:'text/csv;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;a.download='synthetic-roster.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function csvRows(text){
 let rows=[],row=[],cell='',quoted=false;
 for(let i=0;i<text.length;i++){const c=text[i];
 if(c==='"'){if(quoted&&text[i+1]==='"'){cell+='"';i++;}else quoted=!quoted;}
 else if(c===','&&!quoted){row.push(cell);cell='';}
 else if(c==='\n'&&!quoted){row.push(cell.replace(/\r$/,''));rows.push(row);row=[];cell='';}
 else cell+=c;
 }
 if(quoted)throw new Error('CSV 따옴표가 닫히지 않았습니다.');
 if(cell||row.length){row.push(cell.replace(/\r$/,''));rows.push(row);}
 return rows.filter(r=>r.some(x=>x.trim()));
}
async function importFile(file){
 if(!file)return;
 if(file.size>100000)throw new Error('합성명단 파일은 100KB 이내로 선택해 주세요.');
 const rows=csvRows((await file.text()).replace(/^\ufeff/,''));
 if(rows.shift()?.join(',')!=='대상자,연락처식별자,권역,지원정보')throw new Error('입력 양식의 머리글을 그대로 사용해 주세요.');
 const data=rows.map(r=>({label:r[0]?.trim(),contact_id:r[1]?.trim(),zone:r[2]?.trim(),need:r[3]?.trim()||''}));
 if(data.some(r=>!/^훈련주민 [0-9]{3}$/.test(r.label)||!/^SIM-[0-9]{4}$/.test(r.contact_id)))throw new Error('실제 개인정보는 업로드할 수 없습니다. 훈련주민 001 / SIM-0001 형식을 사용해 주세요.');
 await api('/api/campaigns/'+current.campaign.id+'/roster','POST',{rows:data});
 $('#detail').close();await refresh();toast(data.length+'명의 합성명단으로 교체했습니다.');
}
async function refresh(){
 if(current){current=await api('/api/campaigns/'+current.campaign.id);if(view==='work')renderWork();}
 await loadHistory();
}
document.addEventListener('click',async e=>{
 const btn=e.target.closest('[data-action]');if(!btn)return;
 const a=btn.dataset.action;
 if(mutationBusy)return;
 const cid=current?.campaign.id;
 try{
 if(a==='home'){home();return;}
 if(a==='config'){$('#config').hidden=!$('#config').hidden;return;}
 if(a==='example'){$('#request').value='가람마을 주민 '+btn.dataset.count+'명의 대피 응답을 확인하고, 도움이 필요한 분을 조력자에게 연결해 주세요.';$('#count-input').value=btn.dataset.count;$('#request').focus();return;}
 if(a==='recent'){if(campaigns.length)await openCampaign(campaigns[0].id);else toast('아직 확인콜 이력이 없습니다. 첫 훈련을 준비해 주세요.');return;}
 if(a==='open'){await openCampaign(btn.dataset.id);return;}
 if(a==='sources'){await sources();return;}
 if(a==='readiness'){await readiness();return;}
 if(a==='close'){$('#detail').close();return;}
 if(a==='tab'){tab=btn.dataset.tab;renderWork();return;}
 if(a==='filter'){filter=btn.dataset.filter;renderResult();return;}
 if(a==='person'){await personDetail(btn.dataset.id);return;}
 if(a==='mobile'){mobile=btn.dataset.view;renderWork();return;}
 if(a==='switch'){await login(btn.dataset.role);await refresh();toast('시연 역할을 전환했습니다.');return;}
 if(a==='approve'){approveDialog();return;}
 if(a==='edit'){editDialog();return;}
 if(a==='template'){template();return;}
 if(a==='explain'){const t={call:['주민 응답 확인','승인된 문안으로 모의 확인콜을 시작합니다. 1번은 대피 시작, 2번은 도움 요청입니다. 미응답은 재확인 대상으로 남습니다.'],help:['도움 연결','등록 조력자의 권역과 담당 인원을 확인해 배정합니다. 조력자는 자신에게 배정된 주민만 열람하고 수락·거절·완료를 보고합니다.'],arrival:['제3자 도착 확인','현장 확인자가 대상자를 확인한 방법과 근거를 남깁니다. 주민의 전화 응답이나 조력자의 지원 완료만으로 도착을 자동 처리하지 않습니다.']}[btn.dataset.kind];showDialog(t[0],'세이브링 이용 흐름','<p>'+esc(t[1])+'</p><div class="row"><button class="primary" data-action="close">확인</button></div>');return;}
 if(a==='speak'){
 if(!('speechSynthesis' in window))throw new Error('이 브라우저는 음성 미리듣기를 지원하지 않습니다.');
 speechSynthesis.cancel();const speech=new SpeechSynthesisUtterance(current.campaign.message);speech.lang='ko-KR';speech.rate=.9;speech.onerror=()=>toast('사용 가능한 한국어 음성을 확인해 주세요. 안내문은 화면에서 확인할 수 있습니다.');speechSynthesis.speak(speech);toast('브라우저 음성 미리보기를 재생합니다.');return;
 }
 if(a==='pause'||a==='cancel'){showDialog(a==='pause'?'발신 일시중지':'캠페인 취소','미처리 작업은 더 이상 실행하지 않습니다.','<label>처리 사유<textarea id="stop-reason" maxlength="200" placeholder="중지 또는 취소 사유를 입력해 주세요."></textarea></label><button class="danger" data-action="'+a+'-confirm">확인·'+(a==='pause'?'일시중지':'취소')+'</button><p id="dialog-error" class="inline-error" hidden></p>');return;}
 if(a==='offline'){showDialog('현장 종이 기록 등록',selectedPerson.label+' · 현재 버전 '+selectedPerson.version,'<p class="hint">원기록을 보존하고 온라인 기록과 대조합니다. 등록만으로 도착 완료되지 않습니다.</p><label>종이 기록 당시 버전<input id="paper-version" type="number" min="0" value="'+selectedPerson.version+'"></label><label>기록 원시각<input id="paper-time" type="datetime-local"></label><label>종이 기록 근거<textarea id="event-evidence" maxlength="300"></textarea></label><button class="primary" data-action="offline-save">등록·대조 요청</button><p id="dialog-error" class="inline-error" hidden></p>');return;}
 if(a==='import'){showDialog('합성명단 가져오기','초안의 기존 명단을 교체합니다.','<p class="hint">입력 양식의 열을 유지하고 훈련주민 001, SIM-0001 형식으로 작성하세요. 최대 80명이며 실제 전화번호는 허용되지 않습니다.</p><div class="row"><button class="secondary" data-action="template">양식 받기</button><label class="secondary roster-label">CSV 파일 선택<input id="roster-file" type="file" accept=".csv" hidden></label></div><p id="dialog-error" class="inline-error" hidden></p>');$('#roster-file').onchange=async ev=>{try{await importFile(ev.target.files[0]);}catch(err){$('#dialog-error').hidden=false;$('#dialog-error').textContent=err.message;}};return;}
 mutationBusy=true;btn.disabled=true;
 if(a==='approve-confirm'){if(!$('#approval-check').checked)throw new Error('대상·장소·안내문 확인란에 체크해 주세요.');await api('/api/campaigns/'+cid+'/approve','POST');$('#detail').close();await refresh();toast('승인되었습니다. 운영 담당자가 모의 확인콜을 시작할 수 있습니다.');}
 else if(['dispatch','retry'].includes(a)){let r=await api('/api/campaigns/'+cid+'/'+a,'POST');await refresh();toast(a==='retry'?(r.queued+'명의 재확인을 예약했습니다. 총 2회 상한이 적용됩니다.'):'모의 확인콜을 시작했습니다. 실제 전화는 발신하지 않습니다.');}
 else if(['pause-confirm','cancel-confirm'].includes(a)){await api('/api/campaigns/'+cid+'/'+a.split('-')[0],'POST',{reason:$('#stop-reason').value.trim()});$('#detail').close();await refresh();toast('처리되었습니다. 변경 이력에 저장했습니다.');}
 else if(a==='edit-save'){const c=current.campaign;await api('/api/campaigns/'+cid,'PUT',{title:$('#edit-title').value.trim(),zone:c.zone,destination:$('#edit-destination').value.trim(),message:$('#edit-message').value.trim(),basis:c.basis,count:40});$('#detail').close();await refresh();toast('수정했습니다. 다시 승인해야 발신할 수 있습니다.');}
 else if(a==='event')await doEvent(btn.dataset.kind);
 else if(a==='offline-save'){if(!$('#paper-time').value)throw new Error('기록 원시각을 입력해 주세요.');await doEvent('offline',{expected_version:Number($('#paper-version').value),occurred_at:new Date($('#paper-time').value).toISOString()});}
 }catch(err){
 if($('#detail').open&&$('#dialog-error')){$('#dialog-error').hidden=false;$('#dialog-error').textContent=err.message;}else toast(err.message);
 }finally{mutationBusy=false;if(btn.isConnected)btn.disabled=false;}
});
$('#role').addEventListener('change',async e=>{
 try{await login(e.target.value);$('#detail').close();if(view==='work')await refresh();else if(view==='readiness')await readiness();toast('시연 역할: '+e.target.selectedOptions[0].text);}catch(err){toast(err.message);}
});
$('#detail').addEventListener('click',e=>{if(e.target===$('#detail'))$('#detail').close();});
async function poll(){
 if(pollBusy||mutationBusy||document.hidden||$('#detail').open)return;
 pollBusy=true;const authAtStart=authGeneration;
 try{
 if(view==='work'&&current){const prev=current, d=await api('/api/campaigns/'+current.campaign.id);if(authAtStart!==authGeneration)return;current=d;
 if(prev.campaign.status!==d.campaign.status||JSON.stringify(prev.counts)!==JSON.stringify(d.counts)||JSON.stringify(prev.jobs)!==JSON.stringify(d.jobs)){
 const focused=document.activeElement?.id==='search';if(!focused)renderWork();await loadHistory();
 }}
 $('#connection').hidden=true;
 }catch(err){if(authAtStart!==authGeneration)return;$('#connection').textContent=err.message;$('#connection').hidden=false;}
 finally{pollBusy=false;}
}
(async()=>{
 main.innerHTML='<div class="loading"><div class="spin"></div>훈련 작업공간을 연결하고 있습니다.</div>';
 try{try{session=await api('/api/me');$('#role').value=session.role;}catch{await login('operator');}
 await loadHistory();const id=location.hash.slice(1);
 if(id&&campaigns.some(c=>c.id===id))await openCampaign(id);else home();
 setInterval(poll,2000);
 }catch(err){main.innerHTML='<div class="loading">'+esc(err.message)+'<br><button class="secondary" id="reload">다시 연결</button></div>';$('#reload').onclick=()=>location.reload();}
})();

window.addEventListener('hashchange',async()=>{const id=location.hash.slice(1);try{if(id&&campaigns.some(c=>c.id===id))await openCampaign(id);else home();}catch(err){toast(err.message);}});
