<div align="center">

# REFM

### Reverse Engineering For Music

**本地单曲音乐分析与转谱工具**

[![Python](https://img.shields.io/badge/python-3.11-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-f4c430?style=flat-square)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-9_tools-5c4ee5?style=flat-square)](#mcp)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey?style=flat-square)](#环境要求)

</div>

[中文](README.md) | [English](README.en.md)

---

REFM 是本地运行的单曲音乐逆向分析工具。它将音频分离为分轨，分析 BPM、拍点与段落结构，按段落切分音频，并对指定段落执行 MIDI 转谱与和弦量化。全部分析在本机完成，提供命令行与 MCP 两种接口。可选通过本机 ACE Music 服务或 Mureka API 生成歌曲，生成的音频可直接作为分析输入。

> [!NOTE]
> 项目处于早期阶段（0.1.x），命令与输出可能调整。

## 快速开始

### 环境要求

- Python 3.11
- [uv](https://docs.astral.sh/uv/)
- Windows、Linux 或 Apple Silicon macOS
- GPU 可选；未检测到 GPU 时使用 CPU

### 安装

```bash
git clone <repo>
cd refm
uv sync
```

可选组件：

```bash
uv sync --extra muscriptor   # MuScriptor 转谱
uv sync --extra skey         # 调性分析
```

激活虚拟环境：

```bash
# Windows
.venv\Scripts\activate

# Linux / macOS
source .venv/bin/activate
```

> [!IMPORTANT]
> `uv.lock` 解析并安装的是 PyTorch 的 CPU 构建。如需启用 GPU 推理，应在执行 `uv sync` 后重新安装对应的 CUDA 构建：
>
> ```bash
> uv pip install torch torchaudio --torch-backend=auto
> ```
>
> `--torch-backend=auto` 依据本机 CUDA 驱动选择兼容的 PyTorch 索引；亦可显式指定，例如 `--torch-backend=cu128`。该参数仅适用于 `uv pip`。详见 [uv 官方 PyTorch 集成指南](https://docs.astral.sh/uv/guides/integration/pytorch/#automatic-backend-selection)。

### 完整分析示例

```bash
refm stems song.mp3
refm bpm song.mp3 --stem drums
refm structure song.mp3
refm split song.mp3 --label chorus --stem other
refm midi "./song/sections/chorus/other/chorus_1.wav" --engine muscriptor --model medium --bpm 136
refm chords "./song/midi/chorus_1.mid"
```

`structure` 依赖已保存的 BPM 结果与四条分轨。切分结果以 24-bit WAV 输出，保留原始采样率与声道；`chords` 输出 MIDI。

分轨默认使用 Demucs。安装可选依赖后可以切换引擎：

```bash
uv sync --extra pymss          # 或 pip install "refm[pymss]"

refm stems song.mp3 --engine pymss --model bs_roformer_4stems_ft
refm stems song.mp3 --engine pymss --model HTDemucs4
```

pymss 不含权重，必须指定 `--model`。指定的模型与 demucs 默认权重相同时，复用本地权重，不重复下载；其余模型由 pymss 首次运行时从 ModelScope 或 Hugging Face 下载，`REFM_MODEL_DIR` 可指定缓存目录。

模型须输出 vocals、drums、bass、other 四轨，缺轨即报错。多余轨（如 guitar、piano）保存但不分析。实际引擎与模型写入 `analysis/stems.json`。

### 歌曲生成

`generate` 提供统一的生成接口，按 `--engine` 选择引擎；`remix` 使用 Mureka 对已有音频执行 Remix。音频下载至 `<output>/<task_id>/song_<n>.<ext>`，并在同目录写入 `generation.json` 元数据。

| 引擎 | 说明 | 模型 |
|---|---|---|
| `ace`（默认） | 连接本机 ACE Music 服务（HTTP API，`http://127.0.0.1:23765`） | `ace-music-v1-flash`（默认）、`ace-step-1.5`、`yue2`、`ace-step-1.0` |
| `mureka` | 调用 [Mureka API](https://platform.mureka.cn/docs/api/operations/post-v1-song-easy-generate.html) | `auto`、`mureka-7.6`、`mureka-o2`、`mureka-8`、`mureka-9`、`mureka-9.5` |

ACE Music V1 Flash 是独立程序，需另行安装。Windows 上可运行 `refm setup ace` 自动安装：下载官方 `acemusic-windows-amd64.zip`，校验 SHA-256 后把 `acemusic.exe` 安装到 `%USERPROFILE%\.local\bin`（可用 `ACEMUSIC_INSTALL_DIR` 修改），再执行 `acemusic setup` 与 `acemusic download` 准备 Python 环境和模型权重（约需 13 GB 以上磁盘空间和网络连接；`--yes` 跳过确认，`--json` 输出结果）。其他平台目前需按 ACE Music 官方文档安装。

REFM 调用 `ace` 引擎时会在 `127.0.0.1:23765–23784` 上探测服务：已有运行中的服务直接复用；没有服务时自动执行 `acemusic service start`，本次操作结束后自动关闭由 REFM 启动的服务（已有运行中的服务不会被关闭）。`acemusic` 不在 PATH 或桌面版安装目录时可用 `ACEMUSIC_BIN` 指定可执行文件；`ACEMUSIC_URL` 指定已有服务地址（设置后不自动启动，也不自动安装模型）。`mureka` 引擎需要环境变量 `MUREKA_API_KEY`，`MUREKA_BASE_URL` 可覆盖默认的 `https://api.mureka.cn`。

`ace` 切换模型时通过 ACE Music 的设置接口切换并等待其服务重启；目标模型未安装时会自动调用 `acemusic setup`/`download` 下载并安装（可能需要数 GB 磁盘空间和网络）；服务启动失败且缺少目标模型时也会先自动安装再重试启动。由命令行参数指定模型启动的服务不能通过接口切换。未指定 `--model` 时使用 `ace-music-v1-flash`。`refm generate --list-models` 从 ACE Music 服务读取当前模型与各模型安装状态（服务未运行时同样自动启停）；`--engine mureka --list-models` 列出 Mureka 支持的模型。

```bash
# 本地 ACE Music V1 Flash（默认引擎）
refm generate "sunset synthwave, female vocal" --styles edm --n 1 --output ./generated

# Mureka 云端
export MUREKA_API_KEY=...
refm generate "sunset synthwave, female vocal" --engine mureka --model mureka-9 --styles pop,edm --output ./generated

# 查看 ACE Music 服务当前模型与已安装模型
refm generate --list-models

# 上传旋律或 MIDI 生成整首歌（Mureka, 需要歌词）
refm generate --engine mureka --melody melody.mid --lyrics-file lyrics.txt --output ./generated

# 续查已有任务并下载结果, 不重新提交生成
refm generate --task-id <task_id> --output ./generated

# 对已有音频执行 Remix（Mureka）
refm remix song.mp3 --prompt "jazz piano version" --model mureka-9.5 --output ./generated

# Windows 首次安装 ACE Music（官方 CLI、Python 环境与模型权重）
refm setup ace
```

- `prompt` 为生成提示词，最长 2000 字符；`ace` 直接作为 caption，`styles` 以逗号拼接到 caption 前。`mureka` 的提示词生成要求 `prompt` 必填；提供 `--lyrics` 或 `--melody` 时走歌词生成歌曲接口，`prompt` 可空且最长 1024 字符。
- `--lyrics` 或 `--lyrics-file` 提供歌词；`ace` 与 `mureka` 均支持。`mureka` 只提供歌词时调用歌词生成歌曲接口；`--melody` 需要同时提供歌词。
- `--melody` 上传旋律音频（mp3/m4a，5–60 秒）或 MIDI（官方建议 MIDI）并生成整首歌，仅 `mureka` 支持（最大 10 MB）。该模式不支持 `--styles`，不能与 `--duration` 同时使用，`mureka-o2` 不支持旋律输入。
- `--styles` 为逗号分隔的风格；`ace` 接受任意文本，`mureka` 仅接受 `pop`、`rock`、`jazz`、`r&b`、`edm`、`ambient`、`folk`、`latin`、`k-pop`、`j-pop`、`house`、`gospel`、`lo-fi`，且不能与 `--lyrics` 或 `--melody` 同时使用。
- `--model`：生成模型；`ace` 默认 `ace-music-v1-flash`，可选 `ace-step-1.5`、`yue2`、`ace-step-1.0`；`mureka` 默认 `auto`，可选 `mureka-7.6`、`mureka-o2`、`mureka-8`、`mureka-9`、`mureka-9.5`。`remix` 可选 `mureka-8`（10–350 秒，不支持纯人声、纯伴奏或纯音乐）与 `mureka-9.5`（10–480 秒）。
- `--n` 为生成数量（1–3）；`--duration` 为目标时长（秒），`ace` 按模型限制：`ace-music-v1-flash` 1–600、`ace-step-1.5` 10–600、`yue2` 1–360、`ace-step-1.0` 10–240；`mureka` 为 120–300 且仅 `mureka-9.5`。
- `--seed` 为随机种子，仅 `ace` 支持。
- `--format` 默认 `wav`，可选 `wav`、`flac`、`mp3`；`--timeout` 为等待完成的超时秒数（默认 900）。
- `--task-id` 续查已有任务并下载结果，不重新提交、不重复计费；`ace` 使用会话 ID，`mureka` 使用任务 ID。输出目录已有 `generation.json` 时自动识别引擎，否则默认 `ace`，Mureka 任务可显式指定 `--engine mureka`。
- 生成命令只负责生成和下载；如需分析下载的音频，使用 `stems`、`bpm`、`key`、`structure` 等命令单独处理。
- 引擎不支持的字段直接报错，不静默忽略。

`remix` 先上传音频（mp3/m4a）到 Mureka，再按 `--prompt`（必填，最长 1024 字符）与可选 `--lyrics` 生成 Remix 结果；同样支持 `--model`、`--n`、`--format`、`--output`、`--timeout`、`--json`。返回的 `task_id` 可通过 `generate --task-id` 续查。

`ace` 引擎在本机完成生成，不上传提示词；`mureka` 引擎将提示词与参数发送至 Mureka 并按生成数量计费；使用 `--melody` 或 `remix` 时还会把旋律文件或源音频上传至 Mureka。

各命令参数见 `refm <command> --help`。

## 工作原理

```text
音频 → 分轨 → BPM / 拍点 → 段落结构 → 段落切分 → MIDI 转谱 → 和弦量化
```

REFM 仅分析用户指定的文件，不维护歌曲库。每首歌曲的产物集中存放于单一项目目录，默认在当前目录下以歌曲文件名创建；工具自动写入 `project.json` 并复制原曲。

```text
<当前目录>/<歌曲名>/
  project.json
  <原曲文件>
  analysis/
  stems/
  sections/
  midi/
```

`--workspace DIR` 可指定项目目录；`REFM_WORKSPACE` 用于设置父目录。

## 命令

| 命令 | 作用 |
|---|---|
| `stems` | 四轨分离：drums / vocals / other / bass；`--engine` 可选 demucs 或 pymss |
| `bpm` | BPM 和拍点 |
| `key` | 调性 |
| `structure` | 段落结构：intro / verse / chorus / bridge / outro |
| `split` | 按段落标签或时间区间切出音频 |
| `midi` | 音频转 MIDI |
| `chords` | MIDI 量化为和弦长音 |
| `generate` | 调用 ACE Music 或 Mureka 生成歌曲并下载；支持续查、旋律/MIDI 生歌与自动分析 |
| `remix` | 调用 Mureka 对已有音频执行 Remix |
| `setup` | 安装 ACE Music 本地生成环境（目前支持 Windows 的 `setup ace`） |

## MCP

服务入口为 `python -m refm.server`，提供 `bpm`、`key`、`stems`、`midi`、`chords`、`structure`、`split`、`generate`、`remix` 九个工具。

### Claude Code

复制 `.mcp.json.example` 为 `.mcp.json`，将 `<REPO>` 替换为仓库绝对路径。Windows 使用 `.venv/Scripts/python.exe`，Linux 和 macOS 使用 `.venv/bin/python`。

```json
{
  "mcpServers": {
    "refm": {
      "command": "<REPO>/.venv/Scripts/python.exe",
      "args": ["-m", "refm.server"],
      "env": {
        "PYTHONPATH": "<REPO>/src",
        "PYTHONDONTWRITEBYTECODE": "1"
      }
    }
  }
}
```

### DSH

在 `~/.dsh/profiles/<profile>/cordis.patch.yml` 中注册同一 stdio 服务：

```yaml
- insert:
    - id: mcp-refm
      name: "@deepseek-ai/dsh-mcp-client"
      config:
        serverName: refm
        transport: stdio
        command: "<REPO>/.venv/Scripts/python.exe"
        args: ["-m", "refm.server"]
        env:
          PYTHONPATH: "<REPO>/src"
          PYTHONDONTWRITEBYTECODE: "1"
        toolCallTimeoutMs: 1800000
```

分轨和转谱可能超过默认 60 秒，建议保留 `toolCallTimeoutMs`。

仓库同时提供 agent skill：[`.agents/skills/refm/SKILL.md`](.agents/skills/refm/SKILL.md)。

## 模型与许可

REFM 代码采用 MIT License。模型权重不由本项目分发。

| 组件 | 许可 | 用途 |
|---|---|---|
| Basic Pitch | Apache-2.0 | MIDI 转谱（默认） |
| Demucs | 代码 MIT，权重不在 MIT 范围 | 分轨（默认） |
| pymss | 代码 MIT，权重许可未声明 | 分轨（可选引擎） |
| MuScriptor | 代码 MIT，权重 CC BY-NC 4.0 | MIDI 转谱（可选） |
| S-KEY | 代码 MIT，权重仅限非商业研究 | 调性 |
| Beat This | 代码 MIT，权重未单独声明 | MuScriptor 传递依赖 |

商用场景请使用 Basic Pitch，并避免使用 S-KEY 调性（仅限非商业研究）与 MuScriptor 转谱（CC BY-NC 4.0）；分轨权重的许可需自行确认。

pymss 清单内部分模型基于 MUSDB18 等受限数据训练，通常仅限非商业用途。完整声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 和 [DISCLAIMER.md](DISCLAIMER.md)。

`generate` 的 `ace` 引擎连接本机 ACE Music 服务，ACE Music V1 Flash 为独立程序，受其社区许可约束，REFM 不分发；`mureka` 引擎与 `remix` 调用 Mureka 云端 API，不随 REFM 分发模型权重，使用须遵守 Mureka 的服务条款与计费规则。

## FAQ

<details>
<summary><strong>是否需要 GPU？</strong></summary>

不需要。未检测到 GPU 时自动使用 CPU，但分轨与转谱会明显变慢。

</details>

<details>
<summary><strong>音频是否会上传？</strong></summary>

不会。分析全程在本机完成；模型权重由对应工具从官方地址下载，下载内容不包含音频。`generate` 默认使用本机 ACE Music 服务，不联网；仅 `--engine mureka` 会把提示词与生成参数发送至 Mureka API，其中 `--melody` 会上传旋律文件，`remix` 会上传源音频。

</details>

<details>
<summary><strong>如何获取 MuScriptor 权重？</strong></summary>

权重采用 CC BY-NC 4.0，仅限非商业用途。使用前需在 Hugging Face 接受许可并登录，或将本地 `.safetensors` 路径传给 `--model`。

</details>

<details>
<summary><strong>为什么和弦会被合并？</strong></summary>

量化算法仍处于改进阶段，可能合并相邻的相近和弦，或将过渡段压缩为长音块。当前版本的结果应视为和弦草图，而非精确转谱。

</details>

## 已知限制

- BPM 可能被识别为半速或倍速。
- 段落标签由算法推断。
- `other` 轨可能缺少人声与贝斯，导致和弦根音不完整。
- `chords` 仅输出 MIDI，不提供和弦命名。

## 免责声明

REFM 仅用于分析用户有权处理的音频。分析结果属于推断，不保证准确、完整或适用于特定目的。详见 [DISCLAIMER.md](DISCLAIMER.md)。

## 贡献

欢迎通过 GitHub Issues 报告问题或提交 Pull Request。提交前请确保改动范围聚焦且可复现。

## 许可

[MIT License](LICENSE)。第三方组件见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
