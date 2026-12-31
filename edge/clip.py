from dataclasses import dataclass


@dataclass(frozen=True)
class Clip:
    camera: str
    start: float
    end: float


def clip_windows(config: dict, lane: int, detected_at: float) -> list[Clip]:
    cameras = config["lanes"].get(str(lane))
    if cameras is None:
        raise ValueError("등록되지 않은 레인입니다.")

    clips = []
    for side in ("front", "rear"):
        window = config["windows"][side]
        start = detected_at - window["before_seconds"]
        end = detected_at + window["after_seconds"]
        clips.append(Clip(cameras[side], start, end))
    return clips
