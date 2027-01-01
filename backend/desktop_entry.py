import os

import uvicorn


def main():
    port = int(os.environ.get("FACETRACK_PORT", "8000"))
    uvicorn.run("backend.main:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
