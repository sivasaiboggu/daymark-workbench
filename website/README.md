# Daymark field guide
A dependency-free, original public product page for Daymark Workbench. Serve **dist/**, not this repository or the private app code. No analytics, remote fonts, model or live workspace access. The two in-browser examples are deterministic illustrations, not a hosted app.

## Test
From this directory: `node --test tests/site.test.cjs`.

## Release handoff
Edit `dist/release.js` only after verifying the public installer, its Windows provenance and direct downloads without GitHub login. `windows` accepts `downloads/Daymark-Setup.exe` on the same HTTPS site or the verified GitHub release asset under the named Daymark repository on sivasaiboggu. Set `installerNote` to the verified platform/signing note. Keep `repositoryPublic: false` unless the workbench repository has actually been made public. In the default state both EXE buttons stay disabled with an explanation, and the GitHub link warns that private repository access is required. No installer runs on click. Public hosting should return application/octet-stream and Content-Disposition: attachment for EXE downloads. Asset URLs are never discovered from an untrusted query string.
