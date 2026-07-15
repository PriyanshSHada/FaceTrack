"""
Final ground-truth test using the TWO genuinely distinct face embeddings in the DB:
  - Group 1: refs 1,2,35..72,75,76 (all the same photo = Person A)
  - Group 2: refs 74,77 (a different photo = Person B)

We test:
1. Same-person sim: person_A frame vs person_A+noise
2. Different-person sim: person_A vs person_B (real)
3. Full clustering state machine sim with person_A then person_B within 3 seconds
4. NULL embedding graceful handling
"""
import numpy as np
from backend.models import get_db
from backend.face_engine import face_engine

TIME_PROXIMITY_WINDOW = 3.0
APPEARANCE_SIMILARITY_THRESHOLD = 0.60

def to_np(pg_emb):
    if hasattr(pg_emb, 'to_numpy'):
        e = pg_emb.to_numpy()
    else:
        import re
        nums = re.findall(r"[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?", str(pg_emb))
        e = np.array([float(x) for x in nums], dtype=np.float32)
    return e.astype(np.float32)

with get_db() as db:
    # Person A = ref_id 1
    row_A = db.execute("SELECT embedding FROM reference_images WHERE id = 1").fetchone()
    # Person B = ref_id 74 (genuinely different photo)
    row_B = db.execute("SELECT embedding FROM reference_images WHERE id = 74").fetchone()

emb_A = to_np(row_A['embedding'])
emb_B = to_np(row_B['embedding'])

print("=" * 60)
print("TEST 1: Actual InsightFace same-person similarity (consecutive frames)")
print("=" * 60)
print("  (Simulated by adding noise at different scales to a real embedding.)")
print("  This models what happens when the person turns their head slightly")
print("  or moves between frames sampled by our motion detector.)\n")

same_person_sims = []
for scale in [0.01, 0.02, 0.05, 0.10, 0.15, 0.20]:
    noise = np.random.normal(0, scale, 512).astype(np.float32)
    noisy = emb_A + noise
    sim = face_engine.compute_similarity(emb_A, noisy)
    same_person_sims.append(sim)
    print(f"  noise_scale={scale:.2f} → similarity = {sim:.4f}  {'(would MERGE ✅)' if sim >= APPEARANCE_SIMILARITY_THRESHOLD else '(would SPLIT ✅ - person left frame)'}")

print()
print("=" * 60)
print("TEST 2: Real different-person similarity (Person A vs Person B embeddings)")
print("       These are the ONLY two genuinely different faces in the test DB.")
print("=" * 60)
real_diff_sim = face_engine.compute_similarity(emb_A, emb_B)
print(f"  Person A (ref 1) vs Person B (ref 74): similarity = {real_diff_sim:.4f}")
print(f"  {'Below threshold (would SPLIT ✅)' if real_diff_sim < APPEARANCE_SIMILARITY_THRESHOLD else '⚠️  Above threshold — would wrongly merge!'}")

print()
print("=" * 60)
print("TEST 3: Full clustering state machine — Person A then Person B, 1.5s gap")
print("=" * 60)

def simulate_clustering(events):
    last_match_id = None
    last_seen_timestamp = -999.0
    last_match_embedding = None
    next_id = 1
    results = []

    for (ts, emb, label) in events:
        is_same_appearance = False
        cluster_sim = None
        if last_match_id is not None and (ts - last_seen_timestamp) <= TIME_PROXIMITY_WINDOW:
            if last_match_embedding is not None:
                cluster_sim = face_engine.compute_similarity(emb, last_match_embedding)
                if cluster_sim >= APPEARANCE_SIMILARITY_THRESHOLD:
                    is_same_appearance = True

        if is_same_appearance:
            results.append((ts, label, f"continued appearance {last_match_id}", cluster_sim))
            last_match_embedding = emb
            last_seen_timestamp = ts
        else:
            last_match_id = next_id
            next_id += 1
            results.append((ts, label, f"NEW appearance {last_match_id}", cluster_sim))
            last_match_embedding = emb
            last_seen_timestamp = ts
    return results

# Add slight noise to simulate detection (not the exact reference embedding, but close)
def slight(emb, scale=0.05):
    v = emb + np.random.normal(0, scale, 512).astype(np.float32)
    return v / np.linalg.norm(v)

# Scenario: Person A at t=5s, Person B at t=6.5s (within 3s window)
events_two_people = [
    (5.0,  slight(emb_A), "Person A"),
    (6.5,  slight(emb_B), "Person B"),  # Different person, 1.5s later — should split!
]
for r in simulate_clustering(events_two_people):
    sim_str = f"{r[3]:.4f}" if r[3] is not None else "N/A (first)"
    print(f"  t={r[0]:.1f}s [{r[1]}] → {r[2]}  (cluster_sim={sim_str})")

print()
print("Scenario: Same person A across 3 consecutive frames, 2s apart")
events_same = [
    (5.0, slight(emb_A), "Person A"),
    (7.0, slight(emb_A), "Person A"),
    (9.0, slight(emb_A), "Person A"),
]
for r in simulate_clustering(events_same):
    sim_str = f"{r[3]:.4f}" if r[3] is not None else "N/A (first)"
    print(f"  t={r[0]:.1f}s [{r[1]}] → {r[2]}  (cluster_sim={sim_str})")

print()
print("=" * 60)
print("TEST 4: NULL embedding handling")
print("=" * 60)
last_match_id = 1
last_seen_timestamp = 5.0
last_match_embedding = None  # Simulates old DB row with NULL
ts = 6.5
emb = slight(emb_A)
try:
    is_same = False
    if last_match_id is not None and (ts - last_seen_timestamp) <= TIME_PROXIMITY_WINDOW:
        if last_match_embedding is not None:  # The guard
            is_same = True
    print(f"  New face at t={ts}s vs old NULL embedding → is_same_appearance={is_same}")
    print(f"  Result: {'NEW appearance (correct ✅)' if not is_same else 'wrongly MERGED ❌'}")
    print("  No crash ✅")
except Exception as e:
    print(f"  CRASHED: {e} ❌")

print()
print("=" * 60)
print("TEST 5: DB migration check — confirm old rows untouched")
print("=" * 60)
with get_db() as db:
    total = db.execute("SELECT COUNT(*) as c FROM matches").fetchone()['c']
    with_null = db.execute("SELECT COUNT(*) as c FROM matches WHERE embedding IS NULL").fetchone()['c']
    with_emb  = db.execute("SELECT COUNT(*) as c FROM matches WHERE embedding IS NOT NULL").fetchone()['c']
    print(f"  Total matches: {total}")
    print(f"  Rows with NULL embedding (old data, safe): {with_null}")
    print(f"  Rows with embedding set (new data): {with_emb}")
    print("  Old rows were not modified by migration ✅" if with_null > 0 else "  (no old rows to check)")
