# -*- coding: utf-8 -*-
"""칸 0.4 게이트웨이 — **LLM 설정 접근이 이 파일 하나로 수렴한다** (문서 7 §7.6-B-1).

    from core.llm import gateway
    if gateway.use_mock():
        out = <mock 갈래>
    else:
        out = gateway.chat(messages, json_schema=SCHEMA)

**이 파일이 가진 것**: 지점 목록 · 모드 판독 · 설정 · 프롬프트 파일 · 사용량 ·
`chat()`/`_post()` · 전송 헬퍼. 옆 파일들(`narrow` · `check` · `points` ·
`struct_map_pass`)이 이것을 쓴다 — 반대 방향은 없다.

**호출부는 설정을 직접 읽지 않는다.** 수렴점이 없으면 지점마다 다른 규칙으로 붙는다 —
어떤 지점은 환경변수를, 어떤 지점은 config를, 어떤 지점은 상수를 읽게 된다.

## 설정 (환경변수)

| 변수 | 무엇 | 없으면 |
|---|---|---|
| `USE_MOCK` | `1`(기본)이면 전 지점이 mock 갈래 | mock으로 돈다 |
| `LLM_GATEWAY_URL` | 사내 게이트웨이 주소 | USE_MOCK=0에서 **명시적 실패** |
| `LLM_API_KEY` | 인증 | 게이트웨이가 요구하면 실패 |
| `CHAT_MODEL` | 모델명 | USE_MOCK=0에서 **명시적 실패** |
| `EMBED_MODEL` | 임베딩 모델명 | 임베딩 지점에서 실패 |
| `CANDIDATE_NARROW` | 후보 좁히기 — `auto`(기본)·`embed`·`overlap` | auto = 임베딩 있으면 임베딩, 없으면 겹침 |
| `LLM_TIMEOUT` | 초 (기본 60) | 60 |
| `LLM_RETRY` | 재시도 횟수 (기본 2) | 2 |

**실명칭은 [사내 확인]이다** — 사내 게이트웨이 실물이 아직 없다. 그래서 이 파일이
세우는 것은 **이음매**이고, 프로토콜은 OpenAI 호환 `/chat/completions`를 기본으로
가정한다. 다르면 `_post()` 하나만 고친다 — 그 국지성이 수렴점의 값이다.

## 조용히 mock으로 떨어지지 않는다

`USE_MOCK=0`에서 설정이 비어 있으면 **명시적 실패**로 끝낸다(§7.6-B-4). 폴백을
두면 실 연결이 안 된 상태가 통과하고, 그것이 국면 1에서 실제로 일어난 일이다.

표준 라이브러리만 쓴다(`urllib`) — 코어의 외부 의존 0(문서 1 B12)을 지킨다.
"""
from __future__ import annotations

import base64
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request

from core.llm import fanout, route
from core.state import log

_LOG = log.get(__name__)

# LLM 지점 **12종** — §7.6-B-2(⑩시트 역할 판정은 B91 ② — 허브 확정 편차 · [개정] B91 예정 · ⑪문서 개요 · ⑫연결 보강은
# B115 ①④ — 사용자 결정 2026-10-15 · 명세 개정 대상). **이 목록이 점검의 분모다.**
# ⑨좌표 태깅이 목록에 있는 이유: **대체가 선언되지 않은 LLM 지점은 USE_MOCK=1에서
# 실호출로 흘러** 외부 의존 0(문서 1 B12)이 깨지고 미설치 환경에서 실행이 죽는다.
# USE_MOCK 대체는 §7.1 표 — **닫힌 목록 스냅샷의 정확 일치 대조이며 모델을 부르지
# 않는다.** 목록에 있다는 것과 mock에서 모델을 부른다는 것은 다른 말이다.
POINTS = {
    "extract": "①비정형 추출",
    "judge": "②개체 동일성 판정",
    "embed": "③임베딩",
    "image_summary": "④그림 · 쪽 판독 (그림마다 요약 · 쪽 문서는 쪽마다 판독)",
    "generate": "⑤구축 모드 생성 (어댑터·매칭 스키마)",
    "link": "⑥질의 링킹 (사전 스캔 → LLM 폴백 → 임베딩 훅 3단)",
    "struct_map": "⑦구조 지도 패스",
    "answer": "⑧답변 생성",
    "coord_tag": "⑨좌표 태깅 (골격 칸 — 같은지 판단 · 판정 지시문 · 같다 · 다르다 · 애매)",
    "sheet_role": "⑩시트 역할 판정 (prose/ref + 이유 — 시트 이름 · 표본 줄만 · 층 어휘 0)",
    "outline": "⑪문서 구조 · 목차 노드화 (산문 구조 · 덱 — 층 0 · 목차 노드화 — 제목마다 이 층의 노드 · 카테고리)",
    "reinforce": "⑫연결 보강 (엣지 없는 개체 — 닫힌 후보 안에서 소속·관계 + 근거 문장)",
}


# **호출 태그 → 지점** (B63 ② · 칸 대장 1.3·1.4). **지점은 닫힌 9종 그대로다**
# (문서 7 §7.6-B-2) — 한 지점 안에 호출이 여럿일 수 있고, 칸 대장이 칸마다 태그를
# 준다(1.3 문답 · 1.4 생성). 화면·로그는 태그를 받아도 **어느 지점인가**를 답해야
# 하므로 여기서 되돌린다: 태그를 POINTS에 넣으면 명세가 닫아 둔 9종이 흔들린다.
CALL_TAGS = {"interview": "generate", "column_map": "generate", "column_say": "generate",
             "structure": "outline",           # B119 ① — 시트마다의 문서 구조는 ⑪ 안의 호출이다(개요와 한 지시문)
             "deck": "outline",                # B125 ③ — 덱 구조(PPT 덱 한 벌)도 ⑪ 안의 호출이다(지시문은 `2.4_deck.md` — B135 ④)
             "reading": "image_summary", "interpret": "image_summary", "alias_review": "judge", "gate_judge": "judge", "gate_say": "judge", "judge_batch": "judge"}   # B156 ② · B200 ② 동의어 검토(지시문 `0.3_alias_review.md`)       # B156 ② — 쪽 판독(PPT · PDF 쪽마다)은 ④ 그림 · 쪽 판독 안의 호출이다(지시문 `2.4_reading.md`)


def point_label(point):
    """화면·로그에 쓰는 지점 이름 — 호출 태그면 그 지점의 이름으로 되돌린다."""
    return POINTS.get(point) or POINTS.get(CALL_TAGS.get(point, ""), point)


def use_mock():
    """mock 갈래인가 — **판독은 이 함수 하나**(지점마다 읽으면 갈린다) · 환경변수 > 설정 파일(`llm.json` — B42) > mock(조항 B12)."""
    v = os.environ.get("USE_MOCK")
    if v is None or v == "":
        try:
            v = _from_file()[0].get("USE_MOCK")
        except NotConfigured:
            v = None        # 설정 파일이 깨진 것은 config()가 시끄럽게 말한다
    h = os.environ.get("ONTO_HOME")
    if v is None and h and config_file() is None:        # 운영 루트를 줬는데 설정이 없다 — 조용히 mock 루트로 가지 않는다 (B217 ④)
        raise SystemExit(f"[상태] ONTO_HOME={h}인데 llm.json이 없다 — 운영이면 {os.path.join(h, 'llm.json')} · mock이면 USE_MOCK=1을 적는다")
    return "1" if v is None else str(v) == "1"


#: mock 세계의 시험 문 — 격리 환경이 남기는 `ONTO_*` 둘(mock 루트를 코드 밖에 · mock 자산 자리).
#: 이름은 `core/paths.MOCK_HOME_ENV` · `core/state/fixtures`와 같다 — 여기서 그 모듈을 import하면
#: 상태 루트가 정해진다(`isolate` 머리말). 운영 경로는 둘 다 보지 않는다.
MOCK_WORLD_ENV = ("ONTO_MOCK_HOME", "ONTO_FIXTURES")


def isolated_env(base=None):
    """점검 · 시험 · 도구의 **하위 실행 환경** — 셸 환경과 무관하게 mock · 기본 mock 루트(B111 ①).

    사내 실측(2026-10-15): 셸 설정에 `ONTO_HOME`을 넣고 `$ONTO_HOME/llm.json`을 실호출로 둔 채
    `python doctor.py`를 치자 **doctor의 클린이 운영 상태 폴더에서 돌았다** — 하위 실행이 셸
    환경을 그대로 물려받았고, 모드는 환경변수 > 설정 파일 > mock이라 셸이 실호출이면 클린도
    실호출 루트에서 돈다. 그래서 하위 실행의 환경은 **이 함수 하나가 정한다**(두 벌 금지):
    `USE_MOCK=1` · `ONTO_*` 손잡이를 뺀다(상태 루트 · 로그 자리 · 디버그 — **mock 세계의 시험 문
    `MOCK_WORLD_ENV`만 남는다**: 운영은 그것을 보지 않는다) · 설정 파일 판독을 끈다(`ONTO_CONFIG`를
    파일이 아닌 자리로 — 명시하면 그것만 본다) · 게이트웨이 설정 키를 뺀다(`CONFIG_KEYS` — mock에서도
    후보 좁히기 · 보폭이 그 값을 읽는다).
    """
    env = {k: v for k, v in (os.environ if base is None else base).items()
           if not (k.startswith("ONTO_") and k not in MOCK_WORLD_ENV) and k not in CONFIG_KEYS}
    env["USE_MOCK"] = "1"
    env[CONFIG_ENV] = os.devnull           # 파일이 아니다 → `config_file()`이 None (다른 자리로 넘어가지 않는다)
    return env


def isolate():
    """**이 프로세스를** 격리 환경으로 — 상태 루트가 정해지기 전(core의 다른 모듈 import 전)에 부른다.

    루트는 프로세스당 한 번 정해지고(`core.paths.home`) 모듈 상수가 그 자리를 잡는다 — 정해진
    뒤에 환경을 바꾸면 앞에서 잡은 자리와 뒤의 자리가 갈린다. 그 순서 어긋남은 시끄럽게 멈춘다.
    """
    env = isolated_env()
    if dict(os.environ) == env:
        return                              # 이미 격리 환경이다 — 도우미 둘을 import한 시험 · doctor 아래의 시험
    _p = sys.modules.get("core.paths")
    if _p is not None and getattr(_p, "_HOME", None) is not None:
        raise RuntimeError("상태 루트가 이미 정해졌다 — 격리(gateway.isolate)는 "
                           "core의 다른 모듈을 import하기 전에 부른다")
    os.environ.clear()
    os.environ.update(env)


def mode_line():
    """LLM을 부를 수 있는 화면 명령의 **머리 한 줄**(B42 ⑤).

    실측: 설정 파일을 만든 운영자가 **mock 문답의 고정 문안을 실호출 오동작으로
    읽었다.** 어느 갈래로 도는지가 화면 첫 줄에 없으면 사람은 자기가 켠 줄 안다.
    """
    from core import paths                  # 함수 안 import — 모듈 수준 순환 방지
    # 어느 상태에 쓰는지도 화면에 있다(B78 1b) + 그 자리가 **어디서 왔는지**(B79 ④)
    where = f" · 상태 폴더 {paths.home()}{paths.home_note()}"
    if use_mock():
        return ('모드: mock (기본 — 실호출은 llm.json의 "USE_MOCK": 0 또는 '
                'USE_MOCK=0)' + where)
    src, _warn = file_state()
    return f"모드: 실호출 (게이트웨이 설정: {src or '환경변수'}){where}"


def mock(point, detail=""):
    """mock 갈래에 들어섰음을 로그로 남긴다 (§7.8 로그 3종 중 MOCK 경고).

    표준출력으로만 나가면 자동 점검이 세지 못해 **비어 있는 지점이 구현된 것으로
    보고된다** — 그것이 "훅 5곳"이 전부 주석이었던 사고의 구조다.
    """
    log.mock_warn(_LOG, point_label(point), detail)


# ---------------------------------------------------------------- 설정
class NotConfigured(RuntimeError):
    """실호출 경로가 비어 있다 — **조용히 mock으로 떨어지지 않는다**(§7.6-B-4)."""


# 설정 파일을 찾는 자리 — **순서가 곧 우선순위**다. `config()` 하나만 이것을 안다.
CONFIG_ENV = "ONTO_CONFIG"
CONFIG_PATHS = ("~/.onto/llm.json", "llm.local.json", "$ONTO_HOME/llm.json")


def config_file():
    """실제로 읽을 설정 파일 경로 — **없으면 None**이다.

    없는 것이 정상이다(환경변수로만 쓰는 사람이 있고, 회귀·CI가 그 경로로 돈다).
    """
    # **`ONTO_CONFIG`를 지정했으면 그것만 본다.** 지정한 경로가 없다고 다른 파일로
    # 넘어가면 **엉뚱한 자리의 설정이 이긴다** — 회귀가 운영자의 `~/.onto/llm.json`을 물어 「설정 없음」 판정이 무너진 실측.
    explicit = os.environ.get(CONFIG_ENV)
    if explicit:
        return explicit if os.path.isfile(explicit) else None
    from core import paths                  # 함수 안 import — 모듈 수준 순환 방지
    # 넷째 자리는 **상태 루트**다(B78 1b — 설정도 상태와 함께 이사한다) · `paths.config_file()`은 `home()`을 부르지 않는다(부르면 서로를 기다린다).
    cand = [os.path.expanduser(CONFIG_PATHS[0]),
            os.path.join(str(paths.ROOT), CONFIG_PATHS[1]),
            str(paths.config_file())]
    for c in cand:
        if c and os.path.isfile(c):
            return c
    return None


def config_sources():
    """**어느 설정 파일을 읽었고 무엇을 무시했나** (B98 ④) — 값은 내지 않는다.

    설정은 **처음 찾은 파일 하나만** 읽는다(병합 없음 · 순서는 `config_file()` 그대로). 앞
    자리에 옛 파일이 있으면 그것이 이기고 뒤 파일은 말없이 무시된다 — 그 사실을 화면이
    말하게 하는 자리다. `env_over`는 **환경변수가 파일 값을 덮은 키 이름**(값 없음).
    """
    from core import paths
    read = config_file()
    cand = [os.path.expanduser(CONFIG_PATHS[0]),
            os.path.join(str(paths.ROOT), CONFIG_PATHS[1]), str(paths.config_file())]
    explicit = os.environ.get(CONFIG_ENV)
    if explicit:
        cand = [explicit] + cand
    seen, ignored = set(), []
    for c in cand:
        k = os.path.realpath(c)
        if k in seen:
            continue
        seen.add(k)
        if os.path.isfile(c) and (not read or k != os.path.realpath(read)):
            ignored.append(c)
    env_over = []
    if read:
        try:
            data = _from_file()[0]
        except NotConfigured:
            data = {}
        env_over = sorted(k for k, v in data.items()
                          if os.environ.get(k) not in (None, "") and v not in (None, ""))
    return {"read": read, "ignored": ignored, "env_over": env_over,
            "explicit": bool(explicit)}


def sources_line():
    """설정 파일 한 줄 — `llm-check` ①·`doctor`·사전 점검이 같은 문면을 쓴다."""
    s = config_sources()
    out = (f"설정 파일 {s['read']}" if s["read"]
           else "설정 파일 없음 (환경변수만)")
    if s["explicit"]:
        out += f" ({CONFIG_ENV} 지정)"
    if s["ignored"]:
        out += (" · **무시됨** " + " · ".join(s["ignored"])
                + " (설정은 처음 찾은 파일 하나만 읽는다)")
    if s["env_over"]:
        out += " · 환경변수가 덮은 키 " + ", ".join(s["env_over"])
    return out


def _from_file():
    """설정 파일의 내용. **키 이름은 환경변수와 같다** — 둘을 외우게 하지 않는다.

    **파싱 실패는 명시적 실패다.** 조용히 무시하면 파일을 만들어 둔 사람이 왜
    안 붙는지 알 방법이 없다 — 그 상태가 「조용히 mock으로 떨어진다」와 같은 구조다
    (§7.6-B-4). 없는 파일은 실패가 아니다.
    """
    path = config_file()
    if not path:
        return {}, None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
        reason = (f"설정 파일을 읽지 못했다: {path} — {type(e).__name__}: {e}. "
                  f"키 이름은 환경변수와 같다(LLM_GATEWAY_URL·LLM_API_KEY·CHAT_MODEL)")
        log.explicit_fail(_LOG, "core.llm.config", reason)
        raise NotConfigured(reason) from e
    if not isinstance(data, dict):
        reason = f"설정 파일의 최상위가 객체가 아니다: {path} ({type(data).__name__})"
        log.explicit_fail(_LOG, "core.llm.config", reason)
        raise NotConfigured(reason)
    return data, path


def file_state():
    """설정 파일의 **자리와 권한**만. 값은 만들지 않는다 — 화면 캡처가 밖으로 나간다."""
    path = config_file()
    if not path:
        return None, None
    try:
        mode = os.stat(path).st_mode & 0o777
    except OSError:
        return path, None
    return path, ("그룹·타인이 읽을 수 있다(권한 %o) — chmod 600 을 권한다" % mode
                  if mode & 0o077 else None)


class _Unset:
    """「싣지 않는다」를 값으로 나타내는 자리 — `None`과 구분해야 한다.

    `None`은 **설정에 그렇게 적힌 것**이고(= 싣지 않는다), `UNSET`은 **아직 아무도
    정하지 않았다**는 뜻이다. 둘을 하나로 두면 「인자를 안 준 것」과 「인자로 끄라고
    한 것」이 같아져, 호출부가 설정을 이길 방법이 없어진다.
    """

    def __repr__(self):
        return "UNSET"


UNSET = _Unset()


def _temperature(raw):
    """`CHAT_TEMPERATURE` → 실을 값 또는 `UNSET`(키를 넣지 않는다).

    **기본이 「안 싣는다」인 이유**(사내 실측 2026-09-22): 새 모델 계열은
    `temperature`를 받지 않거나 기본값만 받아 **실으면 400**이다. 받는 모델은
    기본값으로 돌아간다 — 그래서 없는 쪽이 안전한 기본이고, 재현성이 필요한 사람이
    `0`을 적는다(재현성은 설정의 결과이지 코드의 약속이 아니다).

    숫자가 아닌 값은 **명시적 실패**다 — 조용히 무시하면 「적어 뒀는데 안 실리는」
    상태가 화면에 보이지 않는다.
    """
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return UNSET
    try:
        return float(raw)
    except (TypeError, ValueError):
        reason = (f"CHAT_TEMPERATURE가 숫자가 아니다: {raw!r} — 숫자를 적거나 "
                  f"키를 비운다(비우면 요청에 싣지 않는다)")
        log.explicit_fail(_LOG, "core.llm.config", reason)
        raise NotConfigured(reason)


#: 게이트웨이 설정의 키 — 환경변수와 설정 파일이 같은 이름을 쓴다(`config()` · 문맥 상한은
#: `core/llm/check.py`). 격리 환경(`isolated_env`)이 이 목록을 뺀다 — 키를 더하면 여기에도.
SIZE_KEYS = ("EMBED_BATCH", "EMBED_SAVE_EVERY", "IMAGE_MAX_EDGE", "IMAGE_QUALITY")  # 접속 · 모델에 매인 수(B185 ①) — 소문자 키 · 비우면 None
CONFIG_KEYS = ("LLM_GATEWAY_URL", "LLM_API_KEY", "CHAT_MODEL", "EMBED_MODEL", "EMBED_BACKEND",
               "EMBED_GATEWAY_URL", "CANDIDATE_NARROW", "CHAT_TEMPERATURE", "PROGRESS_EVERY",
               "LLM_TIMEOUT", "LLM_RETRY", "LLM_CONTEXT_TOKENS", "LLM_CONCURRENCY") + SIZE_KEYS + route.KEYS   # 지점별 모델 · 강도(B252 — `route.py`)


def config():
    """게이트웨이 설정 — 비어 있으면 그대로(여기서 채우지 않는다) · 환경변수 > 설정 파일 > 빈 값(회귀 · CI는 환경변수로 돈다) ·
    **파일을 여는 코드는 여기 하나**(§7.6-B-1 — 지점마다 열면 우선순위가 갈린다)."""
    f, _src = _from_file()

    def get(name, default=""):
        v = os.environ.get(name)
        if v is None or v == "":
            v = f.get(name, default)
        return default if v is None else v

    return {"url": str(get("LLM_GATEWAY_URL")).rstrip("/"),
            "key": str(get("LLM_API_KEY")),
            "model": str(get("CHAT_MODEL")),
            "embed_model": str(get("EMBED_MODEL")),
            # **임베딩은 두 갈래다**(B80 ③ · 사내 실측 2026-09-22): 게이트웨이 API와
            # **디스크의 로컬 모델 폴더**. 사내 임베딩 모델이 후자였고, 코드가 전자만
            # 알아서 폴더 경로를 모델 이름으로 삼아 POST하고 404를 받았다.
            "embed_backend": (str(get("EMBED_BACKEND", "gateway")).strip().lower()
                              or "gateway"),
            # 임베딩 주소는 채팅과 **다를 수 있다** — 없으면 채팅 base를 쓴다.
            "embed_url": str(get("EMBED_GATEWAY_URL")).rstrip("/") or str(get("LLM_GATEWAY_URL")).rstrip("/"),
            # **후보 좁히기는 선택이다**(B75 ①) — 임베딩이 없어도 인입은 선다.
            "narrow": str(get("CANDIDATE_NARROW", "auto")).strip().lower() or "auto",
            # **요청 파라미터의 손잡이**(B80 ①) — 비우면 payload에 키가 없다.
            "temperature": _temperature(get("CHAT_TEMPERATURE", None)),
            # **화면 보폭**(B81 ④) — LLM 설정은 아니지만 설정 파일을 여는 자리는
            # 여기 하나다(§7.6-B-1 수렴). 값 N개마다 진행 줄 · 기본 25.
            "progress_every": max(1, int(get("PROGRESS_EVERY", 25) or 25)),
            "timeout": float(get("LLM_TIMEOUT", 60)),
            "retry": int(get("LLM_RETRY", 2)),
            "concurrency": str(get("LLM_CONCURRENCY", "")),     # 동시 수(B247 ① — 읽고 거르는 자리는 `fanout.concurrency`)
            **{k.lower(): (int(get(k, None)) if get(k, None) not in (None, "") else None) for k in SIZE_KEYS}, **route.read(get)}

def require(point, *, need=("url", "model")):
    """실호출 직전의 관문 — 설정이 없으면 명시적 실패(어느 지점이 막혔는지 장부에도 · §7.4)."""
    cfg = config()
    missing = [k for k in need if not cfg.get(k)]
    if missing:
        env = {"url": "LLM_GATEWAY_URL", "model": "CHAT_MODEL",
               "embed_model": "EMBED_MODEL", "key": "LLM_API_KEY",
               "embed_url": "EMBED_GATEWAY_URL(또는 LLM_GATEWAY_URL)"}
        names = ", ".join(env.get(m, m) for m in missing)
        reason = (f"{point_label(point)} — 실호출 경로가 비어 있다: {names} 미설정. "
                  f"USE_MOCK=0에서는 조용히 mock으로 떨어지지 않는다 (문서 7 §7.6-B-4)")
        log.explicit_fail(_LOG, f"core.llm[{point}]", reason)
        raise NotConfigured(reason)
    return cfg


# ---------------------------------------------------------------- 호출
def _paths_root():
    """레포 루트 — **자리 소유자에게 묻는다**(B78). 함수 안 import로 순환을 피한다."""
    from core import paths
    return paths.ROOT


def prompts_dir():
    """지시문 자리 — **부를 때 묻는다**(B111 ① — 모듈 상수로 두면 이 모듈을 import하는 순간 자리 소유자가
    올라와 상태 루트가 정해진다: 격리(`isolate`)가 그보다 먼저여야 한다)."""
    return os.path.join(str(_paths_root()), "prompts")


_PROMPT_RE = re.compile(r"^\d+\.\d+_(?P<name>.+)\.md$")


def prompt_path(name):
    """`prompts/<칸ID>_<이름>.md` **하나**를 찾는다 (B63 ①).

    호출부는 **이름으로 부른다**(`prompt("interview")`) — 칸 ID가 붙거나 칸이 옮겨져도
    호출부가 따라 움직이지 않는다. 파일 이름이 칸 ID를 다는 이유는 반대쪽이다:
    **어느 칸의 지시문인지를 파일 목록이 답해야** 고칠 자리를 번호로 찾는다
    (`docs/구조도/00_칸_대장.md`).

    같은 이름이 두 파일에 있으면 **죽는다.** 조용히 첫 것을 고르면 어느 지시문이
    모델에 갔는지 화면이 답하지 못하고, 고친 파일이 안 쓰이는 상태가 보이지 않는다.
    """
    try:
        names = sorted(os.listdir(prompts_dir()))
    except OSError:
        names = []
    hits = [f for f in names
            if (m := _PROMPT_RE.match(f)) and m.group("name") == name]
    if len(hits) > 1:
        reason = f"지시문 이름이 겹친다: {name} → {hits} — 이름은 하나여야 한다(B63 ①)"
        log.explicit_fail(_LOG, f"core.llm.prompt[{name}]", reason)
        raise FileNotFoundError(reason)
    return os.path.join(prompts_dir(), hits[0]) if hits else None


def prompt(name):
    """지시문 템플릿을 **파일에서 읽는다** (문서 7 §7.6-B-5).

    *"프롬프트 템플릿은 파일이 정본이고 코드가 그것을 읽는다 — 버전 문자열을 코드에
    적어 두고 템플릿 파일을 읽지 않는 구조를 두지 않는다."* 판단·성능에 영향을 주는
    자산은 **코드 안에 박지 않고 자산별 지정 파일**로 둔다(§7.1 관리 자산의 원칙).

    파일이 없으면 **명시적 실패**다 — 조용히 기본 문안으로 떨어지면 그 호출은
    자산이 정하지 않은 지시로 돌고, 파일을 고쳐도 동작이 바뀌지 않는다.
    """
    p = prompt_path(name)
    if not p:
        log.explicit_fail(_LOG, f"core.llm.prompt[{name}]",
                          f"지시문 템플릿이 없다: {prompts_dir()}/<칸ID>_{name}.md "
                          f"— 파일이 정본이다(§7.6-B-5)")
        raise FileNotFoundError(f"지시문 템플릿 없음: <칸ID>_{name}.md")
    with open(p, encoding="utf-8") as f:
        from core.build.polarity import fill                 # 시스템 자리표(극성 값 — 골격 `AXIS_LABELS` · B203 ①)
        return fill(f.read())


def prompt_for(name, cfgs, key):
    """지시문 + **층 힌트**(B124 ③) — 층 config `prompts.<key>`(구조 `structure` · 추출 `extract` · 보강 `reinforce` · 판정
    `judge`)를 층마다 `## 층 어휘 — <층>` 절로 덧붙인다. **층 힌트를 받는 자리는 넷(구조 · 추출 · 보강 · 판정)** — 나머지 지시문은
    층 어휘 없이 쓴다(지시문 파일에 층 어휘 0 · 층의 말은 config — 문서 1 B9 · B192 ③). 힌트가 없는 층은 덧붙이지 않는다."""
    out = prompt(name)
    for lay, cfg in sorted((cfgs or {}).items()):
        hint = ((cfg or {}).get("prompts") or {}).get(key)
        if isinstance(hint, str) and hint.strip():
            out += f"\n\n## 층 어휘 — {lay}\n{hint.strip()}"
    return out


def has_prompt(name):
    """지시문 파일이 있는가 — **묻기만 하고 실패를 기록하지 않는다.**

    `prompt()`는 없으면 「명시적 실패」를 로그에 남긴다(그것이 호출 경로의 규율이다).
    연결 확인처럼 **있는지 물어보는 것이 목적인 자리**가 그 함수를 부르면, 정상
    경로가 ERROR 세 줄로 화면에 뜬다 — 실측으로 그랬고, 사내에서 그것은 고장으로
    읽힌다. 묻는 것과 쓰는 것을 가른다.
    """
    try:
        return prompt_path(name) is not None
    except FileNotFoundError:               # 이름이 겹친다 — 있다고 답하지 않는다
        return False


def prompt_version(name):
    """그 템플릿의 판본 — 머리말 `version:` 줄이 정본이다."""
    for line in prompt(name).splitlines()[:10]:
        if line.startswith("version:"):
            return line.split(":", 1)[1].strip()
    log.explicit_fail(_LOG, f"core.llm.prompt_version[{name}]",
                      f"{name}.md 머리말에 version: 줄이 없다")
    raise ValueError(f"{name}.md: 머리말 version: 줄이 없다")


def prompt_text_hash(name):
    """그 지시문의 **문면 해시**(파일 전문 · 앞 12자) — 기록만 한다(재사용 열쇠는 판이다 · B135 ③)."""
    import hashlib
    return hashlib.sha256(prompt(name).encode("utf-8")).hexdigest()[:12]


def prompt_stamp(name):
    """답 · 보존분에 함께 적는 지시문 표지 `{prompt, prompt_version, prompt_text}` — 판은 지시문 이름과 함께 적는다
    (판 접두가 겹쳐도 섞이지 않게 · B135 ③)."""
    return {"prompt": name, "prompt_version": prompt_version(name), "prompt_text": prompt_text_hash(name)}


#: 이 프로세스에서 「서술만 바뀜」을 이미 말한 지시문(한 번만 말한다)
_DRIFT_SAID = set()


def prompt_drift(name, rec):
    """**판은 그대로인데 문면이 다르다**(B135 ③ — 사람이 판을 올리지 않았다 → 재호출 0) — 그 사실을 화면 한 줄로(지시문마다 한 번) ·
    참이면 True. 문면 해시가 없는 옛 기록 · 판이 다른 기록은 말하지 않는다(판이 다르면 재사용하지 않는다)."""
    rec = rec or {}
    if not rec.get("prompt_text") or rec.get("prompt_version") != prompt_version(name):
        return False
    if rec["prompt_text"] == prompt_text_hash(name):
        return False
    if name not in _DRIFT_SAID:
        _DRIFT_SAID.add(name)
        print(f"   지시문 서술만 바뀜 — {os.path.basename(prompt_path(name) or name)} 판 {rec['prompt_version']} 그대로 · 재호출 없음")
        _LOG.info("지시문 서술만 바뀜 — %s 판 %s · 문면 %s → %s", name, rec["prompt_version"], rec["prompt_text"],
                  prompt_text_hash(name))
    return True


# 세션 누계 — `register generate`가 끝에 한 줄로 보고한다. **프로세스 수명 동안만**
# 산다: 파일로 남기면 «측정»이 아니라 «장부»가 되고, 그것은 이 파일의 일이 아니다.
USAGE = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
         "total_tokens": 0, "truncated": 0}


def usage_total():
    """세션 누계 스냅샷. 호출부가 화면에 한 줄로 낸다."""
    return dict(USAGE)


#: **지금 다루는 문서**(B99 ③) — 사용량 줄이 읽는 한 자리다. 호출부마다 넘기지 않는다 —
#: 문서 머리줄을 내는 자리(`cli/_entry.doc_header`)가 채우고, 렌즈는 추출이 채운다.
DOC = {"doc_id": None, "lens": None}
#: 지점 × 문서별 누계 — `{(지점, doc_id): {calls, prompt, completion, max}}`(실행 끝 줄 · 결과표).
USAGE_BY = {}


def set_doc(doc_id=None, lens=None):
    DOC.update(doc_id=doc_id, lens=lens)


def set_lens(lens):
    DOC["lens"] = lens


def usage_by(doc_id=None):
    """지점별 합계 — `{지점: {calls, prompt, completion, max}}`. `doc_id`를 주면 그 문서만."""
    out = {}
    for (pt, did), v in USAGE_BY.items():
        if doc_id is not None and did != doc_id:
            continue
        o = out.setdefault(pt, {"calls": 0, "prompt": 0, "completion": 0, "max": 0})
        for k in ("calls", "prompt", "completion"):
            o[k] += v[k]
        o["max"] = max(o["max"], v["max"])
    return out


#: **갈래 이름**(B139 ⑤ — 끝 표의 줄) — 태그 · 지점의 짧은 이름 · 한 지점 안에서 갈리는 호출(⑪ — 산문 구조 · 목차 노드화 · 덱)은
#: 태그가 가른다
BRANCHES = {"extract": "추출", "judge": "판정", "embed": "임베딩", "image_summary": "그림 요약", "generate": "생성", "interview": "문답", "column_map": "대응 제안",
            "link": "질의 링킹", "struct_map": "구조 지도", "answer": "답변", "coord_tag": "좌표 태깅", "sheet_role": "시트 역할",
            "outline": "목차 노드화", "structure": "산문 구조", "deck": "덱", "reading": "쪽 판독", "interpret": "쪽 해석", "reinforce": "보강", "chat": "사전 점검", "judge_batch": "묶음 판정"}
#: 갈래 × 문서별 누계 — `{(갈래, 지점, doc_id): {calls, prompt, completion}}`(`_account`가 `USAGE_BY`와 같은 자리에서 센다)
USAGE_BRANCH = {}


def usage_table(doc_id=None, docs=None):
    """**끝 표**(B139 ⑤) — `[{갈래, 지점, calls, prompt, completion, 몫}]` 입력+출력이 큰 차례 · 몫 = 그 갈래의 입력+출력 ÷ 전체(%) ·
    `doc_id`면 그 문서 · `docs`면 그 문서들 · 둘 다 없으면 이 프로세스 전부 — 갈래 합 = `usage_by` 합(같은 `_account`가 센다)."""
    rows = {}
    for (br, pt, did), v in USAGE_BRANCH.items():
        if (doc_id is not None and did != doc_id) or (docs is not None and did not in docs):
            continue
        o = rows.setdefault((br, pt), {"갈래": br, "지점": pt, "calls": 0, "prompt": 0, "completion": 0, "secs": 0.0})
        o.update({k: o[k] + v[k] for k in ("calls", "prompt", "completion", "secs")})
    tot = sum(o["prompt"] + o["completion"] for o in rows.values())
    for o in rows.values():
        o["몫"] = round(100.0 * (o["prompt"] + o["completion"]) / tot, 1) if tot else None
    return sorted(rows.values(), key=lambda o: (-(o["prompt"] + o["completion"]), -o["calls"], o["갈래"]))


#: 누계 잠금(B247 ① — 동시 호출 · 호출별 사용량은 `fanout.metered`) · 스레드마다 마지막 전송의 벽시계(`_post` — B249 ②)
_LOCK, _T = threading.Lock(), threading.local()


def _account(point, raw, quiet=False, secs=None, tail=""):
    with _LOCK:
        _account_locked(point, raw, quiet, getattr(_T, "last", 0.0) if secs is None else secs, tail)


def _account_locked(point, raw, quiet, secs, tail=""):
    """응답 1건의 사용량을 누계에 더하고 로그로 남긴다.

    **게이트웨이가 `usage`를 안 주면 조용히 넘어간다** — OpenAI 호환이라도 필드가
    선택인 구현이 있다. 다만 `calls`는 언제나 센다: 「몇 번 불렀나」는 usage 없이도
    알 수 있고, ⑥의 「몇천 회 호출」 문제에서 그 수가 판단 재료다. 갈래(`USAGE_BRANCH` — B139 ⑤)도 여기서 센다 ·
    `quiet`면 호출마다의 로그 줄을 내지 않는다(임베딩 — 건수가 많다 · 끝 표가 합을 낸다) · `secs`는 호출 하나의 벽시계(B249 ②).
    """
    USAGE["calls"] += 1
    fanout.count("calls", 1)
    u = (raw or {}).get("usage") if isinstance(raw, dict) else None
    fin = None
    try:
        fin = raw["choices"][0].get("finish_reason")
    except (KeyError, IndexError, TypeError):
        pass
    if isinstance(u, dict):
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            v = u.get(k)
            if isinstance(v, (int, float)):
                USAGE[k] += int(v)
                fanout.count(k, int(v))
    if fin == "length":
        USAGE["truncated"] += 1
    pl = point_label(point)
    b = USAGE_BY.setdefault((pl, DOC["doc_id"]), {"calls": 0, "prompt": 0, "completion": 0,
                                                  "max": 0, "secs": 0.0})
    b["calls"] += 1
    b["secs"] += secs
    if isinstance(u, dict):
        b["prompt"] += int(u.get("prompt_tokens") or 0)
        b["completion"] += int(u.get("completion_tokens") or 0)
        b["max"] = max(b["max"], int(u.get("total_tokens") or 0))
    br = USAGE_BRANCH.setdefault((BRANCHES.get(point, pl), pl, DOC["doc_id"]),
                                 {"calls": 0, "prompt": 0, "completion": 0, "secs": 0.0})
    br["calls"] += 1
    br["secs"] += secs
    if isinstance(u, dict):
        br["prompt"] += int(u.get("prompt_tokens") or 0)
        br["completion"] += int(u.get("completion_tokens") or 0)
    if quiet:
        return
    where = (f"문서 {DOC['doc_id']}" + (f" · 렌즈 {DOC['lens']}" if DOC["lens"] else "")
             if DOC["doc_id"] else "문서 없음")
    log.llm_usage(_LOG, pl, u if isinstance(u, dict) else None, fin, where=where, secs=secs, tail=tail)


ERR_BODY_MAX = 1200          # 오류 본문 보존 상한 — 로그가 본문으로 덮이지 않게
LAST_ERROR = {}              # 마지막 실패의 재료 — 호출부가 파일로 떨군다(B44)


class GatewayError(RuntimeError):
    """게이트웨이가 **이유를 말한** 실패 — 상태 코드와 본문을 지닌다."""

    def __init__(self, status, body, url):
        self.status, self.body, self.url = status, body, url
        # **어느 주소를 쳤는지 말한다**(B80 ③ — 주소가 안 보이면 사람이 설정을 못 고친다 · 임베딩 base가 따로일 때 M9)
        super().__init__(f"HTTP {status} — POST {url} — {body}")


def _post(url, payload, key, timeout):
    """게이트웨이 HTTP 1회(표준 urllib — 외부 의존 0) · **오류 본문을 버리지 않는다**(B44 — 4xx 본문이 게이트웨이가 적은 이유다) ·
    인증 헤더 · 키는 남기지 않는다."""
    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=body_bytes,
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {key}"} if key else {})},
        method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = "(본문을 읽지 못했다)"
        body = body[:ERR_BODY_MAX] + ("…(잘림)" if len(body) > ERR_BODY_MAX else "")
        LAST_ERROR.clear()
        LAST_ERROR.update({"status": e.code, "url": url,
                           "요청_바이트": len(body_bytes),
                           "응답_본문": body,
                           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        _LOG.error("게이트웨이 HTTP %s — %s", e.code, body)
        raise GatewayError(e.code, body, url) from e
    finally:
        _T.last = time.perf_counter() - t0          # 이 스레드의 마지막 전송 — `_account`가 시간을 따로 받지 않으면 이것(임베딩)


def strict_issues(s, path="()"):
    """**구조화 출력 엄격 규칙 검사 한 자리**(B200 ⓪ — `strict: True`: 객체마다 `additionalProperties: false` · `required` = 칸 전부 ·
    비워도 되는 칸은 `["string", "null"]`) — 위반 경로 목록(없으면 []). 보내기 전(`_payload`)과 시험이 같은 함수다."""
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


class SchemaError(RuntimeError):
    """보내기 전에 잡은 schema 결함(엄격 규칙 위반 — 게이트웨이의 400 대신 어느 지점 · 어느 칸인지)."""

    def __init__(self, point, issues):
        self.point, self.issues, self.status = point, list(issues), 0
        super().__init__(f"[결함] schema 엄격 규칙 위반 — {point} · " + " · ".join(self.issues[:5]))


def _payload(cfg, messages, *, model=None, json_schema=None, temperature=UNSET, point="chat"):
    """**게이트웨이 요청을 조립하는 유일한 자리**(B80 ① · `chat` · `llm-check`가 같은 함수 — 두 자리면 「점검 통과 · 인입 400」) ·
    `temperature`는 인자 > 설정 > 없음 · **구조화 출력은 엄격 규칙을 보내기 전에 잰다**(`strict_issues` — 어기면 `SchemaError` · B200 ⓪)."""
    out = {"model": model or route.model(cfg, point), "messages": messages, **route.extra(cfg, point)}   # 지점별 모델 · 강도(B252)
    t = cfg.get("temperature", UNSET) if temperature is UNSET else temperature
    if not (t is UNSET or t is None):
        out["temperature"] = t
    if json_schema:
        bad = strict_issues(json_schema)
        if bad:
            raise SchemaError(point, bad)
        out["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": json_schema, "strict": True}}
    return out


def temperature_line(cfg=None):
    """화면 한 조각 — 「지금 무엇을 싣는가」. `llm-check` ①이 이것을 낸다."""
    c = cfg or config()
    t = c.get("temperature", UNSET)
    return "안 싣는다(모델 기본)" if t is UNSET or t is None else f"{t}"


def chat(messages, *, model=None, json_schema=None, point="chat", temperature=UNSET):
    """모델 호출 + JSON 파싱 + 재시도. **돌려주는 것은 dict다.**

    **`content`는 문자열이거나 리스트다**(B53). 리스트면 OpenAI 호환 멀티모달
    (`[{"type":"text",…},{"type":"image_url","image_url":{"url":"data:…;base64,…"}}]`)을
    **그대로** 전송한다 — 이 함수는 형태를 짜지 않는다. ④가 참조 문자열만 보내던
    결함(개정대장 §AJ)은 여기가 문자열만 받아서가 아니라 부르는 쪽이 그림을
    안 실어서였다: 통로는 여기에 두고 무엇을 실을지는 지점이 정한다.

    `json_schema`를 주면 구조화 출력을 요청하고 **파싱까지 여기서 한다**(지점마다 다른 관용도 0 · §7.6-B-3).
    재시도는 **전송·파싱 실패에만** — 규칙을 어긴 내용은 하류의 게이트·큐가 처리한다(§7.3-4).
    """
    cfg = require(point)
    payload = _payload(cfg, messages, model=model, json_schema=json_schema,
                       temperature=temperature, point=point)
    last, t0 = None, time.perf_counter()
    for attempt in range(cfg["retry"] + 1):
        try:
            raw = _post(f"{cfg['url']}/chat/completions", payload,
                        cfg["key"], cfg["timeout"])
            _account(point, raw, secs=time.perf_counter() - t0, tail=route.tail(cfg, payload))    # 파싱 전에 센다 — 잘린 응답도 사용량 · 시간은 재시도 포함
            text = raw["choices"][0]["message"]["content"]
            return json.loads(text) if json_schema else {"text": text}
        except GatewayError as e:
            # **4xx는 재시도로 낫지 않는다** — 같은 요청을 세 번 보내 같은 400을
            # 받고 그 사이 화면은 「재시도 중」만 말한다. 즉시 올린다(강도를 실었으면 비우는 한 줄 — B252).
            raise route.hint(e, cfg, point, payload)
        except (urllib.error.URLError, KeyError, IndexError,
                json.JSONDecodeError, TimeoutError) as e:
            last = e
            _LOG.warning("LLM %s 시도 %d/%d 실패 — %s: %s",
                         point_label(point), attempt + 1,
                         cfg["retry"] + 1, type(e).__name__, e)
            if attempt < cfg["retry"]:
                # **재시도 중임이 화면에 보여야 한다**(⑥-5) — 로그 레벨이 낮으면
                # 사람은 «멈췄다»고 읽는다. 실측: 게이트웨이 무응답에서 사용자가
                # 타임아웃×재시도×건수를 말없이 기다렸다.
                print(f"   ⏳ 재시도 {attempt + 2}/{cfg['retry'] + 1} — "
                      f"{point_label(point)}: {type(e).__name__}", flush=True)
                time.sleep(2 ** attempt)
    reason = f"{point_label(point)} — 재시도 소진: {type(last).__name__}: {last}"
    log.explicit_fail(_LOG, f"core.llm[{point}]", reason)
    raise RuntimeError(reason)


def ask(point, prompt_name, data, schema, *, mock=None):
    """**지시문 + JSON 입력 → 구조화 답** 한 자리(골격 칸 판단 · 사람 말 · 동의어 검토) — mock이면 `mock()`."""
    if mock is not None and use_mock():
        return mock()
    return chat([{"role": "system", "content": prompt(prompt_name)},
                 {"role": "user", "content": json.dumps(data, ensure_ascii=False)}], json_schema=schema, point=point)


# 1×1 투명 PNG — `llm-check` ⑦의 왕복 시험에만 쓴다(가장 작은 실제 이미지).
_PING_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def _data_uri(blob, mime):
    return f"data:{mime or 'image/png'};base64,{base64.b64encode(blob).decode()}"


def _image_part(blob, where=""):
    from core.state.captures import fit          # 이름표는 바이트로 · 못 보내는 형식은 None(그 그림만 빠진다)
    data, mm = fit(blob, f"{where or '—'} · {DOC.get('doc_id') or '—'}")
    return {"type": "image_url", "image_url": {"url": _data_uri(data, mm)}} if data else None
