import asyncio
import websockets
import requests
import json
import os

API_BASE = "http://127.0.0.1:8000"
WS_BASE = "ws://127.0.0.1:8000/ws/videos"

async def test_websocket():
    # 1. Upload video
    print("Uploading video...")
    with open("test_long_vid.mp4", "rb") as f:
        res = requests.post(f"{API_BASE}/videos/upload", files={"file": ("test_long_vid.mp4", f, "video/mp4")})
    video_id = res.json()["video_id"]
    print(f"Video ID: {video_id}")

    # 2. Upload reference
    print("Uploading reference...")
    with open("ref_face1.jpg", "rb") as f:
        requests.post(f"{API_BASE}/videos/{video_id}/reference", files={"file": ("ref_face1.jpg", f, "image/jpeg")})

    # 3. Connect to WebSocket
    ws_url = f"{WS_BASE}/{video_id}"
    print(f"Connecting to {ws_url}...")
    
    async with websockets.connect(ws_url) as ws:
        print("Connected to WebSocket! Starting search...")
        
        # 4. Start search
        requests.post(f"{API_BASE}/videos/{video_id}/search")
        
        # 5. Listen for messages
        try:
            while True:
                msg = await ws.recv()
                data = json.loads(msg)
                
                # Format output nicely for the user
                if data["type"] == "progress":
                    print(f"PROGRESS: {data['progress_pct']}%")
                elif data["type"] == "match":
                    m = data['match']
                    print(f"NEW MATCH: ts={m['timestamp']}s, conf={m['confidence_pct']}%")
                elif data["type"] == "match_update":
                    m = data['match']
                    print(f"MATCH UPDATED: id={m['id']}, conf={m['confidence_pct']}%")
                elif data["type"] == "done":
                    print(f"DONE: faces_detected={data['faces_detected']}, faces_rejected={data['faces_rejected']}")
                    break
                else:
                    print(f"OTHER EVENT: {data}")
        except websockets.exceptions.ConnectionClosed:
            print("WebSocket closed.")

if __name__ == "__main__":
    asyncio.run(test_websocket())
