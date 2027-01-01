import asyncio
import importlib
import json
import os
import sqlite3
import tempfile
from threading import Thread
import unittest

from backend.events import publish, subscribe, unsubscribe


class LocalStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        os.environ["FACETRACK_DATA_DIR"] = self.temp_dir.name

        import backend.models

        self.models = importlib.reload(backend.models)
        self.models.init_db()

    def test_sqlite_adapter_stores_embeddings_and_returns_inserted_ids(self):
        with self.models.get_db() as conn:
            case_id = conn.execute(
                "INSERT INTO cases (name) VALUES (%s) RETURNING id",
                ("Local case",),
            ).fetchone()["id"]
            video_id = conn.execute(
                "INSERT INTO videos (filename, storage_path, case_id) "
                "VALUES (%s, %s, %s) RETURNING id",
                ("clip.mp4", "/local/clip.mp4", case_id),
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO reference_images "
                "(video_id, filename, storage_path, embedding, case_id) "
                "VALUES (%s, %s, %s, %s, %s)",
                (video_id, "face.jpg", "/local/face.jpg", "[0.1, 0.9]", case_id),
            )
            reference = conn.execute(
                "SELECT embedding FROM reference_images WHERE video_id = %s FOR UPDATE",
                (video_id,),
            ).fetchone()

        self.assertEqual(reference["embedding"], "[0.1, 0.9]")

    def test_audit_log_stays_append_only(self):
        with self.models.get_db() as conn:
            cursor = conn.execute(
                "INSERT INTO cases (name) VALUES (%s) RETURNING id",
                ("Audit case",),
            )
            case_id = cursor.fetchone()["id"]
            conn.execute(
                "INSERT INTO audit_log (case_id, action, actor, metadata) "
                "VALUES (%s, %s, %s, %s)",
                (case_id, "case_created", "Local user", "{}"),
            )
            conn.commit()

            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "UPDATE audit_log SET actor = %s WHERE case_id = %s",
                    ("changed", case_id),
                )

    def test_deleting_a_case_does_not_rewrite_its_audit_history(self):
        with self.models.get_db() as conn:
            case_id = conn.execute(
                "INSERT INTO cases (name) VALUES (%s) RETURNING id",
                ("Retained audit case",),
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO audit_log (case_id, action, actor, metadata) "
                "VALUES (%s, %s, %s, %s)",
                (case_id, "case_closed", "Local user", "{}"),
            )
            conn.commit()
            conn.execute("DELETE FROM cases WHERE id = %s", (case_id,))
            conn.commit()
            log = conn.execute(
                "SELECT case_id, action FROM audit_log WHERE case_id = %s",
                (case_id,),
            ).fetchone()

        self.assertEqual(log, {"case_id": case_id, "action": "case_closed"})

    def test_video_events_publish_from_worker_threads(self):
        async def receive_event():
            queue = await subscribe(42)
            worker = Thread(
                target=publish,
                args=(42, "progress", {"progress_pct": 25}),
            )
            worker.start()
            message = await asyncio.wait_for(queue.get(), timeout=1)
            worker.join()
            await unsubscribe(42, queue)
            return json.loads(message)

        self.assertEqual(
            asyncio.run(receive_event()),
            {"type": "progress", "progress_pct": 25},
        )


if __name__ == "__main__":
    unittest.main()
