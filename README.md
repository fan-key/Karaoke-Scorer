# Karaoke Scorer

Turns a song into a melody chart you can check by ear. This is Phase 1: there is no microphone or scoring yet.

## Setup (Windows, Python 3.11, Node 20)

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cu126
.venv/Scripts/python -m pip install -r requirements.txt
cd ../frontend
npm install
```

FFmpeg and Deno come with the Python packages. The first song also downloads the Demucs model.

## Run

In two terminals, then open http://localhost:3000 (not 127.0.0.1, which the server refuses):

```bash
cd backend && .venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
cd frontend && npm run dev
```

Songs are kept in `backend/data`. Delete a song's folder there to remove it.

## Test

```bash
cd backend
.venv/Scripts/python -m pytest              # fast tests
.venv/Scripts/python -m pytest -m slow      # real Demucs
.venv/Scripts/python -m pytest -m network   # real YouTube download
cd ../frontend && npm test && npm run lint && npm run build
```

## YouTube

- Downloading from YouTube is against its terms of service unless YouTube or the rights holder permits it. Set `YOUTUBE_ENABLED=0` to turn it off, and do so on any public site.
- If downloads stop working, update the downloader: `.venv/Scripts/python -m pip install -U "yt-dlp[default,deno]"`.
- Private, live and age-restricted videos are not supported.

## Known limits

- Songs up to 15 minutes and 100 MB, processed one at a time.
- Harmonies, backing vocals and heavy reverb can produce wrong notes, sometimes confidently.
