import shutil

import pytest
import soundfile as sf


from synth import sing


@pytest.fixture
def wav(tmp_path):
    """Two seconds of clear melody."""
    path = tmp_path / "in.wav"
    sf.write(path, sing([(60, 1.0), (64, 1.0)]), 22050)
    return path


@pytest.fixture
def separations(monkeypatch):
    """Replaces Demucs: the 'vocals' are the whole song. Returns the calls made."""
    calls = []

    def separate(master, vocals, instrumental):
        calls.append(master)
        shutil.copy(master, vocals)
        shutil.copy(master, instrumental)

    monkeypatch.setattr("app.pipeline.separate", separate)
    return calls
