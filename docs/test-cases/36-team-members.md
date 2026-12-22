# #36 parallel.sh で班員を起動する 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#36 / 仕様: `docs/specs/2026-12-22-team-members.md`
- seam: `parallel.sh`(CLI。`--dry-run <名前>...` の出力・起動・`--status`。tmux と gh は PATH に置いた偽物)/ 起動で残る記録 `<BOARD_ROOT>/records/<プロジェクト>/<topic>.jsonl` の `kind:"team"` / `dev-flow/parallel/README.md` の文
- 作成: 2026-12-22(hub)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

例の共通の前提: プロジェクト `p`(`PARALLEL_PROJECT=p`)。偽の gh は `gh issue view <番号> --json labels` に、例ごとに決めたラベルを返す(「gh 失敗」は終了コード 1 を返す)。偽の tmux は例ごとに決めた窓の一覧を返す。board の枠の設定は無い(開発 5、ほかの班 2)ものとし、例で決めたときだけ `p.json` に書く。「動いている子」は `child_windows` が数える窓。

## R1 班は `--team` → issue の `team:<班>` ラベル → `dev` の順で決まる  (リスク 高)
When `parallel.sh` が起動する名前の班を決めると、`--team` があればその班、無ければ番号のある名前の issue の 5 班のどれかの `team:<班>` ラベルのうち最初のもの、どちらも無ければ `dev` にする

| ID | 振る舞い | 入力 | 期待結果(`--dry-run` で出る班 / 起動行の `PARALLEL_TEAM`) | 分類 |
|---|---|---|---|---|
| R1-1 | ラベルから決まる | `--dry-run 12-logo`、#12 のラベル `team:design` | `design` | 正常系 |
| R1-2 | `--team` がラベルより先 | `--dry-run --team research 12-logo`、#12 のラベル `team:design` | `research` | 正常系 |
| R1-3 | ラベルが無ければ dev | `--dry-run 12-logo`、#12 のラベルなし | `dev` | 境界値 |
| R1-4 | 知らない班のラベルは無視 | #12 のラベル `team:sales`, `team:test` | `test` | 境界値 |
| R1-5 | 複数あればラベルの並びで最初 | #12 のラベル `bug`, `team:docs`, `team:design` | `docs` | 境界値 |
| R1-6 | `--team` は 1 回の起動の全部の名前に効く | `--dry-run --team test 12-a 13-b`、#12 `team:design`、#13 ラベルなし | 2 つとも `test` | 正常系 |
| R1-7 | 番号の無い雑務は gh を呼ばず dev | `--dry-run chore-cleanup` | `dev`。偽の gh の呼び出しの記録が 0 回 | 例外 |
| R1-8 | `--team` は `--max` の前でも後でもよい | `--max --team design` と `--team design --max` | どちらも終了 0 で、出る数が同じ(#35 の R6 のまま) | 正常系 |
| R1-9 | 知らない班の `--team` は断る | `--dry-run --team sales 12-logo` | 終了 1。標準エラーに理由。作業ツリーが増えない | 異常系 |
| R1-10 | ラベルは `PARALLEL_ROOT` で読む | `PARALLEL_ROOT=<リポジトリ>` で `--dry-run 12-logo` | 偽の gh が `issue view 12 --json labels` で呼ばれ、そのときの作業フォルダが `PARALLEL_ROOT` | 正常系 |

## R2 ラベルが読めないときは、`--team` が無ければ何も起動しない。`--dry-run` だけは dev として続ける  (リスク 高)
If 番号のある名前で `--team` が無く gh が失敗したら、then `parallel.sh` は何も起動せず、その番号と「`--team` を付ければ起動できる」ことを標準エラーに出して終了コード 1 で終わる。`--dry-run` では止めず、班を「読めない」と出して dev として終了コード 0 で終わる

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R2-1 | 起動しない | `12-logo`、gh 失敗 | 終了 1。標準エラーに `12` と `--team`。作業ツリーも窓も増えない。`kind:"team"` の記録も無い | 異常系 |
| R2-2 | 1 つでも読めなければ全部起動しない | `11-a 12-b`、#11 はラベルあり、#12 は gh 失敗 | 終了 1。#11 の作業ツリーも窓も作られない | 異常系 |
| R2-3 | `--team` があれば gh が失敗しても起動できる | `--team design 12-logo`、gh 失敗 | 終了 0。班 `design` で起動する(窓 `design-12`) | 例外 |
| R2-4 | `--dry-run` は止めない | `--dry-run 12-logo`、gh 失敗 | 終了 0。出力に「読めない」と本番では止まることが出る。班は `dev`(起動行の `PARALLEL_TEAM="dev"`、窓 `12`) | 境界値 |
| R2-5 | 雑務の名前は gh が失敗しても関係ない | `chore-x`、gh は呼ばれたら失敗する | 終了 0 で起動する。班 `dev` | 例外 |

## R3 起動の直前に、作業ツリーで `flow team <班>` を実行して記録に残す  (リスク 高)
When `parallel.sh` が名前を起動すると、作業ツリーを作ったあと窓を開く前に、その作業ツリーで `BOARD_PROJECT=<プロジェクト>` の `flow team <班>` を実行し、失敗しても警告を出して起動を続ける

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R3-1 | 班が記録に載る | `12-logo`、#12 `team:design` | `records/p/12.jsonl` に `kind:"team"`, `team:"design"` が 1 件 | 正常系 |
| R3-2 | 開発班も記録する | `13-api`、ラベルなし | `records/p/13.jsonl` に `kind:"team"`, `team:"dev"` | 正常系 |
| R3-3 | プロジェクトは parallel.sh のプロジェクト名 | `PARALLEL_PROJECT=q` で `12-logo` | 記録は `records/q/12.jsonl` に入り、`records/p/` には入らない | 境界値 |
| R3-4 | 窓を開く前に記録する | R3-1 | 偽の tmux が窓を開くコマンドを受けた時点で、`kind:"team"` の記録がすでにある | 正常系 |
| R3-5 | flow team が失敗しても起動する | R3-1 で flow team が失敗する(例: `BOARD_ROOT` が書けない) | 終了 0 で窓が開く。標準エラーに警告 | 例外 |
| R3-6 | `--dry-run` は実行せず、行で出す | `--dry-run 12-logo`、#12 `team:design` | 出力に `  + ` で始まり `flow team design` を含む行がある。記録は増えない | 正常系 |

## R4 子の起動行に `PARALLEL_TEAM="<班>"` が載る  (リスク 中)
Ubiquitous: 子の起動行には、`PARALLEL_ROLE` / `BOARD_PROJECT` / `PARALLEL_HUB` / `PARALLEL_GRILL_URL` と並んで `PARALLEL_TEAM="<班>"` が載る

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R4-1 | 班が載る | `--dry-run 12-logo`、#12 `team:design` | 起動の行に `PARALLEL_TEAM="design"` と `PARALLEL_ROLE=child` が両方ある | 正常系 |
| R4-2 | 開発班も載る | `--dry-run 13-api`、ラベルなし | 起動の行に `PARALLEL_TEAM="dev"` | 正常系 |
| R4-3 | 本当の起動でも載る | `12-logo`、#12 `team:design` | 偽の tmux が受けた起動コマンドに `PARALLEL_TEAM="design"` | 正常系 |

## R5 窓の名前は、開発班は今どおり、ほかの班は `<班>-` を前に付ける  (リスク 高)
Ubiquitous: 窓の名前は、開発班なら `<番号>`(雑務は名前の最初の `-` まで)、ほかの班なら `<班>-<番号>`(雑務は `<班>-<名前の最初の - まで>`)で、同じ名前の窓がもうあれば名前全体(開発 `<番号>-<slug>`、ほか `<班>-<番号>-<slug>`)にする

| ID | 振る舞い | 入力 | 期待結果(窓の名前) | 分類 |
|---|---|---|---|---|
| R5-1 | 開発班は番号だけ | `13-api`、ラベルなし | `13` | 正常系 |
| R5-2 | ほかの班は班を前に | `12-logo`、#12 `team:design` | `design-12` | 正常系 |
| R5-3 | 雑務の名前・開発班 | `chore-cleanup` | `chore` | 境界値 |
| R5-4 | 雑務の名前・ほかの班 | `--team docs chore-cleanup` | `docs-chore` | 境界値 |
| R5-5 | 同じ名前があれば名前全体・ほかの班 | `12-logo`(design)、窓 `design-12` がもうある | `design-12-logo` | 境界値 |
| R5-6 | 同じ名前があれば名前全体・開発班 | `13-api`、窓 `13` がもうある | `13-api` | 境界値 |
| R5-7 | 別の班の同じ番号はぶつからない | `12-logo`(design)、窓 `12` がもうある | `design-12` | 例外 |
| R5-8 | `--dry-run` も同じ規則 | `--dry-run 12-logo`(design) | 出力の窓の名前が `design-12` | 正常系 |

## R6 班ごとに「動いている数 + 足す数 ≤ 枠」を見て、1 班でも超えれば何も起動しない  (リスク 高)
If 1 回の起動で、どれかの班の「動いている子の数 + この起動でその班に足す数」がその班の枠を超えるなら、then `parallel.sh` は作業ツリーも窓も作らず、超えた班・枠・動いている数・起動しようとした数を標準エラーに出して終了コード 1 で終わる。動いている子の班は窓の名前で見分ける

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R6-1 | ほかの班の枠は 2 | 動いている窓 `design-3`, `design-4`。`12-logo`(design)を起動 | 終了 1。標準エラーに `design`(かデザイン班)・`2`・動いている `2`・起動しようとした `1`。作業ツリーが増えない | 異常系 |
| R6-2 | 枠ちょうどまでは起動できる | 動いている窓 `design-3`。`12-logo`(design)を起動 | 終了 0 で起動する | 境界値 |
| R6-3 | 開発班の枠はほかの班の子を数えない | 動いている窓 `1` `2` `3` `4`(dev 4)と `design-5`, `design-6`。`13-api`(dev)を起動 | 終了 0(dev は 4+1 ≤ 5) | 正常系 |
| R6-4 | 開発班の枠を超える | 動いている窓 `1`〜`5`(dev 5)。`13-api`(dev)を起動 | 終了 1 | 異常系 |
| R6-5 | 窓の名前の前の班で数える | 動いている窓 `research-7`, `research-8`。`14-survey`(research)を起動 | 終了 1(research 2+1 > 2) | 正常系 |
| R6-6 | 班の前置きの無い窓は dev | 動いている窓 `chore`, `design-9-x`(名前全体の窓) | dev 1、design 1 として数える(`--status` で確かめる) | 境界値 |
| R6-7 | 違う班が混じってもよい | 動く子なし。`11-a`(design)と `12-b`(dev)を 1 回で起動 | 終了 0。窓 `design-11` と `12` | 正常系 |
| R6-8 | 1 班でも超えれば全部起動しない | 動いている窓 `design-3`, `design-4`。`11-a`(design)と `12-b`(dev)を 1 回で起動 | 終了 1。#12 の作業ツリーも窓も作られない | 異常系 |
| R6-9 | 1 回で同じ班に 2 つ足すと超える | 動いている窓 `docs-3`。`11-a 12-b`(どちらも docs) | 終了 1(1+2 > 2)。起動しようとした数 `2` が出る | 境界値 |
| R6-10 | board の設定の枠が効く | `p.json` に `max_children_design: 3`。動いている窓 `design-3`, `design-4`。`12-logo`(design) | 終了 0(2+1 ≤ 3) | 正常系 |
| R6-11 | 枠 0 の班は起動しない | `p.json` に `max_children_test: 0`。`12-x`(test) | 終了 1 | 境界値 |
| R6-12 | `--force` は枠を無視 | R6-1 に `--force` | 終了 0 で起動する | 例外 |
| R6-13 | `--dry-run` は枠で止めない | R6-1 に `--dry-run` | 終了 0 | 例外 |
| R6-14 | `PARALLEL_MAX` は開発班にだけ効く | `PARALLEL_MAX=1`、動いている窓 `design-3`。`12-logo`(design) | 終了 0(design の枠は 2 のまま) | 境界値 |

## R7 `--status` は班ごとに数と空き枠を出す。dev は必ず、ほかの班は子がいるときだけ  (リスク 中)
When `parallel.sh --status` が呼ばれると、班ごとに「動いている子: n / 上限 m」と「空き枠: k」を出し、`dev` は子がいなくても必ず、ほかの班は子が 1 つ以上いるときだけ出す

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R7-1 | 子がいなければ dev だけ | 動いている子なし | dev について「動いている子: 0 / 上限 5」「空き枠: 5」。design などの数の行は無い | 境界値 |
| R7-2 | 子のいる班が出る | 動いている窓 `1`, `design-12` | dev「1 / 上限 5」「空き枠: 4」、design「1 / 上限 2」「空き枠: 1」。research・test・docs の数の行は無い | 正常系 |
| R7-3 | どの班の行か分かる | R7-2 | design の数の行(か、その見出し)に `design` かデザイン班が入り、dev の行に `dev` か開発班が入る | 正常系 |
| R7-4 | 空き枠は 0 未満にしない | `--force` で起動した結果、動いている窓 `design-1`〜`design-3` | design「3 / 上限 2」「空き枠: 0」 | 境界値 |
| R7-5 | 子の一覧と Todo の候補は今どおり | R7-2 | 子の一覧に `design-12` の窓が出る。Todo の候補の節が今までどおり出る | 正常系 |

## R8 開発以外の班の子の指示には `班: <班>` の 1 行が入り、開発班の指示は変わらない  (リスク 高)
Ubiquitous: 開発以外の班の子に渡す指示には、作業ツリー・ブランチの行のすぐ後に `班: <班>` の 1 行が入り(agent 定義の有無どちらも)、開発班の子に渡す指示は今と 1 字も変わらない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R8-1 | 班の行が入る(agent 定義なし) | `--dry-run 12-logo`(design)、agent 定義なし | 「渡す指示」に `班: design` の行が 1 つ、ブランチの行のすぐ後 | 正常系 |
| R8-2 | 班の行が入る(agent 定義あり) | R8-1 を agent 定義ありで | 「渡す指示」に `班: design` の行が 1 つ、ブランチの行のすぐ後 | 正常系 |
| R8-3 | 開発班には入らない | `--dry-run 13-api`(dev) | 「渡す指示」に `班:` で始まる行が無い | 境界値 |
| R8-4 | 開発班の指示は班の文面の開発班のものと同じ | `--dry-run 13-api`(dev)、agent 定義なし | 「渡す指示」が `teams/instructions.sh dev member`(同じ名前・作業ツリー・ブランチ)の出力と一致する(2026-12-22、#37 で書き直し。9feddb2 との一致はやめた。agent 定義ありの短い指示は #37 の R6-3・R18-7) | 正常系 |
| R8-5 | #38 の一致が保たれる | `--dry-run 13-api`(dev) と `teams/instructions.sh dev member` | #38 の R1 の比べ方で一致する(#38 のテストが通る) | 正常系 |

## R9 README に `team:*` ラベルを作る 5 行とラベルの意味が書かれ、使い方の文が新しい動きを説明する  (リスク 低)
Ubiquitous: `dev-flow/parallel/README.md` には 5 班それぞれの `gh label create team:<班> ... --force` の行と、ラベルが班を決めることが書かれ、parallel.sh の引数なしの使い方の文には `--team` が起動にも効くこと・窓の名前・`PARALLEL_TEAM`・班ごとの枠が書かれる

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R9-1 | 5 つのラベルを作る行 | README.md | `gh label create team:dev`・`team:design`・`team:research`・`team:test`・`team:docs` の行がそれぞれあり、どれも `--force` を含む | 正常系 |
| R9-2 | ラベルの説明は班の名前 | R9-1 の行 | `team:design` の行の `--description` が `デザイン班`(ほかの班も `teams.NAMES` の名前) | 正常系 |
| R9-3 | ラベルが班を決めることが書かれる | README.md | `team:` と `--team` と `dev` の順が説明されている(`--team` → ラベル → dev) | 正常系 |
| R9-4 | 使い方の文 | `parallel.sh`(引数なし) | 出力に `--team`・`PARALLEL_TEAM`・窓の名前の例(`design-` で始まる名前)・班ごとの枠の説明が入る | 正常系 |
