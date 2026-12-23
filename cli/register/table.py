# -*- coding: utf-8 -*-
"""칸 1.4 — **표 등록 한 흐름**(B265): 표본 → ① 행 찾기(LLM · `table_rows` — 적힌 그대로의 행에서 헤더 · 데이터 행) → ② 열 맞추기
(LLM · `table_map` — ①의 헤더와 데이터 행으로 만든 재료 · B269 · 재료는 `samples.py`) → ③ 검사(코드) → ④ 한 화면(사람 말 → ①) → ⑤ 확정(승인자 이름 · `registry/maps/<doc_type>/<이름>.json` + 새 doc_type이면 스키마).

새 doc_type · 같은 종류 다른 양식 · 같은 양식 새 판이 같은 명령이다(`register generate <dt> <층> <표본>`): 기존 대응표와 헤더가
같으면 그 대응표를 지금 대응표로 보이고 · 다르면 새 대응표 · 스키마가 없으면 판단이 필드 초안까지 낸다.
LLM은 사람의 말을 읽고 대응표를 낸다 · 코드는 대조하고 적용한다 · 승인자 없이 등재하지 않는다.
이행(`register migrate`)도 여기 산다 — 옛 표 어댑터를 같은 읽기의 대응표로 바꾼다(같지 않으면 목록).
"""
from __future__ import annotations

import datetime
import difflib
import json
import re
from pathlib import Path

from cli import _screen
from core import paths
from core.llm import gateway
from core.state import fixtures, registry, store
from core.state.bootstrap import coord_layer
from cli.sheet_screen import sheet_name
from cli.register.samples import (FIELD_KEYS, LOOKS, REVISE, REVISE_EDGES, STRUCT, Sheet, _flat, _t, clues, materials, review_samples,
                                  rows_input, vocab)
from parser import normalizer, preflight, table_read, tagger
from parser.namefold import key
from parser.reader import read

ROWS = "table_rows"
POINT = "table_map"
ROLES = ("anchor", "entity", "attribute", "content", "meta")
SKIP, UNSURE = "읽지 않음", "모르겠음"      # 필드가 없는 열의 답 둘 — 까닭과 함께(B269)
REMOVED = "B265에서 지웠다 — 필요하면 허브에 요청"
OLD_LIST = "old_reading.json"          # 이행 목록 — `registry/maps/` 아래(옛 읽기에 남은 어댑터)

_S = {"type": "string"}
_I = {"type": "integer"}
_B = {"type": "boolean"}


def _obj(props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


SAID = {"type": "array", "items": _obj({"quote": _S, "done": _B, "why": _S})}
ROWS_SCHEMA = _obj({
    "more": _B,
    "header": _obj({"from": _I, "to": _I, "quote": _S}),
    "data": _obj({"start": _I, "end": _I, "skip": {"type": "array", "items": _I}, "quote": _S}),
    "said": SAID,
})
SCHEMA = _obj({
    "columns": {"type": "array", "items": _obj({"col": _S, "field": _S, "quote": _S})},
    "unread": {"type": "array", "items": _obj({"col": _S, "state": {"type": "string", "enum": [SKIP, UNSURE]}, "why": _S})},
    "blank": {"type": "array", "items": _obj({"field": _S, "meaning": {"type": "string", "enum": list(table_read.MEANINGS)},
                                              "quote": _S, "approve": _S})},
    "multi": {"type": "array", "items": _S},
    "context_key": _S,
    "fields": {"type": "array", "items": _obj({"name": _S, "role": {"type": "string", "enum": list(ROLES)}, "category": _S,
                                               "attach_to_field": _S, "attr_name": _S, "target_category": _S,
                                               "target_layer": _S, "optional": _B, "contextual": _B})},
    "edges": {"type": "array", "items": _obj({"from": _S, "relation": _S, "to": _S, "optional": _B})},
    "said": SAID,
})


# ================================================================ ① 행 찾기 · ② 열 맞추기
def judge_rows(dt, s, *, looks=1, now=None, said=None, why=None):
    """① — 적힌 그대로의 행에서 헤더 · 데이터 행 · 돌려주는 것 `(답, 아직 안 보인 행이 있나)`."""
    page, left = rows_input(s, looks)
    data = {"표본": page, "지금 행": now and {k: now[k] for k in ("header", "data")}, "사람 말": said or [], "앞 답의 어긋남": why or []}
    return gateway.ask(ROWS, ROWS, data, ROWS_SCHEMA, mock=lambda: _mock_rows(s, now)), left


def judge(dt, mats, *, now=None, said=None, why=None):
    """② — ①의 헤더로 만든 재료에서 열 → 필드 · 빈 칸의 뜻."""
    data = {"표본": mats, "지금 대응표": now, "사람 말": said or [], "앞 답의 어긋남": why or []}
    mk = fixtures.ROOT_DIR / "fixtures" / "table_map" / f"{dt}.json"      # mock 답(있으면) — 없으면 아래 규칙
    return gateway.ask(POINT, POINT, data, SCHEMA, mock=lambda: _mock_map(mats, now, mk))


def _mock_rows(s, now):
    """mock 답 — 지금 행 그대로 · 처음이면 적힌 칸이 가장 많은 첫 행이 헤더(mock은 판단하지 않는다 — 사람이 고친다)."""
    if now:
        return {"more": False, "header": now["header"], "data": now["data"], "said": []}
    head = max(range(1, s.R + 1), key=lambda r: (sum(bool(s.own(c, r)) for c in s.cols), -r), default=1)
    return {"more": False, "header": {"from": head, "to": head, "quote": next((s.own(c, head) for c in s.cols if s.own(c, head)), "")},
            "data": {"start": head + 1, "end": max((r for r in range(1, s.R + 1) if s.filled(r)), default=head + 1), "skip": [], "quote": ""}, "said": []}


NONE = {"columns": [], "unread": [], "blank": [], "multi": [], "context_key": "", "fields": [], "edges": [], "said": []}


def _mock_map(mats, now, mk):
    """mock 답 — 픽스처 답이 있으면 그것 · 없으면 지금 대응표 그대로 · 처음이면 헤더 이름이 필드 이름과 같은 열만 · `--revise`면 지금
    스키마를 그대로 다시 낸다(mock은 판단하지 않는다)."""
    names = {key(x["필드"]): x["필드"] for x in mats.get("스키마") or mats.get(REVISE) or []} | {key(f): f for f in STRUCT}
    ans = json.loads(mk.read_text(encoding="utf-8")) if mk and mk.exists() else \
        {k: v for k, v in as_answer(now).items() if k in NONE} if now else \
        {**NONE, "columns": [{"col": c["열"], "field": names.get(key(c["이름"]), ""), "quote": c["이름"]} for c in mats["열"]]}
    if REVISE in mats and not ans["fields"]:
        blank = {k: (False if k in ("optional", "contextual") else "") for k in FIELD_KEYS}      # 답 꼴은 키 전부
        ans = {**ans, "fields": [{"name": x["필드"], **blank, **{k: x[k] for k in FIELD_KEYS if k in x}} for x in mats[REVISE]],
               "edges": [{"optional": False, **e} for e in mats.get(REVISE_EDGES) or []]}
    return ans


def as_answer(m):
    """대응표 → 답 꼴(지금 대응표를 판단에 건넬 때 · mock)."""
    hr = preflight.span(m.get("header_row")) or (1, 1)
    q = {x.get("what"): x.get("quote") for x in m.get("evidence") or []}
    return {"header": {"from": hr[0], "to": hr[1], "quote": q.get("header", "")},
            "data": {"start": m.get("data_start_row"), **m["sample_rows"], "quote": q.get("data", "")},
            "columns": [{"col": c, "field": f, "quote": q.get(f"col {c}", "")} for c, fs in (m.get("columns") or {}).items()
                        for f in (fs or [""])],
            "blank": [{"field": f, "meaning": v, "quote": q.get(f"blank {f}", ""),
                       "approve": ((m.get("approved_blank") or {}).get(f) or {}).get("quote", "")} for f, v in (m.get("blank") or {}).items()],
            "multi": list(m.get("multi_value_fields") or []), "context_key": m.get("context_key") or "",
            "unread": list(m.get("unread") or []), "fields": [], "edges": [], "said": []}


def at_sample(m, s):
    """지금 대응표를 **이 표본의 행 번호로** — 끝 행 · 건너뛸 행을 꼴로 다시 찾는다(꼴 기록이 없는 옛 대응표는 적힌 번호 그대로 · B267)."""
    if "tail_shape" in m:
        data, _tail, skip = table_read.cut(m, s.raw)
        end = data[-1][0] if data else s.R
    else:
        end, skip = min(int(m.get("data_end_row") or s.R), s.R), [r for r in m.get("skip_rows") or [] if r <= s.R]
    return {**{k: v for k, v in m.items() if k not in ("data_end_row", "skip_rows")}, "sample_rows": {"end": end, "skip": skip}}


# ================================================================ 답 → 대응표
def rows_ok(ans, s):
    """헤더 · 데이터 행 번호가 표 안에서 차례인가 — 아니면 대응표를 세우지 않는다(막음 줄만 보인다 · B267)."""
    return 1 <= ans["header"]["from"] <= ans["header"]["to"] < ans["data"]["start"] <= ans["data"]["end"] <= s.R


def to_map(ans, s, dt, name, *, prev=None, words=()):
    hf, ht = int(ans["header"]["from"]), int(ans["header"]["to"])
    hr = hf if hf == ht else [hf, ht]
    cols, unsure = {c: [] for c in s.cols}, {x["col"] for x in ans["unread"] if x["state"] == UNSURE}
    for x in ans["columns"]:
        if x["col"] in cols and x["col"] not in unsure and x["field"] and x["field"] not in cols[x["col"]]:
            cols[x["col"]].append(x["field"])
    blank = {x["field"]: x["meaning"] for x in ans["blank"] if x["field"]}
    said = " ".join(words)
    keep = (prev or {}).get("approved_blank") or {}
    ok = {x["field"]: {"quote": x["approve"], "said": said} for x in ans["blank"]
          if x["meaning"] == table_read.CARRY and x["approve"] and x["approve"] in said}
    ok.update({f: v for f, v in keep.items() if blank.get(f) == table_read.CARRY and f not in ok})
    m = {"form": table_read.FORM, "doc_type": dt, "name": name, "map_version": int((prev or {}).get("map_version", 0)) + (1 if prev else 1),
         "payload_kind": "table", "sheet": s.bind, "header_row": hr,
         "header_labels": preflight.header_labels(s.raw, hr), "data_start_row": int(ans["data"]["start"]),
         "sample_rows": {"end": int(ans["data"]["end"]), "skip": sorted(set(int(r) for r in ans["data"]["skip"]))}, "columns": cols, "blank": blank, "approved_blank": ok,
         "multi_value_fields": [f for f in ans["multi"] if f], "multi_value_seps": list(normalizer.DEFAULT_SEPS),
         "multi_value_groups": list((prev or {}).get("multi_value_groups") or []), "context_key": ans.get("context_key") or "",
         "int_fields": list((prev or {}).get("int_fields") or []), "doc_info": (prev or {}).get("doc_info") or {},
         "evidence": [{"what": "header", "quote": ans["header"]["quote"]}, {"what": "data", "quote": ans["data"]["quote"]}]
                     + [{"what": f"col {x['col']}", "quote": x["quote"]} for x in ans["columns"]]
                     + [{"what": f"blank {x['field']}", "quote": x["quote"]} for x in ans["blank"]]
                     + [{"what": "사람 말", "quote": w} for w in words],
         "prompt_version": gateway.prompt_version(POINT)}
    m.update(table_read.shapes(m, s.raw, **m["sample_rows"]))
    m["blank_rate"] = table_read.blank_rates(m, s.raw)
    return m


def draft_schema(ans, dt, layer):
    fields = {}
    for x in ans["fields"]:
        spec = {"role": x["role"]}
        for k in ("category", "attach_to_field", "attr_name", "target_category", "target_layer"):
            if x.get(k):
                spec[k] = x[k]
        for k in ("optional", "contextual"):
            if x.get(k):
                spec[k] = True
        fields[x["name"]] = spec
    edges = [{"from": e["from"], "relation": e["relation"], "to": e["to"], **({"optional": True} if e.get("optional") else {})}
             for e in ans["edges"]]
    return {"doc_type": dt, "schema_version": 1, "layer": layer, "use_blocks": ["common_core", "process_coord"],
            "fields": fields, "edges": edges}


# ================================================================ ③ 검사
def problems(ans, s, schema, layer):
    """②의 어긋남 `[(자리, 까닭, 가까운 후보)]` — 인용이 칸에 · 열 · 필드가 목록 안 · 스키마 계약."""
    out, hr = [], ans["header"]["to"]
    names = set((schema.get("fields") or {}) if schema else ()) | set(STRUCT)
    out += [(f"{x['col']}열", f"열 '{x['col']}'가 표에 없다({s.cols[0]}~{s.cols[-1]})", "") for x in ans["unread"] if x["col"] not in s.cols]
    for x in ans["columns"]:
        c, f = x["col"], x["field"]
        if c not in s.cols:
            out.append((f"{c}열", f"열 '{c}'가 표에 없다({s.cols[0]}~{s.cols[-1]})", near_col(s, x["quote"] or f, hr)))
        elif f and f not in names:
            out.append((f"{c}열", f"필드 '{f}'가 목록에 없다", near(f, names)))
        elif x["quote"] and not s.has(x["quote"], cols=[c]):
            out.append((f"{c}열", f"인용 {x['quote']!r}이 {c}열에 없다", near_col(s, x["quote"], hr)))
    mapped = {x["field"] for x in ans["columns"] if x["field"]}
    out += [(f"빈 칸 '{x['field']}'", "열 처분에 없는 필드", near(x["field"], mapped)) for x in ans["blank"]
            if x["field"] and x["field"] not in mapped]
    out += [(f"복수값 '{f}'", "열 처분에 없는 필드", near(f, mapped)) for f in ans["multi"] if f and f not in mapped]
    if schema:
        out += _contract(schema, layer)
    return out


def rows_problems(ans, s):
    """①의 어긋남 — 헤더 · 데이터 행이 표 안에서 차례 · 인용이 그 행에."""
    out = []
    if ans["more"]:
        return [("헤더", "헤더를 찾지 못했다 — 말로 알려 준다(예: 「헤더는 12행」)", "")]
    hf, ht, st, en = ans["header"]["from"], ans["header"]["to"], ans["data"]["start"], ans["data"]["end"]
    if not rows_ok(ans, s):
        out.append(("행", f"헤더 {hf}~{ht} · 데이터 {st}~{en}이 표 1~{s.R}행 안에서 차례가 아니다", ""))
    elif not s.has(ans["header"]["quote"], rows=range(hf, ht + 1)):
        out.append(("헤더", f"인용 {ans['header']['quote']!r}이 헤더 {hf}~{ht}행에 없다", ""))
    elif ans["data"]["quote"] and not s.has(ans["data"]["quote"], rows=range(st, en + 1)):
        out.append(("데이터", f"인용 {ans['data']['quote']!r}이 데이터 {st}~{en}행에 없다", ""))
    out += [("데이터", f"건너뛸 행 {r}이 데이터 밖", "") for r in ans["data"]["skip"] if not st <= r <= en]
    return out


def _contract(schema, layer):
    """스키마 계약 — 역할 · 카테고리 · 관계(층 어휘) · 참조(필드 · `@좌표`)."""
    out, fs = [], schema.get("fields") or {}
    voc = vocab(layer)
    cats, rels = set(voc["카테고리"]), {p["rel"] for p in voc["관계 패턴"]}
    for f, spec in fs.items():
        if spec.get("role") not in ROLES:
            out.append((f"필드 '{f}'", f"역할 {spec.get('role')!r}이 닫힌 다섯 밖", ""))
        if spec.get("role") == "entity" and spec.get("category") not in cats and not spec.get("target_layer"):
            out.append((f"필드 '{f}'", f"카테고리 {spec.get('category')!r}이 층 어휘 밖", near(spec.get("category") or "", cats)))
        if spec.get("role") in ("attribute", "content") and spec.get("attach_to_field") not in fs:
            out.append((f"필드 '{f}'", f"붙을 필드 {spec.get('attach_to_field')!r}이 없다", near(spec.get("attach_to_field") or "", fs)))
    for e in schema.get("edges") or []:
        for side in ("from", "to"):
            v = str(e.get(side) or "")
            if v.lstrip("@") not in fs and v.lstrip("@") not in STRUCT:
                out.append((f"관계 {e.get('from')}→{e.get('to')}", f"{side} {v!r}이 필드가 아니다", near(v, fs)))
        if e.get("relation") not in rels:
            out.append((f"관계 {e.get('from')}→{e.get('to')}", f"관계 {e.get('relation')!r}이 층 관계 패턴 밖", near(e.get("relation") or "", rels)))
    return out


def kit(m, schema, sample):
    """**스키마 · 내용 검사**(관문 그대로 — `kit/run_adapter.py`) — 그 대응표 · 스키마로 표본을 돌려 FAIL 줄만 `[(자리, 까닭, "")]`."""
    import tempfile
    from cli.register.gate import fail_lines, harness
    with tempfile.TemporaryDirectory(prefix="table_map_") as td:
        mp, sp = Path(td) / f"{m['name']}.json", Path(td) / "schema.json"
        _write(mp, m)
        _write(sp, schema)
        _ok, out = harness(mp, sp, [sample])
    return [(f"관문 {c or ''}".strip(), (lab + (f" — {det}" if det else ""))[:300], "") for c, lab, det in fail_lines(out)]


def readback(m, s, schema):
    """**선언대로 읽혔나** — 그 대응표로 표본을 읽어 판단과 대조한다(필드마다 값 · 필수 필드의 열 · 조각 0)."""
    out = []
    try:
        recs = [table_read.seen(r) for r in table_read.read(m, s.raw, guard=False)]
    except Exception as e:                         # 읽기 자체가 서지 않는다 — 까닭 그대로
        return [("읽기", f"{type(e).__name__}: {e}", "")]
    if not recs:
        out.append(("읽기", f"데이터 {m['data_start_row']}~{m['sample_rows']['end']}행에서 조각 0", ""))
    fs = table_read.fields_of(m)
    have = {c: sum(1 for _r, vs in table_read.rows(m, s.raw) if vs[c]) for c in s.cols}
    for f, cs in fs.items():
        if recs and sum(have[c] for c in cs) and not any(str(r.get(f) or "") for r in recs):
            out.append((f"필드 '{f}'", f"{'·'.join(cs)}열에 값 {sum(have[c] for c in cs)}칸인데 읽은 값 0", ""))
    for f, spec in ((schema or {}).get("fields") or {}).items():
        if not spec.get("optional") and f not in fs:
            out.append((f"필드 '{f}'", "필수 필드인데 열 처분에 없다", near_col(s, f, preflight.span(m["header_row"])[1])))
    return out


def near(q, pool):
    pool = [str(p) for p in pool if p]
    k = {key(p): p for p in pool}
    hit = [k[key(q)]] if key(q) in k else difflib.get_close_matches(str(q), pool, n=2, cutoff=0.4)
    return " · ".join(repr(h) for h in hit)


def near_col(s, q, hr):
    """가까운 열 — 헤더 행의 글자가 인용을 품거나 비슷한 열(둘까지)."""
    q = str(q or "").strip()
    heads = {c: s.t(c, hr) for c in s.cols if s.t(c, hr)}
    hit = [c for c, h in heads.items() if q and (q in h or h in q)]
    hit += [c for x in difflib.get_close_matches(q, list(heads.values()), n=2, cutoff=0.4) for c, h in heads.items() if h == x]
    return " · ".join(f"{c}열 {heads[c]!r}" for c in list(dict.fromkeys(hit))[:2])


# ================================================================ ④ 화면
def rows(m, s, bad, note=None):
    """열마다 한 줄 `(열, 헤더, 값 예, 필드, 근거, 빈 칸, 표지, 층)` — 층: 막음 · 확인 · 참고 · `note`는 필드 없는 열의 답 · 사람이 정한 열 · 필드의 단서."""
    note, marks = note or {}, {}
    for r in table_read.read({**m, "approved_blank": {**{f: 1 for f in m.get("blank") or {}}}}, s.raw, guard=False):
        for f, c in (r.get(table_read.MARK) or {}).items():
            marks.setdefault(f, []).append(c)
    data, names = table_read.rows(m, s.raw), preflight.merged_names(s.sh, m["header_row"])
    left = {x["col"]: x for x in note.get("unread") or []}
    out = []
    for c in s.cols:
        fs, head = m["columns"].get(c) or [], names.get(c) or "(헤더 없음)"
        ex = next((_flat(vs[c]) for _r, vs in data if vs[c] and vs[c] not in normalizer.DITTO), "")
        old = {key(h) for f in fs for h in (note.get("clue") or {}).get(f, {}).get("기존 헤더") or []}
        why = "" if not fs else "사람" if c in note.get("human", ()) else "기존 헤더 같음" if key(head) in old else "LLM"
        bl, kind = [], "참고"
        for x in fs:
            mean = (m.get("blank") or {}).get(x)
            n0 = sum(1 for _r, vs in data if not vs[c])
            dit = sum(1 for _r, vs in data if vs[c] in normalizer.DITTO)
            if mean == table_read.CARRY:
                n = len(marks.get(x, [])) - dit
                ok = x in (m.get("approved_blank") or {})
                bl.append(f"연속 {n}" + (" — 승인" if ok else " — 승인 필요"))
                kind = kind if ok else "확인"
            elif mean and n0:
                bl.append(f"{mean} {n0}")
                kind = "확인" if mean == table_read.MUST and kind == "참고" else kind
            if dit:
                bl.append(f"〃 {dit} — 맥락")
        f, tag = " · ".join(fs) or "안 읽음", next((b for p, b, _n in bad if p == f"{c}열"), "")
        kind = "막음" if tag else kind
        if not fs and left.get(c, {}).get("state") == UNSURE:
            f, kind = UNSURE, kind if tag else "확인"
            tag = tag or left[c]["why"]
        out.append((c, head, ex, f, why, " · ".join(bl), tag or ("" if fs else left.get(c, {}).get("why", "")), kind))
    return out


def grid(m, s):
    """헤더 행과 데이터 첫 두 행 — 적힌 그대로(병합을 펼치지 않는다) · 한글 폭으로 맞추고 터미널 폭에서 접는다."""
    names = preflight.merged_names(s.sh, m["header_row"])
    lines = [["", *s.cols], [f"헤더 {preflight.rows_text(m['header_row'])}행", *(names.get(c, "") for c in s.cols)]]
    lines += [[f"데이터 {r}행", *(s.own(c, r) for c in s.cols)] for r, _vs in table_read.rows(m, s.raw)[:2]]
    wide = [min(20, max(_screen.w(ln[i]) for ln in lines)) for i in range(len(s.cols) + 1)]
    at = 1
    while at <= len(s.cols):
        end, room = at + 1, _screen.term_width() - 6 - wide[0] - wide[at]
        while end <= len(s.cols) and room - wide[end] - 3 >= 0:
            room, end = room - wide[end] - 3, end + 1
        for i, ln in enumerate(lines):
            print(_screen.paint("   " + " | ".join(_screen.fit(ln[j], wide[j]) for j in (0, *range(at, end))).rstrip(), "aux" if not i else "head" if i == 1 else None))
        at = end


def preview(m, s):
    """**승인 전 미리보기**(B269 — LLM 0 · 쓰기 0): 그 대응표로 읽은 조각 수 · 앞 세 조각 · 공정 표기 가운데 골격에 없는 것."""
    try:
        recs = [table_read.seen(r) for r in table_read.records(table_read.MapAdapter(m), s.raw)]
    except Exception:                              # 읽기가 서지 않는다 — 까닭은 막음 줄이 말했다
        return
    print(_screen.paint(f"   미리보기 — 조각 {len(recs)} · 앞 {min(3, len(recs))}", "head"))
    show = lambda v: ", ".join(map(_flat, v.values() if isinstance(v, dict) else v if isinstance(v, list) else [v]))      # noqa: E731
    for r in recs[:3]:
        print(f"     {r['source_locator'].split('!')[-1]}  " + " · ".join(f"{f} = {_screen.cut(show(r[f]), 40)}" for f in table_read.fields_of(m) if r.get(f)))
    nodes = tagger.closed_list(coord_layer())
    refs = dict.fromkeys(_flat(x) for r in recs for f in table_read.PARENTS for x in normalizer.coord_refs(r.get(f)))
    miss = [x for x in refs if x not in normalizer.DITTO and not tagger.skeleton_hits([x], nodes)[0]]
    print(_screen.paint(f"   골격에 없는 공정 표기 {len(miss)}" + (f" — {' · '.join(miss[:5])}" if miss else "") + (" …" if len(miss) > 5 else ""), "확인" if miss else None))


def screen(m, s, bad, block, note):
    """한 화면 — 시트 → 헤더 · 데이터 두 행 → 막는 것 · 데이터 범위 → 열의 짝(손볼 줄이 위) → 안 읽는 열 한 줄 → 미리보기."""
    print(_screen.paint(f"   시트 {s.raw.get('sheet_no', 1)} '{s.sh.get('name')}'", "head"))
    if m:
        grid(m, s)
    rs = top_line(m, s, bad, block, note)
    if not m:
        return
    for r in rs:                               # 표 칸은 까닭을 자른다 — 사람이 정할 열은 온 글로
        if r[3] == UNSURE:
            print(_screen.paint(f"   ? 확인 — {r[0]}열 {r[1]!r} {UNSURE}: {r[6]}", "확인"))
    table(rs)
    if off := [r for r in rs if r[3] == "안 읽음" and r[7] != "막음"]:
        print("\n".join(_screen.items(f"   안 읽음 {len(off)} — ", [f"{r[0]} {r[1] if r[1].startswith('(') else repr(r[1])}" + (f"({r[6]})" if r[6] else "") for r in off], top=99)))
    preview(m, s)


def top_line(m, s, bad, block, note=None):
    if m is None:                              # 행 번호가 표 밖인 답 — 대응표가 없다 · 막음 줄만
        print(_screen.paint(f"   막는 것 {len(block)}", "head"))
        for p, why in block:
            print(_screen.paint(f"   ✗ 막음 — {p}: {why}", "막음"))
        return []
    rs = rows(m, s, bad, note)
    data, tail, _gone = table_read.cut(m, s.raw)
    end, skip = m["sample_rows"]["end"], m["sample_rows"]["skip"]
    like = sum(r > end for r, _vs in data)     # 끝 뒤인데 데이터와 같은 꼴 — 다른 문서의 데이터와 가를 수 없어 읽는다
    print(_screen.paint(f"   막는 것 {len(block)} · 확인 {sum(r[7] == '확인' for r in rs)} · 안 읽음 {sum(r[3] == '안 읽음' for r in rs)}", "head"))
    print(f"   데이터 {m['data_start_row']} ~ {end}행 · 읽는 행 {len(data)}"
          + (f" · 건너뜀 {', '.join(map(str, skip))}" if skip else " · 건너뜀 없음")
          + (_screen.paint(f" · 끝 뒤 {like}행은 데이터와 같은 꼴이라 읽는다", "확인") if like else "")
          + (f" · 끝 뒤 {len(tail)}행 읽지 않음({tail[0]}~{tail[-1]} — {_screen.cut(' '.join(s.t(c, tail[0]) for c in s.filled(tail[0])), 30)})" if tail else ""))
    for p, why in block:
        print(_screen.paint(f"   ✗ 막음 — {p}: {why}", "막음"))
    return rs


def table(rs, every=False):
    """열의 짝 — 막음 · 확인 줄이 위 · 안 읽는 열은 뺀다(「전체」면 열 차례로 전부)."""
    t = _screen.Table([("열", 4, False), ("헤더", 18, False), ("값 예", 18, False), ("필드", 20, False), ("근거", 14, False), ("빈 칸", 22, False),
                       ("표지", 40, False)], flex=6)
    for r in rs if every else sorted((r for r in rs if r[3] != "안 읽음" or r[7] == "막음"), key=lambda r: ("막음", "확인", "참고").index(r[7])):
        t.row(r[:7], kinds=[r[7], *[None] * 5, r[7]])
    t.end()


def diff_lines(a, b, s):
    ra, rb = {r[0]: r for r in rows(a, s, [])}, {r[0]: r for r in rows(b, s, [])}
    out = [f"   {c}열 {ra[c][3]} · {ra[c][5] or '—'} → {rb[c][3]} · {rb[c][5] or '—'}" for c in rb
           if c in ra and (ra[c][3], ra[c][5]) != (rb[c][3], rb[c][5])]
    out += [f"   헤더 {preflight.rows_text(a['header_row'])}행 → {preflight.rows_text(b['header_row'])}행"] if a["header_row"] != b["header_row"] else []
    out += [f"   {n} {x} → {y}" for n, x, y in (("데이터 시작", a["data_start_row"], b["data_start_row"]),
            *((n, a["sample_rows"][k], b["sample_rows"][k]) for k, n in (("end", "데이터 끝"), ("skip", "건너뜀")))) if x != y]
    return out


# ================================================================ 흐름
def _maps_of(dt):
    out = []
    for name, v in registry.variants_of(dt):
        p = registry.at(v.get("adapter") or "")
        if str(p).endswith(".json") and p.exists():
            out.append((name, p, json.loads(p.read_text(encoding="utf-8"))))
    return out


def _same(m, s):
    """표본과 **같은 양식**인 대응표를 표본의 자리로 옮긴 것(이름이 전부 같다 — 맞추기 함수 하나 · B270) · 아니면 None."""
    ad = table_read.MapAdapter(m)
    f = preflight.match(ad, s.sh)
    return table_read.at(ad, f).map if f["ok"] and f["exact"] else None


def old_slots(dt, s):
    """이 표본과 같은 양식의 **옛 어댑터(.py) 자리** 이름(기본 · 변형 — B268) — 이름이 전부 같으면 자리가 달라도 바꿀 자리다(B270)."""
    ps = [(n, registry.at(v.get("adapter") or "")) for n, v in registry.variants_of(dt)]
    return [n for n, p in ps if p.suffix == ".py" and p.exists() and preflight.match(table_read.load(p), s.sh)["exact"]]


def new_name(dt, sample, old):
    """새 대응표의 이름 — 바꿀 옛 자리가 변형이면 그 이름 · 아니면 표본 파일 이름(`@` · 빈칸은 `_`) · 다른 자리가 그 이름을 쓰면
    `_2` · `_3`(앞 대응표를 덮지 않는다 — B268)."""
    base = (old[0] if old and old[0] != registry.BASE_VARIANT else re.sub(r"[\s@/\\]+", "_", Path(sample).stem).strip("_")) or "새양식"
    used = {registry.BASE_VARIANT} | {x.casefold() for n, v in registry.variants_of(dt) if n not in old for x in (n, Path(v.get("adapter") or "").stem)}
    return next(x for x in (base, *(f"{base}_{i}" for i in range(2, len(used) + 3))) if x.casefold() not in used)


def sample_raw(sample, roles, dt, layer):
    """표본의 **읽음 시트 하나** `(그 시트만 든 원시, 묶을 시트 이름)` — 역할은 등록 입구의 관문(`samples.sample_roles` · B267) · 값 있는
    시트가 하나면 그 시트 · 통합문서의 시트가 하나면(CSV 포함) 이름을 묶지 않는다 · 읽음 시트가 하나가 아니면 까닭과 다음 줄로 멈춘다."""
    raw = read(str(sample))
    shs = raw.get("sheets") or []
    see = [f"{i} {x['name']}" for i, x in enumerate(shs, 1) if "state" not in x]
    ex = sheet_name([x["name"] for x in sorted(shs, key=lambda x: -(x.get("max_row") or 0)) if "state" not in x])
    pick = f"--sheets \"<번호>:read *:ref\"   (번호 대신 시트 이름도 된다 — {ex}:read)"
    if len(shs) < 2:
        return raw, None
    reads = [n for n, r in roles.items() if r == "read"] if roles else [x["name"] for x in shs if any(_t(v) for v in (x.get("cells") or {}).values())]
    if len(reads) != 1:
        raise SystemExit(f"[등록] {Path(sample).name} — 읽음 시트가 {len(reads)}장이다({' · '.join(reads) or '없음'}) — 표 대응표는 한 시트를 읽는다\n"  # [상태]
                         f"  근거 — {paths.show(paths.registry() / 'sheet_roles')} · 시트 " + " · ".join(f"{i}:{x['name']}" for i, x in enumerate(shs, 1)) + f"\n  ▶ 다음 줄: python -m cli.register generate {dt} {layer} {sample} {pick}")
    no, sh = next((i, x) for i, x in enumerate(shs, 1) if x["name"] == reads[0])
    if "state" in sh:                          # 리더는 숨긴 시트에만 상태를 싣는다
        raise SystemExit(f"[등록] {Path(sample).name} — 읽음으로 고른 {no} '{reads[0]}'은 숨긴 시트다 — 엑셀 탭에는 안 보인다 · "       # [상태]
                         f"보이는 시트 번호는 {' · '.join(see)}\n  근거 — {paths.show(paths.registry() / 'sheet_roles')}\n  ▶ 다음 줄: python -m cli.register generate {dt} {layer} {sample} {pick}")
    return {**raw, "sheets": [sh], "sheet_no": no}, reads[0]


def others(m, rest):
    """나머지 표본 — 그 대응표로 읽히나(헤더 지문 · 읽기 — 인입과 같은 검사 · B267) · 아니면 막음 줄."""
    out, ad = [], table_read.MapAdapter(m)
    for name, raw in rest:
        try:
            ok, d = preflight.check(ad, raw)
            why = "" if ok and table_read.read(table_read.at(ad, d["fit"]).map, raw, guard=False) else d.get("reason") or "읽은 행 0"
        except Exception as e:                 # 읽기가 서지 않는다 — 까닭 그대로
            why = f"{type(e).__name__}: {e}"
        out += [(f"{name} — 다른 양식이다 · 따로 등록", why, "")] if why else []
    return out


def _round(dt, s, mats, schema, layer, *, now=None, said=None, draft=False):
    """판단 한 바퀴 — ① 행 찾기(헤더가 아직 안 보인다면 다음 행까지 · `LOOKS`번) → ② 그 헤더로 만든 재료(`mats(행)`)로 열 맞추기 · 어긋나면
    까닭을 붙여 그 판단만 한 번 더 · 돌려주는 것 `(두 답을 합친 답, 어긋남, 스키마)`."""
    at, why = as_answer(now) if now else None, lambda bad: [f"{p}: {w}" + (f" (가까운 후보 {n})" if n else "") for p, w, n in bad]
    looks = 1
    rows_, left = judge_rows(dt, s, now=at, said=said)
    while rows_["more"] and left and looks < LOOKS:
        looks += 1
        rows_, left = judge_rows(dt, s, looks=looks, now=at, said=said)
    bad = rows_problems(rows_, s)
    if bad and not rows_["more"]:
        rows_, _left = judge_rows(dt, s, looks=looks, now=at, said=said, why=why(bad))
        bad = rows_problems(rows_, s)
    if rows_["more"] or not rows_ok(rows_, s):
        return {**rows_, **NONE, "said": rows_["said"]}, bad, schema
    page, more = mats(rows_), []
    for _i in range(2):
        got = judge(dt, page, now=now, said=said, why=why(more))
        seen = {x["col"] for x in got["columns"] + got["unread"]}
        got = {**got, "unread": got["unread"] + [{"col": c, "state": UNSURE, "why": "판단이 이 열을 답하지 않았다"} for c in s.cols if c not in seen]}
        ans = {**rows_, **got}
        sc = draft_schema(ans, dt, layer) if draft else schema
        more = problems(ans, s, sc, layer)
        if not more:
            break
    done = {x["quote"] for x in rows_["said"] + got["said"] if x["done"]}        # 두 판단 가운데 하나라도 반영했으면 반영이다
    told = list({x["quote"]: {**x, "done": x["quote"] in done} for x in rows_["said"] + got["said"]}.values())
    return {**ans, "said": told}, bad + more, sc


def run(dt, layer, samples, revise=False, hint="", roles=None):
    """`register generate` 표 갈래 — 한 화면에서 끝난다(승인자 이름까지) · `roles`는 등록 입구의 시트 역할 · `hint`는 첫 사람 말."""
    sample = Path(samples[0])
    got = [sample_raw(x, (roles or {}).get(str(Path(x).resolve())), dt, layer) for x in samples]
    s, rest = Sheet(got[0][0], bind=got[0][1]), [(Path(x).name, g[0]) for x, g in zip(samples[1:], got[1:])]
    schema = registry.schema_of(dt) if registry.lookup(dt) else None
    layer = (registry.lookup(dt) or {}).get("layer") or layer
    maps = _maps_of(dt)
    twins = [(n, p, x) for n, p, m in maps for x in [_same(m, s)] if x]
    same, old, twin = twins[0] if twins else None, old_slots(dt, s), [n for n, _p, _m in twins]
    name = same[2]["name"] if same else new_name(dt, sample, old)
    if same:
        print(f"■ 표 대응표 — {dt} · 같은 헤더의 대응표 '{same[2]['name']}' — 그 대응표를 지금 대응표로 보인다(표본 {sample.name})")
    elif maps:
        print(f"■ 표 대응표 — {dt} · 헤더가 다르다 — 새 대응표 '{name}' (기존 {', '.join(repr(m['name']) for _n, _p, m in maps)})")
    else:
        print(f"■ 표 대응표 — {dt}(층 {layer}) · {'등록된' if registry.lookup(dt) else '새'} doc_type · 새 대응표 '{name}' · 스키마 {'있음' if schema else '없음 — 필드 초안도 판단이 낸다'}")
    if old or len(twin) > 1:
        print("   옛 어댑터 자리를 이 대응표로 바꾼다" if old else f"   같은 헤더의 자리 {len(twin)}곳을 이 대응표 하나로 정리한다")
    if revise and schema:
        print("   --revise — 스키마도 다시 판단한다(필드 · 관계 초안을 판단이 고쳐 낸다 · 확정하면 스키마를 바꿔 쓴다)")
    if rest:
        print(f"   표본 {len(samples)}부 — 첫 부로 판단 · 나머지는 읽기 검사")
    clue = clues(dt, schema) if registry.lookup(dt) else {}
    note = {"clue": clue, "human": set(), "unread": []}

    def mats(rows_):
        return materials(s, rows_, schema, [m for _n, _p, m in maps], layer, revise=revise, clue=clue)
    draft = schema is None or revise           # 스키마 없음 · `--revise` — 필드 초안을 판단이 낸다
    prev = same[2] if same else None
    now = at_sample(prev, s) if same else None
    words = [hint] if hint else []

    def stand(ans, bad, sc):
        """답 → 대응표와 막는 것 — 행 번호가 표 밖이면 대응표 없이 어긋남만."""
        m = to_map(ans, s, dt, name, prev=prev, words=words) if rows_ok(ans, s) else None
        more = readback(m, s, sc) + (kit(m, sc, sample) if sc else []) + others(m, rest) if m else []
        return m, [(p, w + (f" · 가까운 후보 {n}" if n else "")) for p, w, n in bad + more]

    ans, bad, sc = _round(dt, s, mats, schema, layer, now=now, said=words, draft=draft)
    m, block = stand(ans, bad, sc)
    note["unread"] = ans["unread"]
    screen(m, s, bad, block, note)
    while True:
        a = _screen.answer("   ▶ 고칠 말(Enter = 확정 · 「전체」 = 전 열 · q = 그만) > ", "text", eof=None,
                           need=_screen.need("register.table", "대응표", doc_type=dt))
        if a is None or a.lower() in ("q", "ㅂ"):
            print(f"   멈췄다 — 등재하지 않았다 · 다시: python -m cli.register generate {dt} {layer} {sample}")
            return 1
        if a == "전체":
            table(rows(m, s, bad, note) if m else [], every=True)
            continue
        if a:
            words.append(a)
            ans2, bad2, sc2 = _round(dt, s, mats, schema, layer, now={**m, "unread": note["unread"]} if m else now, said=words, draft=draft)
            if bad2 and (m or not rows_ok(ans2, s)):   # 다시 물어도 어긋난다 — 그 말은 반영하지 않는다(대응표 그대로)
                for p, w, n in bad2:
                    print(_screen.paint(f"   ✗ {a} — {p}: {w}" + (f" · 가까운 후보 {n}" if n else ""), "막음"))
                words.pop()
                continue
            m2, block = stand(ans2, bad2, sc2)
            for x in ans2["said"]:
                print(_screen.paint(f"   {'✓' if x['done'] else '✗'} {x['quote']}" + ("" if x["done"] else f" — {x['why']}"), None if x["done"] else "막음"))
            lines = diff_lines(m, m2, s) if m else []
            print("\n".join(lines) if lines else "   바뀐 줄 없음" if m else "   행 번호가 섰다 — 대응표를 보인다")
            note["human"] |= {c for c in s.cols if m and m2 and m["columns"].get(c) != m2["columns"].get(c)}
            note["unread"], m, bad, sc = ans2["unread"], m2, bad2, sc2
            screen(m, s, bad, block, note)
            continue
        if block:
            print(_screen.paint(f"   막는 것 {len(block)} — 말로 고친다(등재하지 않는다)", "막음"))
            continue
        n = sum(r[3] == UNSURE for r in rows(m, s, bad, note))
        by = _screen.answer((f"   모르겠음 {n}열은 읽지 않음으로 간다 · " if n else "   ") + "승인자 이름 > ", "text", eof=None, need=_screen.need("register.table", "승인", doc_type=dt))
        if not by:
            print("   승인자 없이 등재하지 않는다 — 멈췄다")
            return 1
        return confirm(dt, layer, m, sc if draft else None, by, sample, slots=[*old, *twin])


def confirm(dt, layer, m, schema, by, sample, slots=()):
    at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    m = {**m, "approved": {"by": by, "at": at}, "sample": str(sample),
         "approved_blank": {f: {**v, "by": by, "at": at} for f, v in (m.get("approved_blank") or {}).items()}}
    mp = paths.ensure(paths.maps(dt, f"{m['name']}.json"))
    _write(mp, m)
    rel = f"schemas/{dt}.json"
    if schema is not None:
        _write(paths.ensure(paths.schemas(f"{dt}.json")), schema)
    e = registry.put_map(dt, m["name"], layer=layer, map_rel=f"maps/{dt}/{m['name']}.json",
                         schema_rel=(registry.lookup(dt) or {}).get("schema") or rel, approved_by=by, approved_at=at, slots=slots)
    print(_screen.paint(f"■ 등재 — {dt} 대응표 '{m['name']}' (form {e.get('form')} · 승인 {by} · {paths.show(mp)})", "head"))
    print(f"   ▶ 다음 줄: python run.py ingest-file <문서> --doc-type {dt}")
    return 0


# ================================================================ 이행 — 옛 표 어댑터 → 대응표(같은 읽기만)
#: 옛 생성 코드(B217 ~ B264 · 스켈레톤 · 참조 어댑터 · 컬럼 대응표 덧칠)가 `expects`에 쓴 키 전수 — 밖의 키가 든 어댑터는 바꾸지 않고 목록(B266)
OLD_KEYS = {"sheet", "header_row", "header_labels", "data_start_row", "columns", "required", "fill_down", "ditto_mark", "context_key",
            "int_fields", "multi_value_fields", "multi_value_seps", "multi_value_groups", "multi_value_field", "multi_value_sep", "sample_path"}
DOC_CELL = ("_cell", "_pattern")                    # 문서 정보 칸(B250 — `<키>_cell` 셀 주소 · `<키>_pattern`) → 대응표 `doc_info`


def unknown_keys(exp):
    return sorted(k for k in exp if k not in OLD_KEYS and not k.endswith(DOC_CELL))


def from_old(adapter, dt, name, s):
    exp = adapter.ADAPTER.get("expects") or {}
    cols = {c: [] for c in s.cols}
    for f, c in (exp.get("columns") or {}).items():
        for x in ([c] if isinstance(c, str) else c):   # 한 필드 여러 열은 열 목록(B263 — `cs if len(cs) > 1 else cs[0]`)
            cols.setdefault(x, []).append(f)
    fd = exp.get("fill_down") or []
    fill, req = list(fd.get("fields") or [] if isinstance(fd, dict) else fd), list(exp.get("required") or [])
    read_ = {f for fs in cols.values() for f in fs}      # 열 처분에 없는 필드는 빈 칸의 뜻도 없다(B267)
    blank = {f: v for f, v in {**{f: table_read.MUST for f in req}, **{f: table_read.CARRY for f in fill}}.items() if f in read_}
    m = {"form": table_read.FORM, "doc_type": dt, "name": name, "map_version": 1, "payload_kind": "table",
         "sheet": exp.get("sheet"), "header_row": exp.get("header_row"),
         "header_labels": list(exp.get("header_labels") or []), "data_start_row": exp.get("data_start_row"),
         "columns": cols, "blank": blank,
         "approved_blank": {f: {"quote": "이행 — 기존 문답 결정", "by": "이행", "at": None} for f in fill if f in blank},
         "multi_value_fields": list(exp.get("multi_value_fields") or [exp[k] for k in ("multi_value_field",) if exp.get(k)]),
         "multi_value_seps": list(exp.get("multi_value_seps") or [exp[k] for k in ("multi_value_sep",) if exp.get(k)] or normalizer.DEFAULT_SEPS),
         "multi_value_groups": list(exp.get("multi_value_groups") or []), "context_key": exp.get("context_key") or "",
         "int_fields": list(exp.get("int_fields") or []), "doc_info": {k: v for k, v in exp.items() if k.endswith(DOC_CELL)}, "evidence": [{"what": "이행", "quote": adapter.ADAPTER.get("adapter_version")}]}
    m["blank_rate"] = table_read.blank_rates(m, s.raw)
    return m


def _write(p, obj):
    store.atomic_write_bytes(p, (json.dumps(obj, ensure_ascii=False, indent=1, default=store.plain) + "\n").encode("utf-8"))


def _diff(old, new):
    a = {r.get("source_locator"): {k: v for k, v in r.items()} for r in old}
    b = {r.get("source_locator"): r for r in new}
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def _one(dt, variant, p, tag):
    """doc_type 하나 — 바꿨으면 그 이름 · 목록이면 그 줄 · 표가 아니면 None."""
    old = table_read.load(p)
    if old.ADAPTER.get("payload_kind") != "table":
        return None
    if bad := unknown_keys(old.ADAPTER.get("expects") or {}):
        return {"doc_type": tag, "rows": [], "why": f"모르는 expects 키 {', '.join(bad)}"}
    smp = [x for x in review_samples(dt, variant) if x.exists()]
    if not smp:
        return {"doc_type": tag, "rows": [], "why": "등록 표본이 없다 — 대조할 수 없다"}
    s = Sheet(read(str(smp[0])), (old.ADAPTER.get("expects") or {}).get("sheet"))
    name = variant if variant != registry.BASE_VARIANT else Path(p).stem
    m = from_old(old, dt, name, s)
    diff = _diff(table_read.records(old, s.raw), [table_read.seen(x) for x in table_read.records(table_read.MapAdapter(m), s.raw)])
    if diff:
        return {"doc_type": tag, "rows": diff[:10], "n": len(diff), "why": "양식 고유 코드 — 대응표로 읽으면 다른 행이 있다"}
    _write(paths.ensure(paths.maps(dt, f"{name}.json")), m)
    registry.switch_to_map(dt, variant, f"maps/{dt}/{name}.json")
    return tag


def tidy(p, tag):
    """대응표에 든 **열 처분에 없는 필드**의 빈 칸 뜻을 지운다(B265 이행이 넣은 `fields` · `scope` — B267) — 지운 이름을 한 줄로."""
    m = json.loads(p.read_text(encoding="utf-8"))
    have = table_read.fields_of(m)
    gone = sorted({f for k in ("blank", "approved_blank") for f in m.get(k) or {} if f not in have})
    if gone:
        _write(p, {**m, **{k: {f: v for f, v in (m.get(k) or {}).items() if f in have} for k in ("blank", "approved_blank")}})
        print(f"   {tag} — 열 처분에 없는 필드의 빈 칸 뜻 지움 {' · '.join(gone)}")


def migrate():
    """`register migrate` — 등록된 표 어댑터(.py)마다 대응표를 짓고 등록 표본에서 옛 읽기와 새 읽기(맥락 표지까지)를 대조 ·
    같으면 바꾼다 · 다르면 목록(옛 읽기 그대로 — 목록이 0이 되면 다음 회차가 옛 읽기를 지운다)."""
    done, left = [], []
    for dt, variant, p in registry.adapter_variants():
        if p.suffix not in (".py", ".json") or not p.exists():
            continue
        tag = dt if variant == registry.BASE_VARIANT else f"{dt}@{variant}"
        try:                                           # doc_type 하나의 실패는 그 doc_type만 목록 · 이행은 끝까지 돈다(B266)
            x = _one(dt, variant, p, tag) if p.suffix == ".py" else tidy(p, tag)     # 이미 대응표면 바꾸지 않는다(다시 쳐도 같다)
        except Exception as e:
            x = {"doc_type": tag, "rows": [], "why": f"읽기 실패 — {type(e).__name__}: {(str(e).splitlines() or [''])[0][:160]}"}
        if isinstance(x, str):
            done.append(x)
        elif x:
            left.append(x)
    lp = paths.ensure(paths.maps(OLD_LIST))
    _write(lp, left)
    print(f"■ 이행 — 바꿈 {len(done)} · 목록 {len(left)}")
    for t in done:
        print(f"   ✓ {t} — 대응표로 바꿨다(등록 표본에서 옛 읽기와 같다)")
    for x in left:
        print(_screen.paint(f"   목록 — {x['doc_type']} · " + (f"다른 행 {x['n']} {', '.join(x['rows'][:3])} · " if x.get("n") else "") + x["why"], "확인"))
    if left:
        print(f"   목록의 어댑터는 옛 읽기 그대로 · 목록: {paths.show(lp)}")
    return 0
