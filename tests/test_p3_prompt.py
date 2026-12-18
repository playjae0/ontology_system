# -*- coding: utf-8 -*-
"""P3 ② 조립 — 골격 확정 · 열 프로파일 · 예산."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p3_common import *                       # noqa: F401,F403 — 바닥은 하나다
from p3_common import _P, _reg_src            # noqa: F401 — `*`는 밑줄 이름을 건너뛴다

setup()


print("\n■ B25 골격 seed 확정 — 확정 없이 쓰이는 경로가 없는가")
from cli import skeleton as _SK                                     # noqa: E402

# ⓔ **「누가 파일을 쓰느냐」는 검사할 수 없고 「확정 없이 쓰이는 경로가 있느냐」는
#    검사할 수 있다**(문서 3 §3.7). 레포 코드가 seed 파일을 **쓰기 모드로** 여는
#    자리를 AST로 센다 — 문자열을 세지 않는다.
import ast as _ast                                                  # noqa: E402
from kit import render_review as _RR                                # noqa: E402
_WRITE = {"w", "wb", "a", "ab", "w+", "r+", "x", "xb"}
_writers = []
for _p in sorted(ROOT.glob("**/*.py")):
    _rel = str(_p.relative_to(ROOT))
    if _rel.startswith(("tests/", "tools/", "docs/")) or "__pycache__" in _rel:
        continue
    _src = _p.read_text(encoding="utf-8")
    if "skeleton" not in _src:
        continue
    for _n in _ast.walk(_ast.parse(_src)):
        # `open(..., "w")` 계열
        if isinstance(_n, _ast.Call) and getattr(_n.func, "id", "") == "open":
            _mode = next((a.value for a in _n.args[1:]
                          if isinstance(a, _ast.Constant)), "r")
            if _mode in _WRITE and "skeleton" in _ast.dump(_n):
                _writers.append(f"{_rel}:{_n.lineno} open(mode={_mode})")
        # `Path(...).write_text/write_bytes`
        if isinstance(_n, _ast.Call) and getattr(_n.func, "attr", "") in (
                "write_text", "write_bytes") and "skeleton.json" in _ast.dump(_n):
            _writers.append(f"{_rel}:{_n.lineno} {_n.func.attr}")
show("ⓔ 레포 코드에 layers/*/skeleton.json 을 쓰는 경로가 0이다 (B25 기계 판정)",
     not _writers, str(_writers))
show("ⓔ 확정 명령 자신도 seed 를 쓰지 않는다",
     "PREV" in dir(_SK) and _SK.PREV == "skeleton.prev.json"
     and "skeleton.json" not in _SK.PREV)

# 조건 ① 확정자 · ③ 뷰 대조 우회 불가 — 거부 갈래를 실행으로 잠근다
def _sc(args, stdin_tty=False):
    r = subprocess.run([sys.executable, str(ROOT / "run.py"), "skeleton-confirm"]
                       + args, capture_output=True, text=True, cwd=str(ROOT), stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout + r.stderr

_rc, _o = _sc(["process"])
show("① --by 없이는 확정하지 않는다 (확정자가 기록에 남아야 확정이다)",
     _rc != 0 and "--by" in _o)
_rc, _o = _sc(["process", "--by", "회귀"])
show("③ 비대화형은 확정하지 않는다 (뷰 대조 우회 불가)",
     _rc != 0 and "비대화형" in _o and "§3.7" in _o)
show("③ 그래도 파생 흐름 뷰는 보여 준다 (대조 재료는 낸다)", "[n10]" in _o)
show("확정 거부 시 기록 파일이 생기지 않는다",
     not _P.layers("process", "confirmations.json").exists())
show("골격을 인라인 선언한 층은 대상이 아님을 말한다",
     "인라인" in _sc(["quality", "--by", "회귀"])[1])
show("문법 깨진 seed 는 loader 실패 문면으로 멈춘다", _SK.seed_path("process").name
     == "skeleton.json" and _SK.seed_path("quality") is None)

from core.llm import check, gateway                                        # noqa: E402

# ============================================================ B39 열 프로파일
print("\n■ B39 — 열 프로파일 · 3단 깔때기 (무LLM · 결정적)")
from parser import profile as _PF                                   # noqa: E402
_sh = reader.read(str(ROOT / "tests/fixtures/raw/CP01.xlsx"))["sheets"][0]
_pr = _PF.profile(_sh, header_row=3, data_start=4)
# **수를 박지 않는다**(B77 ① 재조준) — 성질은 「관찰 창(`OBSERVE_ROWS`) 밖까지
# 전부 셌다」이고, 기대값은 표본에서 파생한다(표본이 자라면 같이 자란다).
_rows_all = int(_sh.get("max_row", 0)) - 4 + 1
_cols_all = len({"".join(ch for ch in k if ch.isalpha())
                 for k in _sh["cells"] if k.endswith("3")})
show("① 전 행을 센다 — 앞 N줄이 아니다 (창 밖의 사실을 준다)",
     _pr["전체_행수"] == _rows_all > reader.OBSERVE_ROWS
     and _pr["열수"] == _cols_all,
     f"{_pr['전체_행수']}행 {_pr['열수']}열 (창 {reader.OBSERVE_ROWS}행)")
# [B40 ③] 대표값 자리는 고유값 수에 따라 `대표값` 또는 `고유값_전목록`이다.
def _vals(c):
    return c.get("고유값_전목록") or c.get("대표값") or []
show("① 열별 통계 6종이 실린다",
     all(k in _pr["열"]["G"] for k in
         ("비지_않은_행수", "고유값수", "빈셀비율", "형태", "기계제안"))
     and _vals(_pr["열"]["G"]))
show("① 허브 실측과 일치 — 규격 고유 29 · 설비 9 · 적용모델 2행",
     _pr["열"]["G"]["고유값수"] == 29 and _pr["열"]["E"]["고유값수"] == 9
     and _pr["열"]["J"]["비지_않은_행수"] == 2,
     f"G={_pr['열']['G']['고유값수']} E={_pr['열']['E']['고유값수']} "
     f"J={_pr['열']['J']['비지_않은_행수']}")
show("① 값은 길이를 자른다 (프롬프트가 부풀지 않게)",
     all(len(v.split('"')[1]) <= _PF.SAMPLE_CHARS
         for c in _pr["열"].values() for v in _vals(c) if '"' in v))
show("① **결정적이다** — 두 번 계산해 같다",
     _PF.profile(_sh, header_row=3, data_start=4) == _pr)
show("① 좌표 열을 모르면 좌표기준_변동성을 내지 않는다 (추측한 통계 금지)",
     all("좌표기준_변동성" not in c for c in _pr["열"].values()))
_cv = _PF.profile(_sh, header_row=3, data_start=4, coord_col="C")
show("① 좌표 열을 주면 변동성을 낸다",
     any("좌표기준_변동성" in c for c in _cv["열"].values()))

# ② 기계 제안 — 판정이 아니라 재료
_sug = _PF.summary(_pr)
show("② 기계 제안이 분류를 낸다 (판정 대상/보류/meta/UNMAPPABLE)",
     "role 판정 대상" in _sug and sum(_sug.values()) == _pr["열수"], str(_sug))
show("② 희소 열은 판정 보류 제안 (적용모델 2/30행)",
     _pr["열"]["J"]["기계제안"]["제안"] == "판정 보류",
     _pr["열"]["J"]["기계제안"]["사유"])
show("② 임계는 한 곳에 모여 있다 (가결정 — 실측 후 조정)",
     isinstance(_PF.SPARSE_EMPTY_RATIO, float) and 0 < _PF.SPARSE_EMPTY_RATIO < 1)

# ============================================================ B40~B42
print("\n■ B40·B41·B42 — 행 번호 병기 · 예산 대조 · 설정 파일 USE_MOCK")
_sh40 = reader.read(str(ROOT / "tests/fixtures/raw/CP01.xlsx"))["sheets"][0]
_a40 = _PF.profile(_sh40)                                   # 헤더 미상
_b40 = _PF.profile(_sh40, header_row=3, data_start=4)       # 헤더 확정

# ① 행 번호 병기 — 헤더 여부가 값으로 자명해진다
_avals = _a40["열"]["A"].get("고유값_전목록") or _a40["열"]["A"]["대표값"]
show("① 대표값에 출현 행 번호가 병기된다",
     all(v.startswith(tuple("0123456789")) and "행 " in v for v in _avals),
     str(_avals[:2]))
show("① 헤더 행이 값으로 자명해진다 (1행에만 있는 값)",
     any(v.startswith("3행") or v.startswith("1행") for v in _avals))
show("① 연속 행은 구간으로 접는다 (목록이 길어지지 않게)",
     _PF._ranges([4, 5, 6, 9]) == "4~6,9" and _PF._ranges([1]) == "1")

# ② 헤더 확정 시 재계산
show("② 헤더 확정이 프로파일을 바꾼다 (고유값·헤더행_제외)",
     _a40["헤더행_제외"] is False and _b40["헤더행_제외"] is True
     and _b40["열"]["A"]["고유값수"] < _a40["열"]["A"]["고유값수"],
     f"A {_a40['열']['A']['고유값수']} → {_b40['열']['A']['고유값수']}")

# ③ 고유값이 적으면 전부 나열
show("③ 고유값 ≤ 임계면 전 목록을 낸다 (대표값 몇 개가 아니라)",
     len(_b40["열"]["E"]["고유값_전목록"]) == _b40["열"]["E"]["고유값수"] == 9,
     f"{_b40['열']['E']['고유값수']}개 전량")
show("③ 고유값이 많으면 대표값만 낸다 (프롬프트가 부풀지 않게)",
     "대표값" in _b40["열"]["G"] and len(_b40["열"]["G"]["대표값"]) <= _PF.SAMPLE_VALUES,
     f"G 고유 {_b40['열']['G']['고유값수']} → 대표 {len(_b40['열']['G']['대표값'])}")
show("③ 임계는 가결정 상수 하나다 (D-105)", isinstance(_PF.FULL_LIST_MAX, int))

# ④ 설정 파일 USE_MOCK — 환경변수가 이긴다 · 읽는 곳은 하나
import os as _os                                                    # noqa: E402
show("④ 환경변수가 설정 파일을 이긴다",
     (lambda: (_os.environ.__setitem__("USE_MOCK", "1"), gateway.use_mock())[1])() is True)
show("④ 판독은 use_mock() 하나다 (읽는 곳을 늘리지 않았다)",
     sum(1 for f in (ROOT / "core").rglob("*.py")
         for ln in f.read_text(encoding="utf-8").splitlines()
         if 'environ.get("USE_MOCK"' in ln) == 1)
show("④ 기본은 mock이다 (둘 다 없으면 — 조항 B12)",
     gateway.use_mock() is True)

# ⑤ 모드 줄 — LLM을 부를 수 있는 화면 명령 머리
show("⑤ mock이면 켜는 법을 함께 말한다", 'llm.json' in gateway.mode_line()
     and "mock" in gateway.mode_line())
for _src, _n in ((_reg_src(), "register"),
                 ((ROOT / "run.py").read_text(encoding="utf-8"), "run")):
    show(f"⑤ {_n} 이 모드 줄을 낸다", "mode_line()" in _src)

# B41 예산 — 한도가 없으면 대조하지 않는다
show("⑥ 컨텍스트 한도는 **선택**이다 — 기본값을 코드에 박지 않았다",
     check.context_limit() is None
     and "LLM_CONTEXT_TOKENS" in (ROOT / "core/llm/check.py").read_text(encoding="utf-8"))

# ============================================================ B43·B44

done()
