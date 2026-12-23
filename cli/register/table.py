# -*- coding: utf-8 -*-
"""칸 1.4 — **표 등록 한 흐름**(B265): 표본 → ① 재료(코드) → ② 판단(LLM 1회 · `table_map`) → ③ 검사(코드) → ④ 한 화면
(사람 말 → ②) → ⑤ 확정(승인자 이름 · `registry/maps/<doc_type>/<이름>.json` + 새 doc_type이면 스키마).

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
from core.state.config_grammar import read_json
from core.state import catalog
from parser import normalizer, preflight, table_read
from parser.namefold import key
from parser.reader import read, sheet_of

POINT = "table_map"
#: 대응표 필드로 쓰는 구조 필드(스키마 밖 — `core/build/loop.STRUCTURAL`의 표 몫)
STRUCT = ("process_group", "process_ref", "process_no", "electrode_type", "context")
ROLES = ("anchor", "entity", "attribute", "content", "meta")
TOP, TAIL, WINDOWS, EXAMPLES, MERGES = 8, 30, 3, 3, 40
REMOVED = "B265에서 지웠다 — 필요하면 허브에 요청"
OLD_LIST = "old_reading.json"          # 이행 목록 — `registry/maps/` 아래(옛 읽기에 남은 어댑터)

_S = {"type": "string"}
_I = {"type": "integer"}
_B = {"type": "boolean"}


def _obj(props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


SCHEMA = _obj({
    "header": _obj({"from": _I, "to": _I, "quote": _S}),
    "data": _obj({"start": _I, "end": _I, "skip": {"type": "array", "items": _I}, "quote": _S}),
    "columns": {"type": "array", "items": _obj({"col": _S, "field": _S, "quote": _S})},
    "blank": {"type": "array", "items": _obj({"field": _S, "meaning": {"type": "string", "enum": list(table_read.MEANINGS)},
                                              "quote": _S, "approve": _S})},
    "multi": {"type": "array", "items": _S},
    "context_key": _S,
    "fields": {"type": "array", "items": _obj({"name": _S, "role": {"type": "string", "enum": list(ROLES)}, "category": _S,
                                               "attach_to_field": _S, "attr_name": _S, "target_category": _S,
                                               "target_layer": _S, "optional": _B, "contextual": _B})},
    "edges": {"type": "array", "items": _obj({"from": _S, "relation": _S, "to": _S, "optional": _B})},
    "said": {"type": "array", "items": _obj({"quote": _S, "done": _B, "why": _S})},
})


# ================================================================ ① 재료 — 사실만(결론 없음 · 행 수에 따라 커지지 않는다)
def _t(v):
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    return "" if v is None else str(v).strip()


def _col(i):
    s = ""
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


class Sheet:
    """표본 시트 하나 — 병합 펼친 보이는 값 · 열 목록 · 글자 대조."""

    def __init__(self, raw, sheet=None, bind=None):
        self.raw, self.bind = raw, bind          # bind — 대응표에 묶을 시트 이름(통합문서의 시트가 하나면 None · B267)
        self.sh = sheet_of(raw, {"sheet": sheet} if sheet else {})[0] or {}
        self.cells = normalizer.expand_merged(self.sh)
        self.R, self.C = int(self.sh.get("max_row") or 0), int(self.sh.get("max_col") or 0)
        self.cols = [_col(i) for i in range(1, self.C + 1)]

    def v(self, c, r):
        return self.cells.get(f"{c}{r}")

    def t(self, c, r):
        return _t(self.v(c, r))

    def filled(self, r):
        return [c for c in self.cols if self.t(c, r)]

    def has(self, q, cols=None, rows=None):
        q = str(q or "").strip()
        if not q:
            return False
        return any(q in self.t(c, r) for c in (cols or self.cols) for r in (rows or range(1, self.R + 1)))


def materials(s, schema=None, maps=(), layer=None, revise=False):
    top = [r for r in range(1, s.R + 1) if s.filled(r)][:TOP]
    head = max(top, key=lambda r: (len(s.filled(r)), -r)) if top else 1
    body = range(head + 1, s.R + 1)
    live = [r for r in body if s.filled(r)]
    cols = []
    for i, c in enumerate(s.cols):
        have = [r for r in body if s.t(c, r)]
        blanks = [r for r in live if not s.t(c, r)]
        bset = set(blanks)
        after = [r for r in blanks if have and r > have[0]]
        left = s.cols[i - 1] if i else None
        starts = [b for b in after if b - 1 not in bset][:WINDOWS]
        ex = list(dict.fromkeys(s.v(c, r) for r in have if s.t(c, r) not in normalizer.DITTO))[:EXAMPLES]
        cols.append({"열": c, "이름": s.t(c, head), "값 예": ex, "값 있는 행 수": len(have), "빈 칸": {
            "값 뒤에서만 빈 수": len(after),
            "앞 열 새 값 행에서 빈 수": sum(1 for r in blanks if left and s.t(left, r) and s.t(left, r) != s.t(left, r - 1)),
            "빈 칸 행에 다른 열 값": sum(1 for r in blanks if any(s.t(x, r) for x in s.cols if x != c)),
            "〃 수": sum(s.t(c, r) in normalizer.DITTO for r in have),
            "보기": [[{"행": r, "값": s.v(c, r)} for r in range(st - 1, min(st + 3, s.R + 1))] for st in starts]}})
    runs, prev = [], None
    for r in live:
        if prev is not None and r - prev > 1:
            runs.append({"빈 줄": f"{prev + 1}~{r - 1}", "뒤 첫 행": r})
        prev = r
    out = {"시트": s.sh.get("name"), "행 수": s.R, "열 수": s.C, "열 목록": s.cols,
           "헤더 후보 행": [{"행": r, "칸": {c: s.v(c, r) for c in s.filled(r)}} for r in top],
           "통계 시작 행": head + 1, "열": cols,
           "병합": (s.sh.get("merged") or [])[:MERGES], "병합 수": len(s.sh.get("merged") or []),
           "표 끝 쪽": [{"행": r, "글": " | ".join(_t(s.v(c, r)) for c in s.filled(r))[:160]} for r in live[-TAIL:]],
           "긴 빈 줄": sorted(runs, key=lambda x: -int(x["빈 줄"].split("~")[1]) + int(x["빈 줄"].split("~")[0]))[:3],
           "구조 필드": list(STRUCT)}
    if schema and revise:                      # `--revise` — 스키마도 다시 판단한다(fields · edges를 고쳐 전부 낸다)
        out[REVISE] = [{"필드": f, **{k: v for k, v in spec.items() if k in FIELD_KEYS}} for f, spec in (schema.get("fields") or {}).items()]
        out[REVISE_EDGES] = list(schema.get("edges") or [])
        out["층 어휘"] = vocab(layer)
    elif schema:
        out["스키마"] = [{"필드": f, **{k: v for k, v in spec.items() if k in ("role", "category", "attach_to_field", "optional")}}
                       for f, spec in (schema.get("fields") or {}).items()]
    elif layer:
        out["층 어휘"] = vocab(layer)
    if maps:
        out["기존 대응표(참고 — 규칙이 아니다)"] = [{"이름": m.get("name"), "헤더": m.get("header_labels"),
                                             "열": {c: fs for c, fs in (m.get("columns") or {}).items() if fs},
                                             "빈 칸의 뜻": m.get("blank") or {}} for m in maps]
    return out


def vocab(layer):
    cfg = read_json(paths.layers(layer, "config.json"))
    return {"층": layer, "카테고리": catalog.asked(cfg),
            "관계 패턴": [{"src": p.get("src"), "rel": p.get("rel"), "dst": p.get("dst")} for p in catalog.layer_patterns(cfg)]}


# ================================================================ ② 판단
def judge(dt, mats, *, now=None, said=None, why=None):
    data = {"표본": mats, "지금 대응표": now, "사람 말": said or [], "앞 답의 어긋남": why or []}
    mk = fixtures.ROOT_DIR / "fixtures" / "table_map" / f"{dt}.json"      # mock 답(있으면) — 없으면 아래 규칙
    return gateway.ask(POINT, POINT, data, SCHEMA, mock=lambda: _mock_answer(mats, now, mk))


REVISE, REVISE_EDGES = "다시 판단할 스키마", "다시 판단할 관계"
FIELD_KEYS = ("role", "category", "attach_to_field", "attr_name", "target_category", "target_layer", "optional", "contextual")


def _mock_answer(mats, now, mk):
    """mock 답 — 아래 `_mock_base` · `--revise`면 지금 스키마를 그대로 다시 낸다(mock은 판단하지 않는다)."""
    ans = _mock_base(mats, now, mk)
    if REVISE in mats and not ans["fields"]:
        blank = {k: (False if k in ("optional", "contextual") else "") for k in FIELD_KEYS}      # 답 꼴은 키 전부
        ans = {**ans, "fields": [{"name": x["필드"], **blank, **{k: x[k] for k in FIELD_KEYS if k in x}} for x in mats[REVISE]],
               "edges": [{"optional": False, **e} for e in mats.get(REVISE_EDGES) or []]}
    return ans


def _mock_base(mats, now, mk):
    """mock 답 — 픽스처 답이 있으면 그것 · 없으면 지금 대응표 그대로 · 처음이면 헤더 이름이 필드 이름과 같은 열만(결론은 사람이 고친다)."""
    if mk and mk.exists():
        return json.loads(mk.read_text(encoding="utf-8"))
    if now:
        return as_answer(now)
    head = mats["통계 시작 행"] - 1
    names = {key(x["필드"]): x["필드"] for x in mats.get("스키마") or mats.get(REVISE) or []} | {key(f): f for f in STRUCT}
    cols = [{"col": c["열"], "field": names.get(key(c["이름"]), ""), "quote": c["이름"]} for c in mats["열"]]
    end = max([x["행"] for x in mats["표 끝 쪽"]] or [head + 1])
    return {"header": {"from": head, "to": head, "quote": next((c["이름"] for c in mats["열"] if c["이름"]), "")},
            "data": {"start": head + 1, "end": end, "skip": [], "quote": ""}, "columns": cols, "blank": [], "multi": [],
            "context_key": "", "fields": [], "edges": [], "said": []}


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
            "fields": [], "edges": [], "said": []}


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
    cols = {c: [] for c in s.cols}
    for x in ans["columns"]:
        if x["col"] in cols and x["field"] and x["field"] not in cols[x["col"]]:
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
    """답의 어긋남 `[(자리, 까닭, 가까운 후보)]` — 인용이 칸에 · 열 · 필드 · 행이 목록 안 · 스키마 계약 · 선언대로 읽혔나."""
    out = []
    names = set((schema.get("fields") or {}) if schema else ()) | set(STRUCT)
    hr = ans["header"]["to"] if 1 <= ans["header"]["to"] <= s.R else 1
    hf, ht, st, en = ans["header"]["from"], ans["header"]["to"], ans["data"]["start"], ans["data"]["end"]
    if not rows_ok(ans, s):
        out.append(("행", f"헤더 {hf}~{ht} · 데이터 {st}~{en}이 표 1~{s.R}행 안에서 차례가 아니다", ""))
    elif not s.has(ans["header"]["quote"], rows=range(hf, ht + 1)):
        out.append(("헤더", f"인용 {ans['header']['quote']!r}이 헤더 {hf}~{ht}행에 없다", ""))
    elif ans["data"]["quote"] and not s.has(ans["data"]["quote"], rows=range(st, en + 1)):
        out.append(("데이터", f"인용 {ans['data']['quote']!r}이 데이터 {st}~{en}행에 없다", ""))
    out += [("데이터", f"건너뛸 행 {r}이 데이터 밖", "") for r in ans["data"]["skip"] if not st <= r <= en]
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
def rows(m, s, bad):
    """열마다 한 줄 `(열, 헤더, 필드, 빈 칸, 표지, 층)` — 층: 막음 · 확인 · 참고."""
    marks = {}
    for r in table_read.read({**m, "approved_blank": {**{f: 1 for f in m.get("blank") or {}}}}, s.raw, guard=False):
        for f, c in (r.get(table_read.MARK) or {}).items():
            marks.setdefault(f, []).append(c)
    data = table_read.rows(m, s.raw)
    out = []
    for c in s.cols:
        head = s.t(c, preflight.span(m["header_row"])[1]) or "(헤더 없음)"
        f = " · ".join(m["columns"].get(c) or []) or "안 읽음"
        bl, kind = [], "참고"
        for x in m["columns"].get(c) or []:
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
        if f == "안 읽음" and (any(vs[c] for _r, vs in data) or head == "(헤더 없음)"):
            kind = "확인"
        tag = next((b for p, b, _n in bad if p == f"{c}열"), "")
        out.append((c, head, f, " · ".join(bl), tag, "막음" if tag else kind))
    return out


def top_line(m, s, bad, block):
    if m is None:                              # 행 번호가 표 밖인 답 — 대응표가 없다 · 막음 줄만
        print(_screen.paint(f"   막는 것 {len(block)}", "head"))
        for p, why in block:
            print(_screen.paint(f"   ✗ 막음 — {p}: {why}", "막음"))
        return []
    rs = rows(m, s, bad)
    data, tail, _gone = table_read.cut(m, s.raw)
    end, skip = m["sample_rows"]["end"], m["sample_rows"]["skip"]
    like = sum(r > end for r, _vs in data)     # 끝 뒤인데 데이터와 같은 꼴 — 다른 문서의 데이터와 가를 수 없어 읽는다
    print(_screen.paint(f"   막는 것 {len(block)} · 확인 {sum(r[5] == '확인' for r in rs)} · 안 읽음 {sum(r[2] == '안 읽음' for r in rs)}", "head"))
    print(f"   데이터 {m['data_start_row']} ~ {end}행 · 읽는 행 {len(data)}"
          + (f" · 건너뜀 {', '.join(map(str, skip))}" if skip else " · 건너뜀 없음")
          + (_screen.paint(f" · 끝 뒤 {like}행은 데이터와 같은 꼴이라 읽는다", "확인") if like else "")
          + (f" · 끝 뒤 {len(tail)}행 읽지 않음({tail[0]}~{tail[-1]} — {_screen.cut(' '.join(s.t(c, tail[0]) for c in s.filled(tail[0])), 30)})" if tail else ""))
    for p, why in block:
        print(_screen.paint(f"   ✗ 막음 — {p}: {why}", "막음"))
    return rs


def table(rs, every=False):
    t = _screen.Table([("열", 4, False), ("헤더", 16, False), ("필드", 18, False), ("빈 칸", 24, False), ("표지", 30, False)], flex=4)
    for c, h, f, b, tag, kind in rs:
        if every or kind != "참고":
            t.row([c, h, f, b, tag], kinds=[kind, None, None, None, kind])
    t.end()


def diff_lines(a, b, s):
    ra, rb = {r[0]: r for r in rows(a, s, [])}, {r[0]: r for r in rows(b, s, [])}
    out = [f"   {c}열 {ra[c][2]} · {ra[c][3] or '—'} → {rb[c][2]} · {rb[c][3] or '—'}" for c in rb
           if c in ra and ra[c][2:4] != rb[c][2:4]]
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
    return m.get("header_labels") == preflight.header_labels(s.raw, m.get("header_row"))


def old_slots(dt, s):
    """헤더 지문이 이 표본과 같은 **옛 어댑터(.py) 자리** 이름(기본 · 변형 — B268) — 인입이 대조하는 그 함수(`scan.match_detail`)로 본다."""
    from cli import scan
    ps = [(n, registry.at(v.get("adapter") or "")) for n, v in registry.variants_of(dt)]
    return [n for n, p in ps if p.suffix == ".py" and p.exists() and scan.match_detail(s.raw, scan._load(p)).get("candidate")]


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
    if len(shs) < 2:
        return raw, None
    reads = [n for n, r in roles.items() if r == "read"] if roles else [x["name"] for x in shs if any(_t(v) for v in (x.get("cells") or {}).values())]
    if len(reads) != 1:
        raise SystemExit(f"[등록] {Path(sample).name} — 읽음 시트가 {len(reads)}장이다({' · '.join(reads) or '없음'}) — 표 대응표는 한 시트를 읽는다\n"  # [상태]
                         f"  근거 — {paths.show(paths.registry() / 'sheet_roles')} · 시트 " + " · ".join(f"{i}:{x['name']}" for i, x in enumerate(shs, 1)) + "\n"
                         f"  ▶ 다음 줄: python -m cli.register generate {dt} {layer} {sample} --sheets \"<번호>:read *:ref\"")
    return {**raw, "sheets": [x for x in shs if x["name"] == reads[0]]}, reads[0]


def others(m, rest):
    """나머지 표본 — 그 대응표로 읽히나(헤더 지문 · 읽기 — 인입과 같은 검사 · B267) · 아니면 막음 줄."""
    out, ad = [], table_read.MapAdapter(m)
    for name, raw in rest:
        try:
            why = "" if preflight.check(ad, raw)[0] and table_read.read(m, raw, guard=False) else "헤더 지문이 다르거나 읽은 행 0"
        except Exception as e:                 # 읽기가 서지 않는다 — 까닭 그대로
            why = f"{type(e).__name__}: {e}"
        out += [(f"{name} — 다른 양식이다 · 따로 등록", why, "")] if why else []
    return out


def _round(dt, s, mats, schema, layer, *, now=None, said=None, draft=False):
    """판단 한 번 + 검사 — 어긋나면 까닭을 붙여 한 번 더 · 돌려주는 것 `(답, 어긋남)`."""
    ans = judge(dt, mats, now=now, said=said)
    sc = draft_schema(ans, dt, layer) if draft else schema
    bad = problems(ans, s, sc, layer)
    if bad:
        ans = judge(dt, mats, now=now, said=said, why=[f"{p}: {w}" + (f" (가까운 후보 {n})" if n else "") for p, w, n in bad])
        sc = draft_schema(ans, dt, layer) if draft else schema
        bad = problems(ans, s, sc, layer)
    return ans, bad, sc


def run(dt, layer, samples, revise=False, hint="", roles=None):
    """`register generate` 표 갈래 — 한 화면에서 끝난다(승인자 이름까지) · `roles`는 등록 입구의 시트 역할 · `hint`는 첫 사람 말."""
    sample = Path(samples[0])
    got = [sample_raw(x, (roles or {}).get(str(Path(x).resolve())), dt, layer) for x in samples]
    s, rest = Sheet(got[0][0], bind=got[0][1]), [(Path(x).name, g[0]) for x, g in zip(samples[1:], got[1:])]
    schema = registry.schema_of(dt) if registry.lookup(dt) else None
    layer = (registry.lookup(dt) or {}).get("layer") or layer
    maps = _maps_of(dt)
    same = next(((n, p, m) for n, p, m in maps if _same(m, s)), None)
    old, twin = old_slots(dt, s), [n for n, _p, m in maps if _same(m, s)]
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
    mats = materials(s, schema, [m for _n, _p, m in maps], layer, revise=revise)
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
    table(top_line(m, s, bad, block))
    while True:
        a = _screen.answer("   ▶ 고칠 말(Enter = 확정 · 「전체」 = 전 열 · q = 그만) > ", "text", eof=None,
                           need=_screen.need("register.table", "대응표", doc_type=dt))
        if a is None or a.lower() in ("q", "ㅂ"):
            print(f"   멈췄다 — 등재하지 않았다 · 다시: python -m cli.register generate {dt} {layer} {sample}")
            return 1
        if a == "전체":
            table(rows(m, s, bad) if m else [], every=True)
            continue
        if a:
            words.append(a)
            ans2, bad2, sc2 = _round(dt, s, mats, schema, layer, now=m or now, said=words, draft=draft)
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
            first, m, bad, sc = m is None, m2, bad2, sc2
            rs = top_line(m, s, bad, block)
            if first:
                table(rs)
            continue
        if block:
            print(_screen.paint(f"   막는 것 {len(block)} — 말로 고친다(등재하지 않는다)", "막음"))
            continue
        by = _screen.answer("   승인자 이름 > ", "text", eof=None, need=_screen.need("register.table", "승인", doc_type=dt))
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


def _samples(dt, variant):
    d = paths.review(dt if variant == registry.BASE_VARIANT else f"{dt}{registry.VARIANT_SEP}{variant}")
    st = json.loads((d / "state.json").read_text(encoding="utf-8")) if (d / "state.json").exists() else {}
    return [Path(registry.at(x)) for x in st.get("samples") or []]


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
    smp = [x for x in _samples(dt, variant) if x.exists()]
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
