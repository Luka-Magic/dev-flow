# #40 並列運用で board のプロジェクト名を揃える 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#40 / 仕様: `docs/specs/2026-12-22-project-name.md`
- seam: `parallel.sh` の CLI(`--max` / `--status` / `--dry-run <名前>`。環境変数で `PARALLEL_ROOT` `PARALLEL_PROJECT` `BOARD_ROOT` などを与える)/ `board/config.py` の `discover_projects(config, home)`(一時フォルダのラッパーから読む)
- 作成: 2026-12-22(hub)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

例の共通の前提: `PARALLEL_ROOT=<tmp>/dev-flow`(フォルダ名 `dev-flow`)、`BOARD_ROOT=<tmp>/board`。
#35 が先にマージされても、`max_children` は `max_children_dev` が無いときの開発の数として読まれるので、ここの例はそのまま通る。

## R1 parallel.sh は子の数の設定を、`PARALLEL_PROJECT` の名前の設定ファイルから読む  (リスク 高)
When `PARALLEL_PROJECT` が正しい名前で与えられると、parallel.sh は `<BOARD_ROOT>/settings/<PARALLEL_PROJECT>.json` の数を `PARALLEL_MAX` より優先して使う

| ID | 振る舞い | 入力 | 期待結果(`--max` の出力) | 分類 |
|---|---|---|---|---|
| R1-1 | board が書いた名前の設定を読む | `PARALLEL_PROJECT=dev-flow-board`、`PARALLEL_MAX=2`、`settings/dev-flow-board.json` = `{"max_children":5}` | `5（board の設定）` | 正常系 |
| R1-2 | フォルダ名の設定ファイルは読まない | R1-1 で `dev-flow-board.json` が無く、`settings/dev-flow.json` = `{"max_children":4}` | `2（PARALLEL_MAX）` | 異常系 |
| R1-3 | `PARALLEL_PROJECT` が無ければ今までどおりフォルダ名 | `PARALLEL_PROJECT` 未設定、`PARALLEL_MAX=2`、`settings/dev-flow.json` = `{"max_children":4}` | `4（board の設定）` | 正常系 |
| R1-4 | 空の `PARALLEL_PROJECT` は無いのと同じ | `PARALLEL_PROJECT=`(空)、R1-3 と同じ設定 | `4（board の設定）` | 境界値 |

## R2 使えない `PARALLEL_PROJECT` では、何もせずに止まる  (リスク 高)
If `PARALLEL_PROJECT` に英数字と `-` `_` 以外の文字があるか 80 字を超えるなら、then parallel.sh は `--max` `--status` `--dry-run` でも標準エラーに理由を出して終了コード 1 で止まり、フォルダ名に戻して続けない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R2-1 | 使えない文字は断る(`--max`) | `PARALLEL_PROJECT="dev flow"`、`--max` | 終了 1。標準エラーに理由。標準出力に `（board の設定）` も `（PARALLEL_MAX）` も出ない | 異常系 |
| R2-2 | パスの区切りも断る(`--dry-run`) | `PARALLEL_PROJECT="../x"`、`--dry-run 7-foo` | 終了 1。起動行も指示も出ない。worktree もブランチも作られない | 異常系 |
| R2-3 | `--status` も断る | `PARALLEL_PROJECT="a/b"`、`--status` | 終了 1 | 異常系 |
| R2-4 | 80 字ちょうどは通る | `PARALLEL_PROJECT` = `a` を 80 個、`--max` | 終了 0 | 境界値 |
| R2-5 | 81 字は断る | `PARALLEL_PROJECT` = `a` を 81 個、`--max` | 終了 1 | 境界値 |
| R2-6 | フォルダ名を使うときは検査しない | `PARALLEL_PROJECT` 未設定、`PARALLEL_ROOT=<tmp>/my.repo`(`.` 入り)、`--max` | 終了 0(今までどおり数が出る) | 例外 |

## R3 子を起動するとき、`BOARD_PROJECT` にプロジェクト名を渡す  (リスク 高)
When parallel.sh が子を起動すると、子の環境の `BOARD_PROJECT` はプロジェクト名で、起動する側の `BOARD_PROJECT` は上書きされる

| ID | 振る舞い | 入力 | 期待結果(`--dry-run 7-foo` の起動行) | 分類 |
|---|---|---|---|---|
| R3-1 | プロジェクト名を渡す | `PARALLEL_PROJECT=dev-flow-board` | 起動行に `BOARD_PROJECT=dev-flow-board` がある | 正常系 |
| R3-2 | `PARALLEL_PROJECT` が無ければフォルダ名を渡す | `PARALLEL_PROJECT` 未設定 | 起動行に `BOARD_PROJECT=dev-flow` がある | 正常系 |
| R3-3 | 起動する側の値で上書きされない | `PARALLEL_PROJECT=dev-flow-board`、起動する側の環境に `BOARD_PROJECT=other` | 起動行の `BOARD_PROJECT` は `dev-flow-board`。`BOARD_PROJECT=other` は無い | 例外 |

## R4 子への指示に、質問票の `project` を書く決まりが入る  (リスク 中)
Ubiquitous: parallel.sh が子に渡す指示には、agent 定義の有無によらず「質問票の JSON には `"project": "<プロジェクト名>"` を書く」が入る

| ID | 振る舞い | 入力 | 期待結果(`--dry-run 7-foo` の渡す指示) | 分類 |
|---|---|---|---|---|
| R4-1 | 決まりとプロジェクト名が入る | `PARALLEL_PROJECT=dev-flow-board`、agent 定義なし | 指示に `"project": "dev-flow-board"` が入る | 正常系 |
| R4-2 | agent 定義があるときの最初の指示にも入る | R4-1 で agent 定義あり(`kickoff_for` を使う形) | 指示に `"project": "dev-flow-board"` が入る | 正常系 |
| R4-3 | フォルダ名を使うときはフォルダ名が入る | `PARALLEL_PROJECT` 未設定 | 指示に `"project": "dev-flow"` が入る | 正常系 |

## R5 tmux のセッション名はプロジェクト名とは別のまま  (リスク 低)
Ubiquitous: `PARALLEL_SESSION` の既定は `PARALLEL_PROJECT` によらずフォルダ名である

| ID | 振る舞い | 入力 | 期待結果(`--dry-run 7-foo` の起動行) | 分類 |
|---|---|---|---|---|
| R5-1 | プロジェクト名はセッション名に使わない | `PARALLEL_PROJECT=dev-flow-board`、`PARALLEL_SESSION` 未設定 | tmux のセッションが `dev-flow`(`dev-flow-board` ではない) | 境界値 |
| R5-2 | 決めたセッション名はそのまま | `PARALLEL_PROJECT=x`、`PARALLEL_SESSION=s1` | tmux のセッションが `s1` | 正常系 |

## R6 board はラッパーの `PARALLEL_PROJECT` をプロジェクトの名前に使う  (リスク 高)
When ラッパーに `export PARALLEL_PROJECT=...` があると、`discover_projects` はその値をプロジェクトの名前にし、無ければフォルダ名、使えない名前ならそのラッパーのプロジェクトを出さない

| ID | 振る舞い | 入力(一時フォルダのラッパー) | 期待結果(`discover_projects` のキー) | 分類 |
|---|---|---|---|---|
| R6-1 | ラッパーの名前を使う | `export PARALLEL_ROOT=$HOME/ai/dev-flow` と `export PARALLEL_PROJECT="dev-flow-board"` | キーが `dev-flow-board`。`dev-flow` は無い。`path` は `<home>/ai/dev-flow` | 正常系 |
| R6-2 | 無ければフォルダ名 | `PARALLEL_PROJECT` の行なし | キーが `dev-flow` | 正常系 |
| R6-3 | `${VAR:-既定}` は既定を使う | `export PARALLEL_PROJECT="${PARALLEL_PROJECT:-dev-flow-board}"` | キーが `dev-flow-board` | 境界値 |
| R6-4 | `$` が残る値は読まず、フォルダ名にする | `export PARALLEL_PROJECT="$NAME"` | キーが `dev-flow` | 異常系 |
| R6-5 | 使えない名前ならそのラッパーのプロジェクトを出さない | `export PARALLEL_PROJECT="dev flow"` | `dev flow` も `dev-flow` も無い | 異常系 |
| R6-6 | 名前はプロジェクトの項目に入らない | R6-1 | 値の dict に `dev-flow-board` という値を持つ `project` などの項目が増えない(項目は `PARALLEL_PROJECT` が無いときと同じ集合) | 例外 |

## R7 board の設定ファイルの `projects` は、ラッパーの名前より優先する  (リスク 中)
While `config.json` の `projects` に同じフォルダを指す項目があるとき、`discover_projects` はラッパーの名前ではなく設定の名前に寄せる

| ID | 振る舞い | 入力 | 期待結果(キー) | 分類 |
|---|---|---|---|---|
| R7-1 | 同じフォルダなら設定の名前に寄せる | ラッパー `PARALLEL_PROJECT=dev-flow-board`、設定 `projects: {"df": {"path": "~/ai/dev-flow"}}` | キーが `df` だけ。`dev-flow-board` は無い。ラッパーの項目(`wrapper` など)は `df` に入る | 例外 |
| R7-2 | 名前が同じならそのまま 1 つ | ラッパー `PARALLEL_PROJECT=dev-flow-board`、設定 `projects: {"dev-flow-board": {"hub": "h"}}` | キーが `dev-flow-board` 1 つで、`hub` が `h`、`wrapper` がある | 正常系 |
