import json,hashlib,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
files=[root/x for x in ["app.py","schema.sql","README.md","DESIGN_CONTRACT.md","requirements.lock","openapi.json"]]
for folder in ("static","deploy","tests"):
    files += [p for p in (root/folder).glob("*") if p.is_file() and ".part" not in p.name]
files += [root/"tools/backup.py",root/"tools/collect_sources.py",root/"data/source_summary.json"]
files += [p for p in (root/"evidence").glob("*") if p.suffix in (".png",".json",".xml",".txt") and "failure" not in p.name]
manifest=[{"path":str(p.relative_to(root)),"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
(root/"release/MANIFEST.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
target=root/"release/evac-checkcall-v1.0.zip"
with zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED) as z:
    for p in files:z.write(p,"evac-checkcall/"+str(p.relative_to(root)))
    z.write(root/"release/MANIFEST.json","evac-checkcall/MANIFEST.json")
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    assert not any("sqlite3" in n or ".venv" in n or "_tmp" in n for n in z.namelist())
sha=hashlib.sha256(target.read_bytes()).hexdigest()
(root/"release/SHA256.txt").write_text(sha+"  "+target.name+"\n")
print(json.dumps({"files":len(files)+1,"bytes":target.stat().st_size,"sha256":sha}))
