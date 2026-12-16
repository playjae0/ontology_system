# -*- coding: utf-8 -*-
"""칸 2.8 — **문서 좌표** — 문서 하나가 「어느 공정(스테이션)의 문서인가」를 정하는 자리 (B102 ②).

정하는 길(LLM 0): `--coord <골격 이름|none>`(사람) → **기록**(같은 doc_id 재인입은 다시 묻지 않는다 ·
`--coord`가 덮는다 · 자리는 등록 단 `registry/doc_coords.json` — 시트 역할과 같은 결) → **파일명 제안**
(구분자로 나눈 조각이 골격 이름·별칭에 맞고 가리키는 노드가 하나일 때만 — `parser.tagger.suggest_doc_coord`).
터미널이면 시트 역할 관문 자리에서 **제안이 있을 때** 한 번 묻는다 · 비대화형은 기록 → 하나뿐인 제안 → 없음.
어느 경우든 한 줄: 「문서 좌표 — X (출처: 사람 · 기록 · 파일명 · 없음)」.

문서 좌표가 있으면 파서는 시트명·제목 대조를 그 서브트리 안에서만 받고, 빈 조각은 그것을 물려받는다
(표·산문 같은 함수 — `tagger.coord_from_section`).

파싱 끝 좌표 줄 아래에 **판정 전 좌표 쌍 표**(B105 ③ — `pair_screen`)가 선다: 구축과 같은 함수·같은 해소
(`core.build.coord_scan.scan`)라 그 쌍·행 수가 구축 큐(`coord_mismatch`)의 쌍·행 수다 · 큐 0 · LLM 0.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from core import paths
from core.state import store
from cli import _screen

NONE = ("none", "-", "없음")
FLAG = "--coord"


def _file():
    return paths.registry("doc_coords.json")


def recorded(doc_id):
    """기록 — `{coord, by, at}` 또는 None."""
    p = _file()
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return d.get(doc_id)


def record(doc_id, coord, by):
    p = _file()
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    d[doc_id] = {"coord": coord, "by": by,
                 "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    paths.ensure(p)
    store.atomic_write_bytes(p, (json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def flag(args):
    """`--coord <이름|none>`을 뗀다 — `(남은 인자, 값 또는 None)`."""
    if FLAG not in args:
        return args, None
    i = args.index(FLAG)
    v = args[i + 1] if i + 1 < len(args) else ""
    if not v:
        raise SystemExit("[투입] --coord 뒤에 골격 이름 또는 none이 필요하다")        # [사용법]
    return args[:i] + args[i + 2:], v


def _nodes():
    from core.state.bootstrap import coord_layer
    from parser import tagger
    return tagger.closed_list(coord_layer())


def _resolve(name, nodes, ask=None):
    """사람이 친 이름 → canonical — 정확히 하나면 그것 · 터미널 답(`ask`)이면 LLM이 골격 목록에서 고른 것을 되보인다(B254 ④ — 처분 이름과
    같은 함수) · 못 고르면 거부."""
    from parser import tagger
    idx, shared, _a = tagger.scoped_index(nodes)
    n = None if name in shared else (idx.get(name) or tagger.fold_hit(name, idx))
    if n is None and ask:
        from cli.provisional_ask import read_name
        n = {"canonical": read_name(name, ask, "   ", "문서 좌표")}
    if not (n and n["canonical"]):
        raise SystemExit(f"[상태] 문서 좌표 '{name}'가 골격 목록에서 하나로 정해지지 않는다(없거나 여럿이 나눠 가진 별칭) — "   # [상태]
                         f"python run.py show tree 의 이름을 주거나 --coord none")
    return n["canonical"]


def decide(doc, doc_id, spec=None, ask=True, write=True, prose=False, sheets=()):
    """문서 좌표를 정한다 — `(canonical 또는 None, 출처)` · 한 줄을 낸다. `write=False`(`--dry-run`)면 기록하지 않는다 ·
    `prose`(산문)면 파일명 제안을 묻지 않고는 걸지 않는다(B227 ① — 묻는 길 · 기록 · `--coord`는 그대로) · 제안 근거는 파일명 조각과
    시트 이름(`sheets` — B246 ①) · 터미널은 제안이 있거나 골격 1단이 둘 이상이면 한 번 묻는다(답은 기록)."""
    from parser import tagger
    nodes = _nodes()
    if spec is not None:
        coord = None if spec.strip().lower() in NONE else _resolve(spec.strip(), nodes)
        if write:
            record(doc_id, coord, "사람")
        src = "사람"
    elif recorded(doc_id) is not None:
        coord, src = recorded(doc_id).get("coord"), "기록"
    else:
        sug, part = tagger.suggest_doc_coord(Path(str(doc)).name, nodes, sheets=sheets)
        roots = [n["canonical"] for n in nodes if not n.get("parent")]
        coord, src = sug, ("파일명" if sug else "없음")
        if prose and sug and not (ask and _screen.interactive()):
            print(f"   문서 좌표 — 없음 (산문 — 파일명 제안 '{sug}'는 걸지 않는다 · 공정 문서면 --coord {sug})")
            return None, "없음"
        # 터미널은 제안이 있으면(수락 확인) · 없어도 골격 1단이 둘 이상이면(어느 영역인가 — B246 ①) 한 번 묻는다
        if ask and (sug or len(roots) > 1) and _screen.interactive():
            ans = _screen.answer(f"   문서 좌표 — 제안 '{sug}'({part}) · Enter=수락 · 이름 · -=없음 > " if sug else
                                 f"   문서 좌표 — 이 문서는 어느 영역 · 공정의 문서인가(1단: {' · '.join(roots)}) · 이름 · Enter=없음 > ",
                                 "text", eof="", need=_screen.need("ingest.doc_coord", "문서 좌표"))
            if ans is None:                  # Ctrl-C — 제안을 수락한 것으로 읽지 않는다(멈춤)
                raise KeyboardInterrupt
            if ans:
                coord = None if ans.lower() in NONE else _resolve(ans, nodes, ask=lambda q: _screen.answer(q, "text", eof=None, need=_screen.need(
                    "ingest.doc_coord", "문서 좌표 읽음")))
            if write:
                record(doc_id, coord, "사람")
            src = "사람"
    print(f"   문서 좌표 — {coord or '없음'} (출처: {src})")
    return (Named(coord, src) if coord else coord), src


class Named(str):
    """문서 좌표 이름 + 출처 `src`(사람 · 기록 · 파일명) — 이름으로는 그대로 글 · 파싱이 봉투 `doc_coord_src`에 남긴다(B237 ⑤)."""
    def __new__(cls, name, src):
        (s := super().__new__(cls, name)).src = src
        return s


def coord_counts(env):
    """조각 좌표의 출처별 수(B102 ⑦ — 표·산문 같은 함수) — 봉투의 `meta` 표시에서(새 계산 0)."""
    from parser.normalizer import coord_source
    pcs = (env or {}).get("records") or (env or {}).get("chunks") or []
    out = {"조각": len(pcs), "자기": 0, "문서 좌표": 0, "태깅": 0, "없음": 0,
           "다른 공정 구간": 0, "위 공정 표기": 0, "공유 별칭 건너뜀": 0, "공유 별칭 범위 안 해소": 0}
    if any((p.get("meta") or {}).get("coord_none") for p in pcs):     # 산문 — 물려받지 않고 비운 조각 (B227 ②)
        out["비움"] = sum(1 for p in pcs if (p.get("meta") or {}).get("coord_none"))
    if any((p.get("meta") or {}).get("coord_from_link") for p in pcs):    # 쪽 대상 연결에서 선 좌표 (B228 ②)
        out["연결"] = sum(1 for p in pcs if (p.get("meta") or {}).get("coord_from_link"))
    other = {(p.get("meta") or {}).get("slide") for p in pcs if (p.get("meta") or {}).get("coord_link_other")}
    if other:                                                          # 덱 쪽은 그대로 — 연결이 다른 공정을 가리키면 보이기만
        out["덱과 연결이 다른 쪽"] = len(other)
    for p in pcs:
        m = p.get("meta") or {}
        k = {"학습": "태깅", "LLM 태깅": "태깅", "연결": None}.get(coord_source(p), coord_source(p))   # 출처 한 함수(B237 ②) · 연결은 「연결」 칸(B228 ②)
        if k:
            out[k] = out.get(k, 0) + 1                 # 「상위 칸」은 있을 때만 칸이 선다
        if m.get("coord_tag_source") == "scope":
            out["공유 별칭 범위 안 해소"] += 1          # 원 표기는 meta.coord_tag_from (B104 ①)
        if m.get("coord_other"):
            out["다른 공정 구간"] += 1                  # 줄기 밖 공정 이름 구간 — 그 공정(쌍 대조로 · B157 ③)
        if m.get("coord_ignored"):
            out["위 공정 표기"] += 1                    # 조상 표기 — 문서 좌표 그대로
        if m.get("coord_shared_skip"):
            out["공유 별칭 건너뜀"] += 1
    return out


def pair_report(env):
    """**판정 전 좌표 쌍 표**(B105 ③) — `(쌍 표, 확인된 쌍 열쇠들)`. 구축과 같은 함수·같은 해소(좌표 층 빌더 ·
    `core.build.coord_scan.scan` — 사전 · 저해상도 사다리 · 극성 하강 · `Builder.coord_verdicts`) · 큐 0 · LLM 0."""
    from core.build import coord_scan, skeleton_review
    from core.state import coord_acks
    b = skeleton_review.builder("(공정 짝)")
    t = coord_scan.table(coord_scan.scan(env, b))
    done = coord_acks.acked()
    return t, {k for k in t["pairs"] if coord_acks.key(*k) in done}


def pair_screen(env):
    """좌표 쌍 줄 + 쌍 표 + 다음 줄 — 돌려주는 것은 관문 머리가 싣는 수(`쌍`·`행`·`상위_밖`·`확인됨`·`대조`)."""
    from parser import coord_pairs as CP
    t, acked = pair_report(env)
    live = {k: e for k, e in t["pairs"].items() if k not in acked}
    print(f"   {CP.head_line(t, acked)} · 대조 {t['checked']:,}행(상위·하위가 둘 다 골격에 맞은 행)")
    for ln in CP.pair_lines(t, acked):
        print(f"     {ln}")
    from cli.coord_queue import DOC, ROW, next_lines           # 다음 줄 한 자리 — 쌍 상위의 출처로 고른다(B154 ①)
    kinds = {DOC if k[0] == CP.DOC_GROUP else ROW for k in live} | ({ROW} if t["outside"] else set())
    for ln in next_lines(kinds, env.get("source_path"), env.get("doc_type")):
        print(f"     {ln}")
    return {"쌍": len(live), "행": sum(e["rows"] for e in live.values()), "상위_밖": len(t["outside"]),
            "확인됨": len(acked), "대조": t["checked"]}


def coord_line(env):
    from core.build.reconcile import SIDE_TAIL
    c = coord_counts(env)
    return ("   좌표 — " + f"조각 {c['조각']:,} · "
            + " · ".join(f"{k} {v:,}{SIDE_TAIL.get(k, '')}" for k, v in c.items() if k != "조각"))
