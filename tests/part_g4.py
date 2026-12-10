# -*- coding: utf-8 -*-
"""G4 완료판정 — 정지점 4의 어서션을 실행 가능한 검사로.

  2′  : 질의 4단 + 이원 근거 채널 (queries.json 12문항 · 2홉 도달 · flow 특례
        · 링킹 미스 로그) + **순서 파생 3분기와 해상도 표기**(D-44 · CH5 5.1 규약 8)
  3′  : 품질층 = 신규 층 등록 절차의 첫 검증 대상(J10) — 수동 config 경로.
        causes 사슬 · cross 질의 · **Q1~8 회귀 무오염**(§8-6 채널분리)
  3.5′: 재인입 회귀 — 노드 중복 0 · provenance 복원 · run.py all 2회 동일 그래프

사용: python tests/test_query.py g4   (합친 스위트 test_query의 조각 — B131 ④)
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.llm import gateway as _iso                              # noqa: E402
_iso.isolate()   # 시험은 셸 환경과 무관하게 격리 환경에서 돈다 (B111 ① · doctor와 같은 함수 · core의 다른 모듈보다 먼저)

from cli import query as R                              # noqa: E402
from core.query import query as Q                             # noqa: E402
from core.state import init
from core import paths as _P               # 상태 자리는 한 모듈이 안다 (B78 1a)
from core.state import store                                  # noqa: E402
from core.state.bootstrap import bootstrap, load_config, open_graph   # noqa: E402
from core.build.extract import EXTRACT_DIR                    # noqa: E402
from core.build.entry import finalize, run_document                  # noqa: E402

allok = True


def show(label, ok, detail=""):
    global allok
    allok &= bool(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  — {detail}" if detail else ""))
    return bool(ok)


def load(name):
    return json.loads((ROOT / "tests" / "fixtures" / "parsed" / name).read_text(encoding="utf-8"))


DOCS = ["CP01", "PFMEA01", "PPT01", "PPT02", "PPT03", "QPPT01"]
QUERIES = json.loads((ROOT / "tests" / "fixtures" / "queries.json").read_text(encoding="utf-8"))


def full_run():
    init.init(fresh_=True, all_=True)          # 클린의 정의는 진입점이 갖는다 (문서 7 §7.6-4)
    for lay in ("process", "quality"):
        bootstrap(lay, echo=False)
    for d in DOCS:
        run_document(load(f"{d}.json"))
    finalize()                          # 빌드 말미 패스 — 전역 재평가는 여기서 돈다


full_run()
P, QG = open_graph("process"), open_graph("quality")
CFG = load_config("process")

# ============================================================ 2′
print("\n■ 2′ — 질의 4단 + 이원 근거 채널 (CH5 5.1·5.2)")
results = {q["id"]: R.answer(q["q"]) for q in QUERIES["queries"]}
bad = [(q["id"], q["expected_path"], results[q["id"]]["path"])
       for q in QUERIES["queries"] if results[q["id"]]["path"] != q["expected_path"]]
show("queries.json 12문항이 expected_path대로 응답", not bad, str(bad))

# 기대 변경(B198 ⓕ — 펼친 흐름): 상위 흐름 × 줄기 안 흐름을 한 줄로(저장 0) · 흐름 밖(@unordered · @noflow)은 줄 끝에 이름과 함께
_flow = results[5]["facts"]
show("B198 ⓕ 펼친 흐름 — 「노칭 › 마지막 세부 공정 → 스태킹 › 첫 세부 공정」이 한 줄에 · 흐름 밖 표시",
     len(_flow) == 1 and "노칭 › 전극 리와인딩 → 스태킹 › 적층" in _flow[0]
     and "흐름 밖 2(스태킹 › 분리막 공급 · 스태킹 › 전극 시트 공급)" in _flow[0],
     str(_flow)[:300])

# 2홉 도달: 공정 →(part_of 하향)→ 설비 →(has_property)→ 인자. 프론티어 전파의 실증.
show("2홉 도달 — part_of 하향으로 닿은 설비의 has_property 인자까지 수집",
     any("스태커의 관리인자" in f for f in results[4]["facts"]),
     str([f for f in results[4]["facts"] if "관리인자" in f][:2]))

show("링킹 미스 로그 기록 (하이브리드 도입 판정 데이터 — 5.4)",
     store.path(store.LINK_MISS).exists()
     and "리튬이온" in store.path(store.LINK_MISS).read_text(encoding="utf-8"))
show("답변 3단 — 근거 없음은 [일반지식] 표시와 함께 답한다",
     "[일반지식" in (results[12]["note"] or "") and not results[12]["facts"])
show("질의는 읽기 전용 (P6) — 질문 표기를 사전에 배우지 않는다",
     "리튬이온 배터리" not in store.read(store.DICTIONARY, {}))
show("precedes·mirrors는 기본 확장에서 제외 (5.1 규약 4)",
     "precedes" not in (CFG["query_traverse"] or {})
     and "mirrors" not in (CFG["query_traverse"] or {}))

# ---- 순서 파생 3분기 (D-44 · 틀 §4B-A11-5) ----
print("\n■ 2′ — 순서 파생 3분기와 해상도 표기 (M2 · CH5 5.1 규약 8)")
D = QUERIES["_derived_order"]
o = {k: R.answer(v) for k, v in D.items() if not k.startswith("_")}


def fact(key):
    """순서 답만 골라 본다 — 브리지는 순서 질문에도 상시 적용되므로(명세 §8-6)
    같은 답변에 걸침 사실이 함께 실린다. 그 딸림은 정상이고 판정 대상이 아니다."""
    return " / ".join(f for f in o[key]["facts"]
                      if "다음 공정" in f or "순서 정보 없음" in f)


show("① 자기 선언 — 그대로 답하고 해상도를 덧붙이지 않는다",
     fact("self") == "노칭 다음 공정은 스태킹이다", fact("self"))
show("② 부모 파생 — 자기 선언이 없으면 부모의 후속 · 파생 답에 **해상도 표기** (극성 하강 없음 — 기대 변경 B198)",
     "패키징" in fact("derived") and "(탭용접 기준)" in fact("derived"), fact("derived"))
show("③ 조상까지 선언이 없으면 '순서 정보 없음' (추측 금지)",
     "순서 정보 없음" in fact("none"), fact("none"))

# ============================================================ 3′
print("\n■ 3′ — 품질층 = 신규 층 등록 절차의 첫 검증 대상 (J10 · 수동 config 경로)")
reg = store.read(store.REGISTRY, {})
show("품질층이 registry에 등록됨 (status=registered)",
     reg.get("quality", {}).get("status") == "registered", str(sorted(reg)))
show("등록 후에도 builtin 층은 공정층 1개",
     sum(1 for v in reg.values() if v["status"] == "builtin") == 1,
     str([k for k, v in reg.items() if v["status"] == "builtin"]))
show("층 등록에 코드가 없다 — config가 선언한 관계·카테고리로 registry가 선다",
     set(reg["quality"]["relations"]) == set(load_config("quality")["relations"]))

qcanon = {n["canonical"] for n in QG.nodes.values()}
# 기대 변경(B171 — 고장은 공정 경로 이름 · 「절연 파괴」는 노칭의 고장 모드(R3)와 스태킹의 원인(R4)이라 두 노드 · 사슬은 공정마다)
_chain = (("노칭::이물 유입", "노칭::절연 파괴"), ("스태킹::절연 파괴", "스태킹::내부 단락"))
show("causes 사슬 존재 — 노칭 「이물 유입 → 절연 파괴」 · 스태킹 「절연 파괴 → 내부 단락」(공정이 다르면 다른 노드)",
     {x for pair in _chain for x in pair} <= qcanon
     and all(any(QG.get(e["src"])["canonical"] == s and QG.get(e["dst"])["canonical"] == d
                 for e in QG.edges if e["rel"] == "causes") for s, d in _chain))
show("cross 9번 — occurs_in 역방향으로 노칭의 Failure들이 나온다",
     len([f for f in results[9]["facts"] if "공정에서 발생" in f]) >= 3,
     str([f for f in results[9]["facts"] if "공정에서 발생" in f][:2]))
show("cross 10번 — affects 역방향 직접 결과 + 수집 노드 간 causes 문장화",
     any("(으)로 이어질 수 있다" in f for f in results[10]["facts"])
     and any("원인이 될 수 있다" in f for f in results[10]["facts"]))
show("걸침 엣지는 출발 층(품질층) 템플릿으로 문장화 (§8-R4)",
     any("공정에서 발생한다" in f for f in results[9]["facts"]))

# ---- Q1~8 회귀 무오염 (§8-6 채널분리) ----
# 브리지를 끈 상태(= 단계 2 baseline)와 켠 상태를 대조한다. 1홉은 딸림 자체를 막지
# 못하므로(명세 §8-6) 판정은 "Failure가 안 딸려온다"가 아니라 **"직접 근거가 밀려나지
# 않는다"**다 — 브리지는 tier2로만 들어오고 잘림은 바깥부터다.
_real = Q.bridge
Q.bridge = lambda *a, **k: ({}, [])
base = {q["id"]: R.answer(q["q"]) for q in QUERIES["queries"][:8]}
Q.bridge = _real


def tier1(res):
    return {c["chunk_id"] for c in res["chunks"] if c["tier"] == 1}


drift = [q["id"] for q in QUERIES["queries"][:8]
         if base[q["id"]]["path"] != results[q["id"]]["path"]
         or tier1(base[q["id"]]) != tier1(results[q["id"]])]
show("Q1~8 회귀 무오염 — cross-layer on/off에서 경로·직접 근거 동일",
     not drift, str(drift))
show("브리지 유래 근거는 tier2로만 들어온다 (직접 근거를 밀어내지 않는다)",
     all(c["tier"] == 2 for r in results.values() for c in r["chunks"]
         if c["doc_id"] == "PFMEA01" and r is not results[9]))

# ============================================================ 3.5′
print("\n■ 3.5′ — 재인입 회귀 (노드 유일성 P4)")
before_n = len(P.nodes)
before_prov = {n["canonical"]: sorted(n["provenance"]) for n in P.nodes.values()}
for d in DOCS:
    run_document(load(f"{d}.json"))
finalize()
P2 = open_graph("process")
show("재인입 후 노드 수 불변 (중복 0)", len(P2.nodes) == before_n,
     f"{before_n} → {len(P2.nodes)}")
show("사전 재매칭으로 provenance 복원 (잃은 출처 0)",
     all(set(before_prov.get(n["canonical"], [])) <= set(n["provenance"])
         for n in P2.nodes.values()),
     str([n["canonical"] for n in P2.nodes.values()
          if not set(before_prov.get(n["canonical"], [])) <= set(n["provenance"])][:3]))
# 큐는 조건의 화면이지 이력이 아니다 — 재인입이 같은 조건을 다시 싣지 않아야 하고
# (중복 제거), 재계산하는 쪽은 해소된 조건을 내려야 한다(self-heal). 둘 다 3.5 규약 6.
q_after = store.read(store.QUEUE, [])
for d in DOCS:
    run_document(load(f"{d}.json"))
finalize()
q_again = store.read(store.QUEUE, [])
show("재인입이 큐를 증식시키지 않는다 (중복 제거 — 3.5 규약 6)",
     len(q_again) == len(q_after), f"{len(q_after)} → {len(q_again)}")
show("미검토 작업목록은 재인입에도 보존된다 (auto_node — 재검출되지 않는 상시 조건)",
     sum(1 for x in q_again if x["kind"] == "auto_node") ==
     sum(1 for x in q_after if x["kind"] == "auto_node"),
     str(sum(1 for x in q_again if x["kind"] == "auto_node")))
show("재인입 후에도 질의 응답 동일 (판정 무오염)",
     {i: R.answer(q["q"])["path"] for i, q in
      zip([q["id"] for q in QUERIES["queries"]], QUERIES["queries"])}
     == {i: r["path"] for i, r in results.items()})

# ============================================================ 근거 정렬 결정성
print("\n■ 근거 청크 정렬 — 결정적인가 (문서 5 §5.1-6)")
# 정렬 키 셋: ①tier(1이 앞) ②parsed_at 내림차순 ③chunk_id 사전순.
# 기준이 없으면 상한 8이 **무작위 축에서** 잘리고, 그 차이는 계기판 4에 잡히지
# 않는다 — 잘린 건수는 같고 잘린 대상만 다르기 때문이다.
_runs = [tuple(c["chunk_id"] for c in R.answer("노칭에서 발생할 수 있는 불량은?")["chunks"])
         for _ in range(5)]
show("같은 질문 5회의 근거 청크 집합·순서가 동일하다", len(set(_runs)) == 1,
     f"{len(set(_runs))}가지")
_res = R.answer("노칭에서 발생할 수 있는 불량은?")
_tiers = [c.get("tier") for c in _res["chunks"]]
show("tier1이 항상 tier2보다 앞이다 (정렬은 tier 안에서만)",
     _tiers == sorted(_tiers), str(_tiers))

# ============================================================ 관측 창구
print("\n■ 관측 창구 — 문서가 「직접 열람」이라 적은 자리에 명령이 있는가 (문서 7 §7.8)")
import subprocess as _sp2                                       # noqa: E402
def _run(*a):
    return _sp2.run([sys.executable, str(ROOT / "run.py"), *a],
                    capture_output=True, text=True, cwd=str(ROOT), stdin=_sp2.DEVNULL)

_ls = _run("show", "log")
show("show log — 로그 4종 요약이 돈다", _ls.returncode == 0
     and all(k in _ls.stdout for k in ("defects", "gate", "link_miss", "truncated")))
show("show log gate — 게이트 거부를 연다 (큐가 아니라 관측 신호)",
     _run("show", "log", "gate").returncode == 0)
show("show log link_miss / truncated — **두 계기판 로그를 각각** 연다",
     _run("show", "log", "link_miss").returncode == 0
     and _run("show", "log", "truncated").returncode == 0)
_se = _run("show", "extract")
show("show extract — 상태가 아니라 **내용**을 연다 (계약 B)",
     _se.returncode == 0 and "청크" in _se.stdout
     and _run("show", "extract", "PPT02").returncode == 0
     and "부착" in _run("show", "extract", "PPT02").stdout)
# **문자열 "cdn"을 세지 않는다.** 노드 id가 ULID(Crockford base32)라 26자 안에
# "CDN"이 우연히 들어간다 — 실측: 20회 중 1회 `01M10DM4QSCDN9YQP6PC35RADS`.
# 그 어서션은 무작위로 붉어져 526 기준선을 흔들었다. 재는 것은 이름이 아니라
# **바깥을 부르는 행위**다(§7.8 — 사내망에서 화면이 비어 뜨는 것을 막는 요구).
_EXTERNAL = ("http://", "https://", "//cdn", "@import", "fetch(",
             "xmlhttprequest", "<script src", "<link ")
_html = _P.export() / "graph.html"
_hrc = _run("export", "html").returncode
_htxt = _html.read_text(encoding="utf-8").lower() if _html.exists() else ""
show("export html — 실물 파일을 낸다 (외부 자원 호출 0)",
     _hrc == 0 and _html.exists()
     and not [m for m in _EXTERNAL if m in _htxt],
     "" if _html.exists() else "파일 없음")
show("export mermaid quality — **빈 출력을 성공으로 내지 않는다**",
     _run("export", "mermaid", "quality").returncode != 0)
show("export mermaid cross — 걸침 관계를 층 구분과 함께 그린다",
     "occurs_in" in _run("export", "mermaid", "cross").stdout)


# ── B52 ① `query --json` 출력 계약 (문서 5 §5.2-6) ─────────────────────────
print("\n[B52 ①] query --json — 답 묶음 출력 계약")

from core.llm import gateway as llm_mod                                  # noqa: E402
from cli.export import _world, build_html, graph_data            # noqa: E402

_w = _world()


def _raises(fn):
    try:
        fn()
    except BaseException:                                        # noqa: BLE001
        return True
    return False

_J = {q["q"]: R.as_json(R.answer(q["q"])) for q in QUERIES["queries"]}
_T = {q["q"]: R.generate(R.answer(q["q"])) for q in QUERIES["queries"]}


def _count(text, marker):
    return sum(1 for ln in text.split("\n") if ln.strip().startswith(marker))


# **두 출력이 같은 것을 세는가**가 이 계약의 전부다. 화면(JSON)이 사람이 읽은
# 텍스트보다 넓거나 좁으면 「이 답의 근거」가 거짓이 된다.
_bad_f = [q for q, j in _J.items() if len(j["facts"]) != _count(_T[q], "[그래프 사실]")]
_bad_c = [q for q, j in _J.items() if len(j["chunks"]) != _count(_T[q], "[문서 근거]")]
_bad_p = [q for q, j in _J.items() if f"[경로] {j['path']}" not in _T[q]]
_bad_l = [q for q, j in _J.items()
          if j["linked"] and f"[링킹] {', '.join(j['linked'])}" not in _T[q]]
show(f"--json facts 건수 = 텍스트 [그래프 사실] 줄 수 (12문항)", not _bad_f, str(_bad_f[:2]))
show(f"--json chunks 건수 = 텍스트 [문서 근거] 줄 수 (12문항)", not _bad_c, str(_bad_c[:2]))
show(f"--json path = 텍스트 [경로] (12문항)", not _bad_p, str(_bad_p[:2]))
show(f"--json linked = 텍스트 [링킹] (12문항)", not _bad_l, str(_bad_l[:2]))

# `linked`(문자열)를 지우지 않았고, `linked_nodes`가 그것과 같은 것을 가리킨다.
_ln_ok = all(len(j["linked_nodes"]) == len(j["linked"])
             and all(f"{n['layer']}:{n['canonical']}" == s
                     for n, s in zip(j["linked_nodes"], j["linked"]))
             for j in _J.values())
show("linked_nodes = linked와 같은 수·같은 순서 (옛 키를 지우지 않았다)", _ln_ok)

_G = {i for g in _w.values() for i in g.nodes}
_nid_ok = all(n["node_id"] in _G for j in _J.values() for n in j["linked_nodes"])
show("linked_nodes[].node_id가 실제 그래프 노드다 (화면이 칠할 수 있다)", _nid_ok)

show("--json 묶음에 answer(생성된 답 텍스트)가 실린다",
     all(isinstance(j.get("answer"), str) and j["answer"] for j in _J.values()))

# **stdout에는 묶음 하나뿐**이다 — 모드 줄이 섞이면 파이프가 깨진다.
_jr = _run("query", "노칭 다음 공정은?", "--json", "--allow-mock")
try:
    _jp = json.loads(_jr.stdout)
except Exception as _e:                                          # noqa: BLE001
    _jp, _e = None, _e
show("run.py query --json — stdout이 JSON 한 덩어리다 (모드 줄은 stderr)",
     _jr.returncode == 0 and isinstance(_jp, dict) and _jp.get("path") == "graph_fact",
     _jr.stdout[:80])
show("--json 모드 줄이 stderr로 간다", "모드:" in _jr.stderr and "모드:" not in _jr.stdout)

# ③ 텍스트 경로는 변하지 않았다 — 플래그가 없으면 옛 화면 그대로다.
_tr = _run("query", "노칭 다음 공정은?", "--allow-mock")
show("--json 없으면 텍스트 경로 그대로 (모드 줄 + Q. 로 시작)",
     _tr.returncode == 0 and "모드:" in _tr.stdout and "\nQ. 노칭 다음 공정은?" in _tr.stdout)

# ── B52 ② run.py viewer — 검증 뷰어 ────────────────────────────────────────
print("\n[B52 ②] run.py viewer — 그래프 위의 질의")

import threading as _th                                          # noqa: E402
import urllib.error as _ue                                       # noqa: E402
import urllib.parse as _up                                       # noqa: E402
import urllib.request as _ur                                     # noqa: E402

_pg_on = build_html(_w, query_panel=True)
_pg_off = build_html(_w, query_panel=False)

# ⓒ **같은 템플릿, 플래그 하나** — 끄면 옛 산출과 한 글자도 다르지 않아야 한다.
_exported = (_P.export() / "graph.html")
show("build_html(query_panel=False) == export html 산출 (템플릿은 하나다)",
     _exported.exists() and _exported.read_text(encoding="utf-8") == _pg_off)
_MARKS = ("qside", "highlight", "/api/query", "focusNode")
show("뷰어 HTML에 질문 패널·highlight 코드가 있다",
     all(m in _pg_on for m in _MARKS))
show("export html 산출에는 **없다** (파일 하나로 여는 산출은 물어볼 서버가 없다)",
     not [m for m in _MARKS if m in _pg_off])

# ⓔ 외부 자원 0 — 사내망에서 화면이 비어 뜨지 않는다(벤더링 · B82 ②).
_vsrc = [ROOT / "cli" / "export.py", ROOT / "cli" / "viewer" / "server.py",
         ROOT / "cli" / "viewer" / "data.py",
         ROOT / "cli" / "viewer" / "static" / "index.html",
         ROOT / "cli" / "viewer" / "static" / "app.js"]
_src = "".join(p.read_text(encoding="utf-8") for p in _vsrc if p.exists())
# **재는 것은 이름이 아니라 바깥을 부르는 행위다** — 위 `_EXTERNAL` 주석이 말한
# 그대로다. 이 파일들에는 「CDN을 쓰지 않는다」는 **문면**이 있고, 문자열 "cdn"을
# 세면 그 문면이 위반으로 잡힌다. `http://127.0.0.1` · localhost(Neo4j)도 제 자리이지 바깥이
# 아니다. 그래서 자원을 실제로 불러오는 구문과 절대 URL만 센다.
_out = [ln.strip()[:70] for ln in _src.split("\n")
        if any(m in ln.lower() for m in ("https://", "@import", "<script src=\"h",
                                         "<link href=\"h"))
        or ("http://" in ln and not any(h in ln for h in ("127.0.0.1", "{HOST}", "localhost")))
        or ('fetch("' in ln and 'fetch("/' not in ln)]
show("뷰어·export·정적 화면에 바깥 자원을 부르는 자리 0 (벤더링 · CDN 0)",
     not _out, str(_out[:2]))

# ⓑ 서버를 빈 포트에 띄워 `/api/query`가 `--json`과 같은 묶음을 내는지 대조한다.
from cli.viewer import server as VS                               # noqa: E402
_srv, _url = VS.serve(8790)
_port = int(_url.rsplit(":", 1)[1].rstrip("/"))
_th.Thread(target=_srv.serve_forever, daemon=True).start()


def _get(path, data=None, method="GET"):
    req = _ur.Request(f"http://{VS.HOST}:{_port}{path}", data=data, method=method)
    try:
        with _ur.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8")
    except _ue.HTTPError as e:
        return e.code, e.read().decode("utf-8")


try:
    _q = "노칭 다음 공정은?"
    _sc, _body = _get("/api/query?q=" + _up.quote(_q))
    _api = json.loads(_body) if _sc == 200 else {}
    show("/api/query — --json과 **키 집합이 같다**",
         _sc == 200 and set(_api) == set(_J[_q]), f"{_sc} · {sorted(set(_api) ^ set(_J[_q]))}")
    show("/api/query — 같은 질문에 같은 값 (path·facts·chunks·linked_nodes)",
         _sc == 200 and all(_api.get(k) == _J[_q][k]
                            for k in ("path", "facts", "chunks", "linked_nodes")))
    _sc_h, _body_h = _get("/api/health")
    _h = json.loads(_body_h) if _sc_h == 200 else {}
    show("/api/health — doctor 첫 줄과 같은 사실(상태 루트·모드·층·문서)",
         _sc_h == 200 and {"home", "mode", "layers", "docs"} <= set(_h)
         and _h["mode"] in ("mock", "실호출"), str(sorted(_h))[:60])
    # **그래프는 서버가 준다**(B82 ①) — HTML 안에 박힌 데이터가 아니다.
    _sc_g, _body_g = _get("/api/graph")
    _g = json.loads(_body_g) if _sc_g == 200 else {}
    _nodes_x, _edges_x = graph_data(_w)
    show("/api/graph — 노드·엣지 수가 GraphStore 층별 합과 같다",
         _sc_g == 200 and len(_g["nodes"]) == len(_nodes_x)
         and len(_g["edges"]) == len(_edges_x) and _g["layers"] == sorted(_w),
         f"{len(_g.get('nodes', []))}/{len(_nodes_x)} · {len(_g.get('edges', []))}/{len(_edges_x)}")
    show("/ — 뷰어 HTML을 낸다", _get("/")[0] == 200)
    show("q가 비면 400 (조용히 빈 답을 내지 않는다)", _get("/api/query?q=")[0] == 400)
    show("그 밖의 경로는 404", _get("/nope")[0] == 404)
    # **쓰기 라우트는 동의어 둘뿐** — 그 밖의 POST는 501(고침 B200 ⓔ — 옛 「do_POST가 없다」)
    show("쓰기 라우트 둘 밖의 POST는 501로 거절된다",
         _get("/", data=b"{}", method="POST")[0] == 501
         and VS.Handler.WRITES == ("/api/aliases/review", "/api/aliases/approve"))
finally:
    _srv.shutdown()
    _srv.server_close()

show("--port 뒤 번호가 없으면 멈춘다 (조용히 기본 포트로 가지 않는다)",
     _raises(lambda: V.main(["--port"])))


# ── B54 BM-25 대조군 (문서 5 — 골든셋 채점기는 은퇴 B235) ────────────────────
print("\n[B54] BM-25 상시 대조군")

import ast as _ast                                                # noqa: E402
from core.query import bm25 as _bm                                      # noqa: E402

# ③ **대조군의 정의는 「무엇을 안 읽는가」다** — 그래프·사전·골격을 읽으면
# 대조군이 아니라 이 시스템의 일부가 되어 비교의 뜻이 사라진다.
_src = (ROOT / "core" / "query" / "bm25.py").read_text(encoding="utf-8")
_imported = set()
for _n in _ast.walk(_ast.parse(_src)):
    if isinstance(_n, _ast.ImportFrom) and (_n.module or "").startswith("core"):
        _imported |= {a.name for a in _n.names}
    elif isinstance(_n, _ast.Import):
        _imported |= {a.name.split(".")[1] for a in _n.names
                      if a.name.startswith("core.")}
show("core/query/bm25.py가 import하는 core 모듈은 store 하나다 (대조군의 정의)",
     _imported == {"store"}, str(sorted(_imported)))
show("그래프·사전·골격·임베딩·LLM을 읽지 않는다",
     not [w for w in ("graph", "dictionary", "skeleton", "matcher",
                      "embeddings", "llm") if f"core import {w}" in _src
          or f"core.{w}" in _src])
show("BM-25 상수가 한 곳에 있다 (k1·b)",
     _src.count("K1 = ") == 1 and _src.count("B = ") == 1
     and _bm.K1 == 1.5 and _bm.B == 0.75)
# 토큰화 — CJK 2-gram의 근거가 실제로 성립하는가
_t1, _t2 = set(_bm.tokens("노칭 프레스")), set(_bm.tokens("노칭프레스"))
show("CJK 2-gram — 「노칭 프레스」와 「노칭프레스」가 토큰을 공유한다",
     len(_t1 & _t2) >= 3, f"{sorted(_t1 & _t2)}")
show("영숫자는 단어로, CJK는 2-gram으로 가른다",
     "cp01" in _bm.tokens("CP01 노칭") and "노칭" in _bm.tokens("CP01 노칭"))
show("한 글자 낱말은 그 자체가 토큰이다 (2-gram이 삼키지 않는다)",
     _bm.tokens("탭 용접")[:1] == ["탭"] or "탭" in _bm.tokens("탭 용접"))
_idx = _bm.build()
show("인덱스는 청크 텍스트로 선다 (store 경유)", len(_idx.ids) > 0 and _idx.avg > 0,
     f"청크 {len(_idx.ids)} · 어휘 {len(_idx.idf)}")
_h1 = _bm.search("노칭 프레스 금형 관리", 5, index=_idx)
show("search가 상위 k를 점수 내림차순으로 낸다",
     len(_h1) == 5 and all(_h1[i][1] >= _h1[i + 1][1] for i in range(4)))
show("동점은 chunk_id로 갈라 결정적이다 (같은 입력 → 같은 출력)",
     _bm.search("노칭", 8, index=_idx) == _bm.search("노칭", 8, index=_idx))
show("docs_of가 chunk_id에서 doc_id를 뽑는다 ({doc_id}:… 계약)",
     _bm.docs_of([("CP01:abc", 1.0), ("PPT01:x-y", 0.5)]) == ["CP01", "PPT01"])
show("인덱스를 저장하지 않는다 (파생물 — P5)",
     not (_P.data() / "bm25_index.json").exists()
     and "atomic_write" not in _src and "store.write" not in _src)

_sb = _run("show", "bm25", "노칭 프레스 금형 관리", "3")
show("show bm25 — 대조군을 사람이 직접 본다",
     _sb.returncode == 0 and "대조군이다" in _sb.stdout
     and "그래프·사전·LLM을 쓰지 않는다" in _sb.stdout)


# ── B244 `export neo4j` — 그래프와 근거(값 · 문서 · 원문)를 통째로 · cypher 파일과 한 함수(창작 그래프 · 가짜 HTTP 서버 · 드라이버 0)
print("\n[B244] export neo4j — 한 함수 · 적재 차례 · 근거 · 문면")
import contextlib, http.server as _hs244, io, os as _os244, types as _ty244   # noqa: E401,E402
from cli import export as EX                                                # noqa: E402

_n244 = [{"id": "N1", "canonical": "노칭 공정", "category": "Process Step", "status": "auto", "provenance": ["DA#R1", "op:merge"],
          "attrs": {"버 높이": [{"context": {"polarity": "cathode"}, "value": 30, "provenance": ["DA#R2"]},
                               {"context": {"polarity": "anode"}, "value": 20, "provenance": ["DB#R5", "op:fix"]}],
                    "규격": [{"context": {}, "value": [1, 2], "provenance": ["op:set"]}]}, "_also": ["Unit-Kind"]},
         {"id": "N2", "canonical": "금형", "category": "Part", "status": "auto", "provenance": ["DB#R5"]},
         {"id": "N3", "canonical": "옛 금형", "category": "Part", "status": "auto", "merged_into": "N2", "provenance": ["DA#R9"]}]
_e244 = [{"src": "N2", "dst": "N1", "rel": "part-of link", "status": "auto", "provenance": ["DB#R5"]},
         {"src": "N1", "dst": "N2", "rel": "part-of link", "status": "deleted_by_user"}, {"src": "N3", "dst": "N1", "rel": "uses", "status": "auto"}]
_data244 = {store.CHUNKS: {"chunks": {"DA:1": {"doc_id": "DA", "text": "노칭 버 높이 30", "section": "S1", "source_locator": "R1", "process_ref": "노칭"},
                                      "DB:1": {"doc_id": "DB", "text": "금형 교체", "section": "S2", "source_locator": "R5"}},
                           "describes": [{"chunk_id": "DA:1", "node_id": "N1"}, {"chunk_id": "DB:1", "node_id": "N3"}]},
            store.DOC_REGISTRY: {"DA": {"doc_type": "cp", "revision": "R1", "first_ingested_at": "t", "source_path": "/x/사내/DA.xlsx"}}}
_keep244 = (EX._world, EX.store, EX._also_of, EX.BATCH)
EX._world, EX._also_of, EX.BATCH = (lambda: {"process": _ty244.SimpleNamespace(nodes={n["id"]: n for n in _n244}, edges=_e244)}), (lambda n: {"also": n["_also"]} if n.get("_also") else {}), 2
EX.store = _ty244.SimpleNamespace(read=lambda k, d=None: _data244.get(k, d), CHUNKS=store.CHUNKS, DOC_REGISTRY=store.DOC_REGISTRY)
_R244 = EX.rows()
_c244 = EX.cmd_cypher([str(_P.export("b244.cypher"))])
_f244 = _P.export("b244.cypher").read_text(encoding="utf-8")
_vals = [v["props"] for v in _R244["value"]]
show("B244 ⓐ ⓒ 한 함수 · 근거 — 파일과 적재가 같은 행 · 공백 · 하이픈 이름은 역따옴표 · attrs_json 0 · 값 항목 = Value(같은 이름 맥락 둘) · 출처 문서마다 · "
     "op: 출처는 문서 0 · 툼스톤 노드 · 사람 삭제 엣지 · 지운 노드를 가리키는 describes 0 · 겸 노드는 라벨 둘",
     _c244 == 0 and ":`Node`:`Process Step`:`Unit-Kind`" in _f244 and "[x:`part-of link`]" in _f244 and "attrs_json" not in _f244
     and [len(_R244[k]) for k in ("node", "value", "doc", "chunk", "edge")] == [2, 3, 2, 2, 1]
     and sorted(v["polarity"] for v in _vals if v["name"] == "버 높이") == ["anode", "cathode"] and {"name": "규격", "value": "[1, 2]", "provenance": ["op:set"]} in _vals
     and [v["docs"] for v in _R244["value"]] == [["DA"], ["DB"], []] and _R244["node"][0]["docs"] == ["DA"]
     and [c["nodes"] for c in _R244["chunk"]] == [["N1"], []] and {"doc_id": "DA", "doc_type": "cp", "revision": "R1", "first_ingested_at": "t", "source": "DA.xlsx"} in _R244["doc"],
     f"{_R244}"[:900])
_got244, _mode244 = [], {"wipe": [2, 0], "code": 200, "err": None}


class _H244(_hs244.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        st = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["statements"][0]
        _got244.append((self.path, self.headers.get("Authorization"), st["statement"], len((st.get("parameters") or {}).get("rows") or [])))
        n = _mode244["wipe"].pop(0) if st["statement"].startswith("MATCH (n) WHERE") and _mode244["wipe"] else 0
        body = json.dumps({"results": [{"data": [{"row": [n]}]}], "errors": [{"message": _mode244["err"]}] if _mode244["err"] else []})
        self.send_response(_mode244["code"])
        self.end_headers()
        self.wfile.write(body.encode())


_srv = _hs244.ThreadingHTTPServer(("127.0.0.1", 0), _H244)
_th.Thread(target=_srv.serve_forever, daemon=True).start()


def _neo244(*args, env=None):
    old = {k: _os244.environ.get(k) for k in ("NEO4J_URL", "NEO4J_PASSWORD")}
    _os244.environ.update(env or {"NEO4J_URL": f"http://127.0.0.1:{_srv.server_port}", "NEO4J_PASSWORD": "시험"})
    try:
        with contextlib.redirect_stdout(io.StringIO()) as b:
            rc = EX.cmd_neo4j(list(args))
        return rc, b.getvalue()
    except SystemExit as e:
        return 1, str(e)
    finally:
        [_os244.environ.pop(k, None) if v is None else _os244.environ.__setitem__(k, v) for k, v in old.items()]


_ok244 = _neo244()
_kinds = [next(k for k, m in (("wipe", "MATCH (n) WHERE"), ("con", "CONSTRAINT"), ("value", "HAS_VALUE"), ("doc", "(x:`Doc`)"), ("node", "(x:`Node`"),
                                ("chunk", "(x:`Chunk`)"), ("edge", "")) if m in q) for _p, _a, q, _k in _got244]
show("B244 ⓑ 적재 — 지움(0이 될 때까지) → 제약 → 문서 → 노드 → 청크 → 값 → 엣지 차례 · /db/neo4j/tx/commit · Basic 인증 · 묶음 ≤ 2 · 종류별 합 = 행 · 끝 줄",
     _ok244[0] == 0 and [k for i, k in enumerate(_kinds) if not i or _kinds[i - 1] != k] == ["wipe", "con", "doc", "node", "chunk", "value", "edge"]
     and _kinds.count("wipe") == 2 and {p for p, *_r in _got244} == {"/db/neo4j/tx/commit"} and all(str(a).startswith("Basic ") for _p, a, *_r in _got244)
     and max(k for *_r, k in _got244) <= 2 and [sum(k for (*_r, k), x in zip(_got244, _kinds) if x == t) for t in ("doc", "node", "chunk", "value", "edge")] == [2, 2, 2, 3, 1]
     and "[neo4j] 노드 2 · 값 3 · 문서 2 · 청크 2 · 엣지 1" in _ok244[1] and "/browser/" in _ok244[1], f"{_kinds} · {_ok244[1][-300:]}")
_got244.clear()
_mode244.update(code=401)
_bad = [_neo244(env={"NEO4J_PASSWORD": ""}), _neo244(env={"NEO4J_URL": "http://127.0.0.1:9", "NEO4J_PASSWORD": "p"}), _neo244()]
_mode244.update(code=200, err="Invalid input 'X'")
_bad += [_neo244(), _neo244("--dry-run")]
_n244[1]["category"], _sent = "Value", len(_got244)
_bad.append(_neo244())
show("B244 ⓓ 문면 — 비밀번호 없음(칠 줄) · 연결 거부(Desktop Start · 포트) · 401(NEO4J_PASSWORD) · 문법 오류(그 문장) · 고정 이름 충돌(적재 0) · --dry-run 접속 0",
     "NEO4J_PASSWORD" in _bad[0][1] and "Neo4j Desktop에서 DBMS를 Start" in _bad[1][1] and "인증 실패" in _bad[2][1]
     and "문장 오류 — Invalid input 'X'" in _bad[3][1] and "고정 이름" in _bad[5][1] and "'Value'" in _bad[5][1] and len(_got244) == _sent
     and _bad[4][1].startswith("[neo4j] 시험 — 접속 0"), " ‖ ".join(b[1][:120] for b in _bad))
_srv.shutdown()
EX._world, EX.store, EX._also_of, EX.BATCH = _keep244

print("\n" + "=" * 62)
print("전체 결과:", "PASS — G4 완료판정 충족" if allok else "FAIL")
sys.exit(0 if allok else 1)
