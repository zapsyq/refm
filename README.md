<div align="center">

# REFM

### Reverse Engineering For Music

**把一首歌拆开，看它怎么编的。**

[![Python](https://img.shields.io/badge/python-3.11-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-f4c430?style=flat-square)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-7_tools-5c4ee5?style=flat-square)](#mcp)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey?style=flat-square)](#环境要求)

</div>

---

REFM 是一个本地运行的单曲音乐逆向分析工具。它把音频分离为分轨，分析 BPM、拍点和段落结构，按段落切出音频，并对指定段落执行 MIDI 转谱和和弦量化。所有分析在本机完成，提供命令行和 MCP 两种接口。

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
> `uv.lock` 按 PyPI 的 torch 解析。若已安装 CUDA 版 torch，请使用 `uv sync --no-install-package torch`，避免被替换为 CPU 版。CUDA 版安装命令以 [PyTorch 官网](https://pytorch.org/get-started/locally/) 为准。

### 分析一首歌

```bash
refm stems song.mp3
refm bpm song.mp3 --stem drums
refm structure song.mp3
refm split song.mp3 --label chorus --stem other
refm midi "<workspace>/sections/.../chorus.wav" --engine muscriptor --model medium --bpm 136
refm chords "<workspace>/midi/.../chorus.mid"
```

`structure` 依赖已保存的 BPM 结果和四条分轨。切分输出 WAV 24-bit，保留原始采样率和声道；`chords` 输出 MIDI。

各命令参数见 `refm <command> --help`。

## 工作原理

```text
音频 → 分轨 → BPM / 拍点 → 段落结构 → 段落切分 → MIDI 转谱 → 和弦量化
```

REFM 只分析用户指定的文件，不维护歌曲库。分轨、分析结果、切分音频和 MIDI 都写入工作区，默认位于系统用户数据目录。

| 系统 | 工作区 |
|---|---|
| Windows | `%LOCALAPPDATA%\refm` |
| macOS | `~/Library/Application Support/refm` |
| Linux | `~/.local/share/refm` |

可用 `--workspace DIR` 或环境变量 `REFM_WORKSPACE` 覆盖。

## 命令

| 命令 | 作用 |
|---|---|
| `stems` | 四轨分离：drums / vocals / other / bass |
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
| Demucs | 代码 MIT，权重许可未明确 | 分轨 |
| MuScriptor | 代码 MIT，权重 CC BY-NC 4.0 | MIDI 转谱（可选） |
| S-KEY | 代码 MIT，权重仅限非商业研究 | 调性 |
| Beat This | MIT | MuScriptor 传递依赖 |

商用场景请使用 Basic Pitch。完整声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 和 [DISCLAIMER.md](DISCLAIMER.md)。

## FAQ

<details>
<summary><strong>需要 GPU 吗？</strong></summary>

不需要。没有检测到 GPU 时自动使用 CPU，但分轨和转谱会明显变慢。

</details>

<details>
<summary><strong>会上传我的音频吗？</strong></summary>

不会。分析在本机完成。模型权重由对应工具从官方地址下载，下载过程不包含音频。

</details>

<details>
<summary><strong>MuScriptor 权重怎么获取？</strong></summary>

权重为 CC BY-NC 4.0，仅限非商业用途。需要在 Hugging Face 接受许可并登录，或直接把本地 `.safetensors` 路径传给 `--model`。

</details>

<details>
<summary><strong>为什么 chords 会把和弦合并？</strong></summary>

量化算法仍在改进，可能把相邻的相近和弦合并，或把过渡段压成长块。当前版本应把结果当作和弦草图，而不是精确转谱。

</details>

## 已知限制

- BPM 可能被识别为半速或倍速。
- 段落标签为推断结果。
- `other` 轨可能缺少人声和贝斯，和弦根音可能不完整。
- `chords` 仅输出 MIDI，不提供和弦命名。

## 免责声明

REFM 仅用于分析你有权处理的音频。分析结果属于推断，不保证准确、完整或可用于特定目的。详见 [DISCLAIMER.md](DISCLAIMER.md)。

## 贡献

欢迎通过 GitHub Issues 报告问题或提交 Pull Request。提交前请确保改动聚焦、可复现。

## 许可

[MIT License](LICENSE)。第三方组件见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。