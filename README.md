# dev-flow

Claude Code 用のスキル集。計画 → 仕様 → チケット → テストケース → UI 確認 → 自律実装 → レビュー、
という開発フローを、grill-visual の質問票を使って人間の承認点を挟みながら回す。

| ディレクトリ | 役割 |
|---|---|
| `dev-flow/` | フロー全体の手順と原則。`references/` に UI の深さのラベル・モックの埋め込み・実装前の説明、`parallel/` に worktree + tmux の並列運用スクリプト |
| `test-review/` | 実装前に受け入れ基準(ルールと例)を、実装しない側(並列運用では hub)が書いて `docs/test-cases/` に凍結する。`references/` に書き方・凍結ファイルの形式 |
| `ui-check/` | テストケースの凍結後・実装前に画面のモックを確認する(UI の深さが `ui:detail` / `ui:full` の変更のみ)。`references/` にモックの作り方 |

質問票の表示と回収は [grill-visual](https://github.com/Luka-Magic/grill-visual) が担う。

## 使い方

`~/.claude/skills/` からシンボリックリンクを張る。

```bash
git clone https://github.com/Luka-Magic/dev-flow ~/ai_agent/dev-flow
for s in dev-flow test-review ui-check; do ln -s ~/ai_agent/dev-flow/$s ~/.claude/skills/$s; done
```

Claude Code で「フローで進めて」「テストケースを書いて」「UI 確認」と言えば各スキルが呼ばれる。

各スキルの `SKILL.md` は、目的・用語・手順・原則だけを短く書き、手順の中で分岐したときだけ読む詳細は `references/` に分けてある。

## 設計の要点

- /goal の自律実装ではテストが事実上の完了条件になる。だから「何をもって完成とするか」
  (テストケース)は実装しない側(並列運用では全体を見ている hub)が書いて凍結し、実装する側には書き換えさせない。
  人はテストケースを承認せず、仕様と実装前の説明で中身を確かめる
- テストケースはケースではなくルール(受け入れ基準)の単位で書き、ルールごとに例をぶら下げる
- 画面の構造が論点になったら、議論を続けずに粗いモックを 2〜3 案作って質問票に埋め込む。
  モックは使い捨てで、正は言葉(仕様)に置く
- 毎回フルでは回さない。UI モックの深さ(なし / 詳細だけ / 2段階)は、チケット分割のときに issue ごとに
  ユーザーが決め、issue のラベル(`ui:none` / `ui:detail` / `ui:full`)で示す
- 実装に入る前に、決めたことを /html の説明文書で「こうします」とまとめ、末尾の回答欄で OK をもらう
- モックは段階で粗さを変える。大枠は計画の grill で粗い静的 HTML(複数案)、
  詳細は実装前の UI 確認で開発サーバーの一時ルート(`/dev/mock/<slug>`、本物の部品)。
  一時ルートは承認後、実装に入る前に消す

背景と根拠は `docs/` の調査メモを参照。
