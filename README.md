# FaceTrack

FaceTrack is an offline desktop application for searching video footage against reference face images, reviewing matches, building case timelines, and exporting signed reports.

The desktop app runs on one computer with local storage and CPU-based analysis. A hosted, multi-user cloud version is not currently available.

## What you can do

- Start a search from the dashboard and follow a guided video and reference-image workflow.
- Search a batch of videos within a case, review matches, and confirm or reject results.
- Browse cases, videos, and timelines; export case matches as CSV and reports as signed or redacted PDFs.
- Review local audit events and use keyboard shortcuts to move around the workspace.

The dashboard shows totals for cases and videos, plus processing and completed counts for the **latest eight videos**. Face matches are candidates for human review, not confirmed identities.

The face engine uses the detection and recognition models from `buffalo_l`. Search evaluates all detected faces and reference images in each processed frame, keeps the strongest match, and groups similar nearby appearances for review.

## Desktop installers

Installers are built separately on Windows and Linux. The installer bundles the GUI, Python backend, SQLite storage, local video worker, and the InsightFace model files, so an installed copy does not need Docker, PostgreSQL, Redis, or an internet connection.

The build computer needs Node.js 22+, Python 3.12+, the Python dependencies, and licensed `buffalo_l` model files. The model files must already be present in `~/.insightface/models/buffalo_l` (or `%USERPROFILE%\.insightface\models\buffalo_l`), or be supplied through `FACETRACK_MODEL_DIR`.

### Download

Download the latest installers from [GitHub Releases](https://github.com/PriyanshSHada/FaceTrack/releases/latest):

- Windows x64: `FaceTrack-2.0.1-win-x64.exe`
- Debian/Ubuntu x64: `FaceTrack-2.0.1-linux-amd64.deb`
- Linux x64 AppImage: `FaceTrack-2.0.1-linux-x86_64.AppImage`

The installers are built and attached to a GitHub release by the cross-platform release workflow. Windows and Linux installers must be installed on their matching operating systems.

### Build on Windows

In PowerShell, from the repository root:

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
cd frontend
npm ci
npm run package:win
```

The NSIS installer is written to `frontend/release/`.

### Build on Linux

From the repository root:

```bash
python3.12 -m venv venv
source venv/bin/activate
python -m pip install -r backend/requirements.txt
cd frontend
npm ci
npm run package:linux
```

This produces an AppImage and a Debian package in `frontend/release/`. Build on each target OS; the Windows and Linux backend executables are platform-specific.

Installers are generated as GitHub release assets rather than committed to the source repository. The Linux build has been checked with a real reference photo and a short video generated from the same photo: upload, search, match retrieval, and thumbnail display passed. This smoke test does not measure recognition accuracy on representative footage.

If the model files are stored somewhere else, set `FACETRACK_MODEL_DIR` to the directory containing the `buffalo_l` ONNX files before running the packaging command. Ensure the model license permits redistribution with the installer.

### Offline installation

Copy the generated installer to the target computer and install normally. No sign-in or internet access is required. The app creates a local SQLite database on first launch and stores its database, uploaded videos, reference images, match thumbnails, and audit secret in the operating system's FaceTrack application-data directory. Existing PostgreSQL data is not migrated. Back up that directory if you need to retain your local work.

Actions that record an actor are attributed to **Local user** in the audit log; automatic processing actions remain attributed to **system**. There is no account or username prompt.

## Development

Use Python 3.12+, install `backend/requirements.txt`, install the frontend packages with `npm ci`, and make the licensed model files available in the InsightFace cache. Then run from the repository root:

```bash
python run_all.py
```

The development UI is at `http://localhost:5173`; the local API is at `http://localhost:8000`. The backend creates its SQLite database and data directories on first run. Set `FACETRACK_DATA_DIR` to change the data location.

### Tests

With the Python environment activated and frontend dependencies installed, run from `frontend/`:

```bash
npm test
```

This runs the isolated SQLite/CSV and worker tests and desktop workflow browser tests. The worker match test uses a generated video and requires OpenCV and NumPy; it is skipped if those dependencies are unavailable. The browser tests mock API responses; they do not validate recognition accuracy or a full real-media search. Install Playwright's Chromium once with `npx playwright install chromium` if it is not already available. You can also run `npm run lint` and `npm run build` to check the frontend.

If a reference photo is rejected, try a clear, well-lit image with a visible face. For an installed app, restart FaceTrack after an update so it loads the new engine; check `backend.log` in the app-data directory if a search or model fails to start.

## Features

- Home dashboard with recent cases, recent video activity, and a workspace overview
- Batch search multiple local video files using one case and shared reference photos; failed items are recorded and later videos continue, while cancellation skips the unstarted queue
- Keyboard shortcuts: `Ctrl+O` adds videos, `Ctrl+Shift+F` opens Face Search, and `Ctrl+1`–`Ctrl+7` switch pages
- Excel-compatible case match exports in CSV format
- Face search and match review with reference images
- Case management, timelines, and video review
- Append-only local audit log
- HMAC-signed forensic PDF reports and redacted report export
- CPU-based InsightFace inference
- Keyboard-accessible file selection, visible focus indicators, and reduced-motion support
