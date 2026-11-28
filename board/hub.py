"""中心(hub)の 1 行と「中心を始める」ボタンの判定(純粋関数)。

中心は、そのプロジェクトの設定の hub(並列運用のラッパーの PARALLEL_HUB)と同じ名前の、生きているセッション。
始める手段は、設定の hub_command(引数の配列)か、自動で見つけた起動スクリプト(~/bin/<名前>-hub.sh)。
"""
from __future__ import annotations

import re
from typing import Callable

import sessions
from rows import Topic

HUB_KEY = "_hub"           # 中心の記録の題材のキー(<BOARD_ROOT>/records/<project>/_hub.jsonl)
HUB_WINDOW = "hub"         # 中心を始める tmux の窓の名前
STARTING_SECONDS = 120     # 押してから、この秒数の間は「起動中」として二重に始めない
START_LABEL = "中心を始める"


def tmux_session(project: str, conf: dict) -> str:
    return str(conf.get("tmux_session") or project)


def hub_command(conf: dict) -> list[str] | None:
    """中心の起動コマンド: 設定の hub_command(文字列の配列)→ 起動スクリプト → None。"""
    cmd = conf.get("hub_command")
    if isinstance(cmd, list) and cmd and all(isinstance(x, str) and x for x in cmd):
        return list(cmd)
    script = conf.get("hub_script")
    return [str(script)] if isinstance(script, str) and script else None


def find_hub_session(name: str | None, alive: list[dict]) -> dict | None:
    if not name:
        return None
    return next((s for s in alive if s.get("name") == name), None)


CHILD_STARTING_SECONDS = 210  # start.CHILD_STARTING_SECONDS と同じ(ラッパーを待つ 180 秒より長く)


def is_starting(data: dict, project: str, now: float, what: object = "hub") -> bool:
    started = (data.get("starting") or {}).get((project, what))
    ttl = STARTING_SECONDS if what == "hub" else CHILD_STARTING_SECONDS
    return isinstance(started, (int, float)) and now - started < ttl


def root_note(project: str, conf: dict, name: str | None, alive: list[dict], projects: dict) -> str | None:
    """中心がいないのに、本体のフォルダで別の名前のセッションが動いているとき(名前を付け忘れた中心かもしれない)。"""
    others = [s.get("name") or str(s.get("sessionId", ""))[:8] for s in alive
              if s.get("name") != name and sessions.locate(s.get("cwd", ""), projects) == (project, None, None)]
    return f"本体のフォルダで別の名前のセッションが動いている: {'、'.join(others)}" if others else None


def start_button(project: str, conf: dict, running: bool, starting: bool) -> dict | None:
    """「中心を始める」ボタン。中心が動いていれば出さない(None)。押せないときは理由を添える。"""
    if running:
        return None
    reason = None
    if starting:
        reason = "起動中"
    elif not conf.get("hub"):
        reason = "中心の名前(PARALLEL_HUB)が分からない"
    elif hub_command(conf) is None:
        reason = "起動スクリプトが無い"
    return {"label": START_LABEL, "enabled": reason is None, "reason": reason}


def hub_view(project: str, conf: dict, data: dict, alive: list[dict], build_row: Callable[[Topic], dict]) -> dict:
    """タブの上に出す中心の 1 行。押すとほかの行と同じ枠が開く(row)。"""
    now = data["now"]
    name = conf.get("hub")
    found = find_hub_session(name, alive)
    view = sessions.session_view(found, now) if found else None
    starting = view is None and is_starting(data, project, now)
    topic = Topic(project=project, key=HUB_KEY, records=list(data.get("records", {}).get((project, HUB_KEY), [])),
                  sessions=[view] if view else [])
    row = {**build_row(topic), "title": f"中心({name})" if name else "中心", "is_hub": True}
    if row["session"]:
        state, label = row["session"]["state"], row["session"]["label"]
    elif starting:
        state, label = "starting", "Starting"
    else:
        state, label = "absent", "Absent"
    session = tmux_session(project, conf)
    return {
        "note": root_note(project, conf, name, alive, data.get("projects", {})) if view is None else None,
        "name": name,
        "state": state,
        "label": label,
        "context": row.get("context"),
        "row": row,
        "start": start_button(project, conf, view is not None, starting),
        "attach": {"command": f"tmux attach -t {session}", "window": HUB_WINDOW},
    }


SLOTS_LIMIT = 6  # slots.LIMIT と同じ(画面で選べる上限の既定)


SLOTS_DEFAULT = 3  # slots.DEFAULT と同じ(設定の slots_default で変えられる)


def _count(value: object, low: int, high: int) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else None


def slots_view(conf: dict, count: int | None, running: int, wrapper_default: int | None = None) -> dict | None:
    """同時に動かす子の数と、動いている子の数。並列運用のラッパーが無ければ None。
    max は board で決めた数(決めていなければ None。見張りの空きの知らせは max があるときだけ)。
    effective は実際に効く数: 決めた数 → ラッパーの値(--max) → 設定の slots_default → 3。画面には必ず数で出す。"""
    if not conf.get("wrapper"):
        return None
    limit = _count(conf.get("slots_limit"), 1, 20) or SLOTS_LIMIT
    effective = next((v for v in (count, _count(wrapper_default, 0, 99), _count(conf.get("slots_default"), 0, 20))
                      if v is not None), SLOTS_DEFAULT)
    return {"max": count, "effective": effective, "running": running, "limit": max(limit, effective),
            "label": f"子 {running} / {effective}"}


CHILD_LABEL = "子を始める"


FIX_TITLE_RE = re.compile(r"\s*(?:fix|bug|hotfix)(?:\([^)]*\))?!?\s*[:：]", re.IGNORECASE)
FIX_LABEL_WORDS = frozenset({"bug", "fix", "bugfix", "hotfix", "不具合", "バグ"})
LABEL_SPLIT_RE = re.compile(r"[\s:/_-]+")
NAMING_NOTE = "名前を issue の題から決める(数十秒かかることがある)"


def default_slug(issue: int, folders: list[str]) -> str | None:
    """既にある作業ツリー(<番号>-<slug>)の slug。無ければ None(押したときに題から決める)。"""
    from start import SLUG_RE  # start は hub を読むので、ここで読む

    prefix = f"{issue}-"
    for name in sorted(folders):
        if name.startswith(prefix) and SLUG_RE.fullmatch(name[len(prefix):]):  # 規則に合わない名前は使わない
            return name[len(prefix):]
    return None


def guess_fix(gh_issue: dict | None) -> bool:
    """修正か: ラベルに bug / fix などがある、または題が fix: で始まる。分からなければ機能。"""
    if not gh_issue:
        return False
    words = {w for lb in gh_issue.get("labels") or [] if isinstance(lb, dict)
             for w in LABEL_SPLIT_RE.split(str(lb.get("name", "")).lower())}
    if words & FIX_LABEL_WORDS:  # 単語の完全一致(prefix や debug を修正と読まない)
        return True
    return FIX_TITLE_RE.match(str(gh_issue.get("title") or "")) is not None


def kind_label(fix: bool) -> str:
    return "修正" if fix else "機能"


def child_confirm(issue: int, slug: str, fix: bool) -> str:
    return f"#{issue} の子を {issue}-{slug}({kind_label(fix)})で始めます。作業ツリーと窓が作られます"


def child_button(row: dict, conf: dict | None, folders: list[str], starting: bool = False,
                 fix: bool = False) -> dict | None:
    """行の枠の「子を始める」。番号があり、完了でなく、動いているセッションが無い行だけ。
    名前(slug)は既にある作業ツリーから。無ければ押したときに題から決める(naming)。種類は issue から。"""
    if conf is None or row.get("issue") is None or row.get("status") == "done" or row.get("session"):
        return None
    issue = row["issue"]
    reason = "起動中" if starting else (None if conf.get("wrapper") else "並列運用のラッパーが無い")
    slug = default_slug(issue, folders)
    return {
        "label": CHILD_LABEL,
        "enabled": reason is None,
        "reason": reason,
        "slug": slug,
        "fix": fix,
        "kind_label": kind_label(fix),
        "naming": slug is None,
        "naming_note": NAMING_NOTE if slug is None else None,
        "confirm": child_confirm(issue, slug, fix) if slug else None,
    }
