"""分轨引擎的公共接口"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TypeVar

# 下游分析流程中 BPM、段落、切分都依赖这四条分轨
STEM_NAMES = ("vocals", "drums", "bass", "other")

T = TypeVar("T")


class SeparationError(Exception):
    """分轨失败"""


def normalize_stems(stems: Mapping[str, T], model: str) -> dict[str, T]:
    """校验并规范化引擎输出的分轨

    下游只认四条核心分轨, 缺任何一条都直接报错, 不生成不完整的工作区。
    其他模型分离出的的其他轨道(如 guitar、piano)一并返回, 只保存, 不参与分析。
    """
    found: dict[str, T] = {}
    for name, value in stems.items():
        found[str(name).strip().lower().replace(" ", "_")] = value

    missing = [name for name in STEM_NAMES if name not in found]
    if missing:
        available = ", ".join(sorted(found)) or "无"
        raise SeparationError(
            f"模型 {model} 未输出完整四组分轨, 缺少: {', '.join(missing)}; "
            f"可用分轨: {available}"
        )

    return found
