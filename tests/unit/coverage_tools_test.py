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
COVERAGE_SCHEMA = REPOSITORY_ROOT / "specs" / "v1" / "coverage.schema.json"
COVERAGE_COMPARISON_SCHEMA = (
	REPOSITORY_ROOT / "specs" / "v1" / "coverage-comparison.schema.json"
)
COVERAGE_CONTRACT = (
	REPOSITORY_ROOT / "specs" / "v1" / "contracts" / "coverage-foundation.json"
)

sys.dont_write_bytecode = True
sys.path.insert(0, str(LINT_DIR))

import compare_coverage_reports  # noqa: E402
import run_coverage_report  # noqa: E402
import validate_artifacts  # noqa: E402
import validate_coverage_contract  # noqa: E402


def load_contract() -> dict[str, object]:
	return json.loads(COVERAGE_CONTRACT.read_text(encoding="utf-8"))


def sample_file_summary() -> dict[str, object]:
	return {
		"lines": {"count": 10, "covered": 5, "percent": 50.0},
		"functions": {"count": 2, "covered": 1, "percent": 50.0},
		"regions": {"count": 20, "covered": 8, "percent": 40.0},
	}


def sample_report_summary() -> dict[str, object]:
	return {
		"line": {"covered": 5, "total": 10, "percent": 50.0},
		"function": {"covered": 1, "total": 2, "percent": 50.0},
		"region": {"covered": 8, "total": 20, "percent": 40.0},
	}


def sample_files() -> list[dict[str, object]]:
	return [
		{
			"path": "app/include/example.hpp",
			"summary": sample_report_summary(),
		}
	]


def summary_for_counts(counts: dict[str, tuple[int, int]]) -> dict[str, object]:
	summary: dict[str, object] = {}
	for metric_name, (covered, total) in counts.items():
		summary[metric_name] = {
			"covered": covered,
			"total": total,
			"percent": round(covered / total * 100.0, 6) if total else 0.0,
		}
	return summary


def comparison_contract(counts: dict[str, tuple[int, int]]) -> dict[str, object]:
	contract = copy.deepcopy(load_contract())
	contract["baseline"]["commit"] = "b" * 40
	contract["comparison"]["baseline_ref"] = "b" * 40
	contract["baseline"]["dataset_checksum"] = "c" * 64
	contract["baseline"]["metrics"] = summary_for_counts(counts)
	contract["gates"][0]["minimums"] = {
		metric_name: round(float(metric["percent"]) - 0.01, 6)
		for metric_name, metric in summary_for_counts(counts).items()
	}
	return contract


def sample_report_for_counts(
	contract: dict[str, object],
	counts: dict[str, tuple[int, int]],
	checksum: str,
) -> dict[str, object]:
	summary = summary_for_counts(counts)
	files = [
		{
			"path": "app/include/example.hpp",
			"summary": {
				metric_name: summary[metric_name]
				for metric_name in ("line", "function", "region")
			},
		}
	]
	return run_coverage_report.build_report(
		contract,
		files,
		"reach-coverage-x64",
		"x64",
		"Clang 23.1.3",
		checksum,
	)


class CoverageToolsTest(unittest.TestCase):
    def test_contract_and_schema_are_valid(self) -> None:
        contract = load_contract()

        validate_coverage_contract.validate_contract(contract)
        validate_artifacts.validate(COVERAGE_SCHEMA, None)
        validate_artifacts.validate(COVERAGE_COMPARISON_SCHEMA, None)

    def test_recorded_baseline_is_pinned(self) -> None:
        contract = load_contract()
        baseline = contract["baseline"]
        tolerance = contract["comparison"]["tolerance_percentage_points"]

        self.assertEqual(
            baseline["commit"], "8fb6b5af3a994350dec9b54729f8110d37ebe4d1"
        )
        self.assertEqual(
            baseline["dataset_checksum"],
            "db7e939ea77cb53b4deb3ae158d447ca3aafcc1a2084723d381130cb36890455",
        )
        self.assertEqual(
            baseline["metrics"],
            {
                "line": {"covered": 325, "total": 3662, "percent": 8.874932},
                "function": {"covered": 35, "total": 295, "percent": 11.864407},
                "region": {"covered": 170, "total": 1800, "percent": 9.444444},
            },
        )
        self.assertEqual(contract["comparison"]["baseline_ref"], baseline["commit"])
        self.assertEqual(tolerance, 0.01)
        self.assertEqual(contract["gates"][0]["mode"], "enforced")
        self.assertEqual(
            contract["gates"][0]["minimums"],
            {
                "line": 8.864932,
                "function": 11.854407,
                "region": 9.434444,
            },
        )
        for metric_name, metric in baseline["metrics"].items():
            self.assertAlmostEqual(
                contract["gates"][0]["minimums"][metric_name],
                metric["percent"] - tolerance,
                places=6,
            )

    def test_validator_rejects_inconsistent_baseline_metrics(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["baseline"]["metrics"]["line"]["percent"] = 99.0

        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_contract(contract)

    def test_validator_rejects_non_commit_baseline_reference(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["baseline"]["commit"] = "not-a-sha"
        contract["comparison"]["baseline_ref"] = "not-a-sha"

        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_contract(contract)

    def test_validator_rejects_minimums_that_ignore_the_tolerance(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["gates"][0]["minimums"]["line"] = 1.0

        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_contract(contract)

    def test_validator_rejects_non_enforced_gate_with_comparison(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["gates"][0]["mode"] = "baseline_establishment"

        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_contract(contract)

    def test_validator_rejects_unbounded_comparison_tolerance(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["comparison"]["tolerance_percentage_points"] = 100.0

        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_contract(contract)

    def test_validator_rejects_non_finite_report_metric(self) -> None:
        contract = load_contract()
        report = run_coverage_report.build_report(
            contract,
            sample_files(),
            "reach-coverage-x64",
            "x64",
            "Clang 23.1.3",
            "a" * 64,
        )
        report["summary"]["line"]["percent"] = float("nan")

        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_report(contract, report)

    def test_baseline_report_round_trip(self) -> None:
        contract = load_contract()
        report = run_coverage_report.build_report(
            contract,
            sample_files(),
            "reach-coverage-x64",
            "x64",
            "Clang 23.1.3",
            "a" * 64,
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            report_path = Path(temporary_directory) / "coverage-report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")

            validate_artifacts.validate(COVERAGE_SCHEMA, report_path)
            validate_coverage_contract.validate_report(contract, report)

        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["summary"]["line"]["percent"], 50.0)

    def test_enforced_gate_rejects_coverage_regression(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["gates"][0]["mode"] = "enforced"
        contract["gates"][0]["minimums"] = {
            "line": 60.0,
            "function": 60.0,
            "region": 60.0,
        }
        report = run_coverage_report.build_report(
            contract,
            sample_files(),
            "reach-coverage-x64",
            "x64",
            "Clang 23.1.3",
            "a" * 64,
        )

        self.assertEqual(report["status"], "failed")
        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_report(contract, report)

    def test_validator_rejects_contract_metadata_mismatch(self) -> None:
        contract = load_contract()
        report = run_coverage_report.build_report(
            contract,
            sample_files(),
            "reach-coverage-x64",
            "x64",
            "Clang 23.1.3",
            "a" * 64,
        )

        report["source_scope"] = ["app/src"]
        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_report(contract, report)

        report["source_scope"] = contract["dataset"]["source_scope"]
        report["gate"]["minimums"]["line"] = 1.0
        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_report(contract, report)

    def test_validator_enforces_pinned_dataset_checksum(self) -> None:
        contract = copy.deepcopy(load_contract())
        contract["dataset"]["checksum_value"] = "b" * 64
        report = run_coverage_report.build_report(
            contract,
            sample_files(),
            "reach-coverage-x64",
            "x64",
            "Clang 23.1.3",
            "a" * 64,
        )

        with self.assertRaises(validate_coverage_contract.CoverageContractError):
            validate_coverage_contract.validate_report(contract, report)

        report["dataset_checksum"] = "b" * 64
        validate_coverage_contract.validate_report(contract, report)

    def test_comparison_passes_for_equal_coverage(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "c" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)

        comparison = compare_coverage_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "passed")
        self.assertEqual(comparison["failure_reasons"], [])
        self.assertEqual(comparison["delta"]["line"], 0.0)
        self.assertEqual(comparison["candidate"]["commit"], "candidate-commit")

    def test_comparison_accepts_regression_within_tolerance(self) -> None:
        baseline_counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        candidate_counts = {
            "line": (4999, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(baseline_counts)
        baseline = sample_report_for_counts(contract, baseline_counts, "c" * 64)
        candidate = sample_report_for_counts(contract, candidate_counts, "d" * 64)

        comparison = compare_coverage_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "passed")
        self.assertAlmostEqual(comparison["delta"]["line"], -0.01, places=6)

    def test_comparison_rejects_coverage_regression(self) -> None:
        baseline_counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        candidate_counts = {
            "line": (4998, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(baseline_counts)
        baseline = sample_report_for_counts(contract, baseline_counts, "c" * 64)
        candidate = sample_report_for_counts(contract, candidate_counts, "d" * 64)

        comparison = compare_coverage_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "failed")
        self.assertTrue(
            any("regressed" in reason for reason in comparison["failure_reasons"])
        )

    def test_comparison_rejects_baseline_drift(self) -> None:
        baseline_counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        drifted_counts = {
            "line": (4900, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(baseline_counts)
        baseline = sample_report_for_counts(contract, drifted_counts, "c" * 64)
        candidate = sample_report_for_counts(contract, baseline_counts, "d" * 64)

        comparison = compare_coverage_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "failed")
        self.assertTrue(
            any("drifted" in reason for reason in comparison["failure_reasons"])
        )

    def test_comparison_rejects_baseline_checksum_mismatch(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "e" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)

        comparison = compare_coverage_reports.build_comparison(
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

    def test_comparison_rejects_candidate_with_wrong_environment(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "c" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)
        candidate["preset"] = "reach-coverage-x86"

        comparison = compare_coverage_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "failed")
        self.assertTrue(
            any(
                "preset" in reason for reason in comparison["failure_reasons"]
            )
        )

    def test_comparison_rejects_baseline_with_wrong_environment(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "c" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)
        baseline["compiler"] = "MSVC 19.40"

        comparison = compare_coverage_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "failed")
        self.assertTrue(
            any(
                "compiler" in reason for reason in comparison["failure_reasons"]
            )
        )

    def test_comparison_rejects_candidate_summary_that_contradicts_files(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "c" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)
        candidate["files"][0]["summary"]["line"]["covered"] = 1

        comparison = compare_coverage_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        self.assertEqual(comparison["status"], "failed")
        self.assertTrue(
            any(
                "does not match the aggregate" in reason
                for reason in comparison["failure_reasons"]
            )
        )

    def test_comparison_rejects_non_finite_metric(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "c" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)
        candidate["summary"]["line"]["percent"] = float("nan")

        with self.assertRaises(compare_coverage_reports.CoverageComparisonError):
            compare_coverage_reports.build_comparison(
                contract,
                baseline,
                candidate,
                "candidate-commit",
            )

    def test_comparison_cli_rejects_non_finite_report(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "c" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)
        candidate["summary"]["line"]["percent"] = float("nan")

        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            contract_path = directory / "coverage-foundation.json"
            baseline_path = directory / "baseline-coverage-report.json"
            candidate_path = directory / "candidate-coverage-report.json"
            comparison_path = directory / "coverage-comparison.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

            exit_code = compare_coverage_reports.main(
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
                    str(COVERAGE_COMPARISON_SCHEMA),
                    "--coverage-schema",
                    str(COVERAGE_SCHEMA),
                ]
            )

            self.assertEqual(exit_code, 1)
            self.assertFalse(comparison_path.exists())

    def test_comparison_cli_reports_missing_input(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)

        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            contract_path = directory / "coverage-foundation.json"
            comparison_path = directory / "coverage-comparison.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")

            exit_code = compare_coverage_reports.main(
                [
                    "--contract",
                    str(contract_path),
                    "--baseline-report",
                    str(directory / "missing-baseline.json"),
                    "--candidate-report",
                    str(directory / "missing-candidate.json"),
                    "--output",
                    str(comparison_path),
                    "--schema",
                    str(COVERAGE_COMPARISON_SCHEMA),
                    "--coverage-schema",
                    str(COVERAGE_SCHEMA),
                ]
            )

            self.assertEqual(exit_code, 1)
            self.assertFalse(comparison_path.exists())

    def test_comparison_schema_rejects_unknown_properties(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "c" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)
        comparison = compare_coverage_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )
        comparison["unexpected"] = True

        with tempfile.TemporaryDirectory() as temporary_directory:
            comparison_path = Path(temporary_directory) / "coverage-comparison.json"
            comparison_path.write_text(json.dumps(comparison), encoding="utf-8")

            with self.assertRaises(RuntimeError):
                validate_artifacts.validate(
                    COVERAGE_COMPARISON_SCHEMA,
                    comparison_path,
                )

    def test_comparison_report_matches_schema(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "c" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)
        comparison = compare_coverage_reports.build_comparison(
            contract,
            baseline,
            candidate,
            "candidate-commit",
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            comparison_path = Path(temporary_directory) / "coverage-comparison.json"
            comparison_path.write_text(json.dumps(comparison), encoding="utf-8")

            validate_artifacts.validate(COVERAGE_COMPARISON_SCHEMA, comparison_path)

    def test_comparison_cli_writes_report_for_passing_candidate(self) -> None:
        counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(counts)
        baseline = sample_report_for_counts(contract, counts, "c" * 64)
        candidate = sample_report_for_counts(contract, counts, "d" * 64)

        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            contract_path = directory / "coverage-foundation.json"
            baseline_path = directory / "baseline-coverage-report.json"
            candidate_path = directory / "candidate-coverage-report.json"
            comparison_path = directory / "coverage-comparison.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

            exit_code = compare_coverage_reports.main(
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
                    str(COVERAGE_COMPARISON_SCHEMA),
                    "--coverage-schema",
                    str(COVERAGE_SCHEMA),
                    "--candidate-commit",
                    "candidate-commit",
                ]
            )

            self.assertEqual(exit_code, 0)
            self.assertTrue(comparison_path.is_file())
            written = json.loads(comparison_path.read_text(encoding="utf-8"))
            self.assertEqual(written["status"], "passed")
            validate_artifacts.validate(COVERAGE_COMPARISON_SCHEMA, comparison_path)

    def test_comparison_cli_fails_for_regressing_candidate(self) -> None:
        baseline_counts = {
            "line": (5000, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        candidate_counts = {
            "line": (4990, 10000),
            "function": (2500, 5000),
            "region": (4000, 10000),
        }
        contract = comparison_contract(baseline_counts)
        baseline = sample_report_for_counts(contract, baseline_counts, "c" * 64)
        candidate = sample_report_for_counts(contract, candidate_counts, "d" * 64)

        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            contract_path = directory / "coverage-foundation.json"
            baseline_path = directory / "baseline-coverage-report.json"
            candidate_path = directory / "candidate-coverage-report.json"
            comparison_path = directory / "coverage-comparison.json"
            contract_path.write_text(json.dumps(contract), encoding="utf-8")
            baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
            candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

            exit_code = compare_coverage_reports.main(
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
                    str(COVERAGE_COMPARISON_SCHEMA),
                    "--coverage-schema",
                    str(COVERAGE_SCHEMA),
                ]
            )

            self.assertEqual(exit_code, 1)
            self.assertTrue(comparison_path.is_file())
            written = json.loads(comparison_path.read_text(encoding="utf-8"))
            self.assertEqual(written["status"], "failed")
            self.assertTrue(written["failure_reasons"])

    def test_llvm_export_is_filtered_to_production_scope(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            source_dir = Path(temporary_directory)
            (source_dir / "app" / "src").mkdir(parents=True)
            (source_dir / "app" / "include").mkdir(parents=True)
            (source_dir / "tests" / "unit").mkdir(parents=True)
            production_file = source_dir / "app" / "src" / "main.cpp"
            production_file.write_text("int main() { return 0; }\n", encoding="utf-8")
            test_file = source_dir / "tests" / "unit" / "main_test.cpp"
            test_file.write_text("TEST(Test, Example) {}\n", encoding="utf-8")

            payload = json.dumps(
                {
                    "data": [
                        {
                            "files": [
                                {"filename": str(production_file), "summary": sample_file_summary()},
                                {"filename": str(test_file), "summary": sample_file_summary()},
                            ]
                        }
                    ],
                    "type": "llvm.coverage.json.export",
                    "version": "2.0.1",
                }
            )

            files = run_coverage_report.parse_llvm_export(payload, source_dir)

        self.assertEqual([entry["path"] for entry in files], ["app/src/main.cpp"])
        self.assertEqual(
            files[0]["summary"]["line"],
            {"covered": 5, "total": 10, "percent": 50.0},
        )
        self.assertEqual(
            files[0]["summary"]["function"],
            {"covered": 1, "total": 2, "percent": 50.0},
        )
        self.assertEqual(
            files[0]["summary"]["region"],
            {"covered": 8, "total": 20, "percent": 40.0},
        )

    def test_llvm_export_rejects_conflicting_duplicate_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            source_dir = Path(temporary_directory)
            production_dir = source_dir / "app" / "src"
            production_dir.mkdir(parents=True)
            production_file = production_dir / "main.cpp"
            production_file.write_text("int main() { return 0; }\n", encoding="utf-8")
            conflicting_summary = copy.deepcopy(sample_file_summary())
            conflicting_summary["lines"]["covered"] = 4
            payload = json.dumps(
                {
                    "data": [
                        {
                            "files": [
                                {"filename": str(production_file), "summary": sample_file_summary()},
                                {"filename": str(production_file), "summary": conflicting_summary},
                            ]
                        }
                    ],
                    "type": "llvm.coverage.json.export",
                    "version": "2.0.1",
                }
            )

            with self.assertRaises(run_coverage_report.CoverageRunError):
                run_coverage_report.parse_llvm_export(payload, source_dir)

    def test_dataset_checksum_is_stable_and_path_sensitive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            source_dir = Path(temporary_directory)
            source_file = source_dir / "app" / "include" / "example.hpp"
            source_file.parent.mkdir(parents=True)
            source_content = "inline int example() { return 1; }\n"
            source_file.write_text(source_content, encoding="utf-8")
            first = run_coverage_report.dataset_checksum(source_dir)
            repeated = run_coverage_report.dataset_checksum(source_dir)

            alternate_file = source_dir / "app" / "src" / "example.cpp"
            alternate_file.parent.mkdir(parents=True)
            alternate_file.write_text(source_content, encoding="utf-8")
            different_path = run_coverage_report.dataset_checksum(source_dir)

            source_file.write_text("inline int example() { return 2; }\n", encoding="utf-8")
            different_content = run_coverage_report.dataset_checksum(source_dir)

        self.assertEqual(first, repeated)
        self.assertNotEqual(first, different_path)
        self.assertNotEqual(different_path, different_content)
        self.assertEqual(len(first), 64)

    def test_clean_output_paths_removes_stale_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            output_dir = root / "coverage"
            raw_dir = output_dir / "raw"
            raw_dir.mkdir(parents=True)
            stale_path = output_dir / "stale.html"
            stale_path.write_text("stale\n", encoding="utf-8")
            profdata_path = root / "build" / "coverage" / "coverage.profdata"
            report_path = output_dir / "coverage-report.json"
            lcov_path = output_dir / "coverage.lcov"
            junit_path = output_dir / "ctest-junit.xml"

            run_coverage_report.clean_output_paths(
                raw_dir,
                profdata_path,
                report_path,
                lcov_path,
                junit_path,
            )

            self.assertFalse(stale_path.exists())
            self.assertTrue(raw_dir.is_dir())
            self.assertTrue(output_dir.is_dir())


if __name__ == "__main__":
    unittest.main()
