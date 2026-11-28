#!/usr/bin/env python3
"""board: dev-flow の進み具合を 1 画面で見るサーバー(127.0.0.1 限定、既定ポート 8792)。

GET  /               … 画面(board.html。毎回読む)
GET  /api/board      … 全プロジェクトの表(compose.compose の結果)
POST /api/send       … {"project", "topic", "text"} その題材のセッションへ指示を送る(配達係 → tmux)
POST /api/approve    … {"project", "topic", "draft_id"} PR 案・issue 案を承認して中心へ知らせる
POST /api/answer     … {"project", "topic", "ask_id", "choice"?, "text"?} 確認(flow ask)に答え、質問した本人へ届ける
POST /api/slots      … {"project", "max"} 同時に動かす子の数を設定に書き、中心へ知らせる
POST /api/child-name … {"project", "issue"} 子の名前(slug)と種類を決めて、確認の文を返す(まだ始めない)
POST /api/start      … {"project", "kind": "hub"} か {"project", "kind": "child", "issue", "slug", "fix"} 中心・子を始める
GET  /grill/<path>   … grill-visual(BOARD_GRILL_URL)への中継。質問票の HTML・画像など
POST /submit、GET/POST /api/chat … 質問票の JS が叩く入口。そのまま grill-visual へ中継する

POST は JSON だけを受け、Origin が同じ出所のものだけ通す。Host は 127.0.0.1 / localhost と
設定の allowed_hosts だけ(よその名前を向けた DNS の付け替えで読まれないように)。

環境変数: BOARD_PORT(既定 8792)、BOARD_ROOT(記録の置き場所)、BOARD_GRILL_URL(既定 http://127.0.0.1:8787)、
  BOARD_CONFIG(設定ファイル)、BOARD_SESSIONS_DIR、BOARD_DIAGRAMS_DIR(実装前の説明の置き場所)、BOARD_ALLOWED_HOSTS(カンマ区切り)、
  BOARD_NO_TMUX / BOARD_NO_COURIER(配達を切る。demo.sh 用)、BOARD_GH_FIXTURE(GitHub の見本。demo.sh 用)
"""
from __future__ import annotations

import functools
import http.client
import json
import math
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import actions
import compose
import hub
import naming
import records
import redeliver
import sessions
import slots
import start
from deliver import deliver

BIND = "127.0.0.1"
DEFAULT_PORT = 8792
DEFAULT_GRILL_URL = "http://127.0.0.1:8787"
HERE = Path(__file__).resolve().parent
PAGE = HERE / "board.html"
MAX_BODY_BYTES = 1_000_000
LOOPBACK_NAMES = frozenset({"127.0.0.1", "localhost", "[::1]"})
GRILL_PREFIX = "/grill/"
GRILL_PASSTHROUGH = ("/submit", "/api/chat")  # 質問票の JS が絶対パスで叩くもの
PROXY_TIMEOUT = 30
PROPOSAL_SECONDS = 1800  # 確認に出した名前を覚えておく時間
RENAME_SECONDS = 30      # この間の押し直しは、前に決めた名前をそのまま返す(claude -p を増やさない)
UI_COMMENTS_OVERLAY = "/ui-comments/overlay.js"
UI_COMMENTS_API = "/api/threads"
UI_COMMENTS_PROJECT = os.environ.get("BOARD_UI_COMMENTS_PROJECT") or "devflow-board"
if not records.KEY_RE.fullmatch(UI_COMMENTS_PROJECT):  # HTML の属性に入るので、キーの規則に合うものだけ
    print(f"board: BOARD_UI_COMMENTS_PROJECT が規則に合わないので devflow-board を使う: {UI_COMMENTS_PROJECT!r}",
          file=sys.stderr)
    UI_COMMENTS_PROJECT = "devflow-board"
DEFAULT_UI_COMMENTS_PORT = 4321  # 4319 は RoomLab、4320 は grill-visual のお試し用が使う


@dataclass
class App:
    """サーバーが使う部品。テストでは集め役と配達を偽物に差し替える。"""
    root: Path
    collector: Any                  # .inputs() -> dict
    courier: Any = None             # deliver.Sender
    tmux: Any = None                # deliver.PaneSender
    grill_url: str = DEFAULT_GRILL_URL
    allowed_hosts: frozenset[str] = field(default_factory=frozenset)
    ui_comments_port: int | None = None  # ui-comments の専用サーバー。None なら差し込みも中継もしない
    launcher: Any = None            # start.TmuxLauncher(テストと見本では偽物)。None なら始められない
    starting: dict = field(default_factory=dict)  # {(project, "hub" | issue): 押した時刻}。二重に始めない
    namer: Any = None               # naming.SlugNamer(テストと見本では偽物)。None なら題から名前を決められない
    redeliver_wait: float = redeliver.WAIT  # 回答のあと、これだけ動かなければ届け直す(秒)
    redeliver_lock: threading.Lock = field(default_factory=threading.Lock)
    proposals: dict = field(default_factory=dict)  # {(project, issue): (slug, fix, 決めた時刻, 出所)}。確認に出した名前
    start_lock: threading.Lock = field(default_factory=threading.Lock)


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

    def _read_body(self) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError as exc:
            raise HttpError(400, "Content-Length が数でない") from exc
        if not 0 <= length <= MAX_BODY_BYTES:
            raise HttpError(413, "本文が大きすぎる")
        return self.rfile.read(length) if length else b""

    def _read_json(self) -> dict:
        try:
            doc = json.loads(self._read_body() or b"null")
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
        self._dispatch({"/": self._page, "/index.html": self._page, "/api/board": self._board})

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_POST(self) -> None:
        self._dispatch({"/api/send": self._post_send, "/api/approve": self._post_approve, "/api/start": self._post_start,
                        "/api/child-name": self._post_child_name, "/api/answer": self._post_answer,
                        "/api/slots": self._post_slots})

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
            body = inject_before_body_end(body, ui_comments_tag(UI_COMMENTS_PROJECT))
        self._send(200, body, "text/html; charset=utf-8")

    def _inputs(self) -> dict:
        return app_inputs(self.app)

    def _board(self) -> None:
        self._json(compose.compose(self._inputs()))

    # ---------------------------------------------------------------- 操作

    def _post_send(self) -> None:
        doc = self._read_json()
        project, topic = _keys(doc)
        text = doc.get("text")
        if not isinstance(text, str) or not text.strip():
            raise HttpError(400, "送る文が空")
        data = self._inputs()
        row = _find_row(compose.compose(data), project, topic)
        session = (row or {}).get("session")
        target = {"name": session.get("name"), "tmux": session.get("tmux")} if session else None
        result = actions.send_instruction(self.app.root, project, topic, target, text, self.app.courier, self.app.tmux)
        self._json({"ok": result["delivered"], **result})

    def _post_approve(self) -> None:
        doc = self._read_json()
        project, topic = _keys(doc)
        draft_id = doc.get("draft_id")
        if not isinstance(draft_id, str) or not records.KEY_RE.fullmatch(draft_id):
            raise HttpError(400, "draft_id が正しくない")
        merge = doc.get("merge", False)
        if not isinstance(merge, bool):
            raise HttpError(400, "merge は true か false")
        hub = _hub_target(self._inputs(), project)
        if hub is None or not hub.get("alive"):
            raise HttpError(409, "中心が動いていないので、承認を届けられない")
        result = actions.approve(self.app.root, project, topic, draft_id, hub, self.app.courier, self.app.tmux, merge)
        self._json(result)

    def _post_answer(self) -> None:
        doc = self._read_json()
        project, topic = _keys(doc)
        ask_id = records.check_key(doc.get("ask_id"), "確認の id")
        lines = records.read(self.app.root, project, topic)
        ask = actions.find_ask(lines, ask_id)
        if not any(x.get("kind") == "answer" and x.get("ask_id") == ask_id for x in lines):
            actions.answer_text(ask, doc.get("choice"), doc.get("text"))  # 宛先を探す前に、答えの形を検査する
        asker = _asker_target(self._inputs(), ask)
        result = actions.answer(self.app.root, project, topic, ask_id, doc.get("choice"), doc.get("text"), asker,
                                self.app.courier, self.app.tmux)
        self._json(result)

    def _post_slots(self) -> None:
        """同時に動かす子の数: 設定ファイルに書き(parallel.sh が読む)、記録に残し、中心がいれば 1 通知らせる。"""
        doc = self._read_json()
        project = records.check_key(doc.get("project"), "プロジェクト名")
        data = self._inputs()
        view = hub.slots_view(data.get("projects", {}).get(project) or {}, None, 0,
                              data.get("slots_default", {}).get(project))
        if view is None:
            raise HttpError(409, "並列運用の設定(ラッパー)が無いプロジェクト")
        count = slots.check(doc.get("max"), view["limit"])
        slots.write(self.app.root, project, count)
        records.append(self.app.root, project, hub.HUB_KEY, {"kind": "slots", "max": count, "by": "board"})
        target = _hub_target(data, project)
        notified = None
        if target and target.get("alive"):
            text = (f"board: {project} の同時に動かす子の数が {count} になった。空きがあれば、次の issue を選んで"
                    f"子を始めて(選んだ理由は flow report で 1 行)。減った分は、いまの子が終わるのを待つ")
            notified = deliver(target, text, self.app.courier, self.app.tmux).to_dict()
            records.append(self.app.root, project, hub.HUB_KEY, {"kind": "sent", "to": "hub", "text": text, **notified})
        self._json({"ok": True, "max": count, "notified": notified})

    # ---------------------------------------------------------------- 開始

    def _post_start(self) -> None:
        """中心か子を始める。判定は /api/board と同じ合成の結果で行い、起動するのは設定と自動検出で決まったものだけ。"""
        doc = self._read_json()
        project = records.check_key(doc.get("project"), "プロジェクト名")
        kind = doc.get("kind")
        if kind not in ("hub", "child"):
            raise HttpError(400, "kind は hub か child")
        if self.app.launcher is None:
            raise HttpError(409, "この board では起動できない")
        data = self._inputs()
        conf = data.get("projects", {}).get(project)
        if conf is None:
            raise HttpError(404, "そのプロジェクトの設定が無い")
        board = compose.compose(data)
        if kind == "hub":
            self._start_hub(project, conf, board)
        else:
            self._start_child(project, conf, board, doc)

    def _child_button(self, project: str, issue: int, board: dict) -> dict:
        row = _find_row(board, project, str(issue))
        button = (row or {}).get("child_start")
        if button is None:
            raise HttpError(409, "この行では子を始められない(セッションが動いているか、完了している)")
        if not button["enabled"]:
            raise HttpError(409, button["reason"] or "始められない")
        return {**button, "title": row["title"]}

    def _post_child_name(self) -> None:
        """「子を始める」を押したとき: 名前(既にある作業ツリー → issue の題から)と種類を決め、確認の文を返す。"""
        doc = self._read_json()
        project = records.check_key(doc.get("project"), "プロジェクト名")
        issue = start.check_issue(doc.get("issue"))
        if self.app.launcher is None:
            raise HttpError(409, "この board では起動できない")
        data = self._inputs()
        if project not in data.get("projects", {}):
            raise HttpError(404, "そのプロジェクトの設定が無い")
        button = self._child_button(project, issue, compose.compose(data))
        with self.app.start_lock:
            recent = self.app.proposals.get((project, issue))
        if recent and time.time() - recent[2] < RENAME_SECONDS and recent[1] == button["fix"] and not button["slug"]:
            slug, source = recent[0], recent[3]  # 押し直しはすぐには問い合わせ直さない
        elif button["slug"]:
            slug, source = button["slug"], "worktree"
        elif self.app.namer is None:
            raise HttpError(409, "名前を決める部品が無い")
        else:
            try:
                slug, source = self.app.namer.name(issue, button["title"])
            except naming.Busy as exc:
                raise HttpError(409, str(exc)) from exc
        arg = start.child_arg(issue, slug, button["fix"])
        with self.app.start_lock:
            self.app.proposals[(project, issue)] = (slug, button["fix"], time.time(), source)
        self._json({"ok": True, "slug": slug, "fix": button["fix"], "kind_label": button["kind_label"],
                    "source": source, "arg": arg, "confirm": hub.child_confirm(issue, slug, button["fix"])})

    def _claim(self, key: tuple) -> None:
        """押した直後の二重押しを断る(起動中の印を付ける)。"""
        ttl = hub.STARTING_SECONDS if key[1] == "hub" else start.CHILD_STARTING_SECONDS
        with self.app.start_lock:
            started = self.app.starting.get(key)
            if started is not None and time.time() - started < ttl:
                raise HttpError(409, "起動中")
            self.app.starting[key] = time.time()

    def _release(self, key: tuple) -> None:
        with self.app.start_lock:
            self.app.starting.pop(key, None)

    def _start_hub(self, project: str, conf: dict, board: dict) -> None:
        tab = next((t for t in board.get("tabs", []) if t.get("project") == project), None)
        view = (tab or {}).get("hub")
        if view is None or view["start"] is None:
            raise HttpError(409, "中心は動いている")
        if not view["start"]["enabled"]:
            raise HttpError(409, view["start"]["reason"] or "始められない")
        plan = start.hub_plan(project, conf)
        result = self._launch((project, "hub"), lambda: self.app.launcher.start_hub(plan))
        self._record(project, hub.HUB_KEY, "hub", result)
        self._json({**result, "attach": view["attach"]})

    def _start_child(self, project: str, conf: dict, board: dict, doc: dict) -> None:
        arg = start.child_arg(doc.get("issue"), doc.get("slug"), doc.get("fix"))  # 値の検査が先
        button = self._child_button(project, doc["issue"], board)
        if button["slug"] and doc["slug"] != button["slug"]:  # 同じ issue に 2 つ目の作業ツリーを作らない
            raise HttpError(409, f"#{doc['issue']} には作業ツリー {doc['issue']}-{button['slug']} がある。slug を {button['slug']} にする")
        if doc["fix"] != button["fix"]:
            raise HttpError(409, f"種類は issue から決まる({button['kind_label']})。もう一度「子を始める」を押す")
        if not button["slug"]:
            self._check_proposal(project, doc["issue"], doc["slug"])
        plan = start.child_plan(conf, doc["issue"], doc["slug"], doc["fix"])
        result = self._launch((project, doc["issue"]), lambda: self.app.launcher.start_child(plan))
        self._record(project, str(doc["issue"]), "child", result, arg)
        self._json(result)

    def _check_proposal(self, project: str, issue: int, slug: str) -> None:
        """作業ツリーが無いときは、確認に出した名前(/api/child-name で決めたもの)でだけ始める。"""
        with self.app.start_lock:
            proposal = self.app.proposals.get((project, issue))
        if proposal is None or time.time() - proposal[2] > PROPOSAL_SECONDS or proposal[0] != slug:
            raise HttpError(409, "名前が決まっていない。もう一度「子を始める」を押す")

    def _launch(self, key: tuple, run) -> dict:
        """起動中の印を付けて動かす。確かに終わって失敗したとき(上限で断られたなど)だけ印を外し、もう一度押せるようにする。
        途中で待つのをやめたとき(settled=False)は、何が作られたか分からないので印を残す。"""
        self._claim(key)
        try:
            result = run().to_dict()
        except Exception:
            self._release(key)
            raise
        if not result["ok"] and result.get("settled", True):
            self._release(key)
        return result

    def _record(self, project: str, topic: str, what: str, result: dict, arg: str | None = None) -> None:
        """記録に失敗しても、起動の結果は返す(起動は済んでいるので、押し直させない)。"""
        try:
            actions.record_start(self.app.root, project, topic, what, result, arg)
        except OSError as exc:
            self.log_error("開始の記録を書けない: %s", exc)
            result["record_error"] = "記録を書けなかった"

    # ---------------------------------------------------------------- 質問票の中継

    def _proxy_grill(self) -> None:
        """grill-visual へそのまま渡す(/grill/<path> は /<path> に、/submit と /api/chat は同じパスに)。"""
        target = self.path[len(GRILL_PREFIX) - 1:] if self.path.startswith(GRILL_PREFIX) else self.path
        if self.command not in ("GET", "HEAD", "POST"):
            raise HttpError(405, "使えないメソッド")
        url = urlsplit(self.app.grill_url)
        self._relay(url.hostname or "127.0.0.1", url.port or 80, target, "質問票のサーバー(grill-visual)が動いていない")

    def _is_ui_comments(self, path: str) -> bool:
        if self.app.ui_comments_port is None:
            return False  # 無効のときは中継しない(/api/threads は 404 になる)
        return path in (UI_COMMENTS_OVERLAY, UI_COMMENTS_API) or path.startswith(UI_COMMENTS_API + "/")

    def _proxy_ui_comments(self) -> None:
        """ui-comments の専用サーバーへ渡す。Host は 127.0.0.1、Origin は渡さない
        (出所の確かめは board が済ませた。tailnet の名前ごしでも専用サーバーに断られないように)。"""
        is_overlay = self.path.split("?", 1)[0] == UI_COMMENTS_OVERLAY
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


def ui_comments_port(raw: str | None, board_port: int) -> int:
    """専用サーバーのポート。数でない・範囲外・board 自身と同じなら起動をやめる(自分へ中継し続けないように)。"""
    try:
        value = int(raw) if raw else DEFAULT_UI_COMMENTS_PORT
    except ValueError:
        sys.exit(f"board: BOARD_UI_COMMENTS_PORT が数でない: {raw!r}")
    if not 1 <= value <= 65535 or value == board_port:
        sys.exit(f"board: BOARD_UI_COMMENTS_PORT が使えない値: {value}")
    return value


def ui_comments_tag(project: str) -> str:
    return f'<script src="{UI_COMMENTS_OVERLAY}" data-project="{project}" defer></script>\n'


def inject_before_body_end(html: bytes, snippet: str) -> bytes:
    """</body> の直前に snippet を入れる。</body> が無ければ末尾に足す。"""
    data = snippet.encode("utf-8")
    i = html.rfind(b"</body>")
    return html + data if i < 0 else html[:i] + data + html[i:]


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


def _asker_target(data: dict, ask: dict) -> dict | None:
    """確認を出したセッション: 記録のセッション ID と同じ生きているセッション。無ければ同じ作業フォルダのもの。"""
    live = compose.alive_sessions(data)
    if ask.get("session_id"):  # 本人が分かるときは本人だけ(同じフォルダの別のセッションへは送らない)
        found = next((s for s in live if s.get("sessionId") == ask["session_id"]), None)
    else:  # セッション ID の無い記録だけ、作業フォルダが 1 つに決まれば送る
        same = [s for s in live if ask.get("cwd") and s.get("cwd") == ask["cwd"]]
        found = same[0] if len(same) == 1 else None
    if found is None:
        return None
    return {"name": found.get("name") or "", "tmux": sessions.tmux_target(found.get("tmux"))}


def _hub_target(data: dict, project: str) -> dict | None:
    """中心のセッション(設定の hub の名前)。生きていれば tmux の宛先も添える。"""
    name = (data.get("projects", {}).get(project) or {}).get("hub")
    if not name:
        return None
    live = [s for s in data.get("sessions", []) if s.get("alive") and s.get("name") == name]
    pane = sessions.tmux_target(live[0].get("tmux")) if live else None
    return {"name": name, "tmux": pane, "alive": bool(live)}


def _diagrams_dir(conf: dict) -> Path | None:
    """実装前の説明の置き場所: BOARD_DIAGRAMS_DIR → 設定の diagrams_dir → 既定(collect が決める)。"""
    value = os.environ.get("BOARD_DIAGRAMS_DIR") or conf.get("diagrams_dir")
    return Path(value).expanduser() if isinstance(value, str) and value else None


def app_inputs(app: App) -> dict:
    with app.start_lock:
        starting = dict(app.starting)
    return {**app.collector.inputs(), "starting": starting, "redeliver_wait": app.redeliver_wait}


def redeliver_tick(app: App, dry_run: bool = False) -> list[dict]:
    """見張り 1 回。dry_run なら送らずに、送ることになるものを返す。"""
    with app.redeliver_lock:  # 見張りの重なり(遅い配達のあいだに次の回が来る)で二重に送らない
        data = app_inputs(app)
        if any(isinstance(d, dict) and d.get("loading") for d in data.get("gh", {}).values()):
            return []  # GitHub の一覧が読み終わるまで待つ(完了した行を完了と分かってから見る)
        board, now = compose.compose(data), data["now"]  # 集め役の現在時刻(見本・テストは固定の時刻)
        if dry_run:
            return redeliver.plan(board, now, app.redeliver_wait)
        return redeliver.run_once(
            board, now, app.redeliver_wait,
            send=lambda target, text: deliver(target, text, app.courier, app.tmux).to_dict(),
            record=lambda project, topic, entry: records.append(app.root, project, topic, entry))


def _number(value: object, default: float) -> float:
    try:
        n = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return n if math.isfinite(n) and n > 0 else default


def redeliver_settings(env: dict, conf: dict) -> tuple[bool, float, float]:
    """(見張るか, 間隔, 待つ時間)。BOARD_REDELIVER=0 か設定の redeliver: false で切る。環境変数 → 設定 → 既定。"""
    on = (str(env.get("BOARD_REDELIVER", "")).strip().lower() not in ("0", "false", "off", "no")
          and conf.get("redeliver", True) is not False)
    interval = max(redeliver.MIN_INTERVAL, _number(env.get("BOARD_REDELIVER_INTERVAL"),
                                                   _number(conf.get("redeliver_interval"), redeliver.INTERVAL)))
    wait = _number(env.get("BOARD_REDELIVER_WAIT"), _number(conf.get("redeliver_wait"), redeliver.WAIT))
    return on, interval, wait


def print_redeliver_plan(app: App, wait_for_github: float = 60.0) -> None:
    """dry-run: GitHub の一覧が読み終わるまで待ち(完了した行を除くため)、送ることになるものを 1 行ずつ出す。"""
    deadline = time.time() + wait_for_github
    while time.time() < deadline and any(isinstance(d, dict) and d.get("loading")
                                         for d in app_inputs(app).get("gh", {}).values()):
        time.sleep(1)
    planned = redeliver_tick(app, dry_run=True)
    print(f"見張りの dry-run: 待つ時間 {int(app.redeliver_wait)} 秒、送ることになるもの {len(planned)} 件")
    for a in planned:
        print(f"- {a['project']} {a['topic']} → {a['to']}({a['target'].get('name')}) [{a['key']}]: {a['text']}")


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
                                    diagrams_dir=_diagrams_dir(conf)),
        courier=None if os.environ.get("BOARD_NO_COURIER") else Courier(model=resolve_model(None, conf)),
        tmux=tmux,
        grill_url=grill_url,
        allowed_hosts=frozenset(str(h).strip().lower() for h in [*hosts, *env_hosts]),
    )
    if os.environ.get("BOARD_DEMO_LAUNCH") == "1":  # 見本: 実物を起動しない偽物(demo.sh が付ける)
        from demo_launcher import DemoCourier, DemoLauncher, DemoNamer

        app.launcher = DemoLauncher(app.collector.sessions_dir, config.discover_projects(conf))
        app.namer = DemoNamer()
        app.courier, app.tmux = DemoCourier(root), None  # 見本の配達は偽物(実物のセッションへは送らない)
    else:
        app.launcher = start.TmuxLauncher()
        app.namer = naming.SlugNamer(model=resolve_model(None, conf))  # 配達係と同じモデル
    watch, interval, app.redeliver_wait = redeliver_settings(dict(os.environ), conf)
    if "--redeliver-dry-run" in sys.argv[1:]:  # 送らずに、いま送ることになるものを出して終わる
        print_redeliver_plan(app)
        return
    port = int(os.environ.get("BOARD_PORT") or DEFAULT_PORT)
    if watch:
        redeliver.Watcher(lambda: redeliver_tick(app), interval,
                          on_error=lambda exc: print(f"board: 見張りが失敗した: {type(exc).__name__}: {exc}",
                                                     file=sys.stderr, flush=True)).start()
    if os.environ.get("BOARD_UI_COMMENTS") == "1":  # ui-comments を差し込む(serve.sh / demo.sh が専用サーバーも起こす)
        app.ui_comments_port = ui_comments_port(os.environ.get("BOARD_UI_COMMENTS_PORT"), port)
    make_server(app, port).serve_forever()


if __name__ == "__main__":
    main()
