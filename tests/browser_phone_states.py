"""UI state fixtures only. Never calls a telephone provider or changes production call records."""
import os as _evac_os;BASE=_evac_os.environ.get("EVAC_BASE","http://127.0.0.1:8126")
import json,copy
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];cid=json.loads((ROOT/"evidence/v3-case.json").read_text())["id"]
checks=[];errors=[];call_state={"status":None};requests=[]
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
 page=b.new_page(viewport={"width":1440,"height":1000});page.on("pageerror",lambda e:errors.append(str(e)))
 page.goto(BASE+"/workspace",wait_until="networkidle")
 def mocked(route):
  req=route.request
  if req.method=="GET":
   response=route.fetch();d=response.json()
   d["integration"]["phone_state"]="READY";d["integration"]["missing"]=[];d["calls_locked"]=False
   d["analysis"]=[{"id":"fixture-ai","status":"COMPLETE","result_json":json.dumps({"summary":"전화 UI 상태 검사 자료","next_action":"실제 발신이 아닌 UI 검사입니다.","needs_human":True}),"created_at":"2026-10-12T00:00:00Z","finished_at":"2026-10-12T00:00:00Z","model":"UI fixture","tokens":0,"duration":0}]
   d["calls"]=[] if not call_state["status"] else [{"id":"fixture-call","recipient_mask":"010-****-0000","status":call_state["status"],"outcome":"HELP_REQUESTED" if call_state["status"]=="completed" else "UNCONFIRMED","created_at":"2026-10-12T00:00:00Z","updated_at":"2026-10-12T00:00:00Z","cancel_requested":0}]
   route.fulfill(response=response,json=d)
  else:route.continue_()
 page.route("**/api/workspaces/"+cid,mocked)
 def start(route):
  requests.append({"path":route.request.url,"body":route.request.post_data_json})
  call_state["status"]="in-progress";route.fulfill(json={"id":"fixture-call","status":"queued"})
 def cancel(route):
  requests.append({"path":route.request.url});call_state["status"]="completed";route.fulfill(json={"ok":True})
 page.route("**/api/workspaces/"+cid+"/calls",start)
 page.route("**/api/workspaces/"+cid+"/calls/fixture-call/cancel",cancel)
 page.goto(BASE+"/workspace#"+cid,wait_until="networkidle")
 expect(page.locator("[data-w=call-review]")).to_be_enabled()
 page.locator("[data-w=call-review]").click()
 page.locator("[data-w=call-send]").click()
 expect(page.locator("#dialog-error")).to_contain_text("확인")
 page.locator("#call-check").check();page.locator("[data-w=call-send]").click()
 expect(page.locator(".call-item")).to_contain_text("통화 중")
 assert requests[0]["body"]["acknowledge"] is True and requests[0]["body"]["request_key"]
 checks.append("review gate and task-scoped phone request")
 page.locator("[data-w=stop-call]").click()
 expect(page.locator(".call-item")).to_contain_text("통화 종료")
 expect(page.locator(".call-item")).to_contain_text("도움 요청")
 assert requests[-1]["path"].endswith("/"+cid+"/calls/fixture-call/cancel")
 checks.append("stop action and outcome update in same result panel")
 assert page.url.endswith(cid);assert not errors,errors
 checks.append("phone action never navigates away from workspace")
 b.close()
(ROOT/"evidence/v3-phone-ui-fixtures.json").write_text(json.dumps({"fixture_only":True,"real_call_made":False,"checks":checks,"js_errors":errors},ensure_ascii=False,indent=2))
print(json.dumps({"passed":len(checks),"fixture_only":True}))
