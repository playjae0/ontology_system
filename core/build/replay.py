# -*- coding: utf-8 -*-
"""칸 3.4 — **판정 재생** — 남긴 판정 대장으로 LLM 판정을 다시 부르지 않는다 (B106 ② · 사용자 결정 2026-10-07
「다시 다 LLM 판정하지 말고」).

값 판정의 순서: 골격 · 사전 → **재생** → (지금의) 좁히기 + LLM. 재료는 그 문서의 **지난 판정 대장**
(`work/ingest_log/<doc>.json` — fresh 기본이 남긴다)이고 문서 실행 시작에 한 번 읽는다(새 대장이 끝에
덮기 전에 · `begin`). 재생으로 붙은 행도 새 대장에 다시 적혀 다음 재구축의 재료가 된다(경로 `replay`).

**키** = (위치 `locator` · 열 `field` · 표기 · 부모 좌표(이름 규칙의 부모 canonical) · 층 · 카테고리) — 문서는
대장이 문서 하나의 것이라 키 밖에서 갈린다. 부모 좌표는 **이름 규칙이 canonical에 싣는 것**이라 「대장 행의
canonical(조회 키) = 지금 조립한 조회 키」로 잰다(스코프 카테고리면 부모가 다르면 키가 다르다 · 아니면 부모가
이름에 없다) — 그래서 이 열들이 없던 대장(B106 전)도 재료가 된다. 새 대장 행은 `category`·`scope`를 적는다. **재생은 판정 결과만 바꿔 끼운다** — 그 뒤(노드 생성 · 사전
등록 · 큐 · 대장 · 엣지)는 지금 코드 그대로다(`Builder.resolve_entity`의 한 자리 — 표 · 산문 · 렌즈가 다 지난다).

  · `match` → 그 행이 붙었던 노드(`target` canonical)가 지금 살아 있으면 그 노드(LLM 0 · 별칭 출처는 그때 경로대로)
  · `new` → 지금처럼 새 노드(LLM 0 — 같은 canonical이 이미 있으면 사전 단에서 이미 붙었다)
  · `uncertain` → 지금처럼 불확실(새 노드 + 큐 — LLM 0 · 가장 가까운 후보는 이름으로 다시 찾는다) · **다시 본 기록(`judge2`)이
    없으면 묶음 판정이 원문과 함께 한 번 더**(B127 ① · B257 ① — 불확실은 내린 판정이 아니다 · 매칭이면 그 노드 · 기록이 남아 다음은 LLM 0)
  · 그 밖(골격 밖 · 보류)은 재생하지 않는다 — 코드가 다시 판정한다
  · **후보 0으로 끝난 새 노드**(경로 `none`)도 재생하지 않는다(B142) — 부른 판정이 없어 아낄 것이 없고, 관문(공정 줄기 ·
    경로 호환)이 넓어지면 그때 없던 후보가 선다 · 세지도 적지도 않는다

재료는 개체 행(`entity`)과 **소속 대상 행**(`belongs` — 산문 개체의 `belongs_to`가 골격 · 버퍼 · 사전에 없어 새로
해소한 판정 · 열 `소속`)이다. 재생하지 않는 경우(→ 지금처럼 판정): 키가 대장에 없다(대장 행이 없는 판정 —
재시도가 붙인 값은 B107 ③부터 재시도가 그 행을 갈아 끼운다 · `by: "retry"`) · 대상 canonical이 없다(골격 이름·부모가 바뀌었다 등) ·
끔(`--no-replay` — 문서 하나 또는 재구축 전부) · **근거 바뀜**(B167 ② — 판정에 오른 값의 근거 지문(`basis` — 그때의 후보 이름 ·
판정 지시문 판 · 임계)이 지금 다시 센 것과 다르다 · 지문 없는 옛 행은 지금처럼 재생한다). 수는 문서마다(`DOC` — 판정 끝 줄)와 실행 누계(`STATS` —
재구축 보고)가 센다. **처음 인입**(그 문서의 지난 대장도 중간 저장도 없다 — B165)은 재생 대상이 아니라 세지도 행에 적지도 않는다 —
재구축 · `--no-replay` 실행은 대장 없는 문서의 판정도 「키 없음」으로 센다(그 수가 재구축의 판정 비용이다 · `COUNT_ALL`).
"""
from __future__ import annotations

from core.state.ids import norm
from core.state.status import is_live

#: 재생을 끈 사유(`--no-replay` → "끔") — None이면 켜져 있다
OFF = None
#: 이 실행이 재생을 **센다** — 재구축 · `--no-replay`가 켠다(`reset`). 꺼져 있으면 지난 대장이 없는 문서(처음 인입)는
#: 재생도 재판정도 세지 않는다(재생이 해당 없다 — 판정 끝 줄도 없다). 켜져 있으면 대장 없는 문서의 판정도 「키 없음」이다
COUNT_ALL = False
#: 지금 문서가 재생 대상인가 — `begin`이 정한다(지난 대장이 있거나 `COUNT_ALL`)
LIVE = False

_ZERO = {"재생": 0, "재판정": 0, "키 없음": 0, "대상 없음": 0, "끔": 0, "근거 바뀜": 0, "불확실": 0, "2차": 0, "2차 바뀜": 0}
#: 실행 누계 — 재구축 보고 · 문서마다는 `DOC`
STATS = dict(_ZERO)
DOC = dict(_ZERO)
#: 이번 문서의 재료 — `{키: 대장 행}`
TABLE = {}
#: 이번 문서의 중간 저장(B165 ③) — `{"행": n}`(재료로 씀) · `{"버림": n}`(원본이 바뀌어 쓰지 않음) · 없으면 빈 dict
PARTIAL = {}

REPLAYABLE = ("match", "new", "uncertain")
#: 재료가 되는 대장 행의 역할 — 개체 값 · 소속 대상(`core/build/belongs.FIELD` 열) · 제목 개체(B115 ② — 위치 = 제목 경로)
ROLES = ("entity", "belongs", "heading")


def reset(off=None):
    """실행 누계를 비우고 켜고 끈다 — 재구축 · `--no-replay` · 시험이 부른다(이 실행은 대장 없는 문서도 센다)."""
    global OFF, COUNT_ALL
    OFF, COUNT_ALL = off, True
    STATS.update(_ZERO)
    DOC.update(_ZERO)


def key(locator, field, surface, layer):
    """찾는 열쇠 — 같은 자리 · 같은 열 · 같은 표기 · 같은 home. 카테고리 · 부모 좌표는 행을 고를 때 잰다(`pick`)."""
    return (str(locator), str(field), norm(surface or ""), layer)


def begin(doc_id, doc_hash=None):
    """문서 실행 시작 — 그 문서의 지난 대장을 재료로 읽는다(새 대장이 덮기 전). 돌려주는 것은 재료 수.

    **멈춘 실행의 중간 저장**(B165 ③ — `ledger.read_partial`)도 재료다 — 지난 확정 대장보다 새 판이라 앞에 둔다 · 처음
    인입이어도 중간 저장이 있으면 재생 대상 · 문서 해시가 지금 원본과 다르면 버린다(`PARTIAL` — 화면 한 줄의 재료)."""
    from core.build import ledger
    from core.llm import gateway
    global LIVE
    DOC.update(_ZERO)
    TABLE.clear()
    PARTIAL.clear()
    _JUDGE["판"] = gateway.prompt_version("judge")     # 근거 지문의 지시문 판 — 문서마다 한 번 읽는다(B167 ②)
    data = ledger.read(doc_id)
    part = ledger.read_partial(doc_id)
    if part is not None and doc_hash is not None and part.get("doc_hash") != doc_hash:
        PARTIAL["버림"] = len(part.get("rows") or [])
        part = None
    elif part is not None:
        PARTIAL["행"] = len(part.get("rows") or [])
    LIVE = data is not None or part is not None or COUNT_ALL
    # **연결 보강의 지난 행**(B115 ④) — 보강은 빌드 말미(`finalize`)에 돌아 그때는 새 대장이 이미 덮었다 · 여기서 잡아 둔다
    from core.build import reinforce
    reinforce.PRIOR[doc_id] = [r for r in (data or {}).get("rows") or [] if r.get("role") == reinforce.ROLE]
    n = 0
    GUESS.clear()
    for r in ((part or {}).get("rows") or []) + ((data or {}).get("rows") or []):
        if r.get("guess") is not None and r.get("answer"):      # 자리 추정의 뜻 판단(B183 — 붙었든 보류든 판단을 지난 행)
            GUESS.setdefault(key(r.get("locator"), r.get("field"), r.get("surface"), r.get("layer")), r)
        if r.get("role") not in ROLES or r.get("verdict") not in REPLAYABLE:
            continue
        TABLE.setdefault(key(r.get("locator"), r.get("field"), r.get("surface"), r.get("layer")), []).append(r)
        n += 1
    return n


#: 근거 지문의 판정 지시문 판 — `begin`이 문서마다 읽는다(값마다 파일을 열지 않는다)
_JUDGE = {}
#: 자리 추정의 뜻 판단 행(B183 — `core/build/place_guess` · 판단을 지난 행만) — 재구축은 대장의 답을 쓴다(LLM 0)
GUESS = {}


def guess_row(at, surface, layer):
    """자리 추정 뜻 판단의 지난 행(B183) — 같은 자리 · 열 · 표기 · home 하나 · 없거나 재생 대상이 아니면 None(쓰면 재생으로 센다)."""
    if not LIVE or OFF or not at:
        return None
    r = GUESS.get(key(at[0], at[1], surface, layer))
    if r is not None:
        _count("재생")
    return r


def basis(surface, pre, cfg):
    """**근거 지문**(B167 ②) — 판정에 오른 값의 근거 해시 하나: 판정이 볼 후보(`pre` = `matcher.gated`의 답 → 좁히기 — 판정의
    `matcher.candidates`와 같은 함수 · LLM 0) · 판정 지시문 판(`3.4_judge`) · 임계. 후보는 **이름**(층 · 카테고리 · canonical)으로
    적는다 — id는 재구축이 새로 발급한다(옛 id는 재구축 뒤 없다 · `_near`의 결). 판정 때와 재생 때 같은 함수가 잰다."""
    import hashlib
    import json
    from core import matcher
    out, pool, scoped = pre
    keep = dict(matcher.LAST_NARROW)
    kept, _how = matcher._narrow(surface, list(pool), matcher.candidate_top_n(), scoped=scoped)
    matcher.LAST_NARROW.clear()
    matcher.LAST_NARROW.update(keep)                  # 좁힌 기록은 판정의 것이다 — 여기서 남기지 않는다
    names = sorted(f"{c.get('layer')}|{c.get('category')}|{norm(c.get('canonical') or '')}" for c in list(out) + kept)
    if "판" not in _JUDGE:
        from core.llm import gateway
        _JUDGE["판"] = gateway.prompt_version("judge")
    raw = json.dumps([names, _JUDGE["판"], matcher.threshold()], ensure_ascii=False)     # 손잡이 값(B181 ⑤ — 같으면 지문 그대로)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _count(what):
    DOC[what] += 1
    STATS[what] += 1
    if what != "재생":
        DOC["재판정"] += 1
        STATS["재판정"] += 1


def _find(b, canonical, category):
    """이름 → 지금 그 home 그래프의 노드 하나(살아 있고 · 그 카테고리(겸 포함) · canonical 같음) · 없거나 여럿이면 None."""
    from core import matcher
    if not canonical:
        return None
    hosts = matcher._hosts(category)
    hit = {nid for nid in b.dict.lookup(canonical)
           if b.g.get(nid) and is_live(b.g.get(nid)) and matcher._is(b.g.get(nid), category, hosts)
           and norm(b.g.get(nid)["canonical"]) == norm(canonical)}
    return next(iter(hit)) if len(hit) == 1 else None


def _near(b, near, category):
    """불확실의 가장 가까운 후보 — 이름으로 지금 id를 다시 찾는다(옛 id는 재구축 뒤 없다)."""
    if not near:
        return None
    out = dict(near, id=_find(b, near.get("canonical"), category))
    out["top"] = [dict(t, id=_find(b, t.get("canonical"), category)) for t in near.get("top") or []]
    return out


def pick(b, at, surface, category, canonical, basis_now=None, quiet=False):
    """재생 판정 — `(결과, 사유)`. 결과는 `(분기, node_id, 점수, 판정 dict)`(`matcher.resolve`와 같은 모양) 또는 None
    (지금처럼 판정) · 사유는 재생하지 못한 까닭(`키 없음` · `대상 없음` · `끔` — 대장 행 `replay`에 남는다).

    `at`은 `(위치, 열)` · `canonical`은 지금 조립한 조회 키(부모 좌표가 들어 있다). 같은 자리 · 같은 표기의 행이
    있는데 부모 좌표가 달라졌으면(골격 이름·부모가 바뀌었다) **대상 없음**이다 — 옛 이름에서 새 이름으로 옮겨
    재생하지 않는다(재판정 — 수가 보인다). 사전이 이미 답한 값에는 부르지 않는다(호출부가 사전 히트를 먼저 본다).
    재생 대상이 아닌 문서(처음 인입 — `LIVE` 거짓)와 자리(`at`) 없는 판정(orphan 재시도 — 그 문서의 표가 아니다)은
    `(None, None)` — 세지도 적지도 않는다. `basis_now`(지금 다시 잰 근거 지문)가 행의 지문과 다르면 **근거 바뀜**(B167 ②) ·
    지문 없는 옛 행은 지금처럼. `quiet`이면 세지 않는다(묶음 판정의 모으기가 미리 본다 — 셈은 구축이 한 번 · B257 ①)."""
    count = (lambda _w: None) if quiet else _count
    if not LIVE or not at:
        return None, None              # 자리 없는 판정(재시도 — B107 ③은 그 판정을 대장에 적는다)은 재생 대상이 아니다
    if OFF:
        return _miss("끔", count)
    rows = [x for x in TABLE.get(key(at[0], at[1], surface, b.layer)) or ()
            if x.get("category") in (None, category)]
    if not rows:
        return _miss("키 없음", count)
    r = next((x for x in rows if norm(x.get("canonical") or "") == norm(canonical or "")), None)
    if r is None:
        return _miss("대상 없음", count)
    if r.get("path") == "none" and r["verdict"] == "new":
        return None, None              # 후보 0으로 끝난 새 노드 — 재생할 판정이 없다(다시 잰다 · 관문이 넓어지면 후보가 선다 · B142)
    if basis_now is not None and r.get("basis") not in (None, basis_now):
        return _miss("근거 바뀜", count)       # 판정과 지금 사이에 후보 · 지시문 판 · 임계가 바뀌었다 — 그 값만 다시 묻는다(B167 ②)
    v = {"path": "replay", "replayed_path": r.get("path"), "candidates_n": 0,
         "confidence": r.get("confidence") or 0.0}
    if r["verdict"] == "match":
        nid = _find(b, r.get("target") or r.get("canonical"), category)
        if nid is None:
            return _miss("대상 없음", count)
        count("재생")
        return ("match", nid, v["confidence"], v), None
    if r.get("judge2"):
        v["second"] = {k: x for k, x in r["judge2"].items() if k != "replay"}   # 2차 기록은 행에 남는다(다음 재생도 LLM 0)
    if r["verdict"] == "uncertain":
        v["nearest"] = _near(b, r.get("nearest"), category)
        v["second_due"] = not r.get("judge2") and r.get("path") not in ("batch+judge", "replay")   # 원문과 함께 본 적 없는 불확실 → 묶음 판정(B257 ①)
        if not quiet:
            DOC["불확실"] += 1
            STATS["불확실"] += 1
    count("재생")
    return (r["verdict"], None, v["confidence"], v), None


def made_here(b, at, surface, canonical):
    """그 자리의 지난 판정이 같다이고 그 대상이 이 문서가 앞서 새로 만든 노드인가(묶음 판정의 모으기는 구축 전이라 대상이 아직
    없다 — 구축이 차례대로 만들면 재생이 붙는다 · B257 ①)."""
    rows = TABLE.get(key(at[0], at[1], surface, b.layer)) if at else None
    t = norm(next((x.get("target") or "" for x in rows or () if x["verdict"] == "match"
                   and norm(x.get("canonical") or "") == norm(canonical or "")), ""))
    return bool(t) and any(norm(x.get("canonical") or "") == t and x["verdict"] != "match" for rs in TABLE.values() for x in rs)


def note_second(changed):
    """재생의 불확실을 묶음 판정이 다시 봤다(B127 ① · B257 ①) — 문서 · 실행 수(`재생 불확실 n → 다시 m → 바뀜 k`)."""
    for d in (DOC, STATS):
        d["2차"] += 1
        d["2차 바뀜"] += int(bool(changed))


def _miss(why, count=_count):
    count(why)
    return None, why
