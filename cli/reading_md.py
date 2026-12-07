# -*- coding: utf-8 -*-
"""칸 0.3 — **판독 블록 → 사람용 줄**(B156 ⑥) — 봉투의 판독 블록(`reading.pages[]`)과 상자 목록(`boxes`)**만** 읽는다(md에만 있는 정보 0).

    head(env)            md 머리 한 줄 — 쪽 · 판독 · 그림 · 관계 · 지움 · 건너뜀 · 지시문 판 · 읽기 지식
    block(env, e)        쪽 하나의 [판독] 블록 — 그림마다(종류 · 그림 속 글자 · 보이는 것 보임/추론 · 의미) · 배치 관계 · 쪽 요약(근거 상자) ·
                         버림 · 사람 고침 · 캡처 링크(보관분 — md 자리에서 상대 경로)
    page_md(doc_id, env) PDF처럼 덱 블록이 없는 쪽 문서 — 쪽마다 원문 + [판독]

split md(`cli/envelope_md`)의 슬라이드 절 · PDF 쪽 md · `--step` 판독 표(`cli/reading_screen`)가 같은 줄을 쓴다 — 지금 [그림 요약] 블록은
그대로 두고 나란히 본다(판독은 메타에 더하기만 — 추출 입력 불변).
"""
from __future__ import annotations

#: md(`export/`)에서 상태 루트 기준 표기로 가는 앞머리 — md는 `$ONTO_HOME/export/`에 산다
_UP = "../"


def pages(env):
    return ((env or {}).get("reading") or {}).get("pages") or []


def entry(env, *, slide=None, page=None):
    """그 슬라이드(또는 쪽)의 판독 칸 — 없으면 None."""
    return next((e for e in pages(env) if (slide is not None and e.get("slide") == slide)
                 or (slide is None and e.get("page") == page)), None)


def head(env):
    rd = (env or {}).get("reading") or {}
    ps = pages(env)
    if not ps:
        return None
    got = [e for e in ps if "source" in e]
    return (f"- 판독 — 쪽 {len(ps)} · 판독 {len(got)} · 그림 {sum(len(e.get('figures') or []) for e in got)} · "
            f"관계 {sum(len(e.get('relations') or []) for e in got)} · 지움 {sum(1 for e in ps if e.get('deleted'))} · "
            f"건너뜀 {sum(1 for e in ps if e.get('skipped') and not e.get('deleted'))} · 지시문 판 {rd.get('prompt_version') or '—'} · "
            f"읽기 지식 {'있음' if rd.get('knowledge') else '없음'}")


def short(e, n=48):
    """판독 표 · md의 쪽 요약 앞부분."""
    if e.get("deleted"):
        return "(지움)"
    if e.get("skipped"):
        return f"(건너뜀 — {e['skipped']})"
    t = " ".join(s.get("text") or "" for s in e.get("summary") or [])
    return (t[:n] + "…") if len(t) > n else (t or "—")


def _fig(f):
    """그림 한 줄(이름표 · 첫 줄 · 확신 · 근거 — B169 ②) + 아래 줄(종류 · 그림 속 글자 · 보이는 것 · 의미)."""
    labels = " ".join(f"「{x}」" for x in f.get("labels") or []) or "없음"
    inside = f.get("labels_in_text") or []
    why = " · ".join(x for x in (f"확신 {f['certainty']}" if f.get("certainty") else "",
                                 f"근거 {f['grounds']}" if f.get("grounds") else "") if x)
    out = [f"- **그림 {f.get('box')}**: {f.get('what') or '—'}" + (f" ({why})" if why else ""),
           f"  - 종류 {f.get('kind') or '—'} · 그림 속 글자 {labels}"
           + (f"(상자 글에도: {' · '.join(inside)})" if inside else "") + (" · 읽을 수 없음" if f.get("unreadable") else "")]
    out += [f"  - {s['basis']}: {s['text']}" for s in f.get("seen") or []]
    if f.get("meaning"):
        out.append(f"  - 의미(추론): {f['meaning']}")
    return out


def block(env, e, capture=True):
    """쪽 하나의 판독 줄들 — 이름표 줄(**판독** · **그림** · **배치** · **쪽 요약** — B169 ②) · 판독 칸이 비면 그 줄은 없다 ·
    봉투 밖을 읽지 않는다 · 추출 확인 md도 같은 손(`capture` 거짓 — 캡처 줄은 그쪽 머리가 낸다)."""
    if e is None:
        return []
    if e.get("deleted"):
        return ["- **판독**: 지움(사람 — 이 장 판독을 쓰지 않는다)", ""]
    if e.get("skipped"):
        return [f"- **판독**: 건너뜀 — {e['skipped']}", ""]
    out = [f"- **판독**: 출처 {e.get('source') or '—'}" + (" · 재사용" if e.get("reused") else "")
           + (f" · 옛 판 {e['old']} — 언급 대상 없음" if e.get("old") else "")
           + (f" · 사람 힌트 「{e['hint']}」" if e.get("hint") else "") + (f" · 실패 {e['failed']}" if e.get("failed") else "")]
    if capture and e.get("capture"):
        out.append(f"- 캡처 [쪽 {e.get('page')}]({_UP}{e['capture']})")
    for f in e.get("figures") or []:
        out += _fig(f)
    if e.get("relations"):
        out.append("- **배치**: " + " · ".join(f"{r['from']} → {r['to']} {r['relation']}" for r in e["relations"]))
    if e.get("summary"):
        out.append("- **쪽 요약**: " + " ".join(f"{s['text']} (근거 {' · '.join(s.get('boxes') or [])})"
                                             for s in e["summary"]))
    if e.get("objects"):                               # 언급 대상(B226 ②)
        out.append("- **언급 대상**: " + " · ".join(
            f"{o['text']}({o.get('what') or '—'}" + (f" — 나눔: {' · '.join(o['parts'])}" if o.get("parts") else "")
            + f" · 근거 {' · '.join(o.get('boxes') or [])})" for o in e["objects"]))
    lk = link_of(env, e)
    if lk:                                             # 대상 연결(B228 ③) — 언급 대상 줄 아래
        out.append("- **연결**: " + link_line(lk) + (" · 덱과 연결이 다르다" if _deck_differs(env, e) else ""))
    if e.get("dropped"):
        out.append("- 버림 — " + " · ".join(f"{k} {v}" for k, v in e["dropped"].items()))
    return out + [""]


def link_of(env, e):
    """그 쪽의 연결 기록(봉투 `link.pages` — B228) · 없으면 None."""
    return next((x for x in ((env or {}).get("link") or {}).get("pages") or [] if x.get("page") == e.get("page")), None)


def link_line(lk):
    """연결 한 줄 — 대상마다 `표기 → 이름(경로) · …` · 새 대상 · 대상 아님 · 애매 · 후보만(판단 없음) · 끝에 셈과 쪽 좌표."""
    def one(i, x):
        tail = f"({x['path']})" if x.get("canonical") else ("새 대상" if x["판단"] == "다르다" else x["판단"])
        return (f"{x['이름']}{tail}" if x.get("canonical") else (f"{x['이름']} {tail}" if x["이름"] != i["표기"] else tail))
    items = [f"{i['표기']} → " + (" · ".join(one(i, x) for x in i["links"]) if i["links"] else f"후보 {i.get('후보', 0)}(판단 없음)")
             for i in lk.get("items") or []]
    by = [i["by"] for i in lk.get("items") or []]
    c = lk.get("coord")
    return " · ".join(items) + f" · (코드 {by.count('코드')} · 판단 {by.count('판단')} · 버림 {lk.get('dropped', 0)})" + \
        (f" · 쪽 좌표 {' · '.join(c) if isinstance(c, list) else c}" if c else "")


def _deck_differs(env, e):
    """그 쪽 조각에 덱과 다른 연결 좌표가 있나(`meta.coord_link_other` — 덱 쪽은 보이기만 · B228 ②)."""
    at = e.get("slide") if e.get("slide") is not None else e.get("page")
    return any((c.get("meta") or {}).get("coord_link_other") for c in (env or {}).get("chunks") or []
               if ((c.get("meta") or {}).get("slide") if (c.get("meta") or {}).get("slide") is not None else (c.get("meta") or {}).get("page")) == at)


def page_md(doc_id, env):
    """덱 블록이 없는 쪽 문서(PDF)의 md 줄들 — 쪽마다 원문(그 쪽 청크) + [판독] · 판독 블록이 없으면 None."""
    from pathlib import PurePath
    from cli.envelope_md import _body
    if not pages(env):
        return None
    src = env.get("source_path")
    by = {}
    for c in env.get("chunks") or []:
        m = c.get("meta") or {}
        by.setdefault(m.get("page") or m.get("slide"), []).append(c)
    out = [f"# 구조 확인 — {doc_id}", "", f"- 문서 {PurePath(str(src)).name if src else '—'} · 쪽 {len(pages(env))} · "
           f"조각 {len(env.get('chunks') or [])} · 문서 좌표 {env.get('doc_coord') or '없음'}", head(env), ""]
    for e in pages(env):
        out += [f"## 쪽 {e['page']}", ""]
        for c in by.get(e["page"]) or []:
            out += _body(c) + [""]
        out += block(env, e)
    return out


# ---------------------------------------------------------------- 쪽 해석 블록 (B233 — 해석 길 · `split_<doc_id>@interpret.md` · `--step` 해석 표)
def it_pages(env):
    return ((env or {}).get("interpret") or {}).get("pages") or []


def it_entry(env, *, slide=None, page=None):
    return next((e for e in it_pages(env) if (slide is not None and e.get("slide") == slide)
                 or (slide is None and e.get("page") == page)), None)


def _ids(bs):
    return " · ".join(bs or []) or "—"


def it_head(env):
    """md 머리 — 파일 전체 요약 · 장 흐름 · 셈(부름 · 재사용 · 부분 보기 · 버림 · 지시문 판)."""
    it = (env or {}).get("interpret") or {}
    n, f = it.get("counts") or {}, it.get("file") or {}
    out = [f"- 해석 — 쪽 {n.get('쪽', 0)} · 부름 {n.get('부름', 0)} · 재사용 {n.get('재사용', 0)} · 건너뜀 {n.get('건너뜀', 0)} · "
           f"지움 {n.get('지움', 0)} · 버림 {n.get('버림', 0)} · 파일 요약 {n.get('파일 요약', '없음')} · 지시문 판 {it.get('prompt_version') or '—'}",
           f"- 부분 보기 {n.get('부분 보기 쪽', 0)}쪽 · 부분 {n.get('부분', 0)}개 · 원본 {n.get('원본', 0)} · 렌더 {n.get('렌더', 0)} · "
           f"캡처 자름 {n.get('캡처 자름', 0)}"]
    if f.get("text"):
        out += ["", "## 파일 전체 요약", "", f.get("text")]
        out += [f"- 쪽 {' · '.join(map(str, x.get('pages') or []))} — {x.get('what')}" for x in f.get("flow") or []]
        out += [f"- 다루는 대상 — {' · '.join(f['objects'])}"] if f.get("objects") else []
    return out


def it_block(e, capture=True):
    """쪽 하나의 [해석] 블록 — 칸 순서(머리 · 상세 해석 · 그림 · 대상 · 관계 · 수치 · 자리만 · 요약 · 부분 보기) · 근거 상자 · 보임/추론 ·
    「읽지 못함 — 까닭」 · 「노드 아님」 · 「인용 불일치」 · 버림."""
    if e is None:
        return []
    if e.get("skipped"):
        return [f"[해석] 건너뜀 — {e['skipped']}", ""]
    h = e.get("head") or {}
    out = ["[해석] " + " · ".join(x for x in (f"출처 {e.get('source') or '—'}", "재사용" if e.get("reused") else "",
                                              f"사람 힌트 「{e['hint']}」" if e.get("hint") else "",
                                              f"자세히 {_ids(e['zoom'])} → {' · '.join(e.get('attached') or []) or '—'}" if e.get("zoom") else "",
                                              f"실패 {e['failed']}" if e.get("failed") else "") if x),
           f"- **머리**: {h.get('title') or '—'} — {h.get('role') or '—'} · " + ("앞 쪽에서 이어짐" if h.get("continues") else "이어짐 아님")
           + (" · 물려받음: " + " · ".join(f"{i['what']}({i['from']})" for i in h["inherited"]) if h.get("inherited") else "")]
    if capture and e.get("capture"):
        out.append(f"- 캡처 [쪽 {e.get('page')}]({_UP}{e['capture']})")
    out += (["- **상세 해석**:"] + [f"  - {d['text']} ({_ids(d['boxes'])} · {d['basis']})" for d in e["detail"]]) if e.get("detail") else []
    for f in e.get("figures") or []:
        out.append(f"- **그림** {_ids(f['boxes'])} — {f.get('what') or '—'}")
        out += [f"  - {s['basis']}: {s['text']}" for s in f.get("seen") or []]
        out += [f"  - {f['unreadable']}"] if f.get("unreadable") else []
    for o in e.get("objects") or []:
        out.append(f"- **대상** {o['name']} — 원문 「{o['surface']}」" + (f" · 나눔 ← 「{o['split_from']}」" if o.get("split_from") else "")
                   + (f" · {o['what']}" if o.get("what") else "")
                   + (" · 소속 " + " · ".join(f"{b['to']}({b['clue']})" for b in o["belongs"]) if o.get("belongs") else "")
                   + (f" · 다른 표기 {' · '.join(o['aliases'])}" if o.get("aliases") else "") + f" · 근거 {_ids(o.get('boxes'))}")
    out += [f"- **관계**: {r['text']} ({_ids(r['boxes'])} · {r['basis']})" for r in e.get("relations") or []]
    for x in e.get("numbers") or []:
        out.append(f"- **수치** {x.get('item')} {x.get('value')}{(' ' + x['unit']) if x.get('unit') else ''}"
                   + (f" — 대상 {x['target']}" if x.get("target") else "") + f" · {x.get('nature')}"
                   + (f" · 인용 「{x['quote']}」" if x.get("quote") else "") + "".join(f" · [{m}]" for m in x.get("marks") or [])
                   + f" ({_ids(x.get('boxes'))})")
    out += [f"- **자리만** {_ids(r['boxes'])} — {r['what']} · 노드 아님" for r in e.get("refs") or []]
    out += [f"- **요약**: {s['text']} (근거 {_ids(s['boxes'])})" for s in e.get("summary") or []]
    out += [f"- **부분 보기** {_ids(c['boxes']) if c.get('boxes') else c.get('area')} — {c.get('why') or '—'} → {c.get('how') or '—'}"
            + (" — 캡처 자름(렌더 없음)" if c.get("how") == "캡처 자름" else "") for c in e.get("closer") or []]
    if e.get("dropped"):
        out.append("- 버림 — " + " · ".join(f"{k} {v}" for k, v in e["dropped"].items()))
    return out + [""]


def it_page_md(doc_id, env):
    """덱 블록이 없는 쪽 문서(PDF)의 해석 md — 머리(파일 요약 · 셈) + 쪽마다 원문 + [해석]."""
    from pathlib import PurePath
    from cli.envelope_md import _body
    src, by = env.get("source_path"), {}
    for c in env.get("chunks") or []:
        by.setdefault((c.get("meta") or {}).get("page"), []).append(c)
    out = [f"# 구조 확인 — {doc_id} (해석)", "", f"- 문서 {PurePath(str(src)).name if src else '—'} · 쪽 {len(it_pages(env))} · "
           f"조각 {len(env.get('chunks') or [])}"] + it_head(env) + [""]
    for e in it_pages(env):
        out += [f"## 쪽 {e['page']}", ""]
        for c in by.get(e["page"]) or []:
            out += _body(c) + [""]
        out += it_block(e)
    return out
