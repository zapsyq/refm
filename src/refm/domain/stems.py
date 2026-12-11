"""分轨结果模型"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StemResult:
    """分轨结果"""

    model: str
    stems: dict[str, str]
    engine: str = "demucs"
