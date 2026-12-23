"""v4.3.0 가구·집 전화·보호자 모의 알림·조력자 3겹·자동 인계·119·조력자 부족·발신 순서·연결 단위 두절·내보내기·모델명 비공개."""
import os,re,json
from datetime import datetime,timezone,timedelta
from test_workflow import client,login,make,approve,run,get,event
import app as mod,resilience,dashboard,tryout
MSG="[모의 훈련] 1번 대피 시작, 2번 도움 요청입니다."

def q(sql,*a):
    with mod.db() as db:return [dict(r) for r in db.execute(sql,a)]
def hh_sizes(cid):return sorted(r["n"] for r in q("SELECT COUNT(*) n FROM participants WHERE campaign_id=? GROUP BY household_id",cid))

def test_household_generation_counts(client):
    for count,hh,(s1,s2,s3) in ((40,30,(22,6,2)),(80,60,(44,12,4))):
        cid=make(client,count);sz=hh_sizes(cid)
        assert len(sz)==hh and (sz.count(1),sz.count(2),sz.count(3))==(s1,s2,s3) and sum(sz)==count
        assert {r["area"] for r in q("SELECT area FROM households WHERE campaign_id=?",cid)}=={"1반","2반","3반","4반"}
        rows=q("SELECT p.*,h.home_phone FROM participants p JOIN households h ON h.id=p.household_id WHERE p.campaign_id=?",cid)
        assert all(r["shared"]==(r["home_phone"] is not None) for r in rows)   # 다인 가구 = 집 전화 공유
        assert all(re.fullmatch(r"SIM-G\d{4}",r["guardian_id"]) for r in rows)
        assert all(r["has_mobile"] for r in rows if r["home_phone"] is None)   # 1인 가구 = 휴대폰
    d=client.get("/api/dashboard/"+cid).json();assert d["tiles"]["households"]==60 and len(d["households"])==60

def test_migration_adds_columns_without_rebuild(tmp_path,monkeypatch):
    import sqlite3
    db=tmp_path/"old.sqlite3";monkeypatch.setattr(mod,"DB",db)
    with sqlite3.connect(db) as c:c.executescript((mod.ROOT/"schema.sql").read_text().split("CREATE TABLE IF NOT EXISTS households")[0])
    mod.initialize();mod.initialize()   # 두 번 돌려도 안전
    with sqlite3.connect(db) as c:
        cols={r[1] for r in c.execute("PRAGMA table_info(participants)")}
        assert {"household_id","has_mobile","guardian_id","rescue_119","esc_stage"}<=cols
        assert "CHECK(contact IN" in c.execute("SELECT sql FROM sqlite_master WHERE name='participants'").fetchone()[0]
        assert c.execute("SELECT tier,can_visit,area FROM helpers WHERE id='demo-h13'").fetchone()==(2,1,"")

def test_home_phone_first_then_mobile_one_by_one(client):
    cid=make(client);approve(client,cid)
    client.post(f"/api/campaigns/{cid}/dispatch")
    first=q("SELECT p.label,p.household_id,p.has_mobile,h.home_phone FROM jobs j JOIN participants p ON p.id=j.participant_id JOIN households h ON h.id=p.household_id WHERE j.campaign_id=?",cid)
    homes=[r for r in first if r["home_phone"]]
    assert len(first)==30 and len({r["household_id"] for r in first})==30   # 가구당 한 통
    assert all(not r["has_mobile"] for r in homes)                        # 집 전화 = 휴대폰 없는 대표 식구에게
    for _ in range(30):mod.tick()
    # 집 전화가 받지 않거나 실패한 가구는 휴대폰 식구에게 같은 회차까지만
    for h in q("SELECT DISTINCT p.household_id FROM jobs j JOIN participants p ON p.id=j.participant_id WHERE j.campaign_id=? AND j.result IN ('no_answer','failed') AND p.has_mobile=0",cid):
        ms=q("SELECT p.id,p.has_mobile,(SELECT COUNT(*) FROM jobs WHERE participant_id=p.id) n FROM participants p WHERE household_id=? ",h["household_id"])
        assert all(m["n"]==1 for m in ms if m["has_mobile"])
        ev=[e["kind"] for e in q("SELECT kind FROM events WHERE campaign_id=? AND kind='HOME_TO_MOBILE' AND participant_id IN (SELECT id FROM participants WHERE household_id=?)",cid,h["household_id"])]
        assert ev==(["HOME_TO_MOBILE"] if any(m["has_mobile"] for m in ms) else [])
    # 재확인: 집 전화 2회 · 휴대폰 각 2회 상한
    client.post(f"/api/campaigns/{cid}/retry")
    for _ in range(30):mod.tick()
    assert client.post(f"/api/campaigns/{cid}/retry").json()["queued"]==0
    assert max(r["n"] for r in q("SELECT COUNT(*) n FROM jobs WHERE campaign_id=? GROUP BY participant_id",cid))<=2
    tl=client.get(f"/api/dashboard/{cid}/people/"+q("SELECT p.id FROM participants p JOIN households h ON h.id=p.household_id WHERE p.campaign_id=? AND h.home_phone IS NOT NULL AND p.has_mobile=1",cid)[0]["id"]).json()["timeline"]
    assert any(t["label"].startswith("집 전화(모의)") for t in tl)

def home(client,kind):
    cid=make(client);approve(client,cid);client.post(f"/api/campaigns/{cid}/dispatch")
    with mod.db() as db:
        c=dict(db.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone())
        hid=db.execute("SELECT id FROM households WHERE campaign_id=? AND home_phone IS NOT NULL ORDER BY rowid LIMIT 1",(cid,)).fetchone()[0]
        rep=mod.home_rep(db,hid);db.execute("UPDATE jobs SET status='DONE',result=? WHERE participant_id=?",(kind,rep))
        mod.home_result(db,c,hid,kind,1,"t-"+kind,"test")
    return cid,hid,q("SELECT * FROM participants WHERE household_id=?",hid)

def test_home_key1_all_departed_not_arrived(client):
    cid,hid,ms=home(client,"departed")
    assert all(m["contact"]=="RESPONDED" and m["evacuation"]=="DEPARTED" for m in ms)
    assert get(client,cid)["counts"]["arrived"]==0
    assert all("식구" in e["detail"] and "도착 아님" in e["detail"] for e in q("SELECT detail FROM events WHERE kind='DTMF_1' AND participant_id IN (SELECT id FROM participants WHERE household_id=?)",hid))

def test_home_key2_all_requested_and_guardian_mock(client):
    cid,hid,ms=home(client,"help")
    assert all(m["support"]=="REQUESTED" and m["evacuation"]=="UNCONFIRMED" and m["esc_since"] for m in ms)
    det=[e["detail"] for e in q("SELECT detail FROM events WHERE kind='DTMF_2' AND participant_id IN (SELECT id FROM participants WHERE household_id=?)",hid)]
    assert len(det)==len(ms) and all("누가 도움이 필요한지" in d for d in det)
    g=q("SELECT * FROM guardian_alerts WHERE participant_id IN (SELECT id FROM participants WHERE household_id=?)",hid)
    assert len(g)==len(ms) and {x["reason"] for x in g}=={"HELP"}
    assert all("실제 발송 없음" in e["detail"] for e in q("SELECT detail FROM events WHERE kind='GUARDIAN_MOCK' AND campaign_id=?",cid))
    d=client.get("/api/dashboard/"+cid).json();p=next(x for x in d["people"] if x["household_id"]==hid)
    assert client.get(f"/api/dashboard/{cid}/people/{p['id']}").json()["guardian_alerts"][0]["reason_label"]=="도움 요청"

def test_guardian_mock_when_all_attempts_fail(client):
    cid=make(client);approve(client,cid);run(client,cid);client.post(f"/api/campaigns/{cid}/retry")
    for _ in range(30):mod.tick()
    un=q("SELECT p.* FROM participants p WHERE campaign_id=? AND contact IN ('NO_ANSWER','FAILED')",cid)
    assert un
    with mod.db() as db:
        for p in un:assert mod.exhausted(db,p)
    assert {r["participant_id"] for r in q("SELECT participant_id FROM guardian_alerts WHERE reason='UNREACHED' AND campaign_id=?",cid)}=={p["id"] for p in un if p["guardian_id"]}

def test_partial_departure_speech_rule():
    for t in ("남편은 나갔는데 나는 못 나가요","아들은 먼저 갔고 저는 아직 집에 있어요"):assert tryout.PARTIAL.search(t)
    for t in ("다 같이 나가는 중이에요","다리가 불편해서 못 나가요"):assert not tryout.PARTIAL.search(t)

def test_try_home_experience_household_flow(client,monkeypatch):
    monkeypatch.setenv("EVAC_TRY_AI","0")
    s=client.post("/api/try/session?home=1",json={}).json()["state"]
    assert s["home"] and len(s["members"])==3 and "한 분이라도 도움이 필요하시면 2번" in s["script"]
    r=client.post("/api/try/speech?home=1",json={"text":"남편은 나갔는데 나는 못 나가요"}).json()
    assert r["partial"] and r["intent"] in ("HELP","UNCLEAR") and r["needs_human"]
    assert all(m["support"]=="NONE" for m in r["state"]["members"])   # 말만으로 상태 변경 없음
    r=client.post("/api/try/respond?home=1",json={"kind":"help"}).json()
    assert all(m["support"]=="REQUESTED" for m in r["state"]["members"])
    p=client.post("/api/try/session",json={}).json()["state"];assert not p["home"]   # 개인 체험 유지

def test_helper_tiers_and_visit_only_assignment(client):
    cid=make(client);approve(client,cid);run(client,cid)
    hs={h["id"]:h for h in client.get("/api/dashboard/"+cid).json()["helpers"]}
    assert hs["demo-h01"]["tier"]==1 and hs["demo-h13"]["tier"]==2 and hs["demo-h16"]["tier"]==3 and hs["demo-h03"]["can_visit"]==0
    req=[p for p in get(client,cid)["people"] if p["support"]=="REQUESTED"]
    assert event(client,cid,req[0]["id"],"assign",helper_id="demo-h03").status_code==422          # 옆집 확인만(방문 불가)
    other=next(p for p in req if p["area"]!="1반")
    assert event(client,cid,other["id"],"assign",helper_id="demo-h01").status_code==422            # 1겹은 자기 반만
    assert event(client,cid,other["id"],"assign",helper_id="demo-h13").status_code==200            # 2겹은 모든 반

def test_auto_escalation_to_119(client):
    cid=make(client);approve(client,cid);run(client,cid)
    p=next(x for x in get(client,cid)["people"] if x["support"]=="REQUESTED")
    for _ in range(3):mod.tick()   # 합성 훈련은 실제 시각으로 저절로 넘어가지 않는다
    assert q("SELECT esc_stage FROM participants WHERE id=?",p["id"])[0]["esc_stage"]==0
    login(client,"approver");assert client.post(f"/api/campaigns/{cid}/simulate-time",json={}).status_code==403;login(client,"operator")
    stages=[]
    for _ in range(3):
        assert client.post(f"/api/campaigns/{cid}/simulate-time",json={"participant_id":p["id"]}).json()["minutes"]==10
        r=q("SELECT p.esc_stage,p.rescue_119,h.tier FROM participants p LEFT JOIN helpers h ON h.id=p.helper_id WHERE p.id=?",p["id"])[0];stages.append((r["esc_stage"],r["tier"],r["rescue_119"]))
    assert stages[0]==(1,2,0) and stages[1]==(2,3,0) and stages[2][0]==3 and stages[2][2]==1
    kinds=[e["kind"] for e in q("SELECT kind FROM events WHERE participant_id=? ORDER BY received_at",p["id"])]
    assert kinds.count("ESCALATED")==2 and kinds[-1]=="RESCUE_119"
    assert all("자동 인계(규칙)" in e["detail"] for e in q("SELECT detail FROM events WHERE participant_id=? AND kind IN ('ESCALATED','RESCUE_119')",p["id"]))
    d=client.get("/api/dashboard/"+cid).json();assert [r["id"] for r in d["rescues"]]==[p["id"]]
    assert next(x for x in d["people"] if x["id"]==p["id"])["priority"]=="HELP"
    # 수락(ACCEPTED)된 요청은 인계하지 않는다
    q2=next(x for x in get(client,cid)["people"] if x["support"]=="NONE" and x["area"]=="1반" and x["contact"]=="RESPONDED")
    assert event(client,cid,q2["id"],"help",identity_confirmed=True).status_code==200   # 담당자가 받은 2번 응답
    event(client,cid,q2["id"],"assign",helper_id="demo-h01");login(client,"helper");event(client,cid,q2["id"],"accept");login(client,"operator")
    client.post(f"/api/campaigns/{cid}/simulate-time",json={})
    assert q("SELECT esc_stage,support FROM participants WHERE id=?",q2["id"])[0]=={"esc_stage":0,"support":"ACCEPTED"}

def test_escalation_realtime_for_live_or_env(client,monkeypatch):
    cid=make(client);approve(client,cid);run(client,cid)
    p=next(x for x in get(client,cid)["people"] if x["support"]=="REQUESTED")
    with mod.db() as db:db.execute("UPDATE participants SET esc_since=? WHERE id=?",((datetime.now(timezone.utc)-timedelta(minutes=11)).isoformat(),p["id"]))
    monkeypatch.setenv("EVAC_ESCALATION_REALTIME","1");monkeypatch.setenv("EVAC_ESCALATION_MIN","10");mod.tick()
    assert q("SELECT esc_stage FROM participants WHERE id=?",p["id"])[0]["esc_stage"]==1

def test_manual_119(client):
    cid=make(client);approve(client,cid);run(client,cid)
    p=get(client,cid)["people"][0]
    login(client,"helper");assert event(client,cid,p["id"],"rescue_119").status_code==403
    login(client,"field");assert event(client,cid,p["id"],"rescue_119").status_code==200
    assert event(client,cid,p["id"],"rescue_119").status_code==409
    r=q("SELECT rescue_119,rescue_119_at FROM participants WHERE id=?",p["id"])[0];assert r["rescue_119"]==1 and r["rescue_119_at"]
    assert q("SELECT detail FROM events WHERE participant_id=? AND kind='RESCUE_119'",p["id"])[0]["detail"].endswith("실제 신고 없음")

def test_shortage_counts_people_and_no_double_count():
    H=[{"tier":1,"can_visit":1,"area":"1반","capacity":4},{"tier":1,"can_visit":0,"area":"2반","capacity":4},{"tier":2,"can_visit":1,"area":"","capacity":4},{"tier":3,"can_visit":1,"area":"","capacity":4}]
    P=lambda a,need="",support="NONE",**k:{"area":a,"need":need,"support":support,"evacuation":"UNCONFIRMED",**k}
    couple=[P("2반","보행 지원"),P("2반","보행 지원")]   # 부부 둘 = 2자리
    cv=resilience.coverage(couple*3+[P("1반",support="REQUESTED")],H)
    a={r["area"]:r for r in cv["areas"]}
    assert a["2반"]["need"]==6 and a["2반"]["local"]==0 and a["2반"]["pool_used"]==4 and a["2반"]["shortage"]==2 and a["1반"]["shortage"]==0
    assert cv["shortage"]==2   # 2겹 4자리를 두 반에 중복으로 세지 않는다
    H[2]["load"]=4             # 이미 다 쓴 2겹은 남은 자리 0
    assert resilience.coverage(couple,H)["shortage"]==2
    assert resilience.coverage([P("2반",support="ASSIGNED",helper_id="x")],H)["shortage"]==0   # 이미 배정 = 덮임
    asm=resilience.coverage([P("2반",support="REQUESTED") for _ in range(11)],[],vehicle=10)["areas"][0]
    assert asm["assembly"] and asm["vehicles"]==2

def test_shortage_banner_data_and_call_order_in_check(client):
    r=client.post("/api/campaigns",json={"title":"평시 점검","message":MSG,"count":40,"hazard":"CHECK"});cid=r.json()["id"]
    d=client.get("/api/dashboard/"+cid).json()
    four=next(a for a in d["coverage"]["areas"] if a["area"]=="4반")
    assert four["need"]>=5 and four["local"]==0 and d["coverage"]["shortage"]>0   # 평시 점검(발신 전)에도 부족 표시
    approve(client,cid);client.post(f"/api/campaigns/{cid}/dispatch")
    order=[r["area"] for r in q("SELECT p.area FROM jobs j JOIN participants p ON p.id=j.participant_id WHERE j.campaign_id=? ORDER BY j.created_at,j.id",cid)]
    n4=order.count("4반");assert order[:n4]==["4반"]*n4   # 부족 반(고령 마을) 가구 먼저
    assert any("4반" in e["detail"] for e in q("SELECT detail FROM events WHERE campaign_id=? AND kind='CALL_ORDER'",cid))

def test_outage_counts_connections_not_people():
    ppl=[{"zone":"z","area":"3반","contact":"FAILED","evacuation":"UNCONFIRMED","support":"NONE"} for _ in range(9)]
    calls=[{"zone":"z","area":"3반","result":"failed"} for _ in range(3)]   # 3인 가구 집 전화 3통 = 3건
    assert resilience.outages(ppl,calls)==[]
    o=resilience.outages(ppl,calls+[{"zone":"z","area":"3반","result":"failed"}])[0]
    assert o["failed"]==o["attempted"]==4 and o["unit"]=="건"
    assert resilience.outages(ppl,calls+[{"zone":"z","area":"3반","result":"failed"}]+[{"zone":"z","area":"3반","result":"departed"}]*3)==[]   # 4/7 < 60%

def test_exports_have_household_column(client):
    cid=make(client)
    rows=client.get(f"/api/campaigns/{cid}/export/csv").text.splitlines()
    assert "가구" in rows[2].split(",") and re.search(r"[1-4]반 \d\d호",rows[3])
    assert "가구" in client.get(f"/api/campaigns/{cid}/export/paper").text.splitlines()[2].split(",")
    assert client.get(f"/api/campaigns/{cid}/export/json").json()["people"][0]["household_label"]

def test_public_outputs_hide_model_name(client):
    h=client.get("/api/health").json()
    assert h["version"]=="4.3.0" and "qwen" not in json.dumps(h).lower() and h["ai_supervisor"]["model"]=="로컬 AI"
    cid=make(client)
    for path in ("/api/assistant/"+cid+"/latest","/api/integrations/status","/api/watch"):
        r=client.get(path)
        if r.status_code==200:assert "qwen" not in r.text.lower(),path
    for f in ("dashboard.js","watch.js","try.js","dashboard.html"):assert "qwen" not in (mod.ROOT/"static"/f).read_text().lower()
