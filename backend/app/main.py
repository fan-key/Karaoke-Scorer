"""HTTP API. Run with: uvicorn app.main:app --host 127.0.0.1 --port 8000"""
import hashlib
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.pipeline import Pipeline
from app.sources import MAX_BYTES, UserError, check_audio, parse_youtube_id
from app.store import Song, SongStore, Status, song_id_for_video

AUDIO_FILES = {"original": "master.flac", "vocals": "vocals.flac", "instrumental": "instrumental.flac"}


class YoutubeLink(BaseModel):
    url: str


def create_app(data_dir: Path) -> FastAPI:
    store = SongStore(data_dir / "songs")
    pipeline = Pipeline(store)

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

    @app.get("/songs/{song_id}/audio/{kind}")
    def get_audio(song_id: str, kind: Literal["original", "vocals", "instrumental"]) -> FileResponse:
        return FileResponse(find_ready(song_id) / AUDIO_FILES[kind], media_type="audio/flac")

    return app


app = create_app(Path(__file__).parent.parent / "data")
