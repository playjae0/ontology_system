# -*- coding: utf-8 -*-
"""칸 1.4 — 등록 검수 자리 `review/<doc_type>/` (표의 어댑터 생성 지시문 조립은 B265에서 지웠다 — 표 등록 한 흐름은 `cli/register/table.py`)."""
from __future__ import annotations

from core import paths

REVIEW = paths.review()


def _dir(doc_type):
    """`review/<doc_type>/` — **이 폴더를 만드는 자리는 여기 하나다**(B77 ④).

    `register`가 이 모듈을 import하므로 그 반대로 두면 순환이다(D-156 ①).
    """
    d = REVIEW / doc_type
    paths.ensure(d)
    return d
