# -*- coding: utf-8 -*-
"""칸 2.4 · ⑪ — **산문 구조(엑셀 산문 · Word) — 시트마다 LLM 한 번**(B230 · B232 · B234 — B236부터 유일한 길 · 옛 문서 사다리 · 시트 확인 ·
후처리 · 비교 도구는 지웠다).

    material(name, labs, ref)    재료 — 줄 보기(초안 결론 0 · 글자 수 · 칸 수 · 서식 · 번호 없는 긴 줄 덩어리 접기) · 묶음 사실 · 반복 줄 사실 ·
                                 앞 판단(참고 — 규칙 아님 · 열쇠 밖)
    run_sheet(doc_id, …)         판단(형식 위반이 있을 때만 한 번 더 · 같은 열쇠면 재사용) → 검사(버리고 표시만)
    contract(res, labs)          계약 꼴(`headings` · 무시 붙임 · 역할 「설명」 → 「주제」 — 이 함수 하나)
    ingest(doc_id, …)            인입의 한 시트 — 그 시트 힌트 · 「경계 없음」 · 표시(형제 경계 갈림 · 경계 앞 글)
    prev_of · repeats · spread   앞 판단(사람 확정 > 이번 실행의 앞 시트 LLM — 옛 길 확정은 그 시트의 맨 앞) · 반복 줄 · 번지기 대상
    rows_of · reflect · split    계약 꼴의 줄마다 칸 · 힌트 반영 줄(✓ · ✗) · 시트 사이 처분 갈림(표시만)

쓰는 것은 재사용 기록 하나(`work/struct_maps/<doc_id>@structure.json`의 시트 `cache` — 기본 fresh가 남긴다 — 열쇠는 그 시트 재료 · 지시문 판 · 그 시트 힌트 · 앞 판단 0) ·
확정은 `core/build/structure.confirm`의 `@tree` 자리. mock — 힌트 `<doc_id>@sheet_tree.json`의 그 시트(답 하나 · 또는 `[첫 답, 다시 묻기 답]`) ·
`<시트>@힌트`는 힌트를 준 실행의 답 · 없으면 판정 없음(고정 규칙 그대로).
"""
from __future__ import annotations

import hashlib
import json
import re

from core.llm import gateway
from parser import ladder as PL
from parser import sig as SG
from parser.struct_rule import FRAME_ROW

PROMPT, TAG = "sheet_tree", "structure"
#: 역할 — 줄마다 하나(지금 길의 「주제」를 「설명」으로 — 한 낱말 한 뜻 · 그림자 안에서만)
ROLES = ("대상", "묶음", "설명")
#: 계약 꼴의 역할 낱말(지금 값 — 낱말 바꾸기 전체는 갈아타는 회차)
CONTRACT_ROLE = {"설명": "주제"}
#: 긴 줄(보기 글자 상한 초과)의 앞 글자 수 · 접는 덩어리의 최소 줄 수(번호 꼴 없는 긴 줄이 이만큼 이어지면 한 줄)
LONG_HEAD, FOLD_MIN = 20, 3
#: 줄 보기 글자 상한(사내 손잡이 `structure_view_chars` — 넘는 줄은 앞 `LONG_HEAD`자 + 「…총 n자」)
VIEW_CHARS = 60
#: 반복 줄 하나에 싣는 앞 시트 판단 수(⒜ — 참고 한 줄의 길이)
REF_MAX = 6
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


def _n(t):
    return " ".join(str(t or "").split())


def disp(res, labs):
    """결과의 줄마다 처분 낱말 `{행: 머리 | 무시 | 제목 | 경계 앞 | 본문}`(반복 줄 · 처분 갈림의 한 손)."""
    hs, ign = res["headings"], {r for a, b in res["ignore"] for r in range(a, b + 1)}
    first = min([r for r in [res["head"], *hs] if r is not None] or [None], key=lambda r: r if r is not None else 0)
    return {x["row"]: "머리" if x["row"] == res["head"] else "무시" if x["row"] in ign else "제목" if x["row"] in hs
            else "경계 앞" if first is not None and x["row"] < first else "본문" for x in body(labs)}


def ref_lines(prev, labs=()):
    """앞 판단(참고 — 규칙 아님) — `prev` = `[(시트, 이름표, 결과, 출처)]` · ⒜ 이 시트의 반복 줄을 앞 시트에서 어떻게 정했나(같은 글의 줄마다)
    ⒝ 시트마다 서명별 깊이 · 역할 분포 한 줄."""
    out, mine = [], {_n(x.get("text")): x for x in body(labs)}
    for t, x in mine.items():
        got = [f"'{n}'({by}) R{y['row']} {disp(r, l)[y['row']]}" for n, l, r, by in prev for y in body(l) if _n(y.get("text")) == t and t]
        if got:
            out.append(f"앞 판단(참고 — 규칙 아님) · R{x['row']} 「{_t(x)[:LONG_HEAD]}」 — " + " · ".join(got[:REF_MAX]))
    for name, labs_, res, by_ in prev:
        labs = labs_
        sig = {x["row"]: x.get("sig") for x in body(labs)}
        by = {}
        for r, h in res["headings"].items():
            e = by.setdefault(sig.get(r) or "-", {"d": {}, "r": {}})
            d = depth(res, r)
            e["d"][d] = e["d"].get(d, 0) + 1
            e["r"][h["role"]] = e["r"].get(h["role"], 0) + 1
        out += [f"앞 판단(참고 — 규칙 아님) · 시트 '{name}'({by_}) 「{SG.show(s) if s != '-' else '-'}」 깊이 "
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


def material(name, labs, ref=(), doc_id=None, old=()):
    """재료 — 줄 보기 · 사실(묶음 사실 + 반복 줄 사실) · 앞 판단(`old` 옛 길 확정 줄이 맨 앞 · 참고 — 열쇠 밖)."""
    v, folds = view(labs)
    m = {"sheet": name, "view": v, "facts": facts(labs) + repeat_facts(doc_id, name, labs)}   # 크기 칸 0 (B234 ②)
    return {**m, "ref": list(old) + ref_lines(ref, labs), "folds": folds, "hash": _h(m)}


def key(mat, hints):
    """재사용 열쇠 — 그 시트 재료 해시 · 지시문 판 · 그 시트 힌트(앞 판단 0 — 한 시트 힌트가 다른 시트를 다시 부르지 않는다 · B236 ②)."""
    return _h([mat["hash"], gateway.prompt_version(PROMPT), list(hints)])


def tokens(mat, hints):
    """예상 입력 토큰(바이트 ÷ 3 — 어림)."""
    return len(json.dumps({**mat, "hints": hints}, ensure_ascii=False).encode("utf-8")) // 3 + len(gateway.prompt(PROMPT).encode("utf-8")) // 3


def _mock(doc_id, sheet, k, hinted=False):
    from core.state import fixtures as _fx
    p = _fx.EXTRACT_HINTS / f"{doc_id}@sheet_tree.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    got = d.get(f"{sheet}@힌트") if hinted and f"{sheet}@힌트" in d else d.get(sheet)
    return (got[min(k, len(got) - 1)] if got else None) if isinstance(got, list) else got


def ask(doc_id, mat, hints, retry=None, k=0, before=None, shadow=True):
    """판단 한 번 — 실호출(태그 `structure` · 사용량은 비교면 `<doc_id>@그림자` · 인입이면 그 문서 — B234 ④) 또는 mock 힌트 · 판정 없음이면
    None · `before`는 그 시트의 앞 결과(힌트로 다시 물을 때 — B232)."""
    data = {"task": "sheet_tree", **{k_: mat[k_] for k_ in ("sheet", "view", "facts", "ref")}, "hints": list(hints),
            **({"retry": retry} if retry else {}), **({"before": before} if before else {})}
    before = dict(gateway.DOC)
    gateway.set_doc(f"{doc_id}@그림자" if shadow else doc_id, before.get("lens"))
    try:
        if gateway.use_mock():
            return _mock(doc_id, mat["sheet"], k, bool(hints))
        return gateway.chat([{"role": "system", "content": gateway.prompt(PROMPT)},
                             {"role": "user", "content": json.dumps(data, ensure_ascii=False)}],
                            json_schema=SCHEMA, point="structure")    # 호출 지점 이름은 글자로(칸 대장 L칸 대조 — TAG와 같다)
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


def result_of(r):
    """기록(json)의 결과 → 쓰는 꼴(행 열쇠는 정수 · 무시 구간은 쌍) — 재사용 · 확정 재생이 같은 함수."""
    return r and {**r, "headings": {int(a): h for a, h in r["headings"].items()}, "ignore": [tuple(x) for x in r["ignore"]]}


def run_sheet(doc_id, name, labs, hints=(), prev=(), cache=None, again=False, before=None, shadow=True, old=()):
    """시트 하나 — 재료 → 판단(형식 위반이 있으면 한 번 더) → 검사 · 표시 · 힌트 대조. `cache` = `{열쇠: 기록}`(같은 열쇠면 LLM 0 ·
    `again`이면 다시 부른다 · `again`이 None이면 재사용 여부만 — 부르지 않는다). 쓰기 0."""
    mat, hints = material(name, labs, prev, doc_id, old), list(hints)
    k = key(mat, hints)
    if not again and (cache or {}).get(k):                 # 같은 열쇠 — LLM 0(비교 json의 기록 · 행 열쇠는 정수로 되돌린다)
        return {**cache[k], "result": result_of(cache[k].get("result")), "calls": 0, "reused": 1, "key": k}
    if again is None:
        return None
    rec = {"material": mat["hash"], "key": k, "answers": [], "calls": 0, "reused": 0, "tokens": tokens(mat, hints),
           "prompt_version": gateway.prompt_version(PROMPT), "folds": mat["folds"], "ref": mat["ref"]}
    ans = ask(doc_id, mat, hints, before=before, shadow=shadow)
    if ans is None:
        return {**rec, "result": None, "dropped": [], "needs": [], "marks": [], "hints": []}
    rec["answers"].append(ans)
    res, bad = check(ans, labs)
    if bad:                                              # 다시 묻기는 형식 위반이 있을 때 한 번만
        again = ask(doc_id, mat, hints, retry=bad, k=1, before=before, shadow=shadow)
        if again is not None:
            rec["answers"].append(again)
            res, bad = check(again, labs)
    rec["calls"] = len(rec["answers"])
    return {**rec, "result": res, "dropped": bad, "needs": sorted({b["row"] for b in bad if b["row"] is not None}),
            "marks": marks(res, labs), "hints": hint_rows(hints, res, labs)}


# ---------------------------------------------------------------- 인입 (B232 · B234 · B236 — 산문 구조의 유일한 길)
#: 그 시트 힌트(이 프로세스 · 확정하면 확정 기록에) · 그 시트의 앞 결과(힌트로 다시 물을 때 `before`)
HINTS, LAST = {}, {}
#: 이 프로세스의 문서 시트 이름표 `{doc_id: {시트: 이름표}}`(반복 줄 사실 — 문서 전체 · 문서 차례) · 시트 판단 `{doc_id: {시트: (이름표, 결과,
#: 출처)}}`(앞 판단의 재료) · 번지기 `{(doc_id, 시트): [앞 판단 …]}`(사람이 고른 다시 보기 — 그 시트 한 번 · 다시 부른다)
FRAMES, SEEN, SPREAD = {}, {}, {}
NO_CUT = "경계 없음 — 판단 필요"
BY_HUMAN, BY_LLM, BY_OLD = "사람 확정", "LLM", "옛 길 확정"


def add_hint(doc_id, sheet, text, base=()):
    HINTS.setdefault((doc_id, sheet), list(base)).append(text)


def hints_of(doc_id, sheet):
    return list(HINTS.get((doc_id, sheet)) or [])


def set_doc(doc_id, frames):
    """문서의 시트 이름표를 싣는다(한 시트만 다시 세울 때도 — 합친다 · 문서 차례는 처음 그대로)."""
    FRAMES.setdefault(doc_id, {}).update(frames)


def repeats(doc_id):
    """같은 글(공백 정규화)이 둘 이상 시트에 있는 줄 `{글: {시트: [행 …]}}`(코드 · LLM 0)."""
    by = {}
    for f, labs in (FRAMES.get(doc_id) or {}).items():
        for x in body(labs):
            if _n(x.get("text")):
                by.setdefault(_n(x.get("text")), {}).setdefault(f, []).append(x["row"])
    return {t: fs for t, fs in by.items() if len(fs) > 1}


def repeat_facts(doc_id, name, labs):
    """반복 줄 사실 — `R1 「설비상세사양」 — 이 문서 9시트 중 9시트에 같은 글(같은 행)`."""
    rep, n, out = repeats(doc_id), len(FRAMES.get(doc_id) or {}), []
    for x in body(labs):
        fs = rep.get(_n(x.get("text"))) or {}
        if name in fs:
            rows = sorted({r for v in fs.values() for r in v})
            out.append(f"R{x['row']} 「{_t(x)[:LONG_HEAD]}」 — 이 문서 {n}시트 중 {len(fs)}시트에 같은 글("
                       + ("같은 행" if rows == [x["row"]] else "행 " + " · ".join(f"R{r}" for r in rows)) + ")")
    return out


def prev_of(doc_id, name):
    """앞 판단 — 문서 차례로 이 시트 앞의 판단(사람 확정 먼저 · 그다음 이번 실행의 LLM) + 번지기로 실린 판단(맨 앞) `[(시트, 이름표, 결과, 출처)]`."""
    order, seen = list(FRAMES.get(doc_id) or {}), SEEN.get(doc_id) or {}
    mine = order.index(name) if name in order else len(order)
    got = [(f, *seen[f]) for f in order[:mine] if f in seen]
    return list(SPREAD.pop((doc_id, name), [])) + sorted(got, key=lambda g: g[3] != BY_HUMAN)


def old_lines(old, labs):
    """옛 길 확정(그 시트 · 사람)을 앞 판단 한 줄로(참고 — 규칙 아님 · B236 ③) — 머리 · 무시 · 제목(부모 · 역할)."""
    if not old:
        return []
    hs = [h for h in old.get("headings") or [] if h.get("row") != FRAME_ROW]
    head = next((h["row"] for h in hs if h.get("sig") == PL.TITLE), None)
    ign = [f"R{j['from_row']}~R{j['to_row']}" for j in old.get("joins") or [] if j.get("what") == "무시"]
    rows = [f"R{h['row']}" + (f"(부모 R{h['parent']} · " if h.get("parent") not in (None, FRAME_ROW, head) else "(")
            + f"역할 {h.get('role') or '-'})" for h in hs if h["row"] != head]
    return [f"{BY_OLD}(사람 · 참고 — 규칙 아님) — 머리 {f'R{head}' if head else '없음'} · 무시 {' · '.join(ign) or '없음'} · 제목 "
            + (" ".join(rows) or "없음")]


def ingest(doc_id, name, labs, prev=(), probe=False, again=False, old=None):
    """인입의 한 시트 — 재사용 기록 → 판단 → 계약 꼴 + 새 길 칸(`tree` — `cut` 0이면 「경계 없음」 · 다시 묻지 않는다 · 청크 조립은
    `parser.struct_rule.frame_chunks`). 판정 없음이면 None · `probe`면 재사용 여부만(LLM 0) · `again`이면 다시 부른다(번지기) · `old`는
    그 시트의 옛 길 확정(앞 판단 맨 앞)."""
    from core import paths
    from core.state import store
    from parser import struct_map
    if probe and again:                                    # 번지기로 다시 부를 시트 — 예고에 재사용으로 세지 않는다
        return False
    p = struct_map.keep_dir() / f"{doc_id}@structure.json"     # 구조 보존 자리(주입 — 리허설은 임시 루트 · 기본 fresh가 남긴다)
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"doc_id": doc_id}
    sh = d.setdefault("sheets", {}).setdefault(name, {})
    hints = hints_of(doc_id, name)
    u0 = gateway.usage_total()
    rec = run_sheet(doc_id, name, labs, hints, prev, sh.get("cache") or {}, None if probe else again,
                    before=LAST.get((doc_id, name)) if hints else None, shadow=False, old=old_lines(old, labs))
    if probe:
        return bool(rec)
    res = rec.get("result")
    if res is None:
        return None
    if not rec["reused"]:
        sh["cache"] = {**(sh.get("cache") or {}), rec["key"]: {k: v for k, v in rec.items() if k not in ("calls", "reused")}}
        store.atomic_write_bytes(paths.ensure(p), (json.dumps(d, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    LAST[(doc_id, name)] = res
    SEEN.setdefault(doc_id, {})[name] = (labs, res, BY_LLM)
    hs, mk = res["headings"], list(rec["marks"])
    for p_ in {h["parent"] for h in hs.values()}:                  # 같은 부모 아래 형제 일부만 경계 — 표시만(조립은 그대로)
        kids = [r for r, h in hs.items() if h["parent"] == p_]
        if 0 < sum(hs[r]["cut"] for r in kids) < len(kids):
            mk.append({"rows": kids, "why": "형제 경계 갈림"})
    pre = [r for r, w in disp(res, labs).items() if w == "경계 앞"]
    mk += [{"rows": pre, "why": "경계 앞 글 — 판단 필요"}] if pre else []
    return {**contract(res, labs), "mode": "tree", "source": "hint" if gateway.use_mock() else "live", "calls": rec["calls"],
            "reused": rec["reused"], "prompt_version": rec["prompt_version"], "hints": hints,
            "tree": {"result": res, "calls": rec["calls"], "usage": spent(u0), "unsure": res["unsure"], "dropped": rec["dropped"],
                     "marks": mk, "no_cut": not any(h["cut"] for h in hs.values()), "ref": rec.get("ref") or []}}


def spent(before):
    """`gateway.usage_total()` 스냅샷 이후의 사용량 — `{calls, prompt, completion, total}`(그 단계에서 정해진 몫 · 화면 한 줄의 재료)."""
    now = gateway.usage_total()
    d = {k: int(now.get(k, 0) or 0) - int((before or {}).get(k, 0) or 0)
         for k in ("calls", "prompt_tokens", "completion_tokens", "total_tokens")}
    return {"calls": d["calls"], "prompt": d["prompt_tokens"], "completion": d["completion_tokens"], "total": d["total_tokens"]}


def rows_of(st, labs):
    """계약 꼴(`headings` · `joins`)의 줄마다 칸 `{행: 머리 | 무시 | (제목, 부모, 역할) | 본문}` — 바뀐 줄 · 이전 길 비교 · 반영 대조."""
    hs = [h for h in (st or {}).get("headings") or [] if h.get("row") != FRAME_ROW]
    head = next((h["row"] for h in hs if h.get("sig") == PL.TITLE), None)
    ign = {r for j in (st or {}).get("joins") or [] if j.get("what") == "무시" for r in range(j["from_row"], j["to_row"] + 1)}
    by = {h["row"]: ("제목", None if h.get("parent") in (head, FRAME_ROW) else h.get("parent"), h.get("role"), bool(h.get("cut")))
          for h in hs}
    return {x["row"]: "머리" if x["row"] == head else "무시" if x["row"] in ign else by.get(x["row"], "본문") for x in body(labs)}


def reflect(hints, st, labs):
    """그 시트 힌트의 반영 조각 — 힌트(`·` · `,`로 나눈 조각)마다 말한 행(`R3` · `3행` · `R1~R2` 구간)과 말(머리 · 무시 · 제목 · 아님 · 역할) → `R3 머리 ✓` ·
    `R3 머리 ✗(그대로 R1)` · 말이나 행이 없으면 「판정 불가」."""
    cells, out = rows_of(st, labs), []
    head = next((r for r, c in cells.items() if c == "머리"), None)
    for hint in (c.strip() for h in hints for c in re.split(r"[·,;\n]", h) if c.strip()):     # 말 하나에 조각 여럿 — 조각마다
        word = next((w for w in ("경계", "청크") + WORDS + ("무시",) if w in hint), None)     # 경계 · 청크 = 그 줄 앞 경계 (B234 ④)
        m = re.search(r"R\s*(\d+)\s*~\s*R?\s*(\d+)", hint)
        spans = [(int(m[1]), int(m[2]))] if m else [(r, r) for r in (int(a or b) for a, b in _ROW.findall(hint))]
        for a, b in spans or [(None, None)]:
            at = f"R{a}" + (f"~R{b}" if b != a else "") if a is not None else "행 없음"
            got = [cells.get(r) for r in range(a, b + 1)] if a is not None else []
            if word is None or not got or None in got:
                out.append(f"{at} 판정 불가")
                continue
            ok = all(isinstance(c, tuple) and c[3] if word in ("경계", "청크") else c == "머리" if word in ("머리", "주제")
                     else c == "무시" if word == "무시" else isinstance(c, tuple)
                     if word == "제목" else not isinstance(c, tuple) if word == "아님" else isinstance(c, tuple) and
                     CONTRACT_ROLE.get(word, word) == c[2] for c in got)
            now = (f"R{head}" if head else "없음") if word in ("머리", "주제") else (got[0] if isinstance(got[0], str) else
                                                                              f"제목 {got[0][2] or ''}".strip())
            out.append(f"{at} {word} " + ("✓" if ok else f"✗(그대로 {now})"))
    return out


def _cells(fr):
    """구조 셈 한 시트의 줄마다 처분 낱말(머리 · 무시 · 제목 · 경계 앞 · 본문) — 계약 꼴 + 표시 「경계 앞 글」."""
    labs = fr.get("labels") or []
    pre = {r for m in (fr.get("tree") or {}).get("marks") or [] if str(m.get("why") or "").startswith("경계 앞") for r in m.get("rows") or []}
    return {r: "경계 앞" if r in pre else "제목" if isinstance(c, tuple) else c for r, c in rows_of(fr, labs).items()}


def split_lines(frames):
    """**시트 사이 처분 갈림**(표시 — 고치지 않는다 · B236 ②) — 같은 반복 줄의 처분이 시트마다 다르면 한 줄
    `R1 「설비상세사양」 — 시트 사이 처분 갈림(무시 6 · 머리 2 · 경계 앞 1)` · `frames` = 구조 셈의 시트 칸."""
    by = {}
    for f, fr in frames.items():
        cells = _cells(fr)
        for x in body(fr.get("labels") or []):
            if _n(x.get("text")) and x["row"] in cells:
                by.setdefault(_n(x.get("text")), []).append((f, x["row"], cells[x["row"]]))
    out = []
    for t, xs in by.items():
        if len({f for f, _r, _w in xs}) > 1 and len({w for _f, _r, w in xs}) > 1:
            n = {}
            for _f, _r, w in xs:
                n[w] = n.get(w, 0) + 1
            out.append(f"R{xs[0][1]} 「{t[:LONG_HEAD]}」 — 시트 사이 처분 갈림(" + " · ".join(f"{w} {k}" for w, k in n.items()) + ")")
    return out


def spread_of(name, before, after, frames):
    """**번지기 대상**(B236 ②) — 힌트로 고친 결과가 반복 줄의 처분을 바꿨으면 그 글이 있는 다른 시트 `[시트 …]`(문서 차례 · 없으면 빈 목록)."""
    a, b = _cells({**before, "labels": after.get("labels")}), _cells(after)
    moved = {_n(x["text"]) for x in body(after.get("labels") or []) if a.get(x["row"]) != b.get(x["row"]) and _n(x.get("text"))}
    return [f for f, fr in frames.items() if f != name and moved & {_n(y.get("text")) for y in body(fr.get("labels") or [])}]
