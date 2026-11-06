"""调性分析"""

from __future__ import annotations

from pathlib import Path

from refm.application.errors import AnalysisError
from refm.domain.key import KeyResult
from refm.engines.skey import SkeyError
from refm.engines.skey import estimate_key as estimate_key_skey


def estimate_key(path: str | Path) -> KeyResult:
    """估计调性"""
    try:
        tonic, mode, confidence = estimate_key_skey(path)
    except SkeyError as exc:
        raise AnalysisError(str(exc)) from exc

    return KeyResult(
        tonic=tonic,
        mode=mode,
        confidence=round(confidence, 3),
    )
