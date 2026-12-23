import json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1];out=root/"evidence"
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
 page=b.new_page(viewport={"width":1512,"height":1050},timezone_id="Asia/Seoul")
 cid=json.loads((out/"v3-training-case.json").read_text())["id"]
 page.goto("http://127.0.0.1:8126/#"+cid,wait_until="networkidle")
 expect(page.locator(".metric.green .value")).to_contain_text("1")
 expect(page.locator(".output-paper .tag.success").first).to_have_text("AI 분석 완료",timeout=120000)
 page.screenshot(path=str(out/"v3-training-workspace-desktop.png"),full_page=True)
 b.close()
print("Final training result screenshot: actual analysis complete; 1/40 field arrival, not all complete.")
