#!/usr/bin/env bash
# 要件の版を切る: docs/requirements/ の versions/ 以外を versions/<版>/ へ写し、写した先を 1 行出す。コミットはしない。
#   requirements-version.sh <リポジトリ> <版>
set -euo pipefail

die() {
  printf 'requirements-version: %s\n' "$1" >&2
  exit 1
}

[ $# -eq 2 ] || die "使い方: requirements-version.sh <リポジトリ> <版>"
src=$1/docs/requirements
version=$2
dest=$src/versions/$version
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "版は 数字.数字.数字 だけ: $version"
[ -f "$src/README.md" ] || die "要件の入口が無い: $src/README.md"
[ ! -e "$dest" ] && [ ! -L "$dest" ] || die "その版はもうある(写しは書き換えない): $dest"

# 失敗しても途中の写しを残さない: versions/ の中の一時フォルダに作ってから置き換える
tmp=
made_versions=
cleanup() {
  if [ -n "$tmp" ]; then
    chmod -R u+w -- "$tmp" 2>/dev/null || true  # 読み取り専用のフォルダを写していても消せるように
    rm -rf -- "$tmp"
  fi
  [ -z "$made_versions" ] || rmdir -- "$src/versions" 2>/dev/null || true
}
trap cleanup EXIT

if [ ! -d "$src/versions" ]; then
  mkdir -- "$src/versions" || die "versions/ を作れない"
  made_versions=1
fi
mkdir -- "$src/versions/.tmp.$$" || die "一時フォルダを作れない"
tmp=$src/versions/.tmp.$$
shopt -s dotglob nullglob  # 隠しファイルも写す
for entry in "$src"/*; do
  [ "${entry##*/}" = versions ] || cp -a -- "$entry" "$tmp/" || die "写せない: $entry"
done
mv -T -- "$tmp" "$dest" || die "写しを置けない: $dest"
tmp=
made_versions=
printf '%s\n' "$dest"
