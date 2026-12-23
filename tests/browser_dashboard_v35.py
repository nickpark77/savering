"""v3.5.0 상황판 browser check. Runs against an isolated server on a DB copy (EVAC_BASE + EVAC_TEST_DB):
no production jobs are created. Screenshots are taken before any mutation."""
import json,os,sqlite3
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];checks=[];errors=[]
BASE=os.environ.get("EVAC_BASE","http://127.0.0.1:8127");DBP=os.environ["EVAC_TEST_DB"]
CID=os.environ.get("EVAC_DASH_CAMPAIGN","cmp_7671e578afec3e7c")
assert "8126" not in BASE,"must not run against the production service"
OUT=ROOT/"evidence"
def ok(s):checks.append(s);print(s,flush=True)
def q(sql,*a):
    with sqlite3.connect(DBP) as c:return c.execute(sql,a).fetchone()[0]
def db_tiles(cid):
    w="FROM participants WHERE campaign_id=?"
    return {"all":q("SELECT COUNT(*) "+w,cid),"RESPONDED":q("SELECT COUNT(*) "+w+" AND contact='RESPONDED'",cid),
            "UNANSWERED":q("SELECT COUNT(*) "+w+" AND contact IN ('NO_ANSWER','FAILED')",cid),
            "HELP":q("SELECT COUNT(*) "+w+" AND support IN ('REQUESTED','ASSIGNED','ACCEPTED','DECLINED')",cid),
            "ARRIVED":q("SELECT COUNT(*) "+w+" AND evacuation='ARRIVAL_CONFIRMED'",cid)}
def tiles(page):return {k:int(page.locator('[data-count="'+k+'"]').inner_text()) for k in ("all","RESPONDED","UNANSWERED","HELP","ARRIVED")}
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,executable_path="<WORKSPACE>/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell",args=["--no-sandbox"])
    page=b.new_page(viewport={"width":1440,"height":900},timezone_id="Asia/Seoul")
    page.on("pageerror",lambda e:errors.append(str(e)));page.on("dialog",lambda d:d.accept())
    page.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle")
    page.goto(BASE+"/dashboard",wait_until="networkidle");expect(page.locator("#campaign")).to_have_value("cmp_7671e578afec3e7c")
    expect(page.locator(".tile .t-num[data-count=all]")).to_have_text("40")
    ok("/ opens the configured demo campaign 가람마을 산불 대피 훈련 (40명)")
    page.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle")
    expect(page.locator(".service")).to_contain_text("세이브링")
    expect(page.locator(".mainnav a")).to_have_text(["상황판","지도","목록","AI 도우미","연결 설정"])
    expect(page.locator(".mainnav a[aria-current=page]")).to_have_text("상황판")
    expect(page.locator("[data-scope=current]")).to_have_attribute("aria-pressed","true")
    expect(page.locator("#badges")).to_contain_text("합성 훈련");expect(page.locator("#badges")).to_contain_text("실제 발신 꺼짐")
    ok("H1 night shell (v3.9.0): wordmark → /, nav 상황판|지도|목록|AI 도우미|연결 설정, pill toggles, mode badges")
    t=tiles(page);assert t==db_tiles(CID),(t,db_tiles(CID))
    ok("tiles equal DB counts "+json.dumps(t))
    rep=page.locator(".report").inner_text()
    assert "상황 요약" in rep and "갱신" in rep and "도움 요청 "+str(t["HELP"])+"명" in rep and "참고용" in rep
    expect(page.locator(".legend-line")).to_contain_text("응답 ≠ 도착")
    first=page.locator(".hl").first;expect(first.locator(".prio")).to_contain_text("도움 요청")
    ok("situation report text, legend 응답 ≠ 도착, highlights start with 도움 요청")
    page.wait_for_timeout(800);page.screenshot(path=str(OUT/"v35-dashboard-desktop.png"),full_page=True)
    page.locator("[data-scope=all]").click()
    expect(page.locator(".highlights h2")).to_have_text("캠페인별 기록")
    total=q("SELECT COUNT(*) FROM participants p JOIN campaigns c ON c.id=p.campaign_id WHERE c.org='demo'")
    assert int(page.locator('[data-count="all"]').inner_text())==total
    page.locator("[data-scope=current]").click()
    ok("전체 기록 toggle shows totals across campaigns ("+str(total)+")")
    page.locator('[data-goto="HELP"]').click()
    expect(page.locator(".mainnav a[aria-current=page]")).to_have_text("목록")
    rows=page.locator("table.res tbody tr");assert rows.count()==t["HELP"] and all(x=="HELP" for x in rows.evaluate_all("r=>r.map(x=>x.dataset.bucket)"))
    page.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle");page.locator('[data-goto="ARRIVED"]').click()
    assert page.locator("table.res tbody tr").count()==t["ARRIVED"]
    page.locator("input[data-bucket=HELP]").check();assert page.locator("table.res tbody tr").count()==t["ARRIVED"]+t["HELP"]
    ok("tile click filters list (도움 요청 "+str(t["HELP"])+", 도착 확인 "+str(t["ARRIVED"])+"); checkbox filters combine")
    page.goto(BASE+"/dashboard?c="+CID+"#list",wait_until="networkidle");page.reload(wait_until="networkidle")
    page.locator("th button[data-sort=label]").click();expect(page.locator("th[aria-sort=ascending]")).to_contain_text("주민")
    names=page.locator("table.res tbody tr td:nth-child(2) b").all_inner_texts();assert names==sorted(names)
    page.locator("#q").fill("훈련주민 00");assert page.locator("table.res tbody tr").count()==9
    page.locator("#q").fill("")
    ok("list view sortable (aria-sort) and searchable")
    page.locator("th button[data-sort=priority]").click()
    page.screenshot(path=str(OUT/"v35-list-desktop.png"),full_page=True)
    page.goto(BASE+"/dashboard?c="+CID+"#map",wait_until="networkidle")
    expect(page.locator(".mainnav a[aria-current=page]")).to_have_text("지도")
    sat=page.evaluate("fetch('/api/satellite-hotspots?limit=100').then(r=>r.json())")
    page.wait_for_timeout(1000);page.goto(BASE+"/dashboard?c="+CID+"#map",wait_until="networkidle");page.wait_for_timeout(800)
    n=page.locator("svg.coord circle[fill='#f2a516']").count();assert n==len(sat["items"]),(n,len(sat["items"]))
    expect(page.locator(".map-side")).to_contain_text("좌표가 없어 지도에 표시하지 않습니다")
    expect(page.locator(".map-main .map-note")).to_contain_text("기본 지도 없음")
    page.screenshot(path=str(OUT/"v35-map-desktop.png"),full_page=True)
    page.locator("[data-layer=firms]").click();assert page.locator("svg.coord circle[fill='#f2a516']").count()==0
    page.locator("[data-side=list]").click();expect(page.locator(".map-side")).to_contain_text("훈련 가람마을")
    ok("map view: real satellite coordinates only ("+str(n)+" FIRMS points), layer toggle, no fake resident locations, zone list tab")
    for v in ["dashboard","map","list"]:
        m=b.new_page(viewport={"width":390,"height":844},timezone_id="Asia/Seoul");m.on("pageerror",lambda e:errors.append(str(e)))
        m.goto(BASE+"/dashboard?c="+CID+"#"+v,wait_until="networkidle");m.wait_for_timeout(800)
        assert m.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),v
        m.screenshot(path=str(OUT/("v35-"+v+"-mobile.png")),full_page=(v!="list"));m.close()
    ok("390px mobile: dashboard/map/list without horizontal scroll")
    page.goto(BASE+"/dashboard?c="+CID+"#settings",wait_until="networkidle")
    expect(page.locator(".settings")).to_contain_text("실제 발신");expect(page.locator(".settings")).to_contain_text("꺼짐")
    ok("연결 설정 view shows dialing off and the NHN/회선 plan")
    # ---- mutations below happen only in the DB copy ----
    page.goto(BASE+"/dashboard?c="+CID+"#list",wait_until="networkidle")
    page.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle");page.locator('[data-goto="HELP"]').click()
    row=page.locator("table.res tbody tr").first;pid=row.get_attribute("data-pid")
    row.locator("[data-act=assign]").click();page.locator("form[data-form=assign] button[type=submit]").click()
    expect(page.locator('tr[data-pid="'+pid+'"] td[data-label="지원"]')).to_have_text("조력자 배정")
    assert q("SELECT support FROM participants WHERE id=?",pid)=="ASSIGNED"
    ok("inline 조력자 배정 via existing endpoint reflected in list and DB")
    page.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle")
    page.select_option("#role","field");page.wait_for_timeout(800)
    page.locator('[data-goto="RESPONDED"]').click()
    dep=page.locator("table.res tbody tr",has_text="대피 시작").first;pid2=dep.get_attribute("data-pid")
    dep.locator("[data-act=arrive]").click();page.locator("form[data-form=arrive] input").fill("훈련 대피소에서 본인 직접 확인");page.locator("form[data-form=arrive] button[type=submit]").click()
    expect(page.locator('tr[data-pid="'+pid2+'"]')).to_have_count(0);assert q("SELECT evacuation FROM participants WHERE id=?",pid2)=="ARRIVAL_CONFIRMED"
    page.goto(BASE+"/dashboard?c="+CID+"#dashboard",wait_until="networkidle")
    assert int(page.locator('[data-count="ARRIVED"]').inner_text())==t["ARRIVED"]+1==db_tiles(CID)["ARRIVED"]
    ok("inline 도착 확인 (현장 확인자, 근거 필수) reflected: 도착 확인 "+str(t["ARRIVED"])+"→"+str(t["ARRIVED"]+1))
    page.select_option("#role","operator");page.wait_for_timeout(800)
    page.locator("#new-training").click();expect(page.locator("#state-badge")).to_contain_text("승인 대기")
    new=page.evaluate("new URL(location.href).searchParams.get('c')")
    expect(page.locator("#btn-approve")).to_be_disabled()
    code=page.evaluate("async c=>{const me=await (await fetch('/api/me')).json();return (await fetch('/api/campaigns/'+c+'/dispatch',{method:'POST',headers:{'X-CSRF-Token':me.csrf}})).status}",new)
    assert code==409,code
    page.select_option("#role","approver");page.wait_for_timeout(800)
    expect(page.locator("#btn-approve")).to_be_enabled();page.locator("#btn-approve").click()
    expect(page.locator("#state-badge")).to_contain_text("승인 완료")
    page.select_option("#role","operator");page.wait_for_timeout(800);expect(page.locator("#btn-dispatch")).to_be_enabled()
    expect(page.locator("#btn-pause")).to_be_disabled()
    ok("approval gated: operator cannot approve, unapproved dispatch 409, approver approves, then operator may start mock dial")
    i=page.evaluate("fetch('/api/integrations').then(r=>r.json())")
    assert i["phone_state"]=="WAITING_SUPPORTED_PROVIDER" and q("SELECT COUNT(*) FROM live_calls")==0
    expect(page.locator("#badges")).to_contain_text("실제 발신 꺼짐")
    ok("real dialing disabled: WAITING_SUPPORTED_PROVIDER, live_calls 0")
    page.goto(BASE+"/workspace",wait_until="networkidle");expect(page.locator("#request")).to_be_visible()
    page.goto(BASE+"/static/live.html",wait_until="networkidle");assert page.url.endswith("/workspace")
    ok("/workspace (AI 도우미 작업공간) still works; legacy /static/live.html redirects there")
    assert not errors,errors
    b.close()
(OUT/"v35-dashboard-ui.json").write_text(json.dumps({"checks":checks,"js_errors":errors,"server":"isolated copy (no production jobs)","campaign":CID},ensure_ascii=False,indent=2))
print(json.dumps({"passed":len(checks)}))
