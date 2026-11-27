# AE Z-Image Studio Setup

A small setup wizard (Rust + Tauri 2, about 4 MB). It carries only the wizard and downloads everything else:
- the original repository: `git clone` from alexturkey/z-image-turbo-pascal-4gb
- the models: through the original `scripts/setup.py`
- the AE engine and the Studio package: from this app's GitHub release, checked against the sha256 in `release.json`

## Make a release

```powershell
.\make-release.ps1 -Repo https://github.com/<user>/<repo> -Version 1.0.0
```

The script writes these files to `dist\`:
- `ae-studio.zip`, `engine-sm120.zip` and `engine-turing-ada.zip`: upload them to the GitHub release `v<Version>`.
- `AE Z-Image Studio Setup.exe`: it carries the new `release.json` built in.

Needs Rust, Node.js and the `studio\desktop\node_modules` folder (`npm install` in `studio\desktop`).

## Test before publishing

```powershell
.\make-release.ps1 -Local
$env:AE_RELEASE_JSON = "$PWD\dist\release.local.json"; & ".\dist\AE Z-Image Studio Setup.exe"
```

With `-Local`, the release files get `file:///` addresses. Install into an empty test folder. To test the update path, run it again on the same folder.

## Engine choice

| Card | Engine | Status |
|---|---|---|
| Pascal (compute 6.1), 4 GB | the original engine, through `setup.py` | measured upstream on GTX 1050 Ti 4 GB |
| RTX 50 (compute 12.x) | `engine-sm120` | measured on RTX 5060 Laptop 8 GB |
| GTX 16 / RTX 20 / 30 / 40 (compute 7.5–8.9) | `engine-turing-ada` | not tested on those cards |
