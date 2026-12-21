# #34 hub をいつも tmux の決まった窓で、決まった設定で起動する 受け入れテストケース(凍結)

- チケット: Luka-Magic/dev-flow#34 / 仕様: `docs/specs/2026-12-22-hub-tmux.md`
- seam: `hub-session.py` の `plan()`(tmux の様子・設定フォルダの一覧・端末かどうかを引数で受け、コマンド列・説明・終了コードを返す)/ board の `compose.compose()` の hub の行の `note` / `start.hub_plan` と `TmuxLauncher.start_hub` が組む tmux のコマンド
- 作成: 2026-12-22(hub)

> **このファイルは実装フェーズで編集しない。** 変更が必要になったら実装を止めて `flow stuck` で知らせ、
> 書き手(hub)が直すのを待つ。skip・削除・アサーションの弱体化は「完了」ではなく「失敗」。

例の共通の前提: hub の名前 `dev-flow-board-hub`、作業フォルダ `/w/dev-flow`、プロジェクトの tmux セッション `dev-flow-board`、今の設定フォルダ `~/.claude-pixel-agents`。

## R1 同じ名前の hub がどれかの設定フォルダで動いていれば、新しく起動しない  (リスク 高)
When 同じ名前の hub が今の設定フォルダ・`~/.claude`・`~/.claude-*` のどれかで動いていると、hub-session は新しい claude を起動しない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R1-1 | 端末から叩くと、動いている hub の窓へ移るだけ | 今の設定フォルダで動いている(tmux の場所 `dev-flow-board:hub`)、端末あり | コマンド列に `claude` の起動が無く、その窓へ移る tmux のコマンド(`switch-client` か `attach-session`)だけがある | 正常系 |
| R1-2 | 端末でなければ、場所を言って止める | R1-1 と同じで端末なし | 終了コード 3。説明に `dev-flow-board:hub` が入る。`claude` の起動が無い | 正常系 |
| R1-3 | 別の設定フォルダで動いていれば、その設定フォルダも言う | `~/.claude` でだけ動いている、端末なし | 終了コード 3。説明に `~/.claude`(または展開したパス)が入る。`claude` の起動が無い | 異常系 |
| R1-4 | `--new` でも、動いている hub があれば起動しない | 今の設定フォルダで動いている、`--new`、端末なし | 終了コード 3。`claude` の起動が無い | 例外 |

## R2 会話が別の設定フォルダにだけあるときは、黙って新しく始めず止める  (リスク 高)
If `--new` が無く、今の設定フォルダに同じ名前の会話が無く、別の設定フォルダにだけあるなら、then hub-session は起動せず終了コード 5 で付けるべき `CLAUDE_CONFIG_DIR` を示す

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R2-1 | 別のフォルダにだけ会話があれば止めて、付ける設定を示す | 会話は `~/.claude` にだけある(動いていない)、`--new` なし | 終了コード 5。説明に `CLAUDE_CONFIG_DIR=` と `~/.claude` のパスが入る。`claude` の起動も tmux の窓作りも無い | 異常系 |
| R2-2 | 別のフォルダが複数なら、会話が一番新しいものを示す | 会話が `~/.claude`(古い)と `~/.claude-b`(新しい)にある | 終了コード 5。示すのは `~/.claude-b`。`~/.claude` を `CLAUDE_CONFIG_DIR=` として示さない | 境界値 |
| R2-3 | `--new` なら新しく始める | R2-1 と同じで `--new` | 終了コードは 5 でない。`claude --name dev-flow-board-hub` を起動する | 正常系 |
| R2-4 | 今の設定フォルダにも会話があれば、そちらを続ける | 今のフォルダ(ID `aaa`)と `~/.claude`(より新しい)の両方にある | 終了コードは 5 でない。`claude --resume aaa` を起動する | 境界値 |
| R2-5 | どこにも会話が無ければ新しく始める | どの設定フォルダにも会話なし、`--new` なし | `claude --name dev-flow-board-hub` を起動する | 正常系 |

## R3 窓 hub の中で叩かれたら、その場で起動する  (リスク 中)
When 今いるのがプロジェクトの tmux セッションの、名前が `hub` の窓なら、hub-session は新しい窓を作らずその場で claude を起動する

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R3-1 | 窓 hub ではその場で続きから起動する | 今いる場所 `dev-flow-board` / 窓 `hub`、今のフォルダに会話 `aaa` | コマンド列に `tmux new-session` / `new-window` / `respawn-window` が無く、その場の起動が `claude --resume aaa` | 正常系 |
| R3-2 | 同じセッションの別の窓はその場で起動しない | 今いる場所 `dev-flow-board` / 窓 `10` | その場の起動ではなく、窓 hub で起動するコマンド列になる(R4 のどれか) | 境界値 |
| R3-3 | 別のセッションの `hub` という窓もその場で起動しない | 今いる場所 `pixel-agents` / 窓 `hub` | 窓 `dev-flow-board:hub` で起動するコマンド列になる | 境界値 |

## R4 窓 hub の外で叩かれたら、窓 hub を用意してそこで起動する  (リスク 高)
When 窓 hub の外で叩かれると、hub-session はプロジェクトの tmux セッションの窓 hub を作るか空の窓 hub で起動し直し、別のものが動く窓 hub は壊さず止める

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R4-1 | セッションが無ければ作る | tmux の外、セッション `dev-flow-board` なし | `tmux new-session -d -s dev-flow-board -n hub …` があり、その中で claude を起動する | 正常系 |
| R4-2 | セッションはあって窓 hub が無ければ窓を作る | セッションあり、窓 `hub` なし | `tmux new-window -d -t =dev-flow-board: -n hub …` がある | 正常系 |
| R4-3 | 窓 hub がシェルだけなら起動し直す | 窓 hub のペインが `bash` と `zsh` だけ | `tmux respawn-window -k` が `dev-flow-board:hub` に向けてある | 正常系 |
| R4-4 | 窓 hub で別のものが動いていれば止める | 窓 hub のペインの 1 つが `node`(もう 1 つは `bash`) | 終了コード 4。説明に窓の場所 `dev-flow-board:hub` と `node` が入る。new-session / new-window / respawn-window / claude の起動が無い | 異常系 |
| R4-5 | 作業フォルダと環境変数を明示して渡す | 今の環境に `CLAUDE_CONFIG_DIR=/c`、`PARALLEL_ROOT=/w/dev-flow`、`PARALLEL_SESSION=dev-flow-board`、`FOO=1`。窓を作る場合 | tmux のコマンドに `-c /w/dev-flow`、`-e CLAUDE_CONFIG_DIR=/c`、`-e PARALLEL_ROOT=/w/dev-flow`、`-e PARALLEL_SESSION=dev-flow-board` があり、`FOO` は渡さない | 正常系 |
| R4-6 | 無い変数は渡さない | 今の環境に `CLAUDE_HOME` が無い | tmux のコマンドに `CLAUDE_HOME=` を含む `-e` が無い | 境界値 |
| R4-7 | claude への引数はそのまま渡る | 引数に `--model opus` | 窓 hub で起動する claude のコマンドに `--model opus` が入る | 正常系 |

## R5 起動したあと、端末からなら画面を窓 hub へ移し、そうでなければ場所を言って終わる  (リスク 中)
When 窓 hub で起動すると、hub-session は端末から叩かれていて移すのを止められていなければ画面を移し、それ以外は場所を言って終了コード 0 で終わる

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R5-1 | tmux の中の端末からなら `switch-client` で移る | 別の窓から、端末あり | 起動のあとに `tmux switch-client` が `dev-flow-board:hub` に向けてある | 正常系 |
| R5-2 | tmux の外の端末からなら `attach-session` で移る | tmux の外、端末あり | 起動のあとに `tmux attach-session` が `dev-flow-board` に向けてある | 正常系 |
| R5-3 | 端末でなければ移らず、場所を言って 0 で終わる | 端末なし | 終了コード 0。説明に `dev-flow-board:hub` が入る。switch-client / attach-session が無い | 正常系 |
| R5-4 | `--no-attach` なら移らない | 端末あり、`--no-attach` | 終了コード 0。switch-client / attach-session が無い | 例外 |
| R5-5 | `HUB_SESSION_NO_ATTACH=1` なら移らない | 端末あり、環境に `HUB_SESSION_NO_ATTACH=1` | 終了コード 0。switch-client / attach-session が無い | 例外 |

## R6 プロジェクトの tmux セッションの名前は、環境 → 起動スクリプト → 作業フォルダの名前の順に決まる  (リスク 中)
Ubiquitous: hub-session はセッション名を `PARALLEL_SESSION`、作業フォルダと `PARALLEL_ROOT` が同じ `~/bin/*-parallel.sh` の `PARALLEL_SESSION`、作業フォルダの名前の順に決める

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R6-1 | 環境変数が一番強い | `PARALLEL_SESSION=x`、合う `*-parallel.sh` は `PARALLEL_SESSION=y` | セッション `x` | 正常系 |
| R6-2 | 環境変数が無ければ、作業フォルダが合う起動スクリプトの値を使う | `~/bin/a-parallel.sh` に `export PARALLEL_ROOT=$HOME/w/dev-flow` と `export PARALLEL_SESSION=dev-flow-board`、作業フォルダ `$HOME/w/dev-flow` | セッション `dev-flow-board`(`$HOME` を展開して一致とみなす) | 正常系 |
| R6-3 | 作業フォルダが違う起動スクリプトは使わない | `~/bin/b-parallel.sh` の `PARALLEL_ROOT` が `$HOME/other`、合うものは無い | セッション `dev-flow`(作業フォルダの名前) | 異常系 |
| R6-4 | 何も無ければ作業フォルダの名前 | 環境変数なし、`~/bin/*-parallel.sh` なし | セッション `dev-flow` | 境界値 |

## R7 `--dry-run` は何も実行しない  (リスク 低)
When `--dry-run` で叩かれると、hub-session は実行する tmux と claude のコマンドを印字するだけで、tmux にも claude にも触れない

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R7-1 | コマンドを出すだけで実行しない | tmux の外、セッションなし、`--dry-run` | 印字に `tmux new-session` と `claude` が入る。tmux のセッションは作られず、claude も起動しない | 正常系 |

## R8 board は、tmux の外で動く hub に開き直し方を出す  (リスク 中)
If hub が動いていて、そのセッションに tmux の場所が無いなら、then board の hub の行の `note` は tmux の外で動いていることと開き直す起動スクリプトを示す。同じ名前の hub が 2 つ動いているときは今までの注記を出す

| ID | 振る舞い | 入力 | 期待結果(hub の行の `note`) | 分類 |
|---|---|---|---|---|
| R8-1 | tmux の外の hub に開き直し方を出す | hub が 1 つ動いていて `tmux: null`、設定 `hub_command: ["~/bin/dev-flow-board-hub.sh", "--model", "opus"]` | 「hub が tmux の外で動いています(縮める・言葉を打つが使えません)。その端末で /exit し、`~/bin/dev-flow-board-hub.sh --model opus` で開き直すと tmux の窓 hub で開きます」 | 正常系 |
| R8-2 | 起動スクリプトが設定に無ければ `~/bin/<repo>-hub.sh` を出す | R8-1 で `hub_command` / `hub_script` なし、repo `Luka-Magic/dev-flow` | 注記に `~/bin/dev-flow-hub.sh` が入る | 境界値 |
| R8-3 | tmux の中の hub には出さない | hub が 1 つ動いていて `tmux` の場所あり | 注記に「tmux の外」が入らない | 正常系 |
| R8-4 | 2 つ動いているときは今までの注記が勝つ | 同じ名前の hub が 2 つ動いていて、片方が `tmux: null` | 今までの「2 つ動いている」注記で、「tmux の外」が入らない | 例外 |

## R9 board の「hub を始める」は、窓 hub であると分かる形で起動スクリプトを動かす  (リスク 中)
When board が hub を始めると、tmux の窓 `hub` を作るコマンドに `-e PARALLEL_SESSION=<board が使うセッション名>` が入る

| ID | 振る舞い | 入力 | 期待結果 | 分類 |
|---|---|---|---|---|
| R9-1 | セッションがあるとき窓 hub を作り、セッション名を渡す | セッション `dev-flow-board` あり | `tmux new-window -d -t =dev-flow-board: -n hub` を含み、`-e PARALLEL_SESSION=dev-flow-board` がある | 正常系 |
| R9-2 | セッションが無いときもセッション名を渡す | セッションなし | `tmux new-session -d -s dev-flow-board -n hub` を含み、`-e PARALLEL_SESSION=dev-flow-board` がある | 正常系 |
| R9-3 | 渡したセッション名と窓名なら、hub-session はその場で起動する | R9-1 で渡る環境(`PARALLEL_SESSION=dev-flow-board`)で、窓 `dev-flow-board:hub` から `plan()` | R3-1 と同じく、窓を作らずその場で起動する | 正常系 |
