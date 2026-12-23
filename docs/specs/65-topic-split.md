# 番号の無い子の作業を、board の 1 行にまとめる(仕様)

2026-12-23。issue #65。計画の質問票 `dev-flow-65-topic-split`(ラウンド 1)で決めた内容。UI の深さは `ui:none`(画面の部品は変えない)。

## 目的

`flow` の記録と board のセッションが、同じ作業フォルダからいつも同じ題材になるようにする。
今は `flow` がブランチ名から、board がフォルダ名から題材を作るので、1 つの作業が 2 行に分かれる。

## 用語

- **題材**: board の 1 行。キーは issue 番号か、番号の無い作業の名前。
- **本体**: リポジトリの元のフォルダ。**作業ツリー**: `git worktree` で作ったフォルダ。
- **フォルダのキー**: 作業ツリーのフォルダ名を、題材に使える文字に寄せたもの(今の `sanitize_key`)。作業ツリーが本体の隣にあり、名前が `<本体の名前>-` で始まるなら、その部分を除いてから寄せる(`birdlog-ui-comments-latest` → `ui-comments-latest`)。

## 1. 題材の決め方

作業ツリーの題材は、`flow` も board も次の順で決める。

1. ブランチ名に `#N` があれば `N`
2. フォルダのキーの先頭が番号(`N-…` か `N`)なら `N`
3. フォルダのキー

| ブランチ | フォルダ | 今の `flow` | 今の board | これから(両方) |
|---|---|---|---|---|
| `feat/#65-topic-split` | `65-topic-split` | `65` | `65` | `65` |
| `chore/requirements-common` | `requirements-common` | `chore-requirements-common` | `requirements-common` | `requirements-common` |
| `chore/ui-comments-latest` | `birdlog-ui-comments-latest`(本体の隣) | `chore-ui-comments-latest` | `ui-comments-latest` | `ui-comments-latest` |
| `feat/#15-heic` | `heic` | `15` | `heic` | `15` |

- 番号で決まった題材には、今どおり issue 番号が付く。
- 決め方は 1 つの関数にまとめ、`flow` と board の両方が使う。
- 作業ツリーの中の下位のフォルダにいても、作業ツリーの根のフォルダで決める。
- フォルダのキーが空になる(使える文字が無い)ときの `flow` は、今どおりブランチ名を寄せたものを使う。

## 2. 変えないこと

- `flow` の `--topic` と `BOARD_TOPIC` は、今どおり最優先。
- 本体のフォルダは、今どおり hub の行(`_hub`)かリーダーの行(`_lead-<班>`)。本体で何のブランチを開いていても変わらない。
- プロジェクトの決め方。

## 3. board がブランチを知る方法

- 生きているセッションと、セッションがまだ無い子の窓について、作業フォルダから上へたどって作業ツリーの根を見つけ、git のファイル(`.git` と、それが指す `HEAD`)を読む。表を作るたびに読むので、git のコマンドは動かさない。
- ブランチを使うのは、その作業ツリーの本体が、board の見分けたプロジェクトの本体と同じときだけ。別のリポジトリ(`ui-comments` に対する `ui-comments-playground` など)のブランチの番号は使わず、今どおりフォルダで決める。
- 読めない・壊れている・ブランチの上にいない(rebase の途中など)ときは、ブランチが無いものとして 2 と 3 で決める。表は止めない。

## 4. すでにある記録

- 記録のファイルは、書き換えも、名前の変更も、読み替えもしない。ブランチ名で書かれた題材(`chore-…`)は、その名前の行のまま残る。
- 作業の途中で切り替わる子は、新しい記録からフォルダのキーの行に入る。古い行は PM が `flow step 完了 --topic <古い題材>` で閉じる。2026-12-23 の時点で当たるのは ai-video-editor の `chore-ui-comments` の 1 件。
- `--topic <フォルダのキー>` を付けてしのいでいる子は、付けたままでも外しても同じ行に入る。

## 5. 範囲の外と、分かっている限り

- ブランチにだけ番号がある子は、rebase の途中だけフォルダのキーの行に移る。`flow` も board も同じように移り、終われば戻る。
- 質問票だけの行(`project` はあるが番号が無いもの)の題材は変えない。

## 6. テストの入口(seam)

- `flow.main([...], cwd=…, env=…)` と、書かれた記録。本物の git の作業ツリーを一時フォルダに作って使う。
- `collect.Collector(...).inputs()` の材料を `compose.compose(data)` に渡して返る行。同じ作業ツリーで `flow` の記録とセッションが 1 行になることを確かめる。

## 7. 変えるファイル

`board/sessions.py`(決め方の関数と `locate`)、`board/flow.py`、`board/collect.py`、`board/compose.py`、git のファイルを読む小さなモジュール `board/worktree.py`(新規)、`board/README.md`、`board/tests/`。
`docs/requirements/` は無いので、要件の変更なし。
