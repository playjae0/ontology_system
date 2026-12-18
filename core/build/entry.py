# -*- coding: utf-8 -*-
"""칸 3.1~3.7 **진입점** — 문서 하나를 인입하고, 빌드 말미에 전역 패스를 돈다.

`run_document()`가 파이프라인의 입구다: 인입 검사(3.1) → 형태 분기(정형/비정형) →
판정 예고 → 구축 → 대장·계측. `finalize()`는 **문서 하나로는 판정할 수 없는 것**
(고아 재시도·근거 소실·연결 보강)을 빌드 말미에 한 번 돈다.
"""
from __future__ import annotations

from collections import Counter

from core import matcher
from core.build import extract as extract_mod
from core.build import ledger as ledger_mod, loop, prose as prose_mod, result as result_mod, table as table_mod
from core.build.build import Builder
from core.build.ingest import IngestResult, ingest, load_schema
from core.build.retry import retry_orphans
from core.state import log, store
from core.state.bootstrap import COORD_CATEGORY, load_config, open_graph

_LOG = log.get(__name__)

#: 이 프로세스가 구축한 문서 — `{doc_id: 문서 층}` · 마무리의 연결 보강이 이 문서들만 본다(B115 ④ — 다 보면 지난 실행이
#: 「못 고름」으로 둔 것을 인입마다 다시 묻는다) · 마무리가 비운다
BUILT = {}


def finalize(layers=None, notice=None):
    """빌드 말미 패스 — **전역 재평가가 필요한 자동 규칙**은 문서 빌드가 아니라 여기서 돈다.

    문서 빌드 안에서 돌리면 **뒤에 인입되는 문서가 만드는 노드를 보지 못한다** — 근거 소실 · 고아 재시도 · 연결 보강이
    그래프 전체를 본다(극성 짝 엣지는 없다 — B198 · 극성은 값 · 엣지의 한정어).

    큐 항목의 `doc_id`는 `None`이다. 이 조건은 **어느 한 문서의 것이 아니라 그래프 전체의
    상태**이기 때문이다 — 특정 문서에 귀속시키면 그 문서를 다시 넣을 때만 갱신되는
    지금의 문제로 되돌아간다.
    """
    from router import discover
    for layer in (layers or discover()):
        g = open_graph(layer)
        g.build_begin()
        _evidence_lost(g)
        g.build_end()
    retry_orphans(layers)
    # **연결 보강**(B115 ④ · 지점 ⑫) — 재연결 바퀴가 멈춘 **뒤** · 이 실행이 구축한 문서만
    from core.build import reinforce as _rf
    docs = dict(BUILT)
    BUILT.clear()
    _rf.run(docs, notice=notice)
    # **마무리의 사실을 돌려준다**(B99 ⑥) — 재시도(`retry.LAST`) · 연결 보강
    from core.build import retry as _rt
    return {"retry": dict(_rt.LAST), "retry_line": _rt.line(),
            "reinforce": dict(_rf.LAST), "reinforce_line": _rf.line()}


def _evidence_lost(g):
    """근거가 0이 된 auto 노드·엣지 (카드 L9) — **삭제가 아니라 표시**다.

    회수(재인입) 시점이 아니라 여기서 판정하는 이유(D-65):
    회수 직후는 아직 재적재 전이라 "근거 0"이 참이 아니다. 재적재가 근거를 되돌리면
    이 조건은 성립하지 않아야 하고, 그러려면 **빌드가 끝난 뒤**에 봐야 한다.
    """
    store.drop("evidence_lost",
               lambda p: p.get("node_id") in g.nodes or p.get("src") in g.nodes)
    for n in g.nodes.values():
        if n.get("status") == "auto" and not n.get("provenance"):
            store.enqueue("evidence_lost",
                          f"근거가 모두 회수됐다 — '{n['canonical']}'",
                          None, {"node_id": n["id"], "canonical": n["canonical"]})
    for e in g.edges:
        if e.get("status") == "auto" and not e.get("provenance"):
            store.enqueue("evidence_lost",
                          f"근거가 모두 회수된 엣지 — {e['rel']}",
                          None, {"src": e["src"], "rel": e["rel"], "dst": e["dst"]})


# ---------------------------------------------------------------- 진입점
def _reject(doc_id, reason, payload):
    """문서 단위 실패 (C14) — **위반 하나면 통째 미인입**이고 큐로 드러낸다.

    그래프·청크·체크포인트에 아무것도 쓰지 않는다. 무음 폴백으로 밀어 넣으면
    잘못된 자리에 적재된 지식을 나중에 아무도 찾아내지 못한다.
    """
    store.enqueue("parse_failure", reason, doc_id, payload)
    res = IngestResult(doc_id)
    res.status, res.reason = "held", reason
    return res, None, False


def _entity_surfaces(env, schema):
    """이 문서가 **판정에 올릴 언급** — table은 entity role 열의 값들이다.

    표기만이 아니라 **그 값이 선 자리**(카테고리·좌표·축값·층)를 함께 낸다(B74 ①).
    예고가 판정과 같은 키로 사전을 보려면 키 재료가 전부 있어야 하고, 그 재료는
    스키마와 레코드에 있다 — **LLM 0**으로 센다.
    """
    fields = (schema or {}).get("fields") or {}
    # 표 행의 소유자(B144 ② — 이름 부모가 그 노드다) · 층을 모르는 스키마는 소유자 없음(지금 그대로)
    from core.build import scope_path
    lay = (schema or {}).get("layer")
    owners = scope_path.table_owners(schema, load_config(lay)) if fields and lay else {}
    out = []
    for rec in env.get("records") or []:
        for f, spec in fields.items():
            if (spec or {}).get("role") != "entity":
                continue
            m = plan_mention(rec, f, fields, owners)
            if m:
                out.append({**m, "at": (rec.get("source_locator"), f), "row": rec})   # 판정 재생의 자리 · 원문(묶음 판정 — B257 ①)
    return out


def _closed_surfaces(env, schema):
    """**닫힌 분류의 표기**(B181 ① — 판정 예고) — 좌표 층 밖 골격을 가리키는 anchor 칸의 값 `[(표기, 카테고리)]` · LLM 0."""
    fields = (schema or {}).get("fields") or {}
    out = []
    for rec in env.get("records") or []:
        for f, spec in fields.items():
            cat = (spec or {}).get("target_category") or COORD_CATEGORY
            v = rec.get(f)
            if (spec or {}).get("role") == "anchor" and cat != COORD_CATEGORY and isinstance(v, str) and v.strip():
                out.append((v.strip(), cat))
    return out


def plan_mention(rec, f, fields, owners):
    """레코드 한 칸의 **판정 재료** — 표기 · 열 · 카테고리 · 좌표 · 축값 · 소유자(B74 ① · B144 ②) · 값이 비었으면 None.
    예고와 등록 관문의 기수(G4L — `core/build/cardinality` · B166)가 같은 재료를 쓴다."""
    from parser.normalizer import null_marker
    spec, v = fields.get(f) or {}, rec.get(f)
    if not (isinstance(v, str) and v.strip()):
        return None
    of = owners.get(f)
    ov = rec.get(of) if of else None
    return {"surface": v.strip(), "field": f, "category": spec.get("category"),
            "target_layer": spec.get("target_layer"),
            # 좌표는 행이 쓰는 것과 같은 순서다 — ref 없으면 group
            "ref": rec.get("process_ref") or rec.get("process_group"),
            "electrode_type": rec.get("electrode_type"),
            **({"owner": {"surface": ov.strip(), "category": fields[of].get("category")}}
               if isinstance(ov, str) and ov.strip() and not null_marker(ov) else {})}


def _plan_hit(b, m, layer):
    """이 언급이 **사전에 이미 있는가** — 판정이 쓰는 키·필터 그대로다 (B74 ①).

    키를 만드는 함수(`build.entity_key`)와 사전을 보는 함수(`matcher.dict_hits`)를
    판정과 **공유한다.** 복제하면 그 순간 예고가 다른 키로 사전을 보고, 비용을
    잘못 말한다 — 고친 결함이 그것이다(허브 실측 열셋째).

    좌표 해소도 판정과 같은 경로(골격 조회 → 하강 → 극성 상속)를 지나되 **쓰지
    않는다**: 미해소 좌표는 `defer` 자루로 받아 버린다(예고가 큐를 만들지 않는다).
    """
    r = plan_resolve(b, m)
    return bool(r and r[0])


def plan_resolve(b, m, settle=None, detail=False):
    """한 값의 **판정 없는 해소** — `(판정 없이 붙는 후보, 조회 키, home 층)` · 판정에 오르지 않는 값(표기 · 카테고리 없음 · 좌표
    없는 스코프 개체)이면 None. 예고(`_plan_hit`) · 등록 관문의 기수(G4L — `core/build/cardinality` · B166) · 묶음 판정의 모으기
    (`batch_judge` — `detail`이면 판정 재료 dict · `settle`이 판정 없는 소유자를 단계 1의 표로 푼다 — B257 ①)가 같은 길이다."""
    surface, category = m.get("surface"), m.get("category")
    if not surface or not category:
        return None
    lay = b.home_of(category)       # 판정과 같은 자리 — home (B90 ②)
    sink = []                       # 예고는 큐를 만들지 않는다 — 버리는 자루다
    from parser.normalizer import coord_refs
    _rs = coord_refs(m.get("ref"))                            # 주 좌표는 하나일 때만 (B125 ④)
    ref_id, ref_g = (b.resolve_anchor(_rs[0] if len(_rs) == 1 else None, COORD_CATEGORY, "(예고)",
                                      defer=sink)
                     if m.get("ref") else (None, None))
    parent = ref_g.get(ref_id)["canonical"] if ref_id else None
    if ref_id is None and loop._scoped_category(category, lay, b):
        return None                 # 좌표 없는 스코프 개체는 판정에 오르지 않는다
    eb = b.for_layer(lay)
    # **표 행의 소유자 → 이름 부모**(B144 ② — 판정과 같은 함수 `scope_path.owner_parent`): 소유자는 판정 없이 잰다 — 사전 · 경로
    # 호환이 답하면 그 노드 · 아니면 새로 설 이름(소유자 키)이 부모다(예고는 노드를 만들지 않는다)
    from core.build import scope_path
    from core.build.naming import name_parent
    owner, o = None, m.get("owner")
    if o and parent:
        hit, okey = _plan_key(b, o["surface"], o["category"], ref_id, ref_g, parent)[:2]
        owner = (hit[0]["id"], b.for_layer(b.home_of(o["category"])).g) if hit else None
        if owner is None and settle is not None:
            owner, okey = settle(o["category"], okey, parent, b.home_of(o["category"]))
        parent = (scope_path.owner_parent(eb.cfg, category, owner, parent) if owner
                  else name_parent(category, okey, parent, eb.cfg))
    hits, key, pre, place, scoped = _plan_key(b, surface, category, ref_id, ref_g, parent, owner=owner)
    if detail:
        return {"pre": pre, "key": key, "layer": lay, "eb": eb, "parent": parent, "place": place, "scoped": scoped,
                "coord": (ref_id, ref_g), "owner": owner}
    return hits, key, lay


def _plan_key(b, surface, category, ref_id, ref_g, parent, owner=None):
    """예고 한 값 — `(판정 없이 붙는 후보, 조회 키, 관문의 답, 자리, 이름 규칙)` · 판정과 같은 키(`entity_key`) · 같은 관문
    (`matcher.gated` · B142)."""
    from core.build import scope_path
    from core.build.build import entity_key
    lay = b.home_of(category)
    eb = b.for_layer(lay)
    key, scoped, _sc = entity_key(surface, category, eb.cfg, parent_canonical=parent)
    place = scope_path.place(eb, category, (ref_id, ref_g), owner, surface, parent)
    pre = matcher.gated(key, category, lay, eb.g, b.dict, scoped=scoped, parent=parent, cfg=eb.cfg, place=place)
    return pre[0], key, pre, place, scoped


def decision_plan(mentions, refs, layer, closed=()):
    """**판정 예고** — 부르기 전에 몇 번 부를지 센다 (B72 ② · B74 ① · B22의 정신).

    다섯을 센다: ①판정에 올라가는 **값의 수**(행 × entity 열) ②문서 내 중복을 제외한
    표기 종수 ③그중 **사전이 이미 아는 것**(값 단위 — 판정과 같은 키) ④골격 밖 좌표(좌표 층의 골격으로 — B177 ②)
    ⑤닫힌 분류 판단의 상한(B181 ① — `closed` `[(표기, 카테고리)]` 중 사전이 그 카테고리 골격 노드로 답하지 않는 표기 종수 ·
    같은 표기는 문서에 한 번 묻는다).

    **상한은 사전에 없는 판정 키의 종수다**(B209 ④ — 옛 판 ① − ③은 같은 표기의 반복 · 관문으로 끝을 세어 몇 배 컸다): 같은
    판정 키(같은 공정 줄기의 같은 표기)는 첫 판단 뒤 사전 히트다(같은 표기라도 부모 좌표가 다르면 다른 키 — 다른 노드다). 사전 히트는 `match`가 exact로 끊으므로 호출이 없고, 그
    수를 **판정과 같은 함수로** 세기 때문에 뺄 수 있다(B74 ① — 구판은 원 표기로
    세어 「31종」이라 하고 판정은 0이었다). 처음 인입은 사전이 **도는 중에** 차므로
    예고가 덜 세고, 그때도 상한은 실제를 덮는다(덜 세면 상한이 커진다).

    사전·그래프만 읽는다 — **LLM 0**이고, 큐도 만들지 않는다.
    """
    from core.dictionary import Dictionary
    from core.state.ids import norm
    from core.build.build import Builder
    dic = Dictionary.open()
    g = open_graph(layer)
    b = Builder(g, load_config(layer), None, "(판정예고)", layer)
    kinds, hits, vals, ask = [], 0, 0, set()
    for m in mentions:
        if isinstance(m, str):
            m = {"surface": m}
        s = m.get("surface")
        if not s:
            continue
        vals += 1
        n = norm(s)
        if n not in kinds:
            kinds.append(n)
        r = plan_resolve(b, m, detail=True)
        if r and r["pre"][0]:
            hits += 1
        elif r:                     # 묻는 단위는 판정 키(B209 ④) · 묶음은 (카테고리 · 부모 범위 · 층)마다(B257 ①)
            ask.add((m.get("category"), r["parent"], r["layer"], norm(r["key"])))
    from parser.normalizer import coord_refs
    from core.state.bootstrap import coord_layer
    from core.state.status import is_skeleton
    # 좌표 골격은 좌표 층에만 있다(문서 3 §3.6 공정은 한 벌) — 문서 층이 아니라 좌표 층에서 잰다(B177 ② · 값 셈은 home 층 그대로)
    cg = g if layer == coord_layer() else open_graph(coord_layer())
    out_of_list = []
    for r in [x for v in refs for x in coord_refs(v)]:        # 공정은 목록 (B125 ④)
        n = norm(r)
        if n in out_of_list:
            continue
        if not [nid for nid in dic.lookup(r)
                if nid in cg.nodes and is_skeleton(cg.get(nid))]:
            out_of_list.append(n)
    from parser.namefold import key as _fold
    closed_ask, hgs = set(), {}
    for s, cat in closed:
        if cat not in hgs:
            hgs[cat] = open_graph(b.home_of(cat)) if b.home_of(cat) != layer else g
        hg = hgs[cat]
        if not [nid for nid in dic.lookup(s) if (hg.get(nid) or {}).get("category") == cat
                and is_skeleton(hg.get(nid))]:
            closed_ask.add((cat, _fold(s)))
    from core.state import knobs
    size, scopes = max(1, int(knobs.get("judge_batch_size"))), Counter(k[:3] for k in ask)
    batches, across = sum(-(-n // size) for n in scopes.values()), sum(1 for n in scopes.values() if n > size)
    return {"단계": "판정예고", "값_수": vals, "표기_종수": len(kinds), "사전_히트": hits,
            "언급": len(ask), "묶음": batches, "묶음사이": across, "예상_호출": batches + across,
            "목록밖_좌표": len(out_of_list), "닫힌_분류": len(closed_ask)}


def doc_queue_summary(doc_id, new_only=False):
    """이 문서가 남긴 큐 — `{kind: (건수, 행수)}` (B72 ② — 집계 단위가 곧 화면이다).

    `new_only`면 **이번 실행이 만든 것만**(B99 ⑤ — 이전 실행이 남긴 것은 결과표가 따로 센다)."""
    out = {}
    seen = {_qkey(x) for x in _RUN["q0"]} if new_only else set()
    for x in store.read(store.QUEUE, []):
        if x.get("doc_id") != doc_id or (new_only and _qkey(x) in seen):
            continue
        n, rows = out.get(x["kind"], (0, 0))
        out[x["kind"]] = (n + 1, rows + int((x.get("payload") or {}).get("rows", 1)))
    return out


class Stopped(Exception):
    """**사람이 판정 도중 멈췄다** (B75 ③ — `--step-every`).

    진행 콜백이 던지고 `run_document`가 받는다. 계약은 `--step`의 `q`와 같다:
    **그 문서는 그래프·사전·큐·청크 쓰기 0**(문서 시작 전 판 — 그 밖의 예외와 같은 손 · B110 ③)이고
    **인입 기록(문서 대장)과 체크포인트(`parsed/`·`extract/`)는 남는다** — 다시 치면 추출 재사용(LLM 0)으로
    구축만 가고 청크는 그때 다시 선다. 부분 쓰기를 남기면 다음 인입이 「반쯤 들어간 문서」 위에 쌓인다.
    """


class StepStop(Stopped):
    """**`--step` 관문에서 멈췄다** (B97 ④ — 산문의 추출 예고 · 추출 뒤 관문).

    `Stopped`와 같은 되돌림이고, 결과에 `step_stop`이 붙는다 — 화면은 실패가 아니라
    「사람이 멈췄다」로 적는다(표 문서의 관문 1~3과 같은 처분).
    """


#: 판정까지의 멈춤 사유(결과의 `reason`)
EXTRACT_STOP = "판정까지 — 그래프 · 사전 · 큐 · 청크 · 문서 대장 쓰기 0 · 체크포인트 · 판정 대장 중간 저장은 남는다"


class ExtractStop(Stopped):
    """**판정까지**(B155 ① · B167 ① — `--extract-only`) — 추출(렌즈면 층마다 전부) · 판정(구축)까지 가고 저장 직전에 멈춘다.

    `Stopped`와 같은 되돌림이되 **문서 대장도 시작 전으로**(사람의 멈춤과 다른 점 — 보려고 넣은 문서는 넣은 문서가 아니다) ·
    남는 것은 체크포인트(`parsed/` · 추출 · 목차 노드화)와 판정 대장 중간 저장(`ledger.HOLD` — 대장 전부) — 확정은 같은 줄을
    플래그 없이(추출 재사용 · 판정 재생 LLM 0 · 근거가 바뀐 값만 다시)."""


def run_document(path_or_env, layer=None, *, allow_duplicate=False,
                 routing=None, notice=None, extract_only=False):
    env = path_or_env
    doc_id, doc_type = env["doc_id"], env["doc_type"]

    kind = env.get("payload_kind")
    if kind == "table":
        from core.build.table import seen_env
        env = seen_env(env)                                   # 맥락 표지 → 이 행이 쓰는 값(B265 — 구축의 모든 단계가 같은 값을 본다)
    if kind not in loop.PAYLOAD_KINDS:                        # 닫힌 2값 (B2)
        return _reject(doc_id, f"payload_kind가 닫힌 2값 밖이다 — {kind!r}",
                       {"payload_kind": kind, "doc_type": doc_type})
    schema = load_schema(doc_type)
    if schema is None and layer is None:                 # 미등록 doc_type (B3)
        return _reject(doc_id, f"미등록 doc_type '{doc_type}' — 구축 모드 대상이다",
                       {"doc_type": doc_type, "source_path": env.get("source_path")})
    layer = layer or schema["layer"]
    cfg = load_config(layer)

    # **문서 하나가 되돌림의 단위다**(B109 ② — 실측: 인입 검사의 쓰기(청크 · 문서 대장 · 재인입의 회수 저장)가
    # 경계 밖이었고, 저장 뒤 끝 요약에서 멈추면 큐 · 청크만 옛 판으로 돌았다). 시작 전 판을 잡고, 저장이
    # 끝나면 표지를 세운다 — 그 앞의 멈춤은 시작 전으로 · 그 뒤는 끝난 문서다.
    t0 = _start(doc_id)
    _RUN["committed"] = False
    from core.build import ledger as _lg
    from core.state.ids import doc_hash as _dh
    _lg.HOLD = _dh(env) if extract_only else None          # 판정까지 — 대장은 중간 저장으로(B167 ①)
    try:
        with store.queue_batch(keep=lambda: _RUN.get("committed")):   # 큐는 문서 단위 메모리 판 — 쓰기는 사람 문 · 끝에서(B209 ①)
            res = ingest(env, allow_duplicate=allow_duplicate,   # ①doc_hash ①′회수 ②id ③필드
                         routing=routing)
            if res.status == "held":
                return res, None, False
            graph = open_graph(layer)
            graph.build_begin()
            # 이번 문서가 더한 LLM 별칭은 **문서 실행마다** 새로 센다(B101 ④)
            from core import matcher as _mt
            from core.build import build as _bld
            del _bld.ADDED[:]
            # **판정 재생의 재료**(B106 ②) — 그 문서의 지난 대장을 새 대장이 덮기 **전에** 읽는다
            from core.build import replay as _rp
            _rp.begin(doc_id, _dh(env))                       # 멈춘 실행의 중간 저장도 — 원본이 바뀌었으면 버린다(B165 ③)
            from core.build import also_gate as _ag, polarity as _pol
            _pol.begin(env)                                   # 출처 → 극성(B198 — 값 · 엣지 · 노드의 한정어 · 저장 앞에서 적는다)
            _ag.clear(doc_id)                                 # 앞 실행의 판정 전 판단을 읽지 않는다(B197 ② — 이 문서의 처분 자리가 다시 잰다)
            _RUN.update(also_items=(), outline=None, ledger0=store.read(_lg.name_of(doc_id), None))   # 쓰기 전 멈춤의 되돌림 재료(B197 ④)
            # 인입 검사 뒤의 큐 — 화면의 「이번 실행」 큐 대조(B75 ③ · 되돌림 자리는 시작 전 판 `t0` 하나다)
            _q0 = __import__("copy").deepcopy(store.read(store.QUEUE, []))   # 판 그대로(묶음 안 읽기는 메모리 판 자체 — B209 ①)
            from core.build import gate as _gate
            from core.dictionary import Dictionary as _D
            from core.build import result as _res
            from router import discover as _disc
            _RUN.update(env=env, coord_learn=result_mod.coord_learn(env), q0=_q0,
                        d0={k: list(v) for k, v in _D.open().entries().items()},
                        layers0=_res.layer_counts({lay: open_graph(lay) for lay in _disc()}),
                        rej0=len(store.read(store.GATE_REJECTS, {"rejects": []}).get("rejects") or []),
                        coex0=len(_gate.COEXIST),                 # 반대 방향 공존 — 이 문서 실행이 더한 몫만(B175)
                        shared0=len(_gate.SHARED))                # 다른 층의 같은 엣지에 출처만 더함 — 같은 몫(B180 ②)
            loop.LOWRES.update(n=0, heading=0)
            _mt.reset_stats()                    # 판정 계측은 문서 단위다 (B73 ①)
            _n0 = len(graph.nodes)
            _e0 = len(graph.edges)
            _a0 = sum(1 for n in graph.nodes.values() if n.get("status") == "auto")
            _, metrics, extracted = _build_document(
                env, kind, schema, cfg, layer, graph, doc_id, notice, _n0, _e0, _a0, extract_only)
            BUILT[doc_id] = layer                    # 마무리의 연결 보강 대상 (B115 ④)
            return res, metrics, extracted
    except BaseException as stop:
        # **어떤 이유로 멈춰도 한 손이다**(B99 ② — 일반 예외 · Ctrl-C · 화면 닫힘 B109 ② · 사람·관문의 멈춤 B110 ③
        # · 표·산문·렌즈가 이 경계 하나를 지난다) 저장 전이면 시작 전 판으로 · 저장 뒤면 끝난 문서다. 차이는 하나 —
        # **사람·관문의 멈춤(`Stopped` — 판정 보류 · `--step`)은 인입 기록(문서 대장)을 남긴다**(다시 치면 추출 재사용).
        # 메모리의 그래프는 버린다(다음 호출이 디스크에서 새로 연다 — `open_graph`는 캐시하지 않는다).
        # 체크포인트(`parsed/` · `extract/` · 추출 부분 파일)는 남는다(④).
        if _RUN.get("committed"):
            _LOG.info("저장 뒤 멈춤 — %s: 이 문서는 끝까지 썼다(%s · 되돌리지 않는다)", doc_id, type(stop).__name__)
            raise
        human = isinstance(stop, Stopped)
        _undo(t0, keep_registry=human and not isinstance(stop, ExtractStop))   # 판정까지는 문서 대장도 시작 전으로(B155 ① · B167)
        _LOG.info("되돌림 — %s: 이 문서의 쓰기를 시작 전으로 되돌렸다(%s%s)", doc_id, type(stop).__name__,
                  " — 사람·관문의 멈춤: 인입 기록 · 체크포인트는 남는다" if human else "")
        if not human:
            raise                                   # 실패 줄은 호출부가 낸다(B98 ②)
        res.status, res.reason = "held", str(stop)
        res.step_stop = isinstance(stop, StepStop)
        res.extract_stop = isinstance(stop, ExtractStop)
        return res, None, False
    finally:
        _lg.HOLD = None


def _start(doc_id):
    """문서 시작 전 판 — 되돌림이 돌아갈 자리(B109 ②). 재인입이면 회수(`withdraw`)가 층 그래프를 저장하므로 그것도 ·
    관문 거부 기록도(B167 ① — 판정까지 뒤 확정이 같은 거부를 두 번 적지 않게)."""
    from router import discover as _disc
    reg = store.read(store.DOC_REGISTRY, {})
    return {"queue": store.read(store.QUEUE, []), "chunks": store.read(store.CHUNKS, {"chunks": {}, "describes": []}),
            "registry": reg, "graphs": [open_graph(lay) for lay in _disc()] if doc_id in reg else [],
            "rejects": store.read(store.GATE_REJECTS, None)}


def _undo(t0, keep_registry=False):
    """시작 전 판으로 — 층 그래프(재인입의 회수분) → 문서 대장 → 큐 → 청크. 사전은 저장 전이라 손대지 않는다.
    `keep_registry` — 사람·관문의 멈춤은 인입 기록(문서 대장)을 남긴다(B110 ③ — 다시 치면 추출 재사용 · 판이 같다)."""
    for g in t0["graphs"]:
        g.save()
    if not keep_registry:
        store.write(store.DOC_REGISTRY, t0["registry"])
    store.write(store.QUEUE, t0["queue"])
    store.write(store.CHUNKS, t0["chunks"])
    if t0.get("rejects") is not None:
        store.write(store.GATE_REJECTS, t0["rejects"])
    else:
        store.path(store.GATE_REJECTS).unlink(missing_ok=True)


def _build_document(env, kind, schema, cfg, layer, graph, doc_id,
                    notice, _n0, _e0, _a0, extract_only=False):
    """구축 본체 — 되돌림 경계 **안**이다(B75 ③). 위 함수가 그 경계를 친다 · `extract_only`면 판정(구축) 뒤 저장 직전에
    멈춘다(B167 ① — 표 · 산문 · 렌즈 한 자리)."""
    extracted = False
    builder = None
    if kind == "table":
        ments = _entity_surfaces(env, schema)
        if notice is not None:
            # **판정 전에** 예고한다 — 쓰고 나서 알면 결정할 것이 없다(B22).
            notice(decision_plan(ments, [r.get("process_ref") for r in env.get("records") or []
                                         if r.get("process_ref")], layer, closed=_closed_surfaces(env, schema)))
        prejudge(env, layer, ments)
        builder = table_mod.build_table(env, cfg, schema, graph, defer_save=True)
    else:
        _land_hierarchy(env)
        ch = store.read(store.CHUNKS, {"chunks": {}})["chunks"]
        loc2id = {c["source_locator"]: cid for cid, c in ch.items()
                  if c.get("doc_id") == env["doc_id"]}
        # **렌즈**(B91 ①) — 기본(등록 층 하나)이면 지금 길 그대로 · 아니면 렌즈마다 그 층 어휘로
        from core.state import registry as _registry
        # 렌즈 경로는 등록부에 `lenses`가 **명시됐을 때만**이다 — 없으면 등록 층과 구축 층이
        # 달라도(스키마 층으로 구축) 지금 길 그대로다(체크포인트 이름·재사용 불변).
        _lz = (_registry.lenses_of(env["doc_type"])
               if (_registry.lookup(env["doc_type"]) or {}).get("lenses") else [layer])
        if _lz != [layer]:
            from core.build import lens as lens_mod
            builder, extracted = lens_mod.build_with_lenses(env, _lz, layer, graph, loc2id, notice)
        else:
            vocab = _vocab(cfg)
            from core.build import outline as outline_mod
            ol = outline_mod.run(env, cfg, notice=notice)          # 문서 개요 — 추출 전 한 번 (B115 ①)
            from core.build.also_stage import drop_after, heading_gate
            heading_gate(env, ol, notice, _RUN)                    # 골격 단 — 제목의 판단 · 확정한 공정 (B197 ② · 처분은 [5/8] — B204 ①)
            ck, extracted = extract_mod.extract(env, cfg, loc2id, vocab, notice=notice, outline=ol)
            cands = prose_gate(env, ck, loc2id, layer, notice, cfg=cfg, graph=graph, outline=ol)   # 사람 후보 (B140 ③)
            cands = drop_after(env, cands, loc2id, _RUN)  # 버린 제목 아래 — 추출 뒤 버린다 (B204 ①)
            builder = prose_mod.build_prose(env, cfg, graph, cands, defer_save=True, outline=ol)
    from core.build import also_stage
    if also_stage.pre_write(env, builder, notice, extract_only, _RUN) is False:
        from core.state.ids import doc_hash
        also_stage.hold_ledger(env, builder, _RUN, doc_hash(env))   # 사람이 쓰지 않고 멈췄다 — 판정까지와 같은 끝(B197 ④)
        raise ExtractStop(EXTRACT_STOP)
    if extract_only:
        raise ExtractStop(EXTRACT_STOP)         # 판정까지 — 저장 직전(대장은 `ledger.HOLD`로 중간 저장에 있다 · B167 ①)
    return _finish_build(builder, graph, doc_id, notice, _n0, _e0, _a0, extracted)


def prose_gate(env, ck, loc2id, layer, notice, lens=None, *, cfg=None, graph=None, outline=None):
    """산문의 **판정 예고 = 추출 뒤 관문** (B97 ④) — 표기는 추출이 끝나야 안다.

    `--step`이면 화면이 여기서 묻고 `False`면 멈춘다(그래프 쓰기 0 · 체크포인트는 완료로
    남아 재실행은 추출 재사용으로 구축만 간다). 렌즈 길도 렌즈마다 같은 함수를 지난다.
    예고에 **사람 후보 판**(B140 ① — 이름 없는 대상 · 읽기만)이 함께 가고 · 돌려주는 것은 구축이 쓸 후보다 — 사람 후보 기록을
    추출 후보에 보탠 것(③ — 알림이 없는 길(재구축 · 배치)에서도 · 체크포인트는 그대로).
    """
    from core.build import human
    if notice is not None:
        _notice_plan(env, ck, loc2id, layer, notice, lens,
                     human.Board(env, ck["candidates"], cfg, graph, layer, loc2id, outline) if cfg is not None else None,
                     outline)
    cands = human.apply(env, ck["candidates"], cfg or {}, loc2id)
    prejudge(env, layer, _prose_mentions(env, cands, loc2id, outline))
    return cands


def prejudge(env, layer, mentions):
    """**구축 전 묶음 판정**(B257 ① — 표 · 산문 · 렌즈 한 자리) — 판정 예고와 같은 언급으로 판정 표를 짓는다(실호출만 · mock 0)."""
    from core.build import batch_judge
    b = Builder(open_graph(layer), load_config(layer), None, env["doc_id"], layer)
    b.doc_coord = env.get("doc_coord")
    return batch_judge.prepare(b, mentions)


def _prose_mentions(env, cands, loc2id, outline=None):
    """산문의 언급 — 개체(소속이 있으면 그 소유자 · 부모가 있으면 그 좌표) · 소속 이름 · 제목 개체 · 판정 예고와 묶음 판정이 같이 쓴다."""
    from core.build import belongs
    from core.state.ids import norm
    by_loc, loc_of, out = {c["source_locator"]: c for c in env.get("chunks") or []}, {cid: loc for loc, cid in loc2id.items()}, []
    for c in cands:
        src = by_loc.get(loc_of.get(c["chunk_id"])) or {}
        at, bmap = src.get("source_locator") or c["chunk_id"], belongs.belongs_of(c)
        base = {"ref": src.get("process_ref"), "electrode_type": src.get("electrode_type"), "row": src}
        for e in c.get("entities") or []:
            bel = bmap.get(norm(e.get("surface") or "")) or {}
            own = {"surface": bel["name"], "category": bel["category"]} if bel.get("name") and bel.get("category") else None
            out += ([{**base, **own, "at": (at, belongs.FIELD)}] if own else []) + [
                {**base, "surface": e.get("surface"), "category": e.get("category"), "at": (at, e.get("category")),
                 **({"owner": own} if own else {}), **({"ref": e["parent"]} if e.get("parent") else {})}]
    by = {h["id"]: h for h in (outline or {}).get("headings") or []}
    from core.build.heading import _first_chunks
    first = _first_chunks(env, outline) if by else {}
    for h in by.values():
        if not h.get("target") or h.get("coord"):
            continue
        up, src = by.get(h.get("parent")), first.get(h["id"]) or {}
        while up is not None and not up.get("target"):
            up = by.get(up.get("parent"))
        t = (up or {}).get("target") or {}
        out.append({"surface": h["target"]["name"], "category": h["target"]["category"], "electrode_type": src.get("electrode_type"),
                    "ref": t["name"] if up and up.get("coord") else src.get("process_ref"), "at": (h["path"], h["target"]["category"]),
                    "row": src, **({"owner": {"surface": t["name"], "category": t["category"]}} if t and not up.get("coord") else {})})
    return out


def _notice_plan(env, ck, loc2id, layer, notice, lens, board, outline=None):
    """추출 뒤 판정 예고 — `False`면 멈춘다(위 `prose_gate`) · 쌍별 예고(B197 ③) · 본문 값의 골격 단 문(B197 ② — 판단은 여기서 한 번)."""
    from core.build import also_stage
    also = also_stage.plan_extra(env, ck["candidates"], loc2id, outline, _RUN)
    plan = decision_plan(_prose_mentions(env, ck["candidates"], loc2id, outline),
                         [c.get("process_ref") for c in env.get("chunks") or [] if c.get("process_ref")], layer)
    if notice({**plan, **also, "추출뒤": True, "렌즈": lens, "사람후보": board}) is False:
        raise StepStop("사람이 멈췄다 — 추출 뒤 판정 예고까지 (그래프 쓰기 0 · 추출 체크포인트는 "
                       "완료로 남는다 — 다시 치면 추출 재사용으로 구축만 간다)")


def _finish_build(builder, graph, doc_id, notice, _n0, _e0, _a0, extracted):
    """구축 말미 — 정합 · 걸침 층 저장 · 사전 저장 · 계측 · 끝 요약(표·산문·렌즈 세 길이 같이 쓴다).

    **순서가 계약이다**(B99 ①): ①이번 실행이 남긴 엣지·큐·사전이 가리키는 노드가 있는가(없으면
    `[결함]` — 아무것도 저장하지 않고 되돌림) ②그래프 저장(걸침 층 → 문서 층) ③사전 저장.
    사전을 먼저 쓰면 그래프 저장이 실패했을 때 사전이 없는 노드를 가리킨다.
    """
    from core import matcher as _mt
    from core.build import coord_scan, human as human_mod, replay as _rp
    # **좌표 쌍 대조**(B105 ③④) — 표·산문·렌즈 세 길이 여기 한 자리 · 좌표 단계 화면과 같은 함수 · 같은 입력
    coord_scan.enqueue(_RUN.get("env") or {}, builder)
    _check_integrity(builder, doc_id)
    for other in builder.graphs():          # 걸침 층에 쓴 것도 저장된다 (D3)
        if other is not graph:
            other.save()
    metrics = graph.build_end()
    builder.flush()                          # 사전은 그래프 **뒤**에 (B99 ①)
    _RUN["committed"] = True                 # 저장이 끝났다 — 이 뒤의 멈춤은 끝난 문서다(B109 ②)
    res = _result(builder, doc_id)
    if notice is not None:
        # **층별 합**(B99 ⑤ — 노드는 카테고리의 home에 산다) · 큐는 **이번 실행이 만든 것**
        dn, de, da = result_mod.totals(res)
        notice({"단계": "끝", "doc_id": doc_id, "노드": dn, "엣지": de, "auto": da,
                "저해상도": loop.LOWRES["n"], "제목폴백": loop.LOWRES["heading"], "총_노드": metrics.get("nodes"),
                "그림 조각": sum(1 for r in (_RUN.get("env") or {}).get("records") or [] if r.get("image_ref")),   # 표의 그림 조각(B259 ⑤)
                "연결": ledger_mod.link_counts(builder.ledger.rows if builder.ledger else []),   # 연결 표지(B196 ④)
                "판정": dict(_mt.STATS), "큐": doc_queue_summary(doc_id, new_only=True),
                "충돌": result_mod.conflicts(doc_id, _RUN["q0"]),                     # 값 충돌 (노드, 칸) 한 줄(B209 ③)
                "재생": dict(_rp.DOC), "결과": res, "맞춤": _reconcile(builder, doc_id, res),
                "사람": human_mod.summary(builder.ledger.rows if builder.ledger else [], doc_id)})   # 사람 후보 (B140 ③)
    return None, metrics, extracted


def _result(builder, doc_id):
    """문서 끝 결과(B99 ⑤) — 층별 증감 · 이번/이전 큐 · 관문 버림 · LLM 지점별 — 대장에 붙인다."""
    from core.build import gate
    from core.llm import gateway
    from router import discover
    mine = {g.layer: g for g in builder.graphs()}
    world = {lay: mine.get(lay) or open_graph(lay) for lay in set(discover()) | set(mine)}
    after = result_mod.layer_counts(world)
    coex = [x for x in gate.COEXIST[_RUN.get("coex0", 0):] if x.get("doc_id") == doc_id]   # 반대 방향 공존(B175)
    shared = [x for x in gate.SHARED[_RUN.get("shared0", 0):] if x.get("doc_id") == doc_id]   # 같은 엣지 한 벌(B180 ②)
    seen = {_qkey(x) for x in _RUN["q0"]}
    q = [x for x in store.read(store.QUEUE, []) if x.get("doc_id") == doc_id]
    rej = (store.read(store.GATE_REJECTS, {"rejects": []}).get("rejects") or [])[_RUN.get("rej0", 0):]
    table = gateway.usage_table(doc_id)          # 끝 표 — 갈래별(B139 ⑤ · 게이트웨이 누계 그대로 · 부른 것이 없으면 키도 없다)
    res = result_mod.collect(doc_id, builder.ledger.rows if builder.ledger else [],
                             _RUN.get("layers0") or {}, after,
                             [x for x in q if _qkey(x) not in seen],
                             [x for x in q if _qkey(x) in seen],
                             [x for x in rej if x.get("doc_id") == doc_id],
                             gateway.usage_by(doc_id),
                             extra={"LLM 별칭": len(_build_added()),
                                    **({"LLM 갈래": table} if table else {}),
                                    "좌표 학습": _RUN.get("coord_learn") or {},
                                    **({"반대 방향 공존": coex} if coex else {}),       # 있을 때만(없으면 대장 바이트 그대로)
                                    **({"같은 엣지 출처만": shared} if shared else {}),
                                    # 붙은 곳 끝 요약(B102 ⑦) — 대장 · 봉투 · 그래프에서(새 판정 0)
                                    **result_mod.landing(builder.ledger.rows if builder.ledger else [],
                                                         _RUN.get("env") or {}, world, doc_id)})
    ledger_mod.attach_result(doc_id, res)
    return res


def _reconcile(builder, doc_id, res):
    """문서 끝 맞춤표(B112 ①) — 화면에만 간다(저장 0 · 장부의 투영). 그 실행의 사실: 추출 부름/재사용 ·
    층 전 수 · 이번/이전 큐."""
    from core.build import extract as _ex, reconcile
    from router import discover
    mine = {g.layer: g for g in builder.graphs()}
    world = {lay: mine.get(lay) or open_graph(lay) for lay in set(discover()) | set(mine)}
    seen = {_qkey(x) for x in _RUN["q0"]}
    q = [x for x in store.read(store.QUEUE, []) if x.get("doc_id") == doc_id]
    run = {"청크": {k[1]: v for k, v in _ex.RUN.items() if k[0] == doc_id},
           "층 전": _RUN.get("layers0") or {},
           "큐 이번": [x for x in q if _qkey(x) not in seen], "큐 이전": [x for x in q if _qkey(x) in seen]}
    return reconcile.for_build(doc_id, builder.ledger.rows if builder.ledger else [], res,
                               _RUN.get("env") or {}, world, run)


def _build_added():
    from core.build import build as _bld
    return _bld.ADDED


#: 구축 시작의 스냅샷 — 정합 검사가 「이번 실행이 남긴 것」만 가린다(`run_document`가 채운다).
_RUN = {"q0": [], "d0": {}}


def _check_integrity(builder, doc_id):
    """**이번 실행이 남긴** 엣지·큐·사전이 가리키는 노드가 그래프(이 빌드 + 디스크의 다른 층)에 있나.

    어긋나면 `[결함]`을 던진다 — `run_document`의 경계가 큐·청크를 되돌리고 그래프·사전은 저장되지
    않는다. 지난 실행이 남긴 어긋남은 여기서 보지 않는다(`doctor` 정합 줄 · `ops tidy`의 몫).
    """
    from core.state import integrity
    from router import discover
    mine = {g.layer: g for g in builder.graphs()}
    disk = {lay: open_graph(lay) for lay in set(discover()) | set(mine)}
    known = set()
    for lay, g in disk.items():
        known |= set((mine.get(lay) or g).nodes)
    old_e = {lay: {(e.get("src"), e.get("rel"), e.get("dst")) for e in g.edges}
             for lay, g in disk.items()}
    new_e = {lay: [e for e in g.edges if (e.get("src"), e.get("rel"), e.get("dst"))
                   not in old_e.get(lay, set())] for lay, g in mine.items()}
    seen = {_qkey(x) for x in _RUN["q0"]}
    new_q = [x for x in store.read(store.QUEUE, []) if _qkey(x) not in seen]
    d0 = _RUN["d0"]
    new_d = {k: [i for i in v if i not in (d0.get(k) or ())]
             for k, v in builder.dict.entries().items()}
    found = integrity.missing_refs(known, queue=new_q, dict_entries=new_d, edges_by_layer=new_e)
    nq, nd, ne = integrity.count(found)
    if nq or nd or ne:
        raise RuntimeError(
            f"[결함] 정합 — {doc_id}: 그래프에 없는 노드를 가리키는 큐 {nq} · 사전 표기 {nd} · "
            f"끝점 없는 엣지 {ne} — 아무것도 저장하지 않고 되돌린다 "
            f"(층 이름·한 번만 열기 — core/build/entry.py::_check_integrity)")


def _qkey(item):
    import json as _json
    return _json.dumps(item, sort_keys=True, ensure_ascii=False, default=str)


def _land_hierarchy(env):
    """분할 판정의 두 표시를 **큐로 착지시킨다** (문서 4 §4.7-3 · [정정] 46).

    `hierarchy_unresolved`는 닫힌 19종에 자리가 있는데 **enqueue하는 코드가 어디에도
    없었다** — 파서가 `ParseResult.failures`로 말하면 그것은 화면에 한 번 찍히고
    사라졌고, 「아무것도 조용히 버리지 않는다」(§4.7-2)가 이 경로에서만 공문이었다.

    한 kind에 두 경우가 실리므로 payload의 `case`가 가른다 — 처방이 다르다:

    **`case`는 닫힌 두 값이다**([정정] 48 ①) — 처방이 **반대**라 갈라야 한다.
    한 kind에 뭉쳐 두면 사람이 큐 화면에서 무엇을 해야 할지 모른다.

    | case | 무슨 일 | 사람이 할 일 |
    |---|---|---|
    | `flat_fallback` | 계층 신호 0건이거나 레벨 비단조 — **계층을 못 세웠다** | 문서·지도를 본다 |
    | `size_out_of_band` | 계층은 세웠고 레벨도 골랐는데 **크기가 목표 구간 밖** | 레벨을 얕게/깊게 옮긴다 |

    `size_out_of_band`는 **판단 재료 넷**을 싣는다: 고른 레벨 · 그 레벨의 평균
    행수 · 목표 구간 · 어느 쪽으로 벗어났나(`short`/`long`). **`side`는 박지 않고
    앞 둘에서 파생한다** — 박아 두면 짧은 쪽 처방(레벨을 얕게)이 긴 쪽 문서에도
    나가고, 그 오류는 화면만 보아서는 드러나지 않는다.

    **새 kind를 만들지 않는다**(문서 1 G7 — 닫힌 19종). **자동으로 지도 패스(LLM)로
    넘기지 않는다**([정정] 46) — 넘기면 인입마다 비용이 조용히 붙는다.

    문서당 case별 1건이다 — 청크마다 달면 세밀한 목차 하나가 큐를 통째로 채운다.
    """
    doc_id = env["doc_id"]
    cases = {
        "flat_fallback": ("계층을 세우지 못해 통째로 실었다 — 문서·지도를 보고 "
                          "분할 방법을 사람이 정한다",
                          lambda m: m.get("hierarchy_unresolved")),
        "size_out_of_band": ("분할 레벨은 골랐으나 청크 크기가 목표 구간 밖이다 — "
                             "최근접 레벨로 실었다. 레벨을 옮길지는 사람이 정한다",
                             lambda m: m.get("split_level_out_of_range")),
    }
    for case, (reason, hit) in cases.items():
        got = [c for c in env.get("chunks") or [] if hit(c.get("meta") or {})]
        if not got:
            continue
        metas = [c.get("meta") or {} for c in got]
        payload = {
            "case": case,
            "doc_id": doc_id,
            "chunks": len(got),
            "locators": [c.get("source_locator") for c in got][:10],
            "frames": sorted({m["frame"] for m in metas if m.get("frame")}),
            "reasons": sorted({m["unresolved_reason"] for m in metas
                               if m.get("unresolved_reason")}),
        }
        if case == "size_out_of_band":
            payload.update(_band_material(metas))
        store.enqueue("hierarchy_unresolved", reason, doc_id, payload)


def _band_material(metas):
    """`size_out_of_band`의 판단 재료 넷 ([정정] 48 ①).

    **`side`는 파생값이다** — 평균이 하한 미만이면 `short`(레벨을 얕게 = 더 묶는다),
    상한 초과면 `long`(레벨을 깊게 = 더 쪼갠다). 처방이 반대이므로 한쪽으로 박히면
    큐 화면이 절반의 문서에 틀린 처방을 낸다.

    한 문서가 여러 프레임을 가지면 레벨이 갈릴 수 있다 — **목록으로 싣고**
    평균은 그중 구간에서 가장 멀리 벗어난 값을 대표로 쓴다(가장 급한 것이 머리에
    오는 편이 사람에게 낫다).
    """
    band = next((m["split_level_band"] for m in metas if m.get("split_level_band")),
                None)
    levels = sorted({m["split_level"] for m in metas
                     if m.get("split_level") is not None})
    avgs = [m["split_level_avg_rows"] for m in metas
            if m.get("split_level_avg_rows") is not None]
    out = {"chosen_level": levels[0] if len(levels) == 1 else (levels or None),
           "chosen_avg_rows": None, "target_band": band, "side": None}
    if not (band and avgs):
        return out
    lo, hi = band
    avg = max(avgs, key=lambda a: max(lo - a, a - hi))     # 가장 멀리 벗어난 값
    out["chosen_avg_rows"] = avg
    out["side"] = "short" if avg < lo else ("long" if avg > hi else None)
    return out


def skeleton_closed_list(layer):
    """골격 닫힌 목록 — **스냅샷 파일이 정본**이다(D-11). 파서와 같은 실물을 본다.

    파일이 없으면(부트스트랩 전) 빈 목록이다 — 그래프로 몰래 폴백하지 않는다.
    폴백하면 "둘이 같은 실물을 본다"가 조용히 깨지고 그것이 곧 이 파일의 존재 이유다.
    """
    return (store.read(store.SKELETON_LIST, {}).get(layer) or {}).get("nodes", [])


def _vocab(cfg):
    """USE_MOCK 문형 폴백이 쓸 표면형→카테고리 표 — **골격 닫힌 목록 스냅샷만** 읽는다.

    구판은 사전과 **현재 그래프 상태**를 어휘로 넘겼다. 그러면 추출이 "지금까지 무엇이
    인입됐나"에 의존해 **문서 인입 순서에 따라 그래프가 달라지고**(실측 정순 66 · 역순 65),
    체크포인트가 그 우연을 영구히 동결한다 — 추출 계약 규약 1이 노드 id 참조를 금지한
    이유가 정확히 이 메커니즘이고, 표면형 어휘라는 뒷문으로 같은 의존이 성립해 있었다.
    재현성 3입력(adapter/prompt/config_version)에 기록되지 않는 네 번째 입력이기도 하다.

    골격(`status="seed"`)은 부트스트랩이 인입 **전에** 세우고 인입이 바꾸지 않으므로
    순서 무관이다. 좌표 닫힌 목록 = 골격 전 노드이며(A11-6 · D-45), 그 실물이
    **`data/skeleton_closed_list.json` 스냅샷**이다(D-11 확정 — P1이 실물화).
    G6.5에서는 파일이 없어 그래프의 seed 노드를 직독했는데, 그러면 파서와 에이전트가
    **다른 실물**을 보게 된다 — 파서는 이 레포의 그래프를 읽지 않기 때문이다(D-9).
    """
    from core.state.ids import norm
    v = {}
    for n in skeleton_closed_list(cfg["layer"]):
        for s in [n["canonical"]] + list(n.get("aliases") or []):
            v[norm(s)] = n["category"]
    return {k: c for k, c in v.items() if k and c}
