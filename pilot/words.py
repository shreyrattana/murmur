"""App names, so speech recognition and Claude both know what is on this PC."""
from __future__ import annotations

# Checked against what is installed. Speech recognition only takes a short list, so well-known names come first.
KNOWN = """Spotify, Discord, Google Chrome, Microsoft Edge, Opera GX Browser, Firefox, Steam, Epic Games Launcher, Roblox Player,
Roblox Studio, Lunar Client, Modrinth App, CurseForge, Minecraft Launcher, Battle.net, EA, Xbox, WhatsApp, Telegram, Slack,
Microsoft Teams, Zoom Workplace, Notion, Figma, Canva, Blender, Autodesk Fusion, DaVinci Resolve, OBS Studio, VLC media player,
Visual Studio Code, Cursor, Android Studio, Unity Hub, Unreal Engine, KiCad, Docker Desktop, Ollama, ChatGPT, Claude, Word,
Excel, PowerPoint, Outlook, OneNote, Notepad, Calculator, File Explorer, Settings, Paint, Snipping Tool, Photos, Rainmeter,
Wallpaper Engine, Logi Options, Razer Synapse, Track Titan, YouTube, Gmail, Netflix, Reddit, Amazon"""
WEB = {"Google Chrome", "YouTube", "Gmail", "Netflix", "Reddit", "Amazon"}


def pick_known(installed: list[str]) -> list[str]:
    have = [n.lower() for n in installed]
    names = [n.strip() for n in KNOWN.replace("\n", " ").split(",")]
    return [n for n in names if n in WEB or any(h == n.lower() or h.startswith(n.lower()) for h in have)]
