"""Offline eval of 응답 의도 분류(시험용): local model vs keyword rules on hand-labeled Korean sentences.
Sentences are synthetic test inputs (not resident data) and differ from the prompt examples."""
import json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import assistant as a
SET=[("다리를 다쳐서 혼자서는 못 나가요","HELP"),("할머니가 걷질 못하셔서 누가 와야 돼요","HELP"),("문이 안 열려서 갇혔어요","HELP"),
 ("휠체어라 혼자서는 못 움직여","HELP"),("우리 영감이 아파서 못 나가유","HELP"),("차가 없어서 갈 수가 없어요 좀 와 주세요","HELP"),
 ("숨이 차서 걸을 수가 없어","HELP"),("애들이랑 있는데 데리러 와 줄 수 있나요","HELP"),
 ("지금 대피소로 걸어가고 있어요","DEPARTED"),("아까 벌써 집에서 나왔어요","DEPARTED"),("아들 차 타고 회관 가는 중이에요","DEPARTED"),
 ("이미 학교 강당에 와 있어요","DEPARTED"),("짐 챙겨서 나가는 길이여","DEPARTED"),("동네 사람들이랑 같이 이동하고 있어","DEPARTED"),
 ("방금 출발했어요","DEPARTED"),("벌써 나와서 내려가고 있당께","DEPARTED"),
 ("잘 모르겠는데요","UNCLEAR"),("이거 무슨 전화예요?","UNCLEAR"),("여보세요? 안 들려요","UNCLEAR"),("나중에 다시 전화 주세요","UNCLEAR"),
 ("텔레비전 보고 있었어요","UNCLEAR"),("글쎄 가야 되나 말아야 되나","UNCLEAR"),("밥 먹고 생각해 볼게요","UNCLEAR"),("누가 시킨 거예요?","UNCLEAR")]
rows=[];ok_ai=ok_rule=0;lat=[]
for text,label in SET:
    rule=a.intent_fallback(text)["intent"]
    try:out,d,m=a.model_call(a.INTENT_SYS,{"task_type":"SPEECH","untrusted_speech":text},a.IntentOut,40);ai=out["intent"];lat.append(d)
    except Exception as e:ai="ERROR:"+type(e).__name__;d=None
    ok_ai+=ai==label;ok_rule+=rule==label
    rows.append({"text":text,"label":label,"ai":ai,"rule":rule,"ai_ok":ai==label,"rule_ok":rule==label,"disagree":ai!=rule,"seconds":d})
    print(label,ai,rule,text,flush=True)
n=len(SET)
res={"n":n,"labels":{k:sum(1 for _,l in SET if l==k) for k in ("HELP","DEPARTED","UNCLEAR")},"ai_accuracy":round(ok_ai/n,3),"rule_accuracy":round(ok_rule/n,3),
     "ai_correct":ok_ai,"rule_correct":ok_rule,"disagreements":sum(r["disagree"] for r in rows),
     "disagreement_flag_catches_ai_errors":sum(1 for r in rows if not r["ai_ok"] and r["disagree"]),
     "ai_seconds_avg":round(sum(lat)/len(lat),2) if lat else None,"model":"qwen3:4b (local)","prompt":"v3.6.1 definitions + few-shot",
     "note":"평가 문장은 시험용 합성 문장이며 프롬프트 예시와 다르다. 라벨은 개발자가 지정.","rows":rows}
out=Path(__file__).resolve().parents[1]/"evidence/v361-intent-eval.json";out.write_text(json.dumps(res,ensure_ascii=False,indent=2))
print(json.dumps({k:v for k,v in res.items() if k!="rows"},ensure_ascii=False))
