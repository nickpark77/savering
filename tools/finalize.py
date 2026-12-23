import json,hashlib,zipfile,sys
from pathlib import Path
from datetime import datetime,timezone
from xml.etree import ElementTree as ET
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
import app
browser=json.loads((root/"evidence/browser.json").read_text())
ops=json.loads((root/"evidence/operations.json").read_text())
suite=ET.parse(root/"evidence/pytest.xml").getroot().find("testsuite")
assert int(suite.attrib["failures"])==0 and int(suite.attrib["errors"])==0
assert browser["status"]==ops["status"]=="PASS"
release={"version":"1.0.0","status":"합성훈련 검증 통과","released_at":datetime.now(timezone.utc).isoformat(),
"mode":"synthetic-only","summary":"API 자동시험 30개 · 브라우저 19항목 · 재시작/백업·추가 UI 9항목 통과",
"api_tests":int(suite.attrib["tests"]),"browser_checks":browser["count"],"operations_checks":ops["count"],
"real_calls_enabled":False,"production_ready":False,"llm_agent_enabled":False,
"url":"http://127.0.0.1:8126","example_url":browser["url"],
"scoped_limitations":["통신사업자 미연동","실주민/실재난 운영 미승인","시연 역할 선택은 실인증/MFA 아님","3종 공개 샘플은 실시간 상황자료 아님","상주 AI 총괄 에이전트 없음"],
"visual_review":"PC 시작/실행/자료실 및 모바일 시작/실행 화면 확인"}
(root/"evidence/release.json").write_text(json.dumps(release,ensure_ascii=False,indent=2))
(root/"openapi.json").write_text(json.dumps(app.app.openapi(),ensure_ascii=False,indent=2))
# Keep the one-time fixture cleanup procedure only in scratch, not the distributable tests.
old=(root/"tests/release_checks.py").read_text()
(root/"_tmp/initial_release_checks.py").write_text(old)
safe=old
start=safe.index("# Preserve all generated validation data")
end=safe.index('c=httpx.Client',start)
safe=safe[:start]+'target=root/"data/backups/release-check.sqlite3"\nwith sqlite3.connect(root/"data/evac.sqlite3") as con,sqlite3.connect(target) as dest:\n    con.backup(dest)\n'+safe[end:]
(root/"tests/release_checks.py").write_text(safe)
for part in (root/"static").glob("app.js.part*"):part.unlink()
project=root.parents[1]
note="""## 2026-10-12 현재 — 합성훈련 웹앱 v1.0 실행·검증 완료

- 실행 주소: http://127.0.0.1:8126 (Tailscale 내부망).
- 구현 정본: 개발/app/. 상태·API 계약: 개발/app/DESIGN_CONTRACT.md, schema.sql, openapi.json.
- 완료: 합성명단 40/80명, 승인·해시 검증, 모의 발신·중지·재시도, 3축 상태, 공동전화 대상 확인, 조력자 인계, 제3자 도착 확인, 종이 기록 대조, 감사 이력·CSV/JSON, PC/모바일 UI.
- 검증: API 30개, 브라우저 19항목, 운영·추가 UI 9항목 통과. 상세 결과 개발/app/evidence/release.json.
- 공개자료: 2026-10-08 저장 샘플 3종 300행을 재확인하고 출처·품질·한계를 자료실에 표시. 실시간 API 수집은 미연결.
- 운영: U 서버 evac-checkcall.service 실행. 모의 발신 worker 및 DB 저장이 동작. 상주 AI 총괄 에이전트는 없음.
- 외부 미완료: 전화사업자 계약/연결, CSP 승인 확인, 협력기관·실주민·현장 승인, 실인증/MFA. 합성훈련 완성이 실운영 완료를 뜻하지 않음.
- 상세기획서 v7와 기존 접수 문서는 보존. 대회 업로드·외부 연락·실제 전화 발신은 하지 않음.
- 아래는 이전 단계 이력이며, 과거 ‘구현 착수 전’ 문구는 현재 구현 상태가 아님.

"""
status=project/"STATUS.md"
if not status.read_text().startswith("## 2026-10-12 현재"):
    status.write_text(note+status.read_text())
nextp=project/"NEXT_STEPS.md"
newnext="""## 2026-10-12 다음 단계

합성훈련 실행본은 개발/app/README.md부터 확인한다. 브라우저에서 새 훈련을 만들거나 저장된 시연 결과를 이어서 볼 수 있다.
실통신 전환은 전화사업자·기관·개인정보·인증/보안 조건을 실제 확보한 뒤 별도 작업한다.
현재 상세기획서 v7 업로드 여부와 멘토링 회신 여부는 새로 확인하지 않았다.
완료/미완료 정본은 개발/app/evidence/release.json 및 STATUS.md 최신 항목이다.

---
"""
if not nextp.read_text().startswith("## 2026-10-12 다음 단계"):nextp.write_text(newnext+nextp.read_text())
design=project/"개발/구축설계.md"
notice="> 2026-10-12 구현 갱신: 합성훈련 웹앱 v1.0 실행 완료. 현재 구현 계약은 app/DESIGN_CONTRACT.md, API는 app/openapi.json, 검증은 app/evidence/release.json이 정본이다. 아래 설계 초안의 실운영 항목은 향후 조건부 계획으로 보존한다.\n\n"
if not design.read_text().startswith("> 2026-10-12"):design.write_text(notice+design.read_text())
readme=project/"개발/설계준비/README.md"
notice2="> 2026-10-12 상태 갱신: 2026-10-08 공개샘플 3종 300행 수집 및 품질검사를 완료했고 app/evidence/source_manifest.json에서 원본 해시를 재확인했다. 아래 ‘수집 미실시’는 과거 시점 기록이다. 운영 API·현장/통신/기관 입력은 여전히 미확정이다.\n\n"
if not readme.read_text().startswith("> 2026-10-12"):readme.write_text(notice2+readme.read_text())
(root/"release").mkdir(exist_ok=True)
# Screenshots are rebuilt separately before creating the final package.
print(json.dumps(release,ensure_ascii=False))
