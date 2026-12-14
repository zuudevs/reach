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
COVERAGE_CONTRACT = (
	REPOSITORY_ROOT / "specs" / "v1" / "contracts" / "coverage-foundation.json"
)

sys.dont_write_bytecode = True
sys.path.insert(0, str(LINT_DIR))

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


class CoverageToolsTest(unittest.TestCase):
    def test_contract_and_schema_are_valid(self) -> None:
        contract = load_contract()

        validate_coverage_contract.validate_contract(contract)
        validate_artifacts.validate(COVERAGE_SCHEMA, None)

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
