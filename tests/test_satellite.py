"""v3.3 satellite hotspot reference layer: mocked FIRMS HTTP, states, safety boundary."""
from test_integrations import live
import ast,json,os,stat,logging
from datetime import datetime,timezone,timedelta
from pathlib import Path
import pytest,httpx
import app as core,satellite as sat

ROOT=Path(__file__).resolve().parents[1]
KEY="TESTKEY-SECRET-0123456789abcdef"
HEADER="latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight"
MODIS_HEADER="latitude,longitude,brightness,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_t31,frp,daynight"
def today():return datetime.now(timezone.utc).strftime("%Y-%m-%d")

class Resp:
    def __init__(self,status,text):self.status_code=status;self.text=text
class Fake:
    """Stands in for httpx.Client. handler(source)->Resp or raises."""
    calls=[]
    handler=None
    def __init__(self,*a,**k):pass
    def __enter__(self):return self
    def __exit__(self,*a):pass
    gk_calls=[]
    gk_handler=None
    fr_calls=[]
    fr_handler=None
    def get(self,url,params=None):
        if "apihub.kma.go.kr" in url and (params or {}).get("obs")=="fr":
            Fake.fr_calls.append(dict(params or {}))
            return Fake.fr_handler(params)
        if "apihub.kma.go.kr" in url:
            Fake.gk_calls.append(dict(params or {}))
            return Fake.gk_handler(params)
        Fake.calls.append(url)
        source=url.split("/")[-3]
        return Fake.handler(source,url)

def normal(source,url):
    d=today()
    if source=="MODIS_NRT":return Resp(200,MODIS_HEADER+"\n35.9,128.6,320.1,1,1,"+d+",412,A,MODIS,85,6.1NRT,290,22.5,D\n")
    sat={"VIIRS_NOAA20_NRT":"N20","VIIRS_NOAA21_NRT":"N21","VIIRS_SNPP_NRT":"N"}[source]
    rows=[f"37.5,128.9,330,0.4,0.4,{d},512,{sat},VIIRS,h,2.0NRT,290,5.1,D",
          f"37.5,128.9,330,0.4,0.4,{d},512,{sat},VIIRS,h,2.0NRT,290,5.1,D",   # duplicate
          f"39.0,127.5,330,0.4,0.4,{d},300,{sat},VIIRS,n,2.0NRT,290,1.0,N",   # north of bbox/MDL
          f"38.1,126.6,330,0.4,0.4,{d},300,{sat},VIIRS,n,2.0NRT,290,1.0,N",   # Kaesong (North)
          f"33.6,130.4,330,0.4,0.4,{d},300,{sat},VIIRS,l,2.0NRT,290,1.0,N"]   # Fukuoka (Japan)
    return Resp(200,HEADER+"\n"+"\n".join(rows)+"\n")


N=900
NL=chr(10)
def fake_grid():
    from array import array
    lat=array("f",[45.729-(i//N)*0.0185 for i in range(N*N)]);lon=array("f",[114.0+(i%N)*0.0267 for i in range(N*N)])
    return (lat,lon)
def cell(lat,lon):return round((45.729-lat)/0.0185)*N+round((lon-114.0)/0.0267)
def grid_text(ones=(),length=N*N,header=True):
    v=["0"]*length
    for i in ones:v[i]="1"
    rows=[",".join("%3s"%x for x in v[r:r+N]) for r in range(0,length,N)]
    h=NL.join(["#----","#  [위성분석자료(API) ]","#  격자정보(NY, NX) = 900, 900","#----",""]) if header else ""
    return h+NL.join(rows)+NL

@pytest.fixture
def env(tmp_path,monkeypatch):
    sec=tmp_path/"sec";sec.mkdir()
    (sec/"firms_map_key").write_text(KEY)
    monkeypatch.setattr(sat,"SECRETS",sec)
    monkeypatch.setattr(sat,"CACHE_FILE",tmp_path/"cache/firms.json")
    monkeypatch.delenv("FIRMS_MAP_KEY",raising=False);monkeypatch.delenv("KMA_APIHUB_KEY",raising=False)
    monkeypatch.setattr(sat,"GK2A_CACHE",tmp_path/"cache/gk2a.json")
    monkeypatch.setitem(sat._GK,"grid",fake_grid())
    monkeypatch.setattr(sat,"FR_CACHE",tmp_path/"cache/fr.json")
    monkeypatch.setitem(sat._FR,"rok",None)
    monkeypatch.setattr(sat.httpx,"Client",Fake)
    monkeypatch.setattr(sat,"REQUEST_WAIT",60.0)   # synchronous semantics for state tests; non-blocking path tested separately
    Fake.calls=[];Fake.handler=normal;Fake.gk_calls=[];Fake.gk_handler=lambda p:Resp(500,"unexpected");Fake.fr_calls=[];Fake.fr_handler=lambda p:Resp(200,"# file not found")
    sat.reset_cache()
    yield sec
    sat.reset_cache()

def no_key_leak(*texts):
    for t in texts:assert KEY not in t

def test_normal_merge_dedupe_kst_and_mask(env):
    d=sat.view()
    assert d["state"]=="OK_WITH_DETECTIONS" and len(Fake.calls)==4
    assert {u.split("/")[-3] for u in Fake.calls}==set(sat.SOURCES)
    assert all("/124.5,33.0,131.9,38.65/1" in u for u in Fake.calls)
    # 3 VIIRS satellites x 1 kept point + 1 MODIS; duplicates removed; North Korea/Japan excluded
    assert d["count"]==4 and d["excluded_outside_rok"]==9
    assert d["satellites"]=={"NOAA-20":1,"NOAA-21":1,"Suomi NPP":1,"Aqua":1}
    v=next(x for x in d["items"] if x["satellite"]=="NOAA-20")
    assert v["acquired_at_kst"].endswith("14:12:00+09:00") and v["confidence_level"]=="high" and v["frp"]==5.1
    m=next(x for x in d["items"] if x["satellite"]=="Aqua")
    assert m["acquired_at_kst"].endswith("13:12:00+09:00") and m["confidence_level"]=="high"
    assert d["newest_acquired_at_kst"].endswith("14:12:00+09:00") and d["data_age_minutes"] is not None
    assert v["region"]=="강원" and m["region"]=="대구"
    assert d["reference_only"] and d["usable_for_dispatch"] is False
    assert "발신 근거로 쓰지 않으며" in d["notice"] and "FIRMS" in d["source_meta"]["acknowledgement"]
    no_key_leak(json.dumps(d))

def test_empty_is_not_safe(env):
    Fake.handler=lambda s,u:Resp(200,(MODIS_HEADER if s=="MODIS_NRT" else HEADER)+"\n")
    d=sat.view()
    assert d["state"]=="OK_EMPTY" and d["count"]==0 and d["newest_acquired_at_kst"] is None
    assert "자료 없음 ≠ 안전" in d["empty_notice"]
    body=json.dumps(d,ensure_ascii=False)
    assert "위험 없음" not in body and "안전합니다" not in body

def test_failure_is_fetch_failed_and_backs_off(env):
    def boom(s,u):raise httpx.ConnectError("connect failed for "+u)  # message contains the key URL
    Fake.handler=boom
    d=sat.view()
    assert d["state"]=="FETCH_FAILED" and d["count"]==0 and d["items"]==[]
    assert d["refresh_error"]=="NETWORK_ConnectError"
    no_key_leak(json.dumps(d))
    n=len(Fake.calls);d2=sat.view()
    assert len(Fake.calls)==n and d2["state"]=="FETCH_FAILED"   # failure backoff: no hammering
    def slow(s,u):raise httpx.ReadTimeout("t")
    Fake.handler=slow
    sat.reset_cache();assert sat.view()["refresh_error"]=="TIMEOUT"
    Fake.handler=lambda s,u:Resp(500,"err "+u);sat.reset_cache()
    d=sat.view();assert d["state"]=="FETCH_FAILED" and d["refresh_error"]=="HTTP_500";no_key_leak(json.dumps(d))

def test_no_key_never_calls_network(env):
    (env/"firms_map_key").unlink()
    d=sat.view()
    assert d["state"]=="NO_KEY" and Fake.calls==[] and d["count"]==0
    assert "자료 없음 ≠ 안전" in d["empty_notice"]

def test_env_key_is_used(env,monkeypatch):
    (env/"firms_map_key").unlink();monkeypatch.setenv("FIRMS_MAP_KEY",KEY)
    assert sat.view()["state"]=="OK_WITH_DETECTIONS"

def test_stale_serves_previous_data_marked(env):
    first=sat.view();assert first["state"]=="OK_WITH_DETECTIONS"
    old=(datetime.now(timezone.utc)-timedelta(hours=3)).isoformat()
    sat._MEM["result"]["fetched_at"]=old
    Fake.handler=lambda s,u:Resp(503,"down")
    d=sat.view()
    assert d["state"]=="STALE" and d["count"]==first["count"] and d["refresh_error"]=="HTTP_503"
    assert d["cache_age_minutes"]>=179

def test_stale_from_disk_after_restart(env):
    sat.view();sat.reset_cache()
    rec=json.loads(sat.CACHE_FILE.read_text());rec["fetched_at"]=(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()
    sat.CACHE_FILE.write_text(json.dumps(rec));(env/"firms_map_key").unlink()
    d=sat.view();assert d["state"]=="STALE" and d["count"]==4

def test_malformed_csv(env):
    Fake.handler=lambda s,u:Resp(200,"Invalid MAP_KEY.")
    d=sat.view();assert d["state"]=="FETCH_FAILED" and d["refresh_error"]=="MALFORMED_RESPONSE"
    sat.reset_cache()
    Fake.handler=lambda s,u:Resp(200,HEADER+"\nabc,128.9,1,1,1,"+today()+",512,N,VIIRS,h,2,1,1,D\n37.5,128.9,1,1,1,not-a-date,512,N,VIIRS,h,2,1,1,D\n36.5,128.9,1,1,1,"+today()+",5,N,VIIRS,n,2,1,,D\n")
    d=sat.view()
    assert d["state"]=="OK_WITH_DETECTIONS" and all(s["rejected_rows"]==2 for s in d["sources"])
    x=d["items"][0];assert x["acquired_at_kst"].endswith("09:05:00+09:00") and x["frp"] is None

def test_partial_source_failure_is_visible(env):
    Fake.handler=lambda s,u:Resp(500,"x") if s=="MODIS_NRT" else normal(s,u)
    d=sat.view()
    assert d["state"]=="OK_WITH_DETECTIONS" and d["count"]==3
    assert {s["source"]:s["status"] for s in d["sources"]}["MODIS_NRT"]=="FAILED"

def test_cache_ttl_and_private_disk_cache(env):
    sat.view();n=len(Fake.calls);sat.view();sat.view()
    assert len(Fake.calls)==n==4
    mode=stat.S_IMODE(os.stat(sat.CACHE_FILE).st_mode);assert mode==0o600
    no_key_leak(sat.CACHE_FILE.read_text())

def test_httpx_logging_cannot_print_key_url():
    assert logging.getLogger("httpx").getEffectiveLevel()>=logging.WARNING

def test_endpoint_auth_bbox_near(live,env):
    c,cfg=live
    r=c.get("/api/satellite-hotspots");assert r.status_code==200,r.text
    d=r.json();assert d["state"]=="OK_WITH_DETECTIONS" and d["count"]==4;no_key_leak(r.text)
    d=c.get("/api/satellite-hotspots?bbox=128,35,129,36.5").json()
    assert d["count"]==1 and d["items"][0]["satellite"]=="Aqua"
    d=c.get("/api/satellite-hotspots?bbox=125,33.1,125.5,33.2").json()
    assert d["state"]=="OK_EMPTY" and d["count"]==0
    d=c.get("/api/satellite-hotspots?near_lat=37.45&near_lon=128.85").json()
    assert d["items"][0]["distance_km"]<10 and d["items"][-1]["distance_km"]>100
    assert c.get("/api/satellite-hotspots?bbox=100,20,140,50").status_code==422
    assert c.get("/api/satellite-hotspots?bbox=a,b").status_code==422
    assert c.get("/api/satellite-hotspots?near_lat=37").status_code==422
    c.cookies.clear()
    assert c.get("/api/satellite-hotspots").status_code==401

# ---------------- HARD SAFETY RULE: hotspots can never create/approve/target/dial ----------------
def imports(path):
    tree=ast.parse(Path(path).read_text());names=set()
    for n in ast.walk(tree):
        if isinstance(n,ast.Import):names|={a.name.split(".")[0] for a in n.names}
        if isinstance(n,ast.ImportFrom) and n.module:names.add(n.module.split(".")[0])
    return names,tree

def test_dial_worker_and_approval_code_never_import_satellite():
    for f in ["integrations.py","workspace.py","provider_selection.py"]:
        names,tree=imports(ROOT/f)
        assert "satellite" not in names and "satellite" not in (ROOT/f).read_text(),f
    names,tree=imports(ROOT/"app.py")
    guarded={"create_campaign","approve","dispatch","retry","tick","work","call_result","valid_approval","snapshot","create","roster","action","revise"}
    found=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name in guarded]
    assert len({f.name for f in found})==len(guarded)
    for fn in found:assert "satellite" not in ast.unparse(fn),fn.name

def test_satellite_module_has_no_write_or_dial_capability():
    names,tree=imports(ROOT/"satellite.py")
    assert not names & {"app","integrations","workspace","provider_selection","sqlite3","twilio"}
    idents={n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}|{n.attr for n in ast.walk(tree) if isinstance(n,ast.Attribute)}
    for word in ["db","queue_call","queue_analysis","create_campaign","dispatch","dispatch_once","approve","cancel_call","execute","roles"]:
        assert word not in idents,word
    consts=[n.value for n in ast.walk(tree) if isinstance(n,ast.Constant) and isinstance(n.value,str)]
    assert not any(k in c.upper() for c in consts for k in ("INSERT INTO","UPDATE CAMPAIGNS","DELETE FROM"))
    routes=[r for r in core.app.routes if getattr(r,"path","").startswith("/api/satellite")]
    assert routes and all(r.methods=={"GET"} for r in routes)

def test_hotspots_do_not_change_campaigns_jobs_calls_or_approval(live,env):
    c,cfg=live
    cid=c.post("/api/campaigns",json={"title":"위성 안전 경계 검사","message":"[모의 훈련] 안전 경계 검사 안내입니다.","count":40}).json()["id"]
    tables=["campaigns","participants","jobs","events","live_calls","agent_jobs","workspace_tasks","workspace_calls"]
    def counts():
        with core.db() as db:return {t:db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    before=counts()
    for q in ["","?near_lat=37.45&near_lon=128.85","?bbox=128,35,129,36.5"]:
        d=c.get("/api/satellite-hotspots"+q).json();assert d["count"]>0
    assert counts()==before
    camp=c.get("/api/campaigns/"+cid).json()["campaign"]
    assert camp["status"]=="DRAFT" and camp["approved_by"] is None
    # dispatch still requires a human approval regardless of detections
    assert c.post("/api/campaigns/"+cid+"/dispatch").status_code==409
    assert c.post("/api/satellite-hotspots").status_code==405

# ---------------- GK2A (천리안2A) fire grid ----------------
GK_KEY="KMA-TEST-KEY-abcdef0123"
SK=(37.5,128.9);NK=(39.2,127.4)
def gk_on(env,handler):
    (env/"kma_apihub_key").write_text(GK_KEY);Fake.gk_handler=handler
def gk(d):return next(p for p in d["providers"] if p["id"]=="KMA_GK2A_FF")

def test_gk2a_fire_cells_mapped_filtered_and_timed(env):
    gk_on(env,lambda p:Resp(200,grid_text([cell(*SK),cell(*NK)])))
    d=sat.view();g=gk(d)
    assert g["state"]=="OK_WITH_DETECTIONS" and g["count"]==1 and g["excluded_outside_rok"]==1 and g["fire_cells_total"]==2
    x=g["items"][0];assert abs(x["lat"]-SK[0])<0.02 and abs(x["lon"]-SK[1])<0.02 and x["region"]=="강원" and x["satellite"]=="GK2A"
    slot=sat.gk2a_slots()[0]
    assert g["newest_acquired_at_kst"]==slot.isoformat() and g["newest_acquired_at_kst"].endswith("+09:00")
    assert len(Fake.gk_calls)==1 and Fake.gk_calls[0]["obs"]=="ff" and Fake.gk_calls[0]["tm"]==slot.strftime("%Y%m%d%H%M")
    assert g["label"]=="천리안2A 산불탐지(기상청, 10분 간격·2km)" and g["data_age_minutes"] is not None
    assert d["reference_only"] and d["usable_for_dispatch"] is False
    body=json.dumps(d);assert GK_KEY not in body and KEY not in body

def test_gk2a_steps_back_to_latest_available_slot(env):
    seq=iter([Resp(200,"# file not found"),Resp(504,""),Resp(200,grid_text([cell(*SK)]))])
    gk_on(env,lambda p:next(seq))
    g=gk(sat.view())
    assert g["state"]=="OK_WITH_DETECTIONS" and len(Fake.gk_calls)==3
    assert g["newest_acquired_at_kst"]==sat.gk2a_slots()[2].isoformat()

def test_gk2a_wrong_length_and_header_only(env):
    gk_on(env,lambda p:Resp(200,grid_text([],length=N*N-900)))
    g=gk(sat.view())
    assert g["state"]=="FETCH_FAILED" and g["refresh_error"]=="NO_RECENT_GRID_WRONG_LENGTH" and len(Fake.gk_calls)==sat.GK2A_SLOTS
    sat.reset_cache();Fake.gk_calls=[]
    Fake.gk_handler=lambda p:Resp(200,"#----"+NL+"#  header only"+NL)
    assert gk(sat.view())["refresh_error"]=="NO_RECENT_GRID_WRONG_LENGTH"

def test_gk2a_all_zero_is_empty_not_safe(env):
    gk_on(env,lambda p:Resp(200,grid_text([])))
    d=sat.view();g=gk(d)
    assert g["state"]=="OK_EMPTY" and g["count"]==0 and "자료 없음 ≠ 안전" in d["empty_notice"]
    assert "위험 없음" not in json.dumps(d,ensure_ascii=False)

def test_gk2a_auth_and_http_errors_do_not_leak_key(env):
    gk_on(env,lambda p:Resp(401,"{\"result\":{\"status\":401}}"))
    g=gk(sat.view())
    assert g["state"]=="FETCH_FAILED" and g["refresh_error"]=="AUTH_401" and len(Fake.gk_calls)==1
    n=len(Fake.gk_calls);sat.view();assert len(Fake.gk_calls)==n            # failure backoff
    sat.reset_cache();Fake.gk_calls=[];Fake.gk_handler=lambda p:Resp(502,"bad gateway")
    d=sat.view();assert gk(d)["refresh_error"]=="NO_RECENT_GRID_HTTP_502" and len(Fake.gk_calls)==sat.GK2A_SLOTS and GK_KEY not in json.dumps(d)
    sat.reset_cache()
    def boom(p):raise httpx.ConnectError("failed "+str(p))
    Fake.gk_handler=boom
    d=sat.view();assert gk(d)["refresh_error"]=="NETWORK_ConnectError" and GK_KEY not in json.dumps(d)

def test_gk2a_no_key_offline(env):
    g=gk(sat.view());assert g["state"]=="NO_KEY" and Fake.gk_calls==[]

def test_gk2a_cache_ttl_disk_and_stale(env):
    gk_on(env,lambda p:Resp(200,grid_text([cell(*SK)])))
    sat.view();sat.view();assert len(Fake.gk_calls)==1
    assert stat.S_IMODE(os.stat(sat.GK2A_CACHE).st_mode)==0o600 and GK_KEY not in sat.GK2A_CACHE.read_text()
    sat._GK["result"]["fetched_at"]=(datetime.now(timezone.utc)-timedelta(minutes=30)).isoformat()
    Fake.gk_handler=lambda p:Resp(503,"down")
    g=gk(sat.view());assert g["state"]=="STALE" and g["count"]==1 and g["refresh_error"]=="NO_RECENT_GRID_HTTP_503"

def test_gk2a_bbox_and_near_apply(live,env):
    c,cfg=live;gk_on(env,lambda p:Resp(200,grid_text([cell(*SK),cell(35.2,128.1)])))
    g=gk(c.get("/api/satellite-hotspots?bbox=128,35,129,36").json());assert g["count"]==1
    g=gk(c.get("/api/satellite-hotspots?near_lat=37.45&near_lon=128.85").json());assert g["items"][0]["distance_km"]<10

@pytest.mark.skipif(not (sat.GK2A_DIR/"ko_2km_lat.f32").exists(),reason="official grid not present")
def test_official_grid_orientation():
    sat._GK["grid"]=None
    lat,lon=sat.gk2a_grid()
    assert len(lat)==N*N and abs(lat[0]-45.729)<0.01 and abs(lat[N*N-1]-29.312)<0.01 and lat[0]>lat[N*(N-1)]
    sat._GK["grid"]=None

# ---------------- GK2A 산불위험도(obs=fr) ----------------
def fr_text(values=None,length=N*N,fill="-9999"):
    v=[fill]*length
    for i,x in (values or {}).items():v[i]=str(x)
    rows=[",".join(v[r:r+N]) for r in range(0,length,N)]
    return NL.join(["#----","#  [위성분석자료(API) ]","#  격자정보(NY, NX) = 900, 900","#----"]+rows)+NL
GW=(37.5,128.9);GB=(36.36,128.6)
def fr_values():
    d={}
    for k,(dy,dx) in enumerate([(0,0),(0,1),(1,0),(1,1)]):d[cell(*GW)+dy*N+dx]=[90,80,85,70][k]
    for k,(dy,dx) in enumerate([(0,0),(0,1),(1,0)]):d[cell(*GB)+dy*N+dx]=[50,40,45][k]
    d[cell(39.2,127.4)]=99          # North Korea: excluded
    return d
def fr_on(env,handler):
    (env/"kma_apihub_key").write_text(GK_KEY);Fake.fr_handler=handler;Fake.gk_handler=lambda p:Resp(200,grid_text([]))

def test_fr_distribution_regions_and_labels(env):
    fr_on(env,lambda p:Resp(200,fr_text(fr_values())))
    d=sat.view();r=d["fire_risk"]
    assert r["state"]=="OK" and r["valid_cells"]==7 and r["base_time_kst"]==sat.fr_slots()[0].isoformat()
    assert r["distribution"]=={"p50":70.0,"p90":87.0,"max":90.0}
    assert [x["region"] for x in r["top_regions_by_p90"]]==["강원","경북"] and r["top_regions_by_p90"][0]["p90"]==88.5
    assert r["caption"]=="상대값 · 등급 기준 미정 · 사전 점검 참고(발신 아님)" and r["grades"] is None
    assert r["reference_only"] and r["usable_for_dispatch"] is False and d["usable_for_dispatch"] is False
    assert Fake.fr_calls[0]["obs"]=="fr" and Fake.fr_calls[0]["tm"].endswith("0900")
    body=json.dumps(d,ensure_ascii=False);assert GK_KEY not in body and "위험 없음" not in body and "안전합니다" not in body

def test_fr_point_10km_vs_national(env):
    fr_on(env,lambda p:Resp(200,fr_text(fr_values())))
    p=sat.view(near=(37.5,128.9))["fire_risk"]["point"]
    assert p["cells"]==4 and p["max"]==90.0 and p["p90"]==88.5 and p["national_p90"]==87.0 and p["p90_minus_national_p90"]==1.5
    p=sat.view(near=(34.0,130.0))["fire_risk"]["point"]
    assert p["cells"]==0 and p["max"] is None and "자료 없음 ≠ 안전" in p["note"]

def test_fr_all_fill_is_empty_not_safe(env):
    fr_on(env,lambda p:Resp(200,fr_text({})))
    r=sat.view()["fire_risk"]
    assert r["state"]=="OK_EMPTY" and r["valid_cells"]==0 and r["distribution"]["p90"] is None and r["top_regions_by_p90"]==[]

def test_fr_steps_back_by_day(env):
    seq=iter([Resp(200,"# file not found"),Resp(200,fr_text(fr_values()))])
    fr_on(env,lambda p:next(seq))
    r=sat.view()["fire_risk"]
    assert r["state"]=="OK" and len(Fake.fr_calls)==2 and r["base_time_kst"]==sat.fr_slots()[1].isoformat()

def test_fr_wrong_length_auth_and_network(env):
    fr_on(env,lambda p:Resp(200,fr_text({},length=N*N-N)))
    r=sat.view()["fire_risk"]
    assert r["state"]=="FETCH_FAILED" and r["refresh_error"]=="NO_RECENT_GRID_WRONG_LENGTH" and len(Fake.fr_calls)==sat.FR_DAYS_BACK+1
    sat.reset_cache();Fake.fr_calls=[];Fake.fr_handler=lambda p:Resp(401,"unauthorized")
    d=sat.view();r=d["fire_risk"]
    assert r["state"]=="FETCH_FAILED" and r["refresh_error"]=="AUTH_401" and len(Fake.fr_calls)==1 and GK_KEY not in json.dumps(d)
    n=len(Fake.fr_calls);sat.view();assert len(Fake.fr_calls)==n           # failure backoff
    sat.reset_cache()
    def boom(p):raise httpx.ConnectError("failed "+str(p))
    Fake.fr_handler=boom
    d=sat.view();assert d["fire_risk"]["refresh_error"]=="NETWORK_ConnectError" and GK_KEY not in json.dumps(d)

def test_fr_cache_6h_disk_and_stale(env):
    fr_on(env,lambda p:Resp(200,fr_text(fr_values())))
    sat.view();sat.view();assert len(Fake.fr_calls)==1
    assert stat.S_IMODE(os.stat(sat.FR_CACHE).st_mode)==0o600 and GK_KEY not in sat.FR_CACHE.read_text()
    sat._FR["result"]["fetched_at"]=(datetime.now(timezone.utc)-timedelta(hours=5)).isoformat()
    sat.view();assert len(Fake.fr_calls)==1                                   # still within 6h
    sat._FR["result"]["fetched_at"]=(datetime.now(timezone.utc)-timedelta(hours=7)).isoformat()
    Fake.fr_handler=lambda p:Resp(503,"down")
    r=sat.view()["fire_risk"]
    assert r["state"]=="STALE" and r["valid_cells"]==7 and r["refresh_error"]=="NO_RECENT_GRID_HTTP_503"

def test_fr_no_key_offline(env):
    r=sat.view()["fire_risk"];assert r["state"]=="NO_KEY" and Fake.fr_calls==[]

def test_fr_slot_selection():
    kst=sat.KST
    s=sat.fr_slots(datetime(2026,10,16,8,0,tzinfo=kst))
    assert s[0]==datetime(2026,10,15,9,0,tzinfo=kst) and len(s)==sat.FR_DAYS_BACK+1 and s[-1]==datetime(2026,10,12,9,0,tzinfo=kst)
    assert sat.fr_slots(datetime(2026,10,16,10,0,tzinfo=kst))[0]==datetime(2026,10,16,9,0,tzinfo=kst)

def test_fr_endpoint_near(live,env):
    c,cfg=live;fr_on(env,lambda p:Resp(200,fr_text(fr_values())))
    r=c.get("/api/satellite-hotspots?near_lat=37.5&near_lon=128.9").json()["fire_risk"]
    assert r["point"]["cells"]==4 and r["usable_for_dispatch"] is False

# ---------------- v3.4.2: non-blocking request path + background warm-up ----------------
import threading,time as _time
def gated(gate,inner):
    def h(*a):
        gate.wait(10);return inner(*a)
    return h

def test_request_never_blocks_on_slow_first_fetch(env,monkeypatch):
    monkeypatch.setattr(sat,"REQUEST_WAIT",0.2);gate=threading.Event()
    Fake.handler=gated(gate,normal)
    t=_time.time();d=sat.view();el=_time.time()-t
    assert el<1.5 and d["state"]=="LOADING" and d["count"]==0 and "자료 없음 ≠ 안전" in d["empty_notice"]
    gate.set();sat.wait_idle()
    d=sat.view();assert d["state"]=="OK_WITH_DETECTIONS" and d["count"]==4

def test_expired_cache_served_immediately_while_refreshing(env,monkeypatch):
    first=sat.view();assert first["count"]==4
    monkeypatch.setattr(sat,"REQUEST_WAIT",0.2);gate=threading.Event()
    old=(datetime.now(timezone.utc)-timedelta(seconds=sat.TTL+60)).isoformat()
    sat._MEM["result"]["fetched_at"]=old;Fake.handler=gated(gate,normal)
    t=_time.time();d=sat.view();el=_time.time()-t
    assert el<1.5 and d["state"]=="OK_WITH_DETECTIONS" and d["count"]==4 and d["fetched_at"]==old   # within grace: not STALE
    gate.set();sat.wait_idle()
    assert sat.view()["fetched_at"]>old

def test_beyond_grace_is_marked_stale_without_waiting(env,monkeypatch):
    sat.view();monkeypatch.setattr(sat,"REQUEST_WAIT",0.2);gate=threading.Event()
    sat._MEM["result"]["fetched_at"]=(datetime.now(timezone.utc)-timedelta(seconds=sat.TTL+sat.FEEDS["NASA_FIRMS"].grace+60)).isoformat()
    Fake.handler=gated(gate,normal)
    t=_time.time();d=sat.view();el=_time.time()-t
    assert el<1.5 and d["state"]=="STALE" and d["count"]==4 and d["refresh_error"]=="REFRESH_PENDING"
    gate.set();sat.wait_idle()

def test_warm_once_respects_ttl_and_backoff(env):
    gk_on(env,lambda p:Resp(200,grid_text([cell(*SK)])));Fake.fr_handler=lambda p:Resp(200,fr_text(fr_values()))
    assert sorted(sat.warm_once())==["KMA_GK2A_FF","KMA_GK2A_FR","NASA_FIRMS"]
    n=(len(Fake.calls),len(Fake.gk_calls),len(Fake.fr_calls))
    assert sat.warm_once()==[] and (len(Fake.calls),len(Fake.gk_calls),len(Fake.fr_calls))==n      # nothing due
    sat._MEM["result"]["fetched_at"]=(datetime.now(timezone.utc)-timedelta(minutes=31)).isoformat()
    assert sat.warm_once()==["NASA_FIRMS"]
    sat._GK["result"]["fetched_at"]=(datetime.now(timezone.utc)-timedelta(minutes=11)).isoformat()
    Fake.gk_handler=lambda p:Resp(401,"no")
    assert sat.warm_once()==["KMA_GK2A_FF"] and sat._GK["last_error"]=="AUTH_401"
    assert sat.warm_once()==[]                                                                      # 5-minute back-off
    g=next(p for p in sat.view()["providers"] if p["id"]=="KMA_GK2A_FF");assert g["state"]=="STALE" and g["count"]==1

def test_warm_once_without_keys_contacts_nobody(env):
    (env/"firms_map_key").unlink()
    assert sat.warm_once()==[] and Fake.calls==[] and Fake.gk_calls==[] and Fake.fr_calls==[]

def test_background_loop_starts_with_jitter_and_stops(monkeypatch):
    runs=[]
    monkeypatch.setattr(sat,"BG_INITIAL_DELAY",0.01);monkeypatch.setattr(sat,"BG_INTERVAL",(0.02,0.04))
    monkeypatch.setattr(sat,"warm_once",lambda client_factory=None:runs.append(1))
    t=sat.start()
    for _ in range(100):
        if len(runs)>=2:break
        _time.sleep(0.02)
    sat.stop();assert len(runs)>=2 and not t.is_alive()

def test_warmup_only_started_by_worker_lifespan():
    names,tree=imports(ROOT/"app.py")
    life=next(n for n in ast.walk(tree) if isinstance(n,(ast.AsyncFunctionDef,ast.FunctionDef)) and n.name=="lifespan")
    guard=[n for n in ast.walk(life) if isinstance(n,ast.If) and "EVAC_WORKER" in ast.unparse(n.test)]
    assert guard and "satellite.start()" in ast.unparse(guard[0]) and "satellite.stop()" in ast.unparse(life)

def test_total_request_wait_is_shared_across_feeds(env,monkeypatch):
    monkeypatch.setattr(sat,"REQUEST_WAIT",0.3);gate=threading.Event()
    gk_on(env,gated(gate,lambda p:Resp(200,grid_text([]))));Fake.fr_handler=gated(gate,lambda p:Resp(200,fr_text({})))
    Fake.handler=gated(gate,normal)
    t=_time.time();d=sat.view();el=_time.time()-t
    assert el<0.9 and d["state"]=="LOADING" and d["fire_risk"]["state"]=="LOADING"
    assert next(p for p in d["providers"] if p["id"]=="KMA_GK2A_FF")["state"]=="LOADING"
    gate.set();sat.wait_idle()
