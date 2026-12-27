# Karaoke Scorer

Turns a song into a melody chart, and shows your voice on it as you sing: too low, perfect or too high, with a live score.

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

## Singing

- Press **Sing** and stay quiet for the first 3 seconds, so the app can learn how much music the microphone picks up.
- Any octave counts, and perfect means within half a semitone. Your voice stays in the browser and is not recorded.
- Laptop speakers work, but the app says it can't hear you when the music is nearly as loud as your voice. Wired headphones are better; Bluetooth delay makes you look late.

### Score

The average over every moment heard on a note: full points within half a semitone, none from 1.5 semitones. Notes the app did not hear are left out, and "Heard" shows how much it heard. Going back replaces that part; pressing Sing starts again. Scores are not saved.

Checked by scoring each of three songs' own separated vocals, whole and altered, without music leaking in:

| Singing | Score |
|---|---|
| Original singer, in either octave | 93 to 95 (heard 62 to 75%) |
| One semitone flat throughout | 51 to 56 |
| Random notes | 17 to 20 |
| One steady note | 11 to 14 |
| Three semitones flat | 1 to 5 |

## Lyrics

- Looked up once per song on [lrclib.net](https://lrclib.net), which receives only the artist and title words, then kept with the song.
- The version that best fits the singing in your recording is chosen and shifted to match it. **Wrong words or timing?** under the lyrics lets you move them or search again.
- Lyrics belong to their owners. Showing them on a public site may need a licence.

## Known limits

- Songs up to 15 minutes and 100 MB, processed one at a time.
- Where two voices sing the tune an octave apart, the chart follows the upper one when that keeps the melody smooth.
- Harmonies, backing vocals and heavy reverb can produce wrong notes, sometimes confidently. The accuracy test below does not cover them.

## Measured accuracy

Tested on [vocadito](https://zenodo.org/records/5578807) (CC BY 4.0), solo singing with notes marked by two experts. These are the 20 recordings not looked at while choosing settings, mixed with equally loud music and separated again:

| | App | Second expert |
|---|---|---|
| Notes drawn that match an expert's note (start within 100 ms, pitch within half a semitone) | 88% | |
| Expert's notes found | 63% | |
| Combined (F-score) | 74% | 76% |
| While a note is drawn over an expert's note, within one semitone | 97.3% | |

Live singing, on all 40 vocadito recordings with one of three instrumentals added as if leaking from the speakers. This is a simulation, without a real room or microphone:

| Leaked music | Singing heard | Heard pitch within half a semitone |
|---|---|---|
| None | 85% | 96% |
| 20 dB below the voice | 81% | 97% |
| 12 dB below | 62% | 98% |
| 6 dB below | 24% | 96% |
| Nobody singing | nothing shown | |

Most missed notes in the chart are very short, or repeat a pitch on a new syllable. On a GTX 1660 Ti Max-Q, songs of 3 to 5 minutes took 39 to 112 seconds.
