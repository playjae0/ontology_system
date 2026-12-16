# -*- coding: utf-8 -*-
"""칸 2.2 — preflight — 실행 전 정합 검사 (파서_명세 §5 규약 6 · 카드 C15).

    문서의 실물 지문  ↔  ADAPTER.expects     결정적 대조 (LLM 아님 — M2의 정신)

**등록 여부 조회를 대체하지 않는다.** 조회가 모드를 가르고(등록됐나 → 운영 / 아니면
구축), preflight는 **운영 모드 안의 양식 표류**를 잡는다. 불일치면 extract를 실행하지
않고 문서를 중단한 뒤 `adapter_mismatch`로 차이 내역과 adapter_version을 제시한다 —
이후 판단은 사람 둘 중 하나다: 어댑터 개정(구축 모드 재진입) 또는 신규 doc_type 등록.

**대조 재료는 `header_labels`다**(D-29 — table 한정). `columns`는 출력 필드명 매핑이라
프롬프트가 필드명 변환을 지시한 순간 표류 감지가 무력화된다. 그래서 둘을 갈랐다.
prose는 헤더 행이 없으므로 **분할 신호 상수의 존재**를 본다.
"""
from __future__ import annotations

import re

from .normalizer import _col, _idx
from .reader import norm_label, sheet_of

# 열문자의 꼴 — `A`·`AB`·`ZZZ`. **먼저 대조한다**(B64 ①): 지금까지 쓰인 어댑터의
# `columns` 값은 전부 열문자이므로, 이 꼴이면 옛 뜻을 그대로 지켜야 한다. 헤더 라벨이
# 마침 이 꼴이면(한 글자 대문자 헤더) 그 열은 열문자로 가리킨다.
COL_LETTERS = re.compile(r"^[A-Z]{1,3}$")



def span(hr):
    """`header_row` → `(시작, 끝)` — 정수면 `(n, n)` · `[시작, 끝]`이면 그 둘 · 아니면 None (B215 ① — 값 꼴은 이 둘뿐)."""
    if isinstance(hr, (list, tuple)) and len(hr) == 2 and all(isinstance(x, int) for x in hr):
        return int(hr[0]), int(hr[1])
    return (int(hr), int(hr)) if isinstance(hr, int) and hr else None


def is_range(hr):
    return isinstance(hr, (list, tuple))


def rows_text(hr):
    """화면의 헤더 행 — 정수는 그대로(`3`) · 범위는 `2~3`."""
    return f"{span(hr)[0]}~{span(hr)[1]}" if is_range(hr) and span(hr) else str(hr)


def fill_data_start(exp):
    """범위 꼴이고 `data_start_row` 선언이 없으면 범위 끝 + 1을 채운다(정수 꼴은 손대지 않는다) — 어댑터가 읽기 전에."""
    sp = span((exp or {}).get("header_row"))
    if sp and is_range(exp["header_row"]) and "data_start_row" not in exp:
        exp["data_start_row"] = sp[1] + 1
    return exp


def merged_names(sh, hr):
    """**헤더 이름 한 함수**(B215 ① — 범위 꼴) — `{열문자: 이름}`: 열마다 범위 안의 행을 **범위 안에서만** 병합 전개한 뒤
    위 → 아래로 읽고 빈 칸은 빼고 바로 위와 같은 글자는 하나로 ` › `로 잇는다."""
    a, b = span(hr)
    cells = dict(sh.get("cells") or {})
    for rng in sh.get("merged") or []:
        try:
            (c1, r1), (c2, r2) = (_idx(x) for x in str(rng).split(":", 1))
        except ValueError:
            continue
        v = cells.get(f"{_col(c1)}{r1}")
        for r in range(max(r1, a), min(r2, b) + 1):
            for c in range(c1, c2 + 1):
                if norm_label(cells.get(f"{_col(c)}{r}")) == "":
                    cells[f"{_col(c)}{r}"] = v
    out = {}
    for c in range(1, (sh.get("max_col") or 0) + 1):
        parts = []
        for r in range(a, b + 1):
            t = norm_label(cells.get(f"{_col(c)}{r}"))
            if t and (not parts or parts[-1] != t):
                parts.append(t)
        if parts:
            out[_col(c)] = " › ".join(parts)
    return out


def row_facts(sh, n=None):
    """**행 사실**(B239 ① — 쓰기 0 · 판정 0) — 행마다 `{행, 글자 칸, 빈 행(글자 · 병합 0), 병합, 제목 의심(사용 열 전부에 걸친 한 행 병합)}`."""
    cells, w = sh.get("cells") or {}, sh.get("max_col") or 0
    mg = [[v for x in str(rng).split(":", 1) for v in _idx(x)] for rng in sh.get("merged") or [] if ":" in str(rng)]
    return [{"행": r, "글자 칸": k, "빈 행": not k and not on, "병합": len(on), "제목 의심": any(m[1] == m[3] == r and m[0] <= 1 and m[2] >= w for m in on)}
            for r in range(1, min(n or 10 ** 6, sh.get("max_row") or 0) + 1)
            for k in [sum(1 for c in range(1, w + 1) if norm_label(cells.get(f"{_col(c)}{r}")))] for on in [[m for m in mg if m[1] <= r <= m[3]]]]


def header_candidate(raw, exp):
    """**헤더 범위 후보**(B239 ① · B240 ① — 사실에서 · LLM 0) — `({header_row, data_start_row}, 글)` · 고를 목록 `({ends, data, start, rows}, 글)` ·
    `(None, 까닭)`: 데이터 첫 행에서 위로 빈 행을 건너뛴 행 = 끝 · 위로 빈 행 · 제목 의심 전까지 = 시작 · 끝과 데이터 사이에 빈 행이 없으면 어디까지 헤더인지
    사실로 안 갈린다 — 시작부터 데이터 위까지 중 매핑한 열 전부에 이름이 서고 병합을 가르지 않는 행이 둘 이상이면 고를 목록(행 미리보기와)."""
    (sh, err), sp = sheet_of(raw, exp), span((exp or {}).get("header_row"))
    if err or not sp:
        return None, "후보 없음 — 시트 · 헤더 행을 모른다"
    f, d0 = {x["행"]: x for x in row_facts(sh)}, int(exp.get("data_start_row") or sp[1] + 1)
    d = next(r for r in range(d0, 10 ** 6) if not f.get(r, {}).get("빈 행"))
    e = next((r for r in range(d - 1, 0, -1) if not f.get(r, {}).get("빈 행", True)), 0)
    a = next((r + 1 for r in range(e - 1, 0, -1) if f[r]["빈 행"] or f[r]["제목 의심"]), 1)
    if e < 1 or f.get(e, {}).get("제목 의심"):
        return None, "후보 없음 — 데이터 위에 헤더로 볼 행이 없다"
    cut = {r for m in ([v for x in str(g).split(":", 1) for v in _idx(x)] for g in sh.get("merged") or [] if ":" in str(g)) for r in range(m[1], m[3])}
    ends = [r for r in range(a, d) if r not in cut and not header_row_suspect(raw, {**exp, "header_row": [a, r]})] if e == d - 1 else [e]
    if len(ends) > 1:                                                                  # 사람이 고른다 (B240 ② — 물음은 관문)
        cells, ds = sh.get("cells") or {}, sorted({d0, d})
        rows = {r: " · ".join([t for t in (norm_label(cells.get(f"{_col(c)}{r}")) for c in range(1, (sh.get("max_col") or 0) + 1)) if t][:3])[:30]
                for r in range(a, d)}
        return ({"ends": ends, "data": ds, "start": a, "rows": rows},
                f"코드가 가르지 못함 — 헤더 끝 후보 {' · '.join(map(str, ends))}(행 미리보기는 물음에) · 데이터 첫 행 후보 {' · '.join(map(str, ds))}")
    e = (ends or [e])[0]
    miss = header_row_suspect(raw, {**exp, "header_row": [a, e]})                     # 매핑한 열 전부에 이름이 서나 — 같은 판정
    if miss:
        return None, f"후보 없음 — {', '.join(miss['empty_columns'])}열은 {a}~{e}행에 이름이 없다"
    gap = [str(r) for r in range(e + 1, d) if f[r]["빈 행"]]
    return ({"header_row": [a, e], "data_start_row": d},
            f"코드가 본 후보: header_row [{a}, {e}] · data_start_row {d}" + (f" ({', '.join(gap)}행 빈 행)" if gap else ""))


def title_row_suspect(raw, exp):
    """**제목 행 의심**(경고 — FAIL 아님) — 범위 맨 윗행이 사용 열 전부에 걸친 병합 하나면 그 행 번호 · 아니면 None."""
    hr = (exp or {}).get("header_row")
    sh, err = sheet_of(raw, exp)
    if err or not is_range(hr) or not span(hr):
        return None
    cols = [_idx(f"{c}1")[0] for c in merged_names(sh, hr)]
    for rng in sh.get("merged") or []:
        try:
            (c1, r1), (c2, r2) = (_idx(x) for x in str(rng).split(":", 1))
        except ValueError:
            continue
        if cols and r1 == r2 == span(hr)[0] and c1 <= min(cols) and c2 >= max(cols):
            return r1
    return None


def header_labels(raw, header_row, expects=None):
    """그 행의 실물 헤더 문자열 배열 — 지문. 빈 셀은 건너뛴다.

    **`format`을 보지 않는다**(B62 ①-a). 구판은 `format != "xlsx"`면 `[]`를 돌려줬고,
    CSV 리더는 「xlsx로 위장하지 않는다」고 정직하게 `format: "csv"`를 내므로 **CSV
    table 어댑터는 preflight를 통과할 수 없었다** — 선언한 열이 전부 `missing`이 된다
    (실측: 19개 선언 · missing 19 · extra 0). 격자인가는 `sheets`가 답한다.
    """
    sh, err = sheet_of(raw, expects)
    if err:
        return []
    if is_range(header_row):
        return list(merged_names(sh, header_row).values())
    out = []
    for c in range(1, (sh.get("max_col") or 0) + 1):
        v = norm_label(sh.get("cells", {}).get(f"{_col(c)}{header_row}"))
        if v:
            out.append(v)
    return out


def label_columns(raw, exp):
    """헤더 라벨 → **열문자 리스트** (B64 ③ — 같은 라벨이 두 열에 있을 수 있다).

    구판은 `{라벨: 열문자}` dict라 둘째 열이 앞 열을 덮어 **조용히 사라졌다**(사내
    실측: 「Center」 두 열). 중복은 사람이 판정할 재료다 — 셋 다 살려 둔다.

    **한 자리다** — 지문 스캔·orphan 복원·`columns` 해석이 이 함수를 부른다.
    """
    hr = exp.get("header_row")
    sh, err = sheet_of(raw, exp)
    if err or not hr:
        return {}
    out = {}
    if is_range(hr):
        for c, lab in merged_names(sh, hr).items():
            out.setdefault(lab, []).append(c)
        return out
    for addr, v in (sh.get("cells") or {}).items():
        letters = "".join(ch for ch in str(addr) if ch.isalpha())
        digits = "".join(ch for ch in str(addr) if ch.isdigit())
        if digits and int(digits) == int(hr) and norm_label(v):
            out.setdefault(norm_label(v), []).append(letters)
    return {lab: sorted(cs, key=lambda c: (len(c), c)) for lab, cs in out.items()}


def col_heads(raw, exp):
    """**대응표의 컬럼 이름**(B259 ⑥) — `{이름: 열문자}` 왼쪽부터 · 여러 줄 헤더는 `merged_names`의 「위 › 아래」 그대로 · 같은 이름이
    둘 이상이면 왼쪽부터 「이름 (1)」 「이름 (2)」(`label_columns`의 꼴은 그대로)."""
    lab = label_columns(raw, exp)
    return {(h if len(lab[h]) == 1 else f"{h} ({lab[h].index(c) + 1})"): c
            for c, h in sorted(((c, h) for h, cs in lab.items() for c in cs), key=lambda t: (len(t[0]), t[0]))}


def resolve_columns(raw, exp):
    """`columns` 값 셋을 **열문자로 확정한다** — `(해석된 columns, 오류 목록)` (B64 ①).

    받는 꼴 셋: 열문자 `"D"` · 헤더 라벨 `"Center"` · 리스트 `["Center", "K"]`(합치기).
    **원리는 B62 그대로다** — LLM은 「어느 헤더인가」를 고르고, 「어느 글자인가」는
    시스템이 표본에서 센다. 열문자를 세는 일을 모델에게 시키면 한 칸 밀린 답이 계약
    위반으로 돌아오고, 그 왕복을 사람이 통역해야 한다(C27).

    **멱등이다** — 이미 열문자면 그대로 둔다. 관문 입구에서 해석한 뒤 하네스가 다시
    지나므로 그래야 한다.

    오류는 세 갈래고 **문면이 답을 담는다**(B61 계약):
      `not_found`  라벨이 헤더에 없다 — 헤더 목록을 함께 낸다
      `ambiguous`  라벨이 두 열 이상 — 후보 열문자를 함께 낸다
      `empty`      열문자의 헤더 셀이 비었다 — `header_row`가 의심스럽다
    """
    cols = exp.get("columns") or {}
    hr = exp.get("header_row")
    if not cols or not hr:
        return dict(cols), []
    sh, err = sheet_of(raw, exp)
    if err:
        return dict(cols), []             # 시트 해석 실패는 관문이 따로 말한다
    cells = sh.get("cells") or {}
    labels = label_columns(raw, exp)
    names = merged_names(sh, hr) if is_range(hr) else None        # 범위 꼴 — 합친 이름 (B215 ①)
    out, bad = {}, []

    def one(field, v, *, in_list):
        """한 값 → 열문자 **리스트**(리스트 안에서는 펼쳐지므로 리스트로 돌려준다)."""
        v = str(v)
        if COL_LETTERS.match(v):
            if not (names.get(v) if names is not None else norm_label(cells.get(f"{v}{hr}"))):
                bad.append({"field": field, "value": v, "reason": "empty",
                            "header_row": hr})
            return [v]
        hits = labels.get(norm_label(v)) or []
        if not hits and names is not None:                       # 하위 글자 — 끝 마디가 맞는 열(같은 합친 이름이 먼저)
            hits = sorted((c for c, n in names.items() if n.split(" › ")[-1] == norm_label(v)), key=lambda c: (len(c), c))
        if not hits:
            bad.append({"field": field, "value": v, "reason": "not_found",
                        "headers": sorted(labels)})
            return [v]
        if len(hits) > 1 and not in_list:
            # **스칼라 자리의 중복은 사람이 판정한다** — 어느 열인지 시스템이 고를
            # 근거가 없다. 합치기라면 리스트로 적으면 되고, 문면이 그 답을 담는다.
            bad.append({"field": field, "value": v, "reason": "ambiguous",
                        "candidates": hits})
            return [v]
        # **리스트 안의 라벨은 그 이름의 열 전부로 펼친다** — 합치기의 뜻이 그것이다
        # (「하나만 있으면 그 값, 둘 다면 첫째」). 순서는 열문자 순이고 뒤에 적힌
        # 열문자와 겹치면 한 번만 남는다.
        return list(hits)

    for field, v in cols.items():
        if isinstance(v, (list, tuple)):
            flat = []
            for x in v:
                for c in one(field, x, in_list=True):
                    if c not in flat:
                        flat.append(c)
            out[field] = flat
        else:
            out[field] = one(field, v, in_list=False)[0]
    return out, bad


def field_labels(raw, exp):
    """출력 필드 → 그 열의 **문서 머리 글** — `{필드: 글}` (B153 ① — 표 청크 벡터의 머리 · 메타라 층과 무관 · 결정적).

    열은 `resolve_columns`가 확정한 열문자 그대로 · 글은 헤더 행의 그 셀(`norm_label` — 지문과 같은 손) · 열이 여럿이면 다른
    글만 ` / `로 잇는다 · 읽지 못한 필드(라벨 미해소 · 빈 헤더 셀)는 빠진다."""
    hr = exp.get("header_row")
    sh, err = sheet_of(raw, exp)
    if err or not hr:
        return {}
    cells = sh.get("cells") or {}
    names = merged_names(sh, hr) if is_range(hr) else None
    out = {}
    for field, v in resolve_columns(raw, exp)[0].items():
        labs = [names.get(c, "") if names is not None else norm_label(cells.get(f"{c}{hr}")) for c in (v if isinstance(v, list) else [v])
                if COL_LETTERS.match(str(c))]
        labs = list(dict.fromkeys(x for x in labs if x))
        if labs:
            out[field] = " / ".join(labs)
    return out


def header_row_suspect(raw, exp):
    """`columns`가 가리키는 열의 **헤더 셀이 비어 있나** — 비면 detail, 아니면 `None`.

    시스템이 헤더 문자열을 채우기 **전에** 위치를 검증하는 자리다(B62 ①-c). 채우는
    일은 결정적이지만 **`header_row`가 틀렸으면 결정적으로 틀린 값을 채운다** — 빈
    행을 읽어 `header_labels`를 `[]`로 덮어쓰면 표류 감지가 조용히 죽는다.
    """
    hr, cols = exp.get("header_row"), (exp.get("columns") or {})
    if not hr or not cols:
        return None
    sh, err = sheet_of(raw, exp)
    if err:
        return None                       # 시트 해석 실패는 check()가 따로 말한다
    cells = sh.get("cells") or {}
    if is_range(hr):                                             # 범위 꼴 — 범위 안 모든 행이 빈 열 (B215 ①)
        names = merged_names(sh, hr)
        cells = {**cells, **{f"{c}{hr}": n for c, n in names.items()}}
    # **해석된 열문자만 본다**(B64 ①) — 값이 헤더 라벨이면 `"Center3"` 같은 주소를
    # 찾다가 「비었다」고 말한다(사내 실측: `empty_columns`에 라벨이 그대로 떴다).
    # 라벨의 처분은 `resolve_columns`가 세 갈래로 가른다.
    empty = sorted({x for v in cols.values()
                    for x in (v if isinstance(v, (list, tuple)) else [v])
                    if isinstance(x, str) and COL_LETTERS.match(x)
                    and not norm_label(cells.get(f"{x}{hr}"))})
    if not empty:
        return None
    got = [norm_label(cells.get(f"{_col(c)}{hr}"))
           for c in range(1, (sh.get("max_col") or 0) + 1)]
    return {"reason": f"header_row 의심 — {sh.get('name')}!{rows_text(hr)}행에서 읽힌 값: "
                      f"{[g for g in got if g][:5]}",
            "empty_columns": empty, "header_row": hr}


PROSE_SIGNALS = ("heading_pattern", "split_on", "indent", "bold", "text_column",
                 "level", "pattern", "number", "section", "content_column",
                 "struct_map")


# 구조 가변 prose의 **지문 키** — 힌트와 별개다 (문서 6 §6.4-9).
# 힌트(heading_pattern 등)는 **강제가 아니므로** 지문이 따로 없으면 adapter_mismatch
# 판정이 성립하지 않는다 — "선언돼 있나"만 보면 어떤 문서를 넣어도 통과한다.
PROSE_FINGERPRINTS = ("title_row", "max_col")


def _sheet(raw, exp=None):
    """지문 검사용 시트 — **해석기는 리더 하나다**(B62 ①-b). 못 고르면 빈 dict."""
    sh, err = sheet_of(raw, exp)
    return {} if err else sh


def _fp_title_row(exp, raw):
    """`title_row`: 그 행에 **내용이 있는가.** 값이 문자열이면 그 문자열과 대조한다."""
    want = exp["title_row"]
    cells = _sheet(raw, exp).get("cells") or {}
    row = want if isinstance(want, int) else 1
    got = [v for k, v in cells.items() if str(k)[1:].isdigit() and int(str(k)[1:]) == row]
    if isinstance(want, str):
        return (want in [str(v) for v in got]), {"want": want, "got": got[:3]}
    return bool(got), {"want_row": row, "got": got[:3]}


def _fp_max_col(exp, raw):
    """`max_col`: 실제 최대 열 수가 선언을 넘지 않는가 — 넘으면 양식 표류다."""
    want = exp["max_col"]
    cells = _sheet(raw, exp).get("cells") or {}
    cols = {"".join(ch for ch in str(k) if ch.isalpha()) for k in cells}
    n = max((len(c) * 26 - 26 + (ord(c[-1]) - 64) if c else 0) for c in cols) if cols else 0
    return n <= int(want), {"want_max": want, "actual_max": n}


FP_CHECKS = {"title_row": _fp_title_row, "max_col": _fp_max_col}


def _prose(exp, raw, detail):
    """prose preflight — **prose라고 생략하지 않는다** (문서 6 §6.4-9).

    두 갈래다:

    - **구조 가변 prose**: `expects`에 지문 키(`title_row`·`max_col` 등)를 두고
      **실물과 대조**한다. 지도 패스가 분할을 맡더라도 "이 문서가 그 계열이 맞나"는
      지문이 답해야 한다.
    - **분할 자명 prose**: 분할 신호 상수(`split_on`·`max_chars` 등)가 **그대로
      지문**이다. 선언이 있는지만 본다 — 슬라이드 문서에는 대조할 행·열이 없다.

    지문 키가 하나라도 선언돼 있으면 첫째 갈래로 판정한다. 지문이 어긋나면
    `adapter_mismatch`이고, detail에 **무엇이 어긋났는지**가 실린다.
    """
    fps = [k for k in PROSE_FINGERPRINTS if k in exp]
    detail["signals"] = sorted(exp)
    if fps:
        detail["fingerprints"] = {}
        ok = True
        for k in fps:
            good, info = FP_CHECKS[k](exp, raw)
            detail["fingerprints"][k] = {"ok": good, **info}
            ok = ok and good
        if not ok:
            detail["reason"] = "구조 가변 prose 지문 불일치"
        return ok, detail
    has = any(any(sg in str(k).lower() for sg in PROSE_SIGNALS) for k in exp)
    if not has:
        detail["reason"] = "분할 신호 상수가 expects에 없다 (지문이 없으면 판정 불가)"
    return has, detail


def check(adapter, raw):
    """(ok, detail) — detail은 사람이 판정할 차이 내역이다.

    돌려주는 것이 불리언 하나면 "무엇이 달라졌나"를 사람이 다시 찾아야 한다.
    """
    a = adapter.ADAPTER if hasattr(adapter, "ADAPTER") else adapter
    exp = a.get("expects") or {}
    detail = {"doc_type": a.get("doc_type"), "adapter_version": a.get("adapter_version")}

    if a.get("payload_kind") == "prose":
        return _prose(exp, raw, detail)

    hr = exp.get("header_row")
    declared = exp.get("header_labels")
    if not hr or declared is None:
        detail["reason"] = "expects에 header_row/header_labels가 없다 (D-29 필수)"
        return False, detail

    # **시트 해석 실패는 그 자체가 표류다**(B62 ①-b) — 어느 시트인지 정해지지
    # 않은 채로 헤더를 읽으면 그 선택이 어디에도 안 남는다.
    _sh, _err = sheet_of(raw, exp)
    if _err:
        detail.update(_err)
        detail["reason"] = _err["reason"]
        return False, detail
    suspect = header_row_suspect(raw, exp)
    if suspect:
        detail.update(suspect)
        return False, detail
    # **선언은 정규화해서 맞춘다** — 실물 쪽만 정규화하면 같은 셀이 다르게 읽힌다.
    declared = [norm_label(h) for h in declared]
    actual = header_labels(raw, hr, exp)
    detail.update({"declared": declared, "actual": actual, "sheet": _sh.get("name"), "header_row": hr,
                   "missing": [h for h in declared if h not in actual],
                   "extra": [h for h in actual if h not in declared]})
    return not detail["missing"] and not detail["extra"], detail
