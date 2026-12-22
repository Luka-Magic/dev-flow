#!/usr/bin/env python3
"""見本データ: 架空のプロジェクトの記録・質問票・GitHub の一覧・セッション・使用量を一時フォルダに作る。

  python3 demo_data.py <フォルダ>

作るもの(demo.sh がこの置き場所を環境変数で board に渡す):
  devflow/records/ devflow/usage/   記録と使用量(BOARD_ROOT)
  sessions/                         セッション一覧(BOARD_SESSIONS_DIR)
  grill/                            質問票(demo_grill.py が配信する)
  gh.json                           GitHub の一覧の見本(BOARD_GH_FIXTURE)
  config.json                       設定(BOARD_CONFIG)
セッションの pid には 1 番(いつも生きている)を使い、生きているセッションに見せる。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

NOW = time.time()
WORK = "/srv/demo-work"   # 架空の作業フォルダ。main で一時フォルダの中に置き直す


def ts(minutes_ago: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(NOW - minutes_ago * 60))


def write_json(path: Path, doc: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def write_records(root: Path, project: str, topic: str, lines: list[dict], append: bool = False) -> None:
    path = root / "devflow" / "records" / project / f"{topic}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a" if append else "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))


def step(stage: str, ago: float, **kw) -> dict:
    return {"ts": ts(ago), "kind": "step", "stage": stage, **kw}


def report(text: str, ago: float, **kw) -> dict:
    return {"ts": ts(ago), "kind": "report", "text": text, **kw}


PR_BODY = """## 変更
- 表をまとめて 1 冊のブックに書き出す
- 書き出しの設定を保存する

## テスト
- 書き出しのテスト 12 件が通る

Closes #49"""


# Markdown の描き方を確かめる見本。危ない文字列(script、javascript: のリンク、HTML)は文字のまま出るはず
README_PR_BODY = """## 変更
- 手順の誤字を **3 か所**直す
  - `install.sh` の引数の説明
  - 見出しの typo
- 古いリンクを [手順のページ](https://example.com/docs) に替える

### 確かめたこと
1. 手順どおりに `make demo` が通る
2. リンク切れが無い

- [x] 誤字を直した
- [ ] スクリーンショットを撮り直す

| 場所 | 前 | 後 |
|---|---|---|
| 手順 2 | instal | install |
| 手順 5 | recieve | receive |

```sh
./install.sh --dry-run
```

<script>alert("x")</script> と [危ないリンク](javascript:alert(1)) は文字のまま出る。<b>太字のタグ</b>も効かない。"""

def records(root: Path) -> None:
    write_records(root, "sample_app", "35", [
        step("plan", 300, issue=35), report("計画の質問票を出した", 299, issue=35),
        step("spec", 200, issue=35), step("ticket", 150, issue=35),
        step("test_review", 40, issue=35), report("ルール 9 件の質問票を出した", 25, issue=35)])
    write_records(root, "sample_app", "49", [
        step("plan", 900, issue=49), step("spec", 700, issue=49), step("test_review", 600, issue=49),
        step("briefing", 400, issue=49), step("implement", 300, issue=49), step("review", 20, issue=49),
        report("PR 案を送った。CI 待ち", 4, issue=49, links={"プレビュー": "http://127.0.0.1:5173/"}),
        {"ts": ts(4), "kind": "pr_draft", "draft_id": "a1b2c3d4e5f6", "title": "feat: 表を 1 冊のブックにまとめて書き出す",
         "body": PR_BODY, "issue": 49}])
    write_records(root, "sample_app", "52", [
        step("plan", 15, issue=52), report("計画の質問票を作っている", 2, issue=52)])
    write_records(root, "sample_app", "fix-readme", [
        step("review", 30, title="README の誤字を直す"), report("PR 案を送った", 8),
        {"ts": ts(8), "kind": "pr_draft", "draft_id": "0f9e8d7c6b5a", "title": "docs: README の誤字を直す",
         "body": README_PR_BODY}])
    write_records(root, "sample_app", "30", [step("done", 3000, issue=30)])
    write_records(root, "notes_site", "8", [
        step("plan", 500, issue=8, title="タグで絞り込む"), step("spec", 300, issue=8),
        step("briefing", 50, issue=8),
        report("実装前の説明を出した", 45, issue=8, links={"実装前の説明": "http://127.0.0.1:8787/demo-brief-tags.html"})])
    write_records(root, "sample_app", "_lead-design", [report("班員を 1 人起動した(#52)", 6)])
    write_records(root, "notes_site", "12", [step("plan", 20, issue=12, title="検索を速くする")])
    write_records(root, "old_tool", "3", [step("spec", 60, issue=3, title="設定の読み込みを直す")])
    # hub が聞いている全体の確認 2 件と、子の題材への確認 1 件(flow ask の記録)
    hub_sid, cwd = "demo-sample_app_hub", f"{WORK}/sample_app"
    write_records(root, "sample_app", "_hub", [
        {"ts": ts(14), "kind": "ask", "ask_id": "a1c0ffee", "text": "次の版は #53 と #54 のどちらから始めるか",
         "options": ["#53 列幅", "#54 書き出しの形式"], "recommend": 1, "session_id": hub_sid, "cwd": cwd},
        {"ts": ts(12), "kind": "ask", "ask_id": "b2c0ffee", "text": "版の名前の付け方を決めたい。`v2.1` の形か、**日付**の形か、案はあるか",
         "options": [], "recommend": None, "session_id": hub_sid, "cwd": cwd},
        # hub が出した issue 案(承認すると、hub が GitHub に作る)
        {"ts": ts(10), "kind": "issue_draft", "draft_id": "1ssue0d4af7a", "title": "表の印刷で見出しを毎ページに出す",
         "body": "## 困っていること\n- 長い表を印刷すると、2 ページ目から見出しが無い\n\n## やること\n- 印刷のときだけ `thead` を毎ページに出す\n\n"
                 "## 受け入れ\n- [ ] 3 ページの表で、どのページにも見出しがある"}])
    write_records(root, "sample_app", "35", [
        {"ts": ts(20), "kind": "ask", "ask_id": "c3c0ffee", "text": "空のセルを保存するとき、0 にするか空のままにするか",
         "options": ["0 にする", "空のまま"], "recommend": 2, "session_id": "demo-sample-35",
         "cwd": f"{WORK}/sample_app/.claude/worktrees/35-cell-edit", "issue": 35}], append=True)
    write_records(root, "notes_site", "dark-theme", [
        step("implement", 90, title="暗い配色を足す"),
        {"ts": ts(12), "kind": "stuck", "stuck_id": "stuck-d4rk7e3e", "text": "配色のトークンが 2 か所にある。どちらを正にするか決めてほしい"}])
    # 画面から送った指示と、配達係が届けた記録(子は transcript で返事をしている)
    write_records(root, "sample_app", "35", [
        {"ts": ts(7), "kind": "instruct", "deliver_id": "i-5a5a5a5a5a5a", "text": "確認の答えを待つあいだに、先に保存のテストを直して"},
        {"ts": ts(7), "kind": "sent", "for": "i-5a5a5a5a5a5a", "to": "session", "sent_at": NOW - 7 * 60,
         "text": "確認の答えを待つあいだに、先に保存のテストを直して", "delivered": True, "via": "courier", "error": None}],
        append=True)


TALK = {  # 見本のセッションの発言(transcript)。(何分前, 文)
    "sample_app_hub": [
        (40, "#49 の PR 案を確かめました。本文は記録のとおりで、CI の設定も変えていません。"),
        (2, ("## 次の版の進め方\n\n#53(列幅)と #54(書き出しの形式)が空いています。\n\n- #53 は小さく、今日中に PR まで行けます\n"
             "- #54 は形式を 2 つ足すので、仕様の質問票から始めます\n\nどちらから始めますか? 推奨は **#53** です。")),
    ],
    "sample-35": [
        (30, "セルの編集のルールを 9 件にまとめて、テストレビューの質問票を出しました。"),
        (20, "空のセルの扱いだけ決まらないので、確認を出しました(0 にするか、空のままか)。"),
        (4, ("保存のテストを先に直しました。\n\n- `save_cell` の空文字を `None` にそろえた\n- テストは 14 件すべて通る\n\n"
             "空のセルの答えが来たら、`render` のほうも合わせます。")),
    ],
    "sample-49": [(4, "PR 案を出しました。CI の結果を待っています。")],
    "sample-52": [(1, "印刷の余白の計画を書いています。用紙の向きごとに 2 つの案を比べます。")],
    "sample-56": [(16, "実装前の説明を出しました。回答が届くまで待ちます。\n\n説明では、見出しを `position: sticky` で固定する案を推しています。")],
    "notes-dark-theme": [(12, "配色のトークンが `theme.css` と `tokens.json` の 2 か所にあります。どちらを正にするか決めてもらうまで止めます。")],
}


def transcripts(root: Path) -> None:
    """見本の transcript: <置き場所>/<作業フォルダを変換した名前>/<セッション ID>.jsonl(アシスタントの文と道具の呼び出し)。"""
    import re

    cwds = {d["name"]: d["cwd"] for d in session_docs()}
    for name, said in TALK.items():
        folder = root / "transcripts" / re.sub(r"[^A-Za-z0-9]", "-", cwds[name])
        folder.mkdir(parents=True, exist_ok=True)
        first = max((ago for ago, _ in said), default=0) + 2  # いまの作業を始めた時刻(Working 12m の元)
        lines = [{"type": "user", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - first * 60)),
                  "message": {"role": "user", "content": "続けて"}}]
        for i, (ago, text) in enumerate(said):
            at = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - ago * 60))
            lines.append({"type": "assistant", "timestamp": at,
                          "message": {"id": f"msg-{name}-{i}", "content": [{"type": "text", "text": text}]}})
            lines.append({"type": "assistant", "timestamp": at,  # 道具の中身は画面に出ない
                          "message": {"id": f"msg-{name}-{i}", "content": [{"type": "tool_use", "name": "Bash",
                                                                            "input": {"command": "ls"}}]}})
        (folder / f"demo-{name}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines),
                                                  encoding="utf-8")


def github(root: Path) -> None:
    def issue(n: int, title: str, state: str = "OPEN", team: str | None = None) -> dict:
        labels = [{"name": f"team:{team}"}] if team else []  # 班は issue のラベル team:<班> でも決まる(#35)
        return {"number": n, "title": title, "state": state, "labels": labels,
                "url": f"https://github.com/example/sample_app/issues/{n}"}

    write_json(root / "gh.json", {"sample_app": {
        "issues": [issue(30, "用語の一覧を見る", "CLOSED"), issue(31, "差分の表示", "CLOSED"), issue(35, "セルの編集"),
                   issue(49, "1 冊のブックにまとめる"), issue(52, "印刷の余白", team="design"), issue(53, "列幅をそろえる"),
                   issue(54, "書き出しの形式を増やす", team="research"), issue(56, "表の見出しを固定する")],
        "prs": [{"number": 60, "title": "feat: 差分の表示", "state": "MERGED", "headRefName": "feat/#31-diff", "body": "",
                 "url": "https://github.com/example/sample_app/pull/60",
                 "statusCheckRollup": [{"status": "COMPLETED", "conclusion": "SUCCESS"}]},
                {"number": 61, "title": "docs: README の誤字", "state": "OPEN", "headRefName": "chore/fix-readme",
                 "body": "", "url": "https://github.com/example/sample_app/pull/61",
                 "statusCheckRollup": [{"status": "COMPLETED", "conclusion": "SUCCESS"},
                                       {"status": "COMPLETED", "conclusion": "FAILURE"}]}],
    }})


def sheet_html(topic: str, title: str) -> str:
    return f"""<!DOCTYPE html><html lang="ja"><head><meta charset="UTF-8"><title>{title}</title>
<style>body{{background:#1c1a17;color:#ebe6dc;font-family:"IBM Plex Sans JP",sans-serif;padding:24px;line-height:1.6}}
.q{{border:1px solid #3a3730;border-radius:8px;padding:16px;margin:12px 0}}label{{display:block;margin:6px 0}}
button{{background:#e27a52;color:#1c1a17;border:0;border-radius:6px;padding:8px 16px;font-weight:600;cursor:pointer}}
button:focus-visible{{outline:2px solid #e27a52;outline-offset:2px}}img{{max-width:240px;border-radius:6px}}</style></head>
<body><h1 style="font-size:18px">{title}</h1><p>見本の質問票(demo)。board の中継ごしに開いている。</p>
<div class="q"><b>Q1 書き出しの形式はどれにするか</b>
<label><input type="radio" name="q1" value="a" checked> 1 冊のブック</label>
<label><input type="radio" name="q1" value="b"> シートごとのファイル</label>
<img src="assets/{topic}/fig.svg" alt="見本の図"></div>
<label>メモ <textarea id="memo" rows="2" style="width:100%"></textarea></label>
<button id="go" type="button">送信</button> <span id="st"></span>
<script>document.getElementById("go").onclick=function(){{fetch("/submit",{{method:"POST",headers:{{"Content-Type":"application/json"}},
body:JSON.stringify({{topic:"{topic}",round:1,answers:{{q1:document.querySelector("input:checked").value}}}})}})
.then(function(r){{document.getElementById("st").textContent=r.ok?"送信した":"送れなかった";
window.parent.postMessage({{type:"grill-submitted",topic:"{topic}",round:1}},location.origin);}});}};</script></body></html>"""


def grill(root: Path) -> None:
    g = root / "grill"
    topics = [
        ("35-cell-edit-rules", "#35 セルの編集 — テストレビュー", "test-review", "sample_app", 35, "waiting"),
        ("49-export-plan", "#49 1 冊のブックにまとめる — 計画", "計画", "sample_app", 49, "done"),
        ("sample-app-56-sticky-header", "#56 表の見出しを固定する — 計画", "計画", "sample_app", 56, "done"),
        # 届いていない回答(見張りが届け直す): #8 は子へ、#53 は子がいないので hub へ、#12 は子も hub もいない
        ("8-tags-rules", "#8 タグで絞り込む — テストレビュー", "test-review", "notes_site", 8, "answered"),
        ("53-column-width-plan", "#53 列幅をそろえる — 計画", "計画", "sample_app", 53, "answered"),
        ("12-faster-search-plan", "#12 検索を速くする — 計画", "計画", "notes_site", 12, "answered"),
        ("52-print-margin-plan", "#52 印刷の余白 — 計画", "計画", "sample_app", 52, "answered"),
        ("sample-next-version", "次の版で何を作るかの相談", "計画", "sample_app", None, "waiting"),
        ("naming-ideas", "名前の候補", None, None, None, "waiting"),
    ]
    state = []
    for topic, title, kind, project, issue, st in topics:
        (g / f"grill-{topic}.html").parent.mkdir(parents=True, exist_ok=True)
        (g / f"grill-{topic}.html").write_text(sheet_html(topic, title), encoding="utf-8")
        fig = g / "assets" / topic / "fig.svg"
        fig.parent.mkdir(parents=True, exist_ok=True)
        fig.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60"><rect width="240" height="60" '
                       'rx="6" fill="#24221e" stroke="#e27a52"/><text x="16" y="36" fill="#ebe6dc" font-size="14">'
                       'fig</text></svg>', encoding="utf-8")
        # 回答の時刻: 子が手を止めたあと(notes_site #8 は 44 分前に止まり、5 分前に回答が届いた)
        state.append({"topic": topic, "title": title, "kind": kind, "project": project, "issue": issue, "state": st,
                      "open_round": None if st == "done" else 1, "round_count": 1,
                      "updated_at": ts({"8-tags-rules": 5, "53-column-width-plan": 8, "12-faster-search-plan": 10,
                                        "sample-app-56-sticky-header": 1000}.get(topic, 30)), "version": "1",
                      "html_exists": True, "archived": False, "error": None})
    write_json(g / "state.json", {"generated_at": ts(0), "topics": state})
    # 回答済みの質問票の回答ファイル(見張りは、このファイルの時刻を回答の時刻として見る)
    import os
    for topic, ago in (("8-tags-rules", 5), ("53-column-width-plan", 8), ("12-faster-search-plan", 10)):
        answer = g / "answers" / f"{topic}-round-1.json"
        write_json(answer, {"topic": topic, "round": 1, "answers": {}, "received_at": ts(ago)})
        os.utime(answer, (NOW - ago * 60, NOW - ago * 60))
    brief = sheet_html("plan-tags", "実装前の説明: タグで絞り込む").replace(
        '<img src="assets/plan-tags/fig.svg" alt="見本の図">', "")
    (g / "demo-brief-tags.html").write_text(brief, encoding="utf-8")
    # 記録の無い子(board より前に始まった)の実装前の説明。名前の決まりは <日付>-plan-<番号>-<slug>.html、未回答
    sticky = sheet_html("plan-56-sticky-header", "#56 表の見出しを固定する: こうします").replace(
        '<img src="assets/plan-56-sticky-header/fig.svg" alt="見本の図">', "").replace(
        "<body>", '<body><form data-topic="plan-56-sticky-header" data-round="1" hidden></form>', 1)
    (g / time.strftime("%Y%m%d-plan-56-sticky-header.html", time.localtime(NOW))).write_text(sticky, encoding="utf-8")


def session_docs() -> list[dict]:
    stat = Path("/proc/1/stat").read_text()
    start = stat.rsplit(")", 1)[-1].split()[19]

    def sess(name: str, cwd: str, status: str, ago: float, **kw) -> dict:
        ms = int((NOW - ago * 60) * 1000)
        return {"pid": 1, "procStart": start, "sessionId": f"demo-{name}", "cwd": cwd, "name": name,
                "kind": "interactive", "status": status, "updatedAt": ms, "statusUpdatedAt": ms, **kw}

    wt = f"{WORK}/sample_app/.claude/worktrees"
    docs = [
        sess("sample-35", f"{wt}/35-cell-edit", "idle", 25),
        sess("sample-49", f"{wt}/49-export-book", "idle", 3),
        sess("sample-52", f"{wt}/52-print-margin", "busy", 0),
        sess("sample-56", f"{wt}/56-sticky-header", "idle", 960),  # 記録が無く、実装前の説明の回答待ち
        sess("sample-fix-readme", f"{wt}/fix-readme", "idle", 8),
        sess("sample_app_hub", f"{WORK}/sample_app", "idle", 2),
        sess("sample_app_hub-design-lead", f"{WORK}/sample_app", "idle", 6),  # デザイン班のリーダー(班の見出しのすぐ下に出る)
        sess("notes-8", f"{WORK}/notes_site/.claude/worktrees/8-tags", "idle", 44),
        sess("scratch", f"{WORK}/scratch", "busy", 0),
        sess("note-taking-ideas", f"{WORK}/ideas", "idle", 30),
        sess("reading-notes", f"{WORK}/reading", "idle", 120),
        sess("quick-fix", f"{WORK}/scratch2", "idle", 15),
        sess("no-usage", f"{WORK}/scratch3", "idle", 5),
        sess("notes-dark-theme", f"{WORK}/notes_site/.claude/worktrees/dark-theme", "idle", 12),  # 詰まって止まっている
    ]
    return docs


def sessions_and_usage(root: Path) -> None:
    docs = session_docs()
    for d in docs:
        write_json(root / "sessions" / f"{d['sessionId']}.json", d)
    pcts = {"sample-56": 38, "sample-35": 44, "sample-49": 72, "sample-52": 12, "sample-fix-readme": 21, "sample_app_hub": 35,
            "notes-8": 58, "scratch": 71, "note-taking-ideas": 18, "reading-notes": 64, "quick-fix": 9}
    for i, (name, pct) in enumerate(pcts.items()):
        write_json(root / "devflow" / "usage" / f"demo-{name}.json", {
            "written_at": NOW - (i + 1) * 60, "session_id": f"demo-{name}",
            "context_window": {"used_percentage": pct, "context_window_size": 1000000},
            "rate_limits": {"five_hour": {"used_percentage": 42, "resets_at": NOW + 3 * 3600},
                            "seven_day": {"used_percentage": 61, "resets_at": NOW + 3 * 86400}},
            "model": {"display_name": "Opus"}, "cwd": WORK})


def settings(root: Path) -> None:
    """sample_app は board で同時 6(空きがあり、見張りが hub へ空きを知らせる)。notes_site は未設定(見本のラッパーは無いので、効く数は 3)。"""
    write_json(root / "devflow" / "settings" / "sample_app.json", {"max_children_dev": 6})


def config(root: Path) -> None:
    write_json(root / "config.json", {
        "wrapper_glob": str(root / "no-wrappers" / "*-parallel.sh"),
        "hub_script_glob": str(root / "no-hub-scripts" / "*-hub.sh"),
        # 起動の道具は架空のパス(demo.sh は起動の部品を偽物にするので、実際には動かさない)
        "projects": {
            "sample_app": {"path": f"{WORK}/sample_app", "hub": "sample_app_hub", "repo": "example/sample_app",
                           "hub_command": ["/srv/demo-bin/sample_app-hub.sh"],
                           "wrapper": "/srv/demo-bin/sample_app-parallel.sh"},
            "notes_site": {"path": f"{WORK}/notes_site", "github": False, "hub": "notes_site_hub",
                           "hub_command": ["/srv/demo-bin/notes_site-hub.sh"],
                           "wrapper": "/srv/demo-bin/notes_site-parallel.sh"},
            "old_tool": {"path": f"{WORK}/old_tool", "github": False, "hub": "old_tool_hub"},
        },
    })


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(argv[0])
    global WORK
    WORK = str(root / "work")  # 作業ツリーの見本を置く(slug の初期値に使う)
    (root / "work" / "notes_site" / ".claude" / "worktrees" / "12-faster-search").mkdir(parents=True)
    (root / "work" / "sample_app" / ".claude" / "worktrees" / "56-sticky-header").mkdir(parents=True)
    for build in (records, github, grill, sessions_and_usage, transcripts, settings, config):
        build(root)
    print(f"demo data: {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
