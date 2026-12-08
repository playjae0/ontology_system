# -*- coding: utf-8 -*-
"""칸 3.4 곁 — **골격 칸 검토의 재료**(B196 ③ · 결정 A′ — 쓰기 0) — 좌표 단계(판정 전)와 인입 뒤 한 화면(`ops review`)이 같은 줄을 센다.

| 무엇 | 자리 |
|---|---|
| 머리 줄의 수 일곱 — 공정 표기 · 골격에 있음(LLM 같다) · 문에 걸림 · 쌍 어긋남 · ref 빈 행 · 판단 못 받음 | `review` |
| 문에 걸린 표기(표기 + 들어온 자리 · 행 수 · 판단 · 후보 둘) | `review` · `held_from_queue`(문서를 넘어) |
| 쌍 어긋남(상위 · ref · ref의 실제 위 · 행 수 · 후보 둘) | `review` · `pairs_from_queue` |
| 첫 판단의 후보(가까운 것만 — 문에 걸린 뒤의 순위는 LLM · `core/state/gate_judge`) | `candidates` |

계획은 구축 앞 패스와 같은 함수다(`provisional.plan` · `coord_scan.gate`) — 화면의 수 = 그 문서 구축의 보류 수. 코드에 층 어휘 0.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from core.state import store
from core.state.status import is_live, is_skeleton

#: 후보 수(판단 후보 + 채움)
TOP = 2


def _coord():
    from core.state.bootstrap import COORD_CATEGORY
    return COORD_CATEGORY


class _Sk:
    """좌표 층 골격의 조회 재료 — 부모 표 · 자식 · 경로(쓰기 0)."""

    def __init__(self, g=None):
        from core.build.provisional import _parents
        from core.state.bootstrap import coord_layer, load_config, open_graph
        self.g = g or open_graph(coord_layer())
        child = ((load_config(self.g.layer).get("skeleton") or {}).get("relations") or {}).get("child")
        self.pm = _parents(self.g, child)
        self.sk = {nid: n for nid, n in self.g.nodes.items()
                   if is_live(n) and n.get("category") == _coord() and is_skeleton(n)}
        self.concepts = set(self.sk)              # 후보는 골격 노드(극성은 골격을 가르지 않는다 — B198)
        self.by_name = {n["canonical"]: nid for nid, n in self.sk.items()}

    def kids(self, up):
        return [nid for nid in self.concepts if self.pm.get(nid) == up]

    def path(self, nid):
        out, cur = [], nid
        while cur and cur not in out and len(out) < 32:
            out.append(cur)
            cur = self.pm.get(cur)
        return " › ".join((self.g.get(x) or {}).get("canonical", "?") for x in reversed(out))

    def card(self, nid):
        return {"name": self.g.get(nid)["canonical"], "path": self.path(nid)}

    def under(self, up):
        """그 노드의 아래(자신 제외) — 골격 노드 id 전부."""
        out, todo = [], [up]
        while todo:
            cur = todo.pop()
            for k in self.kids(cur):
                if k not in out:
                    out.append(k)
                    todo.append(k)
        return out


def candidates(sk, surface, parent, near):
    """**첫 판단의 후보**(판단이 낸 가까운 것만 — 큰 형제로 채우기는 걷었다 · B202 ①) — 문에 걸린 뒤의 후보 순위는 LLM이 골격 목록을
    보고 낸다(`core/state/gate_judge`)."""
    return [sk.card(sk.by_name[c]) for c in near or [] if c in sk.by_name][:TOP]


def pair_candidates(sk, up_surface, ref_surface):
    """쌍 정정의 후보 둘 — 그 상위(골격 노드 하나로 풀릴 때) 아래 골격 노드를 이름 가까운 순으로."""
    from core.dictionary import Dictionary
    from parser.namefold import key
    ups = [n for n in Dictionary.open().lookup(up_surface or "") if n in sk.sk]
    if len(ups) != 1:
        return []
    k = key(ref_surface or "")
    pool = sk.under(ups[0])
    pool.sort(key=lambda n: (-SequenceMatcher(None, k, key(sk.g.get(n)["canonical"].rsplit("::", 1)[-1])).ratio(),
                             sk.g.get(n)["canonical"]))
    return [sk.card(n) for n in pool[:TOP]]


def review(env, outline=None):
    """**좌표 단계의 골격 칸**(B196 ③ — 판정 전 · 쓰기 0) — `{counts, held, pairs, llm_same, lowres}`. 계획 · 쌍 대조는 구축 앞 패스와
    같은 함수(`provisional.plan` · `coord_scan.gate`) — 미리보기 빌더 위에서."""
    from core.build import coord_scan, provisional
    from core.build.build_coord import coord_unjudged
    from parser.namefold import key
    from parser.normalizer import coord_refs, coord_source, coord_up
    b = builder(env.get("doc_id"))
    b.doc_coord = env.get("doc_coord")
    plan = provisional.plan(b, env, outline)
    pair_rows = coord_scan.gate(env, b)
    sk = _Sk(b.for_category(_coord()).g)
    table = env.get("payload_kind") == "table"
    surf, found, unj, llm = set(), set(), set(), {}
    low = dict(coord_up(env.get("records"))) if table else {}
    up_at = {g: [p.get("source_locator") for p in env.get("records") or [] if coord_source(p) == "상위 칸" and p.get("process_group") == g]
             for g in low}                         # 상위로 붙는 행의 위치(md — B237 ⑥)
    for p in (env.get("records") if table else env.get("chunks")) or []:
        refs = coord_refs(p.get("process_ref"))
        m = p.get("meta") or {}
        for s in refs:
            surf.add(key(s))
            if coord_unjudged(p, s):
                unj.add(key(s))
            elif provisional.look(b, s):
                found.add(key(s))
            if m.get("coord_tag_source") == "live" and m.get("coord_tag_from"):
                x = llm.setdefault((m["coord_tag_from"], s), 0)
                llm[(m["coord_tag_from"], s)] = x + 1
    held = [dict(e, candidates=candidates(sk, e["surface"], e.get("up_name"), e.get("near")))
            for e in plan if e.get("hold") == provisional.HOLD_HUMAN]
    pairs = {}
    for r in pair_rows:
        if r["answer"] == "ack":
            continue
        k = (r["kind"], r["pair"][0], r["pair"][1])
        x = pairs.setdefault(k, {"kind": r["kind"], "up": r["pair"][0], "ref": r["pair"][1], "surface": r["surface"],
                                 "rows": 0, "answer": r["answer"], "provs": [], "cells": [],
                                 "real_up": sk.path(sk.pm.get(sk.by_name.get(r["pair"][1]))) if sk.by_name.get(r["pair"][1]) else "—",
                                 "candidates": pair_candidates(sk, r["pair"][0], r["surface"])})
        x["rows"] += 1
        x["provs"].append(r["prov"])
        x["cells"].append(r.get("raw"))
    pairs = [p for p in pairs.values() if p["answer"] is None]
    counts = {"표기": len(surf), "골격": len(found), "LLM 같다": len({k[0] for k in llm}),
              "문": len(held), "문 행": sum(e["rows"] for e in held),
              "쌍": len(pairs), "쌍 행": sum(p["rows"] for p in pairs),
              "ref 빈 행": sum(low.values()), "판단 못 받음": len(unj)}
    return {"counts": counts, "held": held, "pairs": pairs, "plan": plan,
            "llm_same": [{"from": f, "to": t, "rows": n} for (f, t), n in sorted(llm.items())],
            "lowres": sorted(low.items()), "lowres_at": up_where(low, b), "lowres_locs": up_at,
            "doc_coord": env.get("doc_coord"), "doc_coord_src": env.get("doc_coord_src")}


def builder(doc_id=None):
    """좌표 층의 미리보기 빌더(쓰기 0 — 좌표 단계 · 판정 전 쌍 표 · 붙는 노드 조회가 같은 빌더)."""
    from core.build.build import Builder
    from core.state.bootstrap import coord_layer, load_config, open_graph
    lay = coord_layer()
    return Builder(open_graph(lay), load_config(lay), None, doc_id, lay)


def locs_text(provs):
    """쌍 줄의 자리 `n행 · R12 · R15 · R31 …`(B237 ④ — 행 위치는 출처 `문서#시트!행` · 시트 이름은 뗀다 — 전체는 md) · 없으면 「위치 — 큐에 없음」."""
    from parser.coord_pairs import LOCS
    locs = [p.split("#", 1)[1].rsplit("!", 1)[-1] for p in provs or [] if p and "#" in p]
    return f"{len(provs or []):,}행 · " + (" · ".join(locs[:LOCS]) + (" …" if len(locs) > LOCS else "") if locs else "위치 — 큐에 없음")


def up_where(groups, b=None):
    """**상위 칸 글자마다 붙는 노드**(B237 ③ — 쓰기 0) `{상위: 경로(단) | 보류(까닭)}` — 구축 해소와 같은 조회 `provisional.look`."""
    from core.build import provisional
    b = b or builder()
    g, out = b.for_category(_coord()).g, {}
    for up in groups:
        ids = provisional.look(b, up)
        n = g.get(ids[0]) if len(ids) == 1 else None
        out[up] = n["canonical"] + (f"({n['tier']})" if n.get("tier") else "") if n else f"보류(표기 모호 {len(ids)}곳)" if ids else "보류(골격에 없음)"
    return out


def head_line(c):
    """`골격 칸 — 공정 표기 n종: 골격에 있음 a(LLM 같다 b) · 문에 걸림 c종(d행) · 쌍 어긋남 e쌍(f행) · ref 빈 행 g(상위로 붙음) · 판단 못 받음 h`."""
    return (f"골격 칸 — 공정 표기 {c['표기']:,}종: 골격에 있음 {c['골격']:,}(LLM 같다 {c['LLM 같다']:,}) · 문에 걸림 {c['문']:,}종"
            f"({c['문 행']:,}행) · 공정 짝 어긋남 {c['쌍']:,}짝({c['쌍 행']:,}행) · ref 빈 행 {c['ref 빈 행']:,}(상위로 붙음) · "
            f"판단 못 받음 {c['판단 못 받음']:,}")


# ---------------------------------------------------------------- 인입 뒤 — 큐에서 (문서를 넘어)
def held_from_queue():
    """**문에 걸린 표기**(문서를 넘어 — 같은 표기 · 같은 부모는 한 줄 · 행 수는 합) — 사람 답이 아직 없는 열린 보류만."""
    from core.state import provisional_hand as PH
    from parser.namefold import key
    book, sk, out = PH.decisions(), _Sk(), {}
    for x in store.read(store.QUEUE, []):
        pl = x.get("payload") or {}
        gi = pl.get("gate")
        if x.get("kind") != "orphan_anchor" or x.get("resolution") or gi is None or pl.get("category") != _coord():
            continue
        if PH.decided(book, pl.get("surface"), gi.get("parent")):
            continue
        k = (key(pl.get("surface") or ""), gi.get("parent"))
        r = out.setdefault(k, {"kind": "gate", "surface": pl["surface"], "up_name": gi.get("parent"), "rows": 0, "docs": [],
                               "answer": gi.get("answer"), "near": gi.get("near") or [], "also": pl.get("also")})
        r["rows"] += sum(1 for it in pl.get("items") or [pl] if not it.get("follow")) or 1   # 딸린 값(B197 ①)은 행에 들지 않는다
        if x.get("doc_id") not in r["docs"]:
            r["docs"].append(x.get("doc_id"))
    rows = sorted(out.values(), key=lambda r: (-r["rows"], r["surface"]))
    for r in rows:
        r["candidates"] = candidates(sk, r["surface"], r["up_name"], r["near"])
    return rows


def pairs_from_queue():
    """**쌍 어긋남**(문서를 넘어 — 쌍 하나는 한 줄) — 사람 답(확인 · 정정 · drop)이 없는 열린 보류만."""
    from core.state import coord_acks
    book, sk, out = coord_acks.answers(), _Sk(), {}
    for x in store.read(store.QUEUE, []):
        pl = x.get("payload") or {}
        pr = pl.get("pair")
        if x.get("kind") != "orphan_anchor" or x.get("resolution") or pr is None:
            continue
        if coord_acks.key(pr["kind"], (pr["up"], pr["ref"])) in book:
            continue
        r = out.setdefault((pr["kind"], pr["up"], pr["ref"]), {
            "kind": pr["kind"], "up": pr["up"], "ref": pr["ref"], "surface": pl.get("surface"), "rows": 0, "docs": [],
            "provs": [], "cells": [], "real_up": sk.path(sk.pm.get(sk.by_name.get(pr["ref"]))) if sk.by_name.get(pr["ref"]) else "—",
            "candidates": pair_candidates(sk, pr["up"], pl.get("surface"))})
        provs = [it.get("provenance") for it in pl.get("items") or [pl]]     # 위치는 큐 항목의 출처(앞 N개 — 넘는 행은 위치 없음 · 원문 칸 글자는 큐에 없다)
        r["provs"] += provs + [None] * (int(pl.get("rows") or 1) - len(provs))
        r["rows"] = len(r["provs"])
        if x.get("doc_id") not in r["docs"]:
            r["docs"].append(x.get("doc_id"))
    return sorted(out.values(), key=lambda r: (-r["rows"], r["up"], r["ref"]))
