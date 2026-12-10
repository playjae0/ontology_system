# -*- coding: utf-8 -*-
"""칸 2.8 — **좌표 학습 기록의 사람 손** — 목록 · 승격 · 거부 (B101 ②③).

좌표 태깅(⑨)이 목록 밖 표기를 골격 노드로 채택하면 파서가 그 대응을 학습 기록(③진실 표기 대장
`data/surface_book.json`의 좌표 학습 갈래 — 지위 기계 판단 · B179 ②)에 남기고 **다음부터 바로 쓴다**(LLM 0). 사람 보증은 아니다 —
여기서 사람이 보고 **승격**(골격 `ALIASES`로 — 다음 줄 `bootstrap`)하거나 **거부**(기록을 지운다 —
다음엔 다시 묻는다)한다. 「목록에 없음」(null) 답은 인입에서 잠정 골격 노드의 재료다(B182 — 새 공정 후보 = 잠정 골격 노드 목록 ·
`show learned` · 골격 파일을 넓힐지는 사람이 정한다 — 문서 3 §3.6 원칙 9). null 답은 그때의 닫힌 목록 판과 함께 기억되어 같은 판이면
다시 묻지 않는다(B107 ②) — 거부가 그 기억 하나를 지운다.

코드에 층 어휘 0 — 좌표 층은 `bootstrap.coord_layer()`가 답한다.
"""
from __future__ import annotations

from core import paths
from core.state import surface_book


class LearnRefused(Exception):
    """승격·거부 거부 — 문면에 다음 줄이 있다."""


def book():
    return surface_book.learned()


def rows():
    """학습 기록 — `[(표기, 기록)]` (적중 많은 순 · 표기 순)."""
    b = book()["채택"]
    return sorted(b.items(), key=lambda kv: (-int(kv[1].get("hits") or 0), kv[0]))


def promote(surface, actor):
    """**승격** — 학습 기록을 골격 `ALIASES`로 옮긴다(사람 보증) · 기록은 지운다 · 다음 줄 `bootstrap`."""
    if not actor:
        raise LearnRefused("행위자 미지정 — 승격은 로그에 행위자를 남긴다")
    b = book()
    rec = b["채택"].get(surface)
    if not rec:
        raise LearnRefused(f"학습 기록에 '{surface}'가 없다 — python run.py show learned")
    if rec.get("범위"):                                                # 범위 기억은 한 노드의 별칭이 아니다(B245 ①)
        from parser.coord_rows import short_name
        from parser.tagger import coord_list
        nodes = coord_list(rec.get("layer"))
        names = {short_name(n) for n in nodes if n["canonical"] in rec["범위"].values()}
        raise LearnRefused(f"'{surface}'는 범위 기억이다({rec['범위']}) — 같은 짧은 이름 노드 "
                           f"{[n['canonical'] for n in nodes if short_name(n) in names]} — 골격 파일 ALIASES에 그 표기를 모두에"
                           "(골격 팩 §6 ③) → python run.py bootstrap")
    from core.state import provisional_hand
    lay, p = provisional_hand.add_alias(rec["canonical"], surface, err=LearnRefused)   # `ALIASES`에 쓰는 자리 하나(B184 ②)
    b["채택"].pop(surface)
    surface_book.write_learned(b)
    from core.state.ops import log_op
    log_op("learn:promote", actor, [rec.get("id") or rec["canonical"]], "",
           {"surface": surface, "canonical": rec["canonical"], "skeleton": paths.show(p)})
    return {"surface": surface, "canonical": rec["canonical"], "layer": lay, "file": p}


def reject(surface, actor):
    """**거부** — 학습 기록을 지운다(다음엔 다시 묻는다) · 로그에 남긴다.

    채택이 없고 **목록 밖 기억**(B107 ② — 같은 닫힌 목록 판의 null 답)이 있으면 그 **기억만** 지운다 — 새 공정
    후보(행 수 · 문서 · 처음 본 때)는 남고, 다음 인입이 그 표기 하나를 다시 묻는다. 돌려주는 `canonical`은 None."""
    if not actor:
        raise LearnRefused("행위자 미지정 — 거부는 로그에 행위자를 남긴다")
    b = book()
    rec = b["채택"].pop(surface, None)
    from core.state.ops import log_op
    if rec is None:
        miss = b["목록밖"].get(surface) or {}
        if not miss.get("list_version"):
            raise LearnRefused(f"학습 기록에 '{surface}'가 없다(채택 · 목록 밖 기억 둘 다) — python run.py show learned")
        miss.pop("list_version")
        surface_book.write_learned(b)
        log_op("learn:reject", actor, [surface], "", {"surface": surface, "canonical": None, "kind": "목록밖"})
        return {"surface": surface, "canonical": None}
    surface_book.write_learned(b)
    log_op("learn:reject", actor, [rec.get("id") or rec.get("canonical") or surface], "",
           {"surface": surface, "canonical": rec.get("canonical"), **({"범위": rec["범위"]} if rec.get("범위") else {})})
    return {"surface": surface, "canonical": rec.get("canonical") or " · ".join(f"{c}({r} 아래)" for r, c in rec["범위"].items())}


def sources_for(node):
    """`show node`의 좌표 학습 표기 — 이 골격 노드를 가리키는 학습 기록 `[(표기, 기록)]`."""
    return [(s, r) for s, r in book()["채택"].items()
            if node.get("canonical") in [r.get("canonical"), *(r.get("범위") or {}).values()]]
