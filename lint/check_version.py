#!/usr/bin/env python3
"""Check that every version source in the repository agrees.

The sources are the CMake project version, the vcpkg manifest version, the
Windows Package Manager manifest version, and the Inno Setup installer
script. The Windows Package Manager correlates an installed package with its
manifest through the version the installer reports, so a mismatch between
those sources breaks the upgrade path rather than only the build.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Sequence


_PROJECT_COMMAND = re.compile(r"project\s*\(", re.IGNORECASE)
_CMAKE_VERSION = re.compile(
    r"(?<![A-Za-z0-9_])VERSION\s+([0-9]+(?:\.[0-9]+){0,3})(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
_YAML_VERSION = re.compile(r"^PackageVersion:[ \t]*(\S+)[ \t]*$", re.MULTILINE)
_YAML_INSTALLER_URL = re.compile(
    r"^[ \t-]*InstallerUrl:[ \t]*(\S+)[ \t]*$",
    re.MULTILINE,
)
_INNO_VERSION = re.compile(
    r'^[ \t]*#define[ \t]+MyAppVersion[ \t]+"([^"]+)"[ \t]*$',
    re.MULTILINE,
)


class VersionCheckError(RuntimeError):
    """Raised when a version cannot be read or compared."""


def default_repository_root() -> Path:
    """Return the repository root containing this script."""

    return Path(__file__).resolve().parents[1]


def _strip_cmake_comments(text: str) -> str:
    """Remove line and bracket comments while preserving line boundaries."""

    result: list[str] = []
    index = 0
    in_string = False

    while index < len(text):
        char = text[index]

        if in_string:
            result.append(char)
            if char == "\\" and index + 1 < len(text):
                result.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                in_string = False
            index += 1
            continue

        if char == '"':
            in_string = True
            result.append(char)
            index += 1
            continue

        if char == "#":
            bracket = re.match(r"#\[(=*)\[", text[index:])
            if bracket is None:
                newline = text.find("\n", index)
                if newline == -1:
                    break
                index = newline
                continue

            closing = "]" + bracket.group(1) + "]"
            end = text.find(closing, index + bracket.end())
            if end == -1:
                raise VersionCheckError("unterminated CMake bracket comment")

            comment = text[index : end + len(closing)]
            result.extend("\n" if value == "\n" else " " for value in comment)
            index = end + len(closing)
            continue

        result.append(char)
        index += 1

    return "".join(result)


def _skip_quoted(text: str, index: int) -> int:
    """Return the index immediately after the quoted string at ``index``."""

    index += 1
    while index < len(text):
        if text[index] == "\\" and index + 1 < len(text):
            index += 2
            continue
        if text[index] == '"':
            return index + 1
        index += 1
    return index


def _project_commands(text: str) -> list[str]:
    """Extract the contents of CMake ``project(...)`` commands."""

    commands: list[str] = []
    index = 0

    while index < len(text):
        if text[index] == '"':
            index = _skip_quoted(text, index)
            continue

        match = _PROJECT_COMMAND.match(text, index)
        if match is None:
            index += 1
            continue

        open_paren = match.end() - 1
        depth = 1
        cursor = open_paren + 1
        while cursor < len(text) and depth:
            if text[cursor] == '"':
                cursor = _skip_quoted(text, cursor)
                continue
            if text[cursor] == "(":
                depth += 1
            elif text[cursor] == ")":
                depth -= 1
            cursor += 1

        if depth:
            raise VersionCheckError("unterminated project() command in CMake file")

        commands.append(text[open_paren + 1 : cursor - 1])
        index = cursor

    return commands


def extract_cmake_project_version(cmake_file: Path) -> str:
    """Read the VERSION argument from the first project() command."""

    try:
        text = cmake_file.read_text(encoding="utf-8")
    except OSError as error:
        raise VersionCheckError(f"cannot read CMake file '{cmake_file}': {error}") from error

    try:
        commands = _project_commands(_strip_cmake_comments(text))
    except VersionCheckError:
        raise
    except (IndexError, TypeError) as error:
        raise VersionCheckError(f"cannot parse CMake file '{cmake_file}': {error}") from error

    if not commands:
        raise VersionCheckError(f"no project() command found in '{cmake_file}'")

    command = commands[0]
    masked_command = re.sub(
        r'"(?:\\.|[^"\\])*"',
        lambda match: " " * len(match.group(0)),
        command,
    )
    version = _CMAKE_VERSION.search(masked_command)
    if version is None:
        raise VersionCheckError(
            f"project() in '{cmake_file}' does not contain a numeric VERSION argument"
        )

    return version.group(1)


def extract_vcpkg_version(vcpkg_file: Path) -> str:
    """Read the version field from a vcpkg manifest."""

    try:
        with vcpkg_file.open("r", encoding="utf-8") as stream:
            manifest = json.load(stream)
    except OSError as error:
        raise VersionCheckError(f"cannot read vcpkg manifest '{vcpkg_file}': {error}") from error
    except json.JSONDecodeError as error:
        raise VersionCheckError(f"invalid JSON in '{vcpkg_file}': {error}") from error

    if not isinstance(manifest, dict):
        raise VersionCheckError(f"'{vcpkg_file}' must contain a JSON object")

    version = manifest.get("version")
    if not isinstance(version, str) or not version.strip():
        raise VersionCheckError(f"'{vcpkg_file}' must contain a non-empty string 'version'")

    return version.strip()


def _resolve_path(path: Path, root: Path) -> Path:
    if path.is_absolute():
        return path.resolve()
    return (root / path).resolve()


def _read_text(path: Path, description: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as error:
        raise VersionCheckError(
            f"cannot read {description} '{path}': {error}"
        ) from error


def extract_winget_package_version(manifest_file: Path) -> str:
    """Read the PackageVersion field of a Windows Package Manager manifest."""

    text = _read_text(manifest_file, "WinGet manifest")
    match = _YAML_VERSION.search(text)
    if match is None:
        raise VersionCheckError(
            f"WinGet manifest '{manifest_file}' has no PackageVersion field"
        )

    return match.group(1)


def extract_winget_installer_url(installer_file: Path) -> str:
    """Read the InstallerUrl field of a Windows Package Manager manifest."""

    text = _read_text(installer_file, "WinGet installer manifest")
    match = _YAML_INSTALLER_URL.search(text)
    if match is None:
        raise VersionCheckError(
            f"WinGet installer manifest '{installer_file}' has no InstallerUrl field"
        )

    return match.group(1)


def extract_inno_script_version(script_file: Path) -> str:
    """Read the MyAppVersion define of an Inno Setup script."""

    text = _read_text(script_file, "Inno Setup script")
    match = _INNO_VERSION.search(text)
    if match is None:
        raise VersionCheckError(
            f"Inno Setup script '{script_file}' has no MyAppVersion define"
        )

    return match.group(1)


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare the project version with every version source."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=default_repository_root(),
        help="repository root (default: the parent of lint/)",
    )
    parser.add_argument(
        "--cmake-file",
        "--cmake",
        dest="cmake_file",
        type=Path,
        help="CMake file to inspect (default: ROOT/CMakeLists.txt)",
    )
    parser.add_argument(
        "--vcpkg-file",
        "--vcpkg",
        dest="vcpkg_file",
        type=Path,
        help="vcpkg manifest to inspect (default: ROOT/vcpkg.json)",
    )
    parser.add_argument(
        "--winget-manifest-file",
        "--winget",
        dest="winget_manifest_file",
        type=Path,
        help=(
            "WinGet manifest to inspect (default: "
            "ROOT/packaging/winget/templates/zuudevs.Reach.yaml)"
        ),
    )
    parser.add_argument(
        "--winget-installer-file",
        dest="winget_installer_file",
        type=Path,
        help=(
            "WinGet installer manifest to inspect (default: "
            "ROOT/packaging/winget/templates/zuudevs.Reach.installer.yaml)"
        ),
    )
    parser.add_argument(
        "--installer-script-file",
        dest="installer_script_file",
        type=Path,
        help=(
            "Inno Setup script to inspect (default: "
            "ROOT/packaging/winget/Reach.iss)"
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_argument_parser().parse_args(argv)
    root = args.root.resolve()
    cmake_file = _resolve_path(args.cmake_file or Path("CMakeLists.txt"), root)
    vcpkg_file = _resolve_path(args.vcpkg_file or Path("vcpkg.json"), root)
    winget_manifest_file = _resolve_path(
        args.winget_manifest_file
        or Path("packaging/winget/templates/zuudevs.Reach.yaml"),
        root,
    )
    winget_installer_file = _resolve_path(
        args.winget_installer_file
        or Path("packaging/winget/templates/zuudevs.Reach.installer.yaml"),
        root,
    )
    installer_script_file = _resolve_path(
        args.installer_script_file or Path("packaging/winget/Reach.iss"),
        root,
    )

    try:
        versions = {
            "CMake project": extract_cmake_project_version(cmake_file),
            "vcpkg manifest": extract_vcpkg_version(vcpkg_file),
            "WinGet manifest": extract_winget_package_version(winget_manifest_file),
            "Inno Setup script": extract_inno_script_version(installer_script_file),
        }
        installer_url = extract_winget_installer_url(winget_installer_file)
    except VersionCheckError as error:
        print(f"version check failed: {error}", file=sys.stderr)
        return 1

    reference_name = "CMake project"
    reference_version = versions[reference_name]
    mismatches = [
        f"{name} version {version!r} does not match {reference_name} version "
        f"{reference_version!r}"
        for name, version in versions.items()
        if version != reference_version
    ]

    if f"/v{reference_version}/" not in installer_url:
        mismatches.append(
            f"WinGet InstallerUrl {installer_url!r} does not point at the "
            f"version-specific download path '/v{reference_version}/'"
        )

    if mismatches:
        print("version check failed:", file=sys.stderr)
        for mismatch in mismatches:
            print(f"- {mismatch}", file=sys.stderr)
        return 1

    print(
        "version check passed: every version source matches "
        f"({reference_version})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
