# -*- coding: utf-8 -*-
"""칸 1.4 — **변형 등록의 컬럼 대응표**(B250 · B251 · 문서 6 §6.5) — 이번 문서를 먼저 읽고(읽음 시트 · 헤더 · 데이터 행은 그 문서의 사실) LLM은 뜻만
제안(남은 열 짝 · 이름 같은 열 확인 — 한 번) · 코드는 사실과 조립(가장 가까운 변형의 읽기 코드에 대응표 값 — 코드 생성 0) · 사람은 한 화면에서 확정."""
from __future__ import annotations

import json
import re
from contextlib import suppress
from pathlib import Path

from core import matcher, paths
from core.graph import GraphStore
from core.llm import gateway
from core.state import catalog, fixtures, registry, store
from cli import _screen
from cli.register import REVIEW, _load, _save_state, _state, gate, samples as samples_mod, variant as V, write_file
from cli.register import draft as draft_mod
from parser import normalizer, preflight as pf
from parser.namefold import key

FILE, SKIP, NONE, TAGS = "column_map.json", "안 읽음", "없음", "가나다라마바사아자차카타파하"
MARK, _CELL = "# ── 컬럼 대응표가 채운다 (B250)", re.compile(r"^[A-Z]{1,3}[0-9]+$")
_hr = lambda s, e: s if s == e else [s, e]              # noqa: E731 — 헤더 행 값 꼴(정수 · [시작, 끝])
_cat = lambda r, sc: ((sc.get("fields") or {}).get(r["category"]) or {}).get("category") or r["category"]  # noqa: E731 — 속성 · 내용은 붙는 필드의 카테고리
ROLE = {"anchor": "좌표", "entity": "대상", "attribute": "속성", "content": "내용", "meta": "정보"}
_O = lambda **p: {"type": "object", "additionalProperties": False, "required": list(p), "properties": p}  # noqa: E731 — 엄격 규칙(칸 전부 required)
_S, _N, _A, _NS = {"type": "string"}, {"type": "number"}, (lambda x: {"type": "array", "items": x}), {"type": ["string", "null"]}
SAME, JUDGE = "같은 뜻일 수 있음", ("같은 뜻일 수 있음", "읽지 않아도 됨", "새 정보")      # 짝 없는 이번 컬럼의 평가(B253 ②)
SCHEMA = _O(rows=_A(_O(field=_S, header=_NS, confidence=_N, reason=_S)), checks=_A(_O(field=_S, confidence=_N, reason=_S)),
            extra=_A(_O(header=_S, 무엇=_S, 판단={"type": "string", "enum": list(JUDGE)}, field=_NS, confidence=_N)))
SAY = _O(changes=_A(_O(field=_S, header=_NS, quote=_S)), skip=_A(_O(header=_S, quote=_S)), cells=_A(_O(key=_S, cell=_S, quote=_S)),
         rows=_A(_O(header_row=_A({"type": "integer"}), data_start_row={"type": ["integer", "null"]}, quote=_S)), unclear=_A(_S), confirm={"type": "boolean"}, free=_A(_O(field=_S, quote=_S)))
_says = lambda r: ROLE.get(r["role"], r["role"] or "") + (f"({r['category']}" + (f" · {r['attr_name']}" if r["attr_name"] else "") + ")" if r["category"] else "")  # noqa: E731,E501 — 역할을 말로
_none = lambda s: {k: [] if v["type"] == "array" else False for k, v in s["properties"].items()}  # noqa: E731 — 빈 답(mock — 꼴은 그대로)
path = lambda work: REVIEW / work / FILE                # noqa: E731
#: LLM이 돌려준 이번 컬럼 — 이름 그대로 · 열문자 · 같은 정규화(`namefold.key`)로 하나면 그 이름 · 아니면 그대로(목록 밖으로 걸러진다 — B259 ③)
_name = lambda cols, h: h if h is None or h in cols else (lambda b: b[0] if len(b) == 1 else h)(  # noqa: E731
    [n for n, c in cols.items() if c == str(h).strip().upper() or key(n) == key(h)])
_lc = lambda name, c: f"{name} ({c})" if c else name     # noqa: E731 — 컬럼 이름과 열문자(B259 ③)
_miss = lambda m: [r for r in m["rows"] if r["required"] and (not r["이번 헤더"] or (m.get("빈") or {}).get(r["field"]))]  # noqa: E731 — 확정 조건: 필수가 다 짝 + 빈 칸 없음(B260)
_un = lambda w: w + ("은" if (ord(w[-1]) - 0xAC00) % 28 else "는")  # noqa: E731
#: 저장된 대응표 · 없으면 None(다시 친 길은 사람 줄 · 사람이 고른 헤더만 이어받는다 — B251)
load = lambda work: json.loads(path(work).read_text(encoding="utf-8")) if path(work).is_file() else None                 # noqa: E731
save = lambda m: write_file(path(m["work"]), json.dumps(m, ensure_ascii=False, indent=2, default=store.plain) + "\n")  # noqa: E731
#: 줄 표지 — 필수가 비면 막고 · LLM 제안 · 이름 같음 확인의 확신이 문턱 아래면 확인
_tag = lambda r, th, b=(): ("  ← 필수, 비어 있음" if r["required"] and not r["이번 헤더"] else                                  # noqa: E731
                            f"  ← 필수인데 이번 문서 {len(b)}행이 비어 있다({' · '.join(f'R{x}' for x in b[:3])})" if r["required"] and b else
                            "  ← 확인" if r["근거"] in ("LLM", "이름 같음") and (r["확신"] or 0) < th else "")


def _vals(raw, exp, col, n=3):
    """그 열의 값 예 — 데이터 첫 행부터 빈 칸을 건너뛴 앞 `n`개(병합을 편 칸)."""
    sh = pf.sheet_of(raw, exp)[0] or {}
    cells, d = normalizer.expand_merged(sh), int(exp.get("data_start_row") or 1)
    return [str(v) for v in (cells.get(f"{col}{r}") for r in range(d, int(sh.get("max_row") or 0) + 1)) if str(v or "").strip()][:n]


def _role(field, sc):
    """스키마의 role · category · attr_name(대응표 꼴 그대로) — 스키마 필드 · 공용 블록 필드 · 그 밖(구조)."""
    f = (sc.get("fields") or {}).get(field)
    if f is None:
        blocks = json.loads(paths.blocks().read_text(encoding="utf-8"))
        f = next((b[field] for n, b in blocks.items() if not n.startswith("_") and isinstance(b, dict) and field in b), None)
    f = f or {"role": "구조"}
    return {"role": f.get("role"), "category": f.get("category") or f.get("target_category") or f.get("attach_to_field"), "attr_name": f.get("attr_name")}


def _graph_vals(dt, r, sc, n=3):
    """기존 값의 둘째 자리 — 그 doc_type이 그래프에 이미 만든 값(출처가 그 doc_type 문서 · 읽기만): 대상은 그 카테고리 노드 이름 · 속성은 그 속성 값."""
    docs, cat = tuple(f"{d}#" for d in registry.ingested_docs(dt)), _cat(r, sc)
    lay = catalog.home(cat) if docs and cat and r["role"] in ("entity", "attribute") else None   # 인입된 문서가 있으면 카탈로그가 있다
    mine, out = (lambda pv: any(str(p).startswith(docs) for p in pv or [])), []
    for nd in (x for x in (GraphStore.snapshot(lay).nodes.values() if lay else []) if x.get("category") == cat):
        if r["role"] == "attribute":
            out += [str(a.get("value")) for a in (nd.get("attrs") or {}).get(r["attr_name"] or r["field"]) or [] if mine(a.get("provenance"))]
        elif mine(nd.get("provenance")):
            out.append(nd.get("base_name") or nd["canonical"])
    return list(dict.fromkeys(out))[:n]


def _doc(raw, exp):
    """① 이번 문서의 헤더 · 데이터 행 — 행 사실에서만(기존 헤더 행으로 돌아가지 않는다): 씨앗 = 제목 의심 아닌 행 중 글자 칸(병합을 편)이 가장 많은 첫 행 ·
    그 아래 세로 병합을 가르지 않는 첫 행 → 후보(B240 · 글자 칸 하나인 행이 든 범위는 뺀다) · 둘 이상 · 없음이면 화면에 보인 첫 후보(B259 ①)."""
    sh = pf.sheet_of(raw, exp)[0] or {}
    cells, w, fs = normalizer.expand_merged(sh), sh.get("max_col") or 0, {x["행"]: x for x in pf.row_facts(sh)}
    cov = {r: sum(1 for c in range(1, w + 1) if pf.norm_label(cells.get(f"{pf._col(c)}{r}"))) for r, x in fs.items() if not x["제목 의심"]}
    a = min((r for r, k in cov.items() if k and k == max(cov.values())), default=None)
    mg = [[v for x in str(g).split(":", 1) for v in pf._idx(x)] for g in sh.get("merged") or [] if ":" in str(g)]
    d = a and next(r for r in range(a + 1, 10 ** 6) if not any(m[1] <= r - 1 < m[3] for m in mg))
    c = (pf.header_candidate(raw, {**exp, "header_row": a, "data_start_row": d})[0] if a else None) or {}
    hs = sorted({(a if e >= a else c["start"], e) for e in c["ends"]} | {(c["start"], e) for e in c["ends"] if c["start"] < a <= e},
                key=lambda t: (t[0] != a, t[1] - t[0], t)) if "ends" in c else []
    hs = [t for t in hs if all(fs[r]["글자 칸"] > 1 for r in range(t[0], t[1] + 1))] or hs
    h, d = (c["header_row"], c["data_start_row"]) if "header_row" in c else (hs[0], max(c["data"][0], hs[0][1] + 1)) if hs else ((a, a), d)
    one = "header_row" in c or len(hs) == 1
    return {"header_row": _hr(*h), "data_start_row": d, "후보": [] if one else [_hr(*t) for t in hs], "줄": {} if one else c["rows"]}


def build(vr, sample, raw, prev=None, tag=None):
    """대응표 — ① 이번 문서(읽음 시트 · 헤더 · 데이터 행 — `prev`에 사람이 고른 헤더가 이번에도 서면 그것) ② `prev`의 사람 줄(헤더가 남아 있을 때만 ·
    근거 `tag` · 없으면 버림 줄) ③ 이름 같음(코드) ④ LLM 한 번(남은 열 짝 · 이름 같음 확인) ⑤ 코드 검사(목록 밖 · 겹침은 비움 · 결함 로그) ⑥ 나머지는 안 읽음."""
    near = draft_mod._at(vr["nearest"]["adapter"])
    exp0 = _load(near, "cm_near").ADAPTER.get("expects") or {}
    rs = samples_mod.read_sheet(sample)                                # 등록 입구가 기록한 읽음 시트 · 시트 하나면 None(생략)
    exp = {**{k: v for k, v in exp0.items() if k != "sheet"}, **({"sheet": rs} if rs else {}), "columns": {}}
    dc = _doc(raw, exp)
    if prev and prev.get("헤더 사람") and pf.label_columns(raw, {**exp, "header_row": prev["header_row"]}):
        dc.update({k: prev[k] for k in ("header_row", "data_start_row")})
    exp.update(header_row=dc["header_row"], data_start_row=dc["data_start_row"])
    lab = pf.col_heads(raw, exp) if dc["header_row"] else {}         # {원문 이름: 열문자} 왼쪽부터 · 같은 이름은 각각(B259 ⑥)
    heads = list(lab)
    now = {h: _vals(raw, exp, lab[h]) for h in heads}
    old = (V.pairs(near) or ([], {}))[1]
    sc = json.loads(draft_mod._at(vr["schema"]).read_text(encoding="utf-8"))
    req = exp0.get("required")                                      # 행의 열쇠 — 없으면 대상 역할 필드 · 좌표는 필수가 아니다(B260 ① · 문서 2 §2.3)
    dt, nm = vr["doc_type"], vr["nearest"]["name"]
    ost = _state(dt if nm == "기본" else V.work(dt, nm)) or {}
    oraw = draft_mod.read_sample(ost["samples"][0]) if (ost.get("samples") and Path(ost["samples"][0]).is_file()) else None
    rows = [{**r, "정의": catalog.definition(_cat(r, sc)), "기존 값": _vals(oraw, exp0, c) if oraw and isinstance(c, str) else _graph_vals(dt, r, sc),
             "required": r["role"] != "anchor" and (f in req if req else r["role"] == "entity")}
            for f, c in (exp0.get("columns") or {}).items() for r in [{"field": f, "기존 헤더": next((h for h, x in old.items() if x == f), f), **_role(f, sc),
                                                                     "기존 열": c if isinstance(c, str) else None, "이번 헤더": None, "근거": None, "확신": None, "까닭": ""}]]
    by = {r["field"]: r for r in rows}
    for p in ((prev or {}).get("rows") or []):
        if str(p.get("근거") or "").startswith("사람") and p.get("이번 헤더") and p["field"] in by:
            by[p["field"]].update({"이번 헤더": p["이번 헤더"], "근거": tag or p["근거"], "확신": 1.0} if p["이번 헤더"] in lab else
                                  {"버림": f"← 이전에 고친 '{p['이번 헤더']}'이 이번 문서에 없다"})
    byk = {key(h): h for h in heads if h not in {r["이번 헤더"] for r in rows}}
    for r in (r for r in rows if not r["이번 헤더"] and key(r["기존 헤더"]) in byk):
        r.update({"이번 헤더": byk[key(r["기존 헤더"])], "근거": "이름 같음", "확신": 1.0})
    used = {r["이번 헤더"] for r in rows if r["이번 헤더"]}
    rest, free, same = [r for r in rows if not r["이번 헤더"]], [h for h in heads if h not in used], [r for r in rows if r["근거"] == "이름 같음"]
    ev = {}
    if free or same:
        data = {"기존 열": [{"field": r["field"], "헤더": r["기존 헤더"], "열": r["기존 열"], "역할": _says(r), "정의": r["정의"], "값 예": r["기존 값"]}
                          for r in rest] if free else [], "이번 열": [{"헤더": h, "열": lab[h], "값 예": now[h]} for h in free],
                "확인할 열": [{"field": r["field"], "헤더": r["이번 헤더"], "기존 열": r["기존 열"], "이번 열": lab[r["이번 헤더"]], "역할": _says(r),
                           "정의": r["정의"], "기존 값 예": r["기존 값"], "이번 값 예": now[r["이번 헤더"]]} for r in same]}
        mk = fixtures.FIXTURE_ADAPTERS / f"{vr['work']}@colmap.json"     # mock 답 — 파일의 "say" 밖 · 없으면 빈 답(남은 열은 사람이 채운다)
        ans = gateway.ask("column_map", "column_map", data, SCHEMA,
                          mock=lambda: {k: v for k, v in json.loads(mk.read_text(encoding="utf-8")).items() if k != "say"} if mk.exists() else _none(SCHEMA))
        cut = lambda a: (max(0.0, min(1.0, float(a.get("confidence") or 0))), str(a.get("reason") or "")[:80])  # noqa: E731
        by, seen, bad = {r["field"]: r for r in rest}, {}, []
        for a in (a for a in ans["rows"] if a.get("header") is not None or a.get("field") not in by):
            h, f = _name(lab, a.get("header")), a.get("field")
            if f not in by or h not in free or h in seen:
                bad.append(f"field {f!r}" if f not in by else f"{f} → {h!r}" + (" (헤더 목록 밖)" if h not in free else f" ({seen.get(h)}와 겹침)"))
                _ = by[seen.pop(h)].update({"이번 헤더": None, "근거": None, "확신": None}) if f in by and h in seen and h in free else None
                continue
            seen[h] = f
            by[f].update(dict(zip(("이번 헤더", "근거", "확신", "까닭"), (h, "LLM", *cut(a)))))
        for a in ans["checks"]:                              # 이름 같음 확인 — 짝은 바꾸지 않는다 · 확신 · 까닭만
            r = next((r for r in same if r["field"] == a.get("field")), None)
            _ = r.update(dict(zip(("확신", "까닭"), cut(a)))) if r else bad.append(f"확인 {a.get('field')!r}")
        for a in ans["extra"]:                               # 짝 없는 이번 컬럼의 평가(B253 ②) — 목록 안 · 같은 뜻이면 표의 field
            h, j = _name(lab, a.get("header")), a.get("판단")
            _ = ev.update({h: {"무엇": str(a.get("무엇") or "")[:40], "판단": j, "field": a.get("field") if j == SAME else None}}) \
                if h in free and j in JUDGE and (j != SAME or a.get("field") in {r["field"] for r in rows}) else bad.append(f"평가 {h!r}")
        if bad:
            store.append_defect(f"컬럼 대응 — {vr['work']} LLM 답 버림 {len(bad)}: " + " · ".join(bad[:5]))
    used, sh = {r["이번 헤더"] for r in rows if r["이번 헤더"]}, pf.sheet_of(raw, exp)[0] or {}
    return {"doc_type": dt, "work": vr["work"], "기존": nm, "sheet": rs, "시트": sh.get("name"), "행 수": sh.get("max_row"), **dc,
            "헤더 사람": bool(prev and prev.get("헤더 사람") and dc["header_row"] == prev["header_row"]),
            "rows": rows, "이번 헤더": now, "열": lab, "extra": [{"헤더": h, "처분": SKIP, **ev.get(h, {})} for h in heads if h not in used], "cells": _cells(raw, exp)}


def _cells(raw, exp):
    """문서 정보 칸 — 셀 주소 값의 `expects` 키(`…_cell`)마다 같은 패턴(`…_pattern`)을 이번 문서(읽음 시트)의 헤더 위 행에서 찾는다 · 패턴이 없으면 같은 칸이 비지 않았나."""
    cells, top = (pf.sheet_of(raw, exp)[0] or {}).get("cells") or {}, (pf.span(exp.get("header_row")) or (1, 1))[0]
    def hit(k, v):
        pat = exp.get(k[:-5] + "_pattern") if k.endswith("_cell") else None
        return next((a for a, t in cells.items() if int(re.sub(r"\D", "", a)) < top and t and (re.search(pat, str(t)) if pat else a == v)), None)
    return {k: {"기존": v, "이번": hit(k, v)} for k, v in exp.items() if isinstance(v, str) and _CELL.match(v)}


def screen(m):
    """한 화면 — 「이번 문서」(시트 · 헤더 · 데이터 행 · 컬럼 이름 전부 — 줄을 바꾸고 자르지 않는다 · 헤더 후보) → 기존 컬럼 이름 · 역할 ↔ 이번 컬럼 이름."""
    th, heads, ln, col = matcher.threshold(), [f"{c} {h}" for h, c in m["열"].items()], [""], m["열"]
    for h in heads:
        ln[-1:] = [ln[-1] + " · " + h] if ln[-1] and _screen.w(ln[-1] + h) < 96 else ([ln[-1], h] if ln[-1] else [h])
    hr = pf.rows_text(m["header_row"]) if m["header_row"] else "?"
    out = [f"■ 이번 문서 — 시트 '{m['시트']}' · 헤더 {hr}행 · 데이터 {m['data_start_row'] or '?'}행부터 · 컬럼 {len(heads)}"] + [f"    {x}" for x in ln if x]
    if m["후보"]:
        out.append(f"  헤더 후보 — " + " / ".join(f"{r}행: {t or '(빈 행)'}" for r, t in m["줄"].items()))
    out += [f"■ 컬럼 대응 — 기존 {m['기존']} ↔ 이번 문서",
            f"  {_screen.pad('#', 3)}{_screen.pad('기존 컬럼(열)', 18)}{_screen.pad('역할', 24)}→ {_screen.pad('이번 컬럼(열)', 22)}{_screen.pad('근거', 12)}확신"]
    for i, r in enumerate(m["rows"], 1):
        conf, tag = (f"{r['확신']:.2f}" if r["확신"] is not None else ""), _tag(r, th, (m.get("빈") or {}).get(r["field"]))
        out.append(f"  {_screen.pad(i, 3)}{_screen.pad(_lc(r['기존 헤더'], r['기존 열']), 18)}{_screen.pad(_says(r) + ' · 필수' * r['required'], 24)}→ "
                   f"{_screen.pad(_lc(r['이번 헤더'], col.get(r['이번 헤더'])) if r['이번 헤더'] else f'({NONE})', 22)}{_screen.pad(r['근거'] or '', 12)}{conf}{tag}")
        if "확인" in tag:
            out.append(f"       기존 표본: {' · '.join(r['기존 값'][:2]) or '—'}   이번 표본: {' · '.join(m['이번 헤더'].get(r['이번 헤더']) or [])[:40] or '—'}"
                       + (f"   까닭: {r['까닭']}" if r["까닭"] else ""))
        out += [f"       {r[k]}" for k in ("버림", "주의") if r.get(k)]
    out.append("  이번 문서에만 있는 컬럼(안 읽음으로 둔다):" + ("" if m["extra"] else " 없음"))
    fl = {r["field"]: r["기존 헤더"] for r in m["rows"]}
    for i, e in enumerate(m["extra"]):
        j = f"기존 '{fl.get(e.get('field'))}'과 {SAME}" if e.get("판단") == SAME else "기존 스키마에 없는 새 정보" if e.get("판단") == "새 정보" else e.get("판단")
        out += [f"    {TAGS[i % len(TAGS)]}. {_lc(e['헤더'], col.get(e['헤더']))}" + (f" — {e['무엇']}" if e.get("무엇") else "") + (f" · {j}" if j else "")]
        out += ["       읽으려면 스키마 판(--schema-only)"] if e.get("판단") == "새 정보" else []
    out += [f"  문서 정보 칸: {k} — 기존 {c['기존']} → 이번 {c['이번'] or '못 찾음'}" for k, c in m["cells"].items()]
    miss, hole, ex = [r for r in _miss(m) if not r["이번 헤더"]], [r["기존 헤더"] for r in _miss(m) if r["이번 헤더"]], next((col[e["헤더"]] for e in m["extra"]), "F")
    old = ", ".join(f"{r['기존 헤더']}({r['기존 열'] or '?'})" for r in m["rows"] if not r["이번 헤더"] and not r["required"])
    new = ", ".join(f"{e['헤더']}({col.get(e['헤더'])})" for e in m["extra"])
    out.append((f"  필수가 비어 있다: " + ", ".join(f"{r['기존 헤더']}(기존 {r['기존 열'] or '?'})" for r in miss)
                + f" — 말로 짝지어 준다(예: 「{_un(miss[0]['기존 헤더'])} 이번 {ex}열」) · n = 그만") if miss else
               f"  필수 열에 빈 칸이 있다: {', '.join(hole)} — 칸을 채운 표본으로 다시 치거나 말로(예: 「{_un(hole[0])} 비어도 된다」) · n = 그만" if hole else
               f"  Enter = 이대로 확정 — 짝 {sum(bool(r['이번 헤더']) for r in m['rows'])} / 기존 {len(m['rows'])}" + (f" · 비는 기존 컬럼: {old}" if old else "")
               + (f" · 안 읽는 새 컬럼: {new}" if new else "") + " · 고칠 것이 있으면 말로 · n = 그만")
    return out


def read(m, text):
    """**사람 말 한 줄 → 읽은 것**(B253 ① — LLM 한 번 · 코드는 목록 안인가 · 인용이 말에 있나만 · 쓰기 0) — (읽음 [(갈래, 항목)], 버림 까닭, 못 알아들은 조각, 확정 말)."""
    heads, fs, tg, n = list(m["이번 헤더"]), {r["field"] for r in m["rows"]}, {e["헤더"]: TAGS[i % len(TAGS)] for i, e in enumerate(m["extra"])}, int(m.get("행 수") or 0)
    data = {"사람 말": text, "대응표": [{"번호": i, "field": r["field"], "기존 컬럼": r["기존 헤더"], "기존 열": r["기존 열"], "역할": _says(r),
                                    "이번 컬럼": r["이번 헤더"], "이번 열": m["열"].get(r["이번 헤더"]), "근거": r["근거"]} for i, r in enumerate(m["rows"], 1)],
            "이번 문서 컬럼": [{"열": m["열"][h], "이름": h, "값 예": v} for h, v in m["이번 헤더"].items()],
            "안 읽는 컬럼": [{"기호": tg[e["헤더"]], "이름": e["헤더"], "열": m["열"].get(e["헤더"]), "평가": e.get("판단")} for e in m["extra"]],
            "헤더 후보": [{"행": r, "앞 칸": t} for r, t in m["줄"].items()], "헤더 행": m["header_row"], "데이터 시작 행": m["data_start_row"],
            "문서 정보 칸": [{"키": k, **c} for k, c in m["cells"].items()]}
    mk = fixtures.FIXTURE_ADAPTERS / f"{m['work']}@colmap.json"     # mock 답 — 그 파일의 "say"(말 → 답) · 없으면 못 알아들음
    a = gateway.ask("column_say", "column_say", data, SAY, mock=lambda: (json.loads(mk.read_text(encoding="utf-8")) if mk.exists() else {}).get("say", {}).get(text) or _none(SAY))
    ok, drop, taken = [], [], set()
    for kind, xs in (("c", a["changes"]), ("s", a["skip"]), ("r", a["rows"]), ("k", a["cells"]), ("f", a["free"])):
        for x in ({**x, "header": _name(m["열"], x["header"])} if "header" in x else x for x in xs):
            h, hr, q = x.get("header"), [int(v) for v in x.get("header_row") or []][:2], str(x.get("quote") or "")
            why = (f"'{x.get('field')}' — 대응표에 없는 줄" if kind in "cf" and x.get("field") not in fs else
                   f"'{h}' — 이 문서의 컬럼 목록 밖" if kind in "cs" and (h is not None or kind == "s") and h not in heads else
                   f"'{h}' — 두 줄에 같은 컬럼" if kind == "c" and h is not None and h in taken else
                   f"헤더 {hr} — 후보도 표본 행 범위도 아니다" if kind == "r" and not (hr and (_hr(hr[0], hr[-1]) in m["후보"] or 1 <= hr[0] <= hr[-1] <= n)) else
                   f"'{x.get('key')}' — 문서 정보 칸 밖" if kind == "k" and not (x.get("key") in m["cells"] and _CELL.match(str(x.get("cell")))) else
                   f"인용 「{q}」이 말에 없다" if not q or q not in text else "")
            taken |= {h} if kind == "c" and not why else set()
            _ = drop.append(why) if why else ok.append((kind, {**x, "header_row": hr} if kind == "r" else x))
    return ok, drop, [str(u) for u in a["unclear"]] or ([] if ok or drop or a["confirm"] else [text]), a["confirm"]


def echo(m, ok):
    """되보임 한 줄 — 「이렇게 읽었다 — 14 관리항목 ← '점검 내용'(「…」) · 가. 비고 → 안 읽음 · 헤더 3~4행」."""
    no, tg = {r["field"]: (i, r["기존 헤더"]) for i, r in enumerate(m["rows"], 1)}, {e["헤더"]: TAGS[i % len(TAGS)] for i, e in enumerate(m["extra"])}
    one = {"c": lambda x: "{} {} ← ".format(*no[x["field"]]) + (f"'{x['header']}'" if x["header"] else NONE),
           "s": lambda x: (f"{tg[x['header']]}. " if x["header"] in tg else "") + f"{x['header']} → {SKIP}",
           "r": lambda x: f"헤더 {pf.rows_text(_hr(x['header_row'][0], x['header_row'][-1]))}행" + (f" · 데이터 {x['data_start_row']}행부터" if x["data_start_row"] else ""),
           "k": lambda x: f"{x['key']} → {x['cell']}", "f": lambda x: "{} {} → 비어도 됨".format(*no[x["field"]])}
    return "   이렇게 읽었다 — " + " · ".join(f"{one[k](x)}(「{x['quote']}」)" for k, x in ok)


def apply(m, ok):
    """읽은 것을 대응표에 — 고친 줄의 근거는 「사람」 · 헤더 · 데이터 행이 바뀌면 `다시`(같은 자리에서 다시 만든다) · 안 읽음 목록 다시."""
    for k, x in ok:
        if k in "cs":
            _ = [r.update({"이번 헤더": None, "근거": None, "확신": None}) for r in m["rows"] if x["header"] and r["이번 헤더"] == x["header"]]
        if k == "c":
            next(r for r in m["rows"] if r["field"] == x["field"]).update({"이번 헤더": x["header"], "근거": "사람" if x["header"] else None,
                                                                         "확신": 1.0 if x["header"] else None, "주의": None, "버림": None})
        elif k == "r":
            s, e = x["header_row"][0], x["header_row"][-1]
            new = {"header_row": _hr(s, e), "data_start_row": x["data_start_row"] if (x["data_start_row"] or 0) > e else max(int(m["data_start_row"] or 0), e + 1)}
            m["다시"] = m.get("다시") or any(m[q] != v for q, v in new.items())
            m.update(new, **{"헤더 사람": True})
        elif k == "k":
            m["cells"][x["key"]]["이번"] = x["cell"]
        elif k == "f":                                    # 이번 변형에 한해 필수를 푼다(B260 ②)
            next(r for r in m["rows"] if r["field"] == x["field"]).update({"required": False, "근거": "사람"})
    was, used = {e["헤더"]: e for e in m["extra"]}, {r["이번 헤더"] for r in m["rows"]}     # 안 읽음 목록 다시(평가는 이어간다 · 참고만 — B259 ①)
    m["extra"] = [was.get(h, {"헤더": h, "처분": SKIP}) for h in m["이번 헤더"] if h not in used]


def _confirm(m, remake, blank=lambda m: m.get("빈")):
    """화면 고리 — True(확정) · 정수(끝 rc) · **확정 조건은 필수 컬럼이 다 짝지어짐 하나**(B259 ① — 비면 Enter에도 닫히지 않는다 · 비대화형은
    사람이 보지 않았으니 「← 확인」 · 관문 주의도 0일 때만) · 고칠 것은 말로(`read` → 되보임 → Enter = 적용) · n = 그만(대응표 파일은 남는다) ·
    관문 주의 줄이 있으면 Enter가 그 필드를 비우고 다시(필수는 비울 수 없다)."""
    need = _screen.need("register.variant", "컬럼 대응", doc_type=m["work"])
    while True:
        print("\n".join(screen(m.update(빈=blank(m)) or m)))           # 필수 열의 빈 칸은 화면마다 다시 센다(B260 ②)
        miss, warn = _miss(m), [r for r in m["rows"] if r.get("주의")]
        if not _screen.interactive():
            chk = sum("확인" in _tag(r, matcher.threshold()) for r in m["rows"]) + len(warn)
            if not (miss or chk):
                return True
            return print(f"   확정 조건 — 필수 {sum(r['required'] for r in m['rows'])}개 중 {sum(r['required'] and bool(r['이번 헤더']) for r in m['rows'])}개 짝"
                         + (f"(비어 있음: {', '.join(r['기존 헤더'] for r in miss)})" if miss else "") + (f" · 확인 {chk}줄" if chk else "")
                         + f" · 대응표 {paths.show(path(m['work']))}\n   ▶ 다음 줄 — 같은 명령을 터미널에서 다시 치고 Enter로 확정한다 · 또는 --io json 통로로 답한다") or 1
        a = _screen.answer("   고칠 것을 말로 > ", "text", eof=None, need=need)
        if a is None or a.lower() == "n":
            print(f"   그만 — 대응표 {paths.show(path(m['work']))}는 남는다 · 같은 명령을 다시 치면 사람 줄을 이어받는다")
            return 1 if a is None else 0
        go = not a
        while a:                                          # 말 → LLM이 읽음 → 되보임 → Enter = 적용 · 다른 말 = 다시 말하기
            ok, drop, odd, yes = read(m, a)
            print("\n".join([echo(m, ok) if ok else "   이렇게 읽었다 — 고칠 것 없음" + (" · 확정" if yes else "")] + [f"   버림 — {d}" for d in drop]
                            + [f"   못 알아들은 조각: '{u}'" for u in odd]))
            a, go = (_screen.answer("   Enter = 적용 · 다시 말하기 > ", "text", eof=None, need=need), False) if ok else ("", yes)
            if ok and a == "":
                apply(m, ok)
                _ = m.update(remake(m)) if m.pop("다시", None) else None
                save(m)
        if go and any(r["required"] for r in warn):        # 관문 주의(G4L) — Enter는 그 필드를 비우고 다시 · 필수는 비울 수 없다
            print("   " + ", ".join(r["기존 헤더"] for r in warn if r["required"]) + "은 필수라 비울 수 없다 — 말로 다른 열을 짝지어 준다")
            continue
        _ = [r.update({"이번 헤더": None, "근거": None, "확신": None, "주의": None}) for r in warn] + [apply(m, []), save(m)] if go and warn else None
        if go and not miss:
            return True


def _src(m, vr):
    """조립될 읽기 코드 — 가장 가까운 변형의 사본 + 채움 구획(읽음 시트 · 헤더 · 데이터 행 · columns · 필수 = 대응표의 필수 줄 그대로(B260 ①) · 문서 정보 칸)."""
    m["columns"] = {r["field"]: m["열"][r["이번 헤더"]] for r in m["rows"] if r["이번 헤더"]}
    body = {**({"sheet": m["sheet"]} if m["sheet"] else {}), "header_row": m["header_row"], "data_start_row": m["data_start_row"], "columns": m["columns"],
            "required": [r["field"] for r in m["rows"] if r["required"]], **{k: c["이번"] for k, c in m["cells"].items() if c["이번"]}}
    return (draft_mod._at(vr["nearest"]["adapter"]).read_text(encoding="utf-8").split(gate._FILLED_MARK)[0].split(V._ENF)[0].split(MARK)[0].rstrip("\n")
            + "\n\n" + MARK + "\n" + ("" if m["sheet"] else 'ADAPTER["expects"].pop("sheet", None)\n') + "".join(f"ADAPTER[\"expects\"][{k!r}] = {v!r}\n" for k, v in body.items()))


def _blanks(src, raw):
    """{field: [빈 행]} — 조립될 읽기 코드 그대로(병합 · 상동 · 이어받기 — 관문과 같은 수)를 필수 없이 · 코드가 늘 요구하는 필드는 실패 행을 비워 다시(B260)."""
    out, raw, ns = {}, json.loads(json.dumps(raw, ensure_ascii=False, default=str)), {}
    with suppress(Exception):
        exec(compile(src + 'ADAPTER["expects"]["required"] = []\n', "<컬럼 대응표>", "exec"), ns)
        for _ in range(sum(int(s.get("max_row") or 0) for s in raw.get("sheets") or []) + 1):
            try:
                _ = [out.setdefault(f, []).append(int(re.search(r"R(\d+)", x["source_locator"])[1])) for x in ns["extract"](raw) for f, v in x.items() if v == ""]
                break
            except ValueError as e:
                g = re.search(r"row (\d+): 필수 결측 \[([^\]]*)\]", str(e))     # 없으면 TypeError — 그만
                _ = [out.setdefault(f, []).append(int(g[1])) for f in re.findall(r"'([^']+)'", g[2])]
                _ = [s.update(cells={a: v for a, v in (s.get("cells") or {}).items() if int(re.sub(r"\D", "", a)) != int(g[1])}) for s in raw.get("sheets") or []]
    return {f: sorted(set(r)) for f, r in out.items()}


def assemble(m, vr, raw):
    """어댑터 조립 — `_src` 그대로 · 안 읽음 · 스키마는 등록 판 그대로."""
    write_file(ad := REVIEW / m["work"] / "adapter.py", _src(m, vr))
    V._keep(m["work"], "unmappable", [{"field": m["열"][e["헤더"]], "kind": "excluded", "reason": f"컬럼 대응표 — 안 읽음 ({e['헤더']})"} for e in m["extra"]])
    save(m)
    return V.settle(m["work"], ad)


def run(vr, samples, layer, pkg):
    """변형 등록 — 이번 문서를 매번 다시 읽은 대응표(저장된 표는 사람 줄 · 사람 헤더만 — 「사람(이전)」) → 한 화면 → 조립 → 기계 관문 · FAIL은 같은 화면."""
    work, raw = vr["work"], draft_mod.read_sample(samples[0])
    m = build(vr, samples[0], raw, prev=load(work), tag="사람(이전)")
    remake = lambda p: build(vr, samples[0], raw, prev=p)             # noqa: E731 — 같은 자리에서 헤더를 고친 길(근거 그대로)
    save(m)
    while True:
        if (ok := _confirm(m, remake, lambda m: _blanks(_src(m, vr), raw))) is not True:
            return ok
        ad, sc = assemble(m, vr, raw)
        st = {"doc_type": work, "layer": layer, "samples": [str(s) for s in samples], "hint": pkg["human"]["hint"], "adapter": str(draft_mod._rel(ad)),
              "schema": str(draft_mod._rel(sc)), "revision": 0, "instructions": [], "revise_of": None}
        _save_state(work, st)
        if gate.machine_gate(work, st, samples, pkg, fix=False) == "PASS":
            return gate._finish_generate(work, st, samples, pkg, verdict="PASS")
        fails = gate.fail_lines(st.get("harness_out") or "")
        g4l = [re.search(r"attribute 열 '([^']+)'.*?값이 갈리는 대상 (\d+) / 잴 수 있는 대상 (\d+)", s) for d in (x[2] for x in fails if x[0] == "G4L")
               for s in d.split(" ‖ ")]
        for g, r in ((g, r) for g in filter(None, g4l) for r in m["rows"] if r["field"] == g[1]):
            r["주의"] = f"← 이번 컬럼 '{r['이번 헤더']}'은 한 대상에 값이 여럿(대상 {g[3]}개 중 {g[2]}) — 대응이 맞나?"
        if not any(g4l):                                 # 그 밖의 FAIL — 전부 · 자르지 않고 · 같은 예외는 「같은 원인」(B260 ③)
            seen = {}
            for code, label, detail in fails or [("", "판정 줄 없음", "")]:
                k = (re.search(r"\w+Error: ([^\n{—]+)", detail) or re.search(r"\] ([^\n{]+)", detail) or [detail, detail])[1].strip()
                _ = print(f"   관문 FAIL — {code} {label}" + (f" — 같은 원인({seen[k]})" if k in seen else f": {detail}" if detail else "")) or seen.setdefault(k, code)
            h = re.search(r"자기완결 실패 row (\d+): 필수 결측 \['([^']+)'", " ".join(x[2] for x in fails))
            r, b = (next((r for r in m["rows"] if r["field"] == h[2]), {"기존 헤더": h[2], "required": False}), _blanks(_src(m, vr), raw).get(h[2]) or [int(h[1])]) if h else (0, 0)
            print(f"   이번 문서 R{b[0]} 등 {len(b)}행에서 '{r['기존 헤더']}'({h[2]})이 비어 멈췄다 — " + (f"말로 「{_un(r['기존 헤더'])} 비어도 된다」 · n = 그만" if r["required"] else
                  "이 양식의 읽기 코드가 그 필드를 늘 요구한다 · 표본의 그 칸을 채우고 같은 명령을 다시 친다") if h else "   대응표를 말로 고친다 · n = 그만")
            if not _screen.interactive() or (h and not r["required"]):
                return 1
        save(m)
