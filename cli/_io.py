# -*- coding: utf-8 -*-
"""칸 0.3 — **판단 통로**(B255 — 작업대 S1) — `--io json`의 한 자리 · 기본은 지금 그대로(`tty`).

화면 줄은 바꾸지 않는다. 통로 메시지만 줄 머리 `\\x1e`(RS) + JSON 한 줄로 표준 출력에 낸다(문서 7 §7.1 · 문서 2 통로 계약):
  `{"t":"need",…}` 사람 판단 한 건(묻는 줄 하나 = need 하나 · 순번 id) · `{"t":"event","ev":…}` 진행(stage · gate_round · usage ·
  통로 오류) · `{"t":"end","rc":…}` 끝.
답은 표준 입력 JSON 한 줄 — `{"need":<id>,"by":"<이름>","say":"<글>"}`(친 글과 같은 글이 같은 길을 탄다). `pick`(구조 답)은 S2부터다.
json 모드는 「사람이 있다」로 친다(`_screen.interactive()`) — 그래서 `--by <이름>`이 없으면 시작을 거부한다.
이 모듈은 `_screen`을 부르지 않는다(`_screen`이 이것을 부른다 — 순환 0).
"""
from __future__ import annotations

import collections
import json
import sys

RS = "\x1e"
#: 묻는 자리 이름 — 요청문 §4 표 그대로(레포 전체에서 고유 · 점 표기). need의 `site`는 이 중 하나다(`tools/io_compare.py`가 잰다).
SITES = frozenset({
    "prep.skeleton_confirm", "register.form", "register.basic", "register.variant", "register.sheet_roles", "register.interview",
    "register.interview_prior", "register.header_range", "register.orphans", "register.gate_more", "register.coord_llm",
    "register.rehearsal", "ingest.doc_coord", "ingest.sheet_roles", "ingest.structure.sheet", "ingest.structure.spread",
    "ingest.deck", "ingest.reading", "ingest.interpret", "ingest.gate_table", "ingest.provisional", "ingest.human_gate",
    "ingest.go.step", "ingest.go.judge_preview", "ingest.go.extract", "ingest.go.lens_preview", "ingest.go.lens_cap",
    "ingest.go.outline_nodes", "ingest.go.process_group", "ingest.go.judge_mid", "ingest.go.write_result",
    "ops.review", "ops.approve"})
#: site 머리 → 구간(need의 `stage.구간`)
PART = {"prep": "준비", "register": "등록", "ingest": "인입", "ops": "정리"}
MODES = ("tty", "json")

MODE = "tty"
BY = None
ERR = None
#: 명령 이름(진입점이 건다) — 같은 함수가 등록 · 인입 양쪽에서 물을 때 자리를 가른다(시트 역할)
COMMAND = ""
#: 문서 문맥(진입점의 문서 머리줄이 채운다) — need의 `stage`에 얹는다
CTX = {}
#: 그 need 직전 화면 줄(폴백 need의 `screen`)
SCREEN = collections.deque(maxlen=12)
_ST = {"n": 0, "out": None, "raw": None, "inp": None}


def on():
    return MODE == "json"


def take(argv):
    """`--io <모드>`를 늘 떼고, json 모드면 `--by <이름>`도 떼어 `BY`에 둔다(TTY는 `--by`를 그 명령이 그대로 받는다)."""
    global MODE, BY, ERR
    out, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--io" or a.startswith("--io="):
            v = a.split("=", 1)[1] if "=" in a else (argv[i + 1] if i + 1 < len(argv) else "")
            i += 1 if "=" in a else 2
            if v not in MODES:
                ERR = f"[통로] --io {v or '(값 없음)'} — 모르는 모드다(tty · json)\n  ▶ 다음 줄: 같은 명령에 --io json --by <이름>"
            else:
                MODE = v
            continue
        out.append(a)
        i += 1
    if MODE != "json":
        return out
    rest, i = [], 0
    while i < len(out):
        if out[i] == "--by" and i + 1 < len(out):
            BY, i = out[i + 1], i + 2
            continue
        if out[i].startswith("--by="):
            BY, i = out[i].split("=", 1)[1], i + 1
            continue
        rest.append(out[i])
        i += 1
    return rest


def refusal():
    """시작 거부 문면(없으면 None) — 모르는 모드 · json 모드에 `--by` 없음."""
    if ERR:
        return ERR
    if on() and not (BY or "").strip():
        return ("[통로] --io json은 --by <이름>이 있어야 시작한다 — json 통로는 「사람이 있다」로 치는 길이라 그 사람이 누구인지 남긴다\n"
                "  ▶ 다음 줄: 같은 명령에 --io json --by <이름>")
    return None


def bind(command, out, inp=None):
    """진입점이 화면 스트림(`_entry._Tee`)과 입력을 건다 — 통로 줄은 그 밑 스트림에 바로 쓴다(로그 · 화면 줄 셈에 섞지 않는다)."""
    global COMMAND
    COMMAND = command
    _ST.update(out=out, raw=getattr(out, "inner", out), inp=inp or sys.stdin)


def note(line):
    """화면 한 줄(색 벗김) — 폴백 need의 `screen` 재료."""
    if on():
        SCREEN.append(line)


def emit(obj):
    raw = _ST["raw"]
    if not on() or raw is None:
        return
    out = _ST["out"]
    if getattr(out, "buf", ""):              # 묻는 줄 따위가 줄 가운데 — 통로 줄은 줄 머리에 선다
        out.write("\n")
    raw.write(RS + json.dumps(obj, ensure_ascii=False, default=str) + "\n")
    raw.flush()


def event(ev, **kw):
    if on():
        emit({"t": "event", "ev": ev, **kw})


def end(rc):
    if on():
        emit({"t": "end", "rc": rc})


def at(site, step=None, **kw):
    """call 자리의 need 머리 — `{"site", "stage": {구간, 단계, …}}`(구간은 site 머리에서)."""
    stage = {"구간": PART.get(site.split(".", 1)[0], "?")}
    if step:
        stage["단계"] = step
    stage.update({k: v for k, v in kw.items() if v is not None})
    return {"site": site, "stage": stage}


def _need(prompt, need):
    _ST["n"] += 1
    need = dict(need or {})
    stage = {**CTX, **(need.pop("stage", None) or {})}
    body = {"t": "need", "id": _ST["n"], "site": need.pop("site", "?"), "stage": stage, **need}
    if not body.get("options") and not body.get("material"):
        body.update(fallback=True, screen=list(SCREEN))
    body["prompt"] = prompt.strip("\n")
    return body


def ask(prompt, need):
    """json 모드의 묻는 한 줄 — need를 내고 · 묻는 줄을 화면에 쓰고 · 답 JSON 한 줄을 받아 그 `say` 글을 돌려준다(EOF는 `EOFError`)."""
    from cli._screen import strip_ansi
    body = _need(strip_ansi(prompt), need)
    emit(body)
    out, raw, inp = _ST["out"], _ST["raw"], _ST["inp"]
    out.write(prompt)
    out.flush()
    while True:
        line = inp.readline()
        if not line:
            raise EOFError
        got, why = _read(line, body["id"])
        if why:
            event("통로 오류", need=body["id"], why=why)
            continue
        if hasattr(out, "answer"):
            out.answer(got)                  # 로그 — 묻는 줄에 붙여 한 줄(TTY의 친 답과 같은 꼴)
        raw.write(got + "\n")                # 화면 — 터미널이 되보이던 답 줄
        raw.flush()
        return got


def _read(line, nid):
    try:
        a = json.loads(line)
    except ValueError:
        return None, "JSON 한 줄이 아니다"
    if not isinstance(a, dict):
        return None, "JSON 객체가 아니다"
    if a.get("need") != nid:
        return None, f"need {a.get('need')!r} — 지금 묻는 need는 {nid}"
    if "pick" in a and "say" not in a:
        return None, "pick(구조 답)은 S2부터 — 지금은 say 글로 답한다"
    if not isinstance(a.get("say"), str):
        return None, "say 글이 없다"
    return a["say"], None
