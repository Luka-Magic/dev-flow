# #39 board の画面に班を出す 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#39 / 仕様: `docs/specs/2026-12-22-board-teams-ui.md`
- seam: `compose.compose(data)`(`GET /api/board` の中身: 行の `group`、タブの `groups` と `rows` の並び、`first_active`、hub の `slots.total`)/ `POST /api/slots`(#35 のまま。振る舞いは変えない)
- 画面(`board.html`)の見た目(見出しの枠の − +、班の札、絞り込みで見出しを残す、概要の枠の箱を消す)は ui-check のモックで確かめ、ここでは扱わない
- 作成: 2026-12-22(hub)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

例の共通の前提: プロジェクト `p` は設定があり、並列運用のラッパーがある(`slots` が null でない)。班は `dev` `design` `research` `test` `docs` の 5 つ、表示名は `teams.NAMES`。行の `team` は #35 の決まり(記録 → ラベル → `dev`)で決まる。「#N(班)」は issue N の行で、その行の `team` が 班 であることを表す。

## R1 番号のある行の `group` は自分の `team`、番号の無い行は `null`  (リスク 中)
Ubiquitous: `compose.compose` が作るタブの各行の `group` は、番号のある行なら(R2 の sub-issue を除き)その行の `team`、番号の無い行(Plans のチップ)なら `null` である

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R1-1 | 開発班の行 | #5(dev) | #5 の `group` が `"dev"` | 正常系 |
| R1-2 | デザイン班の行 | #6(design) | #6 の `group` が `"design"` | 正常系 |
| R1-3 | 班の記録もラベルも無い行は開発班 | #7(記録・ラベルなし) | #7 の `team` も `group` も `"dev"` | 境界値 |
| R1-4 | 番号の無い行は `null` | 計画の質問票の行(`issue` が null) | その行の `group` が `null` | 境界値 |
| R1-5 | hub の行には班が無い | R1-1 と同じ | `tab.hub.row` の `group` が `null`(または `group` の欄が無い) | 例外 |

## R2 親が同じタブにある sub-issue は、親の班に入る  (リスク 高)
Ubiquitous: 親が同じタブの表にある sub-issue(`depth` 1 の行)の `group` は、自分の `team` にかかわらず親の `group` で、行は親の直後に並ぶ。親が表に無い sub-issue の `group` は自分の `team` である

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R2-1 | 親と違う班の sub-issue は親の班に入る | #10(dev)、その sub-issue #11(design) | #11 の `group` が `"dev"`、`team` は `"design"` のまま、`depth` 1 | 正常系 |
| R2-2 | 親の直後に並ぶ | R2-1 に #12(dev)を足す | `rows` の番号の並びが #10, #11, #12 | 正常系 |
| R2-3 | 違う班の sub-issue だけでは、その班の見出しは出ない | R2-1 だけ(ほかの行なし) | `groups` の `team` の並びが `["dev"]` だけ | 境界値 |
| R2-4 | 親と同じ班の sub-issue | #10(design)、その sub-issue #11(design) | 両方の `group` が `"design"` | 正常系 |
| R2-5 | 親が表に無い sub-issue は自分の班 | #21(test)の親は #20 だが、#20 はこのタブに無い | #21 の `group` が `"test"` | 例外 |
| R2-6 | 親の班が開発班以外でも親に従う | #30(research)、その sub-issue #31(dev)、ほかに #32(dev) | #31 の `group` が `"research"`。`rows` の並びは #30, #31 が調査班のまとまりに、#32 が開発班のまとまりに入る | 正常系 |

## R3 タブの `rows` は、班の固定の順にまとめ、班の中は今の並びのまま  (リスク 高)
Ubiquitous: タブの `rows` のうち番号のある行は、`group` が 開発 → デザイン → 調査 → テスト → 文書 の順にまとまり、同じ班の中では今の並び(番号順、sub-issue は親の直後)を保つ。番号の無い行も `rows` に残る

| ID | 振る舞い | 入力 | 期待結果(番号のある行の並び) | 分類 |
|---|---|---|---|---|
| R3-1 | 班の固定の順にまとまる | #1(docs), #2(design), #3(dev), #4(research), #5(test) | #3, #2, #4, #5, #1 | 正常系 |
| R3-2 | 班の中は番号順 | #9(design), #2(dev), #4(design), #7(dev) | #2, #7, #4, #9 | 正常系 |
| R3-3 | 全部開発班なら今の並びと同じ | #3, #1, #2(すべて dev) | #1, #2, #3 | 境界値 |
| R3-4 | 番号の無い行は消えない | R3-2 に計画の質問票の行を 1 つ足す | `rows` の数が 5。番号のある行の並びは R3-2 と同じ(番号の無い行の位置は問わない) | 境界値 |
| R3-5 | 完了の行も同じ規則でまとまる | #1(design, 完了), #2(dev, 進行中) | #2, #1 | 正常系 |
| R3-6 | `counts` は並べ替えで変わらない | R3-5 | `counts` が `{active:1, todo:0, done:1}`(並べ替える前と同じ値) | 境界値 |

## R4 `first_active` は、並べ替えたあとの `rows` で最初の終わっていない行を指す  (リスク 中)
Ubiquitous: タブの `first_active` は、班ごとにまとめたあとの `rows` で、`status` が `done` でない最初の行の位置で、そのような行が無ければ `null` である

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R4-1 | 並べ替えたあとの位置を指す | #1(design, 進行中), #2(dev, 完了)(番号の無い行なし) | `rows` が #2, #1 の順で、`first_active` が 1 | 正常系 |
| R4-2 | 全部終わっていれば `null` | #1(design, 完了), #2(dev, 完了) | `first_active` が `null` | 境界値 |
| R4-3 | 指す行は終わっていない行 | R3-1 で #3 だけ完了、ほかは進行中 | `rows[first_active]` が #2 の行 | 正常系 |

## R5 タブの `groups` は、番号のある行がある班だけを固定の順に並べる  (リスク 高)
Ubiquitous: タブの `groups` は、`group` が null でない行を 1 つ以上持つ班だけを、開発 → デザイン → 調査 → テスト → 文書 の順に並べた `{"team","name","slots"}` の並びである

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R5-1 | 行のある班だけ、固定の順 | #1(docs), #2(design), #3(dev) | `groups` の `team` が `["dev","design","docs"]` | 正常系 |
| R5-2 | 表示名が入る | R5-1 | `name` がそれぞれ `"開発班"` `"デザイン班"` `"文書班"` | 正常系 |
| R5-3 | 全部開発班なら見出しは 1 つ | #1, #2(dev) | `groups` の長さ 1、`team` `"dev"`、`name` `"開発班"` | 境界値 |
| R5-4 | 番号の無い行だけのタブは見出しなし | 計画の質問票の行だけ | `groups` が `[]` | 境界値 |
| R5-5 | 番号の無い行は班に数えない | #1(design) と番号の無い行 1 つ | `groups` の `team` が `["design"]` | 境界値 |
| R5-6 | 完了の行しかない班も見出しが出る | #1(test, 完了), #2(dev, 進行中) | `groups` の `team` が `["dev","test"]` | 正常系 |
| R5-7 | 1 つの班の見出しは 1 回だけ | #1, #2, #3(design) | `groups` の長さ 1 | 境界値 |

## R6 `groups` の `slots` は、hub の `slots.teams.<班>` に `limit` を足したもの。ラッパーが無ければ `null`  (リスク 高)
Ubiquitous: `groups` の各要素の `slots` は、hub の `slots` が null でなければ `{**slots.teams.<班>, "limit": slots.limit}`(`max` `effective` `running` `free` `limit`)で、hub の `slots` が null か hub が無ければ `null` である

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R6-1 | 班の枠が入る | board の数 design 3。#2(design)にセッションあり。`slots.limit` 6 | デザイン班の `slots` が `{max:3, effective:3, running:1, free:2, limit:6}` | 正常系 |
| R6-2 | 開発班は hub の開発の値 | board の数 dev 5、#1(dev)と #3(dev)にセッションあり | 開発班の `slots` の `max` 5、`effective` 5、`running` 2、`free` 3 で、hub の `slots.teams.dev` と同じ値に `limit` が足されたもの | 正常系 |
| R6-3 | 数を決めていない班は既定 | research の数なし、#4(research)にセッションなし | 調査班の `slots` が `{max:null, effective:2, running:0, free:2, limit:<slots.limit>}` | 境界値 |
| R6-4 | `limit` は hub の `slots.limit` | 設定の `slots_limit` 10 | どの班の `slots.limit` も 10 | 境界値 |
| R6-5 | ラッパーが無いと `null` | 設定に `wrapper` が無い(hub の `slots` が null)。#1(dev), #2(design) | `groups` は 2 つ出て、どちらも `slots` が `null` | 例外 |
| R6-6 | 設定の無いタブ(hub が無い)も `null` | 「その他」のタブなど hub の無いタブに #1 の行 | `groups` の各 `slots` が `null`(例外を出さない) | 例外 |

## R7 hub の `slots.total` は、5 班の `running` と `effective` の合計  (リスク 中)
Ubiquitous: hub の `slots` が null でなければ、`slots.total` は `{"running": 5 班の running の合計, "effective": 5 班の effective の合計, "label": "子 <running> / <effective>"}` で、今までの `slots` の欄(`label` など開発班の値)は変わらない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R7-1 | 既定の数の合計 | 班の数はどれも決めていない(開発 5・ほか 2)。動いている子: 開発 2、デザイン 1 | `slots.total` が `{running:3, effective:13, label:"子 3 / 13"}` | 正常系 |
| R7-2 | 決めた数も足す | board の数 dev 4、design 3、test 0。動いている子なし | `total.effective` 11(4+3+2+0+2)、`total.running` 0、`label` `"子 0 / 11"` | 境界値 |
| R7-3 | 開発班の `label` はそのまま | R7-1 | `slots.label` が `"子 2 / 5"` | 正常系 |
| R7-4 | 合計は `slots.teams` と一致する | R7-2 | `total.effective` が `slots.teams` の 5 つの `effective` の和、`total.running` が `running` の和 | 正常系 |
| R7-5 | ラッパーが無ければ `slots` ごと null | 設定に `wrapper` が無い | hub の `slots` が `null`(`total` を作ろうとして例外を出さない) | 例外 |

## R8 `POST /api/slots` の班の扱いは #35 のまま  (リスク 低)
When 画面の班の見出しから `POST /api/slots {"project","max","team"}` が届くと、サーバーは #35 と同じくその班の枠を書く

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R8-1 | 見出しから送る形で書ける | `{"project":"p","max":1,"team":"docs"}` | 2xx。`p.json` に `max_children_docs:1`。続く `compose` で文書班の `groups[].slots.max` が 1 | 正常系 |
| R8-2 | 上限を超えると断る | `{"project":"p","max":<slots.limit>+1,"team":"design"}` | 400。`p.json` が変わらない | 異常系 |
