# Continuous integration

English | [Bahasa Indonesia](CI.id.md)

Reach runs every push and pull request against `main` through the workflow in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml). Each job is a separate gate: a red job blocks the merge, so the jobs are kept independent on purpose.

## Job overview

| Job | What it does | Fails when |
|---|---|---|
| `format` | Runs `clang-format --dry-run --Werror` over every `.cpp` and `.hpp` in `app/` and `tests/` | A file is not formatted |
| `lint` | Runs the Python repository checks: version consistency, structure boundaries, schema and contract validation, documentation links, artifact policy | A version, structure, schema, contract, link, or artifact rule is violated |
| `tidy` | Runs `clang-tidy` through the `tidy` CMake target on `reach-debug-x64` | The static-analysis backlog grows |
| `unit-test` | Builds and runs the unit-test suite on four presets (`reach-debug-x86`, `reach-debug-x64`, `reach-release-x86`, `reach-release-x64`) | Any unit test fails |
| `integration-test` | Installs the application into `dist/<preset>` and runs the smoke test that validates the executable, the runtime DLLs, and the shipped assets | The installed tree is invalid |
| `sanitizer-test` | Runs the whole suite on `reach-sanitize-x64` with AddressSanitizer and UndefinedBehaviorSanitizer | A sanitizer finding appears |
| `coverage-test` | Measures baseline and candidate coverage in the same job and compares them | The candidate regresses beyond the contract tolerance |
| `benchmark-test` | Measures the baseline and the candidate in the same job and compares them | The benchmark report is missing or malformed, or the candidate regresses beyond the contract thresholds |
| `upload-artifacts-to-gdrive` | Uploads the test, sanitizer, coverage, and benchmark reports to Google Drive | The upload fails |
| `build` | Compiles six presets (`debug`, `relwithdebinfo`, `release` × `x86`, `x64`) | Any preset fails to compile |

The `upload-artifacts-to-gdrive` job runs after the five test jobs and is skipped with a warning when the Google Drive secrets are not configured.

## The repository lint checks

The `lint` job runs these scripts from `lint/`:

| Command | Checks |
|---|---|
| `python lint/check_version.py --root .` | The CMake project version and `vcpkg.json` agree |
| `python lint/check_structure.py --root .` | Ownership boundaries hold and no generated artifact or binary is tracked |
| `python lint/validate_artifacts.py --schema specs/v1/test.schema.json` | The test report matches the v1 test-report schema |
| `python lint/validate_test_contract.py --contract specs/v1/contracts/test-foundation.json` | The test contract is valid |
| `python lint/validate_artifacts.py --schema specs/v1/coverage.schema.json` | The coverage report matches the v1 coverage-report schema |
| `python lint/validate_coverage_contract.py --contract specs/v1/contracts/coverage-foundation.json` | The coverage contract is valid |
| `python lint/validate_artifacts.py --schema specs/v1/coverage-comparison.schema.json` | The coverage comparison result matches the v1 comparison schema |
| `python lint/validate_artifacts.py --schema specs/v1/benchmark.schema.json` | The benchmark report matches the v1 benchmark-report schema |
| `python lint/validate_artifacts.py --schema specs/v1/benchmark-comparison.schema.json` | The benchmark comparison result matches the v1 comparison schema |
| `python lint/validate_artifacts.py --schema specs/v1/host-telemetry.schema.json` | The host telemetry matches the v1 telemetry schema |
| `python lint/validate_benchmark_contract.py --contract specs/v1/contracts/container-layout.json` | The benchmark measurement contract is valid |
| `python lint/check_links.py --root .` | Every relative link in the tracked Markdown documentation points at a file that exists |
| `python lint/check_artifacts.py --root .` | Output directories contain only the files the artifact policy allows |

The same aggregate checks are available locally through the `lint` CMake target; see [BUILD.md](../BUILD.md).

## The coverage gate

The coverage job is a **regression gate**, not a target to raise. It measures two trees in the same job and on the same runner:

- the **baseline**, the commit recorded in `comparison.baseline_ref` of the measurement contract, checked out into `baseline/`;
- the **candidate**, the commit under test.

The workflow reads the baseline reference from the contract instead of hardcoding it, and fails when that commit is not already contained in `main`, so the recorded baseline can only be an ancestor of the change being tested. Both trees are checked out with `core.autocrlf=true`, which keeps the dataset checksum stable across machines, and both use the `reach-coverage-x64` preset with Clang 23.1.x and the same source scope, then:

```bash
python lint/compare_coverage_reports.py \
  --contract specs/v1/contracts/coverage-foundation.json \
  --baseline-report baseline/dist/reach-coverage-x64/coverage/coverage-report.json \
  --candidate-report dist/reach-coverage-x64/coverage/coverage-report.json \
  --output dist/reach-coverage-x64/coverage/coverage-comparison.json \
  --schema specs/v1/coverage-comparison.schema.json
```

The contract in [`specs/v1/contracts/coverage-foundation.json`](../specs/v1/contracts/coverage-foundation.json) defines what the gate accepts:

| Rule | Value |
|---|---|
| Metric | Line coverage, in percent |
| Tolerance | 0.01 percentage points |
| Absolute minimum | line 8.864932%, function 11.854407%, region 9.434444% |
| Recorded baseline | line 8.874932%, function 11.864407%, region 9.444444% |
| Secondary limits | Function and region coverage must not decrease by more than the tolerance, all unit tests must pass, no binary may appear in the coverage output directory |

The comparison result records both sides of the measurement: the recorded and re-measured baseline metrics, the candidate metrics, the preset, architecture, and compiler of each report, the deltas against the recorded and the re-measured baseline, and one entry per check with the reason for every failure.

Re-recording the baseline requires an explicit contract update that changes the baseline commit, checksum, metrics, and minimums together.

To reproduce the gate locally, follow the coverage section in [BUILD.md](../BUILD.md).

> Coverage measurement is x64-only in v1: `reach-coverage-x86` is not a preset accepted by the measurement contract.

## The benchmark gate

The benchmark job measures the **container layout** of the application widget tree. The application re-lays out the whole root container on every recording-timer tick and on every window resize, so the container arithmetic sits on the interactive path.

The job runs in `enforced` mode: it measures the candidate **and** re-measures the recorded baseline in the same job and on the same runner, then compares them. A candidate that is measurably slower fails the job.

The measurement uses the `reach-benchmark-x64` preset, a Release x64 build with `REACH_BUILD_BENCHMARKS=ON`. The benchmark executables and the shipped application are compiled by the same CMake module, `cmake/modules/HandleReleaseFlags.cmake`, so both use identical optimization, architecture, and linker flags. The benchmark compiles the production headers under `app/include` and the production sources under `app/src` that determine the widget tree, and it measures with Google Benchmark:

| Rule | Value |
|---|---|
| Metric | `real_time`, in nanoseconds, lower is better |
| Benchmarks | `BM_ContainerLayout/threads:1`, `BM_ContainerMeasure/threads:1` |
| Protocol | At least 0.5 seconds of warm-up, at least 10 measured repetitions of at least 0.5 seconds each |
| Parallelism | Single-threaded; the report records `threads: 1` |
| Dataset | SHA-256 over the repository-relative path and the bytes of every scoped source file |
| Anchor | The baseline that is re-measured in the same job and on the same runner |
| Relative tolerance | 2 percent |
| Noise band | 2 × CV, expressed as the larger of the candidate and the same-job baseline standard deviation |
| Failure rule | A regression fails only when it exceeds **both** the relative tolerance and the noise band |
| Inconclusive | A delta inside either threshold is inconclusive, not a failure |

The contract in [`specs/v1/contracts/container-layout.json`](../specs/v1/contracts/container-layout.json) defines what the gate accepts. `baseline.commit` pins the merge commit that established the baseline, and the contract records the dataset checksum and the measured baseline metrics of that commit. CI reads `comparison.baseline_ref` from the contract instead of hard-coding the commit in the workflow, verifies that the commit is already contained in `main`, and checks it out next to the candidate. The re-measured baseline must reproduce the recorded dataset checksum, so a changed baseline tree fails the job instead of silently moving the goalposts.

The candidate is compared against the baseline that was re-measured in the same job and on the same runner, so the delta reflects the code change and not the machine. The recorded metrics belong to the machine that produced them, so the drift between the re-measured baseline and the recorded metrics is reported in the comparison result as `baseline_drift` instead of failing the gate. Review that drift when the baseline is re-recorded.

Every benchmark report embeds the host telemetry of the build machine. See the [privacy policy](../PRIVACY.md) for exactly which fields are recorded and how they are handled.

To run the measurement locally, follow the benchmark section in [BUILD.md](../BUILD.md).

## Artifact upload to Google Drive

The `upload-artifacts-to-gdrive` job downloads the artifacts produced by the test jobs and runs:

```bash
python scripts/artifact-to-gdrive.py --source "$RUNNER_TEMP/reach-artifacts" --run-folder "run-<run_number>-attempt-<run_attempt>-<short_sha>"
```

Configuration:

| Setting | Where |
|---|---|
| OAuth service credentials | Repository secret `GDRIVE_SERVICE_CREDENTIALS` |
| Destination folder | Repository secret `GDRIVE_FOLDER_ID` |
| Permission scope | `drive.file` — the uploader can only reach the configured folder and the files it creates itself |
| Uploaded data | Test reports, sanitizer reports, coverage summaries, JUnit XML, raw LLVM profiles, benchmark reports with host telemetry, and the baseline-versus-candidate comparison result |

When the secrets are missing, the job logs a warning and skips the upload instead of failing the pipeline.

What is uploaded, and where it is stored, is described in the [privacy policy](../PRIVACY.md).

## Output policy

Generated reports never mix with binaries:

| Directory | Contents |
|---|---|
| `dist/<preset>/test-results/` | Test report JSON and JUnit XML |
| `dist/<preset>/coverage/` | Coverage report JSON, LCOV data, JUnit XML, raw `.profraw` files, comparison JSON |
| `dist/<preset>/sanitizer/` | Sanitizer report JSON, JUnit XML, and the CTest log |
| `dist/<preset>/benchmark/` | Raw Google Benchmark output, benchmark report JSON, comparison JSON |

`lint/check_artifacts.py` fails the build when an `.exe`, `.dll`, or `.pdb` appears in one of those directories, so a stale binary can never be mistaken for a current result.

## Not covered yet

- Release publishing. WinGet metadata and release automation are not part of the workflow; publishing is only allowed after every gate above passes.
- x86 coverage. The measurement contract is x64-only for now.
- Benchmark topics other than container layout. The contract covers one topic; a new topic needs its own contract, its own benchmark executable, and its own recorded baseline.
