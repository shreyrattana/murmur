"""Local speech-to-text with faster-whisper."""
import os
import site
import sys
import threading

import numpy as np

from .config import MODELS, log

HALLUCINATIONS = {
    "thank you", "thank you.", "thanks for watching", "thanks for watching!", "you",
    "bye", "bye.", "thank you so much for watching", "subtitles by the amara.org community",
}


def _add_cuda_dlls():
    roots = list(site.getsitepackages()) + [os.path.join(sys.prefix, "Lib", "site-packages")]
    for sp in roots:
        for sub in ("nvidia/cublas/bin", "nvidia/cudnn/bin", "nvidia/cuda_nvrtc/bin"):
            p = os.path.join(sp, sub)
            if os.path.isdir(p):
                try:
                    os.add_dll_directory(p)
                except Exception:
                    pass
                os.environ["PATH"] = p + os.pathsep + os.environ.get("PATH", "")


class Transcriber:
    def __init__(self, settings):
        self.settings = settings
        self.model = None
        self.device = None
        self.model_name = None
        self.error = None
        self.on_status = None
        self.ready = threading.Event()
        self._lock = threading.Lock()

    def load(self, on_status=None):
        """Load (or reload) the model. Safe to call from a worker thread."""
        self.ready.clear()
        self.error = None
        self.on_status = on_status
        name = self.settings["whisper_model"]
        if on_status:
            on_status(f"Loading {name}…")
        _add_cuda_dlls()
        from faster_whisper import WhisperModel

        pref = self.settings["device"]
        tries = [("cuda", "float16"), ("cpu", "int8")]
        if pref == "cpu":
            tries = [("cpu", "int8")]
        last = None
        with self._lock:
            self.model = None
            for dev, ct in tries:
                try:
                    m = WhisperModel(name, device=dev, compute_type=ct, download_root=MODELS)
                    segs, _ = m.transcribe(np.zeros(16000, dtype=np.float32), language="en", beam_size=1)
                    list(segs)  # forces the GPU libraries to load now, not on first use
                    self.model, self.device, self.model_name = m, dev, name
                    log.info("Whisper %s loaded on %s/%s", name, dev, ct)
                    break
                except Exception as e:
                    last = e
                    log.exception("Could not load %s on %s", name, dev)
        if self.model is None:
            self.error = str(last)
            if isinstance(last, MemoryError) or "out of memory" in self.error.lower():
                self.error = "not enough free memory. Close a big program, then try again"
            if on_status:
                on_status(f"Speech model failed: {self.error}")
        else:
            if on_status:
                on_status(f"{name} ready on {'GPU' if self.device == 'cuda' else 'CPU'}")
        self.ready.set()

    def transcribe(self, audio, vocab=None):
        self.ready.wait(timeout=600)
        if self.model is None:
            self.load(self.on_status)  # whatever stopped it before, such as a full memory, may have passed
        if self.model is None:
            raise RuntimeError(self.error or "Speech model not loaded")
        lang = self.settings["language"]
        kw = dict(
            language=None if lang == "auto" else lang,
            beam_size=5,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=800, speech_pad_ms=300),
            condition_on_previous_text=False,
            word_timestamps=True,
        )
        if vocab:
            kw["hotwords"] = ", ".join(vocab)
        with self._lock:
            segs, info = self.model.transcribe(audio, **kw)
            words = [w for s in segs for w in (s.words or [])]
        # Rebuild the text from timed words so real silences can be marked.
        plain, marked = [], []
        prev_end = None
        for w in words:
            token = w.word
            if prev_end is not None:
                gap = w.start - prev_end
                if gap >= 2.2:
                    marked.append(" [long pause]")
                elif gap >= 0.9:
                    marked.append(" [pause]")
            plain.append(token)
            marked.append(token)
            prev_end = w.end
        text = "".join(plain).strip()
        speech_s = len(audio) / 16000
        if text.lower() in HALLUCINATIONS and speech_s < 2.5:
            return {"text": "", "marked": ""}
        return {"text": text, "marked": "".join(marked).strip()}
