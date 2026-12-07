---
name: refm
description: 用 REFM 分析本地歌曲的调性、BPM、分轨和段落结构，并对指定段落生成 MIDI 与和弦。适用于需要分析某首歌某一段落的和弦或 MIDI 时；不用于普通 MIDI 编辑、乐谱记谱或与本地音频无关的任务。
metadata:
  version: "4"
---

# REFM

REFM 处理本地音频文件，产出调性、BPM、分轨、段落结构、段落音频、段落 MIDI 和段落和弦。默认流程以“一首歌 + 指定段落”为单位；所有产物写入工作区，不写入项目目录。

默认流程只处理段落，不生成整曲 MIDI 或整曲和弦。

## 按请求路由

根据用户请求选择流程，只执行完成请求所需的步骤。

| 请求 | 流程 |
|---|---|
| 分析一首歌 | `stems` → `bpm(stem="drums")` → `key` → `structure` → 确认段落 → `split(stem="other")` → `midi` → `chords` |
| 分轨 | `stems` |
| BPM 和拍点 | `bpm` |
| 调性 | `key` |
| 段落结构 | `stems` → `bpm(stem="drums")` → `structure` |
| 段落音频 | `structure` → `split(label=..., stem=...)` |
| 段落音频（指定区间） | `bpm(stem="drums")` → `split(start=..., end=..., name=..., stem=...)` |
| 段落 MIDI | 段落音频 → `midi` |
| 段落和弦 | 段落音频 → `midi` → `chords` |

`midi` 的输入可以是原曲、分轨或段落音频；完整分析只对用户确认的段落调用 `midi` 和 `chords`。

## 产物

| 内容 | 路径 |
|---|---|
| 调性 | `<workspace>/analysis/<song_id>-key.json` |
| BPM | `<workspace>/analysis/<song_id>-bpm.json` |
| 分轨 | `<workspace>/stems/<song_id>/` |
| 段落结构 | `<workspace>/analysis/<song_id>-structure.json` |
| 段落音频 | `<workspace>/sections/<song_id>/<label 或 name>/<stem>/` |
| 段落 MIDI | `<workspace>/midi/<section_song_id>/<name>.mid` |
| 段落和弦 | `<workspace>/midi/<section_song_id>/chords.mid` |

`<section_song_id>` 是段落 WAV 的歌曲 ID，不是原曲 ID。段落音频为 WAV 24-bit，保留原始采样率和声道。

## 公共前置条件

- 输入音频必须能被 PyAV 解码，常用格式为 wav、mp3、m4a、flac。
- `structure` 需要已保存的 BPM 结果和全部四条分轨。
- `split` 标签模式需要已保存的 structure 结果；区间模式需要已保存的 BPM 结果，`name` 必填。
- `bpm` 指定 `stem` 时，需要对应的分轨。
- 工作区已有完整分轨、BPM 或结构结果时直接复用，不重复运行；结果必须来自对应工具，歌曲 ID 保持不变。
- 所有中间产物和结果只写入 `<workspace>`；`<workspace>` 默认在用户数据目录，用户指定目录时通过 `workspace` 参数传入。

## 完整分析

1. `stems(path)`：生成 drums、vocals、bass、other 四条分轨；已有则复用。
2. `bpm(path, engine="librosa", stem="drums")`：保留返回的 `bpm`。
3. `key(path)`：权重不可用时按“失败处理”询问用户安装或跳过。
4. `structure(path)`：读取 `sections`，按出现顺序列出标签和起止时间。
5. 将段落列表交给用户，确认需要分析哪些段落。用户未指定时不得自行选择；同名段落按出现顺序编号（如 chorus_1、chorus_2）。
6. 对确认的标签调用 `split(path, label=<label>, stem="other")`。多个同名段落时，先列出切出的文件和时间，由用户确认目标后再继续。
7. 按“模型策略”确认权重来源后，调用 `midi(section_path, engine="muscriptor", model="medium", bpm=<bpm>)`；用户选择 Basic Pitch 时，改为 `midi(section_path, engine="basic-pitch", bpm=<bpm>)`。
8. `chords(midi_path)`。
9. 返回每个段落的标签、起止时间、音频路径、MIDI 路径、和弦路径、实际模型和音符数。

## 单功能

### key

- 输入：本地音频路径。
- 前置：已安装 `skey` 可选依赖并具备权重。
- 输出：主音、大小调、置信度；结果写入 `analysis/<song_id>-key.json`。
- 权重不可用时询问用户安装或跳过，不得自行安装或改用其他算法。

### bpm

- 输入：本地音频路径；可用 `stem` 指定分轨。
- 前置：指定 `stem` 时需要对应分轨。
- 输出：BPM、拍数、拍点位置；结果写入 `analysis/<song_id>-bpm.json`。
- `engine` 默认 `librosa`；`muscriptor` 依赖可选组件，仅在用户明确指定时使用，不因结果异常自行切换。

### stems

- 输入：本地音频路径。
- 输出：vocals、drums、bass、other 四条 WAV，写入 `stems/<song_id>/`。

### structure

- 输入：本地音频路径。
- 前置：已保存的 BPM 结果和全部四条分轨。
- 输出：intro、verse、chorus、bridge、outro 段落及起止时间；结果写入 `analysis/<song_id>-structure.json`。标签为推断结果。

### split

- 输入：本地音频路径；`label` 或 `start`/`end` 二选一；可用 `stem` 指定分轨。
- 前置：标签模式需要 structure 结果；区间模式需要 BPM 结果。
- 输出：WAV 24-bit 和 manifest。标签模式按标签切出全部匹配段；区间模式将起止时间吸附到最近的拍点后切出一段。
- 区间模式的 `name` 必填，用于区分不同区间。

### midi

- 输入：原曲、分轨 WAV 或段落 WAV。
- 默认引擎为 basic-pitch；默认流程使用 muscriptor + medium。
- 使用 `medium` 前，按“模型策略”确认权重来源。
- 可用 `bpm` 显式指定速度；完整分析传入 `bpm(stem="drums")` 的结果。
- 输出：多轨 MIDI 文件，写入 `midi/<source_song_id>/<name>.mid`。
- 单条乐器轨直接返回 MIDI，不拆轨；不调用 `chords` 量化单轨。

### chords

- 输入：MIDI 文件。
- 可用 `bpm` 指定速度；未指定时使用 MIDI 内记录的速度。
- 输出：量化后的和弦长音 MIDI，写入 `midi/<source_song_id>/chords.mid`。
- 会合并所有非鼓轨，不支持选择单条乐器轨。

## 模型策略

- 段落 MIDI 使用 MuScriptor 的 `medium` 模型；`midi` 工具本身的默认引擎是 Basic Pitch。
- `medium` 权重在 HuggingFace 上是 gated 的：使用前需接受模型许可，并完成 `hf auth login` 或设置 `HF_TOKEN`；用户提供本地 `.safetensors` 路径时，直接将路径传给 `model`。
- 调用 `midi` 使用 `medium` 前，先确认权重来源：本地 `.safetensors` 路径，或已接受许可并完成 HF 登录。两者都没有时，先询问用户选择哪种方式，或改用 Basic Pitch；不得直接发起调用。
- 首次使用 `medium` 需要下载并加载权重，可能耗时数分钟；发起调用前向用户说明。
- 权重缺失或加载失败时，立即停止并询问用户。不得搜索本地磁盘、HF 缓存、历史命令或环境变量，不得尝试 small/large，不得自行下载。可选处理：提供本地权重路径、完成 HF 登录后重试、改用 Basic Pitch；回退必须由用户确认。
- MuScriptor 报输入或参数错误时，如实报告，不切换模型。
- 用户说明商用、商业安全，或明确不要非商业模型时，使用 Basic Pitch；不得将 MuScriptor 输出用于商业交付。
- MuScriptor 权重为 CC BY-NC 4.0，仅限非商业用途；Basic Pitch 为 Apache-2.0。安装可选依赖视为接受相应许可。结果中记录实际使用的模型。
- 分轨使用 Demucs，权重许可需另行确认；`key` 使用 S-KEY，权重仅限非商业研究。
- 用户明确指定 engine、model、stem 或 BPM 时，按用户指定；未指定时使用本文的默认值。

## 失败处理

- 缺少 BPM 结果：调用 `bpm(path, stem="drums")` 生成。
- 缺少分轨：调用 `stems(path)` 生成。
- 缺少结构结果：调用 `structure(path)` 生成。
- `key` 缺少依赖或权重：停止并询问用户安装或跳过；跳过时在结果中说明调性未生成。
- `bpm` 使用 `muscriptor` 引擎但缺少可选依赖：报告并询问是否安装，不自动切换引擎。
- `medium` 权重缺失或不可用：按“模型策略”立即停止并询问，不自行排查。
- `midi` 调用超时或失败：报告实际等待时间和错误，询问用户是否重试、更换权重或改用 Basic Pitch；不得静默重复调用。
- `chords` 不支持选轨：用户要单条乐器时返回 `midi` 生成的 MIDI，不拆轨、不量化。
- `chords` 结果异常（例如整段被压成一两个长块）：如实报告；提出的后续方案仅限 REFM 已有工具（更换音源、段落或重跑），由用户选择后再执行。
- 分轨缺少所需信息（例如 `other` 轨缺少人声或贝斯）：报告限制，询问是否更换音源，不自行补偿。
- 未检测到和弦：说明该段没有可用的和弦内容；仅在用户同意时更换段落重试。
- 标签未知：使用 `structure` 返回的实际标签，不猜测或自行映射。
- MCP 工具不可用（未注册、未连接或调用被拒绝）：报告现象并停止，不伪造结果，不用脚本替代。
- 工具报错或结果明显异常：如实报告现象和原因，停止并等待用户决定；不得自行换工具、换音源或换算法。
- 认为工具算法有问题：报告并停止，是否修复工具由用户决定。
- 需要额外步骤时：先说明理由并征得用户同意，再执行。

## 限制

- BPM 可能被估成半速或倍速。
- 段落标签为推断结果。
- 区间切分的起止会吸附到最近的拍点，实际时间可能与用户给的相差半拍。
- `other` 轨可能缺少部分乐器，因此和弦可能不完整。
- `chords` 会合并所有非鼓轨，不支持选择单条乐器轨。
- `chords` 只输出 MIDI；和弦名称和逐小节和弦表不由本流程生成，不得用 chroma 或模板匹配自行推断。

## 工作区规则

- 不得在项目目录、当前目录或 git 仓库中创建脚本、日志、临时音频或 dump 文件；需要临时脚本时写入系统临时目录，用完删除。
- 在项目里直接运行 CLI 时加 `-B`，避免生成 `__pycache__`。
- 不得下载或复制模型权重到项目目录，模型缓存保持在用户级目录。
- 分析报告只在用户要求时输出；输出时写入 `<workspace>` 或用户指定的位置。

## 返回格式

返回实际产物路径、段落标签与时间、实际模型、音符数（工具返回时）、和弦来源（`other`）、BPM 来源和回退情况。因模型或依赖暂停时，返回原因和待确认选项。