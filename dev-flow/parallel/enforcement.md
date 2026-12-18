# 決めごとを強制する仕組み

スキルに書いた決めごとは、エージェントへのお願いにとどまる。並列運用では、破られると困る決めごとをフックで強制する。
この文書は、フックを直すとき、またはフックに止められた理由を知りたいときに読む。

## 層

| 層 | 何をする | 置き場所 |
|---|---|---|
| `PreToolUse` フック | 実行の前に止める。全員: main への push、ホストでのテスト実行、attribution 行、凍結済みテストケースの書き換え、この仕組み自体の書き換え。子だけ: issue・PR・ボードへの書き込み(`gh` も `curl` 経由も)、作業ツリーの外の編集、worktree と tmux の操作、回答ファイルの捏造 | `<repo>/.claude/settings.json` と `.claude/hooks/guard.py` |
| `PostToolUse` フック | 実行のあとに `git status` を見る。保護パスと凍結済みテストケースが変わっていたら `git checkout HEAD --` で戻す。シェル経由で `PreToolUse` をすり抜けた変更の担保である | `.claude/hooks/post-guard.py` |
| `SessionStart` フック | 役割(hub / 子)ごとの決めごとを、セッションの開始時に流し込む | `.claude/hooks/session-start.py` |
| agent 定義と `--agent` | 子の手順を system prompt の側に固定し、モデルを Opus にする。起動プロンプトには変数(作業ツリー、issue、報告先)だけを渡す | `.claude/agents/issue-worker.md`、`hub.md` |
| `check-pr.sh` | 子から来た PR 案を、hub が機械的に検証する | `parallel/check-pr.sh` |
| スキル `dev-flow` | 手順の説明書(正本) | `~/.claude/skills/dev-flow/` |

## 判定の決まり

- 役割は、作業ツリーの `.git` がファイルなら子と判定する。`PARALLEL_ROLE` で上書きできる。
- 仕組み自体を直すときは、`WORKFLOW_MAINTENANCE=1 claude` で起動する。
- Bash の判定は単語の一致ではなく、コマンドの構造を解析して行う。だから `grep pytest` は通り、`bash -c 'pytest ...'` は止まる。
- 雛形は birdlog の `.claude/hooks/` と `.claude/agents/` にある。共通部品は `_common.py`、自己テストは `test_guard.sh`。

## テストケースの凍結と、その鍵

`docs/test-cases/<stem>.md` は、hub が書いて凍結する(人の承認は取らない)。子は書かない・書き換えない。

**鍵(check-pr.sh)**: hub は `parallel/freeze-cases.sh` で凍結する。スクリプトはそのファイルだけをコミットし、中身の sha256 を `~/.agent/test-cases/<repo>/<stem>.sha256` に残す。`check-pr.sh` 3 は、ブランチ上の中身がこのハッシュと同じかを見る。違えば子が書き換えたとみなして差し戻す。

- 子は作業ツリーの外に書けないので、`~/.agent/test-cases/` の記録を作れない。`freeze-cases.sh` も、worktree の中や `PARALLEL_ROLE=child` からは断る。
- 記録の無い古い凍結ファイル(人が質問票で承認していたころのもの)は、従来の鍵で見る: `~/.agent/diagrams/answers/tr-<stem>-round-*.json` の更新時刻が、書き換えのコミットの区間に入っているか。

**フック(各プロジェクトの `.claude/hooks/`)**: 子の書き換えは `PreToolUse` と `PostToolUse` が止める・戻す。hub が凍結済みのファイルを書き直すときは、フックがまだ従来の鍵(`answers/tr-*` の再承認)で判定しているので止まる。フックを「hub は通す、子は通さない」に直すまでは、hub は書き直した中身を作業ツリーの外(スクラッチなど)に書き、`freeze-cases.sh <作業ツリー> docs/test-cases/<stem>.md <書いたファイル>` で写してコミットする(スクリプトが写してコミットするので、編集のフックを通らない)。

**時刻の扱いの食い違い(既知、従来の鍵だけ)**: `check-pr.sh` は作者時刻(`%at`)で比べる。rebase でコミット時刻(`%ct`)が更新されても、再承認が古く見えないようにするためである。一方、フック側(`_common.py`)はまだコミット時刻で比べている。
