# Releasing Reach

English | [Bahasa Indonesia](RELEASE.id.md)

This document is the runbook for publishing a Reach release. It describes the whole path from a merged change to a package that a user can install with `winget`.

The rule that governs everything below: **a release is a tag on a commit that already passed every gate.** Nothing is published from a working tree.

## Preconditions

A release may only be published when all of the following hold:

| Precondition | Checked by |
|---|---|
| Every CI gate passed on the release commit | The `C++ Build & Test` workflow, triggered by the tag push |
| The coverage and benchmark minimums passed | The `coverage-test` and `benchmark-test` jobs, which measure the baseline and the candidate in the same job and on the same runner |
| The release artifacts and their checksums are verified | The `build-release` job of the release workflow, which installs the application and runs the integration smoke test against the installed tree |
| The project, CMake, vcpkg, Inno Setup, and WinGet versions agree | `python lint/check_version.py --root .` |
| The publish comes from an authorized tag, not from a dirty tree | The release workflow resolves the tag, checks it out, and verifies that the tag still points at the commit CI measured |

The gate definitions live in [docs/CI.md](CI.md). The version check is described in [BUILD.md](../BUILD.md).

## 1. Prepare the release

Work on a branch, and change the version in exactly four places:

| File | Field |
|---|---|
| `CMakeLists.txt` | `project(Reach VERSION <version>)` |
| `vcpkg.json` | `"version"` |
| `packaging/winget/Reach.iss` | `#define MyAppVersion "<version>"` |
| `packaging/winget/templates/zuudevs.Reach.yaml` | `PackageVersion` |

The `InstallerUrl` in `packaging/winget/templates/zuudevs.Reach.installer.yaml` embeds the same version, because the Windows Package Manager policies ask for a version-specific download URL. The version check fails when any of them disagree:

```powershell
python lint/check_version.py --root .
```

Then write the release notes in [CHANGELOG.md](../CHANGELOG.md). The release workflow takes the notes for the GitHub Release from the `## [<version>]` section of that file, so the changelog is the single source of truth.

Finally, run the local gates:

```powershell
cmake --build --preset reach-debug-x64 --target lint
cmake --build --preset reach-debug-x64 --target format_check
cmake --build --preset reach-debug-x64 --target unit-test-report
cmake --build --preset reach-release-x64 --target integration-test-report
```

Open a pull request, get it reviewed, and merge it. The version bump is deliberately the **last** change before the tag, so the tag and the version cannot drift apart.

## 2. Tag

Tag the merge commit of the release pull request:

```powershell
git tag -a v1.0.0 -m "Reach 1.0.0"
git push origin v1.0.0
```

The tag must be an **annotated** tag on the merge commit, and the version in the tag must match the project version. The release workflow verifies both.

> The tag is the authorization to publish. Do not move or delete a published tag: the Windows Package Manager resolves the installer URL against it, and a moved tag breaks the checksum of every installed copy.

## 3. What CI does

Pushing the tag triggers two workflows.

### `C++ Build & Test`

The tag push runs the full gate suite: `format`, `lint`, `tidy`, `unit-test`, `integration-test`, `sanitizer-test`, `coverage-test`, `benchmark-test`, and `build`. The release is only allowed to continue when every one of them is green.

### `Release Reach`

The release workflow ([.github/workflows/release.yml](../.github/workflows/release.yml)) waits for the CI workflow to finish, and only continues when:

- the CI run concluded with `success`;
- the run was triggered by a push, not by a pull request;
- the run's branch is a tag of the form `v<version>`;
- the tag still resolves to the exact commit the CI run measured.

The last check matters: if the tag was moved after CI ran, the release is refused instead of publishing a commit that was never measured.

The workflow has two jobs. `resolve-release` decides whether the run may publish and which tag it publishes. It reads the tag from the run's head branch and cross-checks it against the tags the repository API reports, so the release does not depend on a single field of the trigger payload. `build-release` does the work, and only runs when `resolve-release` marked the run as eligible.

The product is built from the tag, and the release tooling comes from the default branch. A tag is a snapshot of the product, not of the process that publishes it, so the tooling that renders and checks the manifests is always the reviewed version on the default branch.

## 4. Published artifacts

The release publishes the following assets on the GitHub Release page:

| Asset | Contents |
|---|---|
| `Reach-<version>-x64-setup.exe` | The Inno Setup installer. Installs per user, creates a Start Menu shortcut, and registers an uninstaller. |
| `Reach-<version>-x64-portable.zip` | The same application without an installer: a `bin` folder and an `assets` folder. Unpack it and run `bin\reach.exe`. |
| `SHA256SUMS.txt` | The SHA-256 of every other asset, in the `sha256sum` format. Download every asset into one folder to check them all with `sha256sum -c SHA256SUMS.txt`. |
| `zuudevs.Reach.yaml` | The Windows Package Manager version file. |
| `zuudevs.Reach.locale.en-US.yaml` | The Windows Package Manager locale file. |
| `zuudevs.Reach.installer.yaml` | The Windows Package Manager installer file, with the real installer checksum. |

The installer is built from the **installed** tree, so the shipped payload is exactly the tree that the integration smoke test validated: the executable, the SDL3 runtime DLLs, and the shipped fonts and images.

Reach loads its fonts and images relative to the current working directory, so it must be started from the `bin` folder. The installer takes care of this by giving the Start Menu shortcut a working directory of `<install>\bin`; for the portable archive, run `bin\reach.exe` from that folder.

## 5. Verify the release

After the release is published, verify the download against the published checksum:

```powershell
winget hash .\Reach-1.0.0-x64-setup.exe
```

The value must equal the one in `SHA256SUMS.txt`. Install it on a clean machine, confirm that the Start Menu shortcut starts the application with its icons and fonts intact, and confirm that `winget uninstall` removes it.

## 6. Submit the package to Windows Package Manager

The Windows Package Manager submission is manual. The release workflow renders the manifest and attaches it to the release, so nothing has to be hand-edited.

1. Download the three manifest files from the release and keep their names. Put them in one folder so that `winget validate --manifest <folder>` can read the whole set.
2. Validate them with the Windows Package Manager client:

   ```powershell
   winget validate --manifest .\winget
   ```

3. Test the install:

   ```powershell
   winget settings --enable LocalManifestFiles
   winget install --manifest .\winget
   ```

4. Open a pull request against [microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs). The pull request must contain **only** the manifest files for this one version, placed under `manifests/z/zuudevs/Reach/<version>/`.
5. Fill in the pull request template. The installer is not signed, so the description must say so explicitly.
6. Sign the Microsoft Contributor License Agreement when the CLA bot asks for it. A passing validation run does not clear the CLA requirement.

The package identifier is `zuudevs.Reach`, so it is installed with:

```powershell
winget install zuudevs.Reach
```

> `winget-pkgs` accepts one package version per pull request and no non-manifest files. Spelling fixes, tooling changes, and documentation changes in that repository belong in a separate pull request.

## Unsigned installers

The installer is **not code-signed**, because the project does not have a code-signing certificate. The consequences are:

- Windows SmartScreen shows an "unrecognised publisher" warning when the installer is started for the first time. Choosing "More info" → "Run anyway" installs it.
- Some antivirus software treats a freshly downloaded unsigned installer with suspicion.
- The Windows Package Manager submission is accepted, but the pull request must disclose that the software is not signed.

Everything else is unaffected: the published checksum verifies the download, and the installer is byte-identical to the one the Windows Package Manager installs.

### Adding code signing later

Signing is a release-time concern and does not need a change to the application. When a certificate is available:

1. Store the certificate as a repository secret, never in the repository.
2. Add a signing step to the `build-release` job of the release workflow ([.github/workflows/release.yml](../.github/workflows/release.yml)), after the installer is compiled and before the checksums are computed.
3. Publish the signature alongside the checksum file, so users can verify both the file and the signer.
4. Remove the "software is not signed" note from the Windows Package Manager pull request template.

## Troubleshooting

| Symptom | Fix |
|---|---|
| The release workflow does not start | The tag push did not trigger the CI workflow, or the CI run failed. Check the tag exists on the remote: `git ls-remote --tags origin`. The `resolve-release` job logs why a run was not eligible. |
| The release workflow run says "Unknown event" and "Startup failure" | GitHub could not parse the `workflow_run` trigger. The trigger matches workflow names as glob patterns, so a `+` in a workflow name has to be escaped as `\+` in `.github/workflows/release.yml`. The trigger uses single quotes, because a backslash starts an escape sequence inside a YAML double-quoted string. |
| The release workflow refuses to publish | The tag no longer points at the commit CI measured, or the CI run was not green. Delete and re-create the tag only if it was never published. |
| `winget validate` reports a checksum mismatch | The manifest was rendered before the installer was rebuilt. Re-render it from the published assets. |
| `winget validate` reports "The schema header URL does not match the expected pattern" | The client is older than manifest schema 1.28.0 and compares the schema header against the schema it knows. The header follows the convention of the community repository, and a current client validates the manifests without a warning. The release workflow allows exactly this one warning and fails on every other one. |
| `winget validate` reports an unknown `ProductCode` | The `AppId` in `packaging/winget/Reach.iss` names the Add or Remove Programs entry, and Inno Setup appends `_is1` to it. The `ProductCode` in the installer manifest must be that full key name, `zuudevs_Reach_is1`. |
| The installed application shows no icons or text | It was started from a folder other than `bin`. Reach resolves `../assets/...` relative to the current working directory. |
| The installed application cannot be uninstalled with `winget uninstall` | The package was not installed through WinGet. Uninstall it from Windows Settings instead. |
