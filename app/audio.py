"""Microphone capture and small UI sounds."""
import collections
import math
import os
import struct
import threading
import time
import wave

import numpy as np
import sounddevice as sd

from .config import SOUNDS, log

SR = 16000


def input_devices():
    """(index, name) for each input device, using the MME host API so names aren't repeated."""
    out = []
    try:
        apis = sd.query_hostapis()
        mme = next((i for i, a in enumerate(apis) if "MME" in a["name"]), None)
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and (mme is None or d["hostapi"] == mme):
                if "Microsoft Sound Mapper" in d["name"]:
                    continue
                out.append((i, d["name"]))
    except Exception:
        log.exception("Could not list audio devices")
    return out


def _resample(x, sr):
    if sr == SR or len(x) == 0:
        return x
    if sr % SR == 0:
        k = sr // SR
        n = len(x) // k * k
        return x[:n].reshape(-1, k).mean(axis=1)
    t_old = np.arange(len(x)) / sr
    t_new = np.arange(int(len(x) * SR / sr)) / SR
    return np.interp(t_new, t_old, x).astype(np.float32)


class Recorder:
    def __init__(self):
        self._chunks = []
        self._lock = threading.Lock()
        self._stream = None
        self._rate = SR
        self.levels = collections.deque(maxlen=96)
        self.started_at = 0.0

    def start(self, device=None):
        self.stop()
        self._chunks = []
        self.levels.clear()
        last_err = None
        for rate in (SR, None):
            try:
                if rate is None:
                    rate = int(sd.query_devices(device, "input")["default_samplerate"])
                self._stream = sd.InputStream(
                    samplerate=rate, channels=1, dtype="float32", device=device,
                    blocksize=int(rate * 0.03), callback=self._cb,
                )
                self._rate = rate
                self._stream.start()
                self.started_at = time.time()
                return
            except Exception as e:  # device may not take 16 kHz; retry at its own rate
                last_err = e
                self._stream = None
        raise RuntimeError(f"Microphone could not start: {last_err}")

    def _cb(self, indata, frames, t, status):
        mono = indata[:, 0].copy()
        with self._lock:
            self._chunks.append(mono)
        rms = float(np.sqrt(np.mean(mono * mono)) + 1e-9)
        self.levels.append(rms)

    def forget(self):
        """Drop what was heard so far. The setup's level meter only needs the loudness."""
        with self._lock:
            self._chunks = []

    @property
    def active(self):
        return self._stream is not None

    def stop(self):
        if self._stream is None:
            return np.zeros(0, dtype=np.float32)
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:
            log.exception("stopping stream")
        self._stream = None
        with self._lock:
            audio = np.concatenate(self._chunks) if self._chunks else np.zeros(0, dtype=np.float32)
            self._chunks = []
        test_wav = os.environ.get("MURMUR_TEST_WAV")  # developer testing: use a clip instead of the mic
        if test_wav:
            with wave.open(test_wav) as w:
                sr = w.getframerate()
                pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
            return _resample(pcm, sr).astype(np.float32)
        return _resample(audio, self._rate).astype(np.float32)


# ---------------------------------------------------------------- sounds
def _write_tone(path, freqs, dur=0.07, vol=0.16):
    rate = 44100
    frames = []
    seg = dur / len(freqs)
    for f in freqs:
        n = int(rate * seg)
        for i in range(n):
            t = i / rate
            env = min(1.0, i / (rate * 0.006)) * math.exp(-4.5 * i / n)
            frames.append(vol * env * math.sin(2 * math.pi * f * t))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(s * 32767)) for s in frames))


SOUND_FILES = {
    "start": ([587.3, 880.0], 0.11),
    "stop": ([880.0, 587.3], 0.11),
    "lock": ([587.3, 740.0, 880.0], 0.15),
    "error": ([233.1, 196.0], 0.18),
}


def ensure_sounds():
    for name, (freqs, dur) in SOUND_FILES.items():
        p = os.path.join(SOUNDS, name + ".wav")
        if not os.path.exists(p):
            _write_tone(p, freqs, dur)


def play(name):
    try:
        import winsound
        winsound.PlaySound(os.path.join(SOUNDS, name + ".wav"),
                           winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        pass
