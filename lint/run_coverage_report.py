#!/usr/bin/env python3

"""Run the Reach unit suite and produce a contract-backed LLVM coverage report."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

sys.dont_write_bytecode = True

import validate_artifacts  # noqa: E402
import validate_coverage_contract  # noqa: E402


class CoverageRunError(RuntimeError):
	"""Raised when a coverage run cannot produce a valid report."""


METRIC_NAMES = ("line", "function", "region")
GATE_NAME = "coverage"
LLVM_SUMMARY_NAMES = {
	"line": "lines",
	"function": "functions",
	"region": "regions",
}


def default_repository_root() -> Path:
	return Path(__file__).resolve().parents[1]


def run_command(
	command: list[str],
	*,
	capture_stdout: bool = False,
	environment: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
	print(f"Running coverage command: {' '.join(command)}", flush=True)
	result = subprocess.run(
		command,
		check=False,
		text=True,
		capture_output=capture_stdout,
		env=environment,
	)
	if result.returncode != 0:
		details = ""
		if capture_stdout and result.stderr:
			details = f"\n{result.stderr.strip()}"
		raise CoverageRunError(
			f"coverage command failed with exit code {result.returncode}: "
			f"{' '.join(command)}{details}"
		)
	if capture_stdout and result.stderr:
		print(result.stderr.rstrip(), file=sys.stderr)
	return result


def clean_output_paths(
	raw_dir: Path,
	profdata_path: Path,
	report_path: Path,
	lcov_path: Path,
	junit_path: Path,
) -> None:
	output_dir = report_path.parent
	raw_dir_is_output_child = raw_dir == output_dir or output_dir in raw_dir.parents
	if raw_dir_is_output_child:
		shutil.rmtree(output_dir, ignore_errors=True)
	else:
		shutil.rmtree(raw_dir, ignore_errors=True)

	for path in (profdata_path, report_path, lcov_path, junit_path):
		path.unlink(missing_ok=True)
	raw_dir.mkdir(parents=True, exist_ok=True)
	profdata_path.parent.mkdir(parents=True, exist_ok=True)
	report_path.parent.mkdir(parents=True, exist_ok=True)
	lcov_path.parent.mkdir(parents=True, exist_ok=True)
	junit_path.parent.mkdir(parents=True, exist_ok=True)


def find_raw_profiles(raw_dir: Path) -> list[Path]:
	return sorted(path for path in raw_dir.rglob("*.profraw") if path.is_file())


def relative_production_path(filename: str, source_dir: Path) -> str | None:
	path = Path(filename)
	if not path.is_absolute():
		path = source_dir / path
	try:
		relative = path.resolve().relative_to(source_dir.resolve())
	except ValueError:
		return None
	parts = relative.parts
	if len(parts) < 3 or parts[0] != "app" or parts[1] not in {"src", "include"}:
		return None
	return relative.as_posix()


def metric_from_summary(summary: dict[str, Any], metric_name: str) -> dict[str, Any]:
	llvm_name = LLVM_SUMMARY_NAMES[metric_name]
	raw = summary.get(llvm_name)
	if not isinstance(raw, dict):
		raise CoverageRunError(f"llvm-cov summary is missing '{llvm_name}' data")
	total = raw.get("count")
	covered = raw.get("covered")
	if isinstance(total, bool) or not isinstance(total, int) or total < 0:
		raise CoverageRunError(f"llvm-cov summary has an invalid '{llvm_name}' count")
	if isinstance(covered, bool) or not isinstance(covered, int) or covered < 0:
		raise CoverageRunError(f"llvm-cov summary has an invalid '{llvm_name}' covered count")
	if covered > total:
		raise CoverageRunError(f"llvm-cov summary has invalid '{llvm_name}' coverage counts")
	percent = (covered / total * 100.0) if total else 0.0
	return {
		"covered": covered,
		"total": total,
		"percent": round(percent, 6),
	}


def summarize_files(files: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
	summary = {
		metric_name: {"covered": 0, "total": 0, "percent": 0.0}
		for metric_name in METRIC_NAMES
	}
	for file_entry in files:
		file_summary = file_entry.get("summary")
		if not isinstance(file_summary, dict):
			raise CoverageRunError("llvm-cov file entry is missing summary data")
		for metric_name in METRIC_NAMES:
			metric = file_summary.get(metric_name)
			if not isinstance(metric, dict):
				raise CoverageRunError(
					f"normalized llvm-cov file entry is missing '{metric_name}' data"
				)
			summary[metric_name]["covered"] += int(metric["covered"])
			summary[metric_name]["total"] += int(metric["total"])
	for metric_name in METRIC_NAMES:
		metric = summary[metric_name]
		metric["percent"] = (
			round(metric["covered"] / metric["total"] * 100.0, 6)
			if metric["total"]
			else 0.0
		)
	return summary


def parse_llvm_export(payload: str, source_dir: Path) -> list[dict[str, Any]]:
	try:
		export = json.loads(payload)
	except json.JSONDecodeError as error:
		raise CoverageRunError(f"llvm-cov export returned invalid JSON: {error}") from error
	if not isinstance(export, dict) or not isinstance(export.get("data"), list):
		raise CoverageRunError("llvm-cov export has an unexpected structure")
	if not export["data"]:
		raise CoverageRunError("llvm-cov export contains no coverage data")

	files_by_path: dict[str, dict[str, Any]] = {}
	for data_entry in export["data"]:
		if not isinstance(data_entry, dict):
			continue
		raw_files = data_entry.get("files")
		if not isinstance(raw_files, list):
			continue
		for raw_file in raw_files:
			if not isinstance(raw_file, dict):
				continue
			filename = raw_file.get("filename")
			if not isinstance(filename, str):
				continue
			relative = relative_production_path(filename, source_dir)
			if relative is None:
				continue
			file_summary = raw_file.get("summary")
			if not isinstance(file_summary, dict):
				continue
			line_total = metric_from_summary(file_summary, "line")["total"]
			if line_total == 0:
				continue
			normalized_file = {
				"path": relative,
				"summary": {
					metric_name: metric_from_summary(file_summary, metric_name)
					for metric_name in METRIC_NAMES
				},
			}
			existing_file = files_by_path.get(relative)
			if existing_file is not None:
				if existing_file != normalized_file:
					raise CoverageRunError(
						"llvm-cov export contains conflicting summaries for "
						f"'{relative}'"
					)
				continue
			files_by_path[relative] = normalized_file
	return [files_by_path[path] for path in sorted(files_by_path)]


def dataset_checksum(source_dir: Path) -> str:
	inputs: list[Path] = []
	for directory in ("app/src", "app/include", "tests/unit"):
		root = source_dir / directory
		if root.is_dir():
			inputs.extend(
				path
				for path in root.rglob("*")
				if path.is_file() and path.suffix.lower() in {".cpp", ".hpp"}
			)
	unit_cmake = source_dir / "tests" / "unit" / "CMakeLists.txt"
	if unit_cmake.is_file():
		inputs.append(unit_cmake)

	digest = hashlib.sha256()
	for path in sorted(set(inputs), key=lambda item: item.as_posix().lower()):
		relative = path.relative_to(source_dir).as_posix().encode("utf-8")
		digest.update(relative)
		digest.update(b"\0")
		digest.update(path.read_bytes())
		digest.update(b"\0")
	return digest.hexdigest()


def build_report(
	contract: dict[str, Any],
	files: list[dict[str, Any]],
	preset: str,
	architecture: str,
	compiler: str,
	checksum: str,
) -> dict[str, Any]:
	summary = summarize_files(files)
	matching_gates = [
		candidate
		for candidate in contract["gates"]
		if candidate.get("name") == GATE_NAME
	]
	if len(matching_gates) != 1:
		raise CoverageRunError(
			f"measurement contract must define exactly one '{GATE_NAME}' gate"
		)
	gate = matching_gates[0]
	minimums = gate["minimums"]
	minimum_values = {
		metric_name: (
			float(minimums[metric_name]) if minimums[metric_name] is not None else None
		)
		for metric_name in METRIC_NAMES
	}
	gate_status = "passed"
	if gate["mode"] == "enforced":
		for metric_name, minimum in minimum_values.items():
			if minimum is not None and summary[metric_name]["percent"] + 1e-9 < minimum:
				gate_status = "failed"
				break

	return {
		"schema_version": contract["schema_version"],
		"collected_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
		"contract_id": contract["contract_id"],
		"preset": preset,
		"architecture": architecture,
		"compiler": compiler,
		"dataset_checksum": checksum,
		"source_scope": list(contract["dataset"]["source_scope"]),
		"summary": summary,
		"files": files,
		"gate": {
			"name": gate["name"],
			"mode": gate["mode"],
			"baseline_commit": contract["baseline"]["commit"],
			"minimums": minimum_values,
			"observed": summary,
			"status": gate_status,
		},
		"status": gate_status,
	}


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Run Reach unit tests and emit a schema-validated coverage report."
	)
	parser.add_argument("--ctest-command", default="ctest")
	parser.add_argument("--llvm-cov-command", default="llvm-cov")
	parser.add_argument("--llvm-profdata-command", default="llvm-profdata")
	parser.add_argument("--test-dir", type=Path, required=True)
	parser.add_argument("--label", default="unit")
	parser.add_argument("--source-dir", type=Path, default=default_repository_root())
	parser.add_argument("--binary", type=Path, required=True)
	parser.add_argument("--object", type=Path, action="append", default=[])
	parser.add_argument("--raw-dir", type=Path, required=True)
	parser.add_argument("--profdata", type=Path, required=True)
	parser.add_argument("--junit", type=Path, required=True)
	parser.add_argument("--output", type=Path, required=True)
	parser.add_argument("--lcov", type=Path, required=True)
	parser.add_argument("--schema", type=Path, required=True)
	parser.add_argument("--contract", type=Path, required=True)
	parser.add_argument("--preset", required=True)
	parser.add_argument("--architecture", choices=("x86", "x64"), required=True)
	parser.add_argument("--compiler", required=True)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	args.test_dir = args.test_dir.resolve()
	args.source_dir = args.source_dir.resolve()
	args.binary = args.binary.resolve()
	args.object = [path.resolve() for path in args.object]
	args.raw_dir = args.raw_dir.resolve()
	args.profdata = args.profdata.resolve()
	args.junit = args.junit.resolve()
	args.output = args.output.resolve()
	args.lcov = args.lcov.resolve()
	args.schema = args.schema.resolve()
	args.contract = args.contract.resolve()

	try:
		contract = validate_coverage_contract.require_mapping(
			validate_coverage_contract.load_json(args.contract), "measurement contract"
		)
		validate_coverage_contract.validate_contract(contract)
		clean_output_paths(
			args.raw_dir,
			args.profdata,
			args.output,
			args.lcov,
			args.junit,
		)

		ctest_command = [
			args.ctest_command,
			"--test-dir",
			str(args.test_dir),
			"-L",
			args.label,
			"--output-on-failure",
			"--output-junit",
			str(args.junit),
			"--no-tests=error",
		]
		ctest_environment = os.environ.copy()
		ctest_environment["LLVM_PROFILE_FILE"] = str(args.raw_dir / "%p-%m.profraw")
		run_command(ctest_command, environment=ctest_environment)

		raw_profiles = find_raw_profiles(args.raw_dir)
		if not raw_profiles:
			raise CoverageRunError(
				f"no raw LLVM coverage profiles were found in: {args.raw_dir}"
			)

		merge_command = [
			args.llvm_profdata_command,
			"merge",
			"-sparse",
			*(str(path) for path in raw_profiles),
			"-o",
			str(args.profdata),
		]
		run_command(merge_command)

		objects = [f"--object={path}" for path in args.object]
		export_command = [
			args.llvm_cov_command,
			"export",
			"-format=text",
			f"-instr-profile={args.profdata}",
			r"--ignore-filename-regex=[\\/]tests[\\/]",
			*objects,
			str(args.binary),
		]
		export_result = run_command(export_command, capture_stdout=True)
		files = parse_llvm_export(export_result.stdout, args.source_dir)
		if not files:
			raise CoverageRunError(
				"llvm-cov export did not contain any files in the app/src or app/include scope"
			)

		lcov_command = [
			args.llvm_cov_command,
			"export",
			"-format=lcov",
			f"-instr-profile={args.profdata}",
			r"--ignore-filename-regex=[\\/]tests[\\/]",
			*objects,
			str(args.binary),
		]
		lcov_result = run_command(lcov_command, capture_stdout=True)
		args.lcov.write_text(lcov_result.stdout, encoding="utf-8")

		report = build_report(
			contract,
			files,
			args.preset,
			args.architecture,
			args.compiler,
			dataset_checksum(args.source_dir),
		)
		args.output.write_text(
			json.dumps(report, indent=2, ensure_ascii=False) + "\n",
			encoding="utf-8",
		)
		validate_artifacts.validate(args.schema, args.output)
		validate_coverage_contract.validate_report(contract, report)
	except (RuntimeError, OSError) as error:
		print(f"coverage report generation failed: {error}", file=sys.stderr)
		return 1

	print(f"coverage report written: {args.output}")
	if report["status"] != "passed":
		print("coverage report does not satisfy the measurement gate", file=sys.stderr)
		return 1
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
