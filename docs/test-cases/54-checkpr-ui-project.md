# #54 check-pr.sh の UI 確認を、そのプロジェクトの回答だけに絞る 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#54 / 仕様: `docs/specs/2026-12-22-checkpr-ui-project.md`
- seam: `check-pr.sh <リポジトリ> <ブランチ> <番号>` の CLI だけ。「5 UI 確認」の行と終了コードを見る。一時フォルダの git リポジトリ・`ANSWERS_DIR`・`GRILL_DATA_DIR`・`HOME`(ラッパーの置き場所)・`PATH` の偽の `gh`(ラベルを返す)で組む
- 作成: 2026-12-22(hub)/ 書き直し: 2026-12-23(hub。#41 で UI 確認にモックの検査が入るため。前提に「モックあり」を足し、R1-12 を直し、R1-14・R1-15 を足した)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

例の共通の前提: リポジトリ本体のフォルダ名は `app`。確かめる issue は 37。偽の `gh` が返すラベルは例ごとに決める(書かなければ `ui:detail`)。「回答 X」は `answers/X-round-1.json` があること。「データ X {…}」は `grill-data/X.json` がその中身であること。データが書いていない回答には、データが無い。ほかの 4 つの点検は通る状態に組む。

#41 のあと、この issue の UI 確認の回答として数えたものは、質問票のデータのモックの検査(`check-mock.py`)も通らないと OK にならない。そこで次のように組む:

- **モックあり**: `{"kind": "ui-check", "rounds": [{"status": "answered", "questions": [{"id": "Q1", "title": "見た目", "body": "<a href=\"/dev/mock/x#a\">モック</a>"}]}]}` の欄。
- 題材名が `ui-` で始まる回答で、例にデータが書いていないものには、データ「モックあり」(`project` と `issue` の欄なし)を置く。ただし「データなし」と書いた回答、R1-12、R1-14 には置かない。
- 題材名が `ui-` で始まる回答で、例にデータが書いてあるものは、その中身に「モックあり」の欄(`kind` と `rounds`)を足したもの。
- 計画の質問票など、`ui-` で始まらない回答のデータには足さない。

「OK」「NG」は「5 UI 確認」の行。

## R1 UI 確認の回答は、このプロジェクトとこの番号のものだけを数える  (リスク 高)
When `check-pr.sh` が UI 確認が済んだかを見ると、題材名が `ui-` で始まる回答のうち、プロジェクトがこのプロジェクトの名前のどれかと一致し、番号が issue の番号と一致するものだけを数える

| ID | 振る舞い | 入力(ラベル `ui:detail`) | 期待結果 | 分類 |
|---|---|---|---|---|
| R1-1 | 題材名で自分のものと分かる | 回答 `ui-app-37-mock` | OK。行に `ui-app-37-mock` | 正常系 |
| R1-2 | 別のプロジェクトの同じ番号は数えない | 回答 `ui-ai-video-editor-37-chat` だけ | NG | 異常系 |
| R1-3 | 番号の一部が同じものは数えない | 回答 `ui-app-370-x` だけ | NG | 境界値 |
| R1-4 | 前に数字が付くものも数えない | 回答 `ui-app-137-x` だけ | NG | 境界値 |
| R1-5 | 数字と文字が続くものも数えない | 回答 `ui-app-37a-x` だけ | NG | 境界値 |
| R1-6 | 番号だけの題材名でもデータで分かれば数える | 回答 `ui-37-mock`、データ `ui-37-mock` `{"project": "app", "issue": 37}` | OK | 正常系 |
| R1-7 | データの project が正 | 回答 `ui-app-37-mock`、データ `{"project": "other", "issue": 37}` | NG | 例外 |
| R1-8 | データの issue が正 | 回答 `ui-app-37-mock`、データ `{"project": "app", "issue": 12}` | NG | 例外 |
| R1-9 | issue は数字だけの文字列でもよい | 回答 `ui-x-mock`、データ `{"project": "app", "issue": "37"}` | OK | 境界値 |
| R1-10 | データに project が無ければ題材名で補う | 回答 `ui-app-37-mock`、データ `{"issue": 37}` | OK | 境界値 |
| R1-11 | project が空でも題材名で補う | 回答 `ui-app-37-mock`、データ `{"project": "", "issue": 37}` | OK | 境界値 |
| R1-12 | 壊れたデータでも持ち主は題材名で補い、点検は止まらない | 回答 `ui-app-37-mock`、`grill-data/ui-app-37-mock.json` の中身が `{` | 数えたうえで NG。行に `ui-app-37-mock` と「モックのページを確かめられない」が出る(「回答が無い」の NG ではない)。ほかの 4 つの点検の行も出る | 例外 |
| R1-13 | 大文字と小文字は区別する | 回答 `ui-App-37-mock` | NG | 境界値 |
| R1-14 | データの無い回答も題材名で数え、モックを確かめられないので NG | 回答 `ui-app-37-mock`、データなし | 数えたうえで NG。行に `ui-app-37-mock` と「モックの有無を確かめられない」が出る(「回答が無い」の NG ではない) | 例外 |
| R1-15 | 数えない回答のデータは確かめない | 回答 `ui-ai-video-editor-37-chat`(データなし)と `ui-app-37-mock` | OK(別のプロジェクトの回答にデータが無くても NG にしない) | 異常系 |

## R2 プロジェクトの名前は、本体のフォルダ名・`PARALLEL_PROJECT`・board の名前のどれでもよい  (リスク 高)
Ubiquitous: このプロジェクトの名前は、リポジトリ本体のフォルダ名(worktree を渡されても本体の名前)、空でない `PARALLEL_PROJECT`、`discover_projects` がこのリポジトリのフォルダに付けている名前(ラッパーと board の設定から)の集まりで、どれかが読めなくても残りで続ける

| ID | 振る舞い | 入力(ラベル `ui:detail`) | 期待結果 | 分類 |
|---|---|---|---|---|
| R2-1 | worktree を渡しても本体の名前 | `check-pr.sh <app の worktree の中のフォルダ> …`、回答 `ui-app-37-mock` | OK | 正常系 |
| R2-2 | `PARALLEL_PROJECT` の名前 | `PARALLEL_PROJECT=app-board`、回答 `ui-app-board-37-mock` | OK | 正常系 |
| R2-3 | 空の `PARALLEL_PROJECT` は無いのと同じ | `PARALLEL_PROJECT=`、回答 `ui--37-mock` | NG | 境界値 |
| R2-4 | ラッパーの名前 | `HOME/bin/app-parallel.sh` に `PARALLEL_ROOT=<app>` と `PARALLEL_PROJECT=app-board`。環境の `PARALLEL_PROJECT` なし。回答 `ui-app-board-37-mock` | OK | 正常系 |
| R2-5 | 別のフォルダのラッパーの名前は使わない | `HOME/bin/other-parallel.sh` に `PARALLEL_ROOT=/elsewhere` と `PARALLEL_PROJECT=other`。回答 `ui-other-37-mock` | NG | 異常系 |
| R2-6 | board の設定の名前 | `BOARD_CONFIG` の `projects` に `{"app-x": {"path": "<app>"}}`。回答 `ui-app-x-37-mock` | OK | 正常系 |
| R2-7 | ラッパーも設定も無くても止まらない | `HOME/bin` が無い、`BOARD_CONFIG` が無いファイル。回答 `ui-app-37-mock` | OK。終了コードは今までどおり(ほかの点検が通れば 0) | 例外 |
| R2-8 | 壊れた設定でも止まらない | `BOARD_CONFIG` の中身が `{`。回答 `ui-app-37-mock` | OK | 例外 |

## R3 名前が `ui-` で始まるプロジェクトでは、計画の質問票を UI 確認と取り違えない  (リスク 中)
Ubiquitous: プロジェクトの名前が `ui-comments` のとき、`ui-comments-<番号>-…` は計画の質問票として扱い、UI 確認の回答は `ui-<番号>-…`(データで持ち主が分かるもの)か `ui-ui-comments-<番号>-…` である

| ID | 振る舞い | 入力(フォルダ名 `ui-comments`、issue 8、ラベル `ui:detail`) | 期待結果 | 分類 |
|---|---|---|---|---|
| R3-1 | 計画の質問票は UI 確認ではない | 回答 `ui-comments-8-plan` だけ | NG | 異常系 |
| R3-2 | `ui-ui-comments-8-…` は UI 確認 | 回答 `ui-ui-comments-8-mock` | OK | 正常系 |
| R3-3 | `ui-8-…` はデータで持ち主が分かれば UI 確認 | 回答 `ui-8-mock`、データ `{"project": "ui-comments", "issue": 8}` | OK | 正常系 |
| R3-4 | 計画の質問票の depth-ui は読む | 回答 `ui-comments-8-plan` の中身が `{"answers": {"depth-ui": ["full"]}}`、ラベルなし、UI 確認の回答なし | NG で、深さの出どころとして `ui-comments-8-plan` が出る(深さ `full`) | 正常系 |

## R4 UI の深さの回答も、このプロジェクトとこの番号のものだけを読む  (リスク 高)
When `check-pr.sh` が UI の深さを決めると、`tr-` と UI 確認の回答を除き、このプロジェクトとこの番号の回答のうち `depth-ui` に答えた最新のものを読み、ラベルとの深いほうを使う

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R4-1 | 別のプロジェクトの深さは読まない | ラベル `ui:none`、回答 `ai-video-editor-37-chat`(`depth-ui: full`) | OK で、深さ「なし」(ラベル ui:none) | 異常系 |
| R4-2 | 自分の深さは読む | ラベル `ui:none`、回答 `app-37-plan`(`depth-ui: detail`)、UI 確認の回答なし | NG(深さ detail。出どころに `app-37-plan`) | 正常系 |
| R4-3 | 番号の一部が同じものは読まない | ラベル `ui:none`、回答 `app-370-plan`(`depth-ui: full`) | OK(深さ なし) | 境界値 |
| R4-4 | データで持ち主が決まる | ラベル `ui:none`、回答 `plan-x`(`depth-ui: detail`)、データ `plan-x` `{"project": "app", "issue": 37}`、UI 確認の回答なし | NG(深さ detail) | 正常系 |
| R4-5 | 自分のものが複数なら最新 | `app-37-a`(古い、`depth-ui: full`)と `app-37-b`(新しい、`depth-ui: none`)、ラベルなし、`frontend` ラベルなし | 深さ none で OK | 境界値 |
| R4-6 | `tr-` は読まない | ラベル `ui:none`、回答 `tr-app-37-x`(`depth-ui: full`) | OK(深さ なし) | 例外 |
| R4-7 | 深さの決め方は今のまま | ラベル `ui:full`、回答 `app-37-plan`(`depth-ui: detail`)、回答 `ui-app-37-mock` | OK で、深さ full(ラベルのほうが深い) | 正常系 |

## R5 持ち主の分からない回答は数えず、UI 確認の NG のときだけ名前を出す  (リスク 中)
If プロジェクトがデータからも題材名からも決まらない回答しか番号が合わないなら、then `check-pr.sh` はそれを数えず、UI 確認が無くて NG にするときだけ、その回答のファイル名を NG の文に出す。データで別のプロジェクトと分かっている回答は出さない

| ID | 振る舞い | 入力(ラベル `ui:detail`) | 期待結果 | 分類 |
|---|---|---|---|---|
| R5-1 | 持ち主不明は数えない | 回答 `ui-37-foo`(データなし)だけ | NG | 異常系 |
| R5-2 | 持ち主不明の名前を NG の文に出す | R5-1 | NG の行に `ui-37-foo` | 正常系 |
| R5-3 | 別のプロジェクトと分かっているものは出さない | 回答 `ui-37-bar`、データ `{"project": "other", "issue": 37}` だけ | NG の行に `ui-37-bar` が無い | 異常系 |
| R5-4 | OK のときは出さない | 回答 `ui-app-37-mock` と `ui-37-foo`(データなし) | OK の行に `ui-37-foo` が無い | 境界値 |
| R5-5 | 番号が合わない持ち主不明は出さない | 回答 `ui-38-foo`(データなし)だけ | NG の行に `ui-38-foo` が無い | 境界値 |

## R6 行の形と終了コードは変わらず、`GRILL_DATA_DIR` の既定は `ANSWERS_DIR` の隣  (リスク 中)
Ubiquitous: 「5 UI 確認」の行は `5 UI 確認     OK — …` か `NG — …` の形のまま、NG があれば終了コードは今までどおり 0 以外で、質問票のデータは `GRILL_DATA_DIR`、無ければ `ANSWERS_DIR` の隣の `grill-data` から読む

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R6-1 | OK の形 | R1-1 | 行が `5 UI 確認` で始まり `OK — ` を含む。終了コード 0 | 正常系 |
| R6-2 | NG の形と終了コード | R1-2 | 行が `5 UI 確認` で始まり `NG — ` を含む。終了コードが 0 以外 | 正常系 |
| R6-3 | 既定のデータの場所 | `GRILL_DATA_DIR` なし、`ANSWERS_DIR=<d>/answers`、`<d>/grill-data/ui-37-mock.json` に `{"project": "app", "issue": 37}`、回答 `ui-37-mock` | OK | 正常系 |
| R6-4 | `GRILL_DATA_DIR` を使う | `GRILL_DATA_DIR=<e>`、`<e>/ui-37-mock.json` に R6-3 と同じ、隣の `grill-data` には無い | OK | 正常系 |
| R6-5 | UI の深さが none なら今どおり要らない | ラベル `ui:none`、回答なし | OK(UI 確認は不要) | 正常系 |
