import json,sys,hashlib,xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime,timezone
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
import app
suite=ET.parse(root/'evidence/v3-all-tests.xml').getroot()
cases=suite.findall('.//testcase')
assert len(cases)==58 and not suite.findall('.//failure') and not suite.findall('.//error')
browser=json.loads((root/'evidence/v3-browser.json').read_text())
training=json.loads((root/'evidence/v3-training-browser.json').read_text())
nav=json.loads((root/'evidence/v3-additional-ui.json').read_text())
phone=json.loads((root/'evidence/v3-phone-ui-fixtures.json').read_text())
assert len(browser['checks'])==13 and training['count']==19 and len(nav['checks'])==4 and len(phone['checks'])==3
assert not browser['js_errors'] and not training['errors'] and not nav['js_errors'] and not phone['js_errors']
ref=Path('<WORKSPACE>/aitop100/05_app/static/genspark.css')
assert (root/'static/reference.css').read_bytes()==ref.read_bytes()
release={"version":"3.0.0","updated_at":datetime.now(timezone.utc).isoformat(),
"summary":"Genspark UI 4.1 기준 초기화면·요청·실제 AI 분석·전화 실행·결과 작업공간 통합. 서버 58개, 브라우저 36개, 전화 상태 화면 대역 3개 통과. 실제 통화 미검증.",
"mode":"unified_workspace_with_real_local_ai_and_credential_gated_phone","production_ready":False,
"ui_reference":"사용자 확정 aitop100 Genspark UI 4.1","reference_css_sha256":hashlib.sha256(ref.read_bytes()).hexdigest(),
"ui_verified":True,"llm_agent_enabled":True,"llm_model":"qwen3:4b","supervisor_enabled":True,
"real_phone_calls_verified":False,"phone_status":"WAITING_ACCOUNT_AND_CALLER_NUMBER",
"test_recipient_registered":True,"test_recipient_mask":"010-****-7298","https_callback_verified":True,
"tests":{"workflow":30,"integration":19,"workspace":9,"browser_workspace":13,"browser_training":19,"browser_navigation":4,"phone_ui_fixtures":3},
"actual_ai_case_id":browser["case_id"],"synthetic_training_case_id":training["campaign_id"],
"limits":{"test_calls_per_day":2,"seconds_per_call":90,"supervisor_inferences_per_day":24,"request_and_attachment_utf8_bytes":5000},
"blocking_conditions":["Twilio 계정·발신번호 미등록","사업자 사전검사 및 본인 번호 실제 수신·응답 검증"],
"evidence":["v3-all-tests.xml","v3-browser.json","v3-training-browser.json","v3-additional-ui.json","v3-phone-ui-fixtures.json"]}
(root/'evidence/release.json').write_text(json.dumps(release,ensure_ascii=False,indent=2))
(root/'evidence/v3-release.json').write_text(json.dumps(release,ensure_ascii=False,indent=2))
(root/'openapi.json').write_text(json.dumps(app.app.openapi(),ensure_ascii=False,indent=2))
project=root.parents[1]
note="""## 2026-10-12 현재 — v3.0 Genspark 기준 통합 작업공간

- 실행: http://127.0.0.1:8126/ . 기존 별도 live.html은 초기화면으로 이동.
- 사용자 확정 aitop100 Genspark UI 4.1 적용. 중앙 요청·첨부·실행, 왼쪽 이력/가운데 요청·진행/오른쪽 넓은 결과.
- 요청·첨부 전체와 실제 AI 분석, 해당 작업의 전화 요청·결과를 같은 작업 ID에 저장. 결과 다운로드·새 자료 재실행·모바일 진행/결과 전환.
- 전화 계정 설정은 현재 작업을 유지하는 모달. 실제 전화 조건 미충족 시 발신 비활성.
- 서버 검사 58개, 실제 브라우저 검사 36개, 전화 상태 화면 대역 검사 3개 통과. 화면 캡처를 직접 검토.
- 합성 훈련 승인·모의 발신·중지·배정·역할·현장 도착·종이 기록·다운로드 흐름 유지. 상태 갱신 및 자료실 복귀 오류 수정.
- 실제 qwen3:4b 분석 결과 확인. 총괄 관리 루프 동작. 전화 계정·발신번호는 여전히 미등록, 실제 통화 0건.
- 정본: 개발/app/WORKSPACE.md, README.md, INTEGRATIONS.md, evidence/release.json.
- 배포본: 개발/app/release/evac-checkcall-v3.0.zip. 계정·비밀키·DB 제외.
- 아래는 과거 단계 이력. 최신 상태는 이 항목 및 현재 release.json을 따른다.

"""
p=project/'STATUS.md';p.write_text(note+p.read_text())
p=project/'NEXT_STEPS.md';p.write_text("""## 2026-10-12 v3 화면 개편·검수 완료

초기화면부터 AI 분석·전화 실행·결과까지 Genspark 기준 통합 작업공간을 완료했다. 같은 레퍼런스를 다시 선정하거나 승인받지 않는다.
사용자의 본인 시험 수신 동의와 암호화 번호는 유지한다. API 비밀키를 채팅으로 받지 않는다.
남은 외부 조건은 기존처럼 전화 계정·발신번호·사업자 인증/사전검사 및 실제 수신 검증이다. 현재 실제 통화 0건이다.
전화 조건이 갖춰지면 같은 작업공간에서 실행한다. 상세 조건은 개발/app/INTEGRATIONS.md.
기관 운영·실주민 자료·실시간 데이터·대회 업로드는 이번 UI 완성과 구분한다.

---
"""+p.read_text())
print(json.dumps({"version":release["version"],"backend":len(cases),"browser":36,"phone_fixture":3}))
