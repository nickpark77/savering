"""v4.1 지시문 후보를 개발용 문장(v40 166개)으로 비교한다. 최종 성능은 홀드아웃(tools/intent_holdout_v41.json)으로만 보고한다.
사용: python tools/tune_intent_v41.py <지시문.txt> [--holdout]"""
import json,sys,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import assistant as a
sys.argv,args=sys.argv[:1],sys.argv[1:]
import importlib.util
spec=importlib.util.spec_from_file_location("ev",Path(__file__).with_name("eval_intent_v40.py"));ev=importlib.util.module_from_spec(spec);spec.loader.exec_module(ev)
prompt=Path(args[0]).read_text().strip() if args and args[0]!="CURRENT" else a.INTENT_SYS
if "--holdout" in args:
    H=json.loads((Path(__file__).with_name("intent_holdout_v41.json")).read_text());SET=[(r["text"],r["label"]) for r in H["rows"]]
else:SET=ev.SET
def one(t):
    for k in range(4):
        try:return a.model_call(prompt,{"task_type":"SPEECH","untrusted_speech":t},a.IntentOut,40)[0]["intent"]
        except Exception as e:err=e;time.sleep(1+k)
    raise err
rows=[]
for t,l in SET:rows.append((t,l,one(t),a.intent_fallback(t)["intent"]))
n=len(rows);ok=sum(r[2]==r[1] for r in rows)
by={k:(sum(1 for r in rows if r[1]==k and r[2]==k),sum(1 for r in rows if r[1]==k)) for k in ("HELP","DEPARTED","UNCLEAR")}
danger=sum(1 for r in rows if r[1]!="DEPARTED" and r[2]=="DEPARTED");nd=sum(1 for r in rows if r[1]!="DEPARTED")
miss_help=sum(1 for r in rows if r[1]=="HELP" and r[2]!="HELP")
agree=[r for r in rows if r[2]==r[3]];agree_ok=sum(r[2]==r[1] for r in agree)
res={"n":n,"acc":round(ok/n,4),"by":by,"danger":f"{danger}/{nd}","help_missed":miss_help,"agree_n":len(agree),"agree_acc":round(agree_ok/max(1,len(agree)),4),
     "errors":[f"{r[1]}->{r[2]} | {r[0]}" for r in rows if r[2]!=r[1]]}
print(json.dumps(res,ensure_ascii=False,indent=1))
if len(args)>1 and args[-1].endswith(".json"):Path(args[-1]).write_text(json.dumps(res|{"rows":[{"text":r[0],"label":r[1],"ai":r[2],"rule":r[3]} for r in rows],"prompt":prompt},ensure_ascii=False,indent=2))
