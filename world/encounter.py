"""MathRPG encounters, first-order fragment (21.11.2026): ε-δ claims played as Hintikka games, in ASCII.

    py -3 world/encounter.py            # play (menu)
    py -3 world/encounter.py check      # check encounters.toml against the Lean file, then a self-test of L6

A play: the Refuter picks ε > 0, the Prover answers δ > 0, the Refuter picks x with |x − x0| < δ, and the play
is decided by the exact inequality |f(x) − L| < ε (rational arithmetic, no floating point).
L6 in this fragment: the side named `certified` in encounters.toml plays exactly the strategy whose winning is a
kernel-checked theorem in MathRPGLean/EpsDelta.lean. Winning plays is not a proof; holding a certificate is.

formal-foundations.md: §4.1 first-order encounters, §4.5 Refuter wins, §2.4 L6. Standard library only.
"""
from __future__ import annotations

import re
import sys
import tomllib
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIDTH = 92


# --- the engine's tables (until the binding language §24 can express functions and strategies) ------------------
FUNCTIONS = {
    "square": lambda x: x * x,
    "step": lambda x: Q(0) if x < 0 else Q(1),
    "const_seven": lambda x: Q(7),
    "identity": lambda x: x,
    "linear": lambda x: 3 * x,
    "square_plus_linear": lambda x: x * x + 3 * x,
    "cube": lambda x: x * (x * x),
}
# how each engine function is written in Lean, so the TOML can be checked against the Lean claim
LEAN_FORM = {"square": "x ^ 2", "step": "step x", "const_seven": "constSeven x", "identity": "x",
             "linear": "3 * x", "square_plus_linear": "x ^ 2 + 3 * x", "cube": "x * x ^ 2"}


def lean_claim_text(lean: str, name: str) -> str | None:
    """The statement of `theorem <short name> :` in the Lean file (up to ':=' or 'by'), whitespace-normalised."""
    short = name.rsplit(".", 1)[-1]
    m = re.search(rf"^theorem {re.escape(short)}\b(.*?)(?::=|\bby\b)", lean, re.M | re.S)
    return " ".join(m.group(1).split()) if m else None


def square_delta(eps: Q) -> Q:          # MathRPG.EpsDelta.squareDelta
    return min(Q(1), eps / 5)


def const_delta(eps: Q) -> Q:           # MathRPG.EpsDelta.constDelta
    return Q(1)


def identity_delta(eps: Q) -> Q:        # MathRPG.EpsDelta.identityDelta
    return eps


def linear_delta(eps: Q) -> Q:          # MathRPG.EpsDelta.linearDelta
    return eps / 3


def sum_delta(eps: Q) -> Q:             # MathRPG.EpsDelta.sumDelta: the ε/2 split between two allies
    return min(square_delta(eps / 2), linear_delta(eps / 2))


def product_delta(eps: Q) -> Q:         # MathRPG.EpsDelta.productDelta
    return min(identity_delta(eps / 18), square_delta(eps / 4))


STRATEGIES = {
    "square_delta": {"side": "Prover", "delta": square_delta},
    "const_delta": {"side": "Prover", "delta": const_delta},
    "identity_delta": {"side": "Prover", "delta": identity_delta},
    "linear_delta": {"side": "Prover", "delta": linear_delta},
    "sum_delta": {"side": "Prover", "delta": sum_delta},
    "product_delta": {"side": "Prover", "delta": product_delta},
    "step_refuter": {"side": "Refuter", "eps": lambda: Q(1, 2), "x": lambda x0, delta: x0 - delta / 2},
}


# --- one play -----------------------------------------------------------------------------------------------------
def gap(enc: dict, x: Q) -> Q:
    return abs(FUNCTIONS[enc["f"]](x) - Q(enc["L"]))


def prover_holds(enc: dict, eps: Q, x: Q) -> bool:
    """The atomic goal of a play: |f(x) − L| < ε."""
    return gap(enc, x) < eps


def search_breach(enc: dict, eps: Q, delta: Q) -> Q | None:
    """An uncertified Refuter: look for x with |x − x0| < δ and |f(x) − L| ≥ ε, near both ends and inside."""
    x0 = Q(enc["x0"])
    candidates = [x0 + sign * delta * (1 - Q(1, 2 ** k)) for k in range(1, 64) for sign in (1, -1)]
    candidates += [x0 + delta * Q(i, 64) for i in range(-63, 64)]
    for x in sorted(candidates, key=lambda c: -abs(c - x0)):
        if not prover_holds(enc, eps, x):
            return simplest(enc, eps, delta, x)
    return None


def simplest(enc: dict, eps: Q, delta: Q, x: Q) -> Q:
    """A short decimal that is still a breach, so the player can read and check it."""
    x0 = Q(enc["x0"])
    for digits in range(1, 40):
        scale = 10 ** digits
        for y in (Q(int(x * scale), scale), Q(int(x * scale) + (1 if x > 0 else -1), scale)):
            if abs(y - x0) < delta and not prover_holds(enc, eps, y):
                return y
    return x


# --- showing numbers ----------------------------------------------------------------------------------------------
def show(q: Q) -> str:
    """Exact if the number is a short decimal or a small fraction, otherwise ≈ with 8 significant digits."""
    for digits in range(0, 13):
        if (q * 10 ** digits).denominator == 1:
            text = f"{q:.{digits}f}" if digits else str(q.numerator)
            return text
    if q.denominator < 10_000:
        return f"{q.numerator}/{q.denominator}"
    return f"≈{float(q):.8g}"


def read_number(prompt: str, positive: bool = False, near: tuple[Q, Q] | None = None) -> Q:
    while True:
        text = input(prompt).strip().replace(",", ".")
        if text.lower() in ("q", "quit", "exit"):
            raise KeyboardInterrupt
        try:
            value = Q(text)
        except (ValueError, ZeroDivisionError):
            print("    write a number such as 0.01, 1/100 or 1e-3 (q quits)")
            continue
        if positive and value <= 0:
            print("    it must be greater than 0")
            continue
        if near and not abs(value - near[0]) < near[1]:
            print(f"    x must satisfy |x − {show(near[0])}| < {show(near[1])}")
            continue
        return value


def box(lines: list[str]) -> str:
    bar = "+" + "-" * (WIDTH - 2) + "+"
    rows = []
    for line in lines:
        if len(line) <= WIDTH - 4:
            rows.append(line)
            continue
        indent = " " * (len(line) - len(line.lstrip()) + 2)
        parts = wrap(line, WIDTH - 4 - len(indent)) or [""]
        rows += [line[:len(indent) - 2] + parts[0]] + [indent + part for part in parts[1:]]
    return "\n".join([bar] + ["| " + row.ljust(WIDTH - 4) + " |" for row in rows] + [bar])


def wrap(text: str, width: int = WIDTH - 4) -> list[str]:
    out, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return out + ([line] if line else [])


# --- the two roles ------------------------------------------------------------------------------------------------
REFUTER_SCHEDULE = [Q(1), Q(1, 10), Q(1, 1000)]


def verdict(enc: dict, eps: Q, x: Q) -> bool:
    holds = prover_holds(enc, eps, x)
    sign = "<" if holds else "≥"
    print(f"    f(x) = {enc['f_says']} at x = {show(x)}:  |f(x) − {enc['L']}| = {show(gap(enc, x))} {sign} ε = {show(eps)}")
    return holds


def play_as_prover(enc: dict) -> None:
    cert = enc["certified"]
    refuter_certified = cert["side"] == "Refuter"
    x0 = Q(enc["x0"])
    won = 0
    print("\nYou are the Prover. The Refuter names ε; you answer δ; the Refuter then hunts for an x that breaks it.")
    if refuter_certified:
        print("(The Refuter here plays a certified strategy. See whether you can still survive a play.)")
    plays = 3
    for n in range(1, plays + 1):
        eps = STRATEGIES[cert["strategy"]]["eps"]() if refuter_certified else REFUTER_SCHEDULE[n - 1]
        print(f"\n  Play {n}/{plays}.  Refuter: ε = {show(eps)}")
        delta = read_number("  Your δ > ", positive=True)
        if refuter_certified:
            x = STRATEGIES[cert["strategy"]]["x"](x0, delta)
            print(f"  Refuter (certified): x = {show(x)}")
        else:
            x = search_breach(enc, eps, delta)
            if x is None:
                print(f"  Refuter searched |x − {enc['x0']}| < {show(delta)} and found no breach.")
                print("  ✓ Play won.")
                won += 1
                continue
            print(f"  Refuter: x = {show(x)}")
        if verdict(enc, eps, x):
            print("  ✓ Play won.")
            won += 1
        else:
            print("  ✗ Breach. The Refuter wins this play.")
    summary(enc, f"You won {won} of {plays} plays as the Prover.")


def play_as_refuter(enc: dict) -> None:
    cert = enc["certified"]
    prover_certified = cert["side"] == "Prover"
    x0 = Q(enc["x0"])
    won = 0
    print("\nYou are the Refuter. You name ε; the Prover answers δ; you pick x with |x − x0| < δ to break the claim.")
    if prover_certified:
        print("(The Prover here plays a certified strategy. Try anyway.)")
    plays = 3
    for n in range(1, plays + 1):
        print(f"\n  Play {n}/{plays}.")
        eps = read_number("  Your ε > ", positive=True)
        if prover_certified:
            delta = STRATEGIES[cert["strategy"]]["delta"](eps)
            print(f"  Prover (certified): δ = {show(delta)}")
        else:
            delta = eps / 2
            print(f"  Prover (no certificate, bluffing): δ = {show(delta)}")
        x = read_number(f"  Your x (|x − {enc['x0']}| < {show(delta)}) > ", near=(x0, delta))
        if verdict(enc, eps, x):
            print("  ✗ The inequality holds. The Prover wins this play.")
        else:
            print("  ✓ Breach! You win this play.")
            won += 1
    summary(enc, f"You won {won} of {plays} plays as the Refuter.")


def summary(enc: dict, line: str) -> None:
    cert = enc["certified"]
    text = [line, "", "Winning plays is not a proof. The certificate decides (L6):",
            f"  the {cert['side']} holds a kernel-checked winning strategy: {cert['says']}",
            f"  Lean: {cert['lean_certificate']}"]
    if cert["side"] == "Refuter":
        text += [f"  so the claim is false: {enc['lean_claim']}", "  This encounter is a defeated variant (§4.5)."]
    else:
        text += [f"  so the claim is a theorem: {enc['lean_claim']}"]
    print("\n" + box(text))


def intro(enc: dict) -> None:
    lines = [enc["title"].upper(), f"the {enc['epithet']}", ""] + wrap(enc["claim"])
    if enc.get("link"):
        lines += [""] + wrap(enc["link"])
    lines += ["", f"Lean: {enc['lean_claim']}", f"Scenery: {enc['scenery']}"]
    print("\n" + box(lines))


# --- loading and checking -----------------------------------------------------------------------------------------
def load() -> dict:
    return tomllib.loads((ROOT / "world" / "encounters.toml").read_text(encoding="utf-8"))


ENCOUNTER_KEYS = {"id", "title", "epithet", "claim", "f", "f_says", "x0", "L", "lean_claim", "link", "scenery",
                  "trial_for", "certified"}
CERTIFIED_KEYS = {"side", "strategy", "says", "lean_strategy", "lean_certificate"}


def check_bindings(spec: dict) -> list[str]:
    """Every Lean name must be declared in the Lean file, and every engine name must exist with the right side."""
    problems = []
    if spec.get("encounters") != 1:
        problems.append("V1: unknown encounter binding version")
    for key in spec:
        if key not in ("encounters", "lean_file", "encounter"):
            problems.append(f"V1: unknown key '{key}'")
    for enc in spec.get("encounter", []):
        for key in enc:
            if key not in ENCOUNTER_KEYS:
                problems.append(f"V1: unknown key 'encounter.{key}' in {enc.get('id', '?')}")
        for key in enc.get("certified", {}):
            if key not in CERTIFIED_KEYS:
                problems.append(f"V1: unknown key 'certified.{key}' in {enc.get('id', '?')}")
    lean = (ROOT / spec["lean_file"]).read_text(encoding="utf-8")
    namespace = re.search(r"^namespace (\S+)", lean, re.M)
    declared = {f"{namespace.group(1)}.{m}" for m in re.findall(r"^(?:noncomputable )?(?:def|theorem) (\S+)", lean, re.M)}
    for enc in spec["encounter"]:
        cert = enc["certified"]
        for key in ("lean_claim",):
            if enc[key] not in declared:
                problems.append(f"{enc['id']}: {enc[key]} is not declared in {spec['lean_file']}")
        for key in ("lean_strategy", "lean_certificate"):
            if key in cert and cert[key] not in declared:
                problems.append(f"{enc['id']}: {cert[key]} is not declared in {spec['lean_file']}")
        if enc["f"] not in FUNCTIONS:
            problems.append(f"{enc['id']}: unknown function {enc['f']}")
        # V7: the game plays the claim Lean proved: same point, same limit, same function
        text = lean_claim_text(lean, enc["lean_claim"])
        if text is None:
            problems.append(f"V7: {enc['id']}: cannot read the statement of {enc['lean_claim']}")
        else:
            want = [f"|x - {enc['x0']}| < δ", f"|{LEAN_FORM.get(enc['f'], '?')} - {enc['L']}| < ε"]
            for piece in want:
                if piece not in text:
                    problems.append(f"V7: {enc['id']}: the Lean claim does not contain '{piece}': the game would play a different claim")
        strategy = STRATEGIES.get(cert["strategy"])
        if strategy is None or strategy["side"] != cert["side"]:
            problems.append(f"{enc['id']}: strategy {cert['strategy']} is unknown or plays the wrong side")
    return problems


def self_test(spec: dict) -> list[str]:
    """L6 on samples: the certified side never loses a play against an exhaustive opponent search."""
    problems = []
    tries = [Q(1, 10 ** k) * m for k in range(0, 7) for m in (1, 3, 7)] + [Q(5), Q(100)]
    for enc in spec["encounter"]:
        cert = enc["certified"]
        strategy = STRATEGIES[cert["strategy"]]
        x0 = Q(enc["x0"])
        for value in tries:
            if cert["side"] == "Prover":
                if search_breach(enc, value, strategy["delta"](value)) is not None:
                    problems.append(f"{enc['id']}: certified δ loses at ε = {value}")
            else:
                eps, x = strategy["eps"](), strategy["x"](x0, value)
                if not abs(x - x0) < value or prover_holds(enc, eps, x):
                    problems.append(f"{enc['id']}: certified Refuter loses at δ = {value}")
    return problems


def menu(spec: dict) -> None:
    encounters = spec["encounter"]
    while True:
        print("\n" + box(["MATHRPG  ·  ENCOUNTERS (ε-δ)", ""] +
                         [f"{i}. {e['title']:<24} {e['f_says']} near {e['x0']}, claimed limit {e['L']}"
                          for i, e in enumerate(encounters, 1)] + ["", "q. quit"]))
        choice = input("Choose an encounter > ").strip().lower()
        if choice in ("q", "quit", "exit"):
            return
        if not (choice.isdigit() and 1 <= int(choice) <= len(encounters)):
            continue
        enc = encounters[int(choice) - 1]
        intro(enc)
        role = input("Play as  p = Prover (you answer δ)  or  r = Refuter (you pick ε and x)  > ").strip().lower()
        try:
            if role.startswith("p"):
                play_as_prover(enc)
            elif role.startswith("r"):
                play_as_refuter(enc)
        except KeyboardInterrupt:
            print("\n  (encounter left)")
        input("\nEnter to return to the menu > ")


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    spec = load()
    problems = check_bindings(spec)
    if argv[:1] == ["check"]:
        problems += [] if problems else self_test(spec)
        print(f"{len(spec['encounter'])} encounters: " + ("bindings and L6 samples hold" if not problems else "PROBLEMS"))
        for problem in problems:
            print("  " + problem)
        return 1 if problems else 0
    if problems:
        print("encounters refused:\n  " + "\n  ".join(problems))
        return 1
    try:
        menu(spec)
    except (KeyboardInterrupt, EOFError):
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
