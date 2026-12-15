#!/usr/bin/env python3

"""Extract the release notes of one version from the changelog.

The changelog is the single source of truth for what a release contains.
The release workflow renders the GitHub Release body from the
``## [<version>]`` section of ``CHANGELOG.md`` so the published notes and
the repository notes cannot drift apart.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Sequence


_SECTION_HEADING = re.compile(r"^## \[(?P<version>[^\]]+)\](?P<suffix>.*)$", re.MULTILINE)
_LINK_DEFINITION = re.compile(r"^\[[^\]]+\]:[ \t]*\S+")


class ReleaseNotesError(RuntimeError):
	"""Raised when the release notes cannot be extracted."""


def default_repository_root() -> Path:
	"""Return the repository root that holds the changelog."""

	return Path(__file__).resolve().parents[1]


def strip_trailing_link_definitions(section: str) -> str:
	"""Remove the trailing link reference definitions of the changelog.

	The changelog closes with the reference definitions that turn its version
	headings into links. They belong to the file, not to the release notes.
	"""

	lines = section.rstrip().splitlines()
	while lines and (not lines[-1].strip() or _LINK_DEFINITION.match(lines[-1])):
		lines.pop()

	return "\n".join(lines).strip()


def find_version_section(text: str, version: str) -> str:
	"""Return the body of the ``## [<version>]`` section of the changelog."""

	matches = list(_SECTION_HEADING.finditer(text))
	for index, match in enumerate(matches):
		if match.group("version") != version:
			continue

		start = match.end()
		end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
		return strip_trailing_link_definitions(text[start:end])

	raise ReleaseNotesError(f"the changelog has no section for version {version!r}")


def extract_release_notes(changelog: Path, version: str) -> str:
	"""Return the release notes of ``version`` from the changelog."""

	try:
		text = changelog.read_text(encoding="utf-8")
	except OSError as error:
		raise ReleaseNotesError(f"cannot read the changelog '{changelog}': {error}") from error

	notes = find_version_section(text, version)
	if not notes:
		raise ReleaseNotesError(
			f"the changelog section for version {version!r} is empty"
		)

	return notes


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Extract the release notes of one version from the changelog."
	)
	parser.add_argument(
		"--root",
		type=Path,
		default=default_repository_root(),
		help="repository root (default: the parent of lint/)",
	)
	parser.add_argument(
		"--changelog",
		type=Path,
		help="changelog to read (default: ROOT/CHANGELOG.md)",
	)
	parser.add_argument(
		"--version",
		required=True,
		help="the release version",
	)
	parser.add_argument(
		"--output",
		type=Path,
		help="file the release notes are written to (default: standard output)",
	)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	root = args.root.resolve()
	changelog = args.changelog or root / "CHANGELOG.md"

	try:
		notes = extract_release_notes(changelog, args.version)
	except ReleaseNotesError as error:
		print(f"release notes extraction failed: {error}", file=sys.stderr)
		return 1

	if args.output:
		args.output.parent.mkdir(parents=True, exist_ok=True)
		args.output.write_text(f"{notes}\n", encoding="utf-8")
		print(f"Wrote the release notes -> {args.output}")
	else:
		print(notes)

	return 0


if __name__ == "__main__":
	raise SystemExit(main())
