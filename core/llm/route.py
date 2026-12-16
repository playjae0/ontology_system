# -*- coding: utf-8 -*-
"""칸 0.4 지점별 모델 · 추론 강도(B252) — 설정의 해석 · 검사 · 고르기 한 자리. **적지 않으면 요청 바이트가 지금과 같다.**

키 셋(`llm.json` · 환경변수 — `config()`의 `get` 그대로) `CHAT_MODEL_BY_POINT` · `REASONING_EFFORT`(없으면 싣지 않는다) · `REASONING_EFFORT_BY_POINT` ·
열쇠는 지점 이름 · 호출 태그 · 차례는 태그 → 지점(`CALL_TAGS`) · 강도 낱말은 재지 않는다 · 게이트웨이 import는 `KEYS` 뒤(게이트웨이가 모듈 수준에서 읽는다)."""
import json

KEYS = ("CHAT_MODEL_BY_POINT", "REASONING_EFFORT", "REASONING_EFFORT_BY_POINT")
from core.llm import gateway  # noqa: E402 — 순환: 게이트웨이가 import 중이면 그 모듈(`KEYS`는 이미 있다)


def _fail(reason):
    gateway.log.explicit_fail(gateway._LOG, "core.llm.config", reason)
    raise gateway.NotConfigured(reason)


def _table(name, raw):
    """열쇠 → 글자 표 — 목록 밖 열쇠 · 빈 값 · 글자 아님은 명시적 실패(오타가 조용히 무시되지 않게)."""
    try:                                                # 없음 · 빈 글자 = 빈 표(기본)
        raw = json.loads(raw) if isinstance(raw, str) and raw.strip() else (raw or {})
    except ValueError:
        raw = None
    if not isinstance(raw, dict):
        _fail(f'{name}가 객체가 아니다 — {{"judge": "…"}} 꼴로 적는다(지우면 기본)')
    known = list(gateway.POINTS) + list(gateway.CALL_TAGS)
    for k, v in raw.items():
        if k not in known:
            _fail(f"{name}의 열쇠 {k!r}는 지점 이름 · 호출 태그가 아니다 — 쓸 수 있는 것: {' · '.join(known)}")
        if not isinstance(v, str) or not v.strip():
            _fail(f"{name}의 {k!r} 값이 빈 글자이거나 글자가 아니다: {v!r} — 글자를 적거나 열쇠를 지운다")
    return {k: v.strip() for k, v in raw.items()}


def read(get):
    """`config()`의 `get`(환경변수 > 설정 파일) → 설정 조각 셋(`config()`가 그대로 싣는다)."""
    eff = get("REASONING_EFFORT", None)
    if eff is not None and not isinstance(eff, str):
        _fail(f"REASONING_EFFORT가 글자가 아니다: {eff!r} — 글자를 적거나 키를 비운다(비우면 요청에 싣지 않는다)")
    return {"model_by": _table(KEYS[0], get(KEYS[0], None)), "effort": (eff or "").strip() or None,
            "effort_by": _table(KEYS[2], get(KEYS[2], None))}


def _pick(table, point):
    return next((table[k] for k in (point, gateway.CALL_TAGS.get(point)) if k and k in table), None)


def model(cfg, point):                                  # 태그 → 지점 → `CHAT_MODEL`
    return _pick(cfg.get("model_by") or {}, point) or cfg["model"]


def effort(cfg, point):                                 # `_BY_POINT`(태그 → 지점) → `REASONING_EFFORT` → None(싣지 않는다)
    return _pick(cfg.get("effort_by") or {}, point) or cfg.get("effort")


def extra(cfg, point):
    """`_payload`가 본문에 더할 키 — 강도가 정해진 지점만(없으면 빈 dict — 바이트 그대로)."""
    return {"reasoning_effort": e} if (e := effort(cfg, point)) else {}


def tail(cfg, payload):
    """사용량 줄 꼬리 — 기본(`CHAT_MODEL` · `REASONING_EFFORT`)과 다를 때만 `· 모델 X` · `· 강도 Y`."""
    m, e = payload.get("model"), payload.get("reasoning_effort")
    return (f" · 모델 {m}" if m != cfg.get("model") else "") + (f" · 강도 {e}" if e != cfg.get("effort") else "")


def hint(err, cfg, point, payload):
    """게이트웨이 400에 한 줄 — 강도를 실었으면 그 지점 · 그 값과 비우는 법(그 밖이면 그대로)."""
    if getattr(err, "status", None) == 400 and (e := payload.get("reasoning_effort")):
        err.args = (f"{err.args[0]}\n추론 강도 {e!r}({point}) — REASONING_EFFORT · REASONING_EFFORT_BY_POINT를 비우면 싣지 않는다",)
    return err
