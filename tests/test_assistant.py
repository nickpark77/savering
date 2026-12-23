"""v3.6.0 AI 도우미: mocked local model, validation against DB numbers, deterministic fallbacks, no state change."""
import ast,json,time
from pathlib import Path
import pytest,httpx
from test_workflow import client,login,make,approve,run,get,event
import app as mod,assistant as a
ROOT=Path(__file__).resolve().parents[1]
TABLES=("campaigns","participants","jobs","events","conflicts","agent_jobs","live_calls","workspace_tasks","workspace_calls")

@pytest.fixture
def sync(monkeypatch):monkeypatch.setattr(a,"SYNC",True)
def mock(monkeypatch,fn):
    calls=[]
    def m(system,payload,schema,num_predict=300):
        calls.append(payload);out=fn(payload,schema)
        if isinstance(out,Exception):raise out
        return schema.model_validate(out).model_dump(),1.23,"qwen3:4b"
    monkeypatch.setattr(a,"model_call",m);return calls
def counts():
    with mod.db() as db:return {t:db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
def ready(c):
    cid=make(c);approve(c,cid);run(c,cid);return cid

def test_briefing_ai_reorders_db_fact_sentences(client,sync,monkeypatch):
    cid=ready(client)
    mock(monkeypatch,lambda p,s:{"sentences":[p["facts_text"][1],p["facts_text"][0],"지금은 도움 요청 주민에게 조력자를 먼저 배정하세요."]})
    r=client.post("/api/assistant/"+cid+"/briefing").json()
    assert r["status"]=="DONE" and r["source"]=="AI" and r["model"]=="로컬 AI" and r["duration"]==1.23 and r["label"]=="AI 초안·추천 — 담당자 확인 필요"
    t=client.get("/api/dashboard/"+cid).json()["tiles"]
    assert r["result"]["sentences"][0].startswith("도움 요청 "+str(t["help"])+"명")

def test_briefing_with_right_numbers_but_wrong_meaning_falls_back(client,sync,monkeypatch):
    cid=ready(client);t=client.get("/api/dashboard/"+cid).json()["tiles"]
    mock(monkeypatch,lambda p,s:{"sentences":["전체 "+str(t["total"])+"명 중 "+str(t["departed"])+"명이 대피를 완료했습니다.",p["facts_text"][0],"끝입니다."]})
    r=client.post("/api/assistant/"+cid+"/briefing").json()
    assert r["source"]=="FALLBACK" and r["note"]=="VALIDATION:숫자 문장이 DB 사실 문장과 다름"

def test_briefing_with_invented_number_falls_back_to_rule_summary(client,sync,monkeypatch):
    cid=ready(client)
    mock(monkeypatch,lambda p,s:{"sentences":["대상 999명 중 응답 777명입니다.","모두 괜찮습니다.","끝."]})
    r=client.post("/api/assistant/"+cid+"/briefing").json()
    assert r["source"]=="FALLBACK" and r["note"].startswith("VALIDATION:DB에 없는 숫자") and "777" in r["note"]
    t=client.get("/api/dashboard/"+cid).json()["tiles"]
    assert r["result"]["sentences"][0]=="대상 "+str(t["total"])+"명 중 전화 응답 "+str(t["responded"])+"명, 미응답·연결 실패 "+str(t["unanswered"])+"명, 도착 확인 "+str(t["arrived"])+"명입니다."
    assert 3<=len(r["result"]["sentences"])<=5

def test_rule_briefing_numbers_all_come_from_db(client):
    cid=ready(client)
    with mod.db() as db:f=a.facts(db,mod.campaign(db,cid,{"org":"demo"}),{"org":"demo","role":"operator"})
    fb=a.brief_fallback(f);assert a.brief_valid(fb,f) is None

def test_model_timeout_and_error_use_template(client,sync,monkeypatch):
    cid=ready(client)
    mock(monkeypatch,lambda p,s:httpx.ReadTimeout("slow"))
    r=client.post("/api/assistant/"+cid+"/draft").json()
    assert r["source"]=="FALLBACK" and r["note"].startswith("TIMEOUT") and "1번" in r["result"]["call_script"] and "훈련" in r["result"]["sms_text"]
    mock(monkeypatch,lambda p,s:RuntimeError("down"))
    r=client.post("/api/assistant/"+cid+"/briefing").json();assert r["source"]=="FALLBACK" and r["note"]=="MODEL_ERROR:RuntimeError"

def test_draft_slots_assembled_and_validated(client,sync,monkeypatch):
    cid=ready(client);c=get(client,cid)["campaign"];d=c["destination"]
    good={"greeting":"가람마을 주민께 산불 대피 확인 전화를 드립니다.","situation":"대피 여부를 확인하고 있습니다.",
          "action_1":d+"로 대피를 시작하셨다면 1번을 눌러 주세요.","help_2":"도움이 필요하시면 2번을 눌러 주세요.","sms_text":d+"로 대피해 주세요."}
    mock(monkeypatch,lambda p,s:good);r=client.post("/api/assistant/"+cid+"/draft").json()
    x=r["result"];assert r["source"]=="AI",r["note"];assert x["call_script"].startswith("[모의 훈련] 가람마을 주민께") and x["call_script"].endswith("실제 재난 지시가 아닌 훈련입니다.")
    assert x["slots"]["행동 1번"]==good["action_1"] and x["slots"]["대피 장소"]==d and x["sms_text"].startswith("[모의 훈련]")
    bads=[dict(good,help_2="걷기 어려운 분이시면 도움이 필요하시면 2번을 눌러 주세요."),          # doubled conditional
          dict(good,action_1="대피소로 대피를 시작하셨다면 1번을 눌러 주세요."),                  # place name missing
          dict(good,help_2="도움이 필요하면 1번 다음 2번을 눌러 주세요."),
          dict(good,sms_text="문의 010-1234-5678"),dict(good,sms_text="대피하셨으면 1번, 도움 필요하면 2번으로 답장 주세요."),dict(good,sms_text="http://x.example 확인"),
          dict(good,situation="지금 산불이 번지고 있어 매우 위험하니 서둘러 짐을 챙겨 이웃과 함께 안전한 곳으로 이동하셔야 하는 상황입니다.")]
    for bad in bads:
        mock(monkeypatch,lambda p,s,b=bad:b);r=client.post("/api/assistant/"+cid+"/draft").json()
        assert r["source"]=="FALLBACK" and r["note"].startswith("VALIDATION"),(bad,r["note"])
    assert get(client,cid)["campaign"]["message"]!=good["action_1"]          # never auto-applied

def test_fallback_draft_is_fluent_and_valid(client):
    cid=ready(client)
    with mod.db() as db:f=a.facts(db,mod.campaign(db,cid,{"org":"demo"}),{"org":"demo","role":"operator"})
    fb=a.draft_fallback(f)
    assert a.fluency(fb["call_script"]) is None and a.fluency(fb["sms_text"]) is None and a.draft_valid(fb,f) is None
    assert "(으)로" not in fb["call_script"] and len(fb["sms_text"])<=90

def test_elapsed_wording_is_bounded():
    assert a.elapsed_label(5984)=="하루 이상 경과" and a.elapsed_label(200)=="3시간 이상 경과" and a.elapsed_label(70)=="1시간 이상 경과" and a.elapsed_label(31)=="30분 이상 경과"
    from datetime import datetime,timezone,timedelta
    old=(datetime.now(timezone.utc)-timedelta(hours=99)).isoformat()
    s,fs=a.score({"support":"NONE","need":"","contact":"NO_ANSWER","attempts":1,"shared":0},old)
    assert s==20 and fs==[("ELAPSED","하루 이상 경과",20)]

def test_intent_prompt_has_definitions_and_colloquial_examples():
    for w in ("1단계 HELP","2단계 DEPARTED","3단계 UNCLEAR","HELP가 먼저","미래·조건","혼자 못 나오셔","좀 와 줘","나와 뿟다","바람 잦아들면","아직 방이야"):assert w in a.INTENT_SYS,w   # v4.1 지시문

def test_priority_rules_order_and_ai_reasons(client,sync,monkeypatch):
    cid=ready(client)
    def reasons(p,s):return {"reasons":[{"label":x["label"],"reason":"요인: "+", ".join(x["factors"])} for x in p["people"]]}
    mock(monkeypatch,reasons);r=client.post("/api/assistant/"+cid+"/priority").json()
    items=r["result"]["items"];assert items and r["source"]=="AI" and r["result"]["auto_assign"] is False
    scores=[x["score"] for x in items];assert scores==sorted(scores,reverse=True)
    assert items[0]["factors"][0]["key"]=="HELP" and all(x["reason_source"]=="AI" for x in items)
    for x in items:assert x["score"]==sum(f["points"] for f in x["factors"])
    mock(monkeypatch,lambda p,s:{"reasons":[{"label":x["label"],"reason":"999명이 안전합니다"} for x in p["people"]]})
    r=client.post("/api/assistant/"+cid+"/priority").json()
    assert r["source"]=="FALLBACK" and all(x["reason_source"]=="RULE" and x["reason"].endswith("우선 확인 권장") for x in r["result"]["items"])

def test_priority_score_factors():
    s,fs=a.score({"support":"REQUESTED","need":"보행 지원","contact":"FAILED","attempts":2,"shared":1},None)
    assert s==100+40+30+10 and [k for k,_,_ in fs]==["HELP","WALK","FAIL_REPEAT","SHARED"]
    s,fs=a.score({"support":"NONE","need":"","contact":"FAILED","attempts":1,"shared":0},None);assert s==15

def test_intent_demo_ai_and_keyword_fallback_without_storing_text(client,sync,monkeypatch):
    cid=ready(client);text="다리가 아파서 혼자 못 가요"
    mock(monkeypatch,lambda p,s:{"intent":"HELP"});r=client.post("/api/assistant/"+cid+"/intent",json={"text":text}).json()
    assert r["source"]=="AI" and r["result"]["intent"]=="HELP" and r["result"]["input_chars"]==len(text)
    mock(monkeypatch,lambda p,s:RuntimeError("x"));r=client.post("/api/assistant/"+cid+"/intent",json={"text":"지금 대피소로 가고 있어요"}).json()
    assert r["source"]=="FALLBACK" and r["result"]["intent"]=="DEPARTED"
    with mod.db() as db:dump=json.dumps([dict(x) for x in db.execute("SELECT * FROM assistant_runs")],ensure_ascii=False)
    assert text not in dump and "가고 있어요" not in dump

def test_async_returns_provisional_fallback_immediately(client,monkeypatch):
    cid=ready(client);monkeypatch.setattr(a,"SYNC",False)
    def slow(p,s):
        time.sleep(0.5);return {"sentences":[p["facts_text"][0],"현장 확인이 필요합니다.","배정을 먼저 하세요."]}
    mock(monkeypatch,slow)
    t=time.time();r=client.post("/api/assistant/"+cid+"/briefing").json();assert time.time()-t<0.4
    assert r["status"]=="RUNNING" and r["provisional"] and len(r["result"]["sentences"])>=3
    for _ in range(40):
        x=client.get("/api/assistant/runs/"+r["id"]).json()
        if x["status"]=="DONE":break
        time.sleep(0.1)
    assert x["status"]=="DONE" and x["source"]=="AI"
    assert client.get("/api/assistant/"+cid+"/latest").json()["runs"]["briefing"]["id"]==r["id"]

def test_assistant_never_changes_state_and_respects_roles(client,sync,monkeypatch):
    cid=make(client);mock(monkeypatch,lambda p,s:RuntimeError("x"))
    before=counts();camp=get(client,cid)["campaign"]
    for k in ("draft","briefing","priority"):assert client.post("/api/assistant/"+cid+"/"+k).status_code==200
    assert client.post("/api/assistant/"+cid+"/intent",json={"text":"도와주세요"}).status_code==200
    assert counts()==before and get(client,cid)["campaign"]==camp and camp["status"]=="DRAFT"
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==409
    login(client,"helper");assert client.post("/api/assistant/"+cid+"/briefing").status_code==403
    client.cookies.clear();assert client.post("/api/assistant/"+cid+"/briefing").status_code in (401,403)

def test_assistant_module_has_no_dispatch_or_write_paths():
    tree=ast.parse((ROOT/"assistant.py").read_text())
    idents={n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}|{n.attr for n in ast.walk(tree) if isinstance(n,ast.Attribute)}
    for w in ["dispatch","dispatch_once","queue_call","approve","tick","call_result","create_campaign","cancel_call","queue_analysis"]:assert w not in idents,w
    sql=" ".join(n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str)).upper()
    for t in ("CAMPAIGNS","PARTICIPANTS","JOBS","EVENTS","LIVE_CALLS"):
        assert "UPDATE "+t not in sql and "INSERT INTO "+t not in sql and "DELETE FROM "+t not in sql
    for f in ("integrations.py","workspace.py","dashboard.py","provider_selection.py"):assert "assistant" not in (ROOT/f).read_text(),f
    for fn in [n for n in ast.walk(ast.parse((ROOT/"app.py").read_text())) if isinstance(n,ast.FunctionDef) and n.name in {"approve","dispatch","tick","work","call_result","create_campaign","retry"}]:
        assert "assistant" not in ast.unparse(fn)
