import sqlite3
from dataclasses import astuple, dataclass

from .score_event import ScoreEvent


@dataclass(frozen=True)
class Receipt:
    status: str
    missing: list[int]


class ScoreReceiver:
    def __init__(self, db: sqlite3.Connection, lanes: set[int]):
        self.db = db
        self.lanes = lanes
        db.execute("""
            CREATE TABLE IF NOT EXISTS scores (
                number INTEGER PRIMARY KEY,
                sequence INTEGER NOT NULL UNIQUE,
                lane INTEGER NOT NULL,
                frame INTEGER NOT NULL,
                roll INTEGER NOT NULL,
                pins INTEGER NOT NULL
            )
        """)

    def receive(self, event: ScoreEvent) -> Receipt:
        if event.lane not in self.lanes:
            raise ValueError("등록되지 않은 레인입니다.")

        values = astuple(event)
        with self.db:
            # 먼저 받은 점수는 같은 번호가 다시 와도 덮어쓰지 않는다.
            result = self.db.execute("""
                INSERT INTO scores (number, sequence, lane, frame, roll, pins)
                VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING
            """, values)
            status = "stored"
            if result.rowcount == 0:
                saved = self.db.execute(
                    "SELECT * FROM scores WHERE number = ?", (event.number,)
                ).fetchone()
                status = "duplicate" if saved and tuple(saved) == values else "conflict"
            return Receipt(status, self._missing())

    def _missing(self) -> list[int]:
        received = {row[0] for row in self.db.execute("SELECT sequence FROM scores")}
        return [n for n in range(1, max(received)) if n not in received]
