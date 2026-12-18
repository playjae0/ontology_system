# -*- coding: utf-8 -*-
"""칸 1.4 — **산문 등록의 초안**: 형태 판정 · 고정 어댑터 제안 · 스키마 표기(표의 LLM 어댑터 생성은 B265에서 지웠다)."""

from __future__ import annotations

from core import paths
from cli import _screen
from core.state import registry
from parser import form
from parser import reader
from parser.adapters import basic_ppt, basic_prose_xlsx
from pathlib import Path
import json
from cli.register import ROOT, _save_state, _state, write_file


def sample_roles_of(sample):
    """표본의 시트 역할 기록 — `{시트: 역할}` 또는 `None` (B89 ③).

    자리는 `registry/sheet_roles/<doc_id>.json` 하나다(입구 관문이 쓰고 인입이 다시 읽는
    그 기록). 등록 쪽 판정들이 인자로 받아 넘기면 호출부마다 빠뜨리는 날이 온다 — 그래서
    읽는 자리를 여기 한 곳에 둔다.
    """
    from cli.ingest import doc_id_of              # 리허설도 운영 doc_id다 (B55 ⑤)
    from core.state import sheets as SH
    return ((SH.read(doc_id_of(str(sample))) or {}).get("sheets")) or None


def read_sample(sample, *, judge=False):
    """표본 원시 — **기록된 시트 역할을 운영과 같게** 적용한다 (B89 ③).

    `judge=False`: `skip` 시트를 뺀다 — 운영·관문이 어댑터에 건네는 시트와 같다
    (`parser.pipeline.drop_skipped` — 재구현하지 않는다). `judge=True`: **`read` 역할
    시트만** — 형태 판정용이다(참조·가격 표가 판정을 기울이지 않게). 역할 기록이 없으면
    통합문서 전체다(지금과 같다). 돌려주는 raw의 `_judged_sheets`가 판정에 쓴 시트다.
    """
    raw = reader.read(str(sample))
    roles = sample_roles_of(sample) if raw.get("sheets") else None
    if not roles:
        return raw
    if judge:
        raw = {**raw, "sheets": [sh for sh in raw["sheets"] if roles.get(sh.get("name")) == "read"]}
        return {**raw, "_judged_sheets": [sh.get("name") for sh in raw["sheets"]]}
    from parser import pipeline as parser_pipeline
    return parser_pipeline.drop_skipped(raw, roles)


def payload_kind_of_samples(samples):
    """표본의 계열 — `table` · `prose` · `None`(판정이 안 섰다).

    **판정기는 한 자리다**(`parser/form.py`) — 계열을 여기서 따로 재면 등록
    화면·인입 기록·산출 스키마가 서로 다른 답을 낼 수 있다.

    `.pptx`·`.pdf`는 포맷이 이미 prose를 함의한다(§6.4-5). 격자 포맷인데 판정이
    자동으로 서지 않으면 `None`이고, **그때도 role 집계를 강요하지 않는다** —
    산문일 수 있는 문서에 지어내게 하는 것이 이 항목이 없애려는 해악이고,
    표라면 모델이 못 채워도 검수 뷰가 그 자리를 비워 둘 뿐이다(복구 가능).
    """
    kinds = set()
    for smp in samples:
        sfx = Path(str(smp)).suffix.lower()
        if sfx in reader.PROSE_EXT:
            kinds.add("prose")
            continue
        if sfx not in reader.GRID_EXT:
            kinds.add(None)
            continue
        try:
            kinds.add(form.judge(read_sample(smp, judge=True))["verdict"])
        except Exception:
            kinds.add(None)
    return kinds.pop() if len(kinds) == 1 else None


def _rel(p):
    """상태에 싣는 경로 — **자리 기준의 상대 경로**다(B78 1b · 상태 루트 무관).

    `registry/` 아래면 registry 기준, 레포 아래면 레포 기준, 둘 다 아니면 절대 경로
    그대로다(`ONTO_FIXTURES`는 레포 밖을 가리킬 수 있고 구판은 그때 `relative_to`가
    죽었다 — 실측). 되읽는 자리는 `_at()` 하나다.
    """
    for base in (paths.registry(), ROOT):
        try:
            return p.relative_to(base)
        except ValueError:
            continue
    return p


_at = registry.at      # 되읽는 규칙의 자리는 등록부 소유자다(쓰는 쪽과 갈리지 않게)


def _pretty_json(obj, indent=2):
    """**가장 안쪽 dict/list를 한 줄로** 낸 JSON 문자열 (요청 ①).

    매칭 스키마는 사람이 검수 화면과 나란히 읽는 자산이다. 표준 `indent=2`는
    `{"role": "entity", "category": "Unit"}` 같은 **잎 하나를 세 줄로** 벌려 놓아,
    열이 40개면 화면이 120줄이 된다 — 배정표를 훑는 눈이 그 사이에서 길을 잃는다.
    컨테이너를 더 품지 않은 것만 접는다: 구조는 보이고 잎은 한 줄이다.

    **`json.load` 결과는 이전과 완전히 같다** — 바뀌는 것은 공백뿐이다.
    `data/` 저장 레코드는 이 함수를 타지 않는다(`core/state/store.py`의 소관이고,
    거기는 바이트 동일 판정이 걸려 있다).
    """
    def leaf(o):
        return not any(isinstance(v, (dict, list))
                       for v in (o.values() if isinstance(o, dict) else o))

    def go(o, d):
        pad, pad2 = " " * (indent * d), " " * (indent * (d + 1))
        if isinstance(o, dict):
            if not o:
                return "{}"
            if leaf(o):
                return json.dumps(o, ensure_ascii=False)
            body = ",\n".join(f"{pad2}{json.dumps(k, ensure_ascii=False)}: "
                               f"{go(v, d + 1)}" for k, v in o.items())
            return "{\n" + body + "\n" + pad + "}"
        if isinstance(o, list):
            if not o:
                return "[]"
            if leaf(o):
                return json.dumps(o, ensure_ascii=False)
            body = ",\n".join(f"{pad2}{go(v, d + 1)}" for v in o)
            return "[\n" + body + "\n" + pad + "]"
        return json.dumps(o, ensure_ascii=False)

    return go(obj, 0) + "\n"


def _ad_mod(name):
    """코어 기본 어댑터 모듈 — 래퍼가 무엇을 위임할 수 있나를 실물에 묻는다."""
    return {"basic_ppt": basic_ppt, "basic_prose_xlsx": basic_prose_xlsx}.get(
        name) or __import__(f"parser.adapters.{name}", fromlist=[name])


def _write_schema(path, text):
    """매칭 스키마를 **사람이 읽는 표기**로 쓴다. 파싱 실패면 원문 그대로 둔다.

    LLM 산출이 깨진 JSON일 수 있다 — 그때 표기를 고치겠다고 내용을 잃으면 안 된다.
    원문 보존이 우선이고 미화는 그다음이다.
    """
    try:
        obj = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        write_file(path, text)
        return False
    write_file(path, _pretty_json(obj))
    return True


def _all_prose(samples):
    """표본이 **전부** 산문 포맷인가 (B59 ③).

    `.pptx`·`.pdf`는 포맷이 prose를 함의하고(§6.4-5), 격자 포맷은 **형태 판정이
    prose라고 말할 때만** 그렇다(문서 1 C37). 「전부」를 요구하는 이유: 섞이면
    어느 어댑터를 위임할지가 갈리고, 그 판단은 사람 몫이다.

    계열의 출처는 형태 판정 하나다 — 여기서 다시 재지 않는다.
    """
    return bool(samples) and payload_kind_of_samples(samples) == "prose"


def refuse_regenerate(doc_type, st, what):
    """고정 어댑터 doc_type은 **재생성 대상이 아니다** — 상태 거부 (B65 ④ · §6.5).

    `generate`가 산문 포맷을 고정 어댑터로 보낸 뒤(B59 ③), 같은 doc_type에
    `generate --revise`를 치면 구판은 `use_basic`을 보지 않고
    `draft()`로 **LLM 재생성**에 들어갔다 — 명세가 「prose는 생성 세션이 없다」고 한
    자리에서 고정 어댑터가 LLM 산출로 바뀌어치기된다.

    막되 **다음 줄 셋**을 준다(B61 계약): 분할·판독은 어댑터 상수, 매칭은 스키마,
    LLM 생성으로 가려면 새 이름이다.
    """
    mod = Path(str(st.get("adapter") or "")).name or "basic_*"
    prop = (st.get("basic_adapter_proposal") or {}).get("adapter") or ""
    base = Path(prop).name or mod
    raise SystemExit(                                                     # [상태]
        f"[{what}] 재생성 대상이 아니다 — '{doc_type}'은 고정 어댑터"
        f"({base})로 등록됐다 (§6.5 — prose는 생성 세션이 없다)\n"
        f"  ▶ 다음 줄 — 셋 중 하나:\n"
        f"     (분할·판독을 바꾼다)   {prop or 'parser/adapters/basic_*.py'} 의 상수 "
        f"— 구조도 06 손잡이 2.6\n"
        f"     (매칭 스키마를 바꾼다) {paths.schemas(doc_type + '.json')} 을 고치고  "
        f"python -m cli.register status {doc_type}\n"
        f"     (새 doc_type으로 등록한다) python -m cli.register generate {doc_type} "
        f"{st.get('layer') or '<층>'} <표본...> --as <새이름>")


def _refuse_basic(doc_type, layer, samples):
    """고정 어댑터 제안이 서지 않는다 — 사람이 산문이라고 답했어도 같은 문면이다(B65 ⑤ · B265)."""
    raise SystemExit(                                                     # [상태]
        f"[생성] 고정 어댑터 거부 — 기본 어댑터 제안이 서지 않는 표본이다: "
        f"분할 자명 계열이 아니다 {[Path(s).name for s in samples]} (§6.4-5)\n"
        f"  근거 — 표본의 분할 신호 · 기본 어댑터 목록 adapters/basic_*.py\n"
        f"  ▶ 다음 줄 — 표로 등록한다(대화형으로 다시 치고 형태를 table로 답한다):\n"
        f"     python -m cli.register generate {doc_type} {layer} "
        f"{' '.join(str(x) for x in samples)}")


def form_block(samples):
    """격자 표본의 **형태 판정 화면** — 신호·투표를 그대로 보인다 (B65 ⑤ · C37).

    자동으로 섰든 아니든 찍는다: 사람이 「표로 판정됐지만 내가 보기엔 산문이다」를
    알아야 형태 문의의 답으로 이길 수 있다.
    돌려주는 것은 `(화면 줄 목록, 판정 dict 목록)`이다 — 판정은 `form.judge` 하나가
    낸다(계열의 출처는 하나 — 문서 1 C37).
    """
    lines, judged = [], []
    for smp in samples:
        if Path(str(smp)).suffix.lower() not in reader.GRID_EXT:
            continue
        try:
            raw = read_sample(smp, judge=True)
            res = {**form.judge(raw), "sheets": [sh.get("name") for sh in raw.get("sheets") or []]}
            _by_role = "_judged_sheets" in raw
        except Exception as e:
            res = {"verdict": None, "auto": False, "signals": {}, "votes": {},
                   "why": f"형태 판정 불가 — {type(e).__name__}: {e}"}
            _by_role = False
        judged.append(res)
        lines.append(f"■ 형태 판정 — {Path(str(smp)).name}")
        if res.get("sheets") is not None:
            # **무엇을 보고 판정했나**(B89 ③) — 역할이 정해졌으면 `prose` 시트만 본다
            lines.append(f"  판정 시트 {len(res['sheets'])}장"
                         + ("(역할 prose)" if _by_role else "(통합문서 전체)")
                         + (f": {' · '.join(res['sheets'])}" if res["sheets"] else ""))
        if res.get("signals"):
            lines.append("  신호: " + " · ".join(
                f"{k}={res['signals'][k]}[{(res.get('votes') or {}).get(k, '?')[0]}]"
                for k in form.SIGNALS if k in res["signals"]))
        lines.append(f"  투표: {res['why']}"
                     + ("" if res.get("auto") else "  →  자동 판정 불가 (C37)"))
    return lines, judged


def ask_form(doc_type, layer, samples, judged):
    """판정이 안 서면 **사람에게 묻는다** — C37 「그 외는 사람」의 자리 (B65 ⑤).

    구판은 `verdict`가 `None`이면 아무것도 묻지 않고 **LLM 생성으로 갔다**(실측:
    xlsx 산문이 생성에 들어가 「공정 좌표가 무엇인가」를 되물었다). 판정이 안 선
    것은 **모른다는 뜻**이지 table이라는 뜻이 아니다.

    비대화형은 상태 거부(B61 계약) — 다음 줄은 같은 명령을 대화형으로(B265 — 형태 플래그는 지웠다).
    돌려주는 것은 `"prose"` · `"table"`이다.
    """
    print("  이 문서는 표(table)인가 산문(prose)인가?  "
          "table = 표 대응표 · prose = 고정 어댑터(LLM 0)")
    ans = (_screen.answer("  [table/prose] ", "text", eof="", need=_screen.need("register.form", "형태")) or "").lower()
    if ans.startswith("p"):
        return "prose"
    if ans.startswith("t"):
        return "table"
    raise SystemExit(                                                     # [상태]
        f"[생성] 형태 판정이 자동으로 서지 않았고 답을 받지 못했다 "
        f"(C37 — 찬성 ≥2 · 반대 0이 아니면 사람이 정한다)\n"
        f"  근거 — 표본의 형태 신호 5종 (판정 기록은 review/{doc_type}/state.json)\n"
        f"  ▶ 다음 줄 — 대화형으로 다시 치고 [table/prose]에 답한다:\n"
        f"     python -m cli.register generate "
        f"{doc_type} {layer} {' '.join(str(x) for x in samples)}")


def save_form(doc_type, judged, by):
    """판정과 **누가 정했나**를 상태에 남긴다 (B65 ⑤) — 뷰·리허설이 읽는 그 값이다."""
    if not judged:
        return
    st = _state(doc_type) or {}
    st["form"] = {"verdict": judged[-1].get("verdict"), "by": by,
                  "why": judged[-1].get("why"),
                  "signals": judged[-1].get("signals")}
    if judged[-1].get("sheets") is not None:
        st["form"]["sheets"] = judged[-1]["sheets"]     # 판정에 쓴 시트 (B89 ③)
    _save_state(doc_type, {**st, "doc_type": doc_type})


def basic_adapter_proposal(samples, *, said_prose=False):
    """분할이 **자명한 계열**이면 기본 어댑터를 제안한다 (파서_명세 §5 규약 5 · C13).

    자명한 것을 매번 생성시키면 검수 비용만 늘고 산출은 같다. 다만 임계를 넘는
    슬라이드가 있으면 자명함이 조건부가 되므로(C13 v18) 그 사실도 함께 말한다.
    """
    # **표본이 전부 `.pptx` 또는 전부 `.pdf`일 때다**(문서 6 §6.4-5 · B53).
    # 섞이면 어느 어댑터를 위임할지가 갈리므로 제안하지 않는다.
    kinds = {Path(str(x)).suffix.lower() for x in samples}
    if kinds == {".pdf"}:
        return _basic_pdf_proposal(samples)
    if kinds == {".docx"}:
        return _basic_docx_proposal(samples)
    # **격자 포맷은 계층이 서야 제안이 선다**(B58 ③) — `.pptx`·`.pdf`와 달리
    # 여기엔 포맷이 주는 경계가 없어, 신호 넷으로 계층이 잡히지 않으면 「분할
    # 자명」이 성립하지 않는다. 그 판정은 어댑터가 실제로 돌려 본 결과로 한다.
    if kinds and kinds <= set(reader.GRID_EXT):
        return _basic_prose_xlsx_proposal(samples, said_prose=said_prose)
    if kinds != {".pptx"}:
        return None
    # **임계는 어댑터의 판정 함수 하나다**(B125 ① — 본문 글자 수 · 사내 손잡이 `ppt_slide_chars`) — 여기에 숫자를
    # 복제하면 어댑터를 고쳐도 이 화면의 판정은 옛 임계로 남는다.
    over = 0
    for s in samples:
        for sl in reader.read(str(s)).get("slides", []):
            if sl.get("hidden"):                    # 숨김은 청크가 아니다 (B53)
                continue
            # **임계는 본문 텍스트로 잰다** — 리더가 shape **레코드**를 내므로(B53)
            # 표·차트·그림은 각자 청크가 되고 본문 분할 판정에 들어가지 않는다.
            body = [r.get("text", "") for r in sl.get("shapes", [])
                    if r.get("kind") not in ("table", "chart", "picture")
                    and r.get("text")]
            if basic_ppt._over(body):
                over += 1
    return {"adapter": "parser/adapters/basic_ppt.py",
            "reason": "PPT는 분할이 자명하다 — 슬라이드가 청크다. 생성 세션이 필요 없다",
            "over_threshold_slides": over,
            "note": ("임계 초과 슬라이드가 있다 — 그 본문만 지도로 나뉜다(추출은 슬라이드 1회 · "
                     "C13)" if over else "전 슬라이드가 임계 이하다")}


def _basic_prose_xlsx_proposal(samples, *, said_prose=False):
    """격자 포맷(xlsx·csv)의 위임 제안 — **계층이 서면 산문으로 읽는다** (B58 ③).

    `.pptx`(슬라이드)·`.pdf`(쪽)는 포맷이 경계를 주지만 스프레드시트는 주지 않는다.
    그래서 제안의 조건이 하나 더 있다: **어댑터를 실제로 돌려 청크가 둘 이상 서야
    한다.** 관리계획서 같은 표를 이 어댑터에 넣으면 헤딩이 굵은 머리 한 줄뿐이라
    **시트 통째로 1청크**가 나오는데, 그것은 분할이 아니라 분할 실패다.

    문면이 아니라 **산출을 본다** — 「표처럼 보인다」는 인상이 아니라 「잘리지
    않았다」는 실행 결과가 거부의 근거다. 형태 판정(table이냐 prose냐)의 정본은
    문서 6 §6.4이고 여기는 그중 **분할 신호 하나**를 볼 뿐이다.
    """
    frames, picks, oor, chunks, forms = 0, [], 0, 0, []
    for s in samples:
        # **운영과 같은 시트로 계산한다**(B89 ③) — 판정은 `prose` 역할 시트만,
        # 레벨·청크·규칙 시트는 `skip`을 뺀 시트로. 구판은 통합문서 전체를 봐서
        # 가격·일정 시트가 판정을 table로 기울이면 제안이 서지 않았다.
        raw = read_sample(s)
        # **형태 판정이 먼저다**(문서 1 C37) — 「어느 갈래로 읽는가」를 정하고
        # 나서야 「어느 산문 어댑터인가」가 성립한다. table으로 자동 판정된
        # 표본에 산문 어댑터를 얹으면 관리계획서가 통청크로 들어온다.
        forms.append(form.judge(read_sample(s, judge=True)))
        rep = basic_prose_xlsx.level_report(raw)
        frames += len(rep)
        picks += [r["분할_레벨"] for r in rep]
        oor += sum(1 for r in rep if r["분할_레벨_구간밖"])
        chunks += len(basic_prose_xlsx.extract(raw))
    if any(f["verdict"] == form.TABLE for f in forms):
        return None                     # 표로 자동 판정된 표본이 섞였다
    # **고정 규칙으로 안 선 시트는 인입 때 문서 구조(⑪)가 세운다**(B119 ① — generate는
    # 파악만). 그래서 「시트당 1청크」가 곧 거부가 아니다 — 다만 그 표본이 **산문이라는
    # 근거**가 있어야 한다: 형태 판정이 prose로 섰거나 사람이 prose라고 답했다(형태 문의의 답). 근거가 없으면 구판대로 거부한다 — 관리계획서 같은 표가 통청크로
    # 들어오는 것을 막던 자리다(D-168 ⑥).
    if not frames or chunks <= len(samples):
        if not (said_prose or all(f["verdict"] == form.PROSE for f in forms)):
            return None                 # 시트당 1청크 = 분할이 서지 않았다 · 산문 근거 없음
    _human = [f for f in forms if not f["auto"]]
    return {"adapter": "parser/adapters/basic_prose_xlsx.py",
            "form": [{"signals": f["signals"], "votes": f["votes"],
                      "verdict": f["verdict"], "auto": f["auto"], "why": f["why"]}
                     for f in forms],
            "reason": ("스프레드시트 산문 — 계층 신호(번호·굵게·들여쓰기·가로병합)로 "
                       "레벨이 정해진다. 생성 세션이 필요 없다"),
            "frames": frames, "chunks": chunks,
            "levels": sorted({p for p in picks if p}),
            "out_of_range_frames": oor,
            "note": (f"프레임 {frames}개 · 청크 {chunks}건 · 고른 레벨 {sorted({p for p in picks if p})}"
                     + (f" · **목표 구간 밖 {oor}프레임** — 최근접 레벨로 떨어졌다"
                        f"(검수 화면과 큐에 남는다)" if oor else "")
                     + (f" · **형태 판정이 사람에게 올라온 표본 {len(_human)}부** — "
                        f"신호값을 보고 정한다" if _human else ""))}


def _basic_docx_proposal(samples):
    """Word의 위임 제안 — **문단이 행이고 분할은 B87 엔진**이다(B88 ② · D-111과 같은 래퍼 방식).

    PPT·PDF처럼 포맷이 산문을 함의한다(표 판정이 없다). 사람이 알아야 할 것을 센다 —
    개요 수준으로 선 제목 수(없으면 번호 패턴 → 굵게 → 인입 때 문서 구조)와 그림 수(④).
    """
    heads = pics = 0
    for s in samples:
        raw = reader.read(str(s))
        heads += sum(1 for p in raw.get("paragraphs") or [] if p.get("outline") is not None)
        pics += sum(1 for p in raw.get("paragraphs") or [] if p.get("kind") == "image")
    return {"adapter": "parser/adapters/basic_docx.py",
            "reason": "Word는 문단이 행이다 — 개요 수준·번호·굵게로 계층을 읽고 B87 분할 "
                      "엔진이 자른다. 생성 세션이 필요 없다",
            "outline_headings": heads, "images": pics,
            "note": (f"개요 수준 제목 {heads}개" if heads
                     else "개요 수준이 없다 — 번호 패턴·굵게로 제목을 찾는다")
                    + (f" · 그림 {pics}장(④ 이미지 요약)" if pics else "")}


def _basic_pdf_proposal(samples):
    """PDF의 위임 제안 — **쪽이 청크다**(D-111과 같은 래퍼 방식).

    PPT의 임계 셈이 여기 없는 것은 의도다: 기본 PDF 어댑터는 쪽을 쪼개지 않으므로
    「임계 초과 쪽」이라는 판정 자체가 없다(`parser/adapters/basic_pdf.py` 머리말).
    대신 사람이 알아야 할 것 둘을 센다 — **목차 유무**(`section`이 어디서 오는가)와
    **텍스트 0자 쪽**(스캔본 — 그 쪽의 근거는 그림뿐이다).
    """
    pages = no_text = 0
    has_toc = False
    for s in samples:
        raw = reader.read(str(s))
        has_toc = has_toc or bool(raw.get("toc"))
        for pg in raw.get("pages", []):
            pages += 1
            if not (pg.get("text") or "").strip():
                no_text += 1
    return {"adapter": "parser/adapters/basic_pdf.py",
            "reason": "PDF는 분할이 자명하다 — 쪽이 청크다. 생성 세션이 필요 없다",
            "pages": pages, "no_text_pages": no_text,
            "note": ("목차에서 section을 만든다" if has_toc
                     else "목차가 없다 — section은 「페이지 N」이 된다")
                    + (f" · 텍스트 0자 쪽 {no_text}장은 그림 요약이 유일한 근거다"
                       if no_text else "")}
