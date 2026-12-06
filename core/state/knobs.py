# -*- coding: utf-8 -*-
"""칸 0.5 — **사내 손잡이** — 사내 실측으로 정할 값은 사내에서 바꿀 수 있어야 한다 (B91 ⑤).

사내 실측은 이 레포로 가져올 수 없다 — 그래서 값을 정할 **분포는 사내 화면에** 보이고
(`python run.py show knobs` → 손잡이마다 분포를 보는 명령), 값은 **상태 루트의 한 파일**
`$ONTO_HOME/knobs.json`으로 바꾼다. 없으면 전부 기본값이고 **기본값 = 코드 상수**다(값의
자리는 코드 한 곳 — 두 벌 0).

**닫힌 목록이다** — 모르는 키 · 형이 다른 값은 거부한다(`KnobError` — 문면 + 다음 줄).
조용히 무시하면 사람은 바꾼 줄 알고 결과는 그대로다.

전달 두 갈래:
- **파서 손잡이**(청크를 가르는 셋 · 형태 판정 · 시트 제안) — 파서는 core를 모르므로
  `parser.tuning.apply`로 **주입**한다(상태 루트가 정해질 때 한 번 — `paths.home()`).
  킷(subprocess)은 `--knobs <파일>`로 같은 값을 받는다.
- **core 손잡이**(근거 수집 상한 · 렌즈 · 시트 자동 · ref 근처) — 쓰는 자리가 `get(이름)`으로
  읽는다(기본값은 그 모듈의 상수).

**기록**: 산출을 바꾸는 값은 그때 쓴 값과 출처(`default`/`file`)를 인입 기록에 남긴다
(`record()` — 손잡이 파일이 있을 때만 · 없으면 기록 모양이 지금과 같다).
"""
from __future__ import annotations

import importlib
import json

from core import paths

#: 손잡이 — 이름: (주인 모듈, 속성들, 형, 무엇, 분포를 보는 자리)
#: 형: `int`(≥1) · `int0`(≥0) · `range`([작은, 큰] 정수 · 1 ≤ 작은 < 큰) ·
#:     `pair0`([≥1 정수, ≥0 정수]) · `dict`(기본값과 같은 키 · 수) · `pct`(1~100 정수) ·
#:     `choice:<값|값…>`(닫힌 문자열 — B104 ②)
#:     `bool`(true · false — B156 ⑤) · `unit`(0 < 수 ≤ 1 — B181 ⑤) · `widths`(≥1 정수 목록 · 큰 것부터 — B185 ①)
KNOBS = {
    "heading_max_chars": ("parser.struct_map", ("HEADING_MAX_CHARS",), "int",
                          "제목 후보의 최대 글자 — 넘는 번호 행은 제목이 아니다",
                          "python run.py show dist headings"),
    "chunk_rows": ("parser.struct_map", ("CHUNK_MIN", "CHUNK_MAX"), "range",
                   "청크 목표 행 구간 — 분할 레벨 선택의 기준",
                   "python run.py show dist chunks"),
    "chunk_max_chars": ("parser.struct_map", ("CHUNK_MAX_CHARS",), "int",
                        "청크 글자 상한 — 넘는 청크만 행 경계로 가른다",
                        "python run.py show dist chunks"),
    "sheet_thresholds": ("parser.form", ("SHEET_THRESHOLDS",), "dict",
                         "시트 역할 로직 제안의 문턱(글자비 · 행 · 평균 길이)",
                         "python run.py show dist sheets"),
    "form_auto": ("parser.form", ("AUTO_MIN_FOR", "AUTO_MAX_AGAINST"), "pair0",
                  "형태 판정 자동 조건 [찬성 최소, 반대 최대]",
                  "python run.py show dist forms"),
    "skeleton_column_pct": ("parser.tagger", ("SKELETON_COLUMN_PCT",), "pct",
                            "등록 관문 골격 값 열 문턱(%) — entity 열의 값이 이 비율 이상 골격 목록에 있으면 "
                            "FAIL(좌표·anchor로 매핑해야 한다)",
                            "등록 관문 화면 G4H 줄 — 열마다 골격 값 k/n"),
    "coord_pair_pct": ("parser.coord_pairs", ("COORD_PAIR_PCT",), "pct",
                       "등록 관문 공정 짝 문턱(%) — 상위·하위가 둘 다 골격에 맞은 표본 행 중 상위 어긋남이 이 비율 "
                       "이상이면 FAIL(열이 뒤바뀌었거나 매핑이 틀렸다)",
                       "등록 관문 화면 G4I 줄 — 둘 다 골격에 맞은 m행 중 어긋남 k행 · 인입 공정 짝 표"),
    "memory_blank_gap": ("cli.interview", ("MEMORY_BLANK_GAP",), "unit",
                         "열 기억 어긋남 문턱 — 기억과 이번 표본의 빈 칸 비율 차가 이 값 이상이면 그 열을 묻는다(변형 · 개정 문답)",
                         "변형 · 개정 문답 첫 라운드 — 열 확인 줄(⚠ 어긋남)"),
    "collect_limit": ("core.query.query", ("COLLECT_LIMIT",), "int",
                      "근거 수집 상한(청크)", "python run.py show dist evidence"),
    "ref_limit": ("core.query.query", ("REF_LIMIT",), "int0",
                  "ref 노드 근처 상한 — 링킹 노드 표기가 든 참조 시트 청크 [관련 원문] 몇 건(0=끔)",
                  "python run.py show dist ref"),
    "lens_min_score": ("core.build.lens", ("LENS_MIN_SCORE",), "int0",
                       "렌즈 관련성 문턱 — 청크에 그 층 어휘가 몇 종 나와야 부르나(렌즈 둘 이상 · 0=거르지 않음)",
                       "python run.py show dist lens"),
    "lens_call_cap": ("core.build.lens", ("LENS_CALL_CAP",), "int",
                      "문서당 렌즈 호출 상한 — 넘으면 묻는다(비대화형은 멈춘다)",
                      "python run.py show dist lens"),
    # ── 질의 하이브리드(B104 ②③) — 기본값은 창작 기본값이다(사내 질문으로 `golden score` 전후를 보고 정한다)
    "query_link_top_k": ("core.query.hybrid", ("LINK_TOP_K",), "int",
                         "질의 링킹 후보 수 — 질문 벡터에 가까운 노드 k개만 LLM 선별에 보낸다(노드 전부를 보내지 않는다)",
                         "python run.py golden score — 링킹(사전만 · 보충)"),
    "query_link_mode": ("core.query.hybrid", ("LINK_MODE",), "choice:보충|폴백",
                        "질의 링킹 단계 — 보충(사전이 잡아도 임베딩 후보 + LLM 선별로 더 찾는다) · 폴백(사전 미스일 때만)",
                        "python run.py golden score — 링킹(사전만 · 보충)"),
    "query_doc_top_k": ("core.query.hybrid", ("DOC_TOP_K",), "int",
                        "문서 검색 채널 — 임베딩 상위 k + BM25 상위 k(합쳐 중복 제거)",
                        "python run.py golden score — doc@k (BM25 대조군 옆)"),
    "query_doc_min_sim": ("core.query.hybrid", ("DOC_MIN_SIM",), "pct",
                          "문서 검색 채널의 임베딩 유사도 문턱(%) — 넘는 청크만 · BM25는 공유 토큰이 있을 때만 · "
                          "둘 다 비면 「근거 없음」(모델마다 점수 분포가 다르다)",
                          "python run.py query \"<질문>\" — [문서 검색] 줄의 점수"),
    "embed_max_chars": ("core.llm.embeddings", ("MAX_CHARS",), "int",
                        "임베딩 입력 한도(글자) — 게이트웨이 · mock 갈래의 한 글 상한(모델 한도로 정한다 · 로컬은 모델의 최대 토큰) · "
                        "넘는 글은 앞(머리)을 지키고 꼬리를 잘라 넣는다",
                        "python run.py show dist embed · python run.py vectors 끝 줄 「넘어 자른 글」"),
    # ── 중복 후보 보고(B136 ⑤ — 읽기 전용 · 창작 기본값 · 모델마다 유사도 분포가 다르다)
    "near_min_sim": ("core.query.near", ("MIN_SIM",), "pct",
                     "중복 후보 보고 문턱(%) — 같은 층 · 카테고리 · 부모 안에서 노드 벡터 유사도가 넘는 쌍만",
                     "python run.py show near — 쌍의 점수"),
    "near_top": ("core.query.near", ("TOP",), "int",
                 "중복 후보 보고 상위 N쌍", "python run.py show near"),
    "query_record_limit": ("core.query.records", ("RECORD_LIMIT",), "int0",
                           "질의 ⓖ 노드 원 레코드 상한 — 링킹·확장 노드 몇 개의 레코드를 그대로 싣나(0 = 끔)",
                           "python run.py query \"<질문>\" — ⓖ 줄의 닿은 노드 수"),
    "relink_rounds": ("core.build.retry", ("RELINK_ROUNDS",), "int",
                      "재연결 바퀴 상한 — 한 바퀴에 붙은 것이 있으면 다시 훑는다(0이면 멈춘다 · 넘으면 그 사실을 줄로)",
                      "인입 끝 「재연결 — 바퀴 k …」 줄 · python run.py ops relink all --actor <이름> --apply"),
    "reinforce_call_cap": ("core.build.reinforce", ("CALL_CAP",), "int0",
                           "연결 보강(LLM 지점 ⑫) 실행당 호출 상한 — 재연결 뒤에도 엣지 없는 · 공정에만 붙은 개체를 닫힌 "
                           "후보 안에서 잇는 판정(0이면 끔 · 넘는 대상은 「상한 밖 n」 줄 — 다음 인입 · 재구축이 잇는다)",
                           "인입 마무리 「연결 보강 — 대상 n → 붙음 …」 줄 · python run.py show report <doc_id>"),
    "structure_mode": ("core.build.structure", ("MODE",), "choice:rules|ladder|tree",
                       "문서 구조 방식 — ladder(기본 — 계층 사다리 문서당 1 · 시트 확인 시트당 1 · LLM이 판단 · 코드가 적용 · 검사) · "
                       "rules(코드 사다리 · 구조 LLM 0) · tree(새 길 시험 운행 — --split-only에서만 · 인입 --structure가 이긴다) · "
                       "옛 값 edit · llm은 폐기(ladder로 바꾼다)",
                       "python run.py ingest-file <문서> --split-only --step — 방식을 바꿔 같은 문서를 싸게 비교"),
    "structure_line_chars": ("core.build.structure", ("LINE_CHARS",), "int",
                             "문서 개요(지점 ⑪ 제목 목록 — 슬라이드 · 쪽 제목) 입력의 제목 글자 상한(구조 호출은 골격 보기라 쓰지 않는다)",
                             "인입 구조 표 · python run.py show report <doc_id> --md"),
    "structure_call_tokens": ("core.build.structure", ("CALL_TOKENS",), "int",
                              "덱 구조 한 호출에 싣는 양(어림 토큰 = 글자 / 2) — 넘으면 나눠 부르고 앞 판단을 넘긴다",
                              "인입 구조 끝 줄의 호출 수"),
    "structure_chunk_over": ("parser.struct_rule", ("CHUNK_OVER",), "int",
                             "시트 확인의 붙임 구간이 크기 권장값(chunk_max_chars)의 몇 배까지 한 청크인가 — 넘는 구간만 형제 줄 "
                             "앞에서 나눈다",
                             "python run.py show dist chunks · show report <doc_id> --md 추출 청크 표"),
    "ppt_slide_chars": ("parser.adapters.basic_ppt", ("SLIDE_MAX_CHARS",), "int",
                        "PPT 슬라이드 본문의 글자 임계 — 넘는 슬라이드만 본문 근거 청크를 구조 지도로 나눈다(추출은 그래도 "
                        "슬라이드 1회 · 상자 수는 보지 않는다)",
                        "python run.py show dist chunks · show report <doc_id> --md 추출 청크 표"),
    "judge_context_chars": ("core.matcher", ("JUDGE_CONTEXT_CHARS",), "int0",
                            "다시 묻기의 원문 — 같은지 판단의 1차가 애매면 원문(산문은 그 표기 앞뒤 이 글자 수 · 표는 같은 "
                            "행의 다른 칸을 합쳐 이 글자 수 근처)을 붙여 같은 후보로 한 번 더 묻는다(세 곳 공통 · 0이면 끔 · "
                            "비용은 애매 수에 비례)",
                            "인입 끝 「판단 수치」 곳별 줄의 다시 묻기 · python run.py show report <doc_id>"),
    "match_threshold": ("core.matcher", ("THRESHOLD",), "unit",
                        "같다고 받는 기준 — 같은지 판단의 「같다」 확실도가 이 값 아래면 애매(골격 칸 · 닫힌 분류 · 개체 "
                        "공통 · 옛 층 config 키는 bootstrap이 옮긴다)",
                        "인입 끝 「판단 수치」 곳별 줄(확실도 구간 · 기준 근처 짝) · python run.py show report <doc_id>"),
    "candidate_top_n": ("core.matcher", ("CANDIDATE_TOP_N",), "int",
                        "판정 후보 상한 — 개체 판정에 올리는 후보 수(같은 이름은 자르지 않는다 · 넘으면 임베딩 · 겹침으로 좁힌다)",
                        "인입 판정 끝 줄 「후보 평균 n(상한 N)」 · python run.py show report <doc_id>"),
    "keep_page_captures": ("core.state.captures", ("KEEP",), "bool",
                           "쪽 캡처 보관 — 켜면(true) PPT · PDF 쪽마다 캡처 한 장을 ④작업(work/captures/<doc_id>/)에 JPEG(긴 변 "
                           "1,600px)로 두고 판독 · 추출이 그것을 쓴다(문서마다 렌더 한 번 · 원본 바이너리 · 그림 원본은 저장 0) · "
                           "끄면(false) 메모리만",
                           "python run.py show dist captures"),
    "viewer_force": ("cli.viewer.data", ("FORCE",), "dict",
                     "뷰어 힘 배치(ForceAtlas2 계열) — scaling(반발) · gravity(떨어진 덩어리를 붙잡는 중력) · "
                     "iterations(반복 수 — 같은 반복 수면 같은 그림)",
                     "python run.py viewer — 배치 「힘」 · 머리 줄 「힘 — 반복 i/n」"),
    "viewer_explore_threshold": ("cli.viewer.data", ("EXPLORE_THRESHOLD",), "int",
                                 "뷰어 탐색 모드 문턱 — 노드가 이보다 많으면 첫 화면을 골격 뿌리부터 "
                                 "탐색 모드로 연다(이웃 펼쳐 보기 · B103 ③)",
                                 "python run.py viewer — 머리 줄 노드 수"),
    # ── B185 ① 손잡이 모으기 — 사람이 바꿀 까닭이 있는 상수(기본값 = 그 상수 · 같은 뜻은 손잡이 하나)
    "coord_tag_cap": ("cli.parse", ("COORD_CAP",), "int0",
                      "좌표 태깅 LLM 상한(표기 종수 · 0 = 끔) — 플래그 `--coord-llm`이 이긴다",
                      "인입 좌표 줄 「목록 밖 표기 k종 … → LLM 최대 q회」"),
    "reinforce_candidates": ("core.build.reinforce", ("CAND_MAX",), "int",
                             "연결 보강 한 대상의 후보 상한(가까운 것부터)", "python run.py show report <doc_id> — 연결 보강 줄"),
    "retry_attempts": ("core.build.retry", ("ATTEMPT_MAX",), "int",
                       "재시도 상한 — 같은 보류를 이만큼 돌고도 못 붙이면 사람 판정 대기",
                       "인입 끝 「재연결」 줄의 「시도 n회 · 상한」 · python run.py platform queue"),
    "query_anchor_hops": ("core.query.anchor", ("ANCHOR_HOPS",), "int",
                          "질의 · 뷰어의 닻 홉 상한 — 넘으면 「연결 없는 노드」", "python run.py viewer — 연결 없는 노드 수"),
    "image_context_chars": ("parser.adapters.basic_ppt", ("CONTEXT_CHARS",), "int",
                            "그림 요약에 딸려 보내는 본문 맥락 글자(PPT · 산문 엑셀 · Word 같은 값)",
                            "python run.py show dist captures"),
    "deck_box_chars": ("parser.deck", ("BOX_CHARS",), "int",
                       "덱 · 쪽 판독 입력의 상자 글자 상한", "python run.py show report <doc_id> --md"),
    "deck_note_chars": ("parser.deck", ("NOTE_CHARS",), "int",
                        "덱 입력의 슬라이드 노트 글자 상한", "python run.py show report <doc_id> --md"),
    "deck_head_chars": ("parser.deck", ("HEAD_CHARS",), "int",
                        "덱 입력의 제목 상자 첫 줄 글자 상한", "python run.py show report <doc_id> --md"),
    "deck_overview_chars": ("core.build.deck", ("OVERVIEW_CHARS",), "int",
                            "덱 구조 답의 개요 글자 상한", "python run.py show report <doc_id> --md"),
    "ladder_head_chars": ("core.build.ladder", ("HEAD_CHARS",), "int",
                          "사다리 · 시트 확인 입력의 제목 줄 글자", "python run.py ingest-file <문서> --split-only --step"),
    "ladder_near_lines": ("core.build.ladder", ("NEAR",), "int0",
                          "시트 확인 입력에서 판단 필요 행의 앞뒤 줄 수", "python run.py ingest-file <문서> --split-only --step"),
    "ladder_front_rows": ("core.build.ladder", ("FRONT_ROWS",), "int",
                          "사다리 입력 앞부분의 행 상한", "python run.py ingest-file <문서> --split-only --step"),
    "structure_view_chars": ("core.build.ladder", ("VIEW_CHARS",), "int",
                             "구조 확인 보기(시트 확인 입력 · 화면 · md)의 줄마다 앞 글자", "python run.py ingest-file <문서> --split-only --step"),
    "structure_view_rows": ("core.build.ladder", ("VIEW_ROWS",), "int",
                            "구조 확인 보기의 시트당 줄 상한 — 넘으면 청크 경계 앞뒤 3줄 + 제목 후보만", "python run.py ingest-file <문서> --split-only --step"),
    "structure_depth": ("core.build.ladder", ("DEPTH",), "int",
                        "시트 확인이 정하는 상위 단 수(머리 · 상위 절 · 나눔) — 그 아래 제목은 코드 초안", "python run.py ingest-file <문서> --split-only --step"),
    "sheet_sample_rows": ("parser.form", ("SHEET_SAMPLE_ROWS",), "int",
                          "시트 역할 판정 입력의 앞 행 수", "python run.py show dist sheets"),
    "sheet_sample_chars": ("parser.form", ("SHEET_SAMPLE_CHARS",), "int",
                           "시트 역할 판정 입력의 행마다 글자", "python run.py show dist sheets"),
    "struct_map_widths": ("core.llm.struct_map_pass", ("MAP_LINE_WIDTHS",), "widths",
                          "구조 지도 입력의 행 앞자리 글자 — 한도를 넘으면 다음 값으로 줄인다(큰 것부터)",
                          "구조 지도 답의 「감축」 · python run.py show report <doc_id> --md"),
    "profile_sparse_empty_ratio": ("parser.profile", ("SPARSE_EMPTY_RATIO",), "unit",
                                   "등록 열 프로파일 — 빈 셀 비율이 이것을 넘으면 「판정 보류 제안」", "등록 검수 뷰 열 프로파일"),
    "profile_sample_values": ("parser.profile", ("SAMPLE_VALUES",), "int",
                              "등록 열 프로파일 — 고유값이 많을 때 대표값 개수", "등록 검수 뷰 열 프로파일"),
    "profile_sample_chars": ("parser.profile", ("SAMPLE_CHARS",), "int",
                             "등록 열 프로파일 — 대표값 하나의 글자", "등록 검수 뷰 열 프로파일"),
    "profile_full_list_max": ("parser.profile", ("FULL_LIST_MAX",), "int",
                              "등록 열 프로파일 — 고유값이 이만큼 이하면 전부 싣는다", "등록 검수 뷰 열 프로파일"),
    "profile_observe_rows": ("parser.reader", ("OBSERVE_ROWS",), "int",
                             "등록 관찰 재료 — 앞 몇 행을 본다", "등록 입력 패키지 reader head"),
    "profile_min_unique_values": ("parser.form", ("MIN_VALUES_FOR_UNIQUE",), "int",
                                  "형태 판정 — 고유 열로 보는 최소 값 수", "python run.py show dist forms"),
    "decor_share": ("parser.reading_pick", ("DECOR_SHARE",), "unit",
                    "쪽 판독 — 이 비율 이상의 쪽에 되풀이되는 그림은 장식(판독 안 함)", "python run.py show dist captures"),
    "convert_timeout_s": ("parser.render", ("SOFFICE_TIMEOUT",), "int",
                          "문서 변환(LibreOffice) 시간 상한(초) — 넘으면 그 문서의 캡처를 포기한다",
                          "python doctor.py --env — soffice 줄"),
}
PARSER_KNOBS = tuple(k for k, v in KNOBS.items() if v[0].startswith("parser."))

_STATE = {"values": {}, "loaded": False, "error": None}


class KnobError(ValueError):
    """손잡이 파일이 닫힌 목록·형 밖이다 — 문면에 다음 줄이 있다."""


def default(name):
    owner, attrs, *_ = KNOBS[name]
    if owner.startswith("parser."):
        from parser import tuning
        return tuning.defaults()[name]
    mod = importlib.import_module(owner)
    vals = [getattr(mod, a) for a in attrs]
    return vals[0] if len(vals) == 1 else list(vals)


#: **폐기한 값 → 바꿀 값**(B132 ⑧ — 운영 관문이 그 문면으로 멈춘다 · 조용히 바꾸지 않는다)
RETIRED = {"structure_mode": {"edit": "ladder", "llm": "ladder"}}
#: **폐기한 키 → 까닭**(B148 ④ — 파일에 있으면 운영 관문이 지울 키를 말하며 멈춘다 · 조용히 무시하지 않는다)
RETIRED_KEYS = {"sheet_min_hits": "시트 역할 로직 제안은 모양만 본다(층 어휘 적중 0 — B148 ④)",
                "owner_similar_pct": "소유자가 다른 노드면 다른 것이다 — 소유자 이름 비슷으로 다시 묻는 판정을 지웠다(B179 ③)",
                "provisional_min_mentions": "잠정 골격 노드는 사람의 「새로」로만 선다 — 출현 수 문턱이 할 일이 없어 걷었다(B197 ⑥)"}


def _check(name, v, dflt):
    kind = KNOBS[name][2]

    def _int(x, lo):
        return isinstance(x, int) and not isinstance(x, bool) and x >= lo
    ok = {"int": lambda: _int(v, 1), "int0": lambda: _int(v, 0),
          "pct": lambda: _int(v, 1) and v <= 100,
          "range": lambda: isinstance(v, list) and len(v) == 2 and all(_int(x, 1) for x in v)
          and v[0] < v[1],
          "pair0": lambda: isinstance(v, list) and len(v) == 2 and _int(v[0], 1) and _int(v[1], 0),
          "dict": lambda: isinstance(v, dict) and set(v) == set(dflt)
          and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v.values()),
          "bool": lambda: isinstance(v, bool),
          "unit": lambda: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= 1,
          "widths": lambda: isinstance(v, list) and v and all(_int(x, 1) for x in v)
          and all(a > b for a, b in zip(v, v[1:])),
          }[kind]() if not kind.startswith("choice:") else v in kind[len("choice:"):].split("|")
    if not ok and name in RETIRED and v in RETIRED[name]:
        raise KnobError(
            f"[상태] 손잡이 '{name}'의 값 {json.dumps(v, ensure_ascii=False)}는 폐기한 값이다 — "
            f"{json.dumps(RETIRED[name][v], ensure_ascii=False)}로 바꾼다(기대 {kind})\n"
            f"  근거 — {paths.show(paths.knobs())}\n"
            f"  ▶ 다음 줄: \"{name}\": {json.dumps(RETIRED[name][v], ensure_ascii=False)} 로 고치거나 키를 지운다(기본값으로 돈다) "
            f"→ python run.py show knobs")
    if not ok:
        raise KnobError(
            f"[상태] 손잡이 '{name}'의 값 {json.dumps(v, ensure_ascii=False)}가 형 밖이다 — "
            f"기대 {kind} · 기본값 {json.dumps(dflt, ensure_ascii=False)}\n"
            f"  근거 — {paths.show(paths.knobs())}\n"
            f"  ▶ 다음 줄: 그 값을 고치거나 키를 지운다(기본값으로 돈다) → python run.py show knobs")


def load():
    """파일의 값(검증 뒤) — 없으면 `{}`. 모르는 키 · 형 밖은 `KnobError`."""
    p = paths.knobs()
    if not p.exists():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise KnobError(f"[상태] 손잡이 파일이 JSON이 아니다 — {paths.show(p)} ({e})\n"
                        f"  ▶ 다음 줄: 파일을 고치거나 지운다(기본값으로 돈다)") from e
    if not isinstance(raw, dict):
        raise KnobError(f"[상태] 손잡이 파일은 {{이름: 값}} 한 벌이다 — {paths.show(p)}")
    vals = {k: v for k, v in raw.items() if not k.startswith("_")}   # `_`로 시작하면 주석
    gone = sorted(k for k in vals if k in RETIRED_KEYS)
    if gone:
        raise KnobError(
            f"[상태] 손잡이 파일에 폐기한 키 {gone} — {paths.show(p)}\n"
            + "".join(f"  {k} — {RETIRED_KEYS[k]}\n" for k in gone)
            + f"  ▶ 다음 줄: 그 키를 지운다 → python run.py show knobs")
    bad = sorted(set(vals) - set(KNOBS))
    if bad:
        raise KnobError(
            f"[상태] 손잡이 파일에 모르는 키 {bad} — {paths.show(p)}\n"
            f"  아는 키: {' · '.join(KNOBS)}\n"
            f"  ▶ 다음 줄: 그 키를 지우거나 이름을 고친다 → python run.py show knobs")
    for k, v in vals.items():
        _check(k, v, default(k))
    return vals


def apply():
    """파일을 읽어 **파서에 주입**하고 core 값을 기억한다 — 상태 루트가 정해질 때 한 번."""
    from parser import tuning
    vals = load()
    tuning.apply({**{k: v for k, v in vals.items() if k in PARSER_KNOBS}, **_from_llm()})
    _STATE.update(values=vals, loaded=True)
    return vals


def _from_llm():
    """파서에 넣는 llm.json 값(B185 ① — 그림 긴 변 `IMAGE_MAX_EDGE` · core 캡처와 같은 값) — 비었거나 설정이 깨졌으면 넣지 않는다
    (깨진 설정은 게이트웨이를 쓰는 자리가 시끄럽게 멈춘다 — 여기서 두 번 말하지 않는다)."""
    from parser import tuning
    try:
        from core.llm import gateway
        cfg = gateway.config()
    except Exception:                                    # noqa: BLE001 — 설정 판독의 실패는 게이트웨이 자리의 몫
        return {}
    return {k: cfg[k] for k in tuning.FROM_LLM if cfg.get(k)}


def apply_safe():
    """상태 루트가 정해질 때 — 어긋난 파일은 **오류를 기억하고 기본값으로** 둔다(여기서 올리지
    않는다: 루트는 import 시점에도 정해진다). 멈추는 자리는 `error()`를 보는 관문과 값을 읽는 자리다."""
    try:
        apply()
        _STATE["error"] = None
    except KnobError as e:
        from parser import tuning
        tuning.apply({})
        _STATE.update(values={}, loaded=True, error=e)


def error():
    """어긋난 손잡이 파일의 `KnobError` 또는 `None`."""
    return _STATE["error"]


def _raise_if_bad():
    if _STATE["error"] is not None:
        raise _STATE["error"]


def reset():
    """시험의 문 — 주입을 기본값으로 되돌리고 다시 읽게 한다."""
    from parser import tuning
    tuning.apply({})
    _STATE.update(values={}, loaded=False)


def get(name):
    """core 손잡이의 지금 값 — 파일에 있으면 그것, 없으면 주인 모듈의 상수."""
    if not _STATE["loaded"]:
        paths.home()                       # 첫 결정이 apply를 부른다
    _raise_if_bad()                        # 어긋난 파일로 조용히 기본값을 쓰지 않는다
    return _STATE["values"].get(name, default(name))


#: 층 config에 있던 키 → 옮겨 간 손잡이(B181 ⑤ — bootstrap이 한 자리에서 본다 · `moved_keys`)
MOVED_LAYER_KEYS = {"match_threshold": "match_threshold"}


def moved_keys(configs):
    """**층 config의 옛 키**(B181 ⑤) — `{층: config}`에서 손잡이로 옮겨 간 키 `[(키, 손잡이, {층: 값}, 손잡이 값, 같은가)]` ·
    같은가 = 층의 값이 전부 손잡이 값과 같다(층마다 달라도 거짓 — 어느 값인지 사람이 정한다). 없으면 빈 목록."""
    out = []
    for key, knob in MOVED_LAYER_KEYS.items():
        vals = {lay: (cfg or {}).get(key) for lay, cfg in sorted((configs or {}).items()) if key in (cfg or {})}
        if vals:
            now = get(knob)
            out.append((key, knob, vals, now, all(v == now for v in vals.values())))
    return out


def source(name):
    return "file" if name in _STATE["values"] else "default"


def record(names):
    """인입·파싱 기록에 실을 `{이름: {value, from}}` — **손잡이 파일이 없으면 `None`**
    (기록 모양이 지금과 같다 — 파일 없음 = 산출 불변)."""
    if not paths.knobs().exists():
        return None
    _raise_if_bad()
    return {n: {"value": get(n) if not KNOBS[n][0].startswith("parser.") else _parser_now(n),
                "from": source(n)} for n in names}


def _parser_now(name):
    from parser import tuning
    return tuning.current()[name]


def rows():
    """화면 표 — 손잡이마다 이름 · 값 · 출처 · 기본값 · 무엇 · 분포 자리."""
    paths.home()
    _raise_if_bad()
    out = []
    for n, (_owner, _attrs, kind, what, dist) in KNOBS.items():
        now = _parser_now(n) if n in PARSER_KNOBS else get(n)
        out.append({"name": n, "value": now, "from": source(n), "default": default(n),
                    "kind": kind, "what": what, "dist": dist})
    return out


#: 인입 기록에 싣는 손잡이 — 청크를 가르는 셋 · 형태·시트 판정
PARSE_RECORD = ("heading_max_chars", "chunk_rows", "chunk_max_chars", "form_auto",
                "sheet_thresholds", "ppt_slide_chars")
