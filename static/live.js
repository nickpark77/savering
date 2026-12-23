'use strict';
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let csrf='',liveCsrf='',ready=null,busy=false;
const states={QUEUED:'대기',RUNNING:'AI 분석 중',COMPLETE:'분석 완료',FAILED:'분석 실패',WAITING_CONFIGURATION:'계정 연결 대기',READY:'발신 준비 완료',REVIEW_REQUIRED:'응답 충돌 · 담당자 확인 필요',UNCONFIRMED:'미확인',DEPARTED:'대피 시작 응답',HELP_REQUESTED:'도움 요청',UNKNOWN:'공급자 상태 확인 필요',completed:'통화 종료',canceled:'중지됨',ringing:'호출 중','in-progress':'통화 중','no-answer':'미응답',busy:'통화 중',REJECTED:'사업자 거절',BLOCKED:'발신 차단',queued:'사업자 대기',DISPATCHING:'발신 요청 중'};
const stamp=s=>s?new Date(s).toLocaleString('ko-KR'):'—';
async function api(path,method='GET',body){
 const headers={'Content-Type':'application/json','X-CSRF-Token':csrf,'X-Live-CSRF':liveCsrf,'X-Live-Login':'owner','X-Demo-Login':'synthetic'};
 const r=await fetch(path,{method,headers,body:body?JSON.stringify(body):undefined});
 let d=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'요청을 처리하지 못했습니다.');
 return d;
}
function notice(t){$('#alert').textContent=t;}
async function act(f){if(busy)return;busy=true;try{await f();await refresh();}catch(e){notice(e.message)}finally{busy=false}}
async function refresh(){
 ready=await api('/api/integrations');
 $('#side-state').textContent=ready.agent.running?'관리 루프 실행 중':'관리 루프 확인 필요';
 $('#agent-state').textContent=ready.agent.running?'관리 중':'확인 필요';
 $('#agent-info').textContent='로컬 AI · 자동 분석 '+(ready.supervisor_enabled?'사용':'중지')+' · 마지막 상태 확인 '+stamp(ready.agent.heartbeat)+(ready.agent.last_error?' · '+ready.agent.last_error:'');
 $('#toggle').textContent=ready.supervisor_enabled?'자동 분석 중지':'자동 분석 시작';
 $('#phone-state').textContent=states[ready.phone_state]||ready.phone_state;
 $('#recipient').textContent=ready.test_recipient;
 $('#missing').innerHTML=ready.missing.map(t=>'<li>'+esc(t)+'</li>').join('')||'<li>계정·발신번호·국가 권한 검증 완료</li>';
 $('#callback').textContent='HTTPS 콜백: '+ready.callback_base+'/evac-voice/ · 전화사업자 서명을 검증합니다.';
 $('#call').disabled=ready.phone_state!=='READY';
 const jobs=await api('/api/agent/jobs');
 $('#jobs').innerHTML=jobs.map(j=>{
  let r={};try{r=JSON.parse(j.result_json||'{}')}catch{}
  return '<article class="job"><span class="tag">'+esc(states[j.status]||j.status)+'</span><p>'+esc(r.summary||j.error||'실제 모델의 응답을 기다리고 있습니다.')+'</p>'+(r.next_action?'<h3>담당자 다음 작업</h3><p>'+esc(r.next_action)+'</p>':'')+'<div class="job-meta">'+esc(j.model||ready.model)+' · '+esc(stamp(j.created_at))+(j.duration?' · '+j.duration+'초 · '+j.tokens+' 토큰':'')+'</div></article>';
 }).join('')||'<p>작업공간에서 확인콜을 만든 뒤 분석을 실행하세요.</p>';
 if(liveCsrf){
  $('#live-controls').hidden=false;$('#unlock-form').hidden=true;
  const calls=await api('/api/live/calls');
  $('#calls').innerHTML=calls.map(c=>'<article class="call-card"><b>'+esc(c.recipient_mask)+'</b><p>'+esc(states[c.status]||c.status)+' · '+esc(states[c.outcome]||c.outcome)+'</p><small>'+esc(stamp(c.created_at))+'</small>'+(!['completed','canceled','failed','busy','no-answer','REJECTED','BLOCKED'].includes(c.status)?'<p><button class="danger" data-cancel="'+esc(c.id)+'">통화 중지</button></p>':'')+'</article>').join('')||'<p class="hint">아직 실제 발신 기록이 없습니다.</p>';
 }
}
$('#analyze').onclick=()=>act(async()=>{const c=await api('/api/campaigns');if(!c.length)throw Error('먼저 작업공간에서 확인콜을 만들어 주세요.');const r=await api('/api/agent/analyze','POST',{campaign_id:c[0].id});notice('AI 분석 '+(states[r.status]||r.status));});
$('#toggle').onclick=()=>act(async()=>{await api('/api/agent/toggle','POST',{enabled:!ready.supervisor_enabled});notice('자동 분석 설정을 변경했습니다.');});
$('#unlock-form').onsubmit=e=>{e.preventDefault();act(async()=>{const d=await api('/api/live/login','POST',{key:$('#access').value});$('#access').value='';liveCsrf=d.csrf;notice('실통화 관리 인증을 완료했습니다.');});};
$('#preflight').onclick=()=>act(async()=>{const d=await api('/api/live/preflight','POST');notice(d.ok?'실제 계정 검증 완료':d.error||'계정·발신번호·국가 권한 중 충족되지 않은 조건이 있습니다.');});
$('#call').onclick=()=>act(async()=>{const d=await api('/api/live/calls','POST',{request_key:Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join(''),acknowledge:true});notice('본인 번호 실제 발신 요청: '+(states[d.status]||d.status));});
$('#calls').onclick=e=>{const b=e.target.closest('[data-cancel]');if(b)act(async()=>{const d=await api('/api/live/calls/'+b.dataset.cancel+'/cancel','POST');notice(d.provider_cancel_requested?'사업자에 통화 종료를 요청했습니다.':'중지 요청을 기록했습니다.');});};
(async()=>{try{let s;try{s=await api('/api/me')}catch{s=await api('/api/demo-login','POST',{role:'operator'})}if(s.role==='helper')s=await api('/api/demo-login','POST',{role:'operator'});csrf=s.csrf;try{liveCsrf=(await api("/api/live/me")).csrf;}catch{}await refresh();setInterval(()=>{if(!busy&&!document.hidden)refresh().catch(e=>notice(e.message));},5000);}catch(e){notice(e.message)}})();
