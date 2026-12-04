# -*- coding: utf-8 -*-
"""G6 — **엑셀 산문 구조 전체 길 점검 표**(B225 ⓪) — 창작 시트 + mock LLM 답의 나무(또는 사람 명령) → `pipeline.parse` →
`structure_hook`(확정 재생 · 보존분 · 답 → 사람 고침 → 제목 범위 연속 → 형제 꼴 · 본문 목록) → `frame_chunks`까지 돌려 **최종 나무 ·
청크 시작이 LLM · 사람이 정한 것과 다른 자리**를 찍는다(LLM 0 · 가짜 답은 mock 힌트).

사례(가) ~ (바)는 요청문 그대로: (가) 끊어진 같은 계층 · (나) 같은 부모 같은 꼴 제목 · 본문 섞임 · (다) 자식 없는 제목 넷 · (라) 답의 절
경계 · (마) 옛 판 확정 · (바) 사람 명령이 연속 규칙에 되돌려짐. 기대 = 답 · 명령이 정한 나무(부모) · 절 경계(청크 시작 행).
대표 사례: ⓑ 검사에 걸린 나무 줄 · ⓓ 긴 절 안 나눔 · ⓔ 힌트 구간 보기 · 구간 나무 · 화면 줄(옛 판 확정 재생은 `part_g6_split` — B231 ⑧).
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g65_common import *          # noqa: F401,F403 — 바닥은 하나다
from g65_common import done       # noqa: F401

import contextlib                                        # noqa: E402
import io                                                # noqa: E402
from openpyxl import Workbook                            # noqa: E402
import run as RUN                                        # noqa: E402
from core.build import structure as ST                   # noqa: E402
from core.state import fixtures as _FX                   # noqa: E402
from parser import pipeline, struct_map, struct_rule as SR, toc   # noqa: E402
from parser.adapters import basic_prose_xlsx as BX       # noqa: E402

F = "사양"
TMP = Path(tempfile.mkdtemp(prefix="b225_"))
LONG = "속도는 60ppm이고 장력은 30N이며 폭은 20mm다. " * 80         # 한 줄 ~ 2400자 — 절 하나(두 줄)가 크기 권장값을 넘게
T = lambda *rs: [{"row": r, "parent": p, "cut": c, "why": "답"} for r, p, c in rs]   # noqa: E731
GA = [(1, "A", "1. 장"), (2, "B", "1) 가"), (3, "B", "2) 나"), (4, "A", "2. 장"), (5, "B", "3) 다"), (6, "C", "본문")]
CASES = [   # (이름, 셀, 답(시트 확인 · None = 답 없음), 사람 고침, 확정 나무(옛 판), 기대 부모, 기대 청크 시작)
    ("(가) 끊어진 같은 계층", GA, T((1, None, 0), (2, 1, 0), (3, 1, 0), (4, None, 0), (5, 1, 0)), None, None,
     {1: None, 2: 1, 3: 1, 4: None, 5: 1}, None),
    ("(나) 같은 꼴 제목 · 본문 섞임", [(1, "A", "1. 장"), (2, "B", "1) 가"), (3, "C", "본문"), (4, "B", "2) 나는 본문 문장"),
                                (5, "B", "3) 다")], T((1, None, 0), (2, 1, 0), (5, 1, 0)), None, None, {1: None, 2: 1, 5: 1}, None),
    ("(다) 자식 없는 제목 넷", [(1, "A", "1. 장"), (2, "B", "1) 가"), (3, "B", "2) 나"), (4, "B", "3) 다"), (5, "B", "4) 라"),
                          (6, "C", "본문")], T((1, None, 0), (2, 1, 0), (3, 1, 0), (4, 1, 0), (5, 1, 0)), None, None,
     {1: None, 2: 1, 3: 1, 4: 1, 5: 1}, None),
    ("(라) 답의 절 경계", [(1, "A", "1. 장"), (2, "B", "1) 가"), (3, "C", LONG), (4, "B", "2) 나"), (5, "C", LONG),
                       (6, "A", "2. 장"), (7, "B", "1) 다"), (8, "C", LONG)],
     T((1, None, 1), (2, 1, 0), (4, 1, 0), (6, None, 1), (7, 6, 0)), None, None, {1: None, 2: 1, 4: 1, 6: None, 7: 6}, [2, 7]),
    ("(마) 옛 판 확정 — 그대로 씀", GA, T((1, None, 0), (2, 1, 0), (3, 1, 0), (4, None, 0), (5, 4, 0)), None,   # B231 ⑧ 기대 변경
     [{"row": 1, "parent": None}, {"row": 4, "parent": None}], {1: None, 4: None, 2: "본문", 3: "본문", 5: "본문"}, None),
    ("(바) 사람 명령 R5 부모 R1", GA, None, {5: {"what": ["부모 바꿈"], "parent": 1}}, None, {5: 1}, None),
]


def _xlsx(did, cells):
    wb = Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet(title=F)
    for r, c, v in cells:
        ws[f"{c}{r}"] = v
    p = TMP / f"{did}.xlsx"
    wb.save(p)
    return p


def run_case(i, case):
    """한 사례 → `(최종 부모 {행: 부모}, 청크 시작 행 [..])` — 실제 파싱 길(mock 힌트 답 · 사람 고침 · 확정 기록)."""
    name, cells, ans, fix, conf, _want, _cuts = case
    did = f"B225C{i}"
    p = _xlsx(did, cells)
    hint = _FX.EXTRACT_HINTS / f"{did}@structure.json"
    hint.unlink(missing_ok=True)
    if ans is not None:
        hint.write_text(json.dumps({F: {"answers": [], "edits": [], "rules": [], "tree": ans}}, ensure_ascii=False), encoding="utf-8")
    struct_map.invalidate(did)
    ST.DOC.pop(did, None)
    confirmed = None
    if conf is not None:                         # 옛 판으로 확정된 시트 — 이름표 해시는 지금 이름표
        from parser.reader import read
        sh = next(s for s in read(str(p))["sheets"] if s["name"] == F)
        ln, rw, m = BX._rows_of(sh)
        confirmed = {F: {"labels": SR.labels_hash(SR.labels(F, ln, rw, BX._marks(m), True, m)), "headings": conf,
                         "toc": "toc-5", "mode": "ladder"}}
    with contextlib.redirect_stdout(io.StringIO()):
        res = pipeline.parse(BX, did, str(p), closed_list=[], sheet_roles={F: "prose"}, structure=ST.structurer(),
                             structure_fixes={F: fix} if fix else None, structure_confirmed=confirmed)
    hint.unlink(missing_ok=True)
    fr = (res.report.get("structure") or {}).get("프레임", {}).get(F) or {}
    par = {h["row"]: h.get("parent") for h in fr.get("headings") or [] if h["row"] != SR.FRAME_ROW}
    starts = [int(re.search(r"R(\d+)", c["source_locator"]).group(1)) for c in (res.envelope or {}).get("chunks") or []]
    return par, starts, fr


def _labs(did, cells):
    from parser.reader import read
    sh = next(s for s in read(str(_xlsx(did, cells)))["sheets"] if s["name"] == F)
    ln, rw, m = BX._rows_of(sh)
    return SR.labels(F, ln, rw, BX._marks(m), True, m)


with contextlib.redirect_stdout(io.StringIO()):
    init.init(fresh_=True, all_=True)
    RUN.cmd_bootstrap([])
ST.confirmed_path().unlink(missing_ok=True)
print(f"\n■ B225 ⓪ 엑셀 산문 구조 전체 길 점검 표 — 목차 판 {toc.TOC_VERSION}")
_bad = []
for _i, _c in enumerate(CASES):
    _par, _starts, _fr = run_case(_i, _c)
    _want, _cuts = _c[5], _c[6]
    _miss = [f"R{r} 기대 {w} · 실제 {_par.get(r, '본문')}" for r, w in _want.items() if _par.get(r, "본문") != w]
    _miss += [f"R{r} 기대 본문 · 실제 제목(부모 {_par[r]})" for r in _par if r not in _want and r != SR.FRAME_ROW
              and _c[0].startswith("(나)")]
    if _cuts is not None and _starts != _cuts:
        _miss.append(f"청크 시작 기대 {_cuts} · 실제 {_starts}")
    print(f"   {_c[0]:<22} " + ("맞음" if not _miss else "어긋남 — " + " ‖ ".join(_miss)))
    _bad += [_c[0]] if _miss else []
show(f"B225 ⓐ 전체 길 점검 표 — 사례 {len(CASES)}개의 최종 나무 · 청크가 LLM 답 · 사람 명령이 정한 대로", not _bad, f"어긋남 {_bad}")

_par, _st, _fr = run_case(10, ("(사)", GA, T((1, None, 0), (2, 1, 0), (3, 5, 0), (4, None, 0), (5, 4, 0)), None, None, {}, None))
_tag = [n for n in _fr.get("needs") or [] if n.get("tag") == "나무 버림"]
show("B225 ⓑ 나무 — 검사에 걸린 줄(R3 부모가 뒤 줄)만 초안 자리 + 판단 필요 「LLM 나무 버림」 · 나머지는 답 그대로",
     [n["row"] for n in _tag] == [3] and "LLM 나무 버림" in _tag[0]["why"] and _par.get(5) == 4 and _par.get(2) == 1, f"{_par} · {_tag}")

_par, _st, _fr = run_case(11, ("(아)", [(1, "A", "1. 장"), (2, "B", "1) 가"), (3, "C", LONG), (4, "C", LONG), (5, "B", "2) 나"),
                                      (6, "C", LONG), (7, "C", LONG), (8, "A", "2. 장"), (9, "C", "본문")],
                           T((1, None, 1), (2, 1, 0), (5, 1, 0), (8, None, 1)), None, None, {}, None))
show("B225 ⓓ 청크 — 긴 절(권장값의 CHUNK_OVER배 넘음)만 그 절 안 형제 줄 앞에서 나뉨 · 절 경계는 cut 그대로", _st == [2, 5, 9], f"{_st}")

from core.build import ladder as LA                      # noqa: E402
from cli import structure_screen as SS                   # noqa: E402
_lb = _labs("B225S", [(r, "A", f"{r // 5}. 장") if r % 5 == 0 else (r, "C", f"본문 문장 {r}") for r in range(1, 41)])
_hd = [{"row": r, "parent": None, "role": None, "name": None} for r in range(5, 41, 5)]
_vall, _vspan = LA.span_view(_lb, {"headings": _hd, "needs": []}), LA.span_view(_lb, {"headings": _hd, "needs": []}, (10, 30))
_rows = [int(m) for v in _vspan[1:] for m in re.findall(r"^R(\d+)", str(v))]
_k = LA._knob("ladder_near_lines")
_new, _ = LA.tree_heads(_lb, _hd, [{"row": 15, "parent": None, "cut": True, "why": "답"}], (10, 30))
_o = io.StringIO()
with contextlib.redirect_stdout(_o):
    SS._span("R10~R30은 한 절이다", {"labels": _lb, "headings": _hd, "needs": []})
show("B225 ⓔ 힌트 구간 — R10~R30 보기는 그 구간 ± 손잡이 줄만 · 입력이 준다 · 답의 나무는 구간 안만 바꾼다(밖 그대로) · 화면 한 줄",
     _rows and min(_rows) >= 10 - _k and max(_rows) <= 30 + _k and len(json.dumps(_vspan)) < len(json.dumps(_vall))
     and sorted(h["row"] for h in _new) == [5, 15, 35, 40] and "R10~R30 구간만 다시" in _o.getvalue(),
     f"보기 줄 {_rows[:3]}…{_rows[-3:]} · 나무 {[h['row'] for h in _new]} · {_o.getvalue().strip()}")

done()
