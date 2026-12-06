"""基于 MuScriptor 的 MIDI 转谱"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

from refm.encoding import utf8_env
from refm.engines.device import select_device

MODEL_SIZES = ("small", "medium", "large")
BPM_MODEL = "muscriptor (final0)"
TIMEOUT_SEC = 3600


class MuscriptorError(Exception):
    """MuScriptor MIDI 转换失败"""


def _ensure_available() -> None:
    """确认 MuScriptor 可用"""
    # 本引擎起子进程运行, 故采用importlib检查导入
    try:
        spec = importlib.util.find_spec("muscriptor")
    except ImportError:
        spec = None

    if spec is None:
        raise MuscriptorError(
            "缺少 MuScriptor 库\n"
            "  uv sync --extra muscriptor"
        )


# cli中允许传模型名称或路径, 传名称放行, 传路径先做处理防止报错
def _model_value(model: str) -> str:
    """解析传入的模型参数, 返回传给 CLI 的值"""
    if model in MODEL_SIZES:
        return model

    path = Path(model).expanduser()
    if not path.is_file():
        raise MuscriptorError(f"模型不存在: {path}")
    if path.suffix.lower() != ".safetensors":
        raise MuscriptorError(f"模型文件必须是 .safetensors: {path}")
    _validate_safetensors(path)
    return str(path.resolve())


def _validate_safetensors(path: Path) -> None:
    """校验 safetensors 文件头和张量列表"""
    try:
        from safetensors import safe_open
    except ImportError as exc:
        raise MuscriptorError("缺少 safetensors 库") from exc

    try:
        with safe_open(str(path), framework="numpy") as handle:
            keys = list(handle.keys())
    except Exception as exc:
        raise MuscriptorError(f"不是有效的 safetensors 模型: {path}") from exc

    if not keys:
        raise MuscriptorError(f"模型文件为空: {path}")


def model_label(model: str) -> str:
    """返回结果中记录的模型名"""
    if model in MODEL_SIZES:
        return f"muscriptor ({model})"

    path = Path(model)
    # 模型名称
    name = path.name
    # 三个不同模型的模型名称是一样的，但是父文件夹名称不一样，故取父文件夹名称
    parent = path.parent.name
    if name == "model.safetensors" and parent.lower().startswith("muscriptor-"):
        name = parent.split("-", 1)[1]
    return f"muscriptor ({name})"


def transcribe(
    path: str | Path,
    output_path: str | Path,
    model: str,
    bpm: float | None = None,
) -> int:
    """ MuScriptor MIDI 转换, 返回音符数"""
    _ensure_available()

    input_path = Path(path).expanduser()
    if not input_path.is_file():
        raise MuscriptorError(f"文件不存在: {input_path}")

    model_value = _model_value(model)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        "-m",
        "muscriptor",
        "transcribe",
        str(input_path),
        "--output",
        str(output_path),
        "--format",
        "midi",
        "--device",
        "auto",
        "--detect-tempo",
        "false",
        "--model",
        model_value,
        "--bpm",
        str(bpm if bpm is not None else 120),
    ]

    # 子进程使用 UTF-8, 避免文件名含非 ASCII 字符时打印失败
    env = utf8_env()

    try:
        completed = subprocess.run(
            command,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SEC,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise MuscriptorError(f"MuScriptor 超时 ({TIMEOUT_SEC} 秒)") from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        if len(detail) > 2000:
            detail = detail[-2000:]
        message = f"MuScriptor 失败, 退出码 {completed.returncode}"
        if detail:
            message += f"\n{detail}"
        raise MuscriptorError(message)

    if not output_path.is_file():
        raise MuscriptorError("MuScriptor 未生成 MIDI 文件")

    return _count_notes(output_path)


def estimate_bpm(path: str | Path) -> tuple[int, list[float]]:
    """用 MuScriptor 的节拍检测估计 BPM"""
    _ensure_available()

    input_path = Path(path).expanduser()
    if not input_path.is_file():
        raise MuscriptorError(f"文件不存在: {input_path}")

    try:
        import torch
        from muscriptor.utils.beats import BeatDetectionError, detect_grid
    except ImportError as exc:
        raise MuscriptorError(
            "缺少 MuScriptor 库\n"
            "  uv sync --extra muscriptor"
        ) from exc

    from refm.engines.pyav import decode_mono

    device = select_device(torch)
    try:
        waveform = torch.from_numpy(decode_mono(str(input_path), 44100)).unsqueeze(0)
        grid = detect_grid(waveform, 44100, device=device)
    except BeatDetectionError as exc:
        raise MuscriptorError(str(exc)) from exc
    except Exception as exc:
        raise MuscriptorError(f"节拍检测失败: {exc}") from exc

    return round(float(grid.bpm)), [round(float(beat), 3) for beat in grid.beats]


def _count_notes(path: Path) -> int:
    """统计 MIDI 音符数"""
    try:
        import mido
    except ImportError as exc:
        raise MuscriptorError("缺少 mido 库") from exc

    try:
        midi = mido.MidiFile(str(path))
    except Exception as exc:
        raise MuscriptorError(f"读取 MIDI 失败: {exc}") from exc

    count = 0
    for track in midi.tracks:
        for message in track:
            if message.type == "note_on" and message.velocity > 0:
                count += 1
    return count
