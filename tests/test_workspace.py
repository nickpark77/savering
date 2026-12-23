from test_integrations import live,owner,ready
import integrations as i,app as core,json
def task(c,mode="LIVE",request="본인 번호 시험을 준비하고 도움 요청을 확인해 주세요.",attachments=None):
 r=c.post("/api/workspaces",json={"request":request,"mode":mode,"attachments":attachments or []})
 assert r.status_code==200,r.text
 return r.json()["id"]
def complete(cid):
 with core.db() as db:db.execute("UPDATE agent_jobs SET status='COMPLETE',result_json=? WHERE campaign_id=?",(json.dumps({"summary":"준비 확인","next_action":"연결 검사","priorities":["FOLLOW_UP"],"needs_human":True}),cid))
def test_live_task_has_no_fake_residents_and_keeps_input(live,monkeypatch):
 c,cfg=live;cid=task(c,attachments=[{"name":"메모.txt","text":"도움 요청은 버튼 2번으로 재확인합니다."}])
 d=c.get("/api/workspaces/"+cid).json()
 assert d["task"]["mode"]=="LIVE" and d["counts"]["total"]==0
 assert d["analysis"][0]["status"]=="QUEUED"
 seen=[]
 def ai(p):
  seen.append(p);return {"summary":"도움 요청 시험","next_action":"연결 확인","priorities":["HELP"],"needs_human":True},1,20,"test"
 monkeypatch.setattr(i,"local_ai",ai);i.run_agent_once()
 assert "본인 번호" in seen[0]["request"]
 assert "버튼 2번" in seen[0]["attachment_notes"][0]["text"]
 assert seen[0]["counts"]=={}
def test_training_task_still_has_roster(live):
 c,cfg=live;cid=task(c,"TRAINING")
 assert c.get("/api/workspaces/"+cid).json()["counts"]["total"]==40
def test_invalid_attachment_does_not_create_task(live):
 c,cfg=live
 for a in [[{"name":"memo.exe","text":"data"}],[{"name":"memo.txt","text":"010-0000-0000"}],[{"name":"memo.txt","text":"가"*2000}]]:
  assert c.post("/api/workspaces",json={"request":"입력 검증 검사","attachments":a}).status_code==422
 with core.db() as db:assert db.execute("SELECT COUNT(*) FROM workspace_tasks").fetchone()[0]==0
def test_call_requires_owner_analysis_and_provider(live):
 c,cfg=live;cid=task(c)
 path="/api/workspaces/"+cid+"/calls";body={"request_key":"request-1234","acknowledge":True}
 assert c.post(path,json=body).status_code==401
 owner(c);assert c.post(path,json=body).status_code==409
 complete(cid);assert c.post(path,json=body).status_code==409
 ready(cfg);r=c.post(path,json=body);assert r.status_code==200,r.text
 assert c.post(path,json=body).json()["id"]==r.json()["id"]
 assert c.get("/api/workspaces/"+cid).json()["calls"][0]["id"]==r.json()["id"]
def test_calls_never_mix_across_workspaces(live):
 c,cfg=live;a=task(c);b=task(c);owner(c);ready(cfg);complete(a);complete(b)
 r=c.post("/api/workspaces/"+a+"/calls",json={"request_key":"scope-test-1","acknowledge":True});assert r.status_code==200
 call=r.json()["id"]
 assert c.get("/api/workspaces/"+b).json()["calls"]==[]
 assert c.post("/api/workspaces/"+b+"/calls/"+call+"/cancel").status_code==404
 assert c.post("/api/workspaces/"+a+"/calls/"+call+"/cancel").status_code==200
def test_private_call_results_locked_after_logout(live):
 c,cfg=live;cid=task(c);owner(c);ready(cfg);complete(cid)
 assert c.post("/api/workspaces/"+cid+"/calls",json={"request_key":"private-test-1","acknowledge":True}).status_code==200
 assert c.post("/api/live/logout").status_code==200
 d=c.get("/api/workspaces/"+cid).json()
 assert d["calls_locked"] and not d["calls"]
 out=c.get("/api/workspaces/"+cid+"/export/json").json()
 assert out["calls_locked"] and out["calls"]==[]
def test_workspace_org_boundary(live):
 c,cfg=live;cid=task(c)
 with core.db() as db:db.execute("UPDATE campaigns SET org='isolated' WHERE id=?",(cid,))
 assert c.get("/api/workspaces/"+cid).status_code==404
 assert cid not in c.get("/api/workspaces").text
def test_export_request_analysis_and_phone_state(live):
 c,cfg=live;cid=task(c);complete(cid)
 d=c.get("/api/workspaces/"+cid+"/export/json").json()
 assert d["mode"]=="LIVE" and d["training_counts"] is None
 assert d["analysis"][0]["status"]=="COMPLETE" and d["phone_state"]=="WAITING_CONFIGURATION"
 assert "연결 검사" in c.get("/api/workspaces/"+cid+"/export/txt").text
def test_old_phone_page_returns_to_workspace(live):
 c,cfg=live
 r=c.get("/static/live.html",follow_redirects=False)
 assert r.status_code==302 and r.headers["location"]=="/workspace"
