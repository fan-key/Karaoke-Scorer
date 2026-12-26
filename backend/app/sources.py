"""Getting audio in: YouTube links and uploaded files."""
import logging
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import imageio_ffmpeg
import soundfile as sf
import yt_dlp

log = logging.getLogger(__name__)

MAX_BYTES = 100 * 1024 * 1024
MAX_SECONDS = 900
SAMPLE_RATE = 44100

# Only plain audio containers: playlist formats could make FFmpeg read other files.
FORMATS = "mp3,flac,wav,w64,ogg,aac,aiff,mov,mp4,m4a,matroska,webm"
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}


class UserError(Exception):
    """A problem whose message is safe and useful to show to the user."""


def parse_youtube_id(url: str) -> str:
    url = url.strip()
    try:
        parts = urlsplit(url if "://" in url else f"https://{url}")
        host = (parts.hostname or "").lower()
    except ValueError:
        parts, host = None, ""
    video_id = ""
    if parts and parts.scheme in ("http", "https"):
        path = parts.path.strip("/").split("/")
        if host in ("youtu.be", "www.youtu.be"):
            video_id = path[0]
        elif host in YOUTUBE_HOSTS:
            if path == ["watch"]:
                video_id = parse_qs(parts.query).get("v", [""])[0]
            elif len(path) >= 2 and path[0] in ("shorts", "live", "embed"):
                video_id = path[1]
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise UserError("That doesn't look like a link to a YouTube video.")
    return video_id


def download_youtube(video_id: str, folder: Path) -> tuple[Path, str]:
    options = {
        "format": "bestaudio/best",
        "outtmpl": str(folder / "source.%(ext)s").replace("\\", "/"),
        "noplaylist": True,
        "max_filesize": MAX_BYTES,
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
        "fixup": "never",
        "quiet": True,
        "noprogress": True,
        "logger": log,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
            if info.get("live_status") in ("is_live", "is_upcoming"):
                raise UserError("This is a live video. Only finished videos can be used.")
            if not info.get("duration"):
                raise UserError("This video's length is unknown, so it can't be used.")
            if info["duration"] > MAX_SECONDS:
                raise UserError(_too_long())
            ydl.process_ie_result(info, download=True)
    except yt_dlp.utils.YoutubeDLError as e:
        log.warning("YouTube download failed for %s: %s", video_id, e)
        raise UserError(_explain(str(e))) from e
    files = [p for p in folder.glob("source.*") if p.suffix != ".part"]
    if not files:
        raise UserError("This video's audio is too large to use.")
    return files[0], info.get("title") or "YouTube video"


def _explain(error: str) -> str:
    error = error.lower()
    if "private video" in error:
        return "This video is private."
    if "your age" in error or "age-restricted" in error:
        return "This video is age-restricted, so it can't be used."
    if "unavailable" in error or "not available" in error or "removed" in error:
        return "This video is unavailable. It may have been removed or blocked in your country."
    return "YouTube didn't allow this download. Try again later, or upload the song as a file."


def _too_long() -> str:
    return f"This song is too long. The limit is {MAX_SECONDS // 60} minutes."


def _ffmpeg(src: Path, *output: str) -> bool:
    result = subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error", "-y",
            "-protocol_whitelist", "file", "-format_whitelist", FORMATS,
            "-i", str(src), "-map", "0:a:0", "-vn", *output,
        ],
        capture_output=True,
        text=True,
        errors="replace",
    )
    if result.returncode:
        log.warning("FFmpeg failed on %s: %s", src.name, result.stderr[-1000:])
    return result.returncode == 0


def check_audio(path: Path) -> None:
    """Fail early if the start of the file does not decode as audio."""
    if not _ffmpeg(path, "-t", "1", "-f", "null", "-"):
        raise UserError("This file isn't audio we can read. Try an MP3, WAV, FLAC, M4A or OGG file.")


def normalise(src: Path, dst: Path) -> float:
    """Decode to the 44.1 kHz stereo master every later file is made from."""
    partial = dst.with_suffix(".partial")
    try:
        if not _ffmpeg(
            src, "-t", str(MAX_SECONDS + 1), "-ar", str(SAMPLE_RATE), "-ac", "2",
            "-sample_fmt", "s16", "-f", "flac", str(partial),
        ):
            raise UserError("This file's audio is damaged or can't be read.")
        duration = sf.info(partial).duration
        if duration > MAX_SECONDS:
            raise UserError(_too_long())
        os.replace(partial, dst)
        return duration
    finally:
        partial.unlink(missing_ok=True)
