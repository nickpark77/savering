"""v4.3 시연 캠페인 준비 — 앱 API만 쓴다(모의 발신·합성 주민, 실제 전화 없음).
가람마을 40명 30가구를 만들어 승인 → 모의 발신 → 재확인 → 도착 확인 일부 → 조력자 수락 1건 → 모의 시간 경과(자동 인계) → 119 이관 1건까지 진행한다.
사용: python tools/seed_v43_demo.py http://127.0.0.1:8127 [--scenario OUTAGE|STANDARD] [--count 40] [--title ...] [--out 파일]
"""
import argparse,json,secrets,sys,time,urllib.request,http.cookiejar
MSG="[모의 훈련] 산불 대피 확인 안내입니다. 대피를 시작하셨다면 1번, 도움이 필요하시면 2번을 눌러 주세요. 실제 재난 지시가 아닌 훈련입니다."
ap=argparse.ArgumentParser();ap.add_argument("base");ap.add_argument("--scenario",default="STANDARD");ap.add_argument("--count",type=int,default=40)
ap.add_argument("--title",default="가람마을 산불 대피 훈련");ap.add_argument("--out");ap.add_argument("--light",action="store_true",help="발신·재확인까지만")
a=ap.parse_args();B=a.base.rstrip("/")
jar=http.cookiejar.CookieJar();op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar));csrf={"v":""}
def call(path,method="GET",body=None,extra=None):
    h={"Content-Type":"application/json","X-CSRF-Token":csrf["v"],"Origin":B}|(extra or {})
    r=urllib.request.Request(B+path,data=json.dumps(body).encode() if body is not None else None,method=method,headers=h)
    try:
        with op.open(r,timeout=60) as x:return json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e:raise SystemExit(f"{method} {path} → {e.code} {e.read().decode()[:200]}")
def login(role):csrf["v"]=call("/api/demo-login","POST",{"role":role},{"X-Demo-Login":"synthetic"})["csrf"]
def ev(cid,pid,kind,**kw):return call(f"/api/campaigns/{cid}/people/{pid}/events","POST",{"kind":kind,"event_id":"seed-"+secrets.token_hex(8),**kw})
def board(cid):return call("/api/dashboard/"+cid)
def wait(cid,t=180):
    for _ in range(t):
        if call("/api/campaigns/"+cid)["campaign"]["status"]=="COMPLETE":return
        time.sleep(1)
    raise SystemExit("발신 차수가 끝나지 않았습니다")
login("operator")
cid=call("/api/campaigns","POST",{"title":a.title,"count":a.count,"hazard":"WILDFIRE","scenario":a.scenario,"destination":"가람마을 훈련 대피소","message":MSG})["id"]
login("approver");call(f"/api/campaigns/{cid}/approve","POST")
login("operator");call(f"/api/campaigns/{cid}/dispatch","POST");wait(cid)
call(f"/api/campaigns/{cid}/retry","POST");wait(cid)
out={"campaign":cid}
if not a.light:
    d=board(cid);P={p["id"]:p for p in d["people"]};H=d["households"]
    ms=lambda h:[P[i] for i in h["member_ids"]]
    login("field")
    full=[h for h in H if h["size"]>1 and all(p["evacuation"]=="DEPARTED" and p["support"]=="NONE" for p in ms(h))][:2]
    singles=[h for h in H if h["size"]==1 and ms(h)[0]["evacuation"]=="DEPARTED"][:2]
    for h in full+singles:
        for p in ms(h):ev(cid,p["id"],"arrive",evidence="대피소 현장 확인자가 본인 직접 확인")
    mixed=next((h for h in H if h not in full and h["size"]==3 and len({(p["contact"],p["evacuation"],p["support"]) for p in ms(h)})>=2),None)
    if mixed:
        dep=[p for p in ms(mixed) if p["evacuation"]=="DEPARTED"]
        if dep:ev(cid,dep[0]["id"],"arrive",evidence="대피소 현장 확인자가 본인 직접 확인")
        out["mixed_household"]=mixed["id"]
    login("operator")
    req=[p for p in board(cid)["people"] if p["support"]=="REQUESTED"]
    one=next((p for p in req if p["area"]=="1반"),None)
    if one:
        ev(cid,one["id"],"assign",helper_id="demo-h01");login("helper");ev(cid,one["id"],"accept");login("operator");out["accepted"]=one["id"]
    call(f"/api/campaigns/{cid}/simulate-time","POST",{})
    rest=[p for p in board(cid)["people"] if p["support"] in ("REQUESTED","ASSIGNED","DECLINED") and not p["rescue_119"] and p["id"]!=(one or {}).get("id")]
    singles_help=[p for p in rest if not p["shared"]] or rest
    if singles_help:
        A=singles_help[0];call(f"/api/campaigns/{cid}/simulate-time","POST",{"participant_id":A["id"]});call(f"/api/campaigns/{cid}/simulate-time","POST",{"participant_id":A["id"]});out["auto_119"]=A["id"]
    if len(rest)>1:
        Bp=next(p for p in rest if p["id"]!=out.get("auto_119"));call(f"/api/campaigns/{cid}/simulate-time","POST",{"participant_id":Bp["id"]});out["stage2"]=Bp["id"]
    d=board(cid)
    g=[p for p in d["people"] if p["guardian_alerts"] and p["has_mobile"] and p["has_home"] and p["contact"] in ("NO_ANSWER","FAILED")]
    if g:out["guardian_example"]=g[0]["id"];out["guardian_household"]=g[0]["household_id"]
d=board(cid);from collections import Counter
out|={"priorities":Counter(p["priority"] for p in d["people"]),"households":len(d["households"]),"rescues":len(d["rescues"]),"shortage":d["coverage"]["shortage"],"outages":[o["label"] for o in d["outages"]]}
print(json.dumps(out,ensure_ascii=False))
if a.out:open(a.out,"w").write(json.dumps(out,ensure_ascii=False,indent=1))
