# -*- coding: utf-8 -*-
"""칸 0.3 — 4′ 플랫폼 연동 — 국면 1의 플랫폼 쪽 창구 (구현문서 §7 단계 4 · 명세 §16.2 개조 1·2).

플랫폼과 파이프라인의 결합은 **파일 계약(subprocess)**뿐이다(§16.1). build·query는
subprocess로 부르고, 표시는 data/의 JSON(진실)을 읽어서 한다 — 여기는 **관측이지
쓰기가 아니다**: 그래프·큐에 아무것도 쓰지 않는다(예외는 계기판 7·8의 재측정 저장
1건 — 내용 동일 재기록이라 그래프 해시가 변하지 않는다. run.py gauges와 같은 경로).

노출 목록 (증분0 §3 G6 + 허브 추가 지시):
  build / query      subprocess 호출 (§16.1 계약 1 — build 직렬은 호출부 보장)
  graph              2층 + cross-layer 표시
  queue              수정 큐 열람 — **닫힌 20종 전부**(0건 kind 포함)
  extract            추출 상태 (extract/{doc_id}.json 존재 = 추출 완료 — P-1)
  registry           층 등록부 조회
  doctypes           doc_type 등록부 조회 (내장 + n6 등록분)
  migrate [--from R] [--to H] [--dry-run]
                     옛 배치 → 5단 배치 이관 (복사 · 등록부 경로 재작성 · 이관 로그)
  migrate --assets --from R [--to H] [--dry-run]
                     **층 자산만** 옮긴다 — 이미 이관한 사람용 (B79 ①)
  ops                I축 연산 이력(ops_log) 열람 + 툼스톤 계수
  gauges             계기판 8종 (CH5 5.5 — 별도 호출로 계산, build·query 무오염)

사용: python cli/platform.py <명령> [인자...]   (또는 python -m cli.platform ...)
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

from core import paths
from core.state import fixtures, store
from core import graph as graph_mod
from core.build import entry as pipeline_mod
from core.state.bootstrap import COORD_CATEGORY, coord_layer, load_config, open_graph
from core.build.extract import EXTRACT_DIR
from core.state.status import is_live
from router import discover

# 수정 큐 kind — **닫힌 19종**(구현문서 §2.3의 13종 + 증분0 §6-5의 확장 7종 · D-54 · 극성 짝 큐 지움 — B198).
# 열람 화면의 상수다: 0건인 kind도 화면에 떠야 "닫힌 목록"이 보인다.
QUEUE_KINDS = [
    # 기존 12종 (구현문서 §2.3 — 극성 짝 큐 지움 · B198)
    "auto_node", "uncertain_match", "orphan_anchor", "orphan_chunk_link",
    "orphan_attach", "attach_conflict", "unknown_field", "missing_field",
    "invalid_category", "spec_conflict", "evidence_lost",
    "structural_proposal",
    # 확정 확장 4종 (증분0 §6-5 — 계 16)
    "direction_unverifiable", "coord_mismatch", "parse_failure", "adapter_mismatch",
    # 승인 신설 3종 (D-3·D-4·D-5 — 계 19)
    "direction_conflict", "duplicate_doc_hold", "hierarchy_unresolved",
]


# ---------------------------------------------------------------- subprocess 결합
def call(args):
    """파이프라인 호출은 subprocess 하나뿐이다 — 코드 의존 0 (§16.1 계약 1)."""
    return subprocess.run([sys.executable, str(ROOT / "run.py"), *args],
                          capture_output=True, text=True, cwd=str(ROOT))


def cmd_build():
    r = call(["all"])
    print(r.stdout, end="")
    return r.returncode


def cmd_query(args):
    r = call(["query", *args])
    print(r.stdout, end="")
    return r.returncode


# ---------------------------------------------------------------- 표시 (data/ 읽기)
def graph_view():
    """2층 + cross-layer — 층별 계수와 걸침 엣지 목록."""
    layers = discover()
    graphs = {lay: open_graph(lay) for lay in layers}
    out = {"layers": {}, "cross": []}
    for lay, g in graphs.items():
        cats, rels = {}, {}
        for n in g.nodes.values():
            if is_live(n):
                cats[n["category"]] = cats.get(n["category"], 0) + 1
        for e in g.edges:
            if e.get("status") == "deleted_by_user":
                continue
            rels[e["rel"]] = rels.get(e["rel"], 0) + 1
        out["layers"][lay] = {"nodes": sum(cats.values()), "by_category": cats,
                              "edges": rels}
        # 걸침 엣지 — 출발 층 그래프에 있고, 끝점 하나가 딴 층에서 해소된다(§2.2)
        for e in g.edges:
            if e.get("status") == "deleted_by_user":
                continue
            if e["src"] in g.nodes and e["dst"] in g.nodes:
                continue
            def _find(nid):
                if nid in g.nodes:
                    return lay, g.nodes[nid]
                for o in layers:
                    if o != lay and nid in graphs[o].nodes:
                        return o, graphs[o].nodes[nid]
                return None, None
            sl, sn = _find(e["src"])
            dl, dn = _find(e["dst"])
            if sn and dn:
                out["cross"].append(f"{sl}:{sn['canonical']} -{e['rel']}→ {dl}:{dn['canonical']}")
    return out


def cmd_graph():
    v = graph_view()
    for lay, s in v["layers"].items():
        cats = " · ".join(f"{c} {n}" for c, n in sorted(s["by_category"].items()))
        rels = " · ".join(f"{r} {n}" for r, n in sorted(s["edges"].items()))
        print(f"[{lay}] 노드 {s['nodes']} ({cats})")
        print(f"        엣지 {rels}")
    print(f"[cross-layer] 걸침 엣지 {len(v['cross'])}건")
    for line in v["cross"]:
        print(f"        {line}")


def queue_view():
    """큐 열람 — 닫힌 20종 전부. 목록 밖 kind가 실물에 있으면 그 자체가 결함 신호다."""
    q = store.read(store.QUEUE, [])
    counts = {k: 0 for k in QUEUE_KINDS}
    alien = {}
    for x in q:
        k = x.get("kind")
        if x.get("resolution"):
            continue                 # **종결분은 세지 않는다**(B73 ④) — 내리지는 않는다
        if k in counts:
            counts[k] += 1
        else:
            alien[k] = alien.get(k, 0) + 1
    return {"total": len(q), "kinds": counts, "alien": alien, "items": q}


def cmd_queue(kind=None):
    v = queue_view()
    print(f"수정 큐 — {v['total']}건 · 닫힌 {len(QUEUE_KINDS)}종 (D-54)")
    for k in QUEUE_KINDS:
        print(f"  {k:<24} {v['kinds'][k]:>3}건")
    for k, n in v["alien"].items():
        print(f"  ⚠ 목록 밖 kind '{k}' {n}건 — 닫힌 20종 위반, 그 자체가 결함이다")
    if kind == "coord_mismatch":
        from cli import coord_queue                  # 쌍 단위로 묶고 쌍 단위로 확인한다 (B105 ④)
        coord_queue.show()
        return
    if kind:
        print(f"\n[{kind}] 항목:")
        for x in v["items"]:
            if x.get("kind") != kind:
                continue
            pl = x.get("payload") or {}
            # **집계 단위를 화면이 말한다**(B72 ②) — 「표기/필드 · 행 수」가
            # 사람이 판정하는 단위다. 행마다 한 줄이면 그 하나가 묻힌다.
            tail = ""
            if pl.get("key") is not None:
                tail = f"  [{pl['key']} · {pl.get('rows', 1)}행]"
                if pl.get("locators"):
                    tail += f" {pl['locators'][:3]}"
            # **재시도 이력**(B73 ②) — 「한 번 해결하고 다시 도는지」를 사람이 본다.
            if x.get("attempts"):
                from core.build.retry import attempt_max
                tail += (f"  · {x['attempts']}회 재시도 · 첫 발생 "
                         f"{x.get('doc_id')}"
                         + (" · **사람 판정 대기**(상한)"
                            if x["attempts"] >= attempt_max() else ""))
            if x.get("resolution"):
                # **사람이 판단한 항목은 목록에서 지위를 달리한다**(§7.2) —
                # 내리지 않되 「끝난 것」으로 보인다.
                tail += f"  · 종결({x['resolution'].get('decision')})"
            print(f"  · {x.get('reason')}  (doc={x.get('doc_id')}){tail}")
            if kind == "orphan_anchor":
                print(orphan_next_lines(x))
            if kind in ("auto_node", "uncertain_match") and not x.get("resolution"):
                print(auto_next_lines(x))


def auto_next_lines(item, layer=None):
    """`auto_node`·`uncertain_match`의 **다음 줄** — 사람이 종결하는 세 길 (B73 ④).

    시스템이 세운 노드를 사람이 「맞다/합쳐라/아니다」로 끝내는 자리다. 감사 H12:
    이 세 줄이 없어서 `confirmed` 생산자가 0이었고 auto는 영원히 auto였다.
    """
    pl = item.get("payload") or {}
    nid = pl.get("node_id") or "<node_id>"
    lay = layer or pl.get("layer") or "<층>"
    near = (pl.get("nearest") or {})          # 불확실의 가장 가까운 후보(B99 ⑨) — 있으면 그 id를 채운다
    other = near.get("id") or "<기존 node_id>"
    return "\n".join([
        "     ▶ 다음 줄 — 사람이 끝낸다(셋 중 하나):"
        + (f"  [가장 가까운 후보 — {near.get('by')}: {near.get('canonical')}]" if near.get("id") else ""),
        f"        python run.py ops confirm  {lay} {nid} --actor <이름>"
        "          ← 맞다(status auto → confirmed)",
        f"        python run.py ops merge    {lay} {nid} {other} "
        "--actor <이름> --yes   ← 이미 있는 것",
        f"        python run.py ops obsolete {lay} {nid} --actor <이름>"
        "          ← 아니다"])


def orphan_next_lines(item, layer=None):
    """`orphan_anchor`의 **다음 줄** — 골격 표기를 잇는 세 줄 (B72 ③ · B61 계약).

    보류이지 드랍이 아니다(문서 2 §2.4 ①) — alias가 생기면 다음 인입의
    `retry_orphans`가 붙인다. 그래서 다음 줄은 **`init --fresh`가 아니라
    `bootstrap`**이다: fresh는 그래프와 사전을 지운다(가이드 §7 정정 — 허브).

    좌표 태깅 LLM이 냈다가 목록 밖이라 버린 후보가 있으면 **사람 재료로만** 붙인다
    — 자동으로 잇지 않는다(anchor 해소에 추론을 쓰지 않는다).
    """
    pl = item.get("payload") or {}
    surface = pl.get("surface") or pl.get("key") or "<표기>"
    lay = layer or pl.get("layer") or "<층>"
    cand = pl.get("llm_candidate")
    # **그대로 칠 수 있어야 계약이다**(B61) — 인입 기록에서 실제 경로·doc_type을 딴다.
    reg = store.read(store.DOC_REGISTRY, {}).get(item.get("doc_id") or "") or {}
    # 대장 표기는 상태 루트 기준일 수 있다(B79 ②) — 칠 수 있는 실경로로 되돌린다.
    doc = (paths.from_home(reg["source_path"]) if reg.get("source_path")
           else f"<{item.get('doc_id') or '문서'}>")
    dt = reg.get("doc_type") or "<dt>"
    if pl.get("candidates"):
        # **표기 모호**(B104 ①) — 별칭을 더해도 풀리지 않는다: 범위를 주면 그 안에서 하나로 풀린다
        return ("\n".join([
            f"     ▶ 다음 줄 — 표기 모호: '{surface}'를 골격 노드 여럿({' · '.join(pl['candidates'])})이 "
            "나눠 갖는다 · 문서 좌표를 주면 그 범위 안에서 하나로 풀린다:",
            f"        python run.py ingest-file {doc} --doc-type {dt} --coord <그 공정>",
            "        (또는 문서의 표기를 골격 canonical로 — 별칭을 더해도 풀리지 않는다)"]))
    return ("\n".join([
        f"     ▶ 다음 줄 — 골격 표기를 잇는다"
        + (f" (LLM 후보: {cand} — 사람이 판단한다)" if cand else "") + ":",
        f"        {paths.layers(lay, 'skeleton.json')}  "
        f"ALIASES[\"<골격 canonical>\"]에 "
        f"\"{surface}\" 추가",
        "        python run.py bootstrap                 "
        "← 그래프·사전을 지우지 않는다 · alias만 붙는다",
        f"        python run.py ingest-file {doc} --doc-type {dt}   "
        "← 재인입이 보류분을 붙인다",
        "        (골격에 없는 공정이면 seed에 노드를 더한다 — "
        "골격 팩 · 사람 판단)"]))


def extract_view():
    """추출 상태 — 파일 존재 = '추출 완료'(P-1). table 문서는 추출 대상이 아니다."""
    docs = store.read(store.DOC_REGISTRY, {})
    return {doc_id: (EXTRACT_DIR / f"{doc_id}.json").exists() for doc_id in docs}


def cmd_extract():
    docs = store.read(store.DOC_REGISTRY, {})
    print(f"추출 상태 — extract/{{doc_id}}.json 존재 = 추출 완료 (체크포인트 · P-1)")
    for doc_id in docs:
        done = (EXTRACT_DIR / f"{doc_id}.json").exists()
        print(f"  {doc_id:<10} {'추출 완료' if done else '― (추출 경로 아님 — table 인입)'}")


def cmd_registry():
    reg = store.read(store.REGISTRY, {})
    print(f"층 등록부 — {len(reg)}층")
    for lay, meta in reg.items():
        print(f"  {lay:<10} status={meta.get('status')} · "
              f"categories={meta.get('categories')} · relations={meta.get('relations')}")


def cmd_doctypes():
    """doc_type 등록부 — **인입·지문 스캔과 같은 실물**을 읽는다(장부는 하나다).

    **실물 유무를 함께 찍는다**(B70 ②) — 등록 산출은 git 추적 밖이라 코드만 옮기면
    따라오지 않는다. 그때 등록부에는 이름이 있고 파일은 없다: 그 상태가 화면에
    보이지 않으면 사람은 「등록이 사라졌다」고만 안다.
    """
    from core.state.registry import all_doc_types, missing_assets, orphan_reviews
    from core.llm import gateway
    reg = all_doc_types()
    miss = {(m["doc_type"], m["kind"]) for m in missing_assets()}
    print(f"doc_type 등록부 — {len(reg)}종"
          + ("" if gateway.use_mock() else "  (USE_MOCK=0 — 등록부만 · 내장 제외)"))
    for dt, m in sorted(reg.items()):
        def _mark(kind):
            rel = m.get(kind)
            return "—" if not rel else ("✗" if (dt, kind) in miss else "✓")

        print(f"  {dt:<14} status={m.get('status'):<10} 층={m.get('layer')} · "
              f"adapter {_mark('adapter')} · schema {_mark('schema')} · "
              f"스키마={m.get('schema')}"
              + (f" · 어댑터={m['adapter']}" if m.get("adapter") else "")
              + (f" · 승인={m['approved_by']}" if m.get("approved_by") else ""))
        for ln in _variant_lines(dt, m):                 # 변형 · 작업 중 자리 (B219 ④)
            print(ln)
    if miss:
        print(f"  ⚠ 실물 없는 등록 {len(miss)}건 — scan·인입이 여기서 멈춘다. "
              f"이식이면 상태 루트({paths.home()})를 통째로 옮긴다 — "
              f"python run.py platform migrate --from <옛 코드 폴더>")
    # **역방향도 본다**(B77 ③) — 승인 산출은 있는데 등록부에 이름이 없는 경우다.
    # 한쪽만 재면 「옮기다 빠진 것」이 화면에서 사라진다(사내 실측).
    for o in orphan_reviews():
        print(f"  ⚠ 등록부 누락(옮기다 빠짐) — " + ("변형 " if "@" in o["doc_type"] else "") + f"'{o['doc_type']}' · 근거 {o['path']}"
              + (f" (승인 {o['approved_by']})" if o.get("approved_by") else "")
              + f" · {paths.registry(store.DOC_TYPES)}에 키 없음")


def _variant_lines(dt, m):
    """`list`의 doc_type 줄 아래 — 변형마다(어댑터 실물 ✓/✗ · 승인 · 헤더 수) · 작업 중 자리마다 한 줄(B219 ④)."""
    from core.state import registry
    from cli import scan as scan_mod
    from cli.register import variant as variant_mod
    out = []
    for vn, v in sorted((m.get("variants") or {}).items()):
        p = registry.at(v.get("adapter") or "")
        n = len((scan_mod._load(p).ADAPTER.get("expects") or {}).get("header_labels") or []) if p.is_file() else 0
        out.append(f"      변형 {vn:<12} adapter {'✓' if p.is_file() else '✗'} · 승인={v.get('approved_by') or '—'} · 헤더 {n}")
    return out + [f"      작업 중 {s['name']:<10} review/{s['work']} (확정 전)"
                  for s in (variant_mod.spots(dt) if m.get("adapter") else []) if s["busy"]]


def cmd_migrate(args):
    """옛 배치 → 5단 배치 이관 (B78 1b). **판정·복사는 `core/state/migrate.py`가 한다.**

    화면이 하는 일은 둘이다 — 무엇이 어디로 가는지의 표(`--dry-run`)와, 이관 뒤
    「무엇을 확인해야 하는가」의 다음 줄(`platform doctypes` 역방향 0건).
    """
    from core.state import migrate
    src = _opt(args, "--from")
    dst = _opt(args, "--to")
    dry = "--dry-run" in args
    if "--assets" in args:                          # 층 자산만 (B79 ①)
        return _migrate_assets(migrate, src, dst, dry)
    res = migrate.run(src, dst, dry_run=dry)
    if not res.get("ok"):
        print(f"[이관] {res['reason']}")
        return 1
    if res.get("dry_run"):
        print(f"[이관 예정] {res['src']} → {res['home']} · 파일 {len(res['rows'])}")
        for s_, d_, tier in res["rows"]:
            print(f"  {tier}\t{s_} → {d_}")
        return 0
    print(f"[이관] {res['src']} → {res['home']} · 파일 {res['files']}"
          + "".join(f" · {k} {v}" for k, v in sorted(res["per_tier"].items())))
    print(f"   등록부 경로 재작성 {res['rewritten']}건" +
          (f" · **실물을 못 찾은 항목 {len(res['missing'])}건** {res['missing']}"
           if res["missing"] else ""))
    print(f"   이관 로그 {res['log']}  (옛 폴더는 그대로 둔다 — 복사다)")
    print(f"   다음: python run.py platform doctypes   "
          f"(등록 n종 · 역방향 누락 0건을 확인한다)")
    return 0


def _migrate_assets(migrate, src, dst, dry):
    """`migrate --assets` 화면 — 층 자산 한 칸. 충돌은 **목록으로 내고 멈춘다.**"""
    res = migrate.assets(src, dst, dry_run=dry)
    if not res.get("ok"):
        print(f"[층 자산] {res['reason']}")
        for s_, d_ in res.get("conflict", []):
            print(f"  다름 — {s_}\n        {d_}")
        if res.get("conflict"):
            print("  ▶ 다음 줄 — 둘을 열어 보고 사내 판을 상태 루트에 둔다:\n"
                  f"     diff {res['conflict'][0][1]} {res['conflict'][0][0]}")
        return 1
    if res.get("dry_run"):
        print(f"[층 자산 예정] {res['src']} → {res['home']} · 파일 {len(res['rows'])}")
        for s_, d_, tier in res["rows"]:
            print(f"  {tier}\t{s_} → {d_}")
        return 0
    print(f"[층 자산] {res['src']} → {res['home']} · 파일 {res['files']}")
    print(f"   이관 로그 {res['log']}  (옛 폴더는 그대로 둔다 — 복사다)")
    print("   다음: python run.py bootstrap   (상태 루트의 층으로 골격을 심는다)")
    return 0


def _opt(args, name):
    """`--from X` 꼴의 값 — 없으면 None. 자리를 하나로 둔다."""
    return args[args.index(name) + 1] if name in args and \
        args.index(name) + 1 < len(args) else None


def ops_view():
    """I축 연산 이력 + 툼스톤 계수 — G5 산출물 노출 (D-67)."""
    log = store.read(store.OPS_LOG, [])
    tomb = {}
    for lay in discover():
        g = open_graph(lay)
        merged = sum(1 for n in g.nodes.values() if n.get("merged_into"))
        obs = sum(1 for n in g.nodes.values()
                  if n.get("status") == "obsolete" and not n.get("merged_into"))
        tomb[lay] = {"merged_into": merged, "obsolete": obs}
    return {"log": log, "tombstones": tomb}


def cmd_ops():
    v = ops_view()
    print(f"I축 연산 이력 — {len(v['log'])}건 ({paths.show(store.path(store.OPS_LOG))} — 큐가 아니라 로그다 · "
          f"②등록 — 재구축 뒤 ops replay가 이름으로 되살린다)")
    for x in v["log"]:
        print(f"  · {x.get('op')} by {x.get('actor')} @ {x.get('at')} — "
              f"대상 {len(x.get('targets') or [])} · {x.get('reason') or '(사유 없음)'}")
    for lay, t in v["tombstones"].items():
        print(f"[{lay}] 툼스톤 — merged_into {t['merged_into']} · obsolete {t['obsolete']}")


# ---------------------------------------------------------------- 계기판 8종
def _rate(num, den):
    """비율 — **분모가 0이면 `None`이다.** 0.0은 "측정했더니 0"이라는 뜻이라
    측정 자체가 없었던 것과 구분되지 않는다."""
    return round(num / den, 3) if den else None


def _gauges_smoke():
    """계기판 1·2의 재료 — 골든셋 스모크 질의 결과. `(smoke, results, 파생 넷, 근거)`.

    `gauges`에서 단계로 떼어냈다(B78 2c).
    """
    from cli import query as R
    from core.query import query as Q

    # **없으면 0으로 세고 계속 돈다** — 무가드 read였고, 픽스처를 들어내면
    # `gauges`가 통째로 죽었다(§2-4 실측). 스모크 세트는 계기판의 **분모**이지
    # 계기판의 전제가 아니다.
    # **골든셋이 서면 recall류의 분모가 골든셋이다**(문서 5 §5.5-1 · B54).
    # 그 전까지는 mock 스모크 12문항이 분모다 — 골든셋은 실물 문항의 장치라
    # 그 전에는 recall의 데이터 기준이 없다. `basis` 문자열이 어느 쪽인지 밝힌다.
    from cli import golden as G
    if G.GOLDEN.exists():
        smoke, _skip = G.load(G.GOLDEN)
        _basis = f"골든셋 {len(smoke)}문항 (문서 5 §5.5-1)"
    else:
        smoke, _basis = [], "mock 스모크 12문항 (구현문서 §6.4 — 골든셋은 국면 2)"
    if not smoke:
        qpath = fixtures.QUERIES
        queries = (json.loads(qpath.read_text(encoding="utf-8"))
                   if qpath.exists() else {"queries": []})
        smoke = queries["queries"]
        _basis = ("mock 스모크 12문항 (구현문서 §6.4 — 골든셋은 국면 2)"
                  if not G.GOLDEN.exists() else
                  f"mock 스모크 {len(smoke)}문항 — 골든셋은 있으나 채점 가능한 문항이 0건이다")

    # **끄는 것은 재료 로그뿐이다.** 측정이 `link_miss`·`chunk_truncated`를
    # 오염시키면 다음 측정이 자기 흔적을 세지만(§5.5 규율 4), `defects.log`까지
    # 함께 죽이면 **측정 중 발생한 결함이 조용히 사라진다** — G5(아무것도 조용히
    # 버리지 않는다)를 측정이 우회하는 셈이다.
    # **스위치는 `store` 하나다**(B54) — 골든셋 채점기가 같은 것을 쓴다.
    with store.muted_material_logs():
        results = {q["id"]: R.answer(q["q"]) for q in smoke}

    linkable = [q for q in smoke if q["expected_path"] != Q.PATH_GENERAL]
    linked = [q for q in linkable if results[q["id"]]["linked"]]
    missed = [q for q in smoke if not results[q["id"]]["linked"]]
    truncated = [q for q in smoke if results[q["id"]]["truncated"]]
    return smoke, results, linkable, linked, missed, truncated, _basis


def _gauges_size(layers, graphs):
    """계기판 7·8의 재료 — 허브 상위·층별 저장 크기·빌드 소요."""

    # 6 허브 노드 차수 (카드 J9) — 층별 상위 3
    hubs = {}
    for lay, g in graphs.items():
        deg = {}
        for e in g.edges:
            if e.get("status") == "deleted_by_user":
                continue
            for side in ("src", "dst"):
                deg[e[side]] = deg.get(e[side], 0) + 1
        top = sorted(((d, nid) for nid, d in deg.items() if nid in g.nodes
                      and is_live(g.nodes[nid])), reverse=True)[:3]
        hubs[lay] = [{"canonical": g.nodes[nid]["canonical"], "degree": d}
                     for d, nid in top]

    # 7·8 — 저장 계층 운영 지표. **빌드가 남긴 것을 읽는다**([정정] 44).
    #
    # 구판은 여기서 `build_begin()/build_end()`를 돌려 **`save()` 시간**을 쟀다.
    # 그것은 직렬화 시간이지 빌드 소요가 아니라, 「build 30초 초과 = R10 판정 개시」의
    # 재료가 되지 못했다 — 계기판이 자기가 만든 수치를 자기 지표로 보고한 셈이다.
    # 이제 빌드가 `data/build_metrics.json`에 남기고 계기판은 **읽기만** 한다.
    _bm = store.read(pipeline_mod.BUILD_METRICS, [])
    storage = {}
    for lay in layers:
        g = open_graph(lay)
        _size = g.save_size() if hasattr(g, "save_size") else None
        _last = next((h for h in reversed(_bm)
                      if lay in (h.get("bytes_by_layer") or {})), None)
        _bytes = (_last or {}).get("bytes_by_layer", {}).get(lay)
        _secs = (_last or {}).get("seconds")
        storage[lay] = {
            "layer": lay, "serializer": graph_mod.SERIALIZER,
            "gauge7_graph_bytes": _bytes,
            "gauge7_graph_mb": round(_bytes / 1024 / 1024, 3) if _bytes else None,
            "gauge7_over_alarm": bool(_bytes and _bytes > graph_mod.ALARM_BYTES),
            "gauge8_build_seconds": _secs,
            "gauge8_over_alarm": bool(_secs and _secs > graph_mod.ALARM_BUILD_SECONDS),
            "nodes": len(g.nodes), "edges": len(g.edges),
            "measured_at": (_last or {}).get("at"),
            "source": "build_metrics.json (빌드가 남긴 것)" if _last
                      else "빌드 기록 없음 — 아직 한 번도 빌드하지 않았다",
        }
    return hubs, _bm, storage


def gauges():
    """계기판 8종 (CH5 5.5) — **별도 호출로 계산한다**: build·query 경로에 계산을
    심지 않는다(8번 지표가 자기 자신을 오염시키면 안 된다).

    국면 1 데이터 기준: 1(recall류)은 mock 스모크 12문항, 2~6은 mock 인입 실측.
    측정 중에는 운영 로그 적재를 끈다 — 측정이 재료 로그(link_miss)를 오염시키면
    다음 측정이 자기 흔적을 세게 된다.
    """
    (smoke, results, linkable, linked, missed, truncated,
     _basis) = _gauges_smoke()

    layers = discover()
    graphs = {lay: open_graph(lay) for lay in layers}
    docs = list(store.read(store.DOC_REGISTRY, {}))

    # 2 plateau — 문서별 신규 개체율 (인입 순서 = doc_registry 등재 순서)
    def doc_of(loc):
        """provenance 항목 → 문서. **접두를 가른다**([정정] 43).

        구판은 등재 문서를 훑어 `startswith(d + "-")`로 맞췄다 — 실파서 locator는
        `Sheet1!R12` 꼴이라 어느 문서로도 시작하지 않아 **전부 None**이었고,
        계기판 2는 접두를 가진 mock 픽스처에서만 값을 냈다(§7.5-1의 교과서 사례).
        """
        return loc.split("#", 1)[0] if "#" in loc else None

    plateau = []
    for d in docs:
        mentioned = new = 0
        for g in graphs.values():
            for n in g.nodes.values():
                if not is_live(n):
                    continue
                prov = n.get("provenance") or []
                if any(doc_of(p) == d for p in prov):
                    mentioned += 1
                    firsts = [p for p in prov if p != "seed"]
                    if "seed" not in prov and firsts and doc_of(firsts[0]) == d:
                        new += 1
        plateau.append({"doc": d, "mentioned": mentioned, "new": new,
                        "rate": round(new / mentioned, 3) if mentioned else None})

    # 3 판정 보류율 — 큐 유입 ÷ 발자국을 남긴 조각 수 (record locator + chunk)
    q = store.read(store.QUEUE, [])
    locs = set()
    for g in graphs.values():
        for n in g.nodes.values():
            locs |= {p for p in (n.get("provenance") or []) if p != "seed"}
        for e in g.edges:
            locs |= {p for p in (e.get("provenance") or []) if p != "seed"}
    chunks = store.read(store.CHUNKS, {"chunks": {}})["chunks"]
    pieces = len(locs | set(chunks))
    hold_rate = round(len(q) / pieces, 3) if pieces else None
    hubs, _bm, storage = _gauges_size(layers, graphs)

    return {
        "1_linking_recall": {"value": round(len(linked) / len(linkable), 3) if linkable else None,
                             "linked": len(linked), "expected_linkable": len(linkable),
                             "basis": _basis},
        "2_plateau": {"series": plateau,
                      "last_rate": plateau[-1]["rate"] if plateau else None},
        "3_hold_rate": {"value": hold_rate, "queue": len(q), "pieces": pieces},
        # **분모가 0이면 비율이 아니라 `null`이다** — 스모크 세트가 없는 상태에서
        # 0.0을 찍으면 "잘림 0%"라는 **없는 측정**이 계기판에 실린다. 세트는
        # 계기판의 분모이지 계기판의 전제가 아니다(픽스처 격리 — §2-4).
        "4_truncation_rate": {"value": _rate(len(truncated), len(smoke)),
                              "truncated": len(truncated), "of": len(smoke)},
        "5_miss_rate": {"value": _rate(len(missed), len(smoke)),
                        "missed": [q["q"] for q in missed], "of": len(smoke)},
        "6_hub_degree": hubs,
        "7_graph_size": {lay: {"mb": m["gauge7_graph_mb"], "over_alarm": m["gauge7_over_alarm"]}
                         for lay, m in storage.items()},
        # **출처를 함께 낸다**([정정] 44) — 「빌드가 남긴 것」인지 「아직 빌드 없음」인지가
        # 값만으로는 구분되지 않는다(둘 다 화면엔 숫자 아니면 빈칸이다).
        "8_build_seconds": {lay: {"s": m["gauge8_build_seconds"],
                                  "over_alarm": m["gauge8_over_alarm"],
                                  "source": m["source"], "measured_at": m["measured_at"]}
                            for lay, m in storage.items()},
        "_alarm": {"gauge7": "200MB → R10 판정 개시 (틀 A8-3)", "gauge8": "30초 → 동상"},
    }


def cmd_gauges():
    m = gauges()
    g1 = m["1_linking_recall"]
    print(f"계기판 8종 (CH5 5.5 — P7의 실행 장치)")
    print(f"  1 링킹 recall     {g1['value']}  ({g1['linked']}/{g1['expected_linkable']} — {g1['basis']})")
    series = " → ".join(f"{p['doc']} {p['rate']}" for p in m["2_plateau"]["series"])
    print(f"  2 plateau         신규 개체율 {series}")
    g3 = m["3_hold_rate"]
    print(f"  3 판정 보류율     {g3['value']}  (큐 {g3['queue']} ÷ 조각 {g3['pieces']})")
    g4 = m["4_truncation_rate"]
    print(f"  4 청크 잘림률     {g4['value']}  ({g4['truncated']}/{g4['of']}문항)")
    g5 = m["5_miss_rate"]
    print(f"  5 링킹 미스율     {g5['value']}  ({len(g5['missed'])}/{g5['of']}문항)")
    for lay, tops in m["6_hub_degree"].items():
        line = " · ".join(f"{t['canonical']}({t['degree']})" for t in tops)
        print(f"  6 허브 차수 [{lay}] {line}")
    for lay in m["7_graph_size"]:
        s7, s8 = m["7_graph_size"][lay], m["8_build_seconds"][lay]
        a7 = " ⚠알람" if s7["over_alarm"] else ""
        a8 = " ⚠알람" if s8["over_alarm"] else ""
        print(f"  7 저장 크기 [{lay}] {s7['mb']}MB / 알람선 200MB{a7}")
        print(f"  8 build 시간 [{lay}] {s8['s']}s / 알람선 30초{a8}")
    return m



def cmd_accuracy():
    """**판정 정확도 측정** — 계기판 8종과 **별도**다 (갭 spec-s7-11-14).

    계기판 8종은 파이프라인 건강 지표이고, 이것은 **판정이 얼마나 맞았나**를 잰다.
    표를 건드리지 않는 이유: 8종은 그 자체로 닫힌 목록이고(문서 5 §5.5) 여기에
    항목을 끼워 넣으면 그 목록의 지위가 흔들린다.

    재는 것 둘:

    1. **골든셋 대조** — 있으면 문항별 `expected_path`와 실제 경로를 맞춰 본다.
       **mock으로는 품질을 재지 않는다**(§7.5-1: 가짜 데이터의 점수는 가짜
       확신이다) — 그래서 mock 세트로 돌 때는 **"메커니즘 점검"이라고 밝힌다.**
    2. **수정 큐로 가는 건수의 추이** — 판정이 확신하지 못한 것이 큐로 간다.
       `uncertain_match`·`orphan_anchor`·`orphan_attach`·`spec_conflict`가 그
       재료이고, **절대값이 아니라 추이**가 신호다.

    추이를 보려면 기준선이 있어야 한다 — `data/accuracy_log.json`에 실행마다
    한 줄 쌓는다(로그이지 큐가 아니다).
    """
    from collections import Counter
    from cli import golden as G

    # **같은 계산을 두 벌로 두지 않는다**(B54) — 골든셋 대조는 채점기가 한다.
    # 여기 있던 「경로 일치만 센다」는 그 채점기의 첫 축이 됐고, 나머지 셋
    # (linking·evidence·bm25)은 이 화면에서도 그대로 보인다.
    gset = G.GOLDEN if G.GOLDEN.exists() else fixtures.QUERIES
    is_golden = G.GOLDEN.exists()
    rate = None

    print("■ 판정 정확도 — 계기판 8종과 **별도 측정**이다\n")
    queries, skipped = (G.load(gset) if gset.exists() else ([], []))
    if not queries:
        print("  대조 세트가 없다 — 골든셋(golden/queries.json)도 스모크 세트도 없다.")
        print("  **품질은 실데이터·골든셋의 몫이다**(§7.5-1). 세트가 서면 여기서 잰다.")
        if skipped:
            print(f"  (형식으로 건너뛴 문항 {len(skipped)}건 — `run.py golden score`가 사유를 찍는다)")
    else:
        _k = G.default_k()
        rows = G.score_set(queries, _k)
        agg = G.aggregate(rows, _k)
        rate = agg["path_rate"]
        print(G.render(agg, rows, src=paths.show(gset), is_mock=not is_golden,
                       skipped=skipped, k=_k))
        print()

    q = store.read(store.QUEUE, [])
    JUDGE = ("uncertain_match", "orphan_anchor", "orphan_attach", "spec_conflict")
    c = Counter(x["kind"] for x in q if x["kind"] in JUDGE)
    total = sum(c.values())
    print(f"\n  판정이 확신하지 못한 건수 {total} — "
          + (" · ".join(f"{k} {c[k]}" for k in JUDGE if c[k]) or "0"))
    print("  **절대값이 아니라 추이가 신호다** — 아래 이력과 비교한다.")

    hist = store.read("accuracy_log.json", [])
    hist.append({"at": store._now(), "queue_uncertain": total,
                 "by_kind": {k: c[k] for k in JUDGE},
                 "path_match": rate,
                 "set": ("golden" if is_golden else "mock" if queries else None)})
    store.write("accuracy_log.json", hist[-50:])
    if len(hist) > 1:
        prev = hist[-2]
        d = total - prev["queue_uncertain"]
        print(f"  직전 대비 {d:+d}건 (직전 {prev['queue_uncertain']} @ {prev['at'][:19]})")
    else:
        print("  (첫 측정 — 이 값이 기준선이 된다)")
    return 0


def cmd_dashboard():
    """**Q7류 집계 대시보드** — 플랫폼 노출 목록의 한 화면 (갭 spec-s7-11-85).

    Q7은 *"이 공정에 걸린 관리항목이 몇 개인가"* 같은 **집계** 질문이다. 질의 4단은
    개체 하나의 근거를 찾는 경로라 집계를 답하지 않는다 — 그래서 화면이 따로 선다.

    **읽기 전용이다**(P6) · **GraphStore 경유로 읽는다**(B6).
    """
    from collections import Counter
    graphs = {lay: open_graph(lay) for lay in discover()}
    print("■ Q7 집계 — 화면이 답하는 것 (질의 4단은 개체 하나의 근거를 찾는다)\n")

    for lay, g in graphs.items():
        live = [n for n in g.nodes.values() if is_live(n)]
        cats = Counter(n["category"] for n in live)
        from cli import _screen
        print("\n".join(_screen.items(f"  [{lay}] 노드 {len(live)} — ", [f"{k} {v}" for k, v in cats.most_common()])))
        rels = Counter(e["rel"] for e in g.edges
                       if e.get("status") != "deleted_by_user")
        print("\n".join(_screen.items(f"          엣지 {sum(rels.values())} — ", [f"{k} {v}" for k, v in rels.most_common()])))

    # 공정별 관리항목 수 — Q7의 대표 형태. **층은 카테고리로 찾는다**(B85 ②) —
    # 폴더 이름을 박으면 골격 층을 다른 이름으로 세운 순간 이 표가 빈다.
    _coord = coord_layer()
    print("\n  공정별 관리항목 수 (상위 8)")
    g = graphs.get(_coord)
    if g:
        from core.state import catalog
        # 좌표 카테고리에서 나가는 `parent_pairs`의 관계 — 카테고리 이름을 코드에 적지 않는다(층 어휘 0 · B121 ① · B174 ①)
        rel = next((r for s, r, _d in map(catalog.pair_edge, catalog.layer_pairs(load_config(_coord)))
                    if s == COORD_CATEGORY), None) or "has_property"
        cnt = Counter()
        names = {i: n["canonical"] for i, n in g.nodes.items()}
        for e in g.edges:
            if e["rel"] != rel or e.get("status") == "deleted_by_user":
                continue
            cnt[names.get(e["src"], e["src"])] += 1
        # 설비를 통한 간접 보유도 센다 — 사람이 묻는 것은 "그 공정에 걸린 것"이다
        child = ((load_config(_coord).get("skeleton") or {})
                 .get("relations") or {}).get("child")
        under = {}
        for e in g.edges:
            if e["rel"] == child and e.get("status") != "deleted_by_user":
                under.setdefault(e["dst"], set()).add(e["src"])
        for proc, kids in under.items():
            for k in kids:
                cnt[names.get(proc, proc)] += sum(
                    1 for e in g.edges
                    if e["src"] == k and e["rel"] == rel
                    and e.get("status") != "deleted_by_user")
        for name, c in cnt.most_common(8):
            print(f"    {name:<28} {c}")

    # 큐·툼스톤 — 수정 도구 세트가 다루는 대상의 규모
    q = store.read(store.QUEUE, [])
    print(f"\n  수정 큐 {len(q)}건 — " + " · ".join(
        f"{k} {v}" for k, v in Counter(x["kind"] for x in q).most_common(6)))
    for lay, g in graphs.items():
        tomb = Counter()
        for n in g.nodes.values():
            if n.get("merged_into"):
                tomb["merged_into"] += 1
            elif n.get("status") == "obsolete":
                tomb["obsolete"] += 1
        dele = sum(1 for e in g.edges if e.get("status") == "deleted_by_user")
        print(f"  [{lay}] 툼스톤 " + (" · ".join(f"{k} {v}" for k, v in tomb.items())
                                     or "0") + f" · 사람 삭제 엣지 {dele}")

    print("\n  ── 수정 도구 세트 (플랫폼 창구 등재 — 문서 7 §7.8) ──")
    print("    I축 4연산   python -m cli.ops {rename|merge|split|obsolete} <층> … --actor <행위자>")
    print("    이관        python -m cli.ops transfer <층> <노드> --parent <새 부모> --actor <행위자>")
    print("    엣지 삭제   python -m cli.ops delete-edge <층> <src> <rel> <dst> --actor <행위자>")
    print("    큐 판정     core.store.resolve_item(...)  — resolution이 회수에서 보존된다")
    print("\n  ── 스키마 등록 워크플로우 (플랫폼 창구 등재) ──")
    print("    ①생성  python -m cli.register generate <doc_type> <층> <표본...>")
    print("    ②검수  python -m cli.register review <doc_type>   → review/<dt>/view.html")
    print("    ③확정  python -m cli.register confirm <doc_type> --by <승인자>")
    print("           확정 산출은 adapters/<dt>.py · schemas/<dt>.json으로 이행된다")
    return 0


def main(argv):
    if not argv:
        raise SystemExit(__doc__)                                         # [사용법]
    cmd, args = argv[0], argv[1:]
    # **반환값을 돌려준다**(B79 ①) — 삼키면 「멈췄다」가 스크립트에 exit 0으로 간다.
    # `run.py`가 같은 규율을 이미 갖고 있다(반환값 → 종료 코드).
    return {"build": lambda: cmd_build(),
     "query": lambda: cmd_query(args),
     "graph": lambda: cmd_graph(),
     "queue": lambda: cmd_queue(args[0] if args else None),
     "extract": lambda: cmd_extract(),
     "registry": lambda: cmd_registry(),
     "doctypes": lambda: cmd_doctypes(),
     # **이관은 관문 밖이다**(B78 1b) — 이관 전 거부를 푸는 명령 자신이 그 거부에
     # 걸리면 사람이 칠 다음 줄이 없다.
     "migrate": lambda: cmd_migrate(args),
     "ops": lambda: cmd_ops(),
     "gauges": lambda: cmd_gauges(),
     # **Q7류 집계 대시보드**(갭 spec-s7-11-85) — 질의 4단이 답하지 않는 자리.
     "dashboard": lambda: cmd_dashboard(),
     # **판정 정확도** — 계기판 8종과 별도다(갭 spec-s7-11-14).
     "accuracy": lambda: cmd_accuracy()}[cmd]()


if __name__ == "__main__":
    # **공통 진입 함수 하나**(B99 ③) — 로그 설정 · 화면 전체를 명령 로그로 · 실행 머리/끝 줄
    from cli import _entry
    sys.exit(_entry.main_module("cli.platform", main))
