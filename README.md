# Video Link Summary Skill

一个面向 Codex 的本地视频解析 Skill：接收视频链接或分享文本，下载用户有权处理的视频，提取元数据、字幕/语音、音频和代表性画面，然后生成中文多模态摘要。

## 能做什么

- 从分享文本中自动识别第一个 HTTP(S) 视频链接
- 使用本地 `yt-dlp` 下载视频与可用字幕
- 使用 FFmpeg 提取音频和时间线关键帧
- 优先读取字幕；没有字幕时可选用 `faster-whisper` 本地转写
- 汇总视频画面、旁白/对白、屏幕文字、时间线和不确定信息
- NVIDIA 环境可选用 GPU 加速 Whisper 转写

处理流程：

```text
视频链接 → yt-dlp 下载 → FFmpeg 提取音频/关键帧
        → 字幕或 Whisper 转写 → Codex 综合分析 → 中文摘要
```

## 安装

### 方法一：复制仓库

将本仓库克隆或下载到 Codex Skills 目录，并确保最终目录名为 `video-link-summary`：

```text
Windows: %USERPROFILE%\.codex\skills\video-link-summary
macOS/Linux: ~/.codex/skills/video-link-summary
```

Windows PowerShell 中安装基础依赖：

```powershell
cd "$env:USERPROFILE\.codex\skills\video-link-summary\scripts"
.\install_dependencies.ps1
```

还需安装 FFmpeg，并确保 `ffmpeg` 和 `ffprobe` 在 `PATH` 中。Windows 用户也可将它们放到：

```text
%USERPROFILE%\.codex\tools\ffmpeg
```

### 可选：本地语音转写

CPU：

```powershell
python -m pip install faster-whisper
```

NVIDIA GPU（CUDA 12）：

```powershell
python -m pip install faster-whisper nvidia-cublas-cu12 nvidia-cudnn-cu12
```

首次转写时会下载所选 Whisper 模型。没有 Whisper 时，Skill 仍会使用视频画面和现有字幕进行分析，并明确标注缺失的音频信息。

## 使用

在 Codex 中发送视频链接或包含链接的分享文本，并指定 `Video Link Summary`：

```text
@Video Link Summary
请分析这个视频：https://example.com/video
```

也可以直接运行准备脚本：

```powershell
python scripts\prepare_video.py "https://example.com/video" --output-root artifacts\video-summary
```

脚本成功后会输出 `analysis.json`、音频、字幕/转写和按时间顺序采样的关键帧。生成内容默认保存在本地，不应提交到 GitHub。

## 第三方视频解析服务说明

部分平台可能阻止 `yt-dlp` 直接下载，例如要求新鲜 Cookie、登录或额外验证。本项目本地测试中曾将以下网站作为**可选的人工兜底方案**：

- [VidDown（第三方视频解析/下载网站）](https://www.viddown.cn)

该网站不是本仓库的一部分，本项目与其不存在隶属、合作、授权或背书关系，也不保证其可用性、安全性或解析结果。使用该网站会把你提交的视频链接发送给第三方；请勿提交私密链接、登录凭据、Cookie 或无权处理的内容，并在使用前自行阅读其服务条款和隐私政策。本仓库不会自动绕过登录、验证码、付费墙、地域限制或其他访问控制。

## 合规、版权与下架

- 本项目及代码仅供个人学习、研究和技术交流使用，不得用于商业服务、批量采集、侵犯版权、规避访问控制或违反网站服务条款的行为。
- 仅下载、转写和分析你拥有权利或已经获得授权的内容。视频、音乐、字幕、封面和平台数据的权利归原权利人所有。
- 仓库不包含示例视频、Cookie、账号信息、模型权重或用户转写结果。
- 如认为本仓库中的代码、说明、链接或其他内容侵犯你的合法权益，请通过 GitHub Issues 选择“侵权下架 / Takedown”模板联系。收到可核实的有效通知后，维护者将在 **24 小时内删除或下架相关内容/链接**。

## 许可

源码公开，但为落实“只供个人学习使用”的要求，本项目采用仓库内的 [Personal Learning License](LICENSE)，它不是 OSI 定义的开源许可证。第三方依赖仍分别适用其各自许可证。

## 免责声明

本项目按现状提供，不对可用性、准确性、适销性、特定用途适用性或不侵权作任何保证。使用者应自行确认当地法律、平台规则和内容授权，并自行承担使用后果。
