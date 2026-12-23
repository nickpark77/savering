import sys,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,integrations as i,httpx
i.CORE=app
results=[]
for text,want in [("걷기 어려워요. 이동을 도와주세요.","HELP"),("지금 집에서 나와 대피소로 이동을 시작했어요.","DEPARTED")]:
 result,duration,tokens,model=i.local_ai({"task_type":"SPEECH","untrusted_speech":text})
 results.append({"input":text,"expected":want,"actual":result,"duration":duration,"tokens":tokens,"model":model,"pass":result["intent"]==want})
 print(json.dumps(results[-1],ensure_ascii=False),flush=True)
with app.db() as db:jobs=[dict(r) for r in db.execute("SELECT id,status,result_json,model,duration,tokens FROM agent_jobs WHERE kind='SUPERVISE'")]
e={"timestamp":i.stamp(),"actual_model_inference":True,"provider_call_made":False,"speech_cases":results,"supervisor_jobs":jobs}
Path("evidence/v2-real-ai.json").write_text(json.dumps(e,ensure_ascii=False,indent=2))
assert all(r["pass"] for r in results)
