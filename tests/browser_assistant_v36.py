"""v3.6.0 AI 도우미 card on the 상황판, real local model on an isolated DB copy (EVAC_BASE + EVAC_TEST_DB). No production jobs."""
import json,os,re,sqlite3,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];checks=[];errors=[];OUT=ROOT/"evidence"
BASE=os.environ.get("EVAC_BASE","http://127.0.0.1:8127");DBP=os.environ["EVAC_TEST_DB"];CID="cmp_7671e578afec3e7c"
assert "8126" not in BASE
def ok(s):checks.append(s);print(s,flush=True)
TABLES=("campaigns","participants","jobs","events","conflicts","agent_jobs","live_calls")
def counts():
    with sqlite3.connect(DBP) as c:return {t:c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
def camp():
    with sqlite3.connect(DBP) as c:return c.execute("SELECT status,message,approved_by FROM campaigns WHERE id=?",(CID,)).fetchone()
lat={}
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
    page=b.new_page(viewport={"width":1440,"height":900},timezone_id="Asia/Seoul");page.on("pageerror",lambda e:errors.append(str(e)))
    before=counts();c0=camp()
    page.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle")
    card=page.locator("#ai-card");expect(card).to_be_visible()
    expect(card.locator(".ai-label")).to_have_text("AI 초안·추천 — 담당자 확인 필요")
    ok("AI 도우미 card on 상황판 with label 'AI 초안·추천 — 담당자 확인 필요'")
    for kind in ("briefing","priority","draft"):
        t=time.time();card.locator('[data-ai="'+kind+'"]').click()
        panel=card.locator('[data-ai-panel="'+kind+'"]')
        expect(panel.locator(".ai-meta")).to_contain_text(re.compile("✦ AI 작성|▣ 규칙 기반"),timeout=90000)
        lat[kind]=round(time.time()-t,1)
        meta=panel.locator(".ai-meta").inner_text();assert ("AI 작성" in meta) or ("규칙 기반" in meta),meta
        lat[kind+"_source"]="AI" if "AI 작성" in meta else "RULE"
    tiles={k:int(page.locator('[data-count="'+k+'"]').inner_text()) for k in ("all","RESPONDED","UNANSWERED","HELP","ARRIVED")}
    brief=card.locator('[data-ai-panel="briefing"] .ai-list').inner_text()
    assert "대상 "+str(tiles["all"])+"명" in brief and "도움 요청 "+str(tiles["HELP"])+"명" in brief
    ok("AI 상황 브리핑 numbers match tiles/DB (대상 "+str(tiles["all"])+", 도움 요청 "+str(tiles["HELP"])+") · "+lat["briefing_source"])
    pr=card.locator('[data-ai-panel="priority"]')
    first=pr.locator(".prio-list li").first;expect(first.locator(".fac").first).to_contain_text("도움 요청 +100")
    expect(pr).to_contain_text("자동 배정하지 않습니다");assert "99시간" not in pr.inner_text() and "하루 이상 경과" in pr.inner_text()
    ok("확인 우선순위 추천 shows rule factors/points and per-person reason; no auto-assign · "+lat["priority_source"])
    dr=card.locator('[data-ai-panel="draft"]');assert "하시면 도움이 필요하시면" not in dr.inner_text();expect(dr).to_contain_text("1번");expect(dr).to_contain_text("2번");expect(dr).to_contain_text("자동으로 쓰이지 않습니다")
    ok("안내 문안 초안 (전화+문자) shown as draft, never auto-applied · "+lat["draft_source"])
    card.locator(".ai-intent summary").click();card.locator("#ai-text").fill("다리를 다쳐서 혼자서는 못 나가요")
    t=time.time();card.locator("form[data-ai-form] button").click()
    expect(card.locator(".intent-out")).to_be_visible(timeout=90000)
    expect(card.locator(".ai-intent .ai-meta")).to_contain_text(re.compile("✦ AI 작성|▣ 규칙 기반"),timeout=90000);lat["intent"]=round(time.time()-t,1)
    expect(card.locator(".intent-out")).to_contain_text("키워드 규칙");expect(card.locator(".intent-out")).to_contain_text("도움 필요")
    ok("응답 의도 분류(시험용 입력) shows AI and keyword-rule result; text not stored")
    assert counts()==before and camp()==c0,(counts(),before)
    with sqlite3.connect(DBP) as c:
        n=c.execute("SELECT COUNT(*) FROM assistant_runs WHERE campaign_id=?",(CID,)).fetchone()[0]
        dump=" ".join(str(r) for r in c.execute("SELECT * FROM assistant_runs"))
    assert n>=4 and "다리를 다쳐서" not in dump
    ok("no state change: campaigns/participants/jobs/events/agent_jobs/live_calls unchanged; only assistant_runs log ("+str(n)+")")
    page.screenshot(path=str(OUT/"v361-dashboard-ai-desktop.png"),full_page=True)
    card.screenshot(path=str(OUT/"v361-ai-card-desktop.png"))
    page.select_option("#role","helper");page.wait_for_timeout(1200)
    expect(page.locator("#ai-card")).to_contain_text("조력자 역할에서는")
    page.select_option("#role","operator");page.wait_for_timeout(1200)
    ok("조력자 역할에서는 AI 도우미 비활성")
    m=b.new_page(viewport={"width":390,"height":844},timezone_id="Asia/Seoul");m.on("pageerror",lambda e:errors.append(str(e)))
    m.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle");m.wait_for_timeout(1000)
    expect(m.locator("#ai-card [data-ai-panel=briefing] .ai-list")).to_be_visible()
    assert m.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    m.locator("#ai-card").screenshot(path=str(OUT/"v361-ai-card-mobile.png"));m.screenshot(path=str(OUT/"v361-dashboard-ai-mobile.png"),full_page=True)
    ok("390px mobile: AI card readable without horizontal scroll; results persist after reload")
    assert not errors,errors
    b.close()
(OUT/"v361-assistant-ui.json").write_text(json.dumps({"checks":checks,"js_errors":errors,"latency_seconds_ui":lat,"server":"isolated copy (no production jobs)"},ensure_ascii=False,indent=2))
print(json.dumps({"passed":len(checks),"latency":lat},ensure_ascii=False))
