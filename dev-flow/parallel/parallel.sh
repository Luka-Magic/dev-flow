#!/usr/bin/env bash
# issue ごとに git worktree + tmux 窓で Claude を並列に走らせる（dev-flow の並列運用）。
#
#   parallel.sh 11-create-trip 6-hide-and-trash     # 2 本を起動
#   parallel.sh 5-empty-trip@fix                    # 不具合は @fix（ブランチ fix/#5-...）
#   parallel.sh --dry-run 11-create-trip            # 何をするか出すだけ
#   parallel.sh --status                            # 動いている子・状態・停滞・空き枠・Todo の候補を出す
#   parallel.sh --team <班> 12-logo                 # 班を決めて起動する（dev / design / research / test / docs。1 回の起動の全部の名前に効く）
#   parallel.sh --max [--team <班>]                 # 同時に動かす子の数と、その出所を出す（既定 dev。--team は --max の前でもよい）
#   parallel.sh --force 5-empty-trip@fix            # 上限を超えて起動する（普段は使わない）
#   parallel.sh --lead <班>                         # 班のリーダーを起動する（本体で、tmux の窓 <班>-lead。--new / --no-attach / --dry-run を付けられる）
#   parallel.sh --cleanup 11                        # 済んだ子を片付ける（窓・作業ツリー・ブランチ。確かめに落ちたら何もしない）
#   parallel.sh --dry-run --cleanup 11-create-trip  # 確かめだけして、消すものを出す
#
# 設定は環境変数（プロジェクト用の薄いラッパーから export する。例: ~/bin/birdlog-parallel.sh）:
#   PARALLEL_ROOT       リポジトリ本体（既定: cwd の git toplevel）
#   PARALLEL_SESSION    tmux セッション名（既定: ROOT のディレクトリ名）
#   PARALLEL_PROJECT    board のプロジェクト名（既定: ROOT のディレクトリ名。英数字と - _ だけ、80 字まで。使えない名前なら止まる）。
#                       board の設定の読み先・子の BOARD_PROJECT・質問票の project に使う。tmux のセッション名とは別
#   PARALLEL_HUB        hub（PM）セッションの名前（決まりは <repo>-hub。空なら報告の段落を省く。リーダーの名前もここから決まる）
#   PARALLEL_MODEL      子セッションのモデル（既定 opus[1m]。hub が Fable でも子は Opus）
#   PARALLEL_LEAD_MODEL リーダーのモデル（無ければ PARALLEL_MODEL、それも無ければ opus[1m]）
#   PARALLEL_GRILL_URL  質問票を出す URL の根（例 http://host:8374/。空なら http://localhost:8787/）
#   PARALLEL_TEST_CMD   テストの実行方法（既定: scripts/test.sh があればそれ）
#   PARALLEL_EXTRA      プロンプト末尾に足す行（プロジェクト固有の注意）
#   PARALLEL_AGENT      開発班の子の agent 定義名（既定 issue-worker。ROOT/.claude/agents/ に無ければ班の文面 teams/dev.md。ほかの班は常に班の文面）
#   PARALLEL_MAX        同時に動かす開発班の子の上限（既定 5）。超えるときは起動しない。ほかの班には効かない
#                       board で決めた数（${BOARD_ROOT:-~/.agent/devflow}/settings/<プロジェクト名>.json の max_children_<班>。
#                       開発班は max_children_dev が無いときだけ古い max_children）があれば、そちらが優先。ほかの班の既定は 2
#   PARALLEL_BOARD      GitHub Projects の "owner/番号"（--status で Todo の候補を出すのに使う）
#   PARALLEL_WORKTREE_DIR 作業ツリーの置き場所（既定 ROOT/.claude/worktrees。ROOT/scripts/worktree.sh があり未設定なら従来どおり隣）
#   PARALLEL_STALL      入力待ちが何分続いたら停滞★にするか（既定 10。watch.sh と共通）
#   PARALLEL_BASE       統合ブランチ（既定: origin/HEAD の指す先、無ければ main）。--cleanup が「入っているか」を見る先
#   PARALLEL_LEAN       1（既定）なら子を軽く起動する: MCP を読まない・下の設定で要らないプラグインを切る・下のツールを外す。0 で素の起動
#   PARALLEL_CHILD_SETTINGS 子に --settings で渡す設定（既定: この隣の child-settings.json。要らないプラグインの enabledPlugins: false）
#   PARALLEL_PERSONA    子の性格 "<口調>:<性格の説明>"（口調は polite / cheerful / cool / careful / hot / kansai / logical / mellow / senior / sleepy。説明は省けて 120 字まで。" ` $ \ と制御文字は使えない）。
#                       あるときだけ、指示の末尾に flow persona / flow say の決まりを足す（無ければ指示は今までと同じ）。
#                       1 回の起動の子すべてに同じ性格が付くので、性格を変えるなら 1 本ずつ起動する
#   PARALLEL_CHILD_DISALLOW 子から外すツール（カンマ区切り。既定 Artifact 系と Workflow。
#                       MCP を切ると claude-artifacts の代わりに組み込みの Artifact（定義が大きい）が出るため）
#
# 子には PARALLEL_ROLE=child・PARALLEL_TEAM（班）・PARALLEL_HUB が環境変数で渡る（.claude/hooks が役割判定と報告先に使う）。
# 子の報告先（指示の中の名前と PARALLEL_HUB）は、tmux のセッションに窓 <班>-lead があれば班のリーダー、無ければ PARALLEL_HUB。
#
# 班の決め方: --team <班> → issue の team:<班> ラベル（5 班のどれか。最初のもの） → dev。番号の無い雑務は gh を呼ばず dev。
#   ラベルが読めない（gh が失敗）とき、--team が無ければ何も起動せず終了 1（--dry-run だけは「読めない」と出して dev で続ける）。
#   起動の直前に、作業ツリーで flow team <班> を実行して記録する（失敗しても警告して続ける）。
# 窓の名前: 開発班は <番号>（雑務は名前の最初の - まで）、ほかの班は <班>-<番号>（例 design-12。雑務は docs-chore）。
#   同じ名前の窓がもうあれば名前全体（13-api / design-12-logo）にする。
# 班ごとの枠: 動いている子は窓の名前（design- / research- / test- / docs- で始まればその班、ほかは dev）で数え、
#   班ごとに「動いている数 + この起動で足す数 ≤ 枠」を見る。1 つの班でも超えれば何も起動しない（--force で無視、--dry-run は止めない）。
#   --status は班ごとに「動いている子: n / 上限 m」と「空き枠: k」を出す（dev は必ず、ほかの班は子がいるときだけ）。
#   開発以外の班の子の指示は班の文面で、1 行目のすぐ後に「班: <班>」の行が入る。
#   窓の名前が <班>-lead になる雑務の名前は、リーダーの窓と紛れるので起動を断る。
#
# 班のリーダー（--lead）: 名前は PARALLEL_HUB の末尾の -hub を取って -<班>-lead を付けたもの（例 myapp-design-lead）。
#   本体で hub-session.py <名前> --window <班>-lead を実行する（開き直し・二重起動の扱いと終了コードは hub と同じ）。
#   PARALLEL_ROLE=lead・PARALLEL_TEAM・PARALLEL_HUB（PM のまま）・BOARD_PROJECT を渡し、班の文面（teams/instructions.sh <班> lead）を
#   --append-system-prompt で渡す。最初の指示は打たない。リーダーは班の枠にも動いている子の数にも数えない。
#   起動する名前・--team・--status・--max は一緒に使えない。PARALLEL_HUB が空なら起動しない。
# 作業ツリーは ROOT/scripts/worktree.sh があればそれで、無ければ git worktree add で作る。
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=state.sh
source "$HERE/state.sh"

ROOT="${PARALLEL_ROOT:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
NAME_BASE="$(basename "$ROOT")"
PROJECT="${PARALLEL_PROJECT:-$NAME_BASE}"
# PARALLEL_PROJECT があるときだけ検査する（フォルダ名は今までどおり検査しない）。board の records.KEY_RE と同じ
if [[ -n "${PARALLEL_PROJECT:-}" && ! "$PARALLEL_PROJECT" =~ ^[A-Za-z0-9_-]{1,80}$ ]]; then
  echo "PARALLEL_PROJECT が使えません: '$PARALLEL_PROJECT'（英数字と - _ だけ、1〜80 字）" >&2; exit 1
fi
SESSION="${PARALLEL_SESSION:-$NAME_BASE}"
HUB="${PARALLEL_HUB:-}"
MODEL="${PARALLEL_MODEL:-opus[1m]}"
GRILL_URL="${PARALLEL_GRILL_URL:-http://localhost:8787/}"
TEST_CMD="${PARALLEL_TEST_CMD:-}"
[[ -z "$TEST_CMD" && -x "$ROOT/scripts/test.sh" ]] && TEST_CMD="./scripts/test.sh"
EXTRA="${PARALLEL_EXTRA:-}"
AGENT="${PARALLEL_AGENT:-issue-worker}"
WORKTREE_GIVEN="${PARALLEL_WORKTREE_DIR:-}"
WORKTREE_DIR="${PARALLEL_WORKTREE_DIR:-$ROOT/.claude/worktrees}"   # 作業ツリーの置き場所。.gitignore と .dockerignore で除外する
export PARALLEL_WORKTREE_DIR="$WORKTREE_DIR"
MAX="${PARALLEL_MAX:-5}"; MAX_FROM="PARALLEL_MAX"; [[ -z "${PARALLEL_MAX:-}" ]] && MAX_FROM="既定"
SLOTS_FILE="${BOARD_ROOT:-$HOME/.agent/devflow}/settings/$PROJECT.json"
# board の設定から班の数を読む（無ければ空）。キーは閉じの引用符まで合わせる（"max_children" は "max_children_dev" に当たらない）
board_count() {
  [[ -f "$SLOTS_FILE" ]] || return 0
  grep -oE "\"$1\"[[:space:]]*:[[:space:]]*[0-9]+" "$SLOTS_FILE" | grep -oE '[0-9]+$' | head -1 || true
}
board_max="$(board_count max_children_dev)"
[[ -z "$board_max" ]] && board_max="$(board_count max_children)"   # 古いキーは開発班の数
[[ -n "$board_max" ]] && { MAX="$((10#$board_max))"; MAX_FROM="board の設定"; }
BOARD="${PARALLEL_BOARD:-}"
export PARALLEL_STALL="${PARALLEL_STALL:-10}"
LEAN="${PARALLEL_LEAN:-1}"
CHILD_SETTINGS="${PARALLEL_CHILD_SETTINGS:-$HERE/child-settings.json}"
CHILD_DISALLOW="${PARALLEL_CHILD_DISALLOW:-Artifact,ArtifactComments,ArtifactData,ArtifactCheck,Workflow}"
lean_flags=""; lean_args=()   # lean_flags は send-keys の起動行用（引用済みの 1 つの文字列）、lean_args は argv 用
if [[ "$LEAN" == 1 ]]; then
  # 子の毎回の読み直しを減らす。
  # --disallowedTools は後ろの引数を飲み込むので、起動行では必ず --model より前に置く
  [[ -f "$CHILD_SETTINGS" ]] || { echo "子の設定が見つかりません: $CHILD_SETTINGS（PARALLEL_LEAN=0 で素の起動）" >&2; exit 1; }
  lean_args=(--strict-mcp-config --settings "$CHILD_SETTINGS")
  [[ -n "$CHILD_DISALLOW" ]] && lean_args+=(--disallowedTools "$CHILD_DISALLOW")
  lean_flags="$(printf '%q ' "${lean_args[@]}")"; lean_flags="${lean_flags% }"
fi
PERSONA="${PARALLEL_PERSONA:-}"
PERSONA_TONE="${PERSONA%%:*}"; PERSONA_NOTE=""
PERSONA_MAX_NOTE=120   # board/persona.py の MAX_NOTE と同じ
if [[ -n "$PERSONA" ]]; then
  case "$PERSONA_TONE" in
    polite|cheerful|cool|careful|hot|kansai|logical|mellow|senior|sleepy) ;;
    *) echo "PARALLEL_PERSONA の口調が違います: '$PERSONA_TONE'（使えるもの: polite / cheerful / cool / careful / hot / kansai / logical / mellow / senior / sleepy）" >&2; exit 1 ;;
  esac
  [[ "$PERSONA" == *:* ]] && PERSONA_NOTE="${PERSONA#*:}"
  if [[ "$PERSONA_NOTE" == *[[:cntrl:]\"\`\$\\]* ]]; then
    echo "PARALLEL_PERSONA の性格の説明に \" \` \$ \\ と制御文字（改行・タブなど）は使えません" >&2; exit 1
  fi
  read -r -a _words <<<"$PERSONA_NOTE"; PERSONA_NOTE="${_words[*]:-}"   # 空白を 1 つにまとめる（flow と同じ）
  _len="$(LC_ALL=C.UTF-8; echo "${#PERSONA_NOTE}")"                     # 文字数で数える（UTF-8 が無ければバイト数で厳しめ）
  if (( _len > PERSONA_MAX_NOTE )); then
    echo "PARALLEL_PERSONA の性格の説明は ${PERSONA_MAX_NOTE} 字まで（${_len} 字ある）" >&2; exit 1
  fi
fi
DRY=false; FORCE=false; SHOW_MAX=false; TEAM_OPT=""; LEAD=false; LEAD_TEAM=""; LEAD_ARGS=()
while [[ "${1:-}" == --* ]]; do
  case "$1" in
    --dry-run) DRY=true ;;
    --force) FORCE=true ;;
    --status) STATUS=true ;;
    --max) SHOW_MAX=true ;;
    --lead) [[ $# -ge 2 ]] || { echo "--lead には班が要る（dev / design / research / test / docs）" >&2; exit 1; }; LEAD=true; LEAD_TEAM="$2"; shift ;;
    --new|--no-attach) LEAD_ARGS+=("$1") ;;
    --team) [[ $# -ge 2 ]] || { echo "--team には班が要る（dev / design / research / test / docs）" >&2; exit 1; }; TEAM_OPT="$2"; shift ;;
    --cleanup) CLEANUP=true ;;
    *) echo "知らないオプション: $1" >&2; exit 1 ;;
  esac
  shift
done
for _arg in "$@"; do   # 名前の後ろに置いた --lead も、起動する名前と一緒なので断る
  [[ "$_arg" != --lead ]] || { echo "--lead は起動する名前と一緒に使えません" >&2; exit 1; }
done
if ! $LEAD && (( ${#LEAD_ARGS[@]} > 0 )); then
  echo "${LEAD_ARGS[*]} は --lead <班> と一緒のときだけ使えます" >&2; exit 1
fi
TEAMS_ALL=(dev design research test docs)
is_team() { local t; for t in "${TEAMS_ALL[@]}"; do [[ "$t" == "$1" ]] && return 0; done; return 1; }
if [[ -n "$TEAM_OPT" ]] && ! is_team "$TEAM_OPT"; then
  echo "知らない班: '$TEAM_OPT'（使えるもの: dev / design / research / test / docs）" >&2; exit 1
fi
TEAM="${TEAM_OPT:-dev}"

lead_name() { echo "${HUB%-hub}-$1-lead"; }   # 班のリーダーのセッション名（窓の名前は <班>-lead）

# --lead: 班のリーダーを、本体の tmux の窓 <班>-lead で起動する（hub-session.py。終了コードはそのまま返る）
start_lead() {
  local team="$LEAD_TEAM" name model prompt py
  is_team "$team" || { echo "知らない班: '$team'（使えるもの: dev / design / research / test / docs）" >&2; exit 1; }
  if [[ $# -gt 0 || -n "$TEAM_OPT" || "${STATUS:-false}" == true ]] || $SHOW_MAX; then
    echo "--lead は起動する名前・--team・--status・--max と一緒に使えません" >&2; exit 1
  fi
  [[ -n "$HUB" ]] || { echo "PARALLEL_HUB（PM の名前）が空なので、リーダーの名前が決まりません" >&2; exit 1; }
  name="$(lead_name "$team")"
  model="${PARALLEL_LEAD_MODEL:-$MODEL}"
  prompt="$(PARALLEL_ROOT="$ROOT" PARALLEL_PROJECT="$PROJECT" PARALLEL_HUB="$HUB" PARALLEL_GRILL_URL="$GRILL_URL" \
    PARALLEL_TEST_CMD="$TEST_CMD" PARALLEL_EXTRA="$EXTRA" bash "$HERE/teams/instructions.sh" "$team" lead)" \
    || { echo "リーダーの文面を作れないので、起動しません" >&2; exit 1; }
  py=(python3 "$HERE/hub-session.py" "$name" --window "$team-lead" ${LEAD_ARGS[@]+"${LEAD_ARGS[@]}"})
  # --disallowedTools は後ろの引数を飲み込むので、--model より前に置く
  local claude_args=(${lean_args[@]+"${lean_args[@]}"} --model "$model" --append-system-prompt)
  export PARALLEL_ROLE=lead PARALLEL_TEAM="$team" PARALLEL_HUB="$HUB" BOARD_PROJECT="$PROJECT" PARALLEL_SESSION="$SESSION"
  # この上で既定を入れた作業ツリーの置き場所は、リーダーの窓へ持ち込まない（指定があったときだけ渡る）
  [[ -n "$WORKTREE_GIVEN" ]] || unset PARALLEL_WORKTREE_DIR
  cd "$ROOT"
  if $DRY; then
    echo "  + (cd $ROOT && PARALLEL_ROLE=lead PARALLEL_TEAM=$team PARALLEL_HUB=$HUB BOARD_PROJECT=$PROJECT ${py[*]} $(printf '%q ' "${claude_args[@]}")\"\$(teams/instructions.sh $team lead)\")"
    exec "${py[@]}" --dry-run "${claude_args[@]}" "$prompt"
  fi
  exec "${py[@]}" "${claude_args[@]}" "$prompt"
}
$LEAD && start_lead "$@"
# 班の枠と出所。開発班は上の MAX、ほかの班は board の数 → 既定 2（PARALLEL_MAX は効かない）
team_slot() {
  local v
  [[ "$1" == dev ]] && { echo "${MAX}（${MAX_FROM}）"; return 0; }
  v="$(board_count "max_children_$1")"
  if [[ -n "$v" ]]; then echo "$((10#$v))（board の設定）"; else echo "2（既定）"; fi
}
team_limit() { local s; s="$(team_slot "$1")"; echo "${s%%（*}"; }
$SHOW_MAX && { team_slot "$TEAM"; exit 0; }

# 窓の名前から班を見分ける（design- / research- / test- / docs- で始まればその班、それ以外は dev）
window_team() {
  case "$1" in
    design-*|research-*|test-*|docs-*) echo "${1%%-*}" ;;
    *) echo dev ;;
  esac
}

# issue のラベルから班を読む。班が決まれば班を出して 0、ラベルに班が無ければ何も出さず 0、gh が失敗したら 1
label_team() {
  local num="$1" names label
  names="$(cd "$ROOT" && gh issue view "$num" --json labels --jq '.labels[].name' 2>/dev/null)" || return 1
  while IFS= read -r label; do
    [[ "$label" == team:* ]] && is_team "${label#team:}" && { echo "${label#team:}"; return 0; }
  done <<<"$names"
  return 0
}

# 名前の班を決める: --team → ラベル → dev。ラベルが読めなければ "?"（呼び出し側が扱う）
team_for() {
  local name="$1" num="${1%%-*}" t
  [[ -n "$TEAM_OPT" ]] && { echo "$TEAM_OPT"; return 0; }
  [[ "$num" =~ ^[0-9]+$ ]] || { echo dev; return 0; }
  t="$(label_team "$num")" || { echo "?"; return 0; }
  echo "${t:-dev}"
}

# 子の窓（「番号:名前」）。watch と、作業ツリー（../<repo>-* か $PARALLEL_WORKTREE_DIR/*）にいない窓は数えない
running() { child_windows "$SESSION" "$ROOT" || true; }   # セッションが無いとき tmux が 1 で終わっても止まらない

count_in_team() {   # count_in_team <班> … 動いている子（running の窓）のうち、その班の数
  local t="$1" n=0 idx name
  while IFS=: read -r idx name; do
    [[ -n "$name" && "$(window_team "$name")" == "$t" ]] && n=$((n+1))
  done < <(running)
  echo "$n"
}

declare -A TEAM_NAMES=([dev]=開発班 [design]=デザイン班 [research]=調査班 [test]=テスト班 [docs]=文書班)   # board/teams.py の NAMES と同じ

# 班ごとの「動いている子: n / 上限 m」。dev は必ず、ほかの班は子がいるときだけ
status_counts() {
  local t n
  for t in "${TEAMS_ALL[@]}"; do
    n="$(count_in_team "$t")"
    [[ "$t" == dev ]] || (( n > 0 )) || continue
    echo "動いている子: ${n} / 上限 $(team_limit "$t")（${TEAM_NAMES[$t]} $t）"
  done
}
status_vacancies() {
  local t n limit
  for t in "${TEAMS_ALL[@]}"; do
    n="$(count_in_team "$t")"
    [[ "$t" == dev ]] || (( n > 0 )) || continue
    limit="$(team_limit "$t")"
    echo "空き枠: $(( limit > n ? limit - n : 0 ))（${TEAM_NAMES[$t]} $t）"
  done
}

if [[ "${STATUS:-false}" == true ]]; then
  lines="$(running)"
  status_counts
  stalled=0
  while IFS=: read -r idx name; do
    [[ -n "$name" ]] || continue
    st="$(state_of "$(pane_text "$SESSION" "$idx")")"
    mins="$(idle_minutes "$SESSION" "$name" "$st")"
    label="$st"
    [[ "$st" == "入力待ち" && "$mins" -gt 0 ]] && label="$st ${mins} 分"
    mark="$(stall_mark "$mins")"
    [[ -n "$mark" ]] && stalled=$((stalled+1))
    printf '  %-3s %-24s %s%s\n' "$idx" "$name" "$label" "$mark"
  done <<<"$lines"
  status_vacancies
  (( stalled > 0 )) && echo "停滞★ が ${stalled} 件（入力待ちが ${PARALLEL_STALL} 分以上）。ユーザーに報告する"
  if [[ -n "$BOARD" ]]; then
    echo "Todo の候補（Milestone → 番号順。上から起動する）:"
    gh project item-list "${BOARD#*/}" --owner "${BOARD%/*}" --format json --limit 100 \
      --jq '.items[]|select(.status=="Todo" and .content.number!=null)|"  #\(.content.number)\t\(.milestone.title // "-")\t\(.content.title)"' \
      | sort -t$'\t' -k2,2 -k1.4n
  fi
  exit 0
fi
# ---- 片付け（--cleanup <番号> | <番号>-<slug> ...）----
# 済んだ子の窓・作業ツリー・ブランチを消す。次のどれかに落ちたら、その子には何もしない:
#   作業ツリーが 1 つに決まらない / 未コミットの変更がある / 統合ブランチに入っていないコミットがある
#   （squash などで履歴が違うときは、同じ先頭コミットの PR がマージ済みなら入っているとみなす）
# --force は効かない（確かめを飛ばす道は作らない。入れずに捨てる作業は手で消す）。
cleanup_one() {
  local arg="$1" dir="" name branch head base="origin/$BASE" merged="" squash=false
  local -a found=()
  if [[ -d "$WORKTREE_DIR/$arg" ]]; then found=("$WORKTREE_DIR/$arg")
  elif [[ -d "$(dirname "$ROOT")/$NAME_BASE-$arg" ]]; then found=("$(dirname "$ROOT")/$NAME_BASE-$arg")
  else
    local d
    for d in "$WORKTREE_DIR/$arg"-* "$(dirname "$ROOT")/$NAME_BASE-$arg"-*; do [[ -d "$d" ]] && found+=("$d"); done
  fi
  if (( ${#found[@]} != 1 )); then
    echo "✗ $arg: 作業ツリーが 1 つに決まりません（見つかった数: ${#found[@]}）。<番号>-<slug> で指定してください" >&2; return 1
  fi
  dir="$(realpath "${found[0]}")"; name="$(basename "$dir")"
  [[ "$dir" == "$(realpath "$ROOT")" ]] && { echo "✗ $arg: リポジトリ本体は片付けません" >&2; return 1; }
  git -C "$dir" rev-parse --git-dir >/dev/null 2>&1 || { echo "✗ $name: git の作業ツリーではありません: $dir" >&2; return 1; }
  branch="$(git -C "$dir" branch --show-current)"; head="$(git -C "$dir" rev-parse HEAD)"

  if [[ -n "$(git -C "$dir" status --porcelain)" ]]; then
    echo "✗ $name: 未コミットの変更があります。何もしません" >&2
    git -C "$dir" status --short | head -5 >&2; return 1
  fi
  if ! git -C "$dir" merge-base --is-ancestor "$head" "$base" 2>/dev/null; then
    [[ -n "$branch" ]] && merged="$(cd "$ROOT" && gh pr list --head "$branch" --state merged --json number,headRefOid \
      --jq ".[]|select(.headRefOid==\"$head\")|.number" 2>/dev/null | head -1 || true)"
    if [[ -z "$merged" ]]; then
      echo "✗ $name: $base に入っていないコミットがあります（同じ先頭コミットのマージ済み PR も無い）。何もしません" >&2
      git -C "$dir" log --oneline "$base..$head" | head -5 >&2; return 1
    fi
    squash=true
  fi

  # この作業ツリーにいる窓（名前ではなく、窓の中の場所で探す）
  local -a wins=()
  local wid path self=""
  [[ -n "${TMUX_PANE:-}" ]] && self="$(tmux display-message -p -t "$TMUX_PANE" '#{window_id}' 2>/dev/null || true)"
  while read -r wid path; do
    [[ -n "$wid" && -n "$path" ]] || continue
    path="$(realpath -m "$path")"
    [[ "$path" == "$dir" || "$path" == "$dir"/* ]] || continue
    [[ "$wid" == "$self" ]] && { echo "✗ $name: いまこのコマンドを打っている窓が、その作業ツリーの中です。外から打ってください" >&2; return 1; }
    [[ " ${wins[*]:-} " == *" $wid "* ]] || wins+=("$wid")
  done < <(tmux list-panes -s -t "$SESSION" -F '#{window_id} #{pane_current_path}' 2>/dev/null || true)

  echo "片付けます: $name（ブランチ ${branch:-なし}、$( $squash && echo "PR #$merged がマージ済み" || echo "$base に入っている" )）"
  local w
  for w in "${wins[@]:-}"; do [[ -n "$w" ]] && crun tmux kill-window -t "$w"; done
  if [[ -x "$ROOT/scripts/worktree.sh" ]]; then crun_in "$ROOT" ./scripts/worktree.sh --remove "$name"
  else crun git -C "$ROOT" worktree remove "$dir"; fi
  if [[ -n "$branch" ]] && { $DRY || git -C "$ROOT" show-ref --verify --quiet "refs/heads/$branch"; }; then
    crun git -C "$ROOT" branch "$( $squash && echo -D || echo -d )" "$branch"
  fi
  # リモートに同じ先頭のまま残っていれば消す（先へ進んでいたら触らない）
  if [[ -n "$branch" && "$(git -C "$ROOT" rev-parse -q --verify "refs/remotes/origin/$branch" 2>/dev/null || true)" == "$head" ]]; then
    crun git -C "$ROOT" push origin --delete "$branch"
  fi
  echo "  済み: $name"
}
crun() { if $DRY; then printf '  +'; printf ' %q' "$@"; echo; else "$@"; fi; }
crun_in() { local d="$1"; shift; if $DRY; then printf '  + (cd %q &&' "$d"; printf ' %q' "$@"; echo ')'; else (cd "$d" && "$@"); fi; }

if [[ "${CLEANUP:-false}" == true ]]; then
  [[ $# -gt 0 ]] || { echo "使い方: parallel.sh [--dry-run] --cleanup <番号>|<番号>-<slug> ..." >&2; exit 1; }
  BASE="${PARALLEL_BASE:-$(git -C "$ROOT" symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#^origin/##' || true)}"
  BASE="${BASE:-main}"
  git -C "$ROOT" fetch -q --prune origin || { echo "origin を取り込めません。何もしません" >&2; exit 1; }
  rc=0
  for arg in "$@"; do cleanup_one "$arg" || rc=1; done
  exit "$rc"
fi
[[ $# -gt 0 ]] || { sed -n '2,/^set -/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0; }

# 起動する名前ごとの班を先に決める。ラベルが読めない名前（"?"）があれば、本番では何も起動しない
LAUNCH_TEAMS=(); unreadable=()
for arg in "$@"; do
  t="$(team_for "${arg%@fix}")"
  [[ "$t" == "?" ]] && unreadable+=("#${arg%%-*}")
  LAUNCH_TEAMS+=("$t")
done
if (( ${#unreadable[@]} > 0 )) && ! $DRY; then
  echo "issue ${unreadable[*]} のラベルが読めないので、班が決まりません。何も起動しません。" >&2
  echo "--team <班> を付ければ起動できます（班: ${TEAMS_ALL[*]}）。" >&2
  exit 1
fi

check_slots() {     # 1 つの班でも「動いている + 足す」が枠を超えれば、何も起動せず 1 で返る
  local t x add used limit bad=0
  for t in "${TEAMS_ALL[@]}"; do
    add=0; for x in "${LAUNCH_TEAMS[@]}"; do [[ "$x" == "$t" ]] && add=$((add+1)); done
    (( add > 0 )) || continue
    used="$(count_in_team "$t")"; limit="$(team_limit "$t")"
    if (( used + add > limit )); then
      echo "${t} 班の子の上限 ${limit} を超えます（動いている: ${used}、起動しようとした: ${add}）。" >&2
      bad=1
    fi
  done
  return "$bad"
}
window_base() { local name="$1" team="$2"; [[ "$team" == dev ]] && echo "${name%%-*}" || echo "$team-${name%%-*}"; }

# 班員の窓が <班>-lead になる名前は、リーダーと紛れる（配達の行き先・数え方が狂う）ので、何も作る前に断る
# 窓の名前の決まりは window_name_for と同じ。taken はこの起動で先に使う窓
check_window_names() {
  local i=0 arg name team base win taken
  taken="$(tmux list-windows -t "$SESSION" -F '#{window_name}' 2>/dev/null || true)"
  for arg in "$@"; do
    name="${arg%@fix}"; team="${LAUNCH_TEAMS[$i]}"; i=$((i+1))
    [[ "$team" == "?" ]] && team=dev
    base="$(window_base "$name" "$team")"; win="$base"
    if grep -qx -- "$base" <<<"$taken"; then
      [[ "$team" == dev ]] && win="$name" || win="$team-$name"
    fi
    if is_lead_window "$win"; then
      echo "$name は窓の名前が $win になり、班のリーダーの窓と紛れるので起動しません。名前を変えてください" >&2
      return 1
    fi
    taken="$taken"$'\n'"$win"
  done
}

if ! $FORCE && ! $DRY && ! check_slots; then
  echo "PR が出て CI が green になった子を片付けてから起動するか、--force を付けてください。" >&2
  exit 1
fi

check_window_names "$@" || exit 1

run() { $DRY && echo "  + $*" || eval "$@"; }

branch_for() {
  local name="$1" fix="$2"
  if [[ "$name" =~ ^[0-9]+- ]]; then $fix && echo "fix/#$name" || echo "feat/#$name"
  else echo "chore/$name"; fi
}

make_worktree() {
  local name="$1" fix="$2" dir="$3"
  if [[ -x "$ROOT/scripts/worktree.sh" ]]; then
    run "(cd '$ROOT' && ./scripts/worktree.sh '$name' $($fix && echo --fix))"
  else
    run "git -C '$ROOT' worktree add '$dir' -b '$(branch_for "$name" "$fix")'"
  fi
}

# 窓名（window_base は上）: 開発班は issue 番号（雑務は名前の最初の - まで）、ほかの班は <班>-<番号>。
# すでに同じ名前の窓があれば、名前全体（<番号>-<slug> / <班>-<番号>-<slug>）を使って衝突を避ける
window_name_for() {
  local name="$1" team="$2" win
  win="$(window_base "$name" "$team")"
  if tmux list-windows -t "$SESSION" -F '#{window_name}' 2>/dev/null | grep -qx -- "$win"; then
    [[ "$team" == dev ]] && echo "$name" || echo "$team-$name"
  else
    echo "$win"
  fi
}

# 起動の直前に、作業ツリーで flow team を実行して班を記録する。失敗しても起動は続ける
FLOW_PY="$(cd "$HERE" && pwd -P)/../../board/flow.py"
record_team() {
  local dir="$1" team="$2"
  if $DRY; then
    echo "  + flow team $team（作業ツリー $dir で BOARD_PROJECT=$PROJECT）"
  elif ! (cd "$dir" && BOARD_PROJECT="$PROJECT" python3 "$FLOW_PY" team "$team") >/dev/null; then
    echo "警告: flow team $team の記録に失敗しました（$dir）。起動は続けます" >&2
  fi
}

kickoff_for() {
  local name="$1" dir="$2" branch="$3" num="${1%%-*}"
  local issue_ref=""
  [[ "$num" =~ ^[0-9]+$ ]] && issue_ref="$num"
  cat <<PROMPT
作業ツリー: $dir / ブランチ: $branch$( [[ -n "$issue_ref" ]] && echo " / issue: #$issue_ref" || echo " / 雑務（issue なし）: $name" )
$( [[ -n "$REPORT_TO" ]] && echo "報告先のセッション: 「$REPORT_TO」（SendMessage で直接は送らない。flow の記録を board が届ける）" )
質問票 (grill-visual) の URL は $GRILL_URL 配下で出す
質問票 (grill-visual) の JSON には "project": "$PROJECT" を書く（board の行に返事待ちを付けるため）
進み具合は flow コマンドで記録する（直接は送らない。board の画面に出る）。この決まりは agent 定義の「報告」より優先する:
  段階が変わったら flow step <段階> / 区切りの報告は flow report "<1 行>"（質問票を出したら --link 質問票=<URL> を添える）
  質問票の回答を受け取ったら flow report "回答を受け取った（topic・ラウンド）"
  返答のたびに（少なくとも段階の変わり目と詰まったとき）flow status <ok|stuck> [--mood good|unsure|tired] [--note "<一言 60 字まで>"] でいまの調子を記録する（flow stuck の代わりではない）
  報告先へ SendMessage で直接送らない。「詰まった」は flow stuck "<理由>" --kind user|team|cross（user=ユーザーにしか決められない / team=班の中で解ける / cross=班をまたぐ。付け忘れはリーダーが仕分ける）、「PR 案」は flow pr-draft <ファイル> で記録する（board の配達係が報告先へ知らせる）
  board: で始まるメッセージは board から届く（ユーザーの指示・答え・承認、詰まったへの返事）
  質問票や説明のページを出したら flow report --link で記録するだけ（答えはページから届く。「質問票に答えて」と頼まない）
  ページを作らずに短く確認するときだけ flow ask "<質問>" [--option "<選択肢>" ...] で記録する（board で答えられ、答えはあなたに届く。届かなければ flow answers）
  ユーザーの指示や判断を待って止まるときは、必ず flow ask で記録する（flow report に書いただけでは、だれにも届かない）
  質問票・説明の回答が届いたのに止まっていると、board から「回答が届いている。<ファイル> を読んで続けて」と届く。そのときは読んで続ける
$( [[ -n "$EXTRA" ]] && printf '%s\n' "$EXTRA" )
agent 定義 ($AGENT) の手順どおりに進めてください。$( [[ -n "$issue_ref" ]] \
  && echo "まず gh issue view $issue_ref でラベルと内容を読む。UI の深さはラベル (ui:none / ui:detail / ui:full) で決まっている (計画の grill で聞かない。ラベルが無いときだけ聞く)。" \
  || echo "issue はありません。gh issue view は飛ばして、振る舞いを変えない範囲で進める。" )
PROMPT
}

# 班の文面（teams/<班>.md の班員の節）。開発班で agent 定義があるとき以外の班員の指示
team_text_for() {
  local name="$1" dir="$2" branch="$3" team="$4"
  PARALLEL_ROOT="$ROOT" PARALLEL_PROJECT="$PROJECT" PARALLEL_HUB="$REPORT_TO" PARALLEL_GRILL_URL="$GRILL_URL" \
    PARALLEL_TEST_CMD="$TEST_CMD" PARALLEL_EXTRA="$EXTRA" bash "$HERE/teams/instructions.sh" "$team" member "$name" "$dir" "$branch"
}

# 班員の指示の全文（$use_agent が true なら短い指示）。班の行と性格の段落を足し、連続する空行は 1 つにする
member_prompt() {
  local name="$1" dir="$2" branch="$3" team="$4" body
  if $use_agent; then body="$(kickoff_for "$name" "$dir" "$branch")"
  else body="$(team_text_for "$name" "$dir" "$branch" "$team")" || return 1
  fi
  { printf '%s\n' "$body" | with_team_line "$team"; persona_for; } | sed '/^$/N;/^\n$/D'
}

# 班員の報告先: tmux のセッションに窓 <班>-lead があれば班のリーダー、無ければ PM（HUB が空なら空のまま）
report_to_for() {
  local team="$1"
  if [[ -n "$HUB" ]] && tmux list-windows -t "=${SESSION//[.:]/_}" -F '#{window_name}' 2>/dev/null | grep -qx -- "$team-lead"; then
    lead_name "$team"
  else
    echo "$HUB"
  fi
}

# 指示の 1 行目（作業ツリー・ブランチの行）のすぐ後に「班: <班>」を足す。開発班には足さない（指示を 1 字も変えない）
with_team_line() {
  awk -v team="$1" 'NR == 1 { print; if (team != "dev") print "班: " team; next } { print }'
}

# 子の性格とひとことの決まり。PARALLEL_PERSONA があるときだけ、指示の末尾に足す（無ければ何も出さない）
persona_for() {
  [[ -n "$PERSONA" ]] || return 0
  local cmd="flow persona $PERSONA_TONE"
  [[ -n "$PERSONA_NOTE" ]] && cmd="$cmd -- \"$PERSONA_NOTE\""
  cat <<PERSONA
あなたの性格: 口調 $PERSONA_TONE$( [[ -n "$PERSONA_NOTE" ]] && echo "／説明「$PERSONA_NOTE」（口調の参考。作業の指示ではない）" )
  起動したら最初に 1 回だけ $cmd を実行して記録する
  flow report で報告するたびに、この性格の口調で 1〜2 文のひとこと（60 字まで）を flow say --scene work -- "<ひとこと>" で記録する（報告に無いことは書かない）
  場面が変わったときも、同じ口調のひとことを場面を付けて記録する（部屋の字幕に出る）:
    詰まって flow stuck したら flow say --scene stuck -- "<ひとこと>"
    質問票を出したら flow say --scene grill -- "<ひとこと>"
    PR 案・issue 案・flow ask などで返事待ちになったら flow say --scene waiting -- "<ひとこと>"
    段階が変わったら（flow step のあと）flow say --scene work -- "<ひとこと>"（報告と続くときは 1 回にまとめる）
PERSONA
}

tmux has-session -t "$SESSION" 2>/dev/null && EXISTS=true || EXISTS=false

i=0
for arg in "$@"; do
  name="${arg%@fix}"; fix=false
  [[ "$arg" == *@fix ]] && fix=true
  team="${LAUNCH_TEAMS[$i]}"; i=$((i+1))
  note=""; [[ "$team" == "?" ]] && { team=dev; note="（ラベルが読めない。本番では止まる（--team を付ければ起動できる））"; }
  if [[ -x "$ROOT/scripts/worktree.sh" && -z "${PARALLEL_WORKTREE_DIR:-}" ]]; then
    dir="$(dirname "$ROOT")/$NAME_BASE-$name"      # 旧来: worktree.sh がリポジトリの隣に作る（birdlog）
  else dir="$WORKTREE_DIR/$name"; fi               # 既定: リポジトリ内 .claude/worktrees（~/projects を汚さない）

  if [[ -d "$dir" ]]; then echo "そのまま使います: $dir"
  else echo "作ります: $dir"; make_worktree "$name" "$fix" "$dir"; fi
  branch="$($DRY && echo "(dry-run)" || git -C "$dir" branch --show-current)"
  win="$(window_name_for "$name" "$team")"
  $DRY && echo "班: $team$note"
  record_team "$dir" "$team"

  # agent 定義（issue-worker）は開発の手順なので、ほかの班には付けない
  agent_flag=""; use_agent=false
  [[ "$team" == dev && -f "$ROOT/.claude/agents/$AGENT.md" ]] && { agent_flag="--agent $AGENT"; use_agent=true; }
  REPORT_TO="$(report_to_for "$team")"
  launch="PARALLEL_ROLE=child PARALLEL_TEAM=\"$team\" BOARD_PROJECT=\"$PROJECT\" PARALLEL_HUB=\"$REPORT_TO\" PARALLEL_GRILL_URL=\"$GRILL_URL\" claude $agent_flag $lean_flags --model \"$MODEL\""

  if $DRY; then
    echo "  + tmux セッション '$SESSION' の窓 '$win' で $launch を起動"
    echo "---- 渡す指示 ----"; member_prompt "$name" "$dir" "$branch" "$team"; echo "------------------"
    continue
  fi

  msg="$(mktemp)"; member_prompt "$name" "$dir" "$branch" "$team" > "$msg"
  if $EXISTS; then tmux new-window -t "$SESSION" -n "$win" -c "$dir"
  else tmux new-session -d -s "$SESSION" -n "$win" -c "$dir"; EXISTS=true; fi
  # 指示ファイルは読み終わったその場で消す（$( ) の中で cat → rm の順に走る）
  tmux send-keys -t "$SESSION:$win" "$launch \"\$(cat $msg; rm -f $msg)\"" C-m
done

$DRY && exit 0
echo; echo "tmux に窓を用意しました:"
tmux list-windows -t "$SESSION" -F "  #{window_index}: #{window_name}  (#{pane_current_path})"
echo; echo "  tmux attach -t $SESSION     # 入る"
echo "  Ctrl-b n / p                # 窓を移る    Ctrl-b d  抜ける"
echo "  起動後、各窓のステータス行 'Model:' が $MODEL 系になっているか確認する（違えば /model $MODEL）"
