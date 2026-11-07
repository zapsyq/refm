"""MIDI 转换"""

from __future__ import annotations

import os
from pathlib import Path

from refm.application.errors import AnalysisError
from refm.domain.midi import MidiResult
from refm.engines.basic_pitch import MODEL, BasicPitchError, transcribe


def transcribe_audio(path: str | Path, song_id: str, workspace: Path) -> MidiResult:
    """转换MIDI文件并写入工作区"""
    output_dir = workspace / "midi" / song_id
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"{Path(path).stem}.mid"
    # 临时文件放在输出目录下, 保证替换到最终位置是同盘原子操作
    temp_path = output_dir / f".{output_path.name}.tmp"

    try:
        note_count = transcribe(path, temp_path)
        os.replace(temp_path, output_path)
    except BasicPitchError as exc:
        temp_path.unlink(missing_ok=True)
        raise AnalysisError(str(exc)) from exc
    except OSError as exc:
        temp_path.unlink(missing_ok=True)
        raise AnalysisError(f"写入 MIDI 文件失败: {exc}") from exc

    return MidiResult(
        model=MODEL,
        midi_path=str(output_path),
        note_count=note_count,
    )
