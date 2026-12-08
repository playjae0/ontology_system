# -*- coding: utf-8 -*-
"""칸 2.8 — tagger — 정규 조각 → 계약 JSON (파서_명세 §3 · CH2 2.2).

    좌표 태깅 + 봉투 구성 + context + 이미지 placeholder의 요약 완성

**좌표 태깅의 닫힌 목록은 골격 전 노드다**(A11-6 · D-45 — 개념 + 인스턴스).
구 "세부공정 목록" 서술은 폐기됐다. 목록의 실물은 `data/skeleton_closed_list.json`
스냅샷이며(D-11 확정), 파서와 에이전트가 **같은 파일**을 본다 — 파서는 이 레포의
그래프를 읽지 않기 때문이다(D-9).

**상위·개념 해상도 선택은 오류가 아니라 저해상도 부착이다.** 문서가 "탭용접"이라고만
말하면 개념 노드가 답이고, 축값이 확정이면 인입 측이 인스턴스로 하강한다(A11-9 ⓪).
태거는 **문서가 말한 것**을 적을 뿐 해상도를 올리지 않는다.

`process_group`은 태거가 지어내지 않는다 — **tier:main 조상 파생**이다(A11-7).
"""
from __future__ import annotations

import json
from pathlib import Path

from .coord_rows import MAX_UP, ask_all, axis_of, flat_rows, fold_rows, results, strip_axis
from .namefold import key as name_key
from .normalizer import coord_source

# 골격 닫힌 목록 스냅샷의 자리 — 파서는 `core`를 import하지 않으므로(문서 6 §6.7)
# 자리를 **받는다**(B78 1b). 값이 아니라 함수다: 상태 루트가 갈리면 파서도 같이
# 움직여야 한다. **주입 전 기본값은 없다**(B86 ②) — 구판은 B78 이전 레포 자리
# (`<코드>/data/…`)를 보았고, 주입이 안 걸리는 킷 관문이 사내에서 **빈 목록**으로
# 좌표를 대조했다(그 자리엔 파일이 없다). 조용히 레포를 보지 않고 말한다.
_snapshot_fn = None


def use_snapshot(fn):
    """스냅샷 자리 주입 — 부르는 쪽은 `core/paths.bind_parser()` 하나다."""
    global _snapshot_fn
    _snapshot_fn = fn


def snapshot_path():
    """지금의 스냅샷 자리 — **주입이 없으면 문면 있는 실패**다(B86 ②)."""
    if not _snapshot_fn:
        raise RuntimeError(
            "[파서] 골격 닫힌 목록의 자리가 주입되지 않았다 — 시스템 쪽은 "
            "`core.paths`를 import하면 걸리고(`bind_parser`), 킷은 `--closed-list "
            "<파일>`로 받는다. 목록을 직접 넘기려면 `closed_list=`")
    return Path(_snapshot_fn())

# **좌표 학습 기록**(B101 ②) — 태깅이 목록 밖 표기를 골격 노드로 채택한 답을 실행 사이에 남긴다.
# 자리는 ③진실 단이고 파서는 상태를 모르므로 **읽기·쓰기 함수를 주입받는다**(`core/paths.bind_parser`).
# 주입이 없으면(킷 관문) 학습은 꺼진다 — 대조는 닫힌 목록만.
_learned_io = None
LEARN_SOURCE = "LLM 좌표 학습"


#: **잠정 골격 노드 목록**(B182 ② — `layer → [노드]` · 스냅샷과 같은 꼴) — core가 주입한다(`core/paths.bind_parser`). 없으면 0.
_provisional_fn = None


def use_provisional(fn):
    """잠정 골격 노드 목록 주입 — 부르는 쪽은 `core/paths.bind_parser()` 하나다(파서는 그래프를 읽지 않는다)."""
    global _provisional_fn
    _provisional_fn = fn


def coord_list(layer=None):
    """**좌표 태깅 목록** — 골격 닫힌 목록 스냅샷 + 잠정 골격 노드(B182 ② — 다음 문서의 골격 칸 후보) · 파싱의 좌표 대조가 이것을 본다."""
    return closed_list(layer) + (list(_provisional_fn(layer) or []) if _provisional_fn and layer else [])


def use_learned(read, write):
    """학습 기록 읽기·쓰기 주입 — `read() -> dict` · `write(dict)`. `None, None`이면 끈다."""
    global _learned_io
    _learned_io = (read, write) if read and write else None


def learned():
    """지금의 학습 기록 — `{"채택": {표기: 기록}, "목록밖": {표기: 기록}}` (없으면 빈 그릇)."""
    d = (_learned_io[0]() if _learned_io else None) or {}
    return {"채택": dict(d.get("채택") or {}), "목록밖": dict(d.get("목록밖") or {})}


def _learn_write(d):
    if _learned_io:
        _learned_io[1](d)


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _canon(nodes):
    """canonical 표 — 학습 · LLM 답(canonical)은 이 표로 찾는다 · 표기 색인(공유 표기가 빠진다)으로 찾지 않는다(B207 ①)."""
    return {n["canonical"]: n for n in nodes}


def _learned_hits(misses, nodes, rec):
    """학습 기록 적중 — **표기 정확 대조**(유사도 0) · 가리키는 골격 노드가 지금 닫힌 목록에 있을 때만 ·
    `(적중, 사라진 기억 [(표기, canonical)])` — 사라진 기억은 다시 묻는다(B207 ①)."""
    out, gone, by_canon = {}, [], _canon(nodes)
    for r in misses:
        x = rec.get(r)
        if x and x.get("canonical") in by_canon:
            out[r] = x["canonical"]
        elif x and x.get("canonical"):
            gone.append((r, x["canonical"]))
    return out, gone

def _learn_update(book, learn, memo, refs, nodes, layer, doc_id, ver=None, kept=()):
    """학습 기록 갱신 — 채택은 바로 쓴다(출처 · 문서 · 시각 · 골격 판) · 적중 횟수 · null은 새 공정 후보로 ·
    **null도 그때의 닫힌 목록 판과 함께 기억한다**(B107 ② `list_version` — 같은 판이면 다시 묻지 않는다) ·
    기억으로 답한 표기(`kept`)도 이 문서의 「목록에 없음」이다 — 후보의 행 수 · 문서 · 마지막 본 때를 센다."""
    at, by_canon = _now(), _canon(nodes)
    for r in kept:
        c = book["목록밖"][r]
        c["rows"] = int(c.get("rows") or 0) + refs.count(r)
        if doc_id and doc_id not in c.setdefault("docs", []):
            c["docs"].append(doc_id)
        c["last_seen"] = at
    for r in learn:
        x = book["채택"][r]
        x["hits"] = int(x.get("hits") or 0) + refs.count(r)
        x["last_hit"] = at
    for r, v in memo.items():
        if v:
            node = by_canon[v]
            book["채택"][r] = {"canonical": node["canonical"], "id": node.get("id"),
                              "layer": layer, "doc_id": doc_id, "at": at, "hits": 0,
                              "skeleton_version": _snap_version(layer), "list_version": ver,
                              "출처": LEARN_SOURCE}
            book["목록밖"].pop(r, None)
        else:
            c = book["목록밖"].setdefault(r, {"rows": 0, "docs": [], "first_seen": at})
            c["rows"] = int(c.get("rows") or 0) + refs.count(r)
            if doc_id and doc_id not in c["docs"]:
                c["docs"].append(doc_id)
            c["last_seen"] = at
            c["list_version"] = ver
    _learn_write(book)


def list_version(nodes):
    """닫힌 목록의 **판** — 노드 canonical · 별칭 **내용**의 해시(B107 ② · 사용자 결정 2026-10-14).

    사람이 적는 `skeleton_version` 문자열이 아니다 — 판을 안 올리고 `ALIASES`만 더해도 바뀌어야 새 별칭이 옛
    null을 덮는다. id · 시각은 넣지 않는다(재구축이 다시 심어도 같은 목록이면 같은 판)."""
    import hashlib
    body = sorted([str(n.get("canonical") or ""), sorted(str(a) for a in n.get("aliases") or [])]
                  for n in nodes or [])
    return hashlib.sha256(json.dumps(body, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _remembered(misses, book, ver):
    """목록 밖 기억 — 같은 표기 · **같은 판**의 null 답(B107 ②) · 판이 없거나 다르면 기억이 아니다(다시 묻는다)."""
    return [r for r in misses if ver and (book["목록밖"].get(r) or {}).get("list_version") == ver]

MOCK_IMAGE_SUMMARY = "MOCK 요약: {image_ref}"      # 대체 갈래의 고정 문자열 (증분0 §5-3)


def _need_layer(layer, where):
    """**층 이름의 기본값은 없다**(B85 ②) — 파서는 어느 층이 좌표 층인지 모른다.

    구판은 층 이름에 기본값이 있었다: 골격을 다른 이름의 층에 두면 빈 목록을 읽어
    문서의 좌표가 **전부 목록 밖**이 됐다(사내 실측 2026-09-22 · 조용한 오답).
    빠뜨리면 TypeError가 아니라 **무엇을 넘겨야 하는지 말하는 실패**다.
    """
    if not layer:
        raise ValueError(
            f"[파서] {where}에 층 이름이 없다 — 좌표 층은 호출자가 넘긴다. "
            f"시스템 쪽 호출자는 `core.state.bootstrap.coord_layer()`의 값을 준다"
            f"(파서는 core를 import하지 않는다)")
    return layer


def _snap_version(layer):
    """스냅샷의 그 층 골격 판(없으면 None) — 학습 기록에 남긴다."""
    try:
        p = snapshot_path()
        return (json.loads(p.read_text(encoding="utf-8")).get(layer) or {}).get("skeleton_version") \
            if layer and p.exists() else None
    except (RuntimeError, ValueError):
        return None


def _snap_or_none():
    try:
        return snapshot_path()
    except RuntimeError:                                    # 주입 없는 킷 — 극성 축 없음
        return None


def closed_list(layer=None, path=None):
    """골격 닫힌 목록 스냅샷을 읽는다 — 없으면 빈 목록(조용히 그래프로 가지 않는다)."""
    layer = _need_layer(layer, "closed_list")
    p = Path(path or snapshot_path())
    if not p.exists():
        return []
    return (json.loads(p.read_text(encoding="utf-8")).get(layer) or {}).get("nodes", [])


#: **골격 값 열 문턱**(B100 ③ · 사내 손잡이 `skeleton_column_pct`) — entity로 매핑된 열의 비지 않은
#: 값 중 이 백분율 이상이 골격 목록에 있으면 등록 관문 FAIL(G4H). 기본값은 가결정(D-181) —
#: 창작 표본 수치가 근거가 아니다([정정] 50). 사내 실측(관문 G4H 줄의 k/n)으로 조정한다.
SKELETON_COLUMN_PCT = 50

#: 등록 골격 목록의 몫 표시 — 좌표 층 몫(공정 좌표) · 등록 층 자기 골격.
SHARE_COORD, SHARE_OWN = "좌표", "자기"


def registration_list(layer, coord, path=None):
    """**등록 층 L이 보는 골격 목록**(B100 ②) — 좌표 층 몫 + L 자기 골격 · 노드마다 `몫` 표시.

    생성 입력 · 검수 뷰 · 실행 하네스 · 등록 관문이 이 함수 하나를 쓴다. L이 좌표 층이면 한 벌
    (`몫` = 좌표). 좌표 태깅은 이 중 좌표 몫만 쓴다(`coord_share`) — 자기 골격은 좌표가 아니다.
    파서 자리라 core를 모른다 — 좌표 층 이름은 호출자가 넘긴다.
    """
    coord = _need_layer(coord, "registration_list")
    out = [dict(n, 몫=SHARE_COORD) for n in closed_list(coord, path)]
    if layer and layer != coord:
        out += [dict(n, 몫=SHARE_OWN) for n in closed_list(layer, path)]
    return out


def skeleton_hits(values, nodes):
    """값 목록 중 골격 목록(이름·별칭 · 영문 대소문자 2차)에 맞는 것 — `(맞은 값들, 몫별 수)`.

    등록 관문(G4H)과 시험이 같은 함수를 쓴다. 비지 않은 값만 센다.
    """
    idx = surfaces(nodes)
    hit, by = [], {}
    for v in values:
        s = " ".join(str(v).split()) if v is not None else ""
        if not s:
            continue
        n = idx.get(s) or fold_hit(s, idx)
        if n is not None:
            hit.append(s)
            by[n.get("몫", SHARE_COORD)] = by.get(n.get("몫", SHARE_COORD), 0) + 1
    return hit, by


def coord_share(nodes):
    """`registration_list`에서 좌표 몫만 — 좌표 태깅·좌표 미스 셈의 대상."""
    return [n for n in nodes if n.get("몫", SHARE_COORD) == SHARE_COORD]


def snapshot_meta(layer, coord, path=None):
    """몫마다 `{층, skeleton_version, count}` — 생성 입력 패키지의 몫 표시."""
    p = Path(path or snapshot_path())
    snap = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    lays = [(SHARE_COORD, coord)] + ([(SHARE_OWN, layer)] if layer and layer != coord else [])
    return {sh: {"층": lay, "skeleton_version": (snap.get(lay) or {}).get("skeleton_version"),
                 "count": (snap.get(lay) or {}).get("count") or 0} for sh, lay in lays}


def fold_hit(ref, idx):
    """**2차 대조**(B96 ④) — 정확 일치가 빗나간 표기를 이름 표기 대조 키(`namefold.key` — 공백 무시 · 대소문자 · 전각 ·
    B179 ①)로 다시 본다 · 가리키는 노드가 **하나일 때만** 그 노드(둘 이상이면 None — 지금처럼 목록 밖)."""
    if not ref:
        return None
    f = name_key(ref)
    hit = {id(n): n for k, n in idx.items() if name_key(k) == f}
    return next(iter(hit.values())) if len(hit) == 1 else None


def surfaces(nodes):
    """닫힌 목록의 선택지 — canonical + alias 전량. LLM은 여기서 **고르기만** 한다."""
    out = {}
    for n in nodes:
        out[n["canonical"]] = n
        for a in n.get("aliases") or []:
            out.setdefault(a, n)
    return out




def group_of(node, nodes):
    """`process_group` = **tier:main 조상**(A11-7) — 지어내지 않고 골격에서 딴다.

    스냅샷이 실어 준 `parent` 링크를 타고 올라간다. 자기가 이미 main이면 자기다.
    문자열을 파싱하지 않는다 — 판정 근거는 필드다(A11-8).
    """
    by_canon = {n["canonical"]: n for n in nodes}
    cur, seen = node, set()
    for _ in range(MAX_UP):
        if cur is None or cur["canonical"] in seen:
            return None
        if cur.get("tier") == "main":
            return cur["canonical"]
        seen.add(cur["canonical"])
        cur = by_canon.get(cur.get("parent"))
    return None


def subtree(nodes, canonical):
    """골격 노드 하나와 그 아래 노드들의 canonical 집합 — 스냅샷의 `parent` 링크로(문자열 파싱 0)."""
    kids = {}
    for n in nodes:
        kids.setdefault(n.get("parent"), []).append(n["canonical"])
    out, todo = set(), [canonical]
    while todo:
        c = todo.pop()
        if c in out:
            continue
        out.add(c)
        todo += kids.get(c, [])
    return out


def scoped_index(nodes, doc_coord=None):
    """대조 색인 — `(idx, 공유 표기 집합, 허용 노드)` (B102 ②).

    문서 좌표가 있으면 **그 노드와 그 아래만** 받는다. 표기 하나를 노드 여럿이 나눠 가지면(공유 별칭)
    허용 범위 안에서 하나일 때만 그 노드 · 아니면 **쓰지 않는다**(첫 노드를 고르지 않는다).
    """
    allowed = [n for n in nodes if not doc_coord or n["canonical"] in subtree(nodes, doc_coord)]
    owners = {}
    for n in allowed:
        for k in [n["canonical"]] + list(n.get("aliases") or []):
            owners.setdefault(k, {})[n["canonical"]] = n
    idx = {k: next(iter(v.values())) for k, v in owners.items() if len(v) == 1}
    return idx, {k for k, v in owners.items() if len(v) > 1}, allowed


def scope_pick(ref, scoped_idx, shared):
    """**공유 별칭의 범위 안 해소**(B104 ①) — 전역에서는 골격 노드 여럿이 나눠 갖는 표기(`shared` — 전역 색인의
    공유 집합)가 문서 좌표 범위 안 색인(`scoped_idx`)에서는 하나면 **그 노드** · 아니면 None.

    시트명·제목 대조(`coord_from_section`)와 좌표 태깅(`tag`)이 이 함수 하나를 쓴다. 맞은 노드가 있으면 호출부는
    조각 좌표를 **그 노드의 canonical**로 쓰고 원 표기를 `meta.coord_tag_from`에 남긴다(태깅 채택과 같은 길 —
    `coord_tag_source: "scope"`). 별칭 표기를 그대로 두면 구축의 좌표 해소(사전 조회 — 서브트리를 모른다)가
    「표기 모호」로 보류한다. 그 밖의 맞음은 표기 그대로다(바꾸지 않는다)."""
    if not ref:
        return None
    key = ref if ref in shared else next((k for k in sorted(shared) if name_key(k) == name_key(ref)), None)
    return scoped_idx.get(key) if key is not None else None


def scope_rows(pieces, refs, nodes, *, idx, shared, doc_coord=None, group_field="process_group"):
    """행마다 **공유 별칭의 범위 안 해소** — `[(노드, 범위 canonical) 또는 None]` (B104 ① · B105 ①).

    범위는 둘이고 순서가 있다: ①**문서 좌표**(B104 — 있으면 먼저) ②**행의 상위**(`process_group`)가 골격
    노드 하나로 맞으면 그 서브트리(B105 — 표 문서는 문서 좌표가 대개 없다). 해소는 `scope_pick` 하나 —
    공유 별칭이 범위 안에서 **하나일 때만**(범위 안에서도 여럿이거나 없으면 None — 지금처럼 보류).
    전역에서 한 노드에만 맞는 표기는 대상이 아니다(바꾸지 않는다 — 상위 범위 밖이면 쌍 대조가 어긋남으로
    보인다 · 좌표를 지어내지 않는다)."""
    sub = {doc_coord: scoped_index(nodes, doc_coord)[0]} if doc_coord else {}
    out = []
    for p, r in zip(pieces, refs):
        hit = None
        if r and r not in idx:
            n = scope_pick(r, sub[doc_coord], shared) if doc_coord else None
            if n is not None:
                hit = (n, doc_coord)
            else:
                g = p.get(group_field)
                gn = (idx.get(g) or fold_hit(g, idx)) if g else None
                if gn is not None:
                    c = gn["canonical"]
                    if c not in sub:
                        sub[c] = scoped_index(nodes, c)[0]
                    n = scope_pick(r, sub[c], shared)
                    hit = (n, c) if n is not None else None
        out.append(hit)
    return out


def suggest_doc_coord(filename, nodes, seps="_-. ()[]"):
    """**파일명 제안**(B102 ② · LLM 0) — 구분자로 나눈 조각이 골격 이름·별칭에 정확(또는 라틴 대소문자
    무시)으로 맞고 **가리키는 노드가 하나일 때만** 그 canonical · 아니면 None. 돌려주는 것은 `(canonical, 조각)`."""
    import re
    stem = Path(str(filename)).stem
    parts = [p for p in re.split("[" + re.escape(seps) + "]+", stem) if p] + [stem]
    idx, shared, _a = scoped_index(nodes)
    hits = {}
    for part in parts:
        if part in shared:
            continue
        n = idx.get(part) or fold_hit(part, idx)
        if n is not None:
            hits.setdefault(n["canonical"], part)
    return (next(iter(hits.items())) if len(hits) == 1 else (None, None))


def coord_from_section(pieces, *, layer=None, nodes=None,
                       ref_field="process_ref", sep=" > ", doc_coord=None, deck=None, prose=False, link=None):
    """산문 조각의 `section`(헤딩 경로)에서 좌표를 세운다 (B43 ④ · B102 ②) — 대조는 `scoped_index()` 하나(좌표 태깅과 같은 연산).

    ①**정확 일치만**(라틴 대소문자 2차 포함 · 없으면 비운다) ②여럿이면 **가장 깊은 것** ③**이미 값이 있으면 덮지 않는다**(어댑터 우선).
    ④**문서 좌표가 있으면** 줄기(자신 · 조상 · 서브트리) 안의 서브트리 일치만 글 그대로 · 줄기 **밖** 공정 이름 구간(시트명은 글 그대로 ·
      제목은 `struct_rule.heading_name` · 공유 별칭은 맞은 노드 전부가 밖일 때만)이 가장 깊은 일치면 **그 공정**(`meta.coord_other` — 쌍
      대조 · B157) · 조상 표기는 `meta.coord_ignored` · 공유 별칭은 `meta.coord_shared_skip` · 덱 판단 조각(B151)은 줄기 밖 구간을 쓰지 않는다.
    ⑤**연결 좌표**(`link` — 쪽 대상 연결의 블록 · B228 ②): 덱 판단 밖 빈 조각은 그 쪽의 연결 좌표(`meta.coord_from_link` = 근거 표기) ·
      덱 판단 조각은 그대로(다르면 `meta.coord_link_other`만). ⑥그래도 비면 **문서 좌표를 물려받는다**(`inherit_doc_coord`).
    ⑦공유 별칭이 범위 안에서 하나면 그 노드의 canonical(`scope_pick` — B104 ①). ⑧**산문**(`prose` — B227 ②)은 골격 **전체**에서 대조
      (④는 그대로 · 문서 좌표는 공유 별칭 힌트) · 덱 판단 조각은 구간 대조 0 · 덱 「공정 없음」 조각은 `meta.coord_none`(물려받기 0).
    """
    from .struct_rule import chain_items, heading_name
    nodes = nodes if nodes is not None else coord_list(layer)
    full, full_shared, _f = scoped_index(nodes)
    idx, shared, _a = (full, full_shared, _f) if prose else scoped_index(nodes, doc_coord)
    near = scoped_index(nodes, doc_coord)[0] if prose and doc_coord else idx     # 산문 — 공유 별칭만 문서 좌표 쪽으로
    stem = _stem(nodes, doc_coord) if doc_coord else None     # 줄기 밖 공정 이름 구간(B157)은 표 · 산문 같다
    out, many = [], (lambda v: set(v) if isinstance(v, list) else {v} if v else set())   # noqa: E731
    at = {(e["slide"] if e.get("slide") is not None else e["page"]): e for e in (link or {}).get("pages") or [] if e.get("coord")}
    for p in pieces:
        r = dict(p)
        judged = _deck_judged(r, deck) or isinstance(r.get(ref_field), list)   # 덱 판단의 「공정 없음」 — 줄기 밖 구간을 쓰지 않는다
        if not r.get(ref_field) and r.get("section") and not (prose and judged):
            hit, ignored, skipped, other = [], [], [], None
            segs = [x.strip() for x in str(r["section"]).split(sep) if x.strip()]
            sheet = (r.get("meta") or {}).get("sheet")
            for i, (seg, item) in enumerate(zip(segs, chain_items(segs, r.get("meta")))):
                if seg in shared and prose and scope_pick(seg, near, shared):
                    hit.append(seg)                            # 산문 — 공유 별칭이 문서 좌표 쪽에서 하나
                    other = None
                elif seg in shared:
                    skipped.append(seg)
                elif seg in idx or fold_hit(seg, idx) is not None:
                    hit.append(seg)
                    other = None                               # 더 깊은 줄기 안 일치가 이긴다
                elif stem:
                    name = None if judged else (seg if i == 0 and seg == sheet else heading_name(seg, item))
                    if name and _outside(nodes, stem, name):
                        other = (seg, name)
                    elif seg in full or fold_hit(seg, full) is not None:
                        ignored.append(seg)                    # 조상 표기 · 덱 판단 조각 — 쓰지 않고 표시만(지금 그대로)
            if other:
                r[ref_field] = other[1]                        # 줄기 밖 공정 이름 구간 — 그 공정(표기 그대로 · B157 ①)
                r.setdefault("meta", {}).update(coord_from_section=True, coord_other=other[0])
            elif hit:
                one = scope_pick(hit[-1], near, full_shared)     # 범위 안에서 하나인 공유 별칭 (B104 ①)
                r[ref_field] = one["canonical"] if one else hit[-1]   # 가장 깊은 일치
                r.setdefault("meta", {})["coord_from_section"] = True
                if one:
                    r["meta"].update(coord_tag_source="scope", coord_tag_from=hit[-1],
                                     coord_tag_scope=doc_coord)
            if ignored:
                r.setdefault("meta", {})["coord_ignored"] = ignored
            if skipped:
                r.setdefault("meta", {})["coord_shared_skip"] = skipped
        lk = at.get(_page_no(r)) if at else None                  # 연결 좌표 — 덱 다음 · 물려받기 앞 (B228 ②)
        if lk and not r.get(ref_field) and not judged:
            r[ref_field], r["meta"] = lk["coord"], {**(r.get("meta") or {}), "coord_from_link": lk.get("근거") or []}
        elif lk and judged and many(lk["coord"]) != many(r.get(ref_field)):
            r["meta"] = {**(r.get("meta") or {}), "coord_link_other": lk["coord"]}   # 덱과 연결이 다른 쪽 — 보이기만
        if prose and judged and doc_coord and not r.get(ref_field):
            r["meta"] = {**(r.get("meta") or {}), "coord_none": True}   # 덱 「공정 없음」 — 비운다(물려받지 않는다 · 원 조각은 그대로)
        out.append(r)
    return inherit_doc_coord(out, doc_coord, ref_field)


def _stem(nodes, canonical):
    """문서 좌표의 줄기 — `(서브트리 canonical 집합, 조상 canonical 집합)` (다른 공정 가드 `other_process`와 같은 줄기)."""
    up = {n["canonical"]: n.get("parent") for n in nodes}
    anc, c = set(), up.get(canonical)
    while c and c not in anc and len(anc) < 64:
        anc.add(c)
        c = up.get(c)
    return subtree(nodes, canonical), anc


def _deck_judged(piece, deck):
    """그 조각의 슬라이드에 덱 판단의 공정 목록 칸이 있나(`processes`가 목록 — 비어도) · 결정이 없거나 판정 없음(None)이면 거짓."""
    n = _page_no(piece) if deck else None
    d = (deck.get(n) or deck.get(str(n))) if n is not None else None
    return isinstance((d or {}).get("processes"), list)


def _outside(nodes, stem, name):
    """구간 이름이 **줄기 밖** 골격 노드에 맞나 — 맞은 노드가 있고 전부가 문서 좌표의 줄기(서브트리 · 조상) 밖이면 참.
    대조는 정확 · 정확이 없을 때만 라틴 접기(사전 조회와 같은 차례) · 공유 별칭이면 그 표기를 가진 노드 전부(하나라도 줄기
    안이면 거짓)."""
    keys = [(n["canonical"], [n["canonical"]] + list(n.get("aliases") or [])) for n in nodes]
    got = {c for c, ks in keys if name in ks} or {c for c, ks in keys if any(name_key(k) == name_key(name) for k in ks)}
    sub, anc = stem
    return bool(got) and not (got & (sub | anc))


def inherit_doc_coord(pieces, doc_coord, ref_field="process_ref"):
    """조각 자기 좌표 · 상위 칸이 다 비었으면 **문서 좌표를 물려받는다**(B102 ② · B237 ① · 표·산문 같은 함수 · 비움 표지 `meta.coord_none` 제외)."""
    if not doc_coord:
        return pieces
    out = []
    for p in pieces:
        r = dict(p)
        if not r.get(ref_field) and not (r.get("meta") or {}).get("coord_none") and coord_source(r) != "상위 칸":
            r[ref_field] = doc_coord
            r.setdefault("meta", {})["coord_from_doc"] = True
        out.append(r)
    return out


def tag(pieces, *, layer=None, nodes=None, ref_field="process_ref",
        pick=None, doc_type=None, progress=None, notice=None, cap=None, doc_id=None,
        doc_coord=None):
    """좌표 태깅 — 조각이 든 좌표를 닫힌 목록과 대조하고 `process_group`을 파생한다.

    **LLM 지점 ⑨다**(문서 7 §7.6-B-2). 목록에 있다는 것과 mock에서 모델을 부른다는
    것은 다른 말이다:

    | | 갈래 |
    |---|---|
    | `pick=None` | **닫힌 목록 스냅샷의 정확 일치 대조 — 모델을 부르지 않는다**(§7.1 대체 표) |
    | `pick` 주입 | **같은지 판단**(core 한 자리 · B181 ①) — 같다면 그 골격 노드 · 다르다 · 애매는 목록 밖 그대로(애매는 행 `meta.coord_judge`에 후보) |

    **판정은 함수 유무 하나다**(B48) — 파서는 모드를 읽지 않는다. 대체가 선언되지
    않은 LLM 지점은 모델 없는 실행에서 실호출로 흘러 외부 의존 0(문서 1 B12)이
    깨지고 **미설치 환경에서 실행 자체가 죽는다** — 그래서 대체 갈래가 명세에
    못박혀 있고, 이 함수의 기본값이 그것이다.

    **묻는 단위는 행이 아니라 표기다**(B69 ① · 사내 실측 아홉째). 구판은 목록 밖
    좌표를 **행마다** 물었다 — 같은 표기(「노칭」)가 200행에 있으면 200회이고,
    온도 0이라 **답은 200번 같다.** 사람은 그 로그를 「무한」으로 읽고 껐다.
    미스 표기를 먼저 모아 표기마다 한 번 묻고 답(채택 노드 또는 null)을 전 행에
    배분한다 — null도 기억한다: 같은 표기를 다시 묻지 않는다. **결과는 같고 호출만
    준다**(결정적 dedupe). **실행 사이에도 같다**(B107 ②): null 답은 학습 기록 「목록밖」에
    그때의 닫힌 목록 판(`list_version` — 내용 해시)과 남고, 같은 판이면 다음 파싱도 묻지 않는다
    (인입 · 재구축 · 등록 리허설이 이 함수 하나 · 사람이 다시 묻게 하려면 `ops learn-reject`).

    `cap`은 **묻는 표기 종수의 상한**이다(B69 ③). 넘는 표기는 묻지 않고 그대로
    둔다 — 목록 밖은 인입의 `orphan_anchor`로 가는 설계대로다. 배치(인입)는
    멈추지 않는다: 동의 프롬프트가 아니라 상한이 그 자리다.

    **목록 밖이면 값을 고치지 않고 그대로 둔다**(null 허용 — §4 "닫힌 목록에서 선택
    또는 null"). 검증은 인입 소관이고 파서는 좌표를 판정하지 않는다 — 태거가 임의로
    고쳐 넣으면 그 순간 파서가 골격을 해석하게 된다.

    실호출 갈래도 **목록 밖 답은 버린다** — 모델이 지어낸 좌표가 태깅되면 인입의
    orphan_anchor가 그것을 골격으로 착각한다. 파서는 `core/`를 import하지 않으므로
    (P1) `pick`은 **주입**받는다.

    `notice`는 **비용을 화면에 올리는 자리**다(B22의 정신 — 인입 갈래). 호출 전에
    한 번(`단계="예고"`), 끝나고 한 번(`단계="끝"`) 같은 그릇으로 온다. `progress`는
    **표기 단위**로 흐른다 — 부르지 않으면 진행도 없다.
    """
    nodes = nodes if nodes is not None else coord_list(layer)
    # 공유 별칭은 대조에 쓰지 않는다(B102 ② — 첫 노드를 고르지 않는다 · 목록 밖으로 간다) —
    # 단 **범위 안에서 하나면 그 노드**다: 문서 좌표(B104 ①) 먼저, 다음은 행의 상위(B105 ①) ·
    # 행마다 `scope_rows` → `scope_pick`(시트명·제목 대조와 같은 함수)
    idx, _shared, _a = scoped_index(nodes)
    # **목록 좌표**(덱의 공정 표기 · B125 ④)는 **원소마다 한 행처럼** 대조한다(B151 ② — 표의 좌표 대조와 같은 연산 전부 · 같은
    # 표기는 조각이 여럿이어도 한 번 묻는다) · 결과는 조각마다 다시 접는다(`coord_rows.fold_rows`)
    whole, flat, owner = pieces, *flat_rows(pieces, ref_field)
    flat, axis_cut, axis_odd = strip_axis(flat, ref_field, axis_of(_snap_or_none()))   # 극성은 이름 앞에서 뗀다(B205 ① — 판단 · 기록 전)

    # ── ① 무LLM 사전 계산 — 무엇을 몇 번 물을지는 부르기 전에 안다.
    refs = [p.get(ref_field) or None for p in flat]
    pieces = flat
    scope_at = scope_rows(pieces, refs, nodes, idx=idx, shared=_shared, doc_coord=doc_coord)
    folded = {r: fold_hit(r, idx) for r in set(refs) if r and r not in idx}   # 2차 (B96 ④)
    exact = sum(1 for r, sc in zip(refs, scope_at)
                if r and sc is None and (r in idx or folded.get(r) is not None))
    misses, miss_rows = [], 0
    for r, sc in zip(refs, scope_at):
        if r and sc is None and r not in idx and folded.get(r) is None:
            miss_rows += 1
            if r not in misses:
                misses.append(r)
    # **학습 기록**(B101 ②) — 사람 보증(이름·별칭) 다음, LLM 앞. 적중은 LLM 0.
    # 기록은 **좌표 층 이름이 있을 때만** 읽고 쓴다 — 층 없이 목록만 넘긴 호출은 학습과 무관하다.
    book = learned() if layer else {"채택": {}, "목록밖": {}}
    learn, gone = _learned_hits(misses, nodes, {k: v for k, v in book["채택"].items()
                                        if v.get("layer") in (None, layer)})
    misses = [r for r in misses if r not in learn]
    learn_rows = sum(1 for r in refs if r in learn)
    miss_rows -= learn_rows
    # **목록 밖 기억**(B107 ②) — 같은 표기 · 같은 닫힌 목록 판의 null 답은 다시 묻지 않는다(LLM 0 · 행은 목록 밖
    # 그대로 → orphan_anchor). 판은 목록 **내용**이다(`list_version`) — 별칭 하나가 더해져도 다시 묻는다.
    ver = list_version(nodes) if layer else None
    kept = _remembered(misses, book, ver) if pick is not None else []
    ask = [r for r in misses if r not in kept] if pick is not None else []
    if cap is not None:
        ask = ask[:max(0, int(cap))]
    plan = {"단계": "예고", "조각": len(whole), "정확_일치": exact,
            "표기_종수": len(misses), "미스_행": miss_rows,
            "묻는_종수": len(ask), "상한": cap, "LLM": pick is not None,
            "학습_적중": len(learn), "학습_적중_행": learn_rows,
            "기억_종수": len(kept), "기억_행": sum(1 for r in refs if r in kept),
            # 공유 별칭의 범위 안 해소(B104 ① 문서 좌표 · B105 ① 행의 상위) — (표기, 범위) 종수 · 행 · LLM 0
            "범위_안_해소": len({(r, sc[1]) for r, sc in zip(refs, scope_at) if sc}),
            "범위_안_해소_행": sum(1 for sc in scope_at if sc),
            # **좌표 진단**(B99 ⑧) — 목록 밖 표기 상위(표기 · 행 수) · LLM 전에 안다
            "목록밖_상위": sorted(((r, refs.count(r)) for r in misses),
                                key=lambda x: (-x[1], x[0]))[:10], "극성_뗌": axis_cut, "극성_어긋남": axis_odd, "학습_사라짐": gone}
    if notice is not None:
        notice(dict(plan))

    # ── ② (표기, 공정 칸)마다 한 번 — 답을 기억한다(null도 · B203 ② 공정 칸 아래 먼저)
    memo, judged, calls, adopted = ask_all(ask, pieces, refs, nodes, idx, pick,
                                           lambda g: (idx.get(g) or fold_hit(g, idx) or {}).get("canonical") if g else None,
                                           ref_field=ref_field, doc_coord=doc_coord, notice=notice, progress=progress)
    keys = [(r, p.get("process_group")) for p, r in zip(pieces, refs)]
    # 애매는 목록 밖으로 기억하지 않는다(B181 ① — 다음 문서도 다시 묻는다 · 보류 큐에 후보가 실린다) · 답이 없는 표기(판단 실패)도
    # 기억하지 않는다(B182 ①) · 학습은 표기 열쇠다 — 공정 칸마다 답이 같을 때만(B203 ② — 갈리면 다음에도 공정 칸마다 묻는다)
    unsure = {k for k, j in judged.items() if j.get("type") == "uncertain"}
    by_ref = {}
    for k, v in memo.items():
        by_ref.setdefault(k[0], set()).add(v if k in judged and k not in unsure else "?")
    sure = {r: next(iter(vs)) for r, vs in by_ref.items() if len(vs) == 1 and "?" not in vs}
    if layer and (learn or sure or kept):
        _learn_update(book, learn, sure, refs, nodes, layer, doc_id, ver, kept)

    # **판단을 받지 못한 표기**(B182 ① — 상한 · 실패) — 행 `meta.coord_unjudged` · 인입은 잠정 노드로 세우지 않고 보류(mock은 0)
    unjudged = {k for k in keys if k[0] in misses and k[0] not in kept and k not in judged} if pick is not None else set()
    out = fold_rows(whole, owner, refs, _apply(pieces, refs, idx, folded, learn, memo, nodes, ref_field, doc_type,
                                                scope_at=scope_at, judged=judged, unjudged=unjudged, keys=keys), ref_field)
    if notice is not None:
        hit = {k[0] for k, v in memo.items() if v}
        notice({**plan, "단계": "끝", "호출": calls, "채택": len(hit), "목록밖": len(misses) - len(hit), "애매": len(unsure),
                "학습_새로": sum(1 for v in sure.values() if v),
                "표기_결과": results(keys, idx, folded, scope_at, learn, kept, memo, judged)})
    return out


def _apply(pieces, refs, idx, folded, learn, memo, nodes, ref_field, doc_type, scope_at=None, judged=None, unjudged=(), keys=None):
    """태깅 결과를 조각에 쓴다 — 정확 일치 · 학습 적중 · LLM 채택 순 · 목록 밖은 그대로 · `process_group` 파생.
    `scope_at`(행마다 범위 안에서 하나인 공유 별칭 — B104 ① · B105 ①)은 canonical로 쓰고 원 표기와 범위를 남긴다.
    `judged`(이번에 판단한 표기 — B181 ①)는 그 표기의 행마다 `meta.coord_judge {표기: 답 꼴}`로 남는다(대장의 곳 · 보류 큐의 후보)."""
    out, by_canon = [], _canon(nodes)
    for i, (p, ref) in enumerate(zip(pieces, refs)):
        r, key = dict(p), (keys or [])[i] if keys else (ref, None)
        if ref and (judged or {}).get(key):
            r["meta"] = {**(r.get("meta") or {}), "coord_judge": {ref: judged[key]}}
        if ref and key in unjudged and not memo.get(key):
            r["meta"] = {**(r.get("meta") or {}), "coord_unjudged": [ref]}
        # **조각 공통 층을 세운다**(문서 2 §2.2 계약 ①) — 모든 record/chunk가
        # `source_locator`·`doc_type`·`process_group`·`process_ref`·
        # `electrode_type`을 달고 들어온다. 어댑터가 좌표를 못 뽑는 계열(기본
        # 어댑터의 슬라이드 분할 등)에서도 **키는 있어야 한다** — 값이 null인 것과
        # 키가 없는 것은 다르다: 후자면 인입의 필드 검증이 "부재"를 판정할 대상을
        # 잃고, 조각 공통 층이 계약이 아니라 어댑터별 재량이 된다.
        for k in ("doc_type", "process_group", "process_ref", "electrode_type"):
            r.setdefault(k, doc_type if k == "doc_type" else None)
        sc = (scope_at or [None] * len(refs))[i]
        node = sc[0] if sc else ((idx.get(ref) or folded.get(ref)) if ref else None)
        if sc:
            r[ref_field] = sc[0]["canonical"]
            r.setdefault("meta", {}).update(coord_tag_source="scope", coord_tag_from=ref,
                                            coord_tag_scope=sc[1])
        if ref and node is None and learn.get(ref):
            r[ref_field] = learn[ref]
            node = by_canon[learn[ref]]
            r.setdefault("meta", {}).update(coord_tag_source="learned", coord_tag_from=ref)
        if ref and node is None and memo.get(key):
            r[ref_field] = memo[key]
            node = by_canon[memo[key]]
            r.setdefault("meta", {}).update(coord_tag_source="live", coord_tag_from=ref)
        if ref and node is None:
            r[ref_field] = ref                      # 그대로 둔다 — orphan_anchor는 인입 몫
        if node is not None and not r.get("process_group"):
            g = group_of(node, nodes)
            if g:
                r["process_group"] = g
                # 상위를 **하위에서 땄다** — 행이 가져온 상위가 아니다(좌표 쌍 대조는 이 행을 「상위 없음」으로
                # 읽고 문서 좌표가 있으면 그것으로 잰다 · B106 ⑤ — 딴 상위는 하위와 늘 맞아 대조가 비었다).
                # meta는 복사해서 단다 — 조각끼리 같은 dict를 나눠 쓰면 이 행의 표시가 다른 행으로 번진다
                r["meta"] = {**(r.get("meta") or {}), "group_from_ref": True}
        out.append(r)
    return out


def _page_no(piece):
    """쪽 그림을 찾을 번호 — **어댑터마다 이름이 다르다**(B55 ⑥).

    PPT는 `meta.slide`, PDF는 `meta.page`다. 구판은 `slide`만 봐서 PDF에서는
    늘 `pages.get(None)` → `slide_render="none"`이었고, B53 c의 「페이지 렌더를
    항상 ④ 맥락으로」가 PDF에서 **한 번도 돌지 않았다.**

    **조회는 여기 한 자리다.** 어댑터가 `slide`도 함께 싣게 하는 쪽이 아니라 이쪽을
    고른 이유: 어댑터는 순수 함수이고 그 문서의 어휘(쪽/슬라이드)로 말하는 것이
    맞다 — 두 이름을 하나로 접는 것은 그 둘을 함께 쓰는 **소비부**의 몫이다.
    """
    m = piece.get("meta") or {}
    n = m.get("slide")
    return m.get("page") if n is None else n


def _mark(m, blob, mime, page):
    """**바이트가 왔는가를 데이터로 남긴다** — mock·재사용 갈래에서도 잰다.

    실호출 없이 「그림이 실제로 ④까지 도달했나」를 재는 유일한 자리다(b-ⓐ).
    `slide_render`는 쪽 전체 그림을 붙였는지이고, 못 붙였으면 **`none`으로 남긴다** —
    조용히 다르게 돌지 않는다(문서 6 §6.4-5).
    """
    if blob is not None:
        m["image_bytes_len"] = len(blob)
    if mime:
        m["image_mime"] = mime
    m["slide_render"] = "page" if page else "none"


def complete_images(pieces, summarize=None, *, kept=None, images=None, pages=None, keys=None, event=None):
    """이미지 placeholder의 요약 완성 — **코어가 호출한다**(어댑터 아님, §6 규약 3).

    **갈림길은 함수 유무 하나다**(B48 · 문서 7 §7.6-B-1): `summarize`가 오면 실호출,
    안 오면 고정 문자열 + `source="mock"`. 파서는 모드를 읽지 않는다.

    **「함수 없이 실호출 모드」는 여기까지 오지 않는다** — 팩토리(`core.llm.points.image_summarizer()`)가
    미설정이면 `require()`로 파싱 전에 멈춘다. 구판은 그 검사를 여기서도 했고, 그러려면
    파서가 모드를 알아야 했다(그 판독이 설정 파일 갈래를 못 봐 갈렸다 — B42·B48).

    표시는 **주석이 아니라 데이터**다(§7.5 「실호출로만 검증되는 항목의 표시」와 같은 결):

    - `meta.image_summary = True` — 이 텍스트는 원문이 아니라 요약이다(§7.1 대체 표).
    - `meta.image_summary_source = "mock" | "live"` — **어느 갈래가 만들었나.**
      `image_summary`만으로는 mock 산출과 실산출이 구분되지 않아, 오염을 소비부에서
      걸러낼 근거가 데이터에 남지 않는다.

    **보내는 것은 참조 문자열이 아니라 바이트다**(B53). `images[ref] = (바이트, mime)`는
    리더가 원본에서 뜬 것이고, `pages[쪽번호]`는 쪽 전체 렌더다. 구판은 `summarize(ref)`
    한 인자였고 실호출 갈래가 `"이미지 참조: img_001"` 문자열을 모델에 보냈다 —
    모델은 그림을 본 적이 없으므로 요약을 **지어냈다**(개정대장 §AJ).

    `meta.image_bytes_len`을 **mock에서도** 남긴다 — 바이트가 실제로 여기까지 왔는지를
    실호출 없이 재는 유일한 자리다(완료판정 b-ⓐ). 「도달 가능」이 통과하고도 내용이
    비어 있던 것이 이 회차가 닫는 결함이다.

    파서는 `core/`를 import하지 않는다(P1 — 결합은 파일 계약뿐). 그래서 실호출 경로는
    **주입**받는다: 판단은 호출부(`parser/pipeline.py`)가 하고 여기는 계약만 지킨다.
    """
    images = images or {}
    pages = pages or {}
    keys = keys or {}
    out = []
    todo = [p for p in pieces if p.get("image_ref") and not p.get("text")]
    old = sum(1 for p in todo if kept is not None and keys.get(p["image_ref"], p["image_ref"]) in kept)
    if event and todo:                                   # 진행 사건(B223 ②) — 예고 · 그림마다 진행 · 끝(mock도 같은 수)
        event({"단계": "그림 요약", "때": "예고", "n": len(todo), "새": len(todo) - old, "재사용": old,
               **({"덧": [f"LLM ≤ {len(todo) - old}회"]} if summarize is not None else {})})
    done = {"i": 0, "호출": 0}
    for p in pieces:
        if event and p.get("image_ref") and not p.get("text"):
            if done["i"]:                                # 앞 그림까지의 진행
                event({"단계": "그림 요약", "때": "진행", "i": done["i"], "n": len(todo), "호출": done["호출"]})
            done["i"] += 1
        r = dict(p)
        ref = r.get("image_ref")
        key = keys.get(ref, ref)                  # 보존 열쇠 — 그림 · 묶음 · 지시문 판(B195 ④ · 없으면 ref)
        blob, mime = images.get(ref, (None, None)) if ref else (None, None)
        page = pages.get(_page_no(r)) if ref else None
        if ref and not r.get("text") and kept is not None and key in kept:
            # **보존분 재사용** — 매 인입 새로 부르면 text가 흔들려 그 문서의
            # chunk_id가 전량 이동한다(문서 6 §6.3 · chunk_id 결정성 §7.2).
            r["text"] = kept[key]
            m = r.setdefault("meta", {})
            m["image_summary"] = True
            m["image_summary_source"] = "kept"
            # **근거 표시는 재사용 갈래에서도 남는다** — 여기서 빠뜨리면 재인입한
            # 문서만 `slide_render`·`image_bytes_len`이 없어 같은 문서의 두 판이
            # 다른 모양이 된다(첫 인입만 검사에 걸린다).
            _mark(m, blob, mime, page)
            out.append(r)
            continue
        if ref and not r.get("text"):
            if summarize is not None:
                r["text"] = summarize(ref, image=blob, mime=mime,
                                      context=r.get("context") or "", page=page)
                src = "live"
                done["호출"] += 1
                if kept is not None:
                    kept[key] = r["text"]        # **보존** — 재인입에 재사용(§6.3)
            else:
                r["text"] = MOCK_IMAGE_SUMMARY.format(image_ref=ref)
                src = "mock"
            m = r.setdefault("meta", {})
            m["image_summary"] = True
            m["image_summary_source"] = src
            _mark(m, blob, mime, page)
        out.append(r)
    if event and todo:
        event({"단계": "그림 요약", "때": "진행", "i": len(todo), "n": len(todo), "호출": done["호출"]})
        event({"단계": "그림 요약", "때": "끝", "n": len(todo), "호출": done["호출"], "재사용": old})
    return out


def envelope(adapter, doc_id, source_path, pieces, *, revision="R1",
            parsed_at="2026-01-05T00:00:00", parser_version="p1-1.0",
            context=None, struct_map=None):
    """봉투 구성 — **파서가 만든다**(CH2 2.2). 정본 id는 넣지 않는다(A7-1).

    `adapter_version`은 봉투에 **1회** 기록한다(A7-3) — 조각마다 복사하지 않는다.
    구조 지도가 있으면 함께 보존한다(같은 지도 → 같은 분할 → 같은 chunk_id).
    """
    a = adapter.ADAPTER if hasattr(adapter, "ADAPTER") else adapter
    kind = a["payload_kind"]
    env = {
        "doc_id": doc_id, "doc_type": a["doc_type"], "source_path": source_path,
        "revision": revision, "parsed_at": parsed_at,
        "parser_version": parser_version, "adapter_version": a["adapter_version"],
        "context": dict(context or {}), "payload_kind": kind,
        ("records" if kind == "table" else "chunks"): pieces,
    }
    if struct_map is not None:
        env["struct_map"] = struct_map
    return env
