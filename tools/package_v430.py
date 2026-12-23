# -*- coding: utf-8 -*-
"""제출용 서비스 개발 결과물 ZIP — 2026-11-18 최신판(4.3.0 가구·집 전화·보호자 모의 알림·조력자 3겹·자동 인계·119·조력자 부족).
기준: tools/package_v411b.py 와 같은 제외 규칙(설정·비밀키·DB·캐시·위성 원본 제외, 비밀값 검사).
추가: v4.3 시연 준비·캡처 도구(tools/seed_v43_demo.py·capture_v43.py), 시험 전체, v43* 증거.
출력: release/evac-checkcall-v4.3.0.zip, release/MANIFEST-v430.json, release/PACKAGE-v430.json
"""
import json, hashlib, zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
top = ["app.py", "integrations.py", "workspace.py", "assistant.py", "dashboard.py", "resilience.py", "satellite.py",
       "provider_selection.py", "tryout.py", "schema.sql", "README.md", "WORKSPACE.md", "INTEGRATIONS.md",
       "DESIGN_CONTRACT.md", "requirements.lock", "openapi.json",
       "deploy/run.sh", "deploy/evac-checkcall.service", "deploy/evac-voice.caddy",
       "data/dashboard.json", "data/source_summary.json", "data/provider-selection.json", "evidence/release.json"]
files = [root / n for n in top]
files += [p for p in (root / "static").rglob("*") if p.is_file()]
files += [p for p in (root / "tests").glob("*.py")]
files += [p for p in (root / "tools").glob("*") if p.is_file() and p.suffix in (".py", ".json")]
ev = root / "evidence"
files += [p for p in ev.glob("v3-*") if p.suffix in (".json", ".png", ".xml", ".txt") and "failure" not in p.name]
files += [ev / "v2-real-ai.json"]
files += [p for p in ev.glob("v4*") if p.is_file() and p.suffix in (".json", ".png", ".md", ".xml")]
files += [p for p in ev.glob("v3[2-9]*") if p.is_file() and p.suffix in (".json", ".png", ".xml")]
files = sorted(set(f for f in files if "__pycache__" not in f.parts))
for p in files:
    assert p.is_file(), p
    assert not any(x in p.parts for x in ("config", "secrets", "_tmp", "cache", "gk2a", ".venv")), p

manifest = [{"path": str(p.relative_to(root)), "bytes": p.stat().st_size,
             "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
man = root / "release/MANIFEST-v430.json"
man.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
target = root / "release/evac-checkcall-v4.3.0.zip"
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
    for p in files:
        z.write(p, "evac-checkcall/" + str(p.relative_to(root)))
    z.write(man, "evac-checkcall/MANIFEST.json")

sensitive = []
cfg_path = root / "config/integrations.json"
if cfg_path.exists():
    from cryptography.fernet import Fernet
    cfg = json.loads(cfg_path.read_text())
    if cfg.get("owner_cipher"):
        number = Fernet((root / "data/secrets/fernet.key").read_bytes()).decrypt(cfg["owner_cipher"].encode()).decode()
        national = "0" + number[3:] if number.startswith("+82") else number
        sensitive += [number, national, national[:3] + "-" + national[3:7] + "-" + national[7:]]
    for key in ("account_sid", "auth_token"):
        if cfg.get(key):
            sensitive.append(cfg[key])
for extra in ("firms_map_key", "kma_apihub_key", "live-access.key"):
    f = root / "data/secrets" / extra
    if f.exists():
        sensitive.append(f.read_text().strip())
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None
    bad = ("sqlite3", "/secrets/", "/cache/", "/gk2a/", ".f32", "firms_map_key", "/config/", "Caddyfile")
    assert not any(b in n for n in z.namelist() for b in bad)
    for info in z.infolist():
        if info.filename.endswith((".py", ".js", ".json", ".md", ".html", ".txt", ".xml", ".css", ".sql",
                                   ".service", ".caddy", ".sh", ".lock")):
            raw = z.read(info).decode("utf-8", "replace")
            assert not any(v and v in raw for v in sensitive), info.filename
sha = hashlib.sha256(target.read_bytes()).hexdigest()
(root / "release/SHA256-v430.txt").write_text(sha + "  " + target.name + "\n")
result = {"files": len(files) + 1, "bytes": target.stat().st_size, "sha256": sha,
          "secrets_config_database_excluded": True}
(root / "release/PACKAGE-v430.json").write_text(json.dumps(result, indent=2))
print(json.dumps(result))
