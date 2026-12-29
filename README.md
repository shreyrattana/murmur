# Murmur

**Talk instead of typing, anywhere in Windows.** Hold a key, say it, let go, and clean text appears where your cursor is. It can also do jobs on your PC for you, and explain things by drawing them.

![Murmur's main window](docs/home.png)

| | What it does | What it needs | Cost |
|---|---|---|---|
| **Dictation** | Speech to text in any app, without the ums and false starts | Nothing else | Free |
| **Assistant** | Small jobs by voice: open apps, search, music, email drafts. Also smarter dictation clean-up | [Ollama](https://ollama.com), a free AI that runs on your PC | Free |
| **PC Pilot** | An AI sees your screen and does bigger jobs, or explains something by drawing it | Your own API key from Anthropic (Claude), OpenAI, Google or OpenRouter, or a strong enough PC to run a model yourself | Pay that company for what you use, or free on your own PC |

You choose. Ollama and API keys are both optional, you can add them later, and [you decide which model does what](#choose-your-models).

## Install
You need Windows 10 or 11 (64-bit, Intel or AMD) and a few GB of free space.

1. Click the green **Code** button above, then **Download ZIP**. Extract it to a folder you'll keep, such as `Documents\Murmur`.
2. Double-click **Install Murmur** in that folder. It finds or installs Python, downloads what Murmur needs (about 400 MB), and adds a shortcut to your desktop. Windows may warn you because the file came from the internet. You can read what it does first in [install.ps1](install.ps1).
3. Murmur opens and walks you through the setup.

The setup checks your microphone, helps you add Ollama or a Claude key, lets you choose your hotkeys, and lets you try it. Everything it teaches is also under **How to use** in the app.

![Choosing hotkeys during setup](docs/hotkeys.png)

## Free, with Ollama
The setup does this with you. By hand:
1. Install Ollama from https://ollama.com/download/windows.
2. In Murmur, choose a model and click **Download it**, or run `ollama pull qwen2.5:7b-instruct`. With less than about 8 GB of graphics memory, choose Light (`qwen2.5:3b-instruct`), which is licensed for non-commercial use only.

Optional: `ollama pull qwen3:8b` (5.2 GB) makes the assistant's maths explanations better, and helps PC Pilot choose the cheapest Claude model.

## With your own API key
These steps are for Claude, the default. For OpenAI, Google or OpenRouter, skip the setup's Claude step and add your key under **Models**.
1. Sign in to the [Claude Console](https://platform.claude.com) and add some credit under Billing. The Console is separate from claude.ai.
2. [Create an API key](https://platform.claude.com/keys/api-keys) and paste it into Murmur's setup.

- **Where keys go:** Windows Credential Manager on your PC. Each one is only ever sent to its own company. Don't also save it as `ANTHROPIC_API_KEY`: other tools read that, and could spend your credit.
- **What it costs with the default models:** opening an app or playing a song is well under a cent. A drawn explanation is about 3 cents, and a job with many steps is 10 cents or more.
- **Limits:** PC Pilot checks with you when one job passes $1, and stops for the month at $10. You can change both on Murmur's home page, under **Jobs and limits**, which also shows what each job cost. It only counts its own spending, so the Console has the final number.


## Choose your models
Open **Models** in Murmur. Every job has its own setting, so it fits your PC and your budget.

![The Models page](docs/models.png)

**Start with a ready-made setup**, then change anything you like:

| Setup | Quick jobs | Bigger jobs | Hardest jobs | Explanations |
|---|---|---|---|---|
| **Balanced** (default) | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 | Sonnet 5.6 |
| **Cheapest** | Haiku 5.5 | Haiku 5.5 | Sonnet 5.6 | Haiku 5.5 |
| **Best quality** | Opus 5.6 | Opus 5.6 | Opus 5.6 | Opus 5.6 |
| **One model for everything** | any model you choose | same | same | same |

If a model gets stuck, the job moves up to the next one.

**Which models can it use?**
- **Claude:** every model that can control a screen: Haiku 5.5, Sonnet 5 to 5.6, Opus 4.8 to 5.6, and Fable 5 to 5.2.
- **OpenAI, Google Gemini and OpenRouter:** add your own key, and their models that can see and use tools appear in the list with their prices. An OpenAI key is separate from a ChatGPT subscription.
- **Any other service that copies OpenAI's API**, such as LM Studio: give its address. Murmur can't know its price, so it counts it as expensive.
- **Ollama models on your own PC** that can see and use tools, for free.

PC Pilot was made for Claude, and that's what it has been used with most. The other connections are tested with a local model and a pretend server, not with every company's models, so watch the first few jobs. The same safety checks and spending limits apply to all of them.

**What suits your PC?** Click **Choose what suits this PC**, or use this as a guide:

| Graphics memory (NVIDIA) | Speech | Clean-up and assistant | Free background look-ups |
|---|---|---|---|
| None, or under 6 GB | Small | `qwen2.5:3b-instruct` | Off (your model for quick jobs does them) |
| 6 to 10 GB | Large v3 Turbo | `qwen2.5:3b-instruct` or `7b` | `qwen3.5:4b` |
| 12 to 16 GB | Large v3 Turbo | `qwen2.5:7b-instruct` | `qwen3.5:9b` |
| 24 GB or more | Large v3 Turbo | `qwen2.5:14b-instruct` | `qwen3.5:27b` |

Murmur can only measure NVIDIA cards, so with another make, choose by hand. Only the 12 GB row has been tested in daily use. Bigger models should do better, and smaller ones make more mistakes. In our tests of 13 small web jobs, `qwen3.5:9b` got 12 right and a 4B version got 9. Free models are fine for look-ups and simple clicks, but in our tests they sometimes said a step was done when it wasn't, and they were poor at drawn explanations. Keep a stronger model for those.

## Keys
| Keys | What they do |
|---|---|
| Hold **Alt + C** | Dictate. Let go and the text is pasted |
| **Alt + double-tap C** | Hands-free. Press **Alt + C** again to finish |
| **Ctrl + Alt + C** | Change selected text by voice ("make this shorter"), or write something new |
| Hold **Alt + V** | Assistant: say a small job |
| Hold **Alt + X** | PC Pilot: say a bigger job, or "explain …" |
| **Alt + Shift + Z** | Paste the last dictation again |
| **Esc** | Cancel. Press it twice to stop PC Pilot |

**These are only the defaults.** In Settings, click a hotkey and press any combination you like: `Ctrl + Shift + Space`, `Win + J`, `F8`, or just `Ctrl + Win`. Murmur tells you if it clashes with something.

## What you can say
**Dictation** fixes itself as you talk. "At 4, sorry, 5" becomes "at 5", "first… second…" becomes a list, and "new line", "new paragraph" and "scratch that" work. Add names it should spell your way under Dictionary, blocks of text under Snippets, and choose how formal it is for each kind of app under Style.

**The assistant** opens and arranges windows, searches sites, controls music and volume, drafts emails (it never sends them), clicks buttons by name, finds files, and sets timers. It asks before anything you can't take back. It can't see your screen.

**PC Pilot** can. An orb at the top of the screen shows each step, and it has its own orange pointer.
- "Open Spotify and play something calm"
- "Screenshot the torque questions in my textbook and put them in a Word doc"
- "Explain why a spinning ball curves", "solve this", "where do I click to change my wallpaper?"

**Want to keep your mouse?** Add "in the background" or "while I play": "in the background, find three good laptops under $900 and put them in a Word doc". PC Pilot then works in a hidden browser of its own (it uses your Chrome or Edge), and never takes your mouse, keyboard or screen. It can save what it finds as a Word document.
- **Free look-ups:** with a model such as `qwen3.5:9b` in Ollama (see [Choose your models](#choose-your-models)), simple background look-ups are free. It has a separate browser that isn't signed in to anything, never gets jobs about accounts, messages or money, and hands over to your model for quick jobs when it gets stuck or wants to press something risky. It makes more mistakes. Say "use Claude" to skip it, or "use the free model" to try it on a bigger look-up. You can turn it off under Models.
- **Signing in:** its browser starts out signed in to nothing. The first time it needs a site such as Gmail, it opens a window for you to sign in yourself. You can also do that ahead of time in PC Pilot's settings.
- **What it can't do there:** use your desktop apps, or tabs you already have open. If a job needs those, it asks before using your screen.
- **Watch it:** right-click the orb and open the activity window to see what its browser is showing.
- **Stop it:** click stop under the orb, press Ctrl + Alt + Q, or hold the PC Pilot keys and say "stop". Esc and the corner of the screen are left alone, because you're using them.

**Things that move:** PC Pilot normally works from single screenshots. For a game, a video or a loading bar, it can watch for up to 10 seconds and look at several pictures from that time. It isn't live video.

Explanations are drawn step by step and read aloud. Hold the PC Pilot keys while one is open to ask about it.

![A worked problem on the explanation board](docs/explain.png)

## Staying in control of PC Pilot
- **Stop it:** press Esc twice, click stop under the orb, press Ctrl + Alt + Q, or push the mouse into the top-left corner.
- **Change your mind:** hold its keys while it works and say so.
- **It asks first** before buttons such as Send, Buy, Delete, Install and Accept, before terminal commands, before pressing Enter in chat or email, and when it can't tell what it would click. Allowing a step always takes a click, never a spoken "yes".
- **It won't** type passwords, card numbers or keys, or use password managers, Windows Security, or Murmur's own windows.

**Know the limits.** It uses your real PC and your signed-in accounts. Text on a web page can try to trick it. The checks lower that risk but don't remove it: a risky button with a harmless name can get past them. Watch it on anything important, or turn on "Ask me before every action". It sees only the main screen and can't control apps running as administrator. Claude can make mistakes, so check what it tells you.

## Privacy
- **Dictation, the assistant and the voice run on your PC.** Your recordings aren't saved or sent anywhere. What you dictated, and what you asked PC Pilot to do, is kept in a history on your PC, which you can clear.
- **PC Pilot sends your request and pictures of your main screen to the company whose model you chose** while it works, using your key. That company's own terms cover what happens to them there. For example, Anthropic keeps what is sent to Opus 5.6 and the Fable models for 30 days. Close anything private first. With an Ollama model, nothing leaves your PC.
- **Background jobs** use a separate browser profile in `data\pilot\browser`. It holds the sign-ins you gave it, so treat that folder like your own browser's.
- Murmur has no account, no tracking, and no server of its own. It goes online for downloads, to check with Hugging Face that its speech model is current, for PC Pilot, and to open websites you ask for.
- To hear your hotkeys, it watches the keyboard all the time. It doesn't record what you type.

## If something's wrong
| Problem | Try |
|---|---|
| Nothing happens when you hold the keys | Check that Murmur is in the tray by the clock. Another app may use the same keys, so try different ones |
| It doesn't hear you | Settings → Run the guided setup, and check the microphone bar. In Windows Settings → Privacy & security → Microphone, let desktop apps use it |
| It's slow | Without an NVIDIA card, choose the Small speech model in Settings. With one, run **Install Murmur** again and say yes to the NVIDIA libraries |
| "Needs attention" | Hover over the red dot at the bottom left to see why |
| Anything else | Look in `data\murmur.log`. It doesn't contain what you said, but read it before you share it |

**Update:** download the new ZIP, extract it over the old folder, and run **Install Murmur** again. Your settings are in `data` and stay as they are.

**Remove:** in PC Pilot's settings, click "Remove the saved key". Turn off "Start Murmur when Windows starts", quit Murmur from the tray, then delete the folder and the two shortcuts. Ollama is a separate app that you uninstall in Windows Settings.

## For developers
`app/` is Murmur, `pilot/` is PC Pilot, `web/` is the explanation board, and `data/` (never uploaded) holds settings, history and models. Murmur restarts itself when its code changes.

```powershell
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest tests
```

GitHub also installs it on a clean Windows PC and runs the tests after every change. That covers Python 3.12 and 3.13 without a graphics card. Speech, Ollama and PC Pilot in daily use have been tried on one Windows 11 PC with an NVIDIA card.

[MIT License](LICENSE). Other people's work that Murmur uses is listed in [THIRD_PARTY.md](THIRD_PARTY.md). Murmur isn't made by or connected to Anthropic, OpenAI, Google, OpenRouter or Ollama.
