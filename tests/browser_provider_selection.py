import os as _evac_os;BASE=_evac_os.environ.get("EVAC_BASE","http://127.0.0.1:8126")
import json,sqlite3
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1];checks=[];errors=[]
base=BASE;cid=json.loads((root/"evidence/v3-case.json").read_text())["id"]
with httpx.Client(base_url=base,trust_env=False) as h:
 h.post("/api/demo-login",headers={"X-Demo-Login":"synthetic"},json={"role":"operator"}).raise_for_status()
 d=h.get("/api/integrations").json();s=d["selection"]
 assert h.get("/api/health").json()["version"]=="3.9.2"
 assert d["provider"] is None and d["phone_state"]=="WAITING_SUPPORTED_PROVIDER"
 assert s["selection"]["csp"]=="NHN_CLOUD" and s["status"]=="NHN_BASED_LINE_PENDING" and s["selection"]["phone_line"]["status"]=="UNDECIDED" and not s["ready_for_calls"]
 assert h.get("/api/integrations/selection/export").json()["decision_id"]==s["decision_id"]
 checks.append("live selection API and download reflect NHN-based plan with undecided line; phone remains blocked")
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
 page=b.new_page(viewport={"width":1440,"height":1000},timezone_id="Asia/Seoul")
 page.on("pageerror",lambda e:errors.append(str(e)))
 page.goto(base+"/workspace#"+cid,wait_until="networkidle")
 expect(page.locator("[data-w=call-review]")).to_be_disabled()
 expect(page.locator(".next-action")).to_contain_text("NHN Cloud 기반 · 전화 회선 미정")
 checks.append("selected plan appears within current workspace and does not enable dispatch")
 page.get_by_role("button",name="연결 설정 열기",exact=True).click()
 expect(page.locator("#setting-status")).to_contain_text("NHN 승인·전화 회선 대기")
 expect(page.locator("#provider-selection")).to_contain_text("현재 분석: 로컬 AI")
 expect(page.locator("[data-w=preflight]")).to_be_disabled()
 assert page.locator('a[href*="twilio"]').count()==0
 page.screenshot(path=str(root/"evidence/v342-provider-desktop.png"),full_page=True)
 checks.append("desktop shows current local AI, selected services and confirmed support separately")
 page.get_by_text("연결 전에 확인할 조건 7개",exact=True).click()
 expect(page.locator("#provider-selection")).to_contain_text("확인 대기 · ⑦ 실통화·재난 용도")
 page.get_by_text("회선 후보·대안 비교",exact=True).click()
 expect(page.locator("#provider-selection")).to_contain_text("CSP 변경 승인 시 대안")
 expect(page.locator("#provider-selection")).to_contain_text("전화 회선 1순위")
 expect(page.locator("#provider-selection")).to_contain_text("12월 초")
 page.get_by_text("이전 결정 기록",exact=True).click()
 expect(page.locator("#provider-selection")).to_contain_text("대체됨")
 expect(page.locator("#provider-selection")).to_contain_text("고급형 G 보이스봇")
 page.get_by_text("연동 계획·확인 조건 받기",exact=True).scroll_into_view_if_needed()
 with page.expect_download() as dl:page.get_by_text("연동 계획·확인 조건 받기",exact=True).click()
 dest=root/"_tmp/provider-ui-download.json";dl.value.save_as(dest)
 assert json.loads(dest.read_text())==s
 checks.append("conditions, alternatives and downloaded source-backed decision are accessible")
 page.set_viewport_size({"width":390,"height":844})
 page.locator("#settings .dialog-body").evaluate("(e)=>e.scrollTop=0")
 assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
 expect(page.locator("#settings")).to_be_visible()
 page.screenshot(path=str(root/"evidence/v342-provider-mobile.png"),full_page=True)
 checks.append("mobile settings have no horizontal overflow")
 page.get_by_role("button",name="설정 닫기",exact=True).click()
 assert page.url.endswith(cid)
 assert not errors,errors;b.close()
with sqlite3.connect(root/"data/evac.sqlite3") as db:
 calls=db.execute("SELECT COUNT(*) FROM live_calls").fetchone()[0]
 assert calls==0
checks.append("same workspace restored; real calls remain zero")
(root/"evidence/v342-provider-ui.json").write_text(json.dumps({"status":"PASS","checks":checks,"js_errors":errors,"real_calls":calls},ensure_ascii=False,indent=2))
print(json.dumps({"passed":len(checks),"real_calls":calls}))
