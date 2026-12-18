# -*- coding: utf-8 -*-
"""칸 3.4 — **개체 묶음 판정**(B257 ① — 판단은 동시에, 적용은 차례대로 · 문서 0 §0.4) — 문서의 언급을 구축 **전에** 모아
(카테고리 · 부모 범위)마다 `BATCH`개씩 한 호출로 묻고 **판정 표**를 만든다 · 구축(`build.Builder._judged`)은 LLM 대신 이 표를 읽는다.

    prepare  모으기(예고와 같은 길 `entry.plan_resolve`) → 단계 1(홀로 서는 이름) → 그 표로 단계 2(소유 개체에 기대는 언급) ·
             단계마다 묶음 판정(`fanout.run` 동시) → 묶음 사이 확인 · mock도 같은 길이고 답만 mock 판정 규칙(`_mock` — B262)
    take     적용 — 같은 무리의 새것은 처음 것이 만든 노드에 붙는다 · 표에 없으면 「판정 표 누락」 결함 + 애매
"""

import json

from core import matcher
from core.build import replay as RP
from core.llm import fanout, gateway, shape
from core.state import store
from core.state.ids import norm

#: 한 호출에 싣는 언급 수(손잡이 `judge_batch_size`)
BATCH = 20
#: 판정 표(열쇠 → 판정) · 무리 → 그 무리가 만든 노드 · 무리 → 첫 이름 · 사용량을 이미 실은 묶음
TABLE, MADE, LEAD, PAID = {}, {}, {}, set()
SAME, NEW, UNSURE = "같다", "새것", "애매"
_P = {"no": "integer", "판단": "string", "후보": ["integer", "null"], "무리": ["integer", "null"], "확신": "number", "까닭": "string"}
_ROW = {"type": "object", "properties": {k: {"type": t, **({"enum": [SAME, NEW, UNSURE]} if k == "판단" else {})} for k, t in _P.items()},
        "required": list(_P), "additionalProperties": False}
SCHEMA = {"type": "object", "properties": {"mentions": {"type": "array", "items": _ROW}}, "required": ["mentions"], "additionalProperties": False}
_ZERO = {"calls": 0, "in_tokens": 0, "out_tokens": 0}


def key(canonical, category, parent, layer):
    """판정 표의 열쇠 — 표기(조회 키) · 카테고리 · 부모 범위 · home 층(극성은 들지 않는다 — B198)."""
    return norm(canonical or ""), category, parent, layer


def prepare(b, mentions):
    """문서 하나의 판정 표를 새로 짓는다 — 돌려주는 것은 셈 `{언급, 묶음, 묶음사이}`."""
    for d in (TABLE, MADE, LEAD, PAID):
        d.clear()
    n = {"언급": 0, "묶음": 0, "묶음사이": 0}
    for stage, settle in (([m for m in mentions if not m.get("owner")], None), ([m for m in mentions if m.get("owner")], _settle)):
        _judge(b, _collect(b, stage, settle), n)
    return n


def _settle(category, okey, parent, layer):
    """단계 2의 소유자 — 단계 1 표로 `(소유자 (id, 그래프) 또는 None, 이름 부모가 될 이름)` · 새것 무리는 그 무리의 첫 이름."""
    t = TABLE.get(key(okey, category, parent, layer)) or {}
    ok = t.get("type") == "match" and t.get("node") and t.get("g") is not None
    return ((t["node"], t["g"]), okey) if ok else (None, LEAD.get(t.get("group"), okey))


def _collect(b, mentions, settle):
    """판정이 필요한 언급만 — 같은 열쇠는 하나 · 재생(애매 + 다시 본 기록 없음 제외)은 표에 결과만 · 언급마다 후보 · 경로 · 원문."""
    from core.build.build import _name_of
    from core.build.entry import plan_resolve
    from core.build.extract_ctx import source_of, value_path
    out = {}
    for m in mentions:
        d = plan_resolve(b, m, settle=settle, detail=True)
        if not d or d["pre"][0]:
            continue
        k = key(d["key"], m["category"], d["parent"], d["layer"])
        if k in out or k in TABLE:
            continue
        eb, pre = d["eb"], d["pre"]
        fp = RP.basis(d["key"], pre, eb.cfg)
        rp, why = RP.pick(eb, m.get("at"), m["surface"], m["category"], d["key"], basis_now=fp, quiet=True)
        if rp is not None and not rp[3].get("second_due") or why == "대상 없음" and RP.made_here(eb, m.get("at"), m["surface"], d["key"]):
            TABLE[k] = {"type": rp[0] if rp else "match", "node": rp[1] if rp else None, "g": eb.g, "replay": True, "basis": fp}
            continue
        matcher.LAST_NARROW.clear()
        cands = matcher.candidates(d["key"], m["category"], d["layer"], eb.g, b.dict, scoped=d["scoped"], parent=d["parent"],
                                   cfg=eb.cfg, place=d["place"], pre=pre)
        sent = source_of(m["row"], m["surface"], m.get("field"), matcher.context_chars()) if m.get("row") else None
        out[k] = {"surface": m["surface"], "canonical": d["key"], "category": m["category"], "scope": d["parent"], "layer": d["layer"], "g": eb.g,
                  "cfg": eb.cfg, "cands": cands, "basis": fp, "narrow": dict(matcher.LAST_NARROW),
                  "where": d["place"].names() if d["place"] else value_path(m.get("row"), m.get("field"), b.doc_coord,
                                                                         coord=_name_of(d["coord"]), owner=_name_of(d["owner"])),
                  "text": (sent or {}).get("text")}
    return out


def _batches(items):
    """(카테고리 · 범위 · 층)마다 `BATCH`개씩 · 후보 합집합이 `candidate_top_n × 4`를 넘으면 반으로(되풀이) · 후보 0인 홀로는 묶지 않는다."""
    from core.state import knobs
    size, cap, by, out = max(1, int(knobs.get("judge_batch_size"))), matcher.candidate_top_n() * 4, {}, []

    def split(ks):
        if len(ks) > 1 and len(_union(items, ks)) > cap:
            return split(ks[:len(ks) // 2]) + split(ks[len(ks) // 2:])
        return [ks]
    for k, it in items.items():
        by.setdefault((it["category"], it["scope"], it["layer"]), []).append(k)
    for ks in by.values():
        if len(ks) == 1 and not items[ks[0]]["cands"]:
            TABLE[ks[0]] = {"type": "new", "conf": 0.0, "n": 0, "basis": items[ks[0]]["basis"]}
            continue
        out += [x for i in range(0, len(ks), size) for x in split(ks[i:i + size])]
    return out


def _union(items, ks):
    return list({c["id"]: c for k in ks for c in items[k]["cands"]}.values())


def _ask(job):
    """한 호출 — 묶음(후보 번호 · 언급 번호) 또는 묶음 사이 확인(`across` · 후보 0) → 답의 `mentions`."""
    it0 = job["items"][0]
    body = {"category": it0["category"], "definition": matcher._definition(it0["category"]),
            "scope": it0["scope"], "candidates": [{"no": i, "canonical": c.get("canonical"), "aliases": c.get("aliases") or [],
                                                   "path": c.get("path")} for i, c in enumerate(job["cands"], 1)],
            "mentions": [{"no": i, "surface": it["surface"], "path": it["where"], "text": it["text"]}
                         for i, it in enumerate(job["items"], 1)], **({"across": True} if job.get("across") else {})}
    if gateway.use_mock():
        gateway.mock("judge_batch", f"{job['id']} · 언급 {len(job['items'])} · 후보 {len(job['cands'])}")
        out = shape.check(SCHEMA, _mock(job))
    else:
        out = gateway.chat([{"role": "system", "content": gateway.prompt_for("judge_batch", {it0["layer"]: it0["cfg"]}, "judge")},
                            {"role": "user", "content": json.dumps(body, ensure_ascii=False)}], json_schema=SCHEMA, point="judge_batch")
    return {r["no"]: r for r in out["mentions"]}


def _mock(job):
    """mock 답 — 판정 규칙은 `matcher.mock_pick`(문서 7 표 7.1): 문턱 이상 같다 · 0보다 크면 애매 · 0이면 새것(무리 = 앞의 새것 중 같은
    규칙으로 문턱 이상인 첫 것의 무리 · 확신은 그 점수 · 없으면 제 번호) · 묶음 사이 확인도 같은 규칙."""
    thr, rows, news = matcher.threshold(), [], []
    for i, it in enumerate(job["items"], 1):
        best, s = matcher.mock_pick(it["canonical"], job["cands"])
        grp, g_s = (None, s) if s else next(((g, x) for g, nm in news if (x := matcher.mock_pick(it["canonical"], [{"id": g, "canonical": nm}])[1]) >= thr), (i, 0.0))
        news += [(grp, it["canonical"])] if grp == i else []
        rows.append({"no": i, "판단": SAME if s >= thr else UNSURE if s else NEW, "무리": grp, "확신": g_s, "까닭": "mock 판정 규칙",
                     "후보": next((n for n, c in enumerate(job["cands"], 1) if c["id"] == best), None)})
    return {"mentions": rows}


def _call(jobs, n):
    """묶음들을 동시에(`fanout.run` — 결과는 입력 차례) · 진행 줄은 호출마다 · 한 묶음의 실패는 그 문서의 실패(지금 처분)."""

    def done(_i, _n):
        matcher.STATS["판정"] += 1
        matcher.PROGRESS and matcher.PROGRESS(dict(matcher.STATS))
    res = fanout.run(lambda j: fanout.metered(_ask, j), jobs, on_done=done)
    for r in res:
        if isinstance(r, BaseException):
            raise r
    return res


def _judge(b, items, n):
    """묶음 판정 → 검사 → 표 · 나뉜 범위는 묶음 사이 확인(새것이 둘 이상의 묶음에서 나왔을 때만)."""
    jobs = [{"id": f"B{n['묶음'] + i}", "keys": ks, "items": [items[k] for k in ks], "cands": _union(items, ks)}
            for i, ks in enumerate(_batches(items), 1)]
    for d in (n, matcher.STATS):
        d["언급"], d["묶음"] = d["언급"] + len(items), d["묶음"] + len(jobs)
    for job, (rows, use) in zip(jobs, _call(jobs, n) if jobs else []):
        _check(b, job, rows, use)
    news = {}
    for job in jobs:
        for k, it in ((k, items[k]) for k in job["keys"] if TABLE[k]["type"] == "new"):
            news.setdefault((it["category"], it["scope"], it["layer"]), {}).setdefault(TABLE[k]["group"], (job["id"], it))
    across = [{"id": f"X{i}", "across": True, "groups": list(g), "items": [it for _b, it in g.values()], "cands": []}
              for i, g in enumerate((g for g in news.values() if len({bid for bid, _it in g.values()}) > 1), n["묶음사이"] + 1)]
    n["묶음사이"] += len(across)
    matcher.STATS["묶음사이"] += len(across)
    for job, (rows, use) in zip(across, _call(across, n) if across else []):
        merged = {}
        for i, gid in enumerate(job["groups"], 1):
            to = merged.setdefault((rows.get(i) or {}).get("무리") or f"_{i}", gid)
            if to != gid:
                matcher.STATS["무리병합"] += 1
                for t in TABLE.values():
                    t["group"] = to if t.get("group") == gid else t.get("group")
        TABLE[next(k for k in items if TABLE[k].get("group") == job["groups"][0])].setdefault("across", (job["id"], use))
    for k in (k for k in items if TABLE[k].get("group")):         # 무리의 첫 이름 — 단계 2의 이름 부모(`_settle`)
        LEAD.setdefault(TABLE[k]["group"], items[k]["canonical"])


def _check(b, job, rows, use):
    """검사 — 고치지 않고 버린다(애매 + 결함 로그) · 무리는 묶음 id로 이름 짓는다 · 사용량은 묶음 첫 값 하나에."""
    thr, picks = matcher.threshold(), {}
    for i, (k, it) in enumerate(zip(job["keys"], job["items"]), 1):
        r = rows.get(i) or {}
        c = job["cands"][r["후보"] - 1] if isinstance(r.get("후보"), int) and 1 <= r["후보"] <= len(job["cands"]) else None
        verdict, conf, why = r.get("판단"), float(r.get("확신") or 0.0), str(r.get("까닭") or "")
        if not r or (verdict == SAME and c is None) or (r.get("후보") is not None and c is None):
            store.append_defect(f"{b.doc_id}: 묶음 판정 {job['id']} — '{it['surface']}' 답 없음 · 후보 밖 번호 → 애매")
            verdict = UNSURE
        typ = "uncertain" if verdict == SAME and conf < thr else {SAME: "match", NEW: "new"}.get(verdict, "uncertain")
        top = it["narrow"].get("top") or []
        TABLE[k] = {"type": typ, "node": c["id"] if c and typ == "match" else None, "g": it["g"], "conf": conf, "why": why,
                    "batch": job["id"], "n": len(it["cands"]), "basis": it["basis"], "narrow": it["narrow"].get("how"),
                    "group": f"{job['id']}.{r['무리']}" if r.get("무리") else (f"{job['id']}.k{i}" if typ == "new" else None),
                    "nearest": {"by": "LLM", "id": c["id"], "canonical": c.get("canonical"),
                                "top": [{"id": x, "canonical": cn, "score": round(float(s), 4)} for x, cn, s in top]}
                    if c and typ == "uncertain" else None,
                    **({"emb_top": round(float(top[0][2]), 4)} if it["narrow"].get("how") == "임베딩" and top else {})}
        if r.get("무리"):
            picks.setdefault(r["무리"], set()).update({c["id"]} if c and typ == "match" else set())
        matcher.STATS[{"match": "같다", "new": "새것"}.get(typ, "애매")] += 1
    for g, nodes in picks.items():                                 # 같은 무리 — 기존 노드가 하나면 모두 그 노드 · 둘 이상이면 모두 애매
        for k in [k for k in job["keys"] if TABLE[k].get("group") == f"{job['id']}.{g}"]:
            TABLE[k].update({"type": "match", "node": next(iter(nodes))} if len(nodes) == 1 else
                            {"type": "uncertain", "node": None} if nodes else {})
        if len(nodes) > 1:
            store.append_defect(f"{b.doc_id}: 묶음 판정 {job['id']} — 무리 {g}가 서로 다른 노드 {len(nodes)}개를 가리킴 → 애매")
    TABLE[job["keys"][0]]["llm"] = use


def take(b, k, pre, rp=None):
    """적용 — `(분기, node_id, 점수, 판정 dict)`(`matcher.resolve` · 재생과 같은 꼴) · `rp`는 재생의 애매(다시 본 기록 없음)."""
    t = TABLE.get(k)
    if t is None or t.get("replay"):
        if rp is not None or not pre[1]:
            return rp or (matcher.NEW, None, 0.0, {"path": "none", "candidates_n": 0})
        store.append_defect(f"{b.doc_id}: 판정 표 누락 — '{k[0]}'({k[1]} · 범위 {k[2] or '—'}) → 애매")
        return matcher.UNCERTAIN, None, 0.0, {"path": "batch+judge", "candidates_n": 0, "missing": True}
    typ, nid = t["type"], t.get("node")
    if typ == "new" and t.get("group") in MADE:
        typ, nid = matcher.MATCH, MADE[t["group"]]
    use = dict(_ZERO)
    for what, u in ((t.get("batch"), t.get("llm")), (*(t.get("across") or (None, None)),)):
        if what and u and what not in PAID:
            PAID.add(what)
            use = {"calls": use["calls"] + u["calls"], "in_tokens": use["in_tokens"] + u["prompt_tokens"],
                   "out_tokens": use["out_tokens"] + u["completion_tokens"]}
    v = {"path": "batch+judge" if t.get("batch") else "none", "confidence": t.get("conf", 0.0), "candidates_n": t.get("n", 0),
         "narrow": t.get("narrow"), "emb_top": t.get("emb_top"), "nearest": t.get("nearest"), "basis": t.get("basis"),
         "group": t.get("group"), "llm": dict(use, batch=t.get("batch"), group=t.get("group")) if t.get("batch") else use}
    if rp is not None:                                           # 재생의 애매 — 묶음이 원문과 함께 다시 봤다
        v["second"] = {"was": "uncertain", "now": typ, "batch": t.get("batch"), "replay": True}
        RP.note_second(typ == matcher.MATCH)
        if typ != matcher.MATCH:
            return rp[0], rp[1], rp[2], dict(rp[3], second=v["second"], llm=v["llm"], group=v["group"])
        v["replayed_path"] = rp[3].get("replayed_path")
    return typ, nid, t.get("conf", 0.0), v
