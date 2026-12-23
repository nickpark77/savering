"""v4.4 모의 비교 — 같은 합성 마을에서 '현행(사람이 직접 전화)'과 '세이브링(동시 회선 자동 확인)'을 끝까지(현장 방문까지) 비교한다.
실측이 아니라 ASSUME 가정으로 만든 몬테카를로 모의 계산이다(400회 반복, 중앙값·90% 지점).
v4.4 추가: 현장 방문을 우선순위 대기열로 처리 — 도움 요청(알게 된 즉시) > 통신 두절 의심 반(알아챈 즉시) > 그 밖의 미확인(전화 확인 끝난 뒤).
양쪽 모두 같은 현장 확인자·같은 우선순위·같은 통신 두절 인지 규칙을 쓴다(공정 비교).
출력: evidence/v44-compare.json, evidence/v44-compare.md"""
import heapq,json,random,statistics as st
from pathlib import Path
OUT=Path(__file__).resolve().parents[1]/"evidence"
ASSUME={
 "answer_prob":0.65,"help_share":0.15,"unclear_share":0.20,
 "ring_s":(5,20),"no_answer_s":30,"fail_s":5,
 "manual_talk_s":(60,120),"manual_gap_s":(10,20),"ars_talk_s":(30,45),
 "manual_callers":2,"lines":10,"attempts":2,"field_staff":4,"visit_min":(10,20),"followup_tries":2,
}
RULES=["응답률은 매 시도 독립(한 번 걸 때마다 65% 확률로 받음). 받은 사람 중 도움 요청 15%, 결론 없는 응답 20%, 나머지는 대피 시작·안전.",
 "울리는 시간 5~20초 뒤 받음, 안 받으면 30초에서 끊음, 통신 두절 가구는 5초 만에 연결 실패.",
 "사람 통화: 설명·확인 60~120초 + 번호 찾기·기록 10~20초. 결론 없는 응답은 대화로 정리(20%는 도움 요청으로 밝혀짐).",
 "세이브링: 안내 음성·버튼 30~45초. 결론 없는 응답은 자동으로 판정하지 않고, 같은 담당자 2명이 이어서 최대 2회 직접 전화(운영 규칙, 받지 않으면 미확인으로 현장에 넘김).",
 "시도 순서: 전원 1회를 마친 뒤, 안 받거나 연결 실패한 분만 1회 더(1인당 총 2회, 앱 규칙과 같음). 회선·담당자는 비는 즉시 다음 번호를 건다.",
 "통신 두절 의심: 같은 반에서 연결 실패 4명 이상이고 그 반 발신의 60% 이상이면 표시(앱 resilience.py와 같은 규칙). 현행도 같은 규칙으로 알아챈다고 가정.",
 "현장 확인자 4명, 가구당 방문·확인 10~20분(이동 포함). 우선순위: 도움 요청(알게 된 즉시) > 통신 두절 의심 반(알아챈 즉시) > 그 밖의 미확인(전화 확인 끝난 뒤).",
 "마을은 4개 반, 통신 두절 시나리오에서는 1개 반(25%) 전원이 연결 실패."]
RUNS=400
def U(r,a):return r.uniform(*a)
def field(jobs,F,rng,a):
    """jobs: (release_s, prio, kind). 비는 확인자가 '이미 알려진 일 중 우선순위가 가장 높은 것'을 맡는다. 반환: 종류별 완료 시각 목록, 끝 시각, 총 작업 분."""
    jobs=sorted(jobs);free=[0.0]*F;heapq.heapify(free);pend=[];i=0;done={};end=0.0;work=0.0
    while i<len(jobs) or pend:
        t=heapq.heappop(free)
        while i<len(jobs) and jobs[i][0]<=t:heapq.heappush(pend,(jobs[i][1],jobs[i][0],jobs[i][2]));i+=1
        if not pend:
            t=max(t,jobs[i][0]);heapq.heappush(free,t);continue
        pr,rel,kind=heapq.heappop(pend);d=U(rng,a["visit_min"])*60;e=max(t,rel)+d
        work+=d;done.setdefault(kind,[]).append(e);end=max(end,e);heapq.heappush(free,e)
    return done,end,work
def run(n,mode,a,rng,outage=False):
    servers=a["manual_callers"] if mode=="manual" else a["lines"]
    area=[i%4 for i in range(n)];dead={i for i in range(n) if outage and area[i]==2}
    state={i:"PENDING" for i in range(n)};help_at={};t0=0.0;busy=0.0;fails={k:[0,0] for k in range(4)};outage_t=None;out_area=None
    for att in range(a["attempts"]):
        q=[i for i in range(n) if state[i] in ("PENDING","NO_ANSWER","FAILED")]
        if not q:break
        free=[t0]*servers;heapq.heapify(free);end=t0
        for i in q:
            s=heapq.heappop(free)
            if i in dead:d=a["fail_s"];res="FAILED"
            elif rng.random()<a["answer_prob"]:
                d=U(rng,a["ring_s"])+U(rng,a["manual_talk_s"] if mode=="manual" else a["ars_talk_s"])
                x=rng.random();res="HELP" if x<a["help_share"] else "UNCLEAR" if x<a["help_share"]+a["unclear_share"] else "OK"
                if mode=="manual" and res=="UNCLEAR":res="HELP" if rng.random()<0.2 else "OK"
            else:d=a["no_answer_s"];res="NO_ANSWER"
            if mode=="manual":d+=U(rng,a["manual_gap_s"]);busy+=d
            e=s+d;heapq.heappush(free,e);end=max(end,e);state[i]=res
            if res=="HELP":help_at.setdefault(i,e)
            if outage_t is None:
                f=fails[area[i]];f[1]+=1;f[0]+=res=="FAILED"
                if f[0]>=4 and f[0]>=0.6*f[1]:outage_t=e;out_area=area[i]
        t0=end
    list_t=t0
    if mode=="ars":
        for _try in range(a.get("followup_tries",1)):   # 결론 없는 응답에 사람이 다시 거는 횟수
            q=[i for i in range(n) if state[i]=="UNCLEAR"]
            if not q:break
            free=[t0]*a["manual_callers"];heapq.heapify(free);end=t0
            for i in q:
                s=heapq.heappop(free)
                if rng.random()<a["answer_prob"]:
                    d=U(rng,a["ring_s"])+U(rng,a["manual_talk_s"])+U(rng,a["manual_gap_s"])
                    state[i]="HELP" if rng.random()<0.2 else "OK"
                    if state[i]=="HELP":help_at.setdefault(i,s+d)
                else:d=a["no_answer_s"]+U(rng,a["manual_gap_s"])
                busy+=d;e=s+d;heapq.heappush(free,e);end=max(end,e)
            t0=end
    unconf=[i for i in range(n) if state[i] in ("NO_ANSWER","FAILED","UNCLEAR")]
    jobs=[(t,0,"help") for i,t in help_at.items() if state[i]=="HELP"]
    for i in unconf:
        if out_area is not None and area[i]==out_area and outage_t is not None:jobs.append((outage_t,1,"outage"))
        else:jobs.append((t0,2,"other"))
    done,fend,work=field(jobs,a["field_staff"],rng,a)
    h=done.get("help",[])
    return {"list_min":list_t/60,"done_min":t0/60,"field_min":fend/60,"help_visit_last_min":(max(h)/60 if h else None),
            "help_visit_mean_min":(sum(h)/len(h)/60 if h else None),"outage_min":(outage_t/60 if outage_t is not None else None),
            "staff_call_min":busy/60,"unconfirmed":len(unconf),"visits":len(jobs),"field_work_min":work/60,"help_n":len(h)}
KEYS=("list_min","done_min","field_min","help_visit_last_min","help_visit_mean_min","outage_min","staff_call_min","unconfirmed","visits","field_work_min","help_n")
def agg(rows,k):
    v=sorted(r[k] for r in rows if r[k] is not None)
    return {"median":round(st.median(v),1),"p90":round(v[int(0.9*(len(v)-1))],1)} if v else None
def sim(n,mode,a,outage=False):
    rng=random.Random(f"44-{n}-{mode}-{outage}-{json.dumps(a,sort_keys=True)}")
    rows=[run(n,mode,a,rng,outage) for _ in range(RUNS)];return {k:agg(rows,k) for k in KEYS}
res={"assumptions":ASSUME,"rules":RULES,"runs":RUNS,"compare":{},"capacity":{},"sensitivity":[]}
for n in (40,80):
    for sc in (False,True):
        res["compare"][f"{n}명{' · 통신 두절' if sc else ''}"]={"현행(사람 2명)":sim(n,"manual",ASSUME,sc),"세이브링(10회선)":sim(n,"ars",ASSUME,sc)}
for n in (40,80,500,2000):
    for L in (4,10,30):res["capacity"][f"{n}명·{L}회선"]=sim(n,"ars",ASSUME|{"lines":L})["list_min"]
for name,chg in (("응답률 50%",{"answer_prob":0.5}),("응답률 80%",{"answer_prob":0.8}),("사람 통화 짧게(40~80초)",{"manual_talk_s":(40,80)}),
                 ("사람 4명",{"manual_callers":4}),("세이브링 4회선",{"lines":4}),("안내 음성 길게(45~70초)",{"ars_talk_s":(45,70)}),
                 ("현장 확인자 2명",{"field_staff":2}),("후속 전화 1회만",{"followup_tries":1}),("방문 길게(20~40분)",{"visit_min":(20,40)})):
    a=ASSUME|chg;m=sim(80,"manual",a);s=sim(80,"ars",a);md=lambda x,k:x[k]["median"]
    res["sensitivity"].append({"case":name,"done":[md(m,"done_min"),md(s,"done_min")],"field":[md(m,"field_min"),md(s,"field_min")],"help_last":[md(m,"help_visit_last_min"),md(s,"help_visit_last_min")]})
(OUT/"v44-compare.json").write_text(json.dumps(res,ensure_ascii=False,indent=2))
f=lambda x:"—" if not x else f"{x['median']} ({x['p90']})"
L=["# v4.4 모의 비교 (가정 기반 모의 계산, 실측 아님)","",f"반복 {RUNS}회 · 중앙값(90% 지점) · 시간 단위 분","","## 계산 규칙","",*[f"- {x}" for x in RULES],"","## 비교","",
   "| 조건 | 방식 | 전화 확인 끝 | 도움 요청자 방문 완료(평균/마지막) | 통신 두절 파악 | 현장 확인 끝 | 방문 건수 | 확인자 총 작업(인·분) | 담당자 통화(인·분) | 최종 미확인 |","|---|---|---|---|---|---|---|---|---|---|"]
for k,v in res["compare"].items():
    for m,r in v.items():L.append(f"| {k} | {m} | {f(r['done_min'])} | {f(r['help_visit_mean_min'])} / {f(r['help_visit_last_min'])} | {f(r['outage_min'])} | {f(r['field_min'])} | {f(r['visits'])} | {f(r['field_work_min'])} | {f(r['staff_call_min'])} | {f(r['unconfirmed'])} |")
L+=["","## 처리 용량(세이브링 자동 전화 단계)","","| 대상·회선 | 중앙값(90% 지점) |","|---|---|",*[f"| {k} | {f(v)} |" for k,v in res["capacity"].items()],"","## 민감도(80명, 중앙값: 현행 / 세이브링)","",
   "| 가정 변경 | 전화 확인 끝 | 현장 확인 끝 | 도움 요청자 마지막 방문 |","|---|---|---|---|",*[f"| {r['case']} | {r['done'][0]} / {r['done'][1]} | {r['field'][0]} / {r['field'][1]} | {r['help_last'][0]} / {r['help_last'][1]} |" for r in res["sensitivity"]]]
(OUT/"v44-compare.md").write_text("\n".join(L)+"\n");print("\n".join(L[L.index("## 비교"):]))
