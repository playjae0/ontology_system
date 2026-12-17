# -*- coding: utf-8 -*-
"""칸 1.6 — **검수 뷰**: 리허설 · 뷰 데이터 산출 · `register review`·`status` 화면."""

from __future__ import annotations

from core.state.bootstrap import coord_layer
from cli import _screen
from cli.parse import injections
from cli.prompt import (  # noqa: F401
    KIT_NOTE, VOCAB_SECTIONS, _dir, _strip_kit_notes, _dump_prompt, _strip_module_doc,
    _reference_adapter, generate_template, _render_template, _vocab_excerpt, _sent_size)
from core import paths
from core.llm import gateway, points
from core.state import fixtures, log, registry, store
from kit.render_review import render
from parser import form
from parser import pipeline, preflight, profile, reader, tagger
from pathlib import Path
import json
from cli.register import draft as draft_mod
from cli.register import gate
from cli.register import interview as ivlog
from cli.register import ledger
from cli.register import EXCERPT, REVIEW, ROOT, SOLO_WARNING, _load, _save_state, _state, write_file


def _form_of_sample(sample):
    """표본 하나의 형태 판정 — 격자 포맷이 아니면 `None`.

    **판정기는 한 자리다**(`parser/form.py`) — 여기서 다시 세면 등록 화면과 인입
    기록이 다른 답을 낼 수 있고, 그때 어느 쪽이 근거인지 아무도 모른다.
    """
    if Path(sample).suffix.lower() not in reader.GRID_EXT:
        return None
    try:
        j = form.judge(reader.read(str(sample)))
    except Exception as e:                       # 판정 실패가 검수를 막지 않는다
        return {"signals": {}, "votes": {}, "verdict": None, "auto": False,
                "why": f"형태 판정 불가 — {type(e).__name__}: {e}"}
    return {k: j[k] for k in ("signals", "votes", "verdict", "auto", "why")}


def _build_view_anomalies(st, results, harness_ok, harness_out, schema, mod):
    """뷰의 **이상 신호**와 리허설 요약 — `(anomalies, reh)`.

    `build_view`에서 단계로 떼어냈다(B78 2c). 사람이 보는 「무엇이 이상한가」는
    한 자리에서 모인다 — 흩어지면 화면마다 다른 기준이 선다.
    """
    anomalies = []
    # **부분 리허설은 숨기지 않는다** — 이 화면이 승인 근거다. 앞 200행만 보고
    # 승인했는데 그 사실이 화면에 없으면, 승인자는 전량을 봤다고 믿는다.
    reh = {}
    for r in results:
        d = r.report.get("rehearsal") or {}
        if d.get("truncated"):
            reh = d
            anomalies.append({
                "kind": "warning",
                "message": (f"부분 리허설 — 전 {d['full_rows']:,}행 중 앞 "
                            f"{d['max_rows']:,}행만 파싱했다. 뒤 구간의 변형은 "
                            f"관찰되지 않았다"),
                "where": r.doc_id,
                "detail": {"full_rows": d["full_rows"], "rehearsed_rows": d["max_rows"],
                           "note": "전량은 `--rows all`"}})
            break

    if len(st["samples"]) < 2:                     # D-22 확장 문구 — **필수 표시**
        anomalies.append({"kind": "warning", "message": SOLO_WARNING,
                          "where": Path(st["samples"][0]).name,
                          "detail": {"declared_edges": schema.get("edges", []),
                                     "note": "위 선언 edges는 특별 확인 대상이다"}})
    if not harness_ok:
        anomalies.append({"kind": "failure", "message": "기계 관문(실행 하네스) 미통과",
                          "where": "kit/run_adapter.py",
                          "detail": {"fail_lines": [ln.strip() for ln in
                                                    harness_out.splitlines()
                                                    if "[FAIL]" in ln][:10]}})
    for r in results:
        for f in r.failures:
            anomalies.append({"kind": "failure", "message": f["reason"],
                              "where": r.doc_id, "detail": f.get("detail") or {}})
    anomalies += [{"kind": "warning", "message": ln.strip().lstrip("⚠ "), "where": "kit/run_adapter.py"}      # 제목 행 의심 (B215 ①)
                  for ln in harness_out.splitlines() if "제목 행으로 보인다" in ln]
    # **셋을 갈라 낸다**(B49) — 판정된 제외는 질문이 아니고, 대장에 없는 열은 결함이다.
    from cli.register import variant as variant_mod
    excluded, undecided, _o = ledger.unmappable_of(variant_mod.own(st["doc_type"], schema), mod)   # 변형의 안 읽음은 판정된 제외(B258)
    orphan = variant_mod.orphans(st["doc_type"], st, mod)            # 관문 · status와 같은 함수 (B220 ①)
    for u in undecided:
        anomalies.append({"kind": "question",
                          "message": f"'{u['field']}' 열은 role 5종 어디에 배정합니까 — "
                                     f"생성이 판단하지 못했다: "
                                     f"{u.get('reason') or '사유 없음'}",
                          "where": st["doc_type"]})
    for u in orphan:
        anomalies.append({"kind": "failure",
                          "message": f"{' '.join(filter(None, (u.get('col'), repr(u['field']))))} 열이 스키마 대장에 없다 — "
                                     f"생성이 빠뜨렸거나 문서 양식이 바뀌었다",
                          "where": st["doc_type"]})

    # **좌표 쌍**(B105 ②) — 등록 관문 G4I와 같은 판정·같은 해소(닫힌 목록) · 어긋남이 있으면 이상 신호로도
    for r in results:
        t = pair_table(r)
        if t and (t["pairs"] or t["outside"]):
            from parser import coord_pairs as CP
            anomalies.append({"kind": "warning", "message": CP.head_line(t), "where": r.doc_id,
                              "detail": {"pairs": CP.pair_lines(t), "checked": t["checked"],
                                         "note": "상위·하위 열이 뒤바뀌었거나 골격이 틀렸거나 별칭이 없다"}})
    # **형태 판정을 화면에 싣는다**(B58 ⑤ · 문서 1 C37) — 격자 포맷 표본만.
    # 사람에게 올라온 문서는 **이상 신호로도** 뜬다: 「이상 신호는 전량 필수
    return anomalies, reh, excluded


def pair_table(r):
    """리허설 파싱 하나의 **좌표 쌍 표**(B105 ②) — 관문 G4I와 같은 판정(`parser.coord_pairs.verdict`) · 같은 해소
    (좌표 층 닫힌 목록 `SnapView`). 파싱이 실패했으면 None."""
    if not r.ok:
        return None
    from parser import coord_pairs as CP
    view = CP.SnapView(tagger.closed_list(coord_layer()))
    return CP.tally(CP.judge_all(r.envelope.get("records") or r.envelope.get("chunks") or [], view))


def build_view(st, results, harness_ok, harness_out, rehearsal=None):
    """뷰 데이터 산출 — **D-79 스키마가 계약**이고 여기가 산출자다.

    렌더러는 아무것도 계산하지 않으므로 **채움율·이상 신호 판정을 여기서 다 채운다.**
    """
    schema = json.loads((draft_mod._at(st["schema"])).read_text(encoding="utf-8"))
    mod = _load(draft_mod._at(st["adapter"]), f"reg_{st['doc_type']}")
    kind = mod.ADAPTER["payload_kind"]

    pieces = [p for r in results if r.ok
              for p in (r.envelope.get("records") or r.envelope.get("chunks"))]
    keys = sorted({k for p in pieces for k in p})
    fill = {k: round(sum(1 for p in pieces if p.get(k) not in (None, "")) / len(pieces), 3)
            for k in keys} if pieces else {}

    anomalies, reh, excluded = _build_view_anomalies(
        st, results, harness_ok, harness_out, schema, mod)
    # 표시」(§6.6-1)라 요약 표에만 두면 접힌 화면에서 사라진다.
    forms = []
    for smp in st["samples"]:
        j = _form_of_sample(smp)
        if j is None:
            continue
        forms.append({"doc": Path(smp).name, **j})
        if not j["auto"]:
            anomalies.append({
                "kind": "question",
                "message": (f"'{Path(smp).name}'의 형태 판정이 자동으로 서지 않는다 — "
                            f"table로 읽을지 prose로 읽을지 사람이 정한다: {j['why']}"),
                "where": Path(smp).name,
                "detail": {"signals": j["signals"], "votes": j["votes"],
                           "note": "신호값 다섯이 판단 재료다 — 문턱은 parser/form.py"}})
        elif j["verdict"] != kind:
            anomalies.append({
                "kind": "warning",
                "message": (f"'{Path(smp).name}'의 형태 판정({j['verdict']})이 "
                            f"이 어댑터의 payload_kind({kind})와 어긋난다 — "
                            f"지정대로 진행한다([정정] 48 ②)"),
                "where": Path(smp).name,
                "detail": {"signals": j["signals"], "votes": j["votes"]}})

    tree = [{"section": p.get("section", ""), "locator": p["source_locator"],
             "excerpt": (p.get("text") or "")[:70],
             "depth": (p.get("section") or "").count(">")} for p in pieces]
    return {
        "doc_type": st["doc_type"],
        "adapter_version": mod.ADAPTER.get("adapter_version"),
        "payload_kind": kind,
        "regenerations": st.get("instructions") or [],
        "sections": {
            "parse_result": {
                "summary": {"samples": len(st["samples"]), "pieces": len(pieces),
                            "rehearsal": reh,
                            # **분할 크기 분포**(B45) — 값은 여기서 채우고 렌더러는
                            # 그리기만 한다(§6.6-3). **`summary` 안이다**: 구획 1은
                            # `summary·anomalies·normal` 3층으로 닫혀 있어(D-79)
                            # 네 번째 키를 만들면 스키마 계약이 깨진다.
                            # 두 경로(지도·어댑터) 모두 같은 자리에 실리고, 지도
                            # 경로면 고른 레벨과 분포가 `레벨_선택`에 함께 온다.
                            "split": [{"doc_id": r.doc_id, **(r.report.get("split") or {})}
                                      for r in results if r.report.get("split")],
                            # **형태 판정**(B58 ⑤) — `split`과 같은 자리다. 구획 1은
                            # `summary·anomalies·normal` 3층으로 닫혀 있어(D-79)
                            # 네 번째 키를 만들면 스키마 계약이 깨진다.
                            "form": forms,
                            "failures": sum(1 for a in anomalies if a["kind"] == "failure"),
                            "warnings": sum(1 for a in anomalies if a["kind"] == "warning"),
                            "fill_rate": fill},
                "anomalies": anomalies,
                # **제외 목록은 정상 구획이다** — 판정이 끝난 열이라 이상 신호가
                # 아니다. 다만 화면에서 사라지면 안 된다(무엇을 뺐는지가 승인 재료다).
                "normal": {"excluded": excluded,
                           "excerpt": pieces[:EXCERPT], "all": pieces,
                           "columns": keys if kind == "table" else [],
                           "tree": tree if kind == "prose" else []},
            },
            # **②구획은 payload_kind가 가른다**(문서 6 §6.6 · B51) — table은 role
            # 배정표, prose는 추출 리허설이 **그 자리에** 선다. 화면의 목적이 같다:
            # 「무엇이 개체·값이 되는가」를 승인 **전에** 본다.
            # **구획 수는 셋 그대로다**(D-79) — 자리를 더하지 않고 갈아 끼운다.
            **({"extract_rehearsal": rehearsal or {"source": "none"}}
               if kind == "prose" else
               {"role_table": ledger.role_table(schema, mod, st,
                                         ledger._profiles(st["doc_type"]))}),
            "adapter_summary": {
                "expects": mod.ADAPTER.get("expects") or {},
                "adapter_version": mod.ADAPTER.get("adapter_version"),
                "source": (draft_mod._at(st["adapter"])).read_text(encoding="utf-8"),
            },
        },
    }


REHEARSAL_ROWS = 200        # 부분 리허설 기본값 — `--rows all`이면 전량


def _gateway_ready():
    """리허설 파싱 **전에** 게이트웨이 왕복 1회. 실패면 그 자리에서 멈춘다(2B ⑥-1).

    이것이 없으면 사내에서 무슨 일이 나나: 리허설 파싱은 좌표 미스 행마다 실호출을
    한다 — 게이트웨이가 안 닿으면 **타임아웃 60초 × 재시도 × 미스 행 수**를 말없이
    기다린다. 사용자는 «멈췄다»고 읽고, 실제로 몇 시간을 기다렸다(실측).
    **판정은 `core/llm/preflight.run`이 한다** — llm-check와 같은 단계 함수다.
    """
    # **사전 점검으로 바뀌었다**(B98 ①) — 같은 판정 함수(채팅 왕복 · 설정 파일)를 인입과 함께 쓴다.
    from cli import preflight as _pf
    if _pf.gate(chat=True, catalog=False):
        return True
    raise SystemExit("[뷰 확인] 게이트웨이가 준비되지 않았다 — "                          # [상태]
                     "`python run.py llm-check`로 단계별 원인을 본다. "
                     "USE_MOCK=1로 돌리면 LLM 없이 리허설만 볼 수 있다")


def _coord_misses(results, layer):
    """좌표가 **닫힌 목록과 정확히 일치하지 않는** 조각을 센다 — LLM을 부르지 않는다.

    **몇천 회 호출은 사람이 모르고 시작하면 안 된다** — 그래서 먼저 세고 물어본다.
    호출 수는 이 목록의 **길이가 아니라 종수**다(B69 ① — tagger가 표기마다 한 번
    묻는다). 목록을 그대로 돌려주는 것은 행 수와 종수를 **둘 다** 화면이 말해야
    하기 때문이다: 「3,000행이 12종이다」가 사람이 켤지 정하는 재료다.
    """
    # 등록 골격 목록 함수 하나(B100 ②) — 좌표 대조는 그 중 좌표 몫만(`layer`는 좌표 층)
    idx = tagger.surfaces(tagger.coord_share(tagger.registration_list(layer, layer)))
    miss = []
    for r in results:
        env = r.envelope or {}
        for p in (env.get("records") or env.get("chunks") or []):
            from parser.normalizer import coord_refs
            miss += [ref for ref in coord_refs(p.get("process_ref")) if ref not in idx]   # 공정은 목록 (B125 ④)
    return miss


def _ask_llm_coord(misses, assume=None):
    """LLM 좌표 보조를 켤지 **묻는다.** 기본은 끈다.

    미스를 그대로 두는 것은 오류가 아니다 — 인입에서 `orphan_anchor` 큐로 가는
    정상 경로가 있고(문서 4 §4.4), 사람이 자기 리듬으로 처리한다. 반면 켜면
    **표기 종수만큼 실호출**이다(B69 ① — 같은 표기가 여러 행에 있어도 한 번이다).
    켤지 묻는 자리이므로 **수가 맞아야 한다**: 구판은 행 수를 호출 수라고 말했고,
    그 수는 실제보다 훨씬 컸다.
    """
    n, kinds = len(misses), sorted(set(misses))
    if n == 0:
        return False
    sample = ", ".join(kinds[:5])
    print(f"   좌표 미스 {n:,}행 · 표기 {len(kinds):,}종 "
          f"(예: {sample}{' …' if len(kinds) > 5 else ''})")
    if assume is not None:
        print(f"   → LLM 보조 {'켬' if assume else '끔'} (인자로 지정됨)")
        return assume
    if gateway.use_mock():
        return False
    # 대화형이 아니면 **끄고 진행**한다
    on = _screen.answer(f"   LLM 보조를 켜면 최대 {len(kinds):,}회 호출한다(표기 종수). 켤까? [y/N] ", "yes", eof=False, need=_screen.need("register.coord_llm", "좌표 태깅 LLM 보조"))
    print(f"   → LLM 보조 {'켬' if on else '끔 (미스는 인입에서 orphan_anchor로 간다)'}")
    return on


def _progress(done, total, adopted, *, label=""):
    """진행 한 줄 — **주기 갱신**. 매 번 찍으면 그것이 잡음이 된다.

    **단위는 표기다**(B69 ① — 행이 아니다): 리허설에서 도는 것은 좌표 태깅의
    표기 루프이고, 그 루프가 곧 LLM 호출이다. 부르지 않으면(정확 일치만) 진행도
    없다 — 결정적 구간은 빠르고, 조용한 것이 맞다.

    보폭은 10회 안팎으로 갱신되게 잡는다. `\r` 덮어쓰기는 터미널일 때만 —
    파이프로 받으면 매 줄이 남는다.
    """
    stride = max(1, total // 10)
    if not (done == 1 or done == total or done % stride == 0):
        return
    tty = _screen.tty_out()
    print(_screen.event_line({"단계": "좌표 태깅", "때": "진행", "i": done, "n": total, "라벨": label, "덧": [f"채택 {adopted:,}"]}),
          end="\r" if (tty and done < total) else "\n", flush=True)


def _extract_rehearsal(st, results, samples, want, truncated, rs):
    """**prose ②구획 — 층 어휘가 이 문서에 적용된 결과** (문서 6 §6.6 · B51).

    table은 role 배정표(「이 열이 attribute가 된다」)를 보고 승인한다. prose는 청크
    분할만 보고 승인해 왔다 — **층 어휘가 이 문서에 어떻게 적용되는지를 한 번도 안
    본 채** 확정되고, 그 결과를 처음 보는 시점이 운영 인입 뒤 `show extract`였다.

    **리허설은 운영과 같은 함수다** — `cli.extract.run()`을 **임시 상태 루트의 하위 프로세스**가 부른다(B116 ① ·
    `cli/register/rehearsal.py` — 운영의 그래프 · 문서 대장 · 청크 · 큐 · 체크포인트는 읽기만). doc_id는 **운영의 것**
    (파일명 파생)이다 — 그 실행이 쓴 LLM 산출(추출 · 개요 · 구조 지도)은 끝에 ④단 자리로 가고, 그 종류로 인입할 때
    조건이 같으면 쓴다(B116 ② — 추출 LLM 0). 이미 다른 종류로 들어간 문서가 표본이어도 운영은 그대로다.

    **부분 리허설이면 산출을 남기지 않는다** — 앞 N행만 본 추출을 운영이 재사용하면 뒷 구간이 영영 안 뽑힌다.
    """
    from cli.ingest import doc_id_of
    if not want:
        return {"source": "none", "note": "추출 리허설 없음 — 끄고 진행했다"}
    envs, ids = [], []
    for r, s in zip(results, samples):
        if not r.ok:
            continue
        env = dict(r.envelope)
        env["doc_id"] = doc_id_of(s)          # **운영의 doc_id** — 재사용의 조건이다
        ids.append(env["doc_id"])
        envs.append(env)
    # **운영 인입과 같은 층으로 뽑는다**(B102 ⑥) — 인입은 스키마의 `layer`로 추출한다(`entry.run_document`).
    # 구판은 등록의 층으로 뽑았고, 재사용 조건이 층 config 판을 대조하지 않아 다른 어휘의 추출이 재사용됐다.
    _sc = draft_mod._at(st["schema"]) if st.get("schema") else None
    _lay = (json.loads(_sc.read_text(encoding="utf-8")).get("layer") if _sc and _sc.exists() else None) or st["layer"]
    res = rs.extract(envs, _lay) if envs else {"rc": 0, "docs": {}}
    if res.get("rc") and "docs" not in res:
        print(f"   ⚠ 추출 리허설 실패(종료 코드 {res['rc']}) — 운영 상태는 그대로 · 임시 폴더는 지운다 · "
              f"리허설 산출 0")
        return {"source": "none", "note": f"추출 리허설 실패(종료 코드 {res['rc']}) — 운영 상태는 그대로"}
    docs = res.get("docs") or {}
    cps = [docs[i]["checkpoint"] for i in ids if (docs.get(i) or {}).get("checkpoint")]
    if not cps:
        return {"source": "none", "note": "추출 산출이 없다 (표본 파싱 실패 또는 청크 0)"}
    # **본문은 산출자가 채운다** — 체크포인트는 후보만 담고(§4.2) 렌더러는 계산하지
    # 않는다(D-79). 임시 루트의 청크 저장소가 그 문서의 본문·구획을 갖고 있다.
    _ch = {cid: c for i in ids for cid, c in ((docs.get(i) or {}).get("chunks") or {}).items()}
    by_chunk, cats = [], {}
    for cp in cps:
        for c in cp.get("candidates") or []:
            for e in c.get("entities") or []:
                cats[e.get("category")] = cats.get(e.get("category"), 0) + 1
            src = _ch.get(c.get("chunk_id")) or {}
            by_chunk.append({"chunk_id": c.get("chunk_id"),
                             "section": src.get("section") or "",
                             "excerpt": (src.get("text") or "")[:60],
                             "entities": c.get("entities") or [],
                             "relations": c.get("relations") or [],
                             "attach": c.get("attach") or []})
    tot = {"chunks": len(by_chunk),
           "entities": sum(len(c["entities"]) for c in by_chunk),
           "relations": sum(len(c["relations"]) for c in by_chunk),
           "attach": sum(1 for c in by_chunk for a in c["attach"]
                         if a.get("attach_to")),
           "unresolved": sum(1 for c in by_chunk for a in c["attach"]
                             if not a.get("attach_to"))}
    return {"source": res.get("source") or "none",
            "prompt_version": cps[0].get("prompt_version"),
            "config_version": cps[0].get("config_version"),
            "kept": not truncated,
            "note": ("부분 리허설이라 체크포인트를 남기지 않았다 — 운영이 다시 뽑는다"
                     if truncated else None),
            "conditions": _conditions(res),
            "totals": tot, "by_chunk": by_chunk, "category_counts": cats}


def _conditions(res):
    """리허설이 운영과 **같은 조건**이었나(B116 ①) — 임시 루트의 하위 프로세스가 읽은 설정 파일 · 손잡이를 부모와 대조."""
    import os
    from cli.register import rehearsal as RS
    here = gateway.config_file()
    cf = res.get("config_file")
    same_cf = (os.path.realpath(cf) == os.path.realpath(here)) if (cf and here) else (cf is None and here is None)
    kn = res.get("knobs") or {}
    out = {"home": "임시 상태 폴더(끝나면 지운다)", "mode": res.get("source"),
           "config_file": paths.show(cf) if cf else None, "config_same": same_cf,
           "knobs": kn, "knobs_same": kn == RS.knobs_now()}
    print(f"   리허설 조건 — 임시 상태 폴더 · 모드 {out['mode']} · 설정 파일 {out['config_file'] or '없음'}"
          f"({'운영과 같다' if same_cf else '운영과 다르다'}) · 손잡이 파일 값 {len(kn):,}개"
          f"({'운영과 같다' if out['knobs_same'] else '운영과 다르다'})")
    return out


def _cmd_review_instruct(doc_type, st, instruct):
    """② -a **재생성 루프 1회** — 지시가 오면 초안을 다시 받고 관문을 다시 지난다.

    `cmd_review`에서 단계로 떼어냈다(B78 2c). 관문이 막으면 **1을 돌려준다** —
    호출부는 그대로 돌려주고 뷰를 만들지 않는다(막힌 산출로 뷰를 덮지 않는다).
    """
    if instruct and st.get("use_basic"):
        # **고정 어댑터는 재생성하지 않는다**(B65 ④) — 여기서 막지 않으면 `draft_mod.draft`가
        # LLM으로 가고, 사람은 「지시를 줬다」고 믿는데 산출이 통째로 바뀐다.
        draft_mod.refuse_regenerate(doc_type, st, "뷰 확인")
    from cli.register import variant as variant_mod
    if variant_mod.of(doc_type):                     # 변형은 코드 생성이 없다 — 대응표로 고친다 (B254 ②)
        return print(f"   {variant_mod.REDO}") or 1
    st["revision"] += 1
    st.setdefault("instructions", []).append(
        {"n": st["revision"], "instruction": instruct, "at": store._now(),
         "by": "사람(검수 지시)"})
    # **지시는 확정 사항의 새 항목이다**(B60 ② — draft가 패키지를 읽기 전에) · 어느 결정 · 열을 갈았나는 관문 입구가 `told`로 (B242 ①)
    _hit = ivlog.apply_instruction_to_decisions(doc_type, instruct, st["revision"])
    if _hit is not None:
        print(f"   확정 사항 갱신 — {'항목 ' + str(_hit) + '건 교체' if _hit else '새 항목 추가'}"
              f" (사람 지시 rev {st['revision']})")
    ad, sc = draft_mod.draft(doc_type, st["revision"], instruction=instruct,
                   history=st.get("instructions"))
    if ad is None:
        print(f"   ⚠ 재생성 대안본 부재 — 초안을 유지한다 "
              f"(USE_MOCK: fixture '{doc_type}_rev{st['revision']}' 없음)")
    else:
        st["adapter"], st["schema"] = (str(draft_mod._rel(ad)), str(draft_mod._rel(sc)))
        print(f"   재생성 {st['revision']}회째 → {draft_mod._rel(ad)}")
        # **지시는 사람 것이지만 산출은 LLM 것이다**([정정] 40 · M9). 관문을
        # 안 지난 산출이 확정되면 「통과분만 확정」(B50)이 검수 지시 한 번으로
        # 뚫린다 — 규약 10을 어긴 어댑터가 `--instruct` 한 줄로 등록부에 든다.
        # **생성 단계와 같은 함수·같은 해소 절차**(자동 1회 → 문답 → [y/N])다.
        _pkg_path = REVIEW / doc_type / "input_package.json"
        _pkg = (json.loads(_pkg_path.read_text(encoding="utf-8"))
                if _pkg_path.exists() else None)
        st["machine_gate"] = gate.machine_gate(doc_type, st, st["samples"], _pkg)
        _save_state(doc_type, st)
        if st["machine_gate"] != "PASS":
            print(f"   기계 관문 FAIL — **뷰를 만들지 않았다.** 산출은 "
                  f"{paths.show(REVIEW / doc_type)}에 남겼다\n")
            gate.gate_block(doc_type, st)
            return 1


def _cmd_review_rehearsal(doc_type, st, results, samples, mod, extract, rs):
    """② -b **추출 리허설** — prose일 때만, 사람이 켜면 돈다. 돌려주는 것은 리허설 요약.

    `cmd_review`에서 단계로 떼어냈다(B78 2c).
    """
    kind = mod.ADAPTER.get("payload_kind")
    _trunc = any((r.report.get("rehearsal") or {}).get("truncated") for r in results)
    rehearsal = None
    if kind == "prose" and st.get("machine_gate") == "PASS":
        n = sum(r.report.get("pieces", 0) for r in results if r.ok)
        want = extract
        if want is None:
            print(f"   추출 리허설 {n:,}청크 → LLM {n:,}회.")
            want = _screen.answer("   켤까? [Y/n] ", "Yes", eof=None, need=_screen.need("register.rehearsal", "추출 리허설"))
            if want is None:
                # **비대화형이면 끄고 그 사실을 뷰에 남긴다** — 조용히 도는 구간을
                # 두지 않는다: 승인자는 「추출을 보고 승인했다」고 믿으면 안 된다.
                want = False
                print("   (비대화형 — 끄고 진행한다. 뷰에 「추출 리허설 없음」)")
        print(f"   → 추출 리허설 {'켬' if want else '끔'}")
        rehearsal = _extract_rehearsal(st, results, samples, want, _trunc, rs)
        if rehearsal.get("totals"):
            t = rehearsal["totals"]
            print(f"   추출 리허설({rehearsal['source']}) — 청크 {t['chunks']} · "
                  f"개체 {t['entities']} · 관계 {t['relations']} · "
                  f"부착 {t['attach']} · 미해소 {t['unresolved']}")
            if rehearsal.get("note"):
                print(f"     {rehearsal['note']}")
    return rehearsal


def _parse_lines(results):
    """리허설 파싱마다 한 줄 + 좌표 쌍 표 + 계층 줄 — `cmd_review`에서 단계로 떼어냈다(B105 · §7 함수 상한)."""
    for r in results:
        reh = r.report.get("rehearsal") or {}
        part = (f" · **부분 리허설** 전 {reh['full_rows']:,}행 중 앞 {reh['max_rows']:,}행"
                if reh.get("truncated") else "")
        print(f"   파싱 {r.doc_id}: {'OK' if r.ok else 'FAIL'} · "
              f"조각 {r.report.get('pieces', 0)}{part}")
        _pt = pair_table(r)                       # 좌표 쌍 표 — 관문 G4I와 같은 표 (B105 ②)
        if _pt is not None:
            from parser import coord_pairs as _CP
            print(f"   {_CP.head_line(_pt)} · 상위·하위가 둘 다 골격에 맞은 {_pt['checked']:,}행")
            for _ln in _CP.pair_lines(_pt):
                print(f"     {_ln}")


def _ingested_lines(doc_type, samples):
    """**이미 인입된 표본이면 안내 한 줄**(B116 ① — B112의 경고를 바꿨다 · 동작: 운영은 그대로)."""
    from cli.ingest import doc_id_of
    from cli.register import samples as samples_mod
    reg = store.read(store.DOC_REGISTRY, {})
    for s in samples:
        did = doc_id_of(s)
        if did not in reg:
            continue
        spec = samples_mod.held_spec(did)
        print(f"   이미 인입된 문서다(doc_type {reg[did].get('doc_type')}) — 리허설은 임시 폴더에서 돌아 운영은 그대로 · "
              f"새 종류로 넣으려면 python run.py ingest-file {s} --doc-type {doc_type}"
              + (f' --sheets "{spec}"' if spec else ""))


def _review_parse(mod, samples, rows, roles, llm_coord, extract=None):
    """표본 파싱(리허설) — 무LLM 1차 → 좌표 미스를 세고 사람이 켜면 LLM 보조로 다시. `cmd_review`에서 떼어냈다(B116 · 함수 상한)."""
    from cli import doc_coord as DC
    from cli.ingest import doc_id_of            # 리허설도 운영 doc_id다 (B51-2 · B55 ⑤)
    from core.state import registry
    # 기본 어댑터 등록의 리허설은 분할 · 경로만 — 그림 요약 · 덱 · 산문 구조 · 구조 지도 주입을 끈다(LLM 0 · B224 ③ · 판독은 늘 끔) ·
    # 추출 리허설을 끈 검수(생성의 뷰)만 — 추출 리허설은 운영과 같은 분할 위에서 재사용된다(B116 ⓑ)
    basic = registry.basic_of(getattr(mod, "__file__", None)) if extract is False else None
    off = {"summarize": None, "deck": None, "structure": None, "map_structure": None} if basic else {}
    if basic:
        print("   기본 어댑터 — 리허설은 분할 · 경로만(LLM 0)")
    # **문서 좌표도 인입과 같게**(B116 ① — 같은 조건): 기록이 있으면 그것 · 없으면 파일명 제안(비대화형 인입과 같다 · 쓰기 0)
    coords = {s: DC.decide(s, doc_id_of(s), ask=False, write=False)[0] for s in samples}

    def _run(pick):
        out = []
        for i, s in enumerate(samples, 1):
            lbl = f"{i}/{len(samples)} ({Path(s).name})"
            # **주입 조립은 한 자리다**(B48) — 좌표 보조만 사람이 끌 수 있으므로
            # 그 하나를 덮어쓴다. 나머지 둘은 진입점이 정한 그대로 내려간다.
            # **리허설 파싱도 운영의 doc_id를 쓴다**(문서 6 §6.6 B51-2 · B55 ⑤).
            # 구판은 `{DOC_TYPE}{i:02d}`라, 구조 지도·이미지 요약 보존분이 `CP01`
            # 대신 그 이름으로 남아 **운영 인입이 못 찾았다** — 체크포인트 키가
            # 같아야 재사용이 성립한다. `_extract_rehearsal`만 고쳐져 있었다.
            out.append(pipeline.parse(
                # **좌표 층이다**(B85 ② — doc_type의 층이 아니다): `process_ref`가
                # 가리키는 것은 좌표 층의 골격이라, 품질층 doc_type의 리허설이
                # 제 층의 닫힌 목록(빈 목록)을 읽으면 좌표가 전부 목록 밖이 된다.
                mod, doc_id_of(s), s, layer=coord_layer(),
                # 문서 · 덱 구조는 층을 모른다 — 운영 인입과 같은 판단(B148 ① · B151 ① — 리허설 산출의 판이 같아야 운영이 재사용한다)
                **{**injections(), "pick_coord": pick, "reading": None, **off},   # 쪽 판독은 운영 인입에서(사람이 보는 메타 · B156)
                max_rows=rows, sheet_roles=roles.get(str(Path(s).resolve())), doc_coord=coords[s],
                event=_screen.events(label=lbl),        # 진행 사건 — 그림 요약 · 구조 · 덱(인입과 같은 렌더러 · B223 ②)
                progress=lambda a, b, c, _l=lbl: _progress(a, b, c, label=_l)))
        return out

    results = _run(None)
    misses = _coord_misses(results, coord_layer())
    if _ask_llm_coord(misses, llm_coord):
        results = _run(points.coord_picker())     # 사람이 켰을 때만 실호출이 돈다
    return results


def cmd_review(doc_type, instruct=None, rows=REHEARSAL_ROWS, llm_coord=None,
               extract=None):
    """② 검수 — 기계 관문 → 뷰 데이터 → HTML. 지시가 오면 **재생성 루프**를 돈다.

    **상한은 없다**(§7 규약 2 · A8 — 근거 없는 수치 금지). 매회 지시가 이력에 남고
    중단은 사람 판단이다. 화면에는 강제 없는 안내만 둔다.
    """
    st = _state(doc_type)
    if not st:
        raise SystemExit(f"[뷰 확인] '{doc_type}'의 생성이 먼저다 — "               # [상태]
                         f"근거 review/{doc_type}/state.json 없음\n"
                         f"  ▶ 다음 줄:\n"
                         f"     python -m cli.register generate {doc_type} "
                         f"<층> <표본...>")

    if instruct:                                   # 재생성 루프 1회
        _rc = _cmd_review_instruct(doc_type, st, instruct)
        if _rc:
            return _rc
        st = _state(doc_type)

    _u0 = gateway.usage_total()                         # 이 명령의 시작점 (B96 ③)
    samples = st["samples"]
    print(f"  {gateway.mode_line()}")          # B42 ⑤
    if st.get("machine_gate") != "PASS":
        # **막는 이유와 다음 줄을 여기서도 준다**(B59 ①) — 세 명령이 같은 블록이다.
        # 뷰는 그래도 만든다: 이상 신호에 그 FAIL이 실려 있고, 사람이 **무엇이
        # 뽑혔는지**를 보고 지시를 쓸 재료가 그 화면이다. 확정은 관문이 막는다.
        gate.gate_block(doc_type, st)
        print("")
    _screen.stage("등록", "뷰 확인", doc_type=doc_type)
    print(f"■ ② 뷰 확인 — {doc_type} (표본 {len(samples)}부)")
    # **하네스는 여기서 돌지 않는다**(M9 개정 · B50) — 생성이 이미 돌려 통과분만
    # 넘겼다. 검수는 **내용 판단**이다: role 배정·제외 열·분할을 사람이 본다.
    ok = st.get("machine_gate") == "PASS"
    out = st.get("harness_out", "")
    print(f"   기계 관문: 생성 단계에서 {'PASS' if ok else 'FAIL'} "
          f"(하네스는 생성이 돌린다 — 검수는 내용을 본다)")

    mod = _load(draft_mod._at(st["adapter"]), f"reg_{doc_type}")

    _gateway_ready()          # ⑥-1 연결 확인이 먼저다 — 60초×N을 기다리게 하지 않는다

    # ⑥-3 **좌표 미스를 먼저 세고, LLM 보조는 물어보고 켠다.**
    #     1차는 무LLM(정확 일치 대조만) — 빠르고, 그 결과가 미스 계수의 재료다.
    # 이미지 요약(LLM 지점 ④)의 실호출 경로는 **주입**한다 — 파서는 core를
    # import하지 않는다(P1). 등록 리허설도 운영 파싱과 같은 배선을 탄다.
    # **표본의 시트 역할**(B86 ⑤) — 기록이 있으면 묻지 않는다(생성 입구에서 정했다).
    from cli.register import samples as samples_mod
    _roles = samples_mod.sample_roles(doc_type, st, samples)
    # **리허설은 임시 상태 루트에서**(B116 ① — 운영은 읽기만 · 끝에 지운다 · 그 실행의 LLM 산출만 ④단 자리로)
    from cli.register import rehearsal as rehearsal_mod
    with rehearsal_mod.Session(doc_type, samples) as rs:
        _ingested_lines(doc_type, samples)
        results = _review_parse(mod, samples, rows, _roles, llm_coord, extract)
        rs.truncated = any((r.report.get("rehearsal") or {}).get("truncated") for r in results)
        _parse_lines(results)
        # **prose ②구획 — 추출 리허설**(B51). 비용 관문은 좌표 보조와 동형이다.
        rehearsal = _cmd_review_rehearsal(doc_type, st, results, samples, mod, extract, rs)

    view = build_view(st, results, ok, out, rehearsal)
    d = _dir(doc_type)
    write_file(d / "view.json", json.dumps(view, ensure_ascii=False, indent=2, default=store.plain) + "\n")
    write_file(d / "view.html", render(view))   # kit 렌더러 호출
    # **판정되지 않은 열이 있는 채로 확정되면 그 열은 영영 안 보인다**(B49) —
    # orphan은 기계 관문을 막는다. 「사람이 판정할 것」이 아니라 「대장이 어긋났다」다.
    # **생성이 세운 값과 파싱 결과의 AND**(B50 ⑧) — 리허설이 깨지면 여전히 FAIL이다.
    from cli.register import variant as variant_mod
    _orphan = variant_mod.orphans(doc_type, st, mod)                # 관문 · status와 같은 함수 (B220 ①)
    if _orphan:
        print(f"   스키마 대장에 없는 열 {len(_orphan)}건 — "
              f"{[u['field'] for u in _orphan]} (기계 관문 FAIL)")
    st["machine_gate"] = st["view_gate"] = ledger.gate_verdict(ok, all(r.ok for r in results), _orphan)
    _save_state(doc_type, st)

    an = view["sections"]["parse_result"]["anomalies"]
    print(f"   뷰 데이터 → {paths.show(d / 'view.json')}  "
          f"(이상 신호 {len(an)}건 — 전량 표시)")
    print(f"   HTML     → {paths.show(d / 'view.html')}  (kit 렌더러)")
    for a in an:
        print(f"     [{a['kind']}] {a['message'][:70]}")
    if st.get("instructions"):
        print(f"   재생성 {len(st['instructions'])}회 — 상한 없음(중단은 사람 판단)")
    print(f"   {_screen.usage_line(_u0)}")                 # 뷰 확인의 LLM 사용량 (B96 ③)
    return 0 if st["machine_gate"] == "PASS" else 1


def _promote_paths(doc_type):
    """정본 자리의 경로 — **등재는 이 경로로 하고 복사는 그 뒤에 한다**."""
    return (f"adapters/{doc_type}.py", f"schemas/{doc_type}.json")


def _promote(doc_type, st):
    """확정 산출을 **검수 자리에서 정본 자리로 옮긴다** (문서 6 §6.5).

    어댑터는 `adapters/{doc_type}.py`, 매칭 스키마는 `schemas/{doc_type}.json`이고
    등록부 등재가 그 활성화다. `review/{doc_type}/`에 남는 것은 입력 패키지·뷰
    데이터·정적 HTML·**승인 기록**이지 정본 실물이 아니다.

    이행이 없으면 확정본이 검수 산출 디렉터리에 남는데, **그 디렉터리는 버전 추적
    대상이 아니라** 재생성 시 확정된 어댑터가 함께 사라진다.

    **원본은 지우지 않는다** — fixture(외부 LLM 실산출 스냅샷)가 원본인 경우가 있고
    그것은 손대지 않는 자리다(문서 7 §7.5-4). 복사로 이행한다.
    """
    a_rel, s_rel = _promote_paths(doc_type)
    src_a, src_s = draft_mod._at(st["adapter"]), draft_mod._at(st["schema"])
    dst_a, dst_s = paths.registry() / a_rel, paths.registry() / s_rel
    paths.ensure(dst_a)
    paths.ensure(dst_s)
    if src_a.resolve() != dst_a.resolve():
        write_file(dst_a, src_a.read_bytes())
    if src_s.resolve() != dst_s.resolve():
        write_file(dst_s, src_s.read_bytes())
    return (a_rel, s_rel)


def _status_registered(doc_type, st, reg):
    """**등록된 doc_type의 재확인**(B88 ③) — 코드 반입 뒤 한 줄: 「지금 코드로 관문 PASS/FAIL」.

    관문은 **운영 어댑터**(등록부가 가리키는 `adapters/<dt>.py`·`schemas/<dt>.json`)로 돈다 —
    검수 사본은 확정 뒤 손댈 수 있어 운영과 다를 수 있다. 등록부의 파일은 **건드리지
    않는다**: 하네스(킷 — 별도 프로세스)만 부르고 시스템 필드 기입·대장 동기화·상태 저장은
    하지 않는다(그 셋은 등록 흐름의 일이다). 다음 줄에 `confirm`은 없다 — 이미 등록됐다.
    """
    from cli.register import samples as samples_mod
    ad, sc = registry.at(reg["adapter"]), registry.at(reg["schema"])
    samples = st.get("samples") or []
    roles = samples_mod.sample_roles(doc_type, st, samples) if samples else {}
    ok, out = gate.harness(ad, sc, samples, package=_dir(doc_type) / "input_package.json",
                           doc_type=doc_type, roles_map=roles)
    print(f"■ 등록됨 — {doc_type} · 지금 코드로 관문 {'PASS' if ok else 'FAIL'} "
          f"(운영 어댑터 {paths.show(ad)} · 표본 {len(samples)}부)")
    # **변형마다 관문**(B190 ③ · §6.5-1 — 스키마는 전 변형이 함께 쓴다) — 표본은 그 변형 검수 자리의 것 · 한 화면(B219 ②)
    from cli.register import variant as variant_mod
    _gs = [(registry.BASE_VARIANT, ok, len(samples), out)] + list(variant_mod.gate_all(doc_type, sc, skip=(registry.BASE_VARIANT,)))
    for _n, _ok, _k, _o in _gs[1:]:
        ok = ok and _ok
        out += "\n" + _o
    for _ln in variant_mod.status_lines(doc_type, sc, _gs):
        print(_ln)
    print(f"   렌즈 — {registry.lenses_of(doc_type)}"            # prose 추출이 보는 층 (B91 ①)
          + ("" if (reg or {}).get("lenses") else " (기본 — 등록 층 하나)"))
    if ok:
        return 0
    for code, label, detail in gate.fail_lines(out):
        print(f"  [FAIL] {code or ''}  {label}" + (f" — {detail}" if detail else ""))
    print("  ▶ 다음 줄:")
    if st.get("use_basic"):
        # 고정 어댑터는 재생성 대상이 아니다(B65 ④) — 코드와 표본 사이의 결함이다.
        print("     고정 어댑터다 — 이 FAIL은 코드 반입의 결함이다: 위 태그와 함께 허브로")
    else:
        print(f"     python -m cli.register review {doc_type} --instruct \"…\"")
    return 1


def cmd_status(doc_type):
    """관문 상태 한 화면 (B59 ①) — **화면이 흘러간 뒤 다시 볼 자리.**

    찍는 것은 `gate.gate_block`과 같은 블록이다. 통과했으면 다음 두 줄을 말한다 —
    「무엇을 치면 되는지」가 통과 쪽에서도 화면에 있어야 대칭이 선다.
    """
    st = _state(doc_type)
    _reg0 = store.read(store.DOC_TYPES, {}).get(doc_type) or {}
    if not st and _reg0.get("status") == "registered" and _reg0.get("adapter"):
        return _status_registered(doc_type, {}, _reg0)  # 검수 자리 없이 옮겨 온 등록분도 지금 코드로 다시 잰다(표본 0 · 변형마다)
    if not st:
        raise SystemExit(f"[상태] '{doc_type}' 생성이 먼저다 — "                  # [상태]
                         f"근거 review/{doc_type}/state.json 없음\n"
                         f"  ▶ 다음 줄:\n"
                         f"     python -m cli.register generate {doc_type} "
                         f"<층> <표본...>")
    _reg = store.read(store.DOC_TYPES, {}).get(doc_type) or {}
    if _reg.get("status") == "registered" and _reg.get("adapter"):
        return _status_registered(doc_type, st, _reg)
    from cli.register import variant as variant_mod
    _dt, _vn = variant_mod.split(doc_type)          # 확정된 변형이면 그 doc_type의 등록 재확인(변형 전부)으로 (B190)
    _base = store.read(store.DOC_TYPES, {}).get(_dt) or {}
    if _vn and _vn in (_base.get("variants") or {}):
        return _status_registered(_dt, _state(_dt) or {}, _base)
    if gate.regate(doc_type, st) != "PASS" or st.get("view_gate") == "FAIL":    # 지금 판정 · 뷰 판정 — FAIL이면 confirm 안내 0 (B220 ④)
        if st.get("view_gate") == "FAIL":
            print("   뷰 판정 FAIL — 확정은 막힌다(고친 뒤 review로 다시 본다)")
        gate.gate_block(doc_type, st)
        return 1
    print(f"■ 기계 관문 PASS — {doc_type}")
    _vw = _dir(doc_type) / "view.html"
    print("")
    print("  ▶ 다음 줄:")
    if _vw.exists():
        print(f"     (뷰 확인) {paths.show(_vw)}")
    print(f"     python -m cli.register confirm {doc_type} --by <승인자>")
    print(f"     {variant_mod.REDO}" if variant_mod.of(doc_type) else f"     python -m cli.register review {doc_type} --instruct \"…\"   (고칠 것이 있을 때만)")
    return 0