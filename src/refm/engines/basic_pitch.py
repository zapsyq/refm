"""基于 Basic Pitch 的 MIDI 转谱"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import logging
from pathlib import Path

MODEL = "basic-pitch (ICASSP 2022, ONNX)"


class BasicPitchError(Exception):
    """Basic Pitch 转谱失败"""


def _ensure_available() -> None:
    """确认 Basic Pitch 和 ONNX 运行时可用"""
    try:
        pitch_spec = importlib.util.find_spec("basic_pitch")
        onnx_spec = importlib.util.find_spec("onnxruntime")
    except ImportError:
        pitch_spec = None
        onnx_spec = None

    if pitch_spec is None or onnx_spec is None:
        raise BasicPitchError(
            "缺少 Basic Pitch\n"
            "  uv sync"
        )


def transcribe(path: str | Path, output_path: str | Path) -> int:
    """用 Basic Pitch 转谱, 返回音符数"""
    _ensure_available()

    input_path = Path(path).expanduser()
    if not input_path.is_file():
        raise BasicPitchError(f"文件不存在: {input_path}")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Basic Pitch 在缺少可选后端时会打警告, 这里临时屏蔽
    root_logger = logging.getLogger()
    null_handler = logging.NullHandler()
    root_logger.addHandler(null_handler)
    try:
        from basic_pitch import FilenameSuffix, build_icassp_2022_model_path
        from basic_pitch.inference import predict
    except ImportError as exc:
        raise BasicPitchError(str(exc)) from exc
    finally:
        root_logger.removeHandler(null_handler)

    # 固定走 ONNX 模型, 避免依赖 TensorFlow
    model_path = build_icassp_2022_model_path(FilenameSuffix.onnx)
    if not model_path.is_file():
        raise BasicPitchError(f"缺少 Basic Pitch 模型: {model_path}")

    try:
        # Basic Pitch 会向 stdout 打印进度, 保持 CLI 的 JSON 输出干净
        with contextlib.redirect_stdout(io.StringIO()):
            _, midi_data, note_events = predict(
                str(input_path),
                model_or_model_path=model_path,
            )
        midi_data.write(str(output_path))
    except Exception as exc:
        raise BasicPitchError(f"Basic Pitch 转谱失败: {exc}") from exc

    return len(note_events)
