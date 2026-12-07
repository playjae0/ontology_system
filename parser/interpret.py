# -*- coding: utf-8 -*-
"""칸 2.4 — **쪽 해석 훅**(B233 — 「PPT · PDF 해석 먼저 길」 R1 · 시험 운행 · `ingest-file … --split-only --interpret` 전용) — PPT 슬라이드 ·
PDF 쪽마다 캡처(주 입력) · 상자 목록(판독 입력과 같은 고르기 + 화살촉 · 회전 칸) · 덱 칸(공정 표기 칸 0) · 바로 앞에 읽은 쪽의 머리와
요약 · 다음 쪽 제목을 주입된 해석(`ASK` — 코어 지점 ④ 태그 `interpret`)에 보내고, 보존 · 사람의 고침과 합쳐 **봉투의 해석 블록**으로
돌려준다. 다 읽은 뒤 파일 전체 요약 한 번. 파서는 LLM을 부르지 않는다(판독 훅과 같은 결 — 판독의 `boxes` · `_rows` · `_slot` ·
`reading_pick.pick`을 그대로 쓴다).

    hook(ask, doc_id, path, raw, …)  쪽마다 1회(부분 보기는 해석 함수 안에서 한 번 더) · 쪽 열쇠(재료 · 판 · 힌트 · 자세히)가 같고 앞 쪽에
                                     기댄 답이면 앞 쪽 요약도 같을 때 LLM 0 · 덱이 개체 없음으로 정한 장 · 빈 쪽 · `@판독 지움` 쪽은 건너뜀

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
#: 앞 쪽에 기댄 답(이 칸이면 앞 쪽 요약이 열쇠에 든다)
PREV = "앞 쪽"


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


def leaned(ans):
    """그 답이 앞 쪽에 기댔나 — 이어짐이 참이거나 물려받은 맥락에 「앞 쪽」."""
    head = (ans or {}).get("head") or {}
    return bool(head.get("continues")) or any(i.get("from") == PREV for i in head.get("inherited") or [])


def _rows(raw, bx, dec, overview, rfixes, live, caps, sel):
    """쪽마다 판독 훅의 행(건너뜀 · `@판독 지움` 존중) — 덱 칸은 공정 표기 0 · 상자는 해석 갈래의 고르기(원본 표지 칸은 뺀다)."""
    rows = RD._rows(raw, bx, dec, overview, rfixes, live, caps)
    for r in rows:
        r["slot"] = _slot((dec.get(r["pg"]["slide"]) or dec.get(str(r["pg"]["slide"]))) if r["pg"]["slide"] is not None and dec else None,
                          overview)
        r["boxes"] = [{k: v for k, v in b.items() if k != "image"} for b in sel[r["pg"]["page"]]["boxes"]]
    for i, r in enumerate(rows):
        r["next"] = _next_title(rows[i + 1] if i + 1 < len(rows) else None)
    return rows


def _material(r):
    pg = r["pg"]
    return {"page": pg["page"], "slide": pg["slide"], "boxes": r["boxes"], "deck": r["slot"], "next_title": r["next"]}


def _reuse(k, key0, prev):
    """보존분 — 열쇠(재료 · 판 · 힌트 · 자세히)가 같고, 앞 쪽에 기댄 답이면 앞 쪽 요약 해시도 같을 때만."""
    return bool(k.get("answer")) and k.get("key") == key0 and (not k.get("leaned") or k.get("prev") == _h(prev))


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
    n, prev = {"쪽": len(rows), "부름": 0, "재사용": 0, "건너뜀": 0, "지움": 0}, None
    for r in rows:                                          # 예고(LLM 0) — 앞 쪽은 보존분의 머리 · 요약으로 어림한다
        k = kept.get(str(r["pg"]["page"])) or {}
        if r["skip"]:
            n["지움" if r["skip"] == RD.SKIP_DELETED else "건너뜀"] += 1
            continue
        n["재사용" if _reuse(k, key0(r), prev) else "부름"] += 1
        prev = k.get("answer") and {"page": r["pg"]["page"], "head": k["answer"].get("head"), "summary": k["answer"].get("summary")}
    if callable(getattr(ask, "notice", None)):
        ask.notice(n)
    n.update({"부름": 0, "재사용": 0, "호출": 0, "버림": 0})
    out, prev = [], None
    for r in rows:
        pg = r["pg"]
        e = {"page": pg["page"], "slide": pg["slide"]}
        if r["skip"]:
            out.append({**e, "skipped": r["skip"], **({"deleted": True} if r["skip"] == RD.SKIP_DELETED else {})})
            continue
        fx, k = fixes.get(pg["page"]) or {}, kept.get(str(pg["page"])) or {}
        hint, detail = (fx.get("hint") if fx.get("action") == AGAIN else None), sorted(fx.get(DETAIL) or [])
        reused = _reuse(k, key0(r), prev)
        if reused:
            ans = k["answer"]
        else:
            ans = ask(doc_id, {**_material(r), "previous": prev}, capture=caps.get(pg["page"]), hint=hint, detail=detail, text=r["text"],
                      path=path, images={b["id"]: images[b["id"]] for b in r["boxes"] if b["id"] in images})
            if ans is None:
                out.append({**e, "skipped": "해석 없음"})
                continue
            if made is not None and not ans.get("failed"):
                made[str(pg["page"])] = {"key": key0(r), "leaned": leaned(ans), "prev": _h(prev), "answer": ans}
        n["재사용" if reused else "부름"] += 1
        n["호출"] += 0 if reused else ans.get("calls", 0)
        n["버림"] += sum((ans.get("dropped") or {}).values())
        prev = {"page": pg["page"], "head": ans.get("head"), "summary": ans.get("summary")}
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
