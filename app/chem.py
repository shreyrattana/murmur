"""Exact chemistry: formulas, molar masses, moles, empirical formulas and percentage composition.
Every number is computed here from standard atomic masses; the language model never does the arithmetic."""
import math
import re
from fractions import Fraction

# Relative atomic masses as used in school data booklets (2 d.p.)
MASS = {
    "H": 1.01, "He": 4.00, "Li": 6.94, "Be": 9.01, "B": 10.81, "C": 12.01, "N": 14.01, "O": 16.00, "F": 19.00, "Ne": 20.18,
    "Na": 22.99, "Mg": 24.31, "Al": 26.98, "Si": 28.09, "P": 30.97, "S": 32.07, "Cl": 35.45, "Ar": 39.95, "K": 39.10,
    "Ca": 40.08, "Sc": 44.96, "Ti": 47.87, "V": 50.94, "Cr": 52.00, "Mn": 54.94, "Fe": 55.85, "Co": 58.93, "Ni": 58.69,
    "Cu": 63.55, "Zn": 65.38, "Ga": 69.72, "Ge": 72.63, "As": 74.92, "Se": 78.97, "Br": 79.90, "Kr": 83.80, "Rb": 85.47,
    "Sr": 87.62, "Y": 88.91, "Zr": 91.22, "Nb": 92.91, "Mo": 95.95, "Ru": 101.07, "Rh": 102.91, "Pd": 106.42, "Ag": 107.87,
    "Cd": 112.41, "In": 114.82, "Sn": 118.71, "Sb": 121.76, "Te": 127.60, "I": 126.90, "Xe": 131.29, "Cs": 132.91,
    "Ba": 137.33, "La": 138.91, "W": 183.84, "Pt": 195.08, "Au": 196.97, "Hg": 200.59, "Pb": 207.2, "Bi": 208.98, "U": 238.03,
}
NAMES = {
    "hydrogen": "H", "helium": "He", "lithium": "Li", "beryllium": "Be", "boron": "B", "carbon": "C", "nitrogen": "N",
    "oxygen": "O", "fluorine": "F", "neon": "Ne", "sodium": "Na", "magnesium": "Mg", "aluminium": "Al", "aluminum": "Al",
    "silicon": "Si", "phosphorus": "P", "sulfur": "S", "sulphur": "S", "chlorine": "Cl", "argon": "Ar", "potassium": "K",
    "calcium": "Ca", "titanium": "Ti", "vanadium": "V", "chromium": "Cr", "manganese": "Mn", "iron": "Fe", "cobalt": "Co",
    "nickel": "Ni", "copper": "Cu", "zinc": "Zn", "bromine": "Br", "silver": "Ag", "tin": "Sn", "iodine": "I", "barium": "Ba",
    "platinum": "Pt", "gold": "Au", "mercury": "Hg", "lead": "Pb", "uranium": "U", "strontium": "Sr", "lithium's": "Li",
}


SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


class ChemError(Exception):
    pass


def fix_formula(tok):
    """Speech-to-text writes Fe2O3 as 'Fe203' and H2O as 'H20': turn those zeros back into O."""
    tok = tok.strip()
    return re.sub(r"(?<!1)0", "O", tok) if re.search(r"[A-Z]", tok) else tok


def parse(formula):
    """'Fe2O3' -> {'Fe': 2, 'O': 3}; supports brackets like Ca(OH)2."""
    f = fix_formula(formula).replace(" ", "")
    pos = 0

    def number():
        nonlocal pos
        st = pos
        while pos < len(f) and f[pos].isdigit():
            pos += 1
        return int(f[st:pos]) if pos > st else 1

    def group():
        nonlocal pos
        counts = {}
        while pos < len(f):
            c = f[pos]
            if c == "(":
                pos += 1
                inner = group()
                if pos >= len(f) or f[pos] != ")":
                    raise ChemError(f"Unbalanced brackets in {formula!r}")
                pos += 1
                n = number()
                for el, k in inner.items():
                    counts[el] = counts.get(el, 0) + k * n
            elif c == ")":
                break
            elif c.isupper():
                el = c
                pos += 1
                if pos < len(f) and f[pos].islower():
                    el += f[pos]
                    pos += 1
                if el not in MASS:
                    raise ChemError(f"Unknown element {el!r} in {formula!r}")
                counts[el] = counts.get(el, 0) + number()
            else:
                raise ChemError(f"Can't read the formula {formula!r}")
        return counts

    out = group()
    if pos != len(f) or not out:
        raise ChemError(f"Can't read the formula {formula!r}")
    return out


def molar_mass(formula):
    return sum(MASS[el] * n for el, n in parse(formula).items())


def tex(formula):
    """'Fe2O3' -> \\mathrm{Fe_{2}O_{3}}"""
    f = fix_formula(formula)
    return r"\mathrm{" + re.sub(r"(\d+)", r"_{\1}", f) + "}"


def f2(x, d=3):
    """3 significant figures, keeping trailing zeros (0.0500, 1.50)."""
    if isinstance(x, str):
        return x
    if abs(x) >= 1000:
        return f"{x:.0f}"
    s = f"{x:#.{d}g}"
    return s[:-1] if s.endswith(".") else s


def simplest_ratio(moles):
    """Divide by the smallest, then find a small multiplier that makes everything nearly whole."""
    smallest = min(moles.values())
    ratio = {el: n / smallest for el, n in moles.items()}
    for k in range(1, 7):
        scaled = {el: r * k for el, r in ratio.items()}
        if all(abs(v - round(v)) < 0.1 for v in scaled.values()):
            return ratio, k, {el: int(round(v)) for el, v in scaled.items()}
    return ratio, 1, {el: int(round(v)) for el, v in ratio.items()}


def build_formula(counts, order):
    return "".join(el + (str(counts[el]) if counts[el] != 1 else "") for el in order)


def composition(spec):
    """Empirical formula from masses (or %) and comparison with candidate formulas by % composition."""
    raw = {k: str(v) for k, v in ((spec.get("masses") or {}) or (spec.get("percents") or {})).items()}
    masses = {k: float(v) for k, v in (spec.get("masses") or {}).items()}
    percents = {k: float(v) for k, v in (spec.get("percents") or {}).items()}
    cands = [fix_formula(c) for c in spec.get("candidates") or []]
    data = masses or percents
    if len(data) < 2:
        raise ChemError("Need at least two elements with masses or percentages")
    order = list(data)
    unit = r"\,\text{g}" if masses else r"\,\%"
    lines = [{"tex": r",\quad ".join(f"m(\\mathrm{{{el}}}) = {raw[el]}{unit}" if masses else f"\\mathrm{{{el}}} = {raw[el]}\\%"
                                    for el in data), "note": "What we're given"}]
    moles = {el: v / MASS[el] for el, v in data.items()}
    lines.append({"tex": r",\quad ".join(f"n(\\mathrm{{{el}}}) = \\frac{{{raw[el]}}}{{{MASS[el]:.2f}}} = {f2(moles[el])}\\,\\text{{mol}}"
                                        for el in order),
                  "note": "Moles: mass ÷ atomic mass" if masses else "Assume 100 g, then moles = mass ÷ atomic mass"})
    ratio, k, whole = simplest_ratio(moles)
    lines.append({"tex": r" : ".join(f"\\mathrm{{{el}}}" for el in order) + " = " + " : ".join(f2(ratio[el]) for el in order),
                  "note": "Divide by the smallest number of moles"})
    emp = build_formula(whole, order)
    if k > 1:
        lines.append({"tex": f"\\times {k}:\\quad " + " : ".join(str(whole[el]) for el in order) + rf"\;\Rightarrow\; {tex(emp)}",
                      "note": f"Multiply by {k} to get whole numbers"})
    else:
        lines.append({"tex": rf"\Rightarrow\; {tex(emp)}", "note": "Whole-number ratio"})

    answer = emp
    if cands:
        el0 = order[0]
        total = sum(masses.values()) if masses else 100.0
        sample_pct = (data[el0] / total * 100) if masses else data[el0]
        if masses:
            lines.append({"tex": rf"\%\,\mathrm{{{el0}}}\ \text{{in sample}} = \frac{{{f2(data[el0])}}}{{{f2(total)}}}\times 100 = {sample_pct:.1f}\%",
                          "note": "Percentage of the sample's mass that is " + el0})
        rows, best, best_diff = [], None, 1e9
        for c in cands:
            try:
                comp = parse(c)
            except ChemError:
                continue
            M = molar_mass(c)
            n_el = comp.get(el0, 0)
            pct = MASS[el0] * n_el / M * 100
            top = f"{n_el}\\times {MASS[el0]:.2f}" if n_el != 1 else f"{MASS[el0]:.2f}"
            lines.append({"tex": rf"{tex(c)}:\quad \%\,\mathrm{{{el0}}} = \frac{{{top}}}{{{M:.2f}}}\times 100 = {pct:.1f}\%",
                          "note": f"{c.translate(SUB)}: mass of {el0} in one formula unit ÷ its molar mass"})
            if abs(pct - sample_pct) < best_diff:
                best, best_diff = c, abs(pct - sample_pct)
        if best:
            answer = best
            lines.append({"tex": rf"{sample_pct:.1f}\% \approx {tex(best)}\ \Rightarrow\ \boxed{{{tex(best)}}}",
                          "note": "The option that matches"})
    else:
        lines.append({"tex": rf"\text{{Empirical formula: }}{tex(emp)}", "note": "Answer"})
    return lines


# ------------------------------------------------------------------ read the numbers straight from the question
EL_WORD = r"(" + "|".join(sorted(list(NAMES) + list(MASS), key=len, reverse=True)) + r")"


def _sym(word):
    w = word.strip()
    return NAMES.get(w.lower(), w if w in MASS else None)


def extract(question):
    """Find 'x g of iron', 'y % oxygen' and candidate formulas like FeO / Fe2O3 in a question. None if it isn't one."""
    q = question.replace("grams", "g").replace("gram", "g")
    masses, percents = {}, {}
    for num, el in re.findall(r"(\d+(?:\.\d+)?)\s*g\s+(?:of\s+)?" + EL_WORD + r"\b", q, flags=re.I):
        s = _sym(el)
        if s:
            masses[s] = num
    for num, el in re.findall(r"(\d+(?:\.\d+)?)\s*%\s*(?:of\s+|by mass\s+)?" + EL_WORD + r"\b", q, flags=re.I):
        s = _sym(el)
        if s:
            percents[s] = num
    for el, num in re.findall(EL_WORD + r"\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*%", q, flags=re.I):
        s = _sym(el)
        if s:
            percents.setdefault(s, num)
    cands = []
    for tok in re.findall(r"\b(?:[A-Z][a-z]?\d*){1,6}(?:\([A-Za-z0-9]+\)\d*)?\b", question):
        fixed = fix_formula(tok)
        try:
            comp = parse(fixed)
        except ChemError:
            continue
        if len(comp) >= 2 and fixed not in cands:
            cands.append(fixed)
    data = masses or percents
    if len(data) >= 2 and all(_ in MASS for _ in data):
        return {"kind": "composition", "masses": masses if masses else {}, "percents": percents if not masses else {},
                "candidates": cands}
    return None
