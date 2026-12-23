# -*- coding: utf-8 -*-
"""칸 1.4 · 1.5 — **표 등록의 막음**(B272): 검사의 어긋남 하나 → 사람이 읽는 다섯 칸(지금 · 걸린 곳 · 왜 막나 · 푸는 법 · 판단의 제안).

설명 글은 이 파일 한 자리다 — 검사 코드(`G4L` …)와 까닭은 관문(`gate.harness`) · 판단 검사(`table.problems`)가 내고, 여기는 그것을 말로 옮기고
푸는 법을 **고침**(`apply` — LLM 0)으로 짓는다. 판정은 하지 않는다 · 푸는 법이 정말 푸는가는 `table.Desk.offer`가 표본에 대 보고 가린다.
"""
from __future__ import annotations

import difflib
import re

from cli import _screen
from cli.register.samples import FIELD_KEYS, STRUCT, _cat, _flat, vocab
from core.state import catalog
from core.state.bootstrap import COORD_CATEGORY, coord_layer
from parser import attach_rule, coord_pairs, normalizer, table_read, tagger
from parser.namefold import key

#: 역할의 우리말 — 화면은 우리말 먼저 · 코드 이름은 괄호
ROLE = {"anchor": "골격을 가리킴", "entity": "따로 세움", "attribute": "속성", "content": "서술", "meta": "문서 정보"}
COORD = {"process_group": "상위 공정", "process_ref": "공정", "process_no": "공정 번호", "electrode_type": "극성", "context": "맥락"}
#: 역할마다 갖는 칸 — 역할을 바꾸면 다른 역할의 칸은 뺀다(나머지 칸은 글자까지 그대로)
KEEP = {"anchor": ("target_category",), "entity": ("category", "target_layer"), "attribute": ("attach_to_field", "attr_name", "contextual"),
        "content": ("attach_to_field",), "meta": ()}
#: 관문 줄에서 걸린 필드의 이름 — 판정은 관문이 했다(여기서 다시 재지 않는다)
NAMED = {"G4A": r"'([^']+)'", "G4H": r"열 '([^']+)'의 값", "G4K": r"열 '([^']+)'의 값", "G4M": r"'([^']+)' 값이 목록", "G4P": r"'([^']+)'는 '[^']+'에 붙는데",
         "G4J": r"'([^']+)'\(\w+\)의 attach", "G4C": r"(?:^|‖ )([^‖]+?)\.\w+=", "G46": r"'([^']+)':", "G47": r"'([^']+)'", "G49": r"'([^']+)'", "G39": r"^\[?'([^']+)'"}
TOP, VALS = 2, 3                               # 걸린 대상 · 대상마다 값 — 예의 수(값의 글은 자르지 않는다)
HOLD = 10                                      # 부딪치는 대상이 잴 수 있는 대상의 1/10 이상이면 등록이 사람에게 묻는다(B273 — 관문의 문턱은 절반 그대로)


# ================================================================ 고침 — 답 · 스키마에 하나씩(LLM 0)
def amend(spec, ch):
    """`fix` 하나 → 고친 필드 선언 — 빈 글 · false는 「바꾸지 않는다」 · 역할이 바뀌면 옛 역할의 칸만 뺀다."""
    ch = {k: v for k, v in ch.items() if v and k in FIELD_KEYS}
    role = ch.get("role") or spec.get("role")
    if role == "anchor" and ch.get("category"):
        ch["target_category"] = ch.pop("category")
    out = {**spec, **ch}
    if ch.get("category") and "target_layer" not in ch:      # 카테고리의 `home`은 카탈로그가 안다 — 옛 카테고리의 층을 남기지 않는다
        out.pop("target_layer", None)
    gone = {k for ks in KEEP.values() for k in ks} - set(KEEP.get(role, ())) if role != spec.get("role") else ()
    return {k: v for k, v in out.items() if k not in gone}


def patch(schema, fixes):
    """`fix` 목록 → 고친 스키마(적힌 필드만 · 없는 필드는 지나간다)."""
    fs = dict(schema.get("fields") or {})
    fs.update({x["field"]: amend(fs[x["field"]], x) for x in fixes if x.get("field") in fs})
    return {**schema, "fields": fs}


def apply(ans, sc, p, draft):
    """푸는 법 하나를 답 · 스키마에 — `(답, 스키마)` · 가리키지 않은 자리는 그대로."""
    ans = {**ans, **{k: [dict(x) for x in ans[k]] for k in ("columns", "unread", "blank")}, "multi": list(ans["multi"]), **p.get("ans", {})}
    sc = patch(sc, p.get("fix") or []) if sc else sc

    def off(f):
        cs = [x["col"] for x in ans["columns"] if x["field"] == f]
        ans["columns"] = [x for x in ans["columns"] if x["field"] != f]
        have = {x["col"] for x in ans["columns"] + ans["unread"]}
        ans["unread"] += [{"col": c, "state": "읽지 않음", "why": "사람이 골랐다"} for c in cs if c not in have]
    for f in p.get("unread") or ():
        off(f)
        ans["blank"], ans["multi"] = [x for x in ans["blank"] if x["field"] != f], [x for x in ans["multi"] if x != f]
        if sc and draft:                       # 초안의 필드는 뺀다 · 등록된 스키마의 필드는 두고 비어도 되게
            sc = {**sc, "fields": {k: v for k, v in sc["fields"].items() if k != f},
                  "edges": [e for e in sc.get("edges") or [] if f not in _ends(e)]}
        elif sc and f in sc["fields"] and not sc["fields"][f].get("optional"):
            sc = patch(sc, [{"field": f, "optional": True}])
    for c, f in p.get("read") or ():
        off(f)
        ans["unread"] = [x for x in ans["unread"] if x["col"] != c]
        ans["columns"].append({"col": c, "field": f, "quote": ""})
    if p.get("swap"):
        a, b = p["swap"]
        for x in ans["columns"]:
            x["field"] = {a: b, b: a}.get(x["field"], x["field"])
    for x in ans["columns"]:
        x["quote"] = "" if x["col"] == p.get("trust") else x["quote"]
    if "edge" in p:                            # (관계, 바꿀 것) — 바꿀 것이 없으면 뺀다
        e, to = p["edge"]
        sc = {**sc, "edges": [y for x in sc.get("edges") or [] for y in ([x] if x != e else [{**x, **to}] if to else [])]}
    return ans, sc


def _ends(e):
    return {str(e.get(k) or "").lstrip("@") for k in ("from", "to")}


# ================================================================ 가까운 것
def near(q, pool):
    """목록에서 가까운 이름 — 같은 이름 하나 · 아니면 비슷한 둘까지."""
    pool = [str(p) for p in pool if p]
    k = {key(p): p for p in pool}
    return [k[key(q)]] if key(q) in k else difflib.get_close_matches(str(q), pool, n=2, cutoff=0.4)


def near_cols(s, q, hr):
    """가까운 열 `[(열, 헤더 글자)]` — 헤더 행의 글자가 인용을 품거나 비슷한 열(둘까지)."""
    q = str(q or "").strip()
    heads = {c: s.t(c, hr) for c in s.cols if s.t(c, hr)}
    hit = [c for c, h in heads.items() if q and (q in h or h in q)]
    hit += [c for x in difflib.get_close_matches(q, list(heads.values()), n=2, cutoff=0.4) for c, h in heads.items() if h == x]
    return [(c, heads[c]) for c in dict.fromkeys(hit)][:2]


def jo(w, pair):
    """받침에 맞는 조사 — `jo('예방방안', '은는')`(`으로`는 ㄹ 받침도 「로」) · 한글로 끝나지 않으면 뒤의 것."""
    c = ord(re.sub(r"\W", "", re.sub(r"\([^)]*\)\W*$", "", str(w)))[-1:] or " ") - 0xAC00
    tail = c % 28 if 0 <= c < 11172 else 0
    return f"{w}{('로' if tail in (0, 8) else '으로') if pair == '으로' else pair[0] if tail else pair[1]}"


def _ko(x):
    """따옴표로 묶은 이름 뒤의 조사를 받침에 맞춘다."""
    return re.sub(r"(「[^「」]*」|'[^']*')(은|는|이|가|을|를|으로|로)(?=\s|$)",
                  lambda m: jo(m[1], next(p for p in ("은는", "이가", "을를", "으로") if m[2] in (p, *p) or m[2] == "로" and p == "으로")), x)


def said_near(xs):
    """까닭 줄의 꼬리 글 — 이름 목록이든 열 목록이든."""
    return " · ".join(f"{x[0]}열 {x[1]!r}" if isinstance(x, tuple) else repr(x) for x in xs)


# ================================================================ 답의 검사 — `(자리, 까닭, 가까운 것, 표)`
def rows_ok(ans, s):
    """헤더 · 데이터 행 번호가 표 안에서 차례인가 — 아니면 대응표를 세우지 않는다(막음 줄만 보인다 · B267)."""
    return 1 <= ans["header"]["from"] <= ans["header"]["to"] < ans["data"]["start"] <= ans["data"]["end"] <= s.R


def problems(ans, s, schema, layer):
    """②의 어긋남 `[(자리, 까닭, 가까운 후보, 표)]` — 인용이 칸에 · 열 · 필드가 목록 안 · 스키마 계약 · 표(`code` …)는 막음의 글이 읽는다(B272)."""
    out, hr = [], ans["header"]["to"]
    names = set((schema.get("fields") or {}) if schema else ()) | set(STRUCT)
    put = lambda c, w, n, code, x: out.append((f"{c}열", w, n, {"code": code, "col": c, "field": x.get("field"), "quote": x.get("quote"), "near": n, "item": x}))   # noqa: E731
    for x in [y for y in ans["unread"] if y["col"] not in s.cols]:
        put(x["col"], f"열 '{x['col']}'가 표에 없다({s.cols[0]}~{s.cols[-1]})", [], "열", x)
    for x in ans["columns"]:
        c, f = x["col"], x["field"]
        if c not in s.cols:
            put(c, f"열 '{c}'가 표에 없다({s.cols[0]}~{s.cols[-1]})", near_cols(s, x["quote"] or f, hr), "열", x)
        elif f and f not in names:
            put(c, f"필드 '{f}'가 목록에 없다", near(f, names), "G49", x)
        elif x["quote"] and not s.has(x["quote"], cols=[c]):
            put(c, f"인용 {x['quote']!r}이 {c}열에 없다", near_cols(s, x["quote"], hr), "인용", x)
    mapped = {x["field"] for x in ans["columns"] if x["field"]}
    out += [(p, "열 처분에 없는 필드", near(f, mapped), {"code": "표시", "field": f}) for p, f in
            [(f"빈 칸 '{x['field']}'", x["field"]) for x in ans["blank"]] + [(f"복수값 '{f}'", f) for f in ans["multi"]] if f and f not in mapped]
    return out + (contract(schema, layer) if schema else [])


def rows_problems(ans, s):
    """①의 어긋남 — 헤더 · 데이터 행이 표 안에서 차례 · 인용이 그 행에."""
    out = []
    if ans["more"]:
        return [("헤더", "헤더를 찾지 못했다 — 말로 알려 준다(예: 「헤더는 12행」)", [], {"code": "헤더"})]
    hf, ht, st, en = ans["header"]["from"], ans["header"]["to"], ans["data"]["start"], ans["data"]["end"]
    if not rows_ok(ans, s):
        out.append(("행", f"헤더 {hf}~{ht} · 데이터 {st}~{en}이 표 1~{s.R}행 안에서 차례가 아니다", [], {"code": "차례"}))
    elif not s.has(ans["header"]["quote"], rows=range(hf, ht + 1)):
        out.append(("헤더", f"인용 {ans['header']['quote']!r}이 헤더 {hf}~{ht}행에 없다", [], {"code": "헤더 인용"}))
    elif ans["data"]["quote"] and not s.has(ans["data"]["quote"], rows=range(st, en + 1)):
        out.append(("데이터", f"인용 {ans['data']['quote']!r}이 데이터 {st}~{en}행에 없다", [], {"code": "데이터 인용"}))
    out += [("데이터", f"건너뛸 행 {r} — 데이터 밖이다", [], {"code": "건너뜀"}) for r in ans["data"]["skip"] if not st <= r <= en]
    return out


def contract(schema, layer):
    """스키마 계약 — 역할 · 카테고리 · 붙을 대상 · 관계(층 어휘)의 이름과 짝 · 참조(필드 · `@좌표`)."""
    out, fs, voc = [], schema.get("fields") or {}, vocab(layer)
    cats, rels, pats = set(voc["카테고리"]), {p["rel"] for p in voc["관계 패턴"]}, {(p["src"], p["rel"], p["dst"]) for p in voc["관계 패턴"]}
    put = lambda f, w, n, code: out.append((f"필드 '{f}'", w, n, {"code": code, "field": f}))      # noqa: E731
    bad = {p["field"]: p for p in attach_rule.problems(fs, STRUCT)}
    for f, spec in fs.items():
        r, c = spec.get("role"), spec.get("category") or spec.get("target_category")
        if r not in ROLE:
            put(f, f"역할 {r!r}이 닫힌 다섯 밖", [], "G46")
        elif (r == "entity" or c) and c not in cats and not spec.get("target_layer"):
            put(f, f"카테고리 {c!r}이 층 어휘 밖", near(c or "", cats), "G4C" if c else "G47")
        if r in attach_rule.VALUE_ROLES and (f in bad or not spec.get("attach_to_field")):
            put(f, f"붙을 필드 {spec.get('attach_to_field')!r}이 없다", near(spec.get("attach_to_field") or "", attach_rule.can(fs, STRUCT)), "G4J")
    cat = lambda v: COORD_CATEGORY if v.lstrip("@") in table_read.PARENTS else next((x.get(k) for x in [fs.get(v.lstrip("@")) or {}] for k in ("category", "target_category") if x.get(k)), None)   # noqa: E731
    for e in schema.get("edges") or []:
        a, b, rel = str(e.get("from") or ""), str(e.get("to") or ""), e.get("relation")
        lost = [v for v in (a, b) if v.lstrip("@") not in fs and v.lstrip("@") not in STRUCT]
        w, n, code = (f"{lost[0]!r}이 필드가 아니다", near(lost[0], fs), "G48") if lost else (f"관계 {rel!r}이 층 관계 패턴 밖", near(rel or "", rels), "G4D") if rel not in rels else \
            (f"({cat(a)}, {rel}, {cat(b)})이 관계 패턴 밖", [], "G4E") if {cat(a), cat(b)} <= cats and (cat(a), rel, cat(b)) not in pats else (None,) * 3
        out += [(f"관계 {a}→{b}", w, n, {"code": code, "edge": e})] if code else []
    return out


# ================================================================ 막음 하나의 글
def ro(r):
    return f"{ROLE.get(r, r)}({r})"


def role_of(f, schema):
    """열의 표 · 바뀐 줄의 역할 — 우리말만(구조 필드는 그 뜻 · 스키마 밖이면 빈 글)."""
    return COORD.get(f) or ROLE.get((((schema or {}).get("fields") or {}).get(f) or {}).get("role"), "")


def was(f, spec):
    """「지금」 칸 — 이 필드가 지금 무엇인가."""
    r, af = spec.get("role"), spec.get("attach_to_field")
    return f"{f} = " + (f"{af}의 {ro(r)}" if r in attach_rule.VALUE_ROLES and af else ro(r)) + \
        (f" · 카테고리 {spec.get('category') or spec.get('target_category')}" if spec.get("category") or spec.get("target_category") else "")


class _Ctx:
    """설명의 재료 — 그 대응표로 읽은 조각 · 열의 이름 · 골격."""

    def __init__(self, **kw):
        self.__dict__.update(kw)
        self.fs = (self.sc or {}).get("fields") or {}
        self.of = table_read.fields_of(self.m) if self.m else {}
        try:
            self.recs = [table_read.seen(r) for r in table_read.read(self.m, self.s.raw, guard=False)] if self.m else []
        except Exception:                      # 읽기가 서지 않는다 — 그 까닭은 제 막음이 말한다
            self.recs = []

    def head(self, c):
        return f"{c}열 {self.s.heads.get(c) or self.s.t(c, self.hr) or '(헤더 없음)'!r}"

    def cols(self, f):
        """`f`로 읽을 만한 열 — 아직 안 읽는 열 가운데 이름이 가깝거나 전에 그 필드로 읽던 헤더의 열 · 없으면 값 있는 열 셋까지."""
        free = [c for c in self.s.cols if self.m and not self.m["columns"].get(c) and any(self.s.t(c, r) for r in range(self.hr + 1, min(self.s.R, self.hr + 60) + 1))]
        like = [c for h in [f, *((self.clue.get(f) or {}).get("기존 헤더") or [])] for c, _h in near_cols(self.s, h, self.hr) if c in free]
        return list(dict.fromkeys(like)) or free[:3]

    def hits(self, f):
        """그 필드의 값마다 처음 나온 행 `[(값, 행)]`."""
        out = {}
        for r in self.recs:
            v = _flat(r.get(f))
            if v:
                out.setdefault(v, r["source_locator"].split("!")[-1])
        return list(out.items())


def _b(x, code, f, title, now="", hit=(), why="", opts=(), say="", mark=""):
    """막음 하나 — `opts`는 `(글, 고침)` · 고침 앞에 `sure`가 서면 표본에 대 보지 않는다(이 자리 밖의 일)."""
    return {"key": (code, f), "code": code, "field": f, "title": _ko(title), "now": _ko(now), "hit": [h for h in hit if h], "why": why,
            "opts": [{"label": _ko(a), "patch": p, "sure": bool(p.pop("sure", False))} for a, p in opts], "say": say, "mark": mark or code}


def _unread(x, f):
    return ("이 열을 읽지 않는다" + ("" if x.draft or (x.fs.get(f) or {}).get("optional") else " — 필드는 비어도 되게 바뀐다"), {"unread": [f]})


def clash(g, kept):
    """기수 하나(`cardinality.measure`) → 「막음」 · 「확인」 · 부딪치지 않으면 빈 글 — `kept`는 사람이 번호로 「그대로 둔다」고 한 곳의 수."""
    n = g["split"]
    return "막음" if g["bad"] or n >= 2 and n * HOLD >= g["measurable"] and kept.get(g["field"]) != n else "확인" if n else ""


def cases(g, top=TOP):
    """부딪치는 예 — `대상 → 행 「값」 · 행 「값」`."""
    return [f"{n} → " + " · ".join(f"{r} 「{_flat(v)}」" for r, v in at[:VALS]) + (f" 외 {len(at) - VALS}" if len(at) > VALS else "") for n, at in g["cases"][:top]]


def _split(x, f):
    """G4L — 대상 하나에 값이 여럿."""
    g, spec = next((g for g in x.g4l if g["field"] == f), None), x.fs.get(f) or {}
    if not g:
        return None
    t = g["target"]
    return _b(x, "G4L", f, f"「{f}」: {t} 하나에 값이 여러 개다", was(f, spec) + " — 속성은 대상 하나에 값이 하나여야 한다",
              [f"두 줄 이상 나온 {t} {g['measurable']}개 가운데 {g['split']}개 · 예:", *cases(g)],
              f"이대로 넣으면 {g['split']}개에서 값이 서로 부딪쳐 어느 것이 맞는지 정할 수 없다",
              [(f"서술로 둔다(content) — 행마다 다른 문장일 때. 값은 전부 남고 {t}에 붙는다", {"fix": [{"field": f, "role": "content", "attach_to_field": t}]})]
              + ([] if spec.get("contextual") else [("모델 · 라인마다 다른 값이다(contextual) — 같은 대상의 값이 모델 · 라인에 따라 갈릴 때", {"fix": [{"field": f, "contextual": True}]})])
              + [_unread(x, f)] + ([] if g["bad"] else [(f"그대로 속성으로 둔다 — 부딪치는 {g['split']}곳은 하나만 그래프에 들어가고 나머지는 큐에서 사람이 고른다", {"keep": {f: g["split"]}})]),
              f"따로 세울 이름이면(entity) — 「{jo(f, '은는')} 따로 세운다 · 카테고리는 ○○」 · 카테고리: {_cats(x)}", "G4L · attach_to_field")


def _cats(x):
    return " · ".join(vocab(x.layer)["카테고리"])


def _empty(x, f):
    """G4A · 필수 필드의 열 없음."""
    cs, rows_ = x.of.get(f) or [], [r["source_locator"].split("!")[-1] for r in x.recs]
    see = [f"아직 읽지 않는 열 {x.head(c)} — 예 「{next((_flat(x.s.v(c, r)) for r in range(x.m['data_start_row'], x.s.R + 1) if x.s.t(c, r)), '값 없음')}」" for c in x.cols(f)]
    return _b(x, "G4A", f, f"「{f}」: 꼭 있어야 하는 필드인데 " + ("읽은 값이 없다" if cs else "읽는 열이 없다"), was(f, x.fs.get(f) or {}) + " · 필수(optional 아님)",
              [f"{' · '.join(x.head(c) for c in cs)} — 데이터 {len(rows_)}행이 전부 비었다({', '.join(rows_[:6])}{' …' if len(rows_) > 6 else ''})" if cs else
               f"이 필드로 정한 열이 없다 — 데이터 {len(rows_)}행({rows_[0]} ~ {rows_[-1]}) 전부 빈 값이 된다" if rows_ else "", *see],
              "필수 필드가 비면 넣을 때 행마다 「값이 없다」로 걸린다",
              [(f"{x.head(c)}을 이 필드로 읽는다", {"read": [(c, f)]}) for c in x.cols(f)]
              + [("비어도 된다(optional) — 이 표에는 이 필드가 없을 수 있다", {"fix": [{"field": f, "optional": True}]})]
              + ([(f"필드 「{f}」을 초안에서 뺀다", {"unread": [f]})] if x.draft else []), f"「{jo(f, '은는')} N열」 · 「{jo(f, '은는')} 비어도 된다」", "G4A · optional")


def _skel(x, f):
    """G4H — 따로 세우려는 값이 이미 골격에 있다."""
    nodes, spec = tagger.registration_list(x.layer, coord_layer()), x.fs.get(f) or {}
    vals = x.hits(f)
    got, by = tagger.skeleton_hits([v for v, _r in vals], nodes)
    coord, cs = by.get(tagger.SHARE_COORD, 0) >= by.get(tagger.SHARE_OWN, 0), x.of.get(f) or []
    idx = tagger.surfaces(nodes)
    cat = next((n["category"] for v in got for n in [idx.get(v) or tagger.fold_hit(v, idx)] if n), COORD_CATEGORY)
    move = [(f"{x.head(cs[0])}을 {jo(COORD[k], '으로')} 읽는다({k})", {"unread": [f], "read": [(cs[0], k)]}) for k in ("process_ref", "process_group")] if coord and cs else []
    return _b(x, "G4H", f, f"「{f}」: 새로 세우려는 이름이 이미 골격에 있다", was(f, spec) + " — 값마다 새 이름으로 선다",
              [f"서로 다른 값 {len(vals)}개 가운데 {len(got)}개가 골격에 있다 · 예: " + " · ".join(f"{r} 「{v}」" for v, r in vals if v in got[:VALS])],
              "이대로 넣으면 골격과 같은 이름이 한 벌 더 서서 공정 정보가 둘로 갈린다",
              move + [(f"골격을 가리키는 필드로 둔다(anchor · {cat})", {"fix": [{"field": f, "role": "anchor", "target_category": cat}]}), _unread(x, f)],
              "공정 열이 따로 있으면 — 「공정은 N열」", "G4H · process_ref")


def _miss(x, f):
    """G4K — 골격을 가리키는데 하나도 맞지 않는다."""
    spec = x.fs.get(f) or {}
    cat = spec.get("target_category") or COORD_CATEGORY
    lay = catalog.home(cat) or coord_layer()
    pool = [n for n in tagger.closed_list(lay) if n.get("category") == cat]
    vals, data = x.hits(f), range(x.m["data_start_row"], x.m["sample_rows"]["end"] + 1)
    fit = sorted(((len(tagger.skeleton_hits({_flat(x.s.v(c, r)) for r in data if x.s.t(c, r)}, pool)[0]), c) for c in x.s.cols if c not in (x.of.get(f) or [])), reverse=True)
    like = {v: near(v, [n["canonical"] for n in pool]) for v, _r in vals[:VALS]}
    v0, to = next(((v, like[v][0]) for v in like if like[v]), (next(iter(like), ""), "<위 골격 이름 가운데 하나>"))
    return _b(x, "G4K", f, f"「{f}」: 골격에 있는 이름이 하나도 없다", was(f, spec) + " — 값은 이미 있는 골격 이름이어야 한다",
              [f"{cat} 골격 {len(pool)}개에 없는 표기 · " + " · ".join(f"{r} 「{v}」" + (f"(비슷한 이름 {said_near(like[v])})" if like.get(v) else "") for v, r in vals[:VALS]),
               f"골격의 이름: {' · '.join(n['canonical'] for n in pool[:5])}{' …' if len(pool) > 5 else ''}"],
              "가리키는 이름이 없으면 그 값은 어디에도 붙지 못하고 보류로 쌓인다",
              [(f"{x.head(c)}을 이 필드로 읽는다 — 값 {n}개가 골격에 있다", {"read": [(c, f)]}) for n, c in fit[:2] if n]
              + [_unread(x, f)]
              + ([(f"같은 것을 다르게 적었으면 별칭을 단다 — 다른 창에서 아래 두 줄을 친 뒤 여기서 Enter\n"
                   f"            python run.py ops alias {lay} '{to}' '{v0}' --actor <이름>\n            python run.py bootstrap", {"sure": True, "out": True})] if v0 and not any(n for n, _c in fit) else []),
              f"「{jo(f, '은는')} N열」", "G4K · target_category")


def _pair(x, _f):
    """G4I — 상위 공정과 공정이 어긋난다."""
    view = coord_pairs.SnapView(tagger.closed_list(coord_layer()))
    recs = [r for d in x.docs for r in (d.get("env") or {}).get("records") or []]
    t = coord_pairs.tally(coord_pairs.judge_all(recs, view))
    g, r_ = (" · ".join(x.head(c) for c in x.of.get(k) or []) for k in ("process_group", "process_ref"))
    return _b(x, "G4I", "process_group", "상위 공정과 공정이 어긋난다", f"상위 공정 = {g} · 공정 = {r_}",
              [f"둘 다 골격에 있는 {t['checked']}행 가운데 {t['group_rows']}행 · 예:"]
              + [f"상위 「{a}」 · 공정 「{b}」 → {', '.join(z.split('!')[-1] for z in e['locs'])} — 골격에서 「{b}」의 위는 「{view.parent_of(b) or '없음'}」" for (_k, (a, b)), e in coord_pairs.ordered(t)[:VALS]],
              "두 열이 뒤바뀌었거나 상위 공정이 아닌 열이다 — 이대로 넣으면 공정마다 틀린 상위가 붙는다",
              [("두 열의 짝을 바꾼다 — 상위 공정과 공정을 맞바꾼다", {"swap": ("process_group", "process_ref")}), ("상위 공정 열을 읽지 않는다 — 공정만으로 자리를 찾는다", {"unread": ["process_group"]})],
              "「상위 공정은 N열 · 공정은 N열」", "G4I · process_group · process_ref")


def _attach(x, f):
    """G4J · G4P — 붙을 대상이 없다 / 이 양식이 읽지 않는다."""
    spec = x.fs.get(f) or {}
    t, can = spec.get("attach_to_field"), [c for c in attach_rule.can(x.fs, STRUCT) if c != f]
    here = [c for c in can if c in x.of]
    bad = not t or t not in can
    rows_ = x.hits(f)
    return _b(x, "G4J" if bad else "G4P", f, f"「{f}」: 붙을 대상" + (f" 「{t}」이 " if t else "이 ") + ("없다" if bad else "표에서 읽히지 않는다"),
              was(f, spec) + (f" — 「{t}」은 {attach_rule.kind_of(x.fs, t, STRUCT) or ro((x.fs.get(t) or {}).get('role'))}" if t else " — 무엇의 값인지 적히지 않았다"),
              [f"붙어야 하는 값 {len(rows_)}개 · 예: " + " · ".join(f"{r} 「{v}」" for v, r in rows_[:VALS]) if rows_ else "이 표본에는 값이 없다", f"붙을 수 있는 필드(이 표가 읽는 것): {' · '.join(here) or '없음'}"],
              "값만 있고 주인이 없으면 넣을 때 전부 보류로 쌓인다",
              ([] if bad else [(f"「{t}」을 {x.head(c)}에서 읽는다", {"read": [(c, t)]}) for c in x.cols(t)[:2]])
              + [(f"「{c}」에 붙인다", {"fix": [{"field": f, "attach_to_field": c}]}) for c in here if c != t][:4] + [_unread(x, f)], f"「{jo(f, '은는')} ○○에 붙는다」", ("G4J" if bad else "G4P") + " · attach_to_field")


def _many(x, f):
    """G4M — 한 칸에 값이 여럿."""
    got = [(r.get("source_locator", "").split("!")[-1], r[f]) for d in x.docs for r in (d.get("env") or {}).get("records") or [] if isinstance(r.get(f), (list, tuple, dict))]
    seps = [q for q in normalizer.DEFAULT_SEPS if any(q in str(r.get(f) or "") for r in x.recs)]
    ans = lambda on: {"ans": {"multi": [y for y in x.ans["multi"] if y != f] + [f] * on}}      # noqa: E731
    return _b(x, "G4M", f, f"「{f}」: 한 칸에 값이 여러 개다", was(f, x.fs.get(f) or {}) + " — 한 칸에 값이 하나여야 한다",
              [f"{len(got)}행 · 예: " + " · ".join(f"{r} 「{_flat(v if isinstance(v, str) else str(v))}」" for r, v in got[:VALS]), f"보이는 구분자 {' '.join(map(repr, seps)) or '없음'}"],
              "목록째로는 이름도 값도 될 수 없어 그 칸이 버려진다", [("값마다 행을 나눈다(복수값)", ans(1)), ("한 칸이 하나의 이름이다 — 나누지 않는다", ans(0)), _unread(x, f)],
              f"「{jo(f, '은는')} 쉼표로 나눈다」", "G4M · multi")


def _role(x, f):
    """G46 — 역할이 다섯 밖."""
    spec = x.fs.get(f) or {}
    return _b(x, "G46", f, f"「{f}」: 역할이 정해진 다섯 밖이다", was(f, spec), [f"적힌 역할 {spec.get('role')!r} · 고를 수 있는 역할: {' · '.join(map(ro, ROLE))}"], "모르는 역할의 값은 어떻게 넣을지 정할 수 없다",
              [(f"{jo(ro(r), '으로')} 둔다" + (f" — {spec['attach_to_field']}에 붙는다" if r in attach_rule.VALUE_ROLES else ""), {"fix": [{"field": f, "role": r}]}) for r in ROLE
               if (r not in attach_rule.VALUE_ROLES or spec.get("attach_to_field")) and (r != "entity" or spec.get("category"))] + [_unread(x, f)],
              f"「{jo(f, '은는')} ○○에 붙는 서술이다」 · 「{jo(f, '은는')} 따로 세운다 · 카테고리는 ○○」", "G46 · role")


def _cate(x, f, code="G4C"):
    """G47 · G4C — 카테고리가 없거나 목록 밖."""
    spec, cats = x.fs.get(f) or {}, vocab(x.layer)["카테고리"]
    now = spec.get("category") or spec.get("target_category") or ""
    return _b(x, code, f, f"「{f}」: 카테고리" + (f" {now!r}이 이 층의 목록에 없다" if now else "가 없다"), was(f, spec), [f"고를 수 있는 카테고리: {' · '.join(cats)}", *(f"{c} — {d}" for c, d in cats.items() if d)],
              "카테고리가 없으면 그 이름이 어디에 서는지 정할 수 없다", [(f"{c}로 둔다", {"fix": [{"field": f, "category": c}]}) for c in dict.fromkeys(near(now, cats) + list(cats))][:4] + [_unread(x, f)],
              f"「{f}의 카테고리는 ○○」", f"{code} · category")


def _edge(x, e, code):
    """G48 · G4D · G4E — 관계의 끝 · 이름 · 짝이 목록 밖."""
    a, rel, b = e.get("from"), e.get("relation"), e.get("to")
    pats, cat = vocab(x.layer)["관계 패턴"], lambda v: COORD_CATEGORY if str(v).lstrip("@") in table_read.PARENTS else _cat(x.sc, x.fs.get(str(v).lstrip("@")) or {})      # noqa: E731
    lost = [(k, str(v)) for k, v in (("from", a), ("to", b)) if str(v).lstrip("@") not in x.fs and str(v).lstrip("@") not in STRUCT]
    fit = [p["rel"] for p in pats if (p["src"], p["dst"]) == (cat(a), cat(b)) and p["rel"] != rel]
    names = [*x.fs, *("@" + k for k in table_read.PARENTS)]
    return _b(x, code, f"{a} {rel} {b}", f"관계 「{a} → {b}」: " + ("끝 " + " · ".join(f"「{v}」" for _k, v in lost) + "이 필드가 아니다" if lost else f"{rel!r}이 목록에 없다" if code == "G4D" else f"이 둘은 {rel}로 이을 수 없다"),
              f"{a} —{rel}→ {b}" + ("" if lost else f" ({cat(a) or '?'} → {cat(b) or '?'})"),
              [f"필드: {' · '.join(x.fs)}" if lost else "고를 수 있는 관계: " + " · ".join(dict.fromkeys(f"{p['src']} —{p['rel']}→ {p['dst']}" for p in pats))], "목록 밖의 관계는 넣을 때 전부 거부된다",
              [(f"「{v}」을 「{n}」으로 고친다", {"edge": (e, {k: n})}) for k, v in lost for n in near(v, names)] + [(f"관계를 {r}로 바꾼다", {"edge": (e, {"relation": r})}) for r in dict.fromkeys(fit)]
              + ([("방향을 뒤집는다", {"edge": (e, {"from": b, "to": a})})] if code == "G4E" else []) + [("이 관계를 뺀다", {"edge": (e, None)})], "", f"{code} · edges")


def _column(x, p, w, n, d):
    """②의 열 어긋남 — 열이 표에 없다 · 필드가 목록 밖 · 인용이 그 열에 없다 · 열 없는 필드의 표시."""
    c, f, q, code = d.get("col"), d.get("field") or "", d.get("quote") or "", d["code"]
    cur = [y for y in x.ans["columns"] if y is not d.get("item")]
    to = lambda c2, f2: {"ans": {"columns": cur + [{"col": c2, "field": f2, "quote": ""}], "unread": [u for u in x.ans["unread"] if u["col"] != c2]}}    # noqa: E731
    if code == "표시":                                                   # 빈 칸의 뜻 · 복수값이 열 없는 필드에
        return _b(x, "표시", p, f"{p}: 열이 없는 필드에 적혔다", f"{p} — 이 필드로 읽는 열이 없다", [f"읽는 필드: {' · '.join(x.of)}"], "읽지 않는 필드에는 쓸 데가 없다",
                  [("그 표시를 지운다", {"ans": {"blank": [y for y in x.ans["blank"] if y["field"] != f], "multi": [y for y in x.ans["multi"] if y != f]}})] + [(f"{x.head(k)}을 「{f}」로 읽는다", {"read": [(k, f)]}) for k in (x.cols(f) if f in x.fs else [])], "", "blank · multi")
    real = [f"{x.head(c)}의 값: " + (" · ".join(f"R{r} 「{_flat(x.s.v(c, r))}」" for r in [r for r in range(x.hr + 1, x.s.R + 1) if x.s.t(c, r)][:VALS]) or "하나도 없다")] if c in x.s.cols else [f"표의 열은 {x.s.cols[0]} ~ {x.s.cols[-1]}"]
    drop = ("그 줄을 뺀다 — 이 열을 읽지 않는다", {"ans": {"columns": cur, "unread": [u for u in x.ans["unread"] if u["col"] in x.s.cols] + ([{"col": c, "state": "읽지 않음", "why": "사람이 골랐다"}] if c in x.s.cols and not any(y["col"] == c for y in cur + x.ans["unread"]) else [])}})
    fs = [*x.fs, *STRUCT]
    if code == "G49":
        opts = [(f"「{g}」로 읽는다", to(c, g)) for g in near(f, fs) or [g for g in fs if g not in x.of][:3]]
    else:
        opts = ([(f"{c}열이 맞다 — 그대로 「{f}」로 읽는다", {"trust": c})] if code == "인용" else []) + [(f"{k}열 {h!r}을 「{f}」로 읽는다", to(k, f)) for k, h in d.get("near") or [] if k != c]
    return _b(x, code, f"{c} {f}", f"{p}: {w}", f"{c}열 → " + (f"「{f}」" if f else "읽지 않음") + (f" · 근거로 적은 글 {q!r}" if q else ""), real + ([f"가까운 후보 {said_near(n)}"] if n else []) + ([f"필드: {' · '.join(fs)}"] if code == "G49" else []),
              "근거가 표에 없는 짝은 다른 열을 읽는 것일 수 있다" if code == "인용" else "표에도 목록에도 없는 자리는 읽을 수 없다", opts + [drop], f"「{jo(f or c + '열', '은는')} N열」" if code != "G49" else f"「{c}열은 ○○」", f"{code} · columns")


def _rows(x, p, w, _n, d):
    """①의 어긋남 — 헤더 · 데이터 행."""
    a, s = x.ans, x.s
    h, dt = a["header"], a["data"]
    at = [r for r in dict.fromkeys([h["from"], h["to"], dt["start"], dt["end"]]) if 1 <= r <= s.R] or [r for r in range(1, s.R + 1) if s.filled(r)][:3]
    opts = {"헤더 인용": [(f"헤더는 {h['from']}행이 맞다 — 그대로 둔다", {"ans": {"header": {**h, "quote": next((s.own(c, h["from"]) or s.t(c, h["from"]) for c in s.cols if s.t(c, h["from"])), "")}}})],
            "데이터 인용": [(f"데이터는 {dt['start']} ~ {dt['end']}행이 맞다 — 그대로 둔다", {"ans": {"data": {**dt, "quote": ""}}})],
            "건너뜀": [("그 행은 건너뛸 행에서 뺀다", {"ans": {"data": {**dt, "skip": [r for r in dt["skip"] if dt["start"] <= r <= dt["end"]]}}})]}.get(d["code"], [])
    return _b(x, "행", d["code"], f"{p}: {w}", f"헤더 {h['from']} ~ {h['to']}행 · 데이터 {dt['start']} ~ {dt['end']}행", ["표의 그 행:", *(s.line(r) for r in at)], "헤더와 데이터 행이 틀리면 열의 이름과 값이 통째로 어긋난다", opts,
              "「헤더는 N행 · 데이터는 M행부터」", "table_rows")


def lone(name, why, sample, dt, layer):
    """나머지 표본 하나가 이 대응표로 읽히지 않는다."""
    return _b(None, "표본", name, f"{name} — 다른 양식이다 · 따로 등록", "이 대응표 하나로 표본을 다 읽어야 한다", [why], "헤더가 다른 표는 대응표도 따로다",
              [(f"이 표본은 빼고 확정한다 — 따로 등록: python -m cli.register generate {dt} {layer} {sample}", {"drop": name, "sure": True})], "", "표본")


def form(name, bad):
    """고친 스키마로 같은 doc_type의 다른 양식이 새로 막힌다."""
    return _b(None, "양식", name, f"양식 「{name}」 — 고친 스키마로는 이 양식이 새로 막힌다", "스키마는 같은 doc_type의 양식이 함께 쓴다", [b["title"] + (f" — {b['hit'][0]}" if b["hit"] else "") for b in bad], "여기서 확정하면 그 양식의 문서가 들어가지 않는다",
              [("스키마 고침을 되돌린다 — 처음 스키마로 돌아가 다른 푸는 법을 고른다", {"undo": True, "sure": True})], "다른 푸는 법을 말로 적어도 된다", "schema")


def other(code, label, det):
    """그 밖 — 코드 문제."""
    line = " ".join(f"{code or ''} {label} — {det}".split())
    if code == DEAD:                           # 검사가 죽었다 — 무엇이 막히는지 모른다(B273)
        return _b(None, code, "", f"{label} — 등록하지 않는다", "검사(kit/run_adapter.py)가 끝까지 돌지 않았다", [det], "끝나지 않은 검사는 무엇이 막히는지 말하지 못한다 — 통과로 치지 않는다", [],
                  f"다시 재려면 Enter · 그대로면 q로 멈추고 이 한 줄을 허브에 알린다: {line}", "하네스")
    return _b(None, code or "?", "", "코드 문제다 — 말로 풀 수 없다", label, det.splitlines()[:3], "읽는 코드나 스키마 파일의 꼴이 틀렸다 — 열이나 역할을 바꿔도 풀리지 않는다", [], f"q로 멈추고 이 한 줄을 허브에 알린다: {line}", str(code))


FIELD = {"G4L": _split, "G4A": _empty, "G4H": _skel, "G4K": _miss, "G4I": _pair, "G4J": _attach, "G4P": _attach, "G4M": _many, "G46": _role, "G4C": _cate, "G47": lambda x, f: _cate(x, f, "G47")}
EDGE = ("G48", "G4D", "G4E")
DEAD = "검사"                                  # 검사가 끝나지 않았다(B273)


def build(bad, fails, **kw):
    """어긋남 `(자리, 까닭, 가까운 것, 표)`와 관문 FAIL `(코드, 라벨, 상세)` → 막음 목록(필드마다 한 건 · 같은 까닭은 한 번 · 그 밖은 끝)."""
    x = _Ctx(**kw)
    out, tail = {}, []
    for p, w, n, d in bad:
        c = d["code"]
        b = _edge(x, d["edge"], c) if c in EDGE else FIELD[c](x, d["field"]) if c in FIELD else _column(x, p, w, n, d) if "item" in d or c == "표시" else _rows(x, p, w, n, d) if c != "읽기" else other("G31", p, w)
        out.setdefault(b["key"], b)
    shape = {b["code"] for b in out.values()} & {"G46", "G47", "G4C", "G4J", "G49", *EDGE}
    if any(clash(g, x.kept) == "막음" for g in x.g4l):       # 등록의 문턱은 관문보다 낮다 — 관문 줄이 아니라 셈에서 세운다(B273)
        fails = [y for y in fails if y[0] != "G4L"] + [("G4L", "", "")]
    for c, lab, det in fails:
        names = [""] if c == "G4I" else [g["field"] for g in x.g4l if clash(g, x.kept) == "막음"] if c == "G4L" else re.findall(NAMED[c], det.splitlines()[0]) if c in NAMED and det else []
        got = [b for f in dict.fromkeys(names) for b in [(FIELD[c](x, f) if c in FIELD else None)] if b]
        if got or c in shape or (shape and c in ("G46", "G47", "G48", "G49", "G39", "G4C", "G4D", "G4E", "G4J", "G4P")):
            _ = [out.setdefault(b["key"], b) for b in got]
        elif c != "G33" or ("행", "조각") not in out:      # 조각 0은 제 막음이 말했다
            tail.append(other(c, lab, det))
    return [*out.values(), *tail]


# ================================================================ 화면 · LLM에 건네는 글
def tell(b):
    """`앞 답의 어긋남`에 싣는 글 — 제목 · 지금 · 걸린 예 · 까닭 · 푸는 길."""
    return f"{b['title']} · 지금 {b['now']} · 걸린 곳 {' / '.join(b['hit'])} · 까닭 {b['why']}" + (f" · 푸는 길: {' / '.join(o['label'].splitlines()[0] for o in b['opts'] if 'keep' not in o['patch'])}" if b["opts"] else "")


def number(blocks):
    """푸는 법의 번호 — 막음을 건너 이어 센다 · 표본에서 풀리지 않는 것은 번호가 없다 · `{번호: (막음, 푸는 법)}`."""
    return dict(enumerate(((b, o) for b in blocks for o in b["opts"] if not o.get("no")), 1))


def show(blocks, brief=False):
    """막음마다 다섯 칸(자르지 않는다) · `brief`면 제목과 푸는 법만."""
    no = {id(o): i for i, (_b0, o) in number(blocks).items()}
    for i, b in enumerate(blocks, 1):
        print(_screen.paint(f"✗ 막음 {i} / {len(blocks)} — {b['title']}", "막음"))
        if not brief:
            print(f"   지금   {b['now']}")
            for j, h in enumerate(b["hit"]):
                print(("   걸린 곳  " if not j else "            ") + h)
            print(f"   왜 막나  {b['why']}")
        print("   푸는 법  " + ("번호를 치거나 말로 적는다" if b["opts"] and b["say"] else "번호를 친다" if b["opts"] else "말로 적는다" if b["code"] == "행" else ""))
        for o in b["opts"]:
            print(f"     {no.get(id(o), '—')}  {o['label']}" + (f" — 이 표본에서는 풀리지 않는다({o['no']})" if o.get("no") else ""))
        if b["say"]:
            print(("     말로  " if b["opts"] or b["code"] == "행" else "     ") + b["say"])
        if not brief:
            if b.get("tip"):
                print(f"   판단의 제안  {b['tip']}")
            print(_screen.paint(f"   ({b['mark']})", "aux"))


def tally(old, new):
    gone = len({b["key"] for b in old} - {b["key"] for b in new})
    if new:
        print(_screen.paint("   아직 막힘 — " + (f"막음 {gone}건 풀림 · " if gone else "") + f"남은 막음 {len(new)}", "막음"))
    elif old:
        print(_screen.paint(f"   막음 {gone}건 풀림 · 남은 막음 0 — Enter로 확정", "head"))


def fix_text(f, spec, new):
    """필드 하나가 무엇에서 무엇으로 — `예방방안: 속성 → 서술`."""
    if new is None or spec is None:
        return f"{f}: " + ("필드를 뺐다" if new is None else f"새 필드({ROLE.get(new.get('role'), new.get('role'))})")
    a, b = ({**{k: v for k, v in y.items() if v}, "role": ROLE.get(y.get("role"), y.get("role"))} for y in (spec, new))
    name = {"role": "", "attach_to_field": "붙을 대상 ", "category": "카테고리 ", "target_category": "골격 카테고리 ", "optional": "비어도 됨 ", "contextual": "맥락마다 다른 값 "}
    say = lambda k, v: ("예" if v else "아니오") if k in ("optional", "contextual") else str(v or "없음")      # noqa: E731
    ks = [k for k in dict.fromkeys([*a, *b]) if a.get(k) != b.get(k)]
    if "role" in ks:                           # 역할이 바뀌면 따라 빠진 칸은 말하지 않는다
        ks = [k for k in ks if k == "role" or k in b]
    return f"{f}: " + " · ".join(f"{name.get(k, k + ' ')}{say(k, a.get(k))} → {say(k, b.get(k))}" for k in ks)


def schema_diff(a, b):
    """스키마의 바뀐 자리 `[({이름}, 글)]` — 필드 · 관계."""
    fa, fb = ((y or {}).get("fields") or {} for y in (a, b))
    out = [({f}, fix_text(f, fa.get(f), fb.get(f))) for f in dict.fromkeys([*fa, *fb]) if fa.get(f) != fb.get(f)]
    ea, eb = ((y or {}).get("edges") or [] for y in (a, b))
    line = lambda e: f"{e.get('from')} —{e.get('relation')}→ {e.get('to')}"      # noqa: E731
    return out + [(_ends(e), f"관계 {line(e)} 뺌") for e in ea if e not in eb] + [(_ends(e), f"관계 {line(e)} 더함") for e in eb if e not in ea]
