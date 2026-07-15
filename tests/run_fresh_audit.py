import sys
import os
import cv2
from backend.models import get_db, init_db
from backend.video_processor import process_video_task

def run_tests():
    print("=== FRESH AUDIT TESTS ===")
    init_db()
    
    with get_db() as conn:
        # Create a fresh case
        cursor = conn.execute("INSERT INTO cases (name, created_by, match_threshold) VALUES ('Fresh Audit Case', 'Auditor', 0.45) RETURNING id")
        case_id = cursor.fetchone()['id']
        
        # Insert video
        cursor = conn.execute("INSERT INTO videos (filename, storage_path, status, case_id) VALUES ('test_long_vid.mp4', 'test_long_vid.mp4', 'processing', %s) RETURNING id", (case_id,))
        video_id = cursor.fetchone()['id']
        
        # Load ref image and get embedding
        from backend.face_engine import face_engine
        ref_embedding = face_engine.get_reference_embedding("ref_face1.jpg")
        if ref_embedding is None:
            print("Failed to get reference embedding from ref_face1.jpg")
            return
            
        conn.execute("INSERT INTO reference_images (video_id, filename, storage_path, embedding, case_id) VALUES (%s, 'ref_face1.jpg', 'ref_face1.jpg', %s::vector, %s)", (video_id, str(ref_embedding.tolist()), case_id))
        conn.commit()

    print(f"\n--- Running video_processor directly on Video {video_id} ---")
    # This will print the motion sampling logs and quality filtering stats!
    process_video_task(video_id)
    
    with get_db() as conn:
        stats = conn.execute("SELECT faces_detected, faces_rejected FROM videos WHERE id=%s", (video_id,)).fetchone()
        matches = conn.execute("SELECT id, confidence_pct FROM matches WHERE video_id=%s ORDER BY confidence_pct DESC", (video_id,)).fetchall()
        print(f"\n[Audit Item 5: Quality Filter] DB confirms: {stats['faces_detected']} faces detected, {stats['faces_rejected']} rejected.")
        print(f"Total Matches found: {len(matches)}")
        
        if not matches:
            print("No matches found to test feedback loop.")
            return
            
        match_id = matches[0]['id']
        print(f"Highest confidence match ID: {match_id} ({matches[0]['confidence_pct']}%)")
        
    print("\n[Audit Item 11: Feedback Loop Testing]")
    print(f"Rejecting Match {match_id} via API...")
    # Hit the API to reject the match
    import requests
    resp = requests.post(f"http://127.0.0.1:8000/matches/{match_id}/verify", json={"status": "rejected", "verified_by": "Auditor"})
    print(f"Verify response: {resp.status_code}")
    
    with get_db() as conn:
        new_thresh = conn.execute("SELECT match_threshold FROM cases WHERE id=%s", (case_id,)).fetchone()['match_threshold']
        print(f"Case {case_id} threshold in DB is now: {new_thresh}")
    
    # Process a second video to prove the new threshold is loaded by the celery task
    with get_db() as conn:
        cursor = conn.execute("INSERT INTO videos (filename, storage_path, status, case_id) VALUES ('test_long_vid_2.mp4', 'test_long_vid.mp4', 'processing', %s) RETURNING id", (case_id,))
        video_id2 = cursor.fetchone()['id']
        conn.execute("INSERT INTO reference_images (video_id, filename, storage_path, embedding, case_id) VALUES (%s, 'ref_face1.jpg', 'ref_face1.jpg', %s::vector, %s)", (video_id2, str(ref_embedding.tolist()), case_id))
        conn.commit()
        
    print(f"\n--- Running video_processor on Video {video_id2} to verify threshold application ---")
    process_video_task(video_id2)

if __name__ == "__main__":
    run_tests()
