# -*- coding: utf-8 -*-
"""칸 2.4 · ④ — **쪽 해석**(B233 — 「PPT · PDF 해석 먼저 길」 R1 · 지점 ④ 그림 · 쪽 판독 안의 호출 · 태그 `interpret` · 지시문
`2.4_interpret.md`) — 쪽 하나를 사람이 읽고 풀어 쓰듯 **쪽 해석 블록**(머리 · 상세 해석 · 그림 · 대상 · 관계 · 수치 · 자리만 · 요약 ·
자세히 볼 곳)으로 낸다. 해석은 도메인을 모른다(층 · 골격 · 카테고리 · 관계 이름 목록 0).

    부르기      캡처로 전체 → 첫 답의 `closer`가 비지 않으면 같은 쪽 한 번 더(초안 + 부분 그림 — 쪽마다 최대 한 번 · 둘째 답의 closer는 버림)
    부분 그림   그림 상자 하나 · 모델 형식이면 원본 · 그 밖은 영역을 다시 렌더(`parser.render.render_area`) · 못 하면 캡처를 자름
    검사        근거 상자 실재 · 닫힌 목록(보임/추론 · 물려받은 출처 · 소속 단서 · 수치 성격) · 원문 표기 · 인용 대조 — 어긋난 칸만 버린다
    파일 요약   다 읽은 뒤 한 번(쪽마다 머리 + 요약 — 글만)

mock은 힌트 `<doc_id>@interpret.json`(`{"pages": {"<쪽>": 답 | {"first", "final", "again"}}, "file": 답}`)만 — 없으면 해석 없음.
읽기 지식(`registry/reading_knowledge.md`)은 판독과 같이 지시문 끝에 붙고 해시가 열쇠에 든다.
"""
from __future__ import annotations

import json

from core.build.reading import chain_ask, chain_schema
from core.llm import fanout, gateway
from core.state import fixtures as _fx
from core.state import log, store
from core.state.ids import norm

_LOG = log.get(__name__)

PROMPT = TAG = "interpret"
FRAME = "@해석"
BASIS = ("보임", "추론")
FROM = ("앞 쪽", "덱 제목", "구획", "덱 개요")
CLUE = ("쪽 글", "앞 쪽", "덱 제목", "구획")
NATURE = ("기준값", "결론", "조건", "측정", "현황")
NOT_NODE = ("측정", "현황")
#: 부분 보기 한 쪽의 상한 · 모델이 받는 원본 형식
CLOSER_MAX, SEND = 4, ("image/png", "image/jpeg")
ORIGINAL, RENDER, CROP = "원본", "렌더", "캡처 자름"
QUOTE_OFF, NOT_NODE_MARK = "인용 불일치", "노드 아님"

_S, _SN, _B = {"type": "string"}, {"type": ["string", "null"]}, {"type": "boolean"}
_IDS = {"type": "array", "items": _S}


def _o(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _a(item):
    return {"type": "array", "items": item}


_LINE = _o(text=_S, boxes=_IDS, basis=_S)
SCHEMA = _o(
    head=_o(title=_SN, role=_S, continues=_B, inherited=_a(_o(what=_S, **{"from": _S}))),
    detail=_a(_LINE),
    figures=_a(_o(boxes=_IDS, what=_S, seen=_a(_o(text=_S, basis=_S)), unreadable=_SN)),
    objects=_a(_o(name=_S, surface=_S, what=_SN, split_from=_SN, belongs=_a(_o(to=_S, clue=_S)), aliases=_IDS, boxes=_IDS)),
    relations=_a(_LINE),
    numbers=_a(_o(item=_S, value=_S, unit=_SN, target=_SN, quote=_SN, nature=_S, boxes=_IDS)),
    refs=_a(_o(boxes=_IDS, what=_S)),
    summary=_a(_o(text=_S, boxes=_IDS)),
    closer=_a(_o(boxes=_IDS, area={"type": ["array", "null"], "items": {"type": "number"}}, why=_S)))
FILE_SCHEMA = _o(text=_S, flow=_a(_o(pages={"type": "array", "items": {"type": "integer"}}, what=_S)), objects=_IDS)
CHAIN_SCHEMA = chain_schema(SCHEMA)


def key():
    """보존분 재사용의 판 — 해석 지시문 판 · 읽기 지식 해시(판독과 같은 읽기 지식)."""
    from core.build.extract import prompt_version
    from core.build.reading import knowledge
    return {"prompt_version": prompt_version(PROMPT), "knowledge": knowledge()[1]}


# ---------------------------------------------------------------- 검사 (결정적 — 덮지 않는다)
def _closer(doc_id, inp, items, bad):
    ids, out = {b["id"] for b in inp.get("boxes") or []}, []
    for c in items or []:
        bs, area = list((c or {}).get("boxes") or []), (c or {}).get("area")
        ok_area = isinstance(area, list) and len(area) == 4 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in area) \
            and area[0] < area[2] and area[1] < area[3]
        if (bs and area) or not (bs or area) or (bs and not set(bs) <= ids) or (area and not ok_area):
            bad("자세히", f"{bs or area} — 없는 상자이거나 범위 밖 영역")
        elif len(out) >= CLOSER_MAX:
            bad("자세히", f"{bs or area} — {CLOSER_MAX}개 넘음")
        else:
            out.append({"boxes": bs, "area": area if not bs else None, "why": str(c.get("why") or "").strip()})
    return out


def check(doc_id, inp, ans, text=""):
    """검사 — 블록(칸 그대로) + `dropped`(칸 → 수) + `flags`(인용 불일치 · 노드 아님 — 버리지 않는다) · 어긋난 칸만 버리고 결함 로그."""
    ids, drop, flags = {b["id"] for b in inp.get("boxes") or []}, {}, []
    page, a = inp.get("page"), ans or {}

    def bad(what, why):
        drop[what] = drop.get(what, 0) + 1
        store.append_defect(f"{doc_id}: 쪽 해석 — 쪽 {page} {what} 버림({why})")

    def lines(field, need_basis=True):
        out = []
        for x in a.get(field) or []:
            t, bs = str((x or {}).get("text") or "").strip(), [b for b in (x or {}).get("boxes") or [] if b in ids]
            if not t or not bs or len(bs) < len(x.get("boxes") or []) or (need_basis and x.get("basis") not in BASIS):
                bad(field, f"'{t[:30]}' — 없는 상자 · 근거 0 · 보임/추론 밖")
                continue
            out.append({"text": t, "boxes": bs, **({"basis": x["basis"]} if need_basis else {})})
        return out
    h = dict(a.get("head") or {})
    inh = []
    for i in h.get("inherited") or []:
        if i.get("from") not in FROM or (i.get("from") == FROM[0] and not inp.get("previous")):
            bad("물려받음", f"'{i.get('what')}' — 출처 '{i.get('from')}'가 목록 밖이거나 앞 쪽 해석 없음")
        else:
            inh.append({"what": str(i.get("what") or ""), "from": i["from"]})
    head = {"title": h.get("title"), "role": str(h.get("role") or ""), "continues": bool(h.get("continues")), "inherited": inh}
    figs = []
    for f in a.get("figures") or []:
        bs = list(f.get("boxes") or [])
        if not bs or not set(bs) <= ids:
            bad("figures", f"{bs} — 없는 상자")
            continue
        seen = []
        for st in f.get("seen") or []:
            if st.get("basis") in BASIS and str(st.get("text") or "").strip():
                seen.append({"text": str(st["text"]).strip(), "basis": st["basis"]})
            else:
                bad("figures.seen", f"'{str(st.get('text'))[:30]}' — 보임/추론 밖")
        figs.append({"boxes": bs, "what": str(f.get("what") or ""), "seen": seen, "unreadable": f.get("unreadable") or None})
    prev, deck = inp.get("previous") or {}, inp.get("deck") or {}
    whole = norm(" ".join([text or ""] + [f["what"] + " " + " ".join(s["text"] for s in f["seen"]) for f in figs]
                          + [str(v) for v in deck.values() if isinstance(v, str)] + [json.dumps(prev, ensure_ascii=False)]))
    objs = []
    for o in a.get("objects") or []:
        s, bs = str(o.get("surface") or "").strip(), [b for b in o.get("boxes") or [] if b in ids]
        if not s or norm(s) not in whole:
            bad("objects", f"'{s[:30]}' — 원문 밖 표기")
            continue
        bel = [{"to": str(b.get("to")), "clue": b["clue"]} for b in o.get("belongs") or [] if b.get("clue") in CLUE]
        objs.append({"name": str(o.get("name") or s), "surface": s, "what": o.get("what"), "split_from": o.get("split_from"),
                     "belongs": bel, "aliases": [str(x) for x in o.get("aliases") or []], "boxes": bs})
    nums = []
    for x in a.get("numbers") or []:
        bs = [b for b in x.get("boxes") or [] if b in ids]
        if x.get("nature") not in NATURE or not bs:
            bad("numbers", f"'{x.get('item')}' — 성격 '{x.get('nature')}'가 목록 밖이거나 근거 0")
            continue
        q = x.get("quote")
        mark = [QUOTE_OFF] if q and norm(str(q)) not in norm(text or "") else []
        mark += [NOT_NODE_MARK] if x["nature"] in NOT_NODE else []
        nums.append({**{k: x.get(k) for k in ("item", "value", "unit", "target", "nature")}, "quote": None if mark[:1] == [QUOTE_OFF] else q,
                     "boxes": bs, **({"marks": mark} if mark else {})})
        flags += [f"{x.get('item')} — {m}" for m in mark]
    refs = [{"boxes": r["boxes"], "what": str(r.get("what") or "")} for r in a.get("refs") or [] if r.get("boxes") and set(r["boxes"]) <= ids]
    return {"head": head, "detail": lines("detail"), "figures": figs, "objects": objs, "relations": lines("relations"), "numbers": nums,
            "refs": refs, "summary": lines("summary", False), "closer": _closer(doc_id, inp, a.get("closer"), bad),
            "dropped": {k: v for k, v in drop.items() if v}, "flags": flags}


# ---------------------------------------------------------------- 부분 보기 (전체 먼저 — 필요하면 한 번 더)
def _rect(inp, c):
    """부분의 영역 `[x0, y0, x1, y1]`(쪽 대비 0~1) — 상자들의 바깥 사각형 · 위치 없는 상자(PDF 쪽 글)는 쪽 전체."""
    if c.get("area"):
        return c["area"]
    rels = [b["rel"] for b in inp.get("boxes") or [] if b["id"] in c["boxes"] and b.get("rel")]
    if not rels:
        return [0.0, 0.0, 1.0, 1.0]
    return [min(r[0] for r in rels), min(r[1] for r in rels), max(r[0] + r[2] for r in rels), max(r[1] + r[3] for r in rels)]


def _crop(capture, area):
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(capture))
        w, h = im.size
        buf = io.BytesIO()
        im.crop((int(area[0] * w), int(area[1] * h), int(area[2] * w), int(area[3] * h))).save(buf, "PNG")
        return buf.getvalue()
    except Exception:                                       # noqa: BLE001 — 자르지 못하면 캡처 통째
        return capture


def parts(inp, closer, path, images, capture):
    """부분 그림 `[(이름표, 바이트 또는 None, 방법)]` — 그림 상자 하나 · 모델 형식이면 원본 · 그 밖은 영역 렌더 · 못 하면 캡처 자름."""
    from parser.render import render_area
    out = []
    for i, c in enumerate(closer, 1):
        one = c["boxes"][0] if len(c["boxes"]) == 1 else None
        blob, mime = (images or {}).get(one, (None, None)) if one else (None, None)
        if blob and mime in SEND:
            got, how = blob, ORIGINAL
        else:
            area = _rect(inp, c)
            got = render_area(path, inp["page"], area) if path else None
            got, how = (got, RENDER) if got else ((_crop(capture, area) if capture else None), CROP)
        c["how"] = how
        out.append((f"[부분 {i} — {' · '.join(c['boxes']) or 'area'} · {c['why']}]", got, how))
    return out


# ---------------------------------------------------------------- 실호출 · mock
def _system(extra=""):
    from core.build.reading import knowledge
    s = gateway.prompt(PROMPT)
    kt, _kh = knowledge()
    return s + (f"\n\n## 읽기 지식(사내)\n{kt.strip()}" if kt else "") + extra


def _live(doc_id, data, capture, pics):
    msg = [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]
    if capture:
        msg.append(gateway._image_part(capture, where=f"{doc_id} 캡처"))
    for label, blob, _how in pics:
        msg += [{"type": "text", "text": label}] + ([gateway._image_part(blob, where=label)] if blob else [])
    return gateway.chat([{"role": "system", "content": _system()}, {"role": "user", "content": [m for m in msg if m]}],
                        json_schema=SCHEMA, point="interpret")      # 호출 지점 이름은 글자로(칸 대장 L칸 대조 — TAG와 같다)


def _chain_call(msgs):
    return gateway.chat(msgs, json_schema=CHAIN_SCHEMA, point="interpret")


def hint_answer(doc_id):
    p = _fx.EXTRACT_HINTS / f"{doc_id}@interpret.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _mock(doc_id, page, hint, final=False):
    got = ((hint_answer(doc_id) or {}).get("pages") or {}).get(str(page))
    if got is None or "first" not in got and "again" not in got:
        return got
    got = (got.get("again") or got) if hint else got
    return got.get("final" if final else "first", got) if "first" in got else got


def interpreter(notice=None):
    """해석 함수 `fn(doc_id, 입력, capture=, hint=, detail=, text=, path=, images=)` — 검사가 끝난 블록 또는 None · `fn.file` 파일 요약 ·
    `fn.key()` 판 · `fn.pages` 캡처(판독과 같은 판) · `fn.notice` 예고 · 층 인자 없음."""
    from core.state import captures
    live = not gateway.use_mock()

    def fn(doc_id, inp, *, capture=None, hint=None, detail=(), text="", path=None, images=None):
        pics = parts(inp, [{"boxes": [d], "area": None, "why": "사람이 자세히"} for d in detail], path, images, capture) if detail else []
        data = {"page": inp, **({"hint": hint} if hint else {})}
        try:
            if live:
                gateway.require(TAG)
                first = _live(doc_id, data, capture, pics)
            else:
                first = _mock(doc_id, inp["page"], hint)
                if first is None:
                    return None
        except gateway.NotConfigured:
            raise
        except Exception as e:                               # noqa: BLE001 — 그 쪽은 해석 없이
            store.append_defect(f"{doc_id}: 쪽 해석 호출 실패 — 쪽 {inp.get('page')} {type(e).__name__}: {e}")
            return {"failed": f"{type(e).__name__}: {e}", "calls": 1, "source": "live", "dropped": {}, **gateway.prompt_stamp(PROMPT)}
        out, calls = check(doc_id, inp, first, text), int(live)
        used = out["closer"]
        if used:                                             # 부분 보기 — 같은 쪽 한 번 더(초안 + 부분 그림) · 둘째 답의 closer는 버린다
            more = parts(inp, used, path, images, capture)
            try:
                second = _live(doc_id, {**data, "draft": out}, capture, pics + more) if live else _mock(doc_id, inp["page"], hint, final=True)
            except (gateway.Exhausted, gateway.GatewayError) as e:      # 부분 보기 답 실패 — 첫 답 그대로 · 결함 줄(B258)
                second = store.append_defect(f"{doc_id}: 쪽 해석 부분 보기 실패 — 쪽 {inp.get('page')} {e}")
            calls += int(live)
            if second is not None:
                fin = check(doc_id, inp, second, text)
                out = {**fin, "dropped": {k: fin["dropped"].get(k, 0) + out["dropped"].get(k, 0) for k in {**fin["dropped"], **out["dropped"]}}}
        out.update(closer=used, attached=[h for _l, _b, h in pics], calls=calls, source="hint" if hint else ("live" if live else "mock"), **gateway.prompt_stamp(PROMPT))
        _LOG.info("쪽 해석 %s 쪽 %s — 상세 %d · 그림 %d · 대상 %d · 부분 %d · 버림 %s", doc_id, inp.get("page"), len(out["detail"]),
                  len(out["figures"]), len(out["objects"]), len(used), out["dropped"])
        return out

    def file(doc_id, pages, names=()):
        try:
            got = (gateway.chat([{"role": "system", "content": _system("\n\n(파일 요약 몫)")},
                                 {"role": "user", "content": json.dumps({"file": pages}, ensure_ascii=False)}],
                                json_schema=FILE_SCHEMA, point="interpret") if live else (hint_answer(doc_id) or {}).get("file"))
        except gateway.NotConfigured:
            raise
        except Exception as e:                               # noqa: BLE001
            store.append_defect(f"{doc_id}: 파일 요약 호출 실패 — {type(e).__name__}: {e}")
            return {"failed": f"{type(e).__name__}: {e}"}
        if not got:
            return None
        known = {p["page"] for p in pages}
        return {"text": str(got.get("text") or ""), "flow": [f for f in got.get("flow") or [] if set(f.get("pages") or []) <= known],
                "objects": [str(x) for x in got.get("objects") or [] if str(x) in set(names)], "calls": int(live), **gateway.prompt_stamp(PROMPT)}
    fn.key, fn.live, fn.file = key, live, file
    fn.pages, fn.capture_ref, fn.notice = captures.pages, captures.ref, notice
    fn.run = lambda f, xs, on_done=None: fanout.run(f, xs, on_done=on_done)
    if live:                                                     # 사슬 2차(B257 ④ — 판독과 같은 길 · mock은 1차 그대로)
        fn.chain = lambda doc_id, items: chain_ask(
            doc_id, items, _system("\n\n(사슬 몫)"), SCHEMA, _chain_call,
            lambda it, a: {**{k: v for k, v in it["first"].items() if k != "calls"}, **check(doc_id, it["input"], a, it["text"]),
                           "closer": it["first"].get("closer") or [], "source": "live", **gateway.prompt_stamp(PROMPT)})
    return fn


# ---------------------------------------------------------------- 사람의 고침 (`@해석` — 등록 단)
def record_fix(doc_id, page, fix):
    """해석 고침 한 칸 — `{action: 다시, hint}`(덮는다) · `{action: 자세히, box}`(그 쪽 자세히 목록에 더한다 · 다시의 힌트는 남긴다)."""
    from core.build import structure as ST
    from parser.reading import DETAIL
    cur = {k: v for k, v in ((ST.fixes_of(doc_id).get(FRAME) or {}).get(int(page)) or {}).items() if k not in ("by", "at")}
    if fix.get("action") == DETAIL:
        fix = {**cur, DETAIL: sorted(set(cur.get(DETAIL) or []) | {fix["box"]})}
    elif cur.get(DETAIL):
        fix = {DETAIL: cur[DETAIL], **fix}
    ST.record_fix(doc_id, FRAME, page, fix)
