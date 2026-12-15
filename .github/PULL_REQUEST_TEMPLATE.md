## Summary

<!-- Describe the user-visible or technical outcome. -->

## Change type

- [ ] Feature
- [ ] Bug fix
- [ ] Refactor
- [ ] Tests
- [ ] Benchmark or performance work
- [ ] Build, CI, lint, or packaging
- [ ] Documentation
- [ ] Other

## Scope and architecture

<!-- List the affected modules and explain why the changes belong there. -->

## Validation

<!-- List the exact commands and relevant presets that were run. -->

- [ ] Formatting checked
- [ ] Tidy/lint checked
- [ ] Version and repository-structure lint checked
- [ ] Unit tests passed
- [ ] Integration tests passed or marked not applicable
- [ ] x86 and x64 builds passed, or the affected matrix is documented

## Measurement contract

<!--
Every benchmark, profiling, coverage, or performance measurement requires a
versioned contract under specs/v1/contracts/. If no measurement was performed,
replace the sections below with: N/A - no measurement performed
-->

- Contract path and ID:
- Baseline commit:
- Candidate commit:
- Preset, compiler, and architecture:
- Dataset and cache state:
- Warm-up and repetitions:

### Google Benchmark

| Benchmark | Baseline | Candidate | Delta | Verdict |
|---|---:|---:|---:|---|
| | | | | |

### LLVM source coverage

- Contract path and ID:
- Baseline commit:
- Candidate commit:
- Preset, compiler, and architecture:
- Source scope and dataset checksum:
- Line, function, and region coverage:
- Baseline and candidate delta:
- Comparison artifact and CI run:
- Verdict:

### AMDuProf profiling

- AMDuProf version:
- CPU model:
- Profile configuration/events and duration:
- Baseline/candidate session paths:
- Supporting finding:

### Secondary metrics

- Latency, memory, allocations, or other relevant metrics:
- Regression checks:

## CI and release impact

- [ ] No release or packaging impact
- [ ] Release artifact changed
- [ ] WinGet manifest/version affected
- [ ] Version bump is intentional and all version sources agree

<!-- Describe required CI, release, migration, or rollout steps. -->

## Screenshots

<!-- Include screenshots for UI changes; write N/A for non-visual changes. -->

## Checklist

- [ ] Changes follow module boundaries and separation of concerns.
- [ ] Generated files under `build/` and `dist/` were not committed.
- [ ] Coverage, sanitizer, profiling, and benchmark output directories contain reports only, not binaries.
- [ ] No unrelated working-tree changes were staged.
- [ ] The PR contains small Conventional Commit history.
- [ ] Merge conflicts, if any, are left for the repository owner.
