#!/usr/bin/env python3

"""Decide whether the output of a Windows Package Manager validation is acceptable.

The Windows Package Manager client prints one of two results:

* ``Manifest validation succeeded.`` or ``Manifest validation succeeded with
  warnings.``, followed by one ``Manifest Warning:`` line per warning, or
* ``Manifest validation failed.``, followed by one ``Manifest Error:`` line per
  error.

The client also answers with a non-zero exit code when it reports a warning,
so the exit code alone cannot tell a harmless warning apart from a failure.
This script reads the captured output instead and applies the release policy:

* an error always fails,
* a warning fails unless it is explicitly allowed, and
* output that does not report a successful validation fails, so a client that
  never ran cannot pass by accident.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence


SUCCESS_MARKERS = (
	"Manifest validation succeeded.",
	"Manifest validation succeeded with warnings.",
)
FAILURE_MARKER = "Manifest validation failed."
ERROR_MARKER = "Manifest Error:"
WARNING_MARKER = "Manifest Warning:"


class ValidationReportError(RuntimeError):
	"""Raised when the validation output cannot be read."""


def read_output(path: Path | None) -> str:
	"""Return the captured validation output."""

	if path is None:
		return sys.stdin.read()

	try:
		return path.read_text(encoding="utf-8", errors="replace")
	except OSError as error:
		raise ValidationReportError(
			f"the validation output could not be read: {error}"
		) from error


def split_lines(output: str) -> list[str]:
	"""Return the lines of the validation output."""

	return output.splitlines()


def collect_problems(
	output: str,
	allowed_warnings: Sequence[str] = (),
) -> list[str]:
	"""Return the problems the validation output reports.

	An empty list means the output is acceptable.
	"""

	problems: list[str] = []
	lines = split_lines(output)

	if any(FAILURE_MARKER in line for line in lines):
		problems.append("the Windows Package Manager rejected the manifests.")

	errors = [line.strip() for line in lines if ERROR_MARKER in line]
	for error in errors:
		problems.append(error)

	warnings = [line.strip() for line in lines if WARNING_MARKER in line]
	for warning in warnings:
		if not any(allowed in warning for allowed in allowed_warnings):
			problems.append(warning)

	if not any(marker in output for marker in SUCCESS_MARKERS):
		problems.append(
			"the validation output does not report a successful validation."
		)

	return problems


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description=(
			"Check the output of a Windows Package Manager manifest validation."
		)
	)
	parser.add_argument(
		"--log",
		type=Path,
		help="file with the captured validation output (default: standard input)",
	)
	parser.add_argument(
		"--allow-warning",
		action="append",
		default=[],
		metavar="TEXT",
		help=(
			"warning text that does not fail the check; may be given more "
			"than once"
		),
	)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)

	try:
		output = read_output(args.log)
	except ValidationReportError as error:
		print(f"validation report check failed: {error}", file=sys.stderr)
		return 1

	problems = collect_problems(output, args.allow_warning)

	if problems:
		print(
			"The Windows Package Manager validation reported problems:",
			file=sys.stderr,
		)
		for problem in problems:
			print(f"  {problem}", file=sys.stderr)
		return 1

	print("The Windows Package Manager validation passed.")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
