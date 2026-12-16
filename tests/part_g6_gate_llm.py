# -*- coding: utf-8 -*-
"""G6 — **골격 칸의 문 — LLM이 골격 목록을 보고 판단 · 사람 말을 LLM이 읽는다 · 처분 넷 · 한 표 한 고리 · 청크 화면 둘** (B202).

창작 표본(패키징 꼴 — 위 공정 「패키징」 아래 하위 공정 26 · 셋째 단 이름 `패키징::…` · 제목 「Side Sealing unit」(언어만 다름 — mock 겹침 판정은 띄어쓰기만 다른 「사이드실링 unit」을 바로 붙여 문에 걸리지 않는다) ·
「실링 지그」(부품) · 「검사 항목」(노드 아님)) · mock(창작 답 `tests/fixtures/gate_judge.json` · `gate_say.json` — 수치는 근거가
아니다 [정정] 50) · 물음은 진짜 고리(`cli/gate_table.loop`)에 답을 넣는다. 대표 사례 하나씩:
  ⓐ 첫 판단 다르다(관문 끝 — LLM 0) → LLM 판단 같다 · 후보 ① 패키징::사이드 실링 · 목록 밖 후보 버림
  ⓑ 말 → 해석 같은 것으로 → Enter → 골격 ALIASES · 처분 칸 ✓ 같은 것으로 → <경로>(고침 B203 — 처분 말 다섯)
  ⓒ 말 「이건 부품이야」 → 해석 고침(카테고리) → 문 떠남 · ✎ · 기록 · 지금의 판정 길(그 카테고리 노드)
  ⓓ 이름 셋 → 같은 노드 · 여럿이면 목록
  ⓔ 문 줄의 `r` · `p` 거부(기록 0) · 줄 하나에 `k` 단독
  ⓕ 확인이 Enter가 아니면 쓰기 0 · 사람 없는 실행은 LLM 0 · 쓰기 0
  ⓖ 같은 문서 재인입 → 판단 기억(LLM 0) · 같은 판단
  ⓗ 청크 목차 라벨 132칸 가운데 줄임 · 추출 진행 표 「붙을 노드」
네 벌(ⓘ)은 마감 한 줄의 네 벌 단계가 잰다.
"""
from __future__ import annotations

import contextlib
import io
import json

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g65_common import *          # noqa: F401,F403 — 바닥은 하나다
from g65_common import _P, done, overlay   # noqa: F401

from cli import _screen, gate_table as GT, ingest_screen as IS, extract_screen as XS   # noqa: E402
from core.build.entry import run_document                                              # noqa: E402
from core.build import ledger as LG                                                    # noqa: E402
from core.state import fixtures as _FXR, gate_judge as GJ, gate_say as GS, oplog, provisional_hand as PH   # noqa: E402
from core.state.bootstrap import bootstrap, open_graph                                 # noqa: E402
from core.state.status import is_live                                                  # noqa: E402
from parser import tagger as TG                                                        # noqa: E402

print("\n■ B202 — 골격 칸의 문: LLM이 골격 목록을 보고 판단 · 사람 말을 LLM이 읽는다 · 처분 넷 · 표 · 청크 화면 둘")
HINTS = _FXR.EXTRACT_HINTS
_made = []
overlay(component=True, also=True)               # 공정이 sub · detail 단에서 Unit을 겸한다 · Component는 공정층 카테고리
_SUBS = ["파우치 포밍", "스택 삽입", "사이드 실링", "전해액 주액", "프리 실링", "탑 실링", "디개싱", "메인 실링", "폴딩 성형", "외관 검사",
         "치수 검사", "절연 검사", "라벨링", "트레이 적재", "에이징 투입", "파우치 커팅", "파우치 공급", "탭 정렬", "실링 냉각",
         "리크 검사", "두께 측정", "중량 측정", "마킹", "세척", "건조", "출하 포장"]
_sp = _P.layers("process", "skeleton.json")
_seed = json.loads(_sp.read_text(encoding="utf-8"))
for _it in _seed["TREE"][0]["조립"]:
    if isinstance(_it, dict) and "패키징" in _it:
        _it["패키징"] = list(_SUBS)
_sp.write_text(json.dumps(_seed, ensure_ascii=False, indent=2), encoding="utf-8")
bootstrap("process", echo=False)


def _doc(did, heads, coord="패키징"):
    """산문 — 문서 좌표 패키징 · 제목마다 Unit(목차 노드화 힌트) · 본문 한 줄."""
    chunks = [(f"H-{i}", f"{i}. {h}", f"{h}의 조건은 5N이다.") for i, h in enumerate(heads, 1)]
    (HINTS / f"{did}.json").write_text(json.dumps({loc: {"entities": [], "relations": []} for loc, _p, _t in chunks},
                                                  ensure_ascii=False), encoding="utf-8")
    (HINTS / f"{did}@outline.json").write_text(json.dumps({p: {"name": p.split(". ", 1)[1], "category": "Unit"}
                                                           for _l, p, _t in chunks}, ensure_ascii=False), encoding="utf-8")
    _made.append(did)
    pcs = [{**C1, "source_locator": loc, "doc_type": "ppt_process", "process_ref": coord, "text": t,
            "meta": {"section_path": path}} for loc, path, t in chunks]
    return {**PROSE, "doc_id": did, "doc_type": "ppt_process", "source_path": f"{did}.pptx", "doc_coord": coord,
            "chunks": TG.tag(pcs, nodes=TG.closed_list("process"), doc_type="ppt_process")}


def _go(env, answers=(), keep=None):
    """인입 — 골격 단 줄이 서면 진짜 고리에 `answers`를 차례로(끝나면 c) · 알림 · 화면 · 그 줄을 돌려준다."""
    notes, box, feed = [], io.StringIO(), list(answers)

    def nt(info):
        notes.append(info)
        if info.get("골격단"):
            if keep is not None:
                keep.extend(info["골격단"])
            return GT.loop(info["골격단"], "B202시험", title="골격 단 — 시험", ask=lambda q: feed.pop(0) if feed else "c")
        return None
    with contextlib.redirect_stdout(box):
        run_document(env, notice=nt, allow_duplicate=True)
    return notes, box.getvalue()


def _alias(name):
    return json.loads(_sp.read_text(encoding="utf-8")).get("ALIASES", {}).get(name, [])


def _ops():
    return len(oplog.read())


# ⓕ 사람 없는 실행 — 표만(LLM 0 · 쓰기 0) · ⓐ 첫 판단 · LLM 판단 · 후보 · 목록 밖 버림
_e1 = _doc("B202A", ["Side Sealing unit", "실링 지그", "검사 항목"])
_rows0, _all0 = [], []
with contextlib.redirect_stdout(io.StringIO()):
    run_document(_e1, notice=lambda i: (_all0.append(i), _rows0.extend(i["골격단"]) if i.get("골격단") else None)[1],
                 allow_duplicate=True)
_c0, _o0, _m0 = dict(GJ.CALLS), _ops(), GJ._memo_path().exists()
_b0 = io.StringIO()
with contextlib.redirect_stdout(_b0):
    GT.show([dict(r) for r in _rows0], "골격 단 — 시험")
show("B202 ⓕ 사람 없는 실행 — 골격 단 줄 셋은 표만(판단 칸 「LLM 0 — 사람 없는 실행」) · LLM 0 · 쓰기 0(판단 기억 · 사람 판단 기록)",
     len(_rows0) == 3 and GJ.CALLS == _c0 and _ops() == _o0 and not _m0 and not GJ._memo_path().exists()
     and _b0.getvalue().count("LLM 0 — 사람 없는 실행") == 3,
     f"줄 {[r['surface'] for r in _rows0]} · 호출 {GJ.CALLS}")
_sr = next((r for r in _rows0 if r["surface"] == "Side Sealing unit"), {})
_j = GJ.judge([dict(_sr)])[0]
show("B202 ⓐ 「Side Sealing unit」 — 지금 코드의 첫 판단은 다르다(이름 겹침 0 — 코드 판정은 같은 것을 보지 못한다) · LLM 판단 같다 · 후보 ① 패키징::사이드 실링 · "
     "확실도 · 까닭 · 목록 밖 후보 버림 · LLM이 본 목록 = 패키징 아래 26 + 추린 후보(B227 ③ — 고침)",
     _sr.get("answer") == "new" and _j["llm"]["verdict"] == "같다" and _j["candidates"][0]["name"] == "패키징::사이드 실링"
     and _j["llm"]["confidence"] > 0.5 and _j["llm"]["why"] and _j["llm"]["dropped"] == ["없는 노드"] and len([x for x in _j["skeleton"] if not x.get("near")]) == 26,
     f"첫 판단 {_sr.get('answer')} · LLM {_j['llm']['verdict']} {_j['llm']['confidence']} · 후보 {[c['name'] for c in _j['candidates']]}")

# ⓖ 같은 문서 재인입 → 판단 기억(LLM 0) · 같은 판단 (처분 없이 c)
_k1 = []
_go(_e1, [], keep=_k1)
_c1 = GJ.CALLS["첫 판단"]
_k2 = []
_go(_e1, [], keep=_k2)
show("B202 ⓖ 같은 문서 재인입 — 판단 기억(표기 · 위 공정 · 골격 판)으로 LLM 0 · 같은 판단 · 판단 칸 「LLM 0 — 판단 기억」",
     len(_k2) == 3 and GJ.CALLS["첫 판단"] == _c1 and [r["llm"] for r in _k1] == [r["llm"] for r in _k2]
     and all(r.get("llm0") == "판단 기억" for r in _k2),
     f"호출 {GJ.CALLS} · 기억 {[r.get('llm0') for r in _k2]}")

# ⓔ 문 줄의 r · p → 거부(기록 0) · ⓕ 확인이 Enter가 아니면 쓰기 0 · ⓑ 말 → 같다 → Enter → ALIASES · ✓ · ⓒ 해석 고침
_o1, _a1 = _ops(), list(_alias("패키징::사이드 실링"))
_n, _out = _go(_e1, ["r", "p", "사이드 실링이랑 같은 거", "아니", "사이드 실링이랑 같은 거", "", "이건 부품이야", ""])
show("B202 ⓔ 문 줄에 `r 1` · `p 1` → 거부 문면(그 줄 · 쓸 수 있는 것) · 기록 0 · 다시 묻는다",
     "에는 'r' — 이 줄은:" in _out and "에는 'p' — 이 줄은:" in _out
     and not any(r.get("op") == "provisional:promote" for r in oplog.read()[_o1:]), _out[:0])
show("B202 ⓕ 해석을 보인 뒤 Enter가 아니면(「아니」 — 다시 말하기) 쓰기 0 · 다음 말로 간다",
     "[해석 못 함]" in _out and _out.index("[해석 못 함]") < _out.index("같은 것으로 —"), "")
_g = open_graph("process")
show("B202 ⓑ 말 「1 사이드 실링이랑 같은 거」 → 해석(LLM) 같다 → 패키징::사이드 실링 → Enter → 골격 ALIASES에 그 표기(합침과 같은 기록) · "
     "처분 칸 「✓ 같은 것으로 → 조립 › 패키징 › 사이드 실링」(고침 B203)",
     "해석(LLM) — 1번 = 같은 것으로 → 패키징::사이드 실링" in _out and "Side Sealing unit" in _alias("패키징::사이드 실링")
     and not _a1 and "✓ 같은 것으로 → 조립 › 패키징 › 사이드 실링" in _out
     and any(r.get("op") == PH.OP_MERGE for r in oplog.read()[_o1:]), "")
_rr = [r for r in oplog.read()[_o1:] if r.get("op") == PH.OP_REREAD]
_jig = [n for n in _g.nodes.values() if is_live(n) and n["canonical"].endswith("실링 지그")]
show("B202 ⓒ 말 「2 이건 부품이야」(「실링 지그」) → 해석 고침 카테고리 Unit → Component · Enter → 문 떠남 · 표 「✎ 해석 고침」 · "
     "기록 한 줄(표기 · 자리 · 고친 칸) · 지금의 판정 길로 그 카테고리 노드",
     "✎ 해석 고침(카테고리 Unit → Component) → 문 떠남" in _out and len(_rr) == 1
     and _rr[0]["detail"]["category"] == "Component" and _rr[0]["detail"]["parent"] == "패키징"
     and [n["category"] for n in _jig] == ["Component"],
     f"기록 {[r['detail'] for r in _rr]} · 노드 {[(n['canonical'], n['category']) for n in _jig]}")

# ⓓ 이름 직접 — 셋 다 같은 노드 · 여럿이면 목록 · ⓔ 줄 하나에 k 단독
_row = {"kind": "gate", "surface": "x", "up_name": "패키징", "skeleton": GJ.listing("패키징"), "candidates": []}
_b = io.StringIO()
with contextlib.redirect_stdout(_b):
    _t3 = [GT._target(1, _row, n) for n in ("사이드실링", "패키징::사이드 실링", "사이드 실링")]
    _many = GT._target(1, dict(_row, up_name="조립", skeleton=GJ.listing("조립")), "비전검사")
show("B202 ⓓ 이름 직접 `m 1 사이드실링` · `m 1 패키징::사이드 실링` · `m 1 사이드 실링` → 셋 다 같은 노드(띄어쓰기 · 대소문자 · 상위 접두 무시) · "
     "여럿(비전검사 — 조립 아래 둘)이면 목록을 보이고 다시",
     [(x or {}).get("canonical") for x in _t3] == ["패키징::사이드 실링"] * 3 and _many is None and "여럿 —" in _b.getvalue(), f"{_t3} · {_b.getvalue().strip()}")
_e2 = _doc("B202K", ["열 압착부"])
_n2, _out2 = _go(_e2, ["k"])
show("B202 ⓔ 줄이 하나면 번호 생략 — `k` 단독 = `k 1`(잠정 「새로 만들기」 기록 · 처분 칸에 경로 — 고침 B203)",
     PH.decided(PH.decisions(), "열 압착부", "패키징") == PH.SEEDED and "✓ 새로 만들기 → 패키징 › 열 압착부 (잠정)" in _out2, "")

_o3 = _ops()
_k3 = []
_n3, _out3 = _go(_doc("B202U", ["프레스 지그"]), ["이건 조립 아래야", ""], keep=_k3)
_ru = [r["detail"] for r in oplog.read()[_o3:] if r.get("op") == PH.OP_REREAD]
show("B202 ⓒ′ 말 「이건 조립 아래야」 → 해석 고침 위 공정 패키징 → 조립 · 그 자리로 다시 판단(조립 아래 골격 목록) · Enter → 기록 한 줄(위 공정)",
     len(_k3) == 1 and _k3[0]["up_name"] == "조립" and _k3[0]["skeleton"] == GJ.listing("조립") and (_k3[0]["llm"] or {}).get("verdict")
     and [(d["surface"], d["parent"], d["up"]) for d in _ru] == [("프레스 지그", "패키징", "조립")], f"기록 {_ru}")

# B203 ⓗ~ⓚ — 번호 하나 · 어디 밑으로(조립 아래 — 공정 단은 설 수 있고 그 아래 단은 없다) · 말로도 같은 곳 · 다섯 말
from parser.namefold import key as _key203                         # noqa: E402


def _go203(did, head, say):
    """골격 단 줄 하나 — `say(줄)`이 첫 답(판단 뒤 그 줄의 고를 곳을 보고) · 다음은 Enter · c."""
    box, rows, n = io.StringIO(), [], [0]

    def ask(q):
        n[0] += 1
        return say(rows[0]) if n[0] == 1 else "" if n[0] == 2 else "c"

    def nt(info):
        if info.get("골격단"):
            rows.extend(info["골격단"])
            return GT.loop(info["골격단"], "B203시험", title="골격 단 — 시험", ask=ask)
    with contextlib.redirect_stdout(box):
        run_document(_doc(did, [head], coord="조립"), notice=nt, allow_duplicate=True)
    return rows, box.getvalue()


def _n203(r, name):
    return next(x["n"] for x in GJ.picks(r) if x["name"] == name)

_seen = {}
_rh, _oh = _go203("B203H", "B203 지그", lambda r: _seen.update(row=dict(r)) or f"k {_n203(r, '스태킹')}")
_ph = PH.placed().get((_key203("B203 지그"), "조립")) or {}
_rq = dict(_seen["row"], done=None)
with contextlib.redirect_stdout(io.StringIO()) as _bq:
    GT._apply(1, _rq, "k", str(_n203(_rq, "비전검사")), "시험")
show("B203 ⓗ `k 1 <번호>`(골격 목록의 스태킹) → 스태킹 밑에 잠정 · 처분 칸에 경로 · 골격 단 밖 번호(비전검사 — 맨 아래 단) → 거부 · 설 수 있는 번호",
     _ph.get("under") == "스태킹" and "B203 지그" in [x["name"] for x in GJ.listing("스태킹")]
     and "✓ 새로 만들기 → 조립 › 스태킹 › B203 지그 (잠정)" in _oh and "갈 길: k" in _bq.getvalue() and not _rq.get("done"),   # 고침 B205 ③
     f"자리 {_ph} · 스태킹 번호 {_n203(_seen['row'], '스태킹')} · {_bq.getvalue().strip()[:120]}")
_pk = GJ.picks(_seen["row"])
_b2 = io.StringIO()
with contextlib.redirect_stdout(_b2):
    GT.loop([dict(_seen["row"], done=None)], "B203시험", title="t", ask=lambda q, _f=["? 1", "c"]: _f.pop(0))
_t5 = GT._target(1, _seen["row"], "5")
show("B203 ⓘ `m 1 5` · `k 1 5`가 같은 번호 목록(후보 다음 골격 · 이어지는 번호) · `? 1` 펼친 뒤에도 번호 같음",
     [x["n"] for x in _pk] == list(range(1, len(_pk) + 1)) and _t5 == _pk[4] and f"{GT._no(1)} {_pk[0]['name']} —" in _b2.getvalue(),   # 고침(B243 — `? 1` = 1번 아래 한 단)
     f"5 = {(_t5 or {}).get('name')}")
_rj, _oj = _go203("B203J", "B203 받침", lambda r: "스태킹 밑에 새로")
_pj = PH.placed().get((_key203("B203 받침"), "조립")) or {}
show("B203 ⓙ 말 「1 스태킹 밑에 새로」 → 해석 = 새로 만들기 · 부모 번호 → Enter → ⓗ와 같은 기록(스태킹 밑)",
     "1번 = 새로 만들기 → 조립 › 스태킹 › B203 받침 (잠정" in _oj and _pj.get("under") == "스태킹", f"{_pj}")
_w5 = list(GS.KEYS)
_docs = [(ROOT / "docs" / "가이드" / f).read_text(encoding="utf-8") for f in ("운영_런북.md", "인입_이해_가이드.md")]
_rx = GT._reject(1, dict(_seen["row"]), "a")
show("B203 ⓚ 처분 말 다섯이 화면(동작 줄) · 처분 칸 · 거부 문면 · 런북 · 인입 이해 가이드에서 같다 · 쓸 수 없는 글쇠 → 동작 줄을 다시",
     all(all(w in d for w in _w5) for d in _docs) and all(any(w in ln for ln in GT.acts(1, _rg)) for _rg in ([_seen["row"]]) for w in _w5[:3])
     and "이 줄은:" in _rx and all(w in _rx for w in ("새로 만들기", "같은 것으로", "버리기")), _rx)

# B204 ⓐ~ⓕ — 이름(겸 값)은 [5/8] 맨 앞 한 표 · 버린 제목은 추출 뒤 버림 · 「새로라면 어디 밑」 제안 · 맨 아래 단 자동 · 「쌍」 0 · 색
from core.build import also_gate as AG204                          # noqa: E402
from core.state import coord_acks as CA204                         # noqa: E402 — 큐 해결 기록의 열쇠(그대로)


def _doc204(did, coord, head, body, extra=()):
    """제목 하나(Unit) 아래 청크 — 본문 개체 `body`(같은 표기 Unit · 값 하나) · `extra`(다른 겸 값)."""
    loc = "H-1"
    (HINTS / f"{did}.json").write_text(json.dumps({loc: {"entities": [{"surface": body, "category": "Unit"},
                                                                      {"surface": f"{did} 값", "category": "Property"}]
                                                         + [{"surface": x, "category": "Unit"} for x in extra], "relations": []}},
                                                  ensure_ascii=False), encoding="utf-8")
    (HINTS / f"{did}@outline.json").write_text(json.dumps({f"3) {head}": {"name": head, "category": "Unit"}}, ensure_ascii=False),
                                               encoding="utf-8")
    _made.append(did)
    pcs = [{**C1, "source_locator": loc, "doc_type": "ppt_process", "process_ref": coord, "text": f"{body}의 조건은 5N이다.",
            "meta": {"section_path": f"3) {head}"}}]
    return {**PROSE, "doc_id": did, "doc_type": "ppt_process", "source_path": f"{did}.pptx", "doc_coord": coord,
            "chunks": TG.tag(pcs, nodes=TG.closed_list("process"), doc_type="ppt_process")}


def _go204(env, answer):
    """인입 — 알림 전부 · [5/8] 한 표의 줄에 `answer(줄들)`의 답을 차례로(그 뒤 c)."""
    notes, feed = [], []

    def nt(info):
        notes.append(info)
        if info.get("골격단"):
            feed.extend(answer(info["골격단"]))
            return GT.loop(info["골격단"], "B204시험", title="t", ask=lambda q: feed.pop(0) if feed else "c")
    with contextlib.redirect_stdout(io.StringIO()):
        run_document(env, notice=nt, allow_duplicate=True)
    return notes


_jn = {"n": 0}
_j0 = AG204._judge
AG204._judge = lambda *a, **k: (_jn.__setitem__("n", _jn["n"] + 1), _j0(*a, **k))[1]      # 판단 수만 센다(동작 그대로)
_na = _go204(_doc204("B204A", "스태킹", "정렬 비전", "정렬 비전", ["흡착 패드"]), lambda rows: [])
AG204._judge = _j0
_ra = [r for n in _na if n.get("추출뒤") for r in n.get("골격단") or []]
show("B204 ⓐ [3/8]에 이름 줄 0 · [5/8] 맨 앞 한 표 — 제목 · 본문 같은 표기는 한 줄(자리 「제목 · 본문」 · 행 합) · 다른 본문 겸 값 한 줄 · "
     "제목 판단은 [3/8]의 한 번(LLM 다시 0)",
     not any(n.get("단계") == "골격단" for n in _na) and sorted((r["surface"], r["where"]) for r in _ra)
     == [("정렬 비전", "제목 · 본문"), ("흡착 패드", "본문")] and _jn["n"] == 2, f"{[(r['surface'], r['where'], r['rows']) for r in _ra]} · 판단 {_jn['n']}")
_go204(_doc204("B204B", "스태킹", "버릴 제목", "버릴 제목"), lambda rows: ["d 제목일 뿐"])
_ckb = json.loads(_P.work("extract", "B204B.json").read_text(encoding="utf-8"))
_gb = open_graph("process")
show("B204 ⓑ 제목 버리기 → 그 아래 청크는 추출했고(체크포인트에 그 값) 그 결과를 버린다 — 그래프에 그 값 0",
     any(e.get("surface") == "B204B 값" for c in _ckb["candidates"] for e in c.get("entities") or [])
     and not any(n["canonical"].endswith("B204B 값") for n in _gb.nodes.values() if is_live(n)), "")
_go204(_doc204("B204C", "조립", "B204 받침대", "B204 받침대"), lambda rows: ["k"])
_pc = PH.placed().get((_key203("B204 받침대"), "조립")) or {}
show("B204 ⓒ LLM 제안 「새로라면 어디 밑」(스태킹) → `k 1`만으로 제안 부모 밑(같은 기록 꼴 — B203 ⓗ의 `k 1 <번호>` · ⓙ의 말과 같다)",
     _pc.get("under") == "스태킹", f"{_pc}")
_nd = _go204(_doc204("B204D", "스태킹", "B204 정렬 비전", "B204 정렬 비전"), lambda rows: [])
_rd = [r for n in _nd if n.get("추출뒤") for r in n.get("골격단") or []]
_ld = [r for r in (LG.read("B204D") or {}).get("rows") or [] if r.get("surface") == "B204 정렬 비전"]
_rr4 = PH.rereads().get((_key203("B204 정렬 비전"), "스태킹")) or {}
show("B204 ⓓ 제안 부모가 맨 아래 단(적층) → 처분 칸 「자동」(처분 없음) · 위 공정 기록 적층 · 그 값은 문 밖 — 판정 뒤 지금 규칙의 자리(보류 0 · "
     "맨 아래 단 아래는 자동 — A″ · 표의 B197 ⓓ와 같은 길)",
     _rd and _rd[0].get("did") == "자동" and str(_rr4.get("up")).endswith("적층")
     and __import__("cli.ops_review", fromlist=["_did"])._did(_rd[0]) in __import__("cli.provisional_ask", fromlist=["DONE"]).DONE and _ld and all(r.get("node_id") and not r.get("hold") for r in _ld),
     f"{[r.get('done') for r in _rd]} · {_rr4} · {[(r.get('verdict'), r.get('hold')) for r in _ld]}")
import ast as _ast204                                                # noqa: E402
_old = ("쌍 어긋남", "쌍별", "좌표 쌍", "쌍 줄", "쌍 확인", "쌍 정정", "쌍 묶음", "확인된 쌍", "쌍 표")
_left = []
for _f in (p for d in ("cli", "core", "parser", "kit") for p in (ROOT / d).rglob("*.py")):
    _t = _ast204.parse(_f.read_text(encoding="utf-8"))
    _doc = {id(x.body[0].value) for x in _ast204.walk(_t) if isinstance(x, (_ast204.Module, _ast204.FunctionDef, _ast204.ClassDef))
            and x.body and isinstance(x.body[0], _ast204.Expr) and isinstance(x.body[0].value, _ast204.Constant)}
    _left += [f"{_f.relative_to(ROOT)}:{n.lineno}" for n in _ast204.walk(_t) if isinstance(n, _ast204.Constant) and id(n) not in _doc
              and isinstance(n.value, str) and n.value not in ("쌍별", CA204.DECISION) and "카테고리" not in n.value and any(w in n.value for w in _old)]   # 열쇠 「쌍별」 · 카테고리 쌍은 다른 뜻
_pv = AS197_ = __import__("core.build.also_stage", fromlist=["pair_rows"])
show("B204 ⓔ 화면 · 문면에 좌표 「쌍」 0(문자열 상수 — 코드 이름 · 큐 kind · 기록 열쇠 밖) · 「공정별 예고」 · 쌍별 예고 판단 이름이 다섯 말",
     not _left and ("노칭 › 사람 버리기", 1) in _pv.pair_rows({"x": ("노칭", "drop")}) and "공정별 예고" in __import__("inspect").getsource(
         __import__("cli.also_screen", fromlist=["x"]).preview_screen), f"{_left[:5]}")


class _Tty(io.StringIO):
    def isatty(self):
        return True


_rf = [dict(_rd[0], done=None, did=None, llm={"verdict": "같다", "confidence": 0.9, "why": "w", "candidates": []}),
       dict(_ra[0], llm={"verdict": "다르다", "confidence": 0.5, "why": "w", "candidates": []}, done="✓ 버리기(x)")]
_plain = "\n".join(GT.lines(_rf, "t") + [GT._reject(1, _rf[0], "a")])
_tt = _Tty()
with contextlib.redirect_stdout(_tt):
    _col = "\n".join(GT.lines(_rf, "t") + [GT._reject(1, _rf[0], "a")])
_K = _screen.KINDS
_c = lambda k: "".join(_screen._C[x] for x in _K[k])                                                   # noqa: E731
show("B204 ⓕ 색 — 파이프 출력에 ANSI 0 · 터미널에서 판단 같다 = 붙음 색 · 다르다 = 새로 생김 색 · 처분 ✓ = 붙음 색 · 거부 = 실패 색 · 머리 = head",
     "\x1b[" not in _plain and all(_c(k) in _col for k in ("match", "new", "fail", "head")), "")

# B204 ⑥ 한 줄씩 — i/n · 처분한 줄 다시 0 · `k <번호>` = 고를 곳 그 번호 밑 · 거부 · 결과는 물음 바로 위(표 다시 0) · 판단 기억 안내 · 「다시」 = LLM 1
_e6 = _doc204("B204F", "조립", "B204 바탕", "B204 바탕", ["B204 가", "B204 나", "B204 다", "B204 라"])
_go204(_e6, lambda rows: [])                                         # 첫 인입 — 판단 기억이 선다(처분 없이 c)
_box6, _seg6, _m6, _mb6 = io.StringIO(), [], {}, GJ._memo_path().read_bytes()
_f6 = ["a", lambda rs: f"k {_m6.setdefault('n', next(x['n'] for x in GJ.picks(rs[0]) if x.get('host') and x['n'] > 1))}",
       "d 시험", "u", GT.AGAIN, "d 시험", "s", "5", "d 시험", "c"]


def _ask6(q):
    _seg6.append(_box6.getvalue())
    a = _f6.pop(0) if _f6 else "c"
    return a(_m6["rows"]) if callable(a) else a


def _nt6(info):
    if info.get("골격단"):
        _m6.update(rows=info["골격단"], calls=dict(GJ.CALLS))
        return GT.loop(info["골격단"], "B204시험", title="t", ask=_ask6)


with contextlib.redirect_stdout(_box6):
    run_document(_e6, notice=_nt6, allow_duplicate=True)
_o6, _r60 = _box6.getvalue(), _m6["rows"][0]
_x6 = [_seg6[i + 1][len(_seg6[i]):] for i in range(2)]
_pk6 = next(x for x in GJ.picks(_r60) if x["n"] == _m6["n"])
show("B204 ⑥ 이름 다섯 → 1/5 ~ 5/5 한 줄씩 · 처분한 줄은 다시 그리지 않는다(다시 연 5만 둘) · `k <번호>` → 고를 곳 그 번호 밑 · 거부 · 결과 줄이 "
     "물음 바로 위(사이에 표 다시 0) · 판단 기억 줄에 「지난 판단 · 다시」 · 「다시」 → LLM 1(첫 판단 0 · 기억 그대로)",
     len(_m6["rows"]) == 5 and [_o6.count(f"── {i}/5") for i in range(1, 6)] == [1, 1, 1, 1, 2]
     and (PH.placed().get((_key203(_r60["surface"]), _r60.get("up_name"))) or {}).get("under") == _pk6["canonical"]
     and "[거부]" in _x6[0] and "── " not in _x6[0] and _x6[1].index("✓ 새로 만들기") < _x6[1].index("── 2/5") and _x6[1].count("── ") == 1
     and "지난 판단" in _o6 and f"「{GT.AGAIN}」" in _o6 and GJ.CALLS["다시 판단"] - _m6["calls"]["다시 판단"] == 1
     and GJ.CALLS["첫 판단"] == _m6["calls"]["첫 판단"] and GJ._memo_path().read_bytes() == _mb6 and "처분 요약 —" in _o6,
     f"줄 {len(_m6['rows'])} · 머리 {[_o6.count(f'── {i}/5') for i in range(1, 6)]} · 호출 {GJ.CALLS} · 앞 {_m6['calls']}")

# ⓗ 청크 목차 라벨 200자 → 132칸 안 앞 · 끝 · 가운데 … · 추출 진행 표에 「붙을 노드」(청크 목차의 좌표와 같은 값)
_lab = "앞머리" + "가" * 194 + "끝꼬리"
_tl = IS.toc_lines({"목차": [(1, _lab, "패키징", "부름", 10)]})[1]
_cell = _screen.cut_mid(_lab, IS.LABEL_W)
_xn = [i for i in _all0 if i.get("단계") == "추출청크"]
show("B202 ⓗ 청크 목차 라벨 200자 → 132칸 안에 앞 · 끝이 남고 가운데 「…」 · 추출 진행 표에 「붙을 노드」 칸 · 청크마다 그 값 = 청크 목차의 좌표",
     _cell.startswith("앞머리") and _cell.endswith("끝꼬리") and "…" in _cell and _screen.w(_cell) <= IS.LABEL_W and _cell in _tl
     and "붙을 노드" in [c[0] for c in XS.extract_table().cols] and _xn and all(i.get("좌표") == "패키징" for i in _xn),
     f"폭 {_screen.w(_cell)} · 좌표 {[i.get('좌표') for i in _xn][:3]}")

# ────────────────────────────────────────────────────────────── B227 산문의 공정 좌표 · 골격 칸 후보 · 찾기
print("\n■ B227 — 산문 문서 좌표는 힌트(자동 0 · 물려받기 끔) · 골격 칸 후보와 찾기는 골격 전체에서")
from cli import doc_coord as DC                                                         # noqa: E402
from core.build import extract as EX227                                                 # noqa: E402
_s227 = json.loads(_sp.read_text(encoding="utf-8"))                # 창작 골격 — 폴딩 · 인스펙션(같은 단 · 별도) › 치수 Vision Unit · 스태킹 › Unloading Unit
for _it in _s227["TREE"][0]["조립"]:
    if isinstance(_it, dict) and "스태킹" in _it:
        _it["스태킹"].append("Unloading Unit")
_s227["TREE"][0]["조립"] += [{"폴딩": ["폴딩 정렬"]}, {"인스펙션": ["치수 Vision Unit"]}]
_s227["ALIASES"] = {k: [a for a in v if a != "폴딩"] for k, v in _s227["ALIASES"].items()}   # 창작 이름 「폴딩」 — 겹치는 별칭을 뺀다
_sp.write_text(json.dumps(_s227, ensure_ascii=False, indent=2), encoding="utf-8")
bootstrap("process", echo=False)
_b227 = io.StringIO()
with contextlib.redirect_stdout(_b227):
    _d1 = DC.decide("B227_폴딩_자료.pptx", "B227A", ask=True, write=False, prose=True)
    _d2 = DC.decide("B227_폴딩_자료.xlsx", "B227B", ask=True, write=False)
    _d3 = DC.decide("B227_폴딩_자료.pptx", "B227C", spec="폴딩", ask=False, write=False, prose=True)
    _tty0, _ans0 = _screen.sys.stdin, _screen.answer
    _screen.sys.stdin, _screen.answer = type("T", (), {"isatty": lambda self: True})(), lambda *a, **k: ""
    _d4 = DC.decide("B227_폴딩_자료.pptx", "B227D", ask=True, write=False, prose=True)
    _screen.sys.stdin, _screen.answer = _tty0, _ans0
show("B227 ⓐ 문서 좌표 — 산문 비대화형은 파일명 제안을 걸지 않음 + 안내 줄 · 표는 지금처럼 파일명 · `--coord 폴딩`은 걸림 · 대화형은 물음(Enter = 수락)",
     _d1 == (None, "없음") and "문서 좌표 — 없음 (산문 — 파일명 제안 '폴딩'는 걸지 않는다 · 공정 문서면 --coord 폴딩)" in _b227.getvalue()
     and _d2 == ("폴딩", "파일명") and _d3[0] == "폴딩" and _d4 == ("폴딩", "사람"), f"{_d1} · {_d2} · {_d3} · {_d4}")
_nd = TG.closed_list("process")
_pc = [{"section": "덱 > 인스펙션 결과", "process_ref": "인스펙션", "meta": {"slide": 1}},          # 덱이 정한 인스펙션 쪽
       {"section": "덱 > 비교", "process_ref": ["폴딩", "인스펙션"], "meta": {"slide": 2}},       # 둘 다 쪽
       {"section": "덱 > 인증", "process_ref": [], "meta": {"slide": 3}},                       # 공정 없음 쪽
       {"section": "개요 > 인스펙션 > 측정", "meta": {}},                                       # 덱 밖 구간 — 골격 전체에서
       {"section": "개요 > 비전 검사", "meta": {}}]                                            # 공유 별칭(노칭 · 스태킹 · 탭용접)
_dk = {1: {"processes": ["인스펙션"]}, 2: {"processes": ["폴딩", "인스펙션"]}, 3: {"processes": []}}
_pr = TG.coord_from_section(_pc, nodes=_nd, doc_coord="폴딩", deck=_dk, prose=True)
_tb = TG.coord_from_section(_pc, nodes=_nd, doc_coord="폴딩", deck=_dk)
_ps = TG.coord_from_section(_pc[4:], nodes=_nd, doc_coord="스태킹", prose=True)
_cnt = DC.coord_counts({"chunks": _pr})
show("B227 ⓑ 좌표 — `--coord 폴딩`이어도 인스펙션 쪽은 인스펙션 · 둘 다 쪽은 둘 · 공정 없음 쪽은 비움(coord_none · 좌표 줄 「비움」) · 덱 밖 구간도 "
     "골격 전체에서(인스펙션) · 공유 별칭은 문서 좌표 쪽만(스태킹이면 스태킹::비전검사 · 폴딩이면 건너뛰고 문서 좌표) · 표는 공정 없음 쪽도 "
     "물려받음 · 추출 후보는 그 좌표로만",
     [p.get("process_ref") for p in _pr] == ["인스펙션", ["폴딩", "인스펙션"], [], "인스펙션", "폴딩"]
     and [bool(p["meta"].get("coord_none")) for p in _pr] == [False, False, True, False, False] and _cnt.get("비움") == 1
     and _tb[2]["process_ref"] == "폴딩" and _tb[2]["meta"].get("coord_from_doc") and _ps[0]["process_ref"] == "스태킹::비전검사"
     and EX227._subtree("인스펙션", _nd) == ["인스펙션", "인스펙션::치수 Vision Unit"],
     f"산문 {[p.get('process_ref') for p in _pr]} · 표 {[p.get('process_ref') for p in _tb]} · 공유 {_ps[0].get('process_ref')} · "
     f"후보 {EX227._subtree('인스펙션', _nd)} · {DC.coord_line({'chunks': _pr}).strip()}")
_r1 = {"kind": "gate", "surface": "cell unloading", "up_name": "폴딩", "candidates": []}
_r2 = {"kind": "gate", "surface": "dimension vision", "up_name": "폴딩", "candidates": []}
GJ.judge([_r1, _r2], live=True)
_near = lambda r: [x["name"] for x in r["skeleton"] if x.get("near")]      # noqa: E731
_b3 = io.StringIO()
with contextlib.redirect_stdout(_b3):
    GT._seek(_r2, "인스펙션")
    _x2 = GT._target(1, _r2, "치수 Vision Unit")
    GT._apply(1, _r2, "m", "치수 Vision Unit", "B227시험")
    _amb = GT._target(1, dict(_r1, found=[]), "비전검사")
_seek = [ln.strip() for ln in _b3.getvalue().splitlines() if "인스펙션" in ln]
show("B227 ⓒ 골격 칸 — 위 공정 폴딩인 줄 「cell unloading」 후보에 Unloading Unit · 「dimension vision」 후보에 치수 Vision Unit(낱말) · "
     "`? 인스펙션` → 경로 · 하위 번호 · `m 치수 Vision Unit` → 연결(별칭 기록) · 이름이 여럿이면 번호 목록 · 판단 기억 열쇠에 후보 판",
     "Unloading Unit" in _near(_r1) and "치수 Vision Unit" in _near(_r2) and len(_seek) >= 2 and any("치수 Vision Unit" in s for s in _seek)
     and (_x2 or {}).get("canonical") == "인스펙션::치수 Vision Unit" and "dimension vision" in _alias("인스펙션::치수 Vision Unit")
     and _amb is None and "여럿" in _b3.getvalue() and GJ.version(_r1["skeleton"]) != GJ.version(GJ.listing("폴딩")),
     f"후보 {_near(_r1)} · {_near(_r2)} · 찾기 {_seek} · 별칭 {_alias('인스펙션::치수 Vision Unit')} · "
     f"{[ln.strip() for ln in GT.row_lines(1, _r1) if '추린 후보' in ln][:1]}")

# ── B243 골격 칸 처분 화면 — 위 공정 자신이 고를 곳 맨 앞 · `?` 단계 · 칸 너비(창작: 아래가 빈 위 공정 「라미네이션」 · 골격 밖 위 공정 · 긴 표기)
_seed["TREE"][0]["조립"].append("라미네이션")
_sp.write_text(json.dumps(_seed, ensure_ascii=False, indent=2), encoding="utf-8")
bootstrap("process", echo=False)
_r243 = [{"kind": "gate", "surface": s, "up_name": u, "candidates": []} for s, u in (("라미 보조 지그", "라미네이션"), ("프레스 세척", "없는공정"),
                                                                                  ("Electrode Sheet Auto Loading Unit", "노칭"),
                                                                                  ("타발 부품", next(x["canonical"] for x in GJ.listing(None) if x["host"] is False)))]
GJ.judge(_r243, live=True)
_ln243 = [_screen.strip_ansi(x) for x in GT.row_lines(1, _r243[0])]
with contextlib.redirect_stdout(io.StringIO()) as _b243:
    GT._apply(1, _r243[0], "k", "1", "B243시험")
    GT._apply(4, _r243[3], "k", "1", "B243시험")
show("B243 ⓑ 위 공정 — 아래가 빈 위 공정 「라미네이션」이 고를 곳 1번(표 · k 안내 같은 번호) · `k 1` → 그 밑에 잠정 · 전역 맨 아래 단이면 갈 길 안내",
     GJ.picks(_r243[0])[0]["name"] == "라미네이션" and any("위 공정 ① 라미네이션 (k 1 = 그 밑에 새로)" in x for x in _ln243)
     and any("k 1 하위로(라미네이션 밑)" in x for x in _ln243) and any(v.get("under") == "라미네이션" for v in PH.placed().values())
     and "✓ 새로 만들기 → 조립 › 라미네이션 › 라미 보조 지그 (잠정)" in str(_r243[0].get("done")) and "갈 길: k 1 뒤" in _b243.getvalue()
     and not _r243[3].get("done"), f"{_ln243[:4]} · {_r243[0].get('done')} · {_b243.getvalue()[-300:]}")
_pk243 = next(x["n"] for x in GJ.picks(_r243[1]) if x["name"] == "패키징")
with contextlib.redirect_stdout(io.StringIO()) as _q243:
    [GT._stage(*a) for a in ((_r243[1],), (_r243[2],), (_r243[1], _pk243))]       # `?` 둘 · `? <번호>` 하나
_n243 = next(x["n"] for x in GJ.picks(_r243[1]) if x["name"] == "파우치 포밍")
_qq = _q243.getvalue().split("     ① 노칭 —")
show("B243 ⓒ `?` 단계 — 위 공정이 골격 밖이면 맨 위 단 아래 첫 단(공정 그룹 다섯 · 잎 0 · 더 아래 수) · 위 공정이 있으면 그것 + 바로 아래 한 단 · "
     "`? <번호>`는 그 아래 한 단 — 그 번호로 `k` · `m`이 같은 노드",
     all(f" {g} — 조립 › {g} · " in _qq[0] for g in ("노칭", "스태킹", "탭용접", "패키징", "라미네이션")) and "파우치 포밍" not in _qq[0]
     and "더 아래 — 깊이 3" in _qq[0] and "① 노칭 — 조립 › 노칭" in _q243.getvalue() and "노칭 타발 — 조립 › 노칭 › 노칭 타발" in _qq[1]
     and f"{GT._no(_n243)} 파우치 포밍 — 조립 › 패키징 › 파우치 포밍" in _q243.getvalue()
     and GT._target(2, _r243[1], str(_n243))["canonical"] == next(x for x in GJ.picks(_r243[1]) if x["n"] == _n243)["canonical"],
     _q243.getvalue()[-700:])


def _tty243(cols):                          # pty 자식이 그 줄을 그린다(터미널일 때만 칸이 넓어진다) — 열 수는 `COLUMNS`
    import os as _o, pty, subprocess as _sp243
    m, s_ = pty.openpty()
    code = ("from core.state import gate_judge as GJ; from cli import gate_table as GT; r = {'kind': 'gate', 'surface': 'Electrode Sheet Auto "
            "Loading Unit', 'up_name': '노칭', 'candidates': []}; GJ.judge([r], live=False); print(chr(10).join(GT.row_lines(3, r)))")
    _sp243.run([sys.executable, "-c", code], cwd=str(ROOT), stdout=s_, stderr=s_, stdin=_sp243.DEVNULL, env={**_o.environ, "COLUMNS": str(cols)})
    _o.close(s_)
    out = b""
    with contextlib.suppress(OSError):
        while (b := _o.read(m, 4096)):
            out += b
    return _screen.strip_ansi(out.decode("utf-8", "replace"))


_w243, _s243, _p243 = _tty243(260), _tty243(150), "\n".join(_screen.strip_ansi(x) for x in GT.row_lines(3, _r243[2]))
show("B243 ⓓ 칸 너비 — 넓은 터미널은 표기 33자 전문(전문 줄 0) · 좁은 터미널은 「표기 전문」 한 줄 · 비대화형은 지금 너비(18자 칸 · 전문 줄 0)",
     " Electrode Sheet Auto Loading Unit " in _w243 and "전문:" not in _w243 and "표기 전문: Electrode Sheet Auto Loading Unit" in _s243
     and "Electrode Sheet A… 행" in _p243 and "전문:" not in _p243, f"{_w243[:300]} ‖ {_s243[:400]}")

# B254 ④ 사람이 친 이름은 LLM이 읽는다(문서 좌표 답 · 처분 m · p 뒤 부모 — 한 함수 `provisional_ask.read_name`)
from cli import doc_coord as DC254, provisional_ask as PA254   # noqa: E402
_n254, _q254, _x254 = GS.CALLS["말 해석"], [], []
_ask254 = lambda q: _q254.append(q) or ""                       # noqa: E731 — 되보임에 Enter
_dc254 = [DC254._resolve(x, DC254._nodes(), ask=_ask254) for x in ("노칭::노칭 타발", "노칭 쪽 타발기")]
_c254 = GS.CALLS["말 해석"] - _n254
with contextlib.redirect_stdout(io.StringIO()) as _b254:
    try:
        DC254._resolve("노칭 쪽 엉뚱한 기계", DC254._nodes(), ask=_ask254)
    except SystemExit as e:
        _x254.append(str(e))
    _m254 = PA254.decide({"kind": "gate", "surface": "B254 타발 장치", "up_name": "노칭", "candidates": []}, "B254시험", ask=_ask254,
                         answer="m 노칭 쪽 타발기")
show("B254 ⓓ 친 이름 — 정확 → LLM 0 · 「노칭 쪽 타발기」 → LLM이 목록에서 고름 → 되보임 → Enter 적용(문서 좌표 · 처분 m 같은 함수) · 목록 밖 대상 → 버림",
     _dc254 == ["노칭::노칭 타발"] * 2 and _c254 == 1 and "이렇게 읽었다 — '노칭 쪽 타발기' → 노칭::노칭 타발" in _q254[0]
     and _x254 and "고르지 못했다" in _b254.getvalue() and _m254[0] == "합침" and "→ 노칭::노칭 타발" in _b254.getvalue(),
     f"{_dc254} · LLM {_c254} · {_x254} · {_m254} · {_b254.getvalue()[-300:]}")

init.init(fresh_=True, all_=True)
for d in set(_made):
    (HINTS / f"{d}.json").unlink(missing_ok=True)
    (HINTS / f"{d}@outline.json").unlink(missing_ok=True)
done()
