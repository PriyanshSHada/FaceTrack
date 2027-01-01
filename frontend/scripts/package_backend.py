import os
import shutil
import subprocess
import sys
from pathlib import Path

FRONTEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = FRONTEND_DIR.parent
STAGING_DIR = FRONTEND_DIR / "build"
BACKEND_OUTPUT_DIR = STAGING_DIR / "backend-runtime"
MODEL_OUTPUT_DIR = STAGING_DIR / "model"
MODEL_SOURCE_DIR = Path(
    os.environ.get(
        "FACETRACK_MODEL_DIR",
        Path.home() / ".insightface" / "models" / "buffalo_l",
    )
).expanduser()


def run_pyinstaller():
    if sys.version_info < (3, 12):
        raise RuntimeError(
            "FaceTrack installers require Python 3.12 or newer for the "
            "pinned NumPy and InsightFace/ONNX runtime."
        )

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name",
        "facetrack-api",
        "--paths",
        str(REPO_DIR),
        "--hidden-import",
        "backend.main",
        "--hidden-import",
        "insightface.app.face_analysis",
        "--hidden-import",
        "insightface.model_zoo.model_zoo",
        "--collect-binaries",
        "insightface",
        "--collect-data",
        "insightface",
        "--collect-binaries",
        "onnxruntime",
        "--collect-binaries",
        "cv2",
        "--collect-binaries",
        "reportlab",
        "--collect-data",
        "reportlab",
        "--copy-metadata",
        "insightface",
        "--distpath",
        str(BACKEND_OUTPUT_DIR),
        "--specpath",
        str(STAGING_DIR),
        "--workpath",
        str(STAGING_DIR / "pyinstaller-work"),
        str(REPO_DIR / "backend" / "desktop_entry.py"),
    ]
    subprocess.run(command, cwd=REPO_DIR, check=True)


def stage_model():
    sys.path.insert(0, str(REPO_DIR))
    from backend.model_assets import BUFFALO_L_MODEL_FILES

    if not MODEL_SOURCE_DIR.is_dir():
        raise FileNotFoundError(
            f"InsightFace model directory not found: {MODEL_SOURCE_DIR}. "
            "Install the licensed buffalo_l model files first, or set "
            "FACETRACK_MODEL_DIR to their directory."
        )
    missing = [name for name in BUFFALO_L_MODEL_FILES if not (MODEL_SOURCE_DIR / name).is_file()]
    if missing:
        raise FileNotFoundError(
            f"Model files missing from {MODEL_SOURCE_DIR}: {', '.join(missing)}"
        )

    target = MODEL_OUTPUT_DIR / "models" / "buffalo_l"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(MODEL_SOURCE_DIR, target)


def stage_icons():
    from PIL import Image

    source = FRONTEND_DIR / "public" / "logo-icon.png"
    output_dir = FRONTEND_DIR / "build-resources"
    output_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as image:
        icon = image.convert("RGBA")
        icon.save(output_dir / "icon.png", format="PNG")
        icon.save(
            output_dir / "icon.ico",
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )


def main():
    BACKEND_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    run_pyinstaller()
    stage_model()
    stage_icons()
    print(f"Packaged backend: {BACKEND_OUTPUT_DIR}")
    print(f"Packaged model: {MODEL_OUTPUT_DIR}")


if __name__ == "__main__":
    main()
