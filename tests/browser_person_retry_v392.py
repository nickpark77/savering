"""v3.9.2 주민 상세 패널의 「재확인 전화(모의)」 — isolated server on a DB copy only (EVAC_BASE + EVAC_TEST_DB).
The copy's approval window is reopened so the existing approval rule passes; production is never touched."""
import json,os,sqlite3
from datetime import datetime,timezone,timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/"evidence";checks=[];errors=[]
BASE=os.environ.get("EVAC_BASE","http://127.0.0.1:8127");DBP=os.environ["EVAC_TEST_DB"]
CID=os.environ.get("EVAC_DASH_CAMPAIGN","cmp_7671e578afec3e7c")
assert "8126" not in BASE and "saver.jinusinter.com" not in BASE
def ok(s):checks.append(s);print(s,flush=True)
def q(sql,*a):
    with sqlite3.connect(DBP) as c:c.row_factory=sqlite3.Row;return c.execute(sql,a).fetchall()
with sqlite3.connect(DBP) as c:c.execute("UPDATE campaigns SET expires_at=? WHERE id=?",((datetime.now(timezone.utc)+timedelta(hours=2)).isoformat(),CID))
tgt=q("SELECT p.* FROM participants p WHERE campaign_id=? AND contact IN ('NO_ANSWER','FAILED') AND conflict=0 AND (SELECT COUNT(*) FROM jobs j WHERE j.participant_id=p.id)<2 ORDER BY label LIMIT 1",CID)[0]
before=q("SELECT COUNT(*) n FROM jobs WHERE participant_id=?",tgt["id"])[0]["n"]
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
    page=b.new_page(viewport={"width":1440,"height":900},timezone_id="Asia/Seoul",reduced_motion="reduce");page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle")
    page.select_option("#role","approver");page.wait_for_timeout(800)
    page.locator('[data-house="'+tgt["id"]+'"]').click();rp=page.locator("#rp");expect(rp).to_be_visible()
    expect(rp.locator("[data-act=retry-person]")).to_be_disabled();expect(rp.locator(".rp-why")).to_contain_text("운영 담당자 역할")
    ok("approver: 재확인 전화(모의) disabled with reason")
    page.select_option("#role","operator");page.wait_for_timeout(800)
    btn=rp.locator("[data-act=retry-person]");expect(btn).to_be_enabled();btn.click()
    expect(page.locator("#toast")).to_contain_text("재확인 전화(모의)를 등록했습니다")
    after=q("SELECT COUNT(*) n FROM jobs WHERE participant_id=?",tgt["id"])[0]["n"];assert after==before+1,(before,after)
    ev=q("SELECT * FROM events WHERE participant_id=? AND kind='RETRY_QUEUED'",tgt["id"]);assert ev and ev[-1]["actor"]=="demo-operator"
    ok("operator: retry queued one mock job for this resident only (attempts "+str(before)+"→"+str(after)+") and audited RETRY_QUEUED")
    expect(rp.locator(".rp-list").last).to_contain_text("재확인 전화 등록(모의)",timeout=15000)
    page.wait_for_function("()=>!document.querySelector('#rp .rp-axes').innerText.includes('발신 대기')",timeout=30000)
    p2=q("SELECT contact FROM participants WHERE id=?",tgt["id"])[0]["contact"];assert p2 in ("RESPONDED","NO_ANSWER","FAILED"),p2
    assert q("SELECT COUNT(*) n FROM live_calls")[0]["n"]==0
    page.wait_for_timeout(1500);page.screenshot(path=str(OUT/"v392-panel-retried.png"))
    ok("mock worker processed the call ("+p2+"); panel shows the record; live_calls 0")
    if after>=2 and p2 in ("NO_ANSWER","FAILED"):
        page.wait_for_timeout(500);expect(rp.locator("[data-act=retry-person]")).to_be_disabled();expect(rp.locator(".rp-why")).to_contain_text("2회")
        ok("limit reached: button disabled with 2회 reason")
    assert not errors,errors
    b.close()
print(json.dumps({"passed":len(checks)}))
