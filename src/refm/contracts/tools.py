"""MCP 工具的唯一定义"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolEffects:
    """工具的副作用声明"""

    reads_source_audio: bool = False
    writes_artifacts: bool = False
    uses_gpu: bool = False
    downloads_models: bool = False


@dataclass(frozen=True)
class ToolContract:
    """一个 MCP 工具的名字、说明和副作用"""

    name: str
    title: str
    description: str
    effects: ToolEffects


BPM_TOOL = ToolContract(
    name="bpm",
    title="分析 BPM 和拍点",
    description="分析音频文件的 BPM 和拍点, 返回 BPM、拍数和拍点位置。可用 stem 指定分轨, 如 drums。",
    effects=ToolEffects(reads_source_audio=True, writes_artifacts=True),
)

KEY_TOOL = ToolContract(
    name="key",
    title="分析调性",
    description="分析音频文件的调性, 返回主音、大小调和置信度, 并写入工作区。",
    effects=ToolEffects(reads_source_audio=True, writes_artifacts=True),
)

STEMS_TOOL = ToolContract(
    name="stems",
    title="分离四条分轨",
    description=(
        "把音频分离成 vocals、drums、bass、other 四条 WAV, 写入工作区。"
        "默认使用 demucs; 引擎可选 pymss（需要可选依赖, 且必须指定模型; "
        "模型由第三方清单提供, 权重通常仅限非商业用途）。"
    ),
    effects=ToolEffects(
        reads_source_audio=True,
        writes_artifacts=True,
        uses_gpu=True,
        downloads_models=True,
    ),
)

MIDI_TOOL = ToolContract(
    name="midi",
    title="音频转 MIDI",
    description="把音频转成 MIDI, 写入工作区, 返回 MIDI 路径和音符数。默认 basic-pitch（可商用）；muscriptor 更强但非商业, 需要可选依赖和模型。",
    effects=ToolEffects(
        reads_source_audio=True,
        writes_artifacts=True,
        uses_gpu=True,
        downloads_models=True,
    ),
)

CHORDS_TOOL = ToolContract(
    name="chords",
    title="MIDI 量化为和弦长音",
    description="把杂乱的 MIDI 量化成和弦长音, 输出 <输入名>_chords.mid。",
    effects=ToolEffects(writes_artifacts=True),
)

STRUCTURE_TOOL = ToolContract(
    name="structure",
    title="歌曲段落分析",
    description="基于工作区已有的 BPM 和四条分轨, 把歌曲切成 intro/verse/chorus/bridge/outro 段落, 返回每段起止时间和标签。需要先运行 bpm 和 stems。",
    effects=ToolEffects(reads_source_audio=True, writes_artifacts=True),
)

SPLIT_TOOL = ToolContract(
    name="split",
    title="按段落标签或时间区间切分音频",
    description="按 structure 的标签或给定的时间区间切出音频段, 可用 stem 指定分轨, 如 other。标签模式需要先运行 structure; 区间模式需要 name 和已保存的 bpm, 起止时间会吸附到最近的拍点, 输出文件名为 <name>.wav。输出 WAV 24-bit 和 manifest。",
    effects=ToolEffects(reads_source_audio=True, writes_artifacts=True),
)

TOOL_CONTRACTS = (
    BPM_TOOL,
    KEY_TOOL,
    STEMS_TOOL,
    MIDI_TOOL,
    CHORDS_TOOL,
    STRUCTURE_TOOL,
    SPLIT_TOOL,
)
