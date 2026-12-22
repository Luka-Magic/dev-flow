# #37 班のリーダーと、配達の行き先 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#37 / 仕様: `docs/specs/2026-12-22-team-leaders.md`
- seam: `compose.compose(data)`(行、行の `outbox` の宛先と文)/ `outbox.due` / `redeliver.plan(board, now)` / `flow.main` / `parallel.sh` と `hub-session.py`(CLI。tmux・claude は偽物)/ `teams/instructions.sh` の出力
- 作成: 2026-12-22(hub)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

例の共通の前提: プロジェクト `p`、PM の名前 `p-hub`(`PARALLEL_HUB=p-hub`)。デザイン班のリーダーの名前は `p-design-lead`、開発班は `p-dev-lead`。「リーダーがいる」は、その名前の対話のセッションが動いていること。「#N(班)」は issue N の行で、その行の `team` が 班 であること。「宛先」は、配達で実際に届くセッションの名前。

## R1 リーダーの名前は、PM の名前の末尾の `-hub` を取って `-<班>-lead` を付けたもの  (リスク 中)
Ubiquitous: 班 T のリーダーの名前は、PM の名前が `-hub` で終わればそれを取ったもの、終わらなければ PM の名前そのものに `-T-lead` を付けたもので、tmux の窓の名前は `T-lead` である

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R1-1 | `-hub` を取って付ける | `PARALLEL_HUB=p-hub`、`parallel.sh --dry-run --lead design` | 起動する名前が `p-design-lead`、窓が `design-lead` | 正常系 |
| R1-2 | `-hub` で終わらない名前はそのまま | `PARALLEL_HUB=pm-a`、`--lead test` | 名前が `pm-a-test-lead` | 境界値 |
| R1-3 | 途中の `-hub` は取らない | `PARALLEL_HUB=my-hub-x`、`--lead docs` | 名前が `my-hub-x-docs-lead` | 境界値 |
| R1-4 | 開発班にもリーダーを起動できる | `PARALLEL_HUB=p-hub`、`--lead dev` | 名前が `p-dev-lead`、窓が `dev-lead` | 正常系 |

## R2 `parallel.sh --lead <班>` は、本体で `hub-session.py <名前> --window <班>-lead` を、リーダーの環境と引数で実行する  (リスク 高)
When `parallel.sh --lead <班>` が呼ばれると、`PARALLEL_ROOT` で `hub-session.py <リーダーの名前> --window <班>-lead` を実行し、`PARALLEL_ROLE=lead`・`PARALLEL_TEAM=<班>`・`PARALLEL_HUB=<PM>`・`BOARD_PROJECT=<プロジェクト>` を渡し、claude に `--model`・子と同じ軽い起動の引数・`--append-system-prompt <リーダーの文面>` を渡し、最初の指示は打たない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R2-1 | 実行するコマンド | `--dry-run --lead design` | 出力に `hub-session.py` と `p-design-lead` と `--window design-lead` を含む行がある。作業フォルダが `PARALLEL_ROOT` | 正常系 |
| R2-2 | 環境変数 | R2-1 | 出力(か偽の tmux が受けた起動)に `PARALLEL_ROLE=lead`・`PARALLEL_TEAM=design`・`PARALLEL_HUB=p-hub`・`BOARD_PROJECT=p` が入る | 正常系 |
| R2-3 | リーダーの文面を system prompt で渡す | R2-1 | `--append-system-prompt` があり、その中身が `teams/instructions.sh design lead` の出力と同じ | 正常系 |
| R2-4 | モデルは `PARALLEL_LEAD_MODEL` が先 | `PARALLEL_LEAD_MODEL=m-lead`、`PARALLEL_MODEL=m-child` | `--model` が `m-lead` | 正常系 |
| R2-5 | 無ければ `PARALLEL_MODEL` | `PARALLEL_LEAD_MODEL` なし、`PARALLEL_MODEL=m-child` | `--model` が `m-child` | 境界値 |
| R2-6 | どちらも無ければ `opus[1m]` | どちらもなし | `--model` が `opus[1m]` | 境界値 |
| R2-7 | 子と同じ軽い起動の引数 | R2-1 | 子の起動行と同じ `--strict-mcp-config`・`--settings <子の設定>`・`--disallowedTools …` が入る | 正常系 |
| R2-8 | 最初の指示を打たない | `--lead design`(本当の起動、偽の tmux) | 起動のあと、偽の tmux に `send-keys` で指示の文が送られていない | 例外 |
| R2-9 | `--dry-run` は何も起動しない | R2-1 | 偽の tmux に窓を作る・起動するコマンドが届かない。終了 0 | 正常系 |
| R2-10 | `--new`・`--no-attach` を `hub-session.py` へ渡す | `--dry-run --lead design --new --no-attach` | `hub-session.py` のコマンドに `--new` と `--no-attach` が入る | 正常系 |

## R3 `--lead` の形が正しくなければ、何も起動せず終了コード 1  (リスク 高)
If `--lead` の班が知らない班か無い、`PARALLEL_HUB` が空、または起動する名前か `--team` が一緒にあるなら、then `parallel.sh` は理由を標準エラーに出し、何も起動せず終了コード 1 で終わる

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R3-1 | 知らない班 | `--lead sales` | 終了 1。`hub-session.py` が呼ばれない | 異常系 |
| R3-2 | 班が無い | `--lead`(最後の引数) | 終了 1 | 異常系 |
| R3-3 | PM の名前が空 | `PARALLEL_HUB=`、`--lead design` | 終了 1 | 異常系 |
| R3-4 | 起動する名前と一緒 | `--lead design 12-logo` | 終了 1。作業ツリーが増えない | 異常系 |
| R3-5 | `--team` と一緒 | `--lead design --team design` | 終了 1 | 異常系 |

## R4 `hub-session.py` は `--window <名前>` を受け、省けば今までどおり `hub`  (リスク 中)
Ubiquitous: `hub-session.py` が作る・使う tmux の窓の名前は、`--window <名前>` があればその名前、無ければ `hub` で、判定(3・4・5・6、会話の開き直し)は #34 と同じである

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R4-1 | 窓の名前を変えられる | `hub-session.py p-design-lead --window design-lead --dry-run`、セッションはあるが窓 `design-lead` は無い | `new-window` のコマンドの窓の名前が `design-lead` | 正常系 |
| R4-2 | 省けば `hub` | `hub-session.py p-hub --dry-run`、同じ状態 | 窓の名前が `hub`(#34 の R4 のまま) | 正常系 |
| R4-3 | もう動いていれば起動しない | `p-design-lead` の対話のセッションが動いている | 終了 3 | 異常系 |
| R4-4 | 窓が使われていれば断る | 窓 `design-lead` で claude 以外のプログラムが動いている | 終了 4 | 異常系 |
| R4-5 | 窓が殻だけなら置き換える | 窓 `design-lead` が殻だけ | `respawn-window -k` で窓 `design-lead` を使う | 境界値 |
| R4-6 | 同じ名前の会話があれば開き直す | `p-design-lead` の会話が今の設定フォルダにある(動いていない) | 起動のコマンドがその会話を開き直す(#34 と同じ引数) | 正常系 |
| R4-7 | `BOARD_PROJECT` も窓へ渡す | `BOARD_PROJECT=p` の環境で R4-1 | 起動のコマンドに `-e BOARD_PROJECT=p` がある | 正常系 |

## R5 リーダーは班員の枠にも数にも入らない  (リスク 高)
Ubiquitous: リーダーの窓(`<班>-lead`)とリーダーの行は、`parallel.sh` の起動の枠の判定・`--status` の動いている子の数・board の班の `running` のどれにも数えない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R5-1 | 起動の枠に数えない | 窓 `design-lead` と `design-3` が動いている(design の枠 2)。`12-logo`(design)を起動 | 終了 0(動いている班員は 1) | 境界値 |
| R5-2 | `--status` に数えない | 窓 `design-lead` だけ | design の数の行が出ない(子がいない班は出さない)。dev は `0 / 上限 5` | 境界値 |
| R5-3 | 開発のリーダーの窓は dev に数えない | 窓 `dev-lead` と `1`〜`4` | dev の動いている子 4 | 境界値 |
| R5-4 | board の班の数に入れない | デザイン班のリーダーが動いている、デザイン班の班員なし | hub の `slots.teams.design.running` が 0 | 正常系 |

## R6 班員の指示は班の文面から出し、報告先はリーダーの窓があればリーダー  (リスク 高)
When `parallel.sh` が班員を起動すると、指示は開発班で agent 定義があるときだけ今の短い指示、それ以外は `teams/instructions.sh <班> member` の出力にし、報告先の名前(文面の中と `PARALLEL_HUB`)は tmux のセッションに窓 `<班>-lead` があればリーダー、無ければ PM にする

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R6-1 | ほかの班は班の文面 | `--dry-run 12-logo`(design)、agent 定義なし | 「渡す指示」に `teams/instructions.sh design member` の出力(同じ名前・作業ツリー・ブランチで)がそのまま入る | 正常系 |
| R6-2 | ほかの班は agent 定義があっても `--agent` を付けない | R6-1 を agent 定義(`issue-worker`)ありで | 起動行に `--agent` が無い。指示は R6-1 と同じ班の文面 | 例外 |
| R6-3 | 開発班で agent 定義ありなら短い指示 | `--dry-run 13-api`(dev)、agent 定義あり | 起動行に `--agent issue-worker`。指示は短い指示 | 正常系 |
| R6-4 | 開発班で agent 定義なしなら班の文面 | `--dry-run 13-api`(dev)、agent 定義なし | 指示が `teams/instructions.sh dev member` の出力と一致 | 正常系 |
| R6-5 | リーダーの窓があれば報告先はリーダー | 窓 `design-lead` がある。`--dry-run 12-logo`(design) | 起動行の `PARALLEL_HUB="p-design-lead"`。指示の中の報告先も `p-design-lead` | 正常系 |
| R6-6 | 無ければ PM | 窓 `design-lead` が無い | `PARALLEL_HUB="p-hub"`。指示の中も `p-hub` | 正常系 |
| R6-7 | ほかの班のリーダーの窓は関係ない | 窓 `test-lead` だけある。`12-logo`(design) | `PARALLEL_HUB="p-hub"` | 境界値 |
| R6-8 | 班の行と性格は今どおり | R6-1、`PARALLEL_PERSONA` あり | 指示に `班: design` の行が 1 つと、性格の段落がある | 正常系 |

## R7 `flow stuck --kind`・`flow merge-request`・`flow tell` が記録を書き、形が違えば何も書かない  (リスク 高)
When `flow stuck … --kind <user|team|cross>`・`flow merge-request <PR>`・`flow tell <班> "<文>"` が呼ばれると、flow は決まった形の記録を 1 件書き、知らない種類・班、PR の URL でも番号でもない値、空の文なら何も書かずに 0 以外で終わる。`merge-request` と `tell` は `PARALLEL_ROLE=child` から断る

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R7-1 | 詰まりに種類 | `flow stuck "DB に入れない" --kind team --topic 12` | 終了 0。最後の記録が `kind:"stuck"`、`scope:"team"` | 正常系 |
| R7-2 | 種類を省けば `scope` を書かない | `flow stuck "DB に入れない" --topic 12` | 最後の記録に `scope` のキーが無い | 境界値 |
| R7-3 | 知らない種類 | `flow stuck "x" --kind boss` | 0 以外。記録が増えない | 異常系 |
| R7-4 | マージの依頼(URL) | `PARALLEL_ROLE=lead` で `flow merge-request https://github.com/o/r/pull/9 --topic 12` | 終了 0。`records/p/12.jsonl` の最後が `kind:"merge_request"`、`request_id` があり、`pr` が PR を表す | 正常系 |
| R7-5 | マージの依頼(番号) | `flow merge-request 9 --topic 12`(lead) | 終了 0。`kind:"merge_request"` | 正常系 |
| R7-6 | PR でない値 | `flow merge-request abc`(lead) | 0 以外。記録が増えない | 異常系 |
| R7-7 | 班員からは断る | `PARALLEL_ROLE=child` で R7-4 | 0 以外。記録が増えない | 異常系 |
| R7-8 | PM からリーダーへ | PM の環境で `flow tell design "#12 を先に"` | 終了 0。`records/p/_lead-design.jsonl` の最後が `kind:"tell"`、`tell_id` があり、`text:"#12 を先に"` | 正常系 |
| R7-9 | 知らない班へ tell | `flow tell sales "x"` | 0 以外。どの記録も増えない | 異常系 |
| R7-10 | 空の文 | `flow tell design ""` | 0 以外 | 異常系 |
| R7-11 | 班員から tell は断る | `PARALLEL_ROLE=child` で R7-8 | 0 以外。`_lead-design.jsonl` が増えない | 異常系 |

## R8 リーダーのセッションが `--topic` なしで書くと、リーダーの題材に入る  (リスク 中)
While `PARALLEL_ROLE=lead` で `PARALLEL_TEAM` が 5 班のどれかで、本体のフォルダで動いているあいだ、`--topic` の無い flow の記録は `_hub` ではなく `_lead-<班>` に入る

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R8-1 | リーダーの題材に入る | `PARALLEL_ROLE=lead PARALLEL_TEAM=design`、本体のフォルダで `flow report "班員を 2 人起動した"` | `records/p/_lead-design.jsonl` に report が 1 件。`_hub.jsonl` は増えない | 正常系 |
| R8-2 | `--topic` があればその題材 | R8-1 に `--topic 12` | `records/p/12.jsonl` に入る | 正常系 |
| R8-3 | 班が無ければ今どおり | `PARALLEL_ROLE=lead`、`PARALLEL_TEAM` なし | 今と同じ置き場所(`_hub`)に入る | 例外 |
| R8-4 | 知らない班なら今どおり | `PARALLEL_ROLE=lead PARALLEL_TEAM=sales` | `_lead-sales.jsonl` ができない | 例外 |
| R8-5 | PM は今どおり | `PARALLEL_ROLE` なし(PM)で `flow report "x"` | `_hub.jsonl` に入る | 正常系 |

## R9 行の班のリーダーがいれば、テストケースの依頼・案の知らせ・詰まり・PR 案の承認・子の数はリーダーへ、いなければ PM へ  (リスク 高)
When 配達するものの宛先を送る時点で決めると、テストケースの依頼・PR 案の知らせ・詰まりの知らせ・PR 案の承認・回答の届け直し(子がいないとき)・質問票のチャットの知らせ(子がいないとき)・その班の子の数の変更は、行の班のリーダーがいればリーダー、いなければ PM へ届く

| ID | 振る舞い | 入力 | 期待結果(宛先) | 分類 |
|---|---|---|---|---|
| R9-1 | テストケースの依頼 | #12(design) に `test_request`、`p-design-lead` がいる | `p-design-lead` | 正常系 |
| R9-2 | リーダーがいなければ PM | R9-1 で `p-design-lead` がいない | `p-hub` | 正常系 |
| R9-3 | PR 案の知らせ | #12(design) に `pr_draft`、リーダーがいる | `p-design-lead`(文は R12-1) | 正常系 |
| R9-4 | 詰まりの知らせ | #12(design) に種類なしの `stuck`、リーダーがいる | `p-design-lead` | 正常系 |
| R9-5 | PR 案の承認 | #12(design) の PR 案を board で承認(マージまで)、リーダーがいる | `p-design-lead` | 正常系 |
| R9-6 | 子の数の変更 | `POST /api/slots {"team":"design","max":3}`、リーダーがいる | `p-design-lead` | 正常系 |
| R9-7 | 開発班の子の数でリーダーがいない | `POST /api/slots {"team":"dev","max":4}`、`p-dev-lead` なし | `p-hub` | 正常系 |
| R9-8 | ほかの班のリーダーへは送らない | #12(design) に `test_request`、`p-test-lead` だけいる | `p-hub` | 境界値 |
| R9-9 | 回答の届け直し・子がいない | #12(design) の質問票の回答が届き、#12 に子がいない、リーダーがいる | 届け直しの宛先 `p-design-lead` | 正常系 |
| R9-10 | チャットの知らせ・子がいない | #12(design) の質問票でチャット、#12 に子がいない、リーダーがいる | `p-design-lead` | 正常系 |
| R9-11 | 子がいればチャットは子へ(今どおり) | R9-10 で #12 に子がいる | #12 の子のセッション | 例外 |
| R9-12 | 宛先は送る時点で決まる | R9-2 の状態で記録が出たあと、送る前に `p-design-lead` が動き出した | `p-design-lead` | 境界値 |

## R10 issue 案・マージの依頼は PM へ、`flow tell` はリーダーだけへ、ほかは今どおり  (リスク 高)
Ubiquitous: issue 案の知らせと承認、マージの依頼は、リーダーがいても PM へ届き、`flow tell` はその班のリーダーにだけ届き(いなければ動くまで待ち、PM へ回さない)、「直して」・指示・確認への答え・詰まったへの返事は今どおりその行か質問した本人へ届く

| ID | 振る舞い | 入力 | 期待結果(宛先) | 分類 |
|---|---|---|---|---|
| R10-1 | issue 案の知らせは PM | #12(design) に `issue_draft`、リーダーがいる | `p-hub` | 正常系 |
| R10-2 | issue 案の承認は PM | R10-1 の案を承認 | `p-hub` | 正常系 |
| R10-3 | マージの依頼は PM | `_lead-design` か #12 に `merge_request` | `p-hub` | 正常系 |
| R10-4 | tell はリーダー | `_lead-design` に `tell`、`p-design-lead` がいる | `p-design-lead` | 正常系 |
| R10-5 | リーダーがいなければ待つ | R10-4 で `p-design-lead` がいない | 送られない(状態が宛先待ち)。`p-hub` へも送られない | 異常系 |
| R10-6 | 動いたら届く | R10-5 のあと `p-design-lead` が動いた | `p-design-lead` へ 1 回 | 正常系 |
| R10-7 | 「直して」は今どおり | #12(design) の PR 案に「直して」、リーダーがいる | #12 の子のセッション | 例外 |
| R10-8 | 確認への答えは質問した本人 | #12 で子が出した `flow ask` に答えた、リーダーがいる | 質問した子のセッション | 例外 |

## R11 リーダーの題材から出たものの届け先  (リスク 高)
Ubiquitous: リーダーの題材(`_lead-<班>`)の `flow report`(`--check` を除く)・詰まり・issue 案・PR 案の知らせは PM へ届き、その題材の承認と「直して」はリーダー本人へ届き、班員の行に書いた報告はだれが書いても届けない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R11-1 | リーダーの報告は PM へ | `_lead-design` に `report`「#12 を cross で上げる」 | `p-hub` へ 1 通。文に報告の文が入る | 正常系 |
| R11-2 | `--check` の報告は送らない | `_lead-design` に `report`(`check` あり) | 送るものが無い | 境界値 |
| R11-3 | リーダーの詰まりは PM へ | `_lead-design` に `stuck` | `p-hub` | 正常系 |
| R11-4 | リーダーの issue 案は PM へ | `_lead-design` に `issue_draft` | `p-hub` | 正常系 |
| R11-5 | リーダーの PR 案の知らせは PM へ | `_lead-design` に `pr_draft` | `p-hub` | 正常系 |
| R11-6 | その承認はリーダー本人へ | R11-5 の案を承認 | `p-design-lead` | 正常系 |
| R11-7 | 班員の行の報告は届けない | #12(design) に `report`(子が書いた / リーダーが `--topic 12` で書いた) | どちらも送るものが無い | 例外 |

## R12 リーダーへ送る文には、承認・詰まりの扱いが入る  (リスク 高)
Ubiquitous: リーダーへ送る承認の文は、マージまでなら「記録の全文で PR を作り、CI が通ったら `flow merge-request <PR の URL> --topic <番号>` で頼み、自分ではマージしない」こと、PR を作るまでなら「PR を作り、マージは頼まない」ことを含み、詰まりの文は種類ごとの扱いを含む。PM へ送る文は、リーダーがいないとき今の文と同じ(種類の付いた詰まりだけ種類を書き足す)

| ID | 振る舞い | 入力 | 期待結果(文) | 分類 |
|---|---|---|---|---|
| R12-1 | PR 案の知らせ(リーダー) | R9-3 | `#12` と `PR 案` を含む | 正常系 |
| R12-2 | 承認(マージまで) | R9-5 | `flow merge-request` と `--topic 12` を含み、自分でマージしないことが書いてある | 正常系 |
| R12-3 | 承認(PR を作るまで) | R9-5 でマージを頼まない承認 | PR を作ることを含み、`flow merge-request` を含まない | 正常系 |
| R12-4 | 詰まり `team` | #12(design) に `scope:"team"` の stuck、リーダーがいる | 班の中で解いて班員へ返すことが書いてある | 正常系 |
| R12-5 | 詰まり `cross` | `scope:"cross"` | `flow report` で PM へ上げることが書いてある | 正常系 |
| R12-6 | 詰まり `user` | `scope:"user"` | 写しであり、手は要らないことが書いてある | 正常系 |
| R12-7 | 詰まり 種類なし | `scope` なし | 仕分けることが書いてある | 正常系 |
| R12-8 | リーダーがいなければ PM へ今の文 | R9-2(PR 案の知らせ、リーダーなし) | 宛先 `p-hub`、文が今の PR 案の知らせ(#42 の R1-1 の全文)と完全一致 | 正常系 |
| R12-9 | 種類付きの詰まりを PM へ | #12(design) に `scope:"cross"` の stuck、リーダーなし | 宛先 `p-hub`。文は今の詰まりの文に `cross` の種類が書き足されたもの | 境界値 |
| R12-10 | 種類なしの詰まりを PM へは今の文 | `scope` なし、リーダーなし | 今の詰まりの文と完全一致 | 境界値 |

## R13 マージの依頼の文には、PR と最後の PR 案の承認の記録が入り、重なれば最後の 1 件だけ送る  (リスク 高)
When PM へマージの依頼を送ると、文には PR と、その行の最後の PR 案の承認の記録(「承認(マージまで)」「承認(PR を作るまで。マージはユーザーに確かめる)」「承認の記録なし(「issue + 全自動」の issue でなければ、マージしない)」のどれか)が入り、同じ PR の依頼が重なれば最後の 1 件だけを送る

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R13-1 | マージまでの承認 | #12 の最後の PR 案に承認(マージまで)、`merge_request` pull/9 | 文に `pull/9`(か `#9`)と「承認(マージまで)」 | 正常系 |
| R13-2 | PR を作るまでの承認 | 承認(PR を作るまで) | 文に「承認(PR を作るまで。マージはユーザーに確かめる)」 | 正常系 |
| R13-3 | 承認の記録が無い | PR 案はあるが承認が無い | 文に「承認の記録なし(「issue + 全自動」の issue でなければ、マージしない)」 | 異常系 |
| R13-4 | 見るのは最後の PR 案 | PR 案 A(承認・マージまで)のあと PR 案 B(承認なし) | 「承認の記録なし…」 | 境界値 |
| R13-5 | 重なれば最後の 1 件 | 同じ pull/9 の `merge_request` が 2 件 | PM へ送るのは 1 通(後の `request_id` のもの) | 境界値 |
| R13-6 | 違う PR は別々 | pull/9 と pull/10 の依頼 | 2 通 | 正常系 |

## R14 同じものは 1 回だけ届け、自動の知らせは手が空いてから送り、`BOARD_REDELIVER=0` で止まる  (リスク 高)
Ubiquitous: 1 つの配達するものは 1 回だけ届き(リーダーへ届けたあとリーダーが止まっても PM へ送り直さない)、`merge_request` と `tell` を含む自動の知らせは相手の手が空いてから送り、`BOARD_REDELIVER=0` では送らない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R14-1 | リーダーに届いたら PM へ送り直さない | R9-1 がリーダーに届いた(`sent` の記録 delivered)あと、リーダーが止まった | 次の配達で同じキーのものが無い(`p-hub` へも送らない) | 正常系 |
| R14-2 | 相手が動いているあいだは待つ | R10-4 で `p-design-lead` が working | 送らない(状態 busy) | 異常系 |
| R14-3 | マージの依頼も待つ | R10-3 で `p-hub` が working | 送らない | 異常系 |
| R14-4 | `BOARD_REDELIVER=0` で止まる | R10-3・R10-4 を `BOARD_REDELIVER=0` で | どちらも送らない | 異常系 |
| R14-5 | 承認は動いていても送る(今どおり) | R9-5 で `p-design-lead` が working | 送る | 例外 |

## R15 空きの知らせは、リーダーがいればリーダーへ、いなければ開発班は今どおり、ほかの班はリーダーの起動を促す  (リスク 高)
When 見張りが班ごとに空きを見ると、リーダーがいる班は効く枠に空きと着手できる issue があり、リーダーが手を止めて待つ時間がたっていればリーダーへ「空きが k ある。班の Todo の上から選んで始めて」を送り、リーダーのいない開発班は今どおり PM へ送り、リーダーのいないほかの班は着手できる issue があって枠が 0 でなければ PM へリーダーの起動を促す知らせを送る

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R15-1 | リーダーへ送る | design の数を決めていない(効く 2)、班員 0、#12(design) が着手できる、`p-design-lead` が待って時間がたった | `p-design-lead` へ 1 通。文に「空きが 2」と「Todo の上から」 | 正常系 |
| R15-2 | リーダーのいる班は数を決めていなくても送る | R15-1(数なし) | 送る(#35 R8-3 と違う) | 境界値 |
| R15-3 | 着手できる issue が無ければ送らない | R15-1 で #12 に子がいる | リーダーへの空きの知らせは無い | 異常系 |
| R15-4 | 空きが無ければ送らない | design の数 1、班員 1 | 送らない | 境界値 |
| R15-5 | リーダーが動いているあいだは送らない | R15-1 で `p-design-lead` が working | 送らない | 異常系 |
| R15-6 | 同じ空きの状態では 1 回だけ | R15-1 を送ったあと(記録は `_lead-design` に残る)、状態が変わらない | 2 通目は無い。知らせ済みの記録が `records/p/_lead-design.jsonl` にある | 境界値 |
| R15-7 | リーダーの行は動いている子に数えない | R15-1 でリーダーの行がある | 「空きが 2」のまま | 境界値 |
| R15-8 | 開発班でリーダーなしは今どおり | dev の数 5、子 2、着手できる issue あり、PM が待っている、`p-dev-lead` なし | `p-hub` へ今の文(「子を始めて」) | 正常系 |
| R15-9 | 開発班でリーダーなし・数を決めていない | dev の数なし | 送らない(今どおり) | 境界値 |
| R15-10 | ほかの班でリーダーなし: 起動を促す | design の数なし、#12(design) が着手できる、`p-design-lead` なし、PM が待っている | `p-hub` へ 1 通。文に「デザイン班」と `12` と `parallel.sh --lead design` | 正常系 |
| R15-11 | そのとき「子を始めて」は送らない | R15-10 | PM へのデザイン班の「子を始めて」の知らせは無い | 正常系 |
| R15-12 | 枠 0 なら促さない | `max_children_design: 0`、R15-10 の残り | 送らない | 境界値 |
| R15-13 | 知らせ済みの issue だけなら送り直さない | R15-10 を送ったあと、着手できる issue が #12 のまま | 2 通目は無い | 境界値 |
| R15-14 | 新しい issue が増えたら 1 回送る | R15-13 のあと #14(design) も着手できるようになった | `p-hub` へ 1 通。文に `14` | 正常系 |
| R15-15 | リーダーが一度動いていなくなったら数え直す | R15-13 のあと `_lead-design` に記録ができ、リーダーが止まった | 着手できる #12 について、もう 1 回 `p-hub` へ促す | 例外 |
| R15-16 | 開発班でリーダーありはリーダーへ | `p-dev-lead` がいる、dev の空き 3、着手できる issue あり | `p-dev-lead` へ。`p-hub` への開発班の空きの知らせは無い | 正常系 |

## R16 リーダーの行は、いるか、答えを待つもの・届いていないものがあるときだけ、決まった形で出る  (リスク 高)
Ubiquitous: リーダーがいるか、その題材に答えを待つもの・届いていないものがあるとき、そのタブに `{issue: null, topic: "_lead-<班>", title: "<班の名前>のリーダー", team: <班>, is_lead: true, group: null}` の行が出て、ほかの行は `is_lead: false` である

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R16-1 | リーダーがいれば出る | `p-design-lead` が動いている | 行 `topic:"_lead-design"`、`title:"デザイン班のリーダー"`、`team:"design"`、`is_lead:true`、`group:null`、`issue:null`。`session` がそのセッション | 正常系 |
| R16-2 | ほかの行は `is_lead:false` | R16-1 に #12 の行 | #12 の行の `is_lead` が `false` | 正常系 |
| R16-3 | いなくて何も無ければ出ない | `p-design-lead` がいない、`_lead-design` の記録は report だけ(届け済み) | `_lead-design` の行が無い | 境界値 |
| R16-4 | 届いていない tell があれば出る | いない、`_lead-design` に届いていない `tell` | 行が出て、`outbox` に宛先待ちの tell | 正常系 |
| R16-5 | 答えを待つものがあれば出る | いない、`_lead-design` に答えの無い `ask` | 行が出て、`waiting` に確認 | 正常系 |
| R16-6 | 班の見出しに数えない | リーダーの行だけのデザイン班 | タブの `groups` に `design` が無い(#39 の R5 のまま) | 境界値 |
| R16-7 | PM の行にも注意にも出さない | `p-design-lead` が本体のフォルダで動いている | hub の行の `session` が `p-hub` のまま。「本体のフォルダで別の名前のセッションが動いている」の注意に `p-design-lead` が出ない | 例外 |

## R17 `team` と `cross` の詰まりは、行の返事待ち・答える欄・Waiting に出さず、履歴に種類つきで残す  (リスク 中)
Ubiquitous: `scope` が `team` か `cross` の詰まりは、行の `waiting`・答える欄・`Waiting` の状態に出さず、履歴に種類を添えて残り、`user` と種類なしは今どおり出る

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R17-1 | `team` は返事待ちに出ない | #12 に `scope:"team"` の stuck | `waiting` に詰まりが無い。答える欄に出ない。状態が `Waiting` でない | 正常系 |
| R17-2 | `cross` も出ない | `scope:"cross"` | R17-1 と同じ | 正常系 |
| R17-3 | 履歴に種類つきで残る | R17-1 | 行の履歴にその詰まりがあり、`team` の種類が分かる | 正常系 |
| R17-4 | `user` は出る | `scope:"user"` | `waiting` に詰まりが 1 件 | 正常系 |
| R17-5 | 種類なしは今どおり出る | `scope` なし | `waiting` に詰まりが 1 件(今と同じ) | 例外 |

## R18 文面: 班員に `--kind`、リーダーに起動・点検・マージの依頼・tell・直接聞くことが入る  (リスク 中)
Ubiquitous: `teams/instructions.sh <班> member` は `flow stuck` の `--kind` と 3 種類を含み、`<班> lead` は班員の起動・詰まりの種類ごとの扱い・`check-pr.sh` と `flow report --check`・承認 → PR → CI → `flow merge-request`・`flow tell`・班員への返事は SendMessage・ユーザーの判断は `flow ask --topic` で直接聞くことを含む。開発班の agent 定義ありの短い指示にも `--kind` が入る

| ID | 振る舞い | 入力 | 期待結果(5 班それぞれ) | 分類 |
|---|---|---|---|---|
| R18-1 | 班員に `--kind` | `<班> member` | `--kind` と `user`・`team`・`cross` を含む | 正常系 |
| R18-2 | リーダーに点検 | `<班> lead` | `check-pr.sh` と `flow report --check` を含む | 正常系 |
| R18-3 | リーダーにマージの依頼 | `<班> lead` | `flow merge-request` を含み、自分でマージしないことが書いてある | 正常系 |
| R18-4 | リーダーに tell と SendMessage | `<班> lead` | `flow tell` と `SendMessage` を含む | 正常系 |
| R18-5 | ユーザーの判断は直接聞く | `<班> lead` | `flow ask` と `--topic` を含む | 正常系 |
| R18-6 | 詰まりの種類ごとの扱い | `<班> lead` | `team`・`cross`・`user` のそれぞれの扱いが書いてある | 正常系 |
| R18-7 | 短い指示にも `--kind` | `--dry-run 13-api`(dev、agent 定義あり) | 「渡す指示」に `--kind` を含む | 正常系 |
