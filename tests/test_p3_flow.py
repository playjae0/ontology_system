# -*- coding: utf-8 -*-
"""P3 ⑧ 흐름 — 지문·미선택 갈래 · CSV 등가 · 분할 줄 · 좌표 예고 · G39 · 등록 예외 문면 (B265 — 열 판정 대장 · 이어하기 · G4G 몫은 지웠다)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p3_common import *                       # noqa: F401,F403 — 바닥은 하나다
from p3_common import _P, _reg_src            # noqa: F401 — `*`는 밑줄 이름을 건너뛴다

import atexit as _ax
from concurrent.futures import ThreadPoolExecutor as _Pool
import contextlib as _ctx
from cli import ingest as _i66
import io as _io
import os as _os
from cli import scan as _s66
import tempfile as _tf

setup()


# ── 곁 루트 — 서로 기대지 않는 흐름은 다른 상태 루트에서 미리 띄운다 (B121 ②ⓓ) ──────
#
# CSV 등가 스냅샷 셋(B66 ⑤) · 분할 줄 등록(B68 ②) · 인입 화면 셋(B69 ②)은 이 스위트의
# 다른 구획이 남긴 상태를 읽지 않는다. 그래서 **루트마다 흐름 하나**로 동시에 돌리고 판정은
# 제 구획에서 한다 — 같은 루트에 하위 실행 둘이 도는 일은 없다. 루트는 setup() 직후 바닥의
# 사본이고 이름이 `state_mock`이라 mock 루트와 같게 돈다(`core/paths.py` `ONTO_MOCK_HOME` 머리말 —
# 이름이 다르면 init이 층 자산을 seed로 덮지 않는다).
_TMP = Path(_tf.mkdtemp(prefix="p3flow_"))
_ax.register(shutil.rmtree, _TMP, True)
reset("b68")                                   # 사본이 옛 판을 물려받지 않게 — 바닥에서 먼저 치운다


def _side(name):
    home = _TMP / name / "state_mock"
    shutil.copytree(_P.home(), home)           # 사본은 띄우기 전에 뜬다 — 바닥이 움직이기 전이다
    return home, {**_os.environ, "ONTO_MOCK_HOME": str(home)}


def _sub(cmd, env):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT), env=env,
                          stdin=subprocess.DEVNULL)


def _snap66(doc, *a, env):
    """B66 ⑤ 스냅샷 하나 — `tests/csv_equiv.py`가 제 루트를 클린에서 세우고 인입한다."""
    r = _sub([sys.executable, str(ROOT / "tests" / "csv_equiv.py"), str(doc), *a], env)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (r.stderr or r.stdout)[-300:]}


def _flow68(env):
    """B68 ② — 고정 어댑터 등록 → status (한 루트에서 차례로)."""
    return (_sub([sys.executable, str(ROOT / "run.py"), "register", "generate", "b68", "quality",
                  str(RAW / "TOC01.xlsx"), str(RAW / "TOC02.xlsx"), "--allow-mock"], env),
            _sub([sys.executable, str(ROOT / "run.py"), "register", "status", "b68",
                  "--allow-mock"], env))


def _flow69(env):
    """B69 ② — 인입 갈래 셋: ingest-file · parse run · ingest-dir (한 루트에서 차례로)."""
    return [_sub([sys.executable, str(ROOT / "run.py"), *a, "--allow-mock"], env) for a in (
        ("ingest-file", str(RAW / "CP01.xlsx"), "--doc-type", "cp"),
        ("parse", "run", str(ROOT / "tests/fixtures/old_adapters/cp.py"), str(RAW / "CP01.xlsx")),
        ("ingest-dir", str(RAW), "--doc-type", "cp"))]


# 먼저 쓰는 것부터 띄운다 — 판정 순서는 아래 구획 그대로다.
_POOL = _Pool(max_workers=3)
_fx66 = _POOL.submit(_snap66, RAW / "CP01.xlsx", env=_side("x66")[1])
_fc66 = _POOL.submit(_snap66, RAW / "CP01.csv", env=_side("c66")[1])
_fm66 = _POOL.submit(_snap66, RAW / "CP01.csv", "--mut", env=_side("m66")[1])
_h69, _e69 = _side("b69")
_f69 = _POOL.submit(_flow69, _e69)
_h68, _e68 = _side("b68")
_f68 = _POOL.submit(_flow68, _e68)


print("\n■ B66 ① — 지문 대상은 `sheets` 구조다 (포맷 이름이 아니다)")

_cpa66 = [str(ROOT / "tests" / "fixtures" / "old_adapters" / "cp.py")]
_sx66 = _s66.scan(RAW / "CP01.xlsx", _cpa66)
_sc66 = _s66.scan(RAW / "CP01.csv", _cpa66)
show("①ⓑ 같은 표의 두 포맷이 **같은 어댑터에서 같은 후보 판정**을 받는다",
     _sx66["candidates"] == _sc66["candidates"] == ["cp"]
     and [{k: v for k, v in d.items() if k not in ("sheet", "hits")} for d in _sx66["details"]]
     == [{k: v for k, v in d.items() if k not in ("sheet", "hits")} for d in _sc66["details"]],      # 시트 이름은 포맷마다 다르다(CSV = 파일 이름)
     f"xlsx {_sx66['candidates']} · csv {_sc66['candidates']}")
_sel66 = _i66.select(RAW / "CP01.csv", adapter_paths=_cpa66)
show("①ⓒ doc-type 없이 넣은 CSV를 **스캔이** 고른다 (by == scan)",
     _sel66["status"] == "chosen" and _sel66["doc_type"] == "cp"
     and (_sel66["basis"] or {}).get("by") == "scan",
     f"{_sel66['status']} · {(_sel66.get('basis') or {}).get('by')}")

# ⓓ **포맷 이름으로 갈라지는 자리가 0이다** — 문서 6 §6.4 「포맷을 보지 않는다」.
# 주석·문자열이 아니라 **동작 줄**을 센다(CLAUDE.md 3). 읽는 쪽이 대상이다:
# reader가 `format`을 **쓰는** 것은 어댑터에게 사실을 알리는 일이라 남는다.
_fmt66 = []
for _d66 in ("cli", "core", "parser", "kit"):
    for _f66 in sorted((ROOT / _d66).rglob("*.py")):
        for _n66, _ln66 in enumerate(_f66.read_text(encoding="utf-8").splitlines(), 1):
            _code66 = _ln66.split("#")[0]
            if 'get("format")' in _code66 or '["format"]' in _code66:
                _fmt66.append(f"{_f66.relative_to(ROOT)}:{_n66}")
show("①ⓓ cli·core·parser·kit에 봉투 format을 읽는 동작 줄 0",
     not _fmt66, str(_fmt66[:4]))

print("\n■ B66 ② — 미선택 네 갈래 (「없다」는 어댑터가 0건일 때만)")
#
# 구판은 한 문면(「지문 일치 0건 — 대조할 정형 어댑터가 없다」)이 서로 다른 넷을
# 덮었다. 사내에서 CSV가 대조조차 안 된 것(①)이 그 문면으로 나왔고 사람은
# **어댑터가 없다고 읽었다.** 갈래마다 다음 수가 다르다 — 그래서 문면이 갈린다.
_d66e = _P.review() / "_b66_empty"          # 소재지는 있는데 어댑터가 0개
_d66p = _P.review() / "_b66_prose"          # 산문 어댑터만 있다 (자격 없음)
shutil.rmtree(_d66e, ignore_errors=True)
shutil.rmtree(_d66p, ignore_errors=True)
_d66e.mkdir(parents=True)
_d66p.mkdir(parents=True)
(_d66p / "b66prose.py").write_text(
    'ADAPTER = {"doc_type": "b66prose", "payload_kind": "prose", "expects": {}}\n',
    encoding="utf-8")
_cases66 = {
    "포맷":   _i66.select(RAW / "PPT_basic.pptx", adapter_paths=_cpa66),
    "소재지": _i66.select(RAW / "CP01.csv", adapter_paths=[str(_d66e)]),
    "자격":   _i66.select(RAW / "CP01.csv", adapter_paths=[str(_d66p)]),
    "일치":   _i66.select(RAW / "PFMEA01.xlsx", adapter_paths=_cpa66),
}
_why66 = {k: v["reason"] for k, v in _cases66.items()}
show("② 네 경우가 전부 미선택이고 **문면이 서로 다르다**",
     all(v["status"] == "none" for v in _cases66.values())
     and len(set(_why66.values())) == 4,
     " | ".join(f"{k}:{(v or '')[:22]}" for k, v in _why66.items()))
show("② 「소재지가 비었다」는 어댑터가 0건일 때만 난다",
     "소재지가 비었다" in _why66["소재지"]
     and not any("소재지가 비었다" in _why66[k] for k in ("포맷", "자격", "일치")))
show("② 어댑터가 하나라도 있으면 **그 이름이 문면에 있다** (무엇과 대조했나)",
     "b66prose" in _why66["자격"] and "cp" in _why66["일치"])
show("② 지문 대상이 아닌 포맷은 **무엇이라서** 아닌지를 말한다",
     "pptx" in _why66["포맷"] and "--doc-type" in _why66["포맷"])
# 네 문면 모두 B61 계약 — 원인 + 그대로 칠 수 있는 다음 줄.
show("② 네 문면 모두 다음 줄을 준다 (B61 계약)",
     all(("--doc-type" in v) or ("python " in v) for v in _why66.values()))
shutil.rmtree(_d66e, ignore_errors=True)
shutil.rmtree(_d66p, ignore_errors=True)


# ── B66 ⑤ — 같은 표는 포맷이 달라도 같은 지식이 된다 ─────────────────────
#
# 파서 뒤는 포맷을 모르니 다를 수 없다 — 그것은 **논리**이고 이 프로젝트는 실행으로
# 판정한다(CLAUDE.md 3). CSV 출처로 그래프를 세우고 질의에 답해 본 적이 한 번도
# 없었다. 표본 쌍은 `CP01.xlsx`와 그 시트를 그대로 옮긴 `CP01.csv`다.
#
# **스냅샷은 별도 프로세스가 뜬다**(`tests/csv_equiv.py`) — 한 프로세스에서 두 번
# 인입하면 앞 판의 그래프·사전이 살아 있어 둘째 판이 첫 판을 본다. 셋은 **루트도 따로**라
# 동시에 돈다(머리 「곁 루트」 · B121 ②ⓓ).
print("\n■ B66 ⑤ — CSV 전 구간 등가 (인입 → 그래프 → 질의)")

_x66 = _fx66.result()
_c66 = _fc66.result()
show("⑤ 두 포맷 모두 인입 성공 (등가 판정의 전제)",
     _x66.get("ingest") == _c66.get("ingest") == "성공",
     f"xlsx {_x66.get('ingest')} · csv {_c66.get('ingest')} — {_c66.get('reason')}")
show("⑤ⓐ 계약 JSON이 같다 — 포맷·시트 이름·doc_id를 뺀 전부 (records 포함)",
     _x66.get("envelope") and _x66["envelope"] == _c66.get("envelope"),
     f"records {len((_x66.get('envelope') or {}).get('records') or [])}")
# **노드 0끼리 같은 것은 판정이 아니다** — 전제를 어서션 안에 둔다.
_nodes66 = ((_x66.get("graph") or {}).get("process") or {}).get("nodes", 0)
show("⑤ⓑ 그래프의 노드 수·엣지 수·카테고리별 수가 같다 (전제: 노드 > 0)",
     _nodes66 > 0 and _x66.get("graph") == _c66.get("graph"),
     f"노드 {_nodes66} · 엣지 {((_x66.get('graph') or {}).get('process') or {}).get('edges')}"
     f" · {((_x66.get('graph') or {}).get('process') or {}).get('categories')}")
# 근거 id는 문자열이 아니라 **가리키는 자리**로 본다(D-146) — `chunk_id`는 시트
# 이름을 포함한 로케이터의 해시이고 노드 id는 ULID라 같은 문서를 두 번 돌려도 다르다.
_cp66 = [q for q in (_x66.get("queries") or []) if q["evidence"]]
show("⑤ⓒ cp 출처를 지나는 스모크 질의의 답·근거가 같다 (전제: 그런 질의 > 0)",
     len(_cp66) > 0 and _x66.get("queries") == _c66.get("queries"),
     f"근거 있는 질의 {len(_cp66)}/{len(_x66.get('queries') or [])}")
# **변이** — 어서션이 정말 두 판을 비교한다는 증거. `reader.read_csv`가 헤더 한
# 셀을 바꾸면 ⓐ가 붉어야 한다. 초록으로 남으면 그 어서션은 아무것도 잠그지 않는다.
_m66 = _fm66.result()
show("⑤ 변이 — read_csv가 헤더 한 셀을 바꾸면 ⓐ가 붉어진다",
     _m66.get("envelope") != _x66.get("envelope"),
     f"{_m66.get('ingest')} — {(_m66.get('reason') or _m66.get('error') or '')[:70]}")


# ── B68 ② — 화면이 분할을 말한다 (generate · status · 뷰) ────────────────
#
# 재료는 관문이 이미 냈다(`pipeline.parse` → `report["split"]`). 등록 화면은 그것을
# **읽어서 찍을 뿐**이다 — 같은 계산을 다시 하면 두 벌이 되고 한쪽만 고쳐진다.
print("\n■ B68 ② — 분할 줄: 기준 · 레벨 · 크기 분포")

from parser.adapters import basic_prose_xlsx as _bx                 # noqa: E402

# generate → status는 곁 루트에서 돌았다(머리 「곁 루트」 · B121 ②ⓓ) — 산출은 그 루트에서 읽는다.
_g68, _st68 = _f68.result()
_at68 = lambda *p: _P.mirror(REVIEW.joinpath(*p), _h68)                # noqa: E731
_sl68 = [l for l in _g68.stdout.splitlines() if l.strip().startswith("분할 —")]
# prose 프레임 수 = 표본마다 헤딩이 선 시트 수 — 어댑터의 계산을 그대로 센다.
_frames68 = sum(len(_bx.level_report(reader.read(str(RAW / f))))
                for f in ("TOC01.xlsx", "TOC02.xlsx"))
show("② generate 화면의 분할 줄 수 == prose 프레임 수",
     _sl68 and len(_sl68) == _frames68, f"줄 {len(_sl68)} · 프레임 {_frames68}")
_sp68 = json.loads(_at68("b68", "view.json").read_text(encoding="utf-8")
                   )["sections"]["parse_result"]["summary"]["split"]
show("② 줄의 청크 수 == split_stats의 청크수 (화면이 제 계산을 하지 않는다)",
     _sp68 and all(any(f"청크 {x['청크수']} ·" in l for l in _sl68) for x in _sp68),
     str([x.get("청크수") for x in _sp68]))
show("② 줄이 기준과 레벨을 함께 말한다 (레벨만으로는 무엇을 보고 골랐는지 모른다)",
     all("기준 " in l and "레벨 " in l for l in _sl68), _sl68[:1])
# **status도 같은 줄을 낸다** — 관문을 다시 도니 같은 재료가 있다.
show("② status도 같은 분할 줄을 낸다 (화면 한 벌)",
     [l for l in _st68.stdout.splitlines() if l.strip().startswith("분할 —")] == _sl68)
# 뷰: 레벨 선택 표에 기준 열 하나. **계약이 먼저다**(D-115) — 스키마가 키를 선언한다.
_html68 = _at68("b68", "view.html").read_text(encoding="utf-8")
show("② 뷰의 레벨 선택 표에 분할 기준 열이 있고 값이 실린다",
     "<th>분할 기준</th>" in _html68
     and all(x.get("분할_기준") in _html68
             for x in (_sp68[0].get("레벨_선택") or [])), str(_sp68[0].get("레벨_선택"))[:80])
show("② 계약이 먼저다 — 뷰 데이터 스키마가 분할_기준을 선언한다",
     "분할_기준" in (ROOT / "kit/검수뷰_데이터스키마.json").read_text(encoding="utf-8"))
# **위임 래퍼가 제 계산을 이어받는다** — 안 그러면 화면의 레벨·기준이 실제로 자른
# 것과 갈린다(파이프라인의 「어댑터가 제 계산을 내놓으면 그것이 정본이다」).
show("② 고정 어댑터 래퍼가 level_report까지 위임한다",
     "level_report = basic_prose_xlsx.level_report"
     in _at68("b68", "adapter.py").read_text(encoding="utf-8"))

# ── B69 ②③ — 인입 화면: 예고 · 진행 · 끝 · 상한 ─────────────────────────
#
# 등록 리허설에는 관문이 있었고(B22 — 앞 200행 · 기본 끔 · 동의) **운영 인입은
# 뚫려 있었다.** 배치에는 동의 프롬프트가 아니라 예고와 상한이 맞다.
print("\n■ B69 ②③ — 좌표 태깅 예고·진행·상한 (ingest-file · ingest-dir · parse run)")

from cli import parse as _PS                                       # noqa: E402

# 세 명령은 곁 루트에서 차례로 돌았다(머리 「곁 루트」 · B121 ②ⓓ) — 계약 JSON도 그 루트의 것이다.
_ing69, _pr69, _dir69 = _f69.result()
_rec69 = json.loads(_P.mirror(_P.parsed("CP01.json"), _h69).read_text(encoding="utf-8"))["records"]


def _coord69(out):
    return [l.strip() for l in out.splitlines() if "좌표 태깅 —" in l]


show("② 세 명령 모두 좌표 태깅을 예고한다 (구판은 인입 갈래에 줄이 0이었다)",
     all(_coord69(r.stdout) for r in (_ing69, _pr69, _dir69)),
     str(_coord69(_ing69.stdout)[:1]))
show("② mock이면 예고가 LLM 0회를 말한다 (부르지 않는다는 사실이 화면에 있다)",
     all("LLM 0회" in l for r in (_ing69, _pr69) for l in _coord69(r.stdout)))
show("② 예고의 숫자가 계약 JSON의 조각 수와 맞는다 (화면이 제 계산을 하지 않는다)",
     f"조각 {len(_rec69):,}" in _coord69(_ing69.stdout)[0], _coord69(_ing69.stdout)[0])
# ③ 상한 손잡이 — 값의 정본은 `cli/parse.py` 상수 하나다.
show("③ --coord-llm off|<종수>가 상한을 정한다 · 기본은 상수 하나",
     _PS.coord_cap_of(["x", "--coord-llm", "off"]) == (["x"], 0)
     and _PS.coord_cap_of(["x", "--coord-llm", "200"]) == (["x"], 200)
     and _PS.coord_cap_now(_PS.coord_cap_of(["x"])[1]) == _PS.COORD_CAP,   # 고침(B185 ① — 기본은 손잡이 coord_tag_cap · 기본값 = 상수)
     f"기본 {_PS.COORD_CAP}")
# 값이 종수도 off도 아니면 **사용법 거부**다 — 조용히 기본으로 떨어지면 사람은
# 상한을 준 줄 안다.
try:
    _PS.coord_cap_of(["x", "--coord-llm", "많이"])
    _bad69 = False
except SystemExit as e:
    _bad69 = "--coord-llm" in str(e)
show("③ 종수도 off도 아닌 값은 예를 보이고 멈춘다 (기본으로 조용히 떨어지지 않는다)",
     _bad69)
# ③ 상한 초과 화면 — **막지 않고 말한다**(B61 계약: 원인 + 칠 수 있는 다음 줄).
_buf69 = _io.StringIO()
_n69, _p69 = _PS.coord_screen()
with _ctx.redirect_stdout(_buf69):
    _n69({"단계": "예고", "조각": 412, "정확_일치": 152, "표기_종수": 137,
          "미스_행": 260, "묻는_종수": 100, "상한": 100, "LLM": True})
    _p69(10, 100, 5)        # 보폭 갱신 — 매 표기 찍으면 그것이 잡음이다
    _n69({"단계": "끝", "호출": 100, "채택": 21, "목록밖": 116})
_scr69 = _buf69.getvalue()
show("③ 상한 초과 화면이 원인과 **그대로 칠 수 있는 다음 줄**을 준다",
     "상한 초과" in _scr69 and "--coord-llm 137" in _scr69
     and "orphan_anchor" in _scr69,
     [l.strip() for l in _scr69.splitlines() if "다음:" in l][:1])
show("② 진행 줄은 표기 단위이고 끝 줄이 채택·목록 밖을 센다",
     "좌표 태깅 10/100표기" in _scr69 and "좌표 태깅 끝" in _scr69      # 진행 사건 꼴(B223 ①)
     and "채택 21" in _scr69)
_POOL.shutdown()                               # 곁 흐름은 여기까지 전부 판정됐다 — 곁 루트는 끝에서 통째로 지운다

# ── B72 ① — 어댑터가 내는 키는 등록에서 막는다 (G39) ─────────────────────
#
# 사내 첫 실인입: `ingest-file`이 「스키마에 없는 필드 'meta'」를 **행마다** 찍었다.
# 어댑터가 meta 열들을 딕셔너리 하나로 묶어 냈고 스키마에는 그 키가 없었다.
# 템플릿 규약 7이 그것을 금지하는데 **기계가 재지 않았다** — 등록이 통과시킨 것을
# 인입이 큐로 받았다(사람이 판정할 것도 아닌데).
print("\n■ B72 ① — 산출 키 ⊆ 스키마 fields ∪ 구조 필드 (G39)")

_cpa72 = ROOT / "tests" / "fixtures" / "old_adapters" / "cp.py"
_cps72 = _P.fixture_schemas("cp.json")
_ok72, _out72 = Rgate.harness(_cpa72, _cps72, [RAW / "CP01.xlsx"])
show("① 정상 쌍은 G39가 초록이다 (지금 자산이 규약 7을 지킨다)",
     "[PASS] G39" in _out72 and "[FAIL] G39" not in _out72,
     [l.strip() for l in _out72.splitlines() if "G39" in l][:1])

# **변이** — meta 열들을 딕셔너리 하나로 묶는 어댑터(사내가 받은 그 산출).
_d72 = REVIEW / "_b72"
_d72.mkdir(parents=True, exist_ok=True)
_mut72 = _d72 / "cpmeta.py"
_src72 = _cpa72.read_text(encoding="utf-8")
_mut72.write_text(_src72.replace(
    "    return fragments",
    '    for f in fragments:\n        f["meta"] = {"개정일": "2026-01-01"}\n'
    "    return fragments", 1), encoding="utf-8")
_okm72, _outm72 = Rgate.harness(_mut72, _cps72, [RAW / "CP01.xlsx"])
_g39 = [(c, l, d) for c, l, d in Rgate.fail_lines(_outm72) if c == "G39"]
show("①ⓑ meta 딕셔너리를 내면 FAIL이고 **그 이름이 문면에 있다**",
     len(_g39) == 1 and "meta" in _g39[0][2],
     _g39[0][2][:70] if _g39 else "G39 FAIL 없음")
show("①ⓑ 한 태그 한 라벨이다 (원인은 상세가 가른다 — B59 ①)",
     len({l for _c, l, _d in Rgate.fail_lines(_outm72) if _c == "G39"}) == 1)
# **구조 필드는 정본에서 읽는다** — 관문이 제 목록을 들면 pipeline이 자랄 때 갈린다.
import importlib.util as _iu72                                     # noqa: E402
_ra72 = _iu72.module_from_spec(_iu72.spec_from_file_location("ra72", R.KIT / "run_adapter.py"))
_ra72.__spec__.loader.exec_module(_ra72)
from core.build.loop import STRUCTURAL as _ST72                      # noqa: E402
show("① 구조 필드의 정본은 core/build/loop.py다 (관문이 베끼지 않는다)",
     _ra72.structural_fields() == set(_ST72) and _ST72,
     f"{len(_ST72)}종")
shutil.rmtree(_d72, ignore_errors=True)

# **B73 ⑤ — B72 ①의 발견이 닫혔다.** `pfmea` 쌍의 `비고` 열이 스키마에 없어
# G39에 걸렸다(의도된 `unknown_field` 재료였다). 허브 판정 ⓐ: role: meta로
# 선언하고 시험 재료는 시험이 심는다 — **자산의 결함에 기댄 재료는 자산을 고칠
# 때마다 시험을 깨뜨린다.** 내장 참조 자산도 관문 대상이다(예외를 두지 않는다).
_pf73, _pfo73 = Rgate.harness(ROOT / "tests/fixtures/old_adapters/pfmea.py",
                          ROOT / "tests/fixtures/schemas/pfmea.json", [RAW / "PFMEA01.xlsx"])
show("⑤ 내장 참조 쌍(pfmea)도 관문을 통과한다 — 예외를 두지 않는다",
     "[FAIL] G39" not in _pfo73 and _pf73,
     [l.strip() for l in _pfo73.splitlines() if "G39" in l][:1])
print("\n■ B76 ③ 등록 흐름의 예외는 문면으로 죽는다")
_dl76 = store.path(store.DEFECTS)
_before76 = _dl76.read_text(encoding="utf-8") if _dl76.exists() else ""
_orig76 = Rconfirm.cmd_list


def _boom76():
    raise TypeError("unhashable type: 'list' (시험 주입)")


Rconfirm.cmd_list = _boom76
_buf76 = _io.StringIO()
with _ctx.redirect_stdout(_buf76):
    _rc76 = Rmain.main(["list"])
Rconfirm.cmd_list = _orig76
_scr76 = _buf76.getvalue()
_after76 = _dl76.read_text(encoding="utf-8") if _dl76.exists() else ""
show("③ 화면은 **한 줄**이고 파일:줄·예외·단계를 말한다",
     _scr76.count("[결함]") == 1 and "단계 list" in _scr76
     and re.search(r"\[결함\] \S+\.py:\d+ · TypeError", _scr76) is not None,
     _scr76.strip().splitlines()[0][:90] if _scr76.strip() else "화면 없음")
show("③ 화면에 traceback이 없다 (사람이 프레임을 읽지 않는다)",
     "Traceback (most recent call last)" not in _scr76)
show("③ traceback 전문은 `defects.log`에 남는다 (조용히 버리지 않는다)",
     "Traceback (most recent call last)" in _after76[len(_before76):]
     and "시험 주입" in _after76[len(_before76):])
show("③ 종료 코드는 상태 거부와 같다", _rc76 == 1, str(_rc76))

_os.environ["ONTO_TRACEBACK"] = "1"
Rconfirm.cmd_list = _boom76
_buf76b = _io.StringIO()
with _ctx.redirect_stdout(_buf76b):
    Rmain.main(["list"])
Rconfirm.cmd_list = _orig76
del _os.environ["ONTO_TRACEBACK"]
show("③ `ONTO_TRACEBACK=1`이면 화면에도 전문이 나온다 (개발용)",
     "Traceback (most recent call last)" in _buf76b.getvalue())

_sys76 = _io.StringIO()
try:
    with _ctx.redirect_stdout(_sys76):
        Rmain.main(["없는명령ZZ"])
    _se76 = "죽지 않았다"
except SystemExit as _e76:
    _se76 = str(_e76)
show("③ 상태 거부·사용법(SystemExit)은 그대로 지난다 (판정은 결함이 아니다)",
     "알 수 없는 명령" in _se76, _se76.splitlines()[0][:60])

done()
