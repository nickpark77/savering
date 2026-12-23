"""v3.9.2 주민 1명 재확인 전화(모의): POST /api/campaigns/{cid}/people/{pid}/retry — 캠페인 재확인과 같은 규칙."""
from test_workflow import client,login,make,approve,run,get
import app as mod

def unanswered(c,cid):
    return next(p for p in get(c,cid)["people"] if p["contact"] in ("NO_ANSWER","FAILED") and not p["conflict"])

def test_person_retry_queues_one_mock_job_and_audits(client):
    cid=make(client);approve(client,cid);run(client,cid)
    p=unanswered(client,cid);other=[x["attempts"] for x in get(client,cid)["people"] if x["id"]!=p["id"]]
    r=client.post(f"/api/campaigns/{cid}/people/{p['id']}/retry");assert r.status_code==200,r.text
    assert r.json()=={"ok":True,"queued":1,"attempt":2}
    d=get(client,cid);q=next(x for x in d["people"] if x["id"]==p["id"])
    assert q["attempts"]==2 and q["contact"]=="WAITING" and d["campaign"]["status"]=="RUNNING"
    assert [x["attempts"] for x in d["people"] if x["id"]!=p["id"]]==other
    ev=client.get(f"/api/campaigns/{cid}/people/{p['id']}").json()["events"]
    assert any(e["kind"]=="RETRY_QUEUED" and e["actor"]=="demo-operator" and "주민 단위" in e["detail"] for e in ev)
    for _ in range(3):mod.tick()
    d=get(client,cid);q=next(x for x in d["people"] if x["id"]==p["id"])
    assert q["contact"]!="WAITING" and d["campaign"]["status"]=="COMPLETE"
    with mod.db() as db:assert db.execute("SELECT COUNT(*) FROM live_calls").fetchone()[0]==0

def test_person_retry_limit_two_attempts(client):
    cid=make(client);approve(client,cid);run(client,cid)
    p=unanswered(client,cid)
    assert client.post(f"/api/campaigns/{cid}/people/{p['id']}/retry").status_code==200
    for _ in range(3):mod.tick()
    r=client.post(f"/api/campaigns/{cid}/people/{p['id']}/retry")
    assert r.status_code==409 and ("2회" in r.json()["detail"] or "미응답" in r.json()["detail"])
    with mod.db() as db:assert db.execute("SELECT COUNT(*) FROM jobs WHERE participant_id=?",(p["id"],)).fetchone()[0]==2

def test_person_retry_rules_match_campaign_retry(client):
    cid=make(client);approve(client,cid)
    p=get(client,cid)["people"][0]
    assert client.post(f"/api/campaigns/{cid}/people/{p['id']}/retry").status_code==409   # 차수 완료 전
    run(client,cid);p=unanswered(client,cid)
    resp=next(x for x in get(client,cid)["people"] if x["contact"]=="RESPONDED")
    assert client.post(f"/api/campaigns/{cid}/people/{resp['id']}/retry").status_code==409   # 응답한 주민
    login(client,"approver");assert client.post(f"/api/campaigns/{cid}/people/{p['id']}/retry").status_code==403
    login(client,"operator")
    with mod.db() as db:db.execute("UPDATE campaigns SET status='PAUSED' WHERE id=?",(cid,))
    assert client.post(f"/api/campaigns/{cid}/people/{p['id']}/retry").status_code==409   # 발신 중지
    with mod.db() as db:db.execute("UPDATE campaigns SET status='COMPLETE',expires_at='2000-01-01' WHERE id=?",(cid,))
    assert client.post(f"/api/campaigns/{cid}/people/{p['id']}/retry").status_code==409   # 승인 만료
    assert client.post(f"/api/campaigns/{cid}/people/{p['id']}/retry",headers={"X-CSRF-Token":"wrong"}).status_code in (401,403)
    with mod.db() as db:assert db.execute("SELECT COUNT(*) FROM jobs WHERE participant_id=?",(p["id"],)).fetchone()[0]==1
