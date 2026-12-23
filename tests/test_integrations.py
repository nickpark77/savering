import os,sys,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ["EVAC_WORKER"]="0"
import pytest,httpx
import app as core,integrations as i
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet
from twilio.request_validator import RequestValidator

@pytest.fixture
def live(tmp_path,monkeypatch):
 monkeypatch.setattr(core,"DB",tmp_path/"db.sqlite3")
 sec=tmp_path/"secrets";sec.mkdir()
 key=Fernet.generate_key();(sec/"fernet.key").write_bytes(key);(sec/"live-access.key").write_text("owner-secret-for-test-only-123456")
 cfg={"phone_provider":"TWILIO_TEST","account_sid":"AC"+"a"*32,"auth_token":"test-secret","from_number":"+15005550006","public_base":"https://example.test","owner_mask":"010-****-0000","owner_cipher":Fernet(key).encrypt(b"+821000000000").decode(),"model":"qwen3:4b"}
 path=tmp_path/"config.json";path.write_text(json.dumps(cfg))
 monkeypatch.setattr(i,"CONFIG",path);monkeypatch.setattr(i,"SECRETS",sec)
 i.LOGIN_ATTEMPTS.clear();i.CANCEL_TIMES.clear();i.POLL_TIMES.clear()
 with TestClient(core.app) as c:
  r=c.post("/api/demo-login",json={"role":"operator"},headers={"X-Demo-Login":"synthetic"})
  c.headers["X-CSRF-Token"]=r.json()["csrf"]
  yield c,cfg
def owner(c):
 r=c.post("/api/live/login",json={"key":"owner-secret-for-test-only-123456"},headers={"X-Live-Login":"owner"})
 assert r.status_code==200,r.text
 c.headers["X-Live-CSRF"]=r.json()["csrf"]
def ready(cfg):
 i.set_state("provider_preflight",{"ok":True,"config_hash":i.crypto_hash(cfg),"checked_at":time.time()})
def queued(c,cfg,key="test-request-1"):
 owner(c);ready(cfg)
 r=c.post("/api/live/calls",json={"request_key":key,"acknowledge":True});assert r.status_code==200,r.text
 with core.db() as db:return dict(db.execute("SELECT * FROM live_calls WHERE id=?",(r.json()["id"],)).fetchone())
def issued(c,cfg):
 call=queued(c,cfg)
 with core.db() as db:db.execute("UPDATE live_calls SET status='in-progress',provider_sid=? WHERE id=?",("CA"+"b"*32,call["id"]))
 return call
def hook(c,cfg,call,phase,**kw):
 data={"AccountSid":cfg["account_sid"],"CallSid":"CA"+"b"*32,**kw}
 path="/evac-voice/"+call["id"]+"/"+call["callback_token"]+"/"+phase
 sig=RequestValidator(cfg["auth_token"]).compute_signature(cfg["public_base"]+path,data)
 return c.post(path,data=data,headers={"X-Twilio-Signature":sig})
def row(call):
 with core.db() as db:return dict(db.execute("SELECT * FROM live_calls WHERE id=?",(call["id"],)).fetchone())

def test_demo_cannot_real_call(live):
 c,cfg=live;ready(cfg)
 assert c.post("/api/live/calls",json={"request_key":"test-unauthorized","acknowledge":True}).status_code==401
def test_owner_prerequisite_and_csrf(live):
 c,cfg=live;owner(c)
 assert c.post("/api/live/calls",json={"request_key":"test-notready","acknowledge":True}).status_code==409
 assert c.post("/api/live/preflight",headers={"X-Live-CSRF":"wrong"}).status_code==403
def test_encrypted_fixed_recipient_idempotency(live):
 c,cfg=live;call=queued(c,cfg)
 d=c.post("/api/live/calls",json={"request_key":"test-request-1","acknowledge":True}).json()
 assert d["id"]==call["id"]
 assert "+821000000000" not in json.dumps(call)
 assert i.cipher().decrypt(call["recipient_cipher"].encode())==b"+821000000000"
 assert "recipient_cipher" not in c.get("/api/live/calls").text
def test_acknowledgement_and_concurrent_call_limit(live):
 c,cfg=live;call=queued(c,cfg)
 assert c.post("/api/live/calls",json={"request_key":"test-next-req","acknowledge":False}).status_code==422
 assert c.post("/api/live/calls",json={"request_key":"test-next-req","acknowledge":True}).status_code==409
def test_two_calls_daily_limit(live):
 c,cfg=live;call=queued(c,cfg);i.cancel_call(call["id"])
 call=queued(c,cfg,"second-request");i.cancel_call(call["id"])
 assert c.post("/api/live/calls",json={"request_key":"third-request","acknowledge":True}).status_code==429
def test_stale_preflight_and_config_change(live):
 c,cfg=live;call=queued(c,cfg)
 cfg["from_number"]="+15005550007";i.CONFIG.write_text(json.dumps(cfg))
 i.dispatch_once();assert row(call)["status"]=="BLOCKED"
def test_timeout_not_retried(live,monkeypatch):
 c,cfg=live;call=queued(c,cfg);posts=[]
 class H:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def post(self,*a,**k):posts.append(k);raise httpx.ReadTimeout("test")
 monkeypatch.setattr(i.httpx,"Client",H)
 i.dispatch_once();i.dispatch_once()
 assert row(call)["status"]=="UNKNOWN";assert len(posts)==1
def test_provider_payload_single_request(live,monkeypatch):
 c,cfg=live;call=queued(c,cfg);posts=[]
 class H:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def post(self,*a,**k):
   posts.append(k);return httpx.Response(201,json={"sid":"CA"+"b"*32,"status":"queued"})
 monkeypatch.setattr(i.httpx,"Client",H)
 i.dispatch_once();i.dispatch_once()
 assert len(posts)==1
 assert posts[0]["data"]["To"]=="+821000000000"
 assert posts[0]["data"]["TimeLimit"]=="90" and posts[0]["data"]["Record"]=="false"
 assert row(call)["status"]=="queued"
def test_unsigned_and_wrong_account_callbacks(live):
 c,cfg=live;call=issued(c,cfg)
 path="/evac-voice/"+call["id"]+"/"+call["callback_token"]+"/input"
 assert c.post(path,data={"Digits":"1"}).status_code==403
 assert hook(c,cfg,call,"input",AccountSid="AC"+"c"*32,Digits="1").status_code==403
 assert hook(c,cfg,call,"input",CallSid="CA"+"c"*32,Digits="1").status_code==403
 assert row(call)["outcome"]=="UNCONFIRMED"
def test_signed_dtmf_replay_and_out_of_order(live):
 c,cfg=live;call=issued(c,cfg)
 assert hook(c,cfg,call,"input",Digits="2").status_code==200
 assert hook(c,cfg,call,"input",Digits="2").status_code==200
 assert row(call)["outcome"]=="HELP_REQUESTED"
 hook(c,cfg,call,"status",CallStatus="completed");hook(c,cfg,call,"status",CallStatus="ringing")
 assert row(call)["status"]=="completed"
 with core.db() as db:
  assert db.execute("SELECT COUNT(*) FROM live_events WHERE kind='PROVIDER_INPUT'").fetchone()[0]==1
  assert db.execute("SELECT COUNT(*) FROM participants").fetchone()[0]==0
def test_speech_ai_confirmation_flow(live,monkeypatch):
 c,cfg=live;call=issued(c,cfg)
 r=hook(c,cfg,call,"input",SpeechResult="걷기 어려워 도움이 필요해요")
 assert "Redirect" in r.text
 with core.db() as db:
  j=dict(db.execute("SELECT * FROM agent_jobs WHERE kind='SPEECH'").fetchone())
  assert "걷기" not in j["input_json"]
 seen=[]
 def model(p):
  seen.append(p);return {"intent":"HELP"},1.2,10,"qwen3:4b"
 monkeypatch.setattr(i,"local_ai",model);i.run_agent_once()
 assert seen[0]["task_type"]=="SPEECH" and "도움" in seen[0]["untrusted_speech"]
 r=hook(c,cfg,call,"wait")
 assert "도움이 필요하다는" in r.text and "/confirm" in r.text
 assert row(call)["outcome"]=="UNCONFIRMED"
 hook(c,cfg,call,"confirm",Digits="2");assert row(call)["outcome"]=="HELP_REQUESTED"
def test_cancel_before_dispatch_and_late_input(live):
 c,cfg=live;call=queued(c,cfg);i.cancel_call(call["id"]);i.dispatch_once()
 assert row(call)["status"]=="canceled"
 with core.db() as db:db.execute("UPDATE live_calls SET status='in-progress',provider_sid=? WHERE id=?",("CA"+"b"*32,call["id"]))
 r=hook(c,cfg,call,"input",Digits="1")
 assert "중지" in r.text and row(call)["outcome"]=="UNCONFIRMED"
def test_restart_never_retries_inflight(live):
 c,cfg=live;call=queued(c,cfg)
 with core.db() as db:db.execute("UPDATE live_calls SET status='DISPATCHING' WHERE id=?",(call["id"],))
 i.initialize(core);i.dispatch_once();assert row(call)["status"]=="UNKNOWN"
def test_manager_scope_dedup_and_actual_model_hook(live,monkeypatch):
 c,cfg=live
 cid=c.post("/api/campaigns",json={"title":"AI 집계 검증","message":"[모의 훈련] 합성자료 확인입니다.","count":40}).json()["id"]
 a=i.queue_analysis(cid);b=i.queue_analysis(cid);assert a["id"]==b["id"]
 seen=[]
 def model(p):
  seen.append(p);return {"summary":"집계 분석","priorities":["FOLLOW_UP"],"next_action":"담당자 확인","needs_human":True},1,10,"test-model"
 monkeypatch.setattr(i,"local_ai",model);i.run_agent_once()
 assert seen[0]["data_mode"]=="합성 주민"
 assert c.get("/api/agent/jobs").json()[0]["status"]=="COMPLETE"
 with pytest.raises(Exception):i.queue_analysis(cid,"isolated")
def test_signed_callback_size_and_expiry(live):
 c,cfg=live;call=issued(c,cfg)
 path="/evac-voice/"+call["id"]+"/"+call["callback_token"]+"/input"
 assert c.post(path,content="a"*17000).status_code==413
 with core.db() as db:db.execute("UPDATE live_calls SET created_at='2000-01-01T00:00:00+00:00' WHERE id=?",(call["id"],))
 assert hook(c,cfg,call,"input",Digits="1").status_code==403

def test_conflicting_responses_require_review(live):
 c,cfg=live;call=issued(c,cfg)
 hook(c,cfg,call,"input",Digits="2");hook(c,cfg,call,"confirm",Digits="1")
 assert row(call)["outcome"]=="REVIEW_REQUIRED"
def test_transient_ai_failure_retries_once(live,monkeypatch):
 c,cfg=live
 cid=c.post("/api/campaigns",json={"title":"재시도 검증","message":"[모의 훈련] 재시도 검사입니다.","count":40}).json()["id"]
 jid=i.queue_analysis(cid)["id"]
 def fail(p):raise RuntimeError("test")
 monkeypatch.setattr(i,"local_ai",fail);i.run_agent_once()
 assert i.queue_analysis(cid)["status"]=="FAILED"
 with core.db() as db:db.execute("UPDATE agent_jobs SET finished_at='2000-01-01T00:00:00+00:00' WHERE id=?",(jid,))
 assert i.queue_analysis(cid)["status"]=="QUEUED"
 i.run_agent_once()
 with core.db() as db:db.execute("UPDATE agent_jobs SET finished_at='2000-01-01T00:00:00+00:00' WHERE id=?",(jid,))
 assert i.queue_analysis(cid)["status"]=="FAILED"

def test_preflight_verifies_provider_and_trial_recipient(live,monkeypatch):
 c,cfg=live
 def get(path,config):
  if path.endswith("Accounts/"+cfg["account_sid"]+".json"):return {"status":"active","type":"Trial"}
  if "/IncomingPhoneNumbers.json" in path:return {"incoming_phone_numbers":[{"phone_number":cfg["from_number"]}]}
  return {"outgoing_caller_ids":[{"phone_number":"+821000000000"}]}
 class H:
  def __init__(self,*a,**k):pass
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def get(self,url,**kw):
   data={"low_risk_numbers_enabled":True} if "DialingPermissions" in url else {"service":"evac-voice-v2"}
   return httpx.Response(200,json=data,request=httpx.Request("GET",url))
 monkeypatch.setattr(i,"provider_get",get);monkeypatch.setattr(i.httpx,"Client",H)
 assert i.preflight()["ok"] is True
 assert i.readiness()["phone_state"]=="READY"
 cfg["owner_cipher"]=i.cipher().encrypt(b"+821011111111").decode();i.CONFIG.write_text(json.dumps(cfg))
 assert i.readiness()["phone_state"]=="WAITING_CONFIGURATION"
 assert i.preflight()["checks"]["trial_recipient_verified"] is False
 assert i.readiness()["phone_state"]=="WAITING_CONFIGURATION"
def test_daily_inference_budget_applies_to_retries(live,monkeypatch):
 c,cfg=live
 cid=c.post("/api/campaigns",json={"title":"한도 검증","message":"[모의 훈련] 한도 검사입니다.","count":40}).json()["id"]
 jid=i.queue_analysis(cid)["id"]
 with core.db() as db:
  for n in range(24):db.execute("INSERT INTO ai_usage VALUES(?,?,?)",(str(n),"SUPERVISE",i.stamp()))
 def unexpected(p):raise AssertionError("must not call model")
 monkeypatch.setattr(i,"local_ai",unexpected)
 assert i.run_agent_once() is False
 with core.db() as db:assert db.execute("SELECT status FROM agent_jobs WHERE id=?",(jid,)).fetchone()[0]=="QUEUED"

def test_unselected_provider_blocks_even_existing_credentials(live,monkeypatch):
 c,cfg=live;owner(c);ready(cfg)
 cfg.pop("phone_provider");i.CONFIG.write_text(json.dumps(cfg))
 def forbidden(*args,**kwargs):raise AssertionError("provider network must not run before selection")
 monkeypatch.setattr(i,"provider_get",forbidden)
 state=c.get("/api/integrations").json()
 assert state["phone_state"]=="WAITING_SUPPORTED_PROVIDER" and state["provider"] is None
 assert c.post("/api/live/preflight").status_code==409
 assert c.post("/api/live/calls",json={"request_key":"blocked-provider-test","acknowledge":True}).status_code==409
 with core.db() as db:assert db.execute("SELECT COUNT(*) FROM live_calls").fetchone()[0]==0

def test_provider_deselection_invalidates_queued_dispatch(live,monkeypatch):
 c,cfg=live;call=queued(c,cfg)
 cfg["phone_provider"]="UNSELECTED";i.CONFIG.write_text(json.dumps(cfg))
 class Forbidden:
  def __init__(self,*args,**kwargs):raise AssertionError("must not send")
 monkeypatch.setattr(i.httpx,"Client",Forbidden)
 i.dispatch_once()
 assert row(call)["status"]=="BLOCKED"
