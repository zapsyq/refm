"""推理设备选择"""

from __future__ import annotations


def select_device(torch) -> str:
    """选择推理设备, 没有 GPU 时回退 CPU"""
    if torch.cuda.is_available():
        return "cuda"
    mps = getattr(torch.backends, "mps", None)
    if mps is not None and mps.is_available():
        return "mps"
    return "cpu"
