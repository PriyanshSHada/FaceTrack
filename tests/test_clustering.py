from backend.models import get_db
from backend.video_processor import process_video_task

def run_test():
    with get_db() as db:
        videos = db.execute('SELECT id, filename, storage_path FROM videos').fetchall()
        refs = db.execute('SELECT id, video_id FROM reference_images').fetchall()
        
        print(f"Found {len(videos)} videos and {len(refs)} references.")
        for v in videos:
            print(f"Video ID: {v['id']}, Path: {v['storage_path']}")
            
        for v in videos[:10]:
            test_video_id = v['id']
            print(f"\nRunning process_video_task synchronously for video {test_video_id}...")
            
            # Clean up old matches for this video to get a clean run
            db.execute("DELETE FROM matches WHERE video_id = %s", (test_video_id,))
            db.commit()
            
            # Run the task directly (bypassing celery)
            try:
                process_video_task(test_video_id)
            except Exception as e:
                pass
                
            # Verify matches
            matches = db.execute("SELECT id, frame_timestamp, confidence_pct FROM matches WHERE video_id = %s ORDER BY frame_timestamp", (test_video_id,)).fetchall()
            if len(matches) > 0:
                print("\nResulting Matches in DB:")
                for m in matches:
                    print(dict(m))

if __name__ == "__main__":
    run_test()
