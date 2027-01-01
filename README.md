# FaceTrack

FaceTrack is an offline desktop application for searching video footage against reference face images, reviewing matches, building case timelines, and exporting signed reports.

## Desktop installers

Installers are built separately on Windows and Linux. The installer bundles the GUI, Python backend, SQLite storage, local video worker, and the InsightFace model files, so an installed copy does not need Docker, PostgreSQL, Redis, or an internet connection.

The build computer needs Node.js 22+, Python 3.12+, the Python dependencies, and licensed `buffalo_l` model files. The model files must already be present in `~/.insightface/models/buffalo_l` (or `%USERPROFILE%\.insightface\models\buffalo_l`), or be supplied through `FACETRACK_MODEL_DIR`.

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

If the model files are stored somewhere else, set `FACETRACK_MODEL_DIR` to the directory containing the `buffalo_l` ONNX files before running the packaging command. Ensure the model license permits redistribution with the installer.

### Offline installation

Copy the generated installer to the target computer and install normally. No sign-in or internet access is required. The app creates a fresh local SQLite database on first launch and stores its database, uploaded videos, reference images, reports, and audit secret in the operating system's FaceTrack application-data directory. Existing PostgreSQL data is not migrated.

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

This runs the isolated SQLite/CSV unit tests and desktop workflow browser tests. Install Playwright's Chromium once with `npx playwright install chromium` if it is not already available.

## Features

- Home dashboard with recent cases, PC video activity, and processing status
- Batch search multiple local video files using one case and shared reference photos; failed items are recorded and later videos continue, while cancellation skips the unstarted queue
- Keyboard shortcuts: `Ctrl+O` adds videos, `Ctrl+Shift+F` opens Face Search, and `Ctrl+1`–`Ctrl+7` switch pages
- Excel-compatible case match exports in CSV format
- Face search and match review with reference images
- Case management, timelines, and video review
- Append-only local audit log
- HMAC-signed forensic PDF reports and redacted report export
- CPU-based InsightFace inference
