"""Shows how the local model sorts sample requests. Run by hand: python tests/try_sorting.py"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pilot.config import Settings
from pilot.router import Local, pick

SAMPLES = [("fix the spelling: i cant beleive its friday", {"local"}, False),
           ("what's 18% of 240", {"local", "haiku"}, False),
           ("open spotify and play lofi beats", {"haiku"}, True),
           ("turn on night light", {"haiku"}, True),
           ("what's on my screen right now?", {"haiku"}, True),
           ("who won the 2022 world cup", {"haiku"}, False),
           ("find 3 flights from Phoenix to Seattle in March and put the prices in a google sheet", {"sonnet", "opus"}, True),
           ("fill in this job application using my resume in Documents", {"sonnet", "opus"}, True),
           ("model a phone stand in Fusion 360 with a 15 degree tilt", {"opus"}, True),
           ("go through my last 50 emails and draft replies to the important ones", {"sonnet", "opus"}, True),
           ("close all my chrome tabs except youtube", {"haiku", "sonnet"}, True),
           ("explain how options theta decay works", {"haiku", "sonnet"}, False)]
local, ok = Local(Settings()), 0
for task, tiers, screen in SAMPLES:
    t = time.time(); r = pick(task, local); good = r.tier in tiers and r.screen == screen; ok += good
    print(f"{'ok  ' if good else 'MISS'} {time.time()-t:5.1f}s {r.tier:6} screen={r.screen!s:5} {r.by:12} {task[:70]}")
print(f"{ok}/{len(SAMPLES)}")
