# PROGRESS — B264 (옮겨진 회차 · 본문)

> `PROGRESS.md`는 최근 3회차만 싣는다(CLAUDE.md §7). B264의 본문을 여기로 옮겼다(B261 마감 때).

## B264 — 본문 JSON 한 자리 · export 세계 표시 · seed 사본 주의 · 같은 길 대조 · Ctrl-C · 쓰이지 않는 것 (2026-12-18 · 묶음 · 칸 2.4 · 3.4)

> 요청문 `docs/안건/B264_요청문.md`(hub_263) · B262 머지 판 `86ead79` 위 반입 `1ca0b12`(사용자 확정 — 요청문의 `ad0a647`은 B262 머지 전 판 · ④는 B262 표 대조 후 남은 것만) · B261은 보류(로컬 가지 `b261-hold` · 밀지 않음).

- 판 줄 「판: hub_263」.
- 연기 시험 길(⓪ 고치기 전 → 뒤): ⓐ면담 표본 날짜 칸(`K4` = 2026-01-05) `register generate --interview` — 전 `TypeError: Object of type datetime is not JSON serializable`(rc 1) FAIL → 뒤 본문에 `2026-01-05T00:00:00` PASS · ⓑ1 mock에서 `export neo4j` — 전 비밀번호 안내 rc 1 FAIL → 뒤 첫 줄 + 멈춤 rc 2 + `--allow-mock` 안내 PASS · ⓑ2 `--allow-mock`(가짜 HTTP 서버 · 밖 노드 3) — 전 첫 줄 · 끝 줄 없음 FAIL → 뒤 「상태 폴더 … state_mock · 모드 mock」 · 「우리 라벨 밖 노드 3개」 + `DETACH DELETE n` PASS · ⓒ운영 루트 층 자산이 레포 seed 사본 — 전 주의 없음 FAIL → 뒤 `[ 주의 ] 층 자산 = 레포 mock seed` + `line/skeleton.json` PASS · ⓓ같은 표 mock/실호출 판정 표 대조는 B262 길 그대로 PASS(`judge_batch` 9 · `judge` 0 · 열쇠 sha `b55e1889b325`).
- ① 본문 JSON — `gateway.as_json`(`store.plain`) 한 함수 · 메시지 본문 13자리 + `_post` · 정적 검사 `test_2a_gateway`. 자리 밖 — 같은 꼴 여덟 자리(`cli/query` · `core/query/query` · `interpret` · `outline` · `sheet_tree` · `reinforce` · `reading` · `deck`) — 정적 검사가 전수라 같은 함수로.
- ④ mock 갈림 전수 표 `tests/fixtures/mock_sites.json` — 함수 56 · 답의 출처 31 · 길 밖 25(+`cli/export.py:cmd_neo4j` 첫 줄) · 길의 갈림 0. B262가 지운 것(`build._judged` resolve · 묶음 판정 mock 반환 · 추출 mock 조건) 대조 — 남은 갈림 하나: 추출 힌트가 청크마다 지름길(`_call_unit`의 `if hints:`) → 단위 묶음으로(합친 청크는 단위 힌트를 잇는다) · 네 벌 같음.
- ⑤ Ctrl-C 둘(`test_ingest_view` ⓓ · `test_g6_rehearsal` ⓓ) 원인 = **물려받은 SIGINT 무시**(이연대장 bs) — 무시로 띄우면 재현(79/1 · 17/1 rc 0 ≠ 130) → `doctor_run.run`이 무시면 기본 처리로 되돌림 → 80/0 · 18/0. 부하 가설 재현 0. bs 닫힘(보관 장부로).
- ⑥ 지움 — 부르는 곳 0인 상수 11(`READER_KINDS` · `LINK_MODES` · `SCHEMA_DIR` 둘 · `LABEL` · `ROLE_HANDLERS` · `UPPER_KINDS` · `AGG_KINDS` · `PATH_HEADING` · `NUM_FORMATS` · `_PING_PNG`) · 한 파일 안 쓰이지 않는 import 52문(약 40파일) · 시험 도우미 `tests/xlsx_common.py`(75행 · 읽는 곳 0). 남김 — 손잡이 기본값 · `parser/toc` 넷(문서 6) · 프레임워크 훅 · 시험만 부르는 것.
- ⑥ 표 등록 쪽 쓰이지 않는 것(목록만 · 손대지 않음): `cli/register/generate.py` import `check` · `points` · `fixtures` · `log` · `pipeline` · `ROOT` / `kit/gate_checks.py` `gate_screen` · `BLOCKS_PATH` / `kit/gate_screen.py` `normalizer_mod` / `kit/run_adapter.py` `LINE_RE` · `BLOCKS_PATH` · `ROLES` · `STRUCT_ONLY` · `check_vocab` · 상수 `NO_LLM_POINTS` · `colmap.py` · `variant.py` · `cli/interview.py` 0.
- ⑦ 스위트 소요 상위 10(초 · 반입 판 기록 → 마감 기록): `test_g6_close` 119→135 · `test_safety` 64→73 · `test_structure` 46→55 · `test_p3_register` 43→50 · `test_ingest_view` 37→41 · `test_catalog` 32→36 · `test_judge` 28→32 · `test_build` 28→31 · `test_rebuild` 28→30 · `test_site` 24→26 — 합 636→745. **줄지 않았다** — 고르게 약 15% 늘어 기계 부하로 보이고 이번 회차가 지운 시험(도우미 1 · 어서션 0)은 소요에 닿지 않는다 · 가장 긴 `test_g6_close`는 레포 사본에서 마감 한 줄 전체(가짜 doctor + 실제 네 벌 · 명세 사본)를 돈다.
- 마감 소요 — 전 246초(B262 마감) → 뒤 284초 · 287초(doctor 165 → 192 · 193초). 줄지 않았다(위와 같은 까닭).
- 줄 — 코드 순증 −36(+83 −119 · **목표 −300 못 미침** — 부르는 곳 0인 함수는 이름 대조로 0이고 남은 것은 시험 · 명세가 부르는 이름) · 시험 −54(+33 −87) · 새 코드 파일 0 · 새 손잡이 0.
- 어서션 +1 · 삭제 0 — +1: 「LLM 본문 JSON은 한 함수」(정적 · 날짜 ISO) · 고침: B244 neo4j(`--allow-mock` · 밖 노드 셈 차례) · 관문 자리 5 → 6 · 자리 탐침(import 빠짐 탐침 대상을 `fanout`으로) · 연기 시험 길 4 더함(어서션 수 밖).
- 가결정 D-347 · 명세 패치 `docs/안건/B264_명세패치.md` `--apply`(2항목 · 문서 7 §7.1 · §7.7 · +179자 · 문서 1 0 · 재봉인 0 · 표 7.1은 B262가 이미 적음) · 구조도 `00_전체_지도` LLM 지점 줄 · `03_구축` 추출 힌트 줄.
- 마감 한 줄(`python tools/close.py --base 1ca0b12` 2회 · 둘 다 FAIL 0 · Ctrl-C 둘 PASS · 네 벌 전부 같다 · 소요: 읽기 20분 · 구현 70분 · 시험 작성 40분 · Ctrl-C 재현 15분 · 쓰이지 않는 것 찾기 30분 · 마감 한 줄 2회 각 5분).

```
마감 한 줄 요약 — 기준 1ca0b12 · HEAD 1ca0b12 · 커밋 안 한 변경 71
[PASS] PROGRESS 최근 3회차 — 그대로 · 남음 B262 · B264 · 이번 회차 B261
[PASS] 안건 정리 — 그대로
[PASS] 결정 번호 — 말번 D-347 · 이번 회차 새 번호 D-347
[PASS] 자산 해시 다시 쓰기 — 기록과 같다
[PASS] 바뀐 지시문 — 없음(반입 커밋 대비)
[PASS] 코드 지도 다시 만들기 — 그대로
[PASS] 사전 점검 test_g1_g2 · test_places — 118/118 PASS
[PASS] 층 어휘 정적 점검 — 층 어휘 정적 점검 — 낱말 7 · 위반 0건 · 등재 예외 1
[PASS] 레포 쓰기 정적 점검 — 레포 쓰기 정적 점검 — 시험 파일 108 · 위반 0건 · 등재 예외 2
[PASS] 문서 검사 일곱 — 문면 문서 10종 · 부정형 문면 785개 · 위반 0건 · 경로 총 0건 — 통과 · 문서간 총 0건 — 통과 · 가이드 총 0건 — 통과 · 자산 총 9건 — 판정 대상 · 미러 미러 쌍 7 · 위반 0건 — 통과 · 모양 취소선 1 · 1500자+ 줄 0 · 표 칸 밖 0 · [개정] 표지 2 · 붙음 0 (기준 1 · 0 · 
[PASS] 마감 doctor 1회 (병렬) — 합계 2297/2297 PASS · 클린 2회 동일 그래프 (완료판정 4) · rc 0 · 193초
[PASS] 네 벌 — 전부 같다 · 소요 4초 (rc 0)
[PASS] 연기 시험(실호출 갈래) — 연기 시험 — 전부 PASS · 코드 /home/user/ontology_system · 상태 (지움) (rc 0)
[PASS] §7 상한 — 파일 위반 0 · 함수 위반 0
[PASS] 자산 해시 — 기록과 같다
[PASS] 기대 수 기록 — 바뀐 스위트 없음 · 스위트 36 · 합 2297
FAIL 0 · 소요 287초 · 단계 전문 /tmp/onto_close_nq_p8vsb
==================================================================
```
