"""v4.2.0 「주민이 되어 보기」(/try) · 「함께 보기」(/watch).

- /try: 로그인 없이 휴대폰에서 체험 전용 합성 캠페인(「주민 체험 · 심사위원」, 슬롯 최대 30명)의 주민 한 명이 되어
  모의 확인 전화를 받는다. 숫자 버튼 응답은 기존 모의 응답 경로(app.call_result)를 그대로 쓴다.
  말 응답(문장 고르기·짧은 입력)은 기존 의도 분류기(assistant.INTENT_SYS·model_call, 실패·지연 시 키워드 규칙)로 분류만 하고
  주민 상태는 바꾸지 않는다(AI 분류만으로 상태 변경 없음). 실제 통화 경로와 같은 확인 문구로 숫자 버튼을 다시 받는다.
- /watch: 보기 전용. 시연 기본 캠페인과 체험 캠페인 두 개만 읽기 전용으로 보여 준다(상태를 바꾸는 경로 없음).
- 실제 전화·실제 개인정보 없음. 전화번호 형태 입력은 거부한다.
"""
import os,re,time,json,secrets,threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor,TimeoutError as FutTimeout
from datetime import datetime,timezone,timedelta
from typing import Literal
from fastapi import Depends,HTTPException,Request
from fastapi.responses import FileResponse,JSONResponse,Response
from pydantic import BaseModel,Field

CORE=None
ORG="demo"
TITLE="주민 체험 · 심사위원"
SLOTS=int(os.environ.get("EVAC_TRY_SLOTS","30"))
IDLE_MIN=int(os.environ.get("EVAC_TRY_IDLE_MIN","15"))          # 이 시간 동안 움직임 없는 슬롯은 새 체험자에게 다시 배정
AI_TIMEOUT=float(os.environ.get("EVAC_TRY_AI_TIMEOUT","3"))      # 넘기면 키워드 규칙 결과(2026-11-21: 12→3초, 전화 정적 방지)
CALLER="세이브링 · ○○군 재난안전"
PUBLIC=os.environ.get("EVAC_PUBLIC_BASE","https://saver.jinusinter.com").rstrip("/")
KST=timezone(timedelta(hours=9))
POOL=ThreadPoolExecutor(max_workers=2,thread_name_prefix="try-intent")
LOCK=threading.Lock()
HITS={}                     # ip -> deque[timestamp] (단일 프로세스 메모리)
RATE_ALL=int(os.environ.get("EVAC_TRY_RATE","40"))      # IP별 분당 체험 요청(같은 와이파이의 여러 심사위원 고려)
RATE_SPEECH=int(os.environ.get("EVAC_TRY_RATE_SPEECH","20"))
PHRASES=["다리가 불편해서 못 나가요","혼자서는 못 나가요, 좀 와 주세요","아들이 데리러 온대요","옆집은 벌써 다 나갔다던데요",
         "뭐라고요? 잘 안 들려요","벌써 마을회관에 와 있어요","짐 챙겨서 나가는 중이에요","조금 있다가 나갈게요"]
# integrations.py 실제 통화 경로(말 응답 → 숫자 버튼 확인)와 같은 확인 문구
CONFIRM={"HELP":"도움이 필요하다는 말씀으로 이해했습니다. 맞으면 2번을 눌러 주세요. 대피를 시작했다면 1번을 눌러 주세요.",
         "DEPARTED":"대피를 시작했다는 말씀으로 이해했습니다. 맞으면 1번을 눌러 주세요. 도움이 필요하면 2번을 눌러 주세요."}
CONFIRM_DEFAULT="정확히 확인하겠습니다. 대피 시작은 1번, 도움 요청은 2번을 눌러 주세요."
# v4.3 집 전화(3인 가구) 체험
HOMES=int(os.environ.get("EVAC_TRY_HOMES","10"))
HOME_PHRASES=["남편은 나갔는데 나는 못 나가요","다 같이 나가는 중이에요","할머니가 거동을 못 하세요","아들이 차로 데리러 온대요","뭐라고요? 잘 안 들려요"]
HOME_CONFIRM={"HELP":"도움이 필요한 분이 계시다는 말씀으로 이해했습니다. 맞으면 2번을 눌러 주세요. 모두 대피를 시작하셨다면 1번을 눌러 주세요.",
              "DEPARTED":"모두 대피를 시작하셨다는 말씀으로 이해했습니다. 맞으면 1번을 눌러 주세요. 한 분이라도 도움이 필요하면 2번을 눌러 주세요."}
HOME_CONFIRM_DEFAULT="정확히 확인하겠습니다. 모두 대피를 시작하셨으면 1번, 한 분이라도 도움이 필요하시면 2번을 눌러 주세요."
# 일부만 나갔다는 말(「남편은 나갔는데 나는 못 나가요」) — AI 지시문은 그대로 두고 규칙으로 가구 판단
PARTIAL=re.compile(r"(나갔|나왔|갔|피했|떠났)[^.?!]{0,6}(는데|지만|고)\s*[^.?!]{0,12}(나는|저는|난|전|못|안 |아직|혼자)")
RETRY_RULE="받지 않은 주민에게는 담당자가 재확인 전화를 한 번 더 걸 수 있습니다(1인당 총 2회까지). 2회 모두 닿지 않으면 더 걸지 않고 현장 확인으로 넘깁니다."
PHONE=re.compile(r"\d{6,}")
PHONE_SHAPE=re.compile(r"(0\d{1,2}|\+?82)[\s.\-]*\d{3,4}[\s.\-]*\d{4}")

def now():return datetime.now(timezone.utc).isoformat()
def fail(code,msg):raise HTTPException(code,msg)

def initialize(core):
    global CORE
    CORE=core
    with core.db() as db:
        db.execute("CREATE TABLE IF NOT EXISTS try_slots(token TEXT PRIMARY KEY,campaign_id TEXT NOT NULL,participant_id TEXT NOT NULL UNIQUE,created_at TEXT NOT NULL,last_seen TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS try_speech(id TEXT PRIMARY KEY,campaign_id TEXT NOT NULL,participant_id TEXT NOT NULL,text TEXT NOT NULL,intent TEXT NOT NULL,rule_intent TEXT,source TEXT NOT NULL,model TEXT,duration REAL,note TEXT,created_at TEXT NOT NULL)")
        if "household" not in {r[1] for r in db.execute("PRAGMA table_info(try_speech)")}:db.execute("ALTER TABLE try_speech ADD COLUMN household INTEGER NOT NULL DEFAULT 0")

# ---------------- 체험 캠페인 ----------------
def find(db):
    r=db.execute("SELECT * FROM campaigns WHERE org=? AND scenario='TRY' AND status!='CANCELLED' ORDER BY created_at DESC LIMIT 1",(ORG,)).fetchone()
    return dict(r) if r else None

def _approve(db,cid):
    """체험 전용 자동 승인: 생성자(try-system)와 승인자(try-approver) 분리, 24시간 유효 — 매일 초기화 때 다시 승인."""
    c=dict(db.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone())
    h=CORE.snapshot(db,c)
    db.execute("UPDATE campaigns SET status='RUNNING',approved_by='try-approver',approved_at=?,expires_at=?,snapshot_hash=? WHERE id=?",
               (now(),(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(),h,cid))
    CORE.audit(db,cid,"APPROVED","try-approver","주민 체험 전용 자동 승인 · 합성 슬롯 "+str(SLOTS)+"명 · 24시간 유효 · 실제 전화 없음")

def create(db):
    cid=CORE.uid("cmp")
    msg="[모의 훈련] 가람마을 대피 확인 안내입니다. 가람마을 훈련 대피소로 이동을 시작하셨다면 1번, 도움이 필요하시면 2번을 눌러 주세요. 실제 재난 지시가 아닌 훈련입니다."
    db.execute("INSERT INTO campaigns(id,org,title,zone,destination,message,basis,creator,created_at,hazard,scenario) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
               (cid,ORG,TITLE,"훈련 가람마을","가람마을 훈련 대피소",msg,"주민 체험용 합성자료 · 실제 주민 아님","try-system",now(),"WILDFIRE","TRY"))
    for i in range(1,SLOTS+1):
        db.execute("INSERT INTO participants(id,campaign_id,label,contact_id,zone,need,shared,area) VALUES(?,?,?,?,?,?,?,?)",
                   (CORE.uid("p"),cid,f"체험 주민 {i:02}",f"SIM-{9000+i:04}","훈련 가람마을",["","보행 지원","안내 지원","","연락 확인"][i%5],0,f"{(i-1)%4+1}반"))
    for k in range(1,HOMES+1):   # v4.3 집 전화 체험용 3인 가구(첫 두 식구는 집 전화로만, 셋째는 휴대폰)
        hid=CORE.uid("hh");area=f"{(k-1)%4+1}반";home=f"SIM-{9100+k:04}"
        db.execute("INSERT INTO households(id,campaign_id,label,area,home_phone,guardian_id) VALUES(?,?,?,?,?,?)",(hid,cid,f"체험 가구 {k:02}",area,home,f"SIM-G{9100+k:04}"))
        for m in (1,2,3):
            db.execute("INSERT INTO participants(id,campaign_id,label,contact_id,zone,need,shared,area,household_id,has_mobile,guardian_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (CORE.uid("p"),cid,f"체험 가구 {k:02}-{m}",home if m<3 else f"SIM-{9200+k*3:04}","훈련 가람마을","보행 지원" if m==1 else "",1,area,hid,int(m==3),f"SIM-G{9100+k:04}"))
    CORE.audit(db,cid,"CAMPAIGN_CREATED","try-system","주민 체험 합성 슬롯 "+str(SLOTS)+"명 + 집 전화 체험 3인 가구 "+str(HOMES)+"곳 · 실제 전화번호 없음")
    _approve(db,cid)
    return cid

def clean_person(db,pid):
    p=db.execute("SELECT household_id FROM participants WHERE id=?",(pid,)).fetchone()
    for (m,) in (db.execute("SELECT id FROM participants WHERE household_id=? AND id!=?",(p[0],pid)).fetchall() if p and p[0] else []):_clean(db,m)   # 집 전화 체험: 식구 모두
    _clean(db,pid)
def _clean(db,pid):
    for t in ("jobs","events","conflicts","try_speech","try_slots","guardian_alerts"):
        db.execute(f"DELETE FROM {t} WHERE participant_id=?",(pid,))
    db.execute("UPDATE participants SET contact='NOT_STARTED',evacuation='UNCONFIRMED',support='NONE',helper_id=NULL,identity_verified=0,conflict=0,version=version+1,arrived_at=NULL,evidence=NULL,rescue_119=0,rescue_119_at=NULL,esc_stage=0,esc_since=NULL WHERE id=?",(pid,))

def reset(db,cid,actor,why):
    for (pid,) in db.execute("SELECT id FROM participants WHERE campaign_id=?",(cid,)).fetchall():clean_person(db,pid)
    db.execute("DELETE FROM events WHERE campaign_id=?",(cid,))
    db.execute("DELETE FROM assistant_runs WHERE campaign_id=?",(cid,)) if CORE_TABLE(db,"assistant_runs") else None
    _approve(db,cid)
    CORE.audit(db,cid,"TRY_RESET",actor,why)

def CORE_TABLE(db,name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None

def ensure(db):
    """체험 캠페인을 준비한다. 날짜(한국 시각)가 바뀌었거나 승인이 만료되면 자동 초기화."""
    c=find(db)
    if c and not db.execute("SELECT 1 FROM households WHERE campaign_id=?",(c["id"],)).fetchone():   # v4.3: 집 전화 체험 가구가 없는 이전 체험 캠페인은 새로 만든다
        db.execute("UPDATE campaigns SET status='CANCELLED' WHERE id=?",(c["id"],))
        db.execute("UPDATE jobs SET status='CANCELLED' WHERE campaign_id=? AND status='PENDING'",(c["id"],))
        CORE.audit(db,c["id"],"CANCELLED","try-system","v4.3 집 전화 체험 가구를 넣은 새 체험 캠페인으로 교체")
        c=None
    if not c:return find_after(db,create(db))
    day=lambda s:datetime.fromisoformat(s).astimezone(KST).date() if s else None
    if day(c["approved_at"])!=datetime.now(KST).date() or not c["expires_at"] or c["expires_at"]<now():
        reset(db,c["id"],"try-system","매일 자동 초기화(한국 시각 날짜 변경)")
        c=find(db)
    return c
def find_after(db,cid):return dict(db.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone())

# ---------------- 요청 제한 · 입력 검사 ----------------
def client_ip(req):return (req.client.host if req.client else "?")
def limit(req,kind="all"):
    ip=client_ip(req);t=time.time()
    with LOCK:
        for key,cap in ((ip+"|all",RATE_ALL),)+(((ip+"|speech",RATE_SPEECH),) if kind=="speech" else ()):
            q=HITS.setdefault(key,deque())
            while q and q[0]<t-60:q.popleft()
            if len(q)>=cap:raise HTTPException(429,"요청이 너무 잦습니다. 1분 뒤에 다시 시도해 주세요.")
            q.append(t)
        if len(HITS)>5000:HITS.clear()

def check_text(text):
    t=(text or "").strip()
    if len(t)<1:fail(422,"문장을 고르거나 입력해 주세요.")
    if len(t)>60:fail(422,"60자 이하로 입력해 주세요.")
    flat=re.sub(r"[\s.\-()]","",t)
    if PHONE.search(flat) or PHONE_SHAPE.search(t):fail(422,"전화번호나 긴 숫자는 입력할 수 없습니다. 실제 개인정보를 넣지 마세요.")
    return t

# ---------------- 슬롯 ----------------
def is_home(req):return req.query_params.get("home")=="1"
def cookie(req):return "evac_try_home" if is_home(req) else "evac_try"
def slot(db,req,create_new=True):
    c=ensure(db);token=req.cookies.get(cookie(req),"");home=is_home(req)
    kind="p.household_id IS NOT NULL AND p.has_mobile=0 AND p.label LIKE '%-1'" if home else "p.household_id IS NULL"
    s=db.execute("SELECT * FROM try_slots WHERE token=? AND campaign_id=?",(token,c["id"])).fetchone() if token else None
    if s:
        db.execute("UPDATE try_slots SET last_seen=? WHERE token=?",(now(),token))
        return c,dict(db.execute("SELECT * FROM participants WHERE id=?",(s["participant_id"],)).fetchone()),token,False
    if not create_new:return c,None,None,False
    free=db.execute("SELECT p.* FROM participants p WHERE p.campaign_id=? AND "+kind+" AND p.id NOT IN (SELECT participant_id FROM try_slots WHERE campaign_id=?) ORDER BY p.label LIMIT 1",(c["id"],c["id"])).fetchone()
    if free and db.execute("SELECT COUNT(*) FROM jobs WHERE participant_id=?",(free["id"],)).fetchone()[0]:clean_person(db,free["id"])
    if not free:
        old=db.execute("SELECT s.* FROM try_slots s JOIN participants p ON p.id=s.participant_id WHERE s.campaign_id=? AND s.last_seen<? AND "+kind+" ORDER BY s.last_seen LIMIT 1",(c["id"],(datetime.now(timezone.utc)-timedelta(minutes=IDLE_MIN)).isoformat())).fetchone()
        if not old:fail(409,"체험 자리 "+str(HOMES if home else SLOTS)+"개가 모두 사용 중입니다. 잠시 후 다시 시도해 주세요.")
        clean_person(db,old["participant_id"])
        free=db.execute("SELECT * FROM participants WHERE id=?",(old["participant_id"],)).fetchone()
        CORE.audit(db,c["id"],"TRY_SLOT_RECYCLED","try-system",free["label"]+" · "+str(IDLE_MIN)+"분 이상 움직임 없는 체험 자리 정리",free["id"])
    token=secrets.token_urlsafe(24)
    db.execute("INSERT INTO try_slots VALUES(?,?,?,?,?)",(token,c["id"],free["id"],now(),now()))
    return c,dict(db.execute("SELECT * FROM participants WHERE id=?",(free["id"],)).fetchone()),token,True

def state(db,c,p):
    jobs=[dict(j) for j in db.execute("SELECT attempt,result FROM jobs WHERE participant_id=? ORDER BY attempt",(p["id"],))]
    sp=db.execute("SELECT text,intent,rule_intent,source FROM try_speech WHERE participant_id=? ORDER BY created_at DESC LIMIT 1",(p["id"],)).fetchone()
    last=jobs[-1]["result"] if jobs else None
    hh=db.execute("SELECT * FROM households WHERE id=?",(p["household_id"],)).fetchone() if p.get("household_id") else None
    home={}
    if hh:
        ms=[dict(m) for m in db.execute("SELECT label,contact,evacuation,support,has_mobile FROM participants WHERE household_id=? ORDER BY label",(hh["id"],))]
        home={"home":True,"household":hh["label"],"members":ms,"script":"[모의 훈련] 가람마을 대피 확인 안내입니다. "+CORE.HOME_SCRIPT+" 실제 재난 지시가 아닌 훈련입니다.",
              "phrases":HOME_PHRASES,"retry_rule":"집 전화를 받지 않으면 휴대폰이 있는 식구에게 한 명씩 겁니다(집 전화 최대 2회 · 휴대폰 각 최대 2회). 모두 닿지 않으면 보호자 알림(모의)을 남기고 현장 확인으로 넘깁니다."}
    return {"name":p["label"],"home":False,"campaign_id":c["id"],"campaign_title":c["title"],"caller":CALLER,"script":c["message"],"destination":c["destination"],
            "contact":p["contact"],"evacuation":p["evacuation"],"support":p["support"],"attempts":len(jobs),"max_attempts":2,
            "last_result":last,"can_call_again":bool(jobs) and last=="no_answer" and len(jobs)<2,"exhausted":len(jobs)>=2 and last=="no_answer",
            "speech":dict(sp) if sp else None,"phrases":PHRASES,"retry_rule":RETRY_RULE,"training":"합성 훈련 자료 · 실제 주민 아님"}|home

def open_call(db,c,p):
    """이번 통화의 모의 발신 작업. 마지막 통화가 미응답이면 새 회차(1인당 총 2회)."""
    j=db.execute("SELECT * FROM jobs WHERE participant_id=? ORDER BY attempt DESC LIMIT 1",(p["id"],)).fetchone()
    if j and j["result"]!="no_answer":return dict(j)
    n=(j["attempt"] if j else 0)+1
    if n>2:fail(409,"1인당 총 2회 시도 한도에 도달했습니다. 현장 확인으로 넘겨 주세요.")
    jid=CORE.uid("job")
    if n==2:CORE.audit(db,c["id"],"RETRY_QUEUED","try-system",p["label"]+" 1명 · 주민 체험 · 담당자 재확인 전화 시연 · 2/2회차 · 모의 발신",p["id"])
    db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)",(jid,c["id"],p["id"],n,"DONE",None,now(),now()))
    return dict(db.execute("SELECT * FROM jobs WHERE id=?",(jid,)).fetchone())

def classify(text):
    """기존 의도 분류기: 로컬 AI(assistant.INTENT_SYS) → 실패·지연·꺼짐 시 키워드 규칙."""
    import assistant
    rule=assistant.intent_fallback(text)
    if os.environ.get("EVAC_TRY_AI","1")!="1":
        return {"intent":rule["intent"],"rule_intent":rule["intent"],"source":"RULE","model":None,"duration":None,"note":"AI 꺼짐(시험 설정)"}
    t=time.monotonic()
    fut=POOL.submit(assistant.model_call,assistant.INTENT_SYS,{"task_type":"SPEECH","untrusted_speech":text},assistant.IntentOut,40)
    try:
        out,d,m=fut.result(timeout=AI_TIMEOUT)
        return {"intent":out["intent"],"rule_intent":rule["intent"],"source":"AI","model":m,"duration":d,"note":None}
    except FutTimeout:
        return {"intent":rule["intent"],"rule_intent":rule["intent"],"source":"RULE","model":None,"duration":round(time.monotonic()-t,2),"note":"AI "+str(int(AI_TIMEOUT))+"초 초과 — 키워드 규칙"}
    except Exception as e:
        return {"intent":rule["intent"],"rule_intent":rule["intent"],"source":"RULE","model":None,"duration":round(time.monotonic()-t,2),"note":"AI 오류("+type(e).__name__+") — 키워드 규칙"}

def board_rank(db,c,pid):
    """응답 뒤 상황판에서 이 주민이 어디에 있는지(읽기 전용 집계 재사용)."""
    import dashboard
    v=dashboard.board_view(db,c,{"org":ORG,"role":"approver"})
    for i,r in enumerate(v["people"]):
        if r["id"]==pid:return {"position":i+1,"total":len(v["people"]),"priority":r["priority"],"priority_label":r["priority_label"],
                                "group":"조치 필요" if r["priority"] in dashboard.ACTION_KEYS else "도착 확인" if r["priority"]=="ARRIVED" else "대피 중" if r["priority"] in ("DEPARTED","RESPONDED","SUPPORTING") else "발신 전·대기"}
    return None

class Respond(BaseModel):
    kind:Literal["departed","help","no_answer"]
class Speech(BaseModel):
    text:str=Field(default="",max_length=200)
    phrase:int|None=Field(default=None,ge=0,le=20)

def noindex(r):
    r.headers["X-Robots-Tag"]="noindex, nofollow";return r

# ---------------- 보기 전용(함께 보기) ----------------
def watch_ids(db):
    import dashboard
    ids=[]
    pref=dashboard.preferred_campaign()
    if pref and db.execute("SELECT 1 FROM campaigns WHERE id=? AND org=?",(pref,ORG)).fetchone():ids.append(("demo",pref))
    else:
        r=db.execute("SELECT c.id FROM campaigns c WHERE c.org=? AND c.scenario!='TRY' AND EXISTS(SELECT 1 FROM participants p WHERE p.campaign_id=c.id) ORDER BY c.created_at DESC LIMIT 1",(ORG,)).fetchone()
        if r:ids.append(("demo",r[0]))
    ids.append(("try",ensure(db)["id"]))
    return ids

WATCH_KEYS=("id","label","zone","area","need","shared","contact","evacuation","support","helper_name","helper_tier","conflict","arrived_at","attempts","priority","priority_label","last_event_at","departed_minutes","arrival_delayed",
            "household_id","household_label","has_mobile","has_home","home_attempts","guardian_alerts","rescue_119","rescue_119_at","esc_stage")
def watch_board(db,c):
    import dashboard
    v=dashboard.board_view(db,c,{"org":ORG,"role":"approver"})
    return {"campaign":{k:v["campaign"][k] for k in ("id","title","zone","destination","status","status_label","scenario")},"tiles":v["tiles"],"legend":v["legend"],
            "people":[{k:r.get(k) for k in WATCH_KEYS} for r in v["people"]],"outages":[{k:o[k] for k in ("label","reason","open")} for o in v["outages"]],
            "households":v["households"],"coverage":v["coverage"],"rescues":v["rescues"],"escalation_minutes":v["escalation_minutes"],
            "principles":v["principles"],"updated_at":v["updated_at"],"go_label":v["go_label"],"hazard_label":v["hazard_label"],
            "arrival_delay_minutes":v["arrival_delay_minutes"],"is_try":v["is_try"],"real_dialing_label":v["real_dialing_label"],"read_only":True}

def install(app,core):
    global CORE
    CORE=core
    root=core.ROOT
    import assistant,dashboard
    dashboard.SCORER=assistant.score   # 주민 상세의 우선순위 이유 = 확인 우선순위 추천 규칙 요인
    @app.get("/try",include_in_schema=False)
    def try_page():return noindex(FileResponse(root/"static/try.html"))
    @app.get("/watch",include_in_schema=False)
    def watch_page():return noindex(FileResponse(root/"static/watch.html"))

    def answer(fn):
        def wrap(req:Request,*a):
            with core.db() as db:
                c,p,token,new=slot(db,req)
                out=fn(db,c,p,*a)
                out["state"]=state(db,c,dict(db.execute("SELECT * FROM participants WHERE id=?",(p["id"],)).fetchone()))
            r=noindex(JSONResponse(out))
            if new:r.set_cookie(cookie(req),token,httponly=True,samesite="lax",max_age=86400)
            return r
        return wrap

    @app.post("/api/try/session",tags=["try"],summary="주민 체험 자리 배정(쿠키) · 로그인 없음 · 합성 주민")
    def session(req:Request):
        limit(req)
        return answer(lambda db,c,p:{"ok":True})(req)

    @app.get("/api/try/me",tags=["try"],summary="내 체험 상태(배정 전이면 assigned=false)")
    def me(req:Request):
        with core.db() as db:
            c,p,_,_=slot(db,req,create_new=False)
            return noindex(JSONResponse({"assigned":bool(p),"state":state(db,c,p) if p else None,"caller":CALLER,"phrases":HOME_PHRASES if is_home(req) else PHRASES,"retry_rule":RETRY_RULE}))

    @app.post("/api/try/respond",tags=["try"],summary="숫자 버튼 응답(1 대피 시작 · 2 도움 요청) 또는 받지 않기 — 기존 모의 응답 경로")
    def respond(b:Respond,req:Request):
        limit(req)
        def fn(db,c,p):
            j=open_call(db,c,p)
            if b.kind=="no_answer" and j["result"] not in (None,"no_answer"):fail(409,"이미 받은 전화입니다.")
            db.execute("UPDATE jobs SET result=? WHERE id=?",(b.kind if b.kind!="no_answer" else "no_answer",j["id"]))
            if core.is_home_line(db,p):core.home_result(db,c,p["household_id"],b.kind,j["attempt"],"try-"+secrets.token_hex(8),"try-resident")   # v4.3 집 전화: 가구 단위
            else:core.call_result(db,c,p,b.kind,"try-"+secrets.token_hex(8),"try-resident")
            return {"ok":True,"kind":b.kind,"board":board_rank(db,c,p["id"])}
        return answer(fn)(req)

    @app.post("/api/try/speech",tags=["try"],summary="말 응답(문장 고르기·60자 이내 입력) — 의도 분류만, 상태 변경 없음")
    def speech(b:Speech,req:Request):
        limit(req,"speech")
        ph=HOME_PHRASES if is_home(req) else PHRASES
        text=ph[b.phrase] if b.phrase is not None and b.phrase<len(ph) else check_text(b.text)
        with core.db() as db:   # 자리·통화 회차 확인(분류 전)
            c,p,_,_=slot(db,req,create_new=False)
            if not p:fail(409,"먼저 체험 자리를 받아 주세요.")
            j=db.execute("SELECT attempt,result FROM jobs WHERE participant_id=? ORDER BY attempt DESC LIMIT 1",(p["id"],)).fetchone()
            if j and j["result"]=="no_answer" and j["attempt"]>=2:fail(409,"1인당 총 2회 시도 한도에 도달했습니다. 현장 확인으로 넘겨 주세요.")
            recent=db.execute("SELECT created_at FROM try_speech WHERE participant_id=? ORDER BY created_at DESC LIMIT 1",(p["id"],)).fetchone()
            if recent and datetime.fromisoformat(recent[0])>datetime.now(timezone.utc)-timedelta(seconds=2):fail(429,"잠시 후 다시 말씀해 주세요.")
        res=classify(text)   # DB 잠금 밖에서 분류
        partial=bool(p.get("household_id")) and bool(PARTIAL.search(text))
        if partial:   # 일부만 나갔다: AI 또는 키워드 규칙이 HELP면 가구 HELP, 아니면 UNCLEAR — 어느 쪽이든 담당자 확인
            res=res|{"intent":"HELP" if "HELP" in (res["intent"],res["rule_intent"]) else "UNCLEAR","note":((res["note"]+" · ") if res["note"] else "")+"일부 식구만 대피 — 가구 규칙 적용"}
        def fn(db,c,p):
            j=open_call(db,c,p)
            if not j["result"]:db.execute("UPDATE jobs SET result='speech' WHERE id=?",(j["id"],))
            home=core.is_home_line(db,p)
            mismatch=res["rule_intent"]!=res["intent"]
            for m in ([x["id"] for x in core.members(db,p["household_id"])] if home else [p["id"]]):
                db.execute("INSERT INTO try_speech(id,campaign_id,participant_id,text,intent,rule_intent,source,model,duration,note,created_at,household) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(core.uid("sp"),c["id"],m,text,res["intent"],res["rule_intent"],res["source"],res["model"],res["duration"],res["note"],now(),int(home)))
                core.audit(db,c["id"],"SPEECH_HEARD","try-resident",("집 전화 · " if home else "")+
                    ("AI" if res["source"]=="AI" else "키워드 규칙")+" 분류: "+{"HELP":"도움 필요","DEPARTED":"대피 시작","UNCLEAR":"모름(재확인 필요)"}[res["intent"]]
                    +(" · 일부 식구만 대피 → 가구 판단 · 담당자 확인 필요" if partial else "")+(" · 규칙과 다름" if mismatch else "")+" · 숫자 버튼 확인 전 상태 변경 없음",m)
            needs=res["intent"]=="UNCLEAR" or mismatch or res["source"]!="AI" or partial
            return {"ok":True,"text":text,"intent":res["intent"],"rule_intent":res["rule_intent"],"source":res["source"],"model":"로컬 AI" if res["model"] else None,"duration":res["duration"],"note":res["note"],
                    "needs_human":needs,"partial":partial,"confirm":(HOME_CONFIRM.get(res["intent"],HOME_CONFIRM_DEFAULT) if home else CONFIRM.get(res["intent"],CONFIRM_DEFAULT)),"board":board_rank(db,c,p["id"])}
        return answer(fn)(req)

    @app.post("/api/try/restart",tags=["try"],summary="내 체험 자리만 처음 상태로(다시 체험하기)")
    def restart(req:Request):
        limit(req)
        def fn(db,c,p):
            clean_person(db,p["id"])
            db.execute("INSERT INTO try_slots VALUES(?,?,?,?,?)",(req.cookies.get(cookie(req)),c["id"],p["id"],now(),now()))
            return {"ok":True}
        return answer(fn)(req)

    @app.post("/api/try/reset",tags=["try"],summary="체험 캠페인 전체 초기화(운영 담당자·CSRF)")
    def reset_all(u=Depends(core.user)):
        core.roles(u,"operator")
        with core.db() as db:
            c=ensure(db)
            if c["org"]!=u["org"]:fail(404,"캠페인을 찾을 수 없습니다.")
            reset(db,c["id"],u["actor"],"운영 담당자 초기화")
        return {"ok":True,"campaign_id":c["id"]}

    @app.get("/api/watch",tags=["watch"],summary="함께 보기: 공개 탭 목록(시연 기본 캠페인 + 주민 체험) · 읽기 전용")
    def watch_list():
        with core.db() as db:
            out=[]
            for kind,cid in watch_ids(db):
                c=db.execute("SELECT id,title,status FROM campaigns WHERE id=?",(cid,)).fetchone()
                out.append({"id":c["id"],"title":c["title"],"kind":kind,"label":"주민 체험" if kind=="try" else "시연 훈련"})
        return noindex(JSONResponse({"tabs":out,"training":"합성 훈련 자료 · 실제 주민 아님","read_only":True}))

    def allowed(db,cid):
        if cid not in [x[1] for x in watch_ids(db)]:fail(404,"함께 보기에서 볼 수 없는 캠페인입니다.")
        return dict(db.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone())

    @app.get("/api/watch/{cid}",tags=["watch"],summary="함께 보기: 상황판 집계(읽기 전용)")
    def watch_one(cid:str):
        with core.db() as db:return noindex(JSONResponse(watch_board(db,allowed(db,cid))))

    @app.get("/api/watch/{cid}/people/{pid}",tags=["watch"],summary="함께 보기: 주민 상세(읽기 전용)")
    def watch_person(cid:str,pid:str):
        import dashboard
        with core.db() as db:
            c=allowed(db,cid)
            p=db.execute("SELECT * FROM participants WHERE id=? AND campaign_id=?",(pid,cid)).fetchone()
            if not p:fail(404,"대상자를 찾을 수 없습니다.")
            d=dashboard.person_detail(db,c,dict(p))
            d.pop("events",None)
            for x in d["timeline"]:x.pop("actor",None)
            return noindex(JSONResponse(d))

