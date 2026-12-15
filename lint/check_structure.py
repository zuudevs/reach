#!/usr/bin/env python3

"""Validate repository ownership boundaries and tracked generated artifacts."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Sequence


FORBIDDEN_APP_DIRECTORIES = {
	"benchmark",
	"benchmarks",
	"lint",
	"packaging",
	"test",
	"tests",
}
FORBIDDEN_ROOT_ARTIFACT_DIRECTORIES = {"build", "dist"}
FORBIDDEN_BINARY_SUFFIXES = {".dll", ".exe", ".pdb"}
REQUIRED_FILES = (
	"CMakeLists.txt",
	"CMakePresets.json",
	"vcpkg.json",
	".github/PULL_REQUEST_TEMPLATE.md",
	"README.md",
	"README.id.md",
	"BUILD.md",
	"BUILD.id.md",
	"LICENSE",
	"CHANGELOG.md",
	"docs/CI.md",
	"docs/CI.id.md",
	"docs/RELEASE.md",
	"docs/RELEASE.id.md",
	"PRIVACY.md",
	"specs/v1/test.schema.json",
	"specs/v1/contracts/test-foundation.json",
	"specs/v1/coverage.schema.json",
	"specs/v1/coverage-comparison.schema.json",
	"specs/v1/contracts/coverage-foundation.json",
	"specs/v1/benchmark.schema.json",
	"specs/v1/benchmark-comparison.schema.json",
	"specs/v1/host-telemetry.schema.json",
	"specs/v1/contracts/container-layout.json",
	"cmake/modules/HandleCoverage.cmake",
	"cmake/modules/HandleBenchmarks.cmake",
	"cmake/modules/HandleReleaseFlags.cmake",
	"cmake/modules/HandleRuntimeCopy.cmake",
	"cmake/scripts/CopyRuntimeDlls.cmake",
	"lint/run_test_report.py",
	"lint/validate_test_contract.py",
	"lint/run_coverage_report.py",
	"lint/validate_coverage_contract.py",
	"lint/compare_coverage_reports.py",
	"lint/run_benchmark_report.py",
	"lint/validate_benchmark_contract.py",
	"lint/compare_benchmark_reports.py",
	"lint/collect_host_telemetry.py",
	"lint/check_links.py",
	"lint/render_winget_manifest.py",
	"lint/extract_release_notes.py",
	"lint/check_winget_validation.py",
	"scripts/artifact-to-gdrive.py",
	"packaging/winget/Reach.iss",
	"packaging/winget/generate_installer_icon.py",
	"packaging/winget/templates/zuudevs.Reach.yaml",
	"packaging/winget/templates/zuudevs.Reach.locale.en-US.yaml",
	"packaging/winget/templates/zuudevs.Reach.installer.yaml",
	"tests/unit/coverage_tools_test.py",
	"tests/unit/runtime_copy_test.cmake",
	"tests/unit/benchmark_tools_test.py",
	"tests/unit/release_tools_test.py",
	"tests/unit/CMakeLists.txt",
	"tests/integration/CMakeLists.txt",
)


def default_repository_root() -> Path:
	return Path(__file__).resolve().parents[1]


def list_repository_files(root: Path) -> list[Path]:
	command = [
		"git",
		"-C",
		str(root),
		"ls-files",
		"--cached",
		"--others",
		"--exclude-standard",
	]
	try:
		result = subprocess.run(
			command,
			check=True,
			text=True,
			capture_output=True,
		)
	except (OSError, subprocess.CalledProcessError) as error:
		raise RuntimeError(f"cannot list repository files: {error}") from error

	return [Path(line) for line in result.stdout.splitlines() if line]


def check_structure(root: Path, files: list[Path]) -> list[str]:
	errors: list[str] = []
	relative_files = {path.as_posix() for path in files}

	for required in REQUIRED_FILES:
		if required not in relative_files:
			errors.append(f"required repository file is missing: {required}")

	for path in files:
		relative = path.as_posix()
		parts = path.parts
		lower_parts = tuple(part.lower() for part in parts)

		if lower_parts and lower_parts[0] in FORBIDDEN_ROOT_ARTIFACT_DIRECTORIES:
			errors.append(f"generated artifact must not be tracked: {relative}")

		if path.suffix.lower() in FORBIDDEN_BINARY_SUFFIXES:
			errors.append(f"binary file must not be tracked: {relative}")

		if lower_parts and lower_parts[0] == "app":
			for component in lower_parts[1:]:
				if component in FORBIDDEN_APP_DIRECTORIES:
					errors.append(
						"application code must not contain test, benchmark, lint, "
						f"or packaging ownership directories: {relative}"
					)
					break

	return errors


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Validate repository structure and module ownership boundaries."
	)
	parser.add_argument(
		"--root",
		type=Path,
		default=default_repository_root(),
		help="repository root (default: the parent of lint/)",
	)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	root = args.root.resolve()

	try:
		files = list_repository_files(root)
	except RuntimeError as error:
		print(f"structure check failed: {error}", file=sys.stderr)
		return 1

	errors = check_structure(root, files)
	if errors:
		print("structure check failed:", file=sys.stderr)
		for error in errors:
			print(f"- {error}", file=sys.stderr)
		return 1

	print(f"structure check passed: validated {len(files)} repository files")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
