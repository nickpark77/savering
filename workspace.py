"""Unified task workspace; links request, AI analysis, calls and exports."""
import json,re,secrets
from fastapi import Depends,HTTPException,Request
from fastapi.responses import Response
from pydantic import BaseModel,Field
from typing import Literal
import integrations as i
CORE=None

class Attachment(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    text:str=Field(max_length=6000)
class TaskInput(BaseModel):
    request:str=Field(min_length=3,max_length=3000)
    mode:Literal["LIVE","TRAINING"]="LIVE"
    attachments:list[Attachment]=Field(default_factory=list,max_length=3)
    count:Literal[40,80]=40

def initialize(core):
    global CORE
    CORE=core
    with core.db() as db:
        db.executescript("""
CREATE TABLE IF NOT EXISTS workspace_tasks(campaign_id TEXT PRIMARY KEY REFERENCES campaigns(id),mode TEXT NOT NULL,request TEXT NOT NULL,attachments_json TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS workspace_calls(call_id TEXT PRIMARY KEY REFERENCES live_calls(id),campaign_id TEXT NOT NULL REFERENCES campaigns(id));
""")

def metadata(db,camp):
    r=db.execute("SELECT * FROM workspace_tasks WHERE campaign_id=?",(camp["id"],)).fetchone()
    return {"mode":r["mode"],"request":r["request"],"attachments":json.loads(r["attachments_json"])} if r else {"mode":"TRAINING","request":camp["basis"],"attachments":[]}

def bundle(cid,u,req):
    try:i.real_user(req);unlocked=True
    except HTTPException:unlocked=False
    with CORE.db() as db:
        camp=CORE.campaign(db,cid,u);meta=metadata(db,camp)
        view=CORE.data_view(db,camp,u)
        jobs=[] if u["role"]=="helper" else [dict(r) for r in db.execute("SELECT id,status,result_json,error,model,created_at,finished_at,duration,tokens FROM agent_jobs WHERE campaign_id=? AND kind='SUPERVISE' ORDER BY created_at DESC",(cid,))]
        calls=[] if not unlocked else [dict(r) for r in db.execute("SELECT l.id,l.recipient_mask,l.status,l.outcome,l.cancel_requested,l.created_at,l.updated_at FROM live_calls l JOIN workspace_calls w ON w.call_id=l.id WHERE w.campaign_id=? ORDER BY l.created_at DESC",(cid,))]
    return {**view,"task":meta,"analysis":jobs,"calls":calls,"calls_locked":not unlocked,"integration":i.readiness()}

def install(app,core):
    global CORE
    CORE=core
    @app.get("/api/workspaces")
    def listing(u=Depends(core.user)):
        with core.db() as db:
            return [dict(r) for r in db.execute("SELECT c.id,c.title,c.status,c.created_at,COALESCE(w.mode,'TRAINING') mode,(SELECT status FROM agent_jobs a WHERE a.campaign_id=c.id AND kind='SUPERVISE' ORDER BY a.created_at DESC LIMIT 1) ai_status FROM campaigns c LEFT JOIN workspace_tasks w ON c.id=w.campaign_id WHERE c.org=? ORDER BY c.created_at DESC",(u["org"],))]
    @app.post("/api/workspaces")
    def create(b:TaskInput,u=Depends(core.user)):
        core.roles(u,"operator")
        if sum(len(x.text) for x in b.attachments)>12000:raise HTTPException(422,"첨부 내용은 합계 12,000자 이내로 줄여 주세요.")
        text=b.request+"\n"+"\n".join(x.text for x in b.attachments)
        if len(text.encode("utf-8"))>5000:raise HTTPException(422,"요청과 첨부가 깁니다. 약 1,500자 분량의 짧은 업무 메모로 줄여 주세요.")
        if re.search(r"(?:01[016789][ -]?\d{3,4}[ -]?\d{4}|\+82[ -]?\d{8,11})",text):raise HTTPException(422,"실제 전화번호는 요청·첨부에 넣지 마세요. 동의된 시험번호는 비공개 설정으로 관리합니다.")
        for a in b.attachments:
            if not a.name.lower().endswith((".txt",".md",".csv")):raise HTTPException(422,"TXT·MD·CSV 자료만 첨부할 수 있습니다.")
            a.name=a.name.replace("\\","/").rsplit("/",1)[-1]
        with core.db() as db:
            if db.execute("SELECT COUNT(*) FROM campaigns WHERE org=?",(u["org"],)).fetchone()[0]>=100:raise HTTPException(409,"작업 한도에 도달했습니다.")
            c=core.Create(title=b.request.strip().split("\n")[0][:60],message=i.SCRIPT if b.mode=="LIVE" else "[모의 훈련] 대피 시작은 1번, 도움 요청은 2번입니다. 실제 재난 지시가 아닌 훈련입니다.",basis=b.request[:200],count=b.count)
            cid=core.create_campaign(db,c,u)
            if b.mode=="LIVE":
                db.execute("DELETE FROM participants WHERE campaign_id=?",(cid,))
                db.execute("UPDATE events SET detail='동의된 본인 번호 전화 시험 작업 생성 · 합성 주민 생성 없음' WHERE campaign_id=? AND kind='CAMPAIGN_CREATED'",(cid,))
            db.execute("INSERT INTO workspace_tasks VALUES(?,?,?,?,?)",(cid,b.mode,b.request,json.dumps([a.model_dump() for a in b.attachments],ensure_ascii=False),core.now()))
        error=None
        try:job=i.queue_analysis(cid,u["org"])
        except HTTPException as e:job=None;error=e.detail
        return {"id":cid,"analysis":job,"analysis_error":error}
    @app.get("/api/workspaces/{cid}")
    def get(cid:str,req:Request,u=Depends(core.user)):
        return bundle(cid,u,req)
    @app.post("/api/workspaces/{cid}/calls")
    def call(cid:str,b:i.LiveRequest,u=Depends(core.user),owner=Depends(i.real_user)):
        core.roles(u,"operator")
        with core.db() as db:
            camp=core.campaign(db,cid,u)
            if metadata(db,camp)["mode"]!="LIVE":raise HTTPException(409,"실제 전화는 본인 번호 시험 작업에서만 가능합니다.")
            if camp["status"]=="CANCELLED":raise HTTPException(409,"취소된 작업입니다.")
            a=db.execute("SELECT status FROM agent_jobs WHERE campaign_id=? AND kind='SUPERVISE' ORDER BY created_at DESC LIMIT 1",(cid,)).fetchone()
            if not a or a[0]!="COMPLETE":raise HTTPException(409,"AI 분석을 완료한 뒤 시험 안내를 확인해 주세요.")
        return i.queue_call(cid+":"+b.request_key,campaign_id=cid)
    @app.post("/api/workspaces/{cid}/calls/{call_id}/cancel")
    def cancel(cid:str,call_id:str,u=Depends(core.user),owner=Depends(i.real_user)):
        core.roles(u,"operator")
        with core.db() as db:
            core.campaign(db,cid,u)
            if not db.execute("SELECT 1 FROM workspace_calls WHERE campaign_id=? AND call_id=?",(cid,call_id)).fetchone():raise HTTPException(404,"이 작업의 통화가 아닙니다.")
        return i.cancel_call(call_id)
    @app.get("/api/workspaces/{cid}/export/{fmt}")
    def export(cid:str,fmt:Literal["json","txt"],req:Request,u=Depends(core.user)):
        core.roles(u,"operator","approver","field")
        b=bundle(cid,u,req)
        d={"provider_selection":b["integration"].get("selection"),"title":b["campaign"]["title"],"request":b["task"]["request"],"mode":b["task"]["mode"],"attachments":b["task"]["attachments"],"analysis":b["analysis"],"phone_state":b["integration"]["phone_state"],"calls":b["calls"],"calls_locked":b["calls_locked"],"training_counts":b["counts"] if b["task"]["mode"]=="TRAINING" else None}
        if fmt=="json":body=json.dumps(d,ensure_ascii=False,indent=2)
        else:
            lines=[d["title"],"요청: "+d["request"],"자료 구분: "+("본인 번호 전화 시험" if d["mode"]=="LIVE" else "합성 주민 훈련"),"전화 연결: "+d["phone_state"]]
            lines += ["연동 선정: "+d["provider_selection"]["title"],"현재 분석 AI: 로컬 Ollama · 선정 클라우드 AI 미연결","미확인 조건: "+" / ".join(d["provider_selection"]["blockers"])]
            for a in d["analysis"]:
                lines.append("\nAI 분석 상태: "+a["status"])
                if a["result_json"]:
                    r=json.loads(a["result_json"]);lines += [r.get("summary",""),r.get("next_action","")]
            lines.append("\n통화 결과: "+("관리 인증 후 내려받을 수 있습니다." if d["calls_locked"] else json.dumps(d["calls"],ensure_ascii=False)))
            lines.append("전화 응답과 현장 도착 확인은 별도로 관리합니다.")
            body="\n".join(lines)
        return Response(body,media_type="application/json" if fmt=="json" else "text/plain; charset=utf-8",headers={"Content-Disposition":'attachment; filename="evac-task-'+cid+'.'+fmt+'"'})
