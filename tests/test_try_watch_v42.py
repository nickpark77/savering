import re
"""v4.2.0 함께 보기(/watch)·주민이 되어 보기(/try)·도착 지연 경고·주민 상세 근거·QR."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import pytest
from test_workflow import client,login,make,approve,run,get,event
import app as mod,dashboard,tryout
ROOT=Path(__file__).resolve().parents[1]

@pytest.fixture(autouse=True)
def _iso(monkeypatch):
    monkeypatch.setenv("EVAC_TRY_AI","0")          # 시험에서는 로컬 AI 대신 키워드 규칙(분류 경로는 같음)
    monkeypatch.delenv("EVAC_ARRIVAL_DELAY_MIN",raising=False)
    tryout.HITS.clear()
    yield
    tryout.HITS.clear()

def try_cid(c):
    return next(t["id"] for t in c.get("/api/watch").json()["tabs"] if t["kind"]=="try")
def row(c,cid,pid):
    return next(p for p in c.get("/api/dashboard/"+cid).json()["people"] if p["id"]==pid)
def me(c):
    st=c.post("/api/try/session").json()["state"]
    with mod.db() as db:
        pid=db.execute("SELECT participant_id FROM try_slots WHERE token=?",(c.cookies.get("evac_try"),)).fetchone()[0]
    return st,pid

def test_watch_is_public_read_only_and_limited(client):
    cid=make(client)
    client.cookies.clear()
    d=client.get("/api/watch").json()
    assert d["read_only"] and {t["kind"] for t in d["tabs"]}=={"demo","try"}
    for t in d["tabs"]:
        r=client.get("/api/watch/"+t["id"]);assert r.status_code==200 and r.headers["x-robots-tag"].startswith("noindex")
        b=r.json();assert b["read_only"] and "can" not in b and "helpers" not in b and all("contact_id" not in p for p in b["people"])
    assert client.get("/api/watch/cmp_does_not_exist").status_code==404
    routes=[r for r in mod.app.routes if getattr(r,"path","").startswith("/api/watch")]
    assert routes and all(r.methods=={"GET"} for r in routes)
    with mod.db() as db:before=[db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("events","jobs","participants")]
    for t in d["tabs"]:client.get("/api/watch/"+t["id"])
    with mod.db() as db:after=[db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("events","jobs","participants")]
    assert before==after
    for path in ("/watch","/try"):
        r=client.get(path);assert r.status_code==200 and 'name="robots" content="noindex' in r.text and r.headers["x-robots-tag"].startswith("noindex")
    assert "합성 훈련 자료 · 실제 주민 아님" in client.get("/watch").text and "합성 훈련 자료 · 실제 주민 아님" in client.get("/try").text

def test_try_help_button_uses_existing_mock_path_and_goes_to_top(client):
    cid=try_cid(client);st,pid=me(client)
    assert st["name"].startswith("체험 주민 ") and st["caller"]=="세이브링 · ○○군 재난안전" and len(st["phrases"])>=6
    r=client.post("/api/try/respond",json={"kind":"help"});assert r.status_code==200,r.text
    b=r.json()["board"];assert b["priority"]=="HELP" and b["position"]==1
    with mod.db() as db:
        p=db.execute("SELECT * FROM participants WHERE id=?",(pid,)).fetchone()
        assert p["contact"]=="RESPONDED" and p["support"]=="REQUESTED" and p["evacuation"]=="UNCONFIRMED"   # 응답 ≠ 도착
        assert db.execute("SELECT COUNT(*) FROM jobs WHERE participant_id=?",(pid,)).fetchone()[0]==1
        assert db.execute("SELECT COUNT(*) FROM events WHERE participant_id=? AND kind='DTMF_2'",(pid,)).fetchone()[0]==1
        assert db.execute("SELECT COUNT(*) FROM live_calls").fetchone()[0]==0
    w=client.get("/api/watch/"+cid).json();assert w["people"][0]["id"]==pid and w["tiles"]["help"]==1
    login(client,"operator");assert row(client,cid,pid)["priority"]=="HELP"

def test_try_speech_classifies_only_then_digit_confirms(client):
    cid=try_cid(client);_,pid=me(client)
    r=client.post("/api/try/speech",json={"phrase":0});assert r.status_code==200,r.text
    d=r.json();assert d["text"]=="다리가 불편해서 못 나가요" and d["intent"]=="HELP" and d["source"]=="RULE" and d["needs_human"]
    assert "2번" in d["confirm"]
    with mod.db() as db:
        p=db.execute("SELECT * FROM participants WHERE id=?",(pid,)).fetchone()
        assert p["contact"]=="NOT_STARTED" and p["support"]=="NONE" and p["evacuation"]=="UNCONFIRMED"   # AI 분류만으로 상태 변경 없음
        assert db.execute("SELECT COUNT(*) FROM try_speech WHERE participant_id=?",(pid,)).fetchone()[0]==1
    login(client,"operator");x=row(client,cid,pid);assert x["priority"]=="REVIEW" and "담당자 확인 필요" in x["priority_label"]
    det=client.get(f"/api/dashboard/{cid}/people/{pid}").json()
    assert det["basis"]["utterance"]=="다리가 불편해서 못 나가요" and det["basis"]["needs_human"] and det["basis"]["source"].startswith("규칙")
    assert any(t["kind"]=="SPEECH_HEARD" for t in det["timeline"])
    assert client.post("/api/try/respond",json={"kind":"help"}).json()["board"]["priority"]=="HELP"
    with mod.db() as db:assert db.execute("SELECT COUNT(*) FROM jobs WHERE participant_id=?",(pid,)).fetchone()[0]==1   # 같은 통화

def test_try_no_answer_follows_two_attempt_limit(client):
    _,pid=me(client)
    s=client.post("/api/try/respond",json={"kind":"no_answer"}).json()["state"]
    assert s["contact"]=="NO_ANSWER" and s["attempts"]==1 and s["can_call_again"] and "2회" in s["retry_rule"]
    s=client.post("/api/try/respond",json={"kind":"no_answer"}).json()["state"]
    assert s["attempts"]==2 and s["exhausted"] and not s["can_call_again"]
    assert client.post("/api/try/respond",json={"kind":"departed"}).status_code==409
    assert client.post("/api/try/speech",json={"phrase":1}).status_code==409
    with mod.db() as db:
        assert db.execute("SELECT COUNT(*) FROM jobs WHERE participant_id=?",(pid,)).fetchone()[0]==2
        assert db.execute("SELECT COUNT(*) FROM events WHERE participant_id=? AND kind='RETRY_QUEUED'",(pid,)).fetchone()[0]==1

def test_try_input_rejects_phone_numbers_and_long_text(client):
    me(client)
    for t in ("가"*61,"01012345678","010-1234-5678","제 번호는 010 1234 5678","123456","82-10-1234-5678"):
        r=client.post("/api/try/speech",json={"text":t});assert r.status_code==422,(t,r.text)
    assert client.post("/api/try/speech",json={"text":"허리가 아파서 혼자 못 가요"}).status_code==200

def test_try_rate_limit_per_ip(client,monkeypatch):
    monkeypatch.setattr(tryout,"RATE_ALL",3)
    codes=[client.post("/api/try/session").status_code for _ in range(4)]
    assert codes[:3]==[200,200,200] and codes[3]==429

def test_try_slots_cap_and_idle_recycle(client,monkeypatch):
    monkeypatch.setattr(tryout,"SLOTS",3)
    pids=[]
    for _ in range(3):
        client.cookies.clear();_,pid=me(client);pids.append(pid)
        assert client.post("/api/try/respond",json={"kind":"departed"}).status_code==200
    assert len(set(pids))==3
    client.cookies.clear();r=client.post("/api/try/session");assert r.status_code==409 and "모두 사용 중" in r.json()["detail"]
    with mod.db() as db:db.execute("UPDATE try_slots SET last_seen=? WHERE participant_id=?",((datetime.now(timezone.utc)-timedelta(minutes=30)).isoformat(),pids[0]))
    st,pid=me(client);assert pid==pids[0] and st["attempts"]==0 and st["contact"]=="NOT_STARTED"

def test_try_reset_requires_operator_and_csrf(client):
    cid=try_cid(client);_,pid=me(client);client.post("/api/try/respond",json={"kind":"help"})
    login(client,"approver");assert client.post("/api/try/reset").status_code==403
    login(client,"operator");assert client.post("/api/try/reset",headers={"X-CSRF-Token":"wrong"}).status_code==403
    assert client.post("/api/try/reset").status_code==200
    with mod.db() as db:
        p=db.execute("SELECT * FROM participants WHERE id=?",(pid,)).fetchone();assert p["contact"]=="NOT_STARTED" and p["support"]=="NONE"
        assert db.execute("SELECT COUNT(*) FROM jobs WHERE campaign_id=?",(cid,)).fetchone()[0]==0
        assert db.execute("SELECT COUNT(*) FROM events WHERE campaign_id=? AND kind='TRY_RESET'",(cid,)).fetchone()[0]==1
        c=db.execute("SELECT * FROM campaigns WHERE id=?",(cid,)).fetchone();assert c["status"]=="RUNNING" and c["approved_by"]=="try-approver" and c["creator"]!=c["approved_by"]

def test_try_daily_reset_and_not_auto_completed(client):
    cid=try_cid(client);_,pid=me(client);client.post("/api/try/respond",json={"kind":"departed"})
    for _ in range(3):mod.tick()
    with mod.db() as db:assert db.execute("SELECT status FROM campaigns WHERE id=?",(cid,)).fetchone()[0]=="RUNNING"
    with mod.db() as db:db.execute("UPDATE campaigns SET approved_at=? WHERE id=?",((datetime.now(timezone.utc)-timedelta(days=1,hours=1)).isoformat(),cid))
    assert try_cid(client)==cid
    with mod.db() as db:
        assert db.execute("SELECT COUNT(*) FROM jobs WHERE campaign_id=?",(cid,)).fetchone()[0]==0
        assert db.execute("SELECT detail FROM events WHERE campaign_id=? AND kind='TRY_RESET'",(cid,)).fetchone()[0].startswith("매일 자동 초기화")

def test_arrival_delay_warning_display_only(client,monkeypatch):
    cid=make(client);approve(client,cid);run(client,cid)
    p=next(x for x in get(client,cid)["people"] if x["evacuation"]=="DEPARTED" and not x["shared"] and x["support"]=="NONE")
    old=(datetime.now(timezone.utc)-timedelta(minutes=40)).isoformat()
    with mod.db() as db:db.execute("UPDATE events SET occurred_at=? WHERE participant_id=? AND kind='DTMF_1'",(old,p["id"]))
    d=client.get("/api/dashboard/"+cid).json();x=next(r for r in d["people"] if r["id"]==p["id"])
    assert x["priority"]=="DELAYED" and "도착 미확인 40분" in x["priority_label"] and x["arrival_delayed"] and d["tiles"]["delayed"]==1
    assert d["arrival_delay_minutes"]==30
    ranks=[dashboard.RANK[r["priority"]] for r in d["people"]];assert ranks==sorted(ranks)
    assert dashboard.RANK["DELAYED"]<dashboard.RANK["DEPARTED"] and "DELAYED" in dashboard.ACTION_KEYS
    det=client.get(f"/api/dashboard/{cid}/people/{p['id']}").json()
    assert det["warning"] and "도착 미확인 40분" in det["warning"]["text"]
    with mod.db() as db:assert db.execute("SELECT evacuation FROM participants WHERE id=?",(p["id"],)).fetchone()[0]=="DEPARTED"   # 상태 자동 변경 없음
    monkeypatch.setenv("EVAC_ARRIVAL_DELAY_MIN","60")
    assert next(r for r in client.get("/api/dashboard/"+cid).json()["people"] if r["id"]==p["id"])["priority"]=="DEPARTED"
    monkeypatch.delenv("EVAC_ARRIVAL_DELAY_MIN")
    login(client,"field");assert event(client,cid,p["id"],"arrive",evidence="대피소에서 직접 확인").status_code==200
    assert next(r for r in client.get("/api/dashboard/"+cid).json()["people"] if r["id"]==p["id"])["priority"]=="ARRIVED"

def test_person_detail_basis_timeline_and_records_only(client):
    cid=make(client);approve(client,cid);run(client,cid)
    p=next(x for x in get(client,cid)["people"] if x["support"]=="REQUESTED")
    det=client.get(f"/api/dashboard/{cid}/people/{p['id']}").json()
    b=det["basis"];assert b["utterance"] is None and b["source"].startswith("숫자 버튼") and "2번" in b["classification"] and b["needs_human"]
    labels=[t["label"] for t in det["timeline"]];assert re.match(r"(모의 발신|휴대폰\(모의\)|집 전화\(모의\)) 1/2회차",labels[0]) and any("2번(도움 요청)" in l for l in labels)
    assert det["priority_reason"].startswith("도움 요청") and "도움 요청" in det["priority_reason"].split("—")[-1]
    assert det["since"] and det["since_minutes"] is not None and det["warning"] is None
    w=make(client)
    q=get(client,w)["people"][0];d2=client.get(f"/api/dashboard/{w}/people/{q['id']}").json()
    assert d2["basis"]["utterance"] is None and d2["basis"]["classification"] is None and d2["timeline"]==[]
    assert set(d2["attributes"])<= {q["need"],"공동 연락처(집 전화)",q["area"],"휴대폰 있음","휴대폰 없음 · 집 전화로만"}   # v4.3 가구 속성
    login(client,"helper");assert client.get(f"/api/dashboard/{cid}/people/{p['id']}").status_code==403

def test_dashboard_polls_no_qr(client):
    js=(ROOT/"static/dashboard.js").read_text();css=(ROOT/"static/dashboard.css").read_text()
    assert "timer=setTimeout(refresh,3000)" in js and "qr-fab" not in js and "qr-dialog" not in js and ".qr-" not in css
    assert client.get("/api/qr/watch.svg").status_code==404
    for f in ("watch.js","try.js"):
        s=(ROOT/"static"/f).read_text();assert "onclick" not in s and "innerHTML" in s
    assert "/api/try/" not in (ROOT/"static/watch.js").read_text()   # 보기 전용 화면은 상태를 바꾸는 경로를 부르지 않는다
