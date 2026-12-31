from dataclasses import astuple, dataclass


@dataclass(frozen=True)
class ScoreEvent:
    number: int
    sequence: int
    lane: int
    frame: int
    roll: int
    pins: int

    def __post_init__(self):
        # 참과 거짓이 정수 1과 0으로 처리되지 않도록 한다.
        if any(type(value) is not int for value in astuple(self)):
            raise ValueError("점수 항목은 모두 정수여야 합니다.")

        if not 1 <= self.number < 2**63:
            raise ValueError("이벤트 번호는 양의 64비트 정수여야 합니다.")
        # 빠진 번호를 한 번에 돌려주므로 목록 크기를 제한한다.
        if not 1 <= self.sequence <= 100_000:
            raise ValueError("순서 번호는 1부터 10만까지입니다.")
        if self.lane < 1:
            raise ValueError("레인 번호는 1부터 시작합니다.")
        if not 1 <= self.frame <= 10:
            raise ValueError("프레임은 1부터 10까지입니다.")
        if not 1 <= self.roll <= 3:
            raise ValueError("투구 번호는 1부터 3까지입니다.")
        if not 0 <= self.pins <= 10:
            raise ValueError("쓰러진 핀은 0개부터 10개까지입니다.")
