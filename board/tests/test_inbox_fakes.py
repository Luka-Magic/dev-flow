"""#53 のテストで使う偽のタスクボード(空きポートの http.server)と付箋の見本。テストは入れない。"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

A = {"id": "A", "body": "秘密のメモ"}
B9 = {"id": "B", "body": "本文", "issue": 9}


class FakeTaskboard:
    """決めた返事を返し、受けた (パス, project) を hits に覚える。delay は返す前に待つ秒(終了時はすぐ解く)。"""

    def __init__(self):
        self.status, self.body, self.delay = 200, b'{"ok": true, "cards": []}', 0.0
        self.location: str | None = None
        self.hits: list[tuple[str, str | None]] = []
        self._release = threading.Event()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                # self.path は先頭の // が / に縮むので、届いたままのリクエスト行を読む
                path, _, query = self.requestline.split()[1].partition("?")
                fake.hits.append((path, parse_qs(query).get("project", [None])[0]))
                fake._release.wait(fake.delay)
                try:
                    self.send_response(fake.status)
                    if fake.location:
                        self.send_header("Location", fake.location)
                    self.send_header("Content-Length", str(len(fake.body)))
                    self.end_headers()
                    self.wfile.write(fake.body)
                except OSError:  # 相手が待ち切って閉じた
                    pass

            def log_message(self, *args):
                pass

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._httpd.server_address[1]}"

    def reply(self, status: int, body: object) -> None:
        """返事を決める(文字列はそのまま、ほかは JSON)。"""
        self.status = status
        self.body = (body if isinstance(body, str) else json.dumps(body)).encode("utf-8")

    def __enter__(self) -> FakeTaskboard:
        threading.Thread(target=self._httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        return self

    def __exit__(self, *exc) -> None:
        self._release.set()
        self._httpd.shutdown()
        self._httpd.server_close()
