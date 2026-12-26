"""歌曲生成引擎的公共接口"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from refm.domain.generation import GeneratedSong, GenerationRequest, RemixRequest


class GenerationError(Exception):
    """歌曲生成失败"""


@dataclass(frozen=True)
class EngineSupport:
    """引擎支持的请求字段"""

    lyrics: bool = False
    styles: bool = False
    seed: bool = False
    model: bool = False
    melody: bool = False


@dataclass(frozen=True)
class EngineOutput:
    """引擎返回的生成结果"""

    model: str
    task_id: str
    directory: Path
    songs: list[GeneratedSong]
    metadata: dict[str, object] = field(default_factory=dict)


class GenerationBackend(Protocol):
    """歌曲生成引擎接口"""

    name: str
    support: EngineSupport

    def generate(
        self,
        request: GenerationRequest,
        output_dir: Path,
        *,
        timeout: float,
        poll_interval: float,
    ) -> EngineOutput:
        """生成歌曲并下载到 output_dir/<task_id>/"""
        ...

    def resume(
        self,
        task_id: str,
        output_dir: Path,
        *,
        format: str,
        timeout: float,
        poll_interval: float,
    ) -> EngineOutput:
        """查询已有任务, 完成后下载到 output_dir/<task_id>/"""
        ...

    def list_models(self) -> dict[str, object]:
        """列出引擎支持的模型及可用状态"""
        ...


class RemixBackend(Protocol):
    """支持 Remix 的生成引擎接口"""

    name: str

    def remix(
        self,
        request: RemixRequest,
        output_dir: Path,
        *,
        timeout: float,
        poll_interval: float,
    ) -> EngineOutput:
        """Remix 音频并下载到 output_dir/<task_id>/"""
        ...