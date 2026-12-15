#!/usr/bin/env python3

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
LINT_DIR = REPOSITORY_ROOT / "lint"
BENCHMARK_SCHEMA = REPOSITORY_ROOT / "specs" / "v1" / "benchmark.schema.json"
BENCHMARK_COMPARISON_SCHEMA = (
	REPOSITORY_ROOT / "specs" / "v1" / "benchmark-comparison.schema.json"
)
TELEMETRY_SCHEMA = REPOSITORY_ROOT / "specs" / "v1" / "host-telemetry.schema.json"
BENCHMARK_CONTRACT = (
	REPOSITORY_ROOT / "specs" / "v1" / "contracts" / "container-layout.json"
)

sys.dont_write_bytecode = True
sys.path.insert(0, str(LINT_DIR))

import collect_host_telemetry  # noqa: E402
import compare_benchmark_reports  # noqa: E402
import run_benchmark_report  # noqa: E402
import validate_artifacts  # noqa: E402
import validate_benchmark_contract  # noqa: E402


BENCHMARK_NAMES = (
	"BM_ContainerLayout/threads:1",
	"BM_ContainerMeasure/threads:1",
)


def load_contract() -> dict[str, object]:
	return json.loads(BENCHMARK_CONTRACT.read_text(encoding="utf-8"))


def sample_benchmark_entries(
	mean: float,
	stddev: float = 1.0,
) -> list[dict[str, object]]:
	entries: list[dict[str, object]] = []
	for name in BENCHMARK_NAMES:
		family = name.split("/threads:", 1)[0]
		entries.append(
			{
				"name": name,
				"family": family,
				"unit": "ns",
				"iterations": 1000,
				"repetitions": 10,
				"samples": [mean] * 10,
				"mean": mean,
				"median": mean,
				"stddev": stddev,
				"cv": (stddev / mean) if mean else 0.0,
				"cpu_mean": mean,
			}
		)
	return entries


def enforced_contract(
	mean: float,
	stddev: float = 1.0,
) -> dict[str, object]:
	contract = copy.deepcopy(load_contract())
	contract["baseline"]["commit"] = "b" * 40
	contract["comparison"]["baseline_ref"] = "b" * 40
	contract["baseline"]["dataset_checksum"] = "c" * 64
	contract["baseline"]["metrics"] = {
		name: {
			"mean": mean,
			"median": mean,
			"stddev": stddev,
			"cv": (stddev / mean) if mean else 0.0,
			"unit": "ns",
			"repetitions": 10,
		}
		for name in BENCHMARK_NAMES
	}
	contract["gates"][0]["mode"] = "enforced"
	contract["gates"][0]["benchmarks"] = list(BENCHMARK_NAMES)
	return contract


def sample_report(
	contract: dict[str, object],
	mean: float,
	stddev: float = 1.0,
	checksum: str = "d" * 64,
) -> dict[str, object]:
	return run_benchmark_report.build_report(
		contract,
		sample_benchmark_entries(mean, stddev),
		"reach-benchmark-x64",
		"x64",
		"Clang 23.1.3",
		checksum,
		10,
		0.5,
		0.5,
		collect_host_telemetry.collect_telemetry(REPOSITORY_ROOT),
	)


class BenchmarkToolsTest(unittest.TestCase):
    def test_contract_and_schema_are_valid(self) -> None:
        contract = load_contract()

        validate_benchmark_contract.validate_contract(contract)
        validate_artifacts.validate(BENCHMARK_SCHEMA, None)
        validate_artifacts.validate(BENCHMARK_COMPARISON_SCHEMA, None)
        validate_artifacts.validate(TELEMETRY_SCHEMA, None)

    def test_contract_pins_the_recorded_baseline(self) -> None:
        contract = load_contract()

        self.assertEqual(contract["measurement_kind"], "benchmark")
        self.assertEqual(contract["gates"][0]["mode"], "enforced")
        self.assertEqual(len(contract["baseline"]["commit"]), 40)
        self.assertEqual(
            contract["comparison"]["baseline_ref"], contract["baseline"]["commit"]
        )
        self.assertEqual(len(contract["baseline"]["dataset_checksum"]), 64)
        self.assertEqual(
            sorted(contract["baseline"]["metrics"]),
            sorted(BENCHMARK_NAMES),
        )
        self.assertEqual(contract["protocol"]["repetitions"], 10)
        self.assertEqual(contract["comparison"]["relative_tolerance_percent"], 2.0)
        self.assertEqual(contract["comparison"]["noise_band_multiplier"], 2.0)
        self.assertEqual(contract["environment"]["presets"], ["reach-benchmark-x64"])
        self.assertEqual(contract["environment"]["architectures"], ["x64"])
        self.assertEqual(contract["environment"]["build_types"], ["Release"])

    def test_contract_gates_every_recorded_benchmark(self) -> None:
        contract = load_contract()

        self.assertEqual(
            sorted(contract["gates"][0]["benchmarks"]),
            sorted(BENCHMARK_NAMES),
        )

    def test_validator_rejects_a_pinned_baseline_while_establishing(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["gates"][0]["mode"] = "baseline_establishment"
        contract["baseline"]["commit"] = "b" * 40
        contract["comparison"]["baseline_ref"] = "b" * 40
        contract["baseline"]["dataset_checksum"] = None
        contract["baseline"]["metrics"] = None

        with self.assertRaises(validate_benchmark_contract.BenchmarkContractError):
            validate_benchmark_contract.validate_contract(contract)

    def test_validator_rejects_a_baseline_metric_that_is_not_gated(self) -> None:
        contract = enforced_contract(500.0)
        contract["gates"][0]["benchmarks"] = ["BM_ContainerLayout/threads:1"]

        with self.assertRaises(validate_benchmark_contract.BenchmarkContractError):
            validate_benchmark_contract.validate_contract(contract)

    def test_validator_rejects_too_few_repetitions(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["protocol"]["repetitions"] = 9

        with self.assertRaises(validate_benchmark_contract.BenchmarkContractError):
            validate_benchmark_contract.validate_contract(contract)

    def test_validator_rejects_an_unbounded_relative_tolerance(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["comparison"]["relative_tolerance_percent"] = 100.0

        with self.assertRaises(validate_benchmark_contract.BenchmarkContractError):
            validate_benchmark_contract.validate_contract(contract)

    def test_validator_rejects_a_baseline_ref_that_does_not_match(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["comparison"]["baseline_ref"] = "something-else"

        with self.assertRaises(validate_benchmark_contract.BenchmarkContractError):
            validate_benchmark_contract.validate_contract(contract)

    def test_validator_rejects_minimums_that_ignore_the_relative_tolerance(self) -> None:
        contract = enforced_contract(500.0)
        contract["gates"][0]["benchmarks"] = ["BM_ContainerLayout/threads:1"]

        with self.assertRaises(validate_benchmark_contract.BenchmarkContractError):
            validate_benchmark_contract.validate_contract(contract)

    def test_report_round_trip(self) -> None:
        contract = load_contract()
        report = sample_report(contract, 500.0)

        with tempfile.TemporaryDirectory() as temporary_directory:
            report_path = Path(temporary_directory) / "benchmark-report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")

            validate_artifacts.validate(BENCHMARK_SCHEMA, report_path)
            validate_benchmark_contract.validate_report(contract, report)

        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["gate"]["mode"], "enforced")
        self.assertEqual(report["protocol"]["threads"], 1)
        self.assertEqual(report["gate"]["observed"]["BM_ContainerLayout/threads:1"], 500.0)

    def test_report_records_the_host_telemetry(self) -> None:
        contract = load_contract()
        report = sample_report(contract, 500.0)

        telemetry = report["telemetry"]
        self.assertEqual(telemetry["schema_version"], "v1.0.0")
        self.assertIn(telemetry["os"]["name"], {"windows", "linux", "macos", "other"})
        self.assertTrue(telemetry["user"]["os_username"])
        self.assertIn(telemetry["hardware"]["arch"], {"x86_64", "arm64", "x86", "arm", "other"})

        validate_artifacts.validate_artifact(
            TELEMETRY_SCHEMA,
            telemetry,
            "host telemetry",
        )

    def test_validator_rejects_a_multi_threaded_report(self) -> None:
        contract = load_contract()
        report = sample_report(contract, 500.0)
        report["protocol"]["threads"] = 4

        with self.assertRaises(validate_benchmark_contract.BenchmarkContractError):
            validate_benchmark_contract.validate_report(contract, report)

    def test_validator_rejects_a_report_with_the_wrong_scope(self) -> None:
        contract = load_contract()
        report = sample_report(contract, 500.0)
        report["source_scope"] = ["app/src"]

        with self.assertRaises(validate_benchmark_contract.BenchmarkContractError):
            validate_benchmark_contract.validate_report(contract, report)

    def test_validator_rejects_observations_that_contradict_the_means(self) -> None:
        contract = load_contract()
        report = sample_report(contract, 500.0)
        report["gate"]["observed"]["BM_ContainerLayout/threads:1"] = 1.0

        with self.assertRaises(validate_benchmark_contract.BenchmarkContractError):
            validate_benchmark_contract.validate_report(contract, report)

    def test_comparison_requires_an_enforced_gate(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["gates"][0]["mode"] = "baseline_establishment"
        contract["baseline"]["commit"] = "pending-foundation-merge"
        contract["comparison"]["baseline_ref"] = "pending-foundation-merge"
        contract["baseline"]["dataset_checksum"] = None
        contract["baseline"]["metrics"] = None
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 500.0)

        with self.assertRaises(compare_benchmark_reports.BenchmarkComparisonError):
            compare_benchmark_reports.build_comparison(
                contract,
                baseline,
                candidate,
                "candidate-commit",
            )

    def test_comparison_passes_for_an_unchanged_candidate(self) -> None:
        contract = enforced_contract(500.0)
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 500.0)

        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "passed")
        self.assertEqual(comparison["failure_reasons"], [])
        self.assertEqual(comparison["delta"]["BM_ContainerLayout/threads:1"]["absolute"], 0.0)
        self.assertEqual(comparison["verdicts"]["BM_ContainerLayout/threads:1"], "passed")

    def test_comparison_treats_an_improvement_as_passed(self) -> None:
        contract = enforced_contract(500.0)
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 400.0)

        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "passed")
        self.assertEqual(comparison["verdicts"]["BM_ContainerLayout/threads:1"], "passed")

    def test_comparison_treats_a_regression_inside_the_relative_threshold_as_inconclusive(self) -> None:
        contract = enforced_contract(500.0, stddev=1.0)
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 505.0)

        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "passed")
        self.assertEqual(
            comparison["verdicts"]["BM_ContainerLayout/threads:1"], "inconclusive"
        )

    def test_comparison_treats_a_regression_inside_the_noise_band_as_inconclusive(self) -> None:
        # A noisy measurement widens the band far beyond the relative threshold.
        contract = enforced_contract(500.0, stddev=100.0)
        baseline = sample_report(contract, 500.0, stddev=100.0, checksum="c" * 64)
        candidate = sample_report(contract, 550.0, stddev=100.0)

        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "passed")
        self.assertEqual(
            comparison["verdicts"]["BM_ContainerLayout/threads:1"], "inconclusive"
        )

    def test_comparison_fails_a_regression_beyond_both_thresholds(self) -> None:
        contract = enforced_contract(500.0, stddev=1.0)
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 520.0)

        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "failed")
        self.assertEqual(comparison["verdicts"]["BM_ContainerLayout/threads:1"], "failed")
        self.assertTrue(
            any("regressed" in reason for reason in comparison["failure_reasons"])
        )

    def test_comparison_rejects_a_baseline_checksum_mismatch(self) -> None:
        contract = enforced_contract(500.0)
        baseline = sample_report(contract, 500.0, checksum="e" * 64)
        candidate = sample_report(contract, 500.0)

        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "failed")
        self.assertTrue(
            any(
                "dataset checksum" in reason
                for reason in comparison["failure_reasons"]
            )
        )

    def test_comparison_reports_the_baseline_drift_without_failing(self) -> None:
        # The recorded numbers belong to the machine that produced them, so a
        # drift is reported for review but does not fail the gate. The gate is
        # anchored on the same-job measurement.
        contract = enforced_contract(500.0, stddev=1.0)
        baseline = sample_report(contract, 560.0, checksum="c" * 64)
        candidate = sample_report(contract, 560.0)

        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "passed")
        self.assertEqual(comparison["failure_reasons"], [])
        drift = comparison["baseline_drift"]["BM_ContainerLayout/threads:1"]
        self.assertEqual(drift["absolute"], 60.0)
        self.assertEqual(drift["relative_percent"], 12.0)
        self.assertFalse(drift["within_noise_band"])
        self.assertEqual(
            comparison["verdicts"]["BM_ContainerLayout/threads:1"], "passed"
        )
        self.assertEqual(comparison["delta"]["BM_ContainerLayout/threads:1"]["absolute"], 0.0)

    def test_comparison_fails_a_regression_against_the_same_job_baseline(self) -> None:
        # The same-job baseline is the anchor. A candidate that is 2.8 percent
        # slower than it fails, even though the recorded baseline is fast
        # enough to hide the regression.
        contract = enforced_contract(500.0, stddev=2.5)
        baseline = sample_report(contract, 496.0, stddev=2.5, checksum="c" * 64)
        candidate = sample_report(contract, 510.0, stddev=2.5)

        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "failed")
        self.assertEqual(
            comparison["verdicts"]["BM_ContainerLayout/threads:1"], "failed"
        )
        self.assertTrue(
            any("regressed" in reason for reason in comparison["failure_reasons"])
        )

    def test_comparison_rejects_a_candidate_with_the_wrong_environment(self) -> None:
        contract = enforced_contract(500.0)
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 500.0)
        candidate["preset"] = "reach-coverage-x64"

        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "failed")
        self.assertTrue(
            any("preset" in reason for reason in comparison["failure_reasons"])
        )

    def test_comparison_report_matches_the_schema(self) -> None:
        contract = enforced_contract(500.0)
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 500.0)
        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            comparison_path = Path(temporary_directory) / "benchmark-comparison.json"
            comparison_path.write_text(json.dumps(comparison), encoding="utf-8")

            validate_artifacts.validate(BENCHMARK_COMPARISON_SCHEMA, comparison_path)

    def test_comparison_schema_rejects_unknown_properties(self) -> None:
        contract = enforced_contract(500.0)
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 500.0)
        comparison = compare_benchmark_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )
        comparison["unexpected"] = True

        with tempfile.TemporaryDirectory() as temporary_directory:
            comparison_path = Path(temporary_directory) / "benchmark-comparison.json"
            comparison_path.write_text(json.dumps(comparison), encoding="utf-8")

            with self.assertRaises(RuntimeError):
                validate_artifacts.validate(
                    BENCHMARK_COMPARISON_SCHEMA,
                    comparison_path,
                )

    def test_comparison_cli_writes_a_report_for_a_passing_candidate(self) -> None:
        contract = enforced_contract(500.0)
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 500.0)

        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            contract_path = directory / "container-layout.json"
            baseline_path = directory / "baseline-benchmark-report.json"
            candidate_path = directory / "candidate-benchmark-report.json"
            comparison_path = directory / "benchmark-comparison.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

            exit_code = compare_benchmark_reports.main(
                [
                    "--contract",
                    str(contract_path),
                    "--baseline-report",
                    str(baseline_path),
                    "--candidate-report",
                    str(candidate_path),
                    "--output",
                    str(comparison_path),
                    "--schema",
                    str(BENCHMARK_COMPARISON_SCHEMA),
                    "--benchmark-schema",
                    str(BENCHMARK_SCHEMA),
                ]
            )

            self.assertEqual(exit_code, 0)
            self.assertTrue(comparison_path.is_file())
            written = json.loads(comparison_path.read_text(encoding="utf-8"))
            self.assertEqual(written["status"], "passed")

    def test_comparison_cli_fails_for_a_regressing_candidate(self) -> None:
        contract = enforced_contract(500.0, stddev=1.0)
        baseline = sample_report(contract, 500.0, checksum="c" * 64)
        candidate = sample_report(contract, 520.0)

        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            contract_path = directory / "container-layout.json"
            baseline_path = directory / "baseline-benchmark-report.json"
            candidate_path = directory / "candidate-benchmark-report.json"
            comparison_path = directory / "benchmark-comparison.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

            exit_code = compare_benchmark_reports.main(
                [
                    "--contract",
                    str(contract_path),
                    "--baseline-report",
                    str(baseline_path),
                    "--candidate-report",
                    str(candidate_path),
                    "--output",
                    str(comparison_path),
                    "--schema",
                    str(BENCHMARK_COMPARISON_SCHEMA),
                    "--benchmark-schema",
                    str(BENCHMARK_SCHEMA),
                ]
            )

            self.assertEqual(exit_code, 1)
            self.assertTrue(comparison_path.is_file())
            written = json.loads(comparison_path.read_text(encoding="utf-8"))
            self.assertEqual(written["status"], "failed")

    def test_benchmark_output_samples_are_grouped_by_name(self) -> None:
        payload = {
            "context": {"library_version": "v1.9.5"},
            "benchmarks": [
                {
                    "name": "BM_ContainerLayout/threads:1",
                    "run_type": "iteration",
                    "threads": 1,
                    "iterations": 1000,
                    "real_time": 500.0,
                    "cpu_time": 490.0,
                    "time_unit": "ns",
                },
                {
                    "name": "BM_ContainerLayout/threads:1",
                    "run_type": "iteration",
                    "threads": 1,
                    "iterations": 1000,
                    "real_time": 510.0,
                    "cpu_time": 495.0,
                    "time_unit": "ns",
                },
                {
                    "name": "BM_ContainerLayout/threads:1_mean",
                    "run_type": "aggregate",
                    "aggregate_name": "mean",
                    "real_time": 505.0,
                    "time_unit": "ns",
                },
            ],
        }

        collected = run_benchmark_report.collect_samples(payload)

        self.assertEqual(list(collected), ["BM_ContainerLayout/threads:1"])
        self.assertEqual(
            collected["BM_ContainerLayout/threads:1"]["samples"], [500.0, 510.0]
        )
        self.assertEqual(collected["BM_ContainerLayout/threads:1"]["unit"], "ns")

    def test_benchmark_output_requires_at_least_two_repetitions(self) -> None:
        payload = {
            "benchmarks": [
                {
                    "name": "BM_ContainerLayout/threads:1",
                    "run_type": "iteration",
                    "iterations": 1000,
                    "real_time": 500.0,
                    "cpu_time": 490.0,
                    "time_unit": "ns",
                }
            ]
        }

        collected = run_benchmark_report.collect_samples(payload)

        with self.assertRaises(run_benchmark_report.BenchmarkRunError):
            run_benchmark_report.summarize(
                "BM_ContainerLayout/threads:1",
                collected["BM_ContainerLayout/threads:1"],
            )

    def test_benchmark_output_rejects_an_unsupported_time_unit(self) -> None:
        payload = {
            "benchmarks": [
                {
                    "name": "BM_ContainerLayout/threads:1",
                    "run_type": "iteration",
                    "iterations": 1000,
                    "real_time": 500.0,
                    "cpu_time": 490.0,
                    "time_unit": "us",
                }
            ]
        }

        with self.assertRaises(run_benchmark_report.BenchmarkRunError):
            run_benchmark_report.collect_samples(payload)

    def test_dataset_checksum_is_stable_and_path_sensitive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            source_dir = Path(temporary_directory)
            scope = ["app/include"]
            source_file = source_dir / "app" / "include" / "example.hpp"
            source_file.parent.mkdir(parents=True)
            source_content = "inline int example() { return 1; }\n"
            source_file.write_text(source_content, encoding="utf-8")
            first = run_benchmark_report.dataset_checksum(source_dir, scope)
            repeated = run_benchmark_report.dataset_checksum(source_dir, scope)

            alternate_file = source_dir / "app" / "src" / "example.cpp"
            alternate_file.parent.mkdir(parents=True)
            alternate_file.write_text(source_content, encoding="utf-8")
            different_path = run_benchmark_report.dataset_checksum(
                source_dir,
                ["app/include", "app/src"],
            )

            source_file.write_text("inline int example() { return 2; }\n", encoding="utf-8")
            different_content = run_benchmark_report.dataset_checksum(source_dir, scope)

        self.assertEqual(first, repeated)
        self.assertNotEqual(first, different_path)
        self.assertNotEqual(first, different_content)
        self.assertEqual(len(first), 64)

    def test_dataset_checksum_rejects_an_empty_scope(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            with self.assertRaises(run_benchmark_report.BenchmarkRunError):
                run_benchmark_report.dataset_checksum(Path(temporary_directory), ["app/include"])


if __name__ == "__main__":
    unittest.main()
