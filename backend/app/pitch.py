"""Audio to pitch frames, using pYIN."""
from dataclasses import dataclass

import librosa
import numpy as np

SAMPLE_RATE = 22050
FRAME = 2048
HOP = 256


@dataclass(frozen=True)
class Frames:
    hop_seconds: float
    midi: np.ndarray  # NaN when unvoiced
    confidence: np.ndarray  # 0 to 1
    level_db: np.ndarray  # relative to the loudest frame


def detect_pitch(audio: np.ndarray, sample_rate: int) -> Frames:
    if sample_rate != SAMPLE_RATE:
        audio = librosa.resample(audio, orig_sr=sample_rate, target_sr=SAMPLE_RATE)
    f0, _, confidence = librosa.pyin(
        audio,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C6"),
        sr=SAMPLE_RATE,
        frame_length=FRAME,
        hop_length=HOP,
    )
    rms = librosa.feature.rms(y=audio, frame_length=FRAME, hop_length=HOP)[0]
    level_db = 20 * np.log10(np.maximum(rms, 1e-10) / max(rms.max(), 1e-10))
    if rms.max() < 1e-4:  # digital silence has no peak worth comparing against
        level_db = np.full(len(rms), -200.0)
    return Frames(HOP / SAMPLE_RATE, 69 + 12 * np.log2(f0 / 440), confidence, level_db)
