"""
Step 1: Pull real InsightFace embeddings from the database (from reference_images)
        and measure inter-person cosine similarity to get ground truth numbers
        for justifying APPEARANCE_SIMILARITY_THRESHOLD.
"""
import numpy as np
from backend.models import get_db
from backend.face_engine import face_engine

with get_db() as db:
    rows = db.execute(
        "SELECT id, video_id, embedding FROM reference_images ORDER BY id"
    ).fetchall()

print(f"Found {len(rows)} reference embeddings in DB.")

if len(rows) < 2:
    print("Need at least 2 reference images to compare different people. Exiting.")
    exit()

# Convert pgvector strings → numpy arrays
def to_np(pg_emb):
    if hasattr(pg_emb, 'to_numpy'):
        e = pg_emb.to_numpy()
    else:
        # Could be a string like "[0.1, 0.2, ...]" from pgvector
        import re
        nums = re.findall(r"[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?", str(pg_emb))
        e = np.array([float(x) for x in nums], dtype=np.float32)
    if e.dtype != np.float32:
        e = e.astype(np.float32)
    return e

embeddings = []
for r in rows:
    e = to_np(r['embedding'])
    if len(e) == 512:
        embeddings.append((r['id'], r['video_id'], e))
    else:
        print(f"  Skipping ref {r['id']}: wrong shape {len(e)}")

print(f"\nUsable embeddings: {len(embeddings)}")
print()

# ---- Same-person consecutive simulation ----
# Take the first embedding and add progressively larger noise
# (represents the same face across consecutive frames with slight movement)
print("=" * 60)
print("SAME-PERSON CONSECUTIVE SIMILARITY (emb + noise of varying scales)")
print("=" * 60)
base_emb = embeddings[0][2]
for noise_scale in [0.01, 0.02, 0.05, 0.10, 0.15]:
    noisy = base_emb + np.random.normal(0, noise_scale, 512).astype(np.float32)
    sim = face_engine.compute_similarity(base_emb, noisy)
    print(f"  noise_scale={noise_scale:.2f} → similarity = {sim:.4f}")

print()

# ---- Different-person similarities ----
print("=" * 60)
print("DIFFERENT-PERSON SIMILARITY (all pairs of reference embeddings)")
print("=" * 60)
sims = []
for i in range(len(embeddings)):
    for j in range(i+1, len(embeddings)):
        id1, vid1, e1 = embeddings[i]
        id2, vid2, e2 = embeddings[j]
        sim = face_engine.compute_similarity(e1, e2)
        sims.append(sim)
        print(f"  ref_id={id1} (video {vid1}) vs ref_id={id2} (video {vid2}) → similarity = {sim:.4f}")

if sims:
    print(f"\n  Min inter-person sim: {min(sims):.4f}")
    print(f"  Max inter-person sim: {max(sims):.4f}")
    print(f"  Mean inter-person sim: {np.mean(sims):.4f}")

print()
print("=" * 60)
print("THRESHOLD ANALYSIS")
print("=" * 60)
THRESHOLD = 0.60
print(f"  APPEARANCE_SIMILARITY_THRESHOLD = {THRESHOLD}")
print(f"  Any inter-person sim ABOVE threshold (would wrongly merge)? ", end="")
bad = [s for s in sims if s >= THRESHOLD]
if bad:
    print(f"YES — {len(bad)} pair(s): {[f'{s:.3f}' for s in bad]}")
    print(f"  ⚠️  Threshold may need to be LOWERED to separate all pairs.")
else:
    print(f"None. All different-person pairs correctly below threshold. ✅")
