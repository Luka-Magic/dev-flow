#!/usr/bin/env python3
"""board: dev-flow の進み具合を 1 画面で見るサーバー(127.0.0.1 限定、既定ポート 8792)。HTTP の入口。

画面は記録を読んで表にし、ユーザーの操作を記録に書くだけ。セッションに話しかけるのは配達係(courier.py)だけ。

GET  /               … 画面(board.html。毎回読む)
GET  /api/board      … 全プロジェクトの表(compose.compose の結果。今日完了していない完了した行の history は短くする)
GET  /api/history?project=&topic= … 1 行の短くする前の history
POST /api/send       … {"project", "topic", "text"} その題材のセッションへの指示を記録に書く
POST /api/approve    … {"project", "topic", "draft_id", "merge"?, "route"?(issue 案の進め方)} PR 案・issue 案の承認を記録に書く(hub へ届く)
POST /api/revise     … {"project", "topic", "draft_id", "text"} 案の「直して」を記録に書く(その行のセッションへ届く)
POST /api/answer     … {"project", "topic", "ask_id", "choice"?, "text"?} 確認・詰まったへの答えを記録に書く
POST /api/slots      … {"project", "max", "team"(省くと dev)} その班の同時に動かす子の数を設定と記録に書く(hub へ届く)
POST /api/start      … {"project", "kind": "hub"} hub を始める(子を始めるのは hub だけ)
GET  /grill/<path>   … grill-visual(BOARD_GRILL_URL)への中継。質問票の HTML・画像など
POST /submit、GET/POST /api/chat … 質問票の JS が叩く入口。そのまま grill-visual へ中継する

POST は JSON だけを受け、Origin が同じ出所のものだけ通す。Host は 127.0.0.1 / localhost と
設定の allowed_hosts だけ(よその名前を向けた DNS の付け替えで読まれないように)。

環境変数: BOARD_PORT(既定 8792)、BOARD_ROOT(記録の置き場所)、BOARD_GRILL_URL(既定 http://127.0.0.1:8787)、
  BOARD_CONFIG(設定ファイル)、BOARD_SESSIONS_DIR、BOARD_DIAGRAMS_DIR(実装前の説明の置き場所)、
  BOARD_TRANSCRIPTS_DIR(セッションの発言の置き場所)、BOARD_ALLOWED_HOSTS(カンマ区切り)、
  BOARD_REDELIVER=0(自動の送りを切る)、BOARD_NO_TMUX / BOARD_NO_COURIER(配達を切る。demo.sh 用)、
  BOARD_GH_FIXTURE(GitHub の見本。demo.sh 用)
"""
from __future__ import annotations

import base64
import binascii
import functools
import http.client
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import about
import actions
import bugs
import compose
import courier
import hub
import launch
import permit_api
import records
import routes
import short_history
import slots
import teams
import start
import ui_inject
from board_app import DEFAULT_GRILL_URL, App, app_inputs

BIND = "127.0.0.1"
DEFAULT_PORT = 8792
HERE = Path(__file__).resolve().parent
PAGE = HERE / "board.html"
BUG_SCRIPT = HERE / "bug.js"
MAX_BODY_BYTES = 1_000_000
MAX_B64_IMAGE = -(-bugs.MAX_IMAGE_BYTES * 4 // 3) + 64  # 1 枚の base64(data URL の頭を含む)の上限
# バグ報告は画像を base64 で載せる(bugs.MAX_IMAGES 枚 × 上限 + 本文と包み)
MAX_BUG_BODY_BYTES = bugs.MAX_IMAGES * MAX_B64_IMAGE + bugs.MAX_TEXT * 4 + 64_000
BUG_SLOTS = threading.BoundedSemaphore(2)  # 大きな本文を同時に抱えるのは 2 件まで(メモリを使い切らないように)
LOOPBACK_NAMES = frozenset({"127.0.0.1", "localhost", "[::1]"})
GRILL_PREFIX = "/grill/"
GRILL_PASSTHROUGH = ("/submit", "/api/chat")  # 質問票の JS が絶対パスで叩くもの
PROXY_TIMEOUT = 30


class HttpError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def host_name(value: str) -> str:
    """Host ヘッダから名前の部分(ポートを除く)。"""
    value = value.strip().lower()
    if value.startswith("["):
        return value.split("]", 1)[0] + "]"
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


class Handler(BaseHTTPRequestHandler):
    timeout = 30
    server_version = "board"

    def __init__(self, *args, app: App, **kwargs):
        self.app = app
        super().__init__(*args, **kwargs)

    # ---------------------------------------------------------------- 応答

    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, doc: dict, status: int = 200) -> None:
        body = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json({"ok": False, "error": message}, status)

    # ---------------------------------------------------------------- 検査

    def _check_host(self) -> None:
        name = host_name(self.headers.get("Host", ""))
        if name not in LOOPBACK_NAMES and name not in self.app.allowed_hosts:
            raise HttpError(403, "この名前では開けない(設定の allowed_hosts に足す)")

    def _check_post(self, allow_empty: bool = False) -> None:
        """書き込みの要求: 本文は JSON だけ(allow_empty なら本文なしも可)、Origin は同じ出所だけ。"""
        ctype = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        empty = (self.headers.get("Content-Length") or "0").strip() == "0"
        if ctype != "application/json" and not (allow_empty and empty):
            raise HttpError(415, "JSON だけを受け付ける")
        origin = self.headers.get("Origin")
        if not origin or urlsplit(origin).netloc.lower() != self.headers.get("Host", "").strip().lower():
            raise HttpError(403, "同じ出所からの要求だけを受け付ける")

    def _read_body(self, limit: int = MAX_BODY_BYTES) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError as exc:
            raise HttpError(400, "Content-Length が数でない") from exc
        if not 0 <= length <= limit:
            raise HttpError(413, "本文が大きすぎる")
        return self.rfile.read(length) if length else b""

    def _read_json(self, limit: int = MAX_BODY_BYTES) -> dict:
        try:
            doc = json.loads(self._read_body(limit) or b"null")
        except ValueError as exc:
            raise HttpError(400, "JSON として読めない") from exc
        if not isinstance(doc, dict):
            raise HttpError(400, "本文は JSON のオブジェクト")
        return doc

    # ---------------------------------------------------------------- 入口

    def _dispatch(self, routes: dict) -> None:
        path = self.path.split("?", 1)[0]
        try:
            self._check_host()
            if self.headers.get("Transfer-Encoding"):  # 本文は Content-Length で受ける(chunked は読まない)
                raise HttpError(400, "Transfer-Encoding は受け付けない")
            ui_comments = self._is_ui_comments(path)
            if self.command in ("POST", "PATCH", "DELETE"):
                self._check_post(allow_empty=ui_comments)  # ui-comments は本文なしの POST・DELETE を使う
            handler = routes.get(path)
            if handler is None and ui_comments:
                handler = self._proxy_ui_comments
            elif handler is None and (path.startswith(GRILL_PREFIX) or path in GRILL_PASSTHROUGH):
                handler = self._proxy_grill
            if handler is None:
                raise HttpError(404, "見つからない")
            handler()
        except HttpError as exc:
            self._error(exc.status, exc.message)
        except ValueError as exc:  # 入力の問題(キーの規則違反など)
            self._error(400, str(exc))
        except Exception as exc:
            self.log_error("%s %s: %s: %s", self.command, path, type(exc).__name__, exc)
            self._error(500, "サーバーの中で失敗した")

    def do_GET(self) -> None:
        self._dispatch({"/": self._page, "/index.html": self._page, "/api/board": self._board,
                        "/bug.js": self._bug_script, "/api/bugs": self._bugs,
                        "/api/history": self._history})

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_POST(self) -> None:
        self._dispatch({"/api/send": self._post_send, "/api/approve": self._post_approve,
                        "/api/revise": self._post_revise, "/api/start": self._post_start,
                        "/api/answer": self._post_answer, "/api/slots": self._post_slots,
                        "/api/about": self._post_about, "/api/compact": self._post_compact,
                        "/api/tab": self._post_tab, "/api/stop": self._post_stop,
                        "/api/tab-order": self._post_tab_order, "/api/bug": self._post_bug,
                        "/api/permit": self._post_permit})

    def do_PATCH(self) -> None:
        self._dispatch({})  # ui-comments の中継だけ

    def do_DELETE(self) -> None:
        self._dispatch({})

    # ---------------------------------------------------------------- 画面と表

    def _page(self) -> None:
        try:
            body = PAGE.read_bytes()
        except OSError as exc:
            raise HttpError(500, "board.html が無い") from exc
        if self.app.ui_comments_port is not None:  # 差し込むのは board の画面だけ(中継する質問票には入れない)
            body = ui_inject.inject_before_body_end(body, ui_inject.tag(ui_inject.PROJECT))
        self._send(200, body, "text/html; charset=utf-8")

    def _bug_script(self) -> None:
        try:
            body = BUG_SCRIPT.read_bytes()
        except OSError as exc:
            raise HttpError(500, "bug.js が無い") from exc
        self._send(200, body, "text/javascript; charset=utf-8")

    def _bugs(self) -> None:
        self._json({"ok": True, **bugs.listing(self.app.root)})

    def _post_bug(self) -> None:
        """dev-flow へのバグ報告。画像は base64(data URL でもよい)。残して、dev-flow の hub へ届ける。"""
        if not BUG_SLOTS.acquire(blocking=False):
            raise HttpError(429, "ほかの報告を受けている。少し待って送り直してください")
        try:
            self._take_bug()
        finally:
            BUG_SLOTS.release()

    def _take_bug(self) -> None:
        doc = self._read_json(MAX_BUG_BODY_BYTES)
        raw = doc.get("images") or []
        if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
            raise HttpError(400, "images は文字列(base64)の並び")
        if len(raw) > bugs.MAX_IMAGES:
            raise HttpError(400, f"画像は {bugs.MAX_IMAGES} 枚まで")
        if any(len(x) > MAX_B64_IMAGE for x in raw):  # 読み解く前に大きさで断る
            raise HttpError(400, f"画像が大きすぎる(1 枚 {bugs.MAX_IMAGE_BYTES // (1024 * 1024)} MB まで)")
        try:
            images = [base64.b64decode(x.split(",", 1)[1] if x.startswith("data:") else x, validate=True) for x in raw]
        except (binascii.Error, IndexError) as exc:
            raise HttpError(400, "画像を base64 として読めない") from exc
        project = doc.get("project")
        source = {"via": "board", "project": records.check_key(project, "プロジェクト名") if project else None}
        report = bugs.report(self.app.root, doc.get("text"), images, source)
        self._written({"ok": True, "id": report["id"], "images": len(report["images"])})

    def _inputs(self) -> dict:
        return app_inputs(self.app)

    def _board(self) -> None:
        data = self._inputs()
        self._json(short_history.shorten(compose.compose(data), data))

    def _history(self) -> None:
        """1 行の短くする前の history(一覧で history_short の付いた行を開いたときに画面が読む)。"""
        query = parse_qs(urlsplit(self.path).query)
        project, topic = _keys({k: v[0] for k, v in query.items()})
        row = _find_row(compose.compose(self._inputs()), project, topic)
        if row is None:
            raise HttpError(404, "その行は無い")
        self._json({"history": row["history"]})

    # ---------------------------------------------------------------- 操作(記録に書いて、配達係を起こす)

    def _written(self, doc: dict) -> None:
        self.app.wake()
        self._json(doc)

    def _post_send(self) -> None:
        doc = self._read_json()
        project, topic = _keys(doc)
        text = doc.get("text")
        if not isinstance(text, str) or not text.strip():
            raise HttpError(400, "送る文が空")
        row = _find_row(compose.compose(self._inputs()), project, topic)
        if not (row or {}).get("can_send"):
            raise HttpError(409, "この題材のセッションが動いていない")
        if row.get("send_to") == "hub":  # hub が進めている題材: hub へ、題材を添えて送る
            entry = actions.instruct(self.app.root, project, hub.HUB_KEY, f"題材 {topic}「{row.get('title', '')}」について: {text}")
            self._written({"ok": True, "queued": entry["deliver_id"], "to": "hub"})
            return
        entry = actions.instruct(self.app.root, project, topic, text)
        self._written({"ok": True, "queued": entry["deliver_id"]})

    def _post_tab(self) -> None:
        """タブの表示(auto / show / hide)を設定ファイルに書く。"""
        doc = self._read_json()
        project = records.check_key(doc.get("project"), "プロジェクト名")
        try:
            value = about.write_visibility(self.app.root, project, doc.get("visibility"))
        except ValueError as exc:
            raise HttpError(400, str(exc)) from exc
        self._json({"ok": True, "visibility": value})

    def _tmux_row(self, project: str, topic: str, what: str) -> None:
        row = _find_row(compose.compose(self._inputs()), project, topic)
        session = (row or {}).get("session") or {}
        if not (row or {}).get("can_send") or not session.get("tmux"):
            raise HttpError(409, f"このセッションは board から{what}られない(動いていないか、tmux の窓が無い)")

    def _post_tab_order(self) -> None:
        """タブの並び(ドラッグで並べ替えた順)を設定に書く。"""
        try:
            order = about.write_order(self.app.root, self._read_json().get("order"))
        except ValueError as exc:
            raise HttpError(400, str(exc)) from exc
        self._json({"ok": True, "order": order})

    def _post_compact(self) -> None:
        """会話を縮める頼み。記録に書き、セッションの手が空いたら配達が窓に /compact を打つ。"""
        project, topic = _keys(self._read_json())
        self._tmux_row(project, topic, "縮め")
        entry = actions.compact(self.app.root, project, topic)
        self._written({"ok": True, "queued": entry["deliver_id"]})

    def _post_permit(self) -> None:
        """許可待ち・案内の枠に番号で答える(pixel-agents から)。守りは permit_api.py。"""
        doc = self._read_json()
        project, topic = _keys(doc)
        row = _find_row(compose.compose(self._inputs()), project, topic)
        status, out = permit_api.answer(self.app, row, doc, time.time())
        self._json(out, status)

    def _post_stop(self) -> None:
        """hub を終える頼み。記録に書き、hub の手が空いたら配達が窓に /exit を打つ(会話は残る)。"""
        project = records.check_key(self._read_json().get("project"), "プロジェクト名")
        self._tmux_row(project, hub.HUB_KEY, "止め")
        entry = actions.stop(self.app.root, project, hub.HUB_KEY)
        self._written({"ok": True, "queued": entry["deliver_id"]})

    def _draft_id(self, doc: dict) -> str:
        draft_id = doc.get("draft_id")
        if not isinstance(draft_id, str) or not records.KEY_RE.fullmatch(draft_id):
            raise HttpError(400, "draft_id が正しくない")
        return draft_id

    def _post_approve(self) -> None:
        doc = self._read_json()
        project, topic = _keys(doc)
        draft_id = self._draft_id(doc)
        merge = doc.get("merge", False)
        if not isinstance(merge, bool):
            raise HttpError(400, "merge は true か false")
        route = doc.get("route")
        if route is not None and not routes.is_route(route):
            raise HttpError(400, "route は " + " / ".join(routes.ROUTES) + " のどれか")
        if not (self._inputs().get("projects", {}).get(project) or {}).get("hub"):
            raise HttpError(409, "hub の名前が分からないので、承認を届けられない")
        self._written(actions.approve(self.app.root, project, topic, draft_id, merge, route))

    def _post_revise(self) -> None:
        doc = self._read_json()
        project, topic = _keys(doc)
        draft_id = self._draft_id(doc)
        text = doc.get("text")
        if not isinstance(text, str) or not text.strip():
            raise HttpError(400, "直してほしい点が空")
        self._written(actions.revise(self.app.root, project, topic, draft_id, text))

    def _post_answer(self) -> None:
        doc = self._read_json()
        project, topic = _keys(doc)
        ask_id = records.check_key(doc.get("ask_id"), "確認の id")
        self._written(actions.answer(self.app.root, project, topic, ask_id, doc.get("choice"), doc.get("text")))

    def _post_slots(self) -> None:
        """同時に動かす子の数: 設定ファイルに書き(parallel.sh が読む)、記録に残す(hub へは配達係が届ける)。"""
        doc = self._read_json()
        project = records.check_key(doc.get("project"), "プロジェクト名")
        data = self._inputs()
        view = hub.slots_view(data.get("projects", {}).get(project) or {}, None, 0,
                              data.get("slots_default", {}).get(project))
        if view is None:
            raise HttpError(409, "並列運用の設定(ラッパー)が無いプロジェクト")
        team = teams.check_team(doc["team"]) if "team" in doc else teams.FALLBACK
        count = slots.check(doc.get("max"), view["limit"])
        self._written(actions.set_slots(self.app.root, project, count, hub.HUB_KEY, team))

    def _post_about(self) -> None:
        """プロジェクトの概要(説明とリンク)を設定ファイルに書く。セッションには何も送らない。"""
        doc = self._read_json()
        project = records.check_key(doc.get("project"), "プロジェクト名")
        try:
            saved = about.write(self.app.root, project, {"text": doc.get("text", ""), "links": doc.get("links", [])})
        except ValueError as exc:
            raise HttpError(400, str(exc)) from exc
        self._json({"ok": True, "about": saved})

    def _post_start(self) -> None:
        """hub を始める(起動係)。子を始めるのは hub だけなので、ここでは受けない。"""
        doc = self._read_json()
        project = records.check_key(doc.get("project"), "プロジェクト名")
        if doc.get("kind") != "hub":
            raise HttpError(400, "kind は hub だけ(子を始めるのは hub)")
        data = self._inputs()
        conf = data.get("projects", {}).get(project)
        if conf is None:
            raise HttpError(404, "そのプロジェクトの設定が無い")
        try:
            self._json(launch.start_hub(self.app, project, conf, compose.compose(data)))
        except launch.Refused as exc:
            raise HttpError(exc.status, exc.message) from exc

    # ---------------------------------------------------------------- 質問票の中継

    def _proxy_grill(self) -> None:
        """grill-visual へそのまま渡す(/grill/<path> は /<path> に、/submit と /api/chat は同じパスに)。"""
        target = self.path[len(GRILL_PREFIX) - 1:] if self.path.startswith(GRILL_PREFIX) else self.path
        if self.command not in ("GET", "HEAD", "POST"):
            raise HttpError(405, "使えないメソッド")
        url = urlsplit(self.app.grill_url)
        self._relay(url.hostname or "127.0.0.1", url.port or 80, target, "質問票のサーバー(grill-visual)が動いていない")

    def _is_ui_comments(self, path: str) -> bool:
        return self.app.ui_comments_port is not None and ui_inject.is_path(path)  # 無効なら中継しない(404)

    def _proxy_ui_comments(self) -> None:
        """ui-comments の専用サーバーへ渡す。Host は 127.0.0.1、Origin は渡さない
        (出所の確かめは board が済ませた。tailnet の名前ごしでも専用サーバーに断られないように)。"""
        is_overlay = self.path.split("?", 1)[0] == ui_inject.OVERLAY
        if is_overlay and self.command not in ("GET", "HEAD"):
            raise HttpError(405, "使えないメソッド")
        target = "/overlay.js" if is_overlay else self.path
        self._relay("127.0.0.1", self.app.ui_comments_port, target, "ui-comments の専用サーバーが動いていない")

    def _relay(self, host: str, port: int, target: str, down_message: str) -> None:
        if ".." in target.split("?", 1)[0].split("/"):
            raise HttpError(400, "パスに .. は使えない")
        body = self._read_body() if self.command in ("POST", "PATCH", "DELETE") else None
        headers = {"Content-Type": self.headers.get("Content-Type") or "application/json"} if body else {}
        conn = http.client.HTTPConnection(host, port, timeout=PROXY_TIMEOUT)
        try:
            conn.request(self.command, target, body=body if body else None, headers=headers)
            res = conn.getresponse()
            data = res.read()
        except OSError as exc:
            raise HttpError(502, down_message) from exc
        finally:
            conn.close()
        self._send(res.status, data, res.getheader("Content-Type", "application/octet-stream"))

    def log_message(self, *args) -> None:
        pass  # アクセスログは残さない(常駐で大きくしない)

    def log_error(self, fmt: str, *args) -> None:
        print(f"[{time.strftime('%Y-%m-%dT%H:%M:%S')}] {fmt % args}", file=sys.stderr, flush=True)


def _keys(doc: dict) -> tuple[str, str]:
    project = records.check_key(doc.get("project"), "プロジェクト名")
    topic = records.check_key(doc.get("topic"), "題材")
    return project, topic


def _find_row(board: dict, project: str, topic: str) -> dict | None:
    for tab in board.get("tabs", []):
        hub_row = (tab.get("hub") or {}).get("row")
        if hub_row and hub_row["project"] == project and hub_row["topic"] == topic:
            return hub_row
        for row in tab["rows"]:
            if row["project"] == project and row["topic"] == topic:
                return row
    return None


def _transcripts_dir(conf: dict) -> Path | None:
    """セッションの発言(transcript)の置き場所: BOARD_TRANSCRIPTS_DIR → 設定の transcripts_dir → 既定(collect が決める)。"""
    value = os.environ.get("BOARD_TRANSCRIPTS_DIR") or conf.get("transcripts_dir")
    return Path(value).expanduser() if isinstance(value, str) and value else None


def _diagrams_dir(conf: dict) -> Path | None:
    """実装前の説明の置き場所: BOARD_DIAGRAMS_DIR → 設定の diagrams_dir → 既定(collect が決める)。"""
    value = os.environ.get("BOARD_DIAGRAMS_DIR") or conf.get("diagrams_dir")
    return Path(value).expanduser() if isinstance(value, str) and value else None


def make_server(app: App, port: int) -> ThreadingHTTPServer:
    """127.0.0.1 だけで待ち受ける。port=0 で空きポート(テスト用)。"""
    return ThreadingHTTPServer((BIND, port), functools.partial(Handler, app=app))


def main() -> None:
    import collect
    import config
    from deliver import Courier, TmuxSender, resolve_model

    root = records.resolve_root()
    conf = config.load_config()
    grill_url = os.environ.get("BOARD_GRILL_URL") or conf.get("grill_url") or DEFAULT_GRILL_URL
    hosts = conf.get("allowed_hosts") if isinstance(conf.get("allowed_hosts"), list) else []
    env_hosts = [h for h in os.environ.get("BOARD_ALLOWED_HOSTS", "").split(",") if h.strip()]
    # BOARD_NO_TMUX / BOARD_NO_COURIER: 配達を切る(demo.sh が付ける。見本から実物へ送らないため)
    tmux = None if os.environ.get("BOARD_NO_TMUX") else TmuxSender()
    app = App(
        root=root,
        collector=collect.Collector(root, grill_url, pane_reader=tmux.pane_text if tmux else None,
                                    diagrams_dir=_diagrams_dir(conf), transcripts_dir=_transcripts_dir(conf)),
        courier=None if os.environ.get("BOARD_NO_COURIER") else Courier(model=resolve_model(None, conf)),
        tmux=tmux,
        grill_url=grill_url,
        allowed_hosts=frozenset(str(h).strip().lower() for h in [*hosts, *env_hosts]),
    )
    if os.environ.get("BOARD_DEMO_LAUNCH") == "1":  # 見本: 実物を起動しない偽物(demo.sh が付ける)
        from demo_launcher import DemoCourier, DemoLauncher

        app.launcher = DemoLauncher(app.collector.sessions_dir, config.discover_projects(conf))
        app.courier, app.tmux = DemoCourier(root), None  # 見本の配達は偽物(実物のセッションへは送らない)
    else:
        app.launcher = start.TmuxLauncher()
    app.auto_send, interval, app.redeliver_wait = courier.settings(dict(os.environ), conf)
    app.idle_wait = courier.idle_wait(dict(os.environ), conf)
    if "--redeliver-dry-run" in sys.argv[1:] or "--courier-dry-run" in sys.argv[1:]:  # 送らずに出して終わる
        courier.print_plan(app)
        return
    port = int(os.environ.get("BOARD_PORT") or DEFAULT_PORT)
    watcher = courier.Watcher(lambda: courier.tick(app), interval,
                              on_error=lambda exc: print(f"board: 配達係が失敗した: {type(exc).__name__}: {exc}",
                                                         file=sys.stderr, flush=True))
    app.wake = watcher.wake
    watcher.start()
    if os.environ.get("BOARD_UI_COMMENTS") == "1":  # ui-comments を差し込む(serve.sh / demo.sh が専用サーバーも起こす)
        app.ui_comments_port = ui_inject.port(os.environ.get("BOARD_UI_COMMENTS_PORT"), port)
    make_server(app, port).serve_forever()


if __name__ == "__main__":
    main()
