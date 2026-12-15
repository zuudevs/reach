#!/usr/bin/env python3

"""Validate a Reach coverage report against its versioned measurement contract."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Sequence


class CoverageContractError(RuntimeError):
	"""Raised when a contract or coverage report violates the contract."""


MAX_COMPARISON_TOLERANCE = 0.1


def load_json(path: Path) -> Any:
	try:
		return json.loads(
			path.read_text(encoding="utf-8"),
			parse_constant=_reject_json_constant,
		)
	except OSError as error:
		raise CoverageContractError(f"cannot read JSON file '{path}': {error}") from error
	except json.JSONDecodeError as error:
		raise CoverageContractError(f"invalid JSON in '{path}': {error}") from error


def _reject_json_constant(value: str) -> Any:
	raise CoverageContractError(
		f"JSON file contains the non-finite constant '{value}'"
	)


def require_mapping(value: Any, description: str) -> dict[str, Any]:
	if not isinstance(value, dict):
		raise CoverageContractError(f"{description} must be a JSON object")
	return value


def require_non_empty_string(value: Any, description: str) -> str:
	if not isinstance(value, str) or not value.strip():
		raise CoverageContractError(f"{description} must be a non-empty string")
	return value


def require_string_list(value: Any, description: str) -> list[str]:
	if not isinstance(value, list) or not value:
		raise CoverageContractError(f"{description} must list at least one value")
	for item in value:
		require_non_empty_string(item, f"{description} contains an invalid value")
	return value


def validate_minimums(value: Any, description: str) -> dict[str, float | None]:
	minimums = require_mapping(value, description)
	if set(minimums) != {"line", "function", "region"}:
		raise CoverageContractError(
			f"{description} must define line, function, and region minimums"
		)
	for name, minimum in minimums.items():
		if minimum is None:
			continue
		if isinstance(minimum, bool) or not isinstance(minimum, (int, float)):
			raise CoverageContractError(f"{description}.{name} must be a number or null")
		if not 0 <= minimum <= 100:
			raise CoverageContractError(f"{description}.{name} must be between 0 and 100")
	return minimums


def is_sha256_digest(value: str) -> bool:
	if len(value) != 64:
		return False
	return all(character in "0123456789abcdefABCDEF" for character in value)


def is_git_commit_id(value: str) -> bool:
	if len(value) != 40:
		return False
	return all(character in "0123456789abcdefABCDEF" for character in value)


def validate_metric_set(value: Any, description: str) -> dict[str, Any]:
	"""Validate a line/function/region metric set and its internal consistency."""

	metrics = require_mapping(value, description)
	if set(metrics) != {"line", "function", "region"}:
		raise CoverageContractError(
			f"{description} must define line, function, and region metrics"
		)
	for name, metric_value in metrics.items():
		metric = require_mapping(metric_value, f"{description}.{name}")
		covered = metric.get("covered")
		total = metric.get("total")
		percent = metric.get("percent")
		if isinstance(covered, bool) or not isinstance(covered, int) or covered < 0:
			raise CoverageContractError(
				f"{description}.{name}.covered must be a non-negative integer"
			)
		if isinstance(total, bool) or not isinstance(total, int) or total < 0:
			raise CoverageContractError(
				f"{description}.{name}.total must be a non-negative integer"
			)
		if covered > total:
			raise CoverageContractError(f"{description}.{name} covered count exceeds its total")
		if isinstance(percent, bool) or not isinstance(percent, (int, float)):
			raise CoverageContractError(f"{description}.{name}.percent must be a number")
		if not math.isfinite(float(percent)) or not 0 <= percent <= 100:
			raise CoverageContractError(
				f"{description}.{name}.percent must be a finite number between 0 and 100"
			)
		expected_percent = round(covered / total * 100.0, 6) if total else 0.0
		if abs(float(percent) - expected_percent) > 1e-6:
			raise CoverageContractError(
				f"{description}.{name}.percent does not match its covered and total counts"
			)
	return metrics


def validate_contract(contract: dict[str, Any]) -> None:
	for field in ("schema_version", "contract_id", "topic", "measurement_kind"):
		require_non_empty_string(contract.get(field), f"contract field '{field}'")

	metric = require_mapping(contract.get("metric"), "contract metric")
	require_non_empty_string(metric.get("name"), "contract metric name")
	require_non_empty_string(metric.get("unit"), "contract metric unit")

	dataset = require_mapping(contract.get("dataset"), "contract dataset")
	require_non_empty_string(dataset.get("name"), "contract dataset name")
	require_non_empty_string(dataset.get("checksum"), "contract dataset checksum")
	require_string_list(dataset.get("scope"), "contract dataset scope")
	require_string_list(dataset.get("source_scope"), "contract dataset source scope")
	checksum_value = dataset.get("checksum_value")
	if checksum_value is not None:
		require_non_empty_string(checksum_value, "contract dataset checksum value")
		if not is_sha256_digest(checksum_value):
			raise CoverageContractError(
				"contract dataset checksum value must be a sha256 hex digest"
			)

	baseline = require_mapping(contract.get("baseline"), "contract baseline")
	baseline_commit = require_non_empty_string(
		baseline.get("commit"), "contract baseline commit"
	)
	if not is_git_commit_id(baseline_commit):
		raise CoverageContractError(
			"contract baseline commit must be a 40-character git commit id"
		)
	require_non_empty_string(baseline.get("policy"), "contract baseline policy")
	baseline_checksum = require_non_empty_string(
		baseline.get("dataset_checksum"), "contract baseline dataset checksum"
	)
	if not is_sha256_digest(baseline_checksum):
		raise CoverageContractError(
			"contract baseline dataset checksum must be a sha256 hex digest"
		)
	baseline_metrics = validate_metric_set(
		baseline.get("metrics"), "contract baseline metrics"
	)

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

	protocol = require_mapping(contract.get("protocol"), "contract protocol")
	for field in ("warm_up", "duration", "cache_assumption"):
		require_non_empty_string(protocol.get(field), f"contract protocol {field}")
	repetitions = protocol.get("repetitions")
	if isinstance(repetitions, bool) or not isinstance(repetitions, int) or repetitions < 1:
		raise CoverageContractError("contract protocol repetitions must be a positive integer")

	require_non_empty_string(contract.get("noise_band"), "contract noise band")
	require_non_empty_string(
		contract.get("minimum_meaningful_delta"), "contract minimum meaningful delta"
	)
	require_string_list(
		contract.get("secondary_regression_limits"), "contract secondary regression limits"
	)

	gates = contract.get("gates")
	if not isinstance(gates, list) or not gates:
		raise CoverageContractError("contract must define at least one gate")
	gate_names: set[str] = set()
	for gate_value in gates:
		gate = require_mapping(gate_value, "contract gate")
		name = require_non_empty_string(gate.get("name"), "contract gate name")
		if name in gate_names:
			raise CoverageContractError(f"contract gate is duplicated: {name}")
		gate_names.add(name)
		mode = require_non_empty_string(gate.get("mode"), f"contract gate '{name}' mode")
		if mode not in {"baseline_establishment", "enforced"}:
			raise CoverageContractError(
				f"contract gate '{name}' has an unsupported mode: {mode}"
			)
		require_string_list(gate.get("presets"), f"contract gate '{name}' presets")
		require_non_empty_string(
			gate.get("command"), f"contract gate '{name}' command"
		)
		require_non_empty_string(
			gate.get("requirement"), f"contract gate '{name}' requirement"
		)
		minimums = validate_minimums(
			gate.get("minimums"), f"contract gate '{name}' minimums"
		)
		if mode == "baseline_establishment" and any(
			minimum is not None for minimum in minimums.values()
		):
			raise CoverageContractError(
				f"contract gate '{name}' cannot define numeric minimums while establishing a baseline"
			)
		if mode == "enforced" and any(
			minimum is None for minimum in minimums.values()
		):
			raise CoverageContractError(
				f"contract gate '{name}' must define every numeric minimum when enforced"
			)

	artifacts = require_mapping(contract.get("artifacts"), "contract artifacts")
	for gate_name in gate_names:
		gate_artifacts = require_mapping(
			artifacts.get(gate_name), f"contract artifacts for gate '{gate_name}'"
		)
		for field in (
			"coverage_report",
			"lcov",
			"junit_xml",
			"raw_profile_glob",
			"intermediate_profdata",
		):
			require_non_empty_string(
				gate_artifacts.get(field), f"contract artifacts for gate '{gate_name}' {field}"
			)

	result_schema = contract.get("result_schema")
	require_non_empty_string(result_schema, "contract result schema")

	comparison = require_mapping(contract.get("comparison"), "contract comparison")
	comparison_mode = require_non_empty_string(
		comparison.get("mode"), "contract comparison mode"
	)
	if comparison_mode != "same_job_baseline_and_candidate":
		raise CoverageContractError(
			f"contract comparison has an unsupported mode: {comparison_mode}"
		)
	baseline_ref = require_non_empty_string(
		comparison.get("baseline_ref"), "contract comparison baseline ref"
	)
	if baseline_ref != baseline["commit"]:
		raise CoverageContractError(
			"contract comparison baseline ref must match the contract baseline commit"
		)
	tolerance = comparison.get("tolerance_percentage_points")
	if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
		raise CoverageContractError(
			"contract comparison tolerance must be a number"
		)
	if not math.isfinite(float(tolerance)) or tolerance < 0:
		raise CoverageContractError(
			"contract comparison tolerance must be a finite non-negative number"
		)
	if tolerance > MAX_COMPARISON_TOLERANCE:
		raise CoverageContractError(
			"contract comparison tolerance must not exceed "
			f"{MAX_COMPARISON_TOLERANCE} percentage points"
		)
	require_string_list(comparison.get("requirements"), "contract comparison requirements")
	require_string_list(
		comparison.get("fail_conditions"), "contract comparison fail conditions"
	)

	comparison_result_schema = contract.get("comparison_result_schema")
	require_non_empty_string(comparison_result_schema, "contract comparison result schema")

	for gate_name in gate_names:
		gate_artifacts = artifacts[gate_name]
		for field in ("baseline_coverage_report", "comparison_report"):
			require_non_empty_string(
				gate_artifacts.get(field),
				f"contract artifacts for gate '{gate_name}' {field}",
			)

	for gate_value in gates:
		gate = require_mapping(gate_value, "contract gate")
		name = gate["name"]
		if gate["mode"] != "enforced":
			raise CoverageContractError(
				f"contract gate '{name}' must be enforced when a comparison block is present"
			)
		minimums = gate["minimums"]
		for metric_name, recorded_metric in baseline_metrics.items():
			minimum = minimums[metric_name]
			expected_minimum = round(
				float(recorded_metric["percent"]) - float(tolerance),
				6,
			)
			if abs(float(minimum) - expected_minimum) > 1e-6:
				raise CoverageContractError(
					f"contract gate '{name}' minimum for '{metric_name}' must equal the "
					"recorded baseline percent minus the comparison tolerance "
					f"({expected_minimum:.6f})"
				)


def validate_report(contract: dict[str, Any], report: dict[str, Any]) -> None:
	validate_contract(contract)

	if report.get("contract_id") != contract["contract_id"]:
		raise CoverageContractError(
			"coverage report contract ID does not match the measurement contract"
		)
	if report.get("schema_version") != contract["schema_version"]:
		raise CoverageContractError(
			"coverage report schema version does not match the measurement contract"
		)

	gates = {
		gate["name"]: gate
		for gate in contract["gates"]
		if isinstance(gate, dict) and isinstance(gate.get("name"), str)
	}
	gate = report.get("gate")
	if not isinstance(gate, dict) or gate.get("name") not in gates:
		raise CoverageContractError(
			"coverage report gate is not defined by the measurement contract"
		)
	contract_gate = gates[gate["name"]]

	preset = report.get("preset")
	if preset not in contract_gate["presets"]:
		raise CoverageContractError(
			f"coverage report preset '{preset}' is not allowed for gate '{gate['name']}'"
		)
	architecture = report.get("architecture")
	if architecture not in contract["environment"]["architectures"]:
		raise CoverageContractError(
			f"coverage report architecture '{architecture}' is not allowed by the contract"
		)

	compiler = contract["environment"]["compiler"]
	report_compiler = report.get("compiler")
	if not isinstance(report_compiler, str):
		raise CoverageContractError("coverage report compiler must be a string")
	compiler_id, separator, compiler_version = report_compiler.partition(" ")
	if not separator or compiler_id != compiler["id"]:
		raise CoverageContractError(
			f"coverage report compiler does not match the contract: {report_compiler}"
		)
	if not compiler_version.startswith(compiler["version_prefix"]):
		raise CoverageContractError(
			f"coverage report compiler version does not match the contract: {report_compiler}"
		)

	expected_source_scope = contract["dataset"]["source_scope"]
	if report.get("source_scope") != expected_source_scope:
		raise CoverageContractError(
			"coverage report source scope does not match the measurement contract"
		)

	report_checksum = require_non_empty_string(
		report.get("dataset_checksum"), "coverage report dataset checksum"
	)
	if not is_sha256_digest(report_checksum):
		raise CoverageContractError(
			"coverage report dataset checksum must be a sha256 hex digest"
		)
	expected_checksum = contract["dataset"].get("checksum_value")
	if expected_checksum is not None and report_checksum != expected_checksum:
		raise CoverageContractError(
			"coverage report dataset checksum does not match the measurement contract"
		)

	expected_minimums = {
		metric_name: (
			None if minimum is None else float(minimum)
		)
		for metric_name, minimum in contract_gate["minimums"].items()
	}
	if gate.get("minimums") != expected_minimums:
		raise CoverageContractError(
			"coverage report gate minimums do not match the measurement contract"
		)

	if gate.get("mode") != contract_gate["mode"]:
		raise CoverageContractError("coverage report gate mode does not match the contract")
	if gate.get("baseline_commit") != contract["baseline"]["commit"]:
		raise CoverageContractError(
			"coverage report baseline commit does not match the contract"
		)

	summary = validate_metric_set(report.get("summary"), "coverage report summary")
	observed = require_mapping(gate.get("observed"), "coverage report gate observed metrics")
	if observed != summary:
		raise CoverageContractError(
			"coverage report gate observations must match the report summary"
		)

	minimums = contract_gate["minimums"]
	if contract_gate["mode"] == "enforced":
		for metric_name, minimum in minimums.items():
			metric = require_mapping(summary.get(metric_name), f"coverage {metric_name} metric")
			percent = metric.get("percent")
			if isinstance(percent, bool) or not isinstance(percent, (int, float)):
				raise CoverageContractError(
					f"coverage {metric_name} percent must be a number"
				)
			if float(percent) + 1e-9 < float(minimum):
				raise CoverageContractError(
					f"coverage {metric_name} coverage {float(percent):.4f}% is below "
					f"the required {float(minimum):.4f}%"
				)

	expected_status = "passed"
	if contract_gate["mode"] == "enforced":
		for metric_name, minimum in minimums.items():
			metric = require_mapping(summary.get(metric_name), f"coverage {metric_name} metric")
			if float(metric["percent"]) + 1e-9 < minimum:
				expected_status = "failed"
				break
	if gate.get("status") != expected_status:
		raise CoverageContractError("coverage report gate status is inconsistent")
	if report.get("status") != expected_status:
		raise CoverageContractError("coverage report status is inconsistent")


def validate_baseline_measurement(
	contract: dict[str, Any],
	report: dict[str, Any],
) -> list[str]:
	"""Validate a re-measured baseline report against the recorded baseline.

	Returns the list of failures instead of raising so that the comparison
	report can document every reason the baseline identity check failed.
	"""

	failures: list[str] = []

	if report.get("schema_version") != contract["schema_version"]:
		failures.append(
			"baseline report schema version does not match the measurement contract"
		)
	if report.get("contract_id") != contract["contract_id"]:
		failures.append(
			"baseline report contract ID does not match the measurement contract"
		)

	preset = report.get("preset")
	if preset not in contract["environment"]["presets"]:
		failures.append(f"baseline report preset '{preset}' is not allowed by the contract")
	architecture = report.get("architecture")
	if architecture not in contract["environment"]["architectures"]:
		failures.append(
			f"baseline report architecture '{architecture}' is not allowed by the contract"
		)

	compiler = contract["environment"]["compiler"]
	report_compiler = report.get("compiler")
	if not isinstance(report_compiler, str):
		failures.append("baseline report compiler must be a string")
	else:
		compiler_id, separator, compiler_version = report_compiler.partition(" ")
		if not separator or compiler_id != compiler["id"]:
			failures.append(
				f"baseline report compiler does not match the contract: {report_compiler}"
			)
		elif not compiler_version.startswith(compiler["version_prefix"]):
			failures.append(
				"baseline report compiler version does not match the contract: "
				f"{report_compiler}"
			)

	if report.get("source_scope") != contract["dataset"]["source_scope"]:
		failures.append("baseline report source scope does not match the measurement contract")

	baseline_checksum = contract["baseline"]["dataset_checksum"]
	report_checksum = report.get("dataset_checksum")
	if report_checksum != baseline_checksum:
		failures.append(
			"baseline report dataset checksum does not match the recorded baseline "
			f"checksum: {report_checksum}"
		)

	return failures


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Validate a coverage report against its versioned measurement contract."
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
			report = require_mapping(load_json(report_path), "coverage report")
			validate_report(contract, report)
	except CoverageContractError as error:
		print(f"coverage contract validation failed: {error}", file=sys.stderr)
		return 1

	if report_path is None:
		print(f"coverage contract validation passed: {contract_path}")
	else:
		print(f"coverage contract validation passed: {report_path} matches {contract_path}")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
