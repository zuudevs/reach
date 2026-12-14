#!/usr/bin/env python3

"""Validate a JSON artifact and its Draft 2020-12 schema."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence


def load_json(path: Path) -> object:
	try:
		return json.loads(path.read_text(encoding="utf-8"))
	except OSError as error:
		raise RuntimeError(f"cannot read JSON file '{path}': {error}") from error
	except json.JSONDecodeError as error:
		raise RuntimeError(f"invalid JSON in '{path}': {error}") from error


def validate(schema_path: Path, artifact_path: Path | None) -> None:
	try:
		from jsonschema import Draft202012Validator, FormatChecker
		from jsonschema.exceptions import SchemaError
	except ImportError as error:
		raise RuntimeError(
			"jsonschema is required; install dependencies from requirements.txt"
		) from error

	schema = load_json(schema_path)
	try:
		Draft202012Validator.check_schema(schema)
	except SchemaError as error:
		raise RuntimeError(f"invalid schema '{schema_path}': {error.message}") from error

	if artifact_path is None:
		return

	artifact = load_json(artifact_path)
	validator = Draft202012Validator(schema, format_checker=FormatChecker())
	errors = sorted(validator.iter_errors(artifact), key=lambda item: list(item.absolute_path))
	if errors:
		details = []
		for error in errors:
			location = ".".join(str(part) for part in error.absolute_path) or "<root>"
			details.append(f"{location}: {error.message}")
		raise RuntimeError(
			f"artifact '{artifact_path}' does not match '{schema_path}':\n- "
			+ "\n- ".join(details)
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
