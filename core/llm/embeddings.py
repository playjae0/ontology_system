# -*- coding: utf-8 -*-
"""칸 0.4 — 임베딩 — `embed(text) -> vector` (문서 7 §7.6-B-1 게이트웨이 2파일).

USE_MOCK=1의 대체는 **sha256 해시 → 정규화 벡터**다(§7.1 대체 표). 결정성이
우선이라 그렇게 정한다 — mock의 목적은 메커니즘 검증 한정이고(§7.5-1) 가짜
데이터의 유사도 점수는 가짜 확신이다.

**판정용 임베딩은 저장하지 않는다**(§7.2 — 재계산 파생물). 청크 인덱스는
재생성 캐시이므로 여기서 캐시 파일을 만들지 않는다.

설정 접근은 `core/llm/gateway.py`로 수렴한다 — 이 파일은 게이트웨이 주소·인증을 직접
읽지 않는다.
"""
from __future__ import annotations

import hashlib
import math
import time
from pathlib import Path

from core.llm import gateway

DIM = 64            # mock 벡터 차원. 실호출 갈래의 차원은 모델이 정한다.
#: 임베딩 입력 한도(글자) — 게이트웨이 · mock의 한 글 상한(사내 손잡이 `embed_max_chars` · 창작 기본값 — 사내가 모델 한도로 정한다 ·
#: 로컬은 그 모델의 최대 토큰이 한도다 · B153 ③)
MAX_CHARS = 4000

_LOG = gateway.log.get(__name__)

#: 닫힌 2종 — `gateway`(API) · `local`(디스크의 모델 폴더). 다른 값은 명시적 실패다.
BACKENDS = ("gateway", "local")

#: 로컬 모델은 **프로세스당 한 번** 로드한다 — `(경로, 모델)`.
#: 매 호출 로드하면 판정 하나에 수 초가 붙는다(`paths.home()`과 같은 규율).
_LOCAL = (None, None)

#: 마지막 실행의 계측 — **화면이 비용을 숫자로 보이게** (B80 ③ 개정).
#: GPU를 요구하지 않는다(CPU 자동) — 대신 「CPU로 돌고 있고 얼마 걸린다」를 말한다.
STATS = {"backend": None, "device": None, "load_s": None, "encode_ms": None,
         "dim": None}


def _mock_vector(text, dim=DIM):
    """sha256을 늘려 dim 바이트를 뽑고 단위 벡터로 정규화한다 — **결정적**이다."""
    buf = b""
    seed = (text or "").encode("utf-8")
    i = 0
    while len(buf) < dim:
        buf += hashlib.sha256(seed + i.to_bytes(2, "big")).digest()
        i += 1
    vals = [(b - 127.5) / 127.5 for b in buf[:dim]]
    norm = math.sqrt(sum(v * v for v in vals)) or 1.0
    return [v / norm for v in vals]


def model_dir(raw):
    """`EMBED_MODEL`을 **폴더 경로**로 읽는다 — `~`·상대 허용(`paths`와 같은 규칙)."""
    return Path(str(raw)).expanduser().resolve()


def _local_model(raw):
    """로컬 임베딩 모델 — **지연 import · 프로세스당 1회 로드** (B80 ③).

    `sentence_transformers`는 **선택 의존**이다(`parser/reader.py`의 `openpyxl`과 같은
    결): 함수 안에서 import하므로 `USE_MOCK=1` 경로는 이 패키지를 건드리지 않고,
    코어 필수 외부 의존 0이 유지된다.

    없는 것은 **조용히 넘기지 않는다** — 패키지가 없거나 폴더가 없으면 명시적
    실패다. `CANDIDATE_NARROW=auto`의 겹침 폴백은 **`EMBED_MODEL` 미설정**일 때의
    길이고(B75 ①), 설정해 놓고 못 부르는 것은 실패다.
    """
    global _LOCAL
    path = model_dir(raw)
    if _LOCAL[0] == path and _LOCAL[1] is not None:
        return _LOCAL[1]
    if not path.is_dir():
        reason = (f"EMBED_BACKEND=local인데 모델 폴더가 없다: {path} — "
                  f"EMBED_MODEL에 로컬 모델 폴더 경로를 적는다"
                  f"(게이트웨이 API를 쓰려면 EMBED_BACKEND=gateway)")
        gateway.log.explicit_fail(_LOG, "core.llm[embed]", reason)
        raise gateway.NotConfigured(reason)
    try:
        from sentence_transformers import SentenceTransformer   # 선택 의존 · 지연 import
    except ImportError as e:
        reason = ("EMBED_BACKEND=local인데 sentence-transformers가 없다 — "
                  "pip install sentence-transformers · "
                  "또는 EMBED_BACKEND=gateway")
        gateway.log.explicit_fail(_LOG, "core.llm[embed]", reason)
        raise gateway.NotConfigured(reason) from e
    t0 = time.perf_counter()
    model = SentenceTransformer(str(path))
    STATS["load_s"] = round(time.perf_counter() - t0, 2)
    # **장치는 모델이 정한다** — 스텁·구판이 이 속성을 안 가질 수 있어 물어만 본다.
    STATS["device"] = str(getattr(model, "device", "?"))
    _LOCAL = (path, model)
    _LOG.info("로컬 임베딩 모델 로드 — %s · %s · %.2fs (프로세스당 1회)",
              path, STATS["device"], STATS["load_s"])
    return model


def _local():
    return not gateway.use_mock() and (gateway.config().get("embed_backend") or "gateway") == "local"


def limit():
    """**입력 한도 한 자리**(B153 ③) — `{n, unit, from, note, tok}`: 로컬 = 그 모델의 최대 토큰(`max_seq_length` · 그 토크나이저로
    센다 — 특수 토큰 몫 포함) · 게이트웨이 · mock = 손잡이 `embed_max_chars`(글자) · 로컬 토크나이저를 못 부르면 글자로 재고
    `note`가 그 사실을 말한다."""
    from core import paths            # noqa: F401 — 자리 소유자가 먼저(knobs → paths → knobs 순환을 피한다)
    from core.state import knobs
    chars = {"n": knobs.get("embed_max_chars"), "unit": "자", "from": "손잡이", "note": None, "tok": None}
    if not _local():
        return chars
    try:
        model = _local_model(gateway.require("embed", need=("embed_model",))["embed_model"])
    except gateway.NotConfigured:
        model = None
    n, tok = int(getattr(model, "max_seq_length", 0) or 0), getattr(model, "tokenizer", None)
    if n and callable(tok):
        return {"n": n, "unit": "토큰", "from": "모델", "note": None, "tok": tok}
    return dict(chars, note="로컬 토크나이저를 못 불러 글자로 쟀다")


#: 토큰 수 기억(프로세스 안 · 글 해시 — 같은 글을 두 번 세지 않는다)
_LEN = {}


def measure(text, lim=None):
    """그 한도의 단위로 잰 길이 — 토큰(로컬 · 특수 토큰 포함) 또는 글자."""
    lim = lim or limit()
    t = text or ""
    if lim["tok"] is None:
        return len(t)
    k = (id(lim["tok"]), hashlib.sha256(t.encode("utf-8")).hexdigest()[:16])
    if k not in _LEN:
        _LEN[k] = len(lim["tok"](t, add_special_tokens=True, truncation=False, verbose=False)["input_ids"])
    return _LEN[k]


def fit(text, lim=None):
    """**한도 안으로** — `(글, 원래 길이, 잘랐나)`. 넘으면 **앞을 지키고 꼬리를 자른다**(머리 — 맥락 칸 — 가 앞에 있다) · 결정적 ·
    모델의 조용한 자름 · 게이트웨이의 길이 실패 대신 같은 규칙 · 보이는 결과(B153 ③)."""
    lim = lim or limit()
    t = text or ""
    n = measure(t, lim)
    if n <= lim["n"]:
        return t, n, False
    if lim["tok"] is None:
        return t[:lim["n"]], n, True
    lo, hi = 0, len(t)                              # 한도 안의 가장 긴 앞 — 이분 탐색
    while lo < hi:
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if measure(t[:mid], lim) <= lim["n"] else (lo, mid - 1)
    return t[:lo], n, True


def embed(text):
    """텍스트 하나를 벡터로. **갈래가 셋이어도 반환 계약은 하나다** — `list[float]`.

    소비부는 어느 쪽인지 몰라야 한다(§7.6-B-3). 그래야 mock 회귀가 실 연결에도
    유효하다 — 차원이 다른 것은 계약 위반이 아니다(모델이 정한다), 형태가 다른
    것이 위반이다. **갈래가 갈리는 자리는 이 함수 하나다**(B80 ③). 입력은 한도 안으로 맞춘 뒤 넣는다(`fit` — B153 ③).
    """
    text = fit(text)[0]
    if gateway.use_mock():
        gateway.mock("embed", f"sha256 → {DIM}차 정규화 벡터")
        return _mock_vector(text)

    backend = gateway.config().get("embed_backend") or "gateway"
    if backend not in BACKENDS:
        reason = (f"EMBED_BACKEND가 닫힌 2종 밖이다: {backend!r} — "
                  f"{' | '.join(BACKENDS)}")
        gateway.log.explicit_fail(_LOG, "core.llm[embed]", reason)
        raise gateway.NotConfigured(reason)
    if backend == "local":
        cfg = gateway.require("embed", need=("embed_model",))
        model = _local_model(cfg["embed_model"])
        t0 = time.perf_counter()
        vec = model.encode(text, normalize_embeddings=True)
        out = [float(x) for x in vec]
        STATS.update(backend="local", encode_ms=round((time.perf_counter() - t0) * 1000),
                     dim=len(out))
        return out

    cfg = gateway.require("embed", need=("embed_url", "embed_model"))
    t0 = time.perf_counter()
    raw = gateway._post(f"{cfg['embed_url']}/embeddings",
                    {"model": cfg["embed_model"], "input": text},
                    cfg["key"], cfg["timeout"])
    gateway._account("embed", raw, quiet=True)       # 임베딩도 게이트웨이 사용량이다 — 끝 표의 갈래 「임베딩」 (B139 ⑤)
    out = raw["data"][0]["embedding"]
    if not (isinstance(out, list) and out and all(type(x) in (int, float) for x in out)) or STATS["backend"] == "gateway" and STATS["dim"] not in (None, len(out)):
        gateway.log.explicit_fail(_LOG, "core.llm[embed]", why := f"임베딩 — 벡터 꼴 어긋남: {type(out).__name__} {len(out) if isinstance(out, list) else ''}차(이 실행의 앞 벡터 {STATS['dim']}차)")
        raise RuntimeError(why)                         # 수 배열 · 한 실행 안에서 같은 차원(B258)
    STATS.update(backend="gateway", device=None, load_s=None,
                 encode_ms=round((time.perf_counter() - t0) * 1000), dim=len(out))
    return out


def embed_many(texts, batch=32):
    """텍스트 여럿 → 벡터 여럿(순서 그대로 · 반환 계약은 `embed`와 같다 — `list[list[float]]`) (B114 ④).

    **로컬 모델만 묶음으로** 부른다(`encode(목록, batch_size)` — 한 번에 여러 개를 넣으면 호출마다 드는 몫이 준다) ·
    mock · 게이트웨이는 한 요청에 글 하나(`embed`)를 동시 N개로(B247 ⑤) — 게이트웨이가 목록 입력을 받는지는 모른다."""
    texts = list(texts)
    if not texts:
        return []
    if not _local():                                # 게이트웨이 · mock — 한 요청에 글 하나 그대로 · 동시 N개(B247 ⑤ — mock은 차례대로)
        from core.llm import fanout
        out = fanout.run(embed, texts)
        bad = next((x for x in out if isinstance(x, BaseException)), None) or (RuntimeError(f"임베딩 — 벡터 꼴 어긋남: 한 묶음 안 차원 {sorted({len(v) for v in out})}") if len({len(v) for v in out}) > 1 else None)
        if bad is not None:
            raise bad
        return out
    lim = limit()
    texts = [fit(t, lim)[0] for t in texts]
    cfg = gateway.require("embed", need=("embed_model",))
    model = _local_model(cfg["embed_model"])
    t0 = time.perf_counter()
    vecs = model.encode(texts, batch_size=max(1, int(batch)), normalize_embeddings=True)
    out = [[float(x) for x in v] for v in vecs]
    STATS.update(backend="local", encode_ms=round((time.perf_counter() - t0) * 1000 / len(out)),
                 dim=len(out[0]) if out else None)
    return out


def backend_id():
    """벡터의 **판** — 갈래 · 모델이 바뀌면 다른 공간이다(차원도 다르다). 질의 벡터 캐시가 이것으로 통째 무효를 가른다(B104 ③)."""
    if gateway.use_mock():
        return f"mock-sha256-{DIM}"
    cfg = gateway.config()
    return f"{cfg.get('embed_backend') or 'gateway'}:{cfg.get('embed_model')}"


def cost_line():
    """마지막 임베딩 1회의 **비용 한 조각** — `llm-check` ⑥이 낸다 (B80 ③ 개정).

    로컬 갈래는 GPU가 없어도 CPU로 돈다 — 그 사실과 값이 화면에 있어야 사람이
    「느린가 · 이대로 쓸 수 있나」를 판단한다(요구하는 것이 아니라 보이는 것이다).
    """
    s = STATS
    if s.get("backend") != "local":
        return f"{s.get('dim')}차 벡터" if s.get("dim") else ""
    return (f"{s.get('dim')}차 · {s.get('device')} · 로드 {s.get('load_s')}s · "
            f"인코딩 {s.get('encode_ms')}ms")


def cosine(a, b):
    """코사인 유사도 — 둘 다 단위 벡터가 아닐 수 있으므로 크기로 나눈다."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)
