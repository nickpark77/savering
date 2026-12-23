"""v3.5.0 상황판 aggregation: counts match DB, priority order, roles, read-only, dialing stays off."""
import ast,json,sqlite3
from pathlib import Path
from test_workflow import client,login,make,approve,run,get,event
import app as mod,dashboard
ROOT=Path(__file__).resolve().parents[1]

def db_counts(cid):
    with mod.db() as db:
        q=lambda s:db.execute(s,(cid,)).fetchone()[0]
        return {"total":q("SELECT COUNT(*) FROM participants WHERE campaign_id=?"),
          "responded":q("SELECT COUNT(*) FROM participants WHERE campaign_id=? AND contact='RESPONDED'"),
          "unanswered":q("SELECT COUNT(*) FROM participants WHERE campaign_id=? AND contact IN ('NO_ANSWER','FAILED')"),
          "help":q("SELECT COUNT(*) FROM participants WHERE campaign_id=? AND support IN ('REQUESTED','ASSIGNED','ACCEPTED','DECLINED')"),
          "arrived":q("SELECT COUNT(*) FROM participants WHERE campaign_id=? AND evacuation='ARRIVAL_CONFIRMED'")}

def test_tiles_match_database_after_mock_round(client):
    cid=make(client);approve(client,cid);run(client,cid)
    d=client.get("/api/dashboard/"+cid).json()
    assert {k:d["tiles"][k] for k in ("total","responded","unanswered","help","arrived")}==db_counts(cid)
    assert d["tiles"]["total"]==40 and d["tiles"]["responded"]>0 and d["tiles"]["arrived"]==0
    assert d["real_dialing_enabled"] is False and d["real_dialing_label"]=="실제 발신 꺼짐" and d["mode_label"]=="합성 훈련"
    assert "응답 ≠ 도착" in d["legend"] and d["campaign"]["status_label"]=="발신 차수 완료"

def test_priority_puts_help_and_unanswered_first_and_arrived_last(client):
    cid=make(client);approve(client,cid);run(client,cid)
    pid=next(p["id"] for p in get(client,cid)["people"] if p["evacuation"]=="DEPARTED" and not p["shared"])
    login(client,"field");assert event(client,cid,pid,"arrive",evidence="대피소에서 직접 확인").status_code==200
    d=client.get("/api/dashboard/"+cid).json();order=[p["priority"] for p in d["people"]]
    ranks=[dashboard.RANK[k] for k in order];assert ranks==sorted(ranks)
    assert order[0]=="HELP" and order[-1]=="ARRIVED" and d["tiles"]["arrived"]==1==db_counts(cid)["arrived"]
    assert all(p["last_event_at"] for p in d["people"])

def test_assign_and_arrive_reflected_via_existing_endpoints(client):
    cid=make(client);approve(client,cid);run(client,cid)
    d=client.get("/api/dashboard/"+cid).json()
    h=next(p for p in d["people"] if p["priority"]=="HELP")
    helper=next(x for x in d["helpers"] if x["zone"]==h["zone"])
    assert event(client,cid,h["id"],"assign",helper_id=helper["id"]).status_code==200
    d=client.get("/api/dashboard/"+cid).json();row=next(p for p in d["people"] if p["id"]==h["id"])
    assert row["support"]=="ASSIGNED" and row["priority"]=="SUPPORTING" and d["tiles"]["help_unassigned"]==db_counts(cid)["help"]-1
    assert event(client,cid,h["id"],"arrive",evidence="확인").status_code==403      # operator cannot confirm arrival

def test_permissions_follow_roles_and_approval_gate(client):
    cid=make(client)
    d=client.get("/api/dashboard/"+cid).json()
    assert d["campaign"]["status_label"]=="승인 대기" and not d["can"]["approve"] and d["can"]["create"]
    assert client.post(f"/api/campaigns/{cid}/dispatch").status_code==409                    # not approved
    login(client,"approver");d=client.get("/api/dashboard/"+cid).json()
    assert d["can"]["approve"] and not d["can"]["dispatch"]
    login(client,"field");d=client.get("/api/dashboard/"+cid).json()
    assert d["can"]["arrive"] and not d["can"]["approve"] and not d["can"]["create"]

def test_listing_default_and_org_boundary(client):
    a=make(client);b=make(client)
    with mod.db() as db:db.execute("UPDATE campaigns SET org='isolated' WHERE id=?",(b,))
    l=client.get("/api/dashboard").json()
    assert [c["id"] for c in l["campaigns"]]==[a] and l["default_id"]==a and l["real_dialing_enabled"] is False
    assert client.get("/api/dashboard/"+b).status_code==404

def test_helper_sees_only_assigned_people(client):
    cid=make(client);approve(client,cid);run(client,cid)
    login(client,"helper");d=client.get("/api/dashboard/"+cid).json()
    assert d["tiles"]["total"]==0 and d["people"]==[] and d["ai"] is None

def test_dashboard_is_read_only_and_requires_login(client):
    cid=make(client)
    with mod.db() as db:before=[db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("events","jobs","campaigns","participants","agent_jobs")]
    for _ in range(3):client.get("/api/dashboard");client.get("/api/dashboard/"+cid)
    with mod.db() as db:after=[db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("events","jobs","campaigns","participants","agent_jobs")]
    assert before==after
    routes=[r for r in mod.app.routes if getattr(r,"path","").startswith("/api/dashboard")]
    assert routes and all(r.methods=={"GET"} for r in routes)
    client.cookies.clear();assert client.get("/api/dashboard").status_code==401

def test_dashboard_module_has_no_dispatch_or_write_capability():
    tree=ast.parse((ROOT/"dashboard.py").read_text())
    idents={n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}|{n.attr for n in ast.walk(tree) if isinstance(n,ast.Attribute)}
    for w in ["dispatch","dispatch_once","queue_call","approve","tick","call_result","create_campaign","satellite"]:assert w not in idents,w
    consts=" ".join(n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str)).upper()
    assert "INSERT " not in consts and "UPDATE " not in consts and "DELETE " not in consts

def test_entry_points(client):
    r=client.get("/dashboard");assert r.status_code==200 and "산불 대피 상황판" in r.text and "dashboard.js" in r.text
    r=client.get("/");assert r.status_code==200 and "세이브링" in r.text and 'href="/dashboard">시작하기' in r.text and "landing.js" in r.text and "dashboard.js" not in r.text
    for a in ("/static/landing/landing.css","/static/landing/landing.js"):assert client.get(a).status_code==200
    r=client.get("/workspace");assert r.status_code==200 and "workspace.js" in r.text

def test_totals_across_campaigns_match_database(client):
    a=make(client);approve(client,a);run(client,a);b=make(client,80)
    l=client.get("/api/dashboard").json()
    ta,tb=db_counts(a),db_counts(b)
    assert l["campaign_count"]==2 and l["totals"]["total"]==ta["total"]+tb["total"]==120
    for k in ("responded","unanswered","help","arrived"):assert l["totals"][k]==ta[k]+tb[k]
    row={c["id"]:c for c in l["campaigns"]}
    assert row[b]["tiles"]["total"]==80 and row[a]["tiles"]["responded"]==ta["responded"]

def test_updated_at_is_latest_event(client):
    cid=make(client);approve(client,cid)
    d=client.get("/api/dashboard/"+cid).json()
    with mod.db() as db:latest=db.execute("SELECT MAX(received_at) FROM events WHERE campaign_id=?",(cid,)).fetchone()[0]
    assert d["updated_at"]==latest

def test_default_campaign_setting_with_fallback(client,monkeypatch,tmp_path):
    a=make(client);b=make(client)
    monkeypatch.delenv("EVAC_DEFAULT_CAMPAIGN",raising=False)
    cfg=tmp_path/"dashboard.json";monkeypatch.setattr(dashboard,"CONFIG",cfg)
    cfg.write_text(json.dumps({"default_campaign":a}))
    assert client.get("/api/dashboard").json()["default_id"]==a            # config wins over most-recent rule
    monkeypatch.setenv("EVAC_DEFAULT_CAMPAIGN",b)
    assert client.get("/api/dashboard").json()["default_id"]==b            # env overrides config
    monkeypatch.setenv("EVAC_DEFAULT_CAMPAIGN","cmp_missing")
    assert client.get("/api/dashboard").json()["default_id"]==b            # unknown id -> fallback (latest with people)
    monkeypatch.delenv("EVAC_DEFAULT_CAMPAIGN");cfg.write_text("{broken")
    assert client.get("/api/dashboard").json()["default_id"]==b
    with mod.db() as db:db.execute("UPDATE campaigns SET org='isolated' WHERE id=?",(a,))
    cfg.write_text(json.dumps({"default_campaign":a}))
    assert client.get("/api/dashboard").json()["default_id"]==b            # other orgs id is never exposed
