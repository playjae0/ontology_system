# -*- coding: utf-8 -*-
"""G3 완료판정 — 정지점 3의 어서션을 실행 가능한 검사로.

  1c′·1d′ : 기존 1c·1d 판정 전 항목의 계약 v2 재통과 + coord_mismatch 1건(C11)
  n3      : S2(추출) + S13(attach 청크 밖 해소) + 구축 2회 재실행 시 추출 미재호출
  n4      : S3(게이트 K1~K4) + 회귀(PFMEA causes·affects·occurs_in·controlled_by 전부 커밋)

사용: python tests/test_g3.py
"""
from __future__ import annotations

import contextlib as _ctx
import io as _io
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.llm import gateway as _iso                              # noqa: E402
_iso.isolate()   # 시험은 셸 환경과 무관하게 격리 환경에서 돈다 (B111 ① · doctor와 같은 함수 · core의 다른 모듈보다 먼저)

from core.state import init, store                                   # noqa: E402
from core import paths as _P               # 상태 자리는 한 모듈이 안다 (B78 1a)
from core.state.bootstrap import bootstrap, load_config, open_graph   # noqa: E402
from core.build.build import Builder                           # noqa: E402
from core.build.extract import EXTRACT_DIR                     # noqa: E402
from core.build.entry import finalize, run_document                   # noqa: E402
from core.build.naming import base_name_of as _BN3, scope_of as _SO3  # noqa: E402 — 부모 경로 · 맨 이름 칸(B142 ⑤)

allok = True


def show(label, ok, detail=""):
    global allok
    allok &= bool(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  — {detail}" if detail else ""))
    return bool(ok)


def load(name):
    return json.loads((ROOT / "tests" / "fixtures" / "parsed" / name).read_text(encoding="utf-8"))


DOCS = ["CP01", "PFMEA01", "PPT01", "PPT02", "PPT03", "QPPT01"]


def full_run():
    init.init(fresh_=True, all_=True)          # 클린의 정의는 진입점이 갖는다 (문서 7 §7.6-4)
    for lay in ("process", "quality"):
        bootstrap(lay, echo=False)      # 파생 흐름 출력은 사람 대조용 — 판정은 test_g1_g2
    from core.state import provisional_hand as _PH
    _PH.seed("시험", "레이저노칭", "조립")   # 사람이 「새로」(고침 B196 ① — 문 · 사람 없는 실행은 세우지 않는다)
    flags = {}
    for d in DOCS:
        _, _, extracted = run_document(load(f"{d}.json"))
        flags[d] = extracted
    finalize()                          # 빌드 말미 패스 — 전역 재평가는 여기서 돈다
    return flags


def q(kind):
    return [x for x in store.read(store.QUEUE, []) if x["kind"] == kind]


def canon(g):
    return {n["canonical"] for n in g.nodes.values()}


flags = full_run()
P = open_graph("process")
Q = open_graph("quality")
# 짝 키 정규화(F3 하향 연쇄)를 직접 호출해 보기 위한 도구 인스턴스 — 그래프는 안 건드린다.
BLD = Builder(P, load_config("process"), None, "TEST", "process")

# ============================================================ 1c′ (정형·공정층)
print("\n■ 1c′ — 정형 인입 (계약 v2 정합)")
show("Unit 노드 생성", any(n["category"] == "Unit" for n in P.nodes.values()))
show("Property 노드 생성", any(n["category"] == "Property" for n in P.nodes.values()))
rel = Counter(e["rel"] for e in P.edges)
show("has_property 엣지 생성", rel["has_property"] > 0, str(rel["has_property"]))
show("part_of 엣지 생성 (설비→세부공정)", rel["part_of"] > 7, str(rel["part_of"]))

show("C4 spec_conflict 1건 (같은 context 그룹, 다른 값)",
     len(q("spec_conflict")) == 1, str([x["reason"] for x in q("spec_conflict")]))
alig = [n for n in P.nodes.values() if n["canonical"].endswith("적층 정렬도")]
specs = alig[0]["attrs"]["spec"] if alig else []
show("C7 병렬 항목 (context 상이 → 충돌 아님)",
     len(specs) == 2 and {json.dumps(s["context"], sort_keys=True) for s in specs}
     == {'{"model": "M1"}', '{"model": "M2"}'},
     str([s["context"] for s in specs]))

# 기대 변경(B198 — 극성은 값의 한정어 · 노드를 가르지 않는다): C1(both) · C8(cathode) · C9(anode)의 「노칭 프레스 · 노칭 정밀도」는
# 노드 하나 · 값 셋(context.polarity 없음 · cathode · anode) · 값 충돌 0(같은 context끼리만) — 완료판정 ⓒ
from core.build import polarity as _PB3                     # noqa: E402
_np = [n for n in P.nodes.values() if n["canonical"] == "노칭::노칭 프레스::노칭 정밀도"]
_sp = (_np[0]["attrs"].get("spec") or []) if _np else []
show("B198 ⓒ 같은 관리항목 · anode · cathode · 빈칸 행 → 노드 하나 · 값 셋(context.polarity anode · cathode · 없음) · 값 충돌 0",
     len(_np) == 1 and len([c for c in canon(P) if c.endswith("노칭 정밀도")]) == 1
     and sorted(str(_PB3.of_value(x)) for x in _sp) == ["None", "anode", "cathode"]
     and not [x for x in q("spec_conflict") if x["payload"].get("node_id") == (_np[0]["id"] if _np else None)],
     str([(x.get("context"), x.get("value")) for x in _sp]))
show("B198 짝 기구 0 — mirrors 엣지 0 · 큐 mirror_asymmetry 0", rel["mirrors"] == 0 and not q("mirror_asymmetry"),
     f"{rel['mirrors']} · {len(q('mirror_asymmetry'))}")

# B198 ⓓ 보이는 극성(엣지 · 노드 공용 — 결정 2-6): 함수 하나 · 출처 집합 · 회수 뒤 남은 출처로 · 극성 없는 엣지는 칸 없음
_F = _PB3.FIELD


def _vis(*pols):
    provs = [f"D#{i}" for i in range(len(pols))]
    return _PB3.visible({"provenance": provs, _F: {p: v for p, v in zip(provs, pols) if v}})


_all_e = list(P.edges) + list(Q.edges)
_polar = [e for e in _all_e if e.get(_F)]
_two = next((e for e in _polar if len(set(e.get("provenance") or [])) > len(e[_F])          # 극성 없는 출처가 낀 엣지(공통)
             and len(set(e[_F].values())) == 1), None)                                    # · 극성 출처는 한 극성
_wd = dict(_two or {})
if _two:                                                   # 한 문서 회수 — 극성 없는 출처를 빼고 다시 센다(재인입 회수와 같은 함수)
    _wd["provenance"] = [x for x in _two["provenance"] if x in _two[_F]]
    _PB3.stamp(_wd)
show("B198 ⓓ 보이는 극성 — anode만 → anode · anode + cathode → 공통 · anode + 빈칸 → 공통 · 차례 무관 · 회수 뒤 남은 출처로 다시 · "
     "극성 없는 출처뿐인 엣지 · 노드는 칸 없음",
     _vis("anode") == "anode" and _vis("anode", "anode") == "anode" and _vis("anode", "cathode") is None
     and _vis("cathode", "anode") is None and _vis("anode", None) is None and _vis(None, "anode") is None
     and _two is not None and _PB3.visible(_two) is None and _PB3.visible(_wd) in _PB3.axis()
     and all(_F not in x for x in _all_e + list(P.nodes.values()) + list(Q.nodes.values())
             if not any(_PB3.of_prov(p) for p in x.get("provenance") or [])),
     f"극성 칸 엣지 {len(_polar)} · 공통 사례 {(_two or {}).get('rel')} → 회수 뒤 {_PB3.visible(_wd)}")

# B198 ⓔ 질의 거르기(결정 2-10) — 「양극 … 원인」(양극 = 골격 AXIS_LABELS의 cathode 표시 이름): anode만인 엣지는 빠지고 cathode ·
# 공통은 남는다 · 공통 값에 「공통」(특정 극성 값이 공통 값을 덮지 않는다)
from core.query import query as _QQ3                     # noqa: E402
_want = _PB3.asked("양극 탭용접 불량의 원인은?")
_cfgP = load_config("process")
_cfgQ = load_config("quality")
_tplQ = _cfgQ.get("fact_templates") or {}
_line = lambda g, e: _tplQ[e["rel"]].format(src=g.get(e["src"])["canonical"], dst=g.get(e["dst"])["canonical"])   # noqa: E731
_qe = [e for e in Q.edges if e["rel"] in _tplQ and Q.get(e["src"]) and Q.get(e["dst"])]
_fa, _fc = set(_QQ3.facts(Q, set(Q.nodes), _cfgQ)), set(_QQ3.facts(Q, set(Q.nodes), _cfgQ, _want))
_only_a = [_line(Q, e) for e in _qe if _PB3.visible(e) == "anode"]
_kept = [_line(Q, e) for e in _qe if _PB3.visible(e) in (None, "cathode")]
_vc = _QQ3.facts(P, {_np[0]["id"]} if _np else set(), _cfgP, _want)
show("B198 ⓔ 질의 — 「양극 … 원인」 → anode만인 엣지는 빠지고 cathode · 공통은 남는다 · 공통 값에 「공통」",
     _want == "cathode" and _only_a and not (set(_only_a) - set(_kept)) & _fc and set(_kept) <= _fc and set(_only_a) <= _fa
     # 고침(B199 ④ — 같은 값은 극성만 다르면 한 줄 · 머리 「[공통 · 양극, …]」)
     and any(x.startswith("[공통") for x in _vc) and any(_PB3.label("cathode") in x.split("]")[0] for x in _vc)
     and not any(_PB3.label("anode") in x.split("]")[0] for x in _vc),
     f"극성 {_want} · anode만 {len(_only_a)} 빠짐 · 남음 {len(_kept)} · 값 {_vc}")
# B199 ④ 같은 값 접기(show node · 질의 값 줄 · 뷰어 한 함수) — 같은 칸 · 같은 값이 극성만 다르면 한 묶음 · 표시 이름 · 값이 다르면 따로
_fd = {k: _QQ3.fold_values(v) for k, v in (_np[0]["attrs"] if _np else {}).items()}
_tx = {k: [_QQ3.value_text(g) for g in gs] for k, gs in _fd.items()}
show("B199 ⓓ 같은 값 접기 — 측정방법 한 줄 「비전 측정기 (공통 · 양극 · 음극)」 · 값이 다른 것은 따로 · polarity=… 글자 0",
     any(t.endswith(f"(공통 · {_PB3.label('cathode')} · {_PB3.label('anode')})") for t in _tx.get("측정방법", []))
     and len(_tx.get("측정방법", [])) == 1 and sum(len(g["pols"]) for gs in _fd.values() for g in gs)
     == sum(len(v) for v in (_np[0]["attrs"] if _np else {}).values()) and not any("polarity=" in t for ts in _tx.values() for t in ts),
     str(_tx))

# B199 ⓔ 극성 칸 지키기 — 한 문서의 봉투를 못 읽게 한 뒤(구축 기억에서 빼고 parsed/ 없음) 다른 문서를 넣어 저장 → 그 문서 출처의
# 극성 칸은 지난 값 그대로(모르는 것을 공통으로 덮지 않는다) · 「극성 출처 못 읽음 1」 줄(인입 끝 · show report 한 자리)
from cli import result_screen as _RS3                         # noqa: E402
_cp_e = {e2["src"] + e2["rel"] + e2["dst"]: dict(e2[_F]) for e2 in P.edges if any(k.startswith("CP01#") for k in e2.get(_F) or {})}
_keep_rows = _PB3._ROWS.pop("CP01", None)
_PB3._FILE.pop("CP01", None)
_P.parsed("CP01.json").unlink(missing_ok=True)
with _ctx.redirect_stdout(_io.StringIO()):
    run_document(load("PPT01.json"))
_Pe = open_graph("process")
_after_e = {e2["src"] + e2["rel"] + e2["dst"]: dict(e2.get(_F) or {}) for e2 in _Pe.edges}
_un = _PB3.unread([_Pe, open_graph("quality")])
_ln_e = _RS3.reconcile_lines({"doc_id": "PPT01", "줄": [], "극성 못 읽음": _un})
show("B199 ⓔ 봉투를 못 읽는 출처의 극성 칸은 지난 값 그대로 · 「극성 출처 못 읽음 1(문서 CP01)」 · 0이면 줄 0",
     _cp_e and all(_after_e.get(k, {}).get(p) == v for k, m in _cp_e.items() for p, v in m.items())
     and _un == ["CP01"] and any(ln.strip().startswith("극성 출처 못 읽음 1(문서 CP01)") for ln in _ln_e)
     and not any("극성 출처" in ln for ln in _RS3.reconcile_lines({"doc_id": "PPT01", "줄": [], "극성 못 읽음": []})),
     f"극성 칸 엣지 {len(_cp_e)} · 못 읽음 {_un}")
if _keep_rows is not None:
    _PB3._ROWS["CP01"] = _keep_rows
P = open_graph("process")

# ★ 판정필요-5 ② — A11-9 ① 적용 범위를 스코프 카테고리로 한정 (카드 F1 v14)
_dup = [c for c, k in Counter((n["canonical"], n["category"])
                              for n in P.nodes.values()).items() if k > 1]
show("canonical 중복 0건 (스코프 없는 Unit은 F1 극성 결합을 유지한다)",
     not _dup, str(_dup))
# [B26] 옛 문장은 «Unit은 이름에 · Property는 주소에»였다 — **옛 정체성 모델**이다.
# 이제 가르는 축은 카테고리가 아니라 **스코프 대상인가**다(문서 4 §4.5-5):
# 스코프 카테고리는 주소에, 비스코프는 이름에.
from core.build.naming import scope_categories   # noqa: E402 — 이름 규칙은 공통 config(B174 — 읽는 함수 하나)
_scoped = set(scope_categories())
_bad = [n["canonical"] for n in P.nodes.values()
        if n["status"] != "seed" and n["category"] in _scoped
        and "::" not in n["canonical"]]
show("스코프 카테고리는 주소에 실린다 (B26 — Property·Unit 둘 다)",
     not _bad and {"탭용접::초음파 융착기", "탭용접::초음파 융착기::용접 강도"} <= canon(P),  # 기대 변경(B198 — 극성 인스턴스 0)
     str(_bad or sorted(c for c in canon(P) if "융착" in c)))
# B171 — 고장도 이름 규칙 카테고리(공통 config `bind_categories`): 공정이 다르면 다른 노드 · 같은 공정이면 한 노드 · 좌표 없으면 노드 0
_fails = [n for n in Q.nodes.values() if n["category"] == "Failure" and n["status"] != "seed"]
_layer = [n for n in _fails if n["canonical"].split("::")[-1] == "적층 어긋남"]
show("B171 ⓐ 같은 표기의 고장이 다른 공정 행이면 두 노드(노칭 · 스태킹의 절연 파괴) · 같은 공정이면 한 노드(스태킹 두 행의 적층 어긋남) — "
     "이름에 공정 경로 · 원형 표기는 별칭",
     {"노칭::절연 파괴", "스태킹::절연 파괴"} <= canon(Q) and len(_layer) == 1
     and _layer[0]["canonical"] == "스태킹::적층 어긋남" and "적층 어긋남" in {a["surface"] for a in _layer[0]["aliases"]},
     str(sorted(n["canonical"] for n in _fails if n["canonical"].endswith(("절연 파괴", "적층 어긋남")))))
_orph = [x for x in q("orphan_anchor") if "레이저노칭" in str(x.get("payload"))]
show("B171 ⓑ 좌표가 골격 밖인 행(R13 레이저노칭)의 고장은 그 행의 잠정 골격 노드 경로 이름 · 보류 0(기대 변경 B182 — 골격 칸은 "
     "잠정 골격 노드로 선다)",
     [n["canonical"] for n in _fails if n["canonical"].endswith("슬리팅 버")] == ["레이저노칭::슬리팅 버"] and not _orph,
     f"고장 노드 {[n['canonical'] for n in _fails if '슬리팅' in n['canonical']]} · 항목 {len(_orph)}")
show("비스코프 카테고리는 이름에 실린다 (F1 결합 유지)",
     all("::" not in n["canonical"] for n in P.nodes.values()
         if n["status"] != "seed" and n["category"] not in _scoped
         and n["category"] != "Process"),
     str(sorted({n["category"] for n in P.nodes.values()
                 if n["status"] != "seed"} - _scoped)))
# ★ M2 — D5(극성 모호)는 **구조적으로 소멸**했다(A11-6). "탭용접"은 개념 노드가
# 극성 무관 alias를 단독 소유하므로 모호하지 않고 **저해상도 부착**된다.
show("C5′ 개념 해상도 anchor('탭용접') → 개념 노드에 부착 (저해상도 부착)",
     any(n["canonical"] == "탭용접::초음파 융착기::용접 가압력" for n in P.nodes.values()))  # 기대 변경(B144 ② — 표의 관리항목은 같은 행의 설비 아래 이름)
show("C5′ 극성 모호 orphan_anchor 0건 (D5 구조 소멸)",
     not any("모호" in x["reason"] for x in q("orphan_anchor")),
     str([x["reason"] for x in q("orphan_anchor")]))
show("orphan_anchor는 닫힌 분류의 '목록 밖 이름'만 남음 (셀 부풀음 — 기대 변경 B182 · 좌표 골격 칸 레이저노칭은 잠정 골격 노드 · "
     "쌍 어긋남 행은 확인 전 보류 — 고침 B196 ②)",
     {"셀 부풀음"} == {x["payload"]["surface"] for x in q("orphan_anchor") if not x["payload"].get("pair")}
     and {x["payload"]["surface"] for x in q("orphan_anchor") if x["payload"].get("pair")} == {"노칭"},
     str(sorted({x["payload"]["surface"] for x in q("orphan_anchor")})))

# 기대 변경(B198 — 하강 부착 · 이름 결합 지움): 이름에 극성 값 0 · 노드에 옛 polarity 칸 0
show("B198 이름에 극성 0 — 축 값 마디 · 「축값 이름」 꼴 0 · 노드 polarity 칸 0",
     not [c for c in canon(P) | canon(Q) if any(x in ("cathode", "anode") or x.startswith(("cathode ", "anode "))
                                                for x in c.split("::"))]
     and not any("polarity" in n for n in list(P.nodes.values()) + list(Q.nodes.values())),
     str([c for c in canon(P) if "cathode" in c or "anode" in c]))
show("D-43 — electrode_type은 노드에 기록되지 않는다 (구조 필드 · 극성은 출처별 칸)",
     not any("electrode_type" in n for n in
             list(P.nodes.values()) + list(Q.nodes.values())))

# ★ G3 신규 — C11(좌표축) · C12(극성축). 같은 계열의 공짜 검증 둘이다.
cm = q("coord_mismatch")
show("**C11 coord_mismatch** (스태킹/노칭 — 실존하되 조상 아님)",
     any(x["payload"].get("process_group") == "스태킹" for x in cm),
     str([x["reason"] for x in cm]))
show("coord_mismatch 1건(극성 쌍 지움 — B198) · orphan_anchor로 새지 않음 (골격 밖과 구분)",
     len(cm) == 1 and all("스태킹" not in x["reason"] for x in q("orphan_anchor") if not x["payload"].get("pair")),
     str(len(cm)))

show("Property canonical이 세부공정 스코프", any("::" in c for c in canon(P)),
     str([c for c in canon(P) if "::" in c][:1]))

# ============================================================ 1d′ (비정형)
print("\n■ 1d′ — 비정형 인입")
ch = store.read(store.CHUNKS, {"chunks": {}, "describes": []})
p5 = [c for c in ch["chunks"].values()
      if c["doc_id"] == "PPT01" and c["source_locator"] == "C005"]
show("P5 linked=false 보존 (개체 없는 청크도 버리지 않는다)",
     p5 and p5[0]["linked"] is False)
# 기대값 이동 [B26]: Unit이 스코프 카테고리라 auto 노드도 좌표를 달고 선다.
show("P6 신규 entity auto 생성 + 큐 ('주액기')",
     any(n["canonical"] == "패키징::전해액 주액::주액기" and n["status"] == "auto"
         for n in P.nodes.values()) and len(q("auto_node")) > 0,
     str(sorted(c for c in canon(P) if "주액기" in c)))
show("describes 연결 생성", len(ch["describes"]) > 0, f"{len(ch['describes'])}건")

# ============================================================ n3
print("\n■ n3 — 추출 단계 분리 + 체크포인트 (CH3A 3.11)")
ck = json.loads((EXTRACT_DIR / "QPPT01.json").read_text(encoding="utf-8"))
show("S2 — extract/{doc_id}.json 생성", ck["doc_id"] == "QPPT01")
show("S2 — 3.11 스키마 그대로 (표면형만·노드 id 없음)",
     all("id" not in e and "surface" in e
         for c in ck["candidates"] for e in c["entities"]))
show("S2 — confidence 필드 없음",
     not any("confidence" in e for c in ck["candidates"] for e in c["entities"]))
show("S2 — span·오프셋 필드 없음",
     not any(k in e for c in ck["candidates"] for e in c["entities"]
             for k in ("span", "offset", "start", "end")))
show("S2 — 재현성 3입력 기록 (adapter·prompt·config_version)",
     all(ck.get(k) for k in ("adapter_version", "prompt_version", "config_version")),
     f"{ck['adapter_version']} / {ck['prompt_version']} / {ck['config_version']}")
show("S2 — 관계 후보 출력 (K1 causes)",
     any(r["rel"] == "causes" for c in ck["candidates"] for r in c["relations"]))

# S13 — attach 청크 밖 해소
show("S13 — orphan_attach 0건", len(q("orphan_attach")) == 0,
     str([x["reason"] for x in q("orphan_attach")]))
nozzle = [n for n in P.nodes.values() if "노즐 세척 주기" in n["canonical"]]
juaek = [nid for nid, n in P.nodes.items()
         if n["canonical"] == "패키징::전해액 주액::주액기"]
show("S13 — attach가 다른 청크(L1)의 개체로 붙어 has_property 생성",
     nozzle and juaek and any(
         e["src"] == juaek[0] and e["rel"] == "has_property"
         and e["dst"] == [nid for nid, n in P.nodes.items()
                          if n is nozzle[0]][0] for e in P.edges))

# S13 부정 경로 — **미해소 attach_to는 임시 노드·엣지를 만들지 않는다**(문서 7 §7.5).
# 성공 경로만 시험하면 미해소에 임시 노드를 만들거나 표면형을 그대로 엣지 끝점에
# 채우는 구현이 회귀를 통과한다 — 임시 노드 금지(문서 3)와 선언된 4경로 밖 엣지
# 금지(문서 1 I12)가 완료판정에서 걸러지지 않는다.
from core.state import fixtures as _FXR                   # noqa: E402 — 픽스처 뿌리(회귀는 스위트마다 사본 — B133)
_hint = _FXR.EXTRACT_HINTS / "S13NEG.json"
_hint.write_text(json.dumps({"S13NEG-C001": {
    "entities": [{"surface": "세척 노즐 압력", "category": "Property"}],
    "relations": [],
    "attach": [{"surface": "세척 노즐 압력", "attach_to": "존재하지않는설비ZZZ"}],
}}, ensure_ascii=False), encoding="utf-8")
_env = {"doc_id": "S13NEG", "doc_type": "ppt_process", "payload_kind": "prose",
        "source_path": "S13NEG.pptx", "revision": "R1",
        "parsed_at": "2026-01-05T00:00:00", "parser_version": "p1-1.0",
        "adapter_version": "b-1.0",
        "chunks": [{"source_locator": "S13NEG-C001", "doc_type": "ppt_process",
                    "process_group": "조립", "process_ref": "노칭",
                    "electrode_type": "both",
                    "text": "노칭 공정의 세척 노즐 압력을 관리한다.",
                    "section": "슬라이드 1", "meta": {}}]}

def _counts():
    n = e = 0
    for lay in ("process", "quality"):
        g = open_graph(lay)
        n += len(g.nodes); e += len(g.edges)
    return n, e

_n0, _e0 = _counts()
_bad = dict(_env, doc_id="S13NEG2",
            chunks=[dict(_env["chunks"][0], source_locator="S13NEG2-C001", process_ref="레이저커팅ZZ",
                         meta={"coord_unjudged": ["레이저커팅ZZ"]})])   # 좌표까지 미해소(판단을 받지 못함 — B182 보류) — 연쇄 드롭
(_FXR.EXTRACT_HINTS / "S13NEG2.json").write_text(
    json.dumps({"S13NEG2-C001": _hint and json.loads(_hint.read_text(encoding="utf-8"))["S13NEG-C001"]},
               ensure_ascii=False), encoding="utf-8")
run_document(_bad)
_n1, _e1 = _counts()
show("S13 부정 — 좌표·부착 둘 다 미해소면 엣지 증가 0 (연쇄 드롭 · 임시 노드 금지)",
     _e1 == _e0, f"엣지 {_e0} → {_e1} · 노드 {_n0} → {_n1}")
show("S13 부정 — 표면형이 엣지 끝점에 그대로 들어가지 않는다 (I12)",
     all(isinstance(x["src"], str) and x["src"] in open_graph(l).nodes
         for l in ("process", "quality") for x in open_graph(l).edges))

run_document(_env)                      # 좌표는 해소, 부착 대상만 미해소
_n2, _e2 = _counts()
_oa = q("orphan_attach")
show("S13 부정 — 미해소 attach_to가 orphan_attach로 착지 (조용히 사라지지 않는다)",
     len(_oa) >= 1 and all(x["payload"].get("attach_to") for x in _oa),
     str([x["payload"].get("attach_to") for x in _oa]))
# **임시 노드 금지**(문서 3) — 미해소 *부착 대상*의 노드를 만들지 않는다.
# 자식(Property)은 추출이 개체로 낸 것이라 정상 생성이고, 좌표 미해소 시에는
# 부모 미해소 노드로 남아 §4.5-6이 병합 후보에서 배제한다.
_names = [n["canonical"] for l in ("process", "quality")
          for n in open_graph(l).nodes.values()]
show("S13 부정 — 미해소 부착 대상의 임시 노드를 만들지 않는다 (문서 3)",
     not any("존재하지않는설비ZZZ" in nm for nm in _names))
show("S13 부정 — 규칙 B 폴백으로 좌표에 저해상도 부착 1건 (문서 4 §4.4-4)",
     _e2 - _e1 == 1, f"엣지 {_e1} → {_e2}")
# 기대 변경 [B102 ⑤]: 산문도 표처럼 **좌표 없는 스코프 개체를 만들지 않는다**(문서 4 §4.4) —
# 구판은 부모 미해소 노드로 남겼다. 재료는 그 좌표 표기의 orphan_anchor 항목이 든다.
_oa2 = [x for x in q("orphan_anchor") if x.get("doc_id") == "S13NEG2"]
show("S13 부정 — 좌표 미해소 자식은 노드로 만들지 않는다 · 재료는 orphan_anchor가 든다 (B102 ⑤)",
     not any(n["canonical"] == "세척 노즐 압력" for n in open_graph("process").nodes.values())
     and any(d.get("surface") == "세척 노즐 압력"
             for x in _oa2 for it in (x["payload"].get("items") or [x["payload"]])
             for d in it.get("dropped_entities") or []),
     f"orphan_anchor {len(_oa2)}건")
for _f in ("S13NEG", "S13NEG2"):
    (_FXR.EXTRACT_HINTS / f"{_f}.json").unlink(missing_ok=True)

# 체크포인트 재사용
before = (EXTRACT_DIR / "QPPT01.json").read_text(encoding="utf-8")
_, _, again = run_document(load("QPPT01.json"))
show("구축 2회 재실행 시 추출이 재호출되지 않음 (체크포인트)", again is False)
show("체크포인트 내용 불변",
     (EXTRACT_DIR / "QPPT01.json").read_text(encoding="utf-8") == before)

# ============================================================ n4
print("\n■ n4 — 커밋 게이트 (CH3A 3.4)")
du = q("direction_unverifiable")
dc = q("direction_conflict")
# 경로 ②(PFMEA 정형 edges)의 causes는 **커밋되는 것이 정상**이다 — 아래 회귀가 그것을
# 확인한다. 여기서 막혀야 하는 것은 경로 ③(QPPT01 추출 후보)뿐이므로 provenance로 가른다.
extract_causes = [e for e in Q.edges if e["rel"] == "causes"
                  and any(str(pv).startswith("QPPT01") for pv in e["provenance"])]
show("S3 — K1(동종 쌍 causes, 경로 ③) → direction_unverifiable, 커밋 0",
     len(du) >= 1 and not extract_causes,
     str([x["payload"]["src_canonical"] + "→" + x["payload"]["dst_canonical"]
          for x in du]))
show("S3 — direction_unverifiable에 근거 청크 동봉",
     du and du[0]["payload"].get("evidence_chunk"))
show("S3 — K2(이종 쌍 affects) → 커밋",
     any(e["rel"] == "affects" for e in Q.edges))
show("S3 — K3(방향만 반대) → direction_conflict, 자동 반전 없음", len(dc) >= 1,
     str([x["payload"]["src_canonical"] + "→" + x["payload"]["dst_canonical"]
          for x in dc]))
k4 = [c for c in ck["candidates"] if c["chunk_id"].startswith("QPPT01")
      and not c["relations"]]
show("S3 — K4(관계 없는 서술) → 후보 0 (과추출 없음)", len(k4) >= 1)

gr = store.read(store.GATE_REJECTS, {"rejects": [], "counts": {}})
show("gate_rejects.json이 큐가 아니라 로그 (사유별 건수)",
     "counts" in gr and not any(x["kind"] in ("invalid_pattern", "undeclared_relation")
                                for x in store.read(store.QUEUE, [])))

# 회귀 — 경로 ②는 무비용 통과
qrel = Counter(e["rel"] for e in Q.edges)
show("회귀 — PFMEA causes 커밋 (정형 edges의 동종 쌍은 통과)",
     qrel["causes"] > 0, str(qrel["causes"]))
show("회귀 — PFMEA affects 커밋", qrel["affects"] > 0, str(qrel["affects"]))
show("회귀 — PFMEA occurs_in 커밋 (층간 브리지)", qrel["occurs_in"] > 0,
     str(qrel["occurs_in"]))
show("회귀 — PFMEA controlled_by 커밋", qrel["controlled_by"] > 0,
     str(qrel["controlled_by"]))

# ============================================================ 기타 계약
print("\n■ 계약 준수")
show("registry에 builtin 층은 여전히 1개",
     sum(1 for v in store.read(store.REGISTRY, {}).values()
         if v["status"] == "builtin") == 1)
show("D-30 — invalid_role 결함 로그 경로 존재 (KeyError로 죽지 않음)",
     hasattr(store, "append_defect"))
# 주석·독스트링의 언급은 소비가 아니다. **읽는 문법**이 있는지를 본다.
import re as _re
_ACCESS = _re.compile(r"""(\[["']classification["']\]|get\(["']classification["']\)"""
                      r"""|\.classification\b)""")
_reads = [f"{p.name}:{i}" for p in (ROOT / "core").rglob("*.py")
          for i, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
          if _ACCESS.search(ln)]
show("D-37 — classification을 **읽는** 코드 0지점 (자리만 인정, 소비 로직 없음)",
     not _reads, str(_reads))
show("D-37 — 노드에 등급 필드 없음",
     not any("classification" in n for n in
             list(P.nodes.values()) + list(Q.nodes.values())))

# ============================================================ 계약 위반 방어
# 인입 코드는 계약 위반에 **예외로 죽지 않는다**(D-30 계보). 한 필드의 형태 오류로
# 레코드 전체·문서 전체의 정상 지식까지 잃을 이유가 없다.
print("\n■ 계약 위반 방어 (인입은 죽지 않고 큐로 표면화한다)")
bad = load("CP01.json")
bad["doc_id"] = "CPBAD"
bad["records"] = [dict(bad["records"][0], context="M1")]     # 계약은 임의 딕셔너리다
qn = len(store.read(store.QUEUE, []))
try:
    run_document(bad)
    show("스칼라 context에 예외로 죽지 않는다 (CH2 2.2 위반 · D-30 계보)", True)
except Exception as e:                                        # noqa: BLE001
    show("스칼라 context에 예외로 죽지 않는다 (CH2 2.2 위반 · D-30 계보)",
         False, f"{type(e).__name__}: {e}")
mf = [x for x in store.read(store.QUEUE, [])
      if x["kind"] == "missing_field" and x["doc_id"] == "CPBAD"]
show("계약 위반이 missing_field 큐로 표면화 (새 kind 신설 없음 — 닫힌 19종)",
     len(mf) == 1, str([x["reason"] for x in mf]))

# 엣지 끝점의 `@` 표기는 from·to 어느 쪽에도 온다. 한쪽만 해소하면 스키마가 선언한
# 엣지가 **큐도 로그도 없이 사라진다**(A-4 관통 실측 — ipqc has_property 0건).
from core.build.table import _endpoint                            # noqa: E402
_res, _ref, _g = {"설비": "N1"}, "NREF", P
show("엣지 끝점 `@process_ref`가 from·to 양쪽에서 같게 해소된다",
     _endpoint("@process_ref", _res, _ref, _g, {}, P, "T")[0] == _ref
     and _endpoint("설비", _res, _ref, _g, {}, P, "T")[0] == "N1")

# ============================================================ B26 — Unit 스코프
# **B26의 목적 그 자체**: 노칭의 커터와 탭용접의 커터는 다른 실물이다.
# 스코프가 없으면 canonical이 같아 한 노드로 병합되고 part_of가 양쪽에 걸린다
# (실측 — 좌표를 바꿔 두 번 해소해 같은 id가 나왔다 · 문서 4 §4.5-5).
print("\n■ B26 — Unit이 스코프 카테고리다 (같은 이름, 다른 공정 = 다른 노드)")
from core.state.ids import norm as _norm                              # noqa: E402
_cfg = load_config("process")
_g26 = open_graph("process")
_b26 = Builder(_g26, _cfg, None, "B26", "process")
_cut = {p: _b26.resolve_entity("커터", "Unit", "B26-1", parent_canonical=p)
        for p in ("노칭", "탭용접")}
show("★ 같은 Unit 표면형을 두 공정 좌표로 해소하면 **다른 노드**다",
     _cut["노칭"] != _cut["탭용접"],
     " / ".join(f"{k}={_g26.get(v)['canonical']}" for k, v in _cut.items()))
show("★ canonical에 각자의 공정 좌표가 실린다",
     _g26.get(_cut["노칭"])["canonical"] == "노칭::커터"
     and _g26.get(_cut["탭용접"])["canonical"] == "탭용접::커터")
# **엣지는 실물 빌드로 판정한다** — `resolve_entity`는 노드를 세울 뿐이고
# part_of는 스키마 edges 선언이 만든다(합성 호출로는 재지 못한다).
_uparents = {}
for _n in P.nodes.values():
    if _n["category"] != "Unit":
        continue
    _uparents[_n["canonical"]] = sorted(
        P.get(e["dst"])["canonical"] for e in P.edges
        if e["src"] == _n["id"] and e["rel"] == "part_of")
show("★ part_of가 **자기 좌표의 공정에만** 걸린다 (양쪽에 걸리지 않는다)",
     all(len(v) <= 1 and (not v or k.rsplit("::", 1)[0] == v[0])
         for k, v in _uparents.items()),
     str(_uparents))
show("★ 같은 이름의 Unit은 공정마다 하나 — 극성으로 갈리지 않는다 (노칭 프레스 1 · 초음파 융착기 1 — 기대 변경 B198)",
     len([c for c in _uparents if c.endswith("노칭 프레스")]) == 1
     and len([c for c in _uparents if c.endswith("초음파 융착기")]) == 1,
     str(sorted(_uparents)))

# 기대 변경(B142 ⑤ — 맨 이름 칸 base_name · 칸이 비면 이 어서션은 빈 것을 센다 — 극성 노드는 칸이 있어야 한다)
show("ⓑ 맨 이름 base_name은 자기 이름부만 — 접두를 포함하지 않는다",
     all("::" not in (_BN3(n) or "") for n in P.nodes.values()),
     str([n["canonical"] for n in P.nodes.values()
          if "::" in (_BN3(n) or "")][:3]))

# ⓒ alias·질의 — 접두 없는 표면형으로 링킹된다
_np = [n for n in P.nodes.values() if n["canonical"] == "노칭::노칭 프레스"]
show("ⓒ 스코프 노드가 접두 없는 원형 표면형을 alias로 등재한다",
     _np and "노칭 프레스" in {a["surface"] for a in _np[0]["aliases"]},
     str(sorted(a["surface"] for a in _np[0]["aliases"])) if _np else "노드 없음")
show("ⓒ 접두 없는 질의가 사전으로 링킹된다 (후보 여럿이면 후보 목록 경로)",
     len(store.read(store.DICTIONARY, {}).get(_norm("노칭 프레스")) or []) >= 1,
     str(store.read(store.DICTIONARY, {}).get(_norm("노칭 프레스"))))

# ⓓ 재인입 멱등 — 새 스코프 id로도 중복 0
_before = len(P.nodes)
full_run()
_g2 = open_graph("process")
_dup26 = [c for c, k in Counter((n["canonical"], n["category"])
                                for n in _g2.nodes.values()).items() if k > 1]
show("ⓓ 재인입이 새 스코프 id로 멱등이다 (중복 노드 0)",
     not _dup26 and len(_g2.nodes) == _before, f"{_before} → {len(_g2.nodes)} · {_dup26}")

# ── B61 ③ 인입 실패가 화면에 이유와 행을 낸다 (칸 3.1 · C14) ─────────────
# 실패의 재료는 표 인입 안전망(B265 — 필수 결측은 이제 그 행의 missing_field라 문서 실패가 아니다): 손잡이 blank_rate_gap을
# 낮춘 상태 루트에서 CP03_bad(빈 칸 8% · 등록 때 0%)가 멈춘다
print("\n■ B61 ③ — 문서 단위 실패가 화면에 뜨고 큐와 같은 재료다")
from core.state import knobs as _KN61                              # noqa: E402
_P.home().joinpath("knobs.json").write_text('{"blank_rate_gap": 0.05}', encoding="utf-8")
_KN61.apply()

from cli import ingest as _IG61                                  # noqa: E402
from cli import ingest_screen as _SCR61                          # noqa: E402
from core.state import store as _ST61                                  # noqa: E402

_before61 = [q for q in _ST61.read(_ST61.QUEUE, []) if q["kind"] == "parse_failure"]
# **블록은 사람 화면의 것이다** — 스위트 stdout에 `[FAIL]`이 섞이면 doctor가 그것을
# 스위트의 실패로 센다. 받아서 검사만 한다.
_buf61 = _io.StringIO()
with _ctx.redirect_stdout(_buf61):
    _row61 = _IG61.ingest_file(ROOT / "tests" / "fixtures" / "raw" / "CP03_bad.xlsx")
_out61 = _buf61.getvalue()
_q61 = [q for q in _ST61.read(_ST61.QUEUE, [])
        if q["kind"] == "parse_failure" and q["doc_id"] == "CP03_bad"]
# ⓑ **같은 재료다** — 화면에 찍는 것과 큐에 싣는 것이 한 재료의 두 표시다.
# 두 자리에 두 사실을 두면 하나가 낡고, 그때 사람은 화면을 믿는다.
_P.home().joinpath("knobs.json").unlink()
_KN61.reset()
_KN61.apply()
_reason61 = (_q61[0]["reason"] if _q61 else "").splitlines()[0] if _q61 else ""
_screen61 = _SCR61.fail_block("x.xlsx", "CP03_bad",
                             _SCR61.fail_rows([{"kind": "parse_failure", "reason": _reason61, "detail": {}}]), queued=1)
show("③ⓑ 화면의 FAIL 줄과 큐의 사유가 같은 재료다",
     _row61["status"] == "실패" and _q61 and "안전망" in _reason61
     and _reason61 in _out61 and _reason61 in _screen61,
     (_reason61[:60] if _q61 else "큐 0건"))
show("③ 화면 블록이 태그·doc_id·다음 줄 셋을 낸다",
     all(t in _out61 for t in ("[FAIL] P31", "CP03_bad", "▶ 다음 줄", "--revise"))
     and "[FAIL] P31" in _screen61)
# **결함 전건을 편다** — 한 줄로 합쳐 자르면 둘째 결함이 화면에서 사라진다.
show("③ validator 결함 여러 건이 각각 한 줄이 된다 (합쳐 자르지 않는다)",
     len(_SCR61.fail_rows([{"kind": "parse_failure", "reason": "r",
                           "detail": {"defects": ["A", "B", "C"]}}])) == 3)
(_P.parsed() / "CP03_bad.json").unlink(missing_ok=True)

# ============================================================ B175 같은 두 노드 · 같은 관계의 반대 방향
print("\n■ B175 반대 방향 엣지 — 구조 관계는 보류(먼저 선 것을 둔다) · 사실 관계는 공존 · 층 전부 · 대칭은 그대로")
from core.build import entry as _E175, gate as _G175          # noqa: E402
_cfg175 = json.loads(json.dumps(load_config("process")))      # 시험 안 config — 같은 카테고리 쌍의 구조 · 사실 관계(창작)
_cfg175["relations"] = list(_cfg175["relations"]) + ["causes", "paired_with"]
_cfg175["relation_patterns"] = list(_cfg175["relation_patterns"]) + [
    {"src": "Unit", "rel": "paired_with", "dst": "Unit", "symmetric": True, "정의문": "(시험) 설비가 설비와 짝이다"},
    {"src": "Unit", "rel": "part_of", "dst": "Unit", "symmetric": False, "정의문": "(시험) 설비가 설비에 속한다"},
    {"src": "Unit", "rel": "causes", "dst": "Unit", "symmetric": False, "정의문": "(시험) 설비가 설비의 원인이다"}]
_g175 = open_graph("process")
_u = {k: _g175.add_node(f"노칭::B175 {k}", "Unit", "auto", provenance=[f"B175#{k}"]) for k in "ABCD"}


def _ce175(a, rel, b, doc, prov):
    return _G175.commit_edge(_g175, _u[a], rel, _u[b], _cfg175, _G175.PATH_SCHEMA, [prov], doc,
                             src_graph=_g175, dst_graph=_g175)


def _dc175(doc):
    return [x for x in store.read(store.QUEUE, []) if x["kind"] == "direction_conflict" and x["doc_id"] == doc]


_va = (_ce175("A", "part_of", "B", "B175A", "B175A#1"), _ce175("B", "part_of", "A", "B175A", "B175A#2"))
_qa = _dc175("B175A")
show("B175 ⓐ 구조 관계(part_of — 위아래 쌍의 관계) — 반대 방향이 경로 ②로 오면 커밋 0 · direction_conflict 1 · 먼저 선 엣지의 "
     "출처가 항목에 · 먼저 선 엣지는 그대로",
     _va == (_G175.COMMIT, _G175.DIRECTION_CONFLICT) and len(_qa) == 1
     and _qa[0]["payload"]["opposite"]["provenance"] == ["B175A#1"] and _qa[0]["payload"]["provenance"] == ["B175A#2"]
     and _g175.edge(_u["A"], "part_of", _u["B"]) and not _g175.edge(_u["B"], "part_of", _u["A"]),
     f"{_va} · 큐 {len(_qa)}")
_k175 = len(_G175.COEXIST)
_E175._RUN.update(coex0=_k175, q0=store.read(store.QUEUE, []), layers0={}, env={},
                  rej0=len(store.read(store.GATE_REJECTS, {"rejects": []}).get("rejects") or []))
_vb = (_ce175("A", "causes", "B", "B175B", "B175B#1"), _ce175("B", "causes", "A", "B175B", "B175B#2"))
_rb = _E175._result(Builder(_g175, _cfg175, None, "B175B", "process"), "B175B").get("반대 방향 공존") or []
show("B175 ⓑ 사실 관계(causes) — 반대 방향이 오면 둘 다 선다 · 문서 끝 결과의 「반대 방향 공존」이 그 한 쌍(관계 · 두 출처)",
     _vb == (_G175.COMMIT, _G175.COMMIT) and not _dc175("B175B") and len(_rb) == 1 and _rb[0]["rel"] == "causes"
     and _rb[0]["new"]["provenance"] == ["B175B#2"] and _rb[0]["first"]["provenance"] == ["B175B#1"],
     str(_rb)[:160])
_gq175 = open_graph("quality")                                # 반대 엣지가 다른 층 파일에(이 빌드가 연 그래프가 아니다)
_gq175.add_edge(_u["C"], "part_of", _u["D"], "auto", ["B175C#1"])
_gq175.add_edge(_u["C"], "causes", _u["D"], "auto", ["B175C#2"])
_gq175.save()
_k175 = len(_G175.COEXIST)
_vc = (_ce175("D", "part_of", "C", "B175C", "B175C#3"), _ce175("D", "causes", "C", "B175C", "B175C#4"))
_qc, _cc = _dc175("B175C"), _G175.COEXIST[_k175:]
show("B175 ⓒ 반대 엣지가 다른 층 그래프에 있어도 같다 — 구조는 보류(먼저 선 엣지의 층) · 사실은 공존(층 전부)",
     _vc == (_G175.DIRECTION_CONFLICT, _G175.COMMIT) and len(_qc) == 1
     and _qc[0]["payload"]["opposite"]["layer"] == "quality" and len(_cc) == 1 and _cc[0]["first"]["layer"] == "quality",
     f"{_vc} · 큐 {len(_qc)} · 공존 {len(_cc)}")
_k175, _q175 = len(_G175.COEXIST), len(store.read(store.QUEUE, []))
_vd = (_ce175("A", "paired_with", "B", "B175D", "B175D#1"), _ce175("B", "paired_with", "A", "B175D", "B175D#2"))
show("B175 ⓓ 대칭 관계(symmetric 패턴 — 시험 관계)는 지금 그대로 — 양방향 커밋 · 큐 0 · 공존 0",
     _vd == (_G175.COMMIT, _G175.COMMIT) and len(_G175.COEXIST) == _k175 and len(store.read(store.QUEUE, [])) == _q175,
     str(_vd))

# B187 ⓐ ⓪(a) — B186 리뷰 고침(5ced590): 계약 JSON은 칸 값을 숫자로 실을 수 있다(엑셀 · CSV 파서는 글자로 넘긴다) — 같은 노드 거부의
# 두 표기는 관문이 글자로 적고 인입 뒤 한 화면이 그 줄로 열린다(고친 자리가 관문 한 곳이라 그 자리에서 잰다)
from cli import ops_review as _OR187                                  # noqa: E402
_v187 = _G175.commit_edge(_g175, _u["A"], "causes", _u["A"], _cfg175, _G175.PATH_SCHEMA, ["B187#1"], "B187A",
                          src_graph=_g175, dst_graph=_g175, surfaces=(18601, "B187 표기"))
_r187 = [x for x in store.read(store.GATE_REJECTS, {"rejects": []})["rejects"] if x.get("doc_id") == "B187A"]
_buf187 = _io.StringIO()
with _ctx.redirect_stdout(_buf187):
    _OR187.tables(_OR187.bundles("all"))
show("B187 ⓐ ⓪(a) 숫자 칸 표기(18601)와 다른 표기가 한 노드 — 관문 거부 기록의 두 표기가 글자 · 엣지 0 · "
     "인입 뒤 한 화면이 열리고 다섯째 묶음에 그 줄",
     _v187 == _G175.SAME_NODE and len(_r187) == 1 and _r187[0]["surfaces"] == ["18601", "B187 표기"]
     and not _g175.edge(_u["A"], "causes", _u["A"]) and "18601 ↔ B187 표기" in _buf187.getvalue(),
     f"{_v187} · 기록 {[x['surfaces'] for x in _r187]}")

print("\n" + "=" * 62)
print("전체 결과:", "PASS — G3 완료판정 충족" if allok else "FAIL")
sys.exit(0 if allok else 1)
