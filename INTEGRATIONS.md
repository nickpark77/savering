> 2026-11-20 현재 기준: 서비스 운영·관리와 음성 처리는 팀 서버(U). 대회 CSP NHN Cloud(신청 완료 · 승인 여부는 확인 전)는 장애 대비 백업 서버로만 쓴다(2026-11-21 대표 확정). 조력자 표기는 1차·2차·3차. 아래 이전 버전 기록의 NCP·Naver·「겹」·「승인 대기」 문구는 당시 기록입니다.

# 세이브링 v4.3.0 — 가구 · 집 전화 · 보호자 알림(모의) · 조력자 1차·2차·3차 · 자동 인계 · 119 이관 · 조력자 부족

- 2026-11-18. 실제 발신 꺼짐·합성 자료만. 안전 원칙 그대로(AI는 상태를 바꾸지 않음 · 도착은 현장 확인자 근거로만 · 승인 없는 발신 없음). AI 의도 분류 지시문(INTENT_SYS)·모델·평가 파일은 바꾸지 않았다.
- **가구**: 새 표 households(id·campaign_id·label·area·home_phone·guardian_id), participants에 household_id·has_mobile·guardian_id·rescue_119·rescue_119_at·esc_stage·esc_since 열 추가(ALTER TABLE ADD COLUMN, 기존 표 재생성 없음). 합성 40명 → 30가구(1인 22·2인 6·3인 2), 80명 → 60가구, 1~4반. 다인 가구는 집 전화 공유(shared=1), 첫 식구(어르신)는 휴대폰 없음. 4반 = 고령 마을(어르신 보행 지원).
- **전화(모의)**: 집 전화가 있는 가구는 가구당 한 통(휴대폰 없는 첫 식구의 발신 작업 = 집 전화). 받지 않거나 실패하면 휴대폰이 있는 식구에게 한 명씩(같은 회차까지만). 상한 집 전화 2회·휴대폰 각 2회(jobs의 기존 CHECK 그대로). 집 전화 문안 「이 집에 계신 분이 모두 대피를 시작하셨으면 1번, 한 분이라도 도움이 필요하시면 2번을 눌러 주세요.」 1번 → 식구 모두 DEPARTED(도착 아님), 2번 → 식구 모두 support REQUESTED(누가 필요한지 조력자·담당자 확인 전까지, 화면 「집 전화 2번 · 누가 도움이 필요한지 확인 필요」).
- **일부 대피 말 응답**(「남편은 나갔는데 나는 못 나가요」): tryout.PARTIAL 규칙. AI 또는 키워드 규칙이 HELP면 가구 HELP, 아니면 UNCLEAR — 어느 쪽이든 담당자 확인 필요. 말만으로 상태는 바뀌지 않는다.
- **보호자 알림(모의)**: 새 표 guardian_alerts. 도움 요청(HELP)·모든 시도 뒤 연락 안 됨(UNREACHED) 때 기록 + 감사 GUARDIAN_MOCK 「보호자 알림(모의) … 실제 발송 없음」. 패널·타임라인 표시.
- **조력자 1차·2차·3차**: helpers에 tier·can_visit·area. 1차 마을 이웃·이장(자기 반만, 일부 고령은 옆집 확인만 can_visit=0), 2차 읍면 자율방재단 등(모든 반, h13 방문 · h14·h15 생활지원사 전화 확인), 3차 읍면 담당자(h16·h17). 방문 배정은 can_visit=1만, 1차은 같은 반만.
- **자동 인계(규칙)**: 도움 요청이 escalation_minutes(기본 10, data/dashboard.json 또는 EVAC_ESCALATION_MIN) 안에 ACCEPTED 안 되면 1·2차 → 다른 2차 → 읍면 담당자 → 119 이관. 단계마다 감사 ESCALATED/RESCUE_119 「자동 인계(규칙)」. 실제 시각 기준 자동 실행은 실제 운영(LIVE) 캠페인만 — 합성 훈련은 시연 화면이 저절로 바뀌지 않도록 운영 담당자 조치 **「모의 시간 10분 경과」**(POST /api/campaigns/{cid}/simulate-time, 선택 participant_id)로 시계를 움직인다(EVAC_ESCALATION_REALTIME=1이면 훈련도 실제 시각).
  - 시연 방법: 상황판 오른쪽 위 「모의 시간 10분 경과」를 누를 때마다 한 단계씩(1번째 2차 → 2번째 읍면 담당자 → 3번째 119 이관). 위쪽 빨간 배너·주민 패널·타임라인에서 확인.
- **119 구조 이관**: 패널 「119 이관(모의)」(운영 담당자·현장 확인자, kind=rescue_119) + 자동 인계 마지막 단계. rescue_119·rescue_119_at 열, 감사 RESCUE_119, 목록·패널·위쪽 배너 표시. 실제 신고 없음.
- **조력자 부족**: resilience.coverage — 반별 직접 방문 필요(보행 지원 또는 진행 중 도움 요청, 사람 수) vs 방문 가능 용량(이미 배정 + 1차 남은 자리 + 2차 남은 자리를 부족 큰 반부터 한 번만). 부족>0이면 「조력자 부족 N명 (○반)」 배너(평시 점검에서도). 진행 중 도움 요청 > 방문 가능이면 「마을회관 집결 · 차량 N대 필요(차량 1대 vehicle_capacity=10명 기준)」 — 표시만.
- **발신 순서**: 조력자 부족 반(방문 조력자가 모자란 고령 마을)의 가구를 맨 앞, 감사 CALL_ORDER.
- **통신 두절 추정**: 사람이 아니라 전화 연결(작업 1건) 단위. 기준 4건·60% 그대로.
- **/try 집 전화로 받기(3인 가구)**: /try?mode=home (쿠키 evac_try_home, 체험 3인 가구 10곳). 개인 체험 /try 그대로.
- **공개 출력 모델명 제거**: /api/health ai_supervisor.model, 연동 상태·AI 도우미 응답의 model → 「로컬 AI」. 내부 설정·호출은 그대로.
- 화면: 상황판·함께 보기 집 격자(승인 샘플과 같음 — 집 아래 8px 원, 4개 초과 +n, 범례, 숫자 칸 사람·가구), 가구 패널(식구 급한 순·식구별 상세), 목록 가구 칸, 지도 탭 반별 가구. 종이 확인표·CSV에 가구 칸.
- 시험: 서버 180/180(신규 tests/test_households_v43.py 17건), 브라우저 tests/browser_v43.py 9항목·browser_v42.py 8항목(사본 서버). 시연 준비 도구 tools/seed_v43_demo.py(API만 사용).

# 세이브링 v4.2.0 — 함께 보기(/watch) · 주민이 되어 보기(/try) · 상황판 QR · 주민 상세 고도화

- 2026-11-18. 실제 발신 꺼짐 유지, 합성 자료만. 기존 규칙(응답 ≠ 도착, 도착은 현장 확인자 근거로만, AI 분류만으로 상태 변경 없음, 1인 총 2회, 통신 두절 의심, 도움 요청 최우선) 그대로.
- **함께 보기 /watch**(로그인 없음·noindex·보기 전용): 시연 기본 캠페인과 「주민 체험 · 심사위원」 탭, 숫자·집 격자/목록·주민 상세(읽기 전용), 약 2.5초 자동 갱신. 상단 고정 「합성 훈련 자료 · 실제 주민 아님」. 읽기 전용 API GET /api/watch, /api/watch/{cid}, /api/watch/{cid}/people/{pid} — 두 캠페인만 열리고 연락 식별자·조치 권한·조력자 목록은 내보내지 않음.
- **주민이 되어 보기 /try**(휴대폰): 체험 전용 합성 캠페인(슬롯 30, 「체험 주민 07」식, 쿠키 배정). 모의 수신 「세이브링 · ○○군 재난안전」 → 받기 → 브라우저 음성 읽기(미지원 시 글자) → 1·2 버튼, 문장 고르기 8개, 직접 입력(60자 이하, 6자리 이상 숫자·전화번호 형태 거부, IP별 분당 제한). 숫자 버튼·받지 않기는 기존 모의 응답 경로(call_result) 그대로. 말 응답은 기존 의도 분류기(assistant.INTENT_SYS, 12초 초과·오류 시 키워드 규칙)로 분류만 하고 상태는 바꾸지 않으며, 실제 통화 경로와 같은 확인 문구로 숫자 버튼을 다시 받는다. 받지 않기 → 미응답, 2회차는 담당자 재확인 전화 시연(RETRY_QUEUED), 2회 후 현장 확인. API: POST /api/try/session·respond·speech·restart, GET /api/try/me, POST /api/try/reset(운영 담당자·CSRF). 매일(한국 시각) 자동 초기화, 15분 움직임 없는 슬롯은 새 체험자에게 정리 후 재배정. 체험 캠페인은 모의 worker가 「차수 완료」로 바꾸지 않음.
- **상황판**: 항상 3초 폴링(체험 응답 즉시 반영). 1024px 이상에서만 오른쪽 아래 「📱 휴대폰으로 함께 보기」 → QR 2개(/watch, /try, 서버 segno SVG GET /api/qr/{watch|try}.svg), Esc·× 닫기. 체험 캠페인에서 「체험 초기화」 버튼.
- **주민 상세**: 현재 상태 경과 시간, **도착 지연 경고**(대피 시작 1번 응답 뒤 도착 확인 없이 기준 시간 경과 — EVAC_ARRIVAL_DELAY_MIN > data/dashboard.json arrival_delay_minutes > 30분; 서버 우선순위 DELAYED·tiles.delayed로 '조치 필요'에 다시 올림, 표시·정렬만), AI 판단 근거(응답 원문·분류·판단 주체 AI/규칙·담당자 확인 필요·우선순위 이유 — 확인 우선순위 추천의 규칙 요인 재사용, 없는 값은 '기록 없음'), 발신·응답·조치 타임라인, 명단 속성(지원 필요·공동 연락처·반). 말 응답 후 숫자 확인 전 주민은 「말 응답 · 담당자 확인 필요」(REVIEW)로 조치 필요에 표시. 새 읽기 전용 API GET /api/dashboard/{cid}/people/{pid}.
- 새 파일: tryout.py, static/watch.{html,js,css}, static/try.{html,js,css}, tests/test_try_watch_v42.py(12), tests/browser_v42.py. 바뀐 파일: app.py(4.2.0·worker 체험 제외·설치), dashboard.py, static/dashboard.{js,css,html}, requirements.lock(segno 1.6.6).
- 검증: evidence/v42-tests.xml(서버 163 = 151 + 12, 모두 통과), evidence/v42-browser.json(사본 서버 8127·DB 사본, 8개 확인 — 실제 로컬 AI 분류 포함, 체험 응답이 새로 고침 없이 1.5초 안에 상황판 반영), evidence/v42-*.png(dashboard-qr·dashboard-try·panel-delay·panel-speech·try-ready·try-ring·try-heard·try-done·watch-demo·watch-mobile·watch-detail).
- 운영: evac-checkcall.service 재시작, 8126 = 4.2.0. U의 Caddy 경로(saver.jinusinter.com → 8126)로 /watch·/try·/dashboard 200, /try 응답 1회(로컬 AI가 도움 요청으로 분류 → 2번) → /watch 반영 → 체험 초기화까지 확인. 단 2026-11-18 현재 공개 DNS saver.jinusinter.com 은 <ALT_SERVER_IP>(다른 서버, v4.1.1)를 가리켜 공개 주소에서는 아직 v4.2.0이 보이지 않음 — 그 서버 배포는 이번 작업 범위 밖.

---

# 세이브링 v3.9.2 — 주민 단위 재확인 전화(모의)

- 2026-10-18 대표 요구(집을 누르면 연락하는 조치). POST /api/campaigns/{cid}/people/{pid}/retry — 캠페인 재확인(/retry)과 같은 규칙: 운영 담당자·CSRF, 유효한 발신 승인(24시간), 발신 차수 완료(COMPLETE) 상태에서만(중지·발신 중·승인 전 거부), 미응답·연결 실패·충돌 없음, 1인당 총 2회. 그 주민 1명만 모의 발신 작업을 넣고 캠페인을 RUNNING으로 돌려 모의 worker가 처리, 감사 기록 RETRY_QUEUED(주민·회차). 실제 발신 꺼짐 유지(live_calls 없음).
- 주민 상세 패널에 「재확인 전화(모의)」 버튼. 권한·한도·승인 만료·상태 때문에 못 쓰면 비활성 + 이유 표시. 운영 데이터의 가람마을 훈련은 승인 유효기간이 지나 현재 비활성(이유: 재승인 필요).
- 검증: evidence/v392-tests.xml(서버 141 = 138 + 주민 재확인 3), v392-regression/(사본 서버에서 재확인 실행 — 시도 1→2회, RETRY_QUEUED, 모의 처리 후 결과 반영; 집 격자·패널 7, 상황판 15), v392-prod-browser.json·v392-prod-panel.png(운영은 버튼 표시까지).

---

# 세이브링 v3.9.1 — 상황판 집 격자: 3묶음 구분 + 주민 상세

- 2026-10-18 대표 지시. 집 격자를 3묶음으로 구분: 「조치 필요」(도움 요청 빨강·숨쉬기 / 미응답·연결 실패 주황, 외곽선 + 느낌표 배지), 「대피 중」(대피 시작 응답 금색 창 / 그 밖의 응답 연금색 창), 「도착 확인」(흰 창 + 초록 외곽선 + 체크 배지). 범례는 묶음별 인원(합계 = 대상 수) + 세부 색. 집 한 채에 상태 하나 — 도착 확인이 대피 시작보다, 도움 요청이 전화 응답보다 우선이라 숫자 칸의 「대피 시작」과 금색 창 수가 다를 수 있음을 범례에 적었다.
- 집은 버튼(마우스·Enter·Space)이며 툴팁·aria-label(번호·묶음·세부 상태). 누르면 오른쪽 패널(390px 이하는 아래 시트)에 주민 상세: 번호·연락 식별자·권역, 연락·대피·지원 3축, 조력자, 통화 이력·처리 기록(GET /api/campaigns/{cid}/people/{pid}), 조치 버튼(조력자 배정·도착 확인 — 긴급 확인 카드와 같은 기존 API·권한 규칙, 비활성이면 이유 표시). Esc·× 로 닫기.
- 주민 단위 재확인 전화 API가 없어 「재확인 전화」 버튼은 두지 않았다(캠페인 단위 「미응답 재확인」으로 대신하지 않음). 「현장 확인 요청」도 기존 액션이 없어 두지 않았다. 실제 발신 꺼짐 유지.
- 검증: evidence/v391-tests.xml(서버 138), v391-regression/(집 격자·패널 7 — 사본 서버에서 패널로 조력자 배정 실행 확인, 상황판 15), v391-prod-browser.json·v391-prod-*.png(운영은 클릭·패널 열림까지, 상태 변화 없음).

---

# 세이브링 v3.9.0 — 상황판 디자인 H1 「밤의 상황판」

- 2026-10-18 대표 확정. /dashboard 의 시각 체계를 시안 H1(static/landing_preview/h1.*)로 교체: 어두운 네이비 바탕·흰 글자·금색 포인트, 첫 화면 랜딩과 같은 톤. 로고 「세이브링」 → / (첫 화면).
- 실제 데이터 연결: 숫자 5개(카운트업, 화면 읽기용 실제 값은 처음부터 그대로), 주민 집 격자는 주민별 실제 상태로 창 불빛을 켠다 — 도착 확인 흰색, 도움 요청(요청·배정·이동·재배정) 빨강 숨쉬기, 미응답·연결 실패 꺼짐(점선), 전화 응답+대피 시작 금색, 그 밖의 응답 연금색, 발신 전·대기 꺼짐. 상황 요약·위성 참고·「전화 응답 ≠ 도착」, 긴급 확인 카드(전화·대피·지원·조력자·도착 진행 단계 점).
- 기능 그대로: 역할 전환, 캠페인 선택, 현재/전체 기록, 새 훈련, 승인·모의 발신·미응답 재확인·전체 중지, 조력자 배정·도착 확인, AI 도우미, 지도·목록·연결 설정(같은 색·글꼴 체계로 스타일만 통일).
- 모션은 캠페인을 처음 열 때만(15초 자동 갱신 때 다시 재생하지 않음, 숫자가 바뀌면 그 차이만 카운트업). prefers-reduced-motion 이면 모두 즉시 표시. 390px 가로 스크롤 없음. CSP self(인라인 스타일·스크립트 없음).
- 검증: evidence/v39-tests.xml(서버 138), v39-regression/(상황판 15·AI 카드 8), v39-saver-browser.json·v39-dashboard-*.png·v39-tab-*.png·v39-ai-mobile.png.

---

# 세이브링 v3.8.0 — 첫 화면을 랜딩(시안 G)으로 교체

- 2026-10-18 대표 확정. 주소 / = 랜딩(static/landing/landing.html·css·js, 시안 G 원본 static/landing_preview/g.* 에서 복사), 「시작하기」 → /dashboard.
- 상황판은 /dashboard 로 이동(화면·기능 동일). 상황판 로고와 AI 도우미 작업공간 사이드바 로고는 /dashboard 로 간다.
- 그대로: /workspace, /static/live.html → /workspace 이동, 모든 API, 보안 헤더(CSP: 외부 스크립트·인라인 없음).
- 시안 비교용 static/landing_preview/ 는 그대로 둔다.
- 검증: evidence/v38-tests.xml(서버 138), v38-regression/(상황판 화면 15), v38-saver-browser.json·v38-landing-*.png·v38-dashboard-after-click-*.png(운영 주소에서 랜딩 → 시작하기 클릭 → 상황판 데이터 40명 로드).

---

# 세이브링 v3.7.0 — 정식 명칭 변경

- 2026-10-17 대표 승인: 정식 명칭 **세이브링(SaveRing)**, 부제 「AI 기반 산불 고령 주민 대피 확인 서비스」.
- 반영: 브라우저 탭 제목, 상황판 머리글(서비스명+부제, 640px 이하에서는 부제 숨김), 작업공간·AI와 전화 화면, 안내 대화상자, AI 총괄 프롬프트, 안내 문안 초안 인사, 전화 음성 안내("세이브링 산불 대피 확인 전화의 AI 연결 시험입니다."), OpenAPI 제목·설명, 문서.
- 유지(내부 식별자): evac-checkcall.service, 주소·API 경로, DB 이름·구조, 환경변수, 배포 파일 이름 evac-checkcall-v*.zip.
- 검증: evidence/v37-*.

---

# 세이브링 v3.6.1 — AI 도우미 품질 보완

- 응답 의도 분류: 정의(HELP/DEPARTED/UNCLEAR)와 사투리·구어 예시를 넣은 프롬프트. 키워드 규칙 교차 확인과 불일치 표시는 유지. 평가 세트 24문장(각 8, 프롬프트 예시와 다른 합성 문장, evidence/v361-intent-eval.json): 로컬 AI 22/24(91.7%), 키워드 규칙 16/24(66.7%). AI 오답 2건은 모두 규칙과 결과가 달라 「담당자 확인 필요」로 표시됨. 평균 1.05초.
- 안내 문안 초안: 모델이 칸(인사·훈련표시 / 상황 / 행동 1번 / 도움 2번 / 문자)을 채우고 서버가 조립한다. 대피 장소 이름·1번·2번 칸 검사, 한 문장 60자 이내, 조건 표현(-면) 겹침 금지, 확인되지 않은 상황 단정 금지, 문자로 번호 회신 요청 금지. 어기면 고정 문안(같은 검사를 통과하도록 다듬음).
- 우선순위 경과 시간: 「30분 이상·1시간 이상·3시간 이상·하루 이상 경과」로 표시하고 점수는 30분당 1, 최대 20 유지. AI 이유와 규칙 문장도 같은 표현을 쓴다.
- 검증: evidence/v361-tests.xml, v361-assistant-ui.json, v361-*.png, v361-regression/.

---

# 세이브링 v3.6.0 — 상황판 「AI 도우미」 카드

검토일: 2026-10-16. 화면 레퍼런스(BC Wildfire Service Dashboard)와 상황판 구조는 v3.5.1 그대로이며, 상황판 숫자 카드 아래에 「AI 도우미」 카드를 추가했다. 대화형 화면이 아니라 버튼으로 실행하는 보조 카드다. 메뉴 「AI 도우미」는 이 카드로 이동하고, 기존 Genspark 화면은 카드 안 링크 「AI 도우미 작업공간 ↗」(/workspace)로 연다.

## 기능 (모든 결과: 「AI 초안·추천 — 담당자 확인 필요」)
1. **안내 문안 초안** — 권역·대피 장소·보행 지원 대상 유무로 전화 안내문(250자)과 문자 대체 안내(90자) 초안. 검증: 대피 장소 이름·1번·2번·훈련(또는 시험) 표시 필수, 1번·2번 외 숫자·전화번호·링크·안전 단정 금지. 불통과·시간 초과면 고정 문안. 초안은 캠페인 안내문에 자동 반영되지 않으며 기존 수정→승인 절차를 그대로 거친다.
2. **AI 상황 브리핑** — DB 숫자로 만든 사실 문장(대상·응답·미응답·도착, 도움 요청 배정, 재확인 가능, 기록 경과 시간, 응답≠도착)을 AI가 급한 순서로 골라 3~5문장으로 만든다. 숫자가 들어간 문장은 사실 문장과 글자까지 같아야 하고, 그 밖의 문장에는 숫자를 쓸 수 없다. 금지 표현(대피 완료·안전 단정 등)이나 다른 숫자가 나오면 규칙 브리핑을 쓴다.
3. **확인 우선순위 추천** — 미응답·도움 요청(미배정) 주민을 규칙 점수로 정렬: 도움 요청 100 · 보행 지원 필요 40 · 연결 실패 반복 30(1회 15) · 공동전화 10 · 경과 시간 30분당 1(최대 20). 상위 10명에 AI가 요인만 근거로 한 줄 이유를 쓰고, 요인에 없는 숫자·배정/도착 단정은 규칙 문장으로 바꾼다. 자동 배정 없음.
4. **응답 의도 분류(시험용 입력)** — 음성 인식 결과라고 가정한 문장을 로컬 AI가 대피 시작/도움 필요/모름으로 분류하고 키워드 규칙 결과를 함께 보여 준다(다르면 「담당자 확인 필요」). 입력 문장은 저장하지 않는다(글자 수만 기록).

## 실행 방식
- 로컬 AI: 기존 설정의 qwen3:4b(127.0.0.1:11435, 로컬 주소만 허용, 사용자 작업 우선 상태면 대기). 요청 즉시 규칙 결과를 임시로 보여 주고, 1개씩 순서대로 AI를 실행해 2초 간격으로 갱신한다. 시간 제한 60초(EVAC_ASSIST_TIMEOUT), 하루 60회 상한.
- 기록: assistant_runs 표(종류·AI/규칙·모델·소요 초·검증 사유·시각). 캠페인·주민·발신·이벤트·AI 총괄 작업·통화 표에는 쓰지 않는다.
- 권한: 운영·승인·현장 담당자. 조력자는 사용하지 않는다.
- API: POST /api/assistant/{cid}/draft|briefing|priority|intent, GET /api/assistant/runs/{id}, GET /api/assistant/{cid}/latest.
- 관측 지연(실측, 4코어 CPU·2스레드): 브리핑 1.9~4.4초, 우선순위 4.5~7.0초, 문안 2.4~3.9초, 의도 0.7~3.0초(모델 시간). 화면에서는 순서 대기 포함 2.5~8.5초.

## 안전
- assistant.py는 승인·발신·작업처리 함수를 참조하지 않고, campaigns/participants/jobs/events/live_calls에 쓰는 SQL이 없다. 발신·작업처리 코드는 assistant를 참조하지 않는다(테스트로 강제).
- 상태 불변 검사: AI 도우미 4종을 실행해도 캠페인·명단·발신 작업·이벤트·기록 대조·AI 총괄 작업·통화 수와 캠페인 내용이 그대로이며 승인 전 발신은 409.

## 검증
evidence/v36-tests.xml(서버 135개), v36-assistant-ui.json(AI 카드 화면 8개, 실제 로컬 모델), v36-regression/(상황판 15·기존 화면 9종 로그), v36-assistant-latency.json, v36-*.png, v36-release.json.

---

# 세이브링 v3.5.1 — 산불 대피 상황판(기본 진입 화면)

검토일: 2026-10-16. 대표 정정: Genspark UI 4.1 규칙은 AI 에이전트를 만들 때만 적용한다. 세이브링은 재난 상황판이므로 첫 화면을 상황판으로 바꿨다. 화면 레퍼런스는 대표가 승인한 **BC Wildfire Service Dashboard 단독**(대시보드·지도·목록 보기)이며, 로고·문구는 가져오지 않고 구조와 시각 언어만 따랐다(캡처: /data/nickpark77/references/상황판_20261016/03*.png).

## 화면
- `/` 상황판(기본) · `/workspace` AI 도우미 작업공간(기존 Genspark 화면, 기능 그대로) · `/static/live.html`은 `/workspace`로 이동.
- 진한 남색 머리글(서비스명 「세이브링」, 시연 역할 선택) + 메뉴 「상황판 | 지도 | 목록 | AI 도우미 | 연결 설정」.
- 제목 줄: 「현재 캠페인 | 전체 기록」 알약 전환, 캠페인 선택, 새 훈련(합성 40명). 배지: 합성 훈련 · 실제 발신 꺼짐 · 캠페인 상태. 큰 버튼: 발신 승인 / 모의 발신 시작 / 미응답 재확인 / 전체 중지 — 기존 승인·역할·CSRF 검사를 그대로 쓰며 역할이 없으면 비활성.
- 상황판: 왼쪽 「상황 요약」 카드(n분 전 갱신, 승인 상태·도움 요청 배정·미응답 재확인·도착 문장, 위성 참고 한 줄 '참고용·발신 근거 아님'), 오른쪽 큰 숫자 카드(대상·응답(대피 시작)·미응답·도움 요청(빨강·경고 아이콘)·도착 확인, 누르면 목록이 그 상태로 걸러짐), 「응답 ≠ 도착」 안내, 「긴급 확인 대상」 카드(도움 요청·미응답 우선, 조력자 배정·도착 확인 바로 실행).
- 지도: 왼쪽 범례/목록 탭 + 오른쪽 위경도 격자. **주민·권역에는 좌표가 없어 위치를 그리지 않는다.** 위성 탐지(FIRMS·천리안2A)만 실제 좌표로 표시하고 시·도 중심점은 위치 참고 점으로만 둔다. 외부 지도 타일(Leaflet·OSM 등)은 쓰지 않았다(CSP 'self'·외부 망 의존·망분리 환경 고려).
- 목록: 정렬(aria-sort)·검색·상태 체크(색 점+글자), 연락·대피·지원 3축, 조력자, 최근 기록 시각, 조치 버튼.
- 연결 설정: 실제 발신 꺼짐, NHN 기반·회선 미정 계획과 ①~⑦ 조건(읽기 전용).
- 모바일 390px: 메뉴 가로 스크롤, 카드 세로 배치, 표는 항목명이 붙은 카드형.

- v3.5.1: 기본 캠페인은 EVAC_DEFAULT_CAMPAIGN → data/dashboard.json(default_campaign, 현재 가람마을 산불 대피 훈련 40명) → 참가자가 있는 최근 캠페인 순으로 정한다. 다른 조직의 캠페인 ID는 지정해도 쓰지 않는다.

## API(읽기 전용)
- `GET /api/dashboard` — 캠페인 목록(캠페인별 숫자), 조직 합계(전체 기록), 기본 캠페인, 실제 발신 false.
- `GET /api/dashboard/{cid}` — 상태 숫자(대상·응답·대피 시작·미응답·대기·도움 요청·배정 필요·도착·기록 대조), 우선순위 정렬 명단(도움 요청 → 기록 대조 → 미응답 → 공동 연락처 → 지원 중 → 대기 → 대피 시작 → 응답 → 도착), 권역 요약, 조력자, 역할별 가능 조치, 최근 AI 요약, 최근 갱신 시각.
- 상태 변경 경로는 추가하지 않았다. dashboard.py는 승인·발신·작업처리·위성 코드를 참조하지 않으며 DB에 쓰지 않는다(테스트로 강제).

## 레퍼런스와 다른 점
- 기본 지도 없음(위경도 격자) — BC는 Esri/OSM 기본 지도 위 화재 점·구역 경계.
- 숫자 카드 5개(대상 카드를 넓게) — BC는 2×2 네 개.
- 상태 배지와 승인·중지 버튼 줄을 제목 아래에 추가 — BC 공공 상황판에는 조작 버튼이 없다.
- 지도 화면에도 제목·배지·버튼이 있어 지도가 전체 화면을 쓰지 않는다. 검색·내 위치·기본 지도 전환은 없다.
- 하이라이트는 기사 카드 대신 확인이 급한 주민 카드.

## 검증
evidence/v35-tests.xml(서버 122개), v35-dashboard-ui.json(상황판 화면 14개, DB 사본을 쓰는 별도 서버에서 실행 — 운영 DB 작업 생성 없음), v35-regression/(기존 화면 검사 로그), v35-*.png, v35-compare-*.png(BC 캡처와 나란히), v35-release.json.

---

# 세이브링 v3.4.2 — 위성 레이어 첫 로딩 개선(백그라운드 warm-up)

검토일: 2026-10-16. 연동 계획은 아래 v3.4.1(NHN Cloud 기반·전화 회선 미정, 조건 ①~⑦은 상세기획서 표 11 문구)과 같다.

- 문제: 캐시가 비었거나 만료된 뒤 첫 요청이 FIRMS·천리안 산불탐지(FF)·산불위험도(FR)를 차례로 직접 받아 오래 걸렸다(냉시작 실측 14.68초, 이전 화면 검사에서 30초 초과 1회).
- 요청 경로: /api/satellite-hotspots는 만료된 자료만 병렬로 새로 받기 시작하고 **합계 최대 1.5초**(EVAC_SAT_REQUEST_WAIT)만 기다린 뒤 캐시를 바로 돌려준다. 한 번도 받은 적이 없으면 LOADING("불러오는 중", 0건, "자료 없음 ≠ 안전")으로 응답하고 갱신은 백그라운드에서 계속된다.
- 백그라운드 warm-up: 서비스 worker가 켜진 경우(EVAC_WORKER=1)에만 앱 시작 2초 뒤부터 45~75초 지터 주기로 확인해, TTL에 도달한 자료만 갱신한다. 간격: FIRMS 30분, FF 10분, FR 6시간 이상. 실패하면 5분 동안 재시도하지 않고 이전 자료를 STALE로 표시한다.
- 표시 기준: TTL+유예(FIRMS 15분, FF 5분, FR 1시간) 안이면 정상, 넘으면 STALE(REFRESH_PENDING). 갱신 실패 시 STALE(오류 코드).
- 안전: warm-up은 satellite 모듈 안에서만 동작하며 DB·승인·대상·발신 코드에 접근하지 않는다(기존 AST·기능 검사 유지, lifespan의 EVAC_WORKER 조건 안에서만 시작하는지 검사 추가).
- 실측(evidence/v342-firstload-timing.json, 캐시 비운 냉시작): 첫 요청 1.55초(FIRMS 즉시 완료·FF/FR LOADING) → 3.2초 뒤 3종 모두 채워짐 → 이후 0.01초. 변경 전 14.68초.
- 검증: evidence/v342-tests.xml(서버 111개), v342-satellite-ui.json(화면 8개).

---

# 세이브링 v3.4.1 — 연동 계획 갱신: NHN Cloud 기반 · 전화 회선 미정

검토일: 2026-10-16. 기준: 상세기획서 v13. 기계 판독 정본: data/provider-selection.json(revision 3.3, decision evac-provider-20261016, status NHN_BASED_LINE_PENDING). 아래 v3.2(2026-10-12 Naver 조건부 선정)는 **대체된 이력**이며 현재 결정이 아니다.

## 현재 계획
- 대회 CSP는 팀당 1계정. **NHN Cloud 신청(접수 179, 승인 대기)** 을 기반으로 앱·DB·발신 worker를 호스팅한다.
- 안내 음성: NHN Text to Speech. 응답 보조: NHN Speech to Text(버튼 응답이 기준). 문자 대체 경로: NHN Notification SMS(API v3.0) — 발신번호 등록·기관 승인 후, **미구현**.
- NHN 공식 문서에서 자동 아웃바운드 음성 발신 API는 확인하지 못했다. 그래서 **전화 회선만 전화 어댑터로 별도 연계**한다. 회선 1순위 기관 전화망(ARS·SIP), 2순위 통신사·음성발신 사업자. NHN 자동 발신 기능이 확인되면 같은 기준으로 우선 비교한다.
- 대안: Naver(CLOVA AiCall+WizCampaign)는 CSP 변경 승인 시, KT(공공기관 AICC 보이스봇)는 기관 제공 시에만 비교한다. CSP 자동 변경·중복 계정·개인 유료 가입·Twilio 자동 대체는 하지 않는다.
- 분석 AI: 현재 로컬 Ollama(qwen3:4b). 클라우드 분석 AI는 CSP 승인 상품 확인 후 결정하며 상세기획서 v13에 명시되지 않았다.

## 확정 순서(7조건)
①계정·NHN CSP 승인 ②NHN 상품 지원·한도 ③전화 회선 후보 ④기관 발신번호·회선·통화료·문자 발신번호 ⑤발신·중지·상태·응답 API 규격 ⑥녹취·음성 데이터 보관·삭제 ⑦본인 번호 시험 모드 실통화·재난 용도·성능.
1. 11월 중: ①~⑥ 확인으로 전화 회선 후보 결정.
2. 회선 후보로 동의된 본인 번호 **시험 모드** 실통화(회선 어댑터 구현·서명·중지·UNKNOWN 복구 검증 포함).
3. 12월 초: 시험 결과로 ⑦ 판정.
4. ⑦ 미충족 시 실제 발신을 열지 않는다.

## 구현 상태(사실대로)
runtime: phone_adapter_implemented=false, phone_connected=false, tts_connected=false, stt_connected=false, sms_adapter_implemented=false, cloud_ai_connected=false, csp_approved=false. 실제 통화 0건.
phone_provider 설정값을 어떤 이름(NHN·Naver 등)으로 바꿔도 서버는 WAITING_SUPPORTED_PROVIDER로 발신과 사전검사를 차단한다(테스트로 확인). 기존 Twilio 코드는 기술 검증용이며 자동 대체 경로가 아니다.
API: GET /api/integrations/selection(·/export)이 현재 계획·조건·확정 순서·이력(history)을 함께 제공한다. 총괄 AI 입력에도 같은 계획·확정 순서가 전달된다.

## 근거
NHN TTS https://docs.nhncloud.com/ko/AI%20Service/Text%20to%20Speech/ko/overview/ · NHN STT https://docs.nhncloud.com/ko/AI%20Service/Speech%20to%20Text/ko/overview/ · NHN SMS API v3.0 https://docs.nhncloud.com/ko/Notification/SMS/ko/api-guide/ · NHN Contact Center 개요 https://docs.nhncloud.com/ko/Contact%20Center/ko/online-contact-overview/ (확인 2026-10-16). 대회 규정 근거는 v3.2 절의 공식 근거와 같다.

## 검증
evidence/v341-tests.xml(서버 102개), v341-provider-ui.json(연동 계획 화면 6개), v341-satellite-ui.json(위성 화면 8개), browser_workspace_v32 13개(v341-regression 로그), v341-release.json.

---

# 세이브링 v3.4.0 — 위성 열점(참고) 레이어: NASA FIRMS + 천리안2A 산불탐지·산불위험도

검토일: 2026-10-16. 상태: NASA FIRMS·천리안2A 산불탐지 실연결(둘 다 참고 표시 전용, v3.3.1). 아래 v3.2 선정 결정과 전화 차단 상태는 그대로 유지한다.

## 무엇을, 왜
기존 공개 자료는 2026-10-08 저장 샘플뿐이며 공공데이터포털 산불 파일은 월 단위라 2026-06-11 이후 결과가 없다. 담당자가 권역 승인 전에 주변 상황을 참고할 수 있도록 위성 열점을 **참고 레이어**로만 추가했다.
- 모듈: satellite.py. 자료원은 교체 가능한 목록(PROVIDERS: id·이름·관측 주기·해상도·키 위치)으로 정의한다.
- API: GET /api/satellite-hotspots (시연 세션 인증 필요, GET 전용). 선택 인자 bbox=서경,남위,동경,북위(기본 국내 범위 안에서만), near_lat·near_lon(기준점 거리 km·가까운 순 정렬), limit(1~100).
- 화면: 데이터 자료실 맨 위 "위성 열점 (참고)" 패널 — 건수, 최신 관측(KST), 위성별 건수, 신선도 배지, 상태, 고정 안내문, 최근 5건, 자료원·출처·한계.
- 작업 권역(zone)은 좌표 없이 이름만 저장되어 권역 거리 계산은 하지 않는다. 대신 근사 시·도(중심점 최근접)와 선택 기준점 거리만 제공한다.

## NASA FIRMS 연결
- 호출: https://firms.modaps.eosdis.nasa.gov/api/area/csv/{MAP_KEY}/{SOURCE}/{서,남,동,북}/{일수}. 제품 VIIRS_NOAA20_NRT, VIIRS_NOAA21_NRT, VIIRS_SNPP_NRT, MODIS_NRT. 기본 1일(최대 2일).
- 4개 제품 병렬 호출, 제품당 시간 제한 15초. 병합·중복 제거(좌표 4자리·관측시각·위성·센서) 후 관측 일시(UTC HHMM)를 KST ISO로 변환. 위도·경도·위성·센서·신뢰도(원값+low/nominal/high)·FRP·주야를 보존한다.
- 캐시: 메모리+디스크(data/cache/firms_hotspots.json, 0600) 30분. 실패 후 5분 동안 재호출하지 않는다. FIRMS 한도는 10분당 5,000건이며 정상 사용은 30분에 4건이다.
- 키: data/secrets/firms_map_key(0600) 또는 환경변수 FIRMS_MAP_KEY. 키가 든 URL은 로그·오류·응답·캐시·증거에 남기지 않는다(httpx 로그 WARNING 이상, 오류는 예외 종류명만 기록). 배포 ZIP은 data/secrets·data/cache를 넣지 않고 키 문자열 부재를 검사한다.
- 출처·라이선스: NASA 개방 데이터 정책(사용 제한 없음, 공공 영역·CC0 상당). 출처 표기 문구: "We acknowledge the use of data and/or imagery from NASA's Fire Information for Resource Management System (FIRMS) (https://www.earthdata.nasa.gov/data/tools/firms), part of NASA's Earth Science Data and Information System (ESDIS)." 응답 source_meta와 화면 상세에 포함한다.

## 상태 구분
| 상태 | 뜻 | 화면 |
|---|---|---|
| OK_WITH_DETECTIONS | 조회 성공·국내 열점 있음 | 건수·최신 관측·최근 5건 |
| OK_EMPTY | 조회 성공·탐지 0건 | "자료 없음 ≠ 안전" |
| FETCH_FAILED | 조회 실패(시간 초과·HTTP 오류·CSV 아님)·이전 자료 없음 | "자료 없음 ≠ 안전" |
| NO_KEY | 키 없음, 외부 호출 안 함 | "자료 없음 ≠ 안전" |
| STALE | 갱신 실패로 이전 성공 자료를 표시(조회 경과 시간 표시) | 이전 자료 배지 |
일부 제품만 실패하면 성공 제품으로 표시하고 sources에 제품별 실패를 남긴다. 탐지 0건이나 실패를 "안전"·"위험 없음"으로 표시하지 않는다.

모든 응답과 패널에 고정 안내: "위성 열점은 참고 정보입니다. 공장·소각 등 오탐이 있고 관측 지연이 있습니다. 발신 근거로 쓰지 않으며 담당자가 공식 상황을 확인해 권역을 승인합니다."

## 안전 규칙 — 열점에서 발신까지 가는 경로 없음
- satellite.py는 app·integrations·workspace·sqlite3를 import하지 않고 DB에 쓰지 않는다. integrations.py·workspace.py·provider_selection.py와 app.py의 생성·승인·대상·발신·재시도·작업처리 함수는 satellite를 참조하지 않는다.
- 응답에 reference_only=true, usable_for_dispatch=false를 고정한다. 총괄 AI 입력에도 넣지 않는다.
- tests/test_satellite.py가 AST 검사와 기능 검사(열점 다수 상태에서 조회해도 캠페인·명단·작업·이벤트·통화·AI 작업 수 불변, 초안 유지, 승인 없는 발신 409, POST 405)로 강제한다.

## 한계
- 오탐: 공장·발전소·소각·태양광 반사. 소규모·구름 아래 화재 미탐지.
- 극궤도 위성은 하루 수 회 통과(재방문 공백)하며 NRT 제공까지 약 3시간 지연된다.
- 화소 크기: VIIRS 약 375m, MODIS 약 1km. 위치·규모는 근사다.
- 범위: 사각 범위 124.5,33.0,131.9,38.65(동쪽은 울릉도·독도 포함)로 받은 뒤 근사 군사분계선/서해 경계선 북쪽과 대마도·규슈·야마구치·시마네 연안을 제외한다. 경계선은 근사라 서해5도·접경 부근은 오분류될 수 있다. 시·도 이름도 중심점 최근접 근사다.
- 해외(미국 NASA) 서비스 의존. 공공기관 망분리 환경에서 접근 가능 여부 [확인 필요].

## 천리안위성 2A호(GK2A) 산불탐지 — v3.3.1 실연결
- 화면 이름: "천리안2A 산불탐지(기상청, 10분 간격·2km)". FIRMS와 같은 패널에 별도 블록으로 건수·상태·최신 관측(KST)·신선도·근사 시·도·최근 5건을 표시한다. 응답에서는 providers[KMA_GK2A_FF]에 items·observed 시각·data_age·fire_cells_total·excluded_outside_rok가 들어간다.
- 호출: 기상청 API허브 위성분석자료 텍스트 GET https://apihub.kma.go.kr/api/typ01/cgi-bin/sat/nph-sat_ana_txt?tm=<KST yyyymmddhhmm, 10분 단위>&obs=ff&help=1&authKey=<키>. 응답은 UTF-8 텍스트로 # 머리줄 뒤 900×900(행 우선, 0행=북쪽) 정수 810,000개. 1=화재, 0=없음. 호출당 약 3.3MB.
- 최신 시각이 늦게 올라오므로 현재 10분 슬롯부터 최대 6단계 이전(총 7슬롯)까지 내려가며 길이가 맞는 격자를 찾는다. "# file not found"·길이 불일치·일시적 5xx(실측 504 관찰)는 다음(이전) 슬롯으로 넘어가고, 401/403은 인증 오류로 즉시 중단한다.
- 좌표: 기상청 nph-gk2a_latlon_api의 공식 2km 위경도 격자(data/gk2a/ko_2km_lat.f32·ko_2km_lon.f32, float32 LE, 0행 위도 45.729→899행 29.312, 원본은 /data/nickpark77/evac-checkcall/gk2a)를 그대로 쓰며 투영식을 재계산하지 않는다. 화재 격자의 위경도에 FIRMS와 같은 남한 근사 필터를 적용한다.
- 키: data/secrets/kma_apihub_key(0600) 또는 KMA_APIHUB_KEY. 오류·응답·캐시·증거에 키를 남기지 않는다.
- 캐시: 메모리+디스크(data/cache/gk2a_fire.json, 0600) 10분, 실패 후 5분 재호출 금지. 일일 한도 20,000회·5GB 대비 하루 최대 약 144회(정상)·약 0.5GB.
- 상태: NO_KEY / OK_WITH_DETECTIONS / OK_EMPTY("자료 없음 ≠ 안전") / FETCH_FAILED / STALE. NOT_IMPLEMENTED는 더 이상 쓰지 않는다.
- 한계: 약 2km 화소라 소규모 화재는 놓칠 수 있고 화재 판정 격자일 뿐 강도(FRP)·신뢰도 값이 없다. 구름·연기 아래는 탐지되지 않는다. 기상청 서비스·인증키에 의존한다. 공공기관 망분리 환경에서 API허브 접근 가능 여부 [확인 필요].
- 산불위험도(obs=fr)는 v3.4.0에서 아래 별도 블록으로 추가했다.
- 배포 ZIP은 data/gk2a·data/secrets·data/cache를 넣지 않는다. 공식 격자는 설치 서버에서 nph-gk2a_latlon_api로 다시 받아야 한다.

## 천리안2A 산불위험도(obs=fr) — v3.4.0 「산불위험도(참고)」
- 화면: 위성 열점(참고) 패널 안의 별도 블록 "산불위험도(참고)". 라벨 "상대값 · 등급 기준 미정 · 사전 점검 참고(발신 아님)". 안전/위험 등급으로 바꾸지 않는다.
- 호출: 같은 엔드포인트 nph-sat_ana_txt?tm=<KST yyyymmdd0900>&obs=fr&help=1&authKey=<키>. 하루 1회 00UTC(09:00 KST) 생산. 현재 시각 기준 가장 최근 09:00부터 하루씩 최대 3일 전까지(총 4회) 내려가며 길이가 맞는 격자를 찾는다(file not found·길이 불일치·5xx는 이전 날로, 401/403은 즉시 중단).
- 형식: 900×900 행 우선(0행=북쪽) 숫자 810,000개. 실측(2026-10-15 09:00) 값 범위 0~98 정수, 결측 -9999(값 ≤ -9000을 결측으로 처리). 머리말에 등급 정의가 없어 상대값으로만 쓴다(동료 확인: 스크립트/위성위험도_확인.py, 근거/위성회고/gk2a_fr_확인.json — 의성 2025-03-22 반경 10km 97, 전체 격자 p90 95).
- 계산: 공식 2km 위경도 격자(data/gk2a)와 FIRMS와 같은 남한 근사 필터로 남한 유효 격자만 집계. 분포 p50/p90/최대(선형 보간 백분위), 근사 시·도별 p90 상위 5곳, near_lat/near_lon이 주어지면 반경 10km 최대·p90과 남한 p90 대비 차이. 반경 안에 유효 격자가 없으면 "자료 없음 ≠ 안전".
- 응답: /api/satellite-hotspots의 fire_risk 객체(state, base_time_kst, data_age_minutes, valid_cells, distribution, top_regions_by_p90, point, caption, grades=null, reference_only=true, usable_for_dispatch=false).
- 상태: OK / OK_EMPTY(유효 격자 0, "자료 없음 ≠ 안전") / FETCH_FAILED / NO_KEY / STALE. 캐시 6시간(메모리+data/cache/gk2a_fire_risk.json, 0600), 실패 후 5분 재호출 금지. 호출당 약 4.9MB.
- 한계: 상대값이며 등급 기준 미정. 남한 p50이 전체 격자 중앙값보다 높게 나온다(남한 산림 격자만 유효, 2026-10-15 기준 12,965개). 하루 1회라 당일 기상 변화를 반영하지 못한다. 근사 시·도는 중심점 최근접 근사. 발신·권역 승인 근거로 쓰지 않는다.

## 검증
v3.3: evidence/v33-tests.xml(서버 82개), v33-satellite-ui.json, v33-live-verification.json, v33-browser.json, v33-release.json.
v3.3.1: evidence/v331-tests.xml(서버 90개), v331-satellite-ui.json, v331-live-verification.json, v331-release.json.
v3.4.0: evidence/v34-tests.xml(서버 99개), v34-satellite-ui.json(화면 8개, 상태 4종은 fixture_only), v34-live-verification.json(실호출: 개수·시각·분포만), v34-release.json.

---

# [이력 · 2026-10-16 대체됨] 세이브링 v3.2 — 지원 CSP·AI·전화 선정(Naver 조건부안)

> 아래는 2026-10-12 결정 기록이다. 현재 결정은 맨 위 v3.4.1 절(NHN Cloud 기반·전화 회선 미정)을 따른다.

검토일: 2026-10-12. 상태: 조건부 선정. 계정 승인·상품 이용권·전화 개통은 확인되지 않았다.

## 선정 결정
우선 CSP는 Naver Cloud. 총괄 분석은 CLOVA Studio(HyperCLOVA X), 전화 대화는 CLOVA AiCall + CLOVA Chatbot, 아웃바운드는 한맥 WizCampaign 연계, 통화 기록 저장은 Object Storage를 목표 구성으로 선정한다.
한 CSP 계정 안에서 분석·대화·키패드·백엔드 연계의 문서상 경로가 구체적인 점을 우선했다. 실제 성능 비교나 대회 계정의 상품 지원을 검증한 결론은 아니다.
AiCall 내장 음성 기능을 기본으로 하며 별도 CLOVA Speech/Voice 구독을 중복 전제하지 않는다. 기관 전화망 직접 연동으로 바꾸는 경우에만 별도 STT/TTS·코덱·SIP 게이트웨이를 재검토한다.

## 공식 지원과 미확인 사항
대회 안내는 Naver·KT·NHN 클라우드와 데이터의 무료 이용을 명시한다. API 지원은 지원 민간 클라우드를 통해 이용한 API에 한한다.
팀당 1개 CSP 계정이며 대표 계정 신청·승인이 필요하다. 서류심사 결과 후 시작하고 수상자는 2027년 12월까지 연장 가능하다. 이용기간은 8월 FAQ보다 구체적인 9월 공지를 적용한다.
현재 팀에 발급된 CSP·승인 상태·개별 상품 목록은 미확인이다. 공공 전용 리전 계정·무제한 사용·외부 파트너 계약·전화 회선·통화료 지원을 가정하지 않는다.

## 구현 경계와 데이터 흐름
요청 → 총괄 분석 → 담당자 승인 → 발신 전 조건 검사 → 공급자 어댑터 → 전화 응답 → 이벤트 검증 → 작업별 결과·도움 요청 인계.
총괄 AI는 비식별 집계와 업무 우선순위를 분석한다. 전화번호를 LLM 입력으로 전송하지 않는다. 통화는 승인된 시나리오를 사용하며 음성 의도는 버튼으로 재확인한다. 응답을 현장 도착으로 처리하지 않는다.
data/provider-selection.json이 선정·근거·미확인 조건의 기계 판독 정본이다. provider_selection.py가 API, 총괄 입력, 작업 결과 내보내기에 동일한 결정을 공급한다.
GET /api/integrations/selection 및 /export로 인증 사용자가 근거와 조건을 조회·다운로드한다.
현재 실행 AI는 로컬 Ollama qwen3:4b다. CLOVA Studio 어댑터와 선정 전화 어댑터는 미구현·미연결이다. 화면에서 계획과 실행기를 구분한다.
phone_provider를 Naver 이름으로 바꾸거나 승인 플래그만 넣어도 발신은 열리지 않는다. 기존 Twilio 큐 증명도 재사용할 수 없다. UI·서버는 WAITING_SUPPORTED_PROVIDER 상태로 차단한다.
공급자의 콘솔 설명은 API 계약이 아니다. 임의 발신 엔드포인트·웹훅 스키마를 만들지 않는다. 규격 확보 뒤 발신·취소·조회·서명 어댑터와 본인 번호 실통화를 검증한다.
현재 HTTPS /evac-voice/*는 기존 Twilio 시험 규격이다. Naver용 콜백 준비 완료로 표시하지 않는다.

## 녹취·비용·장애 처리
현재 앱은 녹음하지 않지만 AiCall의 기본 녹취 7일과 Object Storage 백업을 고려해야 한다. 공급자까지 무녹취라고 표시하면 안 된다.
녹취 비활성화 가능 여부를 먼저 확인하고, 불가하면 기관이 승인한 보관·권한·삭제·백업 정책을 적용한다. 재생기간 변경은 전체 삭제를 보장하지 않는다.
아웃바운드는 최소 3채널, 채널 변경은 문서상 영업일 1일이다. 재난 시 즉시 무제한 증설을 약속하지 않는다. 실제 동시 통화·지연·음질은 시험 전이다.
지원 확인은 상품·채널·회선·통화·저장·파트너·구축비를 구분하고 초과/종료 시 중단·기관 부담 주체를 명시해야 한다.
요청 응답이 유실되면 UNKNOWN으로 남기고 공급자 조회로 조정한다. 자동 재발신하지 않는다.

## 3사 비교

| 제공사 | 검토 구성 | 판단 |
|---|---|---|
| Naver | CLOVA Studio + AiCall/Chatbot + WizCampaign + Object Storage | 우선 선정(조건부): AI·전화 시나리오·키패드·백엔드 연계 문서가 구체적. 3채널·파트너·녹취 조건이 승인 관문. |
| KT | KT 공공기관 AICC 고급형 G 보이스봇(아웃바운드) | 기관 제공 시 대안: 공공기관 안내용 예약 발신·기본 1채널이 명확하다. KT 통신 AICC와 kt cloud 대회 계정의 지원 관계, 맞춤 연동·결과 API는 별도 확인. |
| NHN | Speech to Text / Text to Speech + Contiple·Mobile Contact | 상담·인계 중심 대안: 음성 AI·상담 전화 연계는 확인. 검토한 공개 자료만으로 자동 대피확인 발신·중지·DTMF 결과 API까지 확정할 수 없어 주 선정에서 제외. |

## 연결 전 확인 조건

- ACCOUNT — **대표 계정 승인·현재 발급 CSP 확인** (대회 운영사무국): 팀 대표 계정이 승인되었는지, 이미 발급된 CSP가 있는지, Naver 선택 또는 변경이 가능한지 확인한다. 현재 미확인.

- PRODUCTS — **CLOVA 상품별 지원·리전·한도** (운영사무국·Naver): CLOVA Studio·AiCall·Chatbot·Object Storage의 이용 가능 리전, 모델, 토큰·API·저장 용량 한도와 지원 종료일을 상품별로 확인한다. 공공 전용 계정이라고 가정하지 않는다. 현재 미확인.

- PARTNER — **WizCampaign·구축·최소 3채널 지원** (운영사무국·Naver·한맥): 외부 솔루션 라이선스·구축비·시나리오 비용·최소 3채널이 지원에 포함되는지 확인한다. 제외 시 자비 계약으로 자동 전환하지 않는다. 현재 미확인.

- PSTN — **기관 발신번호·국내 회선·통화료** (지원기관·통신 제공사): 기관 명의 번호와 발신번호 표시, 한국 휴대전화 발신, 채널별 요금·통화료·잔여 한도·예산 소진 시 차단 책임을 확인한다. 현재 미확인.

- CONTRACT — **발신·중지·상태·응답 API 규격** (Naver·한맥·개발 담당): 캠페인 생성/취소, 개별 통화 중지, DTMF, 결과 조회/콜백, 이벤트 서명·중복 키·오류 코드·재시도·장애 복구 규격과 샌드박스를 받는다. 콘솔 기능을 REST API로 간주하지 않는다. 현재 미확인.

- PRIVACY — **녹취 비활성화 또는 승인된 보관·삭제** (기관 담당자·제공사): AiCall 기본 녹취 7일과 Object Storage 자동 백업을 검토한다. 녹취 비활성화 가능 여부, 불가 시 목적·권한·국내 저장·보관일·백업 삭제·위탁 범위를 승인받는다. 현재 미확인.

- OPERATIONS — **재난 용도·증설·성능·실통화 검증** (기관 운영 책임자·개발 담당): 재난 안내 사용 허용, 실제 한국어/사투리/소음 인식, 응답 지연, 동시 채널·증설 소요, 장애 시 수동 인계, 본인 번호 시험과 결과 저장을 검증한다. 현재 미확인.

## 대안 전환

Naver 조건 불충족 시 기관이 제공하는 승인 전화망/API·SIP를 우선 검토한다. 그다음 KT 공공기관 보이스봇 제공 가능성을 비교한다. CSP 자동 변경·중복 계정 발급·개인 유료 가입·Twilio 자동 대체는 하지 않는다.

## 공식 근거

- [대회 제공환경](https://www.devcontest-digitalsolveup.kr/intro) — Naver·KT·NHN 및 데이터 무료 제공, 포털 서비스 이용 안내. 개별 계정의 상품 활성화·통신 계약까지 확인한 것은 아님. (확인 2026-10-12)
- [팀당 1 CSP·이용기간](https://www.devcontest-digitalsolveup.kr/notice/20) — 서류심사 결과 후 개시, 팀당 1개 CSP 계정, 수상자는 2027년 12월까지 연장 가능. 탈락 계정 반납. (확인 2026-10-12)
- [대회 API 비용 지원](https://www.devcontest-digitalsolveup.kr/notice/18) — 지원 민간 클라우드를 통해 사용한 API에 한해 비용 지원 가능. 외부 자원 이용은 가능하나 지원을 보장하지 않음. (확인 2026-10-12)
- [신청 및 대표 계정 승인](https://www.devcontest-digitalsolveup.kr/notice/22) — 대표 계정 회신과 신청자 사용 승인 필요. 브라우저 AI 협업 툴은 전화 서비스 지원과 별개. (확인 2026-10-12)
- [CLOVA Studio](https://guide.ncloud-docs.com/docs/clovastudio-overview) — HyperCLOVA X 기반 생성 AI와 API 활용 제공. 승인 계정의 모델·한도·리전 확인 필요. (확인 2026-10-12)
- [CLOVA AiCall 구성](https://guide.ncloud-docs.com/docs/clovaaicall-aicall-1-1) — 음성 인식·합성·자연어 처리 기반 인/아웃바운드. 아웃바운드 최소 3채널, 한맥 WizCampaign 연계. Chatbot·Object Storage 사전 연동. (확인 2026-10-12)
- [AiCall 통화·키패드·녹취](https://guide.ncloud-docs.com/docs/clovaaicall-aicall-1-6) — 키패드 인식모드 지원. 기본 녹취 7일 및 Object Storage 일 1회 백업. 재생기간 축소만으로 백업까지 삭제된다고 판단하지 않음. (확인 2026-10-12)
- [KT 공공기관 AICC](https://gov.kt-aicc.com/user/terms/useArgView) — 고급형 G 아웃바운드 보이스봇: 예약 시나리오 발신, 기본 1채널. 시나리오·시스템 연계 커스터마이즈 별도. kt cloud 지원과 같은 계약인지 미확인. (확인 2026-10-12)
- [NHN Speech to Text](https://docs.nhncloud.com/ko/AI%20Service/Speech%20to%20Text/ko/overview/) — 음성→텍스트 AI 서비스. 그 자체는 PSTN 발신 상품이 아님. (확인 2026-10-12)
- [NHN Text to Speech](https://www.nhncloud.com/kr/service/ai-service/text-to-speech) — 텍스트→음성 AI 서비스. 그 자체는 전화 회선이 아님. (확인 2026-10-12)
- [NHN Contiple](https://www.gov-nhncloud.com/kr/service/contact-center/contiple) — 통합 상담·전화 채널 및 Mobile Contact 연계, 고객 정보 API. 우리 용도의 자동 아웃바운드 봇 발신·중지·응답 콜백 API는 검토 문서에서 확인하지 못함. (확인 2026-10-12)

---
## 이전 구현 이력 — 아래 가입·조달 절차는 현재 지침이 아님

# 세이브링 v3.1 — 지원 환경 기준 전화 연동

## 현재 기준
사용자 2026-10-12 정정: 관공서용 프로그램은 선정 후 제공·지원받는 자원을 전제로 사업자를 선정한다. 개인 유료 Twilio 가입·번호 구매 안내를 철회한다.
현재 CSP·전화사업자 미선정, 실발신 0건. AI와 작업공간은 기존 서버에서 동작한다.
앱 상태는 WAITING_SUPPORTED_PROVIDER. 실사업자 선택 전 발신과 사업자 사전검사를 차단한다.

## 확인된 공식 지원 조건
- 민관협력 지원 플랫폼에서 Naver·KT·NHN Cloud와 데이터 제공: https://www.devcontest-digitalsolveup.kr/intro
- 서류심사 후 신청·승인 절차, 클라우드 대표 1인 계정정보 회신: https://www.devcontest-digitalsolveup.kr/notice/22
- 보관 공고 FAQ: 플랫폼 무료, API 비용은 지원 민간 클라우드를 통해 사용한 API에 한해 지원 가능.
- 지원 개시는 최종 수상 이후에만 한정된 것으로 쓰지 않는다. 실제 계정 승인·상품 제공 여부는 별도 확인한다.

## 선정 원칙
1. 제공 CSP 상품과 기관이 승인한 통신 환경을 우선한다.
2. 국내 실제 발신, 기관 명의 발신번호, 음성 안내/TTS, 버튼 응답, 콜백·중지·장애 복구가 가능한지 확인한다.
3. 한국어 STT/음성 AI는 제공 AI 상품과 연계한다. TTS/STT만 제공된다고 전화 회선이 제공되는 것으로 판단하지 않는다.
4. 기관의 기존 전화망·교환기·승인 중계가 있으면 해당 API/SIP 연동 가능성을 검토한다.
5. 전화 회선·번호·통화료까지 지원되는지는 미확정이다. 무상지원이라고 단정하지 않는다.
6. 지원 종료 후 운영 주체·비용을 구분한다. 지원 밖 유료 서비스는 기본 경로로 추가하지 않는다.

## 구현 상태
요청·AI 분석·전화 요청 및 결과 저장의 작업 ID 구조는 유지한다. UI는 지원 환경 확정 대기를 표시한다.
기존 Twilio 어댑터는 기술 검증용으로 보존하며 기본 선택이 아니다. 현재 제공 CSP의 실제 전화 어댑터가 구현·연결된 것은 아니다.
사업자 API 또는 SIP 규격을 확보한 뒤 선정 어댑터를 구현하고, 기관 승인 발신번호와 등록된 본인 시험번호로 실제 통화·응답·결과를 검증한다.
사용자 시험 수신 동의는 유지되지만 자비 계정 가입과 현재 발신을 추진하지 않는다.

---
아래는 기존 v2/v3 기술 검증 구현의 이력이다. 현재 가입·조달 지침이 아니며 위 v3.1 기준이 우선한다.

# 세이브링 v3.0 — 실제 AI + 본인 번호 전화 연동
검증일: 2026-10-12

## 지금 실행하기
현재 서버: http://127.0.0.1:8126/ (Tailscale 접근).
요청·AI 분석·전화 실행·결과는 같은 작업공간에 연결된다. 연결 설정은 모달로 열린다. 기존 /static/live.html은 초기화면으로 이동한다.

현재 실제 동작: 로컬 qwen3:4b 추론, 자동 총괄 분석, 작업 결과 저장, HTTPS 콜백 경로.
구현 및 단위 검증: Twilio 실제 발신 API, 한국어 음성 안내, 음성 응답 AI 분류, 버튼 확인, 서명 검증, 중지와 상태 회수.
미완료: 전화 서비스 계정·발신번호가 없어 실제 공중전화망 통화는 0건. 실제 통화 음질·STT·번호 표시·수신 여부는 아직 검증하지 않았다.
기관 재난 운영 준비 완료를 뜻하지 않는다. 주민·현장 데이터는 합성자료이며 실제 주민 명단과 기관 운영 권한은 별도다.

## 계정 연결 (현재 서버)
1. Twilio 계정 가입·본인 인증, Voice 발신 가능한 번호 확보.
2. Trial 계정은 수신자 번호 인증. 한국(+82) 발신 권한 및 잔액·요금을 계정에서 확인한다.
3. 서버 프로젝트에서 아래 실행. 입력 내용은 숨김 처리된다.
   .venv/bin/python tools/configure_phone.py
4. Account SID, Auth Token, 승인 발신번호를 입력. HTTPS 기본 주소는 https://sailab.ai.kr 이다.
   수신번호는 사용자가 동의한 본인 번호가 이미 암호화 등록되어 있다. 이 설정 도구는 기존 수신번호를 변경하지 않는다.
5. data/secrets/live-access.key 내용을 본인만 확인하고 화면의 실통화 관리키에 입력.
6. 화면에서 연동 검사를 실행. 계정 활성·발신번호 소유/인증·Trial 수신번호·KR 권한·HTTPS를 실제 API로 검사한다.
7. 모두 통과하면 본인 번호로 실제 전화를 실행. 시험임을 음성으로 알리고 1번 대피 시작·2번 도움 요청을 기록한다.
   말로 응답하면 서버 AI가 의도를 분석하고 숫자 버튼으로 다시 확인한다. 3초 내 AI 분석이 끝나지 않으면 버튼 안내로 이어간다.
   기록된 통화 응답은 현장 도착 확인이 아니다.

## 총괄 관리 에이전트
- 기존 서버의 Ollama http://127.0.0.1:11435 / qwen3:4b 사용. 새 AI 계정이나 외부 LLM 전송 없음.
- 서비스 실행 중 관리 루프 2초마다 동작. 통화 큐와 취소 요청을 관리하며 30초 간격으로 사업자 상태를 조회한다.
- 자동 분석은 60초마다 최신 캠페인의 집계 변화를 확인하고, 입력이 바뀔 때만 추론한다. 하루 24회 상한.
- 동일한 집계 결과는 재사용. 모델·처리 시간·토큰·실패 상태를 DB에 저장한다.
- AI는 업무 우선순위를 제안한다. 발신 승인을 만들거나 안전 경로·현장 도착을 스스로 확정하지 않는다.
- 사용자 작업 우선 상태 파일이 존재하면 새 AI 요청을 실행하지 않는다. 원래 AI 서비스의 CPU·메모리 제한을 그대로 따른다.

## 개인정보·통화 제어
- 실통화는 별도 고강도 관리키/30분 세션/CSRF 인증. 훈련 역할 전환으로 발신할 수 없다.
- 수신번호와 인식된 발화는 Fernet 암호화. 키는 data/secrets, 설정은 config/integrations.json (서버 0600).
- Twilio에는 통화 연결을 위한 전화번호와 음성이 전달된다. 이 앱은 통화를 녹음하지 않는다.
- 수신번호는 등록된 동의 번호 1개만, 하루 2회·통화당 최대 90초. 실제 요금은 통신사 정책을 따른다.
- 발신 요청은 단 1회 전송. 응답 유실은 UNKNOWN으로 두고 자동 재발신하지 않는다.
- 설정 변경 시 사전 검증을 무효화한다. 서명·계정·Call SID·통화 토큰 검증, 2시간 콜백 유효기간, 순서 역전·중복 처리.
- 발화 데이터의 AI 결과는 HELP/DEPARTED/UNCLEAR만 저장한다. 통화 상태는 버튼 확인으로 기록한다.
- UNKNOWN이며 사업자 SID가 없는 경우 공급자 콘솔에서 먼저 확인해야 한다. 임의 자동 재발신하지 않는다.
- 관리 웹은 Tailscale에만 바인딩. 공개 인터넷에는 /evac-voice/* 콜백만 프록시한다.
- 실제 운영 전 기관 인증, 주민 동의·명단, 개인정보 보관/삭제 정책, 상담/현장 인계, 부하·장애 훈련을 추가 검증해야 한다.

## 새 서버에 실행본 설치
bash deploy/run.sh
기본 바인딩은 127.0.0.1. 모델 서비스는 별도 설치해야 하며 tools/configure_phone.py로 소유자의 동의 번호와 통신 계정을 등록한다.
현재 U 서버 설정·번호·비밀키·DB·다른 서비스 프록시 설정은 실행본 ZIP에 포함하지 않는다.
deploy/evac-voice.caddy는 공개 콜백 경로 예시다. 해당 서버 소유 도메인과 upstream에 맞게 적용한다.

## 검사
TMPDIR="$PWD/_tmp" .venv/bin/pytest tests/test_workflow.py tests/test_integrations.py tests/test_workspace.py
현재 서버 브라우저 검사: EVAC_UI_REUSE=1 .venv/bin/python tests/browser_workspace.py
실제 모델 응답 검사: .venv/bin/python tools/verify_real_ai.py

현재 v3 검사: evidence/v3-all-tests.xml, v3-browser.json, v3-training-browser.json, v3-phone-ui-fixtures.json. 실제 통화 대역 검사는 fixture_only로 구분한다.

기존 v2 연동 검사 증거:
- evidence/v2-workflow.xml: 기존 업무 흐름 30개
- evidence/v2-integrations.xml: 인증·중복·취소·콜백·암호화 등 연동 검사 19개 (사업자 응답은 테스트 대역)
- evidence/v2-browser.json: 화면 검사 8개
- evidence/v2-real-ai.json: 실제 로컬 AI 분석 및 한국어 의도 분류 2개
- evidence/release.json: 현재 연결/미연결 상태

## 공식 연동 문서
https://www.twilio.com/docs/voice/api/call-resource
https://www.twilio.com/docs/voice/twiml/gather
https://www.twilio.com/docs/usage/security
https://www.twilio.com/docs/voice/api/dialingpermissions-country-resource
https://www.twilio.com/docs/usage/trials
https://docs.ollama.com/api/chat
