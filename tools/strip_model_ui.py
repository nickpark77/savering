# -*- coding: utf-8 -*-
"""앱 화면에서 AI 모델명 표시를 뺀다(대표 지시 2026-11-18). 내부 설정·API 값·시험은 그대로 둔다.
사용: python3 strip_model_ui.py <앱 폴더>
"""
import sys
from pathlib import Path

root = Path(sys.argv[1])
EDITS = [
    ("dashboard.py",
     '"source":"AI(로컬 "+(speech.get("model") or "모델")+")" if',
     '"source":"AI(로컬)" if'),
    ("static/dashboard.js",
     "'<span class=\"src ai\">✦ AI 작성</span> '+esc(r.model||'')+(r.duration!=null?' · '+r.duration+'초':'')",
     "'<span class=\"src ai\">✦ AI 작성</span>'+(r.duration!=null?' · '+r.duration+'초':'')"),
    ("static/live.js",
     "ready.model+' · 자동 분석 '",
     "'로컬 AI · 자동 분석 '"),
    ("static/workspace.js",
     "esc(wsReady.model)+' · 현재 로컬 실행",
     "'로컬 AI · 현재 로컬 실행"),
]
for rel, old, new in EDITS:
    p = root / rel
    t = p.read_text(encoding="utf-8")
    if t.count(old) != 1:
        raise SystemExit(f"찾지 못함: {rel}")
    p.write_text(t.replace(old, new), encoding="utf-8")
    print("고침", rel)
