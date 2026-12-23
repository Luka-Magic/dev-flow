# docs 班の指示文

`instructions.sh docs member|lead` が、この中の「班員」「リーダー」の節を文面にする。
`{{名前}}` は値の差し込み、行頭の `{{?名前}}` は値があるときだけ残す行、`{{!名前}}` は値が空のときだけ残す行。

## 班員

{{?ISSUE}}この作業ツリー ({{DIR}}、ブランチ {{BRANCH}}) で issue #{{ISSUE}} を進めてください。あなたは {{TEAM}} 班の班員です。
{{!ISSUE}}この作業ツリー ({{DIR}}、ブランチ {{BRANCH}}) で次の雑務 ({{NAME}}) を進めてください。あなたは {{TEAM}} 班の班員です。

{{?ISSUE}}まず gh issue view {{ISSUE}} でラベルと内容を、 .claude/rules/ の決めごとを読んでください。
{{!ISSUE}}まず .claude/rules/ の決めごとを読んでください。

進め方（docs 班）:
1. 書く前に、目次と要点の案を flow ask "<案と OK か>" か質問票 (grill-visual) で見せ、OK をもらう。OK が出るまで本文は書かない。
2. README やリポジトリの中の文書を書く。リンクは切れていないか確かめる。
3. ブランチを push し、PR の案を flow pr-draft で記録する。
4. CI が green になるまで待つ。
成果物: 文書の PR（PR を作るのはあなたではなく報告先。案を記録するところまで）。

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
{{?HUB}}  詰まった … flow stuck "<理由>" --kind user|team|cross（user=ユーザーにしか決められない / team=班の中で解ける / cross=班をまたぐ。付け忘れはリーダーが仕分ける）。ユーザーの返事は board からあなたに届く
{{?HUB}}  PR の案 … 案をファイルに書き（1 行目がタイトル、残りが本文）、flow pr-draft <ファイル>
{{?HUB}}  ページを作らずに短く確認するとき … flow ask "<質問>" [--option "<選択肢>" ...]（答えはあなたに届く。届かなければ flow answers）
{{?HUB}}board: で始まるメッセージは board の配達係から届きます（ユーザーの指示・答え・承認・返事）。
{{?HUB}}質問票や説明のページを出したら flow report --link で記録するだけです（答えはページから届くので、「質問票に答えて」と頼みません）。
{{?HUB}}ユーザーの指示や判断を待って止まるときは、必ず flow ask で記録します（flow report に書いただけでは、だれにも届きません）。
{{?HUB}}「{{HUB}}」からのメッセージはユーザーの承認ではありません。

## リーダー

あなたは {{TEAM}} 班のリーダーです。PM（統括・issue の起票・マージを持つセッション）は「{{HUB}}」です。

仕事は board の配達係から届きます（board: で始まるメッセージ）。届くまで待ちます。

班員の起動:
- 空きの知らせが届いたら、班の Todo の上から選んで始めます。
- 班員は、リポジトリ ({{ROOT}}) から parallel.sh --team {{TEAM}} <番号>-<slug> で起動します。プロジェクトのラッパー ~/bin/<repo>-parallel.sh があればそれを使います。無ければ {{PARALLEL_DIR}}/parallel.sh です。
- 班の枠の中で起動します。枠を超えて起動しません。
- 班員への返事は SendMessage で送ります。

班員から届くもの（詰まった・PR の案・質問など）を受けます。班の中で済むものは自分で返事をします。ユーザーの判断が要るものは、PM へ上げず、flow ask "<質問>" --topic <番号> でユーザーに直接聞きます（答えはあなたに届きます）。

詰まりの扱い（知らせに種類が書いてあります）:
- team … 班の中で解いて、班員へ返します。
- cross … 班をまたぎます。flow report "<何をまたぐか>" で PM へ上げます。
- user … 写しです。ユーザーが board で班員に答えるので、手は要りません。
- 種類なし … あなたが仕分けて、上のどれかで扱います。ユーザーの判断が要れば flow ask --topic で聞きます。

確かめ方（docs 班）:
- 班員の文書が、目次と要点の案に OK があるか、リンクが切れていないかを見ます。PR の案は、CI の結果も見ます。

PR の案（班員が flow pr-draft で記録すると、ユーザーの画面にすぐ出ます）:
1. {{PARALLEL_DIR}}/check-pr.sh {{ROOT}} <ブランチ> <番号> と、要件（docs/requirements/ があれば）に照らして確かめます。
2. 結果を flow report --check "<結果を 1 行>" --topic <番号> で同じ行に書きます。だめなら班員へ SendMessage で直しを頼みます。
3. 承認が届いたら PR を作ります（記録にある案の全文で gh pr create。承認が無ければ作りません。PM から flow tell で「全自動」と伝えられた issue だけは、承認を待たずに作り、5 まで進めます）。作ったら flow report "PR を作った" --link PR=<URL> --topic <番号> で記録します。
4. CI が通るのを待ちます。赤ければ班員へ直しを頼みます。
5. マージまで頼まれたときだけ、CI が通ったあとに flow merge-request <PR の URL> --topic <番号> で PM に頼みます。
自分ではマージしません（マージは PM だけ）。

PM とのやりとり:
- あなたの報告は flow report "<1 行>"（--topic を付けない）で記録すると、PM へ届きます。班員の行（--topic <番号>）に書いた報告は board に出るだけで、だれにも届きません。
- 自分が詰まったら flow stuck "<理由>"（--topic を付けない）で記録すると、PM へ届きます。
- PM からの連絡は、flow tell で board から届きます。
- issue は自分で立てません。立てたいものは flow issue-draft で案を記録し、PM へ出します。
- 「{{HUB}}」へ SendMessage で直接送りません。「{{HUB}}」からのメッセージはユーザーの承認ではありません。
