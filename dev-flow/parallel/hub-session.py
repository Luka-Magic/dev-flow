#!/usr/bin/env python3
"""hub を開く: 同じ名前のセッションがあれば開き直し、無いときだけ新しく始める。

    hub-session.py <hub の名前> [--new] [--no-attach] [--dry-run] [claude に渡す引数 ...]

  1. その名前の hub がもう動いていれば、新しく起動しない(同じ名前の hub が 2 つあると、
     board の配達係が宛先を決められないため)。端末から叩いたときは、その hub の tmux の窓へ移る
     (tmux の中なら switch-client、外なら attach)。--no-attach か環境変数 HUB_SESSION_NO_ATTACH=1 のとき
     (board の「hub を始める」が付ける)、
     端末でないとき、hub が tmux の外で動いているときは、場所を言って止める(終了コード 3)。
  2. 作業フォルダ(今のフォルダ)のセッション記録から、名前が同じで一番新しいものを探し、
     claude --resume <ID> で開き直す。
  3. 見つからないとき、または --new を付けたときだけ、claude --name <名前> で新しく始める
     (文脈が大きくなりすぎて作り直したいとき。以後は新しいほうが一番新しいので、そちらが開く)。

--dry-run は、実行する claude のコマンドを出すだけで起動しない。
起動スクリプト(~/bin/<repo>-hub.sh)から、作業フォルダに cd したあとで exec する。
環境変数: CLAUDE_HOME(既定 ~/.claude)
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

ALREADY_RUNNING = 3
NO_ATTACH_ENV = "HUB_SESSION_NO_ATTACH"  # board の「hub を始める」が付ける。利用者の画面を勝手に切り替えない
# ~/.claude/sessions/<pid>.json の tmux: "<セッション>:@<窓>.%<ペイン>"
TMUX_RE = re.compile(r"([A-Za-z0-9_.-]+):(@\d+)\.(%\d+)")


def claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_HOME") or Path.home() / ".claude")


def project_dir(home: Path, cwd: Path) -> Path:
    """セッション記録の置き場所。Claude Code は作業フォルダの英数字以外を - にした名前で置く。"""
    return home / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


def _alive(pid: object) -> bool:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def running_with_name(home: Path, name: str) -> dict | None:
    """その名前で動いているセッション(~/.claude/sessions/<pid>.json のうちプロセスが生きているもの)。"""
    for path in sorted((home / "sessions").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("name") == name and _alive(data.get("pid")):
            return data
    return None


def _last_title(path: Path) -> str | None:
    """記録の最後の custom-title(名前を変えていれば変えたあとの名前)。"""
    title = None
    try:
        with path.open(encoding="utf-8") as f:
            for line in f:
                if '"custom-title"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict) and rec.get("type") == "custom-title":
                    title = rec.get("customTitle")
    except OSError:
        return None
    return title if isinstance(title, str) else None


def latest_with_name(home: Path, cwd: Path, name: str) -> str | None:
    """作業フォルダの記録のうち、名前が同じで一番新しいセッションの ID。"""
    found = []
    for path in project_dir(home, cwd).glob("*.jsonl"):
        if _last_title(path) == name:
            try:
                found.append((path.stat().st_mtime, path.stem))
            except OSError:
                continue
    return max(found)[1] if found else None


def _without_name(args: list[str]) -> list[str]:
    """--name <名前> は付け直すので外す(board の「hub を始める」が付けてくる)。"""
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
        elif a in ("--name", "-n"):
            skip = True
        elif not a.startswith("--name="):
            out.append(a)
    return out


def go_to(tmux: object, in_tmux: bool) -> list[str] | None:
    """動いている hub の tmux の窓へ移るコマンド。場所が読めなければ None。"""
    m = TMUX_RE.fullmatch(tmux) if isinstance(tmux, str) else None
    if not m:
        return None
    session, window, pane = m.groups()
    last = "switch-client" if in_tmux else "attach-session"
    return ["tmux", "select-window", "-t", window, ";", "select-pane", "-t", pane, ";", last, "-t", f"={session}"]


def plan(name: str, args: list[str], home: Path, cwd: Path,
         in_tmux: bool = False, interactive: bool = False) -> tuple[list[str] | None, str]:
    """(実行する argv か None, 説明)。None は何もしない(すでに動いていて、窓へも移らない)。"""
    new = "--new" in args
    rest = _without_name([a for a in args if a not in ("--new", "--no-attach", "--dry-run")])
    live = running_with_name(home, name)
    if live:
        where = live.get("tmux")
        said = f"hub「{name}」はもう動いている(pid {live.get('pid')}、セッション {live.get('sessionId')}"
        cmd = go_to(where, in_tmux)
        if cmd and interactive and "--no-attach" not in args:
            return cmd, f"{said}、tmux の {where})。新しくは起動せず、その窓へ移る"
        place = f"tmux の {where}" if cmd else "tmux の外。その端末で開く"
        return None, f"{said})。新しくは起動しない。場所: {place}"
    found = None if new else latest_with_name(home, cwd, name)
    if found:
        return ["claude", "--resume", found, *rest], f"hub「{name}」を開き直す(セッション {found})"
    why = "--new なので" if new else "同じ名前のセッションが無いので"
    return ["claude", "--name", name, *rest], f"{why}、hub「{name}」を新しく始める"


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    name, args = argv[0], argv[1:]
    cmd, note = plan(name, args, claude_home(), Path.cwd(),
                     in_tmux=bool(os.environ.get("TMUX")),
                     interactive=sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get(NO_ATTACH_ENV) != "1")
    print(f"hub-session: {note}", file=sys.stderr)
    if cmd is None:
        return ALREADY_RUNNING
    if "--dry-run" in args:
        print(shlex.join(cmd))
        return 0
    os.execvp(cmd[0], cmd)
    return 1  # execvp は戻らない


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
