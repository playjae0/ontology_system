# -*- coding: utf-8 -*-
"""칸 3.1 — 인입 **화면**: 값 줄 · 진행 줄 · 단계 예고 · 실패 블록 · 보류 다음 줄 (B81 ①③④ — `cli/ingest.py`는 흐름 · 여기는 화면).
**화면은 대장의 투영이다**(B81 ①) — 값 줄의 재료는 판정 대장 행이고 여기서 새로 계산하지 않는다 · 색은 값의 결과에만(B176 · `cli/_screen.py`).
"""
from __future__ import annotations

from pathlib import Path

from cli import _io, _screen
from cli import also_screen                         # 골격 단의 화면(B197 ②④)
from core import paths
from core.llm import gateway
from core.state import log, store
from core.build import ledger as _LG

_LOG = log.get(__name__)

FAIL_TAGS = {"adapter_mismatch": "P21",        # 지문이 어긋났다 (양식 표류)
             "parse_failure": "P31",           # 계약 self-check — validator 결함
             "hierarchy_unresolved": "P41"}    # 구조 미확정 (평면 폴백)
HELD_TAG = "P51"                               # 인입 보류 — 중복·미등록·payload_kind


def fail_rows(failures):
    """`ParseResult.failures` → 화면 줄의 재료 `[{tag, kind, reason}]` — **결함 전건을 편다**(validator의 `detail.defects`
    여럿을 한 줄로 합쳐 자르면 둘째 결함이 화면에서 사라진다)."""
    rows = []
    for f in failures or []:
        tag = FAIL_TAGS.get(f.get("kind"), "P01")
        defects = ((f.get("detail") or {}).get("defects")) or []
        if defects:
            rows += [{"tag": tag, "kind": f["kind"], "reason": d} for d in defects]
        else:
            rows.append({"tag": tag, "kind": f.get("kind", "?"),
                         "reason": f.get("reason", ""), "detail": f.get("detail") or {}})
    return rows


def fail_block(doc, doc_id, rows, *, doc_type=None, queued=0):
    """인입 실패 블록 — 화면 문면 한 자리."""
    out = [f"■ 인입 실패 — {Path(doc).name} (doc_id {doc_id})"]
    for r in rows:
        out.append(f"  [FAIL] {r['tag']}  {r['kind']} — {r['reason']}")
        d = r.get("detail") or {}
        if d.get("missing") or d.get("extra"):         # 양식 표류의 차이 내역 (B213 ①)
            out.append(f"        누락 {d.get('missing') or []} · 잉여 {d.get('extra') or []}   "
                       f"(시트 {d.get('sheet') or '—'} · 헤더 {d.get('header_row')}행)")
    if queued:
        out.append(f"  큐: parse_failure {queued}건 (같은 내용)")
    out.append("  ▶ 다음 줄:")
    from cli.register.recheck import revise_line, variant_line, variant_ok
    if doc_type and any(r["kind"] == "adapter_mismatch" for r in rows) and variant_ok(doc_type):
        out.append(f"     같은 종류의 다른 양식이면:  {variant_line(doc_type, doc)}   (스키마 그대로 · 어댑터만 더한다)")
        out.append(f"     이 양식으로 바꾸고 옛 양식은 더 안 쓰면:  {revise_line(doc_type)}   "
                   f"(기존 어댑터가 바뀐다 — 이미 넣은 옛 양식 문서가 P21이 된다)")
        out.append(f"     (문서를 고친 뒤)  python run.py ingest-file {doc}")
        return "\n".join(out)
    out.append(f"     (문서를 고친 뒤)      python run.py ingest-file {doc}")
    out.append(f"     양식이 바뀐 거면:     {revise_line(doc_type) if doc_type else revise_line('<doc_type>', {})}")
    return "\n".join(out)


def orphan_next_lines(item, layer=None):
    """`orphan_anchor`의 **다음 줄** — 골격 표기를 잇는 세 줄(B72 ③ · B61 계약 — 그대로 칠 수 있게 인입 기록의 실경로 · doc_type).
    보류이지 드랍이 아니다 — 다음 줄은 `init --fresh`가 아니라 `bootstrap` · 좌표 태깅 LLM 후보는 사람 재료로만 붙인다."""
    pl = item.get("payload") or {}
    surface, lay, cand = pl.get("surface") or pl.get("key") or "<표기>", layer or pl.get("layer") or "<층>", pl.get("llm_candidate")
    reg = store.read(store.DOC_REGISTRY, {}).get(item.get("doc_id") or "") or {}
    doc = paths.from_home(reg["source_path"]) if reg.get("source_path") else f"<{item.get('doc_id') or '문서'}>"
    dt = reg.get("doc_type") or "<dt>"
    if pl.get("candidates"):            # 표기 모호(B104 ①) — 별칭을 더해도 풀리지 않는다: 범위를 주면 그 안에서 하나로 풀린다
        return "\n".join([f"     ▶ 다음 줄 — 표기 모호: '{surface}'를 골격 노드 여럿({' · '.join(pl['candidates'])})이 "
                          "나눠 갖는다 · 문서 좌표를 주면 그 범위 안에서 하나로 풀린다:",
                          f"        python run.py ingest-file {doc} --doc-type {dt} --coord <그 공정>",
                          "        (또는 문서의 표기를 골격 canonical로 — 별칭을 더해도 풀리지 않는다)"])
    return "\n".join([f"     ▶ 다음 줄 — 골격 표기를 잇는다" + (f" (LLM 후보: {cand} — 사람이 판단한다)" if cand else "") + ":",
                      f"        {paths.layers(lay, 'skeleton.json')}  ALIASES[\"<골격 canonical>\"]에 \"{surface}\" 추가",
                      "        python run.py bootstrap                 ← 그래프·사전을 지우지 않는다 · alias만 붙는다",
                      f"        python run.py ingest-file {doc} --doc-type {dt}   ← 재인입이 보류분을 붙인다",
                      "        (골격에 없는 공정이면 seed에 노드를 더한다 — 골격 팩 · 사람 판단)"])


def _orphan_next(doc_id):
    """`orphan_anchor`가 있으면 **다음 줄**을 큐 줄 옆에 붙인다 (B72 ③ — 문면의 자리는 `orphan_next_lines` 하나)."""
    items = [x for x in store.read(store.QUEUE, [])
             if x.get("kind") == "orphan_anchor"
             and (doc_id is None or x.get("doc_id") == doc_id)]
    gated = [x for x in items if {"gate", "pair"} & set(x.get("payload") or {})]      # 골격 칸의 문 · 쌍 어긋남(B196)
    if gated:
        print(f"   골격 칸 보류 {len(gated)}표기 — 사람 확인 전(공정 표기 · 공정 짝 어긋남): "
              f"{[(y.get('payload') or {}).get('key') for y in gated[:3]]}")
        print("   ▶ 다음 줄 — 처분: python run.py ops review all --actor <이름> → python run.py ops relink all --actor <이름> --apply")
    items = [x for x in items if x not in gated]
    for x in items[:1]:                  # 표기가 여럿이어도 처방은 하나다
        pl = x.get("payload") or {}
        print(f"   보류 {len(items)}표기 — 골격 밖 좌표는 드랍이 아니다"
              f"(alias가 생기면 다음 인입이 붙인다): "
              f"{[ (y.get('payload') or {}).get('key') for y in items[:3] ]}")
        print(orphan_next_lines(x))


# **단계 문면의 자리는 여기 하나다**(B72 ④ — 진입점 옆) · 순서는 실제 파이프라인의 순서와 같다.
STEPS = [
    ("선택", "어느 어댑터로 읽을지 정했다. 지문 스캔이 골랐으면 근거가, 사람이 "
             "지정했으면 그 사실이 위에 있다. 다음은 그 어댑터로 문서를 읽는다."),
    ("파싱", "어댑터가 문서를 조각(행·청크)으로 만들었다. 아직 그래프에 아무것도 "
             "쓰지 않았다 — 계약 JSON(parsed/)까지다. 다음은 좌표를 맞춘다."),
    ("좌표", "조각의 공정좌표를 골격 닫힌 목록(잠정 골격 노드 포함)과 맞췄다. 목록 밖 표기는 고치지 않고 "
             "그대로 둔다 — 인입에서 잠정 골격 노드로 선다(판단을 받지 못한 표기는 보류 orphan_anchor). "
             "다음은 판정 예고다(산문은 추출 예고)."),
    ("판정 예고", "개체 판정에 몇 번 부를지를 **부르기 전에** 센다. 사전이 이미 아는 "
                  "표기는 부르지 않는다. 여기서 멈추면 그래프에 쓴 것이 0이다."),
    ("판정", "표기마다 기존 노드와 같은 것인지 판정했다. 확신되면 잇고, 아니면 새 "
             "노드(auto)를 세운다. 다음은 값과 관계를 붙인다."),
    ("부착·엣지", "속성 값을 노드에 붙이고 관계 엣지를 세웠다. 좌표가 보류면 값도 "
                  "보류다(버리지 않는다). 카테고리쌍이 없는 관계는 게이트가 막는다."),
    ("큐·요약", "사람이 판정할 것을 큐에 남기고 한 줄로 요약했다. 큐는 문서 × "
                "표기/필드 단위 1건이다 — 행 수는 그 안에 있다."),
    # 산문만 지나는 두 관문(B97 ④) — 표 문서의 「판정 예고」(3) 자리를 산문은 이 둘이 맡는다
    ("추출 예고", "청크마다 LLM이 개체·관계를 뽑는다 — 몇 청크를 부를지를 **부르기 전에** "
                  "센다(참조 시트·이미 끝난 청크는 부르지 않는다). 여기서 멈추면 LLM 0 · 그래프 쓰기 0이다."),
    ("추출 결과·판정 예고", "뽑힌 개체를 보고 판정에 몇 번 부를지를 센다. 여기서 멈추면 그래프 쓰기 "
                           "0이고 추출 체크포인트는 완료로 남는다 — 같은 명령을 다시 치면 추출 재사용(LLM 0)으로 구축만 간다."),
]
#: 관문의 순서 — 표는 판정 예고(3), 산문은 추출 예고(7) → 추출 결과·판정 예고(8)
TABLE_SEQ = (0, 1, 2, 3, 4, 5, 6)
PROSE_SEQ = (0, 1, 2, 7, 8, 4, 5, 6)
#: 단계 머리 물음의 need 자리(B255 — 요청문 §4 #23) · 나머지 머리는 `ingest.go.step`
_SITE = {3: "ingest.go.judge_preview", 7: "ingest.go.extract", 8: "ingest.go.judge_preview"}


#: 단계 끝 줄의 기준점 — 머리를 낼 때마다 갱신한다(문서 머리에서 비운다) · `doc`은 문서 머리의 사용량(문서 끝 줄 「이 문서」)
_MARK = {"t": None, "u": None, "doc": None}


def stage_reset():
    """문서가 바뀌면 단계 시계를 다시 잡는다(`cli/ingest._doc_header`)."""
    import time
    u = gateway.usage_total()
    _MARK.update(t=time.monotonic(), u=u, doc=u, judge=False)


def doc_since():
    """문서 머리의 사용량 스냅샷(없으면 None — 누계만)."""
    return _MARK.get("doc")


def _stage_end():
    """**단계 끝 줄**(B99 ④ · B139 ⑤) — 앞 머리 이후 걸린 시간 · 이 단계 호출 · 입력 · 출력 / 누계(게이트웨이 누계 그대로)."""
    import time
    if _MARK["t"] is None:
        stage_reset()
    line = f"   └ {time.monotonic() - _MARK['t']:.1f}초 · {_screen.usage_pair(_MARK['u'])}"
    _MARK.update(t=time.monotonic(), u=gateway.usage_total())
    return line


def stage_head(label, detail=""):
    """번호 없는 단계 머리(사전 점검 · 마무리) — 표·산문 순서표 앞뒤에 선다(B99 ④)."""
    _screen.close()
    _screen.say(f"── [{label}]" + (f" — {detail}" if detail else ""), "head")
    _screen.say(_stage_end(), "aux")


def judge_open(prose, info, pre=None):
    """**판정 머리는 판정을 시작할 때**(B208 ③) — `값 n · 판정 예정(LLM ≤ k)` · 단계 시계를 여기 맞춘다(끝 줄이 판정만 잰다) ·
    결과 수는 판정 끝의 `└` 줄(`_step_gate` 4) · `pre`는 머리 앞 한 줄(표의 판정 예고) · 늘 참(계속)."""
    seq = PROSE_SEQ if prose else TABLE_SEQ
    if pre:
        _screen.say(pre, "head")
    _screen.close()
    o, n, cols = (not prose and _MARK.get("split")) or (0, 0, ())
    rows = (f"원본 {o:,}행 → 나눈 {n:,}행({' · '.join(cols)} 칸 나눔) · " if n != o else f"행 {n:,} · ") if n else ""
    _screen.say(f"── [{seq.index(4) + 1}/{len(seq)}] {STEPS[4][0]} — {rows}값 {info.get('값_수', 0):,} · "
                f"{batch_plan(info)}", "head")
    _stage_end()
    _MARK["judge"] = True
    return True


def _step_gate(i, detail="", prose=False, ask=True, body=None, saved=False, ask_fn=None, site=None):
    """**단계 머리**를 찍고(`--step`이 아니어도 — B99 ④) `ask`면 `[계속 c / 멈춤 q]`를 묻는다.

    머리 아래 **단계 끝 줄**(걸린 시간 · LLM 호출 · 입력/출력)이 붙는다 — `--step`은 같은 머리에
    묻기만 더한다(한 함수). 돌려주는 것은 계속 여부다. **비대화형이면 묻지 않는다** — 묻고 EOF를
    받아 멈추면 일괄 실행이 전부 중단된다. 번호는 표·산문 순서표(`TABLE_SEQ`·`PROSE_SEQ`)의 자리다.
    답은 묻는 한 자리(`_screen.answer` — 계속은 c(ㅊ)만 · 멈춤 q · ㅂ · Ctrl-C · 그 밖은 다시 묻는다 · B118 ④).
    `saved`면 **저장 표지 뒤**의 머리(판정 · 부착·엣지 · 큐) — 멈춤은 남은 머리를 묻지 않는 것뿐이다(되돌림 0 · B109 ②).
    """
    name, why = STEPS[i]
    seq = PROSE_SEQ if prose else TABLE_SEQ
    _io.event("stage", 구간="인입", 단계=name, 순서=seq.index(i) + 1, 총=len(seq), **_io.CTX)   # 진행 이벤트(B255 — json일 때만)
    _screen.close()
    if i == 4 and _MARK.pop("judge", False):        # 판정 머리는 시작에 냈다(B208 ③) — 끝은 결과 수 · 걸린 시간 `└` 한 줄
        _screen.say(_stage_end().replace("└ ", f"└ {detail} · " if detail else "└ ", 1), "aux")
    else:
        _screen.say(("\n" if ask else "") + f"── [{seq.index(i) + 1}/{len(seq)}] {name}"
                    + (f" — {detail}" if detail else ""), "head")
        _screen.say(_stage_end(), "aux")
    if i == 4:                                # 판정 끝 — 좌표가 상위로 붙은 행은 조용하지 않게 (B217 ②)
        from parser.normalizer import coord_up_line
        if coord_up_line(*(_MARK.get("up") or ((),))):
            _screen.say("   " + coord_up_line(*_MARK.pop("up")), "warn")
    for ln in body or []:                     # 머리 아래 표(청크 목차 — B112 ③) — 묻기 전에
        print(ln)
    if not ask:
        return True
    print(f"   {why}")
    if not (ask_fn() if ask_fn else _screen.answer("   [계속 c / 멈춤 q] ", "go", eof=True, need=_screen.need(site or _SITE.get(i, "ingest.go.step"), name))):   # 묻는 자리가 따로면 그 함수 (B140 ②)
        if saved:                              # 저장 표지 뒤 — 끝난 문서다(B109 ②) · 되돌리지 않는다
            print(f"   멈춤 — 이 문서는 이미 저장됐다(되돌리지 않는다) · 남은 머리는 묻지 않는다")
            return False
        print(f"   멈춤 — {name}까지의 산출은 남았다(parsed/ · extract/ 체크포인트).")
        if i == 8:
            print("   ▶ 추출은 완료로 남았다 — 같은 명령을 다시 치면 추출 재사용(LLM 0)으로 구축만 간다")
        print(f"   ▶ 다음 줄 — 이어서 넣는다: python run.py ingest-file <문서> "
              f"--doc-type <dt>")
        print(f"      고치고 넣는다: {paths.layers('<층>', 'skeleton.json')} alias · "
              f"schemas/<dt>.json 수정 뒤 같은 명령")
        return False
    return True


# ── 값 줄 (B81 ①) ────────────────────────────────────────────────────────
#: 결과(`_screen.outcome` — 그 값이 그래프에서 어떻게 됐나 · B176) → 기호. 결과 없음은 `·`.
MARKS = {"붙음": "✓", "새로 생김": "+", "그래프에 없음": "✗", "노드 아님": "↗"}

#: 경로 → 짧은 이름. 화면이 경로를 다시 해석하지 않는다(대장의 값 그대로).
PATH_SHORT = {"skeleton": "스코프", "dictionary": "사전", "path_compat": "경로", "place_guess": "자리 추정", "scope+judge": "스코프",
              "embedding+judge": "임베딩", "overlap+judge": "겹침", "self_coord": "자기 좌표",
              "batch+judge": "묶음", "replay": "재생", "none": "—"}

#: 줄을 찍는 결과 — 새로 생김(노랑) · 그래프에 없음(빨강) · 붙음은 줄 대신 그룹 끝 좌표 줄의 수(B176 · `-v`면 전부)
LOUD = ("새로 생김", "그래프에 없음")

#: 이번 문서의 집계 — 진행 줄이 이것을 함께 낸다(대장에서 센다 · 새 계산 0). `값` = 처리한 값(개체 행 — B142 ⑥)
TALLY = {"값": 0, "사전": 0, "NEW": 0, "불확실": 0, "큐": 0, "orphan": 0}
#: 판정 단계의 이름 — 누적 줄이 이 단계에서만 값과 판정 호출을 갈라 적는다(B142 ⑥)
JUDGE = "판정"


def _loud(row):
    """이 행을 화면에 한 줄로 낼 것인가 — LLM이 든 경로거나 결과가 노랑 · 빨강(B176 — `_screen.outcome`)."""
    return (_screen.outcome(row)[0] in LOUD
            or (row.get("llm") or {}).get("calls", 0) > 0
            or "judge" in str(row.get("path") or ""))


def value_line(row):
    """대장 행 하나 → 화면 한 줄. **새 정보 0** — 행의 값을 그대로 옮긴다(B81 ①)."""
    v = row.get("verdict") or "pending"
    calls = (row.get("llm") or {}).get("calls", 0)
    n = row.get("candidates_n") or 0
    if calls:
        how = f"LLM · 후보 {n} · 확신 {row.get('confidence', 0):.2f}"
    else:
        how = f"후보 {n} ({PATH_SHORT.get(row.get('path'), row.get('path'))})"
    # 표기 → **붙은 노드**(B102 ⑦ — 조회 키가 아니라 실제 노드 · 없으면 조회 이름)
    name = (f"{row.get('surface')} → {row['target']}"
            if row.get("target") and row.get("surface") and row["target"] != row["surface"]
            else (row.get("target") or row.get("canonical") or row.get("surface") or "—"))
    q = f"   → 큐 {row['queue_kind']}" if row.get("queue_kind") else ""
    res, kind, mark = _screen.outcome(row)                   # 색 · 기호 · 표시는 결과 하나(B176)
    if v == "mention":                                       # 다른 공정 이름 — 노드 0 · 관련 링크(B113 ①)
        return _screen.paint(f"    ↗ {row.get('surface')} → 관련 링크 {row.get('canonical')} "
                             f"(다른 공정 언급 — 노드 0)", kind)
    text = f"    {MARKS.get(res, '·')} {name:<28} {v:<10} {how}{q}" + (f"   [{mark}]" if mark else "")
    return _screen.paint(text, kind)


def row_printer(env=None, stage=None):
    """대장 행 콜백 — 집계하고, `-v`면 값 줄을 찍는다(기본은 찍지 않는다 — B199 ① · 결과는 쌍별 판정 결과 · `show report`).

    **판정 행이 서는 대로 찍는다**(표 · 산문 같은 결 — B150 ①: 산문의 판정은 Pass 1이라 조각 부착 끝까지 모으면 줄이 한참
    없다가 쏟아진다) · 산문은 경로 칸에 걸린 시간(앞 값 행 이후 — 판정 호출 포함)을 함께 · 붙은 자리는 **조각 부착이 끝날 때**
    (`ledger.ON_CHUNK`) 그 조각의 찍은 값 행 아래 `└` 줄로 덧붙인다(구조 역할 · 소속(출처)는 그 줄의 칸 — B119 ⑤)."""
    import time
    for k in TALLY:
        TALLY[k] = 0
    from cli import coord_table as CT
    prose = bool((env or {}).get("chunks"))
    shown, seen, logged, pend = {}, set(), set(), []   # 산문 — 찍은 값 행(위치 → 행 · 붙은 자리는 조각 부착 때) · 찍은 엣지 · 로그한 엣지
    clock = {"t": time.monotonic()}

    def show(row, secs=None):
        lab = labels.get(row.get("locator"))          # 자르지 않은 줄 · 전체 경로는 명령 로그에(B118 ③)
        _LOG.info("값 %s%s", value_line(row).strip(), f" · 자리 {lab}" if lab else "")
        table.row(*value_cells(row, places, roles, prose, wide, secs=secs, live=True))
        if prose and not wide and row.get("belongs_to"):           # 좁은 화면 — 소속(출처)는 행 아래 줄로
            print(f"     └ 소속 {row['belongs_to']}({FROM_SHOW.get(row.get('from'), row.get('from') or '-')})")

    def on_edge(row, info):
        # 붙은 자리 한 줄(B102 ⑦) — 로그에 자르지 않은 줄 · 엣지마다 한 번 → 쪽(B208 ② — 화면은 표의 행 줄 관계 수 · 산문은 조각 끝)
        if (_screen.VERBOSE or _loud(row) or info["path"] != "관계") and CT.edge_key(row, info) not in logged:
            logged.add(CT.edge_key(row, info))
            _LOG.info("붙은 자리 %s", CT.edge_line(row, info).strip())
    from core.build import ledger as _lg
    _lg.ON_EDGE = on_edge

    def on_chunk(loc=None):
        """조각 부착 끝 — 그 조각에서 찍은 값 행의 붙은 자리를 `└` 줄로(연결마다 — 표의 붙은 자리 줄과 같은 결)."""
        show_pend()
        for k in ([loc] if loc is not None else list(shown)):
            for row in shown.pop(k, []):
                for a in row.get("attached") or []:
                    if CT.edge_key(row, a) not in seen:          # 엣지마다 한 번 · → 쪽(B208 ②)
                        seen.add(CT.edge_key(row, a))
                        print(CT.edge_line(row, a))

    def show_pend():
        while pend:
            show(*pend.pop(0))

    def on_row(row):
        if row.get("role") == "entity":            # 처리한 값 = 개체 행(좌표 · 부착 행은 값이 아니다 — B142 ⑥)
            TALLY["값"] += 1
            if stage is not None and stage.get("이름") == JUDGE:
                stage["값"] = TALLY["값"]
                stage["t0"] = stage.get("t0") or time.monotonic()
        if row.get("path") == "dictionary":
            TALLY["사전"] += 1
        if row.get("verdict") == "new":
            TALLY["NEW"] += 1
        if row.get("verdict") == "uncertain":         # 저해상도는 붙음이다(B176 — 결과 표)
            TALLY["불확실"] += 1
        if row.get("verdict") == "orphan":
            TALLY["orphan"] += 1
        if row.get("queue_kind"):
            TALLY["큐"] += 1
        now = time.monotonic()
        secs, clock["t"] = (now - clock["t"]) if prose else None, now
        if not prose:                                 # 표 — 판단이 있었던 행만 한 줄의 표(B211 ① · 로그는 값 줄 그대로)
            jt.add(row)
            if _screen.VERBOSE or _loud(row):
                _LOG.info("값 %s%s", value_line(row).strip(), f" · 자리 {labels[row['locator']]}"
                          if _screen.VERBOSE and labels.get(row.get("locator")) else "")
            return
        if _screen.VERBOSE:                           # 산문 값 줄은 -v일 때만 · 한 행 늦게(값이 판정 바로 뒤 그 행에 실린다 — B208 ②)
            show_pend()
            pend.append((row, secs))
            shown.setdefault(row.get("locator"), []).append(row)
        elif _loud(row):                              # 판단이 갈린 값은 명령 로그에 그대로(화면 0)
            _LOG.info("값 %s", value_line(row).strip())
    # 위치 두 칸의 재료(B118 ③) — 봉투의 조각마다 `(시트, 경로 끝)` · 대장 행의 위치로 찾는다(새 판정 0)
    from core.build import extract_ctx as _xc
    pieces = [c for c in ((env or {}).get("chunks") or []) + ((env or {}).get("records") or [])
              if c.get("source_locator")]
    places = {c["source_locator"]: _xc.place(c) for c in pieces}
    _MARK["split"] = None if prose else CT.split_info((env or {}).get("records"))   # 판정 머리의 원본 → 나눈 행(B209 ②)
    labels = {c["source_locator"]: _xc.chunk_label(c) for c in pieces}
    roles = struct_roles(env) if prose else {}
    wide = _screen.term_width() >= WIDE_MIN
    table = value_table(list(places.values()), prose, wide, live=True)
    jt = CT.JudgeTable((env or {}).get("doc_id"), lambda x: where_cells(x, places)[1], _screen.VERBOSE)
    _lg.ON_CHUNK = on_chunk if prose else None
    on_row.flush = on_chunk if prose else jt.end
    return on_row


def struct_roles(env):
    """구조 역할 칸의 재료(B119 ⑤) — 위치(조각 · 제목 경로) → 가장 가까운 제목 줄의 역할(봉투의 문서 구조 · 새 판정 0)."""
    from core.build import outline as OL
    out = {}
    for h in OL.tree(env)["headings"]:
        if (h.get("struct") or {}).get("role"):
            out[h["path"]] = h["struct"]["role"]
    for c in env.get("chunks") or []:
        items = (c.get("meta") or {}).get("structure") or []
        role = next((x.get("role") for x in reversed(items) if x.get("role")), None)
        if role and c.get("source_locator"):
            out[c["source_locator"]] = role
    return out


#: 위치 두 칸의 폭 상한(B118 ③ — 표가 시작될 때 봉투 · 목차의 가장 긴 것에 맞춘다 · 그보다 길면 이 폭에서 `…`)
PLACE_MAX = (24, 32)


def place_widths(places):
    """위치 두 칸 `(시트, 청크)`의 폭 — 이 문서의 가장 긴 것(머리글 폭 이상 · `PLACE_MAX` 이하)."""
    ws = [max([_screen.w(str(p[i])) for p in places or []] + [4]) for i in (0, 1)]
    return tuple(min(wd, cap) for wd, cap in zip(ws, PLACE_MAX))


#: 산문 몫 칸(구조 · 소속(출처) · 붙은 자리 — B119 ⑤) — 표 문서는 늘 빈 칸이라 그 표에서는 뺀다(표기 칸이 남게)
PROSE_COLS = (3, 9, 10)
#: 소속(출처) · 붙은 자리를 칸으로 낼 터미널 폭 — 좁으면 행 아래 `└` 줄로(위치 두 칸이 잘리지 않게 · B118 ③)
WIDE_COLS = (9, 10)
WIDE_MIN = 150
#: 산문 인입 화면에서 빼는 칸 — 붙은 자리(판정 순간엔 없다 · 조각 부착 때 `└` 줄 — B150 ①)
LIVE_DROP = 10


def _drop(prose, wide, live=False):
    """뺄 칸 — 표 문서는 산문 몫 칸 · 좁은 화면은 소속(출처) · 붙은 자리 · 산문 인입 화면(`live`)은 붙은 자리(판정 순간엔 아직 없다 —
    조각 부착 때 `└` 줄 · B150 ①)."""
    if not prose:
        return set(PROSE_COLS)
    return (set() if wide else set(WIDE_COLS)) | ({LIVE_DROP} if live else set())


#: 판정 값 표의 칸 이름 — 화면 표와 md 보고서(`cli/report_md`)가 같은 칸을 같은 순서로 쓴다(`value_cells`의 순서)
VALUE_HEADS = ("", "시트", "청크", "구조", "표기", "카테고리/열", "판정", "경로", "확신", "소속(출처)", "붙은 자리", "노드/큐")


def value_table(places=None, prose=True, wide=True, live=False):
    """판정 값 표(B98 ⑥) — 기호 · 시트 · 청크 · 구조 · 표기 · 카테고리/열 · 판정 · 경로 · 확신 · 소속(출처) · 붙은 자리 · 노드/큐.
    구조 · 소속(출처) · 붙은 자리(B119 ⑤)는 산문 몫(표 문서는 빈 칸) — 어느 단계에서 틀렸는지(구조 → 소속 → 붙음) 한 줄에서."""
    # 고정 칸은 좁게(잘려도 대장·로그에 전부 — B99 ⑦⑨) · 산문 진행 표는 경로 칸이 걸린 시간을 함께 진다(B150 ①)
    ws, wc = place_widths(places)
    widths = (1, ws, wc, 9, 40, 10, 9, 26 if live and prose else 13, 4, 18, 22, 16)
    cols = [(h, wd, h == "확신") for h, wd in zip(VALUE_HEADS, widths)]
    cut = _drop(prose, wide, live)
    cols = [c for i, c in enumerate(cols) if i not in cut]
    return _screen.Table(cols, flex=4 if prose else 3, keep=(1, 2))


#: 소속 출처 → 화면 말(B119 ⑤ — 사슬 · 본문 · 부착 후보 · 공정 · 대장의 `from` 값 그대로를 넷으로)
FROM_SHOW = {"제목": "사슬", "경로": "사슬", "시트": "사슬", "본문": "본문", "후보": "부착 후보", "공정": "공정"}


def where_cells(locator, places=None):
    """**위치 두 칸**(B118 ③) — `(시트, 청크 끝)`: 봉투의 그 조각이면 `extract_ctx.place` · 아니면 위치 `시트!행`을 가른다
    (표 문서의 행 위치). 가운데 경로는 생략 — 전체 경로는 명령 로그의 값 줄에 그대로."""
    loc = str(locator or "")
    if places and loc in places:
        return places[loc]
    from core.build.extract_ctx import PATH_SEP
    if PATH_SEP in loc:                            # 제목 개체 행의 위치 = 제목 경로(시트 › … › 제목 — B115 ②)
        parts = loc.split(PATH_SEP)
        return parts[0], parts[-1]
    sheet, _, rest = loc.rpartition("!")
    return (sheet, rest) if sheet else ("", loc)


def value_cells(row, places=None, roles=None, prose=True, wide=True, secs=None, live=False):
    """대장 행 하나 → 표의 칸(값 · 색 층). **새 정보 0** — 행의 값을 그대로 옮긴다(B81 ①) · `secs`면 경로 칸에 걸린 시간."""
    v = row.get("verdict") or "pending"
    calls = (row.get("llm") or {}).get("calls", 0)
    n = row.get("candidates_n") or 0
    how = (f"LLM · 후보 {n}" if calls
           else f"후보 {n} ({PATH_SHORT.get(row.get('path'), row.get('path'))})")
    conf = f"{row.get('confidence', 0):.2f}" if calls else ""
    name = (f"{row.get('surface')} → {row['target']}"
            if row.get("target") and row.get("surface") and row["target"] != row["surface"]
            else (row.get("target") or row.get("canonical") or row.get("surface") or "—"))
    where = (f"→ 큐 {row['queue_kind']}" if row.get("queue_kind")
             else ("노드" if row.get("node_id") else ""))
    near = row.get("nearest") or {}
    if near.get("canonical"):                      # 불확실의 가장 가까운 후보 (B99 ⑨)
        where += f" · 가까움({near.get('by')}) {near['canonical']}"
    if not conf and row.get("emb_top") is not None:          # 임베딩 최고 유사도(B99 ⑨ — LLM 확신이 없을 때 그 칸에)
        conf = f"e{row['emb_top']:.2f}"
    res, k, mark = _screen.outcome(row)            # 색 · 기호 · 표시는 결과 하나(B176)
    if mark and v != "mention":                    # 표시(검토 · 저해상도 · 보류 사유)는 노드/큐 칸 앞에
        where = f"{mark} · {where}" if where else mark
    val = (row.get("value") or {}).get("value")
    if val not in (None, ""):                      # 값이 든 행 — 표기 칸은 값 · 붙은 노드는 끝 칸(B208 ②)
        name = f"{row.get('surface') or row.get('canonical')} = {' '.join(str(val).split())}"
        where = " · ".join(x for x in (row.get("target") or row.get("canonical"), where if where != "노드" else "") if x)
    if v in ("mention", "blank"):                  # 노드 0 — 표기 그대로 · 관련 링크 대상(B113 ①②)
        name, how = row.get("surface") or "—", ("다른 공정" if v == "mention" else "빈칸 표시")
        where = f"관련 링크 {row.get('canonical')}" if v == "mention" else "개체 0"
    # 위치 = 대장 행의 locator(산문이면 지금 청크 · 표면 행 — B99 ⑦)
    sheet, end = where_cells(row.get("locator"), places)
    bel = (f"{row['belongs_to']}({FROM_SHOW.get(row.get('from'), row.get('from') or '-')})"
           if row.get("belongs_to") else "")
    att = row.get("attached") or []
    # 붙은 자리 = 관계 상대(방식) — 첫 연결 · 둘 이상이면 +n(B123 ② — 칸만 봐도 관계가 보인다)
    stuck = (f"{att[0]['rel']} {att[0]['other']}({att[0]['path']})" + (f" +{len(att) - 1}" if len(att) > 1 else "")
             if att else "")
    cells = [MARKS.get(res, "·"), sheet, end, (roles or {}).get(row.get("locator")) or "", name,
             row.get("field") or "", v, how, conf, bel, stuck, where]
    kinds = [k, "aux", "aux", "aux", k, "aux", k, "aux", "aux", None, None, "aux"]
    if secs is not None:
        cells[7] = f"{how} · {secs:.1f}초"
    cut = _drop(prose, wide, live)
    return [c for i, c in enumerate(cells) if i not in cut], [c for i, c in enumerate(kinds) if i not in cut]


def provisional_cells(env, step=False):
    """좌표 단계의 골격 칸(B182 ③ · B196 ③) — `(줄의 칸, 머리 아래 줄들)`. 칸은 `잠정 n종(부모 미정 m) · 보류 k(사유)` · 머리 아래는
    골격 칸 머리 줄(`--step`이 아니어도) · `step`이면 보이기만 하는 표 둘(LLM이 같다고 한 표기 · ref 빈 행 — 처분할 줄은 물음이 낸다).
    계획은 구축 앞 패스와 같은 함수(`skeleton_review.review` — 쓰기 0)."""
    from core.build import provisional, skeleton_review
    rv = skeleton_review.review(env)
    body = ["   " + skeleton_review.head_line(rv["counts"])]
    if step and rv["llm_same"]:
        from core.state.bootstrap import coord_layer
        body.append(f"   LLM이 같다고 한 표기(보이기만 — 틀렸으면 python run.py ops learn-reject {coord_layer()} <표기> --actor <이름>):")
        body += [f"     {x['from']} → {x['to']} · 행 {x['rows']}" for x in rv["llm_same"]]
    _MARK["up"] = (rv["lowres"], rv["lowres_at"])    # 판정 끝 줄이 같은 수 · 붙는 노드를 다시 말한다 (B217 ② · B237 ③)
    if step and rv["lowres"]:
        body += _screen.items("   ref 빈 행(상위로 붙음 · 보이기만): ", [f"{up} {n}행 → {rv['lowres_at'][up]}" for up, n in rv["lowres"]])
    return provisional.preview_text(rv["plan"]), body


#: 끝 줄의 묶음 셈(B257 ③ — matcher.STATS의 열쇠 그대로)
BATCH_KEYS = ("묶음", "언급", "같다", "새것", "애매", "무리병합")


def batch_plan(info):
    """판정 예고의 묶음 셈(B257 ③) — 판정에 오를 언급 · 묶음 · 묶음 사이 확인 예정(LLM 상한 = 묶음 + 묶음 사이)."""
    return (f"언급 {info.get('언급', 0):,} · 묶음 {info.get('묶음', 0):,} · 묶음 사이 확인 예정 {info.get('묶음사이', 0):,}"
            f"(LLM ≤ {info.get('예상_호출', 0):,}회)")


def plan_body(info):
    """판정 예고 줄의 본문 — 값 · 표기 · 사전 히트 · 목록 밖 좌표 → LLM 상한 · 닫힌 분류 판단 상한(B181 ① — 있을 때만)."""
    return (f"entity 값 {info['값_수']:,}건(표기 {info['표기_종수']:,}종 · 사전 히트 {info['사전_히트']:,}건) · 목록 밖 좌표 "
            f"{info['목록밖_좌표']:,}표기 → {batch_plan(info)}"
            + (f" · 닫힌 분류 판단 ≤ {info['닫힌_분류']:,}회" if info.get("닫힌_분류") else ""))


def build_screen(step=False, stage=None, prose=False):
    """인입 화면 — **판정 예고**와 **끝 요약 한 줄** (B72 ②).

    예고는 판정 **전에** 무LLM으로 센 수다(B22·B69와 같은 규율): 「표기 k종 중
    사전이 h종을 이미 안다 → 최대 k−h회」. 요약은 그래프·큐의 **실물 수**다 —
    화면이 제 계산을 하지 않는다.

    큐는 **집계 단위**로 말한다(B72 ②): `unknown_field 1종(meta 118행)`. 행마다
    한 건이면 사람이 판정할 하나가 118건 밑에 묻힌다.
    """
    from cli.extract_screen import extract_screen       # 추출 화면 칸(B150 — 800행 상한으로 나눴다)
    _ex = extract_screen(step=step, stage=stage)
    _judge = dict(stage or {})

    def notice(info):
        if str(info.get("단계", "")).startswith(("추출", "개요")):
            # 산문 추출 화면은 세 진입이 같은 함수다 (B97 ①②)
            out = _ex(info)
            if info["단계"] == "추출끝" and stage is not None:
                stage.update(_judge)              # 누적 줄·비용 줄이 다시 판정을 가리킨다
            return out
        if info.get("단계") in also_screen.STAGES:        # 골격 단의 문 · 확정한 공정 · 쓰기 전 판정 결과 (B197 ②④)
            (info.get("단계") == "판정결과" and getattr(_LG.ON_ROW, "flush", lambda: None)())   # 판정 표는 그 앞에서 닫는다(B211 ①)
            return also_screen.notice(info, step)
        if info.get("단계") == "렌즈예고":
            # **호출 전 예고**(B91 ①) — 렌즈가 둘 이상일 때만 온다 · 거름은 LLM 0 ·
            # 이 줄이 추출 예고의 자리다(B97 ① — 두 줄 0) · `--step`이면 여기서 묻는다
            head = (f"렌즈 {len(info['렌즈'])}({' · '.join(info['렌즈'])}) × 청크 "
                    f"{info['청크']:,} → 거름 뒤 LLM ≤ {info['호출']:,}회 "
                    f"(관련성 문턱 {info['문턱']} · 건너뜀 {info['거름']:,})")
            # 머리는 늘(B99 ④) — `--step`이면 묻는다
            return _step_gate(7, f"렌즈 예고 — {head}", prose=True, ask=step, site="ingest.go.lens_preview")
        if info.get("단계") == "렌즈상한":
            # **넘으면 묻는다** — 비대화형이면 멈춘다(조용한 절단 0 · 문서는 보류로 남는다)
            print(f"   렌즈 호출 상한 {info['상한']:,} 초과 — 예상 {info['호출']:,}회")
            if not _screen.interactive():
                print("     비대화형이라 멈춘다 — 손잡이 lens_call_cap을 올리거나 렌즈를 줄인다 "
                      "(python run.py show knobs · python -m cli.register lenses <dt>)")
                return False
            return _screen.answer("     그래도 부를까? [y/N] ", "yes", eof=False, need=_screen.need("ingest.go.lens_cap", "렌즈 상한"))
        if info.get("단계") == "판정예고":
            lz = f"[{info['렌즈']}] " if info.get("렌즈") else ""
            body = plan_body(info)
            if info.get("추출뒤") and stage is not None:
                # 산문 판정의 총수 = 추출이 낸 개체 수(B99 ⑦ — 레코드 수가 아니다)
                stage.update({"이름": JUDGE, "값": 0, "총": info["값_수"], "t0": None})
                _judge.update(stage)
            if info.get("추출뒤"):
                # 산문은 **추출 뒤 단계 머리**가 이 줄이다(B97 ④ · 늘 — B99 ④) — `--step`이면 묻는다 · 머리 아래 사람 후보 (B140 ①②)
                lines, ask_fn = also_screen.step8(info, step)   # 쌍별 예고 · 골격 단(B197) · 사람 후보(B140) — 머리 아래 · 물음
                return _step_gate(8, lz + body, prose=True, ask=step, body=lines, ask_fn=ask_fn) and judge_open(True, info)
            from core.build import replay as _rp      # 멈춘 실행의 중간 저장(B165 ③) — 쓰는가 · 버렸나 한 줄
            if _rp.PARTIAL.get("버림") is not None:
                _screen.say("   중간 저장 — 원본이 바뀌어 중간 저장을 쓰지 않는다", "aux")
            elif _rp.PARTIAL.get("행"):
                _screen.say(f"   중간 저장 — 멈춘 실행의 판정 {_rp.PARTIAL['행']:,}행을 재생 재료로(끝난 그룹은 LLM 0)", "aux")
            judge_open(False, info, None if step else f"   판정 예고 {lz}— {body}")   # --step이면 관문 3이 같은 수를 찍었다
            return
        _screen.close()                              # 끝 요약 앞에서 값 표를 닫는다 (B98 ⑥)
        q = info.get("큐") or {}
        head = " · ".join(f"{k} {n}종({rows}행)" for k, (n, rows) in sorted(q.items()))
        j = info.get("판정") or {}
        if j.get("조립"):
            # **어떻게 좁혔나를 화면이 말한다**(B73 ① · B75 ① 임베딩/겹침을 갈라) · `관문으로 끝`은 판정 없이 끝난 수
            # (B75 ② · B142 ①) · `경로`는 경로 호환 같은 이름으로 붙은 수(B142 ② — LLM 0) · 묶음 셈(B257 ③)
            from core.matcher import candidate_top_n
            print(f"   판정 — 호출 {j.get('판정', 0):,} · 사전 {j.get('사전', 0):,} · 경로 {j.get('경로', 0):,} · "
                  f"관문으로 끝 {j.get('관문끝', 0):,} · "
                  f"좁힘 — 임베딩 {j.get('임베딩', 0):,} · 겹침 {j.get('겹침', 0):,} · "
                  f"후보 평균 {j['후보합'] / max(1, j['조립']):.1f}"
                  f"(상한 {candidate_top_n()})"
                  + "".join(f" · {k.replace('무리병합', '무리 병합')} {j.get(k, 0):,}" for k in BATCH_KEYS if j.get("묶음")))
        rp = info.get("재생") or {}
        if any(rp.values()):
            # **판정 재생**(B106 ②) — 지난 대장으로 붙인 값과 다시 판정한 값(사유별)
            print(f"   판정 재생 — 재생 {rp.get('재생', 0):,} · 재판정 {rp.get('재판정', 0):,}("
                  + " · ".join(f"{k} {rp.get(k, 0):,}" for k in ("키 없음", "대상 없음", "끔", "근거 바뀜")) + ")"
                  + (f" · 재생 불확실 {rp['불확실']:,} → 2차 {rp.get('2차', 0):,} → 바뀜 {rp.get('2차 바뀜', 0):,}"
                     if rp.get("불확실") else ""))
        # 결과만 보이는 세 머리(판정 · 부착·엣지 · 큐) — 늘 낸다(B99 ④) · `--step`이면 묻는다
        u2 = gateway.usage_total()
        # 이 셋은 **저장 뒤**다(B109 ② — 멈춰도 되돌리지 않는다): 멈추면 남은 머리는 묻지 않고 내기만 한다(B118 ④)
        _pre = also_screen.asked_pop()                 # 쓰기 전 판정 결과에서 이미 물었다(B197 ④) — 여기서는 내기만
        go = _step_gate(4, prose=prose, ask=step and not _pre, saved=True, detail=f"새 노드(auto) {info.get('auto', 0)} · "
                        f"LLM 호출 {u2['calls']:,}")
        _hf = (f" · 제목 개체 폴백 {info['제목폴백']:,}행" if info.get("제목폴백") else "") + (f" · 그림 조각 {info['그림 조각']}" if info.get("그림 조각") else "")  # B115 ③ · B259 ⑤
        from core.build import ledger as _lg196
        _lk = info.get("연결") or _lg196.link_counts([])
        go = _step_gate(5, prose=prose, ask=step and go, saved=True, detail=f"엣지 +{info.get('엣지', 0)} · "
                        f"좌표 폴백 {info.get('저해상도', 0)} · ref 빈 행 {_lk['ref 빈 행']}{_hf}") and go
        from cli import result_screen
        _step_gate(6, head or "큐 0", prose=prose, ask=step and go, saved=True,     # 값 충돌 (노드, 칸) 한 줄 · 칸별 상위(B209 ③)
                   body=result_screen.conflict_lines(info.get("충돌")))
        _orphan_next(info.get("doc_id"))
        print(f"   인입 끝 — 노드 +{info.get('노드', 0):,}"
              f"(auto {info.get('auto', 0):,}) · 엣지 +{info.get('엣지', 0):,} · "
              f"{_lg196.link_line(_lk, info.get('저해상도', 0))}{_hf}"
              + (f" · 큐: {head}" if head else " · 큐 0")
              + f" · {_screen.usage_pair(doc_since(), '이 문서')}")
        if info.get("사람"):                      # 사람 후보 한 줄 (B140 ③)
            from cli import human_gate
            print(human_gate.end_line(info["사람"]))
        # **문서 끝 결과표**(B99 ⑤) — 층별 증감 · 이번/이전 큐 · LLM 지점별
        LAST_RESULT["res"] = info.get("결과")
        result_screen.show(info.get("결과"))
        result_screen.show_reconcile(info.get("맞춤"), limit=LIST_LIMIT)     # 맞춤표 (B112 ①④⑤)
        # **인입 끝 목록**(B102 ⑦ → B149 ④) — 원인 묶음(못 찾은 것 · 값은 가장 위 원인에서 한 번) · `show report`와 같은 함수 · 줄 상한
        _doc = (info.get("결과") or {}).get("doc_id")
        if _doc:
            from cli.report_cause import cause_block
            _ln = cause_block(_doc, limit=LIST_LIMIT)
            for ln in _ln:
                print(ln)
            if _ln:
                print(f"    전체는 python run.py show report {_doc}")
    return notice


#: 인입 끝 원인 묶음의 줄 상한(층마다) — 전체는 `show report`.
LIST_LIMIT = 8

#: 마지막 문서의 결과 묶음 — 일괄 투입 끝 줄이 문서별로 모은다(`cli/ingest.ingest_file`).
LAST_RESULT = {"res": None}


#: 청크 목차 라벨 칸 폭(B202 ⑤ — 화면 박자 · 손잡이 아님)
LABEL_W = 132


def toc_lines(info):
    """**청크 목차**(B112 ③) — 청크 전부 · `# · 라벨 · 좌표 · 상태 · 글자 수` + 표 아래 청크 맞춤 줄."""
    toc = info.get("목차") or []
    if not toc:
        return []
    out = ["   " + _screen.pad("#", 5) + _screen.pad("라벨", LABEL_W + 2) + _screen.pad("좌표", 18)
           + _screen.pad("상태", 8) + "글자"]
    for n, lab, co, st, ch in toc:                 # 라벨은 가운데를 줄인다 — 앞 · 끝이 보인다(B202 ⑤)
        out.append("   " + _screen.pad(n, 5) + _screen.pad(_screen.cut_mid(lab, LABEL_W), LABEL_W + 2)
                   + _screen.pad(_screen.cut(str(co), 16), 18) + _screen.pad(st, 8) + f"{ch:,}")
    from collections import Counter
    c = Counter(st for *_x, st, _ch in toc)
    out.append(f"   청크(산문) {len(toc):,} = 부름 {c.get('부름', 0):,} + ref {c.get('ref', 0):,} + "
               f"거름 {c.get('거름', 0):,} + 재사용 {c.get('재사용', 0):,}"
               + (f" + 거름 — 사람 drop {c['거름 — 사람 drop']:,}" if c.get("거름 — 사람 drop") else ""))
    return out


def end_lists(info):
    """추출 끝의 **개체 0 청크 · 실패 청크 목록**(라벨 + 앞부분 40자 · B112 ③)."""
    out = []
    if info.get("개체0"):
        out.append(f"   개체 0 청크 {len(info['개체0']):,} — 라벨 · 앞부분")
        out += [f"     {_screen.pad(_screen.cut(lab, 40), 42)}「{head}」" for lab, head in info["개체0"]]
    if info.get("실패목록"):
        out.append(f"   실패 청크 {len(info['실패목록']):,} — 라벨 · 사유")
        out += [f"     {_screen.pad(_screen.cut(lab, 40), 42)}{why}" for lab, why in info["실패목록"]]
    return out


def reinforce_screen(stage=None):
    """**연결 보강 화면**(B115 ④ · 지점 ⑫) — 예고(대상 n · 재생 r → LLM ≤ k회 · 상한) · 진행(대상마다 결과 — 판정이 있었던
    것만 · `-v`면 전부) · 끝(이어짐 · 재생 · 못 고름 · 버림 · 사용량). 끝 줄 전문은 마무리 줄(`reinforce.line`)이 낸다."""
    def notice(info):
        k = info.get("단계")
        if k == "보강예고":
            if stage is not None:
                import time
                stage.update({"이름": "연결 보강", "값": 0, "총": info["대상"], "t0": time.monotonic()})
            why = " · mock — 선별 규칙 없음(호출 0)" if info.get("mock") else ""
            _screen.say(f"   연결 보강 예고 — 대상 {info['대상']:,}(엣지 없는 · 공정에만 붙은 개체 · 재생 {info['재생']:,}) "
                        f"→ LLM ≤ {info['호출']:,}회(상한 reinforce_call_cap {info['상한']:,}){why}", "head")
        elif k == "보강진행":
            if stage is not None:
                stage["값"] = info["i"]
            if info.get("결과") and (_screen.VERBOSE or not str(info["결과"]).startswith("못 고름")):
                _screen.say(f"     {info['i']}/{info['m']} {info.get('표기')} — {info['결과']}", "aux")
            _LOG.info("연결 보강 %s/%s %s — %s", info["i"], info["m"], info.get("표기"), info.get("결과"))
        elif k == "보강끝":
            _screen.say(f"   연결 보강 끝 — 이어짐 {info['붙음']:,} · 재생 {info['재생']:,} · 못 고름 {info['못 고름']:,} · "
                        f"버림 {info['버림']:,} · {_screen.usage_line(info.get('since'))}", "head")
        return None
    return notice


def ticker_where(stage):
    """누적 줄의 「어디」 — `stage`(이름 · 값/총)를 그대로 읽는다."""
    def where():
        import time
        n, t, t0 = stage.get("값") or 0, stage.get("총"), stage.get("t0")
        if stage.get("이름") == JUDGE:              # 값(처리한 대장 행)과 판정 호출을 가른다 — 남은 것은 남은 값(B142 ⑥)
            out = (f"{JUDGE}" + (f" 값 {n:,}/{t:,} · 판정 호출 {stage.get('호출') or 0:,} · 남은 값 {max(0, t - n):,}"
                                 if t else ""))
        else:
            out = f"{stage.get('이름', '?')}" + (f" {n:,}/{t:,} · 남은 {max(0, t - n):,}" if t else "")
        if t and n and t0:                            # 예상 — 지금까지의 속도 그대로 (B99 ⑦)
            out += f" · 예상 {(time.monotonic() - t0) / n * max(0, t - n) / 60:.1f}분"
        return out
    return where


def judge_progress(total, stage=None, every=0, stride=None):
    """판정 진행 줄 — 보폭마다 **새 줄로** 남긴다 (B73 ① · B75 ③ⓑ · 보폭 B81 ④).

    보폭은 **값 N개마다**다(`--progress-every` · 설정 키 `PROGRESS_EVERY` · 기본 25).
    구판은 `total // 10`이라 문서가 크면 텀이 길고 작으면 매 값이었다(사내 실측 2026-09-22).
    2만 토큰을 쓰고 나서야 비용을 알았다는 것이 이 줄이 생긴 이유다(좌표 태깅 진행 줄 B69 ②와 같은 결).

    **`\r` 덮어쓰기를 버렸다**(B75 ③ⓑ): 같은 줄을 덮으면 터미널 스크롤에도, 로그
    파일에도 남지 않는다 — 중단된 실행에서 「어디까지 얼마를 썼나」를 사후에 볼 수
    없었다(사내 실측 열넷째). 로그로도 같은 줄을 남긴다.

    `every`가 있으면 값 N개마다 **묻는다**(`--step-every`) — 비용이 쌓이는 단계는
    판정 하나뿐이라 멈춤 자리도 여기 하나다. `q`면 `Stopped`를 던지고, 그 문서는
    그래프·사전·큐 쓰기 0이다(되돌림은 `pipeline.run_document`가 한다).
    """
    def total_now():
        # **총수는 단계가 정한다**(B99 ⑦ — 산문은 추출이 끝나야 개체 수를 안다)
        return (stage or {}).get("총") or total

    def line(n, u):
        # 누적에 대장 집계(B81 ④) · 값 = 처리한 값(대장 행) / 예고의 값 수 · 호출 = 판정 호출(B102 ⑦) · 사건 꼴(B223 ①)
        return _screen.event_line({"단계": JUDGE, "때": "진행", "i": max(TALLY["값"], 1), "n": total_now(), "호출": n,
                                   "덧": [f"사전 {TALLY['사전']:,}", f"NEW {TALLY['NEW']:,}", f"불확실 {TALLY['불확실']:,}",
                                          f"큐 {TALLY['큐']:,}"]}, (stage or {}).get("t0"))

    step_n = max(1, int(stride or gateway.config().get("progress_every") or 25))

    def progress(stats):
        n, b = stats.get("판정", 0), stats.get("묶음", 0) + stats.get("묶음사이", 0)
        if stage is not None:                        # 값은 대장 행이 센다(`row_printer`) — 여기는 판정 호출(B142 ⑥)
            stage["호출"] = n
            stage.setdefault("t0", __import__("time").monotonic())
        if b and not TALLY["값"]:                    # 구축 전 묶음 판정(B257 ③ — 묶음마다 한 줄 · `--step-every`는 묶음 N개마다 묻는다 — B262)
            _screen.inline(_screen.event_line({"단계": "묶음 판정", "때": "진행", "i": n, "n": b,
                                               "덧": [f"언급 {stats.get('언급', 0):,}"]}, (stage or {}).get("t0")), "prog")
            if every and n % every == 0:
                _judge_gate(TALLY["값"], n, total_now(), gateway.usage_total())
            return
        u = gateway.usage_total()
        if n == 1 or n % step_n == 0 or n == total_now():
            _screen.inline(line(n, u), "prog")      # 값 표가 이어지는 중이면 구분 행
            _LOG.info("판정 진행 — 값 %d/%d · 호출 %d · 누적 %s",
                      n, total_now() or 0, n, _screen.tokens(u))
        if every and n % every == 0 and n < (total_now() or 0):
            _judge_gate(TALLY["값"], n, total_now(), u)
    return progress


def group_gate(step=False):
    """**그룹 요약 줄**(B165 ①②) — 표의 공정 그룹 하나가 끝날 때(`ledger.ON_GROUP` · 수는 대장에서 센 것 그대로) ·
    `--step`(대화형)이면 그룹 경계에서 묻는다 — `q`는 사람의 멈춤(`Stopped` — 되돌림 · 중간 저장은 남는다 · 다시 치면 끝난
    그룹은 재생). 마지막 그룹 · 비대화형 · `--step` 없음은 묻지 않는다."""
    def on_group(info):
        from cli import coord_table
        from core.build import ledger as _lg
        getattr(_lg.ON_ROW, "flush", lambda: None)()   # 그룹의 마지막 행 줄 먼저(B208 ①)
        s, t, rows = info["요약"], info["누계"], info.get("rows") or []
        o = coord_table.totals(rows)                 # 값의 결과 — 아래 좌표 줄과 같은 셈(B176)
        _screen.close()
        _screen.say(f"   [그룹 {info['번째']}] {info['이름']} — 행 {info['행']:,} · 값 {s['값']:,} · 붙음 {o['붙음']:,} · "
                    f"새로 {o['새로']:,}(검토 {o['검토']:,}) · 보류 {o['보류']:,} · LLM 호출 {s['호출']:,} · "
                    f"골격 밖 좌표 {s['골격밖']:,} · 누계 값 {t['값']:,} · 호출 {t['호출']:,}", "head")
        coord_table.show(rows)                       # 그 그룹의 좌표마다 한 줄(B176 ②)
        if info.get("끝") or not step or not _screen.interactive():
            return
        _screen.say(f"   그룹 판정 행 — python run.py show report {info['doc_id']} --rows (중간 저장)", "aux")
        if not _screen.answer("   [계속 c / 멈춤 q] ", "go", eof=True, need=_screen.need("ingest.go.process_group", "공정 그룹", group=info["이름"])):
            from core.build.entry import Stopped
            raise Stopped(f"사람이 멈췄다 — 공정 그룹 '{info['이름']}'까지 (그래프 쓰기 0 · 중간 저장은 남는다 — "
                          f"다시 치면 끝난 그룹은 재생 · LLM 0)")
    return on_group


def _judge_gate(v, n, total, u):
    """판정 **안**의 멈춤 자리 (B75 ③ⓒ). 비대화형이면 묻지 않는다 · `v` 처리한 값 · `n` 판정 호출(B142 ⑥)."""
    if not _screen.interactive():
        return
    left = max(0, (total or 0) - v)
    _screen.say(f"   [판정] 값 {v:,}/{total:,} · 판정 호출 {n:,} · 누적 {_screen.tokens(u)} · "
                f"남은 값 {left:,}", "prog")
    if not _screen.answer("   [계속 c / 멈춤 q] ", "go", eof=True, need=_screen.need("ingest.go.judge_mid", "판정 중간")):
        from core.build.entry import Stopped
        raise Stopped(f"사람이 멈췄다 — 판정 값 {n}/{total} (그래프 쓰기 0 · "
                      f"체크포인트는 남는다)")
