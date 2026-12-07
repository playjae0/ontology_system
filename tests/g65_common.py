# -*- coding: utf-8 -*-
"""G6.5 공용 재료 — 계약 미배선 수리 스위트 넷이 **같은 바닥**에서 돈다 (B78 2c).\n\n    from g65_common import *\n    ...\n    done()\n"""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.llm import gateway as _iso                              # noqa: E402
_iso.isolate()   # 시험은 셸 환경과 무관하게 격리 환경에서 돈다 (B111 ① · doctor와 같은 함수 · core의 다른 모듈보다 먼저)

from core.build import gate
from core.state import init, ops, store
from core import paths as _P               # 상태 자리는 한 모듈이 안다 (B78 1a)
from core.dictionary import Dictionary                            # noqa: E402
from core.state.bootstrap import bootstrap, load_config, open_graph  # noqa: E402
from core.build.build import Builder                               # noqa: E402
from core.build.extract import EXTRACT_DIR, checkpoint_path        # noqa: E402
from core.state.ids import norm                                    # noqa: E402
from core.matcher import MATCH, resolve                      # noqa: E402
from core.build.entry import finalize, run_document  # noqa: E402
from core.build.prose import build_prose

allok = True
DOCS = ["CP01", "PFMEA01", "PPT01", "PPT02", "PPT03", "QPPT01"]


def show(label, ok, detail=""):
    global allok
    allok &= bool(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  — {detail}" if detail else ""))
    return bool(ok)


def load(name):
    return json.loads((ROOT / "tests" / "fixtures" / "parsed" / f"{name}.json").read_text(encoding="utf-8"))


def fresh():
    init.init(fresh_=True, all_=True)          # 클린의 정의는 진입점이 갖는다 (문서 7 §7.6-4)
    for lay in ("process", "quality"):
        bootstrap(lay, echo=False)
    for d in DOCS:
        run_document(load(d))
    finalize()


def q_of(kind, doc=None):
    return [x for x in store.read(store.QUEUE, [])
            if x["kind"] == kind and (doc is None or x["doc_id"] == doc)]


def chunks_of(doc):
    ch = store.read(store.CHUNKS, {"chunks": {}})["chunks"]
    return {cid: c for cid, c in ch.items() if c["doc_id"] == doc}


def node_by(layer, canonical):
    g = open_graph(layer)
    return next((n for n in g.nodes.values()
                 if n["canonical"] == canonical and ops.is_live(n)), None)


PROSE = {"source_path": "(합성)", "revision": "R1", "parsed_at": "2026-01-05T00:00:00",
         "parser_version": "m", "adapter_version": "m", "context": {},
         "payload_kind": "prose", "doc_type": "ppt_quality"}
TABLE = {"source_path": "(합성)", "revision": "R1", "parsed_at": "2026-01-05T00:00:00",
         "parser_version": "m", "adapter_version": "m", "context": {"model": "M1"},
         "payload_kind": "table", "doc_type": "cp"}
C1 = {"source_locator": "XQ01-C001", "process_group": "조립", "process_ref": "노칭",
      "electrode_type": "both", "text": "안전 수칙을 준수한다.", "section": "본문", "meta": {}}
CPREC = {"source_locator": "XA-R1", "process_group": "조립", "process_ref": "노칭",
         "electrode_type": "both", "설비": "노칭 프레스", "관리항목": "노칭 정밀도"}



def done():
    """결과 줄과 종료 코드 — 스위트마다 같은 꼴이다."""
    print("\n" + "=" * 62)
    print("전체 결과:", "PASS — G6.5 완료판정 충족" if allok else "FAIL")
    sys.exit(0 if allok else 1)


def hold_coords(on=True):
    """**골격 밖 좌표를 보류로**(B182) — 사람 없는 실행은 골격 밖 공정 표기를 세우지 않는다(B196 ① 문 — 기본이 보류) · 시험 몫의
    손잡이 파일을 걷는다(B197 ⑥ — 옛 손잡이 `provisional_min_mentions`는 걷혔다 · 부르는 자리는 그대로 둔다 — `on`은 읽지 않는다)."""
    from core.state import knobs as _KN
    _P.knobs().unlink(missing_ok=True)
    _KN.apply()


def say_new(*pairs, actor="시험"):
    """**사람이 「새로」**(B196 ① — 문) — `(표기, 부모 이름)`마다 세움 기록 · 그 표기는 문을 지나 잠정 골격 노드로 선다(B182 기계를
    재는 시험 몫 — 사람 없는 실행은 세우지 않는다)."""
    from core.state import provisional_hand as _PH
    for s, up in pairs:
        _PH.seed(actor, s, up)


def say_new_env(env, actor="시험"):
    """그 봉투에서 문에 걸릴 표기 전부에 「새로」(계획 `provisional.preview` — 쓰기 0) · 돌려주는 것은 `(표기, 부모)` 목록."""
    from core.build import provisional as _PV
    got = [(e["surface"], e.get("up_name")) for e in _PV.preview(env) if e.get("hold") == _PV.HOLD_HUMAN]
    say_new(*got, actor=actor)
    return got


# ── 테스트 전용 층 덧칠 (B90 · B91 — 두 스위트가 같은 바닥에서 돈다) ─────────────
OV = json.loads((ROOT / "tests/fixtures/layers_b90/overlay.json").read_text(encoding="utf-8"))


def _rw(path, fn):
    c = json.loads(Path(path).read_text(encoding="utf-8"))
    fn(c)
    Path(path).write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def component_floor(quality_uses=("Component",)):
    """**Component 바닥**(B102 시험들 — B174 새 모양): 덧칠(Component) + 소속 엣지의 위아래 쌍(Component → Unit · Process — 공통
    config 한 곳 · 위가 Unit이라 Component 이름은 그 아래) + 품질층이 Component를 쓴다(`uses`) — 상태 루트에만 · 골격까지."""
    overlay(component=True)
    _rw(_P.common(), lambda c: c["categories"]["Component"].pop("no_path", None))   # 옛 nest = 경로 씀(B174 — 같은 뜻)
    # 옛 바닥은 nest = [Component]뿐이었다 — 위가 일반 노드(Unit)인 다른 쌍은 걷는다(관리항목은 공정 스코프 · 같은 뜻)
    _rw(_P.common(), lambda c: c.__setitem__("parent_pairs", [p for p in c.get("parent_pairs") or []
                                                       if not (p["upper"] == "Unit" and p["lower"] != "Component")]))
    _rw(_P.common(), lambda c: c.setdefault("parent_pairs", []).extend(
        {"lower": "Component", "upper": u, "rel": "part_of", "src": "lower", "정의문": f"Component가 {u}에 속한다"}
        for u in ("Unit", "Process")))
    _rw(_P.layers("quality", "config.json"), lambda c: c.setdefault("uses", []).extend(
        x for x in quality_uses if x not in c.get("uses", [])))
    for lay in ("process", "quality"):
        bootstrap(lay, echo=False)


def overlay(*, component=False, also=False):
    """클린 → 상태 루트의 층 config·카탈로그에 덧칠 → 골격. 레포 seed는 건드리지 않는다."""
    init.init(fresh_=True, all_=True)
    lays = ("quality", "process") if component else ("quality",)
    homes = {k: v["home"] for k, v in OV["common"]["categories"].items()}
    for lay in lays:
        def _f(c, lay=lay):
            # 집이 그 층인 카테고리만 정의문 · 다른 층 카테고리는 `uses`(B174 ② — 렌즈로 겹쳐 선언하지 않는다)
            c["categories"].update({k: v for k, v in OV[lay]["categories"].items() if homes.get(k, lay) == lay})
            c.setdefault("uses", []).extend(k for k in OV[lay]["categories"] if homes.get(k, lay) != lay
                                            and k not in c.get("uses", []))
            c["relation_patterns"] += OV[lay]["relation_patterns"]
            c.setdefault("query_traverse", {}).update(OV[lay].get("query_traverse") or {})
        _rw(_P.layers(lay, "config.json"), _f)
    if component:
        _rw(_P.layers("process", "skeleton.json"),
            lambda c: [c["ALIASES"].setdefault(k, []).extend(v)
                       for k, v in OV["process"]["aliases"].items()])

    def _c(c):
        c["categories"].update({k: v for k, v in OV["common"]["categories"].items()
                                if component or k != "Component"})
        if component:                             # 옛 판 이름 규칙 목록 밖이던 덧칠 카테고리 = 경로 안 씀(B174 — 같은 뜻)
            c["categories"]["Component"] = {**c["categories"]["Component"], "no_path": "시험 덧칠 — 옛 판 이름 규칙 밖"}
        if also:
            for k, v in OV["also"].items():
                c["categories"][k]["also"] = v
    _rw(_P.common(), _c)
    for lay in ("process", "quality"):
        bootstrap(lay, echo=False)



def tree_answer(rows, tree):
    """창작 나무 `[{text, depth, role, name?}]`(시험 표본의 글 — 행은 `rows`의 차례 1부터) → 산문 구조 답(B236 — 새 길이 유일: 행은 글을
    차례로 찾아 · 부모는 앞의 얕은 단 · 역할 「주제」는 「설명」 · 잎 제목에서 청크가 시작한다)."""
    found, last, heads = {}, 0, []
    for i, x in enumerate(tree):
        r = next(n for n, t in enumerate(rows, 1) if n > last and t is not None and str(t).strip() == x["text"].strip())
        last = found[i] = r
        par = next((found[j] for j in range(i - 1, -1, -1) if tree[j]["depth"] < x["depth"]), None)
        leaf = i + 1 == len(tree) or tree[i + 1]["depth"] <= x["depth"]
        heads.append({"row": r, "parent": par, "role": "설명" if x.get("role") in (None, "주제") else x["role"],
                      "name": x.get("name") if x.get("role") == "대상" else None, "cut": leaf, "why": "시험"})
    return {"head": None, "ignore": [], "headings": heads, "hint_status": [], "unsure": []}


def tree_hint(did, sheet, rows, tree):
    """`tree_answer`를 mock 힌트 `<did>@sheet_tree.json`의 그 시트로(다른 시트는 그대로)."""
    from core.state import fixtures as _fx
    p = _fx.EXTRACT_HINTS / f"{did}@sheet_tree.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    d[sheet] = tree_answer(rows, tree)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return p


def label_hint(did, path, sheets=None):
    """원본의 줄 이름표로 산문 구조 mock 답을 짓는다 — 번호 꼴이 선 줄은 맨 위 제목(역할 설명 · 그 줄에서 청크 시작) · 엑셀은 `sheets`의
    시트(없으면 전부) · Word는 본문 하나(B236 — 판정 없는 표본이 구조 블록을 갖게)."""
    from core.state import fixtures as _fx
    from parser.reader import read
    from parser.struct_rule import labels
    raw = read(str(path))
    if str(path).lower().endswith(".docx"):
        from parser.adapters import basic_docx as BD
        lines = BD._lines(raw)
        frames = {BD.FRAME: labels(BD.FRAME, lines, BD._rows(raw, lines), BD._marks(raw), False, BD._mats(raw))}
    else:
        from parser.adapters import basic_prose_xlsx as BX
        frames = {p["name"]: p["labs"] for p in (BX._prep(sh) for sh in raw.get("sheets") or []) if p
                  and (sheets is None or p["name"] in sheets)}
    ans = {f: {"head": None, "ignore": [], "hint_status": [], "unsure": [],
               "headings": [{"row": x["row"], "parent": None, "role": "설명", "name": None, "cut": True, "why": "시험"}
                            for x in labs if x.get("row") and x.get("sig")]} for f, labs in frames.items()}
    p = _fx.EXTRACT_HINTS / f"{did}@sheet_tree.json"
    p.write_text(json.dumps(ans, ensure_ascii=False), encoding="utf-8")
    return p
