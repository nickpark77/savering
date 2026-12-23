"""v4.0 통신 두절 추정 · 재난 유형 · 판정 원칙 — 읽기 전용 계산만 한다(상태 변경 없음).

통신 두절 추정: 같은 반(area)에서 '연결 실패(FAILED)'가 몰리면 기지국 소실·정전 등으로 전화가 닿지 않는
구역일 가능성이 높다. 이때 재발신은 같은 이유로 실패하므로 현장 출동·이장 연락을 먼저 권한다.
'미응답(NO_ANSWER)'은 신호가 간 것이므로 두절 근거에 넣지 않는다.
"""
HAZARDS={"WILDFIRE":"산불","FLOOD":"호우·침수","HEAT":"폭염","COLD":"한파","CHECK":"평시 연락 점검"}
# 1번 응답의 뜻(재난 유형별). 상태 값은 같은 DEPARTED를 쓰되 화면 말만 바꾼다.
GO_LABEL={"WILDFIRE":"대피 시작","FLOOD":"대피 시작","HEAT":"쉼터 이동·안전","COLD":"쉼터 이동·안전","CHECK":"연락 확인"}
OUTAGE_MIN=4        # 연결 실패 최소 인원
OUTAGE_RATIO=0.6    # 발신한 사람 중 연결 실패 비율

PRINCIPLES=[
 "AI는 주민 상태를 바꾸지 않습니다. 분류·추천·초안만 만들고, 상태는 담당자의 버튼과 기록으로만 바뀝니다.",
 "도착은 현장 확인자가 확인 방법과 근거를 남겨야만 '도착 확인'이 됩니다. 전화 응답은 도착이 아닙니다.",
 "애매하면 사람에게 넘깁니다. AI가 '모름'으로 보거나 AI와 키워드 규칙의 판단이 다르면 재확인 대상입니다.",
 "같은 반에서 연결 실패가 몰리면 통신 두절의 단서로 보고 '통신 두절 의심'으로 묶어, 재발신보다 현장 확인·이장 연락을 먼저 추천합니다. 직접 도움을 요청한 분이 그보다 먼저입니다.",
 "모든 승인·발신·조치는 누가, 언제, 무엇을 근거로 했는지 감사 기록에 남습니다.",
]

def outages(people,calls=None):
    """calls(v4.3)가 있으면 전화 연결 단위로 센다: 3인 가구 집 전화 실패 1건 = 연결 실패 1건. 없으면 사람 단위(이전 방식)."""
    g={}
    for p in people:
        a=p.get("area") or ""
        if not a:continue
        r=g.setdefault((p["zone"],a),{"zone":p["zone"],"area":a,"total":0,"attempted":0,"failed":0,"responded":0,"open":0})
        r["total"]+=1
        if calls is None:
            r["attempted"]+=p["contact"] in ("RESPONDED","NO_ANSWER","FAILED")
            r["failed"]+=p["contact"]=="FAILED"
        r["responded"]+=p["contact"]=="RESPONDED"
        r["open"]+=p["contact"]!="RESPONDED" and p["evacuation"]!="ARRIVAL_CONFIRMED"
    for c in calls or []:
        r=g.get((c["zone"],c.get("area") or ""))
        if r:r["attempted"]+=1;r["failed"]+=c["result"]=="failed"
    unit="건" if calls is not None else "명"
    out=[]
    for r in g.values():
        if r["failed"]>=OUTAGE_MIN and r["failed"]>=OUTAGE_RATIO*r["attempted"]:
            out.append(r|{"label":r["zone"]+" "+r["area"],"unit":unit,
                          "reason":f"연결 실패 {r['failed']}{unit} / 발신 {r['attempted']}{unit}"+(" (전화 연결 기준)" if calls is not None else "")+" — 기지국 소실·정전 등 통신 두절 가능성"})
    return sorted(out,key=lambda r:(-r["failed"],r["label"]))

def outage_keys(people):
    return {(o["zone"],o["area"]) for o in outages(people)}

def in_outage(p,keys):
    return (p["zone"],p.get("area") or "") in keys and p["contact"]!="RESPONDED" \
        and p["evacuation"]!="ARRIVAL_CONFIRMED" and p["support"] not in ("ASSIGNED","ACCEPTED","COMPLETED")

# ---------------- v4.3 조력자 용량 · 집결 이동 (표시 전용 계산) ----------------
HELP_OPEN=("REQUESTED","ASSIGNED","ACCEPTED","DECLINED")
def coverage(people,helpers,vehicle=10):
    """반별 직접 방문이 필요한 사람(보행 지원 또는 진행 중 도움 요청) vs 그 반을 맡는 방문 가능 조력자 용량.
    이미 배정된 사람은 그 배정으로 덮인 것으로 보고, 남은 사람만 '아직 쓰지 않은' 용량과 비교한다(이미 쓴 용량 중복 계산 없음).
    1겹은 자기 반만, 2겹은 모든 반을 맡되 남은 용량을 부족이 큰 반부터 한 번만 나눠 준다. 3겹(읍면 담당자)은 인계 단계용이라 용량에 넣지 않는다.
    사람 수 기준(부부 둘 = 2자리). 119 이관·도착·지원 완료는 뺀다. helpers의 load = 현재 담당 수(없으면 0)."""
    import math
    areas=sorted({p.get("area") or "" for p in people}-{""})
    z=lambda:{a:0 for a in areas}
    need,hopen,covered,local=z(),z(),z(),z()
    for p in people:
        a=p.get("area") or ""
        if a not in need or p["evacuation"]=="ARRIVAL_CONFIRMED" or p["support"]=="COMPLETED" or p.get("rescue_119"):continue
        h=p["support"] in HELP_OPEN
        if not (h or p.get("need")=="보행 지원"):continue
        need[a]+=1;hopen[a]+=h;covered[a]+=p["support"] in ("ASSIGNED","ACCEPTED") and bool(p.get("helper_id"))
    pool=0
    for h in helpers:
        if not h.get("can_visit"):continue
        free=max(0,h["capacity"]-(h.get("load") or 0))
        if h.get("tier",1)==1 and h.get("area") in local:local[h["area"]]+=free
        elif h.get("tier")==2:pool+=free
    deficit={a:max(0,need[a]-covered[a]-local[a]) for a in areas};share=z();left=pool
    for a in sorted(areas,key=lambda a:(-deficit[a],a)):
        share[a]=min(deficit[a],left);left-=share[a]
    rows=[]
    for a in areas:
        cap=covered[a]+local[a]+share[a];short=deficit[a]-share[a]
        rows.append({"area":a,"need":need[a],"help_open":hopen[a],"covered":covered[a],"local":local[a],"pool_used":share[a],"capacity":cap,"shortage":short,"local_deficit":deficit[a],
                     "assembly":hopen[a]>cap,"vehicles":math.ceil(hopen[a]/vehicle) if hopen[a]>cap else 0})
    return {"areas":rows,"pool":pool,"pool_left":left,"shortage":sum(r["shortage"] for r in rows),"vehicle_capacity":vehicle}

def area_order(people,helpers):
    """발신 순서: 조력자 부족 반(방문 조력자 부족 = 고령 마을)을 맨 앞(음수), 나머지는 반 이름 순."""
    cv=coverage(people,helpers);out={}
    for i,r in enumerate(cv["areas"]):
        out[r["area"]]=-(r["shortage"]*100+r["local_deficit"]) if (r["shortage"] or r["local_deficit"]) else i
    return out
