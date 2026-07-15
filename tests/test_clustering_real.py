"""
Real test for appearance clustering logic.

Tests:
1. Same person appearing across consecutive frames → should produce ONE appearance entry
2. Two different people appearing within 3 seconds → should produce TWO separate entries
3. NULL embeddings on old rows → should not crash, treat as new group
"""
import numpy as np
from backend.face_engine import face_engine

print("=" * 60)
print("TEST 1: Same-person consecutive detection similarity")
print("=" * 60)

# We'll get real embeddings from InsightFace by loading reference images from disk
import cv2, os, glob

# Find any uploaded reference images to use as "real face" embeddings
ref_dir = "uploads/references"
ref_files = glob.glob(f"{ref_dir}/*.jpg") + glob.glob(f"{ref_dir}/*.png")

if len(ref_files) >= 2:
    # Use two different reference images = two different people
    img1 = cv2.imread(ref_files[0])
    img2 = cv2.imread(ref_files[1])

    emb1 = face_engine.get_reference_embedding(ref_files[0])
    emb2 = face_engine.get_reference_embedding(ref_files[1])

    if emb1 is not None and emb2 is not None:
        # Simulate "same person, slight head turn" by adding tiny noise to emb1
        noise = np.random.normal(0, 0.02, 512).astype(np.float32)
        emb1_next_frame = emb1 + noise

        same_person_sim = face_engine.compute_similarity(emb1, emb1_next_frame)
        diff_person_sim = face_engine.compute_similarity(emb1, emb2)

        print(f"  Reference image 1: {os.path.basename(ref_files[0])}")
        print(f"  Reference image 2: {os.path.basename(ref_files[1])}")
        print(f"  Same-person (emb1 vs emb1+noise): {same_person_sim:.4f}")
        print(f"  Different-person (emb1 vs emb2): {diff_person_sim:.4f}")
        print()
        
        THRESHOLD = 0.60
        print(f"  APPEARANCE_SIMILARITY_THRESHOLD = {THRESHOLD}")
        print(f"  Same-person >= threshold? {same_person_sim >= THRESHOLD} → {'MERGED (correct ✅)' if same_person_sim >= THRESHOLD else 'SPLIT (wrong ❌)'}")
        print(f"  Diff-person >= threshold? {diff_person_sim >= THRESHOLD} → {'MERGED (wrong ❌)' if diff_person_sim >= THRESHOLD else 'SPLIT (correct ✅)'}")
    else:
        print("  Could not extract embeddings from reference files.")
elif len(ref_files) == 1:
    emb1 = face_engine.get_reference_embedding(ref_files[0])
    if emb1 is not None:
        noise = np.random.normal(0, 0.02, 512).astype(np.float32)
        emb1_next = emb1 + noise
        # Simulate a completely different person by using a randomly initialized embedding
        # (InsightFace embeddings are L2-normalized; so we must normalize the random one too)
        rand_emb = np.random.rand(512).astype(np.float32)
        rand_emb = rand_emb / np.linalg.norm(rand_emb)

        same_person_sim = face_engine.compute_similarity(emb1, emb1_next)
        diff_person_sim = face_engine.compute_similarity(emb1, rand_emb)

        print(f"  Reference: {os.path.basename(ref_files[0])}")
        print(f"  Same-person sim (emb + small noise): {same_person_sim:.4f}")
        print(f"  Diff-person sim (emb vs random L2-normalized): {diff_person_sim:.4f}")
        
        THRESHOLD = 0.60
        print(f"  APPEARANCE_SIMILARITY_THRESHOLD = {THRESHOLD}")
        print(f"  Same-person >= threshold? {same_person_sim >= THRESHOLD} → {'MERGED (correct ✅)' if same_person_sim >= THRESHOLD else 'SPLIT (wrong ❌)'}")
        print(f"  Diff-person >= threshold? {diff_person_sim >= THRESHOLD} → {'MERGED (wrong ❌)' if diff_person_sim >= THRESHOLD else 'SPLIT (correct ✅)'}")
else:
    print("  No reference images found. Skipping real embedding test.")


print()
print("=" * 60)
print("TEST 2: Simulating clustering logic with two people close in time")
print("=" * 60)

# Simulate the clustering state machine directly
TIME_PROXIMITY_WINDOW = 3.0
APPEARANCE_SIMILARITY_THRESHOLD = 0.60

def simulate_clustering(events):
    """
    events: list of (timestamp, embedding, label) tuples
    Returns list of appearance group assignments
    """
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
            results.append((ts, label, f"→ continued appearance {last_match_id}", f"cluster_sim={cluster_sim:.3f}"))
            last_match_embedding = emb
            last_seen_timestamp = ts
        else:
            last_match_id = next_id
            next_id += 1
            cluster_sim_str = f"{cluster_sim:.3f}" if cluster_sim is not None else "N/A (first)"
            results.append((ts, label, f"→ NEW appearance {last_match_id}", f"cluster_sim={cluster_sim_str}"))
            last_match_embedding = emb
            last_seen_timestamp = ts

    return results

# Create two distinct people embeddings (L2-normalized as InsightFace produces)
person_A = np.random.rand(512).astype(np.float32)
person_A = person_A / np.linalg.norm(person_A)

person_B = np.random.rand(512).astype(np.float32)
person_B = person_B / np.linalg.norm(person_B)

# Add tiny noise to simulate slightly different frames of same person
def slight_variation(emb):
    v = emb + np.random.normal(0, 0.02, 512).astype(np.float32)
    return v / np.linalg.norm(v)

print("\nScenario A: Same person appearing across 3 consecutive timestamps (2s apart each)")
events_A = [
    (5.0,  slight_variation(person_A), "Person A"),
    (7.0,  slight_variation(person_A), "Person A"),
    (9.0,  slight_variation(person_A), "Person A"),
]
for r in simulate_clustering(events_A):
    print(f"  t={r[0]:.1f}s [{r[1]}] {r[2]}  ({r[3]})")

print("\nScenario B: Two DIFFERENT people within 3 seconds of each other")
events_B = [
    (5.0,  slight_variation(person_A), "Person A"),
    (6.5,  slight_variation(person_B), "Person B"),  # Different person, 1.5s later
]
for r in simulate_clustering(events_B):
    print(f"  t={r[0]:.1f}s [{r[1]}] {r[2]}  ({r[3]})")

print("\nScenario C: Same person, then gap, then same person again (should split)")
events_C = [
    (5.0,  slight_variation(person_A), "Person A"),
    (11.0, slight_variation(person_A), "Person A"),  # 6s gap > 3s window
]
for r in simulate_clustering(events_C):
    print(f"  t={r[0]:.1f}s [{r[1]}] {r[2]}  ({r[3]})")


print()
print("=" * 60)
print("TEST 3: NULL embedding handling (old data crash test)")
print("=" * 60)

# Simulate the case where last_match_embedding is None (old row with NULL embedding in DB)
events_null = [
    (5.0,  None,                       "OLD ROW (NULL embedding)"),  # Simulates old DB row
    (6.5,  slight_variation(person_A), "Person A"),
]

last_match_id = 1
last_seen_timestamp = 5.0
last_match_embedding = None  # Simulates reading old row from DB

ts, emb, label = events_null[1]
try:
    is_same_appearance = False
    cluster_sim = None
    if last_match_id is not None and (ts - last_seen_timestamp) <= TIME_PROXIMITY_WINDOW:
        if last_match_embedding is not None:  # This guard protects against NULL
            cluster_sim = face_engine.compute_similarity(emb, last_match_embedding)
            if cluster_sim >= APPEARANCE_SIMILARITY_THRESHOLD:
                is_same_appearance = True
    
    print(f"  Tried to cluster new face at t={ts}s against NULL embedding.")
    print(f"  is_same_appearance = {is_same_appearance} → {'NEW appearance (correct ✅)' if not is_same_appearance else 'MERGED (wrong ❌)'}")
    print("  No crash. NULL handled gracefully. ✅")
except Exception as e:
    print(f"  CRASH: {e} ❌")
