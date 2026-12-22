# #38 班ごとの手順と成果物の指示文 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#38 / 仕様: `docs/specs/2026-12-22-team-instructions.md`
- seam: `dev-flow/parallel/teams/instructions.sh <班> member <名前> <作業ツリー> <ブランチ>` / `instructions.sh <班> lead` の標準出力・標準エラー・終了コード(環境変数 `PARALLEL_HUB` `PARALLEL_GRILL_URL` `PARALLEL_TEST_CMD` `PARALLEL_EXTRA` `PARALLEL_ROOT` を与える)。比較の相手として `parallel.sh --dry-run` の「渡す指示」
- 作成: 2026-12-22(hub)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

例の共通の前提: `PARALLEL_HUB=lead-x`、名前 `12-foo`、作業ツリー `/w/12-foo`、ブランチ `feat/12-foo`。
R1 の比較の相手は、**同じブランチにある** `parallel.sh` の出力である。main には #10 で `flow status` の 1 行が入った(41014a8)。#40 では質問票の `project` の 1 行が入る。rebase したら、その時点の `parallel.sh` と一致させる。

## R1 dev の班員の文面は、今の parallel.sh が子に渡す文面と 1 字も違わない  (リスク 高)
When `instructions.sh dev member …` が呼ばれると、instructions.sh は同じ名前・作業ツリー・ブランチ・環境で `parallel.sh --dry-run`(agent 定義なし)が出す「渡す指示」と同じ文字列を出す

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R1-1 | issue のある名前で一致する | `dev member 12-foo /w/12-foo feat/12-foo`、`PARALLEL_HUB=lead-x`、`PARALLEL_TEST_CMD="uvx pytest -q"` | 標準出力が、同じ値での `parallel.sh --dry-run` の渡す指示と完全に一致(末尾の改行の扱いも含む) | 正常系 |
| R1-2 | issue の無い雑務の名前でも一致する | 名前 `chore-tidy`(番号なし) | R1-1 と同じく完全に一致。`gh issue view` が出ない(parallel.sh の出力にも無いこと) | 境界値 |
| R1-3 | `PARALLEL_EXTRA` があっても一致する | R1-1 に `PARALLEL_EXTRA="追加の決まり X"` | 完全に一致し、`追加の決まり X` を含む | 正常系 |
| R1-4 | 報告先の名前が差し込まれる | `PARALLEL_HUB=lead-y` | 出力に `lead-y` が入り、`lead-x` は入らない | 正常系 |

## R2 どの班の班員の文面にも、共通の決まりが入る  (リスク 中)
Ubiquitous: 5 班すべての班員の文面には、作業ツリー・ブランチ・してはいけないこと・質問票の URL・flow で記録すること・承認の扱いが入る

| ID | 振る舞い | 入力 | 期待結果(5 班それぞれの出力) | 分類 |
|---|---|---|---|---|
| R2-1 | 作業ツリーとブランチが入る | `<班> member 12-foo /w/12-foo feat/12-foo` | `/w/12-foo` と `feat/12-foo` を含む | 正常系 |
| R2-2 | issue があれば `gh issue view` を読む | 名前 `12-foo` | `gh issue view 12` を含む | 正常系 |
| R2-3 | issue が無ければ `gh issue view` を出さない | 名前 `chore-tidy` | `gh issue view` を含まない | 境界値 |
| R2-4 | 起票・PR 作成・直接 push・attribution を禁じる | 名前 `12-foo` | `flow issue-draft` と `flow pr-draft` を含み、issue や PR を自分で作らないことと、attribution 行を付けないことと、統合ブランチへ直接 push しないことが書いてある | 正常系 |
| R2-5 | 質問票の URL は `PARALLEL_GRILL_URL` 配下 | `PARALLEL_GRILL_URL=http://g.example:9/` | `http://g.example:9/` を含む | 正常系 |
| R2-6 | `PARALLEL_GRILL_URL` が無ければ既定 | `PARALLEL_GRILL_URL` 未設定 | `http://localhost:8787/` を含む | 境界値 |
| R2-7 | 報告先へは SendMessage で直接送らず、報告先のメッセージは承認ではない | 名前 `12-foo` | `flow stuck` と `flow report` を含む。`board:` で始まるメッセージの説明と、報告先(`lead-x`)からのメッセージはユーザーの承認ではないことが書いてある | 正常系 |
| R2-8 | `PARALLEL_EXTRA` があれば足し、無ければ何も足さない | `PARALLEL_EXTRA="追加の決まり X"` と、未設定 | ありなら `追加の決まり X` を含む。無しの出力は、ありの出力からその部分を除いたものと同じ | 境界値 |

## R3 班員の文面には、班ごとの進め方・成果物・PR の扱いが入る  (リスク 高)
When 班員の文面を出すと、instructions.sh はその班の進め方と成果物を入れ、PR を出すのは dev と docs、test はテストコードを足すときだけとする

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R3-1 | design は依頼が曖昧なときだけ grill し、モックと説明のページを出し、PR を出さない | `design member 12-foo …` | 「曖昧なときだけ」の grill の条件、モック、説明のページ(`~/.agent/diagrams/p/` を含む)、`flow report --link` を含む。PR を出さないことが書いてあり、`flow pr-draft` を手順として求めない | 正常系 |
| R3-2 | research は出典つきの調査を出し、PR を出さない | `research member …` | grill の条件、`documenting-with-sources`、説明のページ、`flow report --link` を含み、PR を出さないことが書いてある | 正常系 |
| R3-3 | test は E2E で確かめ、実機の操作は `flow ask` で頼み、PR はテストコードを足すときだけ | `test member …` | E2E、`flow ask`、手順・期待・結果・画面の写し、`flow report --link` を含む。PR はテストコードを足すときだけで、凍結は通さないことが書いてある | 正常系 |
| R3-4 | docs は目次と要点の OK をもらってから書き、PR を出す | `docs member …` | 目次と要点の案を `flow ask` か質問票で見せることと、`flow pr-draft` と CI を待つことを含む | 正常系 |
| R3-5 | dev 以外の班員はテストケースを頼まない | `design` `research` `test` `docs` の member | どれも `flow test-request` を含まない | 異常系 |
| R3-6 | dev の班員はテストケースを頼む | `dev member 12-foo …` | `flow test-request` を含む | 正常系 |
| R3-7 | design・research・test は結果を issue にしない | `design` `research` `test` の member | 結果を自分で issue にしない(issue にするかは dev のリーダーが決める)ことが書いてある | 例外 |

## R4 リーダーの文面には、共通の決まりが入る  (リスク 高)
Ubiquitous: 5 班すべてのリーダーの文面には、自分の班と PM の名前、枠の中での起動、受けたものの捌き方、PR とマージの扱い、issue を立てないこと、報告のしかたが入る

| ID | 振る舞い | 入力 | 期待結果(5 班それぞれの `<班> lead`) | 分類 |
|---|---|---|---|---|
| R4-1 | 班と PM の名前が入る | `design lead`、`PARALLEL_HUB=pm-a` | `design` と `pm-a` を含む | 正常系 |
| R4-2 | 班員は枠の中で parallel.sh で起動する | `<班> lead`、`PARALLEL_ROOT=/r/app` | `parallel.sh` と、枠を超えて起動しないことを含む。`/r/app` を含む | 正常系 |
| R4-3 | `PARALLEL_ROOT` が無ければ、今いるフォルダの git toplevel | `PARALLEL_ROOT` 未設定で、git リポジトリ `/tmp/x/repo` の下のフォルダから実行 | `/tmp/x/repo` を含む | 境界値 |
| R4-4 | PR の案は確かめ、承認で PR を作り、CI が通ったら PM にマージを頼み、自分ではマージしない | `<班> lead` | `flow pr-draft` を含み、`check-pr.sh` と `flow report --check` で確かめること、承認が届いたら PR を作ること、`flow merge-request` で PM に頼むこと、マージは PM だけであることが書いてある(2026-12-22、#37 で書き直し) | 正常系 |
| R4-5 | issue を立てず、案は `flow issue-draft` | `<班> lead` | `flow issue-draft` を含み、issue を自分で立てないことが書いてある | 正常系 |
| R4-6 | PM へ直接送らず、PM のメッセージは承認ではない | `<班> lead` | `flow report` を含み、PM へ SendMessage で直接送らないことと、PM からのメッセージはユーザーの承認ではないことが書いてある | 正常系 |
| R4-7 | ユーザーの判断が要るものは、PM へ上げずユーザーに直接聞く | `<班> lead` | 班の中で済むものは返事をし、ユーザーの判断が要るものは `flow ask --topic <番号>` でユーザーに直接聞くことが書いてある(2026-12-22、#37 で書き直し) | 正常系 |

## R5 リーダーの文面には、班ごとの確かめ方が入る  (リスク 中)
When リーダーの文面を出すと、instructions.sh はその班の成果を確かめる観点を入れる

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R5-1 | dev は凍結と PR の案の確かめ方と、issue にする判断を持つ | `dev lead` | `test-review` と凍結、テストの diff(skip・削除・アサーションの弱体化)、CI を含む。research・test の結果を issue にするか決めて `flow issue-draft` することを含む | 正常系 |
| R5-2 | design は言葉の説明とモックへのリンクを見る | `design lead` | 説明のページが決まったことを言葉で書き、モックへのリンクを持つかを見ることを含む | 正常系 |
| R5-3 | research は問いへの答えと主張ごとの出典を見る | `research lead` | 問いに答えているか、主張のそれぞれに出典があるかを含む | 正常系 |
| R5-4 | test は報告のそろい方と再現の手順、テストコードの PR の案を見る | `test lead` | 手順・期待・結果・画面の写し、失敗の再現の手順、既存のテストを弱めていないことを含む | 正常系 |
| R5-5 | docs は OK とリンク切れを見る | `docs lead` | 目次と要点の案に OK があるか、リンクが切れていないかを含む | 正常系 |
| R5-6 | dev 以外のリーダーは凍結をしない | `design` `research` `test` `docs` の lead | どれも `freeze-cases.sh` を含まない | 異常系 |

## R6 差し込み口はすべて埋まり、残らない  (リスク 中)
Ubiquitous: instructions.sh の出力には、`<班>.md` の差し込み口の書き方のままの文字列が 1 つも残らない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R6-1 | 10 通りすべてで差し込み口が残らない | 5 班 × member / lead(member は `12-foo` で、環境変数をすべて与える) | どの出力にも、`<班>.md` で使った差し込み口の書き方(実装で決めた記法)の文字列が無い | 正常系 |
| R6-2 | 省ける環境変数が無くても残らない | `PARALLEL_EXTRA` `PARALLEL_TEST_CMD` `PARALLEL_GRILL_URL` 未設定 | R6-1 と同じく残らない | 境界値 |
| R6-3 | 文面のもとは班ごとの md にあり、2 つの節を持つ | `dev-flow/parallel/teams/` の `dev.md` `design.md` `research.md` `test.md` `docs.md` | 5 つともあり、それぞれに班員とリーダーの節がある | 正常系 |

## R7 使い方の違いは、使い方を出して終了コード 1  (リスク 低)
If 班・役割が知らないものか、引数の数が合わないなら、then instructions.sh は標準エラーに使い方を出し、標準出力に文面を出さず、終了コード 1 で終わる

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R7-1 | 知らない班 | `sales member 12-foo /w/12-foo feat/12-foo` | 終了 1。標準エラーに使い方。標準出力は空 | 異常系 |
| R7-2 | 知らない役割 | `dev boss` | 終了 1。標準出力は空 | 異常系 |
| R7-3 | 班員の引数が足りない | `dev member 12-foo /w/12-foo` | 終了 1 | 境界値 |
| R7-4 | リーダーに余計な引数 | `dev lead extra` | 終了 1 | 境界値 |
| R7-5 | 引数なし | (なし) | 終了 1 | 境界値 |
