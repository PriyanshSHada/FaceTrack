import os
import cv2
import numpy as np
import redis
import json
from celery.exceptions import SoftTimeLimitExceeded
from .models import get_db
from .face_engine import face_engine
from .celery_app import celery_app

# Set up synchronous redis client for the Celery worker to push events to FastAPI
redis_client = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)

MATCH_THRESHOLD = 0.45
MOTION_THRESHOLD = 5000  # Pixels changed
FALLBACK_SECONDS = 10.0  # Process a frame at least every 10 seconds
# --- QUALITY FILTERING CONSTANTS ---
# Minimum face size in pixels (width or height). 40x40 is chosen because anything 
# smaller lacks the structural detail for InsightFace to extract a reliable 512D embedding.
MIN_FACE_SIZE = 40

# Variance of the Laplacian (edge sharpness). 22.0 is chosen as a good middle ground 
# for video analysis to tolerate natural motion blur (walking, turning) without 
# allowing completely smeared frames. (Standard still photography threshold is often >50.0).
BLUR_THRESHOLD = 22.0
TIME_PROXIMITY_WINDOW = 3.0
APPEARANCE_SIMILARITY_THRESHOLD = 0.60


def _publish_event(video_id: int, event_type: str, payload: dict):
    try:
        msg = {"type": event_type}
        msg.update(payload)
        redis_client.publish(f"video_progress_{video_id}", json.dumps(msg))
    except Exception as e:
        print(f"Redis publish error for video {video_id}:", e)

@celery_app.task(bind=True, soft_time_limit=3600, time_limit=3660)
def process_video_task(self, video_id: int):
    with get_db() as conn:
        video = conn.execute("""
            SELECT v.*, c.match_threshold as case_match_threshold 
            FROM videos v 
            LEFT JOIN cases c ON v.case_id = c.id 
            WHERE v.id = %s
        """, (video_id,)).fetchone()
        if not video:
            return
            
        case_match_threshold = float(video['case_match_threshold']) if video['case_match_threshold'] is not None else MATCH_THRESHOLD
        print(f"[MultiRef] Video {video_id}: Using case match_threshold = {case_match_threshold:.3f}")
        
        # Load ALL reference images for this video (Option B: compare against each independently)
        ref_rows = conn.execute(
            "SELECT id, embedding FROM reference_images WHERE video_id = %s", (video_id,)
        ).fetchall()
        if not ref_rows:
            conn.execute("UPDATE videos SET status = 'failed', error_message = %s WHERE id = %s",
                        ("No reference images uploaded", video_id))
            conn.commit()
            _publish_event(video_id, "failed", {"error_message": "No reference images uploaded"})
            return

        # Pre-load embeddings into memory as numpy arrays — do this ONCE, not per frame
        references = []
        for row in ref_rows:
            emb = row['embedding']
            if hasattr(emb, 'to_numpy'):
                emb = emb.to_numpy()
            if emb.dtype != np.float32:
                emb = emb.astype(np.float32)
            references.append({'id': row['id'], 'embedding': emb})

        print(f"[MultiRef] Video {video_id}: loaded {len(references)} reference(s) — ids: {[r['id'] for r in references]}")

        video_path = video['storage_path']
        
        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                raise Exception("Cannot open video file")
                
            fps = cap.get(cv2.CAP_PROP_FPS)
            if fps <= 0: fps = 30.0
            
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            if total_frames <= 0: total_frames = 1
            
            conn.execute("UPDATE videos SET total_frames = %s WHERE id = %s", (total_frames, video_id))
            conn.commit()

            # We evaluate 3 candidates per second for motion
            base_rate = 3.0
            step = max(1, int(round(fps / base_rate)))
            
            frame_idx = 0
            
            prev_gray = None
            last_processed_timestamp = -999.0
            last_seen_timestamp = -999.0
            last_match_score = -1.0
            last_match_id = None
            last_match_embedding = None
            
            matches_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "matches")
            os.makedirs(matches_dir, exist_ok=True)
            
            batch_updates = 0
            total_faces_count = 0
            rejected_faces_count = 0
            
            candidate_frames_extracted = 0
            frames_with_motion = 0
            frames_skipped = 0
            
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break
                    
                # a. Cancel check periodically (every 30 frames roughly)
                if frame_idx % 30 == 0:
                    current_video_state = conn.execute("SELECT cancel_requested FROM videos WHERE id = %s", (video_id,)).fetchone()
                    if current_video_state and current_video_state['cancel_requested']:
                        conn.execute("UPDATE videos SET status = 'cancelled' WHERE id = %s", (video_id,))
                        conn.commit()
                        cap.release()
                        _publish_event(video_id, "cancelled", {})
                        return # Exit immediately
                
                # Check if it's a candidate frame
                if frame_idx % step == 0:
                    candidate_frames_extracted += 1
                    timestamp = frame_idx / fps
                    
                    # 1. Motion Scoring
                    small_frame = cv2.resize(frame, (320, 240))
                    gray = cv2.cvtColor(small_frame, cv2.COLOR_BGR2GRAY)
                    gray = cv2.GaussianBlur(gray, (21, 21), 0)
                    
                    has_motion = False
                    if prev_gray is None:
                        has_motion = True # Always process the very first candidate
                    else:
                        diff = cv2.absdiff(prev_gray, gray)
                        thresh = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)[1]
                        motion_pixels = cv2.countNonZero(thresh)
                        if motion_pixels > MOTION_THRESHOLD:
                            has_motion = True
                    
                    # Fallback timer
                    if not has_motion and (timestamp - last_processed_timestamp) >= FALLBACK_SECONDS:
                        has_motion = True
                        
                    if has_motion:
                        frames_with_motion += 1
                        prev_gray = gray
                        last_processed_timestamp = timestamp
                        
                        # b. Detect faces
                        faces = face_engine.detect_faces(frame)
                        
                        best_similarity = -1.0
                        best_face = None
                        best_blur_score = None
                        winning_ref_id = None
                        
                        # c. Compare each detected face against ALL references (Option B)
                        for face in faces:
                            total_faces_count += 1
                            
                            # 1. Quality Filtering
                            bbox = face.bbox.astype(int)
                            width = bbox[2] - bbox[0]
                            height = bbox[3] - bbox[1]
                            
                            if width < MIN_FACE_SIZE or height < MIN_FACE_SIZE:
                                rejected_faces_count += 1
                                continue
                                
                            face_crop = frame[max(0, bbox[1]):min(frame.shape[0], bbox[3]), max(0, bbox[0]):min(frame.shape[1], bbox[2])]
                            if face_crop.size == 0:
                                rejected_faces_count += 1
                                continue
                                
                            blur_score = float(cv2.Laplacian(cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
                            if blur_score < BLUR_THRESHOLD:
                                rejected_faces_count += 1
                                continue
                            
                            # 2. Compare against EACH reference in memory — take the best
                            for ref in references:
                                similarity = float(face_engine.compute_similarity(face.embedding, ref['embedding']))
                                if similarity >= case_match_threshold and similarity > best_similarity:
                                    best_similarity = similarity
                                    best_face = face
                                    best_blur_score = blur_score
                                    winning_ref_id = ref['id']
                                
                            if best_face is not None:
                                # 4. Confidence scaling
                                confidence_pct = max(0.0, min(100.0, (best_similarity - case_match_threshold) / (1.0 - case_match_threshold) * 100))
                                
                                # 5. Crop thumbnail
                                bbox = best_face.bbox.astype(int)
                                margin = 20
                                h, w = frame.shape[:2]
                                x1 = max(0, bbox[0] - margin)
                                y1 = max(0, bbox[1] - margin)
                                x2 = min(w, bbox[2] + margin)
                                y2 = min(h, bbox[3] + margin)
                                
                                crop = frame[y1:y2, x1:x2]
                                thumb_filename = f"match_{video_id}_{timestamp:.1f}.jpg"
                                thumb_path = os.path.join(matches_dir, thumb_filename)
                                if crop.size > 0:
                                    cv2.imwrite(thumb_path, crop)
                                
                                print(f"[MultiRef] Match at {timestamp:.1f}s — similarity={best_similarity:.3f}, winning_ref_id={winning_ref_id}")
                                
                                # 3. De-duplication / Appearance Clustering rule
                                is_same_appearance = False
                                if last_match_id is not None and (timestamp - last_seen_timestamp) <= TIME_PROXIMITY_WINDOW:
                                    if last_match_embedding is not None:
                                        cluster_sim = face_engine.compute_similarity(best_face.embedding, last_match_embedding)
                                        print(f"[Clustering] Consecutive similarity at {timestamp:.1f}s: {cluster_sim:.3f}")
                                        if cluster_sim >= APPEARANCE_SIMILARITY_THRESHOLD:
                                            is_same_appearance = True
                                
                                if is_same_appearance:
                                    last_seen_timestamp = timestamp
                                    if best_similarity > last_match_score:
                                        old_match = conn.execute("SELECT thumbnail_path FROM matches WHERE id = %s", (last_match_id,)).fetchone()
                                        if old_match:
                                            old_thumb_path = os.path.join(matches_dir, old_match['thumbnail_path'])
                                            if os.path.exists(old_thumb_path):
                                                try: os.remove(old_thumb_path)
                                                except OSError: pass
                                                
                                        conn.execute(
                                            "UPDATE matches SET confidence_pct = %s, thumbnail_path = %s, frame_timestamp = %s, quality_score = %s, embedding = %s::vector, reference_image_id = %s WHERE id = %s",
                                            (confidence_pct, thumb_filename, timestamp, best_blur_score, str(best_face.embedding.tolist()), winning_ref_id, last_match_id)
                                        )
                                        last_match_score = best_similarity
                                        
                                        _publish_event(video_id, "match_update", {
                                            "match": {
                                                "id": last_match_id,
                                                "timestamp": timestamp,
                                                "confidence_pct": round(confidence_pct, 1),
                                                "thumbnail_url": f"/matches/{thumb_filename}",
                                                "verification_status": "unverified",
                                                "reference_id": winning_ref_id
                                            }
                                        })
                                    last_match_embedding = best_face.embedding
                                else:
                                    cursor = conn.execute(
                                        "INSERT INTO matches (video_id, reference_image_id, frame_timestamp, confidence_pct, thumbnail_path, quality_score, embedding) VALUES (%s, %s, %s, %s, %s, %s, %s::vector) RETURNING id",
                                        (video_id, winning_ref_id, timestamp, confidence_pct, thumb_filename, best_blur_score, str(best_face.embedding.tolist()))
                                    )
                                    last_match_id = cursor.fetchone()['id']
                                    last_match_score = best_similarity
                                    last_seen_timestamp = timestamp
                                    last_match_embedding = best_face.embedding
                                    
                                    _publish_event(video_id, "match", {
                                        "match": {
                                            "id": last_match_id,
                                            "timestamp": timestamp,
                                            "confidence_pct": round(confidence_pct, 1),
                                            "thumbnail_url": f"/matches/{thumb_filename}",
                                            "verification_status": "unverified",
                                            "reference_id": winning_ref_id
                                        }
                                    })
                                conn.commit()
                    else:
                        frames_skipped += 1

                frame_idx += 1
                batch_updates += 1
                
                # e. Update progress to DB (batch every 30 frames to avoid DB spam)
                if batch_updates >= 30:
                    conn.execute("UPDATE videos SET processed_frames = %s WHERE id = %s", (frame_idx, video_id))
                    conn.commit()
                    batch_updates = 0
                    
                    progress_pct = round((frame_idx / total_frames) * 100) if total_frames > 0 else 0
                    _publish_event(video_id, "progress", {"progress_pct": progress_pct})
            
            print(f"--- QUALITY FILTER STATS FOR VIDEO {video_id} ---")
            print(f"Extracted {candidate_frames_extracted} candidate frames, motion detected in {frames_with_motion}, skipped {frames_skipped}.")
            print(f"Total faces detected: {total_faces_count}")
            print(f"Faces rejected (quality): {rejected_faces_count}")
            print(f"Faces matched: {total_faces_count - rejected_faces_count}")
            print("---------------------------------------------")
            
            cap.release()
            
            # Final progress update
            conn.execute("UPDATE videos SET processed_frames = %s, status = 'done', faces_detected = %s, faces_rejected = %s WHERE id = %s", (frame_idx, total_faces_count, rejected_faces_count, video_id))
            
            match_count_row = conn.execute("SELECT COUNT(id) as c FROM matches WHERE video_id = %s", (video_id,)).fetchone()
            match_count = match_count_row['c'] if match_count_row else 0
            
            conn.execute(
                "INSERT INTO audit_log (case_id, video_id, action, actor, metadata) VALUES (%s, %s, %s, %s, %s)",
                (video['case_id'], video_id, 'search_completed', 'system', json.dumps({"faces_detected": total_faces_count, "faces_rejected": rejected_faces_count, "match_count": match_count}))
            )
            conn.commit()
            
            case_name = "Legacy / Unassigned"
            case_name_row = conn.execute("SELECT name FROM cases WHERE id = %s", (video['case_id'],)).fetchone()
            if case_name_row: case_name = case_name_row['name']

            _publish_event(video_id, "done", {
                "faces_detected": total_faces_count,
                "faces_rejected": rejected_faces_count,
                "case_name": case_name,
                "case_match_threshold": case_match_threshold
            })
                
        except SoftTimeLimitExceeded:
            print(f"[Timeout] Video {video_id} processing took too long and was killed.")
            try:
                conn.rollback()
            except Exception:
                pass
            conn.execute("UPDATE videos SET status = 'failed', error_message = %s WHERE id = %s", ("Processing time limit exceeded", video_id))
            conn.commit()
            _publish_event(video_id, "failed", {"error_message": "Processing time limit exceeded"})
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            conn.execute("UPDATE videos SET status = 'failed', error_message = %s WHERE id = %s", (str(e), video_id))
            conn.commit()
            _publish_event(video_id, "failed", {"error_message": str(e)})
