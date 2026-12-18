# -*- coding: utf-8 -*-
"""실호출 길 **연기 시험**(B250 ⑥ — 마감 한 줄의 단계 · `tools/close.py`) — 전송(`gateway._post`)만 가짜 · 임베딩 좁히기 켬 · 게이트웨이 ·
파싱 · 엄격 스키마 · 사용량 · 재시도는 진짜 길. 길마다 「죽지 않았다 · 결과 수(rc · 지점별 호출 수 · 표지 글)가 기대와 같다」.

가짜 답 · 표본 · 기대는 `tests/fixtures/smoke_live.json`(지시문의 엄격 스키마에 맞는 고정 답 · 수는 창작 표본 — 메커니즘 확인일 뿐).
실행: `python tests/smoke_live.py [--repo <코드 뿌리>]` — 시스템 임시 폴더에 상태 루트 · 길마다 한 줄 · rc 0 전부 PASS · 1 FAIL ·
`--repo`는 다른 판의 코드로 같은 길을 돈다(고치기 전 판 대조).
"""
from __future__ import annotations

import collections
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))                     # 부모의 격리 환경(`gateway.isolated_env`) — 자식은 제 코드 뿌리를 앞에 둔다
FIX = json.loads((HERE / "fixtures" / "smoke_live.json").read_text(encoding="utf-8"))


def _child(code, answers, log, argv):
    """자식 — 전송 한 곳만 대역(지시문 머리로 지점을 안다 · 답은 지점별 고정) · 그다음은 `run.py` 그대로(`-c`면 그 코드)."""
    sys.path[:0] = [str(code), str(HERE)]
    from core.llm import gateway as G
    import fake_gateway as FG
    from stub_gateway import minimal
    heads = {p.stem.split("_", 1)[1]: next((ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.startswith("# ")), "\0")
             for p in (code / "prompts").glob("*.md")}

    def _post(url, payload, key, timeout):
        if url.endswith("/embeddings"):
            xs = payload["input"] if isinstance(payload["input"], list) else [payload["input"]]
            cut = lambda x: next((v for k, v in answers.items() if k.startswith("embed@") and k[6:] in x), None)   # noqa: E731 — 그 글만 짧은 벡터(B258 ⓒ)
            return {"data": [{"index": i, "embedding": FG.vec(x)[:cut(x)]} for i, x in enumerate(xs)], "usage": {"prompt_tokens": len(xs)}}
        sm = next((m["content"] for m in payload["messages"] if m["role"] == "system"), "")
        name = next((n for n, h in heads.items() if h in sm), "ping" if not sm else "?")
        with open(log, "a", encoding="utf-8") as f:
            f.write(name + "\n")
        users = [m["content"] for m in payload["messages"] if m["role"] == "user"]
        with open(log + ".in", "a", encoding="utf-8") as f:    # 입력 덤프(B251 — 길의 `in_has`가 잰다)
            f.write(json.dumps(users, ensure_ascii=False) + "\n")
        text = "".join(c for c in users if isinstance(c, str))
        name = next((k for k in answers if k.startswith(name + "@") and k.split("@", 1)[1] in text), name)   # 「지점@입력 글」 — 그 입력만 다른 답(B252)
        rf = (payload.get("response_format") or {}).get("json_schema", {}).get("schema")
        body = json.dumps(answers[name] if name in answers else minimal(rf), ensure_ascii=False) if rf else "pong"   # 답 없는 지점 = 꼴에 맞는 가장 작은 답(B258)
        return {"choices": [{"message": {"content": body}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    G._post = _post
    _mock = G.mock
    G.mock = lambda point, detail="": (open(log, "a", encoding="utf-8").write(point + "\n"), _mock(point, detail))[1]   # mock 갈래도 지점을 적는다(B262)
    os.chdir(code)
    if argv[0] == "-c":
        exec(compile(argv[1], "smoke", "exec"), {"__name__": "__main__"})
    else:
        sys.argv = ["run.py", *argv]
        runpy.run_path(str(code / "run.py"), run_name="__main__")


def _setup(code, out):
    """mock 자식 — 클린 · 두 층 부트스트랩 · 표 doc_type 등록(참조 어댑터 cp.py 사본) · 표본(창작 — 픽스처의 고침 그대로)."""
    sys.path[:0] = [str(code)]
    os.chdir(code)
    import openpyxl
    from core import paths as P
    from core.state import fixtures as FX, init, registry
    from core.state.bootstrap import bootstrap
    init.init(fresh_=True, all_=True)
    for lay in FIX["layers"]:
        bootstrap(lay, echo=False)
    dt = FIX["table"]
    P.ensure(P.adapters(f"{dt}.py")).write_text((FX.ADAPTERS / "cp.py").read_text(encoding="utf-8").replace('"doc_type": "cp"', f'"doc_type": {dt!r}')
                                                .replace('"header_row": 3,', '"sheet": "관리계획서", "header_row": 3,', 1), encoding="utf-8")  # 기존 양식의 시트 이름(B251)
    sc = json.loads(P.fixture_schemas("cp.json").read_text(encoding="utf-8"))
    registry.register(dt, layer=FIX["layers"][0], adapter=f"adapters/{dt}.py", schema=f"schemas/{dt}.json", adapter_version="1.0",
                      approved_by="연기 시험", approved_at="2026-12-16T00:00:00+00:00")
    P.ensure(P.schemas(f"{dt}.json")).write_text(json.dumps({**sc, "doc_type": dt}, ensure_ascii=False, indent=2), encoding="utf-8")
    for t, t2 in ((t, n) for t in FIX["table2"] for n in t.get("names") or [t["name"]]):   # 읽기 코드를 고친 표(B259 ⑦ 사내 생성 꼴 · B260 ⓒ · B263 같은 기본 넷)
        src = (FX.ADAPTERS / "cp.py").read_text(encoding="utf-8")
        for a, b in [('"doc_type": "cp"', f'"doc_type": {t2!r}'), ('"header_row": 3,', '"sheet": "관리계획서", "header_row": 3,'), *t["fix"]]:
            assert a in src, a
            src = src.replace(a, b, 1)
        P.ensure(P.adapters(f"{t2}.py")).write_text(src, encoding="utf-8")
        registry.register(t2, layer=FIX["layers"][0], adapter=f"adapters/{t2}.py", schema=f"schemas/{t2}.json", adapter_version="1.0",
                          approved_by="연기 시험", approved_at="2026-12-16T00:00:00+00:00")
        P.ensure(P.schemas(f"{t2}.json")).write_text(json.dumps({**sc, "doc_type": t2, "fields": {k: {x: y for x, y in v.items() if x != "optional" or not t.get("plain")}
                                                                                              for k, v in sc["fields"].items()}}, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, spec in FIX["samples"].items():
        wb = openpyxl.load_workbook(code / "tests/fixtures/raw" / spec["from"])
        ws = wb.active
        if spec.get("insert"):                               # 열 하나를 끼우고 짝수 행의 값을 그리로(B263 — 한 필드를 두 열이 나눠 읽는 표)
            ws.insert_cols(c := spec["insert"])
            for r in range(4, ws.max_row + 1, 2):
                ws.cell(r, c).value, ws.cell(r, c - 1).value = ws.cell(r, c - 1).value, None
        _ = [ws.unmerge_cells(m) for m in spec.get("unmerge", [])]
        for r in range(3, ws.max_row + 1):
            for a, b in spec.get("swap", []):
                if ws.cell(r, a).coordinate not in ws.merged_cells:
                    ws.cell(r, a).value, ws.cell(r, b).value = ws.cell(r, b).value, ws.cell(r, a).value
            for c in spec.get("blank", []):
                if ws.cell(r, c).coordinate not in ws.merged_cells:
                    ws.cell(r, c).value = None
            if spec.get("new"):
                ws.cell(r, 12).value = spec["new"] if r == 3 else f"메모{r}"
        for c, v in spec.get("rename", {}).items():
            ws.cell(3, int(c)).value = v
        if spec.get("down"):                                 # 헤더를 아래로 — 제목 아래 빈 행 · 병합도 같이(B251)
            mg, k = [m.bounds for m in ws.merged_cells.ranges], spec["down"]
            _ = [ws.unmerge_cells(str(m)) for m in list(ws.merged_cells.ranges)] + [ws.insert_rows(3, k)]
            _ = [ws.merge_cells(start_row=r1 + k * (r1 >= 3), start_column=c1, end_row=r2 + k * (r1 >= 3), end_column=c2) for c1, r1, c2, r2 in mg]
        for a, v in spec.get("cell", {}).items():
            ws[a] = v
        for a, v in spec.get("date", {}).items():            # 엑셀 날짜 칸(B264 ⓐ — 읽으면 datetime)
            ws[a] = __import__("datetime").datetime.fromisoformat(v)
        for c, v in spec.get("head2", {}).items():           # 두 줄 헤더(B259 ⑦) — 한 단 열은 세로 병합 · 위 칸은 `merge`
            ws[f"{c}3"], ws[f"{c}4"] = v if isinstance(v, list) else (v, None)
            _ = None if isinstance(v, list) else ws.merge_cells(f"{c}3:{c}4")
        _ = [ws.merge_cells(m) for m in spec.get("merge", [])]
        if spec.get("image"):                                # 시트 그림 하나(B259 ⑦ — 그림 조각)
            from openpyxl.drawing.image import Image
            from PIL import Image as PI
            PI.new("RGB", (40, 30), (200, 40, 40)).save(Path(out) / "pic.png")
            ws.add_image(Image(str(Path(out) / "pic.png")), spec["image"])
        ws.title = spec.get("sheet", ws.title)
        if spec.get("extra"):                                # 앞에 다른 시트 하나(B251 — 읽음 시트는 등록 입구가 정한다)
            wb.create_sheet(spec["extra"], 0)["A1"] = "참고 메모"
        wb.save(Path(out) / f"{name}.xlsx")
    from pptx import Presentation
    for name, body in FIX.get("decks", {}).items():          # 긴 본문 한 장(B258 — 구조 지도가 불리는 쪽)
        d = Presentation()
        sl = d.slides.add_slide(d.slide_layouts[1])
        sl.shapes.title.text, sl.placeholders[1].text = name, "\n".join(f"{i // 10 + 1}.{i % 10 + 1} {body} {i}" for i in range(100))
        d.save(Path(out) / f"{name}.pptx")


def _pty(argv, env, answers):
    """pty 자식(B259 ⑦ — 사용자처럼) — 화면이 「>」로 멈추면 다음 답 · 답이 다하면 Ctrl-D · (화면 전문, rc)."""
    import pty
    import select
    import time
    pid, fd = pty.fork()
    if pid == 0:
        os.execve(sys.executable, [sys.executable, *argv], {**env, "COLUMNS": "160", "TERM": "xterm"})
    buf, last, i = b"", time.time(), 0
    while i <= len(answers) + 5:
        if select.select([fd], [], [], 0.3)[0]:
            try:
                d = os.read(fd, 65536)
            except OSError:
                break
            buf, last = (buf + d, time.time()) if d else (buf, -1)
            if not d:
                break
        elif time.time() - last > 1.0 and buf.rstrip().endswith(b">"):
            os.write(fd, (answers[i] + "\n").encode("utf-8") if i < len(answers) else b"\x04")
            i, last = i + 1, time.time()
    st = os.waitpid(pid, 0)[1]
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", buf.decode("utf-8", "replace")).replace("\r", ""), os.waitstatus_to_exitcode(st)


def _env(home, **kw):
    from core.llm.gateway import isolated_env
    return {**isolated_env(), "ONTO_MOCK_HOME": str(home), **FIX["live_env"], "ONTO_HOME": str(home), "PYTHONIOENCODING": "utf-8", **kw}


def main(argv):
    code = Path(argv[argv.index("--repo") + 1]).resolve() if "--repo" in argv else HERE.parent
    tmp = Path(tempfile.mkdtemp(prefix="onto_smoke_"))
    from core.paths import MOCK_HOME                     # 층 seed는 mock 자리 이름에만 심긴다(`init.seed_layers`) — 실호출 자식도 같은 폴더를 연다
    home, smp, log = tmp / MOCK_HOME, tmp / "samples", tmp / "calls.log"
    smp.mkdir()
    sub = lambda args, env, inp=None: subprocess.run([sys.executable, str(Path(__file__).resolve()), *args], env=env, cwd=str(code),  # noqa: E731
                                                     capture_output=True, text=True, timeout=900, input=inp,
                                                     stdin=None if inp is not None else subprocess.DEVNULL)   # 길의 `say` — json 통로 답(B253)
    s = sub(["--setup", str(code), str(smp)], {**_env(home), "USE_MOCK": "1"})
    if s.returncode:
        print(f"  [FAIL] 준비 — rc {s.returncode}\n{(s.stdout + s.stderr)[-1500:]}")
        return 1
    fails, out, got, inp = 0, "", collections.Counter(), ""
    for p in FIX["setup_live"] + FIX["paths"]:
        if p.get("args"):
            log.write_text("", encoding="utf-8")
            Path(f"{log}.in").write_text("", encoding="utf-8")
            args = [re.sub(r"\{home([A-Z])\}", lambda m: str(tmp / m[1] / MOCK_HOME), a.replace("{s}", str(smp)).replace("{raw}", str(code / "tests/fixtures/raw")))
                    .replace("{home}", str(home)) for a in p["args"]]
            child = ["--child", str(code), json.dumps(p.get("answers", {}), ensure_ascii=False), str(log), *args]
            env = {**_env(tmp / p["home"] / MOCK_HOME if p.get("home") else home), **p.get("env", {})}   # 다른 상태 폴더(B252 — 두 실행 비교) · 모드(B262)
            if "pty" in p:                                                                # 화면 전문은 단계 전문 파일에(B259 ⑦)
                out, rc = _pty([str(Path(__file__).resolve()), *child], env, p["pty"])
            else:
                r = sub(child, env, "".join(json.dumps({"need": i, "by": "연기", "say": x}, ensure_ascii=False) + "\n"
                                            for i, x in enumerate(p["say"], 1)) if "say" in p else None)
                out, rc = r.stdout + r.stderr, r.returncode
            got = collections.Counter(n for n in log.read_text(encoding="utf-8").split() if n != "ping")
            inp = Path(f"{log}.in").read_text(encoding="utf-8")
        bad = ([f"rc {rc} (기대 {p['rc']})"] if "rc" in p and rc != p["rc"] else []) + \
              [f"{k} 호출 {got.get(k, 0)} (기대 {n})" for k, n in (p.get("calls") or {}).items() if got.get(k, 0) != n] + \
              [f"표지 없음: {h!r}" for h in p.get("has", []) if h not in out] + [f"있으면 안 됨: {h!r}" for h in p.get("not", []) if h in out] + \
              [f"{h!r} {out.count(h)}번 (기대 {n} 이상)" for h, n in p.get("count", {}).items() if out.count(h) < n] + \
              [f"{h!r} {out.count(h)}번 (기대 {n})" for h, n in p.get("once", {}).items() if out.count(h) != n] + [f"입력에 없음: {h!r}" for h in p.get("in_has", []) if h not in inp] + \
              (["Traceback"] if "Traceback" in out else [])
        fails += bool(bad)
        print(f"  [{'FAIL' if bad else 'PASS'}] {p['name']}" + (f"  — {' · '.join(bad)}" if bad else f"  — 호출 {dict(sorted(got.items()))}"))
        if "pty" in p:
            print("\n".join(f"      │ {ln}" for ln in out.splitlines()))
        elif bad:
            print("\n".join("        " + ln for ln in out.strip().splitlines()[-12:]))
    print(f"  연기 시험 — {'FAIL ' + str(fails) if fails else '전부 PASS'} · 코드 {code} · 상태 {tmp if fails else '(지움)'}")
    if not fails:
        shutil.rmtree(tmp, ignore_errors=True)
    return 1 if fails else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        _child(Path(sys.argv[2]), json.loads(sys.argv[3]), sys.argv[4], sys.argv[5:])
    elif sys.argv[1:2] == ["--setup"]:
        _setup(Path(sys.argv[2]), sys.argv[3])
    else:
        sys.exit(main(sys.argv[1:]))
