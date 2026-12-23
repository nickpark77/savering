"""상황판(v3.5.0): read-only aggregation for the default disaster dashboard.

Reuses the existing campaign/participant/approval state. It adds no mutation routes:
approval, dispatch, pause, helper assignment and arrival confirmation stay on the existing
endpoints with their role, CSRF and approval checks. Real dialing is reported, never enabled.
v4.2.0: 도착 지연 경고(표시·정렬만), 말 응답 담당자 확인 표시(표시·정렬만), 주민 상세 근거·타임라인 — 모두 읽기 전용.
"""
import json,os
from datetime import datetime,timezone
import resilience as rs
from pathlib import Path
from fastapi import Depends
CORE=None
SCORER=None   # (person,last_event_at)->(점수,[(키,설명,점수)]) — 확인 우선순위 추천의 규칙 함수
STATUS={"DRAFT":"승인 대기","APPROVED":"승인 완료 · 발신 전","RUNNING":"모의 발신 중","PAUSED":"중지됨","COMPLETE":"발신 차수 완료","CANCELLED":"취소됨"}
PRIORITY=[("HELP","도움 요청 · 배정 필요"),("OUTAGE","통신 두절 의심 · 현장 확인 우선"),("CONFLICT","기록 대조 필요"),("UNANSWERED","미응답 · 연결 실패"),
          ("DELAYED","대피 시작 · 도착 미확인"),("REVIEW","말 응답 · 담당자 확인 필요"),("IDENTITY","공동 연락처 · 대상 확인"),
          ("SUPPORTING","조력자 배정 · 지원 중"),("WAITING","발신 대기"),("DEPARTED","대피 시작 · 도착 미확인"),("RESPONDED","응답 · 대피 미확인"),("ARRIVED","도착 확인")]
RANK={k:i for i,(k,_) in enumerate(PRIORITY)}
ACTION_KEYS=("HELP","OUTAGE","CONFLICT","UNANSWERED","DELAYED","REVIEW","IDENTITY")
TOTAL_KEYS=("total","responded","departed","unanswered","waiting","help","help_unassigned","arrived","conflicts")
LEGEND="전화 응답은 대피를 ‘시작’했다는 신호일 뿐입니다. 도착은 현장 확인자가 근거를 남겨야 확인됩니다(응답 ≠ 도착)."
INTENT_LABEL={"HELP":"도움 필요","DEPARTED":"대피 시작","UNCLEAR":"모름(재확인 필요)"}

def priority(p,keys=frozenset()):
    if p["conflict"]:return "CONFLICT"
    if p["evacuation"]=="ARRIVAL_CONFIRMED":return "ARRIVED"
    if p.get("rescue_119"):return "HELP"   # v4.3: 119 이관 주민은 도착 확인 전까지 맨 위
    if p["support"] in ("REQUESTED","DECLINED"):return "HELP"   # v4.3: 직접 도움 요청이 통신 두절 의심보다 먼저
    if rs.in_outage(p,keys):return "OUTAGE"
    if p["contact"] in ("NO_ANSWER","FAILED"):return "UNANSWERED"
    if p["shared"] and p["contact"]=="RESPONDED" and not p["identity_verified"]:return "IDENTITY"
    if p["support"] in ("ASSIGNED","ACCEPTED"):return "SUPPORTING"
    if p["contact"] in ("NOT_STARTED","WAITING"):return "WAITING"
    if p["evacuation"]=="DEPARTED":return "DEPARTED"
    return "RESPONDED"

def tiles(people):
    t={"total":len(people),
       "responded":sum(p["contact"]=="RESPONDED" for p in people),
       "departed":sum(p["evacuation"] in ("DEPARTED","ARRIVAL_CONFIRMED") for p in people),
       "unanswered":sum(p["contact"] in ("NO_ANSWER","FAILED") for p in people),
       "waiting":sum(p["contact"] in ("NOT_STARTED","WAITING") for p in people),
       "help":sum(p["support"] in ("REQUESTED","ASSIGNED","ACCEPTED","DECLINED") for p in people),
       "help_unassigned":sum(p["support"] in ("REQUESTED","DECLINED") for p in people),
       "arrived":sum(p["evacuation"]=="ARRIVAL_CONFIRMED" for p in people),
       "conflicts":sum(bool(p["conflict"]) for p in people)}
    return t

def zones(people):
    z={}
    for p in people:
        r=z.setdefault(p["zone"],{"zone":p["zone"],"total":0,"responded":0,"unanswered":0,"help":0,"arrived":0})
        r["total"]+=1;r["responded"]+=p["contact"]=="RESPONDED";r["unanswered"]+=p["contact"] in ("NO_ANSWER","FAILED")
        r["help"]+=p["support"] in ("REQUESTED","ASSIGNED","ACCEPTED","DECLINED");r["arrived"]+=p["evacuation"]=="ARRIVAL_CONFIRMED"
    return sorted(z.values(),key=lambda r:(-r["help"],-r["unanswered"],r["zone"]))

CONFIG=Path(__file__).resolve().parent/"data/dashboard.json"
def _config():
    try:return json.loads(CONFIG.read_text())
    except (OSError,ValueError):return {}
def preferred_campaign():
    """Demo default for /: env EVAC_DEFAULT_CAMPAIGN, then data/dashboard.json; None if unset/unreadable."""
    v=os.environ.get("EVAC_DEFAULT_CAMPAIGN","").strip()
    if v:return v
    try:return json.loads(CONFIG.read_text()).get("default_campaign") or None
    except (OSError,ValueError,AttributeError):return None
def setting(key,env,default):
    """양의 정수 설정: 환경변수 > data/dashboard.json > 기본값."""
    for v in (os.environ.get(env,"").strip(),_config().get(key) if isinstance(_config(),dict) else None):
        try:
            n=int(v)
            if n>0:return n
        except (TypeError,ValueError):pass
    return default
def arrival_delay_minutes():
    """v4.2: '대피 시작' 뒤 도착 확인 없이 지나면 경고하는 기준(분). env EVAC_ARRIVAL_DELAY_MIN > data/dashboard.json > 30."""
    for v in (os.environ.get("EVAC_ARRIVAL_DELAY_MIN","").strip(),_config().get("arrival_delay_minutes") if isinstance(_config(),dict) else None):
        try:
            n=int(v)
            if n>0:return n
        except (TypeError,ValueError):pass
    return 30

def minutes_since(ts,ref=None):
    if not ts:return None
    try:t=datetime.fromisoformat(ts)
    except ValueError:return None
    if t.tzinfo is None:t=t.replace(tzinfo=timezone.utc)
    return max(0,int(((ref or datetime.now(timezone.utc))-t).total_seconds()//60))
def dur(m):
    """분 → 사람이 읽는 길이(분/시간/일)."""
    if m is None:return "기록 없음"
    return str(m)+"분" if m<120 else str(m//60)+"시간" if m<2880 else str(m//1440)+"일"

def permissions(role,c):
    s=c["status"]
    return {"approve":role=="approver" and s=="DRAFT","dispatch":role=="operator" and s in ("APPROVED","PAUSED"),
            "pause":role in ("operator","approver") and s=="RUNNING","retry":role=="operator" and s=="COMPLETE",
            "assign":role in ("operator","field"),"arrive":role=="field","create":role=="operator","analyze":role in ("operator","approver","field")}

def _table(db,name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None
def speech_by_person(db,cid):
    """주민 체험(/try)의 말 응답 기록(최신 1건). 표가 없으면 빈 값."""
    if not _table(db,"try_speech"):return {}
    out={}
    for r in db.execute("SELECT * FROM try_speech WHERE campaign_id=? ORDER BY created_at",(cid,)):out[r["participant_id"]]=dict(r)
    return out
def departed_at(db,cid):
    return {r[0]:r[1] for r in db.execute("SELECT participant_id,MIN(occurred_at) FROM events WHERE campaign_id=? AND kind='DTMF_1' AND participant_id IS NOT NULL GROUP BY participant_id",(cid,))}

ROW_KEYS=("id","label","contact_id","zone","area","need","shared","contact","evacuation","support","helper_id","helper_name","helper_tier","identity_verified","conflict","version","arrived_at","evidence","attempts",
          "household_id","household_label","has_mobile","has_home","home_attempts","guardian_alerts","rescue_119","rescue_119_at","esc_stage")
def households(db,cid,people):
    """v4.3 가구 목록(집 한 채 = 한 가구). 가구가 없는 주민(명단 가져오기·개인 체험)은 혼자 사는 가구로 본다."""
    by={};out=[]
    for p in people:by.setdefault(p.get("household_id") or "p:"+p["id"],[]).append(p["id"])
    known={r["id"]:dict(r) for r in db.execute("SELECT id,label,area,home_phone IS NOT NULL has_home FROM households WHERE campaign_id=? ORDER BY rowid",(cid,))} if _table(db,"households") else {}
    for hid,r in known.items():
        if hid in by:out.append(r|{"size":len(by[hid]),"member_ids":by.pop(hid)})
    for hid,ids in by.items():
        p=next(x for x in people if x["id"]==ids[0])
        out.append({"id":hid,"label":p["label"],"area":p.get("area") or "","has_home":0,"size":len(ids),"member_ids":ids})
    return out

def decorate(people,last,dep,speech,threshold):
    """우선순위 + v4.2 도착 지연·말 응답 확인 표시. 상태 값은 바꾸지 않는다(표시·정렬만)."""
    rows=[];keys=rs.outage_keys(people)
    for p in people:
        k=priority(p,keys);label=dict(PRIORITY)[k];delay=None
        if p["evacuation"]=="DEPARTED":delay=minutes_since(dep.get(p["id"]))
        if k=="DEPARTED" and delay is not None and delay>=threshold:
            k="DELAYED";label="대피 시작 · 도착 미확인 "+dur(delay)
        s=speech.get(p["id"])
        if k=="WAITING" and s:
            k="REVIEW";label="말 응답(AI: "+INTENT_LABEL.get(s["intent"],s["intent"])+") · 담당자 확인 필요"
            if s.get("household"):label="집 전화 말 응답(가구 "+INTENT_LABEL.get(s["intent"],s["intent"])+") · 담당자 확인 필요"
        if k=="IDENTITY" and p.get("household_id") and p["support"]!="NONE":label="집 전화 2번 · 누가 도움이 필요한지 확인 필요"
        if k=="HELP" and p.get("rescue_119"):label="도움 요청 · 119 구조 이관(모의)"
        elif k=="HELP" and p.get("esc_stage"):label="도움 요청 · 자동 인계 "+str(p["esc_stage"])+"단계"
        rows.append({key:p.get(key) for key in ROW_KEYS}
                    |{"priority":k,"priority_label":label,"last_event_at":last.get(p["id"]),"departed_minutes":delay,"arrival_delayed":k=="DELAYED"})
    rows.sort(key=lambda r:(RANK[r["priority"]],r["label"]))
    return rows

def board_view(db,c,u):
    """/api/dashboard/{cid} 와 /api/watch/{cid} 가 함께 쓰는 읽기 전용 집계."""
    cid=c["id"];v=CORE.data_view(db,c,u)
    meta=db.execute("SELECT mode FROM workspace_tasks WHERE campaign_id=?",(cid,)).fetchone()
    last={r[0]:r[1] for r in db.execute("SELECT participant_id,MAX(received_at) FROM events WHERE campaign_id=? AND participant_id IS NOT NULL GROUP BY participant_id",(cid,))}
    helpers=[dict(r)|{"tier_label":CORE.TIER_LABEL.get(r["tier"],"")} for r in db.execute("SELECT h.id,h.label,h.zone,h.capacity,h.tier,h.can_visit,h.area,(SELECT COUNT(*) FROM participants p JOIN campaigns cc ON p.campaign_id=cc.id WHERE p.helper_id=h.id AND p.support IN ('ASSIGNED','ACCEPTED') AND cc.status!='CANCELLED') load FROM helpers h WHERE h.org=? ORDER BY h.id",(u["org"],))]
    updated=db.execute("SELECT MAX(received_at) FROM events WHERE campaign_id=?",(cid,)).fetchone()[0]
    ai=db.execute("SELECT id,status,result_json,created_at,finished_at,model FROM agent_jobs WHERE campaign_id=? AND kind='SUPERVISE' ORDER BY created_at DESC LIMIT 1",(cid,)).fetchone()
    people=v["people"];threshold=arrival_delay_minutes()
    rows=decorate(people,last,departed_at(db,cid),speech_by_person(db,cid),threshold)
    mode=meta["mode"] if meta else "TRAINING"
    ai_view=None
    if ai and u["role"]!="helper":
        try:res=json.loads(ai["result_json"] or "{}")
        except ValueError:res={}
        ai_view={"status":ai["status"],"summary":res.get("summary"),"next_action":res.get("next_action"),"needs_human":res.get("needs_human"),"finished_at":ai["finished_at"],"model":"로컬 AI" if ai["model"] else None}
    cv=rs.coverage(people,CORE.helper_rows(db,cid),setting("vehicle_capacity","EVAC_VEHICLE_CAPACITY",10))
    hh=households(db,cid,rows)
    camp={k:c[k] for k in ("id","title","zone","destination","message","basis","status","creator","created_at","approved_by","approved_at","expires_at","hazard","scenario")}
    t=tiles(people)|{"delayed":sum(r["priority"]=="DELAYED" for r in rows),"review":sum(r["priority"]=="REVIEW" for r in rows),"households":len(hh),
       "rescue":sum(bool(p.get("rescue_119")) for p in people),"guardian":sum(bool(p.get("guardian_alerts")) for p in people)}
    return {"campaign":camp|{"status_label":STATUS.get(c["status"],c["status"])},"mode":mode,
            "mode_label":"합성 훈련" if mode=="TRAINING" else "본인 번호 시험",
            "real_dialing_enabled":False,"real_dialing_label":"실제 발신 꺼짐",
            "tiles":t,"legend":LEGEND,"people":rows,"zones":zones(people),
            "zone_coordinates":False,"helpers":helpers,"jobs":v["jobs"],"hints":v["hints"],
            "role":u["role"],"can":permissions(u["role"],c),"ai":ai_view,"updated_at":updated,
            "priority_order":[{"key":k,"label":l} for k,l in PRIORITY],
            "hazard":c["hazard"],"hazard_label":rs.HAZARDS.get(c["hazard"],c["hazard"]),"go_label":rs.GO_LABEL.get(c["hazard"],"대피 시작"),
            "households":hh,"coverage":cv,"escalation_minutes":setting("escalation_minutes","EVAC_ESCALATION_MIN",10),
            "rescues":[{"id":r["id"],"label":r["label"],"household_label":r["household_label"],"at":r["rescue_119_at"]} for r in rows if r["rescue_119"]],
            "outages":rs.outages(people,CORE.calls(db,cid)),"principles":rs.PRINCIPLES,"arrival_delay_minutes":threshold,"is_try":c.get("scenario")=="TRY"}

# ---------------- v4.2 주민 상세: 경과·지연 경고·AI 판단 근거·타임라인 (읽기 전용) ----------------
EVENT_LABEL={"DTMF_1":"전화 응답 · 1번(대피 시작)","DTMF_2":"전화 응답 · 2번(도움 요청)","NO_ANSWER":"미응답","CALL_FAILED":"연결 실패",
  "IDENTITY_REVIEW":"공동 연락처 · 응답 대상 확인 필요","RESPONSE_HELD":"기록 충돌 · 응답 보류","RETRY_QUEUED":"재확인 전화 등록(모의)",
  "ASSIGN":"조력자 배정","ACCEPT":"조력자 수락","DECLINE":"조력자 거절","COMPLETE":"지원 완료","ARRIVE":"도착 확인(현장 확인자 근거)",
  "OFFLINE":"종이 기록 접수 · 대조 대기","RESOLVE":"기록 대조 완료","VERIFY_IDENTITY":"응답 대상 확인","SPEECH_HEARD":"말 응답 · AI 의도 분류(상태 변경 없음)",
  "HOME_TO_MOBILE":"집 전화 미응답 → 휴대폰 있는 식구에게","GUARDIAN_MOCK":"보호자 알림(모의)","ESCALATED":"자동 인계(규칙)","RESCUE_119":"119 구조 이관(모의)","SIM_TIME":"모의 시간 경과(훈련)"}
CALL_KINDS=("DTMF_1","DTMF_2","NO_ANSWER","CALL_FAILED","IDENTITY_REVIEW","RESPONSE_HELD","SPEECH_HEARD")
RESULT_LABEL={"departed":"1번(대피 시작)","help":"2번(도움 요청)","no_answer":"미응답","failed":"연결 실패","speech":"말 응답"}

def person_detail(db,c,p,row=None):
    """주민 1명의 상세(읽기 전용). row는 board_view의 같은 주민 행(없으면 다시 계산)."""
    cid=c["id"];pid=p["id"];threshold=arrival_delay_minutes();home_line=CORE.is_home_line(db,p)
    events=[dict(x) for x in db.execute("SELECT * FROM events WHERE participant_id=? ORDER BY occurred_at,received_at",(pid,))]
    jobs=[dict(x)|{"channel":"HOME" if home_line else "MOBILE" if p.get("household_id") else ""} for x in db.execute("SELECT attempt,status,result,created_at,sent_at FROM jobs WHERE participant_id=? ORDER BY attempt",(pid,))]
    rep=CORE.home_rep(db,p["household_id"]) if p.get("household_id") else None
    home_jobs=[dict(x)|{"channel":"HOME"} for x in db.execute("SELECT attempt,status,result,created_at,sent_at FROM jobs WHERE participant_id=? ORDER BY attempt",(rep,))] if rep and rep!=pid else []
    guardians=[dict(x) for x in db.execute("SELECT guardian_id,reason,created_at FROM guardian_alerts WHERE participant_id=? ORDER BY created_at",(pid,))] if _table(db,"guardian_alerts") else []
    if row is None:
        people=CORE.data_view(db,c,{"org":c["org"],"role":"approver"})["people"]
        last={r[0]:r[1] for r in db.execute("SELECT participant_id,MAX(received_at) FROM events WHERE campaign_id=? AND participant_id IS NOT NULL GROUP BY participant_id",(cid,))}
        row=next((r for r in decorate(people,last,departed_at(db,cid),speech_by_person(db,cid),threshold) if r["id"]==pid),None)
    speech=speech_by_person(db,cid).get(pid)
    # 경과 시간: 현재 상태를 만든 마지막 기록 이후
    since=row["last_event_at"] if row else None
    warn=None
    if row and row["priority"]=="DELAYED":
        warn={"level":"warn","text":"대피 시작 · 도착 미확인 "+dur(row["departed_minutes"]),"detail":"대피 시작 응답 뒤 도착 확인 없이 기준 "+str(threshold)+"분이 지났습니다. 현장 확인자의 확인이 필요합니다(상태는 자동으로 바뀌지 않습니다)."}
    # AI 판단 근거 — 기록에 있는 값만
    dtmf=[e for e in events if e["kind"] in ("DTMF_1","DTMF_2")]
    if speech:
        mismatch=speech.get("rule_intent") and speech["rule_intent"]!=speech["intent"]
        needs=speech["intent"]=="UNCLEAR" or bool(mismatch) or speech["source"]!="AI"
        basis={"utterance":speech["text"],"classification":INTENT_LABEL.get(speech["intent"],speech["intent"]),
               "source":"AI(로컬)" if speech["source"]=="AI" else "규칙(키워드) — "+(speech.get("note") or "AI 결과 없음"),
               "rule":INTENT_LABEL.get(speech.get("rule_intent"),"기록 없음"),
               "needs_human":needs,"needs_reason":("AI가 '모름'으로 분류" if speech["intent"]=="UNCLEAR" else "AI와 키워드 규칙 결과가 다름" if mismatch else "AI 결과가 없어 규칙으로 분류" if speech["source"]!="AI" else "AI·규칙 결과 일치 — 최종 상태는 숫자 버튼 응답으로 확인"),
               "at":speech["created_at"]}
    elif dtmf:
        e=dtmf[-1]
        basis={"utterance":None,"classification":EVENT_LABEL[e["kind"]],"source":"숫자 버튼 응답(규칙) — AI 판단 없음","rule":None,
               "needs_human":bool(row and row["priority"] in ACTION_KEYS),"needs_reason":None,"at":e["occurred_at"]}
    else:
        basis={"utterance":None,"classification":None,"source":None,"rule":None,"needs_human":bool(row and row["priority"] in ACTION_KEYS),"needs_reason":None,"at":None}
    # 우선순위 이유 한 줄: 상황판 우선순위 + 「확인 우선순위 추천」의 규칙 요인 재사용(SCORER는 tryout.install이 넣는다 — 이 모듈은 AI 모듈을 가져오지 않는다)
    _,fs=SCORER(p|{"attempts":len(jobs)},row["last_event_at"] if row else None) if SCORER else (0,[])
    reason=(row["priority_label"] if row else "기록 없음")+(" — "+" · ".join(x[1] for x in fs) if fs else "")
    # 타임라인: 발신(작업) + 기록(이벤트)
    tl=[]
    for j in jobs+home_jobs:
        ch={"HOME":"집 전화(모의) ","MOBILE":"휴대폰(모의) "}.get(j["channel"],"모의 발신 ")
        tl.append({"at":j["created_at"],"kind":"CALL","label":ch+str(j["attempt"])+"/2회차"+(" · "+RESULT_LABEL.get(j["result"],j["result"]) if j["result"] else " · 대기"),"detail":"가구 전체에 한 통" if j["channel"]=="HOME" else ""})
    for e in events:
        if e["kind"]=="EXPORT":continue
        tl.append({"at":e["occurred_at"],"kind":e["kind"],"label":EVENT_LABEL.get(e["kind"],e["kind"]),"detail":e["detail"] or "","actor":e["actor"]})
    tl.sort(key=lambda x:x["at"] or "")
    attrs=[x for x in ((p.get("need") or None),("공동 연락처(집 전화)" if p.get("shared") else None),(p.get("area") or None),("휴대폰 있음" if p.get("has_mobile") else "휴대폰 없음 · 집 전화로만") if p.get("household_id") else None) if x]
    hh=db.execute("SELECT * FROM households WHERE id=?",(p["household_id"],)).fetchone() if p.get("household_id") else None
    return {"person":{k:p.get(k) for k in ("id","label","contact_id","zone","area","need","shared","contact","evacuation","support","helper_id","identity_verified","conflict","version","arrived_at","evidence","household_id","has_mobile","guardian_id","rescue_119","rescue_119_at","esc_stage")}|
            {"attempts":len(jobs),"priority":row["priority"] if row else None,"priority_label":row["priority_label"] if row else None,"helper_name":row["helper_name"] if row else None},
            "since":since,"since_minutes":minutes_since(since),"warning":warn,"arrival_delay_minutes":threshold,
            "basis":basis,"priority_reason":reason,"timeline":tl,"attributes":attrs,"events":list(reversed(events)),
            "household":{"id":hh["id"],"label":hh["label"],"has_home":hh["home_phone"] is not None} if hh else None,
            "guardian_alerts":[g|{"reason_label":CORE.GUARDIAN_REASON.get(g["reason"],g["reason"])} for g in guardians],
            "escalation":{"stage":p.get("esc_stage") or 0,"rescue_119":bool(p.get("rescue_119")),"rescue_119_at":p.get("rescue_119_at"),"minutes":setting("escalation_minutes","EVAC_ESCALATION_MIN",10)}}

def install(app,core):
    global CORE
    CORE=core
    import integrations
    @app.get("/api/dashboard",tags=["dashboard"],summary="상황판 캠페인 목록(읽기 전용)")
    def listing(u=Depends(core.user)):
        with core.db() as db:
            rows=[dict(r) for r in db.execute("SELECT c.id,c.title,c.status,c.created_at,c.hazard,c.scenario,COALESCE(w.mode,'TRAINING') mode,(SELECT COUNT(*) FROM participants p WHERE p.campaign_id=c.id) total FROM campaigns c LEFT JOIN workspace_tasks w ON w.campaign_id=c.id WHERE c.org=? ORDER BY c.created_at DESC",(u["org"],))]
            stats={r[0]:dict(zip(TOTAL_KEYS,r[1:])) for r in db.execute("""SELECT p.campaign_id,COUNT(*),SUM(p.contact='RESPONDED'),SUM(p.evacuation IN ('DEPARTED','ARRIVAL_CONFIRMED')),
              SUM(p.contact IN ('NO_ANSWER','FAILED')),SUM(p.contact IN ('NOT_STARTED','WAITING')),SUM(p.support IN ('REQUESTED','ASSIGNED','ACCEPTED','DECLINED')),
              SUM(p.support IN ('REQUESTED','DECLINED')),SUM(p.evacuation='ARRIVAL_CONFIRMED'),SUM(p.conflict)
              FROM participants p JOIN campaigns c ON c.id=p.campaign_id WHERE c.org=? GROUP BY p.campaign_id""",(u["org"],))}
        for r in rows:
            r["status_label"]=STATUS.get(r["status"],r["status"]);r["hazard_label"]=rs.HAZARDS.get(r["hazard"],r["hazard"]);r["tiles"]=stats.get(r["id"],dict.fromkeys(TOTAL_KEYS,0))
        totals={k:sum(r["tiles"][k] or 0 for r in rows) for k in TOTAL_KEYS}
        preferred=preferred_campaign()
        default=preferred if any(r["id"]==preferred for r in rows) else next((r["id"] for r in rows if r["total"]>0),rows[0]["id"] if rows else None)
        redirects={k:v for k,v in (_config().get("redirects") or {}).items() if any(r["id"]==v for r in rows)}   # 옛 시연 주소(?c=) → 같은 시연의 최신판
        return {"campaigns":rows,"default_id":default,"redirects":redirects,"role":u["role"],"real_dialing_enabled":False,"totals":totals,"campaign_count":len(rows),
                "phone_state":integrations.readiness()["phone_state"]}
    @app.get("/api/dashboard/{cid}",tags=["dashboard"],summary="상황판 집계(읽기 전용) · 응답 ≠ 도착")
    def board(cid:str,u=Depends(core.user)):
        with core.db() as db:
            c=core.campaign(db,cid,u)
            return board_view(db,c,u)
    @app.get("/api/dashboard/{cid}/people/{pid}",tags=["dashboard"],summary="주민 상세(읽기 전용) · 경과·도착 지연·AI 판단 근거·타임라인")
    def person(cid:str,pid:str,u=Depends(core.user)):
        with core.db() as db:
            c,p=core.person(db,cid,pid,u)
            return person_detail(db,c,p)
