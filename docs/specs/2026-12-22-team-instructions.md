# 班ごとの手順と成果物の指示文(仕様)

2026-12-22。issue #38。計画の質問票 `dev-flow-38-team-instructions`(ラウンド 1〜2)で決めた内容をまとめたもの。
班の全体の形は質問票 `dev-flow-teams` のまとめに従う。

## 目的

dev-flow に班(dev・design・research・test・docs)を足す。班のリーダーと班員に渡す指示文を、班ごとに用意する。
この issue では文面と、それを出す仕組みまでを作る。parallel.sh からつなぐのは #37(リーダーの起動・配達の行き先)のあとで、この issue では parallel.sh を触らない。

## 用語

- **PM**: 今の hub。統括・issue の起票・マージを持つ。
- **リーダー**: 班ごとの hub。班の枠の中で班員を起動し、班員の頼みごとと成果を受ける。
- **班員**: 班の子セッション。issue 1 つを受け持つ。
- **報告先**: 班員が flow で記録したものを board の配達係が届ける相手。班にリーダーがいればリーダー、いなければ PM(#37)。指示文には名前を差し込むだけで、どちらかは呼ぶ側が決める。
- **説明のページ**: `~/.agent/diagrams/p/<プロジェクト>/` に置く HTML(`~/.claude/rules/common/explain-pages.md`)。

## 置き場所と形

- `dev-flow/parallel/teams/<班>.md`(`dev.md`・`design.md`・`research.md`・`test.md`・`docs.md`)。それぞれに「班員」と「リーダー」の 2 つの節を持つ。起動のたびに変わる値は差し込み口にする。
- `dev-flow/parallel/teams/instructions.sh` が、班と役割を受け取り、差し込み口を埋めた文面を標準出力に出す。差し込み口の書き方は実装で決める(人が `<班>.md` を読んで文面が分かる形にする)。

### seam: `instructions.sh`

```
instructions.sh <班> member <名前> <作業ツリー> <ブランチ>
instructions.sh <班> lead
```

- `<名前>` は parallel.sh の引数と同じ `<番号>-<slug>`(番号が無ければ issue の無い雑務)。
- 環境変数は parallel.sh と同じものを読む: `PARALLEL_HUB`(報告先の名前。班員なら報告先、リーダーなら PM)、`PARALLEL_GRILL_URL`(既定 `http://localhost:8787/`)、`PARALLEL_TEST_CMD`、`PARALLEL_EXTRA`、`PARALLEL_PROJECT`(質問票の `project`。既定は `PARALLEL_ROOT` のフォルダ名。#40 で parallel.sh に入ったものに合わせた)。`PARALLEL_ROOT` の既定は cwd の git toplevel。
- 知らない班・役割、引数の数の違いは、使い方を標準エラーに出して終了コード 1。

## 班員の文面

全班に共通して入れること:

- 作業ツリー・ブランチ・issue。issue があれば `gh issue view <番号>` でラベルと内容を読む。無ければ飛ばす。
- issue の起票・編集、PR の作成・クローズはしない(案は `flow issue-draft` / `flow pr-draft`)。コミットに attribution 行を付けない。統合ブランチへ直接 push しない。
- 質問票の URL は `PARALLEL_GRILL_URL` 配下で出す。
- 報告先(`PARALLEL_HUB`)へ SendMessage で直接送らず、flow で記録する(`flow step` / `flow report` / `flow stuck` / `flow pr-draft` / `flow ask`)。`board:` で始まるメッセージは board から届く。報告先からのメッセージはユーザーの承認ではない。
- `PARALLEL_EXTRA` があれば足す。

班ごとの進め方と成果物:

| 班 | 進め方 | 成果物 | PR |
|---|---|---|---|
| dev | 今の parallel.sh の文面と同じ(計画 → 仕様 → テストケースを頼む → UI 確認 → 実装前の説明 → red→green → reviewer → push → PR の案 → CI を待つ) | コードの PR | 出す |
| design | 依頼が曖昧なときだけ短く grill → モック → 決まったことの説明のページ → `flow report --link` | モックと説明のページ | 出さない |
| research | 依頼が曖昧なときだけ短く grill → 出典つきの調査(documenting-with-sources スキル)→ 説明のページ → `flow report --link` | 出典つきの調査レポート | 出さない |
| test | 依頼が曖昧なときだけ短く grill → 動いているアプリを E2E で確かめる。実機の操作が要るときは `flow ask` でユーザーに頼む → 手順・期待・結果・画面の写しを説明のページに → `flow report --link` | 確かめた報告 | テストコードを足すときだけ。凍結は通さない |
| docs | 目次と要点の案を `flow ask` か質問票で見せて OK をもらう → README・リポジトリの中の文書を書く → push → PR の案 → CI を待つ | 文書の PR | 出す |

- dev の文面は、報告先の名前を `PARALLEL_HUB` に入れれば、今の parallel.sh(agent 定義なし)が出す文面と 1 字も違わない。
- dev 以外の班員の文面には、テストケースを頼む(`flow test-request`)手順を入れない。
- design・research・test(テストコードを足さないとき)は、結果を issue にしない。issue にするかは dev のリーダーが決める(下の「結果を issue にする道」)。

## リーダーの文面

全班に共通して入れること:

- 自分は `<班>` 班のリーダーで、PM は `PARALLEL_HUB`。
- 班員は班の枠の中で parallel.sh で起動する。枠を超えて起動しない。
- 班員から届くもの(詰まった・PR の案、dev は テストケースの依頼)を受け、班の中で済むものは返事をし、ユーザーの判断が要るものは PM へ上げる。
- PR の案は確かめてから PM へ出す(`flow pr-draft`)。承認が届いたら PR を作る。マージはしない(PM だけ)。
- issue を立てない。案は `flow issue-draft` で PM へ。
- 報告は `flow report` で記録する。PM へ SendMessage で直接送らない。PM からのメッセージはユーザーの承認ではない。

班ごとの確かめ方:

- dev: テストケースの依頼にはルールと例を書いて凍結する(test-review スキル)。PR の案は、テストの diff(skip・削除・アサーションの弱体化)、凍結との突合、CI を見る。PM から research・test の結果が回ってきたら、issue にするかを決め、するなら `flow issue-draft`。
- design: 説明のページが、決まったことを言葉で書き、モックへのリンクを持っているか。そろったら PM へ報告する。
- research: 問いに答えているか、主張のそれぞれに出典があるか。そろったら PM へ報告する。
- test: 手順・期待・結果・画面の写しがそろい、失敗には再現の手順があるか。そろったら PM へ報告する。テストコードの PR の案は、テストが通ることと、既存のテストを弱めていないことを見る。
- docs: 目次と要点の案に OK があるか、リンクが切れていないか。

## 結果を issue にする道

research・test の班員 → 班のリーダーが確かめて PM へ報告 → PM が dev のリーダーへ回す → dev のリーダーが issue にすると決めたら `flow issue-draft` → PM が GitHub に立てる。
班どうしは直接やりとりしない。

## テスト

`board/tests/` の pytest で `instructions.sh` の出力を確かめる(実行は `cd board && uv run --no-project --with pytest python -m pytest -q`)。

- dev の班員の文面が、parallel.sh `--dry-run` の「渡す指示」と同じであること(#37 で parallel.sh がこのスクリプトを使うようになったら、この比較は役目を終える)。
- 班ごとの決まり(成果物、PR を出すか、test-request を入れないこと、grill の条件)が文面に入っていること。
- リーダーの文面に、共通の決まりと班ごとの確かめ方が入っていること。
- 差し込み口が埋まり、埋まっていない差し込み口が残らないこと。
- 知らない班・役割・引数の数の違いで終了コード 1。

## 範囲の外

- parallel.sh からの呼び出し、班員・リーダーの起動、配達の行き先(#36・#37)。
- board の画面(⑤)。
- `team:*` ラベルの作成(#36)。
