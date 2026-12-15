#!/usr/bin/env python3

"""Validate a Reach benchmark contract and its benchmark report."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Sequence


class BenchmarkContractError(RuntimeError):
	"""Raised when a contract or benchmark report violates the contract."""


MEASUREMENT_KIND = "benchmark"
PENDING_BASELINE_COMMIT = "pending-foundation-merge"
BASELINE_ESTABLISHMENT = "baseline_establishment"
ENFORCED = "enforced"
COMPARISON_MODE = "same_job_baseline_and_candidate"

MINIMUM_REPETITIONS = 10
MAX_RELATIVE_TOLERANCE_PERCENT = 10.0
MAX_NOISE_BAND_MULTIPLIER = 10.0


def load_json(path: Path) -> Any:
	try:
		return json.loads(
			path.read_text(encoding="utf-8"),
			parse_constant=_reject_json_constant,
		)
	except OSError as error:
		raise BenchmarkContractError(f"cannot read JSON file '{path}': {error}") from error
	except json.JSONDecodeError as error:
		raise BenchmarkContractError(f"invalid JSON in '{path}': {error}") from error


def _reject_json_constant(value: str) -> Any:
	raise BenchmarkContractError(
		f"JSON file contains the non-finite constant '{value}'"
	)


def require_mapping(value: Any, description: str) -> dict[str, Any]:
	if not isinstance(value, dict):
		raise BenchmarkContractError(f"{description} must be a JSON object")
	return value


def require_non_empty_string(value: Any, description: str) -> str:
	if not isinstance(value, str) or not value.strip():
		raise BenchmarkContractError(f"{description} must be a non-empty string")
	return value


def require_string_list(value: Any, description: str) -> list[str]:
	if not isinstance(value, list) or not value:
		raise BenchmarkContractError(f"{description} must list at least one value")
	for item in value:
		require_non_empty_string(item, f"{description} contains an invalid value")
	return value


def is_sha256_digest(value: str) -> bool:
	if len(value) != 64:
		return False
	return all(character in "0123456789abcdefABCDEF" for character in value)


def is_git_commit_id(value: str) -> bool:
	if len(value) != 40:
		return False
	return all(character in "0123456789abcdefABCDEF" for character in value)


def require_number(
	value: Any,
	description: str,
	*,
	minimum: float | None = None,
	maximum: float | None = None,
) -> float:
	if isinstance(value, bool) or not isinstance(value, (int, float)):
		raise BenchmarkContractError(f"{description} must be a number")
	number = float(value)
	if not math.isfinite(number):
		raise BenchmarkContractError(f"{description} must be a finite number")
	if minimum is not None and number < minimum:
		raise BenchmarkContractError(
			f"{description} must be greater than or equal to {minimum}"
		)
	if maximum is not None and number > maximum:
		raise BenchmarkContractError(f"{description} must not exceed {maximum}")
	return number


def validate_metric_map(value: Any, description: str) -> dict[str, Any]:
	"""Validate a benchmark metric map keyed by benchmark name."""

	metrics = require_mapping(value, description)
	if not metrics:
		raise BenchmarkContractError(f"{description} must define at least one metric")

	for name, metric_value in metrics.items():
		require_non_empty_string(name, f"{description} metric name")
		metric = require_mapping(metric_value, f"{description}.{name}")
		for field in ("mean", "median", "stddev", "cv"):
			require_number(
				metric.get(field),
				f"{description}.{name}.{field}",
				minimum=0.0,
			)
		unit = require_non_empty_string(metric.get("unit"), f"{description}.{name}.unit")
		if unit != "ns":
			raise BenchmarkContractError(
				f"{description}.{name}.unit must be 'ns' for the v1 benchmark contract"
			)
		repetitions = metric.get("repetitions")
		if isinstance(repetitions, bool) or not isinstance(repetitions, int):
			raise BenchmarkContractError(
				f"{description}.{name}.repetitions must be an integer"
			)
		if repetitions < MINIMUM_REPETITIONS:
			raise BenchmarkContractError(
				f"{description}.{name}.repetitions must be at least "
				f"{MINIMUM_REPETITIONS}"
			)

	return metrics


def validate_benchmark_names(value: Any, description: str) -> list[str]:
	names = require_string_list(value, description)
	seen: set[str] = set()
	for name in names:
		if name in seen:
			raise BenchmarkContractError(f"{description} contains a duplicated benchmark: {name}")
		seen.add(name)
	return names


def validate_contract(contract: dict[str, Any]) -> None:
	for field in ("schema_version", "contract_id", "topic", "measurement_kind"):
		require_non_empty_string(contract.get(field), f"contract field '{field}'")

	if contract["measurement_kind"] != MEASUREMENT_KIND:
		raise BenchmarkContractError(
			f"contract measurement_kind must be '{MEASUREMENT_KIND}'"
		)

	metric = require_mapping(contract.get("metric"), "contract metric")
	require_non_empty_string(metric.get("name"), "contract metric name")
	require_non_empty_string(metric.get("unit"), "contract metric unit")

	dataset = require_mapping(contract.get("dataset"), "contract dataset")
	require_non_empty_string(dataset.get("name"), "contract dataset name")
	require_non_empty_string(dataset.get("checksum"), "contract dataset checksum")
	require_string_list(dataset.get("scope"), "contract dataset scope")
	require_string_list(dataset.get("source_scope"), "contract dataset source scope")

	baseline = require_mapping(contract.get("baseline"), "contract baseline")
	baseline_commit = require_non_empty_string(
		baseline.get("commit"), "contract baseline commit"
	)
	require_non_empty_string(baseline.get("policy"), "contract baseline policy")

	candidate = require_mapping(contract.get("candidate"), "contract candidate")
	require_non_empty_string(candidate.get("policy"), "contract candidate policy")

	environment = require_mapping(contract.get("environment"), "contract environment")
	require_string_list(environment.get("presets"), "contract environment presets")
	require_string_list(environment.get("build_types"), "contract environment build types")
	require_string_list(
		environment.get("architectures"), "contract environment architectures"
	)
	require_string_list(environment.get("flags"), "contract environment flags")
	compiler = require_mapping(environment.get("compiler"), "contract compiler")
	require_non_empty_string(compiler.get("id"), "contract compiler id")
	require_non_empty_string(
		compiler.get("version_prefix"), "contract compiler version prefix"
	)
	require_non_empty_string(
		environment.get("cache_state"), "contract environment cache state"
	)

	protocol = require_mapping(contract.get("protocol"), "contract protocol")
	for field in ("warm_up", "duration", "cache_assumption"):
		require_non_empty_string(protocol.get(field), f"contract protocol {field}")
	repetitions = protocol.get("repetitions")
	if isinstance(repetitions, bool) or not isinstance(repetitions, int):
		raise BenchmarkContractError("contract protocol repetitions must be an integer")
	if repetitions < MINIMUM_REPETITIONS:
		raise BenchmarkContractError(
			f"contract protocol repetitions must be at least {MINIMUM_REPETITIONS}"
		)

	require_non_empty_string(contract.get("noise_band"), "contract noise band")
	require_non_empty_string(
		contract.get("minimum_meaningful_delta"), "contract minimum meaningful delta"
	)
	require_string_list(
		contract.get("secondary_regression_limits"), "contract secondary regression limits"
	)

	gates = contract.get("gates")
	if not isinstance(gates, list) or not gates:
		raise BenchmarkContractError("contract must define at least one gate")
	gate_names: set[str] = set()
	gate_modes: set[str] = set()
	for gate_value in gates:
		gate = require_mapping(gate_value, "contract gate")
		name = require_non_empty_string(gate.get("name"), "contract gate name")
		if name in gate_names:
			raise BenchmarkContractError(f"contract gate is duplicated: {name}")
		gate_names.add(name)
		mode = require_non_empty_string(gate.get("mode"), f"contract gate '{name}' mode")
		if mode not in {BASELINE_ESTABLISHMENT, ENFORCED}:
			raise BenchmarkContractError(
				f"contract gate '{name}' has an unsupported mode: {mode}"
			)
		gate_modes.add(mode)
		require_string_list(gate.get("presets"), f"contract gate '{name}' presets")
		require_non_empty_string(gate.get("command"), f"contract gate '{name}' command")
		require_non_empty_string(
			gate.get("requirement"), f"contract gate '{name}' requirement"
		)
		validate_benchmark_names(
			gate.get("benchmarks"), f"contract gate '{name}' benchmarks"
		)

	if len(gate_modes) != 1:
		raise BenchmarkContractError(
			"every contract gate must use the same mode"
		)
	contract_mode = gate_modes.pop()

	artifacts = require_mapping(contract.get("artifacts"), "contract artifacts")
	for gate_name in gate_names:
		gate_artifacts = require_mapping(
			artifacts.get(gate_name), f"contract artifacts for gate '{gate_name}'"
		)
		for field in (
			"benchmark_report",
			"raw_benchmark_output",
			"baseline_benchmark_report",
			"comparison_report",
		):
			require_non_empty_string(
				gate_artifacts.get(field), f"contract artifacts for gate '{gate_name}' {field}"
			)

	result_schema = contract.get("result_schema")
	require_non_empty_string(result_schema, "contract result schema")
	comparison_result_schema = contract.get("comparison_result_schema")
	require_non_empty_string(comparison_result_schema, "contract comparison result schema")

	comparison = require_mapping(contract.get("comparison"), "contract comparison")
	comparison_mode = require_non_empty_string(
		comparison.get("mode"), "contract comparison mode"
	)
	if comparison_mode != COMPARISON_MODE:
		raise BenchmarkContractError(
			f"contract comparison has an unsupported mode: {comparison_mode}"
		)
	baseline_ref = require_non_empty_string(
		comparison.get("baseline_ref"), "contract comparison baseline ref"
	)
	if baseline_ref != baseline_commit:
		raise BenchmarkContractError(
			"contract comparison baseline ref must match the contract baseline commit"
		)
	require_number(
		comparison.get("relative_tolerance_percent"),
		"contract comparison relative tolerance percent",
		minimum=0.0,
		maximum=MAX_RELATIVE_TOLERANCE_PERCENT,
	)
	require_number(
		comparison.get("noise_band_multiplier"),
		"contract comparison noise band multiplier",
		minimum=1.0,
		maximum=MAX_NOISE_BAND_MULTIPLIER,
	)
	require_string_list(comparison.get("requirements"), "contract comparison requirements")
	require_string_list(comparison.get("fail_conditions"), "contract comparison fail conditions")

	if contract_mode == BASELINE_ESTABLISHMENT:
		if baseline_commit != PENDING_BASELINE_COMMIT:
			raise BenchmarkContractError(
				"a baseline-establishment contract must use the "
				f"'{PENDING_BASELINE_COMMIT}' baseline commit placeholder"
			)
		if baseline.get("dataset_checksum") is not None:
			raise BenchmarkContractError(
				"a baseline-establishment contract must not record a baseline checksum"
			)
		if baseline.get("metrics") is not None:
			raise BenchmarkContractError(
				"a baseline-establishment contract must not record baseline metrics"
			)
	else:
		if not is_git_commit_id(baseline_commit):
			raise BenchmarkContractError(
				"an enforced contract baseline commit must be a 40-character git commit id"
			)
		baseline_checksum = baseline.get("dataset_checksum")
		if not isinstance(baseline_checksum, str) or not is_sha256_digest(
			baseline_checksum
		):
			raise BenchmarkContractError(
				"an enforced contract must record a baseline dataset checksum"
			)
		baseline_metrics = validate_metric_map(
			baseline.get("metrics"), "contract baseline metrics"
		)
		for gate in gates:
			gate_benchmarks = gate["benchmarks"]
			if sorted(gate_benchmarks) != sorted(baseline_metrics):
				raise BenchmarkContractError(
					f"contract gate '{gate['name']}' must cover exactly the recorded "
					"baseline benchmarks"
				)


def report_metrics(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
	benchmarks = report.get("benchmarks")
	if not isinstance(benchmarks, list) or not benchmarks:
		raise BenchmarkContractError("benchmark report must contain benchmark entries")

	metrics: dict[str, dict[str, Any]] = {}
	for entry in benchmarks:
		if not isinstance(entry, dict):
			raise BenchmarkContractError("benchmark report entry must be an object")
		name = require_non_empty_string(entry.get("name"), "benchmark report entry name")
		if name in metrics:
			raise BenchmarkContractError(
				f"benchmark report contains a duplicated benchmark: {name}"
			)
		metrics[name] = {
			"mean": require_number(entry.get("mean"), f"benchmark '{name}' mean", minimum=0.0),
			"median": require_number(
				entry.get("median"), f"benchmark '{name}' median", minimum=0.0
			),
			"stddev": require_number(
				entry.get("stddev"), f"benchmark '{name}' stddev", minimum=0.0
			),
			"cv": require_number(entry.get("cv"), f"benchmark '{name}' cv", minimum=0.0),
			"unit": require_non_empty_string(
				entry.get("unit"), f"benchmark '{name}' unit"
			),
			"repetitions": int(entry.get("repetitions", 0)),
		}
	return metrics


def validate_report(contract: dict[str, Any], report: dict[str, Any]) -> None:
	validate_contract(contract)

	if report.get("contract_id") != contract["contract_id"]:
		raise BenchmarkContractError(
			"benchmark report contract ID does not match the measurement contract"
		)
	if report.get("schema_version") != contract["schema_version"]:
		raise BenchmarkContractError(
			"benchmark report schema version does not match the measurement contract"
		)

	gates = {
		gate["name"]: gate
		for gate in contract["gates"]
		if isinstance(gate, dict) and isinstance(gate.get("name"), str)
	}
	gate = report.get("gate")
	if not isinstance(gate, dict) or gate.get("name") not in gates:
		raise BenchmarkContractError(
			"benchmark report gate is not defined by the measurement contract"
		)
	contract_gate = gates[gate["name"]]

	preset = report.get("preset")
	if preset not in contract_gate["presets"]:
		raise BenchmarkContractError(
			f"benchmark report preset '{preset}' is not allowed for gate "
			f"'{contract_gate['name']}'"
		)
	architecture = report.get("architecture")
	if architecture not in contract["environment"]["architectures"]:
		raise BenchmarkContractError(
			f"benchmark report architecture '{architecture}' is not allowed by the contract"
		)

	compiler = contract["environment"]["compiler"]
	report_compiler = report.get("compiler")
	if not isinstance(report_compiler, str):
		raise BenchmarkContractError("benchmark report compiler must be a string")
	compiler_id, separator, compiler_version = report_compiler.partition(" ")
	if not separator or compiler_id != compiler["id"]:
		raise BenchmarkContractError(
			f"benchmark report compiler does not match the contract: {report_compiler}"
		)
	if not compiler_version.startswith(compiler["version_prefix"]):
		raise BenchmarkContractError(
			f"benchmark report compiler version does not match the contract: "
			f"{report_compiler}"
		)

	if report.get("source_scope") != contract["dataset"]["source_scope"]:
		raise BenchmarkContractError(
			"benchmark report source scope does not match the measurement contract"
		)

	report_checksum = require_non_empty_string(
		report.get("dataset_checksum"), "benchmark report dataset checksum"
	)
	if not is_sha256_digest(report_checksum):
		raise BenchmarkContractError(
			"benchmark report dataset checksum must be a sha256 hex digest"
		)

	protocol = require_mapping(report.get("protocol"), "benchmark report protocol")
	if protocol.get("repetitions") != contract["protocol"]["repetitions"]:
		raise BenchmarkContractError(
			"benchmark report repetition count does not match the measurement contract"
		)
	if protocol.get("threads") != 1:
		raise BenchmarkContractError(
			"benchmark report must record a single-threaded measurement"
		)

	if gate.get("mode") != contract_gate["mode"]:
		raise BenchmarkContractError("benchmark report gate mode does not match the contract")
	if gate.get("baseline_commit") != contract["baseline"]["commit"]:
		raise BenchmarkContractError(
			"benchmark report baseline commit does not match the contract"
		)

	metrics = report_metrics(report)
	observed = require_mapping(
		gate.get("observed"), "benchmark report gate observed metrics"
	)
	expected_observed = {
		name: round(metric["mean"], 6) for name, metric in metrics.items()
	}
	if observed != expected_observed:
		raise BenchmarkContractError(
			"benchmark report gate observations must match the report means"
		)

	if report.get("status") != "passed":
		raise BenchmarkContractError("benchmark report status must be 'passed'")


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Validate a benchmark contract and an optional benchmark report."
	)
	parser.add_argument("--contract", type=Path, required=True)
	parser.add_argument("--report", type=Path)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	contract_path = args.contract.resolve()
	report_path = args.report.resolve() if args.report else None

	try:
		contract = require_mapping(load_json(contract_path), "measurement contract")
		validate_contract(contract)
		if report_path is not None:
			report = require_mapping(load_json(report_path), "benchmark report")
			validate_report(contract, report)
	except BenchmarkContractError as error:
		print(f"benchmark contract validation failed: {error}", file=sys.stderr)
		return 1

	if report_path is None:
		print(f"benchmark contract validation passed: {contract_path}")
	else:
		print(f"benchmark contract validation passed: {report_path} matches {contract_path}")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
