"""基于 Basic Pitch 的 MIDI 转谱"""

from __future__ import annotations

import contextlib
import io
import logging
from pathlib import Path

MODEL = "basic-pitch (ICASSP 2022, ONNX)"


class BasicPitchError(Exception):
    """Basic Pitch MIDI 转换失败"""


def _ensure_available():
    """确认 Basic Pitch 和 ONNX 可用"""
    # Basic Pitch 在缺少可选后端时会输出警告, 这里临时屏蔽
    root_logger = logging.getLogger()
    null_handler = logging.NullHandler()
    root_logger.addHandler(null_handler)
    try:
        import onnxruntime  # noqa: F401
        from basic_pitch import FilenameSuffix, build_icassp_2022_model_path
        from basic_pitch.inference import predict
    except ImportError as exc:
        raise BasicPitchError(
            "缺少 Basic Pitch\n"
            "  uv sync"
        ) from exc
    finally:
        root_logger.removeHandler(null_handler)
    return predict, build_icassp_2022_model_path(FilenameSuffix.onnx)


def transcribe(
    path: str | Path,
    output_path: str | Path,
    bpm: float | None = None,
) -> int:
    """ Basic Pitch MIDI 转换 返回音符数"""
    input_path = Path(path).expanduser()
    if not input_path.is_file():
        raise BasicPitchError(f"文件不存在: {input_path}")

    predict, model_path = _ensure_available()

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 固定使用 ONNX 模型, 避免依赖 TensorFlow
    if not model_path.is_file():
        raise BasicPitchError(f"缺少 Basic Pitch 权重模型: {model_path}")

    try:
        # Basic Pitch 会向 stdout 打印进度, 保持 CLI 的 JSON 输出干净
        with contextlib.redirect_stdout(io.StringIO()):
            _, midi_data, note_events = predict(
                str(input_path),
                model_or_model_path=model_path,
                midi_tempo=bpm if bpm is not None else 120,
            )
        midi_data.write(str(output_path))
    except Exception as exc:
        raise BasicPitchError(f"Basic Pitch MIDI转换失败: {exc}") from exc

    return len(note_events)
