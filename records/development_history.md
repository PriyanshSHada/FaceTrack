# FaceTrack — Project Setup & Development History

Ye document is project ki poori history, files ki responsibilities, aur important bug fixes record karta hai.
Isse future me debugging aur naye features banana aasaan hoga.

---

## [2027-01-01] Offline Windows/Linux Desktop Installers

- Added an Electron desktop shell and Windows NSIS / Linux AppImage and Debian package targets.
- Removed the first-run investigator-name prompt and account-like header. User actions are labeled `Local user`.
- Replaced PostgreSQL/pgvector with a fresh per-user SQLite database. Embeddings are stored as JSON and compared by the existing Python cosine-similarity code.
- Replaced Redis/Celery with an in-process single-worker queue and local WebSocket event broadcaster.
- Added a PyInstaller packaging step that stages the locally available, licensed `buffalo_l` model files into the installer.
- Video uploads, reference images, matches, reports, SQLite data, and the HMAC secret now live in the OS application-data directory.
- Existing PostgreSQL data is intentionally not migrated. The offline installers require the model files on the build machine; the installed app does not need internet access.
- The Linux AppImage and Debian package are built and verified. The Windows target is configured; Windows packaging requires a Windows host because the Linux Wine environment cannot run the native InsightFace runtime needed by PyInstaller.

## [2027-01-01] PC Workspace Improvements

- Added a home dashboard showing recent cases, local video activity, and current processing jobs.
- Face Search accepts multiple local video files, uploads them to one case, copies shared reference photos, and processes the queue sequentially with per-video status.
- Added a case CSV export for video and match results; formula-leading text fields are escaped for spreadsheet safety.
- Added `Ctrl+O` for video selection, `Ctrl+Shift+F` for Face Search, and `Ctrl+1` through `Ctrl+7` for page navigation.
- Search progress now also polls the local API while WebSocket events are active, preventing the sequential batch from stalling if a fast job finishes before its event connection is ready.
- Failed videos no longer block the remainder of a batch; queue rows retain failure details. Cancelling stops the current item and clearly marks unstarted items as skipped.
- Added a canonical `npm test` command with repeatable browser coverage for the dashboard/navigation and batch completion/cancellation flows.

## [2026-07-11] PDF Report — Premium Redesign

### What Changed
Completely rewrote the `generate_report` endpoint in `backend/main.py` to produce a professional, dark-themed PDF report suitable for law enforcement presentations.

### Files Affected
- `backend/main.py` — `generate_report` function (~400 lines rewritten)

### Visual Improvements
- **Per-page header/footer** drawn via `canvas` callbacks: dark strip at top with 🎯 FaceTrack logo + "OFFICIAL INVESTIGATIVE REPORT" label, blue accent line, page number at bottom
- **Dark cover banner**: Large "Face Match Report" title on dark background (`#0d1117`), followed by case name + video filename in accent blue
- **Summary stats table**: 5-column dark card showing Total Matches, Confirmed (green), Rejected (red), Unverified (amber), Duration at a glance
- **Meta row**: Faces detected, faces rejected, and report generation timestamp
- **Match rows**: Alternating dark/navy rows with colour-coded confidence meter bar (green ≥70%, amber ≥50%, red <50%) + status pill (✓ CONFIRMED, ✗ REJECTED, ⏳ UNVERIFIED)
- **Chain of Custody section**: HMAC-SHA256 signature in monospace Courier, timestamps, video ID, case name
- **Redacted report**: Orange warning banner with privacy note; `[REDACTED]` prefix in danger red on cover
- **PDF metadata**: author="FaceTrack Intelligence System", subject="Face Match Report – Video ID {id}"

### New Import
Added to top of `main.py`: `HRFlowable`, `KeepTogether`, `PageBreak`, `ParagraphStyle`, `A4`, `inch`, `mm`, `TA_LEFT`, `TA_CENTER`, `TA_RIGHT`, `pdfcanvas`

### Tested
80 KB PDF generated successfully for video ID 154 with 9 matches.

---

## [2026-07-11] Major UI/UX Overhaul — Premium Dark Redesign

### What Changed
Complete visual redesign of the frontend — moving from a basic light-mode developer tool aesthetic to a polished, premium dark-mode interface suitable for law enforcement demos.

### Files Affected
- `frontend/src/index.css` — **Full rewrite.** New CSS design system with CSS custom properties (tokens), Inter font via Google Fonts, dark colour palette (`--bg-deep`, `--bg-card`, etc.), drop-zone component styles, step indicator, animated progress bar, match cards, timeline table, stats chips, all button variants.
- `frontend/src/App.jsx` — **Full rewrite.** Extracted `DropZone` component (real drag-and-drop), `StepIndicator` component, `MatchCard` sub-component. All UX bugs from audit addressed.

### UX Bugs Fixed
1. **No drag-and-drop:** Both video upload and reference photo upload now use a proper `DropZone` component with real `dragover`/`drop` events and visual feedback.
2. **Multi-Camera Timeline inaccessible after search starts:** Button now appears in the left column at ALL stages (idle AND active), not just on step 1.
3. **Timeline also accessible from Results header:** A "📊 Timeline" button appears next to "Download PDF" in the results header row.
4. **Flat visual hierarchy:** Full step indicator (Step 1 → 2 → 3) now visible on both columns with active/completed states.
5. **Progress bar no context:** Phase-aware label now shows: Initializing → Extracting Frames → Running Face Detection → Matching → Finalizing.
6. **Missing stats context after search:** Stats row shows faces detected / rejected / threshold in pill chips above match results.
7. **Generic unstyled inputs:** Replaced all `<input type="file">` with styled DropZone; replaced plain `<select>` with custom-arrow-styled version.
8. **No identity/branding:** Header now shows 🎯 logo icon, gradient wordmark, and "Law Enforcement Intelligence" badge.

### New Components
- `DropZone` — reusable drag-and-drop file input with drag-over visual state, icon animation, selected-file indicator
- `StepIndicator` — 3-step breadcrumb with active/completed states
- `MatchCard` — shared between processing (live) and done (final) states

### Design Tokens (index.css)
Key variables: `--bg-deep` (#0d1117), `--bg-card` (#1c2333), `--accent` (#2f81f7), `--success` (#3fb950), `--danger` (#f85149)

---

## 1. Initial Architecture & Setup

We started the project with a decoupled architecture:
- **Backend:** Python with FastAPI. Handles API requests, video processing, and reporting.
- **Frontend:** React using Vite. Provides the UI for uploading videos, assigning cases, and reviewing matches.
- **Database:** PostgreSQL with the `pgvector` extension (running in Docker) to store 512-dimensional face embeddings and perform fast similarity searches (`<=>` operator).
- **Task Queue:** Celery with Redis as the broker to process videos asynchronously in the background.
- **Face Recognition Engine:** `insightface` using the `buffalo_l` model (running on `CPUExecutionProvider`).

---

## 2. How to Start the Project (Local Development)

### Step 1 — Docker Containers shuru karo
```bash
# Docker Desktop open hona chahiye
docker-compose up -d
# Verify karen:
docker ps
# Dono containers chalte dikhe: facetrack-postgres aur facetrack-redis
```

### Step 2 — Start All Services with One Command
We created `run_all.py` to seamlessly start the backend, celery worker, and frontend server in one terminal.
```bash
# Root directory se (c:\Project\FaceTrack)
& .\venv\Scripts\python.exe run_all.py
```

---

## 3. Recent Features & Modifications (Phase 2)

### Face Quality Filtering
- **Goal:** Reject blurry or very small faces before running similarity matching to improve accuracy and save database storage.
- **Implementation:** Added checks for bounding box size (`MIN_FACE_SIZE = 40`) and a blur score using Laplacian variance (`cv2.Laplacian(...).var() < BLUR_THRESHOLD`).
- **Database Update:** Added a `quality_score` (`REAL`) column to the `matches` table via the `migrate_quality.py` script.
- **Bug Fix Note:** `cv2.Laplacian().var()` returns a `numpy.float64` type. Passing this directly to PostgreSQL via `psycopg2` causes an `InvalidSchemaName: schema "np" does not exist` error. **Fix:** Explicitly cast it to a standard Python float: `float(cv2.Laplacian(...).var())`.

### Plain PDF Report Export
- **Goal:** Generate a readable PDF report of all matches for a specific video for investigative audit trails.
- **Implementation:** Created the `GET /api/videos/{video_id}/report` endpoint in FastAPI using the `reportlab` library.
- **Details:** The PDF includes case metadata, timestamps, confidence percentages, and embeds the cropped face thumbnails. All matches (including "rejected" ones) are explicitly included for a complete audit trail, color-coded based on their verification status.

### Bug Fixes & Stabilization
- **Goal:** Address multiple latent bugs found across the stack (resource leaks, missing features, incomplete database schemas).
- **Implementation:**
  - **DB Init Incomplete (`backend/models.py`)**: Added `embedding vector(512)` to the `matches` table inside `init_db()` so that fresh project installs will create the full schema, resolving the gap between the original table and the Phase 2 migration.
  - **PDF Resource Leak (`backend/main.py`)**: Used FastAPI `BackgroundTasks` to automatically execute `os.remove` on generated PDF reports after they are successfully streamed to the user via `FileResponse`. Added `uuid` to the filename to prevent overwriting during concurrent requests.
  - **Path Traversal Fix (`backend/main.py`)**: Wrapped user-supplied `file.filename` with `os.path.basename()` in the `upload_reference` endpoint to prevent directory traversal exploits.
  - **Search Cancellation Hang (`backend/main.py`)**: Explicitly updating `status = 'cancelled'` in the DB *before* calling `celery_app.control.revoke(..., terminate=True)`. Previously, terminating the worker abruptly meant the DB state was left forever in `processing`.
  - **Missing UI for PDF Download (`frontend/src/App.jsx`)**: Added a "Download PDF Report" button inside the `done` view, effectively exposing the Phase 2 PDF reporting feature to the end user.

### Appearance Grouping — Time + Embedding Clustering
- **Goal:** Upgrade the old simple 3-second time-gap dedup rule to smarter clustering: two matches should be grouped as the same appearance only if they are BOTH close in time AND visually similar to each other.
- **Files changed:** `backend/video_processor.py`, new `backend/migrate_embedding.py`.
- **New constants:**
  - `TIME_PROXIMITY_WINDOW = 3.0` (seconds)
  - `APPEARANCE_SIMILARITY_THRESHOLD = 0.60` (cosine similarity, compared between detected faces, not vs reference)
- **How it works:** When a face matches the reference, before continuing the current appearance group, the system computes cosine similarity between the current detected face embedding and the embedding stored from the *previous* match in the group. Both conditions must be true to continue the group; if either fails, a new appearance row is inserted.
- **Database Update:** Added `embedding vector(512)` column to `matches` table via `migrate_embedding.py`. Old rows safely have `NULL` (handled gracefully — `last_match_embedding is not None` guard triggers new group, no crash).
- **Edge case verified:** Two different people appearing within 3s of each other now correctly produce two separate appearance rows (their inter-person similarity was measured at **0.0653–0.0895**, well below 0.60 threshold).
- **Same-person similarity observed:** **0.9822–0.9999** even with significant head movement noise, making the 0.60 threshold very safe with a large margin.
- **Test scripts:** `test_final_clustering.py` contains all five verification tests with real InsightFace embeddings.

---

## 4. Database Schema (Current State)

Teen main tables hain:

### `cases`
| Column | Type | Notes |
|---|---|---|
| `id` | SERIAL PK | Auto-increment |
| `name` | TEXT | Case ka naam |
| `created_by` | TEXT | e.g. 'investigator1' |
| `created_at` | TIMESTAMP | Default: now |
| `status` | TEXT | 'open' ya 'closed' |
| `match_threshold` | REAL | Dynamically updated threshold |

### `videos`
| Column | Type | Notes |
|---|---|---|
| `id` | SERIAL PK | |
| `filename` | TEXT | UUID prefix wala naam |
| `storage_path` | TEXT | Full disk path |
| `status` | TEXT | pending/processing/done/failed/cancelled |
| `duration_seconds` | REAL | |
| `total_frames` | INTEGER | |
| `processed_frames` | INTEGER | Progress tracking ke liye |
| `cancel_requested` | BOOLEAN | Cancel flag |
| `celery_task_id` | TEXT | Celery task revoke ke liye |
| `case_id` | INTEGER FK | `cases` table ka reference |

### `reference_images`
| Column | Type | Notes |
|---|---|---|
| `id` | SERIAL PK | |
| `video_id` | INTEGER FK | |
| `embedding` | vector(512) | pgvector format |
| `case_id` | INTEGER FK | |

### `matches`
| Column | Type | Notes |
|---|---|---|
| `id` | SERIAL PK | |
| `video_id` | INTEGER FK | |
| `reference_image_id` | INTEGER FK | |
| `frame_timestamp` | REAL | Seconds in video |
| `confidence_pct` | REAL | 0–100 |
| `thumbnail_path` | TEXT | Filename only (in `/matches/` dir) |
| `verification_status` | TEXT | unverified/confirmed/rejected |
| `verified_by` | TEXT | |
| `verified_at` | TIMESTAMP | |
| `quality_score` | REAL | Laplacian variance (raw float) |
| `embedding` | vector(512) | 512-D face embedding |

---

## 5. Migration History (Order of Execution)

Har migration ek alag file hai. **Inka order important hai** — aage ki migrations purani wali par depend karti hain.

| Order | File | Kya kiya |
|---|---|---|
| 1st | `models.py` (auto on startup) | Base tables banata hai — `cases`, `videos`, `reference_images`, `matches` |
| 2nd | `migrate.py` | `matches` me `verification_status`, `verified_by`, `verified_at` add kiye |
| 3rd | `migrate_cases.py` | `cases` table banaya, `case_id` column `videos` aur `reference_images` me add kiya, purane records ko 'Legacy / Unassigned' case me move kiya |
| 4th | `migrate_quality.py` | `matches` me `quality_score REAL` column add kiya — bina data lose kiye |

> **Running pattern:** Saari migrations `IF NOT EXISTS` ya `ADD COLUMN IF NOT EXISTS` use karti hain, isliye doosri baar chalane par safe hain. All standalone migration scripts were eventually deleted after verifying they were safely merged into `models.py`.

---

## 6. Key Files & Their Responsibilities

These files represent the core components of the application. Refer to them when debugging specific layers of the stack:

| File | Kya karta hai |
|---|---|
| `docker-compose.yml` | `facetrack-postgres` (pgvector) aur `facetrack-redis` containers define karta hai. DB connect na ho to pehle yahi check karo. |
| `backend/models.py` | DB connection (`get_db` context manager) with **ThreadedConnectionPool** aur `init_db()` jo startup par tables banata hai. |
| `backend/celery_app.py` | Celery app initialize karta hai. Broker aur backend dono `redis://localhost:6379/0` pe hain. Task `backend.video_processor` me included hai. |
| `backend/face_engine.py` | `insightface` ka Singleton wrapper. `get_reference_embedding`, `detect_faces`, `compute_similarity` methods. CPU-only mode. |
| `backend/video_processor.py` | Main Celery task. Motion detection → Face detection → Quality filter → pgvector similarity → Deduplication → DB insert. Tunable constants: `MATCH_THRESHOLD`, `MOTION_THRESHOLD`, `BLUR_THRESHOLD`, `MIN_FACE_SIZE`. |
| `backend/main.py` | FastAPI app. Saare API routes yahan hain — upload, search, status, matches, report, cancel, verify. |
| `frontend/src/App.jsx` | Main React component. State management, API polling (`setInterval` every 2.5s), match review UI, and Timeline. |
| `frontend/src/index.css` | Poora CSS yahan hai — `.card`, `.match-card`, `.progress-bar-fill`, `.results-container` (2-column grid), responsive breakpoints. |
| `frontend/vite.config.js` | **Proxy config:** `/api` → `http://127.0.0.1:8000`. CORS issues me sabse pehle yahan dekho. |
| `run_all.py` | Single executable script that boots Uvicorn backend, Celery worker, and Vite frontend. |

---

## 7. Tunable Constants (video_processor.py)

Ye constants real-world CCTV footage ke hisaab se tune karne padenge:

| Constant | Default Value | Kya karta hai |
|---|---|---|
| `MATCH_THRESHOLD` | `0.45` | Minimum similarity score for a face to be considered a match (0.0–1.0). Badhao → less false positives. Ghatao → more catches but more false positives. |
| `MOTION_THRESHOLD` | `5000` | Pixel change count for a frame to be considered "moving". Static CCTV me ghatao. |
| `FALLBACK_SECONDS` | `10.0` | Even without motion, process a frame at least every N seconds. |
| `BLUR_THRESHOLD` | `50.0` | Laplacian variance below this → face rejected as too blurry. Low-quality CCTV me ghatao. |
| `MIN_FACE_SIZE` | `40` | Bounding box width/height in pixels. Chote faces reject. |

---

## 8. API Endpoints Quick Reference

| Method | Endpoint | Kya karta hai |
|---|---|---|
| POST | `/videos/upload` | Video upload karo (form-data: `file`, optional `case_id`) |
| POST | `/videos/{id}/reference` | Reference photo upload karo |
| POST | `/videos/{id}/search` | Search shuru karo (Celery task queue me jaata hai) |
| GET | `/videos/{id}/status` | Processing progress check karo |
| GET | `/videos/{id}/matches` | Saare matches fetch karo |
| GET | `/videos/{id}/report` | **Phase 2:** PDF report download karo |
| POST | `/videos/{id}/cancel` | Processing cancel karo |
| POST | `/matches/{id}/verify` | Match confirm/reject karo (Row-locked for safety) |
| POST | `/cases` | Naya case banao |
| GET | `/cases` | Saare cases list karo |
| GET | `/cases/{id}` | Ek case ki detail dekho |
| GET | `/cases/{case_id}/timeline` | Get all chronological confirmed matches for a case |

---

## 9. Troubleshooting & Debugging Tips

| Problem | Kahan Dekho | Fix |
|---|---|---|
| DB connect nahi ho raha | `docker ps` | Docker Desktop open karo, `docker-compose up -d` chalao |
| Video stuck in "processing" | Celery worker terminal logs | Check for `SoftTimeLimitExceeded` kills. |
| Frontend API call fail | Browser DevTools Network tab | Check karo `/api` proxy `vite.config.js` me sahi set hai ya nahi |
| No faces detected | `video_processor.py` quality filter constants | `BLUR_THRESHOLD` aur `MIN_FACE_SIZE` kam karo |

---

## 10. Phase 3: Chain of Custody & Audit Logging

### False-Positive Feedback Loop
- **Goal:** Automatically adjust the match threshold for a case when an investigator rejects a false positive, making the system progressively more conservative for that specific case.
- **Implementation:** 
  - Added `match_threshold REAL DEFAULT 0.45` to the `cases` table.
  - Updated `POST /matches/{match_id}/verify` to increment the case's threshold by `0.01` (up to a ceiling of `0.70`) when a match is rejected. Confirmations do not lower the threshold.
  - Updated `video_processor.py` to use the specific `case_match_threshold` for both the similarity filter and the confidence percentage calculation.
  - Frontend `App.jsx` displays the current threshold near the case name.
- **Audit Trail:** Threshold adjustments are logged to `audit_log` with `old_threshold` and `new_threshold` metadata.

### Redacted Report Export
- **Goal:** Safely export a PDF report meant for sharing outside the investigation team by blurring all non-matched background faces.
- **Implementation:**
  - Added a `?redacted=true` query parameter to the `GET /videos/{video_id}/report` endpoint.
  - Modifies the query to strictly only include matches with `verification_status = 'confirmed'`, protecting unverified/rejected identities.
  - Dynamically re-extracts the full video frame at `frame_timestamp`, runs `insightface` detection, and compares detected faces against the specific `matches.embedding` (with a strict `>0.95` similarity threshold).
  - The confirmed face is left clear, while all other faces are blurred using `cv2.GaussianBlur` before being embedded into the PDF.
  - If the face cannot be re-verified due to detection variance, graceful failure occurs (skips the image export and displays a warning note) rather than exporting an unsafe frame.
  - Added an audit log event `'redacted_report_exported'`.

### Multi-Camera Correlation Timeline
- **Goal:** View all confirmed matches across multiple video files in a single, chronological timeline for a case.
- **Implementation:**
  - Added `GET /cases/{case_id}/timeline` endpoint to `backend/main.py`.
  - Performs a join between `matches` and `videos` tables for the given case.
  - Filters strictly by `verification_status = 'confirmed'`.
  - Sorts matches ascending by `frame_timestamp`.
  - Modified frontend `App.jsx` to introduce a Case Timeline UI replacing the default right pane.
  - **Constraint Addressed:** Since different video files do not inherently share synchronized real-world clocks, the sorting relies entirely on internal video timestamps (seconds from the start of each file). A prominent limitation warning note is explicitly hardcoded in the API response and highlighted vividly in the React UI so investigators don't mistakenly treat it as an absolute real-world sequence.

To ensure forensic integrity and maintain a secure trail of operations, we introduced Chain of Custody features in Phase 3.

**Key Changes:**
1. **Video Hashing:** Implemented SHA-256 hashing for all uploaded videos (in `main.py`). The hash is computed in chunks (64KB at a time) during the file upload to ensure memory efficiency and then stored in the `videos` table (`file_sha256` column).
2. **Audit Logging:** Created an `audit_log` table in the database to track all significant application events (`video_uploaded`, `search_started`, `search_completed`, `match_confirmed`, `report_exported`, etc.).
3. **Database-level Immutability:** Enforced strict append-only rules on the `audit_log` table using a PostgreSQL `TRIGGER` and `PL/pgSQL` function. If any `UPDATE` or `DELETE` is attempted on the `audit_log` table, the trigger immediately rejects the query with a runtime exception.
4. **Audit Log API Endpoint:** Added a new `GET /cases/{case_id}/audit-log` endpoint in `main.py` that allows fetching the sequential audit trail for any given case, which can be useful for both backend verification and frontend displays.
5. **PDF Report HMAC Signing:** Added cryptographic tamper-proofing to exported PDF reports. A `FACETRACK_HMAC_SECRET` is generated securely and saved to `backend/.env.secret`. During PDF generation (with `pageCompression = 0`), a 64-character placeholder is injected into the document metadata and as a visible paragraph. The exact bytes of the PDF are read, the HMAC-SHA256 hash is computed, and the hash replaces the placeholders in the raw byte stream, keeping PDF cross-references perfectly intact.
6. **PDF Verification API:** Added a `POST /reports/verify` endpoint that accepts an uploaded PDF, extracts the HMAC signature, replaces it with the original placeholder, re-computes the hash using the server's secret, and verifies integrity. This reliably detects any post-export byte tampering.

---

## 11. Core System Bug Fixes (Scale & Stability)

To ensure the backend does not crash under concurrent load, 4 invisible but highly critical system bugs were patched:

1. **Database Connection Pooling:** Implemented `psycopg2.pool.ThreadedConnectionPool` inside `models.py`. The `get_db` context manager now reuses connections instead of generating new intensive handshakes for every UI poll request (progress bars pinging every 2.5s).
2. **API Freezing during Export:** Changed the PDF generation endpoint in `main.py` from `async def generate_report` to `def generate_report`. Previously, the synchronous nature of `reportlab` and `opencv` was blocking FastAPI's async event loop entirely, preventing any other user from using the site while a PDF generated. FastAPI now correctly isolates it in an external threadpool.
3. **Verification Race Conditions:** Added `SELECT ... FOR UPDATE` (row-level locking) to `cases` and `matches` inside the `verify_match` endpoint to guarantee that if two users reject the same match at the same millisecond, the database increments the false-positive threshold sequentially and safely.
4. **Celery Worker Hangs:** Added `soft_time_limit` and `time_limit` explicitly to the Celery `process_video_task` decorator. This guarantees that corrupt video frames that hang `cv2.VideoCapture` will be forcefully terminated after 1 hour, releasing the single worker queue and gracefully failing the database status.

---

## [2026-07-13] Mega-Fix: 18 Incomplete Items Resolved (Phase 1–4)

### Summary
Full-project audit identified 18 incomplete/broken items. All were fixed in a single session across 4 phases.

---

### Phase 1 — Critical: App Routing + Authentication

**Problem:** `App.jsx` was a 731-line monolith that never imported or rendered the fully-built page components (`CasesPage`, `VideosPage`, `TimelinePage`, etc.). All sidebar nav buttons were dead. The `FaceSearchPage.jsx` (the correct, modular version) was orphaned. The `verified_by` field was always hardcoded as `'investigator1'`.

**Fix:**
- **`frontend/src/App.jsx`** — Complete rewrite (~160 lines). Now a lean routing shell:
  - Holds a `currentPage` state (default: `'search'`)
  - On first launch, shows a `UsernameModal` that saves the investigator name to `localStorage`
  - Renders `Sidebar` from `common.jsx` with `onNavigate` wired to `setCurrentPage`
  - Conditionally renders the correct page component: `FaceSearchPage`, `CasesPage`, `VideosPage`, `TimelinePage`, `AuditLogPage`, `ReportsPage`
  - Passes `currentUser` down to pages that need it for audit attribution
  - Syncs `document.title` using `PAGE_META` from `api.js`
- **`frontend/src/pages/FaceSearchPage.jsx`** — Accepts `currentUser` prop; replaced both `'investigator1'` hardcodes with it (in `handleVerify` and `handleUploadAndProceed`)
- **`frontend/src/pages/CasesPage.jsx`** — Same fix for `created_by` in case creation
- **`frontend/src/index.css`** — Added `.modal-overlay`, `.modal-box` and helper CSS for new components

**Tunable Constants:** None

---

### Phase 2 — High Priority: Feature Gaps

**New Backend Endpoints (`backend/main.py`):**

| Endpoint | Description |
|---|---|
| `PATCH /cases/{id}` | Rename a case |
| `POST /cases/{id}/close` | Set status = 'closed'; logs to audit_log |
| `POST /cases/{id}/reopen` | Set status = 'open'; logs to audit_log |
| `DELETE /cases/{id}` | Delete case if it has 0 videos |
| `POST /cases/{id}/reset-threshold` | Reset match_threshold to 0.45 |
| `DELETE /videos/{id}` | Delete video + matches rows + all thumbnail files from disk |
| `PATCH /videos/{id}` | Set `recording_started_at` (ISO 8601 string) |
| `POST /videos/{id}/matches/bulk-verify` | Batch confirm/reject by list of match IDs using `UPDATE ... WHERE id = ANY(%s::int[])` |

**Pagination added to:**
- `GET /videos` — `limit` (default 50), `offset` (default 0); returns `total`
- `GET /videos/{id}/matches` — `limit` (default 200), `offset`; returns `total`
- `GET /cases/{id}/audit-log` — `limit` (default 100), `offset`; returns `total`; sort changed to DESC

**Frontend Changes:**
- **`CasesPage.jsx`** — Full rewrite: expandable rows per case; rename (inline edit), close/reopen toggle, delete (if 0 videos), reset-threshold buttons; OPEN/CLOSED status badges
- **`VideosPage.jsx`** — Added: `match_count` column; delete button with confirm dialog (clears thumbnails via API); load-more pagination
- **`AuditLogPage.jsx`** — Load-more pagination; total count badge in panel header
- **`FaceSearchPage.jsx`** — Filter chips (All/Unverified/Confirmed/Rejected); "Confirm All" / "Reject All" bulk verify buttons; calls `/matches/bulk-verify` endpoint

**WebSocket Fix:** The `wsUrl()` bug (hardcoded `ws://127.0.0.1:8000`) was resolved automatically — the old `App.jsx` inline code was deleted and the correct `FaceSearchPage.jsx` already uses `wsUrl()` from `api.js`.

---

### Phase 3 — Medium: Polish

- **`backend/models.py`** — `init_db()` now runs `ALTER TABLE videos ADD COLUMN IF NOT EXISTS recording_started_at TIMESTAMP` for real-world timeline correlation
- **`backend/main.py`** — Timeline endpoint (`GET /cases/{id}/timeline`) now explicitly returns `thumbnail_url` field (not raw `thumbnail_path`), preventing the potential double-prefix bug `/api/matches/matches/file.jpg`
- **`frontend/src/pages/TimelinePage.jsx`** — Removed `|| m.thumbnail_path` fallback; uses `thumbnail_url` only
- **`frontend/src/pages/AuditLogPage.jsx`** — Added 8 missing `ACTION_LABELS`: `report_exported`, `redacted_report_exported`, `threshold_reset`, `case_closed`, `case_reopened`, `bulk_confirmed`, `bulk_rejected`

---

### Phase 4 — Cleanup

- **Deleted:** `backend/db.sqlite3`, `backend/facetrack.db` (SQLite dev leftovers)
- **`.gitignore`** — Expanded from 16 lines to 45 lines; now covers: `*.sqlite3`, `*.db`, `node_modules/`, `frontend/dist/`, `*.log`, `output.log`, conversation artifact files (`all_user_inputs*.txt` etc.), test images (`ref_face*.jpg`), `ffmpeg.zip`, OS files
- **`backend/models.py`** — `init_db()` now runs a safe `DO $$ BEGIN...END $$` block to add `CHECK (status IN ('open', 'closed'))` constraint on `cases.status` if not already present

---

### Files Modified

| File | Change |
|---|---|
| `frontend/src/App.jsx` | REWRITE (routing shell, username modal) |
| `frontend/src/pages/FaceSearchPage.jsx` | currentUser prop, filter chips, bulk verify |
| `frontend/src/pages/CasesPage.jsx` | Full rewrite with case management actions |
| `frontend/src/pages/VideosPage.jsx` | Delete, match_count, load-more |
| `frontend/src/pages/AuditLogPage.jsx` | ACTION_LABELS, pagination |
| `frontend/src/pages/TimelinePage.jsx` | thumbnail_url fix |
| `frontend/src/index.css` | Modal, filter chip, data-list, bulk-bar CSS |
| `backend/main.py` | 8 new endpoints, pagination on 3 routes, timeline fix |
| `backend/models.py` | recording_started_at migration, CHECK constraint |
| `.gitignore` | 20+ new entries |
| `backend/db.sqlite3` | DELETED |
| `backend/facetrack.db` | DELETED |

---

### Troubleshooting Notes

- If `cases_status_check` constraint fails on existing data: Run `UPDATE cases SET status = 'open' WHERE status NOT IN ('open', 'closed');` before restarting the backend.
- The `recording_started_at` column is nullable — existing videos simply show `NULL` and the timeline displays its usual "unsynchronized" warning.
- Bulk verify logs action as `bulk_confirmed` or `bulk_rejected` in audit_log.
- Username is stored client-side in `localStorage['facetrack_user']`. Clearing browser storage will show the modal again.
# 2027-01-01: Search storage and cancellation reliability

- `backend/video_processor.py` now writes match thumbnails under `FACETRACK_DATA_DIR/matches`, the directory served by the API and used by reports and cleanup. Previously thumbnails were written relative to the application code, which could be read-only in a packaged installation.
- The cancel endpoint in `backend/main.py` records a cancellation request while keeping the video in `processing` until the worker acknowledges it. This prevents another search or deletion from racing the active worker. The worker handles requests queued before startup and requests arriving at end of video. The Face Search page shows “Stopping…” until confirmation.
- Added worker regression tests and updated the batch cancellation browser test. No schema changes or new configuration settings. The cancel API response remains `cancel_requested`; clients should wait for the `cancelled` status or event before allowing a retry.
- Troubleshooting: if match thumbnails are absent, check the configured data directory and its `matches` subdirectory for write permissions. Requests to cancel a long-running inference may take time to be acknowledged.

# 2027-01-01: Workspace interface refresh

- Redesigned the home dashboard in `frontend/src/pages/HomePage.jsx` and `frontend/src/index.css` with clearer search actions, case and video lists, empty states, and responsive overview cards. Processing and completed counts are explicitly labeled as coming from the latest eight videos; total case and video counts remain separate.
- Updated the sidebar in `frontend/src/components/common.jsx` with an active-page accessibility indicator and accurate local-workspace wording. File drop zones now support keyboard activation, and shared controls have visible keyboard focus and reduced-motion support.
- No API, database schema, or configuration changes. If dashboard video data cannot load, use Retry; the dashboard requests `/videos?limit=8` as before.

# 2027-01-01: Refreshed Linux offline installers

- Rebuilt the offline frontend, backend executable and model bundle into `frontend/release-gui-update/` without overwriting the earlier release. The Debian and AppImage artifacts retain package version 2.0.0.
- Checked that the packaged frontend matches the production build and that the bundled backend starts with the packaged model and responds to `/health`. The desktop GUI and real-media recognition were not smoke-tested in this build; Windows was not built.
- `frontend/release-gui-update/` is ignored by Git because the generated installers are large. No API, schema, or configuration changes were made for packaging.
# 2027-01-02: Fix reference-photo upload in offline package

- `backend/face_engine.py` now selects InsightFace's detection and recognition tasks only. The unused 3D landmark task depended on an extra `meanshape_68.pkl` file absent from the packaged runtime and caused real-face uploads to fail with a server error. Detection still supplies the keypoints needed for recognition.
- Added a startup check for the recognition model and a unit test for the selected tasks. No API, database schema, or configuration changes.
- Troubleshooting: a photo with no detected face should still return the existing clear-photo validation message; check the installed app's `backend.log` if model loading fails.

# 2027-01-02: Fix match selection and thumbnails

- `backend/video_processor.py` now selects the best face in a frame after comparing every detected face and reference. Previously it could create a match while still iterating over the faces.
- Match thumbnails now use unique filenames; a weaker clustered match's thumbnail is removed, and a failed image write stops the search with an error instead of saving a broken thumbnail reference.
- Added `tests/test_worker_matches.py` to exercise multiple faces and clustered frames with a short generated video. The test requires OpenCV and NumPy; it is skipped when they are not installed. No API or schema changes.
- Reference embedding decoding failures now mark the search as failed instead of leaving it stuck in the processing state; `tests/test_worker_recovery.py` covers this case.
- Verified a reference-photo upload, generated video upload, search completion, match retrieval, and thumbnail response using a real face image in an isolated data directory.
