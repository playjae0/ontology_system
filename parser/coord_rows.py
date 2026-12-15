# -*- coding: utf-8 -*-
"""칸 2.8 — **좌표 태깅의 행 손**(B181 — `tagger.py`가 800행 상한을 넘어 나눴다) — 목록 좌표 펴기 · 접기 · 골격 칸 판단의 후보.

`tagger.tag`가 부른다(같은 함수 · 같은 동작). 골격 칸 판단의 후보(`choices`)는 닫힌 분류도 같은 함수로 짓는다(core가 부른다 —
파서는 core를 import하지 않는다 · P1).
"""
from __future__ import annotations

#: 극성을 떼는 좌표 칸(행의 공정 이름 둘 — `process_ref`는 부르는 쪽 `ref_field`)
GROUP_FIELD, AXIS_FIELD = "process_group", "electrode_type"


def axis_of(path):
    """극성 축 `{키: 표시 이름}` — 닫힌 목록 스냅샷의 층마다 `axis`를 합친다(core `polarity.axis`와 같은 자리 · 없으면 빈 것)."""
    import json
    from pathlib import Path
    try:
        snap = json.loads(Path(path).read_text(encoding="utf-8")) if path and Path(path).exists() else {}
    except (OSError, ValueError):
        return {}
    return {k: v for s in snap.values() if isinstance(s, dict) for k, v in (s.get("axis") or {}).items()}


def strip_axis(pieces, ref_field, axis):
    """**공정 이름의 극성을 판단 · 기록 전에 뗀다**(B205 ① — 결정 1 · 8) — 행의 공정 표기 · 위 공정 이름을 개념 이름으로(같은 접기 키는
    처음 본 꼴 하나로) · 행의 극성 칸이 비면 뗀 축 키를 옮겨 적는다(시스템이 쓴다) · 있으면 그것이 이긴다. 돌려주는 것
    `(새 행들, {원 표기: [개념, 키, 행 수]}, {표기: [행 칸 값, 뗀 키, 행 수]} — 둘이 다른 행)`."""
    from .namefold import key, split_axis
    out, seen, cut, odd = [], {}, {}, {}
    for p in pieces:
        r, got = dict(p), None
        for f in (ref_field, GROUP_FIELD):
            v = r.get(f)
            c, k = split_axis(v, axis) if isinstance(v, str) else (v, None)
            if k:
                c = seen.setdefault(key(c), c)
                cut.setdefault(v, [c, k, 0])[2] += 1
                r[f], got = c, got or (k, v)
        if got:
            has = split_axis(f"{r.get(AXIS_FIELD)} x", axis)[1] if r.get(AXIS_FIELD) else None
            if not r.get(AXIS_FIELD):
                r[AXIS_FIELD] = got[0]
            elif (has or r[AXIS_FIELD]) != got[0]:
                odd.setdefault(got[1], [r[AXIS_FIELD], got[0], 0])[2] += 1
        out.append(r)
    return out, cut, odd


#: 조상 추적 깊이 제한(순환 방어) — 골격 부모 사슬을 걷는 자리(`tagger.group_of` · `choices`)가 같이 쓴다
MAX_UP = 16


def choices(nodes):
    """**골격 칸 판단의 후보**(B181 ②) — 닫힌 목록 노드마다 `{id, canonical, aliases, path}`(부모 경로 — 위에서부터 · 스냅샷의
    `parent` 링크로 · 문자열 파싱 0) · `(후보들, id → 노드)`. id가 없는 목록(킷)은 canonical이 id다."""
    by_canon = {n["canonical"]: n for n in nodes}
    out, by_id = [], {}
    for n in nodes:
        up, cur, seen = [], by_canon.get(n.get("parent")), set()
        while cur is not None and cur["canonical"] not in seen and len(up) < MAX_UP:
            seen.add(cur["canonical"])
            up.append(cur["canonical"])
            cur = by_canon.get(cur.get("parent"))
        nid = n.get("id") or n["canonical"]
        out.append({"id": nid, "canonical": n["canonical"], "aliases": list(n.get("aliases") or []),
                    "path": list(reversed(up))})
        by_id[nid] = n
    return out, by_id



def ask_all(ask, pieces, refs, nodes, idx, pick, home, *, ref_field, doc_coord, notice=None, progress=None, run=None):
    """**(표기, 공정 칸)마다 한 번 묻는다**(B69 ① · B203 ②) — 행의 공정 칸(`process_group`)이 골격 노드 하나로 풀리면(`home`) 후보는
    그 노드와 그 아래 먼저 · 같다가 없을 때만 전체로 한 번 더(공정 칸이 틀린 행을 놓치지 않는다). 판단은 주입된 `pick` 한 자리(B181 ①
    — 같다 · 다르다 · 애매) · 같다만 쓴다(목록 밖 id는 버린다). `(memo {(표기, 공정 칸): canonical | None}, judged {(표기, 공정 칸):
    답 꼴 + 범위}, 호출, 채택)`. **열쇠마다 동시**(B247 ③ — `run`은 주입 · 없으면 `pick.run` · 그것도 없으면 차례대로) · 결과는 원래 차례로."""
    memo, judged, calls, adopted = {}, {}, 0, 0
    cands, by_id = choices(nodes) if ask else ([], {})
    first, want = {}, set(ask)
    for p, r in zip(pieces, refs):
        if r in want:
            first.setdefault((r, p.get("process_group")), p)
    def one(key):                                          # 한 열쇠 — 공정 칸 아래 후보 → 전체(그 열쇠 안에서는 차례)
        up, k = home(key[1]), 0
        sub = [c for c in cands if up and (c["canonical"] == up or up in c["path"])]
        for pool in ([sub] if 0 < len(sub) < len(cands) else []) + [cands]:
            v = pick(key[0], pool, row=first[key], field=ref_field, doc_coord=doc_coord) or {}
            k += 1
            if v.get("type") == "match":
                break
        return up, sub, pool, v, k

    run = run or getattr(pick, "run", None) or (lambda fn, xs: [fn(x) for x in xs])
    res = run(one, list(first))
    for n, (ref, g) in enumerate(first, 1):
        if isinstance(res[n - 1], BaseException):          # 판단 실패는 지금처럼 올린다
            raise res[n - 1]
        up, sub, pool, v, k = res[n - 1]
        calls += k
        hit = by_id.get(v.get("matched_id")) if v.get("type") == "match" else None
        memo[(ref, g)] = hit["canonical"] if hit is not None else None   # 목록 밖 id는 by_id에서 빠진다(B207 ①)
        if v.get("type"):                                  # 답이 없으면(빈 주입) 표지 0
            judged[(ref, g)] = {**{k: v[k] for k in ("type", "confidence", "candidates", "second") if v.get(k) is not None},
                                "asked": ref, "scope": f"{up} 아래 {len(pool)}" if pool is sub else f"전체 {len(pool)}"}
        adopted += int(bool(memo[(ref, g)]))
        if notice is not None:                             # 표기 하나 = 표의 한 행(B98 ⑥)
            notice({"단계": "행", "i": n, "총": len(first), "표기": ref, "공정 칸": g,
                    "행_수": sum(1 for p, r in zip(pieces, refs) if r == ref and p.get("process_group") == g),
                    "결과": memo[(ref, g)], **{k: judged.get((ref, g), {}).get(k) for k in ("type", "confidence", "scope")}})
        if progress is not None:
            progress(n, len(first), adopted)
    return memo, judged, calls, adopted



def short_name(n):
    """짧은 이름 — canonical에서 부모 접두(구문 마커 `::`)를 뗀 것 · 1 · 2단은 canonical 그대로(스냅샷의 `parent`로 — B245 ①)."""
    c, up = n["canonical"], n.get("parent")
    return c[len(up) + 2:] if up and c.startswith(up + "::") else c


def needs_scope(canonical, ref, nodes, shared):
    """**범위가 필요한 기억**(B245 ①) — 대상의 짧은 이름을 다른 골격 노드도 쓰거나(같은 짧은 이름 묶음) 표기가 공유 표기."""
    from .namefold import key
    t = next((n for n in nodes if n["canonical"] == canonical), None)
    return any(key(s) == key(ref) for s in shared) or (t is not None and sum(short_name(n) == short_name(t) for n in nodes) > 1)


def learned_hits(keys, nodes, rec, scope_of, shared, subtree):
    """학습 기록 적중 — **(표기, 공정 칸)마다**(B245 ①) · `(적중 {열쇠: canonical}, 사라진 기억 [(표기, canonical)], 범위 없는 옛 기억 표기)`.
    범위 기록(`범위` {범위 노드: canonical})은 행의 범위 노드(`scope_of(공정 칸)`)가 기록의 범위와 같거나 그 아래일 때만 · 범위가 필요한
    대상의 옛 기록(범위 칸 없음)은 쓰지 않는다(지우지 않는다) · 대상이 지금 목록에 없으면 사라진 기억(다시 묻는다 · B207 ①)."""
    have, out, gone, old = {n["canonical"] for n in nodes}, {}, {}, set()
    for k in dict.fromkeys(keys):
        x, s = rec.get(k[0]) or {}, scope_of(k[1])
        c = next((v for r, v in x["범위"].items() if s and s in subtree(nodes, r)), None) if x.get("범위") else x.get("canonical")
        if c and c not in have:
            gone[k[0]] = c
        elif c and not x.get("범위") and needs_scope(c, k[0], nodes, shared):
            old.add(k[0])
        elif c:
            out[k] = c
    return out, list(gone.items()), old


def scoped_memory(memo, judged, unsure, nodes, shared, scope_of):
    """**무엇을 기억하나**(B203 ② · B245 ①) — 판단이 확실한 답(애매 · 판단 실패 제외 — B181 ① · B182 ①) 중 범위가 필요한 대상은 (표기, 범위)로 ·
    범위가 없으면 기억하지 않는다 · 같은 (표기, 범위)에 답이 갈리면 0 · 그 밖은 표기 열쇠(공정 칸마다 답이 같을 때만). `(전역 {표기: canonical | None},
    범위 {표기: {범위 노드: canonical}})`."""
    by_ref, out, need = {}, {}, set()
    for k, v in memo.items():
        ok = k in judged and k not in unsure
        by_ref.setdefault(k[0], set()).add(v if ok else "?")
        if v and needs_scope(v, k[0], nodes, shared):
            need.add(k[0])
            if ok and scope_of(k[1]):
                out.setdefault(k[0], {}).setdefault(scope_of(k[1]), set()).add(v)
    out = {r: {s: next(iter(vs)) for s, vs in m.items() if len(vs) == 1} for r, m in out.items()}
    return ({r: next(iter(vs)) for r, vs in by_ref.items() if len(vs) == 1 and "?" not in vs and r not in need},
            {r: m for r, m in out.items() if m})


def learn_update(book, learn, sure, scoped, keys, nodes, kept, stamp, scope_of):
    """학습 기록 갱신(B101 ② · B245 ①) — 채택은 바로 쓴다(`stamp` — 층 · 문서 · 시각 · 골격 판 · 목록 판 · 출처) · 적중 횟수 · null은 새 공정
    후보로(그때의 목록 판과 — B107 ②) · 기억으로 답한 표기(`kept`)도 이 문서의 「목록에 없음」이다 · **범위 기억**은 `범위` {범위 노드: canonical}
    (위 칸 `canonical` 없음 — 범위를 모르는 손이 쓰지 않는다) · 전역 기억은 범위를 참고로(`scope`)."""
    refs, at, doc_id, by_canon = [k[0] for k in keys], stamp["at"], stamp["doc_id"], {n["canonical"]: n for n in nodes}
    for r in kept:
        c = book["목록밖"][r]
        c["rows"] = int(c.get("rows") or 0) + refs.count(r)
        if doc_id and doc_id not in c.setdefault("docs", []):
            c["docs"].append(doc_id)
        c["last_seen"] = at
    for r in {k[0] for k in learn}:
        x = book["채택"][r]
        x["hits"] = int(x.get("hits") or 0) + sum(1 for k in keys if k in learn and k[0] == r)
        x["last_hit"] = at
    for r, v in sure.items():
        if v:
            book["채택"][r] = {"canonical": v, "id": by_canon[v].get("id"), "hits": 0, "scope": next((scope_of(g) for k, g in keys if k == r and scope_of(g)), None), **stamp}
            book["목록밖"].pop(r, None)
        else:
            c = book["목록밖"].setdefault(r, {"rows": 0, "docs": [], "first_seen": at})
            c["rows"] = int(c.get("rows") or 0) + refs.count(r)
            if doc_id and doc_id not in c["docs"]:
                c["docs"].append(doc_id)
            c["last_seen"] = at
            c["list_version"] = stamp["list_version"]
    for r, m in scoped.items():
        x = book["채택"].get(r) or {}
        x = x if x.get("범위") else {"hits": 0}
        book["채택"][r] = {**x, **stamp, "범위": {**(x.get("범위") or {}), **m}}
        book["목록밖"].pop(r, None)
    return book

#: 판단 답 꼴 → [1/7] 결과 말
VERDICT = {"match": "LLM 같다", "new": "LLM 다르다", "uncertain": "애매"}


def results(keys, idx, folded, scope_at, learn, kept, memo, judged):
    """**[1/7] 표기마다 결과**(B203 ③) — (표기, 공정 칸)마다 `{표기, 공정 칸, 행 수, 결과, 이름, 확실도, 까닭}`(행 수 큰 차례 · 쓰기 0)."""
    out = {}
    for i, k in enumerate(keys):
        ref, j = k[0], judged.get(k) or {}
        if not ref:
            continue
        if k not in out:
            sc, node = scope_at[i], idx.get(ref) or folded.get(ref)
            if sc or node:
                res, name, why = "정확", (sc[0] if sc else node)["canonical"], "범위 안 공유 별칭" if sc else "닫힌 목록 이름 · 별칭"
            elif k in learn:
                res, name, why = "학습", learn[k], "앞 문서의 같다(좌표 학습)"
            elif ref in kept:
                res, name, why = "목록 밖 기억", None, "같은 닫힌 목록 판의 목록 밖 답"
            else:
                res, name, why = (VERDICT.get(j.get("type"), "판단 없음"), memo.get(k), j.get("scope") or "상한 · 실패 — 보류")
            out[k] = {"표기": ref, "공정 칸": k[1], "행 수": 0, "결과": res, "이름": name, "확실도": j.get("confidence"), "까닭": why}
        out[k]["행 수"] += 1
    return sorted(out.values(), key=lambda x: (-x["행 수"], x["표기"]))


def flat_rows(pieces, ref_field):
    """목록 좌표 조각을 원소마다 한 행으로 — `(행들, 행마다 조각 차례)` · 목록이 아닌 조각은 그대로 한 행(meta는 원소마다 복사 —
    태깅 표시가 다른 원소로 번지지 않게)."""
    from parser.normalizer import coord_refs
    flat, owner = [], []
    for i, p in enumerate(pieces):
        if isinstance(p.get(ref_field), list):
            for x in coord_refs(p[ref_field]) or [None]:
                flat.append({**p, ref_field: x, "meta": dict(p.get("meta") or {})})
                owner.append(i)
        else:
            flat.append(p)
            owner.append(i)
    return flat, owner


def fold_rows(pieces, owner, refs, rows, ref_field):
    """원소마다 쓴 결과를 조각마다 접는다(B151 ②) — 목록 조각의 값은 원소 값의 목록(목록 꼴 그대로 — 꼴을 고치지 않는다: 표 레코드의
    목록은 계약 검사가 잡을 결함이다) · 원소 하나라도 canonical로
    고쳐 썼으면 `meta.coord_tags`(원소마다 원 표기 · 쓴 값 · 출처 — 차례 그대로)와 조각 칸 `coord_tag_source` · `coord_tag_from`(첫
    바뀐 원소 — 셈이 조각 하나를 한 번 센다) · 상위는 원소들의 상위가 하나일 때만(둘 이상이면 비운다 · 지어내지 않는다)."""
    by = {}
    for i, ref, r in zip(owner, refs, rows):
        by.setdefault(i, []).append((ref, r))
    out = []
    for i, p in enumerate(pieces):
        got = by[i]
        if not isinstance(p.get(ref_field), list):
            out.append(got[0][1])
            continue
        r, m = dict(got[0][1]), dict(p.get("meta") or {})
        r[ref_field] = list(dict.fromkeys(e.get(ref_field) for _ref, e in got if e.get(ref_field)))
        tags = [{"from": ref, "to": e.get(ref_field),
                 **({"source": (e.get("meta") or {}).get("coord_tag_source")} if e.get(ref_field) != ref else {})}
                for ref, e in got]
        moved = [(tg, e) for tg, (_ref, e) in zip(tags, got) if "source" in tg]
        cj = {k: x for _ref, e in got for k, x in ((e.get("meta") or {}).get("coord_judge") or {}).items()}
        if cj:
            m["coord_judge"] = cj
        uj = [x for _ref, e in got for x in ((e.get("meta") or {}).get("coord_unjudged") or [])]
        if uj:
            m["coord_unjudged"] = uj                 # 판단을 받지 못한 표기(B182 ①)
        if moved:
            m["coord_tags"] = tags
            m.update(coord_tag_source=moved[0][0]["source"], coord_tag_from=moved[0][0]["from"])
            if (moved[0][1].get("meta") or {}).get("coord_tag_scope"):
                m["coord_tag_scope"] = moved[0][1]["meta"]["coord_tag_scope"]
        if not p.get("process_group"):
            gs = {e.get("process_group") for _ref, e in got}
            r["process_group"] = gs.pop() if len(gs) == 1 and None not in gs else None
            if r["process_group"]:
                m["group_from_ref"] = True
        r["meta"] = m
        out.append(r)
    return out
