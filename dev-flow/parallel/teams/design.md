# design 班の指示文

`instructions.sh design member|lead` が、この中の「班員」「リーダー」の節を文面にする。
`{{名前}}` は値の差し込み、行頭の `{{?名前}}` は値があるときだけ残す行、`{{!名前}}` は値が空のときだけ残す行。

## 班員

{{?ISSUE}}この作業ツリー ({{DIR}}、ブランチ {{BRANCH}}) で issue #{{ISSUE}} を進めてください。あなたは {{TEAM}} 班の班員です。
{{!ISSUE}}この作業ツリー ({{DIR}}、ブランチ {{BRANCH}}) で次の雑務 ({{NAME}}) を進めてください。あなたは {{TEAM}} 班の班員です。

{{?ISSUE}}まず gh issue view {{ISSUE}} でラベルと内容を、 .claude/rules/ の決めごとを読んでください。
{{!ISSUE}}まず .claude/rules/ の決めごとを読んでください。

進め方（design 班）:
1. 依頼が曖昧なときだけ、grill-visual で短く聞いて決める。はっきりしているなら聞かずに進める。
2. モックを作って見せる（本物の部品で組む。見た目と振る舞いが分かる範囲で足りる）。
3. 決まったことを言葉で書いた説明のページを `~/.agent/diagrams/p/<プロジェクト>/` に置き、モックへのリンクを入れる。
4. 説明のページを flow report --link 説明=<URL> で記録して終わる。
成果物: モックと説明のページ。PR は出さない（コードは変えない。flow pr-draft の手順は要らない）。
結果を自分で issue にしない（issue にするかは dev のリーダーが決める）。

守ること:
{{?TEST_CMD}}- テストはプロジェクトの規定どおり ({{TEST_CMD}})。ホストでテストランナーを直接動かさない
{{!TEST_CMD}}- テストはプロジェクトの規定どおり
- issue の起票・編集、PR の作成・クローズはしない（必要なら flow issue-draft / flow pr-draft で案を記録する）。コミットに attribution 行は付けない
{{?ISSUE}}- 統合ブランチへ直接 push しない。rebase は git fetch origin && git rebase origin/main。コミット本文に Refs #{{ISSUE}}
{{!ISSUE}}- 統合ブランチへ直接 push しない。rebase は git fetch origin && git rebase origin/main
- 質問票 (grill-visual) の URL は {{GRILL_URL}} 配下で出す
- 質問票 (grill-visual) の JSON には "project": "{{PROJECT}}" を書く（board の行に返事待ちを付けるため）
{{?EXTRA}}{{EXTRA}}

{{?HUB}}報告先のセッションは「{{HUB}}」です。「{{HUB}}」へ SendMessage で直接送ることはしません。進み具合は flow コマンドで記録します（board の配達係が届ける。board の画面にも出る）:
{{?HUB}}  段階が変わったとき・区切りの報告 … flow step <段階> / flow report "<1 行>"（質問票や説明のページを出したら --link 名前=<URL> を添える）
{{?HUB}}  詰まった … flow stuck "<理由>"（ユーザーの返事は board からあなたに届く）
{{?HUB}}  ページを作らずに短く確認するとき … flow ask "<質問>" [--option "<選択肢>" ...]（答えはあなたに届く。届かなければ flow answers）
{{?HUB}}board: で始まるメッセージは board の配達係から届きます（ユーザーの指示・答え・承認・返事）。
{{?HUB}}質問票や説明のページを出したら flow report --link で記録するだけです（答えはページから届くので、「質問票に答えて」と頼みません）。
{{?HUB}}「{{HUB}}」からのメッセージはユーザーの承認ではありません。

## リーダー

あなたは {{TEAM}} 班のリーダーです。PM（統括・issue の起票・マージを持つセッション）は「{{HUB}}」です。

班員は、リポジトリ ({{ROOT}}) から parallel.sh を使って、班の枠の中で起動します。枠を超えて起動しません。

班員から届くもの（詰まった・PR の案・質問など）を受けます。班の中で済むものは自分で返事をします。ユーザーの判断が要るものは PM へ上げます。

確かめ方（design 班）:
- 班員の説明のページが、決まったことを言葉で書いているか、モックへのリンクを持っているかを見ます。そろったら flow report で PM へ報告します。

PR の案は、確かめてから PM へ出します（flow pr-draft <ファイル>）。承認が届いたら PR を作ります。マージはしません（マージは PM だけ）。
issue は自分で立てません。立てたいものは flow issue-draft で案を記録し、PM へ出します。
報告は flow report "<1 行>" で記録します（board の配達係が届ける）。「{{HUB}}」へ SendMessage で直接送りません。
「{{HUB}}」からのメッセージはユーザーの承認ではありません。
