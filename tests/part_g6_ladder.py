# -*- coding: utf-8 -*-
"""G6 — **산문 구조의 재료** — 줄 이름표(시작 열 · 들여쓰기 · 꼴 서명 · 서수) · Word 읽기(자동 번호 · 목차 필드 거름 · 문서 제목) · 파싱 경계
(B132 · B134 · B138 — 문서 사다리 · 시트 확인 · 목차 초안의 어서션은 B236에서 그 길과 함께 지웠다 · 새 길의 판단은 `part_g6_sheet_tree`).

창작 표본(수치는 근거가 아니다 [정정] 50). 완료판정 하나에 대표 어서션 하나:
  ⓐ 재료 — 시작 열 · 들여쓰기 깊이 · 서명 · 서수 · 빈 행 뒤 · 다른 열의 제목이 줄에 · 한 열 시트는 줄이 셀 글 그대로
  ⓑ 서명 — 여섯 예가 정해 둔 꼴 목록 없이 · 두 벌 패턴 0
  B134 — 구조 함수 안의 TypeError는 파싱 실패 · 지도 훅을 받지 않는 옛 꼴 어댑터는 그대로 파싱
  B138 — Word 자동 번호가 보이는 번호 글로 · 목차 필드 줄은 청크에 0 · 문서 제목 줄
"""
from __future__ import annotations

import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g65_common import *          # noqa: F401,F403 — 바닥은 하나다
from g65_common import _P, done   # noqa: F401

from fake_gateway import Live                            # noqa: E402
from openpyxl import Workbook                            # noqa: E402
import contextlib                                        # noqa: E402
import run as RUN                                        # noqa: E402
from core.build import structure as ST                   # noqa: E402
from parser import pipeline, sig as SG, struct_map, struct_rule as SR   # noqa: E402
from parser.reader import read                           # noqa: E402
from parser.adapters import basic_prose_xlsx as BX       # noqa: E402
TMP = Path(tempfile.mkdtemp(prefix="b132_"))
DID, S1, S2 = "B132L", "공정별 상세사양", "검사 사양"
LONG = "다.패키징 unit — 파우치 포밍 · 스택 삽입 · 사이드 실링 · 전해액 주액"
#: `(행, 열, 글)` — 단계마다 다른 열(A 번호 · B 소제목 · C 본문) · 번호 뒤 띄어쓰기 섞임 · 앞 공백 · 판단 필요 넷(ⓑ 8행 · ⓐ 10행 ·
#: ⓒ 17행 · ⓓ 20행)
ROWS = {S1: [(1, "A", "6.공정별 상세사양"), (2, "A", "가."), (2, "B", "노칭 unit"), (3, "B", "1)기본사양"),
             (4, "C", "속도는 60ppm이다."), (5, "B", "2)지정사양"), (6, "B", "   A.입고전 검수"), (7, "C", "외관을 본다."),
             (8, "A", "B.입고후 검수"), (9, "C", "치수를 잰다."), (10, "A", "■ 참고"), (11, "C", "참고 본문이다."),
             (12, "A", "나.스태킹 unit"), (13, "B", "1) 기본사양"), (14, "C", "장력은 30N이다."), (15, "B", "2) 지정사양"),
             (16, "C", "폭은 20mm다."), (17, "B", "4) 검수방법"), (18, "C", "검수 본문이다."), (20, "C", "비고"),
             (21, "C", "비고 본문이다."), (22, "A", LONG), (23, "C", "패키징 본문이다.")],
        S2: [(1, "A", "7.검사 사양"), (2, "A", "가.검사 unit"), (3, "B", "1)주기"), (4, "C", "주기는 매일이다."),
             (5, "A", "■ 참고"), (6, "C", "둘째 참고 본문이다.")]}


def _xlsx():
    wb = Workbook()
    wb.remove(wb.active)
    for name, cells in ROWS.items():
        ws = wb.create_sheet(title=name)
        for r, c, v in cells:
            ws[f"{c}{r}"] = v
    p = TMP / f"{DID}.xlsx"
    wb.save(p)
    return p


def _parse(p):
    return pipeline.parse(BX, DID, str(p), closed_list=[], sheet_roles={S1: "prose", S2: "prose"}, structure=ST.structurer())


with contextlib.redirect_stdout(io.StringIO()):
    init.init(fresh_=True, all_=True)
    RUN.cmd_bootstrap([])
ST.confirmed_path().unlink(missing_ok=True)
_x = _xlsx()

# ────────────────────────────────────────────────────────────── ⓐ 재료 · ⓑ 서명
print("\n■ ⓐ 재료 · ⓑ 꼴 서명")
_sh = next(s for s in read(str(_x))["sheets"] if s["name"] == S1)
_l, _rw, _m = BX._rows_of(_sh)
_lab = {x["row"]: x for x in SR.labels(S1, _l, _rw, BX._marks(_m), True, _m)}
_toc = next(s for s in read(str(ROOT / "tests" / "fixtures" / "raw" / "TOC01.xlsx"))["sheets"])
_col = BX._content_column(_toc)
_one = [(int(a[len(_col):]), str(v).strip()) for a, v in (_toc.get("cells") or {}).items()
        if a.startswith(_col) and a[len(_col):].isdigit() and str(v).strip()]
show("ⓐ 재료 — 시작 열 · 들여쓰기 깊이(열 · 앞 공백) · 서명 · 서수 · 빈 행 뒤 · 다른 열의 제목이 줄에(「가. | 노칭 unit」) · "
     "한 열 시트는 줄이 셀 글 그대로",
     [(_lab[r]["col"], _lab[r]["depth"]) for r in (1, 3, 6, 4)] == [("A", 0), ("B", 1), ("B", 2), ("C", 3)]
     and (_lab[3]["sig"], _lab[3]["ord"], _lab[8]["sig"], _lab[8]["ord"]) == ("9)", 1, "A.", 2)
     and _lab[20]["gap"] and not _lab[21]["gap"] and _lab[2]["text"] == "가. | 노칭 unit"
     and sorted(BX._rows_of(_toc)[0]) == sorted(_one),
     f"{[(r, _lab[r]['col'], _lab[r]['depth'], _lab[r]['sig']) for r in (1, 2, 3, 6, 8, 20)]}")
_six = {"1.기본사양": ("9.", 1), "(가) 범위": ("(가)", 1), "4)검수방법": ("9)", 4), "1-1 공급부": ("9-9", 1),
        "■ 개요": ("■", None), "b. 지정": ("a.", 2), "1. 기본사양": ("9.", 1)}
show("ⓑ 서명 — 여섯 예(띄어쓰기 · 길이와 무관)가 서명 · 서수로 선다 · 번호 패턴 두 벌(`HEADING_FAMILIES` · `NUMBER_SHAPES`) 0",
     all(SG.signature(t) == v for t, v in _six.items()) and SG.signature("1.기본사양 " + "가" * 80) == ("9.", 1)
     and not any(hasattr(struct_map, n) for n in ("HEADING_FAMILIES", "NUMBER_SHAPES", "heading_family")),
     str({t: SG.signature(t) for t in _six}))


# ────────────────────────────────────────────────────────────── 코드의 오류 · 옛 꼴 어댑터 (B134)
print("\n■ B134 — 코드의 TypeError는 파싱 실패 · 훅 없는 옛 꼴 어댑터")

def _type_error(_b):
    raise TypeError("B134 시험 — 구조 함수 안의 TypeError")


with Live(by={"structure": _type_error}):
    _rt = _parse(_x)
show("B134 ⓒ 구조 함수 안에서 TypeError → 파싱 실패이고 사유에 TypeError가 보인다(구조 없는 성공 0)",
     not _rt.ok and any("TypeError" in f["reason"] for f in _rt.failures) and not _rt.envelope,
     f"ok {_rt.ok} · {[f['reason'][:80] for f in _rt.failures]}")
struct_map.invalidate(DID)


class _OldAdapter:
    """지도 훅을 받지 않는 옛 꼴 어댑터(시험 사본 — `extract(raw)`)."""
    ADAPTER = BX.ADAPTER

    @staticmethod
    def extract(raw):
        return BX.extract(raw)


_ro = pipeline.parse(_OldAdapter, DID, str(_x), closed_list=[], sheet_roles={S1: "prose", S2: "prose"},
                     structure=ST.structurer())
show("B134 ⓓ 지도 훅을 받지 않는 옛 꼴 어댑터가 지금처럼 파싱된다(훅 없이 · 청크가 선다)",
     _ro.ok and len(_ro.envelope["chunks"]) > 0 and "structure" not in _ro.report,
     f"ok {_ro.ok} · 청크 {len((_ro.envelope or {}).get('chunks') or [])} · {_ro.failures[:1]}")
struct_map.invalidate(DID)

# ────────────────────────────────────────────────────────────── B138 — Word 목차 재료 (판단은 B137 함수 그대로)
print("\n■ B138 — Word: 자동 번호 되살리기 · 목록 수준 · 스타일 표시 · 목차 필드 거름 · 문서 제목 · 개요 먼저")
import zipfile                                            # noqa: E402
from parser.adapters import basic_docx as BD              # noqa: E402
_WNS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _wp(text="", style=None, num=None, runs=None):
    """문단 하나 — `num`은 `(numId, ilvl)` · `runs`는 날 런 XML(필드 문자 · 명령)."""
    ppr = (f'<w:pStyle w:val="{style}"/>' if style else "") + (
        f'<w:numPr><w:ilvl w:val="{num[1]}"/><w:numId w:val="{num[0]}"/></w:numPr>' if num else "")
    return f"<w:p>{f'<w:pPr>{ppr}</w:pPr>' if ppr else ''}{runs or ''}{f'<w:r><w:t>{text}</w:t></w:r>' if text else ''}</w:p>"


def _lvl(il, fmt, txt):
    return f'<w:lvl w:ilvl="{il}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/><w:lvlText w:val="{txt}"/></w:lvl>'


def _wdoc(path, body, styles, numbering, title=None):
    """표준 라이브러리로 docx(창작 표본 — python-docx 0) · 번호 정의 · 스타일 · 문서 속성 제목."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
                   'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{_WNS}"><w:body>{body}'
                   '</w:body></w:document>')
        z.writestr("word/styles.xml", f'<?xml version="1.0" encoding="UTF-8"?><w:styles xmlns:w="{_WNS}">{styles}</w:styles>')
        z.writestr("word/numbering.xml", f'<?xml version="1.0" encoding="UTF-8"?><w:numbering xmlns:w="{_WNS}">{numbering}'
                   '</w:numbering>')
        if title:
            z.writestr("docProps/core.xml", '<?xml version="1.0" encoding="UTF-8"?><cp:coreProperties xmlns:cp="http://'
                       'schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/'
                       f'1.1/"><dc:title>{title}</dc:title></cp:coreProperties>')
    return path


_STY = ('<w:style w:type="paragraph" w:default="1" w:styleId="a"><w:name w:val="바탕글"/></w:style>'
        '<w:style w:type="paragraph" w:styleId="L2"><w:name w:val="목록 2"/><w:basedOn w:val="a"/>'
        '<w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr></w:pPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="H1"><w:name w:val="제목 1"/><w:pPr><w:outlineLvl w:val="0"/>'
        '<w:numPr><w:numId w:val="3"/></w:numPr></w:pPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="H2"><w:name w:val="제목 2"/><w:pPr><w:outlineLvl w:val="1"/>'
        '<w:numPr><w:ilvl w:val="1"/><w:numId w:val="3"/></w:numPr></w:pPr></w:style>')
_NUM = ('<w:abstractNum w:abstractNumId="1">' + _lvl(0, "decimal", "%1.") + _lvl(1, "ganada", "%2.") + _lvl(2, "decimal", "%3)")
        + '</w:abstractNum><w:abstractNum w:abstractNumId="2">' + _lvl(0, "koreanCounting", "%1.") + '</w:abstractNum>'
        '<w:abstractNum w:abstractNumId="3">' + _lvl(0, "decimal", "%1.") + _lvl(1, "decimal", "%1.%2.") + '</w:abstractNum>'
        '<w:abstractNum w:abstractNumId="4">' + _lvl(0, "decimal", "%1)") + '</w:abstractNum>'
        + "".join(f'<w:num w:numId="{n}"><w:abstractNumId w:val="{n}"/></w:num>' for n in (1, 2, 3, 4)))
_FLD = ('<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> TOC \\o "1-3" \\h </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>')
# A — 개요 없음 · 자동 번호(문단 직접 1 · 스타일 상속 2 — 목록 2) · 문서 앞 목차 필드 둘 · 첫 문단 = 파일 이름(공백 다름) · 모르는 꼴 하나
_xa = _wdoc(TMP / "이송사양서.docx", "".join([
    _wp("이송 사양서"), _wp("1. 이송 물류 …… 2", runs=_FLD), _wp("가. 기본사양 …… 2"),
    _wp(runs='<w:r><w:fldChar w:fldCharType="end"/></w:r>'),
    _wp("이송 물류", num=(1, 0)), _wp("기본사양", style="L2"), _wp("속도는 60ppm이다."), _wp("검수", num=(1, 2)),
    _wp("검수는 매일 한다."), _wp("지정사양", style="L2"), _wp("폭은 20mm다."), _wp("적재", num=(1, 0)), _wp("기본사양", style="L2"),
    _wp("장력은 30N이다."), _wp("특수 항목", num=(2, 0)), _wp("특수 본문이다.")]), _STY, _NUM)
_ra = read(str(_xa))
_pa = {p["index"]: p for p in _ra["paragraphs"]}
_txt = [p["text"] for p in _ra["paragraphs"]]
show("B138 ⓐ 자동 번호 — 「1. › 가. › 1)」(문단 직접 · 스타일 상속)이 보이는 번호 글로 · 아래 단은 위 단이 바뀌면 다시(「2. 적재」 뒤 「가.」) · "
     "모르는 꼴은 「자동 번호 · 수준 1」 + 판단 필요",
     [t for t in _txt if t.endswith(("물류", "기본사양", "검수", "지정사양", "적재"))]
     == ["1. 이송 물류", "가. 기본사양", "1) 검수", "나. 지정사양", "2. 적재", "가. 기본사양"]
     and any(p.get("num_unknown") and p["text"] == "특수 항목" for p in _pa.values())
     and "자동 번호 · 수준 1" in (BD._marks(_ra).get(next(i for i, p in _pa.items() if p["text"] == "특수 항목")) or []),
     str(_txt[:9]))
struct_map.invalidate("B138A")
_wa = pipeline.parse(BD, "B138A", str(_xa), closed_list=[], structure=ST.structurer())
_ch8 = " ".join(c["text"] for c in _wa.envelope["chunks"])
show("B138 ⓒ 목차 필드 — 문서 앞 목차 필드의 줄(2)은 읽기에서 걸러져 청크에 0",
     _ra.get("toc_field_lines") == 2 and "…… 2" not in _ch8, f"거름 {_ra.get('toc_field_lines')} · 청크에 남은 목차 줄 {'…… 2' in _ch8}")
_one = lambda t, title=None, name="이송사양서.docx": {"path": name, "title": title, "paragraphs": [  # noqa: E731
    {"index": 1, "kind": "para", "text": t}]}
show("B138 ⓓ 문서 제목 — 파일 이름과 같은 첫 문단(공백 다름 · 번호 붙임)과 문서 속성 제목과 같은 첫 문단이 문서 제목 · 다른 글이면 없음",
     BD._title(_one("1. 이송사양서")) == 1 and BD._title(_one("이송 설비 사양", "이송 설비 사양", "x.docx")) == 1
     and BD._title(_one("개요")) is None, str([BD._title(_one(t)) for t in ("1. 이송사양서", "개요")]))

done()
