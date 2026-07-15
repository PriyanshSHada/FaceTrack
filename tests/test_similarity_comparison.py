import os
import sys
import cv2
import numpy as np
import tempfile
from backend.models import get_db
from backend.face_engine import face_engine

def run_comparison_test(match_id: int):
    print(f"--- Running Direct Comparison Test for Match ID: {match_id} ---")
    
    with get_db() as conn:
        # 1. Fetch the existing match from the database to get timestamps and IDs
        match_record = conn.execute("SELECT * FROM matches WHERE id = %s", (match_id,)).fetchone()
        if not match_record:
            print("Match not found.")
            return

        video_id = match_record['video_id']
        ref_id = match_record['reference_image_id']
        frame_timestamp = match_record['frame_timestamp']
        
        print(f"Match found at timestamp: {frame_timestamp}s")

        # 2. Fetch video and reference image details
        video = conn.execute("SELECT * FROM videos WHERE id = %s", (video_id,)).fetchone()
        reference = conn.execute("SELECT * FROM reference_images WHERE id = %s", (ref_id,)).fetchone()

    video_path = video['storage_path']
    # Ensure reference embedding is a numpy array
    ref_embedding = reference['embedding']
    if hasattr(ref_embedding, 'to_numpy'):
        ref_embedding = ref_embedding.to_numpy()
    elif not isinstance(ref_embedding, np.ndarray):
        ref_embedding = np.array(ref_embedding, dtype=np.float32)
    
    # 3. Extract the exact frame matching the timestamp
    frame_idx_to_extract = int(frame_timestamp)
    
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    step = max(1, int(round(fps)))
    
    target_frame_pos = frame_idx_to_extract * step
    cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame_pos)
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        print("Error: Could not read the target frame from the video.")
        return

    # 4. Detect the face in the frame
    faces = face_engine.detect_faces(frame)
    if not faces:
        print("Error: No faces detected in the target frame.")
        return

    print(f"Detected {len(faces)} face(s) in the target frame.")
    
    # 5. Direct Apples-to-Apples Comparison
    # We test the first detected face (or loop if there are multiple)
    for i, face in enumerate(faces):
        print(f"\n--- Testing Face {i + 1} ---")
        
        # A. Python-based similarity using exact same function as before
        python_similarity = face_engine.compute_similarity(face.embedding, ref_embedding)
        print(f"Python (face_engine.compute_similarity): {python_similarity:.6f}")
        
        # B. SQL-based similarity using pgvector <=> operator
        with get_db() as sql_conn:
            res = sql_conn.execute(
                "SELECT 1 - (embedding <=> %s::vector) AS similarity FROM reference_images WHERE id = %s",
                (str(face.embedding.tolist()), reference['id'])
            ).fetchone()
            
            sql_similarity = float(res['similarity'])
            print(f"SQL pgvector (1 - distance):            {sql_similarity:.6f}")
        
        # C. Verify the delta
        delta = abs(python_similarity - sql_similarity)
        print(f"Difference (Delta): {delta:.8f}")
        
        if delta < 1e-4:
            print("✅ SUCCESS: The SQL-based similarity matches the Python-based similarity!")
        else:
            print("❌ FAILURE: The similarity scores diverge by more than the rounding tolerance.")

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    match_id_to_test = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    
    try:
        run_comparison_test(match_id_to_test)
    except Exception as e:
        print(f"Error connecting to DB or running test: {e}")
        print("\nNote: Please ensure the docker containers (facetrack-postgres) are running!")
