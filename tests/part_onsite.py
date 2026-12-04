# -*- coding: utf-8 -*-
"""사내 조건 스위트 — `USE_MOCK=0` · 픽스처 없음 · 등록 산출만 (B71 ②).

**왜 이 스위트가 있나.** 회귀 전량이 `USE_MOCK=1`로 돈다. 사내 조건을 실행으로
밟은 것은 사용자뿐이었고, 그래서 **mock 자산이 운영 경로에 섞인 것을 사용자가
찾았다**(B70 · 실측 열째 — 「mock이랑 비교 돌아가는 거 뭐야」). 「사내에서 처음
밟는다」를 없애는 장치가 이것이다.

**조건 셋**: ①`USE_MOCK=0`(설정은 없다 — 실호출을 부르는 명령은 돌리지 않는다)
②`ONTO_FIXTURES`가 빈 폴더(mock 자산이 디스크에 없다) ③등록 산출 넷만 있다
(`<상태>/registry/doc_types.json` · `adapters/<dt>.py` · `schemas/<dt>.json` · `review/<dt>/`).

**판정은 성질이다** — 출력에 mock 자산 이름이 0이라는 것과 등록부 집합 등식.
문면을 세지 않는다.

**`doctor.py`는 `--env`만 돈다** — 전체를 돌리면 doctor가 이 스위트를 부르고
그 스위트가 다시 doctor를 부른다(무한). 조건에서 죽지 않는가만 본다.

사용: python tests/test_site.py onsite   (합친 스위트 test_site의 조각 — B131 ④)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.llm import gateway as _iso                              # noqa: E402
_iso.isolate()   # 시험은 셸 환경과 무관하게 격리 환경에서 돈다 (B111 ① · doctor와 같은 함수 · core의 다른 모듈보다 먼저)

from core.state import registry                                    # noqa: E402
from core import paths as _P               # 상태 자리는 한 모듈이 안다 (B78 1a)

allok = True
DT = "b71site"                       # 사내가 등록한 것처럼 세우는 doc_type
SAMPLE = ROOT / "tests" / "fixtures" / "raw" / "CP01.xlsx"
# **mock 자산의 이름** — 이 이름들이 사내 화면에 뜨면 그것이 결함이다.
MOCK_NAMES = ("cp", "pfmea", "ipqc", "ppt_process", "ppt_quality", "toc_report")


def show(label, ok, detail=""):
    global allok
    allok &= bool(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  — {detail}" if detail else ""))
    return bool(ok)


def names_in(text):
    """출력에 등장한 mock 자산 이름 — **낱말 경계**로 센다(`cp`가 `cpu`에 걸리지 않게)."""
    import re
    return sorted({n for n in MOCK_NAMES
                   if re.search(rf"(?<![A-Za-z0-9_]){n}(?![A-Za-z0-9_])", text)})


class Site:
    """사내 조건 — 빈 픽스처 폴더 + 등록 산출 넷. 끝나면 되돌린다."""

    def __enter__(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="b71site_"))
        # **상태 루트도 사내 조건이다**(B78 1b) — `USE_MOCK=0`은 `state_mock/`이
        # 아닌 자리를 쓴다. 등록 산출을 mock 루트에 세워 두면 이 스위트의
        # 하위 프로세스(실호출 모드)는 그것을 영영 보지 못한다.
        self.home = self.tmp / "home"
        self._env0 = {k: os.environ.get(k) for k in ("ONTO_HOME", "USE_MOCK")}
        os.environ["ONTO_HOME"] = str(self.home)
        os.environ["USE_MOCK"] = "0"
        _P.reset()
        # **층 자산도 상태 루트에 산다**(B79 ①) — 사내가 고쳐 승인 1회 하는 ②등록
        # 단이고, 코드 폴더에 두면 코드 교체가 사내 골격을 seed 판으로 되돌린다.
        shutil.copytree(_P.seed_layers(), _P.layers())
        self.ad = _P.adapters() / f"{DT}.py"
        self.sc = _P.schemas() / f"{DT}.json"
        self.rv = _P.review() / DT
        # 어댑터·스키마는 **참조 어댑터의 사본**이다(이름만 이 등록의 것) — 새로
        # 짜면 그 코드가 또 하나의 mock 자산이 된다.
        src = (ROOT / "tests" / "fixtures" / "adapters" / "cp.py").read_text(encoding="utf-8")
        _P.ensure(self.ad)
        self.ad.write_text(src.replace('"doc_type": "cp"', f'"doc_type": {DT!r}'),
                           encoding="utf-8")
        # 스키마 원본은 **내장(mock) 자리**에서 읽는다 — 등록 자리에는 없다(자리로 가른다).
        schema = json.loads(_P.fixture_schemas("cp.json").read_text(encoding="utf-8"))
        # **등재가 먼저다** — 스키마 파일이 먼저 있으면 그 실재가 곧 내장 등록이라
        # `register`가 이름 중복으로 막는다(그 규칙은 옳다 — D-149 ②).
        registry.register(DT, layer=schema.get("layer") or "process",
                          adapter=f"adapters/{DT}.py", schema=f"schemas/{DT}.json",
                          adapter_version="1.0", approved_by="사내검수자",
                          approved_at="2026-09-15T00:00:00+00:00")
        _P.ensure(self.sc).write_text(
            json.dumps({**schema, "doc_type": DT}, ensure_ascii=False, indent=2),
            encoding="utf-8")
        self.rv.mkdir(parents=True, exist_ok=True)
        (self.rv / "approval.json").write_text(
            json.dumps({"doc_type": DT, "approved_by": "사내검수자"},
                       ensure_ascii=False), encoding="utf-8")
        return self

    def __exit__(self, *a):
        registry.unregister(DT)
        for p in (self.ad, self.sc):
            p.unlink(missing_ok=True)
        shutil.rmtree(self.rv, ignore_errors=True)
        shutil.rmtree(self.tmp, ignore_errors=True)
        for k, v in self._env0.items():          # 환경과 자리를 되돌린다
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        _P.reset()

    def env(self, keep_fixtures=False):
        """사내 조건의 환경 — 실호출 모드 · 픽스처 없음 · 설정 없음.

        `keep_fixtures`는 **레포를 통째로 이식한 모습**이다(픽스처 폴더가 디스크에
        같이 온다 — 사내 실측이 그 상태였다). 그때도 `USE_MOCK=0`이면 섞이지
        않아야 한다: 가르는 것은 **폴더의 부재가 아니라 모드**다.
        """
        e = dict(os.environ, USE_MOCK="0",
                 ONTO_CONFIG=str(self.tmp / "_no_such_llm.json"))
        if keep_fixtures:
            e.pop("ONTO_FIXTURES", None)
        else:
            e["ONTO_FIXTURES"] = str(self.tmp)
        for k in ("LLM_GATEWAY_URL", "CHAT_MODEL", "EMBED_MODEL", "LLM_API_KEY"):
            e.pop(k, None)
        return e

    def run(self, *args, py=None, keep_fixtures=False):
        cmd = ([sys.executable, "-c", py] if py else
               [sys.executable, str(ROOT / "run.py"), *args])
        return subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT),
                              env=self.env(keep_fixtures), stdin=subprocess.DEVNULL)


# ── B71 ① 추출 힌트도 mock 자산이다 ─────────────────────────────────────
#
# `core/build/extract.py`가 힌트(`tests/fixtures/extract_hints/<doc_id>.json`)를 모드와
# 무관하게 먼저 봤다. 사내 `doc_id`가 픽스처 이름과 겹치는 날 **실호출 결과가
# 조용히 mock 힌트로 바뀐다** — B70과 같은 병이고, 조용한 쪽이 더 나쁘다.
print("■ B71 ① — 추출 힌트는 USE_MOCK=1에서만")

HINT_DOC = "B71HINT"
from core.state import fixtures as _FXR                   # noqa: E402 — 픽스처 뿌리(회귀는 스위트마다 사본 — B133)
_hint = _FXR.EXTRACT_HINTS / f"{HINT_DOC}.json"
_probe = (
    "import json,sys; sys.path.insert(0,'.')\n"
    "from core.build import extract as EX\n"
    "from core.state.bootstrap import load_config\n"
    "from core.build.entry import _vocab\n"
    f"EX.invalidate({HINT_DOC!r})\n"
    "cfg = load_config('process')\n"
    "env = {'doc_id': %r, 'doc_type': 'ppt_process', 'payload_kind': 'prose',\n"
    "       'chunks': [{'source_locator': 'C1', 'text': '노칭의 세척 노즐 압력',\n"
    "                   'section': 's1', 'meta': {}}]}\n"
    "out, _made = EX.extract(env, cfg, {'C1': 'cid1'}, _vocab(cfg))\n"
    f"EX.invalidate({HINT_DOC!r})\n"
    "print('OUT', json.dumps(out['candidates'][0], ensure_ascii=False))"
) % HINT_DOC


def _probe_run(env=None):
    r = subprocess.run([sys.executable, "-c", _probe], capture_output=True, text=True,
                       cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL)
    ln = next((l[4:] for l in r.stdout.splitlines() if l.startswith("OUT ")), None)
    return (json.loads(ln) if ln else {}), r


_hint.parent.mkdir(parents=True, exist_ok=True)
_hint.write_text(json.dumps({"C1": {"entities": [{"surface": "세척 노즐 압력",
                                                  "category": "Property"}],
                                    "relations": [], "attach": []}},
                            ensure_ascii=False), encoding="utf-8")
try:
    with Site() as _s1:
        _live, _r1 = _probe_run(_s1.env(keep_fixtures=True))
    _mock, _r2 = _probe_run()
    show("① USE_MOCK=1이면 힌트를 쓴다 (지금과 같다 — 회귀가 이 세계에서 돈다)",
         [e.get("surface") for e in _mock.get("entities") or []] == ["세척 노즐 압력"],
         str(_mock)[:90] or _r2.stderr[-160:])
    show("① USE_MOCK=0이면 힌트 파일이 있어도 쓰지 않는다 — 실호출 경로로 간다",
         not (_live.get("entities") or [])
         and "NotConfigured" in str(_live.get("failed")),
         str(_live.get("failed"))[:110] or _r1.stderr[-160:])
finally:
    _hint.unlink(missing_ok=True)


print("\n■ B71 ② — 사내 조건(USE_MOCK=0 · 픽스처 없음 · 등록 산출만)")

with Site() as site:
    _pf = site.run("platform", "doctypes")
    show("② platform doctypes — 목록이 등록부뿐이다 (mock 자산 이름 0)",
         DT in _pf.stdout and not names_in(_pf.stdout),
         f"섞인 이름 {names_in(_pf.stdout)} · rc={_pf.returncode}")

    _sc = site.run("scan", str(SAMPLE))
    show("② scan — 대조 목록이 등록부 어댑터뿐이다",
         _sc.returncode == 0 and DT in _sc.stdout and not names_in(_sc.stdout),
         f"섞인 이름 {names_in(_sc.stdout)}")

    # **선택 근거는 값으로 본다** — 화면 문면을 세지 않는다.
    _sel = site.run(py=(
        "import json,sys; sys.path.insert(0,'.')\n"
        "from cli import ingest as I\n"
        f"s = I.select({str(SAMPLE)!r})\n"
        "print('SEL', json.dumps({'dt': s.get('doc_type'), 'st': s['status'],\n"
        "      'by': (s.get('basis') or {}).get('by')}, ensure_ascii=False))"))
    _j = json.loads(next((l[4:] for l in _sel.stdout.splitlines()
                          if l.startswith("SEL ")), "{}"))
    show("② 지정 없이 넣으면 **스캔이** 등록 doc_type을 고른다 (basis.by == scan)",
         _j.get("st") == "chosen" and _j.get("dt") == DT and _j.get("by") == "scan",
         str(_j) or _sel.stderr[-200:])

    _dry = site.run("ingest-file", str(SAMPLE), "--dry-run")
    show("② ingest-file --dry-run이 사내 조건에서 돈다 (LLM 0 · mock 이름 0)",
         _dry.returncode == 0 and DT in _dry.stdout and not names_in(_dry.stdout),
         f"섞인 이름 {names_in(_dry.stdout)} · rc={_dry.returncode}")

    _ls = site.run("register", "list")
    show("② register list — 등록 1건 (내장은 목록에 없다)",
         DT in _ls.stdout and not names_in(_ls.stdout),
         f"섞인 이름 {names_in(_ls.stdout)}")

    _dr = site.run(py=("import sys; sys.path.insert(0,'.')\n"
                       "import doctor; sys.exit(doctor.main(['--env']))"))
    show("② doctor 환경 점검이 이 조건에서 완주한다 (전체는 재귀라 돌리지 않는다)",
         _dr.returncode == 0 and not names_in(_dr.stdout), f"rc={_dr.returncode}")

    # ── 등록부 결손 — 실물 하나를 지운다(이식에서 빠진 그 상태) ──────────
    _src = site.ad.read_text(encoding="utf-8")
    site.ad.unlink()
    _miss = site.run("scan", str(SAMPLE))
    show("② 등록부 결손은 **상태 거부**다 — 이름과 다음 줄이 문면에 있다",
         _miss.returncode != 0
         and DT in (_miss.stdout + _miss.stderr)
         and "--revise" in (_miss.stdout + _miss.stderr),
         (_miss.stdout + _miss.stderr).strip().splitlines()[-3:-2])
    site.ad.write_text(_src, encoding="utf-8")

    # ── 픽스처가 **디스크에 있는** 조건 — 레포를 통째로 이식한 모습 ─────
    _keep = site.run("scan", str(SAMPLE), keep_fixtures=True)
    show("② 픽스처가 디스크에 있어도 USE_MOCK=0이면 섞이지 않는다 (이식의 실제 모습)",
         _keep.returncode == 0 and DT in _keep.stdout and not names_in(_keep.stdout),
         f"섞인 이름 {names_in(_keep.stdout)}")

    # ── 변이 — 기본 소재지의 mock 가드를 빼면 붉어진다 ────────────────
    # 변이는 **사본 모듈**로 한다(레포 소스를 고치지 않는다 — 병렬 회귀의 다른 스위트가 `cli/scan.py`를 읽는다 · B133):
    # 가드를 뺀 사본을 그 하위 실행에서만 `cli.scan`으로 끼워 `run.py scan`을 그대로 돈다
    _orig = (ROOT / "cli" / "scan.py").read_text(encoding="utf-8")
    _mut = _orig.replace("(ADAPTER_DIRS if gateway.use_mock() else [])", "ADAPTER_DIRS")
    assert _mut != _orig, "가드 문면이 바뀌었다 — 변이 시험이 대상을 못 찾는다"
    _mp = Path(tempfile.mkdtemp(prefix="b71mut_")) / "scan.py"
    _mp.write_text(_mut, encoding="utf-8")
    _prog = ("import importlib.util, runpy, sys\n"
             f"sys.path.insert(0, {str(ROOT)!r})\n"
             f"spec = importlib.util.spec_from_file_location('cli.scan', {str(_mp)!r})\n"
             "m = importlib.util.module_from_spec(spec)\nsys.modules['cli.scan'] = m\nspec.loader.exec_module(m)\n"
             "import cli\ncli.scan = m\n"
             f"sys.argv = ['run.py', 'scan', {str(SAMPLE)!r}]\n"
             f"runpy.run_path({str(ROOT / 'run.py')!r}, run_name='__main__')\n")
    try:
        _bad = site.run(py=_prog, keep_fixtures=True)
    finally:
        shutil.rmtree(_mp.parent, ignore_errors=True)
    show("② 변이 — 기본 소재지의 mock 가드를 빼면 mock 자산이 화면에 돌아온다",
         bool(names_in(_bad.stdout)), f"섞인 이름 {names_in(_bad.stdout)}")
    show("② 되돌리면 다시 0이다",
         not names_in(site.run("scan", str(SAMPLE), keep_fixtures=True).stdout))

# ── B79 ① 층 자산 관문 — 상태 루트에 층만 없는 자리 ─────────────────────
print("\n■ B79 ① — 층 자산 관문")
_nol = Path(tempfile.mkdtemp(prefix="b79nolayer_"))
try:
    (_nol / "registry").mkdir(parents=True)
    (_nol / "registry" / "doc_types.json").write_text("{}", encoding="utf-8")
    _e2 = dict(os.environ, USE_MOCK="0", ONTO_HOME=str(_nol))
    _e2.pop("ONTO_CONFIG", None)
    _r3 = subprocess.run([sys.executable, str(ROOT / "run.py"), "bootstrap"],
                         capture_output=True, text=True, cwd=str(ROOT), env=_e2,
                         stdin=subprocess.DEVNULL)
    _t3 = _r3.stdout + _r3.stderr
    show("① 층 자산이 없으면 상태 거부다 — 조용히 레포 seed로 떨어지지 않는다",
         _r3.returncode != 0 and str(_nol / "layers") in _t3
         and "지금 잰 것" in _t3 and "근거" in _t3 and "cp -r" in _t3,
         _t3.strip().splitlines()[:1])
    (_nol / "layers" / "process").mkdir(parents=True)
    (_nol / "layers" / "process" / "config.json").write_text("{}", encoding="utf-8")
    (_nol / "layers" / "process" / "skeleton.json").write_text(
        '{"seed_format": "3.2", "TREE": {"사내공정": []}}', encoding="utf-8")
    _r4 = subprocess.run([sys.executable, str(ROOT / "run.py"), "bootstrap"],
                         capture_output=True, text=True, cwd=str(ROOT), env=_e2,
                         stdin=subprocess.DEVNULL)
    # 층이 서면 **층 자산 관문**은 열린다 — 다음 멈춤은 공통 config 초안(B90 ①)이지 층 거부가 아니다.
    _t4 = _r4.stdout + _r4.stderr
    show("① 층이 서면 관문은 열린다 (거부가 상시가 아니다)",
         "층 자산 먼저" not in _t4
         and (_r4.returncode == 0 or "층 공통 config가 없다" in _t4),
         _t4.strip().splitlines()[-1:])
finally:
    shutil.rmtree(_nol, ignore_errors=True)

print("\n" + "=" * 62)
print("전체 결과:", "PASS — 사내 조건 충족" if allok else "FAIL")
sys.exit(0 if allok else 1)
