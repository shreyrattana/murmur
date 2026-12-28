"""Voice agent: turns a spoken request into a plan of actions with the local LLM, then runs it."""
import datetime
import json
import re
import time

import requests

from . import actions
from .config import log

TOOLS = """open_app(name)                     open an installed program, e.g. "Spotify", "Discord", "Notepad"
switch_to(app)                     bring an already open app to the front (opens it if it isn't running)
open_url(url)                      open a website, or an app link like spotify:collection:tracks, steam://open/games, ms-settings:
web_search(query, site)            site is one of google, youtube, images, maps, amazon, reddit, github, wikipedia, spotify
compose_email(to, subject, body)   open a new email draft with the text written for the user (it is never sent)
media(action)                      play_pause | next | previous | stop | mute
set_volume(percent)                set the system volume to 0-100
change_volume(amount)              e.g. 20 for louder, -20 for quieter
window(action, app)                minimize | maximize | restore | snap_left | snap_right | close | show_desktop. Leave app empty for the current window.
open_settings(page)                a Windows settings page: bluetooth, wifi, display, sound, notifications, battery, wallpaper, updates, mouse, microphone, ...
system(action)                     lock | screenshot | task_manager | sleep | restart | shutdown
open_folder(name)                  desktop, downloads, documents, pictures, videos, music, or a folder by name
find_files(query, folder)          search for files by name (folder is optional)
create_folder(name, location)      make a new folder (location defaults to desktop)
type_text(text)                    type text at the cursor in the current app. You write the full text.
press_keys(keys)                   a keyboard shortcut, e.g. "ctrl+s", "ctrl+t", "ctrl+shift+n", "f5", "enter"
click(target, app)                 click a button, link, tab or menu item by the words written on it, in the current app (or the named app)
wait(seconds)                      pause before the next step (pages and apps take a moment to open)
set_timer(minutes, label)          a countdown that alerts the user
explain(topic)                     teach it visually on screen: a 3D model that comes apart, a physics simulation, worked maths, or a diagram
say(text)                          tell the user something: an answer to a question, or why something can't be done"""

SYSTEM = f"""You are the voice assistant built into the user's Windows PC. The user holds a key and says what they want done.
Turn the request into a short plan of tool calls. Available tools:

{TOOLS}

Reply with JSON only, in this exact shape:
{{"steps": [{{"tool": "tool_name", "args": {{...}}}}], "reply": "a very short status for the user, past tense, max 8 words"}}

Rules:
- Use the fewest steps that get it done. Only use the tools above, with the argument names shown.
- Prefer direct links and searches over clicking around (e.g. web_search with site youtube, or open_url to a known page).
- When the user asks to explain, teach, show how something works, solve a problem or equation, or "explain this", use explain. That draws it on screen.
- For a quick fact or a simple sum, use say. If it needs live info (weather, news, prices, scores), use web_search.
- When writing text for the user (emails, messages, posts), write it fully and naturally in their voice.
- "this", "here", "it" refer to the app in front, given as context.
- If the request can't be done with these tools, use say to explain in one short sentence.
- Never invent email addresses. If no address was spoken, leave "to" empty.
- Never invent IDs or links you aren't sure of (playlist IDs, video IDs, file paths). For websites use their plain address, e.g. gmail = https://mail.google.com, youtube = https://www.youtube.com, chatgpt = https://chatgpt.com.
- To play music on Spotify without a specific song, open spotify:collection:tracks and click Play. For a specific song, artist or playlist, use web_search with site spotify.
- In chat apps (Discord, WhatsApp, Slack, Teams), sending a message is press_keys "enter".
- Do only what was asked. Never add extra steps like signing in, accepting cookies, scrolling or clicking things the user didn't mention.
- Always include at least one step. Answers go in a say step."""

EXAMPLES = [
    ("open spotify and play my liked songs", {"steps": [
        {"tool": "open_url", "args": {"url": "spotify:collection:tracks"}}, {"tool": "wait", "args": {"seconds": 3}},
        {"tool": "click", "args": {"target": "Play", "app": "Spotify"}}], "reply": "Playing your Liked Songs"}),
    ("search youtube for lofi beats to study to", {"steps": [
        {"tool": "web_search", "args": {"query": "lofi beats to study to", "site": "youtube"}}],
        "reply": "Searched YouTube"}),
    ("put chrome on the left and vs code on the right", {"steps": [
        {"tool": "window", "args": {"action": "snap_left", "app": "chrome"}},
        {"tool": "window", "args": {"action": "snap_right", "app": "vs code"}}], "reply": "Arranged your windows"}),
    ("write an email to sam@gmail.com saying I'll be about 20 minutes late to the meeting tomorrow", {"steps": [
        {"tool": "compose_email", "args": {"to": "sam@gmail.com", "subject": "Running late tomorrow",
                                           "body": "Hi Sam,\n\nJust a heads up that I'll be about 20 minutes late to the meeting tomorrow. Sorry about that!\n\nThanks"}}],
        "reply": "Drafted the email"}),
    ("turn the volume down to like 20", {"steps": [{"tool": "set_volume", "args": {"percent": 20}}],
                                         "reply": "Volume at 20%"}),
    ("click export", {"steps": [{"tool": "click", "args": {"target": "Export"}}], "reply": "Clicked Export"}),
    ("explain how a car engine works", {"steps": [{"tool": "explain", "args": {"topic": "how a car engine works"}}],
                                        "reply": "Explaining"}),
    ("explain this", {"steps": [{"tool": "explain", "args": {"topic": "the selected text"}}], "reply": "Explaining"}),
    ("solve x squared minus 5x plus 6 equals 0", {"steps": [{"tool": "explain", "args": {"topic": "solve x^2 - 5x + 6 = 0"}}],
                                                  "reply": "Working it out"}),
    ("what's 18 percent of 240", {"steps": [{"tool": "say", "args": {"text": "18% of 240 is 43.2"}}],
                                  "reply": "43.2"}),
    ("set a timer for 10 minutes for the pasta", {"steps": [
        {"tool": "set_timer", "args": {"minutes": 10, "label": "Pasta"}}], "reply": "Timer set for 10 minutes"}),
    ("save this and open a new tab", {"steps": [
        {"tool": "press_keys", "args": {"keys": "ctrl+s"}}, {"tool": "press_keys", "args": {"keys": "ctrl+t"}}],
        "reply": "Saved and opened a new tab"}),
    ("open notepad and write a shopping list with eggs milk and bread", {"steps": [
        {"tool": "open_app", "args": {"name": "Notepad"}},
        {"tool": "type_text", "args": {"text": "Shopping list\n- Eggs\n- Milk\n- Bread"}}],
        "reply": "Wrote your shopping list"}),
    ("reply saying sounds good, see you at 5", {"steps": [
        {"tool": "type_text", "args": {"text": "Sounds good, see you at 5!"}},
        {"tool": "press_keys", "args": {"keys": "enter"}}], "reply": "Replied"}),
    ("go to gmail", {"steps": [{"tool": "open_url", "args": {"url": "https://mail.google.com"}}],
                     "reply": "Opened Gmail"}),
    ("play blinding lights on spotify", {"steps": [
        {"tool": "web_search", "args": {"query": "Blinding Lights", "site": "spotify"}}],
        "reply": "Found it on Spotify"}),
    ("what's the weather like", {"steps": [{"tool": "web_search", "args": {"query": "weather today", "site": "google"}}],
                                 "reply": "Looked up the weather"}),
]

OPENERS = {"open_app", "open_url", "switch_to", "web_search", "compose_email", "open_folder", "open_settings"}


class Agent:
    def __init__(self, settings, polisher):
        self.settings = settings
        self.polisher = polisher

    def plan(self, request, ctx):
        now = datetime.datetime.now().strftime("%A %d %B %Y, %I:%M %p")
        context = f"Context: the app in front is {ctx.get('app') or 'the desktop'}" \
                  f" (window title: {ctx.get('title', '')[:80]!r}). It is {now}."
        msgs = [{"role": "system", "content": SYSTEM}]
        for said, plan in EXAMPLES:
            msgs.append({"role": "user", "content": f"Context: the app in front is Chrome.\nRequest: {said}"})
            msgs.append({"role": "assistant", "content": json.dumps(plan)})
        msgs.append({"role": "user", "content": f"{context}\nRequest: {request}"})
        r = requests.post(self.polisher.url + "/api/chat", json={
            "model": self.settings["ollama_model"], "messages": msgs, "stream": False, "format": "json",
            "keep_alive": self.settings["ollama_keep_alive"],
            "options": {"temperature": 0, "num_predict": 700, "num_ctx": 6144},
        }, timeout=90)
        r.raise_for_status()
        raw = r.json()["message"]["content"]
        try:
            plan = json.loads(raw)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", raw, re.S)
            plan = json.loads(m.group(0)) if m else {"steps": []}
        steps = [s for s in plan.get("steps", []) if isinstance(s, dict) and s.get("tool")]
        steps = [s for s in steps if not (s["tool"] == "click" and re.match(
            r"(?i)^\s*(this|that|it|here|the message|this message)\b", str((s.get("args") or {}).get("target", ""))))]
        if not steps and plan.get("reply"):
            steps = [{"tool": "say", "args": {"text": str(plan["reply"])}}]
        log.info("agent plan: %s", [s["tool"] for s in steps])  # what people say stays out of the log
        return steps, str(plan.get("reply", "")).strip()

    # ----------------------------------------------------------------- risk
    @staticmethod
    def risk(step, ctx):
        """Return a sentence describing a risky step, or None if it's safe to just do."""
        t, a = step["tool"], step.get("args", {}) or {}
        if t == "system" and a.get("action") in ("sleep", "restart", "shutdown"):
            return {"sleep": "Put the PC to sleep", "restart": "Restart the PC",
                    "shutdown": "Shut down the PC"}[a["action"]]
        if t == "click":
            target = str(a.get("target", ""))
            if actions.RISKY_WORDS.search(target):
                return f"Click “{target}”" + (f" in {a['app']}" if a.get("app") else "")
        if t == "press_keys":
            keys = str(a.get("keys", "")).lower()
            if "delete" in keys:
                return f"Press {keys}"
            if "enter" in keys and ctx.get("category") in ("personal", "work", "email"):
                return f"Press Enter in {ctx.get('app') or 'this app'} (this may send a message)"
        return None

    # ----------------------------------------------------------------- run
    def run(self, steps, ctx, hooks):
        """hooks: progress(text), say(text), timer(minutes, label), confirm(text) -> bool"""
        done = []
        for i, step in enumerate(steps):
            t, a = step["tool"], dict(step.get("args") or {})
            danger = self.risk(step, ctx)
            if t == "click" and not danger:
                # check the real label too ("Post" might be what "share it" resolves to)
                try:
                    real = actions.control_name_for_confirm(a.get("target", ""), a.get("app"))
                    if actions.RISKY_WORDS.search(real or ""):
                        danger = f"Click “{real}”"
                except Exception:
                    pass
            if danger:
                if not hooks["confirm"](danger):
                    done.append("Stopped before: " + danger.lower())
                    return done, False
                if ctx.get("hwnd"):
                    actions.focus_hwnd(ctx["hwnd"])
            hooks["progress"](self._describe(t, a))
            result = self._do(t, a, hooks)
            if result:
                done.append(result)
            if t in OPENERS and i < len(steps) - 1 and steps[i + 1]["tool"] in (
                    "click", "type_text", "press_keys", "window"):
                self._wait_for_front(t, a)
        return done, True

    def _wait_for_front(self, tool, args):
        name = args.get("name") or args.get("app")
        if tool in ("open_app", "switch_to") and name:
            end = time.time() + 8
            while time.time() < end:
                hwnd, _ = actions.find_window(name)
                if hwnd:
                    time.sleep(0.8)
                    actions.focus_hwnd(hwnd)
                    return
                time.sleep(0.25)
        time.sleep(2.0)

    @staticmethod
    def _describe(t, a):
        return {
            "open_app": f"Opening {a.get('name', '')}…", "switch_to": f"Switching to {a.get('app', '')}…",
            "open_url": "Opening…", "web_search": "Searching…", "compose_email": "Writing the email…",
            "click": f"Clicking {a.get('target', '')}…", "type_text": "Typing…", "wait": "Waiting…",
            "explain": "Thinking it through…",
        }.get(t, "Working…")

    def _do(self, t, a, hooks):
        A = actions
        s = lambda k, d="": str(a.get(k, d) or d)
        if t == "open_app":
            return A.open_app(s("name"))
        if t == "switch_to":
            return A.switch_to(s("app"))
        if t == "open_url":
            return A.open_url(s("url"))
        if t == "web_search":
            return A.web_search(s("query"), s("site", "google"))
        if t == "compose_email":
            return A.compose_email(s("to"), s("subject"), s("body"), self.settings["email_app"])
        if t == "media":
            return A.media(s("action", "play_pause"))
        if t == "set_volume":
            return A.set_volume(a.get("percent", 50))
        if t == "change_volume":
            return A.change_volume(a.get("amount", 10))
        if t == "window":
            return A.window(s("action"), a.get("app") or None)
        if t == "open_settings":
            return A.open_settings(s("page"))
        if t == "system":
            return A.system_action(s("action"))
        if t == "open_folder":
            return A.open_folder(s("name"))
        if t == "find_files":
            return A.find_files(s("query"), s("folder"))
        if t == "create_folder":
            return A.create_folder(s("name"), s("location", "desktop"))
        if t == "type_text":
            return A.type_text(s("text"))
        if t == "press_keys":
            return A.press_keys(s("keys"))
        if t == "click":
            return A.click(s("target"), a.get("app") or None)
        if t == "wait":
            time.sleep(min(10.0, float(a.get("seconds", 1) or 1)))
            return None
        if t == "set_timer":
            minutes = float(a.get("minutes", 5) or 5)
            hooks["timer"](minutes, s("label", "Timer"))
            return f"Timer set for {minutes:g} min"
        if t == "say":
            hooks["say"](s("text"))
            return None
        if t == "explain":
            hooks["explain"](s("topic"))
            return None
        raise A.ActionError(f"I can't do “{t}” yet")
