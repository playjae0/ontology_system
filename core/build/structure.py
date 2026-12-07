# -*- coding: utf-8 -*-
"""칸 2.4·2.5 — **문서 구조**(엑셀 산문 · Word) — 시트마다 LLM 한 번(`core/build/sheet_tree` · 지시문 `prompts/2.4_sheet_tree.md` · 지점 ⑪
태그 `structure`) · 사람이 그 위다(B232 · B234 · B236 — 옛 문서 사다리 · 시트 확인 · 후처리 · 문서 힌트는 지웠다 · 산문 구조의 유일한 길).

  · 재료(파서 — 판정 0): 줄 = 행 전체 · 시작 열 · 들여쓰기 깊이 · 꼴 서명 · 서수 · 빈 행 뒤 · 보조 표시(`parser.struct_rule.labels`)
  · 판단(시트당 한 번 — 같은 재료 · 판 · 그 시트 힌트면 재사용 기록 · LLM 0) · 첫 판단 때 앞 시트 판단을 참고로 싣는다(열쇠 밖)
  · 사람: 그 시트 힌트(그 시트만 다시) · 명령(비상구 — `registry/structure_fixes.json`) · 확정(`registry/structure_confirmed.json`의 `@tree`)

**층을 모른다**(B148 ① — 입력에 층 카테고리 · 정의문 · 층 힌트 0 · 출력에 카테고리 0) — 카테고리는 그래프 단계의 **목차 노드화**
(`core/build/outline.py`)가 층마다 정한다. 역할은 닫힌 시스템 어휘(파서 계약)가 말한다. 옛 길 확정(시트 이름 자리)은 지우지 않는다 — 그
시트의 첫 새 길 판단에 앞 판단으로 실린다(B236 ③).
"""
from __future__ import annotations

import json

from core.llm import gateway
from core.state import log, store
from parser.struct_rule import FRAME_ROW, UNIT_ROLES

_LOG = log.get(__name__)

#: 호출 태그(지점 ⑪ — `gateway.CALL_TAGS`) · 지시문(판이 재사용 기록의 판이다)
TAG = "structure"
#: 제목 목록(개요 — 슬라이드 · 쪽 제목) 한 줄의 글자 상한(사내 손잡이 `structure_line_chars`)
LINE_CHARS = 300
#: 덱 구조 한 호출에 싣는 양(어림 토큰 — 사내 손잡이 `structure_call_tokens` · 덱이 쓴다)
CALL_TOKENS = 40000
#: 새 길 확정의 자리(문서의 `@tree` — 옛 길 확정은 시트 이름 자리 · 읽기만)
TREE_KEY = "@tree"


def key():
    """구조의 판 — 지시문 판(층 config 판 0 — B148 ①)."""
    from core.build import sheet_tree as STT
    return {"prompt_version": gateway.prompt_version(STT.PROMPT), "mode": "tree"}


# ---------------------------------------------------------------- 주입 함수
def structurer():
    """파서에 내려보낼 **문서 구조 함수** `fn(doc_id, frame, labels, seen, probe=False)`(시트 하나 — `_tree_sheet`) + `fn.prepare(doc_id, frames)`
    (문서의 시트 이름표 — 반복 줄 사실) · `fn.edit`(사람 명령의 재생) · `fn.key()`(판)."""
    from core.build import sheet_tree as STT

    def fn(doc_id, frame, labs, seen=(), probe=False):
        return _tree_sheet(doc_id, frame, labs, seen, probe)
    fn.key = key
    fn.prepare = STT.set_doc
    fn.edit = _replay                                          # 사람 명령의 재생 (B216 ① — 파서는 core를 모른다 · 주입)
    return fn


def _tree_sheet(doc_id, frame, labs, seen=(), probe=False):
    """한 시트 — `@tree` 확정(같은 이름표 · 그 시트 힌트 없음 · 번지기 아님)이면 재생(LLM 0) · 아니면 `sheet_tree.ingest`(앞 판단 —
    사람 확정 > 이번 실행의 앞 시트 LLM · 옛 길 확정은 그 시트의 맨 앞 · 열쇠 밖) · `probe`면 재생 · 재사용인가만(구조 예고의 셈 · LLM 0)."""
    from core.build import sheet_tree as STT
    from parser.struct_rule import labels_hash
    h, spread = labels_hash(labs), (doc_id, frame) in STT.SPREAD
    c = (confirmed_of(doc_id).get(TREE_KEY) or {}).get(frame)
    if c and c.get("labels") == h and not STT.hints_of(doc_id, frame) and not spread:
        if probe:
            return True
        STT.SEEN.setdefault(doc_id, {})[frame] = (labs, STT.result_of(c["tree"]["result"]), STT.BY_HUMAN)
        return {**c, "source": "confirmed", "calls": 0, "confirmed": True}
    old = confirmed_of(doc_id).get(frame)                  # 옛 길 확정(시트 이름 자리) — 같은 이름표면 앞 판단 맨 앞 (B236 ③)
    old = old if old and old.get("labels") == h and old.get("mode") != "tree" else None
    return STT.ingest(doc_id, frame, labs, [] if probe else STT.prev_of(doc_id, frame), probe=probe, again=spread, old=old)


def _replay(doc_id, frame, labs, heads, joins, verbs):
    from core.build import structure_edit as SE
    return SE.replay(doc_id, frame, labs, heads, joins, verbs)[:2]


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


def confirmed_of(doc_id):
    """그 문서의 확정 기록 — 새 길 `@tree` 자리 `{시트: {labels, mode, headings, joins, hints, prompt_version, tree, by, at}}` + 옛 길 확정(시트
    이름 자리 — 읽기만 · 앞 판단의 재료)."""
    return dict(_confirmed_all().get(doc_id) or {})


def confirm(doc_id, frame, st, hints=None):
    """시트 하나 확정 — 문서의 `@tree` 자리에 최종 나무 · 붙임 · 그 시트 힌트 · 판 · 이름표 해시 · 새 길 결과(원자 쓰기) · 재구축 · 재인입이
    그대로 재생(LLM 0) · 옛 길 확정(시트 이름 자리)은 그대로 둔다(B236 ③ — 되돌릴 자료)."""
    from datetime import datetime, timezone
    from core import paths
    d = _confirmed_all()
    d.setdefault(doc_id, {}).setdefault(TREE_KEY, {})[frame] = {
        "labels": st.get("labels"), "mode": "tree", "headings": st.get("headings") or [], "joins": st.get("joins") or [],
        "hints": list(hints or []), "prompt_version": st.get("prompt_version"), "tree": st.get("tree"), "by": "사람",
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    p = confirmed_path()
    paths.ensure(p)
    store.atomic_write_bytes(p, (json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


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

    ①대상 0 — 제목이 둘 이상인데 대상 역할이 0(문서의 층에 좌표 층이 있을 때 — `coord_in`) ②상한에서 잘린 청크 ③같은 서명 형제의 역할이
    다름 ④무시가 시트 글의 절반을 넘는다."""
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
        if cut.get(frame):
            got.append(f"글자 상한에서 잘린 청크 {cut[frame]}")
        for k, rows in sibling_clash(fr).items():
            got.append(f"같은 서명 「{k}」 형제 {len(rows)}줄의 역할이 다르다")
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
    """구조 끝 줄의 수 — 시트 · 제목 · 역할별 · 호출 · 재사용 · 판정 없음(고정 규칙 그대로) · 사람 고침."""
    fr = (report or {}).get("프레임") or {}
    heads = [h for f in fr.values() for h in f.get("headings") or [] if h["row"] != FRAME_ROW]
    roles = {}
    for h in heads:
        roles[h.get("role") or "역할 없음"] = roles.get(h.get("role") or "역할 없음", 0) + 1
    return {"시트": len(fr), "제목": len(heads), "역할": roles, "호출": (report or {}).get("호출", 0),
            "재사용": sum(1 for f in fr.values() if f.get("by") != "판정"),
            "판정 없음": len((report or {}).get("판정 없음") or []),
            "고침": sum(int(f.get("fixed") or 0) for f in fr.values())}
