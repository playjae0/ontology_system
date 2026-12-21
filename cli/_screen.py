# -*- coding: utf-8 -*-
"""칸 0.3 — 화면 공용: **색은 값의 결과 하나**(B176) · 전역 화면 플래그 · 색 벗기기 (B81 ③).

사내 실측(2026-09-22): 인입 화면의 글자가 다 같아서 **판단이 갈린 자리가 안 보였다**(NEW·
불확실·orphan·실패). 색은 장식이 아니라 **판단이 갈린 자리를 눈에 넣는 장치**다 —
그래서 「전부 예쁘게」가 아니라 **값의 결과에만** 칠한다(사용자 확정 · 색은 값의 결과 하나 — B176).

**켜지는 조건 셋**(하나라도 아니면 끈다): 표준출력이 터미널이다 · `NO_COLOR`
환경변수가 없다 · `--no-color`를 주지 않았다. 파이프·리다이렉트·로그 파일에는
ESC가 한 바이트도 나가지 않는다 — 문면 검사·어서션·상태 거부 스캐너가 문자열을
그대로 읽어야 하기 때문이다(색이 문면을 바꾸지 않는다).

표준 라이브러리만 쓴다(ANSI 문자열 — 코어 필수 외부 의존 0).
"""
from __future__ import annotations

import os
import re
import sys
import threading as _threading
import time as _time
import unicodedata

from cli import _io as _chan                  # 판단 통로(B255) — 이 모듈의 `_io`(토큰 표기)와 이름이 겹쳐 별칭

#: ANSI 조각 — 이름으로만 쓰고 숫자는 여기 한 자리에 둔다.
_C = {"reset": "\033[0m", "bold": "\033[1m", "reverse": "\033[7m",
      "red": "\033[31m", "yellow": "\033[33m", "green": "\033[32m",
      "cyan": "\033[36m", "magenta": "\033[35m", "dim": "\033[2m"}

#: 표시 칸이 이 값이면 그 행의 보류 사유(대장 `hold` · 사유 표 — `result.hold_reason` · 없으면 큐 종류)
HOLD_MARK = "보류 사유"
#: 새로 생김 중 검토 큐에 든 값의 표시 — 좌표 줄이 「새로 b(검토 c)」로 센다
REVIEW = "검토"
#: **판정 결과 표**(B176 — 사용자 확정 2026-11-03) — 대장 verdict → (그 값이 그래프에서 어떻게 됐나, 색, 표시). 색은 판정
#: 이름이 아니라 **결과 하나**를 말한다: 붙음 초록 · 새로 생김 노랑 · 그래프에 없음 빨강 · 노드 아님 흐리게 · 결과 없음은 칠하지
#: 않는다. 대장 `VERDICTS` 전부가 여기 있다(시험이 잡는다) · 읽는 손은 `outcome` 하나.
OUTCOME = {
    "anchor": ("붙음", "green", None), "match": ("붙음", "green", None), "attached": ("붙음", "green", None),
    "lowres": ("붙음", "green", "저해상도"),                  # 좌표가 상위 공정에만 — 그래도 그래프에 붙었다
    "new": ("새로 생김", "yellow", None),
    "uncertain": ("새로 생김", "yellow", REVIEW),             # 새 노드를 만들고 검토 큐(uncertain_match)
    "orphan": ("그래프에 없음", "red", HOLD_MARK), "gate_reject": ("그래프에 없음", "red", HOLD_MARK),
    "mention": ("노드 아님", "dim", "관련 링크"),             # 다른 공정 언급(B113 ①)
    "blank": (None, None, None), "pending": (None, None, None)}

#: **결과 색 표** — verdict·사건 이름 → 색. 목록에 없는 것은 **칠하지 않는다** · 판정 이름의 색은 위 결과 표에서 온다(B176).
KINDS = {
    **{v: (c,) for v, (_r, c, _m) in OUTCOME.items() if c},
    "fail": ("red", "bold"),                 # [FAIL] · [결함] · 실패 —
    "banner": ("reverse",),                  # 중간·끝 요약 한 줄
    "dim": ("dim",),
    # ── 세 층(B98 ⑤ · 사용자 확정 2026-10-02) — **빨강·노랑은 위의 결과 색 전용**이다
    "head": ("cyan", "bold"),                # 구조 — 단계 머리·예고 줄·관문 머리·표 머리글
    "prog": ("cyan",),                       # 구조 — 진행 머리말([추출 i/m] · [좌표 태깅] · [판정])
    "beat": ("magenta",),                    # 박자 — LLM 사용 시작 · 30초 누적
    "aux": ("dim",),                         # 보조 — 위치 · 토큰 수 · 개체 0 청크
    # 표 등록 한 화면(B265) — 막음 · 확인 · 참고
    "막음": ("red", "bold"),
    "확인": ("yellow",),
    "참고": ("dim",),
}

_ANSI_RE = re.compile(r"\033\[[0-9;]*m")

#: `--no-color`를 본 적이 있는가 — 진입점이 `take_flags()`로 정한다.
_OFF = False
#: `-v`를 본 적이 있는가 — 로깅 레벨과 값 줄의 상세를 함께 가른다.
VERBOSE = False


def interactive():
    """사람이 답할 수 있는가(표준입력이 터미널 · 또는 json 통로 — B255) — 아니면 묻지 않고 판단과 다음 줄로 멈추는 자리가 쓴다(B219 ①).
    **`isatty`를 보는 한 자리**다(B255 — 자리마다 직접 보면 json 통로에서 그 자리가 조용히 묻지 않고 지나간다)."""
    return _chan.on() or stream_tty(sys.stdin)


def tty_out():
    """화면이 터미널인가(줄 자르기 · 덮어쓰기 진행 줄) — 묻는가와 다른 물음이다(json 통로의 표준 출력은 관이다)."""
    return stream_tty(sys.stdout)


def stream_tty(stream):
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False


def fd_tty(fd):
    return os.isatty(fd)


def stage(part, step, **kw):
    """진행 이벤트 `stage`(B255 — json 통로일 때만 · 화면 줄은 그대로) — 인입 · 등록 단계 머리가 부른다."""
    _chan.event("stage", 구간=part, 단계=step, **{**_chan.CTX, **{k: v for k, v in kw.items() if v is not None}})


def need(site, step=None, **kw):
    """묻는 자리의 need 머리(B255) — `answer(…, need=_screen.need("ingest.go.step", "선택"))`."""
    return _chan.at(site, step, **kw)


def enabled(stream=None):
    """색을 켜는가 — 셋 다 참일 때만."""
    if _OFF or os.environ.get("NO_COLOR"):
        return False
    s = stream or sys.stdout
    try:
        return bool(s.isatty())
    except (AttributeError, ValueError):
        return False


def paint(text, kind=None, *, stream=None):
    """`kind`가 결과 색 표에 있고 색이 켜져 있으면 칠한다 — 아니면 **그대로**."""
    parts = KINDS.get(kind or "")
    if not parts or not enabled(stream):
        return text
    return "".join(_C[p] for p in parts) + text + _C["reset"]


def outcome(row):
    """대장 행 하나 → `(결과, 색 이름, 표시)` — **색 판단은 이 함수 하나**다(인입 값 줄 · 그룹 끝 좌표 줄 · `show report` 좌표
    표 · `--rows` — B176). 새 판정 0 — 이미 적힌 `verdict` · `hold` · `queue_kind`를 읽는다. 값 행의 `pending`은 좌표 미해소로
    만들지 않은 값이라 그래프에 없음이다(보류 사유 표와 같은 결 · D-260) · 표 밖 판정은 결과 없음(칠하지 않는다)."""
    v = row.get("verdict")
    if v == "pending" and row.get("role") == "entity":
        v = "orphan"
    res, color, mark = OUTCOME.get(v, (None, None, None))
    if mark == HOLD_MARK:
        from core.build.result import hold_reason
        mark = hold_reason(row) or row.get("queue_kind")
    return res, (v if color else None), mark


def banner(text, *, stream=None):
    """중간·끝 요약 한 줄 — 배경 반전으로 눈에 띄게(사용자 확정)."""
    return paint(text, "banner", stream=stream)


def strip_ansi(text):
    """색을 벗긴 문자열 — **어서션·문면 검사는 이것을 거쳐 잰다.**"""
    return _ANSI_RE.sub("", text or "")


def take_flags(argv):
    """전역 화면 플래그를 **떼어내고** 돌려준다 — `(argv, {verbose, no_color})`.

    떼어내는 이유는 B75의 `--allow-mock`과 같다: 남으면 그것이 표본 경로나 질문
    문장으로 흘러 들어간다. 자리는 진입점 하나다(`run.py` · `python -m cli.*`).
    """
    global _OFF, VERBOSE
    out, opts = [], {"verbose": False, "no_color": False}
    for a in _chan.take(list(argv)):              # `--io <모드>` · json이면 `--by <이름>`(B255)
        if a in ("-v", "--verbose"):
            opts["verbose"] = True
        elif a == "--no-color":
            opts["no_color"] = True
        else:
            out.append(a)
    _OFF = _OFF or opts["no_color"]
    VERBOSE = VERBOSE or opts["verbose"]
    return out, opts


# ── 표의 폭 — 한글은 두 칸이다 (자리 하나 · B83 ②) ──────────────────────────
def w(text):
    """동아시아 폭 — 한글은 두 칸이다. 표가 어긋나면 눈 검수가 느려진다."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1
               for c in str(text))


def pad(text, n):
    return str(text) + " " * max(1, n - w(text))


def cut(text, n):
    out = ""
    for c in str(text):
        if w(out) + w(c) > n:
            return out + "…"
        out += c
    return out


def cut_mid(text, n):
    """**가운데를 줄인다**(B202 ⑤) — 폭 `n` 안에 앞 · 끝이 남고 사이에 `…`(동아시아 폭) · 넘치지 않으면 그대로."""
    t = str(text)
    if w(t) <= n:
        return t
    room = max(0, n - 1)
    head, tail = "", ""
    for c in t:
        if w(head) + w(c) > (room + 1) // 2:
            break
        head += c
    for c in reversed(t[len(head):]):
        if w(head) + w(tail) + w(c) > room:
            break
        tail = c + tail
    return head + "…" + tail


def tokens(u, since=None):
    """**토큰 표기 한 함수**(B98 ③) — `토큰 T(입력 I · 출력 O)`.

    `u`·`since`는 `gateway.usage_total()` 모양(또는 같은 키의 차이). 게이트웨이가 입력·출력을
    주지 않으면(둘 다 0 · 합 > 0) 그 사실을 말한다 — 0을 「없었다」로 읽지 않게.
    """
    b = since or {}

    def d(k):
        return int((u or {}).get(k, 0) or 0) - int(b.get(k, 0) or 0)
    t, i, o = d("total_tokens"), d("prompt_tokens"), d("completion_tokens")
    if t and not (i or o):
        return f"토큰 {t:,}(입출력 구분 없음 — 게이트웨이 미제공)"
    return f"토큰 {t:,}(입력 {i:,} · 출력 {o:,})"


def _io(u, b=None):
    """`호출 a · 입력 b · 출력 c` — 게이트웨이가 입력 · 출력을 주지 않으면(합만) 그 문면(`tokens`)."""
    b = b or {}

    def d(k):
        return int((u or {}).get(k, 0) or 0) - int(b.get(k, 0) or 0)
    if d("total_tokens") and not (d("prompt_tokens") or d("completion_tokens")):
        return f"호출 {d('calls'):,} · {tokens(u, b)}"
    return f"호출 {d('calls'):,} · 입력 {d('prompt_tokens'):,} · 출력 {d('completion_tokens'):,}"


def usage_pair(since=None, what="이 단계"):
    """**사용량 두 마디**(B139 ⑤) — `이 단계 호출 a · 입력 b · 출력 c / 누계 호출 A · 입력 B · 출력 C` · 단계 끝 줄 · 문서 끝 줄 ·
    명령 끝 줄이 이 함수 하나다(`what`만 다르다 — 이 단계 · 이 문서 · 이 배치) · `since`가 없으면 누계만 · 누계는 이 실행(프로세스) 전부."""
    from core.llm import gateway
    u = gateway.usage_total()
    return (f"{what} {_io(u, since)} / " if since is not None else "") + f"누계 {_io(u)}"


#: **진행 사건**(B223 ①)의 단계마다 세는 단위 — 사건 `{단계, 때(예고 · 진행 · 끝), i, n, 호출, 재사용, 새?, 실패?, 덧?, 라벨?}`
UNIT = {"판독": "쪽", "그림 요약": "장", "캡처": "쪽", "구조": "시트", "덱": "슬라이드", "추출": "청크", "판정": "값", "묶음 판정": "묶음", "좌표 태깅": "표기"}




def event_line(ev, t0=None, u0=None):
    """**진행 사건 한 줄**(B223 ① — 판독 · 그림 요약 · 캡처 · 구조 · 덱 · 추출 · 판정 · 좌표 태깅이 이 함수 하나) — 예고는 머리 줄 ·
    진행은 `i/n단위 · 호출 · 재사용 · 누계 토큰 · 걸린 시간` · 끝은 `n단위 · 호출 · 실패 · 토큰 +(단계) · 걸린 시간`."""
    import time
    from core.llm import gateway
    s, w, n, unit = ev["단계"], ev["때"], ev.get("n"), UNIT.get(ev["단계"], "")
    lab = f" {ev['라벨']}" if ev.get("라벨") else ""
    size = f"{n:,}{unit}" if isinstance(n, int) else "?"
    cnt = [f"{k} {ev[k]:,}" for k in ("새", "호출", "재사용", "실패") if isinstance(ev.get(k), int)] + list(ev.get("덧") or [])
    secs = int(time.monotonic() - t0) if t0 is not None else None
    took = ([f"{secs // 60}분 {secs % 60}초" if secs >= 60 else f"{secs}초"] if secs is not None else [])
    if w == "예고":
        return f"■ {s} 예고{lab} — " + " · ".join([size] + cnt)
    u = gateway.usage_total()
    if w == "끝":
        return f"   {s} 끝{lab} — " + " · ".join([size] + cnt + [tokens(u, u0).replace("토큰 ", "토큰 +", 1)] + took)
    return f"   {s}{lab} {ev.get('i', 0):,}/{size} · " + " · ".join(cnt + [f"누계 {tokens(u)}"] + took)


def events(stride=None, label=None):
    """**진행 사건의 렌더러**(B223 ① — 내는 쪽은 이 함수가 돌려준 콜백만 부른다) — 예고 · 끝은 늘 · 진행은 처음 · 보폭(`progress_every`) ·
    끝 · 단계마다 시작 시각 · 토큰을 들고 끝 줄의 차이를 낸다 · 줄은 늘 새 줄(파이프 · 로그에 남는다)."""
    import time
    from core.llm import gateway
    step = max(1, int(stride or gateway.config().get("progress_every") or 25))
    start = {}

    def sink(ev):
        ev = {**({"라벨": label} if label and not ev.get("라벨") else {}), **ev}
        if ev["때"] == "예고" or ev["단계"] not in start:
            start[ev["단계"]] = (time.monotonic(), gateway.usage_total())
        i, n = ev.get("i") or 0, ev.get("n")
        if ev["때"] == "진행" and not (i == 1 or i == n or i % step == 0 or isinstance(n, int) and n <= 10):
            return
        text = event_line(ev, *start[ev["단계"]])
        say(text, "head") if ev["때"] == "예고" else inline(text, "prog")
    return sink


def usage_line(since=None, what="이 단계"):
    """**LLM 사용량 한 줄** — LLM을 부를 수 있는 사용자 명령의 끝 줄 문구는 이 함수 하나다(B96 ③ · B139 ⑤ — 이 단계 · 누계).

    `since`는 그 단계 시작점의 `gateway.usage_total()` — 그 차이와 누계를 함께(없으면 누계만).
    mock이면 0이다. 수는 게이트웨이 누계 그대로(화면이 제 계산을 하지 않는다).
    """
    from core.llm import gateway
    u, b = gateway.usage_total(), since or {}
    cut_ = int(u.get("truncated", 0)) - int(b.get("truncated", 0))
    _chan.event("usage", what=what, total={k: u.get(k, 0) for k in ("calls", "prompt", "completion")},
              since={k: u.get(k, 0) - b.get(k, 0) for k in ("calls", "prompt", "completion")} if since else None)
    return f"LLM 사용량 — {usage_pair(since, what)}" + (f" · **응답 잘림 {cut_}회**" if cut_ else "")


#: 끝 표를 이 실행에서 낸 적이 있나 — 명령 끝(`cli/_entry`)은 문서 · 배치 끝 표가 없었던 명령에만 표를 낸다(겹치지 않게 · B139 ⑤)
TABLE_SHOWN = {"done": False}


def _pt(point):
    """지점 표기 — 원문자 번호(①~⑫)가 있으면 그것만(표의 칸)."""
    return point[:1] if point[:1] in "①②③④⑤⑥⑦⑧⑨⑩⑪⑫" else point


def usage_cells(rows):
    """끝 표의 칸 — `[[갈래, 지점, 호출, 입력, 출력, 시간(초), 몫]]` + 합계 줄(재료는 `gateway.usage_table` 그대로 · 화면과 md가 같은
    함수 · 시간은 호출마다 벽시계의 합 — B249 ②)."""
    out = [[o["갈래"], _pt(o["지점"]), f"{o['calls']:,}", f"{o['prompt']:,}", f"{o['completion']:,}", f"{o.get('secs', 0):.1f}",
            "-" if o.get("몫") is None else f"{o['몫']:.1f}%"] for o in rows]
    tot = [sum(o.get(k, 0) for o in rows) for k in ("calls", "prompt", "completion", "secs")]
    return out + [["합계", "", f"{tot[0]:,}", f"{tot[1]:,}", f"{tot[2]:,}", f"{tot[3]:.1f}",
                   "100%" if any(o.get("몫") for o in rows) else "-"]]


USAGE_HEADS = ("갈래", "지점", "호출", "입력", "출력", "시간(초)", "몫")
#: 끝 표 아래 한 줄(B249 ② — 화면 · md)
USAGE_NOTE = "동시 호출이면 지점 합이 경과보다 클 수 있다"


def usage_table_lines(rows, title="LLM 끝 표"):
    """**끝 표**(B139 ⑤ — 문서 끝 · 배치 끝 · 명령 끝 · `show report`) — 갈래 · 지점 · 호출 · 입력 · 출력 · 몫 · 합계 줄 · 없으면 빈 목록."""
    if not rows:
        return []
    TABLE_SHOWN["done"] = True
    cells = [list(USAGE_HEADS)] + usage_cells(rows)
    width = [max(w(r[i]) for r in cells) for i in range(len(USAGE_HEADS))]
    out = [f"   {title} — 갈래마다 게이트웨이 누계 그대로(몫 = 입력+출력)"]
    for r in cells:
        out.append("     " + "".join(pad(c, width[i] + 2) if i < 2 else " " * (width[i] - w(c)) + c + "  "
                                     for i, c in enumerate(r)).rstrip())
    return out + [f"     {USAGE_NOTE}"]


def branch_line(name, doc_id=None):
    """한 갈래의 한 줄(B139 ⑤ — 덱 표처럼 갈래 하나가 그 단계인 자리) — `덱 — 호출 a · 입력 b · 출력 c / 누계 …` · 재료는 끝 표 그대로."""
    from core.llm import gateway
    o = next((x for x in gateway.usage_table(doc_id) if x["갈래"] == name), None)
    mine = f"호출 {o['calls']:,} · 입력 {o['prompt']:,} · 출력 {o['completion']:,}" if o else "호출 0"
    return f"LLM {name} — {mine} / {usage_pair()}"


# ── 시간 기준 누적 줄 (B97 ②) ───────────────────────────────────────────────
#: 누적 줄 간격(초). 시험은 줄여서 잰다 — 사내 조정 손잡이가 아니다(화면 박자).
TICK_SECONDS = 30.0
#: 사람에게 묻는 동안은 누적 줄을 내지 않는다(입력 줄이 밀리지 않게).
HOLD = _threading.Event()


#: 사람 대기 — 이 실행에서 묻는 줄이 답을 기다린 시간의 합 · 번(B249 ② — 명령 끝 「시간 —」 줄)
WAIT = {"secs": 0.0, "n": 0}


def ask(prompt, need=None):
    """입력 한 줄 — 묻는 동안 누적 줄을 멈춘다. EOF·중단은 부르는 쪽(`answer`)이 받는다. json 통로면 need 한 줄을 내고 답 JSON을
    받는다(`cli/_io.py` — `input()`을 부르지 않는다 · B255). 기다린 시간은 `WAIT`에 더한다."""
    HOLD.set()
    t0 = _time.monotonic()
    try:
        return _chan.ask(prompt, need) if _chan.on() else input(prompt)
    finally:
        HOLD.clear()
        WAIT["secs"] += _time.monotonic() - t0
        WAIT["n"] += 1


def time_line(elapsed, since=None):
    """**명령 끝 「시간 —」 한 줄**(B249 ②) — 경과 · LLM 호출 합(갈래 상위 셋) · 사람 대기. LLM을 부르지 않았고 묻지도 않았으면 None."""
    from core.llm import gateway
    if gateway.usage_total()["calls"] == (since or {}).get("calls", 0) and not WAIT["n"]:
        return None
    rows = sorted(gateway.usage_table(), key=lambda o: -o.get("secs", 0))
    top = " · ".join(f"{o['갈래']} {_min(o.get('secs', 0))}" for o in rows[:3])
    return (f"시간 — 경과 {_min(elapsed)} · LLM 호출 합 {_min(sum(o.get('secs', 0) for o in rows))}"
            f"({'상위 지점 셋: ' + top if top else '호출 0'}) · 사람 대기 {_min(WAIT['secs'])}({WAIT['n']}번)")


def _min(secs):
    return f"{secs / 60:.1f}분"


#: 답의 낱말 — 영문 자판과 **한글 자판 그대로**(같은 자리의 글쇠 · B118 ④ — 사내는 한글 자판으로 친다)
GO = ("c", "ㅊ", "continue")
STOP = ("q", "ㅂ", "quit", "n", "ㅜ", "no", "ㅜㅐ")
YES = ("y", "ㅛ", "yes", "ㅛㄷㄴ")
NO = ("n", "ㅜ", "no", "ㅜㅐ")


def answer(prompt, kind="text", eof=None, other=None, hint=None, need=None):
    """**사람에게 묻는 한 자리**(B118 ④) — `cli/`의 묻는 자리는 전부 이 함수를 지난다(입력은 `ask` 한 줄).

    갈래(`kind`):
      `go`   계속/멈춤 — **계속은 c(ㅊ)만** · 멈춤은 q · quit · n(ㅂ · ㅜ) · **Ctrl-C도 멈춤**(그 자리의 되돌림 그대로) ·
             그 밖의 답(빈 Enter 포함)은 **다시 묻는다**. 돌려주는 것 True = 계속 · False = 멈춤
      `yes`  [y/N] — y(ㅛ)만 예 · 그 밖(빈 Enter 포함)은 아니오 · Ctrl-C도 아니오
      `Yes`  [Y/n] — 빈 Enter · y(ㅛ)는 예 · n(ㅜ)은 아니오 · 그 밖은 다시 묻는다 · **Ctrl-C는 명령 멈춤**(`KeyboardInterrupt`를
             올린다 — n이 버림 · 비용인 자리가 있어 아니오로 읽지 않는다)
      `text` 글 그대로(앞뒤 공백 뺌 · 번호 고르기 · 이름) · Ctrl-C는 None
    **EOF는 `eof`를 돌려준다** — 비대화형(Ctrl-D 포함)은 그 자리의 지금 규칙 그대로다(묻는 자리가 기본값을 준다).
    `other`(`go`만)는 계속 · 멈춤이 아닌 답을 읽는 자리(구조 표의 고침 — B119 ③) — 참인 값을 돌려주면 그것이 답이다 ·
    거짓이면 `hint`(없으면 기본 안내)를 찍고 다시 묻는다.
    사람이 답하는 자리마다 큐 파일은 지금 판이다(B209 ① — 문서 묶음의 메모리 판을 여기서 쓴다 · 묶음 밖이면 0).
    `need`는 그 자리의 이름과 단계(`need(site, 단계)` — B255) · json 통로에서 묻는 줄마다 need 한 건이 된다(다시 묻기도 한 건).
    """
    from core.state import store
    store.queue_flush()
    need = {**(need or {}), "kind": kind, "default": eof}
    while True:
        try:
            raw = ask(prompt, need) if _chan.on() else ask(prompt)        # 터미널은 지금 꼴 그대로(시험의 대역이 한 인자)
        except EOFError:
            return eof
        except KeyboardInterrupt:
            print()
            if kind == "Yes":
                raise
            return None if kind == "text" else False
        a = raw.strip()
        low = a.lower()
        if kind == "text":
            return a
        if kind == "yes":
            return low in YES
        if kind == "go":
            if low in GO:
                return True
            if low in STOP:
                return False
            got = other(a) if (other is not None and a) else None
            if got:
                return got
            print(hint or "   c(ㅊ)는 계속 · q(ㅂ)는 멈춤 — 다시 친다")
            continue
        if low == "" or low in YES:
            return True
        if low in NO:
            return False
        print("   Enter · y(ㅛ)는 예 · n(ㅜ)은 아니오 — 다시 친다")


class ticker:
    """**LLM을 오래 부르는 단계의 누적 줄** — 한 자리(B97 ②).

        with _screen.ticker("파싱", where=lambda: "추출 3/40"):
            ...

    - 호출이 처음 늘면 한 번: `── LLM 사용 시작 — <단계>`
    - `TICK_SECONDS`마다(한 호출이 오래 걸려도 — 시간 기준):
      `── 30초 · <어디> · 호출 n · 토큰 n · 경과 m분 s초`
    - 수는 게이트웨이 누계 그대로다(화면이 제 계산을 하지 않는다). mock이고 호출이 늘지
      않으면 아무것도 내지 않는다 — mock 화면은 그대로다.
    """

    def __init__(self, label, where=None):
        self.label, self.where = label, where or (lambda: label)
        self._stop = _threading.Event()
        self._t = None

    def __enter__(self):
        from core.llm import gateway
        import time
        self._gw, self._time = gateway, time
        self._c0 = gateway.usage_total()["calls"]
        self._t0 = time.monotonic()
        self._t = _threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._t is not None:
            self._t.join(timeout=2)
        return False

    def _run(self):
        from core.state import log
        _log = log.get(__name__)
        started, last = False, self._time.monotonic()
        while not self._stop.wait(min(0.5, TICK_SECONDS / 4)):
            u = self._gw.usage_total()
            moved = u["calls"] > self._c0
            if moved and not started:
                started = True
                beat(f"── LLM 사용 시작 — {self.label}")
            now = self._time.monotonic()
            if now - last < TICK_SECONDS or HOLD.is_set():
                continue
            last = now
            if not (moved or not self._gw.use_mock()):
                continue
            s = int(now - self._t0)
            line = (f"── {int(TICK_SECONDS)}초 · {self.where()} · 호출 {u['calls']:,} · "
                    f"{tokens(u)} · 경과 {s // 60}분 {s % 60}초")
            beat(line)
            _log.info(line)


# ── 출력 잠금 · 박자 줄 · 이어지는 표 (B98 ⑥) ─────────────────────────────────
#: **출력은 잠금 하나로 직렬화한다** — 30초 스레드가 표의 행 중간에 끼지 않게.
OUT = _threading.RLock()
#: 지금 이어지고 있는 표 — 박자 줄은 그 표의 **구분 행**으로 들어간다.
ACTIVE = None
#: 머리글을 다시 내는 행 수 — 화면 박자(손잡이 아님).
HEAD_EVERY = 30
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def say(text, kind=None):
    """한 줄 — 잠금 안에서 찍는다(표 행과 섞이지 않게)."""
    with OUT:
        print(paint(text, kind), flush=True)


def beat(text):
    """박자 줄(`LLM 사용 시작` · 30초 누적) — 표가 이어지는 중이면 그 표의 구분 행이다."""
    inline(text, "beat")


def inline(text, kind):
    """표 사이에 끼는 한 줄(박자 · 진행) — 표가 이어지는 중이면 구분 행, 아니면 줄."""
    with OUT:
        if ACTIVE is not None:
            ACTIVE.note(text.strip().removeprefix("── "), kind)
        else:
            print(paint(f"   {text.strip()}", kind), flush=True)


def close():
    """이어지던 표를 닫는다 — 끝 요약·실패 줄 앞에서 부른다."""
    global ACTIVE
    with OUT:
        ACTIVE = None


def clean(text):
    """칸에 넣기 전에 — LLM이 낸 줄바꿈·탭·제어문자를 공백으로(표가 깨지지 않게)."""
    return _CTRL.sub(" ", strip_ansi(str(text if text is not None else "")))


def fit(text, n, right=False):
    """동아시아 폭으로 `n`칸에 맞춘다 — 넘치면 `…`로 자른다."""
    t = clean(text)
    if w(t) > n:
        t = cut(t, max(1, n - 1))
    gap = " " * max(0, n - w(t))
    return gap + t if right else t + gap


def term_width():
    """터미널 폭 — 파이프면 `COLUMNS` 또는 120."""
    import shutil
    return shutil.get_terminal_size((120, 24)).columns


def items(head, parts, top=10, indent="     "):
    """**나열 줄 한 자리**(B205 ⑤) — 한 줄이 터미널 폭 안이면 `머리 + 항목 · 항목` 한 줄 · 넘으면 머리 한 줄 + 항목마다 한 줄(위 `top`)
    + 「… 그 밖 n」(짧은 요약 줄은 그대로 한 줄)."""
    parts = [str(p) for p in parts]
    one = head + " · ".join(parts)
    if len(parts) < 2 or w(one) <= term_width():
        return [one]
    return ([head.rstrip(" —:")] + [indent + p for p in parts[:top]]
            + ([f"{indent}… 그 밖 {len(parts) - top:,}"] if len(parts) > top else []))


class Table:
    """**이어지는 표**(B98 ⑥) — 머리글 한 번 · 행이 이어 붙는다 · `HEAD_EVERY`행마다 머리글 다시.

    - 테두리는 ASCII만(` | ` · `-`) — 한글 환경 터미널에서 괘선 문자가 두 칸으로 그려져 칸이 밀린다.
    - 칸 폭은 동아시아 폭(`w`)으로 재고, **가변 칸 하나**(`flex`)만 터미널 폭에 맞춰 줄인다(`…`).
    - 색은 칸을 맞춘 **뒤에** 칠한다 — 폭 계산에 ESC가 섞이지 않는다 · 파이프·로그는 ESC 0.
    - 표가 이어지는 동안 박자 줄은 구분 행(`+-- …`)으로 들어간다.

    `cols`는 `[(이름, 폭, 오른쪽 맞춤?)]` · `keep`은 좁은 터미널에서도 **나중에** 줄일 칸의 번호(잘리면 안 되는 칸).
    """
    SEP = " | "

    def __init__(self, cols, flex, indent="   ", min_flex=8, keep=()):
        self.cols, self.flex, self.indent = list(cols), flex, indent
        avail = term_width() - len(indent) - len(self.SEP) * (len(self.cols) - 1) - 1
        # 좁은 터미널 — 고정 칸을 넓은 것부터 머리글 폭까지 줄여 가변 칸 최소를 지킨다
        while True:
            fixed = sum(c[1] for i, c in enumerate(self.cols) if i != flex)
            if avail - fixed >= min_flex:
                break
            cand = [(c[1] - max(3, w(c[0])), i) for i, c in enumerate(self.cols)
                    if i != flex and c[1] > max(3, w(c[0]))]
            # **줄이지 않을 칸**(`keep` — 위치 두 칸 · B118 ③)은 다른 칸을 다 줄인 뒤에만
            cand = [x for x in cand if x[1] not in keep] or cand
            if not cand:
                break
            _slack, i = max(cand)
            n, wd, r = self.cols[i]
            self.cols[i] = (n, wd - 1, r)
        name, width, right = self.cols[flex]
        self.cols[flex] = (name, max(min_flex, min(width, avail - fixed)), right)
        self.n = 0

    def width(self, i):
        return self.cols[i][1]

    def _line(self, cells):
        return self.indent + self.SEP.join(cells).rstrip()

    def _rule(self):
        return self.indent + "-+-".join("-" * c[1] for c in self.cols)

    def _head(self):
        print(paint(self._line([fit(c[0], c[1], c[2]) for c in self.cols]), "head"))
        print(paint(self._rule(), "aux"))

    def row(self, values, kinds=None, extra=None):
        """행 하나 — `kinds`는 칸마다 색 층(없으면 칠하지 않음) · `extra`는 행 아래 한 줄(`-v`)."""
        global ACTIVE
        with OUT:
            ACTIVE = self
            if self.n % HEAD_EVERY == 0:
                self._head()
            self.n += 1
            kinds = kinds or [None] * len(values)
            cells = [paint(fit(v, c[1], c[2]), k)
                     for v, c, k in zip(values, self.cols, kinds)]
            print(self._line(cells), flush=True)
            if extra:
                print(paint(self.indent + "    " + clean(extra), "aux"), flush=True)

    def note(self, text, kind="beat"):
        """표 안의 구분 행 — 박자 줄·진행 줄이 들어가는 자리."""
        with OUT:
            print(paint(f"{self.indent}+-- {clean(text)}", kind), flush=True)

    def end(self):
        """표가 끝났다 — 이후 박자 줄은 다시 줄로 나간다."""
        global ACTIVE
        with OUT:
            if ACTIVE is self:
                ACTIVE = None
