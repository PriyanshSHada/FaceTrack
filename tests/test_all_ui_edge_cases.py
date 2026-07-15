from playwright.sync_api import sync_playwright
import time
import os
import json

ARTIFACT_DIR = r"C:\Users\priya\.gemini\antigravity-ide\brain\14685699-c6ed-4a18-8583-c187da6e197e"

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        print("--- Testing Case Selection ---")
        page.goto("http://localhost:5173/")
        page.select_option("select", value="new")
        page.wait_for_selector('input[placeholder="Enter new case name"]')
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_new_case_input.png"))
        print("Pass: + New Case toggle displays input field.")

        print("\n--- Testing Reference Upload & Delete ---")
        ref_counter = {"value": 0}
        def route_handler_uploads(route):
            url = route.request.url
            if "/videos/upload" in url:
                route.fulfill(json={"video_id": 999, "server_filename": "test_faces.mp4", "case_id": "legacy"})
            elif "/reference" in url:
                if route.request.method == "POST":
                    ref_counter["value"] += 1
                    route.fulfill(json={"reference_id": ref_counter["value"], "filename": "ref.jpg"})
                elif route.request.method == "DELETE":
                    route.fulfill(json={"status": "deleted"})
                else:
                    route.continue_()
            else:
                route.continue_()
        page.route("**/*", route_handler_uploads)
        
        page.set_input_files('input[type="file"][accept="video/*"]', "test_faces.mp4")
        page.locator('.primary-btn').click()
        page.wait_for_selector('text="Reference Photos"')
        
        page.set_input_files('input[type="file"][accept="image/*"]', "ref_face1.jpg")
        page.wait_for_selector('img.ref-thumbnail')
        page.set_input_files('input[type="file"][accept="image/*"]', "ref_face2.jpg")
        # Wait for both thumbnails
        page.wait_for_function('document.querySelectorAll("img.ref-thumbnail").length === 2')
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_two_references.png"))
        print("Pass: Successfully uploaded multiple references.")
        
        # Click the delete button on the first one
        page.locator('.ref-delete-btn').first.click()
        page.wait_for_function('document.querySelectorAll("img.ref-thumbnail").length === 1')
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_delete_reference.png"))
        print("Pass: Successfully deleted a reference.")
        page.unroute("**/*")

        print("\n--- Testing Cancel Mid-Search ---")
        # Mock endpoints for processing state
        is_cancelled = {"value": False}
        def route_handler_processing(route):
            url = route.request.url
            if "/videos/upload" in url:
                route.fulfill(json={"video_id": 999, "server_filename": "test_faces.mp4", "case_id": "legacy"})
            elif "/reference" in url:
                route.fulfill(json={"reference_id": 1, "filename": "ref.jpg"})
            elif "/search" in url:
                route.fulfill(json={"job_id": "job123"})
            elif "/status" in url and route.request.method == "GET":
                if is_cancelled["value"]:
                    route.fulfill(json={"status": "cancelled"})
                else:
                    route.fulfill(json={"status": "processing", "progress": 50, "faces_detected": 10, "faces_rejected": 0, "error": None})
            elif "/cancel" in url and route.request.method == "POST":
                is_cancelled["value"] = True
                route.fulfill(json={"status": "cancelled"})
            else:
                route.continue_()
                
        page.route("**/*", route_handler_processing)
        page.click('button:has-text("Start Search")')
        page.wait_for_selector("text=Extracting frames")
        
        # Click Cancel
        page.click('button:has-text("Cancel Search")')
        page.wait_for_selector("text=Search cancelled.")
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_cancel_search.png"))
        print("Pass: Successfully cancelled search mid-way.")
        page.unroute("**/*")

        print("\n--- Testing Restart Search ('Start Over') ---")
        # We are on the cancelled screen. There is a 'Start a new search below' message and the video upload form is shown on the left!
        # Because we cancelled, status='cancelled' and video upload is visible. 
        # But wait, there is no "Start Over" button when cancelled, you just select a video.
        # "Start Over" button is in the ref_upload state on the right! Let's get back to ref_upload state to click it.
        page.goto("http://localhost:5173/")
        page.set_input_files('input[type="file"][accept="video/*"]', "test_faces.mp4")
        page.locator('.primary-btn').click()
        page.wait_for_selector('text="Reference Photos"')
        # Click Start Over
        page.click('button:has-text("Start Over")')
        page.wait_for_selector('h2:has-text("Upload a video to begin")')
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_start_over.png"))
        print("Pass: Successfully restarted search with 'Start Over'.")

        print("\n--- Testing Empty State Messages & PDF Button ---")
        def setup_empty_mock(p_page, det, rej):
            def route_handler(route):
                url = route.request.url
                if "/videos/upload" in url:
                    route.fulfill(json={"video_id": 999, "server_filename": "test_faces.mp4", "case_id": "legacy"})
                elif "/reference" in url:
                    route.fulfill(json={"reference_id": 1, "filename": "ref.jpg"})
                elif "/search" in url:
                    route.fulfill(json={"job_id": "job123"})
                elif "/status" in url and route.request.method == "GET":
                    route.fulfill(json={"status": "done", "progress": 100, "faces_detected": det, "faces_rejected": rej, "error": None})
                elif "/matches" in url and route.request.method == "GET":
                    route.fulfill(json={"matches": []})
                else:
                    route.continue_()
            p_page.route("**/*", route_handler)

        for scenario, det, rej, text in [
            ("Zero faces", 0, 0, "No faces were detected in this video at all."),
            ("Quality rejected", 15, 15, "15 faces were detected but rejected as too low-quality"),
            ("No match", 10, 5, "10 faces were detected and compared, but none matched")
        ]:
            page.goto("http://localhost:5173/")
            setup_empty_mock(page, det, rej)
            page.set_input_files('input[type="file"][accept="video/*"]', "test_faces.mp4")
            page.locator('.primary-btn').click()
            page.set_input_files('input[type="file"][accept="image/*"]', "ref_face1.jpg")
            page.wait_for_selector("img.ref-thumbnail")
            page.click("button:has-text('Start Search')")
            page.wait_for_selector(f"text={text}")
            
            btn = page.locator("button:has-text('Download PDF')")
            disabled_attr = btn.get_attribute("disabled")
            if disabled_attr is not None:
                print(f"Pass: Empty state '{scenario}' displayed correctly. PDF Button is disabled.")
            else:
                print(f"FAIL: Empty state '{scenario}' displayed correctly. PDF Button is NOT disabled.")
            page.unroute("**/*")

        print("\n--- Testing Verification Badges ---")
        def route_handler_matches(route):
            url = route.request.url
            if "/videos/upload" in url:
                route.fulfill(json={"video_id": 999, "server_filename": "test_faces.mp4", "case_id": "legacy"})
            elif "/reference" in url:
                route.fulfill(json={"reference_id": 1, "filename": "ref.jpg"})
            elif "/search" in url:
                route.fulfill(json={"job_id": "job123"})
            elif "/status" in url and route.request.method == "GET":
                route.fulfill(json={"status": "done", "progress": 100, "faces_detected": 10, "faces_rejected": 0, "error": None})
            elif "/matches" in url and route.request.method == "GET":
                # Return 1 fake match
                route.fulfill(json={"matches": [{
                    "id": 101,
                    "timestamp": 1.5,
                    "confidence_pct": 95,
                    "verification_status": "unverified",
                    "thumbnail_url": "/fake_thumbnail.jpg",
                    "reference_id": 1
                }]})
            elif "/matches/" in url and "/verify" in url and route.request.method == "POST":
                # Extract boolean from request
                data = json.loads(route.request.post_data)
                is_valid = data.get("is_valid")
                route.fulfill(json={"status": "success", "match_id": 101, "is_verified": is_valid})
            else:
                route.continue_()

        page.goto("http://localhost:5173/")
        page.route("**/*", route_handler_matches)
        page.set_input_files('input[type="file"][accept="video/*"]', "test_faces.mp4")
        page.locator('.primary-btn').click()
        page.set_input_files('input[type="file"][accept="image/*"]', "ref_face1.jpg")
        page.wait_for_selector("img.ref-thumbnail")
        page.click("button:has-text('Start Search')")
        
        # Wait for matches
        page.wait_for_selector('h3:has-text("Matches")')
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_badge_unverified.png"))
        
        # Click Confirm
        page.click("button.verify-confirm")
        page.wait_for_selector(".verification-badge") # wait for badge to appear
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_badge_confirmed.png"))
        print("Pass: Clicked Confirm, badge appeared.")
        
        # Hover and click to change decision
        badge = page.locator(".verification-badge").first
        badge.hover()
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_badge_hover.png"))
        
        # Click the badge to change decision
        badge.click()
        # Verify it went back to unverified buttons
        page.wait_for_selector("button.verify-confirm")
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_badge_changed.png"))
        print("Pass: Clicked Change Decision, went back to confirm/reject.")
        
        # Click Reject
        page.click("button.verify-reject")
        page.wait_for_selector(".verification-badge") # wait for badge to appear
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "test_badge_rejected.png"))
        print("Pass: Clicked Reject, badge appeared.")

        browser.close()

if __name__ == "__main__":
    run()
