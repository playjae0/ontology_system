# -*- coding: utf-8 -*-
"""P3 ④ 판정과 뷰 — 하네스 자리 · 뷰 계약 · 추출 리허설 · parse run의 doc_id.

parse run 흐름은 **setup 직후 루트의 사본**에서(`ONTO_MOCK_HOME`) 돌고 B51 추출 리허설은 이 스위트의 루트에서 돈다(B121 ②ⓓ).
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p3_common import *                       # noqa: F401,F403 — 바닥은 하나다
from p3_common import _P, _reg_src, _call_names   # noqa: F401 — `*`는 밑줄 이름을 건너뛴다

import os as _os
import tempfile as _tf
from kit import render_review as _RR
from core.build import extract as _EX                                     # noqa: E402
from core.state import rehearsal as _RH                                    # noqa: E402

setup()

# ============================================================ 흐름 — 사본 루트에서 동시에 (B121 ②ⓓ)
_HOMES = Path(_tf.mkdtemp(prefix="p3view_"))


def _home(name):
    """setup 직후 클린 루트의 사본 — 폴더 이름이 지금 루트와 같다(mock 자리 판정 `paths.is_mock_home`이 같다)."""
    d = _HOMES / name / _P.home().name
    shutil.copytree(_P.home(), d)
    return d


def _at(home, *argv, fixtures=None):
    """하위 실행 — 상태 루트 `home`(사본)에서 `run.py <argv>`. 명령은 원래 그대로다."""
    env = {**_os.environ, _P.MOCK_HOME_ENV: str(home)}
    if fixtures:
        env["ONTO_FIXTURES"] = str(fixtures)
    return subprocess.run([sys.executable, str(ROOT / "run.py"), *argv], capture_output=True, text=True,
                          cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL)


def _review_at(home, dt):
    return _P.mirror(REVIEW, home) / dt


def _flow_parse(home):
    """parse run 세 꼴 — 산출 자리 `parsed/<doc_id>.json`의 이름이 doc_id다."""
    cp = str(ROOT / "tests/fixtures/old_adapters/cp.py")
    rs = [_at(home, "parse", "run", "--allow-mock", *a) for a in
          ((cp, str(RAW / "CP01.xlsx")), (cp, "CPOLD", str(RAW / "CP01.xlsx")),
           (cp, str(RAW / "CP01.xlsx"), "--doc-id", "지정본"))]
    return rs, {n: _P.mirror(_P.parsed(f"{n}.json"), home).exists() for n in ("CP01", "CPOLD", "지정본")}


def _flow_toc():
    """B51 — **이 스위트의 루트**에서 toc_report 생성 한 번 → 검수 둘(비대화형 · 켬) → 확정 → 인입.

    검수마다 생성을 다시 하지 않는다(B121 ②ⓓ) — 비대화형 검수는 리허설 산출을 남기지 않으므로 뒤의 켠 검수는
    생성 직후와 같은 바닥에서 돈다.
    """
    out = {}
    reset("toc_report")
    _EX.invalidate("TOC01")
    run("generate", "toc_report", "quality", str(RAW / "TOC01.xlsx"))
    run("review", "toc_report", "--no-llm-coord")          # 비대화형 = 추출 리허설을 묻고 끈다
    out["none"] = view_of("toc_report")
    out["review"] = Rview.cmd_review("toc_report", llm_coord=False, extract=True)   # 사람이 켠 꼴(물음의 Y)
    out["view"] = view_of("toc_report")
    out["kept"] = (_RH.place("toc_report", "TOC01", "extract", "TOC01.json").exists(), _EX.has_checkpoint("TOC01"),
                   str(_RH.place("toc_report", "TOC01")))
    out["html"] = (REVIEW / "toc_report" / "view.html").read_text(encoding="utf-8")
    run("confirm", "toc_report", "--by", "검수자")
    out["ingest"] = subprocess.run([sys.executable, str(ROOT / "run.py"), "ingest-file",
                                    str(RAW / "TOC01.xlsx"), "--doc-type", "toc_report",
                                    "--allow-mock"], capture_output=True, text=True, cwd=str(ROOT),
                                   stdin=subprocess.DEVNULL)
    out["approval"] = json.loads((REVIEW / "toc_report" / "approval.json").read_text(encoding="utf-8"))
    reset("toc_report")
    _EX.invalidate("TOC01")
    (_P.parsed() / "TOC01.json").unlink(missing_ok=True)
    return out


_H = {"parse": _home("parse")}
_pool = ThreadPoolExecutor(max_workers=1)
_F = {"parse": _pool.submit(_flow_parse, _H["parse"])}
_T = _flow_toc()                                # 이 스위트의 루트 — 화면은 그대로 흐른다


print("\n■ B50 — 하네스의 자리 (검수는 돌리지 않는다 · 생성이 부른다)")
import ast as _ast                                                  # noqa: E402

# ── ⓔ 검수는 하네스를 돌리지 않는다 (AST — 문자열이 아니라 호출을 센다)
# 등록 파트는 파일 여럿이다(B78 2b) — 파일마다 파싱해 함수→호출 표를 합친다.
# 호출 표기는 `harness(...)`일 수도 `gate.harness(...)`일 수도 있으므로 **이름**으로 센다.
_calls = {}
for _rf in sorted((ROOT / "cli" / "register").glob("*.py")):
    for n in _ast.parse(_rf.read_text(encoding="utf-8")).body:
        if isinstance(n, _ast.FunctionDef):
            _calls[n.name] = _call_names(n)
show("② cmd_review에 harness 호출 0건 — 검수는 내용만 본다",
     _calls.get("cmd_review", []).count("harness") == 0)
# **생성은 단계 함수로 갈렸다**(B78 2c) — 성질은 「생성 단계 어딘가가 관문으로
# 넘긴다」이지 「cmd_generate 본문에 그 호출이 있다」가 아니다.
_gen_calls = [c for f, v in _calls.items() if f.startswith(("cmd_generate", "_cmd_generate", "_use_basic"))   # 산문 생성은 기본 어댑터 단계가 넘긴다(B265)
              for c in v]
show("② 하네스 호출은 machine_gate 한 곳이다 (생성이 부른다)",
     _calls.get("machine_gate", []).count("harness") == 1
     and _gen_calls.count("_finish_generate") >= 1)

show("② 하네스 수리 — 조각 0건이 이제 FAIL이다 (구판은 검사 전에 돌아갔다)",
     (lambda t: t.index("조각 {len(pieces)}건 산출")
      < t.index("if not pieces:\n        return pieces"))(
         (ROOT / "kit/run_adapter.py").read_text(encoding="utf-8")))

# ── ② D-79에 rehearsal · 렌더러가 낸다
_vs = json.loads((ROOT / "kit/검수뷰_데이터스키마.json").read_text(encoding="utf-8"))
_summ = (_vs["properties"]["sections"]["properties"]["parse_result"]
         ["properties"]["summary"]["properties"])
show("② D-79 계약에 summary.rehearsal이 있다 (실려 있는데 계약에 없던 키)",
     "rehearsal" in _summ
     and set(_summ["rehearsal"]["properties"]) == {"max_rows", "full_rows", "truncated"})
_rh = _RR.render({"doc_type": "x", "adapter_version": "1", "payload_kind": "table",
                  "sections": {"parse_result": {
                      "summary": {"samples": 2, "pieces": 200, "fill_rate": {},
                                  "rehearsal": {"max_rows": 200, "full_rows": 5231,
                                                "truncated": True}},
                      "anomalies": [], "normal": {"excerpt": [], "all": [],
                                                  "columns": [], "tree": []}},
                      "role_table": [], "adapter_summary": {}}})
# 문구는 재지 않는다 — 부분 리허설 줄이 전 행 수와 파싱한 행 수를 함께 싣는가(B121 ②ⓐ)
_rhl = [l for l in _rh.splitlines() if "부분 리허설" in l]
show("② 렌더러가 「부분 리허설 — 전 M행 중 앞 N행」을 요약에 낸다 (승인 근거)",
     any("5,231" in l and "200" in l for l in _rhl), _rhl[:1])
show("② 전량 파싱이면 그 줄이 없다 (없는 사실을 만들지 않는다)",
     "부분 리허설" not in _RR.render(
         {"doc_type": "x", "adapter_version": "1", "payload_kind": "table",
          "sections": {"parse_result": {"summary": {"samples": 1, "pieces": 3,
                                                    "fill_rate": {}, "rehearsal": {}},
                                        "anomalies": [], "normal": {"excerpt": [], "all": [],
                                                                    "columns": [], "tree": []}},
                       "role_table": [], "adapter_summary": {}}}))

# ============================================================ B51 추출 리허설 · doc_id
print("\n■ B51 — prose ②구획은 추출 리허설 · parse run의 doc_id 파생")

# ── ② parse run — doc_id는 선택이다 (§7.1) · 산출 자리의 이름으로 잰다(화면 문구가 아니다 · B121 ②ⓐ)
(_p1, _p2, _p3), _made = _F["parse"].result()
show("② 새 형 — doc_id를 파일명에서 파생한다 (ingest-file과 같은 규칙) — parsed/CP01.json",
     _made["CP01"] and _p1.returncode == 0, _p1.stdout.splitlines()[:1])
show("② 구형 4인자도 그대로 받는다 (둘째가 파일이 아니면 doc_id다) — parsed/CPOLD.json",
     _made["CPOLD"] and _p2.returncode == 0)
show("② --doc-id가 파생을 이긴다 — parsed/지정본.json", _made["지정본"] and _p3.returncode == 0)
show("② 파생 함수는 한 곳이다 — cli/ingest.doc_id_of를 부른다(복제 0)",
     "from cli.ingest import doc_id_of" in
     (ROOT / "cli/parse.py").read_text(encoding="utf-8")
     and "def doc_id_of" not in (ROOT / "cli/parse.py").read_text(encoding="utf-8"))

# ── ① prose 검수 뷰 — 추출 리허설이 운영과 같은 함수·같은 파일이다 (한 번 생성 · 검수 셋 — `_flow_toc`)
_pool.shutdown()
shutil.rmtree(_HOMES, ignore_errors=True)
_v51 = _T["view"]
_xr = _v51["sections"].get("extract_rehearsal") or {}
show("① prose ②구획이 추출 리허설이다 (배정표가 아니다)",
     "extract_rehearsal" in _v51["sections"] and "role_table" not in _v51["sections"]
     and len(_v51["sections"]) == 3)
show("① 청크별 후보와 카테고리 집계가 데이터에 있다 (렌더러는 계산하지 않는다)",
     _xr.get("totals", {}).get("chunks", 0) > 0 and isinstance(_xr.get("by_chunk"), list)
     and isinstance(_xr.get("category_counts"), dict),
     str(_xr.get("totals")))
show("① 재현 조건이 실린다 — 출처·지시문 판본·config 판본",
     _xr.get("source") in ("mock", "live") and _xr.get("prompt_version")
     and _xr.get("config_version"), f"{_xr.get('source')} · {_xr.get('prompt_version')}")
show("① ⓑ 리허설이 **운영의 doc_id**로 체크포인트를 리허설 산출 자리에 남긴다 — 운영 자리는 그대로 (B116 · 기대 변경)",
     _T["kept"][0] and not _T["kept"][1], _T["kept"][2])
show("① 화면 제목이 「추출 리허설 — 층 어휘가 이 문서에 적용된 결과」다",
     "구획 2 · 추출 리허설 — 층 어휘가 이 문서에 적용된 결과" in _T["html"]
     and "청크별 후보" in _T["html"])
show("① ⓑ 확정 뒤 운영 인입이 그 체크포인트를 **재사용**한다 (LLM 호출 추가 0)",
     "[추출 체크포인트 재사용]" in _T["ingest"].stdout,
     [l.strip() for l in _T["ingest"].stdout.splitlines() if "성공" in l][:1])
_appr51 = _T["approval"]
show("① ⓔ 승인 기록에 요약이 실린다 — 무엇이 뽑히는 것을 보고 승인했나",
     (_appr51.get("추출 리허설") or {}).get("totals")
     and (_appr51["추출 리허설"]).get("category_counts") is not None)

# ── ⓓ 비대화형이면 끄고 그 사실을 뷰가 말한다
_xr3 = _T["none"]["sections"].get("extract_rehearsal") or {}
show("① ⓓ 비대화형이면 끄고 뷰에 「추출 리허설 없음」을 남긴다 (조용한 구간 0)",
     _xr3.get("source") == "none" and "없음" in (_xr3.get("note") or ""),
     str(_xr3))
show("① prose의 리허설 기본은 전량이다 (부분 리허설의 근거는 table의 것)",
     not (_T["none"]["sections"]["parse_result"]["summary"]
          .get("rehearsal") or {}).get("truncated"))


done()
