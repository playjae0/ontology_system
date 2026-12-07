# -*- coding: utf-8 -*-
"""칸 0.3 · 2.4 — **구조 확인의 시트 한 덩어리**(B126 ③ · B232 · B236) — 화면(`cli/structure_screen`)과 `export/split_<doc_id>.md`가 같은 함수로
같은 목차를 낸다.

    목차 — 나무 글자(├─ · └─ · │) = 목차 깊이 · 역할 · 대상 · 사람 표지(*) · 청크가 시작하는 줄 앞에 `✂ 청크 n · R4~R13 — 경로`(시작~끝 행 ·
           크기 나눔 조각이면 `(나눔 i/n)` · 경로 칸마다 역할) · 하위가 없는 형제 줄이 셋 이상 이어지면 첫 줄 + 「… 외 n줄(2)~11))」
    md — 문서 머리(시트 사이 처분 갈림 · 판정 없음 시트) · 시트마다 머리 한 줄 · 머리 · 무시 · 앞 판단 · 옛 길 확정 참고 · 목차 · 청크(첫 줄 · 끝 줄 ·
         경로). 판정 0 — md는 **봉투 하나**(구조 블록 + 청크 · B146 ②)를 읽기만 한다.
"""
from __future__ import annotations

import re

from parser import sig as SG
from parser.ladder import TITLE
from parser.struct_rule import FRAME_ROW

#: 접는 형제 줄 수(화면 박자 — 손잡이 아님)
FOLD_MIN = 3


def _target(h):
    """대상 이름 표지 — 이름만(카테고리는 그래프 단계의 목차 노드화가 층마다 정한다 — B148 ③)."""
    return f" {h['name']}" if h.get("name") else ""


def _num(x):
    """줄 머리의 번호 글자(접힘 표기 — 「2)」) · 번호가 없으면 「R행」."""
    t = str(x.get("text") or "").strip()
    h = SG._head(t)
    return t[:h[2]].strip() if h and x.get("sig") else f"R{x['row']}"


#: 청크 머리 표지 · 나무 글자(화면 · md 같은 글자 — B139 ④)
CHUNK_MARK = "✂"
_TEE, _ELL, _BAR, _GAP = "├─ ", "└─ ", "│  ", "   "
_TREE_LINE = re.compile(r"^  [│ ]*(├─|└─|✂)")
_SPAN = re.compile(r"!(R|P)(\d+)(?:-(?:R|P)(\d+))?")


def _spans(frame, chunks, roles=False):
    """청크마다 `(시작 행, 끝 행, 번호, 경로, 행 범위 글)` — locator에서(그림 조각 · 행 없는 것은 뺀다) · `roles`면 경로 칸마다 역할(B234 ④)."""
    out = []
    for i, c in enumerate(chunks or [], start=1):
        m = _SPAN.search(str(c.get("source_locator") or ""))
        if m and not c.get("image_ref"):
            a = int(m.group(2))
            b = int(m.group(3) or a)
            part = (c.get("meta") or {}).get("char_cap_part")     # 크기 나눔 조각(B197 ⑤)
            out.append((a, b, i, path_of(frame, c, roles) + (f" (나눔 {part[0]}/{part[1]})" if part else ""),
                        f"{m.group(1)}{a}" + (f"~{m.group(1)}{b}" if b != a else "")))
    return sorted(out)


def _items(frame, fr, starts=frozenset()):
    """목차에 보일 줄 — 제목 · **나무 순서**(부모 아래 자식 · 행 순 — 부모가 엇갈려도 나무가 맞게) · 하위 없는 형제 셋 이상은 접는다(청크가
    시작하는 제목 `starts`는 접지 않는다 · 접힌 줄에 「그중 청크 시작 k」 — B197 ⑤) · `[{row, parent, line, rows?}]`."""
    labs = fr.get("labels") or []
    by = {x["row"]: x for x in labs}
    heads = fr.get("headings") or []
    head = {h["row"]: h for h in heads}
    kids = {h.get("parent") for h in heads}
    order = [x["row"] for x in labs if x["row"] != FRAME_ROW and x["row"] in head]
    rows, cur = {}, None
    for r in order:
        x, h = by.get(r) or {}, head[r]
        par = h.get("parent") if h.get("parent") != FRAME_ROW else None
        body = f"{h.get('role') or '역할 없음'}{_target(h)}" + (" · 머리" if h.get("sig") == TITLE else "") + (" *" if h.get("by") == "사람" else "")
        rows[r] = {"row": r, "parent": par, "line": f"{r}행 {x.get('text') or ''} — {body}",
                   "fold": r not in kids and h.get("sig") != TITLE and r not in starts}
    for it in rows.values():
        if it["parent"] not in rows:
            it["parent"] = None
    for it in rows.values():                                 # 아래에 줄이 붙은 제목은 접지 않는다 — 본문 · 판단 필요 줄의 부모도(제목 부모만 세면 접힌 부모를 자식이 찾다 KeyError)
        if it["parent"] is not None:
            rows[it["parent"]]["fold"] = False
    child = {}
    for r in order:
        child.setdefault(rows[r]["parent"], []).append(r)
    flat, stack = [], list(reversed(child.get(None, [])))
    while stack:                                             # 나무 순서 — 깊이 우선 · 형제는 행 순
        r = stack.pop()
        flat.append(rows[r])
        stack += reversed(child.get(r, []))
    out, i = [], 0
    while i < len(flat):
        j = i
        while j + 1 < len(flat) and flat[j + 1]["fold"] and flat[i]["fold"] and flat[j + 1]["parent"] == flat[i]["parent"]:
            j += 1
        if j - i + 1 >= FOLD_MIN:
            lo, hi = flat[i + 1]["row"], flat[j]["row"]
            k = sum(1 for a in starts if lo <= a <= hi)
            out += [flat[i], {"row": flat[i + 1]["row"], "parent": flat[i]["parent"], "fold": True,
                              "line": f"… 외 {j - i}줄({_num(by[flat[i + 1]['row']])}~{_num(by[flat[j]['row']])})"
                                      + (f" — 그중 청크 시작 {k}" if k else ""),
                              "rows": [rw["row"] for rw in flat[i + 1:j + 1]]}]
        else:
            out += flat[i:j + 1]
        i = j + 1
    return out


def toc_lines(frame, fr, chunks=None):
    """목차 줄(B137 ⑥ · B139 ④) — **나무 글자**(`├─` · `└─` · `│` — 깊이 · 형제가 보이게) · `행 · 글 — 역할 · 표지` · **청크 경계**
    (`✂ 청크 n · R4~R13 — 경로` — 시작~끝 행 · 청크가 그 줄에서 시작하면 그 줄 앞 · 본문에서 시작하면 바로 앞 줄 뒤 · B236 ④) · `[줄]`."""
    spans = _spans(frame, chunks, True)
    items = _items(frame, fr, frozenset(sp[0] for sp in spans))
    kids = {}
    for k, it in enumerate(items):
        kids.setdefault(it["parent"], []).append(k)
    last = {ks[-1] for ks in kids.values()}
    pos = {it["row"]: k for k, it in enumerate(items) if not it.get("rows")}

    def prefix(k):
        chain, p = [], items[k]["parent"]
        while p is not None:
            chain.append(pos[p])
            p = items[pos[p]]["parent"]
        return "".join(_GAP if a in last else _BAR for a in reversed(chain))
    rowset = sorted(pos)
    before, after = {}, {}
    for a, b, i, path, at in spans:
        mark = f"{CHUNK_MARK} 청크 {i} · {at} — {path}"
        if a in pos:
            before.setdefault(pos[a], []).append(mark)
        else:
            prev = max((r for r in rowset if r < a), default=None)
            (after.setdefault(pos[prev], []) if prev is not None else before.setdefault(0, [])).append(mark)
    out = [m for m in before.get(0, [])] if not items else []
    for k, it in enumerate(items):
        out += [f"{prefix(k)}{m}" for m in before.get(k, [])]
        out.append(f"{prefix(k)}{_ELL if k in last else _TEE}{it['line']}")
        out += [f"{prefix(k)}{_GAP if k in last else _BAR}{m}" for m in after.get(k, [])]
    return out


def path_of(frame, c, roles=False):
    """청크의 전체 경로 — 시트 › … › 자기 제목(목차의 부모 사슬 — B130 ②) · `roles`면 칸마다 역할(새 길 — 「설명」 · B234 ④)."""
    m = c.get("meta") or {}
    if roles and m.get("structure") is not None:
        return " › ".join([frame] + [x["text"] + (f"({'설명' if x['role'] == '주제' else x['role']})" if x.get("role") else "")
                                     for x in m["structure"]])
    sec = str(m.get("section_path") or c.get("section") or "")
    parts = [p.strip() for p in sec.replace(" › ", " > ").split(" > ") if p.strip() and p.strip() != frame]
    return " › ".join([frame] + parts)


def chunks_of(env, frame):
    return [c for c in (env or {}).get("chunks") or [] if (c.get("meta") or {}).get("frame") == frame]


def old_line(doc_id, frame, fr):
    """옛 길 확정 참고 줄(B236 ③) — 그 시트의 옛 길 확정(시트 이름 자리 · 같은 이름표)이 앞 판단으로 실렸으면 `옛 길 확정 참고 — 머리 · 제목 수 ·
    새 판단과 다른 줄 k` 한 줄 · 없으면 빈 목록."""
    from core.build import sheet_tree as STT
    from core.build.structure import confirmed_of
    from parser.struct_rule import labels_hash
    labs = fr.get("labels") or []
    old = confirmed_of(doc_id).get(frame)
    if not old or old.get("labels") != labels_hash(labs):
        return []
    oc, cells = STT.rows_of(old, labs), STT.rows_of(fr, labs)
    hd = lambda cs: next((f"R{r}" for r, c in cs.items() if c == "머리"), "없음")     # noqa: E731
    n = lambda cs: sum(1 for c in cs.values() if isinstance(c, tuple))             # noqa: E731
    return [f"옛 길 확정 참고(앞 판단으로 실림) — 머리 {hd(oc)}(새 {hd(cells)}) · 제목 {n(oc)}(새 {n(cells)}) · 다른 줄 "
            f"{sum(1 for r in cells if cells[r] != oc.get(r))}"]


def sheet_block(doc_id, frame, fr, chunks):
    """md의 시트 한 덩어리 — 머리 한 줄 · 머리 · 무시 · 앞 판단 · 옛 길 확정 참고 · 목차 · 청크(첫 줄 · 끝 줄 · 경로)."""
    from core.build import sheet_tree as STT
    t, labs = fr.get("tree") or {}, fr.get("labels") or []
    heads = [{**h, "role": "설명" if h.get("role") == "주제" else h.get("role")} for h in fr.get("headings") or []]
    cells = STT.rows_of(fr, labs)
    ign = [f"R{j['from_row']}~R{j['to_row']}" for j in fr.get("joins") or [] if j.get("what") == "무시"]
    out = [f"시트 '{frame}' · {fr.get('by') or '-'} · 제목 {len([h for h in heads if h['row'] != FRAME_ROW])} · 청크 {len(chunks)} · 힌트 "
           f"{len(fr.get('hints') or [])}" + (" · 확정" if fr.get("confirmed") else ""),
           f"머리 {next((f'R{r}' for r, c in cells.items() if c == '머리'), '없음')} · 무시 {' · '.join(ign) or '없음'}"]
    out += [f"앞 판단 — {x}" for x in t.get("ref") or []] + old_line(doc_id, frame, fr)
    out += [f"표시 — {x.get('why')} (" + " · ".join(f"R{r}" for r in x.get("rows") or [x.get("row")]) + ")" for x in t.get("marks") or []]
    out.append("목차")
    out += [f"  {ln}" for ln in toc_lines(frame, {**fr, "headings": heads}, chunks)]
    out.append(f"청크 {len(chunks)}")
    for i, c in enumerate(chunks, start=1):
        body = [ln for ln in str(c.get("text") or "").splitlines() if ln.strip()] or [""]
        out.append(f"  {i}. {c.get('source_locator')} · 첫 줄 '{body[0].strip()}' · 끝 줄 '{body[-1].strip()}' · 경로 "
                   + path_of(frame, c))
    return out


def md_lines(doc_id, env):
    """구조 확인 md의 줄들 — **봉투 하나에서**(B146 ② — 구조 블록 `structure` + 청크) · 문서 머리(처분 갈림 · 판정 없음) · 시트마다 같은
    덩어리 · 구조 블록이 없으면 None. 쓰는 자리는 `cli/envelope_md.write` 하나다."""
    from cli import envelope_md as EM
    from core.build import sheet_tree as STT
    from parser.struct_rule import tally_of
    st = tally_of((env or {}).get("structure"))
    if not st:
        return None
    frames = st["프레임"]
    lines = [f"# 구조 확인 — {doc_id}", ""] + [f"- 처분 갈림 — {x}" for x in STT.split_lines(frames)] + (
        [f"- 판정 없음(고정 규칙 그대로) — {' · '.join(st['판정 없음'])}"] if st.get("판정 없음") else []) + [""]
    for u, cs in EM.units(env, "structure"):       # 단위와 그 청크 — 덱 블록과 같은 읽기 함수 (B146 ①)
        frame = u["unit"]
        blk = sheet_block(doc_id, frame, frames[frame], cs)
        lines += [f"## {blk[0]}", ""]
        fence = False
        for x in blk[1:]:
            tree = bool(_TREE_LINE.match(x))
            if tree != fence:                      # 목차 줄은 코드 블록 — 나무 글자의 앞 공백을 지킨다(B139 ④)
                lines.append("```")
                fence = tree
            lines.append(x[2:] if tree else f"{'  ' * ((len(x) - len(x.lstrip())) // 2)}- {x.strip()}")
        lines += (["```"] if fence else []) + [""]
    for frame in st.get("판정 없음") or []:          # 판정 없는 시트 — 고정 규칙 그대로의 청크 줄(같은 꼴 — B236 ①)
        sp = _spans(frame, chunks_of(env, frame))
        lines += [f"## 시트 '{frame}' · 판정 없음 — 고정 규칙 그대로 · 청크 {len(sp)}", "", "```"]
        lines += [f"{CHUNK_MARK} 청크 {i} · {at} — {path}" for _a, _b, i, path, at in sp] + ["```", ""]
    return lines
