"""v4.3 발표용 캡처 — 실행 중 서버(기본 http://127.0.0.1:8126)의 시연 캠페인을 읽기만 한다(예외: /try 집 전화 화면을 열면 체험 자리 1개가 배정됨).
캡처용 보기 조정은 브라우저 안에서만(요약 칸 숨김 등) 하고 데이터·서버는 바꾸지 않는다. 1440x900·dsf 2, /try는 390x844·dsf 2.
사용: python tools/capture_v43.py [base]  — evidence/_v43_seed_*.json 의 캠페인·주민 id를 쓴다.
"""
import json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];EV=ROOT/"evidence"
BASE=(sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:8126").rstrip("/")
S=json.loads((EV/"_v43_seed_default.json").read_text());O=json.loads((EV/"_v43_seed_outage.json").read_text());E=json.loads((EV/"_v43_seed_80.json").read_text())
CHROME="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell"
WIDE=".summary,#ai-slot,.highlights,.outage{display:none!important}.grid2{grid-template-columns:1fr!important}"
out={};errors=[]
import os;ONLY=os.environ.get("CAP_ONLY","")   # CAP_ONLY=panel: 3인 가구 패널만 다시
def union(page,sels,pad=12):
    bs=[page.locator(s).first.bounding_box() for s in sels];bs=[b for b in bs if b]
    x0=min(b["x"] for b in bs)-pad;y0=min(b["y"] for b in bs)-pad;x1=max(b["x"]+b["width"] for b in bs)+pad;y1=max(b["y"]+b["height"] for b in bs)+pad
    return {"x":max(0,x0),"y":max(0,y0),"width":x1-max(0,x0),"height":y1-max(0,y0)}
def check(page,name):
    t=page.evaluate("document.body.innerText").lower()
    assert "qwen" not in t,name
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,executable_path=CHROME,args=["--no-sandbox"])
    def ctx(w,h,dsf=2,mobile=False):
        c=b.new_context(viewport={"width":w,"height":h},timezone_id="Asia/Seoul",reduced_motion="reduce",device_scale_factor=dsf,is_mobile=mobile,has_touch=mobile,bypass_csp=True)
        p=c.new_page();p.on("pageerror",lambda e:errors.append(str(e)));return c,p
    def dash(p,cid,view="dashboard"):
        p.goto(BASE+"/dashboard?c="+cid+"#"+view,wait_until="networkidle");p.wait_for_timeout(1800)
    def board(p,cid):return p.evaluate("c=>fetch('/api/dashboard/'+c).then(r=>r.json())",cid)
    # 1) 집 격자 + 원 + 범례 + 숫자 칸
    c,p=ctx(1440,900);dash(p,S["campaign"]);p.add_style_tag(content=WIDE);p.wait_for_timeout(400);check(p,"village")
    if ONLY!="panel":p.screenshot(path=str(EV/"v43-village.png"),clip=union(p,[".tiles",".village"]),full_page=True);out["v43-village.png"]="tiles+village"
    d=board(p,S["campaign"]);P={x["id"]:x for x in d["people"]}
    # 2) 3인 가구 패널 — 식구 상태가 가장 다양한 3인 가구
    def st(x):return ("help" if x["support"] in ("REQUESTED","ASSIGNED","ACCEPTED","DECLINED") or x["rescue_119"] else "none" if x["contact"] in ("NO_ANSWER","FAILED") else "done" if x["evacuation"]=="ARRIVAL_CONFIRMED" else x["priority"])
    three=[h for h in d["households"] if h["size"]==3]
    hh=next((h for h in three if h["id"]==S.get("panel_household")),None) or max(three,key=lambda h:(len({st(P[i]) for i in h["member_ids"]}),h["id"]==S.get("mixed_household")))
    c.close();c,p=ctx(1440,1100);dash(p,S["campaign"])
    p.locator('[data-house="'+hh["id"]+'"]').click();p.wait_for_timeout(2500);check(p,"panel")
    p.screenshot(path=str(EV/"v43-household-panel.png"),clip=union(p,["#rp .rp-head","#rp .members"],pad=16));out["v43-household-panel.png"]=hh["label"]   # 머리글 + 식구 목록(급한 순·상태·경과 시간)
    if ONLY=="panel":
        b.close();print(json.dumps(out,ensure_ascii=False));raise SystemExit
    # 3) 자동 인계 → 119 (타임라인)
    def member_tl(pid,file,extra=()):
        hid=P[pid]["household_id"] or "p:"+pid
        p.keyboard.press("Escape");p.wait_for_timeout(400);p.locator('[data-house="'+hid+'"]').click();p.wait_for_timeout(1500)
        for dd in p.locator("#rp details.rp-member").all():
            want=dd.get_attribute("data-member")==pid
            if (dd.get_attribute("open") is not None)!=want:dd.locator("summary").click()
        p.wait_for_timeout(2500)
        sec='#rp details.rp-member[data-member="'+pid+'"]'
        p.locator(sec+" .rp-tl").scroll_into_view_if_needed();p.wait_for_timeout(300)
        p.locator(sec+" .rp-tl").screenshot(path=str(EV/file))
    member_tl(S["auto_119"],"v43-escalation.png");out["v43-escalation.png"]=P[S["auto_119"]]["label"]
    # 5) 집 전화 → 휴대폰 → 보호자 알림(모의)
    member_tl(S["guardian_example"],"v43-guardian.png");out["v43-guardian.png"]=P[S["guardian_example"]]["label"]
    c.close()
    # 4) 조력자 부족 / 집결 이동 (80명 사례)
    c,p=ctx(860,900);dash(p,E["campaign"]);check(p,"shortage")
    p.locator(".outage.shortage").screenshot(path=str(EV/"v43-shortage.png"));out["v43-shortage.png"]="80명 사례 배너";c.close()
    # 7) 통신 두절(3반) + 집 격자
    c,p=ctx(1440,900);dash(p,O["campaign"]);p.add_style_tag(content=".summary,#ai-slot,.highlights,.outage.shortage{display:none!important}.grid2{grid-template-columns:1fr!important}");p.wait_for_timeout(400);check(p,"outage")
    p.screenshot(path=str(EV/"v43-outage.png"),clip=union(p,[".outage",".tiles",".village .houses"]),full_page=True);out["v43-outage.png"]="통신 두절 배너+격자"
    # 8) 목록 탭(도움 요청 → 통신 두절 의심 → 미응답, 가구 칸)
    dash(p,O["campaign"],"list");p.wait_for_timeout(800);check(p,"list")
    pr=p.locator("table.res tbody tr td:first-child").all_inner_texts()
    order=[x.split(" ·")[0] for x in pr]
    p.screenshot(path=str(EV/"v43-list.png"),clip=union(p,[".list-tools","table.res thead"]+[f"table.res tbody tr:nth-child({i})" for i in (1,17)]),full_page=True)
    out["v43-list.png"]=order[:12];c.close()
    # 6) /try 집 전화(390x844)
    c,p=ctx(390,844,2,True);p.goto(BASE+"/try?mode=home",wait_until="networkidle");p.wait_for_timeout(800)
    p.locator("[data-go=ring]").click();p.locator("[data-go=pickup]").click();p.wait_for_timeout(900)
    p.evaluate("()=>{try{speechSynthesis.cancel()}catch(e){}}");check(p,"try")
    p.screenshot(path=str(EV/"v43-try-home.png"));out["v43-try-home.png"]=p.locator("#me").inner_text();c.close()
    b.close()
assert not errors,errors
(EV/"v43-captures.json").write_text(json.dumps(out,ensure_ascii=False,indent=1));print(json.dumps(out,ensure_ascii=False))
