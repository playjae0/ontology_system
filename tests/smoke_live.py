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


def _split(answers, two, fix=True):
    """표 등록의 고정 답 하나 → **두 답**(B269 — ① 행 찾기 `table_rows` · ② 열 맞추기 `table_map`): 값은 그대로 나누기만 한다 · 두 판단이
    없는 판의 코드(`--repo`)에는 한 답 그대로."""
    out = dict(answers)
    for k, v in answers.items():
        if k.split("@")[0] == "table_map":
            if two:
                out.setdefault("table_rows" + k[9:], {"more": False, "header": v["header"], "data": v["data"], "said": []})
            out[k] = {**({"unread": []} if two else {}), **({"fix": []} if fix else {}),       # `fix`(B272)가 없는 판의 코드에는 빼고
                      **{x: y for x, y in v.items() if x not in (("header", "data") if two else ("unread",)) and (fix or x != "fix")}}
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
        if spec.get("effect"):                               # 영향분류를 골격에 없는 한 표기로(B272 ⓗ)
            for r in range(4, ws.max_row + 1):
                if ws.cell(r, 7).value:
                    ws.cell(r, 7).value = spec["effect"]
        if spec.get("twice"):                                # 데이터 행마다 한 줄 더 — `[[열 번호, 다른 값]]`(B272 — 대상 하나에 값이 여럿) · 병합은 풀어 채운다
            for m in [m for m in list(ws.merged_cells.ranges) if m.min_row >= 4]:
                v = ws.cell(m.min_row, m.min_col).value
                ws.unmerge_cells(str(m))
                _ = [ws.cell(r, c, v) for r in range(m.min_row, m.max_row + 1) for c in range(m.min_col, m.max_col + 1)]
            rows = [[c.value for c in x] for x in ws.iter_rows(min_row=4, max_row=ws.max_row)]
            for i, x in enumerate(rows):
                y = [next((w.format(i=i + 4) for c, w in spec["twice"] if c == k), v) for k, v in enumerate(x, 1)] if i < spec.get("clash", len(rows)) else x   # `clash` — 앞 몇 행만 다르다(B273 — 부딪치는 비율)
                y = [spec["flip"][1] if k == 4 and v == "both" and i < spec["flip"][0] else v for k, v in enumerate(y, 1)] if "flip" in spec else y      # 둘째 줄의 극성(B273 ⓒ)
                _ = [ws.cell(4 + 2 * i + j, k, v) for j, z in enumerate((x, y)) for k, v in enumerate(z, 1)]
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
    for name, sheets in FIX.get("books", {}).items():       # 시트 여럿 통합문서(B270)
        _book(code, Path(out) / f"{name}.xlsx", sheets, FIX["ops"])
    from pptx import Presentation
    for name, body in FIX.get("decks", {}).items():          # 긴 본문 한 장(B258 — 구조 지도가 불리는 쪽)
        d = Presentation()
        sl = d.slides.add_slide(d.slide_layouts[1])
        sl.shapes.title.text, sl.placeholders[1].text = name, "\n".join(f"{i // 10 + 1}.{i % 10 + 1} {body} {i}" for i in range(100))
        d.save(Path(out) / f"{name}.pptx")
    for h in FIX.get("clean_homes", []):                    # 깨끗한 상태의 복사(B270 — 다른 길의 등록이 섞이지 않는다)
        shutil.copytree(P.home(), P.home().parent / h / P.home().name)


#: CP 표본의 열 — 필드 → 헤더 이름(B270 — 읽은 칸을 원본 엑셀과 견준다)
CP = {"process_group": "공정구분", "process_no": "공정번호", "process_ref": "공정명", "electrode_type": "극성", "설비": "설비", "관리항목": "관리항목",
      "규격": "규격", "측정방법": "측정방법", "대응계획": "대응계획", "context": "적용모델"}


def _book(code, path, sheets, layers):
    """통합문서 하나(B270) — 시트마다 `[이름, 고침]`(고침이 null이면 글 한 칸의 다른 시트): CP01의 열을 **이름으로** 옮긴다 · 병합도 같이.
    고침: mark 글(관리항목마다 붙임) · swap 이름 이름 · ins 자리 이름 · del 이름 · ren 이름 글 · two {이름: 위 글}(두 줄 헤더) · down 행 수 ·
    rep 데이터 차례 [{이름: 글}](되풀이 헤더) · put 칸 글 · tail [글](A열 주석) · rows 행 수 · hide."""
    import openpyxl
    src = openpyxl.load_workbook(code / "tests/fixtures/raw/CP01.xlsx").active
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, ops in sheets:
        ws = wb.create_sheet(title)
        if ops is None:
            ws["A1"], ws["B3"] = f"{title} 메모", "보관"
            continue
        ops = [o for n in ops for o in (layers[n] if isinstance(n, str) else [n])]
        cols = [{"h": src.cell(3, c).value, "v": [src.cell(r, c).value for r in range(4, 34)],
                 "m": [[m.min_row - 4, m.max_row - 4] for m in src.merged_cells.ranges if m.min_row >= 4 and m.min_col == c]} for c in range(1, 12)]
        at = lambda n: next(i for i, x in enumerate(cols) if x["h"] == n)                     # noqa: E731
        down, two, tail = 0, None, []
        for op, *a in ops:
            if op == "mark":
                x = cols[at("관리항목")]
                x["v"] = [f"{v} {a[0]}" if v else v for v in x["v"]]
            elif op == "swap":
                i, j = at(a[0]), at(a[1])
                cols[i], cols[j] = cols[j], cols[i]
            elif op == "ins":
                cols.insert(a[0], {"h": a[1], "v": [f"새 값 {i}" for i in range(len(cols[0]["v"]))], "m": []})
            elif op == "del":
                cols.pop(at(a[0]))
            elif op == "ren":
                cols[at(a[0])]["h"] = a[1]
            elif op == "rows":
                for x in cols:
                    x["v"], x["m"] = x["v"][:a[0]], [[b, min(e, a[0] - 1)] for b, e in x["m"] if b < a[0] - 1]
            elif op == "rep":
                for x in cols:
                    x["v"].insert(a[0], (a[1] if len(a) > 1 else {}).get(x["h"], x["h"]))
                    x["m"] = [[b + (b >= a[0]), e + (e >= a[0])] for b, e in x["m"]]
            elif op == "put":
                ws[a[0]] = a[1]
            elif op == "hide":
                ws.sheet_state = "hidden"
            else:
                down, two, tail = (a[0] if op == "down" else down), (a[0] if op == "two" else two), (a[0] if op == "tail" else tail)
        ws["A1"], h = "Control Plan — 조립공정", 3 + down
        for c, x in enumerate(cols, 1):
            top = (two or {}).get(x["h"])
            ws.cell(h, c).value = top or x["h"]
            if two and top:
                ws.cell(h + 1, c).value = x["h"]
            elif two:
                ws.merge_cells(start_row=h, start_column=c, end_row=h + 1, end_column=c)
            d = h + 1 + bool(two)
            for i, v in enumerate(x["v"]):
                ws.cell(d + i, c).value = v
            _ = [ws.merge_cells(start_row=d + b, start_column=c, end_row=d + e, end_column=c) for b, e in x["m"]]
        for i, t in enumerate(tail):
            ws.cell(d + len(cols[0]["v"]) + i, 1).value = t
    wb.save(path)


def run_py(*argv):
    """`-c` 길에서 명령 하나 — 화면 그대로 · 끝에 `rc N`."""
    sys.argv, rc = ["run.py", *argv], 0
    try:
        runpy.run_path("run.py", run_name="__main__")
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 1 if e.code else 0
        print(e.code if isinstance(e.code, str) else "", end="")
    print(f"\nrc {rc}")


def cells(xlsx, sheet, head, n, skip=(), doc_id=None, last=None, old=False, **names):
    """**읽은 칸 ↔ 원본 엑셀**(B270) — `parsed/<doc_id>.json`의 조각마다 위치(시트 · 행)의 그 행 · 그 이름의 열 글자와 견준다(병합은 보이는 값 ·
    `〃`는 빈 칸 + 맥락 — `old`는 옛 어댑터라 채운 값이고 견주지 않는다) · 데이터 행이 빠지거나 더 들지 않았나까지. `names` — 이름이 다른 필드(`(이름, 몇째)`면 같은 이름의 몇째 · None은 이름 없는 열 · False는 안 읽는 필드)."""
    import openpyxl
    from core import paths as P
    f = P.work("parsed", f"{doc_id or Path(xlsx).stem}.json")
    if not f.is_file():
        return print("칸 없음 — parsed가 없다")
    recs = json.loads(f.read_text(encoding="utf-8"))["records"]
    ws = openpyxl.load_workbook(xlsx)[sheet]
    seen = {(r, c): (m.min_row, m.min_col) for m in ws.merged_cells.ranges for r in range(m.min_row, m.max_row + 1) for c in range(m.min_col, m.max_col + 1)}
    val = lambda r, c: ws.cell(*seen.get((r, c), (r, c))).value                                       # noqa: E731
    flat = lambda v: re.sub(r"[\s,/]+", "", "".join(map(str, v.values() if isinstance(v, dict) else v if isinstance(v, list) else [v])) if v is not None else "")   # noqa: E731
    heads = {}
    for c in range(1, ws.max_column + 1):
        heads.setdefault(val(head, c), []).append(c)
    bad, col = [], {}
    for f_, nm in {**CP, **names}.items():
        if nm is False:                                    # 이 양식이 읽지 않는 필드
            continue
        nm, i = nm if isinstance(nm, tuple) else (nm, 0)
        if len(heads.get(nm, [])) <= i:
            return print(f"칸 다름 — 헤더 {head}행에 {nm!r}가 없다")
        col[f_] = heads[nm][i]
    rows = [r for r in range(head + 1, (last or ws.max_row) + 1) if r not in skip and any(val(r, c) for c in col.values())]
    got = [x["source_locator"] for x in recs]
    if got != [f"{sheet}!R{r}" for r in rows]:
        bad.append(f"위치 {got[:2]} … {got[-1:]} {len(got)}개(기대 {sheet}!R{rows[0]} … R{rows[-1]} {len(rows)}개)")
    for x in recs:
        s, r = x["source_locator"].rsplit("!R", 1)
        for f_, c in col.items():
            v = val(int(r), c) if s == sheet else None
            a, b = flat(x.get(f_)), "" if v == "〃" else flat(v)           # 공정 칸은 골격 이름으로 태깅된 값이다(칸의 글 안에 있다)
            if not (old and v == "〃") and a != b and not (f_ == "process_ref" and a and a in b):
                bad.append(f"R{r} {f_} {x.get(f_)!r} ≠ {v!r}")
    print(f"칸 다름 {len(bad)} — {' · '.join(bad[:3])}" if bad or len(recs) != n else f"칸 맞음 {len(recs)}행 · {sheet}", f"(조각 {len(recs)} · 기대 {n})")


def same(a, b):
    """두 문서의 조각이 위치 말고 글자까지 같은가(필드 차례 · 맥락 표지까지)."""
    from core import paths as P
    x, y = ([{k: ({f: c["value"] for f, c in v.items()} if k == "carried" else v) for k, v in r.items() if k not in ("source_locator", "record_id")}
             for r in json.loads(P.work("parsed", f"{d}.json").read_text(encoding="utf-8"))["records"]] for d in (a, b))
    print("조각 같음" if json.dumps(x, ensure_ascii=False) == json.dumps(y, ensure_ascii=False) else "조각 다름", a, b)


def frozen(tag, *dirs):
    """상태 파일 바이트(`data` · `registry` … 아래 전부) — 같은 `tag`로 두 번 부르면 견준다."""
    import hashlib
    from core import paths as P
    now = {str(p.relative_to(P.home())): hashlib.sha256(p.read_bytes()).hexdigest() for d in dirs for p in sorted((P.home() / d).rglob("*")) if p.is_file() and p.suffix != ".lock"}
    f = P.home().parent / f"frozen_{tag}.json"
    if not f.exists():
        return f.write_text(json.dumps(now), encoding="utf-8") and None
    was = json.loads(f.read_text(encoding="utf-8"))
    print("바이트 그대로" if was == now else f"바이트 바뀜 {sorted(k for k in {**was, **now} if was.get(k) != now.get(k))[:4]}")


def graph(tag):
    """그래프 한 장(이름으로 — 노드 · 엣지 · 큐) — 같은 `tag`로 두 번 부르면 견준다."""
    from core import paths as P
    from core.state import store
    from core.state.world import World
    w = World()
    nm = {n["id"]: f"{lay}:{n['canonical']}" for lay, n in w.nodes()}
    now = [sorted(f"{lay}:{n['canonical']}|{n['category']}|{json.dumps(n.get('attrs') or {}, ensure_ascii=False, sort_keys=True)}" for lay, n in w.nodes()),
           sorted(f"{e['rel']}|{nm.get(e['src'])}|{nm.get(e['dst'])}" for g in w.graphs.values() for e in g.edges),
           sorted(f"{x['kind']}|{x.get('doc_id')}" for x in store.read(store.QUEUE, []))]
    f = Path(tag) if "/" in tag else P.home().parent / f"graph_{tag}.json"      # 파일 자리를 주면 다른 상태 폴더와 견준다(B273 ⓘ)
    if not f.exists():
        return f.write_text(json.dumps(now), encoding="utf-8") and None
    print("그래프 같음" if json.loads(f.read_text(encoding="utf-8")) == json.loads(json.dumps(now)) else "그래프 다름", [len(x) for x in now])


def draft_diff(dt):
    """등재된 스키마 ↔ 판단의 첫 초안(`common.pf`) — 다른 필드 · 관계(B272)."""
    from core import paths as P
    got, pf = json.loads(P.schemas(f"{dt}.json").read_text(encoding="utf-8")), FIX["common"]["pf"]
    want = {x["name"]: {k: v for k, v in x.items() if k != "name" and v} for x in pf["fields"]}
    off = [f for f in dict.fromkeys([*want, *got["fields"]]) if want.get(f) != {k: v for k, v in got["fields"].get(f, {}).items() if v}]
    pairs = lambda es: [(e["from"], e["relation"], e["to"]) for e in es]      # noqa: E731
    print(f"다른 필드 {off} · 관계 {'같음' if pairs(got['edges']) == pairs(pf['edges']) else '다름'}")
    _ = [print(f, {k: v for k, v in got["fields"].get(f, {}).items() if v}) for f in off]


def respec(dt, f, **kw):
    """등록된 스키마의 필드 하나를 사람이 고친 꼴로(들여쓰기 2 — 있던 글자가 지켜지나를 잰다 · B272)."""
    from core import paths as P
    p = P.schemas(f"{dt}.json")
    s = json.loads(p.read_text(encoding="utf-8"))
    s["fields"][f].update(kw)
    p.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


def schema_text(dt, keep=False):
    """스키마 파일의 글자 — `keep`이면 떠 두고 아니면 떠 둔 것과 줄마다 견준다(B272)."""
    from core import paths as P
    p, q = P.schemas(f"{dt}.json"), P.home() / f"keep_{dt}.txt"
    if keep:
        return shutil.copy(p, q)
    d = [x for x in __import__("difflib").ndiff(q.read_text(encoding="utf-8").splitlines(), p.read_text(encoding="utf-8").splitlines()) if x[0] in "+-"]
    print("바뀐 줄", sum(x[0] == "+" for x in d), *d, "", p.read_text(encoding="utf-8"), sep="\n" if d else " ")


def landed(xlsx, col, field):
    """원본의 그 열의 서로 다른 값 가운데 **그래프에 든 수** · 그 문서의 `spec_conflict` 수(B273) — 속성은 노드의 값 · 서술은 청크."""
    import openpyxl
    from core import paths as P
    from core.state import store
    from core.state.world import World
    want = {str(v).strip() for v in (x.value for x in openpyxl.load_workbook(xlsx).active[col][3:]) if v}
    w = World()
    got = {str(y.get("value")).strip() for _lay, n in w.nodes() for y in (n.get("attrs") or {}).get(field) or []}
    txt = "".join(p.read_text(encoding="utf-8") for p in sorted((P.home() / "data").rglob("chunk*")) if p.is_file())
    n = sum(1 for v in want if v in got or v in txt)
    print(f"값 {n} / {len(want)} · spec_conflict {sum(x['kind'] == 'spec_conflict' for x in store.read(store.QUEUE, []))}")


def kill(argv, when="", out=""):
    """**검사(킷)가 죽는다**(B273 ⓔ) — `when="offer"`면 푸는 법을 대 볼 때만 · `out="half"`면 출력이 중간에 끊긴다."""
    import threading
    from cli.register import gate
    real = gate._run_kit

    def dead(*a):
        r = real(*a)
        if when == "offer" and threading.current_thread() is threading.main_thread():
            return r
        cut = r.stdout[:r.stdout.index("⑤")] if out == "half" else ""
        return subprocess.CompletedProcess([], 1, "\n".join(x for x in cut.splitlines() if "[FAIL]" not in x), "Traceback (…)\nMemoryError: 창작 예외")
    gate._run_kit = dead
    run_py(*argv)


def basis(doc_id):
    """문서 대장의 선택 근거."""
    from core.state import store
    print("대장 근거 —", json.dumps((store.read(store.DOC_REGISTRY, {}).get(doc_id) or {}).get("routing"), ensure_ascii=False))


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
    fix = any("`fix`" in p.read_text(encoding="utf-8") for p in (code / "prompts").glob("*_table_map.md"))
    only = argv[argv.index("--only") + 1] if "--only" in argv else ""           # 고른 길만(개발 중 — 판정 아님)
    for p in FIX["setup_live"] + [x for x in FIX["paths"] if any(o in x["name"] for o in only.split("|"))]:
        if p.get("args"):
            log.write_text("", encoding="utf-8")
            Path(f"{log}.in").write_text("", encoding="utf-8")
            Path(f"{log}.at").write_text("", encoding="utf-8")
            args = [re.sub(r"\{home([A-Z])\}", lambda m: str(tmp / m[1] / MOCK_HOME), a.replace("{s}", str(smp)).replace("{raw}", str(code / "tests/fixtures/raw")))
                    .replace("{home}", str(home)) for a in p["args"]]
            child = ["--child", str(code), json.dumps(_split({k: _ans(v) for k, v in p.get("answers", {}).items()}, two, fix), ensure_ascii=False), str(log), *args]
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
              ([f"LLM 호출 {sum(got.values())} (기대 {p['total']})"] if "total" in p and sum(got.values()) != p["total"] else []) + \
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
