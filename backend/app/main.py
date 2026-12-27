"""HTTP API. Run with: uvicorn app.main:app --host 127.0.0.1 --port 8000"""
import hashlib
import json
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints

from app.lyrics import Lyrics, LyricsUnavailable, find_lyrics, search_words
from app.pipeline import Pipeline
from app.sources import MAX_BYTES, UserError, check_audio, parse_youtube_id
from app.store import Song, SongStore, Status, song_id_for_video, write_atomic

AUDIO_FILES = {"original": "master.flac", "vocals": "vocals.flac", "instrumental": "instrumental.flac"}


class YoutubeLink(BaseModel):
    url: str


class LyricsSearch(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class LyricsOffset(BaseModel):
    offset: float = Field(ge=-60, le=60)


def create_app(data_dir: Path) -> FastAPI:
    store = SongStore(data_dir / "songs")
    pipeline = Pipeline(store)
    lyrics_lock = threading.Lock()  # so opening a page twice asks the library once

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        for abandoned in data_dir.glob("*.upload"):
            abandoned.unlink()
        pipeline.start()
        yield

    app = FastAPI(title="Karaoke Scorer", lifespan=lifespan)
    app.state.pipeline = pipeline
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000"],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    def find(song_id: str) -> Song:
        try:
            song = store.get(song_id)
        except ValueError:
            song = None
        if song is None:
            raise HTTPException(404, "That song doesn't exist.")
        return song

    def find_ready(song_id: str) -> Path:
        if find(song_id).status != Status.READY:
            raise HTTPException(409, "This song isn't ready yet.")
        return store.folder(song_id)

    @app.post("/songs/upload")
    async def upload_song(request: Request, filename: str) -> Song:
        temporary = data_dir / f"{uuid4().hex}.upload"
        digest, size = hashlib.sha256(), 0
        try:
            with temporary.open("wb") as file:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise HTTPException(413, f"This file is too large. The limit is {MAX_BYTES // 2**20} MB.")
                    digest.update(chunk)
                    file.write(chunk)
            await run_in_threadpool(check_audio, temporary)
            title = Path(filename).stem.strip()[:200] or "Untitled song"
            song = Song(id=digest.hexdigest(), title=title, source="upload")
            return await run_in_threadpool(pipeline.submit, song, temporary)
        except UserError as e:
            raise HTTPException(400, str(e)) from e
        finally:
            temporary.unlink(missing_ok=True)

    @app.post("/songs/youtube")
    def add_youtube(link: YoutubeLink) -> Song:
        if os.environ.get("YOUTUBE_ENABLED", "1").lower() in ("0", "false", "no", "off"):
            raise HTTPException(403, "YouTube links are turned off here. Upload the song as a file instead.")
        try:
            video_id = parse_youtube_id(link.url)
        except UserError as e:
            raise HTTPException(400, str(e)) from e
        return pipeline.submit(
            Song(id=song_id_for_video(video_id), title="YouTube video", source="youtube", video_id=video_id)
        )

    @app.get("/songs")
    def list_songs() -> list[Song]:
        return store.list()

    @app.get("/songs/{song_id}")
    def get_song(song_id: str) -> Song:
        return find(song_id)

    @app.post("/songs/{song_id}/retry")
    def retry_song(song_id: str) -> Song:
        find(song_id)
        try:
            return pipeline.retry(song_id)
        except ValueError as e:
            raise HTTPException(409, "Only a song that failed can be retried.") from e

    @app.get("/songs/{song_id}/chart")
    def get_chart(song_id: str) -> FileResponse:
        return FileResponse(find_ready(song_id) / "chart.json", media_type="application/json")

    def look_up(song_id: str, words: str) -> Lyrics | None:
        notes = json.loads((store.folder(song_id) / "chart.json").read_text(encoding="utf-8"))["notes"]
        ends = [float("-inf"), *(n["end_time"] for n in notes)]
        phrases = [n["start_time"] for n, end in zip(notes, ends) if n["start_time"] - end > .2]
        try:
            return find_lyrics(words, find(song_id).duration or 0, phrases)
        except LyricsUnavailable as e:
            raise HTTPException(502, "The lyrics library couldn't be reached. Check your internet connection.") from e

    def saved_lyrics(folder: Path) -> Lyrics | None:
        try:
            return Lyrics.model_validate_json((folder / "lyrics.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return None

    def save_lyrics(folder: Path, lyrics: Lyrics) -> Lyrics:
        write_atomic(folder / "lyrics.json", lyrics.model_dump_json())
        return lyrics

    @app.get("/songs/{song_id}/lyrics")
    def get_lyrics(song_id: str) -> Lyrics:
        folder = find_ready(song_id)
        with lyrics_lock:
            if saved := saved_lyrics(folder):
                return saved
            words = search_words(find(song_id).title)
            return save_lyrics(folder, look_up(song_id, words) or Lyrics(found=False, query=words))

    @app.post("/songs/{song_id}/lyrics")
    def search_lyrics(song_id: str, search: LyricsSearch) -> Lyrics:
        folder = find_ready(song_id)
        with lyrics_lock:
            if found := look_up(song_id, search.query):
                return save_lyrics(folder, found)
        raise HTTPException(404, "No lyrics were found for that. Check the spelling of the artist and title.")

    @app.post("/songs/{song_id}/lyrics/offset")
    def move_lyrics(song_id: str, move: LyricsOffset) -> Lyrics:
        folder = find_ready(song_id)
        with lyrics_lock:
            saved = saved_lyrics(folder)
            if saved is None:
                raise HTTPException(404, "This song has no lyrics yet.")
            return save_lyrics(folder, saved.model_copy(update={"offset": move.offset}))

    @app.get("/songs/{song_id}/audio/{kind}")
    def get_audio(song_id: str, kind: Literal["original", "vocals", "instrumental"]) -> FileResponse:
        return FileResponse(find_ready(song_id) / AUDIO_FILES[kind], media_type="audio/flac")

    return app


app = create_app(Path(__file__).parent.parent / "data")
