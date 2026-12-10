# -*- coding: utf-8 -*-
"""칸 2.8 — **동의어 학습 화면** — 좌표 학습 목록 · 새 공정 후보 · 별칭 출처 (B101 ②③④) · 표기 대장 별칭 갈래 (B108 ①) — 둘 다
표기 대장 하나의 갈래이고 줄마다 **지위**(사람 보증 | 기계 판단 — B179 ②).

    python run.py show learned        표기 대장 수 + 좌표 학습(지위 · 표기 · 노드 · 문서 · 적중 · 시각) + 새 공정 후보
    python run.py show aliases [층] [--source <출처>] [--node <이름|id>]
                                      별칭 갈래 — 대상마다 seed 별칭과 대장 별칭(표기 · 지위 · 출처 · 문서 · 횟수 · 상태)

읽기 전용이다. 승격·거부는 `run.py ops learn-promote|learn-reject <층> <표기> --actor` · 별칭 거두기는
`run.py ops alias-reject <층> <대상> <표기> --actor`.
"""
from __future__ import annotations

from core.state import coord_learn, surface_book as SB


def alias_source(a):
    """별칭 하나의 **출처**(B101 ④ — 사람 · 골격 · LLM 매칭 · 문서) — 분류는 표기 대장과 같은 함수(`alias_book.source_of` — 마지막
    연산) · 연산 출처(사람 · 개명 · 이관 · 병합 · 분리)는 「사람(연산 · 대상)」 · 여기는 꼬리만."""
    from core.state import alias_book as AB
    src = AB.source_of(a)
    if src is None:
        return "골격"
    if src == "LLM 매칭":
        return f"LLM 매칭(확신 {a.get('confidence')} · {a.get('doc')})"
    op = next((p for p in reversed([str(x) for x in a.get("provenance") or []]) if p.startswith("op:")), None)
    return f"사람({op.split(':')[1]} · {op.split(':')[-1]})" if op else "문서 표기"


def node_alias_lines(n):
    """`show node`의 별칭 줄들 — 별칭마다 출처 + 이 노드를 가리키는 좌표 학습 표기."""
    out = [f"  별칭       {a['surface']}  ← {alias_source(a)}" for a in n.get("aliases") or []]
    for s, r in coord_learn.sources_for(n):
        out.append(f"  별칭       {s}  ← 좌표 학습({r.get('doc_id')} · 적중 {int(r.get('hits') or 0):,}"
                   f" · {r.get('at')})")
    return out or ["  별칭       (없음)"]


def provisional_line(g, n):
    """`show node`의 잠정 줄(B182 ③) — 판단 · 부모(미정) · 단 · 합칠 후보 · 잠정이 아니면 None."""
    from core.build import provisional
    a = provisional.about(g, n)
    if a is None:
        return None
    return (f"  잠정       잠정 골격 노드({'다르다' if a['answer'] == 'new' else '애매'} · 부모 {a['parent'] or '미정'} · "
            f"단 {a['tier'] or '미정'}" + (f" · 합칠 후보 {' · '.join(a['near'])}" if a["near"] else "")
            + ") — 골격 파일에는 없다(승격 · 합침은 사람)")


def _provisional_list():
    """**새 공정 후보 = 잠정 골격 노드 목록**(B182 ③ — 한 자리) — 노드 · 부모 · 단 · 판단 · 합칠 후보 · 처음 문서 · 보이기만."""
    from core.build import provisional
    from core.state.bootstrap import coord_layer
    lay = coord_layer()
    pv = provisional.listing(lay)
    print(f"\n■ 새 공정 후보 = 잠정 골격 노드 — {len(pv):,}노드 (골격에 없는 좌표 골격 칸 이름 · 그 행의 좌표로 바로 쓴다 · "
          f"골격 파일은 사람의 승격만)")
    if pv:
        print(f"  {'지위':<6} {'노드':<24} {'부모':<16} {'단':<7} {'판단':<5} {'합칠 후보':<16} 처음 문서")
    for e in pv:
        near = " · ".join(e.get("near") or []) or "—"
        print(f"  {SB.MACHINE:<6} {e['canonical']:<24} {e.get('parent') or '미정':<16} {e.get('tier') or '미정':<7} "
              f"{'다르다' if e.get('answer') == 'new' else '애매':<5} {near:<16} {e.get('doc') or '—'}")
    if pv:
        print(f"  ▶ 다음 줄 — 있는 공정의 다른 이름이면 그 노드의 ALIASES에 더한다(layers/{lay}/skeleton.json) → "
              "python run.py bootstrap(그 뒤로 골격이 답한다) · 새 공정이면 골격 노드로 · 승격 · 합침 명령은 다음 회차(A2)")


def cmd_learned(args):
    from core import paths
    from core.state import store
    c = SB.counts()
    print(f"■ 표기 대장 {c['합']:,}항목 — 사람 보증 {c[SB.HUMAN]:,} · 기계 판단 {c[SB.MACHINE]:,} · 좌표 학습 "
          f"{c['갈래'][SB.LEARN]:,} · 목록 밖 {c['갈래'][SB.MISS]:,} · 별칭 {c['갈래'][SB.ALIAS]:,}(show aliases) "
          f"({paths.show(store.path(store.SURFACE_BOOK))} — 기본 fresh가 남긴다)")
    rows = coord_learn.rows()
    print(f"\n■ 좌표 학습 — {len(rows):,}표기 (LLM이 채택 · 바로 쓴다 · 사람이 승격하면 골격 별칭)")
    if rows:
        print(f"  {'지위':<6} {'표기':<20} {'골격 노드':<24} {'문서':<14} {'적중':>5}  시각 · 범위")
    for s, r in rows:                                              # 범위 기억은 범위마다 한 줄(B245 ①) · 전역은 범위를 참고로
        for sc, c in (r.get("범위") or {None: r.get("canonical", "")}).items():
            print(f"  {SB.MACHINE:<6} {s:<20} {c:<24} {str(r.get('doc_id')):<14} {int(r.get('hits') or 0):>5,}  {r.get('at')} · "
                  + (f"범위 {sc} 아래만" if sc else f"전역(참고 범위 {r.get('scope') or '없음'})"))
    if rows:
        print("  ▶ 다음 줄 — 맞으면 승격(골격 ALIASES로): python run.py ops learn-promote <층> <표기> "
              "--actor <이름> → python run.py bootstrap")
        print("               틀리면 거부(다음엔 다시 묻는다): python run.py ops learn-reject <층> <표기> "
              "--actor <이름>")
    _provisional_list()
    return 0


# ---------------------------------------------------------------- 표기 대장 별칭 갈래 (B108 ①)
def _opt(args, flag):
    if flag not in args:
        return None
    i = args.index(flag)
    v = args[i + 1] if i + 1 < len(args) else None
    del args[i:i + 2]
    return v


def _entry_line(r, miss):
    """대장 항목 한 줄 — 표기 · 출처 · 문서(처음 → 마지막 · 수) · 횟수 · 상태 · 그래프에 없음 · 처음 채움."""
    docs = r.get("docs") or []
    d = (f"문서 {docs[0]}" + (f" → {docs[-1]}" if len(docs) > 1 else "") + f"({len(docs):,})") if docs else "문서 —"
    rej = r.get("rejected") or {}
    st = r["status"] + (f"({rej.get('actor')} · {rej.get('at')})" if rej else "")
    return (f"     대장  {r['surface']}  [{SB.standing(r['source'])}] ← {r['source']} · {d} · {int(r.get('count') or 0):,}회 · {st}"
            + (" · 그래프에 없음" if id(r) in miss else "") + (" · 처음 채움" if r.get("filled") else ""))


def cmd_aliases(args):
    """`show aliases [층] [--source <출처>] [--node <이름|id>]` — 출처별 수 = 대장 수 · 그래프에 있음/없음 ·
    대상마다 seed 별칭(그래프의 골격 노드)과 대장 별칭."""
    from core import paths
    from core.state import alias_book as AB, store
    from core.state.ids import norm
    from core.state.status import is_live
    from core.state.world import World
    args = list(args)
    src, want = _opt(args, "--source"), _opt(args, "--node")
    if src is not None and src not in AB.SOURCES:
        raise SystemExit(f"[show aliases] --source는 {' · '.join(AB.SOURCES)} 중 하나다 — '{src}'")     # [사용법]
    layer = args[0] if args else None
    book, w = AB.AliasBook.open(), World()

    def _hit(t, nid=None):
        return (layer is None or t.get("layer") == layer) and \
            (want is None or norm(t.get("canonical") or "") == norm(want) or nid == want)
    rows = [r for r in book.rows if _hit(r["target"], r.get("id")) and (src is None or r["source"] == src)]
    miss = {id(r) for r in AB.presence(book, w)["missing"]}
    live = [r for r in rows if r["status"] == AB.LIVE]
    by = {}
    for r in live:
        by[r["source"]] = by.get(r["source"], 0) + 1
    print(f"■ 표기 대장 — 별칭 갈래 — 살아 있음 {len(live):,} · 거부 {len(rows) - len(live):,} · 골격 대상 "
          f"{sum(1 for r in live if r.get('skeleton')):,} · 사람 보증 "
          f"{sum(1 for r in live if SB.standing(r['source']) == SB.HUMAN):,} · 기계 판단 "
          f"{sum(1 for r in live if SB.standing(r['source']) == SB.MACHINE):,} "
          f"({paths.show(store.path(store.SURFACE_BOOK))} — 기본 fresh가 남긴다)"
          + "".join(f" · {k} {v}" for k, v in (("층", layer), ("출처", src), ("대상", want)) if v))
    print("  출처별 — " + " · ".join(f"{s} {by.get(s, 0):,}" for s in AB.SOURCES))
    print(f"  그래프에 있음 {sum(1 for r in live if id(r) not in miss):,} · 없음 {sum(1 for r in live if id(r) in miss):,}")
    nodes = {}
    for _l, n in w.nodes():
        if is_live(n):
            nodes.setdefault(AB.target_key(AB.name(n)), n)
    groups = {}
    for r in rows:
        groups.setdefault(AB.target_key(r["target"]), []).append(r)
    if want is not None and src is None:              # 대상을 지목하면 대장 항목이 없어도 seed 별칭을 보인다
        for k, n in nodes.items():
            if _hit(AB.name(n), n["id"]):
                groups.setdefault(k, [])
    for k in sorted(groups, key=lambda k: (str(k[0]), str(k[1]), k[2])):
        rs, n = groups[k], nodes.get(k)
        t = rs[0]["target"] if rs else AB.name(n)
        skel = (n or {}).get("status") == "seed" or any(r.get("skeleton") for r in rs)
        print(f"  ── {t['canonical']}  ({t['category']} · {t['layer']}" + (" · 골격" if skel else "")
              + ("" if n else " · 그래프에 없음") + ")")
        seeds = sorted(a["surface"] for a in (n or {}).get("aliases") or [] if AB.is_seed(a))
        if seeds:
            from cli import _screen
            print("\n".join(_screen.items("     seed  ", seeds)))
        for r in sorted(rs, key=lambda r: (r["status"] != AB.LIVE, r["surface"])):
            print(_entry_line(r, miss))
    if live:
        print("  ▶ 다음 줄 — 틀린 별칭은 거둔다: python run.py ops alias-reject <층> <대상> <표기> --actor <이름>"
              " (다시 붙이지 않는다 · 골격 대상이면 그다음 python run.py bootstrap)")
    return 0
