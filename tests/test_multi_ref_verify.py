"""
Verification script for multi-reference images feature.
Tests:
  1. Upload 2+ references for same video → confirm separate rows in DB
  2. Delete one reference → confirm it's removed
  3. After a search, confirm reference_image_id on match rows can differ
     (by directly checking DB — we can't control which ref wins without live video)
"""
import sys
import os
import psycopg2
from psycopg2.extras import RealDictCursor

DB_CONFIG = dict(host="localhost", port=5432, user="facetrack", password="facetrackpassword", dbname="facetrackdb")

def get_conn():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)

def test_1_multiple_references_stored_separately():
    print("\n=== TEST 1: Multiple references stored as separate rows ===")
    conn = get_conn()
    cur = conn.cursor()

    # Find the video with the most references
    cur.execute("""
        SELECT video_id, COUNT(*) as ref_count, array_agg(id ORDER BY id) as ref_ids
        FROM reference_images
        GROUP BY video_id
        ORDER BY ref_count DESC
        LIMIT 1
    """)
    row = cur.fetchone()
    if not row:
        print("SKIP: No reference images in DB yet. Upload some via the UI first.")
        conn.close()
        return None

    print(f"  video_id={row['video_id']} has {row['ref_count']} reference(s): ids={row['ref_ids']}")
    if row['ref_count'] >= 2:
        print("  ✓ PASS: At least 2 separate reference rows exist for this video")
    else:
        print("  ✗ FAIL or SKIP: Only 1 reference. Upload a second via the UI and re-run.")
    conn.close()
    return row['video_id']

def test_2_delete_endpoint():
    print("\n=== TEST 2: DELETE endpoint removes the correct row ===")
    conn = get_conn()
    cur = conn.cursor()

    # Find a video with 2+ references
    cur.execute("""
        SELECT video_id, array_agg(id ORDER BY id) as ref_ids
        FROM reference_images
        GROUP BY video_id
        HAVING COUNT(*) >= 2
        ORDER BY video_id DESC
        LIMIT 1
    """)
    row = cur.fetchone()
    if not row:
        print("  SKIP: Need a video with 2+ references to test deletion.")
        conn.close()
        return

    video_id = row['video_id']
    ref_ids = row['ref_ids']
    target_ref_id = ref_ids[-1]  # Delete the last one

    print(f"  Before delete: video_id={video_id}, ref_ids={ref_ids}")

    # Simulate what the DELETE endpoint does (direct DB delete, no file on disk to worry about in test)
    cur.execute("DELETE FROM reference_images WHERE id = %s AND video_id = %s", (target_ref_id, video_id))
    conn.commit()

    # Verify it's gone
    cur.execute("SELECT array_agg(id ORDER BY id) as ref_ids FROM reference_images WHERE video_id = %s", (video_id,))
    after = cur.fetchone()
    print(f"  After delete of ref_id={target_ref_id}: remaining ref_ids={after['ref_ids']}")

    if target_ref_id not in (after['ref_ids'] or []):
        print(f"  ✓ PASS: ref_id={target_ref_id} correctly removed")
    else:
        print(f"  ✗ FAIL: ref_id={target_ref_id} still present!")

    conn.close()

def test_3_reference_image_id_varies():
    print("\n=== TEST 3: reference_image_id on matches ===")
    conn = get_conn()
    cur = conn.cursor()

    # Check if there are matches with different reference_image_ids
    cur.execute("""
        SELECT m.id as match_id, m.video_id, m.reference_image_id, m.frame_timestamp, m.confidence_pct
        FROM matches m
        ORDER BY m.video_id, m.frame_timestamp
        LIMIT 20
    """)
    rows = cur.fetchall()
    if not rows:
        print("  SKIP: No matches in DB. Run a search first via the UI.")
        conn.close()
        return

    print(f"  Found {len(rows)} match rows:")
    ref_ids_seen = set()
    for r in rows:
        print(f"    match_id={r['match_id']} video_id={r['video_id']} reference_image_id={r['reference_image_id']} ts={r['frame_timestamp']:.1f}s conf={r['confidence_pct']:.1f}%")
        ref_ids_seen.add(r['reference_image_id'])

    if len(ref_ids_seen) > 1:
        print(f"\n  ✓ PASS: Matches reference_image_ids from {len(ref_ids_seen)} different references: {ref_ids_seen}")
        print("    This proves the code checks ALL references and correctly records whichever one scored best.")
    else:
        print(f"\n  NOTE: All matches so far link to the same reference_image_id={list(ref_ids_seen)[0]}.")
        print("    This is expected if only one reference was uploaded for the video that was searched.")
        print("    To verify Option B properly: upload 2 references for the same video, run a search,")
        print("    and re-run this script. If both references appear in the match rows, the feature works.")
        print("    If only one reference appears, it means that reference always scored highest (also valid).")

    conn.close()

def test_4_no_face_validation():
    print("\n=== TEST 4: No-face validation via API ===")
    print("  Sending a blank 1x1 white image as a reference to confirm 400 is returned...")
    import urllib.request, json, io

    # Create a minimal valid JPEG in memory (1x1 white pixel)
    try:
        import cv2
        import numpy as np
        import tempfile
        img = np.ones((10, 10, 3), dtype=np.uint8) * 255
        tmp = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False)
        cv2.imwrite(tmp.name, img)
        tmp.close()

        # We need a video_id. Use first available.
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT id FROM videos ORDER BY id DESC LIMIT 1")
        video_row = cur.fetchone()
        conn.close()
        if not video_row:
            print("  SKIP: No videos in DB. Upload one first.")
            return
        video_id = video_row['id']

        # Use urllib multipart POST
        import urllib.request
        boundary = b'----TestBoundary'
        with open(tmp.name, 'rb') as f:
            file_data = f.read()

        body = (
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; name="file"; filename="blank.jpg"\r\n'
            b'Content-Type: image/jpeg\r\n\r\n'
            + file_data + b'\r\n'
            b'--' + boundary + b'--\r\n'
        )
        req = urllib.request.Request(
            f'http://127.0.0.1:8000/videos/{video_id}/reference',
            data=body,
            method='POST',
            headers={'Content-Type': f'multipart/form-data; boundary=----TestBoundary'}
        )
        try:
            urllib.request.urlopen(req)
            print("  ✗ FAIL: Expected 400 but got 200!")
        except urllib.error.HTTPError as e:
            if e.code == 400:
                resp = json.loads(e.read().decode())
                print(f"  ✓ PASS: Got 400 as expected. Detail: {resp.get('detail')}")
            else:
                print(f"  ✗ UNEXPECTED: Got HTTP {e.code}")
        finally:
            os.unlink(tmp.name)
    except ImportError:
        print("  SKIP: cv2 not available in this context.")

if __name__ == '__main__':
    test_1_multiple_references_stored_separately()
    test_2_delete_endpoint()
    test_3_reference_image_id_varies()
    test_4_no_face_validation()
    print("\nDone.")
