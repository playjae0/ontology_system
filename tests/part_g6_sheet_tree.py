# -*- coding: utf-8 -*-
"""G6 — **시트 목차 — 비교용 그림자**(B230) — 재료(초안 결론 0 · 묶음 사실 · 앞 시트 참고) · 판단(mock 힌트 — 형식 위반이면 한 번 더) ·
검사(버림 + 판단 필요 · 일관성 표시 · 힌트 대조) · 비교 명령 `parse compare`(예고 · `--yes` · 요약 · 다른 줄 표 · 지금 없음 · 옛 확정 · 명령 ·
길이 초과 · md · json) · **지금 길의 보존분 · 확정 · 고침 · 청크 · 그래프는 비교 전 · 뒤 같다**.
창작 시트 다섯(요청문 그대로): ⓐ 「14) 가. 15)」 끊긴 꼴 ⓑ 시트 이름 줄 R1 · 양식 R2 · 머리 R3 ⓒ 제목 아래 「1)~10)」 항목 줄 ⓓ 같은 서명에
대상 · 설명 섞임 ⓔ 보기 상한을 넘는 긴 시트.
B231 — 재료(글자 수 · 칸 · 개요n · 번호 없는 긴 줄 접기) · Word · 계약 꼴(청크 꽂힘 · 경계 없음 · 코드 분할) · 새+명령 · 힌트 전후 ·
청크 분포 · 시트 사이 어긋남 · unsure · 참고는 확정 시트만 · 재사용 · `--again` · 지금 길 ⑧(옛 판 확정 그대로). 시트 둘 더(같은 「가.」가
다른 깊이 · 번호 없는 긴 줄 덩어리) · 창작 Word(개요 수준 · 굵게 · 번호 목록).
B234 — 새 길 청크 조립(경로 · 자기 글 · 경계 앞 글) · 크기는 코드 · cut 0 다시 묻기 0 · 힌트는 그 시트만 · 화면.
B232 — 새 길을 인입에 선택지로(`--structure tree` — `--split-only`와만 · 손잡이보다 옵션) · 사다리 0 · 후처리 0 · cut 경계 · 재사용 ·
말은 그 시트만(반영 줄) · 명령 · tree 확정 · 이전 길 확정 비교 · 기본 길은 tree 확정을 안 읽는다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g65_common import *          # noqa: F401,F403 — 바닥은 하나다
from g65_common import _P, done   # noqa: F401 — `*`는 밑줄 이름을 건너뛴다

from openpyxl import Workbook                            # noqa: E402
from cli import structure_compare as CMP                 # noqa: E402
from core.build import sheet_tree as T, structure as SR  # noqa: E402
from core.state import fixtures as _FX                   # noqa: E402
from parser.struct_rule import labels_hash as SR_labels_hash   # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="b230_"))
DOC = TMP / "B230X.xlsx"
SHEETS = [("끊긴꼴", ["14) 검사 기준", "가. 외관 검사", "외관은 육안으로 확인한다", "나. 치수 검사", "치수는 캘리퍼스로 잰다",
                    "15) 포장 기준", "포장은 진공 포장으로 한다"]),
          ("RFQ요약", ["RFQ요약", "양식 RF-01 · 작성일 2026-12-01", "조립 설비 견적 요청", "1. 공급 범위", "노칭 설비 1식", "2. 납기",
                     "발주 후 6개월"]),
          ("항목열", ["1. 공급 품목"] + [f"{i}) 부품 {i}번 사양 확인" for i in range(1, 11)] + ["2. 시운전", "시운전은 현장에서 한다"]),
          ("섞임", ["1. 노칭기", "노칭 속도 60 ppm", "2. 일반 사항", "본 사양은 견적용이다", "3. 스태킹기", "적층 정밀도 0.1 mm",
                  "4. 품질 요구", "불량률 0.1% 이하"]),
          ("깊이다름", [["가. 일반 기준", "비고"], "본문 하나", "나. 특별 기준", "본문 둘"]),
          ("긴줄", ["1. 상세 설명"] + [x for k in "가나다" for x in [f"{k}. 상세 {k}"]
                                         + [f"상세 문장 {i}번 — " + "설비의 운전 조건과 점검 주기를 함께 적는다 " * 3 for i in range(1, 101)]]),
          ("긴시트", ["1. 긴 목록"] + [f"본문 줄 {i}" for i in range(1, 651)])]
wb = Workbook()
wb.remove(wb.active)
for name, lines in SHEETS:
    ws = wb.create_sheet(title=name)
    for t in lines:
        ws.append(t if isinstance(t, list) else [t])
wb.save(DOC)


def H(row, parent=None, role="설명", name=None, cut=False):
    return {"row": row, "parent": parent, "role": role, "name": name, "cut": cut, "why": "시험"}


def A(heads, head=None, ignore=(), unsure=()):
    return {"head": head and {"row": head, "why": "시험"}, "ignore": [{"from": a, "to": b, "why": "시험"} for a, b in ignore],
            "headings": heads, "hint_status": [], "unsure": [{"row": r, "why": "시험"} for r in unsure]}


HINT = {"끊긴꼴": [A([H(1), H(2, 4), H(4, 1), H(99), H(6)]),                # 뒤의 부모 · 시트 밖 줄 → 버림 → 한 번 더
                 A([H(1), H(2, 1), H(4, 6), H(6)])],                       # 다시 묻기 답에도 뒤의 부모 하나(판단 필요로 남는다)
        "RFQ요약": A([H(4), H(6)]),                                         # 힌트 없는 답 — 힌트 전후 비교의 「전」
        "RFQ요약@힌트": A([H(4, cut=True), H(6, cut=True)], head=3, ignore=[(1, 2)]),
        "항목열": A([H(1, cut=True), H(12, cut=True)], unsure=[2]),           # 1) ~ 10)은 본문 · R2는 애매
        "섞임": A([H(1, role="대상", name="노칭기", cut=True), H(3), H(5, role="대상", name="스태킹기", cut=True), H(7)]),
        "깊이다름": A([H(1), H(3)]),                                         # cut 0 — 경계 없음
        "긴줄": A([H(1, cut=True), H(2, 1), H(103, 1), H(204, 1)])}         # 상한을 넘는 절 — 형제 줄 앞에서 코드 분할(크기)
(_FX.EXTRACT_HINTS / "B230X@sheet_tree.json").write_text(json.dumps(HINT, ensure_ascii=False), encoding="utf-8")


def run(*a):
    r = subprocess.run([sys.executable, str(ROOT / "run.py"), *a], capture_output=True, text=True, cwd=str(ROOT),
                       env={**os.environ, "USE_MOCK": "1"}, stdin=subprocess.DEVNULL)
    return r


def state_hash():
    """지금 길의 산출 — 구조 보존분 · 확정 · 고침 · 청크 · 그래프 · 사전 · 큐 · 파싱 봉투(비교 파일 · 명령 로그 밖)."""
    out = {}
    for d in (_P.data(), _P.work("struct_maps"), _P.work("parsed"), _P.registry()):
        for p in sorted(Path(d).rglob("*")) if Path(d).exists() else []:
            if p.is_file():
                out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


print("\n■ B230 — 시트 목차 그림자: 재료 · 판단 · 검사 · 비교")
for a in (("init", "--fresh", "--all"), ("bootstrap",),
          ("register", "generate", "b230x", "process", str(DOC), "--use-basic", "--allow-mock", "--sheets", "*:read"),
          ("register", "confirm", "b230x", "--by", "시험", "--allow-mock"),
          ("ingest-file", str(DOC), "--doc-type", "b230x", "--allow-mock", "--sheets", "*:read", "--split-only")):
    _r = run(*a)
    if _r.returncode:
        print(_r.stdout[-800:], _r.stderr[-800:])
FR = CMP.frames(DOC, "*:read", "B230X")

# ⓐ 재료 — 초안 결론 0 · 묶음 사실 · 앞 시트 참고
_views = [ln for f in FR.values() for ln in T.view(f["labs"])[0]]
LB = {n: f["labs"] for n, f in FR.items()}
_f1, _f2 = T.facts(LB["끊긴꼴"]), T.facts(LB["RFQ요약"])
_ref = T.ref_lines([("끊긴꼴", LB["끊긴꼴"], T.check(HINT["끊긴꼴"][1], LB["끊긴꼴"])[0])])
show("ⓐ 재료 — 보기에 초안 결론 표시 0(✂ · 깊이 # · 판단 필요 ? · 까닭 ↳ · 머리) · 이어짐 · 다시 시작 · 시트 이름 줄 · 앞 시트 참고",
     _views and not [ln for ln in _views if any(k in ln for k in ("✂", " #", "?ⓐ", "↳", "머리", "판단 필요"))]
     and "R1~R6 「1)」 14~15 이어짐" in _f1 and any(f.startswith("R2 「가.」 첫 서수") for f in _f1)
     and "R1 글이 시트 이름과 같다" in _f2 and _ref and all("참고 — 규칙 아님" in x for x in _ref),
     f"{_f1} · {_f2[-1:]} · {_ref[:1]}")

_vl, _fold = T.view(LB["긴줄"])
_vd = T.view(LB["깊이다름"])[0]
show("B231 ⓐ 재료 — 짧은 줄 전부 · 긴 줄 앞 20자 + 「…총 n자」 · 칸 수 · 번호 없는 긴 줄 덩어리 한 줄 · 접어도 상한 초과는 비교 밖",
     "R3 - - d0 외관은 육안으로 확인한다" in T.view(LB["끊긴꼴"])[0] and _fold == 3 and len(_vl) == 7
     and _vl[2].startswith("R3~R102 긴 줄 100") and any("[칸 2]" in v for v in _vd)
     and T.line(LB["긴줄"][3]).endswith(f"총 {len(LB['긴줄'][3]['text'].strip())}자"), _vl[:3] + _vd[:1])

# 지금 길 위에 사람 기록 — 옛 확정(목차 판이 다르다) · 사람 고침(명령) · 사람 확정(앞 시트 — 참고는 확정 시트만)
SR.confirm("B230X", "끊긴꼴", {"headings": [{"row": 1, "parent": None, "role": "주제"}, {"row": 2, "parent": 1, "role": "주제"}],
                             "labels": SR_labels_hash(LB["끊긴꼴"]), "mode": "ladder"})
SR.confirm("B230X", "섞임", {"headings": [{"row": 1, "parent": None, "role": "대상"}, {"row": 5, "parent": None, "role": "대상"}],
                            "labels": "시험", "mode": "ladder"})
_cf = json.loads(SR.confirmed_path().read_text(encoding="utf-8"))
_cf["B230X"]["섞임"]["toc"] = "옛"
SR.confirmed_path().write_text(json.dumps(_cf, ensure_ascii=False), encoding="utf-8")
SR.record_fix("B230X", "항목열", 3, {"what": ["제목 뺌"]})
for _r_, _fx_ in ((3, {"what": ["제목 뺌"]}), (5, {"what": ["역할"], "role": "묶음"}), (7, {"what": ["부모 바꿈"], "parent": 8})):
    SR.record_fix("B230X", "섞임", _r_, _fx_)                           # 사람 명령 셋 — 하나(뒤 줄을 부모로)는 새 결과 위에서 버려진다
_before = state_hash()

# ⓒ 예고 뒤 비대화형 — --yes 없으면 호출 0 · 비교 파일 0
_cmp = _P.work("struct_compare", "B230X.json")
_r0 = run("parse", "compare", str(DOC), "--sheets", "*:read")
show("ⓒ 예고 뒤 비대화형은 --yes 없으면 부르지 않는다(rc 1 · 비교 파일 0)",
     _r0.returncode == 1 and "예고 — 시트 7 · 비교 밖 1" in _r0.stdout and "호출 0" in _r0.stdout and not _cmp.exists(),
     _r0.stdout.strip().splitlines()[:2])
_r1 = run("parse", "compare", str(DOC), "--sheets", "*:read", "--hint", "RFQ요약=3행이 주제", "--yes")
J = json.loads(_cmp.read_text(encoding="utf-8")) if _cmp.exists() else {"sheets": {}}
S = J["sheets"]
_k1 = S.get("끊긴꼴") or {}
_first = T.check((_k1.get("answers") or [{}])[0], LB["끊긴꼴"])[1]

# ⓑ 판단 · 검사
show("ⓑ 형식 위반(시트 밖 줄 · 뒤의 부모)은 그 항목만 버리고 한 번만 다시 묻는다 · 남은 위반은 판단 필요",
     {b["row"] for b in _first} == {2, 99} and _k1.get("calls") == 2 and _k1.get("needs") == [4]
     and set((_k1.get("result") or {}).get("headings", {})) == {"1", "2", "6"}, f"{_first} · {_k1.get('needs')}")
_mx = S.get("섞임") or {}
show("ⓑ 역할은 줄마다(같은 서명에 대상 · 설명) · 일관성 표시 · 힌트 「3행이 주제」 → 머리 R3 반영",
     [_mx["result"]["headings"][r]["role"] for r in ("1", "3", "5", "7")] == ["대상", "설명", "대상", "설명"]
     and any("역할 갈림" in m["why"] for m in _mx.get("marks") or [])
     and S["RFQ요약"]["result"]["head"] == 3 and [h["verdict"] for h in S["RFQ요약"]["hints"] if h["row"] == 3] == ["반영"],
     f"{_mx.get('marks')} · {S.get('RFQ요약', {}).get('hints')}")

# ⓒ 비교 — 요약 · 다른 줄 표 · 옛 확정 · 명령 · 길이 초과 · md · json · 지금 없음
_out = _r1.stdout
_md = _P.work("struct_compare", "B230X.md")
show("ⓒ 시트마다 요약 줄(줄 글자 0) · 다른 줄 표 · 「옛 확정」 · 「명령」 · 「접어도 상한 초과 — 비교 밖」 · md · json",
     _r1.returncode == 0 and all(f"시트 '{n}' — 줄" in _out for n, _l in SHEETS) and "머리 지금 R1 / 새 R3 / 새+명령 R3 / 확정 —" in _out
     and "(옛 확정)" in _out and any(ln.strip().startswith("| R3 |") and "명령" in ln for ln in _out.splitlines())
     and "접어도 상한 초과 — 비교 밖" in _out
     and "치수 검사" not in _out and _md.exists() and "치수 검사" in _md.read_text(encoding="utf-8")
     and (S.get("긴시트") or {}).get("skip"), _out.strip().splitlines()[:3])

# B231 ⓒ 계약 꼴 · 청크 꽂힘 · ⓓ 비교 보강
_ch = {n: (S.get(n) or {}).get("chunks") or {} for n, _l in SHEETS}
show("B231 ⓒ 계약 꼴이 지금 청크 함수에 꽂혀 청크가 선다 · 계약 꼴 역할 「주제」 ↔ 화면 「설명」 · cut 0 「경계 없음 — 판단 필요」 · "
     "상한 넘는 절 「코드 분할(크기)」",
     (_ch["항목열"].get("new") or {}).get("n", 0) >= 2 and {h["role"] for h in S["항목열"]["contract"]["headings"]} == {"주제"}
     and "역할(대상·묶음·설명) 지금 0·0·0 / 새 0·0·2" in _out and "경계 없음 — 판단 필요" in _out and _ch["깊이다름"].get("new") is None
     and (_ch["긴줄"].get("new") or {}).get("code", 0) >= 1 and "코드 분할(크기)" in _out, {n: _ch[n].get("new") for n in ("항목열", "긴줄")})
_mxs = S.get("섞임") or {}
show("B231 ⓓ 새+명령 — 명령 재생 · 뒤 줄 부모 명령은 버림(까닭) · 힌트 전후 「바뀐 줄」 · 다른 시트 입력에 그 힌트 없음 · unsure · "
     "청크 크기 분포 · 시트 사이 어긋남 · 참고는 확정 시트만",
     _mxs.get("fixes_dropped") and "명령 재생 2 · 버림 1" in _out and "명령 버림(" in _out
     and (S["RFQ요약"].get("hint_changed") or 0) >= 3 and all(S[n].get("hint_changed") is None for n in ("항목열", "섞임"))
     and "판단 필요(unsure" in _out and "크기 최소·중간·최대" in _out
     and re.search(r"문서 — 시트 사이 어긋남 지금 \d+ / 새 [1-9]", _out)
     and "참고: 확정 시트 0" in _out.split("시트 'RFQ요약'")[0] and "참고: 확정 시트 1" in _out.split("시트 'RFQ요약'")[1],
     f"{_mxs.get('fixes_dropped')} · {S['RFQ요약'].get('hint_changed')}")
_r3 = run("parse", "compare", str(DOC), "--sheets", "*:read", "--hint", "RFQ요약=3행이 주제", "--yes")
_r4 = run("parse", "compare", str(DOC), "--sheets", "*:read", "--hint", "RFQ요약=3행이 주제", "--yes", "--again")
show("B231 ⓓ 같은 입력 재실행은 호출 0(재사용) · --again은 다시 부른다",
     "호출 0 · 재사용" in _r3.stdout and not re.search(r"호출 [1-9]", _r3.stdout) and re.search(r"호출 [1-9]", _r4.stdout),
     re.findall(r"호출 \d+ · 재사용 \d+", _r3.stdout)[:2])
shutil.copy(DOC, TMP / "B230Y.xlsx")
_r2 = run("parse", "compare", str(TMP / "B230Y.xlsx"), "--sheets", "*:read", "--yes")
show("ⓒ 구조 보존분이 없는 문서는 「지금 없음」 · 힌트 없는 시트는 판정 없음(호출 0)",
     _r2.returncode == 0 and "지금 없음(먼저 ingest-file … --split-only)" in _r2.stdout and "호출 1" not in _r2.stdout,
     _r2.stdout.strip().splitlines()[2:3])

# B231 ⓑ Word — 개요 수준 · 굵게 · 번호 목록(창작)
import importlib.util                                                                    # noqa: E402
_sp = importlib.util.spec_from_file_location("mk_b88", ROOT / "tests" / "fixtures" / "make_b88.py")
MK = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(MK)
_w = TMP / "B231W.docx"
_num = '<w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>'
with zipfile.ZipFile(_w, "w") as _z:
    _z.writestr("[Content_Types].xml", MK._CT)
    _z.writestr("_rels/.rels", MK._ROOT_RELS)
    _z.writestr("word/document.xml", MK._doc("".join([
        MK._p("개요", "1"), MK._p("본 문서는 설비 사양을 정한다."), MK._p("적용 범위", "2"), MK._p("이송 장치에 적용한다."),
        '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>설비 사양</w:t></w:r></w:p>', f"<w:p>{_num}{MK._t('1. 속도는 분당 30 미터 이상')}</w:p>",
        MK._p("속도는 온도 보정을 적용한다.")])))
    _z.writestr("word/styles.xml", MK._STYLES)
    _z.writestr("word/_rels/document.xml.rels", MK._rels([("rIdSty", "styles", "styles.xml")]))
(_FX.EXTRACT_HINTS / "B231W@sheet_tree.json").write_text(json.dumps({"본문": A([H(1, cut=True), H(3, 1), H(5, cut=True)])},
                                                                    ensure_ascii=False), encoding="utf-8")
_rw = run("parse", "compare", str(_w), "--yes")
show("B231 ⓑ Word — parse compare가 본문 하나를 같은 길로 · 요약 줄 · 다른 줄 표 · 재료에 개요n · 굵게 · 번호 목록",
     _rw.returncode == 0 and "시트 '본문' — 줄 7" in _rw.stdout and "제목 지금 — / 새 3" in _rw.stdout
     and all(k in " ".join(T.view(CMP.frames(_w, None, "B231W")["본문"]["labs"])[0]) for k in ("개요1", "굵게", "번호 목록")),
     _rw.stdout.strip().splitlines()[2:4])

# ⓓ 지금 산출 바이트 같음
_after = state_hash()
show("ⓓ 비교 명령 전 · 뒤 지금 길의 구조 보존분 · 확정 · 고침 · 청크 · 그래프 · 봉투가 같다",
     _before and _before == _after, [k for k in _after if _before.get(k) != _after[k]][:3])

# B232 — 새 길을 인입에 선택지로(`ingest-file … --split-only --step --structure tree`) · 지금 길은 그대로
from g6_common import _run as _pty                                                     # noqa: E402 — pty 도우미(관문은 tty에서만)
ING = ("ingest-file", str(DOC), "--doc-type", "b230x", "--allow-mock", "--sheets", "*:read")
_tmd, _kn = _P.export("split_B230X@tree.md"), _P.home() / "knobs.json"
_rn = run(*ING, "--structure", "tree")
_kn.write_text(json.dumps({"structure_mode": "tree"}), encoding="utf-8")
_rl = run(*ING, "--split-only", "--structure", "ladder")
_ladder_md = _tmd.exists()
_now = {k: v for k, v in state_hash().items() if any(x in k for x in ("/struct_maps/", "/parsed/", "/structure_confirmed", "/structure_fixes"))}   # 지금 길 기록
_rk = run(*ING, "--split-only")                                                         # 손잡이 tree — 옵션 없이
_kn.unlink()
show("B232 ⓐ 고르기 — --split-only 없이 tree는 멈춤 문면 · 손잡이 tree면 새 길 · 옵션(ladder)이 손잡이를 이긴다",
     _rn.returncode and SR.TREE_ONLY in _rn.stdout + _rn.stderr and not _ladder_md and _tmd.exists() and _rk.returncode == 0,
     (_rn.stdout + _rn.stderr).strip().splitlines()[-2:])
TJ = _P.work("struct_compare", "B230X@tree.json")


def units():
    return {u["unit"]: u for u in json.loads(TJ.read_text(encoding="utf-8"))["structure"]["units"]}


_u = units()
_c = {n: [c for c in json.loads(TJ.read_text(encoding="utf-8"))["chunks"] if c["meta"].get("frame") == n] for n in _u}
_kt = T.contract(T.check(HINT["끊긴꼴"][1], LB["끊긴꼴"])[0], LB["끊긴꼴"])["headings"]
show("B232 ⓑ 새 길 — 문서 사다리 0 · 후처리 둘 0(LLM 결과 그대로) · 청크 경계는 cut · cut 0은 다시 묻지 않고 「경계 없음」(B234 ②)",
     json.loads(TJ.read_text(encoding="utf-8"))["structure"]["ladder"]["source"] is None and {u["mode"] for u in _u.values()} == {"tree"}
     and [(h["row"], h["parent"]) for h in _u["끊긴꼴"]["headings"]] == [(h["row"], h["parent"]) for h in _kt]
     and len(_c["항목열"]) == 2
     and _u["깊이다름"]["tree"]["no_cut"] and _u["깊이다름"]["tree"]["calls"] == 1, [(h["row"], h["parent"]) for h in _u["끊긴꼴"]["headings"]])
_r9 = run(*ING, "--split-only", "--structure", "tree")
show("B232 ⓑ 같은 입력 재실행 LLM 0(재사용) · 지금 길 보존분 · 확정 · 고침 · 봉투 그대로",
     all(u["by"] == "재사용" for u in units().values() if u.get("tree")) and "호출 0" in _r9.stdout
     and {k: v for k, v in state_hash().items() if k in _now} == _now, [k for k, v in state_hash().items() if k in _now and _now[k] != v][:3])
_cf0 = {k: v for k, v in json.loads(SR.confirmed_path().read_text(encoding="utf-8"))["B230X"].items() if k != SR.TREE_KEY}
_o = _pty(*ING, "--split-only", "--step", "--structure", "tree",
          answers="c\nc\n3행이 머리 · R1~R2 무시\nc\nR12 제목 아님\nq\n")       # [1/8] · 끊긴꼴 확정 · RFQ요약 말 → 확정 · 항목열 명령 → 멈춤
_hint = _o.split("힌트(그 시트)")[-1]
_cf = json.loads(SR.confirmed_path().read_text(encoding="utf-8"))["B230X"]
show("B232 ⓒ 말 하나 → 그 시트만 다시(다른 시트 호출 0) · 반영 줄 ✓ · 바뀐 줄 · 문서 힌트 그대로 · 명령은 바로 걸림 · 이전 길 확정 비교 줄",
     re.search(r"힌트 1 — 바뀐 줄 [1-9]\d* · R3 머리 ✓ · R1~R2 무시 ✓", _hint)
     and {k: v for k, v in _cf.items() if k != SR.TREE_KEY} == _cf0 and "R12 제목 아님 — 적용" in _o
     and SR.fixes_of("B230X")["항목열"].get(12) and re.search(r"이전 길 확정 — 머리 \S+\(새 \S+\) · 제목 \d+\(새 \d+\) · 다른 줄 \d+", _o),
     [ln.strip() for ln in _o.splitlines() if "힌트 1 —" in ln or "이전 길 확정" in ln][:2])
_rt = run(*ING, "--split-only", "--structure", "tree")
show("B232 ⓓ c → tree 확정(방식 칸 · 그 시트 힌트) · 새 길 다시 돌리면 그 시트 재생(LLM 0) · md 나란히",
     _cf[SR.TREE_KEY]["RFQ요약"]["mode"] == "tree" and _cf[SR.TREE_KEY]["RFQ요약"]["hints"] == ["3행이 머리 · R1~R2 무시"]
     and set(_cf[SR.TREE_KEY]) == {"끊긴꼴", "RFQ요약"} and all(units()[n]["by"] == "확정" for n in ("끊긴꼴", "RFQ요약"))
     and _tmd.exists() and _P.export("split_B230X.md").exists(), sorted(_cf[SR.TREE_KEY]))

# B231 ⓔ 지금 길 ⑧ — 옛 목차 판 확정은 그대로 쓴다(호출 0 · 화면 줄)
_cf = json.loads(SR.confirmed_path().read_text(encoding="utf-8"))
_cf["B230X"]["끊긴꼴"]["toc"] = "옛"
SR.confirmed_path().write_text(json.dumps(_cf, ensure_ascii=False), encoding="utf-8")
_r8 = run("ingest-file", str(DOC), "--doc-type", "b230x", "--allow-mock", "--sheets", "*:read", "--split-only")
show("B231 ⓔ 지금 길 ⑧ — 옛 목차 판 확정 시트는 확정 재생 · 「옛 판 확정 — 그대로 씀 1시트」",
     "옛 판 확정 — 그대로 씀 1시트(다시 보려면 그 시트에 힌트)" in _r8.stdout, _r8.stdout.strip().splitlines()[-3:])
_pu = {u["unit"]: u for u in json.loads(_P.work("parsed", "B230X.json").read_text(encoding="utf-8"))["structure"]["units"]}
show("B232 ⓓ 지금 길(기본)은 tree 확정을 읽지 않는다",
     not _pu["RFQ요약"]["confirmed"] and _pu["RFQ요약"]["mode"] != "tree", _pu["RFQ요약"]["by"])

# B234 — 새 길 청크 조립(청크 위 제목은 경로로만) · 크기는 코드가 형제 경계에서 · cut 0 다시 묻기 0 · 힌트는 그 시트만 · 화면
D4, LONG = TMP / "B234X.xlsx", "설비의 운전 조건과 점검 주기를 함께 적는다 " * 4
SPEC = ["양식 SP-01", "작성일 2026-12-07", "Ⅰ. 공통사양"] + [x for k, t in zip("가나다라마바", ("전원", "통신", "냉각", "배선", "접지", "소음"))
                                                     for x in (f"{k}. {t}", f"{t} 기준을 따른다")]
SH4 = [("사양A", SPEC), ("사양B", SPEC), ("크기", ["1. 큰 절"] + [x for k in "가나다라마바사아" for x in [f"{k}. 항목 {k}"]
                                                      + [f"{k} 상세 {i} — {LONG}" for i in range(12)]]),
       ("경계없음", ["가. 일반", "본문 하나", "나. 특별", "본문 둘"])]
wb = Workbook()
wb.remove(wb.active)
for _n, _ls in SH4:
    _ws = wb.create_sheet(title=_n)
    for _t in _ls:
        _ws.append([_t])
wb.save(D4)
_B = A([H(r, cut=True) for r in range(4, 15, 2)], head=3)
(_FX.EXTRACT_HINTS / "B234X@sheet_tree.json").write_text(json.dumps({
    "사양A": A([H(3)] + [H(r, 3, cut=r == 14) for r in range(4, 15, 2)]), "사양A@힌트": _B, "사양B": _B,
    "크기": A([H(1, cut=True)] + [H(r, 1) for r in range(2, 94, 13)]), "경계없음": A([H(1), H(3)])}, ensure_ascii=False), encoding="utf-8")
I4 = ("ingest-file", str(D4), "--doc-type", "b230x", "--allow-mock", "--sheets", "*:read", "--split-only")
_r40 = run(*I4, "--structure", "tree")
J4 = _P.work("struct_compare", "B234X@tree.json")


def ch4(frame):
    return [(re.search(r"!(R\d+(?:-R\d+)?)", c["source_locator"])[1], c["section"], c["text"].splitlines())
            for c in json.loads(J4.read_text(encoding="utf-8"))["chunks"] if c["meta"].get("frame") == frame]


CA, CB, CK = ch4("사양A"), ch4("사양B"), ch4("크기")
print("   청크 A:", " / ".join(f"{a} | 경로: {b} | 본문: {' / '.join(t)}" for a, b, t in CA))
print("   청크 B:", " / ".join(f"{a} | 경로: {b} | 본문: {' / '.join(t)}" for a, b, t in CB))
_uA = {u["unit"]: u for u in json.loads(J4.read_text(encoding="utf-8"))["structure"]["units"]}
show("B234 ⓐ 조립 A(바만 cut) — 경계 앞 R1~R2(경로 시트 · 표시) · 가~마(경로 Ⅰ. 공통사양 · 형제 경계 갈림) · 바(경로 Ⅰ. 공통사양 > 바. 소음) · "
     "R3 글은 어느 본문에도 없다",
     [(a, b) for a, b, _t in CA] == [("R1-R2", "사양A"), ("R4-R13", "Ⅰ. 공통사양"), ("R15", "Ⅰ. 공통사양 > 바. 소음")]
     and not any("Ⅰ. 공통사양" in t for _a, _b, ts in CA for t in ts)
     and {m["why"] for m in _uA["사양A"]["tree"]["marks"]} >= {"형제 경계 갈림", "경계 앞 글 — 판단 필요"}, CA)
show("B234 ⓑ 조립 B(R3 머리 · 가~바 cut) — 경계 앞 R1~R2 + 가~바 각 청크(경로 Ⅰ. 공통사양 > 가. …) · 첫 청크 본문에 R3 없음",
     [a for a, _b, _t in CB] == ["R1-R2", "R5", "R7", "R9", "R11", "R13", "R15"] and CB[1][1] == "Ⅰ. 공통사양 > 가. 전원"
     and "Ⅰ. 공통사양" not in CB[0][2], CB[:2])
show("B234 ⓒ 크기 — 부모 하나만 cut · 상한 넘음 → 형제 경계에서 나뉘고 조각 전부 같은 경로 · cut 0은 다시 묻기 0(호출 1) · 시트 한 청크 + 「경계 없음」",
     len(CK) >= 2 and {b for _a, b, _t in CK} == {"1. 큰 절"} and all(t[0][0] in "가나다라마바사아" and t[0][1] == "." for _a, _b, t in CK)
     and _uA["경계없음"]["tree"]["calls"] == 1 and _uA["경계없음"]["tree"]["no_cut"] and len(ch4("경계없음")) == 1, [a for a, _b, _t in CK])
_r41 = run(*I4, "--structure", "tree")
_o4 = _pty(*I4, "--step", "--structure", "tree", answers="c\nR4 경계 · R3 머리\nc\nq\n")
_after4 = _o4.split("힌트(그 시트)")[-1]
show("B234 ⓓ 힌트 — 말 하나 → 그 시트만 다시(다른 시트 진행 줄 0 · 파일 다시 파싱 0) · 다른 시트 청크 바이트 같음 · 「R4 경계 ✓」",
     "R4 경계 ✓" in _after4 and "R3 머리 ✓" in _after4 and not re.search(r"구조 (사양B|크기|경계없음) \d/", _after4)
     and "구조 예고" not in _after4 and ch4("사양B") == CB and ch4("크기") == CK, _after4.strip().splitlines()[:3])
_seen4 = []
_mk, T._mock = T._mock, lambda *a, **k: _seen4.append(T.gateway.DOC.get("doc_id")) or _mk(*a, **k)
T.run_sheet("B234X", "경계없음", CMP.frames(D4, "*:read", "B234X")["경계없음"]["labs"], shadow=False)
T._mock = _mk
show("B234 ⓔ 화면 — 구조 예고 재사용 수가 실제와 같다 · 시트 확인 머리 줄에 입출력 토큰 · 경로 칸마다 역할 · 사용량 이름이 doc_id",
     "구조 예고 — 4시트 · 재사용 4" in _r41.stdout and re.search(r"LLM 호출 1 · 입력 \d+ · 출력 \d+", _after4)
     and "› Ⅰ. 공통사양(설명) · 코드" not in _o4 and "› Ⅰ. 공통사양 › 가. 전원(설명)" in _o4 and _seen4 == ["B234X"],
     [re.findall(r"구조 예고 — [^\n]*", _r41.stdout)[:1], re.findall(r"LLM 호출[^\n]*", _after4)[:1], re.findall(r"✂[^\n]*", _o4)[:2], _seen4])

(_FX.EXTRACT_HINTS / "B230X@sheet_tree.json").unlink(missing_ok=True)
(_FX.EXTRACT_HINTS / "B234X@sheet_tree.json").unlink(missing_ok=True)
(_FX.EXTRACT_HINTS / "B231W@sheet_tree.json").unlink(missing_ok=True)
shutil.rmtree(TMP, ignore_errors=True)
done()
