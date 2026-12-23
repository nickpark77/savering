"""Live FIRMS verification against the running service. Records counts/timestamps only (no key, no coordinates list)."""
import json,time
from pathlib import Path
from datetime import datetime,timezone
import httpx
root=Path(__file__).resolve().parents[1]
key=(root/"data/secrets/firms_map_key").read_text().strip()
kma=(root/"data/secrets/kma_apihub_key").read_text().strip()
c=httpx.Client(base_url="http://127.0.0.1:8126",trust_env=False,timeout=90)
r=c.post("/api/demo-login",headers={"X-Demo-Login":"synthetic"},json={"role":"operator"});r.raise_for_status()
c.headers["X-CSRF-Token"]=r.json()["csrf"]
t=time.time();r=c.get("/api/satellite-hotspots?limit=100");elapsed=round(time.time()-t,2)
assert r.status_code==200,r.status_code
assert key not in r.text and kma not in r.text
d=r.json()
t=time.time();r2=c.get("/api/satellite-hotspots");cached_elapsed=round(time.time()-t,2)
anon=httpx.get("http://127.0.0.1:8126/api/satellite-hotspots",trust_env=False).status_code
health=c.get("/api/health").json()
cache=root/"data/cache/firms_hotspots.json"
out={"verified_at":datetime.now(timezone.utc).isoformat(),"service_version":health["version"],
 "endpoint":"GET /api/satellite-hotspots","authenticated_status":r.status_code,"unauthenticated_status":anon,
 "state":d["state"],"count":d["count"],"newest_acquired_at_kst":d["newest_acquired_at_kst"],"data_age_minutes":d["data_age_minutes"],
 "fetched_at_kst":d["fetched_at_kst"],"satellites":d["satellites"],"regions":d["regions"],"excluded_outside_rok":d["excluded_outside_rok"],
 "sources":d["sources"],"providers":[{k:p.get(k) for k in ("id","label","state","count","newest_acquired_at_kst","data_age_minutes","fetched_at_kst","fire_cells_total","excluded_outside_rok","regions","refresh_error")} for p in d["providers"]],
 "kma_key_absent_from_response":kma not in r.text and kma not in r2.text,
 "fire_risk":{k:d["fire_risk"].get(k) for k in ("state","base_time_kst","data_age_minutes","fetched_at_kst","valid_cells","distribution","top_regions_by_p90","refresh_error","caption","usable_for_dispatch")},
 "fire_risk_point_uiseong_ref":(lambda q:{k:q.get(k) for k in ("lat","lon","radius_km","cells","max","p90","national_p90","p90_minus_national_p90")} if q else None)(c.get("/api/satellite-hotspots?near_lat=36.36565&near_lon=128.60226").json()["fire_risk"]["point"]),
 "kma_key_absent_from_fr_cache":(root/"data/cache/gk2a_fire_risk.json").exists() and kma not in (root/"data/cache/gk2a_fire_risk.json").read_text(),
 "kma_key_absent_from_gk2a_cache":(root/"data/cache/gk2a_fire.json").exists() and kma not in (root/"data/cache/gk2a_fire.json").read_text(),
 "first_call_seconds":elapsed,"cached_call_seconds":cached_elapsed,"cached_same_fetch":r2.json()["fetched_at"]==d["fetched_at"],
 "key_absent_from_response":key not in r.text and key not in r2.text,
 "key_absent_from_disk_cache":cache.exists() and key not in cache.read_text(),
 "disk_cache_mode":oct(cache.stat().st_mode & 0o777) if cache.exists() else None,
 "reference_only":d["reference_only"],"usable_for_dispatch":d["usable_for_dispatch"],
 "note":"실제 NASA FIRMS 호출(4개 제품, 30분 캐시)과 기상청 API허브 천리안2A 산불탐지 호출(최근 10분 슬롯부터 탐색)과 산불위험도 호출(obs=fr, 09:00 KST, 최대 3일 전까지 탐색, 6시간 캐시). 산불위험도는 상대값이며 등급 기준이 없다. 개수·시각만 기록하며 키·좌표 목록은 기록하지 않음. 열점은 참고 정보이며 발신 근거가 아님."}
(root/"evidence/v34-live-verification.json").write_text(json.dumps(out,ensure_ascii=False,indent=2))
print(json.dumps(out,ensure_ascii=False,indent=1))
