"""Songs on disk: one folder each."""
import hashlib
import os
import re
import threading
import time
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class Status(StrEnum):
    PENDING = "PENDING"
    DOWNLOADING = "DOWNLOADING"
    SEPARATING_VOCALS = "SEPARATING_VOCALS"
    EXTRACTING_PITCH = "EXTRACTING_PITCH"
    VALIDATING = "VALIDATING"
    READY = "READY"
    FAILED = "FAILED"


class Song(BaseModel):
    id: str
    title: str
    source: Literal["upload", "youtube"]
    video_id: str | None = None
    status: Status = Status.PENDING
    error: str | None = None
    duration: float | None = None
    quality: float | None = None
    analysis_version: int | None = None
    processing_seconds: float | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def song_id_for_video(video_id: str) -> str:
    # Hashed because video IDs are case-sensitive and Windows folders are not.
    return hashlib.sha256(f"youtube:{video_id}".encode()).hexdigest()


def write_atomic(path: Path, text: str) -> None:
    partial = path.with_name(path.name + ".partial")
    partial.write_text(text, encoding="utf-8")
    # Windows refuses while another program, such as a virus scanner, has the file open.
    for wait in (.05, .1, .2, .4, .8):
        try:
            return os.replace(partial, path)
        except PermissionError:
            time.sleep(wait)
    os.replace(partial, path)


class SongStore:
    def __init__(self, root: Path):
        self.root = root
        self.lock = threading.RLock()  # one reader or writer of song.json at a time
        root.mkdir(parents=True, exist_ok=True)

    def folder(self, song_id: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{64}", song_id):
            raise ValueError("bad song id")
        return self.root / song_id

    def get(self, song_id: str) -> Song | None:
        path = self.folder(song_id) / "song.json"
        with self.lock:
            return Song.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else None

    def list(self) -> list[Song]:
        songs = [self.get(path.parent.name) for path in self.root.glob("*/song.json")]
        return sorted(songs, key=lambda s: s.created_at, reverse=True)

    def save(self, song: Song) -> None:
        folder = self.folder(song.id)
        folder.mkdir(exist_ok=True)
        with self.lock:
            write_atomic(folder / "song.json", song.model_dump_json(indent=2))
