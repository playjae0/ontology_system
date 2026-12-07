# BLOCKERS — 멈춤·판정 필요 (살아있는 부분)

> **현재 상태: 멈춤 사유 0건 · 판정 필요 2건(23 — B228 · 24 — B229).** 1~22 전건 해소 — 본문은
> `docs/archive/장부/BLOCKERS_~B76.md`(18은 B107 · 19는 B116 · 20 · 21은 B166 · 22는 B228 마감 때 옮겼다).
> **규칙**(CLAUDE.md §2·§4): 명세가 답하지 않는 지점은 추측으로 메우지 않고 여기에
> **3요소(근거 원문 · 선택지 2~3 · 귀결)**로 적고 멈춘다. 해소된 항목은 취소선이 아니라
> 다음 회차 마감 때 archive로 옮긴다 — 이 파일에는 열린 것만 남는다.

## 멈춤 (구현이 진행할 수 없는 것)

(없음)

## 판정 필요 (진행은 되나 사용자 확인 대기)

### 23. B228 ⓪ 요약 ↔ 맞춤표 어긋남 — 원인이 조건부 자리 밖(마무리 재연결) (B228 · D-313)

**① 근거 원문**
- 요청문 B228 ⓪: 「다르면 원인 함수를 찾아 고친다(조건부 자리만 — `core/build/reconcile.py` `summary` · `table` · `core/build/result.py` `hold_reason`)」.
- 실측(창작 PPT 두 장 — 덱이 「공정 없음」으로 판단한 쪽에서 개체 둘 · 다른 쪽 노칭 하나 · `--coord 노칭` · 반입 판 `eaefe6b`):
  - 화면 한 줄 요약 「개체 3 → 새 노드 1 · 기존 연결 0 · 보류 2(좌표 미해소로 스코프 노드 미생성 2) | 엣지 +1」
  - `show report` 맞춤표 결말 「새 노드 3 · 보류 0」 · 그래프에 이 문서 노드 3(`노칭::…` 셋)
- 원인: 요약은 **마무리 전**에 찍힌다(그때 덱 「공정 없음」 조각의 값 둘은 좌표 미해소 보류). 마무리 재연결 `core/build/retry.py`
  `_retry_coord_hold`(B113 ③)가 그 문서의 문서 좌표 기록(`--coord 노칭`)으로 두 행을 다시 착지시켜 새 노드로 세우고 대장을 고친다 →
  맞춤표(마무리 뒤 대장)는 새 노드 3. `summary` · `table` · `hold_reason`은 그때그때의 대장을 바르게 읽는다 — 고칠 자리가 아니다.
- 덧붙는 사실: A(BLOCKERS 22 해소)는 덱 「공정 없음」 **조각**을 비우지만 그 조각의 **값**은 마무리 재연결이 문서 좌표로 붙인다.

**② 선택지**
- **가** 재연결이 비움 표지 조각(`meta.coord_none`)에서 온 보류 행은 문서 좌표로 착지시키지 않는다(`retry._retry_coord_hold` — 자리 추정만) →
  요약 = 맞춤표(보류 2) · A의 「비움」이 값까지 간다.
- **나** 재연결은 그대로 · 요약 줄을 마무리 뒤에 다시 찍거나(인입 화면) 「마무리에서 문서 좌표로 n 착지」 한 줄을 더한다 → 값은 문서 좌표 공정에.
- **다** 그대로 두고 화면 · md에 「요약은 마무리 전」이라 적는다.

**③ 귀결**
- **가**: 덱이 공정 없음이라 한 쪽의 값이 사람이 준 `--coord` 공정에 붙지 않는다(보류 · 자리 추정) — 섞인 덱의 오귀속이 줄지만 한 공정 덱의
  표지 · 표 쪽 값도 보류로 남는다. `core/build/retry.py`는 이번 「고쳐도 되는 자리」 밖.
- **나**: 지금 그래프 그대로 · 사람이 보는 숫자만 맞춘다(`cli/ingest_screen` 등 — 자리 밖).
- **다**: 코드 0 · 어긋남이 남는다.

**허브가 정할 것**: 가 · 나 · 다 가운데 하나와 그 회차.

### 24. B229 ① 은퇴 명령 넷 중 셋 반 — 아직 부르는 곳이 있다 · 문서 1 P-4 (B229 · D-314)

**① 근거 원문**
- 요청문 B229 ①: 「`golden` · `gauges` · `platform`(`platform migrate` 포함) · `scan` 명령과 `ingest`(구 이름)를 … 뺀다」 · 「밖에서 부르는 것이 표에 있으면 지우지 않고 남김」 · 원칙 「대체됐다고 본 것이 아직 일하고 있으면 지우지 않고 「남김 — 까닭」」 · 「고쳐도 되는 자리」 밖 변경은 FAIL.
- 문서 1 P-4: 「플랫폼 화면 목록에서 계기판과 Q7류 집계 대시보드를 빼지 않는다」 · P-3: 「큐는 … kind별 조회 … API 형태로 노출 가능해야 한다」.
- 부르는 곳(고쳐도 되는 자리 밖): `platform queue` — 런북 단계 4(`tools/runbook_check.py`가 잰다) · `cli/coord_queue.py` · `cli/report_cause.py` · `core/state/coord_acks.py` · `core/state/knobs.py`의 다음 줄 · `platform registry` — `cli/skeleton.py` · `platform doctypes|ops` — 가이드 2B 다섯 줄 · `golden score` — `core/state/knobs.py` 손잡이 셋의 「보는 자리」 · `scan` — `cli/ingest_select.py` 인입 미선택 사유 「상세: python run.py scan <문서>」 · 가이드 `scan --form`(형태 판정표 — 다른 화면 없음) · `gauges` — `cli/doctor_view.py` 다음 줄.
- 지운 것: `ingest`(구 이름) · `platform migrate` · `platform build|query|graph|extract|accuracy` — 부르는 곳 0.

**② 선택지**
- **가** 남김 확정 — `golden` · `scan` · `gauges` · `platform`(queue · doctypes · registry · ops · gauges · dashboard)은 산다 · 명세는 그대로.
- **나** 다음 회차에 자리를 넓혀 은퇴 — 부르는 자리(위 목록 · 코드 일곱 파일의 다음 줄 문면 · 런북 · `runbook_check`)를 그 회차 「고쳐도 되는 자리」에 넣고 다음 줄을 다른 화면으로 돌린다(큐는 `show queue` 신설 등) · `gauges` · `dashboard`는 문서 1 P-4 개정이 먼저(허브).
- **다** `golden` · `scan`만 다음 회차에 은퇴(손잡이 화면 셋 · 인입 미선택 사유 한 줄을 고칠 자리로) · `platform` · `gauges`는 남김.

**③ 귀결**
- **가**: 코드 0 · 화면 다음 줄이 그대로 칠 수 있다.
- **나**: 순감이 커지나(`cli/platform.py` 약 400행 · `cli/golden.py` 354 · `cli/scan.py` 명령 몫 약 130) 큐를 보는 화면을 새로 세워야 한다 — 새 명령 · 런북 개정 · 문서 1 개정.
- **다**: `golden.py` 명령 몫 · `scan.py` 명령 몫이 빠진다 — `gauges`가 `golden.load` · `GOLDEN`을 쓰므로 그 둘은 계기판 옆으로 옮긴다.

**허브가 정할 것**: 가 · 나 · 다 가운데 하나와 그 회차.

**허브 처분(2026-12-07 · hub_226)**: **나** — 사용자 「golden · scan 안 쓴다」 · 「queue · gauges 쓴 적 없다」. 은퇴 회차를 따로 낸다(해석 R1 뒤 · 엑셀 갈아타기와 묶을 수 있음): 부르는 곳을 import만이 아니라 **화면 다음 줄 · 런북 · 가이드 · `runbook_check`까지** 대조해 그 회차 「고쳐도 되는 자리」에 넣는다 · `scan`의 함수 넷(인입이 씀)은 남김 · `platform registry` · `doctypes` · `ops`는 다음 줄이 가리키는 자리를 그 회차에서 다시 잰다 · 문서 1 P-4 개정은 허브 몫. 이 항목은 그 회차 마감 때 archive로.

**회차(2026-12-07 · hub_228)**: 사용자 「platform 자체를 아예 안 쓴다(플랫폼은 별도 레포)」 · 「golden · gauges 지우자」 → **B235**(`platform` · `golden` · `gauges` 명령 통째 · `scan` 명령 몫 · 읽는 곳이 계기판뿐인 쓰기 · 문서 5 §5.5 은퇴) — B234 다음 같은 세션.

사용자 확정 대기 중인 그 밖의 항목은 `docs/이연대장.md` §1-e 등이 갖는다(PFMEA `extract: true` · 문답 질문 수 · 골격 확장 hold).
