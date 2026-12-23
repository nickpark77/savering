"""Satellite hotspot REFERENCE layer (v3.3) with pluggable sources.

Safety boundary: this module only reads satellite services and returns display
data. It never imports dial/worker/integration code, never touches the campaign
database, and nothing in the approval/target/dispatch path imports it.
"""
import csv,io,json,os,sys,threading,time,logging,math,random
from array import array
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from pathlib import Path
import httpx

ROOT=Path(__file__).resolve().parent
SECRETS=ROOT/"data/secrets"
CACHE_FILE=ROOT/"data/cache/firms_hotspots.json"
API="https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{source}/{bbox}/{days}"
SOURCES=("VIIRS_NOAA20_NRT","VIIRS_NOAA21_NRT","VIIRS_SNPP_NRT","MODIS_NRT")
# West,South,East,North. East edge 131.9 keeps Ulleungdo/Dokdo; see INTEGRATIONS.md for limits.
DEFAULT_BBOX=(124.5,33.0,131.9,38.65)
DAYS=1
MAX_DAYS=2
TIMEOUT=15
TTL=30*60            # in-memory + disk cache lifetime
FAIL_BACKOFF=5*60    # after a failed refresh, wait before contacting FIRMS again (quota/respect)
KST=timezone(timedelta(hours=9))
BOM=chr(0xFEFF)
NOTICE="위성 열점은 참고 정보입니다. 공장·소각 등 오탐이 있고 관측 지연이 있습니다. 발신 근거로 쓰지 않으며 담당자가 공식 상황을 확인해 권역을 승인합니다."
EMPTY_NOTICE="자료 없음 ≠ 안전. 탐지 0건이나 조회 실패는 산불이 없다는 뜻이 아닙니다(관측 공백·구름·소규모 화재 미탐지)."
_AP=chr(39)
SOURCE_META={
 "name":"NASA FIRMS (Fire Information for Resource Management System)",
 "url":"https://firms.modaps.eosdis.nasa.gov/",
 "products":"VIIRS 375m NRT (NOAA-20·NOAA-21·Suomi NPP), MODIS 1km NRT (Terra·Aqua)",
 "license":"NASA 개방 데이터 정책 — 사용 제한 없음(공공 영역·CC0 상당)",
 "acknowledgement":"We acknowledge the use of data and/or imagery from NASA"+_AP+"s Fire Information for Resource Management System (FIRMS) (https://www.earthdata.nasa.gov/data/tools/firms), part of NASA"+_AP+"s Earth Science Data and Information System (ESDIS).",
}
LIMITS=["공장·발전소·소각·태양광 반사 등 오탐이 있습니다.","극궤도 위성은 하루 수 회만 지나가며 NRT 제공까지 약 3시간 지연될 수 있습니다.","VIIRS 약 375m·MODIS 약 1km 화소 단위라 위치·규모가 근사입니다.","구름·연기 아래 화재와 소규모 화재는 탐지되지 않을 수 있습니다.","사각 범위와 근사 경계선으로 북한·일본 지역을 제외해 경계 부근은 오분류될 수 있습니다.","해외(미국 NASA) 서비스이며 공공기관 망분리 환경에서의 접근 가능 여부는 [확인 필요]입니다."]
# Pluggable source registry. Each provider: id, label, cadence, resolution, key location, enabled.
PROVIDERS=[
 {"id":"NASA_FIRMS","label":"NASA FIRMS 위성 열점","cadence":"극궤도 위성 하루 수 회 통과 · NRT 약 3시간 지연","resolution":"VIIRS 약 375m · MODIS 약 1km",
  "key_file":"firms_map_key","key_env":"FIRMS_MAP_KEY","implemented":True,"primary":True},
 {"id":"KMA_GK2A_FF","label":"천리안2A 산불탐지(기상청, 10분 간격·2km)","cadence":"정지궤도 · API 제공 10분 간격(최근 시각부터 최대 6단계 이전까지 탐색)","resolution":"약 2km 격자 · 소규모 화재 탐지 한계",
  "key_file":"kma_apihub_key","key_env":"KMA_APIHUB_KEY","implemented":True,"primary":False,
  "endpoint":"https://apihub.kma.go.kr/api/typ01/cgi-bin/sat/nph-sat_ana_txt?tm=<KST yyyymmddhhmm>&obs=ff&help=1&authKey=<key>"},
]
SAT_NAMES={"N":"Suomi NPP","N20":"NOAA-20","N21":"NOAA-21","1":"NOAA-20","T":"Terra","A":"Aqua","Terra":"Terra","Aqua":"Aqua"}
# Approximate Military Demarcation Line / NLL-side boundary (lon,lat). Points north of it are excluded.
MDL=[(124.5,38.05),(124.95,38.05),(125.15,37.82),(125.6,37.75),(126.1,37.72),(126.2,37.84),(126.6,37.78),(126.68,37.95),(127.05,38.1),(127.3,38.25),(127.55,38.33),(127.9,38.32),(128.1,38.3),(128.3,38.5),(128.37,38.62),(131.9,38.62)]
REGIONS=[("서울",37.566,126.978),("부산",35.18,129.075),("대구",35.871,128.601),("인천",37.456,126.705),("광주",35.16,126.851),("대전",36.35,127.385),("울산",35.539,129.311),("세종",36.48,127.289),("경기",37.4,127.2),("강원",37.75,128.3),("충북",36.75,127.65),("충남",36.55,126.85),("전북",35.75,127.1),("전남",34.85,126.9),("경북",36.35,128.75),("경남",35.3,128.25),("제주",33.4,126.55),("경북",36.03,129.36),("경북",36.57,128.73),("경북",36.12,128.34),("강원",37.88,127.73),("강원",37.75,128.9),("강원",37.34,127.92),("경기",37.75,127.05),("경기",37.26,127.03),("전남",34.8,126.39),("전남",34.76,127.66),("경남",35.23,128.68),("경남",35.18,128.11),("충남",36.8,127.15),("전북",35.82,127.15),("충북",36.64,127.49)]
logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx INFO logs would contain the key-bearing URL
_LOCK=threading.Lock()
_MEM={"result":None,"last_attempt":0.0,"last_error":None}

def now():return datetime.now(timezone.utc)
def provider(pid):return next(p for p in PROVIDERS if p["id"]==pid)
def read_key(pid):
    p=provider(pid)
    k=os.environ.get(p["key_env"],"").strip()
    if k:return k
    try:return (SECRETS/p["key_file"]).read_text().strip() or None
    except OSError:return None
def map_key():return read_key("NASA_FIRMS")

def mdl_lat(lon):
    for (x1,y1),(x2,y2) in zip(MDL,MDL[1:]):
        if x1<=lon<=x2:return y1+(y2-y1)*(lon-x1)/(x2-x1) if x2!=x1 else max(y1,y2)
    return MDL[0][1] if lon<MDL[0][0] else MDL[-1][1]
def in_rok(lat,lon):
    """Approximate South Korea mask inside the default bbox."""
    w,s,e,n=DEFAULT_BBOX
    if not(w<=lon<=e and s<=lat<=n):return False
    if lat>mdl_lat(lon):return False                     # North Korea (approx.)
    if lon>129.1 and lat<34.9:return False               # Tsushima / northern Kyushu
    if lon>130.5 and lat<35.7:return False               # Yamaguchi / Shimane coast
    return True
def region(lat,lon):
    best=min(REGIONS,key=lambda r:(r[1]-lat)**2+((r[2]-lon)*math.cos(math.radians(lat)))**2)
    return best[0]
def distance_km(a,b,c,d):
    p=math.pi/180;h=math.sin((c-a)*p/2)**2+math.cos(a*p)*math.cos(c*p)*math.sin((d-b)*p/2)**2
    return round(12742*math.asin(math.sqrt(h)),1)

def confidence_label(v,instrument):
    v=str(v).strip().lower()
    if instrument=="VIIRS":return {"l":"low","n":"nominal","h":"high"}.get(v,"unknown")
    try:x=float(v)
    except ValueError:return "unknown"
    return "low" if x<30 else "high" if x>=80 else "nominal"

def parse_csv(text,source):
    """Returns (items, rejected_rows). Raises ValueError for non-CSV / error bodies."""
    text=(text or "").lstrip(BOM)
    reader=csv.DictReader(io.StringIO(text))
    need={"latitude","longitude","acq_date","acq_time"}
    if not reader.fieldnames or not need.issubset({f.strip() for f in reader.fieldnames}):
        raise ValueError("MALFORMED_CSV")
    items=[];bad=0
    for row in reader:
        try:
            row={(k or "").strip():(v or "").strip() for k,v in row.items() if isinstance(v,str) or v is None}
            lat=float(row["latitude"]);lon=float(row["longitude"])
            if not(-90<=lat<=90 and -180<=lon<=180):raise ValueError
            t=row["acq_time"].zfill(4)
            utc=datetime.strptime(row["acq_date"]+" "+t,"%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)
            instrument=row.get("instrument") or ("MODIS" if source.startswith("MODIS") else "VIIRS")
            sat=row.get("satellite","")
            frp=row.get("frp","")
            items.append({"lat":round(lat,5),"lon":round(lon,5),"acquired_at_utc":utc.isoformat(),
              "acquired_at_kst":utc.astimezone(KST).isoformat(),"satellite":SAT_NAMES.get(sat,sat or "미상"),
              "instrument":instrument,"confidence":row.get("confidence",""),"confidence_level":confidence_label(row.get("confidence",""),instrument),
              "frp":float(frp) if frp else None,"daynight":row.get("daynight",""),"source":source})
        except (ValueError,KeyError,TypeError):bad+=1
    return items,bad

def fetch_source(key,source,bbox,days,client):
    url=API.format(key=key,source=source,bbox=",".join(str(x) for x in bbox),days=days)
    try:
        r=client.get(url)
    except httpx.TimeoutException:return {"source":source,"status":"FAILED","error":"TIMEOUT","items":[],"rejected":0}
    except httpx.HTTPError as e:return {"source":source,"status":"FAILED","error":"NETWORK_"+type(e).__name__,"items":[],"rejected":0}
    if r.status_code!=200:return {"source":source,"status":"FAILED","error":"HTTP_"+str(r.status_code),"items":[],"rejected":0}
    try:items,bad=parse_csv(r.text,source)
    except ValueError:return {"source":source,"status":"FAILED","error":"MALFORMED_RESPONSE","items":[],"rejected":0}
    return {"source":source,"status":"OK","error":None,"items":items,"rejected":bad}

def dedupe(items):
    seen=set();out=[]
    for x in items:
        k=(round(x["lat"],4),round(x["lon"],4),x["acquired_at_utc"],x["satellite"],x["instrument"])
        if k in seen:continue
        seen.add(k);out.append(x)
    return out

def refresh(key,days=DAYS,client_factory=None):
    """Contacts FIRMS once per product (parallel). Returns a cache record (never contains the key)."""
    days=max(1,min(MAX_DAYS,int(days)))
    factory=client_factory or (lambda:httpx.Client(timeout=TIMEOUT,trust_env=False,follow_redirects=False))
    with factory() as client, ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        results=list(pool.map(lambda s:fetch_source(key,s,DEFAULT_BBOX,days,client),SOURCES))
    ok=[r for r in results if r["status"]=="OK"]
    raw=dedupe([x for r in ok for x in r["items"]])
    kept=[x for x in raw if in_rok(x["lat"],x["lon"])]
    for x in kept:x["region"]=region(x["lat"],x["lon"])
    kept.sort(key=lambda x:x["acquired_at_utc"],reverse=True)
    return {"ok":bool(ok),"fetched_at":now().isoformat(),"days":days,"bbox":list(DEFAULT_BBOX),
      "sources":[{"source":r["source"],"status":r["status"],"error":r["error"],"count":len(r["items"]),"rejected_rows":r["rejected"]} for r in results],
      "excluded_outside_rok":len(raw)-len(kept),"items":kept}

def _load_disk():
    try:return json.loads(CACHE_FILE.read_text())
    except (OSError,ValueError):return None
def _save_disk(rec):
    CACHE_FILE.parent.mkdir(parents=True,exist_ok=True)
    tmp=CACHE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec,ensure_ascii=False))
    os.chmod(tmp,0o600);tmp.replace(CACHE_FILE)

def wait_idle(timeout=60):
    """Waits until no feed refresh is running (used by tests and shutdown)."""
    for f in FEEDS.values():
        if f.lock.acquire(timeout=timeout):f.lock.release()

def reset_cache():
    wait_idle()
    with _LOCK:_MEM.update(result=None,last_attempt=0.0,last_error=None)
    _GK.update(result=None,last_attempt=0.0,last_error=None)
    _FR.update(result=None,last_attempt=0.0,last_error=None)

# ---------------- GK2A (천리안2A) fire detection via KMA API Hub text grid ----------------
GK2A_API="https://apihub.kma.go.kr/api/typ01/cgi-bin/sat/nph-sat_ana_txt"
GK2A_DIR=ROOT/"data/gk2a"
GK2A_CACHE=ROOT/"data/cache/gk2a_fire.json"
GK2A_N=900
GK2A_TTL=10*60
GK2A_SLOTS=7            # current 10-minute slot + 6 earlier slots
GK2A_TIMEOUT=30
_GK={"result":None,"last_attempt":0.0,"last_error":None,"grid":None}

def gk2a_grid():
    """Official 900x900 lat/lon grid (float32 LE, row 0 = north) downloaded from KMA nph-gk2a_latlon_api."""
    if _GK["grid"] is None:
        lat=array("f");lon=array("f")
        lat.frombytes((GK2A_DIR/"ko_2km_lat.f32").read_bytes());lon.frombytes((GK2A_DIR/"ko_2km_lon.f32").read_bytes())
        if sys.byteorder!="little":lat.byteswap();lon.byteswap()
        if len(lat)!=GK2A_N*GK2A_N or len(lon)!=GK2A_N*GK2A_N:raise ValueError("GRID_SIZE")
        _GK["grid"]=(lat,lon)
    return _GK["grid"]

def gk2a_parse(text):
    """Returns fire cell indices (row-major, row 0 = north). Raises ValueError on missing/short/invalid grids."""
    text=text or ""
    if "file not found" in text[:200].lower():raise ValueError("NOT_AVAILABLE")
    body=",".join(l for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#"))
    vals=[v.strip() for v in body.split(",") if v.strip()]
    if len(vals)!=GK2A_N*GK2A_N:raise ValueError("WRONG_LENGTH")
    fires=[]
    for i,v in enumerate(vals):
        if v=="0":continue
        if v=="1":fires.append(i)
        elif not v.lstrip("-").isdigit():raise ValueError("NON_INTEGER")
    return fires

def gk2a_slots(at=None):
    t=(at or now()).astimezone(KST).replace(second=0,microsecond=0)
    t=t.replace(minute=t.minute//10*10)
    return [t-timedelta(minutes=10*i) for i in range(GK2A_SLOTS)]

def gk2a_refresh(key,client_factory=None):
    factory=client_factory or (lambda:httpx.Client(timeout=GK2A_TIMEOUT,trust_env=False,follow_redirects=False))
    tried=[];last="NONE"
    with factory() as client:
        for slot in gk2a_slots():
            tm=slot.strftime("%Y%m%d%H%M")
            try:r=client.get(GK2A_API,params={"tm":tm,"obs":"ff","help":"1","authKey":key})
            except httpx.TimeoutException:return {"ok":False,"error":"TIMEOUT","tried":tried+[tm]}
            except httpx.HTTPError as e:return {"ok":False,"error":"NETWORK_"+type(e).__name__,"tried":tried+[tm]}
            tried.append(tm)
            if r.status_code in (401,403):return {"ok":False,"error":"AUTH_"+str(r.status_code),"tried":tried}
            if r.status_code!=200:          # e.g. transient 504 for one slot: try the previous slot
                last="HTTP_"+str(r.status_code);continue
            try:fires=gk2a_parse(r.text)
            except ValueError as e:
                last=str(e);continue
            lat,lon=gk2a_grid()
            items=[];excluded=0
            for i in fires:
                y=float(lat[i]);x=float(lon[i])
                if math.isnan(y) or math.isnan(x) or not in_rok(y,x):excluded+=1;continue
                items.append({"lat":round(y,4),"lon":round(x,4),"row":i//GK2A_N,"col":i%GK2A_N,"acquired_at_utc":slot.astimezone(timezone.utc).isoformat(),
                  "acquired_at_kst":slot.isoformat(),"satellite":"GK2A","instrument":"AMI","confidence":"","confidence_level":"unknown",
                  "frp":None,"daynight":"","source":"GK2A_FF","region":region(y,x)})
            return {"ok":True,"fetched_at":now().isoformat(),"observed_at_kst":slot.isoformat(),"tm":tm,"tried":tried,
                    "fire_cells_total":len(fires),"excluded_outside_rok":excluded,"items":items}
    return {"ok":False,"error":"NO_RECENT_GRID_"+last,"tried":tried}

def gk2a_view(bbox=None,near=None,limit=20,client_factory=None):
    rec,hint,err=gk2a_record(client_factory)
    if hint=="PENDING":state="LOADING"
    elif hint=="NO_KEY" and not rec:state="NO_KEY"
    elif hint=="FAILED" and not rec:state="FETCH_FAILED"
    elif hint:state="STALE"
    else:state="OK_WITH_DETECTIONS" if rec["items"] else "OK_EMPTY"
    items=list(rec["items"]) if rec else []
    if bbox:items=[x for x in items if bbox[0]<=x["lon"]<=bbox[2] and bbox[1]<=x["lat"]<=bbox[3]]
    if near:
        items=sorted((dict(x,distance_km=distance_km(near[0],near[1],x["lat"],x["lon"])) for x in items),key=lambda x:x["distance_km"])
    if state in ("OK_WITH_DETECTIONS","OK_EMPTY") and bbox:state="OK_WITH_DETECTIONS" if items else "OK_EMPTY"
    obs=rec.get("observed_at_kst") if rec else None
    fetched=rec.get("fetched_at") if rec else None
    regions={}
    for x in items:regions[x["region"]]=regions.get(x["region"],0)+1
    t=now()
    return {"state":state,"count":len(items),"items":items[:max(1,min(100,limit))],"newest_acquired_at_kst":obs,
      "data_age_minutes":round((t-datetime.fromisoformat(obs)).total_seconds()/60) if obs else None,
      "fetched_at_kst":datetime.fromisoformat(fetched).astimezone(KST).isoformat() if fetched else None,
      "cache_age_minutes":round((t-datetime.fromisoformat(fetched)).total_seconds()/60) if fetched else None,
      "refresh_error":err,"regions":regions,"excluded_outside_rok":rec.get("excluded_outside_rok",0) if rec else 0,
      "fire_cells_total":rec.get("fire_cells_total") if rec else None,"note":None}

# ---------------- GK2A 산불위험도(obs=fr): 하루 1회 09:00 KST 상대값 격자 ----------------
FR_CACHE=ROOT/"data/cache/gk2a_fire_risk.json"
FR_TTL=6*3600
FR_DAYS_BACK=3          # today 09:00 KST + 3 previous days
FR_FILL=-9000           # values <= this are fill/missing (observed -9999)
FR_RADIUS_KM=10
FR_LABEL="상대값 · 등급 기준 미정 · 사전 점검 참고(발신 아님)"
FR_NOTE="천리안2A 산불위험도는 기상청이 하루 1회(09:00 KST) 제공하는 상대값 격자입니다. 머리말에 등급 정의가 없어 안전/위험 등급으로 바꾸지 않으며, 발신·권역 승인 근거로 쓰지 않습니다."
_FR={"result":None,"last_attempt":0.0,"last_error":None,"rok":None}

def percentile(sorted_vals,q):
    if not sorted_vals:return None
    pos=(len(sorted_vals)-1)*q/100.0;lo=math.floor(pos);hi=math.ceil(pos)
    v=sorted_vals[lo]+(sorted_vals[hi]-sorted_vals[lo])*(pos-lo)
    return round(v,1)

def rok_indices():
    if _FR["rok"] is None:
        lat,lon=gk2a_grid()
        _FR["rok"]=[i for i in range(GK2A_N*GK2A_N) if not math.isnan(lat[i]) and in_rok(lat[i],lon[i])]
    return _FR["rok"]

def fr_parse(text):
    """Returns 810000 floats (row-major, row 0 = north). Raises ValueError for missing/short/invalid grids."""
    text=text or ""
    if "file not found" in text[:200].lower():raise ValueError("NOT_AVAILABLE")
    body=",".join(l for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#"))
    vals=[v.strip() for v in body.split(",") if v.strip()]
    if len(vals)!=GK2A_N*GK2A_N:raise ValueError("WRONG_LENGTH")
    try:return [float(v) for v in vals]
    except ValueError:raise ValueError("NON_NUMERIC")

def fr_slots(at=None):
    t=(at or now()).astimezone(KST)
    base=t.replace(hour=9,minute=0,second=0,microsecond=0)
    if base>t:base-=timedelta(days=1)
    return [base-timedelta(days=i) for i in range(FR_DAYS_BACK+1)]

def fr_summarize(vals,slot):
    lat,lon=gk2a_grid()
    cells=[];by_region={}
    for i in rok_indices():
        v=vals[i]
        if v<=FR_FILL:continue
        y=round(float(lat[i]),4);x=round(float(lon[i]),4);r=region(y,x)
        cells.append([y,x,v]);by_region.setdefault(r,[]).append(v)
    allv=sorted(c[2] for c in cells)
    regions=[]
    for r,vs in by_region.items():
        vs.sort();regions.append({"region":r,"cells":len(vs),"p50":percentile(vs,50),"p90":percentile(vs,90),"max":max(vs)})
    regions.sort(key=lambda x:(-x["p90"],-x["max"]))
    return {"ok":True,"fetched_at":now().isoformat(),"base_time_kst":slot.isoformat(),"tm":slot.strftime("%Y%m%d%H%M"),
            "valid_cells":len(allv),"p50":percentile(allv,50),"p90":percentile(allv,90),"max":allv[-1] if allv else None,
            "regions":regions,"cells":cells}

def fr_refresh(key,client_factory=None):
    factory=client_factory or (lambda:httpx.Client(timeout=60,trust_env=False,follow_redirects=False))
    tried=[];last="NONE"
    with factory() as client:
        for slot in fr_slots():
            tm=slot.strftime("%Y%m%d%H%M")
            try:r=client.get(GK2A_API,params={"tm":tm,"obs":"fr","help":"1","authKey":key})
            except httpx.TimeoutException:return {"ok":False,"error":"TIMEOUT","tried":tried+[tm]}
            except httpx.HTTPError as e:return {"ok":False,"error":"NETWORK_"+type(e).__name__,"tried":tried+[tm]}
            tried.append(tm)
            if r.status_code in (401,403):return {"ok":False,"error":"AUTH_"+str(r.status_code),"tried":tried}
            if r.status_code!=200:last="HTTP_"+str(r.status_code);continue
            try:vals=fr_parse(r.text)
            except ValueError as e:last=str(e);continue
            rec=fr_summarize(vals,slot);rec["tried"]=tried
            return rec
    return {"ok":False,"error":"NO_RECENT_GRID_"+last,"tried":tried}

def fr_view(near=None,client_factory=None):
    rec,hint,err=fr_record(client_factory)
    if hint=="PENDING":state="LOADING"
    elif hint=="NO_KEY" and not rec:state="NO_KEY"
    elif hint=="FAILED" and not rec:state="FETCH_FAILED"
    elif hint:state="STALE"
    else:state="OK" if rec["valid_cells"] else "OK_EMPTY"
    t=now();base=rec.get("base_time_kst") if rec else None;fetched=rec.get("fetched_at") if rec else None
    point=None
    if near and rec and rec.get("cells"):
        vs=sorted(c[2] for c in rec["cells"] if distance_km(near[0],near[1],c[0],c[1])<=FR_RADIUS_KM)
        point={"lat":near[0],"lon":near[1],"radius_km":FR_RADIUS_KM,"cells":len(vs),
               "max":vs[-1] if vs else None,"p90":percentile(vs,90),"national_p90":rec["p90"],
               "p90_minus_national_p90":round(percentile(vs,90)-rec["p90"],1) if vs and rec["p90"] is not None else None,
               "note":None if vs else "반경 10km 안에 유효 격자가 없습니다(바다·비산림 등). 자료 없음 ≠ 안전."}
    return {"id":"KMA_GK2A_FR","label":"천리안2A 산불위험도(기상청, 하루 1회 09:00·2km)","caption":FR_LABEL,"note":FR_NOTE,
      "state":state,"reference_only":True,"usable_for_dispatch":False,"grades":None,
      "base_time_kst":base,"data_age_minutes":round((t-datetime.fromisoformat(base)).total_seconds()/60) if base else None,
      "fetched_at_kst":datetime.fromisoformat(fetched).astimezone(KST).isoformat() if fetched else None,
      "refresh_error":err,"valid_cells":rec.get("valid_cells") if rec else None,
      "distribution":{"p50":rec.get("p50"),"p90":rec.get("p90"),"max":rec.get("max")} if rec else None,
      "top_regions_by_p90":(rec.get("regions") or [])[:5] if rec else [],"point":point}

# ---------------- Cache feeds + background warm-up (v3.4.2) ----------------
# The request path never waits on an external fetch longer than REQUEST_WAIT seconds:
# it serves cached data immediately (or LOADING when nothing was ever fetched) while a
# refresh continues in the background. A daemon warm-up loop refreshes each feed when its
# TTL is reached, so a viewer normally never triggers a fetch. Quotas: FIRMS >= 30 min,
# GK2A FF >= 10 min, GK2A FR >= 6 h between successful refreshes; 5 min back-off after a failure.
REQUEST_WAIT=float(os.environ.get("EVAC_SAT_REQUEST_WAIT","1.5"))
BG_INITIAL_DELAY=2.0
BG_INTERVAL=(45.0,75.0)       # loop sleep with jitter (seconds)

def _save_json(path,rec):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec,ensure_ascii=False));os.chmod(tmp,0o600);tmp.replace(path)

class Feed:
    def __init__(self,name,mem,cache_attr,ttl_attr,grace,fetch,key_id):
        self.name=name;self.mem=mem;self.cache_attr=cache_attr;self.ttl_attr=ttl_attr;self.grace=grace
        self.fetch=fetch;self.key_id=key_id;self.lock=threading.Lock();self.refreshes=0
    @property
    def ttl(self):return globals()[self.ttl_attr]
    def cache_file(self):return globals()[self.cache_attr]          # module attribute: patchable in tests
    def load(self):
        if self.mem.get("result") is None:
            try:self.mem["result"]=json.loads(self.cache_file().read_text())
            except (OSError,ValueError):pass
        return self.mem.get("result")
    def age(self,rec):return (now()-datetime.fromisoformat(rec["fetched_at"])).total_seconds() if rec else None
    def due(self):
        rec=self.load()
        if rec is not None and self.age(rec)<self.ttl:return False
        if self.mem.get("last_error") and time.time()-self.mem.get("last_attempt",0.0)<FAIL_BACKOFF:return False
        return True
    def refresh_now(self,client_factory=None):
        key=read_key(self.key_id)
        if not key or not self.lock.acquire(blocking=False):return False
        try:
            self.mem["last_attempt"]=time.time()
            try:new=self.fetch(key,client_factory)
            except Exception as e:new={"ok":False,"error":"REFRESH_"+type(e).__name__}   # never surface exception text
            if new.get("ok"):
                self.mem["result"]=new;self.mem["last_error"]=None;self.refreshes+=1
                try:_save_json(self.cache_file(),new)
                except OSError:pass
            else:self.mem["last_error"]=new.get("error") or ",".join(sorted({x["error"] for x in new.get("sources",[]) if x.get("error")})) or "FETCH_FAILED"
            return True
        finally:self.lock.release()
    def get(self,client_factory=None):
        """Returns (record, hint, error). hint: None | NO_KEY | FAILED | PENDING."""
        if not read_key(self.key_id):return self.load(),"NO_KEY",None
        if self.due() and not self.lock.locked():
            t=threading.Thread(target=self.refresh_now,args=(client_factory,),daemon=True,name="sat-"+self.name)
            t.start();t.join(REQUEST_WAIT)
        rec=self.load()
        if self.mem.get("last_error"):return rec,"FAILED",self.mem["last_error"]
        if rec is None:return None,"PENDING",None
        if self.age(rec)>=self.ttl+self.grace:return rec,"FAILED","REFRESH_PENDING"
        return rec,None,None

def kick_all(client_factory=None):
    """Starts due refreshes in parallel and waits at most REQUEST_WAIT seconds in total."""
    threads=[]
    for f in FEEDS.values():
        if read_key(f.key_id) and f.due() and not f.lock.locked():
            t=threading.Thread(target=f.refresh_now,args=(client_factory,),daemon=True,name="sat-"+f.name);t.start();threads.append(t)
    deadline=time.time()+REQUEST_WAIT
    for t in threads:t.join(max(0.0,deadline-time.time()))

FEEDS={}
def _register():
    FEEDS["NASA_FIRMS"]=Feed("NASA_FIRMS",_MEM,"CACHE_FILE","TTL",15*60,lambda k,cf:refresh(k,client_factory=cf),"NASA_FIRMS")
    FEEDS["KMA_GK2A_FF"]=Feed("KMA_GK2A_FF",_GK,"GK2A_CACHE","GK2A_TTL",5*60,gk2a_refresh,"KMA_GK2A_FF")
    FEEDS["KMA_GK2A_FR"]=Feed("KMA_GK2A_FR",_FR,"FR_CACHE","FR_TTL",3600,fr_refresh,"KMA_GK2A_FF")

def cached_record(client_factory=None):return FEEDS["NASA_FIRMS"].get(client_factory)
def gk2a_record(client_factory=None):return FEEDS["KMA_GK2A_FF"].get(client_factory)
def fr_record(client_factory=None):return FEEDS["KMA_GK2A_FR"].get(client_factory)

_BG={"thread":None,"stop":threading.Event(),"runs":0,"last_run":None,"last_refreshed":[]}
def warm_once(client_factory=None):
    done=[]
    for f in FEEDS.values():
        if read_key(f.key_id) and f.due() and f.refresh_now(client_factory):done.append(f.name)
    _BG["runs"]+=1;_BG["last_run"]=now().isoformat();_BG["last_refreshed"]=done
    return done
def _loop():
    stop=_BG["stop"]
    if stop.wait(BG_INITIAL_DELAY):return
    while True:
        try:warm_once()
        except Exception:logging.getLogger("satellite").warning("satellite warm-up error")
        if stop.wait(random.uniform(*BG_INTERVAL)):return
def start():
    if _BG["thread"] and _BG["thread"].is_alive():return _BG["thread"]
    _BG["stop"]=threading.Event()
    t=threading.Thread(target=_loop,daemon=True,name="satellite-warmup");_BG["thread"]=t;t.start();return t
def stop(timeout=5):
    _BG["stop"].set()
    if _BG["thread"]:_BG["thread"].join(timeout)

_register()

def parse_bbox(text):
    if not text:return None
    try:w,s,e,n=[float(x) for x in text.split(",")]
    except ValueError:raise ValueError("bbox는 서경,남위,동경,북위 숫자 4개입니다.")
    W,S,E,N=DEFAULT_BBOX
    if not(W<=w<e<=E and S<=s<n<=N):raise ValueError("bbox는 기본 국내 범위 안에서만 조회할 수 있습니다.")
    return (w,s,e,n)

def view(bbox=None,near=None,limit=20,client_factory=None):
    kick_all(client_factory)
    rec,hint,err=cached_record(client_factory)
    t=now()
    if hint=="PENDING":state="LOADING"
    elif hint=="NO_KEY" and not rec:state="NO_KEY"
    elif hint=="FAILED" and not rec:state="FETCH_FAILED"
    elif hint in ("FAILED","NO_KEY"):state="STALE"
    else:state="OK_WITH_DETECTIONS" if rec["items"] else "OK_EMPTY"
    items=list(rec["items"]) if rec else []
    if bbox:items=[x for x in items if bbox[0]<=x["lon"]<=bbox[2] and bbox[1]<=x["lat"]<=bbox[3]]
    if near:
        items=[dict(x,distance_km=distance_km(near[0],near[1],x["lat"],x["lon"])) for x in items]
        items.sort(key=lambda x:x["distance_km"])
    if state in ("OK_WITH_DETECTIONS","OK_EMPTY") and bbox:state="OK_WITH_DETECTIONS" if items else "OK_EMPTY"
    newest=max((x["acquired_at_utc"] for x in items),default=None)
    by_sat={};by_region={}
    for x in items:
        by_sat[x["satellite"]]=by_sat.get(x["satellite"],0)+1;by_region[x["region"]]=by_region.get(x["region"],0)+1
    fetched=rec["fetched_at"] if rec else None
    newest_kst=datetime.fromisoformat(newest).astimezone(KST).isoformat() if newest else None
    public=lambda p:{k:p[k] for k in ("id","label","cadence","resolution","implemented","primary")}
    gk=gk2a_view(bbox,near,limit,client_factory)
    providers=[dict(public(provider("NASA_FIRMS")),state=state,count=len(items),newest_acquired_at_kst=newest_kst,
                    data_age_minutes=round((t-datetime.fromisoformat(newest)).total_seconds()/60) if newest else None,note=None),
               dict(public(provider("KMA_GK2A_FF")),**gk)]
    return {"state":state,"reference_only":True,"usable_for_dispatch":False,"notice":NOTICE,"empty_notice":EMPTY_NOTICE,
      "primary_provider":"NASA_FIRMS","providers":providers,
      "count":len(items),"items":items[:max(1,min(100,limit))],
      "newest_acquired_at_kst":newest_kst,
      "data_age_minutes":round((t-datetime.fromisoformat(newest)).total_seconds()/60) if newest else None,
      "fetched_at":fetched,"fetched_at_kst":datetime.fromisoformat(fetched).astimezone(KST).isoformat() if fetched else None,
      "cache_age_minutes":round((t-datetime.fromisoformat(fetched)).total_seconds()/60) if fetched else None,
      "refresh_error":err,"satellites":by_sat,"regions":by_region,
      "sources":rec.get("sources",[]) if rec else [],"days":rec.get("days",DAYS) if rec else DAYS,
      "bbox":list(bbox or DEFAULT_BBOX),"excluded_outside_rok":rec.get("excluded_outside_rok",0) if rec else 0,
      "near":{"lat":near[0],"lon":near[1]} if near else None,
      "zone_distance":"작업 권역(zone)은 좌표 없이 이름만 저장되어 권역 거리 대신 근사 시·도와 선택 기준점(near) 거리만 제공합니다.",
      "fire_risk":fr_view(near,client_factory),
      "source_meta":SOURCE_META,"limitations":LIMITS}

def install(app,core):
    from fastapi import Depends,HTTPException,Query
    @app.get("/api/satellite-hotspots",tags=["reference"],summary="위성 열점(참고) — NASA FIRMS·천리안2A 산불탐지·산불위험도(상대값), 발신·승인 근거 아님")
    def hotspots(bbox:str|None=Query(None,description="서경,남위,동경,북위 (기본 국내 범위 안)"),
                 near_lat:float|None=Query(None,ge=33,le=38.65),near_lon:float|None=Query(None,ge=124.5,le=131.9),
                 limit:int=Query(20,ge=1,le=100),u=Depends(core.user)):
        try:b=parse_bbox(bbox)
        except ValueError as e:raise HTTPException(422,str(e))
        if (near_lat is None)!=(near_lon is None):raise HTTPException(422,"near_lat와 near_lon을 함께 지정해 주세요.")
        return view(b,(near_lat,near_lon) if near_lat is not None else None,limit)
