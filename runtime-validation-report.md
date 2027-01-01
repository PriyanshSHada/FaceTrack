# Runtime Validation Report

**Generated**: 2027-01-01T15:32:21+05:30

**Target**: `/home/priyansh/project/Projects/FaceTrack`

## Summary

| Step | Status | Exit Code | Details |
|---|---|---:|---|
| Linux desktop startup | PASS | 0 | Installed `facetrack-desktop` 2.0.0 launched with a fresh profile; packaged backend health returned HTTP 200. |
| Packaged backend smoke | PASS | 0 | Packaged backend returned HTTP 200 at `/health`; uploading a no-face image returned HTTP 400 with a clear validation message. |
| Python tests | PASS | 0 | 6 maintained offline unit tests passed. |
| Browser E2E | PASS | 0 | 3 Playwright tests passed: offline workspace/navigation, batch failure recovery, and cancellation. API calls are mocked in these UI tests. |
| Lint | PASS | 0 | `npm run lint` |
| Frontend production build | PASS | 0 | `npm run build` |

**Overall**: NEEDS_SIGNOFF — Linux is installed and smoke-tested, but Windows packaging/runtime and a real-media face-search flow have not been validated.

## Environment and Validation Stack

- **Docker**: UNAVAILABLE (`docker info` did not succeed). The desktop application uses its local SQLite database and does not require Docker at runtime.
- **Node.js**: AVAILABLE, v22.22.1.
- **Playwright**: AVAILABLE, v1.66.1; Chromium browser tests ran successfully.
- **Infrastructure tier**: Embedded SQLite. No container-backed integration suite was run.
- **Browser tier**: Playwright, primary; all 3 E2E tests passed.
- **System browser dependencies**: A prior `npx playwright install --with-deps chromium` attempt could not complete its OS-package step because sudo could not prompt in that command context. Chromium was installed without that step and the current browser suite passed.

## Test Evidence

Canonical command: `cd frontend && npm test` — **exit code 0**.

- Python unit tests: 6 passed, 0 failed.
- Playwright E2E tests: 3 passed, 0 failed.
- Lint: `cd frontend && npm run lint` — exit code 0.
- Build: `cd frontend && npm run build` — exit code 0.
- Packaged backend smoke: `/health` returned `{"status":"ok"}`; a reference image without a detected face returned HTTP 400 rather than an internal error.

Test files:

- [workspace.spec.js](./frontend/e2e/workspace.spec.js)
- [batch-search.spec.js](./frontend/e2e/batch-search.spec.js)
- [batch-cancel.spec.js](./frontend/e2e/batch-cancel.spec.js)
- [test_case_csv_export.py](./tests/test_case_csv_export.py)
- [test_local_storage.py](./tests/test_local_storage.py)

The Playwright tests mock the API; they verify the desktop UI and batch state transitions, not real face detection or matching against footage.

## Linux Release Artifacts

- [Debian installer](./frontend/release/FaceTrack-2.0.0-linux-amd64.deb) — 573,645,332 bytes; installed package status is `install ok installed`, version 2.0.0.
- [AppImage](./frontend/release/FaceTrack-2.0.0-linux-x86_64.AppImage) — 599,278,009 bytes.

## Remaining Release Gaps

| Severity | Gap | Impact |
|---|---|---|
| High | Windows NSIS installer has not been built or tested on Windows. | Windows release readiness is unverified; a Windows build host and smoke test are still required. |
| Medium | No automated real-media face-search test was run. | Model loading and invalid-reference handling were smoke-tested, but recognition accuracy and full video processing were not verified with representative footage. |
| Low | Full dependency audit reports 6 moderate findings in development/build dependencies; production-only audit previously reported 0 vulnerabilities. | Review build-tool advisories before publishing a release. |

## Verdict

The Linux offline desktop package is installed and passes startup, backend health, invalid-reference handling, frontend build, lint, unit, and UI E2E checks. Do not describe the Windows/Linux release as fully verified until the Windows installer and a representative real-media workflow are tested.
