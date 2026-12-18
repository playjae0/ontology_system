# -*- coding: utf-8 -*-
"""P3 ⑦ — columns 값 셋 · 어휘 정적 대조 · 형태 판정 문의 (B265 — 열 판정 대장 · 문답 · 시스템 필드 찍기 몫은 지웠다).

서로 기대지 않는 흐름(B62 ② 문답 로그 · B65 ⑤④ 형태 판정 문의)은 **setup 직후 루트의 사본**에서 돌고(`ONTO_MOCK_HOME` —
사본의 이름도 mock 자리 그대로라 같은 갈래를 탄다) 나머지는 이 스위트의 루트에서 돈다 — 루트가 달라 동시에 돈다(같은 루트에
두 실행을 겹치지 않는다 · B121 ②ⓓ). 관문(하네스) 일곱 벌은 상태 루트에 쓰지 않으므로(킷은 건넨 파일만 읽는다) 함께 돈다.
판정 줄은 원래 차례로 낸다.
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p3_common import *                       # noqa: F401,F403 — 바닥은 하나다
from p3_common import _P, _reg_src            # noqa: F401 — `*`는 밑줄 이름을 건너뛴다

from parser import form as _FORM
import os as _os
import tempfile as _tf

setup()

# ============================================================ 흐름 — 사본 루트에서 동시에 (B121 ②ⓓ)
_HOMES = Path(_tf.mkdtemp(prefix="p3ledger_"))


def _home(name):
    """setup 직후 클린 루트의 사본 — 폴더 이름이 지금 루트와 같다(mock 자리 판정 `paths.is_mock_home`이 같다)."""
    d = _HOMES / name / _P.home().name
    shutil.copytree(_P.home(), d)
    return d


def _at(home, *argv, fixtures=None, feed=None):
    """하위 실행 — 상태 루트 `home`(사본)에서 `run.py <argv>`. 명령 · 입력은 원래 그대로다(`feed` 없음 = 표준입력 닫음)."""
    env = {**_os.environ, _P.MOCK_HOME_ENV: str(home)}
    if fixtures:
        env["ONTO_FIXTURES"] = str(fixtures)
    if feed is None:
        return subprocess.run([sys.executable, str(ROOT / "run.py"), *argv], capture_output=True, text=True,
                              cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL)
    return subprocess.run([sys.executable, str(ROOT / "run.py"), *argv], capture_output=True, text=True,
                          cwd=str(ROOT), env=env, input=feed)


# ── B65 ⑤④ 재료 — 형태 판정이 안 서는 표본
_d66 = Path(_tf.mkdtemp(prefix="b65f_"))
_amb66 = _d66 / "amb.csv"
_rows66 = [["내용", "비고", "쪽"]]
for _i in range(1, 5):
    _rows66.append([f"{_i}. 장 제목 {_i}", "", ""])
    for _j in range(1, 4):
        _rows66.append([f"{_i}.{_j} 절 제목 {_j}", "", ""])
        for _k in range(3):
            _rows66.append([f"본문 문장 {_i}-{_j}-{_k} — 설명이 길게 이어지는 줄이다",
                            "", ""])
_amb66.write_text("\n".join(",".join(r) for r in _rows66) + "\n", encoding="utf-8")


def _flow_b65f(h):
    """형태 판정 문의 둘(비대화형 · prose 답) → 고정 어댑터 새 판 거부 · status — 사본 루트 `h`에서."""
    rv, out = _P.mirror(REVIEW, h) / "b65f", {}

    def gen(*args, feed=""):
        return _at(h, "register", "generate", "b65f", "process", str(_amb66), *args, "--allow-mock", feed=feed)

    out["noint"] = gen(feed="")
    shutil.rmtree(rv, ignore_errors=True)
    out["prose"] = gen(feed="prose\n")
    out["st_prose"] = json.loads((rv / "state.json").read_text(encoding="utf-8"))
    out["revise"] = gen("--revise")
    out["status"] = _at(h, "register", "status", "b65f", "--allow-mock")
    return out


# 사본을 전부 뜬 다음에 돈다 — 이 스위트의 루트는 아래부터 쓴다
_H = {"b65f": _home("b65f")}
_pool = ThreadPoolExecutor(max_workers=1)
_F = {"b65f": _pool.submit(_flow_b65f, _H["b65f"])}


# ── B64 ①②③ columns는 시스템이 해석한다 ─────────────────────────────────
print("\n■ B64 — columns 값 셋(열문자·라벨·합치기)을 시스템이 열문자로 확정한다")

from parser import preflight as _PF64                             # noqa: E402

# 같은 라벨이 두 열(D·G)에 있는 표본을 만든다 — 사내 실측의 모양이다.
_d64 = Path(_tf.mkdtemp(prefix="b64_"))
_csv64 = _d64 / "dup64.csv"
_csv64.write_text("대공정,세부공정,공정번호,Center,관리항목,규격,Center\n"
                  "조립,노칭,OP-10,노칭 프레스,노칭 정밀도,±0.05mm,\n"
                  "조립,노칭,OP-10,,버 높이,10um 이하,비전 측정기\n"
                  "조립,스태킹,OP-20,스태커,적층 정렬도,±0.1mm,\n", encoding="utf-8")
_raw64 = reader.read(str(_csv64))
_exp64 = {"header_row": 1,
          "columns": {"a": "대공정", "center": ["Center", "G"], "amb": "Center",
                      "empty": "ZZ", "nope": "없는이름"}}
_cols64, _bad64 = _PF64.resolve_columns(_raw64, _exp64)
_by64 = {b["field"]: b for b in _bad64}

# ③ **대응은 리스트다** — 같은 라벨의 둘째 열이 사라지지 않는다.
_lab64 = _PF64.label_columns(_raw64, _exp64)
show("③ 중복 헤더 라벨의 대응이 열 전부를 담는다 (둘째 열이 사라지지 않는다)",
     _lab64.get("Center") == ["D", "G"] and _lab64.get("대공정") == ["A"],
     str(_lab64.get("Center")))
# ①ⓑ **라벨 → 열문자 확정** · **합치기 리스트는 펼쳐진다**
show("①ⓑ 헤더 라벨이 열문자로 확정된다 (세는 일은 시스템 몫)",
     _cols64["a"] == "A" and "a" not in _by64)
show("①ⓑ 합치기 리스트의 라벨은 그 이름의 열 전부로 펼쳐진다 (중복 제거)",
     _cols64["center"] == ["D", "G"])
# ①ⓑ **원인 셋이 서로 다르다** — 「header_row 의심」 하나로 뭉치지 않는다(②ⓑ).
show("②ⓑ 세 원인이 서로 다른 코드로 갈린다 (중복·없음·빈 헤더)",
     _by64["amb"]["reason"] == "ambiguous" and _by64["nope"]["reason"] == "not_found"
     and _by64["empty"]["reason"] == "empty"
     and _by64["amb"]["candidates"] == ["D", "G"],
     " · ".join(f"{k}:{v['reason']}" for k, v in sorted(_by64.items())))
show("①ⓑ 중복 라벨의 상세에 후보 열문자 목록이 있다 (다음 값이 문면에 있다)",
     _by64["amb"].get("candidates") and _by64["nope"].get("headers"))
# **멱등** — 열문자로 확정된 뒤 다시 지나도 같다(관문 입구 → 하네스 두 번 지난다).
show("① 해석은 멱등이다 (열문자를 다시 해석해도 같다)",
     _PF64.resolve_columns(_raw64, {**_exp64, "columns": _cols64})[0] == _cols64)

# ── B65 ①② 하네스가 LLM 산출을 실행 전에 어휘로 거른다 ──────────────────
print("\n■ B65 — 어휘가 닫힌 자리는 실행 전에 정적으로 대조한다")

_d65 = Path(_tf.mkdtemp(prefix="b65_"))
_sc65 = _P.fixture_schemas("cp.json")


# ②ⓑ **어휘 셋** 재료 — 목록 밖 값은 FAIL이고 문면이 목록을 담는다.
_pf65 = json.loads((ROOT / "tests/fixtures/schemas/pfmea.json").read_text(encoding="utf-8"))
_pfa65 = ROOT / "tests/fixtures/old_adapters/pfmea.py"


def _vgate65(mut, name):
    sch = json.loads(json.dumps(_pf65))
    mut(sch)
    f = _d65 / f"s_{name}.json"
    f.write_text(json.dumps(sch, ensure_ascii=False), encoding="utf-8")
    _ok, _out = Rgate.harness(_pfa65, f, [RAW / "PFMEA01.xlsx"])
    return {c: (l, d) for c, l, d in Rgate.fail_lines(_out)}, _out


def _set_cat(s):
    s["fields"]["cause"]["category"] = "Cause"


def _set_rel(s):
    s["edges"][0]["relation"] = "cause_of"


def _set_tri(s):
    s["edges"][1]["to"] = "cause"


# 관문 네 벌 — 서로 기대지 않고 상태 루트에 쓰지 않는다(킷은 건넨 파일만 읽는다 · 파일 이름은 벌마다 따로) ⇒ 함께 돈다(B121 ②ⓓ)
with ThreadPoolExecutor(max_workers=4) as _p65:
    _J65 = {"cat": _p65.submit(_vgate65, _set_cat, "cat"), "rel": _p65.submit(_vgate65, _set_rel, "rel"),
            "tri": _p65.submit(_vgate65, _set_tri, "tri"),
            "pass": _p65.submit(Rgate.harness, _pfa65, ROOT / "tests/fixtures/schemas/pfmea.json",
                                [RAW / "PFMEA01.xlsx"])}

_c65, _co65 = _J65["cat"].result()
_r65, _ro65 = _J65["rel"].result()
_t65, _to65 = _J65["tri"].result()
show("②ⓑ 층 목록 밖 category가 FAIL이고 있는 것이 문면에 있다 (G4C)",
     "G4C" in _c65 and "Cause" in _c65["G4C"][1] and "Failure" in _c65["G4C"][1],
     _c65.get("G4C", ("", ""))[1][:70])
show("②ⓑ 층 목록 밖 relation이 FAIL이고 있는 것이 문면에 있다 (G4D)",
     "G4D" in _r65 and "cause_of" in _r65["G4D"][1] and "affects" in _r65["G4D"][1],
     _r65.get("G4D", ("", ""))[1][:70])
show("②ⓑ 패턴표 밖 삼항이 FAIL이고 허용 삼항이 문면에 있다 (G4E)",
     "G4E" in _t65 and "affects" in _t65["G4E"][1]
     and "FailureEffect" in _t65["G4E"][1],
     _t65.get("G4E", ("", ""))[1][:70])
# **걸침 필드는 대상 층의 목록으로 · `@좌표필드`는 블록의 target_category로 판정**
# (같은 관문을 한 번 더 돌려 버리던 줄을 뺐다 — 결과를 읽는 곳 0 · B121 ②ⓓ)
_pass65, _pout65 = _J65["pass"].result()
_codes65 = [c for c, _l, _d in Rgate.fail_lines(_pout65)]
show("②ⓑ 걸침 필드(target_layer)·@좌표필드가 있는 스키마가 초록이다 "
     "(다른 층 카테고리를 오판하지 않는다)",
     not [c for c in _codes65 if c in ("G4C", "G4D", "G4E")], str(_codes65))
shutil.rmtree(_d65, ignore_errors=True)

# ── B65 ④⑤ 형태 판정은 사람에게 · 고정 어댑터는 재생성 대상이 아니다 ────────
print("\n■ B65 ⑤ — 형태 판정이 안 서면 사람에게 묻는다 (C37 「그 외는 사람」)")

_j66 = _FORM.judge(reader.read(str(_amb66)))
show("⑤ 표본이 자동 판정되지 않는다 (시험의 전제 — 찬성≥2·반대0 미충족)",
     _j66["verdict"] is None and not _j66["auto"], _j66["why"][:50])

_G66 = _F["b65f"].result()                        # 형태 판정 문의 둘 · 새 판 거부 · status — 사본 루트
_pool.shutdown()
_r66, _st66 = _G66["prose"], _G66["st_prose"]
show("⑤ⓑ 판정이 안 서면 화면이 신호·투표를 보이고 묻는다",
     "형태 판정" in _r66.stdout and "자동 판정 불가" in _r66.stdout
     and "[table/prose]" in _r66.stdout)
show("⑤ⓑ prose 답이면 고정 어댑터로 가고 판정과 누가 정했나가 상태에 남는다 (form.verdict · form.by)",
     _st66.get("use_basic") is True and (_st66.get("form") or {}).get("verdict") == "prose"
     and (_st66.get("form") or {}).get("by") == "human", str(_st66.get("form", {}).get("by")))
# ⓑ **비대화형은 상태 거부**(B61 계약) — 조용히 표 등록으로 가지 않는다 · 지운 플래그를 다음 줄로 주지 않는다(B265).
_r66n = _G66["noint"]
show("⑤ⓑ 비대화형은 상태 거부이고 다음 줄은 지운 플래그 없는 같은 명령이다",
     _r66n.returncode != 0 and "generate b65f" in _r66n.stdout + _r66n.stderr
     and "-basic" not in _r66n.stdout + _r66n.stderr, f"rc={_r66n.returncode}")

print("\n■ B65 ④ — 고정 어댑터 doc_type은 재생성 대상이 아니다")
_rr66 = _G66["revise"]
_both66 = _rr66.stdout + _rr66.stderr
show("④ⓑ --revise는 거부이고 다음 줄 셋을 준다 (지운 플래그 없이)",
     "재생성 대상이 아니다" in _both66
     and all(k in _both66 for k in ("의 상수", "schemas/b65f.json", "--as <새이름>")) and "-basic" not in _both66)
_sv66 = _G66["status"]
show("④ⓑ status는 그대로 돈다 (막는 것은 재생성뿐)",
     "재생성 대상이 아니다" not in _sv66.stdout + _sv66.stderr
     and _sv66.returncode == 0, f"rc={_sv66.returncode}")
shutil.rmtree(_d66, ignore_errors=True)
shutil.rmtree(_HOMES, ignore_errors=True)         # 사본 루트

done()
