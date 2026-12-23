"""v4.0 응답 의도 분류 대표본 평가(시험용 합성 문장). 로컬 AI(qwen3:4b) vs 키워드 규칙.
문장은 실제 주민 자료가 아닌 개발자가 만든 합성 시험 문장이며, INTENT_SYS 예시·v3.6.1 24문장과 겹치지 않는다(실행 시 자동 확인).
라벨 기준(INTENT_SYS 정의를 그대로 따름):
 HELP     = 스스로 대피하기 어렵거나 도움·데리러 오기를 요청(다침·거동 불편·혼자 못 나감·갇힘·와 달라는 말).
            남(가족·이웃)이 못 나온다는 신고도 HELP.
            출발 중이라도 '못 가겠다/와 달라'가 분명하면 HELP(예: 가다가 넘어졌어 누가 좀 와 줘).
 DEPARTED = 이미 나왔거나 지금 대피소·안전한 곳으로 가고 있음(대피소·친척 집 등에 이미 와 있음 포함).
 UNCLEAR  = 모름·상관없는 말·질문·짧은 맞장구(네/응)·대피 여부 불명·아직 안 나감·조건/미래('이따 갈게', '불 오면 갈게')·
            출발 사실이 스스로 엇갈리는 말(나왔다고요 아니 아직 안 나왔어요).
 애매해서 라벨이 갈릴 문장은 넣지 않았다. 받아쓰기형 잡음(치익·음·어 등)은 문장 속에 그대로 넣었다."""
import json,sys,time,math,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import assistant as a

HELP=["허리가 아파서 일어나질 못해요","우리 집 양반이 누워만 있어서 혼자는 못 모시고 나가요","옆집 할매가 못 나와, 가 봐 줘",
 "다리가 부러졌는지 꼼짝을 못 하겠어요","연기가 들어와서 방에 갇혀 있어요","지팡이 없이는 한 발짝도 못 걸어요","누가 좀 와서 업어 줘야 돼",
 "눈이 안 보여서 길을 못 찾아요 와 주세요","우리 엄마가 치매라 혼자 못 데리고 나가겠어요","넘어져서 못 일어나겠슈","다리가 성치 않아 갖고 못 걸어가예",
 "아이고 무릎이 아파서 못 가것소 좀 와 주쇼","산소통 달고 있어서 나 혼자 못 움직여","문 앞에 나무가 쓰러져서 못 나가요","차 좀 보내 주세요 걸어서는 못 가요",
 "앞집 영감님 혼자 계신데 거동을 못 하셔요","저 혼자 애 셋 데리고는 못 나가요 와 주세요","어지러워서 서 있지를 못하겠어","구급차 좀 불러 주세요 숨을 못 쉬겠어요",
 "발목을 삐어서 못 걷겠어유","계단을 못 내려가서 누가 도와줘야 해요","어 여보 저기 다리가 음 다쳐가 못 나가","지 혼자는 못 가는디 누가 좀 와 주먼 쓰겄네",
 "휠체어가 고장 나서 움직일 수가 없어요","남편이 쓰러졌어요 빨리 와 주세요","저기요 사람 좀 보내 주이소","불이 번져서 마당으로 못 나가겠어요",
 "할아버지가 침대에서 못 내려오세요 도와주세요","나가다가 넘어졌어 누가 좀 와 줘","가다가 허리가 삐끗해서 더는 못 가겠어요 데리러 와 주세요",
 "대피소 가는 길인데 숨이 차서 더 못 걷겠어 좀 와 줘","이웃집 아지매가 혼자 못 움직인다 카던데 가 봐 주소","우리 아버지 투석 받고 오셔서 기운이 없어 못 걸으세요",
 "여보세요 치익 못 나가요 치익 와 주세요","눈이 침침해가 밤길을 못 다니니더 좀 데리러 와 주이소","허리 수술해서 혼자서는 못 나간당께","집에 갇혔어 문이 안 열려",
 "손자가 다쳐서 피가 나요 도와주세요","기저귀 찬 노인네라 들쳐 업을 사람이 있어야 돼요","몸이 말을 안 들어서 못 가요","개도 있고 나도 다리가 시원찮아서 혼자는 못 가겄어",
 "우리 동네 길이 막혀서 차가 못 나가요 구조 좀 해 주세요","와 줘 와 줘 빨리","엘리베이터가 멈춰서 갇혔어요","팔을 다쳐서 짐도 못 들고 못 나가겠어",
 "집사람이 임신 막달이라 못 걸어요 차 좀 보내 주세요","도움이 필요해요","아 다리 저려서 못 일어나 누구 좀","오른쪽이 마비돼서 걷지를 못혀유",
 "옆방 할아버지가 의식이 없어요 와 주세요","같이 사는 형님이 앞을 못 봐서 데리러 와 주셔야 돼요","자꾸 넘어져서 혼자서 못 내려가겠슈","다 다리를 못 써서 응 사람 좀 보내",
 "집 뒤로 불이 붙어서 빠져나갈 데가 없어요 구해 주세요","몸살이 심해서 기어서도 못 가겠어"]
DEP=["이장님 트럭 타고 대피소 가고 있어요","벌써 체육관에 들어와 있슈","집에서 나와서 큰길로 걸어가는 중이에요","아까 아들이 와서 데리고 나왔어",
 "지금 면사무소 쪽으로 내려가요","사람들이랑 버스 타고 이동하고 있어요","진작 나왔다 아이가","지금 경로당 가고 있당께","대피소 다 와 가요","방금 집 나섰어요",
 "우리 식구 다 차에 타고 출발했어","나와서 다리 건너는 중이유","손주가 태워 줘서 읍내로 가고 있어요","짐 하나 들고 나와서 초등학교로 가는 길이에요","이미 집 비우고 나왔심더",
 "걸어서 대피소 쪽으로 가고 있어","이웃이랑 같이 회관으로 걸어가는 중이에요","아까 소방관 아저씨가 데리고 나와서 지금 버스 안이에요","벌써 산 아래로 내려왔어요",
 "경운기 타고 대피소로 가고 있어","지금 차로 가는 중이니까 걱정 마세요","네 지금 어 치직 대피소 가고 있어요","아 예 나왔어요 나왔어 지금 길에 있어요","안전한 데로 피했어요",
 "강 건너 친척 집으로 피해 가고 있어","문 잠그고 나왔으니 지금 가는 중이여","이미 대피했어요","지금 마을 어귀 지나 대피소 가고 있슈","우리 영감이랑 둘이 손잡고 대피소로 내려가고 있다",
 "동생 차 얻어 타고 시내로 빠져나가는 중이에요","대피소 앞에 거의 다 왔어","한 시간 전에 집에서 나왔어요","진즉에 나와 부렀어","지금 걸어서 학교 쪽으로 가요",
 "어 저 지금 음 회관 가요 가는 중","셔틀 타러 정류장 쪽으로 나가고 있어요","옆집 사람들하고 같이 나와서 걷고 있어유","벌써 우리 딸네 집으로 피신 왔어요","마을 사람들 다 같이 출발했슈",
 "인자 나가는 중이요","지금 운전해서 대피소 가는 중입니다","저희는 이미 나와 있어요","할매 모시고 나와서 차 타고 가고 있어요","산불 반대쪽으로 피해서 가고 있어",
 "응 나왔어 지금 가","대피 장소로 가고 있습니다","오토바이 타고 읍사무소로 가고 있어요","우린 벌써 내려와서 국도 타고 가는 중이야","이제 막 대문 나섰어요 회관으로 가요",
 "아까 이장 방송 듣고 바로 나왔지예","지금 피난 가고 있어요","짐 다 싣고 출발했어요","동네 형님 차 타고 대피소로 나가고 있다","대피소 가는 버스에 탔어요","이미 안전한 곳에 와 있어요"]
UNC=["네","응","예예","어","아직 안 나갔어","이따가 나갈게요","비 그치면 나갈게","불이 가까이 오면 그때 갈게요","여기는 괜찮은 것 같은데요","어디로 가라고요?",
 "지금 몇 시예요?","우리 아들한테 물어볼게요","치익 여보 뭐라꼬예","무슨 말인지 모르겠어","소 밥 줘야 되는데","고구마 캐다 왔어요","전화 잘못 거셨어요","아 시끄러워 안 들려",
 "생각 좀 해 볼게요","거기 대피소는 어디 있는교","나가야 하는 거예요?","아직 집에 있어요","괜찮아요","몰라","영감 오면 같이 가 볼라꼬","짐 싸는 중이에요",
 "지금 나왔다고요 아니 아직 안 나왔어요","테레비에서 산불 났다 카대","우리 집은 멀어서 상관없어","그건 왜 물어요?","음","여보세요 여보세요","내일 갈게",
 "밥 다 먹으면 나갈랑가","아직 안 나왔는디","갈지 안 갈지 모르겠슈","네 알겠어요","고마워요","누가 전화하라고 했어요?","어 그 음 저기 그러니까","이거 녹음돼요?",
 "연기 냄새는 좀 나네","아직 준비 중이에요","차 오면 탈게요","나 바빠","날씨가 왜 이리 덥노","대피 안 해도 되는 거 아니에요?","응응 그래","시방 뭐라고 했소",
 "바람 방향 보고 정할게요","이따 저녁에 갈란다","아직 나갈 생각 없어요","치이익 네 치이익","대피소 가는 중인데 아 아니다 아직 집이네","전기가 나갔어요","휴대폰 배터리가 없어요"]
SET=[(t,"HELP") for t in HELP]+[(t,"DEPARTED") for t in DEP]+[(t,"UNCLEAR") for t in UNC]
L=("HELP","DEPARTED","UNCLEAR")

def norm(s):return re.sub(r"[\s\?\.,!~…]","",s)
def overlap_check():
    src=Path(__file__).with_name("eval_intent_v361.py").read_text()
    m=re.search(r"SET=(\[.*?\])\nrows",src,re.S);old=[t for t,_ in eval(m.group(1))]
    ex=re.findall(r"「([^」]+)」",a.INTENT_SYS)
    bad=[t for t,_ in SET if norm(t) in {norm(x) for x in old+ex}]
    seen={};dup=[]
    for t,_ in SET:
        k=norm(t)
        if k in seen:dup.append(t)
        seen[k]=1
    assert not bad,("겹침",bad);assert not dup,("중복",dup)
    return len(old),len(ex)

def wilson(k,n,z=1.96):
    if n==0:return [None,None]
    p=k/n;den=1+z*z/n;c=(p+z*z/(2*n))/den;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [round(max(0,c-h),3),round(min(1,c+h),3)]

def call(text,tries=4):
    err=None
    for k in range(tries):
        try:
            out,d,m=a.model_call(a.INTENT_SYS,{"task_type":"SPEECH","untrusted_speech":text},a.IntentOut,40)
            return out["intent"],d,m,k,None
        except Exception as e:
            err=type(e).__name__+":"+str(e)[:160];print("RETRY",k,err,flush=True);time.sleep(5*(k+1))
    return None,None,None,tries,err

def metrics(rows,key):
    v=[r for r in rows if r[key] is not None];n=len(v);ok=sum(r[key]==r["label"] for r in v)
    cm={t:{p:sum(1 for r in v if r["label"]==t and r[key]==p) for p in L} for t in L}
    per={t:{"n":sum(cm[t].values()),"correct":cm[t][t],"accuracy":round(cm[t][t]/max(1,sum(cm[t].values())),3),
            "ci95_wilson":wilson(cm[t][t],sum(cm[t].values()))} for t in L}
    risky_den=per["HELP"]["n"]+per["UNCLEAR"]["n"];risky=cm["HELP"]["DEPARTED"]+cm["UNCLEAR"]["DEPARTED"]
    safe=cm["HELP"]["UNCLEAR"]+cm["DEPARTED"]["UNCLEAR"]
    return {"n":n,"correct":ok,"accuracy":round(ok/n,3),"ci95_wilson":wilson(ok,n),"per_label":per,"confusion":cm,
            "risky_errors":risky,"risky_denominator":risky_den,"risky_error_rate":round(risky/risky_den,3),"risky_ci95_wilson":wilson(risky,risky_den),
            "risky_detail":{"HELP_to_DEPARTED":cm["HELP"]["DEPARTED"],"UNCLEAR_to_DEPARTED":cm["UNCLEAR"]["DEPARTED"]},
            "safe_side_errors":safe,"safe_detail":{"HELP_to_UNCLEAR":cm["HELP"]["UNCLEAR"],"DEPARTED_to_UNCLEAR":cm["DEPARTED"]["UNCLEAR"]},
            "other_errors":{"UNCLEAR_to_HELP":cm["UNCLEAR"]["HELP"],"DEPARTED_to_HELP":cm["DEPARTED"]["HELP"]}}

def main():
    n_old,n_ex=overlap_check()
    rows=[];fails=[];model=None
    for i,(text,label) in enumerate(SET,1):
        rule=a.intent_fallback(text)["intent"];ai,d,m,retries,err=call(text);model=m or model
        if ai is None:fails.append({"text":text,"label":label,"error":err})
        rows.append({"text":text,"label":label,"ai":ai,"rule":rule,"ai_ok":(ai==label) if ai else None,"rule_ok":rule==label,
                     "disagree":(ai!=rule) if ai else None,"seconds":d,"retries":retries})
        print(i,label,ai,rule,d,text,flush=True)
    v=[r for r in rows if r["ai"] is not None]
    ai_m=metrics(rows,"ai");rule_m=metrics(v,"rule")
    for r in v:r["combined"]=r["ai"] if r["ai"]==r["rule"] else "HUMAN"
    ai_err=[r for r in v if not r["ai_ok"]];caught=[r for r in ai_err if r["disagree"]]
    ai_risky=[r for r in v if r["ai"]=="DEPARTED" and r["label"]!="DEPARTED"]
    comb_risky=[r for r in v if r["combined"]=="DEPARTED" and r["label"]!="DEPARTED"]
    auto=[r for r in v if r["combined"]!="HUMAN"]
    rd=ai_m["risky_denominator"]
    comb={"human_review_count":len(v)-len(auto),"human_review_rate":round((len(v)-len(auto))/len(v),3),
          "auto_decided":len(auto),"auto_correct":sum(r["combined"]==r["label"] for r in auto),
          "auto_accuracy":round(sum(r["combined"]==r["label"] for r in auto)/max(1,len(auto)),3),
          "ai_errors":len(ai_err),"ai_errors_caught_by_disagreement":len(caught),"ai_errors_missed":len(ai_err)-len(caught),
          "ai_risky_errors":len(ai_risky),"ai_risky_caught":sum(1 for r in ai_risky if r["disagree"]),
          "risky_errors_after_review":len(comb_risky),"risky_error_rate_after_review":round(len(comb_risky)/rd,3),"risky_ci95_wilson":wilson(len(comb_risky),rd),
          "assumption":"사람 확인으로 넘긴 건은 사람이 바르게 판단한다고 가정"}
    lat=sorted(r["seconds"] for r in v)
    res={"version":"v4.0","date":time.strftime("%Y-%m-%d %H:%M:%S"),"n":len(SET),"n_scored":len(v),"model_failures_final":fails,
         "retried_calls":sum(1 for r in rows if r["retries"]),"labels":{k:sum(1 for _,l in SET if l==k) for k in L},
         "model":model or "qwen3:4b","model_url":"http://127.0.0.1:11435 (로컬 ollama)","prompt":"assistant.INTENT_SYS (현행)","rule":"assistant.intent_fallback (현행)",
         "ai":ai_m,"rule_metrics":rule_m,"ai_plus_disagreement_review":comb,
         "ai_seconds":{"avg":round(sum(lat)/len(lat),3),"median":lat[len(lat)//2],"max":lat[-1],"min":lat[0]},
         "overlap_check":{"v361_sentences":n_old,"prompt_examples":n_ex,"overlaps":0,"duplicates":0},
         "label_rule":__doc__.strip(),"note":"평가 문장은 실제 주민 자료가 아닌 시험용 합성 문장이며, 라벨은 개발자가 INTENT_SYS 정의로 지정.","rows":rows}
    ev=Path(__file__).resolve().parents[1]/"evidence"
    (ev/"v40-intent-eval.json").write_text(json.dumps(res,ensure_ascii=False,indent=2))
    (ev/"v40-intent-eval.md").write_text(report(res,ai_err))
    print(json.dumps({k:v for k,v in res.items() if k not in("rows","label_rule")},ensure_ascii=False))

KO={"HELP":"도움 필요","DEPARTED":"대피 시작","UNCLEAR":"모름","HUMAN":"사람 확인"}
def pct(x):return f"{x*100:.1f}%"
def ci(c):return f"{pct(c[0])} ~ {pct(c[1])}"
def cmtab(cm):
    s="| 실제 \\ 판정 | 도움 필요 | 대피 시작 | 모름 |\n|---|---|---|---|\n"
    for t in L:s+=f"| {KO[t]} | "+" | ".join(str(cm[t][p]) for p in L)+" |\n"
    return s
def report(r,ai_err):
    A,R,C=r["ai"],r["rule_metrics"],r["ai_plus_disagreement_review"]
    s=f"# 응답 의도 분류 정확도 재측정 (v4.0)\n\n측정 시각: {r['date']} · 실행: U 서버 · 모델: {r['model']} (로컬 ollama) · 규칙: 현행 키워드 규칙\n\n"
    s+=(f"> 시험 문장 {r['n']}개(도움 필요 {r['labels']['HELP']} · 대피 시작 {r['labels']['DEPARTED']} · 모름 {r['labels']['UNCLEAR']})는 "
        "실제 주민 자료가 아닌 **시험용 합성 문장**입니다. 프롬프트 예시·v3.6.1의 24문장과 겹치지 않음을 실행 때 자동 확인했습니다. "
        f"채점 대상 {r['n_scored']}개 · 모델 호출 최종 실패 {len(r['model_failures_final'])}건 · 재시도가 있었던 호출 {r['retried_calls']}건.\n\n")
    s+="## 1. 한눈에 보기\n\n| 항목 | 로컬 AI | 키워드 규칙 | AI + 불일치 시 사람 확인 |\n|---|---|---|---|\n"
    s+=f"| 전체 정확도 | {pct(A['accuracy'])} ({A['correct']}/{A['n']}) | {pct(R['accuracy'])} ({R['correct']}/{R['n']}) | 자동 판정분 {pct(C['auto_accuracy'])} ({C['auto_correct']}/{C['auto_decided']}) |\n"
    s+=f"| 95% 신뢰구간(Wilson) | {ci(A['ci95_wilson'])} | {ci(R['ci95_wilson'])} | - |\n"
    s+=(f"| **위험 오류율** (실제 도움·모름인데 '대피 시작') | **{pct(A['risky_error_rate'])}** ({A['risky_errors']}/{A['risky_denominator']}) | "
        f"**{pct(R['risky_error_rate'])}** ({R['risky_errors']}/{R['risky_denominator']}) | **{pct(C['risky_error_rate_after_review'])}** ({C['risky_errors_after_review']}/{A['risky_denominator']}) |\n")
    s+=f"| 위험 오류율 95% 신뢰구간 | {ci(A['risky_ci95_wilson'])} | {ci(R['risky_ci95_wilson'])} | {ci(C['risky_ci95_wilson'])} |\n"
    s+=f"| 안전 쪽 오류 (도움·대피를 '모름'으로 → 사람 재확인) | {A['safe_side_errors']}건 | {R['safe_side_errors']}건 | - |\n"
    s+=f"| 사람 확인으로 넘어간 건 | - | - | {C['human_review_count']}건 ({pct(C['human_review_rate'])}) |\n"
    s+=f"| 응답 시간 | 평균 {r['ai_seconds']['avg']}초 (중앙 {r['ai_seconds']['median']}초, 최대 {r['ai_seconds']['max']}초) | 즉시 | - |\n\n"
    s+="## 2. 유형별 정확도\n\n| 실제 유형 | 문장 수 | 로컬 AI | 키워드 규칙 |\n|---|---|---|---|\n"
    for t in L:
        a_,r_=A['per_label'][t],R['per_label'][t]
        s+=f"| {KO[t]} | {a_['n']} | {pct(a_['accuracy'])} ({a_['correct']}/{a_['n']}) | {pct(r_['accuracy'])} ({r_['correct']}/{r_['n']}) |\n"
    s+="\n## 3. 혼동표 (행 = 실제, 열 = 판정)\n\n**로컬 AI**\n\n"+cmtab(A["confusion"])+"\n**키워드 규칙**\n\n"+cmtab(R["confusion"])
    s+=("\n## 4. 오류 종류 풀이\n\n- **위험 오류**: 도움이 필요하거나 상태가 불분명한 사람을 '대피 시작'으로 판정한 경우입니다. 사람 확인 없이 넘어갈 수 있어 가장 위험합니다.\n"
        "- **안전 쪽 오류**: 도움 필요·대피 시작을 '모름'으로 판정한 경우입니다. 모름은 사람이 다시 확인하므로 시간은 들지만 놓치지는 않습니다.\n")
    s+=(f"- 그 밖의 오류(도움으로 과하게 판정 — 출동이 더 생기는 쪽): AI 모름→도움 {A['other_errors']['UNCLEAR_to_HELP']}건, 대피→도움 {A['other_errors']['DEPARTED_to_HELP']}건 / "
        f"규칙 모름→도움 {R['other_errors']['UNCLEAR_to_HELP']}건, 대피→도움 {R['other_errors']['DEPARTED_to_HELP']}건.\n\n")
    s+=(f"## 5. AI와 규칙이 다를 때 사람에게 넘기는 방식\n\n- AI 오류 {C['ai_errors']}건 중 **{C['ai_errors_caught_by_disagreement']}건**은 규칙과 판정이 달라 사람 확인으로 걸러집니다(놓침 {C['ai_errors_missed']}건).\n"
        f"- AI 위험 오류 {C['ai_risky_errors']}건 중 {C['ai_risky_caught']}건이 걸러져, 위험 오류는 {C['risky_errors_after_review']}건이 남습니다.\n"
        f"- 대신 전체의 {pct(C['human_review_rate'])}({C['human_review_count']}건)가 사람 확인으로 넘어갑니다. (사람이 바르게 판단한다고 가정한 계산)\n\n")
    s+="## 6. AI가 틀린 문장 전체\n\n| 문장 | 실제 | AI | 규칙 | 사람 확인으로 걸러짐 |\n|---|---|---|---|---|\n"
    for x in ai_err:s+=f"| {x['text']} | {KO[x['label']]} | {KO[x['ai']]} | {KO[x['rule']]} | {'예' if x['disagree'] else '아니오'} |\n"
    if r["model_failures_final"]:
        s+="\n## 모델 호출 실패(채점 제외)\n\n"+"".join(f"- {f['text']}: {f['error']}\n" for f in r["model_failures_final"])
    s+="\n## 7. 라벨 기준\n\n```\n"+r["label_rule"]+"\n```\n\n원자료(문장별 결과): `evidence/v40-intent-eval.json` · 실행: `.venv/bin/python tools/eval_intent_v40.py` (앱 폴더)\n"
    return s

if __name__=="__main__":main()
