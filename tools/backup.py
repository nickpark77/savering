import sqlite3
from pathlib import Path
from datetime import datetime
root=Path(__file__).resolve().parents[1]
out=root/"data/backups";out.mkdir(exist_ok=True)
target=out/("evac-"+datetime.now().strftime("%Y%m%d-%H%M%S")+".sqlite3")
with sqlite3.connect(root/"data/evac.sqlite3") as source,sqlite3.connect(target) as dest:
    source.backup(dest)
    assert dest.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
target.chmod(0o600)
print(target)
