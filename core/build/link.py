# -*- coding: utf-8 -*-
"""칸 3.4 — **쪽 문서의 대상 연결**(B228 ① ② — 읽기 → 해석 → **대상 연결** → 관계 추출 → 검사의 셋째).

판독의 언급 대상(`objects` — B226)을 쪽마다 골격 · 그래프 노드에 잇는다:
코드 대조(이름 · 별칭 표기 키 — 노드가 하나면 LLM 0) → 후보(`gate_judge.nearby` — 골격(좌표 목록 + 잠정) + 그래프의 산 노드 ·
`candidate_top_n`) → **쪽마다 한 번** 판단(`matcher.judge_page`) → 검사(후보 밖 번호 · 표기 밖 이름은 그 항목만 버림) → 쪽 좌표
(`link_coord` — 구조에 기대는 곳은 이 함수 하나). 그래프 · 사전 · 큐 쓰기 0(「새 대상」은 기록만) · 추출 입력에 싣지 않는다.

    linker()                         파서에 내려보낼 연결 함수 `fn(doc_id, 판독 블록, 좌표 목록, kept, made, event)` → 연결 블록 또는 None
    link_coord(canonical, skel)      연결된 노드 → 공정 좌표(세부공정 단) 또는 None

보존은 판독 보존분의 `@연결`(같은 원본 해시) — 쪽마다 열쇠(대상 · 제시한 후보 canonical · 지시문 판)가 같으면 LLM 0. mock은 힌트
`<doc_id>@link.json`(`{쪽: 답}`) · 없으면 후보만(판단 0).
"""
from __future__ import annotations

import hashlib
import json

from core.llm import fanout
from core.state import log, store

_LOG = log.get(__name__)

PROMPT = "judge_page"
KEPT = "@연결"
SPLIT, ONE = "그대로", "하나로"
CODE, JUDGED, ONLY = "코드", "판단", "후보만"
SAME = "같다"


def _k(text):
    from parser.namefold import key
    return key(str(text or ""))


def _path(canonical, skel, sep):
    """경로 — 골격 노드는 부모 사슬 · 그래프 노드는 가장 긴 골격 접두의 경로 + 나머지 이름."""
    parts = str(canonical).split(sep)
    for i in range(len(parts), 0, -1):
        n, names = skel.get(sep.join(parts[:i])), []
        while n is not None and len(names) < 16:
            names.insert(0, n["canonical"].rsplit(sep, 1)[-1])
            n = skel.get(n.get("parent"))
        if names:
            return " › ".join(names + parts[i:])
    return " › ".join(parts)


def pool(nodes):
    """후보 재료 — 골격(파서가 받은 좌표 목록 + 잠정 노드) + 그래프의 산 노드(층 전부 · 같은 canonical은 골격이 먼저) ·
    `[{canonical, name, aliases, path, tier, layer}]`(`nearby`가 읽는 꼴)."""
    from core.state import catalog
    from core.state.status import is_live
    from core.state.world import World
    sep, skel, out, seen = catalog.sep(), {n["canonical"]: n for n in nodes or []}, [], set()

    def add(n, lay, al):
        out.append({"canonical": n["canonical"], "name": n["canonical"].rsplit(sep, 1)[-1], "aliases": [a for a in al if a],
                    "path": _path(n["canonical"], skel, sep), "tier": n.get("tier"), "layer": lay})
        seen.add(n["canonical"])
    for n in nodes or []:
        add(n, None, list(n.get("aliases") or []))
    for lay, g in sorted(World().graphs.items()):
        for n in g.nodes.values():
            if is_live(n) and n["canonical"] not in seen:
                add(n, lay, [a.get("surface") if isinstance(a, dict) else a for a in n.get("aliases") or []])
    return out


def link_coord(canonical, skel):
    """**연결된 대상 → 공정 좌표**(B228 ② — 공정 단계 · 설비 구조 논의가 끝나지 않아 구조에 기대는 곳은 이 함수 하나) — 골격 노드면
    세부공정 단(`catalog.TIERS[1]`) 조상 · 그 단이거나 위 단이면 그 노드 · 그래프 노드면 canonical 접두의 가장 긴 골격 노드로 같은
    규칙 · 못 정하면 None(추측 0). `skel` = `{canonical: 좌표 목록 노드}`."""
    from core.state import catalog
    sep, parts = catalog.sep(), str(canonical).split(catalog.sep())
    n = next((skel[sep.join(parts[:i])] for i in range(len(parts), 0, -1) if sep.join(parts[:i]) in skel), None)
    for _ in range(16):
        if n is None:
            return None
        if n.get("tier") in catalog.TIERS[:2]:
            return n["canonical"]
        n = skel.get(n.get("parent"))
    return None


def _code(text, every):
    k = _k(text)
    hit = [c for c in every if k and (_k(c["name"]) == k or _k(c["canonical"]) == k or k in {_k(a) for a in c["aliases"]})]
    return hit[0] if len(hit) == 1 else None


def _to(name, c, verdict):
    return {"이름": name, "판단": verdict, **({"canonical": c["canonical"], "path": c["path"], "layer": c["layer"]} if c else {})}


def check(ans, asked):
    """답 → `({표기: {나눔, 연결, 확신}}, 버림 수)` — 표기가 물은 것 밖 · 이름이 표기 · 나눈 이름 밖 · 판단이 닫힌 넷 밖 · 같다의
    번호가 그 대상의 후보 밖이면 **그 항목만** 버린다(결함 로그)."""
    from core.matcher import PAGE_VERDICTS
    by, out, drop = {t["표기"]: t for t in asked}, {}, 0
    for a in (ans or {}).get("대상") or []:
        t = by.get(a.get("표기")) if isinstance(a, dict) else None
        if t is None:
            drop += 1
            continue
        ok = []
        for x in a.get("연결") or []:
            v = x.get("판단") if isinstance(x, dict) else None
            if v not in PAGE_VERDICTS or x.get("이름") not in {t["표기"], *t["parts"]} or (v == SAME and x.get("번호") not in t["후보"]):
                drop += 1
                continue
            ok.append({"이름": x["이름"], "판단": v, "번호": x["번호"] if v == SAME else None})
        out[t["표기"]] = {"나눔": a.get("나눔") if a.get("나눔") in (SPLIT, ONE) else ONE, "연결": ok, "확신": a.get("확신")}
    if drop:
        fanout.later(store.append_defect, f"대상 연결 — 후보 밖 · 표기 밖 항목 버림 {drop}")   # 동시 묶음이면 쪽 차례로(B249 ⑤)
    return out, drop


def _page(doc_id, e, every, skel, ver, kept, hint):
    """쪽 하나 → `(연결 기록, 새 보존 항목 또는 None)` — 코드 대조 → 후보 → (남은 대상이 있으면) 쪽 판단 → 검사 → 쪽 좌표."""
    from core import matcher
    from core.state import gate_judge as GJ
    items, asked, cands = [], [], []
    for o in e.get("objects") or []:
        hit = _code(o.get("text"), every)
        if hit:
            items.append({"표기": o["text"], "by": CODE, "links": [_to(o["text"], hit, SAME)]})
            continue
        nos = []
        for nm in [o.get("text")] + list(o.get("parts") or []):
            for c in GJ.nearby(nm, nodes=every):
                if c["canonical"] not in [x["canonical"] for x in cands]:
                    cands.append(c)
                j = [x["canonical"] for x in cands].index(c["canonical"]) + 1
                nos += [] if j in nos else [j]
        t = {"표기": o.get("text"), "what": o.get("what"), "parts": list(o.get("parts") or []), "후보": nos}
        asked.append(t)
        items.append({"표기": o.get("text"), "by": ONLY, "후보": len(nos), "links": []})
    rec = {"page": e["page"], "slide": e.get("slide"), "items": items, "calls": 0, "reused": False, "dropped": 0}
    new = None
    if asked:
        table = [{"번호": j, "이름": c["name"], "경로": c["path"], "단": c.get("tier"), "층": c.get("layer")} for j, c in enumerate(cands, 1)]
        targets = [{**{k: t[k] for k in ("표기", "what", "parts")}, "후보": [table[j - 1] for j in t["후보"]]} for t in asked]
        summ = " ".join(s.get("text") or "" for s in e.get("summary") or [])
        key = hashlib.sha256(json.dumps([targets, [c["canonical"] for c in cands], ver], ensure_ascii=False,
                                        sort_keys=True).encode("utf-8")).hexdigest()[:16]
        k = kept.get(str(e["page"])) or {}
        rec["입력 글자"] = len(json.dumps({"요약": summ, "대상": targets}, ensure_ascii=False))
        if k.get("key") == key:
            got, rec["reused"] = k.get("answer"), True
        else:
            ans = matcher.judge_page(e["page"], summ, targets, mock=lambda: hint.get(str(e["page"])))
            got = check(ans, asked) if ans is not None else None
            rec["calls"] = int(ans is not None)
            new = {"key": key, "answer": got} if got is not None else None
        if got is not None:
            res, rec["dropped"] = got
            for it, t in zip([i for i in items if i["by"] == ONLY], asked):
                a = res.get(t["표기"])
                if a is not None:
                    it.update(by=JUDGED, 나눔=a["나눔"],
                              links=[_to(x["이름"], cands[x["번호"] - 1] if x["판단"] == SAME else None, x["판단"]) for x in a["연결"]])
    coords = [c for c in dict.fromkeys(link_coord(x["canonical"], skel) for i in items for x in i["links"] if x.get("canonical")) if c]
    rec["coord"] = coords[0] if len(coords) == 1 else (coords or None)
    rec["근거"] = [i["표기"] for i in items if any(x.get("canonical") for x in i["links"])]
    return rec, new


def _hint(doc_id):
    from core.state import fixtures as _fx
    p = _fx.EXTRACT_HINTS / f"{doc_id}@link.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def linker():
    """파서에 내려보낼 **연결 함수**(B228 ① — 주입 · 판독과 같은 결) — `fn(doc_id, 판독 블록, 좌표 목록, kept=판독 보존분,
    made=새 판독 보존분, event=진행 사건)` → `{pages: [쪽 기록], 수: {…}}` 또는 None(언급 대상이 있는 쪽 0 — 옛 판 · 판독 없음)."""
    def fn(doc_id, block, nodes, kept=None, made=None, event=None):
        from core.llm import gateway
        pages = [e for e in (block or {}).get("pages") or [] if e.get("objects") and not e.get("old")]
        if not pages:
            return None
        every, skel, ver, hint = pool(nodes), {n["canonical"]: n for n in nodes or []}, gateway.prompt_version(PROMPT), _hint(doc_id)
        old = dict(((kept or {}).get(KEPT)) or {})
        out, fresh = [], {}
        if callable(event):
            event({"단계": "연결", "때": "예고", "n": len(pages), "재사용": len(old)})
        # 쪽 판단은 동시에 · 적용(기록 · 보존 · 진행 사건)은 쪽 차례로(B249 ⑤ — 쪽마다 입력이 이 바퀴 앞에서 정해진다 · 동시 수 1은 지금 그대로)
        pre = fanout.run(lambda e: _page(doc_id, e, every, skel, ver, old, hint), pages) if fanout.concurrency() > 1 else None
        for i, e in enumerate(pages, 1):
            got = pre[i - 1] if pre else _page(doc_id, e, every, skel, ver, old, hint)
            if isinstance(got, BaseException):
                raise got
            rec, new = got
            out.append(rec)
            if new is not None:
                fresh[str(e["page"])] = new
            if callable(event):
                event({"단계": "연결", "때": "진행", "i": i, "n": len(pages), "호출": sum(r["calls"] for r in out),
                       "재사용": sum(r["reused"] for r in out)})
        if fresh and made is not None:
            made[KEPT] = {**old, **fresh}
        n = {"쪽": len(out), "호출": sum(r["calls"] for r in out), "재사용": sum(r["reused"] for r in out),
             "코드": sum(1 for r in out for i in r["items"] if i["by"] == CODE),
             "판단": sum(1 for r in out for i in r["items"] if i["by"] == JUDGED),
             "후보만": sum(1 for r in out for i in r["items"] if i["by"] == ONLY), "버림": sum(r["dropped"] for r in out)}
        if callable(event):
            event({"단계": "연결", "때": "끝", "n": len(out), "호출": n["호출"], "재사용": n["재사용"]})
        _LOG.info("대상 연결 %s — %s", doc_id, n)
        return {"pages": out, "수": n, "prompt_version": ver}
    return fn
