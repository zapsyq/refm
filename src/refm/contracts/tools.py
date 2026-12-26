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
    calls_external_api: bool = False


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

GENERATE_TOOL = ToolContract(
    name="generate",
    title="生成歌曲",
    description=(
        "根据提示词生成歌曲, 下载到 output_dir/<task_id>/ 并写入 generation.json。"
        "默认引擎 ace 调用本机 ACE Music 服务（ACE Music V1 Flash; 服务未运行时自动启动, 操作结束后自动关闭本次启动的服务, 已有运行中的服务则复用且不关闭）; "
        "引擎 mureka 调用 Mureka 云端 API（需要 MUREKA_API_KEY, 按生成数量计费）。"
        "公共字段为 prompt、lyrics、styles、model、n、duration、seed、format、melody; "
        "seed 仅 ace 支持; model 在 ace 可选 ace-music-v1-flash（默认）、ace-step-1.5、yue2、ace-step-1.0，在 mureka 可选 auto 等模型; "
        "melody 仅 mureka 支持, 会上传旋律音频或 MIDI 到 Mureka 并生成整首歌, 需同时提供 lyrics; 不支持的字段直接报错。"
        "ace 切换模型会重启其本地服务；目标模型未安装时自动调用 acemusic 下载安装。"
        "task_id 用于续查已有任务并下载结果, 不重新提交生成。"
        "下载的文件可直接作为其他分析工具的输入。"
    ),
    effects=ToolEffects(
        writes_artifacts=True,
        calls_external_api=True,
    ),
)

REMIX_TOOL = ToolContract(
    name="remix",
    title="Remix 歌曲",
    description=(
        "调用 Mureka 云端 API 对已有音频执行 Remix（需要 MUREKA_API_KEY, 按生成数量计费）。"
        "会先把音频（mp3/m4a）上传到 Mureka, 结果下载到 output_dir/<task_id>/ 并写入 generation.json。"
        "参数为 source、prompt（必填）、lyrics、model（mureka-8 或 mureka-9.5）、n、format; "
        "返回的 task_id 可用 generate 的 task_id 续查下载, 下载的文件可直接作为其他分析工具的输入。"
    ),
    effects=ToolEffects(
        reads_source_audio=True,
        writes_artifacts=True,
        calls_external_api=True,
    ),
)

TOOL_CONTRACTS = (
    BPM_TOOL,
    KEY_TOOL,
    STEMS_TOOL,
    MIDI_TOOL,
    CHORDS_TOOL,
    STRUCTURE_TOOL,
    SPLIT_TOOL,
    GENERATE_TOOL,
    REMIX_TOOL,
)
