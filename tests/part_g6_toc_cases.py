# -*- coding: utf-8 -*-
"""G6 — **목차 초안 전수 점검 표**(B222 ⓪) — 「사람이 읽는 나무」를 정답으로 둔 창작 사례를 실제 함수(`struct_rule.labels` → `ladder.apply`)에
**바른 사다리**(`9. › 9) › 가. › (9)`)와 **코드 사다리**(`ladder.code`) 두 벌로 돌려 줄마다 맞음 · 어긋남을 찍는다(LLM 0).

사례 = `[(행, 글, 시작 열)]`(시트 여럿이면 `{시트: …}`) + 기대 `{행: 부모 행 | None}` · 「또는 판단 필요」는 `("판단", 부모)`(그 부모이거나 판단
필요로 서면 맞음 — 목록 머리 줄에만 · 이어지는 줄은 머리를 따른다) · 「판단 필요」만은 `"판단"`. 바른 사다리 표는 전부 맞아야 한다(완료판정 ⓐ) · 코드 사다리 표는 수만 보인다(대비 경로).
덮는 갈래(초안 규칙): 이어짐 · 첫 서수(사다리와 어긋남 · 들여씀 · 첫 서수 목록 규칙) · 이어짐도 첫 서수도 아님 · 번호 없는 줄 규칙 · 개요 수준 ·
시트 제목 줄 · 길이 문턱(엑셀 행 이음 포함) · 판단 필요 ⓐ ⓑ ⓒ ⓓ. 점검 밖(다른 조각 · 스위트가 잰다): 판단 필요 ⓔ ~ ⓘ · `apply_edits` 동사 ·
`fix_ladder` 범위 둘 · `upper_edits`.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g65_common import *          # noqa: F401,F403 — 바닥은 하나다
from g65_common import done       # noqa: F401

from parser import ladder as PL, struct_rule as SR      # noqa: E402

LONG = "가" * 70
RIGHT = {"levels": [{"sigs": ["9."]}, {"sigs": ["9)"]}, {"sigs": ["가."]}, {"sigs": ["(9)"]}], "unnumbered": []}
J = "판단"
CASES = [   # (이름, 사례, 기대, 사다리 덧(바른 사다리에 더할 칸) · 표시)
    ("①", [(1, "1. 장", "A"), (2, "1) 가", "B"), (3, "2) 나", "B"), (4, "3) 다", "B")], {1: None, 2: 1, 3: 1, 4: 1}),
    ("②", [(1, "1. 장", "A"), (2, "14) 항목", "B"), (3, "가. 세목", "C"), (4, "나. 세목", "C"), (5, "15) 항목", "B")],
     {2: 1, 3: 2, 4: 2, 5: 1}),
    ("③", [(1, "1. 장", "A"), (2, "13) 짧다", "B"), (3, "14) " + LONG, "B"), (4, "15) 짧다", "B")], {2: 1, 3: 1, 4: 1}),
    ("④", [(1, "1. 장", "A"), (2, "14) 짧다", "B"), (3, "15) " + LONG, "B"), (4, "16) 짧다", "B")], {2: 1, 3: 1, 4: 1}),
    ("④′", [(1, "1. 장", "A"), (2, "14) 짧다", "B"), (3, "15) 짧다 | " + LONG, "B"), (4, "16) 짧다", "B")], {2: 1, 3: 1, 4: 1}),
    ("⑤", [(1, "1. 장", "A"), (2, "14) 항목", "B"), (3, "1) 하위", "B"), (4, "2) 하위", "B"), (5, "15) 항목", "B")],
     {2: 1, 3: (J, 2), 5: 1}),
    ("⑥", [(1, "1. 장", "A"), (2, "14) 항목", "B"), (3, "1) 하위", "C"), (4, "2) 하위", "C"), (5, "15) 항목", "B")],
     {2: 1, 3: 2, 4: 2, 5: 1}),
    ("⑦", [(1, "1. 장", "A"), (2, "1) 가", "B"), (3, "2) 나", "B"), (4, "2. 장", "A"), (5, "1) 다", "B"), (6, "2) 라", "B")],
     {1: None, 2: 1, 3: 1, 4: None, 5: 4, 6: 4}),
    ("⑧", {"갑": [(1, "1. 장", "A"), (2, "가. 세", "B"), (3, "1) 항", "B"), (4, "2) 항", "B")],
           "을": [(1, "1. 장", "A"), (2, "1) 항", "B"), (3, "가. 세", "C"), (4, "나. 세", "C")],
           "병": [(1, "1. 장", "A"), (2, "1) 항", "B"), (3, "가. 세", "C"), (4, "나. 세", "C")]},
     {"갑": {2: 1, 3: (J, 2)}, "을": {2: 1, 3: 2}, "병": {2: 1, 3: 2}}),
    ("⑨", [(1, "1. 장", "A"), (2, "1) 가", "B"), (3, "2) 나", "C"), (4, "3) 다", "B")], {2: 1, 3: 1, 4: 1}),
    ("⑩", [(1, "1. 장", "A"), (2, "1) 가", "C"), (3, "2) 나", "C")], {2: 1, 3: 1}),
    ("⑪", [(1, "1. 장", "A"), (2, "14) 가", "B"), (3, "※ 참고", "B"), (4, "15) 나", "B")], {2: 1, 4: 1}),
    ("⑫", [(1, "1. 장", "A"), (2, "14) 가", "B"), (3, "(1) 하", "C"), (4, "(2) 하", "C"), (5, "15) 나", "B")],
     {2: 1, 3: 2, 4: 2, 5: 1}),
    ("⑬", [(1, "1. 장", "A"), (2, "1) 가", "B"), (3, "2) 나", "B"), (4, "1) 다", "B"), (5, "2) 라", "B")], {2: 1, 3: 1, 4: 1, 5: 1}),
    ("⑭", [(1, "1. 장", "A"), (2, "본문 하나", "B"), (3, "본문 둘", "B"), (4, "2. 장", "A")], {1: None, 4: None}),
    # 갈래 덮기 — 이어짐도 첫 서수도 아님(loose) · 첫 서수 목록 규칙 · 번호 없는 줄 규칙 · 시트 제목 · 개요 수준 · 판단 필요 ⓐ ⓑ ⓓ
    ("loose", [(1, "1. 장", "A"), (2, "1) 가", "B"), (3, "3) 다", "B")], {2: 1, 3: 1}),
    ("목록 규칙", [(1, "1. 장", "A"), (2, "가. 세", "B"), (3, "1. 항목", "C"), (4, "2. 항목", "C"), (5, "나. 세", "B")],
     {2: 1, 3: 2, 4: 2, 5: 1}, {"lists": [{"shape": "9.", "parent_shape": "가.", "role": None}]}),
    ("번호 없는 줄", [(1, "1. 장", "A"), (2, "본문", "B"), (4, "요약", "A"), (5, "본문", "B")], {1: None, 4: None},
     {"unnumbered": [{"when": ["빈 줄 뒤", "짧은 줄"], "level": 0, "role": None}]}),
    ("시트 제목", {"공정 사양": [(1, "공정 사양", "A"), (2, "1. 장", "A"), (3, "1) 가", "B")]}, {"공정 사양": {1: None, 2: 1, 3: 2}}),
    ("개요 수준", [(1, "개요 제목", "A"), (2, "1. 장", "A"), (3, "1) 가", "B")], {1: None, 2: 1, 3: 2}, None, {1: ["개요1"]}),
    ("ⓐ 사다리 밖", [(1, "1. 장", "A"), (2, "A. 갑", "B"), (3, "B. 을", "B")], {2: J}),
    ("ⓑ 얕은 깊이", [(1, "1. 장", "B"), (2, "1) 가", "A")], {2: J}),
    ("ⓓ 빈 행 뒤", [(1, "1. 장", "A"), (2, "본문", "B"), (4, "짧은 줄", "A")], {4: J}),
]


def _labs(name, rows, marks=None):
    lines = [(r, t) for r, t, _c in rows]
    draft = [{"row": r, "heading": True, "level": 1} for r in (marks or {})]
    mats = {r: {"col": c, "ci": ord(c) - 65} for r, _t, c in rows}
    return SR.labels(name, lines, draft, marks or {}, True, mats)


def run_case(case, ladder_of):
    """한 사례 → `[(시트, 행, 기대, 실제 부모, 판단 필요?, 맞음?)]`."""
    _n, rows, exp, extra, marks = (list(case) + [None, None])[:5]
    sheets = rows if isinstance(rows, dict) else {"시트": rows}
    exps = exp if isinstance(rows, dict) else {"시트": exp}
    frames = {f: _labs(f, rs, marks) for f, rs in sheets.items()}
    ladder = ladder_of(frames, extra)
    counts = PL.doc_counts(frames)
    out = []
    for f, labs in frames.items():
        built = PL.apply(labs, ladder, counts)
        par = {h["row"]: h.get("parent") for h in built["headings"]}
        need = {n["row"] for n in built["needs"]}
        for r, want in exps[f].items():
            got = par.get(r, "본문")
            ok = (r in need) if want == J else (got == want[1] or r in need) if isinstance(want, tuple) else got == want
            out.append((f, r, want, got, r in need, ok))
    return out


def right(frames, extra):
    return {**RIGHT, **(extra or {})}


def code(frames, extra):
    return {**PL.code(frames), **(extra or {})}


def table(ladder_of, label):
    rows, bad = [], []
    for c in CASES:
        res = run_case(c, ladder_of)
        at = lambda f, r: f"R{r}{'' if f == '시트' else '@' + f}"
        miss = [f"{at(f, r)} 기대 {w} · 실제 {g}{' (판단 필요)' if n else ''}" for f, r, w, g, n, ok in res if not ok]
        soft = [f"{at(f, r)} 부모 {g} · 판단 필요로 맞음" for f, r, w, g, n, ok in res if ok and isinstance(w, tuple) and g != w[1]]
        rows.append(f"   {label} {c[0]:<8} 맞음 {sum(1 for x in res if x[5])}/{len(res)}" + (" · 어긋남 " + " ‖ ".join(miss) if miss else "")
                    + (" · " + " ‖ ".join(soft) if soft else ""))
        bad += [c[0]] if miss else []
    return rows, bad


print("\n■ B222 ⓪ 목차 초안 전수 점검 표 — 바른 사다리 · 코드 사다리")
_rt, _rb = table(right, "바른")
_ct, _cb = table(code, "코드")
for _ln in _rt + _ct:
    print(_ln)
show(f"B222 ⓐ 점검 표 — 바른 사다리로 사례 {len(CASES)}개 전부 맞음(기대가 판단 필요인 줄은 판단 필요) · 코드 사다리 어긋남 {len(_cb)}",
     not _rb, f"바른 어긋남 {_rb} · 코드 어긋남 {_cb}")

done()
