<div align="center">

# REFM

### Reverse Engineering For Music

**本地单曲音乐分析与转谱工具**

[![Python](https://img.shields.io/badge/python-3.11-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-f4c430?style=flat-square)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-7_tools-5c4ee5?style=flat-square)](#mcp)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey?style=flat-square)](#环境要求)

</div>

[中文](README.md) | [English](README.en.md)

---

REFM 是本地运行的单曲音乐逆向分析工具。它将音频分离为分轨，分析 BPM、拍点与段落结构，按段落切分音频，并对指定段落执行 MIDI 转谱与和弦量化。全部分析在本机完成，提供命令行与 MCP 两种接口。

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

## MCP

服务入口为 `python -m refm.server`，提供 `bpm`、`key`、`stems`、`midi`、`chords`、`structure`、`split` 七个工具。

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

## FAQ

<details>
<summary><strong>是否需要 GPU？</strong></summary>

不需要。未检测到 GPU 时自动使用 CPU，但分轨与转谱会明显变慢。

</details>

<details>
<summary><strong>音频是否会上传？</strong></summary>

不会。分析全程在本机完成；模型权重由对应工具从官方地址下载，下载内容不包含音频。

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
