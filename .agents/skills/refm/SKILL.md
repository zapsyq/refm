---
name: refm
description: 使用 REFM 分析本地歌曲的调性、BPM、分轨与段落结构，并对指定段落生成 MIDI 与和弦，以及通过本机 ACE Music 服务或 Mureka API 生成歌曲或 Remix。适用于需要分析某首歌曲指定段落的和弦或 MIDI，或按提示词、旋律生成歌曲及 Remix 的场景；不适用于通用 MIDI 编辑、乐谱记谱及与本地音频无关的任务。
metadata:
  version: "10"
---

# REFM

REFM 处理本地音频，产出调性、BPM、分轨、段落结构、段落音频、段落 MIDI 与段落和弦，也可通过本机 ACE Music 服务或 Mureka API 生成歌曲。默认工作流以单曲的指定段落为分析单元，全部分析产物写入该曲的项目目录（`<workspace>`）；生成的歌曲写入调用时指定的输出目录。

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
| 生成歌曲 | `generate(prompt=..., output_dir=...)` |
| 生成后分析 | `generate(...)` → 按“完整分析”流程依次调用 `stems`、`bpm(stem="drums")`、`key`、`structure` |
| 旋律/MIDI 生成整首歌 | `generate(prompt=..., lyrics=..., melody=..., engine="mureka", output_dir=...)` |
| 续查已有生成或 Remix 任务 | `generate(task_id=..., output_dir=...)` |
| Remix 歌曲 | `remix(source=..., prompt=..., output_dir=...)` |
| 安装 ACE Music（Windows） | 说明安装内容与环境要求，经用户明确同意后运行终端命令 `refm setup ace --yes` |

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

`generate` 与 `remix` 的输出位于 `<output_dir>/<task_id>/`，包含 `song_<n>.<ext>` 与 `generation.json`，不在 `<workspace>` 内。生成工具本身不做分析；需要分析时，按“完整分析”流程对下载的歌曲显式指定 `<workspace>` 并调用其他分析工具。

## 公共前置条件

- 输入音频必须可由 PyAV 解码，常见格式包括 wav、mp3、m4a、flac。
- `structure` 依赖已保存的 BPM 结果与全部四条分轨。
- `split` 的标签模式依赖已保存的 structure 结果；区间模式依赖已保存的 BPM 结果，且 `name` 为必填项。
- `bpm` 指定 `stem` 时，需已存在对应分轨。
- 项目内已有完整分轨、BPM 或结构结果时直接复用，不重复执行；所有结果必须来自同一项目目录。
- 全部产物写入 `<workspace>`。每首歌曲在智能体工作目录下使用一个以曲名命名的子目录，并在所有调用中作为 `workspace` 传入；即使仅分析一首歌曲也应如此。
- 必须显式传入 `<workspace>`，不得依赖工具默认值；MCP 服务进程的当前目录不可控。若输入文件已属于某个项目，应复用该项目，不得新建同名目录。
- `generate` 默认使用 `ace` 引擎，需要本机已安装 ACE Music；REFM 在服务未运行时自动执行 `acemusic service start`，操作结束后自动关闭由本次调用启动的服务，已有运行中的服务则复用且不关闭。`mureka` 引擎需要环境变量 `MUREKA_API_KEY` 与网络访问，请求发送至 Mureka API 并按生成数量计费。`melody`（旋律/MIDI 生成整首歌）与 `remix` 会上传旋律文件或源音频到 Mureka，调用前应向用户说明。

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

### generate

- 输入：输出目录 `output_dir` 必填；`prompt` 在提示词生成时必填（`ace` 最长 2000 字符，`mureka` 最长 2000 字符），在 `mureka` 提供 `lyrics`/`melody` 或使用 `task_id` 时可空。可选 `engine`、`model`、`lyrics`、`styles`、`n`、`duration`、`seed`、`format`、`melody`、`task_id`、`timeout`。
- 仅在用户明确要求生成歌曲时调用。`engine` 默认为 `ace`；仅在用户明确指定或同意时使用 `mureka`，调用前说明请求将发送至 Mureka 并计费。
- `ace` 引擎连接本机 ACE Music 服务，默认模型 `ace-music-v1-flash`，可选 `ace-step-1.5`、`yue2`、`ace-step-1.0`；切换模型会重启 ACE Music 服务并修改其保存的模型设置，目标模型未安装时 REFM 会自动调用 `acemusic setup`/`download` 下载并安装（可能需下载数 GB，调用前应向用户说明磁盘空间与网络需求），服务启动失败且缺少目标模型时同样先自动安装再重试启动。REFM 会自动启动未运行的服务并在操作结束后关闭由本次调用启动的服务（已有运行中的服务复用且不关闭）；`ACEMUSIC_URL` 指定外部服务时不自动启停，也不自动安装模型。找不到 `acemusic` 可执行文件（可用 `ACEMUSIC_BIN` 指定）时，向用户说明 Windows 可通过 `refm setup ace` 安装官方 ACE Music CLI、Python 环境与默认模型权重（约需 13 GB 以上磁盘空间与网络连接；安装内容与模型受各自许可约束），经用户明确同意后运行终端命令 `refm setup ace --yes`，安装成功后重新调用 `generate`；用户未同意、非 Windows 平台或安装失败时如实报告并停止，不得自动切换引擎。需要查看服务当前模型与已安装模型时，可在终端运行 `refm generate --list-models`（`--engine mureka --list-models` 列出 Mureka 模型）。
- `mureka` 引擎需要 `MUREKA_API_KEY`，缺少时停止，不得询问用户在对话中提供密钥。
- `styles` 为风格列表，`ace` 会将其以逗号拼接到 caption 前，`mureka` 仅接受内置风格：`pop`、`rock`、`jazz`、`r&b`、`edm`、`ambient`、`folk`、`latin`、`k-pop`、`j-pop`、`house`、`gospel`、`lo-fi`。`mureka` 的 `styles` 不能与 `lyrics` 或 `melody` 同时使用。
- `lyrics` 两个引擎均支持；`mureka` 只提供 `lyrics` 时走歌词生成歌曲接口（`prompt` 可空，最长 1024 字符）。`melody` 仅 `mureka` 支持：上传旋律音频（mp3/m4a，5–60 秒）或 MIDI（建议 MIDI，最大 10 MB）并按旋律生成整首歌，必须同时提供 `lyrics`，不能与 `styles` 或 `duration` 同时使用，`mureka-o2` 不支持旋律输入。
- `seed` 仅 `ace` 支持；`model` 两个引擎均支持：`ace` 默认 `ace-music-v1-flash`，可选 `ace-step-1.5`、`yue2`、`ace-step-1.0`；`mureka` 默认 `auto`，可选 `mureka-7.6`、`mureka-o2`、`mureka-8`、`mureka-9`、`mureka-9.5`。引擎不支持的字段会直接报错，不得拆分请求绕过限制。
- `n` 为 1–3；`duration` 为秒，`ace` 按模型限制：`ace-music-v1-flash` 1–600、`ace-step-1.5` 10–600、`yue2` 1–360、`ace-step-1.0` 10–240；`mureka` 为 120–300 且仅支持 `mureka-9.5`。
- `format` 默认为 `wav`，可选 `wav`、`flac`、`mp3`。工具轮询至完成后下载音频，返回本地路径、`task_id` 与元数据路径；`generation.json` 记录引擎、模型、请求参数与歌曲信息。
- `task_id` 用于续查已有任务（ACE 会话 ID 或 Mureka 任务 ID）并下载结果，不重新提交、不重复计费。输出目录已有 `generation.json` 时自动识别引擎；否则 `engine` 默认 `ace`，Mureka 任务需显式传 `engine="mureka"`（Remix 任务的 `task_id` 同样通过此方式续查）。
- 生成完成后如需分析，按“完整分析”流程依次调用 `stems` → `bpm(stem="drums")` → `key` → `structure`，并为分析显式指定 `<workspace>`；`generate` 工具本身不做分析。
- 超时或任务失败时报告 `task_id`（或会话 ID）与原因，不自动重新提交；可询问用户是否稍后用 `task_id` 续查或重新生成。

### remix

- 输入：源音频 `source`（mp3/m4a）、提示词 `prompt`（必填，最长 1024 字符）、输出目录 `output_dir`；可选 `lyrics`（最长 5000 字符）、`model`、`n`、`format`、`timeout`。
- 仅使用 Mureka 云端 API，需要 `MUREKA_API_KEY`；上传源音频到 Mureka 并按生成数量计费，调用前说明。
- `model` 可选 `mureka-8`（音频 10–350 秒，不支持纯人声、纯伴奏或纯音乐）与 `mureka-9.5`（10–480 秒，支持纯人声、伴奏、纯音乐）。
- `n` 为 1–3；`format` 默认为 `wav`；下载结果可按“完整分析”流程单独分析。
- 返回 `task_id`、歌曲路径与元数据路径；超时或失败时报告 `task_id` 与原因，不自动重新提交。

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
- `generate` 的 `ace` 引擎连接本机 ACE Music 服务，ACE Music 为独立程序，其模型受各自许可约束，REFM 不分发；`mureka` 引擎与 `remix` 调用 Mureka 云端服务，不随 REFM 分发模型权重，使用须遵守 Mureka 服务条款与计费规则。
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
- `generate` 使用 `ace` 引擎但找不到 `acemusic` 可执行文件：向用户说明 Windows 可通过 `refm setup ace` 安装官方 ACE Music CLI、Python 环境与默认模型权重（约需 13 GB 以上磁盘空间与网络连接；安装内容与模型受各自许可约束），经用户明确同意后运行 `refm setup ace --yes`，安装成功后重新调用 `generate`；用户未同意、非 Windows 平台或安装失败时报告错误并停止，不得自动切换引擎。
- `generate` 使用 `ace` 引擎但服务自动启动失败（非缺少可执行文件或目标模型所致）：报告错误并停止，不得自行重启用户的服务或自动切换引擎。
- `generate` 使用 `ace` 引擎但目标模型自动安装失败，或服务由命令行参数锁定模型：如实报告并停止，不得自行重启用户的服务或切换引擎。
- `generate` 使用 `mureka` 引擎但缺少 `MUREKA_API_KEY`：报告缺少该环境变量并停止，不得要求用户在对话中提供密钥。
- `generate` 超时或任务失败：报告 `task_id`（或会话 ID）、状态与失败原因，询问用户是否稍后用 `generate(task_id=...)` 续查或重新生成；不得静默重新提交。
- `remix` 缺少 `MUREKA_API_KEY`、未指定 `prompt` 或源音频不符合模型要求：如实报告并停止，不得改用其他引擎或自行裁剪音频。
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
