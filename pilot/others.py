"""Models that aren't Claude: other companies' (with the user's own key for each) and Ollama's on this PC.

PC Pilot is written for Claude's API. `connect` gives it something that looks like Claude's client but talks to another
service, translating both ways, so the steps, the safety checks and the spending limits are the same for every model.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from types import SimpleNamespace as NS
from typing import Any

import requests

from .keystore import load_key

OPENROUTER = "https://openrouter.ai/api/v1"


class Problem(Exception):
    """Something the user should know, in plain words."""


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    url: str
    style: str  # how it talks: "responses", "chat" or "ollama"
    keys_page: str = ""
    maker: str = ""  # its name in OpenRouter's public price list


PROVIDERS = {p.id: p for p in (
    Provider("openai", "OpenAI", "https://api.openai.com/v1", "responses", "https://platform.openai.com/api-keys", "openai"),
    Provider("google", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "chat", "https://aistudio.google.com/apikey", "google"),
    Provider("openrouter", "OpenRouter", OPENROUTER, "chat", "https://openrouter.ai/settings/keys"),
    Provider("custom", "Another service", "", "chat"),
    Provider("ollama", "On this PC", "", "ollama"),
)}


def split(model_id: str) -> tuple[str, str]:
    """"openai:gpt-6.2-sol" -> ("openai", "gpt-6.2-sol"). Claude's own ids have no service in front."""
    service, _, name = model_id.partition(":")
    return (service, name) if name and service in PROVIDERS else ("", model_id)


def address(service: str, settings) -> str:
    url = {"custom": settings.custom_url, "ollama": settings.ollama_url}.get(service) or PROVIDERS[service].url
    return url.rstrip("/")


# --- what the tools look like to these models --------------------------------------------------------------------
def _f(name: str, about: str, required: str = "", /, **props) -> dict:
    kinds = {"i": {"type": "integer"}, "n": {"type": "number"}, "s": {"type": "string"}, "b": {"type": "boolean"}}
    return {"name": name, "description": about, "input_schema": {
        "type": "object", "properties": {k: kinds[v] if isinstance(v, str) else v for k, v in props.items()}, "required": required.split()}}


WAY = {"type": "string", "enum": ["up", "down", "left", "right"]}
VALUE = {"type": ["string", "boolean"], "description": "Text, an option's name, or true or false for a checkbox"}
SCREEN = [
    _f("screenshot", "Look at the screen."),
    _f("zoom", "Look closer at part of the screen.", "x0 y0 x1 y1", x0="i", y0="i", x1="i", y1="i"),
    _f("left_click", "Click at a point.", "x y", x="i", y="i"),
    _f("double_click", "Double-click at a point.", "x y", x="i", y="i"),
    _f("right_click", "Right-click at a point.", "x y", x="i", y="i"),
    _f("left_click_drag", "Drag from one point to another.", "x0 y0 x1 y1", x0="i", y0="i", x1="i", y1="i"),
    _f("scroll", "Scroll at a point. amount is in wheel clicks.", "x y direction", x="i", y="i", direction=WAY, amount="i"),
    _f("type", "Type text where the keyboard is.", "text", text="s"),
    _f("key", "Press a key or a shortcut, such as Return or ctrl+s.", "text", text="s"),
    _f("wait", "Wait some seconds.", "seconds", seconds="n"),
]
PAGE = [
    _f("navigate", 'Open a web address, or "back", "forward" or "reload".', "url", url="s"),
    _f("find", "Find buttons, links and fields by what they say. Gives refs.", "query", query="s"),
    _f("read_page", "List what is on the page, with refs.", "", only_controls="b"),
    _f("get_page_text", "Read the words on the page."),
    _f("left_click", "Click something by its ref, or at a point.", "", ref="s", x="i", y="i"),
    _f("double_click", "Double-click something by its ref, or at a point.", "", ref="s", x="i", y="i"),
    _f("form_input", "Fill in a field, tick a box or choose an option, by its ref.", "ref value", ref="s", value=VALUE),
    _f("type", "Type text where the keyboard is.", "text", text="s"),
    _f("key", "Press a key or a shortcut, such as Enter or ctrl+a.", "text", text="s"),
    _f("scroll", "Scroll the page.", "direction", direction=WAY, amount="i"),
    _f("left_click_drag", "Drag from one point to another.", "x0 y0 x1 y1", x0="i", y0="i", x1="i", y1="i"),
    _f("screenshot", "Look at the page."),
    _f("wait", "Wait some seconds.", "seconds", seconds="n"),
    _f("new_tab", "Open a tab."), _f("switch_tab", "Go to a tab.", "tab_id", tab_id="s"), _f("close_tab", "Close a tab.", "tab_id", tab_id="s"),
]
SETS = {"computer_toolset_20260801": ("computer", SCREEN), "browser_toolset_20260801": ("browser", PAGE)}


def _scaled(model: str) -> bool:
    """Some model families give positions on a 0 to 1000 scale, whatever the picture's size."""
    return any(x in model.lower() for x in ("qwen", "gemini"))


def _arguments(kit: str, name: str, a: dict, scaled: bool, view=(1280, 720)) -> dict:
    """These models' simple arguments -> the ones Claude's tools take."""
    kx, ky = (view[0] / 1000, view[1] / 1000) if scaled else (1, 1)
    px = lambda v: min(max(round(float(v) * kx), 0), view[0] - 1)
    py = lambda v: min(max(round(float(v) * ky), 0), view[1] - 1)
    a = dict(a)
    for x, y in (("x", "y"), ("x0", "y0"), ("x1", "y1")):  # small models sometimes put both numbers in the first one
        both = re.findall(r"-?\d+(?:\.\d+)?", str(a.get(x, "")))
        if len(both) == 2 and a.get(y) in (None, ""):
            a[x], a[y] = both
    out = dict(a)
    if name == "wait":
        return {"duration": a.get("seconds", 1)}
    if name == "read_page":
        return {"filter": "interactive"} if a.get("only_controls") else {}
    if "amount" in out or name == "scroll":
        out = {"scroll_direction": a.get("direction"), "scroll_amount": a.get("amount") or 3}
    pair = (lambda x, y: {"type": "coordinate", "x": px(x), "y": py(y)}) if kit == "browser" else (lambda x, y: [px(x), py(y)])
    spot = "target" if kit == "browser" else "coordinate"
    if name in ("zoom", "left_click_drag"):
        if name == "zoom":
            return {"region": [px(a["x0"]), py(a["y0"]), px(a["x1"]), py(a["y1"])]}
        return {("from" if kit == "browser" else "start_coordinate"): pair(a["x0"], a["y0"]), spot: pair(a["x1"], a["y1"])}
    if kit == "browser" and a.get("ref") and name != "read_page":
        out = {k: v for k, v in out.items() if k not in ("ref", "x", "y")} | {"target": {"type": "ref", "ref": str(a["ref"]).strip("[] ")}}
    elif a.get("x") is not None and a.get("y") is not None:
        out = {k: v for k, v in out.items() if k not in ("x", "y", "direction", "amount")} | {spot: pair(a["x"], a["y"])}
    elif kit == "computer" and name in ("left_click", "right_click", "double_click", "scroll"):
        out[spot] = "missing"  # so it is told, instead of clicking wherever the pointer happens to be
    elif kit == "browser" and name == "scroll":
        out["target"] = {"type": "coordinate", "x": view[0] // 2, "y": view[1] // 2}
    return out


# --- translating ------------------------------------------------------------------------------------------------
def _get(b, k, default=None):
    return b.get(k, default) if isinstance(b, dict) else getattr(b, k, default)


def _parts(content) -> tuple[str, list[str]]:
    """Any Claude-style content -> its words, and its pictures as base64."""
    if isinstance(content, str):
        return content, []
    words, pictures = [], []
    for b in content or []:
        kind = _get(b, "type")
        if kind == "text":
            words.append(_get(b, "text"))
        elif kind == "image":
            pictures.append(_get(b, "source")["data"])
        elif kind == "browser_state":
            words.append("Tabs: " + "; ".join(f"{t['tab_id']} {t['title']!r} {t['url']}{' (current)' if t.get('active') else ''}" for t in _get(b, "tabs")))
    return "\n".join(words), pictures


def flatten(messages: list, pictures_kept: int = 10 ** 6, words_kept: int = 10 ** 6) -> list[dict]:
    """Claude's messages -> a plain list of {"role", "text", "pictures", ...}. Tool results can't hold pictures everywhere, so
    those follow in a message of their own. Small models get only the newest pictures, and older results cut short."""
    out: list[dict] = []
    for m in messages:
        content = m["content"] if isinstance(m["content"], list) else [{"type": "text", "text": m["content"]}]
        if m["role"] == "assistant":
            raw = next((b.items for b in content if _get(b, "type") == "raw"), None)
            out.append({"role": "assistant", "raw": raw})
            continue
        extra: list = []
        for b in content:
            if _get(b, "type") == "tool_result":
                words, pictures = _parts(b.get("content"))
                out.append({"role": "tool", "id": b["tool_use_id"], "text": ("Error: " if b.get("is_error") else "") + (words or "OK"), "pictures": []})
                extra += [{"type": "image", "source": {"data": p}} for p in pictures]
            else:
                extra.append(b)
        if extra:
            words, pictures = _parts(extra)
            out.append({"role": "user", "text": words or "This is what it looks like now.", "pictures": pictures})
    left = pictures_kept
    for i, m in enumerate(reversed(out)):
        if m.get("pictures"):
            if left <= 0:
                m["text"] += "\n(An older picture was here.)"
            m["pictures"], left = m["pictures"][:max(left, 0)], left - len(m["pictures"])
        if m["role"] == "tool" and i > 6 and len(m["text"]) > words_kept:
            m["text"] = m["text"][:words_kept] + " …(cut short)"
    return out


class _Client:
    """Looks like Claude's client, as far as PC Pilot uses it."""

    def __init__(self, service: str, settings, session=None):
        self.p, self.url = PROVIDERS[service], address(service, settings)
        self.key = None if service == "ollama" else load_key(service)
        if not self.url:
            raise Problem("Add that service's address on the Models page first.")
        if service not in ("ollama", "custom") and not self.key:
            raise Problem(f"Add your {self.p.name} key on the Models page first.")
        self.http = session or requests.Session()
        self.beta = NS(messages=NS(create=self.create, stream=self.stream))

    def create(self, *, model: str, messages: list, max_tokens: int, system="", tools=(), **_claude_only) -> Any:
        name = split(model)[1]
        kits, functions = {}, []
        for t in tools:
            kit, members = SETS.get(t.get("type"), ("", [t]))
            for f in members:
                kits[f["name"]] = kits.get(f["name"], kit)
                functions.append(f)
        words = _parts(system)[0]
        if any(kits.values()):
            words += "\n\nPositions are " + ("on a scale from 0 to 1000 in both directions, from the top-left corner of the picture, whatever its size."
                                             if _scaled(name) else "in pixels, from the top-left corner of the picture.") + \
                " Write a short answer without calling a tool only when the whole job is finished."
        body, path, read = getattr(self, "_" + self.p.style)(name, messages, words, functions, max_tokens)
        said, calls, raw, usage, cut = read(self._post(path, body))
        blocks: list = [NS(type="raw", items=raw)]
        if said:
            blocks.append(NS(type="text", text=said))
        for i, (cid, tool, args) in enumerate(calls):
            kit = kits.get(tool, "")
            try:
                args = _arguments(kit, tool, args, _scaled(name)) if kit else args
            except (KeyError, TypeError, ValueError):
                args = {}  # the step itself will explain what is missing
            blocks.append(NS(type="tool_use", id=cid or f"call_{i}", name=tool, input=args, toolset_name=kit or None))
        return NS(content=blocks, model=model, usage=usage, stop_reason="tool_use" if calls else "max_tokens" if cut else "end_turn")

    def stream(self, **kw):
        """All at once, but in the shape of a stream."""
        resp = self.create(**kw)

        class Stream:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def __iter__(self):
                return iter([NS(type="content_block_stop", content_block=b) for b in resp.content])

            def get_final_message(self):
                return resp
        return Stream()

    def _post(self, path: str, body: dict, again: bool = True) -> dict:
        try:
            r = self.http.post(self.url + path, json=body, timeout=(10, 240), headers={"Authorization": f"Bearer {self.key}"} if self.key else {})
        except requests.RequestException as e:
            raise Problem("Ollama isn't running." if self.p.id == "ollama" else f"Couldn't reach {self.p.name}. Check your internet connection.") from e
        try:
            d = r.json()
        except ValueError:
            d = {}
        d = d[0] if isinstance(d, list) and d else d
        error = d.get("error") if isinstance(d, dict) else None
        if r.status_code < 400 and not error:
            return d
        if r.status_code >= 500 and again:  # often a one-off
            return self._post(path, body, again=False)
        said = str(error.get("message") if isinstance(error, dict) else error or r.reason)[:300]
        raise Problem({401: f"{self.p.name} didn't accept your key. Check it on the Models page.", 403: f"{self.p.name} won't allow that with this key: {said}",
                       402: f"Your {self.p.name} credits have run out.", 429: f"{self.p.name} is limiting requests, or your credits have run out: {said}",
                       }.get(r.status_code, f"{self.p.name} returned an error ({r.status_code}): {said}"))

    # Each of these gives (request body, path, how to read the answer). Reading gives (words, calls, what to send back, usage, cut off?).
    def _chat(self, model, messages, system, functions, most):
        out: list[dict] = [{"role": "system", "content": system}] if system else []
        for m in flatten(messages):
            if m["role"] == "assistant":
                out += m["raw"] or []
            elif m["role"] == "tool":
                out.append({"role": "tool", "tool_call_id": m["id"], "content": m["text"]})
            else:
                out.append({"role": "user", "content": [{"type": "text", "text": m["text"]}] +
                            [{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{p}"}} for p in m["pictures"]]})
        body = {"model": model, "messages": out, "max_tokens": min(most, 8000)}
        if functions:
            body["tools"] = [{"type": "function", "function": {"name": f["name"], "description": f["description"], "parameters": f["input_schema"]}} for f in functions]

        def read(d):
            choice = (d.get("choices") or [{}])[0]
            m = choice.get("message") or {}
            calls = [(c.get("id"), c["function"]["name"], _json(c["function"].get("arguments"))) for c in m.get("tool_calls") or []]
            u = d.get("usage") or {}
            old = (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
            keep = {k: v for k, v in m.items() if k in ("role", "content", "tool_calls", "reasoning_details") and v is not None}
            return m.get("content") or "", calls, [{"role": "assistant", "content": "", **keep}], _usage(u.get("prompt_tokens"), old, u.get("completion_tokens")), \
                choice.get("finish_reason") == "length"
        return body, "/chat/completions", read

    def _responses(self, model, messages, system, functions, most):
        out: list[dict] = []
        for m in flatten(messages):
            if m["role"] == "assistant":
                out += m["raw"] or []
            elif m["role"] == "tool":
                out.append({"type": "function_call_output", "call_id": m["id"], "output": m["text"]})
            else:
                out.append({"role": "user", "content": [{"type": "input_text", "text": m["text"]}] +
                            [{"type": "input_image", "image_url": f"data:image/png;base64,{p}", "detail": "high"} for p in m["pictures"]]})
        body = {"model": model, "input": out, "max_output_tokens": most, "store": False, "include": ["reasoning.encrypted_content"]}  # nothing is kept there
        if system:
            body["instructions"] = system
        if functions:
            body["tools"] = [{"type": "function", "name": f["name"], "description": f["description"], "parameters": f["input_schema"], "strict": False} for f in functions]

        def read(d):
            items = d.get("output") or []
            said = "\n".join(c.get("text", "") for i in items if i.get("type") == "message" for c in i.get("content") or [] if c.get("type") == "output_text")
            calls = [(i.get("call_id"), i["name"], _json(i.get("arguments"))) for i in items if i.get("type") == "function_call"]
            u = d.get("usage") or {}
            old = (u.get("input_tokens_details") or {}).get("cached_tokens") or 0
            return said, calls, items, _usage(u.get("input_tokens"), old, u.get("output_tokens")), d.get("status") == "incomplete"
        return body, "/responses", read

    def _ollama(self, model, messages, system, functions, most):
        out: list[dict] = [{"role": "system", "content": system}] if system else []
        for m in flatten(messages, pictures_kept=2, words_kept=1500):
            if m["role"] == "assistant":
                out += m["raw"] or []
            elif m["role"] == "tool":
                out.append({"role": "tool", "content": m["text"][:12000]})
            else:
                out.append({"role": "user", "content": m["text"], **({"images": m["pictures"]} if m["pictures"] else {})})
        body = {"model": model, "messages": out, "stream": False, "think": False, "keep_alive": "5m",
                "options": {"temperature": 0, "num_ctx": 24576, "num_predict": min(most, 4000)}}
        if functions:
            body["tools"] = [{"type": "function", "function": {"name": f["name"], "description": f["description"], "parameters": f["input_schema"]}} for f in functions]

        def read(d):
            m = d.get("message") or {}
            calls = [(None, c["function"]["name"], _json(c["function"].get("arguments"))) for c in m.get("tool_calls") or []]
            return m.get("content") or "", calls, [m], _usage(d.get("prompt_eval_count"), 0, d.get("eval_count")), d.get("done_reason") == "length"
        return body, "/api/chat", read


def _json(a) -> dict:
    if isinstance(a, str):
        try:
            a = json.loads(a or "{}")
        except ValueError:
            a = {}
    return a if isinstance(a, dict) else {}


def _usage(total, old, out):
    total, old = total or 0, old or 0
    return NS(input_tokens=max(total - old, 0), cache_read_input_tokens=old, cache_creation_input_tokens=0, output_tokens=out or 0)


def connect(service: str, settings) -> _Client:
    return _Client(service, settings)


# --- what there is to choose from -------------------------------------------------------------------------------
def _fetch(url: str, key: str | None = None) -> dict:
    r = requests.get(url, timeout=(6, 20), headers={"Authorization": f"Bearer {key}"} if key else {})
    if r.status_code in (400, 401, 403):
        raise Problem("The service didn't accept that key. Copy it again, or make a new one.")
    r.raise_for_status()
    return r.json()


def check_key(service: str, key: str, url: str = "") -> str | None:
    """Why this key can't be used, or None if it works. None of these requests cost anything."""
    p = PROVIDERS[service]
    try:
        _fetch(OPENROUTER + "/key" if service == "openrouter" else (url or p.url).rstrip("/") + "/models", key or None)
    except Problem as e:
        return str(e)
    except (requests.RequestException, ValueError):
        return f"Couldn't reach {p.name if service != 'custom' else 'that address'}. Check it and try again."
    return None


def price_list() -> dict[str, dict]:
    """Every model that can both see and use tools, with its price, from OpenRouter's public list."""
    out = {}
    for m in _fetch(OPENROUTER + "/models")["data"]:
        price = m.get("pricing") or {}
        if "tools" in (m.get("supported_parameters") or []) and "image" in ((m.get("architecture") or {}).get("input_modalities") or []) and not m["id"].startswith("~"):
            try:
                cost = [float(price.get(k) or 0) * 1e6 for k in ("prompt", "completion")]
                out[m["id"]] = {"label": m["name"].split(": ", 1)[-1], "price_in": cost[0], "price_out": cost[1],
                                "price_cache_read": float(price.get("input_cache_read") or 0) * 1e6 or cost[0]}
            except (TypeError, ValueError):
                continue
    return {k: v for k, v in out.items() if v["price_in"] >= 0 and v["price_out"] >= 0}


def available(service: str, settings, prices: dict[str, dict]) -> dict[str, dict]:
    """{model id: {"label", prices}} that this user could choose from one service."""
    p, key = PROVIDERS[service], load_key(service)
    if service == "openrouter":
        return {f"openrouter:{k}": v for k, v in prices.items()} if key else {}
    if service == "ollama":
        return {f"ollama:{n}": {"label": n, "price_in": 0.0, "price_out": 0.0, "price_cache_read": 0.0}
                for n, can in installed(address("ollama", settings)).items() if {"tools", "vision"} <= can}
    if not address(service, settings) or not (key or service == "custom"):
        return {}
    names = [str(m.get("id", "")).removeprefix("models/") for m in _fetch(address(service, settings) + "/models", key).get("data", [])]
    if service == "custom":  # nobody publishes what these can do, or cost
        return {f"custom:{n}": {"label": n} for n in names}
    return {f"{service}:{n}": prices[f"{p.maker}/{n}"] for n in names if f"{p.maker}/{n}" in prices}


def installed(url: str) -> dict[str, set]:
    """Ollama's models on this PC and what each can do, or {} if it isn't running."""
    try:
        names = [m["name"] for m in _fetch(url.rstrip("/") + "/api/tags").get("models", [])]
        out = {}
        for n in names:
            r = requests.post(url.rstrip("/") + "/api/show", json={"model": n}, timeout=5)
            out[n] = set(r.json().get("capabilities") or [])
        return out
    except (requests.RequestException, ValueError, KeyError, Problem):
        return {}
