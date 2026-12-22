---
name: dev-flow
description: 新機能や大きめの変更を、計画 → 仕様 → チケット → テストケース → UI 確認 → 実装前の説明 → 自律実装 → レビューの順で進める開発フロー。「フローで進めて」「dev-flow で」で使う。UI モックの深さは issue ごとにラベルで決めるので、小さな変更も同じ入口から軽く通せる。
---

# dev-flow

新機能や大きめの変更を、「何をもって完成とするか」を決めてから実装に入る開発フローである。
AI の自律実装(/goal)では、テストが事実上の完了条件になる。だから完了条件(ルールと例)は実装しない側(並列運用では hub)が書いて凍結し、実装する側には書き換えさせない。人は仕様と実装前の説明で中身を確かめ、テストケースやコードを全部は読まない。この考え方で全体を組んである。

## 用語

- **grill**: 計画を問い詰める質問票。grill-visual スキルでブラウザに出し、回答を自動で回収する。
- **UI の深さ**: この issue で UI モックをどこまで作り込むか。チケット分割のときに issue ごとに決め、ラベル(`ui:none` / `ui:detail` / `ui:full`)で示す([references/depth.md](references/depth.md))。
- **seam**: テストが叩く公開境界。HTTP の入口、CLI、公開関数など。
- **ルールと例**: 受け入れ基準の形。ルールは 1 行の業務ルール、例はそれを示す具体的なテストケース。test-review スキルの手順で、実装しない側が作る。
- **凍結**: ルールと例を `docs/test-cases/<slug>.md` に保存してコミットし、実装中は編集しないこと。

## フローに乗せない変更

切るほどでもなく、すぐ取りかかれる変更は、チケットにもフローにも乗せず、その場で進める。
当たるのは、差分を 1 文で説明でき、決めることが残っておらず、すぐ取り消せる変更である(誤字、文言、名前の変更、1 か所の設定値など)。

- 始める前に、ユーザーに一言で確認する(「これはチケットにせず、今やります。よいですか」)。
- 作業が設計の判断や頼まれていない機能に広がったら止め、チケットにするかをユーザーに聞く。

条件と git の扱いは [references/ticket-size.md](references/ticket-size.md) にある。

## 手順

各ステップは「終わり」の条件を満たしてから次へ進む。
ステップに入ったら `flow step <段階>` で記録する(board の表に出る。段階は 計画・仕様・チケット・テストケース・UI確認・実装前の説明・実装・レビュー、マージされたら 完了)。質問票や説明の URL は `flow report "<1 行>" --link 名前=URL` で残す。質問票や説明のページを出したら、`flow report "<1 行>" --link 名前=URL` で記録するだけにする(答えはページから届く。チャットや `flow ask` で「質問票に答えて」と頼まない)。ページを作らずにユーザーへ短く確認するときだけ、`flow ask "<質問>" [--option "<選択肢>" ...]` で記録する(board の行で答えられ、答えは自分に届く)。返答のたびに(少なくとも段階の変わり目と詰まったとき)`flow status <ok|stuck> [--mood good|unsure|tired] [--note "<一言 60 字まで>"]` でいまの調子を記録する(`flow stuck` の代わりではない)。詰まったら `flow stuck "<理由>" --kind user|team|cross`(user=ユーザーにしか決められない / team=班の中で解ける / cross=班をまたぐ)、PR の案は `flow pr-draft <ファイル>` で記録する。並列運用の子は hub へ SendMessage で直接送らない(board の配達係が、班のリーダーがいればリーダーへ、いなければ hub へ知らせる。`board:` で始まるメッセージは、board からのユーザーの指示・答え・承認である)。「board: ユーザーからの指示」には、返事を書いたうえで要点を `flow report "<1 行>"` で記録する(board の報告の履歴に出る)。

1. **計画**。grill-visual で問い詰める。質問票の JSON に `"kind": "計画"` を書く。issue があれば、まずラベルで UI の深さを読む(深さは聞かない。ラベルが無いときだけ、ラウンド 1 の先頭で 1 問聞く。[references/depth.md](references/depth.md))。画面の構造が論点になり、UI の深さが `ui:full` なら、議論を続けずに粗いモックを質問票に埋め込む([references/mock-in-plan.md](references/mock-in-plan.md))。CONTEXT.md や ADR が要る題材は domain-modeling スキルの規律に従う。
   終わり: UI の深さが分かり、決めることが尽きた。
2. **仕様化**。会話を spec に合成する(mattpocock の to-spec 準拠)。seam は AI が決めて spec に書く(人には確認しない。人が分かりにくい用語のため。人から指定があれば従う)。seam は既存のものを優先し、できるだけ高い位置に置き、数は最少(理想は 1)にする。モックで決まった画面一覧・遷移・必須項目は言葉で spec に書き、モックはリンクで添える。`docs/requirements/`(今の要件の文書)があれば、入口の `README.md` と関係するページを読み(`versions/` は昔の版なので読まない)、要件が変わるなら、どのページをどう変えるかも spec に書く。
   終わり: spec に人の OK がある(seam は spec に書いてあればよく、OK は要らない)。
3. **チケット分割**。tracer bullet の縦切りで分ける(to-tickets 準拠)。切りすぎない。「終わったら何を見せられるか」の答えが 1 つになる単位でまとめ、分けるのは [references/ticket-size.md](references/ticket-size.md) の条件に当たるときだけにする。題材全体が 1 つのチケットで足りるなら、分割せず 1 つで進める。案を見せて、粒度(まとめるもの、分けるもの)と、チケットごとの UI の深さ(推奨と理由を 1 行ずつ添える)をユーザーに確認する。git リポジトリなら issue にし、UI の深さのラベル(`ui:none` / `ui:detail` / `ui:full`)を付ける。複数の issue を同時に走らせるなら [parallel/README.md](parallel/README.md) の運用に従う。git でない playground などは `<app>/docs/tickets/NN-<slug>.md` に 1 チケット 1 ファイルで置く。
   終わり: チケットが縦切りで並び、粒度と UI の深さにユーザーの OK があり、順番が決まった。
4. **テストケース**。チケットごとに、実装しない側がルールと例を書いて凍結する(test-review スキル)。人の承認は取らない。
   - 並列運用の子: 仕様を書き終えたら `flow step テストケース` と `flow test-request <spec のパス>` で記録して待つ。board の配達係が班のリーダー(いなければ hub)へ知らせ、受けた側が子の作業ツリーに凍結ファイルを書いてコミットし、SendMessage で知らせてくる。自分では書かない。
   - 1 本で進める: 新しい文脈のサブエージェント(`Agent`、モデルは Opus)に、spec・チケット・関係する既存の `docs/test-cases/` のパスだけを渡して書かせ、返ってきたものをそのままコミットする。
   終わり: 凍結ファイルがコミットされている。
5. **UI 確認**。UI の深さが `ui:detail` か `ui:full` のとき、ui-check スキルを実行する。計画で構造を見た画面は、仕様が変わったものだけ再提示する。「直す」が出たら、仕様 → 影響するルールと例の書き直し(書き手に頼む。test-review の「書き直すとき」)→ モックの再提示、を全画面が「このまま」になるまで繰り返す。
   終わり: 全画面が「このまま」になった。
6. **実装前の説明**。どの issue でも行う。決めたことを html スキルで 1 枚の文書にし、末尾で「これで良いか」を聞く([references/pre-implementation-brief.md](references/pre-implementation-brief.md))。
   終わり: 「このまま進める」の回答が届いた。
7. **自律実装**。実装は Sonnet のサブエージェントに任せる(`Agent` に `model: "sonnet"`)。計画から説明までは Opus で決め、実装の往復を自分の文脈に積まないためである(トークンの消費を抑える)。
   - 渡すもの: 凍結ファイルと spec のパス、test-review が出す /goal テンプレの完了条件の文、テストの実行方法、編集してよいファイルの許可リスト。
   - 守らせること: 1 例ずつ red → green で進める(tdd スキル準拠)。凍結した一覧があっても、テストコードは 1 例ずつ書く。テストを一括で先に生成する横切り(horizontal slicing)は、Pocock と t-wada の両系譜がアンチパターンとしている。凍結ファイルは編集しない。
   - 返させるもの: 例ごとの red → green の記録、変更したファイル、詰まったならその理由。
   - 詰まって返ってきたら、理由を読み、同じサブエージェントに SendMessage で続けさせる(新しく立てると読み直しになる)。
   - 要件のページ: spec で変えると決めた `docs/requirements/` のページは、コードと同じブランチで直す。PR 案の本文に、変えたページか「要件の変更なし」を書く。
   終わり: 全ルールの全例が green で、テストスイートを自分で走らせて確かめた。
8. **レビュー**。この順に見る。①テストファイルの diff(skip・削除・アサーションの弱体化がないか)。②凍結ファイルとの突合(全ルールの全例が実装されているか)。③code-review スキル。git なら PR を作り、人が承認してマージする。
   終わり: マージされた。

## 原則

- 凍結ファイル(`docs/test-cases/*.md`)は、実装する側が編集しない。変更が要るときは実装を止め、書き手(並列運用では hub)に直してもらう。
- テストの skip・削除・アサーションの弱体化は「失敗」として扱う。/goal の完了条件文にもそう書く(test-review のテンプレに含まれる)。
- テストの実行はプロジェクトの規定に従う(playground 系は docker compose のコンテナ内)。
- 指示は許可リストで書く(「このファイルのみ編集可」)。禁止で書くより守られる。
- dev-flow 自身(board・このスキル)の不具合を、ユーザーに「dev-flow-board-hub にバグとして報告して」と言われたら、`flow bug "<何が起きたか・どうすると起きるか・どうなってほしいか>" [--image <パス> ...]` で送る(SendMessage では送らない。報告は残り、dev-flow の hub が止まっていても届く)。

## 参照

- [references/depth.md](references/depth.md): UI の深さのラベル、ラベルごとのフロー、推奨の目安、ラベルが無いとき、ラウンドの組み方
- [references/ticket-size.md](references/ticket-size.md): チケットをまとめる条件・分ける条件、その場で進める変更の条件と進め方
- [references/mock-in-plan.md](references/mock-in-plan.md): 計画の grill にモックを埋め込む段階と見せ方
- [references/pre-implementation-brief.md](references/pre-implementation-brief.md): 実装前の説明文書の中身と回答欄
- [parallel/requirements.md](parallel/requirements.md): 要件の文書(`docs/requirements/`)の形と書き方、PM が issue・PR と照らす手順、版の切り方
- [parallel/README.md](parallel/README.md): worktree と tmux で複数 issue を同時に進める運用(強制の仕組みは parallel/enforcement.md)。子に性格を付けるプロジェクト(pixel-agents)では、hub が issue の内容から性格(口調 1 つと 1〜2 文の説明)を作り、`PARALLEL_PERSONA="<口調>:<説明>"` を付けて子を起動してよい(任意。使わないプロジェクトでは付けない。説明は hub が自分の言葉でまとめ、issue の本文を写さない)
- `docs/2026-11-28-research-ticket-size.md`(このリポジトリ): チケットを切りすぎない理由と、その場で進める基準の根拠
- `docs/2026-10-17-research-test-review-and-mocks.md`(このリポジトリ): ルールと例の形と、早いモックの根拠
- `~/projects/playground/reports/2026-09-21-test-review-research.md`: 完了条件を実装する側に書かせない理由(reward hacking の実証データ)
