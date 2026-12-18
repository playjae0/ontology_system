# -*- coding: utf-8 -*-
"""칸 1.5 — 실행 하네스 — 대응표(표 · B265) · 고정 어댑터(산문)와 매칭 스키마를 **실제로 돌려** 검증한다.

새 성공 판정(사용자 확정, 2026-08-01):
  "LLM이 코드 안에서 도는가"가 아니라
  "LLM이 내놓은 schema/adapter를 넣었을 때 파이프라인이 실제로 도는가"

검사 4단(코드 검사 — 문법 · 순수성 · 지문 · 조각 자기완결 — 는 B265에서 지웠다: 표는 공용 읽기 한 벌 · 산문은 고정 어댑터)
  ① 로드            — 대응표 읽음 · 어댑터 import
  ③ extract 실행    — 조각 산출 · 스키마 밖 키 · 값 꼴
  ④ 스키마 정합     — 스키마 fields ↔ 조각 필드 대조 + role 루프 드라이런
                     (fields의 정답은 payload_kind가 정한다 — prose는 `{}`가 정답, D-31)
  ⑤ 파서 전 구간    — `parser.pipeline.parse`를 그대로 돌린다 (B58 ②)

**⑤가 있는 이유** — ①~④는 `extract`까지만 봤다. 그 뒤의 normalizer·tagger·envelope·
validator는 검수 화면에서 처음 돌았고, 거기서 깨지면 **사내가 기계 오류를 자연어로
통역해 되돌려야** 했다(C27: 사내는 코딩하지 않는다). 관문이 파서 전 구간을 돌면
**검수에서 기계 오류가 날 자리가 없다** — 남으면 그것이 결함이다.

⑤는 **LLM을 부르지 않는다.** 세 지점(④이미지 요약·⑦구조 지도·⑨좌표 태깅)을 주입 없이
돌려 §7.1 무LLM 대체 경로로 보낸다 — 좌표는 닫힌 목록 정확 일치만, 이미지 요약은
고정 문자열이다. **비용 관문은 검수에 그대로 남는다**: 여기서 표본마다 몇천 회를
부르면 관문이 관문이 아니라 청구서가 된다.

사용: python run_adapter.py <adapter.py> <schema.json> <문서.xlsx> [문서2.xlsx ...]
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

# 레포 루트를 import 경로에 넣는다 — 이 파일은 kit/ 에 있으므로 부모가 루트다.
# (구판의 절대경로 sys.path 하드코딩을 대체 — 08-07 13회차 판정)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from parser.reader import read
from parser import normalizer as normalizer_mod, preflight as preflight_mod

from gate_screen import LINE_RE, SPLIT_MARK, show, _where   # 화면 규격은 저기가 정본이다
import gate_screen
import gate_tables as tables
from gate_tables import (BLOCKS_PATH, G39, ROLES, STRUCT_ONLY, load_blocks,  # noqa: F401
                         structural_fields)
from gate_checks import (check_coord_pairs, check_scalar_values, check_form_attach, check_schema, check_shapes,  # noqa: F401
                         check_vocab, payload_kind_of)

# ---------------------------------------------------------------- ① 로드
def load_adapter(path):
    if str(path).endswith(".json"):                # 표 대응표(B265) — 읽기 코드는 공용 한 벌 · 코드 검사는 없다
        from parser import table_read
        print("\n① 대응표 로드")
        try:
            mod = table_read.load(path)
        except Exception as e:
            show("G15  읽음 (대응표 · 어댑터 import)", False, f"{type(e).__name__}: {e}")
            return None
        show("G15  읽음 (대응표 · 어댑터 import)", True)
        return mod
    print("\n① adapter 로드")
    spec = importlib.util.spec_from_file_location("gen_adapter", path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:
        show("G15  읽음 (대응표 · 어댑터 import)", False, f"{type(e).__name__}: {e}")
        return None
    show("G15  읽음 (대응표 · 어댑터 import)", True)
    A = getattr(mod, "ADAPTER", None)
    if isinstance(A, dict) and isinstance(A.get("expects"), dict):
        preflight_mod.fill_data_start(A["expects"])                # 범위 헤더면 데이터 첫 행 = 끝 + 1 (B215 ①)
    show("G16  ADAPTER 선언 존재", isinstance(A, dict))
    if isinstance(A, dict):
        show("G17  필수 키 4종 (doc_type·adapter_version·payload_kind·expects)",
             {"doc_type", "adapter_version", "payload_kind", "expects"} <= set(A))
        show("G18  payload_kind가 닫힌 2값", A.get("payload_kind") in ("table", "prose"),
             str(A.get("payload_kind")))
    show("G19  extract 함수 존재", callable(getattr(mod, "extract", None)))
    return mod


# ---------------------------------------------------------------- ③ extract
def check_output_keys(schema, pieces, label):
    """**어댑터가 내는 키 ⊆ 스키마 `fields` ∪ 구조 필드** (B72 ① · 템플릿 규약 7).

    이 검사가 없어서 사내 첫 실인입이 「스키마에 없는 필드 'meta'」를 **행마다**
    찍었다 — 어댑터가 meta 열들을 딕셔너리 하나로 묶어 냈고 스키마에는 그 키가
    없었다. 규약 7이 문면으로만 있고 **기계가 재지 않았다**: 등록이 통과시킨 것을
    인입이 큐로 받는다(사람이 판정할 것도 아닌데).

    **문면이 답을 담는다**(AUTO_FIX) — 빠진 이름과 무엇을 하라는지를 함께 낸다.
    반대(선언됐는데 한 번도 안 나오는 필드)는 **경고**다: optional일 수 있고,
    표본에 그 열이 비었을 수도 있다 — 막을 근거가 못 된다.
    """
    if not pieces:
        return True
    fields, _blk = load_blocks(schema)
    known = set(fields) | structural_fields()
    if not structural_fields():
        return show(G39, False, "core/build/loop.py의 STRUCTURAL을 읽지 못했다 — "
                                "관문 자체 결함(어댑터 잘못이 아니다)")
    out_keys = {k for p in pieces for k in p}
    extra = sorted(out_keys - known)
    never = sorted(k for k in fields if k not in out_keys)
    if never:
        # 판정 줄이 아니다 — 앞 판정의 상세로 붙지 않게 들여쓰지 않는다(B64 ②).
        print(f"[경고] {label}: 스키마에 선언됐지만 어댑터가 한 번도 내지 않은 "
              f"필드 {len(never)}종 — {never[:6]} (표본에 그 열이 비었을 수 있다)")
    return show(G39, not extra,
                (f"{extra} · 열마다 fields에 role을 선언하라(meta면 role: meta) · "
                 f"딕셔너리로 묶지 마라 — 지금 스키마의 키: "
                 f"{sorted(fields)[:8]}") if extra else "")


def exc_where(e, mod=None):
    """예외 문면에 **어느 줄에서 죽었는지**를 싣는다 (B76 ④ⓓ).

    사내 실측 열여섯째의 화면은 `TypeError: argument of type 'NoneType' is not
    iterable` 한 줄이었다 — 사람이 원인을 짚을 수 없었고(M9 「실패는 문면이 답을
    담는다」), 허브가 traceback을 재현해서야 자리가 나왔다.

    두 자리를 낸다: **어댑터 파일 안의 마지막 프레임**(사람이 고칠 자리)과
    **traceback의 마지막 프레임**(실제로 죽은 자리 — 공용 코어일 수 있다).
    둘이 같으면 한 번만 적는다.
    """
    import linecache
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    head = f"{type(e).__name__}: {e}"
    if not tb:
        return head
    src = getattr(mod, "__file__", None)
    picks = []
    if src:
        own = [f for f in tb if Path(f.filename).name == Path(src).name]
        if own:
            picks.append(("어댑터", own[-1]))
    if not picks or tb[-1] is not picks[0][1]:
        picks.append(("마지막", tb[-1]))

    def one(tag, fr):
        line = (fr.line or linecache.getline(fr.filename, fr.lineno) or "").strip()
        return f"{tag} {Path(fr.filename).name}:{fr.lineno}" + (f" `{line[:70]}`" if line else "")

    seen, out = set(), []
    for tag, fr in picks:
        k = (fr.filename, fr.lineno)
        if k in seen:
            continue
        seen.add(k)
        out.append(one(tag, fr))
    return head + " — " + " · ".join(out)


def run_extract(mod, raw, label, schema=None):
    print(f"\n③ extract 실행 — {label}")
    try:
        pieces = mod.extract(raw)
    except Exception as e:
        # **어디서 죽었는지를 문면이 말한다**(B76 ④ⓓ) — 예외명만으로는 고칠 자리를
        # 짚을 수 없다(사내 실측 열여섯째: G31 한 줄에 파일도 줄도 없었다).
        show("G31  예외 없이 실행", False, exc_where(e, mod))
        return None
    show("G31  예외 없이 실행", True)
    # **판정이 먼저고 조기 반환이 나중이다.** 구판은 0건일 때 이 줄에 닿기 전에
    # 돌아가서, **아무것도 추출하지 못한 어댑터가 PASS로 통과했다**(실측 — B50에서
    # 「조각 0건」 갈래를 시험하다 드러났다). 검사를 건너뛰는 조기 반환은 그 검사를
    # 없앤 것과 같다.
    show(f"G33  조각 {len(pieces)}건 산출 (0건 아님)", len(pieces) > 0)
    if not pieces:
        return pieces
    locs = [p.get("source_locator") for p in pieces]
    show("G34  전 조각에 source_locator 존재", all(locs))
    show("G35  source_locator가 문서 내 유일 (§5 규약 1)", len(set(locs)) == len(locs),
         f"중복 {len(locs) - len(set(locs))}건")
    pk = mod.ADAPTER["payload_kind"]
    if schema is not None and pk == "table":
        # **table 한정**(규약 7) — prose 조각의 키는 계약 고정 4종이라 대상이 아니다.
        check_output_keys(schema, pieces, label)
        check_scalar_values(schema, pieces, "③ extract")       # G4M (B211 ③)
    return pieces


def roles_of(doc):
    """표본의 시트 역할 — 건네받은 표에서 **절대 경로**로 찾는다 (B86 ⑤). 없으면 None."""
    return (tables.SHEET_ROLES or {}).get(str(Path(doc).resolve()))


def apply_roles(raw, doc, label, table=False):
    """③④도 ⑤와 **같은 시트**를 본다 (B89 ②) — `skip` 시트는 어댑터에 건네지 않는다.

    구판은 역할을 ⑤에만 건넸다 — 운영이 읽지 않는 시트가 ③④를 FAIL시켜 등록을 막았다.
    빼는 규칙은 `parser.pipeline`의 것이다(재구현하지 않는다 — 두 벌이면 관문과 운영이 갈린다).
    """
    roles = roles_of(doc)
    if not roles:
        return raw, None
    from parser import pipeline as parser_pipeline      # 지연 import — 역할 표가 있을 때만
    kept = parser_pipeline.drop_skipped(raw, roles, table)         # 표는 읽음 시트 하나 (B214 ④)
    gone = len(raw.get("sheets") or []) - len(kept.get("sheets") or [])
    print(f"\n   시트 역할 적용 — {label}: skip {gone}장 뺐다 (⑤와 같은 표)")
    return kept, roles


# ------------------------------------------------- ⑤ 파서 전 구간 (B58 ②)
# **LLM 지점 3종은 주입하지 않는다** — 이름을 여기 적어 두는 이유는, 나중에 누가
# 「관문에서도 실호출로 봐야 정확하다」며 하나를 꽂으면 관문이 청구서가 되기
# 때문이다. 안 부르는 것이 규격이고, 그 사실을 아래 어서션이 매번 확인한다.
NO_LLM_POINTS = ("summarize", "pick_coord", "map_structure")


def run_pipeline(mod, schema, doc, label):
    """⑤ — `parser.pipeline.parse`를 **그대로** 돌린다. 재구현하지 않는다.

    범위가 ③(extract)에서 여기까지 넓어진 것이 B58 ②다. 관문이 보지 않던
    normalizer·tagger·envelope·validator가 이제 관문 안에서 돈다.

    `doc_id`는 **관문 전용 이름**을 쓴다 — 운영 `doc_id`를 그대로 쓰면 관문이 그
    문서의 구조 지도 보존(`<상태>/work/struct_maps/`)을 덮어써, 아직 등록도 안 된
    어댑터의 산출이 운영 인입의 chunk_id를 흔든다. 관문이 남긴 자리는 관문이 치운다.
    """
    import tempfile
    from parser import pipeline as parser_pipeline      # 지연 import — ①~④는 필요 없다
    from parser import struct_map, tagger

    print(f"\n⑤ 파서 전 구간(pipeline.parse) — {label}")
    doc_id = "_gate_" + re.sub(r"[^0-9A-Za-z_]+", "_", f'{schema.get("doc_type")}_{Path(doc).stem}')
    # 좌표 층은 **건네받은 이름**이 먼저다(B85 ②) — 스키마의 층은 문서의 층이고,
    # 좌표는 골격 층의 닫힌 목록을 본다. 둘이 다른 층일 수 있다.
    layer = tables.COORD_LAYER or schema.get("layer")
    # **닫힌 목록은 건네받은 파일에서 읽는다**(B86 ②) — 킷은 subprocess라 파서의
    # 자리 주입이 안 걸린다. 받지 못하면 좌표 대조를 생략하고 **그렇게 말한다**.
    if tables.CLOSED_LIST:
        # 등록 골격 목록 함수 하나(B100 ②) — 좌표 태깅은 그 중 좌표 몫만
        nodes = (tagger.coord_share(tagger.registration_list(
            schema.get("layer"), layer, path=tables.CLOSED_LIST)) if layer else [])
    else:
        nodes = []
        print("   골격 닫힌 목록 없음 — 좌표 대조 생략 (등록 흐름은 --closed-list로 건넨다)")
    try:
        # **구조 지도 보존은 관문 임시 폴더다**(B86 ②) — 관문 산출은 관문이 치운다.
        # 코드 폴더에도 운영 보존 자리(`<상태>/work/struct_maps/`)에도 쓰지 않는다.
        with tempfile.TemporaryDirectory(prefix="gate_struct_") as _td:
            struct_map.use_dir(lambda: _td)
            try:
                res = parser_pipeline.parse(
                    mod, doc_id, doc, layer=layer, closed_list=nodes,
                    sheet_roles=roles_of(doc))
            finally:
                struct_map.use_dir(None)
    except Exception as e:
        show("G51  파서 전 구간이 예외 없이 완주 (normalizer·tagger·envelope·validator)",
             False, f"{type(e).__name__}: {e}")
        return None

    show("G51  파서 전 구간이 예외 없이 완주 (normalizer·tagger·envelope·validator)", True)
    up = normalizer_mod.coord_up_line(((res.report or {}).get("normalizer") or {}).get("coord_up"))
    if up:
        print(f"      [보고] {up}")                             # 상위로 붙는 것은 조용하지 않게 (B217 ②)
    fails = {f["kind"] for f in res.failures}
    # **구조 미확정은 표시이지 실패가 아니다**(D-5) — 문서는 들어가고 큐가 뜬다.
    # 관문이 이것으로 막으면 지도 폴백을 쓰는 문서는 영영 등록되지 못한다.
    blocking = sorted(fails - {"hierarchy_unresolved"})
    # **결함 원문을 판정 줄에 싣는다**(B59 ②) — 구판은 종류 이름(`['adapter_mismatch']`)만
    # 실었고 사유·상세는 **`[FAIL]`이 아닌 줄**에 찍혀, 문답에 넘어가는 context에
    # 들어가지 않았다. 문답 LLM이 보는 것은 `[FAIL]` 줄뿐이라 「무엇이 어긋났나」를
    # 모른 채 통역해야 했고, 그 통역을 사람에게 떠넘기는 것이 C27 위반이다.
    _why = "; ".join(
        f"[{f['kind']}] {f['reason']}"
        + (f" {json.dumps(f['detail'], ensure_ascii=False, default=str)[:200]}" if f.get("detail") else "")
        for f in res.failures if f["kind"] in blocking)
    show("G52  계약 self-check 통과 — validator 결함 0 (뷰 확인에서 날 기계 오류가 여기서 난다)",
         res.ok and not blocking, _why or (str(blocking) if blocking else ""))
    for f in res.failures:
        print(f"      [{f['kind']}] {f['reason']}")
        if f.get("detail"):
            print(f"        {json.dumps(f['detail'], ensure_ascii=False, default=str)[:240]}")
    if res.ok:
        env = res.envelope or {}
        show("G53  봉투 3층이 섰다 (header·payload·evidence 또는 그 계약 자리)",
             isinstance(env, dict) and bool(env), f'키 {sorted(env)[:6]}')
        # **좌표 쌍**(B105 ② · G4I) — 태깅이 끝난 조각으로(운영 좌표 단계 · 구축과 같은 판정)
        check_coord_pairs(schema, env.get("records") or env.get("chunks") or [], nodes)
        if env.get("records") is not None:
            check_scalar_values(schema, env["records"], "⑤ 파서 전 구간")   # G4M (B211 ③)
        if tables.RECORDS_OUT and env.get("records") is not None:
            # G4L(B166 ①)의 재료 — 문서 하나 한 줄(봉투 맥락 · 레코드) · 세는 것은 등록 흐름이다(구축의 노드 열쇠) ·
            # 문서는 표본 경로로 가른다(다른 폴더의 같은 이름 표본이 한 문서로 섞이지 않게)
            with open(tables.RECORDS_OUT, "a", encoding="utf-8") as _fo:
                _fo.write(json.dumps({"doc": str(Path(doc).resolve()), "env": {"context": env.get("context"),
                                      "records": env["records"]}}, ensure_ascii=False, default=str) + "\n")
        rep = res.report or {}
        co = rep.get("coords") or {}
        # 좌표 목록 밖 이름은 **인입 소관**(orphan_anchor)이라 관문의 실패가 아니다 —
        # 세어서 보이기만 한다. 여기서 막으면 골격에 아직 없는 신설 공정을 담은
        # 문서가 어댑터 결함으로 오인된다.
        print(f"      조각 {rep.get('pieces')}건 · 좌표 보고 {json.dumps(co, ensure_ascii=False)[:200]}")
        sp = rep.get("split") or {}
        if sp:
            # **화면을 가진 쪽이 그대로 읽는다**(B68 ② — 새 계산 0). 구판은 240자로
            # 자른 사람용 한 줄뿐이라, 등록 화면이 분할을 말하려면 같은 계산을 다시
            # 해야 했다. 관문은 이미 `pipeline.parse`를 돌렸고 그 산출이 여기 있다.
            # **행 머리에 공백을 두지 않는다** — 들여쓴 줄은 앞 판정 줄의 상세로
            # 붙는 규약이라(B64 ②) 이 줄이 FAIL 상세를 오염시킨다.
            print(SPLIT_MARK + json.dumps(
                {"doc": Path(doc).name,
                 "split": {k: v for k, v in sp.items() if k != "레벨_선택"},
                 "picks": sp.get("레벨_선택") or []}, ensure_ascii=False))
    # **LLM 0** — 주입이 하나도 없었고 게이트웨이 모듈은 적재조차 되지 않았다.
    # 문자열이 아니라 **적재된 모듈**을 본다: 「부르지 않는다」는 주석은 아무것도
    # 막지 않는다(이 레포가 겪은 실사고 그대로).
    show("G54  관문이 LLM을 부르지 않는다 — core.llm 미적재 · 지점 3종 주입 0",
         "core.llm" not in sys.modules and not (set(sys.modules) & {"openai", "anthropic"}),
         str(sorted(m for m in sys.modules if m.startswith("core"))))
    return res


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    _argv = sys.argv[1:]
    if tables.PKG_FLAG in _argv:
        _i = _argv.index(tables.PKG_FLAG)
        tables.PACKAGE = _argv[_i + 1] if _i + 1 < len(_argv) else None
        del _argv[_i:_i + 2]
    if tables.LAYERS_FLAG in _argv:
        _i = _argv.index(tables.LAYERS_FLAG)
        tables.LAYERS_DIR = _argv[_i + 1] if _i + 1 < len(_argv) else None
        del _argv[_i:_i + 2]
    if tables.COORD_FLAG in _argv:                 # 좌표 층의 이름 (B85 ②)
        _i = _argv.index(tables.COORD_FLAG)
        tables.COORD_LAYER = _argv[_i + 1] if _i + 1 < len(_argv) else None
        del _argv[_i:_i + 2]
    if tables.COORD_CAT_FLAG in _argv:             # 좌표 카테고리 — anchor 생략의 기본 (B164 ②)
        _i = _argv.index(tables.COORD_CAT_FLAG)
        tables.COORD_CATEGORY = _argv[_i + 1] if _i + 1 < len(_argv) else None
        del _argv[_i:_i + 2]
    if tables.RECORDS_FLAG in _argv:               # ⑤단 레코드를 내려쓸 자리 (B166 ① — G4L은 등록 흐름이 잰다)
        _i = _argv.index(tables.RECORDS_FLAG)
        tables.RECORDS_OUT = _argv[_i + 1] if _i + 1 < len(_argv) else None
        del _argv[_i:_i + 2]
    if tables.CLOSED_FLAG in _argv:               # 골격 닫힌 목록 파일 (B86 ②)
        _i = _argv.index(tables.CLOSED_FLAG)
        tables.CLOSED_LIST = _argv[_i + 1] if _i + 1 < len(_argv) else None
        del _argv[_i:_i + 2]
    if tables.KNOBS_FLAG in _argv:                 # 사내 손잡이 파일 (B91 ⑤)
        _i = _argv.index(tables.KNOBS_FLAG)
        tables.KNOBS_PATH = _argv[_i + 1] if _i + 1 < len(_argv) else None
        del _argv[_i:_i + 2]
        if tables.KNOBS_PATH:
            # 검증은 운영 쪽(core/state/knobs.py)이 이미 했다 — 여기는 파서 몫만 넣는다
            from parser import tuning as _tuning
            _kv = json.loads(Path(tables.KNOBS_PATH).read_text(encoding="utf-8"))
            _tuning.apply({k: v for k, v in _kv.items() if k in _tuning.TARGETS})
    if tables.SHEET_ROLES_FLAG in _argv:           # 표본의 시트 역할 표 (B86 ⑤)
        _i = _argv.index(tables.SHEET_ROLES_FLAG)
        _f = _argv[_i + 1] if _i + 1 < len(_argv) else None
        tables.SHEET_ROLES = json.loads(Path(_f).read_text(encoding="utf-8")) if _f else None
        del _argv[_i:_i + 2]
    adapter_path, schema_path, *docs = _argv
    print(_where())
    print("=" * 66)
    print(f"실행 하네스 — {adapter_path}  +  {schema_path}")
    print("=" * 66)
    mod = load_adapter(adapter_path)
    schema = json.load(open(schema_path, encoding="utf-8"))
    if mod is None:
        sys.exit(1)
    show("G01  adapter.doc_type == schema.doc_type",
         mod.ADAPTER.get("doc_type") == schema.get("doc_type"),
         f'{mod.ADAPTER.get("doc_type")} / {schema.get("doc_type")}')
    # **형이 틀린 산출은 사람에게 올라가지 않는다**(B76 ①) — 표본보다 먼저 본다.
    check_shapes(schema, mod)
    tables.MAP = str(adapter_path).endswith(".json")      # 대응표 — 양식마다 읽는 필드가 다르다(B265)
    if tables.MAP:
        check_form_attach(schema, mod)                   # G4P — 이 양식 기준 부착 · 관계 (B220 ⑤)
    for d in docs:
        label = d.split("/")[-1]
        raw, roles = apply_roles(read(d), d, label, mod.ADAPTER.get("payload_kind") == "table")
        pieces = run_extract(mod, raw, label, schema)
        if roles:
            from parser import pipeline as parser_pipeline
            parser_pipeline.mark_roles(pieces or [], roles)      # `ref` 표시 — ⑤와 같은 조각
        check_schema(schema, pieces, label, payload_kind_of(schema, mod))
        if pieces:
            print(f"\n      [조각 1 표본] {json.dumps(pieces[0], ensure_ascii=False, default=str)[:300]}")
        run_pipeline(mod, schema, d, label)          # ⑤ 파서 전 구간 (B58 ②)
    print("\n" + "=" * 66)
    print("실행 하네스 결과:", "PASS — 산출물이 파이프라인에서 동작함" if gate_screen.ok_all
          else "FAIL — 위 항목 확인 필요")
    sys.exit(0 if gate_screen.ok_all else 1)
