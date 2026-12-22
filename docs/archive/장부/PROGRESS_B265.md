# PROGRESS — B265 (옮겨진 회차 · 본문)

> `PROGRESS.md`는 최근 3회차만 싣는다(CLAUDE.md §7). B265의 본문을 여기로 옮겼다(B261 마감 때).

## B265 — 표 등록 v2: 대응표가 곧 어댑터 · 공용 표 읽기 · 빈 칸의 뜻은 구축이 쓴다 · 등록 흐름 하나 · 옛 장치 지움 (2026-12-18 · 칸 1.x · 2.x)

> 요청문 `docs/안건/B265_요청문.md`(hub_264) · main `986a56e` 위 반입 `872d4d4`.

- 판 줄 「판: hub_264」.
- 연기 시험 길(pty · 고치기 전 → 뒤): ⓐ새 doc_type 한 화면 → Enter → 등재 → 인입 · ⓑ다른 양식(옵션 없이 · 두 열 합치기 · 헤더 없는 열 안 읽음) · ⓒPFMEA 연속 「승인 필요」 → 말로 승인 → 출처 「맥락 R<n>」 · 승인 안 한 필드는 그 행만 `missing_field` · ⓓ주석 넉 줄 → 끝 행이 그 앞 · 조각 0 · ⓔ〃 승인 없이 맥락 · 값 칸 빈 채 · ⓕ목록 밖 열 → 다시 묻기 1 → ✗ · 까닭 · 가까운 후보 · ⓖ안전망 멈춤 · ⓗ이행 둘 대응표 · 하나 목록 · ⓘ`--variant` 한 줄 rc 2 — 전부 **전 FAIL**(명령 · 대응표 자리 없음 — `table_map` 호출 0 · 표지 없음) → **뒤 PASS**.
- 「왜」의 결함: 두 열 합치기 못 읽음 — 사라짐(열 처분 한 필드 여러 열) · 물려받은 코드가 선언 무시 — 사라짐(코드 사본 없음 · 읽기 하나) · 경계를 상위 날값으로 잼 — 사라짐(상위 맥락까지 본 값) · 열 판정 · 미정 상속 — 사라짐(대응표마다 · 대장 없음) · 헤더 없는 열 안 나옴 — 사라짐(모든 열) · `_by_headers` 조용한 세 갈래 — 사라짐(같은 헤더면 그 대응표 · 다르면 새) · 등록 장치 줄 수 — 코드 순감 −4,103.
- 지움 — 파일: `cli/interview.py` · `cli/register/{colmap,interview,ledger,variant}.py` · `kit/어댑터_스켈레톤.py` · `kit/참조어댑터/`(7) · 지시문 `1.3_interview` · `1.4_column_map` · `1.4_column_say` · `1.4_generate` / 명령 · 옵션: `--interview` · `--resume` · `--no-fewshot` · `--drop-interview` · `--variant` · `--schema-only`(→ `--revise`) · `review --instruct` · `--rows` · `--llm-coord` · `--extract` · `--use-basic` · `--no-basic`(치면 한 줄 · rc 2) / 함수: `preflight.header_candidate` · `title_row_suspect` · `col_heads` · `registry.variant_adapter` / 시험: 지운 장치 몫 −293(14 스위트 · `--why`).
- 줄 — 코드(py · 시험 밖) +1,164 −5,267 = **−4,103** · 시험 +302 −3,383 = **−3,081** · 새 코드 파일 2(`parser/table_read.py` · `cli/register/table.py`) · 새 손잡이 1(`blank_rate_gap`).
- 이행(fixture): `tests/fixtures/adapters/{cp,pfmea}.py` → 대응표 `{cp,pfmea}.json` — 옛 읽기 = 새 읽기(cp 30 = 30행 · pfmea 32 = 32행 · 다름 0) · 양식 고유 코드(ipqc) → 목록 · 옛 .py는 `tests/fixtures/old_adapters/`.
- 같은 그래프: 네 벌 rc 0 「전부 같다」 — 출처만 다름(맥락 꼬리): A 공정 노드 8 · 엣지 19 · 큐 1.
- **남은 옛 읽기의 종료 조건**: 사내 `python -m cli.register migrate` 뒤 `registry/maps/old_reading.json` 목록 0 → 다음 회차가 `table_read.load`의 .py 갈래 · `normalizer` 아래 채움 · 〃 풀이의 표 길을 지운다(이연대장 §4 #14).
- 자리 밖 수정: `core/build/polarity.py` · `cli/report_cause.py` · `core/build/entry.py` · `core/state/ids.py`(출처 꼬리를 떼고 찾는다 · 맥락 표지를 문서 해시에) · `parser/preflight.py`(부르는 곳 0인 셋) · `tools/four_way.py`(꼬리만 다름 = 같음) · `doctor.py`(스위트 설명).
- 어서션 2297 → 2004(+0 새 스위트 · −293 지운 장치 몫 — 그 성질은 연기 시험 ⓐ~ⓘ · B224 ⓑ · test_g3 B61 ③ · 킷 G15). 가결정 D-348. 명세 패치 `docs/안건/B265_명세패치.md` `--apply`(25항목 · 파일 4 · −11,813자) · **허브 몫** `docs/안건/B265_명세패치_문서1.md`(문서 1 C14 · C38 · M9 · 미러 본문 — 적용 안 함 · 재봉인 대상). 구조도 `01_등록_흐름` 전면 · `03_구축` 표의 맥락 · `00_전체_지도` · `05_조절_지도` · `06_손잡이_대장`. 가이드 2B §4 · 운영 런북 §2.
- 보인 것: `paths.register_debug` 부르는 곳 0(명세 §7.1이 적어 남김 — 정리 회차) · ingest-dir 안 깨진 .xlsx가 BadZipFile로 묶음 전체를 멈춘다(B265 전부터) · `tests/part_g4.py:405` 정의 없는 `V`(B265 전부터).
- 사내 config: `knobs.json`에 `memory_blank_gap`이 있으면 지운다 · 새 `blank_rate_gap`(기본 0.3 — 창작 기본값).

```
마감 한 줄 요약 — 기준 872d4d4 · HEAD 5398276 · 커밋 안 한 변경 108
[갱신] PROGRESS 최근 3회차 — 옮김 B262 → docs/archive/장부/PROGRESS_<회차>.md · 색인 1줄 · 남음 B264 · B265 · 이번 회차 B261
[갱신] 안건 정리 — 지움 B262_명세패치.md · B262_요청문.md
[PASS] 결정 번호 — 말번 D-348 · 이번 회차 새 번호 D-348
[PASS] 자산 해시 다시 쓰기 — 기록과 같다
[갱신] 바뀐 지시문 — 1.3_interview.md 지움 · 1.4_column_map.md 지움 · 1.4_column_say.md 지움 · 1.4_generate.md 지움 · 1.4_table_map.md 새 지시문(판 tm-1.0)
[PASS] 코드 지도 다시 만들기 — 그대로
[PASS] 사전 점검 test_g1_g2 · test_places — 118/118 PASS
[PASS] 층 어휘 정적 점검 — 층 어휘 정적 점검 — 낱말 7 · 위반 0건 · 등재 예외 1
[PASS] 레포 쓰기 정적 점검 — 레포 쓰기 정적 점검 — 시험 파일 108 · 위반 0건 · 등재 예외 2
[PASS] 문서 검사 일곱 — 위반 0 · 미러 위반 0
[PASS] 마감 doctor 1회 (병렬) — 합계 2004/2004 PASS · 클린 2회 동일 그래프 (완료판정 4) · rc 0 · 118초
[PASS] 네 벌 — 전부 같다 · 소요 4초 (rc 0)
[PASS] 연기 시험(실호출 갈래) — 연기 시험 — 전부 PASS · 코드 /home/user/ontology_system · 상태 (지움) (rc 0)
[PASS] §7 상한 — 파일 위반 0 · 함수 위반 0
[PASS] 자산 해시 — 기록과 같다
[PASS] 기대 수 기록 — 바뀐 스위트 없음 · 스위트 36 · 합 2004
FAIL 0 · 소요 166초 · 단계 전문 /tmp/onto_close_6cpqu5yk
==================================================================
```
