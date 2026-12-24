# -*- coding: utf-8 -*-
"""칸 1.5 — **attribute 기수**(B166 ① · G4L) — 표본 레코드로 attribute 열마다 「한 대상 · 한 맥락에 값 하나」를 잰다.

대상은 **구축이 그 값을 싣는 노드**다 — 붙을 대상 열의 표기를 판정 예고와 같은 길(`entry.plan_resolve` — 좌표 해소 → 하강 →
소유자 이름 부모 → `build.entity_key`)로 해소해 열쇠를 짓는다(두 번째 구현 0): 사전 · 경로 호환이 답하면 그 노드 ·
아니면 새로 설 이름(home 층과 함께) · 대상이 anchor면 골격 조회(구축과 같은 `resolve_anchor`). `contextual`이면 맥락(봉투 ∪ 레코드
— 구축과 같은 덮어쓰기)을 더한다 · 행의 극성(`electrode_type`이 축 값이면)은 늘 맥락의 한 열쇠다(구축의 `put_attribute`와 같다 —
B198). 값의 같음은 구축의 충돌 판정과 같다(통째 비교). 기수는 **문서 안**이다(문서 간은 충돌 시험의
몫 · 문서는 표본 경로로 가른다). LLM 0 · 쓰기 0(좌표 미해소는 버리는 자루). 새로 설 이름은 사전과 같은 정규화(`ids.norm`)로 잰다 ·
값의 같음은 `Builder.put_attribute`와 같은 `==`(1과 1.0은 같다 — 구조체 안의 수도). `contextual` 열에서 맥락이 딕셔너리가 아닌 행(계약 위반 — 구축은 `missing_field`
를 올리고 맥락 없이 싣는다)은 세지 않고 수만 낸다 — 그 갈림은 열의 성질이 아니라 맥락의 꼴 때문이다(D-249 ⑥).

판정 규칙(`fails`): 값이 갈리는 대상이 **둘 이상**이고 **잴 수 있는 대상(두 행 이상 나온 대상)의 절반 이상**일 때 — 열의 성질이다.
한 건의 충돌은 정보다(인입 때 spec_conflict가 사람에게 올린다).
"""
from __future__ import annotations

import json


def measure(docs, schema):
    """`docs` = `[{"doc", "env": {"context", "records"}}]` → attribute 열마다
    `{field, target, measurable, split, splits(값이 갈린 대상 표기), cases(그 대상마다 서로 다른 값의 처음 행 — B272), values · kept(서로 다른 값 · 그 가운데 그래프에
    드는 것), every(골격에 없는 공정의 대상까지 센 같은 칸들 — 관문은 보지 않는다 · 등록 화면과 인입이 본다 · B273)}` · 붙을 대상이 선언된 열만."""
    from core.build import scope_path
    from core.build.build import Builder
    from core.state.bootstrap import load_config, open_graph
    lay = (schema or {}).get("layer")
    fields = (schema or {}).get("fields") or {}
    attrs = {f: s for f, s in fields.items()
             if (s or {}).get("role") == "attribute" and s.get("attach_to_field") in fields}
    if not attrs or not lay:
        return []
    cfg = load_config(lay)
    b = Builder(open_graph(lay), cfg, None, "(G4L)", lay)
    owners = scope_path.table_owners(schema, cfg)
    return [_one(b, f, s, fields, owners, docs) for f, s in attrs.items()]


def _one(b, f, spec, fields, owners, docs):
    from core.build import polarity
    from core.state.ids import norm
    from parser.normalizer import null_marker
    af = spec["attach_to_field"]
    groups, bad_ctx = {}, 0
    for d in docs or []:
        env = d.get("env") or {}
        base = env.get("context") if isinstance(env.get("context"), dict) else {}
        for rec in env.get("records") or []:
            tv = rec.get(af)
            if rec.get(f) in (None, "") or not isinstance(tv, str) or not tv.strip() or null_marker(tv):
                continue                              # 값 없음 · 붙을 대상 없음 — 구축도 싣지 않는다
            if spec.get("contextual") and any(c is not None and not isinstance(c, dict)
                                              for c in (env.get("context"), rec.get("context"))):
                bad_ctx += 1                          # 맥락이 딕셔너리가 아니다(계약 위반) — 열의 성질이 아니라 잴 수 없다
                continue
            tid, off = _target(b, rec, af, fields, owners), False
            if tid is None and not polarity.axis():   # 골격이 아직 없다 — 극성도 가르지 못한다(잴 수 없다)
                continue
            if tid is None:                           # 공정이 골격에 없다 — 표기로 가른다(인입에서 잠정 골격으로 서면 똑같이 부딪친다)
                tid, off = ("ref", str(rec.get("process_ref") or rec.get("process_group")), norm(tv)), True
            rc = rec.get("context") if isinstance(rec.get("context"), dict) else {}
            ctx = {**base, **rc} if spec.get("contextual") else {}
            if polarity.of(rec.get("electrode_type")):          # 극성은 값의 한정어 — 구축과 같은 맥락 열쇠(B198)
                ctx = {**ctx, polarity.CTX: polarity.of(rec.get("electrode_type"))}
            k = (d.get("doc"), tid, json.dumps(ctx, sort_keys=True, ensure_ascii=False, default=str))
            g = groups.setdefault(k, {"rows": 0, "vals": [], "at": [], "name": tv.strip(), "off": off})
            g["rows"] += 1
            if not any(v == rec[f] for v in g["vals"]):     # 구축의 충돌 판정과 같은 같음(`put_attribute`의 ==)
                g["vals"].append(rec[f])
                g["at"].append((str(rec.get("source_locator") or "").split("!")[-1].split("#")[0], rec[f]))
    return {"field": f, "target": af, "bad_ctx": bad_ctx, **_tally([g for g in groups.values() if not g["off"]]), "every": _tally(groups.values())}


def _tally(groups):
    meas = [g for g in groups if g["rows"] >= 2]
    split = [g for g in meas if len(g["vals"]) >= 2]
    return {"measurable": len(meas), "split": len(split), "splits": [g["name"] for g in split], "cases": [(g["name"], g["at"]) for g in split],
            "values": sum(len(g["vals"]) for g in groups), "kept": len(groups)}


def _target(b, rec, af, fields, owners):
    """붙을 대상의 열쇠 — 구축이 그 값을 싣는 노드(판정 예고와 같은 해소) · 판정에 오르지 않으면 None."""
    from core.build.entry import plan_mention, plan_resolve
    tspec = fields.get(af) or {}
    if tspec.get("role") == "anchor":
        from core.state.bootstrap import COORD_CATEGORY
        nid, _g = b.resolve_anchor(rec[af].strip(), tspec.get("target_category") or COORD_CATEGORY, "(G4L)",
                                   defer=[])
        return ("node", nid) if nid else None
    m = plan_mention(rec, af, fields, owners)
    r = plan_resolve(b, m) if m else None
    if not r:
        return None
    hits, key, lay = r
    from core.state.ids import norm
    return ("node", hits[0]["id"]) if hits else ("key", lay, norm(key))     # 사전 등재와 같은 정규화(연속 공백)


def fails(m):
    """열의 성질 — 값이 갈리는 대상이 둘 이상이고 잴 수 있는 대상의 절반 이상."""
    return m["split"] >= 2 and m["split"] * 2 >= m["measurable"]
