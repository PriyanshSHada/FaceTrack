import os
from pathlib import Path
import cv2
import numpy as np
from insightface.app import FaceAnalysis
from .model_assets import BUFFALO_L_MODEL_FILES

class FaceEngine:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(FaceEngine, cls).__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        # Initialize the buffalo_l model using CPU (as per Phase 1 specs)
        # Detection supplies the five keypoints used by recognition. The other
        # buffalo_l models are not used here and the 3D landmark model requires
        # extra data that is not present in the packaged desktop runtime.
        options = {
            'name': 'buffalo_l',
            'providers': ['CPUExecutionProvider'],
            'allowed_modules': ['detection', 'recognition'],
        }
        model_root = os.environ.get('FACETRACK_MODEL_ROOT')
        if model_root:
            model_dir = Path(model_root) / "models" / "buffalo_l"
            missing = [name for name in BUFFALO_L_MODEL_FILES if not (model_dir / name).is_file()]
            if missing:
                raise FileNotFoundError(
                    f"Offline buffalo_l model files are missing from {model_dir}: "
                    f"{', '.join(missing)}"
                )
            options['root'] = model_root
        self.app = FaceAnalysis(**options)
        if 'recognition' not in self.app.models:
            raise RuntimeError('The face recognition model is missing or could not be loaded')
        # Prepare the model with default det_size
        self.app.prepare(ctx_id=0, det_size=(640, 640))

    def get_reference_embedding(self, image_path: str):
        """
        Extracts the embedding for the largest face in the reference image.
        Returns: embedding as numpy array, or None if no face detected.
        """
        img = cv2.imread(image_path)
        if img is None:
            raise ValueError(f"Could not read image at {image_path}")
        
        faces = self.app.get(img)
        if not faces:
            return None
            
        if len(faces) == 1:
            return faces[0].embedding
            
        # If multiple faces, return the largest one by bounding box area
        largest_face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        return largest_face.embedding

    def detect_faces(self, img: np.ndarray):
        """
        Detects all faces in a video frame.
        Returns a list of face objects (containing bbox and embedding).
        """
        return self.app.get(img)

    @staticmethod
    def compute_similarity(embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        """
        Computes cosine similarity between two 512-dim embeddings.
        Returns float between -1.0 and 1.0 (typically > 0 for faces).
        """
        # insightface embeddings are usually L2-normalized, but we do it explicitly to be safe
        norm1 = np.linalg.norm(embedding1)
        norm2 = np.linalg.norm(embedding2)
        emb1_norm = embedding1 / (norm1 if norm1 > 0 else 1e-10)
        emb2_norm = embedding2 / (norm2 if norm2 > 0 else 1e-10)
        return float(np.dot(emb1_norm, emb2_norm))

# Singleton instance exported for use in other modules
face_engine = FaceEngine()
