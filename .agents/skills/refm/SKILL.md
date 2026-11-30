---
name: refm
description: 用 REFM 逆向分析整首歌或指定段落，包括分轨、BPM、段落、切分、MIDI 和和弦。适用于本地音频分析，不用于普通 MIDI 编辑或乐谱记谱。
metadata:
  version: "1"
---

# REFM

当任务依赖本地歌曲的音频时，使用 REFM 分析分轨、BPM 和拍点、段落布局、段落音频、MIDI 或和弦。如果用户只关心某一段（副歌、高潮、verse），先切出该段，再分析切出的音频。整曲 MIDI 与段落 MIDI 分开处理；仅当用户要求整首歌时使用整曲结果。

## 先确定流程

根据请求选择最小必要流程，只执行完成请求所需的步骤。

- 仅需分轨：调用 `stems(path)`。
- 仅需 BPM 和拍点：调用 `bpm(path, engine="librosa", stem=None)`；如果指定 `stem="drums"`，需要先生成分轨。
- 需要段落布局：依次调用 `stems`、`bpm(stem="drums")`、`structure`。
- 需要段落音频：在段落布局之后调用 `split(path, label, stem=None)`。
- 需要段落 MIDI 或和弦：在段落音频之后调用 `midi(section_wav, ...)`，再调用 `chords(midi_path)`。
- 需要整曲 MIDI 或和弦：调用 `midi(path, bpm=...)`，再调用 `chords(midi_path)`；无需调用 structure 或 split。

路径规则：`stems`、`bpm`、`structure`、`split` 接收原歌曲路径；`midi` 在段落流程中接收切出的段 WAV，在整曲流程中接收原歌曲；`chords` 接收 MIDI 路径。

## 前置条件

- `structure` 需要已保存的 BPM 结果和全部四条分轨。
- `split` 需要已保存的 structure 结果；指定 `stem` 时，需要对应的分轨已经生成。
- `bpm` 指定 stem 时，需要对应的分轨已经生成。
- 如果工具报告缺少结果，说明依赖的工具还没有运行。此时应运行依赖的工具；只接受对应工具的输出，歌曲 ID 保持不变。

## 段落分析流程

1. 调用 `stems(path)` 生成四条分轨。
2. 调用 `bpm(path, engine="librosa", stem="drums")`，并保留返回的 `bpm`。
3. 调用 `structure(path)`，查看 `sections[].label`。
4. 调用 `split(path, label=<label>, stem="other")`，并保留 `sections[].path`。
5. 调用 `midi(section_path, engine="muscriptor", model="medium", bpm=<bpm>)`。
6. 调用 `chords(midi_path)` 量化和弦。

高潮、副歌或 drop 通常对应 `chorus` 标签；如果 `structure` 返回的标签不同，以实际返回的标签为准。如果有多段匹配，先全部切出，向用户列出名称和时间，再选择其中一段转 MIDI；仅在用户明确要求时转换全部段落。

## 模型选择

- 段落流程默认先尝试 MuScriptor 的 `medium` 模型；`midi` 工具本身的默认引擎仍是 Basic Pitch。
- 如果 MuScriptor 无法运行（可选依赖缺失、模型未安装或下载失败、显存不足），重新调用 `midi` 并使用 Basic Pitch，同时在结果中说明回退原因；避免重复调用。
- 如果 MuScriptor 报的是输入或参数错误，如实报告；回退不能替代错误报告。
- 如果用户说明用于商用、需要商业安全，或明确不要非商业模型，直接使用 Basic Pitch；即使用户指定了 MuScriptor，也不得用于商业交付。
- 如果用户明确指定模型，且用途为非商业，按用户要求执行。
- MuScriptor 的权重采用 CC BY-NC 4.0，仅限非商业用途；Basic Pitch 采用 Apache-2.0。安装可选依赖视为接受相应许可。结果中记录实际使用的模型。
- 分轨使用 Demucs，权重许可需另行确认；`key` 使用 S-KEY，权重仅限非商业研究。商用前确认这些许可证。

## 恢复方式

- 缺少 BPM 时，先调用 `bpm(path, stem="drums")`。
- 缺少分轨时，先调用 `stems(path)`。
- 缺少结构结果时，先调用 `structure(path)`。
- 标签未知时，使用 `structure` 返回的实际标签。
- 缺少 MuScriptor 时，改用 Basic Pitch，或告知用户需要安装可选依赖。
- 未检测到和弦时，说明该段没有可用的和弦内容；仅在用户同意时切换段落重试。

## 输出与限制

- 分轨输出到 `<workspace>/stems/<song_id>/`。
- BPM 输出到 `<workspace>/analysis/<song_id>-bpm.json`。
- 结构输出到 `<workspace>/analysis/<song_id>-structure.json`。
- 段落切分输出到 `<workspace>/sections/<song_id>/<label>/<stem>/`。
- MIDI 输出到 `<workspace>/midi/<section_song_id>/<name>.mid`。
- 和弦输出到 `<workspace>/midi/<section_song_id>/chords.mid`。
- 段落切分为 WAV 24-bit，保留原始采样率和声道。
- 段落标签是推断结果。
- BPM 可能被估成半速或倍速。
- `other` 轨可能缺少部分乐器，因此和弦可能不完整。
- `chords` 只输出 MIDI，不输出和弦名称。
- 在结果中报告实际使用的模型、段落时间和产物路径。
- 单个段落的结果只覆盖该段，不代表和弦名称或整曲结果。

## 结束

返回产物路径、标签、时间、实际模型和回退情况。如果用户仅需切分，在 `split` 之后停止。整曲分析不经过 `split`。