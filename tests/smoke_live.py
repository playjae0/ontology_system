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


def _ans(v):
    """길의 답 — `{"$": 이름, …}`이면 공용 답(`common`)에 적은 자리만 바꾼 것(같은 표의 긴 답을 길마다 되풀이하지 않는다 — B267)."""
    return {**FIX["common"][v["$"]], **{k: x for k, x in v.items() if k != "$"}} if isinstance(v, dict) and "$" in v else v


def _split(answers, two):
    """표 등록의 고정 답 하나 → **두 답**(B269 — ① 행 찾기 `table_rows` · ② 열 맞추기 `table_map`): 값은 그대로 나누기만 한다 · 두 판단이
    없는 판의 코드(`--repo`)에는 한 답 그대로."""
    out = dict(answers)
    for k, v in answers.items():
        if k.split("@")[0] == "table_map":
            if two:
                out.setdefault("table_rows" + k[9:], {"more": False, "header": v["header"], "data": v["data"], "said": []})
            out[k] = {**({"unread": []} if two else {}), **{x: y for x, y in v.items() if x not in (("header", "data") if two else ("unread",))}}
    return out if two else {k: v for k, v in out.items() if not k.startswith("table_rows")}


def _at(rows, want):
    """**입력의 내용**(B269 — 길의 `in_at`) — `지점#차례`(음수는 뒤에서)마다: `names` 열 이름 목록이 그대로 · 그 이름과 `clean`의 글이 열 재료의
    값 예에 없다 · `has` · `not` · `once`(한 번만) · `col` 열마다 그 사실 · `field` 필드마다 빈 값이 아닌 단서 · `sys` 지시문의 글."""
    bad = []
    for at, w in want.items():
        name, i = at.split("#")
        got = [r for r in rows if r["지점"] == name]
        i = int(i) - (int(i) > 0)
        if not -len(got) <= i < len(got):
            bad.append(f"{at} — 물음이 없다({len(got)}번)")
            continue
        txt, body = got[i]["입력"], json.loads(got[i]["입력"]).get("표본") or {}
        cols = {c["열"]: c for c in body.get("열") or []}
        names, vals = [c.get("이름") for c in cols.values()], json.dumps([c.get("값 예") for c in cols.values()], ensure_ascii=False)
        if "names" in w:
            bad += [f"{at} 열 이름 {names} (기대 {w['names']})"] if names != w["names"] else []
            bad += [f"{at} 값 예에 헤더 {h!r}" for h in w["names"] if h and json.dumps(h, ensure_ascii=False) in vals]
        bad += [f"{at} 열 재료에 {x!r}" for x in w.get("clean", []) if x in json.dumps(list(cols.values()), ensure_ascii=False)]
        bad += [f"{at} 입력에 없음 {x!r}" for x in w.get("has", []) if x not in txt] + [f"{at} 입력에 있음 {x!r}" for x in w.get("not", []) if x in txt]
        bad += [f"{at} {x!r} {txt.count(x)}번" for x in w.get("once", []) if txt.count(x) != 1]
        bad += [f"{at} {c}열 {k} {cols.get(c, {}).get(k)!r} (기대 {v!r})" for c, f in w.get("col", {}).items() for k, v in f.items() if cols.get(c, {}).get(k) != v]
        fs = {x["필드"]: x for x in (body.get("스키마") or []) + [x for x in body.get("구조 필드") or [] if isinstance(x, dict)]}
        bad += [f"{at} 필드 {f!r} 단서 {k} 없음" for f, ks in w.get("field", {}).items() for k in ks if not fs.get(f, {}).get(k)]
        bad += [f"{at} 지시문에 없음 {x!r}" for x in w.get("sys", []) if x not in got[i]["지시문"]]
    return bad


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
        with open(log + ".at", "a", encoding="utf-8") as f:    # 지점마다 입력 · 지시문(B269 — `in_at`)
            f.write(json.dumps({"지점": name, "입력": users[-1] if users and isinstance(users[-1], str) else "", "지시문": sm}, ensure_ascii=False) + "\n")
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
    """mock 자식 — 클린 · 두 층 부트스트랩 · 옛 표 어댑터 등록(참조 어댑터 사본 — 이행 재료) · 표본(창작 — 픽스처의 고침 그대로)."""
    sys.path[:0] = [str(code)]
    os.chdir(code)
    import openpyxl
    from core import paths as P
    from core.state import fixtures as FX, init, registry
    from core.state.bootstrap import bootstrap
    init.init(fresh_=True, all_=True)
    for lay in FIX["layers"]:
        bootstrap(lay, echo=False)
    from cli.register import REVIEW
    fx = [code / "tests/fixtures/raw", code / "tests/fixtures/old_adapters", code / "tests/fixtures/schemas", code / "tests/fixtures/fixtures/schemas", FX.FIXTURE_ADAPTERS]
    find = lambda n: next(d / n for d in fx if (d / n).exists())                       # noqa: E731
    for dt, o in FIX["old_adapters"].items():                # 옛 표 어댑터(.py) 등록 — 이행(B265 ⓗ)의 재료 · 등록 표본은 검수 상태에
        src = re.sub(r'"doc_type": ["\'][^"\']+["\']', f'"doc_type": {dt!r}', find(o["src"]).read_text(encoding="utf-8"), count=1)
        src = src.replace('"header_row": 3,', f'"sheet": {o["sheet"]!r}, "header_row": 3,', 1) if o.get("sheet") else src   # 기존 양식의 시트 이름(B251)
        P.ensure(P.adapters(f"{dt}.py")).write_text(src, encoding="utf-8")
        sc = json.loads(find(o["schema"]).read_text(encoding="utf-8"))
        registry.register(dt, layer=o["layer"], adapter=f"adapters/{dt}.py", schema=f"schemas/{dt}.json", adapter_version="1.0",
                          approved_by="연기 시험", approved_at="2026-12-16T00:00:00+00:00")
        P.ensure(P.schemas(f"{dt}.json")).write_text(json.dumps({**sc, "doc_type": dt, "layer": o["layer"]}, ensure_ascii=False, indent=2), encoding="utf-8")
        P.ensure(REVIEW / dt / "state.json").write_text(json.dumps({"doc_type": dt, "layer": o["layer"], "samples": [str(find(o["sample"]))]},
                                                                   ensure_ascii=False), encoding="utf-8")
    for name, spec in FIX["samples"].items():
        (Path(out) / name).parent.mkdir(exist_ok=True)       # `폴더/이름` — 같은 파일 이름의 다른 표본(B268)
        wb = openpyxl.load_workbook(code / "tests/fixtures/raw" / spec["from"])
        ws = wb.active
        if spec.get("stack"):                                # 데이터 4 ~ 33행을 아래로 되풀이 `[몇 벌, 사이 빈 행 수]` — 더 긴 같은 양식(B267 ⓐ)
            k, gap = spec["stack"]
            mg, n = [m.bounds for m in ws.merged_cells.ranges if m.min_row >= 4], 30 + gap
            for i in range(1, k):
                _ = [ws.cell(r + i * n, c, ws.cell(r, c).value) for r in range(4, 34) for c in range(1, 12) if ws.cell(r, c).value is not None]
                _ = [ws.merge_cells(start_row=r1 + i * n, start_column=c1, end_row=r2 + i * n, end_column=c2) for c1, r1, c2, r2 in mg]
        if spec.get("insert"):                               # 열 하나를 끼우고 짝수 행의 값을 그리로(B263 — 한 필드를 두 열이 나눠 읽는 표)
            ws.insert_cols(c := spec["insert"])
            for r in range(4, ws.max_row + 1, 2):
                ws.cell(r, c).value, ws.cell(r, c - 1).value = ws.cell(r, c - 1).value, None
        _ = [ws.unmerge_cells(str(m)) for m in (list(ws.merged_cells.ranges) if spec.get("unmerge") == "all" else spec.get("unmerge", []))]   # 병합 풀린 꼴(B265 ⓒ)
        for r in range(3, ws.max_row + 1):
            for a, b in spec.get("swap", []):
                if ws.cell(r, a).coordinate not in ws.merged_cells:
                    ws.cell(r, a).value, ws.cell(r, b).value = ws.cell(r, b).value, ws.cell(r, a).value
            for c in spec.get("blank", []):
                if ws.cell(r, c).coordinate not in ws.merged_cells:
                    ws.cell(r, c).value = None
            if spec.get("new"):                              # 새 열 하나 `[열 번호, 헤더]` — 헤더 null이면 헤더 없는 열(B265 ⓑ)
                ws.cell(r, spec["new"][0]).value = spec["new"][1] if r == 3 else f"메모{r}"
        for c, v in spec.get("rename", {}).items():
            ws.cell(3, int(c)).value = v
        if spec.get("down"):                                 # 헤더를 아래로 — 제목 아래 빈 행 · 병합도 같이(B251)
            mg, k = [m.bounds for m in ws.merged_cells.ranges], spec["down"]
            _ = [ws.unmerge_cells(str(m)) for m in list(ws.merged_cells.ranges)] + [ws.insert_rows(3, k)]
            _ = [ws.merge_cells(start_row=r1 + k * (r1 >= 3), start_column=c1, end_row=r2 + k * (r1 >= 3), end_column=c2) for c1, r1, c2, r2 in mg]
        for a, b, v in spec.get("fill", []):                 # 헤더 위를 채운 줄(B269 — 앞 40행 밖의 헤더)
            _ = [ws.cell(r, 1, f"{v} {r}") for r in range(a, b + 1)]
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
        if spec.get("hide"):                                 # 숨긴 시트 하나 더(B267 ⓓ)
            hs = wb.create_sheet(spec["hide"])
            hs["A1"], hs["B2"], hs.sheet_state = "옛 판", "보관", "hidden"
        for i, (n, hid) in enumerate(spec.get("front", [])):  # 앞의 다른 시트 — 숨긴 것은 같은 표의 옛 판(B269 ⓔ)
            x = wb.copy_worksheet(ws) if hid else wb.create_sheet(n)
            x.title, x["A1"], x.sheet_state = n, n, "hidden" if hid else "visible"
            wb.move_sheet(x, i - wb.index(x))
        for n in spec.get("back", []):
            wb.create_sheet(n)["A1"] = n
        if spec.get("csv"):                                  # 같은 표의 CSV — 병합은 보이는 값으로(B267 ⓔ)
            at = {(r, c): (m.min_row, m.min_col) for m in ws.merged_cells.ranges if m.min_row >= 3 for r in range(m.min_row, m.max_row + 1)
                  for c in range(m.min_col, m.max_col + 1)}
            with open(Path(out) / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
                __import__("csv").writer(f).writerows([[ws.cell(*at.get((r, c), (r, c))).value for c in range(1, ws.max_column + 1)]
                                                       for r in range(1, ws.max_row + 1)])
            continue
        wb.save(Path(out) / f"{name}.xlsx")
    from pptx import Presentation
    for name, body in FIX.get("decks", {}).items():          # 긴 본문 한 장(B258 — 구조 지도가 불리는 쪽)
        d = Presentation()
        sl = d.slides.add_slide(d.slide_layouts[1])
        sl.shapes.title.text, sl.placeholders[1].text = name, "\n".join(f"{i // 10 + 1}.{i % 10 + 1} {body} {i}" for i in range(100))
        d.save(Path(out) / f"{name}.pptx")


def _pty(argv, env, answers):
    """pty 자식(B259 ⑦ — 사용자처럼) — 화면이 「>」 · 「):」(시트 역할 관문)로 멈추면 다음 답 · 60초 조용하면 끊는다 · 답이 다하면 Ctrl-D · (화면 전문, rc)."""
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
        elif time.time() - last > 60:                        # 묻지도 끝나지도 않는다 — 걸린 길은 FAIL로 남긴다(B267)
            os.kill(pid, 9)
            break
        elif time.time() - last > 0.5 and buf.rstrip().endswith((b">", b"):")):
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
    fails, out, got, inp, at = 0, "", collections.Counter(), "", []
    two = any((code / "prompts").glob("*_table_rows.md"))
    only = argv[argv.index("--only") + 1] if "--only" in argv else ""           # 고른 길만(개발 중 — 판정 아님)
    for p in FIX["setup_live"] + [x for x in FIX["paths"] if only in x["name"]]:
        if p.get("args"):
            log.write_text("", encoding="utf-8")
            Path(f"{log}.in").write_text("", encoding="utf-8")
            Path(f"{log}.at").write_text("", encoding="utf-8")
            args = [re.sub(r"\{home([A-Z])\}", lambda m: str(tmp / m[1] / MOCK_HOME), a.replace("{s}", str(smp)).replace("{raw}", str(code / "tests/fixtures/raw")))
                    .replace("{home}", str(home)) for a in p["args"]]
            child = ["--child", str(code), json.dumps(_split({k: _ans(v) for k, v in p.get("answers", {}).items()}, two), ensure_ascii=False), str(log), *args]
            env = {**_env(tmp / p["home"] / MOCK_HOME if p.get("home") else home), **p.get("env", {})}   # 다른 상태 폴더(B252 — 두 실행 비교) · 모드(B262)
            if "pty" in p:                                                                # 화면 전문은 단계 전문 파일에(B259 ⑦)
                out, rc = _pty([str(Path(__file__).resolve()), *child], env, p["pty"])
            else:
                r = sub(child, env, "".join(json.dumps({"need": i, "by": "연기", "say": x}, ensure_ascii=False) + "\n"
                                            for i, x in enumerate(p["say"], 1)) if "say" in p else None)
                out, rc = r.stdout + r.stderr, r.returncode
            got = collections.Counter(n for n in log.read_text(encoding="utf-8").split() if n != "ping")
            inp = Path(f"{log}.in").read_text(encoding="utf-8")
            at = [json.loads(x) for x in Path(f"{log}.at").read_text(encoding="utf-8").splitlines()]
        bad = ([f"rc {rc} (기대 {p['rc']})"] if "rc" in p and rc != p["rc"] else []) + \
              [f"{k} 호출 {got.get(k, 0)} (기대 {n})" for k, n in (p.get("calls") or {}).items() if got.get(k, 0) != n] + \
              [f"표지 없음: {h!r}" for h in p.get("has", []) if h not in out] + [f"있으면 안 됨: {h!r}" for h in p.get("not", []) if h in out] + \
              [f"{h!r} {out.count(h)}번 (기대 {n} 이상)" for h, n in p.get("count", {}).items() if out.count(h) < n] + \
              [f"{h!r} {out.count(h)}번 (기대 {n})" for h, n in p.get("once", {}).items() if out.count(h) != n] + [f"입력에 없음: {h!r}" for h in p.get("in_has", []) if h not in inp] + \
              _at(at, p.get("in_at", {})) + (["Traceback"] if "Traceback" in out else [])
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
