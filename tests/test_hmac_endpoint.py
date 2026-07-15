import requests
import json
import time
import os

BASE_URL = "http://127.0.0.1:8000"

def run_test():
    # 1. Download a report for video 123 (we know it exists from previous test)
    print("Generating report for video 123...")
    res = requests.get(f"{BASE_URL}/videos/123/report")
    res.raise_for_status()
    
    pdf_bytes = res.content
    print(f"Downloaded report, size: {len(pdf_bytes)} bytes.")
    
    # Check if signature exists in the raw text
    if b"HMAC_SIGNATURE_" in pdf_bytes:
        print("Signature FOUND in the PDF bytes!")
    else:
        print("ERROR: Signature NOT FOUND in the PDF bytes!")
        return
        
    # 2. Verify unmodified PDF
    print("\nVerifying unmodified PDF...")
    files = {"file": ("test_report.pdf", pdf_bytes, "application/pdf")}
    res = requests.post(f"{BASE_URL}/reports/verify", files=files)
    res.raise_for_status()
    verify_data = res.json()
    print(f"Verify result (Unmodified): {verify_data}")
    assert verify_data.get("verified") is True, "Unmodified PDF failed verification!"
    
    # 3. Tamper with PDF (change something in the metadata or text)
    print("\nTampering with PDF...")
    # Change actual report data in the bytes (e.g. status)
    tampered_bytes = pdf_bytes.replace(b"UNVERIFIED", b"CONFIRMED ", 1)
    
    if tampered_bytes != pdf_bytes:
        print("Tampered successfully (modified a match's status from UNVERIFIED to CONFIRMED).")
    else:
        # Fallback if the replacement didn't match
        idx = len(pdf_bytes) // 2
        tampered_bytes = pdf_bytes[:idx] + bytes([pdf_bytes[idx] ^ 0xFF]) + pdf_bytes[idx+1:]
        print("Tampered successfully (flipped a byte).")
        
    files = {"file": ("test_report_tampered.pdf", tampered_bytes, "application/pdf")}
    res = requests.post(f"{BASE_URL}/reports/verify", files=files)
    res.raise_for_status()
    verify_data = res.json()
    print(f"Verify result (Tampered): {verify_data}")
    assert verify_data.get("verified") is False, "Tampered PDF falsely passed verification!"
    
    # 4. Check audit log for metadata signature
    print("\nChecking audit log...")
    # Fetch case_id for video 123
    import psycopg2
    conn = psycopg2.connect("dbname=facetrackdb user=facetrack password=facetrackpassword host=localhost port=5432")
    cur = conn.cursor()
    cur.execute("SELECT case_id FROM videos WHERE id = 123")
    case_id = cur.fetchone()[0]
    
    res = requests.get(f"{BASE_URL}/cases/{case_id}/audit-log")
    logs = res.json()["audit_log"]
    for log in reversed(logs):
        if log["action"] == "report_exported" and log["video_id"] == 123:
            metadata = log["metadata"]
            print(f"Audit log metadata: {metadata}")
            assert "signature" in metadata, "Signature missing from audit log metadata"
            assert metadata["signature"] != "un-signable", "Signature was un-signable!"
            print("Audit log verification passed!")
            break

if __name__ == "__main__":
    run_test()
