import json
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/"evidence"
result={}
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
 page=b.new_page(viewport={"width":1512,"height":1000},timezone_id="Asia/Seoul")
 for name,url in [("home","http://127.0.0.1:8126/"),("live","http://127.0.0.1:8126/static/live.html"),("work","http://127.0.0.1:8126/#cmp_7671e578afec3e7c")]:
  page.goto(url,wait_until="networkidle")
  page.wait_for_timeout(500)
  page.screenshot(path=str(out/("audit-"+name+".png")),full_page=True)
  result[name]={"url":page.url,"headings":page.locator("h1,h2").all_text_contents(),"visible_inputs":page.locator("textarea:visible,input:visible").count(),"body":page.locator("body").inner_text()[:15000],"horizontal_overflow":page.evaluate("document.documentElement.scrollWidth>innerWidth")}
 b.close()
(out/"ui-reference-audit.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps({k:{a:b for a,b in v.items() if a!="body"} for k,v in result.items()},ensure_ascii=False))
