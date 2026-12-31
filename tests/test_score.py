import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from server.score_event import ScoreEvent
from server.score_receiver import Receipt, ScoreReceiver


class ScoreTests(unittest.TestCase):
    def setUp(self):
        db = self.enterContext(closing(sqlite3.connect(":memory:")))
        self.receiver = ScoreReceiver(db, {1, 2})
        self.event = ScoreEvent(number=101, sequence=1, lane=1, frame=1, roll=1, pins=7)

    def test_boundaries(self):
        for sequence, pins in enumerate((0, 10), start=1):
            event = ScoreEvent(sequence, sequence, 1, 10, 3, pins)
            self.assertEqual(self.receiver.receive(event).status, "stored")

    def test_invalid_fields(self):
        invalid = {
            "number": [0, 2**63],
            "sequence": [0, 100_001],
            "lane": [0, -1],
            "frame": [0, 11],
            "roll": [0, 4],
            "pins": [-1, 11, True, "7", 7.0, None],
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    replace(self.event, **{field: value})

    def test_unknown_lane(self):
        with self.assertRaises(ValueError):
            self.receiver.receive(replace(self.event, lane=3))

    def test_duplicate_after_reopening_database(self):
        folder = self.enterContext(TemporaryDirectory())
        path = Path(folder) / "scores.db"
        with closing(sqlite3.connect(path)) as db:
            receiver = ScoreReceiver(db, {1})
            self.assertEqual(receiver.receive(self.event).status, "stored")
        with closing(sqlite3.connect(path)) as db:
            receiver = ScoreReceiver(db, {1})
            self.assertEqual(receiver.receive(self.event).status, "duplicate")

    def test_conflict_preserves_first_score(self):
        self.receiver.receive(self.event)
        changed = replace(self.event, pins=8)
        self.assertEqual(self.receiver.receive(changed), Receipt("conflict", []))
        self.assertEqual(self.receiver.receive(self.event), Receipt("duplicate", []))

    def test_sequence_already_used(self):
        self.receiver.receive(self.event)
        other = replace(self.event, number=102)
        self.assertEqual(self.receiver.receive(other).status, "conflict")

    def test_missing_numbers_across_lanes(self):
        fourth = replace(self.event, number=104, sequence=4, lane=2)
        second = replace(self.event, number=102, sequence=2)
        third = replace(self.event, number=103, sequence=3)
        self.assertEqual(self.receiver.receive(fourth).missing, [1, 2, 3])
        self.assertEqual(self.receiver.receive(second).missing, [1, 3])
        self.assertEqual(self.receiver.receive(second), Receipt("duplicate", [1, 3]))
        self.assertEqual(self.receiver.receive(self.event).missing, [3])
        self.assertEqual(self.receiver.receive(third).missing, [])
