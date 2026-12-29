"""Getting the free parts Murmur can use: Ollama and its models, the speech model, and the natural voice."""
import hashlib
import json
import os
import shutil
import subprocess
import time

import requests

from .config import MODELS, log

LOOKUP_MODELS = [  # for free background look-ups: (name, GB to download, graphics memory it wants)
    ("qwen3.5:4b", 3.3, 6),
    ("qwen3.5:9b", 6.6, 11),
    ("qwen3.5:27b", 17.5, 23),
]
CLEANUP_MODELS = [("qwen2.5:3b-instruct", 1.9, 0), ("qwen2.5:7b-instruct", 4.7, 7.5), ("qwen2.5:14b-instruct", 9.0, 15)]
OLLAMA_PAGE = "https://ollama.com/download/windows"
AI_MODELS = [
    ("qwen2.5:7b-instruct", "Best", "4.7 GB. Needs a graphics card with about 8 GB of memory to be quick."),
    ("qwen2.5:3b-instruct", "Light", "1.9 GB. Quicker on small PCs and laptops, but makes more mistakes."),
]
SPEECH_GB = {"large-v3-turbo": 1.62, "distil-large-v3": 1.52, "small.en": 0.49, "base.en": 0.15}
VOICE_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
VOICE_FILES = {  # name: (bytes, sha256)
    "kokoro-v1.0.onnx": (325532387, "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"),
    "voices-v1.0.bin": (28214398, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
}
NO_WINDOW = 0x08000000


class Cancelled(Exception):
    pass


# --- this PC --------------------------------------------------------------------------------------------------
def nvidia_gb():
    """Memory of the biggest NVIDIA graphics card, or 0."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True,
                             text=True, timeout=10, creationflags=NO_WINDOW).stdout
        return max((float(x) for x in out.split() if x.strip()), default=0) / 1024
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


def has_gpu_speech():
    """The installer adds NVIDIA's libraries only on PCs that can use them."""
    import importlib.util
    try:
        return importlib.util.find_spec("nvidia.cublas") is not None and nvidia_gb() >= 4
    except ModuleNotFoundError:
        return False


def suggested_speech():
    return "large-v3-turbo" if has_gpu_speech() else "small.en"


def suggested(models, memory):
    """The biggest of these that fits a graphics card with this much memory, or None."""
    return next((name for name, _, wants in reversed(models) if memory >= wants), None)


def size_of(name):
    return next((gb for n, gb, _ in LOOKUP_MODELS + CLEANUP_MODELS if n == name), None)


def suggested_ai():
    return AI_MODELS[0][0] if nvidia_gb() >= 7.5 else AI_MODELS[1][0]


def free_gb(path):
    return shutil.disk_usage(path).free / 1e9


# --- Ollama ---------------------------------------------------------------------------------------------------
def ollama_exe():
    """Where Ollama is. Right after installing, it isn't on this program's PATH yet."""
    usual = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return shutil.which("ollama") or (usual if os.path.exists(usual) else None)


def ollama_models(url):
    """Installed model names, or None if Ollama isn't answering."""
    try:
        return [m["name"] for m in requests.get(url.rstrip("/") + "/api/tags", timeout=1.5).json().get("models", [])]
    except (requests.RequestException, ValueError):
        return None


def start_ollama(url, wait=10):
    """Start Ollama if it's installed but not running. Returns its models, or None."""
    names = ollama_models(url)
    exe = ollama_exe()
    if names is None and exe:
        subprocess.Popen([exe, "serve"], creationflags=NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + wait
        while names is None and time.monotonic() < end:
            time.sleep(0.25)
            names = ollama_models(url)
    return names


def pull(url, model, progress, stopped=lambda: False):
    """Download a model through Ollama. progress(fraction from 0 to 1)."""
    parts = {}
    with requests.post(url.rstrip("/") + "/api/pull", json={"model": model}, stream=True, timeout=(10, 120)) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if stopped():
                raise Cancelled
            if not line:
                continue
            d = json.loads(line)
            if d.get("error"):
                raise RuntimeError(d["error"])
            if d.get("total"):
                parts[d.get("digest")] = (d.get("completed", 0), d["total"])
                progress(sum(a for a, _ in parts.values()) / sum(b for _, b in parts.values()))
            if d.get("status") == "success":
                return
    raise RuntimeError("The download stopped early.")


# --- the speech model -----------------------------------------------------------------------------------------
def _speech_folder(name):
    from faster_whisper.utils import _MODELS
    return os.path.join(MODELS, "models--" + _MODELS.get(name, name).replace("/", "--"))


def _size(folder):
    total = 0
    for base, _, files in os.walk(os.path.join(folder, "blobs")):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(base, f))
            except OSError:
                pass
    if total == 0:  # without permission to make links, Windows keeps the files here instead
        for base, _, files in os.walk(os.path.join(folder, "snapshots")):
            total += sum(os.path.getsize(os.path.join(base, f)) for f in files if os.path.exists(os.path.join(base, f)))
    return total


def speech_progress(name):
    """How much of a speech model is on this PC, from 0 to 1."""
    return min(1.0, _size(_speech_folder(name)) / 1e9 / SPEECH_GB.get(name, 1.6))


def speech_installed(name):
    return speech_progress(name) > 0.97


# --- the natural voice ----------------------------------------------------------------------------------------
def voice_folder():
    from .voice import FOLDER
    return FOLDER


def has_voice():
    return all(os.path.exists(os.path.join(voice_folder(), f)) for f in VOICE_FILES)


def get_voice(progress, stopped=lambda: False):
    """Download the voice files and check they are exactly the ones expected."""
    folder = voice_folder()
    os.makedirs(folder, exist_ok=True)
    total, before = sum(size for size, _ in VOICE_FILES.values()), 0
    for name, (size, sha) in VOICE_FILES.items():
        path, part = os.path.join(folder, name), os.path.join(folder, name + ".part")
        if not os.path.exists(path):
            digest, done = hashlib.sha256(), 0
            try:
                with requests.get(VOICE_URL + name, stream=True, timeout=(10, 60)) as r, open(part, "wb") as f:
                    r.raise_for_status()
                    for chunk in r.iter_content(1 << 20):
                        if stopped():
                            raise Cancelled
                        f.write(chunk)
                        digest.update(chunk)
                        done += len(chunk)
                        progress((before + done) / total)
                if digest.hexdigest() != sha:
                    raise RuntimeError("The voice file didn't arrive intact. Try again.")
                os.replace(part, path)
            finally:
                if os.path.exists(part):
                    os.remove(part)
        before += size
        progress(before / total)
    log.info("natural voice installed")


# --- the Claude key -------------------------------------------------------------------------------------------
def check_key(key):
    """Why this key can't be used, or None if Claude accepts it. Listing models is free."""
    import anthropic
    if not key.startswith("sk-ant-"):
        return "That doesn't look like a Claude API key. They start with sk-ant-."
    try:
        anthropic.Anthropic(api_key=key, timeout=20, max_retries=1).models.list(limit=1)
    except anthropic.AuthenticationError:
        return "Claude didn't accept that key. Copy it again, or make a new one."
    except anthropic.APIConnectionError:
        return "Couldn't reach Claude. Check your internet connection and try again."
    except anthropic.APIStatusError as e:
        return f"Claude answered with an error ({e.status_code}). Try again in a minute."
    return None
