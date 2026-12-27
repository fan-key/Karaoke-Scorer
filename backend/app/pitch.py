"""Audio to pitch frames, using CREPE."""
import logging
from dataclasses import dataclass

import librosa
import numpy as np

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000  # what CREPE was trained on
FRAME = 1024
HOP = 160
MIN_PERIODICITY = 0.5  # below this there is no pitch worth showing


@dataclass(frozen=True)
class Frames:
    hop_seconds: float
    midi: np.ndarray  # NaN when unvoiced
    confidence: np.ndarray  # 0 to 1
    level_db: np.ndarray  # relative to the loudest frame of the song


def detect_pitch(audio: np.ndarray, sample_rate: int, song: np.ndarray | None = None) -> Frames:
    """`song` is the full mix the vocals came from; without it, `audio` is its own reference."""
    import torch  # slow to import, so the server starts without it

    loudest = 0.0
    if song is not None:
        scale = sample_rate / SAMPLE_RATE
        loudest = librosa.feature.rms(y=song, frame_length=round(FRAME * scale), hop_length=round(HOP * scale)).max()
    if sample_rate != SAMPLE_RATE:
        audio = librosa.resample(audio, orig_sr=sample_rate, target_sr=SAMPLE_RATE)
    rms = librosa.feature.rms(y=audio, frame_length=FRAME, hop_length=HOP)[0]
    level_db = 20 * np.log10(np.maximum(rms, 1e-10) / max(loudest, rms.max(), 1e-10))
    if rms.max() < 1e-4:  # digital silence has no peak worth comparing against
        silent = np.zeros(len(rms))
        return Frames(HOP / SAMPLE_RATE, np.full(len(rms), np.nan), silent, silent - 200)

    result = None
    try:
        result = _predict(audio, "cuda" if torch.cuda.is_available() else "cpu")
    except torch.cuda.OutOfMemoryError:
        log.warning("Not enough GPU memory, finding the pitch on the CPU instead")
    if result is None:  # outside the handler so the failed run's memory is freed
        torch.cuda.empty_cache()
        result = _predict(audio, "cpu")
    hz, confidence = result
    midi = np.where(confidence >= MIN_PERIODICITY, 69 + 12 * np.log2(hz / 440), np.nan)
    return Frames(HOP / SAMPLE_RATE, midi, confidence, level_db)


def _predict(audio: np.ndarray, device: str) -> tuple[np.ndarray, np.ndarray]:
    import torch
    import torchcrepe

    torchcrepe.convert.dither = lambda cents: cents  # it adds random noise, so charts would differ each run

    with torch.no_grad():
        hz, periodicity = torchcrepe.predict(
            torch.from_numpy(audio)[None],
            SAMPLE_RATE,
            HOP,
            fmin=65.0,  # C2
            fmax=1050.0,  # C6
            model="full",
            batch_size=256,
            device=device,
            return_periodicity=True,
        )
    return hz[0].cpu().numpy(), periodicity[0].cpu().numpy()
