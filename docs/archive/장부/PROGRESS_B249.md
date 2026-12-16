# PROGRESS — B249 (옮겨진 회차 · 본문)

> `PROGRESS.md`는 최근 3회차만 싣는다(CLAUDE.md §7). B249의 본문을 여기로 옮겼다(B252 마감 때).

## B249 — 날짜 칸 등록 결함 · LLM 시간 계측(끝 표 「시간(초)」 · 명령 끝 「시간 —」) · 판정 벡터 gc · 연결 보강과 쪽 대상 연결을 동시에 — 결과는 지금과 같다 (2026-12-15 · 칸 2.x · 0.4)

> 요청문 `docs/안건/B249_요청문.md`(hub_248) · 반입 `861d99a`(B248 머지 `96978e9` 위).

- 판 줄 확인 — 셋째 줄 「판: hub_248」 · 전제 대조표 전부 같다(반입 판에서 다시 잼)
- ⓪ 재현(고치기 전): ①날짜 · 시각 칸 표본 `register generate` → `[결함] encoder.py:182 · TypeError: Object of type datetime is not JSON serializable · 단계 generate` ②`store._dumps` — 폴백 `Object of type datetime is not JSON serializable` · orjson `Type is not JSON serializable: datetime.timedelta` ③`vectors("판정")` → `gc()` → 다시: gc 지운 2 · 둘째 임베딩 2(고친 뒤 0 · 0)
- ⓐ PASS 날짜 칸 — generate 통과 · 입력 패키지에 isoformat · str · 셀 값 datetime 그대로 · 날짜 없는 자료 바이트 같음 · orjson 길도 같은 글자(작업 폴더 orjson으로 대조 — 이 환경은 폴백 길) · 기존 `default=str` 13자리 변경 0
- ⓑ PASS 계측 — 보강 8호출 × 0.05초: 동시 1 · 4 모두 지점 시간 ≈ 0.4초(동시 4는 경과보다 크다) · 임베딩 전송 시간 · 로그 「소요」 · 사람 대기가 「시간 —」 줄에 · mock이면 줄 0 · 끝 표와 md가 같은 칸 함수
- ⓒ PASS 판정 벡터 — gc 뒤 다시 쓰면 임베딩 0 · 질의 벡터 gc 시험(B161) 그대로
- ⓓ PASS 연결 보강 — 동시 1 · 4(무작위 0~200ms)에서 대장 link 행(사용량 귀속 포함) · 엣지 · 결론 줄 · `LAST` 같음 · 「이미 붙음」 표본에서 미리 판단 버림 1(동시 1은 0) · 상한 2 < 계획에서도 같음 · 재생 시험 그대로
- ⓔ PASS 쪽 대상 연결 — 동시 1 · 4에서 연결 기록 · 새 보존분 · 진행 사건 차례 같음 · 보존분이면 호출 0
- ⓕ — 동시 1 전 스위트 · `gateway.py` 799 → 798(순증 −1 — 머리 docstring 두 단락 지움) · 네 벌 · §7 상한 · 명세 `--apply` · 마감 한 줄(아래)
- ① 규칙을 건 자리 — `core/state/store.plain`(저장 두 길) · `cli/register` 27자리(`__init__` · `confirm` · `draft` 셋 · `gate` · `generate` 여덟 · `interview` 넷 · `ledger` 둘 · `rehearsal` · `variant` 셋 · `view`) · `kit/`는 core를 못 들여 `default=str` 다섯(`run_adapter` 505 · 512 · 628 · `render_review` 112 · 235) — D-335 ①
- **시간 표**(가짜 지연 200ms · 대상 20 · 창작 표본 — 메커니즘 확인): 연결 보강 4.16 → 1.12초 · 쪽 대상 연결 4.05 → 1.02초(동시 1 → 4 · 결과 같음)
- 줄 — 코어 · 파서 · cli 58,316 → 58,412(+96 · kit 순증 0) · 지운 줄 84 · 시험 +150(어서션 +5 — B249 ⓐ · ⓑ · ⓒ · ⓓ · ⓔ · 고침 0 · 지움 0) · 새 파일 0 · 새 손잡이 0 · 새 명령 0 · 프롬프트 0
- 가결정 D-335 · 명세 패치 `docs/안건/B249_명세패치.md` `--apply`(문서 7 다섯 +355자 · 문서 1 0) · 구조도 00 「LLM 지점」 표 · 02 「LLM 동시 호출」 · 06 대장 넷 · 큐 19종(03 · 00 · 부품카드)
- 사내 — 「마감 확인 끝」 뒤 · 표 등록 다시(`register generate`) · 평소대로 인입 → 명령 끝 `시간 — 경과 n분 · LLM 호출 합 n분(상위 지점 셋: …) · 사람 대기 n분(m번)` 한 줄을 옮겨 적는다
