# -*- coding: utf-8 -*-
"""칸 2.4 · ⑪ — **시트 목차 — 비교용 그림자(B230) — 지금 길에 쓰지 않는다** · 갈아타면 옛 길(`core/build/ladder.py` 시트 확인 · 문서
사다리 · `parser/struct_rule.py` 후처리 둘 · `prompts/2.4_ladder.md`)을 지우는 회차 · 접으면 이 셋(이 파일 · `prompts/2.4_sheet_tree.md` ·
`cli/structure_compare.py`)을 지우는 회차.

    material(labs, ref)          재료 — 줄 보기(초안 결론 0 · 글자 수 · 칸 수 · 서식 · 번호 없는 긴 줄 덩어리 접기) · 묶음 사실 · 확정 시트 참고
    run_sheet(doc_id, …)         판단(LLM 시트당 한 번 · 형식 위반이 있을 때만 한 번 더 · 같은 열쇠면 재사용) → 검사(버리고 표시만)
    hint_rows(hints, res, rows)  힌트가 말한 행마다 반영 · 안 반영 · 판정 불가
    contract(res, labs)          지금 계약 꼴(`headings` · 무시 붙임 · 역할 「설명」 → 「주제」 — 이 함수 하나)

쓰는 것 0(구조 보존분 · 확정 · 고침 기록 · 그래프) — 비교 명령(`cli/structure_compare.py`)이 결과를 `work/struct_compare/`에만 둔다.
mock — 힌트 `<doc_id>@sheet_tree.json`의 그 시트(답 하나 · 또는 `[첫 답, 다시 묻기 답]`) · `<시트>@힌트`는 힌트를 준 실행의 답 · 없으면 판정 없음.
"""
from __future__ import annotations

import hashlib
import json
import re

from core.llm import gateway
from parser import ladder as PL
from parser import sig as SG
from parser.struct_rule import CHUNK_OVER, FRAME_ROW

PROMPT, TAG = "sheet_tree", "structure"
#: 역할 — 줄마다 하나(지금 길의 「주제」를 「설명」으로 — 한 낱말 한 뜻 · 그림자 안에서만)
ROLES = ("대상", "묶음", "설명")
#: 계약 꼴의 역할 낱말(지금 값 — 낱말 바꾸기 전체는 갈아타는 회차)
CONTRACT_ROLE = {"설명": "주제"}
#: 긴 줄(보기 글자 상한 초과)의 앞 글자 수 · 접는 덩어리의 최소 줄 수(번호 꼴 없는 긴 줄이 이만큼 이어지면 한 줄)
LONG_HEAD, FOLD_MIN = 20, 3
#: 힌트의 말 → 그 행에 바라는 결과(대조만 · 「주제」는 머리 — 사람의 말)
WORDS = ("머리", "주제", "제목", "아님", "대상", "묶음", "설명")
_ROW = re.compile(r"R\s*(\d+)|(\d+)\s*행")
_NN = {"type": ["integer", "null"]}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["head", "ignore", "headings", "hint_status"], "properties": {
    "head": {"type": ["object", "null"], "additionalProperties": False, "required": ["row", "why"],
             "properties": {"row": {"type": "integer"}, "why": {"type": "string"}}},
    "ignore": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["from", "to", "why"],
                                          "properties": {"from": {"type": "integer"}, "to": {"type": "integer"}, "why": {"type": "string"}}}},
    "headings": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                            "required": ["row", "parent", "role", "name", "cut", "why"],
                                            "properties": {"row": {"type": "integer"}, "parent": _NN, "role": {"type": "string", "enum": list(ROLES)},
                                                           "name": {"type": ["string", "null"]}, "cut": {"type": "boolean"},
                                                           "why": {"type": "string"}}}},
    "hint_status": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["hint", "rows", "did", "why"],
                                               "properties": {"hint": {"type": "string"}, "rows": {"type": "array", "items": {"type": "integer"}},
                                                              "did": {"type": "string"}, "why": {"type": "string"}}}},
    "unsure": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["row", "why"],
                                          "properties": {"row": {"type": "integer"}, "why": {"type": "string"}}}}}}
SCHEMA["required"].append("unsure")


def _knob(name):
    from core.state import knobs
    return knobs.get(name)


def body(labs):
    return [x for x in labs if x["row"] != FRAME_ROW]


def _sig(x):
    return f"「{SG.show(x['sig'])}」" if x.get("sig") else "-"


def _t(x):
    return str(x.get("text") or "").strip()


def _long(x):
    return len(_t(x)) > _knob("structure_view_chars")


def line(x):
    """줄 하나 — `R<n> <서명> <서수> d<깊이> [빈 행 뒤] [서식 · 개요n] [칸 k] <글>` · 짧은 줄은 전부 · 긴 줄은 앞 20자 + 「…총 n자」."""
    from parser.adapters.basic_prose_xlsx import CELL_SEP
    t, mk = _t(x), [m for m in x.get("marks") or [] if m not in ("시트", "빈 줄")]
    k = sum(1 for c in t.split(CELL_SEP) if c.strip())
    return " ".join([f"R{x['row']}", _sig(x), str(x["ord"]) if x.get("ord") is not None else "-", f"d{x.get('depth') or 0}"]
                    + (["[빈 행 뒤]"] if x.get("gap") else []) + ([f"[{' '.join(map(str, mk))}]"] if mk else [])
                    + ([f"[칸 {k}]"] if k > 1 else []) + [f"{t[:LONG_HEAD]}…총 {len(t)}자" if _long(x) else t])


def view(labs):
    """줄 보기(초안 결론 표시 0) + 사실 기준 접기 — 번호 꼴 없는 긴 줄이 `FOLD_MIN`줄 이상 이어지면 한 줄 · `(줄 목록, 접은 덩어리 수)`."""
    rows, out, folds, i = body(labs), [], 0, 0
    while i < len(rows):
        j = i
        while j < len(rows) and not rows[j].get("sig") and _long(rows[j]):
            j += 1
        if j - i >= FOLD_MIN:
            out.append(f"R{rows[i]['row']}~R{rows[j - 1]['row']} 긴 줄 {j - i} (첫 줄 앞 {LONG_HEAD}자 {_t(rows[i])[:LONG_HEAD]} …)")
            folds, i = folds + 1, j
            continue
        out.append(line(rows[i]))
        i += 1
    return out, folds


def runs(labs):
    """같은 서명이 서수로 이어지는 구간 `[(서명, [행…], 첫 서수, 끝 서수)]`(둘 이상만)."""
    open_, out = {}, []
    for x in body(labs):
        s, v = x.get("sig"), x.get("ord")
        if not s or v is None:
            continue
        r = open_.get(s)
        if r and v == r[3] + 1:
            r[1].append(x["row"])
            r[3] = v
        else:
            open_[s] = r = [s, [x["row"]], v, v]
            out.append(r)
    return [tuple(r) for r in out if len(r[1]) > 1]


def facts(labs):
    """묶음 사실(코드가 세면 정확한 것) — 이어짐 구간 · 다시 시작한 자리 · 시트 이름과 같은 글의 줄. 판정 0."""
    out = [f"R{rs[0]}~R{rs[-1]} 「{SG.show(s)}」 {a}~{b} 이어짐" for s, rs, a, b in runs(labs)]
    prev = None
    for x in body(labs):
        if x.get("sig") and x.get("ord") == 1 and prev is not None and prev.get("sig") != x["sig"]:
            out.append(f"R{x['row']} 「{SG.show(x['sig'])}」 첫 서수 — 바로 위 R{prev['row']} {_sig(prev)} 아래에서 다시 시작")
        if x.get("sig"):
            prev = x
    frame = next((x["text"] for x in labs if x["row"] == FRAME_ROW), None)
    out += [f"R{x['row']} 글이 시트 이름과 같다" for x in body(labs) if frame and PL.same_name(x["text"], [frame])]
    return out


def ref_lines(prev):
    """앞 시트 참고 — `prev` = `[(시트, 이름표, 결과)]`(사람이 확정한 시트만 — 부르는 쪽) · 서명마다 정한 깊이 · 역할 분포 한 줄(참고 — 규칙 아님)."""
    out = []
    for name, labs, res in prev:
        sig = {x["row"]: x.get("sig") for x in body(labs)}
        by = {}
        for r, h in res["headings"].items():
            e = by.setdefault(sig.get(r) or "-", {"d": {}, "r": {}})
            d = depth(res, r)
            e["d"][d] = e["d"].get(d, 0) + 1
            e["r"][h["role"]] = e["r"].get(h["role"], 0) + 1
        out += [f"참고 — 규칙 아님 · 확정 시트 '{name}' 「{SG.show(s) if s != '-' else '-'}」 깊이 "
                + " · ".join(f"{d}:{n}" for d, n in sorted(e["d"].items())) + " · 역할 "
                + " · ".join(f"{k} {n}" for k, n in e["r"].items()) for s, e in by.items()]
    return out


def depth(res, r):
    d, seen = 1, set()
    while res["headings"].get(r, {}).get("parent") is not None and r not in seen:
        seen.add(r)
        r, d = res["headings"][r]["parent"], d + 1
    return d


def _h(v):
    return hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def material(name, labs, ref=()):
    from parser.struct_map import CHUNK_MAX_CHARS
    v, folds = view(labs)
    m = {"sheet": name, "view": v, "facts": facts(labs), "chunk": {"권장": CHUNK_MAX_CHARS, "상한": CHUNK_MAX_CHARS * CHUNK_OVER}}
    return {**m, "ref": ref_lines(ref), "folds": folds, "hash": _h(m)}


def key(mat, hints):
    """재사용 열쇠 — 재료 해시 · 지시문 판 · 그 시트 힌트 · 참고 요약 해시."""
    return _h([mat["hash"], gateway.prompt_version(PROMPT), list(hints), _h(mat["ref"])])


def tokens(mat, hints):
    """예상 입력 토큰(바이트 ÷ 3 — 어림)."""
    return len(json.dumps({**mat, "hints": hints}, ensure_ascii=False).encode("utf-8")) // 3 + len(gateway.prompt(PROMPT).encode("utf-8")) // 3


def _mock(doc_id, sheet, k, hinted=False):
    from core.state import fixtures as _fx
    p = _fx.EXTRACT_HINTS / f"{doc_id}@sheet_tree.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    got = d.get(f"{sheet}@힌트") if hinted and f"{sheet}@힌트" in d else d.get(sheet)
    return (got[min(k, len(got) - 1)] if got else None) if isinstance(got, list) else got


def ask(doc_id, mat, hints, retry=None, k=0):
    """판단 한 번 — 실호출(태그 `structure` · 사용량은 `<doc_id>@그림자`) 또는 mock 힌트 · 판정 없음이면 None."""
    data = {"task": "sheet_tree", **{k_: mat[k_] for k_ in ("sheet", "view", "facts", "ref", "chunk")}, "hints": list(hints),
            **({"retry": retry} if retry else {})}
    before = dict(gateway.DOC)
    gateway.set_doc(f"{doc_id}@그림자", before.get("lens"))
    try:
        return gateway.ask(TAG, PROMPT, data, SCHEMA, mock=lambda: _mock(doc_id, mat["sheet"], k, bool(hints)))
    finally:
        gateway.set_doc(before.get("doc_id"), before.get("lens"))


def check(ans, labs):
    """형식 검사 — `(결과 {head, ignore, headings}, 버림 [{row, why}])` · 어긋난 항목만 버린다(그 줄은 판단 필요 · 코드 자리로 되돌리지 않는다)."""
    from core.state.ids import fold_latin
    rows = {x["row"]: x for x in body(labs)}
    order = {r: i for i, r in enumerate(rows)}
    bad, res = [], {"head": None, "ignore": [], "headings": {},
                    "unsure": [u for u in (ans or {}).get("unsure") or [] if isinstance(u, dict) and u.get("row") in rows]}
    h = (ans or {}).get("head")
    if isinstance(h, dict) and h.get("row") in rows:
        res["head"] = h["row"]
    elif h is not None:
        bad.append({"row": (h or {}).get("row") if isinstance(h, dict) else None, "why": "머리가 시트 밖"})
    for s in (ans or {}).get("ignore") or []:
        if isinstance(s, dict) and s.get("from") in rows and s.get("to") in rows and order[s["from"]] <= order[s["to"]]:
            res["ignore"].append((s["from"], s["to"]))
        else:
            bad.append({"row": (s or {}).get("from") if isinstance(s, dict) else None, "why": "무시 구간이 시트 밖"})
    items = [x for x in (ans or {}).get("headings") or [] if isinstance(x, dict)]
    for x in sorted(items, key=lambda x: order.get(x.get("row"), 10 ** 9)):
        r, p = x.get("row"), x.get("parent")
        why = ("줄이 시트 밖" if r not in rows else "머리 줄" if r == res["head"] else "같은 줄 둘" if r in res["headings"]
               else "부모가 앞의 제목이 아님" if p is not None and (p not in res["headings"] or order[p] >= order[r])
               else "역할이 셋 밖" if x.get("role") not in ROLES
               else "대상 이름이 그 줄 글자 밖" if x["role"] == "대상" and not (x.get("name") and fold_latin(str(x["name"]).strip())
                                                                       in fold_latin(str(rows[r]["text"])))
               else None)
        if why:
            bad.append({"row": r, "why": why})
            continue
        res["headings"][r] = {"parent": p, "role": x["role"], "name": x.get("name"), "cut": bool(x.get("cut")), "why": x.get("why")}
    return res, bad


def marks(res, labs):
    """일관성 표시(고치지 않음) — 서수로 이어지는데 부모가 다름 · 같은 서명인데 역할이 다름."""
    out, hs = [], res["headings"]
    for s, rs, _a, _b in runs(labs):
        ps = {hs[r]["parent"] for r in rs if r in hs}
        if len(ps) > 1:
            out.append({"rows": rs, "why": f"「{SG.show(s)}」 이어지는데 부모 갈림"})
    sig = {x["row"]: x.get("sig") for x in body(labs)}
    by = {}
    for r, h in hs.items():
        if sig.get(r):
            by.setdefault(sig[r], {}).setdefault(h["role"], []).append(r)
    out += [{"rows": sorted(r for v in roles.values() for r in v), "why": f"「{SG.show(s)}」 역할 갈림 "
             + " · ".join(f"{k} {len(v)}" for k, v in roles.items())} for s, roles in by.items() if len(roles) > 1]
    return out


def hint_rows(hints, res, labs):
    """힌트 반영 대조 — 힌트가 말한 행마다 `{hint, row, word, verdict}`(반영 · 안 반영 · 판정 불가)."""
    rows, hs, out = {x["row"] for x in body(labs)}, res["headings"], []
    for hint in hints:
        word = next((w for w in WORDS if w in hint), None)
        for m in _ROW.finditer(hint):
            r = int(m.group(1) or m.group(2))
            ok = (None if word is None or r not in rows else res["head"] == r if word in ("머리", "주제") else r in hs if word == "제목"
                  else (r not in hs and res["head"] != r) if word == "아님" else hs.get(r, {}).get("role") == word)
            out.append({"hint": hint, "row": r, "word": word, "verdict": "판정 불가" if ok is None else "반영" if ok else "안 반영"})
    return out


def contract(res, labs):
    """새 결과 → **지금 계약 꼴** `{headings: [{row, parent, role, name, cut, sig}], joins}` — 머리는 `sig` `@제목` · 머리 바로 아래는 부모
    = 머리 · 무시는 `{from_row, to_row, what: "무시"}` · 역할 「설명」 → 「주제」(`CONTRACT_ROLE` — 이 함수 하나)."""
    if res is None:
        return None
    sig, order = {x["row"]: x.get("sig") for x in body(labs)}, {x["row"]: i for i, x in enumerate(body(labs))}
    hs = [{"row": res["head"], "parent": None, "role": None, "name": None, "cut": False, "sig": PL.TITLE}] if res["head"] is not None else []
    hs += [{"row": r, "parent": h["parent"] if h["parent"] is not None else res["head"], "role": CONTRACT_ROLE.get(h["role"], h["role"]),
            "name": h.get("name"), "cut": h.get("cut"), "sig": sig.get(r)} for r, h in res["headings"].items()]
    return {"headings": sorted(hs, key=lambda h: order.get(h["row"], 0)),
            "joins": [{"from_row": a, "to_row": b, "what": "무시"} for a, b in res["ignore"]]}


def run_sheet(doc_id, name, labs, hints=(), prev=(), cache=None, again=False):
    """시트 하나 — 재료 → 판단(형식 위반이 있으면 한 번 더) → 검사 · 표시 · 힌트 대조. `cache` = `{열쇠: 기록}`(같은 열쇠면 LLM 0 ·
    `again`이면 다시 부른다). 쓰기 0."""
    mat, hints = material(name, labs, prev), list(hints)
    k = key(mat, hints)
    if not again and (cache or {}).get(k):                 # 같은 열쇠 — LLM 0(비교 json의 기록 · 행 열쇠는 정수로 되돌린다)
        hit, r = cache[k], cache[k].get("result")
        r = r and {**r, "headings": {int(a): h for a, h in r["headings"].items()}, "ignore": [tuple(x) for x in r["ignore"]]}
        return {**hit, "result": r, "calls": 0, "reused": 1, "key": k}
    rec = {"material": mat["hash"], "key": k, "answers": [], "calls": 0, "reused": 0, "tokens": tokens(mat, hints),
           "prompt_version": gateway.prompt_version(PROMPT), "folds": mat["folds"], "ref": len(mat["ref"])}
    ans = ask(doc_id, mat, hints)
    if ans is None:
        return {**rec, "result": None, "dropped": [], "needs": [], "marks": [], "hints": []}
    rec["answers"].append(ans)
    res, bad = check(ans, labs)
    if bad:                                              # 다시 묻기는 형식 위반이 있을 때 한 번만
        again = ask(doc_id, mat, hints, retry=bad, k=1)
        if again is not None:
            rec["answers"].append(again)
            res, bad = check(again, labs)
    rec["calls"] = len(rec["answers"])
    return {**rec, "result": res, "dropped": bad, "needs": sorted({b["row"] for b in bad if b["row"] is not None}),
            "marks": marks(res, labs), "hints": hint_rows(hints, res, labs)}
