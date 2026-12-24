r"""Compares the counts of DFlux and SpaceB's DFlash2 with those of our DFlash, and applies the limits of E042 and E043.

    python -I results\feasibility\limits.py

The limits were written down before any count: research\better-drafts.md, section 4, and experiments\LEDGER.md. This script
only reads the files that run_config.py wrote here and, for our DFlash on the 20 tuning prompts, ..\drafting-ideas\e015.json.
Every speed it prints is calculated from the counts, never measured.
"""
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
HELPERS = {"dflux": "DFlux", "spaceb": "DFlash2 by SpaceB"}
OURS = {5: HERE / "dflash-7.json", 20: HERE.parent / "drafting-ideas" / "e015.json"}
PROSE, EASY = ("factual", "summary", "creative"), ("code", "reasoning")
TOKEN_MS = 164  # one token without a helper
# One round: 201 ms for checking 8 tokens and everything around it, plus the guessing. Only our DFlash's guessing time is
# measured. The other two are calculated, with the short word table that a timed run needs.
ROUND_MS = {"dflash": 201 + 42.6, "dflux": 201 + 43, "spaceb": 201 + 47}


def answers(path, count):
    """The answers of a finished count, by prompt. None if there is no complete one yet."""
    if not path.exists():
        return None
    found = {(a["prompt"], a["number"]): a for a in json.loads(path.read_text(encoding="utf-8"))["answers"] if a.get("rounds")}
    return found if len(found) == count else None


def usable(found, types):
    """Usable tokens per round, over all rounds of these prompt types together."""
    chosen = [a for (prompt, _), a in found.items() if prompt.split("-")[0] in types]
    return 1 + sum(a["accepted"] for a in chosen) / sum(a["rounds"] for a in chosen)


def median_speedup(found, helper):
    return statistics.median((1 + a["accepted"] / a["rounds"]) * TOKEN_MS / ROUND_MS[helper] for a in found.values())


def compare(helper, count):
    """Prints both helpers side by side. Returns the usable tokens of both by type, or None if a count is missing."""
    new = answers(HERE / (f"{helper}-7.json" if count == 5 else f"{helper}-7-tuning.json"), count)
    ours = answers(OURS[count], count)
    if not new or not ours:
        print(f"  {count} prompts: no complete count of {'this helper' if not new else 'our DFlash'} yet")
        return None
    if new.keys() != ours.keys():
        raise SystemExit("the two counts used different prompts")
    print(f"  {count} prompts, usable tokens per round, our DFlash in brackets:")
    both = {types: (usable(new, types), usable(ours, types)) for types in [*((t,) for t in PROSE + EASY), PROSE, EASY]}
    for types, (a, b) in both.items():
        print(f"    {' + '.join(types):30} {a:.2f} ({b:.2f})")
    print(f"    {'median speedup, calculated':30} {median_speedup(new, helper):.2f}x ({median_speedup(ours, 'dflash'):.2f}x)")
    return both


def verdict(helper):
    five = compare(helper, 5)
    if not five:
        return "open"
    if min(five[(t,)][0] for t in EASY) < 4:
        return "code or reasoning is below 4 usable tokens: suspect the conversion, not the helper"
    if five[PROSE][0] <= five[PROSE][1]:
        return "early stop: no better than our DFlash on factual, summary and creative together"
    twenty = compare(helper, 20)
    if not twenty:
        return "no early stop, so count the 20 tuning prompts"
    faster = {types: a / b * ROUND_MS["dflash"] / ROUND_MS[helper] for types, (a, b) in twenty.items()}
    print(f"    calculated speed against our DFlash: prose {faster[PROSE]:.3f} (at least 1.08 needed), "
          f"code and reasoning {faster[EASY]:.3f} (at least 0.95 needed)")
    return "passed, so it gets a timed run" if faster[PROSE] >= 1.08 and faster[EASY] >= 0.95 else "stopped by the limit"


for key, label in HELPERS.items():
    print(label)
    print(f"  -> {verdict(key)}\n")
