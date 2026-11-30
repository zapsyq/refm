"""音频切分结果模型"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Cut:
    """一个切出来的音频段"""

    # 输出文件名
    name: str
    # 段落标签
    label: str
    # 在 structure 结果里的下标
    section_index: int
    # 开始时间(秒)
    start: float
    # 结束时间(秒)
    end: float
    # 开始采样
    start_sample: int
    # 结束采样
    end_sample: int
    # 输出路径
    path: str


@dataclass(frozen=True)
class SplitResult:
    """切分结果"""

    model: str
    label: str
    manifest_path: str
    sections: list[Cut]