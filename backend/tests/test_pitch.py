import numpy as np
import pytest
import torch

from app import pitch
from app.pitch import detect_pitch
from synth import sing


@pytest.mark.parametrize("note", [40, 60, 76])
def test_steady_note(note):
    f = detect_pitch(sing([(note, 1.0)]), 22050)
    voiced = f.midi[~np.isnan(f.midi)]
    assert len(voiced) > 0.8 * len(f.midi)
    assert abs(np.median(voiced) - note) < 0.5


def test_silence_is_unvoiced():
    f = detect_pitch(np.zeros(22050, dtype=np.float32), 22050)
    assert np.isnan(f.midi).all() and np.isfinite(f.level_db).all()


def test_hop_is_independent_of_input_rate():
    f = detect_pitch(sing([(60, 1.0)], sample_rate=44100), 44100)
    assert f.hop_seconds == pytest.approx(0.01)
    assert len(f.midi) == len(f.confidence) == len(f.level_db)


def test_out_of_memory_retries_on_cpu(monkeypatch):
    tried = []

    def predict(audio, device):
        tried.append(device)
        if device == "cuda":
            raise torch.cuda.OutOfMemoryError("full")
        return np.full(101, 440.0), np.full(101, 0.9)

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(pitch, "_predict", predict)
    f = detect_pitch(sing([(69, 1.0)]), 22050)
    assert tried == ["cuda", "cpu"]
    assert np.nanmedian(f.midi) == 69


def test_same_audio_always_gives_the_same_pitch():
    audio = sing([(60, 1.0)], vibrato_semitones=.5)
    np.testing.assert_array_equal(detect_pitch(audio, 22050).midi, detect_pitch(audio, 22050).midi)
