import os
from pathlib import Path
import subprocess
import sys
import time


ROOT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT_DIR / "frontend"


def main():
    npm_command = "npm.cmd" if os.name == "nt" else "npm"
    processes = []

    try:
        backend_process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app", "--reload", "--port", "8000"],
            cwd=ROOT_DIR,
        )
        processes.append(("Backend", backend_process))

        frontend_process = subprocess.Popen(
            [npm_command, "run", "dev"],
            cwd=FRONTEND_DIR,
        )
        processes.append(("Frontend", frontend_process))

        print("FaceTrack development services are starting:")
        print("  Frontend: http://localhost:5173")
        print("  Backend:  http://localhost:8000")
        print("Press Ctrl+C to stop.")

        while all(process.poll() is None for _, process in processes):
            time.sleep(1)

        for name, process in processes:
            if process.poll() is not None:
                raise RuntimeError(f"{name} stopped with exit code {process.returncode}.")
    except KeyboardInterrupt:
        print("\nStopping FaceTrack...")
    finally:
        for _, process in processes:
            if process.poll() is None:
                process.terminate()
        for _, process in processes:
            if process.poll() is None:
                process.wait(timeout=5)


if __name__ == "__main__":
    main()
