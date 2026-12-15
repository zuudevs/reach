#!/usr/bin/env python3

"""Compare a same-job baseline coverage report against a candidate coverage report."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

sys.dont_write_bytecode = True

import validate_artifacts  # noqa: E402
import validate_coverage_contract  # noqa: E402


class CoverageComparisonError(RuntimeError):
	"""Raised when a coverage comparison cannot be produced."""


METRIC_NAMES = ("line", "function", "region")
GATE_NAME = "coverage"
COMPARISON_SCHEMA_VERSION = "v1.0.0"


def default_repository_root() -> Path:
	return Path(__file__).resolve().parents[1]


def load_json(path: Path) -> Any:
	try:
		return json.loads(path.read_text(encoding="utf-8"))
	except OSError as error:
		raise CoverageComparisonError(f"cannot read JSON file '{path}': {error}") from error
	except json.JSONDecodeError as error:
		raise CoverageComparisonError(f"invalid JSON in '{path}': {error}") from error


def report_metrics(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
	summary = report.get("summary")
	if not isinstance(summary, dict):
		raise CoverageComparisonError("coverage report summary must be an object")
	metrics: dict[str, dict[str, Any]] = {}
	for metric_name in METRIC_NAMES:
		metric = summary.get(metric_name)
		if not isinstance(metric, dict):
			raise CoverageComparisonError(
				f"coverage report is missing the '{metric_name}' metric"
			)
		metrics[metric_name] = {
			"covered": int(metric["covered"]),
			"total": int(metric["total"]),
			"percent": float(metric["percent"]),
		}
	return metrics


def contract_gate(contract: dict[str, Any]) -> dict[str, Any]:
	matching_gates = [
		candidate
		for candidate in contract["gates"]
		if isinstance(candidate, dict) and candidate.get("name") == GATE_NAME
	]
	if len(matching_gates) != 1:
		raise CoverageComparisonError(
			f"measurement contract must define exactly one '{GATE_NAME}' gate"
		)
	return matching_gates[0]


def build_checks(
	contract: dict[str, Any],
	baseline_report: dict[str, Any],
	candidate_report: dict[str, Any],
) -> tuple[list[dict[str, str]], list[str]]:
	checks: list[dict[str, str]] = []
	failures: list[str] = []

	tolerance = float(contract["comparison"]["tolerance_percentage_points"])
	baseline_metrics = contract["baseline"]["metrics"]
	candidate_metrics = report_metrics(candidate_report)
	measured_baseline_metrics = report_metrics(baseline_report)

	baseline_failures = validate_coverage_contract.validate_baseline_measurement(
		contract,
		baseline_report,
	)
	checks.append(
		{
			"name": "baseline_identity",
			"status": "failed" if baseline_failures else "passed",
			"detail": (
				"; ".join(baseline_failures)
				if baseline_failures
				else "the re-measured baseline matches the recorded baseline"
			),
		}
	)
	failures.extend(baseline_failures)

	candidate_failures: list[str] = []
	try:
		validate_coverage_contract.validate_report(contract, candidate_report)
	except validate_coverage_contract.CoverageContractError as error:
		candidate_failures.append(str(error))
	checks.append(
		{
			"name": "candidate_contract",
			"status": "failed" if candidate_failures else "passed",
			"detail": (
				"; ".join(candidate_failures)
				if candidate_failures
				else "the candidate report satisfies the measurement contract"
			),
		}
	)
	failures.extend(candidate_failures)

	minimums = contract_gate(contract)["minimums"]
	floor_failures: list[str] = []
	for metric_name in METRIC_NAMES:
		minimum = minimums.get(metric_name)
		if minimum is None:
			continue
		observed = candidate_metrics[metric_name]["percent"]
		if observed + 1e-9 < float(minimum):
			floor_failures.append(
				f"candidate {metric_name} coverage {observed:.6f}% is below the "
				f"required {float(minimum):.6f}%"
			)
	checks.append(
		{
			"name": "candidate_absolute_minimums",
			"status": "failed" if floor_failures else "passed",
			"detail": (
				"; ".join(floor_failures)
				if floor_failures
				else "every candidate metric meets its absolute minimum"
			),
		}
	)
	failures.extend(floor_failures)

	regression_failures: list[str] = []
	for metric_name in METRIC_NAMES:
		recorded_percent = float(baseline_metrics[metric_name]["percent"])
		candidate_percent = candidate_metrics[metric_name]["percent"]
		if candidate_percent + tolerance < recorded_percent:
			regression_failures.append(
				f"candidate {metric_name} coverage {candidate_percent:.6f}% regressed "
				f"from the recorded baseline {recorded_percent:.6f}% by more than "
				f"{tolerance:.6f} percentage points"
			)
	checks.append(
		{
			"name": "candidate_non_regression",
			"status": "failed" if regression_failures else "passed",
			"detail": (
				"; ".join(regression_failures)
				if regression_failures
				else "no candidate metric regressed beyond the comparison tolerance"
			),
		}
	)
	failures.extend(regression_failures)

	measured_failures: list[str] = []
	for metric_name in METRIC_NAMES:
		recorded_percent = float(baseline_metrics[metric_name]["percent"])
		measured_percent = measured_baseline_metrics[metric_name]["percent"]
		if abs(measured_percent - recorded_percent) > tolerance:
			measured_failures.append(
				f"baseline {metric_name} coverage drifted to {measured_percent:.6f}% "
				f"from the recorded {recorded_percent:.6f}%"
			)
	checks.append(
		{
			"name": "baseline_stability",
			"status": "failed" if measured_failures else "passed",
			"detail": (
				"; ".join(measured_failures)
				if measured_failures
				else "the same-job baseline re-measurement matches the recorded baseline"
			),
		}
	)
	failures.extend(measured_failures)

	return checks, failures


def build_comparison(
	contract: dict[str, Any],
	baseline_report: dict[str, Any],
	candidate_report: dict[str, Any],
	candidate_commit: str | None,
) -> dict[str, Any]:
	checks, failures = build_checks(contract, baseline_report, candidate_report)
	baseline_metrics = contract["baseline"]["metrics"]
	candidate_metrics = report_metrics(candidate_report)
	measured_baseline_metrics = report_metrics(baseline_report)
	tolerance = float(contract["comparison"]["tolerance_percentage_points"])

	delta = {
		metric_name: round(
			candidate_metrics[metric_name]["percent"]
			- float(baseline_metrics[metric_name]["percent"]),
			6,
		)
		for metric_name in METRIC_NAMES
	}
	minimums = {
		metric_name: (
			None if minimum is None else float(minimum)
		)
		for metric_name, minimum in contract_gate(contract)["minimums"].items()
	}

	return {
		"schema_version": COMPARISON_SCHEMA_VERSION,
		"generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
		"contract_id": contract["contract_id"],
		"status": "failed" if failures else "passed",
		"tolerance_percentage_points": tolerance,
		"baseline": {
			"commit": contract["baseline"]["commit"],
			"dataset_checksum": contract["baseline"]["dataset_checksum"],
			"recorded_metrics": {
				metric_name: {
					"covered": int(baseline_metrics[metric_name]["covered"]),
					"total": int(baseline_metrics[metric_name]["total"]),
					"percent": float(baseline_metrics[metric_name]["percent"]),
				}
				for metric_name in METRIC_NAMES
			},
			"measured_metrics": measured_baseline_metrics,
		},
		"candidate": {
			"commit": candidate_commit,
			"dataset_checksum": candidate_report.get("dataset_checksum"),
			"metrics": candidate_metrics,
		},
		"delta": delta,
		"minimums": minimums,
		"checks": checks,
		"failure_reasons": failures,
	}


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description=(
			"Compare a same-job baseline coverage report against a candidate "
			"coverage report."
		)
	)
	parser.add_argument("--contract", type=Path, required=True)
	parser.add_argument("--baseline-report", type=Path, required=True)
	parser.add_argument("--candidate-report", type=Path, required=True)
	parser.add_argument("--output", type=Path, required=True)
	parser.add_argument("--schema", type=Path, required=True)
	parser.add_argument("--coverage-schema", type=Path)
	parser.add_argument("--candidate-commit")
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	args.contract = args.contract.resolve()
	args.baseline_report = args.baseline_report.resolve()
	args.candidate_report = args.candidate_report.resolve()
	args.output = args.output.resolve()
	args.schema = args.schema.resolve()
	coverage_schema = (
		args.coverage_schema.resolve()
		if args.coverage_schema is not None
		else default_repository_root() / "specs" / "v1" / "coverage.schema.json"
	)

	try:
		contract = validate_coverage_contract.require_mapping(
			load_json(args.contract), "measurement contract"
		)
		validate_coverage_contract.validate_contract(contract)
		baseline_report = validate_coverage_contract.require_mapping(
			load_json(args.baseline_report), "baseline coverage report"
		)
		candidate_report = validate_coverage_contract.require_mapping(
			load_json(args.candidate_report), "candidate coverage report"
		)
		validate_artifacts.validate(coverage_schema, args.baseline_report)
		validate_artifacts.validate(coverage_schema, args.candidate_report)

		comparison = build_comparison(
			contract,
			baseline_report,
			candidate_report,
			args.candidate_commit,
		)
		args.output.parent.mkdir(parents=True, exist_ok=True)
		args.output.write_text(
			json.dumps(comparison, indent=2, ensure_ascii=False) + "\n",
			encoding="utf-8",
		)
		validate_artifacts.validate(args.schema, args.output)
	except (RuntimeError, OSError) as error:
		print(f"coverage comparison failed: {error}", file=sys.stderr)
		return 1

	print(f"coverage comparison written: {args.output}")
	for metric_name in METRIC_NAMES:
		delta = comparison["delta"][metric_name]
		print(
			f"  {metric_name}: candidate {comparison['candidate']['metrics'][metric_name]['percent']:.6f}% "
			f"baseline {comparison['baseline']['recorded_metrics'][metric_name]['percent']:.6f}% "
			f"delta {delta:+.6f} percentage points"
		)
	if comparison["status"] != "passed":
		print("coverage comparison failed:", file=sys.stderr)
		for reason in comparison["failure_reasons"]:
			print(f"- {reason}", file=sys.stderr)
		return 1
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
