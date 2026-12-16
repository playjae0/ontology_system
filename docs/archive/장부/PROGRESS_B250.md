# PROGRESS — B250 (옮겨진 회차 · 본문)

> `PROGRESS.md`는 최근 3회차만 싣는다(CLAUDE.md §7). B250의 본문을 여기로 옮겼다(B254 마감 때).

## B250 — 변형 등록은 컬럼 대응표: LLM은 대응 제안만 · 코드가 사실을 재고 어댑터를 조립 · 사람은 한 화면 확정 · 관문 FAIL은 같은 화면(재생성 0) · 후보 벡터 꼴 결함 · 마감의 실호출 연기 시험 (2026-12-16 · 칸 1.4 · 0.3)

> 요청문 `docs/안건/B250_요청문.md`(hub_249) · 반입 `bc078a5`(main `900a13c` 위).

- 판 줄 확인 — 셋째 줄 「판: hub_249」 · 전제 대조표 전부 같다(반입 판에서 다시 잼)
- ⓪ 재현(고치기 전): ①이름 셋 바꾸고 새 열 하나 · 순서 바꾼 표본 `generate --variant` → `[FAIL] G39 … ['비고']` · `[FAIL] G49 … ['비고']` → 재생성 → 같은 FAIL → 「같은 FAIL이 되풀이된다 (G39 · G49) — 재생성이 이것을 못 고친다」(generate 2호출 · rc 1) ②틀린 대응 → `[FAIL] G4L … attribute 열 '측정방법'(대상 열 '관리항목') — 값이 갈리는 대상 2 / 잴 수 있는 대상 2` → 재생성 1 → 같은 G4L(generate 2호출) ③후보 추림 임베딩이면 `gate_judge.nearby` → `AttributeError: 'str' object has no attribute 'items'`(`core/query/vectors.py:137 _fit_rows`) · 연기 시험을 고치기 전 판에서 — FAIL 5(①②③ · ④ 골격 칸 판단 Traceback · ⑤ 쪽 대상 연결 같은 AttributeError) · ④ 표 인입 · ⑥ · ⑦ PASS
- ⓐ PASS 조립 — 변형 V1(이름 셋 · 새 열 · 순서) 사람 고침 0 → 관문 50/0 PASS · 어댑터 키 = 스키마 fields(G39 PASS · G49 `[]`) · `extract()` 바이트 같음 · 스키마 바이트 같음 · generate 호출 0 · 대응 제안 1
- ⓑ PASS 대응표 — 이름 같음(코드) · LLM은 남은 셋만 · 「← 확인」 + 표본 값 · 「← 필수, 비어 있음」이면 확정 안 함 · 고칠 줄 세 꼴 · 못 알아들은 조각 되보임 · `n` · 비대화형 멈춤 줄 · 판(지시문 · 표본 해시)이 같으면 저장 표 그대로
- ⓒ PASS G4L — 그 줄에 「← 이번 컬럼 '관리 기준'은 한 대상에 값이 여럿(대상 2개 중 2) — 대응이 맞나?」 · 재생성 0 · 맞다고 Enter → 세 갈래 물음 · ③이면 그 줄을 비우고 다시 확정 · 파일에서 7/8을 바꿔 다시 치면 관문 PASS
- ⓓ PASS 예외 길 — 헤더 두 줄 표본 → 「가장 가까운 양식의 읽기 코드로 이 표를 읽지 못했다 — G31 …」 → 물음 → 생성(지시 첫 문단이 고정 문단 · `by` 자동(예외 길)) → G4V PASS → 확정 · 인입
- ⓔ PASS 후보 벡터 — `nearby` 한 번에 `_vec` 질의 1 · 후보 1(`cand=True`)
- ⓕ PASS 연기 시험 — `tests/smoke_live.py` 일곱 길 전부 PASS(고치기 전 판 FAIL 5 — 위) · `tools/close.py` 단계 「연기 시험(실호출 갈래)」
- ⓖ — 새 doc_type · 산문 · 인입 선택 · 확정 시험 그대로 · 네 벌 · §7 상한 · 명세 `--apply` · 마감 한 줄(아래)
- 지운 함수와 대체 — `variant.match` · `table` · `added`(매칭 표 → 대응표의 이름 같음 · LLM 제안) · 칸 더하기(→ 세 갈래 물음의 스키마 판) · 확정 충돌 검사(→ 대응표가 한 변형의 열만 잇는다) · `unlock`(`mock_told` · `enforce` → 고칠 줄) · `orphans` · `ask_orphans`는 남김(새 doc_type 관문 · 뷰가 부른다 — 변형 길은 닿지 않는다)
- 호출부 전수 — `gate._finish_generate`(인자 `verdict` 더함 · 기본 None): `generate.py` 네 자리 그대로 · `colmap.run` · `colmap._exception` 새 · `variant.settle`(꼴 같음): `draft.py` 두 자리 · `colmap.assemble` · `variant.lock`(꼴 같음 · 늘 대응표로): `gate.py` 한 자리 · `variant.own`(새): `variant.orphans` · `ledger.sync_ledger` · `gate_judge.nearby`(꼴 같음 · 안의 `_vec` 두 부름을 고침): `gate_judge.judge` · `link._page`(실호출 길 — 연기 시험 ④ · ⑤가 탄다) · `matcher._vec`(꼴 같음): `gate_judge.nearby` · `matcher` 안 · 지운 `match` · `table` · `added`: 부르는 곳 0(`git grep`)
- 줄 — 코어 · 파서 · cli 58,412 → 58,630(+218 · 새 파일 `colmap.py` 300 포함 · 지운 줄 127 · kit 0) · 시험 +121(`smoke_live.py` 134 · 픽스처 31 · `test_p3_register` −44) · 어서션 +1 · 고침 9 · 지움 5(B213 ⓑ 매칭표 · B213 ⓔ 칸 더하기 · B213 충돌 · B220 ⓓ 옮김 · B221 ⓒ 확정 매칭 → 초안 — 그 성질은 대응표 · 고칠 줄 · G4V가 잡는다) · 새 파일 둘(코드 · 지시문) + 연기 시험 둘 · 새 손잡이 0 · 새 명령 0
- 가결정 D-336 · 명세 패치 `docs/안건/B250_명세패치.md` `--apply`(문서 6 셋 · 문서 7 둘 · +800자 · 문서 1 0) · 구조도 01 「변형 — 컬럼 대응표」 절 · 00 LLM 지점 ⑤ 줄 · 칸 대장 1.4 · 가이드 2B 변형 줄 · CLAUDE.md §8 「호출부 전수」
- 보인 것 — 변형의 `review --instruct`는 지금도 LLM 재생성(`view.py`는 고칠 자리 밖 · G4V가 대응표로 잰다) · `core/llm/gateway.py`(고칠 자리 밖) 태그 두 줄(순증 0 — 닫힌 12의 ⑤ 안 태그 · D-336 ①) · 대응표 화면 「기존 표본」은 기본 등록의 표본 파일이 남아 있을 때만
- 사내 — 「마감 확인 끝」 뒤 · 막혔던 표를 다시 `python -m cli.register generate <dt> <층> <표본> --variant` → 대응표 화면에서 「← 확인」 줄의 양쪽 표본 값 · 「← 필수」 줄 · 「이번 문서에만 있는 컬럼」을 본다 → 고칠 줄 예 `6=점검 항목 · 9=없음 · 가=11` → Enter → 관문 PASS면 뷰 · `confirm --by`
- 마감 한 줄(`python tools/close.py --base bc078a5` 1회 · FAIL 0 · 170초):

```
마감 한 줄 요약 — 기준 bc078a5 · HEAD bc078a5 · 커밋 안 한 변경 24
[갱신] PROGRESS 최근 3회차 — 옮김 B247 → docs/archive/장부/PROGRESS_<회차>.md · 색인 1줄 · 남음 B248 · B249 · B250
[갱신] 안건 정리 — 지움 B247_명세패치.md · B247_요청문.md
[PASS] 결정 번호 — 말번 D-336 · 이번 회차 새 번호 D-336
[갱신] 자산 해시 다시 쓰기 — 다시 씀 — 새 prompts/1.4_column_map.md
[갱신] 바뀐 지시문 — 1.4_column_map.md 새 지시문(판 cm-1.0)
[갱신] 코드 지도 다시 만들기 — 바뀌었다 — 커밋에 넣는다
[PASS] 사전 점검 test_g1_g2 · test_places — 119/119 PASS
[PASS] 층 어휘 정적 점검 — 층 어휘 정적 점검 — 낱말 7 · 위반 0건 · 등재 예외 1
[PASS] 레포 쓰기 정적 점검 — 레포 쓰기 정적 점검 — 시험 파일 109 · 위반 0건 · 등재 예외 2
[PASS] 문서 검사 일곱 — 문면 문서 10종 · 부정형 문면 777개 · 위반 0건 · 경로 총 0건 — 통과 · 문서간 총 0건 — 통과 · 가이드 총 0건 — 통과 · 자산 총 9건 — 판정 대상 · 미러 미러 쌍 7 · 위반 0건 — 통과 · 모양 취소선 1 · 1500자+ 줄 0 · 표 칸 밖 0 · [개정] 표지 2 · 붙음 0 (기준 1 · 0 · 
[PASS] 마감 doctor 1회 (병렬) — 합계 2293/2297 PASS · 클린 2회 동일 그래프 (완료판정 4) · rc 0 · 149초
[PASS] 네 벌 — 전부 같다 · 소요 4초 (rc 0)
[PASS] 연기 시험(실호출 갈래) — 연기 시험 — 전부 PASS · 코드 /home/user/ontology_system · 상태 (지움) (rc 0)
[PASS] §7 상한 — 파일 위반 0 · 함수 위반 0
[PASS] 자산 해시 — 기록과 같다
[갱신] 기대 수 기록 — 바뀜 1 — test_p3_register −4(사유 B250 변형 매칭표 · 칸 더하기 · 확정 충돌 · 옮김 · 확정 매칭 초안 어서션 지움 5(대응표 · 고칠 줄 · G4V가 잡는다) + 대응표 1) · 스위트 36 · 합 2293
FAIL 0 · 소요 170초
```
- 소요 — 읽기 · 전제 대조 · ⓪ 재현 약 40분 · 구현 약 3시간 · 시험 작성(연기 시험 포함) 약 1시간 30분 · 마감 한 줄 1회 3분
