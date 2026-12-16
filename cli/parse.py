# -*- coding: utf-8 -*-
"""칸 2.1~2.9 — 파서 CLI — 운영 파싱 + 구축 모드 3단 배선 (파서_명세 §6 · 증분0 §3 P1).

모든 단계는 **CLI 진입점 + 파일 입출력**이다(§16.1 계약 1) — 플랫폼이 subprocess로
부른다. 파서는 별도 프로그램이고 에이전트와의 결합은 **계약 JSON 하나**다(D-9).

  python cli/parse.py run   <어댑터.py> <문서> [출력.json] [--doc-id X]  운영 파싱 1회
       └ `--coord-llm off|<종수>` — 좌표 태깅에서 **묻는 표기 종수**의 상한(기본 100)
       └ `--sheets "2-3:read 4:ref *:ref"` — 시트 역할(B83 ③ · 기록은 `ingest-file`과 같다 · `auto`면 자동 모드)
       └ `--no-images` — 그림을 요약하지 않는다(B88 ① · 게이트웨이가 그림을 못 받을 때 — 기록에 남는다)
       └ doc_id는 생략하면 **파일명에서 파생**한다 — `ingest-file`과 같은 함수(D-110)
         구형 `<어댑터.py> <doc_id> <문서> [출력.json]`도 그대로 받는다
  python cli/parse.py head  <문서> [N]                                관찰 재료(등록 세션 공급)
  python cli/parse.py build <어댑터.py> <doc_type> <표본...>          구축 모드 3단 배선

**구축 모드 3단의 경계**: 여기는 **배선**까지다 — 생성(어댑터 초안)·검수 뷰 렌더·
등록부 등재는 P2·P3의 몫이다. 이 자리가 하는 일은 "세 단계가 실제로 이어지는가"를
파일로 드러내는 것이고, 각 단계의 산출을 `review/{doc_type}/`에 남긴다.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

from cli import _screen
from cli._gate import require_live_or_allow    # mock 관문 (B48)
from cli.prompt import _dir as review_dir      # 폴더를 만드는 자리는 하나다 (B77 ④)
from core.state.bootstrap import coord_layer
from core import paths
from core.build import deck as deck_mod, link as link_mod, reading as reading_mod, structure as structure_mod
from core.llm import gateway, points, struct_map_pass
from parser import pipeline, preflight, reader, validator

PARSED_DIR = paths.parsed()    # 운영 산출 자리 (문서 7 §7.8 — 파일 존재 = 파싱 완료)
REVIEW = paths.review()


def injections():
    """파서에 내려보낼 **LLM 함수 3종을 한 번에 만든다** (문서 7 §7.6-B-1 · B48).

    **문서 구조**(B119 ① — ⑪ 안의 호출 `structure`)와 **덱 구조**도 여기서 만든다 — 둘 다 **층을 모른다**(B148 ① · B151 ① — 층 인자
    없음). mock이면 힌트를 읽는 함수다(힌트가 없으면 판정 없음 — 고정 규칙 그대로).

    **모드는 여기서 한 번 정하고 아래로 내려간다.** 파서에는 「지금 mock인가」라는
    질문이 없으므로(파서 무판독), 「실호출 모드인데 함수가 안 왔다」를 잡을 수 있는
    자리는 **만드는 쪽**뿐이다. 그 검사가 아래 assert이고, 그것이 곧
    「진입점이 한 번 정해 전부 내려보낸다」의 기계 판정이다(§7.6-B-2 도달 가능성).

    팩토리는 실호출 모드에서 미설정이면 `require()`로 이미 멈춘다 — 그래서 여기
    None은 **mock 모드에서만** 온다. 배선이 하나 빠지면(팩토리가 없거나 주입을
    빠뜨리면) 실호출 모드에서 None이 남아 이 자리가 붉는다.
    """
    fns = {"summarize": points.image_summarizer(),
           "pick_coord": points.coord_picker(),
           "map_structure": struct_map_pass.struct_mapper(),
           # ⑪ 안의 문서 구조(B119 ①) — 산문 시트마다 무조건(개요와 한 지시문)
           "structure": structure_mod.structurer(),
           # ⑪ 안의 덱 구조(B125 ③) — PPT 덱마다 1회(제목 · 이어짐 · 다루는 것 · 공정 표기 · 덱 개요 · mock은 힌트 · 층 0)
           "deck": deck_mod.decker(),
           # ④ 안의 쪽 판독(B156 ②) — PPT · PDF 쪽마다(덱 판단 다음 · 캡처가 주 입력 · mock은 힌트 · 층 0)
           "reading": reading_mod.reader(),
           # ② 안의 쪽 판단(B228 ①) — 판독 다음 · 언급 대상 → 골격 · 그래프(코드 대조 먼저 · 쪽마다 한 번 · mock은 힌트 · 쓰기 0)
           "link": link_mod.linker(),
           # 슬라이드 · 쪽 캡처를 추출에(B125 ② — 실호출일 때 · `--no-images`면 파서가 끈다)
           "capture": not gateway.use_mock()}
    if not gateway.use_mock():
        missing = [k for k, v in fns.items() if v is None]
        if missing:
            raise gateway.NotConfigured(
                f"실호출 모드인데 파서 주입 함수가 비어 있다: {missing} — "
                f"휴리스틱으로 조용히 떨어지면 그 지도가 청크 경계를 정하고, "
                f"바뀐 경계는 chunk_id를 바꿔 재인입 멱등까지 흔든다 (문서 7 §7.6-B-2)")
    return fns


def load_adapter(path):
    spec = importlib.util.spec_from_file_location(f"ad_{Path(path).stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# 좌표 태깅 상한의 **정본**(B69 ③) — 묻는 **표기 종수**의 기본 상한.
# 행 수가 아니다: 같은 표기를 여러 행이 써도 묻는 것은 한 번이다(B69 ①).
# `--coord-llm off | <종수>`로 덮는다. 기본을 0(끔)으로 두지 않는 이유: 골격 표기가
# 조금만 달라도 전 문서가 목록 밖이 되고, 그러면 인입이 orphan_anchor만 쌓는다.
COORD_CAP = 100
#: 플래그가 없을 때의 표지 — 값은 부를 때 손잡이 `coord_tag_cap`(기본 = `COORD_CAP` · B185 ①)에서 읽는다(None은 무제한이라 따로 둔다)
CAP_DEFAULT = "손잡이"


def coord_cap_now(cap=CAP_DEFAULT):
    """상한의 지금 값 — 표지면 손잡이 `coord_tag_cap` · 아니면 그 값(0 끔 · None 무제한)."""
    if cap != CAP_DEFAULT:
        return cap
    from core.state import knobs
    return knobs.get("coord_tag_cap")


def coord_cap_of(args):
    """`--coord-llm off|<종수>`를 args에서 떼어 `(남은 args, 상한)`.

    **`off`는 0이다** — None(무제한)과 다르다. 값이 숫자가 아니면 사용법 오류다:
    조용히 기본값으로 떨어지면 사람은 상한을 준 줄 안다.
    """
    args = list(args)
    if "--coord-llm" not in args:
        return args, CAP_DEFAULT
    i = args.index("--coord-llm")
    v = args[i + 1] if i + 1 < len(args) else None
    del args[i:i + 2]
    if v == "off":
        return args, 0
    try:
        return args, max(0, int(v))
    except (TypeError, ValueError):
        raise SystemExit(f"[parse] --coord-llm 값이 종수나 off가 아니다: {v!r}\n"   # [사용법]
                         f"  예: --coord-llm 200 · --coord-llm off")


def print_read_warnings(report):
    """**읽다가 버린 그림 한 줄**(B86 ④) — 원문 경고는 로그 파일로 갔다.

    `그림 n개를 읽지 못해 건너뜀(WMF k)` — 그 그림이 이미지 요약에서 빠진다는 사실이
    사람이 알 정보다. 경고가 없으면 줄도 없다.
    """
    rw = (report or {}).get("read_warnings") or {}
    dropped = rw.get("images_dropped") or {}
    if dropped:
        n = sum(dropped.values())
        kinds = " · ".join(f"{k} {v}" for k, v in sorted(dropped.items()))
        why = " · ".join(rw.get("why") or [])
        print(f"   그림 {n}개를 읽지 못해 건너뜀({kinds}" + (f" — {why}" if why else "")
              + ") — 이미지 요약에서 빠진다")


def picture_part(info):
    """판독 입력의 그림 원본 셈 한 토막(B168 ② — `parser/reading_pick`) · 그림 · 표시가 없으면 빈 글."""
    g = (info or {}).get("그림") or {}
    if not (g.get("원본") or g.get("캡처로 봄") or g.get("표시")):
        return ""
    return (f" · 그림 원본 {g['원본']} · 같은 꼴 {g['같은 꼴']} · 장식 {g['장식']} · 그룹 {g['그룹']} · 캡처로 봄 {g['캡처로 봄']}"
            + (f" · 사람이 뺌 {g['사람이 뺌']}" if g.get("사람이 뺌") else "") + (f" · 표시 {g['표시']}" if g.get("표시") else "")
            + (" · 바이트 비교만" if g.get("바이트만") and (g.get("원본") or g.get("캡처로 봄")) else ""))


def reading_notice(info, sink=None):
    """쪽 판독의 **예고** 줄 — 부르기 전에(B156 ②) · 보존분 재사용은 LLM 0 · 읽기 지식이 바뀌어 다시 부르는 수를 따로 · 진행 사건의
    예고(B223 ① — `sink`가 오면 그 렌더러 · 진행 · 끝 줄과 한 꼴)."""
    from core.build.reading import KNOWLEDGE
    if not (info.get("부름") or info.get("재사용")):
        return
    more = ([f"건너뜀 {info['건너뜀']}"] + ([f"지움 {info['지움']}"] if info.get("지움") else [])
            + ([f"읽기 지식이 바뀌어 다시 {info['지식바뀜']}"] if info.get("지식바뀜") else [])
            + ([f"이어진 쪽 사슬 {info['사슬']}(사슬마다 1회 더)"] if info.get("사슬") else [])
            + ([picture_part(info)[3:]] if picture_part(info) else [])
            + [f"읽기 지식 {'있음' if info.get('읽기지식') else '없음'}({paths.show(paths.registry(KNOWLEDGE))})",
               f"캡처 {info.get('캡처', 0)}" + (f" 없음({info['캡처사유']})" if info.get("캡처사유") else "")])
    ev = {"단계": "판독", "때": "예고", "n": info["쪽"], "새": info["부름"], "재사용": info["재사용"], "덧": more}
    sink(ev) if sink else _screen.say(_screen.event_line(ev), "head")


def print_split_notes(report):
    """분할 끝 줄(B87 · B119) — 문서 구조 · 덱 구조 · 글자 상한. 해당이 없으면 줄도 없다."""
    st = (report or {}).get("structure")
    if st:
        n = structure_mod.counts(st)
        roles = " · ".join(f"{k} {v}" for k, v in n["역할"].items())
        _screen.say(f"   구조 — 시트 {n['시트']} · 제목 {n['제목']}" + (f"({roles})" if roles else "")
                    + f" · LLM 호출 {n['호출']} · 재사용 {n['재사용']}"
                    + (f" · 사람 고침 {n['고침']}" if n["고침"] else ""), "head")
        if n["판정 없음"]:                          # 판정 없음 — 고정 규칙 그대로(LLM 0 · 표시 — B236 ①)
            _screen.say(f"   판정 없음 {n['판정 없음']}시트 — 고정 규칙 그대로: {' · '.join(st['판정 없음'])}", "warn")
    dk = ((report or {}).get("deck") or {}).get("수")
    if dk:                                          # 덱 구조 끝 줄 (B125 ③)
        _screen.say(f"   덱 구조 — 슬라이드 {dk['슬라이드']} · 제목 초안과 다름 {dk['제목다름']} · 이어짐 {dk['이어짐']} · "
                    f"공정 하나 {dk['공정하나']} · 둘 이상 {dk['공정둘이상']} · 없음 {dk['공정없음']} · "
                    f"버림 {dk['버림']} · LLM 호출 {dk['호출']} · 재사용 {dk['재사용']}"
                    + (f" · 사람 고침 {dk['고침']}" if dk.get("고침") else "")
                    + (f" · 실패 {dk['실패']}" if dk.get("실패") else ""), "warn" if dk.get("실패") else "head")
        if dk.get("옛 언급 고침"):                   # 옛 `@덱` 고침의 언급 칸 — 읽지 않는다(B151 ④)
            _screen.say(f"   읽지 않은 옛 언급 고침 {dk['옛 언급 고침']} — 언급 칸은 없어졌다(다른 공정 언급은 그래프 단계가 잡는다)", "aux")
    rd = ((report or {}).get("reading") or {}).get("수")
    if rd:                                          # 쪽 판독 끝 줄 (B156 ⑥)
        _screen.say(f"   쪽 판독 — 쪽 {rd['쪽']} · 부름 {rd['부름']} · 재사용 {rd['재사용']} · 건너뜀 {rd['건너뜀']} · 지움 {rd['지움']} · "
                    f"버림 {rd['버림']}{picture_part(rd)} · {_screen.branch_line('쪽 판독', None)}"
                    + (f" · 사람 판독 고침 {rd['고침']}" if rd.get("고침") else "")
                    + (f" · 실패 {rd['실패']}" if rd.get("실패") else ""), "warn" if rd.get("실패") else "head")
    cap = ((report or {}).get("split") or {}).get("글자_상한") or {}
    if cap:
        print(f"   글자 상한 초과 {cap['초과_청크']}청크 → {cap['조각']}조각(제목 경계 {cap.get('제목_경계', 0)} · "
              f"행 경계 {cap.get('행_경계', 0)}) (상한 {cap['상한']:,}자"
              + (f" · 혼자 넘는 행 {cap['혼자_넘는_행']}" if cap.get("혼자_넘는_행") else "")
              + ")")


def _coord_diag(info):
    """**좌표 진단**(B99 ⑧) — 목록 밖 표기 상위 표 + 다음 줄(골격 파일 · `ALIASES` · `bootstrap`). LLM 전."""
    from core import paths
    t = _screen.Table([("목록 밖 표기", 40, False), ("행 수", 6, True)], flex=0)
    for ref, n in info["목록밖_상위"]:
        t.row([ref, n], [None, "aux"])
    t.end()
    lay = coord_layer()
    print(f"   ▶ 다음 줄 — 같은 공정이면 {paths.show(paths.layers(lay, 'skeleton.json'))}의 "
          f"`ALIASES`에 표기를 더하고 python run.py bootstrap (fresh 없이) → 같은 인입"
          + (f" · 목록 밖 {info['표기_종수']:,}종 중 상위 {len(info['목록밖_상위'])}" if
             info["표기_종수"] > len(info["목록밖_상위"]) else ""))


#: [1/7] 표기마다 결과 — 화면 위 줄 수(전부는 md)
RESULT_TOP = 10


def coord_results(info, doc_id=None):
    """**[1/7] 표기마다 결과**(B203 ③ — 진행 줄 뒤 · `tagger.tag`의 끝 알림 `표기_결과`) — 위 `RESULT_TOP` · 넘으면 「전부 — md」."""
    rows = info.get("표기_결과") or []
    if not rows:
        return None

    def cells(x):
        conf = x.get("확실도")
        return [x["표기"], x.get("공정 칸") or "—", x["행 수"], x["결과"] + (f" → {x['이름']}" if x.get("이름") else ""),
                "—" if conf is None else f"{conf:.2f}", x.get("까닭") or "—"]
    t = _screen.Table([("표기", 24, False), ("공정 칸", 12, False), ("행 수", 5, True), ("결과", 30, False),
                       ("확실도", 6, True), ("까닭", 24, False)], flex=5)
    for x in rows[:RESULT_TOP]:
        t.row(cells(x), [None, "aux", "aux", "match" if x.get("이름") else "aux", "aux", "aux"])
    t.end()
    if len(rows) > RESULT_TOP and doc_id:
        from cli import envelope_md
        from core import paths
        body = ["# 좌표 태깅 — 표기마다 결과 — " + doc_id, "", "| 표기 | 공정 칸 | 행 수 | 결과 | 확실도 | 까닭 |", "|---|---|---|---|---|---|"]
        p = envelope_md.save(f"coord_tag_{doc_id}.md", "\n".join(body + ["| " + " | ".join(str(c) for c in cells(x)) + " |"
                                                                       for x in rows]) + "\n")
        print(f"   … 그 밖 {len(rows) - RESULT_TOP:,}표기 — 전부 — {paths.show(p)}")
    return rows


def axis_lines(info):
    """**극성 뗌**(B205 ① — 표기마다 한 줄 · 위 `RESULT_TOP`) · 행의 극성 칸과 이름의 극성이 다른 행(칸이 이긴다)."""
    cut = sorted((info.get("극성_뗌") or {}).items(), key=lambda x: -x[1][2])
    for v, (c, k, n) in cut[:RESULT_TOP]:
        print(f"   {v} → {c} (극성 {k}) · 행 {n:,}")
    if len(cut) > RESULT_TOP:
        print(f"   … 극성 뗀 표기 그 밖 {len(cut) - RESULT_TOP:,}")
    for v, (has, k, n) in (info.get("극성_어긋남") or {}).items():
        _screen.say(f"   극성 칸과 이름이 다르다 — {v}: 칸 {has} · 이름 {k} · 행 {n:,} (칸을 쓴다)", "fail")


def coord_screen(doc_id=None):
    """좌표 태깅의 예고·진행·끝 줄 — `(notice, progress)` (B69 ② · B22의 정신).

    **비용은 화면에 오른다.** 예고는 호출 **전에** 무LLM으로 센 숫자다: 사람이
    「무한」으로 읽고 끄는 일이 없게 몇 번 부를지를 먼저 말한다(사내 실측 아홉째).
    진행은 **표기 단위**이고, 끝 줄은 채택·목록 밖을 센다.
    """
    def notice(info):
        if info.get("단계") == "행":
            return row(info)
        if info.get("단계") == "예고":
            axis_lines(info)
            for r, c in info.get("학습_사라짐") or ():       # 골격이 바뀐 뒤의 옛 기억(B207 ①)
                print(f"   학습 기억 '{r}' → '{c}' 지금 골격에 없음 — 다시 묻는다")
            if info.get("학습_옛범위"):                         # 범위가 필요한 대상의 옛 기억(B245 ①)
                print(f"   범위 없는 옛 기억 {info['학습_옛범위']:,}(다시 묻는다)")
        if info.get("단계") == "예고" and info.get("목록밖_상위"):
            _coord_diag(info)
        if info.get("단계") == "예고":
            head = (f"   좌표 태깅 — 조각 {info['조각']:,} · "
                    f"정확 일치 {info['정확_일치']:,} · "
                    f"목록 밖 표기 {info['표기_종수']:,}종(행 {info['미스_행']:,})"
                    # 좌표 학습 적중(B101 ②) — 사람 보증 다음 · LLM 앞 · LLM 0
                    + (f" · 학습 적중 {info['학습_적중']:,}종(행 {info.get('학습_적중_행', 0):,} · LLM 0)"
                       if info.get("학습_적중") else "")
                    # 목록 밖 기억(B107 ②) — 같은 표기 · 같은 닫힌 목록 판의 null 답 · 묻는 종수에서 빠진다
                    + (f" · 목록 밖(기억) {info['기억_종수']:,}종 — LLM 0(행 {info.get('기억_행', 0):,})"
                       if info.get("기억_종수") else ""))
            if not info.get("LLM"):
                _screen.say(f"{head} → LLM 0회 — 정확 일치만", "head")
                return
            _screen.say(f"{head} → LLM 최대 {info['묻는_종수']:,}회"
                        + (f" (상한 {info['상한']:,})" if info.get("상한") is not None else ""),
                        "head")
            if info.get("상한") == 0:
                # **사람이 끈 것과 상한에 걸린 것은 다른 일이다** — 끈 자리에
                # 「초과」를 찍으면 자기가 준 값이 사고처럼 읽힌다.
                print(f"   좌표 보조 끔(--coord-llm off) — 목록 밖 "
                      f"{info['표기_종수']:,}종은 그대로(orphan_anchor)")
                return
            want = info["표기_종수"] - info.get("기억_종수", 0)        # 기억된 null은 묻지 않는다(상한과 무관)
            if info["묻는_종수"] < want:
                # **막지 않는다 — 말한다**(B61 계약: 원인 + 그대로 칠 수 있는 다음 줄).
                print(f"   상한 초과 — {want:,}종 중 "
                      f"{info['묻는_종수']:,}종만 묻는다 · 나머지 "
                      f"{want - info['묻는_종수']:,}종은 목록 밖 "
                      f"그대로(orphan_anchor)")
                print(f"     다음: --coord-llm {max(want, 1)} "
                      f"또는 사전 alias 등록")
            return
        if info.get("호출"):
            _screen.close()
            print(f"   좌표 태깅 끝 — 호출 {info['호출']:,} · 채택 {info['채택']:,} · "
                  f"목록 밖 {info['목록밖']:,}(인입에서 잠정 골격 노드 · `show learned`)"
                  + (f" · 학습 새로 {info['학습_새로']:,}" if info.get("학습_새로") else ""))
        coord_results(info, doc_id)
        if info.get("범위_없음"):                         # 문서 좌표 없이 범위로 못 푼 공유 표기(B246 ①)
            ss = list(dict.fromkeys(info["범위_없음"]))
            print(f"   문서 좌표 없음 — 범위로 푸는 표기 {len(info['범위_없음']):,}행(표기 {' · '.join(ss[:5])})이 범위 없이 남는다 ▶ "
                  f"python run.py ops relink all --doc {doc_id or '<doc_id>'} --coord <이름> --actor <이름> --apply")

    box = {"t": None}

    def row(info):
        # **표기마다 한 행 — 이어지는 표**(B98 ⑥) · 표기 하나가 LLM 호출 하나다
        if box["t"] is None:
            box["t"] = _screen.Table([("번호", 9, True), ("표기", 32, False), ("공정 칸", 12, False),
                                      ("행 수", 5, True), ("결과", 24, False)], flex=1)
        box["t"].row([f"{info['i']}/{info['총']}", info["표기"], info.get("공정 칸") or "—", info["행_수"],
                      info["결과"] or "목록 밖(orphan_anchor 후보)"],
                     ["prog", None, "aux", "aux", "match" if info["결과"] else "aux"])

    def progress(done, total, adopted):
        # 보폭 진행 줄 — 표가 이어지는 중이면 그 표의 구분 행이다(B69 ② · B98 ⑥)
        stride = max(1, total // 10)
        if done == 1 or done == total or done % stride == 0:       # 진행 사건 꼴 · 토큰 누계(B223 ①)
            _screen.inline(_screen.event_line({"단계": "좌표 태깅", "때": "진행", "i": done, "n": total,
                                               "덧": [f"채택 {adopted:,}", f"목록 밖 {done - adopted:,}"]}), "prog")
        if done == total and box["t"] is not None:
            box["t"].end()
            box["t"] = None

    return notice, progress


def run_parse(adapter_path, doc_id, doc, out=None, coord_cap=CAP_DEFAULT,
              sheet_roles=None, no_images=False, doc_coord=None, no_capture=False):
    """운영 파싱 1회 — **출력 경로는 인자이고, 운영 산출 자리는 `parsed/{doc_id}.json`이다**
    (문서 7 §7.1 진입점 계약 · §7.8). **파일 존재 = 파싱 완료**이므로 자리가 정해져
    있어야 플랫폼이 그 상태를 파일로 판정할 수 있다.

    `parse run`과 일괄 투입(`ingest-file`·`ingest-dir`)이 **같은 함수**를 부른다 —
    두 벌이면 주입(이미지 요약·좌표)이 한쪽에서 빠지는 날이 온다.
    돌려주는 것은 `(ParseResult, 쓴 경로 또는 None)`이다.
    """
    coord_cap = coord_cap_now(coord_cap)
    out = str(PARSED_DIR / f"{doc_id}.json") if out is None else out     # `False`면 쓰지 않는다(그 시트만 다시 세우기 — B236)
    # LLM 지점(④·⑦·⑨·⑪)의 실호출 경로는 **주입**한다 — 파서는 core를 import하지
    # 않는다(A1). mock이면 None이 오고 파서가 §7.1 대체를 쓴다.
    _notice, _progress = coord_screen(doc_id)
    # **좌표 층도 주입이다**(B85 ②) — 파서는 어느 층이 좌표 층인지 모른다.
    # 묻는 자리는 하나(`coord_layer()` = `Process`를 선언한 층)이고, 폴더 이름이
    # 무엇이든 그 답을 쓴다.
    # **누적 줄**(B97 ②) — 문서 구조 · 그림 요약 · 좌표 태깅이 이 안에서 LLM을 부른다
    with _screen.ticker("파싱(구조·그림 요약·좌표)"):
        inj = injections()
        inj["capture"] = inj["capture"] and not no_capture       # `--no-capture` — 캡처 없이(사람이 명시 · 기록) (B128 ②)
        ev = _screen.events()                                   # 진행 사건 한 렌더러 — 판독 · 캡처 · 그림 · 구조 · 덱 (B223 ①)
        inj["reading"].notice = lambda info: reading_notice(info, ev)    # 판독 예고 — 부르기 전에 (B156 ②)
        inj["reading"].event = ev
        res = pipeline.parse(load_adapter(adapter_path), doc_id, doc, **inj,
                             structure_fixes=structure_mod.fixes_of(doc_id),     # 사람의 구조 고침 (B119 ③)
                             layer=coord_layer(),
                             coord_notice=_notice, coord_cap=coord_cap,
                             progress=_progress, sheet_roles=sheet_roles,
                             no_images=no_images, event=ev, doc_coord=doc_coord)
    print_read_warnings(res.report)
    print_split_notes(res.report)
    if res.ok:
        from cli import doc_coord as _dc                 # 좌표 줄 (B102 ⑦)
        print(_dc.coord_line(res.envelope))
        res.report["coord_pairs"] = _dc.pair_screen(res.envelope)   # 판정 전 좌표 쌍 표 (B105 ③)
    from core.llm.preflight import CAPTURE_SUFFIXES
    if no_capture and res.ok and str(doc).lower().endswith(CAPTURE_SUFFIXES):
        res.envelope.setdefault("context", {})["capture_off"] = True     # 인입 기록 · 한 줄 요약 「캡처 끔」 (B128 ②)
        print("   캡처 끔 — --no-capture(슬라이드 · 쪽 캡처 없이 추출한다 · 기록에 남는다)")
    _skip = res.report.get("images")
    if _skip and res.ok:
        # **명시적으로 뺀 그림은 기록에 남는다**(B88 ①) — 계약 JSON의 context(임의 dict)에
        # 실어 인입 기록(doc_registry)과 `show doc`이 읽는다. 조용한 건너뜀은 없다.
        res.envelope.setdefault("context", {})["images_skipped"] = {
            "n": _skip["요약_안_함"], "why": _skip["사유"]}
        print(f"   그림 {_skip['요약_안_함']}장 요약 안 함({_skip['사유']})")
    # **그때 쓴 손잡이 값과 출처**(B91 ⑤) — 손잡이 파일이 있을 때만 싣는다(없으면 기록 모양
    # 불변). 같은 문서가 전과 다르게 잘린 이유를 사내가 인입 기록에서 추적한다.
    from core.state import knobs as _knobs
    _kr = _knobs.record(_knobs.PARSE_RECORD)
    if _kr and res.ok:
        res.envelope.setdefault("context", {})["knobs"] = _kr
    written = None
    if res.ok and out:
        paths.ensure(Path(out))
        Path(out).write_text(json.dumps(res.envelope, ensure_ascii=False, indent=2)
                             + "\n", encoding="utf-8")
        written = out
    return res, written


def cmd_run(args):
    """운영 파싱 1회 — `doc_id`는 **선택**이다(§7.1 · B51).

    **파생 규칙을 여기서 다시 쓰지 않는다** — `ingest-file`이 쓰는 함수를 그대로
    부른다. 규칙이 둘이면 같은 문서가 명령에 따라 다른 `doc_id`를 받고, 그 순간
    재인입이 개정이 아니라 신규가 된다(D-110).

    구형(`<어댑터> <doc_id> <문서>`)도 받는다. 가르는 기준은 **둘째 인자가 존재하는
    파일인가**다 — 파일이면 새 형이고 그 자리가 문서다.
    """
    from cli.ingest import doc_id_of          # 파생은 한 곳이다 (복제 금지)
    args = list(args)
    given = None
    if "--doc-id" in args:
        i = args.index("--doc-id")
        given = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    adapter_path = args[0]
    if len(args) > 1 and Path(args[1]).is_file():        # 새 형 — 둘째가 문서다
        doc, rest = args[1], args[2:]
        doc_id, how = (given, "지정") if given else (doc_id_of(doc), "파일명 파생")
    else:                                                # 구형 4인자
        doc_id, doc, rest = (given or args[1]), args[2], args[3:]
        how = "지정" if given else "인자"
    print(f"[parse] doc_id = {doc_id} ({how})")
    rest, cap = coord_cap_of(rest)
    no_img = "--no-images" in rest                # 그림 없이 — 명시적으로만 (B88 ①)
    rest = [a for a in rest if a != "--no-images"]
    # **시트 역할은 같은 문법·같은 기록이다**(B83 ③) — `ingest-file`과 두 벌이면
    # 같은 문서가 명령에 따라 다른 시트를 읽는다.
    from cli import sheet_gate as SG             # 관문 한 벌 (B86 ⑤)
    rest, _spec = SG.flag(rest)
    _roles = SG.by_flag(doc, doc_id, _spec) if _spec else None
    res, out = run_parse(adapter_path, doc_id, doc, rest[0] if rest else None,
                         coord_cap=cap, sheet_roles=_roles, no_images=no_img)
    print(f"[parse] {res}")
    for f in res.failures:
        print(f"   [{f['kind']}] {f['reason']}")
        if f["detail"]:
            print(f"      {json.dumps(f['detail'], ensure_ascii=False)[:300]}")
    if res.report:
        print(f"   report: {json.dumps(res.report, ensure_ascii=False)}")
    if out:
        print(f"   → {out}")
    from cli import _screen
    print(f"   {_screen.usage_line()}")                     # 파싱 안 LLM(좌표·그림·규칙) (B96 ③)
    return 0 if res.ok else 1


def cmd_head(args):
    """등록 세션에 공급하는 관찰 재료 — **reader는 두 모드에서 같은 코드다**(§3 규약 4)."""
    n = int(args[1]) if len(args) > 1 else 12
    print(json.dumps(reader.head(reader.read(args[0]), n), ensure_ascii=False,
                     indent=2)[:4000])


def cmd_build(args):
    """구축 모드 3단 — **생성 → 검수 → 확정**의 배선 (파서_명세 §6).

    ①생성: 표본의 관찰 재료(reader head)를 모아 어댑터 초안의 입력 패키지를 만든다.
      USE_MOCK에서 초안 자체는 fixture가 대신한다(D-10·D-26) — 여기서는 인자로 받는다.
    ②검수: 실행 하네스에 해당하는 **기계 관문**을 통과시킨다 — preflight + 파싱 +
      계약 self-check를 표본 전부에 대해 돌리고 결과를 뷰 데이터로 남긴다.
    ③확정: 승인 기록을 남긴다. **registry 등재는 P3의 몫**이라 여기서는 하지 않는다.

    표본 1부면 경고를 뷰 데이터에 싣는다(D-22 확장 문구) — 변형을 관찰하지 못했다는
    사실 자체가 검수자의 판단 재료다.
    """
    adapter_path, doc_type, samples = args[0], args[1], args[2:]
    mod = load_adapter(adapter_path)
    outdir = review_dir(doc_type)

    view = {"doc_type": doc_type, "adapter": str(adapter_path),
            "adapter_version": mod.ADAPTER.get("adapter_version"),
            "payload_kind": mod.ADAPTER.get("payload_kind"),
            "samples": [], "warnings": []}

    if len(samples) < 2:
        view["warnings"].append(
            "표본 1부 · 변형 미관찰 — **선언된 관계는 근거 1건일 수 있음** (D-22). "
            "1부 등록의 선언 edges는 특별 확인 대상이다")

    print(f"■ 구축 모드 — {doc_type} · 표본 {len(samples)}부")
    print("\n① 생성 — 관찰 재료 수집 (reader head · 두 모드 공용 코어)")
    pkg = {"doc_type": doc_type, "samples": []}
    for s in samples:
        raw = reader.read(s)
        pkg["samples"].append({"path": s, "head": reader.head(raw)})
        print(f"   {Path(s).name}: {raw['format']} · "
              f"{len(raw.get('sheets') or raw.get('slides') or [])} 단위")
    (outdir / "input_package.json").write_text(
        json.dumps(pkg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("\n② 검수 — 기계 관문 (preflight → 파싱 → 계약 self-check)")
    allok = True
    for i, s in enumerate(samples, 1):
        raw = reader.read(s)
        pf_ok, pf_detail = preflight.check(mod, raw)
        res = pipeline.parse(mod, f"{doc_type.upper()}{i:02d}", s,
                             layer=coord_layer(),
                             **{**injections(), "structure": None,   # 구축은 파악만 (B119)
                                "deck": None, "capture": False, "reading": None})
        allok &= bool(pf_ok and res.ok)
        print(f"   {Path(s).name}: preflight {'OK' if pf_ok else 'MISMATCH'} · "
              f"파싱 {'OK' if res.ok else 'FAIL'} · 조각 {res.report.get('pieces', 0)}")
        for f in res.failures:
            print(f"      [{f['kind']}] {f['reason']}")
        view["samples"].append({
            "path": s, "preflight": pf_ok, "preflight_detail": pf_detail,
            "parsed": res.ok, "failures": res.failures, "report": res.report,
            # 검수 뷰 3층 표시의 데이터 — **렌더는 P2 몫**이다(경계)
            "envelope_head": ({k: v for k, v in (res.envelope or {}).items()
                               if k not in ("records", "chunks")} if res.ok else None),
            "pieces_head": ((res.envelope.get("records")
                             or res.envelope.get("chunks"))[:3] if res.ok else []),
        })
    (outdir / "view.json").write_text(
        json.dumps(view, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"   → {outdir / 'view.json'}  (검수 뷰 **데이터** — HTML 렌더는 P2)")
    for w in view["warnings"]:
        print(f"   ⚠ {w}")

    print("\n③ 확정 — 승인 기록 (registry 등재는 P3의 몫이다)")
    approval = {"doc_type": doc_type, "adapter_version": mod.ADAPTER.get("adapter_version"),
                "machine_gate": "PASS" if allok else "FAIL",
                "approved_by": None, "approved_at": None,
                "instructions": [],
                "note": "승인자·시점은 사람이 채운다. 기계 관문 통과가 승인의 전제다"}
    (outdir / "approval.json").write_text(
        json.dumps(approval, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"   → {outdir / 'approval.json'}  (기계 관문 {approval['machine_gate']})")
    return 0 if allok else 1


def main(argv):
    if not argv:
        raise SystemExit(__doc__)                                         # [사용법]
    cmd, rest = argv[0], list(argv[1:])
    if cmd == "run":                       # 운영 파싱 — mock 관문 대상(B48)
        rest = require_live_or_allow(rest, command="parse run")
    fns = {"run": cmd_run, "head": cmd_head, "build": cmd_build}
    if cmd not in fns:                                                    # 모르는 명령(B236 — `compare`는 지웠다)
        raise SystemExit(f"[parse] 모르는 명령: {cmd} — 있는 것: {' · '.join(fns)}\n{__doc__}")   # [사용법]
    return fns[cmd](rest) or 0


if __name__ == "__main__":
    # **공통 진입 함수 하나**(B99 ③) — 로그 설정 · 화면 전체를 명령 로그로 · 실행 머리/끝 줄
    from cli import _entry
    sys.exit(_entry.main_module("cli.parse", main))
