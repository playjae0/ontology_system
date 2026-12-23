# -*- coding: utf-8 -*-
"""칸 3.1 — **선택**(인입의 첫 단 · 파싱 0): doc_type과 **변형**을 고른다 (B46 · B190 ② — `cli/ingest.py`에서 떼었다).

표는 **시트를 먼저** 정한다(B270) — `--sheets` → 그 문서의 시트 역할 기록 → 양식에 묶인 이름의 시트 → 맞는 보이는 시트 하나 · 둘 이상이면
멈춘다. 양식은 맞추기 함수 하나(`cli.scan` → `parser.preflight.match`)의 답으로 고른다: `--doc-type`이면 그 doc_type의 양식 가운데 헤더가
많이 겹치는 것 → 새 열이 적은 것 → 자리까지 같은 것 · 지정이 없으면 이름이 전부 같은 양식 하나일 때만 자동 · 고른 양식 · 시트 · 헤더 행 ·
읽지 않는 새 열은 선택 근거(`basis`)에 실려 화면과 문서 대장(`routing`)에 남는다.
"""
from __future__ import annotations

from pathlib import Path

from cli import scan as scan_mod, sheet_gate as SG
from core import paths
from core.state import registry
from parser import form as form_mod, preflight, reader as reader_mod
from parser.reader import GRID_EXT, LEGACY_BINARY, SUPPORTED, legacy_note


def form_of(doc):
    """형태 판정(table/prose) — **격자 포맷만**. `.pptx`·`.pdf`는 포맷이 prose를 함의한다.

    선택 근거(`basis`)에 실어 인입 기록으로 보낸다 — **기록이 이 기능의 절반이다**
    (문서 1 C37): 문턱 조정과 애매 구간 측정의 유일한 재료이고, 그 크기가 재어진
    뒤에야 LLM 보조를 검토한다.

    판정이 **선택을 바꾸지는 않는다** — doc_type이 정해지면 어댑터가 갈래를 이미
    말한다. 여기서 하는 일은 ①기록 ②그 둘이 어긋날 때 화면 경고다. 판정으로
    어댑터를 갈아 끼우면 사람이 지정한 doc_type이 조용히 무시된다.
    """
    p = Path(doc)
    if p.suffix.lower() not in GRID_EXT:
        return None
    try:
        return form_mod.judge(reader_mod.read(str(p)))
    except Exception as e:                       # 판정 실패가 인입을 막지 않는다
        return {"verdict": None, "auto": False, "signals": {},
                "why": f"형태 판정 불가 — {type(e).__name__}: {e}"}


def select(doc, doc_type=None, adapter_paths=None, sheets=None):
    """doc_type 선택 — 파싱하지 않는다. 결과 `status`는 chosen · ambiguous · none · unsupported.

    `basis`가 **선택 근거**다(B46 ①): 사람 지정이면 `by=human`, 스캔이면 `by=scan`과
    일치 내역(`header_labels` 완전 일치 — 누락 0·잉여 0)이 함께 실린다 · `sheets`는 `--sheets`의 글(그 읽음 시트만 본다 — B270).
    """
    from cli.ingest import doc_id_of             # doc_id 규칙은 인입 칸 한 자리
    p = Path(doc)
    out = {"doc": str(p), "doc_id": doc_id_of(p), "doc_type": None, "adapter": None,
           "basis": None, "candidates": [], "reason": None}
    if p.suffix.lower() in LEGACY_BINARY:        # `.doc` 등 — 무엇으로 저장하면 되나를 말한다 (B88 ②)
        return {**out, "status": "unsupported", "reason": legacy_note(p)}
    if p.suffix.lower() not in SUPPORTED:
        return {**out, "status": "unsupported",
                "reason": f"지원하지 않는 포맷 {p.suffix!r} — reader가 여는 것은 {SUPPORTED}"}
    if doc_type:
        if registry.schema_of(doc_type) is None:
            return {**out, "status": "none",
                    "reason": f"미등록 doc_type '{doc_type}' — 구축 모드(register) 대상이다"}
        # 어댑터 실물은 **지문 스캔과 같은 소재지**에서 찾는다(등록부 + 기본 소재지) —
        # 등록부만 보면 내장 doc_type(스키마만 싣고 어댑터는 mock 트랙)이 지정으로도 안 간다.
        # **등록부에 있으면 등록부의 변형만**(`cli.scan.adapters` — 같은 doc_type이 소재지에도 있으면 등록된 실물이 정본) · 없으면 소재지
        mine = [p_ for dt_, _n, p_ in registry.adapter_variants() if dt_ == doc_type] if adapter_paths is None else []
        mine = mine or [f for f, m in scan_mod.adapters(adapter_paths) if m.ADAPTER.get("doc_type") == doc_type]
        if not mine:
            return {**out, "status": "none", "doc_type": doc_type,
                    "reason": f"'{doc_type}'의 어댑터 실물이 소재지에 없다 — "
                              f"`parse run <어댑터> …`로 직접 넣거나 register로 어댑터를 등록한다"}
        basis = {"by": "human", "doc_type": doc_type, "form": form_of(p)}
        if p.suffix.lower() in GRID_EXT and registry.schema_of(doc_type).get("payload_kind") != "prose" and all(Path(x).exists() for x in mine):
            got = _table(p, out, sheets, mine, basis=basis, doc_type=doc_type)
            if got:
                return got
        if len(mine) == 1:                       # 산문 · 지문이 없는 어댑터 — 그것 하나
            # 기본 어댑터 doc_type은 넣는 파일의 형식으로 기본 어댑터를 고른다(B224 ① — 바꾸는 자리는 파싱 `_read_doc` · 여기는 근거 줄)
            kind = {"basic_pdf": "PDF", "basic_ppt": "PPT", "basic_docx": "Word", "basic_prose_xlsx": "엑셀 산문"}
            own = registry.basic_of(mine[0])
            fit = {".pdf": "basic_pdf", ".pptx": "basic_ppt", ".docx": "basic_docx"}.get(
                p.suffix.lower(), "basic_prose_xlsx" if p.suffix.lower() in GRID_EXT else None)
            return {**out, "status": "chosen", "doc_type": doc_type, "adapter": Path(mine[0]),
                    "basis": {**basis, **_variant_of(mine[0])},
                    **({"basic": f"형식 {kind[fit]} — 기본 어댑터 {fit} (등록 표본은 {kind[own]} · 같은 doc_type)"}
                       if own and fit and fit != own else {})}
        return {**out, "status": "none", "doc_type": doc_type,
                "reason": f"'{doc_type}'의 변형이 지문 대조 대상이 아니다 — {[scan_mod._load(x).ADAPTER.get('payload_kind') for x in mine][:2]}"}
    res = {}
    got = _table(p, out, sheets, adapter_paths, into=res)
    if got:
        return got
    # **미선택은 네 갈래다**(B66 ② · B61 계약) — 구판은 한 문면(「대조할 정형
    # 어댑터가 없다」)이 서로 다른 넷을 덮었고, CSV가 대조조차 안 된 것(①)이 그
    # 문면으로 나와 사람은 **어댑터가 없다고 읽었다**. 재료는 이미 `scan()`이 낸다 —
    # 읽지 않던 키를 읽을 뿐이고 **새 계산 0**이다.
    if res.get("not_fingerprintable"):
        return {**out, "status": "none",
                "reason": f"비정형({res['not_fingerprintable']}) — 헤더 지문이 없다. "
                          f"다음: --doc-type <dt> 지정 투입"}
    if not res["details"]:
        return {**out, "status": "none",
                "reason": "대조할 어댑터 0건 — 소재지가 비었다. "
                          "다음: python -m cli.register generate <dt> <층> <문서>"}
    eligible = [x for x in res["details"] if x.get("eligible")]
    if not eligible:
        why = " · ".join(f"{x['doc_type']}: {x.get('note') or '자격 없음'}"
                         for x in res["details"])
        return {**out, "status": "none",
                "reason": f"자격 있는 어댑터 0건 — {why}. "
                          f"다음: --doc-type <dt> 또는 "
                          f"python -m cli.register generate <dt> <층> <표본...> --revise"}
    # 차이 내역은 **개수만** — 열 이름 전부를 문서마다 늘어놓으면 목록이 읽히지 않는다.
    diffs = [f"{x['label']}(누락 {len(x['missing'])}·잉여 {len(x['extra'])})"
             for x in eligible]
    return {**out, "status": "none", "next": _variant_next(p, eligible),
            "reason": f"지문 일치 0건 — {' · '.join(diffs)}. 다음: --doc-type <dt> 또는 아래 변형 등록 줄"}


def _variant_of(adapter):
    """그 어댑터가 등록부의 어느 변형인가 — `{"variant": 이름}`(등록부 밖 · 내장 소재지면 빈 칸 — 지금 기록 모양 그대로)."""
    f = Path(adapter).resolve()
    for dt, name, q in registry.adapter_variants():
        if Path(q).resolve() == f:
            # 변형이 하나뿐이면(지금 등록분) 적지 않는다 — 화면 · 문서 대장 모양 그대로(③ 다시 등록 0)
            return {"variant": name} if len(registry.variants_of(dt)) > 1 else {}
    return {}


def _wanted(p, doc_id, spec, names):
    """사람이 정한 시트 역할 — `--sheets`(문법이 틀리면 그 자리에서 멈춘다 · `auto`는 시트를 정한 것이 아니다) → 그 문서의 기록(읽음 시트가
    문서에 있을 때) → 없으면 None."""
    if spec and spec != SG.AUTO:
        return SG.by_flag(p, doc_id, spec, names=names, dry_run=True)
    from core.state import sheets as SH
    roles = SH.roles_of(doc_id) or {}
    return roles if any(roles.get(n) == "read" for n in names) else None


def _table(p, out, spec, adapters, *, basis=None, doc_type=None, into=None):
    """**표의 시트와 양식**(B270 — 맞추기 함수의 답으로만 · 결정적) — 고른 것 또는 멈춤 dict · 표로 대조할 것이 없으면 None(`into`에 스캔 결과)."""
    try:
        book = reader_mod.read(str(p))
    except reader_mod.MissingDependency:
        raise
    except Exception:                            # noqa: BLE001 — 못 읽는 문서의 사유는 파싱이 말한다
        if doc_type:
            return None
        raise
    names = [sh.get("name") for sh in book.get("sheets") or []]
    roles = _wanted(p, out["doc_id"], spec, names) if names else None
    raw = {**book, "sheets": [sh for sh in book["sheets"] if roles.get(sh.get("name")) == "read"]} if roles else book
    res = scan_mod.scan(p, adapters, raw=raw if raw.get("sheets") else book)
    (into if into is not None else {}).update(res)
    ds = [d for d in res["details"] if d.get("fit")]
    if not ds:
        return None
    out = {**out, "doc_type": doc_type, "candidates": res["candidates"]}
    tag = lambda n: f"{names.index(n) + 1} '{n}'"                                                       # noqa: E731
    name = lambda d: f"양식 '{Path(d['adapter_path']).stem}'" + ("" if doc_type else f"({d['doc_type']})")   # noqa: E731
    cmd = lambda dt, x: f"▶ 다음 줄: python run.py ingest-file {p} --doc-type {dt}{x}"                    # noqa: E731
    stop = lambda why, lines, status="none", **k: {**out, "status": status, "reason": why, "next": lines, "stop": True, **k}   # noqa: E731
    if not raw.get("sheets"):
        return stop("시트를 정해야 한다 — --sheets에 읽음(read) 시트가 없다", [f"시트 {' · '.join(map(tag, names))}", cmd(doc_type or "<dt>", ' --sheets "<번호>:read *:ref"')])
    fits = [d for d in ds if d["hits"]]
    ready = fits if doc_type else [d for d in fits if d["candidate"]]
    if not doc_type and len(ready) > 1:
        return {**out, "status": "ambiguous", "reason": f"지문이 {len(ready)}개 어댑터와 일치 {[d['label'] for d in ready]} — 사람이 --doc-type으로 고른다"}
    if fits and not ready:
        return stop("이름이 전부 같은 양식이 없다 — 새 열이 있는 후보뿐이다(자동으로 넣지 않는다)",
                    [f"{name(d)} — 시트 {tag(d['sheet'])} · 새 열 {len(d['extra'])}: {', '.join(d['extra'])}" + (f" · 없는 열(읽지 않던 것) {', '.join(d['missing'])}" if d["missing"] else "") for d in fits]
                    + [cmd(dt, "") for dt in dict.fromkeys(d["doc_type"] for d in fits)])
    shs = list(dict.fromkeys(n for d in ready for n in d["hits"]))
    if len(shs) > 1:
        return stop(f"시트를 정해야 한다 — 맞는 시트가 {len(shs)}장이다", [f"{name(d)} — 맞는 시트 {' · '.join(map(tag, d['hits']))}" for d in ready]
                    + [cmd(ready[0]["doc_type"], f' --sheets "{names.index(shs[0]) + 1}:read *:ref"') + "   (읽을 시트의 번호로)"], "ambiguous")
    if ready:
        rank = lambda d: (-d["matched"], len(d["extra"]), not d["fit"]["same"], len(d["missing"]))        # noqa: E731
        top = [d for d in ready if rank(d) == min(map(rank, ready))]
        d, f = top[0], top[0]["fit"]
        dt = d["doc_type"]
        if len(top) > 1:
            return {**out, "status": "ambiguous", "reason": f"'{dt}'의 양식 {len(top)}개가 똑같이 맞는다 — {' · '.join(map(name, top))} — 사람이 정한다(같은 "
                                                           f"양식이 둘로 등록됐다 — 하나를 거둔다)"}
        if registry.schema_of(dt) is None:
            return {**out, "status": "none", "doc_type": dt, "reason": f"지문은 '{dt}'와 유일 일치지만 **등록부에 없다** — "
                                                                      f"인입이 미등록 doc_type을 거부한다(B3). register로 확정하라"}
        rows = preflight.rows_text
        if basis is None:
            basis = {"by": "scan", "doc_type": dt, "match": f"header_labels 완전 일치 {d['matched']}/{d['declared']} (누락 0 · 잉여 0)", "form": form_of(p),
                     "rejected": [f"{x['label']}(누락 {len(x['missing'])}·잉여 {len(x['extra'])})" for x in ds if not x["candidate"]]}
        elif len(ds) > 1:
            basis = {**basis, "match": f"양식 {len(ds)}개 중 가장 많이 겹친다 {d['matched']}/{d['declared']}"}
        basis = {**basis, **_variant_of(d["adapter_path"]), "at": f"시트 {tag(d['sheet'])} · 헤더 {rows(f['header_row'])}행"
                 + (f"(등록 때 {rows(f['was'])}행)" if f["header_row"] != f["was"] else ""), **({"new": d["extra"]} if d["extra"] else {})}
        return {**out, "status": "chosen", "doc_type": dt, "adapter": Path(d["adapter_path"]), "sheet": d["sheet"], "basis": basis}
    old = [d for d in ds if d["fit"]["moved"]]
    if not (old or doc_type):
        return None                              # 지정이 없고 맞는 것이 없다 — 가장 가까운 doc_type의 줄(`_variant_next`)
    where = lambda d: f"시트 {tag(d['sheet'])} 헤더 {preflight.rows_text(d['fit']['header_row'])}행"         # noqa: E731
    from cli.register.recheck import variant_line
    line = "▶ 다음 줄: " + variant_line((old or ds)[0]["doc_type"], p) + (f' --sheets "{spec}"' if spec and spec != SG.AUTO else "")
    if old:
        return stop("옛 어댑터 — 자리가 다르다(옛 어댑터는 자리가 같아야 읽는다)",
                    [f"{name(d)} — {where(d)}(등록 때 {preflight.rows_text(d['fit']['was'])}행)" + (f" · 열 {' · '.join(d['fit']['shift'])}" if d["fit"]["shift"] else "") for d in old]
                    + [line + "   (대응표로 다시 등록하면 이름으로 찾는다)"], queue="adapter_mismatch")
    return stop("등록 안 된 양식이다", [f"{name(d)} — 가장 가까운 {where(d)} · 없는 필요한 열 {', '.join(d['fit']['lost'])}" for d in ds] + [line], queue="adapter_mismatch")


def _variant_next(p, eligible):
    """일치 0건의 다음 줄 — **가장 가까운 doc_type**(누락 + 잉여가 가장 적은 것)으로 완성된 등록 한 줄(B190 ② · 옵션 없음 — B265) ·
    동률이면 그 doc_type 전부(이름순) 한 줄씩 — 사람이 고른다(B192 ⓪)."""
    if not eligible:
        return []
    cost = lambda x: len(x["missing"]) + len(x["extra"])      # noqa: E731
    low = min(cost(x) for x in eligible)
    near = {}
    for x in sorted(eligible, key=lambda x: x["label"]):
        if cost(x) == low:
            near.setdefault(x["doc_type"], x)
    x0 = next(iter(near.values()))
    head = (f"가장 가까운 doc_type '{x0['doc_type']}'(누락 {len(x0['missing'])}·잉여 {len(x0['extra'])})" if len(near) == 1 else
            f"가장 가까운 doc_type {len(near)}개가 동률(누락+잉여 {low}) — 그중 하나")
    from cli.register.recheck import variant_line
    out = [f"▶ 같은 종류의 다른 양식이면 — {head}에 대응표 하나를 더한다(스키마 그대로):"]
    for dt in sorted(near):
        out.append(f"   {variant_line(dt, p)}")
    return out


def _basis_line(sel):
    b = sel.get("basis") or {}
    if b.get("by") == "human":
        out = (f"사람 지정 --doc-type {b['doc_type']}" + (f" (변형 {b['variant']})" if b.get("variant") else "")
               + (f" · {b['match']}" if b.get("match") else ""))
    elif b.get("by") == "scan":
        out = (f"지문 스캔 유일 일치 → {b['doc_type']}" + (f" (변형 {b['variant']})" if b.get("variant") else "")
               + f" · {b['match']}" + (f" · 불일치 {b['rejected']}" if b.get("rejected") else ""))
    else:
        return "-"
    out += (f" · {b['at']}" if b.get("at") else "") + (f" · 새 열 {len(b['new'])} — 읽지 않음: {', '.join(b['new'])}" if b.get("new") else "")
    # **어느 파일이 골라졌나**(B66 ④) — 어댑터는 등록부(`adapters/<dt>.py`)를 먼저
    # 보고 없으면 내장 doc_type의 소재지를 본다. 화면이 그것을 말하지 않으면 사람은
    # 「mock 소재지가 뭐냐」를 묻게 된다(사내 실측) — 경로 한 조각이 답이다.
    if sel.get("adapter"):
        out += f"  ← {paths.show(sel['adapter'])}"      # 표기는 한 자리 (B86 ①)
    return out + _form_line(b.get("form"))


def _form_line(f):
    """형태 판정의 화면 한 줄 — **신호값 다섯을 그대로** 싣는다(문서 1 C37).

    요약만 보이면 문턱이 왜 그렇게 갈렸는지 사람이 판단할 재료가 없다. 사람에게
    올라온 문서는 특히 그렇다 — 그가 보고 정할 것이 이 다섯 값이다.
    """
    if not f:
        return ""
    head = f["verdict"] or "**사람 판정 대상**"
    line = f"\n     형태 판정: {head} ({'자동' if f.get('auto') else '자동 아님'}) — {f['why']}"
    if f.get("signals"):
        line += "\n     신호값: " + " · ".join(
            f"{k}={f['signals'][k]}[{(f.get('votes') or {}).get(k, '?')[0]}]"
            for k in form_mod.SIGNALS if k in f["signals"])
    return line


# ── 인입 실패 화면 — 이유와 행이 **화면에** 뜬다 (B61 ③ · 칸 3.1 · C14) ────────
#
# 사람은 `ingest-file`을 치고 **화면을 본다** — 큐를 먼저 열지 않는다. 사유는 이미 큐
# payload에 있으므로 **같은 재료를 화면에도 찍는다**(두 자리에 두 사실이 아니라 한
# 재료의 두 표시다). 태그(`P##`)는 관문의 `G##`·골격의 `K##`과 같은 방식이고 **정본은
# 여기 한 자리**다 — 앞자리가 단이다: 2 어댑터/지문 · 3 계약(validator) · 4 구조 ·
# 5 인입 보류.
