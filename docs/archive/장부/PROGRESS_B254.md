# PROGRESS — B254 (옮겨진 회차 · 본문)

> `PROGRESS.md`는 최근 3회차만 싣는다(CLAUDE.md §7). B254의 본문을 여기로 옮겼다(B258 마감 때).

## B254 — 변형은 코드 생성 0(예외 길 · 변형 지시 재생성 지움) · 사람이 친 이름도 LLM이 읽는다 · 부르는 곳 0 일곱 · 흔들리는 시험 둘 (2026-12-16 · 칸 1.4 · 0.3)

> 요청문 `docs/안건/B254_요청문.md`(hub_253) · 반입 `85db426` · B253 `9406d96` 위.

- 판 줄 「판: hub_253」 · 전제 대조표 B253 커밋 판에서 다시 잼 — 같다 · ⓪ 재현(고치기 전 · `9406d96`): 문서 좌표 답 「노칭 쪽 프레스」 → 「골격 목록에 없다」 멈춤(LLM 0) · 처분 `m 노칭 쪽 프레스` → 「[거부] 합칠 골격 노드 '노칭 쪽 프레스'가 없다」 · 건너뜀.
- ⓐ PASS CLAUDE.md §8 문장(그대로 1회). ⓑ PASS 변형 코드 생성 길 0 — 표 구조를 못 읽으면 한 줄 + rc 1(새 doc_type 다음 줄) · 변형 `review --instruct` · `--resume`은 「변형은 대응표로 고친다」 한 줄 · G4V 그대로(대응표 열을 버린 어댑터 → FAIL).
- ⓒ 조사 표 — `variant.py` · `draft.py` · `interview.py` · `ledger.py`: 지움 `variant_of` · `inherit` · `identity` · `schema_diff`(+ `settle` 한 줄) · 남김 — 나머지 전부 부르는 곳 있음(`orphans` · `ask_orphans` · `ask_header` · `enforce` · `lock` ← 관문 · `of` ← 확정 · 관문 · 생성 · 뷰 · `nearest` ← `prepare` · 문답 · `_keep` ← 대응표 · 대장 · `spots` · `gate_all` · `status_lines` · `split` · `work` ← 확정 · 뷰 · `judge` · `default_name` · `prepare` ← 생성 · `mock_told` ← `cli/interview.py`).
- ⓓ PASS 친 이름 — 정확 하나 → LLM 0 · 「노칭 쪽 타발기」 → 목록에서 고름 → 「이렇게 읽었다 — … → 노칭::노칭 타발」 → Enter 적용 · 목록 밖 → 버림 한 줄 · 처분 `m <이름>`이 같은 함수(`cli/provisional_ask.read_name`).
- ⓔ PASS 일곱 함수 0 · 남김 감사(D-340 ⑥) — 지움: 예외 길(D-336 ⑧) · 변형 지시 재생성(D-336 ⑦) · `toc.contiguous`(D-321 ⑧) · 남김: 아래 표.
- ⓕ PASS 부하(4코어에 CPU 태우기 8 + `doctor --only ingest_view g6_rehearsal`) 5회 연속 — 82/0 · 18/0 다섯 번 · 「20종」 → 19(주석 7 · 명세 6).
- ⓖ PASS 사용자처럼 끝까지(pty · 실호출 길 · 전송만 가짜) — 표본 시트 '점검표' · 헤더 4행 · 열 순서 바뀜 · 이름 둘 · 새 열 → 말 둘 → 확정 → 관문 51/0 → 뷰 → `confirm` → `ingest-file` rc 0 · 기존 양식 인입(T4) rc 0 · 산문 등록 · 확정 rc 0(새 표 doc_type 등록은 mock 픽스처 이름이 하나뿐이라 회귀 `test_p3_register`가 잰다).
- 남긴 것 — `parser/toc.py` `code_ladder` · `rank_of` · `TOC_VERSION` · `_toc`의 `first` · `rank` 갈래(문서 6 §6.4가 이름 · 규칙으로 적는다 — 지우려면 그 문단 개정) · 등록 단 옛 꼴 읽기(`ledger` 「옛 꼴」 · `interview` 옛 문답 꼴 — 재생성 불가 자산) · `cli/_gate.py` 주석 · `registry.py` 머리말 낱말(고칠 자리 밖) · `구조_지도`(생성물) · 옛 판 확정 재생(지금 동작).
- 줄 — 코어 · 파서 · cli 58,785 → 58,594(B254 −191 · +87 −278) · 합계 58,764 → 58,594(−170) · 새 파일 0 · 새 손잡이 0 · 새 명령 0 · `tools/io_compare.py` +13(고칠 자리 밖 — 시험 운전 도구 · ⑥의 원인 자리).
- 어서션 +1 · 삭제 3(2299 → 2297) — +1 `test_coord` B254 ⓓ(친 이름 → 정확 LLM 0 · 목록에서 고름 · 되보임 · 목록 밖 버림 · 처분 m 같은 함수) · 지움 `test_p3_register` B213 ⓓ(변형 물려받기 — 기능 지움) · `test_places` I2 병합 후보(`merge_targets` 지움) · `test_query` `docs_of`(함수 지움) · 고침 B213 ⓒ(변형 검수 지시 = 한 줄 · 대응표 열을 버린 어댑터 G4V FAIL) · B220(빈 칸 표본 → 새 doc_type 한 줄 · 다시 친 판은 사람(이전) · 생성 0)
- 가결정 D-340 · 명세 패치 `docs/안건/B254_명세패치.md` `--apply`(9항목 · 문서 2 · 4 · 6 · 7 · +249자 · 문서 1 0 · 재봉인 0) · 구조도 `01_등록_흐름` · `02_파싱과_추출` · `03_구축` · `00_칸_대장`.
- 보인 것 — 생성이 입력 패키지 전에 멈춘 doc_type에 `confirm`을 치면 `[결함] gate.py:362 · KeyError: 'samples'`(이 회차 전부터 · 고치지 않음).
- 마감 한 줄(`python tools/close.py --base 85db426` 2회 — 1회째 FAIL 1(사전 점검 `test_places` 31/32 — 줄어든 수는 같은 실행 끝에 `--why`로 기록 · 그 밖 전부 PASS) · 2회째 FAIL 0 · 160초):

```
마감 한 줄 요약 — 기준 85db426 · HEAD 9406d96 · 커밋 안 한 변경 57
[PASS] PROGRESS 최근 3회차 — 그대로 · 남음 B252 · B253 · B254
[PASS] 안건 정리 — 그대로
[PASS] 결정 번호 — 말번 D-340 · 이번 회차 새 번호 D-339 · D-340
[PASS] 자산 해시 다시 쓰기 — 기록과 같다
[갱신] 바뀐 지시문 — 1.4_column_map.md 판 올림 cm-1.1 → cm-1.2 · 1.4_column_say.md 새 지시문(판 cs-1.0) · 1.4_generate.md 판 올림 1.21 → 1.22
[PASS] 코드 지도 다시 만들기 — 그대로
[PASS] 사전 점검 test_g1_g2 · test_places — 118/118 PASS
[PASS] 층 어휘 정적 점검 — 층 어휘 정적 점검 — 낱말 7 · 위반 0건 · 등재 예외 1
[PASS] 레포 쓰기 정적 점검 — 레포 쓰기 정적 점검 — 시험 파일 109 · 위반 0건 · 등재 예외 2
[PASS] 문서 검사 일곱 — 문면 문서 10종 · 부정형 문면 782개 · 위반 0건 · 경로 총 0건 — 통과 · 문서간 총 0건 — 통과 · 가이드 총 0건 — 통과 · 자산 총 9건 — 판정 대상 · 미러 미러 쌍 7 · 위반 0건 — 통과 · 모양 취소선 1 · 1500자+ 줄 0 · 표 칸 밖 0 · [개정] 표지 2 · 붙음 0 (기준 1 · 0 · 
[PASS] 마감 doctor 1회 (병렬) — 합계 2297/2297 PASS · 클린 2회 동일 그래프 (완료판정 4) · rc 0 · 136초
[PASS] 네 벌 — 전부 같다 · 소요 3초 (rc 0)
[PASS] 연기 시험(실호출 갈래) — 연기 시험 — 전부 PASS · 코드 /home/user/ontology_system · 상태 (지움) (rc 0)
[PASS] §7 상한 — 파일 위반 0 · 함수 위반 0
[PASS] 자산 해시 — 기록과 같다
[PASS] 기대 수 기록 — 바뀐 스위트 없음 · 스위트 36 · 합 2297
FAIL 0 · 소요 160초 · 단계 전문 /tmp/onto_close_fqd6rtwy
```
- 소요 — 읽기 20분 · 구현 70분(B253 25 · B254 45) · 시험 작성 40분(⑥ 부하 5회 15분 · ⓖ pty 대본) · 마감 한 줄 2회 각 3분
