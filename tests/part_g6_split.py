# -*- coding: utf-8 -*-
"""G6 — **구조는 사다리로 선 목차가 기준 · 시트 확인은 판단 필요의 답과 고칠 곳만 이유와 함께 · 시트마다 확인 · 구조까지만** (B126 · B132).

창작 표본(시트 셋 · 수치는 근거가 아니다 [정정] 50) · 사다리 · 시트 확인 답은 가짜 게이트웨이(실호출 갈래 — 입력 조립 · 검사는 실물) ·
`--split-only`는 mock 힌트(`{"edits": …}` 꼴). LLM 품질은 사내에서 잰다. 대표 사례 하나씩:
  ⓑ 고침(제목 더함 · 부모 바꿈 · 대상) → 사슬에 유닛 · 이유가 md에 · 어긋난 고침만 버린다
  ⓒ 확인 고리 — 힌트 → 둘째 시트 확인 입력에 앞 출력 + 힌트 → 다시 찍기 → `c` → 확정 기록 → 보존분 없이 다시 파싱해도 구조 LLM 0 · 같은 나무
  ⓕ `--split-only` — 추출 0 · 그래프 쓰기 0 · `export/split_<doc_id>.md`
  B127 ⓓ 확정한 시트에 힌트 → 확정을 비켜 두고 기록된 힌트 + 새 힌트로 다시 → `c`면 새 나무 · 쌓인 힌트 · ⓔ `q`면 기록 그대로
  B130 힌트는 사다리 고침(문서 규칙 — 둘째 시트에도) · 확정 → 재생 · 옛 목차 판의 확정도 재생(표지만 — B222 ⓔ)
  B148 ⓔ 카테고리가 든 옛 확정 기록 — 나무 · 이름은 확정 그대로 · 봉투 · 화면 · md에 카테고리 칸 0 · ⓖ `show structure --diff` — 바뀐 시트 1
네 벌(ⓖ)은 마감 한 줄의 네 벌 단계가 잰다. (B132 — `edit` · `llm` 방식 · 형태 단서를 지워 그 어서션 ⓐ · ⓓ · ⓔ를 지웠고 나무 화면 문면(B130 ⓓ)은
사다리 조각 ⓖ가 잰다)
"""
from __future__ import annotations

import contextlib
import re
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g65_common import *          # noqa: F401,F403 — 바닥은 하나다
from g65_common import _P, done   # noqa: F401

from fake_gateway import CALLS, Live                     # noqa: E402
from g6_common import _register, _run, _unregister, data_hash   # noqa: E402
from openpyxl import Workbook                            # noqa: E402
import run as RUN                                        # noqa: E402
from cli import _screen, split_report, structure_screen as SS   # noqa: E402
from cli import envelope_md as _EMD146                                   # noqa: E402 — md는 봉투에서 (B146 ②)
from core.build import structure as ST                   # noqa: E402
from parser import pipeline, struct_map, toc             # noqa: E402
from parser.adapters import basic_prose_xlsx as BX       # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="b126_"))
from core.state import fixtures as _FXR                   # noqa: E402 — 픽스처 뿌리(회귀는 스위트마다 사본 — B133)
HINTS = _FXR.EXTRACT_HINTS
DID = "B126S"
E, N, M = "설비 사양", "공통사양", "메모"
SHEETS = {E: ["가. 공급부", "공급부는 소재를 넣는다.", "1. 기본 사양", "속도 기준은 50이다.", "2. 지정 사양", "하중 기준은 3이다.",
              "나. 적층부", "1. 기본 사양", "장력 기준은 30이다.", "설비 메모", "메모 본문이다."],
          N: ["2. 공통사양"] + [f"{i}) 항목{i}의 기준은 {i}이다." for i in range(1, 12)],
          M: ["회의에서 정한 것", "속도는 다음 회의에서 다시 본다.", "하중은 그대로 둔다."]}
WHY = {"대상": "줄 머리의 이름이 설비 단위다", "더함": "번호 없는 제목 줄", "부모": "메모는 시트 전체에 걸린다",
       "다시": "지정 사양은 기본 사양과 한 덩어리"}
AGAIN = "지정 사양은 제목이 아니다"
EDITS = [{"row": 1, "what": "대상", "name": "공급부", "category": "Unit", "why": WHY["대상"]},
         {"row": 10, "what": "제목 더함", "parent": 7, "role": "주제", "why": WHY["더함"]},
         {"row": 10, "what": "부모 바꿈", "parent": None, "why": WHY["부모"]},
         {"row": 99, "what": "제목 뺌", "why": "없는 줄"}]                 # 시트에 없는 줄 — 그 고침만 버린다
_E = lambda e: {k: e.get(k) for k in ("row", "what", "parent", "to_row", "role", "name", "category", "why")}


def _xlsx():
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in SHEETS.items():
        ws = wb.create_sheet(title=name)
        for i, v in enumerate(rows, 1):
            ws.cell(row=i, column=1, value=v)
    p = TMP / f"{DID}.xlsx"
    wb.save(p)
    return p


def _parse(p, structure="ladder", confirmed=None):
    st = None if structure is None else ST.structurer()
    res = pipeline.parse(BX, DID, str(p), closed_list=[], sheet_roles={n: "prose" for n in SHEETS},
                         structure=st, structure_confirmed=confirmed)
    return res


def _by(res, frame):
    return [(c["source_locator"], c["text"]) for c in split_report.chunks_of(res.envelope, frame)]


def _chain(res, frame, needle):
    c = next(c for c in split_report.chunks_of(res.envelope, frame) if needle in c["text"])
    return [x.get("name") or x.get("text") for x in (c.get("meta") or {}).get("structure") or []]


def _ladder(body):
    """가짜 사다리 — 코드 사다리를 그대로 되말한다(역할 없음 · 근거 행 없음)."""
    return {"levels": [{**lv, "rows": [], "why": "코드 사다리 그대로"} for lv in body["code_ladder"]["levels"]], "unnumbered": []}


def _body_answers(body):
    return [{"row": n["row"], "heading": False, "parent": None, "role": None, "name": None, "category": None, "why": "본문"}
            for n in body.get("needs") or []]


def _hs(body, kind="행", rules=()):
    """힌트 처리 칸(B216 ② — 힌트마다 한 번)."""
    return [{"hint": i, "kind": kind, "edits": [1] if kind == "행" else [], "rules": list(rules), "why": None}   # 낸 것 0이면 다시 묻는다 (B218 ③)
            for i in range(1, len(body.get("hints") or []) + 1)]


def _structure(body):
    """가짜 ⑪ — 사다리는 코드 사다리 · 시트 확인은 시트 E만 고침(힌트가 있으면 둘째 판) · 그 밖은 고침 0 · 판단 필요는 본문 답."""
    if body.get("task") == "ladder":
        return _ladder(body)
    if body["frame"] != E:
        return {"answers": _body_answers(body), "edits": [], "rules": [], "hint_status": _hs(body)}
    eds = [_E(e) for e in EDITS[:1]] if not body.get("hints") else [_E(e) for e in EDITS]
    if any(AGAIN in h for h in body.get("hints") or []):      # 확정한 시트를 다시 연 힌트(B127 ③) — 새 답
        eds.append(_E({"row": 5, "what": "제목 뺌", "why": WHY["다시"]}))
    return {"answers": _body_answers(body), "edits": eds, "rules": [], "hint_status": _hs(body)}


with contextlib.redirect_stdout(io.StringIO()):
    init.init(fresh_=True, all_=True)
    RUN.cmd_bootstrap([])
_x = _xlsx()
ST.confirmed_path().unlink(missing_ok=True)

# ────────────────────────────────────────────────────────────── ⓑ 고침 → 사슬 · 이유 · 버림
print("\n■ ⓑ 고칠 곳만 이유와 함께")
struct_map.invalidate(DID)
CALLS.clear()
with Live(by={"structure": lambda b: _structure({**b, "hints": ["다 고친다"]})}):
    _r3 = _parse(_x)
_f3 = _r3.report["structure"]["프레임"][E]
_md = _EMD146.write(DID, _r3.envelope).read_text(encoding="utf-8")   # 기대 변경(B146 ② — md는 봉투 하나에서)
show("ⓑ 대상 · 제목 더함 · 부모 바꿈 → 「속도」 사슬에 유닛 공급부 · 「메모」는 시트 바로 아래 · 이유가 md에 · 없는 줄 고침만 버림",
     _chain(_r3, E, "속도 기준")[:1] == ["공급부"] and _chain(_r3, E, "메모 본문")[-1:] == ["설비 메모"]
     and "적층부" not in _chain(_r3, E, "메모 본문") and len(_f3["edits"]) == 3 and len(_f3["edits_dropped"]) == 1
     and all(WHY[k] in _md for k in ("대상", "더함", "부모")) and "시트에 없는 줄" in _md,
     f"사슬 {_chain(_r3, E, '속도 기준')} / {_chain(_r3, E, '메모 본문')} · 고침 {len(_f3['edits'])} · 버림 {len(_f3['edits_dropped'])}")

# ────────────────────────────────────────────────────────────── ⓒ 확인 고리 — 힌트 · 다시 · 확정 · 재생
print("\n■ ⓒ 시트마다 확인 — 힌트 → 다시 → c → 확정 → 재생")
struct_map.invalidate(DID)
CALLS.clear()
HINT_TEXT = "설비 메모는 시트 전체에 걸린다"
_answers = iter([HINT_TEXT, "c", "c", "c"])
_ask0 = _screen.ask
_screen.ask = lambda prompt: next(_answers)
_buf = io.StringIO()
with Live(by={"structure": _structure}):
    _r4 = _parse(_x)
    with contextlib.redirect_stdout(_buf):
        _r5, _go = SS.gate(_r4, DID, lambda: _parse(_x, confirmed=ST.confirmed_of(DID)), layers=["process"])
_screen.ask = _ask0
_calls = [b for p, b in CALLS if p == "structure" and b.get("frame") == E]
_cf = ST.confirmed_of(DID)
_scr = _buf.getvalue()
struct_map.invalidate(DID)                               # 보존분 없이 — 확정 기록만으로
CALLS.clear()
with Live(by={"structure": _structure}):
    _r6 = _parse(_x, confirmed=ST.confirmed_of(DID))
_rows = lambda r: [(h["row"], h.get("parent"), h.get("role"), h.get("name")) for h in r.report["structure"]["프레임"][E]["headings"]]
show("ⓒ 힌트 → 둘째 호출 입력에 앞 출력 + 힌트 · 다시 찍은 나무에 고침 · c → 확정 기록(힌트) · 보존분 없이 다시 파싱해도 구조 LLM 0 · 같은 나무",
     _go and len(_calls) == 2 and _calls[1].get("previous") and _calls[1].get("hints") == [HINT_TEXT]
     # 기대 변경(B137 ⑥ — 고침의 이유는 md 끝 절에만 · 화면은 바뀐 줄에 ✎ · B139 ④ — 목차 줄은 나무 글자로 시작)
     and _scr.count(f"구조 확인 — 시트 '{E}'") == 2 and any(ln.lstrip(" │├└─").startswith("10행 ") and "✎" in ln for ln in _scr.splitlines())
     and _cf.get(E, {}).get("hints") == [HINT_TEXT]
     and not [p for p, _b in CALLS if p == "structure"] and _rows(_r6) == _rows(_r5)
     and _chain(_r6, E, "메모 본문")[-1:] == ["설비 메모"],
     f"호출 {len(_calls)} · 확정 {sorted(_cf)} · 재생 호출 {len([p for p, _b in CALLS if p == 'structure'])}")

# ────────────────────────────────────────────────────────────── B127 ③ 확정한 시트도 힌트로 다시 연다
print("\n■ B127 ③ 확정한 시트에 힌트 — 확정을 비켜 두고 다시 · c면 덮고 q면 그대로")


def _reopen(answers):
    """확정 기록만으로 재생한 파싱(보존분 없음) → 구조 확인 고리 — 돌려주는 것은 `(E 시트 호출 본문들, 확정 기록 바이트)`."""
    struct_map.invalidate(DID)
    CALLS.clear()
    it = iter(answers)
    _screen.ask = lambda prompt: next(it)
    with Live(by={"structure": _structure}), contextlib.redirect_stdout(io.StringIO()):
        SS.gate(_parse(_x, confirmed=ST.confirmed_of(DID)), DID, lambda: _parse(_x, confirmed=ST.confirmed_of(DID)),
                layers=["process"])
    _screen.ask = _ask0
    return [b for p, b in CALLS if p == "structure" and b.get("frame") == E], ST.confirmed_path().read_bytes()


_old = ST.confirmed_of(DID)[E]
_c7, _b7 = _reopen([AGAIN, "c", "c", "c"])
_new = ST.confirmed_of(DID)[E]
show("B127 ⓓ 확정한 시트에 힌트 → 다시 묻는 입력의 힌트 = 기록된 힌트 + 새 힌트 · 앞 출력 = 확정된 나무 → c → 기록이 새 나무 · 쌓인 힌트",
     len(_c7) == 1 and _c7[0].get("hints") == [HINT_TEXT, AGAIN]
     and [h["row"] for h in (_c7[0].get("previous") or {}).get("headings") or []] == [h["row"] for h in _old["headings"]]
     and 5 in [h["row"] for h in _old["headings"]] and 5 not in [h["row"] for h in _new["headings"]]
     and _new["hints"] == [HINT_TEXT, AGAIN] and not ST.SUSPENDED,
     f"호출 {len(_c7)} · 힌트 {_c7[0].get('hints') if _c7 else None} · 기록 제목 {[h['row'] for h in _new['headings']]}")
_c8, _b8 = _reopen(["하나 더 바꿔 본다", "q"])
show("B127 ⓔ 확정한 시트에 힌트를 준 뒤 q → 확정 기록이 바이트까지 그대로",
     len(_c8) == 1 and _b8 == _b7 and not ST.SUSPENDED, f"호출 {len(_c8)} · 같음 {_b8 == _b7}")

show("B130 ⓕ 확정한 시트를 다시 연 입력의 앞 출력 = 앞 판단 전체(앞 고침 목록 · 고친 나무 · 사다리 고침)",
     _c7 and [e.get("row") for e in (_c7[0].get("previous") or {}).get("edits") or []]
     == [e.get("row") for e in (_old.get("answer") or {}).get("edits") or []] and (_old.get("answer") or {}).get("edits")
     and "rules" in (_c7[0].get("previous") or {}), f"앞 고침 {[(e.get('row'), e.get('what')) for e in (_c7[0].get('previous') or {}).get('edits') or []] if _c7 else None}")

# ────────────────────────────────────────────────────────────── B130 ③④⑤ 나무 · 문서 규칙 · 옛 확정
print("\n■ B130 힌트는 문서 규칙 · 옛 목차 판의 확정도 재생")
DID2, S1, S2 = "B130R", "설비 사양", "이송"
RULE_HINT = "'가.'는 유닛 단이다"
_p2 = TMP / f"{DID2}.xlsx"
_wb = Workbook()
_wb.remove(_wb.active)
for _n, _rows in ((S1, ["가. 공급부", "1) 속도", "속도는 50이다.", "나. 적층부", "1) 장력", "장력은 30이다."]),
                  (S2, ["가. 이송부", "벨트 장력은 2kN이다.", "나. 반전부", "반전 시간은 2초다."])):
    _ws = _wb.create_sheet(title=_n)
    for _i, _v in enumerate(_rows, 1):
        _ws.cell(row=_i, column=1, value=_v)
_wb.save(_p2)


def _rule_llm(body):
    """가짜 ⑪ — 사다리는 코드 사다리 · 시트 확인은 힌트가 꼴 규칙이면 사다리 고침으로 되말한다 · 고침은 없다(코드가 그 서명 줄 전부에
    적용한다)."""
    if body.get("task") == "ladder":
        return _ladder(body)
    said = [{"shape": "가.", "role": "대상", "parent_shape": None, "said": "'가.' 줄은 대상의 단"}]
    hit = any(RULE_HINT in h for h in body.get("hints") or [])
    return {"answers": _body_answers(body), "edits": [], "rules": said if hit else [],
            "hint_status": _hs(body, "규칙", [1] if hit else [])}


def _parse2(confirmed=None):
    return pipeline.parse(BX, DID2, str(_p2), closed_list=[], sheet_roles={S1: "prose", S2: "prose"},
                          structure=ST.structurer(), structure_confirmed=confirmed)


struct_map.invalidate(DID2)
CALLS.clear()
_prompts, _it = [], iter([RULE_HINT, "c", "c"])
_screen.ask = lambda prompt: (_prompts.append(prompt), next(_it))[1]
_buf = io.StringIO()
with Live(by={"structure": _rule_llm}), contextlib.redirect_stdout(_buf):
    _r9, _go = SS.gate(_parse2(), DID2, lambda: _parse2(), layers=["process"])
_screen.ask = _ask0
_scr = _buf.getvalue()
_fr9 = _r9.report["structure"]["프레임"]
_s2calls = [b for p_, b in CALLS if p_ == "structure" and b.get("frame") == S2]
# 기대 변경(B148 ① — 사다리 고침은 역할만 건다 · 카테고리 칸 0 · 카테고리는 그래프 단계의 목차 노드화)
_tgt = {f: {h["row"]: (h.get("role"), h.get("name")) for h in _fr9[f]["headings"]} for f in (S1, S2)}
show("ⓔ 문서 규칙 — 첫 시트 힌트 → 사다리 고침(서명 가. · 대상) → 그 문서의 「가.」 줄 전부(둘째 시트도 첫 호출부터 힌트) · "
     "화면에 적용 수",
     _go and _tgt[S1].get(1) == ("대상", "공급부") and _tgt[S1].get(4) == ("대상", "적층부")
     and _tgt[S2].get(1) == ("대상", "이송부") and _tgt[S2].get(3) == ("대상", "반전부")
     and _s2calls and RULE_HINT in (_s2calls[-1].get("hints") or [])          # 힌트 뒤 둘째 시트의 첫 호출부터(파싱 첫 판은 힌트 전)
     and "적용 2줄 / 그 서명 전체 2줄" in _scr,
     f"S1 {_tgt[S1]} · S2 {_tgt[S2]} · S2 호출 {len(_s2calls)} · 힌트 {[b.get('hints') for b in _s2calls]} · 적용 줄 "
     f"{[ln.strip()[:60] for ln in _scr.splitlines() if '사다리 고침' in ln][:2]} · 묻는 줄 {_prompts[:1]}")
struct_map.invalidate(DID2)
CALLS.clear()
with Live(by={"structure": _rule_llm}):
    _r10 = _parse2(confirmed=ST.confirmed_of(DID2))
_rec = ST.confirmed_of(DID2)
show("ⓔ 확정 → 재구축 재생 — 구조 LLM 0 · 같은 나무 · 기록에 목차 판 · 문서 힌트 · 문서 규칙",
     not [1 for p_, _b in CALLS if p_ == "structure"]
     and all(_r10.report["structure"]["프레임"][f]["headings"] == _fr9[f]["headings"] for f in (S1, S2))
     and all(v.get("toc") == toc.TOC_VERSION and v.get("doc_hints") == [RULE_HINT] and v.get("doc_rules")
             for v in _rec.values()), f"재생 호출 {len(CALLS)} · 기록 {sorted(_rec)}")
# B148 ③ — 카테고리가 든 옛 확정 기록(B148 전 꼴): 나무 · 이름은 확정 그대로 · 카테고리 칸은 읽지 않는다(기록은 지우지 않는다)
_raw148 = json.loads(ST.confirmed_path().read_text(encoding="utf-8"))


def _with_cat(x):
    if isinstance(x, dict):
        return {**{k: _with_cat(v) for k, v in x.items()}, **({"category": "Unit"} if x.get("name") else {})}
    return [_with_cat(v) for v in x] if isinstance(x, list) else x


ST.confirmed_path().write_text(json.dumps({**_raw148, DID2: _with_cat(_raw148[DID2])}, ensure_ascii=False), encoding="utf-8")
ST.DOC.pop(DID2, None)
struct_map.invalidate(DID2)
CALLS.clear()
with Live(by={"structure": _rule_llm}), contextlib.redirect_stdout(io.StringIO()):
    _r12 = _parse2(confirmed=ST.confirmed_of(DID2))
    _md12 = SS.md_of(DID2, _r12)
_txt12 = _md12.read_text(encoding="utf-8") if _md12 else ""
_fr12 = _r12.report["structure"]["프레임"]
show("ⓔ 카테고리가 든 옛 확정 기록 — 나무 · 이름은 확정 그대로(구조 LLM 0) · 봉투에 카테고리 칸 0(카테고리는 목차 노드화가 정한다) · "
     "구조 확인 화면 · md에 카테고리 칸 0 · 기록은 그대로",
     not [1 for p_, _b in CALLS if p_ == "structure"]
     and all(_fr12[f]["headings"] == _fr9[f]["headings"] for f in (S1, S2))
     and '"category"' not in json.dumps(_r12.envelope, ensure_ascii=False)
     and "카테고리" not in _scr and _txt12 and "카테고리" not in _txt12 and "Unit" not in _txt12
     and '"category"' in ST.confirmed_path().read_text(encoding="utf-8"),
     f"재생 호출 {len(CALLS)} · 나무 같음 {[_fr12[f]['headings'] == _fr9[f]['headings'] for f in (S1, S2)]} · md "
     f"{len(_txt12)}자")
ST.confirmed_path().write_text(json.dumps(_raw148, ensure_ascii=False), encoding="utf-8")
_raw = json.loads(ST.confirmed_path().read_text(encoding="utf-8"))
for _v in _raw[DID2].values():
    _v["toc"] = "toc-5"                                 # 옛 목차 판의 확정 (B222 ④ — 기대 변경: 옛 판도 그대로 재생)
ST.confirmed_path().write_text(json.dumps(_raw, ensure_ascii=False), encoding="utf-8")
_r11 = []
for _i in range(2):                                     # 둘째는 재구축 재생 — 보존분 없이 기록만으로
    ST.DOC.pop(DID2, None)
    struct_map.invalidate(DID2)
    CALLS.clear()
    with Live(by={"structure": _rule_llm}), contextlib.redirect_stdout(io.StringIO()):
        _r11.append(_parse2(confirmed=ST.confirmed_of(DID2)))
_f11 = _r11[0].report["structure"]["프레임"]
show("B222 ⓔ 옛 목차 판(toc-5)으로 확정한 시트도 그대로 재생 — 같은 나무 · 구조 LLM 0 · 「옛 목차 판」 표지(구조 셈 · 시트 머리) · "
     "재구축 재생 같음",
     sorted(_r11[0].report["structure"].get("옛 목차 판") or []) == sorted([S1, S2])
     and all(_f11[f].get("confirmed") and _f11[f].get("old_toc") and _f11[f]["headings"] == _fr9[f]["headings"] for f in (S1, S2))
     and not [1 for p_, _b in CALLS if p_ == "structure"] and ST.counts(_r11[0].report["structure"])["옛 목차 판"] == 2
     and "옛 목차 판" in split_report.sheet_block(S1, _f11[S1], [])[0]
     and all(_r11[1].report["structure"]["프레임"][f]["headings"] == _f11[f]["headings"] for f in (S1, S2)),
     f"옛 목차 판 {_r11[0].report['structure'].get('옛 목차 판')} · 재생 호출 {len(CALLS)}")
_raw.pop(DID2, None)
ST.confirmed_path().write_text(json.dumps(_raw, ensure_ascii=False), encoding="utf-8")

# ────────────────────────────────────────────────────────────── ⓕ --split-only
print("\n■ ⓕ ingest-file --split-only")
ST.confirmed_path().unlink(missing_ok=True)
_register("process", "b126_process")
(HINTS / f"{DID}@structure.json").write_text(json.dumps({E: {"edits": EDITS[:1], "headings": []}}, ensure_ascii=False),
                                             encoding="utf-8")
struct_map.invalidate(DID)
_md_p = _P.export(f"split_{DID}.md")
_md_p.unlink(missing_ok=True)
_h0 = data_hash()
_out = _run("ingest-file", str(_x), "--doc-type", "b126_process", "--allow-mock", "--coord", "노칭",
            "--sheets", "1-3:prose", "--split-only")
(HINTS / f"{DID}@structure.json").unlink(missing_ok=True)
_unregister("b126_process")                              # 등록 단은 클린이 남긴다 — 시험 몫을 치운다
ST.confirmed_path().unlink(missing_ok=True)
show("ⓕ `--split-only` — 구조까지(추출 0 · 그래프 쓰기 0) · md가 선다(고침 · 이유)",
     data_hash() == _h0 and _md_p.exists() and WHY["대상"] in _md_p.read_text(encoding="utf-8")
     and "구조까지" in _out and "추출" not in "".join(ln for ln in _out.splitlines() if ln.strip().startswith("[단계]")),
     " / ".join(ln.strip() for ln in _out.splitlines() if "구조까지" in ln or "split_" in ln)[:300])

# ────────────────────────────────────────────────────────────── B148 ③ 전후 비교 — show structure --diff
import shutil as _sh148                                   # noqa: E402
_saved = TMP / "parsed_saved"
_sh148.rmtree(_saved, ignore_errors=True)
_sh148.copytree(_P.work("parsed"), _saved)
_pe = json.loads((_saved / f"{DID}.json").read_text(encoding="utf-8"))
_u = next(u for u in (_pe.get("structure") or {}).get("units") or [] if len(u.get("chunks") or []) >= 2)
_gone = _u["chunks"].pop()                               # 저장본 한 시트의 청크 경계를 바꾼다(끝 청크를 앞 청크에 합친 꼴)
_pe["chunks"] = [c for c in _pe["chunks"] if c.get("source_locator") != _gone]
(_saved / f"{DID}.json").write_text(json.dumps(_pe, ensure_ascii=False), encoding="utf-8")
_od = _run("show", "structure", "--diff", str(_saved))
_sum = next((ln for ln in _od.splitlines() if ln.strip().startswith("합 —")), "")
show("ⓖ 전후 비교 — 봉투 폴더 둘(한 시트의 청크 경계를 바꾼 사본) → 바뀐 시트 1 · 역할이 바뀐 시트 0",
     "청크 경계가 바뀐 시트 1" in _sum and "시트 역할이 바뀐 시트 0" in _sum, _sum.strip() or _od[-200:])

# ────────────────────────────────────────────────────────────── B197 ⑤ 청크 나눔 — 본문 목록 · 형제 꼴 · 고르게 · 문구 · md
print("\n■ B197 ⑤ 본문 목록 · 형제 꼴 일관성 · 조각 수를 먼저 · 고르게 · 문구 · md")
from cli import parse as CP197                                   # noqa: E402
from parser import sig as SG197, struct_lists as SL197, tuning as TU197   # noqa: E402
_item197 = lambda i: f"{i}) 주액 노즐 {i}번 정량 주입 조건과 세척 주기"         # noqa: E731 — 한 행짜리 번호 줄(창작)


def _doc197(body):
    """「1. 주액 설비」(큰 구간 — 「가. 주액」 + 한 행짜리 「1) … 28)」 · `body`면 줄마다 본문) + 「2. 검사 설비」(작은 구간)."""
    rows = ["1. 주액 설비", "본 사양은 주액 설비의 범위를 정한다.", "가. 주액"]
    for i in range(1, 29):
        rows += [_item197(i)] + ([f"노즐 {i}의 세부 조건은 따로 정한다."] if body else [])
    rows += ["2. 검사 설비", "검사는 매 셀마다 한다."]
    p = TMP / f"B197_{int(body)}.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "주액 사양"
    for r, v in enumerate(rows, 1):
        ws.cell(row=r, column=1, value=v)
    wb.save(p)
    struct_map.invalidate(f"B197S{int(body)}")
    return pipeline.parse(BX, f"B197S{int(body)}", str(p), closed_list=[], sheet_roles={"주액 사양": "prose"},
                          structure=ST.structurer())


TU197.apply({"chunk_max_chars": 600})            # 작은 창작 표본에서 상한을 넘게(사내 손잡이 자리 — 수치는 근거가 아니다)
_r0, _r1 = _doc197(False), _doc197(True)
_c0 = [c for c in _r0.envelope["chunks"] if (c.get("meta") or {}).get("char_cap_from")]
_c1 = [c for c in _r1.envelope["chunks"] if (c.get("meta") or {}).get("char_cap_from")]
_g0 = [c for c in _c0 if "가. 주액" in str((c.get("meta") or {}).get("section_path"))]
_g1 = [c for c in _c1 if "가. 주액" in str((c.get("meta") or {}).get("section_path"))]
_n0 = [n for fr in (_r0.report["structure"]["프레임"]).values() for n in fr.get("needs") or [] if n.get("tag") == SL197.TAG_LIST]
_sum1 = sum(len(c["text"]) for c in _g1)
show("B197 ⓘ 「가. 주액」 + 한 행짜리 「1) … 28)」(본문 없음) → 본문 목록(판단 필요 「목록: 본문으로 28줄」) → 본문 · ⌈글자 ÷ 상한⌉ = 2조각 · 고르게 · "
     "경로 둘 다 「가. 주액」 · 「1)」에 본문이 있는 판 → 제목 그대로 · 제목 경계에서 고르게(줄마다 아님)",
     len(_g0) == 2 and all(str(c["meta"]["section_path"]).endswith("가. 주액") for c in _g0)
     and abs(len(_g0[0]["text"]) - len(_g0[1]["text"])) < 120 and _n0 and "28줄" in _n0[0]["why"]
     and 2 <= len(_g1) <= -(-_sum1 // 600) + 1 and all(c["meta"]["char_cap_by"] == "제목" for c in _g1)
     and all(str(c["meta"]["section_path"]).endswith("가. 주액") for c in _g1),
     f"목록 판 {[len(c['text']) for c in _g0]} · 본문 판 {[len(c['text']) for c in _g1]} · {(_n0 or [{}])[0].get('why')}")

# ⓙ 형제 꼴 섞임(구조 대역) — 같은 부모 아래 「1)」 다섯 중 둘만 제목 → 모두 본문(많은 쪽) · 판단 필요 · 사람이 고친 줄은 그대로
_lab197 = [{"row": 0, "text": "시트", "sig": None}] + [{"row": r, "text": t, "sig": SG197.signature(t)[0]} for r, t in
                                                      [(1, "2. 치수"), (2, "1) 길이"), (3, "2) 폭"), (4, "3) 두께"), (5, "4) 무게"),
                                                       (6, "5) 높이"), (7, "치수 본문이다.")]]
_st197 = {"headings": [{"row": 1, "parent": None}, {"row": 2, "parent": 1}, {"row": 4, "parent": 1}]}
_j0 = SL197.apply(_st197, _lab197)
_j1 = SL197.apply(_st197, _lab197, fixes={2: {"role": "주제"}})
show("B197 ⓙ 같은 부모 아래 「1)」 다섯 중 둘만 제목 → 모두 본문(많은 쪽) · 「판단 필요 — 형제 꼴 섞임」 · 사람이 고친 줄(2행)은 제목 그대로",
     [h["row"] for h in _j0["headings"]] == [1] and any(n.get("tag") == SL197.TAG_MIX for n in _j0["needs"])
     and [h["row"] for h in _j1["headings"]] == [1, 2],
     f"고침 없음 {[h['row'] for h in _j0['headings']]} · 고침 {[h['row'] for h in _j1['headings']]}")

# ⓚ 문구 「… → b조각(제목 경계 c · 행 경계 d)」 · md — 청크가 시작하는 제목은 접지 않는다 · 크기 나눔 조각의 ✂에 (나눔 i/n)
_buf197 = io.StringIO()
with contextlib.redirect_stdout(_buf197):
    CP197.print_split_notes(_r1.report)
_fr1 = _r1.report["structure"]["프레임"]["주액 사양"]
_tl1 = [ln for ln, _need in split_report.toc_lines("주액 사양", _fr1, split_report.chunks_of(_r1.envelope, "주액 사양"))]
_starts = [int(str(c["source_locator"]).split("!R")[1].split("-")[0]) for c in _g1]
show("B197 ⓚ 문구 「글자 상한 초과 a청크 → b조각(제목 경계 c · 행 경계 d)」 · md 목차에 조각이 시작하는 제목 줄이 다 보인다(접히지 않음) · "
     "✂ 「(나눔 i/n)」",
     re.search(r"글자 상한 초과 \d+청크 → \d+조각\(제목 경계 \d+ · 행 경계 \d+\)", _buf197.getvalue()) is not None
     and all(any(f"{r}행 " in ln and "청크" not in ln.split(f"{r}행 ")[0][-3:] for ln in _tl1) for r in _starts)
     and any("(나눔 1/" in ln for ln in _tl1),
     f"{[ln.strip() for ln in _buf197.getvalue().splitlines() if '글자 상한' in ln]} · 시작 {_starts}")

# ⓛ 상한 이하 청크는 바이트 그대로 — 같은 문서를 상한 없이(크게) 자른 것과 「2. 검사 설비」 청크가 같다
TU197.apply({"chunk_max_chars": 1000000})
_rb = _doc197(True)
TU197.apply({})
_small = lambda env: [(c["source_locator"], c["text"], c.get("section")) for c in env["chunks"]
                      if "2. 검사 설비" in str((c.get("meta") or {}).get("section_path"))]   # noqa: E731
show("B197 ⓛ 상한 이하 청크 바이트 같음 — 상한을 넘던 구간만 나뉘고 「2. 검사 설비」 청크(위치 · 글 · 경로)는 상한 없는 판과 같다",
     _small(_rb.envelope) and _small(_rb.envelope) == _small(_r1.envelope), f"{_small(_r1.envelope)}")

# B200 ⓪ 긴급(사내 rfq_packaging) — 아래에 본문 · 판단 필요 줄이 붙은 제목은 접지 않는다(접힌 부모를 자식이 찾다 KeyError)
def _frk(need=True):
    labs = [(10, "1) 가"), (11, "2) 나"), (12, "3) 다"), (13, "4) 라"), (14, "판단할 본문")]
    return {"labels": [{"row": r, "text": tx} for r, tx in (labs if need else labs[:4])],
            "headings": [{"row": r, "parent": None, "role": "제목"} for r in (10, 11, 12, 13)],
            "needs": [{"row": 14, "kind": "판단 필요"}] if need else []}


def _toc(fr):
    try:
        return [ln for ln, _need in split_report.toc_lines("시트", fr)]
    except Exception as e:                                    # noqa: BLE001 — 죽으면 그 까닭이 근거
        return [f"{type(e).__name__} {e}"]


_tlk = _toc(_frk())
_i4 = next((i for i, ln in enumerate(_tlk) if "13행 " in ln), None)
show("B200 ⓪-1 형제 제목 넷(부모 없음) + 마지막 제목 아래 판단 필요 본문 — 죽지 않고 14행이 13행 아래 · 10행 뒤 「외 2줄(R11~R12)」",
     _i4 is not None and _i4 + 1 < len(_tlk) and "14행 " in _tlk[_i4 + 1]
     and len(_tlk[_i4 + 1]) - len(_tlk[_i4 + 1].lstrip(" │")) > 0
     and any("외 2줄" in ln and "11" in ln and "12" in ln for ln in _tlk[:_i4]), " / ".join(_tlk))
_tln = _toc(_frk(need=False))
show("B200 ⓪-2 판단 필요를 빼면 그 제목도 접힌다 — 「외 3줄(R11~R13)」(접기 그대로)",
     any("외 3줄" in ln and "11" in ln and "13" in ln for ln in _tln) and not any("13행 " in ln for ln in _tln), " / ".join(_tln))

# ────────────────────────────────────────────────────────────── B216 명령은 코드가 바로 · 힌트마다 처리 줄 · 행 번호 규칙
print("\n■ B216 구조 확인 — 명령(LLM 0) · 범위 붙임 · 행 번호 규칙 · 힌트 처리 줄 · 재생")
DID3, A3, B3, C3 = "B216C", "공급 사양", "검사 사양", "세부 사양"
_p3 = TMP / f"{DID3}.xlsx"
_wb = Workbook()
_wb.remove(_wb.active)
for _n, _rows in ((A3, ["가. 공급부", "공급부는 소재를 넣는다.", "(1) 투입 기준", "투입은 매분 한다.", "1) 속도", "속도는 50이다.", "나. 적층부",
                        "보조 기준", "보조 본문이다.", "1) 장력", "장력은 30이다.", "다. 검사부", "검사 본문이다."]),
                  (B3, ["가. 외관", "외관 본문이다.", "(1) 표면", "표면 본문이다.", "1) 흠", "흠 본문이다.", "A. 세부", "세부 본문이다."]),
                  (C3, [x for k in range(1, 16) for x in [f"{k}) 항목{k}"] + [f"항목{k}의 {j}번째 기준이다." for j in range(1, 6)]])):
    _ws = _wb.create_sheet(title=_n)
    for _i, _v in enumerate(_rows, 1):
        _ws.cell(row=_i, column=1, value=_v)
_wb.save(_p3)
_RR = lambda **k: {"shape": None, "row": None, "parent_row": None, "same_as_row": None, "role": None, "parent_shape": None,
                   "scope": "꼴 전부", "said": "행 번호 규칙", **k}


def _llm216(body):
    """가짜 ⑪ — 첫 시트는 「1)은 (1)과 같은 단」 · 둘째 시트는 「A.의 부모 꼴은 가.」(행 번호로 · ⓓ)."""
    if body.get("task") == "ladder":
        return _ladder(body)
    rules = {A3: [_RR(row=5, same_as_row=3)], B3: [_RR(row=7, parent_row=1)]}.get(body["frame"], [])
    return {"answers": [], "edits": [], "rules": rules, "hint_status": _hs(body), "as_draft": True}   # 판단 필요는 초안 그대로 (B218 ②)


def _parse3(did=DID3, confirmed=None):
    return pipeline.parse(BX, did, str(_p3), closed_list=[], sheet_roles={A3: "prose", B3: "prose", C3: "prose"}, structure=ST.structurer(),
                          structure_confirmed=confirmed, structure_fixes=ST.fixes_of(did))


_par = lambda r, f: {h["row"]: h.get("parent") for h in r.report["structure"]["프레임"][f]["headings"]}
struct_map.invalidate(DID3)
with Live(by={"structure": _llm216}):
    _r30 = _parse3()
_fr30 = _r30.report["structure"]["프레임"]
show("B216 ⓓ 행 번호 규칙 — {row, same_as_row} · {row, parent_row} 답이 서명으로 바뀌어 문서 전체 · 뒤 시트에(1)은 (1)의 형제 · A.는 가. 아래)",
     _par(_r30, A3).get(5) == 1 and _par(_r30, B3).get(5) == 1 and _par(_r30, B3).get(7) == 1
     and any(x.get("shape") == "9)" and x.get("same_as") == "(9)" for x in _fr30[A3]["rules"])
     and any(x.get("shape") == "A." and x.get("parent_shape") == "가." for x in _fr30[B3]["rules"]),
     f"A {_par(_r30, A3)} · B {_par(_r30, B3)} · 규칙 {[(x.get('shape'), x.get('same_as'), x.get('parent_shape')) for x in _fr30[A3]['rules'] + _fr30[B3]['rules']]}")
_cmds = ["R8 제목", "R8 부모 R7", "R199 제목", "R5 꼴 부모 R3", "R5 같은 단 R3", "R3 제목 아님", "R1 대상", "R7 역할 묶음",
         "c", "c", "R1~R90 붙임", "c"]
_it = iter(_cmds)
_screen.ask = lambda prompt: next(_it)
_buf = io.StringIO()
CALLS.clear()
with Live(by={"structure": _llm216}), contextlib.redirect_stdout(_buf):
    _r31, _go = SS.gate(_r30, DID3, lambda: _parse3(confirmed=ST.confirmed_of(DID3)), layers=["process"])
_screen.ask = _ask0
_cmds = [c for c in _cmds if c != "c"]
_out = {c: next((ln.strip() for ln in _buf.getvalue().splitlines() if ln.strip().startswith(c + " — ")), "") for c in _cmds}
_fx, _fc = ST.fixes_of(DID3)[A3], ST.fixes_of(DID3)[C3]
_nums = re.search(r"청크 (\d+) → (\d+)", _out["R1~R90 붙임"])
_one = [c for c in split_report.chunks_of(_r31.envelope, C3) if "항목1의" in c["text"] and "항목15의" in c["text"]]
show("B216 ⓐ 명령 — 제목 · 부모 · 범위 붙임 · 꼴 부모 · 같은 단 · 제목 아님 · 대상 · 역할 각각 적용 줄(바뀐 수) · 시트 밖 줄은 이유 줄 · LLM 0 · "
     "기록에 동사째",
     _go and all("— 적용 · 목차 줄" in _out[c] for c in _cmds if c != "R199 제목") and "버림: 시트에 없는 줄" in _out["R199 제목"]
     and "뒤 시트 1" in _out["R5 꼴 부모 R3"] and "뒤 시트 1" in _out["R5 같은 단 R3"]
     and not [b for p_, b in CALLS if p_ == "structure"]
     and _fx[8]["what"] == ["제목 더함", "부모 바꿈"] and _fc[1]["what"] == ["붙임"] and _fc[1]["to_row"] == 90
     and _fx[3]["what"] == ["제목 뺌"] and _par(_r31, A3).get(8) == 7 and 3 not in _par(_r31, A3),
     " / ".join(_out.values()) + f" · 호출 {len(CALLS)} · 기록 {[(r, x.get('what')) for r, x in _fx.items()]} · 8행 {_par(_r31, A3).get(8)}")
show("B216 ⓑ 범위 붙임 — 잘게 나뉜 R1~R90이 한 청크(청크 수 앞 → 뒤가 줄에)",
     _nums and int(_nums[2]) == 1 < int(_nums[1]) and len(_one) == 1, f"{_nums[0] if _nums else _out['R1~R90 붙임']} · 한 청크 {len(_one)}")
struct_map.invalidate(DID3)
ST.DOC.pop(DID3, None)
CALLS.clear()
with Live(by={"structure": _llm216}):
    _r32 = _parse3(confirmed=ST.confirmed_of(DID3))
show("B216 ⓐ 재구축 재생 — 보존분 없이 확정 + 고침 기록만으로 같은 나무 · 같은 청크 · 구조 LLM 0",
     all(_r32.report["structure"]["프레임"][f]["headings"] == _r31.report["structure"]["프레임"][f]["headings"] for f in (A3, B3, C3))
     and all(_by(_r32, f) == _by(_r31, f) for f in (A3, C3)) and not [b for p_, b in CALLS if p_ == "structure"], f"재생 호출 {len(CALLS)}")

DID4 = "B216H"
_r40 = _parse3(DID4)                                     # 첫 판은 힌트 파일 전 — 힌트 회차가 나무를 바꾼다(B222 ③ 바뀐 것 없음과 가른다)
(HINTS / f"{DID4}@structure.json").write_text(json.dumps({A3: {
    "answers": [], "edits": [{"row": 8, "what": "제목 더함", "parent": 7, "to_row": None, "role": None, "name": None, "why": "힌트"}],
    "rules": [{"shape": "가)", "role": None, "parent_shape": None, "scope": "꼴 전부", "said": "틀린 서명"}],
    "hint_status": [{"hint": 1, "kind": "행", "edits": [1], "rules": [], "why": None},
                    {"hint": 2, "kind": "규칙", "edits": [], "rules": [1], "why": None}]}}, ensure_ascii=False), encoding="utf-8")
from core.build import ladder as _LA216                     # noqa: E402
_n216, _hc = [], _LA216.hint_check
_LA216.hint_check = lambda *a, **k: (_n216.append(a[1]), _hc(*a, **k))[1]
_it = iter(["R8을 나. 아래 제목으로", "R10과 R5는 같은 단이다", "보조 기준은 묶음이다", "q"])
_screen.ask = lambda prompt: next(_it)
_buf = io.StringIO()
with contextlib.redirect_stdout(_buf):
    SS.gate(_r40, DID4, lambda: _parse3(DID4), layers=["process"])
_screen.ask, _LA216.hint_check = _ask0, _hc
(HINTS / f"{DID4}@structure.json").unlink(missing_ok=True)
_hl = [ln.strip() for ln in _buf.getvalue().splitlines() if ln.strip().startswith("힌트 ") and " — " in ln]
show("B216 ⓒ 힌트마다 처리 줄 — 반영(명령 꼴) · 서명을 틀린 규칙은 버림 + 직접 명령(힌트의 행 번호로) · 빠진 힌트는 한 번 다시 묻고 「답 없음」",
     any(ln.startswith("힌트 1 ") and "반영: R8 제목" in ln for ln in _hl)
     and any(ln.startswith("힌트 2 ") and "버림: 문서에 없는 서명 '가)' → 직접: R10 같은 단 R5" in ln for ln in _hl)
     and any(ln.startswith("힌트 3 ") and "답 없음" in ln for ln in _hl) and _n216.count(A3) == 5,
     f"확인 {_n216.count(A3)} · " + " / ".join(_hl[-3:]))
ST.confirmed_path().unlink(missing_ok=True)
ST.fixes_path().unlink(missing_ok=True)

# ────────────────────────────────────────────────────────────── B218 보기 · 상위 구조(머리 · 무시 · 절 · 나눔) · 힌트 · 명령 · 옛 판 재생
print("\n■ B218 구조 확인 — 보기 한 벌 · 머리 · 무시 · 상위 절 · 나눔 · 힌트의 사람 말 · 명령 · 확정 재생")
from core.build import ladder as LA                         # noqa: E402
DID5, F5 = "B218A", "사양"
_R5 = ["QF-12 견적 요청서 양식", "작성일 2026-11-01", "RFQ 장비 구매 사양서", "일반 사항", "납기는 계약 뒤 90일이다.", "설치는 공급사가 한다.",
       "기술 요구", "전원과 통신을 갖춘다.", "1. 전원", "전원은 380V다.", "2. 통신", "통신은 이더넷이다.", "납품 조건", "운송은 공급사 부담이다."]
_p5 = TMP / f"{DID5}.xlsx"
_wb = Workbook()
_ws = _wb.active
_ws.title = F5
for _i, _v in enumerate(_R5, 1):
    _ws.cell(row=_i, column=1, value=_v)
_wb.save(_p5)
_parse5 = lambda **k: pipeline.parse(BX, DID5, str(_p5), closed_list=[], sheet_roles={F5: "prose"}, structure=ST.structurer(),
                                     structure_fixes=ST.fixes_of(DID5), **k)
_paths = lambda r: [split_report.path_of(F5, c) for c in split_report.chunks_of(r.envelope, F5)]
_texts = lambda r: "\n".join(c["text"] for c in split_report.chunks_of(r.envelope, F5))
_none = lambda b: _ladder(b) if b.get("task") == "ladder" else {"answers": [], "edits": [], "rules": [], "hint_status": _hs(b)}
_seen, _view0 = [], LA.view
LA.view = lambda *a, **k: (_seen.append(k.get("fold", a[4] if len(a) > 4 else False)), _view0(*a, **k))[1]
struct_map.invalidate(DID5)
with Live(by={"structure": _none}):
    _r50 = _parse5()
_in5 = next(b for p_, b in CALLS if p_ == "structure" and b.get("task") == "check" and b.get("frame") == F5)
_fr50 = _r50.report["structure"]["프레임"][F5]
_md5 = split_report.sheet_block(F5, _fr50, split_report.chunks_of(_r50.envelope, F5), md=True)
_screen.VERBOSE = True
_v5 = split_report.sheet_block(F5, _fr50, split_report.chunks_of(_r50.envelope, F5))
_screen.VERBOSE = False
_scr5 = split_report.sheet_block(F5, _fr50, split_report.chunks_of(_r50.envelope, F5))
LA.view = _view0
_labs = [{"row": 0, "text": "큰 시트"}] + [{"row": r, "text": f"{r // 100}. 절" if r % 100 == 1 else f"본문 {r}줄"} for r in range(1, 701)]
_big = LA.view(_labs, [{"row": r, "parent": None} for r in range(1, 701, 100)], [])
_rows5 = [ln for ln in _in5["view"] if ln.startswith("R")]
show("B218 ⓐ 보기 — LLM 입력 · md · 사람 -v · 사람 기본(접음)이 같은 함수 · 줄마다 R<n> 앞 60자(본문 줄 포함) · 600줄 넘는 시트는 "
     "청크 경계 앞뒤 3줄만 남기고 「…n줄 접음」",
     _seen == [False, False, False, True] and len(_rows5) == len(_R5) and all(f"R{i} " in "\n".join(_rows5) for i in range(1, 15))
     and sum(1 for ln in _md5 if ln.startswith("  R")) == len(_R5) == sum(1 for ln in _v5 if ln.startswith("  R"))
     and any("줄 접음" in ln for ln in _scr5) and any(ln.startswith("…") and "줄 접음" in ln for ln in _big)
     and "R4 본문 4줄" in _big and "R5 본문 5줄" not in _big and len(_big) < 70,
     f"보기 부름 {_seen} · 시트 확인 입력 {len(chr(10).join(_in5['view']))}자 · 큰 시트 {len(_labs) - 1}줄 → {len(_big)}줄")
(HINTS / f"{DID5}@structure.json").write_text(json.dumps({F5: {
    "answers": [], "edits": [], "rules": [], "head": {"row": 3, "why": "진짜 머리"}, "ignore": [{"from": 1, "to": 2, "why": "양식 · 작성일"}],
    "sections": [{"row": 4, "level": 1, "why": "절"}, {"row": 7, "level": 1, "why": "절"}, {"row": 13, "level": 1, "why": "절"},
                 {"row": 9, "level": 3, "why": "단 밖"}]}}, ensure_ascii=False), encoding="utf-8")
struct_map.invalidate(DID5)
_r51 = _parse5()
(HINTS / f"{DID5}@structure.json").unlink()
_h51 = {h["row"]: h.get("parent") for h in _r51.report["structure"]["프레임"][F5]["headings"]}
_u51 = (_r51.envelope.get("structure") or {}).get("units") or [{}]
show("B218 ⓑ 머리 R3 · 무시 R1~R2 · 절 셋 → 청크 경로가 「사양 › RFQ 장비 구매 사양서 › …」 · R1 · R2는 목차 · 청크 밖(봉투의 이름표에는 있다) · "
     "단 밖 절은 이유와 함께 버림 · ⓕ 아래 단 번호 제목(1. · 2.)은 초안 그대로 제목",
     _paths(_r51) and all(p.startswith(f"{F5} › {_R5[2]}") for p in _paths(_r51)) and _R5[0] not in _texts(_r51)
     and _R5[1] not in _texts(_r51) and _R5[0] in json.dumps(_u51[0].get("labels"), ensure_ascii=False)
     and {_h51.get(4), _h51.get(7), _h51.get(13)} == {3} and 1 not in _h51 and 9 in _h51 and 11 in _h51
     and any("단 3은" in (e.get("버림") or "") for e in _r51.report["structure"]["프레임"][F5]["edits_dropped"]),
     f"경로 {_paths(_r51)} · 목차 {_h51}")
_A3 = lambda b: _ladder(b) if b.get("task") == "ladder" else {"answers": [], "edits": [], "rules": [], "hint_status": [], "as_draft": True}
struct_map.invalidate(DID3)
_r52 = _parse3()                                            # mock · 힌트 없음 — 지금의 초안
struct_map.invalidate(DID3)
with Live(by={"structure": _A3}):
    _r53 = _parse3()
show("B218 ⓒ 번호 체계가 선 시트 — 답 「초안 그대로」 → 청크 · 경로가 지금과 바이트 같음 · 답 빠짐 0",
     all(_by(_r53, f) == _by(_r52, f) and split_report.chunks_of(_r53.envelope, f) == split_report.chunks_of(_r52.envelope, f)
         for f in (A3, B3, C3)) and not any(_r53.report["structure"]["프레임"][f]["missing"] for f in (A3, B3)),
     f"청크 {[len(_by(_r53, f)) for f in (A3, B3, C3)]}")
_H5 = "3행이 주제야 · 위 두 줄은 양식이야"
_n5 = []


def _llm5(b):
    """가짜 ⑪ — 힌트 1은 머리 · 무시로 반영 · 힌트 2는 이유 빈 「못 함」(다시 물어도 빈 이유)."""
    if b.get("task") == "ladder":
        return _ladder(b)
    _n5.append(b.get("retry"))
    st = [{"hint": 1, "kind": "행", "edits": [], "rules": [], "upper": ["head", "ignore"], "why": None},
          {"hint": 2, "kind": "못 함", "edits": [], "rules": [], "upper": [], "why": ""}]
    return {"answers": [], "edits": [], "rules": [], "hint_status": st[:len(b.get("hints") or [])], "head": {"row": 3, "why": "힌트"},
            "ignore": [{"from": 1, "to": 2, "why": "힌트"}], "sections": [], "split": [], "as_draft": False}


with Live(by={"structure": _llm5}):
    _st5 = ST.structurer()(DID5, F5, _fr50["labels"], hints=[_H5, "시트 이름은 무시해"])
_hl5 = [h["line"] for h in _st5["answer"]["hint_status"]]
show("B218 ⓓ 힌트 — 사람 말 「3행이 주제 · 위 두 줄은 양식」 → 처리 줄 반영 R3 머리 · R1~R2 무시 · 이유 빈 「못 함」은 한 번 다시 묻고 「이유 없음」 · "
     "답 없음 → 직접: R3 머리",
     "반영: R3 머리 · R1~R2 무시" in _hl5[0] and "못 함: 이유 없음" in _hl5[1] and len(_n5) == 2 and _n5[1]
     and LA._direct(_H5, "규칙") == "R3 머리 · R1~R2 무시", " / ".join(_hl5) + f" · 물음 {len(_n5)}")
_cmd5 = ["R1~R2 무시", "R3 머리", "r 9 주제", "R7~R12 나눔", "c"]
_it = iter(_cmd5)
_screen.ask = lambda prompt: next(_it)
_buf = io.StringIO()
struct_map.invalidate(DID5)
_r54 = _parse5()
CALLS.clear()
with Live(by={"structure": _llm5}), contextlib.redirect_stdout(_buf):
    _r55, _go = SS.gate(_r54, DID5, lambda: _parse5(structure_confirmed=ST.confirmed_of(DID5)), layers=["process"])
_screen.ask = _ask0
_o5 = _buf.getvalue().splitlines()
_fx5 = ST.fixes_of(DID5)[F5]
struct_map.invalidate(DID5)
_r56 = _parse5(structure_confirmed=ST.confirmed_of(DID5))
show("B218 ⓔ 명령 — R1~R2 무시 · R3 머리 · r 9 주제(= 역할 주제) · R7~R12 나눔 적용 · 역할만 바뀐 안내 줄 · 기록에 동사째 · LLM 0 · 재구축 재생 같음",
     _go and all(any(ln.strip().startswith(c + " — 적용") for ln in _o5) for c in _cmd5[:4])
     and any("역할만 바뀜" in ln and "R9 머리" in ln and "R11 부모 R9" in ln for ln in _o5)
     and _fx5[3]["what"] == ["머리"] and _fx5[1]["what"] == ["무시"] and _fx5[7]["what"] == ["나눔"]
     and any("!R7" in c["source_locator"] for c in split_report.chunks_of(_r55.envelope, F5))
     and not [b for p_, b in CALLS if p_ == "structure"] and _by(_r56, F5) == _by(_r55, F5) and _R5[0] not in _texts(_r55),
     " / ".join(ln.strip() for ln in _o5 if " — 적용" in ln or "역할만" in ln) + f" · 호출 {len(CALLS)}")
_cr = json.loads(ST.confirmed_path().read_text(encoding="utf-8"))
_cr[DID5][F5]["prompt_version"] = "l-2.3"                   # B217 판에서 확정한 기록(지시문 판만 옛것)
ST.confirmed_path().write_text(json.dumps(_cr, ensure_ascii=False), encoding="utf-8")
struct_map.invalidate(DID5)
CALLS.clear()
with Live(by={"structure": _llm5}):
    _r57 = _parse5(structure_confirmed=ST.confirmed_of(DID5))
_hd57 = split_report.sheet_block(F5, _r57.report["structure"]["프레임"][F5], split_report.chunks_of(_r57.envelope, F5))[0]
show("B218 ⓖ 확정 재생 — 옛 지시문 판에서 확정한 시트가 이 판에서 그대로(청크 · 경로 바이트 같음 · 구조 LLM 0 · 머리 줄에 「옛 판」)",
     split_report.chunks_of(_r57.envelope, F5) == split_report.chunks_of(_r56.envelope, F5)
     and not [b for p_, b in CALLS if p_ == "structure"] and "옛 판 l-2.3" in _hd57, _hd57)
ST.confirmed_path().unlink(missing_ok=True)
ST.fixes_path().unlink(missing_ok=True)


def _tree(seed):
    """무작위 나무(시드 고정) — 줄 1~40 · 제목(부모 = 앞 제목 · 없음 · 틀 행) · 판단 필요 · 초안 · 청크 시작 · 고친 줄 섞음."""
    import random
    rd = random.Random(seed)
    n = rd.randint(1, 40)
    rows = list(range(1, n + 1))
    heads, hs = [], []
    for r in rows:
        if rd.random() < 0.55:
            par = rd.choice(hs + [None, None, split_report.FRAME_ROW]) if hs else rd.choice([None, split_report.FRAME_ROW])
            heads.append({"row": r, "parent": par, "role": "제목"})
            hs.append(r)
    pick = lambda q: [r for r in rows if rd.random() < q]                     # noqa: E731
    fr = {"labels": [{"row": r, "text": f"{r}) 줄" if rd.random() < 0.5 else "본문 줄"} for r in rows], "headings": heads,
          "needs": [{"row": r, "kind": "판단 필요"} for r in pick(0.15)], "changed": pick(0.1)}
    if rd.random() < 0.5:
        fr["toc0"] = [{"row": r} for r in pick(0.4)]
    return fr, frozenset(pick(0.1))


_bad = []
for _sd in range(3000):
    _fr, _st = _tree(_sd)
    try:
        split_report._items("시트", _fr, _st)
        split_report.toc_lines("시트", _fr)
    except Exception as e:                                    # noqa: BLE001
        _bad.append(f"{_sd}:{type(e).__name__} {e}")
show("B200 ⓪-3 무작위 나무 3000(시드 0~2999 · 제목 · 판단 필요 · 초안 · 청크 시작 · 고친 줄 섞음) — _items · toc_lines 예외 0",
     not _bad, f"실패 {len(_bad)} — " + " · ".join(_bad[:5]))

done()
