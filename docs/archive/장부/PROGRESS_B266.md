# PROGRESS — B266 (옮겨진 회차 · 본문)

> `PROGRESS.md`는 최근 3회차만 싣는다(CLAUDE.md §7). B266의 본문을 여기로 옮겼다(B261 마감 때).

## B266 — 이행이 사내 꼴 어댑터를 받는다 · 이행은 doc_type 하나 때문에 멈추지 않는다 · 안전망은 늘 때만 (2026-12-22 · 칸 1.4)

> 요청문 `docs/안건/B266_요청문.md`(hub_265 — 붙여넣은 글로 반입 · zip 없음) · main `ed6b6c7` 위 반입 `c24e4f5`.

- 판 줄 「판: hub_265」.
- 연기 시험 길(고치기 전 → 뒤): ⓐ옛 어댑터 다섯으로 `migrate` — 전 `table.py:528 TypeError: unhashable type: 'list'`(사내와 같은 줄 · 목록 파일 없음) FAIL → 뒤 「바꿈 3 · 목록 2」 끝까지 · 사내 꼴 `b266y4` 대응표 PASS · 그 대응표로 인입 — 전 대응표 없음(맥락 출처 없음) FAIL → 뒤 F · G 두 열 값이 다 개체 · fill_down 필드 「맥락 R」 PASS · ⓑ표본 깨진 `b266bk` — 전 이행 전체 멈춤 FAIL → 뒤 그것만 「읽기 실패 — …」 목록 · 목록 파일 있음 PASS · ⓒ다시 `migrate` — 전 FAIL → 뒤 「바꿈 0 · 목록 2」 PASS · ⓓ등록 때 60% 빈 필드가 0%인 문서 — 전 `SafetyStop` FAIL → 뒤 멈추지 않음 · 「안전망 참고 — '관리항목' 빈 칸 0%(등록 때 60%) · 줄었다 — 멈추지 않음」 PASS · ⓔB265 ⓖ(0% → 60% 멈춤) 전 · 뒤 PASS.
- 옛 `expects` 키 전수(키 · 대응 · 처음 쓴 회차): `sheet` · `header_row` · `header_labels` · `data_start_row` — 그대로(참조 어댑터 · 스켈레톤 — B217 이전) · `columns` — 글자 · **열 목록**(한 필드 여러 열 — 스켈레톤 B64 · 변형 B263) · `required` → 「있어야 하는데 없음」(B217 이전) · `fill_down` — 목록 · **`{fields, scope}`**(B217) → 「윗행과 같음」 승인 「이행」 · `ditto_mark` — 받음(〃는 늘 맥락 — 대조가 가른다 · B217 이전) · `multi_value_fields` · `multi_value_seps` · 단수 `multi_value_field` · `multi_value_sep`(목록으로) · `context_key` — 그대로(B217 이전) · `multi_value_groups` — 그대로(B211) · `int_fields` — 그대로(fixture) · `sample_path` — 받음 · 쓰지 않음(B217 이전) · `<키>_cell` · `<키>_pattern` — 문서 정보 칸 → `doc_info`(B250) · 그 밖 → 「모르는 expects 키 <이름>」 목록.
- fixture(손으로 쓰지 않음): B264 판 `986a56e` 작업 트리에서 그 판의 연기 시험 「B263 ⓓ」 길만 돌려(`register generate b263d process Y4.xlsx --variant` · pty Enter · 승인자 · column_map 고정 답) 남긴 `registry/adapters/b263d@Y4.py` · `schemas/b263d.json` · `Y4.xlsx` → `tests/fixtures/old_adapters/b266_y4.{py,json,xlsx}`(머리 주석에 판 · 길) · 깨진 표본 `b266_broken.xlsx`.
- 줄 — 코드 +53 −35 = **+18**(예산 +40) · 새 코드 파일 0 · 새 손잡이 0 · 시험: 연기 시험 길 +4 −2(B265 ⓗ 둘 → B266 ⓐ ~ ⓒ) · ⓓ +2(준비 · 감소).
- 자리 밖 수정: `core/state/knobs.py` 손잡이 설명 한 줄(`show knobs`가 보이는 뜻이 「다르면」이었다).
- 가결정 D-349. 명세 패치 `docs/안건/B266_명세패치.md` `--apply`(4항목 · 문서 2 · 6 · 7 · +235자 · 문서 1 0 · 재봉인 0). 구조도 `01_등록_흐름` 이행 절 · `06_손잡이_대장` 2.3 줄. 가이드 2B §4 안전망 · 7-2 한 줄.
- 남은 옛 읽기의 종료 조건 그대로(이연대장 §4 #14 — 사내 `migrate` 목록 0 → 옛 읽기 지움 · B267).

```
마감 한 줄 요약 — 기준 c24e4f5 · HEAD c24e4f5 · 커밋 안 한 변경 18
[갱신] PROGRESS 최근 3회차 — 옮김 B264 → docs/archive/장부/PROGRESS_<회차>.md · 색인 1줄 · 남음 B265 · B266 · 이번 회차 B261
[갱신] 안건 정리 — 지움 B264_명세패치.md · B264_요청문.md
[PASS] 결정 번호 — 말번 D-349 · 이번 회차 새 번호 D-349
[PASS] 자산 해시 다시 쓰기 — 기록과 같다
[PASS] 바뀐 지시문 — 없음(반입 커밋 대비)
[갱신] 코드 지도 다시 만들기 — 바뀌었다 — 커밋에 넣는다
[PASS] 사전 점검 test_g1_g2 · test_places — 118/118 PASS
[PASS] 층 어휘 정적 점검 — 층 어휘 정적 점검 — 낱말 7 · 위반 0건 · 등재 예외 1
[PASS] 레포 쓰기 정적 점검 — 레포 쓰기 정적 점검 — 시험 파일 108 · 위반 0건 · 등재 예외 2
[PASS] 문서 검사 일곱 — 위반 0 · 미러 위반 0
[PASS] 마감 doctor 1회 (병렬) — 합계 2004/2004 PASS · 클린 2회 동일 그래프 (완료판정 4) · rc 0 · 131초
[PASS] 네 벌 — 전부 같다 · 소요 3초 (rc 0)
[PASS] 연기 시험(실호출 갈래) — 연기 시험 — 전부 PASS · 코드 /home/user/ontology_system · 상태 (지움) (rc 0)
[PASS] §7 상한 — 파일 위반 0 · 함수 위반 0
[PASS] 자산 해시 — 기록과 같다
[PASS] 기대 수 기록 — 바뀐 스위트 없음 · 스위트 36 · 합 2004
FAIL 0 · 소요 185초 · 단계 전문 /tmp/onto_close_sy5v1nbx
==================================================================
```
