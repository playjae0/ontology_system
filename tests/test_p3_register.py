# -*- coding: utf-8 -*-
"""P3 ① 등록 — 등록부 조회 · 산문 등록 전 과정(S1) · 1부 경고 · 3소비자 · 헤더 · 시트 사실.

표 등록(대응표 한 화면 · 이행)은 연기 시험 B265 길 ⓐ~ⓘ(`tests/smoke_live.py`)가 잰다(B265)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from p3_common import *                       # noqa: F401,F403 — 바닥은 하나다
from p3_common import _P, _reg_src            # noqa: F401 — `*`는 밑줄 이름을 건너뛴다
from core.state.bootstrap import coord_layer      # 좌표 층은 묻는다 (B85)

import atexit as _ax
import openpyxl as _ox
import tempfile as _tf

setup()
_TMP = Path(_tf.mkdtemp(prefix="p3reg_"))
_ax.register(shutil.rmtree, _TMP, True)
_d190 = _TMP / "b190"
_d190.mkdir()

print("\n■ doc_type 등록부 — 묻는 곳은 셋, 답하는 곳은 하나 (카드 M2 · D-8)")
show("내장(builtin)은 픽스처 스키마 파일의 실재가 곧 등록이다 (자리로 가른다 — B78 1b)",
     {"cp", "pfmea", "ppt_process", "ppt_quality"} <= set(registry.all_doc_types())
     and registry.lookup("cp")["status"] == "builtin")
show("미등록 doc_type 조회는 None — 그것이 구축 모드 진입 신호다 (M2)",
     registry.lookup("없는유형") is None)
show("blocks.json은 doc_type이 아니다 (파일 이름이 아니라 내용의 doc_type 키로 가른다)",
     "blocks" not in registry.all_doc_types())

# ============================================================ S1 — 산문 등록(기본 어댑터 · LLM 0)
print("\n■ S1 산문 등록 전 과정 (TOC01+TOC02 — 기본 어댑터)")
_gen = run("generate", "toc_report", "process", str(RAW / "TOC01.xlsx"),
           str(RAW / "TOC02.xlsx"), "--hint", "목차형 보고서 — 번호 헤딩")
show("① 산문 표본은 옵션 없이 기본 어댑터로 간다 — 검수 자리에 어댑터 · 스키마 (생성 세션 없음)",
     _gen.returncode == 0 and (REVIEW / "toc_report" / "adapter.py").exists()
     and (REVIEW / "toc_report" / "schema.json").exists(), _gen.stdout[-300:])
_m = re.search(r"기계 관문\(하네스\): PASS — (\d+) PASS / (\d+) FAIL", _gen.stdout)
show("② 하네스는 **생성 안에서** kit 실물을 호출한다 (재작성 아님)",
     "run_adapter.py" in _reg_src() and _m and int(_m.group(2)) == 0,
     _m.group(0) if _m else "관문 줄 없음")
v = view_of("toc_report")
SCHEMA = json.loads((ROOT / "kit/검수뷰_데이터스키마.json").read_text(encoding="utf-8"))
show("② 뷰 데이터가 D-79 스키마를 따른다 (3구획 · 구획 1은 3층 · 산문 둘째 구획은 추출 리허설)",
     len(v["sections"]) == 3
     and set(v["sections"]) <= set(SCHEMA["properties"]["sections"]["properties"])
     and "extract_rehearsal" in v["sections"]
     and set(v["sections"]["parse_result"]) == {"summary", "anomalies", "normal"})
show("② 산출자가 채움율을 채운다 — 렌더러는 계산하지 않는다 (P-2)",
     isinstance(v["sections"]["parse_result"]["summary"]["fill_rate"], dict)
     and v["sections"]["parse_result"]["summary"]["fill_rate"])
html = (REVIEW / "toc_report" / "view.html").read_text(encoding="utf-8")
show("② HTML은 kit 렌더러가 낸다 (n6은 산출자)",
     "구획 1 · 파싱 결과" in html and "검수 뷰 렌더러 (킷 ⑤)" in html)
show("2부면 1부 경고가 뜨지 않는다 (표본 수가 판정한다)",
     not [a for a in v["sections"]["parse_result"]["anomalies"] if "변형 미관찰" in a["message"]])

r = run("confirm", "toc_report", "--by", "검수자 박서준")
show("③ 확정 — 승인 1회로 등록부에 등재된다 · 다음 줄이 그 doc_type의 인입",
     r.returncode == 0 and registry.lookup("toc_report")["status"] == "registered"
     and "ingest-file <문서> --doc-type toc_report" in r.stdout)
appr = json.loads((REVIEW / "toc_report" / "approval.json").read_text(encoding="utf-8"))
show("③ 승인 기록 — doc_type · adapter_version · 승인자 · 시점 · 판",
     {"doc_type", "adapter_version", "승인자", "시점", "revision"} <= set(appr)
     and appr["승인자"] == "검수자 박서준")
show("③ **승인자 없이는 등재하지 않는다** — 무수정 자동 통과 금지 (틀 §2)",
     run("confirm", "toc_report", "--by", "").returncode != 0)
mod = R._load(dict(registry.adapter_paths())["toc_report"], "s1_toc")
res = pipeline.parse(mod, "TOCX", str(RAW / "TOC02.xlsx"), layer=coord_layer())
show("S1 말단 — 등록된 어댑터로 운영 파싱이 돈다", res.ok and res.report["pieces"] > 0,
     f"조각 {res.report.get('pieces')}")

# ============================================================ S10
print("\n■ S10 표본 1부 경고 (TOC01 단독)")
run("generate", "toc_solo", "process", str(RAW / "TOC01.xlsx"))
warn = [a for a in view_of("toc_solo")["sections"]["parse_result"]["anomalies"] if a["kind"] == "warning"]
show("표본 1부면 경고가 **이상 신호로** 뜬다 — D-22 문구 '선언된 관계는 근거 1건일 수 있음'",
     len(warn) == 1 and "선언된 관계는 근거 1건일 수 있음" in warn[0]["message"]
     and "변형 미관찰" in warn[0]["message"], str(warn)[:300])
reset("toc_solo")
show("이름 중복은 거부한다 (조회가 어느 쪽을 답할지 정해지지 않는다)",
     run("generate", "toc_report", "process", str(RAW / "TOC01.xlsx")).returncode != 0)
show("존재하지 않는 층 지정은 거부한다 (층 선행 완결 — ⑵-③ · R1은 국면 2)",
     run("generate", "새유형", "없는층", str(RAW / "IPQC01.xlsx")).returncode != 0)

# ============================================================ 3소비자 정합
print("\n■ 등록부 3소비자 — 같은 실물을 읽는다 (장부는 하나다)")
from core.build.ingest import load_schema                          # noqa: E402
show("① M2 조회(인입) — 등록된 doc_type의 스키마를 찾는다 · 미등록은 None",
     (load_schema("toc_report") or {}).get("doc_type") == "toc_report" and load_schema("없는유형") is None)
from cli.scan import adapters                                # noqa: E402
show("② preflight(n9 지문 스캔) — 등록부의 어댑터가 대조 대상에 든다",
     dict(registry.adapter_paths())["toc_report"] in {f for f, _m in adapters()})
out = subprocess.run([sys.executable, "-m", "cli.register", "list"],
                     capture_output=True, text=True, cwd=str(ROOT), stdin=subprocess.DEVNULL).stdout
show("③ 등록 목록(`register list`) — 같은 등록부를 열람한다 (D-67 계보)",
     "toc_report" in out and "status=registered" in out and "승인=검수자 박서준" in out)
registered = json.loads(store.path(store.DOC_TYPES).read_text(encoding="utf-8"))
show("셋이 같은 실물을 본다 — 등록부 파일 하나 (registry/doc_types.json) · 층 등록부와는 다른 장부 (D-8)",
     set(registered) == {"toc_report"} and set(store.read(store.REGISTRY, {})) == {"process", "quality"},
     str(sorted(registered)))

# ============================================================ 경계
print("\n■ 경계 — 하지 않는 것 (M3 · R1)")
src = _reg_src()
show("n6 검수 뷰에 **층 초안 구획이 없다** (층 검수 뷰로 이관 — ⑺-⓪ 종결)",
     "층 초안" not in json.dumps(v, ensure_ascii=False) and len(v["sections"]) == 3)
show("층 등록 기능(R1)을 만들지 않았다 — 존재하는 층만 지정 가능",
     "국면 2" in src and "discover()" in src)
show("렌더러·하네스를 복제하지 않았다 (kit 실물 호출)",
     "from kit.render_review import render" in src and "run_adapter.py" in src
     and "def render(" not in src)
reset("toc_report")

# ============================================================ 리허설 상한 · 진행 · 미스 계수 · 사용량
print("\n■ 리허설 상한 · 진행 · 미스 계수 · 사용량 — 실행으로 잠근다")
from core.llm import gateway as _LLM                                        # noqa: E402
from parser import normalizer as _NZ                                # noqa: E402
_pl = pipeline


def _make_big_sample():
    """부분 리허설 판정용 대형 표본 — 회귀가 자기 재료를 만든다."""
    from openpyxl import Workbook
    out = _TMP / "_p3_big.xlsx"
    wb = Workbook(); ws = wb.active; ws.title = "CP"
    ws.append([]); ws.append([])
    ws.append(["공정구분", "공정번호", "공정명", "극성", "설비", "관리항목",
               "규격", "측정방법", "대응계획", "적용모델", "개정일"])
    for i in range(600):
        ws.append(["조립", f"P{i:04d}", ["노칭", "미등록공정Z"][i % 2], "cathode",
                   f"설비{i % 5}", f"관리항목{i % 7}", "±0.05", "게이지", "재검사",
                   "M1" if i % 15 == 0 else None,             # 적용모델은 드물다(등록 표본의 빈 칸 비율 — 안전망 밖)
                   "2026-01-05"])
    wb.save(out)
    return str(out)


from parser import table_read as _TR                                 # noqa: E402
_cpmod = _TR.load(ROOT / "tests/fixtures/adapters/cp.json")          # 표 대응표(B265)
show("validator의 상동 집합이 normalizer.DITTO 하나에서 온다",
     "same as above" in _NZ.DITTO
     and "normalizer.DITTO" in (ROOT / "parser/validator.py").read_text(encoding="utf-8"))
_big = _make_big_sample()
_r200 = _pl.parse(_cpmod, "B1", _big, max_rows=200, layer=coord_layer())
_rall = _pl.parse(_cpmod, "B2", _big, layer=coord_layer())
show("리허설 행 상한이 앞 N행으로 자르고 그 사실이 봉투 리포트에 남는다 (승인 근거라 숨기지 않는다)",
     (_r200.report["rehearsal"]["truncated"] is True
      and _rall.report["rehearsal"]["truncated"] is False
      and len(_r200.envelope["records"]) < len(_rall.envelope["records"])
      and _r200.report["rehearsal"]["full_rows"] > _r200.report["rehearsal"]["max_rows"]),
     f"{len(_r200.envelope['records'])} vs {len(_rall.envelope['records'])}")
_seen = []
_pl.parse(_cpmod, "B3", _big, max_rows=100,
          progress=lambda i, n, c: _seen.append((i, n, c)), layer=coord_layer())
show("정확 일치만이면 진행이 흐르지 않는다 (진행은 호출을 따라간다 — B69 ①)", not _seen, str(_seen[:1]))
_seen2 = []
_pl.parse(_cpmod, "B3b", _big, max_rows=100,
          pick_coord=lambda ref, cands, **_k: None,
          progress=lambda i, n, c: _seen2.append((i, n, c)), layer=coord_layer())
show("진행 콜백이 **표기 단위**로 흐르고 끝에서 총수와 같다",
     len(_seen2) > 0 and _seen2[-1][0] == _seen2[-1][1], str(_seen2[-1]) if _seen2 else "없음")
show("좌표 미스를 LLM 없이 먼저 세고 · 동의 없으면 LLM 보조가 꺼진다 (기본 N)",
     len(Rview._coord_misses([_r200], "process")) > 0 and Rview._ask_llm_coord(["a", "b"], None) is False)

_before = dict(_LLM.USAGE)
_LLM._account("judge", {"usage": {"prompt_tokens": 10, "completion_tokens": 5,
                                  "total_tokens": 15},
                        "choices": [{"finish_reason": "length"}]})
show("사용량 — usage를 누계에 더하고 finish_reason=length를 잘림으로 센다",
     _LLM.usage_total()["total_tokens"] == _before["total_tokens"] + 15
     and _LLM.usage_total()["calls"] == _before["calls"] + 1
     and _LLM.usage_total()["truncated"] == _before["truncated"] + 1)
_LLM._account("judge", {"choices": [{"finish_reason": "stop"}]})
show("usage가 없는 게이트웨이도 조용히 넘어가되 호출 수는 센다",
     _LLM.usage_total()["calls"] == _before["calls"] + 2)
try:
    Rgen.cmd_generate("zz_hint", "process", ["tests/fixtures/raw/CP01.xlsx", "힌트문장"], "")
    _caught = ""
except SystemExit as e:
    _caught = str(e)
show("표본 자리의 비파일을 지목하고 --hint 를 안내한다",
     "힌트문장" in _caught and "--hint" in _caught, _caught.splitlines()[0] if _caught else "")

# ── B214 시트가 여럿인 문서 — 읽을 시트 사실(시트 관문의 순수 함수)
from cli import sheet_gate as _SG214                       # noqa: E402
from core.state import sheets as _SH214                    # noqa: E402
from parser import form as _F214                           # noqa: E402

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
# ── B215 여러 행 · 병합 헤더 — 합친 이름(대응표 대조 `table._same`이 쓰는 함수)
from parser import preflight as _PF215, reader as _RD215    # noqa: E402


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


_m215 = _mh215("MH215")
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

done()
