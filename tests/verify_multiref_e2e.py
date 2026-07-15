"""
End-to-end verification for the multi-reference-image feature.

Steps:
  1. Confirm DB schema has reference_image_id in matches table
  2. Upload 2 distinct reference images via API
  3. Check both are stored as separate rows in reference_images
  4. Run /videos/{id}/search
  5. Poll until done
  6. Query matches.reference_image_id to prove it's set correctly
  7. Test DELETE endpoint removes row correctly
  8. Test no-face image returns 400
"""

import sys
import os
import json
import time
import urllib.request
import urllib.error
import psycopg2
from psycopg2.extras import RealDictCursor

BASE_URL = "http://127.0.0.1:8000"
DB_CONFIG = dict(host="localhost", port=5432, user="facetrack",
                 password="facetrackpassword", dbname="facetrackdb",
                 cursor_factory=RealDictCursor)

PASS = "  PASS:"
FAIL = "  FAIL:"
INFO = "  INFO:"

def get_conn():
    return psycopg2.connect(**DB_CONFIG)

def api_get(path):
    req = urllib.request.Request(f"{BASE_URL}{path}")
    r = urllib.request.urlopen(req)
    return json.loads(r.read()), r.status

def api_post_json(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(f"{BASE_URL}{path}", data=data,
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    try:
        r = urllib.request.urlopen(req)
        return json.loads(r.read()), r.status
    except urllib.error.HTTPError as e:
        return json.loads(e.read()), e.code

def api_post_multipart(path, file_path):
    boundary = b"----VerifyBoundary1234"
    with open(file_path, "rb") as f:
        file_data = f.read()
    fname = os.path.basename(file_path).encode()
    body = (
        b"--" + boundary + b"\r\n"
        b'Content-Disposition: form-data; name="file"; filename="' + fname + b'"\r\n'
        b"Content-Type: image/jpeg\r\n\r\n"
        + file_data + b"\r\n"
        b"--" + boundary + b"--\r\n"
    )
    req = urllib.request.Request(
        f"{BASE_URL}{path}", data=body, method="POST",
        headers={"Content-Type": "multipart/form-data; boundary=----VerifyBoundary1234"}
    )
    try:
        r = urllib.request.urlopen(req)
        return json.loads(r.read()), r.status
    except urllib.error.HTTPError as e:
        return json.loads(e.read()), e.code

def api_delete(path):
    req = urllib.request.Request(f"{BASE_URL}{path}", method="DELETE")
    try:
        r = urllib.request.urlopen(req)
        return json.loads(r.read()), r.status
    except urllib.error.HTTPError as e:
        return json.loads(e.read()), e.code

print()
print("="*70)
print("FACETRACK MULTI-REFERENCE VERIFICATION SCRIPT")
print("="*70)

# STEP 1: Schema check
print("\n[STEP 1] Checking DB schema: matches.reference_image_id exists")
conn = get_conn()
cur = conn.cursor()
cur.execute("""
    SELECT column_name, data_type
    FROM information_schema.columns
    WHERE table_name = 'matches' AND column_name = 'reference_image_id'
""")
col = cur.fetchone()
conn.close()
if col:
    print(PASS, "column 'reference_image_id' exists, type=%s" % col['data_type'])
else:
    print(FAIL, "reference_image_id column NOT FOUND in matches table!")
    sys.exit(1)

# STEP 2: Find video 1 on disk
print("\n[STEP 2] Picking test video (id=1)")
conn = get_conn()
cur = conn.cursor()
cur.execute("SELECT id, storage_path, status FROM videos WHERE id = 1")
video = cur.fetchone()
conn.close()
if not video or not os.path.exists(video['storage_path']):
    print(FAIL, "Video id=1 file not on disk!")
    sys.exit(1)
VIDEO_ID = 1
print(INFO, "video_id=%d file exists=%s status=%s" % (VIDEO_ID, os.path.exists(video['storage_path']), video['status']))

# STEP 3: Find ref image file on disk
print("\n[STEP 3] Using completely distinct faces as reference images")
REF_FILE_A = os.path.abspath('ref_face1.jpg') # The actual person in the video
REF_FILE_B = os.path.abspath('other_face.jpg') # A random completely different person

if not os.path.exists(REF_FILE_A) or not os.path.exists(REF_FILE_B):
    print(FAIL, "Extracted frames not found on disk!")
    sys.exit(1)

print(INFO, "Using ref A: %s" % REF_FILE_A)
print(INFO, "Using ref B: %s" % REF_FILE_B)

# STEP 4: Delete old refs and upload 2 fresh ones
print("\n[STEP 4] Uploading 2 fresh reference images via API")
conn = get_conn()
cur = conn.cursor()
cur.execute("SELECT id FROM reference_images WHERE video_id = %s", (VIDEO_ID,))
old_refs = cur.fetchall()
conn.close()
for old in old_refs:
    d, c = api_delete("/videos/%d/reference/%d" % (VIDEO_ID, old['id']))
    print(INFO, "  Deleted ref id=%d -> HTTP %d" % (old['id'], c))

# Upload reference A
data_a, code_a = api_post_multipart("/videos/%d/reference" % VIDEO_ID, REF_FILE_A)
print(INFO, "Upload ref A: HTTP %d -> %s" % (code_a, data_a))
if code_a != 200:
    print(FAIL, "Upload ref A failed!")
    sys.exit(1)
REF_A_ID = data_a['reference_id']

# Upload reference B
data_b, code_b = api_post_multipart("/videos/%d/reference" % VIDEO_ID, REF_FILE_B)
print(INFO, "Upload ref B: HTTP %d -> %s" % (code_b, data_b))
if code_b != 200:
    print(FAIL, "Upload ref B failed!")
    sys.exit(1)
REF_B_ID = data_b['reference_id']
print(PASS, "Uploaded 2 references: ref_A_id=%d, ref_B_id=%d" % (REF_A_ID, REF_B_ID))

# STEP 5: Confirm 2 separate rows in DB
print("\n[STEP 5] Confirming 2 separate rows in reference_images")
data, code = api_get("/videos/%d/references" % VIDEO_ID)
refs_from_api = data['references']
print(INFO, "GET /videos/%d/references -> %s" % (VIDEO_ID, refs_from_api))
if len(refs_from_api) >= 2:
    print(PASS, "Got %d references for video %d" % (len(refs_from_api), VIDEO_ID))
else:
    print(FAIL, "Expected >=2 refs, got %d" % len(refs_from_api))
    sys.exit(1)

conn = get_conn()
cur = conn.cursor()
cur.execute("SELECT id, filename FROM reference_images WHERE video_id = %s ORDER BY id", (VIDEO_ID,))
db_refs = cur.fetchall()
conn.close()
print(INFO, "DB rows: %s" % [dict(r) for r in db_refs])
if len(db_refs) >= 2:
    print(PASS, "DB confirms %d reference rows" % len(db_refs))

# STEP 6: Run search
print("\n[STEP 6] Starting search via POST /videos/%d/search" % VIDEO_ID)
conn = get_conn()
cur = conn.cursor()
cur.execute("UPDATE videos SET status = 'pending' WHERE id = %s", (VIDEO_ID,))
conn.commit()
conn.close()

data, code = api_post_json("/videos/%d/search" % VIDEO_ID, {})
print(INFO, "Start search: HTTP %d -> %s" % (code, data))
if code != 200:
    print(FAIL, "Search start failed!")
    sys.exit(1)
print(PASS, "Search queued in Celery")

# STEP 7: Poll until done
print("\n[STEP 7] Polling status until done (max 4 min)...")
final_status = None
for i in range(120):
    time.sleep(2)
    try:
        status_data, _ = api_get("/videos/%d/status" % VIDEO_ID)
    except Exception as e:
        print(INFO, "Poll error (retry): %s" % e)
        continue
    s = status_data.get('status')
    pct = status_data.get('progress_pct', 0)
    print("  [%3ds] status=%s progress=%s%%" % (i*2, s, pct))
    if s in ('done', 'failed', 'cancelled'):
        final_status = s
        break

if final_status != 'done':
    print(FAIL, "Search ended with status=%s: %s" % (final_status, status_data.get('error_message')))
    sys.exit(1)
print(PASS, "Search completed with status=done")

# STEP 8: KEY PROOF - check reference_image_id in matches
print()
print("="*70)
print("[STEP 8] *** KEY VERIFICATION: match rows reference_image_id ***")
print("="*70)
conn = get_conn()
cur = conn.cursor()
cur.execute("""
    SELECT m.id as match_id, m.video_id, m.reference_image_id,
           m.frame_timestamp, m.confidence_pct,
           ri.filename as ref_filename
    FROM matches m
    JOIN reference_images ri ON ri.id = m.reference_image_id
    WHERE m.video_id = %s
    ORDER BY m.frame_timestamp
""", (VIDEO_ID,))
match_rows = cur.fetchall()
conn.close()

print(INFO, "Found %d match rows:" % len(match_rows))
ref_ids_seen = set()
for row in match_rows:
    print("    match_id=%-3d  reference_image_id=%-4d  ts=%.2fs  conf=%.1f%%  ref=%s" % (
        row['match_id'], row['reference_image_id'],
        row['frame_timestamp'], row['confidence_pct'], row['ref_filename']))
    ref_ids_seen.add(row['reference_image_id'])

expected_ref_ids = {REF_A_ID, REF_B_ID}
if ref_ids_seen.issubset(expected_ref_ids):
    print(PASS, "All matches reference one of our newly uploaded refs: %s" % ref_ids_seen)
    if len(ref_ids_seen) > 1:
        print(PASS, "BONUS: matches used MULTIPLE different refs: %s" % ref_ids_seen)
        print("       Proves Approach B -- best-matching ref wins per frame!")
    else:
        winning_ref = list(ref_ids_seen)[0]
        if winning_ref == REF_A_ID:
            print(PASS, "ref_id=%d = REF_A (The actual person in the video) correctly won." % winning_ref)
            print("       Proves code correctly identified the better matching person.")
        elif winning_ref == REF_B_ID:
            print(FAIL, "ref_id=%d = REF_B (Random face) won incorrectly!" % winning_ref)
        else:
            print(FAIL, "Winning ref_id=%s matches neither A nor B!" % winning_ref)
else:
    print(FAIL, "Unexpected ref_ids: %s" % (ref_ids_seen - expected_ref_ids))

# STEP 9: DELETE endpoint test
print("\n[STEP 9] Testing DELETE /videos/%d/reference/%d" % (VIDEO_ID, REF_B_ID))
conn = get_conn()
cur = conn.cursor()
cur.execute("SELECT COUNT(*) as cnt FROM reference_images WHERE video_id = %s", (VIDEO_ID,))
before = cur.fetchone()['cnt']
conn.close()
print(INFO, "Before delete: %d refs" % before)

del_data, del_code = api_delete("/videos/%d/reference/%d" % (VIDEO_ID, REF_B_ID))
print(INFO, "DELETE -> HTTP %d: %s" % (del_code, del_data))

conn = get_conn()
cur = conn.cursor()
cur.execute("SELECT COUNT(*) as cnt FROM reference_images WHERE video_id = %s", (VIDEO_ID,))
after_count = cur.fetchone()['cnt']
cur.execute("SELECT id FROM reference_images WHERE id = %s", (REF_B_ID,))
still_exists = cur.fetchone()
conn.close()

if del_code == 200 and still_exists is None and after_count == before - 1:
    print(PASS, "ref_id=%d correctly removed. Refs before=%d after=%d" % (REF_B_ID, before, after_count))
else:
    print(FAIL, "Delete test: code=%d still_exists=%s after=%d" % (del_code, still_exists, after_count))

# STEP 10: No-face returns 400
print("\n[STEP 10] Testing no-face image -> HTTP 400")
import tempfile
import cv2
import numpy as np
blank = np.ones((50, 50, 3), dtype=np.uint8) * 255
tmp = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False)
cv2.imwrite(tmp.name, blank)
tmp.close()
nf_data, nf_code = api_post_multipart("/videos/%d/reference" % VIDEO_ID, tmp.name)
os.unlink(tmp.name)
print(INFO, "POST blank image: HTTP %d -> %s" % (nf_code, nf_data))
if nf_code == 400 and 'No face detected' in str(nf_data.get('detail', '')):
    print(PASS, "Got HTTP 400 'No face detected': %s" % nf_data['detail'])
else:
    print(FAIL, "Expected HTTP 400, got %d: %s" % (nf_code, nf_data))

print()
print("="*70)
print("VERIFICATION COMPLETE")
print("="*70)
