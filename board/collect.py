"""集め役: 合成(compose.py)に渡す材料を外から集める。テストでは使わず、見本の dict を直接渡す。

  記録       … <BOARD_ROOT>/records/
  質問票     … grill-visual の GET /api/state(HTTP)
  GitHub     … gh issue list / gh pr list(短時間キャッシュし、裏で取り直す)
  セッション … ~/.claude/sessions/*.json(生きているかは /proc で確かめる)と、tmux の窓の表示
  使用量     … <BOARD_ROOT>/usage/*.json(statusline_tee.py が書き出す)
  実装前の説明 … 質問票の置き場所(BOARD_DIAGRAMS_DIR、既定 ~/.agent/diagrams)の <日付>-plan-*.html と answers/
  Inbox の付箋 … 設定に taskboard_url のあるプロジェクトのタスクボードの API(inbox.py。覚えて裏で読み直す)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

import about
import activity
import compact
import permit
import briefs
import chats
import config
import gh_memory
import hub
import hub_memory
import inbox
import records
import sessions
import slots
import teams
import transcripts
import worktree

GH_TTL = 60.0
GH_TIMEOUT = 20
GRILL_TIMEOUT = 2.0
ISSUE_FIELDS = "number,title,state,url,labels,closedAt"
PR_FIELDS = "number,title,state,url,headRefName,body,isDraft,statusCheckRollup,mergedAt"
CLAUDE_COMMAND_RE = re.compile(r"claude|node|\d+\.\d+\.\d+")  # 窓で動くコマンドの名前(版の番号になる入れ方もある)
DEFAULT_SESSIONS_DIR = Path.home() / ".claude" / "sessions"
DEFAULT_DIAGRAMS_DIR = Path.home() / ".agent" / "diagrams"
HUB_MEMORY = hub_memory.FILE


def read_json_files(folder: Path) -> list[dict]:
    out = []
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict):
            out.append(doc)
    return out


def proc_alive(pid: object, proc_start: object) -> bool:
    """pid が生きていて、起動時刻(/proc/<pid>/stat の 22 番目)も一致するか。"""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    if not proc_start:
        return True
    fields = stat.rsplit(")", 1)[-1].split()
    return len(fields) > 19 and fields[19] == str(proc_start)


def fetch_grill_state(base: str) -> dict | None:
    try:
        with urllib.request.urlopen(base.rstrip("/") + "/api/state", timeout=GRILL_TIMEOUT) as res:
            doc = json.loads(res.read())
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def run_gh(args: list[str], cwd: str | None) -> list[dict]:
    """gh を 1 回動かして JSON の配列を返す。失敗は RuntimeError(理由つき)。"""
    try:
        res = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=GH_TIMEOUT, cwd=cwd, check=False)
    except FileNotFoundError as exc:
        raise RuntimeError("gh が見つからない") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"gh を動かせない: {type(exc).__name__}") from exc
    if res.returncode != 0:
        raise RuntimeError((res.stderr or "gh が失敗した").strip().splitlines()[-1][:200])
    doc = json.loads(res.stdout or "[]")
    if not isinstance(doc, list):
        raise RuntimeError("gh の出力が配列でない")
    return doc


PARENTS_QUERY = ("query($o:String!,$n:String!){repository(owner:$o,name:$n){issues(first:100,orderBy:{field:CREATED_AT,"
                 "direction:DESC}){nodes{number parent{number}}}}}")


def run_gh_object(args: list[str], cwd: str | None) -> dict:
    """gh を 1 回動かして JSON のオブジェクトを返す(親子の問い合わせ用)。失敗は RuntimeError。"""
    try:
        res = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=GH_TIMEOUT, cwd=cwd, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"gh を動かせない: {type(exc).__name__}") from exc
    if res.returncode != 0:
        raise RuntimeError((res.stderr or "gh が失敗した").strip().splitlines()[-1][:200])
    doc = json.loads(res.stdout or "{}")
    if not isinstance(doc, dict):
        raise RuntimeError("gh の出力がオブジェクトでない")
    return doc


def gh_cwd(conf: dict) -> str | None:
    """gh を動かすフォルダ。repo の指定があってもプロジェクトのフォルダにする(フォルダごとに gh のアカウントが違うため)。"""
    path = conf.get("path")
    return path if isinstance(path, str) and path and Path(path).is_dir() else None


def gh_parents(conf: dict, runner: Callable[[list[str], str | None], dict] = run_gh_object) -> dict[int, int]:
    """issue 番号 → 親 issue の番号(GitHub の sub-issue)。取れなければ空(親子は飾りなので、表は止めない)。"""
    repo = ["-R", conf["repo"]] if conf.get("repo") else []
    cwd = gh_cwd(conf)
    try:
        name = conf.get("repo") or runner(["repo", "view", "--json", "nameWithOwner"], cwd).get("nameWithOwner", "")
        owner, _, repo_name = str(name).partition("/")
        if not owner or not repo_name:
            return {}
        doc = runner(["api", "graphql", "-f", f"query={PARENTS_QUERY}", "-F", f"o={owner}", "-F", f"n={repo_name}"], cwd)
    except (RuntimeError, ValueError):
        return {}
    nodes = (((doc.get("data") or {}).get("repository") or {}).get("issues") or {}).get("nodes") or []
    return {x["number"]: x["parent"]["number"] for x in nodes
            if isinstance(x, dict) and isinstance(x.get("number"), int)
            and isinstance(x.get("parent"), dict) and isinstance(x["parent"].get("number"), int)}


def with_parents(issues: list[dict], parents: dict[int, int]) -> list[dict]:
    """issue に親の番号を足した新しい一覧(元は書き換えない)。"""
    return [{**it, "parent": parents[it["number"]]} if it.get("number") in parents else it for it in issues]


def gh_lists(conf: dict, runner: Callable[[list[str], str | None], list[dict]] = run_gh,
             parents: Callable[[dict], dict[int, int]] | None = None) -> dict:
    repo = ["-R", conf["repo"]] if conf.get("repo") else []
    cwd = gh_cwd(conf)
    if not repo and not cwd:
        return {"error": "リポジトリの場所が分からない"}
    try:
        issues = runner(["issue", "list", *repo, "--state", "all", "--limit", "200", "--json", ISSUE_FIELDS], cwd)
        prs = runner(["pr", "list", *repo, "--state", "all", "--limit", "100", "--json", PR_FIELDS], cwd)
    except (RuntimeError, ValueError) as exc:
        return {"error": str(exc)}
    # 親子は本物の gh のときだけ問い合わせる(テストの偽の runner では、渡された parents だけを使う)
    pick = parents if parents is not None else (gh_parents if runner is run_gh else (lambda c: {}))
    found = pick(conf)
    return {"issues": with_parents(issues, found), "prs": prs}


class GhCache:
    """gh の結果を短時間持つ。古くなったら裏で取り直し、その間は古い値を返す(画面を待たせない)。"""

    def __init__(self, ttl: float = GH_TTL, fetch: Callable[[dict], dict] = gh_lists, root: Path | None = None):
        self.ttl, self.fetch, self.root = ttl, fetch, root
        # 鍵は (プロジェクト, 出どころ)。設定の repo を変えたら、前の repo の一覧は使わない
        self._data: dict[tuple[str, str], tuple[float, dict]] = {}
        self._good: dict[tuple[str, str], dict] = {}  # 最後に読めた(覚えていた)一覧。loading も error も付けない
        self._busy: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    def _refresh(self, key: tuple[str, str], conf: dict) -> None:
        try:
            doc = self.fetch(conf)
        except Exception as exc:  # 取り直しの失敗は表の注記にする(画面は止めない)
            doc = {"error": f"{type(exc).__name__}"}
        with self._lock:
            if "error" in doc:
                doc = {**self._good.get(key, {}), "error": doc["error"]}
            else:
                self._good[key] = doc
            self._data[key] = (time.time(), doc)
        try:
            if self.root and "error" not in doc:
                gh_memory.save(self.root, key[0], conf, doc)
        finally:
            with self._lock:
                self._busy.discard(key)

    def _recall(self, key: tuple[str, str], conf: dict) -> None:
        """初めて聞かれたプロジェクトは、覚え書きを読んで「読み込み中」の一覧にする(ディスクはロックの外で読む)。"""
        with self._lock:
            if key in self._data:
                return
        saved = gh_memory.load(self.root, key[0], conf) if self.root else None
        with self._lock:
            if key in self._data:
                return
            if saved:
                self._good[key] = saved
            self._data[key] = (0.0, {**(saved or {"issues": [], "prs": []}), "loading": True})

    def get(self, projects: dict[str, dict]) -> dict[str, dict]:
        out: dict[str, dict] = {}
        now = time.time()
        for name, conf in projects.items():
            if not gh_memory.uses_github(conf):
                continue
            key = (name, str(gh_memory.source_of(conf)))
            self._recall(key, conf)
            with self._lock:
                stamp, doc = self._data[key]
                stale = now - stamp > self.ttl and key not in self._busy
                if stale:
                    self._busy.add(key)
            if stale:
                threading.Thread(target=self._refresh, args=(key, conf), daemon=True).start()
            out[name] = doc
        return out


class Collector:
    """実物の材料を集める。設定・置き場所は起動時の環境変数と設定ファイルから決める。"""

    def __init__(self, root: Path, grill_url: str, sessions_dir: Path | None = None,
                 pane_reader: Callable[[str], str] | None = None, gh: GhCache | None = None,
                 diagrams_dir: Path | None = None, slot_defaults: slots.WrapperDefaults | None = None,
                 transcripts_dir: Path | None = None):
        self.root, self.grill_url = root, grill_url
        self.slot_defaults = slot_defaults or slots.WrapperDefaults(root)
        self.sessions_dir = sessions_dir or Path(os.environ.get("BOARD_SESSIONS_DIR") or DEFAULT_SESSIONS_DIR)
        self.diagrams_dir = diagrams_dir or Path(os.environ.get("BOARD_DIAGRAMS_DIR") or DEFAULT_DIAGRAMS_DIR)
        self.pane_reader = pane_reader
        self.gh = gh or GhCache(root=self.root)
        self.inbox_cache = inbox.Cache()
        base = transcripts_dir or Path(os.environ.get("BOARD_TRANSCRIPTS_DIR") or transcripts.DEFAULT_DIR)
        self.talk = transcripts.Cache(base)
        self.acts = activity.Cache(base)
        self.compacting = compact.Tracker()
        self.permits = permit.Tracker()  # 許可待ちの枠と permit_id(POST /api/permit も同じものを使う)

    def projects(self) -> tuple[dict[str, dict], dict]:
        conf = config.load_config()
        return config.discover_projects(conf), conf

    def sessions(self) -> list[dict]:
        out = []
        for s in read_json_files(self.sessions_dir):
            alive = proc_alive(s.get("pid"), s.get("procStart"))
            pane = None
            target = sessions.tmux_target(s.get("tmux"))
            if alive and self.pane_reader and target:
                pane = self.pane_reader(target)
            sid = str(s.get("sessionId") or "")
            found = (self.permits.signal(target, sid, pane, time.time(), self.open_calls(str(s.get("cwd") or ""), sid))
                     if alive and pane else None)
            git = worktree.read(str(s.get("cwd") or "")) if alive else None
            out.append({**s, "alive": alive, "pane": pane, "permit": found, "git": git})
        return out

    def open_calls(self, cwd: str, sid: str) -> str | None:
        """そのセッションの、まだ結果の無い道具の呼び出しの id(並べたもの)。読めなければ None。"""
        if not sid:
            return None
        try:
            got = self.acts.get(cwd, sid)
        except Exception as e:  # noqa: BLE001  表を止めない
            print(f"board: 道具の呼び出しを読めない({sid}): {e!r}", file=sys.stderr)
            return None
        calls = (got or {}).get("open_calls")
        return ",".join(calls) if isinstance(calls, list) and calls else None

    def hub_panes(self, projects: dict[str, dict]) -> dict[str, str]:
        """hub の tmux の窓の表示(窓があるときだけ)。起動したのにまだセッションが無い(確認で止まっている)のを見分ける。"""
        if not self.pane_reader:
            return {}
        out = {}
        for name, conf in projects.items():
            session = hub.tmux_session(name, conf or {})
            if not records.KEY_RE.fullmatch(session):
                continue
            try:
                res = subprocess.run(["tmux", "list-panes", "-t", f"{session}:{hub.HUB_WINDOW}", "-F", "#{pane_id}"],
                                     capture_output=True, text=True, timeout=5, check=False)
            except (OSError, subprocess.TimeoutExpired):
                continue
            pane = res.stdout.split()[0] if res.returncode == 0 and res.stdout.split() else None
            if pane:
                out[name] = self.pane_reader(pane) or ""
        return out

    def github(self, projects: dict[str, dict]) -> dict[str, dict]:
        """GitHub の一覧。BOARD_GH_FIXTURE(見本の JSON)があれば gh を動かさずにそれを使う(demo.sh 用)。"""
        fixture = os.environ.get("BOARD_GH_FIXTURE")
        if fixture:
            try:
                doc = json.loads(Path(fixture).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return {name: {"error": "見本の GitHub の一覧を読めない"} for name in projects}
            return doc if isinstance(doc, dict) else {}
        return self.gh.get(projects)

    def worktrees(self, projects: dict[str, dict]) -> dict[str, list[str]]:
        """プロジェクトごとの作業ツリーのフォルダ名(子を始めるときの slug の初期値に使う)。"""
        out: dict[str, list[str]] = {}
        for name, conf in projects.items():
            root = conf.get("path")
            if not isinstance(root, str) or not root:
                continue
            base = Path(root)
            folders: list[str] = []
            for wt in (conf.get("worktree_dir"), str(base / ".claude" / "worktrees")):
                if isinstance(wt, str) and Path(wt).is_dir():
                    folders.extend(p.name for p in Path(wt).iterdir() if p.is_dir())
            if base.parent.is_dir():  # 旧来の置き場所: リポジトリの隣の <名前>-<番号>-<slug>
                prefix = base.name + "-"
                folders.extend(p.name[len(prefix):] for p in base.parent.glob(prefix + "*") if p.is_dir())
            out[name] = sorted(set(folders))
        return out

    def briefs(self) -> list[dict]:
        """実装前の説明のページと、回答が届いたか(grill-visual の /api/state には出ないので、ファイルから)。"""
        return briefs.scan(self.diagrams_dir)

    def said(self, live: list[dict]) -> dict[str, list[dict]]:
        """生きているセッションの、最近の発言(アシスタントの文)。セッション ID ごと。"""
        return {str(s["sessionId"]): got for s in live
                if s.get("alive") and s.get("sessionId") and (got := self.talk.get(str(s.get("cwd") or ""),
                                                                                    str(s["sessionId"])))}

    def hub_said(self, projects: dict[str, dict], live: list[dict]) -> dict[str, list[dict]]:
        """前の hub のセッションの返事(古い順)。プロジェクトごと。動いている hub の分は said の側で読むので入れない。"""
        known = hub_memory.remember(self.root, projects, live)
        running = {str(s.get("sessionId")) for s in live if s.get("alive")}
        out = {}
        for project, past in known.items():
            got = [u for x in past if x["sid"] not in running for u in self.talk.get(x["cwd"], x["sid"])]
            if got:
                out[project] = sorted(got, key=lambda u: u.get("at") or 0)
        return out

    def activity(self, live: list[dict]) -> dict[str, dict]:
        """生きているセッションの、いましていること(activity.py)。セッション ID ごと。
        表示の補助なので、1 つ読めなくても(壊れた記録など)ほかは続け、表は止めない。"""
        out = {}
        for s in live:
            if not (s.get("alive") and s.get("sessionId")):
                continue
            try:
                got = self.acts.get(str(s.get("cwd") or ""), str(s["sessionId"]))
            except Exception as e:  # noqa: BLE001  表を止めない
                print(f"board: セッションの様子を読めない({s.get('sessionId')}): {e!r}", file=sys.stderr)
                continue
            if got:
                sid = str(s["sessionId"])
                out[sid] = {**got, "compact": self.compacting.signal(sid, s.get("pane"), got.get("compact"), time.time())}
        return out

    def child_panes(self, projects: dict[str, dict], live: list[dict]) -> list[dict]:
        """プロジェクトの tmux の、hub 以外の窓で claude が動いているもの(作業フォルダと表示)。
        セッションがまだ無い子(起動の途中・確認で止まっている)を表に出すのに使う。表示の補助なので、失敗しても空で返す。"""
        if not self.pane_reader:
            return []
        try:
            res = subprocess.run(["tmux", "list-panes", "-a", "-F", "#{session_name}\t#{window_name}\t#{pane_id}"
                                  "\t#{pane_current_command}\t#{pane_current_path}"],
                                 capture_output=True, text=True, timeout=2, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return []
        if res.returncode != 0:
            return []
        owners = {hub.tmux_session(name, conf or {}): name for name, conf in projects.items()}  # 名前は完全一致で見る
        running = {str(s.get("cwd")) for s in live if s.get("alive")}  # セッションのある窓は読まない
        out = []
        for line in res.stdout.splitlines():
            session, window, pane, command, path = (line.split("\t") + [""] * 5)[:5]
            name = owners.get(session)
            if (name is None or window == hub.HUB_WINDOW or not CLAUDE_COMMAND_RE.fullmatch(command)
                    or not path or path in running):
                continue
            try:
                text = self.pane_reader(pane) or ""
            except Exception:  # 窓が消えたなど。ほかの窓は続ける
                text = ""
            out.append({"project": name, "cwd": path, "pane": text})
        return out

    def inbox_entries(self, projects: dict[str, dict]) -> dict[str, dict]:
        """Inbox の知らせを使うプロジェクトの、設定と付箋(読めていなければ cards は None)。"""
        return {name: {**conf, "cards": self.inbox_cache.get(conf["url"], name)}
                for name in projects if (conf := inbox.settings(self.root, name)) is not None}

    def inputs(self) -> dict:
        projects, conf = self.projects()
        live = self.sessions()
        # 班ごとの決めた数: {プロジェクト: {班: 数}}(決めた班だけ)
        counts = {name: {t: n for t in teams.TEAMS if (n := slots.read(self.root, name, t)) is not None}
                  for name in projects}
        return {
            "now": time.time(),
            "projects": projects,
            "records": records.read_all(self.root),
            "grill": fetch_grill_state(self.grill_url),
            "gh": self.github(projects),
            "sessions": live,
            "transcripts": self.said(live),
            "hub_said": self.hub_said(projects, live),
            "activity": self.activity(live),
            "child_panes": [{**c, "git": worktree.read(c["cwd"])} for c in self.child_panes(projects, live)],
            "usage": read_json_files(self.root / "usage"),
            "worktrees": self.worktrees(projects),
            "briefs": self.briefs(),
            "diagrams_dir": str(self.diagrams_dir),
            "answer_files": briefs.answer_files(self.diagrams_dir),
            "chats": chats.read_all(self.diagrams_dir, time.time()),
            "slots": counts,
            "inbox": self.inbox_entries(projects),
            # 概要とタブの表示は、設定ファイルのあるすべてのプロジェクトから読む(設定の無いプロジェクトのタブもあるため)
            "about": {name: doc for name in about.projects(self.root) if (doc := about.read(self.root, name)) is not None},
            "tab_visibility": {name: about.read_visibility(self.root, name) for name in about.projects(self.root)},
            "tab_order": about.read_order(self.root),
            "hub_panes": self.hub_panes(projects),
            # 数が決まっていないプロジェクトだけ、ラッパーで効く数を読む(覚えておくので毎回は呼ばない)
            "slots_default": {name: n for name, c in projects.items()
                              if "dev" not in counts[name] and c.get("wrapper")
                              and (n := self.slot_defaults.get(str(c["wrapper"]))) is not None},
            "config_error": conf.get("error"),
        }
