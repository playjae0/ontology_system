# -*- coding: utf-8 -*-
"""칸 2.4 — **구조 이름표의 공용 이름** — 새 길(`core/build/sheet_tree`) · 청크 조립(`parser/struct_rule`) · Word 어댑터가 같이 쓴다
(문서 사다리 · 목차 초안은 B236에서 지웠다 — 산문 구조는 새 길 하나).

    TITLE                   머리 줄의 열쇠(`sig` 자리 — 서명이 아니다 · 경로로만)
    DOC_TITLE · NUM_UNKNOWN Word 어댑터의 줄 표시(문서 제목 · 풀지 못한 자동 번호)
    same_name(text, names)  첫 줄 글이 이름(시트 이름 · 파일 이름 · 문서 속성 제목)과 같은가 — 시트 제목 · 문서 제목의 한 함수
"""
from __future__ import annotations

from parser import sig as SG

#: 문서 제목 표시(Word 어댑터가 `same_name`으로 단다 — B138 ④) · 풀지 못한 자동 번호 표시의 머리(B138 ①)
DOC_TITLE = "문서 제목"
NUM_UNKNOWN = "자동 번호 · 수준"
#: 머리 줄의 열쇠(서명이 아니다 — 단을 다투지 않는다 · B137 ②)
TITLE = "@제목"


def _flat(t):
    return "".join(ch for ch in str(t or "") if not ch.isspace() and ch not in ".|")


def same_name(text, names):
    """첫 줄 글이 이름 가운데 하나와 같은가 — 번호를 붙인 채 · 뗀 채 둘 다 견준다(양쪽 모두) · 공백 · 마침표 · 셀 이음 차이는 무시한다
    (B137 ② 시트 제목 · B138 ④ 문서 제목의 한 함수)."""
    def forms(t):
        return {f for f in (_flat(t), _flat(SG.strip_head(t))) if f}
    mine = forms(text)
    return any(mine & forms(n) for n in names or () if n)
