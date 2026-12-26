# Disclaimer

[中文](DISCLAIMER.md) | [English](DISCLAIMER.en.md)

## Lawful Use

REFM is intended solely for local analysis of audio that you have the right to process, and for generating songs through a third-party API. You are responsible for obtaining any necessary authorization for audio, samples, recordings, and other materials, and for complying with applicable copyright, contractual, and local laws.

REFM does not support or assist in circumventing DRM, license checks, or other technical protection measures, and must not be used for unauthorized reproduction or distribution of copyrighted works.

## User Responsibility

You are responsible for how you use REFM, the inputs and outputs, and any consequences arising from them. Stems, MIDI, key, BPM, and other results are inferences and are not guaranteed to be accurate, complete, or fit for any particular purpose.

Analysis results do not grant you any additional rights to the original audio, stems, MIDI, or other generated content. Before publishing or using results commercially, verify the authorization for the source material and outputs yourself.

## Third-Party Tools and Licenses

Third-party components retain their respective licenses, copyright notices, and terms of use; see [THIRD_PARTY_NOTICES.en.md](THIRD_PARTY_NOTICES.en.md).

By installing any optional dependency, you acknowledge that you have read and accepted the license terms of that dependency and its bundled components. Some weights also require separate acceptance on their hosting platform, such as MuScriptor.

REFM does not host or distribute any model weights; how each weight is obtained is subject to the third party's own statement. The main components are:

- **S-KEY**: code is MIT-licensed; the `skey.pt` weights are restricted to non-commercial research use. The weights are provided with the S-KEY package, obtained by the package manager from the upstream repository when the optional `skey` dependency is installed; REFM does not separately distribute them.
- **Demucs**: code is MIT-licensed; the weights are not covered by MIT and the author gives no further statement, so assess it yourself; weights are downloaded by Demucs on first use; REFM does not distribute them.
- **pymss**: code is MIT-licensed; no weights are included; some catalog models are trained on MUSDB18 or other restricted data, typically non-commercial; a model identical to the Demucs default weights reuses the local copy, and other models are downloaded by pymss on first use; REFM does not distribute the weights.
- **Basic Pitch**: code and model weights are Apache-2.0; weights are provided with the `basic-pitch` package; REFM does not separately distribute them.
- **MuScriptor**: code is MIT-licensed; weights are CC BY-NC 4.0, non-commercial use only, require license acceptance on Hugging Face, and are downloaded by MuScriptor; REFM does not distribute them.
- **Beat This**: code is MIT-licensed; weights are not separately declared and are used under the project's MIT license; training data includes copyrighted or restrictively licensed material; weights are downloaded by Beat This; REFM does not distribute them. Beat This is a transitive dependency of MuScriptor, used for beat detection.

The default `ace` engine of `generate` connects to a local ACE Music service; ACE Music V1 Flash is a separate program installed by the user and subject to its community license, and is not distributed by REFM. The `mureka` engine and `remix` create songs through the Mureka API, and melody-based generation or remix uploads the melody file or source audio to Mureka; no model weights are distributed with REFM for this feature. Use of the service is subject to Mureka's terms of service, billing rules, and content policies, and rights and responsibilities for generated content are determined between you and Mureka.

## Disclaimer and Limitation of Liability

REFM is provided “as is”, without any express or implied warranties, including warranties of merchantability, fitness for a particular purpose, and non-infringement. To the extent permitted by applicable law, the authors and copyright holders are not liable for any claims, damages, or other liability arising from the use of or inability to use REFM.

These disclaimers and limitations are subject to the [MIT License](LICENSE). This document does not modify the MIT License or alter the terms of any third-party license.
