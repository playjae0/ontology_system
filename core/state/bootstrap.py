# -*- coding: utf-8 -*-
"""칸 0.1 — n10 — 부트스트랩 seed·config (G2, 기존 1b 흡수). **seed 형식 v3.2**(D-42).

시스템 최초 가동 = **공정정보층 1개 내장**. 이 층은 R1 층 등록 절차를 거치지
않은 **내장 층**이며(카드 J10), 그 지위가 registry에 `builtin`으로 명문화된다.
품질지식층은 여기서 내장하지 않는다 — G4의 3′이 신규 층 등록 절차의 첫
검증 대상으로 추가한다. 그것이 절차 자체의 검증이기 때문이다.

**골격의 두 축**(틀 §4B-A11 · 카드 J12):
    part_of  = 구조 — 공장·제품·세대 무관 분해. 주소 체계다.
    precedes = 지식 — "대표 흐름" 한 벌. **자식 배열의 순서가 곧 선언**이며,
               비참여 2종(`@unordered` 개별 · `@noflow` 레벨 전체)은 건너뛰고 잇는다.
               비참여 = 무주장(병렬 단정도 순차 단정도 아님).

**코드에 층 어휘 0**(B1) — 공정·노칭·스태킹은 물론 **극성 값(cathode/anode)도
이 파일에 없다.** 코드가 아는 것은 **구문 마커 3종**(`::` 접두 · `@unordered` · `@noflow`)뿐이고,
극성 값의 닫힌 목록은 seed의 `AXIS_LABELS` **키에서 읽는다**(골격 닫힌 목록 스냅샷 `axis`로 옮겨 적는다 — B198) — 어휘 밖
마커는 명시적 실패다. 골격의 모양·카테고리·관계·소재는 전부 `layers/<layer>/config.json`이 값으로 선언한다.

**로드 시 파생 대표 흐름을 출력한다**(A11-2 · §4 완화 3겹의 ②). 비참여 표시
누락으로 생긴 거짓 순서는 구문으로 막을 수 없고, 나열로 보면 즉시 보인다 —
이 출력이 순서 오선언의 유일한 안전망이다(M9 결과 뷰 계보).
"""
from __future__ import annotations

import json
from pathlib import Path

from core import paths
from core.state import alias_book, store
from core.dictionary import Dictionary
from core.graph import GraphStore
from core.state.ids import norm
from core.state.skeleton import (KEY_ALIASES, KEY_LABELS, KEY_TREE, SEED_PROV,
                       SEED_STATUS, SeedError, _pad, _register_aliases, plant)

ROOT = paths.ROOT                  # 레포 루트는 자리 소유자가 안다 (B78)
#: 층별 마지막 표기 대장 별칭 갈래 싣기 — `{층: {loaded, already, missing, rejected}}`(B108 ① · 화면 · 시험)
ALIAS_LOAD = {}
#: 층별 마지막 「골격에서 빠진 seed 별칭 걷기」 — `{층: sweep_seed의 결과}`(B200 ⑤ · 화면 · 시험)
SWEPT = {}
# **층 자산의 자리는 상수가 아니라 질문이다**(B79 ①) — 상태 루트 아래이고
# `paths.reset()`을 따라 움직여야 한다. `paths.layers()`가 유일한 자리 소유자다.


# ---- seed 문법: 코드가 아는 전부 -------------------------------------------
# 구문 마커 3종. 축의 **값**은 여기에 없다 — AXIS_LABELS 키에서 읽는다(B1).

# tier는 틀 §4B-A11-7이 전 층 공통으로 고정한 3단 어휘다(층 어휘가 아니다).

# seed 형식 v3.2의 블록 이름 — 전부 **축·층 중립**이다(B1).
# 구 `PROCESS_TREE`·`POLARITY_LABELS`는 형식이 특정 층·특정 축의 이름을 달고 있어
# 로더에 층 어휘가 새던 지점이라 `TREE`·`AXIS_LABELS`로 개명했다. 상수로 격리하는
# 것은 위반을 유지한 채 숨기는 것이고, seed 실물 1개·의존 코드 1곳인 지금이 가장
# 싼 시점이다. 극성은 노드를 가르지 않는다(B198 — 값 · 엣지 · 노드의 한정어 `core/build/polarity`).



def load_config(layer):
    """층 config — 파일 그대로(층 이름만 폴더 이름으로).

    이름 규칙 · `parent_pairs`은 층 사이의 사실이라 공통 config 한 곳에 살고 **얹지 않는다** — 읽는 자리는 함수다
    (`naming.scope_categories` · `naming.nest_categories` · `catalog.pair_relation` · `catalog.sep` — B174 ①).
    """
    from core.state.config_grammar import read_json          # JSON 문법은 한 줄 문면(B192 ①)
    cfg = read_json(paths.layers(layer, "config.json"))
    # **층 이름의 정본은 폴더 이름이다**(B99 ①) — 파일 안 `"layer"`가 달라도 읽는 쪽은 폴더 이름을
    # 받는다(다르면 `layer_name_problems`가 거부한다 · 사내: 폴더 `equip` · config `"equipment"`
    # → 같은 그래프를 두 번 열어 새 노드가 덮였다). 고치기 전 상태에서도 소실 0이 되게 하는 자리다.
    cfg["layer"] = layer
    return cfg


#: 공정좌표 anchor의 목표 카테고리 — 공용 블록(`schemas/blocks.json`)이 소유한다.
#: **자리는 여기 하나**다(B85 ① — 옛 자리 `core/build/loop.py`): 좌표 **층**을 찾는
#: 함수가 바로 아래에 있고, 그 층을 묻는 곳이 build·cli·doctor로 흩어져 있다.
#: `blocks.json`을 읽는 코드도 이 한 줄뿐이다.
COORD_CATEGORY = json.loads(
    paths.blocks().read_text(encoding="utf-8"))["process_coord"]["process_ref"]["target_category"]

#: 좌표 층 캐시 — `paths.reset()`이 상태 루트를 옮기면 함께 비운다(B85 ①).
_COORD_LAYER = {}


class NoCoordLayer(RuntimeError):
    """**좌표 층이 없다** — 조용히 폴더 이름으로 떨어지지 않는다(B85 ①)."""


def coord_layer():
    """좌표 층의 이름을 **묻는 자리 하나** (B85 ① · 칸 0.1).

    좌표 층은 **`Process` 카테고리를 선언한 층**이지 폴더 이름 `process`가 아니다.
    사내가 골격 층을 `equipment`로 세우자 코드에 박힌 이름 일곱이 빈 목록을 읽어
    **좌표가 전부 orphan**이 됐다(실측 2026-09-22) — 이름을 아는 자리를 하나로
    모으고, 없으면 **시끄럽게 실패한다**.

    층 config를 매번 읽지 않도록 기억하되 **키가 스스로 낡는다** — 상태 루트와 층
    목록이 키다. 루트를 옮기거나(`paths.reset()`) 층이 늘면 다른 키가 되어 다시 읽는다.
    """
    from router import discover
    _c = paths.common()
    key = (str(paths.home()), tuple(discover()), _c.stat().st_mtime_ns if _c.exists() else None)
    if key not in _COORD_LAYER:
        from core.state import catalog
        try:
            lay = layer_of_category(COORD_CATEGORY)
        except catalog.CatalogError as e:
            raise NoCoordLayer(str(e)) from e
        if lay is None:
            raise NoCoordLayer(
                f"[상태] {COORD_CATEGORY} 카테고리를 선언한 층이 없다 — 좌표를 붙일 자리가 "
                f"없다.\n"
                f"  ▶ 다음 줄: {paths.layers('<층>', 'config.json')}의 categories에 "
                f"\"{COORD_CATEGORY}\"를 선언하고 `python run.py bootstrap`\n"
                f"  (층 폴더 이름은 자유다 — 코드는 카테고리로 찾는다)")
        _COORD_LAYER[key] = lay
    return _COORD_LAYER[key]


def layer_of_category(category):
    """그 카테고리의 **home**(노드가 사는 층) — 공통 config의 `home` (B90 ①).

    품질층 문서의 `process_ref`가 공정층 골격을 가리키는 것이 대표 사례다 —
    걸침 필드는 다른 층 그래프에 기록된다(명세 §15.7 규칙 A). 여러 층이 같은
    카테고리를 선언할 수 있으므로 「선언한 첫 층」(이름순 추측)이 아니라 카탈로그가
    답한다. 카탈로그 밖이면 `None`.
    """
    from core.state import catalog
    return catalog.home(category)


def open_graph(layer):
    """층 그래프를 연다. 경로 조립은 GraphStore가 소유한다 — 여기서 하지 않는다."""
    return GraphStore.for_layer(layer).load()


# ---------------------------------------------------------------- seed 적재
def load_seed(layer, skel):
    """골격 데이터의 **소재도 config가 값으로 가리킨다**(D-42 — 단일 파일 seed).

    config에 `source`가 있으면 그 파일이 골격이고, 없으면 선언 자체가 골격이다
    (관계 없는 flat 목록). 코드는 둘을 구별할 뿐 어느 층이 어느 쪽인지 모른다.
    """
    src = skel.get("source")
    if not src:
        return skel
    path = paths.layers(layer, src)
    if not path.exists():
        # **없는 파일은 traceback이 아니라 문면이다**(B85 ① — 사내 실측 2026-09-22:
        # `FileNotFoundError`가 그대로 올라와 사람이 무엇을 두어야 하는지 몰랐다).
        raise SeedError(f"골격 파일이 없다 — {seed_missing_note(layer, path)}\n"
                        f"  ▶ 다음 줄:  python run.py skeleton-status {layer}")
    from core.state.config_grammar import read_json
    return read_json(path)


def seed_missing_note(layer, path):
    """골격 파일 부재의 **문면 한 자리** — 세 명령(`bootstrap`·`skeleton-status`·
    `skeleton-confirm`)이 같은 말을 한다(B85 ①). 근거와 다음 줄을 함께 싣는다."""
    note = (f"{path}\n"
            f"  config `skeleton.source`가 그 파일을 가리킨다 "
            f"({paths.layers(layer, 'config.json')})\n"
            f"  파일을 그 자리에 두거나, 골격을 두지 않으려면 config에서 `skeleton` 키를 "
            f"뺀다 — 그 층은 골격 없이 돈다")
    try:
        if coord_layer() == layer:
            note += (f"\n  **이 층은 좌표 층이다**({COORD_CATEGORY} 선언) — "
                     f"골격을 끄면 문서의 좌표가 전부 목록 밖(orphan)이 된다")
    except NoCoordLayer:
        pass
    return note


def _stale_skeleton(g, category, planted):
    """이번 seed에 없는 옛 골격 노드 — canonical 체계가 바뀌면 잔존한다.

    v3.2는 canonical 체계 자체를 바꿨다(부모 경로 접두 · `{개념}::{축값}`).
    멱등성(D-41)은 "같은 canonical의 재발급"을 막을 뿐 **체계 변경**은 막지 못한다 —
    기존 그래프 위에 그냥 돌리면 옛 골격이 살아남아 기대값이 어긋난다. 조용히
    지우지 않는다(P4 id 불변 · 엣지 보존) — 드러내고 사람이 판정한다(G5).
    """
    return sorted(n["canonical"] for n in g.nodes.values()
                  if n["status"] == SEED_STATUS and n["category"] == category
                  and n["id"] not in planted)


def sweep_seed(g, category, planted, dictionary):
    """**골격에서 빠진 seed 별칭을 걷는다**(B200 ⑤) — 골격 노드의 별칭 중 provenance `seed`인데 이번 seed(골격 `ALIASES` · 승격 ·
    짧은 이름)가 등재하지 않은 것을 노드에서 빼고 · 사전에서 그 노드를 가리키는 그 표기의 키를 걷는다(노드의 다른 이름이 같은
    키를 쓰면 남긴다 — `ops_mark.alias_reject`의 키 규칙). 돌려주는 것은 `{rows, docs, unknown, swept: [(canonical, 표기)]}` — 행은
    걷기 전의 그래프로 센다(`alias_audit.used` — 그 표기로 붙어 있던 행 · 다시 붙이려면 그 문서를 다시 넣는다)."""
    out = {"swept": [], "rows": 0, "docs": [], "unknown": []}
    gone = []
    for n in g.nodes.values():
        if n.get("status") != SEED_STATUS or n.get("category") != category:
            continue
        for a in list(n.get("aliases") or []):
            if alias_book.is_seed(a) and (n["id"], a["surface"]) not in planted:
                gone.append((n, a))
    if not gone:
        return out
    from core.state import alias_audit
    from core.state.world import World
    provs = alias_audit.provs_index(World())
    entries = dictionary.entries()
    for n, a in gone:
        s = a["surface"]
        u = alias_audit.used(s, provs.get(n["id"], []))
        out["rows"] += u["rows"]
        out["docs"] += [d for d in u["docs"] if d not in out["docs"]]
        out["unknown"] += [d for d in u["unknown"] if d not in out["unknown"]]
        n["aliases"].remove(a)
        keep = {norm(n["canonical"])} | {norm(x["surface"]) for x in n["aliases"]}
        if norm(s) not in keep and n["id"] in (entries.get(norm(s)) or []):
            dictionary.unregister(s, n["id"])
        out["swept"].append((n["canonical"], s))
    return out


def swept_line(sw):
    """`골격에서 빠진 seed 별칭 n 걷음 — 붙어 있던 행 r(문서 …)` · 걷은 것이 없으면 None."""
    if not sw or not sw.get("swept"):
        return None
    tail = (f" — 붙어 있던 행 {sw['rows']:,}(문서 {' · '.join(sw['docs'])}) · 다시 붙이려면 그 문서를 다시 넣는다"
            if sw["rows"] else " — 붙어 있던 행 0")
    if sw["unknown"]:
        tail += f" · 봉투를 못 읽어 모른다(문서 {' · '.join(sw['unknown'])})"
    return (f"골격에서 빠진 seed 별칭 {len(sw['swept']):,} 걷음{tail}: "
            + " · ".join(f"'{s}'({c})" for c, s in sw["swept"][:5]) + (" …" if len(sw["swept"]) > 5 else ""))


# ---------------------------------------------------------------- 진입점
def write_closed_list(layer, g, cfg, seed=None, book=None):
    """골격 닫힌 목록 스냅샷 — **파서·에이전트의 공유 자산**이다 (D-11 확정).

    파서는 이 레포의 그래프를 읽지 않는다(별도 프로그램 · 결합은 JSON뿐 — D-9).
    좌표 태깅이 고를 닫힌 목록을 파일 하나로 내보내야 둘이 **같은 실물**을 본다.

    목록 = **골격 전 노드**(개념 + 인스턴스)이며 canonical과 alias를 함께 싣는다
    (A11-6 · D-45 — 구 "세부공정 목록" 서술은 폐기됐다). 층 config의
    `skeleton_version`(골격 판번호)과 seed 파일의 `seed_format`(seed **문법**
    판번호)을 함께 적어 표류를 대조할 수 있게 한다 — **둘은 다른 것이고 같은
    낱말을 쓰면 안 된다**: 하나는 "이 골격이 몇 판인가", 다른 하나는 "이 파일을
    어느 문법으로 읽어야 하나"다.

    **파생물이다**(P5) — 골격을 재빌드하면 loader가 다시 만든다. 손으로 고치지 않는다.

    **별칭 = seed + 표기 대장 별칭 갈래**(B108 ① · `alias_book.snapshot_aliases`) — 그래프에 붙은 다른 별칭은 싣지 않는다:
    그래야 스냅샷(과 그 판 `tagger.list_version`)이 bootstrap을 인입 앞에 돌렸는지 뒤에 돌렸는지와 무관하다.
    """
    # 구조 부모를 함께 싣는다 — 태거가 `process_group`(tier:main 조상 — A11-7)을
    # 파생하려면 부모 링크가 필요하고, 파서는 그래프를 읽지 않는다(D-9).
    child_rel = ((cfg.get("skeleton") or {}).get("relations") or {}).get("child")
    parent_of = {e["src"]: e["dst"] for e in g.edges
                 if e["rel"] == child_rel and e.get("status") == "seed"}
    book = book or alias_book.AliasBook.open()
    entries = []
    for n in g.nodes.values():
        if n.get("status") != "seed":
            continue
        up = g.get(parent_of.get(n["id"]))
        entries.append({
            "id": n["id"], "canonical": n["canonical"], "category": n["category"],
            "tier": n.get("tier"),
            "parent": up["canonical"] if up else None,
            "aliases": alias_book.snapshot_aliases(book, n),
        })
    entries.sort(key=lambda e: e["canonical"])
    snap = store.read(store.SKELETON_LIST, {})
    snap[layer] = {
        "skeleton_version": cfg.get("skeleton_version"),
        "seed_version": (seed or {}).get("seed_format"),
        "category": (cfg.get("skeleton") or {}).get("category"),
        # 극성 값의 닫힌 목록 `{값: 표시 이름}` — seed `AXIS_LABELS`의 사본(B198 · `core/build/polarity.axis`가 읽는다)
        **({"axis": dict((seed or {}).get(KEY_LABELS) or {})} if (seed or {}).get(KEY_LABELS) else {}),
        "count": len(entries),
        "nodes": entries,
    }
    store.write(store.SKELETON_LIST, snap)
    return snap[layer]


def bootstrap(layer, echo=True):
    """골격을 심고 사전에 등재한 뒤 registry에 층을 올린다.

    골격의 **모양**(tree-v3.2 | flat)도 **등록 지위**(builtin | registered)도
    config가 값으로 선언한다 — 코드가 층 이름으로 가르면 그 자체가 층 어휘다(B1).
    골격을 선언하지 않은 층은 심을 것이 없으므로 건너뛴다.

    돌려주는 것은 `(graph, metrics, ids, flow_lines)`다. `flow_lines`는 파생 대표
    흐름 보고이며 `echo=True`면 로드 시 함께 출력한다(A11-2 안전망).
    """
    cfg = load_config(layer)
    skel = cfg.get("skeleton")
    if not skel:
        return None, None, {}, []

    g = GraphStore.for_layer(layer).load()
    g.build_begin()

    dictionary = Dictionary.open()          # 사전 접근은 관문 경유로만 (문서 7 §7.1)
    planted = set()                         # 이번 seed가 등재한 (노드, 표기) — 골격에서 빠진 seed 별칭을 가린다(B200 ⑤)

    def register(surface, nid):
        """사전 등재는 관문이 한다 — 키 규칙과 provenance 필수가 그쪽에 있다.

        alias 항목은 **노드 레코드**에 산다(§7.2) — 사전이 아니라 그래프의 일이라
        여기서 붙인다. 두 일을 한 모듈에 합치면 사전이 그래프를 쓰게 된다.
        """
        key = dictionary.register(surface, nid, provenance=SEED_PROV[0])
        planted.add((nid, surface))
        n = g.get(nid)
        if key != norm(n["canonical"]) and \
                not any(a["surface"] == surface for a in n["aliases"]):
            n["aliases"].append({"surface": surface, "provenance": list(SEED_PROV)})

    seed = load_seed(layer, skel)
    ids, parsed, flow_lines = plant(g, seed, skel, cfg, register)

    stale = _stale_skeleton(g, skel["category"], set(ids.values()))
    if stale:
        msg = (f"{layer}: 이번 seed에 없는 옛 골격 노드 {len(stale)}건이 남아 있다 "
               f"— 깨끗한 재빌드가 필요하다 {stale}")
        store.append_defect(msg)
    SWEPT[layer] = sweep_seed(g, skel["category"], planted, dictionary)

    # **표기 대장 별칭 갈래의 골격 대상 별칭을 먼저 싣는다**(B108 ①) — 심은 뒤 · 스냅샷 전에. 스냅샷 = seed + 대장
    book = alias_book.AliasBook.open()
    ALIAS_LOAD[layer] = loaded = alias_book.load_skeleton(book, layer, g, dictionary)

    metrics = g.build_end()
    dictionary.save()
    book.save(force=True)                   # 비었어도 파일을 남긴다 — 처음 채움(공통 진입)이 끝났다는 표지
    write_closed_list(layer, g, cfg, seed, book)

    reg = store.read(store.REGISTRY, {})
    reg[layer] = {
        "layer": layer,
        # 내장(R1 절차 불경유)인지 등록된 층인지는 **config가 값으로 선언**한다(J10·D-8).
        # 코드가 층 이름으로 가르면 그 자체가 층 어휘다.
        "status": cfg.get("registration", "registered"),
        "skeleton_version": cfg.get("skeleton_version"),
        "seed_version": seed.get("seed_format"),
        "categories": list(cfg["categories"]),
        "relations": cfg["relations"],
    }
    store.write(store.REGISTRY, reg)

    if echo and (flow_lines or stale):
        print(f"[n10] {layer} — 파생 대표 흐름 (seed 선언의 사람 대조용)")
        for line in flow_lines:
            print(line)
        if parsed is not None:
            if parsed.ambiguous:
                print(f"  (짧은 이름 모호 — 사전 미등재, 접두 키로만 조회: "
                      f"{parsed.ambiguous})")
            for x in parsed.overlaps:
                print(f"  ({x})")
        if stale:
            print(f"  ⚠ 옛 골격 노드 {len(stale)}건 잔존: {stale}")
    if echo and (loaded["loaded"] or loaded["already"] or loaded["missing"] or loaded["rejected"]):
        print(f"[bootstrap] {layer}: 표기 대장 별칭 갈래 — 골격 대상 실음 {loaded['loaded']:,} · 이미 있음 {loaded['already']:,}"
              f" · 대상 없음 {len(loaded['missing']):,}" + (f" · 거부 {loaded['rejected']:,}" if loaded["rejected"] else "")
              + (f" · 극성 이름 → 개념 이름 {loaded['polar']:,}" if loaded.get("polar") else ""))
        for r in loaded["missing"]:
            t = r["target"]
            print(f"  대상 없음 — '{r['surface']}' → {t['canonical']} ({t['category']}) · {r['source']}"
                  " · 골격에 그 이름이 없다(대장은 남는다 — 이름을 되살리면 다음 bootstrap이 싣는다)")
    return g, metrics, ids, flow_lines
