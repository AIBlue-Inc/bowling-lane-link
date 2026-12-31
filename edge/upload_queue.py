import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Upload:
    item_id: int
    throw_no: int
    camera: str
    path: str
    state: str
    delay: int


class UploadQueue:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        db.execute("""
            CREATE TABLE IF NOT EXISTS uploads (
                item_id INTEGER PRIMARY KEY,
                throw_no INTEGER NOT NULL,
                camera TEXT NOT NULL,
                path TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'pending',
                delay INTEGER NOT NULL DEFAULT 0,
                retry_at REAL NOT NULL DEFAULT 0,
                UNIQUE (throw_no, camera)
            )
        """)

    def add(self, throw_no: int, camera: str, path: Path) -> bool:
        with self.db:
            result = self.db.execute("""
                INSERT INTO uploads (throw_no, camera, path) VALUES (?, ?, ?)
                ON CONFLICT (throw_no, camera) DO NOTHING
            """, (throw_no, camera, str(path.absolute())))
            return result.rowcount == 1

    def ready(self, now: float) -> Upload | None:
        row = self.db.execute("""
            SELECT item_id, throw_no, camera, path, state, delay
            FROM uploads WHERE state IN ('pending', 'confirmed') AND retry_at <= ?
            ORDER BY item_id LIMIT 1
        """, (now,)).fetchone()
        return Upload(*row) if row else None

    def postpone(self, item: Upload, now: float, delay: int):
        with self.db:
            self.db.execute(
                "UPDATE uploads SET delay = ?, retry_at = ? WHERE item_id = ?",
                (delay, now + delay, item.item_id),
            )

    def set_state(self, item: Upload, state: str):
        # 완료 기록을 남겨 같은 영상이 다시 들어오는 것을 막는다.
        with self.db:
            self.db.execute(
                "UPDATE uploads SET state = ? WHERE item_id = ?", (state, item.item_id)
            )
