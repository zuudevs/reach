#!/usr/bin/env python3

"""Collect the host environment telemetry recorded with every benchmark run."""

from __future__ import annotations

import argparse
import getpass
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

sys.dont_write_bytecode = True


TELEMETRY_SCHEMA_VERSION = "v1.0.0"

OS_NAMES = {
	"windows": "windows",
	"linux": "linux",
	"darwin": "macos",
}

ARCHITECTURES = {
	"amd64": "x86_64",
	"x86_64": "x86_64",
	"x64": "x86_64",
	"arm64": "arm64",
	"aarch64": "arm64",
	"i386": "x86",
	"i486": "x86",
	"i586": "x86",
	"i686": "x86",
	"x86": "x86",
	"armv6l": "arm",
	"armv7l": "arm",
	"armv8l": "arm",
}


def default_repository_root() -> Path:
	return Path(__file__).resolve().parents[1]


def collect_os_name() -> str:
	return OS_NAMES.get(platform.system().lower(), "other")


def collect_os_version() -> str:
	version = platform.release().strip()
	return version if version else "unknown"


def collect_os_username() -> str:
	try:
		username = getpass.getuser().strip()
	except (OSError, KeyError):
		username = ""

	if username:
		return username

	for variable in ("USERNAME", "USER", "LOGNAME"):
		value = os.environ.get(variable, "").strip()
		if value:
			return value

	return "unknown"


def collect_git_username(root: Path) -> str | None:
	command = ["git", "-C", str(root), "config", "--get", "user.name"]
	try:
		result = subprocess.run(
			command,
			check=False,
			text=True,
			capture_output=True,
		)
	except OSError:
		return None

	if result.returncode != 0:
		return None

	name = result.stdout.strip()
	return name if name else None


def collect_architecture() -> str:
	machine = platform.machine().strip().lower()
	return ARCHITECTURES.get(machine, "other")


def collect_windows_cpu_model() -> str | None:
	try:
		import winreg
	except ImportError:
		return None

	key_path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
	try:
		with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
			value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
	except OSError:
		return None

	model = str(value).strip()
	return model if model else None


def collect_linux_cpu_model() -> str | None:
	cpuinfo = Path("/proc/cpuinfo")
	if not cpuinfo.is_file():
		return None

	try:
		content = cpuinfo.read_text(encoding="utf-8", errors="replace")
	except OSError:
		return None

	for line in content.splitlines():
		if line.lower().startswith("model name"):
			_, _, model = line.partition(":")
			model = model.strip()
			if model:
				return model

	return None


def collect_macos_cpu_model() -> str | None:
	command = ["sysctl", "-n", "machdep.cpu.brand_string"]
	try:
		result = subprocess.run(
			command,
			check=False,
			text=True,
			capture_output=True,
		)
	except OSError:
		return None

	if result.returncode != 0:
		return None

	model = result.stdout.strip()
	return model if model else None


def collect_cpu_model() -> str | None:
	system = platform.system().lower()
	if system == "windows":
		return collect_windows_cpu_model()
	if system == "linux":
		return collect_linux_cpu_model()
	if system == "darwin":
		return collect_macos_cpu_model()
	return None


def collect_logical_cores() -> int | None:
	count = os.cpu_count()
	if count is None or count < 1:
		return None
	return count


def collect_telemetry(root: Path) -> dict[str, Any]:
	"""Build a host telemetry document that matches the telemetry schema."""

	return {
		"schema_version": TELEMETRY_SCHEMA_VERSION,
		"collected_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
		"os": {
			"name": collect_os_name(),
			"version": collect_os_version(),
		},
		"user": {
			"os_username": collect_os_username(),
			"git_username": collect_git_username(root),
		},
		"hardware": {
			"arch": collect_architecture(),
			"cpu_model": collect_cpu_model(),
			"logical_cores": collect_logical_cores(),
		},
	}


def build_argument_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Collect the host environment telemetry for a benchmark run."
	)
	parser.add_argument(
		"--root",
		type=Path,
		default=default_repository_root(),
		help="repository root (default: the parent of lint/)",
	)
	parser.add_argument("--output", type=Path)
	parser.add_argument("--schema", type=Path)
	return parser


def main(argv: Sequence[str] | None = None) -> int:
	import json

	args = build_argument_parser().parse_args(argv)
	root = args.root.resolve()

	telemetry = collect_telemetry(root)

	if args.schema is not None:
		import validate_artifacts

		schema = args.schema.resolve()
		validate_artifacts.validate_artifact(
			schema,
			telemetry,
			f"host telemetry for '{root}'",
		)

	if args.output is not None:
		output = args.output.resolve()
		output.parent.mkdir(parents=True, exist_ok=True)
		output.write_text(
			json.dumps(telemetry, indent=2, ensure_ascii=False) + "\n",
			encoding="utf-8",
		)
		print(f"host telemetry written: {output}")
	else:
		print(json.dumps(telemetry, indent=2, ensure_ascii=False))

	return 0


if __name__ == "__main__":
	raise SystemExit(main())
