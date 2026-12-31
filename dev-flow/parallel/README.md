# 並列運用

複数の issue を同時に進めるための運用である。issue ごとに git worktree と tmux の窓を 1 つずつ作り、それぞれで子セッションを動かす。統合は 1 つの hub セッションが受け持つ。birdlog で 2026-09-22 に確立した。

1 本ずつ進めるときは、この文書を読まなくてよい。

## 用語

- **hub セッション(PM)**: リポジトリ本体(main)で動く 1 つのセッション。名前は `<repo>-hub`(例: `myapp-hub`)。issue を立てる・マージする・班をまたぐ裁定を持つ。リーダーのいない班では、子の報告先にもなる。
- **リーダー**: 班ごとの hub。本体で動き、名前は PM の名前から末尾の `-hub` を取って `-<班>-lead` を付けたもの(例 `myapp-design-lead`)。tmux の窓は `<班>-lead`。起こすかは班ごとに自由で、いないプロジェクトの開発班は今までどおりに動く。
- **班員**: 班の子セッション。
- **子セッション**: issue ごとの worktree で動くセッション。1 つの issue を計画から PR 案まで進める。
- **worktree**: `<repo>/.claude/worktrees/<番号>-<slug>` に作る作業ツリー。`.gitignore` と `.dockerignore` で除外してある。置き場所は `PARALLEL_WORKTREE_DIR` で変えられる。
- **PR 案**: 子が記録する、PR のタイトル・本文の全文・変更ファイル・テスト結果・UI の深さ。UI の深さが `ui:detail` か `ui:full` なら、ui-check の質問票の URL も含める。
- **枠**: 同時に動かせる子の数。ユーザーが board の hub の枠で決めた数(`~/.agent/devflow/settings/<プロジェクト名>.json` の `max_children_dev`。プロジェクト名は `PARALLEL_PROJECT`、無ければ repo のフォルダ名。古い `max_children` も開発班の数として読む)があればそれ、無ければ `PARALLEL_MAX`(既定 5)。班ごとの枠は `max_children_<班>`(決めていない班は 2)。`parallel.sh --max [--team <班>]` で今の数と出所を確かめられる。
- **班**: 子の種類(`dev` 開発班 / `design` デザイン班 / `research` 調査班 / `test` テスト班 / `docs` 文書班)。起動のたびに `parallel.sh` が決め、作業ツリーで `flow team <班>` を実行して記録する。子の起動行には `PARALLEL_TEAM="<班>"` が載る。窓の名前は、開発班は `<番号>`、ほかの班は `<班>-<番号>`(雑務は `<班>-<名前の最初の - まで>`)。動いている子の班は窓の名前で見分け、枠は班ごとに見る(1 つの班でも超えれば何も起動しない)。
- **停滞★**: 入力待ちが一定時間(既定 10 分)続いた窓に付く印。

## 役割の分担

**hub セッション**

- 持ち物: main、マージ、ボード、issue と PR の書き込み(UI の深さのラベルを含む)、子のテストケース(ルールと例)の作成と凍結、本番アプリ、worktree の作成と片付け、rebase の指示、衝突の裁定。PR を作るのは hub である。
- 起動: `~/bin/<repo>-hub.sh`。次回からもこれで開く。
- モデル: 何でもよい。
- 要件: `docs/requirements/` に今の要件を保ち、issue を立てるときと、PR 案・issue 案が出たときに照らす。手順は [requirements.md](requirements.md)。
- 動き方: 受け身で、報告を受けて動く。返事が要らない報告には返さない。セッションの消費を抑えるためである。

**リーダー**(起こした班だけ)

- 持ち物: 自分の班の子の起動と返事、テストケース(開発班)、PR 案の点検、PR の作成、マージの依頼(`flow merge-request`)。issue の起票とマージはしない。
- 受けるもの: 班の子のテストケースの依頼・PR 案の知らせと承認・詰まり、班の空きの知らせと子の数の変更、PM からの `flow tell`。
- ユーザーの判断が要るものは、PM を通さず `flow ask "<質問>" --topic <番号>` で直接聞く。

**子セッション**

- 持ち物: 自分の worktree、ブランチ、ポート、作業用ライブラリだけ。
- 起動: PM か班のリーダーが `~/bin/<repo>-parallel.sh` で起動する。
- 軽い起動: 子は MCP を読まず(`--strict-mcp-config`)、要らないプラグインを切り(`child-settings.json`)、Artifact 系と Workflow のツールを外して起動する。毎回の読み直しが約 1 万トークン減る(2026-12-09 の実測で 47k → 36k)。子に MCP が要る題材だけ `PARALLEL_LEAN=0` にする。
- 起動の追加指示(`PARALLEL_EXTRA`)に深さを書かない。UI の深さは issue のラベル(`ui:none` / `ui:detail` / `ui:full`)で渡る。ラベルが無い issue だけ、子が計画の grill で聞く
- モデル: Opus 5 で動かす(`--model opus[1m]`)。計画・質問票・レビューは Opus で、実装(手順 7)だけは Sonnet のサブエージェントに任せる。
- 動き方: dev-flow の手順どおりに進める。計画(UI の深さはラベルから読む)、spec、テストケースを報告先に頼む(`flow test-request`)、ui-check(ラベルが `ui:detail` か `ui:full` なら)、実装前の説明、red → green、reviewer、push、PR 案を記録する(`flow pr-draft`)。そのあと CI が green になるまで待つ。

## 手順

### 1. hub を開く

```bash
~/bin/<repo>-hub.sh          # 同じ名前の hub があれば開き直す
~/bin/<repo>-hub.sh --new    # 文脈が大きくなりすぎたときだけ、新しく始める
```

hub は名前で 1 つに決める。名前はラッパーの `PARALLEL_HUB`(決まりは `<repo>-hub`)で、`.claude/project-init.json` の `parallel.hub` も同じにする。board の配達係が、この名前へ承認や子の知らせを届けるためである。

ラッパーは最後に `parallel/hub-session.py "$PARALLEL_HUB" <claude の引数>` を exec する。

上から順に判定する。

- その名前の hub が、今の設定フォルダ・`~/.claude`・`~/.claude-*` のどれかで動いていれば、新しくは起動しない(2 つあると配達の宛先が決まらない)。端末から叩いたときはその窓へ移り(tmux の中なら `switch-client`、外なら `attach-session`)、そうでなければ場所(別の設定フォルダならそれも)を言って止める(終了コード 3)。
- `--new` が無く、今の設定フォルダに同じ名前の会話が無く、別の設定フォルダにだけあるときは、起動せずに付けるべき `CLAUDE_CONFIG_DIR=<フォルダ>` を示して止める(終了コード 5。複数なら会話が一番新しいもの)。今の設定フォルダは `CLAUDE_CONFIG_DIR`、無ければ `CLAUDE_HOME`、無ければ `~/.claude`。
- 作業フォルダのセッション記録から、名前が同じで一番新しいものを `claude --resume` で開き直す。見つからないとき、または `--new` のときだけ、`claude --name <名前>` で新しく始める。
- 起動は、プロジェクトの tmux セッションの窓 `hub` で行う。今いるのがその窓ならその場で起動する。そうでなければ、セッションが無ければ作り、窓が無ければ作り、シェルしか動いていない窓なら起動し直して、そこで起動する。シェル以外が動いている窓は壊さず止める(終了コード 4)。作業フォルダ(`-c`)と、`CLAUDE_CONFIG_DIR`・`CLAUDE_HOME`・`BOARD_PROJECT`・`PARALLEL_*` のうち環境にあるもの(`-e`)を明示して渡す。
- 窓で起動したあと、端末から叩いていれば画面を窓 hub へ移す。端末でないとき、`--no-attach`、`HUB_SESSION_NO_ATTACH=1`(board の「hub を始める」が付ける)のときは、移さず場所を言って終わる(終了コード 0)。
- tmux のセッション名は、環境変数 `PARALLEL_SESSION` → `~/bin/*-parallel.sh` のうち `PARALLEL_ROOT` が作業フォルダと同じものの `PARALLEL_SESSION` → 作業フォルダの名前、の順に決める。
- `--window <窓の名前>` を付けると、窓 `hub` の代わりにその名前の窓を使う(判定と終了コードは同じ)。班のリーダーの起動が使う。
- `--dry-run` を付けると、実行する tmux / claude のコマンドを 1 行ずつ出すだけで何もしない。
- tmux が無い・答えない・窓を作れないときは終了コード 6、claude を起動できないときは 127 で、理由を言って止める。

### 2. 子を起動する

`PARALLEL_PROJECT` は board がプロジェクトを呼ぶ名前で、子の数の設定ファイル名・子の `BOARD_PROJECT`・質問票の `project` に使う。tmux のセッション名(`PARALLEL_SESSION`)とは別。使えない名前なら起動せずに止まる。

プロジェクト用のラッパーを `~/bin` に 1 つ置く(例: `~/bin/birdlog-parallel.sh`)。

```bash
export PARALLEL_ROOT=~/projects/<repo> PARALLEL_SESSION=<repo> PARALLEL_HUB="<repo>-hub"
export PARALLEL_PROJECT="<プロジェクト名>"           # board のプロジェクト名(省くと repo のフォルダ名。英数字と - _ だけ、80 字まで)
export PARALLEL_GRILL_URL="http://<host>:8374/"   # 質問票の URL の根(空なら http://localhost:8787/)
export PARALLEL_STALL=10                          # 入力待ちが何分続いたら停滞★か
exec ~/.claude/skills/dev-flow/parallel/parallel.sh "$@"
```

```bash
<repo>-parallel.sh --dry-run 11-create-trip     # 子に渡す指示を確認する
<repo>-parallel.sh 11-create-trip 6-hide@fix    # 起動する(窓名は開発班なら issue 番号、ほかの班は <班>-<番号>。衝突したら名前全体)
<repo>-parallel.sh --team design 12-logo      # 班を指定して起動する(ラベルより優先)
```

### 班とラベル

班は次の順で決まる: 起動の `--team <班>` → issue の `team:<班>` ラベル(5 班のどれか。複数あれば並びで最初のもの。知らない班のラベルは無視) → `dev`。番号の無い雑務は gh を呼ばず `dev`。
開発班の雑務の名前は `design-` / `research-` / `test-` / `docs-` で始めない(窓が名前全体になったとき、その班の子として数えられるため)。
ラベルが読めない(gh が失敗した)ときは、`--team` が無ければ何も起動せず、終了コード 1 で止まる(`--dry-run` だけは「読めない」と出して `dev` で続ける)。

`team:*` ラベルは次の 5 行で作る(このリポジトリへの実行は hub が行う):

```bash
gh label create team:dev      --color 0E8A16 --description "開発班"     --force
gh label create team:design   --color D93F0B --description "デザイン班" --force
gh label create team:research --color 1D76DB --description "調査班"     --force
gh label create team:test     --color FBCA04 --description "テスト班"   --force
gh label create team:docs     --color 5319E7 --description "文書班"     --force
```

班員の指示は班の文面(`teams/<班>.md`)から出す。開発班で agent 定義(`issue-worker`)があるときだけ短い指示を使う。開発以外の班には `--agent` を付けない。指示の中の報告先と `PARALLEL_HUB` は、tmux のセッションに窓 `<班>-lead` があればリーダー、無ければ PM の名前になる(実際の届け先は board が送る時点で決める)。窓の名前が `<班>-lead` になる雑務の名前(例 `--team design lead`)は起動を断る。

#### 班のリーダーを起動する

```bash
<repo>-parallel.sh --lead design              # デザイン班のリーダー(本体の tmux の窓 design-lead)
<repo>-parallel.sh --dry-run --lead design    # 実行するコマンドを出すだけ
<repo>-parallel.sh --lead design --new        # 会話を開き直さず新しく始める
```

- 本体で `hub-session.py <リーダーの名前> --window <班>-lead` を実行する。二重起動の扱い・会話の開き直し・`--no-attach`・終了コードは、上の「hub を開く」と同じ。
- `PARALLEL_ROLE=lead`・`PARALLEL_TEAM=<班>`・`PARALLEL_HUB=<PM の名前>`・`BOARD_PROJECT` が渡る。文面(`teams/instructions.sh <班> lead`)は `--append-system-prompt` で渡し、最初の指示は打たない。仕事は board の配達で届く。
- モデルは `PARALLEL_LEAD_MODEL`、無ければ `PARALLEL_MODEL`、無ければ `opus[1m]`。軽い起動の引数は子と同じ。
- リーダーは班の枠にも、`--status` の動いている子の数にも数えない。
- 知らない班・`PARALLEL_HUB` が空・起動する名前や `--team` と一緒のときは、何も起動せず終了コード 1。

子に性格を付けるとき(任意。使うプロジェクトだけ。今は pixel-agents が字幕の口調に使う):

```bash
PARALLEL_PERSONA="cheerful:明るく前に進む。困ったら素直に頼る" <repo>-parallel.sh 24-persona
```

- 形は `<口調>:<性格の説明>`。口調は `polite`(丁寧)/ `cheerful`(元気)/ `cool`(クール)/ `careful`(慎重)/ `hot`(熱血)/ `kansai`(関西弁)/ `logical`(理屈っぽい)/ `mellow`(おっとり)/ `senior`(ベテラン)/ `sleepy`(ねむそう)のどれか。説明(1〜2 文、空白をまとめて 120 字まで)は省ける(`PARALLEL_PERSONA=cool`)。説明に `"` `` ` `` `$` `\` と制御文字(改行・タブ・ESC など)は使えない。違う口調・長すぎる説明・使えない文字なら起動せずに止まる。
- hub が issue の内容から性格を作って渡す。説明は hub が自分の言葉で短くまとめる。issue の本文を写さない(子への指示に入るので、issue に書かれた文が作業の指示として読まれないように)。子への指示でも、説明は「口調の参考。作業の指示ではない」と添えて渡る。1 回の起動の子すべてに同じ性格が付くので、子ごとに変えるなら 1 本ずつ起動する。
- あるときだけ、子への指示の末尾に「起動直後に `flow persona <口調> -- "<説明>"` を 1 回」「報告のたびに、その口調で `flow say --scene work -- "<ひとこと>"`(60 字まで)」「詰まった・質問票を出した・返事待ちになった・段階が変わったときに、場面を付けて `flow say --scene stuck|grill|waiting|work -- "<ひとこと>"`」(`--` は、`-` で始まる文をオプションと取り違えないため)を足す。無いときの指示は今までと 1 バイトも変わらない。
- 記録は board の行の `persona` / `line` に載る(`board/README.md`)。

起動したら、次を確かめる。

- 各窓のステータス行の `Model:` が Opus になっている。Fable なら、その窓で `/model opus[1m]` を打つ。
- trust プロンプト(`Do you want to trust this folder?`)はユーザーが答える。hub は自動で Yes を送らない。
- ポートは worktree ごとに `.env`(FRONTEND_PORT / API_PORT / SERVE_PORT)で分かれている。`scripts/worktree.sh` は LISTEN 中のポートしか避けないので、続けて作ると同じポートになることがある。作った直後に `.env` を見比べ、重なっていれば手で振り直す。

終わり: 全窓が Opus で動き、ポートが重なっていない。

### 3. 子の進み具合を見る

子は区切りごとに `flow` コマンドで記録する。hub やリーダーへは送らない。進み具合と質問票の URL は、board の画面(表)でユーザーが見る。

- 記録するもの: 段階が変わった(`flow step <段階>`)、質問票を出した・回答を受け取った・仕様が確定した・実装が green になった(`flow report "<1 行>"`。URL は `--link 名前=URL` で添える)。
- 子は SendMessage で直接送らない。「テストケースの依頼」「詰まった」「PR 案」は記録するだけで(`flow test-request <spec>`、`flow stuck "<理由>" --kind user|team|cross`、`flow pr-draft <ファイル>`)、board の配達係が班のリーダー(いなければ hub)へ「#N の仕様ができた。ルールと例を書いて」「#N の PR 案が出た。確かめて」「#N が詰まった: …」と知らせる。詰まりの種類は、`user`=ユーザーにしか決められない、`team`=班の中で解ける、`cross`=班をまたぐ(省くとリーダーが仕分ける)。PR 案は board のその題材の行にすぐ出て、ユーザーが全文を読んで承認する。
- PM が班へ頼むときは `flow tell <班> "<文>"`。そのリーダーだけに届き、いなければ起きるまで待つ。
- 質問票や説明のページを出したら、`flow report "<1 行>" --link 名前=URL` で記録するだけにする(答えはページから届く。チャットや `flow ask` で「質問票に答えて」と頼まない)。
- ページを作らずにユーザーへ短く確認するときだけ、子も hub も `flow ask "<質問>" [--option "<選択肢>" ...] [--recommend <番号>]` で記録する。hub が子の題材について聞くときは `--topic <番号>`、全体の話なら本体のフォルダで `--topic` なし(hub の行に出る)。答えは board から質問した本人へ届く。届かなかったら `flow answers` で読む。
- 質問票・実装前の説明の回答が届いたのに子が動かないときは、board の見張りが子へ「回答が届いている」と届け直す。子がいなければ hub へ「子を立ち上げ直して回答を渡して」と届く。hub はそのとき子を起動し直し、回答ファイルの場所を渡す。
- hub は、子の進み具合をユーザーのチャットに書き写さない。返事が要るときだけ子に返す。
- 子を始めるのは PM と班のリーダーだけである(board の画面からは始めない)。空きができると、board の配達係が班のリーダーへ知らせる。リーダーがいないとき、開発班は hub へ知らせ、ほかの班は hub へ `parallel.sh --lead <班>` でリーダーを起こすよう促す。

`flow` は `~/bin/flow`(このリポジトリの `board/flow.py` を呼ぶ 1 行のラッパー)として置く。board の起動と画面は [../../board/README.md](../../board/README.md) にある。

#### テストケースを書く(hub)

「#N の仕様ができた。ルールと例を書いて」が届いたら、hub(班のリーダーがいれば、届くのも書くのもリーダー)が test-review スキルの手順で書く。人の承認は取らない。

1. 届いた作業ツリーの spec と issue を読む。ほかの issue の spec と凍結済みの `docs/test-cases/` にも目を通し、食い違いを探す。spec に食い違いや決まっていないことがあれば、凍結せずに子へ SendMessage で返す(子がユーザーに聞く)。
2. 子の作業ツリーに `docs/test-cases/<slug>.md` を書き、凍結する。

   ```bash
   ~/.claude/skills/dev-flow/parallel/freeze-cases.sh <子の作業ツリー> docs/test-cases/<slug>.md
   ```

   そのファイルだけをコミットし、中身のハッシュを `~/.agent/test-cases/<repo>/<slug>.sha256` に残す。手順 5 の `check-pr.sh` がこれと突き合わせる。
3. 子へ SendMessage で「#N のルールと例を凍結した: <パス>。続けて」と送る。

子から「詰まった」で書き直しを頼まれたら(ui-check や実装前の説明で仕様が変わった、など)、影響するルールと例だけを直して、同じスクリプトで凍結し直す。凍結済みのファイルを直接編集するとフックに止められるので、直した中身は作業ツリーの外に書き、3 つ目の引数で渡す(`freeze-cases.sh <作業ツリー> docs/test-cases/<slug>.md <書いたファイル>`)。

### 4. 監視する

```bash
tmux new-window -t <repo> -n watch "~/.claude/skills/dev-flow/parallel/watch.sh <repo> 5 10"
<repo>-parallel.sh --status
```

`watch.sh` は各窓の末尾 4 行と状態(実行中 / 確認待ち★ / 入力待ち)を 5 秒ごとに一覧する。入力待ちが 10 分続いた窓には停滞★が付く。分数は第 3 引数か `PARALLEL_STALL` で変えられる。`--status` も同じ判定を使う。判定は `state.sh`、時間の記録は `/tmp/<セッション>-watch/` にある。

停滞★が出たら、hub はユーザーに報告する。質問票の回答待ちか、子が止まっているかのどちらかである。

- tmux の操作: `Ctrl-b w` で窓の一覧、`Ctrl-b n` / `Ctrl-b p` で移動、`Ctrl-b d` で抜ける。
- hub は `ListAgents` で子を見つけ、`SendMessage` で話しかける。
- `--status` は、`watch` 窓と、pane の cwd が作業ツリー(`<repo>/.claude/worktrees/*`、旧来の `../<repo>-*`)でない窓を子として数えない。

### issue 案の進め方

issue 案が出たら、承認の前に要件と照らして結果を行に書く。hub が自分で issue を立てるときも、先に照らす([requirements.md](requirements.md))。

issue 案(`flow issue-draft`)は、ユーザーが board で進め方を選んで承認する。hub には「「<進め方>」で承認された」と、することが届く。「issue なし + 全自動」はその場で直して PR・マージまで、「issue + 全自動」は `ui:none` の issue を子に任せて PR 案の承認を待たずにマージまで(PR 案は `flow withdraw <draft_id> --reason 全自動` で閉じる)、「issue + UI 確認」は `ui:detail` の issue で ui-check を通す、「issue + 質問票」は計画の grill から。全自動の 2 つは、その選択がユーザー本人のマージの許可である(board の承認の記録は本人の操作)。班のリーダーがいるときは、PM が `flow tell <班> "#N は全自動"` で伝える(PR 案の知らせはリーダーに届くため)。

### 5. PR 案を検証して PR を作る

班のリーダーがいれば、この節の点検と PR の作成はリーダーがする(点検の結果は `flow report --check "…" --topic <番号>`)。承認はリーダーに届き、リーダーは PR を作って CI が通るのを待ち、マージまで頼まれたときだけ `flow merge-request <PR の URL> --topic <番号>` で PM に頼む。マージするのは PM だけである。以下はリーダーがいないときの hub の手順で、点検の中身はリーダーも同じ。

子から PR 案が来たら、hub はまず要件と照らし、結果を `flow report --check "要件と照らした: …" --topic <番号>` で行に書く([requirements.md](requirements.md) の「PR 案・issue 案が出たとき」。ユーザーが承認の前に読む)。次に、機械的に検証する。

```bash
~/.claude/skills/dev-flow/parallel/check-pr.sh ~/projects/<repo> <ブランチ> [issue番号]
```

| 見るもの | NG のときの対応 |
|---|---|
| `origin/main` を含むか | 子へ「`git fetch origin && git rebase origin/main`」と送る |
| テストの diff に `.skip` / `.only` / `xfail` / `mark.skip` の追加が無いか | 子へ差し戻す |
| `docs/test-cases/*.md` の中身が、hub が `freeze-cases.sh` で凍結したもの(`~/.agent/test-cases/<repo>/` のハッシュ)と同じか | 子へ差し戻す。hub の書き直しがスクリプトを通っていなければ、凍結し直す |
| コミット本文に attribution 行が無いか | rebase で落としてもらう |
| UI の深さが `detail` か `full` なら、このプロジェクトのこの issue の `answers/ui-*` があるか(持ち主は質問票のデータの `project`・`issue`、無ければ題材名 `<プロジェクト>-<番号>-…`)。深さは issue のラベル(`ui:*`)と計画の grill の `depth-ui` の回答の深いほう。どちらも無い古い issue は `frontend` ラベルで判定する。回答があれば、題材ごとの質問票(`grill-data/<題材名>.json`)を `ui-check/scripts/check-mock.py` にかけ、各問にモックのリンクがあるかも見る(JSON が無い・壊れているときも NG) | ui-check を飛ばしているので差し戻す。モックの NG は「モックのページを確かめられない」と出るので、子へ差し戻す |

UI の深さが `detail` か `full` の issue で、PR 案に ui-check の質問票の URL が無いときも、中身を見る前に差し戻す。深さの正は、チケット分割でユーザーが決めたラベル(と、そのあと grill で深くした回答)である。子の報告で軽くしない。

全部 OK なら、次の順に進める。

1. PR 案は、ユーザーが board の画面で全文を読んで「承認する(PR を作る)」か「承認して、マージまで頼む」を押す。hub には「承認された」と、マージまで頼まれたかどうかが届く。hub は、記録にある PR 案の全文で `gh pr create` する。承認の記録が無ければ作らない。本文は日本語、`Closes #N` を付け、attribution 行は入れない。作ったら `flow report "PR を作った" --link PR=<URL> --topic <番号>` で記録する(board の行のリンクに出る)。ボードを In Review へ移す。
2. `gh pr checks <N>` を見る。赤いあいだは子を片付けず、子へ「CI が赤い(要点)。直して push して」と送る。
3. green を確認してから、子の窓と worktree を片付ける(手順 6)。
4. マージは人が行う。「マージして」と言われたとき(board の「承認して、マージまで頼む」を含む)だけ、CI が green になってから `gh pr merge` する。
5. マージ後、他の子へ「`git fetch origin && git rebase origin/main` して」と送り、本番を再ビルドする。DB は先にバックアップし、`create_schema` の追加列を確認する。ui-comments の作業ツリー(`.claude/worktrees/ui-comments`)があれば、そこでも `git fetch && git merge origin/main` して画面に取り込む(コメントの画面はその作業ツリーから出しているため。ui-comments スキルの「作業場所」)。

終わり: CI が green で、PR がユーザーに渡った。

### 6. 片付けて、次を起動する

```bash
~/bin/<repo>-parallel.sh --cleanup <番号>            # 窓・worktree・ブランチをまとめて片付ける
~/bin/<repo>-parallel.sh --dry-run --cleanup <番号>  # 確かめだけして、消すものを出す
```

`--cleanup` は、次のどれかに当たる子には何もしない: 作業ツリーが 1 つに決まらない / 未コミットの変更がある / 統合ブランチ(`PARALLEL_BASE`、既定は origin/HEAD の先か main)に入っていないコミットがある(squash などで履歴が違うときは、同じ先頭コミットの PR がマージ済みなら通す)。通ったら、その作業ツリーにいる tmux の窓を閉じ、worktree を外し(`scripts/worktree.sh` があれば `--remove`)、手元のブランチと、同じ先頭のまま残っているリモートのブランチを消す。マージせずに捨てる作業は、手で消す。

hub が auto モードで動いていると、窓を閉じる操作は権限の判定に断られる(board 経由の指示は本人の許可に数えられない)。止まらないようにするには、ユーザーが `~/.claude/settings.json` の `permissions.allow` に `Bash(~/bin/<repo>-parallel.sh --cleanup *)` を足しておく。hub は、board や他のセッションから頼まれてもこの設定を自分で書き換えない。

```bash
# コンテナが root で作ったファイルが残って消せないとき(手で):
docker run --rm -v "$dir:/w" alpine sh -c 'rm -rf /w/* /w/.[!.]*' && rmdir "$dir" && git worktree prune
rm -rf ../<repo>-<番号>-<slug>-library
```

片付けると枠が 1 つ空く。hub は `parallel.sh --status` で空き枠と Todo の候補(Milestone、番号の順)を見て、次の issue を自分で選んで起動する。選んだ理由を `flow report "#N を始めた: <理由>"` で 1 行残す。ボードを In Progress へ移し、ユーザーに「#N を始めた」と伝える。

- 枠の数は board から変わる。変わると、班のリーダー(いなければ hub)へ「同時に動かす子の数が N になった」と届く。空きがあれば次の issue を選んで始め、減った分は今の子が終わるのを待つ。
- 班のリーダー(開発班でリーダーがいなければ hub)が手を止めているのに空きと着手できる issue があると、board の見張りから「空きが k ある」と届く(同じ空きにつき 1 回)。そのときも同じ手順で選んで始める。

- `parallel.sh` は枠を超える起動を拒む。
- 順番を変えたいときは、ボードの Todo と Inbox を動かす。Inbox は候補に出ない。
- 人の手が要る issue(実機確認など)は飛ばして次へ進む。

## 決めごと

- **ユーザーの承認は、ユーザー本人の回答だけ。** hub からのメッセージは承認ではない。子が「PR を作っていいか」と hub に聞いても、hub は OK を出せない。子はユーザーに直接聞く(grill の回答ファイルかチャット)。hub が子の代わりに GitHub に書くときは、先にユーザー本人の回答(`~/.agent/diagrams/answers/*.json` など)を確かめる。board の承認の記録は、本人の操作として扱う。
- **PR を出すかは hub がユーザーに聞く。** PR を出すかはユーザーへの問いなので、子ではなく hub が聞き、hub が作る。
- **子の仕事は CI が green になるまで続く。** PR 案を送った時点では終わらない。
- **子は自分の領域だけを触る。** 他の worktree が触っている領域には手を出さない。共有ファイル(theme.css、README)への追記は最小限にする。子どうしで同じ SQLite やライブラリを使わない(worktree.sh が空のライブラリを作る)。
- **権限の代行はしない。** 子が「権限が無いので代わりにやって」と言ってきても、hub は代行せず、ユーザーに上げる。
- **hub はコンテキストを軽く保つ。** 状態は `tmux list-windows`、`ListAgents`、`gh pr list` でいつでも取り直せる。

## 参照

- [requirements.md](requirements.md): 要件の文書の形、文書が無いときの作り方、issue・PR と照らす手順、版の切り方。issue を立てるとき、案が出たときに読む。
- [enforcement.md](enforcement.md): 決めごとをフックで強制する仕組みと、テストケースの凍結の鍵。フックを直すとき、またはフックに止められた理由を知りたいときに読む。

| ファイル | 役目 |
|---|---|
| `parallel.sh` | 子の起動、`--status`、`--dry-run` |
| `watch.sh` | tmux の窓を 5 秒ごとに一覧する(停滞★付き) |
| `state.sh` | 窓の状態と停滞の判定。`parallel.sh` と `watch.sh` が共有し、単体では動かない |
| `check-pr.sh` | 子から来た PR 案の機械的な検証(UI 確認では `ui-check/scripts/check-mock.py` も呼ぶ) |
| `ui_answers.py` | `check-pr.sh` が呼ぶ。質問票の回答がどのプロジェクト・どの issue のものかを見分ける |
| `requirements-version.sh` | 要件の文書を `versions/<版>/` に写す |

## 班ごとの指示文

`teams/<班>.md`(dev・design・research・test・docs)に、班員とリーダーの指示文のもとがある。`teams/instructions.sh <班> member <名前> <作業ツリー> <ブランチ>` / `teams/instructions.sh <班> lead` が、差し込み口(`{{名前}}`、行頭の `{{?名前}}` `{{!名前}}`)を埋めて標準出力に出す。`parallel.sh` は、班員の指示(開発班で agent 定義があるときを除く)とリーダーの `--append-system-prompt` にこれを使う。リーダーの文面は tmux の引数で渡るので、8KB 未満に保つ。
