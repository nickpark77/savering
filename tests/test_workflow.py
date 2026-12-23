import os,sys,time,json,secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ["EVAC_WORKER"]="0"
import app as mod
import pytest
from fastapi.testclient import TestClient

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(mod,"DB",tmp_path/"test.sqlite3")
    with TestClient(mod.app) as c:
        login(c,"operator")
        yield c

def login(c,role):
    r=c.post("/api/demo-login",json={"role":role},headers={"X-Demo-Login":"synthetic"})
    assert r.status_code==200,r.text
    c.headers["X-CSRF-Token"]=r.json()["csrf"]

def make(c,count=40):
    r=c.post("/api/campaigns",json={"title":"검증용 합성훈련","message":"[모의 훈련] 1번 대피 시작, 2번 도움 요청입니다.","count":count})
    assert r.status_code==200,r.text
    return r.json()["id"]

def approve(c,cid):
    login(c,"approver")
    assert c.post(f"/api/campaigns/{cid}/approve").status_code==200
    login(c,"operator")

def run(c,cid):
    r=c.post(f"/api/campaigns/{cid}/dispatch")
    assert r.status_code==200,r.text
    for _ in range(21):mod.tick()

def get(c,cid):return c.get(f"/api/campaigns/{cid}").json()
def event(c,cid,pid,kind,**kw):
    return c.post(f"/api/campaigns/{cid}/people/{pid}/events",json={"kind":kind,"event_id":"test-"+secrets.token_hex(8),**kw})

TARGETS40=30   # 2026-11-19: 40명 30가구 — 집 전화 8통(다인 가구) + 1인 가구 휴대폰 22통

def test_unapproved_blocked(client):
    cid=make(client)
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==409
    assert not get(client,cid)["jobs"]

def test_role_restriction(client):
    cid=make(client)
    assert client.post(f"/api/campaigns/{cid}/approve").status_code==403
    approve(client,cid)
    login(client,"approver")
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==403

def test_expired_approval(client):
    cid=make(client);approve(client,cid)
    with mod.db() as db:db.execute("UPDATE campaigns SET expires_at='2000-01-01' WHERE id=?",(cid,))
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==409

def test_snapshot_tamper(client):
    cid=make(client);approve(client,cid)
    with mod.db() as db:db.execute("UPDATE campaigns SET message='tampered' WHERE id=?",(cid,))
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==409

def test_revision_invalidates(client):
    cid=make(client);approve(client,cid)
    r=client.put(f"/api/campaigns/{cid}",json={"title":"수정된 합성훈련","message":"[모의 훈련] 수정된 주민 안내문입니다."})
    assert r.status_code==200
    assert get(client,cid)["campaign"]["status"]=="DRAFT"
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==409

def test_duplicate_dispatch(client):
    cid=make(client);approve(client,cid)
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==200
    assert client.post(f"/api/campaigns/{cid}/dispatch").json()["duplicate"]
    assert get(client,cid)["jobs"]["PENDING"]==TARGETS40

@pytest.mark.parametrize("count",[40,80])
def test_full_mock_no_false_arrivals(client,count):
    cid=make(client,count);approve(client,cid);run(client,cid)
    d=get(client,cid)
    assert d["jobs"]["DONE"]==sum(p["attempts"] for p in d["people"]) and "PENDING" not in d["jobs"]   # v4.3: 집 전화 가구당 1통 + 휴대폰 후속
    assert d["jobs"]["DONE"]<count
    assert d["campaign"]["status"]=="COMPLETE"
    assert d["counts"]["arrived"]==0
    assert d["counts"]["responded"]>0 and d["counts"]["help"]>0

def test_max_two_attempts(client):
    cid=make(client,80);approve(client,cid);run(client,cid)
    assert client.post(f"/api/campaigns/{cid}/retry").json()["queued"]>0
    for _ in range(21):mod.tick()
    assert client.post(f"/api/campaigns/{cid}/retry").json()["queued"]==0
    d=get(client,cid)
    assert max(p["attempts"] for p in d["people"])<=2
    assert d["jobs"]["DONE"]<=160

def test_pause_stop_and_resume(client):
    cid=make(client);approve(client,cid)
    client.post(f"/api/campaigns/{cid}/dispatch")
    mod.tick()
    before=get(client,cid)["jobs"]["DONE"]
    assert client.post(f"/api/campaigns/{cid}/pause",json={"reason":"중지 검증"}).status_code==200
    for _ in range(4):mod.tick()
    assert get(client,cid)["jobs"]["DONE"]==before
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==200
    mod.tick()
    assert get(client,cid)["jobs"]["DONE"]>before

def test_cancel_stops_pending(client):
    cid=make(client);approve(client,cid);client.post(f"/api/campaigns/{cid}/dispatch")
    assert client.post(f"/api/campaigns/{cid}/cancel",json={"reason":"취소 검증"}).status_code==200
    mod.tick()
    assert get(client,cid)["jobs"]=={"CANCELLED":TARGETS40}
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==409

def test_shared_contact_needs_identity(client):
    cid=make(client)   # v4.3: 가구 없는 공동 연락처(명단 가져오기)는 개인 응답 → 대상 확인 흐름
    rows=[{"label":f"훈련주민 {i:03}","contact_id":"SIM-0003" if i in (3,4) else f"SIM-{i:04}","zone":"훈련 가람마을"} for i in range(1,6)]
    assert client.post(f"/api/campaigns/{cid}/roster",json={"rows":rows}).status_code==200
    approve(client,cid);run(client,cid)
    p=next(p for p in get(client,cid)["people"] if p["shared"] and p["contact"]=="RESPONDED")
    assert p["evacuation"]=="UNCONFIRMED"
    assert event(client,cid,p["id"],"departed").status_code==409
    assert event(client,cid,p["id"],"departed",identity_confirmed=True).status_code==200
    d=client.get(f"/api/campaigns/{cid}/people/{p['id']}").json()
    assert d["person"]["evacuation"]=="DEPARTED"

def test_event_idempotency(client):
    cid=make(client);approve(client,cid);run(client,cid)
    p=next(p for p in get(client,cid)["people"] if not p["shared"])
    body={"kind":"help","event_id":"same-event-12345"}
    url=f"/api/campaigns/{cid}/people/{p['id']}/events"
    assert client.post(url,json=body).status_code==200
    assert client.post(url,json=body).json()["duplicate"]
    with mod.db() as db:assert db.execute("SELECT COUNT(*) FROM events WHERE id=?",(body["event_id"],)).fetchone()[0]==1

def test_arrival_needs_field_and_evidence(client):
    cid=make(client);approve(client,cid);run(client,cid);p=get(client,cid)["people"][0]
    assert event(client,cid,p["id"],"arrive",evidence="직접 확인").status_code==403
    login(client,"field")
    assert event(client,cid,p["id"],"arrive").status_code==422
    assert event(client,cid,p["id"],"arrive",evidence="훈련장 직접 확인").status_code==200
    assert get(client,cid)["counts"]["arrived"]==1

def test_helper_scope_and_handoff(client):
    cid=make(client);approve(client,cid);run(client,cid)
    p=next(p for p in get(client,cid)["people"] if p["support"]=="REQUESTED")
    other=next(p for p in get(client,cid)["people"] if p["support"]!="REQUESTED")
    assert event(client,cid,p["id"],"assign",helper_id="demo-h01").status_code==200
    assert event(client,cid,p["id"],"assign",helper_id="demo-h02").status_code==409
    login(client,"helper")
    assert client.get(f"/api/campaigns/{cid}/people/{other['id']}").status_code==403
    assert len(get(client,cid)["people"])==1
    assert event(client,cid,p["id"],"accept").status_code==200
    assert event(client,cid,p["id"],"complete",evidence="지원 인계 완료").status_code==200
    assert get(client,cid)["counts"]["arrived"]==0
    assert client.get(f"/api/campaigns/{cid}/export/json").status_code==403

def test_helper_capacity(client):
    cid=make(client);approve(client,cid);run(client,cid)
    targets=[p for p in get(client,cid)["people"] if p["support"]=="REQUESTED" or p["contact"] in ("NO_ANSWER","FAILED")]   # 배정 가능 = 도움 요청 또는 미응답(40명 30가구는 도움 요청만으로 5명이 안 될 수 있음)
    for p in targets[:4]:assert event(client,cid,p["id"],"assign",helper_id="demo-h13").status_code==200   # 2겹: 모든 반
    assert event(client,cid,targets[4]["id"],"assign",helper_id="demo-h13").status_code==409

def test_paper_conflict_blocks_and_resolves(client):
    cid=make(client);approve(client,cid);run(client,cid);p=get(client,cid)["people"][0]
    login(client,"field")
    assert event(client,cid,p["id"],"offline",expected_version=0,occurred_at=mod.now(),evidence="현장 종이 기록").status_code==200
    assert event(client,cid,p["id"],"arrive",evidence="직접 확인").status_code==409
    assert event(client,cid,p["id"],"resolve",evidence="원시각 대조 후 기존 기록 유지").status_code==200
    assert get(client,cid)["counts"]["arrived"]==0
    assert event(client,cid,p["id"],"arrive",evidence="현장 재확인 완료").status_code==200

def test_organization_isolation(client):
    cid=make(client)
    with mod.db() as db:db.execute("UPDATE sessions SET org='isolated'")
    assert client.get(f"/api/campaigns/{cid}").status_code==404
    assert client.get("/api/campaigns").json()==[]
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==404

def test_csrf_and_origin(client):
    cid=make(client)
    assert client.post("/api/campaigns",json={},headers={"X-CSRF-Token":""}).status_code==403
    assert client.post("/api/demo-login",json={"role":"operator"},headers={"Origin":"https://evil.test","X-Demo-Login":"synthetic"}).status_code==403

def test_no_session(client):
    client.cookies.clear()
    assert client.get("/api/campaigns").status_code==401

def test_roster_rejects_real_phone(client):
    cid=make(client)
    rows=[{"label":"훈련주민 001","contact_id":"01012345678","zone":"훈련 가람마을"}]
    assert client.post(f"/api/campaigns/{cid}/roster",json={"rows":rows}).status_code==422
    rows[0]["contact_id"]="SIM-0001"
    assert client.post(f"/api/campaigns/{cid}/roster",json={"rows":rows}).status_code==200
    assert get(client,cid)["counts"]["total"]==1

def test_export_persisted_evidence(client):
    cid=make(client);approve(client,cid);run(client,cid)
    r=client.get(f"/api/campaigns/{cid}/export/json")
    assert r.status_code==200 and len(r.json()["people"])==40
    assert any(e["kind"]=="APPROVED" for e in r.json()["audit"])
    assert client.get(f"/api/campaigns/{cid}/export/csv").content.startswith(b"\xef\xbb\xbf")
    with mod.db() as db:assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"

def test_worker_stops_on_expiry(client):
    cid=make(client);approve(client,cid);client.post(f"/api/campaigns/{cid}/dispatch")
    with mod.db() as db:db.execute("UPDATE campaigns SET expires_at='2000-01-01' WHERE id=?",(cid,))
    mod.tick()
    d=get(client,cid)
    assert d["campaign"]["status"]=="PAUSED" and d["jobs"].get("DONE",0)==0

def test_no_real_provider_route(client):
    assert client.post("/api/integrations/voice/webhook",json={}).status_code==404
    assert client.get("/api/health").json()["real_calls"] is False

def test_self_approval_blocked(client):
    cid=make(client)
    login(client,"approver")
    with mod.db() as db:db.execute("UPDATE campaigns SET creator='demo-approver' WHERE id=?",(cid,))
    assert client.post(f"/api/campaigns/{cid}/approve").status_code==403

def test_roster_duplicate_and_after_approval(client):
    cid=make(client)
    row={"label":"훈련주민 001","contact_id":"SIM-0001","zone":"훈련 가람마을"}
    assert client.post(f"/api/campaigns/{cid}/roster",json={"rows":[row,row]}).status_code==422
    approve(client,cid)
    assert client.post(f"/api/campaigns/{cid}/roster",json={"rows":[row]}).status_code==409

def test_csv_formula_sanitized(client):
    r=client.post("/api/campaigns",json={"title":"=1+1","message":"[모의훈련] 확인용 안내문입니다."})
    cid=r.json()["id"]
    raw=client.get(f"/api/campaigns/{cid}/export/csv").text
    assert "'=1+1" in raw

def test_no_regression_after_late_failed_call(client):
    cid=make(client);approve(client,cid);run(client,cid)
    p=next(p for p in get(client,cid)["people"] if p["contact"]=="RESPONDED" and not p["shared"])
    login(client,"field")
    event(client,cid,p["id"],"arrive",evidence="직접 확인 근거")
    assert event(client,cid,p["id"],"failed").status_code==200
    row=client.get(f"/api/campaigns/{cid}/people/{p['id']}").json()["person"]
    assert row["contact"]=="RESPONDED" and row["evacuation"]=="ARRIVAL_CONFIRMED"

def test_concurrent_dispatch_is_single_batch(client):
    from concurrent.futures import ThreadPoolExecutor
    cid=make(client);approve(client,cid)
    with ThreadPoolExecutor(max_workers=5) as pool:
        results=list(pool.map(lambda _:client.post(f"/api/campaigns/{cid}/dispatch").status_code,range(5)))
    assert results==[200]*5
    assert get(client,cid)["jobs"]=={"PENDING":TARGETS40}

def test_pending_queue_survives_app_restart(client):
    cid=make(client);approve(client,cid)
    client.post(f"/api/campaigns/{cid}/dispatch");mod.tick()
    first=get(client,cid)["jobs"]
    mod.initialize()
    mod.tick()
    second=get(client,cid)["jobs"]
    assert second["DONE"]==first["DONE"]+4
    with mod.db() as db:assert db.execute("SELECT COUNT(*) FROM (SELECT participant_id,attempt FROM jobs WHERE campaign_id=? GROUP BY 1,2 HAVING COUNT(*)>1)",(cid,)).fetchone()[0]==0
