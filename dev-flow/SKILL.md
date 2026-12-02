---
name: dev-flow
description: 新機能や大きめの変更を、計画 → 仕様 → チケット → テストレビュー → UI 確認 → 実装前の説明 → 自律実装 → レビューの順で進める開発フロー。「フローで進めて」「dev-flow で」で使う。計画の最初に UI モックとテストレビューの深さを選ぶので、小さな変更も同じ入口から軽く通せる。
---

# dev-flow

新機能や大きめの変更を、「何をもって完成とするか」を人が決めてから実装に入る開発フローである。
AI の自律実装(/goal)では、テストが事実上の完了条件になる。だから完了条件(ルールと例)だけは人がレビューし、コードは全部読まなくてよい。この考え方で全体を組んである。

## 用語

- **grill**: 計画を問い詰める質問票。grill-visual スキルでブラウザに出し、回答を自動で回収する。
- **深さ**: この題材で UI モックとテストレビューをどこまでやるか。計画の最初の 2 問で選ぶ([references/depth.md](references/depth.md))。
- **seam**: テストが叩く公開境界。HTTP の入口、CLI、公開関数など。
- **ルールと例**: 受け入れ基準の形。ルールは 1 行の業務ルール、例はそれを示す具体的なテストケース。test-review スキルが作る。
- **凍結**: 承認済みのルールと例を `docs/test-cases/<slug>.md` に保存し、実装中は編集しないこと。

## フローに乗せない変更

切るほどでもなく、すぐ取りかかれる変更は、チケットにもフローにも乗せず、その場で進める。
当たるのは、差分を 1 文で説明でき、決めることが残っておらず、すぐ取り消せる変更である(誤字、文言、名前の変更、1 か所の設定値など)。

- 始める前に、ユーザーに一言で確認する(「これはチケットにせず、今やります。よいですか」)。
- 作業が設計の判断や頼まれていない機能に広がったら止め、チケットにするかをユーザーに聞く。

条件と git の扱いは [references/ticket-size.md](references/ticket-size.md) にある。

## 手順

各ステップは「終わり」の条件を満たしてから次へ進む。
ステップに入ったら `flow step <段階>` で記録する(board の表に出る。段階は 計画・仕様・チケット・テストレビュー・UI確認・実装前の説明・実装・レビュー、マージされたら 完了)。質問票や説明の URL は `flow report "<1 行>" --link 名前=URL` で残す。質問票や説明のページを出したら、`flow report "<1 行>" --link 名前=URL` で記録するだけにする(答えはページから届く。チャットや `flow ask` で「質問票に答えて」と頼まない)。ページを作らずにユーザーへ短く確認するときだけ、`flow ask "<質問>" [--option "<選択肢>" ...]` で記録する(board の行で答えられ、答えは自分に届く)。詰まったら `flow stuck "<理由>"`、PR の案は `flow pr-draft <ファイル>` で記録する。並列運用の子は中心へ SendMessage で直接送らない(board の配達係が中心へ知らせる。`board:` で始まるメッセージは、board からのユーザーの指示・答え・承認である)。「board: ユーザーからの指示」には、返事を書いたうえで要点を `flow report "<1 行>"` で記録する(board の報告の履歴に出る)。

1. **計画**。grill-visual で問い詰める。質問票の JSON に `"kind": "計画"` を書く。ラウンド 1 の先頭 2 問で深さを選び、深さに関係なく聞ける問いを同じラウンドに続けて並べる(往復を減らすため)。画面の構造が論点になり、UI の深さが `full` なら、議論を続けずに粗いモックを質問票に埋め込む([references/mock-in-plan.md](references/mock-in-plan.md))。CONTEXT.md や ADR が要る題材は domain-modeling スキルの規律に従う。
   終わり: 深さが決まり、決めることが尽きた。
2. **仕様化**。会話を spec に合成する(mattpocock の to-spec 準拠)。seam は AI が決めて spec に書く(人には確認しない。人が分かりにくい用語のため。人から指定があれば従う)。seam は既存のものを優先し、できるだけ高い位置に置き、数は最少(理想は 1)にする。モックで決まった画面一覧・遷移・必須項目は言葉で spec に書き、モックはリンクで添える。
   終わり: spec に人の OK がある(seam は spec に書いてあればよく、OK は要らない)。
3. **チケット分割**。tracer bullet の縦切りで分ける(to-tickets 準拠)。切りすぎない。「終わったら何を見せられるか」の答えが 1 つになる単位でまとめ、分けるのは [references/ticket-size.md](references/ticket-size.md) の条件に当たるときだけにする。題材全体が 1 つのチケットで足りるなら、分割せず 1 つで進める。案を見せて、粒度(まとめるもの、分けるもの)をユーザーに確認する。git リポジトリなら issue にする。複数の issue を同時に走らせるなら [parallel/README.md](parallel/README.md) の運用に従う。git でない playground などは `<app>/docs/tickets/NN-<slug>.md` に 1 チケット 1 ファイルで置く。
   終わり: チケットが縦切りで並び、粒度にユーザーの OK があり、順番が決まった。
4. **テストレビュー**。チケットごとに、実装の前に test-review スキルを実行する。テストの深さが `full` のときのステップで、`light` と `none` の扱いは references/depth.md にある。
   終わり: 全ルールが採用になり、凍結ファイルがある。
5. **UI 確認**。UI の深さが `detail` か `full` のとき、ui-check スキルを実行する。計画で構造を見た画面は、テストレビューで仕様が変わったものだけ再提示する。「直す」が出たら、仕様 → 影響するルールと例の再承認 → モックの再提示、を両方が採用になるまで繰り返す。
   終わり: 全画面が「このまま」になった。
6. **実装前の説明**。どの深さでも行う。決めたことを html スキルで 1 枚の文書にし、末尾で「これで良いか」を聞く([references/pre-implementation-brief.md](references/pre-implementation-brief.md))。
   終わり: 「このまま進める」の回答が届いた。
7. **自律実装**。test-review が出す /goal テンプレで実行する。1 例ずつ red → green で進める(tdd スキル準拠)。承認済みの一覧があっても、テストコードは 1 例ずつ書く。テストを一括で先に生成する横切り(horizontal slicing)は、Pocock と t-wada の両系譜がアンチパターンとしている。
   終わり: 全ルールの全例が green。
8. **レビュー**。この順に見る。①テストファイルの diff(skip・削除・アサーションの弱体化がないか)。②凍結ファイルとの突合(全ルールの全例が実装されているか)。③code-review スキル。git なら PR を作り、人が承認してマージする。
   終わり: マージされた。

## 原則

- 凍結ファイル(`docs/test-cases/*.md`)は実装中に編集しない。変更が要るときは実装を止め、人に差し戻して再承認を取る。
- テストの skip・削除・アサーションの弱体化は「失敗」として扱う。/goal の完了条件文にもそう書く(test-review のテンプレに含まれる)。
- テストの実行はプロジェクトの規定に従う(playground 系は docker compose のコンテナ内)。
- 指示は許可リストで書く(「このファイルのみ編集可」)。禁止で書くより守られる。

## 参照

- [references/depth.md](references/depth.md): 深さの 2 問、選択肢ごとのフロー、推奨の目安、ラウンドの組み方
- [references/ticket-size.md](references/ticket-size.md): チケットをまとめる条件・分ける条件、その場で進める変更の条件と進め方
- [references/mock-in-plan.md](references/mock-in-plan.md): 計画の grill にモックを埋め込む段階と見せ方
- [references/pre-implementation-brief.md](references/pre-implementation-brief.md): 実装前の説明文書の中身と回答欄
- [parallel/README.md](parallel/README.md): worktree と tmux で複数 issue を同時に進める運用(強制の仕組みは parallel/enforcement.md)
- `docs/2026-11-28-research-ticket-size.md`(このリポジトリ): チケットを切りすぎない理由と、その場で進める基準の根拠
- `docs/2026-10-17-research-test-review-and-mocks.md`(このリポジトリ): ルール単位のテストレビューと、早いモックの根拠
- `~/projects/playground/reports/2026-09-21-test-review-research.md`: テストレビューが要る理由(reward hacking の実証データ)
