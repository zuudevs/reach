# Reach CI Artifact Uploader Privacy Policy

_Last updated: December 15, 2026_

The **Reach CI Artifact Uploader** uploads CI test reports, sanitizer reports, source-coverage reports, and benchmark reports from GitHub Actions to the Google Drive folder configured by the Reach repository owner.

## Google Drive data

The uploader uses the Google Drive `drive.file` permission. It can access only the configured destination folder and files or folders created by this uploader. The uploaded data consists of the CI reports selected by the repository's GitHub Actions workflow.

The source-coverage upload contains JSON and LCOV coverage summaries, JUnit test results, LLVM raw profiles, and the baseline-versus-candidate comparison result. Raw profiles can contain absolute build-machine paths and source or function identifiers; they do not contain repository secrets.

The benchmark upload contains the raw Google Benchmark output, the schema-validated benchmark report, and the baseline-versus-candidate comparison result. Every benchmark report embeds the host telemetry of the build machine. The telemetry records the operating-system name and version, the CPU model and logical core count, the machine architecture, the operating-system account name, and the Git commit author name configured on the build machine (`git config user.name`). The account name and the Git author name are identifying information; they are uploaded to the configured Google Drive folder together with the benchmark numbers so a recorded measurement can be traced back to the machine and account that produced it. The telemetry does not contain repository secrets, source code, file paths outside the build directory, or the contents of the operating-system account profile.

The OAuth refresh credential is stored only as an encrypted GitHub Actions repository secret. The workflow does not write it to logs, artifacts, source files, or the Google Drive destination.

## Storage and sharing

The configured Google Drive account controls storage, sharing, retention, and deletion of uploaded reports. The uploader does not sell, rent, or share uploaded reports with third parties.

## Contact

Questions about this policy or uploaded CI reports can be raised through the public issue tracker for the Reach repository.
