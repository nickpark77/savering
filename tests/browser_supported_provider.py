import os as _evac_os;BASE=_evac_os.environ.get("EVAC_BASE","http://127.0.0.1:8126")
import json,sys,sqlite3
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1];checks=[];errors=[]
cid=json.loads((root/'evidence/v3-case.json').read_text())['id']
with httpx.Client(base_url=BASE,trust_env=False) as h:
 h.post('/api/demo-login',headers={'X-Demo-Login':'synthetic'},json={'role':'operator'}).raise_for_status()
 state=h.get('/api/integrations').json()
 assert state['provider'] is None and state['phone_state']=='WAITING_SUPPORTED_PROVIDER'
 assert h.get('/api/health').json()['version']=='3.9.2'
 checks.append('runtime provider unselected and waiting for supported environment')
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
 page=b.new_page(viewport={"width":1440,"height":1000},timezone_id="Asia/Seoul")
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(BASE+"/workspace#"+cid,wait_until="networkidle")
 expect(page.locator('[data-w=call-review]')).to_be_disabled()
 expect(page.locator('.next-action')).to_contain_text('NHN Cloud 기반 · 전화 회선 미정')
 page.screenshot(path=str(root/'evidence/v351-support-workspace.png'),full_page=True)
 checks.append('same workspace displays supplied CSP basis and disables calls')
 page.get_by_role('button',name='연결 설정 열기',exact=True).click()
 expect(page.locator('#setting-status')).to_contain_text('NHN 승인·전화 회선 대기')
 assert page.locator('a[href*="twilio"]').count()==0
 expect(page.locator('#settings')).to_contain_text('개인 유료 전화 계정 가입은 현재 절차에 포함되지 않습니다.')
 expect(page.locator('[data-w=preflight]')).to_be_disabled()
 page.screenshot(path=str(root/'evidence/v351-support-settings.png'),full_page=True)
 checks.append('no paid-provider signup link; support requirements shown')
 page.get_by_role('button',name='설정 닫기',exact=True).click()
 assert page.url.endswith(cid)
 page.set_viewport_size({'width':390,'height':844})
 expect(page.locator('.conversation-pane')).to_be_visible()
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
 page.screenshot(path=str(root/'evidence/v351-support-mobile.png'),full_page=True)
 checks.append('mobile and current workspace preserved')
 assert not errors,errors;b.close()
with sqlite3.connect(_evac_os.environ.get('EVAC_TEST_DB',str(root/'data/evac.sqlite3'))) as db:
 calls=db.execute('SELECT COUNT(*) FROM live_calls').fetchone()[0];assert calls==0
 checks.append('real calls remain zero')
(root/'evidence/v351-supported-provider-ui.json').write_text(json.dumps({'status':'PASS','checks':checks,'js_errors':errors,'real_calls':calls},ensure_ascii=False,indent=2))
print(json.dumps({'passed':len(checks),'real_calls':calls}))
