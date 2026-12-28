# -*- coding: utf-8 -*-
"""LLM 질문을 파일로 받아 두고, 답 파일이 생기면 돌려주는 로컬 서버(표준 라이브러리만).

LLM 게이트웨이가 없는 자리에서 mock 대신 쓴다 — 쓰는 법은 `docs/가이드/클로드코드_문서파싱.md`.

  python tools/answer_box.py <상자 폴더> [포트=8765]
  질문: <상자>/<번호>.ask.json   {"messages": …, "schema": …}
  그림: <상자>/<번호>_<순서>.<확장자>   질문 안의 그림은 파일로 빼고 그 자리에 경로를 적는다
  답:   <상자>/<번호>.ans.json   schema에 맞는 JSON 하나 — 클로드 코드가 질문을 읽고 직접 쓴다
답은 임시 이름으로 쓴 뒤 이름을 바꾼다(쓰다 만 파일을 읽지 않게).
"""
import base64
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BOX = os.path.abspath(sys.argv[1])
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8765
os.makedirs(BOX, exist_ok=True)
LOCK = threading.Lock()
N = max([int(f[:4]) for f in os.listdir(BOX) if f[:4].isdigit()] or [0])


def images_out(messages, base):
    n = 0
    for m in messages:
        for p in m["content"] if isinstance(m["content"], list) else []:
            url = (p.get("image_url") or {}).get("url", "")
            if url.startswith("data:"):
                head, data = url.split(",", 1)
                n += 1
                path = "%s_%d.%s" % (base, n, head.split("/")[1].split(";")[0])
                with open(path, "wb") as f:
                    f.write(base64.b64decode(data))
                p["image_url"]["url"] = path


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        global N
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
        if not self.path.endswith("/chat/completions"):
            self.send_error(404, "chat only")
            return
        with LOCK:
            N += 1
            base = os.path.join(BOX, "%04d" % N)
        schema = ((body.get("response_format") or {}).get("json_schema") or {}).get("schema")
        images_out(body["messages"], base)
        with open(base + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"messages": body["messages"], "schema": schema}, f, ensure_ascii=False, indent=1)
        os.replace(base + ".tmp", base + ".ask.json")
        print("질문", base + ".ask.json", flush=True)
        while not os.path.exists(base + ".ans.json"):
            time.sleep(0.5)
        with open(base + ".ans.json", encoding="utf-8") as f:
            text = f.read()
        out = json.dumps({"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text}}]},
                         ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
