import json,hashlib,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
names=["app.py","integrations.py","workspace.py","schema.sql","README.md","WORKSPACE.md","INTEGRATIONS.md","DESIGN_CONTRACT.md","requirements.lock","openapi.json","deploy/run.sh","deploy/evac-checkcall.service","deploy/evac-voice.caddy","tools/backup.py","tools/collect_sources.py","tools/configure_phone.py","tools/verify_real_ai.py","tools/verify_deployment_v3.py","tools/package_v33.py","tools/package_v331.py","tools/package_v34.py","tools/package_v341.py","tools/package_v342.py","tools/package_v35.py","tools/package_v351.py","tools/package_v36.py","tools/package_v361.py","tools/package_v37.py","tools/package_v38.py","tools/package_v39.py","tools/package_v391.py","tools/package_v392.py","tests/test_person_retry.py","tests/browser_person_retry_v392.py","tests/browser_resident_panel_v391.py","static/landing/landing.html","static/landing/landing.css","static/landing/landing.js","tools/eval_intent_v361.py","assistant.py","tests/test_assistant.py","tests/browser_assistant_v36.py","data/dashboard.json","dashboard.py","static/dashboard.html","static/dashboard.css","static/dashboard.js","tests/test_dashboard.py","tests/browser_dashboard_v35.py","data/source_summary.json","static/index.html","static/reference.css","static/workspace.css","static/operations.js","static/workspace.js","static/mark.svg","tests/test_workflow.py","tests/test_integrations.py","tests/test_workspace.py","tests/browser_workspace.py","tests/browser_phone_states.py","tests/browser_training_workspace.py","tests/browser_workspace_navigation.py","tests/browser_supported_provider.py","evidence/release.json"]
names += ["provider_selection.py","data/provider-selection.json","tests/test_provider_selection.py","tests/browser_provider_selection.py","tests/browser_workspace_v32.py"]
names += ["resilience.py","tests/test_resilience_v40.py","tools/eval_intent_v40.py","tools/demo_v40.py","tools/package_v40.py","tools/package_v41.py","tools/package_v411.py","tools/sim_compare_v42.py","tools/sim_compare_v43.py","tools/sim_compare_v44.py","tools/mixed_v44.py","tools/package_v411b.py","tools/tune_intent_v41.py","tools/intent_holdout_v41.json","static/dashboard-h1-tabs.css"]
names += ["satellite.py","static/satellite.js","tests/test_satellite.py","tests/browser_satellite_v33.py","tools/verify_satellite_v33.py"]
files=[root/n for n in names]
files += [p for p in (root/"evidence").glob("v3-*") if p.suffix in (".json",".png",".xml",".txt") and "failure" not in p.name]
files += [root/"evidence/v2-real-ai.json"]
files += [p for p in (root/"evidence").glob("v4[0-4]-*") if p.suffix in (".json",".png",".md")]
files += [p for p in (root/"evidence").glob("v32-*") if p.suffix in (".json",".png",".xml")]
files += [p for p in (root/"evidence").glob("v3[3-9]*-*") if p.is_file() and p.suffix in (".json",".png",".xml")]
files=sorted(set(files))
for p in files:
 assert p.is_file(),p
 assert not any(x in p.parts for x in ("config","secrets","_tmp","cache","gk2a"))
manifest=[{"path":str(p.relative_to(root)),"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
(root/"release/MANIFEST-v411b.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
target=root/"release/evac-checkcall-v4.1.1-b.zip"
with zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED) as z:
 for p in files:z.write(p,"evac-checkcall/"+str(p.relative_to(root)))
 z.write(root/"release/MANIFEST-v411b.json","evac-checkcall/MANIFEST.json")
sensitive=[]
config_path=root/"config/integrations.json"
if config_path.exists():
 from cryptography.fernet import Fernet
 cfg=json.loads(config_path.read_text())
 if cfg.get("owner_cipher"):
  number=Fernet((root/"data/secrets/fernet.key").read_bytes()).decrypt(cfg["owner_cipher"].encode()).decode()
  national="0"+number[3:] if number.startswith("+82") else number
  sensitive += [number,national,national[:3]+"-"+national[3:7]+"-"+national[7:]]
 for key in ("account_sid","auth_token"):
  if cfg.get(key):sensitive.append(cfg[key])
for extra in ("firms_map_key","kma_apihub_key"):
 if (root/"data/secrets"/extra).exists():sensitive.append((root/"data/secrets"/extra).read_text().strip())
key_path=root/"data/secrets/live-access.key"
if key_path.exists():sensitive.append(key_path.read_text().strip())
with zipfile.ZipFile(target) as z:
 assert z.testzip() is None
 assert not any("sqlite3" in n or "/secrets/" in n or "/cache/" in n or "/gk2a/" in n or ".f32" in n or "firms_map_key" in n or "/config/" in n or "Caddyfile" in n for n in z.namelist())
 for info in z.infolist():
  if info.filename.endswith((".py",".js",".json",".md",".html",".txt",".xml",".css",".sql",".service",".caddy",".sh",".lock")):
   raw=z.read(info).decode("utf-8")
   assert not any(value and value in raw for value in sensitive),info.filename
sha=hashlib.sha256(target.read_bytes()).hexdigest()
(root/"release/SHA256-v392.txt").write_text(sha+"  "+target.name+"\n")
result={"files":len(files)+1,"bytes":target.stat().st_size,"sha256":sha,"secrets_config_database_excluded":True}
(root/"release/PACKAGE-v392.json").write_text(json.dumps(result,indent=2))
print(json.dumps(result))
