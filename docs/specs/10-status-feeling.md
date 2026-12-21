# セッションの status(ok / stuck と気分)を flow で記録し、board の行に feeling として出す(仕様)

2026-12-22。issue #10。計画の質問票 `dev-flow-10-status-feeling`(ラウンド 1)で決めた内容をまとめたもの。
UI の深さは `ui:none`(board の画面は変えない。`GET /api/board` の行に足すだけ)。

## 目的

子セッションが返答のたびに「いまの調子」(順調か詰まっているか、と気分)を記録し、board の行に出す。
pixel-agents がこれを読み、部屋で「!」や表情に出す(pixel-agents #4、spec: `docs/specs/4-status.md`)。

working / waiting / idle の判定(セッションの状態)は変えない。既存の `flow stuck`(board で返事ができる「詰まった」)もそのまま残す。

## 用語

- **status 記録**: `flow status` が題材の記録に足す 1 件。
- **feeling**: board の行に足す欄。その題材の status 記録のうち、いちばん新しい正しいものから作る。
  行の `status`(active / done / todo)とは別物(名前がぶつかるため別名にした)。
- **気分(mood)**: 表情に一意に割り当てるための 3 語。`good`(順調)/ `unsure`(自信がない)/ `tired`(疲れた)。

## コマンド

```
flow status <ok|stuck> [--mood good|unsure|tired] [--note "<一言>"]
```

- 状態(`ok` / `stuck`)は必須。それ以外の値は断る(終了コード 2、記録しない)。
- `--mood` は省ける。3 語以外は断る。
- `--note` は省ける。`flow say` と同じく、制御文字を空白に替えて空白を 1 つにまとめてから数え、**60 字まで**。超えたら断る。空白だけなら無しと同じ。
- プロジェクトと題材の決め方、`--project` / `--topic` / `--issue`、`BOARD_BY` の添え方は、ほかの `flow` のサブコマンドと同じ。

記録の形(`ts` は `records.append` が付ける):

```json
{"ts": "...", "kind": "status", "state": "ok" | "stuck", "mood": "good" | "unsure" | "tired" | null, "note": "<一言>" | null}
```

## board の行

`GET /api/board` の各行に `feeling` を足す。

```json
"feeling": {"state": "ok" | "stuck", "mood": "good" | "unsure" | "tired" | null, "note": "<一言>" | null, "ts": "<ISO 8601>"}
```

- その題材の記録を新しい方から見て、最初の **正しい** status 記録から作る。無ければ `null`。
- 正しい記録 = `state` が `ok` か `stuck`。形の壊れた記録(`state` がほかの値・無い)は飛ばし、その前の正しい記録を使う。
- `mood` が 3 語以外なら `null`。`note` は文字列でなければ `null`、文字列なら書くときと同じ形にまとめて 60 字で切る。
- `ts` は記録の時刻を ISO 8601(UTC)に直したもの(`flow say` の行の `at` と同じ直し方)。読めなければ `null`。
- feeling は次の `flow status` まで残す。段階が変わっても、完了になっても消さない。
- `flow stuck` は feeling に影響しない(pixel-agents が別に、答えていない `flow stuck` も stuck として扱う)。

## 子への指示

「返答のたびに(少なくとも段階の変わり目と詰まったとき)`flow status` を付ける」を、全プロジェクトの子に出す。

- `dev-flow/SKILL.md` の手順の前置き(`flow step` などの記録の段落)に足す。
- `dev-flow/parallel/parallel.sh` が子に渡す共通の指示(性格の有無によらず出る部分。`prompt_for` と `kickoff_for` の flow の決まりの並び)に足す。
- README(`board/README.md` の `flow` の一覧)にも 1 行足す。

## seam

- 書く側: `flow.main(argv, cwd, env)`(`flow status …`)。記録のファイル(`<BOARD_ROOT>/records/<project>/<topic>.jsonl`)に足された 1 件を見る。
- 読む側: `compose.build_row`(`GET /api/board` の行そのもの)の `feeling`。
- 子への指示: `parallel.sh --dry-run` が印字する「渡す指示」。

## しないこと

- board の画面(board.html)には出さない。
- working / waiting / idle の判定、`flow stuck`、`flow say` の決まりは変えない。
