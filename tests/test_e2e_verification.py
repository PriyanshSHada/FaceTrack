import requests
import time
import os

API_BASE = "http://127.0.0.1:8000"

def run_test():
    print("--- 1. Testing Video Processing stats (faces_detected/rejected) ---")
    
    # Upload video
    video_path = "test_long_vid.mp4"
    if not os.path.exists(video_path):
        print(f"Error: {video_path} not found")
        return
        
    print(f"Uploading video {video_path}...")
    with open(video_path, "rb") as f:
        res = requests.post(f"{API_BASE}/videos/upload", files={"file": f})
    assert res.status_code == 200
    video_id = res.json()["video_id"]
    print(f"Video uploaded. ID: {video_id}")
    
    # Upload Reference
    ref_path = "ref_face1.jpg"
    print(f"Uploading reference {ref_path}...")
    with open(ref_path, "rb") as f:
        res = requests.post(f"{API_BASE}/videos/{video_id}/reference", files={"file": f})
    assert res.status_code == 200
    print(f"Reference uploaded. Added to video {video_id}.")
    
    # Start search
    print("Starting search for cancellation test...")
    res = requests.post(f"{API_BASE}/videos/{video_id}/search")
    assert res.status_code == 200
    
    # Wait briefly then cancel
    time.sleep(1)
    print("Cancelling search...")
    res = requests.post(f"{API_BASE}/videos/{video_id}/cancel")
    assert res.status_code == 200
    
    # Verify it got cancelled
    for _ in range(5):
        status = requests.get(f"{API_BASE}/videos/{video_id}/status").json()
        print(f"Status after cancel: {status['status']}")
        if status['status'] in ('cancelled', 'done', 'failed'):
            break
        time.sleep(1)
        
    assert status['status'] == 'cancelled', f"Expected cancelled, got {status['status']}"
    print("Cancellation verified. Restarting search...")
    
    # Restart search
    res = requests.post(f"{API_BASE}/videos/{video_id}/search")
    assert res.status_code == 200
    
    # Poll until done
    print("Polling for completion...")
    while True:
        status = requests.get(f"{API_BASE}/videos/{video_id}/status").json()
        print(f"Polling: {status['status']} - {status.get('progress_pct', 0)}%")
        if status['status'] in ('done', 'failed', 'cancelled'):
            break
        time.sleep(2)
        
    assert status['status'] == 'done', f"Expected done, got {status['status']}"
    
    faces_detected = status['faces_detected']
    faces_rejected = status['faces_rejected']
    print(f"--- RESULTS ---")
    print(f"Faces Detected (Actual Pipeline Value): {faces_detected}")
    print(f"Faces Rejected (Actual Pipeline Value): {faces_rejected}")
    
    # Matches / Verifications
    matches_res = requests.get(f"{API_BASE}/videos/{video_id}/matches").json()
    print(f"Found {len(matches_res['matches'])} matches.")
    
    if len(matches_res['matches']) > 0:
        match_id = matches_res['matches'][0]['id']
        print(f"--- 2. Testing Verification Flow for Match ID {match_id} ---")
        
        print("Confirming match...")
        res = requests.post(f"{API_BASE}/matches/{match_id}/verify", json={"status": "confirmed", "verified_by": "test"})
        assert res.status_code == 200
        print("Match successfully confirmed.")
        
        print("Rejecting match...")
        res = requests.post(f"{API_BASE}/matches/{match_id}/verify", json={"status": "rejected", "verified_by": "test"})
        assert res.status_code == 200
        print("Match successfully rejected.")
        
        print("Changing back to confirmed...")
        res = requests.post(f"{API_BASE}/matches/{match_id}/verify", json={"status": "confirmed", "verified_by": "test"})
        assert res.status_code == 200
        print("Match successfully changed back to confirmed.")
        
    # PDF generation
    print("Testing PDF Generation...")
    res = requests.get(f"{API_BASE}/videos/{video_id}/report")
    assert res.status_code == 200
    assert res.headers['content-type'] == 'application/pdf'
    print("PDF Generation successful.")

if __name__ == "__main__":
    run_test()
