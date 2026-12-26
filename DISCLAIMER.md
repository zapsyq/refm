# 免责声明

[中文](DISCLAIMER.md) | [English](DISCLAIMER.en.md)

## 合法使用

REFM 仅用于对您有权处理的音频进行本地分析，并可通过第三方 API 生成歌曲。您须自行取得音频、样本、录音及其他素材的必要授权，并遵守适用的著作权、合同和当地法律。

REFM 不支持、也不协助规避 DRM、授权校验或其他技术保护措施，不用于未经授权复制或传播受版权保护的作品。

## 用户责任

您对使用 REFM 的方式、输入、输出及由此产生的后果负责。分轨、MIDI、调性、BPM 等结果属于推断，不保证准确、完整或可用于特定目的。

分析结果不授予您对原始音频、分轨、MIDI 或其他生成内容的额外权利。发布或商用前，请自行确认素材和输出的授权。

## 第三方工具与许可

第三方组件保留其各自的许可证、版权声明和使用条件，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

安装任何可选依赖，即视为您已阅读并接受该依赖及其随附组件的许可条款。部分权重还需在托管平台单独接受许可，例如 MuScriptor。

REFM 不托管、不分发任何模型权重；各权重的获取方式以第三方声明为准。主要组件如下：

- **S-KEY**：代码为 MIT License；`skey.pt` 权重仅限非商业研究用途。权重随 S-KEY 包提供，安装 `skey` 可选依赖时由包管理器从上游仓库获取；REFM 不单独分发。
- **Demucs**：代码为 MIT License；权重不在 MIT 范围内，作者未说明适用范围，使用者自行评估；权重由 Demucs 首次运行时下载；REFM 不分发。
- **pymss**：代码为 MIT License；不含权重；清单内部分模型基于 MUSDB18 等受限数据训练，通常仅限非商业用途；与 Demucs 默认权重相同的模型复用本地权重，其余由 pymss 首次运行时下载；REFM 不分发权重。
- **Basic Pitch**：代码与模型权重均为 Apache-2.0，权重随 `basic-pitch` 包提供；REFM 不单独分发。
- **MuScriptor**：代码为 MIT License；权重为 CC BY-NC 4.0，仅限非商业用途，需在 Hugging Face 接受许可，由 MuScriptor 自行下载；REFM 不分发。
- **Beat This**：代码为 MIT License；权重未单独声明，按项目 MIT 许可使用；训练数据含受版权保护或限制性许可的素材；权重由 Beat This 自行下载；REFM 不分发。Beat This 为 MuScriptor 的传递依赖，用于节拍检测。

`generate` 的默认 `ace` 引擎连接本机 ACE Music 服务；ACE Music V1 Flash 为独立程序，由用户自行安装并受其社区许可约束，REFM 不分发。`mureka` 引擎与 `remix` 通过 Mureka API 生成歌曲，使用旋律生成或 Remix 时会将旋律文件或源音频上传至 Mureka；不随 REFM 分发模型权重；使用该服务须遵守 Mureka 的服务条款、计费规则与内容政策，生成内容的权利与责任由您与 Mureka 之间确定。

## 免责与责任限制

REFM 按“现状”提供，不附带任何明示或默示担保，包括适销性、特定用途适用性和不侵权担保。在适用法律允许的范围内，作者和版权持有人不对因使用或无法使用 REFM 产生的任何索赔、损害或其他责任负责。

上述免责和责任限制受 [MIT License](LICENSE) 约束。本文件不修改 MIT 许可，也不改变任何第三方许可的条款。
