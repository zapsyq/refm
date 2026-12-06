---
name: refm
description: 用 REFM 逆向分析整首歌或指定段落，包括分轨、BPM、段落、切分、MIDI 和和弦。适用于本地音频分析，不用于普通 MIDI 编辑或乐谱记谱。
metadata:
  version: "3"
---

# REFM

当任务依赖本地歌曲的音频时，使用 REFM 分析分轨、BPM 和拍点、段落布局、段落音频、MIDI 或和弦。整曲 MIDI 与段落 MIDI 分开处理；只有用户要求整首歌时才使用整曲结果。

## 流程选择

根据请求选择流程，只执行完成请求所需的工具。整曲和弦所需的分轨和 BPM 属于流程本身，不算额外步骤。

| 请求 | 流程 |
|---|---|
| 分轨 | `stems(path)` |
| BPM 和拍点 | `bpm(path, engine="librosa", stem=None)` |
| 调性 | `key(path)`；需要安装 `skey` 可选依赖 |
| 段落布局 | `stems` → `bpm(stem="drums")` → `structure` |
| 段落音频 | 段落布局 → `split(path, label, stem=None)` |
| 段落音频（指定区间） | `bpm(path, stem="drums")` → `split(path, start=<秒>, end=<秒>, name=<名称>, stem=None)` |
| 段落 MIDI | 段落音频 → `midi(section_wav, ...)`；不调用 `chords` |
| 段落和弦 | 段落音频 → `midi(section_wav, ...)` → `chords(midi_path)` |
| 整曲 MIDI / 单条乐器 | `bpm(...)` → `midi(path, ...)`；不调用 `chords` |
| 整曲和弦 | `stems` → `bpm(stem="drums")` → `midi(other 路径, bpm)` → `chords(midi_path)` |

- 整曲和弦默认使用 `other` 轨。只有用户明确要求混音版时，才用 `midi(path)` → `chords`，并在结果中标注含人声。
- 单条乐器轨直接返回 `midi` 生成的 MIDI；它是多轨文件，不保证只含该乐器，不要拆轨，也不要调用 `chords` 量化单轨。
- 走分轨的流程用 `bpm(stem="drums")`；只有用户明确只要混音 BPM 时用 `stem=None`。
- 用户明确指定 engine、model、stem 或 BPM 时，按用户指定；未指定时使用上面的默认值。
- `stems`、`bpm`、`structure`、`split` 接收原歌曲路径；`midi` 接收原曲、分轨 WAV 或切出的段 WAV；`chords` 只接收 MIDI。
- RMS、chroma、和弦命名、逐小节和弦表不属于 REFM 流程。

## 边界

- 只执行用户明确要求的步骤，不自行新增分析或扩大范围。
- 不绕过 REFM 工具写脚本或跑替代方案（librosa chroma、和弦模板匹配、逐小节和弦表等）。
- 工具报错或结果明显异常时，如实报告现象和原因，停止并等待用户决定；不要自行换工具、换音源、换算法。
- 认为工具算法有问题时，报告并停止，是否修复工具由用户决定。
- 需要额外步骤时，先说明理由并征得用户同意，再执行。

## 前置条件

- 输入音频为 PyAV 可解码的格式，常用 wav / mp3 / m4a / flac。
- `structure` 需要已保存的 BPM 结果和全部四条分轨。
- `split` 标签模式需要已保存的 structure 结果；区间模式需要已保存的 BPM 结果。指定 `stem` 时，需要对应的分轨。
- `bpm` 指定 `stem` 时，需要对应的分轨。
- 整曲和弦需要全部四条分轨和已保存的 BPM 结果，MIDI 输入是 `other` 分轨。
- 整曲 MIDI / 单条乐器使用原曲时不需要分轨；指定分轨时，需要对应的分轨。
- 工作区已有完整分轨或已保存的 BPM/结构结果时，直接复用，不重复运行。
- 工具报告缺少结果时，先运行依赖的工具；结果必须来自对应工具，歌曲 ID 保持不变。

## 工作区

- 所有中间产物和结果只写入 `<workspace>`；不要写入项目目录、当前目录或 git 仓库。
- `<workspace>` 默认在用户数据目录，不在项目里；用户指定目录时，把路径传给工具的 `workspace` 参数。
- 不要在项目里创建脚本、日志、临时音频或 dump 文件。需要临时脚本时写到系统临时目录，用完删除。
- 在项目里直接运行 CLI 时加 `-B`，避免生成 `__pycache__`。
- 不要下载或复制模型权重到项目目录，模型缓存保持在用户级目录。
- 分析报告只在用户要求时输出；输出时写到 `<workspace>` 或用户指定的位置。

## 执行步骤

### 整曲和弦

1. `stems(path)` 生成四条分轨。
2. `bpm(path, engine="librosa", stem="drums")`，保留返回的 `bpm`。
3. 用 `stems` 返回的 `other` 路径调用 `midi(..., engine="muscriptor", model="medium", bpm=<bpm>)`；不可用时按“模型策略”处理。
4. `chords(midi_path)` 量化和弦。

### 整曲 MIDI / 单条乐器

1. `bpm(path)`；如果已经有分轨且用户要按鼓轨对齐，用 `bpm(path, stem="drums")`。
2. `midi(path, engine="muscriptor", model="medium", bpm=<bpm>)`；用户指定分轨时，把 `path` 换成对应分轨 WAV。
3. 返回 `midi_path`，不调用 `chords`。

### 段落和弦

1. `stems(path)` 生成四条分轨。
2. `bpm(path, engine="librosa", stem="drums")`，保留返回的 `bpm`。
3. `structure(path)`，查看 `sections[].label`。
4. `split(path, label=<label>, stem="other")`，保留 `sections[].path`。
5. `midi(section_path, engine="muscriptor", model="medium", bpm=<bpm>)`；不可用时按“模型策略”处理。
6. `chords(midi_path)` 量化和弦。

高潮、副歌或 drop 通常对应 `chorus`；如果 `structure` 返回的标签不同，以实际标签为准。

多段匹配时，先全部切出并列出名称和时间，由用户确认目标段后再转 MIDI；用户确认前不进行 MIDI 转换。

### 指定区间

用户给出大致时间时，直接用区间模式，不需要 structure：

1. `bpm(path, engine="librosa", stem="drums")`，保留拍点结果。
2. `split(path, start=<开始秒>, end=<结束秒>, name=<名称>, stem=<轨>)`；start/end 用秒，name 必填，用来区分不同区间。工具会把起止吸附到最近的拍点。
3. 返回时列出用户给的时间和实际切出的时间，说明吸附后的差异。

切出后的 MIDI 和和弦步骤与“段落和弦”相同。

## 模型策略

- MIDI 使用 MuScriptor 的 `medium` 模型；`midi` 工具本身的默认引擎是 Basic Pitch。
- `medium` 权重在 HuggingFace 上是 gated 的：使用前需接受模型许可，并完成 `hf auth login` 或设置 `HF_TOKEN`；用户提供本地 `.safetensors` 路径时，直接将路径传给 `model`。
- `medium` 权重缺失或无法加载时，立即停止 MIDI 步骤并询问用户。不要搜索本地磁盘、HF 缓存、历史命令或环境变量，不要尝试 small/large，也不要自行下载。只给出三个选项：
  - 提供本地权重路径；
  - 完成 HF 登录/许可后重试；
  - 改用 Basic Pitch。
  只有用户选定后，才能继续排查或执行。回退必须由用户确认。
- MuScriptor 报输入或参数错误时，如实报告，不切换模型。
- 用户说明商用、商业安全，或明确不要非商业模型时，使用 Basic Pitch；不得将 MuScriptor 输出用于商业交付。
- MuScriptor 权重为 CC BY-NC 4.0，仅限非商业用途；Basic Pitch 为 Apache-2.0。安装可选依赖视为接受相应许可。结果中记录实际使用的模型。
- 分轨使用 Demucs，权重许可需另行确认；用户要求调性时，`key` 使用 S-KEY，权重仅限非商业研究。

## 失败处理

- 缺少 BPM 结果（区间切分、段落或整曲和弦流程）：调用 `bpm(path, stem="drums")`；用户只要混音 BPM 时用 `bpm(path)`。
- 缺少分轨：调用 `stems(path)`。
- 缺少结构结果：调用 `structure(path)`。
- 整曲和弦缺少分轨：调用 `stems(path)`；用户明确拒绝分轨时，说明只能出混音版或整曲 MIDI，等用户选择。
- `chords` 不支持选轨：用户要单条乐器时，返回 `midi` 生成的 MIDI，不拆轨、不量化。
- 标签未知：使用 `structure` 返回的实际标签。
- `medium` 权重缺失或不可用：按“模型策略”立即停止并询问，不自行排查。
- `chords` 结果异常（例如整段被压成一两个长块）：如实报告；可提出的后续方案仅限 REFM 已有工具（更换音源、段落或重跑），由用户选择后再执行。
- 分轨缺少所需信息（例如 `other` 轨缺少人声或贝斯）：报告限制，询问是否更换音源，不自行补偿。
- 未检测到和弦：说明该段没有可用的和弦内容；仅在用户同意时切换段落重试。
- 其他工具错误：如实报告，不自行构造结果。

## 输出

| 内容 | 路径 |
|---|---|
| 分轨 | `<workspace>/stems/<song_id>/` |
| BPM | `<workspace>/analysis/<song_id>-bpm.json` |
| 结构 | `<workspace>/analysis/<song_id>-structure.json` |
| 段落切分 | `<workspace>/sections/<song_id>/<label 或 name>/<stem>/` |
| MIDI | `<workspace>/midi/<source_song_id>/<name>.mid` |
| 和弦 | `<workspace>/midi/<source_song_id>/chords.mid` |

`<source_song_id>` 是输入音频的 ID。整曲和弦的 MIDI 来自 `other.wav`，所以这里记录的是分轨 WAV 的 ID，不是原曲 ID。

段落切分为 WAV 24-bit，保留原始采样率和声道。

## 限制

- 区间切分的起止会吸附到最近的拍点，实际时间可能和用户给的差半拍。
- 段落标签是推断结果。
- BPM 可能被估成半速或倍速。
- `other` 轨可能缺少部分乐器，因此和弦可能不完整。
- `chords` 会合并所有非鼓轨，不支持选择单条乐器轨。
- 整曲和弦默认使用 `other` 轨；混音版只在用户明确要求时生成。
- `chords` 只输出 MIDI；和弦名称和逐小节和弦表不由本流程生成，不要用 chroma 或模板匹配自行推断。
- 单个段落的结果只覆盖该段，不代表整曲结果。

## 结束

返回产物路径、标签、时间、实际模型、音符数（如果工具返回）、和弦来源（`other` 或混音）、BPM 来源和回退情况；如果因 `medium` 权重暂停，返回原因和待确认选项。

用户只要 MIDI 时，在 `midi` 之后停止，不调用 `chords`；整曲和弦不经过 `split`。