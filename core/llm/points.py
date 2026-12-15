# -*- coding: utf-8 -*-
"""칸 2.8·3.8·④⑨⑩ — **지점별 얇은 배선**: 이미지 요약 · 좌표 태깅(판단은 `core.matcher` 한 자리 — B181) · 시트 역할 판정 (문서 6 §6.1·§6.4).

여기 있는 것은 «무엇을 보내고 무엇을 받는가»뿐이다 — 설정·재시도·전송은
`gateway`가 안다. 파서는 이 모듈을 import하지 않는다: 팩토리가 함수를 주입한다
(문서 6 §6.7 외부 전달물 경계).
"""
from __future__ import annotations

import json

from core.llm import fanout, gateway


def summarize_image(image_ref, *, image=None, mime=None, context="", page=None):
    """지점 ④ 이미지 요약의 **실호출 갈래** — 보내는 것은 **바이트 + 맥락**이다.

    **구판은 `"이미지 참조: img_001"` 문자열을 보냈다**(개정대장 §AJ). 모델은 그림을
    본 적이 없으므로 요약을 지어냈고, 그 문장이 청크 텍스트가 되어 답변의 「문서
    근거」로 되돌아왔다 — 크래시가 아니라 **조용한 오염**이다. 「9종 도달 가능」
    어서션은 통과했다: **도달과 내용은 다르다.**

    `context`는 같은 슬라이드/페이지의 텍스트다 — 그림만 보내면 「무엇의 그림인가」를
    모델이 지어낸다(문서 6 §6.1). `page`가 있으면 슬라이드 **전체 그림**을 둘째
    이미지로 함께 보낸다 — 잘라낸 그림 하나로는 축·범례가 화면 밖에 있다.

    파서는 `core/`를 import하지 않으므로(P1) 이 함수는 **주입되어** 파서에 들어간다.
    mock 갈래는 파서 안의 고정 문자열이고 `meta.image_summary_source`가 어느 갈래인지
    데이터로 남긴다(§7.6-B-4).
    """
    parts = [{"type": "text",
              "text": (f"[맥락] {context}\n\n" if context else "")
                      + f"[그림] {image_ref}"}]
    if image:
        parts.append(gateway._image_part(image, where=image_ref))
    if page:
        parts.append({"type": "text", "text": "[전체 화면] 위 그림이 실린 쪽 전체다."})
        parts.append(gateway._image_part(page, where=f"{image_ref} 쪽"))
    parts = [p for p in parts if p]                        # 못 보내는 그림은 빠진다(문서는 계속 · B200 ⓪ 꼴의 한 자리 검사)
    try:
        out = gateway.chat([{"role": "system", "content": gateway.prompt("image_summary")},
                    {"role": "user", "content": parts}],
                   point="image_summary")
    except gateway.GatewayError as e:
        # **이미지를 못 받는 게이트웨이는 설정 결함이다** — 조용히 텍스트만 보내
        # 「요약했다」고 하면 그 문장이 근거가 된다. `gateway.require()`와 같은 결로 멈춘다.
        if e.status == 400 and image:
            raise gateway.NotConfigured(
                "image_summary: 게이트웨이가 이미지 입력을 받지 않는다 — "
                "HTTP 400. `python run.py llm-check`의 ⑦ 단계로 확인한다 · 그림 없이 넣으려면 "
                "`--no-images`(인입 기록에 남는다)") from e
        raise
    return out["text"]


def image_summarizer():
    """USE_MOCK이면 None(파서가 고정 문자열을 쓴다), 아니면 실호출 함수.

    **None을 돌려주는 것이 mock 갈래의 표현이다** — 파서의 `complete_images`가
    `summarize=None` + `allow_mock`으로 그 분기를 이미 갖고 있다.
    """
    if gateway.use_mock():
        return None
    gateway.require("image_summary")        # 미설정이면 파싱 전에 명시적으로 실패한다
    summarize_image.version = gateway.prompt_stamp("image_summary").get("prompt_version")   # 보존 열쇠의 지시문 판(B195 ④)
    return summarize_image


def pick_coord(surface, cands, row=None, field="process_ref", doc_coord=None):
    """지점 ⑨ 좌표 태깅(골격 칸)의 **실호출 갈래** — **판단은 개체 · 닫힌 분류와 같은 한 자리**(`matcher.decide` — B181 ①).

    `cands` = 골격 목록 후보(이름 · 별칭 · 부모 경로 — `{id, canonical, aliases, path}`) · `row` = 그 표기가 처음 나온 행(애매면
    원문으로 한 번 더 — 표는 같은 행의 다른 칸 · 청크는 그 표기 앞뒤 · ③) · `doc_coord` = 문서 좌표. 돌려주는 것은 판정 꼴 dict
    (`type` · `matched_id` · `confidence` …) — **고르는 것이지 만드는 것이 아니다**: 후보 밖 id · 문턱 아래 같다는 애매(계약) ·
    파서는 같다만 쓴다(다르다 · 애매는 목록 밖 그대로 → 인입의 `orphan_anchor`)."""
    from core import matcher
    from core.build.extract_ctx import source_of, value_path
    from core.state.bootstrap import COORD_CATEGORY, coord_layer, load_config
    from core.state.surface_book import SKELETON
    pool = [{**c, "category": COORD_CATEGORY} for c in cands]
    sent = source_of(row, surface, field, matcher.context_chars()) if row else None
    return matcher.decide(surface, pool, COORD_CATEGORY, load_config(coord_layer()), sentence=sent,
                          where=value_path(row, field, doc_coord), point="coord_tag", place=SKELETON)


def coord_picker():
    """USE_MOCK이면 None(닫힌 목록 정확 일치 — **모델을 부르지 않는다**), 아니면 실호출(판단 한 자리 — `matcher.decide`).

    `image_summarizer()`와 같은 형태다 — **None이 mock 갈래의 표현이고**, 파서의
    `tag()`가 그 분기를 이미 갖고 있다.
    """
    if gateway.use_mock():
        return None
    gateway.require("coord_tag")
    return pick_coord


# **동시 갈래**(B247 ③④ — 파서는 core를 모른다: 실호출 함수가 병렬 실행을 지고 간다 · 결과는 파서가 원래 차례로)
pick_coord.run = lambda fn, xs: fanout.run(fn, xs)
summarize_image.many = lambda reqs: fanout.run(lambda r: summarize_image(*r[0], **r[1]), reqs)


SHEET_ROLE_SCHEMA = {
    "type": "object",
    "properties": {"role": {"type": "string", "enum": ["read", "ref"]},
                   "reason": {"type": "string"}},
    "required": ["role", "reason"], "additionalProperties": False,
}


def judge_sheet(name, sample):
    """지점 ⑩ 시트 역할 판정의 **실호출 갈래** — `{"role": read|ref, "reason": …}` (B91 ②).

    입력은 **시트 이름과 표본 줄만**이다(B148 ④ — 층 카테고리 · 관련어 0 · 층을 바꿔도 같은 시트의 답이 같다).
    빈 시트는 부르지 않는다(호출부가 `skip`). 답이 닫힌 둘 밖이면 `ref`로 읽는다(모르면 ref — 호출부가 그 사실을 이유에 남긴다).
    """
    out = gateway.chat([{"role": "system", "content": gateway.prompt("sheet_role")},
                        {"role": "user", "content": json.dumps(
                            {"sheet": name, "head_rows": sample}, ensure_ascii=False)}],
                       json_schema=SHEET_ROLE_SCHEMA, point="sheet_role")
    role = {"prose": "read"}.get(out.get("role"), out.get("role"))       # 옛 이름 (B214 ②)
    reason = str(out.get("reason") or "")[:200]
    if role not in ("read", "ref"):
        return {"role": "ref", "reason": f"답이 닫힌 둘 밖({role!r}) — ref로 읽었다"}
    return {"role": role, "reason": reason}


def sheet_judge():
    """USE_MOCK이면 None(**로직과 같은 답 · 호출 0** — 결정적), 아니면 실호출 함수.

    `coord_picker()`와 같은 형태다 — None이 mock 갈래의 표현이고, 관문
    (`cli/sheet_gate.py`)이 그 분기를 갖는다.
    """
    if gateway.use_mock():
        return None
    gateway.require("sheet_role")
    return judge_sheet


def chat_model():
    """지금 채팅 모델 이름(설정 접근은 core/llm 안 — 기록 칸용 · B200 ② 판정 목록의 모델)."""
    return (gateway.config() or {}).get("model")
