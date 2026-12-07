# Third-Party Notices

[中文](THIRD_PARTY_NOTICES.md) | [English](THIRD_PARTY_NOTICES.en.md)

REFM's own code is licensed under the [MIT License](LICENSE). The following third-party components retain their respective licenses, copyright notices, and terms of use.

By installing any optional dependency, you acknowledge that you have read and accepted the license terms of that dependency and its bundled components. Some weights also require separate acceptance on their hosting platform, such as MuScriptor.

REFM does not host or distribute any model weights. Each weight is obtained as follows:

- Basic Pitch: weights are provided with the `basic-pitch` package.
- S-KEY: weights are provided with the S-KEY package; when the optional `skey` dependency is installed, the package manager obtains them from the upstream S-KEY repository.
- Demucs, MuScriptor, and Beat This: weights are downloaded by the respective tools from their official sources on first use.

## S-KEY

- Code license: MIT License (https://github.com/deezer/skey)
- Weight license: `skey.pt` is restricted to non-commercial research use and is not covered by the MIT License
- Weight source: included in the S-KEY package; when REFM's optional `skey` dependency is installed, the package manager obtains it from the upstream repository
- REFM does not separately distribute this weight; installing or using the optional `skey` dependency is deemed acceptance of its license terms

## Basic Pitch

- Code license: Apache License 2.0 (https://github.com/spotify/basic-pitch)
- Weight license: Apache License 2.0
- Weight source: provided with the `basic-pitch` package
- REFM does not separately distribute the model; REFM uses its ONNX model for local MIDI transcription

## Demucs

- Code license: MIT License (https://github.com/adefossez/demucs)
- Weight license: not separately stated; the MIT code license does not necessarily cover the model weights
- Training data: MUSDB contains research-only data; the 6-source model `htdemucs_6s` was trained on internal Meta data and may be subject to CC BY-NC
- Weight source: downloaded by Demucs from the upstream address on first use
- REFM does not distribute the weights; users download them and assume the licensing risk

## MuScriptor

- Code license: MIT License (https://github.com/muscriptor/muscriptor)
- Weight license: CC BY-NC 4.0, non-commercial use only
- Weight source: downloaded by `muscriptor` via Hugging Face on first use; the repository is gated and requires sign-in and license acceptance
- REFM does not distribute the weights; installing the optional `muscriptor` dependency is deemed acceptance of its license terms

## Beat This

- Code license: MIT License (https://github.com/CPJKU/beat_this)
- Weight license: not separately declared; used under the project's MIT license
- Training data: some material is copyrighted or subject to restrictive CC licenses; users must assess this independently
- Weight source: downloaded by `beat_this` from its official cloud storage on first use
- Note: Beat This is a transitive dependency of MuScriptor, used for beat detection
- REFM does not distribute the weights

## Runtime Dependencies

REFM is distributed as source code and does not include third-party binaries. When installed with `uv sync`, the package manager fetches the following dependencies from PyPI; each is governed by its upstream license. REFM does not modify or statically link them.

| Component | License | Notes |
|---|---|---|
| PyAV | BSD-3-Clause | Python bindings; PyPI binary wheels bundle FFmpeg libraries |
| FFmpeg | LGPL-2.1-or-later (some builds may enable GPL components) | Provided by PyAV wheels; used for audio decoding |
| soundfile | BSD-3-Clause | Python bindings; PyPI binary wheels bundle libsndfile |
| libsndfile | LGPL-2.1-or-later | Provided by soundfile wheels; used for WAV I/O |
| soxr | LGPL-2.1-or-later | Resampling backend for librosa |
| lameenc | LGPL-3.0-or-later | MP3 encoding dependency of Demucs; REFM does not output MP3 |
| tqdm | MPL-2.0 AND MIT | Progress bars; source unmodified |

Other direct and transitive dependencies (Basic Pitch, Demucs, librosa, the MCP SDK, NumPy, ONNX Runtime, pretty_midi, and others) are licensed under Apache-2.0, MIT, BSD, or ISC; license files are distributed with the respective packages.

If you redistribute an environment containing the above binary components (for example, a container image or a packaged application), retain their licenses and copyright notices, and comply with the LGPL requirements for replacing dynamically linked libraries.
