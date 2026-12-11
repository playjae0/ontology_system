# -*- coding: utf-8 -*-
"""칸 3.1 — `run.py raw put <파일> [--dir <하위>]` — **사람이 올린 파일을 ⓪원본(`raw/`)에 놓는 한 명령**(B255 — 작업대 S1).

원본은 사람이 넣는다(문서 7 §7.8 ⓪). 플랫폼은 `$ONTO_HOME`에 직접 쓰지 않으므로(작업대 경계) 사람이 화면에서 올린 파일을
이 명령으로 놓는다 — 놓는 것은 사람의 몫 그대로이고 시스템은 여기서도 원본을 읽기만 한다(고치지 · 지우지 않는다).
**같은 이름이 있으면 거부한다**(덮어쓰기 0 — 원본은 재생성되지 않는 자료다) · 다음 줄을 함께 낸다.
"""
from __future__ import annotations

import shutil
from pathlib import Path, PurePosixPath

from core import paths

USAGE = ("사용법: python run.py raw put <파일> [--dir <하위>]\n"
         "  <파일>을 원본 자리(raw/ — 하위를 주면 그 아래)에 복사한다 · 같은 이름이 있으면 거부(덮어쓰기 0)")


def _sub(v):
    """`--dir` 값 — 원본 자리 아래의 상대 경로만(절대 · `..` 거부)."""
    p = PurePosixPath(str(v).replace("\\", "/"))
    if not str(v).strip() or p.is_absolute() or ".." in p.parts:
        raise SystemExit(f"[raw put] --dir {v!r} — 원본 자리 아래의 상대 경로만 받는다(절대 경로 · '..' 거부)\n{USAGE}")   # [사용법]
    return p.parts


def put(src, sub=()):
    """복사하고 놓인 자리를 돌려준다 — 같은 이름이 있으면 `SystemExit`(거부 · 다음 줄)."""
    s = Path(src)
    if not s.is_file():
        raise SystemExit(f"[raw put] 파일이 없다 — {src}\n{USAGE}")                                      # [사용법]
    dst = paths.raw(*sub, s.name)
    if dst.exists():
        alt = f"{s.stem}_2{s.suffix}"
        raise SystemExit(f"[raw put] 같은 이름이 이미 있다 — {paths.show(dst)} (덮어쓰지 않는다 — 원본은 재생성되지 않는 자료다)\n"  # [상태]
                         f"  ▶ 다음 줄 — 둘 중 하나:\n"
                         f"     (다른 이름으로)  파일 이름을 바꿔(예 {alt}) python run.py raw put <그 파일>"
                         f"{' --dir ' + '/'.join(sub) if sub else ''}\n"
                         f"     (다른 하위로)    python run.py raw put {src} --dir <하위>")
    paths.ensure(dst if dst.suffix else dst.parent)
    shutil.copyfile(s, dst)
    return dst


def main(argv):
    args = list(argv)
    sub = ()
    if "--dir" in args:
        i = args.index("--dir")
        if i + 1 >= len(args):
            raise SystemExit(USAGE)                                                                        # [사용법]
        sub = _sub(args[i + 1])
        del args[i:i + 2]
    if len(args) != 2 or args[0] != "put":
        raise SystemExit(USAGE)                                                                            # [사용법]
    dst = put(args[1], sub)
    print(f"[raw put] {Path(args[1]).name} → {paths.show(dst)} ({dst.stat().st_size:,}B)")
    print(f"  ▶ 다음 줄: python run.py ingest-file {dst}   (또는 원본 자리 전체 — python run.py ingest-dir)")
    return 0
