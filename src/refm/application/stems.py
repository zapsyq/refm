"""分轨分析"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from refm.application.errors import AnalysisError
from refm.domain.stems import StemResult
from refm.engines.demucs import MODEL, STEM_NAMES, DemucsError, separate


def separate_stems(path: str | Path, song_id: str, workspace: Path) -> StemResult:
    """分离四轨并写入工作区"""
    output_dir = workspace / "stems" / song_id
    output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as temp_dir:
        try:
            stems = separate(path, temp_dir)
        except DemucsError as exc:
            raise AnalysisError(str(exc)) from exc

        final: dict[str, str] = {}
        for name in STEM_NAMES:
            target = output_dir / f"{name}.wav"
            target.unlink(missing_ok=True)
            shutil.move(str(stems[name]), target)
            final[name] = str(target)

    return StemResult(model=MODEL, stems=final)
