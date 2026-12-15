#!/usr/bin/env python3

"""Tests for the release tooling: version agreement and packaging metadata."""

from __future__ import annotations

import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
LINT_DIR = REPOSITORY_ROOT / "lint"
PACKAGING_DIR = REPOSITORY_ROOT / "packaging" / "winget"
WINGET_TEMPLATE_DIR = PACKAGING_DIR / "templates"

sys.dont_write_bytecode = True
sys.path.insert(0, str(LINT_DIR))

import check_version  # noqa: E402
import check_winget_validation  # noqa: E402
import extract_release_notes  # noqa: E402
import render_winget_manifest  # noqa: E402


VERSION_MANIFEST = WINGET_TEMPLATE_DIR / "zuudevs.Reach.yaml"
LOCALE_MANIFEST = WINGET_TEMPLATE_DIR / "zuudevs.Reach.locale.en-US.yaml"
INSTALLER_MANIFEST = WINGET_TEMPLATE_DIR / "zuudevs.Reach.installer.yaml"
INSTALLER_SCRIPT = PACKAGING_DIR / "Reach.iss"
ICON_GENERATOR = PACKAGING_DIR / "generate_installer_icon.py"

PACKAGE_IDENTIFIER = "zuudevs.Reach"
INSTALLER_SHA256_PLACEHOLDER = "{{INSTALLER_SHA256}}"

# The Windows Package Manager client on the release runner is older than
# manifest schema 1.28.0, so it compares the schema header against the
# schema it knows and reports the header URL as a mismatch. The header is
# correct; the warning is an artefact of the old client.
OLD_CLIENT_SCHEMA_WARNING = (
	"The schema header URL does not match the expected pattern"
)
OLD_CLIENT_VALIDATION_OUTPUT = (
	"Manifest validation succeeded with warnings.\n"
	"Manifest Warning: The schema header URL does not match the expected "
	"pattern. Value: # yaml-language-server: $schema=https://aka.ms/"
	"winget-manifest.installer.1.28.0.schema.json Line: 1, Column: 25 "
	"File: zuudevs.Reach.installer.yaml\n"
	"Manifest Warning: The schema header URL does not match the expected "
	"pattern. Value: # yaml-language-server: $schema=https://aka.ms/"
	"winget-manifest.defaultLocale.1.28.0.schema.json Line: 1, Column: 25 "
	"File: zuudevs.Reach.locale.en-US.yaml\n"
	"Manifest Warning: The schema header URL does not match the expected "
	"pattern. Value: # yaml-language-server: $schema=https://aka.ms/"
	"winget-manifest.version.1.28.0.schema.json Line: 1, Column: 25 "
	"File: zuudevs.Reach.yaml\n"
)

# The workflow_run trigger matches its workflow names as glob patterns, so a
# name that contains a glob metacharacter has to escape it. The Windows
# Package Manager is not involved here: this is GitHub's own trigger parser.
GLOB_METACHARACTERS = frozenset("*?[]!+")


def read_text(path: Path) -> str:
	return path.read_text(encoding="utf-8")


def extract_workflow_name(workflow: str) -> str:
	"""Return the ``name:`` of a workflow file."""

	match = re.search(
		r"^name:[ \t]*(?P<name>.+?)[ \t]*\r?$", workflow, re.MULTILINE
	)
	if match is None:
		raise ValueError("the workflow has no name")

	return match.group("name").strip().strip("\"'")


def extract_workflow_run_patterns(workflow: str) -> list[str]:
	"""Return the workflow names the ``workflow_run`` trigger listens for."""

	lines = workflow.splitlines()
	in_trigger = False
	in_list = False
	patterns: list[str] = []

	for line in lines:
		stripped = line.strip()
		if not in_trigger:
			in_trigger = stripped == "workflow_run:"
			continue
		if not in_list:
			if stripped.startswith("#"):
				continue
			in_list = stripped == "workflows:"
			continue
		if stripped.startswith("#") or not stripped:
			continue
		if not stripped.startswith("- "):
			break
		patterns.append(stripped[2:].strip().strip("\"'"))

	if not patterns:
		raise ValueError("the workflow has no workflow_run trigger")

	return patterns


def unescape_glob(pattern: str) -> str:
	"""Return the literal string a glob pattern matches."""

	return re.sub(r"\\(.)", r"\1", pattern)


def has_unescaped_metacharacter(pattern: str) -> bool:
	"""Report whether the pattern contains a glob metacharacter that is not escaped."""

	escaped = False
	for character in pattern:
		if escaped:
			escaped = False
			continue
		if character == "\\":
			escaped = True
			continue
		if character in GLOB_METACHARACTERS:
			return True

	return False


class ReleaseToolsTest(unittest.TestCase):
    def test_every_version_source_agrees(self) -> None:
        cmake_version = check_version.extract_cmake_project_version(
            REPOSITORY_ROOT / "CMakeLists.txt"
        )
        vcpkg_version = check_version.extract_vcpkg_version(
            REPOSITORY_ROOT / "vcpkg.json"
        )
        winget_version = check_version.extract_winget_package_version(VERSION_MANIFEST)
        inno_version = check_version.extract_inno_script_version(INSTALLER_SCRIPT)

        self.assertEqual(cmake_version, vcpkg_version)
        self.assertEqual(cmake_version, winget_version)
        self.assertEqual(cmake_version, inno_version)

    def test_the_version_check_accepts_the_repository(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            exit_code = check_version.main(["--root", str(REPOSITORY_ROOT)])

        self.assertEqual(exit_code, 0)

    def test_the_version_check_rejects_a_mismatched_manifest(self) -> None:
        version = check_version.extract_winget_package_version(VERSION_MANIFEST)
        with tempfile.TemporaryDirectory() as temporary_directory:
            manifest = Path(temporary_directory) / "manifest.yaml"
            manifest.write_text(
                read_text(VERSION_MANIFEST).replace(
                    f"PackageVersion: {version}", "PackageVersion: 9.9.9"
                ),
                encoding="utf-8",
            )

            with contextlib.redirect_stderr(io.StringIO()):
                exit_code = check_version.main(
                    [
                        "--root",
                        str(REPOSITORY_ROOT),
                        "--winget-manifest-file",
                        str(manifest),
                    ]
                )

            self.assertEqual(exit_code, 1)

    def test_the_version_check_rejects_an_installer_url_for_another_version(
        self,
    ) -> None:
        version = check_version.extract_winget_package_version(VERSION_MANIFEST)
        with tempfile.TemporaryDirectory() as temporary_directory:
            manifest = Path(temporary_directory) / "installer.yaml"
            manifest.write_text(
                read_text(INSTALLER_MANIFEST).replace(
                    f"/v{version}/", "/v9.9.9/"
                ),
                encoding="utf-8",
            )

            with contextlib.redirect_stderr(io.StringIO()):
                exit_code = check_version.main(
                    [
                        "--root",
                        str(REPOSITORY_ROOT),
                        "--winget-installer-file",
                        str(manifest),
                    ]
                )

            self.assertEqual(exit_code, 1)

    def test_the_version_check_rejects_a_missing_package_version(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            manifest = Path(temporary_directory) / "manifest.yaml"
            manifest.write_text("PackageIdentifier: zuudevs.Reach\n", encoding="utf-8")

            with self.assertRaises(check_version.VersionCheckError):
                check_version.extract_winget_package_version(manifest)

    def test_the_version_check_rejects_a_missing_inno_define(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            script = Path(temporary_directory) / "Reach.iss"
            script.write_text("[Setup]\nAppName=Reach\n", encoding="utf-8")

            with self.assertRaises(check_version.VersionCheckError):
                check_version.extract_inno_script_version(script)

    def test_the_installer_url_points_at_the_version_specific_download(self) -> None:
        version = check_version.extract_winget_package_version(VERSION_MANIFEST)
        installer_url = check_version.extract_winget_installer_url(INSTALLER_MANIFEST)

        self.assertIn(f"/v{version}/", installer_url)
        self.assertTrue(installer_url.startswith("https://github.com/zuudevs/reach/"))

    def test_the_installer_url_names_the_installer_the_script_builds(self) -> None:
        version = check_version.extract_winget_package_version(VERSION_MANIFEST)
        installer_url = check_version.extract_winget_installer_url(INSTALLER_MANIFEST)
        script = read_text(INSTALLER_SCRIPT)

        self.assertIn("OutputBaseFilename=Reach-{#MyAppVersion}-x64-setup", script)
        self.assertTrue(
            installer_url.endswith(f"/Reach-{version}-x64-setup.exe"),
            "the installer URL does not name the installer the script builds: "
            f"{installer_url}",
        )

    def test_the_winget_manifests_share_their_identity(self) -> None:
        identifier = f"PackageIdentifier: {PACKAGE_IDENTIFIER}"
        version = (
            f"PackageVersion: "
            f"{check_version.extract_winget_package_version(VERSION_MANIFEST)}"
        )

        for manifest in (VERSION_MANIFEST, LOCALE_MANIFEST, INSTALLER_MANIFEST):
            text = read_text(manifest)
            self.assertIn(identifier, text)
            self.assertIn(version, text)
            self.assertIn("ManifestVersion: 1.28.0", text)

    def test_the_winget_manifests_declare_the_supported_schema(self) -> None:
        expected_headers = {
            VERSION_MANIFEST: "winget-manifest.version.1.28.0.schema.json",
            LOCALE_MANIFEST: "winget-manifest.defaultLocale.1.28.0.schema.json",
            INSTALLER_MANIFEST: "winget-manifest.installer.1.28.0.schema.json",
        }

        for manifest, header in expected_headers.items():
            first_line = read_text(manifest).splitlines()[0]
            self.assertTrue(first_line.startswith("# yaml-language-server: $schema="))
            self.assertIn(header, first_line)

    def test_the_installer_manifest_targets_the_inno_installer(self) -> None:
        text = read_text(INSTALLER_MANIFEST)

        self.assertIn("InstallerType: inno", text)
        self.assertIn("Scope: user", text)
        self.assertIn("Architecture: x64", text)
        self.assertIn("Custom: /CURRENTUSER", text)

    def test_the_installer_manifest_keeps_the_sha256_placeholder(self) -> None:
        # The release workflow fills the digest in once the installer is
        # built. A committed digest would go stale as soon as the installer
        # is rebuilt.
        text = read_text(INSTALLER_MANIFEST)

        self.assertIn(INSTALLER_SHA256_PLACEHOLDER, text)

    def test_the_installer_manifest_uses_the_uninstall_registry_key(self) -> None:
        # Inno Setup names the Add or Remove Programs entry after the App Id
        # and appends "_is1" to it. The Windows Package Manager reads the
        # ProductCode from that registry key name.
        text = read_text(INSTALLER_MANIFEST)

        self.assertIn("ProductCode: zuudevs_Reach_is1", text)
        self.assertIn("AppId=zuudevs_Reach", read_text(INSTALLER_SCRIPT))

    def test_the_installer_script_installs_for_the_current_user(self) -> None:
        script = read_text(INSTALLER_SCRIPT)

        self.assertIn("PrivilegesRequired=lowest", script)
        self.assertIn("PrivilegesRequiredOverridesAllowed=commandline", script)
        self.assertNotIn("PrivilegesRequiredOverridesAllowed=dialog", script)

    def test_the_installer_script_supports_x64_only(self) -> None:
        script = read_text(INSTALLER_SCRIPT)

        self.assertIn("ArchitecturesAllowed=x64compatible", script)
        self.assertIn("ArchitecturesInstallIn64BitMode=x64compatible", script)

    def test_the_installer_script_starts_the_app_from_the_bin_folder(self) -> None:
        # Reach resolves its fonts and images relative to the current working
        # directory, so every shortcut has to start the application from the
        # bin folder.
        script = read_text(INSTALLER_SCRIPT)
        icons_section = script.split("[Icons]", 1)[1].split("[Run]", 1)[0]

        self.assertEqual(icons_section.count("WorkingDir: \"{app}\\bin\""), 2)
        self.assertIn(
            "WorkingDir: \"{app}\\bin\"",
            script.split("[Run]", 1)[1],
        )

    def test_the_icon_generator_uses_the_project_logo(self) -> None:
        generator = read_text(ICON_GENERATOR)

        self.assertIn("assets", generator)
        self.assertIn("logo.svg", generator)
        self.assertIn("pillow_lunasvg", generator)
        self.assertIn("ICO", generator)

    def test_the_logo_source_is_tracked(self) -> None:
        self.assertTrue((REPOSITORY_ROOT / "assets" / "images" / "logo.svg").is_file())

    def test_the_renderer_fills_the_release_time_values(self) -> None:
        version = check_version.extract_winget_package_version(VERSION_MANIFEST)
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            installer = directory / f"Reach-{version}-x64-setup.exe"
            installer.write_bytes(b"installer payload")
            output = directory / "winget"

            written = render_winget_manifest.render_manifests(
                WINGET_TEMPLATE_DIR,
                output,
                installer,
                version,
            )

            self.assertEqual(len(written), 3)
            digest = render_winget_manifest.compute_sha256(installer)
            rendered = (output / "zuudevs.Reach.installer.yaml").read_text(
                encoding="utf-8"
            )
            self.assertIn(f"InstallerSha256: {digest}", rendered)
            self.assertNotIn(
                render_winget_manifest.INSTALLER_SHA256_PLACEHOLDER,
                rendered,
            )

            locale = (output / "zuudevs.Reach.locale.en-US.yaml").read_text(
                encoding="utf-8"
            )
            self.assertIn(
                f"ReleaseNotes: https://github.com/zuudevs/reach/releases/tag/v{version}",
                locale,
            )
            self.assertNotIn(
                render_winget_manifest.RELEASE_TAG_PLACEHOLDER,
                locale,
            )

    def test_the_renderer_rejects_a_version_mismatch(self) -> None:
        version = check_version.extract_winget_package_version(VERSION_MANIFEST)
        other = "9.9.9" if version != "9.9.9" else "8.8.8"
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            installer = directory / f"Reach-{other}-x64-setup.exe"
            installer.write_bytes(b"installer payload")

            with self.assertRaises(render_winget_manifest.ManifestRenderError):
                render_winget_manifest.render_manifests(
                    WINGET_TEMPLATE_DIR,
                    directory / "winget",
                    installer,
                    other,
                )

    def test_the_renderer_rejects_a_missing_installer(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)

            with self.assertRaises(render_winget_manifest.ManifestRenderError):
                render_winget_manifest.render_manifests(
                    WINGET_TEMPLATE_DIR,
                    directory / "winget",
                    directory / "missing.exe",
                    "0.1.0",
                )

    def test_the_renderer_rejects_an_unfilled_placeholder(self) -> None:
        with self.assertRaises(render_winget_manifest.ManifestRenderError):
            render_winget_manifest.render_manifest(
                "ReleaseNotes: {{UNKNOWN_VALUE}}",
                "A" * 64,
                "v0.1.0",
            )

    def test_the_release_notes_come_from_the_changelog(self) -> None:
        notes = extract_release_notes.extract_release_notes(
            REPOSITORY_ROOT / "CHANGELOG.md",
            "1.0.0",
        )

        self.assertIn("The first public release of Reach.", notes)
        self.assertNotIn("## [", notes)
        self.assertNotIn("[1.0.0]:", notes)
        self.assertNotIn("[Unreleased]:", notes)

    def test_the_release_notes_reject_an_unknown_version(self) -> None:
        with self.assertRaises(extract_release_notes.ReleaseNotesError):
            extract_release_notes.extract_release_notes(
                REPOSITORY_ROOT / "CHANGELOG.md",
                "9.9.9",
            )

    def test_the_release_notes_stop_at_the_next_section(self) -> None:
        notes = extract_release_notes.find_version_section(
            "## [1.0.0]\n\nFirst release.\n\n## [2.0.0]\n\nSecond release.\n",
            "1.0.0",
        )

        self.assertEqual(notes, "First release.")

    def test_the_release_workflow_waits_for_a_green_ci_run(self) -> None:
        workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "release.yml")

        self.assertIn("workflow_run:", workflow)
        self.assertIn("github.event.workflow_run.conclusion", workflow)
        self.assertIn("github.event.workflow_run.event", workflow)
        self.assertIn("github.event.workflow_run.head_branch", workflow)
        self.assertIn("github.event.workflow_run.head_sha", workflow)

    def test_the_release_workflow_triggers_on_the_ci_workflow(self) -> None:
        ci_workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "ci.yml")
        release_workflow = read_text(
            REPOSITORY_ROOT / ".github" / "workflows" / "release.yml"
        )

        ci_name = extract_workflow_name(ci_workflow)
        patterns = extract_workflow_run_patterns(release_workflow)

        self.assertIn(ci_name, [unescape_glob(pattern) for pattern in patterns])

    def test_the_release_workflow_escapes_the_glob_metacharacters(self) -> None:
        # An unescaped metacharacter makes GitHub fail to parse the
        # trigger, and the release workflow then never starts.
        release_workflow = read_text(
            REPOSITORY_ROOT / ".github" / "workflows" / "release.yml"
        )

        for pattern in extract_workflow_run_patterns(release_workflow):
            self.assertFalse(
                has_unescaped_metacharacter(pattern),
                f"the workflow_run trigger {pattern!r} contains an unescaped "
                "glob metacharacter, so GitHub cannot parse the trigger",
            )

    def test_the_release_workflow_resolves_the_tag_before_publishing(self) -> None:
        workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "release.yml")

        self.assertIn("resolve-release:", workflow)
        self.assertIn("needs.resolve-release.outputs.eligible == 'true'", workflow)
        self.assertIn("repos/$env:GITHUB_REPOSITORY/tags", workflow)

    def test_the_release_workflow_verifies_the_tag(self) -> None:
        workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "release.yml")

        self.assertIn("git rev-list -n 1", workflow)
        self.assertIn("git cat-file -t", workflow)
        self.assertIn("--verify-tag", workflow)

    def test_the_release_workflow_publishes_the_expected_assets(self) -> None:
        workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "release.yml")

        for asset in (
            "Reach-$env:VERSION-x64-setup.exe",
            "Reach-$env:VERSION-x64-portable.zip",
            "SHA256SUMS.txt",
            "zuudevs.Reach.yaml",
            "zuudevs.Reach.locale.en-US.yaml",
            "zuudevs.Reach.installer.yaml",
        ):
            self.assertIn(asset, workflow)

    def test_the_release_workflow_records_the_flat_asset_names(self) -> None:
        # GitHub release assets are flat, so the checksum file has to name
        # the files exactly as they are published. A "winget/" prefix would
        # break "sha256sum -c SHA256SUMS.txt" for a user who downloads every
        # asset into one folder.
        workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "release.yml")

        self.assertIn('$lines += "$digest  $($file.Name)"', workflow)
        self.assertNotIn('"winget/$($file.Name)"', workflow)

    def test_the_release_workflow_writes_unix_line_endings_in_the_checksums(
        self,
    ) -> None:
        # "sha256sum -c" reads a carriage return as part of the file name,
        # so a checksum file with Windows line endings fails on every entry.
        workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "release.yml")

        self.assertIn("[System.IO.File]::WriteAllText(", workflow)
        self.assertIn('($lines -join "`n") + "`n"', workflow)
        self.assertNotIn("$lines | Set-Content -Path $checksums", workflow)

    def test_the_ci_workflow_runs_on_a_release_tag(self) -> None:
        workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "ci.yml")

        self.assertIn('tags:', workflow)
        self.assertIn('- "v*"', workflow)

    def test_the_validation_check_accepts_the_known_old_client_warning(
        self,
    ) -> None:
        # The release runner ships a Windows Package Manager client that
        # predates manifest schema 1.28.0. It reports the schema header URL
        # as a mismatch, and that one warning must not stop the release.
        problems = check_winget_validation.collect_problems(
            OLD_CLIENT_VALIDATION_OUTPUT,
            [OLD_CLIENT_SCHEMA_WARNING],
        )

        self.assertEqual(problems, [])

    def test_the_validation_check_rejects_an_unexpected_warning(self) -> None:
        output = (
            "Manifest validation succeeded with warnings.\n"
            "Manifest Warning: The schema header URL does not match the "
            "expected pattern.\n"
            "Manifest Warning: The installer switch contains a network "
            "address.\n"
        )

        problems = check_winget_validation.collect_problems(
            output,
            [OLD_CLIENT_SCHEMA_WARNING],
        )

        self.assertEqual(len(problems), 1)
        self.assertIn("network address", problems[0])

    def test_the_validation_check_rejects_an_error(self) -> None:
        output = (
            "Manifest validation failed.\n"
            "Manifest Error: The manifest is invalid.\n"
        )

        problems = check_winget_validation.collect_problems(output)

        self.assertGreaterEqual(len(problems), 2)

    def test_the_validation_check_rejects_output_without_a_result(self) -> None:
        # A client that never ran produces no output at all, and that must
        # not pass by accident.
        problems = check_winget_validation.collect_problems("")

        self.assertEqual(len(problems), 1)

    def test_the_release_workflow_validates_the_manifests_with_the_checker(
        self,
    ) -> None:
        workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "release.yml")

        self.assertIn("lint/check_winget_validation.py", workflow)
        self.assertIn("--allow-warning $knownWarning", workflow)
        self.assertIn("if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }", workflow)

    def test_the_release_workflow_takes_the_tooling_from_the_default_branch(
        self,
    ) -> None:
        # The product is built from the tag, but a tag is a snapshot of the
        # product and not of the process that publishes it. The checker
        # therefore comes from the default branch.
        workflow = read_text(REPOSITORY_ROOT / ".github" / "workflows" / "release.yml")

        self.assertIn("github.event.repository.default_branch", workflow)
        self.assertIn("path: tooling", workflow)
        self.assertIn("tooling/lint/check_winget_validation.py", workflow)

    def test_the_validation_check_is_part_of_the_repository_structure(
        self,
    ) -> None:
        structure = read_text(LINT_DIR / "check_structure.py")

        self.assertIn('"lint/check_winget_validation.py"', structure)


if __name__ == "__main__":
    unittest.main()
