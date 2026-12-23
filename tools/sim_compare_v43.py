"""v4.3 모의 비교·처리 용량 계산 — 같은 합성 마을에서 '현행(사람이 직접 전화)'과 '세이브링(동시 회선 자동 확인)'을 비교한다.
실측이 아니라 아래 가정값으로 만든 몬테카를로 모의 계산이다. 가정은 모두 ASSUME에 적고, 민감도(가정 변경)로 결론이 유지되는지 본다.
출력: evidence/v43-compare.json, evidence/v43-compare.md"""
import heapq,json,random,statistics as st,sys
from pathlib import Path
OUT=Path(__file__).resolve().parents[1]/"evidence"
ASSUME={
 "answer_prob":0.65,            # 한 번 걸었을 때 받을 확률(주민 공통)
 "help_share":0.15,             # 받은 사람 중 도움 요청
 "unclear_share":0.20,          # 받은 사람 중 결론 없는 응답(세이브링은 미확인으로 남김, 사람 전화는 통화로 정리)
 "ring_s":(5,20),               # 받기까지 울리는 시간(균등분포, 초)
 "no_answer_s":30,              # 안 받으면 끊는 시간
 "fail_s":5,                    # 연결 실패(통신 두절)로 끝나는 시간
 "manual_talk_s":(60,120),      # 사람 통화: 상황 설명·대피 여부·도움 확인
 "manual_gap_s":(10,20),        # 사람 통화: 다음 번호 찾기·기록
 "ars_talk_s":(30,45),          # 세이브링: 안내 음성·버튼 응답
 "manual_callers":2,            # 현행: 이장 1 + 읍면 담당 1
 "lines":10,                    # 세이브링 동시 회선
 "attempts":2,                  # 1인당 총 2회(앱 규칙과 같음)
 "outage_share":0.25,           # 통신 두절 시나리오: 4개 반 중 1개 반 전원 연결 실패
 "field_staff":4,               # v4.3 전화 이후 현장 확인자(조력자·현장 담당) 수
 "visit_min":(10,20),           # v4.3 미확인 가구 1곳 방문·확인(이동 포함, 분)
}
RUNS=400
def U(r,a):return r.uniform(*a)
def run(n,mode,a,rng,outage=False):
    """mode='manual'|'ars'. 반환: 명단 확정 시각(분), 마지막 도움 요청 파악 시각, 통신 두절 파악 시각, 사람 통화 시간(분), 미확인 수."""
    servers=a["manual_callers"] if mode=="manual" else a["lines"]
    area=[i%4 for i in range(n)];dead={i for i in range(n) if outage and area[i]==2}
    state={i:"PENDING" for i in range(n)};t0=0.0;help_t=0.0;busy=0.0;fails={k:[0,0] for k in range(4)};outage_t=None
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
                if mode=="manual" and res=="UNCLEAR":res="HELP" if rng.random()<0.2 else "OK"   # 사람 통화는 대화로 결론을 낸다
            else:d=a["no_answer_s"];res="NO_ANSWER"
            if mode=="manual":d+=U(rng,a["manual_gap_s"]);busy+=d
            e=s+d;heapq.heappush(free,e);end=max(end,e);state[i]=res
            if res=="HELP":help_t=max(help_t,e)
            if outage_t is None:   # v4.3 공정 비교: 사람도 앱과 같은 규칙(같은 반 연결 실패 4명 이상·발신의 60% 이상)으로 알아챈다고 가정
                f=fails[area[i]];f[1]+=1;f[0]+=res=="FAILED"
                if f[0]>=4 and f[0]>=0.6*f[1]:outage_t=e
        t0=end
    list_t=t0;unconf_list=sum(1 for v in state.values() if v in ("NO_ANSWER","FAILED","UNCLEAR"))
    if mode=="ars":   # 공정 비교: 결론 없는 응답(UNCLEAR)은 같은 담당자 2명이 이어서 직접 전화해 정리한다
        q=[i for i in range(n) if state[i]=="UNCLEAR"];free=[t0]*a["manual_callers"];heapq.heapify(free);end=t0
        for i in q:
            s=heapq.heappop(free)
            if rng.random()<a["answer_prob"]:
                d=U(rng,a["ring_s"])+U(rng,a["manual_talk_s"]);state[i]="HELP" if rng.random()<0.2 else "OK"
                if state[i]=="HELP":help_t=max(help_t,s+d+0)
            else:d=a["no_answer_s"]
            d+=U(rng,a["manual_gap_s"]);busy+=d;e=s+d;heapq.heappush(free,e);end=max(end,e)
        t0=end
    unconf=sum(1 for v in state.values() if v in ("NO_ANSWER","FAILED","UNCLEAR"))
    # v4.3 전화 이후: 현장 확인자 F명이 미확인 가구를 방문(가구당 이동·확인 시간), 명단이 확정된 뒤 시작
    free=[t0]*a["field_staff"];heapq.heapify(free);fend=t0
    for _ in range(unconf):
        s=heapq.heappop(free);e=s+U(rng,a["visit_min"])*60;heapq.heappush(free,e);fend=max(fend,e)
    return {"list_min":list_t/60,"done_min":t0/60,"field_min":fend/60,"help_min":help_t/60,"outage_min":(outage_t/60 if outage_t is not None else None),"staff_call_min":busy/60,
            "unconfirmed_list":unconf_list,"unconfirmed":unconf}
def agg(rows,k):
    v=sorted(r[k] for r in rows if r[k] is not None)
    if not v:return None
    return {"median":round(st.median(v),1),"p90":round(v[int(0.9*(len(v)-1))],1)}
def sim(n,mode,a,outage=False,seed=42):
    rng=random.Random(f"{seed}-{n}-{mode}-{outage}-{json.dumps(a,sort_keys=True)}")
    rows=[run(n,mode,a,rng,outage) for _ in range(RUNS)]
    return {k:agg(rows,k) for k in ("list_min","done_min","field_min","help_min","outage_min","staff_call_min","unconfirmed_list","unconfirmed")}
res={"assumptions":ASSUME,"runs":RUNS,"compare":{},"capacity":{},"sensitivity":[]}
for n in (40,80):
    for sc in (False,True):
        key=f"{n}명{' · 통신 두절' if sc else ''}"
        res["compare"][key]={"현행(사람 2명)":sim(n,"manual",ASSUME,sc),"세이브링(10회선)":sim(n,"ars",ASSUME,sc)}
for n in (40,80,500,2000):
    for L in (4,10,30):
        res["capacity"][f"{n}명·{L}회선"]=sim(n,"ars",ASSUME|{"lines":L})["list_min"]
for name,chg in (("응답률 50%",{"answer_prob":0.5}),("응답률 80%",{"answer_prob":0.8}),("사람 통화 짧게(40~80초)",{"manual_talk_s":(40,80)}),
                 ("사람 4명",{"manual_callers":4}),("세이브링 4회선",{"lines":4}),("안내 음성 길게(45~70초)",{"ars_talk_s":(45,70)}),
                 ("현장 확인자 2명",{"field_staff":2}),("방문 길게(20~40분)",{"visit_min":(20,40)})):
    a=ASSUME|chg;m=sim(80,"manual",a);s=sim(80,"ars",a)
    res["sensitivity"].append({"case":name,"n":80,"manual_median_min":m["done_min"]["median"],"ars_median_min":s["done_min"]["median"],"ratio":round(m["done_min"]["median"]/s["done_min"]["median"],1),
                               "manual_field_min":m["field_min"]["median"],"ars_field_min":s["field_min"]["median"],"field_ratio":round(m["field_min"]["median"]/s["field_min"]["median"],1)})
(OUT/"v43-compare.json").write_text(json.dumps(res,ensure_ascii=False,indent=2))
L=["# v4.3 모의 비교·처리 용량 (가정 기반 모의 계산, 실측 아님)","",f"반복 {RUNS}회 · 중앙값(90% 지점) · 단위 분","","## 가정","",*[f"- {k}: {v}" for k,v in ASSUME.items()],"","## 현행 대비 비교","",
   "세이브링 행의 '전화 확인 끝'은 자동 2회 확인 뒤, 결론 없는 응답을 같은 담당자 2명이 직접 전화해 정리한 시각까지 포함한다.","",
   "통신 두절 파악은 양쪽 모두 같은 규칙(같은 반 연결 실패 4명 이상·발신의 60% 이상)이 충족된 시각이다. 현장 확인 끝은 전화 확인 끝 뒤 현장 확인자 4명이 미확인 가구를 방문해 마친 시각이다.","",
   "| 조건 | 방식 | 자동 확인 끝 | 전화 확인 끝(현장 명단 확정) | 현장 확인 끝 | 마지막 도움 요청 파악 | 통신 두절 파악 | 담당자 통화(인·분) | 최종 미확인(현장으로) |","|---|---|---|---|---|---|---|---|---|"]
f=lambda x:"—" if not x else f"{x['median']} ({x['p90']})"
for k,v in res["compare"].items():
    for m,r in v.items():L.append(f"| {k} | {m} | {f(r['list_min']) if m.startswith('세이브링') else '—'} | {f(r['done_min'])} | {f(r['field_min'])} | {f(r['help_min'])} | {f(r['outage_min'])} | {f(r['staff_call_min'])} | {f(r['unconfirmed'])} |")
L+=["","## 처리 용량(세이브링 자동 전화 단계: 전원 1회 + 안 받거나 연결 실패한 분만 1회 더)","","| 대상·회선 | 중앙값(90% 지점) |","|---|---|",*[f"| {k} | {f(v)} |" for k,v in res["capacity"].items()],"","## 민감도(80명, 전화 확인 끝 중앙값)","",
   "| 가정 변경 | 전화 확인 끝 현행 | 세이브링 | 배수 | 현장 확인 끝 현행 | 세이브링 | 배수 |","|---|---|---|---|---|---|---|",
   *[f"| {r['case']} | {r['manual_median_min']} | {r['ars_median_min']} | {r['ratio']}배 | {r['manual_field_min']} | {r['ars_field_min']} | {r['field_ratio']}배 |" for r in res["sensitivity"]]]
(OUT/"v43-compare.md").write_text("\n".join(L)+"\n")
print("\n".join(L[L.index("## 현행 대비 비교"):]))
