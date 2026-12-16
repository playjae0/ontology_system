# -*- coding: utf-8 -*-
"""칸 0.3 · 2.4 — **판독 표**(B156 ③) — `--step`의 구조 관문(PPT는 덱 표 다음 · PDF는 그 자리)에서 쪽마다 한 줄을 보이고 묻는다.

    번호(쪽) · 슬라이드 · 쪽 요약 앞부분 · 그림 · 관계 · 버림 · 상태(부름 · 재사용 · 출처 · 건너뜀 · 지움 · 사람 힌트)
    `c` 계속 · `q` 멈춤 · `<번호> 다시 <힌트>`(그 장만 힌트를 넣어 다시 판독 — 힌트는 보존 열쇠에 · 다른 장은 재사용) ·
    `<번호> 지움`(그 장 판독을 쓰지 않는다 — 봉투에 지움 표시) · `<번호> 자세히 <그림 id>`(그 그림을 원본으로) ·
    `<번호> 빼기 <그림 id>`(그 그림 원본 0 — 사람이 뺌 · B168 ③)

고침은 `registry/structure_fixes.json`의 `@판독` 프레임(덱 고침 `@덱`과 같은 파일 · 같은 꼴 — 재파싱 · 재구축이 재생) → 다시 파싱.
`--split-only --step`이면 판독까지 보고 고친 뒤 구조까지에서 멈춘다(추출 0 · 그래프 쓰기 0).
"""
from __future__ import annotations

from cli import _screen
from cli import reading_md as RM

PROMPT = "   [계속 c / 멈춤 q / 고침 <번호> 다시 <힌트> · <번호> 지움 · <번호> 자세히|빼기 <그림 id> · 옛판 다시] "
#: 옛 판 쪽만 다시 읽는 고침(B228 ③) · 그 쪽 「다시」의 힌트 글(새 판 지시문 그대로 읽으라는 뜻 — 사람 힌트가 아니다)
OLD_AGAIN, OLD_HINT = "옛판 다시", "옛 판 판독 — 지금 판 지시문으로 다시 읽는다"
HELP = ("   c(ㅊ)는 계속 · q(ㅂ)는 멈춤 · 고침은 「<번호> 다시 <힌트>」(그 장만 힌트를 넣어 다시 읽는다 — 다른 장은 재사용) · "
        "「<번호> 지움」(그 장 판독을 쓰지 않는다) · 「<번호> 자세히 <그림 id>」(캡처로 본 그림을 원본으로) · 「<번호> 빼기 <그림 id>」"
        "(읽은 그림의 원본을 뺀다) · 「옛판 다시」(옛 판 — 언급 대상 없음 쪽만 새 판으로 다시 읽는다) — 번호는 표의 쪽 번호 · "
        "그림 id는 split md의 상자 id · 다시 친다")


def _state(e):
    if e.get("deleted"):
        return "지움(사람)"
    if e.get("skipped"):
        return f"건너뜀 — {e['skipped']}"
    s = ("재사용" if e.get("reused") else "부름") + f" · {e.get('source') or '—'}" + (" · 옛 판 — 언급 대상 없음" if e.get("old") else "")
    return s + (f" · 힌트 「{e['hint'][:20]}」" if e.get("hint") else "") + (" · 실패" if e.get("failed") else "")


def print_table(env):
    """판독 표 — 쪽마다 한 줄(봉투의 판독 블록 그대로)."""
    t = _screen.Table([("번호", 4, True), ("슬라이드", 8, True), ("쪽 요약", 40, False), ("그림", 4, True), ("관계", 4, True),
                       ("대상", 4, True), ("연결", 5, True), ("버림", 4, True), ("상태", 26, False)], flex=2, keep=(8,))
    for e in RM.pages(env):
        t.row([e["page"], e.get("slide") or "", RM.short(e), len(e.get("figures") or []), len(e.get("relations") or []),
               len(e.get("objects") or []), _linked(env, e), sum((e.get("dropped") or {}).values()), _state(e)],
              [None, "aux", None, None, None, None, None, "warn" if e.get("dropped") else "aux",
               "warn" if e.get("deleted") or e.get("failed") else "aux"])
    t.end()
    print("   쪽 요약 — 판독이 낸 요약의 앞부분(근거 상자 id는 md) · 전문은 export/split_<doc_id>.md의 [판독] · "
          "추출 · 그래프는 판독을 쓰지 않는다(메타 — 나란히 보는 자리)")


def _linked(env, e):
    """연결 칸 — 이은 대상 수/언급 대상 수(B228 ③) · 연결 기록이 없으면 빈칸."""
    lk = RM.link_of(env, e)
    return f"{sum(1 for i in lk['items'] if any(x.get('canonical') for x in i['links']))}/{len(lk['items'])}" if lk else ""


def parse_fix(answer, env):
    """판독 고침 → `(쪽 번호, 고침)` · 못 읽으면 None. 번호는 판독 표의 쪽 번호(판독 블록에 있는 쪽만)."""
    from parser.reading import AGAIN, DELETE, DETAIL, DROP
    toks = answer.split()
    if answer.strip() == OLD_AGAIN:                    # 옛 판 쪽만 새 판으로 다시 읽는다(B228 ③)
        olds = [e["page"] for e in RM.pages(env) if e.get("old")]
        return (OLD_AGAIN, olds) if olds else None
    if len(toks) < 2 or not toks[0].isdigit():
        return None
    page = int(toks[0])
    if RM.entry(env, page=page) is None:
        return None
    if toks[1] == DELETE and len(toks) == 2:
        return page, {"action": DELETE}
    if toks[1] == AGAIN and len(toks) > 2:
        return page, {"action": AGAIN, "hint": " ".join(toks[2:])}
    if toks[1] in (DETAIL, DROP) and len(toks) == 3 and toks[2] in _pictures(env, page):
        return page, {"action": toks[1], "box": toks[2]}
    return None


def _pictures(env, page):
    """그 쪽 그림 상자 id(봉투 상자 목록)."""
    pg = next((x for x in (env.get("boxes") or {}).get("pages") or [] if x.get("page") == page), {})
    return {b["id"] for b in pg.get("boxes") or [] if b.get("kind") == "picture"}


def gate(res, doc_id, reparse):
    """판독 표를 보이고 묻는다 — `(res, 계속?)` · 고치면 기록하고 다시 파싱한다(그 장만 다시 · 다른 장 LLM 0)."""
    from core.build import reading as RD
    from core.build import structure as ST
    while True:
        print_table(res.envelope or {})
        _screen.say("   " + _screen.branch_line("쪽 판독", doc_id), "aux")      # 판독 갈래의 사용량 · 누계
        got = _screen.answer(PROMPT, "go", eof=True, other=lambda a: parse_fix(a, res.envelope or {}), hint=HELP,
                             need=_screen.need("ingest.reading", "판독"))
        if got is True or got is False:
            if got is False:
                print("   멈춤 — 판독까지(파싱 산출 parsed/ · 판독 보존분은 남았다 · 그래프 쓰기 0)")
            return res, got
        page, fix = got
        if page == OLD_AGAIN:                          # 옛 판 쪽마다 「다시」(다른 쪽 재사용 · 판독 비용이 다시 든다)
            print(f"   옛판 다시 — 옛 판 쪽 {len(fix)}개({' · '.join(map(str, fix))})를 새 판으로 다시 판독한다(판독 비용이 다시 든다 · 다른 쪽 재사용)")
            for p in fix:
                RD.record_fix(doc_id, p, {"action": "다시", "hint": OLD_HINT})
            res = reparse()
            if not res.ok:
                return res, False
            continue
        RD.record_fix(doc_id, page, fix)
        print(f"   고침 — 쪽 {page} {fix['action']}" + (f" 「{fix['hint']}」" if fix.get("hint") else "")
              + (f" {fix['box']}" if fix.get("box") else "")
              + f" · 기록 {ST.fixes_path().name}(@판독) · 다시 파싱한다(그 장만 다시 · 다른 장 재사용)")
        res = reparse()
        if not res.ok:
            return res, False


# ---------------------------------------------------------------- 쪽 해석 (B233 — `--split-only --step --interpret` · 판독 표 자리)
IT_PROMPT = "   [계속 c / 멈춤 q / 고침 <쪽> 다시 <말> · <쪽> 자세히 <상자 id>] "
IT_HELP = ("   c(ㅊ)는 계속 · q(ㅂ)는 멈춤 · 「<쪽> 다시 <말>」(그 쪽만 말을 넣어 다시 해석 — 다른 쪽은 재사용 · 그 쪽이 든 이어진 쪽 사슬은 다시) · "
           "「<쪽> 자세히 <상자 id>」(그 그림 원본 · 그 상자 영역을 첫 부름부터 붙인다) — 상자 id는 split md의 근거 상자 · 다시 친다")


def interpret_notice(n):
    """부르기 전 예고 한 줄(판독 예고와 같은 자리)."""
    print(f"   해석 — 쪽 {n.get('쪽', 0)} · 부름 {n.get('부름', 0)} · 재사용 {n.get('재사용', 0)} · 건너뜀 {n.get('건너뜀', 0) + n.get('지움', 0)} · "
          f"이어진 쪽 사슬 {n.get('사슬', 0)}(사슬마다 1회 더) · 파일 요약 1(또는 재사용) · 부분 보기는 부르는 중에 정해진다")


def parse_it_fix(answer, env):
    """해석 고침 → `(쪽, 고침)` · 못 읽으면 None — 쪽은 해석 블록에 있는 쪽 · 상자 id는 그 쪽 봉투 상자."""
    from parser.reading import AGAIN, DETAIL
    toks = answer.split()
    if len(toks) < 3 or not toks[0].isdigit() or RM.it_entry(env, page=int(toks[0])) is None:
        return None
    page = int(toks[0])
    if toks[1] == AGAIN:
        return page, {"action": AGAIN, "hint": " ".join(toks[2:])}
    pg = next((x for x in (env.get("boxes") or {}).get("pages") or [] if x.get("page") == page), {})
    if toks[1] == DETAIL and len(toks) == 3 and toks[2] in {b["id"] for b in pg.get("boxes") or []}:
        return page, {"action": DETAIL, "box": toks[2]}
    return None


def interpret_gate(res, doc_id, reparse, ask=True):
    """쪽마다 해석 블록과 파일 요약을 보이고 묻는다 — `(res, 계속?)` · 고치면 `@해석`에 기록하고 다시 파싱(그 쪽만 다시)."""
    from core.build import interpret as IT
    from core.build import structure as ST
    while True:
        env = res.envelope or {}
        n = ((env.get("interpret") or {}).get("counts")) or {}
        if ask:
            for ln in RM.it_head(env):
                print("   " + ln)
            for e in RM.it_pages(env):
                _screen.say(f"   ── 쪽 {e['page']}" + (f" · 슬라이드 {e['slide']}" if e.get("slide") else ""), "head")
                for ln in RM.it_block(e, capture=False):
                    print("   " + ln)
        _screen.say(f"   해석 끝 — 부름 {n.get('부름', 0)} · 재사용 {n.get('재사용', 0)} · 사슬 {n.get('사슬', 0)} · 부분 보기 {n.get('부분 보기 쪽', 0)}쪽 · 부분 "
                    f"{n.get('부분', 0)}개 · 원본 {n.get('원본', 0)} · 렌더 {n.get('렌더', 0)} · 캡처 자름 {n.get('캡처 자름', 0)} · 버림 "
                    f"{n.get('버림', 0)} · {_screen.branch_line('쪽 해석', doc_id)}", "aux")
        if not ask:
            return res, True
        got = _screen.answer(IT_PROMPT, "go", eof=True, other=lambda a: parse_it_fix(a, env), hint=IT_HELP,
                             need=_screen.need("ingest.interpret", "해석"))
        if got is True or got is False:
            if got is False:
                print("   멈춤 — 해석까지(해석 보존분은 남았다 · 추출 · 그래프 쓰기 0)")
            return res, got
        page, fix = got
        IT.record_fix(doc_id, page, fix)
        print(f"   고침 — 쪽 {page} {fix['action']} " + (f"「{fix['hint']}」" if fix.get("hint") else fix.get("box", ""))
              + f" · 기록 {ST.fixes_path().name}(@해석) · 다시 파싱한다(그 쪽만 다시 · 다른 쪽 재사용)")
        res = reparse()
        if not res.ok:
            return res, False
