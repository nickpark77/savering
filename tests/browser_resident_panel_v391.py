"""v3.9.1 상황판 집 격자: 3묶음 구분·툴팁·접근성, 집 클릭/Enter → 주민 상세 패널, 패널에서 조력자 배정(기존 API).
Runs against an isolated server on a DB copy (EVAC_BASE + EVAC_TEST_DB); mutations happen only in the copy."""
import json,os,sqlite3
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"evidence";checks=[];errors=[]
BASE=os.environ.get("EVAC_BASE","http://127.0.0.1:8127");DBP=os.environ["EVAC_TEST_DB"]
CID=os.environ.get("EVAC_DASH_CAMPAIGN","cmp_7671e578afec3e7c")
assert "8126" not in BASE and "saver.jinusinter.com" not in BASE,"must not run against the production service"
def ok(s):checks.append(s);print(s,flush=True)
def rows(sql,*a):
    with sqlite3.connect(DBP) as c:c.row_factory=sqlite3.Row;return c.execute(sql,a).fetchall()
def state(p):
    if p["evacuation"]=="ARRIVAL_CONFIRMED":return "done"
    if p["support"] in ("REQUESTED","ASSIGNED","ACCEPTED","DECLINED"):return "help"
    if p["contact"] in ("NO_ANSWER","FAILED"):return "none"
    if p["contact"]=="RESPONDED":return "go" if p["evacuation"]=="DEPARTED" else "etc"
    return "wait"
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
    page=b.new_page(viewport={"width":1440,"height":900},timezone_id="Asia/Seoul",reduced_motion="reduce")
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle")
    ppl=rows("SELECT * FROM participants WHERE campaign_id=?",CID)
    want={};[want.__setitem__(state(p),want.get(state(p),0)+1) for p in ppl]
    got=page.evaluate("()=>{const c={};document.querySelectorAll('.house-btn svg').forEach(s=>{c[s.dataset.state]=(c[s.dataset.state]||0)+1});return c}")
    assert got==want,(got,want)
    grp=page.locator(".legend.groups .grp-h b").all_inner_texts();assert sum(int(x) for x in grp)==len(ppl),grp
    expect(page.locator(".legend.groups")).to_contain_text("조치 필요");expect(page.locator(".legend.groups")).to_contain_text("대피 중")
    expect(page.locator(".legend-note")).to_contain_text("도착 확인은 대피 시작보다")
    ok("house states equal DB per resident "+json.dumps(got)+"; legend groups sum to "+str(len(ppl)))
    hb=page.locator(".house-btn");assert hb.count()==len(ppl)
    assert all(x and "상세 보기" in x for x in hb.evaluate_all("l=>l.map(b=>b.getAttribute('aria-label'))"))
    assert all(x for x in hb.evaluate_all("l=>l.map(b=>b.getAttribute('title'))"))
    assert page.locator(".house-btn svg.help .bdg-act").count()==want.get("help",0)
    ok("every house is a button with aria-label and tooltip; 조치 필요 houses carry the ! badge")
    tgt=next(p for p in ppl if state(p)=="none" and p["support"]=="NONE" and p["conflict"]==0)
    btn=page.locator('[data-house="'+tgt["id"]+'"]');btn.focus();page.keyboard.press("Enter")
    rp=page.locator("#rp");expect(rp).to_be_visible();expect(page.locator("#rp-title")).to_have_text(tgt["label"])
    expect(rp).to_contain_text("조치 필요");expect(rp).to_contain_text("통화 이력");expect(rp.locator(".rp-list").first).to_be_visible()
    assert rp.locator("[data-act=retry-person]").count()==1   # v3.9.2: 주민 단위 재확인 전화(모의)
    page.screenshot(path=str(OUT/"v391-panel-desktop.png"))
    ok("Enter on an unanswered house opens the resident panel (label, group, call history) with the per-resident 재확인 전화(모의) button")
    page.select_option("#role","approver");page.wait_for_timeout(800)
    expect(rp.locator("[data-act=assign]")).to_be_disabled();expect(rp.locator(".rp-why")).to_contain_text("운영 담당자·현장 확인자")
    ok("approver: 조력자 배정 disabled with a visible reason")
    page.select_option("#role","operator");page.wait_for_timeout(800)
    rp.locator("[data-act=assign]").click();rp.locator("form[data-form=assign] button[type=submit]").click()
    expect(rp.locator(".rp-axes")).not_to_contain_text("배정 전",timeout=10000)
    r=rows("SELECT support,helper_id FROM participants WHERE id=?",tgt["id"])[0];assert r["support"]=="ASSIGNED" and r["helper_id"],dict(r)
    expect(rp.locator(".rp-list").last).to_contain_text("조력자 배정")
    page.screenshot(path=str(OUT/"v391-panel-assigned.png"))
    ok("조력자 배정 from the panel via the existing endpoint: DB ASSIGNED, panel shows helper and the record")
    page.keyboard.press("Escape");expect(rp).to_be_hidden()
    ok("Escape closes the panel")
    m=b.new_page(viewport={"width":390,"height":844},timezone_id="Asia/Seoul",reduced_motion="reduce");m.on("pageerror",lambda e:errors.append(str(e)))
    m.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle");m.locator(".house-btn").first.click()
    expect(m.locator("#rp")).to_be_visible();m.wait_for_timeout(400)
    assert m.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    box=m.locator("#rp").bounding_box();assert box["y"]>100 and box["width"]<=391,box
    m.screenshot(path=str(OUT/"v391-panel-mobile.png"))
    ok("390px: bottom sheet, no horizontal scroll")
    assert not errors,errors
    b.close()
print(json.dumps({"passed":len(checks)}))
