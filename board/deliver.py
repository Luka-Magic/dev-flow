"""配達: 画面からの指示を、宛先のセッションへ届ける部品(差し替え可能)。

本命 … 配達係: `claude -p` の使い捨てセッションが ListAgents で宛先を探し、SendMessage で 1 回送る
予備 … tmux: 宛先の窓に文字を打ち込んで Enter を送る。確認の選択肢が出ている窓には送らない

どちらも外のプロセスを動かすので、テストでは偽物(同じ send を持つもの)を渡す。
"""
from __future__ import annotations

import os
import re
import subprocess
import unicodedata
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Protocol

from sessions import pane_state, valid_pane

MAX_TEXT = 2000
COURIER_TIMEOUT = 180
COURIER_TOOLS = "ListAgents,SendMessage"
DEFAULT_COURIER_MODEL = "sonnet"  # 既定のモデル(利用者の指定)。設定・環境変数で変えられる
BUSY_ERROR_TEXT = "配達係: ほかの配達の途中"  # 同時実行の上限で断った印(redeliver.BUSY_ERROR はこれを使う)
COURIER_PARALLEL = 2  # 同時に起動する配達係の上限(連打で claude -p が増えないように)
COURIER_PROMPT = """あなたは配達係です。次の 1 件を届けたら終わります。
1. ListAgents で、名前が「{name}」のセッションを探す。
2. 見つかったら、SendMessage でそのセッションに、下の本文をそのまま 1 回だけ送る。
3. ほかの操作(ファイルの読み書き、コマンドの実行、返事を待つこと)はしない。
本文:
-----
{text}
-----
最後の行に、送れたら DELIVERED、送れなければ FAILED: <理由> とだけ書く。"""

Runner = Callable[..., subprocess.CompletedProcess]


@dataclass(frozen=True)
class Result:
    delivered: bool
    via: str | None      # "courier" / "tmux" / None(届かなかった)
    error: str | None

    def to_dict(self) -> dict:
        return asdict(self)


class Sender(Protocol):
    def send(self, target: str, text: str) -> Result: ...


class PaneSender(Sender, Protocol):
    def pane_text(self, target: str) -> str: ...

    def pane_command(self, target: str) -> str: ...


# 窓で動いているのが Claude Code か(tmux の pane_current_command)。入れ方によって名前が版の番号になる
CLAUDE_COMMAND_RE = re.compile(r"claude|[0-9]+\.[0-9]+\.[0-9]+")


MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\[\]-]{0,79}")


def resolve_model(explicit: object = None, conf: dict | None = None) -> str:
    """配達係のモデル: 引数 → BOARD_COURIER_MODEL → 設定の courier_model → sonnet。
    名前の規則に合わない値(空白だけ、- で始まるなど)は飛ばす。"""
    for value in (explicit, os.environ.get("BOARD_COURIER_MODEL"), (conf or {}).get("courier_model")):
        if isinstance(value, str) and MODEL_RE.fullmatch(value.strip()):
            return value.strip()
    return DEFAULT_COURIER_MODEL


def clean_text(text: str) -> str:
    """1 行にして長さを抑える(改行は tmux では送信の Enter になってしまうため)。
    制御文字(ESC・Ctrl-C など)は外す(子の書いた文が hub の窓の端末を操作しないように)。"""
    kept = "".join(c if c.isspace() or unicodedata.category(c) != "Cc" else "" for c in str(text))
    line = " ".join(kept.split())
    if not line:
        raise ValueError("送る文が空")
    return line[:MAX_TEXT]


class Courier:
    """配達係。`claude -p` を 1 回起動して、宛先へ SendMessage させる。"""

    def __init__(self, runner: Runner = subprocess.run, claude: str | None = None, timeout: int = COURIER_TIMEOUT,
                 model: str | None = None):
        self.runner = runner
        self.claude = claude or os.environ.get("BOARD_CLAUDE", "claude")
        self.model = resolve_model(model)
        self.timeout = timeout
        self._slots = threading.BoundedSemaphore(COURIER_PARALLEL)

    def command(self, name: str, text: str) -> list[str]:
        prompt = COURIER_PROMPT.format(name=name, text=clean_text(text))
        # --tools で使える道具そのものを 2 つに絞る(本文に何が書かれていても、ほかの操作はできない)。
        return [self.claude, "-p", prompt, f"--model={self.model}", "--tools", COURIER_TOOLS,
                "--allowedTools", COURIER_TOOLS, "--strict-mcp-config"]

    def send(self, target: str, text: str) -> Result:
        if not self._slots.acquire(blocking=False):
            return Result(False, None, BUSY_ERROR_TEXT)
        try:
            res = self.runner(self.command(target, text), capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return Result(False, None, f"配達係を動かせない: {type(exc).__name__}")
        finally:
            self._slots.release()
        lines = [ln.strip() for ln in (res.stdout or "").splitlines() if ln.strip()]
        last = lines[-1] if lines else ""
        if res.returncode == 0 and last == "DELIVERED":
            return Result(True, "courier", None)
        reason = last.removeprefix("FAILED:").strip() if last.startswith("FAILED") else f"終了コード {res.returncode}"
        return Result(False, None, f"配達係: {reason[:200]}")


class TmuxSender:
    """tmux の窓へ文字を打ち込む。宛先は %ペイン。"""

    def __init__(self, runner: Runner = subprocess.run):
        self.runner = runner

    def pane_text(self, target: str) -> str:
        if not valid_pane(target):
            return ""
        try:
            res = self.runner(["tmux", "capture-pane", "-p", "-t", target], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return res.stdout if res.returncode == 0 else ""

    def pane_command(self, target: str) -> str:
        """窓で動いているコマンドの名前。読めなければ空。"""
        if not valid_pane(target):
            return ""
        try:
            res = self.runner(["tmux", "display-message", "-p", "-t", target, "#{pane_current_command}"],
                              capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return res.stdout.strip() if res.returncode == 0 else ""

    def send_choice(self, target: str, choice: int, enter: bool) -> Result:
        """確認の枠に番号を打つ(Enter が要る枠だけ Enter も)。1 回の send-keys で送る。"""
        if not valid_pane(target) or isinstance(choice, bool) or not isinstance(choice, int) or not 1 <= choice <= 9:
            return Result(False, None, f"打てない宛先か番号: {target!r} {choice!r}")
        try:
            res = self.runner(["tmux", "send-keys", "-t", target, str(choice), *(["Enter"] if enter else [])],
                              capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return Result(False, None, f"tmux を動かせない: {type(exc).__name__}")
        if res.returncode != 0:
            return Result(False, None, f"tmux: {(res.stderr or '').strip()[:200]}")
        return Result(True, "tmux", None)

    def send(self, target: str, text: str) -> Result:
        if not valid_pane(target):
            return Result(False, None, f"tmux の宛先が正しくない: {target!r}")
        try:  # -- のあとに置き、- で始まる文を tmux のオプションとして読ませない
            typed = self.runner(["tmux", "send-keys", "-t", target, "-l", "--", clean_text(text)],
                                capture_output=True, text=True, timeout=5)
            if typed.returncode != 0:
                return Result(False, None, f"tmux: {(typed.stderr or '').strip()[:200]}")
            entered = self.runner(["tmux", "send-keys", "-t", target, "Enter"], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return Result(False, None, f"tmux を動かせない: {type(exc).__name__}")
        if entered.returncode != 0:  # 文字は打てている(via を tmux にして、配達係で二重に送らない印にする)
            return Result(False, "tmux", f"tmux: 文字は打ったが Enter が通らない: {(entered.stderr or '').strip()[:200]}")
        return Result(True, "tmux", None)


def deliver(target: dict, text: str, courier: Sender | None, tmux: PaneSender | None,
            tmux_first: bool = False) -> Result:
    """R8: 配達係で送り、失敗したら tmux に切り替える。確認の選択肢が出ている窓には tmux で送らない。
    tmux_first(ユーザー本人の言葉): 先に tmux で窓に打つ。窓へ打った文は本人の入力として届く(SendMessage で届いた
    文は、受け手の Claude Code が「別のセッションからの依頼」として扱い、承認にならない)。打てなければ配達係で送る。"""
    if tmux_first:
        return _tmux_then_courier(target, text, courier, tmux)
    name, pane = target.get("name"), target.get("tmux")
    reasons: list[str] = []
    if courier is not None and name:
        first = courier.send(name, text)
        if first.delivered:
            return first
        reasons.append(first.error or "配達係: 届かなかった")
    elif not name:
        reasons.append("宛先のセッション名が無い")
    if tmux is None or not pane:
        reasons.append("tmux の宛先が無い")
        return Result(False, None, " / ".join(reasons))
    if pane_state(tmux.pane_text(pane)) == "confirm":
        reasons.append("確認の選択肢が出ているので tmux では送らない")
        return Result(False, None, " / ".join(reasons))
    return tmux.send(pane, text)


def _typable(tmux: PaneSender, pane: str) -> str | None:
    """ユーザーの言葉を打ってよい窓か。だめなら理由。Claude Code の入力待ちか実行中だけに打つ
    (素のシェルや別のものに番号が使い回された窓に打つと、文がコマンドとして動いてしまう)。"""
    if not CLAUDE_COMMAND_RE.fullmatch(tmux.pane_command(pane)):
        return "窓で Claude Code が動いていないので tmux では送らない"
    state = pane_state(tmux.pane_text(pane))
    if state == "confirm":
        return "確認の選択肢が出ているので tmux では送らない"
    if state is None:
        return "窓の表示が読めないので tmux では送らない"
    return None


def _tmux_then_courier(target: dict, text: str, courier: Sender | None, tmux: PaneSender | None) -> Result:
    name, pane = target.get("name"), target.get("tmux")
    reasons: list[str] = []
    refused = "tmux の宛先が無い" if tmux is None or not pane else _typable(tmux, pane)
    if refused:
        reasons.append(refused)
    else:
        first = tmux.send(pane, text)
        if first.delivered or first.via == "tmux":  # 文字だけ打てたときは、窓に残っているので配達係で重ねない
            return first
        reasons.append(first.error or "tmux: 届かなかった")
    if courier is None or not name:
        reasons.append("配達係の宛先が無い" if courier is not None else "配達係が無い")
        return Result(False, None, " / ".join(reasons))
    second = courier.send(name, text)
    if second.delivered or second.error == BUSY_ERROR_TEXT:
        return second
    return Result(False, None, " / ".join(reasons + [second.error or "配達係: 届かなかった"]))
