#!/usr/bin/env python3

"""Run the Reach benchmark executable and emit a contract-backed report."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

sys.dont_write_bytecode = True

import collect_host_telemetry  # noqa: E402
import validate_artifacts  # noqa: E402
import validate_benchmark_contract  # noqa: E402


class BenchmarkRunError(RuntimeError):
	"""Raised when a benchmark run cannot produce a valid report."""


REPORT_SCHEMA_VERSION = "v1.0.0"
GATE_NAME = "container-layout"
SOURCE_SUFFIXES = {".cpp", ".hpp"}
SOURCE_FILE_NAMES = {"CMakeLists.txt"}


def default_repository_root() -> Path:
	return Path(__file__).resolve().parents[1]


def run_command(command: list[str]) -> subprocess.CompletedProcess[str]:
	print(f"Running benchmark command: {' '.join(command)}")
	try:
		result = subprocess.run(
			command,
			check=False,
			text=True,
			capture_output=True,
		)
	except OSError as error:
		raise BenchmarkRunError(f"cannot run '{command[0]}': {error}") from error

	if result.stdout:
		print(result.stdout.rstrip())
	if result.returncode != 0:
		details = result.stderr.strip() or result.stdout.strip()
		raise BenchmarkRunError(
			f"benchmark command failed with exit code {result.returncode}: {details}"
		)
	return result


def clean_output_paths(*paths: Path) -> None:
	for path in paths:
		if path.is_dir():
			shutil.rmtree(path)
		elif path.exists():
			path.unlink()


def dataset_checksum(source_dir: Path, source_scope: list[str]) -> str:
	"""Hash the scoped benchmark inputs over the working-tree bytes."""

	inputs: list[Path] = []
	for directory in source_scope:
		root = source_dir / directory
		if not root.is_dir():
			continue
		inputs.extend(
			path
			for path in root.rglob("*")
			if path.is_file()
			and (
				path.suffix.lower() in SOURCE_SUFFIXES
				or path.name in SOURCE_FILE_NAMES
			)
		)

	if not inputs:
		raise BenchmarkRunError(
			f"no benchmark dataset inputs were found under: {', '.join(source_scope)}"
		)

	digest = hashlib.sha256()
	for path in sorted(set(inputs), key=lambda item: item.as_posix().lower()):
		relative = path.relative_to(source_dir).as_posix().encode("utf-8")
		digest.update(relative)
		digest.update(b"\0")
		digest.update(path.read_bytes())
		digest.update(b"\0")
	return digest.hexdigest()


def load_benchmark_json(path: Path) -> dict[str, Any]:
	try:
		payload = json.loads(path.read_text(encoding="utf-8"))
	except OSError as error:
		raise BenchmarkRunError(f"cannot read benchmark output '{path}': {error}") from error
	except json.JSONDecodeError as error:
		raise BenchmarkRunError(
			f"benchmark output '{path}' is not valid JSON: {error}"
		) from error
	if not isinstance(payload, dict):
		raise BenchmarkRunError("benchmark output must be a JSON object")
	return payload


def collect_samples(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
	"""Group the Google Benchmark iteration entries by benchmark name."""

	entries = payload.get("benchmarks")
	if not isinstance(entries, list) or not entries:
		raise BenchmarkRunError("benchmark output does not contain any benchmark entries")

	samples: dict[str, list[float]] = {}
	units: dict[str, str] = {}
	iterations: dict[str, int] = {}
	cpu_samples: dict[str, list[float]] = {}

	for entry in entries:
		if not isinstance(entry, dict):
			continue
		if entry.get("run_type") != "iteration":
			continue
		name = entry.get("name")
		if not isinstance(name, str) or not name:
			continue
		unit = entry.get("time_unit")
		if not isinstance(unit, str) or not unit:
			raise BenchmarkRunError(
				f"benchmark '{name}' does not report a time unit"
			)
		real_time = entry.get("real_time")
		cpu_time = entry.get("cpu_time")
		if not isinstance(real_time, (int, float)) or isinstance(real_time, bool):
			raise BenchmarkRunError(
				f"benchmark '{name}' does not report a numeric real_time"
			)
		if not isinstance(cpu_time, (int, float)) or isinstance(cpu_time, bool):
			raise BenchmarkRunError(
				f"benchmark '{name}' does not report a numeric cpu_time"
			)

		samples.setdefault(name, []).append(float(real_time))
		cpu_samples.setdefault(name, []).append(float(cpu_time))
		units[name] = unit
		iteration_count = entry.get("iterations")
		if isinstance(iteration_count, int) and not isinstance(iteration_count, bool):
			iterations[name] = iteration_count

	if not samples:
		raise BenchmarkRunError(
			"benchmark output does not contain any iteration samples"
		)

	collected: dict[str, dict[str, Any]] = {}
	for name, values in samples.items():
		if units[name] != "ns":
			raise BenchmarkRunError(
				f"benchmark '{name}' reports the unsupported time unit "
				f"'{units[name]}'"
			)
		collected[name] = {
			"samples": values,
			"cpu_samples": cpu_samples[name],
			"unit": units[name],
			"iterations": iterations.get(name, 0),
		}
	return collected


def collect_aggregates(payload: dict[str, Any]) -> dict[str, dict[str, float]]:
	"""Read the aggregate entries that Google Benchmark emits alongside the samples."""

	entries = payload.get("benchmarks")
	if not isinstance(entries, list):
		return {}

	aggregates: dict[str, dict[str, float]] = {}
	for entry in entries:
		if not isinstance(entry, dict):
			continue
		if entry.get("run_type") != "aggregate":
			continue
		name = entry.get("name")
		aggregate_name = entry.get("aggregate_name")
		if not isinstance(name, str) or not isinstance(aggregate_name, str):
			continue
		value = entry.get("real_time")
		if not isinstance(value, (int, float)) or isinstance(value, bool):
			continue
		aggregates.setdefault(name, {})[aggregate_name] = float(value)
	return aggregates


def verify_aggregates(
	name: str,
	computed: dict[str, float],
	aggregates: dict[str, dict[str, float]],
) -> None:
	"""Cross-check the report statistics against Google Benchmark's own aggregates."""

	reference = aggregates.get(name)
	if not reference:
		return

	for aggregate_name, computed_value in computed.items():
		reference_value = reference.get(aggregate_name)
		if reference_value is None:
			continue
		if not math.isclose(computed_value, reference_value, rel_tol=1e-6, abs_tol=1e-9):
			raise BenchmarkRunError(
				f"benchmark '{name}' {aggregate_name} is {computed_value:.6f} but "
				f"Google Benchmark reports {reference_value:.6f}"
			)


def summarize(name: str, entry: dict[str, Any]) -> dict[str, Any]:
	values = entry["samples"]
	if len(values) < 2:
		raise BenchmarkRunError(
			f"benchmark '{name}' reports {len(values)} repetition(s); at least two "
			"are required to compute a noise band"
		)

	mean = statistics.fmean(values)
	median = statistics.median(values)
	stddev = statistics.stdev(values)
	cv = (stddev / mean) if mean else 0.0

	return {
		"name": name,
		"family": name.split("/threads:", 1)[0],
		"unit": entry["unit"],
		"iterations": entry["iterations"],
		"repetitions": len(values),
		"samples": [round(value, 6) for value in values],
		"mean": round(mean, 6),
		"median": round(median, 6),
		"stddev": round(stddev, 6),
		"cv": round(cv, 9),
		"cpu_mean": round(statistics.fmean(entry["cpu_samples"]), 6),
	}


def build_report(
	contract: dict[str, Any],
	benchmarks: list[dict[str, Any]],
	preset: str,
	architecture: str,
	compiler: str,
	checksum: str,
	repetitions: int,
	min_time_seconds: float,
	warmup_time_seconds: float,
	telemetry: dict[str, Any],
) -> dict[str, Any]:
	matching_gates = [
		candidate
		for candidate in contract["gates"]
		if candidate.get("name") == GATE_NAME
	]
	if len(matching_gates) != 1:
		raise BenchmarkRunError(
			f"measurement contract must define exactly one '{GATE_NAME}' gate"
		)
	gate = matching_gates[0]

	gated_benchmarks = list(gate["benchmarks"])
	observed = {
		entry["name"]: round(entry["mean"], 6) for entry in benchmarks
	}

	missing = sorted(set(gated_benchmarks) - set(observed))
	if missing:
		raise BenchmarkRunError(
			"the benchmark run does not contain the gated benchmarks: "
			+ ", ".join(missing)
		)

	return {
		"schema_version": contract["schema_version"],
		"collected_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
		"contract_id": contract["contract_id"],
		"preset": preset,
		"architecture": architecture,
		"compiler": compiler,
		"dataset_checksum": checksum,
		"source_scope": list(contract["dataset"]["source_scope"]),
		"protocol": {
			"repetitions": repetitions,
			"min_time_seconds": min_time_seconds,
			"warmup_time_seconds": warmup_time_seconds,
			"threads": 1,
		},
		"benchmarks": benchmarks,
		"telemetry": telemetry,
		"gate": {
			"name": gate["name"],
			"mode": gate["mode"],
			"baseline_commit": contract["baseline"]["commit"],
			"observed": observed,
		},
		"status": "passed",
	}


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Run the Reach benchmark and emit a schema-validated report."
	)
	parser.add_argument("--benchmark-command", type=Path, required=True)
	parser.add_argument("--output", type=Path, required=True)
	parser.add_argument("--raw-output", type=Path, required=True)
	parser.add_argument("--schema", type=Path, required=True)
	parser.add_argument("--telemetry-schema", type=Path, required=True)
	parser.add_argument("--contract", type=Path, required=True)
	parser.add_argument("--source-dir", type=Path, default=default_repository_root())
	parser.add_argument("--preset", required=True)
	parser.add_argument("--architecture", choices=("x86", "x64"), required=True)
	parser.add_argument("--compiler", required=True)
	parser.add_argument("--repetitions", type=int, required=True)
	parser.add_argument("--min-time-seconds", type=float, required=True)
	parser.add_argument("--warmup-time-seconds", type=float, required=True)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	args = build_argument_parser().parse_args(argv)
	args.benchmark_command = args.benchmark_command.resolve()
	args.output = args.output.resolve()
	args.raw_output = args.raw_output.resolve()
	args.schema = args.schema.resolve()
	args.telemetry_schema = args.telemetry_schema.resolve()
	args.contract = args.contract.resolve()
	args.source_dir = args.source_dir.resolve()

	if args.repetitions < 1:
		print("benchmark run failed: --repetitions must be positive", file=sys.stderr)
		return 1

	try:
		contract = validate_benchmark_contract.require_mapping(
			validate_benchmark_contract.load_json(args.contract), "measurement contract"
		)
		validate_benchmark_contract.validate_contract(contract)

		clean_output_paths(args.output, args.raw_output)
		# Google Benchmark does not create the parent directory of its output file.
		args.raw_output.parent.mkdir(parents=True, exist_ok=True)

		command = [
			str(args.benchmark_command),
			f"--benchmark_min_time={args.min_time_seconds}s",
			f"--benchmark_min_warmup_time={args.warmup_time_seconds}",
			f"--benchmark_repetitions={args.repetitions}",
			f"--benchmark_out={args.raw_output}",
			"--benchmark_out_format=json",
		]
		run_command(command)

		payload = load_benchmark_json(args.raw_output)
		collected = collect_samples(payload)
		aggregates = collect_aggregates(payload)

		benchmarks = []
		for name in sorted(collected):
			summary = summarize(name, collected[name])
			verify_aggregates(
				name,
				{
					"mean": summary["mean"],
					"median": summary["median"],
					"stddev": summary["stddev"],
					"cv": summary["cv"],
				},
				aggregates,
			)
			benchmarks.append(summary)

		telemetry = collect_host_telemetry.collect_telemetry(args.source_dir)
		validate_artifacts.validate_artifact(
			args.telemetry_schema,
			telemetry,
			"host telemetry",
		)

		report = build_report(
			contract,
			benchmarks,
			args.preset,
			args.architecture,
			args.compiler,
			dataset_checksum(args.source_dir, contract["dataset"]["source_scope"]),
			args.repetitions,
			args.min_time_seconds,
			args.warmup_time_seconds,
			telemetry,
		)
		args.output.parent.mkdir(parents=True, exist_ok=True)
		args.output.write_text(
			json.dumps(report, indent=2, ensure_ascii=False) + "\n",
			encoding="utf-8",
		)
		validate_artifacts.validate(args.schema, args.output)
		validate_benchmark_contract.validate_report(contract, report)
	except (RuntimeError, OSError) as error:
		print(f"benchmark report generation failed: {error}", file=sys.stderr)
		return 1

	print(f"benchmark report written: {args.output}")
	for entry in benchmarks:
		print(
			f"  {entry['name']}: mean {entry['mean']:.6f} ns "
			f"median {entry['median']:.6f} ns stddev {entry['stddev']:.6f} ns "
			f"cv {entry['cv']:.6%} over {entry['repetitions']} repetitions"
		)
	if report["status"] != "passed":
		print("benchmark report does not satisfy the measurement gate", file=sys.stderr)
		return 1
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
