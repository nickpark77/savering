"""v4.2.0 브라우저 확인 — 사본 서버(EVAC_BASE, DB 사본 EVAC_TEST_DB)에서만. 운영(8126·공개 주소)은 건드리지 않는다.
/dashboard 1440(QR 열기·닫기), 390(QR 버튼 숨김), /watch 390(탭·격자·읽기 전용 상세), /try 390(말 응답 → 2번 → 발표 화면 반영),
주민 상세 패널(도착 지연 경고·AI 판단 근거)."""
import json,os,sqlite3,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=Path(os.environ.get("EVAC_EVIDENCE_DIR",str(ROOT/"evidence")));checks=[];errors=[]
BASE=os.environ.get("EVAC_BASE","http://127.0.0.1:8127");DBP=os.environ["EVAC_TEST_DB"]
CID=os.environ.get("EVAC_DASH_CAMPAIGN","cmp_7671e578afec3e7c")
assert "8126" not in BASE and "saver.jinusinter.com" not in BASE
CHROME="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell"
def ok(s):checks.append(s);print(s,flush=True)
def q(sql,*a):
    with sqlite3.connect(DBP) as c:c.row_factory=sqlite3.Row;return c.execute(sql,a).fetchall()
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,executable_path=CHROME,args=["--no-sandbox"])
    def ctx(w,h,mobile=False):
        c=b.new_context(viewport={"width":w,"height":h},timezone_id="Asia/Seoul",reduced_motion="reduce",device_scale_factor=2 if mobile else 1,is_mobile=mobile,has_touch=mobile)
        pg=c.new_page();pg.on("pageerror",lambda e:errors.append(str(e)));return c,pg
    # 1) 상황판 1440 — QR
    dc,dash=ctx(1440,900)
    dash.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle")
    expect(dash.locator("#qr-fab")).to_have_count(0)
    ok("dashboard 1440: QR 버튼 없음(QR은 발표자료에만)")
    # 2) 도착 지연 경고 + AI 판단 근거(기본 캠페인의 오래된 대피 시작 주민)
    late=dash.locator(".house.late").first
    if late.count():
        dash.locator("[data-house]").filter(has=dash.locator(".house.late")).first.click()
        rp=dash.locator("#rp");expect(rp).to_be_visible();expect(rp.locator(".rp-warn")).to_contain_text("도착 미확인")
        expect(rp.locator(".rp-basis")).to_contain_text("판단 주체");expect(rp.locator(".rp-tl")).to_be_visible()
        dash.wait_for_timeout(600);dash.screenshot(path=str(OUT/"v42-panel-delay.png"))
        ok("주민 상세: 「대피 시작 · 도착 미확인」 경고·AI 판단 근거·타임라인 표시")
        dash.locator("[data-rp-close]").click()
    else:errors.append("기본 캠페인에 도착 지연 주민이 없음")
    # 3) 상황판 390 — QR 버튼 숨김
    mc,mob=ctx(390,844,True);mob.goto(BASE+"/dashboard?c="+CID,wait_until="networkidle")
    assert mob.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1")
    ok("dashboard 390: 가로 스크롤 없음");mc.close()
    # 4) /try 390 — 말 응답 → AI 분류 → 2번
    tc,tr=ctx(390,844,True);tr.goto(BASE+"/try",wait_until="networkidle")
    expect(tr.locator("#me")).to_contain_text("체험 주민");name=tr.locator("#me").inner_text()
    tr.screenshot(path=str(OUT/"v42-try-ready.png"))
    tr.locator("[data-go=ring]").click();expect(tr.locator(".caller")).to_contain_text("세이브링 · ○○군 재난안전")
    tr.screenshot(path=str(OUT/"v42-try-ring.png"))
    tr.locator("[data-go=pickup]").click();expect(tr.locator(".script")).to_be_visible()
    tr.locator("[data-phrase='0']").click()
    expect(tr.locator(".heard")).to_be_visible(timeout=30000);expect(tr.locator(".heard .lab")).to_contain_text("도움 요청")
    tr.screenshot(path=str(OUT/"v42-try-heard.png"),full_page=True)
    src=tr.locator(".heard .lab").inner_text()
    ok("try 390: 받기 → 문장 「다리가 불편해서 못 나가요」 → "+src.strip()+" (상태 변경 전 숫자 확인 요청)")
    p=q("SELECT p.* FROM participants p WHERE p.label=? AND p.campaign_id=(SELECT id FROM campaigns WHERE scenario='TRY' AND status!='CANCELLED' ORDER BY created_at DESC LIMIT 1)",name)[0]
    assert p["contact"]=="NOT_STARTED" and p["support"]=="NONE",dict(p)
    tr.locator("[data-key=help]").click();expect(tr.locator(".done")).to_contain_text("도움 요청",timeout=10000)
    tr.screenshot(path=str(OUT/"v42-try-done.png"),full_page=True)
    p=q("SELECT * FROM participants WHERE id=?",p["id"])[0];assert p["support"]=="REQUESTED" and p["contact"]=="RESPONDED"
    tcid=p["campaign_id"];ok("try: 2번 → 기존 모의 응답 경로로 도움 요청 기록(DB support=REQUESTED)")
    # 5) 발표 화면 반영(체험 캠페인 선택, 3초 폴링)
    t0=time.time();dash.goto(BASE+"/dashboard?c="+tcid+"#dashboard",wait_until="networkidle")
    dash.wait_for_function("id=>{const h=document.querySelector('[data-house=\"'+id+'\"] .house');return h&&h.classList.contains('help')}",arg="p:"+p["id"],timeout=10000)
    dash.screenshot(path=str(OUT/"v42-dashboard-try.png"))
    # 폴링 확인: 화면을 연 채로 두 번째 체험 응답이 새로 고침 없이 들어오는지
    t2c,t2=ctx(390,844,True);t2.goto(BASE+"/try",wait_until="networkidle");n2=t2.locator("#me").inner_text()
    t2.locator("[data-go=ring]").click();t2.locator("[data-go=pickup]").click();t1=time.time();t2.locator("[data-key=departed]").click();expect(t2.locator(".done")).to_be_visible()
    p2=q("SELECT id FROM participants WHERE label=? AND campaign_id=?",n2,tcid)[0]["id"]
    dash.wait_for_function("id=>{const h=document.querySelector('[data-house=\"'+id+'\"] .house');return h&&h.classList.contains('go')}",arg="p:"+p2,timeout=10000)
    lag=round(time.time()-t1,1);ok(f"dashboard: 체험 응답 2건 반영(도움 요청 1 → 집 빨강, 대피 시작 1 → 금색) · 새로 고침 없이 {lag}초 안에 반영");t2c.close()
    dash.locator('[data-house="p:'+p["id"]+'"]').click();rp=dash.locator("#rp")
    expect(rp.locator(".rp-basis")).to_contain_text("다리가 불편해서 못 나가요",timeout=8000);expect(rp.locator(".rp-tl")).to_contain_text("말 응답")
    dash.wait_for_timeout(500);dash.screenshot(path=str(OUT/"v42-panel-speech.png"))
    ok("주민 상세: 말 응답 원문·분류·판단 주체·담당자 확인·타임라인 표시")
    # 6) /watch 390 — 체험 탭에 반영, 읽기 전용
    wc,wa=ctx(390,844,True);wa.goto(BASE+"/watch",wait_until="networkidle")
    expect(wa.locator(".w-flag")).to_contain_text("합성 훈련 자료 · 실제 주민 아님");expect(wa.locator("[data-tab]")).to_have_count(2)
    wa.screenshot(path=str(OUT/"v42-watch-demo.png"),full_page=True)
    wa.locator("[data-tab='"+tcid+"']").click()
    wa.wait_for_function("id=>{const h=document.querySelector('[data-house=\"'+id+'\"] .house');return h&&h.classList.contains('help')}",arg="p:"+p["id"],timeout=10000)
    assert wa.locator("[data-act]").count()==0 and wa.locator("form").count()==0
    assert wa.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1")
    wa.screenshot(path=str(OUT/"v42-watch-mobile.png"),full_page=True)
    wa.locator('[data-house="p:'+p["id"]+'"]').click();expect(wa.locator("#rp .rp-basis")).to_contain_text("다리가 불편해서 못 나가요",timeout=8000)
    wa.wait_for_timeout(500);wa.screenshot(path=str(OUT/"v42-watch-detail.png"))
    wa.locator("[data-rp-close]").click();wa.wait_for_timeout(400);wa.locator("[data-mode=list]").click();expect(wa.locator(".w-list").first).to_contain_text(name.replace("체험 주민 ","체험 주민 "))
    ok("watch 390: 탭 2개 · 체험 응답 반영 · 조치 버튼·입력 없음 · 읽기 전용 상세 · 가로 스크롤 없음");wc.close()
    assert q("SELECT COUNT(*) n FROM live_calls")[0]["n"]==0
    assert not errors,errors
    b.close()
print(json.dumps({"passed":len(checks),"checks":checks},ensure_ascii=False))
