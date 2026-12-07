# -*- coding: utf-8 -*-
"""칸 0.3 — **좌표 쌍 확인 · 다음 줄** — `coord_mismatch`를 쌍 단위로 확인한다 (B105 ④).

    python run.py ops coord-ack   all "<상위>" "<하위>" --actor <이름> [--reason "<메모>"]
    python run.py ops coord-unack all "<상위>" "<하위>" --actor <이름>          (확인 취소 — 다시 보인다)

큐 항목은 **행마다 하나**다(저장 모양 불변) — 열쇠는 payload의 쌍(`parser.coord_pairs.pair_of` — 확인 기록과 같은 열쇠) ·
확인은 ②등록 `registry/coord_acks.json`에 남는다(`core/state/coord_acks`) · 「골격 수정」은 명령이 아니라 다음 줄 안내다
(seed · `bootstrap` · 재인입 — 골격의 부모·이름 변경은 재구축).
"""
from __future__ import annotations

from core import paths
from core.state import coord_acks as CA
from parser import coord_pairs as CP


def _cmd(op, kind, pair, extra=""):
    return f'python run.py ops {op} all "{pair[0]}" "{pair[1]}" --actor <이름>{extra}'


#: 쌍 상위의 출처 둘 — 행(표의 상위 열 · 상위 이름 골격 밖) · 문서 좌표(행에 상위가 없어 문서 좌표로 잰 쌍 — B106 ⑤)
ROW, DOC = "행", "문서 좌표"


def next_lines(kinds, doc=None, dt=None):
    """좌표 쌍 **다음 줄 한 자리**(B154 ① — 판정 전 쌍 화면 · 큐 화면이 같이 부른다) — 쌍의 상위가 어디서 왔나(`ROW` · `DOC`)로
    고른다(문서 형태 · doc_type으로 가르지 않는다) · 섞이면 종류마다 한 줄 · `doc` · `dt`가 있으면 그대로 쳐서 도는 꼴로 채운다."""
    ack = '이대로 두려면 그대로 연결(python run.py ops coord-ack all "<상위>" "<하위>" --actor <이름>)'
    out = []
    if ROW in kinds:
        out.append(f"▶ 다음 줄(행의 상위) — 열이 뒤바뀌었으면 재등록(python -m cli.register generate {dt or '<dt>'} <층> <표본> "
                   "--revise --hint \"상위(process_group)·하위(process_ref) 열 매핑을 바로잡는다\" — 가이드 §4 재등록 순서) · "
                   "골격이 틀렸으면 seed(부모·이름 변경은 재구축 — 가이드 §7) · 별칭이면 ALIASES + python run.py bootstrap · " + ack)
    if DOC in kinds:
        out.append(f"▶ 다음 줄(문서 좌표 상위) — 여러 공정을 다루는 문서면 문서 좌표를 상위 공정으로 다시(python run.py ingest-file "
                   f"{doc or '<문서>'} --doc-type {dt or '<dt>'} --coord <상위 공정>) · 표기가 다른 이름이면 골격 ALIASES + "
                   "python run.py bootstrap · " + ack)
    return out


def run_ops(a):
    """`ops coord-ack|coord-unack` — `(상위, 하위)` · `--actor` 필수 · 비대화형 그대로."""
    if len(a.args) != 2:
        print(f'■ 거부 — 쌍 둘을 달라: python run.py ops {a.op} all "<상위>" "<하위>" --actor <이름>')
        return 2
    kind = CP.GROUP
    pair = (a.args[0], a.args[1])
    try:
        if a.op == "coord-ack":
            rec, n = CA.ack(kind, pair, a.actor, a.reason)
            print(f"[확인] {kind} '{pair[0]}' · '{pair[1]}' — 큐 {n:,}행을 「{CA.DECISION}」으로 닫았다 · "
                  f"문서 {', '.join(rec['docs'])} · 기록 {paths.show(CA.path())}(재인입 · 다른 문서의 같은 공정 짝도 그대로 연결)")
            print(f"  ▶ 되돌리려면: {_cmd('coord-unack', kind, pair)}")
        else:
            rec, n = CA.unack(kind, pair, a.actor)
            print(f"[확인 취소] {kind} '{pair[0]}' · '{pair[1]}' — 기록을 지우고 큐 {n:,}행을 다시 열었다")
    except CA.AckRefused as e:
        print(f"■ 거부 — {e}")
        return 2
    return 0
