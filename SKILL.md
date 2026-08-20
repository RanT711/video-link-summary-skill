---
name: video-link-summary
description: Download a user-provided video link with local yt-dlp, prepare metadata, subtitles or transcript, audio, and representative frames, then summarize both visual and spoken content in Chinese. Use when the user sends a video URL or asks to analyze, summarize, transcribe, or extract the content of an online video.
---

# Video Link Summary

Use the bundled preparation script to turn an online video into a local analysis package, then inspect the package and write a Chinese multimodal summary.

## Workflow

1. Extract the first HTTP(S) URL from the user's message. Process only content the user is authorized to download and analyze. Do not bypass login, CAPTCHA, paywall, region, or site security controls.
2. Run the preparation script from this Skill directory:

   ```powershell
   python "<skill-dir>\scripts\prepare_video.py" "<video-url>" --output-root "<workspace>\artifacts\video-summary"
   ```

   Use `--max-frames 12` by default. Use `--whisper-model small` only when local transcription is available and subtitles are absent. Keep progress on stderr; the final stdout value is JSON.
3. Read the returned `analysis_dir` and `analysis.json`. Read `transcript.txt` when present and inspect every listed frame in chronological order. For long videos, use the timeline and all sampled frames; do not infer the whole video from the first or last frame.
4. Separate evidence sources in your reasoning:
   - **画面可见**: objects, people, locations, actions, on-screen text, cuts, and visual changes supported by frames.
   - **语音/字幕**: dialogue, narration, claims, and sound-related information supported by the transcript or downloaded subtitles.
   - **推断**: conclusions that are not directly visible or spoken; label them as uncertain.
5. Return a concise Chinese summary with the following sections:

   - 一句话摘要
   - 详细内容摘要
   - 时间线/章节
   - 画面内容
   - 语音、对白与字幕
   - 关键人物、地点、数字或动作
   - 结论与不确定信息

6. State any degraded modalities explicitly. For example, say when subtitles and Whisper are unavailable, when audio extraction failed, or when the site blocked downloading. Include the local analysis directory when it helps the user inspect the artifacts.

## Preparation script

The script accepts a direct URL or share text:

```text
python scripts/prepare_video.py URL [--output-root PATH] [--max-frames N]
                                  [--whisper-model MODEL] [--no-download]
```

It uses yt-dlp's Python API for downloading and fixed ffmpeg/ffprobe argument lists for media inspection. It prefers downloaded Chinese or English subtitles and otherwise tries local `faster-whisper` if installed. Missing optional transcription must not prevent metadata and frame analysis.

Do not expose cookies, authorization headers, or raw request data in the summary. Do not claim to have heard audio or read a transcript when the corresponding artifact is missing.
