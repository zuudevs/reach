#!/usr/bin/env python3

"""Reject binaries in measurement and correctness report output directories."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence


FORBIDDEN_SUFFIXES = {".dll", ".exe", ".pdb"}
REPORT_DIRECTORY_NAMES = {
	"benchmark",
	"coverage",
	"profiling",
	"sanitizer",
	"test-results",
}


def default_repository_root() -> Path:
	return Path(__file__).resolve().parents[1]


def is_report_path(path: Path, dist_dir: Path) -> bool:
	try:
		relative = path.resolve().relative_to(dist_dir.resolve())
	except ValueError:
		return False

	return any(part.lower() in REPORT_DIRECTORY_NAMES for part in relative.parts[:-1])


def find_forbidden_files(dist_dir: Path) -> list[Path]:
	if not dist_dir.exists():
		return []

	return sorted(
		path
		for path in dist_dir.rglob("*")
		if path.is_file()
		and path.suffix.lower() in FORBIDDEN_SUFFIXES
		and is_report_path(path, dist_dir)
	)


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Ensure coverage, sanitizer, profiling, and benchmark output contains no binaries."
	)
	parser.add_argument(
		"--root",
		type=Path,
		default=default_repository_root(),
		help="repository root (default: the parent of lint/)",
	)
	parser.add_argument(
		"--dist-dir",
		type=Path,
		help="distribution output root (default: ROOT/dist)",
	)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	root = args.root.resolve()
	dist_dir = (args.dist_dir or root / "dist").resolve()

	forbidden = find_forbidden_files(dist_dir)
	if forbidden:
		print("artifact check failed:", file=sys.stderr)
		for path in forbidden:
			print(f"- binary file in report output: {path}", file=sys.stderr)
		return 1

	print(f"artifact check passed: no binaries found in report directories under {dist_dir}")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
