import os
import uuid
import shutil
import hashlib
import hmac
import secrets
import re
from contextlib import asynccontextmanager
import json
from fastapi import FastAPI, UploadFile, File, Form, BackgroundTasks, HTTPException, WebSocket, WebSocketDisconnect
from typing import Optional
from pydantic import BaseModel
from fastapi.responses import FileResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import reportlab
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle,
    HRFlowable, KeepTogether, PageBreak
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch, mm
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.pdfgen import canvas as pdfcanvas

from .models import DATA_DIR, init_db, get_db
from .exports import case_matches_csv
from .face_engine import face_engine
from .events import subscribe, unsubscribe
from .worker import submit_video

# Disable page compression for HMAC signing replacement
reportlab.rl_config.pageCompression = 0

BASE_DIR = str(DATA_DIR)
LOCAL_ACTOR = "Local user"

# Load or generate HMAC Secret
os.makedirs(DATA_DIR, exist_ok=True)
SECRET_FILE = os.path.join(BASE_DIR, "facetrack.secret")
FACETRACK_HMAC_SECRET = os.environ.get("FACETRACK_HMAC_SECRET")
if not FACETRACK_HMAC_SECRET:
    if os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "r") as f:
            FACETRACK_HMAC_SECRET = f.read().strip()
    else:
        FACETRACK_HMAC_SECRET = secrets.token_hex(32)
        with open(SECRET_FILE, "w") as f:
            f.write(FACETRACK_HMAC_SECRET)
        print(f"Generated new HMAC Secret and saved to {SECRET_FILE}")
FACETRACK_HMAC_SECRET_BYTES = FACETRACK_HMAC_SECRET.encode('ascii')


def isoformat(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


# Ensure directories exist
UPLOADS_VIDEOS_DIR = os.path.join(BASE_DIR, "uploads", "videos")
UPLOADS_REF_DIR = os.path.join(BASE_DIR, "uploads", "reference_images")
MATCHES_DIR = os.path.join(BASE_DIR, "matches")

os.makedirs(UPLOADS_VIDEOS_DIR, exist_ok=True)
os.makedirs(UPLOADS_REF_DIR, exist_ok=True)
os.makedirs(MATCHES_DIR, exist_ok=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize DB
    init_db()
    with get_db() as conn:
        interrupted = conn.execute(
            "SELECT id, case_id FROM videos WHERE status = 'processing'"
        ).fetchall()
        for video in interrupted:
            conn.execute(
                "UPDATE videos SET status = 'failed', cancel_requested = FALSE, "
                "error_message = %s WHERE id = %s",
                ("Application closed while processing was active", video['id']),
            )
            conn.execute(
                "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) "
                "VALUES (%s, %s, %s, %s, %s)",
                (video['case_id'], video['id'], 'search_interrupted', 'system',
                 json.dumps({"reason": "application_closed"})),
            )
        if interrupted:
            conn.commit()
    # Initialize face engine (singleton)
    _ = face_engine
    yield

app = FastAPI(lifespan=lifespan)

@app.get("/health")
def health_check():
    return {"status": "ok"}

# CORS setup for Vite
app.add_middleware(
    CORSMiddleware,
    allow_origins=["null", "http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class VerifyRequest(BaseModel):
    status: str
    verified_by: str

@app.post("/matches/{match_id}/verify")
def verify_match(match_id: int, request: VerifyRequest):
    if request.status not in ['confirmed', 'rejected']:
        raise HTTPException(status_code=400, detail="Invalid status")
    
    with get_db() as conn:
        match = conn.execute("SELECT id, video_id, verification_status FROM matches WHERE id = %s FOR UPDATE", (match_id,)).fetchone()
        if not match:
            raise HTTPException(status_code=404, detail="Match not found")
            
        old_status = match['verification_status'] or 'unverified'
        action_name = f'match_{request.status}'
        if old_status in ['confirmed', 'rejected'] and old_status != request.status:
            action_name = 'match_decision_changed'
            
        conn.execute(
            "UPDATE matches SET verification_status = %s, verified_by = %s, verified_at = CURRENT_TIMESTAMP WHERE id = %s",
            (request.status, request.verified_by, match_id)
        )
        
        video = conn.execute("SELECT case_id FROM videos WHERE id = %s", (match['video_id'],)).fetchone()
        case_id = video['case_id'] if video else None
        
        conn.execute(
            "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
            (case_id, match['video_id'], action_name, request.verified_by, json.dumps({"match_id": match_id, "new_status": request.status, "old_status": old_status}))
        )
        
        # --- FALSE POSITIVE FEEDBACK LOOP ---
        if request.status == 'rejected' and old_status != 'rejected' and case_id:
            case = conn.execute("SELECT match_threshold FROM cases WHERE id = %s FOR UPDATE", (case_id,)).fetchone()
            if case:
                old_threshold = case['match_threshold'] if case['match_threshold'] is not None else 0.45
                new_threshold = min(old_threshold + 0.01, 0.70)
                
                if new_threshold > old_threshold:
                    conn.execute("UPDATE cases SET match_threshold = %s WHERE id = %s", (new_threshold, case_id))
                    conn.execute(
                        "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
                        (case_id, None, 'threshold_adjusted', 'system', json.dumps({
                            "old_threshold": round(old_threshold, 3), 
                            "new_threshold": round(new_threshold, 3), 
                            "triggered_by_match_id": match_id
                        }))
                    )
        # ------------------------------------
        
        conn.commit()
        
    return {"status": "success"}

# Static files with range request support
app.mount("/uploads/videos", StaticFiles(directory=UPLOADS_VIDEOS_DIR), name="videos")
app.mount("/matches", StaticFiles(directory=MATCHES_DIR), name="matches")


class CaseCreateRequest(BaseModel):
    name: str
    created_by: str = LOCAL_ACTOR

@app.post("/cases")
async def create_case(request: CaseCreateRequest):
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO cases (name, created_by) VALUES (%s, %s) RETURNING id",
            (request.name, request.created_by)
        )
        case_id = cursor.fetchone()['id']
        conn.commit()
    return {"case_id": case_id}

@app.get("/cases")
async def get_cases():
    with get_db() as conn:
        # Join to count videos
        cases = conn.execute("""
            SELECT c.id, c.name, c.created_at, c.status, c.match_threshold, COUNT(v.id) as video_count 
            FROM cases c 
            LEFT JOIN videos v ON c.id = v.case_id 
            GROUP BY c.id 
            ORDER BY c.created_at DESC
        """).fetchall()
    return {"cases": cases}

@app.get("/videos")
async def list_videos(limit: int = 50, offset: int = 0):
    with get_db() as conn:
        videos = conn.execute("""
            SELECT v.id, v.filename, v.status, v.uploaded_at, v.case_id,
                   v.faces_detected, v.faces_rejected, v.duration_seconds,
                   c.name as case_name,
                   COUNT(m.id) as match_count
            FROM videos v
            LEFT JOIN cases c ON v.case_id = c.id
            LEFT JOIN matches m ON v.id = m.video_id
            GROUP BY v.id, c.id
            ORDER BY v.uploaded_at DESC
            LIMIT %s OFFSET %s
        """, (limit, offset)).fetchall()
        total_row = conn.execute("SELECT COUNT(id) as c FROM videos").fetchone()
        total = total_row['c'] if total_row else 0
    for v in videos:
        if v.get('uploaded_at'):
            v['uploaded_at'] = isoformat(v['uploaded_at'])
    return {"videos": videos, "total": total, "limit": limit, "offset": offset}


@app.get("/cases/{case_id}")
async def get_case(case_id: int):
    with get_db() as conn:
        case = conn.execute("SELECT * FROM cases WHERE id = %s", (case_id,)).fetchone()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        videos = conn.execute("SELECT id, filename, status, uploaded_at FROM videos WHERE case_id = %s ORDER BY uploaded_at DESC", (case_id,)).fetchall()
        
    return {"case": case, "videos": videos}


class CaseUpdateRequest(BaseModel):
    name: Optional[str] = None

@app.patch("/cases/{case_id}")
async def update_case(case_id: int, request: CaseUpdateRequest):
    with get_db() as conn:
        case = conn.execute("SELECT id FROM cases WHERE id = %s", (case_id,)).fetchone()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        if request.name is not None:
            conn.execute("UPDATE cases SET name = %s WHERE id = %s", (request.name.strip(), case_id))
        conn.commit()
    return {"status": "success"}

@app.post("/cases/{case_id}/close")
async def close_case(case_id: int):
    with get_db() as conn:
        case = conn.execute("SELECT id FROM cases WHERE id = %s", (case_id,)).fetchone()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        conn.execute("UPDATE cases SET status = 'closed' WHERE id = %s", (case_id,))
        conn.execute(
            "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
            (case_id, None, 'case_closed', LOCAL_ACTOR, '{}')
        )
        conn.commit()
    return {"status": "success"}

@app.post("/cases/{case_id}/reopen")
async def reopen_case(case_id: int):
    with get_db() as conn:
        case = conn.execute("SELECT id FROM cases WHERE id = %s", (case_id,)).fetchone()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        conn.execute("UPDATE cases SET status = 'open' WHERE id = %s", (case_id,))
        conn.execute(
            "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
            (case_id, None, 'case_reopened', LOCAL_ACTOR, '{}')
        )
        conn.commit()
    return {"status": "success"}

@app.delete("/cases/{case_id}")
async def delete_case(case_id: int):
    with get_db() as conn:
        case = conn.execute("SELECT id FROM cases WHERE name != 'Legacy / Unassigned' AND id = %s", (case_id,)).fetchone()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found or cannot be deleted")
        video_count = conn.execute("SELECT COUNT(id) as c FROM videos WHERE case_id = %s", (case_id,)).fetchone()
        if video_count and video_count['c'] > 0:
            raise HTTPException(status_code=400, detail="Cannot delete a case that has videos assigned. Remove or reassign all videos first.")
        conn.execute("DELETE FROM cases WHERE id = %s", (case_id,))
        conn.commit()
    return {"status": "success"}

@app.post("/cases/{case_id}/reset-threshold")
async def reset_case_threshold(case_id: int):
    with get_db() as conn:
        case = conn.execute("SELECT id, match_threshold FROM cases WHERE id = %s", (case_id,)).fetchone()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        old_threshold = case['match_threshold']
        conn.execute("UPDATE cases SET match_threshold = 0.45 WHERE id = %s", (case_id,))
        conn.execute(
            "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
            (case_id, None, 'threshold_reset', LOCAL_ACTOR, json.dumps({"old_threshold": old_threshold, "new_threshold": 0.45}))
        )
        conn.commit()
    return {"status": "success", "new_threshold": 0.45}

@app.delete("/videos/{video_id}")
async def delete_video(video_id: int):
    with get_db() as conn:
        video = conn.execute("SELECT storage_path, status FROM videos WHERE id = %s", (video_id,)).fetchone()
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
        if video['status'] == 'processing':
            raise HTTPException(status_code=400, detail="Cannot delete a video that is currently processing. Cancel it first.")
        # Delete thumbnails
        thumbs = conn.execute("SELECT thumbnail_path FROM matches WHERE video_id = %s", (video_id,)).fetchall()
        for t in thumbs:
            thumb_path = os.path.join(MATCHES_DIR, t['thumbnail_path'])
            if os.path.exists(thumb_path):
                try: os.remove(thumb_path)
                except OSError: pass
        # Delete video file
        if os.path.exists(video['storage_path']):
            try: os.remove(video['storage_path'])
            except OSError: pass
        conn.execute("DELETE FROM videos WHERE id = %s", (video_id,))
        conn.commit()
    return {"status": "success"}


class BulkVerifyRequest(BaseModel):
    match_ids: list
    status: str
    verified_by: str

@app.post("/videos/{video_id}/matches/bulk-verify")
def bulk_verify_matches(video_id: int, request: BulkVerifyRequest):
    if request.status not in ['confirmed', 'rejected']:
        raise HTTPException(status_code=400, detail="Invalid status")
    if not request.match_ids:
        raise HTTPException(status_code=400, detail="No match IDs provided")

    with get_db() as conn:
        video = conn.execute("SELECT case_id FROM videos WHERE id = %s", (video_id,)).fetchone()
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
        case_id = video['case_id']

        # Batch update
        ids_tuple = tuple(request.match_ids)
        placeholders = ", ".join("%s" for _ in ids_tuple)
        conn.execute(
            f"UPDATE matches SET verification_status = %s, verified_by = %s, verified_at = CURRENT_TIMESTAMP "
            f"WHERE id IN ({placeholders}) AND video_id = %s",
            (request.status, request.verified_by, *ids_tuple, video_id)
        )
        conn.execute(
            "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
            (case_id, video_id, f'bulk_{request.status}', request.verified_by,
             json.dumps({"match_ids": list(ids_tuple), "count": len(ids_tuple)}))
        )
        conn.commit()
    return {"status": "success", "updated": len(request.match_ids)}

class VideoUpdateRequest(BaseModel):
    recording_started_at: Optional[str] = None  # ISO 8601 datetime string

@app.patch("/videos/{video_id}")
async def update_video(video_id: int, request: VideoUpdateRequest):
    with get_db() as conn:
        video = conn.execute("SELECT id FROM videos WHERE id = %s", (video_id,)).fetchone()
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
        if request.recording_started_at is not None:
            conn.execute(
                "UPDATE videos SET recording_started_at = %s WHERE id = %s",
                (request.recording_started_at or None, video_id)
            )
        conn.commit()
    return {"status": "success"}

@app.post("/videos/upload")
async def upload_video(
    file: UploadFile = File(...),
    case_id: Optional[int] = Form(None)
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename")
    
    unique_filename = f"{uuid.uuid4().hex}_{os.path.basename(file.filename)}"
    file_path = os.path.join(UPLOADS_VIDEOS_DIR, unique_filename)
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # Validate with OpenCV instead of ffprobe
        import cv2
        cap = cv2.VideoCapture(file_path)
        if not cap.isOpened():
            raise HTTPException(status_code=400, detail="Unable to read this video file — it may be corrupted or in an unsupported format")
        
        fps = cap.get(cv2.CAP_PROP_FPS)
        frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        cap.release()
        
        if fps <= 0 or frame_count <= 0:
            raise HTTPException(status_code=400, detail="Unable to determine video duration.")
            
        duration = frame_count / fps
        
        # Calculate file SHA256 in chunks
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha256_hash.update(chunk)
        file_sha256 = sha256_hash.hexdigest()
    
        with get_db() as conn:
            # Resolve case_id
            if not case_id:
                legacy = conn.execute("SELECT id FROM cases WHERE name = 'Legacy / Unassigned'").fetchone()
                if not legacy:
                    legacy_cursor = conn.execute("INSERT INTO cases (name, created_by, status) VALUES ('Legacy / Unassigned', 'system', 'closed') RETURNING id")
                    case_id = legacy_cursor.fetchone()['id']
                else:
                    case_id = legacy['id']
    
            cursor = conn.execute(
                "INSERT INTO videos (filename, storage_path, duration_seconds, file_sha256, case_id) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (unique_filename, file_path, duration, file_sha256, case_id)
            )
            video_id = cursor.fetchone()['id']
            
            conn.execute(
                "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
                (case_id, video_id, 'video_uploaded', LOCAL_ACTOR, json.dumps({"filename": unique_filename, "file_sha256": file_sha256}))
            )
            conn.commit()
            
        return {"video_id": video_id, "duration": duration, "filename": unique_filename}
        
    except Exception as e:
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass
        raise e


@app.post("/videos/{video_id}/reference")
async def upload_reference(video_id: int, file: UploadFile = File(...)):
    # Verify video exists and get case_id
    with get_db() as conn:
        video = conn.execute("SELECT id, case_id FROM videos WHERE id = %s", (video_id,)).fetchone()
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
        video_case_id = video['case_id']
    basename = os.path.basename(file.filename)
    unique_ref_filename = f"{video_id}_{uuid.uuid4().hex[:8]}_{basename}"
    file_path = os.path.join(UPLOADS_REF_DIR, unique_ref_filename)
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # Get embedding
        embedding = face_engine.get_reference_embedding(file_path)
            
        if embedding is None:
            raise HTTPException(status_code=400, detail="No face detected in reference image, please upload a clearer photo")
            
        with get_db() as conn:
            cursor = conn.execute(
                "INSERT INTO reference_images (video_id, filename, storage_path, embedding, case_id) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (video_id, file.filename, file_path, json.dumps(embedding.tolist()), video_case_id)
            )
            new_ref_id = cursor.fetchone()['id']
            conn.commit()
            
        return {"status": "success", "reference_id": new_ref_id, "message": "Reference image uploaded"}
        
    except Exception as e:
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass
        raise e

@app.get("/videos/{video_id}/references")
async def get_references(video_id: int):
    with get_db() as conn:
        refs = conn.execute("SELECT id, filename FROM reference_images WHERE video_id = %s", (video_id,)).fetchall()
        return {"references": refs}

@app.delete("/videos/{video_id}/reference/{reference_id}")
async def delete_reference(video_id: int, reference_id: int):
    with get_db() as conn:
        ref = conn.execute("SELECT storage_path FROM reference_images WHERE id = %s AND video_id = %s", (reference_id, video_id)).fetchone()
        if not ref:
            raise HTTPException(status_code=404, detail="Reference not found")
        
        if os.path.exists(ref['storage_path']):
            try:
                os.remove(ref['storage_path'])
            except OSError:
                pass
                
        conn.execute("DELETE FROM reference_images WHERE id = %s", (reference_id,))
        conn.commit()
        return {"status": "success"}

@app.post("/videos/{video_id}/search")
async def start_search(video_id: int):
    with get_db() as conn:
        video = conn.execute("SELECT id, status, case_id FROM videos WHERE id = %s", (video_id,)).fetchone()
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
        
        # We can only start search if pending or failed/cancelled
        if video['status'] in ['processing', 'done']:
            raise HTTPException(status_code=400, detail=f"Video is already {video['status']}")
            
        conn.execute("UPDATE videos SET status = 'processing', processed_frames = 0, cancel_requested = FALSE, error_message = NULL WHERE id = %s", (video_id,))
        # Also clean up previous matches if re-running
        old_matches = conn.execute("SELECT thumbnail_path FROM matches WHERE video_id = %s", (video_id,)).fetchall()
        for m in old_matches:
            old_thumb = os.path.join(MATCHES_DIR, m['thumbnail_path'])
            if os.path.exists(old_thumb):
                try:
                    os.remove(old_thumb)
                except OSError:
                    pass
        conn.execute("DELETE FROM matches WHERE video_id = %s", (video_id,))
        
        conn.execute(
            "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
            (video['case_id'], video_id, 'search_started', LOCAL_ACTOR, '{}')
        )
        conn.commit()
        
    submit_video(video_id)
        
    return {"status": "processing_started"}


@app.get("/videos/{video_id}/status")
async def get_status(video_id: int):
    with get_db() as conn:
        video = conn.execute("""
            SELECT v.status, v.error_message, v.total_frames, v.processed_frames, v.faces_detected, v.faces_rejected, c.name as case_name, c.match_threshold as case_match_threshold 
            FROM videos v
            LEFT JOIN cases c ON v.case_id = c.id
            WHERE v.id = %s
        """, (video_id,)).fetchone()
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
            
        progress_pct = 0
        if video['total_frames'] and video['total_frames'] > 0:
            progress_pct = round((video['processed_frames'] / video['total_frames']) * 100)
            
        return {
            "status": video['status'],
            "progress_pct": progress_pct,
            "error_message": video['error_message'],
            "case_name": video['case_name'],
            "faces_detected": video['faces_detected'] or 0,
            "faces_rejected": video['faces_rejected'] or 0,
            "case_match_threshold": video['case_match_threshold'] if video['case_match_threshold'] is not None else 0.45
        }


@app.get("/videos/{video_id}/matches")
async def get_matches(video_id: int, limit: int = 200, offset: int = 0):
    with get_db() as conn:
        video = conn.execute("SELECT status FROM videos WHERE id = %s", (video_id,)).fetchone()
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")

        if video['status'] != 'done':
            return {"matches": [], "total": 0}

        total_row = conn.execute("SELECT COUNT(id) as c FROM matches WHERE video_id = %s", (video_id,)).fetchone()
        total = total_row['c'] if total_row else 0

        matches = conn.execute(
            "SELECT id, frame_timestamp, confidence_pct, thumbnail_path, verification_status "
            "FROM matches WHERE video_id = %s ORDER BY frame_timestamp ASC LIMIT %s OFFSET %s",
            (video_id, limit, offset)
        ).fetchall()

        return {
            "total": total, "limit": limit, "offset": offset,
            "matches": [
                {
                    "id": match['id'],
                    "timestamp": match['frame_timestamp'],
                    "confidence_pct": round(match['confidence_pct'], 1),
                    "thumbnail_url": f"/matches/{match['thumbnail_path']}",
                    "verification_status": match['verification_status'] or 'unverified'
                } for match in matches
            ]
        }



@app.get("/videos/{video_id}/report")
def generate_report(video_id: int, background_tasks: BackgroundTasks, redacted: bool = False):
    import cv2
    import numpy as np
    from datetime import datetime, timezone
    from .face_engine import face_engine

    with get_db() as conn:
        video = conn.execute("""
            SELECT v.filename, v.storage_path, v.duration_seconds, v.uploaded_at, v.case_id, c.name as case_name,
                   v.faces_detected, v.faces_rejected
            FROM videos v
            LEFT JOIN cases c ON v.case_id = c.id
            WHERE v.id = %s
        """, (video_id,)).fetchone()
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")

        if redacted:
            matches = conn.execute(
                "SELECT id, frame_timestamp, confidence_pct, thumbnail_path, verification_status, embedding "
                "FROM matches WHERE video_id = %s AND verification_status = 'confirmed' ORDER BY frame_timestamp ASC",
                (video_id,)
            ).fetchall()
        else:
            matches = conn.execute(
                "SELECT id, frame_timestamp, confidence_pct, thumbnail_path, verification_status "
                "FROM matches WHERE video_id = %s ORDER BY frame_timestamp ASC",
                (video_id,)
            ).fetchall()

    # ── Colour palette ────────────────────────────────────────────────────────
    COL_DARK      = colors.HexColor('#0d1117')
    COL_NAVY      = colors.HexColor('#161b22')
    COL_ACCENT    = colors.HexColor('#2f81f7')
    COL_SUCCESS   = colors.HexColor('#3fb950')
    COL_DANGER    = colors.HexColor('#f85149')
    COL_WARNING   = colors.HexColor('#d29922')
    COL_TEXT      = colors.HexColor('#f0f6fc')
    COL_MUTED     = colors.HexColor('#8b949e')
    COL_BORDER    = colors.HexColor('#30363d')
    COL_ROW_ALT   = colors.HexColor('#1c2333')
    COL_ROW_BASE  = colors.HexColor('#161b22')
    WHITE         = colors.white

    # ── Custom paragraph styles ───────────────────────────────────────────────
    def make_style(name, parent='Normal', **kwargs):
        base = getSampleStyleSheet()[parent]
        return ParagraphStyle(name, parent=base, **kwargs)

    style_normal   = make_style('FT_Normal',   fontSize=9,  textColor=COL_MUTED,  leading=14)
    style_heading  = make_style('FT_Heading',  fontSize=11, textColor=COL_TEXT,   fontName='Helvetica-Bold', leading=16)
    style_subhead  = make_style('FT_Sub',      fontSize=8,  textColor=COL_MUTED,  fontName='Helvetica', leading=12, spaceAfter=4)
    style_monospaced = make_style('FT_Mono',   fontSize=8,  textColor=COL_ACCENT, fontName='Courier', leading=12)
    style_center   = make_style('FT_Center',   fontSize=9,  textColor=COL_MUTED,  alignment=TA_CENTER, leading=14)
    style_footer   = make_style('FT_Footer',   fontSize=7,  textColor=COL_MUTED,  alignment=TA_CENTER, leading=10)
    style_title_big = make_style('FT_TitleBig', fontSize=22, textColor=WHITE,     fontName='Helvetica-Bold', leading=28)
    style_title_sub = make_style('FT_TitleSub', fontSize=11, textColor=COL_ACCENT, leading=16)
    style_label    = make_style('FT_Label',    fontSize=7,  textColor=COL_MUTED,  fontName='Helvetica-Bold', spaceAfter=0, leading=10, textTransform='uppercase')

    # ── Per-page header/footer callback ─────────────────────────────────────
    generated_at = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    report_label = 'REDACTED — LAW ENFORCEMENT ONLY' if redacted else 'OFFICIAL INVESTIGATIVE REPORT'

    def draw_page(canv, doc):
        w, h = letter
        canv.saveState()

        # ── Top accent strip ─────────────────────────────────────────────────
        canv.setFillColor(COL_DARK)
        canv.rect(0, h - 38, w, 38, fill=1, stroke=0)
        canv.setFillColor(COL_ACCENT)
        canv.rect(0, h - 41, w, 3, fill=1, stroke=0)

        # Logo text + report label
        canv.setFillColor(WHITE)
        canv.setFont('Helvetica-Bold', 13)
        canv.drawString(0.55 * inch, h - 26, '🎯 FaceTrack')

        canv.setFillColor(COL_MUTED)
        canv.setFont('Helvetica', 8)
        canv.drawRightString(w - 0.55 * inch, h - 22, report_label)

        # ── Bottom footer strip ───────────────────────────────────────────────
        canv.setFillColor(COL_DARK)
        canv.rect(0, 0, w, 30, fill=1, stroke=0)
        canv.setFillColor(COL_ACCENT)
        canv.rect(0, 30, w, 1, fill=1, stroke=0)

        canv.setFillColor(COL_MUTED)
        canv.setFont('Helvetica', 7)
        canv.drawString(0.55 * inch, 11, f'Generated: {generated_at}  |  Video ID: {video_id}  |  Case: {video["case_name"] or "Unassigned"}')
        canv.drawRightString(w - 0.55 * inch, 11, f'Page {doc.page}')

        canv.restoreState()

    # ── File setup ───────────────────────────────────────────────────────────
    pdf_filename = f"report_{video_id}_{uuid.uuid4().hex[:8]}.pdf"
    if redacted:
        pdf_filename = "redacted_" + pdf_filename
    pdf_path = os.path.join(BASE_DIR, pdf_filename)

    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=letter,
        title="FaceTrack Report HMAC_PLACEHOLDER_" + "0" * 64,
        author="FaceTrack Intelligence System",
        subject=f"Face Match Report – Video ID {video_id}",
        topMargin=0.85 * inch,
        bottomMargin=0.65 * inch,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
    )

    story = []
    page_w = letter[0] - 1.1 * inch  # usable width

    # ─────────────────────────────────────────────────────────────────────────
    # COVER SECTION — dark banner with case name
    # ─────────────────────────────────────────────────────────────────────────
    cover_inner_w = page_w

    redacted_prefix = '<font color="#f85149">[REDACTED] </font>' if redacted else ''
    cover_data = [[
        Paragraph(
            f'{redacted_prefix}Face Match Report',
            style_title_big
        )
    ]]
    cover_table = Table(cover_data, colWidths=[cover_inner_w])
    cover_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COL_DARK),
        ('TOPPADDING',    (0, 0), (-1, -1), 24),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING',   (0, 0), (-1, -1), 18),
        ('RIGHTPADDING',  (0, 0), (-1, -1), 18),
        ('ROUNDEDCORNERS', [8]),
    ]))
    story.append(cover_table)

    story.append(Spacer(1, 4))

    # Sub-line in accent colour
    sub_data = [[Paragraph(
        f'Case: <b>{video["case_name"] or "Unassigned"}</b>  ·  Video: {video["filename"]}',
        style_title_sub
    )]]
    sub_table = Table(sub_data, colWidths=[cover_inner_w])
    sub_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COL_NAVY),
        ('TOPPADDING',    (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('LEFTPADDING',   (0, 0), (-1, -1), 18),
        ('RIGHTPADDING',  (0, 0), (-1, -1), 18),
        ('ROUNDEDCORNERS', [6]),
    ]))
    story.append(sub_table)
    story.append(Spacer(1, 16))

    # ─────────────────────────────────────────────────────────────────────────
    # SUMMARY STATS TABLE
    # ─────────────────────────────────────────────────────────────────────────
    confirmed_count = sum(1 for m in matches if m['verification_status'] == 'confirmed')
    rejected_count  = sum(1 for m in matches if m['verification_status'] == 'rejected')
    unverified_count = len(matches) - confirmed_count - rejected_count
    duration_str = f"{video['duration_seconds']:.1f}s" if video['duration_seconds'] else 'N/A'
    faces_det = video['faces_detected'] or 0
    faces_rej = video['faces_rejected'] or 0

    def stat_cell(label_text, value_text, val_color=COL_TEXT):
        return [
            Paragraph(label_text, style_label),
            Paragraph(f'<font color="{val_color.hexval() if hasattr(val_color,"hexval") else "#f0f6fc"}">{value_text}</font>', style_heading)
        ]

    summary_rows = [
        [
            Table([[Paragraph('TOTAL MATCHES', style_label)], [Paragraph(str(len(matches)), style_heading)]], colWidths=[page_w/5]),
            Table([[Paragraph('CONFIRMED', style_label)], [Paragraph(str(confirmed_count), make_style('c_conf', fontSize=11, textColor=COL_SUCCESS, fontName='Helvetica-Bold', leading=16))]], colWidths=[page_w/5]),
            Table([[Paragraph('REJECTED', style_label)], [Paragraph(str(rejected_count), make_style('c_rej', fontSize=11, textColor=COL_DANGER, fontName='Helvetica-Bold', leading=16))]], colWidths=[page_w/5]),
            Table([[Paragraph('UNVERIFIED', style_label)], [Paragraph(str(unverified_count), make_style('c_unv', fontSize=11, textColor=COL_WARNING, fontName='Helvetica-Bold', leading=16))]], colWidths=[page_w/5]),
            Table([[Paragraph('DURATION', style_label)], [Paragraph(duration_str, style_heading)]], colWidths=[page_w/5]),
        ]
    ]

    summary_table = Table(summary_rows, colWidths=[page_w / 5] * 5)
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COL_NAVY),
        ('TOPPADDING',    (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('LEFTPADDING',   (0, 0), (-1, -1), 12),
        ('RIGHTPADDING',  (0, 0), (-1, -1), 12),
        ('LINEAFTER', (0, 0), (3, 0), 1, COL_BORDER),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROUNDEDCORNERS', [6]),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 8))

    # Faces detected / rejected row
    meta_rows = [[
        Paragraph(f'<b>Faces Detected:</b> {faces_det}', style_normal),
        Paragraph(f'<b>Faces Rejected (low quality):</b> {faces_rej}', style_normal),
        Paragraph(f'<b>Generated:</b> {generated_at}', style_normal),
    ]]
    meta_table = Table(meta_rows, colWidths=[page_w / 3] * 3)
    meta_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COL_DARK),
        ('TOPPADDING',    (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ('LEFTPADDING',   (0, 0), (-1, -1), 12),
        ('RIGHTPADDING',  (0, 0), (-1, -1), 12),
        ('LINEAFTER', (0, 0), (1, 0), 0.5, COL_BORDER),
        ('ROUNDEDCORNERS', [4]),
    ]))
    story.append(meta_table)

    if redacted:
        story.append(Spacer(1, 6))
        redacted_note_data = [[Paragraph(
            '⚠️  This report has been redacted. Only confirmed matches are included. '
            'All bystander faces have been blurred to protect privacy.',
            make_style('redact_note', fontSize=8, textColor=COL_WARNING, leading=13)
        )]]
        rn_table = Table(redacted_note_data, colWidths=[page_w])
        rn_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#2a2000')),
            ('TOPPADDING',    (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('LEFTPADDING',   (0, 0), (-1, -1), 12),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 12),
            ('LINEAFTER',  (0, 0), (-1, -1), 0, COL_BORDER),
            ('LINEBEFORE', (0, 0), (-1, -1), 3, COL_WARNING),
        ]))
        story.append(rn_table)

    story.append(Spacer(1, 16))

    # ─────────────────────────────────────────────────────────────────────────
    # SECTION DIVIDER
    # ─────────────────────────────────────────────────────────────────────────
    story.append(Paragraph('MATCH DETAILS', style_label))
    story.append(HRFlowable(width=page_w, thickness=1, color=COL_BORDER, spaceAfter=8, spaceBefore=4))

    # ─────────────────────────────────────────────────────────────────────────
    # COLUMN HEADER ROW
    # ─────────────────────────────────────────────────────────────────────────
    def hdr(text):
        return Paragraph(text, make_style(f'hdr_{text}', fontSize=7, textColor=COL_MUTED, fontName='Helvetica-Bold',
                                          leading=10, textTransform='uppercase'))

    col_widths = [0.85*inch, 1.15*inch, 1.05*inch, 0.85*inch, page_w - 0.85*inch - 1.15*inch - 1.05*inch - 0.85*inch]
    header_row = [hdr('#'), hdr('Timestamp'), hdr('Confidence'), hdr('Status'), hdr('Thumbnail')]
    hdr_table = Table([header_row], colWidths=col_widths)
    hdr_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COL_DARK),
        ('TOPPADDING',    (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING',   (0, 0), (-1, -1), 8),
        ('RIGHTPADDING',  (0, 0), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LINEBELOW', (0, 0), (-1, -1), 1, COL_BORDER),
    ]))
    story.append(hdr_table)

    # ─────────────────────────────────────────────────────────────────────────
    # MATCH ROWS
    # ─────────────────────────────────────────────────────────────────────────
    cap = None
    if redacted:
        cap = cv2.VideoCapture(video['storage_path'])

    temp_files_to_clean = []
    thumb_col_w = col_widths[-1]

    for idx, match in enumerate(matches):
        img_path_for_pdf = None
        desc_extra = ''

        vstatus = match['verification_status'] or 'unverified'

        # Status pill colour
        if vstatus == 'confirmed':
            pill_bg, pill_fg, pill_text = '#0d2818', '#3fb950', '✓ CONFIRMED'
        elif vstatus == 'rejected':
            pill_bg, pill_fg, pill_text = '#2d0f0f', '#f85149', '✗ REJECTED'
        else:
            pill_bg, pill_fg, pill_text = '#1a1a0f', '#d29922', '⏳ UNVERIFIED'

        # Thumbnail
        if redacted:
            try:
                cap.set(cv2.CAP_PROP_POS_MSEC, match['frame_timestamp'] * 1000)
                ret, frame = cap.read()
                if ret and frame is not None:
                    faces = face_engine.detect_faces(frame)
                    match_embedding = np.array(json.loads(match['embedding']), dtype=np.float32)
                    found_target = False
                    for face in faces:
                        sim = float(face_engine.compute_similarity(face.embedding, match_embedding))
                        if sim > 0.95:
                            found_target = True
                        else:
                            bbox = face.bbox.astype(int)
                            x1, y1, x2, y2 = max(0, bbox[0]), max(0, bbox[1]), min(frame.shape[1], bbox[2]), min(frame.shape[0], bbox[3])
                            face_crop = frame[y1:y2, x1:x2]
                            if face_crop.size > 0:
                                blurred_face = cv2.GaussianBlur(face_crop, (99, 99), 30)
                                frame[y1:y2, x1:x2] = blurred_face
                    if found_target:
                        temp_img_path = os.path.join(BASE_DIR, f"temp_redacted_{match['id']}_{uuid.uuid4().hex[:4]}.jpg")
                        cv2.imwrite(temp_img_path, frame)
                        img_path_for_pdf = temp_img_path
                        temp_files_to_clean.append(temp_img_path)
                    else:
                        desc_extra = '⚠️ Frame could not be re-verified for redaction.'
                else:
                    desc_extra = '⚠️ Frame could not be read from video.'
            except Exception as e:
                desc_extra = f'⚠️ Error during redaction: {str(e)}'
        else:
            thumb_abs = os.path.join(MATCHES_DIR, match['thumbnail_path'])
            if os.path.exists(thumb_abs):
                img_path_for_pdf = thumb_abs

        # Thumbnail cell
        if img_path_for_pdf:
            thumb_h = 0.65 * inch if not redacted else (thumb_col_w * 9 / 16)
            thumb_w = thumb_h if not redacted else thumb_col_w
            thumb_img = Image(img_path_for_pdf, width=thumb_w, height=thumb_h)
            thumb_cell = thumb_img
        else:
            thumb_cell = Paragraph('<i>No image</i>', style_center)

        # Confidence bar (drawn as coloured inner table)
        conf_pct = float(match['confidence_pct'])
        bar_total_w = 0.95 * inch
        bar_filled_w = bar_total_w * conf_pct / 100
        bar_empty_w  = bar_total_w - bar_filled_w
        if bar_filled_w > 0 and bar_empty_w > 0:
            bar_table = Table([[''  , '']], colWidths=[bar_filled_w, bar_empty_w])
        elif bar_filled_w <= 0:
            bar_table = Table([['']],      colWidths=[bar_total_w])
        else:
            bar_table = Table([['']],      colWidths=[bar_total_w])

        bar_col = COL_SUCCESS if conf_pct >= 70 else COL_WARNING if conf_pct >= 50 else COL_DANGER
        bar_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), bar_col) if bar_filled_w > 0 else ('BACKGROUND', (0, 0), (0, 0), COL_BORDER),
            ('BACKGROUND', (1, 0), (1, 0), COL_BORDER) if bar_empty_w > 0 else ('BACKGROUND', (0, 0), (0, 0), bar_col),
            ('TOPPADDING',    (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
            ('LEFTPADDING',   (0, 0), (-1, -1), 0),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 0),
            ('ROUNDEDCORNERS', [2]),
        ]))

        conf_cell_inner = Table([
            [Paragraph(f'<font color="{bar_col.hexval() if hasattr(bar_col,"hexval") else "#3fb950"}">'
                       f'<b>{conf_pct:.1f}%</b></font>',
                       make_style(f'conf_{idx}', fontSize=10, fontName='Helvetica-Bold', leading=14))],
            [bar_table],
        ], colWidths=[col_widths[2] - 16])
        conf_cell_inner.setStyle(TableStyle([
            ('TOPPADDING',    (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ('LEFTPADDING',   (0, 0), (-1, -1), 0),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 0),
        ]))

        # Status pill
        pill_para = Paragraph(
            f'<font color="{pill_fg}">{pill_text}</font>',
            make_style(f'pill_{idx}', fontSize=7, fontName='Helvetica-Bold', alignment=TA_CENTER, leading=10)
        )
        pill_table = Table([[pill_para]], colWidths=[col_widths[3] - 12])
        pill_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(pill_bg)),
            ('TOPPADDING',    (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING',   (0, 0), (-1, -1), 4),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 4),
            ('ROUNDEDCORNERS', [4]),
        ]))

        # Timestamp
        mins = int(match['frame_timestamp']) // 60
        secs = int(match['frame_timestamp']) % 60
        ts_str = f'{mins}:{secs:02d}'
        ts_para = Paragraph(
            f'<font name="Courier" size="10"><b>{ts_str}</b></font><br/>'
            f'<font size="7" color="#8b949e">{match["frame_timestamp"]:.2f}s</font>',
            style_normal
        )

        row_data = [
            Paragraph(f'<font size="9" color="#8b949e"><b>#{idx+1:02d}</b></font>', style_center),
            ts_para,
            conf_cell_inner,
            pill_table,
            thumb_cell,
        ]

        row_bg = COL_ROW_ALT if idx % 2 == 0 else COL_ROW_BASE
        match_table = Table([row_data], colWidths=col_widths)
        match_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), row_bg),
            ('TOPPADDING',    (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('LEFTPADDING',   (0, 0), (-1, -1), 8),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 8),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LINEBELOW', (0, 0), (-1, -1), 0.5, COL_BORDER),
        ]))

        extra_paras = []
        if desc_extra:
            extra_paras.append(Paragraph(desc_extra, make_style(f'extra_{idx}', fontSize=7, textColor=COL_WARNING, leading=11)))

        story.append(KeepTogether([match_table] + extra_paras))

    if cap:
        cap.release()

    # ─────────────────────────────────────────────────────────────────────────
    # INTEGRITY SIGNATURE SECTION
    # ─────────────────────────────────────────────────────────────────────────
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width=page_w, thickness=1, color=COL_BORDER, spaceAfter=8))
    story.append(Paragraph('CHAIN OF CUSTODY', style_label))
    story.append(Spacer(1, 6))

    sig_rows = [
        [
            Paragraph('<b>HMAC-SHA256 Signature</b>', style_normal),
            Paragraph('HMAC_PLACEHOLDER_' + '0' * 64, style_monospaced),
        ],
        [
            Paragraph('<b>Report Generated</b>', style_normal),
            Paragraph(generated_at, style_normal),
        ],
        [
            Paragraph('<b>Video ID</b>', style_normal),
            Paragraph(str(video_id), style_normal),
        ],
        [
            Paragraph('<b>Case</b>', style_normal),
            Paragraph(video['case_name'] or 'Unassigned / Legacy', style_normal),
        ],
    ]
    sig_table = Table(sig_rows, colWidths=[1.5 * inch, page_w - 1.5 * inch])
    sig_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), COL_DARK),
        ('BACKGROUND', (1, 0), (1, -1), COL_NAVY),
        ('TOPPADDING',    (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ('LEFTPADDING',   (0, 0), (-1, -1), 10),
        ('RIGHTPADDING',  (0, 0), (-1, -1), 10),
        ('LINEBELOW', (0, 0), (-1, -2), 0.5, COL_BORDER),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(sig_table)

    # ─────────────────────────────────────────────────────────────────────────
    # BUILD PDF
    # ─────────────────────────────────────────────────────────────────────────
    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)

    # Cleanup temporary images
    for tmp_file in temp_files_to_clean:
        if os.path.exists(tmp_file):
            try: os.remove(tmp_file)
            except OSError: pass

    # HMAC Signing Phase
    with open(pdf_path, 'rb') as f:
        pdf_bytes = f.read()

    placeholder = b'HMAC_PLACEHOLDER_' + b'0' * 64
    if placeholder in pdf_bytes:
        hex_sig = hmac.new(FACETRACK_HMAC_SECRET_BYTES, pdf_bytes, hashlib.sha256).hexdigest()
        pdf_bytes = pdf_bytes.replace(placeholder, b'HMAC_SIGNATURE_' + hex_sig.encode('ascii'))
        with open(pdf_path, 'wb') as f:
            f.write(pdf_bytes)
    else:
        hex_sig = 'un-signable'

    background_tasks.add_task(os.remove, pdf_path)

    action_log = 'redacted_report_exported' if redacted else 'report_exported'
    with get_db() as conn:
        conn.execute(
            "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
            (video['case_id'], video_id, action_log, LOCAL_ACTOR, json.dumps({"pdf_filename": os.path.basename(pdf_path), "signature": hex_sig}))
        )
        conn.commit()

    return FileResponse(pdf_path, media_type='application/pdf', filename=os.path.basename(pdf_path))

@app.post("/videos/{video_id}/cancel")
async def cancel_search(video_id: int):
    with get_db() as conn:
        video = conn.execute("SELECT status, case_id FROM videos WHERE id = %s", (video_id,)).fetchone()
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
            
        if video['status'] != 'processing':
            raise HTTPException(status_code=400, detail="Video is not currently processing")
            
        updated = conn.execute(
            "UPDATE videos SET cancel_requested = TRUE WHERE id = %s AND status = 'processing' RETURNING id",
            (video_id,),
        ).fetchone()
        if not updated:
            raise HTTPException(status_code=400, detail="Video is not currently processing")
        
        conn.execute(
            "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
            (video['case_id'], video_id, 'search_cancelled', LOCAL_ACTOR, '{}')
        )
        conn.commit()
    return {"status": "cancel_requested"}

@app.websocket("/ws/videos/{video_id}")
async def websocket_endpoint(websocket: WebSocket, video_id: int):
    await websocket.accept()
    queue = await subscribe(video_id)
    try:
        while True:
            await websocket.send_text(await queue.get())
    except WebSocketDisconnect:
        pass
    finally:
        await unsubscribe(video_id, queue)


@app.get("/cases/{case_id}/timeline")
async def get_case_timeline(case_id: int):
    with get_db() as conn:
        case = conn.execute("SELECT id FROM cases WHERE id = %s", (case_id,)).fetchone()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        
        matches = conn.execute("""
            SELECT m.id, m.video_id, m.reference_image_id, m.frame_timestamp, m.confidence_pct,
                   m.thumbnail_path, m.verification_status, m.verified_by, m.verified_at,
                   v.filename as video_filename
            FROM matches m
            JOIN videos v ON m.video_id = v.id
            WHERE v.case_id = %s AND m.verification_status = 'confirmed'
            ORDER BY m.frame_timestamp ASC
        """, (case_id,)).fetchall()

        return {
            "note": "Limitation: Timeline sorting relies on internal video timestamps, which may not be synchronized real-world times across different video files.",
            "matches": [
                {
                    "id": m['id'],
                    "video_id": m['video_id'],
                    "video_filename": m['video_filename'],
                    "frame_timestamp": m['frame_timestamp'],
                    "confidence_pct": round(float(m['confidence_pct']), 1),
                    "verification_status": m['verification_status'],
                    "verified_by": m['verified_by'],
                    "verified_at": isoformat(m['verified_at']) if m['verified_at'] else None,
                    "thumbnail_url": f"/matches/{m['thumbnail_path']}",
                }
                for m in matches
            ]
        }


@app.get("/cases/{case_id}/matches.csv")
def export_case_matches(case_id: int):
    with get_db() as conn:
        case = conn.execute(
            "SELECT id, name FROM cases WHERE id = %s", (case_id,)
        ).fetchone()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        rows = conn.execute("""
            SELECT v.id AS video_id, v.filename, v.status AS video_status,
                   m.id AS match_id, m.frame_timestamp, m.confidence_pct,
                   m.verification_status, m.verified_by, m.verified_at,
                   m.quality_score
            FROM videos v
            LEFT JOIN matches m ON m.video_id = v.id
            WHERE v.case_id = %s
            ORDER BY v.uploaded_at DESC, m.frame_timestamp ASC
        """, (case_id,)).fetchall()

    content = case_matches_csv(case_id, case["name"], rows)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="facetrack-case-{case_id}-matches.csv"'},
    )


@app.get("/cases/{case_id}/audit-log")
async def get_audit_log(case_id: int, limit: int = 100, offset: int = 0):
    with get_db() as conn:
        case = conn.execute("SELECT id FROM cases WHERE id = %s", (case_id,)).fetchone()
        if not case:
            raise HTTPException(status_code=404, detail="Case not found")
        total_row = conn.execute("SELECT COUNT(id) as c FROM audit_log WHERE case_id = %s", (case_id,)).fetchone()
        total = total_row['c'] if total_row else 0
        logs = conn.execute("""
            SELECT a.id, a.video_id, a.action, a.actor, a.timestamp, a.metadata, v.filename as video_filename
            FROM audit_log a
            LEFT JOIN videos v ON a.video_id = v.id
            WHERE a.case_id = %s
            ORDER BY a.timestamp DESC
            LIMIT %s OFFSET %s
        """, (case_id, limit, offset)).fetchall()

    for log in logs:
        log['timestamp'] = isoformat(log['timestamp']) if log['timestamp'] else None

    return {"audit_log": logs, "total": total, "limit": limit, "offset": offset}

@app.post("/reports/verify")
async def verify_report(file: UploadFile = File(...)):
    pdf_bytes = await file.read()
    
    # 1. Search for signature
    sig_match = re.search(b"HMAC_SIGNATURE_([a-f0-9]{64})", pdf_bytes)
    if not sig_match:
        return {"verified": False, "reason": "No valid HMAC signature found in PDF"}
        
    extracted_sig = sig_match.group(1).decode('ascii')
    
    # 2. Replace signature with placeholder exactly to restore original state
    placeholder = b"HMAC_PLACEHOLDER_" + b"0"*64
    original_pdf_bytes = pdf_bytes.replace(sig_match.group(0), placeholder)
    
    # 3. Recompute HMAC
    recomputed_sig = hmac.new(FACETRACK_HMAC_SECRET_BYTES, original_pdf_bytes, hashlib.sha256).hexdigest()
    
    # 4. Compare
    if hmac.compare_digest(extracted_sig, recomputed_sig):
        return {"verified": True}
    else:
        return {"verified": False, "reason": "Signature mismatch (file tampered or generated with different key)"}
