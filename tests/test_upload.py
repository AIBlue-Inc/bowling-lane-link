import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

from edge.upload_queue import UploadQueue
from edge.uploader import Uploader, UploadServer


class UploadTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.path = folder / "sample.bin"
        self.path.write_bytes(b"sample")
        self.database = folder / "uploads.db"
        self.server = Mock(spec=UploadServer)
        self.server.request_address.return_value = "1"
        self.server.send.return_value = 200
        self.server.confirm.return_value = True
        self.now = 10
        self.open_queue()
        self.queue.add(1, "전방", self.path)

    def open_queue(self):
        settings = Path(__file__).resolve().parents[1] / "edge" / "config.example.json"
        config = json.loads(settings.read_text(encoding="utf-8"))
        self.db = self.enterContext(closing(sqlite3.connect(self.database)))
        self.queue = UploadQueue(self.db)
        self.uploader = Uploader(
            self.queue, self.server, clock=lambda: self.now, **config["retry"]
        )

    def test_one_entry_per_throw_and_camera(self):
        self.assertFalse(self.queue.add(1, "전방", self.path))
        self.assertTrue(self.queue.add(1, "후방", self.path.with_name("rear.bin")))
        self.assertTrue(self.queue.add(2, "전방", self.path.with_name("next.bin")))

    def test_delete_after_confirmation(self):
        self.assertEqual(self.uploader.run_once(), "uploaded")
        self.assertEqual(self.server.mock_calls, [
            call.request_address(1, "전방"),
            call.send("1", self.path),
            call.confirm("1", 6),
        ])
        self.assertFalse(self.path.exists())
        self.assertFalse(self.queue.add(1, "전방", self.path))
        self.assertEqual(self.uploader.run_once(), "idle")

    def test_retry_after_restart(self):
        self.server.send.side_effect = [ConnectionError(), 200]
        self.assertEqual(self.uploader.run_once(), "retry")
        self.assertTrue(self.path.exists())
        self.db.close()
        self.open_queue()
        self.assertEqual(self.uploader.run_once(), "idle")
        self.now += 1
        self.assertEqual(self.uploader.run_once(), "uploaded")
        self.assertFalse(self.path.exists())

    def test_retry_intervals(self):
        self.server.request_address.side_effect = TimeoutError
        for wait in (1, 2, 4, 8, 16, 32, 60, 60):
            with self.subTest(wait=wait):
                self.assertEqual(self.uploader.run_once(), "retry")
                self.now += wait - 1
                self.assertEqual(self.uploader.run_once(), "idle")
                self.now += 1
        self.server.request_address.side_effect = None
        self.assertEqual(self.uploader.run_once(), "uploaded")

    def test_waiting_file_does_not_block_other_camera(self):
        rear = self.path.with_name("rear.bin")
        rear.write_bytes(b"sample")
        self.queue.add(1, "후방", rear)
        self.server.send.side_effect = [503, 200]
        self.assertEqual(self.uploader.run_once(), "retry")
        self.assertEqual(self.uploader.run_once(), "uploaded")
        self.assertTrue(self.path.exists())
        self.assertFalse(rear.exists())

    def test_expired_address(self):
        self.server.request_address.side_effect = ["1", "2"]
        self.server.send.side_effect = [403, 200]
        self.assertEqual(self.uploader.run_once(), "uploaded")
        attempts = [call("1", self.path), call("2", self.path)]
        self.assertEqual(self.server.send.call_args_list, attempts)
        self.server.confirm.assert_called_once_with("2", 6)

    def test_size_mismatch(self):
        self.server.request_address.side_effect = ["1", "2"]
        self.server.confirm.side_effect = [False, True]
        self.assertEqual(self.uploader.run_once(), "uploaded")
        self.assertEqual(self.server.confirm.call_args_list, [call("1", 6), call("2", 6)])
        self.server.send.assert_called_with("2", self.path)

    def test_repeated_mismatch_keeps_file(self):
        self.server.confirm.return_value = False
        self.assertEqual(self.uploader.run_once(), "retry")
        self.assertTrue(self.path.exists())
        self.assertEqual(self.uploader.run_once(), "idle")

    def test_confirmation_timeout_keeps_file(self):
        self.server.confirm.side_effect = TimeoutError
        self.assertEqual(self.uploader.run_once(), "retry")
        self.assertTrue(self.path.exists())

    def test_resume_interrupted_deletion(self):
        with patch.object(Path, "unlink", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.uploader.run_once()
        self.db.close()
        self.open_queue()
        self.assertEqual(self.uploader.run_once(), "uploaded")
        self.server.send.assert_called_once()
        self.assertFalse(self.path.exists())
