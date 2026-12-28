"""Reads explanations aloud with Kokoro, a natural voice that runs on this PC. Falls back to Windows' own voice."""
import itertools
import os
import queue
import re
import threading

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices

from .config import DATA, log

FOLDER = os.path.join(DATA, "voice")
MODEL, STYLES = (os.path.join(FOLDER, f) for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"))
RATE = 24000
VOICES = [
    ("af_heart", "Heart (warm, American)"),
    ("af_bella", "Bella (bright, American)"),
    ("am_michael", "Michael (calm, American)"),
    ("am_puck", "Puck (lively, American)"),
    ("bf_emma", "Emma (British)"),
    ("bm_george", "George (British)"),
    ("windows", "Windows voice (basic)"),
]
SAMPLE = "Hi! This is how I'll sound when I explain things."
UNLOAD_MS = 10 * 60 * 1000


def sentences(text):
    """Split into sentences, so the first one can start while the rest are prepared. Tiny ones are joined up."""
    out = []
    for s in re.split(r"(?<=[.!?])\s+", text.strip()):
        if out and len(out[-1]) < 25:
            out[-1] += " " + s
        elif s:
            out.append(s)
    return out


class WindowsVoice:
    """Windows' built-in voice, spoken without blocking. Calls on_done when a line finishes."""

    def __init__(self, on_done):
        self.on_done = on_done
        self.v = None
        try:
            import win32com.client
            self.v = win32com.client.Dispatch("SAPI.SpVoice")
            for tok in self.v.GetVoices():
                if "Zira" in tok.GetDescription():
                    self.v.Voice = tok
            self.v.Rate = 1
        except Exception:
            log.exception("voice unavailable")
        self.speaking = False
        self.timer = QTimer()
        self.timer.timeout.connect(self._poll)

    def say(self, text):
        if not self.v:
            QTimer.singleShot(int(1000 + 380 * len(text.split())), self.on_done)
            return
        self.v.Speak(text, 1 | 2)  # async, cut off whatever was playing
        self.speaking = True
        self.timer.start(120)

    def stop(self):
        was, self.speaking = self.speaking, False
        self.timer.stop()
        if self.v and was:
            try:
                self.v.Speak("", 1 | 2)
            except Exception:
                pass

    def _poll(self):
        try:
            done = self.v.Status.RunningState == 1
        except Exception:
            done = True
        if done and self.speaking:
            self.speaking = False
            self.timer.stop()
            self.on_done()


class Voice(QObject):
    """say() speaks a line and calls on_done when it ends. prepare() gets a coming line ready in the background."""
    _ready = Signal(int, bytes, bool)  # turn, sound, whether it is the last piece
    _failed = Signal(int, str)

    def __init__(self, on_done, settings):
        super().__init__()
        self.on_done, self.settings = on_done, settings
        self.basic = WindowsVoice(on_done)
        self.model = None
        self.broken = False
        self.turn = 0  # goes up with every say() and stop(), so late sound is dropped
        self.cache = {}
        self.jobs, self.order = queue.PriorityQueue(), itertools.count()
        self.waiting, self.sink, self.buffer = [], None, None
        self._ready.connect(self._got)
        self._failed.connect(self._use_basic)
        self.unload = QTimer(self)
        self.unload.setSingleShot(True)
        self.unload.timeout.connect(lambda: self._add(2, "unload"))
        self.thread = None

    # --- asked for by the board (main thread) ---
    def say(self, text):
        self.stop()
        if self._natural():
            self._add(0, "say", self.turn, text, self.settings["voice"])
        else:
            self.basic.say(text)

    def prepare(self, text):
        if self._natural():
            for s in sentences(text):
                self._add(1, "prepare", s, self.settings["voice"])

    def warm_up(self):
        """Load the voice now, because something will be said soon."""
        if self._natural():
            self._add(1, "prepare", "Ready.", self.settings["voice"])

    def stop(self):
        self.turn += 1
        self.waiting.clear()
        self._silence()
        self.basic.stop()

    def _natural(self):
        return not self.broken and self.settings["voice"] != "windows" and os.path.exists(MODEL) and os.path.exists(STYLES)

    def _add(self, urgency, *job):
        self.jobs.put((urgency, next(self.order), job))
        if job[0] != "unload":
            self.unload.start(UNLOAD_MS)
        if self.thread is None:
            self.thread = threading.Thread(target=self._work, daemon=True)
            self.thread.start()

    # --- making the sound (own thread) ---
    def _work(self):
        while True:
            _, _, (kind, *a) = self.jobs.get()
            turn = a[0] if kind == "say" else 0
            try:
                if kind == "unload":
                    self.model = None
                    self.cache.clear()
                elif kind == "prepare":
                    self._sound(*a)
                elif turn == self.turn:
                    parts = sentences(a[1]) or [a[1]]
                    for i, s in enumerate(parts):
                        sound = self._sound(s, a[2])
                        if turn != self.turn:
                            break
                        self._ready.emit(turn, sound, i == len(parts) - 1)
            except Exception:
                log.exception("natural voice failed, using the Windows voice")
                self.broken = True
                if kind == "say":
                    self._failed.emit(turn, a[1])

    def _sound(self, text, name):
        key = (name, text)
        if key not in self.cache:
            if self.model is None:
                self.model = self._load()
            import numpy as np
            wave, _ = self.model.create(text, voice=name, speed=1.0, lang="en-gb" if name.startswith("b") else "en-us")
            quiet = np.zeros(int(RATE * 0.16), np.float32)  # a breath between sentences
            pcm = (np.clip(np.concatenate([np.asarray(wave, np.float32).ravel(), quiet]), -1, 1) * 32767).astype("<i2")
            while len(self.cache) >= 60:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = pcm.tobytes()
        return self.cache[key]

    @staticmethod
    def _load():
        import onnxruntime as ort
        from kokoro_onnx import Kokoro
        o = ort.SessionOptions()
        o.intra_op_num_threads = max(2, min(8, (os.cpu_count() or 4) // 2))  # leave room for everything else
        return Kokoro.from_session(ort.InferenceSession(MODEL, o, providers=["CPUExecutionProvider"]), STYLES)

    # --- playing it (main thread) ---
    def _got(self, turn, sound, last):
        if turn == self.turn:
            self.waiting.append((turn, sound, last))
            if self.sink is None:
                self._next()

    def _next(self):
        self._silence()
        if not self.waiting:
            return
        turn, sound, last = self.waiting.pop(0)
        f = QAudioFormat()
        f.setSampleRate(RATE)
        f.setChannelCount(1)
        f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self.buffer = QBuffer(self)
        self.buffer.setData(QByteArray(sound))
        self.buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self.sink = QAudioSink(QMediaDevices.defaultAudioOutput(), f, self)  # whatever is the speaker right now
        self.sink.stateChanged.connect(lambda state, t=turn, end=last: self._state(state, t, end))
        self.sink.start(self.buffer)

    def _state(self, state, turn, last):
        if turn != self.turn or self.sink is None:
            return
        bad = state == QAudio.State.StoppedState and self.sink.error() != QAudio.Error.NoError
        if state != QAudio.State.IdleState and not bad:
            return
        if bad:
            log.warning("couldn't play the voice: %s", self.sink.error())
        QTimer.singleShot(0, lambda: self._ended(turn, last))

    def _ended(self, turn, last):
        if turn != self.turn or self.sink is None:
            return
        self._silence()
        self.on_done() if last else self._next()

    def _silence(self):
        sink, self.sink = self.sink, None
        if sink:
            sink.stop()
            sink.deleteLater()
        if self.buffer:
            self.buffer.close()
            self.buffer.deleteLater()
            self.buffer = None

    def _use_basic(self, turn, text):
        if turn == self.turn:
            self.basic.say(text)
