"""Splits a song into vocals and everything else, using Demucs."""
import logging
from pathlib import Path

import numpy as np
import soundfile as sf

log = logging.getLogger(__name__)


def separate(master: Path, vocals: Path, instrumental: Path) -> None:
    import torch  # slow to import, so the server starts without it

    audio, sample_rate = sf.read(master, dtype="float32")
    wav = torch.from_numpy(audio.T)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    try:
        stems = _run(wav, device)
    except torch.cuda.OutOfMemoryError:
        log.warning("Not enough GPU memory, separating on the CPU instead")
        stems = None  # retried outside the handler so the failed run's memory is freed
    if stems is None:
        torch.cuda.empty_cache()
        stems = _run(wav, "cpu")

    stems = [_fit(stem.cpu().numpy().T, len(audio)) for stem in stems]
    # One factor for both, so they still add up to the song.
    scale = 1 / max(1.0, *(float(np.abs(stem).max()) for stem in stems))
    for stem, path in zip(stems, (vocals, instrumental)):
        sf.write(path, stem * scale, sample_rate)


def _run(wav, device: str):
    from demucs.api import Separator

    separator = Separator(model="htdemucs", device=device)
    _, stems = separator.separate_tensor(wav, separator.samplerate)
    vocals = stems.pop("vocals")
    return vocals, sum(stems.values())


def _fit(stem: np.ndarray, length: int) -> np.ndarray:
    return np.pad(stem[:length], ((0, max(0, length - len(stem))), (0, 0)))
