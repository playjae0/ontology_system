# -*- coding: utf-8 -*-
"""칸 1.3 — **문답 로그와 배치**: 라운드 전문·결정 이력을 `review/<dt>/`에 남긴다."""

from __future__ import annotations

from cli.prompt import (  # noqa: F401
    KIT_NOTE, VOCAB_SECTIONS, _dir, _strip_kit_notes, _dump_prompt, _strip_module_doc,
    _reference_adapter, generate_template, _render_template, _vocab_excerpt, _sent_size)
from core import paths
from cli import _screen
from pathlib import Path
import json
from cli.register import REVIEW, write_file
from core.state import store


INTERVIEW_LOG = "interview_log.json"     # `review/<doc_type>/` 안 — 라운드 전문의 자리


def _batch_at():
    """묶음의 시각 — **짝을 맞추는 키라 초 해상도로는 모자란다** (B62 ②).

    `store._now()`는 초까지다(적재 시각의 규격이다). 그 값을 묶음 키로 쓰면 **같은
    초에 만들어진 두 묶음이 한 키가 되고**, 로그가 같은 키의 앞 묶음을 치환해
    **사람의 답이 조용히 사라진다**(실측: 한 번의 검사에서 세 묶음이 한 묶음으로
    접혔다). 시각을 위조하는 것이 아니라 **같은 실제 시각을 더 잘게 읽는다.**
    """
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def log_path(doc_type):
    return _dir(doc_type) / INTERVIEW_LOG


def read_log(doc_type):
    """`{at: [라운드…]}` — 없거나 깨졌으면 빈 dict.

    **묶음과 짝은 `at`으로 맞춘다**(B62 ②). 순서로 맞추면 묶음 하나가 지워지는 날
    전 묶음의 전문이 한 칸씩 밀려 다른 표본의 대화가 된다.
    """
    try:
        obj = json.loads(log_path(doc_type).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {b.get("at"): (b.get("rounds") or [])
            for b in (obj.get("batches") or []) if b.get("at")}


def write_rounds(doc_type, at, samples, rounds):
    """한 묶음의 라운드 전문을 로그에 쓴다 — **패키지에는 쓰지 않는다**(B62 ②).

    전문이 패키지에 살면 생성 user 메시지(패키지 원문 통째)에 그대로 실려 모델에
    간다 — 사내 실측 3천 줄이었다. B60 ②가 system 프롬프트의 힌트 자리만 요약으로
    바꿨고 **user 쪽은 그대로였다.** 보내는 쪽에서 걷어내지 않고 **패키지를
    깨끗하게** 한다: 걷어내는 방식은 잊을 자리를 하나 더 만든다.
    """
    d = _dir(doc_type)
    try:
        obj = json.loads(log_path(doc_type).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        obj = {}
    batches = [b for b in (obj.get("batches") or []) if b.get("at") != at]
    batches.append({"at": at, "samples": sorted(samples or []), "rounds": rounds})
    write_file(log_path(doc_type), json.dumps({
        "_읽는 법": "문답 라운드 전문 — **이력이다.** 판단은 입력 패키지의 "
                    "human.hint.interview[].decisions에 있고 생성은 그것만 읽는다",
        "batches": batches}, ensure_ascii=False, indent=2, default=store.plain) + "\n")


def migrate_rounds(doc_type, pkg):
    """옛 패키지의 인라인 `rounds`를 **로그로 한 번 옮긴다** (B62 ②).

    `--resume`이 이 경로로 들어온다. 옮긴 뒤 패키지 묶음은
    `{samples, at, stale?, decisions[]}`만 남는다 — 돌려주는 것은 화면 한 줄이거나
    `None`이다. 옮기는 것이지 버리는 것이 아니다: 전문은 재현 근거다.
    """
    hint = ((pkg or {}).get("human") or {}).get("hint")
    batches = _hint_batches(hint)
    moved = [b for b in batches if b.get("rounds")]
    if not moved:
        return None
    n = 0
    for b in moved:
        at = b.get("at") or _batch_at()
        b["at"] = at
        write_rounds(doc_type, at, b.get("samples") or [], b["rounds"])
        n += len(b["rounds"])
        del b["rounds"]
    pkg.setdefault("human", {})["hint"] = _merge_hint(hint, batches)
    return (f"   문답 라운드 {n}건을 로그로 옮겼다 → "
            f"{paths.show(log_path(doc_type))}  "
            f"(패키지에는 확정 사항만 남는다 — 생성이 읽는 것이 그것이다)")


def warn_no_decisions(doc_type, pkg):
    """묶음은 있는데 **확정 사항이 하나도 없다** — B60 이전 패키지다 (B62 ②ⓓ).

    죽이지 않는다. 진행은 되지만 **생성이 읽을 판단이 없다**는 사실을 말하고, 그것을
    세울 명령 둘을 함께 준다. 힌트만 준 패키지는 해당 없다(`hint_only_decisions`가
    이미 한 항목을 세웠다).
    """
    batches = _hint_batches(((pkg or {}).get("human") or {}).get("hint"))
    if not batches or any(b.get("decisions") for b in batches):
        return None
    return (f"   ⚠ 이 패키지에 **확정 사항이 없다** — 문답 묶음 {len(batches)}개는 "
            f"있는데 결정이 비어 있다(B60 이전 산출). 생성이 읽을 판단이 없다.\n"
            f"     python -m cli.register review {doc_type} "
            f"--instruct \"<결정 한 문장>\"\n"
            f"     python -m cli.register generate {doc_type} <층> <표본...> --interview")


def _keep_prior(prior, counts=None):
    """**멈추고 묻는다**(B55 ②-4) — 사람의 답은 다시 만들 수 없는 재료다.

    기본은 이어가기다: 비대화형에서 조용히 버리면 그것이 바로 이 회차가 고치는
    병이다(구판은 경고 한 줄 없이 덮어썼다). 버리려면 사람이 답하거나
    `--drop-interview`를 적어야 한다.
    """
    counts = counts or {}
    def _n(b):
        return len(counts.get(b.get("at")) or b.get("rounds") or [])
    n = sum(_n(b) for b in prior)
    print(f"\n   이 등록에 **이전 문답 {n}라운드**가 남아 있다 "
          f"(묶음 {len(prior)}개).")
    for b in prior[-3:]:
        print(f"     · {b.get('at', '?')[:19]} · 표본 "
              f"{[Path(x).name for x in (b.get('samples') or [])]} · "
              f"{_n(b)}라운드")
    go = _screen.answer(f"   이전 문답 {n}라운드(묶음 {len(prior)})가 있다 — 이번 생성에 넣을까? "
                        f"[Y 넣고 진행 / n 빼고 진행 — 지우지 않음 · 열 기억(열 표)은 그대로] ", "Yes", eof=None,
                        need=_screen.need("register.interview_prior", "이전 문답"))
    if go is None:
        print("   (비대화형 — **이어간다.** 버리려면 --drop-interview)")
        return True
    return go


#: 버리기(n · `--drop-interview`)의 문면(B206 ⑥)
DROP_LINE = "n이면 이번 입력에서 뺀다(보관 — 새 판 확정 때 정리) · 지금 등록은 확정 전까지 그대로"


def drop_batches(prior):
    """**버린 문답은 보관**(B206 ⑥) — 이번 입력에서 빼되 지우지 않는다(`stale`과 같은 꼴의 표지 `dropped`) · 새 판 확정 때 정리."""
    return [dict(b, stale=True, dropped=True) for b in prior]


def purge_dropped(doc_type):
    """**새 판 확정 때 정리**(B206 ⑥ — `confirm`) — 패키지의 `dropped` 묶음과 그 로그 전문을 지운다 · `(묶음 수, 라운드 수)`."""
    path = REVIEW / doc_type / "input_package.json"
    if not path.exists():
        return 0, 0
    obj = json.loads(path.read_text(encoding="utf-8"))
    hint = (obj.get("human") or {}).get("hint")
    gone = {b.get("at") for b in _hint_batches(hint) if b.get("dropped")}
    if not gone:
        return 0, 0
    try:
        log = json.loads(log_path(doc_type).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        log = {"batches": []}
    n = sum(len(b.get("rounds") or []) for b in log.get("batches") or [] if b.get("at") in gone)
    log["batches"] = [b for b in log.get("batches") or [] if b.get("at") not in gone]
    write_file(log_path(doc_type), json.dumps(log, ensure_ascii=False, indent=2, default=store.plain) + "\n")
    obj["human"]["hint"] = _merge_hint(hint, [b for b in _hint_batches(hint) if not b.get("dropped")])
    write_file(path, json.dumps(obj, ensure_ascii=False, indent=2, default=store.plain) + "\n")
    return len(gone), n


def _new_batch(samples):
    # `decisions`가 **확정 요약의 자리**다(B60 ②) — 라운드 전문(`rounds`)은 이력으로
    # 남고, 생성 프롬프트에는 이것만 실린다. 자리는 항상 있다(빈 리스트라도).
    # **라운드 전문은 여기 없다**(B62 ②) — 로그(`interview_log.json`)로 간다.
    # 묶음이 패키지에 사는 이유는 `decisions`가 생성의 입력이기 때문이고,
    # 전문은 입력이 아니라 이력이다.
    return {"samples": sorted(samples), "at": _batch_at(), "decisions": []}


def hint_only_decisions(text):
    """문답 없이 `--hint`만 준 경우의 확정 사항 — **힌트 문장 그대로 한 항목**(B60 ②).

    자리는 항상 있어야 한다: 생성 프롬프트의 `[확정 사항]`이 「문답을 했나」에 따라
    있다 없다 하면, 모델이 없는 절을 찾거나 힌트를 결정보다 약하게 읽는다.
    """
    t = (text or "").strip()
    return [{"topic": "힌트", "decision": t, "reason": "사람 힌트(자유 텍스트)",
             "round": None}] if t else []


def _live(doc_type):
    """`(패키지 경로, 패키지, 묶음 전부, 지금 표본 묶음)` — 패키지가 없으면 None."""
    path = REVIEW / doc_type / "input_package.json"
    if not path.exists():
        return None
    obj = json.loads(path.read_text(encoding="utf-8"))
    batches = _hint_batches((obj.get("human") or {}).get("hint"))
    return path, obj, batches, [b for b in batches if not b.get("stale")]


def live(doc_type):
    """생성 입력 `[확정 사항]`에 실리는 차례 그대로의 결정 목록 — `decision.<번호>`의 번호가 이 차례다(1부터 · B242 ①)."""
    got = _live(doc_type)
    return [d for b in (got[3] if got else []) for d in b.get("decisions") or []]


def _save_live(path, obj, batches):
    obj.setdefault("human", {})["hint"] = _merge_hint((obj.get("human") or {}).get("hint"), batches)
    write_file(path, json.dumps(obj, ensure_ascii=False, indent=2, default=store.plain) + "\n")


def apply_instruction_to_decisions(doc_type, instruction, rev):
    """`--instruct`를 확정 사항에 **새 항목**으로 둔다(B60 ② · B242 ① — 지시를 버리지 않는다 · LLM 0) — 이번 재생성은 지시 원문을 그대로
    받고, 어느 결정을 갈았는지는 관문 입구가 `told`의 `decision.<번호>`로 대조해 쓴다(`set_decision` — 글 대조 0)."""
    got = _live(doc_type) if (instruction or "").strip() else None
    if not got:
        return None
    path, obj, batches, live_ = got
    if not live_:
        live_ = [_new_batch((obj.get("human") or {}).get("samples") or [])]
        batches = batches + live_
    live_[-1].setdefault("decisions", []).append({"topic": f"지시 (rev {rev})", "decision": instruction.strip(),
                                                  "reason": f"사람 지시 (rev {rev})", "round": None})
    _save_live(path, obj, batches)
    return 0


def set_decision(doc_type, n, text, quote, rev):
    """`told` `decision.<번호>`의 적용(B242 ①) — 그 차례의 결정 글을 사람 지시로 갈고 그 근거 조각을 담은 지시 새 항목은 걷는다 · 번호가 없으면 False."""
    got = _live(doc_type)
    flat = live(doc_type)
    if not got or not str(n).isdigit() or not 0 < int(n) <= len(flat):
        return False
    path, obj, batches, live_ = got
    d = [x for b in live_ for x in b.get("decisions") or []][int(n) - 1]
    if d.get("decision") != text:
        d.update(decision=text, reason=f"사람 지시 (rev {rev}) — 이전: {d.get('reason', '')}")
    for b in live_:
        b["decisions"] = [x for x in b.get("decisions") or [] if x is d or not (str(x.get("topic")).startswith("지시 (rev") and quote in str(x.get("decision")))]
    _save_live(path, obj, batches)
    return True


_BATCH_KEYS = ("decisions", "rounds", "samples")


def _hint_batches(hint):
    """`hint`가 어떤 꼴이든 문답 묶음 리스트를 돌려준다.

    옛 꼴 셋을 다 받는다 — ①문자열 힌트 ②`{text, interview: [라운드…]}`(B55 이전)
    ③`{text, interview: [묶음…]}`(지금). ②는 묶음 하나로 감싼다: **옛 패키지를
    읽지 못해 이전 문답을 잃는 것이 바로 이 회차가 고치는 병이다.**
    """
    if not isinstance(hint, dict):
        return []
    iv = hint.get("interview") or []
    # **묶음인가는 묶음 키로 가른다** — `rounds`만 보면 B62 ② 이후 묶음
    # (`{samples, at, decisions}`)을 통째로 못 읽어 확정 사항이 사라진다.
    if iv and isinstance(iv[0], dict) and not any(k in iv[0] for k in _BATCH_KEYS):
        return [{"samples": [], "at": None, "rounds": iv}]      # 옛 꼴 → 묶음 1개
    return [b for b in iv if isinstance(b, dict) and any(k in b for k in _BATCH_KEYS)]


def prior_interview(pkg_path):
    """기존 패키지의 문답 묶음. 파일이 없거나 깨졌으면 빈 리스트다."""
    try:
        old = json.loads(Path(pkg_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return _hint_batches(((old.get("human") or {}).get("hint")))


def _age_rounds(batches, samples):
    """표본이 바뀐 묶음에 `stale`을 단다. **지우지 않는다.**

    지우면 재현 조건이 사라지고(그 답으로 만들어진 산출이 왜 그렇게 됐는지 못
    되짚는다), 구분 없이 누적하면 **다른 문서에 대한 이해가 현재 판정에 섞인다.**
    그래서 남기되 표시한다 — 문답 세션은 이것을 「이전 표본에 대한 이해」로 따로 싣는다.
    """
    now = sorted(samples)
    out = []
    for b in batches:
        b = dict(b)
        if sorted(b.get("samples") or []) != now:
            b["stale"] = True
        else:
            b.pop("stale", None)
        out.append(b)
    return out


def _merge_hint(hint, batches):
    """묶음 리스트를 `hint` 그릇에 되돌린다 — **다른 키는 건드리지 않는다.**"""
    base = dict(hint) if isinstance(hint, dict) else {"text": hint or ""}
    base["interview"] = batches
    return base


def memory(doc_type, samples, header_row=None):
    """**열 기억**(B215 ②) — 그 doc_type의 **승인된** 작업 자리(등록부의 변형 — 기본 · 변형)의 열 판정 대장 행 + 확정 문답
    (stale · 버린 문답 제외) · 같은 헤더가 둘에서 다르면 충돌 · 표본 헤더는 기본 어댑터의 `header_row`로 읽는다(헤더 이름 한 함수).
    등록되지 않은 doc_type(첫 등록)이면 None — 다른 doc_type의 기억은 쓰지 않는다."""
    from core.state import registry, store
    from cli.register import ledger, variant as V
    from cli import scan as scan_mod
    from parser import preflight, reader
    dt = V.split(doc_type)[0]
    if not (store.read(store.DOC_TYPES, {}) or {}).get(dt):
        return None
    cols, conf = {}, {}
    for name, _v in registry.variants_of(dt):
        w = dt if name == registry.BASE_VARIANT else V.work(dt, name)
        for r in ledger.read_ledger(w):
            if not r.get("label"):
                continue
            m = cols.setdefault(r["label"], {"role": r.get("role"), "field": r.get("field"), "by": r.get("by"), "from": w})
            if (m["role"], m["field"]) != (r.get("role"), r.get("field")) and w not in conf.setdefault(r["label"], [m["from"]]):
                conf[r["label"]].append(w)
    near = V.nearest(dt, samples[0]) if samples else None            # 표본 헤더는 가장 가까운 변형의 header_row로(헤더 이름 한 함수)
    exp = (scan_mod._load(near[1]).ADAPTER.get("expects") or {}) if near else {}
    exp = {**exp, "header_row": header_row} if header_row else exp            # 문답에서 정한 헤더 행 (B221 ④)
    raw = reader.read(str(samples[0])) if samples else None
    heads = preflight.header_labels(raw, exp.get("header_row"), exp) if samples else []
    fields = {}                                                                   # 살린 필드 → 옛 헤더들(읽지 않음 열은 빠진다 · B221 ①②)
    for h, m in cols.items():
        if m.get("field"):
            fields.setdefault(m["field"], []).append(h)
    sc = registry.schema_path(dt)
    sf = sorted(json.loads(sc.read_text(encoding="utf-8")).get("fields") or {}) if sc and sc.exists() else []
    return {"cols": cols, "conflicts": {h: ws for h, ws in conf.items() if len(ws) > 1}, "decisions": V._decisions(dt),
            "headers": heads, "fields": fields, "schema_fields": sf, "doc_type": dt, **_observe(dt, near, exp, raw, cols),
            "_again": lambda hr: memory(doc_type, samples, hr)}


def _observe(dt, near, exp, raw, cols):
    """**기억 · 관찰**(B217 ①) — `old` 기억 열의 그 양식 표본 통계 · `seen` 이번 표본의 열마다 빈 칸 비율 · 고유값 수 · 값 예 2 · 빈 칸
    꼴의 처분 제안(같은 상위 안에서 값 있는 행 뒤에만 → 이어받기 · 상위 첫 행부터 → 좌표는 상위로 붙임 · 그 밖은 필수 — B263) · `base` 기준 양식(가장 가까운 변형)의 헤더 ·
    `required`(그 어댑터). 양쪽 다 같은 함수(`_table` — 병합을 편 칸)로 잰다 · 그 양식의 표본 파일이 없으면 저장된 열 프로파일."""
    from core.state import registry
    from cli import scan as scan_mod
    from cli.register import ledger, variant as V
    from parser import reader
    from parser.normalizer import COORD_FIELDS
    old, base, vold = {}, [], {}
    for name, v in registry.variants_of(dt):
        w = dt if name == registry.BASE_VARIANT else V.work(dt, name)
        rows = ledger.read_ledger(w)
        base += [r["label"] for r in rows if near and name == near[0] and r.get("label")]
        smp = next(iter(_samples_of(w)), None)
        if smp and Path(smp).is_file():
            at, vals, rs = _table(reader.read(smp), scan_mod._load(registry.at(v["adapter"])).ADAPTER.get("expects") or {})
            for h, c in at.items():
                old.setdefault(h, _stat(vals.get(c) or {}, rs))
                vold.setdefault(h, set((vals.get(c) or {}).values()))        # 매칭 값 겹침의 재료 (B221 ②)
            continue
        pr = {c: x for s in ledger._profiles(w) for c, x in (s.get("열") or {}).items()}       # 표본 파일이 없다 — 저장된 프로파일
        for r in rows:
            if r.get("label") and isinstance(r.get("col"), str) and r["col"] in pr:
                old.setdefault(r["label"], {"blank": pr[r["col"]]["빈셀비율"], "uniq": pr[r["col"]]["고유값수"]})
    at, vals, rs = _table(raw, exp)
    full = [c for c in sorted(at.values(), key=lambda c: (len(c), c)) if len(vals.get(c) or {}) == len(rs)]
    name_of, seen = {c: h for h, c in at.items()}, {}
    for h, c in at.items():
        xs = vals.get(c) or {}
        up = next((g for g, m in cols.items() if m.get("field") == COORD_FIELDS[1] and g in at), None) \
            if (cols.get(h) or {}).get("field") == COORD_FIELDS[0] else \
            next((name_of[x] for x in reversed(full) if (len(x), x) < (len(c), c)), None)
        crd = (cols.get(h) or {}).get("field") == COORD_FIELDS[0]
        k = set(_fill_kind(rs, xs, vals.get(at[up]) if up else None, crd).values())
        seen[h] = {**_stat(xs, rs), "col": c, "scope": up, "coord": crd,       # 제안 — 값 뒤에만 비면 이어받기 · 아니면 좌표는 상위로 붙임 · 그 밖은 필수
                   "fill": ("이어받기" if k == {"이어받기"} else "상위로 붙임" if crd else "필수") if k else None}
    return {"old": old, "seen": seen, "base": base, "required": list(exp.get("required") or []),
            "_vold": vold, "_vnew": {h: set((vals.get(c) or {}).values()) for h, c in at.items()}}


def _samples_of(w):
    p = REVIEW / w / "input_package.json"
    try:
        return list(((json.loads(p.read_text(encoding="utf-8")).get("human") or {}).get("samples")) or []) if p.exists() else []
    except (OSError, ValueError):
        return []


def _table(raw, exp):
    """표본 한 시트의 열마다 값 `(헤더 → 열문자, {열문자: {행: 값}}, 데이터 행)` — 병합은 편다(어댑터가 읽는 칸 그대로) · 정수 · 범위 헤더."""
    from parser import normalizer, preflight, profile
    sh = preflight.sheet_of(raw, exp)[0] if raw else None
    if not sh:
        return {}, {}, []
    hr = exp.get("header_row") or 1
    sh = {**sh, "cells": normalizer.expand_merged(sh)}
    names = (preflight.merged_names(sh, hr) if preflight.is_range(hr) else
             {normalizer._col(c): preflight.norm_label(sh["cells"].get(f"{normalizer._col(c)}{hr}"))
              for c in range(1, (sh.get("max_col") or 0) + 1)})
    vals = {c: dict(v) for c, v in profile.columns(sh, header_row=hr[1] if preflight.is_range(hr) else hr).items()}
    return {h: c for c, h in names.items() if h}, vals, sorted({r for v in vals.values() for r in v})


def _stat(xs, rows):
    return {"blank": round(1 - len(xs) / len(rows), 2) if rows else 0.0, "uniq": len(set(xs.values())),
            "eg": list(dict.fromkeys(xs.values()))[:2]}


def _fill_kind(rows, xs, ss, coord=False):
    """빈 칸 꼴 → **행마다 처분**(B263 ③ — 기본 문답 · 컬럼 대응표가 함께 부른다) `{빈 행: 처분}` — 상위(`ss`) 안에서 값 있는 행 뒤에만 비면
    「이어받기」 · 상위의 첫 행부터 비면 좌표(`coord`)는 「상위로 붙임」(문서 2 §2.3) · 그 밖은 「큐」."""
    cur, have, out = object(), False, {}
    for r in rows:
        if ss and r in ss and ss[r] != cur:
            cur, have = ss[r], False
        if r in xs:
            have = True
        else:
            out[r] = "이어받기" if have else "상위로 붙임" if coord else "큐"
    return out
