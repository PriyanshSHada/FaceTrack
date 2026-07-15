import requests
import os
import uuid

BASE_URL = "http://127.0.0.1:8000"
test_failures = 0

def assert_status(res, expected_status, test_name):
    global test_failures
    if res.status_code != expected_status:
        print(f"FAIL: {test_name}. Expected {expected_status}, got {res.status_code}")
        print(f"Response: {res.text}")
        test_failures += 1
    else:
        print(f"PASS: {test_name}")

def run_tests():
    global test_failures
    
    # 1. Upload 0-byte video
    with open("empty.mp4", "wb") as f: pass
    with open("empty.mp4", "rb") as f:
        res = requests.post(f"{BASE_URL}/videos/upload", files={"file": ("empty.mp4", f)})
    assert_status(res, 400, "Upload 0-byte video")
    
    # 2. Upload text file as video
    with open("text.txt", "w") as f: f.write("hello world")
    with open("text.txt", "rb") as f:
        res = requests.post(f"{BASE_URL}/videos/upload", files={"file": ("text.txt", f)})
    assert_status(res, 400, "Upload text file as video")
    
    # 3. Create a case
    res = requests.post(f"{BASE_URL}/cases", json={"name": "Test Case"})
    assert_status(res, 200, "Create a case")
    if res.status_code == 200:
        case_id = res.json()["case_id"]
        
        # 4. Upload valid video
        # We need a small valid video to test upload. Let's use an existing one if possible.
        existing_video = "C:\\Project\\FaceTrack\\uploads\\videos\\01565eae73eb4632b0e0fada334cbb66_test_vid.mp4"
        if os.path.exists(existing_video):
            with open(existing_video, "rb") as f:
                res = requests.post(f"{BASE_URL}/videos/upload", data={"case_id": case_id}, files={"file": ("test_vid.mp4", f)})
            assert_status(res, 200, "Upload valid video")
            if res.status_code == 200:
                vid_id = res.json()["video_id"]
                
                # 5. Upload invalid reference (text file)
                with open("text.txt", "rb") as f:
                    res = requests.post(f"{BASE_URL}/videos/{vid_id}/reference", files={"file": ("text.jpg", f)})
                assert_status(res, 500, "Upload text file as reference (should fail cleanly)")
                
                # 6. Upload reference to non-existent video
                with open("text.txt", "rb") as f:
                    res = requests.post(f"{BASE_URL}/videos/99999/reference", files={"file": ("text.jpg", f)})
                assert_status(res, 404, "Upload reference to non-existent video")
                
                # 7. Cancel search that hasn't started
                res = requests.post(f"{BASE_URL}/videos/{vid_id}/cancel")
                assert_status(res, 400, "Cancel search that hasn't started")
                
                # 8. Start search without references
                res = requests.post(f"{BASE_URL}/videos/{vid_id}/search")
                # Wait, does the API fail if no references? We updated video_processor.py to fail the TASK, but does the API reject it?
                # The API allows it to queue, then the task fails.
                assert_status(res, 200, "Start search without references (queues task, fails async)")
                
                # Wait for task to fail
                import time
                time.sleep(2)
                res = requests.get(f"{BASE_URL}/videos/{vid_id}/status")
                if res.json()["status"] != "failed":
                    print("FAIL: Status should be failed since no references were uploaded")
                    test_failures += 1
                else:
                    print("PASS: Status correctly marked as failed when no references")
        else:
            print("SKIP: Missing valid video for further tests")
            
    # 9. Verify match with invalid status
    res = requests.post(f"{BASE_URL}/matches/99999/verify", json={"status": "maybe", "verified_by": "test"})
    assert_status(res, 400, "Verify match with invalid status")
    
    # 10. Generate report for non-existent video
    res = requests.get(f"{BASE_URL}/videos/99999/report")
    assert_status(res, 404, "Generate report for non-existent video")
    
    # Cleanup
    if os.path.exists("empty.mp4"): os.remove("empty.mp4")
    if os.path.exists("text.txt"): os.remove("text.txt")
    
    if test_failures > 0:
        print(f"\nCompleted with {test_failures} failures.")
    else:
        print("\nAll edge case tests passed.")

if __name__ == "__main__":
    run_tests()
