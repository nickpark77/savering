from test_integrations import live,owner,ready
from test_workspace import task,complete
import json,pytest
import app as core,integrations as i,provider_selection as plan

def test_plan_is_nhn_based_with_line_undecided(live):
 c,cfg=live;p=c.get("/api/integrations/selection").json()
 assert p["revision"]=="3.3" and p["status"]=="NHN_BASED_LINE_PENDING" and p["decision_id"]=="evac-provider-20261016"
 s=p["selection"]
 assert s["csp"]=="NHN_CLOUD" and "179" in s["csp_application"] and "승인 대기" in s["csp_application"]
 assert s["phone_line"]["status"]=="UNDECIDED" and s["phone_line"]["priority"][0].startswith("1순위 기관 전화망") and s["phone_line"]["priority"][1].startswith("2순위 통신사")
 assert "TTS" in s["voice"] and "STT" in s["voice"] and "v3.0" in s["sms"] and "미구현" in s["sms"]
 assert not p["ready_for_calls"]
 assert all(x["support"]=="PENDING" for x in p["components"])
 assert {x["name"]:x["catalog"] for x in p["components"]}["전화 회선 어댑터"]=="UNDECIDED"
 assert len(p["conditions"])==7 and [x["order"] for x in p["conditions"]]==[1,2,3,4,5,6,7] and len(p["sources"])==12
 assert [x["phase"] for x in p["conditions"]].count("LINE_DECISION")==6 and p["conditions"][6]["phase"]=="TEST_MODE_JUDGEMENT"
 rt=p["runtime"]
 assert not any(rt[k] for k in ("phone_connected","phone_adapter_implemented","cloud_ai_connected","tts_connected","stt_connected","sms_adapter_implemented","csp_approved"))
 assert "auth_token" not in json.dumps(p)

def test_decision_sequence_gates_real_dialing():
 p=plan.selection();seq=p["decision_sequence"]
 assert [x["step"] for x in seq]==[1,2,3,4]
 assert "①~⑥" in seq[0]["text"] and "11월" in seq[0]["when"] and "시험 모드" in seq[1]["text"]
 assert "⑦" in seq[2]["text"] and "12월 초" in seq[2]["when"] and "미개방" in seq[3]["text"]
 assert p["blockers"][0].startswith("①") and p["blockers"][6].startswith("⑦") and len(p["blockers"])==8

def test_naver_is_history_and_alternatives_are_conditional():
 p=plan.selection()
 h=p["history"][0]
 assert h["decision_id"]=="evac-provider-20261012" and h["status"]=="SUPERSEDED" and h["selection"]["csp"]=="NAVER_CLOUD"
 comp={x["provider"]:x["decision"] for x in p["comparison"]}
 assert comp["Naver"]=="CSP 변경 승인 시 대안" and comp["KT"]=="기관 제공 시 대안"
 assert comp["기관 전화망"]=="전화 회선 1순위" and comp["통신사·음성발신 사업자"]=="전화 회선 2순위"
 assert "Twilio 자동 대체는 하지 않는다" in p["fallback_policy"] and "NHN 자동 발신" in p["fallback_policy"]

@pytest.mark.parametrize("name",["NHN_CLOUD_LINE_ADAPTER","NAVER_AICALL_WIZCAMPAIGN"])
def test_plan_or_provider_name_never_grants_phone_access(live,monkeypatch,name):
 c,cfg=live;owner(c);ready(cfg)
 cfg.update(phone_provider=name,support_approved=True)
 i.CONFIG.write_text(json.dumps(cfg))
 def forbidden(*a,**kw):raise AssertionError("must not contact a provider")
 monkeypatch.setattr(i,"provider_get",forbidden)
 p=c.get("/api/integrations").json()
 assert p["selection"]["selection"]["csp"]=="NHN_CLOUD" and p["phone_state"]=="WAITING_SUPPORTED_PROVIDER"
 assert p["provider"] is None and not p["account_verified"] and len(p["missing"])==8
 r=c.post("/api/live/preflight");assert r.status_code==409 and "NHN" in r.json()["detail"]
 assert c.post("/api/live/calls",json={"request_key":"no-auto-fallback","acknowledge":True}).status_code==409
 with core.db() as db:assert db.execute("SELECT COUNT(*) FROM live_calls").fetchone()[0]==0

def test_agent_receives_plan_and_actual_runtime(live):
 c,cfg=live;cid=task(c)
 with core.db() as db:p=json.loads(db.execute("SELECT input_json FROM agent_jobs WHERE campaign_id=?",(cid,)).fetchone()[0])["provider_selection"]
 assert p["selected"]["csp"]=="NHN_CLOUD" and p["status"]=="NHN_BASED_LINE_PENDING"
 assert p["actual_runtime"]["ai"]=="LOCAL_OLLAMA" and not p["actual_runtime"]["cloud_ai_connected"]
 assert "개인 유료" in p["constraint"] and "⑦" in p["constraint"] and len(p["missing"])==8 and len(p["decision_sequence"])==4

def test_downloads_include_same_decision(live):
 c,cfg=live;cid=task(c);complete(cid)
 a=c.get("/api/workspaces/"+cid+"/export/json").json()["provider_selection"]
 r=c.get("/api/integrations/selection/export")
 assert r.status_code==200 and "attachment" in r.headers["content-disposition"] and a==r.json()
 txt=c.get("/api/workspaces/"+cid+"/export/txt").text
 assert "NHN Cloud 기반" in txt and "클라우드 AI 미연결" in txt and "발신번호" in txt and "Naver" not in txt.split("미확인 조건")[0]

def test_selection_cannot_be_mutated_by_caller():
 a=plan.selection();a["runtime"]["phone_connected"]=True;a["conditions"].clear()
 b=plan.selection()
 assert not b["runtime"]["phone_connected"] and len(b["conditions"])==7 and not b["ready_for_calls"]

def test_selected_plan_cannot_reuse_legacy_queue(live,monkeypatch):
 from test_integrations import queued,row
 c,cfg=live;call=queued(c,cfg)
 cfg["phone_provider"]="NHN_CLOUD_LINE_ADAPTER";i.CONFIG.write_text(json.dumps(cfg))
 class Forbidden:
  def __init__(self,*a,**kw):raise AssertionError("legacy fallback prohibited")
 monkeypatch.setattr(i.httpx,"Client",Forbidden);i.dispatch_once()
 assert row(call)["status"]=="BLOCKED"

def test_condition_numbering_not_duplicated():
 p=plan.selection()
 assert all(not b.startswith(m+" "+m) for b in p["blockers"] for m in "①②③④⑤⑥⑦")
 assert [b[0] for b in p["blockers"][:7]]==list("①②③④⑤⑥⑦")
