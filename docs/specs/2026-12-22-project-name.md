# 並列運用で board のプロジェクト名を揃える(#40)(仕様)

2026-12-22。計画の質問票 `dev-flow-40-slots-name`(ラウンド 1)で決めた内容を、言葉でまとめたもの。UI の深さは `ui:none`。

## 目的

board はプロジェクトを名前(例 `dev-flow-board`)で扱う。`parallel.sh` は名前をリポジトリのフォルダ名(例 `dev-flow`)で決めている。
2 つが違うリポジトリでは、次の 3 か所がずれる。

1. **子の数**: board は `<BOARD_ROOT>/settings/dev-flow-board.json` に書き、`parallel.sh` は `settings/dev-flow.json` を読む。board で 5 にしても、`parallel.sh --max` は `PARALLEL_MAX` のままになる。
2. **子の flow の記録**: 子の `flow` は `BOARD_PROJECT` が無いとフォルダ名で記録する。board の行と別の行に分かれる。
3. **質問票の project**: 子が `project` を書かないと、grill-visual は topic からフォルダ名を推定する。board の行に返事待ちが付かない。

プロジェクト名をラッパーの 1 行(`PARALLEL_PROJECT`)で決め、board と `parallel.sh` の両方がそこから取るようにする。

## 用語

- **プロジェクト名**: board がプロジェクトを呼ぶ名前。設定ファイル名・記録のフォルダ名・質問票の `project` に使う。英数字と `-` `_` だけ(1〜80 字。board の `records.KEY_RE`)。
- **ラッパー**: `~/bin/<名前>-parallel.sh`。`PARALLEL_*` を export して `parallel.sh` を動かす薄いスクリプト。

## 振る舞い

### parallel.sh

- プロジェクト名は `PARALLEL_PROJECT`。空か未設定なら、今までどおり `PARALLEL_ROOT` のフォルダ名。
- `PARALLEL_PROJECT` に使えない文字があるか長すぎるときは、何もせずにエラーで止める(終了コード 1、標準エラーに理由)。`--max` `--status` `--dry-run` も同じ。フォルダ名に戻して続けることはしない。
  - フォルダ名を使うとき(`PARALLEL_PROJECT` が無いとき)は検査しない。今までの動きを変えないため。
- プロジェクト名を 3 か所で使う。
  1. 子の数の設定: `<BOARD_ROOT>/settings/<プロジェクト名>.json` の `max_children`(`PARALLEL_MAX` より優先。今までどおり)。
  2. 子を起動するとき、環境変数 `BOARD_PROJECT=<プロジェクト名>` を渡す(`PARALLEL_ROLE` などと同じ行)。起動する側の環境に `BOARD_PROJECT` があっても、プロジェクト名で上書きする。
  3. 子への指示(`prompt_for` と、agent 定義があるときの `kickoff_for` の両方)に、「質問票の JSON には `"project": "<プロジェクト名>"` を書く」を 1 行足す。
- tmux のセッション名(`PARALLEL_SESSION`)とは別のもの。`PARALLEL_SESSION` の既定は今までどおりフォルダ名。

### board

- ラッパーの `export PARALLEL_PROJECT=...` を読み、プロジェクトの名前に使う。無ければ今までどおり `PARALLEL_ROOT` のフォルダ名。
  - 値の読み方はほかの `PARALLEL_*` と同じ(引用符を外す、`${VAR:-既定}` は既定を使う、`$` が残る値は読まない)。
  - 名前が使えない文字を含むときは、今のフォルダ名と同じく、そのラッパーのプロジェクトを出さない。
- 設定ファイル(`config.json`)の `projects` は今までどおり優先する。設定の名前とラッパーの名前が同じフォルダを指すときは、設定の名前に寄せる(今の動き)。
- `PARALLEL_PROJECT` はプロジェクトの項目(`path` `hub` など)には入れない。名前としてだけ使う。

### ラッパー

- `~/bin/dev-flow-board-parallel.sh` に `export PARALLEL_PROJECT="dev-flow-board"` を足す。今の `parallel.sh` は知らない変数を無視するので、マージ前に足しても動きは変わらない(この作業の中で足す)。
- ほかのラッパーは、フォルダ名とプロジェクト名が同じなので足さない。

### 説明

- `parallel.sh` の冒頭の説明、`dev-flow/parallel/README.md`、`board/README.md`(「プロジェクト名は repo のフォルダ名と同じ」)を、この読み方に合わせて直す。

## seam

テストは次の 2 つを叩く。

1. `parallel.sh` の CLI: `--max`(数とその出所の 1 行)と `--dry-run <名前>`(起動行と渡す指示を出す)。環境変数で `PARALLEL_ROOT` `PARALLEL_PROJECT` `BOARD_ROOT` などを与える。既存の `board/tests/test_parallel_max.py` `test_parallel_persona.py` と同じ形。
2. `board/config.py` の `discover_projects(config, home)`: 一時フォルダに置いたラッパーから名前を読む。既存の `board/tests/test_config.py` と同じ形。

## 範囲の外

- hub の `flow` の記録先(hub は `parallel.sh` で起動しない)。
- grill-visual が `BOARD_PROJECT` を `project` の既定に使うこと(別のリポジトリ。今回は子への指示で揃える)。
- 誤った名前で書かれた既存の記録の移し替え(hub が済ませた)。
