# -*- coding: utf-8 -*-
"""두 실행 결과 비교 — 같은 문서를 두 상태 폴더에서 넣은 결과를 한 장으로(B252 ④ · 운영 도구 · 읽기만 · LLM 0 · 쓰기 0).

    python tools/compare_runs.py <상태 폴더 A> <상태 폴더 B> --doc <doc_id>

모델 · 추론 강도를 지점마다 바꾸면(`CHAT_MODEL_BY_POINT` · `REASONING_EFFORT…`) 결과가 바뀔 수 있다 — 판단은 사람이 하고,
이 도구는 갈린 것을 보인다: 판정 대장의 개체 행(같은 위치 · 같은 칸 · 같은 표기의 판정이 갈린 줄) · 그 문서가 만든 노드
(카테고리 · 이름 — A에만 · B에만 · 둘 다) · 열린 보류(큐) 수 갈래별 · LLM 사용량(대장의 끝 결과 `LLM` — 있으면).

**읽는 함수는 지금 코드 그대로**(`core.build.ledger.read` · `core.state.world.World` · `core.state.store.read`) — 상태 루트는 프로세스당
한 번 정해지므로(`core/paths.home`) 폴더마다 하위 프로세스 하나(`ONTO_HOME=<폴더>` · `USE_MOCK=0`)가 읽고 JSON 한 줄을 돌려준다.

사내 절차(런북): `cp -r $ONTO_HOME <B>` → `<B>/llm.json`에 설정 → `ONTO_HOME=<B> python run.py ingest-file <문서> … --no-replay`
→ `python tools/compare_runs.py $ONTO_HOME <B> --doc <doc_id>`.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOW = 20                      # 목록마다 앞 줄 수 — 나머지는 수로

# 폴더 하나를 읽는 하위 프로세스 — 지금의 읽기 함수만 부른다(두 번째 구현 0)
_READ = r"""
import json, sys
from core.build import ledger
from core.state import store
from core.state.world import World
doc = sys.argv[1]
d = ledger.read(doc) or {}
rows = [[r.get("locator"), r.get("field"), r.get("surface"), r.get("verdict"), r.get("canonical")]
        for r in d.get("rows") or [] if r.get("role") == "entity"]
pre = doc + "#"
nodes = sorted({(n.get("category") or "", n.get("canonical") or "") for _, n in World().nodes()
                if any(str(p).startswith(pre) for p in n.get("provenance") or [])})
q = {}
for x in store.read(store.QUEUE, []):
    if x.get("doc_id") == doc and not x.get("resolution"):
        q[x.get("kind")] = q.get(x.get("kind"), 0) + 1
print("RESULT " + json.dumps({"ledger": bool(d), "rows": rows, "nodes": nodes, "queue": q,
                              "llm": (d.get("result") or {}).get("LLM")}, ensure_ascii=False))
"""


def read(folder, doc):
    """폴더 하나의 결과 — 하위 프로세스(그 폴더가 상태 루트) · 실패면 사유 글자."""
    if not Path(folder, "data").is_dir():
        return f"상태 폴더가 아니다(data/ 없음): {folder}"
    env = {k: v for k, v in os.environ.items() if k != "ONTO_MOCK_HOME"}
    env.update(ONTO_HOME=str(Path(folder).resolve()), USE_MOCK="0", PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", _READ, doc], cwd=str(ROOT), env=env, capture_output=True,
                       text=True, stdin=subprocess.DEVNULL)
    line = next((x for x in reversed(r.stdout.splitlines()) if x.startswith("RESULT ")), None)
    if line is None:
        return f"읽지 못했다: {folder} — {(r.stderr.strip().splitlines() or ['(출력 없음)'])[-1]}"
    out = json.loads(line[len("RESULT "):])
    return out if out["ledger"] else f"판정 대장에 문서 {doc}가 없다: {folder}"


def _verdict(row):
    """판정 한 칸 — 매칭이면 대상 이름까지(대상이 다르면 갈린 것이다)."""
    return f"{row[3]} → {row[4]}" if row[3] == "match" else str(row[3])


def _keyed(rows):
    """(위치, 칸, 표기, 같은 열쇠의 몇째) → 행 — 같은 위치에 같은 표기가 둘이면 차례로 가른다."""
    seen, out = Counter(), {}
    for r in rows:
        k = (r[0], r[1], r[2])
        out[k + (seen[k],)] = r
        seen[k] += 1
    return out


def _usage(llm):
    if not llm:
        return "없음(끝 결과의 LLM 표 없음)"
    c = sum(u.get("calls", 0) for u in llm.values())
    t = sum(u.get("prompt", 0) + u.get("completion", 0) for u in llm.values())
    s = sum(u.get("secs", 0.0) for u in llm.values())
    return f"호출 {c} · 토큰 {t:,} · 시간 {s:.1f}초"


def _list(title, items):
    out = [f"■ {title} — {len(items)}"]
    out += [f"   {x}" for x in items[:SHOW]]
    if len(items) > SHOW:
        out.append(f"   … 나머지 {len(items) - SHOW}")
    return out


def page(a, b, doc, fa, fb):
    """한 장 — 숫자 먼저 · 다른 줄은 목록(앞 20줄 + 나머지 수)."""
    ka, kb = _keyed(a["rows"]), _keyed(b["rows"])
    split = [f"{k[2]} ({k[0]} · {k[1]}) — A {_verdict(ka[k])} · B {_verdict(kb[k])}"
             for k in ka if k in kb and _verdict(ka[k]) != _verdict(kb[k])]
    one = sum(1 for k in ka if k not in kb) + sum(1 for k in kb if k not in ka)
    na, nb = {tuple(x) for x in a["nodes"]}, {tuple(x) for x in b["nodes"]}
    kinds = sorted(set(a["queue"]) | set(b["queue"]))
    out = [f"두 실행 비교 — 문서 {doc}", f"  A {fa}", f"  B {fb}",
           f"  판정 갈림 {len(split)}줄 (개체 행 A {len(ka)} · B {len(kb)} · 한쪽에만 {one})",
           f"  노드 — A에만 {len(na - nb)} · B에만 {len(nb - na)} · 둘 다 {len(na & nb)}",
           "  보류(큐) — " + (" · ".join(f"{k} A {a['queue'].get(k, 0)} · B {b['queue'].get(k, 0)}" for k in kinds)
                            or "둘 다 없음"),
           f"  LLM 사용량 — A {_usage(a['llm'])}", f"  LLM 사용량 — B {_usage(b['llm'])}", ""]
    out += _list("판정이 갈린 줄 (표기 (위치 · 칸) — A · B)", split)
    out += _list("A에만 있는 노드 (카테고리 · 이름)", [f"{c} · {n}" for c, n in sorted(na - nb)])
    out += _list("B에만 있는 노드 (카테고리 · 이름)", [f"{c} · {n}" for c, n in sorted(nb - na)])
    return "\n".join(out)


def main(argv):
    pos = [x for x in argv if not x.startswith("--")]
    doc = argv[argv.index("--doc") + 1] if "--doc" in argv and argv.index("--doc") + 1 < len(argv) else None
    if doc in pos:
        pos.remove(doc)
    if len(pos) != 2 or not doc:
        print(__doc__.split("\n\n")[1].rstrip())
        return 2
    got = [read(f, doc) for f in pos]
    bad = [g for g in got if isinstance(g, str)]
    if bad:
        print("\n".join(f"[비교] {g}" for g in bad))
        return 2
    print(page(got[0], got[1], doc, *pos))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
