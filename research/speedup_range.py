r"""How far off can a speedup be? For every setup of one session: the median speedup in writing, with 95% ranges. It only reads the saved records of
the harness, starts no engine and changes nothing.

    python -I -B research\speedup_range.py SESSION                  every setup of this session against server-default
    python -I -B research\speedup_range.py SESSION --base NAME      against another setup, for example one helper against the other
    python -I -B research\speedup_range.py SESSION --kind headline  only if a session holds both short answers and continuous writing
    python -I -B research\speedup_range.py check                    the self-test. It writes nothing

SESSION is the ID that stands in every record, for example 20261224T142107Z. In the lists of results\phase-1\session.py, every block has its own:
state.json, beside the list, names it.

Two questions, two kinds of ranges:
- Would other prompts give the same? For this, the prompts are drawn again at random, within each type. Beside it stands a range that needs no
  drawing: of 20 sorted speedups, the ones in places 6 and 15. With only four prompts per type, the drawn range is rather too narrow, so look at both.
- Would the same prompts give the same again? For this, the rounds are drawn again. Every run is compared with the baseline run next to it, so a slow
  round that hits both sides alike cancels out. With two or three rounds, this range is rather too narrow as well.

A single round says nothing about the differences between rounds, and the report then says so. The main figure is always the one of "compare": from
1.5x on, the fastest run of the baseline is the measure. As there, a run that other programs disturbed counts like any other.
Where the method comes from: research\study-review.md, section 5.
"""
import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = (ROOT / "results/raw", ROOT / "results/public/raw")  # the second one holds the published copies
RECORD = "????????T??????Z_*_????.json"  # the name of a run's record
KINDS = {"standard": "short answers with pauses", "headline": "continuous writing"}
TYPES = ("code", "factual", "summary", "creative", "reasoning")
GROUPS = {"ordinary text": ("factual", "summary", "creative"), "code and school maths": ("code", "reasoning")}
BIG = 1.5  # from this speedup on, the fastest run of the baseline is the measure, as in bench/compare.py
DRAWS, SEED = 10_000, 42
mid = statistics.median


class Problem(Exception):
    pass


# ---------------------------------------------------------------- the records

def load(session):
    """The records of this session. No run begins before its session does, and the names of both start with the time, so older files stay closed."""
    for folder in FOLDERS:
        texts = (path.read_text(encoding="utf-8") for path in sorted(folder.glob(RECORD)) if path.name[:16] >= session[:16])
        found = [rec for rec in (json.loads(text) for text in texts if session in text) if rec["session"] == session]
        if found:
            return found
    raise Problem(f"there is no record of a session {session}")


def speeds(rec):
    """{prompt: the writing speeds of all its answers that count, in tok/s}, as in bench/compare.py. In continuous writing, there is one figure per
    prompt: all its tokens divided by their time."""
    if rec["kind"] == "headline":
        return {p: [r["gen_tps"]["median"]] for p, r in rec["results"].items() if r.get("gen_tps")}
    found, thinking = {}, rec["config"].get("thinking")
    for r in rec["repetitions"]:
        if r["phase"] == "measured" and r.get("gen_tps") and not (thinking and r.get("stop_reason") == "limit"):
            found.setdefault(r["prompt"], []).append(r["gen_tps"])
    return found


def runs_of(records, kind=None):
    """([(setup, its speeds)] in the order in which they ran, which kind of runs they are, a line about every run that does not count)."""
    found, left_out = {}, []
    for rec in sorted(records, key=lambda r: r["run_id"]):
        if rec.get("kind") not in KINDS or kind not in (None, rec["kind"]) or rec["config"]["engine"] == "llama-bench":
            continue
        if rec["status"] == "ok":
            found.setdefault(rec["kind"], []).append((rec["config"]["name"], speeds(rec)))
        else:
            why = "slow memory, so it was repeated" if rec.get("repeated") else "it failed or was stopped"
            left_out.append(f"{rec['run_id']} does not count: {why}")
    if not found:
        raise Problem("this session has no finished run with a writing speed")
    if len(found) > 1:
        raise Problem(f"this session holds {' and '.join(KINDS[k] for k in found)}. Choose with --kind {' or --kind '.join(found)}")
    kind, runs = next(iter(found.items()))
    return runs, kind, left_out


def pairs(runs, base, name):
    """[(baseline run, run of the setup)], one pair for every round: the baseline run right before it or, if that one has its round already, right after
    it. Other setups may lie in between. "compare" counts rounds in the same way, so it does not matter whether some of them went backwards."""
    found, spare, alone = [], None, None  # spare: the last baseline run has no round yet. alone: the last run of the setup has none
    for who, run in runs:
        if who == base and alone is not None:
            found.append((run, alone))
            spare = alone = None
        elif who == base:
            spare = run
        elif who == name and spare is not None:
            found.append((spare, run))
            spare = None
        elif who == name:
            alone = run
    return found


# ---------------------------------------------------------------- the arithmetic

def type_of(prompt):
    """code for "code-2" and for "held-out/code-2", None for any other test."""
    kind = prompt.removeprefix("held-out/").split("-")[0]
    return kind if kind in TYPES else None


def main_figure(a, b, prompts):
    """({prompt: speedup}, was the fastest run of the baseline the measure?), as in bench/compare.py. a, b: all runs of the two sides."""
    usual, own = ({p: mid(v for run in side for v in run[p]) for p in prompts} for side in (a, b))
    speedup = {p: own[p] / usual[p] for p in prompts}
    if mid(speedup.values()) < BIG:
        return speedup, False
    fastest = max(a, key=lambda run: mid(mid(run[p]) / usual[p] for p in prompts))
    return {p: own[p] / mid(fastest[p]) for p in prompts}, True


def by_round(runs, base, name, prompts):
    """[{prompt: speedup}], one for every round."""
    return [{p: mid(b[p]) / mid(a[p]) for p in prompts} for a, b in pairs(runs, base, name)]


def layers(prompts):
    """The prompts by type, if there are at least two of every type. Otherwise all of them together."""
    found = {}
    for p in prompts:
        found.setdefault(type_of(p), []).append(p)
    return list(found.values()) if None not in found and min(map(len, found.values())) > 1 else [list(prompts)]


def drawn(rounds, prompts, draw_rounds, draw_prompts):
    """The middle 95% of 10,000 medians. rounds: as from by_round(). Each time, as many rounds are drawn as there are, and as many prompts of each type.
    The same one may come up twice."""
    rng, groups, known, medians = random.Random(SEED), layers(prompts), {}, []
    every = tuple(range(len(rounds)))
    for _ in range(DRAWS):
        chosen = tuple(sorted(rng.choices(every, k=len(every)))) if draw_rounds else every
        if chosen not in known:
            known[chosen] = {p: mid(rounds[i][p] for i in chosen) for p in prompts}
        speedup = known[chosen]
        medians.append(mid([speedup[p] for g in groups for p in rng.choices(g, k=len(g))] if draw_prompts else speedup.values()))
    medians.sort()
    cut = DRAWS // 40  # 2.5%
    return medians[cut], medians[-1 - cut]


def places(n):
    """(lower place, upper place, how sure): the closest two of n sorted values that have the true median between them in at least 95% of cases. None
    with fewer than 6 values. If the prompts are a random choice, each value is as likely above the true median as below it, like heads and tails."""
    best = None
    for low in range(1, n // 2 + 1):
        sure = 1 - 2 * sum(math.comb(n, k) for k in range(low)) / 2 ** n
        if sure < 0.95:
            break
        best = low, n + 1 - low, sure
    return best


# ---------------------------------------------------------------- the report

def times(value):
    return f"{value:.2f}x"


def between(low, high):
    return f"{low:.2f}-{high:.2f}x"


def by_place(values):
    """(range, where it comes from), or None with too few values."""
    if not places(len(values)):
        return None
    low, high, sure = places(len(values))
    values = sorted(values)
    return between(values[low - 1], values[high - 1]), f"places {low} and {high} of the {len(values)} sorted speedups ({sure:.0%} sure)"


def report(runs, base, name):
    """Everything about this setup, as lines of text."""
    a, b = ([run for who, run in runs if who == side] for side in (base, name))
    prompts = [p for p in a[0] if all(p in run for run in [*a, *b])]
    if not prompts:
        return [f"{name}: no prompt has a writing speed in every run"]
    speedup, strict = main_figure(a, b, prompts)
    rounds, enough = by_round(runs, base, name, prompts), places(len(prompts)) is not None
    single = [mid(r.values()) for r in rounds]
    rows = [(times(mid(speedup.values())), f'main figure, as in "compare": against the {"fastest run" if strict else "usual speed"} of {base}')]
    if enough:
        rows += [(between(*drawn([speedup], prompts, False, True)), "95% range for other prompts of the same types (prompts drawn)"),
                 by_place(speedup.values())]
    else:
        rows.append(("no range", "for other prompts, because these are fewer than 6"))
    if len(rounds) > 1:
        rows += [(times(mid(mid(r[p] for r in rounds) for p in prompts)),
                  f"every run against the {base} run next to it. Round by round: {', '.join(map(times, single))}"),
                 (between(*drawn(rounds, prompts, True, False)), "95% range for the same prompts in other rounds (rounds drawn)")]
        rows += [(between(*drawn(rounds, prompts, True, True)), "95% range for other prompts in other rounds (both drawn)")] if enough else []
    elif len(a) > 1:
        rows.append((times(single[0]), f"against the {base} run next to it"
                     + (f". Use this one: the other runs of {base} belong to rounds without this setup" if len(a) > 2 else "")))
    lines = [f"{name}: {len(rounds)} round{'s' if len(rounds) > 1 else ''}, {len(prompts)} prompts"]
    if len(rounds) == 1:
        lines.append("  ONE ROUND ONLY: the ranges cover only the choice of the prompts, not the differences between rounds. A change under 10% says nothing")
    if all(map(type_of, prompts)):
        for title, types in GROUPS.items():
            part = [speedup[p] for p in prompts if type_of(p) in types]
            if part:
                rows.append((times(mid(part)), f"{title}: {len(part)} prompts" + (f", {', '.join(by_place(part))}" if by_place(part) else "")))
        found = {t: sorted(speedup[p] for p in prompts if type_of(p) == t) for t in TYPES}
        rows.append(("by prompt", ", ".join(f"{t} {' '.join(f'{v:.2f}' for v in values)}" for t, values in found.items() if values)))
    return lines + [f"  {value:<11} {text}" for value, text in rows]


# ---------------------------------------------------------------- the self-test

KNOWN = {  # {helper: (median, drawn range, places 6 and 15, the 20 speedups)}, from results/official-session/all-runs.md and worked out by hand
    "DFlash": (2.39, (2.07, 2.77), (2.02, 3.88), {
        "code": (3.88, 2.56, 3.53, 4.52), "factual": (2.06, 2.02, 2.11, 2.54), "summary": (1.84, 1.92, 2.07, 2.24),
        "creative": (1.41, 1.60, 1.99, 2.98), "reasoning": (4.48, 4.59, 4.60, 4.65)}),
    "MTP": (2.24, (2.15, 2.31), (2.09, 2.71), {
        "code": (2.71, 2.29, 2.62, 2.76), "factual": (2.15, 2.14, 2.20, 2.32), "summary": (1.95, 1.90, 2.09, 2.20),
        "creative": (1.75, 1.75, 2.07, 2.30), "reasoning": (2.96, 2.84, 3.03, 3.06)})}
OFFICIAL = "20261224T142107Z"
PUBLISHED = {  # {setup: (over all its rounds, round by round)}, from results/official-session.md
    "server-igpu-dflash": (2.39, (2.39, 2.41, 2.31)), "server-igpu-mtp45k-n3": (2.24, (2.24, 2.25, 2.16)),
    "server-cpu": (1.05, (1.04, 1.02, 1.04)), "server-openvino-gpu-dflash": (1.29, (1.25,))}


def check():
    """The self-test. Its last part reads the official session and is left out if those records are not there."""
    wrong = []

    def expect(what, found, wanted, off=0.0):
        """off: so far, every number may be from the one that is wanted."""
        fine = len(found) == len(wanted) and all(abs(x - y) <= off for x, y in zip(found, wanted)) if off else found == wanted
        wrong.extend([] if fine else [what])
        print(f"{'ok   ' if fine else 'WRONG'} {what}: {', '.join(f'{v:.3f}' for v in found) if off else found}" + ("" if fine else f", expected {wanted}"))

    for name, (median, drawn_range, by_places, types) in KNOWN.items():
        speedup = {f"{t}-{n}": v for t, values in types.items() for n, v in enumerate(values, 1)}
        ordered, prompts = sorted(speedup.values()), list(speedup)
        expect(f"{name}, median", [mid(ordered)], [median], 0.011)
        expect(f"{name}, range with the prompts drawn", drawn([speedup], prompts, False, True), drawn_range, 0.02)
        expect(f"{name}, places 6 and 15", (ordered[5], ordered[14]), by_places)
    expect("places for 20, 12 and 8 values", [places(n)[:2] for n in (20, 12, 8)], [(6, 15), (3, 10), (1, 8)])
    expect("places for 5 values", places(5), None)
    expect("types", [type_of(p) for p in ("code", "held-out/creative-3", "copying-1")], ["code", "creative", None])

    # Which runs belong together? Every letter is a run, a is the baseline, and the numbers are their positions.
    for order, who, wanted in (("abababa", "b", [(1, 2), (3, 4), (5, 6)]), ("abbaaba", "b", [(1, 2), (4, 3), (5, 6)]),
                               ("abcacbabca", "b", [(1, 2), (4, 6), (7, 8)]), ("abcacbabca", "c", [(1, 3), (4, 5), (7, 9)]),
                               ("abccbaabca", "c", [(1, 3), (6, 4), (7, 9)]), ("abbaba", "b", [(1, 2), (4, 3), (6, 5)]),
                               ("aba", "b", [(1, 2)]), ("ab", "b", [(1, 2)]), ("bab", "b", [(2, 1)])):
        expect(f"rounds of {who} in {order}", pairs([(x, n) for n, x in enumerate(order, 1)], "a", who), wanted)

    prompts = [f"{t}-{n}" for t in TYPES for n in range(1, 5)]

    def session(order, **speed):
        """Runs in this order. speed: for every letter, the speeds of its runs one after the other, the same for all prompts."""
        left = {who: iter(values) for who, values in speed.items()}
        return [(who, dict.fromkeys(prompts, [next(left[who])])) for who in order]

    def figures(runs):
        a, b = ([run for who, run in runs if who == side] for side in "ab")
        speedup, strict = main_figure(a, b, prompts)
        return [mid(speedup.values()), float(strict), *(mid(r.values()) for r in by_round(runs, "a", "b", prompts))]
    expect("two slow rounds hit both sides: they cancel out only round by round",
           figures(session("abababa", a=(10, 5, 5, 10), b=(20, 10, 10))), [4 / 3, 0, 2, 2, 2], 1e-9)
    expect("from 1.5x on, the fastest baseline run counts", figures(session("abababa", a=(10, 8, 8, 8), b=(20, 20, 20))), [2, 1, 2, 2.5, 2.5], 1e-9)
    expect("below 1.5x, its usual speed counts", figures(session("abababa", a=(10, 8, 8, 8), b=(11, 11, 11))), [1.375, 0, 1.1, 1.375, 1.375], 1e-9)
    several = [("a", {"code": [4.0, 6.0]}), ("b", {"code": [9.0, 11.0]})]
    expect("several answers to one prompt", [main_figure([several[0][1]], [several[1][1]], ["code"])[0]["code"]], [2], 1e-9)

    said = {rounds: "\n".join(report(session("ab" * rounds + "a", a=[10] * 4, b=[21] * 3), "a", "b")) for rounds in (1, 3)}
    expect("a single round says what its ranges leave out", ["ONE ROUND ONLY" in said[rounds] for rounds in (1, 3)], [True, False])
    expect("both reports have the main figure", [" 2.10x " in text for text in said.values()], [True, True])

    def record(number, name, status="ok", kind="standard", **more):
        answers = [{"prompt": "code", "phase": phase, "gen_tps": tps, "stop_reason": "limit"} for phase, tps in (("warmup", 99.0), ("measured", number + 0.5))]
        return {"run_id": str(number), "session": "s", "status": status, "kind": kind, "config": {"name": name, "engine": "llama-server"},
                "results": {"code": {"gen_tps": {"median": number + 0.25}}}, "repetitions": answers, **more}
    records = [record(3, "b"), record(1, "a"), record(2, "b", "failed", repeated=True), record(4, "a", "failed"), record(5, "a", kind="quality")]
    runs, kind, left_out = runs_of(records)
    expect("only finished runs count, in the order of their start", (runs, kind), ([("a", {"code": [1.5]}), ("b", {"code": [3.5]})], "standard"))
    expect("the others are named", left_out, ["2 does not count: slow memory, so it was repeated", "4 does not count: it failed or was stopped"])
    expect("continuous writing has one figure per prompt", runs_of([record(1, "a", kind="headline")])[0], [("a", {"code": [1.25]})])
    thinking = {"config": {"name": "a", "engine": "llama-server", "thinking": True}}
    expect("with thinking on, an unfinished answer does not count", runs_of([record(1, "a", **thinking)])[0], [("a", {})])
    try:
        found = runs_of([record(1, "a"), record(2, "a", kind="headline")])
    except Problem as e:
        found = "--kind standard or --kind headline" in str(e)
    expect("short answers and continuous writing are never mixed", found, True)

    try:
        runs = runs_of(load(OFFICIAL))[0]
    except Problem as e:
        print(f"left out: the official session, because {e}")
    else:
        for name, (together, single) in PUBLISHED.items():
            a, b = ([run for who, run in runs if who == side] for side in ("server-default", name))
            speedup = main_figure(a, b, list(a[0]))[0]
            rounds = [mid(r.values()) for r in by_round(runs, "server-default", name, list(a[0]))]
            expect(f"official session, {name}: all rounds, then one by one", [mid(speedup.values()), *rounds], [together, *single], 0.011)
    print(f"{len(wrong)} WRONG: {'; '.join(wrong)}" if wrong else "all checks passed")
    return 1 if wrong else 0


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("session", help="the ID of a session, or check")
    ap.add_argument("--base", metavar="NAME", default="server-default", help="the setup with which all others are compared")
    ap.add_argument("--kind", choices=list(KINDS), help="only if the session holds both kinds")
    a = ap.parse_args(argv)
    if a.session == "check":
        return check()
    try:
        records = load(a.session)
        runs, kind, left_out = runs_of(records, a.kind)
        names = list(dict.fromkeys(who for who, _ in runs))
        if a.base not in names or len(names) == 1:
            raise Problem(f"nothing to compare with {a.base}: this session has finished runs of {', '.join(names)}")
    except Problem as e:
        print(e)
        return 1
    print(f"Session {a.session}: {KINDS[kind]}{', held-out prompts' if any(r.get('final') for r in records) else ''}, one laptop with one RAM stick")
    print(f"Speedup in writing over {a.base} ({sum(who == a.base for who, _ in runs)} runs). {DRAWS:,} random draws, seed {SEED}", *left_out, sep="\n")
    for name in names:
        if name != a.base:
            print("", *report(runs, a.base, name), sep="\n")
    print("\nWith so few rounds, and so few prompts of each type, the drawn ranges are rather too narrow.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
