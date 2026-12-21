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
