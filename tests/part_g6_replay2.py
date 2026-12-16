# -*- coding: utf-8 -*-
"""G6 — **재생 때 원문과 함께 본 적 없는 불확실은 묶음 판정에 한 번** — 다시 본 기록이 없는 옛 대장의 불확실 행만 원문과 함께 다시
(묶음 판정 — B257 ①) · 기록이 남으면 다음은 LLM 0 (B127 ①② · 묶음 판정으로 고침 B257).

대표 사례 하나(창작 표본 — 수치는 근거가 아니다 [정정] 50) · 가짜 게이트웨이(실호출 갈래). 「옛 대장」은 첫 인입(모두 애매)의 대장
행을 옛 경로(`overlap+judge` · 다시 본 기록 없음)로 고쳐 만든다:
  ⓐ 다시 본 기록 없는 불확실 → 재생에서 묶음 판정 한 번(원문과 함께) → 같은 무리면 처음 것이 만든 노드에 붙는다(새 노드 0 · 큐 0) ·
     기록이 남는다 · 다시 본 수 = 묶음에 오른 언급 수
  ⓑ 기록이 있는 불확실 → 재생 LLM 0 · 불확실 그대로
  ⓒ 같은 상태로 한 번 더 재구축 → 판정 LLM 0
"""
from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g65_common import *          # noqa: F401,F403 — 바닥은 하나다
from g65_common import _P, done   # noqa: F401

from fake_gateway import CALLS, Live                     # noqa: E402
from g6_common import _register, _unregister             # noqa: E402
import run as RUN                                        # noqa: E402
from core.build import ledger as LG, replay as RP        # noqa: E402
from core.state import store                             # noqa: E402

DID = "B127J"
_TEXT = {"S1": "노칭 정밀도는 금형 클리어런스로 정한다.", "S2": "앞서 말한 노칭 정밀도, 줄여서 정밀도는 매일 잰다.",
         "S3": "피치는 2mm로 둔다."}
_ENTS = {_TEXT["S1"]: "노칭 정밀도", _TEXT["S2"]: "정밀도", _TEXT["S3"]: "피치"}
ENV = {"source_path": "(합성) B127J.pptx", "revision": "R1", "parsed_at": "2026-10-20T00:00:00", "parser_version": "m",
       "adapter_version": "m", "context": {}, "payload_kind": "prose", "doc_type": "b127_live", "doc_id": DID,
       "chunks": [{"source_locator": k, "doc_type": "b127_live", "process_group": "조립", "process_ref": "노칭",
                   "electrode_type": "both", "text": t, "section": f"슬라이드 {i}", "meta": {}}
                  for i, (k, t) in enumerate(_TEXT.items(), 1)]}


def _quiet():
    return contextlib.redirect_stdout(io.StringIO())


def _extract(body):
    text = body["chunk"].split("\n", 1)[-1] if body["chunk"].startswith("[") else body["chunk"]
    return {"entities": [{"surface": _ENTS[text], "category": "Property", "parent": None, "belongs_to": None,
                          "value": None}], "relations": [], "about": []}


def _jb(body):
    """가짜 묶음 판정(창작): 원문과 함께면(재생의 다시) 한 표기가 다른 표기를 품을 때 같은 무리의 새것 · 나머지 · 첫 인입은 애매."""
    ms = body["mentions"]
    grp = {m["no"]: min((o["no"] for o in ms if o["surface"] in m["surface"] or m["surface"] in o["surface"]), default=m["no"]) for m in ms}
    pair = {m["no"]: STAGE["다시"] and sum(1 for g in grp.values() if g == grp[m["no"]]) > 1 for m in ms}
    return {"mentions": [{"no": m["no"], "판단": "새것" if pair[m["no"]] else "애매", "후보": None, "무리": grp[m["no"]] if pair[m["no"]] else None,
                          "확신": 0.9, "까닭": "가짜"} for m in ms]}


STAGE = {"다시": False}
_BY = {"extract": _extract, "judge_batch": _jb, "outline": lambda b: {"headings": []}, "reinforce": lambda b: {"pick": None}}


def _run():
    """기본 fresh(재구축의 바닥 — 판정 대장 · 추출이 남는다) → 다시 인입(재생) · 돌려주는 것은 판정 호출 본문들."""
    with _quiet():
        init.init(fresh_=True)                            # 시험 대상: 기본 fresh — 재구축의 바닥(판정 대장 · 추출이 남는다)
        RUN.cmd_bootstrap([])
    RP.reset()
    CALLS.clear()
    with Live(by=_BY), _quiet():
        run_document(dict(ENV))
    return [b for p, b in CALLS if p == "judge_batch"]


def _row(surface):
    return next((r for r in (LG.read(DID) or {}).get("rows") or []
                 if r.get("role") == "entity" and r.get("surface") == surface), {})


with _quiet():
    init.init(fresh_=True, all_=True)
    RUN.cmd_bootstrap([])
_register("process", "b127_live")
with Live(by=_BY), _quiet():
    run_document(dict(ENV))
_old = LG.read(DID)                                       # 옛 대장 — 옛 판정 경로 · 다시 본 기록 없음(B257 전)
for _x in _old["rows"]:
    _x.update(path="overlap+judge" if _x.get("path") == "batch+judge" else _x.get("path"), judge2=None)
store.write(LG.name_of(DID), _old)
_before = (_row("정밀도").get("verdict"), _row("정밀도").get("judge2"), _row("피치").get("verdict"))
STAGE["다시"] = True

print("\n■ ⓐ 재생의 불확실 — 다시 본 기록이 없으면 묶음 판정에 한 번")
_j1 = _run()
_r = _row("정밀도")
_q = [q for q in q_of("uncertain_match", DID) if (q.get("payload") or {}).get("surface") == "정밀도"]
show("ⓐ 다시 본 기록 없는 불확실 → 재생에서 묶음 판정 한 번(원문과 함께) → 같은 무리면 처음 것이 만든 노드(새 노드 · 큐 0) · 기록이 "
     "남는다 · 다시 본 수 = 묶음에 오른 언급 수",
     _before == ("uncertain", None, "uncertain") and _r.get("verdict") == "match" and _r.get("target") == "노칭::노칭 정밀도"
     and (_r.get("judge2") or {}).get("replay") and (_r.get("judge2") or {}).get("now") == "match"
     and node_by("process", "노칭::정밀도") is None and not _q and len(_j1) == 1
     and RP.DOC["2차"] == len(_j1[0]["mentions"]) == 3 and RP.DOC["2차 바뀜"] == 1 and all(m["text"] for m in _j1[0]["mentions"]),
     f"전 {_before} · 뒤 {_r.get('verdict')} → {_r.get('target')} · 2차 {_r.get('judge2')} · 호출 {len(_j1)} · 재생 {dict(RP.DOC)}")

print("\n■ ⓑ 다시 본 기록이 있는 불확실 · ⓒ 한 번 더 재구축")
_j2 = _run()
show("ⓑ 다시 본 기록이 있는 불확실(피치) → 재생 LLM 0 · 불확실 그대로 · 기록은 행에 남는다",
     _row("피치").get("verdict") == "uncertain" and (_row("피치").get("judge2") or {}).get("now") == "uncertain"
     and not _j2,
     f"피치 {_row('피치').get('verdict')} · 2차 {_row('피치').get('judge2')}")
show("ⓒ 같은 상태로 한 번 더 재구축 → 판정 LLM 0 · 같은 붙음",
     not _j2 and _row("정밀도").get("target") == "노칭::노칭 정밀도" and RP.DOC["2차"] == 0,
     f"판정 호출 {len(_j2)} · 재생 {dict(RP.DOC)}")
RP.OFF, RP.COUNT_ALL = None, False
_unregister("b127_live")

done()
