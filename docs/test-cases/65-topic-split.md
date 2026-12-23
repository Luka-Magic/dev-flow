# #65 番号の無い子の作業を、board の 1 行にまとめる 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#65 / 仕様: `docs/specs/65-topic-split.md`
- seam:
  - `flow.main([...], cwd=…, env=…)` と、`BOARD_ROOT` に書かれた記録(`records.read`)の題材と `issue`。
  - `collect.Collector(...).inputs()` の材料(生きているセッション・子の窓・記録)を渡した `compose.compose(data)` の行(題材のキー・`issue`・`sessions`・`launch`)。
  - 本物の git の作業ツリーを一時フォルダに作って使う。
- 作成: 2026-12-23(hub)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

例の共通の前提:

- 一時フォルダ `T` の下に、本体 `T/app`(`git init -b main`、空のコミット 1 つ)。プロジェクトの設定は `{"app": {"path": "T/app"}}`。
- 「中の作業ツリー X(ブランチ B)」は `git -C T/app worktree add T/app/.claude/worktrees/X -b B`。
- 「隣の作業ツリー X(ブランチ B)」は `git -C T/app worktree add T/X -b B`(X は `app-` で始まる)。
- 「`flow` で記録」は、その作業ツリーの根を `cwd` に、`env={"BOARD_ROOT": …}`(`BOARD_TOPIC` も `BOARD_PROJECT` も無し)で `flow.main(["report", "x"], …)` を呼ぶこと。
- 「セッション」は、`cwd` がその作業ツリーの根で、生きている(`compose` が数える)セッション 1 つ。名前はリーダーの名前ではない。
- 「行」は `compose.compose(data)` が返す `app` の行。「行 K」は題材のキーが K の行。

## R1 番号の無い子は、flow の記録とセッションが同じ 1 行に入る  (リスク 高)
When 番号の無い作業ツリーで `flow` が記録し、同じ作業ツリーにセッションがあると、the board shall 両方を、フォルダのキーで決まる 1 つの行に入れる

根拠: この issue の本題。行が 2 つに分かれ、班と段階のある行にセッションが付かなかった。

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R1-1 | 中の作業ツリーで題材はフォルダのキー | 中の作業ツリー `requirements-common`(ブランチ `chore/requirements-common`)で `flow` で記録 | 記録は題材 `requirements-common` にあり、`issue` は無い(None)。題材 `chore-requirements-common` の記録ファイルは無い | 正常系 |
| R1-2 | 記録とセッションが 1 行 | R1-1 の記録と、同じ作業ツリーのセッション | 行 `requirements-common` が 1 つだけあり、その行に記録とセッションの両方がある。行 `chore-requirements-common` は無い | 正常系 |
| R1-3 | 隣の作業ツリーは本体の名前を除く | 隣の作業ツリー `app-ui-comments-latest`(ブランチ `chore/ui-comments-latest`)で `flow` で記録し、同じ作業ツリーにセッション | 記録の題材は `ui-comments-latest`。行 `ui-comments-latest` が 1 つで、記録とセッションの両方がある。行 `app-ui-comments-latest` も `chore-ui-comments-latest` も無い | 正常系 |
| R1-4 | 下位のフォルダからでも作業ツリーの根で決まる | R1-1 の作業ツリーの下に `docs/specs/` を作り、そこを `cwd` にして `flow` で記録。セッションの `cwd` も `…/requirements-common/docs/specs` | 記録の題材は `requirements-common`。行 `requirements-common` にセッションがある(行 `docs` や `specs` は無い) | 境界値 |
| R1-5 | 寄せる文字は今と同じ | 中の作業ツリー `fix.ui notes`(ブランチ `chore/fix-ui`)で `flow` で記録し、セッションも置く | 記録の題材は `fix-ui-notes`、行も `fix-ui-notes` の 1 つ | 境界値 |
| R1-6 | フォルダのキーが空なら flow はブランチから | 中の作業ツリー `日本語`(ブランチ `chore/jp-work`)で `flow` で記録 | 記録の題材は `chore-jp-work`(今どおり、ブランチ名を寄せたもの) | 例外 |

## R2 ブランチに番号があれば、flow も board もその番号の行  (リスク 高)
When 作業ツリーのブランチ名に `#N` があると、the flow and the board shall 題材を `N`、issue 番号を `N` にする。ブランチに番号が無く、フォルダのキーの先頭が番号なら、その番号にする

根拠: 番号のある子の行を変えないこと(受け入れ基準)と、今 board がブランチを見ないために分かれる `feat/#15-heic` の型。

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R2-1 | いつもの番号のある子は今どおり | 中の作業ツリー `65-topic-split`(ブランチ `feat/#65-topic-split`)で `flow` で記録し、セッションも置く | 記録の題材は `65`、`issue` は 65。行 `65` が 1 つで、`issue` が 65、記録とセッションの両方がある | 正常系 |
| R2-2 | 番号がブランチにだけある | 中の作業ツリー `heic`(ブランチ `feat/#15-heic`)で `flow` で記録し、セッションも置く | 記録の題材は `15`。行 `15`(`issue` 15)にセッションがある。行 `heic` は無い | 正常系 |
| R2-3 | 番号がフォルダにだけある | 中の作業ツリー `7-add-export`(ブランチ `feat/add-export`)で `flow` で記録し、セッションも置く | 記録の題材は `7`、`issue` は 7。行 `7` にセッションがある | 正常系 |
| R2-4 | ブランチの番号がフォルダの番号より先 | 中の作業ツリー `7-old`(ブランチ `feat/#12-new`)で `flow` で記録し、セッションも置く | 記録の題材は `12`。行 `12`(`issue` 12)にセッションがある。行 `7` は無い | 境界値 |
| R2-5 | 隣の作業ツリーでもフォルダの番号 | 隣の作業ツリー `app-9-fix`(ブランチ `chore/fix`)で `flow` で記録し、セッションも置く | 記録の題材は `9`、`issue` は 9。行 `9` にセッションがある | 境界値 |
| R2-6 | 数字で始まっても番号の形でなければ番号にしない | 中の作業ツリー `65x-plan`(ブランチ `chore/plan`)で `flow` で記録し、セッションも置く | 記録の題材は `65x-plan`、`issue` は無い。行 `65x-plan` に記録とセッションの両方があり、行 `65` は無い | 境界値 |

## R3 子の窓だけのとき(セッションがまだ無い)も同じ行  (リスク 中)
When 子の窓があるのにセッションがまだ無いと、the board shall その窓の作業フォルダから R1・R2 と同じ決め方で行を選び、起動の途中の印(`launch`)を付ける

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R3-1 | 番号の無い子の窓 | R1-1 の記録と、`cwd` がその作業ツリー・`project` が `app` の子の窓(セッションなし) | 行 `requirements-common` が 1 つで、`launch` が付いている。行 `chore-requirements-common` は無い | 正常系 |
| R3-2 | 番号がブランチにだけある子の窓 | 中の作業ツリー `heic`(ブランチ `feat/#15-heic`)の子の窓(セッションなし) | 行 `15` に `launch` が付く。行 `heic` は無い | 正常系 |

## R4 別のリポジトリのブランチの番号は使わない  (リスク 中)
While 作業ツリーの本体が、board の見分けたプロジェクトの本体と違うとき、the board shall ブランチを使わず、フォルダで題材を決める

根拠: `ui-comments` に対する `ui-comments-playground` のように、隣に名前の似た別のリポジトリがある。

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R4-1 | 隣の別のリポジトリの本体 | 別の本体 `T/app-playground`(`git init`、空のコミット 1 つ)をブランチ `feat/#30-x` に切り替え、セッションの `cwd` を `T/app-playground` にする | 行 `30` は無い。セッションは行 `playground`(`issue` 無し)に入る(今どおり) | 異常系 |
| R4-2 | 別のリポジトリの作業ツリー | 別の本体 `T/other` の作業ツリーを `T/app-side`(ブランチ `feat/#31-y`)に作る。セッションの `cwd` は `T/app-side` | 行 `31` は無い。セッションは行 `side` に入る | 異常系 |

## R5 git のファイルが読めないときは、ブランチが無いものとして決め、表は止めない  (リスク 中)
If 作業ツリーの `.git` や `HEAD` が無い・壊れている・ブランチの上にいないと、the board shall ブランチが無いものとして R2 の 2 番目と R1 の決め方で行を選び、ほかの行は今どおり返す

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R5-1 | ブランチの上にいない | 中の作業ツリー `heic`(ブランチ `feat/#15-heic`)を `git checkout --detach` にし、セッションを置く | 行 `heic` にセッションがある。`compose` は例外を出さない | 異常系 |
| R5-2 | flow も同じに移る | R5-1 の作業ツリーで `flow` で記録 | 記録の題材は `heic`(R5-1 の行と同じ) | 異常系 |
| R5-3 | `.git` が壊れている | 中の作業ツリー `heic` の `.git` ファイルの中身を `garbage` に書き換え、セッションを置く。別の作業ツリー `65-topic-split`(ブランチ `feat/#65-topic-split`)にもセッション | 行 `heic` にセッションがある。行 `65` も今どおりある。`compose` は例外を出さない | 異常系 |
| R5-4 | `.git` が無いフォルダ | `T/app/.claude/worktrees/loose` を ただのフォルダとして作り(git の作業ツリーではない)、そこにセッション | 行 `loose` にセッションがある(今どおり) | 異常系 |
| R5-5 | `HEAD` が指す先が無い | 中の作業ツリー `heic` の `.git` が指す git のフォルダを消し(`T/app/.git/worktrees/heic` を削除)、セッションを置く | 行 `heic` にセッションがある。`compose` は例外を出さない | 異常系 |

## R6 表を作るとき、git のコマンドを動かさない  (リスク 低)
While 表を作るとき、the board shall ブランチを git のファイルから読み、git のコマンドを動かさない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R6-1 | コマンドなしで番号の行 | R2-2 の材料。`compose.compose(data)` を呼ぶあいだ、`subprocess.run` と `subprocess.Popen` を、呼ばれたら例外を出すものに差し替える | 行 `15` にセッションがある(R2-2 と同じ結果)。例外は出ない | 正常系 |

## R7 変えないこと: --topic・BOARD_TOPIC が最優先、本体は hub かリーダーの行  (リスク 高)
While `--topic` か `BOARD_TOPIC` があるとき、または本体のフォルダにいるとき、the flow and the board shall 今どおりの題材にする

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R7-1 | `--topic` が最優先 | 中の作業ツリー `heic`(ブランチ `feat/#15-heic`)で `flow.main(["report", "x", "--topic", "other"], …)` | 記録の題材は `other` | 正常系 |
| R7-2 | `BOARD_TOPIC` が最優先 | R7-1 の作業ツリーで、`env` に `BOARD_TOPIC=other2` を足して `flow` で記録 | 記録の題材は `other2` | 正常系 |
| R7-3 | しのいでいる子は付けても外しても同じ行 | R1-1 の作業ツリーで、`--topic requirements-common` を付けた記録と付けない記録を 1 つずつ。セッションも置く | 2 つの記録はどちらも題材 `requirements-common` にあり、行 `requirements-common` が 1 つ | 正常系 |
| R7-4 | 本体は hub の行 | 本体 `T/app` をブランチ `feat/#40-x` に切り替え、本体を `cwd` に `flow` で記録 | 記録の題材は `_hub`。題材 `40` の記録は無い | 正常系 |
| R7-5 | 本体のセッションは子の行に入らない | R7-4 の本体を `cwd` にしたセッション | 行 `40` は無く、セッションは子の行に入らない(今どおり hub として扱う) | 正常系 |
| R7-6 | 本体のリーダーは自分の行 | R7-4 の本体で、`env` に `PARALLEL_ROLE=lead`・`PARALLEL_TEAM=docs` を足して `flow` で記録 | 記録の題材は `_lead-docs` | 正常系 |

## R8 すでにある記録は書き換えない  (リスク 中)
When 決め方が変わっても、the flow and the board shall 前の決め方で書かれた記録のファイルを書き換えず、名前も変えず、別の題材として読み替えない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R8-1 | 古い題材の記録はその行のまま | 題材 `chore-requirements-common` の記録を 1 件、`records` に直接書いておく。そのあと R1-1 のとおり `flow` で記録し、セッションも置く | 記録のファイル `chore-requirements-common.jsonl` の中身は書く前と同じ。行 `chore-requirements-common`(古い記録だけ)と行 `requirements-common`(新しい記録とセッション)が別にある | 正常系 |
| R8-2 | 古い行は step 完了で閉じられる | R8-1 のあと、本体から `flow.main(["step", "完了", "--project", "app", "--topic", "chore-requirements-common"], …)` | 行 `chore-requirements-common` の段階が完了になる。行 `requirements-common` は変わらない | 正常系 |
