import subprocess
import sys
import os
import time

def main():
    # Paths to the venv executables for Windows
    venv_scripts = os.path.join(os.getcwd(), "venv", "Scripts")
    uvicorn_exe = os.path.join(venv_scripts, "uvicorn.exe")
    celery_exe = os.path.join(venv_scripts, "celery.exe")
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"

    if not os.path.exists(uvicorn_exe):
        print("Error: Virtual environment not found or uvicorn is not installed in venv/Scripts.")
        sys.exit(1)

    print("Starting FaceTrack Services...")

    processes = []

    try:
        # 1. Start FastAPI Backend
        print("-> Starting Backend (Uvicorn)...")
        backend_process = subprocess.Popen(
            [uvicorn_exe, "backend.main:app", "--reload", "--port", "8000"],
            cwd=os.getcwd()
        )
        processes.append(("Backend", backend_process))

        # 2. Start Celery Worker
        print("-> Starting Celery Worker...")
        celery_process = subprocess.Popen(
            [celery_exe, "-A", "backend.celery_app", "worker", "--loglevel=info", "-P", "solo"],
            cwd=os.getcwd()
        )
        processes.append(("Celery", celery_process))

        # 3. Start Frontend (Vite)
        print("-> Starting Frontend (Vite)...")
        frontend_process = subprocess.Popen(
            [npm_cmd, "run", "dev"],
            cwd=os.path.join(os.getcwd(), "frontend")
        )
        processes.append(("Frontend", frontend_process))

        print("\n=======================================================")
        print("All services are starting up!")
        print("Backend API: http://localhost:8000")
        print("Frontend UI: http://localhost:5173")
        print("Press Ctrl+C in this terminal to stop all services.")
        print("=======================================================\n")

        # Keep main thread alive waiting for processes
        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        print("\nCtrl+C detected. Shutting down all services...")
        for name, p in processes:
            print(f"Stopping {name}...")
            p.terminate()
            p.wait(timeout=5)
        print("Shutdown complete. Goodbye!")

if __name__ == "__main__":
    main()
