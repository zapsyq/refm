"""基于 S-KEY 的调性检测"""

from __future__ import annotations

import contextlib
import io
import logging
from functools import lru_cache
from pathlib import Path

from refm.engines.device import select_device

MODEL = "skey"

# S-KEY 输出的音名映射到项目里的写法
NOTE_NAMES = {
    "A": "A",
    "Bb": "A#",
    "B": "B",
    "C": "C",
    "C#": "C#",
    "D": "D",
    "D#": "D#",
    "E": "E",
    "F": "F",
    "F#": "F#",
    "G": "G",
    "G#": "G#",
}

INSTALL_HINT = (
    "缺少 S-KEY 库\n"
    "  uv sync --extra skey"
)

CHECKPOINT_HINT = (
    "未找到 S-KEY 模型权重。\n"
    "请安装完整 S-KEY 库。"
)


class SkeyError(Exception):
    """S-KEY 调性检测失败"""


def _ensure_available():
    """确认 S-KEY 和 torch 已安装"""
    try:
        import torch
        from skey.key_detection import key_map
    except ImportError as exc:
        raise SkeyError(INSTALL_HINT) from exc
    return torch, key_map


def _checkpoint_path() -> Path:
    """读取包内 S-KEY 权重路径"""
    import skey

    default = Path(skey.__file__).parent / "models" / "skey.pt"
    if default.is_file():
        return default
    raise SkeyError(CHECKPOINT_HINT)


# 最多缓存两份模型
@lru_cache(maxsize=2)
def _components(checkpoint: str, device: str):
    """加载 S-KEY 模型, 同进程内复用"""
    import torch
    from skey.key_detection import load_checkpoint, load_model_components

    try:
        ckpt = load_checkpoint(checkpoint)
        # hcqt: 特征图转换器; chromanet: 神经网络; crop_fn: 特征图裁剪工具
        hcqt, chromanet, crop_fn = load_model_components(ckpt, torch.device(device))
    except Exception as exc:
        raise SkeyError(str(exc)) from exc

    return int(ckpt["audio"]["sr"]), hcqt, chromanet, crop_fn


def _load_audio(path: str | Path, sample_rate: int, torch):
    """优先用 S-KEY 的加载器, 失败时回退到 PyAV 解码"""
    try:
        from skey.key_detection import load_audio

        return load_audio(str(path), sample_rate)
    except Exception:
        from refm.engines.pyav import decode_mono

        waveform = torch.from_numpy(decode_mono(path, sample_rate)).unsqueeze(0)
        peak = torch.max(torch.abs(waveform))
        if float(peak) > 0:
            waveform = waveform / peak
        return waveform


def estimate_key(path: str | Path) -> tuple[str, str, float]:
    """用 S-KEY 分析调性, 返回主音/调式/置信度"""
    torch, key_map = _ensure_available()

    device = torch.device(select_device(torch))
    checkpoint_path = _checkpoint_path()

    # S-KEY 加载时会向 stdout 和 root logger 输出进度信息, 避免污染 CLI 输出
    root_logger = logging.getLogger()
    previous_level = root_logger.level
    root_logger.setLevel(logging.WARNING)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            sample_rate, hcqt, chromanet, crop_fn = _components(str(checkpoint_path), str(device))
            waveform = _load_audio(path, sample_rate, torch).to(device)
            with torch.no_grad():
                batch = waveform.unsqueeze(0)
                cropped = crop_fn(hcqt(batch), torch.zeros(1, device=device))
                # ChromaNet 已输出 24 类的 softmax 概率, 只需对 batch 维求均值
                probabilities = chromanet(cropped).mean(dim=0)
                index = int(probabilities.argmax())
    except SkeyError:
        raise
    except Exception as exc:
        raise SkeyError(str(exc)) from exc
    finally:
        root_logger.setLevel(previous_level)

    tonic, mode = key_map[index].split()
    return NOTE_NAMES[tonic], mode.lower(), float(probabilities[index])
