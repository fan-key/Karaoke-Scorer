import hashlib
import time

import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import create_app


@pytest.fixture
def client(tmp_path, separations):
    with TestClient(create_app(tmp_path / "data")) as c:
        yield c


def upload(client, content, filename="song.mp3"):
    return client.post("/songs/upload", params={"filename": filename}, content=content)


def ready(client, song_id):
    for _ in range(4500):  # the first pitch run in a new environment compiles for a while
        song = client.get(f"/songs/{song_id}").json()
        if song["status"] in ("READY", "FAILED"):
            assert song["status"] == "READY", song
            return song
        time.sleep(.02)
    raise AssertionError(song)


def test_upload_to_chart_and_audio(client, wav):
    content = wav.read_bytes()
    song = upload(client, content).json()
    assert song["id"] == hashlib.sha256(content).hexdigest()
    ready(client, song["id"])
    assert [s["id"] for s in client.get("/songs").json()] == [song["id"]]
    chart = client.get(f"/songs/{song['id']}/chart").json()
    assert [n["note_name"] for n in chart["notes"]] == ["C4", "E4"]

    for kind in ("original", "vocals", "instrumental"):
        audio = client.get(f"/songs/{song['id']}/audio/{kind}", headers={"Range": "bytes=0-99"})
        assert audio.status_code == 206 and len(audio.content) == 100
        assert audio.headers["content-type"] == "audio/flac"
    assert client.get(f"/songs/{song['id']}/audio/song.json").status_code == 422
    assert client.post(f"/songs/{song['id']}/retry").status_code == 409

    again = upload(client, content).json()
    assert again["status"] == "READY"


def test_oversized_upload_leaves_nothing(client, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "MAX_BYTES", 1000)
    assert upload(client, b"x" * 1001).status_code == 413
    assert [p for p in (tmp_path / "data").rglob("*") if p.is_file()] == []


def test_non_audio_is_refused(client, tmp_path):
    response = upload(client, b"hello " * 100)
    assert response.status_code == 400 and isinstance(response.json()["detail"], str)
    assert client.get("/songs").json() == []
    assert [p for p in (tmp_path / "data").rglob("*") if p.is_file()] == []


def test_title_keeps_special_characters(client, wav):
    song = upload(client, wav.read_bytes(), 'Señorita "live" 🎤 夜.mp3').json()
    assert song["title"] == 'Señorita "live" 🎤 夜'
    ready(client, song["id"])


def test_youtube_link_is_queued(client, monkeypatch):
    monkeypatch.setattr(client.app.state.pipeline, "submit", lambda song: song)
    song = client.post("/songs/youtube", json={"url": "https://youtu.be/dQw4w9WgXcQ"}).json()
    assert (song["source"], song["video_id"]) == ("youtube", "dQw4w9WgXcQ")
    assert client.post("/songs/youtube", json={"url": "https://example.com"}).status_code == 400


def test_youtube_can_be_disabled(client, monkeypatch):
    monkeypatch.setenv("YOUTUBE_ENABLED", "0")
    assert client.post("/songs/youtube", json={"url": "https://youtu.be/dQw4w9WgXcQ"}).status_code == 403


def test_unknown_songs(client):
    for song_id in ("a" * 64, "nope"):
        for path in ("", "/chart", "/audio/vocals"):
            assert client.get(f"/songs/{song_id}{path}").status_code == 404
        assert client.post(f"/songs/{song_id}/retry").status_code == 404


def test_chart_before_ready(client, wav, monkeypatch):
    monkeypatch.setattr(client.app.state.pipeline.queue, "put", lambda _: None)
    song = upload(client, wav.read_bytes()).json()
    assert client.get(f"/songs/{song['id']}/chart").status_code == 409
    assert client.get(f"/songs/{song['id']}/audio/vocals").status_code == 409


def test_only_the_app_may_call_from_a_browser(client):
    def allowed(origin):
        return client.get("/songs", headers={"Origin": origin}).headers.get("access-control-allow-origin")

    assert allowed("http://localhost:3000") == "http://localhost:3000"
    assert allowed("https://evil.example") is None
