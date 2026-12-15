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

Coverage measurement is x64-only in v1: `reach-coverage-x86` is not a preset accepted by the measurement contract.

The measurement contract is `specs/v1/contracts/coverage-foundation.json`. The generated report is written to `dist/reach-coverage-x64/coverage/`. See the [privacy policy](PRIVACY.md) for information about Google Drive access and uploaded CI reports.
