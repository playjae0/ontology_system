# -*- coding: utf-8 -*-
"""칸 2.x — **LLM 병렬 실행 자리 하나**(B247 ①) — 입력이 미리 다 정해진 호출만 동시에 · 결과는 원래 차례로.

판단은 동시에, 적용은 차례대로(문서 0 §0.4) — `run`은 항목마다 `fn(item)`을 동시 N개로 부르고 **입력 차례 그대로** 돌려준다 ·
항목의 예외는 그 자리의 결과다(삼키지 않는다 — 부르는 쪽이 지금의 실패 처분을 그대로 한다) · 항목이 남기는 기록(`later` — 결함 줄)은
끝에 항목 차례로 쓴다 · 동시 수 1 · 항목 1개 · mock(부르는 것이 없다)은 지금처럼 차례대로(스레드 0). 동시 수는 설정 `LLM_CONCURRENCY`
(환경변수 > `llm.json` · 없으면 `DEFAULT`) — 파서는 core를 모르므로(P1) 이 함수는 주입으로 건너간다(`core/llm/points.py`).
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

DEFAULT = 4                                   # 설정이 비었을 때의 동시 수
_TL = threading.local()


def metered(fn, *a, **k):
    """`fn`을 부르는 동안 **이 스레드의** 사용량만 센다(누계 차이 대신) — `(결과, {calls, prompt_tokens, completion_tokens, total_tokens})`."""
    u = _TL.u = dict.fromkeys(("calls", "prompt_tokens", "completion_tokens", "total_tokens"), 0)
    try:
        return fn(*a, **k), u
    finally:
        del _TL.u


def count(k, v):
    """`gateway._account`가 누계와 같은 자리에서 부른다 — `metered` 안이면 그 스레드의 몫에 더한다."""
    if getattr(_TL, "u", None) is not None:
        _TL.u[k] += v


def later(fn, *a):
    """항목이 남기는 기록 — 동시 묶음 안이면 모아 두었다가 `run`이 항목 차례로 쓴다 · 밖이면 지금 쓴다."""
    (_TL.later.append((fn, a)) if getattr(_TL, "later", None) is not None else fn(*a))


def concurrency():
    """지금의 동시 수 — mock이면 1 · 설정이 1 이상의 정수가 아니면 멈추고 문면."""
    from core.llm import gateway
    if gateway.use_mock():
        return 1
    raw = str(gateway.config().get("concurrency") or "").strip()
    if not raw:
        return DEFAULT
    if not raw.isdigit() or int(raw) < 1:
        raise gateway.NotConfigured(f"LLM_CONCURRENCY는 1 이상의 정수다: {raw!r} — llm.json(또는 환경변수)을 고친다 "
                                    f"(예 \"LLM_CONCURRENCY\": {DEFAULT} · 1이면 지금처럼 차례대로)")
    return int(raw)


def _one(fn, x, buf=None):
    _TL.later = buf
    try:
        return fn(x)
    except Exception as e:                    # noqa: BLE001 — 그 자리의 결과(부르는 쪽이 처분)
        return e
    finally:
        _TL.later = None


def run(fn, items, *, workers=None, on_done=None):
    """항목마다 `fn(item)` — 동시 `workers`개(없으면 `concurrency()`) · 돌려주는 목록은 `items` 차례 · `on_done(완료 수, 전체)`."""
    items = list(items)
    n, out, bufs = min(len(items), workers or concurrency()), [], [[] for _x in items]
    ex = ThreadPoolExecutor(max_workers=n) if n > 1 else None
    try:
        futs = [ex.submit(_one, fn, x, b) for x, b in zip(items, bufs)] if ex else None
        for i, f in enumerate(as_completed(futs) if ex else items, 1):
            if ex and f.exception() is not None:      # 멈춤(Ctrl-C 등 — 항목 결과가 아니다) — 올린다 · 남은 차례는 부르지 않는다
                raise f.exception()
            out += [] if ex else [_one(fn, f)]
            if on_done:
                on_done(i, len(items))
        for g, a in (x for b in bufs for x in b):       # 항목이 남긴 기록 — 항목 차례로
            g(*a)
        return [f.result() for f in futs] if ex else out
    finally:
        if ex:
            ex.shutdown(wait=True, cancel_futures=True)
