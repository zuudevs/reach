#!/usr/bin/env python3

"""Validate a Reach test report against its versioned measurement contract."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence


class ContractValidationError(RuntimeError):
	"""Raised when a contract or test report violates the contract."""


def load_json(path: Path) -> Any:
	try:
		return json.loads(path.read_text(encoding="utf-8"))
	except OSError as error:
		raise ContractValidationError(f"cannot read JSON file '{path}': {error}") from error
	except json.JSONDecodeError as error:
		raise ContractValidationError(f"invalid JSON in '{path}': {error}") from error


def require_mapping(value: Any, description: str) -> dict[str, Any]:
	if not isinstance(value, dict):
		raise ContractValidationError(f"{description} must be a JSON object")
	return value


def validate_contract(contract: dict[str, Any]) -> None:
	for field in ("schema_version", "contract_id", "topic", "measurement_kind"):
		if not isinstance(contract.get(field), str) or not contract[field].strip():
			raise ContractValidationError(
				f"contract field '{field}' must be a non-empty string"
			)

	environment = require_mapping(contract.get("environment"), "contract environment")
	compiler = require_mapping(environment.get("compiler"), "contract compiler")
	for field in ("id", "version_prefix"):
		if not isinstance(compiler.get(field), str) or not compiler[field]:
			raise ContractValidationError(
				f"contract compiler field '{field}' must be a non-empty string"
			)

	architectures = environment.get("architectures")
	if not isinstance(architectures, list) or not architectures:
		raise ContractValidationError(
			"contract environment must list at least one architecture"
		)

	gates = contract.get("gates")
	if not isinstance(gates, list) or not gates:
		raise ContractValidationError("contract must define at least one gate")

	gate_names: set[str] = set()
	for gate_value in gates:
		gate = require_mapping(gate_value, "contract gate")
		name = gate.get("name")
		if not isinstance(name, str) or not name:
			raise ContractValidationError("contract gate must have a non-empty name")
		if name in gate_names:
			raise ContractValidationError(f"contract gate is duplicated: {name}")
		gate_names.add(name)

		presets = gate.get("presets")
		if not isinstance(presets, list) or not presets:
			raise ContractValidationError(
				f"contract gate '{name}' must list at least one preset"
			)
		if any(not isinstance(preset, str) or not preset for preset in presets):
			raise ContractValidationError(
				f"contract gate '{name}' contains an invalid preset"
			)

	artifacts = require_mapping(contract.get("artifacts"), "contract artifacts")
	for gate_name in gate_names:
		gate_artifacts = require_mapping(
			artifacts.get(gate_name),
			f"contract artifacts for gate '{gate_name}'",
		)
		for field in ("test_report", "junit_xml"):
			if not isinstance(gate_artifacts.get(field), str) or not gate_artifacts[field]:
				raise ContractValidationError(
					f"contract artifacts for gate '{gate_name}' must define '{field}'"
				)

	result_schema = contract.get("result_schema")
	if not isinstance(result_schema, str) or not result_schema:
		raise ContractValidationError(
			"contract must define a non-empty 'result_schema' path"
		)


def validate_report(
	contract: dict[str, Any],
	report: dict[str, Any],
	schema_path: Path | None = None,
	report_path: Path | None = None,
	junit_path: Path | None = None,
) -> None:
	validate_contract(contract)

	if report.get("contract_id") != contract["contract_id"]:
		raise ContractValidationError(
			"report contract ID does not match the measurement contract"
		)
	if report.get("schema_version") != contract["schema_version"]:
		raise ContractValidationError(
			"report schema version does not match the measurement contract"
		)

	gate_name = report.get("gate")
	gates = {
		gate["name"]: gate
		for gate in contract["gates"]
		if isinstance(gate, dict) and isinstance(gate.get("name"), str)
	}
	if gate_name not in gates:
		raise ContractValidationError(
			f"report gate is not defined by the measurement contract: {gate_name}"
		)

	preset = report.get("preset")
	if preset not in gates[gate_name]["presets"]:
		raise ContractValidationError(
			f"report preset '{preset}' is not allowed for gate '{gate_name}'"
		)

	architecture = report.get("architecture")
	if architecture not in contract["environment"]["architectures"]:
		raise ContractValidationError(
			f"report architecture is not allowed by the contract: {architecture}"
		)

	compiler = contract["environment"]["compiler"]
	report_compiler = report.get("compiler")
	if not isinstance(report_compiler, str):
		raise ContractValidationError("report compiler must be a string")
	compiler_id, separator, compiler_version = report_compiler.partition(" ")
	if not separator or compiler_id != compiler["id"]:
		raise ContractValidationError(
			f"report compiler does not match the contract: {report_compiler}"
		)
	if not compiler_version.startswith(compiler["version_prefix"]):
		raise ContractValidationError(
			f"report compiler version does not match the contract: {report_compiler}"
		)

	if schema_path is not None:
		expected_schema = Path(contract["result_schema"]).as_posix()
		if not schema_path.as_posix().endswith(expected_schema):
			raise ContractValidationError(
				"report schema path does not match the contract result schema"
			)

	gate_artifacts = contract["artifacts"][gate_name]
	if report_path is not None:
		expected_report = (
			Path(gate_artifacts["test_report"])
			.as_posix()
			.replace("<preset>", str(report["preset"]))
		)
		if not report_path.as_posix().endswith(expected_report):
			raise ContractValidationError(
				"test report path does not match the contract artifact path"
			)
	if junit_path is not None:
		expected_junit = (
			Path(gate_artifacts["junit_xml"])
			.as_posix()
			.replace("<preset>", str(report["preset"]))
		)
		if not junit_path.as_posix().endswith(expected_junit):
			raise ContractValidationError(
				"JUnit path does not match the contract artifact path"
			)


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Validate a test report against a versioned measurement contract."
	)
	parser.add_argument("--contract", type=Path, required=True)
	parser.add_argument("--report", type=Path)
	parser.add_argument("--schema", type=Path)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	contract_path = args.contract.resolve()
	report_path = args.report.resolve() if args.report else None
	schema_path = args.schema.resolve() if args.schema else None

	try:
		contract = require_mapping(load_json(contract_path), "measurement contract")
		validate_contract(contract)
		if report_path is not None:
			report = require_mapping(load_json(report_path), "test report")
			validate_report(contract, report, schema_path)
	except ContractValidationError as error:
		print(f"contract validation failed: {error}", file=sys.stderr)
		return 1

	if report_path is None:
		print(f"contract validation passed: {contract_path}")
	else:
		print(f"contract validation passed: {report_path} matches {contract_path}")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
