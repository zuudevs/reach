#!/usr/bin/env python3

"""Validate a JSON artifact and its Draft 2020-12 schema."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence


def _reject_json_constant(value: str) -> Any:
	raise RuntimeError(f"JSON artifact contains the non-finite constant '{value}'")


def load_json(path: Path) -> object:
	try:
		return json.loads(
			path.read_text(encoding="utf-8"),
			parse_constant=_reject_json_constant,
		)
	except OSError as error:
		raise RuntimeError(f"cannot read JSON file '{path}': {error}") from error
	except json.JSONDecodeError as error:
		raise RuntimeError(f"invalid JSON in '{path}': {error}") from error


def load_schema(schema_path: Path) -> dict[str, Any]:
	try:
		from jsonschema import Draft202012Validator
		from jsonschema.exceptions import SchemaError
	except ImportError as error:
		raise RuntimeError(
			"jsonschema is required; install dependencies from requirements.txt"
		) from error

	schema = load_json(schema_path)
	if not isinstance(schema, dict):
		raise RuntimeError(f"invalid schema '{schema_path}': the schema must be an object")
	try:
		Draft202012Validator.check_schema(schema)
	except SchemaError as error:
		raise RuntimeError(f"invalid schema '{schema_path}': {error.message}") from error
	return schema


def build_registry(schema_path: Path) -> Any:
	"""Build a registry that resolves sibling schema references offline.

	A schema may reference another schema in the same directory, for example
	the benchmark report schema referencing the host telemetry schema. The
	referenced schemas are registered under their own `$id` so the reference
	resolves without network access.
	"""

	from referencing import Registry, Resource
	from referencing.jsonschema import DRAFT202012

	resources: list[tuple[str, Resource[Any]]] = []
	for sibling in sorted(schema_path.parent.glob("*.schema.json")):
		if sibling.resolve() == schema_path.resolve():
			continue
		try:
			sibling_schema = load_json(sibling)
		except RuntimeError:
			continue
		if not isinstance(sibling_schema, dict):
			continue
		try:
			resource = Resource.from_contents(
				sibling_schema,
				default_specification=DRAFT202012,
			)
		except Exception:  # noqa: BLE001 - a broken sibling must not break validation
			continue
		identifier = sibling_schema.get("$id")
		if isinstance(identifier, str) and identifier:
			resources.append((identifier, resource))
		resources.append((sibling.as_uri(), resource))

	return Registry().with_resources(resources)


def validate_artifact(
	schema_path: Path,
	artifact: object,
	artifact_label: str | None = None,
) -> None:
	"""Validate an in-memory artifact against a Draft 2020-12 schema."""

	try:
		from jsonschema import Draft202012Validator, FormatChecker
	except ImportError as error:
		raise RuntimeError(
			"jsonschema is required; install dependencies from requirements.txt"
		) from error

	schema = load_schema(schema_path)
	validator = Draft202012Validator(
		schema,
		format_checker=FormatChecker(),
		registry=build_registry(schema_path),
	)
	errors = sorted(validator.iter_errors(artifact), key=lambda item: list(item.absolute_path))
	if errors:
		details = []
		for error in errors:
			location = ".".join(str(part) for part in error.absolute_path) or "<root>"
			details.append(f"{location}: {error.message}")
		label = artifact_label or "artifact"
		raise RuntimeError(
			f"{label} does not match '{schema_path}':\n- "
			+ "\n- ".join(details)
		)


def validate(schema_path: Path, artifact_path: Path | None) -> None:
	if artifact_path is None:
		load_schema(schema_path)
		return

	validate_artifact(
		schema_path,
		load_json(artifact_path),
		f"artifact '{artifact_path}'",
	)


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Validate a Draft 2020-12 JSON schema and an optional artifact."
	)
	parser.add_argument("--schema", type=Path, required=True)
	parser.add_argument("--artifact", type=Path)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	schema_path = args.schema.resolve()
	artifact_path = args.artifact.resolve() if args.artifact else None

	try:
		validate(schema_path, artifact_path)
	except RuntimeError as error:
		print(f"schema validation failed: {error}", file=sys.stderr)
		return 1

	if artifact_path is None:
		print(f"schema validation passed: {schema_path}")
	else:
		print(f"schema validation passed: {artifact_path} matches {schema_path}")
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
