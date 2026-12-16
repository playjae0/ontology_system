# -*- coding: utf-8 -*-
"""칸 1.4 — **변형 등록의 컬럼 대응표**(B250 · 문서 6 §6.5) — LLM은 뜻(이 열이 기존 어느 열인가)만 제안 · 코드는 사실과 조립(가장 가까운
변형의 읽기 코드에 대응표 값을 채운다 — 코드 생성 0 · 예외 길만 생성) · 사람은 한 화면에서 확정."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from core import matcher, paths
from core.llm import gateway
from core.state import fixtures, store
from cli import _screen
from cli.register import REVIEW, _load, _save_state, _state, gate, variant as V, write_file
from cli.register import draft as draft_mod
from parser import normalizer, preflight as pf
from parser.namefold import key

FILE, SKIP, NONE, TAGS = "column_map.json", "안 읽음", "없음", "가나다라마바사아자차카타파하"
MARK, _CELL = "# ── 컬럼 대응표가 채운다 (B250)", re.compile(r"^[A-Z]{1,3}[0-9]+$")
ROLE = {"anchor": "좌표", "entity": "대상", "attribute": "속성", "content": "내용", "meta": "정보"}
#: 예외 길(가장 가까운 양식의 읽기 코드로 이 표를 못 읽을 때)의 생성 지시에 싣는 문단 — 고정
EXCEPT = ("스키마는 고정이다 — 고칠 수 있는 것은 열 대응 · 안 읽음 · 헤더 행뿐이다. 열 대응은 사람이 확정한 컬럼 대응표 그대로 "
          "(review/<변형>/column_map.json) — 이 표를 읽는 코드만 새로 쓴다.")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["rows"], "properties": {"rows": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["field", "header", "confidence", "reason"], "properties": {
        "field": {"type": "string"}, "header": {"type": ["string", "null"]}, "confidence": {"type": "number"}, "reason": {"type": "string"}}}}}}


def path(work):
    return REVIEW / work / FILE


def _tag(r, th):                                       # 줄 표지 — 필수가 비면 막고 · LLM 제안의 확신이 `match_threshold` 아래면 확인
    return ("  ← 필수, 비어 있음" if r["required"] and not r["이번 헤더"] else "  ← 확인" if r["근거"] == "LLM" and (r["확신"] or 0) < th else "")


def _vals(raw, exp, col, n=3):
    """그 열의 값 예 — 데이터 첫 행부터 빈 칸을 건너뛴 앞 `n`개(병합을 편 칸)."""
    sh = pf.sheet_of(raw, exp)[0] or {}
    cells, d = normalizer.expand_merged(sh), int(exp.get("data_start_row") or 1)
    return [str(v) for v in (cells.get(f"{col}{r}") for r in range(d, int(sh.get("max_row") or 0) + 1)) if str(v or "").strip()][:n]


def _role(field, sc):
    """스키마의 role · category · attr_name(대응표 꼴 그대로) — 스키마 필드 · 공용 블록 필드 · 그 밖(구조)."""
    f = (sc.get("fields") or {}).get(field)
    if f is None:
        blocks = json.loads(paths.blocks().read_text(encoding="utf-8"))
        f = next((b[field] for n, b in blocks.items() if not n.startswith("_") and isinstance(b, dict) and field in b), None)
    f = f or {"role": "구조"}
    return {"role": f.get("role"), "category": f.get("category") or f.get("target_category") or f.get("attach_to_field"), "attr_name": f.get("attr_name")}


def _says(r):                                          # 역할을 말로 — 속성(관리항목 · spec)
    return ROLE.get(r["role"], r["role"] or "") + (f"({r['category']}" + (f" · {r['attr_name']}" if r["attr_name"] else "") + ")" if r["category"] else "")


def _header(raw, exp0, vr, ask):
    """① 헤더 행 — 코드 후보(B240 — 사실에서)가 하나면 그것 · 고를 목록이면 지금의 물음 한 번(`variant.ask_header`) · 없으면 기존 그대로."""
    c, _why = pf.header_candidate(raw, {**exp0, "columns": {}})        # 기존 열문자는 이 양식의 사실이 아니다 — 행 사실로만
    if c and "header_row" in c:
        hr = c["header_row"]
        return (hr[0] if hr[0] == hr[1] else hr), c["data_start_row"]
    if not c or ((pf.span(exp0.get("header_row")) or (0, 0))[1] in c["ends"] and exp0.get("data_start_row") in c["data"]
                 and pf.label_columns(raw, exp0)):
        return exp0.get("header_row"), exp0.get("data_start_row")      # 기존 자리가 후보 안이고 그 행에 이름이 서면 그대로(물음 0)
    if ask and V.ask_header(vr["work"], st := {"adapter": vr["nearest"]["adapter"]}, [vr["sample"]]):
        t = {x["key"]: json.loads(x["value"]) for x in st["instructions"][-1]["told"]}
        return t["header_row"], t["data_start_row"]
    return exp0.get("header_row"), exp0.get("data_start_row")


def build(vr, sample, raw, ask=True):
    """대응표를 채운다 — ① 헤더 행 ② 이름 같음(코드 · LLM 0) ③ 남은 열만 LLM ④ 코드 검사(목록 밖 · 겹침은 그 줄을 비움 · 결함 로그)
    ⑤ 남은 이번 헤더는 안 읽음 · 문서 정보 칸(셀 주소 값)은 같은 패턴을 헤더 위에서 찾는다."""
    near = draft_mod._at(vr["nearest"]["adapter"])
    exp0 = _load(near, "cm_near").ADAPTER.get("expects") or {}
    hr, ds = _header(raw, exp0, {**vr, "sample": sample}, ask)
    exp = {**exp0, "header_row": hr, "data_start_row": ds}
    lab = pf.label_columns(raw, exp)
    heads = sorted(lab, key=lambda h: (len(lab[h][0]), lab[h][0]))
    old = (V.pairs(near) or ([], {}))[1]
    sc = json.loads(draft_mod._at(vr["schema"]).read_text(encoding="utf-8"))
    req = exp0.get("required") or [f for f, d in (sc.get("fields") or {}).items() if not d.get("optional")]
    dt, nm = vr["doc_type"], vr["nearest"]["name"]
    ost = _state(dt if nm == "기본" else V.work(dt, nm)) or {}
    oraw = draft_mod.read_sample(ost["samples"][0]) if (ost.get("samples") and Path(ost["samples"][0]).is_file()) else None
    rows = []
    for f, c in (exp0.get("columns") or {}).items():
        h0 = next((h for h, x in old.items() if x == f), f)
        rows.append({"field": f, "기존 헤더": h0, **_role(f, sc), "required": f in req, "이번 헤더": None, "근거": None, "확신": None,
                     "까닭": "", "기존 값": _vals(oraw, exp0, c) if oraw and isinstance(c, str) else []})
    byk = {key(h): h for h in heads}
    for r in (r for r in rows if key(r["기존 헤더"]) in byk):
        r.update({"이번 헤더": byk[key(r["기존 헤더"])], "근거": "이름 같음", "확신": 1.0})
    used = {r["이번 헤더"] for r in rows if r["이번 헤더"]}
    rest, free = [r for r in rows if not r["이번 헤더"]], [h for h in heads if h not in used]
    if rest and free:
        data = {"기존 열": [{"field": r["field"], "헤더": r["기존 헤더"], "역할": _says(r), "값 예": r["기존 값"]} for r in rest],
                "이번 열": [{"헤더": h, "값 예": _vals(raw, exp, lab[h][0])} for h in free],
                "이름이 같아 이미 짝지은 열": [{"field": r["field"], "헤더": r["이번 헤더"]} for r in rows if r["이번 헤더"]]}
        mk = fixtures.FIXTURE_ADAPTERS / f"{vr['work']}@colmap.json"     # mock 답 — 없으면 빈 답(남은 열은 사람이 채운다)
        ans = gateway.ask("column_map", "column_map", data, SCHEMA, mock=lambda: json.loads(mk.read_text(encoding="utf-8")) if mk.exists() else {"rows": []})
        by, seen, bad = {r["field"]: r for r in rest}, {}, []
        for a in (ans or {}).get("rows") or []:
            h, f = a.get("header"), a.get("field")
            if f not in by or h is None:
                bad += [] if f in by else [f"field {f!r}"]
                continue
            if h not in free or h in seen:
                bad.append(f"{f} → {h!r}" + (" (헤더 목록 밖)" if h not in free else f" ({seen.get(h)}와 겹침)"))
                by[seen.pop(h)].update({"이번 헤더": None, "근거": None, "확신": None}) if h in seen and h in free else None
                continue
            seen[h] = f
            by[f].update({"이번 헤더": h, "근거": "LLM", "확신": max(0.0, min(1.0, float(a.get("confidence") or 0))), "까닭": str(a.get("reason") or "")[:80]})
        if bad:
            store.append_defect(f"컬럼 대응 — {vr['work']} LLM 답 버림 {len(bad)}: " + " · ".join(bad[:5]))
    used = {r["이번 헤더"] for r in rows if r["이번 헤더"]}
    return {"doc_type": dt, "work": vr["work"], "기존": nm, "기존 헤더 수": len(exp0.get("header_labels") or old), "표본": Path(str(sample)).name,
            "header_row": hr, "data_start_row": ds, "rows": rows, "이번 헤더": {h: _vals(raw, exp, lab[h][0]) for h in heads},
            "extra": [{"헤더": h, "처분": SKIP} for h in heads if h not in used], "cells": _cells(raw, exp0, hr), "판": _ver(sample)}


def _ver(sample):
    return {"지시문": gateway.prompt_version("column_map"), "표본": hashlib.sha256(Path(str(sample)).read_bytes()).hexdigest()[:16]}


def _cells(raw, exp0, hr):
    """문서 정보 칸 — 셀 주소 값의 `expects` 키(`…_cell`)마다 같은 패턴(`…_pattern`)을 헤더 위 행에서 찾는다 · 패턴이 없으면 같은 칸이 비지 않았나."""
    cells, top = (pf.sheet_of(raw, exp0)[0] or {}).get("cells") or {}, (pf.span(hr) or (1, 1))[0]
    def hit(k, v):
        pat = exp0.get(k[:-5] + "_pattern") if k.endswith("_cell") else None
        return next((a for a, t in cells.items() if int(re.sub(r"\D", "", a)) < top and t and (re.search(pat, str(t)) if pat else a == v)), None)
    return {k: {"기존": v, "이번": hit(k, v)} for k, v in exp0.items() if isinstance(v, str) and _CELL.match(v)}


def load(work, sample=None):
    """저장된 대응표 — `sample`이 오면 판(지시문 · 표본)이 같을 때만."""
    m = json.loads(path(work).read_text(encoding="utf-8")) if path(work).is_file() else None
    return m if m and (sample is None or m.get("판") == _ver(sample)) else None


def save(m):
    write_file(path(m["work"]), json.dumps(m, ensure_ascii=False, indent=2, default=store.plain) + "\n")


def counts(m):
    """(확인 줄 수, 필수 비어 있음 줄 수) — 확인 = LLM 제안의 확신이 `match_threshold` 아래."""
    t = [_tag(r, matcher.threshold()) for r in m["rows"]]
    return sum("확인" in x for x in t), sum("필수" in x for x in t)


def screen(m):
    """한 화면 — 기존 컬럼 이름 · 역할 ↔ 이번 문서 컬럼 이름(열문자 · 열마다 물음 0)."""
    th, sp = matcher.threshold(), pf.span(m["header_row"]) or (m["header_row"],) * 2
    out = [f"■ 컬럼 대응 — 기존 {m['기존']}(헤더 {m['기존 헤더 수']}) ↔ 이번 {m['표본']}(헤더 {len(m['이번 헤더'])}) · "
           f"헤더 {sp[0] if sp[0] == sp[1] else f'{sp[0]}~{sp[1]}'}행 · 데이터 {m['data_start_row']}행부터",
           f"  {_screen.pad('#', 3)}{_screen.pad('기존 컬럼', 14)}{_screen.pad('역할', 20)}→ {_screen.pad('이번 컬럼', 14)}{_screen.pad('근거', 10)}확신"]
    for i, r in enumerate(m["rows"], 1):
        conf, tag = (f"{r['확신']:.2f}" if r["확신"] is not None else ""), _tag(r, th)
        out.append(f"  {_screen.pad(i, 3)}{_screen.pad(r['기존 헤더'], 14)}{_screen.pad(_says(r), 20)}→ "
                   f"{_screen.pad(r['이번 헤더'] or f'({NONE})', 14)}{_screen.pad(r['근거'] or '', 10)}{conf}{tag}")
        if "확인" in tag:
            out.append(f"       기존 표본: {' · '.join(r['기존 값'][:2]) or '—'}   이번 표본: {' · '.join(m['이번 헤더'].get(r['이번 헤더']) or [])[:40] or '—'}")
        out += [f"       {r['주의']}"] if r.get("주의") else []
    ex = "  ".join(f"{TAGS[i % len(TAGS)]}. {e['헤더']}" for i, e in enumerate(m["extra"]) if e["처분"] == SKIP)
    out.append("  이번 문서에만 있는 컬럼(안 읽음으로 둔다): " + (ex or "없음"))
    out += [f"  문서 정보 칸: {k} — 기존 {c['기존']} → 이번 {c['이번'] or '못 찾음'}" for k, c in m["cells"].items()]
    out.append("  고칠 줄만 — 예: 3=공정명 · 5=없음 · 가=4   (Enter = 이대로 확정 · n = 다른 종류의 문서)")
    return out


def fix(m, line):
    """고칠 줄 — `번호=이번 컬럼 이름`(헤더 목록에서 같은 정규화로 · 하나일 때만) · `번호=없음` · `가=번호` · `<칸 키>=<칸>` — 못 알아들은 조각 목록."""
    heads, bad = list(m["이번 헤더"]), []
    for piece in (p.strip() for p in re.split(r"[·,]", line) if p.strip()):
        a, _eq, b = (x.strip() for x in piece.partition("="))
        if a in m["cells"] and _CELL.match(b):
            m["cells"][a]["이번"] = b
            continue
        if a and a[0] in TAGS and b.isdigit():          # 가=4 — 안 읽음 헤더를 4번 줄로
            i = TAGS.index(a[0])
            a, b = b, (m["extra"][i]["헤더"] if i < len(m["extra"]) else "\0")
        hit = [h for h in heads if key(h) == key(b)] if b != NONE else [None]
        if not (_eq and a.isdigit() and 1 <= int(a) <= len(m["rows"]) and len(hit) == 1):
            bad.append(piece)
            continue
        for r in m["rows"]:
            if hit[0] and r["이번 헤더"] == hit[0]:
                r.update({"이번 헤더": None, "근거": None, "확신": None})
        m["rows"][int(a) - 1].update({"이번 헤더": hit[0], "근거": "사람" if hit[0] else None, "확신": 1.0 if hit[0] else None, "주의": None})
    m["extra"] = [{"헤더": h, "처분": SKIP} for h in heads if h not in {r["이번 헤더"] for r in m["rows"]}]
    return bad


def _confirm(m):
    """화면 고리 — True(확정) · 정수(끝 rc) · 비대화형은 묻지 않는다(확인 · 필수 0이면 확정) · 같은 답이 두 번이면 파일을 남기고 멈춘다."""
    last = None
    while True:
        print("\n".join(screen(m)))
        chk, req = counts(m)
        if not _screen.interactive():
            if not ((warn := sum(bool(r.get("주의")) for r in m["rows"])) or chk or req):
                return True
            print(f"   확인 필요 {chk}줄 · 필수 비어 있음 {req}줄" + (f" · 관문 주의 {warn}줄" if warn else "") + f" — 확정하지 않았다 · 대응표 {paths.show(path(m['work']))}\n"
                  f"   ▶ 다음 줄 — 그 파일의 '이번 헤더'를 고치고(고친 줄은 근거 '사람') 같은 명령을 다시 친다 · 또는 --io json 통로로 답한다")
            return 1
        a = _screen.answer("   고칠 줄 > ", "text", eof=None, need=_screen.need("register.variant", "컬럼 대응", doc_type=m["work"]))
        if a is not None and a == last:
            return print(f"   같은 답이 두 번이다 — 대응표 {paths.show(path(m['work']))}를 남기고 멈춘다") or 1
        last = a
        if a is None or a.lower() == "n":
            print(f"   다른 종류의 문서 — 새 doc_type(--as) · 스키마 판(--schema-only)\n   ▶ python -m cli.register generate {m['doc_type']} <층> <표본...> --as <새이름>   또는   … --schema-only")
            return 1 if a is None else 0
        if a:
            for b in fix(m, a):
                print(f"   못 알아들은 조각: {b!r} — 이번 헤더에 하나로 서지 않는다 · 다시 친다")
            save(m)
            continue
        if not req:
            return _three(m) if any(r.get("주의") for r in m["rows"]) else True
        print(f"   필수가 비어 있다 {req}줄 — 확정하지 않는다")


def _three(m):
    """G4L 줄을 맞다고 했다 — 한 물음: ① 새 doc_type ② 스키마 판 ③ 그 컬럼을 안 읽음(그 필드 없이 다시)."""
    print("   이 양식은 기존 스키마로 담을 수 없다 — ① 새 doc_type ② 스키마 판 ③ 그 컬럼을 안 읽음")
    a = _screen.answer("   고른다 [1/2/3] > ", "text", eof=None, need=_screen.need("register.variant", "담을 수 없음", doc_type=m["work"]))
    if a == "3":
        _ = [r.update({"이번 헤더": None, "근거": None, "확신": None, "주의": None}) for r in m["rows"] if r.get("주의")]
        fix(m, "")
        save(m)
        return _confirm(m)
    return print(f"   ▶ python -m cli.register generate {m['doc_type']} <층> <표본...> " + ("--schema-only" if a == "2" else "--as <새이름>")) or 1


def assemble(m, vr, raw):
    """어댑터 조립 — 가장 가까운 변형의 읽기 코드를 작업 사본으로 · 채움 구획에 헤더 행 · 데이터 첫 행 · columns(헤더 → 열문자) · 문서 정보 칸 ·
    안 읽음(변형 재료 — 관문 입구가 열문자로) · 스키마는 등록 판 바이트 그대로(`variant.settle`)."""
    near = draft_mod._at(vr["nearest"]["adapter"])
    src = near.read_text(encoding="utf-8").split(gate._FILLED_MARK)[0].split(V._ENF)[0].split(MARK)[0].rstrip("\n")
    lab = pf.label_columns(raw, {**(_load(near, "cm_asm").ADAPTER.get("expects") or {}), "header_row": m["header_row"]})
    m["columns"] = {r["field"]: lab[r["이번 헤더"]][0] for r in m["rows"] if r["이번 헤더"]}
    body = {"header_row": m["header_row"], "data_start_row": m["data_start_row"], "columns": m["columns"],
            **{k: c["이번"] for k, c in m["cells"].items() if c["이번"]}}
    ad = REVIEW / m["work"] / "adapter.py"
    write_file(ad, src + "\n\n" + MARK + "\n" + "\n".join(f"ADAPTER[\"expects\"][{k!r}] = {v!r}" for k, v in body.items()) + "\n")
    V._keep(m["work"], "unmappable", [{"field": e["헤더"], "kind": "excluded", "reason": "컬럼 대응표 — 안 읽음"} for e in m["extra"]])
    save(m)
    return V.settle(m["work"], ad, None)


def run(vr, samples, layer, pkg):
    """변형 등록 — 대응표 → 한 화면 → 조립 → 기계 관문 → 검수 재료 · 관문 FAIL은 같은 화면으로(재생성 0) · 예외 길만 생성."""
    work, raw = vr["work"], draft_mod.read_sample(samples[0])
    m = load(work, samples[0]) or build(vr, samples[0], raw)
    _ = [r.pop("주의", None) for r in m["rows"]]          # 관문 주의는 이번 관문이 다시 잰다(파일을 고친 뒤 다시 친 길)
    save(m)
    while True:
        if (ok := _confirm(m)) is not True:
            return ok
        ad, sc = assemble(m, vr, raw)
        st = {"doc_type": work, "layer": layer, "samples": [str(s) for s in samples], "hint": pkg["human"]["hint"], "adapter": str(draft_mod._rel(ad)),
              "schema": str(draft_mod._rel(sc)), "revision": 0, "instructions": [], "revise_of": None}
        _save_state(work, st)
        if gate.machine_gate(work, st, samples, pkg, fix=False) == "PASS":
            return gate._finish_generate(work, st, samples, pkg, verdict="PASS")
        fails = gate.fail_lines(st.get("harness_out") or "")
        if "G39" in [c for c, _l, _d in fails]:
            store.append_defect(f"컬럼 대응 — {work} 조립한 어댑터가 G39(관문 결함 — 대응표는 스키마 밖 키를 내지 않는다)")
            return print("   [결함] 대응표로 조립한 어댑터가 G39 — 관문 자체 결함이다(대응표는 스키마 밖 키를 내지 않는다) · 멈춘다") or 1
        g4l = [re.search(r"attribute 열 '([^']+)'.*?값이 갈리는 대상 (\d+) / 잴 수 있는 대상 (\d+)", s) for d in (x[2] for x in fails if x[0] == "G4L")
               for s in d.split(" ‖ ")]
        for g, r in ((g, r) for g in filter(None, g4l) for r in m["rows"] if r["field"] == g[1]):
            r["주의"] = f"← 이번 컬럼 '{r['이번 헤더']}'은 한 대상에 값이 여럿(대상 {g[3]}개 중 {g[2]}) — 대응이 맞나?"
        if not any(g4l):
            return _exception(m, st, samples, pkg, fails)
        save(m)


def _exception(m, st, samples, pkg, fails):
    """다른 FAIL — 가장 가까운 양식의 읽기 코드로 이 표를 못 읽었다 · 한 번 묻고 예외 길(지금의 LLM 어댑터 생성 · 지시에 고정 문단)."""
    code, label, detail = fails[0] if fails else ("", "판정 줄 없음", "")
    print(f"   가장 가까운 양식의 읽기 코드로 이 표를 읽지 못했다 — {code} {label}" + (f": {detail[:120]}" if detail else ""))
    go = _screen.interactive() and _screen.answer("   예외 길 — LLM이 이 표를 읽는 코드를 새로 쓴다(스키마 고정 · LLM 호출) [y/N] > ", "yes", eof=False,
                                                 need=_screen.need("register.variant", "예외 길", doc_type=m["work"]))
    if not go:
        return print("   ▶ 다음 줄 — 같은 명령을 대화형으로 다시 치고 예외 길을 고른다 · 또는 새 doc_type(--as)") or 1
    st["revision"] = 1
    inst = EXCEPT + "\n\n[관문 판정 원문]\n" + "\n".join(f"[FAIL] {c} {l}" + (f" — {d}" if d else "") for c, l, d in fails)
    st["instructions"] = [{"n": 1, "instruction": inst, "at": store._now(), "by": "자동(예외 길)"}]
    print(f"   → 예외 길 지시 — 보낸 문면 그대로:\n" + "\n".join(f"     {ln}" for ln in inst.splitlines()))
    ad, sc = draft_mod.draft(m["work"], 1, instruction=inst, history=st["instructions"])
    if ad is None:
        return print(f"   예외 길 초안을 얻지 못했다 — fixture '{m['work']}_rev1' 없음") or 1
    st["adapter"], st["schema"] = str(draft_mod._rel(ad)), str(draft_mod._rel(sc))
    _save_state(m["work"], st)
    return gate._finish_generate(m["work"], st, samples, pkg)
