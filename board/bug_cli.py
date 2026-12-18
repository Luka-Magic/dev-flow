"""`flow bug` / `flow bug-issue` / `flow bug-done`: dev-flow へのバグ報告(bugs.py)をコマンドから。

flow bug "<症状・再現・期待>" [--image <パス> ...]   … 報告して、dev-flow の hub へ届ける
flow bug-issue <id> <issue の URL>                  … hub が issue を立てたら
flow bug-done <id> ["<メモ>"]                        … 直してマージしたら
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bugs

COMMANDS = ("bug", "bug-issue", "bug-done")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="flow", description="dev-flow へのバグ報告")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("bug", help="dev-flow のバグを報告して、dev-flow の hub へ届ける")
    sp.add_argument("text")
    sp.add_argument("--image", action="append", metavar="パス", help="画像(何枚でも。上限あり)")
    sp = sub.add_parser("bug-issue", help="報告から立てた issue の URL を記録する")
    sp.add_argument("id")
    sp.add_argument("url")
    sp = sub.add_parser("bug-done", help="報告を対応済みにする")
    sp.add_argument("id")
    sp.add_argument("note", nargs="?")
    return p


def _images(paths: list[str] | None) -> list[bytes]:
    out = []
    for p in paths or []:
        path = Path(p).expanduser()
        if not path.is_file():
            raise ValueError(f"画像が無い: {p}")
        if path.stat().st_size > bugs.MAX_IMAGE_BYTES:
            raise ValueError(f"画像が大きすぎる: {p}")
        out.append(path.read_bytes())
    return out


def run(argv: list[str], root: Path, project: str, topic: str | None, cwd: Path) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "bug":
            source = {"via": "flow", "project": project or None, "topic": topic, "cwd": str(cwd)}
            doc = bugs.report(root, args.text, _images(args.image), source)
            print(f"flow: バグ報告 {doc['id']} を残して、dev-flow の hub へ届ける(画像 {len(doc['images'])} 枚)")
            print(f"flow: 置き場所 {bugs.bug_dir(root, doc['id'])}")
            return 0
        if args.cmd == "bug-issue":
            bugs.mark(root, args.id, issue=args.url)
        else:
            bugs.mark(root, args.id, done=True, note=args.note)
    except (ValueError, OSError) as exc:
        print(f"flow: {exc}", file=sys.stderr)
        return 2
    print(f"flow: {args.id} を記録した")
    return 0
