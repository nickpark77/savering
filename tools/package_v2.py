import json,hashlib,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
names=["app.py","integrations.py","schema.sql","README.md","INTEGRATIONS.md","DESIGN_CONTRACT.md","requirements.lock","openapi.json","deploy/run.sh","deploy/evac-checkcall.service","deploy/evac-voice.caddy","tools/backup.py","tools/collect_sources.py","tools/configure_phone.py","tools/verify_real_ai.py","data/source_summary.json"]
files=[root/x for x in names]
files += [p for p in (root/"static").glob("*") if p.is_file()]
files += [p for p in (root/"tests").glob("*.py")]
files += [p for p in (root/"evidence").glob("v2-*") if p.suffix in (".png",".json",".xml",".txt")]
files += [root/"evidence/release.json"]
for p in files:
 assert p.exists(),p
 assert not any(x in p.parts for x in ("config","secrets","_tmp"))
manifest=[{"path":str(p.relative_to(root)),"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
(root/"release/MANIFEST-v2.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
target=root/"release/evac-checkcall-v2.0.zip"
with zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED) as z:
 for p in files:z.write(p,"evac-checkcall/"+str(p.relative_to(root)))
 z.write(root/"release/MANIFEST-v2.json","evac-checkcall/MANIFEST.json")
with zipfile.ZipFile(target) as z:
 assert z.testzip() is None
 assert not any("sqlite3" in n or "/secrets/" in n or "/config/" in n or "Caddyfile" in n for n in z.namelist())
sha=hashlib.sha256(target.read_bytes()).hexdigest()
(root/"release/SHA256-v2.txt").write_text(sha+"  "+target.name+"\n")
print(json.dumps({"files":len(files)+1,"bytes":target.stat().st_size,"sha256":sha}))
