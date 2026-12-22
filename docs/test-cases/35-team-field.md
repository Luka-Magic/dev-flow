# #35 班(team)を記録と board の行に載せ、班ごとの枠を持つ 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#35 / 仕様: `docs/specs/2026-12-22-team-field.md`
- seam: `compose.compose(data)`(行の `team`、hub の `slots` と `slots.teams`)/ `flow team` の CLI(`flow.main`)/ `parallel.sh --max [--team <班>]` / `slots` モジュールの班を引数に取る読み・書き / `redeliver.plan(board, now)` / `POST /api/slots`
- 作成: 2026-12-22(hub)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

例の共通の前提: プロジェクト `p`、設定ファイル `<BOARD_ROOT>/settings/p.json`。班は `dev` `design` `research` `test` `docs` の 5 つ。

## R1 セッションは `flow team <班>` で自分の班を記録でき、知らない班は断られる  (リスク 中)
When `flow team <班>` が呼ばれると、flow は 5 班のどれかなら `{"kind":"team","team":<班>}` を 1 件足し、それ以外なら終了コード 1 で何も足さない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R1-1 | 班を記録できる | `flow team design --project p --topic 12` | 終了 0。`records/p/12.jsonl` の最後の 1 件が `kind:"team"`, `team:"design"` | 正常系 |
| R1-2 | 知らない班は断る | `flow team sales` | 終了 1。標準エラーに理由。記録の行数が変わらない | 異常系 |
| R1-3 | 大文字違いも知らない班として断る | `flow team Design` | 終了 1。記録が増えない | 境界値 |
| R1-4 | 何度でも書け、2 件目も記録される | `flow team research` のあと `flow team test` | どちらも終了 0。記録に team の記録が 2 件 | 正常系 |

## R2 行の `team` は、記録 → issue のラベル → `dev` の順で決まり、PM の行は `null`  (リスク 高)
Ubiquitous: `compose.compose` が作る各行の `team` は、最後の形の正しい team 記録、無ければ 5 班のどれかの `team:<班>` ラベルの最初のもの、無ければ `"dev"` で、hub の行は `null`

| ID | 振る舞い | 入力 | 期待結果(行の `team`) | 分類 |
|---|---|---|---|---|
| R2-1 | 記録もラベルも無ければ開発班 | 記録に team なし、ラベルなし | `"dev"` | 正常系 |
| R2-2 | 記録があればそれを使う | team 記録 `design`、ラベル `team:research` | `"design"`(記録がラベルに勝つ) | 正常系 |
| R2-3 | 最後の記録が効く | team 記録が古い順に `research` → `test` | `"test"` | 正常系 |
| R2-4 | 形の壊れた記録は飛ばして、その前の正しい記録を使う | 古い順に `team:"docs"` → `team:"sales"` → `team:123` | `"docs"` | 異常系 |
| R2-5 | 記録が無ければラベルを使う | ラベル `bug`, `team:test` | `"test"` | 正常系 |
| R2-6 | 知らない班のラベルは無視し、並びで最初の正しいラベル | ラベルが並び順に `team:sales`, `team:docs`, `team:design` | `"docs"` | 境界値 |
| R2-7 | 正しい記録もラベルも無ければ開発班 | team 記録 `sales` だけ、ラベル `team:sales` だけ | `"dev"` | 異常系 |
| R2-8 | PM(hub)の行は班を持たない | hub の行 | `team` が `null` | 例外 |

## R3 班ごとの枠は平らなキーで読み、決まっていない班には既定が効く  (リスク 高)
When 班の枠を読むと、`slots` は `max_children_<班>` を読み、開発だけ `max_children_dev` が無いときに古い `max_children` を読む

| ID | 振る舞い | 入力(`p.json`) | 期待結果(班ごとに読んだ数) | 分類 |
|---|---|---|---|---|
| R3-1 | 班ごとのキーを読む | `{"max_children_dev":4,"max_children_design":3}` | dev 4、design 3、research / test / docs は「決めていない」 | 正常系 |
| R3-2 | 古いキーは開発の数として読む | `{"max_children":6}` | dev 6。design は「決めていない」(古いキーをほかの班に使わない) | 正常系 |
| R3-3 | 新しいキーがあれば古いキーは読まない | `{"max_children":6,"max_children_dev":4}` | dev 4 | 境界値 |
| R3-4 | 設定ファイルが無ければどの班も決めていない | ファイルなし | 5 班とも「決めていない」 | 境界値 |

## R4 board が枠を書くときは、その班のキーだけを書き、開発のときは古いキーを消す  (リスク 中)
When 班の枠を書くと、`slots` は `max_children_<班>` を書き、開発なら `max_children` を消し、ほかのキーは残す

| ID | 振る舞い | 入力(前の `p.json` → 書く班と数) | 期待結果(後の `p.json`) | 分類 |
|---|---|---|---|---|
| R4-1 | 開発の数を書くと古いキーが消える | `{"max_children":3,"redeliver":false}` → dev 5 | `{"max_children_dev":5,"redeliver":false}`(`max_children` が無い) | 正常系 |
| R4-2 | ほかの班の数を書いても古いキーは残る | `{"max_children":3}` → design 2 | `{"max_children":3,"max_children_design":2}` | 境界値 |
| R4-3 | ほかの班のキーは残る | `{"max_children_dev":5,"max_children_test":2}` → docs 1 | `max_children_dev:5`, `max_children_test:2`, `max_children_docs:1` | 正常系 |

## R5 効く数は、開発は「board → ラッパーの --max → slots_default → 5」、ほかの班は「board → 2」  (リスク 高)
Ubiquitous: board の効く数の既定は開発 5・ほかの班 2 で、`PARALLEL_MAX` とラッパーの値は開発にだけ効く

| ID | 振る舞い | 入力 | 期待結果(`effective`) | 分類 |
|---|---|---|---|---|
| R5-1 | 何も決まっていなければ開発は 5 | board の数なし、ラッパーの `--max` が読めない、`slots_default` なし | dev 5(3 ではない) | 正常系 |
| R5-2 | ほかの班は何も決まっていなければ 2 | 同上 | design / research / test / docs がどれも 2 | 正常系 |
| R5-3 | ラッパーの値は開発にだけ効く | ラッパーの `--max` が 7、board の数なし | dev 7、design 2 | 境界値 |
| R5-4 | board で決めた数が一番強い | board の数 dev 3 / design 4、ラッパー 7、`slots_default` 6 | dev 3、design 4 | 正常系 |
| R5-5 | `slots_default` はラッパーが読めないときに開発へ効く | ラッパーが読めない、`slots_default` 6 | dev 6、design 2 | 境界値 |

## R6 `parallel.sh --max [--team <班>]` は班の枠と出所を 1 行で出す  (リスク 中)
When `parallel.sh --max` が呼ばれると、parallel.sh はその班(無ければ開発)の枠を `<数>（<出所>）` で出す

| ID | 振る舞い | 入力 | 期待結果(標準出力 / 終了コード) | 分類 |
|---|---|---|---|---|
| R6-1 | 設定が無ければほかの班は 2 の既定 | `--max --team design`、`PARALLEL_MAX=9`、設定なし | `2（既定）` / 0 | 正常系 |
| R6-2 | 設定があれば board の設定 | `--max --team design`、`{"max_children_design":3}` | `3（board の設定）` / 0 | 正常系 |
| R6-3 | `--team` なしは開発で、`PARALLEL_MAX` が効く | `--max`、`PARALLEL_MAX=4`、設定なし | `4（PARALLEL_MAX）` / 0 | 正常系 |
| R6-4 | 開発は `PARALLEL_MAX` も設定も無ければ 5 | `--max`、`PARALLEL_MAX` なし、設定なし | `5（既定）` / 0 | 境界値 |
| R6-5 | 開発は古いキーも board の設定として読む | `--max`、`{"max_children":6}` | `6（board の設定）` / 0 | 境界値 |
| R6-6 | `--team` は `--max` の前でもよい | `--team test --max`、`{"max_children_test":1}` | `1（board の設定）` / 0 | 正常系 |
| R6-7 | 知らない班は断る | `--max --team sales` | 標準エラーに理由 / 1 | 異常系 |

## R7 hub の行の `slots` は開発の枠のまま、`slots.teams` に 5 班の枠と空きが付く  (リスク 高)
When `compose.compose` が hub の行を作ると、`slots` の今までの欄は開発班の値になり、`slots.teams.<班>` に `max` / `effective` / `running` / `free` が付く

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R7-1 | 今の欄は開発班の数で、`running` は開発班の動いている子だけ | 動いている子: 開発 2、デザイン 1。board の数 dev 5 | `slots.max` 5、`slots.running` 2 | 正常系 |
| R7-2 | 5 班がそろって並ぶ | R7-1 と同じ | `slots.teams` のキーがちょうど `dev` `design` `research` `test` `docs` | 正常系 |
| R7-3 | 班ごとの数と空き | board の数 design 2、デザイン班で動いている子 1、research は決めていない | `teams.design` = `{max:2, effective:2, running:1, free:1}`、`teams.research` = `{max:null, effective:2, running:0, free:2}` | 正常系 |
| R7-4 | 空きは 0 未満にしない | board の数 test 1、テスト班で動いている子 3 | `teams.test.free` 0、`running` 3 | 境界値 |
| R7-5 | 動いていない行は数えない | デザイン班の行が 2 つ、セッションありは 1 つ | `teams.design.running` 1 | 境界値 |
| R7-6 | ラッパーが無いプロジェクトは `slots` 自体が null | 並列運用のラッパーなし | hub の `slots` が `null` | 例外 |

## R8 空きの知らせは班ごとに、班の名前を入れて、同じ空きの状態では 1 回だけ送る(リーダーのいない開発班。ほかの班とリーダーのいる班は #37 の R15)  (リスク 高)
When 見張りが回ると、`redeliver.plan` は、リーダーのいない開発班について、決めた数と空きと着手できる issue があれば、hub が待つ時間を過ぎていれば班の名前入りの知らせを PM へ多くて 1 通出す。リーダーのいないほかの班は「子を始めて」ではなくリーダーの起動を促す知らせになる(#37 の R15。2026-12-22 に書き直し)

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R8-1 | 空きのある開発班について知らせる | dev の数 5・動く子 2、開発班の着手できる issue あり、hub が待って時間がたった、開発班のリーダーなし | 送り先 hub の 1 通。文に「開発班」と「空きが 3」と「子 2 / 5」が入る | 正常系 |
| R8-2 | 着手できる issue が無ければ送らない | R8-1 で着手できる issue がデザイン班にだけある(開発班は無い) | 開発班の知らせは無い | 異常系 |
| R8-3 | 数を決めていない開発班は送らない | dev の数なし(効く数 5・動く子 0)、開発班の着手できる issue あり | 開発班の知らせは無い | 境界値 |
| R8-4 | ほかの班は「子を始めて」を送らない | R8-1 に加え、design の数 2・動く子 0・デザイン班の着手できる issue あり・デザイン班のリーダーなし | 「子を始めて」の知らせは開発班の 1 通だけ(デザイン班はリーダーの起動を促す知らせ。#37 の R15-10) | 正常系 |
| R8-5 | 同じ空きの状態では 2 回目を送らない | R8-1 で知らせ済みの記録があり、状態が変わっていない | 開発班の知らせは 0 通 | 境界値 |
| R8-6 | 前の空きの状態で知らせ済みでも、状態が変われば送る | R8-1 で知らせ済みのあと、動く子が 1 に減った | 開発班の知らせが 1 通(「空きが 4」) | 例外 |
| R8-7 | hub が動いているあいだは送らない | R8-1 で hub の状態が working | 知らせは無い | 異常系 |

## R9 `POST /api/slots` は班を受けて、その班の枠を書き、班の名前入りで知らせる  (リスク 中)
When `POST /api/slots` に `{"project","max","team"}` が届くと、サーバーは 5 班のどれか(無ければ dev)の枠を書いて記録を残し、知らない班なら 400 を返して何も書かない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R9-1 | 班の枠を書ける | `{"project":"p","max":3,"team":"design"}` | 2xx。`p.json` に `max_children_design:3`。記録に `kind:"slots"`, `max:3`, `team:"design"` | 正常系 |
| R9-2 | 班が無ければ開発 | `{"project":"p","max":4}` | `p.json` に `max_children_dev:4`、記録の `team` が `"dev"` | 正常系 |
| R9-3 | 知らない班は 400 | `{"project":"p","max":3,"team":"sales"}` | 400。`p.json` も記録も変わらない | 異常系 |
| R9-4 | hub への知らせに班の名前が入る | R9-1 | hub へ届く「数が変わった」知らせの文に「デザイン班」と「3」が入る | 正常系 |
