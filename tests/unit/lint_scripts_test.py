#!/usr/bin/env python3

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
LINT_DIR = REPOSITORY_ROOT / "lint"
TEST_SCHEMA = REPOSITORY_ROOT / "specs" / "v1" / "test.schema.json"
TEST_CONTRACT = (
	REPOSITORY_ROOT / "specs" / "v1" / "contracts" / "test-foundation.json"
)


def run_script(script_name: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(LINT_DIR / script_name), *arguments],
        check=False,
        text=True,
        capture_output=True,
    )


class LintScriptTest(unittest.TestCase):
    def test_version_check_rejects_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.30)\n"
                "project(reach VERSION 0.2.0 LANGUAGES CXX)\n",
                encoding="utf-8",
            )
            (root / "vcpkg.json").write_text(
                json.dumps({"name": "reach", "version": "0.1.0"}),
                encoding="utf-8",
            )

            result = run_script("check_version.py", "--root", str(root))

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not match", result.stderr)

    def test_structure_check_rejects_test_code_in_app(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            required_files = {
                "CMakeLists.txt": "project(reach VERSION 0.1.0)\n",
                "CMakePresets.json": "{}\n",
                "vcpkg.json": '{"version":"0.1.0"}\n',
                ".github/PULL_REQUEST_TEMPLATE.md": "template\n",
                "specs/v1/test.schema.json": "{}\n",
                "specs/v1/contracts/test-foundation.json": "{}\n",
                "specs/v1/coverage.schema.json": "{}\n",
                "specs/v1/contracts/coverage-foundation.json": "{}\n",
                "cmake/modules/HandleCoverage.cmake": "# coverage\n",
                "lint/run_test_report.py": "# runner\n",
                "lint/validate_test_contract.py": "# validator\n",
                "lint/run_coverage_report.py": "# coverage runner\n",
                "lint/validate_coverage_contract.py": "# coverage validator\n",
                "scripts/artifact-to-gdrive.py": "# uploader\n",
                "tests/unit/coverage_tools_test.py": "# coverage tests\n",
                "tests/unit/CMakeLists.txt": "# unit tests\n",
                "tests/integration/CMakeLists.txt": "# integration tests\n",
            }
            for relative_path, content in required_files.items():
                path = root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")

            invalid_path = root / "app" / "tests" / "invalid.cpp"
            invalid_path.parent.mkdir(parents=True)
            invalid_path.write_text("// invalid ownership\n", encoding="utf-8")

            subprocess.run(
                ["git", "-C", str(root), "init", "-q"],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "-C", str(root), "add", "."],
                check=True,
                capture_output=True,
            )

            result = run_script("check_structure.py", "--root", str(root))

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("app/tests/invalid.cpp", result.stderr)

    def test_artifact_check_rejects_binary_in_report_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            report_path = root / "dist" / "reach-benchmark-x64" / "benchmark"
            report_path.mkdir(parents=True)
            (report_path / "benchmark.exe").write_bytes(b"MZ")

            result = run_script("check_artifacts.py", "--root", str(root))

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("benchmark.exe", result.stderr)

    def test_test_report_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            junit_path = root / "ctest-junit.xml"
            report_path = root / "test-report.json"
            junit_path.write_text(
                """<?xml version="1.0" encoding="UTF-8"?>
<testsuites>
  <testsuite name="unit" tests="2" failures="0" errors="0" skipped="0">
    <testcase name="passes" classname="Example" time="0.01"/>
    <testcase name="also_passes" classname="Example" time="0.02"/>
  </testsuite>
</testsuites>
""",
                encoding="utf-8",
            )

            collect_result = run_script(
                "collect_test_results.py",
                "--junit",
                str(junit_path),
                "--output",
                str(report_path),
                "--contract-id",
                "reach-test-foundation-v1",
                "--gate",
                "unit",
                "--preset",
                "reach-debug-x64",
                "--architecture",
                "x64",
                "--compiler",
                "Clang 23.1.2",
            )
            self.assertEqual(collect_result.returncode, 0, collect_result.stderr)

            validate_result = run_script(
                "validate_artifacts.py",
                "--schema",
                str(TEST_SCHEMA),
                "--artifact",
                str(report_path),
            )
            self.assertEqual(validate_result.returncode, 0, validate_result.stderr)

            contract_result = run_script(
                "validate_test_contract.py",
                "--contract",
                str(TEST_CONTRACT),
                "--report",
                str(report_path),
                "--schema",
                str(TEST_SCHEMA),
            )
            self.assertEqual(contract_result.returncode, 0, contract_result.stderr)

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "passed")
            self.assertEqual(report["summary"]["total"], 2)
            self.assertEqual(report["summary"]["passed"], 2)

            report["preset"] = "unknown-preset"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            invalid_contract_result = run_script(
                "validate_test_contract.py",
                "--contract",
                str(TEST_CONTRACT),
                "--report",
                str(report_path),
                "--schema",
                str(TEST_SCHEMA),
            )
            self.assertNotEqual(invalid_contract_result.returncode, 0)
            self.assertIn("not allowed", invalid_contract_result.stderr)

            report["preset"] = "reach-debug-x64"
            report["status"] = "failed"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            invalid_result = run_script(
                "validate_artifacts.py",
                "--schema",
                str(TEST_SCHEMA),
                "--artifact",
                str(report_path),
            )
            self.assertNotEqual(invalid_result.returncode, 0)
            self.assertIn("does not match", invalid_result.stderr)

    def test_test_report_treats_skipped_test_as_unsuccessful(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            junit_path = root / "ctest-junit.xml"
            report_path = root / "test-report.json"
            junit_path.write_text(
                """<?xml version="1.0" encoding="UTF-8"?>
<testsuites>
  <testsuite name="unit" tests="1" failures="0" errors="0" skipped="1">
    <testcase name="skipped" classname="Example" time="0">
      <skipped message="not run"/>
    </testcase>
  </testsuite>
</testsuites>
""",
                encoding="utf-8",
            )

            collect_result = run_script(
                "collect_test_results.py",
                "--junit",
                str(junit_path),
                "--output",
                str(report_path),
                "--contract-id",
                "reach-test-foundation-v1",
                "--gate",
                "unit",
                "--preset",
                "reach-debug-x64",
                "--architecture",
                "x64",
                "--compiler",
                "Clang 23.1.2",
            )
            self.assertEqual(collect_result.returncode, 0, collect_result.stderr)

            validate_result = run_script(
                "validate_artifacts.py",
                "--schema",
                str(TEST_SCHEMA),
                "--artifact",
                str(report_path),
            )
            self.assertEqual(validate_result.returncode, 0, validate_result.stderr)

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["summary"]["skipped"], 1)

    def test_report_runner_emits_report_for_failed_test(self) -> None:
        cmake_command = shutil.which("cmake")
        ctest_command = shutil.which("ctest")
        self.assertIsNotNone(cmake_command)
        self.assertIsNotNone(ctest_command)

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source_dir = root / "source"
            binary_dir = root / "build"
            report_dir = root / "dist" / "reach-debug-x64" / "test-results"
            source_dir.mkdir()
            (source_dir / "CMakeLists.txt").write_text(
                "cmake_minimum_required(VERSION 3.21)\n"
                "project(ReportRunnerTest LANGUAGES NONE)\n"
                "enable_testing()\n"
                'add_test(NAME failing_test COMMAND "${CMAKE_COMMAND}" -E false)\n'
                'set_tests_properties(failing_test PROPERTIES LABELS unit)\n',
                encoding="utf-8",
            )

            configure_result = subprocess.run(
                [
                    str(cmake_command),
                    "-G",
                    "Ninja",
                    "-S",
                    str(source_dir),
                    "-B",
                    str(binary_dir),
                ],
                check=False,
                text=True,
                capture_output=True,
            )
            self.assertEqual(configure_result.returncode, 0, configure_result.stderr)

            junit_path = report_dir / "ctest-junit.xml"
            report_path = report_dir / "test-report.json"
            run_result = run_script(
                "run_test_report.py",
                "--ctest-command",
                str(ctest_command),
                "--test-dir",
                str(binary_dir),
                "--label",
                "unit",
                "--junit",
                str(junit_path),
                "--output",
                str(report_path),
                "--schema",
                str(TEST_SCHEMA),
                "--contract",
                str(TEST_CONTRACT),
                "--contract-id",
                "reach-test-foundation-v1",
                "--gate",
                "unit",
                "--preset",
                "reach-debug-x64",
                "--architecture",
                "x64",
                "--compiler",
                "Clang 23.1.2",
            )

            self.assertNotEqual(run_result.returncode, 0)
            self.assertTrue(report_path.is_file(), run_result.stderr)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["summary"]["failed"], 1)


if __name__ == "__main__":
    unittest.main()
