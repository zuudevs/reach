<div align="center">
  <img src="./assets/images/logo.svg" width="96" alt="Reach logo">
  <h1>Reach</h1>
</div>

English | [Bahasa Indonesia](README.id.md)

**Reach** is a small Windows companion app that puts your Bluetooth audio controls in one place: switch Bluetooth on or off, record what your headset is playing into a WAV file, and set the volume.

[![CI](https://github.com/zuudevs/reach/actions/workflows/ci.yml/badge.svg)](https://github.com/zuudevs/reach/actions/workflows/ci.yml)
[![C++23](https://img.shields.io/badge/C%2B%2B-23-00599C)](https://isocpp.org/)
[![Windows](https://img.shields.io/badge/platform-Windows-0078D4?logo=windows)](https://learn.microsoft.com/windows/)

## What is Reach?

Reach is a **companion app**: a small utility that stays next to your other windows instead of taking over the screen. It talks to Windows directly, so you can do three things in one place instead of hunting through Settings and sound mixers:

- **Switch Bluetooth on or off** and see whether a device is connected.
- **Record what your Bluetooth device is playing** — a lecture through a headset, for example — into a normal `.wav` file. This captures the *playback* stream, not your microphone.
- **Mute or unmute the speaker and change the volume** with one slider.

The window is borderless and small (480×96 pixels plus a draggable title bar), so it can sit in a corner while you work. New to this kind of program? Reach is a **Windows-only desktop application written in C++23**: [SDL3](https://libsdl.org/) draws the interface, Windows' own audio APIs do the actual work, and everything else in this repository (tests, lint rules, CI) supports that one program.

## Features

- Bluetooth power toggle with connected-device status
- One-click recording of Bluetooth playback to WAV (48 kHz, 16-bit, stereo)
- On-screen recording timer
- Speaker mute/unmute and a volume slider
- Lightweight borderless window you can drag anywhere
- x86 and x64 builds with automated tests, formatting, and static-analysis gates

## Requirements

To **run** Reach: Windows 10 or 11 (x64 recommended).

To **build** it: Windows 10/11, [CMake](https://cmake.org/) 4.4.4, [Ninja](https://ninja-build.org/), [Clang](https://clang.llvm.org/) 23.1.3, [Python](https://www.python.org/) 3.12, and [vcpkg](https://vcpkg.io/) with `VCPKG_ROOT` pointing at it. Full setup: [BUILD.md](BUILD.md).

## Install

Reach is published on the [releases page](https://github.com/zuudevs/reach/releases). Download `Reach-<version>-x64-setup.exe` and run it: the installer installs per user, creates a Start Menu shortcut, and registers an uninstaller. A portable archive is published next to it for anyone who prefers to unpack it and run `bin\reach.exe` directly.

The installer is **not code-signed**, so Windows SmartScreen shows an "unrecognised publisher" warning the first time it runs. Choose "More info" → "Run anyway". The published `SHA256SUMS.txt` verifies the download.

## Quick start

```powershell
git clone https://github.com/zuudevs/reach.git
cd reach
$env:VCPKG_ROOT = "C:\path\to\vcpkg"                        # where vcpkg is installed
cmake --preset reach-release-x64                             # prepare the build folder
cmake --build --preset reach-release-x64                     # compile reach.exe
ctest --test-dir build/reach-release-x64 --output-on-failure # run the tests

cmake --install build/reach-release-x64                      # install into dist/
cd dist\reach-release-x64\bin
.\reach.exe
```

Reach loads its fonts and images relative to the working directory, so it has to be started from `bin`. Recordings are written to `recordings\reach_bt_<timestamp>.wav` next to the executable.

> **Beginner note:** a *preset* is a ready-made set of build settings saved in `CMakePresets.json`. `reach-release-x64` means "optimised 64-bit build"; use `reach-debug-x64` while you are changing code.

## Project structure

```
app/          the application itself
  src/        implementation files (main, drivers, utilities)
  include/    headers, grouped by concern
  assets/     fonts and images shipped with the app
tests/        unit tests (isolated) and integration tests (installed app)
benchmarks/   Google Benchmark measurement executables, one per topic
lint/         repository checks: version, structure, reports, coverage and benchmark comparison
specs/        versioned measurement contracts and result schemas
cmake/        CMake modules for tests, lint, sanitizers, coverage, and benchmarks
```

## How it works

| Layer | Where | Job |
|---|---|---|
| Drivers | `app/include/drivers`, `app/src/drivers` | Talk to Windows: Bluetooth state, speaker volume, audio capture. |
| Widgets | `app/include/widgets` | Generic building blocks: containers, labels, buttons, sliders. |
| UI | `app/include/ui` | The controls you actually see: window bar, Bluetooth/record/speaker buttons, volume slider. |
| Utilities | `app/include/utils`, `app/src/utils` | Shared helpers: font pool and SVG atlas texture. |

The recording path is the interesting one: Reach asks Windows which process is playing Bluetooth audio, then opens a *process loopback* stream for that process and writes the raw PCM samples into a WAV file.

## Documentation

| Document | Purpose |
|---|---|
| [BUILD.md](BUILD.md) | Prerequisites, presets, build, test, coverage, and benchmark commands |
| [docs/CI.md](docs/CI.md) | What CI runs, the coverage and benchmark gates, and artifact upload |
| [docs/RELEASE.md](docs/RELEASE.md) | How a release is published, verified, and submitted to Windows Package Manager |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each release |
| [PRIVACY.md](PRIVACY.md) | What the CI artifact uploader sends to Google Drive |

## Status

Reach is at version **1.0.0**: Windows only, with a minimal interface. This is the first public release. The release process is documented in [docs/RELEASE.md](docs/RELEASE.md), and bugs and ideas are welcome in the [issue tracker](https://github.com/zuudevs/reach/issues).

## License

Reach is released under the [MIT License](LICENSE). Copyright (c) 2026 zuudevs.
