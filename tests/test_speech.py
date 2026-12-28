"""Loading the speech model, without the real one."""
import sys
import types

import numpy as np
import pytest

from app.config import DEFAULTS
from app.transcriber import Transcriber


@pytest.fixture
def speech(monkeypatch):
    world = types.SimpleNamespace(error=None, tries=[])

    class Model:
        def __init__(self, name, device, **_):
            world.tries.append(device)
            if world.error:
                raise world.error

        def transcribe(self, audio, **_):
            return [types.SimpleNamespace(words=[types.SimpleNamespace(word=" hello", start=0, end=1)])], None
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    return Transcriber(dict(DEFAULTS)), world


def test_it_recovers_after_running_out_of_memory(speech):
    t, world = speech
    world.error, said = MemoryError("bad allocation"), []
    t.load(said.append)
    assert "failed: not enough free memory" in said[-1] and world.tries == ["cuda", "cpu"]
    with pytest.raises(RuntimeError, match="not enough free memory"):
        t.transcribe(np.zeros(16000, np.float32))  # still full
    world.error = None  # the user closed something big
    assert t.transcribe(np.zeros(16000, np.float32))["text"] == "hello"
    assert said[-1] == "large-v3-turbo ready on GPU"  # and the red dot goes away


def test_it_does_not_reload_when_it_works(speech):
    t, world = speech
    t.load()
    t.transcribe(np.zeros(16000, np.float32))
    assert world.tries == ["cuda"]
