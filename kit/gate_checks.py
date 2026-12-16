# -*- coding: utf-8 -*-
"""칸 1.5 — **④ 스키마 정합**: 형 검사(G4F) · 대장 커버리지(G4G) · 어휘 · role 드라이런.

표는 `kit/gate_tables.py`가 갖고, 화면은 `kit/gate_screen.py`가 낸다 — 여기는
**재는 일**만 한다.
"""
from __future__ import annotations

import json
from pathlib import Path

from gate_screen import show
import gate_screen
import gate_tables as tables
from gate_tables import (BLOCKS_PATH, structural_fields, ROLES, SHAPE_ADAPTER, SHAPE_KNOWN_ADAPTER,
                         SHAPE_KNOWN_SCHEMA, SHAPE_SCHEMA, SHAPE_SCHEMA_ENUM,
                         STRUCT_ONLY, load_blocks)

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- ④ 스키마 정합
def payload_kind_of(schema, mod):
    """payload_kind의 선언처 — **스키마 우선, 없으면 어댑터**.

    둘 다 계약 선언물이고 하네스는 doc_type이 일치하는 한 쌍만 받는다(main의 대조).
    스키마가 선언하지 않는 경우가 실재하므로(3차 산출 fixture 2종 모두 미선언) 폴백을
    둔다 — 어느 쪽도 선언하지 않으면 분기 자체가 불가능하니 그때는 명시적 실패다.
    **값으로 분기하고 doc_type 이름으로 분기하지 않는다**(B1).
    """
    return schema.get("payload_kind") or (mod.ADAPTER or {}).get("payload_kind")


def _vocab(layer):
    """층 어휘 — **패키지가 먼저다**(B65 ② — 새 계산 0), 없으면 층 config를 읽는다.

    패키지 `system.layer_vocabulary`는 등록 시점의 스냅샷이고 config는 실물이다.
    둘은 같은 자산이라 어느 쪽을 읽어도 판정이 갈리지 않는다 — 관문이 패키지 없이
    돌 때(회귀·수동 실행)도 대조가 살아 있어야 하므로 폴백을 둔다.
    """
    pkg_v = {}
    if tables.PACKAGE and Path(tables.PACKAGE).exists():
        try:
            lv = ((json.load(open(tables.PACKAGE, encoding="utf-8")).get("system") or {})
                  .get("layer_vocabulary") or {})
            if lv.get("layer") == layer and lv.get("categories"):
                pkg_v = lv
        except Exception:
            pkg_v = {}
    if pkg_v:
        return pkg_v
    cfg = tables.layers_dir() / str(layer) / "config.json"
    if not cfg.exists():
        return {}
    try:
        c = json.load(open(cfg, encoding="utf-8"))
    except Exception:
        return {}
    return {"layer": layer, "categories": c.get("categories"), "uses": c.get("uses"),
            "relations": c.get("relations"),
            "relation_patterns": c.get("relation_patterns")}


def _common():
    """공통 config — 킷은 core를 모르므로 파일을 직접 읽는다(자리는 건네받은 층 폴더 `--layers` 옆 · 못 읽으면 빈 dict)."""
    try:
        return json.load(open(tables.layers_dir() / "common.json", encoding="utf-8")) or {}
    except Exception:
        return {}


def _homes():
    """공통 config의 home 표 — `{카테고리: 층}` (B90 ② · 없으면 빈 표 — 대조하지 않는다)."""
    cats = _common().get("categories") or {}
    return {c: (v or {}).get("home") for c, v in cats.items() if (v or {}).get("home")}


def _pair_triples(spoken):
    """그 층이 두 카테고리를 다 말하는 `parent_pairs`의 엣지 삼항(B174 ② — `core.state.catalog.layer_patterns`와 같은 규칙 · 킷 몫)."""
    out = set()
    for p in _common().get("parent_pairs") or []:
        if not isinstance(p, dict) or p.get("lower") not in spoken or p.get("upper") not in spoken or not p.get("rel"):
            continue
        up = p.get("src") == "upper"
        out.add((p["upper"] if up else p["lower"], p["rel"], p["lower"] if up else p["upper"]))
    return out


def _cat_of(fields, name):
    """필드 이름(또는 `@좌표필드`) → 카테고리. 모르면 `None`."""
    f = fields.get(str(name).lstrip("@")) or {}
    return f.get("category") or f.get("target_category")


def _walk(obj, path):
    """경로가 가리키는 `(표시경로, 값)` 목록. **없는 자리는 건너뛴다**(형 검사다)."""
    if not path:
        return [("", obj)]
    head, _, rest = path.partition(".")
    out = []
    if head == "*":
        for k, v in (obj or {}).items() if isinstance(obj, dict) else []:
            out += [(f"{k}" + ("." + p if p else ""), x) for p, x in _walk(v, rest)]
        return out
    if head.endswith("[]"):
        key = head[:-2]
        seq = (obj or {}).get(key) if isinstance(obj, dict) else None
        if key and not isinstance(seq, list):
            return []
        for i, v in enumerate(seq or []):
            out += [(f"{key}[{i}]" + ("." + p if p else ""), x)
                    for p, x in _walk(v, rest)]
        return out
    if not isinstance(obj, dict) or head not in obj:
        return []
    return [(head + ("." + p if p else ""), x) for p, x in _walk(obj[head], rest)]


def _type_name(v):
    return type(v).__name__


def _shape_ok(v, want):
    if want == "str":
        return isinstance(v, str)
    if want == "int":
        return isinstance(v, int) and not isinstance(v, bool)
    if want == "str[]":
        return isinstance(v, (list, tuple)) and all(isinstance(x, str) for x in v)
    if want == "str|str[]":
        return _shape_ok(v, "str") or _shape_ok(v, "str[]")
    if want == "int|int[2]":
        return _shape_ok(v, "int") or (isinstance(v, (list, tuple)) and len(v) == 2
                                       and all(_shape_ok(x, "int") for x in v) and v[0] <= v[1])
    return True


def check_shapes(schema, mod):
    """**G4F — 키마다 허용 형** (B76 ①). 형이 다르면 FAIL, 표 밖의 키는 보고한다."""
    A = getattr(mod, "ADAPTER", {}) if mod is not None else {}
    bad, extra = [], []
    for obj, table, enums in ((schema or {}, SHAPE_SCHEMA, SHAPE_SCHEMA_ENUM),
                              (A, SHAPE_ADAPTER, {})):
        for path, want in table.items():
            for shown, v in _walk(obj, path):
                if v is None:
                    continue
                if not _shape_ok(v, want):
                    bad.append(f"{shown} — 받은 형 {_type_name(v)} · 허용 {want} · "
                               f"값 {str(v)[:60]}")
                    continue
                allowed = enums.get(path)
                if allowed and v not in allowed:
                    bad.append(f"{shown} — 받은 값 {str(v)[:60]} · "
                               f"허용 {list(allowed)}")
    extra += [f"스키마.{k}" for k in (schema or {}) if k not in SHAPE_KNOWN_SCHEMA]
    extra += [f"ADAPTER.{k}" for k in A if k not in SHAPE_KNOWN_ADAPTER]
    show("G4F  LLM 산출의 키마다 허용 형 (닫힌 표 — 06 대장 1.5)",
         not bad, " ‖ ".join(bad))
    if extra:
        # **판정이 아니라 보고다** — 모양이 늘었다는 사실은 사람이 볼 것이고,
        # 표에 없다는 이유로 막으면 명세가 자라는 길이 막힌다.
        print(f"      [모양] 표에 없는 키 {len(extra)}종 — {', '.join(extra[:8])}")
    return not bad


def check_ledger_coverage(schema, mod):
    """**G4G — 스키마 `fields` 전부에 대장 행이 있는가** (B76 ②).

    대장은 프로파일 ∪ 어댑터가 쓰는 열의 (열 · 필드) 쌍마다 행을 세운다(B76 ② · B162).
    그래도 **스키마에 있는데 행이 없는 필드**는 대장을 세우는 자리가 빠뜨린 것이다 —
    그 필드는 기계 제안 대조와 「이어가기」에서 빠진다 — 사람이 판정할 것이 아니라
    FAIL이다. 문면은 그 필드 · 어댑터 열 · 같은 열의 다른 필드를 말한다.

    대장 경로가 없으면 대상이 아니다(킷 단독 실행).
    """
    if not tables.LEDGER or not Path(tables.LEDGER).exists():
        return True
    try:
        rows = json.load(open(tables.LEDGER, encoding="utf-8"))
        # 대장 파일의 실물 키는 `columns`다(등록이 쓰는 꼴) — 목록으로 주는
        # 호출도 받는다(킷을 단독으로 쓰는 자리).
        if isinstance(rows, dict):
            rows = rows.get("columns") or rows.get("rows") or []
    except Exception as e:
        return show("G4G  열 판정 대장이 스키마 필드 전부를 덮는다",
                    False, f"대장을 읽지 못했다 — {type(e).__name__}: {e}")
    fields, _blocks = load_blocks(schema)
    if not fields:
        return True
    have = {r.get("field") for r in (rows or []) if r.get("field")}
    cols = (getattr(mod, "ADAPTER", {}).get("expects") or {}).get("columns") or {}
    struct = structural_fields()
    miss = [f for f in sorted(fields) if f not in have and f not in struct]
    absent = [f for f in miss if f not in cols] if tables.VARIANT else []   # 변형 — 그 양식에 없는 필드는 비어 들어온다 (B220 ①)
    if absent:
        print(f"      없는 필드 {len(absent)} — 비어 들어온다(이 양식에 열이 없다): {', '.join(absent)}")
        miss = [f for f in miss if f not in absent]
    # 같은 열에 대장 행이 있는 다른 필드 — 원인(한 열 · 필드 여럿)이 문면에서 보이게
    on_col = {}
    for r in rows or []:
        if r.get("field"):
            on_col.setdefault(str(r.get("col")), set()).add(r["field"])

    def _why(f):
        v = cols.get(f)
        others = sorted({o for c in (v if isinstance(v, (list, tuple)) else [v])
                         for o in on_col.get(str(c), ()) if o != f})
        return (f"대장에 없는 필드 {f} — 어댑터 columns {v!r}"
                + (f" · 같은 열의 대장 행 {', '.join(others)}" if others else ""))
    det = " ‖ ".join(_why(f) for f in miss)
    return show("G4G  열 판정 대장이 스키마 필드 전부를 덮는다", not miss, det)


def check_vocab(schema, fields, label):
    """**어휘가 닫힌 자리를 등록 시점에 대조한다** (B65 ② · 칸 1.5).

    커밋 게이트(3.6)가 인입 때 같은 것을 거르지만, 그때는 문서가 이미 들어가는
    중이고 사람은 `gate_rejects.json`을 열어야 안다. **여기서 걸러야 등록이 끝나기
    전에 고친다** — 문면이 「있는 것」을 담으므로 자동 재생성이 목록 안에서 고른다.
    """
    layer = schema.get("layer")
    voc = _vocab(layer)
    if not voc.get("categories"):
        # **한 태그·한 라벨**(B59 ①) — 층 어휘를 못 읽은 것도 이 판정의 한 원인이다.
        return show("G4C  전 필드의 category가 층 목록 안", False,
                    f"층 어휘를 못 읽었다 — layers/{layer}/config.json도 패키지도 "
                    f"어휘를 주지 않는다(층 이름이 틀렸거나 층이 없다)")
    cats, rels = voc.get("categories") or {}, voc.get("relations") or {}
    pats = voc.get("relation_patterns") or []

    # G4C — category는 **그 층이 말하는 카테고리** 안이다.
    #
    # 「그 층이 말하는 것」 = 자기 `categories`(home 카테고리) + **`uses`**(쓰는 다른 층 카테고리 — 골격 카테고리 포함)다(B174 ② —
    # 패턴표에서 짐작하지 않는다). 좌표 블록의 `target_category`도 이 목록으로 본다 — 없으면 `uses`에 적으라고 말한다.
    # 걸침 필드(`target_layer`)는 그 층의 목록으로 본다 — 사람이 층을 지정했으면 그 층이 정본이다.
    spoken = set(cats) | set(voc.get("uses") or [])
    homes = _homes()
    bad_c = []
    for name, f in fields.items():
        for key in ("category", "target_category"):
            v = f.get(key)
            if not v:
                continue
            tl = f.get("target_layer")
            # **`target_layer`는 home과 같아야 한다**(B90 ②) — 해소는 home에서 한다. 다르면
            # 스키마가 말하는 층과 노드가 사는 층이 갈린다(새 태그 없이 G4C 상세로).
            if tl and homes.get(v) and tl != homes[v]:
                bad_c.append(f"{name}.target_layer={tl!r}는 {v}의 home {homes[v]!r}와 다르다 · "
                             f"target_layer를 빼거나 {homes[v]!r}로")
                continue
            own = set(_vocab(tl).get("categories") or {}) if tl else spoken
            if v not in own:
                hint = "" if tl else f" · 다른 층 카테고리면 layers/{layer}/config.json의 uses에 적는다"
                bad_c.append(f"{name}.{key}={v!r}는 {tl or layer} 카테고리에 없다{hint} · "
                             f"있는 것: {' · '.join(sorted(own)) or '(어휘 없음)'}")
    show("G4C  전 필드의 category가 층 목록 안", not bad_c, " ‖ ".join(bad_c))

    edges = schema.get("edges", []) or []
    # G4D — relation은 층 관계 목록 안이다.
    bad_r = [f"{e.get('relation')!r}는 {layer} 관계에 없다 · "
             f"있는 것: {' · '.join(sorted(rels))}"
             for e in edges if e.get("relation") not in rels]
    show("G4D  전 edges의 relation이 층 목록 안", not bad_r, " ‖ ".join(sorted(set(bad_r))))

    # G4E — 삼항이 패턴표 안이다. 카테고리를 모르는 쪽은 대조하지 않는다(모르면
    # 묻지 않고 넘긴다 — G47·G48이 그 자리를 이미 본다).
    ok_tri = {(p.get("src"), p.get("rel"), p.get("dst")) for p in pats} | _pair_triples(spoken)
    bad_t = []
    for e in edges:
        src, dst = _cat_of(fields, e.get("from")), _cat_of(fields, e.get("to"))
        rel = e.get("relation")
        if not (src and dst and rel in rels):
            continue
        if (src, rel, dst) not in ok_tri:
            allow = sorted({f"{a} → {b}" for a, r, b in ok_tri if r == rel})
            bad_t.append(f"({src}, {rel}, {dst})는 패턴표에 없다 · "
                         f"{rel}의 허용: {' · '.join(allow) or '(없음)'}")
    show("G4E  전 edges의 삼항이 relation_patterns 안", not bad_t, " ‖ ".join(bad_t))
    return not (bad_c or bad_r or bad_t)


def check_skeleton_columns(schema, fields, pieces):
    """**골격 값 열 방어**(B100 ③ · G4H) — entity로 매핑한 열의 값이 골격 목록에 있으면 FAIL.

    골격 목록은 등록 층 몫 함수 하나(`tagger.registration_list` — 좌표 층 몫 + 이 층 자기 골격)다.
    **열 이름이 아니라 값으로** 잰다 — 층이 그 카테고리를 선언하지 않아도 같다(문서 3 §3.6 원칙 4).
    문턱은 사내 손잡이 `skeleton_column_pct`(킷은 `--knobs`로 받는다). 목록 파일을 받지 못하면
    대조를 생략하고 그렇게 말한다(판정 줄 없음 — 하네스 단독 실행).
    """
    from parser import tagger
    if not (tables.CLOSED_LIST and tables.COORD_LAYER):
        print("      골격 목록 없음 — G4H 대조 생략 (등록 흐름은 --closed-list · --coord-layer로 건넨다)")
        return True
    nodes = tagger.registration_list(schema.get("layer"), tables.COORD_LAYER,
                                     path=tables.CLOSED_LIST)
    pct = tagger.SKELETON_COLUMN_PCT
    bad, seen = [], []
    for name, spec in fields.items():
        if spec.get("role") != "entity":
            continue
        vals = [p.get(name) for p in pieces if p.get(name) not in (None, "")]
        hit, by = tagger.skeleton_hits(vals, nodes)
        if not vals or not hit:
            continue
        seen.append(f"{name} {len(hit)}/{len(vals)}")
        if len(hit) * 100 >= pct * len(vals):
            coord = by.get(tagger.SHARE_COORD, 0) >= by.get(tagger.SHARE_OWN, 0)
            bad.append((name, len(hit), len(vals), coord))
    detail = []
    for name, k, n, coord in bad:
        detail.append(f"열 '{name}'의 값 {k}/{n}이 골격 목록에 있다 — "
                      + ("좌표(`process_group`·`process_ref`)로 매핑해야 한다(문서 3 §3.6 원칙 4)"
                         if coord else "anchor로 매핑해야 한다(골격 카테고리 개체는 조회 전용)"))
    ok = show(f"G4H  entity 열의 값이 골격 목록 밖 (문턱 {pct}%)", not bad,
              " ‖ ".join(detail) if bad else (" · ".join(seen) or ""))
    for name, _k, _n, coord in bad:
        to = "상위 공정이면 process_group · 하위 공정이면 process_ref" if coord else "anchor"
        print(f"      ▶ 다음 줄 — python run.py register generate {schema.get('doc_type')} "
              f"{schema.get('layer')} <표본> --revise --hint \"열 '{name}'은 골격 값이다 — {to}로 매핑\"")
    return ok


def check_scalar_values(schema, records, stage):
    """**한 칸에 값 하나**(B211 ③ · G4M) — 스키마 role이 entity · anchor · attribute인 칸의 값이 목록 · 튜플 · 딕셔너리면 FAIL
    (인입이 `missing_field`로 그 칸을 버린다 — 「단일 값이 아니다」) · `context` · `meta`는 대상 밖 · `stage`는 ③ · ⑤."""
    fields = (schema or {}).get("fields") or {}
    bad = {}
    for r in records or []:
        for k, spec in fields.items():
            if (spec or {}).get("role") in ("entity", "anchor", "attribute") and isinstance(r.get(k), (list, tuple, dict)):
                bad.setdefault(k, []).append(r.get("source_locator"))
    detail = " · ".join(f"'{k}' 값이 목록 {len(ls)}행(예 {ls[0]}) — 한 칸 복수값은 expects.multi_value_fields · 짝이면 "
                        f"multi_value_groups로 행 전개(직접 목록을 만들지 않는다)" for k, ls in bad.items())
    return show(f"G4M  entity · anchor · attribute 칸의 값이 하나다({stage})", not bad, detail)


def check_anchor_columns(schema, fields, pieces):
    """**anchor 열의 대상 목록**(B164 ② · G4K) — anchor 열의 표본 값이 그 대상 카테고리 목록에 하나도 없으면 FAIL.

    anchor는 값이 이미 있는 골격 노드를 가리킨다(문서 2 §2.4 ①) — 하나도 가리키지 않으면 매핑이 틀렸다. 대상은
    `target_category`이고 생략이면 좌표 카테고리다(구축과 같은 규칙 — 킷은 `--coord-category`로 받는다). 대상 노드는
    **스냅샷의 층 전부**에서 그 카테고리를 고른다 — 구축은 카테고리의 home 그래프에서 찾으므로 home이 등록 층 · 좌표 층 밖이어도
    풀린다(PR #119 리뷰). 맞춤은 G4H와 같은 `skeleton_hits`. 일부만 맞으면 판정이 아니라 보고 한 줄(별칭 후보). 목록 파일이
    없거나(건넨 자리에 파일이 없을 때도 — bootstrap 전) 좌표 카테고리를 받지 못하면 대조를 생략하고 그렇게 말한다."""
    from parser import tagger
    if not (tables.CLOSED_LIST and Path(tables.CLOSED_LIST).exists()):
        print("      골격 목록 없음 — G4K 대조 생략 (등록 흐름은 --closed-list로 건넨다 · 파일이 없으면 bootstrap부터)")
        return True
    snap = json.load(open(tables.CLOSED_LIST, encoding="utf-8"))
    nodes = [n for lay, blk in snap.items() if isinstance(blk, dict)
             for n in tagger.closed_list(lay, path=tables.CLOSED_LIST)]
    bad, part, seen = [], [], []
    for name, spec in fields.items():
        if spec.get("role") != "anchor":
            continue
        cat = spec.get("target_category") or tables.COORD_CATEGORY
        if not cat:
            print(f"      anchor 열 '{name}' — 좌표 카테고리를 받지 못했다(--coord-category) · G4K 대조 생략")
            continue
        # 낱값만 — 목록 · 구조체는 조회 값이 아니다(그 꼴은 ⑤단 계약 검사 G52가 잡는다)
        vals = [p.get(name) for p in pieces
                if isinstance(p.get(name), (str, int, float)) and p.get(name) != ""]
        if not vals:
            continue
        pool = [n for n in nodes if n.get("category") == cat]
        hit, _by = tagger.skeleton_hits(vals, pool)
        seen.append(f"{name} {len(hit)}/{len(vals)}")
        if not hit:
            bad.append((name, cat, len(vals), not spec.get("target_category"), _missed(vals, hit, pool)))
        elif len(hit) < len(vals):
            part.append((name, len(vals) - len(hit), len(vals), _missed(vals, hit, pool)))
    detail = [f"anchor 열 '{name}'의 값 0/{n}이 {cat} 목록에 있다"
              + (" (target_category 생략 — 좌표 카테고리)" if omitted else "")
              + " — `target_category`를 그 값의 골격 카테고리로(공정이 아니면 반드시 적는다) · 골격이 없으면 골격부터 · " + why
              for name, cat, n, omitted, why in bad]
    ok = show("G4K  anchor 열의 값이 대상 골격 목록에 하나 이상", not bad,
              " ‖ ".join(detail) if bad else " · ".join(seen))
    for name, k, n, why in part:
        print(f"      [보고] anchor 열 '{name}' {k}/{n}이 목록 밖 — 별칭 후보 · {why}")
    return ok


def _missed(vals, hit, pool):
    """G4K 문면(B217 ③) — 빗나간 값 앞 3(`repr` — 숨은 글자가 보이게) · 대조한 목록의 자리 · 시각 · 그 카테고리 노드 수 · 이름 앞 5."""
    import datetime
    got, miss = set(hit), []
    for v in vals:
        if " ".join(str(v).split()) not in got and v not in miss:
            miss.append(v)
    at = datetime.datetime.fromtimestamp(Path(tables.CLOSED_LIST).stat().st_mtime).isoformat(timespec="seconds")
    return (f"빗나간 값 {', '.join(repr(v) for v in miss[:3])} · 대조 목록 {tables.CLOSED_LIST}({at}) · 노드 {len(pool)} — "
            + (", ".join(str(n.get("name")) for n in pool[:5]) or "없음"))


def check_coord_pairs(schema, pieces, nodes):
    """**좌표 쌍 관문**(B105 ② · G4I) — 표본 행의 (상위, 하위)를 골격과 대조한다.

    판정은 구축과 같은 함수(`parser.coord_pairs.verdict`)이고 해소는 닫힌 목록(`SnapView` — 킷은 core를 모른다).
    상위·하위가 **둘 다 골격에 맞은 행** 중 상위 어긋남이 문턱(손잡이 `coord_pair_pct`) 이상이면 FAIL — 열이
    뒤바뀌었거나 매핑이 틀렸다(맞바꿔 대조해 대부분 맞으면 그 수를 함께). 문턱 아래 어긋남은 경고 + 쌍 표.
    목록을 받지 못하면 대조를 생략하고 그렇게 말한다(G4H와 같은 결)."""
    from parser import coord_pairs as CP
    if not nodes:
        print("      골격 목록 없음 — G4I 대조 생략 (등록 흐름은 --closed-list · --coord-layer로 건넨다)")
        return True
    view = CP.SnapView(nodes)
    t = CP.tally(CP.judge_all(pieces, view))
    pct, m, k = CP.COORD_PAIR_PCT, t["checked"], t["group_rows"]
    sw, sn = CP.swapped(pieces, view)
    fail = bool(m) and k * 100 >= pct * m
    why = (f"상위·하위가 둘 다 골격에 맞은 {m}행 중 어긋남 {k}행 — 상위·하위 열이 뒤바뀌었거나 매핑이 틀렸다"
           + (f" · 열을 바꾸면 {sw}/{sn} 맞는다" if sn and sw * 2 > sn else "")) if fail else \
        (f"둘 다 골격에 맞은 {m}행 · 어긋남 {k}행 · " + CP.head_line(t))
    ok = show(f"G4I  공정 짝 — 상위가 하위의 조상 (문턱 {pct}%)", not fail, why)
    for line in CP.pair_lines(t):
        print("      " + line)
    if fail:
        print(f"      ▶ 다음 줄 — python run.py register generate {schema.get('doc_type')} "
              f"{schema.get('layer')} <표본> --revise --hint \"상위(process_group)·하위(process_ref) 열 매핑을 "
              f"바로잡는다\"")
    elif t["pairs"] or t["outside"]:
        print("      ⚠ 경고 — 어긋남이 문턱 아래다(관문은 막지 않는다) · 인입하면 공정 짝 표와 큐(coord_mismatch)로 보인다")
    return ok


def attach_problems(schema, block_fields=None):
    """부착 대상 규칙의 어긋남(B147 ① — 판정은 `parser.attach_rule` 하나 · 재대조 `check_vocab.py`도 이 함수) —
    선언 필드(블록 전개 전) · 구조 필드(`STRUCT_ONLY` + 구축의 `STRUCTURAL`) · 블록 필드 이름을 건넨다."""
    from parser import attach_rule
    if block_fields is None:
        block_fields = load_blocks(schema)[1]
    return attach_rule.problems(schema.get("fields") or {}, STRUCT_ONLY | structural_fields(), block_fields)


def check_form_attach(schema, mod):
    """**G4P — 이 양식 기준 부착(G4J를 양식 기준으로 한 번 더)**(B220 ⑤ · 변형만) — 이 양식이 읽는 attribute · content 필드의 `attach_to_field`를 이 양식이 읽지
    않으면 FAIL(값이 주인 없이 보류로 쌓인다) · 스키마 `edges`의 한쪽 끝을 이 양식이 읽지 않으면 줄 하나(FAIL 아님)."""
    from parser import attach_rule
    cols = set((getattr(mod, "ADAPTER", {}).get("expects") or {}).get("columns") or {})
    fields, _b = load_blocks(schema)
    read = lambda f: str(f).lstrip("@") in cols                                    # noqa: E731 — `@필드`는 좌표 끝
    bad = [f"'{f}'는 '{v['attach_to_field']}'에 붙는데 이 양식은 '{v['attach_to_field']}'을 읽지 않는다 · 대상 열을 읽거나 이 필드를 읽지 않는다"
           for f, v in fields.items() if f in cols and isinstance(v, dict) and v.get("role") in attach_rule.VALUE_ROLES
           and v.get("attach_to_field") and not read(v["attach_to_field"])]
    off = [e for e in schema.get("edges") or [] if isinstance(e, dict) and not (read(str(e.get("from"))) and read(str(e.get("to"))))]
    if off:
        print(f"      관계 {len(off)}은 이 양식에서 서지 않는다 — " + " · ".join(f"{e.get('from')} {e.get('relation')} {e.get('to')}" for e in off))
    return show("G4P  이 양식이 읽는 속성 · 내용의 대상 개체를 이 양식이 읽는다(G4J를 양식 기준으로)", not bad, " ‖ ".join(bad) or f"읽는 필드 {len(cols & set(fields))}")


def check_attach(schema, block_fields=None):
    """**G4J**(B147 ①) — role `attribute` · `content`의 `attach_to_field`가 선언된 `entity` · `anchor` 필드다.
    FAIL 문면은 필드 · 가리킨 대상 · 그것이 무엇인지 · 붙일 수 있는 선언 필드 목록을 담는다(자동 재생성 갈래 — G1B와 같은 결)."""
    from parser import attach_rule
    bad = attach_problems(schema, block_fields)
    n = sum(1 for v in (schema.get("fields") or {}).values()
            if isinstance(v, dict) and v.get("role") in attach_rule.VALUE_ROLES and v.get("attach_to_field"))
    return show("G4J  속성 · 내용의 attach_to_field가 그 행의 개체 열(선언된 entity · anchor)",
                not bad, " · ".join(attach_rule.line(p) for p in bad) or f"{n}건")


def check_schema(schema, pieces, label, payload_kind=None):
    print(f"\n④ 매칭 스키마 정합 — {label}")
    show("G41  헤더 4키 (doc_type·schema_version·layer·use_blocks)",
         {"doc_type", "schema_version", "layer"} <= set(schema))
    declared = schema.get("fields", {})
    # **공용 블록을 전개해 합친다**(§4.4 처방) — 좌표를 블록에 위임한 스키마도
    # anchor 경로가 드라이런된다. `fields` 판정(D-31)은 **스키마 선언분**으로 한다:
    # 블록은 스키마가 쓴 것이 아니라 참조한 것이므로 prose의 `{}` 정답을 흔들면 안 된다.
    fields, block_fields = load_blocks(schema)
    struct = STRUCT_ONLY | block_fields
    if block_fields:
        show(f"G42  use_blocks 전개 — {schema.get('use_blocks')} → 필드 {len(block_fields)}종 합류",
             True, str(sorted(block_fields)))
    # **fields의 정답은 payload_kind가 정한다** [D-31 확정 — 카드 C17 · CH2 2.5/2.6].
    # prose 조각의 고정 키 4종(text·section·meta·image_ref)은 **payload 구조 필드**라
    # role 배정 대상이 아니고, 그래서 prose 매칭 스키마의 fields는 `{}`가 정답이다 —
    # 층·블록 선언이 계약의 전부다. 구판은 이 정답을 FAIL로 찍었다(3차 로그의 유일한 FAIL).
    if payload_kind == "prose":
        show("G43  prose 스키마의 fields는 비어 있음 (D-31 — 고정 키는 payload 구조 필드)",
             not declared, f"{len(declared)}개")
    elif payload_kind == "table":
        show("G44  table 스키마의 fields 선언 존재", bool(declared), f"{len(declared)}개")
    else:
        show("G45  payload_kind가 스키마 또는 어댑터에 선언됨 (fields 판정의 전제)",
             False, str(payload_kind))
    badrole = {k: v.get("role") for k, v in fields.items() if v.get("role") not in ROLES}
    show("G46  전 필드의 role이 닫힌 5종 안", not badrole, str(badrole))
    noecat = [k for k, v in fields.items() if v.get("role") == "entity" and not v.get("category")]
    show("G47  entity 필드에 category 필수", not noecat, str(noecat))
    # edges 참조 무결성
    edges = schema.get("edges", [])
    refs = set()
    for e in edges:
        for side in ("from", "to"):
            t = str(e.get(side, ""))
            refs.add(t[1:] if t.startswith("@") else t)
    # **`attach_to_field`도 같은 꼴의 참조다**(B65 ② — 태그 신설 0): 선언되지 않은
    # 필드를 가리키면 부착이 조용히 사라진다. from/to와 한 줄로 본다.
    refs |= {str(v.get("attach_to_field")) for v in fields.values()
             if v.get("attach_to_field")}
    unknown = sorted(r for r in refs if r and r not in fields and r not in struct)
    # **라벨을 바꾸지 않는다** — 봉인 로그가 이 이름으로 판정을 보증한다(D-26 · B59).
    # 넓어진 범위(`attach_to_field`)는 상세가 말한다: 이름이 바뀌면 봉인은 그 판정이
    # **사라졌다**고 말하고, 그것은 거짓이다.
    show(f"G48  edges {len(edges)}건의 from/to가 전부 선언된 필드",
         not unknown, str(unknown) + " (attach_to_field 포함)")
    check_attach(schema, block_fields)                      # G4J (B147 ①)
    check_vocab(schema, fields, label)
    # 조각 ↔ 스키마 대조 (인입 검증 ③단계의 드라이런)
    if pieces:
        piece_keys = set().union(*[set(p) for p in pieces])
        unknown_field = sorted(piece_keys - set(fields) - struct
                               - {"text", "section", "meta", "image_ref"})
        show("G49  파서 출력에 스키마 밖 필드 없음 (unknown_field 큐 예상분)",
             not unknown_field, str(unknown_field))
        missing = sorted(k for k, v in fields.items()
                         if not v.get("optional") and k not in struct
                         and not any(p.get(k) not in (None, "") for p in pieces)
                         and (not tables.VARIANT or any(k in p for p in pieces)))   # 변형 — 그 양식에 열이 없는 필드는 비어 들어온다(B220 ① · B259)
        show("G4A  필수 필드가 조각에 실제로 채워짐 (missing_field 큐 예상분)",
             not missing, str(missing))
        check_skeleton_columns(schema, fields, pieces)        # G4H (B100 ③)
        check_anchor_columns(schema, fields, pieces)          # G4K (B164 ②)
    # role 루프 드라이런 — 핸들러 분기가 전부 도는가
    HANDLED = {r: 0 for r in ROLES}
    unmapped_in_fields = [k for k, v in fields.items() if v.get("role") == "UNMAPPABLE"]
    show("G4B  UNMAPPABLE 필드가 스키마 fields에 들어가지 않음 (등록 제외 대상)",
         not unmapped_in_fields, str(unmapped_in_fields))
    for p in (pieces or []):
        for k, spec in fields.items():
            if k in p and p[k] is not None and spec.get("role") in HANDLED:
                HANDLED[spec["role"]] += 1
    print(f"      role 루프 드라이런: " +
          " · ".join(f"{r}={HANDLED[r]}" for r in ["anchor", "entity", "attribute", "content", "meta"]))
    return True
