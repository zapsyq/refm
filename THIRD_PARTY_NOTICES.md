# 第三方声明

REFM 自身代码采用 [MIT License](LICENSE)。下列第三方组件保留其各自的许可证、版权声明和使用条件。

安装任何可选依赖，即视为您已阅读并接受该依赖及其随附组件的许可条款。部分权重还需在托管平台单独接受许可，例如 MuScriptor。

REFM 不托管、不分发任何模型权重。各权重的获取方式如下：

- Basic Pitch：权重随 `basic-pitch` 包提供。
- S-KEY：权重随 S-KEY 包提供；安装 `skey` 可选依赖时，由包管理器从 S-KEY 上游仓库获取。
- Demucs、MuScriptor、Beat This：权重由各自工具在首次运行时从其官方地址下载。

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
- 权重许可：未明确说明；作者表示无法授予许可
- 训练数据：MUSDB 含仅限研究用途的数据；6 源模型 `htdemucs_6s` 训练于 Meta 内部数据，可能适用 CC BY-NC
- 权重获取：由 Demucs 在首次运行时从上游地址下载
- REFM 不分发权重；用户自行下载并承担许可风险

## MuScriptor

- 代码许可：MIT License（https://github.com/muscriptor/muscriptor）
- 权重许可：CC BY-NC 4.0，仅限非商业用途
- 权重获取：由 `muscriptor` 在首次运行时通过 Hugging Face 下载；仓库为 gated，需登录并接受许可
- REFM 不分发权重；安装 `muscriptor` 可选依赖，视为您接受其许可条款

## Beat This

- 代码许可：MIT License（https://github.com/CPJKU/beat_this）
- 权重许可：MIT License
- 训练数据：部分素材受版权保护或限制性 CC 许可，使用者需自行评估
- 权重获取：由 `beat_this` 在首次运行时从其官方云盘下载
- 说明：Beat This 是 MuScriptor 的传递依赖，用于节拍检测
- REFM 不分发权重
