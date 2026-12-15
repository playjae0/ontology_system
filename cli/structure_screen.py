# -*- coding: utf-8 -*-
"""칸 0.3 · 2.4 — **구조 확인** — 시트마다 새 길의 목차(머리 · 무시 · 제목 · 청크 경계 · 역할)를 보이고 사람이 **힌트**(그 시트만 다시 판단)와
**명령**(비상구 — 코드가 바로)을 준다 (B119 ③ · B216 · B232 · B234 · B236).

    파싱 끝 (산문 · 구조가 섰을 때)
      ├ 약한 구조 신호 · 시트 사이 처분 갈림 — 늘 · 비대화형이면 기록(인입 기록 · `show summary`)에 남기고 진행
      └ `--step`이면 시트마다 목차 · 표시를 보이고 묻는다: `c` 확정(`@tree`) · `q` 멈춤 · 명령(`_CMDS` — LLM 0 · 그 자리 검사 → 기록 → 그 시트만
        다시) · 그 밖의 글은 그 시트의 힌트(그 시트만 다시 판단 · 반복 줄 처분이 바뀌면 같은 줄이 있는 뒤 시트도 다시 볼지 묻는다)

행 명령은 `registry/structure_fixes.json`(등록 단)에 동사째 — 파싱 · 재구축이 재생한다.

**덱 구조 표**(PPT — B125 ③ · B151 ④): 번호 · 슬라이드 · 제목 · 초안(placeholder) · 이어짐 · 다루는 것 · 공정(문서 표기 → 골격) · 고침
`<번호> 공정 <a,b|없음>`(문서 표기 — 덱 글 안) · `<번호> 다루는 것 <글>` · `<번호> 제목 <글>` · `<번호> 이어짐 <슬라이드|없음>` · `개요 <글>`
→ 같은 기록 파일의 `@덱` 프레임 → 다시 파싱(LLM 0). 덱 표 다음(PDF는 그 자리)에 **판독 표**(B156 ③ — `cli/reading_screen`).
"""
from __future__ import annotations

from cli import _screen
from core.build import structure as ST
from core.llm import gateway

DECK_PROMPT = ("   [계속 c / 멈춤 q / 고침 <번호> 공정 <a,b|없음> · <번호> 다루는 것 <글> · <번호> 제목 <글> · "
               "<번호> 이어짐 <슬라이드|없음> · 개요 <글>] ")
DECK_HELP = ("   c(ㅊ)는 계속 · q(ㅂ)는 멈춤 · 고침은 「<번호> 공정 <표기>,<표기>」(덱에 적힌 표기 그대로 · 없음) · 「<번호> 다루는 것 <말>」 · "
             "「<번호> 제목 <그 슬라이드 글>」 · 「<번호> 이어짐 <앞 슬라이드 번호|없음>」 · 「개요 <한 단락>」 — 다시 친다")
PROMPT = "   [확정 c / 멈춤 q / 고칠 말 그대로 / 명령(비상구)] "
HELP = ("   c(ㅊ)는 이 시트 확정 · q(ㅂ)는 멈춤 · 고칠 말을 그대로 치면 그 시트의 힌트 — 그 시트만 다시 판단(앞 결과 + 그 시트 힌트 전부) · "
        "명령(「R3 머리」 · 「R1~R2 무시」 · 「R7 부모 R5」 · 「R5 제목 아님」 · 「R5 역할 묶음」 …)은 바로 걸린다 — 다시 친다")
SPREAD_ASK = "   같은 줄이 있는 시트 {n}개({names})도 이 판단으로 다시 볼까 [y/N] "
_R = r"[Rr](\d+)"
#: **명령 꼴**(B216 ① — LLM 0) — 행 명령은 여섯 동사(`structure_edit.WHATS`)
_CMDS = (
    (rf"{_R}\s*~\s*{_R}\s+(붙임|무시|나눔)", lambda m: {"what": m[3], "row": min(int(m[1]), int(m[2])), "to_row": max(int(m[1]), int(m[2]))}),
    (rf"{_R}\s+머리\s*줄?", lambda m: {"what": "머리", "row": int(m[1])}),
    (rf"{_R}\s+(묶음|주제)", lambda m: {"what": "역할", "row": int(m[1]), "role": m[2]}),
    (rf"{_R}\s+붙임\s+{_R}", lambda m: {"what": "붙임", "row": min(int(m[1]), int(m[2])), "to_row": max(int(m[1]), int(m[2]))}),
    (rf"{_R}\s+제목\s*아님", lambda m: {"what": "제목 뺌", "row": int(m[1])}),
    (rf"{_R}\s+제목", lambda m: {"what": "제목 더함", "row": int(m[1])}),
    (rf"{_R}\s+부모\s+{_R}", lambda m: {"what": "부모 바꿈", "row": int(m[1]), "parent": int(m[2])}),
    (rf"{_R}\s+역할\s+(\S+)", lambda m: {"what": "역할", "row": int(m[1]), "role": m[2]}),
    (rf"{_R}\s+대상(?:\s+(.+))?", lambda m: {"what": "대상", "row": int(m[1]), "name": m[2]}),
)


def parse_command(answer):
    """구조 확인 입력 줄 → 명령(`{what, row, …}` + `said`) · 명령 꼴이 아니면 None(힌트)."""
    import re
    a = re.sub(r"\s+", " ", re.sub(r"[Rr]\s*(\d+)\s*", lambda m: f"R{m[1]} ", answer)).strip()   # 너그럽게 — `R 3` · `r3` · `R3주제` (B218 ④)
    for pat, make in _CMDS:
        m = re.fullmatch(pat, a)
        if m:
            return {**make(m), "said": answer.strip()}
    return None


def _command(res, doc_id, name, cmd, refresh, frames):
    """명령 하나(B216 ① — LLM 0) → 그 자리 검사(`structure_edit.replay` — 파싱 · 재구축과 같은 함수) → 기록 → 그 시트만 다시 → 바뀐 수 한 줄 ·
    걸리면 이유 한 줄 — `(res, 적용?)`."""
    from core.build import structure_edit as SE
    from parser.struct_rule import FRAME_ROW
    fr = res.report["structure"]["프레임"][name]
    labs = fr.get("labels") or []
    row, heads, order = cmd["row"], {h["row"]: h for h in fr.get("headings") or []}, [x["row"] for x in labs]
    if cmd["what"] == "제목 더함" and "parent" not in cmd:   # 부모는 앞 제목의 부모(그 형제로 선다 — 다른 자리면 `부모` 명령)
        up = [r for r in order[:order.index(row)] if r in heads and r != FRAME_ROW] if row in order else []
        cmd = {**cmd, "parent": heads[up[-1]].get("parent") if up else None}
    fx = ST.merge_fix(ST.fixes_of(doc_id).get(name, {}).get(row), {k: v for k, v in cmd.items() if k not in ("said", "row")})
    _h, _j, took, bad = SE.replay(doc_id, name, labs, fr.get("headings") or [], fr.get("joins") or [], {row: fx})
    why = bad[0]["버림"] if bad else (None if took else "이미 그대로")
    if why:
        print(f"   {cmd['said']} — " + (f"바뀐 것 없음 — {why} → 직접: {_direct(cmd, fr)}" if why == "이미 그대로" else f"버림: {why}"))
        return res, False
    ST.record_fix(doc_id, name, row, fx)
    old = _snap(res)                                     # 그 시트만 다시 세우기는 같은 `res`를 고친다 — 앞 판을 떠 둔다
    new = refresh(res, name)
    if new.ok:
        line, n = _delta(old, new, name)
        print(f"   {cmd['said']} — " + ("적용 · " + line if n else f"바뀐 것 없음 — 적용한 나무가 앞과 같다 → 직접: {_direct(cmd, fr)}"))
        if cmd.get("what") == "역할":                    # 딱지만 바뀐다 — 나무를 옮기는 명령을 말한다 (B218 ④)
            nxt = next((r for r in order if r > row and r in heads), None)
            print(f"   역할만 바뀜 — 부모 · 청크 경로 그대로 · 아래를 이 밑으로: R{row} 머리 · R{nxt or '<k>'} 부모 R{row}")
    return new, True


def _snap(res):
    import copy
    import types
    return types.SimpleNamespace(report=copy.deepcopy(res.report), envelope={"chunks": list((res.envelope or {}).get("chunks") or [])})


def _delta(old, new, name):
    """명령 뒤 바뀐 수 한 줄 — `목차 줄 n 바뀜 · 청크 a → b`(줄 = 제목이 되거나 빠지거나 부모 · 역할 · 이름이 바뀐 줄)."""
    from cli import split_report as SR
    fo, fn = (((r.report or {}).get("structure", {}).get("프레임") or {}).get(name) or {} for r in (old, new))
    a, b = ({h["row"]: (h.get("parent"), h.get("role"), h.get("name")) for h in d.get("headings") or []} for d in (fo, fn))
    ja, jb = ({(j.get("from_row"), j.get("to_row"), j.get("what")) for j in d.get("joins") or []} for d in (fo, fn))
    d = sum(1 for r in set(a) | set(b) if a.get(r) != b.get(r))
    x, y = len(SR.chunks_of(old.envelope, name)), len(SR.chunks_of(new.envelope, name))
    return f"목차 줄 {d} 바뀜 · 청크 {x} → {y}", d + (x != y) + len(ja ^ jb)


def _direct(cmd, fr):
    """바뀐 것 없음의 직접 명령 제안(B222 ③) — 같은 단이면 상대 줄의 부모로 · 꼴 부모면 그 줄로 · 아니면 행 명령 꼴."""
    r = cmd.get("rule") or cmd
    a, b, p = r.get("row"), r.get("same_as_row"), r.get("parent_row") or r.get("parent")
    hs = {h["row"]: h for h in fr.get("headings") or []}
    p = hs[b].get("parent") if isinstance(b, int) and b in hs else p
    return f"R{a} 부모 R{p}" if isinstance(p, int) else f"R{a} 제목 · R{a} 부모 R<m>"


def weak_lines(weak):
    return [f"   [약한 구조] 시트 '{fr}' — " + " · ".join(sig) for fr, sig in (weak or {}).items()]


def print_deck(rows, block=None):
    """덱 구조 표(B125 ③) — 슬라이드마다 한 줄 · 공정 칸은 덱 블록의 문서 표기 → 골격(md와 같은 손 `envelope_md.procs_cell`) ·
    `*` = 사람이 고친 칸이 있다."""
    from cli.envelope_md import procs_cell
    by = {s.get("slide"): s for s in (block or {}).get("slides") or []}
    t = _screen.Table([("번호", 4, True), ("슬라이드", 8, True), ("제목", 30, False), ("초안", 20, False), ("이어짐", 6, True),
                       ("다루는 것", 20, False), ("공정", 24, False)], flex=2, keep=(5,))
    for r in rows:
        s = by.get(r["슬라이드"]) or {"processes": r.get("공정")}
        t.row([r["번호"], r["슬라이드"], (r.get("제목") or "—") + ("*" if r.get("by") else ""),
               "" if r.get("제목") == r.get("초안") else (r.get("초안") or "(없음)"),
               r.get("이어짐") or "", ("(개체 없음) " if r.get("개체없음") else "") + (r.get("다루는것") or ""),
               procs_cell(s)],
              [None, "aux", "warn" if r.get("by") else None, "aux", "aux", None, None])
    t.end()
    print("   초안 = placeholder 제목(덱 구조와 같으면 비운다) · 공정 — 문서 표기 · `→` 골격에 맞음 · (?) 안 맞음(그래프 단계에서 "
          "해소 · 큐) · — = 판정 없음(경로 · 문서 좌표) · * = 사람이 고쳤다")


def parse_deck_fix(answer, rows, text=None):
    """덱 고침 → `(슬라이드 번호 · 0 = 덱 개요, 고침)` · 못 읽으면 None. 공정은 **문서 표기**이고 덱 글(`text` — `core.build.deck.deck_text`
    · 덱 판단의 검사와 같은 글 · 같은 정규화) 안이어야 한다(B151 ④ — 골격 검사 0)."""
    toks = answer.split()
    if len(toks) >= 2 and toks[0] == "개요":
        return 0, {"overview": " ".join(toks[1:])}
    if len(toks) < 3 or not toks[0].isdigit():
        return None
    row = next((r for r in rows if r["번호"] == int(toks[0])), None)
    if row is None:
        return None
    if toks[1:3] == ["다루는", "것"] and len(toks) > 3:
        return row["슬라이드"], {"subject": " ".join(toks[3:])}
    rest = " ".join(toks[2:])
    if toks[1] == "제목":
        return row["슬라이드"], {"title": rest}
    if toks[1] == "이어짐":
        if rest == "없음":
            return row["슬라이드"], {"continues": None}
        return (row["슬라이드"], {"continues": int(rest)}) if rest.isdigit() and int(rest) < row["슬라이드"] else None
    if toks[1] == "공정":
        names = [] if rest == "없음" else [x.strip() for x in rest.replace("·", ",").split(",") if x.strip()]
        from core.build import deck as DK
        out = [x for x in names if text is None or DK.in_text(x, text)]
        if len(out) < len(names):
            print("   덱 글에 없는 표기 — " + " · ".join(x for x in names if x not in out) + " (덱에 적힌 표기 그대로 친다)")
            return None
        return row["슬라이드"], {"processes": out}
    return None


def deck_text_of(env):
    """덱 고침 검사의 글 — 원본을 다시 읽어 덱 입력과 같은 글(`deck_input` → `deck_text` · LLM 0)."""
    from core.build import deck as DK
    from parser import deck as PD, reader
    try:
        return DK.deck_text(PD.deck_input(reader.read(str((env or {}).get("source_path")))))
    except Exception:                                    # noqa: BLE001 — 못 읽으면 검사 없이(사람의 고침)
        return None


def _deck_gate(res, doc_id, dk, reparse):
    """덱 구조 표를 보이고 묻는다 — `(res, 계속?)` · 고치면 기록하고 다시 파싱한다(LLM 0 — 보존분 위에 고침)."""
    from core.build import deck as DK
    text = deck_text_of(res.envelope)
    while True:
        print_deck(dk.get("표") or [], (res.envelope or {}).get("deck"))
        _screen.say("   " + _screen.branch_line("덱", doc_id), "aux")      # 덱 갈래의 사용량 · 누계 (B139 ⑤)
        got = _screen.answer(DECK_PROMPT, "go", eof=True, need=_screen.need("ingest.deck", "덱 구조"), other=lambda a: parse_deck_fix(a, dk.get("표") or [], text),
                             hint=DECK_HELP)
        if got is True or got is False:
            if got is False:
                print("   멈춤 — 덱 구조까지(파싱 산출 parsed/ · 덱 구조 보존분은 남았다 · 그래프 쓰기 0)")
            return res, got
        slide, fix = got
        DK.record_fix(doc_id, slide, fix)
        print(f"   고침 — " + ("덱 개요" if slide == 0 else f"슬라이드 {slide}") + f" {', '.join(fix)} · "
              f"기록 {ST.fixes_path().name} · 다시 파싱한다(LLM 0)")
        res = reparse()
        if not res.ok:
            return res, False
        dk = (res.report or {}).get("deck") or {}


def _reading_gate(res, doc_id, reparse):
    """판독 표(B156 ③) — 봉투에 판독 블록이 있을 때만(없으면 그대로 계속)."""
    if not (res.envelope or {}).get("reading"):
        return res, True
    from cli import reading_screen as RS
    return RS.gate(res, doc_id, reparse)


def _sheet_answer(answer):
    """묻는 줄의 답 — 명령 꼴이면 명령(B216 ①) · 그 밖의 글은 힌트(문서 규칙 · B130 ④)."""
    a = answer.strip()
    cmd = parse_command(a) if a else None
    return ("cmd", cmd) if cmd else (("hint", a) if a else None)


def _print_tree(doc_id, name, fr, res):
    """한 시트(B232 ③) — 머리 한 줄 · 머리 · 무시 · 들여쓰기 목차(`✂` 청크 경계 · 행 범위 · 역할 대상 · 묶음 · 설명) · 표시(`?` unsure ·
    `!` 형식 버림 · `~` 일관성 · `코드 분할(크기)`) · 「경계 없음」 · 앞 판단 수 · 옛 길 확정 참고 줄."""
    import re
    from cli import split_report as SR
    from core.build import sheet_tree as STT
    from parser.struct_rule import BY_CONFIRMED, BY_KEPT
    t, labs, chunks = fr.get("tree") or {}, fr.get("labels") or [], SR.chunks_of(res.envelope, name)
    heads = [{**h, "role": "설명" if h.get("role") == "주제" else h.get("role")} for h in fr.get("headings") or []]
    u = t.get("usage") or {}                         # 그 시트 몫 호출 · 입출력 토큰 (B234 ④)
    by = {BY_CONFIRMED: "확정 재생(LLM 0)", BY_KEPT: "재사용(LLM 0)"}.get(
        fr.get("by"), f"LLM 호출 {t.get('calls', 0)} · 입력 {u.get('prompt', 0):,} · 출력 {u.get('completion', 0):,}")
    _screen.say(f"   ── 구조 확인 — 시트 '{name}' · {by} · 제목 {len(heads)} · 청크 {len(chunks)} · 힌트 {len(fr.get('hints') or [])}"
                + (f" · 앞 판단 {len(t['ref'])}줄" if t.get("ref") else ""), "head")
    cells = STT.rows_of(fr, labs)
    ign = [f"R{j['from_row']}~R{j['to_row']}" for j in fr.get("joins") or [] if j.get("what") == "무시"]
    print(f"   머리 {next((f'R{r}' for r, c in cells.items() if c == '머리'), '없음')} · 무시 {' · '.join(ign) or '없음'}")
    flag = {}
    for k, xs in (("?", t.get("unsure")), ("!", t.get("dropped")), ("~", t.get("marks"))):
        for x in xs or []:
            for r in x.get("rows") or [x.get("row")]:
                flag.setdefault(r, []).append(f"{k} {x.get('why') or ''}".strip())
    code = {i for i, c in enumerate(chunks, 1) if (c.get("meta") or {}).get("char_cap_part")}     # 코드가 크기로 나눈 조각 (B234 ②)
    for ln in SR.toc_lines(name, {**fr, "headings": heads}, chunks):
        m, c = re.search(r"(\d+)행 ", ln), re.search(r"✂ 청크 (\d+)", ln)
        ln += ("  " + " · ".join(flag[int(m[1])]) if m and not c and int(m[1]) in flag else "") + (
            " · 코드 분할(크기)" if c and int(c[1]) in code else "")
        print("   " + ln)
    rest = [f"{' · '.join(v)} (R{r})" for r, v in flag.items() if r not in {h["row"] for h in heads}]
    if rest:
        print("   표시 — " + " / ".join(rest))
    if t.get("no_cut"):
        _screen.say(f"   {STT.NO_CUT}(cut 0 — 시트 한 청크)", "warn")
    for ln in SR.old_line(doc_id, name, fr):                 # 옛 길 확정 참고 — 앞 판단으로 실렸다 · 다른 줄 수 (B236 ③)
        print("   " + ln)


def _tree_hint(doc_id, name, fr, val, res, refresh):
    """힌트(B232 ③) — 그 시트 힌트에 쌓고 **그 시트만** 다시 판단 · 다시 세워 봉투에 갈아 끼운다(`refresh` — 다른 시트 판단 · 진행 줄 0 ·
    B234 ③ · 앞 판단은 참고로 다시 싣는다 — B236 ②)."""
    from core.build import sheet_tree as STT
    STT.add_hint(doc_id, name, val, base=fr.get("hints") or [])
    if fr.get("confirmed"):
        print(f"   확정을 비켜 둔다 — 시트 '{name}'(c면 새 결과로 덮는다 · q면 그대로)")
    print(f"   힌트(그 시트) — 시트 '{name}'만 다시 판단한다(앞 결과 + 그 시트 힌트 {len(STT.hints_of(doc_id, name))})")
    u0 = gateway.usage_total()
    res = refresh(res, name)
    _screen.say(f"   다시 판단 끝 — {_screen.usage_line(u0)}", "aux")
    return res


def _spread(doc_id, name, before, res, refresh, later):
    """**번지기 — 사람이 고른다**(B236 ②) — 힌트로 고친 결과가 반복 줄의 처분을 바꿨으면 같은 줄이 있는 뒤 시트(아직 확정 전)를 이 시트의 새
    판단을 앞 판단으로 싣고 다시 볼지 묻는다(`y` — 그 시트들만 다시 · 힌트는 각 시트 것 그대로 · `N`(기본) — 그 시트만)."""
    from core.build import sheet_tree as STT
    frs = res.report["structure"]["프레임"]
    fr = frs.get(name) or {}
    targets = [f for f in STT.spread_of(name, before, fr, frs) if f in later]
    if not targets or not _screen.answer(SPREAD_ASK.format(n=len(targets), names=" · ".join(targets)), "yes", eof=False,
                                            need=_screen.need("ingest.structure.spread", "구조 번짐", sheet=name)):
        return res
    res_ = STT.result_of((fr.get("tree") or {}).get("result"))
    u0 = gateway.usage_total()
    for f in targets:
        STT.SPREAD[(doc_id, f)] = [(name, fr.get("labels") or [], res_, "사람 힌트")]
        res = refresh(res, f)
    _screen.say(f"   번지기 끝 — 시트 {len(targets)} 다시 판단 · {_screen.usage_line(u0)}", "aux")
    return res


def _reflect(doc_id, name, before, fr):
    """반영 줄 — `힌트 n — 바뀐 줄 k · R3 머리 ✓ · R1~R2 무시 ✓` · `R3 머리 ✗(그대로 R1)`."""
    from core.build import sheet_tree as STT
    labs = fr.get("labels") or []
    a, b = STT.rows_of(before, labs), STT.rows_of(fr, labs)
    hs = STT.hints_of(doc_id, name)
    print(f"   힌트 {len(hs)} — 바뀐 줄 {sum(1 for r in b if a.get(r) != b[r])}" + "".join(f" · {x}" for x in STT.reflect(hs, fr, labs)))


def _md(doc_id, env):
    from cli import envelope_md as EM
    return EM.write(doc_id, env)


def gate(res, doc_id, reparse, *, ask=True, layers=None, refresh=None):
    """파싱 끝의 **구조 확인**(B126 ③ · B132 ⑦) — `(res, 계속?)`. `--step`이면 시트마다 전부 보이고(목차 · 청크 경계 · 표시 — 같은 내용을
    `export/split_<doc_id>.md`에) 묻는다: `c` 이 시트 확정(기록 → 재구축 재생) → 다음 시트 · `q` 멈춤 · 힌트 · 명령 → 그 시트만 다시
    (`refresh`). `reparse`는 덱 · 판독 고침(PPT · PDF)의 다시 파싱."""
    from core.state.bootstrap import coord_layer
    coord_in = coord_layer() in (layers or [coord_layer()])
    res, go = _gate_loop(res, doc_id, reparse, ask, layers, coord_in, refresh)
    if res.ok and go:
        md_of(doc_id, res)
    return res, go


def md_of(doc_id, res):
    """**구조 확인 md를 쓰는 한 자리**(B141 ① — `--step`이 아니어도 · 배치 · 재구축도 이 길) — 봉투에 구조 블록(엑셀 · Word) · 덱
    블록(PPT)이 있으면 봉투만 읽어 `export/split_<doc_id>.md`(`cli/envelope_md.write` — B143 ④ · B146 ②)와 그 자리 한 줄 · 블록이
    없으면(표 · 고정 규칙) 쓰지 않는다."""
    from core import paths
    md = _md(doc_id, res.envelope)
    if md:
        _screen.say(f"   구조 확인 md — {paths.show(md)}(목차 · 청크 경계 — 문서마다)", "aux")
    return md


def _gate_loop(res, doc_id, reparse, ask, layers, coord_in, refresh=None):
    from core.build import sheet_tree as STT
    from parser.struct_rule import labels_hash
    pos, again, before = 0, False, None
    while True:
        if not res.ok:                       # 고친 뒤 다시 파싱이 실패했다 — 진행하지 않는다
            print("   다시 파싱 실패 — " + "; ".join(f["reason"] for f in res.failures)[:200])
            return res, False
        st = (res.report or {}).get("structure")
        dk = (res.report or {}).get("deck")
        if dk and not st:                    # PPT — 덱 구조 표 (B125 ③) → 판독 표 (B156 ③)
            if not ask:
                return res, True
            res, go = _deck_gate(res, doc_id, dk, reparse)
            return _reading_gate(res, doc_id, reparse) if go and res.ok else (res, go)
        if not st:                           # PDF 등 덱 · 구조 블록이 없는 쪽 문서 — 판독 표만 (B156 ③)
            return _reading_gate(res, doc_id, reparse) if ask else (res, True)
        weak = ST.weak(st, (res.envelope or {}).get("chunks") or [], coord_in)
        frs = st.get("프레임") or {}
        if pos == 0 and not again and before is None:
            for ln in weak_lines(weak) + [f"   [처분 갈림] {x}" for x in STT.split_lines(frs)]:   # 시트 사이 처분 갈림 (B236 ②)
                _screen.say(ln, "warn")
        res.envelope.setdefault("context", {})["structure"] = {**ST.counts(st), "약한": weak}
        frames = list(frs)
        if not ask or pos >= len(frames):
            return res, True
        name = frames[pos]
        fr = frs[name]
        if not again:
            _print_tree(doc_id, name, fr, res)
            if before is not None:
                _reflect(doc_id, name, before, fr)
                res = _spread(doc_id, name, before, res, refresh, frames[pos + 1:])
                fr = res.report["structure"]["프레임"][name]
        again, before = False, None
        md = _md(doc_id, res.envelope)
        got = _screen.answer(PROMPT, "go", eof=True, other=_sheet_answer, hint=HELP, need=_screen.need("ingest.structure.sheet", "시트 구조"))
        if got is False:
            print("   멈춤 — 구조까지(파싱 산출 parsed/ · 재사용 기록은 남았다 · 그래프 쓰기 0)")
            return res, False
        if got is True:
            if not fr.get("confirmed"):              # 확정 기록 재생 그대로면 다시 쓰지 않는다
                ST.confirm(doc_id, name, {**fr, "labels": labels_hash(fr.get("labels") or [])}, STT.hints_of(doc_id, name) or fr.get("hints"))
            print(f"   확정 — 시트 '{name}' · 기록 {ST.confirmed_path().name} · md {md.name if md else '-'}"
                  + (f" · 다음 시트 '{frames[pos + 1]}'" if pos + 1 < len(frames) else ""))
            pos += 1
            continue
        kind, val = got
        if kind == "cmd":
            res, done = _command(res, doc_id, name, val, refresh, frames)
            again = not done
            continue
        before, res = fr, _tree_hint(doc_id, name, fr, val, res, refresh)
