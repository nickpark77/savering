import json,sqlite3,subprocess,time,os
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
os.chdir(root)
b=json.loads((root/"evidence/browser.json").read_text())
cid=b["campaign_id"]
target=root/"data/backups/release-check.sqlite3"
with sqlite3.connect(root/"data/evac.sqlite3") as con,sqlite3.connect(target) as dest:
    con.backup(dest)
c=httpx.Client(base_url="http://127.0.0.1:8126",trust_env=False)
r=c.post("/api/demo-login",headers={"X-Demo-Login":"synthetic"},json={"role":"operator"});r.raise_for_status()
c.headers["X-CSRF-Token"]=r.json()["csrf"]
before=c.get("/api/campaigns/"+cid).json()
subprocess.run(["systemctl","--user","restart","evac-checkcall.service"],check=True)
for _ in range(25):
    try:
        health=c.get("/api/health").json()
        if health["worker"]["last_tick"]:break
    except httpx.HTTPError:pass
    time.sleep(.3)
after=c.get("/api/campaigns/"+cid).json()
assert before["people"]==after["people"]
assert before["counts"]==after["counts"]
assert health["worker"]["error"] is None and health["worker"]["last_tick"]
restore=root/"_tmp/restore-check.sqlite3"
with sqlite3.connect(target) as backup,sqlite3.connect(restore) as dest:
    backup.backup(dest)
    assert dest.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    assert dest.execute("SELECT COUNT(*) FROM participants WHERE campaign_id=?",(cid,)).fetchone()[0]==40
checked=["service_restart_preserves_states","worker_healthy_after_restart","sqlite_backup_restored_and_integrity_ok"]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1512,"height":1050},device_scale_factor=1)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(b["url"],wait_until="networkidle")
    expect(page.locator(".work-heading")).to_contain_text("가람마을")
    for role in ["field","operator","approver","operator"]:
        with page.expect_response("**/api/demo-login"):
            page.locator("#role").select_option(role)
        page.wait_for_timeout(350)
    page.wait_for_timeout(2300)
    expect(page.locator("#connection")).not_to_be_visible()
    expect(page.locator(".steps li").last).not_to_have_class("done")
    expect(page.locator(".steps li").last).to_contain_text("1/40명")
    checked.extend(["role_switch_poll_race_no_warning","partial_arrivals_not_marked_complete"])
    page.screenshot(path=str(root/"evidence/workspace-desktop.png"),full_page=True)
    page.get_by_role("button",name="새 확인콜",exact=True).click()
    page.locator("#request").fill("주민 80명 합성훈련")
    page.get_by_role("button",name="훈련 설정",exact=False).click()
    page.locator("#title-input").fill("입력·CSV 검증용 합성훈련")
    page.get_by_role("button",name="확인콜 준비").click()
    expect(page.locator(".metric").first).to_contain_text("80")
    temporary=page.url.split("#")[1]
    checked.append("request_80_people_matches_generated_roster")
    page.get_by_role("button",name="합성명단 CSV 가져오기").click()
    csv="대상자,연락처식별자,권역,지원정보\n훈련주민 001,SIM-0001,훈련 가람마을,보행 지원\n훈련주민 002,SIM-0001,훈련 가람마을,\n"
    page.locator("#roster-file").set_input_files({"name":"roster.csv","mimeType":"text/csv","buffer":csv.encode("utf-8")})
    expect(page.locator("#detail")).not_to_be_visible()
    expect(page.locator(".metric").first).to_contain_text("2")
    checked.append("browser_csv_import_validated_and_persisted")
    page.get_by_role("button",name="안내문 수정",exact=True).click()
    page.locator("#edit-message").fill("[모의훈련] 변경 문안입니다. 대피 시작은 1번, 도움 요청은 2번입니다.")
    page.get_by_role("button",name="저장·재승인 요청").click()
    expect(page.locator("#detail")).not_to_be_visible()
    checked.append("browser_revision_saved")
    page.goto(b["url"],wait_until="networkidle")
    expect(page.locator(".work-heading")).to_contain_text("가람마을")
    page.set_viewport_size({"width":390,"height":844})
    expect(page.get_by_role("button",name="결과 보기",exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(root/"evidence/workspace-mobile.png"),full_page=True)
    page.get_by_role("button",name="새 확인콜",exact=True).click()
    page.screenshot(path=str(root/"evidence/home-mobile.png"),full_page=True)
    page.set_viewport_size({"width":1512,"height":1050})
    page.screenshot(path=str(root/"evidence/home-desktop.png"),full_page=True)
    assert not errors,errors
    checked.append("final_desktop_mobile_and_js_error_checks")
    browser.close()
with sqlite3.connect(root/"data/evac.sqlite3") as con:
    # Remove only the temporary campaign created immediately above.
    for table in ("conflicts","events","jobs","participants"):con.execute(f"DELETE FROM {table} WHERE campaign_id=?",(temporary,))
    con.execute("DELETE FROM campaigns WHERE id=?",(temporary,))
    con.commit()
(root/"evidence/operations.json").write_text(json.dumps({"status":"PASS","checks":checked,"count":len(checked),"final_counts":after["counts"],"health":health},ensure_ascii=False,indent=2))
print(json.dumps({"status":"PASS","checks":len(checked),"counts":after["counts"]},ensure_ascii=False))
