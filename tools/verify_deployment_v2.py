import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import httpx,app
r=Path(".")
p=r/"INTEGRATIONS.md";p.write_text(p.read_text().replace("연동 검사 17개","연동 검사 19개"))
p=r/"evidence/release.json";d=json.loads(p.read_text());d["tests"]["integration"]=19;p.write_text(json.dumps(d,ensure_ascii=False,indent=2))
p=r/"tools/finalize_v2.py";p.write_text(p.read_text().replace('"integration":17','"integration":19'))
p=r/"openapi.json";p.write_text(json.dumps(app.app.openapi(),ensure_ascii=False,indent=2))
base="http://127.0.0.1:8126"
with httpx.Client(timeout=15,trust_env=False) as h:
 health=h.get(base+"/api/health");assert health.status_code==200
 assert health.json()["ai_supervisor"]["running"] is True
 assert health.json()["real_calls"] is False
 assert h.get("https://sailab.ai.kr/evac-voice/health").json()["service"]=="evac-voice-v2"
 assert h.post("https://sailab.ai.kr/evac-voice/untrusted/token/input",data={"Digits":"1"}).status_code==403
 assert h.get("https://sailab.ai.kr/").status_code==200
 assert h.get(base+"/api/live/calls").status_code==401
 login=h.post(base+"/api/demo-login",json={"role":"operator"},headers={"X-Demo-Login":"synthetic"});assert login.status_code==200
 state=h.get(base+"/api/integrations").json();assert state["phone_state"]=="WAITING_CONFIGURATION"
 assert state["agent"]["running"] and not state["agent"]["last_error"]
 jobs=h.get(base+"/api/agent/jobs").json();assert any(j["status"]=="COMPLETE" for j in jobs)
with app.db() as db:
 calls=db.execute("SELECT COUNT(*) FROM live_calls").fetchone()[0]
 assert calls==0
 evidence={"service_running":True,"supervisor_running":True,"https_callback_reachable":True,"unsigned_callback_rejected":True,"existing_homepage_http200":True,"private_real_call_api":True,"real_calls":calls,"phone_state":state["phone_state"],"missing":state["missing"],"completed_ai_jobs":sum(j["status"]=="COMPLETE" for j in jobs)}
(r/"evidence/v2-deployment.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2))
project=r.resolve().parents[1]
note="""## 2026-10-12 현재 — v2.0 실제 AI·본인 번호 전화 연동

- 실행 화면: http://127.0.0.1:8126/static/live.html (Tailscale).
- 실제 로컬 qwen3:4b 총괄 관리 분석 완료. 모델 응답·시간·토큰을 DB 저장. 관리 루프 및 자동 분석 가동.
- 한국어 도움 요청/대피 시작 의도 분류를 실제 모델로 확인. 전화 API·TwiML·STT 응답 연결·버튼 재확인·취소·서명 검증 구현.
- 사용자 동의 본인 번호는 암호화 저장, 화면에는 끝 4자리만 표시. 별도 실통화 관리 인증.
- 공개 HTTPS 콜백 경로 응답 확인. 관리 화면은 Tailscale에 유지.
- 검증: 업무 흐름 30개, 연동 19개, 새 화면 8개, 실제 모델 한국어 분류 2개 통과. 사업자 API 검사는 테스트 대역이며 실제 통화 검증과 구분.
- 실제 전화 서비스 계정 없음(사용자 확인), API 자격증명·발신번호 미등록. 실제 발신 0건. 실통화 완료로 보고하지 않음.
- 다음 외부 조건: Twilio 가입·본인 인증/발신번호·수신번호 인증/KR 권한 → tools/configure_phone.py → 사전 검사 → 동의 번호 실제 통화.
- 설정 안내: 개발/app/INTEGRATIONS.md. 배포 실행본: 개발/app/release/evac-checkcall-v2.0.zip. 개인정보·비밀키·DB 제외.
- 실제 주민 명단·기관 승인·실시간 공공 데이터 연결·재난 현장 운영은 아직 미완료.
- 아래는 이전 단계 이력이며 최신 상태는 이 항목과 개발/app/evidence/release.json을 따른다.

"""
p=project/"STATUS.md";p.write_text(note+p.read_text())
p=project/"NEXT_STEPS.md";p.write_text("""## 2026-10-12 현재 다음 단계 — 실통화 계정 연결

실제 AI와 총괄 관리 에이전트는 실행 중이다. 개발/app/INTEGRATIONS.md부터 확인한다.
사용자는 본인 번호 시험 수신에 동의했다. 수신번호 재요청·재동의 요청은 필요 없다.
실제 전화 계정은 없다고 답했다. 가입·본인 인증과 발신번호 확보는 사용자 계정에서 완료해야 한다.
설정 후 사전 검사, 동의 번호로 실제 발신, 음성 안내·음성 인식·버튼 응답·종료·기록까지 검증하고 evidence/release.json의 상태를 갱신한다.
API 비밀키는 채팅으로 받지 않는다. 서버 tools/configure_phone.py 입력 또는 서버 비공개 설정을 사용한다.
UNKNOWN 통화는 공급자 콘솔을 확인하기 전 자동 재발신 금지. 현재 실제 발신 기록 0건.
기관 재난 운영과 대회 업로드는 별도의 미완료 항목이다.

---
"""+p.read_text())
print(json.dumps(evidence,ensure_ascii=False))
