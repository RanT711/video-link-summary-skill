$ErrorActionPreference = "Stop"

Write-Host "Installing the required Python downloader package..."
python -m pip install -U yt-dlp

$missing = @()
foreach ($tool in @("ffmpeg", "ffprobe")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        $missing += $tool
    }
}

if ($missing.Count -gt 0) {
    Write-Warning ("Missing required media binaries: " + ($missing -join ", ") + ". Install FFmpeg and ensure both commands are on PATH.")
} else {
    Write-Host "ffmpeg and ffprobe are available."
}

Write-Host "Optional local transcription: python -m pip install faster-whisper"
Write-Host "A Whisper model downloads on first use; the Skill will still work with subtitles and frames without it."
