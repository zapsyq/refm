"""调性结果模型"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class KeyResult:
    """调性结果。"""

    model: str
    tonic: str
    mode: str
    confidence: float
