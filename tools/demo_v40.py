"""v4.0 시연: 운영 앱에 '통신 두절(3반)' 합성 훈련을 하나 만들어 끝까지 돌리고 화면을 캡처한다(합성 자료만)."""
import json,time,shutil,sys
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
APP=Path(sys.argv[1]);DECK=Path(sys.argv[2])
BASE="http://127.0.0.1:8126";EV=APP/"evidence"
def sess(role):
    h=httpx.Client(base_url=BASE,timeout=20,trust_env=False)
    r=h.post("/api/demo-login",json={"role":role},headers={"X-Demo-Login":"synthetic"});r.raise_for_status()
    h.headers["X-CSRF-Token"]=r.json()["csrf"];h.headers["Origin"]=BASE;return h
op=sess("operator");ap=sess("approver")
msg="[모의 훈련] 산불 대피 확인 안내입니다. 대피를 시작하셨다면 1번, 도움이 필요하시면 2번을 눌러 주세요. 실제 재난 지시가 아닌 훈련입니다."
r=op.post("/api/campaigns",json={"title":"산불 대피 합성 훈련 · 통신 두절(3반) 시연","count":40,"scenario":"OUTAGE","message":msg});r.raise_for_status();cid=r.json()["id"]
ap.post(f"/api/campaigns/{cid}/approve").raise_for_status()
op.post(f"/api/campaigns/{cid}/dispatch").raise_for_status()
for _ in range(120):
    d=op.get(f"/api/dashboard/{cid}").json()
    if d["campaign"]["status"]=="COMPLETE":break
    time.sleep(1)
summary={"campaign":cid,"status":d["campaign"]["status"],"outages":d["outages"],"tiles":d["tiles"],
         "top10":[p["priority"] for p in d["people"][:10]],"principles":len(d["principles"])}
print(json.dumps(summary,ensure_ascii=False))
errors=[]
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
    pg=b.new_page(viewport={"width":1440,"height":900},timezone_id="Asia/Seoul",reduced_motion="reduce",device_scale_factor=2)
    pg.on("pageerror",lambda e:errors.append(str(e)))
    pg.goto(BASE+"/dashboard?c="+cid+"#dashboard",wait_until="networkidle");pg.wait_for_timeout(1500)
    assert pg.locator("section.outage").count()==1,"outage banner missing"
    pg.screenshot(path=str(EV/"v40-outage-dashboard.png"))
    pg.locator("details.principles").evaluate("e=>e.open=true");pg.wait_for_timeout(300)
    pg.locator("section.summary").screenshot(path=str(EV/"v40-principles.png"))
    pg.locator("section.urgent").screenshot(path=str(EV/"v40-outage-urgent.png"))
    pg.locator("#new-training").click();pg.wait_for_timeout(400)
    assert pg.locator("#nt-dialog[open]").count()==1,"dialog missing"
    pg.screenshot(path=str(EV/"v40-new-training.png"))
    opts=pg.locator("#nt-dialog select option").all_inner_texts()
    b.close()
summary|={"dialog_options":opts,"page_errors":errors}
(EV/"v40-demo.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2))
for n,m in (("v40-outage-dashboard.png","앱_통신두절.png"),("v40-principles.png","앱_판정원칙.png"),("v40-new-training.png","앱_재난유형.png")):
    shutil.copy(EV/n,DECK/m)
print(json.dumps({"dialog_options":opts,"page_errors":errors},ensure_ascii=False))
