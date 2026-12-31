import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edge.clip import Clip, clip_windows
from edge.upload_queue import UploadQueue
from edge.uploader import Uploader
from server.score_event import ScoreEvent
from server.score_receiver import ScoreReceiver


class FakeServer:
    def __init__(self):
        self.connected = True
        self.requests = 0
        self.files = {}

    def request_address(self, throw_no: int, camera: str) -> str:
        self.requests += 1
        return str(self.requests)

    def send(self, address: str, path: Path) -> int:
        if not self.connected:
            raise ConnectionError
        self.files[address] = path.read_bytes()
        return 200

    def confirm(self, address: str, expected_bytes: int) -> bool:
        return len(self.files[address]) == expected_bytes


def show_uploads(db: sqlite3.Connection, folder: Path, config: dict):
    server = FakeServer()
    queue = UploadQueue(db)
    detected_at = 10
    front, rear = clip_windows(config, lane=1, detected_at=detected_at)
    now = max(front.end, rear.end)
    uploader = Uploader(queue, server, clock=lambda: now, **config["retry"])

    def prepare(clip: Clip, filename: str) -> Path:
        print(f"{clip.camera}  {clip.start}초부터 {clip.end}초까지")
        path = folder / filename
        path.write_bytes(b"sample")
        queue.add(1, clip.camera, path)
        return path

    def attempt(scene: str, path: Path):
        result = uploader.run_once()
        message = {"uploaded": "서버 확인 완료", "retry": "재시도 대기", "idle": "대기 중"}
        local = "보관" if path.exists() else "삭제"
        print(f"  {scene} · {message[result]}, 로컬 파일 {local}")

    print(f"1번 레인 영상 전송 (감지 시각 {detected_at}초)")
    front_file = prepare(front, "front.bin")
    attempt("정상 전송", front_file)

    rear_file = prepare(rear, "rear.bin")
    server.connected = False
    attempt("통신 끊김", rear_file)

    server.connected = True
    wait = config["retry"]["first_seconds"]
    now += wait
    attempt(f"{wait}초 뒤 재전송", rear_file)


def show_scores(db: sqlite3.Connection, config: dict):
    receiver = ScoreReceiver(db, set(map(int, config["lanes"])))
    events = ROOT / "examples" / "score_events.json"
    labels = {"stored": "저장", "duplicate": "중복(duplicate)", "conflict": "충돌(conflict)"}

    print("\n점수 수신")
    for data in json.loads(events.read_text(encoding="utf-8")):
        event = ScoreEvent(**data)
        receipt = receiver.receive(event)
        missing = ", ".join(f"{n}번" for n in receipt.missing) or "없음"
        print(
            f"이벤트 {event.number}번, 순서 {event.sequence}번, "
            f"{event.lane}번 레인 {event.pins}핀 · {labels[receipt.status]}, 누락 {missing}"
        )


def main():
    settings = ROOT / "edge" / "config.example.json"
    config = json.loads(settings.read_text(encoding="utf-8"))
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        with closing(sqlite3.connect(folder / "uploads.db")) as db:
            show_uploads(db, folder, config)
        with closing(sqlite3.connect(folder / "scores.db")) as db:
            show_scores(db, config)


if __name__ == "__main__":
    main()
