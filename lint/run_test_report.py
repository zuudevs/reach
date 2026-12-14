#!/usr/bin/env python3

"""Run CTest and always emit a schema-validated test report when possible."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Sequence

sys.dont_write_bytecode = True

import collect_test_results  # noqa: E402
import validate_artifacts  # noqa: E402
import validate_test_contract  # noqa: E402


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Run CTest and emit a schema-validated Reach test report."
	)
	parser.add_argument("--ctest-command", default="ctest")
	parser.add_argument("--test-dir", type=Path, required=True)
	parser.add_argument("--label")
	parser.add_argument("--junit", type=Path, required=True)
	parser.add_argument("--output", type=Path, required=True)
	parser.add_argument("--schema", type=Path, required=True)
	parser.add_argument("--contract", type=Path, required=True)
	parser.add_argument("--contract-id", required=True)
	parser.add_argument(
		"--gate",
		choices=("all", "integration", "sanitizer", "unit"),
		required=True,
	)
	parser.add_argument("--preset", required=True)
	parser.add_argument("--architecture", choices=("x86", "x64"), required=True)
	parser.add_argument("--compiler", required=True)
	return parser


def run_ctest(args: argparse.Namespace) -> int:
	command = [
		args.ctest_command,
		"--test-dir",
		str(args.test_dir),
	]
	if args.label:
		command.extend(("-L", args.label))
	command.extend(
		("--output-on-failure", "--output-junit", str(args.junit), "--no-tests=error")
	)

	print(f"Running test command: {' '.join(command)}", flush=True)
	result = subprocess.run(command, check=False)
	return result.returncode


def write_report(args: argparse.Namespace) -> dict[str, object]:
	collector_args = argparse.Namespace(
		junit=args.junit,
		output=args.output,
		contract_id=args.contract_id,
		gate=args.gate,
		preset=args.preset,
		architecture=args.architecture,
		compiler=args.compiler,
		collected_at=None,
	)
	report = collect_test_results.build_report(collector_args)
	args.output.parent.mkdir(parents=True, exist_ok=True)
	args.output.write_text(
		json.dumps(report, indent=2, ensure_ascii=False) + "\n",
		encoding="utf-8",
	)
	validate_artifacts.validate(args.schema, args.output)
	contract = validate_test_contract.load_json(args.contract)
	if not isinstance(contract, dict):
		raise validate_test_contract.ContractValidationError(
			"measurement contract must be a JSON object"
		)
	validate_test_contract.validate_report(
		contract,
		report,
		args.schema,
		args.output,
		args.junit,
	)
	return report


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	args.test_dir = args.test_dir.resolve()
	args.junit = args.junit.resolve()
	args.output = args.output.resolve()
	args.schema = args.schema.resolve()
	args.contract = args.contract.resolve()

	args.junit.parent.mkdir(parents=True, exist_ok=True)
	args.output.parent.mkdir(parents=True, exist_ok=True)
	args.junit.unlink(missing_ok=True)
	args.output.unlink(missing_ok=True)

	ctest_status = run_ctest(args)
	report_status = 0
	report: dict[str, object] | None = None
	try:
		report = write_report(args)
	except (RuntimeError, OSError) as error:
		print(f"test report generation failed: {error}", file=sys.stderr)
		report_status = 1
	else:
		print(f"test report written: {args.output}")

	if ctest_status != 0:
		return ctest_status
	if report_status != 0 or report is None:
		return 1
	if report.get("status") != "passed":
		print("test report contains unsuccessful tests", file=sys.stderr)
		return 1
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
