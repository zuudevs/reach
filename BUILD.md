# Build Reach

English | [Bahasa Indonesia](BUILD.id.md)

This document is the single source of truth for compiling Reach. The [README](README.md) only carries the short version.

## 1. Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Windows | 10 or 11 | Reach is Windows-only. |
| CMake | 4.4.4 | Minimum required by `CMakeLists.txt`. |
| Ninja | 1.13.2 | Generator used by every preset. |
| Clang | 23.1.3 | Targets `x86_64-pc-windows-msvc` and `i686-pc-windows-msvc`. |
| Python | 3.12 | Build scripts plus the lint and report tooling. |
| vcpkg | 2026.10.16 | Dependency manager; must be bootstrapped. |
| Git | any recent version | Cloning and worktrees. |

### Install vcpkg

```powershell
git clone https://github.com/microsoft/vcpkg.git C:\vcpkg
C:\vcpkg\bootstrap-vcpkg.bat
$env:VCPKG_ROOT = "C:\vcpkg"
```

`VCPKG_ROOT` is required: the presets point CMake at `$env{VCPKG_ROOT}/scripts/buildsystems/vcpkg.cmake`. Set it for the current session with the command above, or permanently with:

```powershell
[Environment]::SetEnvironmentVariable("VCPKG_ROOT", "C:\vcpkg", "User")
```

### Python packages

```powershell
python -m pip install -r requirements.txt
```

Compiling only needs Python itself; `requirements.txt` adds the packages used by the lint and report tooling.

## 2. Get the source

```powershell
git clone https://github.com/zuudevs/reach.git
cd reach
```

The repository uses no git submodules.

## 3. Dependencies

Declared in `vcpkg.json` and installed automatically by vcpkg in manifest mode:

| Package | Used for |
|---|---|
| sdl3 | Window, renderer, events |
| sdl3-ttf | Text rendering |
| sdl3-image | SVG and image decoding |
| gtest | Unit tests |
| benchmark | Google Benchmark harness for the container layout measurement |

No versions are pinned in `vcpkg.json`, so vcpkg resolves the current baseline of each port for the selected triplet.

## 4. Presets

Every preset lives in `CMakePresets.json` and uses the Ninja generator. Build output goes to `build/<preset>`, install output to `dist/<preset>`.

| Preset | Architecture | Build type | Extra | Use it for |
|---|---|---|---|---|
| `reach-debug-x86` | x86 | Debug | – | Development on 32-bit |
| `reach-debug-x64` | x64 | Debug | – | Development on 64-bit |
| `reach-release-x86` | x86 | Release | – | Optimised 32-bit build |
| `reach-release-x64` | x64 | Release | – | Optimised 64-bit build |
| `reach-relwithdebinfo-x86` | x86 | RelWithDebInfo | – | Optimised build with debug symbols |
| `reach-relwithdebinfo-x64` | x64 | RelWithDebInfo | – | Optimised build with debug symbols |
| `reach-coverage-x86` | x86 | Debug | `ENABLE_COVERAGE=ON` | Coverage measurement; the contract only accepts x64 |
| `reach-coverage-x64` | x64 | Debug | `ENABLE_COVERAGE=ON` | Coverage measurement with the contract-accepted preset |
| `reach-sanitize-x64` | x64 | RelWithDebInfo | `ENABLE_SANITIZERS=ON` | ASan/UBSan correctness run |
| `reach-benchmark-x64` | x64 | Release | `REACH_BUILD_BENCHMARKS=ON` | Container layout benchmark measurement |

## 5. Configure, build, test

```powershell
cmake --preset reach-release-x64
cmake --build --preset reach-release-x64
ctest --test-dir build/reach-release-x64 --output-on-failure
```

The repository also exposes report and lint targets:

```powershell
cmake --build --preset reach-debug-x64 --target unit-test-report
cmake --build --preset reach-release-x64 --target integration-test-report
cmake --build --preset reach-sanitize-x64 --target sanitizer-test-report
cmake --build --preset reach-benchmark-x64 --target benchmark-test-report
cmake --build --preset reach-debug-x64 --target format_check
cmake --build --preset reach-debug-x64 --target tidy
cmake --build --preset reach-debug-x64 --target lint
```

The `lint` target needs the Python packages from `requirements.txt`.

## 6. CMake options

| Option | Default | Meaning |
|---|---|---|
| `ENABLE_COVERAGE` | `OFF` | LLVM source-based coverage instrumentation and reports |
| `ENABLE_SANITIZERS` | `OFF` | AddressSanitizer and UndefinedBehaviorSanitizer |
| `REACH_BUILD_BENCHMARKS` | `OFF` | Build the Google Benchmark measurement executables |

All three are defined in `cmake/modules/Options.cmake`. The presets set them for you; you can also pass them directly, for example `cmake --preset reach-debug-x64 -DENABLE_SANITIZERS=ON`.

## 7. Install and run

```powershell
cmake --install build/reach-release-x64
```

The result:

```
dist/reach-release-x64/
  bin/     reach.exe and the SDL3 runtime DLLs
  assets/  fonts/*.ttf and images/materials.svg
```

Reach copies the runtime libraries of every executable next to it after the link. The copy is retried because anti-virus software and the Windows search indexer can hold a transient lock on a freshly written file.

Reach resolves `../assets/...` relative to the current working directory, so start it from `bin`:

```powershell
cd dist\reach-release-x64\bin
.\reach.exe
```

Recordings are written to `recordings\reach_bt_<YYYYMMDD_HHMMSS>.wav` inside the working directory.

## 8. Coverage locally

```powershell
git config core.autocrlf true             # the dataset checksum is defined over CRLF checkouts
cmake --preset reach-coverage-x64
cmake --build --preset reach-coverage-x64 --target coverage-test-report
```

`git config core.autocrlf true` applies to this repository only, including every worktree created from it. Use `git config --global core.autocrlf true` to apply it to every repository on the machine instead. CI sets the same value before checking out the candidate and the baseline.

The report is written to `dist/reach-coverage-x64/coverage/` (JSON report, LCOV data, JUnit XML, raw `.profraw` files).

To reproduce the same-job baseline comparison that CI enforces, check the recorded baseline commit out into a separate worktree outside the repository and compare it with the candidate. The commit is the `comparison.baseline_ref` value in the measurement contract:

```powershell
$baseline = "C:\path\to\reach-coverage-baseline"
$baselineCommit = (Get-Content specs/v1/contracts/coverage-foundation.json -Raw | ConvertFrom-Json).comparison.baseline_ref
git worktree add $baseline $baselineCommit
cmake --preset reach-coverage-x64 -S $baseline -B "$baseline/build/reach-coverage-x64"
cmake --build "$baseline/build/reach-coverage-x64" --target coverage-test-report
python lint/compare_coverage_reports.py --contract specs/v1/contracts/coverage-foundation.json --baseline-report "$baseline/dist/reach-coverage-x64/coverage/coverage-report.json" --candidate-report dist/reach-coverage-x64/coverage/coverage-report.json --output dist/reach-coverage-x64/coverage/coverage-comparison.json --schema specs/v1/coverage-comparison.schema.json
```

Coverage measurement is x64-only in v1: `reach-coverage-x86` is not a preset accepted by the measurement contract. The gate itself is described in [docs/CI.md](docs/CI.md).

## 9. Benchmark locally

```powershell
cmake --preset reach-benchmark-x64
cmake --build --preset reach-benchmark-x64 --target benchmark-test-report
```

The `reach-benchmark-x64` preset is a Release x64 build with `REACH_BUILD_BENCHMARKS=ON`. The benchmark executables and the shipped application are compiled by the same CMake module, `cmake/modules/HandleReleaseFlags.cmake`, so both use identical optimization, architecture, and linker flags.

The measurement contract is `specs/v1/contracts/container-layout.json`. The report is written to `dist/reach-benchmark-x64/benchmark/` and contains the raw Google Benchmark output, the schema-validated benchmark report, and the host telemetry of the build machine. Every benchmark is single-threaded and measured over at least 10 repetitions after at least 0.5 seconds of warm-up.

The local command records the candidate measurement. The numeric gate runs in CI, where the recorded baseline is re-measured in the same job and on the same runner and the two are compared. To reproduce that comparison locally, measure the baseline checkout next to the candidate and run the comparison script:

```powershell
python lint/compare_benchmark_reports.py `
  --contract specs/v1/contracts/container-layout.json `
  --baseline-report baseline/dist/reach-benchmark-x64/benchmark/benchmark-report.json `
  --candidate-report dist/reach-benchmark-x64/benchmark/benchmark-report.json `
  --output dist/reach-benchmark-x64/benchmark/benchmark-comparison.json `
  --schema specs/v1/benchmark-comparison.schema.json
```

The telemetry records the operating-system name and version, the CPU model and logical core count, the machine architecture, the operating-system account name, and the Git author name configured on the build machine. See [PRIVACY.md](PRIVACY.md) for how that data is handled.

## 10. Troubleshooting

| Symptom | Fix |
|---|---|
| `Could not find toolchain file ... vcpkg.cmake` | `VCPKG_ROOT` is unset or points at the wrong folder. Set it and configure again. |
| vcpkg cannot install a dependency | Bootstrap vcpkg with `bootstrap-vcpkg.bat` and check network access; vcpkg builds missing ports from source. |
| `reach.exe` cannot find `../assets/images/materials.svg` | Start the app from `dist/<preset>/bin`, not from the build folder. |
| `SDL3.dll` is missing | Use the installed tree in `dist/<preset>/bin`, which contains the runtime DLLs. |
| The build fails while copying a runtime DLL | The copy is retried ten times. Delete `build/<preset>` and build again if the lock does not clear. |
| Stale CMake cache after changing the toolchain | Delete `build/<preset>` and configure again. |
