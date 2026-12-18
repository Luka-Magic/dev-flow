#!/usr/bin/env bash
# hub が子の作業ツリーに書いたテストケース(ルールと例)を凍結する。
#
#   freeze-cases.sh <子の作業ツリー> docs/test-cases/<slug>.md [書いた中身のファイル]
#
# 0. 3 つ目を渡したら、その中身を作業ツリーのファイルへ写す(凍結済みのファイルの書き直しは編集のフックに
#    止められるので、hub は別の場所に書いてから渡す)
# 1. 作業ツリーでそのファイルだけをコミットする(attribution 行は付けない。issue 番号があれば Refs #N)
# 2. 中身の sha256 を ~/.agent/test-cases/<repo>/<slug>.sha256 に残す。check-pr.sh 3 がこれと突き合わせる
#
# hub だけが使う。子(作業ツリーの中、または PARALLEL_ROLE=child)からは断る。
# 環境変数: TEST_CASES_RECORD_DIR(既定 ~/.agent/test-cases)
set -euo pipefail

WT="${1:-}"; FILE="${2:-}"; SRC="${3:-}"
if [[ -z "$WT" || -z "$FILE" ]]; then
  sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi
RECORD_DIR="${TEST_CASES_RECORD_DIR:-$HOME/.agent/test-cases}"

die() { echo "freeze-cases: $*" >&2; exit 1; }

# 呼んだのが子なら断る(子は凍結ファイルを自分で凍結しない)
[[ "${PARALLEL_ROLE:-}" == child ]] && die "子からは使えない(PARALLEL_ROLE=child)。flow test-request で hub に頼む"
if here_git="$(git rev-parse --git-dir 2>/dev/null)" && here_common="$(git rev-parse --git-common-dir 2>/dev/null)"; then
  [[ "$(realpath "$here_git")" == "$(realpath "$here_common")" ]] \
    || die "作業ツリー(worktree)の中からは使えない。hub(リポジトリ本体)で動かす"
fi

[[ "$FILE" =~ ^docs/test-cases/[^/]+\.md$ ]] || die "ファイルは docs/test-cases/<slug>.md の形で渡す: $FILE"
git -C "$WT" rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "git の作業ツリーではない: $WT"
if [[ -n "$SRC" ]]; then
  [[ -f "$SRC" ]] || die "中身のファイルが無い: $SRC"
  mkdir -p "$WT/$(dirname "$FILE")"
  cp -- "$SRC" "$WT/$FILE"
fi
[[ -f "$WT/$FILE" ]] || die "ファイルが無い: $WT/$FILE"

common="$(realpath "$(git -C "$WT" rev-parse --git-common-dir)")"
repo="$(basename "$(dirname "$common")")"
slug="$(basename "$FILE" .md)"
branch="$(git -C "$WT" rev-parse --abbrev-ref HEAD)"
num="$(sed -nE 's@^[a-z]+/#?([0-9]+)-.*@\1@p' <<<"$branch")"

# ほかの変更を巻き込まないよう、このファイルだけをコミットする
git -C "$WT" add -- "$FILE"
if git -C "$WT" diff --cached --quiet -- "$FILE"; then
  echo "freeze-cases: $FILE は前の凍結から変わっていない。記録だけ更新する"
else
  if git -C "$WT" cat-file -e "HEAD:$FILE" 2>/dev/null; then verb="書き直す"; else verb="凍結する"; fi
  msg="test: $slug のテストケース(ルールと例)を${verb}"
  [[ -n "$num" ]] && msg="$msg"$'\n\n'"Refs #$num"
  git -C "$WT" commit --quiet -m "$msg" -- "$FILE"
fi

mkdir -p "$RECORD_DIR/$repo"
sum="$(git -C "$WT" show "HEAD:$FILE" | sha256sum | cut -d' ' -f1)"
printf '%s  %s  %s\n' "$sum" "$branch" "$(git -C "$WT" rev-parse --short HEAD)" > "$RECORD_DIR/$repo/$slug.sha256"
echo "freeze-cases: $repo/$FILE を凍結した($(git -C "$WT" rev-parse --short HEAD))。記録: $RECORD_DIR/$repo/$slug.sha256"
