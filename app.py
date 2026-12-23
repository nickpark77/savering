"""세이브링(SaveRing) — AI 기반 산불 고령 주민 대피 확인 서비스. Synthetic-only, transactional training service."""
import sys, integrations, workspace, resilience
import os, re, json, sqlite3, hashlib, secrets, time, threading, csv, io, logging
from pathlib import Path
from contextlib import contextmanager, asynccontextmanager
from datetime import datetime, timezone, timedelta
from typing import Literal
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get("EVAC_DB",str(ROOT/"data/evac.sqlite3")))
STOP=threading.Event()
WORKER={"last_tick":None,"error":None}
ROLES={"operator":"운영 담당자","approver":"승인 책임자","field":"현장 확인자","helper":"조력자 01"}
def now(): return datetime.now(timezone.utc).isoformat()
def uid(prefix): return prefix+"_"+secrets.token_hex(8)
def fail(code,msg): raise HTTPException(code,msg)

@contextmanager
def db():
    con=sqlite3.connect(DB,timeout=20)
    con.row_factory=sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally: con.close()

def initialize():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(DB) as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript((ROOT/"schema.sql").read_text())
        cols=lambda t:{r[1] for r in con.execute(f"PRAGMA table_info({t})")}   # v4.0 열 추가(기존 DB 보존)
        if "hazard" not in cols("campaigns"):con.execute("ALTER TABLE campaigns ADD COLUMN hazard TEXT NOT NULL DEFAULT 'WILDFIRE'")
        if "scenario" not in cols("campaigns"):con.execute("ALTER TABLE campaigns ADD COLUMN scenario TEXT NOT NULL DEFAULT 'STANDARD'")
        if "area" not in cols("participants"):con.execute("ALTER TABLE participants ADD COLUMN area TEXT NOT NULL DEFAULT ''")
        for col,decl in V43_PARTICIPANT_COLS:   # v4.3 가구·보호자·자동 인계·119 열 추가(기존 표 재생성 없음)
            if col not in cols("participants"):con.execute(f"ALTER TABLE participants ADD COLUMN {col} {decl}")
        for col,decl in (("tier","INTEGER NOT NULL DEFAULT 1"),("can_visit","INTEGER NOT NULL DEFAULT 1"),("area","TEXT NOT NULL DEFAULT ''")):
            if col not in cols("helpers"):con.execute(f"ALTER TABLE helpers ADD COLUMN {col} {decl}")
        for org in ["demo","isolated"]:
            for i in range(1,21):
                tier,visit,area=HELPER_PLAN.get(i,(1,0,""))
                con.execute("INSERT OR IGNORE INTO helpers(id,org,label,zone,capacity) VALUES(?,?,?,?,?)",(org+f"-h{i:02}",org,f"조력자 {i:02}","훈련 가람마을",4))
                con.execute("UPDATE helpers SET tier=?,can_visit=?,area=? WHERE id=?",(tier,visit,area,org+f"-h{i:02}"))
    os.chmod(DB,0o600)

V43_PARTICIPANT_COLS=(("household_id","TEXT"),("has_mobile","INTEGER NOT NULL DEFAULT 1"),("guardian_id","TEXT"),
    ("rescue_119","INTEGER NOT NULL DEFAULT 0"),("rescue_119_at","TEXT"),("esc_stage","INTEGER NOT NULL DEFAULT 0"),("esc_since","TEXT"))
# v4.3 조력자 3겹(합성): 번호 → (겹, 직접 방문 가능, 맡는 반). 1겹 마을 안 이웃·이장, 2겹 읍면 안 자율방재단·의용소방대·생활지원사(모든 반), 3겹 읍면 담당자.
# 4반은 고령 마을 — 이웃 조력자도 고령이라 옆집 확인만 한다(직접 방문 불가).
HELPER_PLAN={1:(1,1,"1반"),2:(1,1,"1반"),3:(1,0,"1반"),4:(1,1,"2반"),5:(1,0,"2반"),6:(1,0,"2반"),7:(1,1,"3반"),8:(1,0,"3반"),9:(1,0,"3반"),
             10:(1,0,"4반"),11:(1,0,"4반"),12:(1,0,"4반"),13:(2,1,""),14:(2,0,""),15:(2,0,""),16:(3,1,""),17:(3,1,"")}   # 14·15 = 생활지원사(전화 안부 확인 · 차량 없음)
TIER_LABEL={1:"1차 · 마을 이웃·이장",2:"2차 · 읍면 자율방재단·의용소방대·생활지원사",3:"3차 · 읍면 담당자"}
HOUSE_SIZES=[1,2,1,1,3,1,1,2,1,1,1,2,1,1,1]   # 15가구 20명(1인 11·2인 3·3인 1) — 40명 30가구, 80명 60가구 (2026-11-19 대표 지시)
HOME_SCRIPT="이 집에 계신 분이 모두 대피를 시작하셨으면 1번, 한 분이라도 도움이 필요하시면 2번을 눌러 주세요."

def audit(con,cid,kind,actor,detail="",pid=None,event_id=None,occurred=None):
    con.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
        (event_id or uid("evt"),cid,pid,kind,actor,occurred or now(),now(),detail))

def campaign(con,cid,u):
    c=con.execute("SELECT * FROM campaigns WHERE id=? AND org=?",(cid,u["org"])).fetchone()
    if not c: fail(404,"캠페인을 찾을 수 없습니다.")
    return dict(c)

def person(con,cid,pid,u):
    c=campaign(con,cid,u)
    p=con.execute("SELECT * FROM participants WHERE id=? AND campaign_id=?",(pid,cid)).fetchone()
    if not p: fail(404,"대상자를 찾을 수 없습니다.")
    p=dict(p)
    if u["role"]=="helper" and p["helper_id"]!=u["org"]+"-h01": fail(403,"본인에게 배정된 대상자만 열람할 수 있습니다.")
    return c,p

def roles(u,*allowed):
    if u["role"] not in allowed: fail(403,"이 작업은 "+", ".join(ROLES[a] for a in allowed)+" 권한이 필요합니다.")

def user(req:Request):
    token=req.cookies.get("evac_session","")
    with db() as con:
        s=con.execute("SELECT * FROM sessions WHERE token=? AND expires>?",(token,time.time())).fetchone()
    if not s: fail(401,"시연 역할로 입장해 주세요.")
    s=dict(s)
    if req.method not in ["GET","HEAD"] and not secrets.compare_digest(req.headers.get("x-csrf-token",""),s["csrf"]):
        fail(403,"요청 인증이 만료되었습니다. 다시 입장해 주세요.")
    return s

def snapshot(con,c):
    targets=[{k:v for k,v in dict(x).items() if not (k=="area" and not v) and not (k in ("household_id","has_mobile") and not x["household_id"])} for x in con.execute("SELECT id,label,contact_id,zone,need,shared,area,household_id,has_mobile FROM participants WHERE campaign_id=? ORDER BY id",(c["id"],))]   # v4.3: 가구 열은 가구가 있을 때만(이전 승인 해시 유지)
    payload={k:c[k] for k in ("title","zone","destination","message","basis","max_attempts")}
    keys=c.keys()   # v4.0: 기본값(산불·표준)이면 v3.9 해시와 같다
    if "hazard" in keys and c["hazard"]!="WILDFIRE":payload["hazard"]=c["hazard"]
    if "scenario" in keys and c["scenario"]!="STANDARD":payload["scenario"]=c["scenario"]
    payload["targets"]=targets
    return hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def valid_approval(con,c):
    if not c["approved_by"] or not c["expires_at"] or c["expires_at"]<now(): fail(409,"승인이 없거나 유효기간이 지났습니다.")
    if snapshot(con,c)!=c["snapshot_hash"]: fail(409,"승인된 내용과 달라졌습니다. 다시 승인해야 합니다.")

def eligible(c):
    if c["status"] in ("DRAFT","CANCELLED"): fail(409,"승인되지 않았거나 취소된 캠페인입니다.")

class Login(BaseModel):
    role:Literal["operator","approver","field","helper"]="operator"
class Create(BaseModel):
    title:str=Field(min_length=2,max_length=80)
    zone:str=Field(default="훈련 가람마을",min_length=2,max_length=60)
    destination:str=Field(default="가람마을 훈련 대피소",min_length=2,max_length=100)
    message:str=Field(min_length=10,max_length=1200)
    basis:str=Field(default="합성자료 모의 훈련",min_length=3,max_length=200)
    count:Literal[40,80]=40
    hazard:Literal["WILDFIRE","FLOOD","HEAT","COLD","CHECK"]="WILDFIRE"   # v4.0 재난 유형(평시 점검 포함)
    scenario:Literal["STANDARD","OUTAGE"]="STANDARD"   # v4.0 훈련 시나리오: OUTAGE=3반 통신 두절
class Reason(BaseModel):
    reason:str=Field(min_length=2,max_length=200)
class Revision(Create): pass
class Action(BaseModel):
    kind:Literal["departed","help","no_answer","failed","arrive","assign","accept","decline","complete","offline","resolve","verify_identity","rescue_119"]
    event_id:str=Field(min_length=8,max_length=100)
    evidence:str=Field(default="",max_length=300)
    helper_id:str|None=None
    identity_confirmed:bool=False
    expected_version:int|None=None
    occurred_at:datetime|None=None
class ImportRow(BaseModel):
    label:str=Field(pattern=r"^훈련주민 [0-9]{3}$")
    contact_id:str=Field(pattern=r"^SIM-[0-9]{4}$")
    zone:str=Field(min_length=2,max_length=60)
    need:Literal["","보행 지원","안내 지원","연락 확인"]=""
    area:str=Field(default="",max_length=20)   # v4.0 반·통 등 통신 판단 단위
class ImportBody(BaseModel):
    rows:list[ImportRow]=Field(min_length=1,max_length=80)

def create_campaign(con,b,u):
    cid=uid("cmp")
    con.execute("INSERT INTO campaigns(id,org,title,zone,destination,message,basis,creator,created_at,hazard,scenario) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (cid,u["org"],b.title,b.zone,b.destination,b.message,b.basis,u["actor"],now(),b.hazard,b.scenario))
    n=make_households(con,cid,b.count,b.zone)
    audit(con,cid,"CAMPAIGN_CREATED",u["actor"],f"합성 대상 {b.count}명 · {n}가구 · 실제 전화번호 없음 · {resilience.HAZARDS[b.hazard]}"+(" · 통신 두절 시나리오(3반)" if b.scenario=="OUTAGE" else ""))
    return cid

def make_households(con,cid,count,zone,prefix="훈련주민 ",digits=3,start=0):
    """v4.3 합성 가구: 1인 가구는 휴대폰 1대, 다인 가구는 집 전화 1대(식구가 공유 → shared=1)와 일부 식구 휴대폰.
    가구의 첫 식구(어르신)는 휴대폰이 없어 집 전화로만 연락된다 — 집 전화 발신 작업은 이 식구에게 붙는다."""
    i=0;h=0
    while i<count:
        size=min(HOUSE_SIZES[h%len(HOUSE_SIZES)],count-i);area=f"{h%4+1}반";hid=uid("hh");k=start+h+1
        home=f"SIM-{5000+k:04}" if size>1 else None
        con.execute("INSERT INTO households(id,campaign_id,label,area,home_phone,guardian_id) VALUES(?,?,?,?,?,?)",(hid,cid,f"{area} {k:02}호",area,home,f"SIM-G{k:04}"))
        for m in range(size):
            i+=1
            mobile=1 if size==1 else 0 if m==0 else (h%2 if m==1 else 1)
            con.execute("INSERT INTO participants(id,campaign_id,label,contact_id,zone,need,shared,area,household_id,has_mobile,guardian_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (uid("p"),cid,f"{prefix}{start_label(start,i,digits)}",f"SIM-{start+i:04}" if mobile else home,zone,"보행 지원" if area=="4반" and m==0 else ["","보행 지원","안내 지원","","연락 확인"][i%5],int(size>1),area,hid,mobile,f"SIM-G{k:04}"))   # 4반 = 고령 마을: 가구의 어르신은 보행 지원
        h+=1
    return h
def start_label(start,i,digits):return f"{start+i:0{digits}}"

def household(con,p):
    return con.execute("SELECT * FROM households WHERE id=?",(p["household_id"],)).fetchone() if p.get("household_id") else None
def home_rep(con,hid):
    """집 전화 발신 작업이 붙는 식구(휴대폰 없는 첫 식구). 집 전화가 없으면 None."""
    r=con.execute("SELECT p.id FROM participants p JOIN households h ON h.id=p.household_id WHERE p.household_id=? AND h.home_phone IS NOT NULL AND p.has_mobile=0 ORDER BY p.label LIMIT 1",(hid,)).fetchone()
    return r[0] if r else None
def is_home_line(con,p):return bool(p.get("household_id")) and home_rep(con,p["household_id"])==p["id"]
def tries(con,pid):return con.execute("SELECT COUNT(*) FROM jobs WHERE participant_id=?",(pid,)).fetchone()[0]
def members(con,hid):return [dict(x) for x in con.execute("SELECT * FROM participants WHERE household_id=? ORDER BY label",(hid,))]
def exhausted(con,p):
    """모든 연락 경로(집 전화 최대 2회·휴대폰 각 최대 2회)를 다 썼는가."""
    rep=home_rep(con,p["household_id"]) if p.get("household_id") else None
    if rep==p["id"]:return tries(con,p["id"])>=2
    home_done=rep is None or tries(con,rep)>=2
    if p["has_mobile"]:return tries(con,p["id"])>=2 and home_done
    return rep is not None and home_done

def guardian_alert(con,c,p,reason):
    """v4.3 보호자 알림(모의): 기록만 남기고 실제 발송은 하지 않는다. 같은 주민·같은 사유는 한 번만."""
    if not p.get("guardian_id"):return
    cur=con.execute("INSERT OR IGNORE INTO guardian_alerts(id,campaign_id,participant_id,guardian_id,reason,created_at) VALUES(?,?,?,?,?,?)",(uid("ga"),c["id"],p["id"],p["guardian_id"],reason,now()))
    if cur.rowcount:audit(con,c["id"],"GUARDIAN_MOCK","mock-worker","보호자 알림(모의) · 보호자 "+p["guardian_id"]+" · 사유: "+GUARDIAN_REASON[reason]+" · 실제 발송 없음",p["id"])
GUARDIAN_REASON={"HELP":"도움 요청","UNREACHED":"모든 연락 시도 뒤에도 연락 안 됨"}

def call_result(con,c,p,kind,event_id,actor,identity=False):
    if con.execute("SELECT 1 FROM events WHERE id=?",(event_id,)).fetchone(): return
    if p["conflict"]:
        audit(con,c["id"],"RESPONSE_HELD",actor,"충돌 해결 전 상태 변경 보류",p["id"],event_id)
        return
    if kind in ("departed","help"):
        con.execute("UPDATE participants SET contact='RESPONDED', version=version+1 WHERE id=?",(p["id"],))
        if p["shared"] and not (identity or p["identity_verified"]):
            audit(con,c["id"],"IDENTITY_REVIEW",actor,"공동 연락처: 응답 대상 확인 필요",p["id"],event_id)
            return
        if p["shared"] and identity and not p["identity_verified"]:con.execute("UPDATE participants SET identity_verified=1 WHERE id=?",(p["id"],))   # 본인 확인된 응답(본인 휴대폰·담당자 확인)
        if kind=="departed" and p["evacuation"]=="UNCONFIRMED":
            con.execute("UPDATE participants SET evacuation='DEPARTED' WHERE id=?",(p["id"],))
        if kind=="help" and p["support"] in ("NONE","DECLINED"):
            con.execute("UPDATE participants SET support='REQUESTED',esc_stage=0,esc_since=? WHERE id=?",(now(),p["id"]))
    elif p["contact"]!="RESPONDED":
        con.execute("UPDATE participants SET contact=?,version=version+1 WHERE id=?",("NO_ANSWER" if kind=="no_answer" else "FAILED",p["id"]))
    audit(con,c["id"],{"departed":"DTMF_1","help":"DTMF_2","no_answer":"NO_ANSWER","failed":"CALL_FAILED"}[kind],actor,
        "모의 전화 응답 · 도착 확인과 분리",p["id"],event_id)
    if kind=="help":guardian_alert(con,c,p,"HELP")
    elif kind in ("no_answer","failed") and p["contact"]!="RESPONDED" and exhausted(con,p):guardian_alert(con,c,p,"UNREACHED")

def home_result(con,c,hid,kind,attempt,event_id,actor):
    """v4.3 집 전화 응답(가구 단위). 1번 = 식구 모두 대피 시작(도착 아님), 2번 = 식구 모두 도움 요청(누가 필요한지 조력자·담당자 확인 전까지).
    받지 않거나 연결 실패면 휴대폰 있는 식구에게 한 명씩(같은 회차까지만) 건다."""
    if con.execute("SELECT 1 FROM events WHERE id LIKE ?",(event_id+":%",)).fetchone():return
    ms=members(con,hid);mobile=[]
    for m in ms:
        eid=event_id+":"+m["id"]
        if m["conflict"]:
            audit(con,c["id"],"RESPONSE_HELD",actor,"충돌 해결 전 상태 변경 보류",m["id"],eid);continue
        if kind=="departed":
            con.execute("UPDATE participants SET contact='RESPONDED',identity_verified=1,version=version+1,evacuation=CASE WHEN evacuation='UNCONFIRMED' THEN 'DEPARTED' ELSE evacuation END WHERE id=?",(m["id"],))
            audit(con,c["id"],"DTMF_1",actor,f"집 전화 {attempt}/2회차 · 1번 — 식구 {len(ms)}명 모두 대피 시작으로 기록(도착 아님)",m["id"],eid)
        elif kind=="help":
            con.execute("UPDATE participants SET contact='RESPONDED',version=version+1 WHERE id=?",(m["id"],))
            if m["support"] in ("NONE","DECLINED"):con.execute("UPDATE participants SET support='REQUESTED',esc_stage=0,esc_since=? WHERE id=?",(now(),m["id"]))
            audit(con,c["id"],"DTMF_2",actor,f"집 전화 {attempt}/2회차 · 2번 — 한 분이라도 도움 필요 → 식구 {len(ms)}명 모두 도움 요청으로 기록 · 누가 도움이 필요한지 조력자·담당자 확인 필요",m["id"],eid)
            guardian_alert(con,c,m,"HELP")
        elif m["contact"]!="RESPONDED":
            if m["has_mobile"] and tries(con,m["id"])<attempt:mobile.append(m)
            if not m["has_mobile"]:con.execute("UPDATE participants SET contact=?,version=version+1 WHERE id=?",("NO_ANSWER" if kind=="no_answer" else "FAILED",m["id"]))
            audit(con,c["id"],"NO_ANSWER" if kind=="no_answer" else "CALL_FAILED",actor,f"집 전화 {attempt}/2회차 · "+("받지 않음" if kind=="no_answer" else "연결 실패")+(" → 휴대폰으로 다시 겁니다" if m in mobile else ""),m["id"],eid)
            if not m["has_mobile"] and exhausted(con,m):guardian_alert(con,c,dict(m),"UNREACHED")
    for m in mobile:   # 휴대폰 있는 식구에게 한 명씩(작업 순서 = 식구 순서)
        con.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,?,?,?)",(uid("job"),c["id"],m["id"],tries(con,m["id"])+1,"PENDING",None,now(),None))
        con.execute("UPDATE participants SET contact='WAITING',version=version+1 WHERE id=?",(m["id"],))
    if mobile:audit(con,c["id"],"HOME_TO_MOBILE",actor,f"집 전화 미응답 → 휴대폰 있는 식구 {len(mobile)}명에게 한 명씩 모의 발신",mobile[0]["id"])

def call_targets(con,cid):
    """발신 대상: 집 전화가 있는 가구는 대표 1명(가구당 한 통), 나머지는 사람마다. 조력자 부족 반(고령 마을)의 가구가 먼저."""
    rows=[dict(x) for x in con.execute("SELECT p.*,h.home_phone FROM participants p LEFT JOIN households h ON h.id=p.household_id WHERE p.campaign_id=? ORDER BY p.label",(cid,))]
    reps={home_rep(con,x["household_id"]) for x in rows if x["home_phone"]}
    out=[x for x in rows if not x["home_phone"] or x["id"] in reps]
    order=resilience.area_order(rows,helper_rows(con,cid))
    return sorted(out,key=lambda x:(order.get(x.get("area") or "",99),x["label"])),[a for a,r in sorted(order.items(),key=lambda t:t[1]) if r<0]

def helper_rows(con,cid):
    """조력자 + 현재 담당 수(취소 안 된 모든 캠페인의 배정·수락 — 배정 검사와 같은 기준)."""
    c=con.execute("SELECT org FROM campaigns WHERE id=?",(cid,)).fetchone()
    return [dict(x) for x in con.execute("SELECT h.*,(SELECT COUNT(*) FROM participants p JOIN campaigns cc ON p.campaign_id=cc.id WHERE p.helper_id=h.id AND p.support IN ('ASSIGNED','ACCEPTED') AND cc.status!='CANCELLED') load FROM helpers h WHERE h.org=?",(c[0],))]

def escalation_minutes():
    import dashboard
    return dashboard.setting("escalation_minutes","EVAC_ESCALATION_MIN",10)

def free_helper(con,c,tier,exclude):
    for h in con.execute("SELECT * FROM helpers WHERE org=? AND tier=? AND can_visit=1 AND id IS NOT ? ORDER BY id",(c["org"],tier,exclude)):
        busy=con.execute("SELECT COUNT(*) FROM participants p JOIN campaigns cc ON p.campaign_id=cc.id WHERE p.helper_id=? AND p.support IN ('ASSIGNED','ACCEPTED') AND cc.status!='CANCELLED'",(h["id"],)).fetchone()[0]
        if busy<h["capacity"]:return dict(h)
    return None

def escalate(con,c,ref=None):
    """v4.3 자동 인계(규칙): 도움 요청이 N분 안에 수락(ACCEPTED)되지 않으면 다음 겹으로 — 1·2겹 → 다른 2겹 → 읍면 담당자 → 119 이관.
    AI가 아니라 고정 규칙이며, 단계마다 감사 기록을 남긴다. 실제 발신·신고는 없다."""
    ref=ref or datetime.now(timezone.utc);n=escalation_minutes();moved=0
    rows=[dict(x) for x in con.execute("SELECT * FROM participants WHERE campaign_id=? AND support IN ('REQUESTED','ASSIGNED','DECLINED') AND rescue_119=0 AND evacuation!='ARRIVAL_CONFIRMED' AND conflict=0 AND esc_since IS NOT NULL ORDER BY label",(c["id"],))]
    for p in rows:
        if datetime.fromisoformat(p["esc_since"])>ref-timedelta(minutes=n):continue
        stage=p["esc_stage"];t=now();note=[]
        while stage<3:
            stage+=1
            if stage==3:
                con.execute("UPDATE participants SET rescue_119=1,rescue_119_at=?,esc_stage=3,esc_since=?,version=version+1 WHERE id=?",(t,t,p["id"]))
                audit(con,c["id"],"RESCUE_119","rule-escalation","자동 인계(규칙) 3/3단계 · "+str(n)+"분 안에 수락 없음 → 119 구조 이관(모의) · 실제 신고·발신 없음"+(" · "+" · ".join(note) if note else ""),p["id"]);break
            h=free_helper(con,c,2 if stage==1 else 3,p["helper_id"])
            if h:
                con.execute("UPDATE participants SET helper_id=?,support='ASSIGNED',esc_stage=?,esc_since=?,version=version+1 WHERE id=?",(h["id"],stage,t,p["id"]))
                audit(con,c["id"],"ESCALATED","rule-escalation",f"자동 인계(규칙) {stage}/3단계 · {n}분 안에 수락 없음 → {h['label']}({TIER_LABEL[h['tier']]})에게 인계"+(" · "+" · ".join(note) if note else ""),p["id"]);break
            note.append(("2차" if stage==1 else "읍면 담당자")+" 여유 없음")
        moved+=1
    return moved

def tick():
    with db() as con:
        jobs=con.execute("SELECT j.* FROM jobs j JOIN campaigns c ON c.id=j.campaign_id WHERE j.status='PENDING' AND c.status='RUNNING' ORDER BY j.created_at,j.id LIMIT 4").fetchall()
        for j in jobs:
            c=dict(con.execute("SELECT * FROM campaigns WHERE id=?",(j["campaign_id"],)).fetchone())
            try: valid_approval(con,c)
            except HTTPException:
                con.execute("UPDATE campaigns SET status='PAUSED' WHERE id=?",(c["id"],))
                audit(con,c["id"],"APPROVAL_BLOCKED","mock-worker","승인 만료/불일치로 일시중지")
                continue
            p=dict(con.execute("SELECT * FROM participants WHERE id=?",(j["participant_id"],)).fetchone())
            home=is_home_line(con,p)
            if home:   # v4.3 집 전화(가구 단위) 모의 결과
                k=int(household(con,p)["home_phone"][-4:])-5000
                result=["departed","help","no_answer","departed","failed"][k%5]
            else:result=["no_answer","help","failed","departed","departed"][int(re.sub(r"\D","",p["label"])[-3:] or 0)%5]
            if c.get("scenario")=="OUTAGE" and p.get("area")=="3반": result="failed"   # v4.0 훈련 시나리오: 3반 통신 두절
            elif j["attempt"]==2 and result=="failed": result="departed"
            con.execute("UPDATE jobs SET status='DONE',result=?,sent_at=? WHERE id=?",(result,now(),j["id"]))
            if home:home_result(con,c,p["household_id"],result,j["attempt"],"mock-"+j["id"],"mock-worker")
            else:call_result(con,c,p,result,"mock-"+j["id"],"mock-worker",identity=bool(p.get("household_id")) and bool(p["has_mobile"]))   # 본인 휴대폰 = 대상 확인
        # v4.3 자동 인계(규칙) — 실제 시각 기준은 실제 운영(LIVE) 캠페인만. 합성 훈련은 시연 화면이 저절로 바뀌지 않도록
        # 「모의 시간 N분 경과」로 시계를 움직인다(EVAC_ESCALATION_REALTIME=1이면 훈련도 실제 시각).
        realtime=os.environ.get("EVAC_ESCALATION_REALTIME","0")=="1"
        for c in con.execute("SELECT c.* FROM campaigns c LEFT JOIN workspace_tasks w ON w.campaign_id=c.id WHERE c.status IN ('RUNNING','PAUSED','COMPLETE') AND c.scenario!='TRY' AND (COALESCE(w.mode,'TRAINING')!='TRAINING' OR ?)",(int(realtime),)).fetchall():
            escalate(con,dict(c))
        for c in con.execute("SELECT id FROM campaigns WHERE status='RUNNING' AND scenario!='TRY'").fetchall():   # v4.2: 주민 체험 캠페인은 체험자가 응답하는 동안 계속 진행 중
            if not con.execute("SELECT 1 FROM jobs WHERE campaign_id=? AND status='PENDING'",(c["id"],)).fetchone():
                con.execute("UPDATE campaigns SET status='COMPLETE' WHERE id=?",(c["id"],))
                audit(con,c["id"],"ROUND_COMPLETE","mock-worker","발신 차수 완료 · 도착 완료를 뜻하지 않음")
    WORKER["last_tick"]=now()
    WORKER["error"]=None

def work():
    while not STOP.wait(float(os.environ.get("EVAC_TICK","1.5"))):
        try: tick()
        except Exception:
            WORKER["error"]="작업 처리 오류"
            logging.exception("mock worker error")

@asynccontextmanager
async def lifespan(app):
    initialize()
    integrations.initialize(sys.modules[__name__])
    workspace.initialize(sys.modules[__name__])
    assistant.initialize(sys.modules[__name__])
    tryout.initialize(sys.modules[__name__])
    integration_threads=[]
    STOP.clear()
    t=None
    if os.environ.get("EVAC_WORKER","1")=="1":
        integration_threads=integrations.start()
        satellite.start()   # reference-only cache warm-up; no access to campaigns/dispatch
        t=threading.Thread(target=work,daemon=True);t.start()
    yield
    STOP.set()
    integrations.stop()
    satellite.stop()
    for thread in integration_threads:thread.join(timeout=2)
    if t: t.join(timeout=10)

app=FastAPI(title="세이브링 · AI 작업공간 API",description="세이브링(SaveRing) — AI 기반 산불 고령 주민 대피 확인 서비스",version="4.3.0",lifespan=lifespan,docs_url=None,redoc_url=None)
@app.middleware("http")
async def protection(req,call_next):
    origin=req.headers.get("origin")
    if req.method not in ("GET","HEAD") and origin and origin.rstrip("/")!=str(req.base_url).rstrip("/"):
        return JSONResponse({"detail":"다른 사이트에서 보낸 요청은 허용하지 않습니다."},403)
    r=await call_next(req)
    r.headers["X-Content-Type-Options"]="nosniff"
    r.headers["X-Frame-Options"]="DENY"
    r.headers["Referrer-Policy"]="same-origin"
    r.headers["Cache-Control"]="no-store"
    r.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; frame-ancestors 'none'"
    return r

@app.post("/api/demo-login")
def login(b:Login,req:Request):
    if req.headers.get("x-demo-login")!="synthetic": fail(403,"시연 입장 요청이 아닙니다.")
    token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(24)
    with db() as con:
        old=req.cookies.get("evac_session")
        if old: con.execute("DELETE FROM sessions WHERE token=?",(old,))
        con.execute("DELETE FROM sessions WHERE expires<?",(time.time(),))
        con.execute("INSERT INTO sessions VALUES(?,?,?,?,?,?)",(token,csrf,"demo","demo-"+b.role,b.role,time.time()+43200))
    r=JSONResponse({"role":b.role,"actor":"demo-"+b.role,"csrf":csrf,"mode":"synthetic"})
    r.set_cookie("evac_session",token,httponly=True,samesite="strict",max_age=43200)
    return r

@app.get("/api/me")
def me(u=Depends(user)): return {k:u[k] for k in ("actor","role","csrf","org")}

@app.get("/api/health")
def health():
    return {"ok":True,"mode":"unified_workspace","version":"4.3.0","real_calls":integrations.readiness()["phone_state"]=="READY","ai_supervisor":integrations.STATE.copy()|{"model":"로컬 AI"},"worker":WORKER}   # v4.3: 공개 출력에 모델명 없음

@app.get("/api/campaigns")
def listing(u=Depends(user)):
    with db() as con:
        return [dict(x) for x in con.execute("SELECT c.*,COUNT(p.id) AS total FROM campaigns c LEFT JOIN participants p ON p.campaign_id=c.id WHERE c.org=? GROUP BY c.id ORDER BY c.created_at DESC",(u["org"],))]

@app.post("/api/campaigns")
def create(b:Create,u=Depends(user)):
    roles(u,"operator")
    with db() as con:
        if con.execute("SELECT COUNT(*) FROM campaigns WHERE org=?",(u["org"],)).fetchone()[0]>=100: fail(409,"시연 캠페인 한도에 도달했습니다.")
        return {"id":create_campaign(con,b,u)}

@app.put("/api/campaigns/{cid}")
def revise(cid:str,b:Revision,u=Depends(user)):
    roles(u,"operator")
    with db() as con:
        c=campaign(con,cid,u)
        if c["status"] not in ("DRAFT","APPROVED"): fail(409,"발신 시작 후에는 승인 내용을 변경할 수 없습니다.")
        con.execute("UPDATE campaigns SET title=?,zone=?,destination=?,message=?,basis=?,status='DRAFT',approved_by=NULL,approved_at=NULL,expires_at=NULL,snapshot_hash=NULL WHERE id=?",
            (b.title,b.zone,b.destination,b.message,b.basis,cid))
        audit(con,cid,"APPROVAL_INVALIDATED",u["actor"],"내용 변경 · 재승인 필요")
    return {"ok":True}

@app.post("/api/campaigns/{cid}/roster")
def roster(cid:str,b:ImportBody,u=Depends(user)):
    roles(u,"operator")
    labels=[r.label for r in b.rows]
    if len(labels)!=len(set(labels)): fail(422,"중복 주민명이 있습니다.")
    with db() as con:
        c=campaign(con,cid,u)
        if c["status"]!="DRAFT": fail(409,"초안에서만 명단을 교체할 수 있습니다.")
        con.execute("DELETE FROM participants WHERE campaign_id=?",(cid,))
        contacts=[r.contact_id for r in b.rows]
        for r in b.rows:
            con.execute("INSERT INTO participants(id,campaign_id,label,contact_id,zone,need,shared,area) VALUES(?,?,?,?,?,?,?,?)",
                (uid("p"),cid,r.label,r.contact_id,r.zone,r.need,int(contacts.count(r.contact_id)>1),r.area))
        audit(con,cid,"ROSTER_IMPORTED",u["actor"],f"검증된 합성 명단 {len(b.rows)}명")
    return {"ok":True,"count":len(b.rows)}

@app.post("/api/campaigns/{cid}/approve")
def approve(cid:str,u=Depends(user)):
    roles(u,"approver")
    with db() as con:
        c=campaign(con,cid,u)
        if c["status"]!="DRAFT": fail(409,"초안 상태에서만 승인할 수 있습니다.")
        if c["creator"]==u["actor"]: fail(403,"생성자와 승인자를 분리해야 합니다.")
        h=snapshot(con,c)
        con.execute("UPDATE campaigns SET status='APPROVED',approved_by=?,approved_at=?,expires_at=?,snapshot_hash=? WHERE id=?",
            (u["actor"],now(),(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(),h,cid))
        audit(con,cid,"APPROVED",u["actor"],"대상·장소·문안 고정 · 총 2회 이내 · 24시간 유효")
    return {"ok":True,"snapshot_hash":h}

@app.post("/api/campaigns/{cid}/dispatch")
def dispatch(cid:str,u=Depends(user)):
    roles(u,"operator")
    with db() as con:
        c=campaign(con,cid,u);valid_approval(con,c)
        if c["status"] in ("RUNNING","COMPLETE"): return {"ok":True,"duplicate":True}
        if c["status"] not in ("APPROVED","PAUSED"): fail(409,"발신 가능한 상태가 아닙니다.")
        if c["status"]=="APPROVED":
            targets,first=call_targets(con,cid)
            for p in targets:
                con.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,?,?,?)",(uid("job"),cid,p["id"],1,"PENDING",None,now(),None))
            con.execute("UPDATE participants SET contact='WAITING',version=version+1 WHERE campaign_id=?",(cid,))
            if first:audit(con,cid,"CALL_ORDER","mock-worker","발신 순서: 조력자 부족 반("+"·".join(first)+") 가구 먼저 · 집 전화는 가구당 한 통")
        con.execute("UPDATE campaigns SET status='RUNNING' WHERE id=?",(cid,))
        audit(con,cid,"DISPATCHED",u["actor"],"Mock 발신 큐 등록/재개 · 외부 전화 없음")
    return {"ok":True}

@app.post("/api/campaigns/{cid}/pause")
def pause(cid:str,b:Reason,u=Depends(user)):
    roles(u,"operator","approver")
    with db() as con:
        c=campaign(con,cid,u)
        if c["status"]!="RUNNING": fail(409,"진행 중인 발신만 중지할 수 있습니다.")
        con.execute("UPDATE campaigns SET status='PAUSED' WHERE id=?",(cid,))
        audit(con,cid,"PAUSED",u["actor"],b.reason)
    return {"ok":True,"effective_at":now()}

@app.post("/api/campaigns/{cid}/cancel")
def cancel(cid:str,b:Reason,u=Depends(user)):
    roles(u,"operator","approver")
    with db() as con:
        campaign(con,cid,u)
        con.execute("UPDATE campaigns SET status='CANCELLED' WHERE id=?",(cid,))
        con.execute("UPDATE jobs SET status='CANCELLED' WHERE campaign_id=? AND status='PENDING'",(cid,))
        audit(con,cid,"CANCELLED",u["actor"],b.reason)
    return {"ok":True}

@app.post("/api/campaigns/{cid}/retry")
def retry(cid:str,u=Depends(user)):
    roles(u,"operator")
    with db() as con:
        c=campaign(con,cid,u);valid_approval(con,c)
        if c["status"]!="COMPLETE": fail(409,"현재 발신 차수를 마친 후 재시도해 주세요.")
        count=0
        for p in con.execute("SELECT * FROM participants WHERE campaign_id=? AND contact IN ('NO_ANSWER','FAILED') AND conflict=0 ORDER BY label",(cid,)).fetchall():
            target=retry_target(con,dict(p))
            if not target: continue
            if not con.execute("SELECT 1 FROM jobs WHERE participant_id=? AND status='PENDING'",(target,)).fetchone():
                con.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)",(uid("job"),cid,target,tries(con,target)+1,"PENDING",None,now(),None));count+=1
            con.execute("UPDATE participants SET contact='WAITING',version=version+1 WHERE id=?",(p["id"],))
        if count:
            con.execute("UPDATE campaigns SET status='RUNNING' WHERE id=?",(cid,))
            audit(con,cid,"RETRY_QUEUED",u["actor"],f"{count}명 · 1인당 총 2회 상한")
    return {"ok":True,"queued":count}

def retry_target(con,p):
    """재확인 전화가 붙을 발신 작업 대상: 집 전화가 남은 가구는 집 전화 먼저(대표 식구), 아니면 본인 휴대폰. 없으면 None(현장 확인)."""
    rep=home_rep(con,p["household_id"]) if p.get("household_id") else None
    if rep and tries(con,rep)<2:return rep
    if (p["has_mobile"] or not rep) and tries(con,p["id"])<2:return p["id"]
    return None

@app.post("/api/campaigns/{cid}/people/{pid}/retry")
def retry_person(cid:str,pid:str,u=Depends(user)):
    """v3.9.2 주민 1명 재확인 전화(모의). 캠페인 재확인(/retry)과 같은 권한·승인·차수 완료·1인당 총 2회 규칙. 모의 발신 worker만 처리."""
    roles(u,"operator")
    with db() as con:
        c,p=person(con,cid,pid,u);valid_approval(con,c)
        if c["status"]!="COMPLETE": fail(409,"현재 발신 차수를 마친 후 재시도해 주세요.")
        if p["contact"] not in ("NO_ANSWER","FAILED"): fail(409,"미응답·연결 실패 주민만 재확인 전화를 걸 수 있습니다.")
        if p["conflict"]: fail(409,"기록 충돌을 먼저 해소해 주세요.")
        target=retry_target(con,p)
        if not target: fail(409,"1인당 총 2회 시도 한도에 도달했습니다. 현장 확인으로 넘겨 주세요.")
        n=tries(con,target)+1;home=target!=pid or is_home_line(con,p)
        if not con.execute("SELECT 1 FROM jobs WHERE participant_id=? AND status='PENDING'",(target,)).fetchone():
            con.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)",(uid("job"),cid,target,n,"PENDING",None,now(),None))
        con.execute("UPDATE participants SET contact='WAITING',version=version+1 WHERE id=?",(pid,))
        con.execute("UPDATE campaigns SET status='RUNNING' WHERE id=?",(cid,))
        audit(con,cid,"RETRY_QUEUED",u["actor"],p["label"]+" 1명 · 주민 단위 · "+("집 전화 " if home else "")+str(n)+"/2회차 · 모의 발신",pid=pid)
    return {"ok":True,"queued":1,"attempt":n}

@app.post("/api/campaigns/{cid}/people/{pid}/events")
def action(cid:str,pid:str,b:Action,u=Depends(user)):
    with db() as con:
        c,p=person(con,cid,pid,u);eligible(c)
        previous=con.execute("SELECT * FROM events WHERE id=?",(b.event_id,)).fetchone()
        if previous:
            if previous["campaign_id"]!=cid or previous["participant_id"]!=pid or previous["actor"]!=u["actor"]: fail(409,"다른 작업에서 사용한 이벤트 키입니다.")
            return {"ok":True,"duplicate":True}
        if p["conflict"] and b.kind!="resolve": fail(409,"기록 충돌을 먼저 해결해야 합니다.")
        if b.kind in ("departed","help","no_answer","failed"):
            roles(u,"operator","field")
            if c["status"] not in ("RUNNING","PAUSED","COMPLETE"): fail(409,"발신을 시작한 캠페인에서 응답을 기록해 주세요.")
            if not con.execute("SELECT 1 FROM jobs WHERE participant_id=? AND status='DONE'",(pid,)).fetchone(): fail(409,"발신 완료 이후 응답을 기록해 주세요.")
            if p["shared"] and b.kind in ("departed","help") and not (b.identity_confirmed or p["identity_verified"]): fail(409,"공동 연락처의 응답 대상자를 먼저 확인해 주세요.")
            if b.identity_confirmed: con.execute("UPDATE participants SET identity_verified=1 WHERE id=?",(pid,))
            call_result(con,c,p,b.kind,b.event_id,u["actor"],b.identity_confirmed)
            return {"ok":True}
        if b.kind=="verify_identity":
            roles(u,"operator","field")
            if len(b.evidence.strip())<3: fail(422,"대상자 확인 근거를 입력해 주세요.")
            con.execute("UPDATE participants SET identity_verified=1 WHERE id=?",(pid,))
        elif b.kind=="arrive":
            roles(u,"field")
            if len(b.evidence.strip())<3: fail(422,"현장 확인 방법과 근거를 입력해 주세요.")
            if p["evacuation"]=="ARRIVAL_CONFIRMED": fail(409,"이미 도착 확인된 대상자입니다.")
            con.execute("UPDATE participants SET evacuation='ARRIVAL_CONFIRMED',arrived_at=?,evidence=? WHERE id=?",(now(),b.evidence,pid))
        elif b.kind=="assign":
            roles(u,"operator","field")
            if p["evacuation"]=="ARRIVAL_CONFIRMED": fail(409,"도착 확인된 대상자는 신규 배정하지 않습니다.")
            if p["support"] not in ("REQUESTED","DECLINED") and p["contact"] not in ("NO_ANSWER","FAILED"): fail(409,"도움 요청 또는 미응답 대상자에게 배정해 주세요.")
            if p["support"] in ("ASSIGNED","ACCEPTED"): fail(409,"활성 배정이 이미 있습니다.")
            h=con.execute("SELECT * FROM helpers WHERE id=? AND org=?",(b.helper_id,u["org"])).fetchone()
            if not h or h["zone"]!=p["zone"]: fail(422,"같은 권역의 등록 조력자를 선택해 주세요.")
            if not h["can_visit"]: fail(422,"이 조력자는 직접 방문이 어려워 옆집 확인만 맡습니다. 방문 가능한 조력자를 선택해 주세요.")
            if h["tier"]==1 and h["area"] and h["area"]!=(p.get("area") or ""): fail(422,"마을 안 이웃 조력자(1차)는 자기 반만 맡습니다. 같은 반 또는 2차 조력자를 선택해 주세요.")
            busy=con.execute("SELECT COUNT(*) FROM participants p JOIN campaigns c ON p.campaign_id=c.id WHERE p.helper_id=? AND p.support IN ('ASSIGNED','ACCEPTED') AND c.status!='CANCELLED'",(h["id"],)).fetchone()[0]
            if busy>=h["capacity"]: fail(409,"조력자 담당 상한에 도달했습니다.")
            con.execute("UPDATE participants SET helper_id=?,support='ASSIGNED' WHERE id=?",(h["id"],pid))
        elif b.kind in ("accept","decline","complete"):
            roles(u,"helper")
            needed="ACCEPTED" if b.kind=="complete" else "ASSIGNED"
            if p["support"]!=needed: fail(409,"현재 배정 상태에서 실행할 수 없습니다.")
            if b.kind in ("decline","complete") and len(b.evidence.strip())<3: fail(422,"처리 근거 또는 거절 사유를 입력해 주세요.")
            con.execute("UPDATE participants SET support=? WHERE id=?",({"accept":"ACCEPTED","decline":"DECLINED","complete":"COMPLETED"}[b.kind],pid))
        elif b.kind=="rescue_119":
            roles(u,"operator","field")
            if p["rescue_119"]: fail(409,"이미 119 구조 이관된 주민입니다.")
            if p["evacuation"]=="ARRIVAL_CONFIRMED": fail(409,"도착 확인된 주민은 이관하지 않습니다.")
            con.execute("UPDATE participants SET rescue_119=1,rescue_119_at=?,esc_stage=3 WHERE id=?",(now(),pid))
            b.evidence=b.evidence.strip() or "담당자 판단 · 119 구조 이관(모의) · 실제 신고 없음"
        elif b.kind=="offline":
            roles(u,"field")
            if b.expected_version is None or b.occurred_at is None or len(b.evidence.strip())<3: fail(422,"종이 기록의 버전, 원시각, 근거가 필요합니다.")
            if b.occurred_at.tzinfo is None or b.occurred_at>datetime.now(timezone.utc)+timedelta(minutes=1): fail(422,"원시각은 시간대를 포함한 현재 또는 과거여야 합니다.")
            conflict_id=uid("conflict")
            con.execute("INSERT INTO conflicts VALUES(?,?,?,?,?,?,?)",(conflict_id,pid,cid,b.model_dump_json(),now(),None,None))
            con.execute("UPDATE participants SET conflict=1 WHERE id=?",(pid,))
            # Paper entries always require human reconciliation, even if versions agree.
        elif b.kind=="resolve":
            roles(u,"field")
            if not p["conflict"]: fail(409,"해결할 기록 충돌이 없습니다.")
            if len(b.evidence.strip())<3: fail(422,"대조 결과와 조정 사유를 입력해 주세요.")
            con.execute("UPDATE conflicts SET resolved_at=?,resolution=? WHERE participant_id=? AND resolved_at IS NULL",(now(),b.evidence,pid))
            con.execute("UPDATE participants SET conflict=0 WHERE id=?",(pid,))
        con.execute("UPDATE participants SET version=version+1 WHERE id=?",(pid,))
        audit(con,cid,b.kind.upper(),u["actor"],b.evidence or b.kind,pid,b.event_id,b.occurred_at.isoformat() if b.occurred_at else None)
    return {"ok":True}

class SimTime(BaseModel):
    minutes:int|None=Field(default=None,ge=1,le=60)
    participant_id:str|None=Field(default=None,max_length=40)   # 한 주민만 앞당기기(시연 준비용)
@app.post("/api/campaigns/{cid}/simulate-time")
def simulate_time(cid:str,b:SimTime,u=Depends(user)):
    """v4.3 훈련 전용 「모의 시간 N분 경과」: 자동 인계 시계만 앞당겨 바로 규칙을 돌린다. 기록 시각·실제 시각은 그대로."""
    roles(u,"operator")
    with db() as con:
        c=campaign(con,cid,u);eligible(c)
        if c.get("scenario")=="TRY": fail(409,"주민 체험 캠페인에서는 쓰지 않습니다.")
        n=b.minutes or escalation_minutes()
        for r in con.execute("SELECT id,esc_since FROM participants WHERE campaign_id=? AND esc_since IS NOT NULL AND rescue_119=0 AND (? IS NULL OR id=?)",(cid,b.participant_id,b.participant_id)).fetchall():
            con.execute("UPDATE participants SET esc_since=? WHERE id=?",((datetime.fromisoformat(r[1])-timedelta(minutes=n)).isoformat(),r[0]))
        audit(con,cid,"SIM_TIME",u["actor"],f"모의 시간 {n}분 경과(훈련) · 자동 인계 시계만 앞당김 · 기록 시각은 그대로",b.participant_id)
        moved=escalate(con,c)
    return {"ok":True,"minutes":n,"escalated":moved}

def calls(con,cid):
    """v4.3 통신 두절 판단용 전화 연결 기록(작업 1건 = 연결 1건). 3인 가구의 집 전화 실패도 1건이다."""
    return [dict(x) for x in con.execute("SELECT p.zone,p.area,j.result FROM jobs j JOIN participants p ON p.id=j.participant_id WHERE j.campaign_id=? AND j.status='DONE' AND j.result IS NOT NULL",(cid,))]

def data_view(con,c,u):
    rows=[dict(p) for p in con.execute("SELECT p.*,h.label helper_name,h.tier helper_tier,hh.label household_label,hh.home_phone IS NOT NULL has_home,(SELECT COUNT(*) FROM jobs j WHERE j.participant_id=p.id) attempts,"
        "(SELECT COUNT(*) FROM jobs j WHERE j.participant_id=(SELECT r.id FROM participants r WHERE r.household_id=p.household_id AND r.has_mobile=0 AND hh.home_phone IS NOT NULL ORDER BY r.label LIMIT 1)) home_attempts,"
        "(SELECT COUNT(*) FROM guardian_alerts g WHERE g.participant_id=p.id) guardian_alerts "
        "FROM participants p LEFT JOIN helpers h ON h.id=p.helper_id LEFT JOIN households hh ON hh.id=p.household_id WHERE p.campaign_id=? ORDER BY p.label",(c["id"],))]
    if u["role"]=="helper":
        rows=[p for p in rows if p["helper_id"]==u["org"]+"-h01"]
    counts={"total":len(rows),"responded":sum(p["contact"]=="RESPONDED" for p in rows),
      "arrived":sum(p["evacuation"]=="ARRIVAL_CONFIRMED" for p in rows),
      "help":sum(p["support"] in ("REQUESTED","ASSIGNED","ACCEPTED","DECLINED") for p in rows),
      "unanswered":sum(p["contact"] in ("NO_ANSWER","FAILED") for p in rows),
      "conflicts":sum(p["conflict"] for p in rows),
      "identity":sum(p["shared"] and p["contact"]=="RESPONDED" and not p["identity_verified"] for p in rows)}
    jobs={r["status"]:r["n"] for r in con.execute("SELECT status,COUNT(*) n FROM jobs WHERE campaign_id=? GROUP BY status",(c["id"],))}
    if u["role"]=="helper": jobs={}
    hints=[]
    for o in resilience.outages(rows,calls(con,c["id"])):   # v4.0 통신 두절 추정: 재발신보다 현장 출동(v4.3 전화 연결 단위)
        hints.append({"level":"danger","title":f"통신 두절 추정 · {o['label']}","text":o["reason"]+f". 미확인 {o['open']}명은 재발신보다 현장 출동·이장 연락을 먼저 해 주세요."})
    if c["status"]=="DRAFT": hints.append({"level":"info","title":"승인을 기다리고 있어요","text":"승인 책임자가 대상·장소·안내문을 검토하면 모의 확인콜을 시작할 수 있습니다."})
    if counts["conflicts"]: hints.append({"level":"danger","title":f"기록 대조 {counts['conflicts']}명","text":"원기록과 온라인 기록을 대조한 뒤 조정 사유를 남겨 주세요. 해결 전 배정·도착 처리는 보류됩니다."})
    if counts["help"]: hints.append({"level":"warn","title":f"도움이 필요한 주민 {counts['help']}명","text":"권역과 담당 여유를 확인해 등록 조력자에게 인계해 주세요."})
    if counts["unanswered"]: hints.append({"level":"warn","title":f"아직 응답이 없는 주민 {counts['unanswered']}명","text":"총 2회 이내 재확인 후 현장 담당자에게 인계해 주세요."})
    if counts["identity"]: hints.append({"level":"info","title":f"공동 연락처 확인 {counts['identity']}명","text":"응답한 대상자를 확인하기 전에는 대피·지원 상태를 자동 변경하지 않습니다."})
    if c["status"]=="COMPLETE": hints.append({"level":"info","title":"전화 차수를 마쳤어요","text":"전화 응답과 도착 확인은 다릅니다. 미확인 주민의 후속 확인을 이어가 주세요."})
    return {"campaign":c,"people":rows,"counts":counts,"jobs":jobs,"hints":hints}

@app.get("/api/campaigns/{cid}")
def get_campaign(cid:str,u=Depends(user)):
    with db() as con:
        c=campaign(con,cid,u)
        return data_view(con,c,u)

@app.get("/api/campaigns/{cid}/people/{pid}")
def get_person(cid:str,pid:str,u=Depends(user)):
    with db() as con:
        c,p=person(con,cid,pid,u)
        events=[dict(x) for x in con.execute("SELECT * FROM events WHERE participant_id=? ORDER BY received_at DESC",(pid,))]
        conflicts=[dict(x) for x in con.execute("SELECT * FROM conflicts WHERE participant_id=? ORDER BY created_at DESC",(pid,))]
        return {"person":p,"events":events,"conflicts":conflicts}

@app.get("/api/campaigns/{cid}/events")
def events(cid:str,u=Depends(user)):
    roles(u,"operator","approver","field")
    with db() as con:
        campaign(con,cid,u)
        return [dict(x) for x in con.execute("SELECT * FROM events WHERE campaign_id=? ORDER BY received_at DESC LIMIT 500",(cid,))]

@app.get("/api/helpers")
def helpers(u=Depends(user)):
    with db() as con:
        return [dict(x) for x in con.execute("SELECT h.*, (SELECT COUNT(*) FROM participants p JOIN campaigns c ON p.campaign_id=c.id WHERE p.helper_id=h.id AND p.support IN ('ASSIGNED','ACCEPTED') AND c.status!='CANCELLED') load FROM helpers h WHERE h.org=?",(u["org"],))]

@app.get("/api/sources")
def sources(u=Depends(user)):
    path=ROOT/"data/source_summary.json"
    return json.loads(path.read_text()) if path.exists() else []

@app.get("/api/readiness")
def readiness(u=Depends(user)):
    path=ROOT/"evidence/release.json"
    release=json.loads(path.read_text()) if path.exists() else {"status":"검증 진행 중"}
    return {"release":release,"worker":WORKER,"mode":"synthetic",
      "gates":[{"name":"합성자료 훈련","ready":True},{"name":"전화사업자 연동","ready":False},
               {"name":"협력기관·현장 승인","ready":False},{"name":"실주민 개인정보·보안 심사","ready":False}],
      "manager":"로컬 AI 총괄 관리 에이전트가 연결되어 있습니다. 실제 분석 결과와 전화 연동 조건은 AI·전화 연동에서 확인하세요."}

@app.get("/api/campaigns/{cid}/export/{fmt}")
def export(cid:str,fmt:Literal["csv","json","paper"],u=Depends(user)):
    roles(u,"operator","approver","field")
    with db() as con:
        c=campaign(con,cid,u);v=data_view(con,c,u)
        audit(con,cid,"EXPORT",u["actor"],"합성자료 "+fmt+" 내보내기")
        if fmt=="json":
            v["audit"]=[dict(x) for x in con.execute("SELECT * FROM events WHERE campaign_id=? ORDER BY received_at",(cid,))]
            return Response(json.dumps(v,ensure_ascii=False,indent=2),media_type="application/json",headers={"Content-Disposition":'attachment; filename="evac-training.json"'})
        stream=io.StringIO();w=csv.writer(stream)
        w.writerow(["합성자료 훈련 — 실제 주민 정보 아님"])
        w.writerow(["캠페인",("\x27"+c["title"]) if c["title"].startswith(("=","+","-","@")) else c["title"],"출력시각",now()])
        w.writerow(["대상자","가구","연락처 식별자","권역","연락 상태","대피 상태","지원 상태","조력자","119 이관","버전","도착시각","확인 근거"] if fmt=="csv" else ["대상자","가구","권역","버전","현장 원시각","확인방법","확인자","재입력 확인","회수·파기"])
        for p in v["people"]:
            p=p|{"rescue":"이관" if p.get("rescue_119") else ""}
            row=[p[k] or "" for k in ["label","household_label","contact_id","zone","contact","evacuation","support","helper_name","rescue","version","arrived_at","evidence"]] if fmt=="csv" else [p["label"],p["household_label"] or "",p["zone"],p["version"],"","","","",""]
            w.writerow(["'"+str(x) if str(x).startswith(("=","+","-","@")) else x for x in row])
        return Response("\ufeff"+stream.getvalue(),media_type="text/csv;charset=utf-8",headers={"Content-Disposition":f'attachment; filename="evac-{fmt}.csv"'})

@app.get("/api/package")
def package(u=Depends(user)):
    return FileResponse(ROOT/"release/evac-checkcall-v3.9.2.zip",filename="evac-checkcall-v3.9.2.zip")

@app.get("/")
def index(): return FileResponse(ROOT/"static/landing/landing.html")   # v3.8.0: 랜딩(시안 G)이 첫 화면, 「시작하기」 → /dashboard
@app.get("/dashboard")
def dashboard_page(): return FileResponse(ROOT/"static/dashboard.html")   # 상황판(v3.5.1~3.7.0의 /)
@app.get("/workspace")
def ai_workspace(): return FileResponse(ROOT/"static/index.html")   # AI 도우미 작업공간(이전 Genspark 화면)
@app.get("/static/live.html")
def legacy_live():
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/workspace",status_code=302)   # 과거 전화 화면 → AI 도우미 작업공간

app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")

# Server-side adapters: separate authenticated real-call control.
integrations.install(app,sys.modules[__name__])

workspace.install(app,sys.modules[__name__])

# Reference-only satellite hotspots. Read-only display data; never wired to approval/target/dispatch.
import satellite
satellite.install(app,sys.modules[__name__])

# 상황판 집계(읽기 전용). 상태 변경은 기존 엔드포인트만 사용한다.
import dashboard
dashboard.install(app,sys.modules[__name__])

# AI 도우미: 초안·추천만 만든다(자체 기록 표 외 상태 변경 없음).
import assistant
assistant.install(app,sys.modules[__name__])

# v4.2.0 주민이 되어 보기(/try)·함께 보기(/watch)·상황판 QR. 숫자 응답은 call_result 재사용, 말 응답은 분류만(상태 변경 없음).
import tryout
tryout.install(app,sys.modules[__name__])
