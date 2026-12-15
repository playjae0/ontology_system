# PROGRESS — B255 (옮겨진 회차 · 본문)

> `PROGRESS.md`는 최근 3회차만 싣는다(CLAUDE.md §7). B255의 본문을 여기로 옮겼다(B249 마감 때).

## B255 — 작업대 S1: 판단 통로 `--io json`(묻는 자리마다 need · 단계 이벤트 · end) · 묻는 자리 한 손 · `raw put` · TTY↔json 비교 도구 `tools/io_compare.py` (2026-12-11 · 칸 0.3 · 3.1)

> 요청문 `docs/안건/B255_요청문.md`(작업대 루프 구현 — S1만 · 판 줄은 사용자 위임 D-332 ①) · 반입 없음 — main `c30abd7` 위 가지 `claude/workbench-s1`.

- 판 줄 확인 — 허브 번호 없음(사용자 위임 · D-332 ①) · 전제는 요청문 §2 표를 레포와 대조(묻는 자리 표 · `_screen.answer` 한 손 · isatty 흩어짐 37 + 20) — 어긋남 0
- 마감 한 줄 1회 — FAIL 1(마감 doctor 2172/2286 · 붉은 스위트 7 전부 환경) · 클린 2회 같은 그래프 · 네 벌 전부 같다 · §7 상한 위반 0 · 층 어휘 · 레포 쓰기 위반 0 · 자산 해시 같다 · 기대 수는 기록 안 함 · 194초 · 환경 붉음은 PyMuPDF(`fitz`) · soffice · 한글 글꼴 부재 — 기준선 `c30abd7`에서도 같은 스위트 · 같은 줄이 붉다(intake · ingest_view B168 ⓕ · structure · g6_capture ⓐ · p1_csv 둘 · p1_media · p3_recover)
- 비교(`python tools/io_compare.py --base c30abd7` — 시나리오 4 · 39초 · 모두 같음): 기준 TTY == 지금 TTY == 지금 json(묻는 줄 수 · rc · data/ · registry/ 정규형 해시 · 거부 수)
  - register_prose(산문 등록 생성) 2/2/2 · need `register.sheet_roles` · `register.basic`
  - ingest_table(CP01 `--step`) 9/9/9 · need `ingest.go.*` 여덟 + `ingest.gate_table`
  - ingest_prose(RFQ01 `--step`) 8/8/8
  - ops_review(`ops review`) 2/2/2 · need `ops.review`
  - 정적 점검(`--static`): need 없는 `answer` 0 · `_screen.py` 밖 isatty 0 · `_screen.ask` 밖 input 0(기준선은 37 · 20 — 검출기가 잡는다)
  - need는 전부 폴백(고를 것 options는 S2) · 자리 이름 33(`cli/_io.SITES`)
- 바퀴 4 — ① 그래프 해시가 다름(노드 id ULID) → id를 `층:범주:이름`으로 ② `doc_registry.source_path`가 트리 자리 → 루트를 `<자리i>`로 ③ 등록 생성 TTY 3 vs need 2(하위 실행 poll을 묻는 줄로 셈) → 자식 프로세스 있으면 묻는 줄 아님 · 산문 인입 준비에 `--sheets` ④ 모두 같음 · 그 뒤 고른 회귀에서 붉음 5(그래프 파일 자리 · 칸 머리말 · `# [사용법]` 표시 · 한 인자 대역 `ask` · `ISC.sys` 대역 자리) 고침 → 다시 비교 모두 같음
- 줄 — cli · core · run.py +397 −89(새 `cli/_io.py` 178 · `cli/raw.py` 59 · 묻는 자리 26곳 `need=` · isatty → `_screen`) · `cli/ingest_screen.py` 800줄(상한 그대로) · `machine_gate` 120줄(판정 이벤트를 `_round_event`로) · 도구 +466(`tools/io_compare.py` 404 · 시나리오 4) · 시험 +21 −64(어서션 고침 0 · 더함 1 — json 통로 · 지움 0 · 배관: `_drive`를 io_compare에 맡김)
- 가결정 D-332 · 명세 패치 `docs/안건/B255_명세패치.md` `--apply`(문서 7 §7.1 두 줄 · §7.5 한 문장 +373자 · 문서 1 · 2 바꿈 0)
- BLOCKERS 새 줄 0 · 다음 회차 S2(고를 것 options · `pick` · frame_format — 요청문 §9-6 계약 여부 먼저)
- 사내 — 환경 붉음(PyMuPDF · soffice · 한글 글꼴)은 사내 PC에서 같은 명령으로 확인
- 소요 약 4시간 — 전제 · 읽기 40분 · 통로 · 자리 전환 90분 · 비교 도구 · 바퀴 4 60분 · 회귀 · 고침 40분 · 명세 · 장부 · 마감
