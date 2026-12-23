"""Evidence-backed provider plan. A plan is never dispatch authorization.

Current decision (rev 3.3, 2026-10-16): NHN Cloud base (CSP application 179, approval pending),
phone line undecided (1st institution ARS/SIP, 2nd carrier/voice-dial provider). The 2026-10-12
Naver analysis is kept under "history" as a superseded record, not as the current decision.
"""
import json
from pathlib import Path
PLAN_PATH = Path(__file__).resolve().parent / "data/provider-selection.json"
CIRCLED = "①②③④⑤⑥⑦⑧⑨"

def numbered(c):
    mark = CIRCLED[c["order"] - 1]
    return c["label"] if c["label"].startswith(mark) else mark + " " + c["label"]

def selection():
    p = json.loads(PLAN_PATH.read_text())
    p["blockers"] = [numbered(x) for x in sorted(p["conditions"], key=lambda c: c["order"]) if x["status"] != "CONFIRMED"]
    if not p["runtime"]["phone_adapter_implemented"]:
        p["blockers"].append("전화 회선 어댑터 구현·시험 모드 실통화")
    p["ready_for_calls"] = False
    return p

def agent_context():
    p = selection()
    return {"decision_id": p["decision_id"], "revision": p["revision"],
            "selected": p["selection"], "status": p["status"],
            "decision_sequence": [s["when"] + ": " + s["text"] for s in p["decision_sequence"]],
            "actual_runtime": p["runtime"], "missing": p["blockers"],
            "constraint": "계획은 연결 완료가 아님. NHN Cloud는 신청·승인 대기, 전화 회선 미정. 개인 유료 가입·번호 구매 안내 금지. 시험 모드 ⑦ 판정 전 실제 발신 불가. 녹취와 통화료 무료를 단정하지 말 것.",
            "fallback_policy": p["fallback_policy"]}
