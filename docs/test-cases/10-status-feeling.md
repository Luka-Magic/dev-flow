# #10 セッションの status(ok / stuck と気分)を記録し、board の行に feeling として出す 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#10 / 仕様: `docs/specs/10-status-feeling.md`
- seam: 書く側 `flow.main(argv, cwd, env)` と記録のファイル `<BOARD_ROOT>/records/<project>/<topic>.jsonl` に足された 1 件 / 読む側 `compose.build_row` の `feeling` / 子への指示 `parallel.sh --dry-run` の印字
- 作成: 2026-12-22(hub)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

## R1 セッションは `flow status` で状態・気分・一言を 1 件の記録として残せる  (リスク 中)
When `flow status <ok|stuck>` が正しい引数で呼ばれると、flow は題材の記録に `kind: "status"` の 1 件を足し、終了コード 0 を返す

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R1-1 | 状態・気分・一言を全部付けて記録できる | `flow status ok --mood good --note "テスト通った"` | 終了 0。記録の最後の 1 件が `{"kind":"status","state":"ok","mood":"good","note":"テスト通った"}` に `ts` が付いたもの | 正常系 |
| R1-2 | 状態だけで記録でき、気分と一言は null になる | `flow status stuck` | 終了 0。最後の 1 件が `state:"stuck"`, `mood:null`, `note:null`(キーは存在し値が null) | 正常系 |
| R1-3 | 気分は 3 語のどれでも記録できる | `--mood unsure` / `--mood tired` をそれぞれ `ok` に付ける | どちらも終了 0。`mood` がそれぞれ `"unsure"` / `"tired"` | 正常系 |
| R1-4 | 一言は改行・制御文字を空白にし、空白を 1 つにまとめて記録する | `--note $'あと\n  少し\x1b で'` | `note` が `"あと 少し で"` | 境界値 |
| R1-5 | 空白だけの一言は一言なしとして記録する | `flow status ok --note "   "` | 終了 0。`note:null` | 境界値 |
| R1-6 | 題材とプロジェクトは他のサブコマンドと同じ決め方で、`BOARD_BY` があれば `by` が付く | `--project p --topic 10` と env `BOARD_BY=board-x` で `flow status ok` | `records/p/10.jsonl` の最後の 1 件に `state:"ok"` と `by:"board-x"` がある | 正常系 |

## R2 正しくない `flow status` は断り、何も記録しない  (リスク 中)
If 状態・気分・一言のどれかが決まりの外なら、then flow は終了コード 2 を返し、記録のファイルを変えない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R2-1 | 知らない状態は断る | `flow status fine` | 終了 2。記録のファイルの行数が呼ぶ前と同じ | 異常系 |
| R2-2 | 状態を省くと断る | `flow status --mood good` | 終了 2。記録が増えない | 異常系 |
| R2-3 | 3 語以外の気分は断る | `flow status ok --mood happy` | 終了 2。記録が増えない | 異常系 |
| R2-4 | 60 字ちょうどの一言は通る | まとめたあと 60 字の `--note`(例: `"あ"*60`) | 終了 0。`note` が 60 字のまま | 境界値 |
| R2-5 | 61 字の一言は断る | まとめたあと 61 字の `--note`(`"あ"*61`) | 終了 2。記録が増えない | 境界値 |
| R2-6 | まとめる前は 61 字を超えても、まとめて 60 字以内なら通る | `"あ"*30 + "     " + "あ"*29`(まとめると 60 字) | 終了 0。`note` が 60 字 | 境界値 |

## R3 board の行の `feeling` は、その題材のいちばん新しい正しい status 記録から作る  (リスク 高)
When `compose.build_row` が行を作ると、board は新しい方から見て最初の、`state` が ok か stuck の status 記録を `feeling` に出し、無ければ `null` を出す

| ID | 振る舞い | 入力(題材の記録) | 期待結果(`row["feeling"]`) | 分類 |
|---|---|---|---|---|
| R3-1 | status 記録が無い題材の feeling は null | `step`・`report` の記録だけ | `null`(キー `feeling` は存在する) | 正常系 |
| R3-2 | いちばん新しい status が出る | 古い順に `{state:ok,mood:good}` → `{state:stuck,mood:tired,note:"CI が赤"}` | `state:"stuck"`, `mood:"tired"`, `note:"CI が赤"` | 正常系 |
| R3-3 | 壊れた status 記録は飛ばし、その前の正しいものを使う | 古い順に `{state:ok,mood:unsure}` → `{state:"busy"}` → `{kind:status, state 無し}` | `state:"ok"`, `mood:"unsure"` | 異常系 |
| R3-4 | 正しい status が 1 件も無ければ null | `{state:"busy"}` の status 記録 1 件だけ | `null` | 異常系 |
| R3-5 | `kind` が status でない記録の `state` は使わない | `{kind:"report", state:"ok"}` だけ | `null` | 異常系 |

## R4 `feeling` の各欄は、記録が壊れていても決まった形に直して出す  (リスク 中)
While 選んだ status 記録の気分・一言・時刻が決まりの外であるとき、board はその欄だけを null か決まった形にして、feeling 自体は出す

| ID | 振る舞い | 入力(選ばれる status 記録) | 期待結果(`feeling`) | 分類 |
|---|---|---|---|---|
| R4-1 | 3 語以外の気分は null にする | `{state:ok, mood:"happy"}` | `state:"ok"`, `mood:null` | 異常系 |
| R4-2 | 文字列でない一言は null にする | `{state:ok, note:123}` | `note:null` | 異常系 |
| R4-3 | 長い・改行入りの一言はまとめて 60 字で切る | `note` = `"い\n" + "あ"*70` | `note` が `"い " + "あ"*58`(計 60 字) | 境界値 |
| R4-4 | 時刻は UTC の ISO 8601 にする | TZ=Asia/Tokyo で `ts:"2026-12-22T09:00:00"` | `ts:"2026-12-22T00:00:00+00:00"`(同じ記録から `flow say` の行の `at` を作った値と一致) | 正常系 |
| R4-5 | 読めない時刻は null にし、feeling は出す | `ts:"きのう"` の `{state:stuck}` | `state:"stuck"`, `ts:null` | 異常系 |

## R5 feeling は次の `flow status` まで残り、段階・完了・`flow stuck` で変わらない  (リスク 中)
When status 記録のあとに `step`・`stuck` などの他の記録が足されても、board の feeling はその status 記録のまま変わらない

| ID | 振る舞い | 入力(題材の記録、古い順) | 期待結果(`feeling`) | 分類 |
|---|---|---|---|---|
| R5-1 | 段階が変わっても feeling は残る | `status ok/good` → `step 実装` → `step レビュー` | `state:"ok"`, `mood:"good"` | 正常系 |
| R5-2 | 完了になっても feeling は消えない | `status ok/tired` → `step 完了`(行の `status` が `done`) | `state:"ok"`, `mood:"tired"`(null ではない) | 境界値 |
| R5-3 | `flow stuck` は feeling を stuck にしない | `status ok/good` → `flow stuck "権限が要る"` の記録 | `state:"ok"`, `mood:"good"` | 例外 |
| R5-4 | `flow stuck` だけの題材の feeling は null | `flow stuck "…"` の記録だけ | `null` | 例外 |

## R6 子は返答のたびに `flow status` を付けるよう指示される  (リスク 低)
Ubiquitous: `parallel.sh` が子に渡す共通の指示には、性格の有無によらず `flow status` を付ける決まりが入っている

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R6-1 | 性格なしの子への指示に `flow status` の決まりが入る | 性格の設定なしで `parallel.sh --dry-run <N>-<slug>` | 印字された「渡す指示」に `flow status` と `ok`・`stuck` と `--mood` が含まれる | 正常系 |
| R6-2 | 性格ありの子への指示にも同じ決まりが入る | 性格の設定ありで `parallel.sh --dry-run <N>-<slug>` | R6-1 と同じ文字列が含まれる | 正常系 |
| R6-3 | dev-flow のスキルと board の README にも載る | `dev-flow/SKILL.md` と `board/README.md` を読む | どちらにも `flow status` の行がある | 正常系 |
