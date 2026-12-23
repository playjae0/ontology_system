# -*- coding: utf-8 -*-
"""칸 1.4 — **공용 표 읽기**(B265): 대응표(`registry/maps/<doc_type>/<이름>.json`)가 곧 어댑터다 · 읽기 코드는 이 한 벌.

대응표대로 **있는 그대로** 읽는다 — 병합은 펼친다(보이는 값) · 빈 칸과 〃는 값을 바꾸지 않는다 · 데이터 시작부터 시트 끝까지 읽고
표본의 꼬리 · 건너뛴 행과 **꼴이 같은 행만** 뺀다(표본의 행 번호로 자르지 않는다 — B267 · 이 문서에서의 열과 헤더 행은 `at`이 옮긴다 — B270) · 전 열이 빈 행만 빈 행이다. 빈 칸의 뜻이 「윗행과 같음」(사람이 승인한 필드)인 빈 칸과 〃 칸은 값 칸을 빈 채 두고
조각에 **맥락 표지** `carried: {필드: {"value", "row"}}`를 단다 — 그 값을 좌표 · 관계에 쓰는 것은 구축이다(`core/build/table.py`).

옛 `.py` 어댑터도 `load`가 같이 받는다(이행 목록에 남은 것 — `cli/register/table.migrate`) · 파서는 core를 모른다(손잡이는 주입).
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from parser import normalizer
from parser.namefold import key

#: 안전망 문턱 — 인입 문서의 필드별 빈 칸 비율이 등록 때보다 이만큼 이상 늘면 그 문서를 멈춘다 · 줄면 한 줄 참고(손잡이 `blank_rate_gap` · B266)
BLANK_RATE_GAP = 0.3
#: 빈 칸의 뜻 — 닫힌 넷(문서 2)
CARRY, UP, NONE, MUST = "윗행과 같음", "상위까지만 앎", "값 없음", "있어야 하는데 없음"
MEANINGS = (CARRY, UP, NONE, MUST)
#: 맥락 표지 키(구조 키 — `core/build/loop.STRUCTURAL`)
MARK = "carried"
#: 출처 꼬리 — 맥락 값을 쓴 칸의 출처 `{문서}#{위치} 맥락 R<n>`(구축이 단다 · 출처로 행을 찾는 자리는 `prov_core`로 뗀다)
TAIL = " 맥락 R"
#: 상위 경계의 차례 — 좌표 둘 · 그 밖의 필드의 상위는 이 둘 중 대응표에 든 가장 아래
PARENTS = ("process_group", "process_ref")
FORM = "map"


class SafetyStop(ValueError):
    """안전망 — 빈 칸 비율이 등록 때보다 손잡이 이상 늘었다 · 파싱은 그 문서를 멈추고 사유를 보고한다."""


def load(path):
    """어댑터 하나 — `.json`이면 대응표(`MapAdapter`) · `.py`면 옛 어댑터 모듈(목록에 남은 것)."""
    p = Path(path)
    if p.suffix == ".json":
        return MapAdapter(json.loads(p.read_text(encoding="utf-8")), p)
    spec = importlib.util.spec_from_file_location(f"ad_{p.stem}", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MapAdapter:
    """`pipeline.parse`가 받는 어댑터 객체 — `ADAPTER`(지문 · 시트 · 복수값) + `extract(raw)`."""

    def __init__(self, m, path=None):
        self.map, self.path = m, path
        self.ADAPTER = adapter_of(m)

    def extract(self, raw):
        return read(self.map, raw)


def fields_of(m):
    """`{필드: [열 …]}` — 한 필드 여러 열 · 한 열 여러 필드 · 안 읽는 열은 없다(열 차례)."""
    out, cols = {}, m.get("columns") or {}
    for c in cols if m.get("placed") else sorted(cols, key=_cidx):        # 옮긴 대응표는 등록 때의 열 차례다(B270)
        for f in m["columns"][c] or []:
            out.setdefault(f, []).append(c)
    return out


def at(adapter, fit):
    """**맞춘 자리로 읽는 어댑터**(B270) — 대응표의 열 · 헤더 행 · 데이터 시작 · 꼬리 꼴 · 건너뛸 꼴을 이 문서의 열로 옮긴다(저장된 대응표는
    그대로 · 새 열은 읽지 않는다). 자리가 같으면 · 옛 어댑터면 그대로. 주석은 열이 옮겨져도 제자리에 적히므로 꼴은 등록 때 열문자의 것도 같이 든다."""
    m = getattr(adapter, "map", None)
    if not m or fit["same"]:
        return adapter
    to, cols = fit["columns"], sorted(m["columns"], key=_cidx)
    tail, skip = m.get("tail_shape") or [], m.get("skip_shape") or []
    moved = [sorted((to[c] for c in x if c in to), key=_cidx) for x in tail]
    out = {**m, "placed": True, "header_row": fit["header_row"], "data_start_row": fit["data_start_row"], "columns": {**{to[c]: m["columns"][c] for c in cols if c in to}, **{c: [] for c in fit["rest"]}},
           "evidence": [{**x, "what": f"col {to[x['what'][4:]]}"} if str(x.get("what")).startswith("col ") and x["what"][4:] in to else x for x in m.get("evidence") or []],
           "tail_shape": [x for x in moved if x], "tail_kept": [x for x in tail if x not in moved],
           "skip_shape": [y for x in skip for y in ({to[c]: v for c, v in x.items() if c in to}, x) if y]}
    return MapAdapter(out, adapter.path)


def adapter_of(m):
    hr = m.get("header_row")
    named = {f: cs[0] for f, cs in fields_of(m).items()}
    return {"doc_type": m["doc_type"], "adapter_version": f"map-{m.get('name')}-{m.get('map_version', 1)}",
            "payload_kind": "table", "form": FORM, "map": m.get("name"),
            "expects": {**_named(m), "header_row": hr,
                        "header_labels": list(m.get("header_labels") or []), "data_start_row": m.get("data_start_row"),
                        "columns": named, "multi_value_fields": list(m.get("multi_value_fields") or []),
                        "multi_value_seps": list(m.get("multi_value_seps") or normalizer.DEFAULT_SEPS),
                        "multi_value_groups": list(m.get("multi_value_groups") or [])},
            "blank": meanings(m)}


def meanings(m):
    """필드마다 **지금 쓰이는** 빈 칸의 뜻 — 승인 안 된 「윗행과 같음」은 「있어야 하는데 없음」이다(구축이 그 행만 `missing_field`)."""
    ok = m.get("approved_blank") or {}
    return {f: (MUST if v == CARRY and f not in ok else v) for f, v in (m.get("blank") or {}).items()}


def _cidx(c):
    n = 0
    for ch in str(c):
        n = n * 26 + ord(ch.upper()) - 64
    return n


def _named(m):
    """대응표의 시트 — 이름이 묶였으면 그 이름(그 이름이 없고 문서의 시트가 하나면 그 시트 — `lone`) · 아니면 생략(유일한 시트)."""
    return {"sheet": m["sheet"], "lone": True} if m.get("sheet") else {}


def _sheet(m, raw):
    from parser.reader import sheet_of
    return sheet_of(raw, _named(m))[0] or {}


class _Grid:
    """시트 하나의 행 꼴 — 읽는 값(병합 펼침) · 찬 열 집합(가로 병합은 첫 열만) · 적힌 글자(펼치지 않음)."""

    def __init__(self, m, raw):
        self.sh = _sheet(m, raw)
        self.own, self.cells = self.sh.get("cells") or {}, normalizer.expand_merged(self.sh)
        self.cols = sorted(m.get("columns") or {}, key=_cidx)
        self.first, self.last = int(m.get("data_start_row") or 1), int(self.sh.get("max_row") or 0)
        box = [[normalizer._idx(x) for x in str(g).split(":", 1)] for g in self.sh.get("merged") or [] if ":" in str(g)]
        self.side = {f"{normalizer._col(c)}{r}" for (c1, r1), (c2, r2) in box for r in range(r1, r2 + 1) for c in range(c1 + 1, c2 + 1)}

    def values(self, r, cells=None):
        cells = self.cells if cells is None else cells
        return {c: "" if cells.get(f"{c}{r}") is None else str(cells.get(f"{c}{r}")).strip() for c in self.cols}

    def filled(self, r):
        return {c for c, v in self.values(r).items() if v and f"{c}{r}" not in self.side}

    def written(self, r):
        return {c: v for c, v in self.values(r, self.own).items() if v}


def shapes(m, raw, end, skip):
    """표본의 끝 행 · 건너뛴 행 → **꼴**(B267 — 다른 문서에는 행 번호가 아니라 이 꼴을 댄다): 꼬리 행마다 찬 열 집합 · 건너뛴 행마다
    열 → 적힌 글자. 표본의 데이터 행이 드는 집합은 꼬리 꼴로 적지 않는다 — 데이터와 가를 수 없으면 읽는다(잃지 않는 쪽)."""
    g = _Grid(m, raw)
    data = [x for r in range(g.first, end + 1) if r not in skip for x in [g.filled(r)] if x]
    tail = {tuple(sorted(x, key=_cidx)) for r in range(end + 1, g.last + 1) for x in [g.filled(r)] if x and not any(d <= x for d in data)}
    skips = [x for r in skip for x in [g.written(r)] if x]
    return {"tail_shape": sorted(map(list, tail)), "skip_shape": [x for i, x in enumerate(skips) if x not in skips[:i]]}


def cut(m, raw):
    """`(데이터 행 [(행, {열: 글자})], 꼬리로 뺀 행, 건너뛴 행)` — 데이터 시작 ~ 시트 끝 · 맨 아래에서 꼬리 꼴에 드는 행이 이어지는
    동안만 빼고 · 건너뛸 행은 찬 열과 글자가 같은 행만 · 전 열이 빈 행은 뺀다. 꼴 기록이 없는 대응표는 시트 끝까지 다 읽는다."""
    g = _Grid(m, raw)
    tails, kept = [set(x) for x in m.get("tail_shape") or []], [set(x) for x in m.get("tail_kept") or []]
    fold = (lambda x: {c: key(v) for c, v in x.items()}) if m.get("placed") else (lambda x: x)      # 옮긴 대응표 — 되풀이된 헤더의 띄어쓰기도 접는다
    skips, last, tail = [fold(x) for x in m.get("skip_shape") or []], g.last, []
    if kept:                                                 # 등록 때 열문자의 꼬리 꼴 — 맨 아래 말고도 그 꼴의 행이 있으면 데이터다(잃지 않는 쪽)
        end = next((r for r in range(g.last, g.first - 1, -1) if (x := g.filled(r)) and not any(x <= t for t in tails + kept)), g.first - 1)
        tails += [t for t in kept if not any((x := g.filled(r)) and x <= t for r in range(g.first, end))]
    while tails and last >= g.first:
        x = g.filled(last)
        if x and not any(x <= t for t in tails):
            break
        tail += [last] if x else []
        last -= 1
    out, gone = [], []
    for r in range(g.first, last + 1):
        vs = g.values(r)
        if skips and fold(g.written(r)) in skips:
            gone.append(r)
        elif any(vs.values()):
            out.append((r, vs))
    return out, sorted(tail), gone


def rows(m, raw):
    """데이터 행만(`cut`의 첫째)."""
    return cut(m, raw)[0]


def _parent(f, fs):
    """상위 경계 필드 — 좌표 둘의 차례에서 그 필드 바로 위 · 그 밖의 필드는 대응표에 든 가장 아래 좌표(없으면 상위 없음)."""
    chain = [p for p in PARENTS if p in fs]
    if f in chain:
        i = chain.index(f)
        return chain[i - 1] if i else None
    return chain[-1] if chain else None


def read(m, raw, *, guard=True):
    """대응표로 읽은 조각 — 값은 있는 그대로 · 승인한 연속과 〃는 맥락 표지 · `guard`면 안전망(빈 칸 비율)을 잰다."""
    sh = _sheet(m, raw)
    fs = fields_of(m)
    carry = {f for f, v in (m.get("blank") or {}).items() if v == CARRY and f in (m.get("approved_blank") or {})}
    ints = set(m.get("int_fields") or ())
    last, eff_prev, out = {}, {}, []
    data, tail, gone = cut(m, raw)
    if guard:
        if tail or gone:
            print(f"   끝 뒤 {len(tail)}행 읽지 않음(꼬리 꼴) · 건너뜀 {len(gone)}행")
        _guard(m, data)
    for r, vs in data:
        rec, mark = {}, {}
        for f, cs in fs.items():
            got = [vs[c] for c in cs if vs[c]]
            rec[f] = "\n".join(got)
        eff = {}
        for f in [p for p in PARENTS if p in fs] + [f for f in fs if f not in PARENTS]:   # 상위가 먼저다(상위 경계는 상위의 맥락까지 본 값)
            v = rec[f]
            par = _parent(f, fs)
            if v.strip() in normalizer.DITTO and f in last:
                mark[f] = {"value": last[f][0], "row": last[f][1]}
                rec[f] = ""
            elif v == "" and f in carry and f in last and (par is None or eff.get(par) == eff_prev.get(f)):
                mark[f] = {"value": last[f][0], "row": last[f][1]}
            elif v and v.strip() not in normalizer.DITTO:
                last[f] = (v, r)
                eff_prev[f] = eff.get(par) if par else None
            eff[f] = mark[f]["value"] if f in mark else rec[f]
        for f in ints:                                     # 숫자 필드 — 값 · 맥락 값 둘 다(옛 읽기의 int 변환과 같다)
            if isinstance(rec.get(f), str) and rec[f].isdigit():
                rec[f] = int(rec[f])
            if f in mark and str(mark[f]["value"]).isdigit():
                mark[f]["value"] = int(mark[f]["value"])
        if "context" in rec:
            if rec["context"]:
                rec["context"] = {m.get("context_key") or "값": rec["context"]}
            else:
                del rec["context"]
        rec["source_locator"] = "%s!R%d" % (sh.get("name", "sheet"), r)
        if mark:
            rec[MARK] = mark
        out.append(rec)
    return out


def blank_rates(m, raw=None, data=None):
    """필드마다 빈 칸 비율(데이터 행 중 빈 칸 — 〃는 값이다) — 등록 때 사실 · 안전망의 기준."""
    data = rows(m, raw) if data is None else data
    n = len(data) or 1
    return {f: round(sum(not any(vs[c] for c in cs) for _r, vs in data) / n, 3) for f, cs in fields_of(m).items()}


def _guard(m, data):
    base = m.get("blank_rate") or {}
    now = blank_rates(m, data=data)
    bad = [(f, now[f], base[f]) for f in now if f in base and now[f] - base[f] >= BLANK_RATE_GAP]
    for f in (f for f in now if f in base and base[f] - now[f] >= BLANK_RATE_GAP):   # 줄었다 — 대개 정상(더 채운 문서) · 멈추지 않는다(B266)
        print(f"   안전망 참고 — '{f}' 빈 칸 {now[f]:.0%}(등록 때 {base[f]:.0%}) · 줄었다 — 멈추지 않음")
    if bad:
        raise SafetyStop("안전망 — " + " · ".join(f"'{f}' 빈 칸 {a:.0%}(등록 때 {b:.0%})" for f, a, b in bad)
                         + f" · 차이 손잡이 blank_rate_gap {BLANK_RATE_GAP} 이상 — 대응표 '{m.get('name')}'와 다른 문서다 · 이 문서를 멈춘다"
                         + f"\n  ▶ 다음 줄 — 이 문서로 다시 등록한다: python -m cli.register generate {m['doc_type']} <층> <이 문서>")


def records(adapter, raw):
    """읽기 한 벌(대조용 — 이행 · 등록 검사) — 읽음 시트 하나 → extract → 정규화(복수값 · 옛 어댑터의 이어받기)."""
    from parser.reader import sheet_of
    exp = adapter.ADAPTER.get("expects") or {}
    if len(raw.get("sheets") or []) > 1:
        sh = sheet_of(raw, exp)[0]
        raw = {**raw, "sheets": [sh]} if sh else raw
    recs = adapter.extract(raw)
    return normalizer.normalize(recs, multi_fields=list(exp.get("multi_value_fields") or []), seps=exp.get("multi_value_seps"),
                                groups=exp.get("multi_value_groups") or (), fill=exp.get("fill_down"))[0]


def seen(rec):
    """맥락 표지까지 본 값 — 표지의 값을 그 칸에 놓고 표지는 뺀다(대조 · 구축이 쓰는 한 자리)."""
    out = {k: v for k, v in rec.items() if k != MARK}
    for f, c in (rec.get(MARK) or {}).items():
        out[f] = c["value"]
    return out


def prov_core(prov):
    """출처에서 맥락 꼬리를 뗀 `{문서}#{위치}` — 출처로 행 · 극성을 찾는 자리가 쓴다(B265)."""
    s = str(prov)
    i = s.find(TAIL)
    return s[:i] if i >= 0 else s
