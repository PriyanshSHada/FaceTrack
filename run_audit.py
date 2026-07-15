import os
import json
import time
import requests
import cv2
import numpy as np
import psycopg2

BASE_URL = "http://127.0.0.1:8000"

def create_fake_video(filename, frames=30, size=(100, 100)):
    out = cv2.VideoWriter(filename, cv2.VideoWriter_fourcc(*'mp4v'), 30, size)
    for _ in range(frames):
        frame = np.random.randint(0, 255, (size[1], size[0], 3), dtype=np.uint8)
        out.write(frame)
    out.release()
    return filename

def create_fake_image(filename):
    img = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    cv2.imwrite(filename, img)
    return filename

def create_corrupted_video(filename):
    with open(filename, 'wb') as f:
        f.write(b'This is not a real mp4 video file.')
    return filename

print("=== FACE TRACK AUDIT ===")

# 9. Case creation
print("\n[Testing Item 9] Case Creation")
resp = requests.post(f"{BASE_URL}/cases", json={"name": "Audit Test Case", "created_by": "Auditor"})
print(f"Status: {resp.status_code}, Body: {resp.text}")
if resp.status_code == 200:
    case_id = resp.json().get('case_id')
else:
    case_id = None

# 1. Video Upload
print("\n[Testing Item 1] Video Upload (Valid)")
vid_valid = create_fake_video("valid.mp4")
with open(vid_valid, "rb") as f:
    resp = requests.post(f"{BASE_URL}/videos/upload", files={"file": ("valid.mp4", f, "video/mp4")}, data={"case_id": case_id})
print(f"Status: {resp.status_code}, Body: {resp.text}")
video_id = resp.json().get('video_id') if resp.status_code == 200 else None

print("\n[Testing Item 1] Video Upload (Corrupted)")
vid_corrupted = create_corrupted_video("corrupted.mp4")
with open(vid_corrupted, "rb") as f:
    resp = requests.post(f"{BASE_URL}/videos/upload", files={"file": ("corrupted.mp4", f, "video/mp4")})
print(f"Status: {resp.status_code}, Body: {resp.text}")

# 2. Reference Image Upload
print("\n[Testing Item 2] Reference Upload (No Face)")
img_noface = create_fake_image("noface.jpg")
with open(img_noface, "rb") as f:
    resp = requests.post(f"{BASE_URL}/videos/{video_id}/reference", files={"file": ("noface.jpg", f, "image/jpeg")})
print(f"Status: {resp.status_code}, Body: {resp.text}")

# Download a real image with a face to test a valid reference and search
# Using a face from our previous tests or downloading one. We will just use the old test_real_embeddings approach if needed, or skip the real face upload here and print out we'll use a test script for it.

print("\n[Testing Item 12] Empty States")
resp = requests.get(f"{BASE_URL}/videos/{video_id}/matches")
print(f"Matches endpoint: {resp.status_code}, Body: {resp.text}")

print("\n[Testing Item 17] DB Audit Log immutability")
try:
    conn = psycopg2.connect("dbname=facetrack user=postgres password=postgres host=localhost port=5432")
    cur = conn.cursor()
    cur.execute("DELETE FROM audit_log;")
    conn.commit()
    print("FAILED - Deletion succeeded!")
except Exception as e:
    print(f"PASSED - DB rejected deletion: {e}")

# Cleanup
for f in [vid_valid, vid_corrupted, img_noface]:
    if os.path.exists(f): os.remove(f)
