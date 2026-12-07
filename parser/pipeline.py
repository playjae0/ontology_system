# -*- coding: utf-8 -*-
"""칸 2.5·2.9 — 파서 진입점 — 코어 6종을 순서대로 엮는다 (파서_명세 §3 · D-2 확정 배열).

    reader → preflight → [struct-map] → adapter → normalizer → tagger → validator

**실패는 문서 단위 단일이다**(C14). 어느 단계에서 걸리든 그 문서는 통째로 나가지
않고 사유가 붙은 결과가 나온다 — 에이전트 측 인입은 그 결과를 받아 큐에 싣는다.
파서는 큐 파일을 직접 쓰지 않는다: 파서는 별도 프로그램이고 결합은 JSON뿐이다(D-9).

돌려주는 것: `ParseResult(ok, envelope, failures, report)`.
`failures`는 `[{kind, reason, detail}]`이고 kind는 **닫힌 20종 안**이다 —
`parse_failure` · `adapter_mismatch` · `hierarchy_unresolved` 셋만 쓴다(신설 0).
"""
from __future__ import annotations

import logging

import inspect
import sys

from . import deck as deck_mod, normalizer, preflight, reading as reading_mod, struct_map, struct_rule, tagger, validator
from .reader import head, read

_LOG = logging.getLogger("onto.parser.pipeline")

PARSER_VERSION = "p1-1.0"


class ParseResult:
    def __init__(self, doc_id):
        self.doc_id = doc_id
        self.ok = False
        self.envelope = None
        self.failures: list[dict] = []
        self.report: dict = {}

    def fail(self, kind, reason, detail=None):
        self.failures.append({"kind": kind, "reason": reason, "detail": detail or {}})
        return self

    def __repr__(self):
        return (f"<Parse {self.doc_id} {'ok' if self.ok else 'fail'} "
                f"failures={[f['kind'] for f in self.failures]}>")


def _mock_log(doc_id, point, detail):
    """대체 갈래가 실제로 도는 자리를 **로그로 남긴다**(문서 7 §7.8 3종 중 하나).

    표준출력으로만 나가면 자동 점검이 세지 못해 비어 있는 지점이 구현된 것으로
    보고된다. **조건은 「함수가 없다」이지 「모드가 mock이다」가 아니다**(B48) —
    파서는 모드를 읽지 않는다.
    """
    logging.getLogger("onto.parser").info("MOCK %s [%s] — %s", point, doc_id, detail)


def _map_basis(smap):
    """지도 경로의 `분할_기준` — 어느 지도로 잘랐나 (B68 ①)."""
    if smap.get("unavailable"):
        return "구조 지도 없음 — 평면 폴백"
    if smap.get("source") == "heuristic":
        return "구조 지도(heuristic)"
    return f"구조 지도(LLM · 판본 {smap.get('prompt_version') or '미상'})"


def _map_hook(doc_id, kept=None, made=None, seen=None, ask=None, src_hash=None):
    """어댑터에 주입할 지도 패스 — **코어가 소유한다**(어댑터는 LLM을 부르지 않는다).

    `kept`는 보존분의 프레임별 지도(`{key: smap}`), `made`는 이번 인입에서 새로
    산출된 것을 담을 자리다. **한 문서가 여러 프레임(시트·슬라이드)을 가지므로 지도는
    프레임 키로 갈라 담는다** — 보존 파일은 문서 하나에 하나이고(§6.3), 그 안에서
    `maps[key]`로 나뉜다. 재사용은 호출부가 `source_hash`로 이미 판정한 뒤이므로
    여기서는 «있으면 쓴다»만 한다.
    """
    kept = kept or {}
    def hook(key, lines, locator):
        hit = kept.get(key)
        if hit is not None:
            return hit
        # `apply()`는 **3짝**을 돌려준다 — 어댑터가 그대로 풀어 쓴다.
        # **프레임 키는 인자다** — 구판은 `f"{doc_id}:{key}"`를 doc_id 자리에 넣어
        # 별도 파일 `{doc_id}:{key}.json`을 만들었고, 그 경로가 `src_hash` 없이
        # 재사용돼 원본이 바뀌어도 옛 지도가 살아났다(B55 ④). 지도는 문서 파일
        # 하나 안에서 프레임 키로 갈린다(B16).
        out = struct_map.apply(doc_id, lines, locator, ask=ask,
                               src_hash=src_hash, frame=key)
        _chunks, smap, _reasons = out
        # **사유 지도는 보존분에 담지 않는다**(문서 6 §6.3 · [정정] 39). `propose`가
        # 프레임 단위로 안 담아도, 여기서 담으면 문서 단위 보존 파일에 실려 재인입이
        # 그것을 재사용한다 — 한도를 올려도 **영영 평면**이다.
        if made is not None and not smap.get("unavailable"):
            made[key] = out
        if seen is not None:
            # **선택 레벨과 레벨별 분포를 밖으로 흘린다**(B45) — 검수 뷰가 그리려면
            # 값이 뷰 데이터에 있어야 하고, 렌더러는 계산하지 않는다(§6.6-3).
            # **출처와 지시문 판본도 함께 흘린다**(B48 ②-7) — 휴리스틱 지도는
            # 보존하지 않으므로, 이 값이 없으면 «어느 지도가 실호출이었나»가
            # 디스크 어디에도 남지 않는다. 검수 뷰와 재인입 판정이 그것을 본다.
            seen.append({"프레임": key, "분할_레벨": smap.get("분할_레벨"),
                         "분할_레벨_사유": smap.get("분할_레벨_사유"),
                         "레벨_분포": smap.get("레벨_분포"),
                         "지도_출처": smap.get("source"),
                         # **한 필드 이름, 두 경로**(B68 ①) — 어댑터 경로의
                         # `분할_기준`과 같은 자리·같은 이름이다.
                         "분할_기준": _map_basis(smap),
                         "지시문_판본": smap.get("prompt_version"),
                         "지도_없음": smap.get("unavailable")})
        return out
    return hook



def _page_map(path, raw):
    """슬라이드/페이지 index → 쪽 렌더 PNG. **숨김이 쪽 번호를 민다.**

    LibreOffice는 PPTX를 PDF로 낼 때 **숨긴 슬라이드를 빼고** 찍는다(실측: 10장
    중 1장 숨김 → 9쪽). 그래서 `pages[10]`이 10번 슬라이드가 아니다 — 보이는
    슬라이드만 세어 이어 붙여야 그림과 쪽이 어긋나지 않는다. 어긋나면 ④가
    **다른 슬라이드를 보고** 요약하고, 그 문장이 근거로 실린다.

    렌더가 없으면 빈 dict다 — 호출부가 `slide_render="none"`을 데이터에 남긴다.
    """
    try:
        from . import render
        ok, _route, miss = render.capture_path(path)          # 캡처 가능 판정 한 자리 (B128 ①)
        if not ok:
            _LOG.info("쪽 렌더 없음 — %s", miss)
            return {}
        got = render.render_pages(path)
    except Exception as e:                                  # noqa: BLE001
        _LOG.warning("쪽 렌더 실패 — %s: %s", type(e).__name__, e)
        return {}
    if not got:
        return {}
    slides = raw.get("slides")
    if slides is None:                                      # PDF — 쪽이 곧 index
        return got
    visible = [s["index"] for s in slides if not s.get("hidden")]
    if len(visible) != len(got):
        # **셈이 안 맞으면 붙이지 않는다** — 틀린 쪽을 보내느니 없는 편이 낫다.
        _LOG.warning("쪽 렌더 %d장 · 보이는 슬라이드 %d장 — 대응이 서지 않아 "
                     "쪽 그림을 붙이지 않는다", len(got), len(visible))
        return {}
    return {idx: got[n] for n, idx in enumerate(visible, start=1)}


def _convert_images(res, pieces, imgs, kept_img):
    """모델이 받지 않는 형식(WMF·EMF …)을 PNG로 — 못 바꾸면 **그 그림만** 건너뛰고 사유를 싣는다.

    보존된 요약이 있는 그림은 바꾸지 않는다(부를 일이 없다). 건너뛴 수는
    `report["read_warnings"]`에 형식별로 남고 화면이 한 줄로 낸다(B86 ④의 그 줄 · B88 ①).
    """
    from . import render
    out, dropped, why = [], {}, set()
    for p in pieces:
        ref = p.get("image_ref")
        blob, mime = imgs.get(ref, (None, None)) if ref else (None, None)
        if not ref or blob is None or mime in render.MODEL_MIMES or ref in kept_img:
            out.append(p)
            continue
        png, reason = render.to_png(blob, mime)
        if png is None:
            kind = (mime or "?").rsplit("/", 1)[-1].replace("x-", "").upper()
            dropped[kind] = dropped.get(kind, 0) + 1
            why.add(reason)
            continue
        imgs[ref] = (png, "image/png")
        out.append({**p, "meta": {**(p.get("meta") or {}), "image_converted_from": mime}})
    if dropped:
        res.report["read_warnings"] = {**res.report.get("read_warnings", {}),
                                       "images_dropped": dropped, "why": sorted(why)}
    return out


def _image_keys(raw, imgs, summarize):
    """그림 요약 보존의 **열쇠**(B195 ④) — `{ref: ref@지시문 판#그림 바이트 해시}` · 묶음은 그 그림들 전부의 바이트 · 지시문 판이 바뀌거나
    그림이 바뀐 것만 다시 부른다(같은 문서 안 — 원본 해시 열쇠는 그대로)."""
    import hashlib
    ver = getattr(summarize, "version", None) or "?"
    groups = raw.get("_groups") or {}
    out = {}
    for ref, (blob, _mime) in imgs.items():
        h = hashlib.sha256()
        for b in ([m[0] for m in groups[ref]] if ref in groups else [blob]):
            h.update(b or b"")
        out[ref] = f"{ref}@{ver}#{h.hexdigest()[:12]}"
    return out


def _compose_groups(res, groups, imgs, kept_refs=()):
    """그림 묶음을 **한 장**으로(실호출 요약 직전 — `ooxml.compose`) · 보존 요약이 있는 묶음은 만들지 않는다 · 만들지 못하면(선택 의존
    없음) 첫 그림 그대로 · 사유는 보고에."""
    from parser import ooxml
    made, why = 0, None
    for ref, members in groups.items():
        if ref in kept_refs:
            continue
        try:
            imgs[ref] = (ooxml.compose(members), "image/png")
            made += 1
        except ImportError as e:
            why = f"그림 묶음 합성 못 함 — {e} · 첫 그림만 요약"
    res.report["image_groups"] = {"묶음": len(groups), "합성": made, **({"사유": why} if why else {})}


def _drop_images(res, pieces, no_images):
    """`ref` 시트의 그림은 조각 0(참조 = LLM 0 · B83) · `--no-images`면 그림 전부 — **기록한다**."""
    out = [p for p in pieces if not (p.get("image_ref")
                                     and (p.get("meta") or {}).get("sheet_role") == "ref")]
    if no_images:
        n = sum(1 for p in out if p.get("image_ref"))
        out = [p for p in out if not p.get("image_ref")]
        if n:
            res.report["images"] = {"요약_안_함": n, "사유": "--no-images"}
    return out


def _parse_images(res, pieces, raw, path, doc_id, summarize, kept_map, kept_maps,
                  made_maps, map_picks, src_hash, image_notice=None, made_struct=None,
                  made_deck=None, capture=False, made_reading=None, event=None, made_interpret=None):
    """④ 이미지 요약 — 보존분 재사용과 새로 받은 것의 저장. 돌려주는 것은 조각이다.

    `parse`에서 단계로 떼어냈다(B78 2c) — 지도·요약의 보존 규칙이 한 자리에 모인다.
    """
    # 부르면 text가 흔들려 그 문서의 chunk_id가 전량 이동한다.
    # **원본 파일 바이트 해시**로 재사용을 판정한다 — `doc_hash`는 에이전트 소유라
    # 파싱 시점에는 아직 없다(2A P-D 허브 판정 · §2.7-①).
    kept_img = dict(kept_map.get("image_summaries") or {})
    if summarize is None:
        _mock_log(doc_id, "④이미지 요약",
                  "고정 문자열 + meta.image_summary_source=mock")
    # **바이트와 쪽 그림은 여기서 붙인다**(B53) — 리더 raw가 이 함수의 손에 있고,
    # 어댑터는 순수 함수라 원본 파일을 다시 열 수 없다(§6.4-2).
    imgs = dict(raw.get("_images") or {})
    keys = _image_keys(raw, imgs, summarize) if summarize is not None else {}
    if summarize is not None and raw.get("_groups"):
        _compose_groups(res, raw["_groups"], imgs, {r for r, k in keys.items() if k in kept_img and r in raw["_groups"]})
    pieces = _convert_images(res, pieces, imgs, {r for r, k in keys.items() if k in kept_img} | set(kept_img))
    _refs = [p["image_ref"] for p in pieces if p.get("image_ref") and not p.get("text")]
    if image_notice and summarize is not None and _refs:
        # **부르기 전에** 몇 장인지 말한다(B88 ① · B69 ②의 결) — 보존분은 호출 0이다.
        image_notice({"새": sum(1 for r in _refs if keys.get(r, r) not in kept_img),
                      "재사용": sum(1 for r in _refs if keys.get(r, r) in kept_img)})
    # **쪽 전체 렌더는 쪽이 있는 포맷만**(PPT·PDF) — 엑셀·Word에는 쪽이 없다(B88 ①).
    has_pages = raw.get("slides") is not None or raw.get("pages") is not None
    pages = _page_map(path, raw) if (imgs and summarize is not None and has_pages) else {}
    if capture and has_pages:
        # **캡처는 그림 유무와 무관하다**(B125 ② — 주입 `capture`가 켤 때 · 렌더는 추출이 원본에서 뜬다)
        pieces, res.report["capture_pages"] = _capture(res, pieces, raw)
    pieces = tagger.complete_images(pieces, summarize, kept=kept_img,
                                    images=imgs, pages=pages, keys=keys, event=event)   # ⑤ tagger · 진행 사건(B223)
    # 보존은 **새로 산출된 것이 있을 때만** 쓴다 — 매번 쓰면 재사용 갈래에서도 파일
    # mtime이 흔들려 «재사용했나»가 파일로 판정되지 않는다.
    fresh = {}
    if made_maps:
        fresh["maps"] = {**kept_maps, **made_maps}
    if made_struct:
        # **문서 구조도 같은 파일 · 같은 원본 해시**(B119 ①) — 같은 파일 · 같은 판이면 LLM 0 · 같은 경계다.
        fresh["structure"] = {**(kept_map.get("structure") or {}), **made_struct}
    if made_deck:
        fresh["deck"] = made_deck                     # 덱 구조 — 같은 파일 · 같은 판이면 LLM 0 (B125 ③)
    if made_reading:
        # 쪽 판독 — 같은 파일(원본 해시) 안에서 쪽마다 열쇠(입력 · 지시문 판 · 읽기 지식 · 힌트)가 같으면 LLM 0 (B156 ②)
        fresh["reading"] = {**(kept_map.get("reading") or {}), **made_reading}
    for k, v in (made_interpret or {}).items():           # 쪽 해석 · 파일 요약(B233 — 옛 판독 프레임과 따로)
        if v:
            fresh[k] = {**(kept_map.get(k) or {}), **v}
    if kept_img and kept_img != (kept_map.get("image_summaries") or {}):
        fresh["image_summaries"] = kept_img
    if fresh:
        struct_map.keep(doc_id, {**kept_map, "doc_id": doc_id, **fresh}, src_hash)
    # **section에서 좌표를 먼저 세운다**(B43 ④) — 산문의 헤딩 경로가 골격 이름이면
    # 그것이 좌표다. 태깅보다 앞에 두는 이유: 태깅은 좌표가 **있는** 조각을 다듬고,
    # 이것은 좌표가 **없는** 조각에 세운다. 순서가 바뀌면 pick이 헛돈다.
    return pieces


def _capture(res, pieces, raw):
    """**슬라이드 캡처의 자리**(B125 ②) — 그림 유무와 무관하게 PPT · PDF 조각에 쪽 번호(`meta.page_no` — 숨김 슬라이드를 뺀
    보이는 순서 · PDF는 쪽 그대로)를 단다. 파서는 캡처를 들고 있지 않는다 — 판독 · 추출이 문서마다 한 번 떠서(보관분이 있으면 그것 ·
    `core/state/captures` — B156 ⑤) 그 슬라이드 호출에 붙인다(`core/build/extract_unit.capture`). 돌려주는 것은 `(조각, 보이는 쪽 수)`."""
    slides = raw.get("slides")
    if slides is not None:
        page_of = {s["index"]: n for n, s in enumerate((x for x in slides if not x.get("hidden")), start=1)}
    else:
        page_of = {p.get("index"): p.get("index") for p in raw.get("pages") or [] if p.get("index") is not None}
    out = []
    for p in pieces:
        n = page_of.get(tagger._page_no(p))
        out.append({**p, "meta": {**(p.get("meta") or {}), "page_no": n}} if n else p)
    return out, len(page_of)


def _parse_coord(res, pieces, a, layer, nodes, pick_coord, coord_cap,
                 coord_notice, progress, doc_coord=None):
    """⑨ 좌표 태깅 — 닫힌 목록에서 고르고, 못 고른 것은 그 사실을 보고에 남긴다.

    `parse`에서 단계로 떼어냈다(B78 2c).
    """
    # 「몇 종을 물어 몇을 채택했나」가 남아야 한다. 같은 그릇이 두 번 온다(예고·끝).
    _coord = {}

    def _note(info):
        _coord.update(info)
        if coord_notice is not None:
            coord_notice(info)

    pieces = tagger.tag(pieces, layer=layer, nodes=nodes, pick=pick_coord,
                        doc_type=a["doc_type"], progress=progress,
                        notice=_note, cap=coord_cap, doc_id=res.doc_id,
                        doc_coord=doc_coord)        # 공유 별칭의 범위 안 해소 (B104 ①)
    res.report["coord_tag"] = dict(_coord)

    # 지도 폴백은 실패가 아니라 **표시**다(D-5) — 문서는 들어가고 큐가 뜬다.
    unresolved = [p["source_locator"] for p in pieces
                  if (p.get("meta") or {}).get("hierarchy_unresolved")]
    if unresolved:
        res.fail("hierarchy_unresolved",
                 f"구조 미확정 {len(unresolved)}건 — 평면 폴백으로 실었다",
                 {"locators": unresolved[:10]})
    return pieces


def drop_skipped(raw, sheet_roles, table=False):
    """`skip` 시트를 **어댑터가 보기 전에** 뺀다 (B83 ①) · 표 어댑터(`table`)면 시트 둘 이상 중 읽음 시트 하나만 건네고 그 이름을
    `read_sheet`로 싣는다(B214 ④ — 문서의 읽음 시트가 표 시트다 · `reader.sheet_of`가 `expects.sheet`보다 앞에 본다).

    자르는 자리가 어댑터 안이면 어댑터마다 규칙이 생긴다 — 여기서 한 번 빼면
    어댑터는 「받은 시트 전부」를 지금처럼 돌면 된다(어댑터 코드 변경 0).
    """
    if not sheet_roles or not (raw or {}).get("sheets"):
        return raw
    from parser.form import role_of
    reads = [s for s in raw["sheets"] if role_of(sheet_roles.get(s.get("name"))) == "read"]
    if table and len(reads) == 1 and len(raw["sheets"]) > 1:
        return {**raw, "sheets": reads, "read_sheet": reads[0].get("name")}
    keep = [s for s in raw["sheets"] if sheet_roles.get(s.get("name")) != "skip"]
    if len(keep) == len(raw["sheets"]):
        return raw
    return {**raw, "sheets": keep}


def mark_roles(pieces, sheet_roles):
    """`ref` 시트에서 온 조각에 `meta.sheet_role`을 단다 (B83 ①·④).

    표시는 **조각이 지고 다니는 사실**이다 — 추출이 부를지, 구축이 결함으로 볼지,
    열람이 보일지를 하류가 이 한 값으로 가른다. `prose` 시트에는 키를 달지 않는다:
    없는 것이 기본이고 있는 것이 예외다(옛 산출과 바이트가 갈리지 않는다).
    """
    if not sheet_roles:
        return pieces
    refs = {n for n, r in sheet_roles.items() if r == "ref"}
    if not refs:
        return pieces
    for p in pieces:
        if (p.get("meta") or {}).get("frame") in refs:
            p["meta"]["sheet_role"] = "ref"
    return pieces


def _read_doc(res, path, sheet_roles, max_rows, adapter):
    """① 판독 — 읽고, 버린 그림을 싣고, `skip` 시트를 빼고, 리허설이면 앞 N행(쪽 · 슬라이드 · 단락)으로 자른다 → `(raw, 어댑터,
    조각 0일 때의 사유)`. **기본 어댑터 위임 래퍼**(extract가 `parser/adapters/basic_*`의 것)면 읽은 칸으로 그 형식의 기본 어댑터를
    고른다(doc_type은 등록 이름 그대로 · B224 ①) · `parse`에서 떼어냈다(B86 ④)."""
    from pathlib import Path
    from types import SimpleNamespace
    from parser.adapters import basic_docx, basic_pdf, basic_ppt, basic_prose_xlsx
    table = adapter.ADAPTER.get("payload_kind") == "table"
    raw = read(path)
    if raw.get("read_warnings"):
        # **읽다가 버린 그림을 리포트에 싣는다**(B86 ④) — 이미지 요약에서 빠지는 것을
        # 사람이 알아야 한다. 화면 한 줄은 호출자가 이 값으로 낸다.
        res.report["read_warnings"] = raw["read_warnings"]
    raw = drop_skipped(raw, sheet_roles, table)    # `skip` 시트는 어댑터가 보지 않는다 · 표는 읽음 시트 하나(B214 ④)
    # **부분 리허설** — 등록 검수의 리허설 파싱을 앞 N행으로 제한한다(2B ⑥-2).
    # 전량 파싱은 좌표 미스 행마다 LLM을 부르므로 수천 행이면 몇 시간이다.
    # `reader.head`가 이미 「앞 N행」의 정의를 갖고 있어 그것을 그대로 쓴다 —
    # 자르는 규칙이 둘이면 「앞 200행」이 자리마다 다른 뜻이 된다.
    # **봉투에 잘랐다는 사실을 싣는다**: 검수 뷰가 그것을 승인 근거로 표시한다.
    unit = next((k for k in ("slides", "pages", "paragraphs") if k in raw), "slides")     # 구조로 센다 (B224 ④)
    full_rows = max((s.get("max_row") or 0) for s in raw["sheets"]) if raw.get("sheets") \
        else len(raw.get(unit) or [])
    truncated = False
    if max_rows and full_rows > max_rows:
        # 바이트(`_images`)는 관찰 재료가 아니라 `head`가 떼어낸다 — ④에는 필요하다
        raw = {**head(raw, max_rows), **{k: v for k, v in raw.items() if k.startswith("_")}}
        truncated = True
    res.report["rehearsal"] = {"max_rows": max_rows, "full_rows": full_rows,
                               "truncated": truncated}
    field = {basic_pdf: "pages", basic_ppt: "slides", basic_docx: "paragraphs", basic_prose_xlsx: "sheets"}
    own = next((m for m in field if getattr(adapter, "extract", None) is m.extract), None)
    have = next((k for k in field.values() if k in raw), None)
    fit = next((m for m, k in field.items() if k == have), None)
    if own and fit and fit is not own:
        adapter = SimpleNamespace(ADAPTER={**fit.ADAPTER, "doc_type": adapter.ADAPTER["doc_type"]}, extract=fit.extract,
                                  **({"level_report": fit.level_report} if hasattr(fit, "level_report") else {}))
        own = fit
    if own:
        reads = field[own]
    else:                                         # LLM이 만든 어댑터 — 어댑터 파일이 부르는 칸(못 읽으면 알 수 없음)
        try:
            src = Path(adapter.extract.__code__.co_filename).read_text(encoding="utf-8")
        except (AttributeError, OSError):
            src = ""
        reads = next((k for k in field.values() if f'"{k}"' in src or f"'{k}'" in src), None)
    kind = {"pages": "PDF", "slides": "PPT", "paragraphs": "Word", "sheets": "엑셀"}.get(have, have)
    texty = sum(1 for x in raw.get(have) or [] if isinstance(x, dict) and (x.get("text") or x.get("shapes") or x.get("cells")))
    empty = (f"'{adapter.ADAPTER.get('doc_type')}'의 어댑터는 {kind}을 읽지 않는다(읽는 칸 {reads or '알 수 없음'}) → 형식에 맞는 "
             "doc_type 또는 기본 어댑터 doc_type" if reads != have else
             f"글 층 {texty}{'쪽' if have == 'pages' else ''} · 그림 {len(raw.get('_images') or {})} — 조각이 없다(글이 그림 선으로 그려진 문서 등)")
    return raw, adapter, empty


def _extract(adapter, raw, doc_id, kept_maps, made_maps, map_picks, map_structure,
             src_hash, structure_fn=None, deck_fn=None):
    """③ extract — prose면 **받는 어댑터에만** 지도 훅(⑦) · 문서 구조 · 덱 구조 훅을 건넨다.

    훅을 모든 어댑터에 넘기지 않는 이유: 생성 어댑터·다른 기본 어댑터의 서명은
    `extract(raw, struct_map_fn=None)`이고(옛 꼴은 `extract(raw)`), 모르는 인자를 넘기면 `TypeError`가
    **어댑터 결함처럼** 보인다. 서명을 보고 건넨다 — 호환은 받는 인자로만 가르고 `TypeError`를 받아 다시 부르지 않는다
    (구조 · 지도 코드 안의 `TypeError`가 「훅 없는 파싱」으로 사라지지 않고 파싱 실패로 드러난다 · B134 ①).
    """
    if adapter.ADAPTER.get("payload_kind") != "prose":
        return adapter.extract(raw)
    takes = _params(adapter.extract)
    kw = {}
    if "struct_map_fn" in takes:
        kw["struct_map_fn"] = _map_hook(doc_id, kept_maps, made_maps, map_picks,
                                        ask=map_structure, src_hash=src_hash)     # 지도 — 받는 어댑터에만 (B134 ①)
    if structure_fn is not None and "structure_fn" in takes:
        kw["structure_fn"] = structure_fn                       # 문서 구조 — 받는 어댑터에만 (B119 ①)
    if deck_fn is not None and "deck_fn" in takes:
        kw["deck_fn"] = deck_fn                                 # 덱 구조 — 받는 어댑터에만 (B125 ③)
    return adapter.extract(raw, **kw)


def _params(fn):
    try:
        return inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return {}


def _doc_ctx(a, doc_coord, raw):
    """구조 판정의 문서 맥락(B126 ②) — 문서 종류 · 문서 좌표 · 다른 시트 이름."""
    return {"doc_type": a.get("doc_type"), "doc_coord": doc_coord, "frames": [s.get("name") for s in raw.get("sheets") or []]}


def _structure_hook(structure, doc_id, kept_map, fixes, sheet_roles, confirmed=None, ctx=None, event=None):
    """문서 구조 훅(B119 ①) — `(훅 또는 None, 새로 받은 구조, 셈)`. `ref` 시트는 부르지 않는다(LLM 0) · 확정 시트는 재생(B126 ③) ·
    `event`가 오면 예고(시트 · 보존분 · 확정) · 시트마다 진행 · 마지막 시트 뒤 끝(진행 사건 B223 ②)."""
    made, tally = {}, {}
    if structure is None:
        return None, made, tally
    skip = {n for n, r in (sheet_roles or {}).items() if r == "ref"}
    hook = struct_rule.structure_hook(structure, doc_id, kept=kept_map.get("structure"), made=made, tally=tally,
                                      fixes=fixes, skip=skip, confirmed=confirmed, ctx=ctx)
    if not callable(event):
        return hook, made, tally
    box = {"i": 0, "n": None}

    def prepare(frames):
        fs = [f for f in frames if f not in skip]
        box["n"] = len(fs)
        tree, seen, reuse = getattr(structure, "tree", None), [], 0     # 새 길은 새 길 재사용 기록 · tree 확정으로 센다 (B234 ④)
        for f in fs:
            reuse += bool(tree(doc_id, f, frames[f], list(seen), probe=True)) if callable(tree) else f in (kept_map.get("structure") or {})
            seen.append((f, frames[f]))
        event({"단계": "구조", "때": "예고", "n": len(fs), "재사용": reuse,
               "덧": [f"확정 {sum(1 for f in fs if f in (confirmed or {}))}"]})
        return hook.prepare(frames)

    def fn(frame, labs):
        out = hook(frame, labs)
        if frame not in skip:
            box["i"] += 1
            n = {"호출": tally.get("호출", 0), "재사용": sum(1 for f in (tally.get("프레임") or {}).values() if f.get("by") != struct_rule.BY_ASKED)}
            event({"단계": "구조", "때": "진행", "i": box["i"], "n": box["n"], "라벨": frame, **n})
            if box["i"] == box["n"]:
                event({"단계": "구조", "때": "끝", "n": box["n"], **n, "덧": [f"확정 {tally.get('확정', 0)}"]})
        return out
    fn.prepare = prepare
    return fn, made, tally


def refresh_frame(res, adapter, doc_id, path, frame, structure, fixes=None, sheet_roles=None):
    """**그 시트만 다시**(B234 ③ — 새 길의 힌트) — 그 프레임만 읽어 구조 훅(진행 사건 0)으로 다시 세우고 봉투의 그 프레임 청크 · 구조 셈의
    그 칸 · 구조 블록을 갈아 끼운다(다른 프레임 판단 · 청크 · 좌표 · 그림 단계 0 · 새 청크는 좌표 태깅 전 조각 그대로) · 같은 `res`."""
    raw, adapter, _empty = _read_doc(res, path, sheet_roles, None, adapter)
    if raw.get("sheets") is not None:
        raw = {**raw, "sheets": [s for s in raw["sheets"] if s.get("name") == frame]}
    hook, _made, tally = _structure_hook(structure, doc_id, {}, fixes, sheet_roles)
    new = mark_roles(_extract(adapter, raw, doc_id, {}, {}, [], None, None, hook), sheet_roles)
    env, frs = res.envelope, res.report["structure"]["프레임"]
    frs.update(tally.get("프레임") or {})
    at = next((i for i, c in enumerate(env["chunks"]) if (c.get("meta") or {}).get("frame") == frame), len(env["chunks"]))
    env["chunks"] = [c for c in env["chunks"] if (c.get("meta") or {}).get("frame") != frame]
    env["chunks"][at:at] = new
    env["structure"] = struct_rule.block(res.report["structure"], env["chunks"])
    return res


def _env_extras(env, res, doc_coord, dk_tally, nodes=None, labels=None, boxes=None, reading=None, link=None, interpret=None):
    """봉투의 문서 칸 — 문서 좌표(B102 ② — 맥락 줄 · 좌표 줄) · **덱 블록**(B143 ② — `deck.overview` · `deck.slides[]` — 덱 판단의
    정본 · 맥락 줄의 개요 칸 · 사람용 md가 읽는다) · **구조 블록**(B146 ① — 엑셀 · Word의 구조 판단 · 단위마다 목차 · 청크 경계 ·
    판단 기록 — `struct_rule.block` · 사람용 md가 읽는다) · 캡처 쪽 수(B125 ② — 추출이 원본에서 쪽을 뜬다) · **열 머리 글**(표 —
    `field_labels` — 출력 필드 → 문서 머리 글 · 표 청크 벡터의 머리 · B153 ①) · **상자 목록**(쪽 문서 — 상자마다 위치 · 크기 · B156 ①) ·
    **판독 블록**(B156 ② — 쪽마다 그림 · 배치 관계 · 쪽 요약 · 메타 — 청크 밖) · **연결 블록**(B228 ① — 쪽마다 언급 대상의 연결 · 쪽
    좌표 · 셈 — 청크 밖) · **해석 블록**(B233 — 해석 길에만 · 청크 밖). 없는 칸은 키도 없다."""
    if interpret is not None:
        env["interpret"] = interpret
    if doc_coord:
        env["doc_coord"] = doc_coord
    if labels:
        env["field_labels"] = labels
    if dk_tally:
        env["deck"] = deck_mod.block(dk_tally, env.get("chunks"), nodes)   # 공정 표기마다 골격 대조(태깅과 같은 색인 — B151 ④)
    if (res.report.get("structure") or {}).get("프레임"):
        env["structure"] = struct_rule.block(res.report["structure"], env.get("chunks"))   # 구조 블록 (B146 ① — 엑셀 · Word)
    if res.report.get("capture_pages"):
        env["capture"] = {"pages": res.report["capture_pages"]}
    if boxes:
        env["boxes"] = boxes
    if reading:
        env["reading"] = reading
    if link:
        env["link"] = link


def _deck_hook(deck, doc_id, kept_map, fixes, event=None):
    """덱 구조 훅(B125 ③) — `(훅 또는 None, 새로 받은 판단, 셈)` · 고침은 `@덱` 프레임 · 문서 좌표를 받지 않는다(B151 ①) · `event`가
    오면 부르기 전 예고 · 끝(덱은 문서당 한 번 — 진행 사건 B223 ②)."""
    made, tally = {}, {}
    if deck is None:
        return None, made, tally
    hook = deck_mod.hook(deck, doc_id, kept=kept_map.get("deck"), made=made, tally=tally, fixes=(fixes or {}).get(deck_mod.FRAME))
    if not callable(event):
        return hook, made, tally

    def fn(slides):
        event({"단계": "덱", "때": "예고", "n": len(slides), "재사용": int(bool(kept_map.get("deck")))})
        out = hook(slides)
        n = tally.get("수") or {}
        event({"단계": "덱", "때": "끝", "n": len(slides), "호출": n.get("호출", 0), "재사용": n.get("재사용", 0)})
        return out
    return fn, made, tally


def _pages(res, reading, doc_id, path, raw, dk_tally, kept_map, fixes, capture):
    """쪽 문서의 판독 또는 해석 — `(판독 블록, 새 판독, 해석 블록, 새 해석)` · 진입점이 해석 함수를 꽂았으면(B233 — 시험 운행) 옛 판독을
    부르지 않는다."""
    from parser import interpret as it
    if it.ASK is not None:
        return (None, {}) + _interpret_pages(res, doc_id, path, raw, dk_tally, kept_map, fixes, capture)
    return _read_pages(res, reading, doc_id, path, raw, dk_tally, kept_map, fixes, capture) + (None, {})


def _interpret_pages(res, doc_id, path, raw, dk_tally, kept_map, fixes, capture):
    """쪽 해석(B233 — 진입점이 해석 함수를 꽂았을 때만 · 판독 대신) — `(해석 블록, {보존 프레임: 새로 받은 것})` · 판독 보존분 · `@판독`은
    읽기만(지움 존중) · 해석 표 · 끝 줄의 재료는 `report["interpret"]`."""
    from parser import interpret as it
    made, made_file, tally = {}, {}, {}
    block = it.hook(it.ASK, doc_id, path, raw, dk_tally, kept=kept_map.get("interpret"), kept_file=kept_map.get("interpret@file"),
                    made=made, made_file=made_file, tally=tally, fixes=(fixes or {}).get(it.FRAME),
                    rfixes=(fixes or {}).get(reading_mod.FRAME), capture=capture)
    if tally:
        res.report["interpret"] = tally
    return block or {"pages": []}, {"interpret": made, "interpret@file": made_file}


def _read_pages(res, reading, doc_id, path, raw, dk_tally, kept_map, fixes, capture):
    """쪽 판독(B156 ②) — 덱 판단 다음 · 쪽마다 · `(판독 블록 또는 None, 새로 받은 판독)` · 판독 표 · 끝 줄의 재료는 `report["reading"]`."""
    made, tally = {}, {}
    block = reading_mod.hook(reading, doc_id, path, raw, dk_tally, kept=kept_map.get("reading"), made=made, tally=tally,
                             fixes=(fixes or {}).get(reading_mod.FRAME), capture=capture)
    if tally:
        res.report["reading"] = tally
    return block, made


def parse(adapter, doc_id, path, *, layer=None, revision="R1",
          context=None, closed_list=None, parsed_at="2026-01-05T00:00:00",
          summarize=None, pick_coord=None, map_structure=None,
          max_rows=None, progress=None, coord_notice=None, coord_cap=None,
          sheet_roles=None, no_images=False,
          image_notice=None, doc_coord=None, structure=None, structure_fixes=None, deck=None, capture=False, structure_confirmed=None,
          reading=None, event=None, link=None):
    """문서 하나를 계약 JSON으로. 어댑터는 모듈(또는 ADAPTER+extract를 가진 객체).

    **LLM 3지점은 함수로 온다**(B48 · 문서 7 §7.6-B-1) — 파서는 모드를 읽지 않는다:

    | 인자 | 지점 | 오면 | 안 오면(§7.1 대체) |
    |---|---|---|---|
    | `summarize(ref, image=, mime=, context=, page=)` | ④이미지 요약 | 실호출 | 고정 문자열 |
    | `map_structure(doc_id, lines)` | ⑦구조 지도 | 실호출 | 번호 패턴 휴리스틱 |
    | `pick_coord(surface, cands, row=, field=, doc_coord=)` | ⑨좌표 태깅(같은지 판단 — 답 꼴 같다 · 다르다 · 애매 · B181) | 실호출 | 닫힌 목록 정확 일치 |
    | `structure(doc_id, frame, labels)` | ⑪ 안의 문서 구조(B119 ①) | 산문 시트마다 실호출(mock은 힌트) | 고정 규칙 그대로 |
    | `deck(doc_id, slides)` | ⑪ 안의 덱 구조(B125 ③ · `capture` 참이면 쪽 번호를 달아 추출이 캡처를 붙인다 — B125 ②) | PPT 덱마다 1회(mock은 힌트) | 지금 방식 |
    | `reading(doc_id, 입력, …)` | ④ 안의 쪽 판독(B156 ② — 덱 판단 다음 · `capture` 참이면 쪽 캡처를 주 입력으로) | PPT · PDF 쪽마다 1회(mock은 힌트) | 판독 없음 |
    | `link(doc_id, 판독 블록, 좌표 목록, …)` | ② 안의 쪽 판단(B228 ① — 판독 다음 · 언급 대상 → 골격 · 그래프) | 언급 대상이 있는 쪽마다 1회(mock은 힌트) | 연결 없음 |

    `structure_fixes`(`{프레임: {행: 고침}}`)는 사람이 구조 표에서 고친 것(등록 단 — 데이터로 받는다 · B119 ③) · `event`는 진행 사건(B223).
    만드는 것은 CLI 진입점이다(`cli.parse.injections()`) — 모드는 거기서 한 번 정해 아래로 내려온다(「함수 없이 실호출」은 거기서 막는다).

    **`sheet_roles`도 같은 결이다**(B83 ①): `{시트 이름: "prose"|"ref"|"skip"}`을 **데이터로**
    받아 `skip`은 어댑터에 넘기지 않고 `ref` 시트의 조각에 `meta.sheet_role`을 단다.
    파서는 그 값이 어디서 왔는지(사람의 답인지 플래그인지) 모르고 기록도 읽지 않는다 — 묻는 자리는 CLI의 관문 하나다.
    """
    res = ParseResult(doc_id)
    raw, adapter, empty = _read_doc(res, path, sheet_roles, max_rows, adapter)     # 기본 어댑터는 형식으로 고른다 (B224 ①)
    a = adapter.ADAPTER
    exp = preflight.fill_data_start(a.get("expects") or {})       # 범위 헤더면 데이터 첫 행 = 끝 + 1 (B215 ①)

    if a.get("payload_kind") == "table" and len(raw.get("sheets") or []) > 1:     # 표 어댑터는 표 시트 하나만 본다 (B214 ④)
        from parser.reader import sheet_of
        _sh = sheet_of(raw, exp)[0]
        raw = {**raw, "sheets": [_sh]} if _sh else raw

    # 지도와 이미지 요약은 **같은 보존 규칙**을 탄다(문서 6 §6.3) — 매 인입 새로 부르면 text가 흔들려 그 문서의 chunk_id가
    # 전량 이동한다. **원본 파일 바이트 해시**로 재사용을 판정한다 — `doc_hash`는 에이전트 소유라
    # 파싱 시점에는 아직 없다(2A P-D 허브 판정 · §2.7-①).
    src_hash = struct_map.source_hash(path)
    kept_map = struct_map.load_kept(doc_id, src_hash) or {}
    kept_maps = dict(kept_map.get("maps") or {})
    made_maps, map_picks = {}, []

    ok, detail = preflight.check(adapter, raw)                       # ② preflight
    if not ok:
        return res.fail("adapter_mismatch",
                        f"양식 표류 — 어댑터 '{a['doc_type']}' v{a.get('adapter_version')}",
                        detail)

    st_fn, made_struct, st_tally = _structure_hook(structure, doc_id, kept_map, structure_fixes, sheet_roles,
                                                   structure_confirmed, _doc_ctx(a, doc_coord, raw), event)
    dk_fn, made_deck, dk_tally = _deck_hook(deck, doc_id, kept_map, structure_fixes, event)
    try:                                                             # ③ extract
        pieces = _extract(adapter, raw, doc_id, kept_maps, made_maps, map_picks,
                          map_structure, src_hash, st_fn, dk_fn)
    except Exception as e:                                           # C14 — 통째 실패
        return res.fail("parse_failure", f"{type(e).__name__}: {e}")
    if a.get("payload_kind") == "prose" and not pieces:              # 조각 0 — 판독 · 그림 요약(LLM) 앞에서 멈춘다 (B224 ②)
        return res.fail("parse_failure", empty)
    if st_tally.get("프레임"):
        res.report["structure"] = st_tally            # 구조 표 · 약한 구조 신호의 재료 (B119 ①③)
        if raw.get("toc_field_lines"):
            st_tally["목차 필드"] = raw["toc_field_lines"]   # 리더가 거른 목차 필드의 줄 수 — 구조 확인 한 줄 (B138 ③)
    res.report.update({"deck": dk_tally} if dk_tally else {})      # 덱 구조 표 · 끝 줄의 재료 (B125 ③)
    rd_block, made_reading, it_block, made_it = _pages(res, reading, doc_id, path, raw, dk_tally, kept_map, structure_fixes,
                                                       capture and not no_images)

    pieces, rep = normalizer.normalize(                               # ④ normalizer
        pieces,
        multi_fields=[exp["multi_value_field"]] if exp.get("multi_value_field")
        else list(exp.get("multi_value_fields") or []),
        seps=exp.get("multi_value_seps") or (
            [exp["multi_value_sep"]] if exp.get("multi_value_sep") else None),
        groups=exp.get("multi_value_groups") or (), fill=exp.get("fill_down"))   # 짝 묶음(B211 ②) · 빈 칸 이어받기(B217 ②)
    rep.update({"coord_up": normalizer.coord_up(pieces)} if normalizer.coord_up(pieces) else {})   # 좌표 상위로 붙는 행 (B217 ②)
    res.report["normalizer"] = rep
    pieces = mark_roles(pieces, sheet_roles)    # `ref` 시트의 조각에 표시를 단다
    pieces = _drop_images(res, pieces, no_images)

    # **층은 호출자가 준다**(B85 ②) — 닫힌 목록을 직접 받은 경우만 층 없이 돈다.
    nodes = closed_list if closed_list is not None else tagger.coord_list(layer)     # 골격 + 잠정 골격 노드 (B182 ②)
    lk = link(doc_id, rd_block, nodes, kept_map.get("reading"), made_reading, event) if link and rd_block else None   # 대상 연결 (B228 ①)
    # 지도와 이미지 요약은 **같은 보존 규칙**을 탄다(문서 6 §6.3) — 매 인입 새로
    pieces = _parse_images(res, pieces, raw, path, doc_id, summarize, kept_map,
                           kept_maps, made_maps, map_picks, src_hash,
                           image_notice, made_struct, made_deck, capture=capture and not no_images,
                           made_reading=made_reading, event=event, made_interpret=made_it)
    # **문서 좌표**(B102 ② — 사람·기록·파일명 · 인입이 정해 데이터로 준다): 시트명·제목 대조는 그 서브트리
    # 안에서만 받고, 그래도 빈 조각(표·산문 공통)은 문서 좌표를 물려받는다
    pieces = normalizer.blank_coords(pieces)     # 좌표 칸의 빈칸 표시 → 빈 값(문서 좌표를 물려받는다 — B113 ②)
    pieces = tagger.coord_from_section(pieces, layer=layer, nodes=nodes, doc_coord=doc_coord,
                                       deck=(dk_tally or {}).get("결정"),     # 덱 판단 조각은 지금 그대로(B157)
                                       prose=a.get("payload_kind") == "prose", link=lk)   # 산문 — 문서 좌표는 힌트 (B227 ②) · 연결 좌표 (B228 ②)
    # **좌표 태깅의 계획과 결과를 리포트에 남긴다**(B69 ②) — 화면이 흘러간 뒤에도
    pieces = _parse_coord(res, pieces, a, layer, nodes, pick_coord, coord_cap,
                          coord_notice, progress, doc_coord=doc_coord)

    env = tagger.envelope(adapter, doc_id, path, pieces, revision=revision,
                          parsed_at=parsed_at, parser_version=PARSER_VERSION,
                          context=context)
    _env_extras(env, res, doc_coord, dk_tally, nodes,
                preflight.field_labels(raw, exp) if a.get("payload_kind") == "table" else None,
                reading_mod.boxes(raw), rd_block, lk, interpret=it_block)
    ok, defects = validator.check(env)                               # ⑥ validator
    dk_bad = deck_mod.mismatch(env)                                  # 덱 블록 ↔ 청크 칸(투영) — 어긋나면 결함 (B143 ②)
    if dk_bad:
        ok, defects = False, list(defects or []) + [f"[결함] {x}" for x in dk_bad]
    if not ok:
        return res.fail("parse_failure", "계약 self-check 실패 (문서 단위 — C14)",
                        {"defects": defects})
    # 좌표의 목록 대조는 **보고**다 — 목록 밖 이름의 판정은 인입 소관(orphan_anchor).
    res.report["coords"] = validator.coord_report(env, nodes)

    res.ok, res.envelope = True, env
    res.report["pieces"] = len(pieces)
    res.report["split"] = _split_stats(adapter, raw, pieces, map_picks)
    return res


def _split_stats(adapter, raw, pieces, map_picks):
    """**분할 크기 분포**(B45) — 자르는 규칙은 건드리지 않고 결과만 잰다.

    **어댑터 경로에도 레벨별 분포를 낸다**(B45 정정 ④) — 사람이 상수를 고를 재료다. 지도 경로가 이미 내는 그 형태를 쓴다: 새 형태를
    만들면 화면이 둘로 갈린다. `split_level`을 선언한 어댑터면 고른 값도 함께 보인다. **어댑터가 제 계산을 내놓으면 그것이
    정본이다**(B58 ③) — 고정 산문 어댑터는 신호 넷(번호·굵게·들여쓰기·가로병합)으로 계층을 읽는데, `adapter_level_picks`는 번호 패턴
    하나만 본다. 두 벌이 다른 답을 내면 화면의 레벨과 실제로 자른 레벨이 갈린다."""
    a = adapter.ADAPTER
    if not map_picks and a.get("payload_kind") == "prose":
        rep = getattr(adapter, "level_report", None)
        picks = rep(raw) if callable(rep) else struct_map.adapter_level_picks(a, raw)
        if picks:
            map_picks = picks
    return struct_map.split_stats(pieces, map_picks)
