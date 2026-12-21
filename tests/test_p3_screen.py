# -*- coding: utf-8 -*-
"""P3 ⑥ 화면 — 관문 전 구간 · 막는 이유와 다음 줄 · status·confirm 재실행 (산문 등록 — 표 등록은 연기 시험 B265 길)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p3_common import *                       # noqa: F401,F403 — 바닥은 하나다
from p3_common import _P, _reg_src, _call_names   # noqa: F401 — `*`는 밑줄 이름을 건너뛴다

import ast as _ast
import atexit as _ax
from concurrent.futures import ThreadPoolExecutor as _Pool
import os as _os
import tempfile as _tf

setup()


# ── 곁 루트 — 서로 기대지 않는 흐름은 다른 상태 루트에서 미리 띄운다 (B121 ②ⓓ) ──────
#
# 산문 포맷 기본값(B59 ③ · pptx_b59) · 저장값을 안 믿는 관문(B60 ① · toc60)은 이 스위트의 다른 구획이 남긴 상태를 읽지 않는다. 그래서 **루트마다
# 흐름 하나**로 동시에 돌리고 판정은 제 구획에서 한다 — 같은 루트에 하위 실행 둘이 도는 일은
# 없다. 루트는 setup() 직후 바닥의 사본이고 이름이 `state_mock`이라 mock 루트와 같게 돈다
# (`core/paths.py` `ONTO_MOCK_HOME` 머리말). 곁 루트의 산출은 `_P.mirror`로 그 루트에서 읽는다.
_TMP = Path(_tf.mkdtemp(prefix="p3screen_"))
_ax.register(shutil.rmtree, _TMP, True)
for _dt in ("pptx_b59", "toc60"):
    reset(_dt)                                 # 사본이 옛 판을 물려받지 않게 — 바닥에서 먼저 치운다


def _side(name):
    home = _TMP / name / "state_mock"
    shutil.copytree(_P.home(), home)           # 사본은 띄우기 전에 뜬다 — 바닥이 움직이기 전이다
    return home, {**_os.environ, "ONTO_MOCK_HOME": str(home)}


def _flow59(env):
    """B59 ③ — **플래그 없이** 산문 포맷 표본을 생성한다(`run()`은 `--no-basic`을 붙여 여기서 안 쓴다)."""
    return subprocess.run([sys.executable, str(ROOT / "run.py"), "register", "generate",
                           "pptx_b59", "quality", str(RAW / "PPT_basic.pptx"),
                           "--allow-mock"], capture_output=True, text=True,
                          cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL)


def _flow60(home, env):
    """B60 ① — 산문 generate → 작업 사본 어댑터를 import에서 죽게 → confirm → 옛 판 harness_out → status.

    판정은 「B60 ①」 구획이 한다 — 여기서는 돌리고 그 루트의 산출을 모아 돌려준다.
    """
    def reg(*a):
        return subprocess.run([sys.executable, str(ROOT / "run.py"), "register", *a,
                               "--allow-mock"], capture_output=True, text=True,
                              cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL)

    st_p = _P.mirror(REVIEW / "toc60" / "state.json", home)
    reg("generate", "toc60", "process", str(RAW / "TOC01.xlsx"))
    st = json.loads(st_p.read_text(encoding="utf-8"))
    out = {"saved_pass": st["machine_gate"] == "PASS"}
    # 디스크의 어댑터만 바꾼다 — 저장값은 PASS 그대로다(관문이 읽는 것은 `state.adapter`의 작업 사본).
    ad = _P.mirror(_P.registry(st["adapter"]), home)
    ad.write_text('raise RuntimeError("b60")\n' + ad.read_text(encoding="utf-8"), encoding="utf-8")
    out["confirm"] = reg("confirm", "toc60", "--by", "검수자")
    _dt_p = _P.mirror(store.path(store.DOC_TYPES), home)
    out["registered"] = "toc60" in (json.loads(_dt_p.read_text(encoding="utf-8"))
                                    if _dt_p.exists() else {})
    st = json.loads(st_p.read_text(encoding="utf-8"))
    out["gate"] = st["machine_gate"]
    # 옛 판(태그 없는 harness_out)을 두고 status → 관문이 돌고 태그 붙은 블록이 뜬다.
    st["harness_out"] = re.sub(r"(\[(?:PASS|FAIL)\])\s+G[0-9A-Z]{2}\s\s", r"\1 ", st["harness_out"])
    st_p.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    out["status"] = reg("status", "toc60")
    out["harness_out"] = json.loads(st_p.read_text(encoding="utf-8"))["harness_out"]
    return out


_POOL = _Pool(max_workers=3)
_h59, _e59 = _side("pptx_b59")
_f59 = _POOL.submit(_flow59, _e59)
_h60, _e60 = _side("toc60")
_f60 = _POOL.submit(_flow60, _h60, _e60)


print("\n■ B58 ② — 관문이 pipeline.parse 전 구간을 돈다")

_KIT_SRC = (ROOT / "kit" / "run_adapter.py").read_text(encoding="utf-8")

# ⓐ **관문과 검수 리허설이 같은 함수를 부른다.** 이것이 「관문 PASS 뒤 검수에서
# 기계 오류가 날 자리가 없다」의 근거다 — 두 곳이 다른 함수를 부르면 한쪽만 통과하는
# 경로가 생기고, 그 틈이 곧 사내가 겪던 「검수에서 처음 깨진다」다.
# **부르는 것을 센다**(AST) — 「pipeline.parse를 돈다」는 주석은 아무것도 돌리지 않는다.
_kit_calls = {n.func.attr for n in _ast.walk(_ast.parse(_KIT_SRC))
              if isinstance(n, _ast.Call) and isinstance(n.func, _ast.Attribute)}
_REGSRC = _reg_src()
_reg_calls = {n.func.attr for n in _ast.walk(_ast.parse(_REGSRC))
              if isinstance(n, _ast.Call) and isinstance(n.func, _ast.Attribute)}
show("②ⓐ 관문이 pipeline.parse를 **부른다** (검수 리허설과 같은 함수)",
     "parse" in _kit_calls and "parse" in _reg_calls)
show("②ⓐ 관문은 하네스 실물을 부르는 구조 그대로다 (재작성 아님)",
     "run_adapter.py" in _REGSRC)

# ⓒ **관문이 LLM을 부르지 않는다.** 무엇을 주입하지 않는가가 규격이라, 주입 인자
# 이름이 하네스 안에 **하나도 나타나지 않는 것**으로 잰다.
_gate_body = _KIT_SRC.split("def run_pipeline")[1].split("\n# ---")[0]
_gate_code = "\n".join(l for l in _gate_body.splitlines()
                       if not l.lstrip().startswith("#"))
_injected = [pt for pt in ("summarize=", "pick_coord=", "map_structure=")
             if pt in _gate_code]
show("②ⓒ 관문이 LLM 지점 3종을 주입하지 않는다 (무LLM 대체 경로로 돈다)",
     not _injected, str(_injected))
show("②ⓒ 관문 안에 LLM 게이트웨이 미적재 어서션이 있다 (문면이 아니라 sys.modules)",
     '"core.llm" not in sys.modules' in _KIT_SRC)

# ⓑ **tagger에서 깨지는 검체는 관문에서 잡힌다** — 검수까지 가지 않는다.
# 이 검체는 ①~④를 통과한다(조각도 나오고 스키마도 맞다). 구판 관문은 통과시켰다.
_BRK = ROOT / "tests/fixtures/검체/gate_break_tagger.py"
_brk_ok, _brk_out = Rgate.harness(_BRK, _BRK.with_suffix(".json"), [RAW / "CP01.xlsx"])
_stages = _brk_out.split("⑤ 파서 전 구간")
show("②ⓑ 깨지는 검체가 관문에서 FAIL이다 (검수까지 가지 않는다)",
     not _brk_ok and len(_stages) == 2)
show("②ⓑ ①~④는 통과했다 — 구판 관문이 이 어댑터를 놓친 자리다",
     "[FAIL]" not in _stages[0], str([l.strip() for l in _stages[0].splitlines()
                                      if "[FAIL]" in l][:2]))
# **코드로 잰다**(B59 ①) — 라벨 문면은 바뀔 수 있지만 `G51`은 그 검사에 박힌
# 고정값이고, 예외 원문이 상세에 실려 있다는 것이 ②의 성질이다.
_f5 = Rgate.fail_lines(_stages[1])
show("②ⓑ 잡은 자리가 ⑤다 — G51(파서 전 구간)이 예외 원문과 함께 FAIL이다",
     # 기대 변경(B125 ④ — 공정 목록은 산문 조각의 정상 표현 · 표 레코드의 목록은 계약 검사가 잡는다: G51 「unhashable」 → G52 「목록이다」 · 자리는 ⑤ 그대로)
     [c for c, _l, _d in _f5] == ["G52"] and "process_ref가 목록이다" in _f5[0][2],
     str(_f5[:1]))

# ⓐ 실증 — prose 1건은 관문 PASS 뒤 검수에서 이상 0이다.
reset("toc_report")
_g = run("generate", "toc_report", "process", str(RAW / "TOC01.xlsx"))
_hp = "⑤ 파서 전 구간" in json.loads(
    (REVIEW / "toc_report" / "state.json").read_text(encoding="utf-8"))["harness_out"]
show("②ⓐ prose — 관문이 ⑤까지 돌고 PASS했다",
     "기계 관문 PASS" in _g.stdout and _hp)
_r2 = run("review", "toc_report")                    # mock · 비대화형 — 좌표 보조 · 추출 리허설은 끈다
_r2ok = _r2.returncode == 0 and (REVIEW / "toc_report" / "view.json").exists()   # ⑤가 이 실행을 쓴다 (B121 ②ⓓ)
_an = view_of("toc_report")["sections"]["parse_result"]["anomalies"]
show("②ⓐ prose — 검수 화면에 기계 오류 0 (failure 종 0건)",
     not [a for a in _an if a["kind"] == "failure"], str(_an[:2]))

# **관문이 남긴 자리는 관문이 치운다** — 운영 doc_id의 구조 지도를 덮으면 아직
# 등록도 안 된 어댑터의 산출이 운영 인입의 chunk_id를 흔든다.
show("②ⓐ 관문이 자기 구조 지도를 남기지 않는다 (운영 보존분과 섞이지 않는다)",
     not [q for q in (_P.extract() / "struct_maps").glob("_gate_*.json")],
     str([q.name for q in (_P.extract() / "struct_maps").glob("*.json")][:4]))


# ── B58 ⑤ 검수 뷰는 생성이 만든다 + 분할 분포 ──────────────────────────
print("\n■ B58 ⑤ — generate가 뷰까지 만든다 · review는 고칠 때만")

reset("toc_report")
_g5 = run("generate", "toc_report", "process",
          str(RAW / "TOC01.xlsx"), str(RAW / "TOC02.xlsx"))
_vh = REVIEW / "toc_report" / "view.html"
show("⑤ⓐ generate가 관문 PASS 뒤 view.html까지 만든다",
     _g5.returncode == 0 and _vh.exists() and _vh.stat().st_size > 0)
show("⑤ⓐ 그 경로를 화면이 찍는다 (사람이 어디를 볼지 안다)",
     "view.html" in _g5.stdout and "register confirm toc_report" in _g5.stdout)
# **뷰를 만드는 함수는 하나다** — 두 벌이면 「생성이 보여 준 화면」과 「검수가
# 보여 주는 화면」이 갈리고, 사람이 승인한 것이 어느 쪽인지 사후에 못 가린다.
show("⑤ⓐ 생성이 검수와 **같은 함수**를 부른다 (뷰 경로가 둘이 아니다)",
     "cmd_review(doc_type, llm_coord=False, extract=False)" in
     _reg_src())
# **생성은 LLM을 켜지 않는다** — 비용 관문은 사람이 켜는 것이고, 그 자리가 review다.
# **성질은 「생성이 비용 스위치를 켜지 않는다」이지 화면에 어느 문장이 있느냐가
# 아니다**(B69 ② — 진행 줄이 표기 단위가 되면서 옛 문면이 사라졌다). 켜는 자리는
# review이고, 생성은 둘 다 끈 채로 부른다.
show("⑤ⓐ 생성의 뷰 산출에 비용 스위치가 꺼져 있다 (좌표 보조·추출 리허설)",
     "추출 리허설 끔" in _g5.stdout
     and "cmd_review(doc_type, llm_coord=False, extract=False)" in
     _reg_src()
     and not re.search(r"좌표 태깅 .*\d+/\d+표기", _g5.stdout))
# **review는 남는다** — 없애면 재생성 지시·좌표 보조·추출 리허설의 자리가 사라진다.
# 같은 review 명령(같은 플래그)을 ②ⓐ에서 이미 돌렸다 — 그 실행을 잰다(B121 ②ⓓ).
show("⑤ review는 선택 명령으로 남는다 (고칠 때 들어가는 자리)", _r2ok)
# ⓐ **review 없이 confirm이 된다.** — 위 generate가 막 세운 판을 그대로 확정한다
# (review를 끼우지 않았으니 다시 세울 까닭이 없다 · B121 ②ⓓ).
_c5 = run("confirm", "toc_report", "--by", "검수자 정")
show("⑤ⓐ review를 거치지 않고 confirm이 선다 (generate → 뷰 확인 → confirm)",
     _c5.returncode == 0 and registry.lookup("toc_report") is not None)

_v5 = view_of("toc_report")
_sum5 = _v5["sections"]["parse_result"]["summary"]
_html5 = _vh.read_text(encoding="utf-8")
# ⓑ **분포·고른 레벨·사유** — 값은 산출자가 채우고 렌더러는 그린다(§6.6-3).
_pick5 = [p for r in _sum5["split"] for p in (r.get("레벨_선택") or [])]
show("⑤ⓑ prose 화면에 레벨별 분포가 있다 (청크수·행수 min/max/avg·구간내)",
     _pick5 and all({"청크수", "행수_최소", "행수_최대", "행수_평균", "구간내_청크수"}
                    <= set(d) for p in _pick5 for d in (p["레벨_분포"] or {}).values()))
show("⑤ⓑ 규칙이 고른 레벨과 사유가 함께 있다",
     all(p.get("분할_레벨") is not None and p.get("분할_레벨_사유") for p in _pick5)
     and "목표 구간" in _pick5[0]["분할_레벨_사유"])
# ⓒ **짧은 쪽·긴 쪽 분리** — 처방이 다르다. 값도 화면도 갈라져 있어야 한다.
show("⑤ⓒ 목표 구간 밖이 짧은 쪽·긴 쪽으로 갈려 있다 (값)",
     all({"너무_짧은_청크", "너무_긴_청크", "목표구간"} <= set(r)
         for r in _sum5["split"]))
show("⑤ⓒ 화면이 둘을 각각 센다 — 처방이 다르다는 말이 함께 있다",
     "너무 짧음" in _html5 and "너무 긺" in _html5
     and "짧으면 레벨을 얕게" in _html5 and "길면 깊게" in _html5)
# **최근접 폴백은 머리에 선다** — 표 안의 한 칸이면 접힌 화면에서 사라진다.
show("⑤ⓒ 최근접 폴백이 머리에 표시된다 (TOC02가 그 경우다)",
     any(p.get("분할_레벨_구간밖") for p in _pick5)
     and "분할 레벨이 목표 구간 밖이다" in _html5
     and _html5.index("분할 레벨이 목표 구간 밖이다") < _html5.index("분할 크기 분포"))
# **형태 판정 다섯 값이 화면에 그대로** — 사람이 정할 것이 그 값이다.
show("⑤ 형태 판정 다섯 값이 뷰와 화면에 그대로 실린다 (문서 1 C37)",
     len(_sum5["form"]) == 2
     and all(len(f["signals"]) == 5 and len(f["votes"]) == 5 for f in _sum5["form"])
     and "형태 판정 — table이냐 prose냐" in _html5
     and "indent_share" in _html5)

# **사람에게 올라온 문서는 이상 신호로도 뜬다** — 요약 표에만 두면 접힌 화면에서
# 사라진다(§6.6-1 「이상 신호는 전량 필수 표시」). 판정기를 직접 넣어 확인한다.
_amb = {}
for _r in range(1, 21):
    for _i in range(12):
        _amb[f"{chr(65 + _i)}{_r}"] = f"{chr(65 + _i)}{_r} 고유값 {_r}-{_i}"
_ind = {a: 1 for a in list(_amb)[:int(round(len(_amb) * 0.85))]}
_raw_amb = {"format": "xlsx", "sheets": [{"name": "S", "max_row": 20, "max_col": 12,
            "cells": _amb, "merged": [], "indent": _ind, "bold": [], "images": []}]}
from parser import form as _FORM                                    # noqa: E402


class _FakeRes:
    """`build_view`가 보는 최소 파싱 결과 — 형태 판정 갈래만 보려는 자리다."""
    ok, doc_id, failures = True, "AMB01", []
    report, envelope = {}, {"chunks": []}


_st_amb = json.loads((REVIEW / "toc_report" / "state.json").read_text(encoding="utf-8"))
_amb_path = Path(_tf.mkdtemp(prefix="b58amb_")) / "_b58_amb.xlsx"     # 임시 자리(레포에 쓰지 않는다 · B133)
_orig_judge, _orig_read = _FORM.judge, R.reader.read
try:
    # 표본 하나가 **사람에게 올라오는** 상황을 만든다 — 판정기는 그대로 두고
    # 그 문서의 raw만 갈아 끼운다(판정 규칙을 흉내 내지 않는다).
    _amb_path.write_bytes(b"")
    R.reader.read = lambda pth: _raw_amb if str(pth).endswith("_b58_amb.xlsx") else _orig_read(pth)
    _view_amb = Rview.build_view({**_st_amb, "samples": [str(_amb_path)]},
                             [_FakeRes()], True, "")
    _qs = [a for a in _view_amb["sections"]["parse_result"]["anomalies"]
           if a["kind"] == "question" and "형태 판정" in a["message"]]
    show("⑤ 사람에게 올라온 형태 판정은 **이상 신호로도** 뜬다 (§6.6-1 전량 표시)",
         _FORM.judge(_raw_amb)["verdict"] is None and len(_qs) == 1
         and len(_qs[0]["detail"]["signals"]) == 5,
         _qs[0]["message"][:60] if _qs else "질문 0건")
finally:
    R.reader.read = _orig_read
    _amb_path.unlink(missing_ok=True)

# **시험이 자기 등재를 치운다** — ⓐ의 confirm이 어댑터·스키마를 정본 자리로
# 승격시킨다(문서 6 §6.5). 남기면 다음 실행에서 `toc_report`가 **내장**으로 보여
# 이 스위트의 앞머리가 통째로 붉는다(실측: 4 PASS / 1 FAIL로 멈췄다).
reset("toc_report")
show("⑤ 시험이 승격시킨 정본을 치웠다 (다음 실행으로 새지 않는다)",
     registry.lookup("toc_report") is None
     and not (_P.adapters() / "toc_report.py").exists()
     and not (_P.schemas() / "toc_report.json").exists())


# ── B59 관문이 막을 때 사람이 다음 줄을 안다 ────────────────────────────
print("\n■ B59 — 막는 것은 맞다. 안 알려주는 게 틀렸다")

import re as _re                                              # noqa: E402
# 관문은 파일 넷이다(B78 2c — 표·화면·검사·실행기). 라벨은 **파트 전체**에서 센다.
_KIT59 = " ".join(_p.read_text(encoding="utf-8")
                  for _p in sorted((ROOT / "kit").glob("gate_*.py"))
                  ) + (ROOT / "kit" / "run_adapter.py").read_text(encoding="utf-8")
_REG59 = _reg_src()

# ①ⓑ **셋이 같은 함수를 부른다** — 문면이 세 벌이면 그중 하나만 고쳐지는 날이 오고,
# 사람은 어느 화면을 믿을지 모른다. 호출을 센다(주석이 아니다).
# 파트가 파일 여럿이므로(B78 2b) 파일마다 파싱하고, 호출 표기는 **이름**으로 센다
# (`gate_block(...)`과 `gate.gate_block(...)`은 같은 호출이다).
_calls59 = {}
for _rf59 in sorted((ROOT / "cli" / "register").glob("*.py")):
    for _n in _ast.walk(_ast.parse(_rf59.read_text(encoding="utf-8"))):
        if isinstance(_n, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
            _calls59[_n.name] = set(_call_names(_n))
show("①ⓑ confirm·review·status 셋이 **같은 함수**(gate_block)를 부른다",
     all("gate_block" in _calls59.get(f, set())
         for f in ("cmd_confirm", "cmd_review", "cmd_status")),
     str({f: "gate_block" in _calls59.get(f, set())
          for f in ("cmd_confirm", "cmd_review", "cmd_status")}))

# ①ⓒ **태그는 라벨에 1:1로 박힌다** — 코드 없는 라벨 0 · 한 코드에 두 라벨 0.
# 순번이 아니라 고정값이라야 단이 늘어도 밀리지 않는다.
_labels59 = _re.findall(r'show\(\s*f?"([^"]+)"', _KIT59)
_nocode = [l for l in _labels59 if not _re.match(r"^G[0-9A-Z]{2}  ", l)]
_bycode = {}
for _l in _labels59:
    _bycode.setdefault(_l[:3], set()).add(_l[5:])
_dup59 = {c: v for c, v in _bycode.items() if len(v) > 1}
show("①ⓒ 모든 판정 라벨에 태그가 있다 (코드 없는 라벨 0)",
     not _nocode and _labels59, f"라벨 {len(_labels59)} · 무태그 {len(_nocode)}")
show("①ⓒ 태그와 라벨이 1:1이다 (한 태그에 두 라벨 0)",
     not _dup59 and _bycode, f"태그 {len(_bycode)}종 · 충돌 {len(_dup59)}")
# **문면 규격의 정본은 킷이다** — register가 제 정규식을 따로 갖지 않는다.
show("①ⓒ 판정 줄 문면 규격이 한 자리다 (register가 킷의 LINE_RE를 읽는다)",
     "LINE_RE" in _KIT59 and "_kit_line_re()" in _REG59
     and Rgate._kit_line_re() == _re.search(r'^LINE_RE = r"(.+)"$', _KIT59, _re.M).group(1))
# **블록이 코드·라벨·상세를 되살린다** — 사람이 state.json을 열지 않는다.
_demo59 = ('  [PASS] G16  ADAPTER 선언 존재\n'
           '  [FAIL] G15  읽음 (대응표 · 어댑터 import)  — RuntimeError: b60\n'
           '  [FAIL] G51  파서 전 구간이 예외 없이 완주 (y)  — TypeError: boom')
show("① FAIL 줄만 코드·라벨·상세로 되살아난다 (PASS는 섞이지 않는다)",
     [x[0] for x in Rgate.fail_lines(_demo59)] == ["G15", "G51"]
     and Rgate.fail_lines(_demo59)[1][2] == "TypeError: boom")

# ①ⓓ **사람 화면에서 「검수」를 쓰지 않는다** — 사람이 할 수 없는 일의 이름이었다.
# 주석·docstring은 대상이 아니다(판 이력과 근거는 남아야 한다).
_screen59 = []
for _ln in _REG59.splitlines():
    _t = _ln.strip()
    if "검수" not in _t or _t.startswith("#"):
        continue
    if "print(" in _t or "SystemExit(" in _t:
        _screen59.append(_t[:80])
show("①ⓓ 사람 화면 문면에 「검수」가 0건이다 (기계 관문 / 뷰 확인으로 갈렸다)",
     not _screen59, str(_screen59[:2]))

# ③ⓒ **전부 산문 포맷이면 LLM 호출 0** — 그 길로 안 들어가게 하는 것이 먼저다.
# **플래그 없이** 부른다 — 재는 것이 「기본값이 고정 어댑터인가」다(`_flow59` · 곁 루트 · B121 ②ⓓ).
_g59 = _f59.result()
_st59 = json.loads(_P.mirror(REVIEW / "pptx_b59" / "state.json", _h59).read_text(encoding="utf-8"))
show("③ⓒ 전부 산문 포맷이고 플래그가 없으면 고정 어댑터로 가고 LLM 호출 0",
     _g59.returncode == 0 and _st59.get("use_basic") is True
     and "호출 0회" in _g59.stdout, _g59.stdout[-80:].strip()[:70])
# ④ **어느 폴더·어느 판으로 돌았나**가 관문 산출 첫 줄에 있다.
_ok59, _out59 = Rgate.harness(ROOT / "tests/fixtures/adapters/cp.json",
                          ROOT / "tests/fixtures/schemas/cp.json", [RAW / "CP01.xlsx"])
show("④ 관문 산출 첫 줄이 ROOT를 밝힌다 (폴더를 나눠 쓸 때 어느 사본인가)",
     _out59.splitlines()[0].startswith("[관문] ROOT=")
     and str(ROOT) in _out59.splitlines()[0], _out59.splitlines()[0][:70])


# ── B60 ① 관문은 다시 돈다 — 저장된 판정을 믿지 않는다 ────────────────────
print("\n■ B60 ① — status·confirm은 지금 코드의 관문을 다시 돈다")

_REG60 = _reg_src()
# ①ⓑ **호출 계수** — status·confirm이 regate를 거쳐 machine_gate에 닿는다.
_calls60 = {}
for _rf60 in sorted((ROOT / "cli" / "register").glob("*.py")):
    for _n in _ast.walk(_ast.parse(_rf60.read_text(encoding="utf-8"))):
        if isinstance(_n, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
            _calls60[_n.name] = set(_call_names(_n))
show("①ⓑ status·confirm이 관문을 다시 돈다 (regate → machine_gate 호출 계수)",
     all("regate" in _calls60.get(f, set()) for f in ("cmd_status", "cmd_confirm"))
     and "machine_gate" in _calls60.get("regate", set()),
     str({f: "regate" in _calls60.get(f, set()) for f in ("cmd_status", "cmd_confirm")}))
# 재실행 갈래는 **재생성·문답을 타지 않는다** — 상태를 보러 온 사람이 LLM을 시작하게
# 두지 않는다. `fix=False`가 그 갈래이고 regate가 그것을 쓴다.
show("① 재실행은 판정만 낸다 — 재생성·문답 없음 (fix=False)",
     "fix=False" in _REG60.split("def regate")[1].split("\ndef ")[0])
# ①ⓓ 폴백 문면이 없다 — 판정 줄이 없으면 그 자리에서 돈다.
show("①ⓓ 「생성을 다시 돌려라」 문면 0건 (판정 줄이 없으면 돌린다)",
     "생성을 다시 돌려라" not in _REG60)

# ①ⓒ **저장값이 PASS인데 어댑터가 디스크에서 깨지면 confirm이 막는다.**
# 흐름(generate → 사본 변조 → confirm → 옛 판 → status)은 곁 루트에서 돌았다(`_flow60` · B121 ②ⓓ).
_r60 = _f60.result()
_c60, _s60 = _r60["confirm"], _r60["status"]
show("①ⓒ 저장값 PASS + 어댑터가 디스크에서 깨짐 → confirm이 FAIL로 막는다 (저장값을 안 믿는다)",
     _r60["saved_pass"] and _c60.returncode != 0 and not _r60["registered"]
     and _r60["gate"] == "FAIL"
     and "G15" in [c for c, _l, _d in Rgate.fail_lines(_c60.stdout)],
     f"저장 PASS={_r60['saved_pass']} · rc={_c60.returncode} · 지금={_r60['gate']}")
show("①ⓐ 태그 없는 옛 harness_out에도 status가 관문을 돌려 태그 붙은 블록을 낸다",
     _s60.returncode != 0 and "G15" in [c for c, _l, _d in Rgate.fail_lines(_s60.stdout)]
     and "[관문] ROOT=" in _r60["harness_out"])


done()
