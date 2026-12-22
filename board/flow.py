#!/usr/bin/env python3
"""flow: dev-flow の記録に 1 件足す。

  flow step <段階>             段階が変わった(計画 / 仕様 / … / レビュー / 完了)
  flow report "<1 行>"         報告(--link 名前=URL で成果物やプレビューを添えられる)
                               --check は PM が要件と照らした結果(子が先へ進んだ印にしない)
  flow stuck "<理由>" [--kind user|team|cross]
                               詰まった。種類: user=ユーザーの判断が要る / team=班の中で解ける / cross=班をまたぐ
  flow merge-request <PR の URL か番号>
                               リーダーが PM にマージを頼む(班員からは使えない)
  flow tell <班> "<文>"        PM が班のリーダーに伝える(班員からは使えない)
  flow test-request <spec>     仕様ができたので、hub にテストケース(ルールと例)を頼む
  flow pr-draft <ファイル>     PR 案(1 行目がタイトル、残りが本文)
  flow issue-draft <ファイル>  issue 案(同じ形)
  flow ask "<質問>" [--option "<選択肢>" ...] [--recommend <番号>]
                               ユーザーへの確認(board の行に出て、答えは質問した本人のセッションへ届く)
  flow answers                 自分の確認への答えを読む(届かなかったときの取り直し)
  flow persona <口調> ["<性格の説明>"]
                               子の性格(口調は polite / cheerful / cool / careful / hot / kansai / logical / mellow / senior / sleepy)。起動直後に 1 回
  flow team <班>               自分の班(dev / design / research / test / docs)。知らない班は終了コード 1 で断る
  flow say "<ひとこと>" [--scene <場面>]
                               性格に寄せたひとこと(60 字まで)。書いたときの段階を添える。
                               場面は absent / stuck / full / grill / waiting / work(字幕の場面。場面が変わったときに書く)
  flow status <ok|stuck> [--mood good|unsure|tired] [--note "<一言>"]
                               いまの調子(返答のたびに。flow stuck の代わりではない。一言は 60 字まで)
  flow speech "<短い返事>" [--reply-to <id>]  会話(board から届いた指示)への短い返事。原文とは別に、口調に沿って 1〜2 文・60 字

プロジェクトと題材は --project / --topic で渡すか、作業フォルダから決める:
  プロジェクト … BOARD_PROJECT → git の共通ディレクトリ(worktree でも本体)の親フォルダ名
  題材         … BOARD_TOPIC → ブランチ名の #N → worktree のフォルダ名の先頭の番号 → ブランチ名
                 (本体のフォルダ(hub)で --topic が無ければ hub の行 _hub。ブランチ名の main を題材にしない。
                  ただし班のリーダー(PARALLEL_ROLE=lead と PARALLEL_TEAM)は自分の行 _lead-<班>)
置き場所は BOARD_ROOT(既定 ~/.agent/devflow)。
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

import bug_cli
import confirms
import feeling
import leads
import persona
import records
import rows
import stages
import teams
from records import LEADING_NUMBER_RE, sanitize_key
from rows import DRAFT_KINDS

MAX_TEXT = 500
MAX_DRAFT_BYTES = 200_000
ISSUE_IN_BRANCH_RE = re.compile(r"#(\d{1,6})(?!\d)")
SESSION_ID_RE = re.compile(r"[A-Za-z0-9-]{1,64}")
HUB_TOPIC = "_hub"  # hub.HUB_KEY と同じ(hub の記録)
MAX_OPTIONS = 8
MAX_PERSONA_NOTE = persona.MAX_NOTE
STUCK_SCOPES = confirms.STUCK_SCOPES
PR_RE = re.compile(r"[1-9][0-9]{0,8}|https://[A-Za-z0-9._~-]+(?::[0-9]+)?(?:/[A-Za-z0-9._~-]+)+/pull/[1-9][0-9]{0,8}")
LEAD_ONLY = ("merge-request", "tell")  # 班員(PARALLEL_ROLE=child)からは断る


def _git(cwd: Path, *args: str) -> str:
    try:
        res = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return res.stdout.strip() if res.returncode == 0 else ""


def detect_project(cwd: Path, env: dict[str, str]) -> str:
    if env.get("BOARD_PROJECT"):
        return env["BOARD_PROJECT"]
    common = _git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common:
        return sanitize_key(Path(common).parent.name)
    top = _git(cwd, "rev-parse", "--show-toplevel")
    return sanitize_key(Path(top).name) if top else ""


def topic_from(branch: str, worktree_name: str) -> tuple[str, int | None]:
    """ブランチ名・worktree のフォルダ名から (題材のキー, issue 番号)。"""
    m = ISSUE_IN_BRANCH_RE.search(branch)
    if m:
        return m.group(1), int(m.group(1))
    m = LEADING_NUMBER_RE.match(worktree_name)
    if m:
        return m.group(1), int(m.group(1))
    return sanitize_key(branch.replace("/", "-")), None


def detect_topic(cwd: Path, env: dict[str, str]) -> tuple[str, int | None]:
    if env.get("BOARD_TOPIC"):
        topic = env["BOARD_TOPIC"]
        m = LEADING_NUMBER_RE.match(topic)
        return topic, (int(m.group(1)) if m and topic.isdigit() else None)
    branch = _git(cwd, "branch", "--show-current")
    top = _git(cwd, "rev-parse", "--show-toplevel")
    return topic_from(branch, Path(top).name if top else "")


def work_tree(cwd: Path) -> Path:
    """作業ツリーの根。git でなければ作業フォルダそのもの。"""
    top = _git(cwd, "rev-parse", "--show-toplevel")
    return Path(top) if top else cwd


def in_main_folder(cwd: Path) -> bool:
    """本体のフォルダ(worktree でない)か。hub はここで動く。"""
    git_dir = _git(cwd, "rev-parse", "--path-format=absolute", "--git-dir")
    common = _git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return bool(git_dir) and git_dir == common


def default_topic(cwd: Path, env: dict[str, str]) -> str | None:
    """本体のフォルダで --topic が無いときの題材: 班のリーダーは自分の行、ほかは hub の行。"""
    if env.get("BOARD_TOPIC") or not in_main_folder(cwd):
        return None
    team = env.get("PARALLEL_TEAM")
    if env.get("PARALLEL_ROLE") == "lead" and team in teams.TEAMS:
        return leads.topic_of(team)
    return HUB_TOPIC


def stuck_entry(args: argparse.Namespace, env: dict[str, str]) -> dict:
    """詰まった 1 件。board で返事ができるように、名前と出したセッションを残す。種類は指定したときだけ。"""
    if args.kind is not None and args.kind not in STUCK_SCOPES:
        raise ValueError(f"--kind は {' / '.join(STUCK_SCOPES)} のどれか: {args.kind!r}")
    entry = {"kind": "stuck", "stuck_id": f"stuck-{secrets.token_hex(5)}", "text": one_line(args.text),
             "session_id": env.get("CLAUDE_CODE_SESSION_ID", "")}
    return {**entry, "scope": args.kind} if args.kind else entry


def merge_entry(pr: str) -> dict:
    if not PR_RE.fullmatch(pr):
        raise ValueError(f"PR は https の …/pull/<番号> か、正の番号: {pr!r}")
    return {"kind": "merge_request", "request_id": f"mr-{secrets.token_hex(5)}", "pr": pr}


def build_ask(args: argparse.Namespace, cwd: Path, env: dict[str, str]) -> dict:
    """確認 1 件。選択肢と推奨(1 から数える)、質問した本人(セッション ID と作業フォルダ)を添える。"""
    options = [one_line(o) for o in args.option or []]
    if len(options) > MAX_OPTIONS:
        raise ValueError(f"選択肢は {MAX_OPTIONS} 個まで")
    if args.recommend is not None and not 1 <= args.recommend <= len(options):
        raise ValueError("--recommend は選択肢の番号(1 から)")
    entry = {"kind": "ask", "ask_id": secrets.token_hex(4), "text": one_line(args.text), "options": options,
             "recommend": args.recommend, "cwd": str(cwd)}
    sid = env.get("CLAUDE_CODE_SESSION_ID", "")
    return {**entry, "session_id": sid} if SESSION_ID_RE.fullmatch(sid) else entry


def print_answers(root: Path, project: str, env: dict[str, str]) -> int:
    """自分(このセッション)の確認と答え。セッション ID が分からなければ、そのプロジェクトの確認を全部。"""
    sid = env.get("CLAUDE_CODE_SESSION_ID", "")
    shown = 0
    for (proj, _topic), lines in sorted(records.read_all(root).items()):
        if proj != project:
            continue
        answers = {x.get("ask_id"): x for x in lines if x.get("kind") == "answer"}
        for ask in (x for x in lines if x.get("kind") in ("ask", "stuck")):
            if sid and ask.get("session_id") and ask["session_id"] != sid:
                continue
            key = ask.get("ask_id") or confirms.stuck_id(ask)
            got = answers.get(key)
            text = f"詰まった: {ask.get('text')}" if ask["kind"] == "stuck" else ask.get("text")
            print(f"{key} {text} → {got.get('answer') if got else '(まだ答えが無い)'}")
            shown += 1
    if not shown:
        print("flow: 確認の記録が無い")
    return 0


def read_draft(path: str) -> dict:
    """PR 案・issue 案のファイル。1 行目がタイトル(先頭の # は取る)、残りが本文。"""
    data = Path(path).read_bytes()
    if len(data) > MAX_DRAFT_BYTES:
        raise ValueError(f"案のファイルが大きすぎる({len(data)} バイト)")
    text = data.decode("utf-8")
    first, _, rest = text.lstrip().partition("\n")
    title = first.lstrip("#").strip()
    if not title:
        raise ValueError("案の 1 行目(タイトル)が空")
    draft_id = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    return {"draft_id": draft_id, "title": title, "body": rest.strip("\n")}


def one_line(text: str) -> str:
    line = " ".join(text.split())
    if not line:
        raise ValueError("文が空")
    return line[:MAX_TEXT]


def parse_links(values: list[str] | None) -> dict[str, str]:
    links: dict[str, str] = {}
    for v in values or []:
        name, sep, url = v.partition("=")
        if not sep or not name.strip() or not url.strip():
            raise ValueError(f"--link は 名前=URL の形: {v!r}")
        links[name.strip()] = url.strip()
    return links


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="flow", description="dev-flow の記録に 1 件足す")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--project", help="プロジェクト名(既定: 作業フォルダから)")
        sp.add_argument("--topic", help="題材のキー(既定: ブランチ名の #N など)")
        sp.add_argument("--issue", type=int, help="issue 番号(既定: 題材のキーから)")

    sp = sub.add_parser("step", help="段階が変わった")
    sp.add_argument("stage")
    sp.add_argument("--title", help="題(issue の無い題材で表に出す名前)")
    common(sp)
    sp = sub.add_parser("report", help="報告(1 行)")
    sp.add_argument("text")
    sp.add_argument("--link", action="append", metavar="名前=URL", help="成果物・プレビューの URL")
    sp.add_argument("--check", action="store_true", help="PM が要件と照らした結果(子が先へ進んだ印にしない)")
    common(sp)
    sp = sub.add_parser("stuck", help="詰まった")
    sp.add_argument("text")
    sp.add_argument("--kind", help=f"詰まりの種類({' / '.join(STUCK_SCOPES)})")
    common(sp)
    sp = sub.add_parser("merge-request", help="PM にマージを頼む")
    sp.add_argument("pr", help="PR の URL か番号")
    common(sp)
    sp = sub.add_parser("tell", help="PM から班のリーダーへの連絡")
    sp.add_argument("team", help=f"班({' / '.join(teams.TEAMS)})")
    sp.add_argument("text")
    sp.add_argument("--project", help="プロジェクト名(既定: 作業フォルダから)")
    sp = sub.add_parser("test-request", help="仕様ができた。hub にテストケース(ルールと例)を頼む")
    sp.add_argument("spec", help="spec のパス(作業ツリーからの相対)")
    common(sp)
    sp = sub.add_parser("ask", help="ユーザーへの確認(board で答えられる)")
    sp.add_argument("text")
    sp.add_argument("--option", action="append", metavar="選択肢", help="選択肢(何度でも)")
    sp.add_argument("--recommend", type=int, metavar="番号", help="推奨する選択肢の番号(1 から)")
    common(sp)
    sp = sub.add_parser("persona", help="子の性格(口調と説明)")
    sp.add_argument("tone", help=f"口調({' / '.join(persona.TONES)})")
    sp.add_argument("note", nargs="?", help=f"性格の説明({persona.MAX_NOTE} 字まで)")
    common(sp)
    sp = sub.add_parser("team", help="自分の班")
    sp.add_argument("team", help=f"班({' / '.join(teams.TEAMS)})")
    common(sp)
    sp = sub.add_parser("withdraw", help="案を取り下げる(承認を通さずに済ませた・要らなくなった)")
    sp.add_argument("draft_id")
    sp.add_argument("--reason", help="理由(1 行)")
    common(sp)
    sp = sub.add_parser("say", help=f"性格に寄せたひとこと({persona.MAX_SAY} 字まで)")
    sp.add_argument("text")
    sp.add_argument("--scene", help=f"書いた場面({' / '.join(persona.SCENES)})")
    common(sp)
    sp = sub.add_parser("speech", help=f"会話への短い返事({persona.MAX_SPEECH} 字まで。目安は 1〜2 文・60 字)")
    sp.add_argument("text")
    sp.add_argument("--reply-to", dest="reply_to", help="どの発言への返事か(board の指示の ID。i-…)")
    common(sp)
    sp = sub.add_parser("status", help="いまの調子(状態・気分・一言)")
    sp.add_argument("state", nargs="?", help=f"状態({' / '.join(feeling.STATES)})")
    sp.add_argument("--mood", help="気分")
    sp.add_argument("--note", help="一言")
    common(sp)
    sp = sub.add_parser("answers", help="自分の確認への答えを読む")
    sp.add_argument("--project", help="プロジェクト名(既定: 作業フォルダから)")
    for name in ("pr-draft", "issue-draft"):
        sp = sub.add_parser(name, help=f"{name.split('-')[0].upper()} 案(1 行目がタイトル)")
        sp.add_argument("file")
        common(sp)
    return p


def with_draft(entry: dict, lines: list[dict], where: str) -> dict:
    """取り下げに、案の種類と題を添える。その題材に案が無ければ ValueError(題材の取り違えに気づけるように)。"""
    draft = next((x for x in reversed(lines) if x.get("kind") in DRAFT_KINDS and x.get("draft_id") == entry["draft_id"]),
                 None)
    if draft is None:
        raise ValueError(f"{where} にその案が無い: {entry['draft_id']}(hub の案なら本体のフォルダで、子の案なら --topic <番号>)")
    return {**entry, "draft_kind": draft["kind"], "title": str(draft.get("title", ""))}


def build_entry(args: argparse.Namespace, cwd: Path, env: dict[str, str]) -> dict:
    if args.cmd == "step":
        entry = {"kind": "step", "stage": stages.normalize(args.stage)}
        return {**entry, "title": one_line(args.title)} if args.title else entry
    if args.cmd == "report":
        entry = {"kind": "report", "text": one_line(args.text), **({"check": True} if args.check else {})}
        links = parse_links(args.link)
        return {**entry, "links": links} if links else entry
    if args.cmd == "stuck":
        return stuck_entry(args, env)
    if args.cmd == "merge-request":
        return merge_entry(args.pr)
    if args.cmd == "tell":
        return {"kind": "tell", "tell_id": f"tell-{secrets.token_hex(5)}", "text": one_line(args.text)}
    if args.cmd == "test-request":  # hub が書く先(作業ツリー)と読む spec を残す
        return {"kind": "test_request", "request_id": f"tr-{secrets.token_hex(5)}", "spec": one_line(args.spec),
                "worktree": str(work_tree(cwd))}
    if args.cmd == "ask":
        return build_ask(args, cwd, env)
    if args.cmd == "persona":
        return {"kind": "persona", "tone": persona.check_tone(args.tone), "note": persona.check_note(args.note)}
    if args.cmd == "status":
        return {"kind": "status", "state": feeling.check_state(args.state), "mood": feeling.check_mood(args.mood),
                "note": feeling.check_note(args.note)}
    if args.cmd == "team":
        return {"kind": "team", "team": teams.check_team(args.team)}
    if args.cmd == "withdraw":  # 題は main で添える(記録を読むため)
        entry = {"kind": "withdraw", "draft_id": one_line(args.draft_id)}
        return {**entry, "reason": one_line(args.reason)} if args.reason else entry
    if args.cmd == "say":  # 段階は main で添える(記録を読むため)
        entry = {"kind": "say", "text": persona.check_say(args.text)}
        return {**entry, "scene": persona.check_scene(args.scene)} if args.scene is not None else entry
    if args.cmd == "speech":
        entry = {"kind": "speech", "text": persona.check_speech(args.text)}
        return {**entry, "reply_to": records.check_key(args.reply_to, "返事の相手(--reply-to)")} if args.reply_to else entry
    kind = "pr_draft" if args.cmd == "pr-draft" else "issue_draft"
    return {"kind": kind, **read_draft(args.file)}


def main(argv: list[str] | None = None, cwd: Path | None = None, env: dict[str, str] | None = None) -> int:
    env = dict(os.environ) if env is None else env
    cwd = Path.cwd() if cwd is None else cwd
    argv = sys.argv[1:] if argv is None else argv
    root = Path(env.get("BOARD_ROOT") or records.DEFAULT_ROOT).expanduser()
    if argv and argv[0] in bug_cli.COMMANDS:  # dev-flow へのバグ報告(題材の記録ではない)
        return bug_cli.run(argv, root, detect_project(cwd, env), env.get("BOARD_TOPIC") or None, cwd)
    args = build_parser().parse_args(argv)
    try:
        project = args.project or detect_project(cwd, env)
        if args.cmd == "answers":
            return print_answers(root, records.check_key(project, "プロジェクト名"), env)
        if args.cmd in LEAD_ONLY and env.get("PARALLEL_ROLE") == "child":
            raise ValueError(f"flow {args.cmd} は班員からは使えない(リーダーか PM が使う)")
        if args.cmd == "tell":
            given = leads.topic_of(teams.check_team(args.team))
        else:
            given = args.topic or default_topic(cwd, env)
        topic, issue = (given, None) if given else detect_topic(cwd, env)
        if given and given.isdigit():
            issue = int(given)
        if args.cmd != "tell" and args.issue is not None:
            issue = args.issue
        if leads.team_of_key(topic):  # リーダーの行は番号を持たない
            issue = None
        if not project or not topic:
            raise ValueError("プロジェクトか題材が決まらない。--project と --topic で渡してください")
        entry = build_entry(args, cwd, env)
        if entry["kind"] == "withdraw":
            entry = with_draft(entry, records.read(root, project, topic), f"{project}/{topic}")
        if entry["kind"] == "say":  # 書いた時点の段階 = この題材の記録の最後の step(無ければ null)
            entry = {**entry, "stage": rows.last_step(records.read(root, project, topic))}
        if issue is not None:
            entry = {**entry, "issue": issue}
        if env.get("BOARD_BY"):
            entry = {**entry, "by": env["BOARD_BY"]}
        records.append(root, project, topic, entry)
    except (ValueError, OSError) as exc:
        print(f"flow: {exc}", file=sys.stderr)
        return 1 if args.cmd == "team" and isinstance(exc, ValueError) else 2
    print(f"flow: {project}/{topic} に {entry['kind']} を記録した")
    return 0


if __name__ == "__main__":
    sys.exit(main())
