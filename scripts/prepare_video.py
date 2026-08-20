"""Prepare local media artifacts for the video-link-summary Skill."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


_URL_RE = re.compile(r"https?://[^\s<>\[\]{}'\"，。！？；：）》】]+", re.IGNORECASE)
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_TIME_RE = re.compile(r"^\s*\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}\s*-->\s*")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_METADATA_FIELDS = (
    "id",
    "title",
    "uploader",
    "webpage_url",
    "duration",
    "upload_date",
    "ext",
    "width",
    "height",
    "fps",
    "vcodec",
    "acodec",
)

_WHISPER_DLL_HANDLES: list[object] = []


def extract_first_url(text: str) -> str:
    """Return the first HTTP(S) URL in direct input or share text."""

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Video URL is required")
    match = _URL_RE.search(text)
    if not match:
        raise ValueError("No HTTP(S) URL found")
    return match.group(0).rstrip(".,!?;:)]}，。！？；：）》】")


def safe_slug(value: str, fallback: str = "video") -> str:
    """Return a short filesystem-safe directory or file-name slug."""

    cleaned = _INVALID_FILENAME_CHARS.sub("_", (value or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip(" ._")
    return (cleaned[:120] or fallback).strip(" ._") or fallback


def whisper_cuda_library_dirs() -> list[Path]:
    """Find CUDA DLL directories installed by the NVIDIA Python wheels on Windows."""

    if sys.platform != "win32":
        return []
    site_packages = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    directories = [
        site_packages / "cublas" / "bin",
        site_packages / "cudnn" / "bin",
        site_packages / "cuda_nvrtc" / "bin",
    ]
    return [directory for directory in directories if directory.is_dir()]


def _configure_whisper_cuda_dll_search() -> None:
    """Make NVIDIA wheel DLLs discoverable before importing faster-whisper."""

    directories = whisper_cuda_library_dirs()
    if not directories or not hasattr(os, "add_dll_directory"):
        return
    for directory in directories:
        directory_text = str(directory)
        _WHISPER_DLL_HANDLES.append(os.add_dll_directory(directory_text))
        path_entries = os.environ.get("PATH", "").split(os.pathsep)
        if directory_text not in path_entries:
            os.environ["PATH"] = os.pathsep.join([directory_text, *path_entries])


def sample_frame_times(duration: float, max_frames: int = 12) -> list[float]:
    """Return evenly spaced frame timestamps bounded to the video duration."""

    try:
        seconds = max(0.0, float(duration))
    except (TypeError, ValueError):
        seconds = 0.0
    count = max(1, int(max_frames))
    if seconds <= 1.0 or count == 1:
        return [0.0]
    if count > 1:
        step = seconds / (count - 1)
        return [round(index * step, 3) for index in range(count - 1)] + [round(seconds - 1.0, 3)]
    return [0.0]


def parse_subtitle_text(raw_text: str) -> str:
    """Convert common VTT/SRT/ASS subtitle text into readable lines."""

    result: list[str] = []
    previous = ""
    for raw_line in raw_text.replace("\ufeff", "").splitlines():
        line = raw_line.strip()
        if not line or line.upper() in {"WEBVTT", "NOTE"}:
            continue
        if line.isdigit() or _TIME_RE.match(line) or " --> " in line:
            continue
        if line.startswith(("STYLE", "REGION", "Kind:", "Language:")):
            continue
        line = re.sub(r"\{[^}]*\}", "", line)
        line = _HTML_TAG_RE.sub("", line)
        line = re.sub(r"\s+", " ", line).strip()
        if line and line != previous:
            result.append(line)
            previous = line
    return "\n".join(result)


def _safe_metadata(info: dict[str, Any], media_path: Path | None) -> dict[str, object]:
    """Keep only non-sensitive fields needed for later model analysis."""

    payload: dict[str, object] = {
        key: info[key] for key in _METADATA_FIELDS if info.get(key) is not None
    }
    if media_path is not None:
        payload["media_path"] = str(media_path.resolve())
    return payload


def _find_downloaded_media(info: dict[str, Any], output_dir: Path) -> Path | None:
    candidates: list[Path] = []
    for item in info.get("requested_downloads") or []:
        if isinstance(item, dict):
            for key in ("filepath", "_filename"):
                value = item.get(key)
                if value:
                    candidates.append(Path(str(value)))
    for key in ("_filename", "filepath"):
        value = info.get(key)
        if value:
            candidates.append(Path(str(value)))
    candidates.extend(
        path
        for path in output_dir.glob("video.*")
        if path.suffix.lower() not in {".vtt", ".srt", ".ass", ".json", ".part"}
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def download_video(
    url: str,
    output_dir: Path,
    *,
    no_download: bool = False,
    ydl_module: Any | None = None,
) -> dict[str, object]:
    """Download one video with yt-dlp and return sanitized metadata."""

    if ydl_module is None:
        try:
            import yt_dlp as ydl_module  # type: ignore[no-redef]
        except ImportError as exc:
            raise RuntimeError("yt-dlp is not installed; run python -m pip install -U yt-dlp") from exc
    output_dir.mkdir(parents=True, exist_ok=True)
    options: dict[str, object] = {
        "format": "bv*+ba/b",
        "outtmpl": str(output_dir / "video.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": ["zh-Hans", "zh-CN", "zh", "en"],
    }
    try:
        with ydl_module.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=not no_download)
    except Exception as exc:  # yt-dlp exposes several exception subclasses across versions
        raise RuntimeError(f"yt-dlp download failed: {exc}") from exc
    if not isinstance(info, dict):
        raise RuntimeError("yt-dlp returned no video metadata")
    media_path = None if no_download else _find_downloaded_media(info, output_dir)
    if not no_download and media_path is None:
        raise RuntimeError("yt-dlp completed without producing a media file")
    return _safe_metadata(info, media_path)


def write_manifest(path: Path, payload: dict[str, object]) -> None:
    """Write an analysis manifest as UTF-8 JSON."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def run_command(args: list[str]) -> str:
    """Run a fixed external media command and return UTF-8 stdout."""

    resolved_args = list(args)
    if not shutil.which(args[0]):
        local_binary = local_media_binary(args[0])
        if local_binary is not None:
            resolved_args[0] = str(local_binary)
    try:
        completed = subprocess.run(
            resolved_args,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"Required media command is unavailable: {args[0]}") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip().splitlines()[-1:] or ["command failed"]
        raise RuntimeError(f"{args[0]} failed: {detail[0]}") from exc
    return completed.stdout


def local_media_binary(name: str) -> Path | None:
    """Find a user-local FFmpeg binary installed by the Skill bootstrap."""

    suffix = ".exe" if sys.platform == "win32" else ""
    candidate = Path.home() / ".codex" / "tools" / "ffmpeg" / f"{name}{suffix}"
    return candidate if candidate.is_file() else None


def _parse_ratio(value: object) -> float | None:
    try:
        numerator, denominator = str(value).split("/", 1)
        return round(float(numerator) / float(denominator), 3) if float(denominator) else None
    except (ValueError, TypeError, ZeroDivisionError):
        return None


def probe_media(video_path: Path) -> dict[str, object]:
    """Read stable media metadata through ffprobe."""

    raw = run_command(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate",
            "-of",
            "json",
            str(video_path),
        ]
    )
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("ffprobe returned invalid JSON") from exc
    streams = payload.get("streams") or []
    video_stream = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
    audio_stream = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
    duration_value = (payload.get("format") or {}).get("duration")
    try:
        duration = round(float(duration_value), 3) if duration_value is not None else 0.0
    except (TypeError, ValueError):
        duration = 0.0
    result: dict[str, object] = {
        "duration": duration,
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
        "fps": _parse_ratio(video_stream.get("r_frame_rate")),
        "video_codec": video_stream.get("codec_name"),
        "audio_codec": audio_stream.get("codec_name"),
        "has_audio": bool(audio_stream),
    }
    return {key: value for key, value in result.items() if value is not None}


def extract_audio(video_path: Path, audio_path: Path) -> None:
    """Extract a model-friendly mono 16 kHz WAV file."""

    audio_path.parent.mkdir(parents=True, exist_ok=True)
    run_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(audio_path),
        ]
    )


def extract_frames(
    video_path: Path,
    frames_dir: Path,
    duration: float,
    max_frames: int = 12,
) -> list[str]:
    """Extract one JPEG for each bounded representative timestamp."""

    frames_dir.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    for index, timestamp in enumerate(sample_frame_times(duration, max_frames), start=1):
        output_path = frames_dir / f"frame-{index:03d}.jpg"
        run_command(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{timestamp:.3f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(output_path),
            ]
        )
        if output_path.is_file():
            paths.append(str(output_path.resolve()))
    return paths


def _subtitle_priority(path: Path) -> tuple[int, str]:
    name = path.name.lower()
    if any(token in name for token in ("zh-hans", "zh-cn", ".zh.", "_zh_", "chi", "chinese")):
        return (0, name)
    if any(token in name for token in (".zh", "_zh", "mandarin")):
        return (1, name)
    if any(token in name for token in (".en", "_en", "english")):
        return (2, name)
    return (3, name)


def _write_transcript(path: Path, text: str) -> Path:
    path.write_text((text.strip() + "\n") if text.strip() else "", encoding="utf-8")
    return path


def find_or_create_transcript(
    task_dir: Path,
    audio_path: Path,
    *,
    whisper_model: str = "small",
) -> dict[str, object]:
    """Prefer downloaded subtitles, then try local faster-whisper."""

    transcript_path = task_dir / "transcript.txt"
    subtitles = sorted(
        [*task_dir.glob("*.vtt"), *task_dir.glob("*.srt"), *task_dir.glob("*.ass")],
        key=_subtitle_priority,
    )
    for subtitle_path in subtitles:
        text = parse_subtitle_text(subtitle_path.read_text(encoding="utf-8", errors="replace"))
        if text:
            _write_transcript(transcript_path, text)
            return {"status": "subtitle", "source": str(subtitle_path.resolve()), "path": str(transcript_path.resolve())}

    if not audio_path.is_file():
        _write_transcript(transcript_path, "")
        return {
            "status": "unavailable",
            "reason": "audio extraction failed",
            "path": str(transcript_path.resolve()),
        }
    _configure_whisper_cuda_dll_search()
    try:
        from faster_whisper import WhisperModel
    except Exception:
        _write_transcript(transcript_path, "")
        return {
            "status": "unavailable",
            "reason": "no subtitles and faster-whisper is not installed",
            "path": str(transcript_path.resolve()),
        }
    try:
        model = WhisperModel(whisper_model, device="auto", compute_type="int8")
        segments, _info = model.transcribe(str(audio_path), vad_filter=True)
        text = "\n".join(segment.text.strip() for segment in segments if segment.text.strip())
        _write_transcript(transcript_path, text)
        return {"status": "whisper", "model": whisper_model, "path": str(transcript_path.resolve())}
    except Exception as exc:
        _write_transcript(transcript_path, "")
        return {
            "status": "unavailable",
            "reason": f"Whisper transcription failed: {exc}",
            "path": str(transcript_path.resolve()),
        }


def prepare_analysis(
    url: str,
    output_root: Path,
    *,
    max_frames: int = 12,
    whisper_model: str = "small",
    no_download: bool = False,
    ydl_module: Any | None = None,
) -> dict[str, object]:
    """Create a complete local analysis package for one video URL."""

    clean_url = extract_first_url(url)
    output_root = output_root.expanduser().resolve()
    if output_root.exists() and output_root.is_file():
        raise ValueError(f"Output root is a file: {output_root}")
    output_root.mkdir(parents=True, exist_ok=True)
    host_slug = safe_slug(urlparse(clean_url).netloc or "video")
    task_dir = output_root / f"{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}-{host_slug}"
    task_dir.mkdir(parents=True, exist_ok=False)
    analysis_json = task_dir / "analysis.json"
    try:
        info = download_video(clean_url, task_dir, no_download=no_download, ydl_module=ydl_module)
        degraded: list[str] = []
        if no_download or not info.get("media_path"):
            degraded = ["video", "audio", "frames", "transcript"]
            manifest: dict[str, object] = {
                **info,
                "status": "metadata_only",
                "analysis_dir": str(task_dir.resolve()),
                "degraded_modalities": degraded,
            }
            write_manifest(analysis_json, manifest)
            return {
                "status": "metadata_only",
                "analysis_dir": str(task_dir.resolve()),
                "analysis_json": str(analysis_json.resolve()),
                "manifest": manifest,
                "transcript": None,
                "audio": None,
                "frames": [],
            }

        media_path = Path(str(info["media_path"])).resolve()
        try:
            media = probe_media(media_path)
        except RuntimeError:
            media = {"duration": float(info.get("duration") or 0.0)}
            degraded.append("media_metadata")

        audio_path = task_dir / "audio.wav"
        try:
            extract_audio(media_path, audio_path)
            if not audio_path.is_file():
                raise RuntimeError("ffmpeg did not produce audio.wav")
            audio_value: str | None = str(audio_path.resolve())
        except RuntimeError:
            audio_value = None
            degraded.append("audio")

        frames: list[str] = []
        try:
            frames = extract_frames(
                media_path,
                task_dir / "frames",
                float(media.get("duration") or 0.0),
                max_frames,
            )
            if not frames:
                degraded.append("frames")
        except RuntimeError:
            degraded.append("frames")

        transcript = find_or_create_transcript(
            task_dir,
            Path(audio_value) if audio_value else task_dir / "audio.wav",
            whisper_model=whisper_model,
        )
        if transcript.get("status") == "unavailable":
            degraded.append("transcript")

        manifest = {
            **info,
            "status": "ready",
            "analysis_dir": str(task_dir.resolve()),
            "media": media,
            "audio": audio_value,
            "frames": frames,
            "transcript": transcript,
            "degraded_modalities": list(dict.fromkeys(degraded)),
        }
        write_manifest(analysis_json, manifest)
        return {
            "status": "ready",
            "analysis_dir": str(task_dir.resolve()),
            "analysis_json": str(analysis_json.resolve()),
            "manifest": manifest,
            "transcript": transcript.get("path"),
            "audio": audio_value,
            "frames": frames,
        }
    except Exception:
        shutil.rmtree(task_dir, ignore_errors=True)
        raise


def main(argv: list[str] | None = None) -> int:
    """Run the preparation CLI and print one JSON result on success."""

    parser = argparse.ArgumentParser(description="Prepare a local video analysis package")
    parser.add_argument("url", help="Video URL or share text")
    parser.add_argument("--output-root", type=Path, default=Path("artifacts/video-summary"))
    parser.add_argument("--max-frames", type=int, default=12)
    parser.add_argument("--whisper-model", default="small")
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args(argv)
    if args.max_frames <= 0:
        print("video preparation failed: --max-frames must be greater than zero", file=sys.stderr)
        return 1
    try:
        result = prepare_analysis(
            args.url,
            args.output_root,
            max_frames=args.max_frames,
            whisper_model=args.whisper_model,
            no_download=args.no_download,
        )
    except Exception as exc:
        print(f"video preparation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "extract_first_url",
    "download_video",
    "extract_audio",
    "extract_frames",
    "find_or_create_transcript",
    "main",
    "parse_subtitle_text",
    "prepare_analysis",
    "probe_media",
    "run_command",
    "safe_slug",
    "sample_frame_times",
    "write_manifest",
]
