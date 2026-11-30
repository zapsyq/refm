"""BPM 结果模型"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BpmResult:
    """BPM、拍点结果"""

    model: str
    bpm: int
    beat_count: int
    beats: list[float]
