"""MIDI 转换"""

from __future__ import annotations

import os
from pathlib import Path

from refm.application.errors import AnalysisError
from refm.domain.midi import MidiResult
from refm.engines.basic_pitch import MODEL as BASIC_PITCH_MODEL
from refm.engines.basic_pitch import BasicPitchError
from refm.engines.basic_pitch import transcribe as transcribe_basic_pitch
from refm.engines.muscriptor import MuscriptorError
from refm.engines.muscriptor import model_label
from refm.engines.muscriptor import transcribe as transcribe_muscriptor


def transcribe_audio(
    path: str | Path,
    song_id: str,
    workspace: Path,
    engine: str = "basic-pitch",
    model: str | None = None,
    bpm: float | None = None,
) -> MidiResult:
    """转换MIDI文件并写入工作区"""
    if engine == "muscriptor" and not model:
        raise AnalysisError("muscriptor 需要指定 --model")
    if engine not in {"basic-pitch", "muscriptor"}:
        raise AnalysisError(f"未知引擎: {engine}")
    if bpm is not None and not 20 <= bpm <= 400:
        raise AnalysisError("BPM 必须在 20 到 400 之间")

    output_dir = workspace / "midi" / song_id
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / f"{Path(path).stem}.mid"
    # 临时文件放在输出目录下, 保证替换到最终位置是同盘原子操作
    temp_path = output_dir / f".{output_path.stem}.tmp.mid"

    try:
        if engine == "muscriptor":
            assert model is not None
            note_count = transcribe_muscriptor(path, temp_path, model, bpm)
            model_name = model_label(model)
        else:
            note_count = transcribe_basic_pitch(path, temp_path, bpm)
            model_name = BASIC_PITCH_MODEL
        os.replace(temp_path, output_path)
    except (BasicPitchError, MuscriptorError) as exc:
        temp_path.unlink(missing_ok=True)
        raise AnalysisError(str(exc)) from exc
    except OSError as exc:
        temp_path.unlink(missing_ok=True)
        raise AnalysisError(f"写入 MIDI 文件失败: {exc}") from exc

    return MidiResult(
        model=model_name,
        midi_path=str(output_path),
        note_count=note_count,
    )
