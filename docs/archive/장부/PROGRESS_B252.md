# PROGRESS — B252 (옮겨진 회차 · 본문)

> `PROGRESS.md`는 최근 3회차만 싣는다(CLAUDE.md §7). B252의 본문을 여기로 옮겼다(B257 마감 때).

## B252 — 지점별 모델 · 추론 강도(적지 않으면 요청 바이트 그대로) · `llm-check`가 지점마다 왕복 시간 · 두 실행 결과 비교 도구(읽기만) (2026-12-16 · 칸 0.4)

> 요청문 `docs/안건/B252_요청문.md`(hub_251) · 반입 `94412ca`(B251 마감 `3487e38` 위 — 그 뒤 main `2526047`이 B251 머지 · 트리 같음).

- 판 줄 확인 — 셋째 줄 「판: hub_251」 · 전제 대조표 전부 같다(`POINTS` 64 · `CALL_TAGS` 84 · `_temperature` 309 · `CONFIG_KEYS` 334 · `config` 339 · `_payload` 710 · `chat` 732 · 798행 · `_probe_points` 183 · `chat_roundtrip` 214 · `--no-replay` 641 · 말번 D-337) · 1행 「B251 머지 위」는 착수 때 미머지였고 사용자 지시대로 B251 마감 판에서 시작(작업 중 머지됨 — 트리 같음)
- ⓪ 재현(고치기 전): ⓪-1 가짜 전송 · 지점 셋(`judge` · `extract` · `reading`) × temperature 있고 없고 → 셋 다 `model=m-base` · 키 `messages · model · response_format`(reading은 스키마 없음) · `reasoning_effort` 없음(이 바이트가 ⓐ 기준) ⓪-2 `llm-check --all` 지점 줄 「응답 앞 40자: 'pong'」뿐 — 시간 · 모델 없음
- ⓐ PASS `test_2a_gateway` B252 ⓐ — 설정이 없으면 지점 넷(태그 `interpret` 포함) × 엄격 스키마 있고 없고 × temperature 있고 없고 × 동시 1 · 4의 요청 본문이 옛 조립과 바이트 같음 · ⓪-1 기준 해시 그대로(고친 뒤 다시 잼)
- ⓑ PASS B252 ⓑ 둘 — 태그 > 지점 > 기본(`interpret`→m-tag · `reading`→지점 m-pt · `judge`→m-j · `extract`→m1) · 강도 `_BY_POINT` > `REASONING_EFFORT` · 강도 없는 지점 키 0 · 목록 밖 열쇠(허용 목록 문면) · 빈 값 · 객체 아님 실패 · 400에 「추론 강도 'max'(judge) — … 비우면 싣지 않는다」
- ⓒ PASS B252 ⓒ — 머리 「judge → m-slow · 강도 minimal」 · 지점 줄 「m-slow · 강도 minimal · 왕복 0.5초」(가짜 지연 0.5) · 「가장 느린 지점 셋」 첫째 ②judge · ② 「기본 왕복 n.n초」
- ⓓ PASS B252 ⓓ — 기본이면 「… 소요 n.n초」로 끝(지금 바이트) · 다르면 「· 모델 m-tag · 강도 high」 · 「· 모델 m-j」
- ⓔ PASS 연기 시험 ⑪ 셋 — 넣기 전 상태 복사 → A(④ 인입) · B(같은 문서 · 「버 높이」만 new 답) → 비교 한 장 「판정 갈림 1줄」 · 「버 높이 (관리계획서!R13 · 관리항목) — A uncertain · B new」 · 노드 0 · 0 · 31 · auto_node 13 · 14 · uncertain_match 18 · 17 · 호출 40 · 39 · 상태 해시 앞뒤 같음
- ⓕ — 동시 1 · 4 같음(ⓐ ⓑ) · 연기 시험 일곱 길 그대로 PASS(+ 새 길 셋) · 엄격 규칙 위반 0 · 네 벌 · §7 상한 · 명세 `--apply` · 마감 한 줄(아래)
- 화면 실물 — `llm-check --all`(가짜 지연 m-slow 0.6 · m-mid 0.3 · 그 밖 0.1초):

```
  모델 · 추론 강도 — 기본 m-base · 강도 low
     extract → m-mid · 강도 (기본)
     image_summary → (기본 모델) · 강도 medium
     judge → m-slow · 강도 minimal
     reading → m-fast · 강도 (기본)
  [  OK ] ② 도달
         http://fake — 응답 받음 · 기본 왕복 0.1초
  [  OK ] · 지점 ①비정형 추출
         m-mid · 강도 low · 왕복 0.3초 · 응답 앞 40자: 'pong'
  [  OK ] · 지점 ②개체 동일성 판정
         m-slow · 강도 minimal · 왕복 0.6초 · 응답 앞 40자: 'pong'
  [  OK ] · 지점 ④그림 · 쪽 판독 (그림마다 요약 · 쪽 문서는 쪽마다 판독)
         m-base · 강도 medium · 왕복 0.1초 · 응답 앞 40자: 'pong'
  [  OK ] · 가장 느린 지점 셋
         ②judge 0.6초 · ①extract 0.3초 · ⑫reinforce 0.1초
```
- 화면 실물 — 비교 도구 한 장(연기 시험 상태):

```
두 실행 비교 — 문서 T4
  판정 갈림 1줄 (개체 행 A 60 · B 60 · 한쪽에만 0)
  노드 — A에만 0 · B에만 0 · 둘 다 31
  보류(큐) — auto_node A 13 · B 14 · coord_mismatch A 1 · B 1 · orphan_anchor A 2 · B 2 · spec_conflict A 1 · B 1 · uncertain_match A 18 · B 17
  LLM 사용량 — A 호출 40 · 토큰 586 · 시간 0.0초
  LLM 사용량 — B 호출 39 · 토큰 571 · 시간 0.0초

■ 판정이 갈린 줄 (표기 (위치 · 칸) — A · B) — 1
   버 높이 (관리계획서!R13 · 관리항목) — A uncertain · B new
■ A에만 있는 노드 (카테고리 · 이름) — 0
■ B에만 있는 노드 (카테고리 · 이름) — 0
```
- 호출부 전수 — `_account`(인자 `tail=""` 더함): `gateway.chat` 고침(넘김) · `embeddings.py:190` · `preflight.py:113` · 시험 셋 그대로(기본값) · `_account_locked`(`tail`): `_account` 한 곳 고침 · `log.llm_usage`(`tail`): `_account_locked` 한 곳 고침 · `_payload`(인자 그대로 · 고르기만): `chat` · `check` 셋(⑦ 그림 · ② 왕복 · ⑤ 구조화 — 지점 없이 기본) · 시험 그대로 · `chat_roundtrip`(꼴 그대로 · ② 줄에 시간): `check.probe` · `preflight.py:108`(같은 문면) · `check.route_lines`(새): `cli/llmcheck.py` 한 곳 · `route.*`(새): `gateway` 넷 · `check` 하나
- 줄 — 코어 · 파서 · cli 58,676 → 58,764(+88 · 새 `route.py` 70 · `check.py` +13 · `llmcheck.py` +5 · `log.py` 0 · `gateway.py` 798 그대로) · `tools/compare_runs.py` 135(예산 밖) · 시험 +88(`test_2a_gateway` +72 · `test_p3_gate` +8 · `smoke_live.py` +5 · 픽스처 +3 · `request_probe` 0) · 어서션 +8(게이트웨이 5 · 연기 시험 길 3) · 고침 1(`test_p3_gate` 「② 4xx는 재시도하지 않는다」 — 소스 글자 `except GatewayError:` 대조 → 400 가짜 전송 1회 · 그대로 올라옴을 실행으로) · 지움 0
- 가결정 D-338 · 명세 패치 `docs/안건/B252_명세패치.md` `--apply`(문서 7 §7.6-B 1 · 0 · +612자 · 문서 1 0) · 구조도 `06_손잡이_대장`(설정 키 셋 한 줄) · `00_전체_지도` 「LLM 지점」 표 아래 한 문단 · 런북 0 「지점마다 모델 · 추론 강도 — 고르고 견주기」
- 요청문과 다르게 한 것 — 사내 절차: 요청문 꼴(`cp -r $ONTO_HOME <B>` 뒤 B에서 다시 넣기)은 이미 넣은 문서면 사전 · 노드가 답해 판정이 다시 돌지 않는다(연기 시험 실측 — judge 38 → 2 · 31줄이 사전 매칭) → **넣기 전 상태 둘을 복사해 각각 넣는다** · 설정 파일은 `~/.onto/llm.json`이 상태 루트 것보다 먼저라 `ONTO_CONFIG=<폴더>/llm.json`으로 고정(D-338 ⑧)
- 보인 것 — 사전 점검(B98 ⓑ채팅)은 기본 모델 한 번만 왕복한다(지점별 모델의 이름 오류는 그 지점 첫 호출의 400에서 드러난다 — `llm-check --all`이 먼저 잡는다) · `llm-check` ⑦ 그림 탐침도 기본 모델
- 사내 — 「마감 확인 끝」 뒤: ① 지금 모델로 `python run.py llm-check --all` → 지점 줄의 「왕복 n.n초」와 「가장 느린 지점 셋」을 옮겨 적는다 ② 게이트웨이가 주는 더 빠른 모델 · 낮은 강도를 `$ONTO_HOME/llm.json`에 한 지점씩(`"CHAT_MODEL_BY_POINT": {"judge": "<모델>"}` · `"REASONING_EFFORT_BY_POINT": {"judge": "low"}`) 적고 다시 `llm-check --all`(400이면 그 줄이 비울 키를 말한다) ③ 결과가 걱정되는 지점은 아직 넣지 않은 문서 하나로 런북 0의 절차(넣기 전 상태 둘 · `ONTO_HOME=<A> ONTO_CONFIG=<A>/llm.json python run.py ingest-file <문서> --doc-type <dt> --no-replay` · B도 같이 · `python tools/compare_runs.py <A> <B> --doc <doc_id>`)
- 마감 한 줄(`python tools/close.py --base 94412ca` 2회 — 1회째 FAIL 1(`test_p3_gate` 옛 글자 대조 어서션 — 위 「고침 1」) · 2회째 FAIL 0 · 165초):

```
마감 한 줄 요약 — 기준 94412ca · HEAD 94412ca · 커밋 안 한 변경 24
[PASS] PROGRESS 최근 3회차 — 그대로 · 남음 B250 · B251 · B252
[PASS] 안건 정리 — 그대로
[PASS] 결정 번호 — 말번 D-338 · 이번 회차 새 번호 D-338
[PASS] 자산 해시 다시 쓰기 — 기록과 같다
[PASS] 바뀐 지시문 — 없음(반입 커밋 대비)
[PASS] 코드 지도 다시 만들기 — 그대로
[PASS] 사전 점검 test_g1_g2 · test_places — 119/119 PASS
[PASS] 층 어휘 정적 점검 — 층 어휘 정적 점검 — 낱말 7 · 위반 0건 · 등재 예외 1
[PASS] 레포 쓰기 정적 점검 — 레포 쓰기 정적 점검 — 시험 파일 109 · 위반 0건 · 등재 예외 2
[PASS] 문서 검사 일곱 — 문면 문서 10종 · 부정형 문면 781개 · 위반 0건 · 경로 총 0건 — 통과 · 문서간 총 0건 — 통과 · 가이드 총 0건 — 통과 · 자산 총 9건 — 판정 대상 · 미러 미러 쌍 7 · 위반 0건 — 통과 · 모양 취소선 1 · 1500자+ 줄 0 · 표 칸 밖 0 · [개정] 표지 2 · 붙음 0 (기준 1 · 0 · 
[PASS] 마감 doctor 1회 (병렬) — 합계 2299/2294 PASS · 클린 2회 동일 그래프 (완료판정 4) · rc 0 · 141초
[PASS] 네 벌 — 전부 같다 · 소요 3초 (rc 0)
[PASS] 연기 시험(실호출 갈래) — 연기 시험 — 전부 PASS · 코드 /home/user/ontology_system · 상태 (지움) (rc 0)
[PASS] §7 상한 — 파일 위반 0 · 함수 위반 0
[PASS] 자산 해시 — 기록과 같다
[갱신] 기대 수 기록 — 바뀜 1 — test_2a_gateway +5 · 스위트 36 · 합 2299
FAIL 0 · 소요 165초 · 단계 전문 /tmp/onto_close_gee_kw1n
```
- 소요 — 읽기 15분 · 구현 35분 · 시험 작성 45분(연기 시험 비교 길 — 판정 입력의 표기가 범위 붙은 이름이라 가짜 답 열쇠를 다시 맞춤 · 요청문 절차 실측) · 마감 한 줄 2회 각 3분
