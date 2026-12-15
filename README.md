<div style="display:flex;flex-direction:column">
	<div style="display:flex;flex-direction:row;justify-content:center;">
		<div style="display:flex;flex-direction:column;align-items:center;">
			<img src="./assets/images/logo.svg" style="width:10em">
			<p style="font-size:2em">Reach</p>
		</div>
	</div>
</div>


---

Reach is a Windows C++23 application. Its CI uploads test, sanitizer, and LLVM source-coverage reports to a configured Google Drive folder through the **Reach CI Artifact Uploader**.

The x64 coverage report can be reproduced locally with:

```powershell
cmake --preset reach-coverage-x64
cmake --build --preset reach-coverage-x64 --target coverage-test-report
```

The same-job baseline comparison that CI enforces can be reproduced with a baseline worktree outside the repository:

```powershell
$baseline = "C:\path\to\reach-coverage-baseline"
git worktree add $baseline 8fb6b5af3a994350dec9b54729f8110d37ebe4d1
cmake --preset reach-coverage-x64 -S $baseline -B "$baseline/build/reach-coverage-x64"
cmake --build "$baseline/build/reach-coverage-x64" --target coverage-test-report
python lint/compare_coverage_reports.py --contract specs/v1/contracts/coverage-foundation.json --baseline-report "$baseline/dist/reach-coverage-x64/coverage/coverage-report.json" --candidate-report dist/reach-coverage-x64/coverage/coverage-report.json --output dist/reach-coverage-x64/coverage/coverage-comparison.json --schema specs/v1/coverage-comparison.schema.json
```

Coverage measurement is x64-only in v1: `reach-coverage-x86` is not a preset accepted by the measurement contract.

The measurement contract is `specs/v1/contracts/coverage-foundation.json`. The generated report is written to `dist/reach-coverage-x64/coverage/`, and the comparison result to `dist/reach-coverage-x64/coverage/coverage-comparison.json`. See the [privacy policy](PRIVACY.md) for information about Google Drive access and uploaded CI reports.
