"""v3.4.0 browser check: satellite reference panel (FIRMS + GK2A) in the source library (real server + fixture states)."""
import os as _evac_os;BASE=_evac_os.environ.get("EVAC_BASE","http://127.0.0.1:8126")
import json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];checks=[];errors=[]
URL=BASE+"/workspace"
def ok(s):checks.append(s);print(s,flush=True)
def prov(pid,state,count):
    return {"id":pid,"label":"NASA FIRMS 위성 열점" if pid=="NASA_FIRMS" else "천리안2A 산불탐지(기상청, 10분 간격·2km)","cadence":"c","resolution":"r",
            "state":state,"count":count,"items":[],"newest_acquired_at_kst":None,"data_age_minutes":None,"cache_age_minutes":None,"regions":{},"refresh_error":None}
def fixture(state):
    base={"state":state,"reference_only":True,"usable_for_dispatch":False,"count":0,"items":[],"days":1,
      "notice":"위성 열점은 참고 정보입니다. 공장·소각 등 오탐이 있고 관측 지연이 있습니다. 발신 근거로 쓰지 않으며 담당자가 공식 상황을 확인해 권역을 승인합니다.",
      "empty_notice":"자료 없음 ≠ 안전. 탐지 0건이나 조회 실패는 산불이 없다는 뜻이 아닙니다(관측 공백·구름·소규모 화재 미탐지).",
      "newest_acquired_at_kst":None,"fetched_at_kst":None,"refresh_error":"TIMEOUT" if state=="FETCH_FAILED" else None,
      "satellites":{},"regions":{},"providers":[prov("NASA_FIRMS",state,0),prov("KMA_GK2A_FF",state,0)],"limitations":[],
      "source_meta":{"name":"NASA FIRMS","license":"public","acknowledgement":"FIRMS"},
      "fire_risk":{"id":"KMA_GK2A_FR","label":"천리안2A 산불위험도","caption":"상대값 · 등급 기준 미정 · 사전 점검 참고(발신 아님)","note":"n","state":"OK_EMPTY" if state=="OK_EMPTY" else state,
        "valid_cells":0,"distribution":{"p50":None,"p90":None,"max":None},"top_regions_by_p90":[],"point":None,"base_time_kst":None,"data_age_minutes":None,"fetched_at_kst":None,"refresh_error":None}}
    return lambda route:route.fulfill(status=200,content_type="application/json",body=json.dumps(base,ensure_ascii=False))
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
    page=b.new_page(viewport={"width":1440,"height":1000},timezone_id="Asia/Seoul")
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(URL+"#sources",wait_until="networkidle")
    expect(page.locator("h1")).to_have_text("데이터 자료실")
    panel=page.locator("#sat-panel .sat-panel")
    expect(panel.locator("h3")).to_contain_text("위성 열점 · FIRMS",timeout=60000)
    live=page.evaluate("fetch('/api/satellite-hotspots').then(r=>r.json())")
    g=[x for x in live["providers"] if x["id"]=="KMA_GK2A_FF"][0];f=[x for x in live["providers"] if x["id"]=="NASA_FIRMS"][0]
    text=panel.inner_text()
    assert "FIRMS "+str(f["count"])+"건" in text and "천리안2A "+str(g["count"])+"건" in text,text
    assert "발신 근거로 쓰지 않으며" in text and "(KST)" in text
    gk=panel.locator("[data-source=KMA_GK2A_FF]")
    expect(gk.locator("h4")).to_contain_text("천리안2A 산불탐지(기상청, 10분 간격·2km)")
    if g["state"] in ("OK_WITH_DETECTIONS","OK_EMPTY","STALE"):expect(gk).to_contain_text("(KST)")
    fr=panel.locator("[data-source=KMA_GK2A_FR]");frd=live["fire_risk"]
    expect(fr).to_contain_text("산불위험도(참고)");expect(fr).to_contain_text("상대값 · 등급 기준 미정 · 사전 점검 참고(발신 아님)")
    expect(fr).to_contain_text("기준시각")
    if frd["state"] in ("OK","STALE"):
        expect(fr).to_contain_text("p90 "+str(frd["distribution"]["p90"]));expect(fr).to_contain_text("상위 권역")
    for word in ["안전 등급","위험 등급:","고위험","저위험","매우 위험"]:assert word not in fr.inner_text(),word
    assert "위험 없음" not in text and "안전합니다" not in text
    assert "신뢰도 l " not in text and "신뢰도 n " not in text and "신뢰도 h " not in text   # confidence shown as 높음/보통/낮음
    assert page.locator(".history-view .output-paper:not(.sat-panel)").count()==3
    page.screenshot(path=str(ROOT/"evidence/v34-satellite-desktop.png"),full_page=True)
    ok("real server: FIRMS "+f["state"]+" "+str(f["count"])+" + GK2A "+g["state"]+" "+str(g["count"])+" + FR "+frd["state"]+" p90 "+str((frd["distribution"] or {}).get("p90"))+" with KST time, freshness, notice, relative-value label")
    panel.locator("details summary").click()
    expect(panel.locator("details")).to_contain_text("NASA FIRMS");expect(panel.locator("details")).to_contain_text("obs=ff")
    ok("source, licence, acknowledgement, limits visible")
    page.get_by_role("button",name="작업으로 돌아가기",exact=True).click()
    expect(page.locator("#request,#caseView").first).to_be_visible()
    ok("existing return navigation unaffected")
    page.set_viewport_size({"width":390,"height":844})
    page.goto(URL+"#sources",wait_until="networkidle")
    expect(page.locator("#sat-panel .sat-panel h3")).to_contain_text("위성 열점",timeout=30000)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    page.screenshot(path=str(ROOT/"evidence/v34-satellite-mobile.png"),full_page=True)
    ok("390px mobile: panel fits without horizontal scroll")
    page.set_viewport_size({"width":1280,"height":900})
    for state in ["OK_EMPTY","FETCH_FAILED","NO_KEY"]:
        page.unroute("**/api/satellite-hotspots*")
        page.route("**/api/satellite-hotspots*",fixture(state))
        page.reload(wait_until="networkidle")
        t=page.locator("#sat-panel .sat-panel");expect(t.locator("h3")).to_contain_text("FIRMS 0건 · 천리안2A 0건")
        for pid in ["NASA_FIRMS","KMA_GK2A_FF","KMA_GK2A_FR"]:expect(t.locator("[data-source="+pid+"]")).to_contain_text("자료 없음 ≠ 안전")
        assert "위험 없음" not in t.inner_text() and "안전합니다" not in t.inner_text()
        if state=="OK_EMPTY":page.screenshot(path=str(ROOT/"evidence/v34-satellite-empty-fixture.png"),full_page=True)
        ok("fixture_only "+state+": both sources show 자료 없음 ≠ 안전, never 안전/위험 없음")
    page.unroute("**/api/satellite-hotspots*")
    page.route("**/api/satellite-hotspots*",lambda r:r.fulfill(status=500,content_type="application/json",body="{}"))
    page.reload(wait_until="networkidle")
    expect(page.locator("#sat-panel")).to_contain_text("조회 실패");expect(page.locator("#sat-panel")).to_contain_text("자료 없음 ≠ 안전")
    ok("fixture_only HTTP 500: failure panel, not safety claim")
    assert not errors,errors
    b.close()
(ROOT/"evidence/v34-satellite-ui.json").write_text(json.dumps({"checks":checks,"js_errors":errors,"live":{"firms":[f["state"],f["count"]],"gk2a":[g["state"],g["count"]],"fire_risk":[frd["state"],frd["base_time_kst"],frd["distribution"]]},"fixture_states_are_fixture_only":True},ensure_ascii=False,indent=2))
print(json.dumps({"passed":len(checks)}))
