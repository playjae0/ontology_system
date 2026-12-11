# -*- coding: utf-8 -*-
"""칸 0.3 — mock 관문 — 사람이 치는 운영 명령은 mock에서 **실행 전에 멈춘다** (문서 7 §7.6-B-1 · B48).

모드 표시(B42 ⑤)만으로는 모자랐다: 표시는 지나칠 수 있고, *"mock으로 돌아가니
괜찮구나"*가 그대로 굳는다. 그래서 표시 다음에 관문을 둔다 — 계속하려면 사람이
`--allow-mock`을 **적어야** 한다.

**자리는 CLI 진입점 한 곳이다.** 지점마다 두면 판독처가 다시 여럿이 되고, 그것이
판정필요-15가 신고한 병(파서가 따로 읽어 갈렸다)의 재발이다. 여기서 `gateway.use_mock()`
하나를 부르고 끝낸다.

**대상이 아닌 것**: `doctor`·`init`·`bootstrap`·`llm-check`·`skeleton-confirm`·회귀.
구현 환경에는 게이트웨이가 없고 **그 환경의 실행이 검증의 바닥**이기 때문이다(B12) —
회귀를 관문 뒤에 두면 mock 없이는 회귀가 돌지 않게 되어 바닥이 사라진다.
"""
from __future__ import annotations

from core.llm import gateway

FLAG = "--allow-mock"

MESSAGE = ('mock 모드입니다 — 실산출이 아닙니다.\n'
           '  ▶ 다음 줄 — 둘 중 하나:\n'
           '     (mock 산출로 진행한다)  python run.py <친 명령> --allow-mock\n'
           '     (실호출로 돌린다)      python run.py llm-check   '
           '→ gateway.json의 "USE_MOCK": 0 또는 USE_MOCK=0')


def require_knobs():
    """**사내 손잡이 파일이 닫힌 목록·형 밖이면 멈춘다** (B91 ⑤) — traceback이 아니라 문면으로.

    판정은 `core/state/knobs.py`가 하고(상태 루트가 정해질 때 주입과 함께), 여기서는 그
    문면(원인 · 근거 · 다음 줄)을 `[상태]`로 올린다. 조용히 기본값으로 떨어지지 않는다.
    """
    from core import paths
    from core.state import knobs
    paths.home()                                      # 루트 결정이 주입·판정을 한다
    if knobs.error() is not None:
        # 문면은 KnobError의 것(원인 · 근거 · 다음 줄) — 다음 줄이 빠진 문면은 없지만 계약을 문 안에 둔다
        _t = str(knobs.error())
        raise SystemExit(_t if "python run.py show knobs" in _t else  # [상태]
                         f"{_t}\n  근거 — knobs.json\n  ▶ 다음 줄: python run.py show knobs")


def _layers_message(command=""):
    """층 자산이 없을 때의 **거부 문면** — 원인 · 지금 잰 것 · 근거 · 다음 줄.

    조용히 레포 seed로 떨어지지 않는 이유(B79 ①): 그러면 사내 골격이 mock 판으로
    **되돌아간 채** 인입이 돌고, 그래프가 다 선 뒤에야 「공정 이름이 우리 것이 아니다」를
    사람이 알아챈다. 자리가 비면 멈추는 것이 값싸다.
    """
    from core import paths
    home = paths.home()
    return (f"[{command or '상태'}] 층 자산 먼저 — 상태 루트에 층이 없다 "
            f"(B79 ① · 문서 7 §7.8)\n"
            f"  지금 잰 것 — {paths.layers()} "
            f"{'있으나 config.json이 0개' if paths.layers().exists() else '없음'} · "
            f"상태 루트 {home}\n"
            f"  근거 — 층 발견은 `<상태>/layers/<층>/config.json`을 센다"
            f"(`router.discover()`)\n"
            f"  ▶ 다음 줄:\n"
            f"     cp -r <옛 코드 폴더>/layers {paths.layers()}\n"
            f"     python run.py bootstrap   (층으로 골격을 심는다)")


def require_layers(command=""):
    """**운영에서 층 자산이 비면 멈춘다** (B79 ①).

    mock은 대상이 아니다 — `init`이 레포 seed를 mock 루트에 심으므로 언제나 있다.
    자리로 가르는 규율 그대로다(모드 분기가 아니라 어느 루트인가).
    """
    from core import paths
    from router import discover
    if paths.is_mock_home() or discover():
        return
    raise SystemExit(_layers_message(command))          # [상태] 문면=_layers_message


def require_live_or_allow(argv, *, command=""):
    """`argv`에서 플래그를 떼고 돌려준다. mock인데 플래그가 없으면 **멈춘다.**

    돌려주는 값을 호출부가 그대로 써야 한다 — 플래그가 남으면 그것이 표본 경로나
    질문 문장으로 흘러 들어간다(실측 계열: 힌트를 따옴표 없이 준 사고).
    """
    require_knobs()                              # 손잡이 파일이 어긋나면 먼저 멈춘다 (B91 ⑤)
    argv = list(argv)
    allow = FLAG in argv
    while FLAG in argv:
        argv.remove(FLAG)
    if allow or not gateway.use_mock():
        return argv
    # **표시 후 멈춤**(B42 ⑤ → B48) — 무엇으로 도는지 먼저 말하고 그다음 막는다.
    print(f"  {gateway.mode_line()}")
    # **stdout으로 낸다** — 플랫폼 창구(`cli/platform.py`)가 subprocess의 stdout만
    # 넘기므로, stderr로 내면 사람 화면에 모드 줄만 뜨고 사유가 사라진다.
    print(f"[{command or 'mock 관문'}] {MESSAGE}")
    raise SystemExit(2)                          # [상태] 문면=MESSAGE


def approved(yes, next_line):
    """**실행 승인** — `--yes`면 실행 · 터미널이면 묻는다 · 비대화형은 계획만(쓰기 0 · B106 — 재구축 · 문서 단위
    확인이 같은 규칙 · `ops review`의 결). 돌려주는 것은 실행할지."""
    import sys
    if yes:
        return True
    from cli import _screen
    if not _screen.interactive():
        print(f"  (비대화형 — 계획만 · 쓰기 0) ▶ 다음 줄 — 실행: {next_line}")
        return False
    return _screen.answer("  실행할까? [y/N] ", "yes", eof=False, need=_screen.need("ops.approve", "실행 승인"))
