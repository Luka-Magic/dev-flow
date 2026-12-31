"""全プロジェクトの表を合成する(純粋関数。外への問い合わせは collect.py が行う)。

入力(dict):
  now       … 現在時刻(エポック秒)
  projects  … {名前: {"path", "hub", "github", ...}}
  records   … {(project, topic): [記録の行]}
  grill     … grill-visual の /api/state の形(取れなければ None)
  gh        … {project: {"issues": [...], "prs": [...]} | {"error": "..."}}
  sessions  … ~/.claude/sessions/*.json の形 + "alive"(生きているか)+ "pane"(tmux の窓の表示)
  usage     … statusline_tee.py が書き出したファイルの中身の一覧
"""
from __future__ import annotations

import time
from pathlib import PurePosixPath

import alerts
import briefs
import confirms
import detail
import feeling
import hub
import idle
import inbox
import leads
import liveness
import outbox
import persona
import records
import redeliver
import rows
import sessions
import stages
import teams
import usage
from rows import Topic

OTHER = ""  # プロジェクトの分からない質問票の置き場(タブ「その他」)
OTHER_LABEL = "その他"


def _gather(data: dict) -> dict[tuple[str, str], Topic]:
    topics: dict[tuple[str, str], Topic] = {}

    def get(project: str, key: str, issue: int | None) -> Topic:
        t = topics.get((project, key))
        if t is None:
            t = topics[(project, key)] = Topic(project=project, key=key, issue=issue)
        return t

    for (project, key), lines in sorted(data.get("records", {}).items()):
        if key == hub.HUB_KEY:  # hub の記録は行にしない(hub の 1 行に出す)
            continue
        issue = None if leads.team_of_key(key) else rows.record_issue(key, lines)
        t = get(project, str(issue) if issue else key, issue)
        t.records.extend(lines)
    for project, doc in sorted(data.get("gh", {}).items()):
        for it in doc.get("issues", []) if isinstance(doc, dict) else []:
            n = it.get("number")
            if isinstance(n, int):
                get(project, str(n), n).gh_issue = it
        for p in doc.get("prs", []) if isinstance(doc, dict) else []:
            n = rows.pr_issue(p)
            if n is not None:
                get(project, str(n), n).prs.append(p)
            elif branch_topic(project, p, topics):
                topics[(project, branch_topic(project, p, topics))].prs.append(p)
            elif str(p.get("state", "")).upper() == "OPEN" and isinstance(p.get("number"), int):
                get(project, f"pr-{p['number']}", None).prs.append(p)
    grill = data.get("grill") or {}
    for sheet in grill.get("topics", []) if isinstance(grill, dict) else []:
        project, n = sheet.get("project") or OTHER, sheet.get("issue")
        if project == OTHER and sheet.get("archived"):
            continue
        if project != OTHER and isinstance(n, int) and n > 0:
            get(project, str(n), n).sheets.append(sheet)
        elif (project, sheet.get("topic")) in topics or not sheet.get("archived"):
            get(project, str(sheet.get("topic")), None).sheets.append(sheet)
    now = data["now"]
    lead_names = set().union(*(leads.names(c.get("hub")) for c in data.get("projects", {}).values()), set())
    for s in alive_sessions(data):
        where = sessions.locate(s.get("cwd", ""), data.get("projects", {}), s.get("git"))
        if where and where[1] and s.get("name") not in lead_names:
            project, key, n = where
            get(project, key, n).sessions.append(sessions.session_view(s, now))
    for project, found_leads in _lead_sessions(data).items():  # リーダーは作業フォルダではなく名前で見分ける
        for team, view in found_leads.items():
            get(project, leads.topic_of(team), None).sessions.append(view)
    for c in data.get("child_panes", []):  # 子の窓があるのにセッションがまだ無い = 起動の途中か、確認で止まっている
        where = sessions.locate(str(c.get("cwd", "")), data.get("projects", {}), c.get("git"))
        if where and where[1] and where[0] == c.get("project"):
            t = get(*where)
            if not t.sessions:
                t.launch = liveness.launching(c.get("pane"))
    grill_base = data.get("grill_base", "/grill/")
    sheet_list = grill.get("topics", []) if isinstance(grill, dict) else []
    for b in data.get("briefs", []):
        found = briefs.owner(b, data.get("worktrees", {}), sheet_list,
                             {n: str(c.get("path", "")) for n, c in data.get("projects", {}).items()})
        if found and (found[0], str(found[1])) in topics:  # ページだけでは行を作らない(古い説明で行を戻さない)
            get(found[0], str(found[1]), found[1]).briefs.append({**b, "url": f"{grill_base}{b['file']}"})
    return topics


def _lead_sessions(data: dict) -> dict[str, dict[str, dict]]:
    """{プロジェクト: {班: 動いているリーダーのセッション(session_view)}}。"""
    alive = alive_sessions(data)
    return {project: {team: sessions.session_view(s, data["now"])
                      for team, s in leads.sessions_of(conf.get("hub"), alive).items()}
            for project, conf in data.get("projects", {}).items()}


def _lead_row_shown(row: dict, t: Topic, now: float) -> bool:
    """リーダーの行は、いるか、答えを待つもの・届いていないもの(古くないもの)があるときだけ。"""
    return (bool(t.sessions) or bool(confirms.pending(confirms.items(t)))
            or any(not outbox.is_expired(x, now) for x in row["outbox"]))


def branch_topic(project: str, pr: dict, topics: dict[tuple[str, str], Topic]) -> str | None:
    """番号のない PR を、ブランチ名と同じキーの記録に寄せる(chore/fix-readme → fix-readme)。"""
    head = str(pr.get("headRefName") or "")
    for candidate in (records.sanitize_key(head), records.sanitize_key(head.split("/", 1)[-1])):
        if candidate and (project, candidate) in topics:
            return candidate
    return None


def alive_sessions(data: dict) -> list[dict]:
    """生きている対話のセッション。新しい順。"""
    live = [s for s in data.get("sessions", []) if s.get("alive") and s.get("kind", "interactive") == "interactive"]
    return sorted(live, key=lambda s: -(s.get("statusUpdatedAt") or s.get("updatedAt") or 0))


REOPENING = ("ask", "stuck", *rows.DRAFT_KINDS)  # 完了の行を進行中へ戻す確認ごと(古い質問票やページでは戻さない)


def status_of(stage: str, open_confirms: bool = False) -> str:
    """絞り込みの札の分類: 完了 / 未着手 / 進行中。完了でも、答えを待つ確認ごとがあれば進行中(返事待ちが完了に埋もれない)。"""
    if stage == stages.DONE:
        return "active" if open_confirms else "done"
    return "todo" if stage == stages.TODO else "active"


def _lead_route(t: Topic, team: str | None) -> str | None:
    """この行のものを回すリーダーの班。issue の行か、班の記録のある行だけ(ほかは PM 自身の題材なので回さない)。"""
    explicit = t.issue is not None or any(x.get("kind") == "team" for x in t.records)
    return team if explicit else None


def build_row(t: Topic, usage_by_sid: dict[str, dict], now: float, grill_base: str = "/grill/",
              diagrams_dir: str = "~/.agent/diagrams", horizon: float = redeliver.HORIZON,
              answer_files: dict | None = None, said: dict | None = None, chat_logs: dict | None = None,
              acts: dict | None = None, states: dict | None = None, past_said: list[dict] | None = None,
              idle_wait: float = idle.WAIT) -> dict:
    stage, estimated = rows.stage_of(t)
    lead_team = leads.team_of_key(t.key)
    title = leads.title_of(lead_team) if lead_team else rows.title_of(t)
    team = None if t.key == hub.HUB_KEY else lead_team or teams.team_of(t.records, t.gh_issue)  # PM の行は null
    found = confirms.items(t, grill_base, answer_files, done=stage == stages.DONE)  # 確認ごと: 返事待ち・今見るもの・確認の箱・配達の元
    waiting = detail.waiting(t, grill_base, found, now)
    session = t.sessions[0] if t.sessions else None
    utter = (said or {}).get(session["session_id"], []) if session else []
    if past_said:  # hub: 前のセッションの返事も、いまの返事と時刻の順に並べる(同じ発言は 1 つに)
        utter = sorted({(u.get("at"), u.get("text")): u for u in [*past_said, *utter]}.values(),
                       key=lambda u: u.get("at") or 0)
    latest = detail.latest_report(t.records)
    acts = acts or {}
    test = (acts.get(session["session_id"]) or {}).get("test") if session else None  # 最後のテストの合図
    if session:  # いましていること(会話記録から)と許可待ち
        session = liveness.with_activity(session, acts.get(session["session_id"]), now)
    status = status_of(stage, any(c["kind"] in REOPENING for c in confirms.pending(found)))
    if session and waiting:  # 知らせを足す前に見る: Waiting は、ユーザーの答えを待っているときだけ
        session = sessions.with_waiting(session)
    answered = detail.answers(t, diagrams_dir, now - horizon, answer_files, found)
    target = idle.is_target(t, stage, session, found, answered)
    idle_stop = idle.look(session, t.records, now, idle_wait) if target else None
    waiting = [*waiting, *alerts.alerts(session, t.prs, status, now, idle_stop)]
    return {
        "id": f"{t.project or '_other'}/{t.key}",
        "project": t.project or None,
        "topic": t.key,
        "issue": t.issue,
        "parent": (t.gh_issue or {}).get("parent") if isinstance((t.gh_issue or {}).get("parent"), int) else None,
        "title": title,
        "stage": stage,
        "stage_label": stages.LABELS[stage],
        "stage_index": stages.ORDER[stage],
        "stage_estimated": estimated,  # 記録が無く、質問票・ページ・動いている子から推し量った段階
        "status": status,
        "waiting": waiting,
        "session": session,
        "launch": t.launch if not session else None,
        "receipts": liveness.receipts(t.records, acts, states or {}, now),
        "can_send": bool(t.sessions) and bool(t.project),  # 送る相手(動いているセッション)がいる行だけ
        "test": test,
        "compact": (acts.get(session["session_id"]) or {}).get("compact") if session and t.key != hub.HUB_KEY else None,
        "permit": (session or {}).get("permit"),  # 許可待ち・案内の枠(POST /api/permit で答える)
        "context": usage.context_of(usage_by_sid.get(t.sessions[0]["session_id"]), now) if t.sessions else None,
        "started": rows.started_at(t),
        "latest": latest,
        "said": None if latest else detail.first_line(utter),  # 報告が無い行は、最新の発言の 1 行目を淡く出す
        "team": team,  # 班(PM の行は null)
        "lead_route": _lead_route(t, team),  # 配達を回すリーダーの班(None なら PM のまま)
        "is_lead": bool(lead_team),  # 班のリーダーの行(pixel-agents が読む)
        "persona": persona.persona_of(t.records),  # 子の性格 {tone, note}(flow persona)
        "line": persona.line_of(t.records),  # 性格に寄せたひとこと {text, stage}(flow say)
        "feeling": feeling.feeling_of(t.records),  # いまの調子 {state, mood, note, ts}(flow status)
        "talk": detail.talk(t.records, utter),
        "links": detail.links(t, grill_base),
        "history": detail.history(t.records, utter),
        "artifacts": detail.artifacts(t, grill_base),
        "focus": detail.focus(t, grill_base, found),
        "asks": [confirms.ask_view(c) for c in confirms.answerable(found) if c["kind"] in ("ask", "stuck")],
        "answers": answered,
        "outbox": outbox.items(t.records, found, t.project, t.key, t.issue, is_hub=t.key == hub.HUB_KEY,
                               chat_logs={s.get("topic"): (chat_logs or {}).get(s.get("topic"), []) for s in t.sheets
                                          if isinstance(s.get("topic"), str)}, now=now, team=_lead_route(t, team),
                               idle_stop=idle_stop),
        "drafts": [{"draft_id": c["id"], "kind": c["kind"], "label": c["what"], "title": c["title"]}
                   for c in confirms.open_drafts(found)],
    }


def sort_key(row: dict) -> tuple:
    """R3: 完了 → 番号のない進行中 → 番号のある行(番号順)。終わった番号のない行は完了の側。"""
    numbered = row["issue"] is not None
    if row["status"] == "done":
        return (0, 0 if numbered else 1, row["issue"] or 0, row["started"], row["topic"])
    if not numbered:
        return (1, 0, 0, row["started"], row["topic"])
    return (2, 0, row["issue"], "", row["topic"])


def tab_notes(project: str, data: dict) -> list[str]:
    doc = data.get("gh", {}).get(project)
    if isinstance(doc, dict) and doc.get("error"):
        return [f"GitHub の一覧を取れない: {doc['error']}"]
    if isinstance(doc, dict) and doc.get("loading"):
        return ["GitHub の一覧を読み込んでいる"]
    return []


def nest(ordered: list[dict]) -> list[dict]:
    """GitHub の親子(sub-issue)に合わせて並べ直す: 子は親の直後に番号順で置き、depth 1 を付ける。
    親には子の数と完了の数(kids)を付ける。親が表に無い子は、そのままの位置に置く。"""
    by_issue = {r["issue"]: r for r in ordered if r["issue"] is not None}
    kids: dict[int, list[dict]] = {}
    for r in ordered:
        if r.get("parent") in by_issue and r.get("parent") != r["issue"]:
            kids.setdefault(r["parent"], []).append(r)
    out: list[dict] = []
    for r in ordered:
        if r.get("parent") in kids and r in kids[r["parent"]]:
            continue  # 親の直後に置く
        mine = sorted(kids.get(r["issue"], []), key=lambda k: k["issue"])
        if mine:
            r = {**r, "kids": {"total": len(mine), "done": sum(1 for k in mine if k["status"] == "done")}}
        out.append(r)
        out.extend({**k, "depth": 1} for k in mine)
    return out


def hub_runs(r: dict) -> bool:
    """hub が自分で進めている題材: issue でなく、子がおらず、終わっていない行(計画の質問票など)。"""
    return (r.get("issue") is None and not r.get("is_lead") and not r.get("session")
            and r.get("status") != "done" and not r.get("can_send"))


def loose_pr(p: dict) -> dict:
    return {"number": p.get("number"), "title": str(p.get("title") or ""), "url": str(p.get("url") or ""),
            "ci": detail.ci_state(p)}


def pages_url(conf: dict | None, grill_base: str) -> str | None:
    """プロジェクトの説明の固定のページ(grill-visual の /p/<リポジトリのフォルダ名>/)。"""
    path = (conf or {}).get("path")
    name = PurePosixPath(path).name if isinstance(path, str) and path else ""
    return f"{grill_base}p/{name}/" if briefs.PROJECT_RE.fullmatch(name) else None


def with_groups(nested: list[dict]) -> list[dict]:
    """行に group を付ける(新しい行を返す)。番号のある行は自分の team、番号の無い行は None。
    親の直後の sub-issue(depth 1)は、親の group に入る。"""
    out: list[dict] = []
    for r in nested:
        group = r["team"] if r["issue"] is not None else None
        if r.get("depth") == 1 and out:
            group = out[-1]["group"]
        out.append({**r, "group": group})
    return out


def by_group(grouped: list[dict]) -> list[dict]:
    """番号のある行を班の固定の順(teams.TEAMS)にまとめる。同じ班の中は今の並びのまま(安定ソート)。
    番号の無い行は今の位置に残し、番号のある行は空いた位置へ順に入る。"""
    rank = {team: i for i, team in enumerate(teams.TEAMS)}
    numbered = iter(sorted((r for r in grouped if r["group"] is not None), key=lambda r: rank[r["group"]]))
    return [r if r["group"] is None else next(numbered) for r in grouped]


def groups_of(ordered: list[dict]) -> list[dict]:
    """班の見出し: group が null でない行を持つ班だけを、固定の順に。slots は compose が hub の枠から入れる。"""
    present = {r["group"] for r in ordered if r["group"] is not None}
    return [{"team": t, "name": teams.NAMES[t], "slots": None} for t in teams.TEAMS if t in present]


def build_tab(project: str, rs: list[dict], notes: list[str] | None = None) -> dict:
    ordered = by_group(with_groups(nest(sorted(rs, key=sort_key))))
    first_active = next((i for i, r in enumerate(ordered) if r["status"] != "done"), None)
    counts = {k: sum(1 for r in ordered if r["status"] == k) for k in ("active", "todo", "done")}
    return {
        "project": project or None,
        "label": project or OTHER_LABEL,
        "rows": ordered,
        "groups": groups_of(ordered),
        "first_active": first_active,
        "counts": counts,
        "notes": notes or [],
        "hub": None,  # 設定のあるプロジェクトだけ、compose が hub の 1 行を入れる
    }


OTHER_KEY = "_other"  # 「その他」のタブの設定の名前(設定ファイルの名前に使う)
OTHERS_TOP = 3  # 上の帯に名前を出す数


def other_sessions(data: dict, shown: set[str], usage_by_sid: dict[str, dict]) -> dict | None:
    """表に出ていない、生きているセッションのうち、使用量の値があるもの。

    上の帯には件数と、使用率の高い順に 3 件までを出し、残りは「ほか n 件」にまとめる。
    値が 1 件も無ければ None(帯にこの欄を出さない)。
    """
    now = data["now"]
    out = []
    for s in alive_sessions(data):
        view = sessions.session_view(s, now)
        if view["session_id"] in shown:
            continue
        context = usage.context_of(usage_by_sid.get(view["session_id"]), now)
        if context is None:
            continue
        where = sessions.locate(s.get("cwd", ""), data.get("projects", {}))
        out.append({
            "name": view["name"] or view["session_id"][:8],
            "project": where[0] if where else None,
            "state": view["state"],
            "label": view["label"],
            "context": context,
        })
    if not out:
        return None
    ordered = sorted(out, key=lambda x: (-x["context"]["pct"], x["name"]))
    rest = ordered[OTHERS_TOP:]
    return {
        "count": len(ordered),
        "top": ordered[:OTHERS_TOP],
        "rest": rest,
        "rest_label": f"ほか {len(rest)} 件" if rest else None,
    }


def diagrams_of(data: dict) -> str:
    """回答ファイルの置き場所(知らせる文に入れる)。"""
    return str(data.get("diagrams_dir") or "~/.agent/diagrams")


def approve_state(conf: dict | None, alive_names: set) -> dict:
    """PR 案・issue 案の承認は hub へ届ける。hub がいなくても記録し、動いたら配達係が届ける(hub の名前は要る)。"""
    name = (conf or {}).get("hub")
    if not name:
        return {"enabled": False, "reason": "hub の名前が分からないので、承認を届けられない"}
    if name not in alive_names:
        return {"enabled": True, "reason": f"hub({name})が動いていない。承認は記録し、hub が動いたら届ける"}
    return {"enabled": True, "reason": None}


def _resolve_outbox(tab: dict, live: list[dict], now: float) -> dict:
    """配達するものの宛先: 行のセッション・hub・確認を出したセッション。"""
    hub_row = (tab.get("hub") or {}).get("row")
    hub_session = (hub_row or {}).get("session")

    def one(row: dict) -> dict:
        return {**row, "outbox": outbox.resolve(row.get("outbox", []), row.get("session"), hub_session, live, now,
                                                tab.get("leads"))}

    rows_ = [one(r) for r in tab["rows"]]
    hub_view = {**tab["hub"], "row": one(hub_row)} if hub_row else tab.get("hub")
    return {**tab, "rows": rows_, "hub": hub_view}


def _told_team(key: str) -> str:
    """空きの知らせのキーの班。dev は slots:<数>:…、ほかの班は slots:<班>:<数>:…。"""
    head = key.split(":")[1] if key.count(":") >= 1 else ""
    return head if head in teams.TEAMS else "dev"


def _members(rows_: list[dict], team: str) -> list[dict]:
    """その班の、動いている班員の行(リーダーの行は数えない)。"""
    return [r for r in rows_ if r["session"] and r["team"] == team and not r["is_lead"]]


def _slot_state(project: str, rows_: list[dict], data: dict) -> dict:
    """班ごとの、空きの知らせに使う状態。"""
    recs = data.get("records", {})
    hub_lines = recs.get((project, hub.HUB_KEY), [])
    return {t: {**_notice_state(t, rows_, hub_lines),
                **leads.told_state(t, hub_lines, recs.get((project, leads.topic_of(t)), []))}
            for t in teams.TEAMS}


def _notice_state(team: str, rows_: list[dict], hub_lines: list[dict]) -> dict:
    """その班の空きの知らせの状態: 動いている子の題材、最後に知らせた状態、数を変えた最後の時刻。"""
    told = [str(x["redeliver"]) for x in hub_lines
            if x.get("kind") == "sent" and str(x.get("redeliver", "")).startswith("slots:")
            and _told_team(str(x["redeliver"])) == team]
    changed = [confirms.record_epoch(x) for x in hub_lines
               if x.get("kind") == "slots" and (x.get("team") if x.get("team") in teams.TEAMS else "dev") == team]
    return {"busy_topics": sorted(r["topic"] for r in _members(rows_, team)),
            "last_told": told[-1] if told else None,
            "changed_at": next((e for e in reversed(changed) if e is not None), None)}


def _slot_counts(value: object) -> dict[str, int]:
    """board で決めた数: 班 → 数。数だけ(古い形)なら開発班の数。"""
    if isinstance(value, dict):
        return value
    return {"dev": value} if isinstance(value, int) and not isinstance(value, bool) else {}


def _mark_stranded(row: dict, tab: dict, now: float, wait: float) -> dict:
    """回答を渡せない行の返事待ちを足し、知らせより前に並べる。"""
    lead = (tab.get("leads") or {}).get(row.get("lead_route"))
    marked = redeliver.mark_stranded(row, tab["hub"], now, wait, lead)
    return {**marked, "waiting": alerts.alerts_last(marked["waiting"])}


def with_group_slots(groups: list[dict], view: dict | None) -> list[dict]:
    """各班の見出しに、hub の slots.teams.<班> に limit を足した枠を入れる。hub の slots が無ければ None のまま。"""
    if view is None:
        return groups
    return [{**g, "slots": {**view["teams"][g["team"]], "limit": view["limit"]}} for g in groups]


def compose(data: dict) -> dict:
    topics = _gather(data)
    now = data["now"]
    idle_wait = float(data.get("idle_wait") or idle.WAIT)
    usage_docs = data.get("usage", [])
    usage_by_sid = usage.latest_by_session(usage_docs)
    by_project: dict[str, list[dict]] = {p: [] for p in data.get("projects", {})}
    shown: set[str] = set()
    configured = data.get("projects", {})
    alive_names = {s.get("name") for s in alive_sessions(data)}
    acts = data.get("activity") or {}
    states = {v["session_id"]: v for v in (sessions.session_view(s, now) for s in alive_sessions(data))}
    loose: dict[str, list[dict]] = {}  # issue に紐付かない開いた PR(表の行にせず、表の下に 1 行で出す)
    for (project, key), t in topics.items():
        if key.startswith("pr-") and t.issue is None and not (t.records or t.sessions or t.sheets):
            loose.setdefault(project, []).extend(loose_pr(p) for p in t.prs)
            continue
        row = build_row(t, usage_by_sid, now, data.get("grill_base", "/grill/"), diagrams_of(data),
                        answer_files=data.get("answer_files"), said=data.get("transcripts"),
                        chat_logs=data.get("chats"), acts=acts, states=states, idle_wait=idle_wait)
        if leads.team_of_key(key) and not _lead_row_shown(row, t, now):
            continue
        row["approve"] = approve_state(configured.get(project), alive_names)
        by_project.setdefault(project, []).append(row)
        shown.update(s["session_id"] for s in t.sessions[:1])
    order = {name: i for i, name in enumerate(data.get("tab_order") or [])}  # 画面で並べ替えた順。無いものは名前の順で後ろへ
    names = sorted((p for p, rs in by_project.items()
                    if p != OTHER and (p in configured or any(r["status"] != "done" for r in rs))),
                   key=lambda p: (order.get(p, len(order)), p))
    tabs = [{**build_tab(p, by_project[p], tab_notes(p, data)), "about": data.get("about", {}).get(p),
             "loose_prs": sorted(loose.get(p, []), key=lambda x: x["number"]),
             "pages_url": pages_url(configured.get(p), data.get("grill_base", "/grill/")),
             "visibility": data.get("tab_visibility", {}).get(p, "show")} for p in names]
    alive = alive_sessions(data)
    grill_base = data.get("grill_base", "/grill/")
    lead_sessions = _lead_sessions(data)
    for tab in tabs:
        conf = configured.get(tab["project"])
        tab["leads"] = lead_sessions.get(tab["project"], {})
        lead_names = leads.names((conf or {}).get("hub"))
        tab["hub"] = hub.hub_view(tab["project"], conf, data, [s for s in alive if s.get("name") not in lead_names],
                                  lambda t: build_row(t, usage_by_sid, now, grill_base, diagrams_of(data),
                                                      answer_files=data.get("answer_files"),
                                                      said=data.get("transcripts"), chat_logs=data.get("chats"),
                                                      acts=acts, states=states,
                                                      past_said=(data.get("hub_said") or {}).get(t.project))
                                  ) if conf is not None else None
        if tab["hub"] is not None:  # hub の行の案(hub が出した issue 案など)も、同じ枠で承認できる
            tab["hub"] = {**tab["hub"], "row": {**tab["hub"]["row"], "approve": approve_state(conf, alive_names)}}
            counts = _slot_counts(data.get("slots", {}).get(tab["project"]))
            by_team = {t: len(_members(tab["rows"], t)) for t in teams.TEAMS}
            wrapper_default = data.get("slots_default", {}).get(tab["project"])
            view = hub.slots_view(conf, counts.get("dev"), by_team["dev"], wrapper_default)
            if view is not None:  # 見張りの「空きの知らせ」に使う: 動いている子の題材と、知らせ済みの空きの状態
                state = _slot_state(tab["project"], tab["rows"], data)
                by_team_view = hub.teams_view(conf, counts, by_team, wrapper_default)
                dev = {k: v for k, v in state["dev"].items() if not k.startswith("lead_")}  # 画面の枠は今の欄だけ
                view = {**view, **dev, "teams": by_team_view, "total": hub.total_view(by_team_view)}
                # 班ごとの busy_topics / last_told / changed_at / lead_told / lead_last_told
                tab["hub"] = {**tab["hub"], "slot_state": state, "wrapper": conf.get("wrapper")}
            tab["hub"] = {**tab["hub"], "slots": view}
            tab["groups"] = with_group_slots(tab["groups"], view)
        entry = data.get("inbox", {}).get(tab["project"])
        if tab["hub"] is not None and entry is not None:  # 見張りの「Inbox の知らせ」に使う
            lines = data.get("records", {}).get((tab["project"], hub.HUB_KEY), [])
            tab["hub"] = {**tab["hub"], "inbox": inbox.state(entry, lines)}
        if tab["hub"] and tab["hub"]["row"]["session"]:
            shown.add(tab["hub"]["row"]["session"]["session_id"])
            # hub が自分で進めている題材(issue でなく、子もいない行)は、hub へ送れる
            tab["rows"] = [{**r, "can_send": True, "send_to": "hub"} if hub_runs(r) else r for r in tab["rows"]]
    wait = float(data.get("redeliver_wait") or redeliver.WAIT)
    tabs = [{**tab, "rows": [_mark_stranded(r, tab, now, wait) for r in tab["rows"]]} for tab in tabs]
    live = [sessions.session_view(s, now) for s in alive]
    tabs = [_resolve_outbox(tab, live, now) for tab in tabs]
    if by_project.get(OTHER):
        # 「その他」(プロジェクトの無い質問票)は、既定で非表示。設定の名前は OTHER_KEY
        tabs.append({**build_tab(OTHER, by_project[OTHER]), "setting_key": OTHER_KEY,
                     "visibility": data.get("tab_visibility", {}).get(OTHER_KEY, "hide")})
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now)),
        "limits": usage.limits(usage_docs, now),
        "other_sessions": other_sessions(data, shown, usage_by_sid),
        "tabs": tabs,
    }
