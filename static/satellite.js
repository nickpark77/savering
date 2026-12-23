'use strict';
// 위성 열점(참고) 패널. 표시 전용: 승인·대상 선정·발신 함수와 연결하지 않는다.
const wsSatStates={OK_WITH_DETECTIONS:'탐지 있음',OK_EMPTY:'탐지 0건',FETCH_FAILED:'조회 실패',NO_KEY:'키 없음',STALE:'이전 자료',NOT_IMPLEMENTED:'연동 준비 중',LOADING:'불러오는 중'};
const wsSatTone={OK_WITH_DETECTIONS:'warn',OK_EMPTY:'',FETCH_FAILED:'red',NO_KEY:'',STALE:'warn',NOT_IMPLEMENTED:''};
const wsSatConf={high:'높음',nominal:'보통',low:'낮음'};
function wsSatFresh(p){
 const fresh=p.id==='KMA_GK2A_FF'?30:180,warn=p.id==='KMA_GK2A_FF'?120:720,m=p.data_age_minutes;
 if(m==null)return p.cache_age_minutes==null?'<span class="tag">조회 기록 없음</span>':'<span class="tag">조회 '+p.cache_age_minutes+'분 전</span>';
 const t=m<60?Math.round(m)+'분':Math.round(m/60)+'시간';
 return m<=fresh?'<span class="tag success">관측 '+t+' 전</span>':m<=warn?'<span class="tag warn">관측 '+t+' 전</span>':'<span class="tag red">관측 '+t+' 경과</span>';
}
function wsSatItem(x){
 const conf=x.satellite==='GK2A'?'2km 격자':'신뢰도 '+esc(wsSatConf[x.confidence_level]||x.confidence||'—')+' · FRP '+(x.frp==null?'—':esc(x.frp));
 return '<div class="call-item"><div><b>'+esc(x.region||'')+' · '+wsDate(x.acquired_at_kst)+'</b><p>'+esc(x.satellite)+' '+esc(x.instrument)+' · '+conf+(x.distance_km!=null?' · '+esc(x.distance_km)+'km':'')+'</p><small>'+esc(x.lat)+', '+esc(x.lon)+(x.daynight?' · '+(x.daynight==='N'?'야간':'주간'):'')+'</small></div></div>';
}
function wsSatBlock(p,d){
 const firms=p.id==='NASA_FIRMS',items=firms?(d.items||[]):(p.items||[]);
 const group=firms?Object.entries(d.satellites||{}).map(([k,v])=>esc(k)+' '+v).join(' · '):'';
 const regions=Object.entries((firms?d.regions:p.regions)||{}).sort((a,b)=>b[1]-a[1]).map(([k,v])=>esc(k)+' '+v).join(' · ')||'—';
 const fetched=firms?d.fetched_at_kst:p.fetched_at_kst,err=firms?d.refresh_error:p.refresh_error;
 return '<section class="sat-source" data-source="'+esc(p.id)+'"><h4>'+esc(p.label)+' · '+(p.count==null?'—':p.count+'건')+'</h4><span class="tag '+(wsSatTone[p.state]||'')+'">'+esc(wsSatStates[p.state]||p.state)+'</span> '+wsSatFresh(p)+
  (p.count?'':'<p class="status-note">'+esc(d.empty_notice)+'</p>')+
  '<dl class="keyval"><dt>상태</dt><dd>'+esc(wsSatStates[p.state]||p.state)+(err?' · '+esc(err):'')+'</dd><dt>최신 관측</dt><dd>'+(p.newest_acquired_at_kst?wsDate(p.newest_acquired_at_kst)+' (KST)':'—')+'</dd>'+(group?'<dt>위성</dt><dd>'+group+'</dd>':'')+'<dt>근사 시·도</dt><dd>'+regions+'</dd><dt>조회 시각</dt><dd>'+(fetched?wsDate(fetched)+' · '+(firms?'30':'10')+'분 캐시':'—')+'</dd></dl>'+
  items.slice(0,5).map(wsSatItem).join('')+'</section>';
}
const wsFrStates={OK:'자료 있음',OK_EMPTY:'유효 격자 0',FETCH_FAILED:'조회 실패',NO_KEY:'키 없음',STALE:'이전 자료',LOADING:'불러오는 중'};
function wsFrBlock(r){
 if(!r)return '';
 const d=r.distribution||{},n=v=>v==null?'—':esc(v);
 const top=(r.top_regions_by_p90||[]).map(x=>'<div class="call-item"><div><b>'+esc(x.region)+' · p90 '+n(x.p90)+'</b><p>p50 '+n(x.p50)+' · 최대 '+n(x.max)+' · 격자 '+n(x.cells)+'개</p></div></div>').join('');
 const pt=r.point;
 const point=pt?'<dt>기준점 10km</dt><dd>'+(pt.cells?'최대 '+n(pt.max)+' · p90 '+n(pt.p90)+' (남한 p90 '+n(pt.national_p90)+' 대비 '+(pt.p90_minus_national_p90>0?'+':'')+n(pt.p90_minus_national_p90)+')':esc(pt.note))+'</dd>':'<dt>기준점 10km</dt><dd>기준점 미지정 · 작업 권역 좌표가 생기면 비교합니다</dd>';
 const fresh=r.data_age_minutes==null?'<span class="tag">조회 기록 없음</span>':'<span class="tag '+(r.data_age_minutes<=1560?'success':'warn')+'">기준 '+Math.round(r.data_age_minutes/60)+'시간 전</span>';
 return '<section class="sat-source" data-source="KMA_GK2A_FR"><h4>산불위험도(참고) · '+esc(r.label)+'</h4><span class="tag">'+esc(r.caption)+'</span> <span class="tag '+(r.state==='FETCH_FAILED'?'red':r.state==='STALE'?'warn':'')+'">'+esc(wsFrStates[r.state]||r.state)+'</span> '+fresh+
  (r.valid_cells?'':'<p class="status-note">자료 없음 ≠ 안전. 산불위험도 격자를 받지 못했거나 유효 값이 없습니다.</p>')+
  '<dl class="keyval"><dt>기준시각</dt><dd>'+(r.base_time_kst?wsDate(r.base_time_kst)+' (KST)':'—')+(r.refresh_error?' · '+esc(r.refresh_error):'')+'</dd><dt>남한 분포</dt><dd>p50 '+n(d.p50)+' · p90 '+n(d.p90)+' · 최대 '+n(d.max)+' · 유효 격자 '+n(r.valid_cells)+'개</dd>'+point+'<dt>조회 시각</dt><dd>'+(r.fetched_at_kst?wsDate(r.fetched_at_kst)+' · 6시간 캐시':'—')+'</dd></dl>'+
  (top?'<h4>상위 권역(근사 시·도, p90 순)</h4>'+top:'')+'<p class="hint">'+esc(r.note)+'</p></section>';
}
function wsSatPanel(d){
 const ps=d.providers||[];
 const title='위성 열점 · '+ps.map(p=>(p.id==='NASA_FIRMS'?'FIRMS ':'천리안2A ')+(p.count==null?'—':p.count+'건')).join(' · ');
 return '<article class="output-paper sat-panel" aria-label="위성 열점 참고"><span class="tag">위성 열점 (참고)</span><h3>'+esc(title)+'</h3><p class="status-note">'+esc(d.notice)+'</p>'+ps.map(p=>wsSatBlock(p,d)).join('')+wsFrBlock(d.fire_risk)+
  '<details class="audit"><summary>자료원 · 출처 · 한계</summary>'+ps.map(p=>'<p class="hint"><b>'+esc(p.label)+'</b> · '+esc(p.cadence)+' · '+esc(p.resolution)+'</p>').join('')+'<p class="hint">'+esc(d.source_meta.name)+' · '+esc(d.source_meta.license)+'</p><p class="hint">'+esc(d.source_meta.acknowledgement)+'</p><p class="hint">천리안2A 산불탐지: 기상청 API허브 위성분석자료(obs=ff)·공식 2km 위경도 격자</p><p class="hint">'+(d.limitations||[]).map(esc).join('<br>')+'</p></details></article>';
}
async function wsLoadSatellite(seq){
 const box=$('#sat-panel');if(!box)return;
 box.innerHTML='<article class="output-paper sat-panel"><span class="tag">위성 열점 (참고)</span><p>위성 열점을 불러오고 있습니다.</p></article>';
 let d;
 try{d=await api('/api/satellite-hotspots?limit=20')}
 catch(err){if(seq===wsSeq&&$('#sat-panel'))$('#sat-panel').innerHTML='<article class="output-paper sat-panel"><span class="tag">위성 열점 (참고)</span> <span class="tag red">조회 실패</span><h3>위성 열점을 불러오지 못했습니다</h3><p class="status-note">자료 없음 ≠ 안전. 조회 실패는 산불이 없다는 뜻이 아닙니다.</p><p class="hint">'+esc(err.message)+'</p></article>';return}
 if(seq===wsSeq&&$('#sat-panel'))$('#sat-panel').innerHTML=wsSatPanel(d);
}
