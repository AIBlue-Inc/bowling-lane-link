from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import time
from typing import Protocol

from .upload_queue import Upload, UploadQueue


class UploadServer(Protocol):
    def request_address(self, throw_no: int, camera: str) -> str: ...

    def send(self, address: str, path: Path) -> int: ...

    def confirm(self, address: str, expected_bytes: int) -> bool: ...


@dataclass
class Uploader:
    queue: UploadQueue
    server: UploadServer
    first_seconds: int
    max_seconds: int
    clock: Callable[[], float] = time

    def run_once(self) -> str:
        item = self.queue.ready(self.clock())
        if item is None:
            return "idle"

        path = Path(item.path)
        if item.state == "pending":
            size = path.stat().st_size
            try:
                confirmed = self._transfer(item, path, size)
            except (ConnectionError, TimeoutError):
                confirmed = False

            if not confirmed:
                delay = item.delay * 2 if item.delay else self.first_seconds
                self.queue.postpone(item, self.clock(), min(delay, self.max_seconds))
                return "retry"

            # 삭제 도중 꺼져도 다시 보내지 않도록 확인 기록을 먼저 남긴다.
            self.queue.set_state(item, "confirmed")

        path.unlink(missing_ok=True)
        self.queue.set_state(item, "done")
        return "uploaded"

    def _transfer(self, item: Upload, path: Path, size: int) -> bool:
        # 주소 만료나 크기 불일치 때 무한 반복을 막기 위해 한 번만 즉시 재요청한다.
        for _ in range(2):
            address = self.server.request_address(item.throw_no, item.camera)
            status = self.server.send(address, path)
            if status == 403:
                continue
            if not 200 <= status < 300:
                return False
            if self.server.confirm(address, size):
                return True
        return False
