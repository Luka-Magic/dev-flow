"""hub を始める部品(差し替え可能)。画面からの要求の文字列をコマンドとして実行しない。

  hub … 設定の hub_command か、自動で見つけた起動スクリプト(~/bin/<名前>-hub.sh)を、
          そのプロジェクトの tmux セッションの「hub」窓で動かす。名前は --name <PARALLEL_HUB> で付ける

どちらも引数の配列で渡し、シェルを介さない(tmux 3 以降の new-window は複数の引数をそのまま実行する)。
テストと見本(demo)では偽物の launcher を使い、実物を起動しない。
"""
from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import hub

SESSION_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
OUTPUT_TAIL_LINES = 20
OUTPUT_TAIL_CHARS = 2000

Runner = Callable[..., subprocess.CompletedProcess]


@dataclass(frozen=True)
class HubPlan:
    session: str
    window: str
    cwd: str
    argv: tuple[str, ...]


@dataclass(frozen=True)
class Result:
    ok: bool
    code: int | None
    output: str
    settled: bool = True  # False: 途中で待つのをやめた(何が作られたか分からない)。「起動中」の印を外さない

    def to_dict(self) -> dict:
        return asdict(self)


def tail(text: str) -> str:
    """長い出力は末尾だけ(行数と文字数の両方で切る)。"""
    lines = (text or "").rstrip().splitlines()[-OUTPUT_TAIL_LINES:]
    return "\n".join(lines)[-OUTPUT_TAIL_CHARS:]


def _tmux_safe(value: str, what: str) -> str:
    """tmux が区切り(; で終わる引数)や書式(#{...}、#(...))として読む値・制御文字を拒む。"""
    if value.rstrip().endswith(";") or "#" in value or any(ord(c) < 32 for c in value):
        raise ValueError(f"{what}に tmux が別の意味に読む文字(; で終わる、#、制御文字)がある")
    return value


def hub_plan(project: str, conf: dict) -> HubPlan:
    """hub の起動の段取り。名前・コマンド・tmux セッションの検査に落ちたら ValueError。"""
    name = conf.get("hub")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("hub の名前(PARALLEL_HUB)が分からない")
    _tmux_safe(name, "hub の名前")
    argv = hub.hub_command(conf)
    if not argv:
        raise ValueError("起動スクリプトが無い")
    if argv[0].startswith("-"):
        raise ValueError("起動コマンドの先頭が - で始まっている")
    for arg in argv:
        _tmux_safe(arg, "起動コマンド")
    session = hub.tmux_session(project, conf)
    if not SESSION_RE.fullmatch(session):
        raise ValueError(f"tmux のセッション名に使えない文字がある: {session!r}")
    cwd = _tmux_safe(str(conf.get("path") or Path.home()), "作業フォルダ")
    return HubPlan(session=session, window=hub.HUB_WINDOW, cwd=cwd, argv=(*argv, "--name", name))


# hub がもう動いていても、hub-session.py に利用者の tmux の画面をその窓へ切り替えさせない
NO_ATTACH = ("-e", "HUB_SESSION_NO_ATTACH=1")


class TmuxLauncher:
    """実物を起動する部品。runner を差し替えればテストで偽物にできる。"""

    def __init__(self, runner: Runner = subprocess.run, which: Callable[[str], str | None] = shutil.which):
        self.runner, self.which = runner, which

    def _run(self, cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
        return self.runner(cmd, capture_output=True, text=True, timeout=timeout, check=False)

    def start_hub(self, plan: HubPlan) -> Result:
        # tmux は窓を作れた時点で 0 を返すので、動かせない起動スクリプトは先に断る(窓がすぐ消えて「始めた」と誤る)
        if not self.which(plan.argv[0]):
            return Result(False, None, f"起動スクリプトを動かせない(見つからないか、実行の権限が無い): {plan.argv[0]}")
        target = f"={plan.session}"
        try:
            env = ("-e", f"PARALLEL_SESSION={plan.session}")  # hub-session.py が「今いるのは窓 hub」と判定できる
            has = self._run(["tmux", "has-session", "-t", target], 5)
            if has.returncode == 0:
                cmd = ["tmux", "new-window", "-d", "-t", f"{target}:", "-n", plan.window, "-c", plan.cwd, *NO_ATTACH, *env, *plan.argv]
            else:
                cmd = ["tmux", "new-session", "-d", "-s", plan.session, "-n", plan.window, "-c", plan.cwd, *NO_ATTACH, *env,
                       *plan.argv]
            res = self._run(cmd, 10)
        except subprocess.TimeoutExpired:
            return Result(False, None, "tmux が答えない", settled=False)
        except OSError as exc:
            return Result(False, None, f"tmux を動かせない: {type(exc).__name__}")
        return Result(res.returncode == 0, res.returncode, tail((res.stdout or "") + (res.stderr or "")))
