"""セッションがいま何をしているかを、会話記録(transcript)から読む(読むだけ)。

読むもの:
  last_at   … 最後に何かを書いた時刻(サブエージェントに任せている間は、その記録の更新時刻も見る)
  turn_at   … いまの作業を始めた時刻(ユーザーの文か、別のセッションからの文を受けた時刻)
  doing     … 結果がまだ返っていない道具(いま待っているもの)。無ければ None
  doing_tool… その道具の名前(AskUserQuestion なら、ターミナルで答えを待っている)
  received  … 別のセッションから届いた文(届いた時刻 at と、読んだ時刻 read_at)。board が送った文の行方を見るのに使う
  test      … 最後に走らせたテストの合図 {state: running|passed|failed, at: ISO 8601}。無ければ None。
              Bash のコマンドがテストのコマンド(is_test_command)なら running、結果が返れば passed、
              失敗(is_error)で返れば failed。裏で走らせたものは、終わりの知らせ(task-notification)の
              completed / failed で決める(知らせが来るまで running)。止められたら None

届いた文の記録は 3 通り: 届いたとき queue-operation(enqueue)、手を止めていれば user(origin.kind=peer)で読む、
作業中なら区切りで attachment(queued_command)として読む。tmux で打ち込んだ文は、ふつうのユーザーの文になる。
"""
from __future__ import annotations

import json
import re
import threading
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

import transcripts

TAIL_BYTES = 1024 * 1024   # 届いた文を 1 時間ほど遡れるように、発言より広く読む
KEEP_RECEIVED = 20
BODY_KEY = 60              # 送った文と届いた文を見比べる長さ(頭から)
TAIL_KEY = 30              # 同じく末尾から
WRAP_RE = re.compile(r"<cross-session-message[^>]*>\n?(.*?)\n?</cross-session-message>", re.DOTALL)
MARKERS = ('"compact_boundary"', '"queue-operation"', '"peer"', '"queued_command"', '"type":"user"', '"type":"assistant"',
           '"type": "user"', '"type": "assistant"')
SUBAGENT_TOOLS = ("Agent", "Task")
# テストのコマンド: コマンドの頭(改行・&& ; | の後も)に来る、テストを走らせる道具。パス付き(.venv/bin/pytest)も拾う
_WRAP = r"(?:uvx|uv\s+run|poetry\s+run|pdm\s+run|python3?\s+-m|npx|pnpm\s+exec|bunx)\s+(?:-(?!-with\b)\S+\s+)*"
TEST_RE = re.compile(
    r"(?:^|[\n;&|(])\s*(?:\w+=\S*\s+)*(?:timeout\s+\S+\s+)?(?:" + _WRAP + r")*(?:\S*/)?(?:"
    r"(?:pytest|vitest|jest|playwright\s+test|unittest|tox|nox)"
    r"|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test(?:[:-]\S*)?|node\s+--test|(?:go|cargo|deno)\s+test|make\s+test(?:-\S*)?"
    r")(?=\s|$|[;&|)])")
NOT_RUN_RE = re.compile(r"\s--(?:version|help|collect-only|co|list|listTests)\b|\s-h\b")  # 走らせない呼び方
# 終了コードが 0 でも(| tail・|| true など)落ちたと分かる出力
FAIL_RE = re.compile(r"\b\d+ (?:failed|failing)\b|^FAILED |^FAIL |^not ok |^# fail [1-9]|^ERRORS?\b|"
                     r"^test result: FAILED|^--- FAIL", re.MULTILINE)
NOTICE_RE = re.compile(r"<task-notification>.*?<tool-use-id>([^<]+)</tool-use-id>.*?<status>([a-z_]+)</status>", re.DOTALL)
INTERRUPTED = ("Request interrupted by user", "doesn't want to proceed", "user doesn't want")


def body_of(text: str) -> str:
    """セッション間の文の包みを外した本文。"""
    m = WRAP_RE.search(text)
    return (m.group(1) if m else text).strip()


def match_key(text: str) -> str:
    """見比べる鍵: 空白をそろえた文の、頭 BODY_KEY 文字・長さ・末尾 TAIL_KEY 文字(頭が同じ別の文と取り違えない)。"""
    flat = " ".join(str(text).split())
    return f"{flat[:BODY_KEY]}|{len(flat)}|{flat[-TAIL_KEY:]}"


def is_test_command(command: str) -> bool:
    """テストを走らせるコマンドか(pytest・node --test・npm test など)。引用符の中の語は見ない。"""
    bare = re.sub(r"'[^']*'|\"[^\"]*\"", "''", command)
    return bool(TEST_RE.search(bare)) and not NOT_RUN_RE.search(bare)


def _result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, list):
        return "\n".join(str(b.get("text", "")) for b in content if isinstance(b, dict))
    return content if isinstance(content, str) else ""


def test_outcome(block: dict) -> str | None:
    """テストの結果: failed / passed。止められたなら None。"""
    text = _result_text(block)
    if any(m in text for m in INTERRUPTED):
        return None
    return "failed" if block.get("is_error") or FAIL_RE.search(text) else "passed"


def _iso(at: float | None) -> str | None:
    return datetime.fromtimestamp(at, timezone.utc).isoformat() if at is not None else None


def describe(name: str, args: object) -> str:
    """道具の呼び出しを、画面に出す短い言葉に。"""
    a = args if isinstance(args, dict) else {}

    def pick(*keys: str) -> str:
        return next((str(a[k]) for k in keys if isinstance(a.get(k), str) and a[k].strip()), "")

    if name in SUBAGENT_TOOLS:
        what = pick("description")
        return f"サブエージェントに任せている: {what}" if what else "サブエージェントに任せている"
    if name == "AskUserQuestion":
        return "ターミナルで質問への答えを待っている"
    if name == "Bash":
        what = pick("description") or pick("command")[:60]
        return f"コマンド: {what}" if what else "コマンドを実行中"
    if name in ("Read", "Edit", "Write"):
        return f"{name}: {Path(pick('file_path')).name}" if pick("file_path") else name
    what = pick("description", "pattern", "query", "skill")
    return f"{name}: {what[:60]}" if what else name


def _blocks(doc: dict) -> list[dict]:
    msg = doc.get("message") if isinstance(doc.get("message"), dict) else {}
    content = msg.get("content")
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _prompt_text(doc: dict) -> str:
    """ユーザーが打った文(画像付きも)。道具の結果・メタ・< で始まるシステムの差し込みは空。"""
    if doc.get("isMeta"):
        return ""
    msg = doc.get("message") if isinstance(doc.get("message"), dict) else {}
    content = msg.get("content")
    if isinstance(content, str):
        text = content
    elif isinstance(content, list) and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        text = "\n".join(str(b.get("text", "")) for b in content if isinstance(b, dict) and b.get("type") == "text")
    else:
        return ""
    text = text.strip()
    return "" if text.startswith("<") else text


class _State:
    def __init__(self) -> None:
        self.last_at: float | None = None
        self.turn_at: float | None = None
        self.open: OrderedDict[str, tuple[str, str]] = OrderedDict()
        self.received: list[dict] = []
        self.test: dict | None = None
        self.compact_at: float | None = None  # 最後に会話を縮め終えた時刻(compact_boundary)
        self.test_id: str | None = None  # 最後のテストの呼び出し(結果を待っているもの。裏で走らせたものは None)
        self.bg_id: str | None = None    # 裏で走らせた最後のテストの呼び出し(終わりの知らせを待つ)

    def notified(self, text: str, at: float | None) -> None:
        """裏で走らせたテストの終わりの知らせ: completed なら passed、failed なら failed、ほか(killed など)は消す。"""
        for tid, status in NOTICE_RE.findall(text):
            if tid.strip() == self.bg_id:
                state = {"completed": "passed", "failed": "failed"}.get(status)
                self.test = {"state": state, "at": _iso(at or self.last_at)} if state else None
                self.bg_id = None

    def arrived(self, body: str, at: float | None) -> None:
        self.received.append({"key": match_key(body), "at": at, "read_at": None})

    def read(self, body: str, at: float | None) -> None:
        key = match_key(body)
        hit = next((r for r in self.received if r["key"] == key and r["read_at"] is None), None)
        if hit is None:
            self.received.append({"key": key, "at": at, "read_at": at})
        else:
            hit["read_at"] = at

    def user(self, doc: dict, at: float | None) -> None:
        origin = doc.get("origin") if isinstance(doc.get("origin"), dict) else {}
        if origin.get("kind") == "peer":
            self.read(str(origin.get("body") or ""), at)
            self.turn_at = at if not self.open else self.turn_at
            return
        content = (doc.get("message") or {}).get("content") if isinstance(doc.get("message"), dict) else None
        if self.bg_id and isinstance(content, str):
            self.notified(content, at)
        for b in _blocks(doc):
            if self.bg_id and b.get("type") == "text":
                self.notified(str(b.get("text", "")), at)
            if b.get("type") == "tool_result":
                tid = str(b.get("tool_use_id"))
                self.open.pop(tid, None)
                if tid == self.test_id:
                    state = test_outcome(b)
                    self.test = {"state": state, "at": _iso(at or self.last_at)} if state else None
                    self.test_id = None
        text = _prompt_text(doc)
        if text:
            self.turn_at = at
            self.open.clear()
            if self.test_id:  # 結果を待つ間に止められた
                self.test, self.test_id = None, None
            if text.startswith("board:"):  # tmux で打ち込んだ board の文
                self.read(text, at)

    def assistant(self, doc: dict, at: float | None) -> None:
        for b in _blocks(doc):
            if b.get("type") == "tool_use" and b.get("id"):
                self.open[str(b["id"])] = (str(b.get("name") or ""), describe(str(b.get("name") or ""), b.get("input")))
                self.tested(b, at)

    def tested(self, block: dict, at: float | None) -> None:
        args = block.get("input") if isinstance(block.get("input"), dict) else {}
        command = args.get("command")
        if block.get("name") != "Bash" or not isinstance(command, str) or not is_test_command(command):
            return
        self.test = {"state": "running", "at": _iso(at or self.last_at)}
        background = bool(args.get("run_in_background"))
        self.test_id = None if background else str(block["id"])
        self.bg_id = str(block["id"]) if background else None


def parse(lines: list[str]) -> dict:
    st = _State()
    for raw in lines:
        if not any(m in raw for m in MARKERS):
            continue
        try:
            doc = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(doc, dict) or doc.get("isSidechain"):
            continue
        kind, at = doc.get("type"), transcripts._epoch(doc.get("timestamp"))
        if kind == "system" and doc.get("subtype") == "compact_boundary":
            st.compact_at = at or st.compact_at
            continue
        if kind == "queue-operation":
            if doc.get("operation") == "enqueue" and isinstance(doc.get("content"), str) and st.bg_id:
                st.notified(doc["content"], at)
            if doc.get("operation") == "enqueue" and isinstance(doc.get("content"), str):
                st.arrived(body_of(doc["content"]), at)
            continue
        if kind == "attachment":
            att = doc.get("attachment") if isinstance(doc.get("attachment"), dict) else {}
            if att.get("type") == "queued_command" and isinstance(att.get("prompt"), str):
                st.read(body_of(att["prompt"]), at)
                st.last_at = at or st.last_at
            continue
        if kind == "user":
            st.user(doc, at)
        elif kind == "assistant":
            st.assistant(doc, at)
        else:
            continue
        st.last_at = at or st.last_at
    opened = list(st.open.values())  # 並べて呼んだ道具は、サブエージェントを先に出す(動いているかの見方が違うので)
    tool, doing = next((o for o in reversed(opened) if o[0] in SUBAGENT_TOOLS), opened[-1] if opened else (None, None))
    return {"last_at": st.last_at, "turn_at": st.turn_at, "doing": doing, "doing_tool": tool,
            "received": st.received[-KEEP_RECEIVED:], "test": st.test if st.test and st.test["at"] else None,
            "compact": {"state": "done", "at": _iso(st.compact_at)} if st.compact_at is not None else None,
            "open_calls": list(st.open)}  # まだ結果の無い道具の呼び出しの id(許可待ちの印 permit_id に混ぜる)  # 時刻の分からない合図は出さない


def _subagent_stamp(path: Path) -> float | None:
    """サブエージェントの記録の、いちばん新しい更新時刻(任せている間も、動いているかが分かる)。"""
    folder = path.with_suffix("") / "subagents"
    try:
        return max((p.stat().st_mtime for p in folder.glob("*.jsonl")), default=None)
    except OSError:
        return None


class Cache:
    """読んだ結果を、ファイルの大きさと更新時刻が変わるまで覚える。覚えるのは新しく使った LIMIT 件まで。"""

    LIMIT = 256

    def __init__(self, base: Path):
        self.base = base
        self._lock = threading.Lock()
        self._seen: OrderedDict[Path, tuple[tuple[int, int], dict]] = OrderedDict()

    def get(self, cwd: str, session_id: str) -> dict | None:
        path = transcripts.path_for(self.base, cwd, session_id)
        if path is None:
            return None
        try:
            st = path.stat()
            stamp = (st.st_size, st.st_mtime_ns)
            with self._lock:
                hit = self._seen.get(path)
            got = hit[1] if hit and hit[0] == stamp else parse(transcripts._tail_lines(path, TAIL_BYTES))
        except OSError:
            return None
        with self._lock:
            self._seen[path] = (stamp, got)
            self._seen.move_to_end(path)
            while len(self._seen) > self.LIMIT:
                self._seen.popitem(last=False)
        out = {**got, "received": [dict(r) for r in got["received"]],
               "test": dict(got["test"]) if got.get("test") else None,
               "compact": dict(got["compact"]) if got.get("compact") else None,
               "open_calls": list(got.get("open_calls") or [])}  # 覚えたものを呼び出し側に触らせない
        if got["doing_tool"] in SUBAGENT_TOOLS:
            sub = _subagent_stamp(path)
            if sub and (got["last_at"] is None or sub > got["last_at"]):
                out["last_at"] = sub
        return out
