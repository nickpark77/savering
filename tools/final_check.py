import json,hashlib,io,zipfile
from pathlib import Path
import httpx,sys
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
import app
(root/"openapi.json").write_text(json.dumps(app.app.openapi(),ensure_ascii=False,indent=2))
readme=root/"README.md"
s=readme.read_text().replace("python3 -m venv .venv","mkdir -p _tmp data\npython3 -m venv .venv")
s += "\n압축을 다른 U 서버 폴더에 풀었다면 해당 폴더에서 bash deploy/run.sh로 실행할 수 있습니다. 기본 연결은 127.0.0.1:8126이며, 내부망 공개가 필요한 경우 EVAC_BIND를 명시합니다.\n"
readme.write_text(s)
c=httpx.Client(base_url="http://127.0.0.1:8126",trust_env=False)
assert c.get("/").status_code==200
assert c.get("/api/package").status_code==401
r=c.post("/api/demo-login",headers={"X-Demo-Login":"synthetic"},json={"role":"operator"})
r.raise_for_status()
assert c.get("/api/health").json()["worker"]["error"] is None
assert c.get("/api/readiness").json()["release"]["api_tests"]==30
print("Final HTTP, auth and readiness: PASS")
