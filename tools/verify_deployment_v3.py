import json,sys,hashlib,sqlite3,time
from pathlib import Path
from datetime import datetime,timezone
import httpx
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
import app
case=json.loads((root/'evidence/v3-case.json').read_text())['id']
base="http://127.0.0.1:8126"
with httpx.Client(base_url=base,timeout=20,trust_env=False) as h:
 health=h.get('/api/health');health.raise_for_status();health=health.json()
 assert health['version']=='3.2.0' and health['ai_supervisor']['running'] and health['worker']['error'] is None
 assert h.get('/static/live.html',follow_redirects=False).status_code in (302,307)
 assert 'workspace.js' in h.get('/').text
 assert h.get('/api/live/calls').status_code==401
 login=h.post('/api/demo-login',headers={'X-Demo-Login':'synthetic'},json={'role':'operator'});login.raise_for_status()
 d=h.get('/api/workspaces/'+case);d.raise_for_status();d=d.json()
 assert d['analysis'][0]['status']=='COMPLETE' and d['task']['attachments'][0]['name']=='시험메모.txt'
 assert d['calls_locked'] and d['calls']==[]
 state=h.get('/api/integrations').json()
 assert state['phone_state']=='WAITING_SUPPORTED_PROVIDER' and state['agent']['running']
 assert h.get('https://sailab.ai.kr/evac-voice/health').status_code==200
 assert h.post('https://sailab.ai.kr/evac-voice/untrusted/token/input',data={'Digits':'1'}).status_code==403
with sqlite3.connect(root/'data/evac.sqlite3') as db:
 assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 calls=db.execute('SELECT COUNT(*) FROM live_calls').fetchone()[0];assert calls==0
 record={'updated_at':datetime.now(timezone.utc).isoformat(),'version':health['version'],'restart_preserves_request_attachment_ai':True,'service_running':True,'supervisor_running':True,'worker_error':health['worker']['error'],'supervisor_error':state['agent']['last_error'],'phone_state':state['phone_state'],'real_calls':calls,'private_calls_require_auth':True,'https_callback_reachable':True,'unsigned_callback_rejected':True,'database_integrity':'ok','actual_ai':{k:d['analysis'][0].get(k) for k in ('id','status','model','duration','tokens')},'reference_css_sha256':hashlib.sha256((root/'static/reference.css').read_bytes()).hexdigest()}
 assert record['supervisor_error'] is None,record
(root/'evidence/v32-live-verification.json').write_text(json.dumps(record,ensure_ascii=False,indent=2))
print(json.dumps(record,ensure_ascii=False))
