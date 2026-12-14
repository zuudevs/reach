#!/usr/bin/env python3

from __future__ import annotations

import argparse
import ctypes
import json
import shutil
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


EXPECTED_DLLS = (
	"SDL3.dll",
	"SDL3_ttf.dll",
	"SDL3_image.dll",
	"freetype.dll",
	"brotlicommon.dll",
	"brotlidec.dll",
	"bz2.dll",
	"libpng16.dll",
	"z.dll",
)
FORBIDDEN_RUNTIME_PREFIXES = ("benchmark", "gmock", "gtest")
PE_MACHINES = {
	"x86": 0x014C,
	"x64": 0x8664,
}
LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800


@dataclass(frozen=True)
class PeSection:
	virtual_address: int
	virtual_size: int
	raw_offset: int
	raw_size: int


@dataclass(frozen=True)
class PeImage:
	machine: int
	import_rva: int
	sections: tuple[PeSection, ...]


def parse_args() -> argparse.Namespace:
	parser = argparse.ArgumentParser(
		description="Install Reach into an isolated tree and validate its runtime layout."
	)
	parser.add_argument("--source-dir", type=Path, required=True)
	parser.add_argument("--binary-dir", type=Path, required=True)
	parser.add_argument("--install-dir", type=Path, required=True)
	parser.add_argument("--cmake-command", default="cmake")
	parser.add_argument(
		"--architecture",
		choices=sorted(PE_MACHINES),
		required=True,
	)
	parser.add_argument("--dependency-probe", type=Path, required=True)
	return parser.parse_args()


def is_within(path: Path, parent: Path) -> bool:
	try:
		path.resolve().relative_to(parent.resolve())
	except ValueError:
		return False
	return True


def validate_target_path(source_dir: Path, install_dir: Path) -> None:
	allowed_roots = (source_dir / "build", source_dir / "dist")
	if not any(is_within(install_dir, root) for root in allowed_roots):
		raise RuntimeError(
			f"Refusing to replace install directory outside build/ and dist/: {install_dir}"
		)


def read_u16(stream, offset: int) -> int:
	stream.seek(offset)
	data = stream.read(2)
	if len(data) != 2:
		raise RuntimeError("Unexpected end of PE file")
	return struct.unpack("<H", data)[0]


def read_u32(stream, offset: int) -> int:
	stream.seek(offset)
	data = stream.read(4)
	if len(data) != 4:
		raise RuntimeError("Unexpected end of PE file")
	return struct.unpack("<I", data)[0]


def read_pe_image(path: Path) -> PeImage:
	with path.open("rb") as stream:
		dos_header = stream.read(64)
		if len(dos_header) != 64 or dos_header[:2] != b"MZ":
			raise RuntimeError(f"Not a valid PE executable: {path}")

		pe_offset = read_u32(stream, 0x3C)
		stream.seek(pe_offset)
		if stream.read(4) != b"PE\0\0":
			raise RuntimeError(f"Missing PE signature: {path}")

		coff_offset = pe_offset + 4
		machine = read_u16(stream, coff_offset)
		number_of_sections = read_u16(stream, coff_offset + 2)
		size_of_optional_header = read_u16(stream, coff_offset + 16)
		optional_offset = coff_offset + 20

		magic = read_u16(stream, optional_offset)
		if magic == 0x10B:
			data_directory_offset = optional_offset + 96
		elif magic == 0x20B:
			data_directory_offset = optional_offset + 112
		else:
			raise RuntimeError(f"Unsupported PE optional-header format: {path}")

		number_of_directories = read_u32(stream, data_directory_offset - 4)
		import_rva = 0
		if number_of_directories > 1:
			import_rva = read_u32(stream, data_directory_offset + 8)

		section_offset = optional_offset + size_of_optional_header
		sections: list[PeSection] = []
		for index in range(number_of_sections):
			current = section_offset + index * 40
			virtual_size = read_u32(stream, current + 8)
			virtual_address = read_u32(stream, current + 12)
			raw_size = read_u32(stream, current + 16)
			raw_offset = read_u32(stream, current + 20)
			sections.append(
				PeSection(
					virtual_address=virtual_address,
					virtual_size=virtual_size,
					raw_offset=raw_offset,
					raw_size=raw_size,
				)
			)

	return PeImage(machine=machine, import_rva=import_rva, sections=tuple(sections))


def rva_to_offset(rva: int, sections: tuple[PeSection, ...], path: Path) -> int:
	for section in sections:
		span = max(section.virtual_size, section.raw_size)
		if section.virtual_address <= rva < section.virtual_address + span:
			delta = rva - section.virtual_address
			if delta >= section.raw_size:
				raise RuntimeError(f"PE data is not file-backed: {path}")
			return section.raw_offset + delta
	raise RuntimeError(f"Unable to map PE relative virtual address in: {path}")


def read_c_string(stream, offset: int, path: Path) -> str:
	stream.seek(offset)
	data = stream.read(512)
	terminator = data.find(b"\0")
	if terminator < 0:
		raise RuntimeError(f"Unterminated PE string in: {path}")
	return data[:terminator].decode("ascii")


def read_imports(path: Path) -> set[str]:
	image = read_pe_image(path)
	if image.import_rva == 0:
		return set()

	imports: set[str] = set()
	with path.open("rb") as stream:
		descriptor_offset = rva_to_offset(image.import_rva, image.sections, path)
		while True:
			descriptor = stream.read(20)
			if len(descriptor) != 20:
				raise RuntimeError(f"Unexpected end of PE import table: {path}")
			fields = struct.unpack("<IIIII", descriptor)
			name_rva = fields[3]
			if name_rva == 0:
				break
			name_offset = rva_to_offset(name_rva, image.sections, path)
			imports.add(read_c_string(stream, name_offset, path))
	return imports


def is_system_library(library_name: str) -> bool:
	try:
		ctypes.WinDLL(library_name, winmode=LOAD_LIBRARY_SEARCH_SYSTEM32)
	except OSError:
		return False
	return True


def validate_dependency_tree(
	executable: Path,
	bin_dir: Path,
	expected_machine: int,
	visited: set[Path] | None = None,
) -> None:
	if visited is None:
		visited = set()

	for library_name in read_imports(executable):
		candidate = bin_dir / library_name
		if not candidate.is_file():
			if is_system_library(library_name):
				continue
			raise RuntimeError(
				f"Installed runtime dependency is missing: {library_name}"
			)

		resolved = candidate.resolve()
		if resolved in visited:
			continue
		visited.add(resolved)

		image = read_pe_image(candidate)
		if image.machine != expected_machine:
			raise RuntimeError(
				f"Unexpected runtime DLL architecture for {candidate.name}: "
				f"expected {expected_machine:#x}, got {image.machine:#x}"
			)
		validate_dependency_tree(
			candidate,
			bin_dir,
			expected_machine,
			visited,
		)


def validate_loaded_runtime(dependency_probe: Path, bin_dir: Path) -> None:
	result = subprocess.run(
		[str(dependency_probe), str(bin_dir)],
		check=False,
		text=True,
		capture_output=True,
	)
	if result.returncode != 0:
		details = result.stderr.strip() or result.stdout.strip()
		raise RuntimeError(
			f"Installed runtime DLL load probe failed: {details}"
		)


def validate_install(
	install_dir: Path,
	architecture: str,
	dependency_probe: Path,
) -> None:
	bin_dir = install_dir / "bin"
	executable = bin_dir / "reach.exe"
	if not executable.is_file():
		raise RuntimeError(f"Installed executable is missing: {executable}")

	expected_machine = PE_MACHINES[architecture]
	probe_machine = read_pe_image(dependency_probe).machine
	if probe_machine != expected_machine:
		raise RuntimeError(
			"Unexpected dependency probe architecture: "
			f"expected {expected_machine:#x}, got {probe_machine:#x}"
		)

	actual_machine = read_pe_image(executable).machine
	if actual_machine != expected_machine:
		raise RuntimeError(
			f"Unexpected executable architecture: expected {architecture} "
			f"({expected_machine:#x}), got {actual_machine:#x}"
		)

	missing_dlls = [name for name in EXPECTED_DLLS if not (bin_dir / name).is_file()]
	if missing_dlls:
		raise RuntimeError(f"Installed runtime DLLs are missing: {', '.join(missing_dlls)}")

	for library in sorted(bin_dir.glob("*.dll")):
		actual_machine = read_pe_image(library).machine
		if actual_machine != expected_machine:
			raise RuntimeError(
				f"Unexpected runtime DLL architecture for {library.name}: "
				f"expected {architecture} ({expected_machine:#x}), "
				f"got {actual_machine:#x}"
			)

	forbidden_libraries = [
		library.name
		for library in bin_dir.glob("*.dll")
		if library.stem.lower().startswith(FORBIDDEN_RUNTIME_PREFIXES)
	]
	if forbidden_libraries:
		raise RuntimeError(
			"Development-only runtime libraries were installed: "
			+ ", ".join(forbidden_libraries)
		)

	validate_dependency_tree(executable, bin_dir, expected_machine)
	validate_loaded_runtime(dependency_probe, bin_dir)

	fonts_dir = install_dir / "assets" / "fonts"
	fonts = sorted(fonts_dir.glob("*.ttf")) if fonts_dir.is_dir() else []
	if not fonts:
		raise RuntimeError(f"No installed font files found in: {fonts_dir}")

	images_dir = install_dir / "assets" / "images"
	materials = images_dir / "materials.svg"
	if not materials.is_file():
		raise RuntimeError(f"Installed image asset is missing: {materials}")


def main() -> int:
	args = parse_args()
	source_dir = args.source_dir.resolve()
	binary_dir = args.binary_dir.resolve()
	install_dir = args.install_dir.resolve()
	dependency_probe = args.dependency_probe.resolve()

	validate_target_path(source_dir, install_dir)

	if install_dir.exists():
		for payload_name in ("bin", "assets"):
			payload_path = install_dir / payload_name
			if payload_path.is_dir():
				shutil.rmtree(payload_path)
			elif payload_path.exists():
				payload_path.unlink()

	install_dir.mkdir(parents=True, exist_ok=True)

	install = subprocess.run(
		[
			args.cmake_command,
			"--install",
			str(binary_dir),
			"--prefix",
			str(install_dir),
		],
		check=False,
		text=True,
		capture_output=True,
	)
	if install.returncode != 0:
		sys.stderr.write(install.stdout)
		sys.stderr.write(install.stderr)
		return install.returncode

	try:
		validate_install(install_dir, args.architecture, dependency_probe)
	except RuntimeError as error:
		print(f"Integration smoke test failed: {error}", file=sys.stderr)
		return 1

	summary = {
		"architecture": args.architecture,
		"install_dir": str(install_dir),
		"status": "passed",
	}
	print(json.dumps(summary, indent=2))
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
