# FaceTrack

FaceTrack is an advanced, AI-powered investigative tool designed to analyze massive amounts of raw video footage (such as CCTV feeds) to identify and track specific individuals of interest. By supplying a reference image of a person, investigators can scan hours of video to pinpoint exact timestamps and locations where the person appears.

## 🚀 Key Features

*   **Automated Face Search:** Scans video files against reference photos to find visual matches using state-of-the-art AI.
*   **Multi-Camera Timeline:** Correlates confirmed sightings across multiple cameras and videos into a single chronological case timeline.
*   **Smart Deduplication:** Groups identical face detections occurring within close time proximity to prevent redundant database entries.
*   **Forensic PDF Export (Chain of Custody):** Generates immutable, timestamped PDF reports with HMAC cryptographic tamper-proofing for strict auditing.
*   **Redacted Reports:** Exports sharing-safe PDFs that automatically blur the faces of innocent bystanders to protect privacy.
*   **False-Positive Feedback Loop:** Automatically adjusts the AI's strictness based on investigator feedback (rejecting false positives makes the case stricter).
*   **Quality Filtering:** Rejects blurry or overly small faces before running them through the heavy AI model to save database space and reduce false positives.

## 🛠️ Technology Stack

*   **Frontend:** React 19, Vite, Vanilla CSS
*   **Backend:** Python, FastAPI, Uvicorn
*   **Database:** PostgreSQL with `pgvector` extension
*   **Task Queue:** Celery, Redis
*   **AI/ML:** `insightface` (`buffalo_l` ArcFace model), `onnxruntime`, `opencv-python-headless`

## 📋 Prerequisites

Before running FaceTrack, ensure you have the following installed on your Windows machine:
1.  **Python 3.10+**
2.  **Node.js 18+** (and `npm`)
3.  **Docker Desktop** (Required to run the PostgreSQL and Redis containers natively on Windows).

## 🏁 Quickstart Guide (Local Development)

### 1. Start the Infrastructure (Docker)
Ensure Docker Desktop is running. This will spin up the PostgreSQL (with pgvector) and Redis containers.
```powershell
docker-compose up -d
```

### 2. Set Up the Python Environment
Create and activate your virtual environment, then install dependencies:
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

### 3. Set Up the Frontend
Install the React dependencies:
```powershell
cd frontend
npm install
cd ..
```

### 4. Run the Project
FaceTrack comes with a convenient startup script that launches the FastAPI backend, Celery worker, and Vite frontend all in one terminal window.

Make sure your virtual environment is activated, then run:
```powershell
python run_all.py
```
*   **Frontend UI:** `http://localhost:5173`
*   **Backend API:** `http://localhost:8000`

To cleanly shut down all services, simply press `Ctrl+C` in the terminal.

## 📁 Project Structure

*   `/backend` - Contains the FastAPI application, database models, and Celery background workers.
*   `/frontend` - Contains the React Vite frontend application.
*   `/records` - Contains historical development records and migration notes.
*   `/uploads` - (Auto-generated) Stores raw uploaded video files and reference images.
*   `/matches` - (Auto-generated) Stores thumbnail crops of matched faces.
*   `docker-compose.yml` - Defines the PostgreSQL and Redis infrastructure.
*   `run_all.py` - Startup script to launch all components simultaneously.

## 🔒 Security & Data Integrity

FaceTrack is built with forensic integrity in mind. It features a strict **Chain of Custody** protocol. 
All raw video uploads are securely hashed using SHA-256 upon arrival. Every investigator action—from starting a search to confirming a match—is tracked in a database-level immutable `audit_log`. Finally, all exported PDF reports are cryptographically signed with an HMAC-SHA256 signature embedded directly into the file's raw bytes, allowing anyone to verify if the report was tampered with after generation.
