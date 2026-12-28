# Murmur: free, local voice dictation for Windows

Murmur turns speech into clean, formatted text in any app. Everything runs on this PC, with Whisper for speech and a local AI (Ollama) for cleanup. Nothing is sent online and there's no subscription, except for jobs you send to PC Pilot (Alt + X), which use Claude.

## Start it
Double-click **Murmur** on the Desktop. It lives in the system tray (bottom-right, near the clock). Close the window and it keeps running.
To have it start with Windows, open Settings and turn on "Start Murmur when Windows starts".

## Keys
| Keys | What it does |
|---|---|
| Hold **Alt + C** | Talk. Let go and the text is pasted where your cursor is |
| **Alt + double-tap C** | Hands-free: talk as long as you like, then press **Alt + C** to stop and paste |
| **Ctrl + Alt + C** | Command mode: select text and say what to change ("make this shorter"), or ask for new text with nothing selected |
| **Esc** | Cancel |
| Hold **Alt + V** | Assistant: say what to do and let go ("open Discord", "play my liked songs", "click Export") |
| **Alt + double-tap V** | Hands-free assistant; **Alt + V** again to finish |
| Hold **Alt + X** | PC Pilot: say a bigger job and let go. Claude does it with your mouse and keyboard |
| **Alt + Shift + Z** | Paste the last dictation again |

## Assistant (Alt + V)
It uses your local AI to turn a spoken request into actions, then does them:
- Apps and windows: open or switch apps, snap left/right, minimize, close, show the desktop
- Web: Google, YouTube, Amazon, Maps, Reddit, GitHub or Spotify searches, and opening sites
- Music and volume: play/pause, next, previous, mute, set or change the volume
- Writing: email drafts (Gmail by default, never sent automatically), typing into the current app, replies
- Clicking buttons, tabs and menu items by their name in the app you're using, plus keyboard shortcuts
- Files and the PC: open folders, search for files, make folders, Settings pages, screenshot, lock, timers
- Quick answers and maths

### Explain on screen
Say "explain …", "show me how … works", "solve …", or select a question and say "explain this". A board covers the screen and teaches it, read aloud:
- **3D models that come apart** (drag to spin, E to take apart): car engine, electric motor, atom, animal cell, Earth's layers, solar system, PC, eye, DNA
- **Physics simulations** with sliders and force arrows: circular motion, projectiles, pendulum, spring, slope with friction, collisions, orbits, free fall, waves, F = ma
- **Worked maths**, solved exactly by SymPy and shown line by line (equations, derivatives, integrals, physics formulas). Press S to watch a matching simulation.
- **Diagrams** for everything else, drawn step by step

Keys: ← → step, Space pause, M mute, R replay, Esc close.

Before anything you can't take back (send, delete, buy, post, shut down…), a card asks first: Enter to go, Esc to stop.
It can't see the screen like a person, so it can only click things that have a name.

## PC Pilot (Alt + X)
Alt + V is free and runs on this PC, but it can't see the screen. PC Pilot can. It looks at your main screen and does bigger jobs with Claude.

There is no window. Hold Alt + X and an orb appears at the top of the screen. It shows what it heard, then each step as it happens, and fades away when it's done. PC Pilot has its own orange pointer, and yours goes back to where you left it.
- **Type instead:** Ctrl + Alt + P, or click the orb after a job.
- **Change your mind:** hold Alt + X while it works and say so, for example "no, the live version".
- **Move the orb:** drag it to the top-left or top-right corner.
- **See past steps and costs, or change settings:** right-click the orb, or use the tray menu.
- **Copy pictures into a document:** ask it to screenshot something, for example "screenshot the torque questions in my textbook and put them in a Word doc". It cuts out just that part, in full detail, and pastes it. Whatever you had copied is put back afterwards.

**Set up once:** in Murmur's Settings, find PC Pilot and click Open activity and settings, then Settings, and paste a Claude API key from https://platform.claude.com/keys/api-keys. The key goes into Windows Credential Manager. Don't also save it as `ANTHROPIC_API_KEY`: Claude Code reads that and could start billing your API credits.

### Ask it to explain something
Hold Alt + X and say "explain …", "solve …", "walk me through this graph" or "where do I click to …". Claude draws it step by step and reads it aloud.
- **Ideas and problems** go on a full-screen board, with real diagrams, graphs and worked maths.
- **Things on your screen** are marked right where they are. If it's only pointing at a button, click as normal and the drawing goes away.
- **Ask about it:** hold Alt + X while it's open, for example "why does that arrow point up?". It carries on with the same drawing.
- **Keys:** ← → step, Space pause, M mute, R replay, Esc close.
- **Voice:** Kokoro, a natural voice that runs on this PC. Choose another in Settings → Voice for explanations.

This uses Sonnet and your Claude credits. "Explain" with Alt + V still uses the free local version, which is much more basic. Claude can make mistakes too, so check anything important.

**It picks the cheapest model that should manage**, and hands over to the next one up if it gets stuck. You can also choose one in its activity window.

| Job | Model |
|---|---|
| Sorting requests, small text jobs | `qwen3:8b` on this PC, free |
| A few obvious steps, short questions | Haiku 5.5 |
| Several steps, forms, comparing | Sonnet 5.6 |
| Expert work | Opus 5.6 |

**Staying in control**
- **Stop:** press Esc twice, click the stop button under the orb, press Ctrl + Alt + Q, push the mouse into the top-left corner, or hold Alt + X and say "stop".
- **Your mouse comes first:** if you move it, PC Pilot waits until you stop.
- **Questions:** if it asks something, hold Alt + X and answer, or type.
- **It asks first** before buttons such as Send, Buy, Delete, Install and Accept, before terminal commands, before pressing Enter in chat or email, and when it can't tell what it is about to click. If a button has no name, it reads the words around it on screen (on this PC) before deciding to ask. Allowing a step always takes a click. A spoken "yes" isn't enough, in case it mishears.
- **It won't** type passwords, card numbers or keys, or use password managers, Windows Security, or Murmur's own windows.
- **Money:** it checks with you when a task passes $1 and stops for the month at $100. Change both in its Settings. It only counts its own spending.

**Know the limits**
- It uses your real PC and your signed-in accounts. A web page can contain text meant to trick it. The checks lower that risk but don't remove it, so watch it on anything important, or turn on "Ask me before every action".
- The checks read button names, so a risky button with a harmless name can get past them.
- It sends pictures of your main screen to Claude while it works. Opus 5.6 requires Anthropic to keep requests for 30 days.
- It sees only the main screen, and can't control apps running as administrator.
- Don't type while it works, or your typing will mix with its typing.
- The orb and pointer don't show up in screenshots or recordings, so that Claude can't see them.

## What the cleanup does
- Removes um, uh, like, you know, false starts and stutters
- Keeps only what you meant when you correct yourself ("at 4, sorry, 5" becomes "at 5"), but keeps a real "sorry"
- Uses your pauses for sentences and paragraphs
- Turns spoken points ("first… second…") into numbered or bulleted lists
- Writes times, numbers and emails normally ("three p m" becomes "3 pm")
- Understands "new line", "new paragraph" and "scratch that"
- **Dictionary**: names and jargon spelled your way. **Snippets**: say a cue and it types a whole block of text.
- **Style**: formal, casual or very casual depending on the app (WhatsApp/Discord, Slack/Teams, email, everything else)

## Requirements
- Ollama running with `qwen2.5:7b-instruct` (Murmur starts Ollama itself if it isn't running)
- An NVIDIA GPU makes it fast. It also runs on CPU with a smaller speech model (Settings → Speech model)

Files: `data/` holds settings, history, models and `murmur.log` (check it if anything misbehaves). `data/voice/` holds the voice (delete it and Murmur goes back to the Windows voice). `app/` is Murmur, `pilot/` is PC Pilot, and `data/pilot/` holds its settings and spending.

Tests: `.venv\Scripts\python -m pytest tests`
