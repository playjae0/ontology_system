#!/usr/bin/env python3
"""**판단 통로 비교**(B255 — 작업대 S1 · 요청문 §5) — 같은 답을 세 길로 넣고 상태가 같은지 잰다.

세 길: ① **기준 TTY**(기준 커밋 사본 · pty로 돌리며 묻는 줄마다 다음 답) ② **지금 TTY**(작업 트리 사본 · 같은 방식)
③ **지금 json**(같은 사본 · `--io json --by 시험` · need마다 `{"need":id,"by":..,"say":..}` 한 줄).
시나리오는 `tools/io_scenarios/<이름>.json` 하나 — `{"what", "setup": [[argv…]…], "run": [argv…], "say": [답…]}`.
매 길은 제 임시 mock 루트에서 클린(`init --fresh --all`) → `bootstrap` → `setup`(비대화형) → `run`을 돈다.

잰 것(완료판정 1~4):
  - 상태 — `cli/doctor_run._snap`의 셋(그래프 · 큐 · 거부 수) + 나머지 상태 파일 · 등록 자산(`registry/`) — 시각을 빼고
    노드 id(ULID)는 노드 이름으로 바꾼 정규형으로(`snapshot`) · 종료 코드
  - 묻는 줄 수(TTY) == need 수(json) · need의 `site`가 자리 표(`cli/_io.SITES`) 안
  - 정적 셋 — 사람에게 묻는 `answer(` 호출이 모두 `need=` · `isatty(` 호출이 `cli/_screen.py` 밖 0 · `input(` 호출이 `_screen.ask` 밖 0

쓰기:
  python tools/io_compare.py                       # 시나리오 전부 · 기준 = 마감 기준 커밋
  python tools/io_compare.py --base <커밋> --only ingest_table
  python tools/io_compare.py --static              # 정적 셋만
  python tools/io_compare.py --snapshot-only <상태 루트>   # 그 루트의 스냅샷 JSON(P 단계가 쓴다)
종료 코드 0 = 모두 같음 · 1 = 다른 것이 있음(줄로 말한다) · 2 = 쓰기 오류.

`drive()`는 pty 운전의 **한 자리**다 — `tests/part_g6_numbers.py`도 이것을 쓴다(묻는 줄 문자열로 세는 갈래 `prompt=`).
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCEN = ROOT / "tools" / "io_scenarios"
BASE = "c30abd7"
BY = "시험"
TS = ("created", "at", "first_seen", "last_seen", "last_tried", "last_fp", "attempts", "obsoleted_at", "confirmed_at",
      "parsed_at", "first_ingested_at", "ingested_at", "updated_at", "last_hit", "ts", "time", "when", "started", "ended")
ULID = re.compile(r"\b[0-9A-HJKMNP-TV-Z]{26}\b")
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?([+-]\d{2}:?\d{2}|Z)?")
#: 묻는 줄에서 답을 기다리는 시스템 호출(x86_64) — read(0번 fd) · select · poll 갈래
WAIT_CALLS = {"0", "7", "23", "270", "271"}
IDLE = 0.25
RS = b"\x1e"


# ---------------------------------------------------------------- pty 운전(한 자리)
def _strip(b):
    sys.path.insert(0, str(ROOT))
    from cli import _screen
    return _screen.strip_ansi(b.decode("utf-8", "replace"))


def _drain(fd, secs):
    """남은 출력을 `secs`초 안에서 읽는다(멈춘 자식의 스택)."""
    got = b""
    while True:
        r, _w, _x = select.select([fd], [], [], secs)
        if not r:
            return got
        try:
            d = os.read(fd, 65536)
        except OSError:
            return got
        if not d:
            return got
        got += d


def _waiting(pid):
    """자식의 주 스레드가 표준 입력을 기다리는가(`/proc/<pid>/syscall` — 묻는 줄 문자열을 모르는 운전이 쓴다)."""
    try:
        f = (Path(f"/proc/{pid}/syscall").read_text().split() or ["?"])
    except OSError:
        return False
    return f[0] in WAIT_CALLS and (f[0] != "0" or f[1] == "0x0") and not _kids(pid)


def _until_read(pid):
    """자식이 표준 입력을 읽는 자리에 설 때까지 — 끝난(좀비) 자식이면 바로 돌아온다 · 하위 실행이 살아 있어 못 재면 60초 뒤 넣는다."""
    t0 = time.time()
    while not _waiting(pid) and time.time() - t0 < 60:
        try:
            if Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z":
                return
        except OSError:
            return
        time.sleep(0.02)


def _kids(pid):
    """살아 있는 자식 프로세스가 있는가 — 하위 실행을 기다리는 poll · select를 묻는 줄로 읽지 않는다."""
    for st in Path("/proc").glob("[0-9]*/stat"):
        with contextlib.suppress(OSError, IndexError):
            if st.read_text().rsplit(")", 1)[1].split()[1] == str(pid):
                return True
    return False


def _stuck(pid, fd, out):
    """답을 기다린 채 멈췄다 — 스레드마다 커널 자리와 스택(SIGABRT · faulthandler)을 찍고 끝낸다(B184 ⓪)."""
    for t in sorted(Path(f"/proc/{pid}/task").glob("*")):
        with contextlib.suppress(OSError):
            print(f"   [멈춘 자식 {t.name}] syscall {(t / 'syscall').read_text().split()[:2]} · wchan "
                  f"{(t / 'wchan').read_text()} · " + " ".join(ln for ln in (t / "status").read_text().splitlines()
                                                        if ln.startswith(("SigPnd", "ShdPnd", "SigBlk"))), flush=True)
    os.kill(pid, signal.SIGABRT)
    out += _drain(fd, 3.0)
    print("   [멈춘 자식] " + _strip(out)[-4000:], flush=True)
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)
    return out


def drive(argv, answers, *, cwd=ROOT, env=None, prompt=None, wait=25):
    """pty로 `run.py`를 돌리며 **묻는 줄이 뜰 때마다** 다음 답을 넣는다 — `(화면, 넣은 답 수, 묻는 줄 수, 종료 코드)`.

    `prompt`(바이트)가 있으면 그 문자열이 나온 수가 묻는 줄 수다(지금 회귀 꼴) · 없으면 출력이 멎고 자식이 표준 입력을
    기다리는 때가 묻는 줄이다 — 답이 떨어지면 EOF(Ctrl-D)를 넣는다(비대화형과 같은 길 · 묻는 줄 수에는 센다).
    `wait`초 동안 아무 출력도 · 묻는 줄도 없으면 멈춘 것으로 보고 스택을 찍고 끝낸다."""
    import pty
    answers = [a if isinstance(a, bytes) else (a + "\n").encode("utf-8") for a in answers]
    pid, fd = pty.fork()
    if pid == 0:                                                     # pragma: no cover
        if env is not None:
            os.environ.clear()
            os.environ.update(env)
        os.environ["USE_MOCK"] = "1"
        os.environ["PYTHONFAULTHANDLER"] = "1"
        os.chdir(str(cwd))
        os.execv(sys.executable, [sys.executable, str(Path(cwd) / "run.py"), *argv])
    out, sent, asked, mark, quiet = b"", 0, 0, 0, 0.0
    while True:
        try:
            r, _w, _x = select.select([fd], [], [], IDLE if prompt is None else wait)
        except InterruptedError:
            continue
        if not r:
            if prompt is not None or quiet >= wait:
                out = _stuck(pid, fd, out)
                break
            quiet += IDLE
            if len(out) > mark and _waiting(pid):
                asked += 1
                a, echo = (answers[sent], len(answers[sent]) + 1) if sent < len(answers) else (b"\x04", 0)
                sent += bool(echo)
                os.write(fd, a)
                mark, quiet = len(out) + echo, 0.0
            continue
        try:
            d = os.read(fd, 4096)
        except OSError:
            break
        if not d:
            break
        out, quiet = out + d, 0.0
        if prompt is not None:
            while sent < out.count(prompt) and sent < len(answers):
                _until_read(pid)                 # 묻는 줄은 읽기보다 먼저 찍힌다 — 답(Ctrl-C 포함)은 읽는 자리에 선 뒤에 (B254 ⑥)
                os.write(fd, answers[sent])
                sent += 1
    _p, st = os.waitpid(pid, 0)
    rc = os.waitstatus_to_exitcode(st)
    return _strip(out), sent, (out.count(prompt) if prompt is not None else asked), rc


# ---------------------------------------------------------------- json 운전
def drive_json(argv, answers, *, cwd, env, by=BY, wait=120):
    """`--io json --by <by>`로 돌리며 need마다 다음 답을 JSON 한 줄로 — `(화면, need들, 이벤트들, 종료 코드)`.
    답이 떨어지면 표준 입력을 닫는다(EOF — TTY의 Ctrl-D와 같은 길)."""
    p = subprocess.Popen([sys.executable, str(Path(cwd) / "run.py"), *argv, "--io", "json", "--by", by], cwd=str(cwd),
                         env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    screen, needs, events, buf, t0 = [], [], [], b"", time.time()
    while True:
        ch = p.stdout.read1(65536)
        if not ch:
            break
        buf += ch
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if not line.startswith(RS):
                screen.append(line.decode("utf-8", "replace"))
                continue
            msg = json.loads(line[1:].decode("utf-8"))
            if msg.get("t") != "need":
                events.append(msg)
                continue
            needs.append(msg)
            with contextlib.suppress(BrokenPipeError):
                if len(needs) <= len(answers):
                    p.stdin.write((json.dumps({"need": msg["id"], "by": by, "say": answers[len(needs) - 1]},
                                              ensure_ascii=False) + "\n").encode("utf-8"))
                    p.stdin.flush()
                else:
                    p.stdin.close()
        if time.time() - t0 > wait:
            p.kill()
            screen.append("[io_compare] 기다림 초과 — 끝냈다")
            break
    rc = p.wait()
    return "\n".join(screen) + buf.decode("utf-8", "replace"), needs, events, rc


# ---------------------------------------------------------------- 스냅샷
def _canon(x, nm, roots=()):
    """시각 키 · 시각 글을 빼고 노드 id(ULID — 실행마다 새로 난다)를 그 노드 이름으로 · 사본 · 임시 자리 경로를 자리 이름으로
    — 목록은 순서 없이(정렬)."""
    if isinstance(x, dict):
        return {_canon(k, nm, roots): _canon(v, nm, roots) for k, v in x.items() if k not in TS}
    if isinstance(x, list):
        return sorted((_canon(v, nm, roots) for v in x), key=lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True))
    if isinstance(x, str):
        for i, r in enumerate(roots):
            x = x.replace(r, f"<자리{i}>")
        return STAMP.sub("<때>", ULID.sub(lambda m: nm.get(m.group(), "<id>"), x))
    return x


def _sha(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def snapshot(home, roots=()):
    """상태 루트 하나의 스냅샷 — `doctor_run._snap`의 셋(그래프 · 큐 · 거부 수) + 나머지 상태 파일 · 등록 자산.
    그래프 바이트 해시는 실행마다 다르다(노드 id가 ULID — 시각 + 난수) — 그래서 id를 `층:범주:이름`으로 바꾼 정규형의
    해시를 잰다(`tests/part_g6_numbers.py` `_trace`와 같은 규칙 · 가결정 B255)."""
    sys.path.insert(0, str(ROOT))
    from cli import doctor_run
    home = Path(home)
    raw_graphs, _q, rejects = doctor_run._snap(home)
    nm, files = {}, {}
    for rel in raw_graphs:
        for n in (json.loads((home / "data" / rel).read_text(encoding="utf-8")).get("nodes") or {}).values():
            nm[n["id"]] = f"{n.get('layer')}:{n.get('category')}:{n.get('canonical')}"
    for top in ("data", "registry"):
        for f in sorted((home / top).rglob("*")) if (home / top).is_dir() else []:
            if not f.is_file() or "__pycache__" in f.parts or f.name == "gate_rejects.json":
                continue
            rel = str(f.relative_to(home))
            try:
                files[rel] = _canon(json.loads(f.read_text(encoding="utf-8")), nm, roots)
            except ValueError:
                files[rel] = _canon(f.read_text("utf-8", "replace"), nm, roots)
    graphs = {k: _sha(files.pop(k)) for k in [f"data/{rel}" for rel in raw_graphs] if k in files}   # 층 그래프 자리는 `_snap`이 안다
    rest = {k: (v if k.endswith(("review_queue.json", ".py")) or k.startswith("registry") else _sha(v))
            for k, v in files.items() if k not in graphs}
    return {"graphs": graphs, "rejects": rejects, "files": rest}


# ---------------------------------------------------------------- 사본 · 한 길
def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def trees(base, work):
    """`{"기준": 기준 커밋 사본, "지금": 작업 트리 사본}` — 마감 4중 대조(`tools/four_way.py`)와 같은 사본 규칙."""
    from tools import four_way
    out = {"기준": work / "base", "지금": work / "now"}
    four_way._copy_base(base, out["기준"])
    four_way._copy_now(out["지금"])
    return out


def _env(tree, run):
    sys.path.insert(0, str(ROOT))
    from core.llm import gateway
    env = {k: v for k, v in gateway.isolated_env().items() if k not in gateway.MOCK_WORLD_ENV}
    shutil.copytree(tree / "tests" / "fixtures", run / "fixtures", ignore=shutil.ignore_patterns("__pycache__"))
    env.update(ONTO_FIXTURES=str(run / "fixtures"), ONTO_MOCK_HOME=str(run / "state_mock"))
    return env, run / "state_mock"


def one(tree, sc, how, work):
    """시나리오 하나를 한 길로 — `{"rc", "asked", "needs", "events", "screen", "snap", "setup"}`."""
    run = Path(tempfile.mkdtemp(prefix=f"io_{how}_", dir=work))
    env, home = _env(tree, run)
    setup = []
    for argv in [["init", "--fresh", "--all"], ["bootstrap"], *sc.get("setup", [])]:
        r = subprocess.run([sys.executable, str(tree / "run.py"), *argv], cwd=str(tree), env=env, capture_output=True,
                           text=True, stdin=subprocess.DEVNULL)
        setup.append((argv, r.returncode))
    res = {"setup": setup, "needs": [], "events": []}
    if how == "json":
        res["screen"], res["needs"], res["events"], res["rc"] = drive_json(sc["run"], sc["say"], cwd=tree, env=env)
        res["asked"] = len(res["needs"])
    else:
        res["screen"], _sent, res["asked"], res["rc"] = drive(sc["run"], sc["say"], cwd=tree, env=env)
    res["snap"] = snapshot(home, roots=(str(run), str(tree)))
    return res


# ---------------------------------------------------------------- 대조
def _delta(label, a, b):
    if a == b:
        return []
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            out += _delta(f"{label}.{k}", a.get(k), b.get(k))
        return out[:12]
    return [f"    {label}: {json.dumps(a, ensure_ascii=False, default=str)[:160]} ≠ {json.dumps(b, ensure_ascii=False, default=str)[:160]}"]


def compare(name, sc, got):
    """`(줄들, 같은가)` — 기준 TTY == 지금 TTY == 지금 json(상태 · 종료 코드) · 묻는 줄 수 == need 수 · site ∈ 자리 표."""
    from cli import _io
    bt, nt, nj = got["기준 TTY"], got["지금 TTY"], got["지금 json"]
    sites = [n.get("site") for n in nj["needs"]]
    bad = sorted({s for s in sites if s not in _io.SITES})
    lines = [f"■ {name} — {sc.get('what', '')}",
             f"  묻는 줄 · 종료 코드: 기준 TTY {bt['asked']} · rc {bt['rc']} / 지금 TTY {nt['asked']} · rc {nt['rc']} / "
             f"json need {nj['asked']} · rc {nj['rc']} (답 {len(sc['say'])})",
             f"  need 자리: {' · '.join(sites) or '없음'}" + (f" — 표 밖 {bad}" if bad else ""),
             f"  폴백 need {sum(1 for n in nj['needs'] if n.get('fallback'))} / {len(sites)}"]
    ok = not bad and bt["asked"] == nt["asked"] == nj["asked"] and bt["rc"] == nt["rc"] == nj["rc"]
    for (la, a), (lb, b) in ((("기준 TTY", bt), ("지금 TTY", nt)), (("지금 TTY", nt), ("지금 json", nj))):
        d = _delta("상태", a["snap"], b["snap"]) + _delta("준비", a["setup"], b["setup"])
        lines.append(f"  {la} == {lb}: {'같음' if not d else '다름'}")
        lines += d
        ok = ok and not d
    if not nj["events"] or nj["events"][-1].get("t") != "end":
        lines.append("  json 끝 메시지(end)가 없다")
        ok = False
    lines.append(f"  → {'같음' if ok else '다름'}")
    return lines, ok


# ---------------------------------------------------------------- 정적 셋
SRC = ("cli", "core", "parser", "adapters", "kit", "run.py", "router.py", "doctor.py")


def _files():
    for s in SRC:
        p = ROOT / s
        yield from ([p] if p.is_file() else sorted(p.rglob("*.py")))


def static():
    """`(줄들, 모두 0인가)` — 묻는 자리 `answer(`에 `need=` 없음 · `isatty(` 호출(`cli/_screen.py` 밖) · `input(` 호출(`_screen.ask` 밖)."""
    miss, tty, inp = [], [], []
    for f in _files():
        rel = str(f.relative_to(ROOT))
        tree = ast.parse(f.read_text(encoding="utf-8"))
        funcs = {id(n2): fn.name for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef) for n2 in ast.walk(fn)}
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call):
                continue
            fn = n.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            owner = ast.unparse(fn.value) if isinstance(fn, ast.Attribute) else ""
            if name == "answer" and (owner.endswith("_screen") or (rel == "cli/_screen.py" and not owner)) \
                    and not any(k.arg == "need" for k in n.keywords):
                miss.append(f"{rel}:{n.lineno}")
            if name == "isatty" and rel != "cli/_screen.py":
                tty.append(f"{rel}:{n.lineno}")
            if name == "input" and not owner and not (rel == "cli/_screen.py" and funcs.get(id(n)) == "ask"):
                inp.append(f"{rel}:{n.lineno}")
    lines = [f"정적 — answer( need= 빠짐 {len(miss)} {miss[:6]} · isatty( 밖 {len(tty)} {tty[:6]} · input( 밖 {len(inp)} {inp[:6]}"]
    return lines, not (miss or tty or inp)


# ---------------------------------------------------------------- 진입
def scenarios(only=None):
    out = {}
    for f in sorted(SCEN.glob("*.json")):
        if not only or f.stem in only:
            out[f.stem] = json.loads(f.read_text(encoding="utf-8"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="io_compare", description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--static", action="store_true")
    ap.add_argument("--keep", action="store_true", help="임시 자리를 남긴다(다르면 늘 남긴다)")
    ap.add_argument("--snapshot-only", metavar="HOME")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    if a.snapshot_only:
        print(json.dumps(snapshot(Path(a.snapshot_only)), ensure_ascii=False, indent=1, sort_keys=True))
        return 0
    lines, ok = static()
    print("\n".join(lines), flush=True)
    if a.static:
        return 0 if ok else 1
    scs = scenarios(a.only)
    if not scs:
        print(f"[io_compare] 시나리오가 없다 — {SCEN.relative_to(ROOT)}/<이름>.json")
        return 2
    work = Path(tempfile.mkdtemp(prefix="io_compare_"))
    tr = trees(a.base, work)
    t0 = time.time()
    for name, sc in scs.items():
        got = {"기준 TTY": one(tr["기준"], sc, "tty", work), "지금 TTY": one(tr["지금"], sc, "tty", work),
               "지금 json": one(tr["지금"], sc, "json", work)}
        ls, same = compare(name, sc, got)
        print("\n".join(ls), flush=True)
        ok = ok and same
    print(f"[io_compare] 시나리오 {len(scs)} · 기준 {a.base} · {time.time() - t0:.0f}초 · {'모두 같음' if ok else '다른 것이 있다'}"
          + ("" if ok or a.keep else f" · 자리 {work}"))
    if ok and not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
