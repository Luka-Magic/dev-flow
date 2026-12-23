#!/usr/bin/env bash
# 子から来た PR 案を、hub セッションが機械的に検証する。
#
#   check-pr.sh <リポジトリ本体のパス> <ブランチ名> [issue番号]
#
# 見るもの（1 行ずつ OK / NG で出す。NG が 1 つでもあれば終了コード 1）:
#   1 統合ブランチ   … origin/main を含んでいるか（rebase 済みか）
#   2 テストの diff  … .skip / .only / xfail / mark.skip が足されていないか
#   3 テストケース   … docs/test-cases/*.md の中身が、hub が freeze-cases.sh で凍結したものと同じか
#                      （~/.agent/test-cases/<repo>/<slug>.sha256 と突き合わせる。記録の無い古いものは、
#                       従来どおり answers/tr-*.json の再承認がその変更より新しいかを見る）
#   4 attribution    … コミット本文に Co-Authored-By / Claude-Session / Generated with [Claude Code] が無いか
#   5 UI 確認        … UI の深さが detail / full なら、このプロジェクトのこの issue の answers/ui-* があるか。
#                      深さは issue のラベル（ui:none / ui:detail / ui:full）と計画の grill の depth-ui の回答の
#                      深いほう（どちらも無い古い issue は frontend ラベルで判定）。回答の持ち主は、質問票の
#                      データ（grill-data/<題材名>.json の project と issue）で決め、無い欄は題材名
#                      （<プロジェクトの名前>-<番号>-…）で補う。名前は本体のフォルダ名・PARALLEL_PROJECT・
#                      board が付けている名前のどれでもよい。持ち主の分からない回答は数えず、NG の文に出す。
#                      回答があれば、題材ごとの質問票（grill-data/<題材名>.json）を ui-check/scripts/check-mock.py に
#                      かけ、各問にモックのリンクが無ければ NG（質問票の JSON が無い・壊れているときも NG）
#
# 環境変数: CHECK_PR_BASE（既定 origin/main）、ANSWERS_DIR（既定 ~/.agent/diagrams/answers）、
#           GRILL_DATA_DIR（既定 ANSWERS_DIR の隣の grill-data）、PARALLEL_PROJECT、BOARD_CONFIG、
#           TEST_CASES_RECORD_DIR（既定 ~/.agent/test-cases）、
#           DIAGRAMS_DIR（check-mock.py が単体 HTML を探す場所。既定 ~/.agent/diagrams）
set -uo pipefail

ROOT="${1:-}"; BRANCH="${2:-}"; ISSUE="${3:-}"
if [[ -z "$ROOT" || -z "$BRANCH" ]]; then
  sed -n '2,25p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi
BASE="${CHECK_PR_BASE:-origin/main}"
ANSWERS="${ANSWERS_DIR:-$HOME/.agent/diagrams/answers}"
CASES_RECORD="${TEST_CASES_RECORD_DIR:-$HOME/.agent/test-cases}"
ng=0

say()  { printf '%-14s %s\n' "$1" "$2"; }
okay() { say "$1" "OK${2:+ — $2}"; }
bad()  { say "$1" "NG — $2"; ng=1; }

git -C "$ROOT" rev-parse --git-dir >/dev/null 2>&1 || { echo "git リポジトリではない: $ROOT" >&2; exit 2; }
git -C "$ROOT" fetch --quiet origin >/dev/null 2>&1

REF="$BRANCH"
git -C "$ROOT" rev-parse --verify --quiet "$REF^{commit}" >/dev/null || REF="origin/$BRANCH"
if ! git -C "$ROOT" rev-parse --verify --quiet "$REF^{commit}" >/dev/null; then
  echo "ブランチが見つからない: $BRANCH（$ROOT）" >&2; exit 2
fi
if ! git -C "$ROOT" rev-parse --verify --quiet "$BASE^{commit}" >/dev/null; then
  echo "基準ブランチが見つからない: $BASE" >&2; exit 2
fi
MB="$(git -C "$ROOT" merge-base "$BASE" "$REF")"

# --- 1 統合ブランチを含むか
if git -C "$ROOT" merge-base --is-ancestor "$BASE" "$REF"; then
  okay "1 統合ブランチ" "$BASE を含む"
else
  behind="$(git -C "$ROOT" rev-list --count "$REF..$BASE" 2>/dev/null || echo '?')"
  bad "1 統合ブランチ" "$BASE より $behind コミット遅れ。子へ「git fetch origin && git rebase origin/main」を指示する"
fi

# --- 2 テストの diff に skip / only が足されていないか
test_files="$(git -C "$ROOT" diff --name-only "$MB" "$REF" \
  | grep -Ei '(^|/)(tests?|spec|__tests__)/|\.(test|spec)\.[jt]sx?$|(^|/)test_[^/]+\.py$|_test\.py$' || true)"
if [[ -z "$test_files" ]]; then
  okay "2 テスト diff" "テストファイルの変更なし"
else
  weakened="$(git -C "$ROOT" diff "$MB" "$REF" -- $test_files \
    | grep -E '^\+[^+].*(\.skip|\.only|xfail|mark\.skip|@unittest\.skip)' || true)"
  if [[ -z "$weakened" ]]; then
    okay "2 テスト diff" "skip / only / xfail の追加なし"
  else
    bad "2 テスト diff" "テストを弱めた行がある: $(head -3 <<<"$weakened" | tr '\n' ' ' | cut -c1-160)"
  fi
fi

# --- 3 テストケースが、hub の凍結したものから変わっていないか
changed_cases="$(git -C "$ROOT" diff --name-only "$MB" "$REF" -- 'docs/test-cases/*.md' || true)"
repo_name="$(basename "$(dirname "$(realpath "$(git -C "$ROOT" rev-parse --git-common-dir)")")")"
if [[ -z "$changed_cases" ]]; then
  okay "3 テストケース" "変更なし"
else
  detail=""
  while read -r f; do
    [[ -n "$f" ]] || continue
    stem="$(basename "$f" .md)"
    if ! git -C "$ROOT" cat-file -e "$REF:$f" 2>/dev/null; then
      bad "3 テストケース" "$f を消している。凍結ファイルは消さない。子へ差し戻す"
      detail=""
      break
    fi
    record="$CASES_RECORD/$repo_name/$stem.sha256"
    if [[ -f "$record" ]]; then
      want="$(cut -d' ' -f1 "$record")"
      have="$(git -C "$ROOT" show "$REF:$f" | sha256sum | cut -d' ' -f1)"
      if [[ "$want" == "$have" ]]; then
        detail+="${detail:+, }$stem: hub の凍結と一致"
        continue
      fi
      bad "3 テストケース" "$stem の中身が hub の凍結（$record）と違う。子が書き換えたか、hub の書き直しが freeze-cases.sh を通っていない"
      detail=""
      break
    fi
    # hub の記録が無い（freeze-cases.sh より前に人が承認したもの）: 従来の再承認の鍵で見る
    log="$(git -C "$ROOT" log --format='%at' "$MB..$REF" -- "$f" || true)"
    count="$(grep -c . <<<"$log" || true)"
    if git -C "$ROOT" cat-file -e "$MB:$f" 2>/dev/null; then
      modified=true                      # 元からあったファイルを触った
    else
      [[ "$count" -gt 1 ]] && modified=true || modified=false   # 固定コミット 1 本だけなら新規作成
    fi
    if ! $modified; then
      bad "3 テストケース" "$stem に hub の凍結の記録（$record）が無い。子が自分で書いたなら差し戻し、hub が freeze-cases.sh で凍結し直す（freeze-cases.sh より前に人が承認したものなら手で確かめる）"
      detail=""
      break
    fi
    # 書き換えのコミットごとに「直前のコミットより後・このコミットより前」に回答があるかを見る
    # （フックは編集時に「回答 > 最終コミット」を見る。コミット後は必ず回答の方が古くなるので、区間で照合する）
    mapfile -t times < <(tac <<<"$log")          # 古い順
    ok=true
    for ((i=1; i<${#times[@]}; i++)); do
      prev="${times[i-1]}"; cur="${times[i]}"
      [[ "$prev" =~ ^[0-9]+$ && "$cur" =~ ^[0-9]+$ ]] || { ok=false; break; }
      found=false
      for a in "$ANSWERS"/tr-"$stem"-round-*.json; do
        [[ -e "$a" ]] || continue
        m="$(stat -c %Y "$a" 2>/dev/null || echo 0)"
        if (( m > prev && m <= cur )); then found=true; break; fi
      done
      $found || { ok=false; break; }
    done
    if $ok; then
      detail+="${detail:+, }$stem: 変更あり・再承認あり"
    else
      bad "3 テストケース" "$stem を固定後に書き換えているが、直前のコミットからその書き換えまでの間に answers/tr-$stem-round-*.json の回答が無い。別 issue の質問票で承認した場合は hub が手で確かめる"
      detail=""
      break
    fi
  done <<<"$changed_cases"
  [[ -n "$detail" ]] && okay "3 テストケース" "$detail"
fi

# --- 4 コミット本文の attribution
attr="$(git -C "$ROOT" log "$MB..$REF" --format='%B' \
  | grep -E '^[ \t>]*(Co-Authored-By:|Claude-Session:)|Generated with \[Claude Code\]' || true)"
if [[ -z "$attr" ]]; then
  okay "4 attribution" "なし"
else
  bad "4 attribution" "コミット本文に $(head -1 <<<"$attr" | cut -c1-60) がある。rebase で落としてもらう"
fi

# --- 5 UI 確認: UI の深さ（issue のラベル ui:* と、計画の grill の depth-ui の回答の深いほう）で要否を決める
# 回答の持ち主（プロジェクトと番号）の見分けは ui_answers.py。このスクリプトはシンボリックリンク経由で
# 呼ばれるので、隣のファイルは実体の場所（pwd -P）から探す。
GRILL_DATA="${GRILL_DATA_DIR:-$(dirname "$ANSWERS")/grill-data}"
HERE="$(cd "$(dirname "$(realpath "$0")")" && pwd -P)"
MOCK_TOOL="$HERE/../../ui-check/scripts/check-mock.py"

# 結果は found に、失敗の理由は reason に入れる。失敗を「回答なし」と取り違えないように終了コードを返す
find_ui_answers() {
  local err status
  err="$(mktemp)"
  found="$(python3 "$HERE/ui_answers.py" "$ANSWERS" "$GRILL_DATA" "$ROOT" "$ISSUE" 2>"$err")"
  status=$?
  cat "$err" >&2
  reason="$(tail -1 "$err")"
  rm -f "$err"
  return "$status"
}

# 数えた回答（found の ui 行）の題材ごとに、質問票のモックのリンクを check-mock.py で確かめる。
# 全部通れば 0。そうでなければ 1 で、理由（回答ファイルの名前入り）を mock_reason に入れる。
check_mocks() {
  local file topic seen=" " err out status first
  mock_reason=""
  while IFS= read -r file; do
    [[ -n "$file" ]] || continue
    topic="${file%-round-*}"; [[ "$topic" == "$file" ]] && topic="${file%.json}"
    [[ "$seen" == *" $topic "* ]] && continue
    seen+="$topic "
    if [[ ! -f "$GRILL_DATA/$topic.json" ]]; then
      mock_reason+="${mock_reason:+ / }$file の質問票（$GRILL_DATA/$topic.json）が無く、モックの有無を確かめられない"
      continue
    fi
    err="$(mktemp)"
    out="$(python3 "$MOCK_TOOL" "$GRILL_DATA/$topic.json" 2>"$err")"; status=$?
    first="$(head -1 <<<"$out")"; [[ $status -ge 2 ]] && first="$(tail -1 "$err")"
    rm -f "$err"
    [[ $status -eq 0 ]] && continue
    mock_reason+="${mock_reason:+ / }$file の質問票が NG（$first）。モックのページを確かめられない。子へ差し戻す"
  done <<<"$(sed -n 's/^ui\t//p' <<<"$found")"
  [[ -z "$mock_reason" ]]
}

# UI 確認の回答があるとき、モックの検査も通って初めて OK にする。$1 は文の頭（深さの説明）
confirm_ui() {
  if check_mocks; then
    okay "5 UI 確認" "$1。$hit がある。モックのリンクあり"
  else
    bad "5 UI 確認" "$1。$mock_reason"
  fi
}

depth_rank() { case "$1" in none) echo 0 ;; detail) echo 1 ;; full) echo 2 ;; *) echo -1 ;; esac; }

if [[ -z "$ISSUE" ]]; then
  okay "5 UI 確認" "issue 番号の指定なし（省略）"
elif ! find_ui_answers; then
  bad "5 UI 確認" "回答の持ち主を調べられなかった（ui_answers.py の失敗: $reason）。手で確かめる"
else
  labels="$( (cd "$ROOT" && gh issue view "$ISSUE" --json labels --jq '.labels[].name') 2>/dev/null || true)"
  label_depth="$(sed -n 's/^ui://p' <<<"$labels" | head -1)"
  IFS=$'\t' read -r depth_file answer_depth <<<"$(sed -n 's/^depth\t//p' <<<"$found")"
  hit="$(sed -n 's/^ui\t//p' <<<"$found" | head -1)"
  unknown="$(sed -n 's/^unknown\t//p' <<<"$found" | paste -sd ' ' -)"
  missing="このプロジェクトの issue #$ISSUE の ui-* の回答が $ANSWERS に無い"
  [[ -n "$unknown" ]] && missing+="（持ち主が分からず数えなかった回答: $unknown。手で確かめる）"
  depth=""; source=""
  if [[ -n "$label_depth" ]]; then depth="$label_depth"; source="ラベル ui:$label_depth"; fi
  if [[ -n "${answer_depth:-}" ]] && (( $(depth_rank "$answer_depth") > $(depth_rank "${depth:-none}") || ${#depth} == 0 )); then
    depth="$answer_depth"; source="grill の回答 $depth_file"
  fi
  if [[ -n "$depth" ]]; then
    case "$depth" in
      none)
        okay "5 UI 確認" "UI の深さ「なし」（$source）。不要" ;;
      detail|full)
        if [[ -n "$hit" ]]; then
          confirm_ui "UI の深さ「$depth」（$source）"
        else
          bad "5 UI 確認" "UI の深さ「$depth」（$source）なのに $missing。ui-check を飛ばしている。子へ差し戻す"
        fi ;;
      *)
        bad "5 UI 確認" "UI の深さの値「$depth」が想定外（none / detail / full）。$source を手で確かめる" ;;
    esac
  elif [[ -z "$labels" ]]; then
    say "5 UI 確認" "不明 — 深さのラベルも回答も無く、gh issue view #$ISSUE も読めなかった（手で確かめる）"
  elif ! grep -qx 'frontend' <<<"$labels"; then
    # 深さを決める前に作った issue: 従来どおり frontend ラベルで判定する
    okay "5 UI 確認" "深さのラベル・回答なし・frontend ラベルなし（不要）"
  else
    if [[ -n "$hit" ]]; then
      confirm_ui "深さのラベル・回答なし・frontend ラベル"
    else
      bad "5 UI 確認" "深さのラベル・回答が無く frontend ラベルなのに $missing。ui-check を飛ばしている。子へ差し戻す"
    fi
  fi
  # 名前が足りないと、深さの回答を見落として OK に倒れうる。標準エラーだけだと気づけないので、判定の下に出す
  warning="$(sed -n 's/^warning\t//p' <<<"$found")"
  [[ -n "$warning" ]] && say "  注意" "board の名前を調べられなかった（$warning）。board の名前で書いた回答を見落としているかもしれない"
fi

echo
if [[ $ng -eq 0 ]]; then
  echo "全部 OK。PR 案をユーザーに提示してよい。"
else
  echo "NG があるので、まず子へ差し戻す。"
  exit 1
fi
