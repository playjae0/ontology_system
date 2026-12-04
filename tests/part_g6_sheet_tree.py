# -*- coding: utf-8 -*-
"""G6 — **시트 목차 — 비교용 그림자**(B230) — 재료(초안 결론 0 · 묶음 사실 · 앞 시트 참고) · 판단(mock 힌트 — 형식 위반이면 한 번 더) ·
검사(버림 + 판단 필요 · 일관성 표시 · 힌트 대조) · 비교 명령 `parse compare`(예고 · `--yes` · 요약 · 다른 줄 표 · 지금 없음 · 옛 확정 · 명령 ·
길이 초과 · md · json) · **지금 길의 보존분 · 확정 · 고침 · 청크 · 그래프는 비교 전 · 뒤 같다**.
창작 시트 다섯(요청문 그대로): ⓐ 「14) 가. 15)」 끊긴 꼴 ⓑ 시트 이름 줄 R1 · 양식 R2 · 머리 R3 ⓒ 제목 아래 「1)~10)」 항목 줄 ⓓ 같은 서명에
대상 · 설명 섞임 ⓔ 보기 상한을 넘는 긴 시트.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g65_common import *          # noqa: F401,F403 — 바닥은 하나다
from g65_common import _P, done   # noqa: F401 — `*`는 밑줄 이름을 건너뛴다

from openpyxl import Workbook                            # noqa: E402
from cli import structure_compare as CMP                 # noqa: E402
from core.build import sheet_tree as T, structure as SR  # noqa: E402
from core.state import fixtures as _FX                   # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="b230_"))
DOC = TMP / "B230X.xlsx"
SHEETS = [("끊긴꼴", ["14) 검사 기준", "가. 외관 검사", "외관은 육안으로 확인한다", "나. 치수 검사", "치수는 캘리퍼스로 잰다",
                    "15) 포장 기준", "포장은 진공 포장으로 한다"]),
          ("RFQ요약", ["RFQ요약", "양식 RF-01 · 작성일 2026-12-01", "조립 설비 견적 요청", "1. 공급 범위", "노칭 설비 1식", "2. 납기",
                     "발주 후 6개월"]),
          ("항목열", ["1. 공급 품목"] + [f"{i}) 부품 {i}번 사양 확인" for i in range(1, 11)] + ["2. 시운전", "시운전은 현장에서 한다"]),
          ("섞임", ["1. 노칭기", "노칭 속도 60 ppm", "2. 일반 사항", "본 사양은 견적용이다", "3. 스태킹기", "적층 정밀도 0.1 mm",
                  "4. 품질 요구", "불량률 0.1% 이하"]),
          ("긴시트", ["1. 긴 목록"] + [f"본문 줄 {i}" for i in range(1, 651)])]
wb = Workbook()
wb.remove(wb.active)
for name, lines in SHEETS:
    ws = wb.create_sheet(title=name)
    for t in lines:
        ws.append([t])
wb.save(DOC)


def H(row, parent=None, role="설명", name=None, cut=False):
    return {"row": row, "parent": parent, "role": role, "name": name, "cut": cut, "why": "시험"}


def A(heads, head=None, ignore=()):
    return {"head": head and {"row": head, "why": "시험"}, "ignore": [{"from": a, "to": b, "why": "시험"} for a, b in ignore],
            "headings": heads, "hint_status": []}


HINT = {"끊긴꼴": [A([H(1), H(2, 4), H(4, 1), H(99), H(6)]),                # 뒤의 부모 · 시트 밖 줄 → 버림 → 한 번 더
                 A([H(1), H(2, 1), H(4, 6), H(6)])],                       # 다시 묻기 답에도 뒤의 부모 하나(판단 필요로 남는다)
        "RFQ요약": A([H(4), H(6)], head=3, ignore=[(1, 2)]),
        "항목열": A([H(1), H(12)]),                                         # 1) ~ 10)은 본문
        "섞임": A([H(1, role="대상", name="노칭기"), H(3), H(5, role="대상", name="스태킹기"), H(7)])}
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
_views = [ln for labs in FR.values() for ln in T.view(labs)]
_f1, _f2 = T.facts(FR["끊긴꼴"]), T.facts(FR["RFQ요약"])
_ref = T.ref_lines([("끊긴꼴", FR["끊긴꼴"], T.check(HINT["끊긴꼴"][1], FR["끊긴꼴"])[0])])
show("ⓐ 재료 — 보기에 초안 결론 표시 0(✂ · 깊이 # · 판단 필요 ? · 까닭 ↳ · 머리) · 이어짐 · 다시 시작 · 시트 이름 줄 · 앞 시트 참고",
     _views and not [ln for ln in _views if any(k in ln for k in ("✂", " #", "?ⓐ", "↳", "머리", "판단 필요"))]
     and "R1~R6 「1)」 14~15 이어짐" in _f1 and any(f.startswith("R2 「가.」 첫 서수") for f in _f1)
     and "R1 글이 시트 이름과 같다" in _f2 and _ref and all("참고 — 규칙 아님" in x for x in _ref),
     f"{_f1} · {_f2[-1:]} · {_ref[:1]}")

# 지금 길 위에 사람 기록 — 옛 확정(목차 판이 다르다) · 사람 고침(명령)
SR.confirm("B230X", "섞임", {"headings": [{"row": 1, "parent": None, "role": "대상"}, {"row": 5, "parent": None, "role": "대상"}],
                            "labels": "시험", "mode": "ladder"})
_cf = json.loads(SR.confirmed_path().read_text(encoding="utf-8"))
_cf["B230X"]["섞임"]["toc"] = "옛"
SR.confirmed_path().write_text(json.dumps(_cf, ensure_ascii=False), encoding="utf-8")
SR.record_fix("B230X", "항목열", 3, {"what": ["제목 뺌"]})
_before = state_hash()

# ⓒ 예고 뒤 비대화형 — --yes 없으면 호출 0 · 비교 파일 0
_cmp = _P.work("struct_compare", "B230X.json")
_r0 = run("parse", "compare", str(DOC), "--sheets", "*:read")
show("ⓒ 예고 뒤 비대화형은 --yes 없으면 부르지 않는다(rc 1 · 비교 파일 0)",
     _r0.returncode == 1 and "예고 — 시트 5 · 비교 밖 1" in _r0.stdout and "호출 0" in _r0.stdout and not _cmp.exists(),
     _r0.stdout.strip().splitlines()[:2])
_r1 = run("parse", "compare", str(DOC), "--sheets", "*:read", "--hint", "RFQ요약=3행이 주제", "--yes")
J = json.loads(_cmp.read_text(encoding="utf-8")) if _cmp.exists() else {"sheets": {}}
S = J["sheets"]
_k1 = S.get("끊긴꼴") or {}
_first = T.check((_k1.get("answers") or [{}])[0], FR["끊긴꼴"])[1]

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
show("ⓒ 시트마다 요약 줄(줄 글자 0) · 다른 줄 표 · 「옛 확정」 · 「명령」 · 「길이 초과 — 비교 밖」 · md · json",
     _r1.returncode == 0 and all(f"시트 '{n}' — 줄" in _out for n, _l in SHEETS) and "머리 지금 R1 / 새 R3 / 확정 —" in _out
     and "(옛 확정)" in _out and any(ln.strip().startswith("| R3 |") and "명령" in ln for ln in _out.splitlines())
     and "길이 초과 — 비교 밖" in _out
     and "치수 검사" not in _out and _md.exists() and "치수 검사" in _md.read_text(encoding="utf-8")
     and S.get("긴시트") == {"skip": True, "result": None}, _out.strip().splitlines()[:3])
shutil.copy(DOC, TMP / "B230Y.xlsx")
_r2 = run("parse", "compare", str(TMP / "B230Y.xlsx"), "--sheets", "*:read", "--yes")
show("ⓒ 구조 보존분이 없는 문서는 「지금 없음」 · 힌트 없는 시트는 판정 없음(호출 0)",
     _r2.returncode == 0 and "지금 없음(먼저 ingest-file … --split-only)" in _r2.stdout and "호출 1" not in _r2.stdout,
     _r2.stdout.strip().splitlines()[2:3])

# ⓓ 지금 산출 바이트 같음
_after = state_hash()
show("ⓓ 비교 명령 전 · 뒤 지금 길의 구조 보존분 · 확정 · 고침 · 청크 · 그래프 · 봉투가 같다",
     _before and _before == _after, [k for k in _after if _before.get(k) != _after[k]][:3])

(_FX.EXTRACT_HINTS / "B230X@sheet_tree.json").unlink(missing_ok=True)
shutil.rmtree(TMP, ignore_errors=True)
done()
