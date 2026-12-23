import json,re
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
checks=[];errors=[]
with sync_playwright() as p:
 browser=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
 page=browser.new_page(viewport={"width":1512,"height":1080},timezone_id="Asia/Seoul")
 page.on("pageerror",lambda e:errors.append(str(e)))
 page.goto("http://127.0.0.1:8126",wait_until="networkidle")
 page.get_by_role("link",name="AI · 전화 연동",exact=True).click()
 expect(page.locator("#agent-state")).to_have_text("관리 중")
 expect(page.locator("#jobs")).to_contain_text("분석 완료")
 expect(page.locator("#phone-state")).to_have_text("계정 연결 대기")
 checks+=["real AI completion displayed","supervisor live heartbeat","truthful telephone prerequisites"]
 expect(page.locator("#recipient")).to_have_text("010-****-7298")
 page.locator("#access").fill((ROOT/"data/secrets/live-access.key").read_text().strip())
 page.get_by_role("button",name="잠금 해제",exact=True).click()
 expect(page.locator("#live-controls")).to_be_visible()
 expect(page.locator("#call")).to_be_disabled()
 page.locator("#preflight").click()
 expect(page.locator("#alert")).to_contain_text("설정이 필요")
 checks+=["private owner authentication","unconfigured phone dispatch blocked"]
 page.reload(wait_until="networkidle");expect(page.locator("#live-controls")).to_be_visible()
 checks.append("owner session survives reload")
 assert not re.search(r"010[- ]?\d{4}[- ]?\d{4}",page.locator("body").inner_text())
 page.screenshot(path=str(ROOT/"evidence/v2-live-desktop.png"),full_page=True)
 page.set_viewport_size({"width":390,"height":844});page.reload(wait_until="networkidle")
 assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
 expect(page.locator("#recipient")).to_be_visible()
 page.screenshot(path=str(ROOT/"evidence/v2-live-mobile.png"),full_page=True)
 checks+=["phone masked","mobile no horizontal overflow"]
 assert not errors,errors
 browser.close()
(ROOT/"evidence/v2-browser.json").write_text(json.dumps({"checks":checks,"js_errors":errors,"phone_call_made":False},ensure_ascii=False,indent=2))
print(json.dumps({"passed":len(checks),"js_errors":errors}))
