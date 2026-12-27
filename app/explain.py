"""Builds a step-by-step diagram explanation with the local LLM, and lays it out."""
import json
import math
import re
import time

import requests

from .config import log

SYSTEM = """You explain things visually. Given a topic, design ONE clear diagram that shows how it works, plus a short narrated walkthrough.

Reply with JSON only, in this exact shape:
{
  "title": "short title",
  "layout": "flow" | "cycle" | "tree" | "hub",
  "nodes": [{"id": "a", "label": "2-4 word label", "detail": "under 10 words"}],
  "edges": [{"from": "a", "to": "b", "label": "1-3 words or empty"}],
  "steps": [{"say": "1-2 short spoken sentences", "show": ["a"], "focus": "a"}],
  "summary": "one sentence takeaway"
}

How to choose the layout:
- flow: a process that goes from start to end (how a car engine works, how a bill becomes law, how a website loads)
- cycle: something that loops back to the start (water cycle, heart pumping, the Krebs cycle)
- tree: one thing that breaks into parts or types (types of rock, parts of a cell, a company's structure)
- hub: one central idea with things that act on or around it (forces on an object, what affects the economy)

Rules:
- 4 to 8 nodes. Labels are short and concrete. Details add the key fact.
- Edges show the real relationships, in order. For a cycle, the last node links back to the first.
- 4 to 8 steps. Each step reveals one or two NEW nodes in "show" and focuses on one of them. Every node appears in some step.
- "say" is what a friendly teacher would say out loud: plain words, no lists, no symbols, no markdown.
- Labels and details are plain text. Never use LaTeX; write symbols directly like ω, θ, v², Δt.
- A diagram must show a real sequence or cause and effect. Don't make a diagram of variable definitions.
- Be accurate. If selected text is given, explain exactly that text.
"""

EXAMPLE_TOPIC = "how a refrigerator keeps food cold"
EXAMPLE = {
    "title": "How a fridge keeps food cold",
    "layout": "cycle",
    "nodes": [
        {"id": "comp", "label": "Compressor", "detail": "Squeezes refrigerant gas, making it hot"},
        {"id": "cond", "label": "Condenser coils", "detail": "Hot gas releases heat and becomes liquid"},
        {"id": "valve", "label": "Expansion valve", "detail": "Pressure drops, liquid gets very cold"},
        {"id": "evap", "label": "Evaporator", "detail": "Cold liquid absorbs heat from inside"},
    ],
    "edges": [
        {"from": "comp", "to": "cond", "label": "hot gas"},
        {"from": "cond", "to": "valve", "label": "liquid"},
        {"from": "valve", "to": "evap", "label": "cold mist"},
        {"from": "evap", "to": "comp", "label": "warm gas"},
    ],
    "steps": [
        {"say": "A fridge doesn't make cold. It moves heat out of the box, using a fluid called refrigerant.",
         "show": ["comp"], "focus": "comp"},
        {"say": "The compressor squeezes the refrigerant gas, which makes it hot.", "show": [], "focus": "comp"},
        {"say": "That hot gas flows through the coils on the back, where it gives its heat to the room and turns into a liquid.",
         "show": ["cond"], "focus": "cond"},
        {"say": "Then it passes through a tiny valve. The pressure suddenly drops, and the liquid becomes very cold.",
         "show": ["valve"], "focus": "valve"},
        {"say": "Inside the fridge, that cold fluid soaks up heat from your food and evaporates back into a gas.",
         "show": ["evap"], "focus": "evap"},
        {"say": "The warm gas returns to the compressor, and the loop starts again.", "show": [], "focus": "comp"},
    ],
    "summary": "A fridge pumps heat from inside to outside in a loop.",
}


def generate(topic, selection, settings, ollama_url):
    user = f"Topic: {topic}"
    if selection:
        user += f"\n\nSelected text to explain:\n<<<\n{selection[:1800]}\n>>>"
    msgs = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Topic: {EXAMPLE_TOPIC}"},
        {"role": "assistant", "content": json.dumps(EXAMPLE)},
        {"role": "user", "content": user},
    ]
    r = requests.post(ollama_url + "/api/chat", json={
        "model": settings["ollama_model"], "messages": msgs, "stream": False, "format": "json",
        "keep_alive": settings["ollama_keep_alive"],
        "options": {"temperature": 0.2, "num_predict": 1400, "num_ctx": 6144},
    }, timeout=120)
    r.raise_for_status()
    raw = r.json()["message"]["content"]
    try:
        d = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        d = json.loads(m.group(0))
    d = repair(d)
    log.info("diagram for %r: %s", topic, json.dumps(d)[:1500])
    return d


TEX = [(r"\\omega", "ω"), (r"\\theta", "θ"), (r"\\phi", "φ"), (r"\\alpha", "α"), (r"\\beta", "β"), (r"\\Delta", "Δ"),
       (r"\\delta", "δ"), (r"\\pi", "π"), (r"\\mu", "μ"), (r"\\lambda", "λ"), (r"\\rho", "ρ"), (r"\\sigma", "σ"), (r"\\tau", "τ"),
       (r"\\cdot", "·"), (r"\\times", "×"), (r"\\approx", "≈"), (r"\\rightarrow", "→"), (r"\\to", "→"), (r"\\infty", "∞")]


def plain(t):
    """Turn stray LaTeX into readable text: \\(\\omega\\) -> ω, \\frac{a}{b} -> a/b, x^2 -> x²."""
    t = str(t or "")
    t = re.sub(r"\\[()\[\]]|\$", "", t)
    t = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"\1/\2", t)
    t = re.sub(r"\\sqrt\{([^{}]*)\}", r"√(\1)", t)
    for a, b in TEX:
        t = re.sub(a + r"(?![A-Za-z])", b, t)
    t = t.replace("^2", "²").replace("^3", "³").replace("^{2}", "²").replace("^{3}", "³")
    t = re.sub(r"\\[A-Za-z]+", "", t).replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", t).strip()


def repair(d):
    """Make the model's diagram safe to draw: unique ids, valid edges, every node shown."""
    nodes, seen = [], set()
    for i, n in enumerate(d.get("nodes", [])[:9]):
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or f"n{i}")
        if nid in seen:
            nid = f"{nid}_{i}"
        seen.add(nid)
        nodes.append({"id": nid, "label": plain(n.get("label", ""))[:40] or nid,
                      "detail": plain(n.get("detail", ""))[:90]})
    ids = {n["id"] for n in nodes}
    edges = []
    for e in d.get("edges", []):
        if isinstance(e, dict) and e.get("from") in ids and e.get("to") in ids and e["from"] != e["to"]:
            edges.append({"from": e["from"], "to": e["to"], "label": plain(e.get("label", ""))[:24]})
    steps, shown = [], []
    for s in d.get("steps", [])[:10]:
        if not isinstance(s, dict) or not str(s.get("say", "")).strip():
            continue
        show = [x for x in (s.get("show") or []) if x in ids and x not in shown]
        shown += show
        focus = s.get("focus") if s.get("focus") in ids else (show[0] if show else None)
        steps.append({"say": plain(re.sub(r"[*_#`]", "", str(s["say"]))), "show": show, "focus": focus})
    missing = [n["id"] for n in nodes if n["id"] not in shown]
    if not steps:
        steps = [{"say": n["label"] + ". " + n["detail"], "show": [n["id"]], "focus": n["id"]} for n in nodes]
    elif missing:
        steps.append({"say": d.get("summary") or "And that's the whole picture.", "show": missing, "focus": None})
    layout = d.get("layout") if d.get("layout") in ("flow", "cycle", "tree", "hub") else "flow"
    out = {"title": plain(d.get("title", ""))[:60], "layout": layout, "nodes": nodes, "edges": edges,
           "steps": steps, "summary": str(d.get("summary", "")).strip()[:160]}
    place(out)
    return out


def place(d):
    """Positions in 0..1 of the drawing area for each node."""
    nodes, edges, layout = d["nodes"], d["edges"], d["layout"]
    n = len(nodes)
    pos = {}
    if n == 0:
        d["pos"] = pos
        return
    if layout == "cycle" and n >= 3:
        for i, nd in enumerate(nodes):
            a = -math.pi / 2 + 2 * math.pi * i / n
            pos[nd["id"]] = (0.5 + 0.36 * math.cos(a), 0.5 + 0.40 * math.sin(a))
    elif layout == "hub" and n >= 3:
        incoming = {e["to"] for e in edges}
        outgoing = {e["from"] for e in edges}
        # centre = the node most connected
        deg = {nd["id"]: sum(1 for e in edges if nd["id"] in (e["from"], e["to"])) for nd in nodes}
        centre = max(nodes, key=lambda x: deg[x["id"]])["id"]
        pos[centre] = (0.5, 0.5)
        others = [nd for nd in nodes if nd["id"] != centre]
        for i, nd in enumerate(others):
            a = -math.pi / 2 + 2 * math.pi * i / len(others)
            pos[nd["id"]] = (0.5 + 0.38 * math.cos(a), 0.5 + 0.40 * math.sin(a))
    elif layout == "tree":
        children = {}
        has_parent = set()
        for e in edges:
            children.setdefault(e["from"], []).append(e["to"])
            has_parent.add(e["to"])
        roots = [nd["id"] for nd in nodes if nd["id"] not in has_parent] or [nodes[0]["id"]]
        levels, placed, frontier = [], set(), roots
        while frontier:
            lvl = [x for x in frontier if x not in placed]
            if not lvl:
                break
            placed.update(lvl)
            levels.append(lvl)
            frontier = [c for p in lvl for c in children.get(p, [])]
        rest = [nd["id"] for nd in nodes if nd["id"] not in placed]
        if rest:
            levels.append(rest)
        for li, lvl in enumerate(levels):
            y = 0.12 + 0.76 * (li / max(1, len(levels) - 1)) if len(levels) > 1 else 0.5
            for i, nid in enumerate(lvl):
                pos[nid] = ((i + 1) / (len(lvl) + 1), y)
    else:  # flow: in the order given, one row, or a snake of two rows
        if n <= 4:
            for i, nd in enumerate(nodes):
                pos[nd["id"]] = ((i + 0.5) / n, 0.5)
        else:
            per = math.ceil(n / 2)
            for i, nd in enumerate(nodes):
                row, col = divmod(i, per)
                if row == 1:
                    col = per - 1 - col  # snake back so the arrow turns the corner
                pos[nd["id"]] = ((col + 0.5) / per, 0.27 if row == 0 else 0.73)
    d["pos"] = pos


# =====================================================================================
# Routing: decide whether a question is best shown as a 3D model, a simulation, worked
# maths or a diagram, then build what the board needs.
# =====================================================================================
from . import mathsteps  # noqa: E402

MODELS = {
    "engine": "car / petrol engine, pistons, four-stroke cycle, combustion engine",
    "motor": "electric motor, how motors spin, electromagnets and commutator",
    "atom": "structure of an atom, protons, neutrons, electrons, electron shells",
    "cell": "animal cell and its organelles: nucleus, mitochondria, membrane, ribosomes, golgi",
    "earth": "layers of the Earth: crust, mantle, outer core, inner core",
    "solar": "the solar system, planets and the Sun",
    "pc": "inside a computer: CPU, RAM, GPU, SSD, motherboard, power supply",
    "eye": "the human eye and how we see",
    "dna": "DNA structure, double helix, base pairs, DNA replication",
}
MODEL_TITLES = {"engine": "Inside a car engine (one cylinder)", "motor": "Inside an electric motor",
                "atom": "Inside an atom (carbon)", "cell": "Inside an animal cell", "earth": "Inside the Earth",
                "solar": "The solar system", "pc": "Inside a desktop PC", "eye": "Inside the human eye",
                "dna": "DNA, the double helix"}

# id: (what it shows, [(param, meaning, unit, lo, hi, default)], overlays)
SIMS = {
    "circular": ("circular motion, angular speed and angular velocity, period, centripetal force and acceleration, ball on a string, cars on curves",
                 [("m", "mass", "kg", 0.1, 5, 1), ("r", "radius", "m", 0.5, 3, 1.5), ("v", "speed", "m/s", 1, 10, 4)],
                 ["velocity", "force", "angle"]),
    "projectile": ("projectile motion, throwing or launching at an angle, range and max height",
                   [("v", "launch speed", "m/s", 5, 40, 20), ("a", "launch angle", "deg", 10, 80, 45), ("g", "gravity", "m/s^2", 1.6, 20, 9.81)],
                   ["velocity", "components", "gravity", "trail"]),
    "pendulum": ("pendulums, period, swinging, energy changing between kinetic and potential",
                 [("L", "length", "m", 0.3, 3, 1.5), ("A", "release angle", "deg", 5, 80, 30), ("g", "gravity", "m/s^2", 1.6, 20, 9.81)],
                 ["velocity", "gravity", "tension", "energy"]),
    "spring": ("mass on a spring, simple harmonic motion, Hooke's law, oscillation",
               [("m", "mass", "kg", 0.2, 5, 1), ("k", "spring constant", "N/m", 5, 100, 20), ("A", "amplitude", "m", 0.1, 0.5, 0.3)],
               ["force", "velocity", "graph"]),
    "incline": ("block on a slope or ramp, friction, normal force, components of weight",
                [("a", "slope angle", "deg", 5, 60, 30), ("m", "mass", "kg", 1, 10, 2), ("mu", "coefficient of friction", "", 0, 1, 0.3)],
                ["gravity", "normal", "friction", "components"]),
    "collision": ("collisions, conservation of momentum, elastic and inelastic",
                  [("m1", "mass 1", "kg", 0.5, 5, 2), ("m2", "mass 2", "kg", 0.5, 5, 1), ("u1", "velocity 1", "m/s", 0, 8, 4),
                   ("u2", "velocity 2 (negative = moving left)", "m/s", -8, 0, -2), ("e", "bounciness 0 to 1", "", 0, 1, 1)],
                  ["velocity", "momentum"]),
    "orbit": ("orbits, gravity, planets and satellites, escape velocity",
              [("f", "launch speed as a multiple of circular speed", "", 0.5, 1.5, 1), ("M", "star mass in Suns", "", 0.5, 2, 1)],
              ["velocity", "gravity", "trail"]),
    "freefall": ("free fall, dropping objects, air resistance, terminal velocity",
                 [("h", "height", "m", 2, 100, 20), ("m", "mass", "kg", 0.1, 10, 1), ("c", "air resistance 0 to 1", "", 0, 1, 0)],
                 ["velocity", "gravity", "drag", "graph"]),
    "wave": ("waves, wavelength, frequency, wave speed, transverse waves",
             [("A", "amplitude", "m", 0.1, 1, 0.5), ("f", "frequency", "Hz", 0.2, 3, 1), ("l", "wavelength", "m", 0.5, 4, 2)],
             ["particle", "crest"]),
    "newton2": ("Newton's second law F = ma, pushing a cart, net force and acceleration",
                [("F", "push force", "N", 0, 50, 10), ("m", "mass", "kg", 1, 20, 5), ("mu", "coefficient of friction", "", 0, 0.5, 0)],
                ["force", "friction", "acceleration"]),
}
SIM_TITLES = {"circular": "Circular motion", "projectile": "Projectile motion", "pendulum": "Pendulum",
              "spring": "Mass on a spring", "incline": "Block on a slope", "collision": "Collisions and momentum",
              "orbit": "Orbits and gravity", "freefall": "Falling objects", "wave": "Waves", "newton2": "Newton's second law"}


def _catalogue():
    m = "\n".join(f"  {k}: {v}" for k, v in MODELS.items())
    s = "\n".join(f"  {k}: {d}. params: " + ", ".join(f"{p} = {mean}" + (f" ({u})" if u else "") for p, mean, u, *_ in ps)
                  for k, (d, ps, _) in SIMS.items())
    return m, s


ROUTE_SYSTEM = """You decide how to explain something visually on a student's screen. Pick ONE mode:

- "model": a 3D model that comes apart. ONLY if the topic clearly matches one of these models:
{models}
- "sim": a live physics simulation. Use when the question is about a physics idea or how something moves (even with no numbers), e.g. "what is angular speed", "why do things move in circles", and it matches one of these:
{sims}
- "math": worked maths shown line by line. Use for any calculation, equation to solve, derivative, integral, or a numeric physics question that asks to find a value.
- "diagram": a step-by-step box-and-arrow diagram. Use for everything else (processes, systems, cycles, history, biology, tech).

Reply with JSON only:
{{"mode": "...", "topic": "short topic", "model": "id or empty", "sim": "id or empty", "params": {{}}, "math": {{}}}}

For "sim", fill params with numbers from the question (SI units, angles in degrees). Leave out params that weren't given.
For "math", "math" is one of:
  {{"kind": "solve", "expr": "x^2 - 5*x + 6 = 0", "var": "x"}}
  {{"kind": "diff", "expr": "3*x^2 + sin(x)", "var": "x"}}
  {{"kind": "integrate", "expr": "x^2", "var": "x", "lower": 0, "upper": 3}}   (lower/upper only for definite integrals)
  {{"kind": "simplify" | "expand" | "factor" | "evaluate", "expr": "..."}}
  {{"kind": "formula", "formula": "F = m*v^2/r", "values": {{"m": 0.5, "v": 4, "r": 1.2}}, "units": {{"F": "N", "m": "kg", "v": "m/s", "r": "m"}}, "find": "F"}}
  {{"kind": "composition", "masses": {{"Fe": 2.79, "O": 1.20}}, "candidates": ["FeO", "Fe2O3"]}}   (or "percents" instead of "masses": empirical formula and % composition)
  {{"kind": "system", "equations": ["T*cos(a) = m*g", "T*sin(a) = m*v^2/r"], "notes": ["why eq 1", "why eq 2"], "find": "v", "unknowns": ["T"]}}
Use "system" for derivations: "find X in terms of ...", "show that", "derive", or any problem with letters instead of numbers.
Write the physics setup only, never the final answer: Newton's second law resolved in each direction (vertical forces balance,
horizontal net force = m*v^2/r or m*w^2*r for circular motion), plus any geometry (like sin(a) = r/R). Use w for angular speed (omega)
and a for the angle theta. "unknowns" lists what must be eliminated (forces like N or T, angles not given). "find" may be "w^2".
For force problems also add "fbd": {{"forces": [{{"label": "N", "angle": 135}}, {{"label": "mg", "angle": 270}}], "accel": {{"label": "a", "angle": 180}}}}
(angles in degrees: 0 = right, 90 = up, 180 = left, 270 = down; accel is the direction of acceleration, if any).
Use ^ for powers, * for multiplication, sqrt(), sin(), log(). Use single-letter symbols in formulas. Use the standard textbook formula.
For a numeric physics "math" question that matches a sim, ALSO fill "sim" and "params" so the student can watch it.
If selected text is given, that is the question to explain."""

ROUTE_EXAMPLES = [
    ("explain how a car engine works", {"mode": "model", "topic": "car engine", "model": "engine", "sim": "", "params": {}, "math": {}}),
    ("show me how a pendulum works", {"mode": "sim", "topic": "pendulum", "model": "", "sim": "pendulum", "params": {}, "math": {}}),
    ("A 0.5 kg ball on a 1.2 m string moves in a circle at 4 m/s. Find the tension.",
     {"mode": "math", "topic": "tension in circular motion", "model": "", "sim": "circular", "params": {"m": 0.5, "r": 1.2, "v": 4},
      "math": {"kind": "formula", "formula": "T = m*v^2/r", "values": {"m": 0.5, "v": 4, "r": 1.2},
               "units": {"T": "N", "m": "kg", "v": "m/s", "r": "m"}, "find": "T"}}),
    ("A small mass on a string of length L moves in a horizontal circle, the string making angle theta with the vertical. Find its speed in terms of g, L and theta.",
     {"mode": "math", "topic": "conical pendulum", "model": "", "sim": "circular", "params": {},
      "math": {"kind": "system", "equations": ["T*cos(a) = m*g", "T*sin(a) = m*v^2/r", "r = L*sin(a)"],
               "notes": ["Vertical: tension's upward part balances weight", "Horizontal: tension's inward part gives the centripetal force",
                         "Geometry: radius of the circle"], "find": "v", "unknowns": ["T", "r"],
               "fbd": {"forces": [{"label": "T", "angle": 120}, {"label": "mg", "angle": 270}], "accel": {"label": "a = v²/r", "angle": 180}}}}),
    ("what is angular speed", {"mode": "sim", "topic": "angular speed", "model": "", "sim": "circular", "params": {}, "math": {}}),
    ("solve 2x squared plus 3x minus 4 equals 0", {"mode": "math", "topic": "quadratic equation", "model": "", "sim": "", "params": {},
                                                   "math": {"kind": "solve", "expr": "2*x^2 + 3*x - 4 = 0", "var": "x"}}),
    ("explain how photosynthesis works", {"mode": "diagram", "topic": "photosynthesis", "model": "", "sim": "", "params": {}, "math": {}}),
]


def loads_loose(raw):
    """Parse the model's JSON even if it's slightly off (extra text, trailing commas, stray backslashes)."""
    raw = re.sub(r"(?s)<think>.*?</think>", "", raw or "")
    starts = [m.start() for m in re.finditer(r"\{", raw)]
    for st in starts:
        depth, end = 0, None
        for i in range(st, len(raw)):
            if raw[i] == "{":
                depth += 1
            elif raw[i] == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        if end is None:
            continue
        chunk = raw[st:end]
        for attempt in (chunk, re.sub(r",\s*([}\]])", r"\1", chunk), re.sub(r"\\(?![\\\"/bfnrtu])", r"\\\\", chunk)):
            try:
                d = json.loads(attempt)
                if isinstance(d, dict):
                    return d
            except json.JSONDecodeError:
                pass
    raise ValueError("no readable JSON in the reply")


def _stream_think(body, url, progress):
    """Stream a thinking model's reply so the user sees a live timer; returns the final content."""
    t0 = time.time()
    last = 0
    content = []
    with requests.post(url + "/api/chat", json=dict(body, stream=True), timeout=400, stream=True) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            chunk = json.loads(line)
            content.append((chunk.get("message") or {}).get("content", ""))
            el = time.time() - t0
            if progress and el - last >= 1:
                last = el
                progress(f"Working through the physics… {int(el)}s")
            if chunk.get("done"):
                break
    return "".join(content)


def _chat(settings, url, msgs, tokens, temp=0.0, think=None, fmt=True, progress=None):
    body = {"model": settings["ollama_model"], "messages": msgs, "stream": False,
            "keep_alive": settings["ollama_keep_alive"],
            "options": {"temperature": temp, "num_predict": tokens, "num_ctx": 6144}}
    if fmt:
        body["format"] = "json"   # note: forcing JSON switches a thinking model's reasoning off
    if think is not None:
        body["think"] = think
    if think and not fmt:
        return loads_loose(_stream_think(body, url, progress))
    r = requests.post(url + "/api/chat", json=body, timeout=300)
    r.raise_for_status()
    raw = r.json()["message"]["content"]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        return json.loads(m.group(0)) if m else {}


def route(request, selection, settings, url):
    models, sims = _catalogue()
    msgs = [{"role": "system", "content": ROUTE_SYSTEM.format(models=models, sims=sims)}]
    for q, a in ROUTE_EXAMPLES:
        msgs += [{"role": "user", "content": q}, {"role": "assistant", "content": json.dumps(a)}]
    q = request if not selection else f"{request}\n\nSelected text:\n<<<\n{selection[:1800]}\n>>>"
    msgs.append({"role": "user", "content": q})
    d = _chat(settings, url, msgs, 400)
    log.info("explain route for %r: %s", request, json.dumps(d)[:600])
    return d


def _clean_params(sim, params):
    out = {}
    for key, _, _, lo, hi, default in SIMS[sim][1]:
        v = (params or {}).get(key)
        try:
            out[key] = max(lo, min(hi, float(v)))
        except (TypeError, ValueError):
            pass
    return out


def _p(sim, params):
    d = {k: dflt for k, *_x, dflt in [(k, None, None, None, None, d_) for k, _m, _u, _lo, _hi, d_ in SIMS[sim][1]]}
    d.update(params)
    return d


def sim_facts(sim, params):
    """Key numbers for the narration, computed with the same physics the simulation uses."""
    p = _p(sim, params)
    g = p.get("g", 9.81)
    rad = math.radians
    if sim == "circular":
        return {"angular speed (rad/s)": p["v"] / p["r"], "centripetal force (N)": p["m"] * p["v"] ** 2 / p["r"],
                "acceleration (m/s^2)": p["v"] ** 2 / p["r"],
                "time per lap (s)": 2 * math.pi * p["r"] / p["v"]}
    if sim == "projectile":
        th = rad(p["a"])
        return {"range (m)": p["v"] ** 2 * math.sin(2 * th) / g, "max height (m)": (p["v"] * math.sin(th)) ** 2 / (2 * g),
                "flight time (s)": 2 * p["v"] * math.sin(th) / g}
    if sim == "pendulum":
        return {"period (s)": 2 * math.pi * math.sqrt(p["L"] / g)}
    if sim == "spring":
        return {"period (s)": 2 * math.pi * math.sqrt(p["m"] / p["k"]), "max force (N)": p["k"] * p["A"]}
    if sim == "incline":
        a = 9.81 * (math.sin(rad(p["a"])) - p["mu"] * math.cos(rad(p["a"])))
        return {"acceleration (m/s^2)": max(0.0, a), "slides": a > 0, "normal force (N)": p["m"] * 9.81 * math.cos(rad(p["a"]))}
    if sim == "collision":
        P = p["m1"] * p["u1"] + p["m2"] * p["u2"]
        rel = p["u1"] - p["u2"]
        v1 = (P - p["m2"] * p["e"] * rel) / (p["m1"] + p["m2"])
        v2 = (P + p["m1"] * p["e"] * rel) / (p["m1"] + p["m2"])
        return {"total momentum (kg m/s)": P, "velocity 1 after (m/s)": v1, "velocity 2 after (m/s)": v2}
    if sim == "orbit":
        f = p["f"]
        return {"orbit": "escapes" if f >= 2 ** 0.5 else "circle" if abs(f - 1) < 0.02 else "ellipse"}
    if sim == "freefall":
        return {"landing time without air (s)": math.sqrt(2 * p["h"] / 9.81), "landing speed without air (m/s)": math.sqrt(2 * 9.81 * p["h"])}
    if sim == "wave":
        return {"wave speed (m/s)": p["f"] * p["l"], "period (s)": 1 / p["f"]}
    if sim == "newton2":
        net = max(0.0, p["F"] - p["mu"] * p["m"] * 9.81)
        return {"net force (N)": net, "acceleration (m/s^2)": net / p["m"]}
    return {}


NARRATE_SIM = """You narrate a live physics simulation for a student. Write 3 to 5 short steps.
Each step: {{"say": "1-2 spoken sentences, plain words, no symbols", "show": [overlays to draw]}}.
Available overlays: {overlays}. Start by answering the student's question in plain words, then point out what to watch.
Use only these computed numbers, rounded sensibly: {facts}.
Reply with JSON only: {{"steps": [...]}}"""


def build_sim(sim, params, question, settings, url):
    params = _clean_params(sim, params)
    facts = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in sim_facts(sim, params).items()}
    overlays = SIMS[sim][2]
    shown = ", ".join(f"{m} = {_p(sim, params)[k]:g} {u}" for k, m, u, *_ in SIMS[sim][1])
    try:
        d = _chat(settings, url, [
            {"role": "system", "content": NARRATE_SIM.format(overlays=", ".join(overlays), facts=json.dumps(facts))},
            {"role": "user", "content": f"Simulation: {SIMS[sim][0]}. Settings: {shown}.\nStudent asked: {question}"}], 600, 0.2)
        steps = [{"say": str(s.get("say", "")).strip(), "show": [x for x in (s.get("show") or []) if x in overlays]}
                 for s in d.get("steps", []) if isinstance(s, dict) and s.get("say")]
    except Exception:
        log.exception("sim narration")
        steps = []
    if not steps:
        steps = [{"say": f"Here is a simulation of {SIM_TITLES[sim].lower()}. Drag the sliders to change the numbers.", "show": overlays}]
    return {"mode": "sim", "sim": sim, "params": params, "title": SIM_TITLES[sim], "steps": steps}


NARRATE_MATH = """You are a maths teacher talking a student through a worked solution, one line at a time.
For each line, write ONE short spoken sentence saying what happens in that step and why. Say maths in words
(x squared, divided by, square root of). Use exactly the numbers shown; don't compute anything new.
Reply with JSON only: {"say": ["sentence for line 1", "sentence for line 2", ...]} with exactly one sentence per line."""


def _symbols_to_greek(t):
    t = plain(t).replace("*", "")
    t = re.sub(r"(?<![A-Za-z])[wW](?=[²^ )/]|$)", "ω", t)
    t = re.sub(r"\bangle a\b", "angle θ", t)
    t = re.sub(r"[wW](?=²|\^2)", "ω", t)
    t = re.sub(r"\((a)\)", "(θ)", t)
    t = re.sub(r"(?<![A-Za-z])a(?= (?:is|to|between|with)\b)", "θ", t)
    return t


def build_math(spec, question, route_d, settings, url, narrator=None):
    lines = mathsteps.work(spec)
    if (spec.get("kind") or "") == "system":
        for ln in lines:
            ln["note"] = _symbols_to_greek(ln["note"])
        for f in (spec.get("fbd") or {}).get("forces", []):
            f["label"] = _symbols_to_greek(f.get("label", ""))
        acc = (spec.get("fbd") or {}).get("accel")
        if isinstance(acc, dict):
            acc["label"] = _symbols_to_greek(acc.get("label", ""))
    says, takeaway = [], ""
    scene = detect_scene(question) if (spec.get("kind") or "") == "system" else None
    if scene:
        listing = "\n".join(f"{i + 1}. ({ln['note']}) {ln['tex']}   [lit up in the picture: {lit_text(scene, eq_show(ln['note'], scene))}]"
                            for i, ln in enumerate(lines))
    else:
        listing = "\n".join(f"{i + 1}. ({ln['note']}) {ln['tex']}" for i, ln in enumerate(lines))
    try:
        s2 = dict(ollama_model=narrator or settings["ollama_model"], ollama_keep_alive=settings["ollama_keep_alive"])
        system_prompt = NARRATE_DERIVATION.format(scene=f" of a {scene} setup" if scene else "") \
            if (spec.get("kind") or "") == "system" else NARRATE_MATH
        d = _chat(s2, url, [{"role": "system", "content": system_prompt},
                            {"role": "user", "content": f"Question: {question}\nLines:\n{listing}"}], 1200, 0.2,
                  think=False if "qwen3" in s2["ollama_model"] else None)
        says = [plain(x) for x in d.get("say", []) if str(x).strip()]
        takeaway = plain(d.get("takeaway", ""))
    except Exception:
        log.exception("math narration")
    says = says[:len(lines)] + [ln["note"] + "." for ln in lines[len(says):]]
    given = []
    if spec.get("kind") == "formula":
        units = spec.get("units") or {}
        for k, v in (spec.get("values") or {}).items():
            u = units.get(k, "")
            given.append(f"{k} = {v}" + (rf"\,\text{{{u}}}" if u else ""))
    steps = [{"say": s, "line": i, "show": eq_show(lines[i]["note"], scene) if scene else []} for i, s in enumerate(says)]
    if scene:
        steps = [{"say": say, "line": -1, "show": show} for say, show in SCENE_INTROS[scene]] + steps
        if takeaway:
            steps.append({"say": takeaway, "line": len(lines) - 1, "show": []})
    payload = {"mode": "math", "title": (route_d.get("topic") or "Worked solution").strip().capitalize()[:60],
               "lines": lines, "given": given, "steps": steps}
    if scene:
        payload["scene"] = scene
        if payload["title"].lower() in ("derivation", "worked solution"):
            payload["title"] = SCENE_TITLES[scene]
    fbd = spec.get("fbd") or route_d.get("fbd")
    if isinstance(fbd, dict) and fbd.get("forces"):
        payload["fbd"] = fbd
    sim = route_d.get("sim")
    if sim in SIMS:
        payload["sim"] = {"id": sim, "params": _clean_params(sim, route_d.get("params")), "title": SIM_TITLES[sim]}
    return payload


SPOKEN_SYMBOLS = [(r"\bangular (?:speed|velocity)\b", "w"), (r"\b(?:acceleration due to )?gravity\b|\bgravitational field strength\b", "g"),
                  (r"\bgravitational constant\b", "G"), (r"\bcoefficient of friction\b|\bfriction coefficient\b", "mu"),
                  (r"\bmass\b", "m"), (r"\blength\b", "L"), (r"\bheight\b", "h"), (r"\b(?:speed|velocity)\b", "v"),
                  (r"\btime\b", "t"), (r"\bperiod\b", "P"),
                  (r"capital\s+([a-z])", lambda m: m.group(1).upper()), (r"(?:lower ?case|little|small)\s+([a-z])", lambda m: m.group(1).lower()),
                  (r"\b(?:theta|angle)\b", "θ"), (r"\bomega\b", "w"), (r"\bmu\b", "mu")]


def allowed_symbols(question):
    """Letters the student asked for, from 'in terms of g, capital R and lowercase r'."""
    m = re.search(r"(?i)in terms of (.+?)(?:[.?]|$)", question)
    if not m:
        return None
    t = m.group(1)
    for pat, rep in SPOKEN_SYMBOLS:
        t = re.sub(pat, rep, t, flags=re.I)
    toks = set(re.findall(r"\b([A-Za-z]{1,2})\b", t)) - {"in", "of", "an", "a", "or", "to"}
    out = {x.lower() for x in toks} | {"m"}
    if "θ" in t:
        out.add("a")
    if len(out - {"m"}) < 2:   # couldn't read the list properly: don't filter on it
        return None
    return out


def derive(question, settings, url, progress):
    """Ask the reasoning model for the physics setup; let SymPy solve; retry until the answer only uses allowed letters."""
    model = settings["reasoning_model"]
    installed = Polisher_models(url)
    if model not in installed:
        model = settings["ollama_model"]
    allowed = allowed_symbols(question)
    answers = []
    feedback = None
    thinking = "qwen3" in model or "r1" in model
    if thinking and model != settings["ollama_model"]:
        try:   # make room on the graphics card so the reasoning model runs fully on it
            requests.post(url + "/api/generate", json={"model": settings["ollama_model"], "keep_alive": 0}, timeout=10)
        except Exception:
            pass
    for attempt in range(2 if thinking else 5):
        if thinking:
            progress("Working through the physics carefully (about a minute)…" if attempt == 0 else "Fixing a step (about a minute)…")
        else:
            progress("Setting up the physics…" if attempt == 0 else "Double-checking…")
        spec = None
        try:
            spec = setup_derivation(question, settings, url, model, feedback, progress if thinking else None)
            feedback = None
            lines = mathsteps.work(spec)
        except Exception as e:
            log.info("derivation attempt %d failed: %s", attempt + 1, e)
            msg = str(e)
            if "JSON" in msg or "json" in msg:
                feedback = ({"note": "previous reply"}, "Your reply wasn't valid JSON. Reply again with only the JSON object.")
            if spec and "unknowns:" in msg:
                left = msg.split("unknowns:", 1)[1].strip()
                names = ", ".join({"a": "the angle a", "w": "w"}.get(x.strip(), x.strip()) for x in left.split(","))
                feedback = (spec, f"These equations can't eliminate {names}. An equation is missing: usually the geometry "
                                  f"that links an unknown angle or radius to the lengths given in the question. "
                                  f"Add it and reply with the full corrected JSON.")
            continue
        ans = lines[-1]["tex"]
        letters = {x.lower() for x in re.findall(r"(?<![\\A-Za-z])([A-Za-z])(?![A-Za-z])", re.sub(r"\\[A-Za-z]+", " ", ans.split("=", 1)[1]))}
        greek = set(re.findall(r"\\(omega|theta|mu|phi)", ans.split("=", 1)[1]))
        letters |= {{"omega": "w", "theta": "a", "mu": "mu", "phi": "phi"}[g] for g in greek}
        if allowed is not None and not letters <= allowed:
            log.info("derivation attempt %d used letters %s outside %s", attempt + 1, letters, allowed)
            continue
        if thinking:
            log.info("derivation (reasoned) on attempt %d: %s", attempt + 1, ans)
            return spec
        # Without reasoning, only trust an answer that two separate attempts agree on.
        if any(a == ans for a, _ in answers):
            log.info("derivation agreed on attempt %d: %s", attempt + 1, ans)
            return spec
        answers.append((ans, spec))
    raise mathsteps.MathError("attempts didn't agree: " + " | ".join(a for a, _ in answers))


def Polisher_models(url):
    try:
        return [m["name"] for m in requests.get(url + "/api/tags", timeout=2).json().get("models", [])]
    except Exception:
        return []


def build(request, selection, settings, url, progress=lambda t: None):
    """Main entry: returns the payload for the board."""
    if selection and len(selection.strip()) < 20:
        selection = None
    question = f"{request}\n\nSelected text:\n{selection}" if selection else request
    from . import chem
    cspec = chem.extract(question)
    if cspec:
        progress("Working it out…")
        try:
            title = "Which formula is it?" if cspec.get("candidates") else "Finding the empirical formula"
            return build_math(cspec, question, {"topic": title, "sim": ""}, settings, url)
        except Exception:
            log.exception("chemistry failed")
            return {"mode": "none", "message": "I couldn't work that chemistry out reliably, so I won't guess."}
    if DERIVE_RE.search(question):
        progress("Thinking it through…")
        try:
            spec = derive(question, settings, url, progress)
            d = {"mode": "math", "topic": "Derivation", "sim": "", "params": {}}
            m = re.search(r"(?i)(?:find|solve for|derive|expression for)\s+(?:the\s+)?(.{3,50}?)\s+in terms of", question)
            if m:
                d["topic"] = _symbols_to_greek(m.group(1)).replace(" squared", "²")
            progress("Writing it up…")
            model = settings["reasoning_model"] if settings["reasoning_model"] in Polisher_models(url) else None
            return build_math(spec, question, d, settings, url, narrator=model)
        except Exception:
            log.exception("derivation failed")
            return {"mode": "none", "message": "I couldn't set this one up reliably with the local AI, so I won't guess. "
                                               "Try telling me which forces act, and I'll do the algebra."}
    d = route(request, selection, settings, url)
    mode = d.get("mode")
    if mode == "model" and d.get("model") in MODELS:
        return {"mode": "model", "model": d["model"], "title": MODEL_TITLES[d["model"]]}
    if mode == "sim" and d.get("sim") in SIMS:
        progress("Setting up the simulation…")
        return build_sim(d["sim"], d.get("params"), question, settings, url)
    if mode == "math":
        progress("Working it out…")
        try:
            if not isinstance(d.get("math"), dict) or not d["math"]:
                raise mathsteps.MathError("no maths setup")
            return build_math(d["math"], question, d, settings, url)
        except Exception as e:
            log.exception("maths failed")
            return {"mode": "none", "message": "I couldn't work this one out reliably with the local AI, so I won't guess. "
                                               "Try asking for one step at a time, or give me the equations to use."}
    progress("Drawing it out…")
    dg = generate(d.get("topic") or request, selection, settings, url)
    dg["mode"] = "diagram"
    return dg


# ------------------------------------------------------------------ derivations ("find X in terms of ...")
DERIVE_RE = re.compile(r"(?i)\b(in terms of|derive|show that|expression for|find an expression|prove)\b")

SETUP_SYSTEM = """You set up physics problems so a computer algebra system can solve them. Do NOT solve the problem.
Write the governing equations only:
- Draw the forces on the object. Resolve Newton's second law in each direction:
  directions with no acceleration: forces balance. Toward the centre of a circle: net force = m*v^2/r or m*w^2*r.
- Add any geometry linking the unknown angle or radius to the given lengths (for example sin(a) = r/R).
- For a minimum or maximum condition, add the equation for the force that just becomes zero or reaches its limit (for example T = 0 at the minimum speed at the top of a vertical circle, or f = mu*N when on the point of slipping).
- Never use one letter for two things: T is tension, so use P for a period.
- Use single letters. w = angular speed (omega), a = angle theta, N = normal force, T = tension, f = friction, mu = friction coefficient.
- "unknowns" = quantities that are not given and must be eliminated. "find" = the target (may be "w^2" or "v^2").
- "fbd" = the forces with their directions in degrees (0 = right, 90 = up, 180 = left, 270 = down) and the acceleration direction.
Reply with JSON only:
{"kind": "system", "equations": [...], "notes": ["short reason for each equation"], "find": "...", "unknowns": [...],
 "fbd": {"forces": [{"label": "...", "angle": 0}], "accel": {"label": "...", "angle": 0}}}"""

SETUP_EXAMPLES = [
    ("A small mass on a string of length L moves in a horizontal circle, the string making angle theta with the vertical. Find its speed in terms of g, L and theta.",
     {"kind": "system", "equations": ["T*cos(a) = m*g", "T*sin(a) = m*v^2/r", "r = L*sin(a)"],
      "notes": ["Vertical: the upward part of the tension balances the weight", "Horizontal: the inward part of the tension is the centripetal force",
                "Geometry: radius of the circle the mass moves in"],
      "find": "v", "unknowns": ["T", "r"],
      "fbd": {"forces": [{"label": "T", "angle": 120}, {"label": "mg", "angle": 270}], "accel": {"label": "a = v²/r", "angle": 180}}}),
    ("A car goes round a flat bend of radius r. The coefficient of friction is mu. Find the maximum speed in terms of mu, g and r.",
     {"kind": "system", "equations": ["N = m*g", "mu*N = m*v^2/r"],
      "notes": ["Vertical: the road pushes up as hard as gravity pulls down", "Horizontal: friction is the only inward force, at its maximum mu N"],
      "find": "v", "unknowns": ["N"],
      "fbd": {"forces": [{"label": "N", "angle": 90}, {"label": "mg", "angle": 270}, {"label": "f = μN", "angle": 180}], "accel": {"label": "a = v²/r", "angle": 180}}}),
    ("A satellite of mass m orbits a planet of mass M at radius r. Show that its speed is v = sqrt(G M / r).",
     {"kind": "system", "equations": ["G*M*m/r^2 = m*v^2/r"], "notes": ["Gravity is the centripetal force"], "find": "v", "unknowns": [],
      "fbd": {"forces": [{"label": "GMm/r²", "angle": 180}], "accel": {"label": "a = v²/r", "angle": 180}}}),
]


def setup_derivation(question, settings, url, model=None, feedback=None, progress=None):
    msgs = [{"role": "system", "content": SETUP_SYSTEM}]
    for q, a in SETUP_EXAMPLES:
        msgs += [{"role": "user", "content": q}, {"role": "assistant", "content": json.dumps(a)}]
    msgs.append({"role": "user", "content": question})
    if feedback:
        prev, note = feedback
        msgs += [{"role": "assistant", "content": json.dumps(prev)}, {"role": "user", "content": note}]
    s2 = dict(ollama_model=model or settings["ollama_model"], ollama_keep_alive=settings["ollama_keep_alive"])
    thinking = "qwen3" in s2["ollama_model"] or "r1" in s2["ollama_model"]
    if thinking:  # let it reason first; the JSON comes at the end of its reply
        d = _chat(s2, url, msgs, 9000, 0.6, think=True, fmt=False, progress=progress)
    else:
        d = _chat(s2, url, msgs, 600, 0.0)
    log.info("derivation setup (%s): %s", s2["ollama_model"], json.dumps(d)[:700])
    return d


# ------------------------------------------------------------------ pictures that teach the setup
SCENE_PATTERNS = [
    ("bowl", r"bowl|hemispher|inside (?:surface )?of a sphere|spherical"),
    ("conical", r"conical|cone|string\b.*\bangle|swings? in a horizontal circle|string making"),
    ("banked", r"bank"),
    ("vertical", r"vertical circle|loop|top of the (?:circle|loop)"),
    ("rotor", r"rotor|wall of (?:a|the) (?:spinning |rotating )?(?:drum|cylinder|ride)|spinning (?:drum|cylinder)"),
    ("flatcurve", r"flat (?:bend|curve|road|corner)|unbanked|(?:bend|curve|corner).*friction|friction.*(?:bend|curve|corner)"),
    ("orbit", r"satellite|orbit|planet"),
]

SCENE_INTROS = {
    "bowl": [
        ("Here's the bowl cut in half. It spins around the dashed vertical axis, and the particle rides along with it, stuck at the same spot on the wall.", ["surface", "axis", "omega", "body"]),
        ("As the bowl spins, the particle goes round in a horizontal circle. The radius of that circle is r, its distance from the axis.", ["r", "axis", "body"]),
        ("Only two forces act on it. Gravity, m g, pulls straight down.", ["mg"]),
        ("The bowl pushes on it with the normal force N. A curved wall always pushes straight toward the centre of the sphere, so N points along the radius R, at angle theta from the vertical.", ["F", "R", "theta", "center"]),
        ("Split N into two parts. The upward part, N cos theta, holds the particle up against gravity.", ["Fv", "mg"]),
        ("The sideways part, N sin theta, points at the axis. An inward push is exactly what's needed to keep something going round in a circle: the centripetal force, m omega squared r.", ["Fh", "accel", "r"]),
        ("So: up part balances gravity, inward part makes the circle. Now let's write that as equations.", []),
    ],
    "conical": [
        ("Here's a mass on a string, swinging round in a horizontal circle, with the string at angle theta to the vertical.", ["surface", "L", "body", "omega"]),
        ("The mass goes round a circle of radius r, its distance from the vertical line under the pivot.", ["r", "axis"]),
        ("Two forces act: gravity m g straight down, and the tension T pulling along the string toward the pivot.", ["mg", "F"]),
        ("Split the tension. The upward part, T cos theta, holds the mass up against gravity.", ["Fv", "mg"]),
        ("The inward part, T sin theta, points at the centre of the circle. That's the centripetal force that keeps it going round.", ["Fh", "accel", "r"]),
        ("Up part balances gravity, inward part makes the circle. Now the equations.", []),
    ],
    "banked": [
        ("Here's a car on a curve that's tilted, or banked, at angle theta. The centre of the curve is off to the left.", ["surface", "theta", "body", "center"]),
        ("With no friction, only two forces act: gravity m g down, and the normal force N, which pushes out of the road at right angles to it.", ["mg", "F"]),
        ("Because the road is tilted, N leans toward the centre. Its upward part, N cos theta, holds the car up.", ["Fv", "mg"]),
        ("Its sideways part, N sin theta, points toward the centre of the curve. That's what turns the car, the centripetal force.", ["Fh", "accel"]),
        ("Up part balances gravity, inward part turns the car. Now the equations.", []),
    ],
    "vertical": [
        ("Here's a ball on a string going round a vertical circle. We look at the very top.", ["surface", "body", "center"]),
        ("At the top, both forces point down toward the centre: gravity m g and the string's tension T.", ["mg", "F"]),
        ("Together they provide the centripetal force, m v squared over r, pointing at the centre.", ["mg", "F", "accel", "r"]),
        ("Going slower means less force is needed. At the slowest possible speed the string just goes slack, so T becomes zero and gravity alone does the job.", ["mg", "accel"]),
        ("Now the equations.", []),
    ],
    "rotor": [
        ("Here's the rotor ride: a big spinning drum. The person is pressed against the wall, and then the floor drops away.", ["surface", "axis", "omega", "body"]),
        ("The wall pushes the person inward with the normal force N. That inward push is the centripetal force that keeps them going round in a circle of radius r.", ["F", "accel", "r"]),
        ("Gravity m g pulls them down. What stops them sliding? Friction from the wall, pointing up.", ["mg", "f"]),
        ("Friction can be at most mu times N. A faster spin means a bigger N, so more friction is available to hold them up.", ["f", "F"]),
        ("Now the equations.", []),
    ],
    "flatcurve": [
        ("Here's a car going round a flat, unbanked bend. The centre of the bend is to the left.", ["surface", "body", "center"]),
        ("Vertically, the road pushes up with N, balancing gravity m g.", ["F", "mg"]),
        ("Sideways, the only force toward the centre is friction between the tyres and the road. Friction is what turns the car.", ["f", "accel"]),
        ("Friction can be at most mu times N. At the fastest safe speed, it's right at that limit.", ["f", "F"]),
        ("Now the equations.", []),
    ],
    "orbit": [
        ("Here's a satellite going round a planet of mass M, at distance r from the planet's centre.", ["surface", "center", "body", "r"]),
        ("The only force on it is gravity, G M m over r squared, pulling it toward the planet's centre.", ["F"]),
        ("That pull is exactly the centripetal force needed to keep it in a circle. Meanwhile its velocity points along the orbit.", ["F", "accel"]),
        ("Now the equations.", []),
    ],
}


def detect_scene(question):
    q = question.lower()
    for sid, pat in SCENE_PATTERNS:
        if re.search(pat, q):
            return sid
    return None


def eq_show(note, scene):
    n = (note or "").lower()
    if "divide" in n:
        return ["F", "Fv", "Fh"]
    if any(w in n for w in ("zero", "slack", "limit")) and "=" in n or "this force is zero" in n:
        return ["F"]
    if "geometry" in n or "triangle" in n or "pythag" in n:
        return ["theta", "R", "r", "L"]
    radial = any(w in n for w in ("radial", "horizontal", "centripetal", "inward", "sideways", "circular", "toward the centre", "towards the center"))
    vertical = any(w in n for w in ("vertical", "upward", "balance", "weight", "holds"))
    if radial:
        return {"rotor": ["F", "accel", "r"], "flatcurve": ["f", "accel"], "vertical": ["F", "mg", "accel", "r"],
                "orbit": ["F", "accel", "r"]}.get(scene, ["Fh", "accel", "r"])
    if vertical:
        return {"rotor": ["f", "mg"], "flatcurve": ["F", "mg"]}.get(scene, ["Fv", "mg"])
    if any(w in n for w in ("geometry", "angle", "radius", "triangle", "distance")):
        return ["theta", "R", "r", "L"]
    if "friction" in n:
        return ["f", "F"]
    return []


NARRATE_DERIVATION = """You are a friendly physics teacher. The student is looking at a labelled picture{scene} and a worked derivation that appears one line at a time.
Colours in the picture: green = the main contact force (normal force N or tension T) and its dashed up and inward parts; red = gravity mg;
yellow = acceleration toward the centre (and friction); blue = lengths and the angle.
For EACH line, write 1-2 short spoken sentences that explain WHY the line is true or why we do that step. Point only at the
parts listed as lit up for that line, and describe them exactly as listed. Don't just read the symbols. Say maths in words.
Be physically accurate.
Then write a "takeaway": one or two sentences on what the final answer means physically (what happens if you spin faster, go slower, and so on).
Reply with JSON only: {{"say": ["...one entry per line..."], "takeaway": "..."}}"""


SCENE_TITLES = {"bowl": "Particle in a spinning bowl", "conical": "Conical pendulum", "banked": "Car on a banked curve",
                "vertical": "Top of a vertical circle", "rotor": "The rotor ride", "flatcurve": "Car on a flat bend",
                "orbit": "Satellite in orbit"}

# What each lit-up key looks like in each picture, so the narrator describes the picture correctly.
SCENE_LEGEND = {
    "bowl": {"F": "N, the solid green arrow from the particle toward the sphere's centre", "Fv": "N cos theta, the green dashed arrow pointing straight up",
             "Fh": "N sin theta, the green dashed arrow pointing horizontally toward the axis", "mg": "mg, the red arrow pointing down",
             "accel": "the yellow dashed arrow toward the axis, the acceleration omega squared r",
             "R": "R, the blue dashed line from the sphere's centre to the particle (the bowl's radius)",
             "r": "r, the blue dashed horizontal line from the axis to the particle (radius of the particle's circle)",
             "theta": "theta, the blue arc at the sphere's centre between the vertical and R", "L": ""},
    "conical": {"F": "T, the solid green arrow along the string", "Fv": "T cos theta, the green dashed arrow pointing up",
                "Fh": "T sin theta, the green dashed arrow pointing in toward the centre of the circle", "mg": "mg, the red arrow down",
                "accel": "the yellow dashed arrow toward the centre", "L": "L, the blue string length", "r": "r, the blue dashed radius of the circle",
                "theta": "theta, the blue angle between the string and the vertical", "R": ""},
    "banked": {"F": "N, the solid green arrow at right angles to the road", "Fv": "N cos theta, green dashed, pointing up",
               "Fh": "N sin theta, green dashed, pointing toward the centre of the curve", "mg": "mg, red, pointing down",
               "accel": "the yellow dashed arrow toward the centre of the curve", "theta": "theta, the blue bank angle", "R": "", "r": "", "L": ""},
    "vertical": {"F": "T, the green arrow pointing down at the top", "mg": "mg, the red arrow pointing down", "accel": "the yellow dashed arrow toward the centre",
                 "r": "r, the blue radius", "Fv": "", "Fh": "", "theta": "", "R": "", "L": ""},
    "rotor": {"F": "N, the green arrow from the wall pointing inward", "f": "friction, the yellow arrow pointing up", "mg": "mg, the red arrow down",
              "accel": "the yellow dashed arrow toward the axis", "r": "r, the blue dashed radius", "Fv": "", "Fh": "", "theta": "", "R": "", "L": ""},
    "flatcurve": {"F": "N, the green arrow up", "mg": "mg, the red arrow down", "f": "friction, the yellow arrow toward the centre of the bend",
                  "accel": "the yellow dashed arrow toward the centre", "Fv": "", "Fh": "", "theta": "", "R": "", "r": "", "L": ""},
    "orbit": {"F": "gravity GMm over r squared, the red arrow toward the planet", "accel": "v, the blue arrow along the orbit",
              "r": "r, the blue dashed distance to the planet's centre", "Fv": "", "Fh": "", "theta": "", "R": "", "L": "", "mg": ""},
}


def lit_text(scene, keys):
    leg = SCENE_LEGEND.get(scene, {})
    parts = [leg.get(k) for k in keys if leg.get(k)]
    return "; ".join(parts) if parts else "the whole picture"
