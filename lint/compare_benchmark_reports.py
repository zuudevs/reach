#!/usr/bin/env python3

"""Compare a same-job baseline benchmark report against a candidate report."""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

sys.dont_write_bytecode = True

import validate_artifacts  # noqa: E402
import validate_benchmark_contract  # noqa: E402


class BenchmarkComparisonError(RuntimeError):
	"""Raised when a benchmark comparison cannot be produced."""


GATE_NAME = "container-layout"
COMPARISON_SCHEMA_VERSION = "v1.0.0"

VERDICT_PASSED = "passed"
VERDICT_INCONCLUSIVE = "inconclusive"
VERDICT_FAILED = "failed"


def default_repository_root() -> Path:
	return Path(__file__).resolve().parents[1]


def _reject_json_constant(value: str) -> Any:
	raise BenchmarkComparisonError(
		f"JSON file contains the non-finite constant '{value}'"
	)


def load_json(path: Path) -> Any:
	try:
		return json.loads(
			path.read_text(encoding="utf-8"),
			parse_constant=_reject_json_constant,
		)
	except OSError as error:
		raise BenchmarkComparisonError(f"cannot read JSON file '{path}': {error}") from error
	except json.JSONDecodeError as error:
		raise BenchmarkComparisonError(f"invalid JSON in '{path}': {error}") from error


def report_metrics(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
	metrics = validate_benchmark_contract.report_metrics(report)
	return metrics


def report_environment(report: dict[str, Any]) -> dict[str, str]:
	environment: dict[str, str] = {}
	for field in ("preset", "architecture", "compiler"):
		value = report.get(field)
		if not isinstance(value, str) or not value.strip():
			raise BenchmarkComparisonError(
				f"benchmark report {field} must be a non-empty string"
			)
		environment[field] = value
	return environment


def contract_gate(contract: dict[str, Any]) -> dict[str, Any]:
	matching_gates = [
		candidate
		for candidate in contract["gates"]
		if isinstance(candidate, dict) and candidate.get("name") == GATE_NAME
	]
	if len(matching_gates) != 1:
		raise BenchmarkComparisonError(
			f"measurement contract must define exactly one '{GATE_NAME}' gate"
		)
	gate = matching_gates[0]
	if gate.get("mode") != "enforced":
		raise BenchmarkComparisonError(
			"the benchmark comparison requires an enforced benchmark gate"
		)
	return gate


def evaluate_regression(
	baseline_mean: float,
	candidate_mean: float,
	candidate_stddev: float,
	baseline_stddev: float,
	relative_tolerance_percent: float,
	noise_band_multiplier: float,
) -> dict[str, Any]:
	"""Apply the contract regression rule to one benchmark.

	The baseline mean is the one measured in the same job and on the same
	runner, so the delta reflects the code change and not the machine. A
	regression is only a failure when it exceeds both the relative tolerance
	and the noise band. A delta inside either threshold is inconclusive, not a
	failure.
	"""

	absolute = candidate_mean - baseline_mean
	relative_percent = (
		(absolute / baseline_mean * 100.0) if baseline_mean else 0.0
	)

	relative_threshold = baseline_mean * (relative_tolerance_percent / 100.0)
	noise_band = noise_band_multiplier * max(candidate_stddev, baseline_stddev)
	threshold = max(relative_threshold, noise_band)

	if absolute <= 0:
		verdict = VERDICT_PASSED
	elif absolute <= threshold:
		verdict = VERDICT_INCONCLUSIVE
	else:
		verdict = VERDICT_FAILED

	return {
		"absolute": round(absolute, 6),
		"relative_percent": round(relative_percent, 6),
		"relative_threshold": round(relative_threshold, 6),
		"noise_band": round(noise_band, 6),
		"threshold": round(threshold, 6),
		"verdict": verdict,
	}


def build_checks(
	contract: dict[str, Any],
	baseline_report: dict[str, Any],
	candidate_report: dict[str, Any],
) -> tuple[list[dict[str, str]], list[str], dict[str, Any], dict[str, Any]]:
	checks: list[dict[str, str]] = []
	failures: list[str] = []

	tolerance = float(contract["comparison"]["relative_tolerance_percent"])
	multiplier = float(contract["comparison"]["noise_band_multiplier"])
	recorded_metrics = contract["baseline"]["metrics"]
	candidate_metrics = report_metrics(candidate_report)
	measured_baseline_metrics = report_metrics(baseline_report)

	baseline_failures: list[str] = []
	if baseline_report.get("schema_version") != contract["schema_version"]:
		baseline_failures.append(
			"baseline report schema version does not match the measurement contract"
		)
	if baseline_report.get("contract_id") != contract["contract_id"]:
		baseline_failures.append(
			"baseline report contract ID does not match the measurement contract"
		)
	preset = baseline_report.get("preset")
	if preset not in contract["environment"]["presets"]:
		baseline_failures.append(
			f"baseline report preset '{preset}' is not allowed by the contract"
		)
	architecture = baseline_report.get("architecture")
	if architecture not in contract["environment"]["architectures"]:
		baseline_failures.append(
			f"baseline report architecture '{architecture}' is not allowed by the contract"
		)
	compiler = contract["environment"]["compiler"]
	report_compiler = baseline_report.get("compiler")
	if not isinstance(report_compiler, str):
		baseline_failures.append("baseline report compiler must be a string")
	else:
		compiler_id, separator, compiler_version = report_compiler.partition(" ")
		if not separator or compiler_id != compiler["id"]:
			baseline_failures.append(
				f"baseline report compiler does not match the contract: {report_compiler}"
			)
		elif not compiler_version.startswith(compiler["version_prefix"]):
			baseline_failures.append(
				"baseline report compiler version does not match the contract: "
				f"{report_compiler}"
			)
	if baseline_report.get("source_scope") != contract["dataset"]["source_scope"]:
		baseline_failures.append(
			"baseline report source scope does not match the measurement contract"
		)
	if baseline_report.get("dataset_checksum") != contract["baseline"]["dataset_checksum"]:
		baseline_failures.append(
			"baseline report dataset checksum does not match the recorded baseline "
			"checksum"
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
		validate_benchmark_contract.validate_report(contract, candidate_report)
	except validate_benchmark_contract.BenchmarkContractError as error:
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

	minimums = contract_gate(contract)["benchmarks"]
	missing_failures: list[str] = []
	for name in minimums:
		if name not in candidate_metrics:
			missing_failures.append(
				f"the candidate report is missing the gated benchmark '{name}'"
			)
	checks.append(
		{
			"name": "candidate_benchmark_coverage",
			"status": "failed" if missing_failures else "passed",
			"detail": (
				"; ".join(missing_failures)
				if missing_failures
				else "the candidate report contains every gated benchmark"
			),
		}
	)
	failures.extend(missing_failures)

	delta: dict[str, Any] = {}
	noise_band: dict[str, Any] = {}
	thresholds: dict[str, Any] = {}
	verdicts: dict[str, str] = {}
	regression_failures: list[str] = []

	for name in sorted(recorded_metrics):
		if name not in candidate_metrics or name not in measured_baseline_metrics:
			regression_failures.append(
				f"the benchmark '{name}' is missing from a comparison report"
			)
			continue

		candidate = candidate_metrics[name]
		measured_baseline = measured_baseline_metrics[name]

		evaluation = evaluate_regression(
			float(measured_baseline["mean"]),
			float(candidate["mean"]),
			float(candidate["stddev"]),
			float(measured_baseline["stddev"]),
			tolerance,
			multiplier,
		)
		delta[name] = {
			"absolute": evaluation["absolute"],
			"relative_percent": evaluation["relative_percent"],
		}
		noise_band[name] = evaluation["noise_band"]
		thresholds[name] = {
			"relative_threshold": evaluation["relative_threshold"],
			"absolute_threshold": evaluation["threshold"],
		}
		verdicts[name] = evaluation["verdict"]

		if evaluation["verdict"] == VERDICT_FAILED:
			regression_failures.append(
				f"candidate '{name}' regressed by {evaluation['absolute']:.6f} ns "
				f"({evaluation['relative_percent']:.6f}%) from the same-job baseline "
				f"{float(measured_baseline['mean']):.6f} ns, which exceeds both the "
				f"{tolerance:.6f}% relative threshold "
				f"({evaluation['relative_threshold']:.6f} ns) and the noise band "
				f"({evaluation['noise_band']:.6f} ns)"
			)

	checks.append(
		{
			"name": "candidate_non_regression",
			"status": "failed" if regression_failures else "passed",
			"detail": (
				"; ".join(regression_failures)
				if regression_failures
				else "no candidate benchmark regressed beyond both the relative "
				"threshold and the noise band"
			),
		}
	)
	failures.extend(regression_failures)

	drift: dict[str, Any] = {}
	for name, recorded in sorted(recorded_metrics.items()):
		if name not in measured_baseline_metrics:
			continue
		recorded_mean = float(recorded["mean"])
		measured_mean = float(measured_baseline_metrics[name]["mean"])
		drift_value = abs(measured_mean - recorded_mean)
		band = multiplier * max(
			float(recorded["stddev"]), float(measured_baseline_metrics[name]["stddev"])
		)
		drift[name] = {
			"absolute": round(drift_value, 6),
			"relative_percent": round(
				(drift_value / recorded_mean * 100.0) if recorded_mean else 0.0, 6
			),
			"noise_band": round(band, 6),
			"within_noise_band": drift_value <= band,
		}

	return (
		checks,
		failures,
		delta,
		{
			"noise_band": noise_band,
			"thresholds": thresholds,
			"verdicts": verdicts,
			"drift": drift,
		},
	)


def build_comparison(
	contract: dict[str, Any],
	baseline_report: dict[str, Any],
	candidate_report: dict[str, Any],
	candidate_commit: str | None,
) -> dict[str, Any]:
	checks, failures, delta, detail = build_checks(
		contract,
		baseline_report,
		candidate_report,
	)
	candidate_metrics = report_metrics(candidate_report)
	measured_baseline_metrics = report_metrics(baseline_report)
	recorded_metrics = contract["baseline"]["metrics"]

	return {
		"schema_version": COMPARISON_SCHEMA_VERSION,
		"generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
		"contract_id": contract["contract_id"],
		"status": "failed" if failures else "passed",
		"relative_tolerance_percent": float(
			contract["comparison"]["relative_tolerance_percent"]
		),
		"noise_band_multiplier": float(contract["comparison"]["noise_band_multiplier"]),
		"baseline": {
			"commit": contract["baseline"]["commit"],
			"dataset_checksum": contract["baseline"]["dataset_checksum"],
			"recorded_metrics": {
				name: {
					"mean": float(metric["mean"]),
					"median": float(metric["median"]),
					"stddev": float(metric["stddev"]),
					"cv": float(metric["cv"]),
					"unit": metric["unit"],
					"repetitions": int(metric["repetitions"]),
				}
				for name, metric in recorded_metrics.items()
			},
			"measured_metrics": {
				name: {
					"mean": float(metric["mean"]),
					"median": float(metric["median"]),
					"stddev": float(metric["stddev"]),
					"cv": float(metric["cv"]),
					"unit": metric["unit"],
					"repetitions": int(metric["repetitions"]),
				}
				for name, metric in measured_baseline_metrics.items()
			},
			"measured_environment": report_environment(baseline_report),
		},
		"candidate": {
			"commit": candidate_commit,
			"dataset_checksum": candidate_report.get("dataset_checksum"),
			"metrics": {
				name: {
					"mean": float(metric["mean"]),
					"median": float(metric["median"]),
					"stddev": float(metric["stddev"]),
					"cv": float(metric["cv"]),
					"unit": metric["unit"],
					"repetitions": int(metric["repetitions"]),
				}
				for name, metric in candidate_metrics.items()
			},
			"environment": report_environment(candidate_report),
		},
		"delta": delta,
		"noise_band": detail["noise_band"],
		"thresholds": detail["thresholds"],
		"verdicts": detail["verdicts"],
		"baseline_drift": detail["drift"],
		"checks": checks,
		"failure_reasons": failures,
	}


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description=(
			"Compare a same-job baseline benchmark report against a candidate "
			"benchmark report."
		)
	)
	parser.add_argument("--contract", type=Path, required=True)
	parser.add_argument("--baseline-report", type=Path, required=True)
	parser.add_argument("--candidate-report", type=Path, required=True)
	parser.add_argument("--output", type=Path, required=True)
	parser.add_argument("--schema", type=Path, required=True)
	parser.add_argument("--benchmark-schema", type=Path)
	parser.add_argument("--candidate-commit")
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	args.contract = args.contract.resolve()
	args.baseline_report = args.baseline_report.resolve()
	args.candidate_report = args.candidate_report.resolve()
	args.output = args.output.resolve()
	args.schema = args.schema.resolve()
	benchmark_schema = (
		args.benchmark_schema.resolve()
		if args.benchmark_schema is not None
		else default_repository_root() / "specs" / "v1" / "benchmark.schema.json"
	)

	try:
		contract = validate_benchmark_contract.require_mapping(
			load_json(args.contract), "measurement contract"
		)
		validate_benchmark_contract.validate_contract(contract)
		baseline_report = validate_benchmark_contract.require_mapping(
			load_json(args.baseline_report), "baseline benchmark report"
		)
		candidate_report = validate_benchmark_contract.require_mapping(
			load_json(args.candidate_report), "candidate benchmark report"
		)
		validate_artifacts.validate(benchmark_schema, args.baseline_report)
		validate_artifacts.validate(benchmark_schema, args.candidate_report)

		comparison = build_comparison(
			contract,
			baseline_report,
			candidate_report,
			args.candidate_commit,
		)
		validate_artifacts.validate_artifact(
			args.schema,
			comparison,
			f"comparison artifact '{args.output}'",
		)
		args.output.parent.mkdir(parents=True, exist_ok=True)
		args.output.write_text(
			json.dumps(comparison, indent=2, ensure_ascii=False) + "\n",
			encoding="utf-8",
		)
	except (RuntimeError, OSError) as error:
		print(f"benchmark comparison failed: {error}", file=sys.stderr)
		return 1

	print(f"benchmark comparison written: {args.output}")
	for name in sorted(comparison["verdicts"]):
		delta = comparison["delta"][name]
		print(
			f"  {name}: candidate {comparison['candidate']['metrics'][name]['mean']:.6f} ns "
			f"same-job baseline "
			f"{comparison['baseline']['measured_metrics'][name]['mean']:.6f} ns "
			f"delta {delta['absolute']:+.6f} ns ({delta['relative_percent']:+.6f}%) "
			f"verdict {comparison['verdicts'][name]}"
		)
	for name in sorted(comparison["baseline_drift"]):
		drift = comparison["baseline_drift"][name]
		print(
			f"  {name}: baseline re-measured at "
			f"{comparison['baseline']['measured_metrics'][name]['mean']:.6f} ns, "
			f"recorded {comparison['baseline']['recorded_metrics'][name]['mean']:.6f} ns, "
			f"drift {drift['absolute']:.6f} ns ({drift['relative_percent']:.6f}%), "
			f"noise band {drift['noise_band']:.6f} ns, "
			f"within band: {str(drift['within_noise_band']).lower()}"
		)
	if comparison["status"] != "passed":
		print("benchmark comparison failed:", file=sys.stderr)
		for reason in comparison["failure_reasons"]:
			print(f"- {reason}", file=sys.stderr)
		return 1
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
