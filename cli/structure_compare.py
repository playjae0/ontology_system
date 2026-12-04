# -*- coding: utf-8 -*-
"""칸 2.4 — **구조 비교 명령 — 비교용 그림자(B230 · B231) — 지금 길에 쓰지 않는다** · 갈아타면 옛 길(`core/build/ladder.py` 시트 확인 ·
문서 사다리 · `parser/struct_rule.py` 후처리 둘 · `prompts/2.4_ladder.md`)을 지우는 회차 · 접으면 이 셋(이 파일 · `core/build/sheet_tree.py` ·
`prompts/2.4_sheet_tree.md`)을 지우는 회차.

    python run.py parse compare <문서(엑셀 · Word)> [--doc-type X] [--sheets …] [--hint "<시트>=<글>"]… [--yes] [--again] [-v]

지금 길 = 구조 보존분(`load_kept` — 지금 길 LLM 0) · 사람 확정 = 확정 기록(`confirmed_of`) · 사람 고침 = `fixes_of` · 새 길 =
`core/build/sheet_tree`(시트당 한 번 · 힌트는 그 시트에 준 `--hint`만) · 새+명령 = 새 결과의 계약 꼴 위에 그 시트의 사람 고침(지금 재생
함수 — 읽기만). 청크는 계약 꼴을 지금 청크 함수(`frame_chunks` — 어댑터 갈래 그대로)에 꽂아 센다(저장 0). 화면은 시트마다 **내용 없는
요약** + 다른 줄 표(줄 글자는 `-v`) · 파일 `work/struct_compare/<doc_id>.md` · `.json`(재사용 기록 포함 — 다시 돌리면 덮는다).
"""
from __future__ import annotations

import json
import re
import statistics
import sys

from core.build import sheet_tree as ST

NOW = "지금 없음(먼저 ingest-file … --split-only)"
_AT = re.compile(r"[RP](\d+)")


def _opts(args):
    o = {"doc": None, "doc_type": None, "sheets": None, "hints": [], "yes": False, "v": False, "again": False}
    it = iter(args)
    for a in it:
        if a in ("--doc-type", "--sheets"):
            o[a[2:].replace("-", "_")] = next(it, None)
        elif a == "--hint":
            h = next(it, "") or ""
            if "=" not in h:
                raise SystemExit('[비교] --hint는 "<시트>=<글>"이다 — 예: --hint "RFQ요약=3행이 주제"')      # [사용법]
            o["hints"].append(tuple(h.split("=", 1)))
        elif a in ("--yes", "-v", "--again"):
            o[{"--yes": "yes", "-v": "v", "--again": "again"}[a]] = True
        else:
            o["doc"] = a
    if not o["doc"]:
        raise SystemExit(__doc__)                                                                  # [사용법]
    return o


def frames(doc, spec, doc_id):
    """비교할 프레임 `{이름: {labs, chunks}}` — 지금 파싱과 같은 재료 함수(읽기만 · LLM 0) · 엑셀은 시트(`--sheets` 또는 기록된 역할의
    `read`) · Word는 본문 하나(`basic_docx` — 시트 이름 줄 없음) · `chunks(st)`는 계약 꼴을 그 어댑터의 청크 자리에 꽂는다."""
    from parser.reader import read
    raw = read(str(doc))
    if str(doc).lower().endswith(".docx"):
        from parser.adapters import basic_docx as BD
        from parser.struct_rule import labels
        lines = BD._lines(raw)
        labs = labels(BD.FRAME, lines, BD._rows(raw, lines), BD._marks(raw), False, BD._mats(raw)) if lines else None
        return {BD.FRAME: {"labs": labs, "chunks": lambda st: [c for c in BD.extract(raw, structure_fn=lambda _n, _l: st) if c.get("text")]}} \
            if labs else {}
    from core.state import sheets as SH
    from parser import form as F
    from parser.adapters import basic_prose_xlsx as BX
    names = [s.get("name") or "Sheet1" for s in raw.get("sheets") or []]
    roles = (F.parse_sheet_spec(spec, names)[0] or {}) if spec else SH.roles_of(doc_id)
    out = {}
    for sh in raw.get("sheets") or []:
        p = BX._prep(sh)
        if p and (not roles or roles.get(p["name"]) == "read"):
            out[p["name"]] = {"labs": p["labs"], "chunks": (lambda sh_, p_: lambda st: BX._sheet_chunks(sh_, lambda _n, _l: st, p_))(sh, p)}
    return out


def now_of(st):
    """지금 길 · 확정 · 새+명령의 구조 → 같은 꼴 `{head, ignore, headings}`(역할 「주제」 → 「설명」 · 머리는 `@제목` 줄)."""
    if not st:
        return None
    hs = [h for h in st.get("headings") or [] if h.get("row") not in (None, ST.FRAME_ROW)]
    head = next((h["row"] for h in hs if h.get("sig") == ST.PL.TITLE), None)
    return {"head": head, "ignore": [(j["from_row"], j["to_row"]) for j in st.get("joins") or [] if j.get("what") == "무시"],
            "headings": {h["row"]: {"parent": None if h.get("parent") in (head, ST.FRAME_ROW) else h.get("parent"),
                                    "role": "설명" if h.get("role") == "주제" else h.get("role"), "cut": h.get("cut")}
                         for h in hs if h["row"] != head}}


def _ign(res):
    return {r for a, b in (res or {}).get("ignore") or [] for r in range(a, b + 1)}


def cell(res, r):
    if res is None:
        return "—"
    if res["head"] == r:
        return "머리"
    if r in _ign(res):
        return "무시"
    h = res["headings"].get(r)
    return "본문" if h is None else f"제목{' ↑R' + str(h['parent']) if h['parent'] is not None else ''}{' ' + h['role'] if h.get('role') else ''}"


def _roles(res):
    return "·".join(str(sum(1 for h in res["headings"].values() if h.get("role") == k)) for k in ST.ROLES) if res else "—"


def _k(n):
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def with_fixes(doc_id, frame, labs, st, fixes):
    """새+명령 — 계약 꼴 위에 그 시트의 사람 고침(`apply_fixes` · `structure_edit.replay` — 읽기만 · 결함 로그 쓰기 0) ·
    `(구조, 재생 수, 버린 고침 [{row, what, 버림}])`."""
    from core.build import structure_edit as SE
    from core.state import store
    from parser.struct_rule import apply_fixes
    got = {"took": [], "bad": []}

    def edit(hs, js, vs):
        h2, j2, took, bad = SE.replay(doc_id, frame, labs, hs, js, vs)
        got["took"] += took
        got["bad"] += bad
        return h2, j2
    keep, store.append_defect = store.append_defect, (lambda *a, **k: None)      # 그림자 — 지금 길의 결함 로그에 쓰지 않는다
    try:
        out = apply_fixes(dict(st), fixes, labs, edit=edit)
    finally:
        store.append_defect = keep
    old = sum(1 for fx in fixes.values() if not (isinstance(fx, dict) and fx.get("what")))
    return out, len(got["took"]) + old, [{"row": b.get("row"), "what": b.get("what"), "버림": b.get("버림")} for b in got["bad"]]


def sizes(chunks, cuts=None):
    """청크 수 · 최소 · 중간 · 최대 글자 수 + 코드가 크기로 나눈 수(`cuts`가 주어지면 그 밖에서 시작한 청크 — 첫 청크 빼고)."""
    if not chunks:
        return None
    n = [len(c.get("text") or "") for c in chunks]
    starts = [int(m.group(1)) for c in chunks if (m := _AT.search(str(c.get("source_locator") or "").split("!")[-1]))]
    own = [max((c for c in cuts or () if c <= r), default=-1) for r in starts]     # 청크가 든 절(앞의 마지막 cut) — 한 절에 둘 이상이면 코드가 나눴다
    return {"n": len(n), "min": min(n), "mid": int(statistics.median(n)), "max": max(n),
            "code": len(own) - len(set(own)) if cuts is not None else 0}


def _sz(z, by):
    return "—" if not z else f"{z['n']}({by}" + (f" · 코드 분할(크기) {z['code']}" if z.get("code") else "") + ")"


def across(results):
    """시트 사이 어긋남 — 같은 서명이 시트마다 다른 깊이(머리 아래 몇 단) · 다른 역할을 받은 `[(서명, {시트: (깊이들, 역할들)})]`."""
    by = {}
    for name, (labs, res) in results.items():
        sig = {x["row"]: x.get("sig") for x in ST.body(labs)}
        for r, h in (res or {}).get("headings", {}).items():
            if sig.get(r):
                e = by.setdefault(sig[r], {}).setdefault(name, (set(), set()))
                e[0].add(ST.depth(res, r))
                e[1].add(h.get("role"))
    return [(s, {n: (sorted(d), sorted(map(str, r))) for n, (d, r) in v.items()}) for s, v in by.items()
            if len(v) > 1 and len({(tuple(sorted(d)), tuple(sorted(map(str, r)))) for d, r in v.values()}) > 1]


def _flags(rec, fixes, extra=()):
    flag = {}
    for b in rec.get("dropped") or []:
        flag.setdefault(b["row"], []).append(f"판단 필요({b['why']})")
    for u in (rec.get("result") or {}).get("unsure") or []:
        flag.setdefault(u["row"], []).append(f"판단 필요(unsure — {u.get('why')})")
    for m in rec.get("marks") or []:
        for r in m["rows"]:
            flag.setdefault(r, []).append(m["why"])
    for h in rec.get("hints") or []:
        flag.setdefault(h["row"], []).append(f"힌트 {h['verdict']}")
    for r in fixes or {}:
        flag.setdefault(r, []).append("명령")
    for b in extra:
        flag.setdefault(b["row"], []).append(f"명령 버림({b['버림']})")
    return flag


def table(labs, cols, rec, fixes, bad=(), text=False):
    """다른 줄 표 — 지금 · 새 · 새+명령 · 확정이 갈리거나 표시가 있는 줄만 · `text`면 줄 글 앞부분."""
    flag = _flags(rec, fixes, bad)
    out = ["| R | 서명 | 들여쓰기 | 지금 | 새 | 새+명령 | 확정 | 표시" + (" | 글" if text else "") + " |",
           "|---|---|---|---|---|---|---|---" + ("|---" if text else "") + "|"]
    for x in ST.body(labs):
        r = x["row"]
        c = [cell(res, r) for res in cols]
        if len(set(c) - {"—"}) > 1 or r in flag:
            out.append(f"| R{r} | {ST._sig(x)} | {x.get('depth') or 0} | " + " | ".join(c) + f" | {' · '.join(flag.get(r, []))} |"
                       + (f" {str(x.get('text') or '').strip()[:40]} |" if text else ""))
    return out


def summary(name, labs, now, new, nc, conf, rec, z, extra):
    """시트 요약 네 줄 — 줄 글자 0(사내에서 그대로 옮겨 적는다)."""
    def head(x):
        return "—" if x is None else (f"R{x['head']}" if x["head"] is not None else "없음")
    def cnt(x):
        return len(x["headings"]) if x else "—"
    rows, old = len(ST.body(labs)), " (옛 확정)" if conf and conf.get("old") else ""
    if rec.get("skip"):
        return [f"시트 '{name}' — 줄 {rows}(접음 {rec['folds']}) · 접어도 상한 초과 — 비교 밖(보기 {rec['view']}줄 > "
                f"{ST._knob('structure_view_rows')})"]
    pd = sum(1 for r in (now or {}).get("headings", {}) if new and r in new["headings"] and now["headings"][r]["parent"] != new["headings"][r]["parent"])
    hv = rec.get("hints") or []
    hn = " · ".join(f"{sum(1 for h in hv if h['verdict'] == v)} {v}" for v in ("반영", "안 반영", "판정 불가") if any(h["verdict"] == v for h in hv))
    sz = " / ".join(f"{k} {v['min']}·{v['mid']}·{v['max']}" for k, v in (("지금", z["now"]), ("새", z["new"]), ("확정", z["conf"])) if v)
    return [f"시트 '{name}' — 줄 {rows}(접음 {rec.get('folds', 0)}) · 머리 지금 {head(now) if now else NOW} / 새 {head(new)} / 새+명령 "
            f"{head(nc)} / 확정 {head(conf)}{old}",
            f"  제목 지금 {cnt(now)} / 새 {cnt(new)} / 새+명령 {cnt(nc)} / 확정 {cnt(conf)} · 역할(대상·묶음·설명) 지금 {_roles(now)} / "
            f"새 {_roles(new)} · 부모 다름 {pd} · 무시 다름 {len(_ign(now) ^ _ign(new)) if now and new else '—'} · unsure "
            f"{len((new or {}).get('unsure') or [])} · 검사 버림 {len(rec.get('dropped') or [])} · 일관성 표시 {len(rec.get('marks') or [])}",
            f"  청크 지금 {_sz(z['now'], z['now_by'])} / 새 {_sz(z['new'], z['new_by'])} / 확정 {_sz(z['conf'], 'LLM')}"
            + (f" · 크기 최소·중간·최대 {sz}" if sz else ""),
            f"  명령 재생 {extra['took']} · 버림 {len(extra['bad'])}" + (f" · 꼴 단위 {extra['rules']}(새 길에 자리 없음)" if extra["rules"] else "")
            + f" · 힌트 {hn or '0'}" + (f"(바뀐 줄 {extra['changed']})" if extra.get("changed") is not None else "")
            + f" · 호출 {rec.get('calls', 0)} · 재사용 {rec.get('reused', 0)} · 토큰 {_k(rec.get('tokens', 0))} · 참고: 확정 시트 {extra['ref']}"
            + f" · 지금 길 문서 힌트 {extra['doc_hints']}"]


def _go(o, n, skip, total):
    print(f"예고 — 시트 {n} · 비교 밖 {skip} · 예상 입력 토큰 ≈ {_k(total)}(바이트 ÷ 3) · 지금 길 LLM 0 · 쓰기는 work/struct_compare/만")
    if o["yes"]:
        return True
    if not sys.stdin.isatty():
        print("   비대화형 — --yes가 있어야 부른다(호출 0)\n   ▶ 다음 줄: python run.py parse compare <문서> --yes")
        return False
    from cli._screen import answer
    return bool(answer("   부를까? [y/N] ", "yes", eof=False))


def one(ctx, n, f, prev):
    """프레임 하나 — 새 길(재사용) · 힌트 없는 결과(힌트를 준 시트만) · 새+명령 · 청크 꽂힘 · 요약 · 표 · 기록."""
    doc_id, kept, conf, fixes, cache = ctx["doc_id"], ctx["kept"], ctx["conf"], ctx["fixes"], ctx["cache"].get(n) or {}
    labs, hints = f["labs"], [t for s, t in ctx["o"]["hints"] if s == n]
    keep = {}
    if n in ctx["skip"]:
        rec = {"skip": True, **ctx["skip"][n]}
        return summary(n, labs, None, None, None, None, rec, None, None), {}, {**rec, "result": None}
    rec = ST.run_sheet(doc_id, n, labs, hints, prev, cache, ctx["o"]["again"])
    keep[rec["key"]] = {k: v for k, v in rec.items() if k not in ("calls", "reused")}
    new, now, c = rec.get("result"), now_of(kept.get(n)), now_of(conf.get(n))
    if c is not None:
        c["old"] = conf[n].get("toc") != ctx["toc"]
    changed = None
    if hints:
        bare = ST.run_sheet(doc_id, n, labs, [], prev, cache, ctx["o"]["again"])
        keep[bare["key"]] = {k: v for k, v in bare.items() if k not in ("calls", "reused")}
        rec["calls"], rec["reused"] = rec["calls"] + bare["calls"], rec["reused"] + bare["reused"]
        changed = sum(1 for x in ST.body(labs) if cell(bare.get("result"), x["row"]) != cell(new, x["row"]))
    cst = ST.contract(new, labs)
    nc, took, bad = (with_fixes(doc_id, n, labs, cst, fixes[n]) if fixes.get(n) and cst else (cst, 0, []))
    ncr = now_of(nc) if nc is not None else None
    cuts = {h["row"] for h in (cst or {}).get("headings") or [] if h.get("cut")}
    nowc = [c_ for c_ in ctx["parsed"] if (c_.get("meta") or {}).get("frame") == n and c_.get("text")]
    z = {"now": sizes(nowc), "now_by": "LLM" if any(h.get("cut") for h in (kept.get(n) or {}).get("headings") or []) else "코드 크기",
         "new": sizes(f["chunks"](cst), cuts) if cst and cuts else None, "new_by": "LLM",
         "conf": sizes(f["chunks"](conf[n])) if n in conf and any(h.get("cut") for h in conf[n].get("headings") or []) else None}
    if cst and not cuts:
        z["new_by"] = "경계 없음 — 판단 필요"
    extra = {"took": took, "bad": bad, "rules": len((conf.get(n) or {}).get("rules") or []), "changed": changed,
             "ref": len(prev), "doc_hints": len(ctx["doc_hints"])}
    lines = summary(n, labs, now, new, ncr, c, rec, z, extra)
    if cst and not cuts:
        lines.append("  경계 없음 — 판단 필요(cut 0 · 코드가 단을 고르지 않는다)")
    ctx["across"]["지금"][n], ctx["across"]["새"][n] = (labs, now), (labs, new)
    cols = (now, new, ncr, c)
    rows = {"table": table(labs, cols, rec, fixes.get(n), bad, ctx["o"]["v"]), "md": table(labs, cols, rec, fixes.get(n), bad, True)}
    out = {**rec, "result": new and {**new, "headings": {str(k): v for k, v in new["headings"].items()}}, "contract": cst,
           "new_with_fixes": nc, "fixes_dropped": bad, "chunks": z, "hint_changed": changed, "cache": keep}
    return lines, rows, out


def main(args):
    from cli.ingest import doc_id_of
    from core import paths
    from core.build import structure as SR
    from parser import struct_map
    from parser.toc import TOC_VERSION
    o = _opts(args)
    doc_id = doc_id_of(o["doc"])
    fr = frames(o["doc"], o["sheets"], doc_id)
    kept = (struct_map.load_kept(doc_id, struct_map.source_hash(o["doc"])) or {}).get("structure") or {}
    conf, lim = SR.confirmed_of(doc_id), ST._knob("structure_view_rows")
    p = paths.work("struct_compare", f"{doc_id}.json")
    old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    pe = paths.work("parsed", f"{doc_id}.json")
    ctx = {"o": o, "doc_id": doc_id, "kept": kept, "conf": conf, "fixes": SR.fixes_of(doc_id), "toc": TOC_VERSION, "skip": {},
           "cache": {n: (v or {}).get("cache") or {} for n, v in (old.get("sheets") or {}).items()},
           "parsed": (json.loads(pe.read_text(encoding="utf-8")).get("chunks") or []) if pe.exists() else [],
           "doc_hints": SR.doc_state(doc_id)["hints"], "across": {"지금": {}, "새": {}}}
    for n, f in fr.items():
        v, folds = ST.view(f["labs"])
        if len(v) > lim:
            ctx["skip"][n] = {"folds": folds, "view": len(v)}
    total = sum(ST.tokens(ST.material(n, f["labs"]), [t for s, t in o["hints"] if s == n]) for n, f in fr.items() if n not in ctx["skip"])
    if not _go(o, len(fr), len(ctx["skip"]), total):
        return 1
    from cli.preflight import gate
    if not gate(catalog=False):
        return 1
    out, md = {"doc_id": doc_id, "doc_type": o["doc_type"], "sheets": {}}, [f"# 구조 비교 — {doc_id} (그림자 · B230 · B231)", ""]
    for n, f in fr.items():
        prev = [(m, fr[m]["labs"], now_of(conf[m])) for m in list(fr)[:list(fr).index(n)] if m in conf]   # 참고는 사람이 확정한 앞 시트만
        lines, rows, out["sheets"][n] = one(ctx, n, f, prev)
        print("\n".join(lines + ["    " + ln for ln in rows.get("table") or []]))
        md += lines + [""] + (rows.get("md") or []) + [""] + [f"- 명령 버림 R{b['row']} {b['what']} — {b['버림']}"
                                                               for b in out["sheets"][n].get("fixes_dropped") or []]
    ax = {k: across(v) for k, v in ctx["across"].items()}
    doc_line = f"문서 — 시트 사이 어긋남 지금 {len(ax['지금'])} / 새 {len(ax['새'])}"
    print(doc_line)
    md += ["", doc_line] + [f"- {k} 「{ST.SG.show(s)}」 " + " · ".join(f"{n} 깊이 {d} 역할 {r}" for n, (d, r) in v.items())
                            for k, lst in ax.items() for s, v in lst]
    out["across"] = {k: [[s, v] for s, v in lst] for k, lst in ax.items()}
    p = paths.ensure(paths.work("struct_compare", f"{doc_id}.md"))
    p.write_text("\n".join(md) + "\n", encoding="utf-8")
    p.with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=list) + "\n", encoding="utf-8")
    print(f"비교 파일 — {paths.show(p)} · {paths.show(p.with_suffix('.json'))}")
    return 0
