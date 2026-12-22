#!/usr/bin/env python3
"""hub を、プロジェクトの tmux セッションの窓 hub で、決まった設定フォルダで開く。

    hub-session.py <hub の名前> [--window <窓の名前>] [--new] [--no-attach] [--dry-run] [claude に渡す引数 ...]

--window を付けると、下の「窓 hub」はその名前の窓になる(班のリーダーは <班>-lead。parallel.sh --lead が使う)。

  上から順に判定する(plan() が決め、main() は tmux への問い合わせと実行だけをする)。
  1. 同じ名前の hub が、今の設定フォルダ・~/.claude・~/.claude-* のどれかで動いていれば起動しない。
     端末から叩いたらその窓へ移り、そうでなければ場所を言って止める(終了コード 3)。
  2. --new が無く、会話が別の設定フォルダにだけあるときは、CLAUDE_CONFIG_DIR=<そのフォルダ> を示して止める(5)。
  3. 起動するものを決める: claude --resume <ID>(今の設定フォルダの一番新しい会話)か、claude --name <名前>。
  4. 今いるのが窓 hub(プロジェクトのセッションの、名前が hub の窓)ならその場で exec。それ以外は窓 hub で起動する:
     セッションが無ければ new-session、窓が無ければ new-window、シェルしか動いていなければ respawn-window -k。
     シェル以外が動いていれば何もせず止める(4)。-c と -e(CLAUDE_CONFIG_DIR・CLAUDE_HOME・BOARD_PROJECT・PARALLEL_*)を明示する。
     起動後、端末なら窓 hub へ移す(switch-client / attach-session)。--no-attach・HUB_SESSION_NO_ATTACH=1・
     端末でないときは、場所を言って 0 で終わる。

--dry-run は、実行する tmux / claude のコマンドを 1 行ずつ出すだけで何もしない。
tmux が無い・答えない・窓を作れないときは 6、claude を起動できないときは 127 で止める。
セッション名: PARALLEL_SESSION → ~/bin/*-parallel.sh(PARALLEL_ROOT が作業フォルダと同じもの)→ 作業フォルダの名前。
今の設定フォルダ: CLAUDE_CONFIG_DIR → CLAUDE_HOME → ~/.claude。
起動スクリプト(~/bin/<repo>-hub.sh)から、作業フォルダに cd したあとで exec する。
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

Runner = Callable[..., subprocess.CompletedProcess]
ALREADY_RUNNING = 3
WINDOW_BUSY = 4
CONFIG_MISMATCH = 5
TMUX_FAILED = 6  # tmux が無い・答えない・窓を作れない
NO_CLAUDE = 127  # claude を起動できない(PATH に無いなど)
TMUX_TIMEOUT = 10  # 秒。tmux が固まっていても待ち続けない
HUB_WINDOW = "hub"
PASSED_ENV = frozenset({"CLAUDE_CONFIG_DIR", "CLAUDE_HOME", "BOARD_PROJECT"})  # 窓へ渡す環境変数(PARALLEL_ で始まるものも)
PASSED_PREFIX = "PARALLEL_"
SHELLS = frozenset({"bash", "zsh", "sh", "dash", "fish"})  # これしか動いていない窓 hub は起動し直してよい
NO_ATTACH_ENV = "HUB_SESSION_NO_ATTACH"  # board の「hub を始める」が付ける。利用者の画面を勝手に切り替えない
# ~/.claude/sessions/<pid>.json の tmux: "<セッション>:@<窓>.%<ペイン>"
TMUX_RE = re.compile(r"([A-Za-z0-9_.-]+):(@\d+)\.(%\d+)")


def claude_home(env: Mapping[str, str] | None = None) -> Path:
    """今の設定フォルダ: CLAUDE_CONFIG_DIR → CLAUDE_HOME → ~/.claude。"""
    env = os.environ if env is None else env
    return Path(env.get("CLAUDE_CONFIG_DIR") or env.get("CLAUDE_HOME") or Path(env.get("HOME") or Path.home()) / ".claude")


def other_config_dirs(current: Path, env: Mapping[str, str]) -> list[Path]:
    """今のもの以外の設定フォルダ(~/.claude と ~/.claude-*)。"""
    base = Path(env.get("HOME") or Path.home())
    found = [base / ".claude", *sorted(base.glob(".claude-*"))]
    return [d for d in found if d.is_dir() and d != current]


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


def _latest(home: Path, cwd: Path, name: str) -> tuple[float, str] | None:
    found = []
    for path in project_dir(home, cwd).glob("*.jsonl"):
        if _last_title(path) == name:
            try:
                found.append((path.stat().st_mtime, path.stem))
            except OSError:
                continue
    return max(found) if found else None


def latest_with_name(home: Path, cwd: Path, name: str) -> str | None:
    """作業フォルダの記録のうち、名前が同じで一番新しいセッションの ID。"""
    latest = _latest(home, cwd, name)
    return latest[1] if latest else None


def newest_elsewhere(homes: Sequence[Path], cwd: Path, name: str) -> Path | None:
    """名前が同じ会話があるフォルダのうち、会話が一番新しいもの。"""
    found = [(latest[0], home) for home in homes if (latest := _latest(home, cwd, name))]
    return max(found, key=lambda f: f[0])[1] if found else None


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


def _exports(path: Path) -> dict[str, str]:
    """起動スクリプトの `export KEY=value ...` 行から KEY=value を集める(引用符は外す。シェルは動かさない)。"""
    found: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return found
    for line in lines:
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            continue
        if not words or words[0] != "export":
            continue
        for word in words[1:]:
            key, eq, value = word.partition("=")
            if eq:
                found[key] = value
    return found


def _expand_home(value: str, home: str) -> str:
    value = value.replace("${HOME}", home).replace("$HOME", home)
    return home + value[1:] if value == "~" or value.startswith("~/") else value


def _same_dir(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except (OSError, RuntimeError):
        return a == b


def _tmux_name(name: str) -> str:
    """tmux はセッション名の . と : を _ にして作るので、同じ形にそろえる(そろえないと has-session が外れる)。"""
    return re.sub(r"[.:]", "_", name)


def session_name(cwd: Path, env: Mapping[str, str], bin_dir: Path) -> str:
    """プロジェクトの tmux セッション名: PARALLEL_SESSION → 作業フォルダが合う起動スクリプトの値 → 作業フォルダの名前。"""
    if env.get("PARALLEL_SESSION"):
        return _tmux_name(env["PARALLEL_SESSION"])
    home = env.get("HOME") or str(Path.home())
    for script in sorted(bin_dir.glob("*-parallel.sh")):
        exports = _exports(script)
        root, session = exports.get("PARALLEL_ROOT"), exports.get("PARALLEL_SESSION")
        if root and session and _same_dir(Path(_expand_home(root, home)), cwd):
            return _tmux_name(session)
    return _tmux_name(cwd.name)


def go_to(tmux: object, in_tmux: bool) -> list[str] | None:
    """動いている hub の tmux の窓へ移るコマンド。場所が読めなければ None。"""
    m = TMUX_RE.fullmatch(tmux) if isinstance(tmux, str) else None
    if not m:
        return None
    session, window, pane = m.groups()
    last = "switch-client" if in_tmux else "attach-session"
    return ["tmux", "select-window", "-t", window, ";", "select-pane", "-t", pane, ";", last, "-t", f"={session}"]


def window_name_of(tmux: object, run: Runner) -> str | None:
    """動いている hub の tmux の場所("セッション:@窓.%ペイン")のペインが今いる「セッション:窓名」を tmux に聞く。
    記録のセッション名は、窓を別のセッションへ移すと古くなるので使わない。読めなければ None。"""
    m = TMUX_RE.fullmatch(tmux) if isinstance(tmux, str) else None
    if not m:
        return None
    try:
        res = run(["tmux", "display-message", "-p", "-t", m.group(3), "#{session_name}:#{window_name}"],
                  capture_output=True, text=True, check=False, timeout=TMUX_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    name = (res.stdout or "").strip()
    return name if res.returncode == 0 and name else None


def hub_target(session: str, window: str = HUB_WINDOW) -> str:
    """窓 hub(window)の tmux の指定。窓名にも = を付けて完全一致にする(付けないと hub-old などに前方一致する)。"""
    return f"={session}:={window}"


def take_window(args: list[str]) -> tuple[str | None, list[str]]:
    """引数から --window <名前> を取り出し、(窓の名前, 残り)を返す。無ければ hub。値が無ければ名前は None。"""
    window, rest = HUB_WINDOW, []
    it = iter(args)
    for a in it:
        if a != "--window":
            rest.append(a)
            continue
        window = next(it, "")
        if not window or window.startswith("-"):
            return None, rest
    return window, rest


class TmuxState(NamedTuple):
    """tmux の様子。here = 今いる (セッション名, 窓名)(tmux の外なら None)、session_exists = プロジェクトのセッションがあるか、
    hub_panes = 窓 hub(--window の窓)のペインで動いているコマンド(窓が無ければ None)。"""
    here: tuple[str, str] | None = None
    session_exists: bool = False
    hub_panes: tuple[str, ...] | None = None


class Plan(NamedTuple):
    """commands = 順に実行する argv。exec_last なら最後の 1 つは exec(戻らない)、それ以外は順に実行して待つ。"""
    commands: tuple[tuple[str, ...], ...]
    note: str
    code: int = 0
    exec_last: bool = False


def _running(homes: Sequence[Path], name: str) -> tuple[Path, dict] | None:
    for home in homes:
        live = running_with_name(home, name)
        if live:
            return home, live
    return None


def _plan_running(found: tuple[Path, dict], name: str, home: Path, in_tmux: bool, may_move: bool,
                  window_of: Callable[[str], str | None], label: str) -> Plan:
    where_home, live = found
    raw = live.get("tmux")
    window = window_of(raw) if isinstance(raw, str) else None
    where = f"{window}({raw})" if window else raw
    said = f"{label}「{name}」はもう動いている(pid {live.get('pid')}、セッション {live.get('sessionId')}"
    other = "" if where_home == home else f"、設定フォルダ {where_home}"
    cmd = go_to(raw, in_tmux)
    if cmd and may_move:
        return Plan((tuple(cmd),), f"{said}、tmux の {where}{other})。新しくは起動せず、その窓へ移る", exec_last=True)
    place = f"tmux の {where}" if cmd else "tmux の外。その端末で開く"
    return Plan((), f"{said}{other})。新しくは起動しない。場所: {place}", code=ALREADY_RUNNING)


def _env_flags(env: Mapping[str, str]) -> list[str]:
    """窓へ渡す環境変数(-e KEY=VALUE)。環境にあるものだけ。HUB_SESSION_NO_ATTACH は渡さない。"""
    keys = sorted(k for k in env if k in PASSED_ENV or k.startswith(PASSED_PREFIX))
    return [part for k in keys for part in ("-e", f"{k}={env[k]}")]


def _is_project_env(key: str) -> bool:
    """プロジェクトや役割を決める環境変数か(ほかの窓やほかのプロジェクトへ残してはいけないもの)。"""
    return key == "BOARD_PROJECT" or key.startswith(PASSED_PREFIX)


def _forget_env(session: str, env: Mapping[str, str]) -> list[list[str]]:
    """new-session の -e はセッションに残り、あとで開く窓(PM の窓 hub など)に引き継がれる。作った窓はもう受け取って
    いるので、セッションからは消す。"""
    keys = sorted(k for k in env if _is_project_env(k))
    words = [w for k in keys for w in (";", "set-environment", "-u", "-t", f"={session}", k)]
    return [["tmux", *words[1:]]] if words else []


def _plan_in_hub_window(argv: tuple[str, ...], note: str, cwd: Path, session: str, tmux: TmuxState,
                        env: Mapping[str, str], may_move: bool, window: str) -> Plan:
    """窓 hub(window)で起動する tmux のコマンド(窓が無ければ作り、空なら起動し直す)。"""
    target = hub_target(session, window)
    where = ["-c", str(cwd), *_env_flags(env), *argv]
    busy = [c for c in tmux.hub_panes or () if c not in SHELLS]
    if busy:
        return Plan((), f"tmux の {session}:{window} で {'、'.join(busy)} が動いているので、起動せず止める。"
                        "終わらせるか、別の場所で動かしているなら閉じてから開き直す", code=WINDOW_BUSY)
    if not tmux.session_exists:
        create = ["tmux", "new-session", "-d", "-s", session, "-n", window, *where]
    elif tmux.hub_panes is None:
        create = ["tmux", "new-window", "-d", "-t", f"={session}:", "-n", window, *where]
    else:
        create = ["tmux", "respawn-window", "-k", "-t", target, *where]
    # 班のリーダーの役割は、その窓だけのもの
    forget = _forget_env(session, env) if window != HUB_WINDOW and not tmux.session_exists else []
    starts = (tuple(create), *map(tuple, forget))
    place = f"{session}:{window}"
    if not may_move:
        return Plan(starts, f"{note}。tmux の {place} で起動する(画面は移さない)")
    if tmux.here is not None:
        moves = [["tmux", "switch-client", "-t", target]]
    else:
        moves = [["tmux", "select-window", "-t", target], ["tmux", "attach-session", "-t", f"={session}"]]
    return Plan((*starts, *map(tuple, moves)), f"{note}。tmux の {place} で起動し、画面を移す", exec_last=True)


def plan(name: str, args: list[str], home: Path, cwd: Path, *, others: Sequence[Path] = (), session: str | None = None,
         tmux: TmuxState = TmuxState(), interactive: bool = False, env: Mapping[str, str] = {},
         window_of: Callable[[str], str | None] = lambda _where: None, window: str = HUB_WINDOW) -> Plan:
    """hub の開き方。home = 今の設定フォルダ、others = ほかの設定フォルダ、window = 使う窓の名前。
    window_of = 動いている hub の tmux の場所から「セッション:窓名」を返す(説明に出すため)。"""
    session = session or cwd.name
    label = "hub" if window == HUB_WINDOW else "セッション"
    new = "--new" in args
    may_move = interactive and "--no-attach" not in args and env.get(NO_ATTACH_ENV) != "1"
    rest = _without_name([a for a in args if a not in ("--new", "--no-attach", "--dry-run")])
    found = _running([home, *others], name)
    if found:
        return _plan_running(found, name, home, tmux.here is not None, may_move, window_of, label)
    resume = None if new else latest_with_name(home, cwd, name)
    elsewhere = None if new or resume else newest_elsewhere(others, cwd, name)
    if elsewhere:
        return Plan((), f"{label}「{name}」の会話は設定フォルダ {elsewhere} にだけある。新しく始めず止める。"
                        f"続けるなら CLAUDE_CONFIG_DIR={elsewhere} を付けて開き直す。新しく始めるなら --new", code=CONFIG_MISMATCH)
    if resume:
        argv = ("claude", "--resume", resume, *rest)
        note = f"{label}「{name}」を開き直す(セッション {resume})"
    else:
        why = "--new なので" if new else "同じ名前のセッションが無いので"
        argv = ("claude", "--name", name, *rest)
        note = f"{why}、{label}「{name}」を新しく始める"
    if tmux.here == (session, window):
        return Plan((argv,), note, exec_last=True)
    return _plan_in_hub_window(argv, note, cwd, session, tmux, env, may_move, window)


def query_tmux(env: Mapping[str, str], session: str, run: Runner, window: str = HUB_WINDOW) -> TmuxState:
    """tmux に今の様子を聞く(今いる窓、プロジェクトのセッションの有無、窓 hub のペインで動いているコマンド)。"""
    def ask(*cmd: str) -> subprocess.CompletedProcess:
        return run(["tmux", *cmd], capture_output=True, text=True, check=False, timeout=TMUX_TIMEOUT)

    here = None
    if env.get("TMUX"):  # TMUX_PANE が無ければ、今のクライアントの窓を聞く
        pane = ("-t", env["TMUX_PANE"]) if env.get("TMUX_PANE") else ()
        res = ask("display-message", "-p", *pane, "#{session_name}\t#{window_name}")
        parts = (res.stdout or "").rstrip("\n").split("\t")
        if res.returncode == 0 and len(parts) == 2:
            here = (parts[0], parts[1])
    exists = ask("has-session", "-t", f"={session}").returncode == 0
    panes = None
    if exists:
        res = ask("list-panes", "-t", hub_target(session, window), "-F", "#{pane_current_command}")
        if res.returncode == 0:
            panes = tuple(line for line in (res.stdout or "").splitlines() if line)
    return TmuxState(here=here, session_exists=exists, hub_panes=panes)


def main(argv: list[str], *, env: Mapping[str, str] | None = None, cwd: Path | None = None, bin_dir: Path | None = None,
         run: Runner = subprocess.run, execvp: Callable = os.execvp, interactive: bool | None = None) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    env = dict(os.environ if env is None else env)
    cwd = cwd or Path.cwd()
    bin_dir = bin_dir or Path(env.get("HOME") or Path.home()) / "bin"
    if interactive is None:
        interactive = sys.stdin.isatty() and sys.stdout.isatty()
    name = argv[0]
    window, args = take_window(argv[1:])
    if window is None:
        print(__doc__)
        print("hub-session: --window には窓の名前が要る", file=sys.stderr)
        return 2
    session = session_name(cwd, env, bin_dir)
    home = claude_home(env)
    try:
        tmux = query_tmux(env, session, run, window)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"hub-session: tmux を動かせない({type(exc).__name__})。tmux を入れてから開き直す", file=sys.stderr)
        return TMUX_FAILED
    p = plan(name, args, home, cwd, others=other_config_dirs(home, env), session=session,
             tmux=tmux, interactive=interactive, env=env,
             window_of=lambda where: window_name_of(where, run), window=window)
    print(f"hub-session: {p.note}", file=sys.stderr)
    if "--dry-run" in args and p.commands:
        for cmd in p.commands:
            print(shlex.join(cmd))
        return 0
    # tmux のサーバーがまだ無いと、呼んだ側の環境がサーバー全体に残る。リーダーの役割は -e で窓にだけ渡す
    clean = {} if window == HUB_WINDOW else {"env": {k: v for k, v in env.items() if not _is_project_env(k)}}
    last = len(p.commands) - 1 if p.exec_last else len(p.commands)
    for cmd in p.commands[:last]:
        try:
            res = run(list(cmd), capture_output=True, text=True, check=False, timeout=TMUX_TIMEOUT, **clean)
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(f"hub-session: {shlex.join(cmd)} を動かせない({type(exc).__name__})", file=sys.stderr)
            return TMUX_FAILED
        if res.returncode != 0:
            print(f"hub-session: {shlex.join(cmd)} が失敗した: {(res.stderr or '').strip()}", file=sys.stderr)
            return TMUX_FAILED
    if p.exec_last:
        try:
            execvp(p.commands[-1][0], list(p.commands[-1]))
        except OSError as exc:
            print(f"hub-session: {p.commands[-1][0]} を起動できない({type(exc).__name__})", file=sys.stderr)
            return NO_CLAUDE
        return 1  # execvp は戻らない
    return p.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
