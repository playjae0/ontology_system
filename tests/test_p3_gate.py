# -*- coding: utf-8 -*-
"""P3 ③ 관문 — 스키마 strict · 오류 본문 · 분할 레벨 · 산문 고정 어댑터 · mock 관문."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from p3_common import *                       # noqa: F401,F403 — 바닥은 하나다
from p3_common import _P, _reg_src            # noqa: F401 — `*`는 밑줄 이름을 건너뛴다

from core.llm import gateway, shape

setup()


print("\n■ B43·B44 — 스키마 strict · 오류 본문 · 분할 레벨 · section 좌표")
import importlib as _il                                             # noqa: E402
from parser import struct_map as _SM, tagger as _TG                 # noqa: E402


def _strict(s, path="$"):
    """구조화 출력의 strict 요건 — 검사는 한 자리(`shape.strict_issues` · B200 ⓪ · B258 자리 — 보내기 전 막음과 같은 함수)."""
    return shape.strict_issues(s, path)


# ① **코드의 전 json_schema**를 훑는다 — 하나라도 어기면 그 지점이 400으로 죽는다
_schemas = []
for _m in ("cli.register", "cli.query", "core.query", "core.llm", "core.matcher"):
    _mod = _il.import_module(_m)
    for _n in dir(_mod):
        if _n.endswith("_SCHEMA") and isinstance(getattr(_mod, _n), dict):
            _schemas.append((f"{_m}.{_n}", getattr(_mod, _n)))
_viol = [(n, b) for n, s in _schemas for b in [_strict(s, n)] if b]
show(f"① 전 구조화 출력 스키마 {len(_schemas)}종이 strict 요건을 지킨다",
     not _viol, str(_viol))
# ② 오류 본문 보존 — 키는 남기지 않는다
show("② GatewayError가 상태 코드와 본문을 지닌다",
     hasattr(gateway, "GatewayError") and hasattr(gateway, "LAST_ERROR")
     and "e.read()" in (ROOT / "core/llm/gateway.py").read_text(encoding="utf-8"))
_calls400, _saved400 = [], (gateway.require, gateway._post)       # 실행으로 잰다(B252 — 글자 대조였다)
gateway.require = lambda point: {"url": "u", "key": "", "timeout": 1, "retry": 2, "model": "m"}
gateway._post = lambda url, payload, key, timeout: _calls400.append(1) or (_ for _ in ()).throw(gateway.GatewayError(400, "bad", url))
try:
    gateway.chat([{"role": "user", "content": "x"}])
    _r400 = "올리지 않음"
except gateway.GatewayError as _e400:
    _r400 = _e400.status
gateway.require, gateway._post = _saved400
show("② 4xx는 재시도하지 않는다 (같은 400을 세 번 받지 않는다)", _r400 == 400 and len(_calls400) == 1, f"{_r400} · 전송 {len(_calls400)}회")
show("② 본문은 길이 상한으로 자른다", isinstance(gateway.ERR_BODY_MAX, int))

# ③ 분할 레벨 — 결정적이고 근거가 지도에 남는다
def _mk(fine):
    ls, n = [], 0
    for i in range(3):
        n += 1; ls.append((n, f"{i+1}. 대절"))
        if fine:
            for k in range(4):
                n += 1; ls.append((n, f"{i+1}.{k+1} 소절"))
                for j in range(2):
                    n += 1; ls.append((n, f"본문{i}{k}{j}"))
        else:
            for j in range(12):
                n += 1; ls.append((n, f"본문{i}{j}"))
    return ls


def _rows(ls):
    out = []
    for n, x in ls:
        h = x[0].isdigit() and "." in x.split()[0]
        out.append({"row": n, "heading": h,
                    "level": (x.split()[0].rstrip(".").count(".") + 1) if h else 0})
    return out


_fine = _mk(True)
_smap = {"rows": _rows(_fine)}
_st43 = _SM.level_stats(_smap, _fine)
# **[정정] 46이 규칙을 바꿨다** — 「구간에 가장 많이 드는 레벨」에서 「구간 안의
# 레벨 중 중앙 최근접」으로. 돌려주는 것도 `(레벨, 사유, 구간밖)` 3짝이다.
_pick, _why, _oor = _SM.choose_level(_st43)
_loc = lambda a, b: f"L{a}-{b}"
_before = len(_SM.split({"rows": _smap["rows"], "분할_레벨": None}, _fine, _loc))
_after = len(_SM.split({**_smap, "분할_레벨": _pick}, _fine, _loc))
show("③ 레벨별 분포를 센다 (청크 수·행 수)",
     set(_st43) == {1, 2} and _st43[2]["청크수"] > _st43[1]["청크수"], str(_st43))
show("③ 구간 중앙에 평균이 가장 가까운 레벨을 고른다 ([정정] 46)",
     _pick == 1 and not _oor, f"{_pick} — {_why}")
show("③ 세밀 헤딩에서 청크가 합쳐진다 (부서지지 않는다)",
     _before == 12 and _after == 3, f"{_before} → {_after}")
_coarse = _mk(False)
_p2, _w2, _oor2 = _SM.choose_level(_SM.level_stats({"rows": _rows(_coarse)}, _coarse))
# **레벨이 하나뿐이어도 그 레벨을 고른다** — 자르는 결과는 전 헤딩 분할과 같지만
# (`l <= pick`이 전부를 포함한다), 구간 밖이면 그 사실이 화면·큐로 나가야 한다.
# 구판은 여기서 `None`을 돌려줘 「고르지 않았다」로 남았고, 그러면 구간 밖 표시도
# 함께 사라졌다.
show("③ 레벨이 하나뿐이면 그 레벨을 고른다 — 분할 결과는 같고 구간밖은 드러난다",
     _p2 == 1
     and len(_SM.split({"rows": _rows(_coarse), "분할_레벨": _p2}, _coarse, _loc))
     == len(_SM.split({"rows": _rows(_coarse), "분할_레벨": None}, _coarse, _loc)),
     f"{_p2} · 구간밖={_oor2} — {_w2[:40]}")
show("③ 선택 근거가 지도에 보존된다 (같은 지도 → 같은 분할)",
     "분할_레벨" in _SM.apply("T43", _fine, _loc)[1]
     and "레벨_분포" in _SM.apply("T43", _fine, _loc)[1])
show("③ 목표 구간은 가결정 상수다 (D-106)",
     isinstance(_SM.CHUNK_MIN, int) and isinstance(_SM.CHUNK_MAX, int))

# ④ section 좌표 — 정확 일치만·가장 깊은 것·덮지 않음
_nodes = _TG.closed_list("process")
_out = _TG.coord_from_section(
    [{"section": "조립 > 노칭 > 노칭 타발", "source_locator": "S1"},
     {"section": "없는절 > 또없는절", "source_locator": "S2"},
     {"section": "조립 > 노칭", "process_ref": "스태킹", "source_locator": "S3"}],
    layer="process", nodes=_nodes)
show("④ 경로에 일치가 여럿이면 **가장 깊은 것**", _out[0]["process_ref"] == "노칭 타발")
show("④ 일치 없으면 비운다 (추론·문자열 파싱 금지)",
     not _out[1].get("process_ref"))
show("④ 이미 값이 있으면 덮지 않는다", _out[2]["process_ref"] == "스태킹")
show("④ 대조는 좌표 태깅과 **같은 연산**을 재사용한다 (새로 짜지 않았다)",
     "surfaces(nodes)" in (ROOT / "parser/tagger.py").read_text(encoding="utf-8"))

# ============================================================ B45 분할 분포
print("\n■ B45 — 분할 크기 분포를 검수 뷰에 (자르는 규칙은 안 건드린다)")
_g45 = run("generate", "toc_report", "process", str(RAW / "TOC01.xlsx"),
           str(RAW / "TOC02.xlsx"), "--hint", "목차형")
_g45_made = (_P.review() / "toc_report" / "input_package.json").exists()
run("review", "toc_report")

_v45 = view_of("toc_report")
_sp = (_v45["sections"]["parse_result"]["summary"] or {}).get("split") or []
show("① 분포가 뷰 데이터에 실린다 (표본마다 1건)", len(_sp) == 2, str(len(_sp)))
show("① 청크 수·행수(최소·최대·평균)·목표 구간 밖(짧음/긺)이 전부 있다",
     all(k in _sp[0] for k in ("청크수", "행수_최소", "행수_최대", "행수_평균",
                               "목표구간", "너무_짧은_청크", "너무_긴_청크")),
     str({k: _sp[0][k] for k in ("청크수", "행수_평균", "너무_짧은_청크")}))
show("① 상수가 부적절하면 화면에 드러난다 (한 줄짜리 청크가 짧음으로 집계)",
     _sp[0]["너무_짧은_청크"] > 0,
     f"{_sp[0]['doc_id']}: 짧음 {_sp[0]['너무_짧은_청크']}/{_sp[0]['청크수']}")
_html45 = (REVIEW / "toc_report" / "view.html").read_text(encoding="utf-8")
show("② 렌더러는 **그리기만** 한다 (계산은 산출자 · §6.6-3)",
     "분할 크기 분포" in _html45
     and "너무_짧은_청크" not in (ROOT / "kit/render_review.py").read_text(
         encoding="utf-8").split("def _split")[1].split("return")[0].replace(
         'r.get("너무_짧은_청크")', ""))
show("② 구획 1의 3층 계약을 지킨다 (split은 summary 안이다 — D-79)",
     set(_v45["sections"]["parse_result"]) == {"summary", "anomalies", "normal"})
# 「③ 어댑터 경로 산출은 바뀌지 않는다」는 아래 B45 정정 ⓑ(같은 스냅샷 어댑터 · 같은 표본 · 같은 계산)가 잰다(B121 ②ⓔ)

# ============================================================ 등록개선 5건 (②·③·⑤)
print("\n■ 등록개선 — ② 산문 고정 어댑터 · ③ 확정 안내")
import contextlib as _ctx                                           # noqa: E402
import io as _io                                                    # noqa: E402
from core.state import registry as _REG                                   # noqa: E402
_PPT = str(ROOT / "tests/fixtures/raw/PPT_basic.xlsx").replace(".xlsx", ".pptx")
# ② 수용 — PPT 표본: LLM 호출 0회로 생성 → 검수 → 확정
_calls0 = gateway.usage_total()["calls"]
_buf = _io.StringIO()
with _ctx.redirect_stdout(_buf):
    Rgen.cmd_generate("pptb_t", "quality", [_PPT])
_gen = _buf.getvalue()
show("② 산문 표본 — 위임 래퍼 어댑터가 검수 자리에 선다 (상수는 basic_ppt 한 곳 — D-111)",
     "from parser.adapters import basic_ppt" in _P.review("pptb_t", "adapter.py").read_text(encoding="utf-8")
     and "max_chars" not in _P.review("pptb_t", "adapter.py").read_text(encoding="utf-8"))
show("② 매칭 스키마는 prose 계약 — fields {} · layer 선언",
     (lambda s: s["fields"] == {} and s["layer"] == "quality" and s["doc_type"] == "pptb_t")(
         json.loads(_P.review("pptb_t", "schema.json").read_text(encoding="utf-8"))))
show("② 화면이 «호출 0회»를 말한다 (사용량으로 증명)", "호출 0회" in _gen)
_buf = _io.StringIO()
with _ctx.redirect_stdout(_buf):
    Rview.cmd_review("pptb_t", llm_coord=False)
show("② 검수·승인 1회는 생략하지 않는다 — 기계 관문 PASS가 확정의 전제 (M4)",
     R._state("pptb_t").get("machine_gate") == "PASS", str(R._state("pptb_t").get("machine_gate")))
show("② 생성+검수 동안 LLM 호출 0회 (usage_total 불변)",
     gateway.usage_total()["calls"] == _calls0, f"{_calls0} → {gateway.usage_total()['calls']}")
_buf = _io.StringIO()
with _ctx.redirect_stdout(_buf):
    Rconfirm.cmd_confirm("pptb_t", "테스트")
_conf = _buf.getvalue()
show("② 확정 — 등록부 등재 + adapters/·schemas/ 정본",
     _REG.lookup("pptb_t") is not None and _P.adapters("pptb_t.py").exists()
     and _P.schemas("pptb_t.json").exists())
# ③ 확정 화면의 「다음」 = 가이드가 시키는 인입 흐름 (B66 ③)
#
# 구판은 화면에 있는 **명령 이름**(`parse run` · `build parsed/`)을 셌다. 문면은 한
# 글자만 바꿔도 통과하고, 그 셋은 가이드 §4·§5에 없는 명령이라 사내에서 「가이드에
# 없는 명령」으로 읽혔다. 잠글 성질은 **사람이 그대로 칠 수 있는 인입 줄을 방금
# 확정한 doc_type으로 준다**이지 어느 명령이 적혀 있느냐가 아니다.
_next3 = [l.strip() for l in _conf.splitlines() if "run.py ingest-file" in l]
show("③ 확정 화면이 인입 줄을 준다 — 방금 확정한 doc_type이 박혀 있고 먼저 보는 줄이 있다",
     len(_next3) >= 2 and all("--doc-type pptb_t" in l for l in _next3)
     and any("--dry-run" in l for l in _next3), str(_next3))
# 정리 — 회귀가 남기는 것 0
_REG.unregister("pptb_t")
for _p in (_P.adapters("pptb_t.py"), _P.schemas("pptb_t.json")):
    _p.unlink(missing_ok=True)
shutil.rmtree(_P.review("pptb_t"), ignore_errors=True)
# ============================================================ mock 관문 (B48 ③)
print("\n■ mock 관문 — 운영 명령은 mock에서 실행 전에 멈춘다 (문서 7 §7.6-B-1)")
_bare = subprocess.run([sys.executable, "-m", "cli.register", "generate", "gate_t", "process"],
                       capture_output=True, text=True, cwd=str(ROOT), stdin=subprocess.DEVNULL)
show("③ 설정 없이 register generate → 종료 코드 ≠ 0", _bare.returncode != 0, str(_bare.returncode))
# 문구는 재지 않는다 — 칠 수 있는 두 길(플래그 · 켜는 설정 키)이 화면에 있는가(B121 ②ⓐ)
show("③ 문면이 --allow-mock과 켜는 법을 함께 말한다",
     "--allow-mock" in _bare.stdout and "USE_MOCK" in _bare.stdout,
     _bare.stdout.strip().splitlines()[-1:][0][:70] if _bare.stdout.strip() else "(빈 출력)")
show("③ 모드 표시 다음에 멈춘다 (B42 ⑤ → 관문)", "모드:" in _bare.stdout)
show("③ 멈춘 명령은 아무것도 만들지 않았다 — LLM 지점 호출 0회",
     not (_P.review() / "gate_t").exists())
# 같은 명령(`register generate … --allow-mock`)을 이 성질만 보려고 한 번 더 돌리지 않는다 — B45 생성의 결과다(B121 ②ⓓ)
show("③ --allow-mock을 붙이면 종전대로 진행한다 (B45의 생성 — 같은 명령)",
     _g45.returncode == 0 and _g45_made, _g45.stdout.strip().splitlines()[-1:])
for _c in ("init", "bootstrap"):
    _r = subprocess.run([sys.executable, str(ROOT / "run.py"), _c],
                        capture_output=True, text=True, cwd=str(ROOT), stdin=subprocess.DEVNULL)
    show(f"③ {_c}은 관문 비대상 — 플래그 없이 종전대로", _r.returncode == 0, str(_r.returncode))
show("③ 관문 대상 목록이 코드에 있다 — register는 생성·검수·확정만(열람은 아니다)",
     Rconfirm.GATED == ("generate", "review", "confirm"))
# **관문의 자리는 CLI 진입점이다**(§7.6-B-1) — 지점마다 두면 판독처가 다시 여럿이
# 되고, 그것이 판정필요-15가 신고한 병(파서가 따로 읽어 갈렸다)의 재발이다.
_gcalls = [f"{f.relative_to(ROOT)}:{i}"
           for f in [ROOT / "run.py", *sorted((ROOT / "cli").rglob("*.py")),
                     *sorted((ROOT / "core").rglob("*.py")),
                     *sorted((ROOT / "parser").glob("*.py"))]
           for i, ln in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
           if "require_live_or_allow(" in ln and "def " not in ln
           and not ln.lstrip().startswith(("#", "from", "import"))]
# 기대 변경(B106 ①): 넷 → 다섯 — 재구축 한 명령(`cli/rebuild.main`)이 제 관문을 지난다(run.py는 build·ingest·query만) · B264 ②: 여섯 — `export neo4j`
show("③ 관문 호출은 CLI 진입점 6곳뿐이다 — core·parser에는 없다",
     len(_gcalls) == 6 and not any(g.startswith(("core/", "parser/")) for g in _gcalls),
     str(_gcalls))

_r3 = run("generate")
show("① 위치 인자 0개면 죽지 않고 사용법을 낸다",
     "generate <doc_type>" in (_r3.stdout + _r3.stderr))

done()
