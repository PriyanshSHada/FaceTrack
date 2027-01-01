import importlib
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend import models


class WorkerRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data_dir = Path(self.tmp.name)
        self.data_patch = patch.multiple(models, DATA_DIR=self.data_dir, DATABASE_PATH=self.data_dir / 'test.sqlite3')
        self.data_patch.start()
        self.addCleanup(self.data_patch.stop)
        models.init_db()
        self.cv2 = MagicMock()
        self.numpy = MagicMock()
        engine = types.ModuleType('backend.face_engine')
        engine.face_engine = MagicMock()
        with patch.dict(sys.modules, {'cv2': self.cv2, 'numpy': self.numpy, 'backend.face_engine': engine}):
            sys.modules.pop('backend.video_processor', None)
            self.worker = importlib.import_module('backend.video_processor')
        self.addCleanup(sys.modules.pop, 'backend.video_processor', None)
        self.worker.DATA_DIR = self.data_dir
        self.worker._publish_event = MagicMock()

    def make_video(self, cancel=False, reference=False):
        with models.get_db() as conn:
            video_id = conn.execute(
                "INSERT INTO videos (filename, storage_path, status, cancel_requested) VALUES (%s, %s, 'processing', %s) RETURNING id",
                ('clip.mp4', '/clip.mp4', cancel),
            ).fetchone()['id']
            if reference:
                conn.execute(
                    'INSERT INTO reference_images (video_id, filename, storage_path, embedding) VALUES (%s, %s, %s, %s)',
                    (video_id, 'face.jpg', '/face.jpg', json.dumps([1.0])),
                )
            conn.commit()
        return video_id

    def test_queued_cancellation_is_acknowledged_before_opening_media(self):
        video_id = self.make_video(cancel=True)
        self.worker.process_video_task(video_id)
        with models.get_db() as conn:
            video = conn.execute('SELECT status FROM videos WHERE id = %s', (video_id,)).fetchone()
        self.assertEqual(video['status'], 'cancelled')
        self.cv2.VideoCapture.assert_not_called()
        self.worker._publish_event.assert_called_once_with(video_id, 'cancelled', {})

    def test_thumbnails_directory_is_created_in_configured_data_directory(self):
        video_id = self.make_video(reference=True)
        embedding = MagicMock()
        embedding.dtype = self.numpy.float32
        self.numpy.asarray.return_value = embedding
        cap = self.cv2.VideoCapture.return_value
        cap.isOpened.side_effect = [True, False]
        cap.get.return_value = 30
        self.worker.process_video_task(video_id)
        self.assertTrue((self.data_dir / 'matches').is_dir())
        with models.get_db() as conn:
            video = conn.execute('SELECT status FROM videos WHERE id = %s', (video_id,)).fetchone()
        self.assertEqual(video['status'], 'done')

    def test_cancellation_at_end_of_video_does_not_become_done(self):
        video_id = self.make_video(reference=True)
        embedding = MagicMock()
        embedding.dtype = self.numpy.float32
        self.numpy.asarray.return_value = embedding
        cap = self.cv2.VideoCapture.return_value
        cap.isOpened.return_value = True
        cap.get.return_value = 30

        def finish_after_cancel():
            with models.get_db() as conn:
                conn.execute('UPDATE videos SET cancel_requested = TRUE WHERE id = %s', (video_id,))
                conn.commit()
            return False, None

        cap.read.side_effect = finish_after_cancel
        self.worker.process_video_task(video_id)
        with models.get_db() as conn:
            video = conn.execute('SELECT status FROM videos WHERE id = %s', (video_id,)).fetchone()
        self.assertEqual(video['status'], 'cancelled')
        self.worker._publish_event.assert_called_once_with(video_id, 'cancelled', {})

    def test_invalid_reference_data_fails_search_instead_of_leaving_it_processing(self):
        video_id = self.make_video(reference=True)
        with models.get_db() as conn:
            conn.execute('UPDATE reference_images SET embedding = %s WHERE video_id = %s', ('not-json', video_id))
            conn.commit()
        self.worker.process_video_task(video_id)
        with models.get_db() as conn:
            video = conn.execute('SELECT status, error_message FROM videos WHERE id = %s', (video_id,)).fetchone()
        self.assertEqual(video['status'], 'failed')
        self.assertTrue(video['error_message'])
        self.worker._publish_event.assert_called_once()
        self.assertEqual(self.worker._publish_event.call_args.args[1], 'failed')


if __name__ == '__main__':
    unittest.main()
