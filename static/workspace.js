'use strict';
let wsLiveCsrf='',wsAttach=[],wsMode='LIVE',wsDraft='',wsReady=null,wsSeq=0,wsBusy=false,wsCallKey='';
const wsLabels={WAITING_SUPPORTED_PROVIDER:'NHN 승인·전화 회선 대기',QUEUED:'분석 대기',RUNNING:'분석 중',COMPLETE:'분석 완료',FAILED:'처리 실패',WAITING_CONFIGURATION:'전화 연결 대기',READY:'전화 준비 완료',UNCONFIRMED:'응답 미확인',DEPARTED:'대피 시작 응답',HELP_REQUESTED:'도움 요청',REVIEW_REQUIRED:'응답 대조 필요',UNKNOWN:'사업자 확인 필요',completed:'통화 종료',canceled:'중지됨',ringing:'전화 연결 중','in-progress':'통화 중','no-answer':'미응답',busy:'통화 중',REJECTED:'사업자 요청 거절',BLOCKED:'발신 보류',queued:'발신 대기',DISPATCHING:'발신 요청 중',initiated:'발신 시작'};
const wsDate=s=>s?new Date(s).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}):'—';
async function api(path,method='GET',body){
 const headers={'Content-Type':'application/json','X-CSRF-Token':session?.csrf||'','X-Live-CSRF':wsLiveCsrf};
 if(path==='/api/demo-login')headers['X-Demo-Login']='synthetic';
 if(path==='/api/live/login')headers['X-Live-Login']='owner';
 const r=await fetch(path,{method,headers,body:body?JSON.stringify(body):undefined});
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'입력 내용과 연결 상태를 확인해 주세요.');
 return d;
}
function wsAgentCards(){return '<div class="agent-grid"><article class="agent-card"><span class="tag">본인 번호 시험</span><h3>세이브링 에이전트</h3><p>요청을 분석하고 시험 전화와 응답 결과를 같은 작업에 모읍니다.</p><div class="agent-bottom"><button class="secondary" data-w="sample-live">새 작업 시작 ↗</button><span class="tag">실제 AI 연결</span></div></article><article class="agent-card"><span class="tag">합성자료</span><h3>훈련 현황 점검 에이전트</h3><p>훈련 명단의 미응답·도움 요청·도착 확인을 점검합니다.</p><div class="agent-bottom"><button class="secondary" data-w="sample-training">훈련 준비 ↗</button><button data-action="recent">최근 결과</button></div></article></div>';}
function navigate(v,title){
 view=v;$('#page-title').textContent=title;
 $$('.sidebar nav button').forEach(e=>e.classList.toggle('current',e.id==='nav-'+v));
}
async function loadHistory(){
 campaigns=await api('/api/workspaces');
 $('#history-count').textContent=campaigns.length||'';
 $('#history').innerHTML=campaigns.length?campaigns.map(c=>'<button data-action="open" data-id="'+c.id+'" class="'+(current?.campaign.id===c.id?'current':'')+'" title="'+esc(c.title)+'">'+esc(c.title)+'<small>'+wsDate(c.created_at)+' · '+(c.mode==='LIVE'?'본인 번호 시험':'합성 훈련')+'</small></button>').join(''):'<p class="recent-empty">첫 작업을 시작해 보세요.</p>';
}
function home(){
 wsSeq++;current=null;selectedPerson=null;navigate('home','새 작업');history.replaceState(null,'',location.pathname);
 main.innerHTML='<section class="entry"><div class="entry-title"><span class="kicker">새 작업</span><h1>어떤 확인을 맡길까요?</h1><p>요청을 분석하고, 전화와 후속 확인까지 한곳에서.</p></div><form id="inputForm" class="input-card"><div class="input-label"><label for="request">요청 내용</label><select id="ws-mode" aria-label="작업 구분"><option value="LIVE">본인 번호 전화 시험</option><option value="TRAINING">합성 주민 훈련</option></select></div><textarea id="request" aria-label="요청 내용" maxlength="3000" rows="4" placeholder="예: 본인 번호로 AI 전화 연결을 시험하고, 도움 요청 응답이 기록되는지 확인해 줘." required>'+esc(wsDraft)+'</textarea><div id="attached" class="attached"></div><div class="input-actions"><button type="button" id="attachButton" class="attach">＋ <span>파일 추가</span></button><input id="files" type="file" accept=".txt,.md,.csv" multiple hidden><span class="attachment-hint">선택 · 짧은 업무 메모</span><button class="primary" id="submitInput">분석 시작 ↗</button></div></form><p id="create-error" class="form-error" role="alert" hidden></p><div class="quick-start"><button data-w="sample-live">본인 번호 연결 시험 ↗</button><button data-w="sample-training">40명 합성 훈련 <small>예시</small></button><button data-action="recent">최근 작업 이어가기</button></div><div class="section-head library-head"><h2>내 에이전트</h2><span>2개</span></div>'+wsAgentCards()+'</section>';
 $('#ws-mode').value=wsMode;$('#ws-mode').onchange=e=>wsMode=e.target.value;
 $('#request').oninput=e=>wsDraft=e.target.value;
 $('#attachButton').onclick=()=>$('#files').click();
 $('#files').onchange=async e=>{
  try{
   const selected=[...e.target.files];
   if(wsAttach.length+selected.length>3)throw Error('파일은 최대 3개까지 첨부할 수 있습니다.');
   const additions=[];
   for(const f of selected){
    if(!/\.(txt|md|csv)$/i.test(f.name)||f.size>50000)throw Error('TXT·MD·CSV 파일을 각 50KB 이내로 첨부해 주세요.');
    const text=await f.text();if(text.length>6000)throw Error('파일당 6,000자 이내로 줄여 주세요.');
    additions.push({name:f.name,text});
   }
   wsAttach.push(...additions);wsRenderAttachments();
  }catch(err){toast(err.message)}finally{e.target.value=''}
 };
 $('#inputForm').onsubmit=createCampaign;wsRenderAttachments();
}
function wsRenderAttachments(){if($('#attached'))$('#attached').innerHTML=wsAttach.map((a,n)=>'<span class="attachment-chip">'+esc(a.name)+' <button type="button" data-w="remove-file" data-n="'+n+'" aria-label="'+esc(a.name)+' 삭제">×</button></span>').join('');}
async function createCampaign(e){
 e.preventDefault();if(wsBusy)return;
 wsDraft=$('#request').value.trim();wsMode=$('#ws-mode').value;
 if(wsDraft.length<3){toast('요청 내용을 3자 이상 입력해 주세요.');return;}
 if(session.role!=='operator'){toast('연결 설정에서 훈련 역할을 운영 담당자로 변경해 주세요.');return;}
 wsBusy=true;$('#submitInput').disabled=true;
 try{
  const d=await api('/api/workspaces','POST',{request:wsDraft,mode:wsMode,attachments:wsAttach,count:/80\s*명/.test(wsDraft)?80:40});
  wsAttach=[];wsDraft='';await openCampaign(d.id);
  if(d.analysis_error)toast(d.analysis_error);
 }catch(err){if($('#create-error')){$('#create-error').hidden=false;$('#create-error').textContent=err.message}else toast(err.message)}
 finally{wsBusy=false;if($('#submitInput'))$('#submitInput').disabled=false}
}
async function openCampaign(id){
 const seq=++wsSeq,auth=authGeneration;const d=await api('/api/workspaces/'+id);
 if(seq!==wsSeq||auth!==authGeneration)return;
 current=d;wsReady=d.integration;tab='preview';filter='all';search='';mobile='progress';wsCallKey='';
 navigate('work','작업 결과');history.replaceState(null,'','#'+id);renderWork();await loadHistory();
}
function wsJob(){return current?.analysis?.[0]||null}
function wsReport(){try{return JSON.parse(wsJob()?.result_json||'{}')}catch{return {}}}
function wsProgress(){
 const a=wsJob(),real=current.task.mode==='LIVE',calls=current.calls||[];
 const active=calls.some(c=>['queued','initiated','ringing','in-progress','DISPATCHING','QUEUED'].includes(c.status));
 const ended=calls.some(c=>['completed','canceled','busy','no-answer','failed','REJECTED'].includes(c.status));
 return ['요청 접수','AI 분석',real?'전화 시험':'훈련 실행','결과 확인'].map((s,n)=>'<li class="'+(n===0||n===1&&a?.status==='COMPLETE'||n===2&&(real?ended:current.campaign.status==='COMPLETE')?'done':(n===1&&a?.status!=='COMPLETE'||n===2&&active?'current':''))+'"><span>'+s+'</span></li>').join('');
}
function wsActions(){
 const a=wsJob(),real=current.task.mode==='LIVE',c=current.campaign;
 if(real){
  const ready=current.integration.phone_state==='READY',done=a?.status==='COMPLETE',locked=current.calls_locked;
  const msg=!done?'요청 분석이 끝나면 시험 안내를 확인할 수 있습니다.':!ready?'NHN Cloud 기반 · 전화 회선 미정(1순위 기관 전화망 ARS·SIP) · CSP 승인과 회선 확정, 시험 모드 판정 후 이 작업에서 전화 시험을 이어갑니다.':locked?'실통화 관리 인증 후 본인 번호로 시험할 수 있습니다.':'시험 안내를 확인하고 본인 번호로 전화를 시작하세요.';
  return '<h3>다음 작업 · 전화 시험</h3><p>'+msg+'</p><button class="primary" data-w="call-review" '+(!done||!ready||locked?'disabled':'')+'>본인 번호로 전화 시험</button><button class="secondary" data-w="settings">연결 설정</button><p class="hint">수신번호 '+esc(current.integration.test_recipient)+' · 지원 통신 환경 확정 전에는 발신하지 않습니다.</p><details class="audit"><summary>시험 안내문</summary><p>AI 전화 연결 시험임을 안내합니다. 1번은 대피 시작, 2번은 도움 요청을 기록하며, 말로 답하면 AI 분류 후 버튼으로 재확인합니다.</p></details>';
 }
 let buttons='';
 if(c.status==='DRAFT')buttons=session.role==='approver'?'<button class="primary" data-action="approve">내용 검토·승인</button>':'<button class="secondary" data-action="switch" data-role="approver">승인 책임자로 전환</button>';
 if(['APPROVED','PAUSED'].includes(c.status))buttons=session.role==='operator'?'<button class="primary" data-action="dispatch">'+(c.status==='PAUSED'?'모의 발신 재개':'모의 확인콜 시작')+'</button>':'<button class="secondary" data-action="switch" data-role="operator">운영 담당자로 전환</button>';
 if(c.status==='RUNNING')buttons='<button class="danger" data-action="pause">발신 일시중지</button>';
 if(c.status==='COMPLETE'&&session.role==='operator')buttons='<button class="secondary" data-action="retry">미응답 재확인</button>';
 if(c.status==='DRAFT'&&session.role==='operator')buttons+='<button class="secondary" data-action="import">합성명단 가져오기</button><button class="secondary" data-action="edit">안내문 수정</button>';
 return '<h3>다음 작업 · 합성 훈련</h3><p>'+esc(labels[c.status])+' · 합성 주민 '+current.counts.total+'명</p>'+buttons+'<p class="hint">훈련 결과와 실제 전화 기록은 구분됩니다.</p>';
}
function renderWork(){
 if(!current)return;
 const c=current.campaign,a=wsJob(),r=wsReport(),real=current.task.mode==='LIVE';
 const leftScroll=$('.conversation-scroll')?.scrollTop||0,rightScroll=$('.preview-pane')?.scrollTop||0;
 const status=a?.status==='COMPLETE'?(real?(current.integration.phone_state==='READY'?'AI 분석 완료 · 전화 준비':'AI 분석 완료 · NHN 승인·전화 회선 대기'):'AI 분석 완료 · '+(labels[c.status]||c.status)):(wsLabels[a?.status]||'분석을 시작해 주세요');
 main.innerHTML='<section id="caseView"><div class="work-heading"><div><span class="tag">'+(real?'본인 번호 전화 시험':'합성 주민 훈련')+'</span><h1>'+esc(c.title)+'</h1></div><button class="secondary" data-w="reuse">입력 보기·새 작업</button></div><div class="mobile-switch" role="group" aria-label="작업 화면 선택"><button data-action="mobile" data-view="progress" aria-pressed="'+(mobile==='progress')+'" class="'+(mobile==='progress'?'active':'')+'">대화·진행</button><button data-action="mobile" data-view="result" aria-pressed="'+(mobile==='result')+'" class="'+(mobile==='result'?'active':'')+'">결과 보기</button></div><div class="work-layout" data-mobile="'+mobile+'"><section class="conversation-pane" aria-label="요청과 작업 진행"><div class="pane-caption"><span>✳ 에이전트 작업</span><span>'+esc(wsLabels[a?.status]||'접수')+'</span></div><div class="conversation-scroll"><details class="request-bubble"><summary>입력한 요청 · 자료 '+current.task.attachments.length+'개</summary><p>'+esc(current.task.request)+'</p>'+current.task.attachments.map(x=>'<details><summary>'+esc(x.name)+'</summary><p>'+esc(x.text)+'</p></details>').join('')+'</details><div class="agent-message"><span class="agent-avatar">✳</span><div><b>대피확인 에이전트</b><p>'+(a?.status==='COMPLETE'?'요청과 자료의 분석을 마쳤습니다. 오른쪽 결과를 확인하고 다음 작업을 이어가세요.':a?.status==='FAILED'?'분석을 마치지 못했습니다. 오류 기록을 확인하고 다시 시도해 주세요.':'요청과 첨부자료를 분석하고 있습니다. 결과는 이 작업에 저장됩니다.')+'</p></div></div><ol class="progress">'+wsProgress()+'</ol><div class="next-action">'+wsActions()+'</div><details class="audit"><summary>작업 진행 기록</summary><p>요청 접수 · '+wsDate(c.created_at)+'</p>'+current.analysis.map(j=>'<p>AI '+esc(wsLabels[j.status]||j.status)+' · '+wsDate(j.finished_at||j.created_at)+(j.duration?' · '+j.duration+'초':'')+(j.error?' · '+esc(j.error):'')+'</p>').join('')+'<button class="secondary" data-w="analyze">다시 분석</button></details></div><div class="conversation-footer">'+esc(status)+'</div></section><section class="preview-pane" aria-label="결과 작업공간"><div class="preview-heading"><span>▤ <b>작업 결과</b></span><span>현재 작업</span></div><div class="result-toolbar"><div><span class="tag">'+esc(status)+'</span><h2>요청 분석과 확인 결과</h2></div><div class="result-buttons"><button class="secondary" data-w="reuse">새 자료로 실행</button><a class="primary" href="/api/workspaces/'+c.id+'/export/json">결과 ↓</a></div></div><div class="result-tabs" role="tablist" aria-label="결과 보기">'+[['preview','미리보기'],['files','결과 파일'],['evidence','근거·검수']].map(([k,v])=>'<button id="tab-'+k+'" role="tab" aria-selected="'+(tab===k)+'" aria-controls="result-body" tabindex="'+(tab===k?'0':'-1')+'" class="'+(tab===k?'active':'')+'" data-action="tab" data-tab="'+k+'">'+v+'</button>').join('')+'</div><div class="result-body" id="result-body" role="tabpanel" aria-labelledby="tab-'+tab+'"></div></section></div></section>';
 renderResult();$('.conversation-scroll').scrollTop=leftScroll;$('.preview-pane').scrollTop=rightScroll;
}
function wsAIPaper(){
 const a=wsJob(),r=wsReport();
 if(!a)return '<article class="output-paper pending-paper"><h3>분석을 시작해 주세요</h3><p>요청은 저장되어 있습니다.</p><button class="secondary" data-w="analyze">AI 분석 시작</button></article>';
 if(a.status!=='COMPLETE')return '<article class="output-paper pending-paper">'+(a.status==='FAILED'?'':'<div class="spin" aria-hidden="true"></div>')+'<h3>'+esc(wsLabels[a.status]||a.status)+'</h3><p>'+esc(a.error||'실제 AI가 요청과 첨부자료를 읽고 있습니다.\n완료되면 이곳에 분석 결과가 나타납니다.')+'</p>'+(a.status==='FAILED'?'<button class="secondary" data-w="analyze">분석 재시도</button>':'')+'</article>';
 return '<article class="output-paper"><span class="tag success">AI 분석 완료</span><h3>요청 분석</h3><p>'+esc(r.summary)+'</p><h4>다음 확인 사항</h4><p>'+esc(r.next_action)+'</p>'+(r.needs_human?'<div class="status-note">담당자 확인이 필요한 작업이 있습니다.</div>':'')+'</article>';
}
function renderResult(){
 if(tab==='files'){renderFiles();return}
 if(tab==='evidence'){renderEvidence();return}
 if(current.task.mode==='TRAINING'){renderResidents();$('#result-body').insertAdjacentHTML('afterbegin',wsAIPaper());return}
 const calls=current.calls||[];
 $('#result-body').innerHTML=wsAIPaper()+'<article class="output-paper"><h3>전화 시험 결과</h3>'+(current.calls_locked?'<p>통화 기록은 연결 설정에서 관리 인증 후 확인할 수 있습니다.</p><button class="secondary" data-w="settings">연결 설정</button>':calls.length?calls.map(c=>'<div class="call-item"><div><b>'+esc(c.recipient_mask)+'</b><p>'+esc(wsLabels[c.status]||c.status)+' · '+esc(wsLabels[c.outcome]||c.outcome)+'</p><small>'+wsDate(c.created_at)+'</small></div>'+(!['completed','canceled','failed','busy','no-answer','REJECTED','BLOCKED'].includes(c.status)?'<button class="danger" data-w="stop-call" data-id="'+esc(c.id)+'">통화 중지</button>':'')+'</div>').join(''):'<p>아직 실행한 전화 시험이 없습니다.</p>')+(current.integration.phone_state!=='READY'?'<div class="status-note">NHN 승인·전화 회선 대기 · 회선·통화료 지원 여부를 확인하고 시험 모드 판정 후 연결합니다.</div>':'')+'<p class="hint">통화 응답은 현장 도착 확인과 별도로 기록합니다.</p></article>';
}
function renderFiles(){
 const cid=current.campaign.id;
 const extra='<div class="download-card"><div><b>요청·AI 분석·전화 결과</b><p>현재 작업의 저장 결과와 연결 상태</p></div><a class="secondary" href="/api/workspaces/'+cid+'/export/json">JSON ↓</a></div><div class="download-card"><div><b>읽기용 결과</b><p>요청 내용과 AI 분석을 텍스트로 저장</p></div><a class="secondary" href="/api/workspaces/'+cid+'/export/txt">TXT ↓</a></div>';
 if(current.task.mode==='TRAINING'){legacyRenderFiles();if(session.role!=='helper')$('#result-body').insertAdjacentHTML('afterbegin',extra)}
 else $('#result-body').innerHTML=extra+'<p class="hint">인증되지 않은 통화 기록은 파일에 포함하지 않습니다. 전화 미실행 상태도 그대로 표시합니다.</p>';
}
async function renderEvidence(){
 const cid=current.campaign.id,a=wsJob();
 if(current.task.mode==='TRAINING'){await legacyRenderEvidence();return}
 $('#result-body').innerHTML='<article class="output-paper"><h3>이 결과의 근거</h3><p>사용자 요청: '+esc(current.task.request)+'</p><p>첨부자료: '+(current.task.attachments.map(x=>esc(x.name)).join(', ')||'없음')+'</p><p>AI 처리: '+esc(wsLabels[a?.status]||'대기')+' · '+wsDate(a?.finished_at)+'</p></article><article class="output-paper"><h3>실행 조건 확인</h3><p>동의된 시험 수신번호: '+esc(current.integration.test_recipient)+'</p><p>전화 연결: '+(current.integration.phone_state==='READY'?'사전검사 통과':'지원 CSP·기관 승인 통신 환경 확정 대기')+'</p><p>한도: 하루 2회 · 통화당 90초</p><p>재난 지시·현장 도착 자동 판정 없음</p><details class="audit"><summary>AI 실행 상세</summary><p>'+esc(a?.model||'미실행')+' · '+(a?.duration||0)+'초 · '+(a?.tokens||0)+'토큰</p></details></article>';
}
async function refresh(){
 const cid=current?.campaign.id,seq=wsSeq,auth=authGeneration;
 if(cid){const d=await api('/api/workspaces/'+cid);if(seq!==wsSeq||auth!==authGeneration||current?.campaign.id!==cid)return;current=d;wsReady=d.integration;if(view==='work')renderWork()}
 await loadHistory();
}
async function poll(){
 if(pollBusy||wsBusy||mutationBusy||document.hidden||$('#detail').open||$('#settings').open)return;
 pollBusy=true;const seq=wsSeq,cid=current?.campaign.id,auth=authGeneration;
 try{
  if(view==='work'&&cid){
   const d=await api('/api/workspaces/'+cid);
   if(seq!==wsSeq||auth!==authGeneration||current?.campaign.id!==cid)return;
   const digest=x=>JSON.stringify([x.analysis,x.calls,x.calls_locked,x.campaign,x.counts,x.jobs,x.integration.phone_state]);
   const changed=digest(d)!==digest(current);current=d;wsReady=d.integration;
   if(changed&&document.activeElement?.id!=='search')renderWork();
  }
  $('#connection').hidden=true;
 }catch(err){$('#connection').textContent=err.message;$('#connection').hidden=false}
 finally{pollBusy=false}
}
async function wsSettings(){
 try{wsLiveCsrf=(await api("/api/live/me")).csrf}catch{wsLiveCsrf=""}
 wsReady=await api('/api/integrations');
 $('#setting-status').innerHTML='<p>'+esc(wsReady.test_recipient)+' · '+(wsReady.phone_state==='READY'?'발신 준비 완료':'NHN 승인·전화 회선 대기')+'</p><p class="hint">'+(wsReady.phone_state==='READY'?'사업자 사전검사를 통과했습니다.':'NHN Cloud(신청 접수 179, 승인 대기) 기반으로 안내 음성 TTS·응답 보조 STT·문자 SMS를 쓰고, 전화 회선은 기관 전화망(ARS·SIP) 1순위로 별도 연계합니다. 회선 어댑터 구현과 시험 모드 판정 전에는 발신하지 않습니다.')+'</p>';
 $('#owner-form').hidden=!!wsLiveCsrf;
 $('[data-w=preflight]').disabled=wsReady.phone_state==='WAITING_SUPPORTED_PROVIDER';
 $('[data-w=lock]').hidden=wsReady.phone_state==='WAITING_SUPPORTED_PROVIDER';
 $('#provider-selection').innerHTML=wsProviderSelection(wsReady.selection);
 $('#setting-agent').textContent=(wsReady.agent.running?'관리 실행 중':'연결 확인 필요')+' · 자동 분석 '+(wsReady.supervisor_enabled?'사용':'중지');
 $('#setting-technical').innerHTML='<p class="hint">'+'로컬 AI · 현재 로컬 실행 / 선정 클라우드 AI 미연결 · 마지막 상태 확인 '+wsDate(wsReady.agent.heartbeat)+'</p><p class="hint">'+wsReady.missing.map(esc).join(' · ')+'</p>';
 if(!$('#settings').open)$('#settings').showModal();
}
async function wsAction(fn){
 if(wsBusy)return;wsBusy=true;
 try{await fn()}catch(err){if($('#settings').open)$('#settings-error').textContent=err.message;else if($('#detail').open&&$('#dialog-error')){$('#dialog-error').hidden=false;$('#dialog-error').textContent=err.message}else toast(err.message)}finally{wsBusy=false}
}
function wsAgents(){wsSeq++;current=null;navigate('agents','내 에이전트');history.replaceState(null,'','#agents');main.innerHTML='<section class="entry"><div class="entry-title"><h1>내 에이전트</h1><p>업무를 선택하면 같은 작업공간에서 이어집니다.</p></div>'+wsAgentCards()+'</section>'}
function wsHistory(){
 wsSeq++;current=null;navigate('history','작업 이력');history.replaceState(null,'','#history');
 main.innerHTML='<section class="history-view"><h1>작업 이력</h1>'+campaigns.map(c=>'<button class="history-row" data-action="open" data-id="'+c.id+'"><span><b>'+esc(c.title)+'</b><small>'+(c.mode==='LIVE'?'본인 번호 전화 시험':'합성 주민 훈련')+'</small></span><small>'+wsDate(c.created_at)+' · '+esc(wsLabels[c.ai_status]||labels[c.status]||'접수')+'</small></button>').join('')+(campaigns.length?'':'<p>저장된 작업이 없습니다.</p>')+'</section>';
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-w]');if(!b)return;
 wsAction(async()=>{
  const k=b.dataset.w;
  if(k==='return-work'){if(current)await openCampaign(current.campaign.id);else home()}
  if(k==='new'){wsDraft='';wsAttach=[];wsMode='LIVE';home()}
  if(k==='agents')wsAgents()
  if(k==='history'){await loadHistory();wsHistory()}
  if(k==='sample-live'||k==='sample-training'){
   wsMode=k==='sample-live'?'LIVE':'TRAINING';wsDraft=k==='sample-live'?'본인 번호로 AI 전화 연결을 시험하고, 도움 요청과 대피 시작 응답이 기록되는지 확인해 줘.':'가람마을 합성 주민 40명의 미응답과 도움 요청을 확인하고 담당자의 후속 작업을 정리해 줘.';
   wsAttach=[];home();$('#request').focus();
  }
  if(k==='remove-file'){wsAttach.splice(Number(b.dataset.n),1);wsRenderAttachments()}
  if(k==='reuse'){wsDraft=current.task.request;wsAttach=current.task.attachments.map(x=>({...x}));wsMode=current.task.mode;home();$('#request').focus()}
  if(k==='settings')await wsSettings();
  if(k==='close-settings'){$('#settings').close();$('#settings-error').textContent='';await refresh()}
  if(k==='preflight'){
   if(!wsLiveCsrf)throw Error('먼저 실통화 관리키로 잠금을 해제해 주세요.');
   const d=await api('/api/live/preflight','POST');$('#settings-error').textContent=d.ok?'연결 검사를 통과했습니다.':d.error||'충족되지 않은 연결 조건을 확인해 주세요.';await wsSettings();
  }
  if(k==='lock'){await api('/api/live/logout','POST');wsLiveCsrf='';await wsSettings()}
  if(k==='toggle-agent'){await api('/api/agent/toggle','POST',{enabled:!wsReady.supervisor_enabled});await wsSettings()}
  if(k==='analyze'){const d=await api('/api/agent/analyze','POST',{campaign_id:current.campaign.id});toast('AI '+(wsLabels[d.status]||d.status));await refresh()}
  if(k==='sources'||k==='checks'){$('#settings').close();if(k==='sources')await sources();else await readiness()}
  if(k==='call-review'){
   showDialog('본인 번호 전화 시험','실제 재난 안내가 아닌 연결 시험입니다.','<p>수신번호 '+esc(current.integration.test_recipient)+'</p><p>AI 전화 시험임을 안내하고 말 또는 숫자 버튼으로 응답을 받습니다. 통화당 최대 90초, 하루 2회이며 통신요금이 발생할 수 있습니다.</p><label class="check-label"><input type="checkbox" id="call-check">시험 안내와 수신번호를 확인했습니다.</label><button class="primary" data-w="call-send">실제 전화 시작</button><p id="dialog-error" class="inline-error" hidden></p>');
  }
  if(k==='call-send'){
   if(!$('#call-check').checked)throw Error('시험 안내와 수신번호를 확인해 주세요.');
   if(!wsCallKey)wsCallKey=Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
   await api('/api/workspaces/'+current.campaign.id+'/calls','POST',{request_key:wsCallKey,acknowledge:true});
   $('#detail').close();await refresh();toast('실제 전화 요청을 접수했습니다.');
  }
  if(k==='stop-call'){await api('/api/workspaces/'+current.campaign.id+'/calls/'+b.dataset.id+'/cancel','POST');await refresh();toast('통화 중지를 요청했습니다.')}
 });
});
$('#owner-form').onsubmit=e=>{e.preventDefault();wsAction(async()=>{const d=await api('/api/live/login','POST',{key:$('#owner-key').value});$('#owner-key').value='';wsLiveCsrf=d.csrf;$('#settings-error').textContent='관리 인증을 완료했습니다.';await wsSettings();await refresh()})};
$('#settings').addEventListener('close',()=>refresh().catch(e=>toast(e.message)));
document.addEventListener('keydown',e=>{
 if(!e.target.matches('.result-tabs [role=tab]')||!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
 e.preventDefault();const keys=['preview','files','evidence'],n=keys.indexOf(tab);tab=keys[e.key==='Home'?0:e.key==='End'?2:(n+(e.key==='ArrowRight'?1:2))%3];renderWork();$('#tab-'+tab).focus();
});
async function wsRoute(){
 const [id,returnId]=location.hash.slice(1).split('/');
 if(id.startsWith('cmp_'))await openCampaign(id);
 else if(id==='history')wsHistory();
 else if(id==='agents')wsAgents();
 else if(id==='sources'||id==='checks'){
  if(returnId?.startsWith('cmp_'))current=await api('/api/workspaces/'+returnId);
  if(id==='sources')await sources();else await readiness();
 }else home();
}
window.addEventListener('hashchange',()=>wsRoute().catch(e=>toast(e.message)));

(async()=>{
 main.innerHTML='<div class="loading">작업공간을 연결하고 있습니다.</div>';
 try{
  try{session=await api('/api/me');$('#role').value=session.role}catch{await login('operator')}
  try{wsLiveCsrf=(await api('/api/live/me')).csrf}catch{}
  await loadHistory();await wsRoute();
  $('#workspace-status').textContent='작업 기록 저장 중';$('.connection-dot').classList.add('connected');
  setInterval(poll,2500);
 }catch(err){main.innerHTML='<div class="loading"><p>'+esc(err.message)+'</p><button class="secondary" id="reload">다시 연결</button></div>';$('#reload').onclick=()=>location.reload()}
})();

async function sources(){
 const seq=++wsSeq;navigate('sources','데이터 자료실');history.replaceState(null,'','#sources'+(current?'/'+current.campaign.id:''));
 const items=await api('/api/sources');if(seq!==wsSeq)return;
 main.innerHTML='<section class="history-view"><div class="section-head"><h1>데이터 자료실</h1><button class="secondary" data-w="return-work">작업으로 돌아가기</button></div><p class="notice">저장된 공개 샘플입니다. 실시간 재난 상황이나 현재 대피소 개방 여부를 판단하는 자료가 아닙니다.</p><div id="sat-panel"></div>'+items.map(s=>'<article class="output-paper"><span class="tag">저장된 공개 샘플 · '+s.rows+'개</span><h3>'+esc(s.title)+'</h3><p>'+esc(s.use)+'</p><dl class="keyval"><dt>자료 기준</dt><dd>'+esc(s.period)+'</dd><dt>수집 일자</dt><dd>'+esc(s.collected)+'</dd><dt>검증 결과</dt><dd>'+esc(s.quality)+'</dd></dl><p class="status-note">'+esc(s.limit)+'</p></article>').join('')+'</section>';
 wsLoadSatellite(seq).catch(()=>{});
}
async function readiness(){
 const seq=++wsSeq;navigate('readiness','운영 점검');history.replaceState(null,'','#checks'+(current?'/'+current.campaign.id:''));
 const [d,r]=await Promise.all([api('/api/readiness'),api('/api/integrations')]);if(seq!==wsSeq)return;
 main.innerHTML='<section class="history-view"><div class="section-head"><h1>운영 점검</h1><button class="secondary" data-w="return-work">작업으로 돌아가기</button></div><article class="output-paper"><h3>연결 상태</h3><dl class="keyval"><dt>AI 관리</dt><dd>'+(r.agent.running?'실행 중':'확인 필요')+'</dd><dt>전화</dt><dd>'+(r.phone_state==='READY'?'사전검사 통과':'지원 CSP·기관 승인 통신 환경 확정 대기')+'</dd><dt>주민 데이터</dt><dd>합성 훈련자료</dd><dt>현장 운영</dt><dd>기관·실주민·현장 승인 별도 필요</dd></dl></article><article class="output-paper"><h3>검증 기록</h3><p>'+esc(d.release.summary||'기능 검사와 실제 통화 검증은 구분합니다.')+'</p><p>작업 요청·AI 분석·전화 결과는 같은 작업에 저장됩니다. 전화 응답만으로 현장 도착을 확정하지 않습니다.</p><details class="audit"><summary>릴리스 상세</summary><p>'+esc(JSON.stringify(d.release.tests||{}))+'</p></details></article></section>';
}

function wsProviderSelection(p){
 if(!p)return '<p>연동 계획 자료를 불러오지 못했습니다.</p>';
 const source=id=>p.sources.find(x=>x.id===id);
 const link=id=>{const x=source(id);return x?'<a target="_blank" rel="noopener" href="'+esc(x.url)+'">'+esc(x.title)+'</a>':''};
 const s=p.selection,num=n=>'①②③④⑤⑥⑦⑧⑨'[n-1]||n;
 const conds=[...p.conditions].sort((a,b)=>a.order-b.order);
 const hist=(p.history||[]).map(h=>'<p><b>'+esc(h.reviewed_on)+' · '+esc(h.title)+' · 대체됨</b><br>'+esc(h.supersede_reason)+'</p>').join('');
 return '<div class="provider-plan"><h3>현재 연동 계획</h3><p><b>'+esc(p.title)+'</b></p><p>'+esc(s.csp_application)+'</p><p>'+esc(s.hosting)+' · '+esc(s.voice)+'</p><p>'+esc(s.sms)+'</p>'+
 '<p><b>전화 회선 · 미정</b> · '+s.phone_line.priority.map(esc).join(' · ')+'</p><p class="hint">'+esc(s.phone_line.nhn_auto_dial)+'</p>'+
 '<p class="hint">현재 분석: 로컬 AI · 클라우드 AI·TTS·STT·SMS·전화 회선 모두 미연결 · 실제 발신 0건</p><p>개인 유료 전화 계정 가입은 현재 절차에 포함되지 않습니다.</p>'+
 '<details open><summary>확정 순서</summary><ol>'+p.decision_sequence.map(x=>'<li>'+esc(x.when)+' · '+esc(x.text)+'</li>').join('')+'</ol></details>'+
 '<details><summary>대회 지원으로 확인된 범위</summary><ul>'+p.support_confirmed.map(x=>'<li>'+esc(x.text)+' · '+link(x.source)+'</li>').join('')+'</ul></details>'+
 '<details><summary>구성 요소와 역할</summary>'+p.components.map(x=>'<p><b>'+esc(x.name)+'</b> · '+(x.catalog==='CONFIRMED'?'상품 기능 확인':'미정')+' / 계정 지원 미확인<br>'+esc(x.role)+' · '+link(x.source)+'</p>').join('')+'</details>'+
 '<details><summary>연결 전에 확인할 조건 '+conds.length+'개</summary>'+conds.map(x=>'<p><b>'+(x.label.startsWith(num(x.order))?'확인 대기 · '+esc(x.label):num(x.order)+' 확인 대기 · '+esc(x.label))+'</b><br>'+esc(x.question)+'<br><small>확인 주체: '+esc(x.owner)+' · '+(x.phase==='TEST_MODE_JUDGEMENT'?'시험 모드 결과로 판정':'회선 후보 결정 단계')+'</small></p>').join('')+'</details>'+
 '<details><summary>회선 후보·대안 비교</summary>'+p.comparison.map(x=>'<p><b>'+esc(x.provider)+' · '+esc(x.decision)+'</b><br>'+esc(x.services)+'<br>'+esc(x.reason)+(x.sources.length?'<br>'+x.sources.map(link).join(' · '):'')+'</p>').join('')+'<p>'+esc(p.fallback_policy)+'</p></details>'+
 (hist?'<details><summary>이전 결정 기록</summary>'+hist+'</details>':'')+
 '<a class="secondary" href="/api/integrations/selection/export" download>연동 계획·확인 조건 받기</a></div>';
}
