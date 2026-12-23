"""v4.4: 도움 요청·통신 두절 의심·미응답이 겹치는 합성 사례 — 시험 추가 + 운영 앱 목록 화면 캡처."""
import sys,json,time
from pathlib import Path
APP=Path(sys.argv[1]);DECK=Path(sys.argv[2])
t=APP/"tests/test_resilience_v40.py";s=t.read_text()
if "test_mixed_priority_help_then_outage_then_unanswered" not in s:
    s+='''

def test_mixed_priority_help_then_outage_then_unanswered(client):
    """v4.4 겹치는 합성 사례: 도움 요청(다른 반) > 통신 두절 의심(3반) > 일반 미응답(다른 반) 순서가 화면 목록에서 지켜진다."""
    cid=make(client,scenario="OUTAGE");approve(client,cid);run(client,cid)
    d=client.get("/api/dashboard/"+cid).json();ppl=d["people"];order=[p["priority"] for p in ppl]
    help_=[p for p in ppl if p["priority"]=="HELP"];out=[p for p in ppl if p["priority"]=="OUTAGE"];una=[p for p in ppl if p["priority"]=="UNANSWERED"]
    assert help_ and out and una, order
    assert all(p["area"]!="3반" for p in help_) and all(p["area"]=="3반" for p in out) and all(p["area"]!="3반" for p in una)
    last_help=max(i for i,k in enumerate(order) if k=="HELP");first_out=order.index("OUTAGE");last_out=max(i for i,k in enumerate(order) if k=="OUTAGE");first_una=order.index("UNANSWERED")
    assert last_help<first_out<=last_out<first_una
    # 통신 두절 반 주민도 도움을 요청하면(다시 연결돼 2번을 누른 경우) 도움 요청으로 올라간다
    login(client,"field");p=out[0]
    with mod.db() as db:db.execute("UPDATE participants SET contact='RESPONDED',support='REQUESTED' WHERE id=?",(p["id"],))
    d=client.get("/api/dashboard/"+cid).json();assert next(x for x in d["people"] if x["id"]==p["id"])["priority"]=="HELP"
'''
    t.write_text(s);print("test added")
# 운영 앱 목록 화면 캡처(시연 캠페인)
from playwright.sync_api import sync_playwright
BASE="http://127.0.0.1:8126";CID="cmp_56e057aa789e830c"
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
    pg=b.new_page(viewport={"width":1440,"height":900},timezone_id="Asia/Seoul",reduced_motion="reduce",device_scale_factor=2)
    errs=[];pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto(BASE+"/dashboard?c="+CID+"#list",wait_until="networkidle");pg.wait_for_timeout(1500)
    pr=pg.locator("table.res tbody tr td[data-label='우선순위']").all_inner_texts()
    pg.screenshot(path=str(APP/"evidence/v44-list-priority.png"))
    b.close()
import shutil;shutil.copy(APP/"evidence/v44-list-priority.png",DECK/"앱_목록_우선순위.png")
seq=[];[seq.append(x) for x in pr if not seq or seq[-1]!=x]
print(json.dumps({"priority_sequence":seq,"rows":len(pr),"errors":errs},ensure_ascii=False))
