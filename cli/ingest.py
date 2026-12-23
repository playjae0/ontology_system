# -*- coding: utf-8 -*-
"""칸 3.1 — 일괄 투입 — 파일 하나 또는 경로 하나로 **선택 → 파싱 → 인입**을 잇는다 (문서 6 §6.4 · B46).

  python run.py ingest-file <문서> [--doc-type X] [--dry-run] [--coord-llm off|<종수>] [--no-images] [--no-capture]
                                  [--step] [--step-every N] [--narrow embed|overlap]
                                  [--progress-every N] [--sheets "2-3:read 4:ref *:ref"|auto]
                                  [--no-sheet-llm] [--coord <골격 이름|none>] [--revise] [--no-replay] [--split-only | --extract-only]
                                  [--interpret](PPT · PDF · --split-only와만 — 쪽 해석 시험 운행 · B233) [-v] [--no-color]
  python run.py ingest-dir  [<경로>] [--doc-type X] [--dry-run] [--coord-llm off|<종수>]
                                  [--narrow embed|overlap] [--progress-every N] [--sheets auto] [--revise] [--no-replay]
                                  (경로를 생략하면 ⓪원본 자리 `<상태>/raw/` 전체)

기존 `parse run`·`build`는 그대로다 — 이것은 그 **위**의 편의 명령이고 같은 코드를 부른다
(`cli.parse.run_parse` · `core.pipeline.run_document`).

**선택의 규칙**(B46 조건 셋):
  ① 무엇으로 골랐는지 화면과 인입 기록(`doc_registry.json`의 `routing`)에 남긴다.
  ② `--dry-run`은 선택 결과만 보이고 파싱·인입을 하지 않는다.
  ③ 유일 일치만 자동으로 간다 — **둘 이상·0건이면 사람에게 올리고 멈춘다**(미선택).
`--coord-llm`은 좌표 태깅에서 **묻는 표기 종수의 상한**이다(기본 100 · `off`면 0회).
행 수가 아니다 — 같은 표기를 여러 행이 써도 묻는 것은 한 번이다(B69 ①). 상한을 넘는
표기는 묻지 않고 목록 밖 그대로 둔다(인입의 `orphan_anchor`) — 배치는 멈추지 않는다.
**시트 역할 관문**(B83): 시트 둘 이상인 엑셀을 prose로 넣을 때 **문서마다 한 번** 역할을
정한다(`prose`·`ref`·`skip`) — 답은 `registry/sheet_roles/<doc_id>.json`에 남고 같은 문서는
다시 묻지 않는다. 비대화형(파이프 · `ingest-dir` · EOF)에서는 **묻지 않고 거부**한다 —
조용한 기본값이 없다. `--sheets "<선택>:<역할> …"`로 미리 줄 수 있다(관문 건너뜀).
관문 표는 **로직 제안과 LLM 제안**을 나란히 보이고 어긋나면 기본 제안이 `ref`다(모르면 ref ·
`--no-sheet-llm`이면 로직만). 대량은 **자동 모드** `--sheets auto` — 합의한 시트만 자동이고
어긋난 시트는 `ref` + 승격 후보(기록과 화면 · B91 ②).

**같은 doc_id가 다른 원본 경로에서 오면 멈춘다**(B102 ⑧) — 다른 문서면 파일 이름을 바꾸고,
같은 문서의 개정이면 `--revise`(폴더에 주면 그 폴더 전부 — 폴더를 옮긴 경우).
`--coord <골격 이름|none>`은 문서 좌표(문서가 어느 공정의 것인가)다 — 답은 `registry/doc_coords.json`.

`--doc-type`을 주면 스캔하지 않고 그것으로 본다(사람 지정 — 기본 경로). 비정형(pptx)은
헤더 지문이 없어 스캔 대상이 아니다 — 지정 없이 오면 미선택으로 남는다.

**문서 단위 독립**(C14의 연장) — 한 건의 실패가 나머지를 멈추지 않고, 끝에 성공·실패·
미선택 목록을 모아 보인다.
"""
from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path

from cli._gate import require_live_or_allow    # mock 관문 (B48)
from cli.parse import CAP_DEFAULT, coord_cap_of, load_adapter, run_parse
from cli import _screen
from cli import provisional_ask as PA      # 잠정 골격 노드 한 줄의 물음 (B184 ③)
from cli import ingest_screen as SCR
from cli import sheet_gate as SG
from core import paths
from core.llm import gateway, narrow
from core.state import log, registry, store
from core.state.bootstrap import coord_layer
from core.build import ledger as _ledger
from core.build.entry import finalize, run_document

ROOT = Path(__file__).resolve().parent.parent

# **진행 줄은 로그에도 남는다**(B75 ③ⓑ) — 화면을 놓치면 기록이 없다.
_LOG = log.get("cli.ingest")

# reader가 여는 포맷 — 그 밖은 「지원 밖」으로 목록에만 남긴다.
# **목록은 리더가 소유한다**(B53) — 여기에 복제하면 리더에 포맷을 더해도 투입이 막는다.
from parser.reader import GRID_EXT, PROSE_EXT, SUPPORTED   # noqa: E402,F401
from parser.reader import MissingDependency              # noqa: E402

OK, FAIL, SKIP = "성공", "실패", "미선택"


def _norm_path(p, recorded=False):
    """경로 비교용 정규화 — 상대/절대·`./`·심볼릭 링크 차이로 헛경고를 내지 않는다.

    **기록의 표기만**(`recorded`) 상태 루트 기준 상대일 수 있다(B79 ②) — 그것만 되돌린다(그러지 않으면 이사 한 번에
    「다른 경로에서 인입된 적 있다」가 전건 뜬다). **지금 친 경로는 작업 폴더 기준**이다(B141 ② — 같은 파일을 상대 경로로
    다시 넣으면 상태 루트 아래로 잘못 되돌려 멈췄다)."""
    q = paths.from_home(p) if recorded else Path(p)
    try:
        return str(q.resolve())
    except OSError:
        return str(q.absolute())


def doc_id_of(path):
    """**같은 문서는 항상 같은 doc_id** (재인입 계약) — 파일명 stem, 공백은 `_`.

    경로는 넣지 않는다 — 폴더를 옮겨도 같은 문서다(D-110). 대신 **다른 폴더의 같은
    이름은 같은 문서로 취급된다** — 그 경우 인입은 「개정」으로 돌고, 이 명령은 등록
    대장의 `source_path`가 다르면 화면에 경고한다.
    """
    return re.sub(r"\s+", "_", Path(path).stem.strip())


from cli.ingest_select import _basis_line, _form_line, form_of, select   # noqa: E402,F401 — 선택 칸 (B190 ②)


def narrow_notice():
    """후보 좁히기가 **무엇으로** 도는지 — 임베딩이 없어도 인입은 선다(B75 ①).

    사내 실측 열넷째: 임베딩 모델 미설정이 인입을 통째로 세웠다. 이제 겹침으로
    떨어지되 **그 사실을 말한다** — 말하지 않으면 같은 문서의 두 산출이 왜 다른지
    사람이 모른다.
    """
    mode, why = narrow.narrow_choice()
    if why == "미설정":
        print("   임베딩 미설정 — 겹침으로 좁힌다(--narrow embed로 강제 가능)")
    elif why == "플래그":
        print(f"   후보 좁히기 — {mode} (플래그가 설정을 이긴다)")


def _ingest_file_select(doc, sel, row, step, revise=False, dry_run=False):
    """선택 판정과 그 앞 검사 — 형태 대조 · 경로 경고 · `--dry-run`.

    `ingest_file`에서 단계로 떼어냈다(B78 2c). 돌려주는 값이 `None`이 아니면
    호출부는 그 행을 그대로 돌려준다(여기서 끝난다). `step`은 **되돌려 준다** —
    비대화형이면 여기서 꺼지고, 그 사실이 호출부에도 반영돼야 한다.
    """
    stage = {"이름": "선택", "값": 0, "총": 0}
    print(f"[투입] {Path(doc).name} → doc_id {sel['doc_id']}")
    narrow_notice()
    if sel["status"] != "chosen":
        print(f"   {'■' if sel.get('stop') else '미선택 —'} {sel['reason']}")
        for _ln in sel.get("next") or []:          # 일치 0건 — 완성된 등록 줄 (B190 ②)
            print(f"   {_ln}")
        if sel.get("queue") and not dry_run:       # 양식이 맞지 않는다 — 문서 단위 실패는 큐로 드러난다(C14)
            store.enqueue("parse_failure", sel["reason"], sel["doc_id"], {"doc_type": sel["doc_type"], "source_path": str(doc), "defects": [sel["reason"], *sel["next"][:-1]]})
            print("   큐: parse_failure 1건 (같은 내용)")
        row["status"] = FAIL if sel.get("stop") else row["status"]
        return row, None, step
    print(f"   선택 근거: {row['basis']}")
    if sel.get("basic"):                          # 기본 어댑터 doc_type — 형식으로 고른 기본 어댑터 (B224 ①)
        print(f"   {sel['basic']}")
    # **`--step`은 대화형에서만 산다**(B72 ④) — 비대화형·일괄에서 묻고 EOF를 받으면
    # 실행 전체가 첫 단계에서 멈춘다. 무시하되 **그 사실을 말한다.**
    if step and not _screen.interactive():
        print("   (--step 무시 — 비대화형이다. 단계별로 보려면 터미널에서 돌린다)")
        step = False
    if not SCR._step_gate(0, row["basis"] if step else row["basis"].split("\n")[0], prose=(registry.schema_of(
            sel.get("doc_type")) or {}).get("payload_kind") == "prose", ask=step):
        row.update(status=SKIP, reason="사람이 멈췄다 — 선택까지")
        return row, None, step
    # **판정과 어댑터가 어긋나면 말한다** — 조용히 넘기면 관리계획서가 산문으로,
    # 목차 보고서가 표로 읽히고 그 사실이 어디에도 남지 않는다. 막지는 않는다:
    # 사람이 지정한 doc_type을 판정이 뒤집으면 지정이 무의미해진다(C37은 「어느
    # 갈래로 읽는가」를 정할 뿐 「사람의 지정을 이긴다」고 하지 않는다).
    _f = (sel.get("basis") or {}).get("form") or {}
    _kind = (registry.schema_of(sel["doc_type"]) or {}).get("payload_kind")
    if _f.get("verdict") and _kind and _f["verdict"] != _kind:
        print(f"   ⚠ 형태 판정({_f['verdict']})과 어댑터의 payload_kind({_kind})가 "
              f"어긋난다 — 지정대로 진행하되 이 사실이 인입 기록에 남는다")
    prev = store.read(store.DOC_REGISTRY, {}).get(sel["doc_id"])
    # **경로 전체를 비교한다**(B55 ⑧). 구판은 **파일명**을 비교했는데 doc_id가
    # 파일명 stem 파생이라(D-110) 같은 doc_id면 파일명이 항상 같다 — 조건이 참이 될
    # 수 없어, 「다른 폴더의 같은 이름」이라는 D-110의 **대가**가 화면에 뜬 적이 없다.
    # **다른 원본 경로의 같은 doc_id는 상태 거부다**(B102 ⑧) — 구판은 경고만 하고 개정으로
    # 돌아, 다른 폴더의 같은 이름 문서가 앞 문서의 그래프·대장을 조용히 덮었다. 개정이면
    # 사람이 `--revise`로 말한다(폴더에 주면 그 폴더 전부 — 폴더를 옮긴 경우 · `--dry-run`은 말만 한다).
    if prev and prev.get("source_path") and _norm_path(prev["source_path"], recorded=True) != _norm_path(doc):
        if dry_run and not revise:                # 선택만 보는 자리 — 쓰기 0이라 멈추지 않고 말만 한다
            print(f"   ⚠ 같은 doc_id가 다른 원본 경로에서 인입된 적 있다({prev['source_path']}) — "
                  f"실제 인입이면 멈춘다(개정이면 --revise)")
        elif not revise:
            print(f"   [상태] 같은 doc_id({sel['doc_id']})가 다른 원본 경로에서 인입된 적 있다"
                  f"({prev['source_path']}) — 멈춘다\n"
                  f"  ▶ 다음 줄 — 다른 문서면 파일 이름을 바꾼다 · 같은 문서의 개정이면:\n"
                  f"     python run.py ingest-file {doc} --revise")
            row.update(status=FAIL, reason="[상태] 같은 doc_id · 다른 원본 경로 — 이름 변경 또는 --revise")
            return row, None, step
        print(f"   개정 — 같은 doc_id의 앞 원본({prev['source_path']})을 이 파일로 바꾼다(--revise)")
    return None, stage, step


# ── 시트 역할 관문 — 한 벌은 `cli/sheet_gate.py`다 (B83 ③ · B86 ⑤) ──────────────
def _sheet_gate(doc, sel, *, spec=None, dry_run=False, ask=True, coord=None):
    """인입의 관문 자리 — **갈래는 등록부의 `payload_kind`로 안다**(D-164 ①).

    형태 판정이 기권해도 **실제로 시트 전부를 도는 갈래**를 가린다. 묻는 말·기록·
    거부 문면은 `sheet_gate.gate()` 한 벌이다(등록 표본과 같은 함수 · B86 ⑤).
    """
    _sc = registry.schema_of(sel.get("doc_type"))
    kind = (_sc.get("payload_kind") or "table") if _sc else None                    # 생략 = 표 (B214 ①)
    roles, stop = SG.gate(doc, sel["doc_id"], kind, spec=spec, dry_run=dry_run, ask=ask, picked=sel.get("sheet"))
    if stop is None:
        # **문서 좌표**도 이 관문 자리에서 정한다(B102 ② — 한 번 묻는다 · 한 줄)
        from cli import doc_coord as DC
        return roles, None, DC.decide(doc, sel["doc_id"], spec=coord, ask=ask and not dry_run,
                                        write=not dry_run, prose=kind == "prose", sheets=list(roles or {}))[0]
    return None, {"status": FAIL if stop["kind"] == SG.REFUSED else SKIP,
                  "reason": stop["reason"]}, None


def _value_count(env, sel):
    """판정 예고의 값 수 — `decision_plan`과 같은 함수(표 · 산문은 0 — 추출 뒤에 안다)."""
    if env.get("payload_kind") != "table":
        return 0
    from core.build.entry import _entity_surfaces, decision_plan
    _sc = registry.schema_of(sel["doc_type"]) or {}
    return decision_plan(_entity_surfaces(env, _sc),
                         [x.get("process_ref") for x in (env.get("records") or []) if x.get("process_ref")],
                         _sc.get("layer") or coord_layer())["값_수"]


def _clash(env, sel, row, doc, spent=""):
    """**속성 값의 부딪침**(B273) — 등록 관문과 같은 셈(`cardinality.measure` · LLM 0)을 이 문서에: 관문의 문턱이면 까닭 · 다음 줄을 찍고
    `row`에 적고 None(멈춘다 · 쓰기 0) · 그 아래면 판정 예고 앞의 줄."""
    from cli.register import blocks as BL
    from core.build import cardinality
    sc = registry.schema_of(sel["doc_type"]) or {}
    lay, docs = sc.get("layer") or coord_layer(), [{"doc": sel["doc_id"], "env": env}] if env.get("payload_kind") == "table" else []
    got = [{**m, **m["every"], "bad": cardinality.fails(m) or cardinality.fails(m["every"])}
           for m in cardinality.measure(docs, {**sc, "layer": lay}) if m["every"]["split"]]
    say = lambda m: f"속성 {BL.jo('「' + m['field'] + '」', '이가')} {m['target']} {m['split']}곳에서 부딪친다"      # noqa: E731
    if not any(m["bad"] for m in got):
        return [_screen.paint(f"   ? 확인 — {say(m)} — 그래프에 못 들어가는 값 {m['values'] - m['kept']}개(큐에서 사람이 고른다) · 예 {BL.cases(m, 1)[0]}", "확인") for m in got]
    print(_screen.paint(f"■ 인입 멈춤 — {Path(doc).name} (doc_id {sel['doc_id']}) · {spent or 'LLM 0 · 쓰기 0'}", "막음"))
    for m in got:
        print("\n".join([f"   {say(m)} — 이대로면 {m['values']}개 가운데 {m['kept']}개만 그래프에 들어간다", *(f"     예 {x}" for x in BL.cases(m))]))
    print(f"   ▶ 다음 줄 — 이 문서로 등록을 다시 열고 막음을 번호로 고친다(그 뒤 같은 인입 명령):\n"
          f"     python -m cli.register generate {sel['doc_type']} {lay} {shlex.quote(str(doc))}" + (" --allow-mock" if gateway.use_mock() else ""))
    row.update(status=FAIL, reason="멈춤 — " + " · ".join(map(say, got)) + " · 등록에서 역할을 고친다")
    return None


def _clash_first(doc, sel, row, roles, doc_coord):
    """**LLM을 부르기 전에** — 코드만의 파싱(좌표 태깅 · 그림의 LLM 없이 · 쓰지 않는다)으로 먼저 잰다 · 멈출 문서면 True(B273)."""
    from parser import pipeline
    if not any((x or {}).get("role") == "attribute" for x in ((registry.schema_of(sel["doc_type"]) or {}).get("fields") or {}).values()):
        return False
    try:
        res = pipeline.parse(load_adapter(str(sel["adapter"])), sel["doc_id"], str(doc), layer=coord_layer(), sheet_roles=roles, doc_coord=doc_coord, coord_cap=0, no_images=True)
        return bool(res.ok) and _clash(res.envelope, sel, row, doc) is None
    except (Exception, SystemExit) as e:       # noqa: BLE001  잴 수 없는 문서 · 설정 — 바로 뒤의 사전 점검 · 파싱이 제 말로 멈춘다
        _LOG.info("속성 값의 부딪침을 먼저 재지 못했다 — %s: %s", type(e).__name__, e)
        return False


def _step_stops(res, sel, row, ask=True, clash=()):
    """세 단계 머리(파싱·좌표·판정 예고) — `ask`(`--step`)면 묻고, 사람이 멈추면 `row`를 적고 True.

    머리와 단계 끝 줄은 `--step`이 아니어도 낸다(B99 ④).

    `ingest_file`에서 떼어냈다(B86 ④ — 선택 의존 거부를 싣다가 함수 상한 120행을 넘었다).
    """
    _rep = res.report or {}
    prose = res.envelope.get("payload_kind") == "prose"
    if not SCR._step_gate(1, prose=prose, ask=ask, detail=f"조각 {_rep.get('pieces', len(res.envelope.get('records') or res.envelope.get('chunks') or []))}건 · "
                      f"{res.envelope.get('payload_kind')}"):
        row.update(status=SKIP, reason="사람이 멈췄다 — 파싱까지")
        return True
    _ct = _rep.get("coord_tag") or {}
    _cp = _rep.get("coord_pairs") or {}             # 판정 전 좌표 쌍 (B105 ③ — 이 관문에서 멈추면 LLM 0)
    _pc, _pbody = SCR.provisional_cells(res.envelope, ask)      # 골격 칸 머리 줄 · 보이기만 하는 표(B196 ③)
    from core.build import also_stage as _AS
    from cli import also_screen as _ASC
    _ab = _AS.builder(res.envelope)
    if not prose:                                    # 표는 행의 확정한 공정 — 산문은 목차 노드화 뒤(B197 ②)
        _pm = _AS.pairs(_ab, res.envelope)
        _pbody = list(_pbody or []) + _ASC.pair_lines(_AS.pair_rows(_pm), len(_pm), table=True, doc_id=res.envelope.get("doc_id"))
    if not SCR._step_gate(2, prose=prose, ask=ask, body=_pbody, detail=f"정확 일치 {_ct.get('정확_일치', 0)} · "
                      f"{_pc} · "
                      + (f"목록 밖(기억) {_ct['기억_종수']}종 — LLM 0 · " if _ct.get("기억_종수") else "")
                      + f"LLM 호출 {_ct.get('호출', 0)} · "
                      f"공정 짝 어긋남 {_cp.get('쌍', 0)}짝({_cp.get('행', 0)}행)",
                      ask_fn=lambda: PA.gate(res.envelope)):     # 문에 걸린 표기 · 쌍 어긋남마다 처분(B184 ③ · B196 ③)
        row.update(status=SKIP, reason="사람이 멈췄다 — 좌표까지")
        return True
    if prose:
        # 산문의 판정 예고는 **추출 뒤**에 선다(B97 ④) — 표기는 추출이 끝나야 안다.
        # 관문은 추출 예고 · 추출 결과·판정 예고 둘이고 구축 안에서 묻는다(`ingest_screen.build_screen`).
        return False
    print(*clash, sep="\n", end="\n" if clash else "")
    # **판정 예고에서 멈추면 그래프에 쓴 것이 0이다** — 그 자리가 이 단계다.
    from core.build.entry import _closed_surfaces, _entity_surfaces, decision_plan
    _sc = registry.schema_of(sel["doc_type"]) or {}
    _pl = decision_plan(
        _entity_surfaces(res.envelope, _sc),
        [x.get("process_ref") for x in (res.envelope.get("records") or [])
         if x.get("process_ref")], _sc.get("layer") or coord_layer(), closed=_closed_surfaces(res.envelope, _sc))
    _pv = _AS.preview(_ab, res.envelope, schema=_sc)              # 쌍별 예고 — 산문 [5/8]과 같은 함수(B197 ③)
    if not SCR._step_gate(3, f"값 {_pl['값_수']}건 · 표기 {_pl['표기_종수']}종 "
                      f"· 사전 히트 {_pl['사전_히트']}건 → {SCR.batch_plan(_pl)}"
                      + (f" · 닫힌 분류 판단 ≤ {_pl['닫힌_분류']}회" if _pl.get("닫힌_분류") else ""), ask=ask,
                      body=_ASC.preview_screen(_pv, sel["doc_id"]) if _pv else None):
        row.update(status=SKIP, reason="사람이 멈췄다 — 판정 예고까지 "
                                       "(그래프 쓰기 0)")
        return True
    return False


def _parse_doc(doc, sel, row, coord_cap, roles, no_images, doc_coord, step, no_capture=False):
    """파싱 — 리허설 산출(파싱 앞 몫) → `run_parse` → 실패면 큐 · 행 → 시트별 조각 → **구조 관문**(B119 ③ — 고치면 다시 파싱).

    돌려주는 것은 `(파싱 결과, 쓴 자리)` · 멈추거나 실패했으면 `(None, None)`(`row`에 사유). `ingest_file`에서 떼어냈다(B119 — 함수 상한 120행)."""
    from core.state import rehearsal as _RH          # 그 종류 등록 검수의 리허설 산출 — 파싱 앞 몫 (B116 ②)
    from parser import struct_map as _SM
    for _ln in _RH.take_parse(sel.get("doc_type"), sel["doc_id"], _SM.source_hash(str(doc))):
        print("   " + _ln)
    lz = registry.lenses_of(sel.get("doc_type")) or None     # 구조 확인의 약한 구조 신호 — 좌표 층이 렌즈에 있는가 (B119 ③)

    from parser import interpret as _PI
    if _PI.ASK is not None and Path(str(doc)).suffix.lower() not in (".pptx", ".pdf"):
        print("   [해석] 쪽 문서(PPT · PDF)가 아니라 해석 없음")    # 지금처럼 간다 (B233 ①)
        _PI.ASK = None
    it_out = str(paths.work("interpret", f"{sel['doc_id']}.json")) if _PI.ASK is not None else None    # 해석 봉투 — parsed/를 덮지 않는다

    def _parse_now():
        return run_parse(str(sel["adapter"]), sel["doc_id"], str(doc),
                         out=it_out, coord_cap=coord_cap,
                         sheet_roles=roles, no_images=no_images, doc_coord=doc_coord,
                         no_capture=no_capture)
    def _refresh(r, frame):                          # 힌트 · 명령 — 그 시트만 다시(같은 파싱 · 다른 시트는 skip · 좌표 단계까지 그 시트만 · B234 ③ · B236)
        from parser import pipeline as _PL
        st = (r.report or {}).get("structure") or {}
        names = ({(c.get("meta") or {}).get("frame") for c in r.envelope["chunks"]} | set(st.get("프레임") or {})
                 | set(st.get("판정 없음") or []) | set(roles or {})) - {None, frame}
        sub, _o = run_parse(str(sel["adapter"]), sel["doc_id"], str(doc), out=False, coord_cap=coord_cap,
                            sheet_roles={**{n: "skip" for n in names}, **{k: v for k, v in (roles or {}).items() if k == frame}},
                            no_images=no_images, doc_coord=doc_coord, no_capture=no_capture)
        if not sub.ok:
            return sub
        r = _PL.splice_frame(r, sub, frame)
        store.atomic_write_bytes(Path(out), (json.dumps(r.envelope, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        return r
    res, out = _parse_now()
    if not res.ok:
        rows = SCR.fail_rows(res.failures)
        # **큐에도 싣는다**(C14 — 문서 단위 실패는 큐로 드러난다). 구판은 이
        # 경로에서 화면에만 한 줄 찍고 큐가 비어 있었다: 「화면을 놓치면 기록이
        # 없다」가 되어, 일괄 투입에서 실패가 조용히 지나갔다.
        store.enqueue("parse_failure", "; ".join(r["reason"] for r in rows)[:300],
                      sel["doc_id"], {"doc_type": sel.get("doc_type"),
                                      "source_path": str(doc),
                                      "defects": [r["reason"] for r in rows]})
        row.update(status=FAIL, reason="파싱 실패 — " + "; ".join(
            f"[{r['kind']}] {r['reason']}" for r in rows)[:300])
        print(SCR.fail_block(doc, sel["doc_id"], rows,
                         doc_type=sel.get("doc_type"), queued=1))
        return None, None
    if roles:
        from cli import sheet_screen as _SS
        print(_SS.sheet_pieces_line(res.envelope, roles))       # 파싱 끝 — 시트별 조각 (B112 ②)
    from cli import structure_screen as _STS             # 구조 표 · 약한 구조 · 사람의 고침 (B119 ③)
    res, go = _STS.gate(res, sel["doc_id"], lambda: _parse_now()[0], ask=step, layers=lz, refresh=_refresh)
    if go and _PI.ASK is not None and res.ok:             # 쪽 해석 — 판독 표 자리 (B233 ⑧)
        from cli import reading_screen as _RS
        res, go = _RS.interpret_gate(res, sel["doc_id"], lambda: _parse_now()[0], ask=step)
        if res.ok:
            _STS.md_of(sel["doc_id"], res)
    if not go:
        row.update(status=SKIP, reason="사람이 멈췄다 — 구조까지(그래프 쓰기 0)")
        return None, None
    return res, out


SPLIT_ONLY = "구조까지"
EXTRACT_ONLY = "판정까지"


def _split_only(res, sel, row):
    """**구조까지만**(B126 ④) — 멈춘다(추출 0 · 그래프 쓰기 0 · 확정한 시트는 기록 — 다음 인입이 재생) · md는 구조 단계가 이미
    썼다(`structure_screen.md_of` — B141 ① · 그 줄이 위에 있다)."""
    from core import paths
    from parser import interpret as _PI
    md = paths.export(f"split_{sel['doc_id']}" + ("@interpret" if _PI.ASK is not None else "") + ".md")   # 해석 표지 (B233)
    md = md if md.exists() else None
    print(f"   구조까지 — 추출 0 · 그래프 쓰기 0 · md {'위 줄' if md else '없음(구조 없음 — 고정 규칙 그대로)'}")
    row.update(status=SPLIT_ONLY, reason="--split-only — 구조 확인까지", split_md=str(md) if md else None)
    return row


def _extract_only(doc, sel, row, stage):
    """**판정까지**(B155 ① · B167 ①) — 구축이 저장 직전에 멈췄다(그래프 · 사전 · 큐 · 청크 · 문서 대장 쓰기 0 · 판정 대장은 중간 저장) ·
    사용량 줄 · 추출 md(산문 — 표는 추출이 없어 판정 행 `show report --rows`)를 찍고 확정 줄을 낸다(플래그 없는 같은 줄 — 추출 재사용 ·
    판정 재생 LLM 0 · 근거가 바뀐 값만 다시)."""
    from cli import extract_md
    md = extract_md.write(sel["doc_id"])
    argv = [a for a in sys.argv[1:] if a != "--extract-only"]
    again = ("python run.py " + " ".join(shlex.quote(a) for a in argv) if Path(sys.argv[0]).name == "run.py" and argv
             else f"python run.py ingest-file {shlex.quote(str(doc))} --doc-type {sel.get('doc_type')}")
    print("   " + spend_line(stage))
    see = f"추출 md {paths.show(md)}" if md else f"판정 행 python run.py show report {sel['doc_id']} --rows"
    print(f"   판정까지 — 그래프 쓰기 0 · {see} · ▶ 확정(추출 재사용 · 판정 재생 LLM 0 — 근거가 바뀐 값만 다시): {again}")
    row.update(status=EXTRACT_ONLY, reason="--extract-only — 판정까지", extract_md=str(md) if md else None, again=again)
    return row


def ingest_file(doc, doc_type=None, dry_run=False, adapter_paths=None,
                finalize_after=True, coord_cap=CAP_DEFAULT, step=False,
                step_every=0, progress_every=None, sheets=None, ask=True,
                no_images=False, preflight=None, coord=None, revise=False,
                allow_duplicate=False, split_only=False, no_capture=False, extract_only=False):
    """문서 1건 — 선택 → 파싱 → 인입. 돌려주는 것은 결과 1행(dict)이다. **예외를 밖으로
    던지지 않는다** — 문서 단위 독립(C14)이라 실패는 행에 적힌다. `split_only`(B126 ④)면 파싱 · 좌표 · 구조 확인까지만
    (추출 0 · 그래프 쓰기 0 · `export/split_<doc_id>.md`) · `extract_only`(B167 ①)면 판정까지(쓰기 0 · 판정 대장 중간 저장 · 산문은 `export/extract_<doc_id>.md`)."""
    try:
        sel = select(doc, doc_type, adapter_paths, sheets)
    except MissingDependency as e:
        # 지문 스캔도 문서를 연다 — 여기서 멈춰도 **그 문서만**이다(문서 단위 독립 · B86 ④).
        print(f"[투입] {Path(doc).name} → [상태] {e}")
        return {"doc": str(doc), "doc_id": doc_id_of(doc), "doc_type": doc_type,
                "basis": "-", "status": FAIL, "reason": f"[상태] {e}",
                "missing_dep": str(e)}
    row = {"doc": str(doc), "doc_id": sel["doc_id"], "doc_type": sel.get("doc_type"),
           "basis": _basis_line(sel), "status": SKIP, "reason": sel.get("reason")}
    # **어디까지 갔는지**를 들고 다닌다(B75 ③ⓐ) — 실패 줄이 그것을 말한다.
    _doc_header(sel)                            # 문서 머리줄 — 단계 머리보다 먼저 (B99 ③④)
    _r, stage, step = _ingest_file_select(doc, sel, row, step, revise, dry_run)
    if _r is not None:
        return _r
    # **시트 역할은 파싱 앞에서 정해진다**(B83 ③) — 파서는 역할을 데이터로 받을 뿐이고,
    # 기록을 읽어 넘기는 쪽이 여기다. 정해지지 않으면 **읽지 않는다**(상태 거부).
    _roles, _stop, _dc = _sheet_gate(doc, sel, spec=sheets, dry_run=dry_run, ask=ask, coord=coord)
    if _stop is not None:
        row.update(**_stop)
        return row
    if dry_run:
        row["status"] = "선택만"
        print("   (dry-run — 파싱·인입 안 함)")
        return row
    try:
        stage["이름"] = "파싱"
        if not split_only and _clash_first(doc, sel, row, _roles, _dc):      # 사전 점검의 호출보다도 앞 — LLM 0(B273)
            return row
        if not _preflight_once(doc, preflight, no_images, sel.get("doc_type"), no_capture):
            row.update(status=FAIL, preflight_fail=True,
                       reason="사전 점검 실패 — 파싱 전에 멈췄다(LLM 추가 0 · 쓰기 0)")
            return row
        res, out = _parse_doc(doc, sel, row, coord_cap, _roles, no_images, _dc, step, no_capture)
        if res is None:
            return row
        if split_only:
            return _split_only(res, sel, row)
        _hit = _clash(res.envelope, sel, row, doc, "판정 LLM 0 · 그래프 쓰기 0")      # 좌표를 다 맞춘 값으로 한 번 더(B273)
        if _hit is None or _step_stops(res, sel, row, ask=step, clash=_hit):
            return row
        _u0 = gateway.usage_total()["calls"]
        from core import matcher as _mt
        _plan_n = _value_count(res.envelope, sel) or 1     # 분모 = 판정 예고의 값 수 (B102 ⑦)
        stage["이름"], stage["총"] = SCR.JUDGE, _plan_n
        _mt.PROGRESS = SCR.judge_progress(_plan_n, stage=stage, every=step_every,
                                      stride=progress_every)
        # **값 줄은 대장 행이 낸다**(B81 ①) — 화면은 대장의 투영이다.
        _ledger.ON_ROW = SCR.row_printer(res.envelope, stage=stage)
        _ledger.ON_GROUP = SCR.group_gate(step=step)        # 표의 공정 그룹 요약 · --step이면 그룹마다 멈춤 (B165 ②)
        try:
            # **누적 줄은 시간 기준 한 자리**(B97 ②) — 추출·판정이 같은 줄을 낸다
            with _screen.ticker("구축(추출·판정)", where=SCR.ticker_where(stage)):
                r, m, _extracted = run_document(
                    res.envelope, routing=sel["basis"], allow_duplicate=allow_duplicate, extract_only=extract_only,
                    notice=SCR.build_screen(step=step, stage=stage,
                                        prose=res.envelope.get("payload_kind") == "prose"))
        finally:
            _mt.PROGRESS = None
            getattr(_ledger.ON_ROW, "flush", lambda: None)()      # 남은 산문 값 행 (B119 ⑤)
            _ledger.ON_ROW = _ledger.ON_EDGE = _ledger.ON_CHUNK = _ledger.ON_GROUP = None
            _screen.close()                          # 값 표를 닫는다 (B98 ⑥)
        if getattr(r, "extract_stop", False):       # 판정까지 (B155 ① · B167 ①)
            return _extract_only(doc, sel, row, stage)
        if getattr(r, "step_stop", False):          # `--step` 관문에서 멈췄다 (B97 ④)
            row.update(status=SKIP, reason=r.reason)
            return row
        if r.status == "held":
            # **단계를 올리지 않는다** — 판정에서 멈춘 것을 「부착까지 갔다」고
            # 적으면 비용 줄이 거짓말을 한다.
            row.update(status=FAIL, reason=f"보류 — {r.reason}")
            print("   " + spend_line(stage))
            print(SCR.fail_block(doc, sel["doc_id"],
                             [{"tag": SCR.HELD_TAG, "kind": "인입 보류", "reason": r.reason}],
                             doc_type=sel.get("doc_type"), queued=1))
            return row
        stage["이름"] = "부착"
        _success(sel, row, r, m, _extracted, out)
        if finalize_after:
            _finalize_screen()
        return row
    except MissingDependency as e:               # 선택 의존 부재 — 결함이 아니라 상태다 (B86 ④)
        row.update(status=FAIL, reason=f"[상태] {e}", missing_dep=str(e))
        print(f"   [상태] {e}")
        print("   ▶ 다음 줄 — 설치한 뒤 같은 명령을 다시 친다 "
              "(새 코드 폴더 = 새 파이썬 환경이면 선택 의존도 다시다)")
        return row
    except Exception as e:                       # 문서 단위 독립 — 나머지를 멈추지 않는다
        # **같은 경계다**(B76 ③) — 한 줄에 **파일:줄**이 있고 traceback은
        # `defects.log`로 간다. 여기는 이미 한 줄이었지만 자리를 말하지 않았다.
        _line = log.defect(e, stage=f"단계 {stage.get('이름', '?')}",
                           extra=f"doc_id {sel['doc_id']}")
        row.update(status=FAIL, reason=f"{type(e).__name__}: {e}"[:300])
        _screen.close()
        print("   " + _line)
        # **비용은 실패해도 보인다**(B75 ③ⓐ) — 사내 실측 열넷째는 첫 판정 호출
        # 전에 서서 진행 줄도 토큰 줄도 없이 끝났다. 무엇을 썼는지 모르면
        # 「다시 돌려도 되나」를 판단할 재료가 없다.
        print("   " + spend_line(stage))
        _kept_lines(doc, sel, stage)
        return row


def _success(sel, row, r, m, extracted, out):
    """성공 줄 — record · chunk · 그래프 노드(이 문서 몫 · 그 층 전체) · 추출 실행/재사용 · 체크포인트 자리.

    **추출을 다시 돌렸나**를 말한다 — 등록 검수의 리허설이 남긴 체크포인트를 운영이 재사용하면 LLM 호출이
    0회다(B51). 그 사실이 화면에 없으면 「리허설과 운영이 같은 함수」가 지켜졌는지 사람이 볼 수 없다.
    그래프 노드는 **이 문서 몫과 그 층 전체**를 함께(B112 ① — 총수만 두면 이 문서가 무엇을 더했는지 모른다) ·
    추출 체크포인트는 **자리**를 함께(B112 ⑦ — 추출했는데 없으면 그 줄이 말한다)."""
    from core.build import extract as _EX
    _dn = (((SCR.LAST_RESULT.get("res") or {}).get("층") or {}).get((m or {}).get("layer")) or {}).get("노드", 0)
    row.update(status=OK, reason=f"record {len(r.record_ids)} · chunk {len(r.chunk_ids)}"
               + (f" · 그래프 노드 이 문서 {_dn:+,}(그 층 {m['layer']} 전체 {m['nodes']:,})" if m else "")
               + ("  [추출 실행]" if extracted else "  [추출 체크포인트 재사용]"))
    _cps = " · ".join(paths.show(c) for c in _EX.checkpoint_files(sel["doc_id"]))
    print(f"   인입 — {row['reason']} → {out}" + (f" · 추출 {_cps}" if _cps else
                                                 " · 추출 체크포인트 없음([결함] — 추출 끝 줄)" if extracted else ""))
    row["result"], SCR.LAST_RESULT["res"] = SCR.LAST_RESULT["res"], None


def _finalize_screen():
    """**마무리 — 재시도 · 연결 보강**(B99 ⑥): 결과를 버리지 않고 한 줄씩 낸다(일괄이면 전 문서 뒤 1회)."""
    gateway.set_doc("(마무리)")                  # 재시도 판정의 사용량은 마무리로 센다 (B99 ③)
    from cli import _screen
    stage = {"이름": "연결 보강"}
    from core.build import human
    h0 = human.waiting()                         # 사람 후보 이름을 기다리던 고아 행 (B140 ③)
    with _screen.ticker("연결 보강", where=SCR.ticker_where(stage)):
        fin = finalize(notice=SCR.reinforce_screen(stage))
    SCR.stage_head("마무리", "재시도 · 연결 보강")
    print(f"   {fin['retry_line']}")
    print(f"   {fin['reinforce_line']}")
    if h0:
        h1 = human.waiting()
        print(f"   사람 후보 — 재연결 이어짐 {h0 - h1:,} · 남음 {h1:,}(그 이름을 기다리던 고아 행)")
    for o in gateway.usage_table(doc_id="(마무리)"):    # 마무리 구간의 LLM — 갈래별 한 줄(끝 표 함수 그대로 · 호출 0이면 줄 없음 · B147 ④)
        print(f"   LLM 마무리 · {o['갈래']} — 호출 {o['calls']:,} · 입력 {o['prompt']:,} · 출력 {o['completion']:,}")
    return fin


def _doc_header(sel):
    """문서 머리줄(B99 ③) — 형태·렌즈는 등록부의 값 그대로 · 게이트웨이 문서 문맥도 여기서 채운다."""
    from cli import _entry
    dt = sel.get("doc_type")
    ent = registry.lookup(dt) or {}
    _entry.doc_header(sel["doc_id"], dt, (registry.schema_of(dt) or {}).get("payload_kind"),
                      registry.lenses_of(dt) if ent.get("lenses") else None)
    SCR.stage_reset()                           # 단계 끝 줄의 시계는 문서마다 (B99 ④)


def _kept_lines(doc, sel, stage):
    """**구축에서 실패했을 때 남은 것**(B98 ②) — 추출 체크포인트가 있으면 다시 쳐도 LLM 0이다.

    파싱 전·파싱에서 실패했으면 말하지 않는다(추출이 없었다). 표 문서는 추출이 없다.
    """
    if stage.get("이름") in (None, "선택", "파싱"):
        return
    from core.build import extract as EX
    did = sel["doc_id"]
    if not EX.EXTRACT_DIR.exists():
        return
    from core.build import extract_calls as EC
    done = EX.checkpoint_files(did)
    part = EC.count(did)
    if done:
        print("   추출 체크포인트는 남았다 — 같은 명령이면 재사용(LLM 0) · 구축만 다시 간다")
    elif part:
        print(f"   추출 호출 보존 {part:,}이 남았다 — 같은 명령이면 끝난 호출은 부르지 않고 그 답을 다시 쓴다")
    elif (registry.schema_of(sel.get("doc_type")) or {}).get("payload_kind") == "prose":
        print("   추출 체크포인트 없음 — 같은 명령은 추출부터 다시 한다")
    else:
        return
    dt = f" --doc-type {sel['doc_type']}" if sel.get("doc_type") else ""
    print(f"   ▶ 다음 줄 — 위 원인을 고친 뒤 같은 명령: python run.py ingest-file {doc}{dt}")


def _preflight_once(doc, pf, no_images, doc_type=None, no_capture=False):
    """**사전 점검 — 실행당 1회**(B98 ①): `pf`는 실행이 공유하는 칸(`ingest-dir`이 하나를 넘긴다).

    채팅은 실호출이면 늘 · 임베딩은 이 실행의 좁히기가 `embed`일 때 · 그림은 문서(폴더면
    그 안 어느 문서)에 그림이 있고 `--no-images`가 아닐 때 · PPT · PDF면 그림 입력과 캡처 길(B128 ② — `--no-capture` ·
    `--no-images`면 빼고) · 공통 config는 늘(구축이 쓴다).
    """
    from cli import preflight as PF
    from core.llm.narrow import narrow_choice
    pf = pf if pf is not None else {}
    if pf.get("ok") is None:
        imgs = pf["images"] if "images" in pf else (not no_images and PF.has_images(doc))
        cap = pf["capture"] if "capture" in pf else PF.capture_docs([(doc, {"no_images": no_images,
                                                                           "no_capture": no_capture})])
        pf["ok"] = PF.gate(chat=True, embed=narrow_choice()[0] == "embed", images=imgs, capture=cap)
        SCR.stage_head("사전 점검", "통과" if pf["ok"] else "멈춤")
    # **등록 스키마 재대조**(B99 ⑩) — doc_type마다 한 번(일괄이면 처음 만난 doc_type마다)
    done = pf.setdefault("schemas", {})
    if pf["ok"] and doc_type and doc_type not in done:
        done[doc_type] = PF.schema_gate(doc_type)
    return pf["ok"] and done.get(doc_type, True)


def spend_line(stage):
    """`이 문서까지 — LLM 호출 k · 토큰 t(…) · 멈춘 단계 …` (B75 ③ⓐ).

    수는 `gateway.usage_total()` 그대로다 — 화면이 제 계산을 하지 않는다.
    """
    where = stage.get("이름", "선택")
    if where == SCR.JUDGE and stage.get("총"):
        where = f"판정 값 {stage.get('값', 0)}/{stage['총']} · 판정 호출 {stage.get('호출') or 0}"
    return f"이 문서까지 — {_screen.usage_pair(SCR.doc_since(), '이 문서')} · 멈춘 단계 {where}"


def _interpret_opt(args, split_only):
    """쪽 해석 `--interpret`(B233 ①) — 시험 운행 · `--split-only`와만(추출 · 그래프 0) · 해석 함수를 파서에 꽂는다(판독 대신 — 손잡이 0)."""
    if "--interpret" not in args:
        return args
    if not split_only:
        raise SystemExit("[해석] --interpret는 시험 운행이라 --split-only와만 — 추출 · 그래프에 쓰지 않는다\n"   # [사용법]
                         "  ▶ python run.py ingest-file <문서> --split-only --step --interpret")
    from cli import reading_screen as _RS
    from core.build import interpret as _IT
    from parser import interpret as _PI
    _PI.ASK = _IT.interpreter(notice=_RS.interpret_notice)
    return [a for a in args if a != "--interpret"]


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        raise SystemExit(__doc__)                                         # [사용법]
    # 전역 화면 플래그 — `python -m cli.ingest`로 직접 부를 때의 자리(B81 ②③).
    # `run.py`가 이미 뗐으면 여기서는 아무것도 없다(같은 함수라 두 번 불러도 같다).
    argv, _ = _screen.take_flags(list(argv))
    args = require_live_or_allow(argv, command="ingest")   # mock 관문 (B48)
    dry = "--dry-run" in args
    if dry:
        args.remove("--dry-run")
    step = "--step" in args
    split_only = "--split-only" in args               # 구조까지만 (B126 ④)
    extract_only = "--extract-only" in args           # 판정까지 (B167 ①)
    if split_only and extract_only:
        raise SystemExit("[투입] --split-only와 --extract-only는 같이 주지 않는다 — 멈춤 자리는 하나다")  # [사용법]
    args = [a for a in args if a not in ("--split-only", "--extract-only")]
    args = _interpret_opt(args, split_only)
    if step:
        args.remove("--step")
    # **판정 안에서 멈추는 자리**(B75 ③ⓒ) — `--step`과 독립이고 같이 줄 수 있다.
    step_every = 0
    if "--step-every" in args:
        i = args.index("--step-every")
        raw = args[i + 1] if i + 1 < len(args) else ""
        if not str(raw).isdigit() or int(raw) < 1:
            raise SystemExit("[투입] --step-every 뒤에 1 이상의 수가 필요하다")   # [사용법]
        step_every = int(raw)
        del args[i:i + 2]
    # **진행 보폭 손잡이**(B81 ④) — 값 N개마다 진행 줄. 플래그가 설정을 이긴다.
    prog_every = None
    if "--progress-every" in args:
        i = args.index("--progress-every")
        raw = args[i + 1] if i + 1 < len(args) else ""
        if not str(raw).isdigit() or int(raw) < 1:
            raise SystemExit("[투입] --progress-every 뒤에 1 이상의 수가 "   # [사용법]
                             "필요하다 (기본 25 · 설정 키 PROGRESS_EVERY)")
        prog_every = int(raw)
        del args[i:i + 2]
    # **후보 좁히기 손잡이**(B75 ①) — 플래그가 설정을 이긴다(한 문서만 바꿔 비교).
    if "--narrow" in args:
        i = args.index("--narrow")
        mode = args[i + 1] if i + 1 < len(args) else ""
        if mode not in ("embed", "overlap", "auto"):
            raise SystemExit("[투입] --narrow는 embed|overlap|auto 중 하나다: "   # [사용법]
                             f"{mode!r}")
        narrow.set_narrow(mode)
        del args[i:i + 2]
    # **시트 역할 손잡이**(B83 ③) — 관문을 건너뛰고 같은 기록을 쓴다(`decided_by: flag`).
    args, sheets_spec = SG.flag(args)
    from cli import doc_coord as DC              # 문서 좌표 손잡이 (B102 ②)
    args, coord_spec = DC.flag(args)
    revise = "--revise" in args                  # 동명 다른 경로 = 개정이라는 사람의 명시 (B102 ⑧ · 폴더면 전부)
    args = [a for a in args if a != "--revise"]
    if "--no-replay" in args:                    # 판정 재생 끄기 — 이 실행 전부가 지금처럼 판정한다 (B106 ②)
        from core.build import replay as _rp
        _rp.reset(off="끔")
        args = [a for a in args if a != "--no-replay"]
    # **그림 없이 넣기는 명시적으로만**(B88 ①) — 게이트웨이가 그림을 못 받을 때의 출구다.
    # 그 사실은 인입 기록과 `show doc`에 남는다(조용한 건너뜀 0).
    no_img = "--no-images" in args
    no_cap = "--no-capture" in args               # 캡처 없이 — 명시적으로만 · 기록에 남는다 (B128 ②)
    args = [a for a in args if a not in ("--no-images", "--no-capture")]
    dt = None
    if "--doc-type" in args:
        i = args.index("--doc-type")
        dt = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    # 이름은 `adapter_paths`다 — `paths`로 두면 자리 소유자 모듈을 가린다(B79 ②).
    adapter_paths = None
    if "--adapters" in args:
        i = args.index("--adapters")
        adapter_paths = [args[i + 1]] if i + 1 < len(args) else None
        del args[i:i + 2]
    # **상한 손잡이는 인입에도 있다**(B69 ③) — 배치라 동의 프롬프트를 두지 않는다.
    args, cap = coord_cap_of(args)
    odd = [a for a in args if a.startswith("--")]
    if odd:                                       # 모르는 옵션 — 조용히 문서 이름으로 읽지 않는다 (B236 — `--structure`는 지웠다)
        raise SystemExit(f"[투입] 모르는 옵션: {' '.join(odd)} — python run.py ingest-file --help")   # [사용법]
    # **인자가 없으면 ⓪원본 폴더 전체다**(B79 ② · 자리 이름은 B80 ②) — 사람이
    # `<상태>/raw/`에 넣고 명령은 그 자리를 안다. 비어 있으면 그 사실을 말한다.
    if not args:
        args, _from_raw = [str(_raw_target())], True
    else:
        _from_raw = False
    target = Path(args[0])
    if target.is_dir():
        if step:
            # **일괄에는 단계가 없다**(B72 ④) — 문서마다 멈추면 배치가 아니다.
            print("[투입] --step 무시 — ingest-dir는 일괄이다 "
                  "(단계별로 보려면 ingest-file 하나씩)")
        if step_every:
            print("[투입] --step-every 무시 — ingest-dir는 일괄이다 "
                  "(판정 안에서 멈추려면 ingest-file 하나씩)")
        if split_only or extract_only:
            raise SystemExit(f"[투입] {'--split-only' if split_only else '--extract-only'}는 ingest-file 하나에만 준다 — "  # [사용법]
                             "문서마다 보고 비교한다")
        if coord_spec is not None:
            raise SystemExit("[투입] --coord는 ingest-file 하나에만 준다 — 문서마다 공정이 다르다 "  # [사용법]
                             "(폴더는 기록 · 파일명 제안으로 정한다)")
        if sheets_spec and sheets_spec != SG.AUTO:
            # 역할은 **문서 하나의 결정**이다 — 폴더 전체에 같은 번호를 적용하면
            # 시트 자리가 다른 문서에서 가격 시트가 prose가 된다. 자동 모드(`auto`)는
            # 문서마다 판정하므로 폴더에 준다(대량 — B91 ②).
            raise SystemExit("[투입] --sheets 역할 문자열은 ingest-file 하나에만 준다 — "  # [사용법]
                             "문서마다 시트 자리가 다르다 (폴더에는 --sheets auto)")
        rows = ingest_dir(target, dt, dry, adapter_paths, coord_cap=cap,
                          recurse=_from_raw, progress_every=prog_every,
                          no_images=no_img, sheets=sheets_spec, revise=revise, no_capture=no_cap)
    else:
        rows = [ingest_file(target, dt, dry, adapter_paths, coord_cap=cap, step=step,
                            step_every=step_every, progress_every=prog_every,
                            sheets=sheets_spec, no_images=no_img, coord=coord_spec,
                            revise=revise, split_only=split_only, no_capture=no_cap, extract_only=extract_only)]
        print(summary(rows))
    return 0 if all(r["status"] in (OK, "선택만", SPLIT_ONLY, EXTRACT_ONLY) for r in rows) else 1


# **일괄 투입은 `cli/ingest_batch.py`로 갔다**(B106 ① — §7 파일 상한 · 재구축이 같은 고리를 쓴다) —
# 이름은 여기서도 그대로 보인다(호출 계약 유지). 모듈 끝에서 읽는다(그쪽이 이 모듈을 부른다).
from cli.ingest_batch import _is_doc, _raw_target, ingest_dir, summary   # noqa: E402,F401


if __name__ == "__main__":
    # **공통 진입 함수 하나**(B99 ③) — 로그 설정 · 화면 전체를 명령 로그로 · 실행 머리/끝 줄
    from cli import _entry
    sys.exit(_entry.main_module("cli.ingest", main))
