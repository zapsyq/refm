<div align="center">

# REFM

### Reverse Engineering For Music

**Local single-song music analysis and transcription tool**

[![Python](https://img.shields.io/badge/python-3.11-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-f4c430?style=flat-square)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-7_tools-5c4ee5?style=flat-square)](#mcp)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey?style=flat-square)](#requirements)

</div>

[中文](README.md) | [English](README.en.md)

---

REFM is a local, single-song music reverse-engineering tool. It separates audio into stems, analyzes BPM, beats, and song structure, splits audio by section, and performs MIDI transcription and chord quantization on selected sections. All analysis runs on the local machine. Both a command-line interface and an MCP interface are provided.

> [!NOTE]
> The project is in an early stage (0.1.x); commands and outputs may change.

## Quick Start

### Requirements

- Python 3.11
- [uv](https://docs.astral.sh/uv/)
- Windows, Linux, or Apple Silicon macOS
- GPU optional; CPU is used when no GPU is detected

### Installation

```bash
git clone <repo>
cd refm
uv sync
```

Optional components:

```bash
uv sync --extra muscriptor   # MuScriptor transcription
uv sync --extra skey         # key detection
```

Activate the virtual environment:

```bash
# Windows
.venv\Scripts\activate

# Linux / macOS
source .venv/bin/activate
```

> [!IMPORTANT]
> `uv.lock` resolves and installs the CPU build of PyTorch. To enable GPU inference, reinstall the matching CUDA build after running `uv sync`:
>
> ```bash
> uv pip install torch torchaudio --torch-backend=auto
> ```
>
> `--torch-backend=auto` selects a compatible PyTorch index based on the installed CUDA driver; a specific backend can be requested explicitly, e.g. `--torch-backend=cu128`. This option is available only in `uv pip`. See the [uv PyTorch integration guide](https://docs.astral.sh/uv/guides/integration/pytorch/#automatic-backend-selection).

### Full Analysis Example

```bash
refm stems song.mp3
refm bpm song.mp3 --stem drums
refm structure song.mp3
refm split song.mp3 --label chorus --stem other
refm midi "./song/sections/chorus/other/chorus_1.wav" --engine muscriptor --model medium --bpm 136
refm chords "./song/midi/chorus_1.mid"
```

`structure` depends on the saved BPM result and all four stems. Sections are written as 24-bit WAV, preserving the original sample rate and channels; `chords` outputs MIDI.

Stem separation uses Demucs by default. Install the optional dependency to switch engines:

```bash
uv sync --extra pymss          # or pip install "refm[pymss]"

refm stems song.mp3 --engine pymss --model bs_roformer_4stems_ft
refm stems song.mp3 --engine pymss --model HTDemucs4
```

pymss ships no weights and requires `--model`. A model identical to the default Demucs weights reuses the local copy without downloading again; other models are downloaded by pymss from ModelScope or Hugging Face on first use, and `REFM_MODEL_DIR` overrides the model cache directory.

A model must produce the four stems (vocals, drums, bass, other) or the run fails. Extra stems (for example guitar or piano) are saved and not analyzed. The engine and model used are written to `analysis/stems.json`.

Run `refm <command> --help` for the parameters of each command.

## How It Works

```text
Audio → Stems → BPM / Beats → Structure → Section split → MIDI transcription → Chord quantization
```

REFM analyzes only the files specified by the user and does not maintain a song library. All artifacts for a song are kept in a single project directory, created by default under the current directory using the song file name; the tool automatically writes `project.json` and copies the source audio.

```text
<current directory>/<song name>/
  project.json
  <source audio>
  analysis/
  stems/
  sections/
  midi/
```

`--workspace DIR` specifies the project directory; `REFM_WORKSPACE` sets the parent directory.

## Commands

| Command | Purpose |
|---|---|
| `stems` | Four-stem separation: drums / vocals / other / bass; `--engine` selects demucs or pymss |
| `bpm` | BPM and beats |
| `key` | Key detection |
| `structure` | Song structure: intro / verse / chorus / bridge / outro |
| `split` | Split audio by section label or time range |
| `midi` | Audio-to-MIDI transcription |
| `chords` | Quantize MIDI into sustained chords |

## MCP

The server entry point is `python -m refm.server`, providing seven tools: `bpm`, `key`, `stems`, `midi`, `chords`, `structure`, and `split`.

### Claude Code

Copy `.mcp.json.example` to `.mcp.json` and replace `<REPO>` with the absolute path to the repository. On Windows use `.venv/Scripts/python.exe`; on Linux and macOS use `.venv/bin/python`.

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

Register the same stdio server in `~/.dsh/profiles/<profile>/cordis.patch.yml`:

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

Stem separation and transcription may exceed the default 60-second timeout; keeping `toolCallTimeoutMs` is recommended.

An agent skill is also included: [`.agents/skills/refm/SKILL.md`](.agents/skills/refm/SKILL.md).

## Models and Licenses

REFM's own code is licensed under the MIT License. Model weights are not distributed by this project.

| Component | License | Purpose |
|---|---|---|
| Basic Pitch | Apache-2.0 | MIDI transcription (default) |
| Demucs | Code MIT; weights not covered by MIT | Stem separation (default) |
| pymss | Code MIT; weights not declared | Stem separation (optional engine) |
| MuScriptor | Code MIT; weights CC BY-NC 4.0 | MIDI transcription (optional) |
| S-KEY | Code MIT; weights non-commercial research only | Key detection |
| Beat This | Code MIT; weights not separately declared | Transitive dependency of MuScriptor |

For commercial use, use Basic Pitch and avoid S-KEY key detection (non-commercial research only) and MuScriptor transcription (CC BY-NC 4.0); verify the license for stem-separation weights yourself.

Some pymss catalog models are trained on MUSDB18 or other restricted data and are typically non-commercial. See [THIRD_PARTY_NOTICES.en.md](THIRD_PARTY_NOTICES.en.md) and [DISCLAIMER.en.md](DISCLAIMER.en.md) for the full statements.

## FAQ

<details>
<summary><strong>Is a GPU required?</strong></summary>

No. CPU is used when no GPU is detected, but stem separation and transcription will be significantly slower.

</details>

<details>
<summary><strong>Is my audio uploaded?</strong></summary>

No. All analysis runs locally; model weights are downloaded from official sources by the respective tools, and the downloads do not include audio.

</details>

<details>
<summary><strong>How do I obtain MuScriptor weights?</strong></summary>

The weights are licensed under CC BY-NC 4.0 and are for non-commercial use only. Before use, accept the license and sign in on Hugging Face, or pass the path to a local `.safetensors` file to `--model`.

</details>

<details>
<summary><strong>Why are chords merged?</strong></summary>

The quantization algorithm is still being improved; it may merge adjacent similar chords or compress transitional passages into long blocks. Results from the current version should be treated as chord sketches rather than precise transcriptions.

</details>

## Known Limitations

- BPM may be detected at half or double speed.
- Section labels are inferred by the algorithm.
- The `other` stem may lack vocals and bass, resulting in incomplete chord roots.
- `chords` outputs MIDI only and does not provide chord names.

## Disclaimer

REFM is intended only for analyzing audio that the user has the right to process. Results are inferences and are not guaranteed to be accurate, complete, or fit for any particular purpose. See [DISCLAIMER.en.md](DISCLAIMER.en.md).

## Contributing

Issues and pull requests are welcome via GitHub. Please keep changes focused and reproducible.

## License

[MIT License](LICENSE). See [THIRD_PARTY_NOTICES.en.md](THIRD_PARTY_NOTICES.en.md) for third-party components.
