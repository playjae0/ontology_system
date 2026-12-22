# -*- coding: utf-8 -*-
"""칸 1.1·1.2 — **① 생성 입구**(`register generate`): 표는 표 등록 한 흐름(`cli/register/table.py` — B265) · 산문은 기본 어댑터."""

from __future__ import annotations

from cli.prompt import _dir
from core import paths
from cli import _screen
from core.llm import gateway
from core.state import registry, store
from parser import reader
from pathlib import Path
from router import discover
import json
from cli.register import draft as draft_mod
from cli.register import gate
from cli.register import REVIEW, _save_state, _state, write_file


# ================================================================ ⓪ role 실험
ROLE_HINTS = {
    "anchor": ("공정·설비 좌표", ("공정", "라인", "설비", "호기", "process")),
    "entity": ("이름을 갖고 구별되는 것", ("항목", "설비", "모드", "원인", "부품")),
    "attribute": ("값", ("규격", "값", "치수", "온도", "압력", "속도", "주기",
                         "기준", "심각도", "등급", "번호")),
    "content": ("자유 서술", ("조치", "대응", "계획", "설명", "비고", "내용", "방법")),
    "meta": ("관리 정보", ("작성", "승인", "판번", "개정", "일자", "문서번호")),
}

# **자재 열은 개체로 만들지 않는다** (갭 spec-A-103 · role-104).
# 자재/BOM은 **3번째 층 후보**이고(미결 R5) 지금 층에는 대응 카테고리가 없다 —
# Property로 배정하면 "관리·측정되는 항목"이 아닌 것이 그 카테고리에 섞이고,
# entity로 배정하면 층이 서기 전에 노드가 생겨 나중에 이관 대상이 된다.
# **관찰 항목이다**: 자재 열이 실제로 얼마나 자주 나오는지가 R5 판정의 재료다.
MATERIAL_KEYS = ("자재", "소재", "부품", "원료", "BOM", "품번", "자재번호")


def cmd_roles(args):
    """**⓪ role 배정 실험** — 등록 세션 **진입 전에** 돈다 (갭 spec-A-201 · role-136).

        python -m cli.register roles <문서.xlsx> [헤더행]

    **실행만 하고 등록부는 건드리지 않는다.** 문서의 열 이름 전량에 role 5종 +
    UNMAPPABLE 배정을 시도해 보고, **어디서 막히는지**를 먼저 본다. 이것 없이
    `register generate`로 가면 생성 세션이 무엇을 물어볼지 모른 채 시작한다.

    **추측을 답으로 내놓지 않는다** — 여기서 나오는 것은 **제안**이고, 확정은
    검수 뷰의 6지선다에서 사람이 한다(문서 6 §6.5). 그래서 확신이 없는 열은
    `UNMAPPABLE`로 남기고 **질문 형태로** 표시한다.
    """
    if not args:
        raise SystemExit("문서를 달라: python -m cli.register roles <문서.xlsx> [헤더행]")  # [사용법]
    path = args[0]
    hrow = int(args[1]) if len(args) > 1 else 3
    raw = reader.read(path)
    from parser.preflight import header_labels
    try:
        labels = header_labels(raw, hrow)
    except Exception as e:
        print(f"[roles] 헤더를 못 읽었다 ({type(e).__name__}: {e}) — 헤더 행을 지정해라")
        return 1
    if not labels:
        print(f"[roles] {hrow}행에 헤더가 없다 — 비정형이거나 행 번호가 다르다")
        return 1

    blocks = json.loads(paths.blocks().read_text(encoding="utf-8"))
    block_fields = {f for b, spec in blocks.items() if not b.startswith("_")
                    for f in spec}

    print(f"■ role 배정 실험 — {path} (헤더 {hrow}행 · {len(labels)}열)")
    print("  **실행만 한다 — 등록부를 건드리지 않는다.** 확정은 **뷰 확인**의 6지선다다.\n")
    rows, unmapped, materials = [], [], []
    for lab in labels:
        s = str(lab)
        best, why = None, None
        for role, (desc, keys) in ROLE_HINTS.items():
            if any(k in s for k in keys):
                best, why = role, desc
                break
        if any(k in s for k in MATERIAL_KEYS):
            best, why = ("content", "**자재 열** — 개체로 만들지 않는다 "
                                    "(3번째 층 후보 · 미결 R5). meta도 가능")
            materials.append(s)
        if s in block_fields or any(k in s for k in ("공정구분", "공정명", "공정번호")):
            best, why = "(공용 블록)", "process_coord·common_core가 준다 — 스키마에 다시 안 쓴다"
        if best is None:
            unmapped.append(s)
            best, why = "UNMAPPABLE", "**사람에게 질문** — 5종 어디에도 안 맞는다"
        rows.append((s, best, why))
    w = max(len(r[0]) for r in rows) + 2
    for s, role, why in rows:
        print(f"  {s:<{w}} {role:<12} {why}")

    print(f"\n  배정 제안 {len(rows) - len(unmapped)}/{len(rows)} · "
          f"**UNMAPPABLE {len(unmapped)}**")
    if materials:
        print("\n".join(_screen.items(f"  **자재 열 관찰 {len(materials)}건**: ", materials)))
        print("  → 개체로 만들지 않는다. 빈도가 쌓이면 3번째 층(R5) 판정의 재료다.")
    if unmapped:
        print("\n".join(_screen.items("  질문할 열: ", unmapped)))
        print("  → 이 열들이 생성 세션의 첫 안건이다. 답을 준비하고 register generate로.")
    else:
        print("  → 막히는 열이 없다. register generate로 진행해도 된다.")
    return 0


def _cmd_generate_revise(doc_type, layer):
    """⓪ 산문의 **새 판**(`--revise`) 전제 — 등록분인가 · 고정 어댑터가 아닌가(표의 새 판은 표 등록 한 흐름이 받는다 — B265).

    `cmd_generate`에서 단계로 떼어냈다(B78 2c) — 한 함수가 404행이면 어느 단계에서
    막혔는지를 사람이 줄 번호로 찾게 된다.
    """
    # **새 판** — 이름은 그대로다. 확정이 정본을 교체하고 revision을 올린다.
    _st_prev = _state(doc_type) or {}
    if _st_prev.get("use_basic"):
        draft_mod.refuse_regenerate(doc_type, _st_prev, "생성")    # B65 ④
    if not registry.lookup(doc_type):
        raise SystemExit(f"[생성] --revise는 **등록분**에만 쓴다 — "            # [상태]
                         f"'{doc_type}'은 등록돼 있지 않다\n"
                         f"  근거 — {store.path(store.DOC_TYPES)}(키 없음)"
                         + (f" · review/{doc_type}/는 있다"
                            f"(approval.json {'있음' if (REVIEW / doc_type / 'approval.json').exists() else '없음'})"
                            " → 옛 환경의 등록부 항목을 옮기거나 아래로 신규 등록"
                            if (REVIEW / doc_type).exists() else "") + "\n"
                         f"  ▶ 다음 줄:\n"
                         f"     python -m cli.register generate {doc_type} "
                         f"{layer or '<층>'} <표본...>")
    _cur = registry.lookup(doc_type)
    _docs = registry.ingested_docs(doc_type)
    print(f"  ▶ 새 판 — '{doc_type}'의 정본을 교체한다 "
          f"(현행 revision {_cur.get('revision', 0)})")
    if _docs:
        print(f"    ※ 이 doc_type으로 인입된 문서 {len(_docs)}건 — "
              f"확정해도 **자동 재인입은 없다**(문서 4 §4.8-7)")
    return None


def _cmd_generate_guard(doc_type, layer, samples, revise):
    """① 전제 검사 — 이름 중복 · 표본 실재 · 층 실재. 막을 것만 막는다."""
    if registry.lookup(doc_type) and not revise:
        # **막다른 길만 말하지 않는다**(H27) — 구판은 여기서 끝이라, 어댑터를 고쳐
        # 다시 등록할 길이 아예 없었다. 두 경로가 있고 화면이 그것을 알려 준다.
        _docs = registry.ingested_docs(doc_type)
        raise SystemExit(                                                 # [상태]
            f"[생성] '{doc_type}'은 이미 등록돼 있다 "
            f"(근거 {store.path(store.DOC_TYPES)}). 두 길 중 하나를 고른다:\n"
            f"   ① 같은 이름의 **새 판**\n"
            f"        python -m cli.register generate {doc_type} {layer or '<층>'} "
            f"<표본...> --revise\n"
            f"   ② **다른 종류** — 기존은 그대로 두고 새 doc_type(스키마도 새로)\n"
            f"        python -m cli.register generate {doc_type} {layer or '<층>'} "
            f"<표본...> --as <새이름>\n"
            + (f"   ※ 이 doc_type으로 인입된 문서 {len(_docs)}건이 있다 — "
               f"새 판을 확정해도 **자동 재인입은 없다**(문서 4 §4.8-7)\n"
               if _docs else ""))

    # **표본 자리의 비파일을 조용히 무시하지 않는다.** 힌트를 따옴표 없이 적으면
    # 그 단어들이 표본 목록으로 들어오고, 지금까지는 reader가 「지원하지 않는 포맷」으로
    # 죽거나 조용히 빠졌다 — 어느 쪽이든 사람은 «힌트를 줬다»고 믿는다.
    bad = [s for s in samples if not Path(s).is_file()]
    dash = [s for s in bad if str(s)[:1] in "—–−"]
    if dash:                                                              # 긴 대시로 바뀐 옵션 (B217 ④)
        raise SystemExit(f"[생성] 대시가 바뀌었다 — `--{str(dash[0]).lstrip('—–−-')}`으로 친다: {dash}")   # [사용법]
    if bad:
        # **이것은 상태가 아니라 사용법이다**(B77 ③) — 시스템의 상태는 멀쩡하고
        # 사람이 인자를 잘못 쳤다. 근거 자리가 없는 것이 아니라 **없는 것이 맞다**:
        # 볼 파일이 없고 볼 것은 방금 친 명령이다(B61의 두 갈래 — D-156 ②).
        raise SystemExit(                                                 # [사용법]
            f"[생성] 표본 자리에 파일이 아닌 값이 있다: {bad}\n"
            f"        힌트라면 --hint \"…\" 로 준다 (따옴표로 묶는다):\n"
            f"        python -m cli.register generate {doc_type} {layer} "
            f"<표본.xlsx> --hint \"{' '.join(str(b) for b in bad)[:60]}\"")
    layers = discover()
    if layer not in layers:                       # ⑵-③ 층 선행 완결
        raise SystemExit(f"[생성] 존재하지 않는 층 '{layer}' — 층 등록(R1)은 국면 2다. "  # [상태]
                         f"현재 층: {layers} (근거 layers/<층>/config.json · "
                         f"data/registry.json)\n"
                         f"  ▶ 다음 줄:\n"
                         f"     python -m cli.register generate {doc_type} "
                         f"{layers[0] if layers else '<층>'} "
                         f"{' '.join(str(x) for x in samples) or '<표본...>'}")


def _cmd_generate_form(doc_type, layer, samples, hint, revise):
    """② 형태 판정 — 산문이면 기본 어댑터(LLM 0)로 가서 그 결과 · 표면 `None`(표 등록 한 흐름으로 — B265).

    판정이 안 서면 사람에게 묻는다(C37). 형태 판정 화면은 신호 · 투표를 그대로 보인다(B65 ⑤).
    """
    _flines, _judged = draft_mod.form_block(samples)
    for _ln in _flines:
        print(_ln)
    _by, said = "auto", False
    if _judged and all(j.get("verdict") is None for j in _judged):
        _ans = draft_mod.ask_form(doc_type, layer, samples, _judged)
        _by, said = "human", _ans == "prose"
        for _j in _judged:
            _j["verdict"] = _ans
    draft_mod.save_form(doc_type, _judged, _by)
    if said or draft_mod._all_prose(samples):
        _prop = draft_mod.basic_adapter_proposal(samples, said_prose=said)
        if not _prop:
            draft_mod._refuse_basic(doc_type, layer, samples)
        return _use_basic(doc_type, layer, samples, hint, _prop, revise)
    return None


def _is_table(doc_type):
    sc = registry.schema_of(doc_type) or {}
    return sc.get("payload_kind") != "prose"


def table_only(dt):
    """표 doc_type(등록분 · 확정 전에 멈춘 것)에 산문의 검수 명령을 쳤다 — 한 줄 안내 · 아니면 False(B267)."""
    e, form = registry.lookup(dt), (_state(dt) or {}).get("form") or {}
    if not (_is_table(dt) if e else form.get("verdict") == "table" and "samples" not in _state(dt)):
        return False
    print(f"[사용법] 표는 generate 한 화면에서 확정한다 — 다시 보려면 python -m cli.register generate {dt} {(e or {}).get('layer') or '<층>'} <표본>")
    return True


def cmd_generate(doc_type, layer, samples, hint="", revise=False, as_name=None, sheets=None):
    """① 생성 입구 — **표는 한 흐름**(새 doc_type · 같은 종류 다른 양식 · 같은 양식 새 판 — `cli/register/table.py`) · 산문은 기본 어댑터.

    `--as <이름>`은 새 doc_type이다(스키마도 새로) · `--revise`는 같은 이름의 새 판(표는 필드 초안도 다시 — 옛 `--schema-only`).
    """
    from cli.register import table
    if as_name:
        print(f"  ▶ 새 doc_type — '{doc_type}'은 그대로 두고 '{as_name}'으로 간다(스키마도 새로)")
        doc_type = as_name
    from cli.register import samples as samples_mod
    said = hint                               # 사람이 준 글 그대로 — 표 등록의 첫 「사람 말」(B267)
    if registry.lookup(doc_type) and _is_table(doc_type):
        _cmd_generate_guard(doc_type, layer, samples, True)
        return table.run(doc_type, layer, samples, revise=revise, hint=said,
                         roles=samples_mod.sample_roles(doc_type, None, samples, spec=sheets, layer=layer, kind=None))   # 새 등록과 같은 관문
    if revise:
        _cmd_generate_revise(doc_type, layer)
    _cmd_generate_guard(doc_type, layer, samples, revise)
    from cli import _entry                 # 문서 머리줄 — 등록은 doc_type과 표본 수 (B99 ③)
    _entry.doc_header(f"{doc_type}(표본 {len(samples)}부)", f"{doc_type} · 층 {layer}")
    roles = samples_mod.sample_roles(doc_type, None, samples, spec=sheets, layer=layer, kind=None)
    for x in samples:                         # 읽음 시트 0 — 형태를 잴 시트가 없다 · 까닭과 다음 줄(B267)
        if roles.get(str(Path(x).resolve())) and "read" not in roles[str(Path(x).resolve())].values():
            table.sample_raw(x, roles[str(Path(x).resolve())], doc_type, layer)
    _fact = samples_mod.sheet_fact(roles, None)
    hint = "\n".join(x for x in (hint, _fact) if x)
    _r = _cmd_generate_form(doc_type, layer, samples, hint, revise)
    if _r is not None:
        return _r
    from cli import preflight as _pf          # 사전 점검(B98 ①) — 판단 LLM을 부르기 전에 채팅 왕복 1회
    if not _pf.gate(chat=True, catalog=False):
        raise SystemExit(f"[생성] 사전 점검에서 멈췄다 — 판단 LLM을 부르기 전이다(LLM 추가 0)\n"  # [상태]
                         f"  근거 — 설정 파일 {gateway.config_sources()['read'] or '없음(환경변수만)'}\n"
                         f"  ▶ 다음 줄 — 단계별 원인을 본다:\n"
                         f"     python run.py llm-check")
    return table.run(doc_type, layer, samples, revise=revise, hint=said, roles=roles)


def _use_basic(doc_type, layer, samples, hint, proposal, revise=False):
    """② 기본 어댑터 수용 — **LLM 호출 0회**로 검수 자리에 정본 후보를 놓는다 (§6.4-5).

    어댑터는 코어의 `parser/adapters/basic_ppt.py`를 **위임하는 래퍼**다 — 복사하지
    않는다. 봉투 doc_type은 `ADAPTER["doc_type"]`에서 오므로(parser/pipeline) 이름만
    이 doc_type으로 바꾸고 임계·분할은 코어 어댑터 한 곳에 남긴다(D-111: 조정은 그 어댑터
    1곳의 개정이고 doc_type별로 갈리지 않는다 — §6.4-5). 매칭 스키마는 prose 계약대로
    `fields {}`다. **검수·승인 1회는 생략하지 않는다**(M4) — 다음은 `review`다.
    """
    u0 = gateway.usage_total()["calls"]          # 이 명령이 부른 횟수를 재려면 시작점이 필요하다
    d = _dir(doc_type)
    pkg = {"_읽는 법": "기본 어댑터 경로 — 생성 세션 없음. human.hint에 그 사실이 있다",
           "human": {"doc_type": doc_type, "layer": layer,
                     "samples": [str(s) for s in samples],
                     "hint": {"text": hint, "use_basic": True, "proposal": proposal}},
           "system": {"reader_head": [], "skeleton_closed_list": {},
                      "layer_vocabulary": {"layer": layer}, "blocks": {},
                      "adapter_skeleton": ""}}
    write_file(d / "input_package.json", json.dumps(pkg, ensure_ascii=False, indent=2, default=store.plain) + "\n")
    ad, sc = d / "adapter.py", d / "schema.json"
    # **위임 대상은 제안이 정한다** — PPT면 `basic_ppt`, PDF면 `basic_pdf`(B53).
    # 여기에 이름을 박으면 PDF 등록분이 PPT 어댑터를 물어 조각 0건이 된다.
    mod = Path(proposal["adapter"]).stem
    kind = {"basic_pdf": "PDF", "basic_ppt": "PPT", "basic_docx": "Word",
            "basic_prose_xlsx": "스프레드시트 산문"}.get(mod, mod)
    write_file(ad, "# -*- coding: utf-8 -*-\n"
        f"\"\"\"{doc_type} — 코어 기본 어댑터({kind})를 **그대로** 쓴다 (문서 6 §6.4-5 · D-111).\n\n"
        f"임계·분할 규칙은 `{proposal['adapter']}` 한 곳에 산다 — 여기는 doc_type 이름만\n"
        "이 등록의 것으로 바꾼 위임 래퍼다. 상수를 여기 복제하지 않는다.\n\"\"\"\n"
        f"from parser.adapters import {mod}\n\n"
        f"ADAPTER = {{**{mod}.ADAPTER, \"doc_type\": {doc_type!r}}}\n"
        f"extract = {mod}.extract\n"
        # **제 계산을 내놓는 어댑터면 그것도 위임한다**(B68 ①) — 래퍼가
        # `level_report`를 안 달면 파이프라인이 번호 패턴만 보는 대체 계산으로
        # 떨어지고, **화면의 레벨·기준이 실제로 자른 것과 갈린다**(pipeline의
        # 「어댑터가 제 계산을 내놓으면 그것이 정본이다」 — B58 ③).
        + (f"level_report = {mod}.level_report\n"
           if hasattr(draft_mod._ad_mod(mod), "level_report") else ""))
    draft_mod._write_schema(sc, json.dumps(
        {"doc_type": doc_type, "schema_version": 1, "layer": layer,
         "payload_kind": "prose", "use_blocks": ["common_core", "process_coord"],
         "_note": "비정형 — role 매핑 표가 없다. 층 선언이 계약의 전부다(B1)",
         "fields": {}, "edges": []}, ensure_ascii=False, default=store.plain))
    print(f"  {gateway.mode_line()}")
    _screen.stage("등록", "생성", doc_type=doc_type, layer=layer, 기본어댑터=True)
    print(f"■ ① 생성 — {doc_type} (층 {layer} · 표본 {len(samples)}부) — **기본 어댑터 경로**")
    print(f"   ▶ {proposal['reason']}")
    print(f"     {proposal['note']}")
    print(f"   어댑터(위임 래퍼) · 스키마: {paths.show(ad)} · {paths.show(sc)}")
    print(f"   어댑터 단계 — 호출 {gateway.usage_total()['calls'] - u0:,}(기본 어댑터 — 생성 세션 없음)")
    print("   이 doc_type은 PDF · PPT · Word · 엑셀 산문을 모두 받는다(형식으로 기본 어댑터)")     # (B224 ①)
    print(f"   다음: python -m cli.register review {doc_type}  (뷰 확인·승인 1회는 그대로다 — M4)")
    st = {"doc_type": doc_type, "layer": layer,
          "samples": [str(s) for s in samples],
          "hint": pkg["human"]["hint"],
          "adapter": str(draft_mod._rel(ad)),
          "schema": str(draft_mod._rel(sc)),
          "revision": 0, "instructions": [],
          "revise_of": doc_type if revise else None,   # **새 판인가**(H27)
          "basic_adapter_proposal": proposal, "use_basic": True}
    # **형태 판정 기록을 잃지 않는다**(B65 ⑤) — 이 자리가 상태를 새로 쓰므로,
    # 앞에서 남긴 `form`(판정 · 누가 정했나)을 이어 싣는다. 뷰·리허설이 읽는 값이다.
    _prev_form = (_state(doc_type) or {}).get("form")
    if _prev_form:
        st["form"] = _prev_form
    _save_state(doc_type, st)
    rc = gate._finish_generate(doc_type, st, samples, pkg)
    u = gateway.usage_total()                    # 명령 끝(리허설 · 뷰까지) 기준 (B223 ②)
    print(f"   LLM 사용량 — 이 명령에서 호출 {u['calls'] - u0:,}회(리허설 · 뷰까지) · 프로세스 누계 {u['calls']:,}회")
    return rc
