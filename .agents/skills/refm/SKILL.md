---
name: refm
description: 使用 REFM 分析本地歌曲的调性、BPM、分轨与段落结构，并对指定段落生成 MIDI 与和弦。适用于需要分析某首歌曲指定段落的和弦或 MIDI 的场景；不适用于通用 MIDI 编辑、乐谱记谱及与本地音频无关的任务。
metadata:
  version: "5"
---

# REFM

REFM 处理本地音频，产出调性、BPM、分轨、段落结构、段落音频、段落 MIDI 与段落和弦。默认工作流以单曲的指定段落为分析单元，全部产物写入该曲的项目目录（`<workspace>`）。

默认工作流仅处理段落，不生成整曲 MIDI 或整曲和弦。

## 按请求路由

根据用户请求选择工作流，仅执行完成请求所需的步骤。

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

`midi` 可接受原曲、分轨或段落音频作为输入；完整分析仅对用户确认的段落调用 `midi` 与 `chords`。

## 产物

| 内容 | 路径 |
|---|---|
| 项目信息 | `<workspace>/project.json` |
| 原曲副本 | `<workspace>/<原曲文件名>` |
| 调性 | `<workspace>/analysis/key.json` |
| BPM | `<workspace>/analysis/bpm.json` |
| 分轨 | `<workspace>/stems/` |
| 段落结构 | `<workspace>/analysis/structure.json` |
| 段落音频 | `<workspace>/sections/<label 或 name>/<stem>/` |
| 段落 MIDI | `<workspace>/midi/<name>.mid` |
| 段落和弦 | `<workspace>/midi/<name>_chords.mid` |

`<workspace>` 是该曲的项目目录，而非 `song_id`。工具自动创建 `project.json` 并复制原曲。段落音频采用 24-bit WAV，保留原始采样率与声道。

## 公共前置条件

- 输入音频必须可由 PyAV 解码，常见格式包括 wav、mp3、m4a、flac。
- `structure` 依赖已保存的 BPM 结果与全部四条分轨。
- `split` 的标签模式依赖已保存的 structure 结果；区间模式依赖已保存的 BPM 结果，且 `name` 为必填项。
- `bpm` 指定 `stem` 时，需已存在对应分轨。
- 项目内已有完整分轨、BPM 或结构结果时直接复用，不重复执行；所有结果必须来自同一项目目录。
- 全部产物写入 `<workspace>`。每首歌曲在智能体工作目录下使用一个以曲名命名的子目录，并在所有调用中作为 `workspace` 传入；即使仅分析一首歌曲也应如此。
- 必须显式传入 `<workspace>`，不得依赖工具默认值；MCP 服务进程的当前目录不可控。若输入文件已属于某个项目，应复用该项目，不得新建同名目录。

## 完整分析

0. 确定工作区：在智能体当前工作目录下，以原曲文件名（不含扩展名）作为项目目录，例如 `<工作目录>/Thandi - Chemicals/`。工具自动创建 `project.json` 并复制原曲；后续所有调用均传入该绝对路径。
1. `stems(path)`：生成 drums、vocals、bass、other 四条分轨；已有结果则复用。
2. `bpm(path, engine="librosa", stem="drums")`：保留返回的 `bpm`。
3. `key(path)`：权重不可用时，按“失败处理”章节询问用户安装或跳过。
4. `structure(path)`：读取 `sections`，按出现顺序列出标签与起止时间。
5. 将段落列表提交用户，确认需要分析哪些段落。用户未指定时不得自行选择；同名段落按出现顺序编号（如 chorus_1、chorus_2），编号仅用于展示和选择，非 `label` 参数的值。
6. 对已确认的标签调用 `split(path, label=<原始标签>, stem="other")`，标签始终使用 structure 返回的值（如 chorus）。标签模式会切出全部同名段落；先列出文件与时间，由用户确认目标后再继续。用户只需其中一段时，可改用区间模式，传入该段起止时间，`name` 使用展示编号（如 chorus_1）。
7. 按“模型策略”确认权重来源后，调用 `midi(section_path, engine="muscriptor", model="medium", bpm=<bpm>)`；若用户选择 Basic Pitch，则改为 `midi(section_path, engine="basic-pitch", bpm=<bpm>)`。
8. `chords(midi_path)`。
9. 返回每个段落的标签、起止时间、音频路径、MIDI 路径、和弦路径、实际模型与音符数。

## 单功能

### key

- 输入：本地音频路径。
- 前置：已安装 `skey` 可选依赖，且权重可用。
- 输出：主音、大小调、置信度；结果写入 `analysis/key.json`。
- 权重不可用时询问用户安装或跳过，不得自行安装或改用其他算法。

### bpm

- 输入：本地音频路径；可通过 `stem` 指定分轨。
- 前置：指定 `stem` 时需已存在对应分轨。
- 输出：BPM、拍数、拍点位置；结果写入 `analysis/bpm.json`。
- `engine` 默认为 `librosa`；`muscriptor` 依赖可选组件，仅在用户明确指定时使用，不得因结果异常自行切换。

### stems

- 输入：本地音频路径。
- 输出：vocals、drums、bass、other 四条 WAV，写入 `stems/`；实际引擎与模型写入 `analysis/stems.json`。
- `engine` 默认为 `demucs`，不接受 `model` 参数；`pymss` 依赖可选组件，仅在用户明确指定时使用，不得因结果异常自行切换。
- `pymss` 必须指定 `model`，模型名取自用户指定或 pymss 清单，不得猜测。模型与 `demucs` 默认权重相同时复用本地权重，不重复下载；其余模型首次运行需联网下载，调用前应向用户说明。
- 模型必须输出四条核心分轨；多余轨（如 guitar、piano）一并保存，不参与分析。
- 更换引擎或模型会覆盖 `stems/` 下的同名分轨，并清理多余轨。
- 显存不足或模型加载失败时如实报告并停止，不得自行更换模型或引擎。

### structure

- 输入：本地音频路径。
- 前置：已保存的 BPM 结果与全部四条分轨。
- 输出：intro、verse、chorus、bridge、outro 段落及起止时间；结果写入 `analysis/structure.json`。标签由算法推断。

### split

- 输入：本地音频路径；`label` 与 `start`/`end` 二选一；可通过 `stem` 指定分轨。
- 前置：标签模式依赖 structure 结果；区间模式依赖 BPM 结果。
- 输出：24-bit WAV 与 manifest。标签模式切出全部匹配段；区间模式将起止时间吸附至最近拍点后切出一段。
- 区间模式的 `name` 为必填项，用于区分不同区间；输出为 `sections/<name>/<stem>/<name>.wav`，不再追加序号。

### midi

- 输入：原曲、分轨 WAV 或段落 WAV。
- 默认引擎为 basic-pitch；默认工作流使用 muscriptor + medium。
- 使用 `medium` 前，按“模型策略”确认权重来源。
- 可通过 `bpm` 显式指定速度；完整分析传入 `bpm(stem="drums")` 的结果。
- 输出：多轨 MIDI 文件，写入 `midi/<name>.mid`。
- 单乐器轨直接返回 MIDI，不做拆轨，也不调用 `chords` 量化。

### chords

- 输入：MIDI 文件。
- 可通过 `bpm` 指定速度；未指定时使用 MIDI 内记录的速度。
- 输出：量化后的和弦长音 MIDI，写入 `midi/<name>_chords.mid`。
- 合并所有非鼓轨，不支持选择单条乐器轨。

## 模型策略

- 段落 MIDI 使用 MuScriptor 的 `medium` 模型；`midi` 工具的默认引擎为 Basic Pitch。
- `medium` 权重在 HuggingFace 上受限（gated）：使用前需接受模型许可，并完成 `hf auth login` 或设置 `HF_TOKEN`；用户提供本地 `.safetensors` 路径时，直接将路径传给 `model`。
- 调用 `midi` 且使用 `medium` 前，须先确认权重来源：本地 `.safetensors` 路径，或已接受许可并完成 HF 登录。两者均不具备时，先询问用户选择其中一种方式，或改用 Basic Pitch；不得直接发起调用。
- 首次使用 `medium` 需下载并加载权重，可能耗时数分钟；发起调用前应向用户说明。
- 权重缺失或加载失败时立即停止并询问用户。不得检索本地磁盘、HF 缓存、历史命令或环境变量，不得尝试 small/large，不得自行下载。可选处理：提供本地权重路径、完成 HF 登录后重试、改用 Basic Pitch；回退须经用户确认。
- MuScriptor 报告输入或参数错误时如实报告，不得切换模型。
- 用户声明商用、商业安全，或明确排除非商业模型时，使用 Basic Pitch；不得将 MuScriptor 输出用于商业交付。
- MuScriptor 权重为 CC BY-NC 4.0，仅限非商业用途；Basic Pitch 为 Apache-2.0。安装可选依赖视为接受相应许可。结果中记录实际使用的模型。
- 分轨默认使用 Demucs，权重许可需另行确认；`pymss` 模型的权重许可由清单与各托管页面决定，通常仅限非商业用途；`key` 使用 S-KEY，权重仅限非商业研究。
- 用户明确指定 engine、model、stem 或 BPM 时按用户指定执行；未指定时使用本文默认值。

## 失败处理

- 缺少 BPM 结果：调用 `bpm(path, stem="drums")` 生成。
- 缺少分轨：调用 `stems(path)` 生成。
- 缺少结构结果：调用 `structure(path)` 生成。
- `workspace` 已属于另一首歌曲（工具报“该目录已属于另一首歌”）：改用新的曲名目录，不得覆盖或删除原项目。
- `key` 缺少依赖或权重：停止并询问用户安装或跳过；跳过时在结果中说明调性未生成。
- `bpm` 使用 `muscriptor` 引擎但缺少可选依赖：报告并询问是否安装，不得自动切换引擎。
- `medium` 权重缺失或不可用：按“模型策略”立即停止并询问，不得自行排查。
- `midi` 调用超时或失败：报告实际等待时间与错误，询问用户是否重试、更换权重或改用 Basic Pitch；不得静默重复调用。
- `chords` 不支持选轨：用户需要单条乐器时，返回 `midi` 生成的 MIDI，不拆轨、不量化。
- `chords` 结果异常（例如整段被压缩为一两个长块）：如实报告；后续方案仅限 REFM 已有工具（更换音源、段落或重新执行），经用户选择后再执行。
- 分轨缺少所需信息（例如 `other` 轨缺少人声或贝斯）：报告限制，询问是否更换音源，不得自行补偿。
- 未检测到和弦：说明该段没有可用的和弦内容；仅在用户同意时更换段落重试。
- 标签未知：使用 `structure` 返回的实际标签，不得猜测或自行映射。
- MCP 工具不可用（未注册、未连接或调用被拒）：报告现象并停止，不得伪造结果，不得以脚本替代。
- 工具报错或结果明显异常：如实报告现象与原因，停止并等待用户决定；不得自行更换工具、音源或算法。
- 认为工具算法存在问题：报告并停止；是否修复由用户决定。
- 需要额外步骤时：先说明理由并征得用户同意，再执行。

## 限制

- BPM 可能被识别为半速或倍速。
- 段落标签由算法推断。
- 区间切分的起止时间会吸附至最近拍点，实际时间可能与用户给定值相差半拍。
- `other` 轨可能缺少部分乐器，导致和弦不完整。
- `chords` 合并所有非鼓轨，不支持选择单条乐器轨。
- `chords` 仅输出 MIDI；本流程不生成和弦名称或逐小节和弦表，不得以 chroma 或模板匹配自行推断。
- `midi/` 与 `analysis/` 下的文件按输入名称命名，重复分析同名内容将覆盖旧结果。

## 工作区规则

- 不得在 REFM 源码仓库或与任务无关的项目目录中创建脚本、日志、临时音频或 dump 文件；临时脚本应写入系统临时目录，并在使用后删除。
- 在项目中直接运行 CLI 时使用 `-B`，避免生成 `__pycache__`。
- 不得将模型权重下载或复制到项目目录；模型缓存应保留在用户级目录。
- `<workspace>` 是交付目录而非缓存：分析产物直接写入此处，不得要求用户检索其他目录。
- 分析报告仅在用户要求时输出；输出时写入 `<workspace>` 或用户指定位置。

## 返回格式

返回 `<workspace>` 的绝对路径及其中的相对路径（`analysis/`、`stems/`、`sections/`、`midi/`）；同时返回段落标签与时间、实际模型、音符数（工具返回时）、和弦来源（`other`）、BPM 来源与回退情况。因模型或依赖暂停时，返回原因与待确认选项。
