from pathlib import Path
import sys,json,os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,integrations
root=Path(".")
p=root/"README.md";old=p.read_text()
if not old.startswith("# v2.0"):p.write_text("# v2.0 현재 상태\n실제 로컬 AI와 총괄 관리 에이전트가 연결되었습니다. 전화 API 구현은 완료했으나 계정·발신번호 준비 전으로 실제 통화는 미검증입니다. 설정과 검증 결과는 INTEGRATIONS.md를 먼저 읽으세요.\n\n---\n아래는 v1 합성훈련 설명입니다.\n\n"+old)
p=root/"tests/browser_integrations.py";s=p.read_text().replace("import json","import json,re")
start=s.index(' assert not page.evaluate(');end=s.index('\n',start)
s=s[:start]+' assert not re.search(r"010[- ]?\\d{4}[- ]?\\d{4}",page.locator("body").inner_text())'+s[end:]
s=s.replace('viewport={"width":1512,"height":1080}','viewport={"width":1512,"height":1080},timezone_id="Asia/Seoul"')
p.write_text(s)
p=root/"app.py";s=p.read_text().replace('evac-checkcall-v1.0.zip','evac-checkcall-v2.0.zip');p.write_text(s)
(root/"openapi.json").write_text(json.dumps(app.app.openapi(),ensure_ascii=False,indent=2))
release={"version":"2.0.0","updated_at":integrations.stamp(),"mode":"synthetic_campaigns_with_real_local_ai_and_credential_gated_phone","production_ready":False,"llm_agent_enabled":True,"llm_model":"qwen3:4b","supervisor_enabled":True,"real_phone_calls_verified":False,"phone_status":"WAITING_ACCOUNT_AND_CALLER_NUMBER","test_recipient_registered":True,"test_recipient_mask":"010-****-7298","https_callback_verified":True,"tests":{"workflow":30,"integration":19,"browser":8,"real_ai_speech":2},"limits":{"test_calls_per_day":2,"seconds_per_call":90,"supervisor_inferences_per_day":24},"blocking_conditions":["Twilio 계정 가입·본인 인증","발신번호 확보·시험 수신번호 인증·KR 발신 권한","계정 실제 사전검사","본인 번호로 실제 통화 수신·응답 검증"],"evidence":["v2-workflow.xml","v2-integrations.xml","v2-browser.json","v2-real-ai.json"]}
(root/"evidence/release.json").write_text(json.dumps(release,ensure_ascii=False,indent=2))
for name in ("Caddyfile.before-v2","Caddyfile.v2"):
 p=root/"deploy"/name
 if p.exists():os.chmod(p,0o600)
