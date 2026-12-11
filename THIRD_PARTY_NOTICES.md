# 第三方声明

[中文](THIRD_PARTY_NOTICES.md) | [English](THIRD_PARTY_NOTICES.en.md)

REFM 自身代码采用 [MIT License](LICENSE)。下列第三方组件保留其各自的许可证、版权声明和使用条件。

安装任何可选依赖，即视为您已阅读并接受该依赖及其随附组件的许可条款。部分权重还需在托管平台单独接受许可，例如 MuScriptor。

REFM 不托管、不分发任何模型权重。各权重的获取方式如下：

- Basic Pitch：权重随 `basic-pitch` 包提供。
- S-KEY：权重随 S-KEY 包提供；安装 `skey` 可选依赖时，由包管理器从 S-KEY 上游仓库获取。
- Demucs、MuScriptor、Beat This：权重由各自工具在首次运行时从其官方地址下载。
- pymss：仅含代码与模型清单，不含权重；权重由 pymss 首次运行时从 ModelScope 或 Hugging Face 下载。

## S-KEY

- 代码许可：MIT License（https://github.com/deezer/skey）
- 权重许可：`skey.pt` 仅限非商业研究用途，不适用 MIT License
- 权重获取：包含在 S-KEY 包内；安装 REFM 的 `skey` 可选依赖时，由包管理器从上游仓库获取
- REFM 不单独分发该权重；安装或使用 `skey` 可选依赖，视为您接受其许可条款

## Basic Pitch

- 代码许可：Apache License 2.0（https://github.com/spotify/basic-pitch）
- 权重许可：Apache License 2.0
- 权重获取：随 `basic-pitch` 包提供
- REFM 不单独分发模型；REFM 使用其 ONNX 模型进行本地 MIDI 转谱

## Demucs

- 代码许可：MIT License（https://github.com/adefossez/demucs）
- 权重许可：不在 MIT 范围内，作者未说明适用范围，使用者自行评估
- 训练数据：MUSDB18 仅限教育与非商业用途；另含 Mixing Secrets 等其他受限素材
- 权重获取：由 Demucs 在首次运行时从上游地址下载
- REFM 不分发权重

## pymss

- 代码许可：MIT License（https://github.com/pymss-project/pymss）
- 权重：不含，首次运行时由 pymss 从 ModelScope 或 Hugging Face 下载
- 与 Demucs 默认权重相同的模型：复用本地文件，不经 pymss 下载，来源为 Demucs 官方发布
- 权重许可：由各托管页面和原始作者决定，pymss 未声明，通常仅限非商业用途
- 训练数据：多为 MUSDB18 等受限数据
- REFM 仅调用 pymss，不分发权重，不对许可作担保

## MuScriptor

- 代码许可：MIT License（https://github.com/muscriptor/muscriptor）
- 权重许可：CC BY-NC 4.0，仅限非商业用途
- 权重获取：由 `muscriptor` 在首次运行时通过 Hugging Face 下载；仓库为 gated，需登录并接受许可
- REFM 不分发权重；安装 `muscriptor` 可选依赖，视为您接受其许可条款

## Beat This

- 代码许可：MIT License（https://github.com/CPJKU/beat_this）
- 权重许可：未单独声明；按项目 MIT 许可使用
- 训练数据：部分素材受版权保护或限制性 CC 许可，使用者需自行评估
- 权重获取：由 `beat_this` 在首次运行时从其官方云盘下载
- 说明：Beat This 是 MuScriptor 的传递依赖，用于节拍检测
- REFM 不分发权重

## 运行时依赖

REFM 以源码形式发布，不包含第三方二进制文件。通过 `uv sync` 安装时，包管理器会从 PyPI 获取以下依赖；它们分别适用上游许可证，REFM 不对其进行修改或静态链接。

| 组件 | 许可证 | 说明 |
|---|---|---|
| PyAV | BSD-3-Clause | Python 绑定；PyPI 二进制 wheel 内含 FFmpeg 库 |
| FFmpeg | LGPL-2.1-or-later（部分构建可能启用 GPL 组件） | 由 PyAV wheel 提供，用于音频解码 |
| soundfile | BSD-3-Clause | Python 绑定；PyPI 二进制 wheel 内含 libsndfile |
| libsndfile | LGPL-2.1-or-later | 由 soundfile wheel 提供，用于 WAV 读写 |
| soxr | LGPL-2.1-or-later | librosa 的重采样后端 |
| lameenc | LGPL-3.0-or-later | Demucs 的 MP3 编码依赖；REFM 不输出 MP3 |
| tqdm | MPL-2.0 AND MIT | 进度条；未修改源代码 |

其余直接及传递依赖（Basic Pitch、Demucs、librosa、MCP SDK、NumPy、ONNX Runtime、pretty_midi 等）采用 Apache-2.0、MIT、BSD 或 ISC 许可，许可证文件随对应包分发。

若重新分发包含上述二进制组件的环境（例如容器镜像或打包后的应用），请保留其许可证与版权声明，并遵守 LGPL 对动态链接库替换的要求。
