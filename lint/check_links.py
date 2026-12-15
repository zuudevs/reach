#!/usr/bin/env python3

"""Reject broken relative links in the tracked Markdown documentation.

Only the existence of a link target is validated. Fragment identifiers are
not checked, because GitHub's heading-slug rules are too easy to disagree
with to produce reliable failures.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Sequence
from urllib.parse import unquote, urlsplit


_FENCED_CODE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_INLINE_LINK = re.compile(r"!?\[[^\]]*\]\(\s*(<[^>]*>|[^\s)]+)")
_REFERENCE_DEFINITION = re.compile(r"^\s*\[[^\]]+\]:\s*(\S+)", re.MULTILINE)
_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


class LinkCheckError(RuntimeError):
	"""Raised when the documentation file list cannot be read."""


def default_repository_root() -> Path:
	"""Return the repository root containing this script."""

	return Path(__file__).resolve().parents[1]


def list_tracked_markdown_files(root: Path) -> list[Path]:
	"""Return every tracked Markdown file.

	Only tracked files are scanned. The build jobs install vcpkg inside the
	workspace, and that tree carries its own documentation with links that
	are not relative to this repository. Untracked files are therefore not
	part of the documentation set this check is responsible for.
	"""

	command = [
		"git",
		"-C",
		str(root),
		"ls-files",
		"--cached",
	]
	try:
		result = subprocess.run(
			command,
			check=True,
			text=True,
			capture_output=True,
		)
	except (OSError, subprocess.CalledProcessError) as error:
		raise LinkCheckError(f"cannot list repository files: {error}") from error

	return [
		root / line
		for line in result.stdout.splitlines()
		if line.strip() and Path(line).suffix.lower() == ".md"
	]


def strip_code(text: str) -> str:
	"""Remove fenced and inline code so their contents are not scanned."""

	text = _FENCED_CODE.sub("", text)
	return _INLINE_CODE.sub("", text)


def extract_link_targets(text: str) -> list[str]:
	"""Return every inline and reference link target found in the text."""

	targets: list[str] = []

	for match in _INLINE_LINK.finditer(text):
		targets.append(match.group(1))

	for match in _REFERENCE_DEFINITION.finditer(text):
		targets.append(match.group(1))

	return targets


def is_external_target(target: str) -> bool:
	"""Return whether the target points outside the repository."""

	if _WINDOWS_DRIVE.match(target):
		return False

	parts = urlsplit(target)
	return bool(parts.scheme or parts.netloc)


def resolve_target(source: Path, target: str) -> Path | None:
	"""Return the filesystem path a relative target points at, if any."""

	if target.startswith("#"):
		return None

	if _WINDOWS_DRIVE.match(target):
		return Path(target)

	parts = urlsplit(target)
	if is_external_target(target):
		return None

	path = unquote(parts.path)
	if not path:
		return None

	if path.startswith("/"):
		return Path(path)

	return (source.parent / path).resolve()


def find_broken_links(files: list[Path]) -> list[tuple[Path, str, Path]]:
	"""Return every relative link whose target does not exist."""

	broken: list[tuple[Path, str, Path]] = []

	for source in files:
		try:
			text = source.read_text(encoding="utf-8")
		except OSError as error:
			raise LinkCheckError(f"cannot read '{source}': {error}") from error

		for target in extract_link_targets(strip_code(text)):
			candidate = (
				target[1:-1]
				if target.startswith("<") and target.endswith(">")
				else target
			)
			resolved = resolve_target(source, candidate)
			if resolved is None:
				continue
			if not resolved.exists():
				broken.append((source, candidate, resolved))

	return broken


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Ensure relative Markdown links point at files that exist."
	)
	parser.add_argument(
		"--root",
		type=Path,
		default=default_repository_root(),
		help="repository root (default: the parent of lint/)",
	)
	parser.add_argument(
		"--files",
		nargs="+",
		type=Path,
		help="Markdown files to check (default: every tracked Markdown file)",
	)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	root = args.root.resolve()

	try:
		if args.files:
			files = [path if path.is_absolute() else root / path for path in args.files]
		else:
			files = list_tracked_markdown_files(root)
		broken = find_broken_links(files)
	except LinkCheckError as error:
		print(f"link check failed: {error}", file=sys.stderr)
		return 1

	if broken:
		print("link check failed:", file=sys.stderr)
		for source, target, resolved in broken:
			relative = source.relative_to(root) if source.is_relative_to(root) else source
			print(
				f"- broken link in {relative.as_posix()}: {target} -> {resolved}",
				file=sys.stderr,
			)
		return 1

	print(f"link check passed: validated Markdown links in {len(files)} files")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
