from playwright.sync_api import sync_playwright
import time
import os
import json

ARTIFACT_DIR = r"C:\Users\priya\.gemini\antigravity-ide\brain\14685699-c6ed-4a18-8583-c187da6e197e"

def setup_mock(page, det, rej):
    def route_handler(route):
        url = route.request.url
        if "/status" in url and route.request.method == "GET":
            route.fulfill(json={"status": "done", "progress": 100, "faces_detected": det, "faces_rejected": rej, "error": None})
        elif "/matches" in url and route.request.method == "GET":
            route.fulfill(json={"matches": []})
        else:
            route.continue_()
    page.route("**/*", route_handler)

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        
        # Scenario 1: Zero faces detected
        page.goto("http://localhost:5173/")
        setup_mock(page, 0, 0)
        page.set_input_files('input[type="file"][accept="video/*"]', "test_faces.mp4")
        page.click('button:has-text("Next: Upload Reference Photos →")')
        page.wait_for_selector('h2:has-text("Upload Reference Photos")')
        page.set_input_files('input[type="file"][accept="image/*"]', "ref_face1.jpg")
        page.wait_for_selector("img.ref-thumbnail")
        page.click("button:has-text('Start Search')")
        page.wait_for_selector("text=No faces were detected in this video at all.")
        time.sleep(0.5)
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "empty_zero_faces.png"))
        btn = page.locator("button:has-text('Download PDF Report')")
        print("Scenario 1 Download PDF disabled attribute:", btn.get_attribute("disabled"))
        page.unroute("**/*")
        
        # Scenario 2: Quality rejected
        page.goto("http://localhost:5173/")
        setup_mock(page, 15, 15)
        page.set_input_files('input[type="file"][accept="video/*"]', "test_faces.mp4")
        page.click('button:has-text("Next: Upload Reference Photos →")')
        page.wait_for_selector('h2:has-text("Upload Reference Photos")')
        page.set_input_files('input[type="file"][accept="image/*"]', "ref_face1.jpg")
        page.wait_for_selector("img.ref-thumbnail")
        page.click("button:has-text('Start Search')")
        page.wait_for_selector("text=15 faces were detected but rejected as too low-quality")
        time.sleep(0.5)
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "empty_quality_rejected.png"))
        btn = page.locator("button:has-text('Download PDF Report')")
        print("Scenario 2 Download PDF disabled attribute:", btn.get_attribute("disabled"))
        page.unroute("**/*")
        
        # Scenario 3: Compared but no match
        page.goto("http://localhost:5173/")
        setup_mock(page, 10, 5) # 10 detected, 5 rejected (so 5 compared but didn't match)
        page.set_input_files('input[type="file"][accept="video/*"]', "test_faces.mp4")
        page.click('button:has-text("Next: Upload Reference Photos →")')
        page.wait_for_selector('h2:has-text("Upload Reference Photos")')
        page.set_input_files('input[type="file"][accept="image/*"]', "ref_face1.jpg")
        page.wait_for_selector("img.ref-thumbnail")
        page.click("button:has-text('Start Search')")
        page.wait_for_selector("text=10 faces were detected and compared, but none matched")
        time.sleep(0.5)
        page.screenshot(path=os.path.join(ARTIFACT_DIR, "empty_no_match.png"))
        btn = page.locator("button:has-text('Download PDF Report')")
        print("Scenario 3 Download PDF disabled attribute:", btn.get_attribute("disabled"))
        page.unroute("**/*")
        
        browser.close()

if __name__ == "__main__":
    run()
