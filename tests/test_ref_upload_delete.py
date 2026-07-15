"""
Upload a second reference image for video_id=1 (re-using the existing one as a second upload)
to prove the no-overwrite behaviour, then verify DB rows.
"""
import requests
import os
import psycopg2
from psycopg2.extras import RealDictCursor

DB_CONFIG = dict(host="localhost", port=5432, user="facetrack", password="facetrackpassword", dbname="facetrackdb")

def get_conn():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)

video_id = 1

conn = get_conn()
cur = conn.cursor()
cur.execute("SELECT id, storage_path, filename FROM reference_images WHERE video_id = %s ORDER BY id ASC", (video_id,))
refs_before = cur.fetchall()
conn.close()

print(f"Before upload: video_id={video_id} has {len(refs_before)} reference(s):")
for r in refs_before:
    print(f"  ref_id={r['id']} filename={r['filename']}")

if not refs_before:
    print("No existing reference for video_id=1. Please upload one first via the UI.")
    exit(1)

first_ref = refs_before[0]
if not os.path.exists(first_ref['storage_path']):
    print(f"File not found: {first_ref['storage_path']}")
    exit(1)

print(f"\nUploading second reference (re-using {first_ref['filename']}) to video_id={video_id}...")
with open(first_ref['storage_path'], 'rb') as f:
    r = requests.post(
        f"http://127.0.0.1:8000/videos/{video_id}/reference",
        files={"file": (first_ref['filename'], f, "image/jpeg")}
    )

print(f"HTTP Status: {r.status_code}")
print(f"Response: {r.json()}")

conn = get_conn()
cur = conn.cursor()
cur.execute("SELECT id, storage_path, filename FROM reference_images WHERE video_id = %s ORDER BY id ASC", (video_id,))
refs_after = cur.fetchall()

print(f"\nAfter upload: video_id={video_id} has {len(refs_after)} reference(s):")
for r in refs_after:
    print(f"  ref_id={r['id']} filename={r['filename']}")

if len(refs_after) > len(refs_before):
    print(f"\n[TEST 1] ✓ PASS: Second reference was ADDED (not overwritten). Count went {len(refs_before)} → {len(refs_after)}")
else:
    print(f"\n[TEST 1] ✗ FAIL: Count stayed at {len(refs_after)} — reference was overwritten instead of added!")

# Now test DELETE on the newly added one
new_ref_id = response.json().get('reference_id') if r.status_code == 200 else None
if not new_ref_id:
    new_ref_id = refs_after[-1]['id'] if refs_after else None

if new_ref_id and new_ref_id not in [x['id'] for x in refs_before]:
    print(f"\nTesting DELETE on newly added ref_id={new_ref_id}...")
    del_r = requests.delete(f"http://127.0.0.1:8000/videos/{video_id}/reference/{new_ref_id}")
    print(f"HTTP Status: {del_r.status_code}, Response: {del_r.json()}")

    cur.execute("SELECT id FROM reference_images WHERE video_id = %s ORDER BY id ASC", (video_id,))
    refs_final = cur.fetchall()
    ids_final = [x['id'] for x in refs_final]
    if new_ref_id not in ids_final:
        print(f"[TEST 2] ✓ PASS: ref_id={new_ref_id} deleted successfully. Remaining: {ids_final}")
    else:
        print(f"[TEST 2] ✗ FAIL: ref_id={new_ref_id} still present after delete!")
else:
    print(f"\nCould not determine new_ref_id to test delete.")

conn.close()
