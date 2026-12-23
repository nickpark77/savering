import os as _evac_os;BASE=_evac_os.environ.get("EVAC_BASE","http://127.0.0.1:8126")
import json,time,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];checks=[];errors=[]
def ok(s):
 checks.append(s);print(s,flush=True)
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
 page=b.new_page(viewport={"width":1440,"height":1000},timezone_id="Asia/Seoul")
 page.on("pageerror",lambda e:errors.append(str(e)))
 page.goto(BASE+"/workspace",wait_until="networkidle")
 expect(page.locator("#request")).to_be_visible()
 assert page.locator(".hero,.home-hero,.feature-grid").count()==0
 assert page.locator(".sidebar [data-w=agents]").count()==1 and page.locator(".sidebar [data-w=history]").count()==1
 bounds=page.locator("#inputForm").bounding_box()
 assert 250<bounds["y"]<320 and bounds["width"]>=800
 assert page.locator(".brand-symbol").inner_text()=="✳"
 page.screenshot(path=str(ROOT/"evidence/v32-home.png"),full_page=True)
 ok("reference layout: request-first entry, attachment, action, agent/history navigation")
 page.locator("#request").fill("본인 번호로 도움 요청 응답을 확인하는 AI 전화 시험을 준비해 줘. 통화 전후 확인할 일을 정리해 줘.")
 page.locator("#files").set_input_files({"name":"시험메모.txt","mimeType":"text/plain","buffer":"도움 요청은 2번 버튼으로 재확인하고, 응답만으로 현장 도착을 확정하지 않습니다.".encode()})
 expect(page.locator("#attached")).to_contain_text("시험메모.txt")
 if os.environ.get("EVAC_UI_REUSE")=="1":
  old=json.loads((ROOT/"evidence/v3-case.json").read_text())["id"];page.goto(BASE+"/workspace#"+old,wait_until="networkidle")
 else:page.locator("#submitInput").click()
 expect(page.locator("#caseView")).to_be_visible(timeout=20000)
 cid=page.url.split("#")[1];(ROOT/"evidence/v3-case.json").write_text(json.dumps({"id":cid}))
 ok("request and attachment persist into same task")
 page.locator(".request-bubble > summary").click()
 expect(page.locator(".request-bubble")).to_contain_text("시험메모.txt")
 page.locator(".request-bubble > summary").click()
 expect(page.locator("[data-w=call-review]")).to_be_disabled()
 assert page.locator("#main").inner_text().find("Auth Token")==-1
 ok("real-call prerequisites block dispatch inside task; implementation details hidden")
 # This waits for a real Ollama inference, not a fixture response.
 expect(page.locator(".output-paper .tag.success").first).to_have_text("AI 분석 완료",timeout=180000)
 page.screenshot(path=str(ROOT/"evidence/v32-result.png"),full_page=True)
 ok("actual model result completed in the same three-pane workspace")
 pane=page.locator(".conversation-pane").bounding_box();result=page.locator(".preview-pane").bounding_box()
 assert pane["x"]>=220 and result["x"]>pane["x"] and result["width"]>pane["width"]
 assert page.locator(".work-layout").count()==1
 ok("left history / middle request-progress / wider right result")
 page.get_by_role("tab",name="결과 파일",exact=True).click()
 with page.expect_download() as dl:page.get_by_role("link",name="JSON ↓",exact=True).click()
 file=dl.value;dest=ROOT/"_tmp"/"ui-v3-result.json";file.save_as(dest)
 data=json.loads(dest.read_text());assert data["request"].startswith("본인 번호") and data["analysis"][0]["status"]=="COMPLETE"
 assert data["attachments"][0]["name"]=="시험메모.txt" and data["mode"]=="LIVE"
 ok("download contains this task's request, attachment, actual AI result and phone status")
 page.get_by_role("tab",name="근거·검수",exact=True).click()
 expect(page.locator("#result-body")).to_contain_text("시험메모.txt")
 page.get_by_role("tab",name="근거·검수",exact=True).press("Home")
 expect(page.get_by_role("tab",name="미리보기",exact=True)).to_have_attribute("aria-selected","true")
 ok("evidence tab and keyboard tab navigation")
 page.get_by_role("button",name="연결 설정 열기",exact=True).click()
 expect(page.locator("#settings")).to_be_visible()
 page.get_by_text("관리 기능 인증",exact=True).click()
 page.locator("#owner-key").fill((ROOT/"data/secrets/live-access.key").read_text().strip())
 page.get_by_role("button",name="연결 잠금 해제",exact=True).click()
 expect(page.locator("#owner-form")).not_to_be_visible()
 expect(page.get_by_role("button",name="연결 상태 확인",exact=True)).to_be_disabled()
 expect(page.locator("#setting-status")).to_contain_text("NHN 승인·전화 회선 대기")
 page.get_by_role("button",name="설정 닫기",exact=True).click()
 assert page.url.endswith(cid)
 expect(page.locator("#result-body")).to_contain_text("아직 실행한 전화 시험이 없습니다.")
 ok("private authentication and preflight retain current task; no call made")
 page.reload(wait_until="networkidle")
 expect(page.locator(".output-paper .tag.success").first).to_have_text("AI 분석 완료")
 ok("task and actual AI result survive reload")
 page.get_by_role("button",name="새 자료로 실행",exact=True).click()
 expect(page.locator("#request")).to_have_value(data["request"])
 expect(page.locator("#attached")).to_contain_text("시험메모.txt")
 ok("new-material rerun restores request and attachments")
 page.get_by_role("button",name="작업 이력",exact=True).click()
 expect(page.locator(".history-view")).to_contain_text(data["title"])
 page.locator('.history-row[data-id="'+cid+'"]').click()
 expect(page.locator(".output-paper .tag.success").first).to_have_text("AI 분석 완료")
 ok("history returns to the same task and result")
 for width in [390,768,1280]:
  page.set_viewport_size({"width":width,"height":844 if width==390 else 1000})
  page.reload(wait_until="networkidle")
  if width==390:
   expect(page.locator(".conversation-pane")).to_be_visible()
   expect(page.locator(".preview-pane")).not_to_be_visible()
   page.get_by_role("button",name="결과 보기",exact=True).click()
   expect(page.locator(".preview-pane")).to_be_visible()
   page.screenshot(path=str(ROOT/"evidence/v3-mobile-result.png"),full_page=True)
   page.get_by_role("button",name="대화·진행",exact=True).click()
   page.screenshot(path=str(ROOT/"evidence/v3-mobile-progress.png"),full_page=True)
  assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),width
 ok("390/768/1280px responsive layout; mobile conversation/result switch")
 page.set_viewport_size({"width":390,"height":844})
 page.get_by_role("button",name="새 작업",exact=True).click()
 expect(page.locator("#request")).to_be_visible()
 page.screenshot(path=str(ROOT/"evidence/v3-mobile-home.png"),full_page=True)
 assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
 page.goto(BASE+"/static/live.html",wait_until="networkidle")
 assert "/static/live.html" not in page.url
 expect(page.locator("#request")).to_be_visible()
 ok("old separate phone page redirects to unified entry")
 assert not errors,errors
 b.close()
(ROOT/"evidence/v32-browser.json").write_text(json.dumps({"checks":checks,"js_errors":errors,"real_model":True,"real_call_made":False,"case_id":cid},ensure_ascii=False,indent=2))
print(json.dumps({"passed":len(checks),"case_id":cid}),flush=True)
