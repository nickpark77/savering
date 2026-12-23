'use strict';
// v4.2.0 주민이 되어 보기 — 체험 전용 합성 주민 슬롯에서 모의 확인 전화를 받는다.
// 숫자 버튼(1·2)·받지 않기는 기존 모의 응답 경로로 기록, 말 응답은 AI 의도 분류만(상태 변경 없음) 하고 숫자 버튼으로 다시 확인한다.
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])).replace(/'/g,'&#39;');
const INTENT={HELP:'도움 요청',DEPARTED:'대피 시작',UNCLEAR:'모름(재확인 필요)'};
let st=null,phase='ready',last=null,busy=false;
const HOME=new URL(location.href).searchParams.get('mode')==='home';   // v4.3 집 전화로 받기(3인 가구)
const EV={UNCONFIRMED:'대피 미확인',DEPARTED:'대피 시작',ARRIVAL_CONFIRMED:'도착 확인'},SU={NONE:'',REQUESTED:' · 도움 요청',ASSIGNED:' · 조력자 배정',ACCEPTED:' · 조력자 이동 중',DECLINED:' · 재배정 필요',COMPLETED:' · 지원 완료'},CO={NOT_STARTED:'발신 전',WAITING:'휴대폰 발신 대기',RESPONDED:'응답',NO_ANSWER:'미응답',FAILED:'연결 실패'};
function membersHtml(){return st.home?'<ul class="fam">'+st.members.map(m=>'<li><b>'+esc(m.label)+'</b><span>'+(m.has_mobile?'휴대폰 있음':'집 전화로만')+' · '+esc(CO[m.contact]||m.contact)+' · '+esc(EV[m.evacuation]||m.evacuation)+esc(SU[m.support]||'')+'</span></li>').join('')+'</ul>':''}
async function api(path,body){
 const r=await fetch(path+(HOME?(path.includes('?')?'&':'?')+'home=1':''),{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-Try':'1'},body:body?JSON.stringify(body):undefined,credentials:'same-origin'});
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.');
 return d;
}
function say(text){
 try{if(!('speechSynthesis' in window))return false;speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(text);u.lang='ko-KR';u.rate=0.95;speechSynthesis.speak(u);return true}catch(e){return false}
}
function hush(){try{if('speechSynthesis' in window)speechSynthesis.cancel()}catch(e){}}
function err(m){const e=$('#err');if(e){e.textContent=m;e.hidden=false}else alert(m)}
async function run(fn){if(busy)return;busy=true;document.body.classList.add('busy');try{await fn()}catch(e){err(e.message)}finally{busy=false;document.body.classList.remove('busy')}}
function attemptLabel(){const n=Math.min(2,(st.attempts||0)+(st.last_result==='no_answer'?1:st.attempts?0:1));return n+'/2회차'}
function boardLine(b){
 if(!b)return '';
 return '<p class="board"><span>담당자 화면</span><b>'+esc(b.group)+'</b> · '+esc(b.priority_label)+' · 전체 '+b.total+'명 중 <b>'+b.position+'번째</b></p>';
}
function render(){
 $('#me').textContent=st?(st.home?st.household+' 집 전화':st.name):'';
 const S=$('#stage');
 const errBox='<p class="err" id="err" role="alert" hidden></p>';
 if(phase==='ready'){
  S.innerHTML=st.home?'<section class="card intro"><p class="eyebrow">집 전화로 받기 · 3인 가구</p><h1>오늘 당신은<br><b>'+esc(st.household)+'</b>의<br>집 전화를 받습니다</h1><p>산불이 났다고 가정한 <b>모의 대피 확인 전화</b>가 집 전화로 한 통 옵니다. 이 집 식구 모두에 대해 답해 주세요. 응답은 발표 화면의 상황판에 3초 안에 나타납니다.</p>'+membersHtml()+'<ul class="facts"><li>1번 = 식구 모두 대피 시작(도착 아님), 2번 = 한 분이라도 도움 필요 → 식구 모두 도움 요청으로 기록합니다.</li><li>안 받으면 휴대폰이 있는 식구에게 한 명씩 겁니다.</li></ul>'+errBox+'<button type="button" class="btn gold big" data-go="ring">집 전화 오게 하기</button><p class="switch"><a href="/try">휴대폰으로 받기(개인) →</a></p></section>'
  :'<section class="card intro"><p class="eyebrow">주민이 되어 보기</p><h1>오늘 당신은<br><b>'+esc(st.name)+'</b>입니다</h1><p>산불이 났다고 가정한 <b>모의 대피 확인 전화</b>가 옵니다. 받아서 숫자 버튼이나 말로 답해 보세요. 응답은 발표 화면의 상황판에 3초 안에 나타납니다.</p><ul class="facts"><li>전화 응답은 도착이 아닙니다 — 도착은 현장 확인자가 근거를 남겨야 확정됩니다.</li><li>AI는 말을 분류만 하고 상태를 바꾸지 않습니다.</li></ul>'+errBox+'<button type="button" class="btn gold big" data-go="ring">모의 전화 오게 하기</button><p class="switch"><a href="/try?mode=home">집 전화로 받기(3인 가구) →</a></p></section>';
 }else if(phase==='ring'){
  S.innerHTML='<section class="card ring"><p class="eyebrow">모의 수신 · '+attemptLabel()+'</p><div class="caller"><span class="pulse" aria-hidden="true"></span><b>'+esc(st.caller)+'</b><small>'+(st.home?'집 전화 · ':'')+'모의 확인 전화 · 훈련</small></div>'+errBox+'<div class="pick"><button type="button" class="btn decline" data-go="decline">받지 않기</button><button type="button" class="btn accept" data-go="pickup">받기</button></div></section>';
 }else if(phase==='call'||phase==='heard'){
  const h=phase==='heard'&&last?'<div class="heard'+(last.intent==='HELP'?' help':'')+'"><p class="lab">'+(last.source==='AI'?'✦ AI가':'▣ 키워드 규칙이')+' <b>「'+esc(INTENT[last.intent])+'」</b>'+(last.intent==='UNCLEAR'?'로':'으로')+' 들었습니다</p><p class="q">「'+esc(last.text)+'」</p><p class="sub">'+(last.partial?'일부 식구만 대피했다는 말로 보고 <b>가구 '+esc(INTENT[last.intent])+'</b>로 판단했습니다. ':'')+(last.needs_human?'담당자 확인 필요로 표시됐습니다'+(last.source==='AI'&&last.rule_intent!==last.intent?' (AI와 키워드 규칙 결과가 다름)':'')+'. ':'')+'숫자 버튼으로 확인하기 전에는 상태가 바뀌지 않습니다.'+(last.note?' · '+esc(last.note):'')+'</p><p class="confirm">🔊 '+esc(last.confirm)+'</p>'+boardLine(last.board)+'</div>':'';
  S.innerHTML='<section class="card call"><p class="eyebrow">통화 중 · '+esc(st.caller)+'</p><blockquote class="script">'+esc(st.script)+'</blockquote><p class="tts" id="tts"></p>'+h+errBox+
   '<div class="keys"><button type="button" class="key k1" data-key="departed"><b>1</b><span>'+(st.home?'모두 대피를 시작했습니다':'지금 대피합니다')+'</span></button><button type="button" class="key k2" data-key="help"><b>2</b><span>'+(st.home?'한 분이라도 도움이 필요합니다':'도움이 필요합니다')+'</span></button></div>'+
   '<details class="say"'+(phase==='heard'?'':' open')+'><summary>말로 답하기 — 문장 고르기</summary><p class="hint">실제 통화에서는 말을 받아쓴 뒤 AI가 뜻을 분류합니다. 여기서는 문장을 고르거나 짧게 입력합니다.</p><div class="phr">'+st.phrases.map((x,i)=>'<button type="button" data-phrase="'+i+'">'+esc(x)+'</button>').join('')+'</div><form id="free"><label for="free-t" class="hint">직접 입력(60자 이하 · 전화번호·긴 숫자 불가)</label><div class="row"><input id="free-t" name="t" maxlength="60" autocomplete="off" placeholder="예: 허리가 아파서 혼자 못 가요"><button type="submit" class="btn gold">말하기</button></div></form></details>'+
   '<button type="button" class="link" data-go="hangup">전화 끊기(받지 않은 것으로 처리)</button></section>';
 }else if(phase==='done'){
  const n=st.home?st.members.length:1,help=st.support!=='NONE',lines=st.home?(help?['식구 '+n+'명 모두 <b>도움 요청</b>으로 기록됐습니다.','누가 도움이 필요한지는 조력자·담당자가 확인할 때까지 식구 모두를 「도움 요청」으로 둡니다. 보호자 알림(모의)도 기록됩니다(실제 발송 없음).']:['식구 '+n+'명 모두 <b>대피 시작</b>으로 기록됐습니다.','전화 응답은 도착이 아닙니다. 대피소에서 현장 확인자가 식구마다 도착을 확인해야 집이 「도착 확인」이 됩니다.']):help?['<b>도움 요청</b>으로 기록됐습니다.','담당자 화면 맨 위 「조치 필요 · 도움 요청」에 올라가 조력자 배정을 기다립니다.']:['<b>대피 시작</b>으로 기록됐습니다.','담당자 화면 「대피 중」에 표시됩니다. 전화 응답은 도착이 아니므로, 기준 시간 안에 도착 확인이 없으면 「도착 지연」으로 다시 조치 필요에 올라갑니다.'];
  S.innerHTML='<section class="card done'+(help?' help':'')+'"><p class="eyebrow">응답 기록 완료</p><h2>'+lines[0]+'</h2><p>'+lines[1]+'</p>'+membersHtml()+boardLine(last&&last.board)+(last&&last.text?'<p class="sub">말 응답 「'+esc(last.text)+'」 → AI 분류 '+esc(INTENT[last.intent])+' · 숫자 버튼으로 확정</p>':'')+'<p class="sub">도착은 현장 확인자가 근거를 남겨야만 확정됩니다.</p>'+errBox+'<div class="pick"><a class="btn" href="/watch?tab=try">함께 보기 열기</a><button type="button" class="btn gold" data-go="restart">다시 체험하기</button></div></section>';
 }else if(phase==='missed'){
  const can=st.can_call_again,ex=st.exhausted;
  S.innerHTML='<section class="card missed"><p class="eyebrow">미응답 · '+st.attempts+'/2회</p><h2>받지 않음 — <b>미응답</b>으로 기록됐습니다</h2>'+membersHtml()+'<p>'+esc(st.retry_rule)+'</p>'+boardLine(last&&last.board)+(ex?'<p class="warn">2회 모두 받지 않아 더 걸지 않습니다. 담당자 화면에서 <b>현장 확인 대상</b>으로 남습니다.</p>':'')+errBox+'<div class="pick">'+(can?'<button type="button" class="btn gold" data-go="ring">담당자 재확인 전화 받아 보기 (2/2회차)</button>':'')+'<button type="button" class="btn" data-go="restart">다시 체험하기</button></div></section>';
 }
}
function phaseFromState(){
 if(st.contact==='RESPONDED')return 'done';
 if(st.last_result==='no_answer')return 'missed';
 if(st.last_result==='speech')return 'call';
 return 'ready';
}
async function respond(kind){
 hush();
 const d=await api('/api/try/respond',{kind});st=d.state;
 last={...(last||{}),board:d.board};
 phase=kind==='no_answer'?'missed':'done';render();
 if(kind!=='no_answer')say(kind==='help'?'도움 요청으로 접수했습니다. 담당자에게 바로 알리겠습니다.':'대피 시작으로 접수했습니다. 안전하게 이동해 주세요.');
}
async function speak(body){
 const d=await api('/api/try/speech',body);st=d.state;last=d;phase='heard';render();say(d.confirm);
}
document.addEventListener('click',e=>{
 const g=e.target.closest('[data-go]');
 if(g){const a=g.dataset.go;
  if(a==='reload'){location.reload();return}
  if(a==='ring'){phase='ring';render();try{navigator.vibrate&&navigator.vibrate([300,150,300])}catch(x){}return}
  if(a==='pickup'){phase='call';render();const ok=say(st.script);$('#tts').textContent=ok?'🔊 안내를 읽어 드리는 중입니다(소리가 안 나면 위 글을 읽어 주세요).':'이 브라우저는 음성 읽기를 지원하지 않아 글로 보여 드립니다.';return}
  if(a==='decline'||a==='hangup'){run(()=>respond('no_answer'));return}
  if(a==='restart'){hush();run(async()=>{const d=await api('/api/try/restart',{});st=d.state;last=null;phase='ready';render()});return}
 }
 const k=e.target.closest('[data-key]');if(k){run(()=>respond(k.dataset.key));return}
 const p=e.target.closest('[data-phrase]');if(p){run(()=>speak({phrase:Number(p.dataset.phrase)}));return}
});
document.addEventListener('submit',e=>{
 if(e.target.id!=='free')return;e.preventDefault();
 const t=e.target.t.value.trim();
 if(!t){err('문장을 입력해 주세요.');return}
 if(/\d{6,}/.test(t.replace(/[\s.\-()]/g,''))){err('전화번호나 긴 숫자는 입력할 수 없습니다.');return}
 run(()=>speak({text:t}));
});
(async()=>{
 try{let d=await api('/api/try/me');if(!d.assigned)d=await api('/api/try/session',{});st=d.state;phase=phaseFromState();render()}
 catch(e){$('#stage').innerHTML='<section class="card"><h2>체험을 시작하지 못했습니다</h2><p>'+esc(e.message)+'</p><button type="button" class="btn gold" data-go="reload">다시 시도</button></section>'}
})();
