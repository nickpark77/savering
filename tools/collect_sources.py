"""Recheck stored public samples; never fetch live or use as hazard decisions."""
import json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parents[1]
project=root.parents[1]
src=project/"근거/20261008_추가수집"
records=[]
for ident in ("882","1341","228"):
    path=src/(ident+"_공개샘플.json")
    rows=json.loads(path.read_text())
    assert isinstance(rows,list) and len(rows)==100
    records.append({"id":ident,"file":str(path.relative_to(project)),"rows":len(rows),"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"collected":"2026-10-08","usage":"schema_reference_only"})
(root/"evidence/source_manifest.json").write_text(json.dumps(records,ensure_ascii=False,indent=2))
print(json.dumps(records,ensure_ascii=False))
