# -*- coding: utf-8 -*-
"""칸 2.7 — normalizer — 자기완결 보정 4기능 (파서_명세 §3 · CH2 2.2 계약 ③ · D-12 확정).

    ①상동 해소  ②병합 셀 전개  ③복수값 분리  ④nested 평탄화

**자기완결성이 계약이다**(C4): 조각 하나만 봐도 뜻이 서야 한다. "〃"는 위 행을 봐야
알고, 병합 셀은 좌상단을 봐야 알고, "실링 폭, 실링 강도"는 두 관리항목이 한 칸에
있는 것이고, 중첩 구조는 role 핸들러가 못 읽는다 — 넷 다 **인입 전에** 푼다.

**이미 자기완결인 산출은 통과시켜도 변하지 않는다**(멱등). 어댑터가 자기 안에서 상동을
풀고 복수값을 전개한 경우가 그렇다 — 여기서 또 전개하면 **이중 전개**가 되어 조각이
증식한다. 그래서 전 기능이 "풀 것이 있을 때만" 손댄다.

**구분자는 관찰 상수다**(D-12): 기본 닫힌 목록 + 어댑터 `expects`로 doc_type별 재정의.
"""
from __future__ import annotations

DITTO = {"〃", "〝", "상동", "same as above"}
DEFAULT_SEPS = [",", "/", "\n"]                 # D-12 기본 닫힌 목록

#: **빈칸 표시**의 기본 닫힌 목록(B113 ②) — 사내는 공통 config `null_markers`로 고친다(목록이 데이터다).
#: 비교는 공백을 무시한다(「해당 없음」 = 「해당없음」). 파서는 core를 import하지 않으므로 목록은 함수로
#: 주입된다(`core.paths.bind_parser`) — 주입이 없으면(킷 · 시험) 이 기본값.
NULL_MARKERS = ("-", "—", "–", "N/A", "n/a", "해당 없음", "해당없음", "없음", "공통", "전 공정")   # 공정 이름 아님(B182 ①)
_MARKERS = None
#: 좌표 칸 — 빈칸 표시면 비워 문서 좌표를 물려받는다(계약 B `process_coord` 블록의 두 칸)
COORD_FIELDS = ("process_ref", "process_group")
#: **파서 표지** — 파서(이 파일 · `tagger` · `coord_rows`)가 표 행의 `meta`에 다는 키의 닫힌 목록(B182 ⓪).
#: 구축은 이 키만 구조로 보고 뺀다 — 문서가 실어 온 `meta` 값(어댑터 산출)은 지금처럼 `unknown_field`(B72 ②).
#: 파서에 표지를 더하면 여기에도 더한다.
ROW_MARKS = frozenset({"null_marked", "coord_from_section", "coord_other", "coord_ignored", "coord_shared_skip",
                       "coord_from_doc", "coord_tag_source", "coord_tag_from", "coord_tag_scope", "coord_tags",
                       "coord_judge", "group_from_ref", "coord_unjudged"})


def use_null_markers(fn):
    """목록을 돌려주는 함수를 주입한다(상태 루트의 공통 config)."""
    global _MARKERS
    _MARKERS = fn


def null_markers():
    if _MARKERS is None:
        return NULL_MARKERS
    try:
        got = _MARKERS()
    except Exception:                               # noqa: BLE001 — 읽지 못하면 기본값(파싱을 막지 않는다)
        return NULL_MARKERS
    return tuple(got) if got is not None else NULL_MARKERS


def null_marker(value, markers=None):
    """**빈칸 표시인가**(B113 ②) — 그렇다면 원문(앞뒤 공백 뺀 것) · 아니면 None. 문자열만 · 공백 무시 비교.
    표(좌표 칸 · 개체 칸)와 산문(추출 개체 표기 · 소속 이름)이 이 함수 하나를 쓴다."""
    if not isinstance(value, str):
        return None
    k = "".join(value.split())
    if not k:
        return None
    for m in (null_markers() if markers is None else markers):
        if k == "".join(str(m).split()):
            return value.strip()
    return None


def coord_refs(value):
    """**조각 · 청크의 공정은 목록이다**(B125 ④) — `process_ref` 값(문자열 하나 · 목록 · 없음)을 늘 목록으로 읽는 손 하나.
    표 · 산문 · 렌즈 · 층 전부 이 함수로 읽는다(빈 값 · 빈칸 표시 · 겹침은 뺀다 · 순서는 그대로)."""
    vals = value if isinstance(value, (list, tuple)) else [value]
    out = []
    for v in vals:
        if isinstance(v, str) and v.strip() and not null_marker(v) and v not in out:
            out.append(v)
    return out


def coord_source(p):
    """**조각 좌표의 출처 한 함수**(B237 ② — 화면 넷이 센다 · 봉투 표시에서) — 자기 · 상위 칸 · 문서 좌표 · 학습 · LLM 태깅 · 연결 · 없음."""
    m, g = p.get("meta") or {}, p.get(COORD_FIELDS[1])
    if not p.get(COORD_FIELDS[0]):
        return "상위 칸" if isinstance(g, str) and g.strip() and not null_marker(g) and not m.get("group_from_ref") else "없음"
    return "문서 좌표" if m.get("coord_from_doc") else {"learned": "학습", "live": "LLM 태깅"}.get(m.get("coord_tag_source")) or (
        "연결" if m.get("coord_from_link") else "자기")


def coord_up(records):
    """**좌표 상위로 붙는 행**(B217 ② — 좌표 칸이 비고 상위 칸이 있다 · 구축이 상위에 붙인다) → `[(상위, 행 수)]`(이름 차례)."""
    low = {}
    for g in (p[COORD_FIELDS[1]] for p in records or [] if coord_source(p) == "상위 칸"):     # 출처 한 함수(B237 ②)
        low[g] = low.get(g, 0) + 1
    return sorted(low.items())


def coord_up_line(ups, at=None):
    """그 한 줄(등록 관문 · 인입 [5/7] · `show report`가 같은 문면 · `at`이면 상위마다 `→ 경로(단)` — B237 ③) — 없으면 None."""
    if not ups:
        return None
    return (f"좌표 상위로 붙음 {sum(n for _g, n in ups):,}행 — {COORD_FIELDS[0]} 빔("
            + " · ".join(f"{g} {n}행" + (f" → {at[g]}" if at and at.get(g) else "") for g, n in ups[:5]) + (" …" if len(ups) > 5 else "")
            + "에 붙었다)")


def coord_value(refs):
    """목록 → 저장 꼴(쓰는 손 하나) — 없으면 None · 하나면 그 이름(어댑터 · 저장된 산출과 같은 꼴) · 둘 이상이면 목록."""
    refs = coord_refs(refs)
    return None if not refs else (refs[0] if len(refs) == 1 else refs)


def coord_text(value, sep=" · "):
    """화면 · 맥락 줄의 공정 칸 — 목록을 한 줄로(없으면 빈 글)."""
    return sep.join(coord_refs(value))


def blank_coords(pieces, fields=COORD_FIELDS):
    """좌표 칸의 빈칸 표시 → 빈 값 — 다음 단계(`tagger.coord_from_section`)가 문서 좌표를 물려준다(지금 규칙) ·
    비운 칸은 `meta.null_marked`(있을 때만 — 표시 없는 조각은 그대로)."""
    out = []
    for p in pieces:
        hit = [f for f in fields if null_marker(p.get(f))]
        if hit:
            p = dict(p)
            m = dict(p.get("meta") or {})
            for f in hit:
                p[f] = None
            m["null_marked"] = sorted(set(m.get("null_marked") or []) | set(hit))
            p["meta"] = m
        out.append(p)
    return out


def _col(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


# ---------------------------------------------------------------- ② 병합 전개
def expand_merged(sheet):
    """병합 범위의 좌상단 값을 범위 내 전 셀에 복제한다 — **원본을 바꾸지 않는다.**

    reader는 병합을 전개하지 않고 범위만 준다(계약) — 전개는 여기 몫이다.
    """
    cells = dict(sheet.get("cells") or {})
    for rng in sheet.get("merged") or []:
        if ":" not in str(rng):
            continue
        tl, br = str(rng).split(":", 1)
        try:
            c1 = _idx(tl); c2 = _idx(br)
        except ValueError:
            continue
        val = cells.get(tl)
        if val is None:
            continue
        for r in range(c1[1], c2[1] + 1):
            for c in range(c1[0], c2[0] + 1):
                key = f"{_col(c)}{r}"
                if cells.get(key) in (None, ""):
                    cells[key] = val
    return cells


def _idx(addr):
    letters = "".join(ch for ch in addr if ch.isalpha())
    digits = "".join(ch for ch in addr if ch.isdigit())
    if not letters or not digits:
        raise ValueError(addr)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n, int(digits)


# ---------------------------------------------------------------- ① 상동 해소
def resolve_ditto(records, fields=None, marks=DITTO, blank=(), scope=()):
    """상동 기호를 **같은 필드의 직전 실값**으로 치환한다. 없으면 그대로 둔다.

    `blank`는 **빈 칸도 상동으로 볼 필드**(B217 ② — 어댑터 `expects.fill_down.fields`) · `scope`는 **끊는 필드**(그 값이 바뀌면
    `blank` 필드는 위 행을 이어받지 않는다 — 끊긴 뒤 첫 행이 비면 그대로 · 자기완결 검사가 잡는다).

    직전 값이 없으면(첫 행이 상동) 채울 근거가 없으므로 건드리지 않는다 —
    validator의 자기완결 검사가 그것을 잡는다. 여기서 추측하지 않는다.

    **`marks=None`은 「상동 없음」이다**(B76 ④ⓐ · 사내 실측 열여섯째). 기본값은
    인자를 **안 줄 때만** 살아서, 호출자가 `None`을 계산해 넘기면 79행이
    `v.strip() in None`으로 죽었다 — 문자열 셀 하나만 있어도 터진다. 공용 코어가
    호출자의 `None`에 죽으면 그 위의 **어댑터 전부**가 죽는다(스켈레톤을 그대로
    채운 어댑터가 정확히 그 모양이었다).
    """
    marks, blank = set(marks or ()), list(blank or ())
    scope = [scope] if isinstance(scope, str) else list(scope or ())
    prev, out, hits, last = {}, [], 0, {}
    for rec in records:
        r = dict(rec)
        cur = {s: r[s] for s in scope if r.get(s) not in (None, "") and not (isinstance(r[s], str) and r[s].strip() in marks)}
        if any(s in last and last[s] != v for s, v in cur.items()):
            for f in blank:                                    # 상위가 바뀌었다 — 빈 칸은 이어받지 않는다
                prev.pop(f, None)
        last.update(cur)
        for f in blank:
            if r.get(f) in (None, "") and f in prev:
                r[f] = prev[f]
                hits += 1
        for f in (fields or r.keys()):
            v = r.get(f)
            if isinstance(v, str) and v.strip() in marks:
                if f in prev:
                    r[f] = prev[f]
                    hits += 1
            elif v not in (None, ""):
                prev[f] = v
        out.append(r)
        # 치환한 값도 다음 행의 기준이 된다(연쇄 상동)
        for f in (fields or r.keys()):
            if r.get(f) not in (None, ""):
                prev[f] = r[f]
    return out, hits


# ---------------------------------------------------------------- ③ 복수값 분리
def split_multi(records, fields, seps=None, locator_key="source_locator", groups=()):
    """한 칸의 복수값을 **행으로 전개**한다 — 첫 일치 구분자·첫 대상 필드 하나만.

    전개하면 `source_locator`에 `#n` 접미를 붙여 유일성을 지킨다(파서_명세 §5 규약 1).
    **전개할 것이 없으면 원본을 그대로 돌려준다**(멱등 — 이중 전개 방지).
    `groups`는 **짝 묶음** `[[칸 A, 칸 B, …]]`(B211 ②) — 묶음 칸에서 처음 보이는 구분자로 그 칸들을 함께 나눠 **같은 차례로**
    행 전개(짧은 쪽은 빈 값 · 묶음 밖 칸은 복사) · 묶음이 나눈 레코드는 칸 하나 전개를 다시 타지 않는다.
    """
    seps = seps or DEFAULT_SEPS
    out, hits = [], 0
    for rec in records:
        rows = _group_rows(rec, groups, seps) or _field_rows(rec, fields, seps)
        if not rows:
            out.append(rec)
            continue
        hits += 1
        base = rec.get(locator_key)
        for i, vals in enumerate(rows, 1):
            r = {**rec, **vals}
            if base:
                r[locator_key] = f"{base}#{i}"
            out.append(r)
    return out, hits


def _field_rows(rec, fields, seps):
    for f in fields:
        v = rec.get(f)
        if not isinstance(v, str):
            continue
        for sep in seps:
            if sep in v:
                parts = [x.strip() for x in v.split(sep) if x.strip()]
                if len(parts) > 1:
                    return [{f: p} for p in parts]
                break
    return None


def _group_rows(rec, groups, seps):
    for g in groups or ():
        vals = {f: rec.get(f) for f in g if isinstance(rec.get(f), str)}
        sep = next((s for s in seps if any(s in v for v in vals.values())), None)
        parts = {f: [x.strip() for x in v.split(sep)] for f, v in vals.items()} if sep else {}
        n = max(map(len, parts.values()), default=0)
        if n > 1:
            return [{f: (ps[i] if i < len(ps) else "") for f, ps in parts.items()} for i in range(n)]
    return None


# ---------------------------------------------------------------- ④ nested 평탄화
def flatten(records, sep="."):
    """중첩 딕셔너리를 `부모.자식` 키로 편다 — **role 핸들러는 단일 값만 본다**(D6).

    `context`는 임의 딕셔너리가 계약이므로(CH2 2.2) 펴지 않는다. `meta`도 같다 —
    둘은 구조 필드이고 소비자가 role 핸들러가 아니라 시스템 코드다(C17).
    """
    keep = {"context", "meta", "carried"}            # 맥락 표지(`table_read.MARK` — B265)도 구조 필드다
    out, hits = [], 0
    for rec in records:
        r = {}
        for k, v in rec.items():
            if isinstance(v, dict) and k not in keep:
                hits += 1
                for k2, v2 in v.items():
                    r[f"{k}{sep}{k2}"] = v2
            else:
                r[k] = v
        out.append(r)
    return out, hits


# ---------------------------------------------------------------- 진입점
def normalize(records, *, ditto_fields=None, multi_fields=(), seps=None, groups=(), fill=None):
    """4기능을 순서대로 — 상동 → 복수값 → nested. (병합 전개는 셀 단계라 별도)

    돌려주는 것은 `(records, report)`이고 report는 기능별 적용 건수다 — **0이면
    이미 자기완결이었다는 뜻**이고, 그것이 정상이다(어댑터가 자기 안에서 풀었다).
    """
    recs, d = resolve_ditto(records, ditto_fields, blank=(fill or {}).get("fields") or (), scope=(fill or {}).get("scope") or ())
    recs, m = split_multi(recs, list(multi_fields), seps, groups=groups) if multi_fields or groups else (recs, 0)
    recs, f = flatten(recs)
    return recs, {"ditto": d, "multi": m, "nested": f}
