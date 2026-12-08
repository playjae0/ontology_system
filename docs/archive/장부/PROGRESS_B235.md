# PROGRESS — B235 (옮겨진 회차 · 본문)

> `PROGRESS.md`는 최근 3회차만 싣는다(CLAUDE.md §7). B235의 본문을 여기로 옮겼다(B238 마감 때).

## B235 — 은퇴: `platform` · `golden` · `gauges` 명령 통째 · `scan` 명령 몫 — 쓰는 함수만 옮기고 둘레(다음 줄 · 시험 · 런북 · 가이드 · 명세 · 읽는 곳 없는 쓰기)를 지운다 (2026-12-07 · 칸 0.2 · 0.3)

> 요청문 `docs/안건/B235_요청문.md`(hub_228) · B234 커밋 `e6eb5d8` 위 새 갈래 · BLOCKERS 24 처분 「나」 이행.

- 판 줄 확인 — 셋째 줄 「판: hub_228」 · 전제 7행 전부 같다(B234가 밀지 않음 — 449 · 469 · 475 · 480 · 550 · 571 · 575 | 128 · 177 · 429 · 271 / ingest_screen 80 · confirm 150 | `_load` 7 · `adapters` 1 · `match_detail` 3 · `scan` 2 | 12 | platform · entry · store | 22 · 6 · 1)
- 마감 한 줄 2회(1회째 FAIL 2 — 사전 점검이 `--why`를 받지 않아 test_g1_g2 −2가 막힘 → 지운 두 진입점 어서션 자리에 바뀐 §7.1 계약 둘 · test_p3_flow B61 「네 문면 모두 다음 줄」 — 지문 일치 0건 사유에 다음 줄 되살림) · 2회째 FAIL 0 · doctor 2329/2385(−56 · 사유 기록) · 클린 2회 동일 그래프 · 네 벌 같다 · §7 0
- ⓐ PASS 명령 넷 — `run.py golden|gauges|platform|scan` 모르는 명령 길(KeyError — 지금 문면 그대로) · 도움말에 없음 · 파일 둘 없음 · scan 함수 넷 인입 · 등록 시험 그대로 초록
- ⓑ PASS 다음 줄 — 전제 5 grep 0 · `exits_scan` · 명령 실재 어서션 초록 · `platform queue|golden score|run.py gauges` 문서 grep 0(명세 개정 이력 · 지난 요청문 밖)
- ⓒ PASS 쓰기 — `build_metrics.json` · `golden_log.json`을 쓰는 코드 0 · 바이트 하네스(기준 `e6eb5d8` · 표 등록 · 인입 CP · PFMEA · 산문 PDF · PPT · Word · 엑셀 · `--coord` Word · `--structure tree` · 질의 `--json` · 뷰어 자료 · show summary · report --rows · tree · bm25 · ops review · 재구축) 다른 것은 `build_metrics.json`(한쪽만) · 바꾼 다음 줄 한 줄 · 재구축 줄 work 파일 수 4→3 · 휘발(시각 · ULID — 큐 · 벡터는 정규화 뒤 같음)
- ⓓ 시험 — 지운 어서션 56(test_query −26 골든 채점 · test_ops −18 플랫폼 조각 · 큐 열람 둘 · test_contract −6 빌드 계측 · 계기판 2 · test_intake −4 확정 셋 · gauges 하나 · test_judge −1 큐 화면 이력 · test_site −1 platform doctypes) · 바꾼 시험이 재는 성질 — 닫힌 큐 19종 안(큐 실물) · 좌표 쌍 확인(큐 실물 · 기록의 행위자 · 메모) · orphan 다음 줄(옮긴 함수) · 등록부 역방향 · 실물 ✗(`register list`) · 지문 대조 목록 · mock 격리(함수 호출) · 은퇴 명령 모르는 명령 길 · 진입점 계약(`cli.register list` · 은퇴 모듈 없음) · doctor 2385 → 2329
- ⓔ 줄 — 코어 · 파서 · cli 60,852 → 59,730(−1,122) · `run.py` 598 → 565(−33) · 지운 파일 `cli/platform.py` 553 · `cli/golden.py` 354 · `cli/scan.py` 300 → 151 · 시험 .py 37,830 → 37,515(−315) · 픽스처 −33 · 고쳐도 되는 자리 밖 변경 0 · 엄격 규칙 위반 0
- 옮긴 함수 — `orphan_next_lines` → `cli/ingest_screen.py`(800행 상한 — 머리말 둘 줄임 · 798행) · `cmd_doctypes` + `_variant_lines` → `cli/register/confirm.py`
- 가결정 D-320 · 명세 패치 `docs/안건/B235_명세패치.md` `--apply`(문서 5 §5.5 한 문단 · 문서 0 · 5 · 7 R10 신호 · 문서 4 · 7 명령 줄 · −4,031자) · 문서 1 허브 몫 `docs/안건/B235_명세패치_문서1.md`(B6 · J9 · P-3 · P-4 — `--check` 통과 · 적용 안 함) · BLOCKERS 24 → archive · 런북 · 2B · 인입 이해 · README · 구조도 02 · 03 · 04 · 06 · `tools/runbook_check.py`(37/37) · 사내 config 줄 0
- 소요 약 170분 — 읽기 · 전제 15분 · 코드 지움 35분 · 시험 정리 50분 · 문서 · 명세 35분 · 바이트 하네스 15분 · 마감 한 줄 2회 각 3분
