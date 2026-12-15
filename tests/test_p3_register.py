# -*- coding: utf-8 -*-
"""P3 ① 등록 — 등록부 조회 · 구축 모드 전 과정(S1) · 1부 경고 · 정형 등록(S15)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from p3_common import *                       # noqa: F401,F403 — 바닥은 하나다
from p3_common import _P, _reg_src            # noqa: F401 — `*`는 밑줄 이름을 건너뛴다
from core.state.bootstrap import coord_layer      # 좌표 층은 묻는다 (B85)

import atexit as _ax
from concurrent.futures import ThreadPoolExecutor as _Pool
import os as _os
import tempfile as _tf

setup()


# ── 곁 루트 — S10 · S15는 다른 상태 루트에서 미리 띄운다 (B121 ②ⓓ) ──────────────────
#
# S10의 두 흐름(toc_report · ipqc 1부 생성 → 검수)과 S15(ipqc 2부 생성 → 검수 → 확정)는
# 이 스위트의 다른 구획이 남긴 상태를 읽지 않는다. 그래서 **루트마다 흐름 하나**로 S1과
# 동시에 돌리고 판정은 제 구획에서 한다 — 같은 루트에 하위 실행 둘이 도는 일은 없다. 루트는
# setup() 직후 바닥의 사본이고 이름이 `state_mock`이라 mock 루트와 같게 돈다(`core/paths.py`
# `ONTO_MOCK_HOME` 머리말). 명령 줄은 `run()`과 같다 — 루트만 env로 갈린다.
_TMP = Path(_tf.mkdtemp(prefix="p3reg_"))
_ax.register(shutil.rmtree, _TMP, True)


def _side(name):
    home = _TMP / name / "state_mock"
    shutil.copytree(_P.home(), home)           # 사본은 띄우기 전에 뜬다 — 바닥이 움직이기 전이다
    return home, {**_os.environ, "ONTO_MOCK_HOME": str(home)}


def _flow(home, env, dt, *steps):
    """곁 루트에서 등록 단계를 차례로 — 단계마다 (화면, 그때의 뷰)를 돌려준다."""
    out, view = [], _P.mirror(REVIEW / dt / "view.json", home)
    for a in steps:
        r = subprocess.run([sys.executable, str(ROOT / "run.py"), "register", *a],
                           capture_output=True, text=True, cwd=str(ROOT), env=env,
                           stdin=subprocess.DEVNULL)
        out.append((r, json.loads(view.read_text(encoding="utf-8")) if view.exists() else None))
    return out


def _registered_at(home):
    """곁 루트의 등록부(`doc_types.json`)에 오른 이름들."""
    p = _P.mirror(store.path(store.DOC_TYPES), home)
    return set(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else set()


_POOL = _Pool(max_workers=3)
_h15, _e15 = _side("s15")
_f15 = _POOL.submit(_flow, _h15, _e15, "ipqc",
                    ("generate", "ipqc", "process", str(RAW / "IPQC01.xlsx"), str(RAW / "IPQC02.xlsx"),
                     "--hint", "16열 검사 성적서", "--allow-mock", "--no-basic"),
                    ("review", "ipqc", "--allow-mock"),
                    ("confirm", "ipqc", "--by", "검수자 한지우", "--allow-mock"))
_f10 = {dt: _POOL.submit(_flow, *_side(dt), dt,
                         ("generate", dt, "process", str(RAW / s), "--allow-mock", "--no-basic"),
                         ("review", dt, "--allow-mock"))
        for dt, s in (("ipqc", "IPQC01.xlsx"), ("toc_report", "TOC01.xlsx"))}


print("\n■ doc_type 등록부 — 묻는 곳은 셋, 답하는 곳은 하나 (카드 M2 · D-8)")
show("내장(builtin)은 픽스처 스키마 파일의 실재가 곧 등록이다 (자리로 가른다 — B78 1b)",
     {"cp", "pfmea", "ppt_process", "ppt_quality"} <= set(registry.all_doc_types())
     and registry.lookup("cp")["status"] == "builtin")
show("**ipqc는 내장이 아니다** — 20회차 임시 배치를 걷고 n6 등록 대상으로 되돌렸다",
     registry.lookup("ipqc") is None and not _P.fixture_schemas("ipqc.json").exists()
     and not _P.schemas("ipqc.json").exists())
show("미등록 doc_type 조회는 None — 그것이 구축 모드 진입 신호다 (M2)",
     registry.lookup("없는유형") is None)
show("blocks.json은 doc_type이 아니다 (파일 이름이 아니라 내용의 doc_type 키로 가른다)",
     "blocks" not in registry.all_doc_types())

# ============================================================ S1 · S12
print("\n■ S1 구축 모드 전 과정 + S12 검수 뷰·재생성 (TOC01+TOC02)")
r = run("generate", "toc_report", "process", str(RAW / "TOC01.xlsx"),
        str(RAW / "TOC02.xlsx"), "--hint", "목차형 보고서 — 번호 헤딩")
show("① 생성 — 입력 패키지(사람 4 + 시스템 5)가 파일로 선다",
     r.returncode == 0 and (REVIEW / "toc_report" / "input_package.json").exists())
pkg = json.loads((REVIEW / "toc_report" / "input_package.json").read_text(encoding="utf-8"))
show("① 사람 4 — 표본·doc_type·층·힌트",
     set(pkg["human"]) == {"samples", "doc_type", "layer", "hint"} and pkg["human"]["hint"])
show("① 시스템 5 — reader head·골격 닫힌 목록·층 어휘·공용 블록·어댑터 스켈레톤",
     set(pkg["system"]) == {"reader_head", "skeleton_closed_list", "layer_vocabulary",
                            "blocks", "adapter_skeleton"}
     and pkg["system"]["skeleton_closed_list"]["count"] == 30)        # 기대 변경(B198 — 극성 인스턴스 16이 없다)
show("① 초안은 fixture가 반환한다 (USE_MOCK — D-10·D-26)",
     "fixtures/adapters/toc_report.py" in r.stdout)     # 픽스처 뿌리는 회귀의 사본일 수 있다(B133)
_gen = r

r = run("review", "toc_report", "--instruct", "공정명 헤딩 레벨을 2단까지만 잡아라")
# **관문은 생성 안에서 돈다**(M9 개정 · B50) — 검수는 내용을 본다. 통과분만 넘어오므로
# 검수 화면은 「생성 단계에서 PASS」를 확인만 한다.
show("② 검수는 생성이 세운 관문 값을 확인만 한다 (하네스는 여기서 돌지 않는다)",
     "기계 관문: 생성 단계에서 PASS" in r.stdout and r.returncode == 0,
     [l.strip() for l in r.stdout.splitlines() if "기계 관문" in l][:1])
# **판정 수를 박지 않는다** — 기계 관문은 자란다(B31이 2종을 더했다). 박아 두면
# 관문을 강화할 때마다 이 줄이 깨져, 어서션이 개선을 막는 자리가 된다.
# 재는 화면은 **첫 generate**의 것이다 — 같은 줄을 보려고 `--resume`을 한 번 더 돌리지
# 않는다(B121 ②ⓓ · 이어하기 자체는 test_p3_flow B67 ①이 잰다).
_m = re.search(r"기계 관문\(하네스\): PASS — (\d+) PASS / (\d+) FAIL", _gen.stdout)
show("② 하네스는 **생성 안에서** kit 실물을 호출한다 (재작성 아님)",
     "run_adapter.py" in _reg_src()
     and _m and int(_m.group(1)) >= 25 and int(_m.group(2)) == 0,
     _m.group(0) if _m else "관문 줄 없음")
v = view_of("toc_report")
SCHEMA = json.loads((ROOT / "kit/검수뷰_데이터스키마.json").read_text(encoding="utf-8"))
show("② 뷰 데이터가 D-79 스키마를 따른다 (3구획 · 구획 1은 3층)",
     len(v["sections"]) == 3
     and set(v["sections"]) <= set(SCHEMA["properties"]["sections"]["properties"])
     # prose면 둘째 구획이 추출 리허설이다(B51) — 자리는 셋 그대로.
     and ("extract_rehearsal" in v["sections"]) == (v["payload_kind"] == "prose")
     and set(v["sections"]["parse_result"]) == {"summary", "anomalies", "normal"})
show("② 산출자가 채움율을 채운다 — 렌더러는 계산하지 않는다 (P-2)",
     isinstance(v["sections"]["parse_result"]["summary"]["fill_rate"], dict)
     and v["sections"]["parse_result"]["summary"]["fill_rate"])
html = (REVIEW / "toc_report" / "view.html").read_text(encoding="utf-8")
show("② HTML은 kit 렌더러가 낸다 (n6은 산출자)",
     "구획 1 · 파싱 결과" in html and "검수 뷰 렌더러 (킷 ⑤)" in html)
show("S12 재생성 루프 — 지시가 이력으로 남는다",
     v["regenerations"] and v["regenerations"][0]["instruction"].startswith("공정명 헤딩"),
     str([x["n"] for x in v["regenerations"]]))
show("S12 **상한 없음**이 화면에 밝혀진다 (§7 규약 2 · A8)",
     "상한은 없다" in html and "재생성 1회" in r.stdout)

r = run("confirm", "toc_report", "--by", "검수자 박서준")
show("③ 확정 — 승인 1회로 등록부에 등재된다",
     r.returncode == 0 and registry.lookup("toc_report")["status"] == "registered")
appr = json.loads((REVIEW / "toc_report" / "approval.json").read_text(encoding="utf-8"))
show("③ 승인 기록 4요소 — doc_type·adapter_version·승인자·시점 + 수정 지시 이력",
     # prose면 **무엇이 뽑히는 것을 보고 승인했나**가 함께 실린다(B51).
     # `revision`은 **몇 번째 판을 승인했나**다(B58 ①) — 재등록 경로가 생기면서
     # 판 번호 없는 승인 기록은 어느 판의 것인지 갈리지 않는다.
     # 키 집합을 통째로 못박는 것은 **몰래 늘어나는 것을 막는 장치**다 — 늘릴 때는
     # 여기에 이름을 적고 늘린다.
     {"doc_type", "adapter_version", "승인자", "시점", "수정 지시 이력", "revision"}
     <= set(appr) and set(appr) - {"추출 리허설", "이전 승인"}
     == {"doc_type", "adapter_version", "승인자", "시점", "수정 지시 이력", "revision"}
     and appr["승인자"] == "검수자 박서준" and len(appr["수정 지시 이력"]) == 1)
show("③ **승인자 없이는 등재하지 않는다** — 무수정 자동 통과 금지 (틀 §2)",
     run("confirm", "toc_report", "--by", "").returncode != 0)

# S1 말단 — 등록 후 파싱 실행
# 등록 산출의 자리는 **등록부가 답한다** — 경로 조립은 경계 안이다(B78 1b).
mod = R._load(dict(registry.adapter_paths())["toc_report"], "s1_toc")
res = pipeline.parse(mod, "TOCX", str(RAW / "TOC02.xlsx"), layer=coord_layer())
show("S1 말단 — 등록된 어댑터로 운영 파싱이 돈다", res.ok and res.report["pieces"] == 9,
     f"조각 {res.report.get('pieces')}")

# ============================================================ S10
print("\n■ S10 표본 1부 경고 (TOC01 단독)")
# 두 흐름은 곁 루트에서 S1과 함께 돌았다(머리 「곁 루트」 · B121 ②ⓓ) — 여기서는 뷰만 읽는다.
# 그래서 S1의 등재(toc_report)가 이 구획에서 걷히지 않고 아래 3소비자까지 간다.
solo = _f10["toc_report"].result()[-1][1]
warn = [a for a in solo["sections"]["parse_result"]["anomalies"] if a["kind"] == "warning"]
show("표본 1부면 경고가 **이상 신호로** 뜬다 (발췌에 숨지 않는다)", len(warn) == 1)
show("D-22 확장 문구 그대로 — '선언된 관계는 근거 1건일 수 있음'",
     "선언된 관계는 근거 1건일 수 있음" in warn[0]["message"]
     and "변형 미관찰" in warn[0]["message"])
show("1부 등록의 **선언 edges가 특별 확인 대상**으로 동봉된다 (prose는 선언 0건)",
     "declared_edges" in (warn[0].get("detail") or {})
     and warn[0]["detail"]["declared_edges"] == [],
     "toc_report는 prose라 선언 edges가 없다 — 아래에서 table 1부로 보강한다")
# 보강 — table 1부는 선언 edges가 실제로 실린다(그것이 "특별 확인 대상"의 대상이다)
w2 = [a for a in _f10["ipqc"].result()[-1][1]["sections"]["parse_result"]["anomalies"]
      if a["kind"] == "warning"]
show("table 1부는 선언 edges가 동봉된다 — 근거 1건일 수 있는 바로 그 선언이다",
     w2 and w2[0]["detail"]["declared_edges"],
     str([e.get("relation") for e in w2[0]["detail"]["declared_edges"]]))

# ============================================================ S15
print("\n■ S15 정형 등록 — ipqc 2부 · 봉인 정답표 대조")
# generate → review → confirm은 곁 루트에서 S1과 함께 돌았다(머리 「곁 루트」 · B121 ②ⓓ).
# 같은 generate를 두 번 돌려 둘째 화면을 재던 것을 한 번으로 — 첫 화면이 같은 줄을 낸다(B121 ②ⓓ).
(_gi, _), (r, v), (_c15, _v15) = _f15.result()
_POOL.shutdown()
# [B31] **관문이 새로 생겨 이 fixture를 막는다 — 그것이 관문이 도는 증거다.**
# mock 초안은 fixture를 그대로 돌려주고(D-10) 그 fixture는 **B27 이전 스냅샷**이라
# 규약 10을 지키지 않는다. 파싱·배정표·봉인 대조는 그대로 돌지만 기계 관문은
# FAIL이고, 그래서 **확정(S15 뒤)이 막힌다** — 판정필요-14로 신고했다.
# **문면을 세지 않는다**(B59 어서션 기준) — 막혔다는 성질은 ①rc ②코드 붙은 FAIL
# 줄이 화면에 되살아났다는 것으로 잰다. 화면 문안은 한 글자만 바꿔도 통과한다.
show("[B31] 기계 관문이 규약 10 미준수 fixture를 막는다 — **생성에서** 막힌다(B50)",
     "기계 관문(하네스): FAIL" in _gi.stdout and _gi.returncode != 0
     and [c for c, _l, _d in Rgate.fail_lines(_gi.stdout)],
     str([c for c, _l, _d in Rgate.fail_lines(_gi.stdout)][:3]))
show("ipqc 2부 파싱은 그대로 돈다 — 조각 33+20 (관문과 파싱은 다른 축)",
     "조각 33" in r.stdout and "조각 20" in r.stdout)
roles = {x["field"]: x["role"] for x in v["sections"]["role_table"]}

# ---- 6지선다 ----
SIX = {"anchor", "entity", "attribute", "content", "meta", "UNMAPPABLE"}
show("배정표의 role이 **6지선다** 안에 있다 (5종 + UNMAPPABLE)",
     set(roles.values()) <= SIX, str(sorted(set(roles.values()))))
show("구조 필드·payload 고정 키는 6지선다 대상이 아니다 (C17 · D-46)",
     not ({"electrode_type", "context", "text", "section", "image_ref"} & set(roles)),
     str(sorted({"electrode_type", "context", "text", "section"} & set(roles))))
show("공용 블록 유래 필드는 출처를 밝히고 뜬다",
     {"process_group", "process_ref", "process_no", "source_locator"} <= set(roles)
     and all(x.get("from_block") for x in v["sections"]["role_table"]
             if x["field"] in {"process_group", "process_ref"}))

# ---- 봉인 정답표 대조 ----
ANSWER = {  # tests/fixtures/정답표_ipqc_봉인.md 「필드 role 배정 (16열)」
    "대공정": "anchor", "공정No": "meta", "공정명": "anchor",
    "극성": None, "검사설비": "entity", "검사항목": "entity",
    "규격": "attribute", "측정방법": "attribute", "판정기준": "attribute",
    "부적합 조치": "content", "적용모델": None, "검사자": "meta",
    "검사일시": "meta", "성적서번호": "meta",
    "최근 불량 이력": "UNMAPPABLE", "관련 표준문서": "UNMAPPABLE",
}
COLMAP = {"대공정": "process_group", "공정No": "process_no", "공정명": "process_ref"}
diverged = []
for col, want in ANSWER.items():
    field = COLMAP.get(col, col)
    got = roles.get(field)
    if want is None:                      # role 배정 대상 아님 = 배정표에 없어야 한다
        if got is not None:
            diverged.append((col, "배정 대상 아님", got))
    elif got != want:
        diverged.append((col, want, got))
# **갈림은 허용하는 것이 아니라 판정하는 것이다**(정답표는 의도 기록이지 무오류 선언이 아니다).
# 실측 갈림 1건: 관련 표준문서(P) — 정답표 UNMAPPABLE ↔ 실산출 attribute.
# 판정: **정답표가 옳다.** 그 값은 다른 문서를 가리키는 **참조**이지 검사항목의 값이
# 아니다 — 닫힌 5종에 `reference`가 없으니 정직한 답은 UNMAPPABLE이고, 그것이 L3
# 신호다(CH2 2.7 규약 3). 다만 attribute 배정이 파괴적이지는 않다(값·provenance는
# 보존되고 사람이 나중에 승격할 수 있다). **봉인 산출은 v0.3 산출**이고, 이 경향을
# 겨냥한 처방이 v0.4 ⓑ(UNMAPPABLE 회피 경고)다 — 검증은 4차 블라인드 몫이다.
KNOWN = [("관련 표준문서", "UNMAPPABLE", "attribute")]
show("정답표 16열 대조 — 갈림은 **알려진 1건**뿐 (나머지 15열 일치)",
     diverged == KNOWN, f"갈림 {diverged}")
show("갈림 1건의 정체 — 참조 성격 열을 attribute로 배정했다 (v0.4 ⓑ가 겨냥한 경향)",
     len(diverged) == 1 and diverged[0][0] == "관련 표준문서")
show("**UNMAPPABLE이 실제로 나온다** — 6지선다 여섯째 경로의 실증 (정답표 어서션)",
     "UNMAPPABLE" in roles.values(),
     str([f for f, r2 in roles.items() if r2 == "UNMAPPABLE"]))
q = [a for a in v["sections"]["parse_result"]["anomalies"] if a["kind"] == "question"]
show("UNMAPPABLE은 **질문 형태**로 이상 신호에 뜬다 (§7 규약 5)",
     q and "어디에 배정합니까" in q[0]["message"], f"{len(q)}건")
show("UNMAPPABLE 열은 스키마 fields에 없고 어댑터 출력에도 없다 (D-30)",
     "최근 불량 이력" not in (registry.schema_of("toc_report") or {})["fields"]
     if registry.lookup("toc_report") else True)

show("2부면 1부 경고가 뜨지 않는다 (표본 수가 판정한다)",
     not [a for a in v["sections"]["parse_result"]["anomalies"]
          if "변형 미관찰" in a["message"]])

# [B31 · 판정필요-14] ipqc fixture는 규약 10 미준수라 **관문이 확정을 막는다.**
# 그것이 관문의 일이다 — 확정은 기계 관문 PASS를 전제한다(§6.5).
show("[B31] 관문 FAIL이면 확정이 막힌다 (미준수 어댑터가 등재되지 않는다)",
     _c15.returncode != 0 and "ipqc" not in _registered_at(_h15))

# [B31 이관] ipqc는 규약 10 미준수라 확정이 막히므로(판정필요-14), 뒤 구획(3소비자)이
# 볼 등재분은 **S1의 확정**(toc_report · 검수자 박서준)이다 — S10이 곁 루트로 옮겨 그
# 등재를 걷지 않는다. 같은 생성·검수·확정을 한 번 더 세우던 것을 걷었다(B121 ②ⓓ).
show("이름 중복은 거부한다 (조회가 어느 쪽을 답할지 정해지지 않는다)",
     run("generate", "toc_report", "process", str(RAW / "TOC01.xlsx")).returncode != 0)
show("존재하지 않는 층 지정은 거부한다 (층 선행 완결 — ⑵-③ · R1은 국면 2)",
     run("generate", "새유형", "없는층", str(RAW / "IPQC01.xlsx")).returncode != 0)

# ============================================================ 3소비자 정합
print("\n■ 등록부 3소비자 — 같은 실물을 읽는다 (장부는 하나다)")
from core.build.ingest import load_schema                          # noqa: E402
show("① M2 조회(인입) — 등록된 doc_type의 스키마를 찾는다",
     (load_schema("toc_report") or {}).get("doc_type") == "toc_report")
show("① 미등록은 None — 인입이 명시적으로 실패한다 (G6.5 B3)",
     load_schema("없는유형") is None)
from cli.scan import adapters                                # noqa: E402
paths = {f.name for f, _m in adapters()}
show("② preflight(n9 지문 스캔) — 등록부의 어댑터가 대조 대상에 든다",
     "ipqc.py" in paths and "toc_report.py" not in {} , str(sorted(paths)))
# 실행은 `python -m cli.{진입점}`이다 (문서 7 §7.1 패키지화) — 파일 직접 실행은
# sys.path 조작에 의존했고, 그 조작을 없앴으므로 이 형태가 정본이다.
out = subprocess.run([sys.executable, "-m", "cli.register", "list"],
                     capture_output=True, text=True, cwd=str(ROOT), stdin=subprocess.DEVNULL).stdout
show("③ 등록 목록(`register list`) — 같은 등록부를 열람한다 (D-67 계보)",
     "toc_report" in out and "status=registered" in out
     and "승인=검수자 박서준" in out)
registered = json.loads(store.path(store.DOC_TYPES).read_text(encoding="utf-8"))
show("셋이 같은 실물을 본다 — 등록부 파일 하나 (registry/doc_types.json)",
     store.path(store.DOC_TYPES).exists() and set(registered) == {"toc_report"},
     str(sorted(registered)))
show("층 등록부와는 다른 장부다 — 목적이 다르면 장부도 다르다 (D-8)",
     set(store.read(store.REGISTRY, {})) == {"process", "quality"})

# ============================================================ 경계
print("\n■ 경계 — 하지 않는 것 (M3 · R1)")
src = _reg_src()
show("n6 검수 뷰에 **층 초안 구획이 없다** (층 검수 뷰로 이관 — ⑺-⓪ 종결)",
     "층 초안" not in json.dumps(_v15, ensure_ascii=False)      # S15 끝(confirm 뒤)의 ipqc 뷰
     and len(_v15["sections"]) == 3)
show("층 등록 기능(R1)을 만들지 않았다 — 존재하는 층만 지정 가능",
     "국면 2" in src and "discover()" in src)
show("렌더러·하네스를 복제하지 않았다 (kit 실물 호출)",
     "from kit.render_review import render" in src and "run_adapter.py" in src
     and "def render(" not in src)

reset("ipqc")
reset("toc_report")
# ============================================================ 2B 등록 개선 6건
print("\n■ 2B 등록 파이프라인 개선 — 실행으로 잠근다")
from core.llm import gateway as _LLM                                        # noqa: E402
from parser import normalizer as _NZ                                # noqa: E402
_R, _pl = R, pipeline


def _kit_banned():
    """하네스의 금지 import 목록 — **실물에서 읽는다**(문자열을 세지 않는다)."""
    ns = {}
    for ln in (ROOT / "kit/run_adapter.py").read_text(encoding="utf-8").splitlines():
        if ln.startswith("BANNED_IMPORTS"):
            exec(ln, ns)
            break
    return ns.get("BANNED_IMPORTS", set())


def _make_big_sample():
    """부분 리허설 판정용 대형 표본 — 회귀가 자기 재료를 만든다."""
    from openpyxl import Workbook
    out = _P.extract() / "_p3_big.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook(); ws = wb.active; ws.title = "CP"
    ws.append([]); ws.append([])
    ws.append(["공정구분", "공정번호", "공정명", "극성", "설비", "관리항목",
               "규격", "측정방법", "대응계획", "적용모델", "개정일"])
    for i in range(600):
        ws.append(["조립", f"P{i:04d}", ["노칭", "미등록공정Z"][i % 2], "cathode",
                   f"설비{i % 5}", f"관리항목{i % 7}", "±0.05", "게이지", "재검사", "M1",
                   "2026-01-05"])
    wb.save(out)
    return str(out)


_cpmod = R._load(ROOT / "tests/fixtures/adapters/cp.py", "p3_cp")

# ⑤ 어댑터가 공용 코어를 쓴다 — **주석이 아니라 호출부를 센다**
for _f in ("tests/fixtures/adapters/cp.py", "tests/fixtures/adapters/pfmea.py",
           "kit/어댑터_스켈레톤.py", "kit/참조어댑터/cp.py"):
    _src = (ROOT / _f).read_text(encoding="utf-8")
    show(f"⑤ {_f.split('/')[-1]} 가 공용 코어를 호출한다",
         "normalizer.expand_merged(" in _src and "normalizer.resolve_ditto(" in _src,
         _f)
    show(f"⑤ {_f.split('/')[-1]} 에 자체 재구현이 남지 않았다",
         "_expand_merged" not in _src and "_col_to_idx" not in _src)
show("⑤ 하네스 순수성 검사가 parser import를 막지 않는다 (금지 목록 방식)",
     "parser" not in _kit_banned(), str(sorted(_kit_banned())))
show("⑤ validator의 상동 집합이 normalizer.DITTO 하나에서 온다",
     "same as above" in _NZ.DITTO
     and "normalizer.DITTO" in (ROOT / "parser/validator.py").read_text(encoding="utf-8"))

# ⑥ 부분 리허설 · 진행 · 미스 계수
_big = _make_big_sample()
_r200 = _pl.parse(_cpmod, "B1", _big, max_rows=200, layer=coord_layer())
_rall = _pl.parse(_cpmod, "B2", _big, layer=coord_layer())
show("⑥ --rows N 이 리허설을 앞 N행으로 자른다",
     (_r200.report["rehearsal"]["truncated"] is True
      and _rall.report["rehearsal"]["truncated"] is False
      and len(_r200.envelope["records"]) < len(_rall.envelope["records"])),
     f"{len(_r200.envelope['records'])} vs {len(_rall.envelope['records'])}")
show("⑥ 자른 사실이 봉투 리포트에 남는다 (승인 근거라 숨기지 않는다)",
     _r200.report["rehearsal"]["full_rows"] > _r200.report["rehearsal"]["max_rows"])
# **진행은 표기 단위다**(B69 ①) — 구판은 행 단위였고, 그래서 같은 표기를 행마다
# 물었다. 이제 도는 루프가 곧 LLM 호출이라 **부르지 않으면 진행도 없다**.
_seen = []
_pl.parse(_cpmod, "B3", _big, max_rows=100,
          progress=lambda i, n, c: _seen.append((i, n, c)), layer=coord_layer())
show("⑥ 정확 일치만이면 진행이 흐르지 않는다 (진행은 호출을 따라간다)", not _seen,
     str(_seen[:1]))
_seen2 = []
_pl.parse(_cpmod, "B3b", _big, max_rows=100,
          pick_coord=lambda ref, cands, **_k: None,
          progress=lambda i, n, c: _seen2.append((i, n, c)), layer=coord_layer())
show("⑥ 진행 콜백이 **표기 단위**로 흐르고 끝에서 총수와 같다",
     len(_seen2) > 0 and _seen2[-1][0] == _seen2[-1][1],
     str(_seen2[-1]) if _seen2 else "없음")
show("⑥ 좌표 미스를 LLM 없이 먼저 센다", len(Rview._coord_misses([_r200], "process")) > 0)
show("⑥ 동의 없으면 LLM 보조가 꺼진다 (기본 N)",
     Rview._ask_llm_coord(["a", "b"], None) is False)
show("⑥ 인자로 켤 수 있다", Rview._ask_llm_coord(["a"], True) is True)

# ④ 문답 — 종료는 사람만 한다
_pkg = {"human": {"hint": ""}, "system": {"reader_head": [
    {"head": {"sheets": [{"cells": {"A1": "공정명", "B1": "설비"}}]}}]}}
_r1 = _R._interview_round(_pkg, [])
_r2 = _R._interview_round(_pkg, [{"round": 1, "understanding": "x",
                                  "questions": [], "answer": "병합은 위 값 채움"}])
show("④ 이해 요약이 사람의 교정을 반영해 바뀐다",
     _r1["understanding"] != _r2["understanding"]
     and "병합은 위 값 채움" in _r2["understanding"])
# [B43 ⑥] 진행 재료가 더해져 셋이다 — strict 요건상 required는 properties 전량이다.
show("④ 스키마가 이해 요약·질문·진행 · 열마다 판정(고침 B206 ④)을 요구한다",
     set(_R.INTERVIEW_SCHEMA["required"])
     == {"understanding", "reading", "questions", "progress", "columns", "checks", "match", "told"},     # 고침(B221 ② 매칭 · B239 ② told)
     str(sorted(_R.INTERVIEW_SCHEMA["required"])))
show("④ 종료어에 «진행»이 있다 (끝내는 것은 사람이다)", "진행" in _R.INTERVIEW_STOP)

# ① 산출 JSON 표기 — 잎을 접되 json.load 결과는 같다
_obj = {"a": 1, "fields": {"x": {"role": "entity", "category": "Unit"},
                           "y": {"role": "meta"}}, "edges": [], "u": ["p", "q"]}
_txt = Rdraft._pretty_json(_obj)
show("① json.load 결과가 이전과 완전히 같다", json.loads(_txt) == _obj)
show("① 가장 안쪽 dict/list가 한 줄이다",
     '"x": {"role": "entity", "category": "Unit"}' in _txt and '"u": ["p", "q"]' in _txt)
show("① 바깥 구조는 들여쓰기로 남는다", '\n  "fields": {\n' in _txt)

# ② 사용량 — 지점명과 함께 세고, 잘림을 경고한다
_before = dict(_LLM.USAGE)
_LLM._account("judge", {"usage": {"prompt_tokens": 10, "completion_tokens": 5,
                                  "total_tokens": 15},
                        "choices": [{"finish_reason": "length"}]})
show("② usage를 누계에 더한다",
     _LLM.usage_total()["total_tokens"] == _before["total_tokens"] + 15
     and _LLM.usage_total()["calls"] == _before["calls"] + 1)
show("② finish_reason=length를 잘림으로 센다",
     _LLM.usage_total()["truncated"] == _before["truncated"] + 1)
_LLM._account("judge", {"choices": [{"finish_reason": "stop"}]})
show("② usage가 없는 게이트웨이도 조용히 넘어가되 호출 수는 센다",
     _LLM.usage_total()["calls"] == _before["calls"] + 2)

# ③ 힌트 안내 — 표본 자리의 비파일을 조용히 무시하지 않는다
try:
    Rgen.cmd_generate("zz_hint", "process", ["tests/fixtures/raw/CP01.xlsx", "힌트문장"], "")
    _caught = ""
except SystemExit as e:
    _caught = str(e)
show("③ 표본 자리의 비파일을 지목하고 --hint 를 안내한다",
     "힌트문장" in _caught and "--hint" in _caught, _caught.splitlines()[0] if _caught else "")

# ============================================================ B190 같은 종류의 다른 양식
print("\n■ B190 변형 — 같은 doc_type에 어댑터를 더한다(스키마 고정 · 지문이 변형을 고른다 · 창작 표본)")
import hashlib as _hl                                      # noqa: E402
import openpyxl as _ox                                     # noqa: E402
from core.state import fixtures as _FX                     # noqa: E402
from cli import ingest as _IG                              # noqa: E402
DT190 = "b190cp"
_d190 = _TMP / "b190"
_d190.mkdir()
# 기본 등록분 — 참조 어댑터 cp.py의 사본(이름만 이 등록의 것 · 사내 등록분과 같은 모양 — 등록부에 어댑터 하나)
_src190 = (_FX.ADAPTERS / "cp.py").read_text(encoding="utf-8").replace('"doc_type": "cp"', f'"doc_type": {DT190!r}')
_P.ensure(_P.adapters(f"{DT190}.py")).write_text(_src190, encoding="utf-8")
_sc190 = json.loads(_P.fixture_schemas("cp.json").read_text(encoding="utf-8"))
registry.register(DT190, layer=_sc190.get("layer") or "process", adapter=f"adapters/{DT190}.py",
                  schema=f"schemas/{DT190}.json", adapter_version="1.0", approved_by="시험",
                  approved_at="2026-11-09T00:00:00+00:00")
_P.ensure(_P.schemas(f"{DT190}.json")).write_text(json.dumps({**_sc190, "doc_type": DT190}, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")


def _form190(name, rename=None):
    """양식 B — CP01에서 규격 · 측정방법 열을 맞바꾸고 규격 머리를 「규격치」로(창작) · `rename`은 더 바꿀 머리 `{열 번호: 글}`."""
    wb = _ox.load_workbook(RAW / "CP01.xlsx")
    ws = wb.active
    for r in range(3, ws.max_row + 1):
        try:
            ws.cell(r, 7).value, ws.cell(r, 8).value = ws.cell(r, 8).value, ws.cell(r, 7).value
        except AttributeError:                              # 병합 칸
            pass
    ws.cell(3, 8).value = "규격치"
    ws.cell(4, 9).value = f"{ws.cell(4, 9).value} ({name})"   # 대응계획 한 칸 — 같은 내용의 다른 문서가 아니게(중복 보류 밖)
    for c, lab in (rename or {}).items():
        ws.cell(3, c).value = lab
    wb.save(_d190 / f"{name}.xlsx")
    return _d190 / f"{name}.xlsx"


_A190 = _d190 / "CPA190.xlsx"
shutil.copy2(RAW / "CP01.xlsx", _A190)
_B190, _C190, _D190 = _form190("CPB190"), _form190("CPC190", {5: "설비명"}), _form190("CPD190")
_s0190 = _IG.select(str(_A190), doc_type=DT190)            # 변형을 더하기 전 — 지금 등록분
# mock 초안 — 픽스처 자리의 `<dt>@<변형>`(어댑터는 열 둘을 맞바꾼 것 · D190은 attr_name을 바꾼 스키마도 낸다)
_vsrc190 = _src190.replace('"규격": "G"', '"규격": "H"').replace('"측정방법": "H"', '"측정방법": "G"')
for _n190 in ("CPB190", "CPD190"):
    _P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT190}@{_n190}.py").write_text(_vsrc190, encoding="utf-8")
_bad190 = json.loads(json.dumps({**_sc190, "doc_type": DT190}))
_bad190["fields"]["규격"]["attr_name"] = "규격값"
_P.ensure(_FX.FIXTURE_SCHEMAS / f"{DT190}@CPD190.json").write_text(json.dumps(_bad190, ensure_ascii=False), encoding="utf-8")
_h0190 = _hl.sha256(_P.schemas(f"{DT190}.json").read_bytes()).hexdigest()
_g190 = run("generate", DT190, "process", str(_B190), "--variant")
_c190 = run("confirm", f"{DT190}@CPB190", "--by", "시험")
_gd190 = run("generate", DT190, "process", str(_D190), "--variant")
for _n190 in ("CPB190", "CPD190"):                          # 초안 픽스처는 스캔 소재지(mock)이기도 하다 — 확정 뒤 걷는다
    (_FX.FIXTURE_ADAPTERS / f"{DT190}@{_n190}.py").unlink()
(_FX.FIXTURE_SCHEMAS / f"{DT190}@CPD190.json").unlink()
_v190 = [n for n, _ in registry.variants_of(DT190)]
show("B190 ⓐ 변형 등록 — 양식 B로 --variant → 확정 · 스키마 바이트 그대로 · 등록부 그 doc_type에 변형 둘 · 어댑터 자리 "
     "adapters/<dt>@<변형>.py",
     _g190.returncode == 0 and _c190.returncode == 0 and _v190 == [registry.BASE_VARIANT, "CPB190"]
     and _hl.sha256(_P.schemas(f"{DT190}.json").read_bytes()).hexdigest() == _h0190
     and _P.registry(registry.variant_adapter(DT190, "CPB190")).exists(),
     f"rc {_g190.returncode}/{_c190.returncode} · 변형 {_v190}")
_sb190, _sa190 = _IG.select(str(_B190)), _IG.select(str(_A190), doc_type=DT190)
_ing190 = [subprocess.run([sys.executable, str(ROOT / "run.py"), "ingest-file", str(_f190), *_x190, "--allow-mock"],
                          capture_output=True, text=True, cwd=str(ROOT), stdin=subprocess.DEVNULL)
           for _f190, _x190 in ((_A190, ["--doc-type", DT190]), (_B190, []))]
_rec190 = {d: [(r.get("관리항목"), r.get("규격")) for r in
               json.loads(_P.parsed(f"{d}.json").read_text(encoding="utf-8")).get("records") or []]
           for d in ("CPA190", "CPB190") if _P.parsed(f"{d}.json").exists()}
_rt190 = (store.read(store.DOC_REGISTRY, {}).get("CPB190") or {}).get("routing") or {}
show("B190 ⓑ 선택 — --doc-type 없이 B 문서 → 같은 doc_type · 변형 CPB190(문서 대장 routing에도) · A 문서(--doc-type)는 지문이 "
     "기본 변형 · 같은 열의 값이 두 문서에서 같은 attr_name 키(규격)에 실린다",
     _sb190.get("status") == "chosen" and _sb190["doc_type"] == DT190 and _sb190["basis"].get("variant") == "CPB190"
     and _sa190.get("status") == "chosen" and _sa190["basis"].get("variant") == registry.BASE_VARIANT
     and _rt190.get("variant") == "CPB190" and len(_rec190) == 2
     and _rec190["CPA190"] == _rec190["CPB190"] and any(v for _k, v in _rec190["CPA190"]),
     f"B {_sb190.get('status')} {(_sb190.get('basis') or {}).get('variant')} · A {(_sa190.get('basis') or {}).get('variant')} · "
     f"routing {_rt190.get('variant')} · 문서 {sorted(_rec190)} · 인입 rc {[x.returncode for x in _ing190]} "
     f"{(_ing190[-1].stdout + _ing190[-1].stderr)[-1500:] if _ing190[-1].returncode else ''}")
_sc190s = _IG.select(str(_C190))
show("B190 ⓒ 일치 0건 화면 — 가장 가까운 doc_type으로 완성된 --variant 등록 한 줄",
     _sc190s.get("status") == "none" and any(f"python -m cli.register generate {DT190} process {_C190} --variant" in ln
                                            for ln in _sc190s.get("next") or []),
     " | ".join(_sc190s.get("next") or [])[:200])
_tie = [{"doc_type": d, "label": d, "missing": ["x"], "extra": e} for d, e in (("TIEB192", []), ("TIEA192", []),
                                                                         ("FAR192", ["y", "z"]))]
from cli import ingest_select as _IS192                  # noqa: E402 — 선택 칸(일치 0건의 다음 줄)
_tl = [ln for ln in _IS192._variant_next("f.xlsx", _tie) if "generate" in ln]
show("B192 ⓪ 일치 0건의 가장 가까운 doc_type이 동률이면 둘 다(이름순) 완성된 --variant 한 줄씩 · 먼 것은 빠진다",
     [ln.split()[4] for ln in _tl] == ["TIEA192", "TIEB192"], " | ".join(_tl))
show("B190 ⓓ 스키마를 바꿔야 맞는 양식은 「판정 불가」로 멈춘다(쓰기 0 · 변형 그대로) · 지금 등록분(변형 하나)은 다시 등록 없이 "
     "그대로 골린다(선택 근거에 변형 칸 0)",
     _gd190.returncode != 0 and "판정 불가" in (_gd190.stdout + _gd190.stderr)
     and [n for n, _ in registry.variants_of(DT190)] == _v190 and not (REVIEW / f"{DT190}@CPD190" / "schema.json").exists()
     and _s0190.get("status") == "chosen" and "variant" not in (_s0190.get("basis") or {}),
     f"rc {_gd190.returncode} · 지금 등록분 {_s0190.get('status')} {(_s0190.get('basis') or {}).get('variant')}")
# ── B213 양식이 다른 문서 — P21은 변형으로 안내 · 헤더 4갈래 · 이전 확정을 물려받아 잠금 · 새 칸은 더하기만(mock · 창작 표본)
from cli.register import variant as _V213                  # noqa: E402
from cli import ingest_screen as _SCR213, prompt as _PR213  # noqa: E402
from parser.normalizer import _col as _c213                # noqa: E402
_ing213 = lambda f, *x: subprocess.run([sys.executable, str(ROOT / "run.py"), "ingest-file", str(f), *x, "--allow-mock"],  # noqa: E731
                                       capture_output=True, text=True, cwd=str(ROOT), stdin=subprocess.DEVNULL)
_p213 = _ing213(RAW / "CP02_drift.xlsx", "--doc-type", DT190)
_o213 = _p213.stdout + _p213.stderr
_cp213 = _SCR213.fail_block("x.xlsx", "x", _SCR213.fail_rows([{"kind": "adapter_mismatch", "reason": "양식 표류", "detail": {
    "missing": ["a"], "extra": ["b"], "sheet": "S", "header_row": 3}}]), doc_type="cp")
show("B213 ⓐ P21 — 누락 · 잉여 줄 · 등록 표 doc_type은 ▶ 첫 줄 --variant · 둘째 --revise · 내장 doc_type은 지금 줄 그대로",
     "누락 ['관리항목'] · 잉여 ['관리 항목명']" in _o213 and "--revise" in _o213 and re.search(
         rf"▶ 다음 줄:\n\s+같은 종류의 다른 양식이면:\s+python -m cli.register generate {DT190} process \S*CP02_drift.xlsx --variant", _o213)
     and "--variant" not in _cp213 and "양식이 바뀐 거면:" in _cp213 and "누락 ['a'] · 잉여 ['b']" in _cp213, _o213[-700:])
_L213, _M213 = _V213.pairs(registry.at(dict(registry.variants_of(DT190))[registry.BASE_VARIANT]["adapter"]))
_P.ensure(REVIEW / f"{DT190}@P213" / "input_package.json").write_text(json.dumps({"human": {"hint": {"variant": {
    "doc_type": DT190, "inherit": _V213.inherit(DT190)}}}}, ensure_ascii=False), encoding="utf-8")


def _cnt213(labels):
    """창작 양식의 헤더 → 기본 변형의 필드(「관리 항목명」은 관리항목)로 읽는 어댑터 → 4갈래 수(같음 · 바뀜 · 새 · 사라짐 · 충돌)."""
    fld, p = {**_M213, "관리 항목명": "관리항목"}, _d190 / f"f213_{len(labels)}_{labels.index('공정명')}{labels[4]}.py"
    p.write_text(f"ADAPTER = {{'expects': {{'header_labels': {labels!r}, 'columns': "
                 f"{ {fld[h]: _c213(i) for i, h in enumerate(labels, 1) if h in fld}!r}}}}}\n", encoding="utf-8")
    m = _V213.match(f"{DT190}@P213", p)
    return tuple(len(m[k]) for k in ("same", "renamed", "new", "gone", "conflict")), _V213.table(f"{DT190}@P213", m)


_sw213 = _L213[:4] + [_L213[5], _L213[4]] + _L213[6:]
_mix213 = [h if h != "관리항목" else "관리 항목명" for h in _sw213 if h != "대응계획"] + ["비고"]
_n213 = [_cnt213(x) for x in (_sw213, _L213 + ["비고"], [h for h in _L213 if h != "대응계획"], _mix213)]
show("B213 ⓑ 매칭표 — 창작 넷(순서만 · 새 열 · 빠진 열 · 셋 섞임 + 이름 바뀜)의 갈래별 수 · 같은 입력 두 번 같은 표",
     [n for n, _t in _n213] == [(11, 0, 0, 0, 0), (11, 0, 1, 0, 0), (10, 0, 0, 1, 0), (9, 1, 1, 1, 0)]
     and _cnt213(_mix213) == _n213[3] and "관리 항목명 → 관리항목" in _n213[3][1][2], " | ".join(_n213[3][1]))
# ⓓ 물려받기 재료 — 기본 변형 자리의 문답(지금 · stale · 버림)
_P.ensure(REVIEW / DT190 / "state.json").write_text(json.dumps({"samples": [str(_A190)]}), encoding="utf-8")
_P.ensure(REVIEW / DT190 / "input_package.json").write_text(json.dumps({"human": {"hint": {"interview": [
    {"samples": [str(_A190)], "decisions": [{"topic": "관리항목 열", "decision": "entity", "reason": "T213 지금"}]},
    {"samples": ["옛"], "stale": True, "decisions": [{"topic": "x", "decision": "y", "reason": "T213 stale"}]},
    {"samples": ["옛"], "stale": True, "dropped": True, "decisions": [{"topic": "x", "decision": "y", "reason": "T213 버림"}]}]}}},
    ensure_ascii=False), encoding="utf-8")
_e213 = _src190.replace('"process_no": "B",', "")                                            # 물려받은 「공정번호」를 읽지 않는 초안
for _n213 in ("CPE213", "CPE213_rev1", "CPE213_rev2"):                                        # rev1은 자동 재생성 몫
    _P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT190}@{_n213}.py").write_text(_e213, encoding="utf-8")
_ge213 = run("generate", DT190, "process", str(RAW / "CP02_drift.xlsx"), "--variant", "CPE213")
_ri213 = run("review", f"{DT190}@CPE213", "--instruct", "'공정번호'는 이 양식에서 읽지 않는다")
_txt213 = _PR213._render_template(_PR213.generate_template(), json.loads(
    (REVIEW / f"{DT190}@CPE213" / "input_package.json").read_text(encoding="utf-8")))
show("B213 ⓒ 잠금 — 물려받은 헤더를 다른 필드로 읽은 초안은 G4V FAIL(문면) · --instruct로 부른 헤더는 PASS · 표에 이름 바뀜 짝",
     "[FAIL] G4V" in _ge213.stdout and "'공정번호'는 기본·CPB190에서 'process_no'로 확정 — 초안은 '읽지 않음'" in _ge213.stdout
     and "[PASS] G4V" in json.loads((REVIEW / f"{DT190}@CPE213" / "state.json").read_text(encoding="utf-8")).get("harness_out", "")
     and "공정번호→process_no (지시로 바꿈)" in _ri213.stdout and "이름 바뀜 1   관리 항목명 → 관리항목" in _ge213.stdout,
     " | ".join(re.findall(r".*(?:G4V|이름 바뀜|재생성).*", _ge213.stdout + "\n#\n" + _ri213.stdout))[:1500])
show("B213 ⓓ 물려받기 — 기본 변형 자리의 확정 문답이 변형 생성 지시문에 · stale · 버린 문답은 빠진다 · 같은 헤더 대응도",
     "T213 지금" in _txt213 and "T213 stale" not in _txt213 and "T213 버림" not in _txt213 and "`공정명` → `process_ref`" in _txt213
     and "{{변형_물려받기}}" not in _txt213, "")
# ⓔ 칸 더하기 — 새 열 「비고」 창작 + --instruct → 등록 스키마 + 그 칸 · 모든 변형 관문 · 기존 칸 role을 바꾸면 판정 불가
_wb213 = _ox.load_workbook(RAW / "CP01.xlsx")
_wb213.active.cell(3, 12).value = "비고"
_wb213.active.cell(4, 12).value = "창작 비고"
_wb213.save(_d190 / "CPF213.xlsx")
_reg213 = json.loads(_P.schemas(f"{DT190}.json").read_text(encoding="utf-8"))
_add213 = {**_reg213, "fields": {**_reg213["fields"], "비고": {"role": "content", "attach_to_field": "관리항목", "optional": True}}}
_P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT190}@CPF213.py").write_text(_src190, encoding="utf-8")
_P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT190}@CPF213_rev1.py").write_text(_src190.replace('"context": "J",', '"context": "J", "비고": "L",'),
                                                                       encoding="utf-8")
_P.ensure(_FX.FIXTURE_SCHEMAS / f"{DT190}@CPF213_rev1.json").write_text(json.dumps(_add213, ensure_ascii=False), encoding="utf-8")
_gf213 = run("generate", DT190, "process", str(_d190 / "CPF213.xlsx"), "--variant")
_rf213 = run("review", f"{DT190}@CPF213", "--instruct", "'비고'를 content로 더한다")
_cf213 = run("confirm", f"{DT190}@CPF213", "--by", "시험")
_new213 = json.loads(_P.schemas(f"{DT190}.json").read_text(encoding="utf-8"))
_role213 = {**_add213, "fields": {**_add213["fields"], "규격": {**_reg213["fields"]["규격"], "role": "entity"}}}
show("B213 ⓔ 칸 더하기 — 스키마 새 판(기존 칸 같음 · schema_version +1) · 모든 변형 관문 PASS · 이미 넣은 문서 한 줄 · role 바꿈은 판정 불가",
     _cf213.returncode == 0 and "비고 → 읽지 않음" in _gf213.stdout and "이미 넣은 문서는 다시 넣지 않아도 된다" in _cf213.stdout
     and all(_new213["fields"][k] == v for k, v in _reg213["fields"].items()) and "비고" in _new213["fields"]
     and _new213["schema_version"] == int(_reg213.get("schema_version") or 1) + 1
     and _V213.added(_reg213, _role213, [{"by": "사람", "instruction": "'비고'를 더한다"}]) is None,
     (_rf213.stdout + _cf213.stdout + _cf213.stderr)[-900:])
# 충돌 — 같은 헤더를 다른 필드로 확정한 변형을 하나 더 두면(창작) 표에 충돌 · 고르지 않으면 confirm이 멈춘다
_x213 = registry.variant_adapter(DT190, "X213")
_P.ensure(_P.registry(_x213)).write_text(_src190.replace('"설비": "E"', '"설비": "F"').replace('"관리항목": "F"', '"관리항목": "E"'),
                                          encoding="utf-8")
registry.add_variant(DT190, "X213", adapter=_x213, adapter_version="1.0", approved_by="시험", approved_at="2026-11-18T00:00:00+00:00")
_P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT190}@CPG213.py").write_text(_vsrc190, encoding="utf-8")
_gg213 = run("generate", DT190, "process", str(_B190), "--variant", "CPG213")
_cg213 = run("confirm", f"{DT190}@CPG213", "--by", "시험")
show("B213 ⓑ 충돌 — 같은 헤더가 두 변형에서 다른 필드 → 표에 충돌 · 고르지 않으면 confirm 멈춤(등재 0)",
     re.search(r"충돌\s+2 ", _gg213.stdout) and _cg213.returncode != 0 and "헤더 충돌" in _cg213.stdout
     and "CPG213" not in dict(registry.variants_of(DT190)), (_gg213.stdout + _cg213.stdout)[-700:])
for _f213 in [*_FX.FIXTURE_ADAPTERS.glob(f"{DT190}@CP*213*.py"), *_FX.FIXTURE_SCHEMAS.glob(f"{DT190}@CP*213*.json")]:
    _f213.unlink()
# ── B214 시트가 여럿인 문서 — 읽을 시트를 먼저 정하고 그 시트로 형태를 본다(창작: CP01 + 「개정이력」)
from cli import sheet_gate as _SG214                       # noqa: E402
from cli.register import samples as _SM214                 # noqa: E402
from core.state import sheets as _SH214                    # noqa: E402
from parser import form as _F214                           # noqa: E402


def _wb214(name, title=None):
    wb = _ox.load_workbook(RAW / "CP01.xlsx")
    wb.active.title = title or wb.active.title
    wb.active.cell(4, 9).value = f"{wb.active.cell(4, 9).value} ({name})"     # 같은 내용의 다른 문서가 아니게(중복 보류 밖)
    ws = wb.create_sheet("개정이력")
    for r in (["개정", "일자", "내용"], ["R1", "2025-01-01", "초판"], ["R2", "2025-06-01", "측정방법 변경"], ["R3", "2026-01-05", "규격"]):
        ws.append(r)
    wb.save(_d190 / f"{name}.xlsx")
    return _d190 / f"{name}.xlsx"


_R214, _S214, _T214 = _wb214("CPR214"), _wb214("CPS214"), _wb214("CPT214", "CP_2026")
_src214 = _src190.replace(f'"doc_type": {DT190!r}', '"doc_type": "b214cp"').replace('"header_row": 3,', '"header_row": 3, "sheet": "관리계획서",')
_P.ensure(_FX.FIXTURE_ADAPTERS / "b214cp.py").write_text(_src214, encoding="utf-8")
_P.ensure(_FX.FIXTURE_SCHEMAS / "b214cp.json").write_text(json.dumps({**_sc190, "doc_type": "b214cp"}, ensure_ascii=False), encoding="utf-8")
_ga214 = run("generate", "b214cp", "process", str(_R214))
_gb214 = run("generate", "b214cp", "process", str(_R214), "--sheets", "1:read 2:ref")
_st214 = json.loads((REVIEW / "b214cp" / "state.json").read_text(encoding="utf-8"))
_bad214 = _d190 / "b214bad.py"
_bad214.write_text(_src190, encoding="utf-8")
_g4s = _SM214.sheet_check({**_st214, "adapter": str(_bad214)}, {str(_R214): {"관리계획서": "read", "개정이력": "ref"}}, True, "")
show("B214 ⓐ 새 등록 — 관문 제안 1:read 2:ref · 계열 table · 생성 입력에 읽을 시트 사실 · expects.sheet 초안 G4S PASS · 없는 초안 G4S FAIL",
     '--sheets "1:read 2:ref"' in _ga214.stdout + _ga214.stderr and _gb214.returncode == 0
     and "읽을 시트 '관리계획서'" in json.dumps(_st214.get("hint"), ensure_ascii=False) and "[PASS] G4S" in _st214.get("harness_out", "")
     and not _g4s[0] and "[FAIL] G4S" in _g4s[1] and re.search(r"판정 시트 1장[^\n]*관리계획서", _gb214.stdout),
     "".join(l for l in _gb214.stdout.splitlines(True) if "판정" in l)[:400])
_c214 = run("confirm", "b214cp", "--by", "시험")
_judge214, _F214.judge_sheets = _F214.judge_sheets, lambda *_a: (_ for _ in ()).throw(AssertionError("형태 판정 호출"))
try:
    _rb214 = _SG214.suggest_read(_S214, _SG214.rows_of(_S214), "table", _SM214._adapters(DT190))
finally:
    _F214.judge_sheets = _judge214
show("B214 ⓑ --variant(등록된 표 doc_type) — 형태 판정 호출 0 · 제안이 헤더 지문 일치 시트(나머지 지금 규칙)",
     [(r["name"], r["suggest"]) for r in _rb214] == [("관리계획서", "read"), ("개정이력", "ref")], str([(r["name"], r["suggest"]) for r in _rb214]))
_i214 = [_ing213(f, "--doc-type", "b214cp", *x) for f, x in ((_R214, ()), (_T214, ()), (_T214, ("--sheets", "1:read 2:ref")), (_T214, ()))]
_o214 = [x.stdout + x.stderr for x in _i214]
_rec214 = json.loads(_P.parsed("CPT214.json").read_text(encoding="utf-8")).get("records") if _P.parsed("CPT214.json").exists() else []
show("B214 ⓒ 인입 — expects.sheet 시트가 있으면 묻지 않음 · 시트 이름만 다른 문서는 묻고(제안 read) 기록 → 그 시트를 표로 읽음 · 다시 넣으면 기록대로",
     "■ 시트 역할" not in _o214[0] and "[성공]" in _o214[0] and '--sheets "1:read 2:ref"' in _o214[1] and "[성공]" in _o214[2]
     and len(_rec214 or []) > 0 and "기록대로 진행" in _o214[3] and "[성공]" in _o214[3], " ‖ ".join(o[-300:] for o in _o214))
_MX214 = RAW / "MIX01.xlsx"
_m1 = _SG214.one_form(_MX214, {"가격": "read", "사양": "read", "일정": "ref", "도면목록": "ref"}, None)
_m2 = _SG214.one_form(_MX214, {"가격": "read", "일정": "read", "사양": "ref", "도면목록": "ref"}, "table")
show("B214 ⓓ 섞임 — 읽음 시트가 표 + 글이면 멈춤 문면 · 표 계열인데 읽음 시트 둘이면 멈춤",
     "한 doc_type은 한 형태다 — 읽음 시트 가격는 표 · 사양는 글" in (_m1 or {}).get("reason", "") and "읽음 시트가 하나다" in (_m2 or {}).get("reason", ""),
     f"{_m1} · {_m2}")
_rq214 = [(r["name"], r["suggest"]) for r in _SG214.rows_of(RAW / "RFQ01.xlsx")]
_SH214.write("B214OLD", "x.xlsx", {"사양": "prose", "메모": "ref"}, "flag")
show("B214 ⓔⓕ 산문 통합문서 제안 그대로(읽음 제안이 손대지 않는다) · 옛 기록 prose → read · --sheets \"1:prose\"를 받는다",
     [(r["name"], r["suggest"]) for r in _SG214.suggest_read(RAW / "RFQ01.xlsx", _SG214.rows_of(RAW / "RFQ01.xlsx"), None)] == _rq214
     and [s for n, s in _rq214 if s == "read"] and _SH214.read("B214OLD")["sheets"] == {"사양": "read", "메모": "ref"}
     and _F214.parse_sheet_spec("1:prose 2:ref", ["사양", "메모"])[0] == {"사양": "read", "메모": "ref"}, str(_rq214))
for _f214 in (_FX.FIXTURE_ADAPTERS / "b214cp.py", _FX.FIXTURE_SCHEMAS / "b214cp.json"):
    _f214.unlink()
registry.unregister("b214cp")
# ── B215 여러 행 · 병합 헤더 · 열 기억으로 문답 시작 · 문답 화면(창작 — 1행 제목 · 세로 병합 · 가로 묶음 + 3행 하위 글자)
from parser import preflight as _PF215, reader as _RD215, profile as _PR215    # noqa: E402
from cli import interview as _IV215                         # noqa: E402
from cli.register import interview as _RIV215              # noqa: E402
import contextlib                                          # noqa: E402
import io                                                  # noqa: E402


def _mh215(name, groups=(("관리항목", ("항목", "규격", "측정방법")), ("대응", ("조치", "담당"))), top=None, seed=""):
    """창작 다단 헤더 — A 공정번호 · B 공정명 · C 설비(2~3행 세로 병합) · 묶음마다 2행 가로 병합 + 3행 하위 글자 · `top`이면 1행도 묶음."""
    wb = _ox.Workbook()
    ws = wb.active
    ws.title, ws["A1"] = "관리계획서", "창작 관리계획서"
    for c, h in zip("ABC", ("공정번호", "공정명", "설비")):
        ws[f"{c}2"] = h
        ws.merge_cells(f"{c}2:{c}3")
    col = 4
    for g, subs in groups:
        ws.cell(2, col).value = g
        ws.merge_cells(start_row=2, start_column=col, end_row=2, end_column=col + len(subs) - 1)
        for i, s in enumerate(subs):
            ws.cell(3, col + i).value = s
        col += len(subs)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=col - 1) if not top else ws.cell(1, 4).__setattr__("value", top)
    for r in (["OP-10", "노칭", "노칭 프레스", f"버 높이{seed}", "30㎛ 이하", "현미경", "금형 연마", "생산"],
              ["OP-20", "스태킹", "스태커", "적층 정렬도", "±0.2mm", "비전", "정렬 보정", "품질"]):
        ws.append(r)
    wb.save(_d190 / f"{name}.xlsx")
    return _d190 / f"{name}.xlsx"


_m215, _m215b = _mh215("MH215"), _mh215("MH215B", seed=" 2")
_rw = _RD215.read(str(_m215))
_h23 = _PF215.header_labels(_rw, [2, 3], {})
_h3t = _PF215.header_labels(_RD215.read(str(_mh215("MH215T", top="상위"))), [1, 3], {})
_two = _RD215.read(str(_mh215("MH215G", groups=(("관리항목", ("항목", "규격")), ("기준", ("규격", "담당"))))))
_amb = _PF215.resolve_columns(_two, {"header_row": [2, 3], "columns": {"a": "규격", "b": "관리항목 › 규격", "c": "항목"}})
_emp = _PF215.header_labels(_RD215.read(str(_mh215("MH215E", groups=(("관리항목", ("항목", None)),)))), [2, 3], {})
show("B215 ⓐ 헤더 — 범위 [2, 3]이면 합친 이름 여덟 · 세 단은 세 마디 · 하위 글자가 두 묶음이면 ambiguous · 합친 이름 · 한 묶음 글자는 그 열 · "
     "묶음 아래 빈 열은 묶음 이름만",
     _h23 == ["공정번호", "공정명", "설비", "관리항목 › 항목", "관리항목 › 규격", "관리항목 › 측정방법", "대응 › 조치", "대응 › 담당"]
     and "상위 › 관리항목 › 항목" in _h3t and [b["reason"] for b in _amb[1]] == ["ambiguous"]
     and _amb[0]["b"] == "E" and _amb[0]["c"] == "D" and _emp[-1] == "관리항목", f"{_h23} · {_h3t[3:4]} · {_amb} · {_emp}")
_t215 = _PF215.title_row_suspect(_rw, {"header_row": [1, 3]})
show("B215 ⓒ 제목 행 — 범위에 1행을 넣으면 경고 재료(FAIL 아님 · 다음 값 [2, 3]) · [2, 3]이면 없음",
     _t215 == 1 and _PF215.title_row_suspect(_rw, {"header_row": [2, 3]}) is None, str(_t215))
_src215 = re.sub(r'"columns": \{.*?\n        \},', '"columns": {"process_no": "공정번호", "process_ref": "공정명", "설비": "설비", '
                 '"관리항목": "관리항목 › 항목", "규격": "규격", "측정방법": "관리항목 › 측정방법", "대응계획": "대응 › 조치"},',
                 _src190, flags=re.S).replace('"header_row": 3,', '"header_row": [1, 3],').replace('"data_start_row": 4,', "")
_P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT190}@MH215.py").write_text(_src215, encoding="utf-8")
_P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT190}@MH215_rev1.py").write_text(_src215.replace("[1, 3]", "[2, 3]"), encoding="utf-8")
_P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT190}@MH215_rev2.py").write_text(_src215.replace("[1, 3]", "[2, 3]"), encoding="utf-8")
_gm215 = run("generate", DT190, "process", str(_m215), "--variant", "MH215")     # 첫 초안 [1, 3] → G26 자동 재생성 → [2, 3]
run("review", f"{DT190}@MH215", "--instruct", "'설비'는 설비로 읽는다")            # B213 충돌(X213)을 사람이 고른다
_cm215 = run("confirm", f"{DT190}@MH215", "--by", "시험")
_im215 = _ing213(_m215b, "--doc-type", DT190)
_rec215 = (json.loads(_P.parsed("MH215B.json").read_text(encoding="utf-8")).get("records") or []) if _P.parsed("MH215B.json").exists() else []
_ho215 = json.loads((REVIEW / f"{DT190}@MH215" / "state.json").read_text(encoding="utf-8")).get("harness_out", "")
show("B215 ⓒⓓ 관문 — 1행을 넣은 초안은 제목 행 경고(FAIL 아님) · [2, 3] 판은 G24 ~ G26 PASS · 변형 확정 → 같은 꼴 다른 문서 인입 PASS · "
     "데이터 첫 행 = 범위 끝 + 1",
     "⚠ 1행은 제목 행으로 보인다" in _gm215.stdout and "header_row [2, 3]" in _gm215.stdout
     and all(f"[PASS] {g}" in _ho215 for g in ("G24", "G25", "G26")) and "header_row 2~3행" in _ho215
     and _cm215.returncode == 0 and "[성공]" in _im215.stdout and str((_rec215 or [{}])[0].get("source_locator", "")).endswith("R4"),
     str(["⚠ 1행은 제목 행으로 보인다" in _gm215.stdout, "header_row [2, 3]" in _gm215.stdout,
          [f"[PASS] {g}" in _ho215 for g in ("G24", "G25", "G26")], "header_row 2~3행" in _ho215, _cm215.returncode, "[성공]" in _im215.stdout,
          (_rec215 or [{}])[0].get("source_locator")]) + (_gm215.stdout[-300:] + _cm215.stdout[-300:] + _im215.stdout[-300:]))
_mem215 = _RIV215.memory(DT190, [str(_m215b)])
_ans215 = iter(["설비 열은 행마다 맥락이다", "진행"])                 # 고침(B217 ① — 질문은 늘 건너뛴다 · 코드의 어긋남 질문이 더해졌다)
_IV215._ask, _ask0 = (lambda p="", *_a: "" if p.strip().startswith("Q") else next(_ans215)), _IV215._ask
_pkg215 = {"human": {"doc_type": f"{DT190}@IV215", "samples": [str(_m215b)], "hint": ""},
           "system": {"reader_head": [{"head": {}, "열_프로파일": [_PR215.profile(_rw["sheets"][0])]}]}}
with contextlib.redirect_stdout(io.StringIO()) as _buf215:
    try:
        _hist215 = _IV215._interview(_pkg215, memory=_mem215)
    finally:
        _IV215._ask = _ask0
_o215 = _buf215.getvalue()
_r1, _r2 = _o215.split("[라운드 2]")[0], _o215.split("[라운드 2]")[-1]
show("B215 ⓔ 기억 — 첫 라운드 열 표에 승인 작업 자리의 기억 열이 미리 차 있다 · 질문은 기억에 없는 헤더만 · 사람이 고친 열은 ✎ · 기억 표시를 뗀다 · "
     "승인 안 된 작업 자리는 기억 밖",
     # 고침(B217 ① — 질문은 기억에 없는 헤더 + 코드가 판정한 어긋남)
     # 고침(B221 ② — 열 표 · 열 확인 자리는 매칭 표: 기억 열은 「그대로」 · 질문은 코드의 어긋남 · 매칭만)
     re.search(r"설비\s+← 옛 '설비' \(entity\)\s+= C '설비'  그대로", _r1) and all("기억과 어긋남" in q["q"] or q["q"].startswith("[매칭]")
                                                                           for q in _hist215[0]["questions"])
     and not any(m["from"].endswith(("CPE213", "CPD190", "P213")) for m in _mem215["cols"].values()), _r1[-700:])
show("B215 ⓕ 화면 — 이해 요약 열마다 한 줄 · [근거]는 주요 열을 `A 공정번호` 꼴로 · 옛 라운드(문자열)도 확정 요약에 읽힌다",
     re.search(r"\n   A 공정번호: ", _r1) and "[근거] 열 프로파일 — 주요 열" in _r1 and re.search(r"\n     B 공정명: 고유", _r1)
     and _IV215._summarize(_pkg215, [{"round": 1, "understanding": "옛 문자열 이해"}])[0]["decision"].endswith("옛 문자열 이해"), "")
# ── B221 다른 양식 문답 — 살린 열(필드) 기준 매칭(창작 MH221 = MH215에서 '공정명' → '공정 명' · '관리항목 › 측정방법' → '관리항목 › 검사방법'(값도
#    다름) · 읽지 않던 '대응 › 담당' 없음 · 더 살릴 열 '메모' · mock은 열문자로 답한다 — 고치기 전 화면은 커밋 9459ce3의 ⓪ 재현)
print("\n■ B221 다른 양식 문답 — 살린 열 기준 매칭 · 읽지 않음 열 제외 · 열 열쇠는 열문자 · 헤더 행 다시")
_wb221 = _ox.load_workbook(_m215)
(_ws221 := _wb221.active)["B2"] = "공정 명"
_ws221["F3"] = "검사방법"
_ws221.unmerge_cells("G2:H2")
_ws221.delete_cols(8)
_ws221["F4"], _ws221["F5"], _ws221["H2"], _ws221["H4"] = "광학 현미경", "비전 검사", "메모", "창작 메모"   # 다른 말 헤더의 값도 다른 판 · 더 살릴 열
_wb221.save(_d190 / "MH221.xlsx")
_mem221 = _RIV215.memory(DT190, [str(_d190 / "MH221.xlsx")])
_said221 = iter(["비고는 H열 · context는 이 양식에 없음 · 측정방법은 F열 · 새필드는 X열", "진행"])   # 고침(B238 ② — 명령 꼴 → 문장)
_IV215._ask = (lambda p="", *_a: "1" if p.strip().startswith("Q") else next(_said221))
with contextlib.redirect_stdout(io.StringIO()) as _buf221:
    try:
        _hist221 = _IV215._interview({"human": {"doc_type": f"{DT190}@MH221", "samples": [str(_d190 / "MH221.xlsx")], "hint": ""},
                                      "system": {"reader_head": []}}, memory=_mem221)
    finally:
        _IV215._ask = _ask0
_o221 = _buf221.getvalue()
_rows221 = {r["field"]: r for r in _IV215.matching(_mem221, _IV215._mock_match(_mem221["headers"], _mem221))}
_dec221 = [d["decision"] for d in _IV215.match_decisions(_hist221[-1]["match"])]
_q221 = [q for q in _hist221[0]["questions"] if "기억과 어긋남" not in q["q"]]
show("B221 ⓑ ⓒ 매칭 — 읽지 않음 열(대응 › 담당) 질문 · 줄 0 · 같은 헤더 그대로 · 띄어쓰기만 다른 헤더 ✔ · 값이 다른 다른 말 헤더 ? · 필드 질문 0 · "
     "문장 답(비고는 H열 · context 없음 · ?인 측정방법은 F열)이 확정 · 새 필드는 멈춤 줄 · 확정이 「<필드>는 <열문자>열」 결정",
     # 고침(B238 ② — 필드마다 질문(`match_questions`) · 명령 꼴(`match_commands`) 지움: 질문은 어긋남만 · 사람 문장은 `from_answer`로 확정)
     "대응 › 담당" not in _o221 and _rows221["설비"]["how"] == "그대로" and _rows221["process_ref"]["how"] == "✔"
     and _rows221["측정방법"]["how"] == "?" and not _q221
     and "새필드는 X열 — 멈춤: 새 필드는 스키마 개정이다" in _o221 and "--schema-only" in _o221
     and {"process_ref는 B열", "측정방법는 F열", "비고는 H열", "context는 이 양식에 없음"} <= set(_dec221),
     " / ".join(ln.strip() for ln in _o221.splitlines() if "매칭 —" in ln or "←" in ln or "적용" in ln or "멈춤" in ln)[:1500] + f" · 결정 {_dec221}")
show("B221 ⓓ 열쇠 — LLM 후보가 헤더로 와도 열문자로 와도 같은 매칭 표 · 열 확인을 다시 묻는 일 0(열문자 답이 맞춰진다)",
     _IV215.matching(_mem221, [{"field": "측정방법", "column": "관리항목 › 검사방법"}]) == _IV215.matching(_mem221, [{"field": "측정방법", "column": "F"}])
     and _IV215.key("공정 명", _mem221) == "B" and _o221.count("[전송] 문답 라운드 1") == 1, "")
_ws221.insert_rows(1)                                                            # 헤더 행이 기준 양식과 다른 표본(3~4행)
_wb221.save(_d190 / "MH221R.xlsx")
_said221r = iter(["머리글은 3행부터 4행까지", "", "진행"])   # 고침(B239 ② — 꼴 밖 말투도 told로)
_IV215._ask = (lambda p="", *_a: "" if p.strip().startswith("Q") else next(_said221r))
with contextlib.redirect_stdout(io.StringIO()) as _buf221r:
    try:
        _IV215._interview({"human": {"doc_type": f"{DT190}@MH221R", "samples": [str(_d190 / "MH221R.xlsx")], "hint": ""},
                           "system": {"reader_head": []}}, memory=_RIV215.memory(DT190, [str(_d190 / "MH221R.xlsx")]))
    finally:
        _IV215._ask = _ask0
_hd221 = [int(re.search(r"그대로 (\d+)", x).group(1)) for x in _buf221r.getvalue().split("[라운드 ")[1:3]]
show("B221 ⓔ 헤더 행 — 교정 「3~4행」 뒤 다음 라운드의 기억 · 매칭이 그 행으로(그대로 줄이 는다)",
     len(_hd221) == 2 and _hd221[1] > _hd221[0] and "header_row [3, 4] — 근거 '머리글은 3행부터 4행까지' · 사실 ✔" in _buf221r.getvalue(),
     str(_hd221))   # 고침(B239 ② — 헤더 행은 다음 라운드 답의 told를 코드가 대조해 · 정규식 `_hr_of` 지움)

# ── B238 다른 양식 문답 — 읽지 않음 열은 어긋남 0 · 매칭은 표 한 장 · 문장 답(`from_answer`) · 신호 줄(창작 MH238 = MH215에서 읽지 않던
#    '대응 › 담당'을 남기고 빈 칸만(0 → 0.5 · 고유값 2 → 1) · 이어지지 않는 헤더 셋 — 고치기 전 화면은 보고의 ⓪ 재현)
print("\n■ B238 다른 양식 문답 — 읽지 않음 열 어긋남 0 · 필드 질문 0 · 문장 답이 확정 · 이어지는 필드가 적으면 신호 줄")
_wb238 = _ox.load_workbook(_m215)
_ws238 = _wb238.active
_ws238["B2"], _ws238["F3"], _ws238["G3"], _ws238["E3"], _ws238["H5"] = "공정 명", "검사방법", "대처", "기준값", None
_wb238.save(_d190 / "MH238.xlsx")
_mem238 = _RIV215.memory(DT190, [str(_d190 / "MH238.xlsx")])
_s238 = iter(["측정방법은 F열 · 대응계획은 이 양식에 없음", "진행"])
_IV215._ask = (lambda p="", *_a: "" if p.strip().startswith("Q") else next(_s238))
with contextlib.redirect_stdout(io.StringIO()) as _b238:
    try:
        _h238 = _IV215._interview({"human": {"doc_type": f"{DT190}@MH238", "samples": [str(_d190 / "MH238.xlsx")], "hint": ""},
                                   "system": {"reader_head": []}}, memory=_mem238)
    finally:
        _IV215._ask = _ask0
_o238 = _b238.getvalue()
_r2_238 = _o238.split("[라운드 2]")[-1]
show("B238 ⓑ 읽지 않음 — 표본에 있고 빈 칸 · 고유값 수가 바뀐 읽지 않음 열(대응 › 담당) 어긋남 0 · 더 살릴 열 후보 줄에만",
     "대응 › 담당" not in _IV215.mismatches(_mem238) and not any("대응 › 담당" in q["q"] for q in _h238[0]["questions"])
     and "더 살릴 열 후보 1: H 대응 › 담당" in _o238, str([q["q"][:40] for q in _h238[0]["questions"]]))
_d238 = {}
_IV215.answer_matches([{"field": "규격", "column": "E", "why": "", "from_answer": "규격은 E열"}], "측정방법은 F열", _mem238, _d238)
show("B238 ⓒ 문장 답 — 라운드 1 질문 = 어긋남 질문(필드 질문 0) · 교정 문장 하나로 둘째 라운드에 확정 · 없음 · 조각이 답에 없으면 후보 · "
     "교정 뒤 바로 진행이어도 확정 요약이 `enforce`가 읽는 꼴",
     len(_h238[0]["questions"]) == len(_IV215.mismatches(_mem238)) and "교정 예: <필드>는 K열" in _o238
     and re.search(r"측정방법\s+← .*→ F '관리항목 › 검사방법'  확정", _r2_238) and re.search(r"대응계획\s+← .*→ 없음", _r2_238)
     and _h238[-1]["match"].get("대응계획", 0) is None and not _d238
     and {"key": "columns.측정방법", "value": '"F"', "quote": "측정방법은 F열"} in _V213.mock_told(" ".join(d["decision"] for d in _IV215._summarize(
         {}, [{"round": 1, "answers": [], "answer": "교정: 측정방법은 F열"}]))), _r2_238[:900])
_few238 = _IV215.match_lines(_IV215.matching(_mem238, []), _mem238)
show("B238 ⓓ 신호 — 이어지는 필드가 절반 미만이면 머리 아래 신호 줄(--as 다음 줄 · 멈춤 0) · 절반 이상이면 0",
     "이어지는 필드 3/11 — 같은 종류의 다른 양식이 아닐 수 있다" in _few238[1] and "--as <새 이름> --interview" in _few238[1]
     and "이어지는 필드" not in _o238, _few238[1])

_P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT190}@MH221.py").write_text(_src215.replace("[1, 3]", "[2, 3]"), encoding="utf-8")   # 옛 헤더로 읽는 초안
_said221g = iter(["", "측정방법은 F열", "'설비'는 설비로 읽는다", "진행"])   # 고침(B238 ② — 매칭 질문 답 → 교정 문장)
_SC221, _scs = __import__("cli._screen", fromlist=["x"]), None
_scs = (_SC221.ask, _SC221.interactive)
_SC221.ask = lambda p: "1" if p.strip().startswith("Q") else "y" if "[Y" in p else next(_said221g, "진행")
_SC221.interactive = lambda: True
with contextlib.redirect_stdout(io.StringIO()) as _buf221g:
    try:
        Rmain.main(["generate", DT190, "process", str(_d190 / "MH221.xlsx"), "--interview", "--no-basic", "--allow-mock"])
    except SystemExit:
        pass
    finally:
        _SC221.ask, _SC221.interactive = _scs
(_FX.FIXTURE_ADAPTERS / f"{DT190}@MH221.py").unlink()
_cf221 = run("confirm", f"{DT190}@MH221", "--by", "시험")
_ws221.delete_rows(1)
_ws221["D5"] = "적층 정렬도 2"
_wb221.save(_d190 / "MH221B.xlsx")
_in221 = _ing213(_d190 / "MH221B.xlsx", "--doc-type", DT190)
_g221 = _buf221g.getvalue()
show("B221 ⓒ 확정 매칭 → 생성 초안에 코드가 씀(process_ref B · 측정방법 F) → 관문 PASS → confirm → 같은 양식 다른 문서 인입 PASS",
     "columns.process_ref 'B' — 근거 'process_ref는 B열' · 사실 ✔ → 적용('공정명' → 'B')" in _g221   # 고침(B239 ② — 되보임 줄)
     and re.search(r"columns.측정방법 'F' — 근거 '측정방법[은는] F열' · 사실 ✔ → 적용\('관리항목 › 측정방법' → 'F'\)", _g221)   # 고침(B240 — 같은 값이면 앞의 근거)
     and _cf221.returncode == 0 and "[성공]" in _in221.stdout,
     " / ".join(ln.strip() for ln in _g221.splitlines() if "이렇게 읽었다" in ln or "기계 관문(하네스)" in ln) + f" · confirm {_cf221.returncode} "
     + (_cf221.stdout + _cf221.stderr)[-300:] + f" · 인입 {_in221.stdout[-300:]}")

# ── B217 기억은 제안 · 검증은 전 열 · 좌표 빈 칸은 같은 상위 안에서 이어받기(창작 화성형 — 열 위치 다름 · 2 · 3행 병합 헤더)
from kit import run_adapter as _KR217                       # noqa: E402


def _hs217(name, rows):
    """창작 화성형 — A 공정구분 · B 설비 · C 공정명(2~3행 세로 병합) · D:E 관리항목(항목 · 규격) · 공정명은 상위의 첫 행에만."""
    wb = _ox.Workbook()
    (ws := wb.active).title, ws["A1"] = "관리계획서", "창작 화성 관리계획서"
    for c, h in zip("ABC", ("공정구분", "설비", "공정명")):
        ws[f"{c}2"] = h
        ws.merge_cells(f"{c}2:{c}3")
    ws["D2"], ws["D3"], ws["E3"] = "관리항목", "항목", "규격"
    ws.merge_cells("D2:E2")
    [ws.append(r) for r in rows]
    wb.save(_d190 / f"{name}.xlsx")
    return _d190 / f"{name}.xlsx"


_HS = [["노칭", "프레스", "노칭 타발", "버 높이", "30㎛"], ["노칭", "프레스 2", "", "정렬도", "0.2mm"],
       ["스태킹", "스태커", "적층", "정렬", "0.2mm"], ["스태킹", "스태커 2", "", "장력", "30N"]]
_h217 = _hs217("HS217", _HS)
_x217 = _hs217("HS217X", _HS[:2] + [["스태킹", "스태커", "", "정렬", "0.2mm"]] + _HS[3:])      # 스태킹 첫 행부터 빈 묶음
_cols217 = '{"process_group": "A", "설비": "B", "process_ref": "C", "관리항목": "D", "규격": "E"}'
_a217 = (re.sub(r'"columns": \{.*?\n        \},', f'"columns": {_cols217},', _src190, flags=re.S)
         .replace('"header_row": 3,', '"header_row": [2, 3],').replace('"data_start_row": 4,', '"data_start_row": 4, "fill_down": '
                                                                          '{"fields": ["process_ref"], "scope": ["process_group"]},')
         .replace('"multi_value_fields": ["설비", "관리항목"]', '"multi_value_fields": []')
         .replace('marks={exp["ditto_mark"]})', 'marks={exp["ditto_mark"]}, blank=exp["fill_down"]["fields"], scope=exp["fill_down"]["scope"])'))
_a217 = re.sub(r'"header_labels": \[.*?\],', f'"header_labels": {json.dumps(_PF215.header_labels(_RD215.read(str(_h217)), [2, 3], {}), ensure_ascii=False)},',
               _a217, flags=re.S)
_up217 = _a217.replace('"required": ["process_ref", "설비", "관리항목"]', '"required": ["설비", "관리항목"]').replace(
    '"fields": ["process_ref"]', '"fields": []')                                                     # 사람이 「상위로 붙임」을 고른 판
with contextlib.redirect_stdout(io.StringIO()):                                                   # 킷의 로드 줄은 이 스위트의 어서션이 아니다
    _mf, _mu = [_KR217.load_adapter((_TMP / n).write_text(s, encoding="utf-8") and _TMP / n) for n, s in (("a217.py", _a217), ("u217.py", _up217))]
from parser import pipeline as _PL217                       # noqa: E402
_px = lambda m, f: _PL217.parse(m, f.stem, str(f), closed_list=[])                                # noqa: E731
_b217, _f217, _x217r, _u217 = _px(_mu, _h217), _px(_mf, _h217), _px(_mf, _x217), _px(_mu, _x217)
_ref = lambda r: [(x.get("process_group"), x.get("process_ref")) for x in (r.envelope or {}).get("records") or []]                 # noqa: E731
show("B217 ⓑ 이어받기 — 빈 칸 행의 공정명이 같은 상위의 위 행 값 · 상위가 바뀐 첫 행은 이어받지 않는다(필수면 문서 실패) · 처분 없이는 그대로",
     _ref(_b217)[:3] == [("노칭", "노칭 타발"), ("노칭", ""), ("스태킹", "적층")]
     and _ref(_f217) == [("노칭", "노칭 타발"), ("노칭", "노칭 타발"), ("스태킹", "적층"), ("스태킹", "적층")]
     and not _x217r.ok and "process_ref" in json.dumps(_x217r.failures, ensure_ascii=False),
     f"전 {_ref(_b217)} · 뒤 {_ref(_f217)} · 첫 행부터 빈 묶음 {[f['reason'][:60] for f in _x217r.failures]}")
_mem217 = _RIV215.memory(DT190, [str(_h217)])
_calls217, _round0 = [], _IV215._interview_round


def _drop217(pkg, history, context=None, memory=None, retry=None):       # 열 확인에서 '설비'를 늘 빠뜨리는 판
    _calls217.append(retry)
    out = _round0(pkg, history, context, memory, retry)
    return {**out, "checks": [c for c in out.get("checks") or [] if c["column"] not in ("설비", "B")]}   # 고침(B221 ③ — 열문자 답)


_ans217 = iter(["1", "진행"])
_IV215._ask, _IV215._interview_round = (lambda *_a: next(_ans217)), _drop217
with contextlib.redirect_stdout(io.StringIO()) as _buf217:
    try:
        _hist217 = _IV215._interview({"human": {"doc_type": f"{DT190}@HS217", "samples": [str(_h217)], "hint": ""},
                                      "system": {"reader_head": [{"head": {}, "열_프로파일": [_PR215.profile(_RD215.read(str(_h217))["sheets"][0])]}]}},
                                     memory=_mem217)
    finally:
        _IV215._ask, _IV215._interview_round = _ask0, _round0
_o217 = _buf217.getvalue()
_q217 = next((q for q in _hist217[0]["questions"] if q["q"].startswith("'공정명'")), {"q": "", "options": [""]})
show("B217 ⓐ 문답 — 첫 라운드 열마다 기억 · 관찰 · 공정명에 ⚠(빈 칸 비율 수) · 코드가 만든 질문(이어받기 제안) · 열 확인이 빠지면 한 번 다시 묻고 "
     "「확인 없음」",
     # 고침(B221 ② — 열 확인 줄은 매칭 표로: 어긋남은 코드의 질문 · 다시 묻기는 열문자 열쇠로)
     "매칭 — 필드" in _o217 and "anchor 열에 빈 칸이 생겼다" in _q217["q"] and _q217["options"][0] == "이어받기 (제안)"
     and "'공정구분' 안" in _q217["q"] and _calls217[:2] == [None, _calls217[1]] and _calls217[1] and "설비" in _calls217[1],
     _o217[:1500])

# ── B219 등록 화면을 doc_type 이름 하나로(mock · 창작 — 등록된 표 doc_type b190cp와 그 변형)
from cli.register import confirm as _CF219, generate as _GN219, variant as _V219   # noqa: E402
from cli import _screen as _SC219                          # noqa: E402
_q219, _an219, _it219 = [], _SC219.answer, _SC219.interactive
_SC219.answer, _SC219.interactive = (lambda p, k="text", **_k: (_q219.append(p), "" if k == "text" else False)[1]), (lambda: True)
try:
    _same219 = _GN219._by_headers(DT190, "process", [str(_m215)])                    # 변형 MH215와 헤더가 같다 — n이면 세 길
    _new219 = _GN219._by_headers(DT190, "process", [str(_h217)])                     # 다르다 — 엔터면 첫 표본 이름
    _two219 = ""
    _GN219._by_headers(DT190, "process", [str(RAW / "CP01.xlsx")])                   # 기본 · X213(B213 시험)이 같은 헤더
except SystemExit as _e:
    _two219 = str(_e)
finally:
    _SC219.answer, _SC219.interactive = _an219, _it219
_ni219 = run("generate", DT190, "process", str(_h217))
show("B219 ⓐ generate — 같은 헤더는 새 판 물음 · 다른 헤더는 새 변형 물음(다른 헤더 수 · 기본 이름) · 둘과 일치는 멈춤 · 비대화형은 판단이 첫 줄",
     "이미 있는 양식 'MH215'과 헤더가 같다 — 그 새 판으로 고친다 [Y/n]" in _q219[0] and _same219 == (False, None)
     and re.search(r"새 양식이다 — 가장 가까운 '.+'과 다른 헤더 \d+\(.+\) · 변형으로 만든다 · 이름 \[엔터=HS217\]", _q219[1])
     and _new219 == (False, "HS217") and "같은 양식이 둘로 등록됐다" in _two219
     and (_ni219.stdout + _ni219.stderr).lstrip().startswith("[생성] 새 양식이다") and "--variant HS217" in _ni219.stdout + _ni219.stderr,
     f"{_q219} · {_same219} · {_new219} · {_two219[:80]} · {(_ni219.stdout + _ni219.stderr)[:200]}")
_st219 = run("status", DT190)
show("B219 ⓑ status — 한 화면: 기본 · 변형 · 작업 중 줄 · 기본과 다른 헤더 · 다음 줄",
     re.search(rf"\n{DT190} — 스키마 .* · 어댑터 \d+ · 작업 중 \d+", _st219.stdout) and re.search(r"\n  기본\s+등록됨\s+관문 PASS", _st219.stdout)
     and re.search(r"\n  MH215\s+등록됨 .*기본과 다른 헤더 \d+: ", _st219.stdout) and re.search(r"\n  \S+\s+작업 중  관문 ", _st219.stdout)
     and f"python -m cli.register confirm {DT190} " in _st219.stdout, " / ".join(_st219.stdout.splitlines()[-12:])[:900])
_got219, _cc219, _sp219 = [], _CF219.cmd_confirm, _V219.spots
_CF219.cmd_confirm = lambda dt, by: (_got219.append(dt), 0)[1]
with contextlib.redirect_stdout(io.StringIO()) as _b219:
    try:
        _many219 = _CF219.cmd_confirm_named(DT190, "시험")                            # 작업 중이 여럿 — 목록 · 멈춤
        _V219.spots = lambda dt: [{"name": "HS219", "work": f"{DT190}@HS219", "busy": True, "st": {}}]
        [_CF219.cmd_confirm_named(*x) for x in ((DT190, "시험"), (f"{DT190}@MH215", "시험"), (DT190, "시험", "MH215"))]
    finally:
        _CF219.cmd_confirm, _V219.spots = _cc219, _sp219
show("B219 ⓒ confirm — 작업 중 여럿 → 목록 멈춤 · 하나 → 그것(첫 줄에 무엇을) · `@` 표기 · `--variant` 둘 다",
     _many219 == 1 and "작업 중 자리" in _b219.getvalue() and f"confirm {DT190} --variant " in _b219.getvalue()
     and "■ 변형 'HS219' 확정" in _b219.getvalue() and _got219 == [f"{DT190}@HS219", f"{DT190}@MH215", f"{DT190}@MH215"],
     f"{_got219} · {_b219.getvalue()[:300]}")
_P.ensure(REVIEW / f"{DT190}@유령219" / "approval.json").write_text("{}", encoding="utf-8")   # 등록부에 없는 변형 이름(창작)
_ls219 = run("list")
(REVIEW / f"{DT190}@유령219" / "approval.json").unlink()
(REVIEW / f"{DT190}@유령219").rmdir()
show("B219 ⓓ list — 변형 줄 · 작업 중 줄 · 확정한 변형에 거짓 「등록부 누락」 0 · 진짜 누락(등록부에 없는 변형)은 뜬다",
     re.search(r"\n      변형 MH215\s+adapter ✓ · 승인=", _ls219.stdout) and "      작업 중 " in _ls219.stdout
     and f"'{DT190}@MH215'" not in _ls219.stdout and f"누락(옮기다 빠짐) — 변형 '{DT190}@유령219'" in _ls219.stdout,
     " / ".join(ln for ln in _ls219.stdout.splitlines() if DT190 in ln or "변형" in ln or "작업 중" in ln)[:700])
for _f215 in _FX.FIXTURE_ADAPTERS.glob(f"{DT190}@MH215*.py"):
    _f215.unlink()
registry.unregister(DT190)                                 # 다른 구획의 지문 대조에 끼지 않게(어댑터 · 변형 · 스키마를 함께 걷는다)
_P.ensure(_P.adapters("b217cp.py")).write_text(_up217.replace(repr(DT190), "'b217cp'"), encoding="utf-8")   # 「상위로 붙임」 판의 등록(창작)
_P.ensure(_P.schemas("b217cp.json")).write_text(json.dumps({**_sc190, "doc_type": "b217cp"}, ensure_ascii=False), encoding="utf-8")
registry.register("b217cp", layer=_sc190.get("layer") or "process", adapter="adapters/b217cp.py", schema="schemas/b217cp.json",
                  adapter_version="1.0", approved_by="시험", approved_at="2026-11-19T00:00:00+00:00")
_i217 = _ing213(_x217, "--doc-type", "b217cp")
_s217 = subprocess.run([sys.executable, str(ROOT / "run.py"), "show", "report", "HS217X"], capture_output=True, text=True, cwd=str(ROOT),
                       stdin=subprocess.DEVNULL)
registry.unregister("b217cp")
import gate_checks as _GC217, gate_tables as _GB217        # noqa: E402 — 킷 자리(p3_common)
from parser import tagger as _TG217                        # noqa: E402
_GB217.CLOSED_LIST, _cc217 = str(_TG217.snapshot_path()), _GB217.COORD_CATEGORY
from core.state import bootstrap as _BS217                 # noqa: E402
_GB217.COORD_CATEGORY = _BS217.COORD_CATEGORY             # 킷 관문이 받는 둘(목록 자리 · 좌표 카테고리)
with contextlib.redirect_stdout(io.StringIO()) as _g217:
    _GC217.check_anchor_columns({}, {"x": {"role": "anchor"}}, [{"x": "노칭\u200b"}, {"x": "없는 공정"}, {"x": "노칭\u200b"}])
_GB217.CLOSED_LIST, _GB217.COORD_CATEGORY = None, _cc217
_o217g = _g217.getvalue()
show("B217 ⓓ G4K — 목록 밖 창작(폭 없는 공백 낀 값) → 빗나간 값 repr 앞 3 · 대조 목록 자리 · 시각 · 노드 수 · 그 목록 이름 앞 5",
     "[FAIL] G4K" in _o217g and "빗나간 값 '노칭\\u200b', '없는 공정'" in _o217g and f"대조 목록 {_TG217.snapshot_path()}(20" in _o217g
     and re.search(r"노드 \d+ — \S", _o217g), _o217g[-400:])
from cli import _screen as _SC217                         # noqa: E402
_kp217, _ans0, _SC217.answer = [], _SC217.answer, (lambda p, *a, **k: (_kp217.append(p), True)[1])
_RIV215._keep_prior([{"at": "2026-11-19T00:00:00", "samples": [], "rounds": [{}, {}]}])
_SC217.answer = _ans0
_dash217 = run("generate", "b217x", "process", "—interview")
_env217 = {k: v for k, v in _os.environ.items() if k != "USE_MOCK"}
_oh217 = [subprocess.run([sys.executable, str(ROOT / "run.py"), "show", "knobs"], capture_output=True, text=True, cwd=str(ROOT),
                         stdin=subprocess.DEVNULL, env={**_env217, "ONTO_HOME": str(_TMP), **x}) for x in ({}, {"USE_MOCK": "1"})]
show("B217 ⓔ 작은 셋 — 이어갈까 문면(넣을까 · n이면 무엇이 되나) · `—interview`는 대시 문면으로 멈춤 · ONTO_HOME만 있고 llm.json 없으면 멈춤 · "
     "USE_MOCK=1 명시면 그대로",
     "이번 생성에 넣을까? [Y 넣고 진행 / n 빼고 진행 — 지우지 않음 · 열 기억(열 표)은 그대로]" in (_kp217 or [""])[0]
     and "대시가 바뀌었다 — `--interview`" in (_dash217.stdout + _dash217.stderr)
     and _oh217[0].returncode != 0 and "llm.json이 없다" in _oh217[0].stdout + _oh217[0].stderr
     and _oh217[1].returncode == 0 and "llm.json이 없다" not in _oh217[1].stdout + _oh217[1].stderr,
     f"{_kp217[:1]} · {(_dash217.stdout + _dash217.stderr)[-160:]} · {[(x.returncode, (x.stdout + x.stderr)[-120:]) for x in _oh217]}")
show("B217 ⓒ 상위로 — 사람이 고른 판: 파싱 보고 · 인입 [5/7] 끝 · show report에 `좌표 상위로 붙음 n행` 줄",
     [tuple(x) for x in (_u217.report.get("normalizer") or {}).get("coord_up") or []] == [("노칭", 1), ("스태킹", 2)]
     and "좌표 상위로 붙음 3행 — process_ref 빔(노칭 1행 → 노칭(sub) · 스태킹 2행 → 스태킹(sub)에 붙었다)" in _i217.stdout and "좌표 상위로 붙음 3행" in _s217.stdout,
     f"{(_u217.report.get('normalizer') or {}).get('coord_up')} · " + " / ".join(ln.strip() for ln in (_i217.stdout + _s217.stdout).splitlines()
                                                                          if "상위로 붙음" in ln)[:300] + " ‖ 보고 " + (_s217.stdout + _s217.stderr)[:800])

# ── B220 ⓪ 다른 양식 등록 끝까지(창작 조립형 기본 b220cp · 화성형 — 1행 제목 · 2~3행 병합 헤더 · 좌표 열 이동 · 이름 바뀐 열 · 기본에만 있는 열 ·
#    화성에만 있는 안 읽는 열 · 공정명 빈 칸) — 옵션 없는 generate --interview → 새 양식 · 변형 → status PASS → confirm → 인입 둘
print("\n■ B220 ⓪ 다른 양식 등록 끝까지 — mock 문답 · mock 초안(header_row 1 · 공정구분을 상위로 읽는 판)")
DT220, _d220 = "b220cp", _TMP / "b220"
_d220.mkdir()
_base220 = (_FX.ADAPTERS / "cp.py").read_text(encoding="utf-8").replace('"doc_type": "cp"', f'"doc_type": {DT220!r}')
_P.ensure(_P.adapters(f"{DT220}.py")).write_text(_base220, encoding="utf-8")
_sc220 = {**_sc190, "doc_type": DT220, "unmappable": [{"field": "개정일", "kind": "excluded", "reason": "관리 정보(창작)"}]}
_P.ensure(_P.schemas(f"{DT220}.json")).write_text(json.dumps(_sc220, ensure_ascii=False, indent=2), encoding="utf-8")
registry.register(DT220, layer="process", adapter=f"adapters/{DT220}.py", schema=f"schemas/{DT220}.json", adapter_version="1.0",
                  approved_by="시험", approved_at="2026-11-30T00:00:00+00:00")


def _hs220(name, rows, heads=("공정구분", "LV3", "공정명", "설비", "관리 항목명", "규격", "측정방법", "비고")):
    wb = _ox.Workbook()
    (ws := wb.active).title, ws["A1"] = "관리계획서", "창작 화성 관리계획서"
    for i, h in enumerate(heads, 1):
        ws[f"{_c213(i)}2"] = h
        ws.merge_cells(f"{_c213(i)}2:{_c213(i)}3")
    [ws.cell(i, j, v) for i, r in enumerate(rows, 4) for j, v in enumerate(r, 1)]   # 병합 칸은 max_row에 들지 않는다 — 4행부터
    wb.save(_d220 / f"{name}.xlsx")
    return _d220 / f"{name}.xlsx"


_h220 = _hs220("HS220", [["화성", "조립", "노칭", "노칭 프레스", "노칭 정밀도", "±0.1mm", "비전 측정기", "창작 비고"],
                         ["화성", "조립", "", "노칭 프레스", "버 높이", "30㎛", "현미경", ""],
                         ["화성", "조립", "스태킹", "스태커", "적층 정렬도", "±0.2mm", "인라인 비전", ""]])
_cols220 = '{"process_group": "A", "process_ref": "C", "설비": "D", "관리항목": "E", "규격": "F", "측정방법": "G"}'
_a220 = (re.sub(r'"columns": \{.*?\n        \},', f'"columns": {_cols220},', _base220, flags=re.S)
         .replace('"header_row": 3,', '"header_row": 1,').replace('"data_start_row": 4,', '"data_start_row": 2, "fill_down": '
                                                                    '{"fields": ["process_ref"], "scope": ["process_group"]},')
         .replace('"multi_value_fields": ["설비", "관리항목"]', '"multi_value_fields": []')
         .replace('marks={exp["ditto_mark"]})', 'marks={exp["ditto_mark"]}, blank=exp["fill_down"]["fields"], scope=exp["fill_down"]["scope"])'))
_P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT220}@HS220.py").write_text(_a220, encoding="utf-8")
_P.ensure(_FX.FIXTURE_SCHEMAS / f"{DT220}@HS220.json").write_text(json.dumps({**_sc220, "unmappable": [
    {"field": "공정구분", "kind": "excluded", "reason": "이 양식은 대분류 — 상위는 LV3"}, {"field": "비고", "kind": "excluded", "reason": "메모"}]},
    ensure_ascii=False), encoding="utf-8")
from cli import _screen as _SC220                           # noqa: E402
from cli.register import variant as _V220                  # noqa: E402
_q220, _said220 = [], iter(["", "process_group은 'LV3' · 헤더는 2~3행", "진행"])


def _ask220(prompt):
    _q220.append(prompt)
    if "[Y/n]" in prompt or "[y/N]" in prompt:
        return "y"
    nx = next(_said220, None)
    if nx is None:
        raise EOFError
    return nx


_a0220, _i0220 = _SC220.ask, _SC220.interactive
_SC220.ask, _SC220.interactive = _ask220, (lambda: True)
with contextlib.redirect_stdout(io.StringIO()) as _b220:
    try:
        _rc220 = Rmain.main(["generate", DT220, "process", str(_h220), "--interview", "--no-basic", "--allow-mock"])
    except SystemExit as e:
        _rc220 = e.code
    finally:
        _SC220.ask, _SC220.interactive = _a0220, _i0220
_g220 = _b220.getvalue()
_W220 = f"{DT220}@HS220"
_sp220 = REVIEW / _W220 / "state.json"
_hst220 = json.loads(_sp220.read_text(encoding="utf-8"))
_sp220.write_text(json.dumps({**_hst220, "view_gate": "FAIL"}, ensure_ascii=False), encoding="utf-8")     # ⓕ 뷰 FAIL인 판
with contextlib.redirect_stdout(io.StringIO()) as _b220f:
    _rf220 = Rview.cmd_status(_W220)
_sp220.write_text(json.dumps(_hst220, ensure_ascii=False), encoding="utf-8")
with contextlib.redirect_stdout(io.StringIO()) as _b220s:
    _rs220 = Rview.cmd_status(_W220)
_cf220 = run("confirm", DT220, "--by", "시험")
for _x in (_FX.FIXTURE_ADAPTERS / f"{DT220}@HS220.py", _FX.FIXTURE_SCHEMAS / f"{DT220}@HS220.json"):
    _x.unlink()
_A220 = _d220 / "CPA220.xlsx"
shutil.copy2(RAW / "CP01.xlsx", _A220)
_in220 = [_ing213(f, "--doc-type", DT220) for f in (_h220, _A220)]
_rec220 = json.loads(_P.parsed("HS220.json").read_text(encoding="utf-8")).get("records") if _P.parsed("HS220.json").exists() else []
_st220 = (store.read(store.DOC_REGISTRY, {}).get("CPA220") or {}).get("routing") or {}
_line220 = lambda t, k: next((ln.strip() for ln in t.splitlines() if k in ln), "")                     # noqa: E731
show("B220 ⓐ ⓪ 끝까지 — 「새 양식 · 변형」 → 고침 줄 header_row [2, 3] · process_group 'LV3' → G4V PASS + 옮김 → status PASS → confirm "
     "「변형 'HS220' 확정」 → 화성형 인입(좌표 맞음 · 이어받기 · 상위로 붙음 0) · 조립형 인입은 기본 변형 그대로",
     "새 양식이다" in " ".join(_q220) and re.search(r"header_row \[2, 3\] — 근거 '[^']*' · 사실 ✔ → 적용\(1 → \[2, 3\]\)", _g220)   # 고침(B239 ②)
     and "columns.process_group 'LV3' — 근거 \"process_group은 'LV3'\" · 사실 ✔ → 적용('A' → 'LV3')" in _g220 and "[PASS] G4V" in _hst220.get("harness_out", "")
     and "'공정구분' 이 양식에서 읽지 않음 · process_group는 'LV3'로 옮김" in _g220
     and "■ 기계 관문 PASS" in _b220s.getvalue() and _cf220.returncode == 0 and "변형 'HS220' 확정" in _cf220.stdout
     and [x.returncode for x in _in220] == [0, 0] and [(r.get("process_group"), r.get("process_ref")) for r in _rec220]
     == [("조립", "노칭"), ("조립", "노칭"), ("조립", "스태킹")] and not re.search(r"상위로 붙음 [1-9]", _in220[0].stdout)
     and _st220.get("variant") in (None, registry.BASE_VARIANT),
     " / ".join(ln.strip() for ln in _g220.splitlines() if "이렇게 읽었다" in ln) + " / "
     + " / ".join(_line220(_hst220.get("harness_out", ""), k) for k in ("G4V", "G4G", "없는 필드")) + f" · rc {_rc220} · status "
     + _line220(_b220s.getvalue(), "■") + f" · confirm {_cf220.returncode} {_line220(_cf220.stdout + _cf220.stderr, '■')} · 인입 "
     + str([(x.returncode, (x.stdout + x.stderr)[-300:] if x.returncode else "") for x in _in220])
     + f" · 기록 {[(r.get('process_group'), r.get('process_ref')) for r in _rec220]} · 기본 {_st220} · 붙음 {_line220(_in220[0].stdout, '상위로')}")
_reg220 = (store.read(store.DOC_TYPES, {}).get(DT220) or {}).get("variants", {}).get("HS220") or {}
show("B220 ⓑ G4G — 화성형은 「없는 필드 1 — 비어 들어온다」 · G4G FAIL 0(기본 첫 등록의 대장 빠짐 FAIL은 test_p3_flow G4G 그대로)",
     "없는 필드 1 — 비어 들어온다(이 양식에 열이 없다): 대응계획" in _hst220.get("harness_out", "")
     and "[PASS] G4G" in _hst220.get("harness_out", ""), _line220(_hst220.get("harness_out", ""), "G4G"))
_orp220 = [_V220.orphans(_W220, _hst220)]
_V220._keep(_W220, "unmappable", [{"field": "공정구분", "kind": "excluded", "reason": "대분류"}])       # 「비고」를 빠뜨린 판
_orp220.append([u["field"] for u in _V220.orphans(_W220, _hst220)])
show("B220 ⓒ 안 읽은 열 — 관문 · 뷰 · status가 한 함수(variant.orphans) · 화성에만 있는 「비고」는 변형 제외 목록에서 PASS(확정이 등록부 그 변형에) · "
     "빠뜨린 열은 orphan",
     _orp220 == [[], ["비고"]] and [u["field"] for u in _reg220.get("unmappable") or []] == ["공정구분", "비고"], f"{_orp220} · 등록부 {_reg220.get('unmappable')}")
_P.ensure(REVIEW / f"{DT220}@NODEC" / "input_package.json").write_text(json.dumps({"human": {"hint": {"variant": {
    "doc_type": DT220, "name": "NODEC", "inherit": _V220.inherit(DT220)}}}}, ensure_ascii=False), encoding="utf-8")
_ok220, _lk220 = _V220.lock(f"{DT220}@NODEC", _hst220, True, "")
show("B220 ⓓ 옮김 — 결정이 없는 자리에서는 G4V FAIL(문면 「문답에서 정하거나 --instruct로」) · ⓔ 꼴을 못 읽는 결정이면 고침 0",
     not _ok220 and "'공정구분'는" in _lk220 and "문답에서 정하거나 --instruct로" in _lk220 and _V220.enforce(f"{DT220}@NODEC", _hst220) == [],
     _lk220.strip()[-300:])
show("B220 ⓕ 안내 — 뷰 FAIL인 판의 status는 confirm 안내 0(FAIL 줄 + 고칠 다음 줄)",
     _rf220 == 1 and "confirm" not in _b220f.getvalue() and "뷰 판정 FAIL" in _b220f.getvalue(),
     f"rc {_rf220} · " + " / ".join(ln.strip() for ln in _b220f.getvalue().splitlines() if "confirm" in ln or "뷰 판정" in ln or "■" in ln))
_sch220 = _P.schemas(f"{DT220}.json")
_na220 = _d220 / "noattach220.py"
_na220.write_text(registry.at(registry.variant_adapter(DT220, "HS220")).read_text(encoding="utf-8")
                  + '\nADAPTER["expects"]["columns"].pop("관리항목", None)\n', encoding="utf-8")
_hk220 = [Rgate.harness(a, _sch220, [str(_h220)], doc_type=f"{DT220}@G4P")[1] for a in (_na220, registry.at(registry.variant_adapter(DT220, "HS220")))]
show("B220 ⓕ' 양식 기준 부착 — 대상 개체(관리항목)를 읽지 않는 창작 판 → G4P FAIL 문면 · 서지 않는 관계 줄 · 읽는 판 → PASS · ⓪ 인입 보류 0",
     "[FAIL] G4P" in _hk220[0] and "'규격'는 '관리항목'에 붙는데 이 양식은 '관리항목'을 읽지 않는다" in _hk220[0]
     and "관계 1은 이 양식에서 서지 않는다 — 설비 has_property 관리항목" in _hk220[0] and "[PASS] G4P" in _hk220[1]
     and not [q for q in store.read(store.QUEUE, []) or [] if q.get("kind") in ("orphan_attach", "orphan_anchor")
              and "HS220" in json.dumps(q, ensure_ascii=False)],
     " / ".join(_line220(t, k) for t in _hk220 for k in ("G4P", "관계 ")))


# ── B239 사람 지시 · 헤더 범위 — 코드 사실 → LLM 해석(told · 근거 조각) → 코드 대조 → 되보임 → 적용(창작 표본: 1행 제목 · 2~3행 빈 행 ·
#    헤더 4~6행(A 세로 병합 · B 4~5행 · C~D 4행 가로 병합 + 5행) · 7행 빈 행 · 8행부터 데이터)
print("\n■ B239 사람 지시는 told로 · 헤더 범위 후보는 코드가 사실에서")
DT239, _d239 = "b239cp", _TMP / "b239"
_d239.mkdir()
_wb239 = _ox.Workbook()
(_ws239 := _wb239.active).title = "관리계획서"
_ws239["A1"] = "창작 관리계획서 B239"
_ws239.merge_cells("A1:F1")
for _c, _v in {"A4": "공정명", "B4": "설비", "B5": "설비명", "C4": "현재 관리", "C5": "예방", "D5": "검출", "E4": "규격", "F4": "대응", "F5": "계획"}.items():
    _ws239[_c] = _v
for _m in ("A4:A6", "C4:D4", "E4:E6"):
    _ws239.merge_cells(_m)
for _i, _r in enumerate([["노칭", "노칭 프레스", "버 높이", "현미경", "30㎛", "연마"], ["스태킹", "스태커", "정렬도", "비전", "±0.2", "보정"],
                         ["노칭", "금형", "마모", "육안", "—", "교체"]], 8):
    [_ws239.cell(_i, _j, _v) for _j, _v in enumerate(_r, 1)]
_wb239.save(_d239 / "B239.xlsx")
_a239 = (re.sub(r'"columns": \{.*?\n        \},', '"columns": {"process_ref": "A", "설비": "B", "관리항목": "C", "측정방법": "D", "규격": "E", '
                 '"대응계획": "F"},', (_FX.ADAPTERS / "cp.py").read_text(encoding="utf-8"), flags=re.S).replace('"doc_type": "cp"', f'"doc_type": {DT239!r}')
         .replace('"header_row": 3,', '"header_row": 7,').replace('"data_start_row": 4,', '"data_start_row": 8, "fill_down": {"fields": ["process_ref"], '
                                                                    '"scope": []},')
         .replace('marks={exp["ditto_mark"]})', 'marks={exp["ditto_mark"]}, blank=exp["fill_down"]["fields"], scope=exp["fill_down"]["scope"])'))
for _n in ("", "_rev1", "_rev2", "_rev3"):
    _P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT239}{_n}.py").write_text(_a239, encoding="utf-8")
    _P.ensure(_FX.FIXTURE_SCHEMAS / f"{DT239}{_n}.json").write_text(json.dumps({**_sc190, "doc_type": DT239}, ensure_ascii=False), encoding="utf-8")
_P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT239}_rev1.py").write_text(_a239.replace('"header_row": 7,', '"header_row": [4, 6],'), encoding="utf-8")  # 문면을 따른 판
_g239 = run("generate", DT239, "process", str(_d239 / "B239.xlsx"))
_st239 = json.loads((REVIEW / DT239 / "state.json").read_text(encoding="utf-8"))
_rf239 = json.loads((REVIEW / DT239 / "input_package.json").read_text(encoding="utf-8"))["system"]["reader_head"][0]["열_프로파일"][0]["행_사실"]
_raw239, _exp239 = _RD215.read(str(_d239 / "B239.xlsx")), _V213._load(_FX.FIXTURE_ADAPTERS / f"{DT239}.py", "b239fx").ADAPTER["expects"]
_ws239["G2"] = "비고"
_wb239.save(_d239 / "B239N.xlsx")
_no239 = _PF215.header_candidate(_RD215.read(str(_d239 / "B239N.xlsx")), {**_exp239, "columns": {**_exp239["columns"], "비고": "G"}})
show("B239 ⓑ 사실 — 생성 입력에 행 사실(7행 빈 행 · 1행 제목 의심) · 후보 함수가 [4, 6] · 데이터 8 · 매핑 열이 범위 밖에만 글이면 후보 없음 — 까닭",
     _rf239[6]["빈 행"] and _rf239[0]["제목 의심"] and not _rf239[5]["빈 행"]
     and _PF215.header_candidate(_raw239, _exp239)[0] == {"header_row": [4, 6], "data_start_row": 8}
     and _no239[0] is None and "G열은 4~6행에 이름이 없다" in _no239[1], f"{_rf239[:8]} · {_no239}")
show("B239 ⓒ G26 — header_row 7 초안의 G26 문면에 코드 후보 · 그 문면이 자동 재생성 지시 · 문면 값을 따른 판은 G26 · G52 PASS",
     "header_row 의심 · 코드가 본 후보: header_row [4, 6] · data_start_row 8 (7행 빈 행)" in _g239.stdout
     and "코드가 본 후보: header_row [4, 6]" in json.dumps(_st239.get("instructions"), ensure_ascii=False)
     and all(f"[PASS] {g}" in _st239.get("harness_out", "") for g in ("G26", "G52")), _g239.stdout[-600:])
_said239 = {}
for _t in ("헤더는 4~6행", "머리글은 4행부터 6행까지", "7행은 빈 행이고 데이터는 8행부터다", "헤더는 6~7행"):
    _said239[_t] = _V213.enforce(DT239, {"adapter": str(_FX.FIXTURE_ADAPTERS / f"{DT239}.py"), "instructions": [{"by": "사람", "instruction": _t}]},
                                 [str(_d239 / "B239.xlsx")])
_mt0, _V213.mock_told = _V213.mock_told, (lambda text, keys=(), **_k: [{"key": "header_row", "value": "[4, 6]", "quote": "헤더는 4~6행"}])
_auto239 = _V213.enforce(DT239, {"adapter": str(_FX.FIXTURE_ADAPTERS / f"{DT239}.py"), "instructions": [{"by": "자동", "instruction": "헤더는 4~6행"}]},
                         [str(_d239 / "B239.xlsx")])
_V213.mock_told = _mt0
_ri239 = run("review", DT239, "--instruct", "머리글은 4행부터 6행까지")
show("B239 ⓓ 사람 말 — 말투 셋 각각 되보임 + 적용(셋째는 data_start_row 8) · 범위가 사실과 어긋나면 적용 0 + 후보 · 자동 지시의 글은 근거 아님 · "
     "review --instruct 뒤 관문 입구 줄",
     all("header_row [4, 6] — 근거" in _said239[t][0] and "사실 ✔ → 적용(7 → [4, 6])" in _said239[t][0] for t in list(_said239)[:2])
     and _said239["7행은 빈 행이고 데이터는 8행부터다"] == ["   사람 지시를 이렇게 읽었다: data_start_row 8 — 근거 '7행은 빈 행이고 데이터는 8행부터다' · 사실 ✔ → 그대로"]
     and "사실 ✗ 그 범위로 헤더 이름이 서지 않는다 · 코드가 본 후보: header_row [4, 6]" in _said239["헤더는 6~7행"][0]
     and _said239["헤더는 6~7행"][0].endswith("→ 적용 0") and _auto239[0].endswith("근거가 사람 말에 없다 → 적용 0")
     and "header_row [4, 6] — 근거 '머리글은 4행부터 6행까지' · 사실 ✔" in _ri239.stdout,
     str(_said239) + " · " + str(_auto239))
for _x in [*_FX.FIXTURE_ADAPTERS.glob(f"{DT239}*.py"), *_FX.FIXTURE_SCHEMAS.glob(f"{DT239}*.json")]:
    _x.unlink()                                                                  # 픽스처 뿌리에 쓴 초안은 걷는다(B220과 같은 결)
show("B239 ⓕ 지운 것 — 사람 글을 꼴로 읽던 `_HR` · `_COL` · `_hr_of` 0(소스 대조)",
     not re.search(r"\b_HR\b|\b_COL\b|_hr_of", (ROOT / "cli" / "register" / "variant.py").read_text(encoding="utf-8")
                   + (ROOT / "cli" / "interview.py").read_text(encoding="utf-8")), "")


# ── B240 헤더와 데이터 사이의 안내 행 — 사실로 안 갈리면 고를 목록 · 사람이 고르고 코드가 쓴다(창작: 1행 제목 · 헤더 2~4행(병합 · 칸 높이 다름) · 5~7행 안내 · 8행부터 데이터)
print("\n■ B240 헤더 범위 — 사실로 안 갈리면 목록 · 물음 · 고른 값은 코드가")
DT240, _d240 = "b240cp", _TMP / "b240"
_d240.mkdir()
_wb240 = _ox.Workbook()
(_ws240 := _wb240.active).title = "관리계획서"
for _c, _v in {"A1": "창작 관리계획서 B240", "A3": "공정명", "B2": "설비", "B3": "설비명", "C2": "현재 관리", "C3": "예방", "D3": "검출", "E2": "규격",
               "F2": "대응", "F3": "계획", "A5": "(안내) 공정명을 적는다", "C6": "(단위) ㎛", "B7": "(예시) 노칭 프레스"}.items():
    _ws240[_c] = _v
for _m in ("A1:F1", "A3:A4", "C2:D2", "E2:E4"):
    _ws240.merge_cells(_m)
for _i, _r in enumerate([["노칭", "노칭 프레스", "버 높이", "현미경", "30㎛", "연마"], ["스태킹", "스태커", "정렬도", "비전", "±0.2", "보정"],
                         ["노칭", "금형", "마모", "육안", "—", "교체"]], 8):
    [_ws240.cell(_i, _j, _v) for _j, _v in enumerate(_r, 1)]
_wb240.save(_d240 / "B240.xlsx")
_a240 = (re.sub(r'"columns": \{.*?\n        \},', '"columns": {"process_ref": "A", "설비": "B", "관리항목": "C", "측정방법": "D", "규격": "E", '
                '"대응계획": "F"},', (_FX.ADAPTERS / "cp.py").read_text(encoding="utf-8"), flags=re.S).replace('"doc_type": "cp"', f'"doc_type": {DT240!r}')
         .replace('"header_row": 3,', '"header_row": [2, 7],').replace('"data_start_row": 4,', '"fill_down": {"fields": ["process_ref"], "scope": []},')
         .replace('marks={exp["ditto_mark"]})', 'marks={exp["ditto_mark"]}, blank=exp["fill_down"]["fields"], scope=exp["fill_down"]["scope"])'))
_lab240 = '"columns": {"process_ref": "공정명", "설비": "설비 › 설비명", "관리항목": "현재 관리 › 예방", "측정방법": "현재 관리 › 검출", "규격": "규격", "대응계획": "대응 › 계획"},'
for _n, _src in (("", re.sub(r'"columns": \{.*?\},', _lab240, _a240, count=1, flags=re.S)), ("_rev1", _a240.replace('"header_row": [2, 7],', '"header_row": 7,')),
                 ("_rev2", _a240)):
    _P.ensure(_FX.FIXTURE_ADAPTERS / f"{DT240}{_n}.py").write_text(_src, encoding="utf-8")
    _P.ensure(_FX.FIXTURE_SCHEMAS / f"{DT240}{_n}.json").write_text(json.dumps({**_sc190, "doc_type": DT240}, ensure_ascii=False), encoding="utf-8")
_g240 = run("generate", DT240, "process", str(_d240 / "B240.xlsx"))
_raw240 = _RD215.read(str(_d240 / "B240.xlsx"))
_c240 = _PF215.header_candidate(_raw240, _V213._load(_FX.FIXTURE_ADAPTERS / f"{DT240}_rev1.py", "b240c").ADAPTER["expects"])
show("B240 ⓑ ⓓ 후보 — 헤더와 데이터 사이에 글이 있는 행이면 고를 목록(헤더 끝 4 · 5 · 6 · 7 · 데이터 첫 행 8 · 행 미리보기) · G26 문면에 틀린 범위 0 "
     "(빈 행 사이인 B239 표본은 후보 하나 — B239 ⓑ 그대로) · 비대화형은 물음 0 · 같은 목록 + review --instruct 다음 줄",
     _c240[0]["ends"] == [4, 5, 6, 7] and _c240[0]["data"] == [8] and _c240[0]["rows"][5].startswith("(안내)")
     and "코드가 가르지 못함 — 헤더 끝 후보 4 · 5 · 6 · 7(행 미리보기는 물음에) · 데이터 첫 행 후보 8" in _g240.stdout
     and "코드가 본 후보: header_row [2, 7]" not in _g240.stdout and "헤더 범위를 고른다 — 데이터 첫 행 8 위의 글자 행" in _g240.stdout
     and "헤더 끝 행 [" not in _g240.stdout and f'▶ python -m cli.register review {DT240} --instruct "헤더는 2~<끝>행 · 데이터는 8행부터"' in _g240.stdout, str(_c240))


def _pty240(*argv, answers=""):
    import pty
    pid, fd = pty.fork()
    if pid == 0:                                                                 # pragma: no cover
        _os.chdir(str(ROOT))
        _os.execv(sys.executable, [sys.executable, str(ROOT / "run.py"), "register", *argv, "--allow-mock"])
    _os.write(fd, answers.encode())
    out = b""
    with contextlib.suppress(OSError):                                           # 물음은 터미널에서만 선다 — 답을 미리 써 넣는다
        while (_b := _os.read(fd, 4096)):
            out += _b
    _os.waitpid(pid, 0)
    return _SC220.strip_ansi(out.decode("utf-8", "replace"))


shutil.rmtree(REVIEW / DT240, ignore_errors=True)
_p240 = _pty240("generate", DT240, "process", str(_d240 / "B240.xlsx"), "--no-basic", answers="4\n8\n")
_s240 = json.loads((REVIEW / DT240 / "state.json").read_text(encoding="utf-8"))
_ad240 = (REVIEW / DT240 / "adapter.py").read_text(encoding="utf-8")
_rec240 = _V213._load(REVIEW / DT240 / "adapter.py", "b240w").extract(_raw240)
_rv240 = run("review", DT240, "--instruct", "다시 본다")
show("B240 ⓒ ⓔ 물음 — 4 · 8을 고르면 코드가 _ENF 구획에 header_row [2, 4] · data_start_row 8 · 되보임 · 다음 관문 G26 · G52 PASS(데이터 첫 행을 선언한 "
     "[2, 4] 판 그대로 PASS) · 5~7행은 어디서도 읽히지 않음(첫 레코드 R8 · 헤더 이름에 안내 글 0) · 사람 지시 기록 1건 · 재생성 뒤에도 같은 값",
     "헤더 끝 행 [4/5/6/7] >" in _p240 and "     5행  (안내) 공정명을 적는다" in _p240
     and "사람 지시를 이렇게 읽었다: header_row [2, 4] — 근거 '헤더는 2~4행' · 사실 ✔ → 적용([2, 7] → [2, 4])" in _p240
     and "ADAPTER[\"expects\"]['header_row'] = [2, 4]\nADAPTER[\"expects\"]['data_start_row'] = 8" in _ad240
     and all(f"[PASS] {g}" in _s240.get("harness_out", "") for g in ("G26", "G52")) and str(_rec240[0]["source_locator"]).endswith("R8")
     and not re.search(r"\(안내\)|\(단위\)|\(예시\)", _ad240.split("header_labels")[-1])
     and [i["by"] for i in _s240.get("instructions") or []].count("사람(헤더 범위 선택)") == 1
     and "header_row [2, 4] — 근거 '헤더는 2~4행' · 사실 ✔" in _rv240.stdout and "기계 관문(하네스): PASS" in _rv240.stdout,
     _p240[-1200:] + " ‖ " + _rv240.stdout[-400:])
for _x in [*_FX.FIXTURE_ADAPTERS.glob(f"{DT240}*.py"), *_FX.FIXTURE_SCHEMAS.glob(f"{DT240}*.json")]:
    _x.unlink()                                                                  # 픽스처 뿌리에 쓴 초안은 걷는다

# ── B241 안 읽음 목록도 시스템이 열문자로 — 글자 대조 0 · 남는 열은 물음(창작: B240 표본 + G '구분 › 비고' · H '분류 › 메모|비고' · I '담당자')
print("\n■ B241 안 읽음 목록 — 열문자 확정 · 남는 열은 물음")
DT241, _d241 = "b241cp", _TMP / "b241"
_d241.mkdir()
for _f, _h3 in (("B241", "메모"), ("B241b", "비고")):
    _wb241 = _ox.load_workbook(_d240 / "B240.xlsx")
    for _c, _v in {"G2": "구분", "G3": "비고", "H2": "분류", "H3": _h3, "I2": "담당자", **{f"{x}{r}": f"{x}{r}" for x in "GHI" for r in (8, 9, 10)}}.items():
        _wb241.active[_c] = _v
    _wb241.active.merge_cells("I2:I4")
    _wb241.save(_d241 / f"{_f}.xlsx")
_raw241 = _RD215.read(str(_d241 / "B241.xlsx"))
_e241 = {**_V213._load(_FX.ADAPTERS / "cp.py", "b241e").ADAPTER["expects"], "header_row": [2, 4], "data_start_row": 8}


def _stamp241(names, raw=_raw241):
    _p = _P.ensure(_TMP / "b241s" / "schema.json")
    _p.write_text(json.dumps({"unmappable": [{"field": n, "kind": "excluded", "reason": "창작"} for n in names]}, ensure_ascii=False), encoding="utf-8")
    _st = {"schema": str(_p)}
    _ln = Rledger.stamp_unmappable("b241x", _st, raw, _e241)
    return [u.get("col") for u in json.loads(Rdraft._at(_st["schema"]).read_text(encoding="utf-8"))["unmappable"]], _ln


for _n, _src in ((DT241, _a240), ("b241am", _a240.replace('"header_row": [2, 7],', '"header_row": [2, 4], "data_start_row": 8,'))):
    for _r in ("", "_rev1"):
        _P.ensure(_FX.FIXTURE_ADAPTERS / f"{_n}{_r}.py").write_text(_src.replace(DT240, _n), encoding="utf-8")
        _P.ensure(_FX.FIXTURE_SCHEMAS / f"{_n}{_r}.json").write_text(json.dumps({**_sc190, "doc_type": _n, "unmappable": [
            {"field": x, "kind": "excluded", "reason": "창작"} for x in (["비고", "메모", "담당자"] if _n == DT241 else ["비고", "담당자"])]},
            ensure_ascii=False), encoding="utf-8")
_g241 = run("generate", DT241, "process", str(_d241 / "B241.xlsx"))                              # 끝 마디 꼴 · 헤더 범위 [2, 7]
_r241 = run("review", DT241, "--instruct", "헤더는 2~4행 · 데이터는 8행부터")                       # 코드가 범위를 [2, 4]로 고친 뒤
_u241 = json.loads((REVIEW / DT241 / "schema.json").read_text(encoding="utf-8"))["unmappable"]
_fm241 = [_stamp241(x) for x in (["G", "H", "I"], ["구분 › 비고", "분류 › 메모", "I 담당자"])]
_am241 = _stamp241(["비고", "담당자"], _RD215.read(str(_d241 / "B241b.xlsx")))
_n241 = run("generate", "b241am", "process", str(_d241 / "B241b.xlsx"))                           # 같은 끝 마디가 두 열 · 비대화형
show("B241 ⓑ 확정 — 안 읽음이 끝 마디 · 열문자 · 합친 이름(· 열문자 먼저) 어느 꼴이어도 시스템이 col을 달고 대장에 없는 열 0 · 기계 관문 PASS · "
     "헤더 범위를 코드가 [2, 7] → [2, 4]로 고친 뒤에도 같다 · 같은 끝 마디가 두 열이면 FAIL 문면에 후보 둘 · 비대화형은 물음 0 · 목록 + review 줄",
     [u.get("col") for u in _u241] == ["G", "H", "I"] and all(f[0] == ["G", "H", "I"] and not f[1] for f in _fm241)
     and all("스키마 대장에 없는 열" not in x.stdout and "기계 관문(하네스): PASS" in x.stdout for x in (_g241, _r241))
     and _am241[0] == [None, "I"] and "옛 꼴 — 안 읽음 '비고'(열 2개: G, H)" in _am241[1][0]
     and "[FAIL] 원본 헤더의 열 G '구분 › 비고' · H '분류 › 비고'이" in _n241.stdout and "모두 안 읽음 [Y]" not in _n241.stdout
     and '▶ python -m cli.register review b241am --instruct "H열은 <필드>로 읽는다"' in _n241.stdout,
     f"{_u241} · {_fm241} · {_am241} · " + _n241.stdout[-600:])
_q241 = {}
for _a in ("n", "Y"):
    shutil.rmtree(REVIEW / "b241am", ignore_errors=True)
    _q241[_a] = _pty240("generate", "b241am", "process", str(_d241 / "B241b.xlsx"), "--no-basic", answers=_a + "\n")
_s241 = json.loads((REVIEW / "b241am" / "state.json").read_text(encoding="utf-8"))
_v241 = run("review", "b241am", "--instruct", "다시 본다")
_x241 = [u for u in json.loads((REVIEW / "b241am" / "schema.json").read_text(encoding="utf-8"))["unmappable"] if u["reason"] == "사람(관문 물음)"]
show("B241 ⓒ 물음(pty) — 남는 열 둘에 Y면 작업 사본 unmappable에 excluded 둘(col G · H) · 사람 지시 1건 · 다음 관문 PASS · review 뒤에도 같다 · "
     "n이면 멈춤 줄 + review --instruct 줄",
     "     G '구분 › 비고'   예: G8, G9" in _q241["Y"] and [(u["col"], u["kind"]) for u in _x241] == [("G", "excluded"), ("H", "excluded")]
     and [i["by"] for i in _s241.get("instructions") or []].count("사람(관문 물음)") == 1 and "기계 관문(하네스): PASS" in _v241.stdout
     and "기계 관문 PASS — **뷰까지" in _q241["Y"] and "스키마 대장에 없는 열" not in _v241.stdout
     and "G '구분 › 비고' — 읽을 필드가 필요하다 · 여기서 멈춘다" in _q241["n"] and "같은 FAIL이 되풀이된다" not in _q241["n"],
     _q241["Y"][-900:] + " ‖ " + _q241["n"][-400:] + " ‖ " + _v241.stdout[-300:])
# ── B242 사람 말은 told 한 길 — role · decision · unlock은 관문 입구 한 자리 · 문면 다시 읽기 0 · B241 잔여(창작: B241 표본 · 검수 자리 b241cp)
print("\n■ B242 사람 말 — told 한 길 · 적용 한 자리")
_st242, _smp242 = json.loads((REVIEW / DT241 / "state.json").read_text(encoding="utf-8")), [str(_d241 / "B241.xlsx")]


def _say242(*said, told=()):
    """관문 입구의 적용(`enforce`)을 사람 지시 글로 — `told`는 사람 지시 기록 안의 값(근거 · 닫힌 목록 시험)."""
    return _V213.enforce(DT241, {**_st242, "instructions": [{"by": "사람(검수 지시)", "instruction": t} for t in said]
                                 + [{"by": "자동", "instruction": "", "told": list(told)}]}, _smp242)


_role242 = [_say242(t) for t in ("비고 열은 content로 읽는다", "H열은 내용으로", "구분 › 비고는 meta")]
_led242 = {r["col"]: (r["role"], r["by"]) for r in Rledger.read_ledger(DT241)}
_bad242 = _say242("담당자는 boss", told=[{"key": "role.I", "value": '"boss"', "quote": "담당자는 boss"}, {"key": "role.H", "value": '"meta"', "quote": "없는 말"}])
show("B242 ⓑ role — 「비고 열은 content로 읽는다」 · 「H열은 내용으로」 · 「구분 › 비고는 meta」 셋 다 되보임 + 대장 행 role 바뀜(by instruct) · "
     "근거가 사람 글에 없으면 적용 0 · 닫힌 목록 밖 role은 적용 0",
     "role.G 'content' — 근거 '비고 열은 content로 읽는다' · 사실 ✔ → 적용('UNMAPPABLE' → 'content')" in _role242[0][-1]
     and "role.H 'content' — 근거 'H열은 내용으로' · 사실 ✔ → 적용" in _role242[1][-1] and "role.G 'meta' — 근거 '구분 › 비고는 meta' · 사실 ✔ → 적용('content' → 'meta')" in _role242[2][-1]
     and _led242["G"][0] == "meta" and _led242["H"][0] == "content" and _led242["G"][1].startswith("instruct") and _led242["I"][0] == "UNMAPPABLE"
     and any("role.I 'boss'" in ln and "사실 ✗" in ln and ln.endswith("적용 0") for ln in _bad242)
     and any("role.H 'meta'" in ln and ln.endswith("근거가 사람 말에 없다 → 적용 0") for ln in _bad242), f"{_role242} · {_led242} · {_bad242}")
_pk242 = REVIEW / DT241 / "input_package.json"
_pj242 = json.loads(_pk242.read_text(encoding="utf-8"))
_bs242 = Rivlog._hint_batches(_pj242["human"]["hint"])
[b for b in _bs242 if not b.get("stale")][-1].setdefault("decisions", []).insert(0, {"topic": "헤더 행", "decision": "헤더는 2~7행", "reason": "문답", "round": 1})
_pj242["human"]["hint"] = Rivlog._merge_hint(_pj242["human"]["hint"], _bs242)
_pk242.write_text(json.dumps(_pj242, ensure_ascii=False), encoding="utf-8")
Rivlog.apply_instruction_to_decisions(DT241, "머리글은 2~4행이다", 9)
_dc242 = _say242("머리글은 2~4행이다")
_lv242 = [(d["topic"], d["decision"]) for d in Rivlog.live(DT241)]
Rgate.stamp_system_fields(dict(_st242), _smp242)                               # 관문 차례 그대로 — 적용 뒤 스탬프 뒤 잠금
_ul242 = _V213.match(DT241, REVIEW / DT241 / "adapter.py", {**_st242, "instructions": [{"by": "사람", "instruction": "「비고」는 이 양식에서 다르게 읽는다"}]})["told"]
show("B242 ⓒ ⓓ 결정 · 잠금 — 「머리글은 2~4행이다」가 결정 「헤더 행」을 갈아 옛 결정 0 · 그 지시의 새 항목도 걷힘 · 「비고」로 부른 헤더가 '구분 › 비고'여도 잠금 해제",
     "decision.1 '머리글은 2~4행이다' — 근거 '머리글은 2~4행이다' · 사실 ✔ → 적용('헤더는 2~7행' → '머리글은 2~4행이다')" in _dc242[0]
     and ("헤더 행", "머리글은 2~4행이다") in _lv242 and not [d for d in _lv242 if "2~7행" in d[1] or d[0] == "지시 (rev 9)"]
     and "구분 › 비고" in _ul242, f"{_dc242} · {_lv242} · {_ul242}")
_wb242 = _ox.load_workbook(_d241 / "B241.xlsx")
_wb242.active["H2"], _wb242.active["H3"], _wb242.active["I2"] = "NG 유형", None, "PM 주기"
_wb242.save(_d241 / "B242.xlsx")
Rledger.mark_ledger_fails(DT241, [["G26", "창작", 'H열 · 담당자는 여기서 말만 한다\n    ↳ {"열": ["I"], "필드": []}']])
_src242 = "".join((ROOT / f).read_text(encoding="utf-8") for f in ("cli/register/ledger.py", "cli/register/interview.py", "cli/register/recheck.py", "cli/register/variant.py"))
show("B242 ⓔ ⓕ 문면 다시 읽기 0 · B241 잔여 — FAIL의 열은 하네스가 낸 열 줄 값으로만(글 속 「H열」 · 이름은 0) · 소스에 글 대조 자리 0 · "
     "「PM 주기」 · 「NG 유형」은 이름으로 · 「G 구분 › 비고」는 G열",
     {r["col"]: r["status"] for r in Rledger.read_ledger(DT241)}.get("I") == "open:G26"
     and not {r["col"]: r["status"] for r in Rledger.read_ledger(DT241)}.get("H", "").startswith("open:G26")
     and not [x for x in ("_col_named", "apply_to_ledger", "apply_decisions_to_ledger", "t in instruction", "(?<![A-Za-z]){r}", "(?:카테고리|관계)에 없다") if x in _src242]
     and _stamp241(["PM 주기", "NG 유형", "G 구분 › 비고"], _RD215.read(str(_d241 / "B242.xlsx")))[0] == ["I", "H", "G"], str(_stamp241(["PM 주기", "NG 유형"], _RD215.read(str(_d241 / "B242.xlsx")))))
for _x in [*_FX.FIXTURE_ADAPTERS.glob("b241*.py"), *_FX.FIXTURE_SCHEMAS.glob("b241*.json")]:
    _x.unlink()                                                                  # 픽스처 뿌리에 쓴 초안은 걷는다

# B249 ⓐ 날짜 칸 — 날짜 · 날짜만 · 시각 · 기간 셀이 든 표본이 generate를 지난다(입력 패키지에 isoformat · str) · 셀 값은 그대로 ·
# 저장의 길(이 환경의 길)도 같은 글자 · 날짜 없는 데이터는 바이트 그대로
import datetime as _dt249, json as _js249                                       # noqa: E401,E402
_wb249 = _ox.Workbook()
_wb249.active.append(["공정", "시작", "검사일", "시각", "주기"])
_wb249.active.append(["노칭", _dt249.datetime(2026, 1, 2, 9, 30), _dt249.date(2026, 1, 3), _dt249.time(14, 5), _dt249.timedelta(hours=26)])
_wb249.save(_TMP / "B249.xlsx")
_g249 = run("generate", "b249d", coord_layer(), str(_TMP / "B249.xlsx"))
_pk249 = (REVIEW / "b249d" / "input_package.json").read_text(encoding="utf-8") if (REVIEW / "b249d" / "input_package.json").exists() else ""
_v249 = {"t": _dt249.datetime(2026, 1, 2, 9, 30), "d": _dt249.date(2026, 1, 3), "h": _dt249.time(14, 5), "p": _dt249.timedelta(hours=26), "n": [1, "가"]}
show("B249 ⓐ 날짜 칸 — generate가 TypeError 없이 입력 패키지를 쓴다(날짜 isoformat · 기간 str) · 셀 값은 datetime 그대로 · 저장 길도 같은 글자 · "
     "날짜 없는 데이터는 지금 바이트",
     "TypeError" not in _g249.stdout + _g249.stderr and '"2026-01-02T09:30:00"' in _pk249 and '"1 day, 2:00:00"' in _pk249
     and isinstance(reader.read(str(_TMP / "B249.xlsx"))["sheets"][0]["cells"]["B2"], _dt249.datetime)
     and _js249.loads(store._dumps(_v249)) == {"t": "2026-01-02T09:30:00", "d": "2026-01-03", "h": "14:05:00", "p": "1 day, 2:00:00", "n": [1, "가"]}
     and store._dumps({"n": [1, "가"]}) == _js249.dumps({"n": [1, "가"]}, ensure_ascii=False, indent=2).encode("utf-8"),
     (_g249.stdout + _g249.stderr).strip().splitlines()[-1:])
reset("b249d")

# ============================================================ B25 골격 확정

done()
