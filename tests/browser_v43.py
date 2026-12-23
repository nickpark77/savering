"""v4.3.0 브라우저 확인 — 사본 서버(EVAC_BASE, DB 사본 EVAC_TEST_DB)에서만. 운영(8126·공개 주소)은 건드리지 않는다.
상황판 1440: 집 = 가구, 원 = 주민, 범례·숫자 칸(사람·가구), 배너(119·조력자 부족), 3인 가구 패널(식구별 상태·조치·119 버튼), 목록 가구 칸.
/watch 390: 같은 가구 격자·읽기 전용 상세. /try?mode=home 390: 집 전화 1번 → 식구 모두 대피 시작."""
import json,os,sqlite3
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
BASE=os.environ.get("EVAC_BASE","http://127.0.0.1:8127");DBP=os.environ["EVAC_TEST_DB"];CID=os.environ["EVAC_DASH_CAMPAIGN"]
assert "8126" not in BASE and "saver.jinusinter.com" not in BASE
OUT=Path(os.environ.get("EVAC_EVIDENCE_DIR","/tmp"));checks=[];errors=[]
CHROME="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell"
def ok(s):checks.append(s);print(s,flush=True)
def q(sql,*a):
    with sqlite3.connect(DBP) as c:c.row_factory=sqlite3.Row;return [dict(r) for r in c.execute(sql,a)]
ppl=q("SELECT * FROM participants WHERE campaign_id=?",CID);hhs=q("SELECT * FROM households WHERE campaign_id=?",CID)
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,executable_path=CHROME,args=["--no-sandbox"])
    def ctx(w,h,mobile=False):
        c=b.new_context(viewport={"width":w,"height":h},timezone_id="Asia/Seoul",reduced_motion="reduce",device_scale_factor=2 if mobile else 1,is_mobile=mobile,has_touch=mobile)
        pg=c.new_page();pg.on("pageerror",lambda e:errors.append(str(e)));return c,pg
    dc,d=ctx(1440,900)
    d.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle")
    expect(d.locator(".house-btn")).to_have_count(len(hhs));assert d.locator(".houses .pdot").count()+sum(int(x.strip("+")) for x in d.locator(".houses .more").all_inner_texts())==len(ppl)
    assert max(b_.locator(".pdot").count() for b_ in d.locator(".house-btn").all())<=4
    expect(d.locator("#v-title")).to_have_text(f"주민 {len(ppl)}명 · {len(hhs)}가구")
    expect(d.locator(".hlegend .legend-title")).to_have_text("● 작은 원 = 주민 1명 (색과 모양으로 상태 구분)")
    assert sum(int(x.replace("명","")) for x in d.locator(".hlegend li b").all_inner_texts())==len(ppl)
    expect(d.locator(".tiles")).to_contain_text("조치 필요");expect(d.locator(".tiles")).to_contain_text("가구");expect(d.locator(".tiles")).to_contain_text("식구 모두 도착")
    ok(f"상황판: 집 {len(hhs)}채 = 가구, 원 합계 {len(ppl)} = 주민, 범례 인원 합계 일치, 숫자 칸에 사람·가구")
    # 집 상태 = 가장 급한 식구
    bad=d.evaluate("""()=>{const U=['help','none','late','review','wait','etc','go','done'];let n=0;document.querySelectorAll('.house-btn').forEach(b=>{const s=b.querySelector('svg').dataset.state,ds=[...b.querySelectorAll('.pdot')].map(x=>[...x.classList].find(c=>c!=='pdot'));if(ds.length&&U.indexOf(s)!==Math.min(...ds.map(x=>U.indexOf(x))))n++});return n}""")
    assert bad==0;ok("집 색 = 가장 급한 식구(원 기준) — 불일치 0")
    if q("SELECT 1 FROM participants WHERE campaign_id=? AND rescue_119=1",CID):expect(d.locator(".outage.rescue")).to_contain_text("119 구조 이관");ok("119 이관 배너 표시")
    expect(d.locator(".outage.shortage")).to_contain_text("조력자 부족");ok("조력자 부족 배너 표시")
    big=[h for h in hhs if sum(p["household_id"]==h["id"] for p in ppl)==3][0]
    d.locator('[data-house="'+big["id"]+'"]').click();rp=d.locator("#rp");expect(rp).to_be_visible()
    expect(rp.locator(".members li")).to_have_count(3);expect(rp.locator("details.rp-member")).to_have_count(3)
    expect(rp.locator("details.rp-member[open] .rp-tl")).to_be_visible(timeout=8000);expect(rp.locator("details.rp-member[open]")).to_contain_text("AI 판단 근거")
    expect(rp.locator("details.rp-member[open] [data-act=rescue]")).to_have_count(1)
    ok("3인 가구 패널: 식구 3명 목록·식구별 상세(타임라인·AI 판단 근거)·119 이관 버튼")
    d.keyboard.press("Escape");expect(rp).to_be_hidden()
    d.locator('.mainnav a[data-view=list]').click();expect(d.locator("table.res th").nth(2)).to_contain_text("가구")
    expect(d.locator("table.res tbody tr")).to_have_count(len(ppl));ok("목록: 사람별 행 + 가구 칸")
    assert d.evaluate("document.documentElement.innerText.toLowerCase().includes('qwen')")==False;ok("화면에 모델명 없음")
    dc.close()
    wc,w=ctx(390,844,True);w.goto(BASE+"/watch?c="+CID,wait_until="networkidle")
    expect(w.locator(".w-houses .house-btn")).to_have_count(len(hhs));expect(w.locator(".hlegend")).to_be_visible()
    w.locator('[data-house="'+big["id"]+'"]').click();expect(w.locator("#rp .members li")).to_have_count(3)
    assert w.locator("#rp [data-act]").count()==0 and w.locator("form").count()==0
    assert w.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1");ok("watch 390: 가구 격자·식구 목록·읽기 전용·가로 스크롤 없음");wc.close()
    tc,t=ctx(390,844,True);t.goto(BASE+"/try?mode=home",wait_until="networkidle")
    expect(t.locator(".intro")).to_contain_text("집 전화를 받습니다");expect(t.locator(".fam li")).to_have_count(3)
    t.locator("[data-go=ring]").click();t.locator("[data-go=pickup]").click()
    expect(t.locator(".script")).to_contain_text("한 분이라도 도움이 필요하시면 2번");t.locator("[data-key=departed]").click()
    expect(t.locator(".done")).to_contain_text("식구 3명 모두",timeout=10000)
    hh=t.locator("#me").inner_text().replace(" 집 전화","")
    ms=q("SELECT p.* FROM participants p JOIN households h ON h.id=p.household_id WHERE h.label=? AND p.campaign_id=(SELECT id FROM campaigns WHERE scenario='TRY' AND status!='CANCELLED' ORDER BY created_at DESC LIMIT 1)",hh)
    assert len(ms)==3 and all(m["evacuation"]=="DEPARTED" for m in ms),ms
    ok("try 집 전화 390: 1번 → 식구 3명 모두 대피 시작(DB 확인, 도착 아님)");tc.close()
    assert q("SELECT COUNT(*) n FROM live_calls")[0]["n"]==0
    assert not errors,errors
    b.close()
print(json.dumps({"passed":len(checks),"checks":checks},ensure_ascii=False))
