# -*- coding: utf-8 -*-
"""G6 ③ 일괄 투입 — ingest-file·ingest-dir 조건 셋 · 상태 거부 문면의 계약(B61 ①)."""
from __future__ import annotations

import os
import subprocess as _sp
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g6_common import *          # noqa: F401,F403 — 바닥은 하나다
from g6_common import _P, _ctx, _io, done    # noqa: F401 — `*`는 밑줄 이름을 건너뛴다


print("\n■ B46 — 일괄 투입 ingest-file · ingest-dir (문서 6 §6.4 · 조건 셋)")
from cli import ingest as IG                                      # noqa: E402
import tempfile as _tf                                            # noqa: E402
_RAW = ROOT / "tests" / "fixtures" / "raw"
show("doc_id 파생 — 파일명 stem · 공백은 _ · 경로 무관 (D-110)",
     IG.doc_id_of("/a/b/관리 계획서 v3.xlsx") == "관리_계획서_v3"
     and IG.doc_id_of("x/CP01.xlsx") == IG.doc_id_of("y/CP01.xlsx") == "CP01")
_sel = IG.select(_RAW / "CP04_unlabeled.xlsx")
show("선택 — 유일 일치는 자동 (cp) · 근거가 실린다 (조건 ①)",
     _sel["status"] == "chosen" and _sel["doc_type"] == "cp" and _sel["basis"]["by"] == "scan"
     and "완전 일치" in _sel["basis"]["match"], str(_sel["basis"])[:80])
show("선택 — 표류 문서는 0건 → 사람에게 (조건 ③)",
     IG.select(_RAW / "CP02_drift.xlsx")["status"] == "none")
show("선택 — 비정형(pptx)은 스캔하지 않는다 · 지정 필수",
     IG.select(_RAW / "PPT_basic.pptx")["status"] == "none"
     and IG.select(_RAW / "PPT_basic.pptx", doc_type="ppt_quality")["status"] == "none")  # 내장 스키마만 · 어댑터 없음
# **`form`이 근거에 붙었다**(B58 ④ · 문서 1 C37) — 형태 판정은 선택을 바꾸지
# 않지만 **기록은 남긴다**: 문턱 조정과 애매 구간 측정의 유일한 재료다.
# 키 집합을 못박는 것은 몰래 늘어나는 것을 막는 장치라, 늘릴 때 이름을 적는다.
_hsel = IG.select(_RAW / "CP01.xlsx", doc_type="cp")
show("선택 — --doc-type 지정도 맞춰 보고 고른다 (사람 지정 기록 · 시트와 헤더 행) · 필요한 열이 없으면 멈춘다",
     _hsel["status"] == "chosen"
     and {k: v for k, v in _hsel["basis"].items() if k not in ("form", "at")} == {"by": "human", "doc_type": "cp"} and "헤더 3행" in _hsel["basis"]["at"]
     and IG.select(_RAW / "CP02_drift.xlsx", doc_type="cp").get("stop"),
     str(_hsel["basis"])[:60])
show("선택 — 근거에 형태 판정이 함께 남는다 (C37 — 기록이 이 기능의 절반이다)",
     (_hsel["basis"].get("form") or {}).get("verdict") == "table"
     and len((_hsel["basis"]["form"].get("signals") or {})) == 5)
# 다중 일치 — 같은 지문의 어댑터 둘
_td = Path(_tf.mkdtemp(prefix="multi_"))
_src = (ROOT / "tests/fixtures/old_adapters/cp.py").read_text(encoding="utf-8")
for _nm in ("cp_a", "cp_b"):
    (_td / f"{_nm}.py").write_text(_src.replace('"doc_type": "cp"', f'"doc_type": "{_nm}"', 1), encoding="utf-8")
_amb = IG.select(_RAW / "CP04_unlabeled.xlsx", adapter_paths=[str(_td)])
show("다중 일치 — 둘 이상이면 자동으로 넘기지 않고 사람에게 올린다 (조건 ③)",
     _amb["status"] == "ambiguous" and sorted(_amb["candidates"]) == ["cp_a", "cp_b"], str(_amb["candidates"]))
shutil.rmtree(_td, ignore_errors=True)
# dry-run — 선택만
_before = data_hash()
_row = IG.ingest_file(_RAW / "CP04_unlabeled.xlsx", dry_run=True)
show("--dry-run — 선택 결과만 · 파싱·인입 0 (조건 ②)",
     _row["status"] == "선택만" and data_hash() == _before
     and not (_P.parsed() / "CP04_unlabeled.json").exists())
# 실제 — 파일 1건
_row = IG.ingest_file(_RAW / "CP04_unlabeled.xlsx")
_reg = store.read(store.DOC_REGISTRY, {}).get("CP04_unlabeled") or {}
show("ingest-file — 선택 → 파싱 → 인입 완주 (record 12)", _row["status"] == "성공" and "record 12" in _row["reason"])
show("인입 기록에 선택 근거가 남는다 — doc_registry.routing (조건 ① · 오배정률의 재료)",
     _reg.get("routing", {}).get("by") == "scan" and _reg["routing"]["doc_type"] == "cp", str(_reg.get("routing"))[:80])
# 경로 — 문서 단위 독립 · 성공/실패/미선택
_bd = Path(_tf.mkdtemp(prefix="batch_"))
for _f in ("CP01.xlsx", "CP03_bad.xlsx", "CP04_unlabeled.xlsx", "TOC01.xlsx"):
    shutil.copy(_RAW / _f, _bd / _f)
# **블록은 사람 화면의 것이다** — 스위트 stdout에 `[FAIL]`이 섞이면 doctor가
# 그것을 스위트의 실패로 센다(계수는 줄머리로 한다). 받아서 검사만 한다.
_buf6 = _io.StringIO()
with _ctx.redirect_stdout(_buf6):
    # 같은 이름이 앞에서 다른 경로(`fixtures/raw`)로 들어왔다 — 개정이라는 명시가 없으면 멈춘다(B102 ⑧ · 기대 변경)
    _rows = IG.ingest_dir(_bd, revise=True)
_out6 = _buf6.getvalue()
_st = {r["doc_id"]: r["status"] for r in _rows}
# 필수 결측은 문서 실패가 아니라 그 행의 missing_field다(B265 — 대응표의 빈 칸의 뜻 「있어야 하는데 없음」) · 문서 단위 실패의
# 화면 · 큐는 test_g3 B61 ③(안전망) · 섞인 폴더의 「그 문서만 실패」는 아래 B224 ⓑ가 잰다
_mf6 = [q for q in store.read(store.QUEUE, []) if q["kind"] == "missing_field" and q["doc_id"] == "CP03_bad"]
show("ingest-dir — 4건 순회 · 성공 3 · 미선택 1(지문 0건) · CP03_bad의 필수 결측은 그 행만 missing_field",
     _st == {"CP01": "성공", "CP03_bad": "성공", "CP04_unlabeled": "성공", "TOC01": "미선택"} and _mf6, f"{_st} · missing_field {len(_mf6)}")
# ── B79 ② — **원본 자리(⓪)와 기록 표기** ──────────────────────────────
# 사내 물음: 「원본 문서도 ONTO_HOME에 있어야 하는 것 아닌가」. 그렇다 — 그리고
# 대장의 표기가 절대 경로면 루트를 옮긴 다음 전건이 「다른 경로」로 뜬다.
_dz = _P.raw("사내", "가지")
_dz.mkdir(parents=True, exist_ok=True)
shutil.copy(_RAW / "CP01.xlsx", _dz / "CP01.xlsx")
_buf79 = _io.StringIO()
with _ctx.redirect_stdout(_buf79):
    _rows79 = IG.main(["--allow-mock", "--revise"])   # 인자 없이 = 원본 자리 전체 · 옮겨 넣은 문서는 개정 명시(B102 ⑧)
_out79 = _buf79.getvalue()
_reg79 = store.read(store.DOC_REGISTRY, {}).get("CP01") or {}
# 기대 변경(B106) — 구판은 화면에 원본 자리 경로가 있는지를 쟀다: 다른 시험(`test_viewer`)이 원본 자리에 남긴
# 파일의 실패 블록이 그 경로를 찍을 때만 초록이던 **회차 간 순서 의존**이었다(단독 실행은 B105 코드로도 붉다).
# 성질로 잰다 — 하위 폴더의 문서가 인입됐고 기록이 그 자리를 가리킨다.
show("② 인자 없는 ingest-dir가 원본 자리를 **재귀로** 돈다 (하위 폴더에 넣는다)",
     str(_reg79.get("source_path") or "").startswith("raw/사내/가지/") and "CP01" in _out79,
     str(_reg79.get("source_path")))
show("② 상태 루트 아래 문서의 기록은 루트 기준 상대다 (절대 경로 0 — 옮겨도 낡지 않는다)",
     not Path(_reg79.get("source_path", "/x")).is_absolute()
     and _reg79["source_path"].startswith("raw/"),
     str(_reg79.get("source_path")))
# 밖의 문서는 절대 경로다 — 옮길 수 있는 자리가 아니다.
_out_reg = store.read(store.DOC_REGISTRY, {}).get("CP04_unlabeled") or {}
show("② 상태 루트 밖의 문서는 절대 경로로 남는다 (되돌릴 기준이 없다)",
     Path(_out_reg.get("source_path", "x")).is_absolute(), str(_out_reg.get("source_path")))
# **루트를 옮겨도 같은 문서다** — 기록이 상대라 비교가 새 루트에서 맞는다.
# (mock 루트는 자리가 고정이므로 루트 갈아 끼우기는 `USE_MOCK=0`으로 잰다 —
#  재는 것은 경로 비교 하나이고 게이트웨이는 필요 없다.)
_moved = Path(_tf.mkdtemp(prefix="b79move_"))
(_moved / "raw" / "사내" / "가지").mkdir(parents=True)
shutil.copy(_RAW / "CP01.xlsx", _moved / "raw" / "사내" / "가지" / "CP01.xlsx")
_keepenv = {k: os.environ.get(k) for k in ("ONTO_HOME", "USE_MOCK")}
try:
    os.environ.update(ONTO_HOME=str(_moved), USE_MOCK="0")
    _P.reset()
    # 기대 변경(B141 ② — 기록의 표기만 상태 루트 기준으로 되돌린다(`recorded`) · 지금 친 경로는 작업 폴더 기준)
    _same79 = (IG._norm_path(_reg79["source_path"], recorded=True)
               == IG._norm_path(_moved / "raw" / "사내" / "가지" / "CP01.xlsx"))
finally:
    for _k, _v in _keepenv.items():
        os.environ.pop(_k, None) if _v is None else os.environ.__setitem__(_k, _v)
    _P.reset()
show("② 루트를 옮겨도 기록이 같은 문서를 가리킨다 (「다른 경로」 경고가 뜨지 않는다)",
     _same79, f"{_reg79['source_path']} ↔ {_moved}")
shutil.rmtree(_moved, ignore_errors=True)
shutil.rmtree(_P.raw(), ignore_errors=True)

# **옛 이름(`docs/`)에 넣은 사람은 0건이 아니라 문면을 본다**(B80 ②).
_old_raw = _P.home() / "docs"
(_old_raw / "사내").mkdir(parents=True, exist_ok=True)
shutil.copy(_RAW / "CP01.xlsx", _old_raw / "사내" / "CP01.xlsx")
try:
    IG._raw_target()
    _msg80 = ""
except SystemExit as e:
    _msg80 = str(e)
show("② 옛 이름에 문서가 있으면 상태 거부다 — 문면이 `mv`를 준다 (0건으로 끝내지 않는다)",
     "raw/`로 바뀌었다" in _msg80 and f"mv {_old_raw}" in _msg80
     and str(_P.raw()) in _msg80, _msg80.splitlines()[:1])
shutil.rmtree(_old_raw, ignore_errors=True)
# 파서가 읽지 않는 포맷만 있으면 「문서가 없다」다 — 기준은 reader.SUPPORTED 하나다.
_P.raw().mkdir(parents=True, exist_ok=True)
(_P.raw() / "메모.txt").write_text("사람의 메모", encoding="utf-8")
try:
    IG._raw_target()
    _msg81 = ""
except SystemExit as e:
    _msg81 = str(e)
show("② 선별 기준은 파서가 읽는 포맷 하나다 (메모·임시파일은 배치가 아니다)",
     "넣을 문서가 없다" in _msg81
     and all(x in _msg81 for x in IG.SUPPORTED), _msg81.splitlines()[:1])
shutil.rmtree(_P.raw(), ignore_errors=True)

with _ctx.redirect_stdout(_io.StringIO()):
    _dry = IG.ingest_dir(_bd, dry_run=True)
show("ingest-dir --dry-run — 전부 선택만/미선택, 인입 0",
     all(r["status"] in ("선택만", "미선택") for r in _dry))
shutil.rmtree(_bd, ignore_errors=True)
for _f in ("CP01", "CP03_bad", "CP04_unlabeled"):
    (_P.parsed() / f"{_f}.json").unlink(missing_ok=True)

# ── B61 ① 상태 거부는 원인과 다음 줄을 낸다 ──────────────────────────────
print("\n■ B61 ① — 상태 거부 문면의 계약 (사람이 치는 자리 전수)")

sys.path.insert(0, str(ROOT / "tests"))
import exits_scan as _EX                                         # noqa: E402

_rows61 = _EX.scan()
_st61 = [r for r in _rows61 if r["mark"] == "상태"]
# ⓑ **상태 거부 전건이 계약을 지킨다** — 원인만 말하고 끝내지 않는다.
def _at61(rows):
    return [r["file"] + ":" + str(r["line"]) for r in rows]


show("①ⓑ 상태 거부 전건에 그대로 칠 수 있는 다음 줄이 있다",
     _st61 and not _EX.broken(_rows61),
     f"상태 {len(_st61)}곳 · 위반 {_at61(_EX.broken(_rows61))}")
# ⓒ **분류 없는 거부가 0이다** — 새 `SystemExit`은 목록에 들거나 사용법으로 표시돼야
# 한다. 이것이 **다음 자리를 잡는 장치**다: 자리마다 고치면 다음 자리에서 또 난다.
show("①ⓒ 분류 없는 SystemExit이 0건이다 (새 거부는 표시해야 통과한다)",
     not _EX.unmarked(_rows61),
     f"{len(_rows61)}곳 전수 · 미분류 {_at61(_EX.unmarked(_rows61))}")
# ⓓ **변이** — 표시 없는 거부를 하나 넣으면 붉어진다(그리고 되돌린다).
# 변이는 **사본 뿌리**에서 한다(레포 소스를 고치지 않는다 — 병렬 회귀의 다른 스위트가 그 파일을 읽는다 · B133)
import tempfile as _tf61                                             # noqa: E402
_root61 = Path(_tf61.mkdtemp(prefix="b61_"))
shutil.copytree(ROOT / "cli", _root61 / "cli", ignore=shutil.ignore_patterns("__pycache__"))
for _f61 in ROOT.glob("*.py"):                                     # 뿌리 진입점(run.py · doctor.py …) — 다음 줄의 파일 꼴이 가리킨다
    shutil.copy2(_f61, _root61 / _f61.name)
_p61 = _root61 / "cli" / "viewer" / "server.py"
_src61 = _p61.read_text(encoding="utf-8")
_p61.write_text(_src61 + '\n\ndef _b61_probe():\n'
                         '    raise SystemExit("표시 없는 거부")\n', encoding="utf-8")
try:
    _mut61 = len(_EX.unmarked(_EX.scan(_root61)))
finally:
    _p61.write_text(_src61, encoding="utf-8")
show("①ⓓ 표시 없는 거부를 하나 넣으면 붉어진다 (되돌리면 초록)",
     _mut61 == 1 and not _EX.unmarked(), f"심었을 때 미분류 {_mut61}건")

# ── B69 ④ 다음 줄의 명령이 **실재하는가** ────────────────────────────────
#
# B68 회차 실측: `python run.py doctor`를 다음 줄로 주던 거부가 있었다 — 그런 명령이
# 없어 치면 `KeyError`다. 스캐너가 **접두만** 봐서 초록이었다. 「그대로 칠 수 있는
# 다음 줄」은 **칠 수 있어야** 계약이다(B61). 문면을 세지 않는다 — 이름의 실재만.
show("④ 다음 줄의 명령이 전부 실재한다 (run.py 명령표 · cli 모듈 · 파일)",
     not _EX.unknown_next(_rows61),
     str([r["file"] + ":" + str(r["line"]) + " " + r["cmd"]
          for r in _EX.unknown_next(_rows61)][:3]))
show("④ 명령 이름의 정본은 run.py의 명령표다 (문면을 읽지 않는다)",
     {"ingest-file", "register", "show"} <= _EX.run_commands() and "scan" not in _EX.run_commands()
     and "doctor" not in _EX.run_commands(), f"{len(_EX.run_commands())}개")
# ⓑ **변이** — 없는 명령을 하나 심으면 붉어진다(그리고 되돌린다).
_src69 = _p61.read_text(encoding="utf-8")
_p61.write_text(_src69 + '\n\ndef _b69_probe():\n'
                         '    raise SystemExit("[viewer] 없다\\n'
                         '  ▶ 다음 줄:\\n     python run.py nosuch")  # [상태]\n',
                encoding="utf-8")
try:
    _mut69 = _EX.unknown_next(_EX.scan(_root61), _root61)
finally:
    _p61.write_text(_src69, encoding="utf-8")
    shutil.rmtree(_root61, ignore_errors=True)
show("④ⓑ 없는 명령을 다음 줄로 주면 붉어진다 (되돌리면 초록)",
     len(_mut69) == 1 and _mut69[0]["cmd"] == "run:nosuch"
     and not _EX.unknown_next(), str([r["cmd"] for r in _mut69]))


# ── B70 ①② — mock 자산은 운영 경로에 섞이지 않는다 · 결손은 막는다 ────────
#
# 이식 직후 사내 화면이 **cp·pfmea·ipqc**를 대조 목록에 띄웠다(실측 열째 — 「mock이랑
# 비교 돌아가는 거 뭐야」). 내장 소재지(픽스처 어댑터 폴더·`schemas/*.json`)가
# `USE_MOCK`과 무관하게 열렸기 때문이다. mock 트랙은 남는다 — 섞이는 것만 걷는다.

# ────────────────────────────────────────────────────────────── B224 산문 기본 어댑터 — 형식으로 고름 · 조각 0 멈춤 · 리허설 LLM 0 · 쪽 자르기
print("\n■ B224 산문 기본 어댑터 — doc_type 하나가 네 형식 · 조각 0은 LLM 앞에서 멈춘다 · 등록 리허설 LLM 0 · 쪽 · 단락 앞 N")
import fitz                                                       # noqa: E402
from openpyxl import Workbook as _WB224                           # noqa: E402
from cli.register import view as _V224                            # noqa: E402
from parser import pipeline as _PL224                             # noqa: E402
from parser.adapters import basic_docx as _BD224, basic_pdf as _BP224   # noqa: E402
from g6_common import _run, _unregister                           # noqa: E402 — `*`는 밑줄 이름을 건너뛴다
_d224 = Path(_tf.mkdtemp(prefix="b224_"))


def _pdf224(name, n, text=True, img=False):
    doc = fitz.open()
    for i in range(1, n + 1):
        pg = doc.new_page()
        if text:
            pg.insert_text((72, 72), f"Notching spec page {i} speed 60 ppm")
        else:
            pg.draw_line((72, 72), (300, 300))                    # 글 층 0 · 그림 0 — 선으로만 그린 쪽
        if img:
            pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 30), 0)
            pix.clear_with(200)
            pg.insert_image(fitz.Rect(72, 120, 232, 240), pixmap=pix)
    doc.save(str(_d224 / name))
    return _d224 / name


_p30, _p250, _pnone = _pdf224("B224P.pdf", 30), _pdf224("B224L.pdf", 250), _pdf224("B224Z.pdf", 3, text=False)
_pimg = _pdf224("B224I.pdf", 3, img=True)
_wb = _WB224()
_wb.active.title = "사양"
for _r, _v in enumerate(["1. 노칭 사양", "1) 기본사양", "속도는 60ppm이다.", "2) 지정사양", "폭은 20mm다."], 1):
    _wb.active.cell(row=_r, column=1, value=_v)
_wb.save(_d224 / "B224X.xlsx")
_reg224 = {"b224pdf": _p30, "b224ppt": _RAW / "PPT_basic.pptx"}
_g224 = {dt: _run("register", "generate", dt, "process", str(f), "--allow-mock") for dt, f in _reg224.items()}
for _dt in _reg224:
    _run("register", "confirm", _dt, "--by", "t", "--allow-mock")
_env224 = {}
with _ctx.redirect_stdout(_io.StringIO()) as _o224:
    for _dt, _f in [("b224pdf", _RAW / "PPT_basic.pptx"), ("b224pdf", _RAW / "DOC01.docx"), ("b224pdf", _d224 / "B224X.xlsx"),
                    ("b224pdf", _p30), ("b224ppt", _p30)]:
        _r224 = IG.ingest_file(_f, doc_type=_dt, split_only=True, sheets="1:prose")
        _pj = _P.parsed(f"{_r224['doc_id']}.json")
        if _pj.exists():
            _env224[(_dt, _f.name)] = json.loads(_pj.read_text(encoding="utf-8"))
show("B224 ⓐ 형식 고름 — PDF로 등록한 기본 어댑터 doc_type 하나에 PPT · Word · 산문 엑셀 · PDF가 각 형식 어댑터로 조각 > 0 · 봉투 doc_type = 등록 "
     "이름 · 선택 근거 줄 · PPT로 등록한 doc_type + PDF도 같다 · 등록 끝 안내 줄",
     len(_env224) == 5 and all(e["doc_type"] == k[0] and e.get("chunks") for k, e in _env224.items())
     and "형식 PPT — 기본 어댑터 basic_ppt (등록 표본은 PDF · 같은 doc_type)" in _o224.getvalue()
     and "형식 PDF — 기본 어댑터 basic_pdf (등록 표본은 PPT · 같은 doc_type)" in _o224.getvalue()
     and all("PDF · PPT · Word · 엑셀 산문을 모두 받는다" in g for g in _g224.values()),
     f"{ {k: (e['doc_type'], len(e.get('chunks') or [])) for k, e in _env224.items()} }")
_calls224 = {}


def _counted(name, ret=None):
    def fn(*a, **k):
        _calls224[name] = _calls224.get(name, 0) + 1
        return ret
    return fn


_SLIDES_AD = _d224 / "llm_slides.py"                              # LLM이 만든 어댑터(창작) — 슬라이드만 읽는다
_SLIDES_AD.write_text('ADAPTER = {"doc_type": "b224llm", "adapter_version": "1", "payload_kind": "prose", "expects": {"split_on": "slide"}}\n\n'
                      'def extract(raw):\n    return [{"source_locator": f"S{s[\'index\']}", "text": s.get("title") or "-"}\n'
                      '            for s in raw.get("slides", [])]\n', encoding="utf-8")
from cli.parse import load_adapter as _load224                    # noqa: E402
_llm224 = _load224(str(_SLIDES_AD))
_rd224 = _counted("판독")
_rd224.key = lambda: {}
_bad = _PL224.parse(_llm224, "B224BAD", str(_p30), closed_list=[], reading=_rd224, summarize=_counted("그림 요약", "s"))
_none = _PL224.parse(_BP224, "B224Z", str(_pnone), closed_list=[], reading=_rd224, summarize=_counted("그림 요약", "s"))
_mix = _d224 / "mix"
_mix.mkdir()
for _f in (_pnone, _p30):
    shutil.copy(_f, _mix / _f.name)
_out = _run("ingest-dir", str(_mix), "--doc-type", "b224pdf", "--allow-mock")
show("B224 ⓑ 멈춤 — 맞지 않는 형식(LLM 어댑터 + PDF) · 글 층 0 · 그림 0 PDF는 추출 뒤 멈추고 판독 · 그림 요약 부름 0 · 사유 문면 · "
     "ingest-dir 섞인 폴더는 그 문서만 실패",
     not _bad.ok and "어댑터는 PDF을 읽지 않는다(읽는 칸 slides)" in _bad.failures[0]["reason"]
     and not _none.ok and "글 층 0쪽 · 그림 0 — 조각이 없다" in _none.failures[0]["reason"] and not _calls224
     and "실패 1" in _out and "성공" in _out,
     f"{_bad.failures[0]['reason'][:60] if _bad.failures else '-'} ‖ {_none.failures[0]['reason'][:40] if _none.failures else '-'} ‖ "
     f"부름 {_calls224} ‖ " + next((ln.strip() for ln in _out.splitlines() if "일괄 투입 결과" in ln), _out[-120:]))
_inj = lambda: {"summarize": _counted("그림 요약", "s"), "map_structure": _counted("구조 지도"), "structure": _counted("구조"),   # noqa: E731
                "deck": _counted("덱"), "reading": None, "capture": False, "pick_coord": None}
_inj0, _V224.injections = _V224.injections, _inj
_basic_mod = _load224(str(_P.adapters("b224ppt.py")))
_GEN_AD = _d224 / "llm_pdf.py"                                    # LLM이 만든 어댑터 꼴(창작 — 위임 래퍼 한 줄이 아니다)
_GEN_AD.write_text('from parser.adapters import basic_pdf as _b\n\nADAPTER = {**_b.ADAPTER, "doc_type": "b224gen"}\n\n\n'
                   'def extract(raw):\n    return _b.extract(raw)\n', encoding="utf-8")
with _ctx.redirect_stdout(_io.StringIO()) as _rv:
    _V224._review_parse(_basic_mod, [str(_RAW / "PPT_basic.pptx"), str(_pimg)], 200, {}, False, False)   # 생성의 뷰(추출 리허설 끔)
    _basic_calls = dict(_calls224)
    _V224._review_parse(_load224(str(_GEN_AD)), [str(_pimg)], 200, {}, False, False)
_V224.injections = _inj0
show("B224 ⓒ 등록 리허설 — 기본 어댑터면 그림 요약 · 덱 · 구조 · 구조 지도 부름 0 · 「리허설은 분할 · 경로만(LLM 0)」 · LLM이 만든 어댑터는 "
     "지금 그대로(주입이 불린다) · 기본 어댑터 등록 명령의 LLM 사용량 0회",
     _basic_calls == {} and sum(_calls224.values()) > 0 and "리허설은 분할 · 경로만(LLM 0)" in _rv.getvalue()
     and all("LLM 사용량 — 이 명령에서 호출 0회" in g for g in _g224.values()),
     f"기본 {_basic_calls} · LLM 어댑터 {_calls224}")
_cut = _PL224.parse(_BP224, "B224L", str(_p250), closed_list=[], max_rows=200)
_cutw = _PL224.parse(_BD224, "B224W", str(_RAW / "DOC01.docx"), closed_list=[], max_rows=2)
show("B224 ⓓ 자르기 — 250쪽 PDF 리허설은 앞 200쪽(부분 리허설 표시 · 쪽 번호 ≤ 200) · Word 단락도 앞 N",
     _cut.report["rehearsal"] == {"max_rows": 200, "full_rows": 250, "truncated": True}
     and max((c.get("meta") or {}).get("page") or 0 for c in _cut.envelope["chunks"]) == 200
     and (_cutw.report["rehearsal"] or {}).get("truncated"), f"{_cut.report['rehearsal']} · Word {_cutw.report['rehearsal']}")
for _dt in _reg224:
    shutil.rmtree(_P.review(_dt), ignore_errors=True)
    _unregister(_dt)
shutil.rmtree(_d224, ignore_errors=True)

done()
