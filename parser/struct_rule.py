# -*- coding: utf-8 -*-
"""칸 2.6 — **프레임 한 벌 · 문서 구조의 데이터** — 엑셀 · Word 산문의 분할 순서와 구조 역할 어휘 (B88 ② · B119 ①).

    문서 구조(⑪ — 주입되면 시트마다 무조건) → 고정 규칙(번호 군 · 가로병합 · 굵게) → 통째 또는 분할

계층 규칙 선언(⑦ 안의 호출 `struct_rule` — B87 ②)은 B121 ③에서 지웠다 — 고정 규칙으로 안 선 시트는 문서 구조가 세운다.
파일 이름은 그대로 둔다(구조 역할 어휘 · 이름표 · 훅을 읽는 곳이 많다).

**파서는 core를 import하지 않는다** — 모델을 부르는 함수는 주입으로 오고(`structure`),
여기는 그 함수를 감싸 **재사용·검사·셈**만 한다.
"""
from __future__ import annotations

import hashlib
import itertools
import json

from . import ladder as PL
from . import struct_map, toc

def frame_paths(pieces):
    """시트마다 「고정 규칙 / 통째」 — 재료는 조각의 `meta`다(새 계산 0 · 어댑터가 `split_path`로 무엇으로 잘랐는지 말한다)."""
    sheets = {}
    for p in pieces:
        m = p.get("meta") or {}
        fr = m.get("frame")
        if fr and fr not in sheets:
            sheets[fr] = "통째" if m.get("split_path") == "flat" else "고정 규칙"
    return sheets


# ---------------------------------------------------------------- 프레임 한 벌 (B88 ② — 엑셀·Word가 같이 쓴다)
def frame_chunks(name, lines, rows, locator, sep, base_meta, *, structure_fn=None, marks_fn=None, sheet=True,
                 flat_reason="계층 신호 0건 — 통째로 실었다", mats=None, labs=None):
    """프레임(시트·문서 본문) 하나의 글 조각 — **문서 구조**(B119 ① — 주입되면 무조건) → 고정 규칙 → 통째 또는 분할.

    **포맷이 달라도 한 벌이다**(B88 ② — 분할 규칙 두 벌 금지): 어댑터는 줄 목록·판정
    rows · 줄 표시(`marks_fn`)만 댄다. 자르는 것은 `struct_map.split`, 레벨은 `choose_level` —
    구조가 섰으면 **설비 · 유닛 · 사양 묶음 줄 아래에서는 반드시 자른다**(같은 유닛 아래 청크가 전부 경로에 그 유닛을 든다).
    `base_meta`는 포맷의 표시(엑셀의 `content_column` 등)다. `sheet`면 이름표 0행이 시트 이름이다(Word는 없다) · `labs`는 어댑터가
    먼저 만든 이름표(문서 사다리를 시트보다 먼저 세울 때 — 같은 것을 다시 만들지 않는다) · `mats`는 줄의 읽기 재료(B132 ①).
    """
    path, why, info, st = "heading", None, {}, None
    if structure_fn is not None:
        st = structure_fn(name, labs if labs is not None else labels(name, lines, rows, marks_fn() if marks_fn else {}, sheet, mats))
        if st is not None:
            spans = [j for j in st.get("joins") or [] if j.get("what") == "무시"]      # 무시 구간 — 목차 · 청크 밖 (B218 ②)
            kept = [ln for ln in lines if not any(j["from_row"] <= ln[0] <= j["to_row"] for j in spans)]
            lines = kept or lines
            rows, info = structure_rows(lines, st)
            path = PATH_STRUCT
            if st.get("failed"):
                why = f"구조 호출 실패 — 초안 {st['failed'][:120]}"
    joins = [j for j in (st or {}).get("joins") or [] if not j.get("what")]
    parts = [j for j in (st or {}).get("joins") or [] if j.get("what") == "나눔"]
    rows0 = rows
    cut = {h["row"] for h in (st or {}).get("headings") or [] if h.get("cut") and h["row"] != FRAME_ROW} if info else set()
    if cut:                                         # 절이 청크다(LLM `cut` — B225 ③) — 경계는 절 제목 앞만 · 다른 제목은 절 안의 글
        rows = [{**r, "level": 1 if r["row"] in cut else 3} if r.get("heading") else r for r in rows]
    if joins and info:
        rows = _demote_joins(rows, joins)            # 붙임 구간 안쪽 제목은 자르는 자리가 아니다 (B126 ②)
    frame_info = _chain_item(info[FRAME_ROW], name) if info.get(FRAME_ROW) else None
    if not any(r["heading"] for r in rows):
        # **헤딩 0건 — 통째로 낸다.** 빈 산출도, 지어낸 분할도 만들지 않는다.
        meta = {"split_path": "flat", "frame": name, "section_path": name,
                **base_meta, "hierarchy_unresolved": True,
                "unresolved_reason": flat_reason + (f" · {why}" if why else "")}
        if info:
            meta["structure"] = []
        if frame_info:
            meta["structure_frame"] = frame_info
        return [{
            "source_locator": locator(lines[0][0], lines[-1][0]),
            "section": name,
            "text": "\n".join(t for _r, t in lines),
            "meta": meta,
        }]
    if (st or {}).get("mode") == "tree":            # 새 길 — 청크는 계층으로 · 청크 위 제목은 경로로만 (B234 ①)
        return _tree_chunks(name, lines, rows0, info, locator, sep, base_meta, frame_info)
    smap = {"rows": rows}
    stats = struct_map.level_stats(smap, lines)
    pick, reason, oor = (1, "절(LLM)", False) if cut else struct_map.choose_level(stats)   # 목차 위의 크기 구간(B118 — B132 ⑥ 그대로)
    smap.update({"레벨_분포": stats, "분할_레벨": pick,
                 "분할_레벨_사유": reason, "분할_레벨_구간밖": oor})
    text_of = dict(lines)
    out = []
    keep = {n for j in joins for n, _t in lines if j["from_row"] <= n <= j["to_row"]} if joins else None
    keep = {n for n, _t in lines} if cut else keep      # 절은 붙임처럼 — 권장값의 n배까지 한 청크 · 넘으면 형제 줄 앞에서
    # 사람 붙임(구조 확인의 명령 — B216 ①)은 그 범위가 한 청크 — 범위 첫 줄과 끝 다음 줄에서 자른다
    cuts = {r for j in joins if j.get("by") for r in (j["from_row"], next((n for n, _t in lines if n > j["to_row"]), None))}
    cuts |= {r for j in parts for r in [j["from_row"], next((n for n, _t in lines if n > j["to_row"]), None)]
             + [x["row"] for x in rows if x.get("heading") and j["from_row"] < x["row"] <= j["to_row"]]}   # 나눔 — 제목 줄 앞에서 따로
    for c in struct_map.split(smap, lines, locator, sep, heads=bool(info), keep_rows=keep, cuts=cuts,
                              keep_cap=struct_map.CHUNK_MAX_CHARS * CHUNK_OVER if keep else None,
                              keep_split=lambda body: _sibling_parts(body, rows0)):
        hs = c.pop("_heads", None)
        meta = {**(c.get("meta") or {}), "split_path": path, "frame": name, **base_meta,
                "split_level": pick, "section_path": c.get("section") or name}
        if info:
            meta["structure"] = [_chain_item(info.get(r) or {}, text_of[r].strip(), r) for r in hs or []]
        if frame_info:
            meta["structure_frame"] = frame_info
        out.append({**c, "section": c.get("section") or name, "meta": meta})
    return out


# ---------------------------------------------------------------- 문서 구조 (B119 ① — 시트마다 LLM이 무조건)
#: 구조 역할 — **닫힌 셋 · 층 중립**(B124 ③ — 줄의 쓰임만 말한다 · 무엇의 대상인가는 카테고리(층 목록)가 · 층의 말은 층 config
#: `prompts.structure`가 지시문에 덧붙인다): 대상(그 아래 글이 그것의 일부 · 특성을 말한다) · 묶음(한 주인 아래 항목을 묶는
#: 소제목) · 주제(무엇에 대한 글인지 · 대상 없음)
ROLES = ("대상", "묶음", "주제")
#: 대상(이름 · 카테고리)을 갖는 역할 — 그 밖의 역할은 대상이 없다
TARGET_ROLES = ("대상",)
#: 주인 줄 — 약한 구조 신호 「대상 0」이 센다
UNIT_ROLES = ("대상",)
SIG_STRUCT = "구조"
PATH_STRUCT = "structure"
#: 붙임 구간(시트 확인의 고침 `붙임`)이 크기 권장값(`struct_map.CHUNK_MAX_CHARS`)의 몇 배까지 한 청크인가 — 넘는 구간만 형제 줄
#: 앞에서 나눈다(사내 손잡이 `structure_chunk_over` · 창작 기본값 · 자르는 자리의 값이라 구조 보존분에 싣지 않는다)
CHUNK_OVER = 3
#: 이름표의 0행 — 프레임(시트) 이름 그 자체(시트가 대상일 때의 역할 · 대상)
FRAME_ROW = 0
#: 사람이 고친 줄의 「제목 아님」
BODY = "본문"


def heading_name(text, item=None):
    """**골격 이름 제목의 이름 고르기**(B148 ② · B157 ①) — 대상이 될 수 있는 제목(메타 역할이 대상이거나 역할 없음)이면 메타가 단
    이름 · 없으면 제목 글에서 번호 머리를 뗀 것 · 그 밖의 역할이면 None. 목차 노드화의 골격 이름 제목(`core/build/outline.coords`)과
    파싱의 시트명 · 제목 대조(`tagger.coord_from_section`)가 이 함수 하나를 쓴다."""
    from . import sig as SG
    st = item or {}
    if st.get("role") and st["role"] not in TARGET_ROLES:
        return None
    return st.get("name") or SG.strip_head(text) or None


def chain_items(segs, meta, sheet_first=True):
    """제목 사슬 칸마다 메타가 단 구조 — `segs`(제목 글 차례)와 같은 길이의 `{row, text, role, name?}` 또는 None.

    첫 칸이 시트 이름이면 `meta.structure_frame`(시트 자신 · 없으면 None) · 나머지는 `meta.structure`를 글자로 차례대로 맞춘다(접힌
    중복에도 어긋나지 않게 · 못 맞으면 `{role: None, text}`). 구조가 없는 조각(슬라이드 · 쪽 · mock 힌트 없음)은 전부 None.
    목차 트리(`core/build/outline.parts_info`)와 시트명 · 제목 대조가 같은 손이다."""
    m = meta or {}
    if "structure" not in m and "structure_frame" not in m:
        return [None] * len(segs)
    out, items, k = [], list(m.get("structure") or []), 0
    for i, p in enumerate(segs):
        if sheet_first and i == 0 and m.get("sheet") and p == str(m.get("sheet")):
            out.append(m.get("structure_frame") or {"role": None, "text": p})
            continue
        j = next((t for t in range(k, len(items)) if str(items[t].get("text") or "").strip() == p), None)
        if j is None:
            out.append({"role": None, "text": p})
            continue
        out.append(items[j])
        k = j + 1
    return out


def labels(name, lines, rows, marks, sheet=True, mats=None):
    """줄 이름표 — `[{row, text, marks, draft, sig, ord, col, depth, gap, len}]`(줄마다 · `sheet`면 0행 = 시트 이름) (B119 ① · B132 ①②).

    `draft`는 어댑터 판정(코드 목차)의 단(0 = 제목 아님) · `sig` · `ord`는 꼴 서명과 서수(`parser/sig.py` — 판정 아님) · `col`은 시작 열
    (`ci` — 그 번호 · 셀 들여쓰기 `indent`는 0이 아닐 때만 — 첫 번호의 들여쓰기 한 곳만 읽는다 · B195 ③) ·
    `depth`는 **들여쓰기 깊이 하나**(시작 열 · 셀 서식 들여쓰기 · 앞 공백 수를 이 순서로 견준 값 — 시트 안에서 쓰인 값을 작은 것부터
    0 · 1 · 2 …) · `gap`은 빈 행 뒤(어댑터가 뺀 빈 행은 행 번호의 틈으로 남는다) · `len`은 줄 글자 수(시트의 번호 줄은 **번호가 든 칸**의
    글자 수 — 옆 칸의 긴 설명은 단을 정하지 않는다 · B222 ①). `marks[행]`은 어댑터가 채운
    보조 표시(굵게 · 병합 · 크기n · 채움 · 개요n …)다 — 단 신호가 아니다. 글 전체를 싣는다(구조 호출은 골격 보기만 보낸다)."""
    from parser import sig as SG
    mats = mats or {}
    draft = {r["row"]: (r.get("level") or 0) for r in rows if r.get("heading")}
    keys = sorted({(m.get("ci", 0), m.get("indent", 0), m.get("spaces", 0)) for m in mats.values()})
    rank = {k: i for i, k in enumerate(keys)}
    out = [{"row": FRAME_ROW, "text": name, "marks": ["시트"], "draft": 0, "sig": None, "ord": None, "col": None,
            "depth": 0, "gap": False, "len": len(name)}] if sheet else []
    prev = None
    for n, t in lines:
        mk = list(marks.get(n) or [])
        gap = prev is not None and isinstance(n, int) and isinstance(prev, int) and n - prev > 1
        if gap:
            mk.append("빈 줄")
        prev = n
        sg, od = SG.signature(t)
        m = mats.get(n) or {}
        out.append({"row": n, "text": t, "marks": mk, "draft": draft.get(n, 0), "sig": sg, "ord": od,
                    "col": m.get("col"), "depth": rank.get((m.get("ci", 0), m.get("indent", 0), m.get("spaces", 0)), 0),
                    **({"ci": m["ci"]} if "ci" in m else {}), **({"indent": m["indent"]} if m.get("indent") else {}),
                    "gap": gap, "len": len(_cell(t) if sheet and sg else str(t).strip())})
    return out


def _cell(t):
    """시트 줄(칸을 ` | `로 이은 글)의 첫 칸 — 번호가 든 칸."""
    from parser.adapters.basic_prose_xlsx import CELL_SEP
    return str(t).split(CELL_SEP)[0].strip()


def labels_hash(labs):
    raw = json.dumps([(x["row"], x["text"], x["marks"], x["draft"], x.get("depth"), x.get("col")) for x in labs],
                     ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def draft_structure(labs):
    """고정 규칙 초안을 구조의 꼴로 — 역할 없음 · 부모 = 앞의 더 얕은 초안 제목(판정이 없을 때 · 고침의 바탕)."""
    out, stack = [], []
    for x in labs:
        lv = x.get("draft") or 0
        if x["row"] == FRAME_ROW or not lv:
            continue
        while stack and stack[-1][0] >= lv:
            stack.pop()
        out.append({"row": x["row"], "parent": stack[-1][1] if stack else None, "role": None, "name": None})
        stack.append((lv, x["row"]))
    return out


def apply_fixes(st, fixes, labs, edit=None):
    """사람의 고침(등록 단 · `{행: {role, name} | {role: "본문"}}`)을 구조 위에 — 결정적(재구축이 같은 고침을 쓴다).

    옛 고침(동사 칸 없음)이 고칠 수 있는 것은 **역할과 대상 이름**이다(단은 그대로 · 옛 기록의 `category`는 읽지 않는다 — B148 ①) — 제목이
    아니던 줄을 고치면 그 앞 제목의 형제로 선다. **동사째 고침**(`what` 칸 — 구조 확인의 명령 · B216 ①)은 주입된 `edit(제목, 붙임,
    {행: 고침})` → `(제목, 붙임)`이 여섯 동사의 검사 그대로 건다(옛 고침 다음)."""
    if not fixes:
        return st
    st = dict(st or {"headings": draft_structure(labs), "source": "draft"})
    heads = {h["row"]: dict(h) for h in st.get("headings") or []}
    order = [x["row"] for x in labs]
    verbs = {int(k): fx for k, fx in fixes.items() if isinstance(fx, dict) and fx.get("what")}
    for k, fx in fixes.items():
        r = int(k)
        if r not in order or r in verbs:
            continue
        if fx.get("role") == BODY:
            heads.pop(r, None)
            for h in heads.values():
                if h.get("parent") == r:
                    h["parent"] = None
            continue
        if r not in heads:
            prev = [x for x in order[:order.index(r)] if x in heads and x != FRAME_ROW]
            heads[r] = {"row": r, "parent": heads[prev[-1]].get("parent") if prev else None}
        heads[r].update(role=fx.get("role"), name=fx.get("name"), by="사람")
    st["headings"] = [heads[r] for r in order if r in heads]
    st["fixed"] = len(fixes)
    if verbs and callable(edit):
        st["headings"], st["joins"] = edit(st["headings"], st.get("joins") or [], verbs)
    return st


def contiguous(st, labs, lock=()):
    """구조의 부모를 **제목 범위 연속**으로(`toc.contiguous` — 위에서 아래로 한 번) · 이미 닫힌 제목을 부모로 받은 줄은 열린 더미가
    정한 부모로 서고 판단 필요 한 줄(「연속」)을 단다 — 구조 확인 md · 화면 · 청크 경로(`toc_chains`) · 단(`structure_rows`)이 같은 부모를 본다 ·
    `lock`(LLM 나무 · 사람 고침 · 확정의 줄)은 부모를 바꾸지 않고 판단 필요 한 줄만 (B225 ②)."""
    if not st or not st.get("headings"):
        return st
    order = {x["row"]: i for i, x in enumerate(labs)}
    heads = sorted((dict(h) for h in st["headings"]), key=lambda h: order.get(h.get("row"), len(order)))
    fixed, closed = toc.contiguous([h["row"] for h in heads], {h["row"]: h.get("parent") for h in heads}, top=(None, FRAME_ROW))
    if not closed:
        return st
    for h in heads:
        h["parent"] = h.get("parent") if h["row"] in lock else fixed[h["row"]]
    needs = [dict(n) for n in st.get("needs") or []]
    at = {n.get("row"): n for n in needs}
    for r, p, q in closed:
        q = f"{q}행" if q is not None else "맨 위"
        why = (f"연속: {r}행의 부모 {p}행은 이미 닫혔다 — 정한 나무 그대로(연속이면 {q} 아래)" if r in lock else
               f"연속: {r}행의 부모 {p}행은 이미 닫혔다 — 열린 제목 {q} 아래에 섰다")
        if r in at:
            at[r]["why"] = f"{at[r].get('why') or ''} · {why}"
        else:
            needs.append({"row": r, "kind": "ⓒ", "tag": "연속", "why": why})
    return {**st, "headings": heads, "needs": needs}


def structure_rows(lines, st):
    """검사된 구조 → `(rows, info)` — rows는 고정 규칙과 같은 꼴(단 = 부모 사슬의 깊이 · 신호 `구조`) ·
    info는 `{행: {row, parent, role, name, depth}}`(0행 = 시트 자신) · 제목 행은 `parent`도 싣는다(경로는 부모 사슬 — 단 차례가
    아니다)."""
    present = {n for n, _t in lines}
    info, depth = {}, {}
    for h in st.get("headings") or []:
        r, p = h.get("row"), h.get("parent")
        if r == FRAME_ROW:
            info[r] = {**h, "depth": 0}
            continue
        if r not in present:
            continue
        depth[r] = depth.get(p, 0) + 1 if p not in (None, FRAME_ROW) else 1
        info[r] = {**h, "depth": depth[r]}
    rows = [{"row": n, "heading": n in depth, "level": depth.get(n, 0),
             "signal": SIG_STRUCT if n in depth else None,
             **({"parent": info[n].get("parent") if info[n].get("parent") != FRAME_ROW else None} if n in depth else {})}
            for n, _t in lines]
    return rows, info


def _demote_joins(rows, joins):
    """붙임(`[{from_row, to_row}]`) — 구간 첫 줄 뒤의 제목은 자르는 자리에서 뺀다(글은 그 청크 본문에 남는다)."""
    inner = {r["row"] for r in rows for j in joins if j["from_row"] < r["row"] <= j["to_row"]}
    return [{**r, "heading": False, "level": 0} if r["row"] in inner and r.get("heading") else r for r in rows]


def _sibling_parts(body, rows):
    """넘는 구간을 **형제 줄 앞에서만** 나눈다 — 그 구간의 가장 얕은 제목 단의 줄이 형제다 · 형제 덩어리를 권장값까지 이어 붙인다
    (형제 하나의 중간에서는 끊지 않는다 · 글은 그대로 — 제목 줄도 본문에 남는다 · 주인은 그 구간의 주인 그대로)."""
    level = {r["row"]: r["level"] for r in rows if r.get("heading")}
    keep = {n for n, _t in body}
    lv = min((level[n] for n in keep if n in level), default=None)
    blocks, cur = [], []
    for n, t in body:
        if cur and lv is not None and level.get(n) == lv:
            blocks.append(cur)
            cur = []
        cur.append((n, t))
    blocks += [cur] if cur else []
    out, acc = [], []
    for b in blocks:
        if acc and len("\n".join(t for _n, t in acc + b)) > struct_map.CHUNK_MAX_CHARS:
            out.append(acc)
            acc = []
        acc = acc + b
    return out + ([acc] if acc else [])


def _tree_chunks(name, lines, rows, info, locator, sep, base_meta, frame_info):
    """새 길(B234 ① — 방식 tree) 청크 — `cut` 제목 = 그 아래 전부(안쪽 제목 · 안쪽 `cut`은 본문 · 제목 글은 경로) · 머리와 `cut` 제목의
    조상은 **경로로만** · 그 밖의 글은 가장 가까운 경로 제목(없으면 시트) 아래 이어진 덩어리마다 따로 청크 · 머리(첫 제목) 위 글은 시트 청크 ·
    상한(권장 × `CHUNK_OVER`)을 넘으면 코드가 형제 경계에서(`_sibling_parts` — 조각 전부 같은 경로). 글 줄은 정확히 한 청크에."""
    def up(r):                                      # 자기부터 조상까지(가까운 것부터)
        out = []
        while r not in (None, FRAME_ROW) and r in info and r not in out:
            out.append(r)
            r = info[r].get("parent")
        return out
    marked = {r for r, h in info.items() if r != FRAME_ROW and h.get("cut")}
    cut = {r for r in marked if not set(up(r)[1:]) & marked}
    path_only = {r for r, h in info.items() if r != FRAME_ROW and h.get("sig") == PL.TITLE} | {a for c in cut for a in up(c)[1:]}
    keys, owner = [], None
    for n, _t in lines:
        owner, ch = (n if n in info and n != FRAME_ROW else owner), up(n if n in info and n != FRAME_ROW else owner)
        top = next((a for a in reversed(ch) if a in cut), None)
        keys.append(None if n in path_only or n in cut else ("pre", None) if owner is None else (top, top) if top
                    else ("g", next((a for a in ch if a in path_only), None)))
    text_of, chunks = dict(lines), []
    for k, grp in itertools.groupby(zip(keys, lines), key=lambda x: x[0]):
        ls = [ln for _k, ln in grp]
        if k is not None:
            chunks.append({"source_locator": locator(ls[0][0], ls[-1][0]), "section": "", "text": "\n".join(t for _n, t in ls),
                           "meta": {}, "_lines": ls, "_key": k[1]})
    out = []
    for c in struct_map.cap_chars(chunks, {}, locator, {n for n, _t in lines}, struct_map.CHUNK_MAX_CHARS * CHUNK_OVER,
                                  lambda b: _sibling_parts(b, rows)):
        hs = list(reversed(up(c.pop("_key"))))
        for x in ("_row0", "_piece", "_owner"):
            c.pop(x, None)
        sec = sep.join(text_of[r].strip() for r in hs) or name
        out.append({**c, "section": sec, "meta": {**c["meta"], "split_path": PATH_STRUCT, "frame": name, **base_meta, "split_level": 1,
                                                  "section_path": sec, "structure": [_chain_item(info[r], text_of[r].strip(), r) for r in hs],
                                                  **({"structure_frame": frame_info} if frame_info else {})}})
    return out


def _chain_item(h, text, row=None):
    """청크 `meta.structure` 사슬의 한 칸 — 행 · 글 · 역할 · 이름(대상일 때) · 사람 표지(카테고리 0 — B148 ①)."""
    out = {"row": h.get("row", row), "text": text, "role": h.get("role")}
    if h.get("name"):
        out["name"] = h["name"]
    if h.get("by"):
        out["by"] = h["by"]
    return out


def uncategorized(x):
    """사람 기록(확정 시트 — 나무 · 사다리 바탕 · 답 · 규칙)에서 `category` 칸을 걷은 사본(B148 ③ — 기록은 지우지 않고 그 칸을 읽지 않는다 ·
    카테고리는 그래프 단계의 목차 노드화가 층마다 정한다)."""
    if isinstance(x, dict):
        return {k: uncategorized(v) for k, v in x.items() if k != "category"}
    if isinstance(x, list):
        return [uncategorized(v) for v in x]
    return x


def _ladder_key(ask, frames):
    """문서 사다리 보존의 열쇠 — 판 + 시트마다 이름표(문서 힌트는 넣지 않는다 — 힌트는 시트 확인이 사다리 고침으로 되말한다 ·
    사다리를 다시 묻지 않는다 · 문서당 1)."""
    key = ask.key() if callable(getattr(ask, "key", None)) else None
    return {"key": key, "labels": {f: labels_hash(l) for f, l in sorted(frames.items())}}


def structure_hook(ask, doc_id, *, kept=None, made=None, tally=None, fixes=None, skip=(), confirmed=None, ctx=None):
    """어댑터에 건넬 **구조 훅** — `fn.prepare(frames)`(문서 사다리 — 시트보다 먼저 한 번 · B132 ③) + 시트마다 `fn(frame, labels)`.

    `ask(doc_id, frame, labels)` → 검사가 끝난 구조 `{headings: [{row, parent, role, name}], needs, ladder, calls, failed?}`
    또는 None(판정 없음). `ask.key()`가 판(지시문 · config · 방식)을 말한다 · `skip`(`ref` 시트)은 부르지 않는다. 보존분(같은 이름표 ·
    같은 판 · 같은 문서 힌트 · 같은 사다리)이면 그것(호출 0) · 사다리도 문서 단위로 같다(`"@사다리"`). 사람의 고침(`fixes[frame]` —
    등록 단)은 그 위에 덮는다 · **확정 시트**(`confirmed[frame]` — 구조 확인에서 사람이 확정 · B126 ③)는 같은 이름표 · 같은 목차
    판이면 그것이 이긴다(LLM 0) · 실패한 판정은 보존하지 않는다(다음 인입이 다시 묻는다)."""
    kept, fixes = kept or {}, fixes or {}
    tally = tally if tally is not None else {}
    key = ask.key() if callable(getattr(ask, "key", None)) else None
    doc_hints = (ask.doc_state(doc_id).get("hints") or []) if callable(getattr(ask, "doc_state", None)) else []
    LKEY = "@사다리"
    tree, seen = getattr(ask, "tree", None) if callable(getattr(ask, "tree", None)) else None, []   # 새 길 (B232 — 시험 운행)

    def prepare(frames):
        frames = {f: l for f, l in frames.items() if f not in skip}
        if not frames or not callable(getattr(ask, "prepare", None)) or tree:     # 새 길은 문서 사다리 0 (B232 ②)
            return None
        k = _ladder_key(ask, frames)
        hit = kept.get(LKEY)
        conf = [uncategorized((confirmed or {}).get(f) or {}) for f in frames]
        if all(c.get("labels") == labels_hash(frames[f]) and c.get("ladder_base")
               for f, c in zip(frames, conf)):                # 시트 전부 확정 — 확정 기록의 사다리(LLM 0 · 재구축 재생 · 목차 판 무관 B222 ④)
            d = ask.adopt(doc_id, {"base": conf[0]["ladder_base"], "source": "확정", "counts": PL.doc_counts(frames)})
            tally["사다리_길"] = BY_CONFIRMED
        elif hit and hit.get("ladder_key") == k:
            d = ask.adopt(doc_id, hit)
            tally["재사용"] = tally.get("재사용", 0) + 1
            tally["사다리_길"] = BY_KEPT
        else:
            d = ask.prepare(doc_id, frames, ctx) if getattr(ask, "takes_ctx", False) else ask.prepare(doc_id, frames)
            tally["사다리_길"] = BY_ASKED
            tally["호출"] = tally.get("호출", 0) + int(d.get("calls") or 0)
            if made is not None and not d.get("failed"):
                made[LKEY] = {k2: v for k2, v in d.items() if k2 != "calls"} | {"ladder_key": k}
        tally["사다리"] = d.get("source")
        tally["사다리_꼴"] = d.get("base")
        tally["사다리_사용"] = d.get("usage") or {}                 # 사다리 갈래의 사용량 (B137 ⑦)
        return d

    def fn(frame, labs):
        if frame in skip:
            return None
        h = labels_hash(labs)
        hit = kept.get(frame)
        conf = uncategorized((confirmed or {}).get(frame))     # 확정 기록 — 나무 · 역할 · 이름은 그대로 · 카테고리 칸은 읽지 않는다 (B148 ③)
        now = ask.ladder_of(doc_id) if callable(getattr(ask, "ladder_of", None)) else None
        asked = False                                         # 이 실행이 부른 판정인가 — 사용량 줄은 그때만 (B137 ⑦)
        by = BY_ASKED                                         # 판단 길 — 구조 블록이 싣는다 (B146 ①)
        if not tree and conf and conf.get("labels") == h and conf.get("toc") != toc.TOC_VERSION:   # 판이 다른 확정도 그대로 씀 — 사람 확정은 다시 덮지 않는다 (B231 ⑧)
            tally.setdefault("옛 목차 판", []).append(frame)
        if tree:                                              # 새 길 — `tree` 확정만 재생 · 보존분(made) 0 · 후처리 둘 0 (B232 ②)
            st = tree(doc_id, frame, labs, list(seen))
            seen.append((frame, labs))
            by = BY_CONFIRMED if (st or {}).get("confirmed") else BY_KEPT if (st or {}).get("reused") else BY_ASKED
            tally["확정"] = tally.get("확정", 0) + int(by == BY_CONFIRMED)
            tally["호출"] = tally.get("호출", 0) + int((st or {}).get("calls") or 0)
        elif conf and conf.get("labels") == h:
            tally["확정"] = tally.get("확정", 0) + 1
            st = {**conf, "source": "confirmed", "calls": 0, "confirmed": True, "ladder_source": "확정"}
            by = BY_CONFIRMED
        elif (hit and hit.get("labels") == h and hit.get("key") == key
              and (hit.get("doc_hints") or []) == doc_hints and hit.get("ladder") == now):   # 사다리 · 문서 힌트가 바뀌면 다시
            tally["재사용"] = tally.get("재사용", 0) + 1
            st = hit
            by = BY_KEPT
            if callable(getattr(ask, "drift", None)):
                ask.drift(hit)                                # 판 그대로 · 문면만 바뀜이면 한 줄 (B135 ③)
        else:
            st = ask(doc_id, frame, labs, ctx=ctx) if getattr(ask, "takes_ctx", False) else ask(doc_id, frame, labs)
            asked = True
            if st is not None:
                tally["호출"] = tally.get("호출", 0) + int(st.get("calls") or 0)
                st = {**st, "labels": h, "key": key}
                if made is not None and not st.get("failed"):
                    made[frame] = st
        st = apply_fixes(st, fixes.get(frame), labs, edit=(lambda hs, js, vs: ask.edit(doc_id, frame, labs, hs, js, vs))
                         if callable(getattr(ask, "edit", None)) else None)
        lock = {x["row"] for x in labs} if st and (st.get("answer") or {}).get("tree") else set()   # 확정 재생도 답의 나무로
        lock |= {int(k) for k in fixes.get(frame) or {} if str(k).lstrip("-").isdigit()}   # 정한 줄은 규칙이 덮지 않는다 (B225 ②)
        if not tree:                                          # 새 길은 LLM 결과를 코드가 덮지 않는다 — 사람 고침만 (B232 ②)
            st = contiguous(st, labs, lock)                   # 제목 범위는 연속이다 — 받은 구조 · 고침 · 확정 전부 한 자리(B195 ①)
            from parser import struct_lists
            st = struct_lists.apply(st, labs, fixes.get(frame), FRAME_ROW, keep=lock)   # 형제 꼴 일관성 → 본문 목록(B197 ⑤ · 같은 자리)
        if st is not None:
            tally.setdefault("프레임", {})[frame] = {
                "labels": labs, "headings": st.get("headings") or [], "toc0": st.get("toc0") or [],
                "needs": st.get("needs") or [],
                "ladder": st.get("ladder"), "ladder_source": st.get("ladder_source"), "failed": st.get("failed"),
                "shape_dropped": st.get("shape_dropped") or [],
                "source": st.get("source"), "fixed": st.get("fixed", 0), "mode": st.get("mode"),
                "edits": st.get("edits") or [], "edits_dropped": st.get("edits_dropped") or [],
                "joins": st.get("joins") or [], "hints": st.get("hints") or [], "answer": st.get("answer"),
                "missing": st.get("missing") or [], "rules": st.get("rules") or [], "doc_hints": st.get("doc_hints") or [],
                "rules_dropped": st.get("rules_dropped") or [], "changed": st.get("changed") or [],
                "line_edits": st.get("line_edits", 0), "usage": st.get("usage") if asked else None,
                "confirmed": bool(st.get("confirmed")), "prompt_version": st.get("prompt_version"), "by": by,
                **({"tree": st["tree"]} if st.get("tree") else {})}
            tally.setdefault("방식", {})[frame] = st.get("mode")
        return st
    fn.prepare = prepare
    return fn


#: 구조 판단의 **길**(B146 ①) — 사람이 확정한 시트의 재생 · 같은 판의 보존분 재사용 · 이번 실행이 부른 판정(코드 · 힌트 · LLM — `source`)
BY_CONFIRMED, BY_KEPT, BY_ASKED = "확정", "재사용", "판정"
#: 구조 블록 단위에만 있는 칸(셈의 시트 칸이 아니다)
_UNIT_KEYS = ("unit", "chunks", "chunk_paths")


def block(tally, chunks):
    """**구조 블록**(B146 ① — 봉투 최상위 `structure` · 덱 블록과 같은 결) — 파싱의 구조 셈(`report["structure"]`)을 봉투에 옮긴다.

    `{"ladder": {source, base, usage, by}, "toc_field_lines"?, "old_toc"?, "units": [단위 …]}` · 단위(시트 · Word 구획)마다
    `unit`(이름) · 목차 나무와 판단 기록(셈의 시트 칸 그대로 — 제목 줄 `headings` · 초안 `toc0` · 이름표 `labels` · 판단 필요 ·
    사다리 · 출처 `source` · 판단 길 `by` · 지시문 판 · 고침 · 버림 · 붙임 · 힌트 · 규칙 · 사용량 · 확정) + **청크 경계**(`chunks` —
    그 단위의 청크 위치 · `chunk_paths` — 청크마다 목차 경로). 청크 칸은 바꾸지 않는다(문서 해시 밖 — 추출 재사용 그대로)."""
    frames = (tally or {}).get("프레임") or {}
    if not frames:
        return None
    units = []
    for frame, fr in frames.items():
        cs = [c for c in chunks or [] if (c.get("meta") or {}).get("frame") == frame]
        units.append({"unit": frame, **fr, "chunks": [c.get("source_locator") for c in cs],
                      "chunk_paths": {c.get("source_locator"): (c.get("meta") or {}).get("section_path") for c in cs}})
    out = {"ladder": {"source": tally.get("사다리"), "base": tally.get("사다리_꼴"), "usage": tally.get("사다리_사용") or {},
                      "by": tally.get("사다리_길")}, "units": units}
    if tally.get("목차 필드"):
        out["toc_field_lines"] = tally["목차 필드"]
    if tally.get("옛 목차 판"):
        out["old_toc"] = list(tally["옛 목차 판"])
    return out


def tally_of(blk):
    """구조 블록 → 구조 셈 꼴(`split_report`가 읽는 꼴 — 봉투만으로 md를 찍는다 · B146 ②) · 블록이 없으면 None."""
    if not blk or not blk.get("units"):
        return None
    lad = blk.get("ladder") or {}
    st = {"사다리": lad.get("source"), "사다리_꼴": lad.get("base"), "사다리_사용": lad.get("usage") or {},
          "프레임": {u["unit"]: {k: v for k, v in u.items() if k not in _UNIT_KEYS} for u in blk["units"]}}
    if blk.get("toc_field_lines"):
        st["목차 필드"] = blk["toc_field_lines"]
    return st
