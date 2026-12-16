# -*- coding: utf-8 -*-
"""칸 2.4 — **쪽 해석 훅**(B233 — 「PPT · PDF 해석 먼저 길」 R1 · 시험 운행 · `ingest-file … --split-only --interpret` 전용) — PPT 슬라이드 ·
PDF 쪽마다 캡처(주 입력) · 상자 목록(판독 입력과 같은 고르기 + 화살촉 · 회전 칸) · 덱 칸(공정 표기 칸 0) · 바로 앞에 읽는 쪽의 원문 ·
다음 쪽 제목을 주입된 해석(`ASK` — 코어 지점 ④ 태그 `interpret`)에 보내고, 보존 · 사람의 고침과 합쳐 **봉투의 해석 블록**으로
돌려준다(1차 동시 · 이어진 쪽 사슬마다 2차 한 번 — B257 ④). 다 읽은 뒤 파일 전체 요약 한 번. 파서는 LLM을 부르지 않는다(판독 훅과 같은 결 — 판독의 `boxes` · `_rows` · `_slot` ·
`reading_pick.pick`을 그대로 쓴다).

    hook(ask, doc_id, path, raw, …)  쪽마다 1회(부분 보기는 해석 함수 안에서 한 번 더) · 쪽 열쇠(재료 — 앞 쪽 원문 포함 · 판 · 힌트 ·
                                     자세히)가 같으면 LLM 0 · 덱이 개체 없음으로 정한 장 · 빈 쪽 · `@판독 지움` 쪽은 건너뜀

**판독 블록(`reading`) · 판독 보존분 · `@판독` 기록은 읽기만 한다**(지움만 존중) — 추출 · 그래프 · 연결은 해석을 쓰지 않는다(R2 · R3).
사람의 고침은 `@해석` 프레임(`<쪽> 다시 <말>` · `<쪽> 자세히 <상자 id>` — 등록 단 고침 기록 · 덱 고침과 같은 파일).
"""
from __future__ import annotations

import hashlib
import json

from parser import reading as RD

FRAME = "@해석"
AGAIN, DETAIL = RD.AGAIN, RD.DETAIL
#: 진입점이 꽂는 해석 함수(`cli/ingest.py --interpret` — 없으면 None · 파서는 core를 모른다 · 꽂히면 판독 대신 해석)
ASK = None
#: 해석 입력에만 더 싣는 표시 칸(B233 ② — 판독 입력은 그대로) · 다음 쪽 제목이 없을 때 쪽 글 첫 줄 앞 글자 수
EXTRA, NEXT_CHARS = ("arrow", "rot"), 60


def _slot(d, overview):
    """덱 칸 — 판독과 같은 칸에서 **공정 표기(`processes`) 칸만 뺀다**(D3 — 해석이 쪽 글과 맥락에서 스스로 적는다)."""
    s = RD._slot(d, overview)
    return s and {k: v for k, v in s.items() if k != "processes"}


def _h(v):
    return hashlib.sha256(json.dumps(v, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def _next_title(nxt):
    """다음 쪽 제목 — 덱 칸 제목 · 없으면(또는 PDF) 그 쪽 글 첫 줄 앞 `NEXT_CHARS`자 · 마지막 쪽은 None."""
    if nxt is None:
        return None
    t = (nxt["slot"] or {}).get("title")
    first = next((ln.strip() for ln in (nxt["text"] or "").splitlines() if ln.strip()), "")
    return t or first[:NEXT_CHARS] or None


def _rows(raw, bx, dec, overview, rfixes, live, caps, sel):
    """쪽마다 판독 훅의 행(건너뜀 · `@판독 지움` 존중) — 덱 칸은 공정 표기 0 · 상자는 해석 갈래의 고르기(원본 표지 칸은 뺀다)."""
    rows = RD._rows(raw, bx, dec, overview, rfixes, live, caps)
    for r in rows:
        r["slot"] = _slot((dec.get(r["pg"]["slide"]) or dec.get(str(r["pg"]["slide"]))) if r["pg"]["slide"] is not None and dec else None,
                          overview)
        r["boxes"] = [{k: v for k, v in b.items() if k != "image"} for b in sel[r["pg"]["page"]]["boxes"]]
    for i, r in enumerate(rows):
        r["next"] = _next_title(rows[i + 1] if i + 1 < len(rows) else None)
        r["prev_text"] = next((x["text"] or None for x in reversed(rows[:i]) if not x["skip"]), None)   # 바로 앞에 읽는 쪽의 원문(B257 ④)
    return rows


def _material(r):
    pg = r["pg"]
    return {"page": pg["page"], "slide": pg["slide"], "boxes": r["boxes"], "deck": r["slot"], "next_title": r["next"],
            "previous": r["prev_text"]}


def _counts(out):
    """부분 보기 셈 — 쪽 · 부분 · 원본 · 렌더 · 캡처 자름(블록 전체 — 재사용 쪽 포함)."""
    used = [c for e in out for c in e.get("closer") or []]
    return {"부분 보기 쪽": sum(1 for e in out if e.get("closer")), "부분": len(used),
            **{k: sum(1 for c in used if c.get("how") == k) for k in ("원본", "렌더", "캡처 자름")}}


def hook(ask, doc_id, path, raw, deck_tally=None, *, kept=None, kept_file=None, made=None, made_file=None, tally=None, fixes=None,
         rfixes=None, capture=False):
    """쪽 해석 — 봉투의 해석 블록(`interpret`) 또는 None(해석 함수 없음 · 쪽 없음). `ask(doc_id, 입력, capture=, hint=, detail=, text=,
    path=, images=)`가 검사가 끝난 답 · `ask.file(doc_id, 쪽들)`이 파일 요약 · `ask.key()`가 판 · `ask.pages`가 캡처 · `ask.notice`가 예고."""
    bx = RD.boxes(raw) if ask is not None else None
    if not bx or not bx["pages"]:
        return None
    from parser import reading_pick
    dec, overview = (deck_tally or {}).get("결정") or {}, (deck_tally or {}).get("개요")
    fixes = {int(k): v for k, v in (fixes or {}).items()}
    live = bool(getattr(ask, "live", False))
    caps, cap_why = ask.pages(doc_id, path, len(bx["pages"])) if capture and callable(getattr(ask, "pages", None)) else ({}, None)
    base = dict(ask.key()) if callable(getattr(ask, "key", None)) else {}
    kept, images = dict(kept or {}), raw.get("_images") or {}
    sel, _n = reading_pick.pick(raw, bx, {}, live, extra=EXTRA)     # 원본 고르기는 쓰지 않는다 — 첫 부름 원본 0(사람 `자세히`만)
    rows = _rows(raw, bx, dec, overview, {int(k): v for k, v in (rfixes or {}).items()}, live, caps, sel)

    def key0(r):
        fx = fixes.get(r["pg"]["page"]) or {}
        return _h([_material(r), RD._h(caps.get(r["pg"]["page"])), base, fx.get("hint") if fx.get("action") == AGAIN else None,
                   sorted(fx.get(DETAIL) or [])])
    n, todo, got = {"쪽": len(rows), "부름": 0, "재사용": 0, "건너뜀": 0, "지움": 0, "사슬": 0}, {}, {}
    for r in rows:                                          # 예고(LLM 0) — 재사용은 열쇠가 같을 때 · 사슬은 한 쪽이라도 부르는 사슬
        p, k = r["pg"]["page"], kept.get(str(r["pg"]["page"])) or {}
        if r["skip"]:
            n["지움" if r["skip"] == RD.SKIP_DELETED else "건너뜀"] += 1
            continue
        fx = fixes.get(p) or {}
        got[p] = {"r": r, "key": key0(r), "hint": fx.get("hint") if fx.get("action") == AGAIN else None, "detail": sorted(fx.get(DETAIL) or [])}
        got[p].update(ans=k["answer"] if k.get("answer") and k.get("key") == got[p]["key"] else None, calls=0)
        if got[p]["ans"] is None:
            todo[p] = got[p]
    n.update(부름=len(todo), 재사용=len(got) - len(todo), 사슬=sum(1 for c in RD.chains(rows) if set(c) & set(todo)))
    if callable(getattr(ask, "notice", None)):
        ask.notice(n)
    n.update({"부름": 0, "재사용": 0, "호출": 0, "버림": 0, "사슬": 0})

    def one(t):                                             # 1차 — 쪽마다 동시(B257 ④ — 앞 쪽은 원문)
        pg = t["r"]["pg"]
        return ask(doc_id, _material(t["r"]), capture=caps.get(pg["page"]), hint=t["hint"], detail=t["detail"], text=t["r"]["text"],
                   path=path, images={b["id"]: images[b["id"]] for b in t["r"]["boxes"] if b["id"] in images})
    for t, a in zip(todo.values(), RD.many(ask, one, todo.values())):
        t.update(ans=a, calls=(a or {}).get("calls", 0), fresh=True)
    jobs = [[{"page": p, "input": _material(got[p]["r"]), "capture": caps.get(p), "text": got[p]["r"]["text"], "first": got[p]["ans"]}
             for p in c if got[p]["ans"] and not got[p]["ans"].get("failed")]
            for c in RD.chains(rows) if set(c) & set(todo) and callable(getattr(ask, "chain", None))]
    for c, fin in zip([c for c in jobs if len(c) > 1], RD.many(ask, lambda c: ask.chain(doc_id, c), [c for c in jobs if len(c) > 1])):
        n["사슬"], n["호출"] = n["사슬"] + 1, n["호출"] + fin.get("calls", 0)          # 2차 — 사슬마다 1회 · 같은 기준으로 다시
        for it, a in zip(c, fin["pages"]):
            if a:
                got[it["page"]].update(ans={**a, "chain": [x["page"] for x in c]}, fresh=True)
    out = []
    for r in rows:
        pg = r["pg"]
        e = {"page": pg["page"], "slide": pg["slide"]}
        if r["skip"]:
            out.append({**e, "skipped": r["skip"], **({"deleted": True} if r["skip"] == RD.SKIP_DELETED else {})})
            continue
        t = got[pg["page"]]
        ans, reused, hint, detail = t["ans"], not t.get("fresh"), t["hint"], t["detail"]
        if ans is None:
            out.append({**e, "skipped": "해석 없음"})
            continue
        if not reused and made is not None and not ans.get("failed"):
            made[str(pg["page"])] = {"key": t["key"], "answer": ans}
        n["재사용" if reused else "부름"] += 1
        n["호출"] += t["calls"]
        n["버림"] += sum((ans.get("dropped") or {}).values())
        cref = ask.capture_ref(doc_id, pg["page"]) if caps.get(pg["page"]) and callable(getattr(ask, "capture_ref", None)) else None
        out.append({**e, "reused": reused, **{k2: v for k2, v in ans.items() if k2 not in ("calls", "prompt_text")},
                    **({"capture": cref} if cref else {}), **({"hint": hint} if hint else {}), **({"zoom": detail} if detail else {})})
    got = [{"page": x["page"], "head": x.get("head"), "summary": x.get("summary")} for x in out if "head" in x]
    fkey, kf = _h([got, base]), kept_file or {}
    file_ans, file_reused = (kf.get("answer"), True) if kf.get("key") == fkey and kf.get("answer") else (None, False)
    if file_ans is None and got and callable(getattr(ask, "file", None)):
        file_ans = ask.file(doc_id, got, sorted({o["name"] for x in out for o in x.get("objects") or []}))
        if made_file is not None and file_ans and not file_ans.get("failed"):
            made_file.update({"key": fkey, "answer": file_ans})
    n.update({"파일 요약": "재사용" if file_reused else ("부름" if file_ans else "없음"), **_counts(out)})
    if tally is not None:
        tally.update({"수": n, "표": out})
    return {"pages": out, "file": file_ans, "counts": n, "prompt_version": base.get("prompt_version"),
            "knowledge": base.get("knowledge"), "capture": {"있음": len(caps), **({"사유": cap_why} if cap_why else {})}}
