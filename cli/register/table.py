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
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cli import _screen
from core import paths
from core.llm import gateway
from core.state import fixtures, registry, store
from core.state.bootstrap import coord_layer
from cli.sheet_screen import sheet_name
from cli.register import blocks as BL
from cli.register.samples import (FIELD_KEYS, LOOKS, REVISE, REVISE_EDGES, STRUCT, Sheet, _flat, _t, clues, materials, review_samples,
                                  rows_input)
from parser import normalizer, preflight, table_read, tagger
from parser.namefold import key
from parser.reader import read

ROWS = "table_rows"
POINT = "table_map"
ROLES = tuple(BL.ROLE)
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
    "fix": {"type": "array", "items": _obj({"field": _S, "role": {"type": "string", "enum": ["", *ROLES]}, "contextual": _B, "optional": _B,
                                            "attach_to_field": _S, "category": _S, "why": _S})},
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


NONE = {"columns": [], "unread": [], "blank": [], "multi": [], "context_key": "", "fields": [], "edges": [], "said": [], "fix": []}


def _mock_map(mats, now, mk):
    """mock 답 — 픽스처 답이 있으면 그것 · 없으면 지금 대응표 그대로 · 처음이면 헤더 이름이 필드 이름과 같은 열만 · `--revise`면 지금
    스키마를 그대로 다시 낸다(mock은 판단하지 않는다)."""
    names = {key(x["필드"]): x["필드"] for x in mats.get("스키마") or mats.get(REVISE) or []} | {key(f): f for f in STRUCT}
    ans = json.loads(mk.read_text(encoding="utf-8")) if mk and mk.exists() else \
        {k: v for k, v in as_answer(now).items() if k in NONE} if now else \
        {**NONE, "columns": [{"col": c["열"], "field": names.get(key(c["이름"]), ""), "quote": c["이름"]} for c in mats["열"]]}
    if REVISE in mats and not ans["fields"]:
        ans = {**ans, **as_fields({"fields": {x["필드"]: x for x in mats[REVISE]}, "edges": mats.get(REVISE_EDGES)})}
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
            "unread": list(m.get("unread") or []), "fields": list(m.get("fields") or []), "edges": list(m.get("edges") or []), "said": [], "fix": []}


def at_sample(m, s):
    """지금 대응표를 **이 표본의 행 번호로** — 끝 행 · 건너뛸 행을 꼴로 다시 찾는다(꼴 기록이 없는 옛 대응표는 적힌 번호 그대로 · B267)."""
    if "tail_shape" in m:
        data, _tail, skip = table_read.cut(m, s.raw)
        end = data[-1][0] if data else s.R
    else:
        end, skip = min(int(m.get("data_end_row") or s.R), s.R), [r for r in m.get("skip_rows") or [] if r <= s.R]
    return {**{k: v for k, v in m.items() if k not in ("data_end_row", "skip_rows")}, "sample_rows": {"end": end, "skip": skip}}


# ================================================================ 답 → 대응표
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


def as_fields(sc):
    """스키마 → 답 꼴의 필드 · 관계 초안(다시 물을 때 지금 초안을 싣는다 — B272)."""
    blank = {k: (False if k in ("optional", "contextual") else "") for k in FIELD_KEYS}      # 답 꼴은 키 전부
    return {"fields": [{"name": f, **blank, **{k: v for k, v in x.items() if k in FIELD_KEYS}} for f, x in (sc.get("fields") or {}).items()],
            "edges": [{"optional": False, **e} for e in sc.get("edges") or []]}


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
def kit(ad, schema, sample):
    """**스키마 · 내용 검사**(관문 그대로 — `kit/run_adapter.py`) — 그 대응표(또는 어댑터 파일) · 스키마로 표본을 돌려 `(FAIL 줄 [(코드, 라벨, 상세)],
    막음 설명의 재료 — ⑤단 레코드 · 기수)` · 검사가 끝나지 않았으면 그것도 막는 줄 하나다(B273)."""
    import tempfile
    from cli.register.gate import fail_lines, harness
    keep = {"docs": [], "g4l": []}
    with tempfile.TemporaryDirectory(prefix="table_map_") as td:
        mp, sp = Path(td) / f"{ad['name']}.json" if isinstance(ad, dict) else ad, Path(td) / "schema.json"
        if isinstance(ad, dict):
            _write(mp, ad)
        _write(sp, schema)
        _ok, out = harness(mp, sp, [sample], keep=keep)
    return fail_lines(out) + ([(BL.DEAD, "검사를 끝내지 못했다", keep["died"])] if keep.get("died") else []), keep


def readback(m, s, schema):
    """**선언대로 읽혔나** — 그 대응표로 표본을 읽어 판단과 대조한다(필드마다 값 · 필수 필드의 열 · 조각 0)."""
    out = []
    try:
        recs = [table_read.seen(r) for r in table_read.read(m, s.raw, guard=False)]
    except Exception as e:                         # 읽기 자체가 서지 않는다 — 까닭 그대로
        return [("읽기", f"{type(e).__name__}: {e}", [], {"code": "읽기"})]
    if not recs:
        out.append(("읽기", f"데이터 {m['data_start_row']}~{m['sample_rows']['end']}행에서 조각 0", [], {"code": "조각"}))
    fs = table_read.fields_of(m)
    have = {c: sum(1 for _r, vs in table_read.rows(m, s.raw) if vs[c]) for c in s.cols}
    for f, cs in fs.items():
        if recs and sum(have[c] for c in cs) and not any(str(r.get(f) or "") for r in recs):
            out.append((f"필드 '{f}'", f"{'·'.join(cs)}열에 값 {sum(have[c] for c in cs)}칸인데 읽은 값 0", [], {"code": "읽기"}))
    for f, spec in ((schema or {}).get("fields") or {}).items():
        if not spec.get("optional") and f not in fs:
            out.append((f"필드 '{f}'", "필수 필드인데 열 처분에 없다", BL.near_cols(s, f, preflight.span(m["header_row"])[1]), {"code": "G4A", "field": f}))
    return out


# ================================================================ ④ 화면
def rows(m, s, bad, note=None, sc=None):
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
        f, tag = " · ".join(f"{x} · {r}" if (r := BL.role_of(x, sc)) else x for x in fs) or "안 읽음", next((b for p, b, *_n in bad if p == f"{c}열"), "")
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


def screen(m, s, bad, block, note, sc=None):
    """한 화면 — 시트 → 헤더 · 데이터 두 행 → 수 · 데이터 범위 → 열의 짝(손볼 줄이 위) → 안 읽는 열 한 줄 → 미리보기 → 막음(다섯 칸 — `blocks`)."""
    print(_screen.paint(f"   시트 {s.raw.get('sheet_no', 1)} '{s.sh.get('name')}'", "head"))
    if m:
        grid(m, s)
    rs = top_line(m, s, bad, block, note, sc)
    if not m:
        return BL.show(block)
    for r in rs:                               # 표 칸은 까닭을 자른다 — 사람이 정할 열은 온 글로
        if r[3] == UNSURE:
            print(_screen.paint(f"   ? 확인 — {r[0]}열 {r[1]!r} {UNSURE}: {r[6]}", "확인"))
    table(rs)
    if off := [r for r in rs if r[3] == "안 읽음" and r[7] != "막음"]:
        print("\n".join(_screen.items(f"   안 읽음 {len(off)} — ", [f"{r[0]} {r[1] if r[1].startswith('(') else repr(r[1])}" + (f"({r[6]})" if r[6] else "") for r in off], top=99)))
    preview(m, s)
    for g in note.get("clash", ()):            # 막지 않는 부딪침 — 조용히 지나가지 않는다(B273)
        print(_screen.paint(f"   ? 확인 — 「{g['field']}」: 두 줄 이상 나온 {g['target']} {g['measurable']}개 가운데 {g['split']}개에서 값이 부딪친다 · 예 {BL.cases(g, 1)[0]}", "확인"))
    BL.show(block)


def top_line(m, s, bad, block, note=None, sc=None):
    if m is None:                              # 행 번호가 표 밖인 답 — 대응표가 없다 · 막음만
        print(_screen.paint(f"   막는 것 {len(block)}", "head"))
        return []
    rs = rows(m, s, bad, note, sc)
    data, tail, _gone = table_read.cut(m, s.raw)
    end, skip = m["sample_rows"]["end"], m["sample_rows"]["skip"]
    like = sum(r > end for r, _vs in data)     # 끝 뒤인데 데이터와 같은 꼴 — 다른 문서의 데이터와 가를 수 없어 읽는다
    print(_screen.paint(f"   막는 것 {len(block)} · 확인 {sum(r[7] == '확인' for r in rs) + len((note or {}).get('clash', ()))} · 안 읽음 {sum(r[3] == '안 읽음' for r in rs)}", "head"))
    print(f"   데이터 {m['data_start_row']} ~ {end}행 · 읽는 행 {len(data)}"
          + (f" · 건너뜀 {', '.join(map(str, skip))}" if skip else " · 건너뜀 없음")
          + (_screen.paint(f" · 끝 뒤 {like}행은 데이터와 같은 꼴이라 읽는다", "확인") if like else "")
          + (f" · 끝 뒤 {len(tail)}행 읽지 않음({tail[0]}~{tail[-1]} — {_screen.cut(' '.join(s.t(c, tail[0]) for c in s.filled(tail[0])), 30)})" if tail else ""))
    return rs


def table(rs, every=False):
    """열의 짝 — 막음 · 확인 줄이 위 · 안 읽는 열은 뺀다(「전체」면 열 차례로 전부)."""
    t = _screen.Table([("열", 4, False), ("헤더", 18, False), ("값 예", 18, False), ("필드", 26, False), ("근거", 14, False), ("빈 칸", 22, False),
                       ("표지", 40, False)], flex=6)
    for r in rs if every else sorted((r for r in rs if r[3] != "안 읽음" or r[7] == "막음"), key=lambda r: ("막음", "확인", "참고").index(r[7])):
        t.row(r[:7], kinds=[r[7], *[None] * 5, r[7]])
    t.end()


def diff_lines(a, b, s):
    """대응표의 바뀐 자리 `[({이름}, 글)]` — 열의 짝 · 빈 칸 · 복수값 · 헤더 · 데이터 행(이름은 사람 말이 가리켰나를 가릴 때 쓴다 · B272)."""
    ra, rb = {r[0]: r for r in rows(a, s, [])}, {r[0]: r for r in rows(b, s, [])}
    fa, fb = (table_read.fields_of(x) for x in (a, b))
    out = [({f"{c}열", ra[c][1], rb[c][1], *(a["columns"].get(c) or []), *(b["columns"].get(c) or [])}, f"{c}열 {ra[c][3]} · {ra[c][5] or '—'} → {rb[c][3]} · {rb[c][5] or '—'}") for c in rb
           if c in ra and (ra[c][3], ra[c][5]) != (rb[c][3], rb[c][5])]
    out += [({f}, f"빈 칸 {f}: {x or '—'} → {y or '—'}") for f in fb if f in fa and not any(f in n for n, _w in out)
            for x, y in [((a.get("blank") or {}).get(f), (b.get("blank") or {}).get(f))] if x != y]
    out += [({n}, f"{n} {x} → {y}") for n, x, y in (("헤더", preflight.rows_text(a["header_row"]) + "행", preflight.rows_text(b["header_row"]) + "행"), ("데이터 시작", a["data_start_row"], b["data_start_row"]),
            *((n, a["sample_rows"][k], b["sample_rows"][k]) for k, n in (("end", "데이터 끝"), ("skip", "건너뜀"))), ("맥락 이름", a["context_key"], b["context_key"])) if x != y]
    x, y = a["multi_value_fields"], b["multi_value_fields"]
    return out + [({*x, *y}, f"복수값 {' · '.join(x) or '없음'} → {' · '.join(y) or '없음'}")] * (x != y)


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


class Desk:
    """등록 한 자리(B272) — 표본 · 등록된 스키마 · 다른 양식을 쥐고 **답 하나를 검사한다**(`check`) · 푸는 법을 표본에 대 본다(`offer`)."""

    def __init__(self, dt, layer, s, sample, rest, schema, draft, revise, prev, name, maps, clue, away):
        self.dt, self.layer, self.s, self.sample, self.rest, self.schema, self.draft, self.revise = dt, layer, s, sample, rest, schema, draft, revise
        self.prev, self.name, self.maps, self.clue, self.words, self.seen = prev, name, maps, clue, [], {}
        self.kept, self.g4l, self.log, self.root = {}, {}, [], None      # 「그대로 둔다」 `{필드: 곳}` · 답마다 잰 기수 · LLM이 바꾼 줄 · 사람이 고르기 전(B273)
        self.others = [(n, p, x) for n, v in registry.variants_of(dt) if n not in away for p in [registry.at(v.get("adapter") or "")] if p.is_file()
                       for x in [next((y for y in [Path((json.loads(p.read_text(encoding="utf-8")) if p.suffix == ".json" else {}).get("sample") or "-"), *review_samples(dt, n)] if y.is_file()), None)]]

    def mats(self, rows_, sc):
        return materials(self.s, rows_, self.schema if self.draft else sc, self.maps, self.layer, revise=self.revise, clue=self.clue)

    def state(self, m, ans, sc):
        """다시 물을 때 싣는 지금 — 대응표 · 필드 없는 열 · 초안이면 필드 · 관계까지."""
        return {**m, "unread": ans["unread"], **(as_fields(sc) if self.draft and sc else {})}

    def wrong(self, ans, sc):
        return BL.rows_problems(ans, self.s) + (BL.problems(ans, self.s, sc, self.layer) if BL.rows_ok(ans, self.s) and not ans["more"] else [])

    def met(self, ans, sc, put=None):
        """그 답 · 스키마로 이 표본에서 잰 기수(`cardinality.measure` — `check`가 적는다)."""
        k = json.dumps([{x: y for x, y in ans.items() if x != "said"}, sc], sort_keys=True, ensure_ascii=False)
        return self.g4l.setdefault(k, []) if put is None else self.g4l.update({k: put})

    def look(self, bad, ans, m, s, sc, sample, kept=()):
        """대응표 하나 · 스키마 하나 → 막음 — 어긋남 + 읽기 대조 + 관문."""
        fails, keep = kit(m, sc, sample) if sc and m else ([], {"docs": [], "g4l": []})
        if s is self.s:
            self.met(ans, sc, keep["g4l"])
        return BL.build(bad + (readback(m, s, sc) if m else []), fails, ans=ans, m=m, s=s, sc=sc, layer=self.layer, draft=self.draft, hr=ans["header"]["to"], clue=self.clue, kept=dict(kept), **keep)

    def check(self, ans, sc, kept=None):
        """답 → `(대응표, 막음)` — 행 번호가 표 밖이면 대응표 없이 · 등록된 스키마가 바뀌면 같은 doc_type의 다른 양식도 돌려 본다."""
        ok = BL.rows_ok(ans, self.s) and not ans["more"]
        m = to_map(ans, self.s, self.dt, self.name, prev=self.prev, words=self.words) if ok else None
        out = self.look(self.wrong(ans, sc), ans, m, self.s, sc, self.sample, self.kept if kept is None else kept)
        return m, out + (others(m, self.rest, self.dt, self.layer) if m else []) + (self.forms(sc) if m and self.schema and sc != self.schema else [])

    def forms(self, sc):
        """고친 스키마로 **다른 양식**을 등록 표본에 돌려 새로 막히는 것(처음 스키마로도 막히던 것은 뺀다)."""
        def one(n, p, x, sc_):
            k = (n, json.dumps(sc_, sort_keys=True, ensure_ascii=False))
            if k not in self.seen:
                if p.suffix == ".json":
                    m = json.loads(p.read_text(encoding="utf-8"))
                    s = Sheet(read(str(x)), m.get("sheet"))
                    m = at_sample(m, s)
                    s.heads = preflight.merged_names(s.sh, m["header_row"])
                    self.seen[k] = self.look(BL.contract(sc_, self.layer), as_answer(m), m, s, sc_, x)
                else:
                    self.seen[k] = [BL.other(c, lab, det) for c, lab, det in kit(p, sc_, x)[0]]
            return self.seen.pop(k) if any(b["code"] == BL.DEAD for b in self.seen[k]) else self.seen[k]      # 죽은 검사는 기억하지 않는다
        out = []
        for n, p, x in self.others:
            was = {b["key"] for b in one(n, p, x, self.schema)} if x else set()
            new = [b for b in one(n, p, x, sc) if b["key"] not in was or b["code"] == BL.DEAD] if x else []
            out += [BL.form(n, new)] if new else []
        return out

    def offer(self, ans, sc, blocks, props=()):
        """푸는 법마다 **이 표본에 대 본다**(LLM 0) — 그 막음이 사라지고 새 막음이 없을 때만 번호를 준다 · 판단의 제안(`props`)도 푸는 법 하나다."""
        for x in props:
            b = next((b for b in blocks if b["field"] == x["field"]), None)
            if b:
                want = BL.patch(sc, [x])
                o = next((o for o in b["opts"] if not o["sure"] and BL.apply(ans, sc, o["patch"], self.draft) == (ans, want)), None)
                if o is None:
                    b["opts"].append(o := {"label": BL.fix_text(x["field"], sc["fields"][x["field"]], want["fields"][x["field"]]), "patch": {"fix": [x]}, "sure": False})
                b["tip"] = (o, x["why"])
        have = {b["key"] for b in blocks}

        def one(b, o):
            left = [y for y in self.check(*BL.apply(ans, sc, o["patch"], self.draft), {**self.kept, **o["patch"].get("keep", {})})[1] if y["key"] == b["key"] or y["key"] not in have or y["code"] == BL.DEAD]
            return left and ("검사를 끝내지 못했다" if any(y["code"] == BL.DEAD for y in left) else "막음이 그대로다" if any(y["key"] == b["key"] for y in left) else "새로 막힌다: " + left[0]["title"])
        jobs = [(b, o) for b in blocks for o in b["opts"] if not o["sure"]]
        with ThreadPoolExecutor(4) as ex:
            for (_b, o), no in zip(jobs, ex.map(lambda j: one(*j), jobs)):
                o["no"] = no
        no = {id(o): i for i, (_b, o) in BL.number(blocks).items()}
        for b in blocks:
            o, why = b.get("tip") or (None, "")
            b["tip"] = (f"{no.get(id(o), o['label'])}" + (f" — {why}" if why else "")) if o else ""
        return blocks


def others(m, rest, dt, layer):
    """나머지 표본 — 그 대응표로 읽히나(헤더 지문 · 읽기 — 인입과 같은 검사 · B267) · 아니면 막음."""
    out, ad = [], table_read.MapAdapter(m)
    for name, raw, path in rest:
        try:
            ok, d = preflight.check(ad, raw)
            why = "" if ok and table_read.read(table_read.at(ad, d["fit"]).map, raw, guard=False) else d.get("reason") or "읽은 행 0"
        except Exception as e:                 # 읽기가 서지 않는다 — 까닭 그대로
            why = f"{type(e).__name__}: {e}"
        out += [BL.lone(name, why, path, dt, layer)] if why else []
    return out


def _round(d, sc, *, now=None, said=None):
    """판단 한 바퀴 — ① 행 찾기(헤더가 아직 안 보인다면 다음 행까지 · `LOOKS`번) → ② 그 헤더로 만든 재료로 열 맞추기 · 답이 어긋나면 까닭을 붙여
    한 번 더 · **관문이 막으면 그 까닭과 걸린 예 · 지금 초안을 붙여 한 번 더**(B272) · 돌려주는 것 `(답, 스키마, 어긋남, 대응표, 막음, 판단의 제안,
    다시 묻기 전 (대응표, 스키마))`. 등록된 스키마는 사람 말의 `fix`만 고친다 — 다시 물은 답의 `fix`는 제안이다."""
    s, dt = d.s, d.dt
    at, why = as_answer(now) if now else None, lambda bad: [f"{p}: {w}" + (f" (가까운 후보 {BL.said_near(n)})" if n else "") for p, w, n, _d in bad]
    looks = 1
    rows_, left = judge_rows(dt, s, now=at, said=said)
    while rows_["more"] and left and looks < LOOKS:
        looks += 1
        rows_, left = judge_rows(dt, s, looks=looks, now=at, said=said)
    bad = BL.rows_problems(rows_, s)
    if bad and not rows_["more"]:
        rows_, _left = judge_rows(dt, s, looks=looks, now=at, said=said, why=why(bad))
        bad = BL.rows_problems(rows_, s)
    if rows_["more"] or not BL.rows_ok(rows_, s):
        ans = {**rows_, **NONE, "said": rows_["said"]}
        return ans, sc, bad, *d.check(ans, sc), [], None
    tell, asked, base, first = [], set(), sc, None
    while True:
        got = judge(dt, d.mats(rows_, base), now=now, said=said, why=tell)
        seen = {x["col"] for x in got["columns"] + got["unread"]}
        ans = {**rows_, **got, "unread": got["unread"] + [{"col": c, "state": UNSURE, "why": "판단이 이 열을 답하지 않았다"} for c in s.cols if c not in seen]}
        props = [] if d.draft or (said and "관문" not in asked) else [x for x in ans["fix"] if x["field"] in base["fields"]]
        if d.draft:                            # 필드를 비워 답하면 지금 초안 그대로 — `fix`가 적은 필드만 고친다
            new = draft_schema(ans, dt, d.layer)
            sc = BL.patch(new if new["fields"] or not base else {**base, "edges": new["edges"] or base["edges"]}, ans["fix"])
        else:
            sc = base if props else BL.patch(base, ans["fix"])
        bad = d.wrong(ans, sc)
        again = "판단" if bad else "관문"
        if bad and not asked:                  # 답부터 고친다 — 관문은 어긋나지 않은 답에만 돌린다
            tell, base, now = why(bad), sc if d.draft else base, now or (d.state(to_map(ans, s, dt, d.name, prev=d.prev, words=d.words), ans, sc) if d.draft else None)
        else:
            m, blocks = d.check(ans, sc)
            if bad or "관문" in asked or all(b["code"] in ("표본", "양식", BL.DEAD) for b in blocks):
                break
            tell, base, now, first = [BL.tell(b) for b in blocks], sc, d.state(m, ans, sc), (m, sc)
        asked.add(again)
    done = {x["quote"] for x in rows_["said"] + got["said"] if x["done"]}        # 두 판단 가운데 하나라도 반영했으면 반영이다
    told = list({x["quote"]: {**x, "done": x["quote"] in done} for x in rows_["said"] + got["said"]}.values())
    return {**ans, "said": told}, sc, bad, m, blocks, props, first


def changed(d, a, old, new, said=None):
    """말(`said`) · 번호 뒤에 **실제로 바뀐 것**(B272) — 열의 짝 · 빈 칸 · 역할 · 스키마를 줄로 · 「✓」는 그 말이 가리킨 자리가 바뀌었을 때만 ·
    말이 가리키지 않은 자리가 바뀌면 그렇게 적는다 · 끝에 풀린 막음과 남은 막음."""
    (m, sc, blocks), (m2, sc2, blocks2) = old, new
    lines = (diff_lines(m, m2, d.s) if m and m2 else []) + (BL.schema_diff(sc, sc2) if sc else [])
    heard = lambda n: n | {x for mm in (m, m2) if mm for c, fs in mm["columns"].items() if n & set(fs or ()) for x in (f"{c}열", d.s.heads.get(c))}      # noqa: E731 — 필드를 헤더나 열로 부른 말
    lines = [(heard(n), t) for n, t in lines]
    moved = set().union(*(n for n, _t in lines))
    known = moved | set(((sc2 or {}).get("fields") or {})) | set(STRUCT) | {f"{c}열" for c in d.s.cols} | set(d.s.heads.values())
    hit = lambda q: {n for n in known if n and key(n) in key(q)}      # noqa: E731
    stood = not m and m2
    for x in () if said is None else said or [{"quote": a, "done": False, "why": "판단이 이 말을 어느 자리에도 옮기지 않았다"}]:
        ok = x["done"] and (stood or lines and (not hit(x["quote"]) or hit(x["quote"]) & moved))
        print(_screen.paint(f"   ✓ {x['quote']}" if ok else f"   ✗ {x['quote']} — 반영되지 않았다 · " + (x["why"] if not x["done"] and x["why"] else "바뀐 것이 없다(이미 그 상태면 그대로다)"), None if ok else "막음"))
    for n, t in lines:
        off = said is not None and hit(a) and not n & hit(a)
        print(_screen.paint(f"   {t}" + (" — 말이 가리키지 않은 자리다" if off else ""), "확인" if off else None))
    if not lines and said is not None:
        print("   행 번호가 섰다 — 대응표를 보인다" if stood else "   바뀐 것 없음")
    BL.tally(blocks, blocks2)


def notice(d, sc):
    """승인 앞 한 줄 — 등록된 스키마가 무엇이 바뀌고 어디까지 닿나."""
    blind = [n for n, _p, x in d.others if not x]
    print(_screen.paint(f"   스키마가 바뀐다 — {' · '.join(t for _n, t in BL.schema_diff(d.schema, sc))} · 다른 필드 그대로 · 같은 doc_type의 양식 {len(d.others) + 1} · "
                        f"넣은 문서 {len(registry.ingested_docs(d.dt))}건은 rebuild 때 바뀐다" + (f" · 등록 표본이 없어 대 보지 못한 양식 {', '.join(blind)}" if blind else ""), "확인"))


def run(dt, layer, samples, revise=False, hint="", roles=None):
    """`register generate` 표 갈래 — 한 화면에서 끝난다(승인자 이름까지) · `roles`는 등록 입구의 시트 역할 · `hint`는 첫 사람 말."""
    sample = Path(samples[0])
    got = [sample_raw(x, (roles or {}).get(str(Path(x).resolve())), dt, layer) for x in samples]
    s, rest = Sheet(got[0][0], bind=got[0][1]), [(Path(x).name, g[0], x) for x, g in zip(samples[1:], got[1:])]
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
    d = Desk(dt, layer, s, sample, rest, schema, schema is None or revise, revise, same[2] if same else None, name, [m for _n, _p, m in maps],
             clues(dt, schema) if registry.lookup(dt) else {}, [*old, *twin])
    d.words = [hint] if hint else []
    return _talk(d, at_sample(same[2], s) if same else None, [*old, *twin])


def _talk(d, now, slots):
    """한 화면의 문답 — 고칠 말(LLM) · 번호(코드 — LLM 0) · Enter(확정 · 막혔으면 다시 검사하고 짧게) · 승인자 이름."""
    s, dt, note = d.s, d.dt, {"clue": d.clue, "human": set()}
    ans, sc, bad, m, blocks, props, first = _round(d, None if d.draft else d.schema, now=now, said=d.words)
    if first and (ls := diff_lines(first[0], m, s) + BL.schema_diff(first[1], sc)):
        print(_screen.paint("   다시 판단해 바꿈 — " + " · ".join(t for _n, t in ls), "확인"))
        d.log = [t for _n, t in ls]
    while True:
        note["unread"], note["clash"] = ans["unread"], [g for g in d.met(ans, sc) if BL.clash(g, d.kept) == "확인"]
        d.root = d.root or (m and (m, sc))     # 사람이 고르기 전 — 승인 앞의 줄이 여기서부터 견준다
        screen(m, s, bad, d.offer(ans, sc, blocks, props), note, sc)
        while True:                            # 바뀌지 않는 답은 화면을 다시 그리지 않는다
            a = _screen.answer("   ▶ 고칠 말" + (" · 번호" if BL.number(blocks) else "") + "(Enter = 확정 · 「전체」 = 전 열 · q = 그만) > ", "text", eof=None,
                               need=_screen.need("register.table", "대응표", doc_type=dt))
            if a is None or a.lower() in ("q", "ㅂ"):
                print(f"   멈췄다 — 등재하지 않았다 · 다시: python -m cli.register generate {dt} {d.layer} {d.sample}")
                return 1
            if a == "전체":
                table(rows(m, s, bad, note, sc) if m else [], every=True)
            elif blocks and a.isdigit():
                b, o = BL.number(blocks).get(int(a)) or (None, None)
                if o is None or o["patch"].get("out"):
                    print(o["label"] if o else f"   {a}번은 없다 — 1 ~ {len(BL.number(blocks))}")
                    continue
                d.rest = [x for x in d.rest if x[0] != o["patch"].get("drop")]
                d.kept.update(o["patch"].get("keep", {}))
                ans2, sc2 = (ans, d.schema) if o["patch"].get("undo") else BL.apply(ans, sc, o["patch"], d.draft)
                (m2, new), bad2, props2, said = d.check(ans2, sc2), d.wrong(ans2, sc2), props, None
                print(f"   {a} — {o['label']}")
                break
            elif a:
                d.words.append(a)
                ans2, sc2, bad2, m2, new, props2, _first = _round(d, sc, now=d.state(m, ans, sc) if m else now, said=d.words)
                fresh = [b for b in bad2 if b[:2] not in [x[:2] for x in bad]]
                if fresh and (m or not BL.rows_ok(ans2, s)):      # 다시 물어도 어긋난다 — 그 말은 반영하지 않는다(대응표 그대로)
                    for p, w, n, _d in fresh:
                        print(_screen.paint(f"   ✗ {a} — 반영되지 않았다 · {p}: {w}" + (f" · 가까운 후보 {BL.said_near(n)}" if n else ""), "막음"))
                    d.words.pop()
                    BL.tally(blocks, blocks)
                    continue
                said = ans2["said"]
                break
            elif blocks:
                left = d.check(ans, sc)[1]     # 다른 창에서 별칭을 단 뒤일 수 있다 — 다시 재 본다
                if {b["key"] for b in left} == {b["key"] for b in blocks}:
                    BL.show(blocks, brief=True)
                    print(_screen.paint(f"   막는 것 {len(blocks)} — 번호나 말로 고친다(등재하지 않는다)", "막음"))
                    continue
                BL.tally(blocks, left)
                blocks = d.offer(ans, sc, left, props)
                BL.show(blocks)
            else:
                return _seal(d, m, sc, note["clash"], sum(r[3] == UNSURE for r in rows(m, s, bad, note)), slots)
        changed(d, a, (m, sc, blocks), (m2, sc2, new), said)
        note["human"] |= {c for c in s.cols if m and m2 and m["columns"].get(c) != m2["columns"].get(c)}
        ans, sc, bad, m, blocks, props = ans2, sc2, bad2, m2, new, props2


def _seal(d, m, sc, hits, n, slots):
    """승인 — LLM이 바꾼 것 · 사람이 고른 것 · 부딪치는 속성(B273) → 등록된 스키마가 바뀌면 그 줄 · 승인자 이름 없이는 쓰지 않는다."""
    mine = [t for _n, t in diff_lines(d.root[0], m, d.s) + BL.schema_diff(d.root[1], sc)] + [f"{g['field']}: 속성 그대로 둔다(부딪치는 {g['split']}곳)" for g in hits if d.kept.get(g["field"]) == g["split"]]
    print(*(f"   {who} — {t}\n" for who, ls in (("LLM이 바꿈", d.log), ("사람이 고름", mine)) for t in ls), sep="", end="")
    attrs = [f for f in table_read.fields_of(m) if (sc["fields"].get(f) or {}).get("role") == "attribute"]
    print(_screen.paint(f"   속성 — {' · '.join(attrs) or '없음'} | 값이 부딪치는 속성: " + (" · ".join(f"{g['field']} {g['split']}곳" for g in hits) or "없음"), "확인" if hits else None))
    new = d.schema and sc != d.schema
    if new:
        notice(d, sc)
    by = _screen.answer((f"   모르겠음 {n}열은 읽지 않음으로 간다 · " if n else "   ") + "승인자 이름 > ", "text", eof=None, need=_screen.need("register.table", "승인", doc_type=d.dt))
    if not by:
        print("   승인자 없이 등재하지 않는다 — 멈췄다")
        return 1
    return confirm(d.dt, d.layer, m, sc if d.draft or new else None, by, d.sample, slots=slots, keep=not d.draft)


def confirm(dt, layer, m, schema, by, sample, slots=(), keep=False):
    at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    m = {**m, "approved": {"by": by, "at": at}, "sample": str(sample),
         "approved_blank": {f: {**v, "by": by, "at": at} for f, v in (m.get("approved_blank") or {}).items()}}
    mp = paths.ensure(paths.maps(dt, f"{m['name']}.json"))
    _write(mp, m)
    rel = f"schemas/{dt}.json"
    if schema is not None:
        sp = paths.ensure(paths.schemas(f"{dt}.json"))           # `keep` — 고친 필드 말고는 글자까지 그대로(들여쓰기도 있던 파일의 것 · B272)
        pad = re.search(r"\n( +)", sp.read_text(encoding="utf-8")) if keep and sp.is_file() else None
        _write(sp, schema, len(pad[1]) if pad else 1)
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


def _write(p, obj, pad=1):
    store.atomic_write_bytes(p, (json.dumps(obj, ensure_ascii=False, indent=pad, default=store.plain) + "\n").encode("utf-8"))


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
