#!/usr/bin/env python3

"""Convert CTest JUnit XML into the versioned Reach test report format."""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence


class TestReportError(RuntimeError):
	"""Raised when a JUnit document cannot be converted into a test report."""


def default_repository_root() -> Path:
	return Path(__file__).resolve().parents[1]


def parse_duration(value: str | None) -> float:
	if value is None:
		return 0.0
	try:
		return max(0.0, float(value))
	except ValueError as error:
		raise TestReportError(f"invalid test duration: {value!r}") from error


def case_message(case: ET.Element, status: str) -> str | None:
	for child in case:
		if child.tag not in {"error", "failure", "skipped"}:
			continue

		message = child.attrib.get("message")
		if not message:
			message = (child.text or "").strip()
		if message:
			return message.strip()[:1000]

	if status == "skipped":
		return None
	return None


def collect_cases(root: ET.Element) -> list[dict[str, object]]:
	cases: list[dict[str, object]] = []

	for suite in root.iter("testsuite"):
		for case in suite.findall("testcase"):
			failure = case.find("failure")
			error = case.find("error")
			skipped = case.find("skipped")

			if failure is not None or error is not None:
				status = "failed"
			elif skipped is not None or case.attrib.get("status") == "notrun":
				status = "skipped"
			else:
				status = "passed"

			message = case_message(case, status)
			entry: dict[str, object] = {
				"name": case.attrib.get("name", "unnamed-test"),
				"suite": case.attrib.get("classname") or suite.attrib.get("name", "ctest"),
				"status": status,
				"duration_seconds": parse_duration(case.attrib.get("time")),
			}
			if message:
				entry["message"] = message
			cases.append(entry)

	return cases


def build_report(args: argparse.Namespace) -> dict[str, object]:
	try:
		root = ET.parse(args.junit).getroot()
	except (OSError, ET.ParseError) as error:
		raise TestReportError(f"cannot read JUnit XML '{args.junit}': {error}") from error

	cases = collect_cases(root)
	if not cases:
		raise TestReportError(f"JUnit document contains no test cases: {args.junit}")

	passed = sum(case["status"] == "passed" for case in cases)
	failed = sum(case["status"] == "failed" for case in cases)
	skipped = sum(case["status"] == "skipped" for case in cases)

	collected_at = args.collected_at or datetime.now(timezone.utc).isoformat().replace(
		"+00:00", "Z"
	)

	return {
		"schema_version": "v1.0.0",
		"collected_at": collected_at,
		"contract_id": args.contract_id,
		"gate": args.gate,
		"preset": args.preset,
		"architecture": args.architecture,
		"compiler": args.compiler,
		"summary": {
			"total": len(cases),
			"passed": passed,
			"failed": failed,
			"skipped": skipped,
		},
		"cases": cases,
		"status": "failed" if failed or skipped else "passed",
	}


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Convert CTest JUnit XML into a schema-validated test report."
	)
	parser.add_argument(
		"--root",
		type=Path,
		default=default_repository_root(),
		help="repository root (default: the parent of lint/)",
	)
	parser.add_argument(
		"--junit",
		"--input",
		dest="junit",
		type=Path,
		required=True,
		help="CTest JUnit XML input",
	)
	parser.add_argument(
		"--output",
		type=Path,
		required=True,
		help="test report JSON output",
	)
	parser.add_argument("--contract-id", required=True)
	parser.add_argument(
		"--gate",
		choices=("all", "integration", "sanitizer", "unit"),
		required=True,
	)
	parser.add_argument("--preset", required=True)
	parser.add_argument("--architecture", choices=("x86", "x64"), required=True)
	parser.add_argument("--compiler", required=True)
	parser.add_argument(
		"--collected-at",
		help="optional ISO 8601 collection timestamp (default: current UTC time)",
	)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	args.junit = args.junit.resolve()
	args.output = args.output.resolve()

	try:
		report = build_report(args)
	except TestReportError as error:
		print(f"test report collection failed: {error}", file=sys.stderr)
		return 1

	args.output.parent.mkdir(parents=True, exist_ok=True)
	args.output.write_text(
		json.dumps(report, indent=2, ensure_ascii=False) + "\n",
		encoding="utf-8",
	)
	print(f"test report written: {args.output}")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
