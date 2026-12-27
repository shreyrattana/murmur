"""Exact worked maths with SymPy. The LLM only describes the problem; every number here is computed."""
import re

import sympy as sp
from sympy.parsing.sympy_parser import (convert_xor, implicit_multiplication_application, parse_expr,
                                        standard_transformations)

TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
ALLOWED_FUNCS = {"sin", "cos", "tan", "asin", "acos", "atan", "sqrt", "log", "ln", "exp", "pi", "E", "abs", "Abs",
                 "sinh", "cosh", "tanh", "sec", "csc", "cot", "factorial", "oo", "I"}
SAFE_CHARS = re.compile(r"^[A-Za-z0-9_+\-*/^().,=\s]*$")


class MathError(Exception):
    pass


def _parse(s, local=None, evaluate=True):
    s = (s or "").strip().replace("×", "*").replace("÷", "/").replace("−", "-").replace("²", "^2").replace("³", "^3")
    s = s.replace("π", "pi").replace("√", "sqrt")
    if not s or not SAFE_CHARS.match(s):
        raise MathError(f"Can't read the expression {s!r}")
    for name in re.findall(r"[A-Za-z_][A-Za-z_0-9]*", s):
        if len(name) > 3 and name not in ALLOWED_FUNCS:
            raise MathError(f"Unknown name {name!r}")
    loc = {"ln": sp.log, "e": sp.E, "abs": sp.Abs}
    loc.update(local or {})
    try:
        return parse_expr(s, transformations=TRANSFORMS, local_dict=loc, evaluate=evaluate)
    except Exception as e:
        raise MathError(f"Can't read {s!r}: {e}")


def _eq(s, local=None):
    if "=" in s:
        a, b = s.split("=", 1)
        return sp.Eq(_parse(a, local), _parse(b, local), evaluate=False)
    return sp.Eq(_parse(s, local), 0, evaluate=False)


L = sp.latex


def _num(x):
    try:
        v = float(sp.N(x))
    except Exception:
        return L(x)
    if v == int(v) and abs(v) < 1e12:
        return str(int(v))
    return f"{v:.4g}"


def solve(spec):
    var = sp.Symbol(spec.get("var") or "x")
    eq = _eq(spec["expr"], {var.name: var})
    lines = [{"tex": L(eq), "note": "The equation"}]
    zero = sp.expand(eq.lhs - eq.rhs)
    if eq.rhs != 0:
        lines.append({"tex": L(zero) + " = 0", "note": "Move everything to one side"})
    poly = sp.Poly(zero, var) if zero.is_polynomial(var) else None
    sols = sp.solve(zero, var)
    if poly is not None and poly.degree() == 1:
        a, b = poly.all_coeffs()
        lines.append({"tex": f"{L(a * var)} = {L(-b)}", "note": "Get the x term on its own"})
        lines.append({"tex": f"{L(var)} = {L(sp.nsimplify(-b / a))}", "note": "Divide both sides"})
    elif poly is not None and poly.degree() == 2:
        f = sp.factor(zero)
        nonconst = [a for a in sp.Mul.make_args(f) if a.has(var)]
        if len(nonconst) >= 2 or (len(nonconst) == 1 and nonconst[0].is_Pow):
            lines.append({"tex": L(f) + " = 0", "note": "Factor it"})
            lines.append({"tex": r"\Rightarrow\; " + r",\quad ".join(f"{L(var)} = {L(s)}" for s in sols), "note": "Each bracket can be zero"})
        else:
            a, b, c = poly.all_coeffs()
            lines.append({"tex": rf"{L(var)} = \frac{{-b \pm \sqrt{{b^2 - 4ac}}}}{{2a}},\; a={L(a)},\, b={L(b)},\, c={L(c)}",
                          "note": "Use the quadratic formula"})
            lines.append({"tex": rf"{L(var)} = \frac{{{L(-b)} \pm \sqrt{{{L(b**2 - 4*a*c)}}}}}{{{L(2*a)}}}", "note": "Put the numbers in"})
            lines.append({"tex": r",\quad ".join(f"{L(var)} = {L(sp.simplify(s))}" + (rf" \approx {_num(s)}" if not s.is_Integer else "") for s in sols),
                          "note": "The two answers"})
    else:
        lines.append({"tex": r",\quad ".join(f"{L(var)} = {L(s)}" for s in sols) or r"\text{no solution}", "note": "Solve"})
    return lines


def diff(spec):
    var = sp.Symbol(spec.get("var") or "x")
    f = _parse(spec["expr"], {var.name: var})
    lines = [{"tex": rf"\frac{{d}}{{d{L(var)}}}\left({L(f)}\right)", "note": "Differentiate"}]
    if f.is_Add and len(f.args) > 1:
        terms = [sp.diff(t, var) for t in sp.Add.make_args(f)]
        lines.append({"tex": " + ".join(f"({L(t)})" for t in terms), "note": "One term at a time"})
    lines.append({"tex": f"= {L(sp.simplify(sp.diff(f, var)))}", "note": "Answer"})
    return lines


def integrate(spec):
    var = sp.Symbol(spec.get("var") or "x")
    f = _parse(spec["expr"], {var.name: var})
    F = sp.integrate(f, var)
    lo, hi = spec.get("lower"), spec.get("upper")
    if lo is None or hi is None or lo == "" or hi == "":
        return [{"tex": rf"\int {L(f)}\, d{L(var)}", "note": "Integrate"},
                {"tex": f"= {L(F)} + C", "note": "Answer (plus a constant)"}]
    a, b = _parse(str(lo)), _parse(str(hi))
    val = sp.simplify(F.subs(var, b) - F.subs(var, a))
    return [{"tex": rf"\int_{{{L(a)}}}^{{{L(b)}}} {L(f)}\, d{L(var)}", "note": "Area under the curve"},
            {"tex": rf"= \left[{L(F)}\right]_{{{L(a)}}}^{{{L(b)}}}", "note": "Find the antiderivative"},
            {"tex": rf"= \left({L(F.subs(var, b))}\right) - \left({L(F.subs(var, a))}\right)", "note": "Top limit minus bottom"},
            {"tex": f"= {L(val)}" + (rf" \approx {_num(val)}" if not val.is_Integer else ""), "note": "Answer"}]


def transform(spec, how):
    f = _parse(spec["expr"])
    out = {"simplify": sp.simplify, "expand": sp.expand, "factor": sp.factor}[how](f)
    return [{"tex": L(f), "note": "Start"}, {"tex": f"= {L(out)}", "note": how.capitalize()}]


def evaluate(spec):
    shown = _parse(spec["expr"], evaluate=False)
    exact = sp.nsimplify(sp.simplify(_parse(spec["expr"])))
    lines = [{"tex": L(shown), "note": "Work it out"}]
    lines.append({"tex": f"= {L(exact)}" + (rf" \approx {_num(exact)}" if not exact.is_Integer else ""), "note": "Answer"})
    return lines


def formula(spec):
    """A physics/word problem: formula + known values -> rearrange -> substitute -> answer with units."""
    values = {k: float(v) for k, v in (spec.get("values") or {}).items() if _isnum(v)}
    units = spec.get("units") or {}
    eq = _eq(spec["formula"])
    syms = {s.name: s for s in eq.free_symbols}
    find = spec.get("find") or ""
    if find not in syms:
        missing = [n for n in syms if n not in values]
        if len(missing) != 1:
            raise MathError("Not sure which quantity to find")
        find = missing[0]
    target = syms[find]
    lines = [{"tex": L(eq), "note": "The formula"}]
    sols = sp.solve(sp.Eq(eq.lhs, eq.rhs), target)
    if not sols:
        raise MathError("Couldn't rearrange the formula")
    known = {syms[k]: v for k, v in values.items() if k in syms}

    def score(sol):
        try:
            v = complex(sp.N(sol.subs(known)))
            return 0 if (abs(v.imag) < 1e-9 and v.real >= 0) else 1
        except Exception:
            return 2
    expr = sorted(sols, key=score)[0]
    if not (isinstance(eq.lhs, sp.Symbol) and eq.lhs == target):
        lines.append({"tex": f"{L(target)} = {L(expr)}", "note": f"Rearrange for {find}"})

    def with_unit(sym):
        u = units.get(sym.name, "")
        v = values[sym.name]
        num = f"{v:g}"
        return rf"{num}\,\text{{{u}}}" if u else num
    subs_tex = L(expr)
    for name in sorted(values, key=len, reverse=True):
        if name in syms:
            subs_tex = re.sub(rf"(?<![A-Za-z\\]){re.escape(L(syms[name]))}(?![A-Za-z])", lambda _m, n=name: "(" + with_unit(syms[n]) + ")", subs_tex)
    lines.append({"tex": f"{L(target)} = {subs_tex}", "note": "Put in the numbers"})
    val = expr.subs({syms[k]: v for k, v in values.items() if k in syms})
    unit = units.get(find, "")
    lines.append({"tex": rf"{L(target)} = {_num(val)}" + (rf"\,\text{{{unit}}}" if unit else ""), "note": "Answer"})
    return lines


def _isnum(v):
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def work(spec):
    kind = (spec.get("kind") or "").lower()
    if kind == "solve":
        return solve(spec)
    if kind in ("diff", "differentiate", "derivative"):
        return diff(spec)
    if kind in ("integrate", "integral"):
        return integrate(spec)
    if kind in ("simplify", "expand", "factor"):
        return transform(spec, kind)
    if kind == "formula":
        return formula(spec)
    if kind in ("evaluate", "calculate", "compute"):
        return evaluate(spec)
    raise MathError(f"Unknown kind of maths {kind!r}")


# ------------------------------------------------------------------ derivations
GREEK = {"w": r"\omega", "omega": r"\omega", "a": r"\theta", "theta": r"\theta", "phi": r"\phi", "alpha": r"\alpha",
         "beta": r"\beta", "mu": r"\mu", "rho": r"\rho", "lam": r"\lambda", "tau": r"\tau"}


def system(spec):
    """Physics derivation: the model gives the setup equations; SymPy eliminates the unknowns.

    spec = {"equations": ["N*cos(a) = m*g", ...], "notes": [...], "find": "w^2" | "w",
            "unknowns": ["N", "a"], "greek": {"w": "omega", "a": "theta"}}
    """
    uni = {"μ": "mu", "ω": "w", "θ": "a", "Ω": "w", "φ": "phi", "α": "alpha", "λ": "lam", "ρ": "rho", "τ": "tau", "²": "^2"}

    def fix(t):
        t = str(t)
        for k, v in uni.items():
            t = t.replace(k, v)
        t = re.sub(r"\([^)]*[A-Za-z]{4,}[^)]*\)", "", t)   # drop notes like "(at minimum speed)"
        return t.replace("theta", "a").replace("omega", "w")
    spec = dict(spec, equations=[fix(e) for e in spec.get("equations", [])], find=fix(spec.get("find", "")),
                unknowns=[fix(u) for u in spec.get("unknowns", [])])
    eq_strs = [e for e in spec.get("equations", []) if isinstance(e, str) and e.strip()]
    # "At the minimum speed, T is zero" in a note but missing from the equations: add it.
    for note in spec.get("notes") or []:
        for z in re.findall(r"\b(?:tension|force|friction)?\s*([A-Za-z]{1,2})\s+(?:is|becomes|=|equals)\s+(?:zero|0)\b", str(note)):
            if any(re.search(rf"\b{z}\b", e) for e in eq_strs) and not any(re.match(rf"^\s*{z}\s*=\s*0\s*$", e) for e in eq_strs):
                eq_strs.append(f"{z} = 0")
    if not eq_strs:
        raise MathError("No equations to work with")
    names = set()
    for e in eq_strs:
        names |= set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", e))
    names -= ALLOWED_FUNCS | {"sin", "cos", "tan", "sqrt"}
    syms = {n: sp.Symbol(n, positive=True) for n in names}
    # forces that are zero ("T = 0" at the minimum speed) are substituted, since every symbol is taken as positive
    zero = {n for e in eq_strs for n in re.findall(r"^\s*([A-Za-z_][A-Za-z_0-9]*)\s*=\s*0\s*$", e)}
    zero_eqs = [e for e in eq_strs if re.match(r"^\s*[A-Za-z_][A-Za-z_0-9]*\s*=\s*0\s*$", e)]
    eq_strs = [e for e in eq_strs if e not in zero_eqs]
    eqs = [_eq(e, syms) for e in eq_strs]
    if zero:
        eqs = [sp.Eq(e.lhs.subs({syms[z]: 0 for z in zero}), e.rhs.subs({syms[z]: 0 for z in zero}), evaluate=False) for e in eqs]
    names_tex = {sp.Symbol(n, positive=True): sp.Symbol(GREEK.get(n.lower(), n)) for n in names
                 if n.lower() in GREEK or (spec.get("greek") or {}).get(n)}
    for n, g in (spec.get("greek") or {}).items():
        if n in syms and isinstance(g, str):
            names_tex[syms[n]] = sp.Symbol("\\" + g.strip("\\")) if g.isalpha() and len(g) > 1 else sp.Symbol(g)
    tex_names = {k: v.name for k, v in names_tex.items()}
    T = lambda ex: sp.latex(ex, symbol_names=tex_names)  # noqa: E731
    notes = list(spec.get("notes") or [])
    lines = [{"tex": T(sp.Eq(e.lhs, e.rhs, evaluate=False)).replace("=", "=", 1) if False else f"{T(e.lhs)} = {T(e.rhs)}",
              "note": notes[i] if i < len(notes) else f"Equation {i + 1}"} for i, e in enumerate(eqs)]

    find_s = (spec.get("find") or "").replace(" ", "")
    m = re.match(r"^([A-Za-z_][A-Za-z_0-9]*)(?:\^(\d+)|\*\*(\d+))?$", find_s)
    if not m or m.group(1) not in syms:
        raise MathError(f"Don't know what to solve for ({find_s!r})")
    target = syms[m.group(1)]
    power = int(m.group(2) or m.group(3) or 1)
    unknowns = [syms[u] for u in (spec.get("unknowns") or []) if u in syms and syms[u] != target and u not in zero]
    if zero:
        lines.append({"tex": r",\; ".join(f"{T(syms[z])} = 0" for z in sorted(zero)), "note": "At the limit this force is zero"})

    # A tidy middle step: dividing two equations that share an unknown (like N or T) cancels it.
    for i in range(len(eqs)):
        for j in range(len(eqs)):
            if i == j:
                continue
            a, b = eqs[i], eqs[j]
            try:
                if a.lhs == 0 or a.rhs == 0:
                    continue
                left, right = sp.simplify(b.lhs / a.lhs), sp.simplify(b.rhs / a.rhs)
            except Exception:
                continue
            gone = [u for u in unknowns if (b.lhs.has(u) or b.rhs.has(u)) and not (left.has(u) or right.has(u))]
            if gone and left != right:
                lines.append({"tex": f"{T(left)} = {T(right)}",
                              "note": f"Divide ({j + 1}) by ({i + 1}): {', '.join(str(g) for g in gone)} cancels"})
                break
        else:
            continue
        break

    sols = sp.solve(eqs, [target] + unknowns, dict=True)
    if not sols:
        left = [u.name for u in unknowns]
        raise MathError("Couldn't get rid of the unknowns: " + ", ".join(left))
    import random
    rnd = random.Random(7)

    def realness(v):
        """How often this answer is a positive real number for sensible sample values."""
        good = 0
        for _ in range(6):
            vals = {s_: rnd.uniform(1.0, 3.0) for s_ in v.free_symbols}
            big = [s_ for s_ in v.free_symbols if s_.name in ("R", "L", "H")]
            for s_ in big:
                vals[s_] = rnd.uniform(4.0, 6.0)  # lengths like the bowl or string radius are the big ones
            try:
                z = complex(sp.N(v.subs(vals)))
                good += abs(z.imag) < 1e-9 and z.real > 0
            except Exception:
                pass
        return good

    cands = []
    for s_ in sols:
        if target in s_:
            v = sp.simplify(s_[target] ** power)
            if not v.free_symbols & set(unknowns):
                cands.append(v)
    if not cands:
        left = sorted({u.name for s_ in sols if target in s_ for u in s_[target].free_symbols if u in unknowns} or
                      {u.name for u in unknowns})
        raise MathError("Couldn't get rid of the unknowns: " + ", ".join(left))
    val = max(cands, key=realness)
    val = sp.simplify(sp.radsimp(val))
    # Prefer one neat square root: v = sqrt(g r tan(theta)) instead of sqrt(g) sqrt(r) sqrt(tan(theta))
    try:
        roots = [x for x in sp.Mul.make_args(val) if isinstance(x, sp.Pow) and x.exp == sp.Rational(1, 2)]
        if power == 1 and len(roots) >= 2:
            sq = sp.simplify(sp.powsimp(sp.expand_power_base(val ** 2, force=True), force=True))
            if not any(isinstance(x, sp.Pow) and x.exp.is_Rational and x.exp.q == 2 for x in sp.preorder_traversal(sq)):
                k, rest = sq.as_independent(*[x for x in sq.free_symbols], as_Add=False)
                neat = sp.sqrt(k) * sp.Pow(rest, sp.Rational(1, 2), evaluate=False)
                val = neat
    except Exception:
        pass
    uni = {"w": "ω", "omega": "ω", "a": "θ", "theta": "θ", "phi": "φ", "mu": "μ"}
    nm = uni.get(m.group(1).lower(), m.group(1))
    lines.append({"tex": f"{T(target ** power)} = {T(val)}", "note": "Solve for " + (nm + "²" if power == 2 else nm)})
    return lines


_work_basic = work


def work(spec):  # noqa: F811
    if (spec.get("kind") or "").lower() in ("system", "derive", "derivation"):
        return system(spec)
    if (spec.get("kind") or "").lower() in ("composition", "empirical"):
        from . import chem
        return chem.composition(spec)
    return _work_basic(spec)
