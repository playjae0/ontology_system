# -*- coding: utf-8 -*-
"""칸 2.4 — **구조 비교 명령 — 비교용 그림자(B230) — 지금 길에 쓰지 않는다** · 갈아타면 옛 길(`core/build/ladder.py` 시트 확인 · 문서
사다리 · `parser/struct_rule.py` 후처리 둘 · `prompts/2.4_ladder.md`)을 지우는 회차 · 접으면 이 셋(이 파일 · `core/build/sheet_tree.py` ·
`prompts/2.4_sheet_tree.md`)을 지우는 회차.

    python run.py parse compare <문서> [--doc-type X] [--sheets …] [--hint "<시트>=<글>"]… [--yes] [-v]

지금 길 = 구조 보존분(`load_kept` — 지금 길 LLM 0) · 사람 확정 = 확정 기록(`confirmed_of`) · 사람 고침 = `fixes_of`(그 줄에 「명령」) ·
새 길 = `core/build/sheet_tree`(시트당 한 번). 화면은 시트마다 **내용 없는 요약**(줄 글자 0 — `-v`일 때만 다른 줄 표에 글) ·
파일 `work/struct_compare/<doc_id>.md` · `.json`(다시 돌리면 덮는다). 지금 길의 보존분 · 기록 파일 쓰기 0.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from core.build import sheet_tree as ST

NOW = "지금 없음(먼저 ingest-file … --split-only)"


def _opts(args):
    o = {"doc": None, "doc_type": None, "sheets": None, "hints": [], "yes": False, "v": False}
    it = iter(args)
    for a in it:
        if a in ("--doc-type", "--sheets"):
            o[a[2:].replace("-", "_")] = next(it, None)
        elif a == "--hint":
            h = next(it, "") or ""
            if "=" not in h:
                raise SystemExit('[비교] --hint는 "<시트>=<글>"이다 — 예: --hint "RFQ요약=3행이 주제"')      # [사용법]
            o["hints"].append(tuple(h.split("=", 1)))
        elif a in ("--yes", "-v"):
            o["yes" if a == "--yes" else "v"] = True
        else:
            o["doc"] = a
    if not o["doc"]:
        raise SystemExit(__doc__)                                                                  # [사용법]
    return o


def frames(doc, spec, doc_id):
    """비교할 시트 `{시트: 이름표}` — 지금 파싱과 같은 재료 함수(어댑터 `_prep` · LLM 0) · `--sheets` 또는 기록된 역할의 `read`만."""
    from core.state import sheets as SH
    from parser import form as F
    from parser.adapters import basic_prose_xlsx as BX
    from parser.reader import read
    raw = read(str(doc))
    names = [s.get("name") or "Sheet1" for s in raw.get("sheets") or []]
    roles = (F.parse_sheet_spec(spec, names)[0] or {}) if spec else SH.roles_of(doc_id)
    out = {}
    for sh in raw.get("sheets") or []:
        p = BX._prep(sh)
        if p and (not roles or roles.get(p["name"]) == "read"):
            out[p["name"]] = p["labs"]
    return out


def now_of(st):
    """지금 길 · 확정의 구조 → 같은 꼴 `{head, ignore, headings}`(역할 「주제」 → 「설명」 · 머리는 `@제목` 줄)."""
    if not st:
        return None
    hs = [h for h in st.get("headings") or [] if h.get("row") not in (None, ST.FRAME_ROW)]
    head = next((h["row"] for h in hs if h.get("sig") == ST.PL.TITLE), None)
    return {"head": head, "ignore": [(j["from_row"], j["to_row"]) for j in st.get("joins") or [] if j.get("what") == "무시"],
            "headings": {h["row"]: {"parent": None if h.get("parent") in (head, ST.FRAME_ROW) else h.get("parent"),
                                    "role": "설명" if h.get("role") == "주제" else h.get("role")} for h in hs if h["row"] != head}}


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


def summary(name, labs, now, new, conf, rec):
    """시트 요약 세 줄 — 줄 글자 0(사내에서 그대로 옮겨 적는다)."""
    def head(x):
        return "—" if x is None else (f"R{x['head']}" if x["head"] is not None else "없음")
    old = " (옛 확정)" if conf and conf.get("old") else ""
    rows = len(ST.body(labs))
    if rec.get("skip"):
        return [f"시트 '{name}' — 줄 {rows} · 길이 초과 — 비교 밖(보기 상한 {ST._knob('structure_view_rows')}줄)"]
    both = [r for r in (now or {}).get("headings", {}) if new and r in new["headings"]]
    pd = sum(1 for r in both if now["headings"][r]["parent"] != new["headings"][r]["parent"])
    hv = rec.get("hints") or []
    hn = " · ".join(f"{sum(1 for h in hv if h['verdict'] == v)} {v}" for v in ("반영", "안 반영", "판정 불가") if any(h["verdict"] == v for h in hv))
    return [f"시트 '{name}' — 줄 {rows} · 머리 지금 {head(now) if now else NOW} / 새 {head(new)} / 확정 {head(conf)}{old}",
            f"  제목 수 지금 {len(now['headings']) if now else '—'} / 새 {len(new['headings']) if new else '—'} / 확정 "
            f"{len(conf['headings']) if conf else '—'} · 역할(대상·묶음·설명) 지금 {_roles(now)} / 새 {_roles(new)} · 부모 다름 {pd}"
            f" · 무시 다름 {len(_ign(now) ^ _ign(new)) if now and new else '—'}",
            f"  검사 버림 {len(rec.get('dropped') or [])} · 일관성 표시 {len(rec.get('marks') or [])} · 힌트 {hn or '0'} · 호출 "
            f"{rec.get('calls', 0)} · 토큰 {_k(rec.get('tokens', 0))}"]


def table(labs, now, new, conf, rec, fixes, text=False):
    """다른 줄 표 — 지금 · 새 · 확정이 갈리거나 표시가 있는 줄만 · `text`면 줄 글 앞부분."""
    flag = {}
    for b in rec.get("dropped") or []:
        flag.setdefault(b["row"], []).append(f"판단 필요({b['why']})")
    for m in rec.get("marks") or []:
        for r in m["rows"]:
            flag.setdefault(r, []).append(m["why"])
    for h in rec.get("hints") or []:
        flag.setdefault(h["row"], []).append(f"힌트 {h['verdict']}")
    for r in fixes or {}:
        flag.setdefault(r, []).append("명령")
    out = ["| R | 서명 | 들여쓰기 | 지금 | 새 | 확정 | 표시" + (" | 글" if text else "") + " |",
           "|---|---|---|---|---|---|---" + ("|---" if text else "") + "|"]
    for x in ST.body(labs):
        r = x["row"]
        c = [cell(now, r), cell(new, r), cell(conf, r)]
        if len(set(c) - {"—"}) > 1 or r in flag:
            out.append(f"| R{r} | {ST._sig(x)} | {x.get('depth') or 0} | " + " | ".join(c) + f" | {' · '.join(flag.get(r, [])) or ''}"
                       + (f" | {str(x.get('text') or '').strip()[:40]}" if text else "") + " |")
    return out


def _go(o, n, skip, total):
    print(f"예고 — 시트 {n} · 비교 밖 {skip} · 예상 입력 토큰 ≈ {_k(total)}(바이트 ÷ 3) · 지금 길 LLM 0 · 쓰기는 work/struct_compare/만")
    if o["yes"]:
        return True
    if not sys.stdin.isatty():
        print("   비대화형 — --yes가 있어야 부른다(호출 0)\n   ▶ 다음 줄: python run.py parse compare <문서> --yes")
        return False
    from cli._screen import answer
    return bool(answer("   부를까? [y/N] ", "yes", eof=False))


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
    conf, fixes, rec_hints = SR.confirmed_of(doc_id), SR.fixes_of(doc_id), SR.doc_state(doc_id)["hints"]
    lim = ST._knob("structure_view_rows")
    hints = {n: list(dict.fromkeys(rec_hints + list((kept.get(n) or {}).get("doc_hints") or []) + list((conf.get(n) or {}).get("hints") or [])
                                   + [t for s, t in o["hints"] if s == n])) for n in fr}
    skip = [n for n, labs in fr.items() if len(ST.body(labs)) > lim]
    total = sum(ST.tokens(ST.material(n, labs), hints[n]) for n, labs in fr.items() if n not in skip)
    if not _go(o, len(fr), len(skip), total):
        return 1
    from cli.preflight import gate
    if not gate(catalog=False):
        return 1
    out, md, prev = {"doc_id": doc_id, "doc_type": o["doc_type"], "sheets": {}}, [f"# 구조 비교 — {doc_id} (그림자 · B230)", ""], []
    for n, labs in fr.items():
        rec = {"skip": True} if n in skip else ST.run_sheet(doc_id, n, labs, hints[n], prev)
        new, now, c = rec.get("result"), now_of(kept.get(n)), now_of(conf.get(n))
        if c is not None:
            c["old"] = (conf[n].get("toc") != TOC_VERSION)
        if new is not None:
            prev.append((n, labs, new))
        lines = summary(n, labs, now, new, c, rec)
        print("\n".join(lines))
        tb = [] if rec.get("skip") else table(labs, now, new, c, rec, fixes.get(n), o["v"])
        print("\n".join("    " + ln for ln in tb))
        md += lines + [""] + ([] if rec.get("skip") else table(labs, now, new, c, rec, fixes.get(n), True) + [""])
        out["sheets"][n] = {**rec, "result": new and {**new, "headings": {str(k): v for k, v in new["headings"].items()}}}
    p = paths.ensure(paths.work("struct_compare", f"{doc_id}.md"))
    p.write_text("\n".join(md) + "\n", encoding="utf-8")
    p.with_suffix(".json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"비교 파일 — {paths.show(p)} · {paths.show(p.with_suffix('.json'))}")
    return 0
