# -*- coding: utf-8 -*-
"""칸 1.1~1.8 — n6 구축 모드 등록 — doc_type 등록 (파서_명세 §6·§7 · 틀 §2).

    표  표본 → 재료(코드) → 판단(LLM 1회) → 검사(코드) → 한 화면(사람 말) → 승인자 이름 → 대응표 등재(B265)
    산문  형태 판정 → 기본 어댑터(LLM 0) → 뷰 확인 → 승인 1회 → 등재

**"무수정 = 자동 통과"는 금지다.** 승인자 없이는 등재하지 않는다.

사용:
  python -m cli.register generate <doc_type> <층> <표본...> [--hint "..."] [--revise] [--as <이름>] [--lenses <층,층>|all]
       표는 새 doc_type · 같은 종류 다른 양식 · 같은 양식 새 판이 이 한 줄이다(헤더가 같으면 그 대응표 · 다르면 새 대응표)
       --hint       자유 텍스트 — 표본만으로 안 보이는 것
       --revise     **등록분의 새 판** — 이름은 그대로 · 표는 필드 초안도 다시 · 승인 기록은 누적한다 (H27)
       --as <이름>  **새 doc_type** — 기존은 그대로 두고 새 이름으로 간다(스키마도 새로)
       --lenses <층,층>|all  prose 추출이 보는 **층 목록(렌즈)** — 없으면 등록 층 하나
  python -m cli.register migrate                ← 옛 표 어댑터 → 대응표(같은 읽기만 · 다르면 목록)
  python -m cli.register review   <doc_type>   ← 산문 뷰 확인
  python -m cli.register confirm  <doc_type> --by <승인자>
  python -m cli.register status   <doc_type>
  python -m cli.register list
  python -m cli.register lenses   <doc_type> [<층,층> | all]   ← 렌즈를 보거나 바꾼다
"""
from __future__ import annotations
import importlib.util
import ast
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from core import paths
from core.llm import check, gateway, points
from core.state import fixtures, log, registry, store
from parser import pipeline, preflight, profile, reader, tagger
from parser.normalizer import _col
from parser import form
from parser.adapters import basic_ppt, basic_prose_xlsx
from kit.render_review import render
from kit.gate_tables import load_blocks
from router import discover

ROOT = paths.ROOT          # 레포 루트는 자리 소유자가 안다 (B78)

from cli.prompt import _dir  # noqa: F401
from cli._gate import require_live_or_allow    # mock 관문 (B48)
from cli.parse import injections               # 주입 조립은 한 자리다(B48)

REVIEW = paths.review()
KIT = ROOT / "kit"
FIXTURES = fixtures.ROOT_DIR / "fixtures"   # 소재는 core/state/fixtures.py가 소유

# D-22 확장 문구 — 표본 1부 등록의 경고. **문면이 규격이다.**
SOLO_WARNING = ("표본 1부 · 변형 미관찰 — **선언된 관계는 근거 1건일 수 있음**. "
                "1부 등록의 선언 edges는 특별 확인 대상이다")
EXCERPT = 3                                   # 정상 조각 발췌 건수(전량은 접힘에 실린다)


def _load(path, name=None):
    from parser import table_read
    return table_read.load(path)                 # 대응표(.json) · 옛 어댑터(.py) — 읽는 자리 하나(B265)


def write_file(path, text):
    """**registry 아래 쓰기는 원자적이다**(B90 ⑥ · CLAUDE.md §5) — tmp + `os.replace` + 락.

    등록 단은 재생성되지 않는다(승인 기록 · 문답 · 열 판정) — 쓰는 도중 죽으면 반쯤 쓰인
    파일이 남는다. 쓰는 자리는 `store.atomic_write_bytes` 하나다(`data/`와 같은 장치).
    """
    store.atomic_write_bytes(Path(path), text if isinstance(text, bytes)
                             else str(text).encode("utf-8"))


def _state(doc_type):
    p = _dir(doc_type) / "state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_state(doc_type, st):
    write_file(_dir(doc_type) / "state.json", json.dumps(st, ensure_ascii=False, indent=2, default=store.plain) + "\n")
