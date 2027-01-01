import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = np = None

from backend import models


@unittest.skipIf(cv2 is None or np is None, 'OpenCV and NumPy are required')
class WorkerMatchTests(unittest.TestCase):
    def test_best_face_and_replacement_thumbnail_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            video_path = data / 'clip.avi'
            writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*'MJPG'), 3, (200, 120))
            if not writer.isOpened():
                self.skipTest('OpenCV MJPG writer unavailable')
            frame = np.random.default_rng(42).integers(0, 256, (120, 200, 3), dtype=np.uint8)
            for _ in range(3):
                writer.write(frame)
            writer.release()

            def face(score, x):
                return types.SimpleNamespace(bbox=np.array([x, 10, x + 70, 90]), embedding=np.array([score], dtype=np.float32))

            class FakeEngine:
                def __init__(self):
                    self.frames = iter([[face(.7, 10), face(.9, 100)], [face(.8, 10)], [face(.95, 10)]])
                def detect_faces(self, _frame):
                    return next(self.frames)
                def compute_similarity(self, first, second):
                    return float(first[0]) if second[0] == 1 else .99

            engine_module = types.ModuleType('backend.face_engine')
            engine_module.face_engine = FakeEngine()
            with patch.multiple(models, DATA_DIR=data, DATABASE_PATH=data / 'test.sqlite3'), patch.dict(sys.modules, {'backend.face_engine': engine_module}):
                models.init_db()
                sys.modules.pop('backend.video_processor', None)
                try:
                    worker = importlib.import_module('backend.video_processor')
                    worker.MOTION_THRESHOLD = -1
                    with models.get_db() as conn:
                        video_id = conn.execute("INSERT INTO videos (filename, storage_path, status) VALUES (%s, %s, 'processing') RETURNING id", ('clip.avi', str(video_path))).fetchone()['id']
                        conn.execute('INSERT INTO reference_images (video_id, filename, storage_path, embedding) VALUES (%s, %s, %s, %s)', (video_id, 'face.jpg', '/face.jpg', json.dumps([1])))
                        conn.commit()
                    worker.process_video_task(video_id)
                    with models.get_db() as conn:
                        video = conn.execute('SELECT status FROM videos WHERE id = %s', (video_id,)).fetchone()
                        matches = conn.execute('SELECT confidence_pct, thumbnail_path FROM matches WHERE video_id = %s', (video_id,)).fetchall()
                    self.assertEqual(video['status'], 'done')
                    self.assertEqual(len(matches), 1)
                    self.assertAlmostEqual(matches[0]['confidence_pct'], (.95 - .45) / .55 * 100, places=3)
                    self.assertTrue((data / 'matches' / matches[0]['thumbnail_path']).is_file())
                    self.assertEqual(len(list((data / 'matches').glob('*.jpg'))), 1)
                finally:
                    sys.modules.pop('backend.video_processor', None)


if __name__ == '__main__':
    unittest.main()
