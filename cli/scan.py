# -*- coding: utf-8 -*-
"""칸 0.2 — **인입 · 등록의 지문 대조 함수**(n9 — 파서_명세 §5 · 카드 C15) — 문서 헤더 지문 ↔ 어댑터 `expects.header_labels` 일괄
대조(결정적 — LLM 아님) → 후보 목록(일치 내역 포함). **유일 일치여도 자동 라우팅하지 않는다**(P7) · 비정형(prose) 어댑터는 대조
대상이 아니다(지정 필수) · 대조는 preflight와 같은 연산의 재사용 · **어떤 데이터도 쓰지 않는다** · 어댑터 소재지는 등록부가 정본.

    _load · adapters · match_detail · scan     인입(`cli/ingest_select` · `cli/ingest` · `cli/sheet_gate`)과 등록(`cli/register`)이 부른다
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

from core.llm import gateway
from core.state import fixtures, registry, store
from parser import preflight
from parser.reader import read

# **등록부가 정본**이다(n6 확정분 — P3). 등록부에 어댑터가 없는 내장 doc_type을 위해
# mock 소재지를 뒤에 둔다 — P트랙 이전의 잔재이고, 등록이 쌓이면 자연히 비어 간다.
# **존재하는 것만 돌려준다** — 구판은 없는 디렉터리를 그대로 glob해 모듈로
# 로드하려다 하드 크래시했다(§2-4 실측). 참조 어댑터는 픽스처이고, 사내에서는
# 없는 것이 정상이다 — 정본 어댑터는 등록부가 가리킨다.
ADAPTER_DIRS = fixtures.dirs(fixtures.ADAPTERS, fixtures.FIXTURE_ADAPTERS)


def _refuse_missing(miss):
    """등록부 결손의 상태 거부 — 원인 + 그대로 칠 수 있는 다음 줄 (B61 계약).

    **빼지 않고 막는다.** 결손을 목록에서 빼면 화면이 조용해지고, 그 조용함이
    이번 실측의 증상이다.
    """
    if not miss:
        return
    head = miss[0]
    who = (f" · 승인 {head['approved_by']}" if head.get("approved_by") else "")
    when = (f"등록 {str(head.get('approved_at'))[:10]}" if head.get("approved_at")
            else "등록 시점 미상")
    raise SystemExit(                                                      # [상태]
        f"[등록부] '{head['doc_type']}'이 가리키는 {head['path']}가 없다 "
        f"({when}{who})"
        + (f" · 결손 {len(miss)}건" if len(miss) > 1 else "") + "\n"
        f"  ▶ 다음 줄 — 이식이면 넷을 같이 옮긴다: {store.path(store.DOC_TYPES)} · "
        f"adapters/<dt>.py · schemas/<dt>.json · review/<dt>/\n"
        f"     아니면 등록을 다시 한다: python -m cli.register generate "
        f"{head['doc_type']} {head.get('layer') or '<층>'} <표본> --revise")


def _load(path):
    spec = importlib.util.spec_from_file_location(f"scan_{Path(path).stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def adapters(paths=None):
    """어댑터 실물 목록 — 경로가 오면 그것만, 없으면 **등록부 (+ mock이면 기본 소재지)**.

    등록부가 앞에 온다 — 같은 doc_type이 양쪽에 있으면 등록된 실물이 정본이다.

    **기본 소재지는 mock 자산이다**(B70 ① · 문서 7 §7.5) — 픽스처 어댑터 폴더가
    `USE_MOCK`과 무관하게 열려, 사내 화면이 cp·pfmea·ipqc를 대조 목록에 띄웠다
    (실측 열째). `--adapters <경로>`로 **사람이 준 경로는 그대로** 쓴다: 명시는
    의도다.

    **등록부 결손은 조용히 넘기지 않는다**(B70 ②) — 등록부가 가리키는 실물이
    없으면 여기서 멈춘다. 거르고 진행하면 같은 화면이 「내장 셋만 있다」로 보이고,
    사람은 자기가 등록한 doc_type이 사라진 이유를 어디에서도 못 본다.
    """
    from core.state.registry import adapter_paths
    files = []
    if paths is None:
        _refuse_missing(registry.missing_assets())
        files += [p for _dt, p in adapter_paths()]
    for p in (paths if paths else (ADAPTER_DIRS if gateway.use_mock() else [])):
        p = Path(p)
        files += sorted(p.glob("*.py")) if p.is_dir() else [p]
    out, seen = [], set()
    for f in files:
        if f.stem.startswith("_") or f.resolve() in seen:
            continue
        seen.add(f.resolve())
        mod = _load(f)
        if isinstance(getattr(mod, "ADAPTER", None), dict):
            out.append((f, mod))
    return out


def _header_actual(raw, header_row, expects=None):
    """그 행의 실물 헤더 문자열 배열 — **preflight 함수를 그대로 부른다**(B62 ①).

    구판은 같은 계산을 여기서 다시 썼고, `format != "xlsx"` 검사까지 복제해
    **CSV에 대해 preflight와 똑같이 눈을 감았다** — 지문 스캔도 CSV를 영영 못 골랐다.
    두 벌이면 한쪽만 고쳐지는 날이 온다.
    """
    return preflight.header_labels(raw, header_row, expects)


def match_detail(raw, mod):
    """어댑터 1개와의 대조 내역 — 후보 판정은 **완전 일치**(누락 0·잉여 0)다."""
    a = mod.ADAPTER
    if a.get("payload_kind") != "table":
        return {"doc_type": a.get("doc_type"), "eligible": False,
                "note": "비정형(prose) — 헤더 지문 대상 아님(지정 필수)"}
    exp = a.get("expects", {})
    declared = exp.get("header_labels") or []
    hr = exp.get("header_row")
    if not declared or not hr:
        return {"doc_type": a.get("doc_type"), "eligible": False,
                "note": "expects에 header_labels/header_row 없음 — 대조 불가"}
    actual = _header_actual(raw, hr)
    missing = [h for h in declared if h not in actual]
    extra = [h for h in actual if h not in declared]
    return {"doc_type": a.get("doc_type"), "eligible": True,
            "declared": len(declared), "matched": len(declared) - len(missing),
            "missing": missing, "extra": extra,
            "candidate": not missing and not extra}


def scan(doc_path, adapter_paths=None):
    """일괄 대조 — 후보 목록을 돌려줄 뿐 **파싱하지 않는다**(자동 라우팅 금지)."""
    raw = read(str(doc_path))
    # **지문 대상인가는 `sheets`가 답한다 — 포맷 이름이 아니다**(B66 ① · 문서 6
    # §6.4 「포맷을 보지 않는다 … csv도 같은 규약」 · 문서 1 C37).
    #
    # 구판은 `FINGERPRINTABLE = ("xlsx",)`라 **CSV를 대조조차 하지 않았고**, 빈
    # 결과가 인입에서 「대조할 정형 어댑터가 없다」로 번역됐다(사내 실측). 같은
    # 병의 셋째 자리다 — `preflight.header_labels`(B62 ①-a) · `_header_actual`의
    # 복제본 · 이 튜플. **포맷 이름을 코드에 다시 쓰지 않는다**가 이 항목의 성질이다.
    #
    # PDF·PPTX는 여전히 대상이 아니다(B53) — 헤더 행이라는 것이 없어 **물어볼 수
    # 없는 질문**이고, 그대로 대조하면 전 어댑터에 「누락 13건」이 줄줄이 뜬다.
    if not raw.get("sheets"):
        return {"doc": str(doc_path), "details": [], "candidates": [],
                "not_fingerprintable": Path(str(doc_path)).suffix.lstrip(".").lower()
                                       or "포맷 미상", "_mods": {}}
    # **어댑터(변형) 단위로 대조한다**(B190 ② · 문서 6 §6.5-3) — doc_type 이름으로 묶으면 같은 doc_type의 둘째 변형이 덮인다 ·
    # 열쇠(`label`)는 기본 변형이면 doc_type 그대로 · 더한 변형이면 `<doc_type>@<이름>`
    vmap = {Path(q).resolve(): name for _dt, name, q in registry.adapter_variants()}
    details, mods = [], {}
    for f, mod in adapters(adapter_paths):
        d = match_detail(raw, mod)
        d["adapter_path"] = str(f)
        d["variant"] = vmap.get(Path(f).resolve())
        d["label"] = (d["doc_type"] if d["variant"] in (None, registry.BASE_VARIANT)
                      else f"{d['doc_type']}{registry.VARIANT_SEP}{d['variant']}")
        details.append(d)
        mods[d["label"]] = (f, mod)
    return {"doc": str(doc_path),
            "details": details,
            "candidates": [d["label"] for d in details if d.get("candidate")],
            "_mods": mods}
