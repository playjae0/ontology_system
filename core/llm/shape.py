# -*- coding: utf-8 -*-
"""칸 0.4 — **LLM 답 꼴 검사 한 자리**(B258 · 문서 7 §7.6-B) — 보내기 전 스키마의 엄격 규칙(`strict_issues`)과 받은 답이 그 스키마에
맞는가(`answer_issues` · `check`). 게이트웨이(`gateway.chat` · `gateway.ask`의 mock 길)가 부른다 — 지점은 꼴을 다시 재지 않는다."""
from __future__ import annotations

_PY = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None), "integer": int, "number": (int, float)}


def strict_issues(s, path="()"):
    """**구조화 출력 엄격 규칙 검사**(B200 ⓪ — `strict: True`: 객체마다 `additionalProperties: false` · `required` = 칸 전부 ·
    비워도 되는 칸은 `["string", "null"]`) — 위반 경로 목록(없으면 []). 보내기 전(`gateway._payload`)과 시험이 같은 함수다."""
    out = []
    if not isinstance(s, dict):
        return out
    t = s.get("type")
    if "object" in (t if isinstance(t, list) else [t]) or "properties" in s:
        if s.get("additionalProperties") is not False:
            out.append(f"{path} additionalProperties 없음")
        miss = sorted(set(s.get("properties") or {}) - set(s.get("required") or []))
        if miss:
            out.append(f"{path} required 밖 {miss}")
    for k, v in (s.get("properties") or {}).items():
        out += strict_issues(v, f"{path}.{k}")
    out += strict_issues(s.get("items"), f"{path}[]")
    for k in ("anyOf", "oneOf", "allOf"):
        for i, v in enumerate(s.get(k) or []):
            out += strict_issues(v, f"{path}.{k}{i}")
    return out


def answer_issues(s, a, path="()"):
    """**받은 답이 스키마에 맞는가**(B258) — required · `additionalProperties: false` 밖 칸 · type(bool은 수가 아니다) · enum · items ·
    중첩 · anyOf — 어긋남마다 「경로 무엇」(없으면 [])."""
    if s.get("anyOf"):
        return [] if any(not answer_issues(x, a, path) for x in s["anyOf"]) else [f"{path} anyOf 어느 꼴도 아니다"]
    ts = s["type"] if isinstance(s.get("type"), list) else [s["type"]] if s.get("type") else []
    if ts and not any(isinstance(a, _PY[t]) and not (t in ("integer", "number") and isinstance(a, bool)) for t in ts):
        return [f"{path} {type(a).__name__} — {'/'.join(ts)}여야 한다"]
    if "enum" in s and a not in s["enum"]:
        return [f"{path} {a!r} — 목록 밖"]
    if isinstance(a, list):
        return [x for i, v in enumerate(a) for x in answer_issues(s.get("items") or {}, v, f"{path}[{i}]")]
    ps = s.get("properties") or {}
    return [] if not isinstance(a, dict) else [f"{path}.{k} 없음" for k in s.get("required") or [] if k not in a] + \
        [f"{path}.{k} 스키마 밖 칸" for k in a if k not in ps and s.get("additionalProperties") is False] + \
        [x for k, v in a.items() if k in ps for x in answer_issues(ps[k], v, f"{path}.{k}")]


class ShapeError(ValueError):
    """받은 답이 스키마에 맞지 않는다 — 게이트웨이가 파싱 실패처럼 재시도한다(소진되면 명시적 실패)."""


def check(schema, answer):
    """답을 그대로 돌려주거나 `ShapeError`(「답 꼴 어긋남 — 경로 무엇 · …」 · 앞 다섯)."""
    bad = answer_issues(schema, answer)
    if bad:
        raise ShapeError("답 꼴 어긋남 — " + " · ".join(bad[:5]) + (f" 외 {len(bad) - 5}" if len(bad) > 5 else ""))
    return answer
