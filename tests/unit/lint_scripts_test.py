#!/usr/bin/env python3

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType


sys.dont_write_bytecode = True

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


def load_lint_module(module_name: str) -> ModuleType:
    module_path = LINT_DIR / f"{module_name}.py"
    spec = importlib.util.spec_from_file_location(f"reach_lint_{module_name}", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load lint module '{module_name}'")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_structure = load_lint_module("check_structure")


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
            template_dir = root / "packaging" / "winget" / "templates"
            template_dir.mkdir(parents=True)
            (template_dir / "zuudevs.Reach.yaml").write_text(
                "PackageIdentifier: zuudevs.Reach\n"
                "PackageVersion: 0.1.0\n",
                encoding="utf-8",
            )
            (template_dir / "zuudevs.Reach.installer.yaml").write_text(
                "PackageIdentifier: zuudevs.Reach\n"
                "PackageVersion: 0.1.0\n"
                "Installers:\n"
                "- Architecture: x64\n"
                "  InstallerUrl: https://example.com/v0.1.0/Reach-0.1.0-x64-setup.exe\n",
                encoding="utf-8",
            )
            (root / "packaging" / "winget" / "Reach.iss").write_text(
                '#define MyAppVersion "0.1.0"\n',
                encoding="utf-8",
            )

            result = run_script("check_version.py", "--root", str(root))

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("does not match", result.stderr)

    def test_structure_check_rejects_test_code_in_app(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            for relative_path in check_structure.REQUIRED_FILES:
                path = root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("", encoding="utf-8")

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

    def test_structure_check_rejects_missing_required_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            missing = "docs/CI.md"
            for relative_path in check_structure.REQUIRED_FILES:
                if relative_path == missing:
                    continue
                path = root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("", encoding="utf-8")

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
            self.assertIn(missing, result.stderr)

    def test_link_check_rejects_broken_relative_link(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            readme = root / "README.md"
            readme.write_text("[missing](does-not-exist.md)\n", encoding="utf-8")

            result = run_script(
                "check_links.py",
                "--root",
                str(root),
                "--files",
                str(readme),
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("broken link", result.stderr)
            self.assertIn("does-not-exist.md", result.stderr)

    def test_link_check_accepts_valid_links(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            readme = root / "README.md"
            readme.write_text(
                "[local](other.md)\n"
                "[external](https://example.com)\n"
                "[mail](mailto:owner@example.com)\n"
                "[fragment](#section)\n"
                "[anchor](other.md#section)\n"
                "![image](logo.svg)\n",
                encoding="utf-8",
            )
            (root / "other.md").write_text("# Other\n", encoding="utf-8")
            (root / "logo.svg").write_text("<svg/>\n", encoding="utf-8")

            result = run_script(
                "check_links.py",
                "--root",
                str(root),
                "--files",
                str(readme),
            )

            self.assertEqual(result.returncode, 0, result.stderr)

    def test_link_check_ignores_links_inside_code_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            readme = root / "README.md"
            readme.write_text(
                "```powershell\n[ignored](missing-in-fence.md)\n```\n"
                "`[ignored](missing-inline.md)`\n",
                encoding="utf-8",
            )

            result = run_script(
                "check_links.py",
                "--root",
                str(root),
                "--files",
                str(readme),
            )

            self.assertEqual(result.returncode, 0, result.stderr)

    def test_link_check_treats_windows_drive_paths_as_local(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            readme = root / "README.md"
            readme.write_text("[local](C:\\missing\\file.md)\n", encoding="utf-8")

            result = run_script(
                "check_links.py",
                "--root",
                str(root),
                "--files",
                str(readme),
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("file.md", result.stderr)

    def test_link_check_ignores_untracked_tool_documentation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            readme = root / "README.md"
            readme.write_text("[local](other.md)\n", encoding="utf-8")
            (root / "other.md").write_text("# Other\n", encoding="utf-8")

            tool_dir = root / "vcpkg" / "scripts"
            tool_dir.mkdir(parents=True)
            (tool_dir / "notes.md").write_text(
                "[broken](/docs/maintainers/guide.md)\n",
                encoding="utf-8",
            )

            subprocess.run(
                ["git", "-C", str(root), "init", "-q"],
                check=True,
                capture_output=True,
            )
            subprocess.run(
                ["git", "-C", str(root), "add", "README.md", "other.md"],
                check=True,
                capture_output=True,
            )

            result = run_script("check_links.py", "--root", str(root))

            self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(
        shutil.which("git") and (REPOSITORY_ROOT / ".git").exists(),
        "requires a git checkout of the repository",
    )
    def test_link_check_accepts_repository_documentation(self) -> None:
        result = run_script("check_links.py", "--root", str(REPOSITORY_ROOT))

        self.assertEqual(result.returncode, 0, result.stderr)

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
