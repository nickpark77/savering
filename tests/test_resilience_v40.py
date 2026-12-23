"""v4.0 통신 두절 추정 · 판정 원칙 · 재난 유형 확대."""
import ast
from pathlib import Path
from test_workflow import client,login,approve,run,get,event
import app as mod,dashboard,resilience
ROOT=Path(__file__).resolve().parents[1]
MSG="[모의 훈련] 1번 대피 시작, 2번 도움 요청입니다."

def make(c,**kw):
    r=c.post("/api/campaigns",json={"title":"검증용 합성훈련","message":MSG,"count":40,**kw})
    assert r.status_code==200,r.text
    return r.json()["id"]

def test_outage_scenario_flags_area_and_ranks_it_first(client):
    cid=make(client,scenario="OUTAGE");approve(client,cid);run(client,cid)
    d=client.get("/api/dashboard/"+cid).json()
    assert [o["area"] for o in d["outages"]]==["3반"]
    o=d["outages"][0];assert o["failed"]==o["attempted"]==7 and o["open"]==9 and o["unit"]=="건"   # 2026-11-19 전화 연결 단위: 3반 7가구 9명 = 1인 가구 휴대폰 5통 + 집 전화 2통(2인 가구 둘째 식구 휴대폰 없음)
    order=[p["priority"] for p in d["people"]];nh=order.count("HELP")
    assert nh>0 and order[:nh]==["HELP"]*nh   # v4.3: 직접 도움 요청이 먼저
    assert order[nh:nh+9]==["OUTAGE"]*9 and all(p["area"]=="3반" for p in d["people"][nh:nh+9])
    ranks=[dashboard.RANK[k] for k in order];assert ranks==sorted(ranks)
    assert any("통신 두절 추정" in h["title"] for h in get(client,cid)["hints"])

def test_standard_round_has_no_outage(client):
    cid=make(client);approve(client,cid);run(client,cid)
    d=client.get("/api/dashboard/"+cid).json()
    assert d["outages"]==[] and "OUTAGE" not in {p["priority"] for p in d["people"]}
    assert {p["area"] for p in d["people"]}=={"1반","2반","3반","4반"}

def test_no_answer_alone_is_not_outage():
    ppl=[{"zone":"z","area":"1반","contact":"NO_ANSWER","evacuation":"UNCONFIRMED","support":"NONE"} for _ in range(8)]
    assert resilience.outages(ppl)==[]
    ppl=[{"zone":"z","area":"1반","contact":"FAILED","evacuation":"UNCONFIRMED","support":"NONE"} for _ in range(3)]
    assert resilience.outages(ppl)==[]   # 3명은 기준(4명) 미만

def test_arrival_or_assignment_leaves_outage_priority(client):
    cid=make(client,scenario="OUTAGE");approve(client,cid);run(client,cid)
    d=client.get("/api/dashboard/"+cid).json();p=next(x for x in d["people"] if x["priority"]=="OUTAGE")
    login(client,"field");assert event(client,cid,p["id"],"arrive",evidence="현장 확인자가 대피소에서 확인").status_code==200
    d=client.get("/api/dashboard/"+cid).json()
    assert next(x for x in d["people"] if x["id"]==p["id"])["priority"]=="ARRIVED"

def test_hazard_types_kept_on_revision_and_in_listing(client):
    cid=make(client,hazard="FLOOD",destination="가람마을 훈련 대피소")
    d=client.get("/api/dashboard/"+cid).json()
    assert d["hazard"]=="FLOOD" and d["hazard_label"]=="호우·침수" and d["go_label"]=="대피 시작"
    r=client.put("/api/campaigns/"+cid,json={"title":"수정 훈련","message":MSG,"zone":"훈련 가람마을","destination":"가람마을 훈련 대피소","basis":"합성자료 모의 훈련","count":40})
    assert r.status_code==200 and client.get("/api/dashboard/"+cid).json()["hazard"]=="FLOOD"
    for hz,go in (("HEAT","쉼터 이동·안전"),("COLD","쉼터 이동·안전"),("CHECK","연락 확인")):
        assert client.get("/api/dashboard/"+make(client,hazard=hz)).json()["go_label"]==go
    rows=client.get("/api/dashboard").json()["campaigns"]
    assert {r["hazard_label"] for r in rows}>={"호우·침수","폭염","한파","평시 연락 점검"}
    assert client.post("/api/campaigns",json={"title":"x훈련","message":MSG,"hazard":"EARTHQUAKE"}).status_code==422

def test_hazard_and_scenario_are_part_of_approval(client):
    cid=make(client,hazard="HEAT");approve(client,cid)
    with mod.db() as db:db.execute("UPDATE campaigns SET hazard='COLD' WHERE id=?",(cid,))
    r=client.post(f"/api/campaigns/{cid}/dispatch");assert r.status_code==409

def test_default_snapshot_unchanged_for_v39_rows(client):
    cid=make(client)
    with mod.db() as db:
        db.execute("UPDATE participants SET area='',household_id=NULL WHERE campaign_id=?",(cid,))   # v3.9 행(가구 없음) 재현
        c=db.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone()
        import hashlib,json
        t=[dict(x) for x in db.execute("SELECT id,label,contact_id,zone,need,shared FROM participants WHERE campaign_id=? ORDER BY id",(cid,))]
        old={k:c[k] for k in ("title","zone","destination","message","basis","max_attempts")};old["targets"]=t
        assert mod.snapshot(db,c)==hashlib.sha256(json.dumps(old,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def test_roster_area_import(client):
    cid=make(client)
    rows=[{"label":f"훈련주민 {i:03}","contact_id":f"SIM-{i:04}","zone":"훈련 가람마을","area":"윗마을"} for i in range(1,5)]
    assert client.post(f"/api/campaigns/{cid}/roster",json={"rows":rows}).status_code==200
    assert {p["area"] for p in get(client,cid)["people"]}=={"윗마을"}

def test_principles_exposed_and_resilience_has_no_writes(client):
    cid=make(client);d=client.get("/api/dashboard/"+cid).json()
    assert len(d["principles"])==5 and "AI는 주민 상태를 바꾸지 않습니다" in d["principles"][0]
    src=(ROOT/"resilience.py").read_text()
    assert "execute" not in src and "UPDATE" not in src and "INSERT" not in src


def test_mixed_priority_help_then_outage_then_unanswered(client):
    """v4.4 겹치는 합성 사례: 도움 요청(다른 반) > 통신 두절 의심(3반) > 일반 미응답(다른 반) 순서가 화면 목록에서 지켜진다."""
    cid=make(client,scenario="OUTAGE");approve(client,cid);run(client,cid)
    d=client.get("/api/dashboard/"+cid).json();ppl=d["people"];order=[p["priority"] for p in ppl]
    help_=[p for p in ppl if p["priority"]=="HELP"];out=[p for p in ppl if p["priority"]=="OUTAGE"];una=[p for p in ppl if p["priority"]=="UNANSWERED"]
    assert help_ and out and una, order
    assert all(p["area"]!="3반" for p in help_) and all(p["area"]=="3반" for p in out) and all(p["area"]!="3반" for p in una)
    last_help=max(i for i,k in enumerate(order) if k=="HELP");first_out=order.index("OUTAGE");last_out=max(i for i,k in enumerate(order) if k=="OUTAGE");first_una=order.index("UNANSWERED")
    assert last_help<first_out<=last_out<first_una
    # 통신 두절 반 주민도 도움을 요청하면(다시 연결돼 2번을 누른 경우) 도움 요청으로 올라간다
    login(client,"field");p=out[0]
    with mod.db() as db:db.execute("UPDATE participants SET contact='RESPONDED',support='REQUESTED' WHERE id=?",(p["id"],))
    d=client.get("/api/dashboard/"+cid).json();assert next(x for x in d["people"] if x["id"]==p["id"])["priority"]=="HELP"
