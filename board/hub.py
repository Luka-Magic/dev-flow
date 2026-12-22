"""hub の 1 行と「hub を始める」ボタンの判定(純粋関数)。

hub は、そのプロジェクトの設定の hub(並列運用のラッパーの PARALLEL_HUB)と同じ名前の、生きているセッション。
始める手段は、設定の hub_command(引数の配列)か、自動で見つけた起動スクリプト(~/bin/<名前>-hub.sh)。
"""
from __future__ import annotations

from typing import Callable

import sessions
import teams
from rows import Topic

HUB_KEY = "_hub"           # hub の記録の題材のキー(<BOARD_ROOT>/records/<project>/_hub.jsonl)
HUB_WINDOW = "hub"         # hub を始める tmux の窓の名前
STARTING_SECONDS = 120     # 押してから、この秒数の間は「起動中」として二重に始めない
START_LABEL = "hub を始める"


def tmux_session(project: str, conf: dict) -> str:
    return str(conf.get("tmux_session") or project)


def hub_command(conf: dict) -> list[str] | None:
    """hub の起動コマンド: 設定の hub_command(文字列の配列)→ 起動スクリプト → None。"""
    cmd = conf.get("hub_command")
    if isinstance(cmd, list) and cmd and all(isinstance(x, str) and x for x in cmd):
        return list(cmd)
    script = conf.get("hub_script")
    return [str(script)] if isinstance(script, str) and script else None


def launch_script(project: str, conf: dict) -> str:
    """利用者が hub を開くときに叩く起動スクリプト(表示用)。設定 → ~/bin/<repo>-hub.sh → プロジェクト名。"""
    cmd = hub_command(conf)
    if cmd:
        return " ".join(cmd)
    repo = conf.get("repo")
    name = repo.split("/")[-1] if isinstance(repo, str) and repo.strip("/") else project
    return f"~/bin/{name}-hub.sh"


def outside_tmux_note(project: str, conf: dict) -> str:
    return ("hub が tmux の外で動いています(縮める・言葉を打つが使えません)。その端末で /exit し、"
            f"`{launch_script(project, conf)}` で開き直すと tmux の窓 hub で開きます")


def hub_sessions(name: str | None, alive: list[dict]) -> list[dict]:
    """名前が hub と同じ、動いているセッション。tmux の窓にいるものを先に(配達係が名前で決められないとき、tmux で届けられる)。"""
    if not name:
        return []
    same = [s for s in alive if s.get("name") == name]
    return sorted(same, key=lambda s: sessions.tmux_target(s.get("tmux")) is None)


def find_hub_session(name: str | None, alive: list[dict]) -> dict | None:
    found = hub_sessions(name, alive)
    return found[0] if found else None


def duplicate_note(name: str | None, alive: list[dict]) -> str | None:
    """同じ名前の hub が 2 つ以上動いていると、配達係は宛先を決められない。"""
    count = len(hub_sessions(name, alive))
    if count < 2:
        return None
    return (f"「{name}」という名前のセッションが {count} つ動いています。送るのは tmux の窓 hub にいるほうだけです。"
            "要らないほうは /exit で閉じてください")


def is_starting(data: dict, project: str, now: float) -> bool:
    started = (data.get("starting") or {}).get((project, "hub"))
    return isinstance(started, (int, float)) and now - started < STARTING_SECONDS


def root_note(project: str, conf: dict, name: str | None, alive: list[dict], projects: dict) -> str | None:
    """hub がいないのに、本体のフォルダで別の名前のセッションが動いているとき(名前を付け忘れた hub かもしれない)。"""
    others = [s.get("name") or str(s.get("sessionId", ""))[:8] for s in alive
              if s.get("name") != name and sessions.locate(s.get("cwd", ""), projects) == (project, None, None)]
    return f"本体のフォルダで別の名前のセッションが動いている: {'、'.join(others)}" if others else None


def start_button(project: str, conf: dict, running: bool, starting: bool) -> dict | None:
    """「hub を始める」ボタン。hub が動いていれば出さない(None)。押せないときは理由を添える。"""
    if running:
        return None
    reason = None
    if starting:
        reason = "起動中"
    elif not conf.get("hub"):
        reason = "hub の名前(PARALLEL_HUB)が分からない"
    elif hub_command(conf) is None:
        reason = "起動スクリプトが無い"
    return {"label": START_LABEL, "enabled": reason is None, "reason": reason}


def hub_view(project: str, conf: dict, data: dict, alive: list[dict], build_row: Callable[[Topic], dict]) -> dict:
    """タブの上に出す hub の 1 行。押すとほかの行と同じ枠が開く(row)。"""
    now = data["now"]
    name = conf.get("hub")
    found = find_hub_session(name, alive)
    view = sessions.session_view(found, now) if found else None
    pane = (data.get("hub_panes") or {}).get(project)  # hub の窓があるのにセッションがまだ無い = 起動の途中(確認で止まっていることもある)
    starting = view is None and (is_starting(data, project, now) or pane is not None)
    waiting_confirm = view is None and pane is not None and sessions.pane_state(pane) == "confirm"
    topic = Topic(project=project, key=HUB_KEY, records=list(data.get("records", {}).get((project, HUB_KEY), [])),
                  sessions=[view] if view else [])
    row = {**build_row(topic), "title": f"hub({name})" if name else "hub", "is_hub": True}
    if row["session"]:
        state, label = row["session"]["state"], row["session"]["label"]
    elif waiting_confirm:
        state, label = "starting", "Waiting for you"
    elif starting:
        state, label = "starting", "Starting"
    else:
        state, label = "absent", "Absent"
    session = tmux_session(project, conf)
    return {
        "note": (f"hub の窓で確認が出ています(tmux attach -t {session} の窓 {HUB_WINDOW})。答えると始まります" if waiting_confirm
                 else root_note(project, conf, name, alive, data.get("projects", {})) if view is None
                 else duplicate_note(name, alive)
                 or (outside_tmux_note(project, conf) if sessions.tmux_target(found.get("tmux")) is None else None)),
        "name": name,
        "state": state,
        "label": label,
        "context": row.get("context"),
        "row": row,
        "start": start_button(project, conf, view is not None, starting),
        "attach": {"command": f"tmux attach -t {session}", "window": HUB_WINDOW},
    }


SLOTS_LIMIT = 6  # slots.LIMIT と同じ(画面で選べる上限の既定)


SLOTS_DEFAULT = teams.DEFAULTS["dev"]  # slots.DEFAULT と同じ(開発班)(設定の slots_default で変えられる)


def _count(value: object, low: int, high: int) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else None


def slots_view(conf: dict, count: int | None, running: int, wrapper_default: int | None = None) -> dict | None:
    """同時に動かす子の数と、動いている子の数。並列運用のラッパーが無ければ None。
    max は board で決めた数(決めていなければ None。見張りの空きの知らせは max があるときだけ)。
    effective は実際に効く数: 決めた数 → ラッパーの値(--max) → 設定の slots_default → 5。画面には必ず数で出す。"""
    if not conf.get("wrapper"):
        return None
    limit = _count(conf.get("slots_limit"), 1, 20) or SLOTS_LIMIT
    effective = next((v for v in (count, _count(wrapper_default, 0, 99), _count(conf.get("slots_default"), 0, 20))
                      if v is not None), SLOTS_DEFAULT)
    return {"max": count, "effective": effective, "running": running, "limit": max(limit, effective),
            "label": f"子 {running} / {effective}"}


def teams_view(conf: dict, counts: dict[str, int], running: dict[str, int], wrapper_default: int | None = None) -> dict:
    """班ごとの枠: {班: {max, effective, running, free}}。
    effective は、開発班が slots_view と同じ(決めた数 → ラッパーの値 → slots_default → 5)、ほかの班は 決めた数 → 2。
    free は 0 未満にしない。"""
    out = {}
    for team in teams.TEAMS:
        count = counts.get(team)
        effective = (slots_view(conf, count, 0, wrapper_default) or {"effective": SLOTS_DEFAULT})["effective"] \
            if team == "dev" else (count if count is not None else teams.DEFAULTS[team])
        n = running.get(team, 0)
        out[team] = {"max": count, "effective": effective, "running": n, "free": max(0, effective - n)}
    return out


def total_view(by_team: dict[str, dict]) -> dict:
    """5 班の合計: {running, effective, label}。by_team は teams_view の結果。"""
    running = sum(v["running"] for v in by_team.values())
    effective = sum(v["effective"] for v in by_team.values())
    return {"running": running, "effective": effective, "label": f"子 {running} / {effective}"}
