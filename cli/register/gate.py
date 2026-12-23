# -*- coding: utf-8 -*-
"""칸 1.5 — **기계 관문**: 하네스 실행 · 판정 줄 · 분할 요약 · 화면(판정만 — 재생성 고리는 B265에서 지웠다)."""

from __future__ import annotations

from core.state.bootstrap import COORD_CATEGORY, coord_layer
from core import paths
from cli import _screen
from core.state import store
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import threading
from cli.register import draft as draft_mod
from cli.register import view
from cli.register import KIT, REVIEW, ROOT, _save_state, _state


# ================================================================ ② 검수
def harness(adapter, schema, samples, package=None, doc_type=None, roles_map=None, keep=None):
    """기계 관문 — **kit/run_adapter.py를 그대로 부른다**(재작성 아님).

    `package`는 입력 패키지 경로다(B64 ②) — 관문이 FAIL 줄에 **열 프로파일**을 실을
    때 쓴다. 관문은 계산하지 않는다: 그 값은 패키지 조립이 이미 전 행 스캔으로 냈다.
    `keep`(dict)을 주면 막음 설명의 재료를 담는다 — `docs`(⑤단 레코드) · `g4l`(기수 — 행 번호 · 값 예 · B272) ·
    `died`(킷이 끝까지 돌지 않았으면 예외의 마지막 줄 — B273).
    """
    pkg = ([("--package"), str(package)] if package and Path(package).exists() else [])
    # **층 어휘는 상태 루트에서 본다**(B79 ①) — 킷은 core를 모르므로 자리를 건넨다.
    pkg += ["--layers", str(paths.layers())]
    # 좌표 층의 이름도 같은 방식으로 건넨다(B85 ②) — 킷은 카테고리 판정을 못 한다. 좌표 카테고리도
    # (B164 ② — anchor의 `target_category` 생략이 가리키는 목록 · 구축과 같은 값).
    pkg += ["--coord-layer", coord_layer(), "--coord-category", COORD_CATEGORY]
    # 닫힌 목록 **파일**도 건넨다(B86 ②) — 킷은 상태 루트를 모르고 파서의 자리 주입은
    # subprocess에 닿지 않는다. 자리는 여기서 짓는다(store가 이름 → 자리를 안다).
    pkg += ["--closed-list", str(store.path(store.SKELETON_LIST))]
    # 사내 손잡이 파일도 건넨다(B91 ⑤) — 킷은 core를 모르므로 파서 값은 파일에서 직접 넣는다
    if paths.knobs().exists():
        pkg += ["--knobs", str(paths.knobs())]
    # 표본의 **시트 역할 표**도 건넨다(B86 ⑤) — 관문 임시 파일이고 끝나면 지운다.
    from cli.register import samples as samples_mod
    _rf = samples_mod.roles_file(roles_map)
    if _rf:
        pkg += ["--sheet-roles", _rf]
    # ⑤단 레코드를 받을 임시 파일(B166 ① — G4L은 구축의 노드 열쇠로 재므로 core를 아는 이쪽이 센다) · 끝나면 지운다
    import tempfile
    _fd, _recs = tempfile.mkstemp(prefix="gate_records_", suffix=".jsonl")
    os.close(_fd)
    pkg += ["--records-out", _recs]
    try:
        r = _run_kit(adapter, schema, pkg, samples)
        keep = keep if keep is not None else {}
        if END not in r.stdout or r.returncode and "[FAIL]" not in r.stdout:      # 죽은 검사 — 통과도 실패도 아니다(셈도 하지 않는다)
            keep["died"] = ((r.stderr or "").strip().splitlines() or [f"rc {r.returncode}"])[-1]
        with _LOCK:                            # 푸는 법을 나란히 대 볼 때 — 그래프를 여는 셈은 한 번에 하나
            g4l = "" if keep.get("died") else _g4l(schema, _recs, keep)
    finally:
        if _rf:
            Path(_rf).unlink(missing_ok=True)
        Path(_recs).unlink(missing_ok=True)
    return r.returncode == 0 and not keep.get("died") and "[FAIL] G4L" not in g4l, r.stdout + g4l


_LOCK = threading.Lock()
END = "실행 하네스 결과:"                     # 킷이 끝까지 돈 표지 — 마지막 판정 줄(`kit/run_adapter.py`)


def _g4l(schema_path, recs_path, keep):
    """**G4L — attribute 열의 기수**(B166 ①) — 수는 core가 센다(`core/build/cardinality` — 구축의 노드 열쇠) · 줄은 하네스 판정 줄과
    같은 꼴(`kit/gate_screen.LINE_RE`) · FAIL은 등록 화면의 막음 · 한 건 충돌 · 잴 수 없음은 보고 한 줄."""
    p = Path(recs_path)
    if not p.exists() or not p.stat().st_size:
        return ""
    from core.build import cardinality
    docs = [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    rows = cardinality.measure(docs, json.loads(Path(schema_path).read_text(encoding="utf-8")))
    keep.update(docs=docs, g4l=[{**m, **m["every"], "bad": cardinality.fails(m) or cardinality.fails(m["every"])} for m in rows])
    if not rows:
        return ""
    bad = [m for m in rows if cardinality.fails(m)]
    det = " ‖ ".join(f"attribute 열 '{m['field']}'(대상 열 '{m['target']}') — 값이 갈리는 대상 {m['split']} / 잴 수 있는 대상 "
                     f"{m['measurable']} — attribute가 아니다 — 행마다 다른 서술이면 content(같은 `attach_to_field`) · 반복되는 "
                     f"이름이면 entity · 모델 · 라인처럼 맥락이 갈리면 `contextual: true`" for m in bad)
    out = [f"  [{'FAIL' if bad else 'PASS'}] G4L  attribute 열은 한 대상 · 한 맥락에 값 하나  — "
           + (det or " · ".join(f"{m['field']} {m['split']}/{m['measurable']}" for m in rows))]
    for m in rows:
        if m.get("bad_ctx"):
            out.append(f"      [보고] attribute 열 '{m['field']}' — 맥락이 딕셔너리가 아닌 행 {m['bad_ctx']}(계약 위반 — 인입 때 "
                       f"missing_field · 맥락 없이 쌓인다) — 그 행은 기수를 재지 않았다")
        if m in bad:
            continue
        if m["split"] == 1:
            out.append(f"      [보고] attribute 열 '{m['field']}' — 문서 안 충돌 1({m['splits'][0]}) — 인입 때 spec_conflict")
        elif not m["measurable"] and not m.get("bad_ctx"):
            out.append(f"      [보고] attribute 열 '{m['field']}' — 대상마다 한 행 — 기수를 잴 수 없다")
    return "\n".join(out) + "\n"


def _run_kit(adapter, schema, pkg, samples):
    return subprocess.run([sys.executable, str(KIT / "run_adapter.py"),
                           str(adapter), str(schema)] + pkg + [str(s) for s in samples],
                          capture_output=True, text=True, cwd=str(ROOT))


def _kit_line_re():
    """하네스 판정 줄의 정규식 — **킷 모듈에서 읽는다**(정본이 거기다).

    import이 아니라 문면 추출인 이유: 킷은 **독립 실행 스크립트**라
    import하면 그 머리의 `sys.path` 조작과 `openpyxl` 지연 import가 여기로 끌려온다.
    뽑는 것은 상수 한 줄이고, 없으면 시끄럽게 실패한다(조용한 폴백을 두지 않는다).
    """
    src = (KIT / "gate_screen.py").read_text(encoding="utf-8")
    m = re.search(r'^LINE_RE = r"(.+)"$', src, re.M)
    if not m:
        raise SystemExit("[관문] kit/gate_screen.py의 LINE_RE를 찾지 못했다 — "    # [상태]
                         "판정 줄 문면 규격이 정본에서 사라졌다 (관문 자체 결함 — "
                         "어댑터 잘못이 아니다)\n"
                         "  ▶ 다음 줄 — 반입물이 온전한지 본다:\n"
                         "     python doctor.py")
    return m.group(1)


# 하네스 판정 줄의 문면 규격 — **정본은 `kit/gate_screen.py`의 `LINE_RE`다.**
# 여기서 다시 쓰지 않는 이유: 두 벌이면 관문이 문면을 바꿀 때 이쪽이 조용히
# 아무 줄도 못 읽고, 그 결과가 「막는데 이유를 안 알려 준다」로 되돌아간다.
_GATE_LINE = re.compile(_kit_line_re())


def fail_lines(harness_out):
    """`[(코드, 라벨, 상세)]` — 하네스 산출에서 **FAIL 줄만**.

    사람이 `state.json`을 열게 하지 않으려고 있는 함수다(B59 ①). 코드가 없는
    줄은 `None`으로 온다 — 지어내지 않는다.
    """
    out = []
    for ln in harness_out.splitlines():
        m = _GATE_LINE.match(ln)
        if m:
            if m.group(1) == "FAIL":
                out.append([m.group(2), m.group(3).strip(),
                            (m.group(4) or "").strip()])
            else:
                out.append(None)          # PASS — 이어지는 줄의 주인이 아니다
            continue
        # **판정 줄에 딸린 이어지는 줄을 잃지 않는다**(B64 ②) — 관문이 FAIL 아래에
        # 열 프로파일을 한 줄 더 싣는다. 한 줄 정규식만 보면 그 줄이 화면 재구성에서
        # 사라져, 사람이 원본 화면과 `status` 화면에서 **다른 것을 본다**.
        if out and out[-1] and ln.strip() and ln.startswith(" "):
            out[-1][2] = (out[-1][2] + "\n" + ln.rstrip()).strip()
    return [tuple(x) for x in out if x]


# ================================================ 분할 요약 화면 (B68 ②)
#
# **무엇을 기준으로 잘랐나**를 등록 화면이 말한다. 사내 실측 여덟째: 산문 xlsx를
# 고정 어댑터로 등록해 관문도 통과하고 청크도 잘 잘렸는데, 「기준」이 검수 뷰에
# 없고 generate 화면에는 분할 줄이 한 줄도 없었다.
#
# **새 계산 0** — 관문이 이미 `pipeline.parse`를 돌렸고 그 산출(`report["split"]` ·
# 프레임별 pick)을 한 줄 JSON으로 낸다(`kit/gate_screen.py::SPLIT_MARK`). 여기서
# 다시 파싱하면 같은 계산이 두 벌이 되고, 한쪽만 고쳐지는 날 화면이 갈린다.
def _kit_split_mark():
    """분할 요약 줄의 표시 — **킷에서 읽는다**(정본이 거기다 · `_kit_line_re`와 같은 결)."""
    m = re.search(r'^SPLIT_MARK = "(.+)"$',
                  (KIT / "gate_screen.py").read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit("[관문] kit/gate_screen.py의 SPLIT_MARK를 찾지 못했다 — "  # [상태]
                         "분할 요약 줄의 표시가 정본에서 사라졌다 (관문 자체 결함 — "
                         "어댑터 잘못이 아니다)\n"
                         "  ▶ 다음 줄 — 반입물이 온전한지 본다:\n"
                         "     python doctor.py")
    return m.group(1)


def split_rows(harness_out):
    """관문 산출에서 분할 요약을 딴다 — `[{doc, split, picks}]`."""
    mark = _kit_split_mark()
    out = []
    for ln in (harness_out or "").splitlines():
        if ln.startswith(mark):
            try:
                out.append(json.loads(ln[len(mark):]))
            except json.JSONDecodeError:
                continue                    # 지어내지 않는다 — 없으면 줄이 없다
    return out


def split_block(harness_out):
    """프레임마다 한 줄 — 기준 · 레벨 · 크기 분포 (B68 ②).

    프레임이 없으면(table이거나 헤딩 0건) 빈 문자열이다 — 없는 것을 빈 줄로
    찍지 않는다.
    """
    lines = []
    for item in split_rows(harness_out):
        sp = item.get("split") or {}
        g = sp.get("목표구간") or []
        tail = (f"청크 {sp.get('청크수')} · 행수 {sp.get('행수_최소')}~"
                f"{sp.get('행수_최대')} · 짧음 {sp.get('너무_짧은_청크')} · "
                f"긺 {sp.get('너무_긴_청크')}")
        for pick in item.get("picks") or []:
            # **평균은 고른 레벨의 것**이다 — 문서 전체 평균을 레벨 옆에 적으면
            # 「그 레벨로 자르면 이만하다」로 읽히는데 값은 다른 것을 말한다.
            lv = (pick.get("레벨_분포") or {}).get(str(pick.get("분할_레벨"))) or {}
            size = (f"평균 {lv.get('행수_평균', sp.get('행수_평균'))}행"
                    + (f" · 목표 {g[0]}~{g[1]}" if len(g) > 1 else ""))
            oor = " · 구간 밖 — 최근접 레벨" if pick.get("분할_레벨_구간밖") else ""
            lines.append(f"   분할 — {pick.get('프레임')}  "
                         f"기준 {pick.get('분할_기준') or '미상'} · "
                         f"레벨 {pick.get('분할_레벨')} ({size}) · {tail}{oor}")
    return "\n".join(lines)


def gate_block(doc_type, st=None, *, stream=None):
    """**관문이 막을 때 뜨는 블록** — 이유와 **칠 수 있는 다음 줄** (B59 ①).

    실측 결함이 이것이다: 관문 FAIL 뒤 `confirm`은 「검수를 먼저 통과시켜라」라고만
    했고 `review`도 막았다 — **사내는 막다른 길에 섰다.** 막는 것은 설계대로다
    (통과분만 확정 — B50). 설계대로가 아닌 것은 **왜 막는지와 무엇을 치면 되는지를
    주지 않은 화면**이고, 그것이 C27(사내는 코딩하지 않는다) 위반의 실물이다.

    **세 명령이 이 함수 하나를 부른다**(`confirm`·`review`·`status`) — 문면이 세 벌이면
    그중 하나만 고쳐지는 날이 오고, 사람은 어느 화면을 믿을지 모른다.

    `stream`은 시험용이다(기본은 화면).
    """
    pr = (lambda *a: print(*a, file=stream)) if stream else print
    st = st or _state(doc_type) or {}
    fails = fail_lines(st.get("harness_out") or "")
    pr(f"■ 기계 관문 FAIL — {doc_type}")
    for code, label, detail in fails:
        pr(f"  [FAIL] {code}  {label}" + (f"  — {detail}" if detail else ""))
    if not fails:
        # 판정 줄이 없다 — 옛 판(태그 없는 줄)이거나 관문이 예외로 죽은 경우다.
        # **여기서 지어내지 않는다** — 호출자가 `regate`로 다시 돌린 뒤 온다.
        pr("  (판정 줄을 읽지 못했다 — 관문 산출이 옛 판이거나 비어 있다)")
    pr("")
    pr("  ▶ 다음 줄:")
    for line in _next_lines(doc_type, st, fails):
        pr(f"     {line}")
    return fails


def regate(doc_type, st):
    """**관문을 지금 코드로 다시 돈다** — 저장된 판정을 믿지 않는다 (B60 ①).

    실측 둘째: B59 이전에 만든 어댑터에 `status`가 「판정 줄이 남아 있지 않다」며
    **생성부터 다시 하라고 했다.** 어댑터·표본·패키지가 전부 디스크에 있는데 다시
    만들라고 한 것이다 — 저장된 `harness_out`이 태그 없는 옛 판이었고 폴백이 막다른
    길이었다. 그 폴백 문면은 없앴다: 판정 줄이 없으면 그 자리에서 돈다.

    저장값을 믿지 않는 근거 셋:
    ① **옛 `state.json`이 막다른 길이 된다** — 판정 줄의 문면은 바뀐다(B59가 태그를 붙였다).
    ② **관문이 넓어지면 옛 PASS는 무효다** — ①~④단 PASS로 ①~⑤단 관문을 지난 셈 치면
       안 된다. `confirm`은 **지금 코드의 관문**을 지나야 한다.
    ③ **코드 폴더를 나눠 쓴다** — 어느 판으로 돌았는지는 저장값이 말하지 않는다.
       다시 돌면 첫 줄 `[관문] ROOT=… git …`이 지금 것을 찍는다.

    비용은 표본 파싱 수 초, LLM 0이다. 재생성·문답은 타지 않는다(`fix=False`).
    저장된 `harness_out`은 이력이고 새 실행이 덮는다.
    """
    pkg_path = REVIEW / doc_type / "input_package.json"
    pkg = json.loads(pkg_path.read_text(encoding="utf-8")) if pkg_path.exists() else None
    st["machine_gate"] = machine_gate(doc_type, st, st["samples"], pkg, fix=False)
    _save_state(doc_type, st)
    return st["machine_gate"]


def _next_lines(doc_type, st, fails):
    """칠 수 있는 **완성된 명령** 목록 — 산문은 고정 어댑터라 재생성이 없다(B265 — 코드 생성 고리 지움)."""
    out = []
    if st.get("use_basic"):
        out.append("고정 어댑터다 — 이 FAIL은 코드 반입의 결함이다: 위 태그와 함께 허브로")
    else:
        out.append(f"python -m cli.register generate {doc_type} {st.get('layer', '<층>')} "
                   f"{' '.join(str(x) for x in st.get('samples') or []) or '<표본...>'}   (표는 등록 한 흐름으로 다시)")
    out.append(f"python -m cli.register status {doc_type}"
               "   (이 블록을 다시 본다)")
    return out


def _finish_generate(doc_type, st, samples, pkg=None):
    """생성의 끝 — **기계 관문을 세우고 그 사실을 화면이 말한다** (M9 개정 · B50).

    통과하지 못하면 산출은 `review/`에 남되 **뷰로 넘어가지 않는다**.
    """
    st["machine_gate"] = machine_gate(doc_type, st, samples, pkg)
    _save_state(doc_type, st)
    if st["machine_gate"] == "PASS":
        print("   기계 관문 PASS — **뷰까지 여기서 만든다**(B58 ⑤)")
        # **뷰를 만드는 함수는 하나다** — `view.cmd_review`를 그대로 부른다 · 생성에서는 LLM을 켜지 않는다
        rc = view.cmd_review(doc_type, llm_coord=False, extract=False)
        if rc:                                     # 뷰 판정 FAIL — confirm 안내 0 · 고칠 다음 줄만 (B220 ④)
            print("\n   뷰 판정 FAIL — 확정은 막힌다")
            gate_block(doc_type, _state(doc_type) or st)
            return rc
        print(f"\n   뷰 요약 — 뷰 판정 PASS · 뷰 {paths.show(REVIEW / doc_type / 'view.html')}")
        by = _screen.answer("   등록을 확정한다 — 승인자 이름 (Enter = 건너뜀) > ", "text", eof=None,          # 확정까지 그 자리에서(B259 ④)
                            need=_screen.need("register.gate_more", "승인자", doc_type=doc_type)) if _screen.interactive() else None
        if by:
            from cli.register import confirm as confirm_mod
            return confirm_mod.cmd_confirm(doc_type, by, fresh=True)
        print(f"\n   ▶ 다음 한 줄이면 끝난다 — 뷰를 보고 승인한다:\n       python -m cli.register confirm {doc_type} --by <승인자>")
        print(f"   추출 리허설 · 좌표 LLM 보조는: python -m cli.register review {doc_type}")
        return rc
    print(f"   기계 관문 FAIL — **뷰를 만들지 않았다.** 산출은 "
          f"{paths.show(REVIEW / doc_type)}에 남겼다\n")
    gate_block(doc_type, st)
    return 1



def _round_event(doc_type, st, out, verdict, fix):
    """관문 한 바퀴의 판정 이벤트 `gate_round`(B255 — json 통로일 때만 · 화면 줄은 그대로) — 판정을 그대로 돌려준다."""
    _screen._chan.event("gate_round", doc_type=doc_type, 판=st.get("revision", 0), PASS=out.count("[PASS]"),
                        FAIL=out.count("[FAIL]"), codes=[c for c, _l, _d in fail_lines(out)], verdict=verdict,
                        다음="끝" if verdict == "PASS" or not fix else "고침(자동 재생성 · 사람 물음 · 끝 중 하나 — 다음 줄들)")
    return verdict


def machine_gate(doc_type, st, samples, pkg=None, *, fix=True):
    """**생성 안의 기계 관문** — 통과분만 뷰로 넘긴다 (문서 1 M9 개정 · B50) · 판정만 낸다(B265 — 재생성 · 문답 고리 지움).

    `fix`는 옛 호출부의 자리다 — 고치는 길이 없으니 갈래도 없다(산문은 고정 어댑터 · 표는 등록 한 흐름).
    """
    from cli.register import samples as samples_mod
    _roles = samples_mod.sample_roles(doc_type, st, samples)
    ok, out = harness(draft_mod._at(st["adapter"]), draft_mod._at(st["schema"]), samples,
                      package=REVIEW / doc_type / "input_package.json", doc_type=doc_type, roles_map=_roles)
    ok, out = samples_mod.sheet_check(st, _roles, ok, out)       # G4S — 여러 시트 표본의 표 시트 이름 (B214 ④)
    print(f"   기계 관문(하네스): {'PASS' if ok else 'FAIL'} — "
          f"{out.count('[PASS]')} PASS / {out.count('[FAIL]')} FAIL")
    for _w in (ln for ln in out.splitlines() if "제목 행으로 보인다" in ln):     # 경고 — FAIL 아님 (B215 ①)
        print(f"   {_w.strip()}")
    _sb = split_block(out)                                       # 분할은 관문 결과 줄 다음이다 (B68 ②)
    if _sb:
        print(_sb)
    st["harness_out"] = out
    return _round_event(doc_type, st, out, "PASS" if ok else "FAIL", False)
