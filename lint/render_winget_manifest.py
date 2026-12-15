#!/usr/bin/env python3

"""Render the Windows Package Manager manifests for a release.

The manifests in ``packaging/winget/templates`` carry the metadata that
belongs in version control: the package identity, the descriptions, and the
version-specific download URL. Two values are only known once the release
artifacts exist:

* the SHA-256 of the installer, and
* the release tag the notes point at.

This script fills both in and writes the three manifest files that the
Windows Package Manager community repository expects.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path
from typing import Sequence


MANIFEST_NAMES = (
	"zuudevs.Reach.yaml",
	"zuudevs.Reach.locale.en-US.yaml",
	"zuudevs.Reach.installer.yaml",
)

INSTALLER_SHA256_PLACEHOLDER = "{{INSTALLER_SHA256}}"
RELEASE_TAG_PLACEHOLDER = "{{RELEASE_TAG}}"

_PACKAGE_VERSION = re.compile(r"^PackageVersion:[ \t]*(\S+)[ \t]*$", re.MULTILINE)
_INSTALLER_URL = re.compile(r"^[ \t-]*InstallerUrl:[ \t]*(\S+)[ \t]*$", re.MULTILINE)
_REMAINING_PLACEHOLDER = re.compile(r"\{\{[A-Z0-9_]+\}\}")


class ManifestRenderError(RuntimeError):
	"""Raised when a manifest cannot be rendered."""


def default_repository_root() -> Path:
	"""Return the repository root that holds the packaging directory."""

	return Path(__file__).resolve().parents[1]


def compute_sha256(path: Path) -> str:
	"""Return the uppercase SHA-256 digest of the file at ``path``."""

	digest = hashlib.sha256()
	with path.open("rb") as stream:
		for chunk in iter(lambda: stream.read(1024 * 1024), b""):
			digest.update(chunk)

	return digest.hexdigest().upper()


def extract_package_version(text: str, description: str) -> str:
	"""Return the PackageVersion field of a manifest."""

	match = _PACKAGE_VERSION.search(text)
	if match is None:
		raise ManifestRenderError(f"{description} has no PackageVersion field")

	return match.group(1)


def extract_installer_url(text: str, description: str) -> str:
	"""Return the InstallerUrl field of a manifest."""

	match = _INSTALLER_URL.search(text)
	if match is None:
		raise ManifestRenderError(f"{description} has no InstallerUrl field")

	return match.group(1)


def render_manifest(
	template: str,
	installer_sha256: str,
	release_tag: str,
) -> str:
	"""Fill the release-time placeholders of a manifest template."""

	rendered = template.replace(INSTALLER_SHA256_PLACEHOLDER, installer_sha256)
	rendered = rendered.replace(RELEASE_TAG_PLACEHOLDER, release_tag)

	remaining = _REMAINING_PLACEHOLDER.search(rendered)
	if remaining is not None:
		raise ManifestRenderError(
			f"the rendered manifest still contains the placeholder {remaining.group(0)}"
		)

	return rendered


def render_manifests(
	template_dir: Path,
	output_dir: Path,
	installer: Path,
	version: str,
) -> list[Path]:
	"""Render every manifest template and return the written file paths."""

	if not template_dir.is_dir():
		raise ManifestRenderError(f"the manifest template folder is missing: {template_dir}")
	if not installer.is_file():
		raise ManifestRenderError(f"the installer is missing: {installer}")

	installer_sha256 = compute_sha256(installer)
	release_tag = f"v{version}"
	written: list[Path] = []

	for name in MANIFEST_NAMES:
		template_path = template_dir / name
		if not template_path.is_file():
			raise ManifestRenderError(f"the manifest template is missing: {template_path}")

		template = template_path.read_text(encoding="utf-8")
		template_version = extract_package_version(template, f"the template {name}")
		if template_version != version:
			raise ManifestRenderError(
				f"the template {name} declares version {template_version!r}, "
				f"but the release version is {version!r}"
			)

		rendered = render_manifest(template, installer_sha256, release_tag)

		if name == "zuudevs.Reach.installer.yaml":
			installer_url = extract_installer_url(rendered, f"the rendered {name}")
			if f"/{release_tag}/" not in installer_url:
				raise ManifestRenderError(
					f"the rendered {name} points at {installer_url!r}, "
					f"which is not the release path /{release_tag}/"
				)
			if not installer_url.endswith(f"/{installer.name}"):
				raise ManifestRenderError(
					f"the rendered {name} points at {installer_url!r}, "
					f"which does not name the installer {installer.name!r}"
				)

		output_dir.mkdir(parents=True, exist_ok=True)
		output_path = output_dir / name
		output_path.write_text(rendered, encoding="utf-8")
		written.append(output_path)

	return written


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Render the Windows Package Manager manifests for a release."
	)
	parser.add_argument(
		"--root",
		type=Path,
		default=default_repository_root(),
		help="repository root (default: the parent of lint/)",
	)
	parser.add_argument(
		"--template-dir",
		type=Path,
		help="manifest template folder (default: ROOT/packaging/winget/templates)",
	)
	parser.add_argument(
		"--output-dir",
		type=Path,
		required=True,
		help="folder the rendered manifests are written to",
	)
	parser.add_argument(
		"--installer",
		type=Path,
		required=True,
		help="the built installer whose digest the manifest records",
	)
	parser.add_argument(
		"--version",
		required=True,
		help="the release version",
	)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	root = args.root.resolve()
	template_dir = args.template_dir or root / "packaging" / "winget" / "templates"
	output_dir = args.output_dir
	installer = args.installer

	try:
		written = render_manifests(template_dir, output_dir, installer, args.version)
	except ManifestRenderError as error:
		print(f"manifest rendering failed: {error}", file=sys.stderr)
		return 1

	for path in written:
		print(f"Rendered {path}")

	return 0


if __name__ == "__main__":
	raise SystemExit(main())
