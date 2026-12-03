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

# ────────────────────────────────────────────────────────────── ⓑ ~ ⓓ 실제 경로(엑셀 → 파서 → 구조 · 가짜 게이트웨이 · 구조 확인 화면)
print("\n■ B222 ⓑ ~ ⓓ — 옆 칸 긴 설명 · 같은 열 다시 시작 · 선 까닭 · 행 나무 · 같은 꼴 같은 단 · 바뀐 것 없음")
import contextlib                                        # noqa: E402
import io                                                # noqa: E402
import tempfile                                          # noqa: E402

from fake_gateway import CALLS, Live                     # noqa: E402
from openpyxl import Workbook                            # noqa: E402
import run as RUN                                        # noqa: E402
from cli import _screen, split_report, structure_screen as SS   # noqa: E402
from core.build import structure as ST                   # noqa: E402
from parser import pipeline, struct_map                  # noqa: E402
from parser.adapters import basic_prose_xlsx as BX       # noqa: E402

DID, F = "B222T", "사양"
CELLS = [(1, "A", "1. 장"), (2, "B", "14) 항목"), (3, "B", "15) 짧다"), (3, "C", LONG), (4, "B", "1) 하위"), (5, "B", "2) 하위"),
         (6, "C", "(1) 세목"), (7, "B", "16) 항목")]
LADDER = {"levels": [{"sigs": [s["sigs"][0]], "role": None, "category": None, "rows": [], "why": "단"} for s in RIGHT["levels"]],
          "unnumbered": []}


def _llm(body):
    """가짜 ⑪ — 사다리는 바른 사다리 · 시트 확인은 나무 전부 「1) 2)는 15)의 하위 목록 · (1)은 2) 아래」(같은 답을 거듭 — 힌트 회차는
    바뀐 것 없음 · B225 ① 나무는 제목 줄 전부)."""
    if body.get("task") == "ladder":
        return LADDER
    return {"answers": [], "edits": [], "rules": [], "tree": [{"row": r, "parent": p, "cut": False, "why": "1) 2)는 15)의 하위 목록"}
                                                           for r, p in ((1, None), (2, 1), (3, 1), (4, 3), (5, 3), (6, 5), (7, 1))],
            "hint_status": [{"hint": i + 1, "kind": "행", "edits": [], "rules": [], "upper": ["tree"], "why": None}
                            for i in range(len(body.get("hints") or []))]}


def _parse():
    return pipeline.parse(BX, DID, str(_x), closed_list=[], sheet_roles={F: "prose"}, structure=ST.structurer(),
                          structure_fixes=ST.fixes_of(DID))


with contextlib.redirect_stdout(io.StringIO()):
    init.init(fresh_=True, all_=True)
    RUN.cmd_bootstrap([])
_wb = Workbook()
_wb.remove(_wb.active)
_ws = _wb.create_sheet(title=F)
for _r, _c, _v in CELLS:
    _ws[f"{_c}{_r}"] = _v
_x = Path(tempfile.mkdtemp(prefix="b222_")) / f"{DID}.xlsx"
_wb.save(_x)
CALLS.clear()
with Live(by={"structure": _llm}):
    _r0 = _parse()
_fr = _r0.report["structure"]["프레임"][F]
_par = {h["row"]: h.get("parent") for h in _fr["headings"]}
_d0 = {h["row"]: h.get("parent") for h in _fr["toc0"]}        # 코드 초안(B225 ① — 최종 나무는 답의 나무 · 초안은 단서)
_ck = [b for p_, b in CALLS if p_ == "structure" and b.get("task") == "check"]
_c3 = next((c for c in split_report.chunks_of(_r0.envelope, F) if LONG in c["text"]), {})
show("B222 ⓑ 초안 — 옆 칸에 긴 설명이 붙은 15)도 목록 항목(제목 · 부모 1. — 길이는 번호가 든 칸) · 그 청크 글은 행 이음 그대로 · "
     "닫힌 15) 뒤 16)도 부모 1.",
     _d0.get(3) == 1 and _d0.get(7) == 1 and f"15) 짧다 | {LONG}" in _c3.get("text", ""),
     f"초안 부모 {_d0} · 청크 {len(_c3.get('text', ''))}자")
_need = {n["row"]: n["why"] for n in (_ck[0].get("needs") if _ck else [])}    # LLM 입력의 판단 필요(답은 나무 — B225 ①)
_lab8 = {f: _labs(f, rs) for f, rs in CASES[8][1].items()}
_n8 = {n["row"]: n["why"] for n in PL.apply(_lab8["갑"], RIGHT, PL.doc_counts(_lab8))["needs"]}
_view = "\n".join(_ck[0].get("view") or []) if _ck else ""
show("B222 ⓒ 판단 필요 — 같은 열 다시 시작(「바로 위 R3의 하위 목록인가 · 같은 단 새 목록인가」) · 사다리와 어긋난 다시 시작(「다른 시트는 "
     "반대 — 1) 아래 가.」) · LLM 입력 보기에 선 까닭 표지(이어짐 · 첫 서수 · 사다리 순서 · 판단 필요)",
     "바로 위 R3의 하위 목록인가 · 같은 단 새 목록인가" in _need.get(4, "") and "다른 시트는 반대 — 1) 아래 가." in _n8.get(3, "")
     and all(m in _view for m in ("↳이어짐 R3", "↳첫 서수 — R5 아래", "?ⓒ ↳사다리 순서")),
     f"R4 {_need.get(4)} · ⑧ {_n8.get(3)} · 보기 {[ln for ln in _view.splitlines() if '↳' in ln][:4]}")
show("B225 ① 나무 — 답의 tree(제목 줄 전부)가 최종 나무(1) 2) → 15) 아래 · (1) → 2) 아래) · 깊이 제한 없음",
     (_par.get(4), _par.get(5), _par.get(6)) == (3, 3, 5), f"부모 {_par}")
_it = iter(["15)는 14)와 같은 목록", "R4 같은 단 R2", "R4 같은 단 R2", "R3 꼴 부모 R1", "q"])
_ask0, _screen.ask = _screen.ask, lambda prompt: next(_it)
_buf = io.StringIO()
CALLS.clear()
with Live(by={"structure": _llm}), contextlib.redirect_stdout(_buf):
    _r1, _go = SS.gate(_r0, DID, _parse, layers=["process"])
_screen.ask = _ask0
_out = _buf.getvalue()
_said = {c: [ln.strip() for ln in _out.splitlines() if ln.strip().startswith(c + " — ")] for c in ("R4 같은 단 R2", "R3 꼴 부모 R1")}
_p1 = {h["row"]: h.get("parent") for h in _r1.report["structure"]["프레임"][F]["headings"]}
_ck1 = [b for p_, b in CALLS if p_ == "structure" and b.get("task") == "check"]
show("B222 ⓓ 같은 꼴 「같은 단」 명령은 행 고침(R4 · R5 → R2의 부모 1.) · 아무것도 안 바뀌는 명령 · 답은 「바뀐 것 없음 — 까닭 → 직접」 · "
     "답이면 한 번 다시 묻는다",
     _p1.get(4) == 1 and _p1.get(5) == 1 and _said["R4 같은 단 R2"][:1] and "— 적용 · 목차 줄" in _said["R4 같은 단 R2"][0]
     and "바뀐 것 없음 — 이미 그대로 → 직접: R4 부모 R1" in _said["R4 같은 단 R2"][-1]
     and "바뀐 것 없음 — 꼴 규칙이 지금 나무를 바꾸지 않는다 → 직접: R3 부모 R1" in "".join(_said["R3 꼴 부모 R1"])
     and "힌트 1 「15)는 14)와 같은 목록」 — 바뀐 것 없음 — 낸 고침이 지금 나무와 같다 → 직접:" in _out and len(_ck1) == 2,
     f"부모 {_p1} · {_said} · 다시 확인 호출 {len(_ck1)}")

done()
