<div align="center">

# REFM

### Reverse Engineering For Music

**Local single-song music analysis and transcription tool**

[![Python](https://img.shields.io/badge/python-3.11-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-f4c430?style=flat-square)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-9_tools-5c4ee5?style=flat-square)](#mcp)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey?style=flat-square)](#requirements)

</div>

[中文](README.md) | [English](README.en.md)

---

REFM is a local, single-song music reverse-engineering tool. It separates audio into stems, analyzes BPM, beats, and song structure, splits audio by section, and performs MIDI transcription and chord quantization on selected sections. All analysis runs on the local machine. Both a command-line interface and an MCP interface are provided. Songs can optionally be generated through a local ACE Music service or the Mureka API, and generated audio can be used directly as analysis input.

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

### Song Generation

`generate` provides a unified generation interface with `--engine` selecting the engine; `remix` uses Mureka to remix existing audio. Audio is downloaded to `<output>/<task_id>/song_<n>.<ext>`, and `generation.json` is written alongside it.

| Engine | Description | Models |
|---|---|---|
| `ace` (default) | Connects to a local ACE Music service (HTTP API, `http://127.0.0.1:23765`) | `ace-music-v1-flash` (default), `ace-step-1.5`, `yue2`, `ace-step-1.0` |
| `mureka` | Calls the [Mureka API](https://platform.mureka.cn/docs/api/operations/post-v1-song-easy-generate.html) | `auto`, `mureka-7.6`, `mureka-o2`, `mureka-8`, `mureka-9`, `mureka-9.5` |

ACE Music is a standalone program and must be installed separately. On Windows, run `refm setup ace` to install it automatically: the command downloads the official `acemusic-windows-amd64.zip`, verifies its SHA-256, installs `acemusic.exe` to `%USERPROFILE%\.local\bin` (configurable via the `ACEMUSIC_INSTALL_DIR` environment variable), and then runs `acemusic setup` and `acemusic download` to prepare the Python environment and model weights (requires approximately 13 GB of free disk space and a network connection; `--yes` skips confirmation and `--json` outputs the result). On other platforms, install ACE Music according to the official ACE Music documentation.

When the `ace` engine is invoked, REFM probes ports `127.0.0.1:23765–23784`: an already running service is reused directly; if no service is running, REFM automatically executes `acemusic service start` and stops the service it started when the operation completes (an already running service is left running). If `acemusic` is not on PATH or in the desktop installation directory, `ACEMUSIC_BIN` can specify the executable path. `ACEMUSIC_URL` specifies the address of an already running ACE Music service; when set, REFM does not automatically start or stop the service and does not automatically install models; the service and models must be prepared in advance by the user. The `mureka` engine requires the `MUREKA_API_KEY` environment variable; `MUREKA_BASE_URL` can override the default `https://api.mureka.cn`.

When switching models, `ace` switches via the ACE Music settings API and waits for the service to restart; if the target model is not installed, it automatically invokes `acemusic setup`/`download` to download and install it (which may require several GB of disk space and network access); if the service fails to start and the target model is missing, REFM will attempt to install the model and retry startup. A service whose model is specified via command-line arguments cannot be switched through the API. If `--model` is not specified, `ace-music-v1-flash` is used. `refm generate --list-models` reads the current model and installation status from the ACE Music service (also automatically starting and stopping the service when it is not running); `--engine mureka --list-models` lists the models supported by Mureka.

```bash
# Local ACE Music (default engine)
refm generate "sunset synthwave, female vocal" --styles edm --n 1 --output ./generated

# Mureka cloud
export MUREKA_API_KEY=...
refm generate "sunset synthwave, female vocal" --engine mureka --model mureka-9 --styles pop,edm --output ./generated

# Show the current ACE Music model and installed models
refm generate --list-models

# Generate a full song from a melody or MIDI (Mureka, lyrics required)
refm generate --engine mureka --melody melody.mid --lyrics-file lyrics.txt --output ./generated

# Resume an existing task and download the result without resubmitting
refm generate --task-id <task_id> --output ./generated

# Remix existing audio (Mureka)
refm remix song.mp3 --prompt "jazz piano version" --model mureka-9.5 --output ./generated

# First-time ACE Music installation on Windows (official CLI, Python environment, and model weights)
refm setup ace
```

- `prompt` is the generation prompt, up to 2000 characters; `ace` uses it directly as the caption and prepends `styles` to the caption, comma-separated. Prompt-only generation on `mureka` requires `prompt`; when `--lyrics` or `--melody` is provided, the lyric-based song generation endpoint is used and `prompt` is optional (up to 1024 characters).
- `--lyrics` or `--lyrics-file` supplies lyrics, supported by both `ace` and `mureka`. Supplying lyrics alone on `mureka` uses lyric-based song generation; `--melody` requires lyrics as well.
- `--melody` uploads a melody audio file (mp3/m4a, 5–60 seconds) or MIDI (MIDI is recommended by Mureka) and generates a full song; `mureka` only (up to 10 MB). It cannot be combined with `--styles` or `--duration`, and `mureka-o2` does not support melody input.
- `--styles` is a comma-separated style list; `ace` accepts any text, while `mureka` accepts only `pop`, `rock`, `jazz`, `r&b`, `edm`, `ambient`, `folk`, `latin`, `k-pop`, `j-pop`, `house`, `gospel`, and `lo-fi`, and it cannot be combined with `--lyrics` or `--melody`.
- `--model` selects the generation model: `ace` defaults to `ace-music-v1-flash` and also accepts `ace-step-1.5`, `yue2`, and `ace-step-1.0`; `mureka` defaults to `auto` and also accepts `mureka-7.6`, `mureka-o2`, `mureka-8`, `mureka-9`, and `mureka-9.5`. `remix` accepts `mureka-8` (10–350 seconds, no vocals-only, instrumental-only, or pure-music input) and `mureka-9.5` (10–480 seconds).
- `--n` is the number of songs (1–3); `--duration` is the target length in seconds. For `ace` the range depends on the model: `ace-music-v1-flash` 1–600, `ace-step-1.5` 10–600, `yue2` 1–360, `ace-step-1.0` 10–240; for `mureka` it is 120–300 and requires `mureka-9.5`.
- `--seed` is the random seed, supported only by `ace`.
- `--format` defaults to `wav` and accepts `wav`, `flac`, or `mp3`; `--timeout` sets the completion timeout in seconds (default 900).
- `--task-id` resumes an existing task and downloads its result without resubmitting or charging again; use an ACE session ID for `ace` or a Mureka task ID for `mureka`. If the output directory already contains `generation.json`, the engine is detected from it; otherwise `ace` is the default, so pass `--engine mureka` for Mureka tasks.
- Generation commands only generate and download audio; analyze downloaded audio separately with `stems`, `bpm`, `key`, and `structure`.
- Fields an engine does not support fail with an error instead of being ignored.

`remix` first uploads the audio (mp3/m4a) to Mureka, then remixes it using the required `--prompt` (up to 1024 characters) and optional `--lyrics`; it also supports `--model`, `--n`, `--format`, `--output`, `--timeout`, and `--json`. The returned `task_id` can be resumed with `generate --task-id`.

The `ace` engine generates locally without uploading prompts; the `mureka` engine sends prompts and parameters to Mureka and is billed per generated song; `--melody` and `remix` also upload the melody file or source audio to Mureka.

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
| `generate` | Generate and download songs through ACE Music or Mureka; supports resume and melody/MIDI-to-song |
| `remix` | Remix existing audio through Mureka |
| `setup` | Install the ACE Music local generation environment (`setup ace` is currently supported only on Windows) |

## MCP

The server entry point is `python -m refm.server`, providing nine tools: `bpm`, `key`, `stems`, `midi`, `chords`, `structure`, `split`, `generate`, and `remix`.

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

The `ace` engine of `generate` connects to a local ACE Music service; ACE Music is a standalone program subject to its community license, and REFM does not distribute it. The `mureka` engine and `remix` call the hosted Mureka API; REFM does not distribute its model weights, and use is subject to Mureka's terms of service and billing rules.

## FAQ

<details>
<summary><strong>Is a GPU required?</strong></summary>

No. CPU is used when no GPU is detected, but stem separation and transcription will be significantly slower.

</details>

<details>
<summary><strong>Is my audio uploaded?</strong></summary>

No. All analysis runs locally; model weights are downloaded from official sources by the respective tools, and the downloads do not include audio. `generate` uses the local ACE Music service by default and does not access the network; only `--engine mureka` sends prompts and generation parameters to the Mureka API, and `--melody` uploads the melody file while `remix` uploads the source audio.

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
