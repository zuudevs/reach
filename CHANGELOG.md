# Changelog

All notable changes to Reach are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

The **application** changes are listed here. Changes to the repository tooling that never reach a user — CI gates, lint rules, measurement contracts — are described in [docs/CI.md](docs/CI.md) and in the pull request history.

## [Unreleased]

Nothing yet.

## [1.0.0] - 2026-12-15

The first public release of Reach.

### Added

- Bluetooth power toggle with a live connected-device indicator.
- One-click recording of the Bluetooth playback stream to a WAV file (48 kHz, 16-bit, stereo). The recorded signal is the playback stream, not the microphone.
- On-screen recording timer that shows how long the current take has been running.
- Speaker mute/unmute button and a volume slider.
- A small frameless window (480 × 144 pixels including the draggable title bar) that stays out of the way.
- A generated SVG atlas and a font pool, so the icon set and the text rendering share one texture pipeline.

### Notes

- Windows only. The x64 build is the published one; the x86 build is tested but not distributed.
- The installer and the portable archive are published as GitHub Release assets, and the package is submitted to the Windows Package Manager (`winget`) community repository.
- The installer is **not code-signed**, so Windows SmartScreen shows an "unrecognised publisher" warning on the first run. See [docs/RELEASE.md](docs/RELEASE.md) for what that means and how signing can be added later.
- Reach loads its fonts and images relative to the current working directory, so it must be started from the `bin` folder of the installation.

[Unreleased]: https://github.com/zuudevs/reach/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/zuudevs/reach/releases/tag/v1.0.0
