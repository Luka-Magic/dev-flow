#!/usr/bin/env bash
# 班ごとの指示文を、差し込み口を埋めて標準出力に出す。
#
#   instructions.sh <班> member <名前> <作業ツリー> <ブランチ>
#   instructions.sh <班> lead
#
# 班: dev design research test docs。文面のもとは <班>.md の「## 班員」「## リーダー」の節。
usage() {
  echo "使い方: instructions.sh <dev|design|research|test|docs> member <名前> <作業ツリー> <ブランチ>" >&2
  echo "        instructions.sh <dev|design|research|test|docs> lead" >&2
  exit 1
}

case "${1:-}" in dev|design|research|test|docs) ;; *) usage ;; esac
case "${2:-}" in
  member) [[ $# -eq 5 ]] || usage ;;
  lead)   [[ $# -eq 2 ]] || usage ;;
  *) usage ;;
esac

TEAM="$1" ROLE="$2"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/$TEAM.md"
[[ -f "$SRC" ]] || { echo "文面のもとがありません: $SRC" >&2; exit 1; }
[[ "$ROLE" == member ]] && HEADING="## 班員" || HEADING="## リーダー"

# --- 差し込む値(parallel.sh と同じ決まり) ---
ROOT="${PARALLEL_ROOT:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
PROJECT="${PARALLEL_PROJECT:-$(basename "$ROOT")}"   # board のプロジェクト名(parallel.sh と同じ既定)
TEST_CMD="${PARALLEL_TEST_CMD:-}"
[[ -z "$TEST_CMD" && -x "$ROOT/scripts/test.sh" ]] && TEST_CMD="./scripts/test.sh"
NAME="" DIR="" BRANCH="" ISSUE=""
if [[ "$ROLE" == member ]]; then
  NAME="$3" DIR="$4" BRANCH="$5"
  [[ "${NAME%%-*}" =~ ^[0-9]+$ ]] && ISSUE="${NAME%%-*}"
fi
export TI_TEAM="$TEAM" TI_ROOT="$ROOT" TI_PROJECT="$PROJECT" TI_TEST_CMD="$TEST_CMD" TI_NAME="$NAME" TI_DIR="$DIR" \
  TI_BRANCH="$BRANCH" TI_ISSUE="$ISSUE" TI_HUB="${PARALLEL_HUB:-}" TI_PARALLEL_DIR="$(dirname "$HERE")" \
  TI_GRILL_URL="${PARALLEL_GRILL_URL:-http://localhost:8787/}" TI_EXTRA="${PARALLEL_EXTRA:-}"

# 1. md から指定の節を取り出す(前後の空行は落とす)
extract() {
  awk -v heading="$HEADING" '
    /^## / { on = ($0 == heading); next }
    on { if ($0 == "") { pending++; next }
         if (started) for (; pending > 0; pending--) print ""
         pending = 0; started = 1; print }
  ' "$SRC"
}

# 2. 差し込み口を埋める。値は環境変数 TI_<名前> から読む(置換文字列に値を直接入れない)
#    {{NAME}}   … 値の差し込み
#    {{?NAME}}  … 行頭に置く。NAME が空でないときだけ、この接頭辞を取って行を残す
#    {{!NAME}}  … 行頭に置く。NAME が空のときだけ、この接頭辞を取って行を残す
fill() {
  awk '
    function val(n) { return ENVIRON["TI_" n] }
    function subst(s,   out, a, b, n) {
      out = ""
      while ((a = index(s, "{{")) > 0 && (b = index(substr(s, a), "}}")) > 0) {
        n = substr(s, a + 2, b - 3)
        out = out substr(s, 1, a - 1) val(n)
        s = substr(s, a + b + 1)
      }
      return out s
    }
    {
      line = $0
      if (match(line, /^\{\{[?!][A-Z_]+\}\}/)) {
        kind = substr(line, 3, 1); n = substr(line, 4, RLENGTH - 5)
        line = substr(line, RLENGTH + 1)
        if ((kind == "?") == (val(n) == "")) next
      }
      print subst(line)
    }
  '
}

set -o pipefail
section="$(extract)" || exit 1
[[ -n "$section" ]] || { echo "節がありません: $HEADING ($SRC)" >&2; exit 1; }
# 連続する空行は 1 つにまとめる(parallel.sh が渡す指示にかけるのと同じ)
printf '%s\n' "$section" | fill | sed '/^$/N;/^\n$/D'
