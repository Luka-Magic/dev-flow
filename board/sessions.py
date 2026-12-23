"""Claude Code のセッションの状態と、どのプロジェクト・題材のものかの見分け(純粋関数)。

窓の状態の見分け方は dev-flow の parallel/state.sh と同じ:
  実行中   … 画面に "esc to interrupt" がある
  確認の選択肢 … 選択肢(❯ Yes / No / 1. など)か "Do you want" などが出ている(表では分けない。
                 配達の tmux の予備が、ここへ打ち込まないためだけに使う)
  入力待ち … どちらでもない
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from records import LEADING_NUMBER_RE, sanitize_key

ISSUE_IN_BRANCH_RE = re.compile(r"#(\d{1,6})(?!\d)")
RUNNING_RE = re.compile(r"esc to interrupt", re.IGNORECASE)
CHOICE_RE = re.compile(r"^\s*[❯>]\s*(Yes|No|[0-9]\.)", re.MULTILINE)
ASK_RE = re.compile(r"Do you want|trust this folder|approve")
# Claude Code 自身の案内(道具の許可ではない): 「Don't show again」の選択肢や、決まった題
NOTICE_RE = re.compile(r"Don't show again|Teach auto mode about your environment", re.IGNORECASE)


def pane_state(text: str | None) -> str | None:
    """tmux の窓の表示から running / confirm / idle。表示が無ければ None。"""
    if not text:
        return None
    if RUNNING_RE.search(text):
        return "running"
    if CHOICE_RE.search(text) or ASK_RE.search(text):
        return "confirm"
    return "idle"


def cli_notice(text: str | None) -> bool:
    """窓に Claude Code 自身の案内(Teach auto mode … など)が選択肢つきで出ていて、動いていない。"""
    return bool(text) and not RUNNING_RE.search(text) and bool(CHOICE_RE.search(text)) and bool(NOTICE_RE.search(text))


def permission_prompt(text: str | None) -> bool:
    """窓に許可の選択肢(❯ Yes / 1. など)が出ていて、動いていない(esc to interrupt が無い)。Claude Code の案内は除く。"""
    return bool(text) and not RUNNING_RE.search(text) and bool(CHOICE_RE.search(text)) and not cli_notice(text)


_WORK = r"\d+ (?:background )?(?:shell|monitor|task|agent)s?"
# 「1 shell still running」か、行か「·」の区切りがその表示だけのもの(「2 agents finished」や文の中の「3 tasks」は違う)
BACKGROUND_RE = re.compile(rf"\b{_WORK} still running\b|(?:^|·)[ \t]*{_WORK}[ \t]*(?:$|·)", re.MULTILINE)
BACKGROUND_LINES = 8  # 窓の下端で裏の仕事を探す行数(空行は数えない)


def background_work(text: str | None) -> bool:
    """窓の下端に、動いている裏の仕事の表示がある。窓が読めなければ無いものとする。"""
    lines = [x for x in (text or "").splitlines() if x.strip()]
    return bool(BACKGROUND_RE.search("\n".join(lines[-BACKGROUND_LINES:])))


def _minutes(now: float, ms: object) -> int | None:
    if isinstance(ms, (int, float)) and not isinstance(ms, bool) and ms > 0:
        return max(0, int((now - ms / 1000) // 60))
    return None


def duration_text(minutes: int) -> str:
    """経過時間: 45m / 16h / 3d(切り捨て)。"""
    if minutes < 60:
        return f"{minutes}m"
    if minutes < 24 * 60:
        return f"{minutes // 60}h"
    return f"{minutes // (24 * 60)}d"


STATE_WORDS = {"working": "Working", "waiting": "Waiting", "idle": "Idle"}


def state_label(state: str, minutes: int | None) -> str:
    """状態の言い方(英語の 1 単語): Working / Waiting 11m / Idle 11m。"""
    head = STATE_WORDS.get(state, "Idle")
    if state == "working" or minutes is None:
        return head
    return f"{head} {duration_text(minutes)}"


def with_waiting(view: dict) -> dict:
    """手を止めているセッションに、ユーザーの返事待ちがあるとき(行に返事待ちのものがある)。"""
    if view["state"] != "idle":
        return view
    return {**view, "state": "waiting", "label": state_label("waiting", view["minutes"])}


def session_view(s: dict, now: float) -> dict:
    """1 つのセッションの状態(表の「セッション」の欄に出す値)。動いている(working)か、手を止めている(idle)か。
    許可の確認で止まっているものも手を止めている側に含める(返事待ちがあれば compose が waiting にする)。"""
    working = s.get("status") == "busy" or pane_state(s.get("pane")) == "running"
    state = "working" if working else "idle"
    stamp = s.get("statusUpdatedAt") or s.get("updatedAt")
    minutes = _minutes(now, stamp)
    return {
        "name": s.get("name") or "",
        "session_id": s.get("sessionId") or "",
        "state": state,
        "label": state_label(state, minutes),
        "minutes": minutes,
        "since": stamp / 1000 if minutes is not None else None,  # 今の状態になった時刻(エポック秒)
        "tmux": tmux_target(s.get("tmux")),
        "cwd": s.get("cwd") or "",
        "permission": (s.get("status") == "waiting" and "permission" in str(s.get("waitingFor") or ""))
                      or permission_prompt(s.get("pane")),
        "notice": cli_notice(s.get("pane")),  # Claude Code 自身の案内が窓に出ている(状態はそのまま。届ける文はその間待つ)
        "background": background_work(s.get("pane")),  # 窓の下端に裏の仕事がある
        "permit": s.get("permit"),  # 窓の確認の枠と permit_id(permit.py。外から答えるのに使う)
    }


def tmux_target(value: object) -> str | None:
    """セッション一覧の tmux 欄("セッション:@窓.%ペイン")から send-keys の宛先(%ペイン)。"""
    if not isinstance(value, str):
        return None
    m = re.search(r"(%\d+)$", value)
    return m.group(1) if m else None


PANE_RE = re.compile(r"%\d{1,8}")


def valid_pane(target: object) -> bool:
    """tmux の宛先は %数字 だけを認める。"""
    return isinstance(target, str) and PANE_RE.fullmatch(target) is not None


def _under(path: PurePosixPath, base: PurePosixPath) -> PurePosixPath | None:
    try:
        return path.relative_to(base)
    except ValueError:
        return None


def locate(cwd: str, projects: dict[str, dict],
           git: dict[str, str] | None = None) -> tuple[str, str | None, int | None] | None:
    """作業フォルダから (プロジェクト, 題材のキー, issue 番号)。本体そのものなら題材は None(hub)。
    git は worktree.read の結果。根とブランチは、本体が見分けたプロジェクトの本体と同じときだけ使う。"""
    if not cwd:
        return None
    path = PurePosixPath(cwd)
    for name, conf in sorted(projects.items(), key=lambda kv: -len(str(kv[1].get("path") or ""))):
        root = conf.get("path")
        if not root:
            continue
        base = PurePosixPath(root)
        own = git if git and PurePosixPath(git["main"]) == base else None
        wt_dirs = [PurePosixPath(conf["worktree_dir"])] if conf.get("worktree_dir") else []
        wt_dirs.append(base / ".claude" / "worktrees")
        for wt in wt_dirs:
            rel = _under(path, wt)
            if rel is not None and rel.parts:
                return (name, *_topic_in(wt / rel.parts[0], base, own))
        sibling = _under(path, base.parent)
        if sibling is not None and sibling.parts and sibling.parts[0].startswith(base.name + "-"):
            return (name, *_topic_in(base.parent / sibling.parts[0], base, own))
        if _under(path, base) is not None:
            return name, None, None
    return None


def folder_key(folder: PurePosixPath, main: PurePosixPath) -> str:
    """作業ツリーのフォルダのキー。本体(main)の隣の「<本体の名前>-」で始まるフォルダは、その部分を除く。"""
    name = folder.name
    if folder.parent == main.parent:
        name = name.removeprefix(f"{main.name}-")
    return sanitize_key(name)


def topic_of(branch: str, key: str) -> tuple[str, int | None]:
    """ブランチ名とフォルダのキーから、作業ツリーの (題材のキー, issue 番号)。flow と locate の両方がこれで決める。
    ブランチ名の #N → フォルダのキーの先頭の番号 → フォルダのキー(使える文字が無ければ空)。"""
    m = ISSUE_IN_BRANCH_RE.search(branch) or LEADING_NUMBER_RE.match(key)
    if m:
        return m.group(1), int(m.group(1))
    return key, None


def _topic_in(top: PurePosixPath, main: PurePosixPath, git: dict[str, str] | None) -> tuple[str, int | None]:
    """置き場所の直下のフォルダ top にいるときの題材。作業ツリーの根がその下にあれば、根のフォルダで決める。"""
    if git is None:
        return topic_of("", folder_key(top, main))
    root = PurePosixPath(git["root"])
    return topic_of(git["branch"], folder_key(root if _under(root, top) is not None else top, main))
