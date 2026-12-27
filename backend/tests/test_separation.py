import numpy as np
import pytest
import soundfile as sf
import torch

from app import separation
from synth import sing


def write_master(path, seconds):
    voice = sing([(60, seconds / 2), (64, seconds / 2)], sample_rate=44100, vibrato_semitones=.3)
    noise = np.random.default_rng(0).normal(0, .02, (len(voice), 2))
    sf.write(path, voice[:, None] + noise, 44100)
    return len(voice)


def test_out_of_memory_retries_on_cpu(tmp_path, monkeypatch):
    length = write_master(tmp_path / "m.flac", 1.0)
    tried = []

    def run(audio, device):
        tried.append(device)
        if device == "cuda":
            raise torch.cuda.OutOfMemoryError("full")
        # Shorter than the master, and loud enough to clip if left alone.
        return torch.full((2, length - 10), 1.5), torch.full((2, length - 10), 0.5)

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(separation, "_run", run)
    separation.separate(tmp_path / "m.flac", tmp_path / "v.flac", tmp_path / "i.flac")

    assert tried == ["cuda", "cpu"]
    vocals, rate = sf.read(tmp_path / "v.flac")
    instrumental, _ = sf.read(tmp_path / "i.flac")
    assert rate == 44100 and len(vocals) == len(instrumental) == length
    assert vocals[0, 0] / instrumental[0, 0] == pytest.approx(3, rel=.01)  # balance kept


@pytest.mark.slow
def test_real_separation_keeps_timeline(tmp_path):
    length = write_master(tmp_path / "m.flac", 5.0)
    separation.separate(tmp_path / "m.flac", tmp_path / "v.flac", tmp_path / "i.flac")
    outputs = [sf.read(tmp_path / name) for name in ("v.flac", "i.flac")]
    for audio, rate in outputs:
        assert rate == 44100 and audio.shape == (length, 2)
    total = outputs[0][0] + outputs[1][0]
    assert np.isfinite(total).all() and np.abs(total).max() > .05

    voice = sing([(60, 2.5), (64, 2.5)], sample_rate=44100, vibrato_semitones=.3)
    in_vocals, in_instrumental = (abs(np.corrcoef(audio[:, 0], voice)[0, 1]) for audio, _ in outputs)
    assert in_vocals > .9 and in_vocals > in_instrumental
