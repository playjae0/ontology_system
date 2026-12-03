# -*- coding: utf-8 -*-
"""칸 2.4 · ⑪ — **계층 사다리(문서당 1) · 골격 보기 · 시트 확인(시트당 1)** — LLM은 규칙을 정하고 확인한다 · 코드는 재료 · 적용 · 검사 (B132 ③⑤).

    사다리   입력 = 문서의 앞부분(사슬이 가장 깊이 내려간 첫 대목의 골격 보기 · 길어도 `FRONT_ROWS`행) + 문서 전체 서명 통계 + 코드 사다리 +
             문서 맥락 + 문서 힌트 — **줄 전문 0 · 층 0**(B148 ① — 층 카테고리 · 정의문 · 층 힌트를 받지 않는다) · 출력 = 단마다 서명 ·
             역할 + 번호 없는 제목의 규칙(카테고리 0 — 그래프 단계의 목차 노드화가 층마다 정한다)
    시트 확인 입력 = 그 시트의 **보기**(`view` — 줄마다 `R<n>` + 앞 `VIEW_CHARS`자 · 본문 줄 포함 · 사람 화면 · md와 같은 함수 · B218 ①) +
             사다리 + 문서 힌트 · 출력 = 판단 필요 행마다 답(빠짐없이) + 고침(동사 `structure_edit.WHATS`) + 사다리 고침 + 상위 구조(머리 ·
             무시 · 상위 절 · 나눔 · 「초안 그대로」 — 상위 `DEPTH`단 · `upper_edits`가 고침으로)
    검사     서명은 그 문서에 있는 것 · 역할은 셋 · 조건은 닫힌 목록 — **어긋난 칸만** 버린다(결함 로그)
    답 꼴   `shape` 한 함수(실호출 답 · mock 힌트) — 답이 dict가 아니면 답 전체를 · 목록이어야 하는 칸이 목록이 아니면 그 칸을 버린다
             (사다리는 코드 사다리 · 시트 확인은 사다리 목차 그대로 · 결함 로그 한 줄 — B134 ②)

mock — 사다리는 힌트 `<doc_id>@ladder.json` · 시트 확인은 `<doc_id>@structure.json`의 그 시트(`{answers, edits, rules}` 또는 나무
`[{text, depth, role, name?}]` — 나무는 지금 목차에 대한 고침으로 바꿔 쓴다 · 옛 힌트의 `category`는 읽지 않는다) · 없으면 판정 없음
(사다리는 코드 사다리).
"""
from __future__ import annotations

import json

from core.llm import gateway
from core.state import log, store
from parser import ladder as PL
from parser import sig as SG
from core.build.structure_edit import SCOPES as SE_SCOPES
from parser.struct_rule import FRAME_ROW, ROLES, TARGET_ROLES

_LOG = log.get(__name__)

#: 지시문 이름(`prompts/2.4_ladder.md` — 사다리 · 시트 확인 · 판이 따로 · 개요 · 덱은 `3.3_outline.md`)
PROMPT = "ladder"
#: 골격 보기의 제목 줄 앞부분 글자 · 판단 필요 행의 앞뒤 줄 수 · 사다리 입력의 앞부분 행 수(창작 기본값)
HEAD_CHARS = 40
NEAR = 2
FRONT_ROWS = 60
#: **보기**(B218 ① — 시트 확인 입력 · 사람 화면 · md 한 벌)의 줄마다 앞 글자 · 시트당 줄 상한(넘으면 청크 경계 앞뒤 3줄 + 제목 후보만) ·
#: LLM이 정하는 상위 단 수(머리 · 상위 절 · 나눔 — 그 아래 제목은 코드 초안 그대로) — 창작 기본값
VIEW_CHARS = 60
VIEW_ROWS = 600
DEPTH = 2


def _knob(name):
    """사다리 · 시트 확인 입력의 손잡이(B185 ① — 기본 = 위 상수)."""
    from core.state import knobs
    return knobs.get(name)

_ROLE = {"type": ["string", "null"], "enum": list(ROLES) + [None]}
_SPAN = {"type": "array", "items": {"type": "object", "properties": {"from": {"type": "integer"}, "to": {"type": "integer"},
                                                                     "why": {"type": "string"}},
                                    "required": ["from", "to", "why"], "additionalProperties": False}}
#: 답의 상위 구조 칸(힌트 처리의 `upper`가 가리킨다)
UPPER = ("head", "ignore", "sections", "split", "tree")
LADDER_SCHEMA = {
    "type": "object",
    "properties": {
        "levels": {"type": "array", "items": {
            "type": "object",
            "properties": {"sigs": {"type": "array", "items": {"type": "string"}}, "role": _ROLE,
                           "rows": {"type": "array", "items": {"type": "integer"}}, "why": {"type": "string"}},
            "required": ["sigs", "role", "rows", "why"], "additionalProperties": False}},
        "unnumbered": {"type": "array", "items": {
            "type": "object",
            "properties": {"when": {"type": "array", "items": {"type": "string"}}, "level": {"type": "integer"},
                           "role": _ROLE, "why": {"type": "string"}},
            "required": ["when", "level", "role", "why"], "additionalProperties": False}}},
    "required": ["levels", "unnumbered"], "additionalProperties": False,
}


def check_schema():
    from core.build.structure_edit import EDIT_SCHEMA
    return {"type": "object",
            "properties": {
                "answers": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"row": {"type": "integer"}, "heading": {"type": "boolean"},
                                   "parent": {"type": ["integer", "null"]}, "role": _ROLE,
                                   "name": {"type": ["string", "null"]}, "why": {"type": "string"}},
                    "required": ["row", "heading", "parent", "role", "name", "why"],
                    "additionalProperties": False}},
                "edits": EDIT_SCHEMA["properties"]["edits"], "rules": EDIT_SCHEMA["properties"]["rules"],
                # 힌트 처리(B216 ② — 힌트마다 한 번: 번호 · 갈래 · 그 힌트로 낸 고침 · 규칙의 번호(1부터) · 못 함 이유)
                "hint_status": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"hint": {"type": "integer"}, "kind": {"type": "string", "enum": list(HINT_KINDS)},
                                   "edits": {"type": "array", "items": {"type": "integer"}},
                                   "rules": {"type": "array", "items": {"type": "integer"}}, "why": {"type": ["string", "null"]},
                                   "upper":{"type": "array", "items": {"type": "string", "enum": list(UPPER)}}},
                    "required": ["hint", "kind", "edits", "rules", "why", "upper"], "additionalProperties": False}},
                # 상위 구조(B218 ② — 머리 하나 · 무시 구간 · 상위 절 · 나눔 구간 · 「초안 그대로」)
                "head": {"type": ["object", "null"], "properties": {"row": {"type": "integer"}, "why": {"type": "string"}},
                         "required": ["row", "why"], "additionalProperties": False},
                "ignore": _SPAN, "split": _SPAN,
                "sections": {"type": "array", "items": {
                    "type": "object", "properties": {"row": {"type": "integer"}, "level": {"type": "integer"}, "why": {"type": "string"}},
                    "required": ["row", "level", "why"], "additionalProperties": False}},
                "as_draft": {"type": "boolean"},
                # 행 나무(B225 ① — 그 시트의 제목 줄 전부 · 빠진 줄은 본문 · `cut`이면 그 제목 앞에서 절(청크)을 자른다)
                "tree": {"type": "array", "items": {
                    "type": "object", "properties": {"row": {"type": "integer"}, "parent": {"type": ["integer", "null"]},
                                                     "cut": {"type": "boolean"}, "why": {"type": "string"}},
                    "required": ["row", "parent", "cut", "why"], "additionalProperties": False}}},
            "required": ["answers", "edits", "rules", "hint_status", "head", "ignore", "split", "sections", "as_draft", "tree"],
            "additionalProperties": False}


# ---------------------------------------------------------------- 골격 보기 (코드 — 줄 전문 0)
def _depth_of(heads):
    d = {}
    for h in heads:
        p = h.get("parent")
        d[h["row"]] = d.get(p, 0) + 1 if p not in (None, FRAME_ROW) else 1
    return d


def _head(x):
    t, n = str(x.get("text") or "").strip(), _knob("ladder_head_chars")
    return t[:n] + (f"…총 {len(t)}자" if len(t) > n else "")


def skeleton(labs, heads, needs, lo=None, hi=None):
    """그 시트의 **골격 보기** — 제목 줄 · 판단 필요 행(이유 · 앞뒤 `NEAR`줄) · 접힌 본문(`R40~R52 본문 13줄`) · `lo`~`hi` 행만."""
    rows = [x for x in labs if x["row"] != FRAME_ROW and (lo is None or lo <= x["row"]) and (hi is None or x["row"] <= hi)]
    head = {h["row"]: h for h in heads}
    need = {n["row"]: n for n in needs}
    toc = _depth_of(heads)
    eg = {r for n in needs for r in list(n.get("rows") or [])[:2]}       # 같은 꼴 묶음의 예시 둘도 앞뒤와 함께 (B139 ③)
    k = _knob("ladder_near_lines")
    near = {r for n in set(need) | eg for i, x in enumerate(rows) if x["row"] == n
            for r in (y["row"] for y in rows[max(0, i - k):i + k + 1])}
    out, body = [], []

    def flush():
        if body:
            out.append({"kind": "본문", "rows": f"R{body[0]}~R{body[-1]}" if len(body) > 1 else f"R{body[0]}", "n": len(body)})
            body.clear()
    for x in rows:
        r = x["row"]
        rest = [m for m in x.get("marks") or [] if not str(m).startswith(PL.FORMAT)]
        base = {"row": r, "sig": x.get("sig"), "head": _head(x), "depth": x.get("depth") or 0, "col": x.get("col"),
                **({"fmt": PL.fmt_text(x)} if PL.fmt_text(x) else {}),        # 짧은 서식 표시 — 보조 단서 (B137 ③)
                **({"marks": rest} if rest else {})}
        at = {"toc": toc.get(r), "parent": head[r].get("parent"), "role": head[r].get("role"),
              **({"title": True} if head[r].get("sig") == PL.TITLE else {})} if r in head else {}
        if r in need:                                       # 판단 필요가 먼저 — 제목으로 선 줄이어도 이유를 단다
            flush()
            out.append({"kind": "판단 필요", **base, **at, "need": need[r]["kind"], "why": need[r]["why"]})
        elif r in head:
            flush()
            out.append({"kind": "제목", **base, **at})
        elif r in near:
            flush()
            out.append({"kind": "앞뒤", **base})
        else:
            body.append(r)
    flush()
    return out


def view(labs, heads, needs, starts=None, fold=False, skip=()):
    """**보기**(B218 ① — 시트 확인 입력 · 사람 `--step` 화면 · md가 이 함수 하나) — 시트 머리 한 줄 + **줄마다** `R<n> <표지> <앞 N자>`
    (본문 줄 포함 · 표 줄은 ` | `로 이은 글 · 끝에 들여쓰기 깊이 · 서식) · 표지: `✂` 청크 경계(`starts` — 없으면 초안의 상위 n단 제목) ·
    `#d` 목차 깊이(역할) · `?ⓐ` 판단 필요 · `무시`(`skip` 행) · `↳<선 까닭>`(초안이 그 자리에 세운 까닭 · 사다리 밖 긴 번호 줄은
    `↳긴 줄(본문)` — B222 ②). `fold`(사람 화면 기본) 또는 줄 상한을 넘으면 본문을 접는다(상한은 청크 경계
    앞뒤 3줄을 남긴다) — 「…n줄 접음」."""
    n, rows = _knob("structure_view_chars"), [x for x in labs if x["row"] != FRAME_ROW]
    head, need, toc = {h["row"]: h for h in heads}, {x["row"]: x for x in needs}, _depth_of(heads)
    starts = set(starts) if starts is not None else {r for r, d in toc.items() if d <= _knob("structure_depth")}
    keep = None
    if fold or len(rows) > _knob("structure_view_rows"):
        k, at = (0 if fold else 3), {x["row"]: i for i, x in enumerate(rows)}
        keep = set(head) | set(need) | {rows[j]["row"] for r in starts if r in at
                                        for j in range(max(0, at[r] - k), min(len(rows), at[r] + k + 1))}
    top = next((h["row"] for h in heads if h.get("sig") == PL.TITLE), None)
    out, gap = [f"시트 '{next((x['text'] for x in labs if x['row'] == FRAME_ROW), '')}' · 줄 {len(rows)} · 제목 {len(toc)}"
                f" · 머리 {f'R{top}' if top is not None else '없음'}"], 0
    for x in rows:
        r, t = x["row"], str(x.get("text") or "").strip()
        if keep is not None and r not in keep:
            gap += 1
            continue
        if gap:
            out.append(f"…{gap}줄 접음")
        gap, h = 0, head.get(r)
        mk = (["✂"] if r in starts else []) + ([f"#{toc[r]}" + (f"({h['role']})" if h.get("role") else "")] if h else []) \
            + ([f"?{need[r]['kind']}"] if r in need else []) + (["무시"] if r in skip else []) \
            + ([f"↳{h['cause']}"] if h and h.get("cause") else ["↳긴 줄(본문)"] if not h and x.get("sig") and not PL._short(x) else [])
        tail = ([f"깊이 {x['depth']}"] if x.get("depth") else []) + ([PL.fmt_text(x)] if PL.fmt_text(x) else [])
        out.append(" ".join([f"R{r}"] + mk + [t[:n] + ("…" if len(t) > n else "")]) + (f"  [{' · '.join(tail)}]" if tail else ""))
    return out + ([f"…{gap}줄 접음"] if gap else [])


def front(frames, built):
    """사다리 입력의 **앞부분** — 사슬이 가장 깊이 내려간 첫 대목(그 제목의 맨 위 조상 줄부터 · 길어도 `FRONT_ROWS`행)의 골격 보기."""
    best, front_rows = None, _knob("ladder_front_rows")
    for name, labs in frames.items():
        heads = (built.get(name) or {}).get("headings") or []
        for r, d in _depth_of(heads).items():
            if best is None or d > best[0]:
                best = (d, name, r, heads)
    if best is None:
        name = next(iter(frames), None)
        return {"frame": name, "skeleton": skeleton(frames[name][:front_rows + 1], [], []) if name else []}
    _d, name, r, heads = best
    parent = {h["row"]: h.get("parent") for h in heads}
    top = r
    while parent.get(top) not in (None, FRAME_ROW):
        top = parent[top]
    rows = [x["row"] for x in frames[name] if x["row"] != FRAME_ROW]
    i = rows.index(top) if top in rows else 0
    j = min(len(rows), max(rows.index(r) + 10 if r in rows else i + front_rows, i + 1))
    span = rows[i:min(j, i + front_rows)]
    needs = (built.get(name) or {}).get("needs") or []
    return {"frame": name, "skeleton": skeleton(frames[name], heads, needs, span[0], span[-1]) if span else []}


# ---------------------------------------------------------------- 답 꼴 검사 (B134 ② — 실호출 답 · mock 힌트가 같은 함수)
#: 답 종류마다 **목록이어야 하는 칸** · 칸 항목의 조건(dict 밖은 늘 뺀다)
SHAPE = {"사다리": ("levels", "unnumbered"), "시트 확인": ("answers", "edits", "rules", "ignore", "split", "sections", "tree")}
_ITEM_OK = {"rules": lambda x: isinstance(x.get("shape"), str) or isinstance(x.get("row"), int)}
#: 힌트 처리의 갈래(B216 ② — 시트 확인 답의 `hint_status`)
HINT_KINDS = ("행", "규칙", "못 함")


def shape(doc_id, what, out, frame=None):
    """답 꼴 검사 — `(쓸 답 또는 None, 버린 것 [사유])` · 답이 없으면 `(None, [])` · dict가 아니면 답 전체를 버린다(None) · 목록이어야
    하는 칸(`SHAPE`)이 목록이 아니면 그 칸을 빈 목록으로 · 목록 안의 꼴이 어긋난 항목은 뺀다 · 버린 것이 있으면 결함 로그 한 줄
    (문서 · 시트 · 어긋난 칸) — 정상 답은 그대로 지나간다."""
    if out is None:
        return None, []
    if not isinstance(out, dict):
        clean, bad = None, [f"답 전체({type(out).__name__})"]
    else:
        clean, bad = dict(out), []
        for k in SHAPE[what]:
            v = out.get(k)
            if v is None:
                clean[k] = []
            elif not isinstance(v, list):
                clean[k] = []
                bad.append(f"{k}({type(v).__name__})")
            else:
                ok = _ITEM_OK.get(k, lambda _x: True)
                clean[k] = [x for x in v if isinstance(x, dict) and ok(x)]
                if len(clean[k]) < len(v):
                    bad.append(f"{k} 항목 {len(v) - len(clean[k])}")
    if bad:
        store.append_defect(f"{doc_id}: {what} — 답 꼴 어긋남" + (f" · 시트 '{frame}'" if frame else "")
                            + f" · {' · '.join(bad)} → 그 칸 버림")
    return clean, bad


# ---------------------------------------------------------------- 사다리 — 호출 · mock · 검사
def ask_ladder(frames, built, code, ctx=None, hints=None):
    """사다리 실호출 — 지시문은 공통 지시문 그대로(층 힌트 0 · B148 ①) · 입력에 층 카테고리 0."""
    with gateway.branch("구조 사다리"):                    # 태그는 시트 확인과 같다 — 끝 표의 갈래는 따로 (B139 ⑤)
        out = gateway.chat(
            [{"role": "system", "content": gateway.prompt(PROMPT)},
             {"role": "user", "content": json.dumps(
                 {"task": "ladder", "context": ctx or {}, "front": front(frames, built),
                  "stats": PL.stats(frames), "code_ladder": code, "hints": list(hints or [])}, ensure_ascii=False)}],
            json_schema=LADDER_SCHEMA, point="structure")
    return out or {}


def hint_ladder(doc_id):
    from core.state import fixtures as _fx
    p = _fx.EXTRACT_HINTS / f"{doc_id}@ladder.json"
    if not p.exists():
        return None
    gateway.mock("structure", f"힌트(사다리) {p.name}")
    return json.loads(p.read_text(encoding="utf-8"))


def _when_ok(w):
    w = str(w)
    return w in PL.WHEN or w.startswith("깊이 ") or w.startswith("시작 열 ")


def check_ladder(doc_id, raw, frames):
    """사다리 답의 검사 — `(사다리 또는 None, 버림 [사유])` · 서명은 그 문서에 있는 것 · 한 서명은 한 단 · 역할 셋 ·
    조건 닫힌 목록 — 어긋난 칸만 버린다(남은 단 · 규칙이 0이면 None → 코드 사다리 · 번호 없는 문서는 규칙만으로 선다)."""
    raw, bad = shape(doc_id, "사다리", raw)
    if raw is None:
        return None, bad
    have = {x["sig"] for labs in frames.values() for x in labs if x.get("sig")}
    used, levels = set(), []

    def drop(why):
        store.append_defect(f"{doc_id}: 계층 사다리 — {why}")
        bad.append(why)
    for lv in raw["levels"]:
        if not isinstance(lv.get("sigs"), list):
            drop(f"단의 서명 칸 꼴({type(lv.get('sigs')).__name__}) — 그 단 버림")
            continue
        sigs = []
        for s in lv["sigs"]:
            if s not in have:
                drop(f"문서에 없는 서명 '{s}'")
            elif s in used:
                drop(f"서명 '{s}'이 두 단에 있다(앞 단만)")
            else:
                sigs.append(s)
                used.add(s)
        if not sigs:
            continue
        role = lv.get("role") if lv.get("role") in ROLES else None
        if lv.get("role") not in (None, *ROLES):
            drop(f"역할 밖 '{lv.get('role')}'")
        levels.append({"sigs": sigs, "role": role, "why": str(lv.get("why") or "")[:200],
                       "rows": [r for r in (lv.get("rows") if isinstance(lv.get("rows"), list) else []) if isinstance(r, int)][:6]})
    rules = []
    for u in raw["unnumbered"]:
        if not isinstance(u.get("when"), list) or not u["when"] or not all(_when_ok(w) for w in u["when"]) \
                or not isinstance(u.get("level"), int) or not 0 <= u["level"] <= len(levels) \
                or u.get("role") not in (None, *ROLES):
            drop(f"번호 없는 제목 규칙 버림 {json.dumps(u, ensure_ascii=False)[:120]}")
            continue
        rules.append({"when": [str(w) for w in u["when"]], "level": u["level"], "role": u.get("role"),
                      "why": str(u.get("why") or "")[:200]})
    if not levels and not rules:
        return None, bad
    return {"levels": levels, "unnumbered": rules}, bad


def scope_of(rule):
    """사다리 고침의 범위 — 없으면 「꼴 전부」(옛 답 · 힌트 · B137 ⑤)."""
    return rule.get("scope") or SE_SCOPES[0]


def check_rules(doc_id, frame, rules, have):
    """사다리 고침의 검사(B137 ⑤ — 기계적) — `(쓸 규칙, 버림 [{규칙 …, 버림}])` · 서명 · 부모 서명은 그 문서에 있는 것 · 범위는 닫힌 둘 ·
    「첫 서수 목록」은 부모 서명이 있어야 한다 — 밖이면 그 규칙만 버린다(결함 로그)."""
    kept, bad = [], []
    for x in rules or []:
        why = None
        if x.get("shape") not in have:
            why = f"문서에 없는 서명 '{x.get('shape')}'"
        elif scope_of(x) not in SE_SCOPES:
            why = f"범위 밖 '{x.get('scope')}'"
        elif x.get("parent_shape") is not None and x["parent_shape"] not in have:
            why = f"문서에 없는 부모 서명 '{x['parent_shape']}'"
        elif scope_of(x) == SE_SCOPES[1] and not x.get("parent_shape"):
            why = "첫 서수 목록 규칙에 부모 서명이 없다"
        if why:
            store.append_defect(f"{doc_id}: 사다리 고침 버림 — {why} (시트 '{frame}')")
            bad.append({**x, "버림": why})
        else:
            kept.append(x)
    return kept, bad


def fix_ladder(ladder, rules):
    """**사다리 고침**(시트 확인 · 사람 힌트의 규칙 `{shape, role, parent_shape, scope, said}` — `shape` = 서명) — 새 사다리 · 결정적.

    범위 「꼴 전부」 — 그 서명의 단에 역할을 건다(단에 서명이 여럿이면 그 서명만 떼어 같은 자리에 새 단) · `parent_shape`가 오면
    그 서명을 그 서명 단의 바로 아래 단으로 옮긴다 · 사다리에 없는 서명은 맨 아래(또는 부모 서명 아래)에 새 단으로 · 역할 밖은 역할 없음.
    범위 「첫 서수 목록」(B137 ⑤) — 단은 그대로 두고 `lists`에 「`parent_shape` 아래에서 첫 서수로 시작하는 그 서명의 목록」을 건다(그 목록의
    줄만 그 줄의 자식 · 역할 — `parser/ladder.apply`) · 옛 규칙의 `category`는 읽지 않는다(B148 ①)."""
    levels = [dict(lv, sigs=list(lv.get("sigs") or [])) for lv in (ladder or {}).get("levels") or []]
    lists = [dict(u) for u in (ladder or {}).get("lists") or []]
    for rule in rules or []:
        s, psh = rule.get("shape"), rule.get("parent_shape")
        role = rule.get("role") if rule.get("role") in ROLES else None
        if not s:
            continue
        if rule.get("same_as"):                              # 같은 단(B216 ③) — 상대 꼴의 단에 든다(그 단의 역할)
            to = next((lv for lv in levels if rule["same_as"] in lv["sigs"]), None)
            if to is not None and s not in to["sigs"]:
                for lv in levels:
                    if s in lv["sigs"]:
                        lv["sigs"].remove(s)
                to["sigs"].append(s)
                levels = [lv for lv in levels if lv["sigs"]]
            continue
        if scope_of(rule) == SE_SCOPES[1]:
            if psh:
                lists = [u for u in lists if (u["shape"], u["parent_shape"]) != (s, psh)] + [
                    {"shape": s, "parent_shape": psh, "role": role,
                     "why": str(rule.get("said") or "사람 힌트")[:200], "by": "고침"}]
            continue
        at = next((i for i, lv in enumerate(levels) if s in lv["sigs"]), None)
        if at is not None:
            levels[at]["sigs"].remove(s)
            if not levels[at]["sigs"]:
                levels.pop(at)
            else:
                at += 1
        pi = next((i for i, lv in enumerate(levels) if psh in lv["sigs"]), None) if psh else None
        where = pi + 1 if pi is not None else (at if at is not None else len(levels))
        levels.insert(min(where, len(levels)), {"sigs": [s], "role": role,
                                                "why": str(rule.get("said") or "사람 힌트")[:200], "rows": [], "by": "고침"})
    return {**(ladder or {}), "levels": levels, **({"lists": lists} if lists else {})}


# ---------------------------------------------------------------- 시트 확인 — 호출 · mock · 답을 고침으로
def ask_check(frame, labs, built, ladder, ctx=None, hints=None, prev=None, retry=None, span=None):
    """시트 확인 실호출 — 공통 지시문 그대로(층 힌트 0 · B148 ①) · 입력에 층 카테고리 0 · `retry`는 한 번 다시 묻는 까닭(B216 ②) ·
    `span`(힌트의 행 구간)이면 보기는 그 구간 ± `ladder_near_lines` 줄만(B225 ④)."""
    out = gateway.chat(
        [{"role": "system", "content": gateway.prompt(PROMPT)},
         {"role": "user", "content": json.dumps(
             {"task": "check", "frame": frame, "context": ctx or {}, "ladder": ladder,
              "view": span_view(labs, built, span), "depth": _knob("structure_depth"), **({"span": list(span)} if span else {}),
              "needs": [{"row": n["row"], "need": n["kind"], "why": n["why"], **({"rows": n["rows"]} if n.get("rows") else {})}
                        for n in built["needs"]],
              "hints": list(hints or []), "previous": prev, **({"retry": retry} if retry else {})}, ensure_ascii=False)}],
        json_schema=check_schema(), point="structure")
    return out                                              # 꼴 검사는 부르는 쪽이 `shape`로(mock 힌트와 같은 함수 — B134 ②)


def span_view(labs, built, span=None):
    """시트 확인 입력의 보기 — 구간이 있으면 그 구간 ± `ladder_near_lines` 줄만(B225 ④ — 구간 밖 0 · 행 번호는 시트 그대로)."""
    if not span:
        return view(labs, built["headings"], built["needs"])
    k, rows = _knob("ladder_near_lines"), [x["row"] for x in labs if x["row"] != FRAME_ROW]
    at = [i for i, r in enumerate(rows) if span[0] <= r <= span[1]]
    if not at:
        return view(labs, built["headings"], built["needs"])
    i, j = at[0], at[-1]
    keep = set(rows[max(0, i - k):j + k + 1])
    return view([x for x in labs if x["row"] == FRAME_ROW or x["row"] in keep], [h for h in built["headings"] if h["row"] in keep],
                [n for n in built["needs"] if n["row"] in keep])


def tree_heads(labs, heads, tree, span=None):
    """**LLM 나무 → 제목**(B225 ① — 답을 나무로 바꾸는 한 함수) — 든 줄은 제목(부모 · `cut`) · 빠진 줄은 본문 · `span`이면 그 구간의
    제목 줄만 바꾸고 구간 밖은 `heads` 그대로 · 검사(시트에 있는 줄 · 부모가 앞의 제목 — 고리 0)에 걸린 줄은 `heads`의 자리 그대로 ·
    역할 · 이름은 그 줄의 앞 제목 것 · `(제목, 버림 [{row, 버림}])`."""
    order = {x["row"]: i for i, x in enumerate(labs) if x["row"] != FRAME_ROW}
    inside = (lambda r: span[0] <= r <= span[1]) if span else (lambda r: True)      # noqa: E731
    base = {h["row"]: h for h in heads}
    out = {r: dict(h) for r, h in base.items() if r == FRAME_ROW or r not in order or not inside(r)}
    bad = []
    for x in sorted((x for x in tree if isinstance(x, dict) and inside(x.get("row") if isinstance(x.get("row"), int) else -1)),
                    key=lambda x: order.get(x.get("row"), -1)):
        r, p = x.get("row"), (None if x.get("parent") == FRAME_ROW else x.get("parent"))
        why = ("시트에 없는 줄" if r not in order else None if p is None or p in out and order.get(p, 1 << 30) < order[r]
               else f"부모 R{p}가 앞의 제목이 아니다")
        if why:
            bad.append({"row": r, "what": "행 나무", "src": "tree", "버림": why})
            out.update({r: dict(base[r])} if r in base else {})
            continue
        out[r] = {**{k: v for k, v in (base.get(r) or {"role": None, "name": None}).items() if k not in ("cut", "cause")},
                  "row": r, "parent": p, **({"cut": True} if x.get("cut") else {})}
    for h in out.values():                       # 본문이 된 줄을 부모로 받던 구간 밖 줄 — 그 위 제목으로
        while h.get("parent") not in (None, FRAME_ROW) and h["parent"] not in out:
            h["parent"] = (base.get(h["parent"]) or {}).get("parent")
    return sorted(out.values(), key=lambda h: order.get(h["row"], -1)), bad


def hint_check(doc_id, frame, labs, heads, needs=()):
    """mock — 그 시트의 힌트 · 없으면 None. 나무 꼴(`[{text, depth, role, name?}]`)은 지금 목차에 대한 고침으로 바꾼다
    (나무는 줄 전부를 말하므로 판단 필요의 답을 겸한다 — 판단 필요 행은 답으로 · 나머지는 고침으로)."""
    from core.state import fixtures as _fx
    p = _fx.EXTRACT_HINTS / f"{doc_id}@structure.json"
    if not p.exists():
        return None
    hint = json.loads(p.read_text(encoding="utf-8")).get(frame)
    if hint is None:
        return None
    gateway.mock("structure", f"힌트(시트 확인) {p.name} · {frame}")
    if not isinstance(hint, list):
        return hint                                         # `{answers, edits, rules}` — 꼴 검사는 `shape`(B134 ②)
    want = _tree_rows(labs, hint)
    ask = {n["row"] for n in needs}
    answers = [{"row": r, "heading": r in want, "parent": (want.get(r) or {}).get("parent"),
                **{k: (want.get(r) or {}).get(k) for k in ("role", "name")}, "why": "힌트 나무"} for r in sorted(ask)]
    return {"answers": answers, "edits": tree_edits(labs, heads, hint, skip=ask), "rules": []}


def _tree_rows(labs, tree):
    """나무 꼴 → `{행: {parent, role, name}}`(줄 글자로 찾는다 — 같은 글자는 차례대로 · 0단은 시트)."""
    rows = [x for x in labs if x["row"] != FRAME_ROW]
    want, stack, at = {}, [], 0
    for e in tree or []:
        if not isinstance(e, dict):
            continue
        d = int(e.get("depth") or 0)
        if d == 0:
            continue
        t = str(e.get("text") or "").strip()
        i = next((j for j in range(at, len(rows)) if str(rows[j]["text"]).strip() == t), None)
        if i is None:
            _LOG.warning("문서 구조 힌트 — 없는 줄 %r (건너뜀)", t)
            continue
        at = i + 1
        while stack and stack[-1][0] >= d:
            stack.pop()
        want[rows[i]["row"]] = {"parent": stack[-1][1] if stack else None, **{k: e.get(k) for k in ("role", "name")}}
        stack.append((d, rows[i]["row"]))
    return want


def tree_edits(labs, heads, tree, skip=()):
    """나무 꼴 힌트 → 지금 목차에 대한 고침(제목 더함 · 제목 뺌 · 부모 바꿈 · 역할 · 대상) — 고친 뒤가 그 나무다(`skip` 행은 답이 맡는다)."""
    want = _tree_rows(labs, tree)
    frame_t = next((e for e in tree or [] if isinstance(e, dict) and int(e.get("depth") or 0) == 0), None)
    have = {h["row"]: h for h in heads}
    edits = []
    for r in [h["row"] for h in heads if h["row"] not in want and h["row"] != FRAME_ROW and h["row"] not in skip]:
        edits.append(_e(r, "제목 뺌", why="힌트 나무에 없다"))
    for r, w in want.items():
        if r in skip:
            continue
        if r not in have:
            edits.append(_e(r, "제목 더함", parent=w["parent"], role=w["role"], why="힌트 나무"))
        elif have[r].get("parent") != w["parent"]:
            edits.append(_e(r, "부모 바꿈", parent=w["parent"], why="힌트 나무"))
        if w.get("role") in TARGET_ROLES and w.get("name"):
            edits.append(_e(r, "대상", name=w["name"], why="힌트 나무"))
        elif w.get("role"):
            edits.append(_e(r, "역할", role=w["role"], why="힌트 나무"))
    if frame_t and frame_t.get("role"):
        edits.append(_e(FRAME_ROW, "대상" if frame_t.get("name") else "역할", role=frame_t.get("role"),
                        name=frame_t.get("name"), why="힌트 나무(시트)"))
    return edits


def _e(row, what, **kw):
    return {"row": row, "what": what, "parent": kw.get("parent"), "to_row": None, "role": kw.get("role"),
            "name": kw.get("name"), "why": kw.get("why") or "",
            **({"src": kw["src"]} if kw.get("src") else {})}


def group_rules(needs, answers, labs):
    """**같은 꼴 판단 필요의 답 → 규칙 한 줄**(B139 ③) — 사다리 밖 꼴(ⓐ · `rows`)의 답이 제목이면 그 꼴을 사다리에 넣는 규칙
    (`꼴 전부` · 부모 서명 = 답의 부모 줄의 서명 — 없으면 맨 아래 단) · 본문이면 규칙 0(그 꼴 줄은 본문 그대로)."""
    sig = {x["row"]: x.get("sig") for x in labs}
    ask = {n["row"]: n for n in needs if n.get("rows") and n["kind"] == "ⓐ"}
    out = []
    for a in answers or []:
        n = ask.get(a.get("row"))
        if n and a.get("heading") and sig.get(n["row"]):
            out.append({"shape": sig[n["row"]], "role": a.get("role"),
                        "parent_shape": sig.get(a.get("parent")), "scope": SE_SCOPES[0],
                        "said": f"판단 필요 답 — '{SG.show(sig[n['row']])}' 줄 {len(n['rows'])}줄은 제목 · {a.get('why') or ''}"[:200]})
    return out


def upper_edits(labs, heads, out):
    """**상위 구조 칸 → 고침**(B218 ② — 결정적 · 검사): 머리 → `머리` · 무시 → `무시` · 나눔 → `나눔` · 상위 절(단 1~n · 이름은 줄 글자 그대로)
    → `제목 더함` · `부모 바꿈`(부모 = 앞의 한 단 위 절 · 1단은 머리) — `(고침, 버림 [{칸, 버림}])` · 어긋난 칸만 버린다."""
    order = [x["row"] for x in labs if x["row"] != FRAME_ROW]
    have, eds, bad = {h["row"]: h for h in heads}, [], []
    hd = (out or {}).get("head")
    if isinstance(hd, dict):
        if hd.get("row") in order:
            eds.append(_e(hd["row"], "머리", why=hd.get("why"), src="head"))
        else:
            bad.append({"row": hd.get("row"), "what": "머리", "src": "head", "버림": "시트에 없는 줄"})
    for k, w in (("ignore", "무시"), ("split", "나눔")):
        for x in (out or {}).get(k) or []:
            a, b = x.get("from"), x.get("to")
            if a in order and b in order and a <= b:
                eds.append({**_e(a, w, why=x.get("why"), src=k), "to_row": b})
            else:
                bad.append({"row": a, "what": w, "src": k, "버림": "구간이 시트 밖 · 거꾸로"})
    up = {0: hd.get("row") if isinstance(hd, dict) and hd.get("row") in order else None}
    for x in sorted((out or {}).get("sections") or [], key=lambda x: order.index(x["row"]) if x.get("row") in order else -1):
        r, lv = x.get("row"), x.get("level")
        why = ("시트에 없는 줄" if r not in order else f"단 {lv}은 1~{_knob('structure_depth')} 밖"
               if not isinstance(lv, int) or not 1 <= lv <= _knob("structure_depth") else None if lv - 1 in up else f"앞에 단 {lv - 1} 절이 없다")
        if why:
            bad.append({"row": r, "what": "상위 절", "src": "sections", "버림": why})
            continue
        eds.append(_e(r, "부모 바꿈" if r in have else "제목 더함", parent=up[lv - 1], why=x.get("why") or "상위 절", src="sections"))
        up = {**{d: v for d, v in up.items() if d < lv}, lv: r}
    return eds, bad


def same_fix(x, labs, heads):
    """**같은 꼴의 「같은 단」**(B222 ③ — 명령 `R<a> 같은 단 R<b>` · 답 규칙의 `same_as_row` · `same_as`) → 행 고침 하나(R<a>의 부모 =
    R<b>의 부모 · 목록째 — R<b>가 없으면 R<a> 앞의 같은 꼴 제목) · 두 줄의 꼴이 다르거나 R<b>가 제목이 아니면 None(규칙 그대로)."""
    a, b = x.get("row"), x.get("same_as_row")
    sig, have = {y["row"]: y.get("sig") for y in labs}, {h["row"]: h for h in heads}
    if not isinstance(a, int) or not sig.get(a):
        return None
    if not isinstance(b, int) and x.get("same_as") == sig[a]:
        b = next((y["row"] for y in reversed(labs[:[y["row"] for y in labs].index(a)]) if y["row"] in have and y.get("sig") == sig[a]), None)
    if not isinstance(b, int) or sig.get(b) != sig[a] or b not in have:
        return None
    return _e(a, "부모 바꿈" if a in have else "제목 더함", parent=have[b].get("parent"), why=f"R{a} 같은 단 R{b}", src="같은 단")


def same_rows(out, labs, heads):
    """답의 규칙 가운데 같은 꼴 「같은 단」을 행 고침으로 옮긴 답(힌트 처리의 규칙 번호 · 고침 번호를 따라 고친다)."""
    rules, eds, keep, at = list((out or {}).get("rules") or []), list((out or {}).get("edits") or []), [], {}
    for j, x in enumerate(rules, 1):
        e = same_fix(x, labs, heads) if isinstance(x.get("row"), int) else None
        if e:
            eds.append(e)
            at[j] = ("edit", len(eds))
        else:
            keep.append(x)
            at[j] = ("rule", len(keep))
    if len(keep) == len(rules):
        return out
    st = [{**s, "rules": [at[j][1] for j in s.get("rules") or [] if at.get(j, ("",))[0] == "rule"],
           "edits": list(s.get("edits") or []) + [at[j][1] for j in s.get("rules") or [] if at.get(j, ("",))[0] == "edit"]}
          for s in out.get("hint_status") or [] if isinstance(s, dict)]
    return {**out, "rules": keep, "edits": eds, "hint_status": st}


def answers_to_edits(doc_id, frame, heads, needs, answers):
    """판단 필요의 답 → 고침 목록 · `(고침, 답 빠진 행, 판단 필요가 아닌 줄의 답)` — 답은 **판단 필요 행마다 빠짐없이**가 원칙이다
    (빠진 행은 코드가 세운 자리 그대로 · 결함 로그) · 같은 꼴 묶음(`rows`)의 답은 그 줄 전부에(본문이면 줄마다 제목 뺌)."""
    have = {h["row"]: h for h in heads}
    want = {n["row"] for n in needs}
    rows = {n["row"]: n["rows"] for n in needs if n.get("rows")}
    got, edits, stray = set(), [], []
    for a in answers or []:
        r = a.get("row")
        if r not in want:
            stray.append(r)
            continue
        got.add(r)
        why = str(a.get("why") or "판단 필요의 답")
        if r in rows:                                       # 같은 꼴 묶음 — 답은 그 줄 전부에 (B139 ③)
            if not a.get("heading"):
                edits += [_e(x, "제목 뺌", why=why, src="답") for x in rows[r] if x in have]
            continue                                        # 제목이면 규칙(`group_rules`)이 그 꼴 줄 전부를 세웠다
        if a.get("heading"):
            if r not in have:
                edits.append(_e(r, "제목 더함", parent=a.get("parent"), role=a.get("role"), why=why, src="답"))
            elif have[r].get("parent") != a.get("parent"):
                edits.append(_e(r, "부모 바꿈", parent=a.get("parent"), why=why, src="답"))
            if a.get("role") in TARGET_ROLES and a.get("name"):
                edits.append(_e(r, "대상", name=a.get("name"), why=why, src="답"))
            elif a.get("role"):
                edits.append(_e(r, "역할", role=a.get("role"), why=why, src="답"))
        elif r in have:
            edits.append(_e(r, "제목 뺌", why=why, src="답"))
    missing = sorted(want - got)
    if missing:
        store.append_defect(f"{doc_id}: 시트 확인 — 판단 필요 답 빠짐 {len(missing)}(시트 '{frame}' {missing[:6]}) → 코드 자리 그대로")
    return edits, missing, stray


def row_rule(x, labs, ladder):
    """**행 번호 규칙**(B216 ③ — `row` · `parent_row` · 같은 단 `same_as_row`) → 서명 규칙 `(규칙, 버림 이유 또는 None)` — 코드가 그 행의
    서명으로 바꾼다(서명 답은 그대로) · 같은 단은 상대 꼴의 단(`same_as` — 부모 꼴 · 역할이 상대의 것 · 상대가 맨 위 단이면 그 단) ·
    역할을 말하지 않으면 그 꼴의 지금 역할."""
    if not isinstance(x.get("row"), int):
        return x, None
    sig = {y["row"]: y.get("sig") for y in labs}
    levels = (ladder or {}).get("levels") or []
    at = {s: i for i, lv in enumerate(levels) for s in lv.get("sigs") or []}
    s, p, same = sig.get(x["row"]), x.get("parent_row"), x.get("same_as_row")
    y = {"shape": s, "role": x.get("role"), "parent_shape": x.get("parent_shape"), "scope": x.get("scope") or SE_SCOPES[0],
         "said": x.get("said") or command_of(x)}
    if not s:
        return y, f"R{x['row']} 줄에 꼴 서명이 없다"
    if isinstance(same, int):
        if sig.get(same) not in at:
            return y, f"R{same}의 꼴이 사다리에 없다"
        i = at[sig[same]]
        y.update(same_as=sig[same], role=x.get("role") or levels[i].get("role"),
                 parent_shape=levels[i - 1]["sigs"][0] if i else None)
    elif isinstance(p, int):
        if not sig.get(p):
            return y, f"R{p} 줄에 꼴 서명이 없다"
        y["parent_shape"] = sig[p]
    if y["role"] is None and s in at:
        y["role"] = levels[at[s]].get("role")
    return y, None


def command_of(e):
    """고침 · 행 번호 규칙 하나를 **명령 꼴**로(B216 — 구조 확인에 치는 글 그대로 · 힌트 줄의 반영 · 직접 제안)."""
    r, w = e.get("row"), e.get("what")
    if isinstance(e.get("same_as_row"), int):
        return f"R{r} 같은 단 R{e['same_as_row']}"
    if isinstance(e.get("parent_row"), int):
        return f"R{r} 꼴 부모 R{e['parent_row']}"
    if not w:
        return (f"꼴 「{SG.show(e.get('shape'))}」" + (f" 부모 꼴 「{SG.show(e['parent_shape'])}」" if e.get("parent_shape") else "")
                + (f" {e['role']}" if e.get("role") else ""))
    return {"제목 더함": f"R{r} 제목", "제목 뺌": f"R{r} 제목 아님", "부모 바꿈": f"R{r} 부모 R{e.get('parent')}",
            "역할": f"R{r} 역할 {e.get('role')}", "대상": f"R{r} 대상" + (f" {e['name']}" if e.get("name") else ""),
            "붙임": f"R{r}~R{e.get('to_row')} 붙임", "머리": f"R{r} 머리", "무시": f"R{r}~R{e.get('to_row')} 무시",
            "나눔": f"R{r}~R{e.get('to_row')} 나눔"}.get(w, f"R{r} {w}")


def hint_gap(out, hints):
    """답의 `hint_status`에 빠진 힌트 번호(B216 ② — 힌트마다 한 번이 원칙 · 힌트가 없으면 빈 목록)."""
    got = {s.get("hint"): s for s in (out or {}).get("hint_status") or [] if isinstance(s, dict)} if isinstance(out, dict) else {}
    empty = lambda s: (not str(s.get("why") or "").strip() if s.get("kind") == "못 함"      # noqa: E731 — 이유 빈 못 함 · 낸 것 0 (B218 ③)
                       else not (s.get("edits") or s.get("rules") or s.get("upper")))
    return [i for i in range(1, len(hints or []) + 1) if i not in got or empty(got[i])]


def _direct(hint, kind):
    """「직접」 제안 — 힌트 글의 행 번호(`R<n>`)를 코드가 아는 만큼 명령 꼴로."""
    import re
    rs = [a or b for a, b in re.findall(r"[Rr]\s*(\d+)|(\d+)\s*행", hint)]
    if rs and re.search("머리|주제|대제목", hint):            # 사람 말(B218 ③) — 「3행이 주제 · 위는 양식」 → 머리 · 무시
        h = int(rs[0])
        return f"R{h} 머리" + (f" · R1~R{h - 1} 무시" if h > 1 and re.search("무시|양식|위", hint) else "")
    if len(rs) >= 2 and re.search("무시|양식", hint):
        return f"R{min(map(int, rs))}~R{max(map(int, rs))} 무시"
    if kind != "행" and len(rs) >= 2:
        return f"R{rs[0]} 같은 단 R{rs[1]} · R{rs[0]} 꼴 부모 R{rs[1]}"
    if rs:
        return f"R{rs[0]} 제목 · R{rs[0]} 제목 아님 · R{rs[0]} 부모 R<m>"
    return "R<n> 제목 · R<n> 부모 R<m> · R<n> 같은 단 R<m>"


def hint_lines(hints, out, conv, took, bad, mine, rbad, same=False):
    """**힌트마다 처리 줄**(B216 ② — 코드가 적용 결과로 쓴다) → `hint_status`(답 꼴의 힌트 처리 칸 · 줄 `line`) — 반영(그 고침 · 규칙의
    명령 꼴) · 버림(검사 이유 → 직접 명령) · 못 함(LLM 이유 → 직접) · 답 없음 · 적용한 나무가 앞과 같으면(`same`) 반영 대신 바뀐 것 없음
    (→ 직접 · B222 ③). `conv`는 답의 규칙마다 `(서명 규칙, 버림 이유)`."""
    eds, by = list((out or {}).get("edits") or []), {s.get("hint"): s for s in (out or {}).get("hint_status") or [] if isinstance(s, dict)}
    plain = lambda x: {k: v for k, v in x.items() if k != "버림"}
    res = []
    for i, h in enumerate(hints or [], 1):
        s = by.get(i) or {"hint": i, "kind": "답 없음", "edits": [], "rules": [], "why": None}
        head = f"힌트 {i} 「{h if len(h) <= 30 else h[:30] + '…'}」 — "
        es = [eds[j - 1] for j in s.get("edits") or [] if isinstance(j, int) and 0 < j <= len(eds)]
        rs = [(j, conv[j - 1]) for j in s.get("rules") or [] if isinstance(j, int) and 0 < j <= len(conv)]
        ok = [command_of(e) for e in es if e in took] + [command_of(out["rules"][j - 1]) for j, (y, _w) in rs if y in mine] \
            + [command_of(e) for e in took if e.get("src") in (s.get("upper") or [])]
        no = [x["버림"] for x in bad if plain(x) in es] + [w or next((x["버림"] for x in rbad if plain(x) == y), "검사")
                                                       for _j, (y, w) in rs if y not in mine]
        no += [x["버림"] for x in bad if x.get("src") in (s.get("upper") or [])]
        if s["kind"] == "답 없음":
            line = head + f"답 없음 → 직접: {_direct(h, '규칙')}"
        elif s["kind"] == "못 함":
            line = head + f"못 함: {s.get('why') or '이유 없음'} → 직접: {_direct(h, '규칙')}"
        elif same and not no:                              # 낸 것(고침 · 채운 칸)이 있으면 지금 나무와 같다 (B222 ③)
            said = ok or any((out or {}).get(k) for k in s.get("upper") or [])
            line = head + f"바뀐 것 없음 — {'낸 고침이 지금 나무와 같다' if said else '낸 고침 · 규칙 없음'} → 직접: {_direct(h, s['kind'])}"
        elif ok:
            line = head + "반영: " + " · ".join(ok) + (f" (버림 {len(no)} — {no[0]})" if no else "")
        else:
            gone = [plain(x) for x in bad if plain(x) in es]
            line = head + (f"버림: {no[0] if no else '낸 고침 · 규칙 없음'} → 직접: "
                           + (command_of(gone[0]) if gone else _direct(h, s["kind"])))
        res.append({**s, "line": line})
    return res


def rule_counts(labs, heads, rules):
    """사다리 고침마다 「적용 n줄 / 그 서명 전체 m줄」 — 꼴 전부는 그 서명 줄 가운데 그 역할의 제목으로 선 수 · 첫 서수 목록은 그 규칙이
    건 줄 수(B137 ⑤)."""
    role = {h["row"]: h.get("role") for h in heads}
    out = []
    for x in rules or []:
        rows = [y["row"] for y in labs if y.get("sig") == x.get("shape") and y["row"] != FRAME_ROW]
        if scope_of(x) == SE_SCOPES[1]:
            got = sum(1 for h in heads if h.get("rule") == [x.get("shape"), x.get("parent_shape")])
        else:
            got = sum(1 for r in rows if r in role and (x.get("role") is None or role[r] == x.get("role")))
        out.append({**x, "적용": got, "전체": len(rows)})
    return out


# ---------------------------------------------------------------- 사용량 갈래 (B137 ⑦ — 지점 ⑪ 안의 사다리 · 시트 확인)
def spent(before):
    """`gateway.usage_total()` 스냅샷 이후의 사용량 — `{calls, prompt, completion, total}`(그 단계에서 정해진 몫 · 화면 한 줄의 재료)."""
    now = gateway.usage_total()
    d = {k: int(now.get(k, 0) or 0) - int((before or {}).get(k, 0) or 0)
         for k in ("calls", "prompt_tokens", "completion_tokens", "total_tokens")}
    return {"calls": d["calls"], "prompt": d["prompt_tokens"], "completion": d["completion_tokens"], "total": d["total_tokens"]}


def changed(draft, heads):
    """초안과 다른 줄 수(B137 ⑦ — LLM이 실제로 바꾼 정도) — 제목이 되거나 빠지거나 부모 · 역할이 바뀐 줄 · 시트(0행)는 세지 않는다."""
    a = {h["row"]: (h.get("parent"), h.get("role")) for h in draft or [] if h["row"] != FRAME_ROW}
    b = {h["row"]: (h.get("parent"), h.get("role")) for h in heads or [] if h["row"] != FRAME_ROW}
    return sorted(r for r in set(a) | set(b) if a.get(r) != b.get(r))


def name_of(text):
    return SG.strip_head(text)
