#!/usr/bin/env python3
"""Check that the CMake project and vcpkg manifest versions agree."""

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


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compare the root CMake project VERSION with vcpkg.json's version."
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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_argument_parser().parse_args(argv)
    root = args.root.resolve()
    cmake_file = _resolve_path(args.cmake_file or Path("CMakeLists.txt"), root)
    vcpkg_file = _resolve_path(args.vcpkg_file or Path("vcpkg.json"), root)

    try:
        cmake_version = extract_cmake_project_version(cmake_file)
        vcpkg_version = extract_vcpkg_version(vcpkg_file)
    except VersionCheckError as error:
        print(f"version check failed: {error}", file=sys.stderr)
        return 1

    if cmake_version != vcpkg_version:
        print(
            "version check failed: "
            f"CMake version {cmake_version!r} does not match vcpkg version {vcpkg_version!r}",
            file=sys.stderr,
        )
        return 1

    print(f"version check passed: CMake and vcpkg versions match ({cmake_version})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
