# くり返す異変を数えて知らせる(仕様)

2026-12-22。issue #55 の 2 本目の PR。計画の質問票 `dev-flow-55-idle-child`(ラウンド 2)で決めた内容。UI の深さは `ui:none`。
1 本目(`55-idle-child.md`)のマージのあとに作る。

## 目的

1 件ずつ見ると「既知の揺れ」で通ってしまう異変を、issue をまたいで数え、くり返していることを PM に知らせる。

## 1. 記録: `flow trouble`

- `flow trouble --kind <種類> --key "<何>" "<一言>"`。`--kind`・`--key`・一言はどれも必須。
- 種類は固定: `test-flaky`(落ちて、回し直したら通った)、`timeout`、`blocked`(道具や権限で止められた)、`frozen-mismatch`(凍結したテストケースの食い違い)、`other`。ほかは終了コード 2 で断り、使える種類を出す。
- key は前後の空白を取り、続く空白を 1 つにし、英字を小文字にそろえる。120 文字を超えたら断る。
- 記録したあと、同じプロジェクト・同じ種類で最近(数える期間)使われた key を新しい順に 10 個まで出す(表記ゆれを減らすため)。
- 子の指示文(5 つの班と短い指示)に「テストが落ちて回し直したら通ったときなど、異変は直っても必ず `flow trouble` で残す」と書く。

## 2. board が自動で拾う異変

`flow trouble` が無くても、記録から次を同じ仕組みで数える。

| 種類 | key | いつ |
|---|---|---|
| `stuck-repeat` | `3 回以上` | 1 つの題材で、期間のうちに詰まりが 3 回以上 |
| `delivery-wait` | 知らせの種類 | 自動の知らせが、5 分以上待ってから届いた(送った記録に待った秒数 `waited` を足す) |
| `idle` | `手を止めた子` | 止まりの知らせを送った |

## 3. 数え方

- プロジェクトごとに、種類と key の組で、期間のうちに出た**題材の数**を数える。同じ題材で何度起きても 1。hub とリーダーの題材は数えない。
- 既定は 7 日で 3 題材。設定ファイルの `trouble_days` と `trouble_topics`(1 以上の整数)で変えられる。正しくない値は既定にする。

## 4. 知らせ

- 基準に達したら PM へ 1 回送る(リーダーには回さない)。急ぎではないので、相手の手が空くまで待つ。
- 文に入れるもの: 種類、key、題材の一覧、最初の日時、対応の issue を結ぶコマンド。
- hub の行の返事待ちに `知らせ: くり返す異変 <種類> <key>(<n> 題材)` を出す。基準を下回るか、対応の issue が結ばれたら消える。
- 同じ種類と key の知らせは 1 回だけ。

## 5. 対応の issue を結ぶ: `flow trouble-link`

- `flow trouble-link --kind <種類> --key "<何>" <issue 番号>`。PM とリーダーが使い、班員からは断る(`flow merge-request` と同じ)。自動で拾う種類にも使える。
- 記録が無い種類と key の組は断る。何度も結んだら、最後のものが効く。
- 結んだ issue が完了するまで、知らせも表示も出さない。
- 完了のあとに、同じ異変が 1 題材でも起きたら、もう一度だけ PM へ知らせる(文に前の issue の番号を添える)。完了の時刻は、GitHub の閉じた時刻、無ければ完了の `step` の時刻。

## 6. テストの入口(seam)

- `flow` のコマンド(`flow.main`)、`compose.compose(data)` の hub の行、`courier.plan`。

## 7. 変えるファイル

`board/trouble.py`(新規・純粋関数)、`board/flow.py`、`board/outbox.py`、`board/redeliver.py`、`board/compose.py`、`board/courier.py`、`board/board_app.py`、`board/server.py`、`board/README.md`、`parallel.sh`、`teams/*.md`、`board/tests/`。要件の変更なし。
