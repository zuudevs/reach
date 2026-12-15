#!/usr/bin/env python3

"""Render the Reach installer icon from the project logo.

The Windows Package Manager extracts the package icon from the installer
binary, so the installer needs a real multi-resolution icon file. Inno Setup
does not read SVG, and the repository does not track generated files, so the
icon is rendered on demand from ``assets/images/logo.svg`` into the build
tree.

The renderer uses Pillow with the LunaSVG backend that ``requirements.txt``
already pins, so no new dependency is introduced.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
LARGEST_SIZE = max(ICON_SIZES)


def default_repository_root() -> Path:
	"""Return the repository root that holds the packaging directory."""

	return Path(__file__).resolve().parents[2]


def render_icon(source: Path, destination: Path) -> Path:
	"""Render ``source`` as a multi-resolution icon at ``destination``."""

	try:
		import pillow_lunasvg  # noqa: F401  registers the SVG reader
		from PIL import Image
	except ImportError as error:
		raise RuntimeError(
			"the SVG renderer is unavailable; install the packages from "
			"requirements.txt"
		) from error

	if not source.is_file():
		raise RuntimeError(f"the icon source is missing: {source}")

	with Image.open(source) as image:
		image.load(LARGEST_SIZE / image.size[0])
		icon = image.convert("RGBA")

	destination.parent.mkdir(parents=True, exist_ok=True)
	icon.save(destination, format="ICO", sizes=[(size, size) for size in ICON_SIZES])
	return destination


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Render the Reach installer icon from the project logo."
	)
	parser.add_argument(
		"--root",
		type=Path,
		default=default_repository_root(),
		help="repository root (default: the parent of packaging/)",
	)
	parser.add_argument(
		"--source",
		type=Path,
		help="SVG source (default: ROOT/assets/images/logo.svg)",
	)
	parser.add_argument(
		"--output",
		type=Path,
		required=True,
		help="icon file to write",
	)
	return parser


def main(argv: list[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	root = args.root.resolve()
	source = args.source or root / "assets" / "images" / "logo.svg"

	try:
		destination = render_icon(source, args.output)
	except RuntimeError as error:
		print(f"icon generation failed: {error}", file=sys.stderr)
		return 1

	print(f"Generated the installer icon -> {destination}")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
