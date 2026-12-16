# -*- coding: utf-8 -*-
"""G6 — **쪽 해석 — 「PPT · PDF 해석 먼저 길」 R1**(B233 · 시험 운행 `ingest-file … --split-only --interpret`) — 고르기(멈춤 · 쪽 문서만) ·
재료(첫 부름 원본 0 · 화살촉 · 회전 · 덱 칸 공정 표기 0 · 앞 쪽 늘 · 다음 쪽 제목) · 블록 · 검사(틀린 칸만 버림 · 인용 불일치 · 노드 아님) ·
부분 보기(원본 · 영역 렌더 실제 · 다섯째 버림 · 캡처 자름) · 보존(같은 입력 LLM 0 · 앞 쪽에 기댄 쪽만 다시) · 사람 고침(`@해석` — 다시 ·
자세히 · `@판독 지움` 존중) · **옛 판독 보존분 · 기본 길은 그대로**. 창작 표본: 부록 A 사례 넷 덱(`make_ppt.build_interpret`) · 사례 2 PDF 두 쪽.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g65_common import *          # noqa: F401,F403 — 바닥은 하나다
from g65_common import _P, done   # noqa: F401 — `*`는 밑줄 이름을 건너뛴다
from g6_common import _run        # noqa: E402 — CLI(답이 있으면 pty)

sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
import make_pdf                                                    # noqa: E402
import make_ppt                                                    # noqa: E402
from core.build import interpret as IT                             # noqa: E402
from core.build import reading as RDB                              # noqa: E402
from core.build import structure as SR                             # noqa: E402
from core.state import fixtures as _FX                             # noqa: E402
from parser import interpret as PI                                 # noqa: E402
from parser.reader import read                                     # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="b233_"))
PPT, PDF = make_ppt.build_interpret(TMP / "B233S.pptx"), make_pdf.build_interpret(TMP / "B233P.pdf")
S = ("ingest-file", str(PPT), "--doc-type", "b233s", "--allow-mock")
P = ("ingest-file", str(PDF), "--doc-type", "b233p", "--allow-mock")
RD_HINT = _FX.EXTRACT_HINTS / "B233S@reading.json"
RD_HINT.write_text(json.dumps({"pages": {str(i): {"figures": [], "relations": [], "summary": [{"text": f"{i}장 판독", "boxes": [f"S{i}-T1"]}]}
                                         for i in range(1, 6)}}, ensure_ascii=False), encoding="utf-8")


def env(doc):
    return json.loads(_P.work("interpret", f"{doc}.json").read_text(encoding="utf-8"))


def pages(doc):
    return {e["page"]: e for e in env(doc)["interpret"]["pages"]}


def kept_frame(doc, frame):
    from parser import struct_map
    k = (struct_map.load_kept(doc, struct_map.source_hash(str(PPT if doc == "B233S" else PDF))) or {}).get(frame)
    return hashlib.sha256(json.dumps(k, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest() if k else None


print("\n■ B233 — 쪽 해석 R1: 고르기 · 재료 · 블록 · 검사 · 부분 보기 · 보존 · 사람 고침")
for a in (("init", "--fresh", "--all"), ("bootstrap",)):
    _run(*a)
for dt, f in (("b233s", PPT), ("b233p", PDF)):
    _run("register", "generate", dt, "process", str(f), "--use-basic", "--allow-mock")
    _run("register", "confirm", dt, "--by", "시험", "--allow-mock")
_o0 = [_run(*S, "--split-only") for _ in range(2)]                # 지금 길 — 판독 보존분이 선다 · 둘째는 재사용(대조의 바닥)
RD0, MD0 = kept_frame("B233S", "reading"), _P.export("split_B233S.md").read_bytes()
_on = _run(*S, "--interpret")
_ox = _run("ingest-file", str(ROOT / "tests" / "fixtures" / "raw" / "CP01.xlsx"), "--allow-mock", "--split-only", "--interpret")
_o1 = _run(*S, "--split-only", "--interpret")
E1 = pages("B233S")
show("B233 ⓐ 고르기 — --split-only 없이 멈춤 문면 · 엑셀은 한 줄 안내 뒤 지금처럼 · PPT는 해석 길(판독 블록 0 · 해석 블록 · 봉투는 work/interpret/)",
     "[해석] --interpret는 시험 운행이라 --split-only와만" in _on and "[해석] 쪽 문서(PPT · PDF)가 아니라 해석 없음" in _ox
     and "reading" not in env("B233S") and len(E1) == 5 and "해석 — 쪽 5 · 부름 5" in _o1, _on.strip().splitlines()[-2:])

# ⓑ 재료 — 기록하는 해석 함수로 훅을 직접(LLM 0)
_seen = []


def _rec(doc_id, inp, **kw):
    _seen.append((inp, kw))
    return {"head": {"title": None, "role": "", "continues": False, "inherited": []}, "summary": [{"text": f"요약 {inp['page']}", "boxes": []}]}


_rec.key = lambda: {"prompt_version": "t"}
_dk = json.loads((_FX.EXTRACT_HINTS / "B233S@deck.json").read_text(encoding="utf-8"))
PI.hook(_rec, "B233S", str(PPT), read(str(PPT)), {"결정": {s["slide"]: s for s in _dk["slides"]}, "개요": _dk["overview"]})
_in = {i["page"]: i for i, _k in _seen}
_m5 = [b for b in _in[5]["boxes"] if b["kind"] == "표시"]
show("B233 ⓑ 재료 — 첫 부름 원본 0(자세히 없음) · 표시에 arrow(end) · 덱 칸에 processes 0 · 앞 쪽 원문(이어짐과 무관 · B257) · 다음 쪽 제목",
     all(not k["detail"] for _i, k in _seen) and all(not e.get("attached") for e in E1.values()) and len(_m5) == 3
     and {b.get("arrow") for b in _m5} == {"end"} and all("processes" not in (i["deck"] or {}) for i in _in.values())
     and _in[1]["previous"] is None and all(b["text"] in _in[3]["previous"] for b in _in[2]["boxes"] if b.get("text"))
     and _in[2]["next_title"] == "B라인 증설 투자 지연 이슈"
     and _in[5]["next_title"] is None, [(b["id"], b.get("arrow")) for b in _m5])

_md = _P.export("split_B233S@interpret.md").read_text(encoding="utf-8")
_nm = [m for e in E1.values() for x in e.get("numbers") or [] for m in x.get("marks") or []]
show("B233 ⓒ 블록 · 검사 — 그림 하나가 상자 넷(사례 4) · 없는 상자 · 원문 밖 표기 · 목록 밖 성격만 버림 · 인용 불일치(인용 비움) · 측정은 노드 아님 · "
     "md에 [해석] 다섯 · 파일 요약",
     E1[5]["figures"][0]["boxes"] == ["S5-P1", "S5-P2", "S5-P3", "S5-P4"] and E1[2]["dropped"].get("detail") == 1
     and E1[3]["dropped"].get("objects") == 1 and E1[4]["dropped"].get("numbers") == 1 and len(E1[3]["objects"]) == 4
     and {"인용 불일치", "노드 아님"} <= set(_nm) and not [x for x in E1[5]["numbers"] if "인용 불일치" in (x.get("marks") or []) and x["quote"]]
     and _md.count("[해석]") == 5 and "## 파일 전체 요약" in _md and "없는 대상" not in _md
     and E1[2]["head"]["inherited"] and _md.startswith("# 구조 확인 — B233S"), {p: E1[p]["dropped"] for p in (2, 3, 4)})

_op = _run(*P, "--split-only", "--interpret")
EP = pages("B233P")
_cut = IT.parts({"page": 2, "boxes": [{"id": "S2-CH1", "kind": "chart", "rel": [0.1, 0.4, 0.8, 0.5]}]},
                [{"boxes": ["S2-CH1"], "area": None, "why": "시험"}], None, {}, b"\x89PNG")
show("B233 ⓓ 부분 보기 — closer 쪽만 둘째 부름(사례 4 원본 · 사례 1 영역 렌더 — soffice 변환 PDF의 clip) · 둘째 답 closer 무시 · PDF 쪽 렌더 넷 · "
     "다섯째 버림 · 렌더 못 하면 캡처 자름 · 셈 줄",
     [c["how"] for c in E1[5]["closer"]] == ["원본"] and [c["how"] for c in E1[2]["closer"]] == ["렌더"]
     and [c["area"] for c in E1[2]["closer"]] == [[0.4, 0.55, 0.95, 0.9]] and "원본을 봤다" in E1[5]["detail"][3]["text"]
     and [c["how"] for c in EP[2]["closer"]] == ["렌더"] * 4 and EP[2]["dropped"].get("자세히") == 1
     and _cut[0][2] == "캡처 자름" and "부분 보기 2쪽 · 부분 2개 · 원본 1 · 렌더 1 · 캡처 자름 0" in _o1, [c["how"] for c in EP[2]["closer"]])

_o2 = _run(*S, "--split-only", "--interpret")
_c2 = env("B233S")["interpret"]["counts"]
IT.record_fix("B233S", 1, {"action": "다시", "hint": "첫 사례를 함께 소개하라"})
_run(*S, "--split-only", "--interpret")
E3 = pages("B233S")
IT.record_fix("B233S", 5, {"action": "자세히", "box": "S5-P3"})
_run(*S, "--split-only", "--interpret")
E4 = pages("B233S")
show("B233 ⓔ 보존 — 같은 입력 재실행 LLM 0(쪽 · 부분 보기 · 파일 요약) · 1쪽 다시 → 1쪽만(다음 쪽은 앞 쪽 원문을 받아 재사용 — B257) · "
     "5쪽 자세히 → 그 쪽만 · 첫 부름에 원본",
     "해석 — 쪽 5 · 부름 0 · 재사용 5" in _o2 and _c2["파일 요약"] == "재사용" and _c2["부분"] == 2
     and [E3[p]["reused"] for p in range(1, 6)] == [False, True, True, True, True] and E3[1]["hint"]
     and [E4[p]["reused"] for p in range(1, 6)] == [True, True, True, True, False] and E4[5]["attached"] == ["원본"],
     [E3[p]["reused"] for p in range(1, 6)])

_o5 = _run(*S, "--split-only", "--step", "--interpret", answers="c\nc\n3 다시 대응을 먼저 말하라\nc\n" + "c\n" * 4)
show("B233 ⑧ 화면 — --step이면 해석 블록 · 파일 요약 · 「<쪽> 다시 <말>」이 @해석에 남고 그 쪽만 다시",
     "## 파일 전체 요약" in _o5 and "[해석]" in _o5 and "고침 — 쪽 3 다시" in _o5
     and (SR.fixes_of("B233S").get(IT.FRAME) or {}).get(3, {}).get("hint") == "대응을 먼저 말하라"
     and not (SR.fixes_of("B233S").get(RDB.FRAME) or {}), _o5.strip().splitlines()[-3:])

RDB.record_fix("B233P", 1, {"action": "지움"})
_run(*P, "--split-only", "--interpret")
_o6 = _run(*S, "--split-only")
_pr = json.loads(_P.work("parsed", "B233S.json").read_text(encoding="utf-8"))
show("B233 ⓔ 옛 판독 — 해석 실행 뒤 기본 길은 판독 재사용(LLM 0) · 판독 보존분 해시 · 지금 md 그대로 · @판독 지움 쪽은 해석도 건너뜀",
     all(e.get("reused") for e in _pr["reading"]["pages"]) and "interpret" not in _pr and kept_frame("B233S", "reading") == RD0
     and _P.export("split_B233S.md").read_bytes() == MD0 and pages("B233P")[1].get("deleted"), _o6.strip().splitlines()[-2:])

_pt = (ROOT / "prompts" / "2.4_interpret.md").read_text(encoding="utf-8")
show("B233 ⓕ 지시문 — 도메인 낱말 0 · 120줄 이하 · 판 i-1.0",
     not re.search(r"공정|설비|불량|금형|용접|노칭|스태킹|층\b|골격", _pt) and len(_pt.splitlines()) <= 120 and "version: i-1.0" in _pt)

RD_HINT.unlink(missing_ok=True)
shutil.rmtree(TMP, ignore_errors=True)
done()
