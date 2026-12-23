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

from collections import Counter
import re
import unicodedata

from .namefold import key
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
    own, C = sh.get("cells") or {}, sh.get("max_col") or 0
    cells = {k: own.get(k) for r in range(a, b + 1) for c in range(1, C + 1) for k in [f"{_col(c)}{r}"]}
    for rng in sh.get("merged") or []:
        try:
            (c1, r1), (c2, r2) = (_idx(x) for x in str(rng).split(":", 1))
        except ValueError:
            continue
        v = own.get(f"{_col(c1)}{r1}")
        for r in range(max(r1, a), min(r2, b) + 1):
            for c in range(c1, c2 + 1):
                if norm_label(cells.get(f"{_col(c)}{r}")) == "":
                    cells[f"{_col(c)}{r}"] = v
    out = {}
    for c in range(1, C + 1):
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


def row_names(sh, hr):
    """**헤더 행의 이름**(B270) — `{열문자: 이름}`(왼쪽부터 · 빈 칸은 없다): 한 행이면 그 행에 적힌 글자 · 범위면 합친 이름(`merged_names`)."""
    if is_range(hr):
        return merged_names(sh, hr)
    cells = sh.get("cells") or {}
    return {c: v for i in range(1, (sh.get("max_col") or 0) + 1) for c in [_col(i)] for v in [norm_label(cells.get(f"{c}{hr}"))] if v}


def header_labels(raw, header_row, expects=None):
    """그 행의 실물 헤더 문자열 배열 — 빈 셀은 건너뛴다 · **`format`을 보지 않는다**(B62 ①-a — 격자인가는 `sheets`가 답한다 · CSV도 같다)."""
    sh, err = sheet_of(raw, expects)
    return [] if err else list(row_names(sh, header_row).values())


def label_columns(raw, exp):
    """헤더 라벨 → **열문자 리스트** (B64 ③ — 같은 라벨이 두 열에 있을 수 있다 · 둘째 열이 앞 열을 덮지 않는다)."""
    sh, err = sheet_of(raw, exp)
    out = {}
    for c, lab in ({} if err or not exp.get("header_row") else row_names(sh, exp["header_row"])).items():
        out.setdefault(lab, []).append(c)
    return out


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
    labels, names = label_columns(raw, exp), row_names(sh, hr)
    out, bad = {}, []

    def one(field, v, *, in_list):
        """한 값 → 열문자 **리스트**(리스트 안에서는 펼쳐지므로 리스트로 돌려준다)."""
        v = str(v)
        if COL_LETTERS.match(v):
            if not names.get(v):
                bad.append({"field": field, "value": v, "reason": "empty",
                            "header_row": hr})
            return [v]
        hits = labels.get(norm_label(v)) or []
        if not hits and is_range(hr):                       # 하위 글자 — 끝 마디가 맞는 열(같은 합친 이름이 먼저)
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
    names, out = row_names(sh, hr), {}
    for field, v in resolve_columns(raw, exp)[0].items():
        labs = [names.get(c, "") for c in (v if isinstance(v, list) else [v]) if COL_LETTERS.match(str(c))]
        labs = list(dict.fromkeys(x for x in labs if x))
        if labs:
            out[field] = " / ".join(labs)
    return out


# ================================================================ 맞추기 — (양식, 시트) → 그 문서에서의 자리 (B270)
def _registered(adapter):
    """양식의 **등록 때 자리** — 헤더 행 · 데이터까지의 간격 · 이름 목록 · 열문자 → 이름 차례(`at`) · 필요한(필드로 읽는) 열.

    대응표에는 이름 목록과 열 목록이 따로 있다 — 수가 같으면 차례대로 잇고, 이름 없는 열이 섞였으면 등록 때의 인용(없으면 필드 이름)으로
    잇는다 · 한 가지로 정해지지 않는 열은 `at`에 없다(이름 없는 열로 다룬다). 옛 어댑터의 필요한 열을 모르면 `need`는 None."""
    m, a = getattr(adapter, "map", None), adapter.ADAPTER if hasattr(adapter, "ADAPTER") else adapter
    exp = a.get("expects") or {}
    labels = [norm_label(x) for x in exp.get("header_labels") or []]
    hint, wide = {}, 0
    for f, cs in ((exp.get("columns") or {}) if not m else {}).items():      # 옛 어댑터 — 필드 → 열문자(라벨이면 그 이름의 자리)
        for c in cs if isinstance(cs, (list, tuple)) else [cs]:
            c = str(c) if COL_LETTERS.match(str(c)) else next((_col(i + 1) for i, x in enumerate(labels) if key(x) == key(c)), None)
            hint.setdefault(c, []).append(f)
    if m:
        quote = {x.get("what"): x.get("quote") for x in m.get("evidence") or []}
        hint, wide = {c: [quote.get(f"col {c}") or f for f in fs] for c, fs in m["columns"].items() if fs}, len(m["columns"])
    need = sorted((c for c in hint if c), key=lambda c: (len(c), c))
    tell = {**{c: [v] for x in (m or {}).get("skip_shape") or [] for c, v in x.items() if c not in hint}, **{c: hint[c] for c in need}}   # 되풀이된 헤더도 이름을 말한다
    line = sorted(tell, key=lambda c: (len(c), c))
    num = {c: _idx(f"{c}1")[0] - 1 for c in line}
    spare = max([wide, len(labels), *(n + 1 for n in num.values())]) - len(labels)
    fits = {c: [i for i in range(max(0, num[c] - spare), min(num[c] + 1, len(labels)))
                if not spare or any(key(h) in (key(labels[i]), key(labels[i].split(" › ")[-1])) for h in tell[c])] for c in line}
    at, lo, hi = {}, {}, {}
    for cs, out, edge, pick in ((line, lo, -1, min), (line[::-1], hi, len(labels), max)):     # 왼쪽부터 · 오른쪽부터 이어 같은 답이면 정해진 것
        for c in cs:
            ok = [i for i in fits[c] if (i > edge if pick is min else i < edge)]
            if ok:
                out[c] = edge = pick(ok)
    at = {c: i for c, i in lo.items() if hi.get(c) == i}
    pins = [(-1, -1), *((num[c], i) for c, i in at.items()), (len(labels) + spare, len(labels))]
    at.update({_col(c1 + k + 1): i1 + k for (c1, i1), (c2, i2) in zip(pins, pins[1:]) if c2 - c1 == i2 - i1 for k in range(1, i2 - i1)})   # 빈 이름이 끼지 않은 구간은 차례대로
    hr = exp.get("header_row")
    end = (span(hr) or (0, 0))[1]
    return {"hr": hr, "gap": (exp.get("data_start_row") or end + 1) - end, "labels": labels, "keys": [key(x) for x in labels], "at": at, "old": not m,
            "need": need if m or exp.get("columns") else None, "hint": hint, "cols": list(m["columns"]) if m else need}


def _fit(reg, names, hr):
    """등록 때 자리 ↔ 헤더 한 행의 이름 — 열을 이름으로 잇는다(같은 이름이 여럿이면 왼쪽부터 · 수가 다르면 맞지 않는다)."""
    ks, n, have = reg["keys"], Counter(reg["keys"]), {}
    for c, x in names.items():
        have.setdefault(key(x), []).append(c)
    to, lost, order = {}, [], [key(x) for x in names.values()] == ks
    absent = {ks[reg["at"][c]] for c in reg["need"] or () if c in reg["at"]} - set(have)
    for c, i in reg["at"].items():
        cs, nth, needed = have.get(ks[i], []), ks[:i].count(ks[i]), c in (reg["need"] or ())
        if needed and len(cs) != n[ks[i]]:
            lost.append(reg["labels"][i] + (f"(같은 이름 {len(cs)}열 — 등록 때 {n[ks[i]]}열)" if cs else ""))
        elif nth < len(cs) and c in reg["cols"]:
            to[c] = cs[nth]
    put = {c: x for c, x in to.items() if c in (reg["need"] or ())}
    stay = all(c == x for c, x in put.items())
    for c in (c for c in reg["cols"] if c not in reg["at"]):            # 등록 때 이름이 없던 열 — 이름 있는 필요한 열이 다 제자리일 때만 그 열문자
        if (stay and order) or (stay and put and c not in names):
            to[c] = c
        elif c in reg["need"]:
            lost.append(f"{c}열(등록 때 이름 없음)")
        elif c not in names and c not in to.values():
            to[c] = c
    rest = [c for c, x in names.items() if key(x) in n and c not in to.values()]       # 등록 때 있던 이름의 안 읽는 열 — 꼬리 · 빈 행을 볼 때 센다
    left = Counter(n)
    left.subtract(key(x) for x in names.values())
    seen, new = Counter(), []
    for x in names.values():
        seen[key(x)] += 1
        new += [x] if seen[key(x)] > n[key(x)] else []
    gone = [x for k, x in dict(zip(ks, reg["labels"])).items() if left[k] > 0]
    exact = not new and not gone
    if reg["need"] is None:                                               # 필요한 열을 모르는 옛 어댑터 — 이름 차례가 그대로일 때만
        lost, stay = gone, order
    moved = reg["old"] and not lost and not (stay and hr == reg["hr"])
    if moved and order and hr == reg["hr"]:                               # 이름 없는 열이 섞인 옛 양식 — 필드 이름이 이 자리를 가리키면 등록 때 자리다
        hits = lambda at: sum(key(f) == key(at(c)) for c in reg["need"] for f in reg["hint"][c])       # noqa: E731
        moved = hits(names.get) <= hits(lambda c: reg["labels"][reg["at"][c]] if c in reg["at"] else "")
    return {"ok": not lost and not moved, "header_row": hr, "data_start_row": span(hr)[1] + reg["gap"], "columns": to, "rest": rest, "lost": list(dict.fromkeys(lost)),
            "new": new, "gone": gone, "exact": exact, "same": hr == reg["hr"] and list(names.values()) == reg["labels"] and all(c == x for c, x in to.items()), "moved": moved,
            "shift": [f"{reg['labels'][reg['at'][c]]} {c} → {x}" for c, x in put.items() if c != x], "overlap": sum(min(v, len(have.get(k, []))) for k, v in n.items()),
            "absent": len(absent), "was": reg["hr"]}


_FIRST = {}                                       # 시트(칸 사전) → 첫 글자마다 서로 다른 글자 — 양식이 여럿이어도 시트는 한 번 훑는다


def _hits(sh, want):
    """시트 전체에서 그 이름들이 적힌 행 — `{행: {이름 열쇠}}`(첫 글자가 같은 것만 접는다 · 호환 문자로 적힌 글자는 늘 접는다)."""
    cells = sh.get("cells") or {}
    if _FIRST.get(id(cells), (None,))[0] is not cells:
        by = {}
        for v in set(cells.values()):
            t = v if isinstance(v, str) else str(v)
            by.setdefault(t.lstrip()[:1].lower() if t.isascii() or unicodedata.is_normalized("NFKC", t) else "", []).append(v)
        if len(_FIRST) > 7:
            _FIRST.clear()
        _FIRST[id(cells)] = (cells, by)
    by = _FIRST[id(cells)][1]
    hit = {v: k for c in {"", *(k[:1] for k in want)} for v in by.get(c, ()) if v is not None for k in [key(norm_label(v))] if k in want}
    rows = {}
    for a, v in cells.items():
        if v in hit:
            rows.setdefault(int(a.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")), set()).add(hit[v])
    return rows


def match(adapter, sh):
    """**맞추기 함수 하나**(B270 — 결정적 · LLM 0) — (양식, 시트) → 그 문서에서의 자리: `ok` · 헤더 행 · 데이터 시작 · `columns {등록 때 열문자: 이
    문서의 열문자}` · `lost` 없는 필요한 열 · `new` 등록 때 없던 열 · `gone` 없어진 열 · `exact` 이름이 전부 같다 · `same` 자리까지 같다 ·
    `moved` 옛 어댑터인데 자리가 다르다. 헤더 행은 필요한 열의 이름이 다 있는 행 가운데 등록 때 헤더와 가장 많이 겹치는 것 → 새 열이
    적은 것 → 맨 위(B271) · 없으면 가장 가까운 행."""
    reg = _registered(adapter)
    a, b = span(reg["hr"])
    on = lambda r: _fit(reg, row_names(sh, [r, r + b - a] if b > a else r), [r, r + b - a] if b > a else r)        # noqa: E731

    def snug(f):
        """여러 줄 헤더 — 한 줄 어긋난 창도 필요한 이름을 다 가질 수 있다: 이웃한 창(세로 병합 가운데서 시작하지 않는 것) 가운데 이름이 가장
        많이 겹치는 것 · 같으면 아래 것(위의 빈 줄까지 헤더로 보지 않는다)."""
        if b == a:
            return f
        cut = {r for g in sh.get("merged") or [] if ":" in str(g) for (_c, r1), (_d, r2) in [[_idx(x) for x in str(g).split(":", 1)]] for r in range(r1 + 1, r2 + 1)}
        near = [on(r) for r in range(max(1, span(f["header_row"])[0] - b + a), span(f["header_row"])[1] + 1) if r not in cut]
        return max([f, *(x for x in near if x["ok"] or x["moved"])], key=lambda x: (x["overlap"], -len(x["new"]), x["header_row"][0]))
    got = on(a)
    names = [reg["labels"][reg["at"][c]] for c in reg["need"] if c in reg["at"]] if reg["need"] is not None else reg["labels"]
    if not names:
        return got
    want = {key(x) for n in names for x in (n.split(" › ") if b > a else [n])}
    rows, best, good = _hits(sh, want), [], [snug(got)] if got["ok"] else []
    for r in sorted({x - d for x in rows for d in range(b - a + 1) if x > d}):
        n = len(set().union(*(rows.get(r + d, ()) for d in range(b - a + 1))))
        best += [(-n, r)] if n < len(want) else []
        if n == len(want):
            f = on(r)
            good += [snug(f) if f["ok"] or f["moved"] else f] if f["ok"] or f["moved"] or not f["absent"] else []
    if good:                                                              # 가장 많이 겹치는 행을 읽을 수 없으면(이름 수 · 이름 없는 열) 멈춘다 — 덜 겹치는 행으로 내려가지 않는다
        return max(good, key=lambda f: (f["overlap"], f["ok"], -len(f["new"]), -span(f["header_row"])[0]))
    if best:                                                              # 다 있는 행이 없다 — 까닭은 가장 가까운 행으로 말한다
        f = on(min(best)[1])
        got = f if len(f["lost"]) < len(got["lost"]) else got
    return got


def places(adapter, raw):
    """양식 하나가 읽을 **시트** — `(맞는 시트 [(시트, 자리)], 본 시트 전부)`: 묶인 이름의 시트가 맞으면 그것 · 아니면 맞는 보이는 시트 전부(둘 이상이면
    사람이 정한다). 사람이 정한 읽음 시트가 있으면 `raw`에 그 시트만 들어온다."""
    shs, name = raw.get("sheets") or [], ((adapter.ADAPTER if hasattr(adapter, "ADAPTER") else adapter).get("expects") or {}).get("sheet")
    seen = [(sh, match(adapter, sh)) for sh in shs]
    hit = [x for x in seen if x[1]["ok"]]
    if len(shs) > 1:
        hit = [x for x in hit if x[0].get("name") == name] or [x for x in hit if "state" not in x[0]]      # 리더는 숨긴 시트에만 상태를 싣는다
    return hit, seen


def nearest(seen):
    """맞는 시트가 없을 때 — 가장 가까운 시트 `(시트, 자리)`(옛 자리 어긋남 → 없는 필요한 열이 적은 것 → 많이 겹치는 것)."""
    return min(seen, key=lambda x: (not x[1]["moved"], len(x[1]["lost"]), -x[1]["overlap"]), default=(None, None))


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

    hit, seen = places(adapter, raw)
    names = [sh.get("name") for sh, _f in (hit if len(hit) > 1 else seen)]
    if len(hit) != 1 and len(seen) != 1:                          # 어느 시트인지 정해지지 않은 채로 읽지 않는다 (B62 ①-b)
        detail["sheets"] = names
        if not seen or hit:
            detail["reason"] = f"시트를 정해야 한다 — 맞는 시트: {names}" if hit else "읽음 시트가 없다 — 격자 포맷이 아니거나 읽음(read)으로 고른 시트가 없다"
            return False, detail
    sh, f = hit[0] if hit else nearest(seen)
    detail.update({"declared": [norm_label(h) for h in declared], "sheet": sh.get("name"), "header_row": f["header_row"], "missing": f["gone"] if f["lost"] else [],
                   "extra": f["new"], "lost": f["lost"], "fit": f})
    if not f["ok"]:
        detail["reason"] = ("옛 어댑터는 자리가 같아야 읽는다" if f["moved"] else f"없는 필요한 열: {', '.join(f['lost'])}")
    return f["ok"], detail
