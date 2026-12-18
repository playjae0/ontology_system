# -*- coding: utf-8 -*-
"""G6 — **산문 구조는 새 길 하나**(B236 — B230 ~ B234의 시트 목차 판단이 기본 길) — 엑셀 산문 · Word가 옵션 없이 새 길로 그래프까지 ·
판정 없음이면 고정 규칙 · 시트 사이 공유(반복 줄 사실 · 앞 판단은 참고 · 재사용 열쇠에 앞 판단 0 · 처분 갈림 표시) · 번지기(사람이 고른다) ·
옛 길 확정은 앞 판단으로 · 청크 줄 행 범위 · 재구축 · 재인입 LLM 0.

창작 통합문서(요청문 그대로 — 수치는 근거가 아니다 [정정] 50): 첫머리가 같은 시트 셋(R1 「설비상세사양」) · 꼴이 다른 시트 하나 · B234 재현
시트(가~마 형제 경계 갈림 · 바만 cut) · 창작 Word 본문 하나. 답은 mock 힌트 `<doc_id>@sheet_tree.json`(`<시트>@힌트`는 힌트 뒤 답).
대표 사례 하나씩:
  ⓐ 기본 길 — 그래프까지 · 새 길 칸 · 옛 옵션 · 명령 · 파일 0 · Word도 같은 길 · 형식 위반은 그 항목만 버리고 한 번 더(B230)
  ⓑ 공유 — 반복 줄 사실 · 둘째 시트부터 앞 판단 ⒜ ⒝ · 처분 갈림(화면 · md) · 첫 시트 확정(힌트)으로 앞 판단이 바뀌어도 다른 시트 호출 0
  ⓒ 번지기 — y면 같은 줄이 있는 뒤 시트만 다시(호출 = 그 수) · N이면 그 시트만 · 반복 줄 없는 시트의 힌트는 물음 0
  ⓓ 옛 길 확정 — 앞 판단 맨 앞 · 화면 · md 「옛 길 확정 참고」 · 옛 기록 그대로 · c → `@tree`
  ⓔ 청크 줄 `· R<a>~R<b>` · 재구축 · 재인입 LLM 0 · 청크 조립(B234 — 경계 앞 · 형제 경계 갈림) · `show structure --diff`(B148)
"""
from __future__ import annotations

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
from g6_common import _run as _pty                       # noqa: E402 — pty 도우미(관문은 tty에서만)
from core.build import sheet_tree as T, structure as SR  # noqa: E402
from core.state import fixtures as _FX                   # noqa: E402
from parser import pipeline                              # noqa: E402
from parser.reader import read                           # noqa: E402
from parser.struct_rule import labels_hash               # noqa: E402
from parser.adapters import basic_prose_xlsx as BX, basic_docx as BD   # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="b236_"))
DID = "B236X"
DOC = TMP / f"{DID}.xlsx"
TOP = ["설비상세사양", "양식 SP-01"]
SHEETS = [("사양A", TOP + ["Ⅰ. 공통사양", "가. 전원", "전원 기준을 따른다", "나. 통신", "통신 기준을 따른다"]),
          ("사양B", TOP + ["Ⅱ. 노칭", "가. 속도", "속도는 60ppm이다", "나. 폭", "폭은 20mm다"]),
          ("사양C", TOP + ["Ⅲ. 스태킹", "가. 장력", "장력은 30N이다", "나. 정밀도", "정밀도는 0.1mm다"]),
          ("꼴다름", ["1) 검사 기준", "외관은 육안으로 본다", "2) 포장 기준", "포장은 진공으로 한다"]),
          ("재현", ["양식 SP-02", "작성일 2026-12-07", "Ⅰ. 공통사양"]
           + [x for k, t in zip("가나다라마바", ("전원", "통신", "냉각", "배선", "접지", "소음")) for x in (f"{k}. {t}", f"{t} 기준을 따른다")])]
wb = Workbook()
wb.remove(wb.active)
for _n, _ls in SHEETS:
    _ws = wb.create_sheet(title=_n)
    for _t in _ls:
        _ws.append([_t])
wb.save(DOC)


def H(row, parent=None, role="설명", name=None, cut=False):
    return {"row": row, "parent": parent, "role": role, "name": name, "cut": cut, "why": "시험"}


def A(heads, head=None, ignore=()):
    return {"head": head and {"row": head, "why": "시험"}, "ignore": [{"from": a, "to": b, "why": "시험"} for a, b in ignore],
            "headings": heads, "hint_status": [], "unsure": []}


SEC = [H(3, cut=True), H(4, 3, cut=True), H(6, 3, cut=True)]
HINT = {"사양A": A(SEC, ignore=[(1, 2)]), "사양A@힌트": A(SEC, head=1, ignore=[(2, 2)]),        # 힌트 → R1 처분이 무시 → 머리
        "사양B": A(SEC, head=1, ignore=[(2, 2)]), "사양C": A(SEC, ignore=[(1, 2)]),               # R1 처분 갈림(무시 2 · 머리 1)
        "꼴다름": [A([H(1, cut=True), H(3, 9)]), A([H(1, cut=True), H(3, cut=True)])],          # 뒤의 부모 → 버림 → 한 번 더
        "재현": A([H(3)] + [H(r, 3, cut=r == 14) for r in range(4, 15, 2)], ignore=[(1, 2)])}   # B234 재현 — 바만 cut
(_FX.EXTRACT_HINTS / f"{DID}@sheet_tree.json").write_text(json.dumps(HINT, ensure_ascii=False), encoding="utf-8")
ING = ("ingest-file", str(DOC), "--doc-type", "b236x", "--allow-mock", "--sheets", "*:read")
REC = _P.struct_maps(f"{DID}@structure.json")
MD = _P.export(f"split_{DID}.md")


def run(*a, inp=None):
    """`inp`가 있으면 묻는 자리에 친 답을 표준 입력으로 넣는다(물려받는 표준 입력은 없다 · B110)."""
    if inp is None:
        r = subprocess.run([sys.executable, str(ROOT / "run.py"), *a], capture_output=True, text=True, cwd=str(ROOT),
                           env={**os.environ, "USE_MOCK": "1"}, stdin=subprocess.DEVNULL)
    else:
        r = subprocess.run([sys.executable, str(ROOT / "run.py"), *a], capture_output=True, text=True, cwd=str(ROOT),
                           env={**os.environ, "USE_MOCK": "1"}, input=inp)
    return r.returncode, r.stdout + r.stderr


def rec():
    return {n: next(iter(s["cache"].values())) for n, s in json.loads(REC.read_text(encoding="utf-8"))["sheets"].items()}


def units():
    return {u["unit"]: u for u in json.loads(_P.work("parsed", f"{DID}.json").read_text(encoding="utf-8"))["structure"]["units"]}


def calls(out, sheets):
    """`구조 <시트> i/n시트 · 호출 k` 줄에서 호출이 는 시트(파싱마다 i=1에서 다시 센다) — 그 출력에서 판단을 부른 시트."""
    got, last = [], 0
    for m in re.finditer(r"구조 (\S+) (\d+)/\d+시트 · 호출 (\d+)", out):
        last = 0 if m[2] == "1" else last
        if m[1] in sheets and int(m[3]) > last:
            got.append(m[1])
        last = int(m[3])
    return got


print("\n■ B236 — 산문 구조는 새 길 하나 · 시트 사이 공유 · 번지기 · 옛 길 확정 참고 · 청크 줄")
for a in (("init", "--fresh", "--all"), ("bootstrap",),
          ("register", "generate", "b236x", "process", str(DOC), "--allow-mock", "--sheets", "*:read"),
          ("register", "confirm", "b236x", "--by", "시험", "--allow-mock")):
    _rc, _o = run(*a, inp="prose\n" if a[1:2] == ("generate",) else None)   # 형태 판정이 서지 않으면 사람이 답한다(C37)
    if _rc:
        print(_o[-800:])
LB = {sh["name"]: BX._prep(sh)["labs"] for sh in read(str(DOC))["sheets"]}

# ⓐ 기본 길 — 옵션 없이 그래프까지
_rc1, _o1 = run(*ING)
U = units()
_old = [p for p in ("core/build/ladder.py", "parser/struct_lists.py", "cli/structure_compare.py", "prompts/2.4_ladder.md") if (ROOT / p).exists()]
_rs, _os = run(*ING, "--split-only", "--structure", "tree")
_rc_, _oc = run("parse", "compare", str(DOC))
show("ⓐ 기본 길 — 옵션 없이 새 길로 그래프까지(추출 단계 · 시트마다 새 길 칸) · `--structure`는 모르는 옵션 · `parse compare`는 모르는 명령 · "
     "옛 길 파일 · 지시문 0",
     _rc1 == 0 and "[4/8] 추출" in _o1 and {u["mode"] for u in U.values()} == {"tree"} and all(u.get("tree") for u in U.values())
     and _rs and "모르는 옵션: --structure" in _os and _rc_ and "모르는 명령" in _oc and not _old,
     [_rc1, sorted(U), _os.strip().splitlines()[-1:], _oc.strip().splitlines()[-1:], _old])
_k = rec()["꼴다름"]
_w = TMP / "B236W.docx"
with zipfile.ZipFile(_w, "w") as _z:
    _z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/'
                'package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
    _z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
                'wordprocessingml/2006/main"><w:body>' + "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in (
                    "1. 개요", "본 문서는 설비 사양을 정한다.", "2. 사양", "속도는 분당 30 미터 이상이다.")) + "</w:body></w:document>")
(_FX.EXTRACT_HINTS / "B236W@sheet_tree.json").write_text(json.dumps({BD.FRAME: A([H(1, cut=True), H(3, cut=True)])}), encoding="utf-8")
_wr = pipeline.parse(BD, "B236W", str(_w), closed_list=[], structure=SR.structurer())
_wf = _wr.report["structure"]["프레임"][BD.FRAME]
show("ⓐ Word도 같은 길(본문 하나 — mode tree · 청크 둘) · 형식 위반(뒤의 부모)은 그 항목만 버리고 한 번만 다시 묻는다(B230)",
     _wr.ok and _wf["mode"] == "tree" and len(_wr.envelope["chunks"]) == 2 and len(_k["answers"]) == 2 and not _k["dropped"],
     [_wf.get("mode"), len((_wr.envelope or {}).get("chunks") or []), len(_k["answers"]), _k["dropped"]])

# ⓑ 공유 — 반복 줄 사실 · 앞 판단 · 처분 갈림
T.set_doc("B236F", LB)
_rf = T.repeat_facts("B236F", "사양B", LB["사양B"])
R = rec()
_mdt = MD.read_text(encoding="utf-8")
show("ⓑ 반복 줄 사실(코드)이 시트마다 재료에 · 첫 시트는 앞 판단 0 · 둘째부터 ⒜ 같은 글 처분 ⒝ 꼴마다 깊이 · 역할 — 「참고 — 규칙 아님」 · "
     "처분 갈림이 화면 · md에",
     "R1 「설비상세사양」 — 이 문서 5시트 중 3시트에 같은 글(같은 행)" in _rf and R["사양A"]["ref"] == []
     and any("R1 「설비상세사양」 — '사양A'(LLM) R1 무시" in x for x in R["사양B"]["ref"])
     and any("시트 '사양A'(LLM) 「Ⅰ.」 깊이" in x for x in R["사양B"]["ref"]) and all("참고 — 규칙 아님" in x for x in R["사양B"]["ref"])
     and "[처분 갈림] R1 「설비상세사양」 — 시트 사이 처분 갈림(무시 2 · 머리 1)" in _o1 and "처분 갈림 — R1 「설비상세사양」" in _mdt,
     [_rf[:1], R["사양B"]["ref"][:2]])

# ⓒ 번지기 — y · N · 반복 줄 없는 시트
_oy = _pty(*ING, "--split-only", "--step", answers="c\n첫 줄은 머리다\ny\nq\n")
_ay = _oy.split("힌트(그 시트)")[-1]
_on = _pty(*ING, "--split-only", "--step", answers="c\n첫 줄은 머리다\nn\nq\n")
_an = _on.split("힌트(그 시트)")[-1]
_ok = _pty(*ING, "--split-only", "--step", answers="c\nc\nc\nc\n검사 기준은 제목이다\nq\n")
_ak = _ok.split("힌트(그 시트)")[-1]
show("ⓒ 번지기 — 반복 줄 처분을 바꾼 힌트 뒤 물음 · y → 그 시트 + 같은 줄이 있는 뒤 시트만 다시(번지기 호출 = 2) · N → 그 시트만(같은 힌트면 재사용) · 반복 줄 없는 시트의 힌트는 물음 0",
     "같은 줄이 있는 시트 2개(사양B · 사양C)도 이 판단으로 다시 볼까 [y/N]" in _ay and calls(_ay, LB) == ["사양A", "사양B", "사양C"]
     and "번지기 끝 — 시트 2" in _ay and "같은 줄이 있는 시트" in _an and not set(calls(_an, LB)) - {"사양A"} and "번지기 끝" not in _an
     and "같은 줄이 있는 시트" not in _ak and calls(_ak, LB) == ["꼴다름"],
     [calls(_ay, LB), calls(_an, LB), calls(_ak, LB)])
SR.confirmed_path().unlink(missing_ok=True)

# ⓑ 재사용 열쇠에 앞 판단 0 — 첫 시트를 힌트로 확정(사람 확정 — 다른 시트의 앞 판단이 바뀐다) → 다시 인입해도 다른 시트 호출 0
_pty(*ING, "--split-only", "--step", answers="c\n첫 줄은 머리다\nn\nc\nq\n")
_cf = json.loads(SR.confirmed_path().read_text(encoding="utf-8"))[DID][SR.TREE_KEY]
_rr, _or = run(*ING, "--split-only")
show("ⓑ 재사용 열쇠에 앞 판단 0 — 첫 시트를 힌트로 확정(앞 판단이 사람 확정으로 바뀜) → 다른 시트 호출 0 · 그 시트는 확정 재생",
     list(_cf) == ["사양A"] and _cf["사양A"]["hints"] == ["첫 줄은 머리다"] and "구조 끝 — 5시트 · 호출 0 · 재사용 5 · 확정 1" in _or,
     re.findall(r"구조 끝[^\n]*", _or))

# ⓓ 옛 길 확정 — 시트 이름 자리(읽기만) → 첫 새 길 판단의 앞 판단 맨 앞 · c → @tree
_cfa = json.loads(SR.confirmed_path().read_text(encoding="utf-8"))
_cfa[DID]["꼴다름"] = {"labels": labels_hash(LB["꼴다름"]), "mode": "ladder", "joins": [], "hints": ["옛 힌트"],
                      "headings": [{"row": 1, "parent": None, "role": "주제"}, {"row": 3, "parent": 1, "role": "주제"}]}
SR.confirmed_path().write_text(json.dumps(_cfa, ensure_ascii=False), encoding="utf-8")
_old0 = json.dumps(_cfa[DID]["꼴다름"], ensure_ascii=False, sort_keys=True)
_d = json.loads(REC.read_text(encoding="utf-8"))
_d["sheets"].pop("꼴다름")
REC.write_text(json.dumps(_d, ensure_ascii=False), encoding="utf-8")
_oo = _pty(*ING, "--split-only", "--step", answers="c\nc\nc\nc\nc\nq\n")
_cfb = json.loads(SR.confirmed_path().read_text(encoding="utf-8"))[DID]
show("ⓓ 옛 길 확정 — 첫 새 길 판단의 앞 판단 맨 앞에 · 화면 · md 「옛 길 확정 참고」(다른 줄 수) · 옛 기록 바이트 그대로 · c → @tree 확정",
     rec()["꼴다름"]["ref"][0].startswith("옛 길 확정(사람 · 참고 — 규칙 아님) — 머리 없음 · 무시 없음 · 제목 R1(역할 주제) R3(부모 R1 · ")
     and re.search(r"옛 길 확정 참고\(앞 판단으로 실림\)[^\n]* · 다른 줄 [1-9]", _oo) and "옛 길 확정 참고" in MD.read_text(encoding="utf-8")
     and json.dumps(_cfb["꼴다름"], ensure_ascii=False, sort_keys=True) == _old0 and "꼴다름" in _cfb[SR.TREE_KEY],
     [rec()["꼴다름"]["ref"][:1], re.findall(r"옛 길 확정 참고[^\n]*", _oo)[:1], sorted(_cfb[SR.TREE_KEY])])

# ⓔ 청크 줄 · 재구축 · 재인입 LLM 0 · 조립(B234) · 전후 비교(B148)
_ck = re.findall(r"✂ 청크 [^\n]*", MD.read_text(encoding="utf-8"))
_re = [c for c in json.loads(_P.work("parsed", f"{DID}.json").read_text(encoding="utf-8"))["chunks"] if c["meta"].get("frame") == "재현"]
show("ⓔ 청크 줄 `✂ 청크 i · R<a>~R<b> — 경로`(md · 화면 같은 함수) · 조립 — 바만 cut이면 가~마 한 청크(형제 경계 갈림) · 바 따로(경로에 바.)",
     _ck and all(re.fullmatch(r"✂ 청크 \d+ · R\d+(~R\d+)?( \(나눔 \d+/\d+\))? — .+", x) for x in _ck)
     and "✂ 청크 1 · R4~R13 — 재현 › Ⅰ. 공통사양(설명)" in _ck
     and [c["section"] for c in _re] == ["Ⅰ. 공통사양", "Ⅰ. 공통사양 > 바. 소음"] and "형제 경계 갈림" in MD.read_text(encoding="utf-8"),
     _ck[:3])
_ri, _oi = run(*ING)
_rb, _ob = run("rebuild", "--yes", "--allow-mock")
show("ⓔ 재인입 · 재구축 — 같은 원본 · 판이면 구조 LLM 0(재사용 기록 · @tree 확정 — 재사용 기록은 기본 fresh가 남기는 자리)",
     _ri == 0 and _rb == 0 and re.search(r"구조 끝 — 5시트 · 호출 0 ", _oi) and re.search(r"구조 끝 — 5시트 · 호출 0 ", _ob),
     [re.findall(r"구조 끝[^\n]*", _oi), re.findall(r"구조 끝[^\n]*", _ob), _ob[-300:] if _rb else ""])
_saved = TMP / "parsed_saved"
shutil.copytree(_P.work("parsed"), _saved)
_pe = json.loads((_saved / f"{DID}.json").read_text(encoding="utf-8"))
_u = next(u for u in _pe["structure"]["units"] if len(u.get("chunks") or []) >= 2)
_gone = _u["chunks"].pop()
_pe["chunks"] = [c for c in _pe["chunks"] if c.get("source_locator") != _gone]
(_saved / f"{DID}.json").write_text(json.dumps(_pe, ensure_ascii=False), encoding="utf-8")
_rd, _od = run("show", "structure", "--diff", str(_saved))
_sum = next((ln for ln in _od.splitlines() if ln.strip().startswith("합 —")), "")
show("B148 ⓖ 전후 비교 — 봉투 폴더 둘(한 시트의 청크 경계를 바꾼 사본) → 바뀐 시트 1 · 역할이 바뀐 시트 0",
     "청크 경계가 바뀐 시트 1" in _sum and "시트 역할이 바뀐 시트 0" in _sum, _sum.strip() or _od[-200:])

for _f in (f"{DID}@sheet_tree.json", "B236W@sheet_tree.json"):
    (_FX.EXTRACT_HINTS / _f).unlink(missing_ok=True)
shutil.rmtree(TMP, ignore_errors=True)
done()
