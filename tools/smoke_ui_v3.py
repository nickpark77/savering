import json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1];errors=[]
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
 page=b.new_page(viewport={"width":1440,"height":1000},timezone_id="Asia/Seoul");page.on("pageerror",lambda e:errors.append(str(e)))
 page.goto("http://127.0.0.1:8126/",wait_until="networkidle")
 page.screenshot(path=str(root/"evidence/v3-home.png"),full_page=True)
 print(json.dumps({"errors":errors,"body":page.locator("body").inner_text()[:1500]},ensure_ascii=False))
 page.goto("http://127.0.0.1:8126/#cmp_7671e578afec3e7c",wait_until="networkidle")
 page.wait_for_timeout(500);page.screenshot(path=str(root/"evidence/v3-training.png"),full_page=True)
 print(json.dumps({"errors":errors,"h1":page.locator("h1").all_text_contents()},ensure_ascii=False))
 b.close()
