# -*- coding: utf-8 -*-
"""칸 2.1 — 파서 공용 코어 — reader (포맷별 원시 추출)

파서_명세 §3: 포맷 의존은 reader에만 격리한다. doc_type 의존은 adapter에만.
reader는 사람이 1회 작성·유지하는 공용 코드이며 LLM 생성 대상이 아니다.

출력 계약 (adapter의 extract(raw)가 받는 것):

xlsx →
{
  "format": "xlsx",
  "path": "...",
  "sheets": [{
      "name":    str,
      "max_row": int, "max_col": int,
      "cells":   {"A1": value, ...},        # 값이 있는 셀만. 병합은 **전개하지 않음**
      "merged":  ["A4:A31", "B4:B5", ...],  # 병합 범위 원본
      "indent":  {"A5": 3, ...},            # 들여쓰기 수준 (0이 아닌 셀만)
      "bold":    ["A1", "A3", ...],         # 굵은 셀
      "size":    {"A1": 14.0, ...},          # 글자 크기 · "fill": {"A1": "FFFFFF00"} 채우기(단색) — 보조 표시(B132 ①)
      "color":   {"A1": "FFFF0000", ...},     # 글자색(검정 · 자동 밖만 — rgb 또는 "theme<n>") — 보조 표시(B137 ③)
      "images":  [{"cell": "A17", "ref": "img_001", "mime": "image/png"}, ...],
  }],
  "_images": {"img_001": (b"…", "image/png")},  # 그림이 있을 때만 (B88 ① — zip에서 직접)
}

docx → `parser.ooxml.read_docx` (B88 ② — 본문 순서의 문단·표 행·그림)

pptx →
{
  "format": "pptx",
  "path": "...",
  "deck_title": "덱 제목",
  "slides": [{
      "index":  1,
      "hidden": False,                      # 숨김 슬라이드 — 어댑터가 거른다
      "title":  "노칭 설비 구성",             # 제목 플레이스홀더 (없으면 "")
      "layout": "Title and Content",        # 구획 헤더 판정에 쓴다
      "shapes": [                           # **시각 순서**(top→left) · 닫힌 8종 · 상자마다 left·top·width·height(EMU — B156 ①)
        {"id": "S1-T1",  "kind": "title",    "text": "…"},
        {"id": "S1-TB1", "kind": "table",    "text": "A | B\n1 | 2", "rows": 5, "cols": 2},
        {"id": "S1-CH1", "kind": "chart",    "text": "[차트: …] …", "chart_type": "LINE"},
        {"id": "S1-P1",  "kind": "picture",  "image_ref": "S1-P1",
                         "mime": "image/png", "bytes_len": 48213},
        {"id": "S1-SA1", "kind": "smartart", "text": "…"},
      ],
      "notes": "",
      "unresolved_reasons": [],
  }],
  "_images": {"S1-P1": (b"…", "image/png")},   # **바이트는 여기만** — 계약 JSON에
                                               # 나가지 않는다(문서 5 §5.2-2)
}

pdf →
{
  "format": "pdf",
  "path": "...",
  "toc":   [{"level": 1, "title": "1. 노칭", "page": 1}, ...],   # 없으면 []
  "pages": [{"index": 1, "text": "쪽 전문", "images": [{…picture 레코드…}]}],
  "_images": {"P1-P1": (b"…", "image/png")},
}
"""
import logging
import os
import re
import unicodedata

from .normalizer import _col

_LOG = logging.getLogger("onto.parser.reader")


# ---------------------------------------------------------------- 선택 의존 (B86 ④)
class MissingDependency(ImportError):
    """**선택 의존이 없다** — 문면이 무엇을 설치하면 되는지 말한다 (B86 ④).

    사내 실측(2026-09-23): 새 코드 폴더(= 새 파이썬 환경)에서 `openpyxl`이 없자 인입이
    `ModuleNotFoundError`로 죽었다 — 원인은 적혀 있었지만 **무엇을 치면 되는지**가
    없었다. ImportError의 하위라 잡던 자리는 그대로 잡는다.
    """


def _need(module, pip_name, ext):
    """포맷별 선택 의존을 **한 자리에서** 부른다 — 없으면 설치 줄을 싣고 실패한다."""
    import importlib
    try:
        return importlib.import_module(module)
    except ImportError as e:
        raise MissingDependency(
            f"`{ext}`를 읽으려면 `{pip_name}`이 필요하다 — pip install {pip_name}") from e


#: 글자색에서 「기본」으로 읽는 값 — 검정(rgb) · 글자 기본 테마(dk1 = 1) · 자동 — 색 표시를 달지 않는다
_PLAIN_COLORS = ("FF000000", "00000000", "theme1")


def _font_color(font):
    """셀 글자색 — rgb(`FFFF0000`) 또는 테마(`theme4`) · 기본(검정 · 자동)이면 None (B137 ③ — 보조 표시)."""
    col = getattr(font, "color", None) if font is not None else None
    if col is None:
        return None
    kind = getattr(col, "type", None)
    if kind == "rgb" and isinstance(getattr(col, "rgb", None), str):
        v = col.rgb
    elif kind == "theme" and isinstance(getattr(col, "theme", None), int):
        v = f"theme{col.theme}"
    else:
        return None
    return None if v in _PLAIN_COLORS else v


def read_xlsx(path):
    """**import는 함수 안이다** (문서 7 §7.1 선택 의존의 지연 import 격리).

    최상단 import면 `parser.reader`를 import하는 것만으로 openpyxl이 필요해진다 —
    그러면 패키지 미설치 환경에서 **모델 없는 전체 실행**이 ImportError로 죽어
    "외부 의존 없이 전체가 동작한다"(문서 1 B12)가 **실측으로** 깨진다. 문면상
    "요구하지 않는다"까지만 두면 최상단 import가 위반이 아니게 되는 것이 그 구멍이다.
    같은 파일의 `read_pptx`가 이미 이 형태다.
    """
    import warnings
    _need("openpyxl", "openpyxl", ".xlsx")
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter

    # **읽기 경고는 잡아서 사실로 바꾼다**(B86 ④) — 날것의 경고(`WMF image format is
    # not supported …`)가 화면에 흘렀고, 사람이 알 정보는 「그림이 빠졌다」 하나였다.
    # 원문은 로그로 가고, 보고에는 수만 남는다.
    with warnings.catch_warnings(record=True) as _caught:
        warnings.simplefilter("always")
        wb = load_workbook(path, data_only=True)
    read_warnings = [str(w.message) for w in _caught]
    for _m in read_warnings:
        _LOG.info("xlsx 읽기 경고 — %s · %s", path, _m)
    # **그림은 zip에서 직접 뜬다**(B88 ①) — openpyxl은 위치만 주고 WMF·EMF는 버린다.
    # 그래서 openpyxl의 「그림을 버렸다」 경고는 더 이상 버림이 아니다(로그에만 남는다).
    # 모델이 받지 못하는 형식의 변환과 「건너뜀」은 파이프라인이 정한다.
    from . import ooxml
    zimgs = ooxml.xlsx_images(path)
    all_images, n_img, groups = {}, 0, {}
    sheets = []
    for ws in wb.worksheets:
        cells, indent, bold, size, fill, color = {}, {}, [], {}, {}, {}
        for row in ws.iter_rows():
            for c in row:
                if c.value is None:
                    continue
                addr = f"{get_column_letter(c.column)}{c.row}"
                cells[addr] = c.value
                ind = getattr(c.alignment, "indent", 0) or 0
                if ind:
                    indent[addr] = int(ind)
                if c.font and c.font.bold:
                    bold.append(addr)
                if c.font and c.font.sz:                  # 글자 크기 · 채우기 — 보조 표시(B132 ① · 단 신호가 아니다)
                    size[addr] = float(c.font.sz)
                fg = getattr(getattr(c, "fill", None), "fgColor", None)
                if getattr(c.fill, "fill_type", None) == "solid" and getattr(fg, "rgb", None) and isinstance(fg.rgb, str):
                    fill[addr] = fg.rgb
                fc = _font_color(c.font)
                if fc:
                    color[addr] = fc
        images = []
        got = zimgs.get(ws.title, [])
        for grp in ooxml.image_groups([(at["anchor"], at["span"]) for _c, _b, _m, at in got]):
            # **그림 묶음 하나 = 그림 항목 하나**(B195 ④) — 같은 앵커 · 셀 범위가 겹치거나 맞닿는 그림 · 바이트는 첫 그림(합성은
            # 실호출 요약 직전 — `_groups` · 선택 의존을 mock 길에 들이지 않는다) · 하나뿐인 묶음은 지금 모양 그대로
            n_img += 1
            ref = f"img_{n_img:03d}"              # 문서 전체에서 하나 — 시트를 넘어 겹치지 않는다
            cell, blob, mime, _at = got[grp[0]]
            all_images[ref] = (blob, mime)
            images.append({"cell": cell, "ref": ref, "mime": mime,
                           **({"cells": [got[i][0] for i in grp]} if len(grp) > 1 else {})})
            if len(grp) > 1:
                groups[ref] = [(got[i][1], got[i][2], got[i][3]["span"]) for i in grp]
        sheet = {
            "name": ws.title,
            "max_row": ws.max_row, "max_col": ws.max_column,
            "cells": cells,
            "merged": [str(r) for r in ws.merged_cells.ranges],
            "indent": indent,
            "bold": bold,
            "size": size,
            "fill": fill,
            "color": color,
            "images": images,
        }
        # **숨김 시트**(B112 ② — 사내: 숨김 시트의 다른 공정 내용이 prose로 들어갔다) · 키는 **숨김일 때만** —
        # 보이는 시트만인 문서의 판독 결과는 한 바이트도 바뀌지 않는다. 값은 openpyxl 그대로(hidden · veryHidden).
        if (ws.sheet_state or "visible") != "visible":
            sheet["state"] = ws.sheet_state
        sheets.append(sheet)
    out = {"format": "xlsx", "path": path, "sheets": sheets}
    if all_images:
        # 키는 **있을 때만** — 그림 없는 문서의 판독 결과가 한 바이트도 바뀌지 않는다.
        out["_images"] = all_images
    if groups:
        out["_groups"] = groups                   # 그림 묶음의 그림들 `{ref: [(바이트, mime, span)]}` (B195 ④)
    return out


# ---------------------------------------------------------------- pptx
# **리더가 안에서 쓰는 종류**다 — 계약으로 나가는 이름이 아니다.
# 계약 A `meta.shape_kind`의 닫힌 8종은 `parser/validator.py::SHAPE_KINDS`이고,
# 거기에 `subtitle`은 없다. 부제는 본문에 합쳐져 나가므로 계약에 닿지 않는다.

# id 접두 — `S8-TB1`처럼 **원본에서 다시 열 수 있는 좌표**를 만든다(문서 6 §6.4-5).
_KIND_TAG = {"title": "T", "subtitle": "ST", "text": "B", "table": "TB",
             "chart": "CH", "picture": "P", "smartart": "SA"}

_A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _pos(sh):
    """(top, left) — **시각 순서**로 정렬하기 위한 좌표.

    좌표가 없는 shape(자동 배치)는 맨 뒤로 보낸다. XML 순서는 사람이 본 순서와
    다르다 — 나중에 옮긴 상자가 XML 앞에 남아 있는 일이 흔하고, 그대로 읽으면
    근거의 순서가 화면과 어긋난다.
    """
    top = getattr(sh, "top", None)
    left = getattr(sh, "left", None)
    return (top if top is not None else 1 << 40,
            left if left is not None else 1 << 40)


#: 그룹 안 좌표를 모를 때(그룹 변환을 못 읽음) — 위치 · 크기 칸은 비운다(지어내지 않는다)
_NO_XF = "?"


def _geom(sh, xf=None):
    """상자의 **위치 · 크기**(B156 ① — 슬라이드 좌표 EMU) — 그룹 안 상자는 그룹 변환(`_group_xf`)을 거친다 · 모르면 칸이 None."""
    v = [getattr(sh, k, None) for k in ("left", "top", "width", "height")]
    if xf == _NO_XF or any(x is None for x in v):
        return {"left": None, "top": None, "width": None, "height": None}
    if callable(xf):
        v = xf(*v)
    return dict(zip(("left", "top", "width", "height"), (int(round(x)) for x in v)))


def _group_xf(sh, outer=None):
    """그룹 안 좌표 → 바깥 좌표의 사상(`a:xfrm`의 off · ext · chOff · chExt) — 못 읽으면 `_NO_XF`."""
    if outer == _NO_XF:
        return _NO_XF
    try:
        x = sh._element.grpSpPr.find(f"{_A_NS}xfrm")
        (ox, oy), (ex, ey) = [(int(e.get(a)), int(e.get(b))) for e, a, b in
                              ((x.find(f"{_A_NS}off"), "x", "y"), (x.find(f"{_A_NS}ext"), "cx", "cy"))]
        (cx, cy), (cw, ch) = [(int(e.get(a)), int(e.get(b))) for e, a, b in
                              ((x.find(f"{_A_NS}chOff"), "x", "y"), (x.find(f"{_A_NS}chExt"), "cx", "cy"))]
    except Exception:                                       # noqa: BLE001 — 그 그룹 안 상자는 위치 칸 0
        return _NO_XF
    sx, sy = (ex / cw if cw else 1.0), (ey / ch if ch else 1.0)

    def f(left, top, width, height):
        v = (ox + (left - cx) * sx, oy + (top - cy) * sy, width * sx, height * sy)
        return outer(*v) if callable(outer) else v
    return f


def _table_text(sh):
    """표 → 행 단위 ` | ` 이음. **병합은 전개하지 않는다** — 원문 위치 그대로.

    전개하면 파서가 「이 값이 이 행에도 해당한다」는 판정을 한 것이 된다. 그것은
    normalizer의 규약이 정할 일이고 포맷 판독의 몫이 아니다(A1 — 파서는 의미를
    판정하지 않는다). 빈 칸은 빈 문자열로 남겨 자리를 지킨다.
    """
    t = sh.table
    rows = []
    for r in t.rows:
        rows.append(" | ".join((c.text or "").strip().replace("\n", " ")
                               for c in r.cells))
    n_cols = len(t.columns._gridCol_lst) if hasattr(t.columns, "_gridCol_lst") else 0
    return "\n".join(rows), len(t.rows), (n_cols or (len(t.rows[0].cells) if t.rows else 0))


def _chart_text(sh):
    """차트 → 제목·축 제목·카테고리·계열 값을 **텍스트 표**로.

    **그림으로 찍어 요약하지 않는다**(문서 6 §6.4-5) — 값이 있는데 요약을 쓰면
    정확도를 버린다. 값은 **있는 그대로** 싣는다(반올림 금지).
    """
    ch = sh.chart
    try:
        ctype = str(ch.chart_type).split()[0]
    except Exception:                                       # noqa: BLE001
        ctype = "?"
    title = ""
    try:
        if ch.has_title:
            title = ch.chart_title.text_frame.text.strip()
    except Exception:                                       # noqa: BLE001
        pass
    axes = []
    for attr, tag in (("category_axis", "X"), ("value_axis", "Y")):
        try:
            ax = getattr(ch, attr)
            if ax.has_title:
                axes.append(f"{tag} {ax.axis_title.text_frame.text.strip()}")
        except Exception:                                   # noqa: BLE001
            continue
    head = f"[차트: {title or '제목 없음'}]"
    meta = " · ".join([f"종류 {ctype}"] + axes)

    cats, series = [], []
    try:
        for plot in ch.plots:
            cats = [str(c) for c in plot.categories]
            break
    except Exception:                                       # noqa: BLE001
        cats = []
    try:
        for s in ch.series:
            series.append((s.name, list(s.values)))
    except Exception:                                       # noqa: BLE001
        series = []

    if not series:
        # 외부 링크 차트는 값이 워크북에 없다 — **없다고 적는다**(빈 채로 두면
        # 「값이 0이다」와 구분되지 않는다).
        return f"{head} {meta} — 값 없음".strip(), ctype

    lines = [f"{head} {meta}".strip()]
    for i, cat in enumerate(cats or range(len(series[0][1]))):
        parts = []
        for name, vals in series:
            v = vals[i] if i < len(vals) else None
            parts.append(f"{name} {'' if v is None else v}".strip())
        lines.append(f"{cat}: " + " · ".join(parts))
    if not cats:
        for name, vals in series:
            lines.append(f"{name}: " + " · ".join("" if v is None else str(v) for v in vals))
    return "\n".join(lines), ctype


def _smartart_text(sh, slide):
    """SmartArt(diagram) 텍스트 — `python-pptx`가 열지 않으므로 파트를 직접 연다.

    graphicFrame의 rel에서 `diagramData` 파트를 찾아 `<a:t>`를 **문서 순서대로**
    잇는다. 실패하면 빈 텍스트로 두고 사유를 남긴다 — 조용히 빠뜨리지 않는다.
    """
    try:
        el = sh._element
        rids = [v for k, v in el.attrib.items() if k.endswith("}dm") or k.endswith("}relId")]
        blip = el.findall(f".//{{http://schemas.openxmlformats.org/drawingml/2006/diagram}}relIds")
        for b in blip:
            rids += [v for k, v in b.attrib.items()]
        part = slide.part
        for rid in rids:
            try:
                target = part.rels[rid].target_part
            except Exception:                               # noqa: BLE001
                continue
            if "diagramData" not in target.partname and "data" not in str(target.partname):
                continue
            from lxml import etree
            root = etree.fromstring(target.blob)
            texts = [t.text for t in root.iter(f"{_A_NS}t") if t.text and t.text.strip()]
            if texts:
                return "\n".join(x.strip() for x in texts), None
        return "", "SmartArt 다이어그램 파트를 찾지 못했다"
    except Exception as e:                                  # noqa: BLE001
        return "", f"SmartArt 판독 실패: {type(e).__name__}"


def _shape_kind(sh):
    """플레이스홀더 타입으로 title/subtitle/text를 가른다."""
    try:
        from pptx.enum.shapes import PP_PLACEHOLDER
        if sh.is_placeholder:
            t = sh.placeholder_format.type
            if t in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE):
                return "title"
            if t == PP_PLACEHOLDER.SUBTITLE:
                return "subtitle"
    except Exception:                                       # noqa: BLE001
        pass
    return "text"


def _walk(shapes, slide, prefix, images, counters, reasons, xf=None, marks=None):
    """shape 트리를 **시각 순서**로 훑어 레코드 배열을 만든다. 그룹은 재귀 · 레코드마다 위치 · 크기(`_geom` — B156 ①).
    `marks`(B168 ① — `reader_marks.collector`)가 글 없는 도형 · 선 · 연결선 · 조각 그룹을 따로 모은다(레코드 배열은 그대로)."""
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from parser import reader_marks as RM
    out = []
    for sh in sorted(shapes, key=_pos):
        try:
            stype = sh.shape_type
        except Exception:                                   # noqa: BLE001
            stype = None

        if stype == MSO_SHAPE_TYPE.GROUP:
            counters["G"] = counters.get("G", 0) + 1
            gid, n0, m0 = f"{prefix}-G{counters['G']}", len(out), len((marks or {}).get("marks") or [])
            out += _walk(sh.shapes, slide, gid, images, counters, reasons, _group_xf(sh, xf), marks)
            RM.group(marks, sh, gid, out[n0:], m0, _geom(sh, xf))
            continue
        geo = _geom(sh, xf)

        def _id(kind):
            tag = _KIND_TAG[kind]
            counters[tag] = counters.get(tag, 0) + 1
            RM.note(marks, sh, f"{prefix}-{tag}{counters[tag]}")      # 연결선 끝점의 재료(B168 ①)
            return f"{prefix}-{tag}{counters[tag]}"

        if getattr(sh, "has_table", False):
            text, nr, nc = _table_text(sh)
            if text.strip():
                out.append({"id": _id("table"), "kind": "table", "text": text,
                            "rows": nr, "cols": nc, **geo})
            continue

        if getattr(sh, "has_chart", False):
            text, ctype = _chart_text(sh)
            out.append({"id": _id("chart"), "kind": "chart", "text": text,
                        "chart_type": ctype, **geo})
            continue

        if stype == MSO_SHAPE_TYPE.PICTURE or (
                stype == MSO_SHAPE_TYPE.PLACEHOLDER and getattr(sh, "image", None) is not None):
            try:
                img = sh.image
                ref = _id("picture")
                # **바이트는 raw에만 싣는다** — 계약 JSON에는 `image_ref`만 나간다
                # (문서 5 §5.2-2 원본 바이너리 비저장). 요약만 보존된다.
                images[ref] = (img.blob, img.content_type)
                out.append({"id": ref, "kind": "picture", "image_ref": ref,
                            "mime": img.content_type, "bytes_len": len(img.blob), **geo})
            except Exception as e:                          # noqa: BLE001
                reasons.append(f"그림 판독 실패: {type(e).__name__}")
            continue

        if stype == MSO_SHAPE_TYPE.PLACEHOLDER and _is_diagram(sh):
            text, why = _smartart_text(sh, slide)
            out.append({"id": _id("smartart"), "kind": "smartart", "text": text, **geo})
            if why:
                reasons.append(why)
            continue

        if _is_diagram(sh):
            text, why = _smartart_text(sh, slide)
            out.append({"id": _id("smartart"), "kind": "smartart", "text": text, **geo})
            if why:
                reasons.append(why)
            continue

        text = sh.text_frame.text.strip() if getattr(sh, "has_text_frame", False) else ""
        if text:
            kind = _shape_kind(sh)
            out.append({"id": _id(kind), "kind": kind, "text": text, **geo})
        else:
            RM.mark(marks, sh, prefix, geo)              # 글 없는 도형 · 선 · 연결선 — 판독 입력에만(B168 ①)
    return out


def _is_diagram(sh):
    """graphicFrame이 diagram(SmartArt)인지 — 표·차트가 아닌 graphicFrame이다."""
    try:
        if getattr(sh, "has_table", False) or getattr(sh, "has_chart", False):
            return False
        el = sh._element
        return el.tag.endswith("}graphicFrame") and b"diagram" in _et_tostring(el)
    except Exception:                                       # noqa: BLE001
        return False


def _et_tostring(el):
    from lxml import etree
    return etree.tostring(el)


def read_pptx(path):
    """PPTX 판독 — **텍스트 프레임과 노트만이 아니다**(B53).

    표·차트·그림·그룹·SmartArt를 읽고 **시각 순서**(top→left)로 낸다. 표·차트를
    텍스트로 푸는 것은 **형태 변환이지 의미 판정이 아니다** — 무엇이 개체인지는
    여전히 추출(①)이 정한다(A1: 파서는 층 어휘를 모른다).

    그림 **바이트는 `raw["_images"]`에만** 있고 계약 JSON으로 나가지 않는다
    (문서 5 §5.2-2 — 원본 바이너리를 저장하지 않는다). 요약만 보존된다.
    """
    _need("pptx", "python-pptx", ".pptx")
    from pptx import Presentation
    prs = Presentation(path)
    from parser import reader_marks as RM
    slides, images, marks = [], {}, {}
    size = [prs.slide_width, prs.slide_height]              # 쪽 크기(EMU) — 상자 위치의 비율 분모 (B156 ①)
    deck_title = ""
    for i, s in enumerate(prs.slides, start=1):
        reasons, mk = [], RM.collector()
        recs = _walk(s.shapes, s, f"S{i}", images, {}, reasons, marks=mk)
        marks[i] = RM.finish(mk)                          # 표시 상자 · 조각 그룹 — 곁 칸(분할 · 청크 · 추출 입력 밖 · B168 ①)
        title = next((r["text"] for r in recs if r["kind"] == "title"), "")
        if i == 1 and title:
            deck_title = title
        notes = ""
        if s.has_notes_slide and s.notes_slide.notes_text_frame is not None:
            notes = s.notes_slide.notes_text_frame.text.strip()
        try:
            layout = s.slide_layout.name or ""
        except Exception:                                   # noqa: BLE001
            layout = ""
        slides.append({
            "index": i,
            # **숨김 슬라이드는 데이터로 남기고 어댑터가 거른다** — 리더에서 빼면
            # 「없었다」와 「감췄다」가 구분되지 않는다.
            "hidden": s._element.get("show") == "0",
            "title": title, "layout": layout,
            "shapes": recs, "notes": notes,
            "unresolved_reasons": reasons,
        })
    return {"format": "pptx", "path": path, "deck_title": deck_title, "slide_size": size,
            "slides": slides, "_images": images, "_marks": marks}


def _pdf_rect(page, xref):
    """PDF 그림의 위치 · 크기(pt — 쪽에 처음 놓인 자리 · B156 ①) — 못 읽으면 칸이 None(지어내지 않는다)."""
    try:
        r = (page.get_image_rects(xref) or [None])[0]
    except Exception:                                       # noqa: BLE001
        r = None
    if r is None:
        return {"left": None, "top": None, "width": None, "height": None}
    return {"left": r.x0, "top": r.y0, "width": r.width, "height": r.height}


def read_pdf(path):
    """PDF 판독 — PyMuPDF. **페이지가 조각의 단위다**(문서 6 §6.4-5 · B53).

    PPTX와 달리 변환이 없다 — 쪽 렌더가 원본 그대로라 ④ 맥락이 항상 붙는다.
    그림 **바이트는 `_images`에만** 있고 계약 JSON으로 나가지 않는다.

    목차(outline)가 있으면 함께 낸다 — 어댑터가 `section`을 거기서 만든다.
    없으면 「페이지 N」으로 떨어진다(조용히 비우지 않는다).
    """
    from .render import pymupdf                             # PyMuPDF — 지연 import · `import pymupdf` 먼저(B128 ①)
    fitz = pymupdf()
    if fitz is None:
        raise MissingDependency("`.pdf`를 읽으려면 `PyMuPDF`가 필요하다 — pip install PyMuPDF")

    doc = fitz.open(path)
    pages, images = [], {}
    try:
        toc = [{"level": lv, "title": (t or "").strip(), "page": pg}
               for lv, t, pg in (doc.get_toc() or [])]
        for i, page in enumerate(doc, start=1):
            imgs = []
            for n, info in enumerate(page.get_images(full=True), start=1):
                ref = f"P{i}-P{n}"
                try:
                    ext = doc.extract_image(info[0])
                except Exception:                           # noqa: BLE001
                    continue
                blob = ext.get("image")
                if not blob:
                    continue
                mime = f"image/{ext.get('ext') or 'png'}"
                images[ref] = (blob, mime)
                imgs.append({"id": ref, "kind": "picture", "image_ref": ref,
                             "mime": mime, "bytes_len": len(blob), **_pdf_rect(page, info[0])})
            pages.append({"index": i, "text": page.get_text("text") or "",
                          "images": imgs, "size": [page.rect.width, page.rect.height]})
    finally:
        doc.close()
    return {"format": "pdf", "path": path, "toc": toc,
            "pages": pages, "_images": images}


ENCODINGS = ("utf-8-sig", "cp949", "utf-8")


DELIMS = (",", "\t", ";", "|")


def _delimiter(raw, path):
    """구분자 판정 — **`csv.Sniffer`만 믿지 않는다.** 돌려주는 것은 `(구분자, 근거)`.

    Sniffer는 작은 표에서 실제로 실패한다(실측: 4행 탭 파일에서
    `Could not determine delimiter`). 그때 쉼표로 떨어지면 **탭 파일이 조용히 한 열로
    뭉개지고**, 어댑터는 헤더를 못 찾는데 원인은 화면 어디에도 없다.

    순서: ①`.tsv` 확장자는 탭이다(자명하다) ②Sniffer ③빈도 — **모든 표본 줄에서
    같은 횟수로 1회 이상** 나오는 후보 중 가장 많은 것(표의 열 구분자는 행마다
    같은 수로 나온다) ④쉼표.
    """
    if path.lower().endswith(".tsv"):
        return "\t", "확장자"
    sample = raw[:4096]
    try:
        return _csv_mod().Sniffer().sniff(sample, delimiters="".join(DELIMS)).delimiter, "Sniffer"
    except Exception:
        pass
    lines = [ln for ln in sample.splitlines() if ln.strip()][:10]
    best = None
    for d in DELIMS:
        counts = [ln.count(d) for ln in lines]
        # **모든 줄에 1회 이상** 나와야 후보다 — 값 안에 우연히 섞인 문자를 거른다.
        # 행마다 개수가 같기를 요구하지는 않는다: 열이 덜 찬 짧은 행이 흔하고,
        # 그것까지 요구하면 정상 파일이 후보에서 떨어져 쉼표로 잘못 떨어진다.
        if lines and all(c > 0 for c in counts):
            tot = sum(counts)
            if best is None or tot > best[1]:
                best = (d, tot)
    if best:
        return best[0], "빈도"
    return ",", "기본값"


def _csv_mod():
    import csv
    return csv


def read_csv(path):
    """CSV/TSV → **xlsx와 같은 구조**로 낸다 (어댑터가 포맷을 몰라도 되게).

    **`format`은 `"csv"`로 낸다** — `"xlsx"`로 위장하지 않는다: 어댑터가 포맷별
    분기를 할 수 있어야 하고, 거짓말은 나중에 드러난다. 구조만 같게 해서 xlsx
    어댑터 코드가 거의 그대로 돈다.

    `merged`·`indent`·`bold`·`images`는 **빈 값**이다 — CSV에 그 개념이 없다.
    **키는 둔다**: 어댑터가 참조해도 죽지 않아야 한다.

    **`csv` 표준 모듈에 맡긴다** — 따옴표 안의 쉼표·줄바꿈을 직접 split으로
    다루면 한 셀이 여러 셀로 갈린다.
    """
    import csv as _csv                      # 표준 라이브러리 — 외부 의존 0

    raw, enc, tried = None, None, []
    for e in ENCODINGS:
        tried.append(e)
        try:
            with open(path, encoding=e, newline="") as f:
                raw = f.read()
            enc = e
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if raw is None:
        # **시도한 인코딩을 나열한다** — "못 읽는다"만으로는 다음 수가 안 나온다.
        raise ValueError(f"CSV 인코딩을 판별하지 못했다: {path} — 시도: "
                         f"{', '.join(tried)}. 파일을 UTF-8로 다시 저장하거나 "
                         f"reader.ENCODINGS에 사내 인코딩을 더한다")

    delim, how = _delimiter(raw, path)
    # **추정 결과를 로그로 남긴다** — 탭·세미콜론 파일이 조용히 한 열로 읽히면
    # 어댑터가 헤더를 못 찾고, 그때 원인이 화면 어디에도 없다.
    _LOG.info("CSV %s — 인코딩 %s · 구분자 %r (%s)",
              os.path.basename(path), enc, delim, how)

    rows = list(_csv.reader(raw.splitlines(), delimiter=delim))
    cells, max_col = {}, 0
    for r, row in enumerate(rows, start=1):
        max_col = max(max_col, len(row))     # **최장 행 기준** — 짧은 행은 빈 셀
        for c, v in enumerate(row):
            v = v.strip() if isinstance(v, str) else v
            if v == "" or v is None:
                continue                     # xlsx와 같게 — 값 있는 셀만
            cells[f"{_col(c + 1)}{r}"] = v
    return {"format": "csv", "path": path,
            "sheets": [{"name": os.path.splitext(os.path.basename(path))[0],
                        "max_row": len(rows), "max_col": max_col,
                        "cells": cells,
                        "merged": [], "indent": {}, "bold": [], "images": []}],
            "encoding": enc, "delimiter": delim}


# **리더가 여는 확장자의 정본은 여기다.** 호출부(`cli/ingest.py`)가 제 목록을 들면
# 리더에 포맷을 더해도 투입이 「지원하지 않는 포맷」으로 막는다 — 실측: `.pdf`를
# 더한 회차에 정확히 그렇게 됐다(B53).
def norm_label(v):
    """헤더 라벨 정규화 — **한 자리** (B62 ①-c).

    구판은 preflight가 `str(v).strip()`, `_label_columns`가 `str(v)`를 써 **같은 셀을
    다르게 읽었다.** 두 곳이 다르면 「선언 19 / 실물 19인데 3개가 다르다」가 조용히
    난다. 정규화는 셋: NFKC(전각→반각·호환 문자) · 연속 공백/줄바꿈 접기 · strip.

    **내용을 바꾸지 않는다** — 대소문자·기호는 그대로 둔다. 그것까지 접으면 실제로
    다른 두 열이 같은 이름이 되고, 표류 감지가 도리어 눈을 감는다.
    """
    return re.sub(r"\s+", " ", unicodedata.normalize(
        "NFKC", "" if v is None else str(v))).strip()


def sheet_of(raw, expects=None):
    """**시트 해석기는 여기 하나다** — `(시트, 오류 detail 또는 None)` (B62 ①-b).

    규칙은 둘뿐이다:

    - `expects.sheet`가 **시트 이름**이면 그 시트. 없으면 오류(이름 목록을 함께 낸다).
    - 생략이면 **유일한 시트**. 시트가 둘 이상이면 오류 — 어느 시트인지는 사람이
      정할 일이고, 코드가 0번을 고르면 그 선택이 어디에도 안 남는다.

    구판은 `sheets[0]`이 네 곳에 흩어져 있었다. 흩어지면 한 곳만 고쳐지는 날이 오고,
    그때 preflight가 보는 시트와 어댑터가 읽는 시트가 갈린다.

    **CSV는 시트가 하나**라 생략이 맞다 — 그리고 시트 이름이 **파일 이름**이므로
    이름을 선언하면 다음 파일에서 깨진다(문서에 그 한 줄이 있다).
    """
    sheets = raw.get("sheets") or []
    names = [sh.get("name") for sh in sheets]
    want = raw.get("read_sheet") or (expects or {}).get("sheet")      # 문서의 읽음 시트 기록이 앞 (B214 ④ — pipeline이 싣는다)
    if want:
        for sh in sheets:
            if sh.get("name") == want:
                return sh, None
        if (expects or {}).get("lone") and len(sheets) == 1:       # 대응표 — 적힌 이름이 없고 시트가 하나면 그 시트(B267 · 양식은 헤더 지문이 지킨다)
            return sheets[0], None
        return None, {"reason": f"expects.sheet '{want}'인 시트가 없다",
                      "sheets": names}
    if len(sheets) == 1:
        return sheets[0], None
    if not sheets:
        return None, {"reason": "시트가 없다 — 격자 포맷이 아니다", "sheets": []}
    return None, {"reason": f"sheet 선언이 필요하다 — 시트: {names}", "sheets": names}


SUPPORTED = (".xlsx", ".xlsm", ".pptx", ".pdf", ".docx", ".csv", ".tsv")
# 헤더 지문이 없는 포맷 — doc_type 지정이 필수다(§5 지문 스캔 대상 아님).
PROSE_EXT = (".pptx", ".pdf", ".docx")
#: 받지 않는 옛 이진 형식 — **거부 문면이 다음 줄을 준다**(B88 ②).
LEGACY_BINARY = {".doc": ".docx", ".xls": ".xlsx", ".ppt": ".pptx"}
# **격자 포맷** — 시트/행열로 오는 것들. 이쪽은 `table`일 수도 `prose`일 수도 있어
# **형태 판정의 대상**이다(문서 1 C37 · 문서 6 §6.4). `PROSE_EXT`가 「지문이 없으니
# 무조건 prose」인 것과 대비되는 자리라, 목록을 한 곳에 둔다.
GRID_EXT = (".xlsx", ".xlsm", ".csv", ".tsv")


def read(path):
    if path.lower().endswith((".xlsx", ".xlsm")):
        return read_xlsx(path)
    if path.lower().endswith(".pptx"):
        return read_pptx(path)
    if path.lower().endswith(".pdf"):
        return read_pdf(path)
    if path.lower().endswith((".csv", ".tsv")):
        return read_csv(path)
    if path.lower().endswith(".docx"):
        from . import ooxml
        return ooxml.read_docx(path)
    _old = os.path.splitext(path)[1].lower()
    if _old in LEGACY_BINARY:
        raise ValueError(legacy_note(path))
    raise ValueError(f"지원하지 않는 포맷: {path} — "
                     f"받는 것은 {' · '.join(SUPPORTED)} 다")


def legacy_note(path):
    """옛 이진 형식 거부 문면 — **무엇으로 저장해 다시 넣으면 되나**를 말한다."""
    ext = os.path.splitext(str(path))[1].lower()
    return (f"`{ext}`(옛 이진 형식)는 받지 않는다 — {os.path.basename(str(path))}을 "
            f"`{LEGACY_BINARY.get(ext, '.docx')}`로 저장해 다시 넣는다")


# 관찰 범위 — **다단 헤더 문서에서 12줄은 얕다**(B34): 헤더 3행 + 데이터 9행이면
# 병합 블록·값 변형이 2~3회 반복해 나타나는 것을 못 본다(§6.4 관찰 범위 규칙).
# 기본값이 여러 호출부에 흩어져 있었다 — 여기 하나로 모은다.
OBSERVE_ROWS = 20


def head(raw, n=None):
    """등록 세션에 공급하는 관찰 재료 — head N행 (M5 관찰 범위 규칙)

    **분기는 포맷 이름이 아니라 구조로 한다.** 구판은 `format != "xlsx"`면 슬라이드로
    단정했고, 그래서 `sheets`를 가진 csv가 들어오자 `KeyError: 'slides'`로 죽었다 —
    csv가 xlsx와 같은 구조를 내는 이유가 바로 «어댑터가 포맷을 몰라도 되게»인데,
    이 함수만 이름으로 갈라 그 취지를 깨고 있었다.
    """
    n = OBSERVE_ROWS if n is None else n          # 손잡이 `profile_observe_rows`(B185 ① — 부를 때 읽는다)
    # **바이트는 관찰 재료가 아니다**(B88 ①) — `_images` 같은 `_` 키는 ④에 보내는 파이프라인
    # 몫이고, 등록 입력 패키지(JSON)에 실리면 직렬화가 죽는다(실측 — 그림 든 TOC 표본).
    raw = {k: v for k, v in raw.items() if not k.startswith("_")}
    if "sheets" not in raw:                      # 슬라이드 · 쪽 · 단락 — 있는 칸을 앞 N으로(B224 ④ · 칸이 없으면 지금처럼 빈 슬라이드)
        unit = next((k for k in ("slides", "pages", "paragraphs") if k in raw), "slides")
        return {**raw, unit: raw.get(unit, [])[:n]}
    out = []
    for sh in raw["sheets"]:
        # **`max_row`도 함께 줄인다.** 안 줄이면 어댑터가 원래 행 수까지 훑고,
        # 잘린 구간의 빈 셀이 «결측»으로 잡혀 **자르지 않았으면 없었을 C14 실패**가
        # 난다(실측: 병합이 절단면을 걸치면 그 행만 부분적으로 채워진다).
        # 「앞 N행」은 셀만이 아니라 **시트의 크기 · 셀마다의 칸 전부**(서식 · 병합 · 그림 — B210 ①)까지의 말이다.
        out.append({**sh, **_rows_upto(sh, n), "max_row": min(int(sh.get("max_row") or 0), n)})
    return {**raw, "sheets": out}


def _rows_upto(sh, n):
    """**셀마다의 칸을 앞 N행으로**(B210 ① — 한 거르기) — 셀 → 값 칸 · `bold` · `images`(`cell`) · `merged`(시작 행 ≤ N · 끝은 N까지)."""
    row = lambda a: int("".join(ch for ch in str(a).split(":")[0] if ch.isdigit()) or 0)   # noqa: E731
    out = {k: {a: v for a, v in sh[k].items() if row(a) <= n} for k in ("cells", "indent", "size", "fill", "color")
           if isinstance(sh.get(k), dict)}
    out.update({k: [x for x in sh[k] if row(x.get("cell") if isinstance(x, dict) else x) <= n]
                for k in ("bold", "images") if isinstance(sh.get(k), list)})
    if isinstance(sh.get("merged"), list):
        out["merged"] = [m if row(m.split(":")[-1]) <= n else f"{m.split(':')[0]}:{''.join(c for c in m.split(':')[-1] if c.isalpha())}{n}"
                         for m in sh["merged"] if row(m) <= n]
    return out
