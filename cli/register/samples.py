# -*- coding: utf-8 -*-
"""칸 1.2 · 1.4 · 1.6 — **등록 표본** — 시트 역할(인입과 같은 관문을 표본마다 — B86 ⑤) · 표 등록 판단의 재료(아래쪽 — B269).

사내 실측(2026-09-23): 시트 수십 장짜리 산문 엑셀을 `register generate`로 등록하면
검수 리허설과 킷 관문이 **시트 전부**를 돌았다 — 추출 리허설을 켜면 가격·일정 시트까지
추출 LLM을 탔고, 그 시점에 표본이 `data/`에 인입됐다. B83이 관문을 `ingest-file`·
`parse run`에만 붙였다.

등록은 「이 **종류**를 어떻게 읽나」라 시트를 정하는 자리가 아니다 — 다만 **표본도
문서 하나**이므로 인입과 같은 관문(`cli/sheet_gate.gate`)을 건다. 답은 같은 자리
(`registry/sheet_roles/<doc_id>.json` — 리허설은 운영 doc_id를 쓴다 · B55 ⑤)에 남아
**같은 파일을 나중에 인입하면 다시 묻지 않는다.**
"""
from __future__ import annotations

import datetime
import json
import tempfile
from pathlib import Path

from cli import sheet_gate as SG
from core import paths
from core.graph import GraphStore
from core.state import catalog, registry, sheets as SH
from core.state.bootstrap import coord_layer
from core.state.config_grammar import read_json
from cli.register import draft as draft_mod
from parser import normalizer, preflight, table_read, tagger
from parser.namefold import key
from parser.reader import read, sheet_of


def _kind_of(st, kind=None):
    """갈래(B214 ①) — **등록 스키마**(`kind` — `--variant` · `--revise`) → **작업 자리 초안 스키마** → 둘 다 없으면 None
    (관문이 읽음 시트에서만 형태를 잰다 — `sheet_gate.one_form` · `draft.read_sample(judge=True)`)."""
    sc = (st or {}).get("schema")
    if sc and draft_mod._at(sc).exists():
        return json.loads(draft_mod._at(sc).read_text(encoding="utf-8")).get("payload_kind") or "table"   # 생략 = 표
    return kind


def _adapters(doc_type):
    """등록된 doc_type(변형 이름이면 그 doc_type)의 어댑터 전부 — 읽음 제안의 헤더 지문(B214 ③) · 첫째가 기본 변형."""
    from core.state import registry
    return [registry.at(v["adapter"]) for _n, v in registry.variants_of(doc_type.split(registry.VARIANT_SEP)[0])]


def sample_roles(doc_type, st, samples, *, spec=None, layer=None, kind=None):
    """표본마다 관문을 걸고 `{표본 절대 경로: 역할}`을 돌려준다(역할 없는 표본은 빠진다).

    `--sheets`는 **표본이 하나일 때만** 받는다 — 번호는 문서마다 다른 시트를 가리킨다
    (D-164 ③과 같은 이유). 비대화형이면 인입과 같이 **상태 거부**다.
    """
    from cli.ingest import doc_id_of              # 리허설도 운영 doc_id다 (B55 ⑤)
    hold(doc_type, samples)                       # 이미 인입된 표본은 운영 기록을 쓰지 않는다 (B116 ①)
    if spec and len(samples) > 1:
        raise SystemExit("[등록] --sheets는 표본이 하나일 때만 준다 — 표본이 여럿이면 "  # [사용법]
                         "표본마다 관문이 뜬다(문서마다 시트 자리가 다르다)")
    lay = layer or (st or {}).get("layer") or "<층>"
    out = {}
    for s in samples:
        roles, stop = SG.gate(
            s, doc_id_of(s), _kind_of(st, kind), spec=spec, ask=True, adapters=_adapters(doc_type),
            retry=f"python -m cli.register generate {doc_type} {lay} {s}",
            flag_cmd=(f"python -m cli.register generate {doc_type} {lay} {s} "
                      f'--sheets "{{sheets}}"'))
        if stop is not None:
            raise SystemExit(f"[등록] 표본 {Path(s).name}의 시트 역할이 정해지지 않았다 — "  # [상태]
                             f"{stop['reason']}\n"
                             f"  근거 — {paths.show(SH.path(doc_id_of(s)))} 없음\n"
                             f"  ▶ 다음 줄 — 위 블록의 `--sheets \"…\"` 줄, 또는 터미널에서: "
                             f"python -m cli.register generate {doc_type} {lay} {s}")
        if roles:
            out[str(Path(s).resolve())] = roles
    return out


def _read_sheet(roles):
    """시트 둘 이상인 표본의 읽음 시트 이름(하나일 때) 또는 None."""
    reads = [n for n, r in (roles or {}).items() if r == "read"]
    return reads[0] if len(roles or {}) >= 2 and len(reads) == 1 else None


def read_sheet(sample):
    """표본 하나의 읽음 시트 — 등록 입구(`sample_roles`)가 기록한 시트 역할에서(B251 — 컬럼 대응표 · 조립 어댑터) · 시트 하나면 None."""
    from cli.ingest import doc_id_of
    return _read_sheet(SH.roles_of(doc_id_of(sample)))


def sheet_fact(roles_map, kind):
    """**생성 입력의 사실 한 줄**(B214 ④) — 표 계열 · 시트 둘 이상인 표본의 읽음 시트 · 아니면 빈 글.
    계열을 모르면(새 등록) 그 읽음 시트 하나만 형태를 잰다."""
    from parser import form as form_mod, reader as reader_mod
    out = []
    for s, roles in (roles_map or {}).items():
        n = _read_sheet(roles)
        if n and (kind or form_mod.judge_sheets(reader_mod.read(s)).get(n)) == form_mod.TABLE:
            out.append(f"[시트 역할 기록] {Path(s).name}: 읽을 시트 '{n}' — 어댑터 `expects.sheet`에 이 이름을 적는다")
    return "\n".join(dict.fromkeys(out))


def sheet_check(st, roles_map, ok, out):
    """**G4S**(B214 ④) — 표 계열 · 시트 둘 이상인 표본이 있는데 초안 어댑터에 `expects.sheet`가 없으면 FAIL · `(ok, out)`."""
    need = [n for n in map(_read_sheet, (roles_map or {}).values()) if n]
    if _kind_of(st) != "table" or not need:
        return ok, out
    from cli import scan
    try:
        have = (scan._load(draft_mod._at(st["adapter"])).ADAPTER.get("expects") or {}).get("sheet")
    except Exception:                            # noqa: BLE001 — 못 읽는 초안은 다른 관문이 말한다
        have = None
    line = (f"  [{'PASS' if have else 'FAIL'}] G4S  여러 시트 표본의 표 어댑터는 expects.sheet로 읽을 시트를 적는다  — "
            + (f"expects.sheet '{have}'" if have else f"expects.sheet 없음 — 읽을 시트 '{need[0]}'(시트 역할 기록)를 expects.sheet에"))
    return ok and bool(have), out.rstrip("\n") + "\n" + line + "\n"


def hold(doc_type, samples):
    """**이미 인입된 표본의 시트 역할은 그 등록의 검수 자리에서**(B116 ① — 등록은 운영 상태 중 등록 자리만 바꾼다):
    `registry/review/<dt>/sheet_roles/<doc_id>.json` · 비어 있으면 운영 기록을 읽기만 한다. 아직 넣지 않은 표본은
    지금 그대로 운영 기록에 쓴다 — 같은 파일을 나중에 인입하면 다시 묻지 않는다(B86 ⑤)."""
    from cli.ingest import doc_id_of
    from core.state import store
    reg = store.read(store.DOC_REGISTRY, {})
    SH.hold({doc_id_of(s): paths.review(doc_type, SH.DIRNAME, f"{doc_id_of(s)}.json")
             for s in samples if doc_id_of(s) in reg})


def held_spec(doc_id):
    """겹침 자리의 역할이 운영 기록과 다르면 그 역할의 `--sheets` 문자열(시트 순서 번호) · 같거나 겹침이 없으면 None."""
    p = SH.path(doc_id)
    if p == SH.operational(doc_id) or not p.exists():
        return None
    held = (SH.read(doc_id) or {}).get("sheets") or {}
    op = json.loads(SH.operational(doc_id).read_text(encoding="utf-8")).get("sheets") \
        if SH.operational(doc_id).exists() else None
    if held == op:
        return None
    return " ".join(f"{i}:{r}" for i, r in enumerate(held.values(), 1))


def roles_file(roles_map):
    """킷에 건넬 **역할 표 파일** — 관문 임시 파일이다(관문 산출은 관문이 치운다).

    킷은 `core`를 모르고 doc_id 규칙도 모른다 — 그래서 표본의 **절대 경로**를 키로
    건넨다. 비어 있으면 파일을 만들지 않는다(`None`).
    """
    if not roles_map:
        return None
    fd, name = tempfile.mkstemp(prefix="gate_sheet_roles_", suffix=".json")
    with open(fd, "w", encoding="utf-8") as f:
        json.dump(roles_map, f, ensure_ascii=False)
    return name


# ================================================================ 표 등록의 판단 재료(B269) — 사실만 · 헤더를 추측하지 않는다
#: 대응표 필드로 쓰는 구조 필드(스키마 밖 — `core/build/loop.STRUCTURAL`의 표 몫)
STRUCT = ("process_group", "process_ref", "process_no", "electrode_type", "context")
FIELD_KEYS = ("role", "category", "attach_to_field", "attr_name", "target_category", "target_layer", "optional", "contextual")
#: ① 행 찾기가 한 번에 보는 행 · 끝 쪽 행 · 묻는 횟수 — ② 열마다 값 예 · 빈 칸 보기 창 · 자르는 글자 수
WINDOW, TAIL, LOOKS, EXAMPLES, WINDOWS, CUT = 40, 30, 3, 5, 3, 60
REVISE, REVISE_EDGES = "다시 판단할 스키마", "다시 판단할 관계"


def _t(v):
    return v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else "" if v is None else str(v).strip()


def _flat(v, n=None):
    """한 줄 글 — 줄바꿈 · 겹친 빈칸은 한 칸 · `n`을 넘으면 `…`."""
    x = " ".join(_t(v).split())
    return x[:n] + "…" if n and len(x) > n else x


class Sheet:
    """표본 시트 하나 — 병합 펼친 보이는 값 · 적힌 그대로의 행 · 열 목록 · 글자 대조."""

    def __init__(self, raw, sheet=None, bind=None):
        self.raw, self.bind = raw, bind          # bind — 대응표에 묶을 시트 이름(통합문서의 시트가 하나면 None · B267)
        self.sh = sheet_of(raw, {"sheet": sheet} if sheet else {})[0] or {}
        self.cells = normalizer.expand_merged(self.sh)
        self.R, self.C = int(self.sh.get("max_row") or 0), int(self.sh.get("max_col") or 0)
        self.cols = [preflight._col(i) for i in range(1, self.C + 1)]
        self.heads, self.box, self.under = {}, {}, set()      # 헤더 이름(① 뒤) · 병합 첫 칸 → 범위 · 병합에 덮인 칸
        for g in (str(g) for g in self.sh.get("merged") or [] if ":" in str(g)):
            (c1, r1), (c2, r2) = (preflight._idx(x) for x in g.split(":", 1))
            self.box[f"{preflight._col(c1)}{r1}"] = f"[{g}]"
            self.under |= {f"{preflight._col(c)}{r}" for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)} - {f"{preflight._col(c1)}{r1}"}

    def v(self, c, r):
        return self.cells.get(f"{c}{r}")

    def t(self, c, r):
        return _t(self.v(c, r))

    def own(self, c, r):
        """적힌 글자 — 병합을 펼치지 않는다(덮인 칸은 빈 글)."""
        a = f"{c}{r}"
        return "" if a in self.under else _flat((self.sh.get("cells") or {}).get(a))

    def filled(self, r):
        return [c for c in self.cols if self.t(c, r)]

    def line(self, r):
        """행 하나 적힌 그대로 — `행: 열=글자 | …` · 병합은 첫 칸에만 범위와 함께 · 긴 글자는 자른다."""
        got = [f"{c}{self.box.get(f'{c}{r}', '')}={_flat(self.own(c, r), CUT)}" for c in self.cols if self.own(c, r)]
        return f"{r}: " + (" | ".join(got) or "(위 병합이 이어지는 행)")

    def has(self, q, cols=None, rows=None):
        q = _flat(q).rstrip("…")
        return bool(q) and (any(q in _flat(self.v(c, r)) for c in (cols or self.cols) for r in (rows or range(1, self.R + 1)))
                            or any(q in self.heads.get(c, "") for c in (cols or self.cols)))    # 두 줄 헤더의 「위 › 아래」도 인용이다


def rows_input(s, looks=1):
    """① 행 찾기의 입력 — `(표본, 아직 안 보인 행이 있나)`: 빈 행을 뺀 앞 `WINDOW × looks`행 · 표 끝 쪽(앞에 보인 행은 뺀다) · 긴 빈 줄."""
    live = [r for r in range(1, s.R + 1) if s.filled(r)]
    top = live[:WINDOW * looks]
    gaps = sorted(((b - a - 1, a) for a, b in zip([0, *live], live) if b - a > 1), key=lambda x: (-x[0], x[1]))[:3]
    return {"시트": s.sh.get("name"), "행 수": s.R, "열 수": s.C, "행": [s.line(r) for r in top],
            "보인 행": f"{len(top)} / 글자 있는 행 {len(live)}", "표 끝 쪽": [s.line(r) for r in live[-TAIL:] if r not in top],
            "긴 빈 줄": [f"{a + 1}~{a + n}행" for n, a in gaps]}, len(live) > len(top)


def _forms(dt):
    """그 doc_type의 등록된 표 양식마다 `(어댑터, 표본 원시 또는 None)` — 대응표와 옛 `.py` 둘 다 · 못 여는 양식은 뺀다."""
    for name, v in registry.variants_of(dt):
        p = registry.at(v.get("adapter") or "")
        try:
            ad = table_read.load(p)
            if ad.ADAPTER.get("payload_kind") != "table":
                continue
        except Exception:                      # 못 여는 양식 — 단서가 없을 뿐이다
            continue
        smp = [Path(getattr(ad, "map", {}).get("sample") or "-"), *review_samples(dt, name)]
        try:
            yield ad, next((read(str(x)) for x in smp if x.is_file()), None)
        except Exception:                      # 깨진 표본 — 헤더는 등록 기록에서
            yield ad, None


def review_samples(dt, variant):
    """등록 표본의 자리 — 검수 상태 `review/<doc_type>[@변형]/state.json`."""
    d = paths.review(dt if variant == registry.BASE_VARIANT else f"{dt}{registry.VARIANT_SEP}{variant}")
    st = json.loads((d / "state.json").read_text(encoding="utf-8")) if (d / "state.json").exists() else {}
    return [Path(registry.at(x)) for x in st.get("samples") or []]


def clues(dt, schema):
    """필드마다 **기존 헤더 · 기존 값 예 셋** — 등록된 양식 전부에서: 헤더는 그 필드로 읽던 열의 글자 · 값은 등록 표본을 그 양식으로 읽은 것 ·
    표본이 없으면 그래프의 그 doc_type 값 · 없으면 빈 목록."""
    out = {}
    put = lambda f, k, xs: out.setdefault(f, {"기존 헤더": [], "기존 값 예": []})[k].extend(x for x in xs if x and x not in out[f][k])   # noqa: E731
    for ad, raw in _forms(dt):
        exp, m, vals = ad.ADAPTER.get("expects") or {}, getattr(ad, "map", None), []
        cols = table_read.fields_of(m) if m else {f: [c] if isinstance(c, str) else list(c) for f, c in (exp.get("columns") or {}).items()}
        labs = exp.get("header_labels") or []
        names = {c: labs[i - 1] for cs in cols.values() for c in cs if preflight.COL_LETTERS.match(c) for i in [preflight._idx(c + "1")[0]] if i <= len(labs)}
        if raw:
            try:
                names, vals = preflight.merged_names(sheet_of(raw, exp)[0], exp["header_row"]), [table_read.seen(r) for r in table_read.records(ad, raw)]
            except Exception:                  # 표본이 그 양식으로 읽히지 않는다 — 헤더는 등록 기록에서 · 값은 없다
                pass
        for f, cs in cols.items():
            put(f, "기존 헤더", [names.get(c, "" if preflight.COL_LETTERS.match(c) else c) for c in cs])      # 라벨로 적힌 열은 그 글자
            flat = [x for r in vals for v in [r.get(f)] for x in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else [v])]
            put(f, "기존 값 예", list(dict.fromkeys(_flat(x, CUT) for x in flat if _t(x) and _t(x) not in normalizer.DITTO))[:EXAMPLES])
    for f, spec in ((schema or {}).get("fields") or {}).items():
        if f in out and not out[f]["기존 값 예"]:
            put(f, "기존 값 예", _graph_vals(dt, f, spec, _cat(schema, spec)))
    return {f: {**x, "기존 값 예": x["기존 값 예"][:3]} for f, x in out.items()}


def _cat(schema, spec):
    """필드의 카테고리 — 자기 것 · 없으면 붙는 필드의 것(속성 · 서술은 그 대상의 정의문으로 읽는다)."""
    return spec.get("category") or spec.get("target_category") or ((schema.get("fields") or {}).get(spec.get("attach_to_field")) or {}).get("category") or ""


def _graph_vals(dt, f, spec, cat):
    """그래프에 그 doc_type 문서가 이미 만든 값(읽기만) — 대상은 노드 이름 · 속성은 그 속성 값."""
    docs = tuple(f"{d}#" for d in registry.ingested_docs(dt))
    lay = catalog.home(cat) if docs and cat and spec.get("role") in ("entity", "attribute") else None
    mine = lambda pv: any(str(p).startswith(docs) for p in pv or [])       # noqa: E731
    nodes = [n for n in (GraphStore.snapshot(lay).nodes.values() if lay else []) if n.get("category") == cat]
    if spec.get("role") == "attribute":
        return [_flat(a.get("value"), CUT) for n in nodes for a in (n.get("attrs") or {}).get(spec.get("attr_name") or f) or [] if mine(a.get("provenance"))]
    return [n.get("base_name") or n["canonical"] for n in nodes if mine(n.get("provenance"))]


def _fan(left, mine):
    """앞 열 값 하나에 이 열 값이 몇 가지인가 — 가장 큰 수(`〃`는 바로 위 값)."""
    seen, last = {}, ["", ""]
    for pair in zip(left, mine):
        last = [last[i] if x in normalizer.DITTO else x for i, x in enumerate(pair)]
        if all(last):
            seen.setdefault(last[0], set()).add(last[1])
    return max(map(len, seen.values()), default=None)


def materials(s, rows, schema=None, maps=(), layer=None, revise=False, clue=None):
    """② 열 맞추기의 입력 — ①이 정한 헤더와 데이터 행(`rows`)으로 만든 열 재료 + 스키마 필드의 단서 + 골격 목록."""
    clue, h, d = clue or {}, rows["header"], rows["data"]
    s.heads = preflight.merged_names(s.sh, (h["from"], h["to"]))
    data = [r for r in range(d["start"], min(d["end"], s.R) + 1) if r not in d["skip"] and s.filled(r)]
    nodes = tagger.closed_list(coord_layer())
    cols = []
    for i, c in enumerate(s.cols):
        left, name = s.cols[i - 1] if i else None, s.heads.get(c, "")
        have = [r for r in data if s.t(c, r)]
        blanks = [r for r in data if not s.t(c, r)]
        after = [r for r in blanks if have and r > have[0]]
        uniq = list(dict.fromkeys(_flat(s.v(c, r)) for r in have if s.t(c, r) not in normalizer.DITTO))
        cols.append({"열": c, "이름": name, "기존 헤더와 같음": [f for f, x in clue.items() if name and key(name) in map(key, x["기존 헤더"])],
                     "값 예": [_flat(x, CUT) for x in uniq[:EXAMPLES]], "값 있는 행 수": len(have), "고유값 수": len(uniq),
                     "앞 열 값 하나에 이 열 값 최대": _fan([s.t(left, r) for r in data], [s.t(c, r) for r in data]) if left else None,
                     "골격에 있는 값": f"{len(tagger.skeleton_hits(uniq, nodes)[0])} / {len(uniq)}", "빈 칸": {
            "값 뒤에서만 빈 수": len(after),
            "앞 열 새 값 행에서 빈 수": sum(1 for r in blanks if left and s.t(left, r) and s.t(left, r) != s.t(left, r - 1)),
            "빈 칸 행에 다른 열 값": sum(1 for r in blanks if any(s.t(x, r) for x in s.cols if x != c)),
            "〃 수": sum(s.t(c, r) in normalizer.DITTO for r in have),
            "보기": [[{"행": r, "값": _flat(s.v(c, r), CUT)} for r in range(b - 1, min(b + 3, d["end"] + 1))]
                   for b in [b for b in after if b - 1 not in blanks][:WINDOWS]]}})
    out = {"시트": s.sh.get("name"), "헤더 행": [h["from"], h["to"]], "데이터 행": {"시작": d["start"], "끝": d["end"], "건너뜀": d["skip"], "행 수": len(data)},
           "열": cols, "구조 필드": [{"필드": f, **clue.get(f, {"기존 헤더": [], "기존 값 예": []})} for f in STRUCT],
           "골격": [{"이름": n["canonical"], "별칭": n.get("aliases") or [], "단": n.get("tier")} for n in nodes]}
    if schema:
        out[REVISE if revise else "스키마"] = [
            {"필드": f, **{k: v for k, v in spec.items() if k in FIELD_KEYS}, "optional": bool(spec.get("optional")),
             **({"정의문": catalog.definition(spec["category"])} if spec.get("category") else     # 붙는 필드 — 대상의 정의문을 제 것처럼 싣지 않는다
                {"붙는 대상의 정의문": catalog.definition(_cat(schema, spec))} if _cat(schema, spec) else {}), **clue.get(f, {"기존 헤더": [], "기존 값 예": []})} for f, spec in (schema.get("fields") or {}).items()]
    if schema and revise:                      # `--revise` — 스키마도 다시 판단한다(fields · edges를 고쳐 전부 낸다)
        out[REVISE_EDGES] = list(schema.get("edges") or [])
    if layer and (revise or not schema):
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
