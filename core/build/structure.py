# -*- coding: utf-8 -*-
"""칸 2.4·2.5 — **문서 구조** — 계층 사다리(문서당 1) → 목차(코드 — 모든 시트에 같게) → 시트 확인(시트당 1) (B119 ① · B132).

**최종 판단은 LLM이고 사람이 그 위다 · 코드는 재료 · 적용 · 검사**(사용자 2026-10-20 — 「룰은 LLM에 정보를 주고 LLM이 판단」):

  · 재료(파서 — 판정 0): 줄 = 행 전체 · 시작 열 · 들여쓰기 깊이 · 꼴 서명 · 서수 · 빈 행 뒤 · 보조 표시(`parser.struct_rule.labels`)
  · **계층 사다리**(지점 ⑪ · 태그 `structure` · 지시문 `prompts/2.4_ladder.md` · 문서당 한 번 — `core/build/ladder.py`): 단마다 서명 · 역할 + 번호 없는 제목의
    규칙 · 입력은 앞부분의 골격 보기 · 서명 통계 · 코드 사다리 — **줄 전문 0** · 실패 · mock 힌트 없음이면 **코드 사다리**(`rules`와 같은 길)
  · **목차**(파서 — `parser/ladder.apply`): 사다리 + 이어짐 · 다시 시작 + 들여쓰기 깊이 → 제목 줄마다 부모 · 역할 · 이름 + **판단 필요**
    넷(코드가 정하지 않고 표시)
  · **시트 확인**(지점 ⑪ · 시트당 한 번): 골격 보기 → 판단 필요 행마다 답 + 고침(B126 여섯 동사 · `structure_edit.apply_edits` 검사) +
    사다리 고침(문서 규칙 — 그 문서의 뒤 시트에도)

방식은 둘(사내 손잡이 `structure_mode`): **`ladder`(기본)** · `rules`(LLM 0 — 코드 사다리 · 시트 확인 0). 옛 값 `edit` · `llm`은 폐기 —
`knobs.json`에 있으면 운영 관문이 바꿀 값을 말하며 멈춘다(`core/state/knobs.RETIRED`). 보존 = 구조 지도 보존 파일 `work/struct_maps/<doc_id>.json`의
`structure[<시트>]`와 문서의 사다리(`structure["@사다리"]`) — 같은 이름표 · 같은 판이면 LLM 0 · 재구축이 재생한다.
**층을 모른다**(B148 ① — 사용자 확정 2026-10-26 「메타는 범용 조건에서 쓴 문서」): 입력에 층 카테고리 · 정의문 · 층 힌트 0 · 출력에 카테고리
0(목차 나무 · 청크 경계 · 제목마다 역할 · 이름) · 보존분의 판은 지시문 판 · 방식만(층 config를 바꿔도 구조는 다시 묻지 않는다) — 카테고리는
그래프 단계의 **목차 노드화**(`core/build/outline.py`)가 층마다 정한다. 역할은 닫힌 시스템 어휘(파서 계약)가 말한다.
"""
from __future__ import annotations

import json

from core.llm import gateway
from core.state import log, store
from parser.struct_rule import FRAME_ROW, ROLES, UNIT_ROLES

_LOG = log.get(__name__)

#: 지시문 이름(`prompts/2.4_ladder.md` — 사다리 · 시트 확인 · 판이 보존분의 판이다 · 개요 · 덱은 `3.3_outline.md`) · 호출 태그(지점 ⑪ —
#: `gateway.CALL_TAGS`)
PROMPT, TAG = "ladder", "structure"
#: 제목 목록(개요 — 슬라이드 · 쪽 제목) 한 줄의 글자 상한(사내 손잡이 `structure_line_chars` · 구조 호출은 골격 보기라 쓰지 않는다)
LINE_CHARS = 300
#: 덱 구조 한 호출에 싣는 양(어림 토큰 — 사내 손잡이 `structure_call_tokens` · 덱이 쓴다)
CALL_TOKENS = 40000
#: **구조 방식**(B132 ⑧ — 사내 손잡이 `structure_mode`): `ladder`(기본 — 사다리 · 시트 확인) · `rules`(코드 사다리 · LLM 0)
MODE = "ladder"
MODES = ("rules", "ladder", "tree")
#: `tree`(B232 — 시험 운행 · 새 길 `core/build/sheet_tree`)는 `--split-only`에서만 — 인입이 `TRIAL`을 켠다 · 확정은 문서의 `@tree` 자리 ·
#: `CHOSEN`은 인입 `--structure`가 고른 방식(옵션이 손잡이를 이긴다)
TRIAL, TREE_KEY, CHOSEN = False, "@tree", None
TREE_ONLY = "[구조] --structure tree는 시험 운행이라 --split-only와만 — 그래프에 쓰지 않는다"


def chosen():
    """이번 실행의 구조 방식 — 인입 `--structure` · 없으면 손잡이 `structure_mode`(B232 ①)."""
    from core.state import knobs
    return CHOSEN or knobs.get("structure_mode")
#: 보존분의 문서 사다리 자리(시트 이름과 겹치지 않는 열쇠)
LADDER_KEY = "@사다리"

# ---------------------------------------------------------------- 판
def key():
    """보존분 재사용의 판 — 지시문 판 · 방식만(층 config 판 0 — B148 ① · 층 config를 바꿔도 구조는 다시 묻지 않는다)."""
    from core.build.extract import prompt_version
    return {"prompt_version": prompt_version(PROMPT), "mode": MODE}   # 방식을 바꾸면 다시 묻는다 (B126 ①)


# ---------------------------------------------------------------- 문서 사다리 (문서당 한 번)
#: 이 프로세스의 문서 사다리 `{doc_id: {base, ladder, code, source, calls, failed, dropped, counts}}` — 시트 함수가 읽는다
DOCL = {}


def _ladder(doc_id, frames, live, ctx):
    """문서 사다리 — LLM(실호출) · 힌트(mock) · 코드 사다리(`rules` · 실패 · 힌트 없음) · 사다리 고침(문서 규칙)은 그 위에."""
    from core.build import ladder as LA
    from parser import ladder as PL
    code = PL.code(frames)
    counts = PL.doc_counts(frames)
    built = {n: PL.apply(labs, code, counts) for n, labs in frames.items()}
    raw, src, calls, failed, dropped = None, "코드", 0, None, []
    u0 = gateway.usage_total()
    if MODE == "ladder":
        if live:
            gateway.require(TAG)                    # 부르기 직전의 관문(설정 없음 = 명시적 실패 · 조립은 막지 않는다)
            calls = 1
            try:
                raw = LA.ask_ladder(frames, built, code, ctx, doc_state(doc_id)["hints"])
            except gateway.GatewayError as e:
                store.append_defect(f"{doc_id}: 계층 사다리 호출 실패 — {e} → 코드 사다리")
                failed = f"{type(e).__name__}: {str(e)[:120]}"
        else:
            raw = LA.hint_ladder(doc_id)
    usage = {**LA.spent(u0), "calls": calls}             # 사다리 갈래의 사용량 (B137 ⑦)
    lad = None
    if raw is not None:
        lad, dropped = LA.check_ladder(doc_id, raw, frames)
        src = ("LLM" if live else "힌트") if lad else "코드(답 버림)"
    elif MODE == "ladder":
        src = "코드(호출 실패)" if failed else ("코드(힌트 없음)" if not live else "코드")
    base = {**(lad or code), "by": src}
    return {"base": base, "code": code, "source": src, "calls": calls, "failed": failed, "dropped": dropped,
            "counts": counts, "usage": usage}


def ladder_now(doc_id):
    """그 문서의 지금 사다리 — 바탕 사다리 + 사다리 고침(확정 기록의 문서 규칙 + 이 프로세스의 구조 확인 · 위에서 아래로)."""
    from core.build import ladder as LA
    d = DOCL.get(doc_id) or {}
    rules = doc_state(doc_id)["rules"]
    return LA.fix_ladder(d.get("base"), rules) if rules else d.get("base")


#: 답을 적용한 나무가 앞과 같을 때 다시 묻는 말(B222 ③ — 힌트를 「못 함」으로 본다)
NO_CHANGE = "앞 답을 적용한 나무가 앞과 같다 — 힌트를 못 함으로 본다: 행을 짚어 tree(줄마다 부모)로 다시"


def _tree(heads):
    return sorted((h["row"], h.get("parent"), h.get("role"), h.get("name")) for h in heads or [])


def _settle(doc_id, frame, labs, d, built, st, out, hints, before, replay=False, span=None, prior=None):
    """시트 확인 답 → 검사 · 적용 → 구조(B222 ③ — 처음 답 · 다시 묻기가 같은 함수) · `before`(앞 나무)가 있고 적용한 나무가 같으면
    `same` — 힌트 처리 줄은 바뀐 것 없음 · 답에 `tree`가 있으면 **그 나무가 제목 전부**(B225 ① — 초안은 단서 · `span`이면 그 구간만
    `prior`(앞 나무) 위에 바꾸고 답의 `tree`를 시트 전부로 고쳐 싣는다 — 재생이 같은 나무)."""
    from core.build import ladder as LA
    from core.build import structure_edit as SE
    from parser import ladder as PL
    from parser.toc import rank_of
    ladder, draft = st["ladder"], st["toc0"]
    out, shaped = LA.shape(doc_id, "시트 확인", out, frame)   # 꼴이 어긋난 답 · 칸은 버린다 — 사다리 목차 그대로 (B134 ②)
    out = LA.same_rows(out or {"answers": [], "edits": [], "rules": []}, labs, built["headings"])   # 같은 꼴 같은 단 = 행 고침
    have = set(d["counts"]) | {x["sig"] for x in labs if x.get("sig")} | set(rank_of(ladder))
    conv = [LA.row_rule(x, labs, ladder) for x in out.get("rules") or []]   # 행 번호 규칙 → 서명 (B216 ③)
    pre = [{**x, "버림": w} for x, (_y, w) in zip(out.get("rules") or [], conv) if w]
    for x in pre:
        store.append_defect(f"{doc_id}: 사다리 고침 버림 — {x['버림']} (시트 '{frame}')")
    mine, rbad = LA.check_rules(doc_id, frame, [y for y, w in conv if not w and y.get("shape")]
                                + LA.group_rules(built["needs"], out.get("answers"), labs), have)   # 같은 꼴 답 = 규칙 (B139 ③)
    rbad = pre + rbad
    if mine:                                            # 사다리 고침 — 문서 규칙(뒤 시트에도) · 이 시트는 고친 사다리로 다시 세운다
        add_doc_rules(doc_id, mine, under=replay)       # 앞 답의 규칙은 사람 명령의 규칙 아래 (B216 ①)
        ladder = ladder_now(doc_id)
        asked, built = built["needs"], PL.apply(labs, ladder, d["counts"])
        now = {n["row"] for n in built["needs"]}
        built["needs"] += [n for n in asked if n.get("rows") and n["row"] not in now]   # 물은 같은 꼴 묶음은 답과 함께 남는다
    tree = [x for x in out.get("tree") or [] if isinstance(x, dict)]
    if tree:                                            # LLM이 나무를 정한다 — 판단 필요 답 · 행 고침 대신 (B225 ①)
        base, tbad = LA.tree_heads(labs, prior if span and prior else built["headings"], tree, span)
        edits, missing, stray = [], [], []
    else:
        edits, missing, stray = LA.answers_to_edits(doc_id, frame, built["headings"], [] if out.get("as_draft") else built["needs"],
                                                    out.get("answers"))      # 「초안 그대로」 — 판단 필요는 코드 자리 그대로 (B218 ②)
        base, tbad = built["headings"], []
    up, ubad = LA.upper_edits(labs, base, out)              # 머리 · 무시 · 상위 절 · 나눔 (B218 ②)
    heads, joins, took, bad = SE.apply_edits(doc_id, frame, labs, base,
                                             {"edits": up + edits + list(out.get("edits") or []), "headings": []})
    bad = ubad + tbad + bad
    if tree:                                            # 판단 필요는 검사에 걸린 줄만(앞 자리 그대로) — 초안의 물음은 나무가 답했다
        built["needs"] = [{"row": b["row"], "kind": "ⓒ", "tag": "나무 버림", "why": f"LLM 나무 버림 — {b['버림']}"}
                                           for b in tbad if isinstance(b.get("row"), int)]
    if tree and span:                                   # 구간 답 — 재생이 같은 나무를 세우게 시트 전부의 나무로
        out = {**out, "tree": [{"row": h["row"], "parent": h.get("parent"), "cut": bool(h.get("cut")), "why": "구간 합침"}
                               for h in heads if h["row"] != 0]}
    same = before is not None and _tree(heads) == _tree(before)
    if hints:                                           # 힌트마다 처리 줄 — 적용 결과로 (B216 ② · 바뀐 것 없음 B222 ③)
        out = {**out, "hint_status": LA.hint_lines(hints, out, conv, took, bad, mine, rbad, same)}
    _LOG.info("시트 확인 %s · %s — 판단 필요 %d · 답 빠짐 %d · 고침 %d · 버림 %d", doc_id, frame, len(built["needs"]),
              len(missing), len(took), len(bad))
    return {**st, "headings": heads, "toc0": draft, "needs": built["needs"], "ladder": ladder,
            "joins": joins, "edits": took, "line_edits": len(out.get("edits") or []),
            "edits_dropped": bad, "answer": out, "missing": missing, "stray": stray,
            "rules": LA.rule_counts(labs, heads, mine), "rules_dropped": rbad, "changed": LA.changed(draft, heads),
            "doc_hints": list(hints or []), "same": same, **({"shape_dropped": shaped} if shaped else {})}


# ---------------------------------------------------------------- 주입 함수
def structurer():
    """파서에 내려보낼 **문서 구조 함수** `fn(doc_id, frame, labels)` + `fn.prepare(doc_id, frames)`(문서 사다리 — 시트보다 먼저 한 번).

    `fn.key()`가 보존분의 판이다 · 돌려주는 것은 검사가 끝난 구조(제목 · 판단 필요 · 사다리 · 시트 확인의 답) · 층 인자 0(B148 ①)."""
    live = not gateway.use_mock()
    tree = chosen() == "tree"
    if tree and not TRIAL:
        raise SystemExit(f"{TREE_ONLY}\n  ▶ python run.py ingest-file <문서> --split-only --step --structure tree")   # [상태]

    def prepare(doc_id, frames, ctx=None):
        DOCL[doc_id] = _ladder(doc_id, frames, live, ctx)
        return DOCL[doc_id]

    def adopt(doc_id, kept):
        DOCL[doc_id] = {**kept, "calls": 0, "source": f"{kept.get('source') or '코드'} · 재사용",
                        "usage": {"calls": 0, "prompt": 0, "completion": 0, "total": 0}}
        return DOCL[doc_id]

    def fn(doc_id, frame, labs, ctx=None, hints=None, prev=None, mode=None, answer=None, replay=False, span=None):
        from core.build import ladder as LA
        from parser import ladder as PL
        if hints is None:
            hints = doc_state(doc_id)["hints"] or None    # 힌트는 문서 규칙 — 그 문서의 모든 시트에 (B130 ④)
        if doc_id not in DOCL:
            prepare(doc_id, {frame: labs}, ctx)           # 사다리를 먼저 세우지 않은 부르기(한 프레임 문서 · 고리) — 이 프레임으로
        d = DOCL[doc_id]
        ladder = ladder_now(doc_id)
        built = PL.apply(labs, ladder, d["counts"])
        draft = built["headings"]                           # 초안 — 시트 확인이 바꾼 줄을 이것과 견준다 (B137 ⑥⑦)
        st = {"headings": draft, "toc0": draft, "needs": built["needs"], "ladder": ladder,
              "ladder_source": d["source"],
              "mode": mode or MODE, "calls": 0, "source": "code", **gateway.prompt_stamp(PROMPT),   # 판 · 문면 해시 (B135 ③)
              **({"hints": list(hints)} if hints else {})}
        if (mode or MODE) == "rules":
            return {**st, "doc_hints": list(hints or [])}
        failed = None
        u0 = gateway.usage_total()
        once = (lambda why: LA.ask_check(frame, labs, built, ladder, ctx, hints, prev, why, span)) if live else \
            (lambda _why: LA.hint_check(doc_id, frame, labs, built["headings"], built["needs"]))

        redo = []

        def asked(ask):
            """시트 확인 한 번 + 힌트 처리가 빠지면 한 번 다시(B216 ② — 그래도 빠진 힌트는 「답 없음」)."""
            got = ask(None)
            gap = LA.hint_gap(got, hints) if got is not None and hints else []
            if gap:
                redo.append(gap)
                store.append_defect(f"{doc_id}: 시트 확인 — 힌트 처리 빠짐 {gap}(시트 '{frame}') → 한 번 다시 묻는다")
                st["calls"] += int(live)
                again = ask(f"hint_status에 힌트 {gap}이 없다 — 힌트마다 한 번씩")
                got = again if again is not None else got
            return got
        if replay:                                            # 앞 답으로 다시 세운다(B216 ① — 사람 명령의 규칙 뒤 · LLM 0)
            out = answer
            if out is None:
                return {**st, "doc_hints": list(hints or [])}
            st["source"] = "live" if live else "hint"
        elif live:
            gateway.require(TAG)
            st.update(calls=1, source="live")
            try:
                out = asked(once)
            except gateway.GatewayError as e:
                store.append_defect(f"{doc_id}: 시트 확인 호출 실패 — 시트 '{frame}' — {e} → 사다리 목차 그대로")
                out, failed = {"answers": [], "edits": [], "rules": []}, f"{type(e).__name__}: {str(e)[:120]}"
        else:
            out = asked(once)
            if out is None:
                return {**st, "doc_hints": list(hints or [])}     # 판정 없음 — 사다리 목차 그대로(판단 필요는 남는다)
            st["source"] = "hint"
        st["usage"] = {**LA.spent(u0), "calls": st["calls"]}      # 시트 확인 갈래의 사용량 (B137 ⑦)
        before = (prev or {}).get("headings") if hints and not replay and not failed else None
        prior = (prev or {}).get("headings")
        res = _settle(doc_id, frame, labs, d, built, st, out, hints, before, replay, span, prior)
        if res.pop("same") and not redo:                      # 답이 나무를 바꾸지 않았다 — 힌트를 「못 함」으로 보고 한 번 다시(B222 ③ · 다시 묻기는 한 번)
            store.append_defect(f"{doc_id}: 시트 확인 — 답을 적용한 나무가 앞과 같다(시트 '{frame}') → 한 번 다시 묻는다")
            st["calls"] += int(live)
            try:
                again = once(NO_CHANGE)
            except gateway.GatewayError:
                again = None
            if again is not None:
                res = _settle(doc_id, frame, labs, d, PL.apply(labs, ladder_now(doc_id), d["counts"]), st, again, hints, before,
                              span=span, prior=prior)
                res.pop("same")
            st["usage"] = {**LA.spent(u0), "calls": st["calls"]}
            res["usage"] = st["usage"]
        return {**res, **({"failed": failed} if failed else {})}
    fn.key = key
    fn.drift = lambda rec: gateway.prompt_drift(PROMPT, rec)     # 보존분을 다시 쓸 때 — 판 그대로 · 문면만 바뀜 한 줄 (B135 ③)
    fn.takes_ctx = True
    fn.doc_state = doc_state
    fn.prepare = prepare
    fn.adopt = adopt
    fn.ladder_of = lambda doc_id: ladder_now(doc_id) if doc_id in DOCL else None
    fn.edit = _replay                                          # 사람 명령의 재생 (B216 ① — 파서는 core를 모른다 · 주입)
    fn.tree = _tree_sheet if tree else None                # 새 길 갈래 (B232 — 구조 훅이 사다리 · 보존분 · 후처리 없이 부른다)
    return fn


def _tree_sheet(doc_id, frame, labs, seen, probe=False):
    """새 길 한 시트(B232) — `tree` 확정(같은 이름표 · 그 시트 힌트 없음)이면 재생(LLM 0) · 아니면 `sheet_tree.ingest`(앞 시트 참고는
    `seen` 가운데 실행을 시작할 때 `tree` 확정이던 시트만) · `probe`면 재생 · 재사용인가만(구조 예고의 셈 — B234 ④ · LLM 0)."""
    from core.build import sheet_tree as STT
    from parser.struct_rule import labels_hash
    conf = confirmed_of(doc_id).get(TREE_KEY) or {}
    c = conf.get(frame)
    if c and c.get("labels") == labels_hash(labs) and not STT.hints_of(doc_id, frame):
        return True if probe else {**c, "source": "confirmed", "calls": 0, "confirmed": True}
    ref = STT.REF0.setdefault(doc_id, conf)              # 참고는 실행을 시작할 때의 확정 — 고리 안 확정은 다른 시트를 다시 부르지 않는다
    return STT.ingest(doc_id, frame, labs, [(f, l, STT.result_of(ref[f]["tree"]["result"])) for f, l in seen
                                            if f in ref and ref[f].get("labels") == labels_hash(l)], probe=probe)


def _replay(doc_id, frame, labs, heads, joins, verbs):
    from core.build import structure_edit as SE
    return SE.replay(doc_id, frame, labs, heads, joins, verbs)[:2]


# ---------------------------------------------------------------- 문서 규칙 (B130 ④ — 힌트는 문서 규칙 · 사다리 고침으로 되말한다)
#: 이 프로세스의 구조 확인에서 받은 문서 힌트 · 사다리 고침 `{doc_id: {hints, rules}}` — 확정 기록이 문서 힌트로 남긴다
DOC = {}
RULE_KEYS = ("shape", "role", "parent_shape", "scope", "said")       # 옛 규칙의 `category`는 읽지 않는다 (B148 ①)


def _rule_key(x):
    """규칙 하나의 자리 — 꼴 전부는 서명마다 · 첫 서수 목록은 (서명, 부모 서명)마다(B137 ⑤)."""
    from core.build import ladder as LA
    return (x.get("shape"), x.get("parent_shape")) if LA.scope_of(x) == LA.SE_SCOPES[1] else x.get("shape")


def _keep(x):
    """규칙 한 줄의 남기는 칸 — 같은 단 규칙만 상대 서명(`same_as` — B216 ③)을 더 든다."""
    return {**{k: x.get(k) for k in RULE_KEYS}, **({"same_as": x["same_as"]} if x.get("same_as") else {})}


def _merge_rules(old, new):
    """자리마다 하나 — 뒤의 규칙이 이긴다(같은 서명을 다시 말했다)."""
    out = {_rule_key(x): _keep(x) for x in old or []}
    for x in new or []:
        out[_rule_key(x)] = _keep(x)
    return list(out.values())


def doc_state(doc_id):
    """그 문서의 문서 힌트 · 사다리 고침 — 확정 기록(목차 판이 같은 것) + 이 프로세스의 구조 확인 · 위에서 아래로."""
    from parser.toc import TOC_VERSION
    hints, rules = [], []
    for v in (_confirmed_all().get(doc_id) or {}).values():
        if v.get("toc") == TOC_VERSION:
            hints += [h for h in v.get("doc_hints") or [] if h not in hints]
            rules = _merge_rules(rules, v.get("doc_rules"))
    now = DOC.get(doc_id) or {}
    hints += [h for h in now.get("hints") or [] if h not in hints]
    return {"hints": hints, "rules": _merge_rules(rules, now.get("rules"))}


def add_doc_hint(doc_id, text):
    DOC.setdefault(doc_id, {"hints": [], "rules": []})["hints"].append(text)


def add_doc_rules(doc_id, rules, under=False):
    doc = DOC.setdefault(doc_id, {"hints": [], "rules": []})
    if under:                                             # 아래로 — 이미 있는 자리는 그대로(차례도 · 다시 세운 사다리가 같다)
        have = {_rule_key(x) for x in doc.get("rules") or []}
        rules = [x for x in rules or [] if _rule_key(x) not in have]
    doc["rules"] = _merge_rules(doc.get("rules"), rules)


# ---------------------------------------------------------------- 확정 기록 (B126 ③ — 등록 단 · 사람 판단 · 재생성 불가)
def confirmed_path():
    from core import paths
    return paths.registry("structure_confirmed.json")


def _confirmed_all():
    p = confirmed_path()
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


#: 구조 확인 고리에서 **비켜 둔 확정 시트** `{(doc_id, 시트)}`(B127 ③ — 확정한 시트에 사람이 다시 힌트를 줬다 · 그 고리 동안만 ·
#: `c`면 새 확정이 기록을 덮고 `q`면 옛 기록 그대로)
SUSPENDED = set()


def confirmed_of(doc_id):
    """그 문서의 확정 시트 `{시트: {labels, mode, headings, joins, hints, prompt_version, by, at}}` — 파서가 데이터로 받는다
    (비켜 둔 시트는 뺀다)."""
    return {f: v for f, v in (_confirmed_all().get(doc_id) or {}).items() if (doc_id, f) not in SUSPENDED}


def confirm(doc_id, frame, st, hints=None):
    """시트 하나 확정 — 최종 나무 · 붙임 · 준 힌트 · 방식 · 판 · 이름표 해시(원자 쓰기) · 재구축 · 재인입이 그대로 재생(LLM 0).
    목차 규칙 판(`toc`) · LLM 답(고침 목록 · 이해한 규칙) · 문서 힌트 · 문서 규칙도 남긴다(B130 ⑤ — 판이 다른 옛 확정도 재생하고 표지만 · B222 ④ ·
    다시 힌트로 열면 앞 출력이 앞 판단 전체다)."""
    from datetime import datetime, timezone
    from core import paths
    from parser.toc import TOC_VERSION
    doc = doc_state(doc_id)
    d = _confirmed_all()
    if st.get("mode") == "tree":                          # 새 길 확정 — 방식 칸 · 문서의 `@tree` 자리(지금 길은 시트 이름으로만 읽는다 · B232)
        d.setdefault(doc_id, {}).setdefault(TREE_KEY, {})[frame] = {
            "labels": st.get("labels"), "mode": "tree", "headings": st.get("headings") or [], "joins": st.get("joins") or [],
            "hints": list(hints or []), "prompt_version": st.get("prompt_version"), "tree": st.get("tree"), "by": "사람",
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    else:
        d.setdefault(doc_id, {})[frame] = {
            "labels": st.get("labels"), "mode": st.get("mode"), "headings": st.get("headings") or [],
            "joins": st.get("joins") or [], "chunks": st.get("chunks") or [], "hints": list(hints or st.get("hints") or []),
            "prompt_version": st.get("prompt_version"), "toc": TOC_VERSION, "answer": st.get("answer"),
            "rules": st.get("rules") or [], "doc_hints": doc["hints"], "doc_rules": doc["rules"], "ladder": st.get("ladder"),
            "ladder_base": (DOCL.get(doc_id) or {}).get("base") or st.get("ladder"),
            "by": "사람",
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    p = confirmed_path()
    paths.ensure(p)
    store.atomic_write_bytes(p, (json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def reask(doc_id, frame, labs, src_path, *, hints=None, prev=None, mode=None, ctx=None, answer=None, replay=False, span=None):
    """구조 확인의 고리(B126 ③) — 그 시트를 같은 방식(또는 `mode`)으로 다시 부르고(앞 출력 + 힌트 전부) 구조 보존분의 그 시트
    자리에 둔다 → 다시 파싱이 그것을 쓴다(LLM 0). 돌려주는 것은 새 구조 또는 None."""
    from parser import struct_map
    from parser.struct_rule import labels_hash
    fn = structurer()
    st = fn(doc_id, frame, labs, ctx=ctx, hints=hints, prev=prev, mode=mode, answer=answer, replay=replay, span=span)
    if not st or st.get("skip"):
        return st
    src = struct_map.source_hash(src_path)
    kept = struct_map.load_kept(doc_id, src) or {}
    s = dict(kept.get("structure") or {})
    s[frame] = {**st, "labels": labels_hash(labs), "key": fn.key()}
    struct_map.keep(doc_id, {**kept, "doc_id": doc_id, "structure": s}, src)
    return st


def recheck(doc_id, frames, src_path):
    """사람 명령의 규칙 뒤 **앞 답으로 다시 세운다**(B216 ① — LLM 0) — 확정 재생이 아닌 시트(비켜 둔 시트 포함)를 그 시트의 앞 답 위에
    지금 사다리로 다시 세워 구조 보존분에 둔다 → 다시 파싱이 그것을 쓴다. `frames`는 구조 셈의 시트 칸."""
    for f, fr in frames.items():
        if not fr.get("confirmed") or (doc_id, f) in SUSPENDED:
            reask(doc_id, f, fr.get("labels") or [], src_path, answer=fr.get("answer"), replay=True)


# ---------------------------------------------------------------- 사람의 고침 (B119 ③ — 등록 단 · 재생성 불가)
def fixes_path():
    from core import paths
    return paths.registry("structure_fixes.json")


def _fixes_all():
    p = fixes_path()
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


#: **옛 고침 기록의 역할 이름**(B119 판 — 다섯) → 지금 역할(B124 ③ — 셋 · 층 중립). 읽을 때 옮긴다(재구축 재생 그대로 · 이 표 밖에서
#: 옛 이름을 읽는 곳은 없다).
_LEGACY_ROLES = {"설비": "대상", "유닛": "대상", "항목": "대상", "사양 묶음": "묶음"}


def _migrated(fx):
    return {**fx, "role": _LEGACY_ROLES.get(fx.get("role"), fx.get("role"))} if isinstance(fx, dict) else fx


def fixes_of(doc_id):
    """그 문서의 고침 `{시트: {행: {role, name}}}` — 파서가 데이터로 받는다(구조 위에 덮는다) · 옛 역할 이름은 옮겨 읽는다 · 옛 기록의
    `category`는 읽지 않는다(B148 ①)."""
    return {fr: {int(r): _migrated(fx) for r, fx in rows.items()}
            for fr, rows in (_fixes_all().get(doc_id) or {}).items()}


def merge_fix(old, cmd):
    """고침 기록 한 줄에 명령 하나를 얹는다(동사째 — B216 ①) — `what`은 그 줄의 동사들 · 제목 뺌은 붙임 밖의 동사를 · 제목 더함은 제목
    뺌을 · 역할과 대상은 서로를 지운다 · 옛 `{role, name}` 줄은 동사째로 옮긴다(본문이면 제목 뺌)."""
    from core.build.structure_edit import WHATS
    from parser.struct_rule import BODY
    fx = {k: v for k, v in (old or {}).items() if k not in ("by", "at")}
    if fx and not fx.get("what"):
        fx = {"what": ["제목 뺌"]} if fx.get("role") == BODY else {
            "what": ["제목 더함", "대상" if fx.get("name") else "역할"], "role": fx.get("role"), "name": fx.get("name")}
    w = cmd["what"]
    gone = {"제목 뺌": set(WHATS) - {"붙임", "무시", "나눔"}, "제목 더함": {"제목 뺌"}, "역할": {"대상"}, "대상": {"역할"}}.get(w, set())
    fx.update({k: cmd[k] for k in ("parent", "to_row", "role", "name") if k in cmd})
    return {**fx, "what": [v for v in fx.get("what") or [] if v != w and v not in gone] + [w]}


def record_fix(doc_id, frame, row, fix):
    """고침 한 줄 — `registry/structure_fixes.json`(사람 판단 · 원자 쓰기). 같은 줄은 덮는다."""
    from datetime import datetime, timezone
    from core import paths
    d = _fixes_all()
    d.setdefault(doc_id, {}).setdefault(frame, {})[str(row)] = {
        **fix, "by": "사람", "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    p = fixes_path()
    paths.ensure(p)
    store.atomic_write_bytes(p, (json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


# ---------------------------------------------------------------- 약한 구조 신호 · 셈 (화면 · 기록의 재료)
def sibling_clash(fr):
    """**같은 서명 형제의 역할이 다르다**(B124 ② — 약한 구조 신호 · 자동으로 고치지 않는다) — `{서명: [행 …]}`.
    같은 부모 아래 같은 서명의 제목이 둘 이상인데 역할이 갈린 서명만(같은 꼴이 두 깊이에 서는 것은 신호가 아니다 — B137 ①)."""
    sig = {x["row"]: x.get("sig") for x in fr.get("labels") or []}
    fam = {}
    for h in fr.get("headings") or []:
        if sig.get(h["row"]) and h["row"] != FRAME_ROW:
            fam.setdefault((sig[h["row"]], h.get("parent")), []).append(h)
    out = {}
    for (s, _p), hs in fam.items():
        if len(hs) > 1 and len({h.get("role") for h in hs}) > 1:
            out.setdefault(s, []).extend(h["row"] for h in hs)
    return out


def weak(report, pieces=(), coord_in=True):
    """**약한 구조 신호**(B119 ③ — 구현이 센다) — 시트마다 `{시트: [신호 문장]}`(없으면 빈 dict).

    ①대상 0 — 제목이 둘 이상인데 대상 역할이 0(문서의 층에 좌표 층이 있을 때 — `coord_in`) ②판단 필요가 남았다 · 답 빠짐 ③상한에서
    잘린 청크 ④같은 서명 형제의 단 · 역할이 다름 ⑤호출 실패 · 사다리가 코드로 섰다(실호출에서) · 시트 확인 답 꼴 어긋남(B134 ②)."""
    out = {}
    cut = {}
    for c in pieces or []:
        m = c.get("meta") or {}
        if m.get("char_cap_from") or m.get("over_char_cap"):
            cut[m.get("frame")] = cut.get(m.get("frame"), 0) + 1
    for frame, fr in ((report or {}).get("프레임") or {}).items():
        heads = [h for h in fr.get("headings") or [] if h["row"] != FRAME_ROW]
        got = []
        if coord_in and len(heads) >= 2 and not any(h.get("role") in UNIT_ROLES for h in heads):
            got.append(f"대상 0(제목 {len(heads)})")
        if fr.get("needs") and fr.get("mode") != "rules":
            n = len(fr["needs"]) if fr.get("source") == "code" else len(fr.get("missing") or [])
            if n:
                got.append(f"판단 필요 {len(fr['needs'])} · 답 없음 {n}")
        if cut.get(frame):
            got.append(f"글자 상한에서 잘린 청크 {cut[frame]}")
        for k, rows in sibling_clash(fr).items():
            got.append(f"같은 서명 「{k}」 형제 {len(rows)}줄의 역할이 다르다")
        if fr.get("failed"):
            got.append("시트 확인 호출 실패 — 사다리 목차 그대로")
        if fr.get("shape_dropped"):
            got.append(f"시트 확인 답 꼴 어긋남({' · '.join(fr['shape_dropped'])}) — 사다리 목차 그대로")
        size = {x["row"]: len(str(x.get("text") or "")) for x in fr.get("labels") or [] if x["row"] != FRAME_ROW}
        off = sum(n for r, n in size.items() for j in fr.get("joins") or [] if j.get("what") == "무시" and j["from_row"] <= r <= j["to_row"])
        if off * 2 > sum(size.values()) > 0:                  # 무시가 시트 글의 절반을 넘는다 — 멈추지 않는다 (B218 ②)
            got.append(f"무시가 시트 글의 절반을 넘는다({off}/{sum(size.values())}자)")
        if got:
            out[frame] = got
    return out


def _depths(heads):
    depth = {}
    for h in heads:
        p = h.get("parent")
        depth[h["row"]] = depth.get(p, 0) + 1 if p not in (None, FRAME_ROW) else 1
    return depth


def counts(report):
    """구조 끝 줄의 수 — 시트 · 제목 · 역할별 · 호출 · 재사용 · 판단 필요 · 답 빠짐 · 실패 · 사람 고침 · 사다리의 출처."""
    fr = (report or {}).get("프레임") or {}
    heads = [h for f in fr.values() for h in f.get("headings") or [] if h["row"] != FRAME_ROW]
    roles = {}
    for h in heads:
        roles[h.get("role") or "역할 없음"] = roles.get(h.get("role") or "역할 없음", 0) + 1
    return {"시트": len(fr), "제목": len(heads), "역할": roles, "호출": (report or {}).get("호출", 0),
            "재사용": (report or {}).get("재사용", 0), "사다리": (report or {}).get("사다리") or "",
            "판단 필요": sum(len(f.get("needs") or []) for f in fr.values()),
            "답 빠짐": sum(len(f.get("missing") or []) for f in fr.values()),
            "버림": sum(len(f.get("edits_dropped") or []) for f in fr.values()),
            "실패": sum(1 for f in fr.values() if f.get("failed")),
            "고침": sum(int(f.get("fixed") or 0) for f in fr.values()),
            "옛 목차 판": len((report or {}).get("옛 목차 판") or [])}
