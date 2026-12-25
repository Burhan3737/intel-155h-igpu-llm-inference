"""Who is limited, and by what? Checks the long runs of a night against the four rules of new-angles-cooler-ram.md, section 7, part 3.

    python -I -B research\\ram_rules.py           the long runs, the block "headline" in results\\e047-e048\\state.json
    python -I -B research\\ram_rules.py short     the short runs of that night, as a test, because section 7 already has their figures

It starts no engine and takes a few seconds, but never run it beside a timed run. A reading is one line in the log of ram_clock.py, and GB/s means
read and written together. The limits are from section 7, fixed at about 06:00 on 25 December 2026 (UTC-5). What was open there was fixed here at
about 06:05, before the first long run had ended:
- First slow readings: the first 2.5 s of writing with more than 10% of them.
- Level: the 1 GB/s between 15 and 24 with the most readings in the last 10 minutes, if these are at least 5% and more than in the 1 GB/s below
  and above it. Two levels are the same if they are at most 0.6 GB/s apart.
- "Only the graphics unit": the processor must have moved enough to be limited, over 26.3 GB/s on average over 45 and 450 s.
- "Lower on a hotter laptop": the run with the lowest average was at least 2 °C hotter (sensor TZS1) than the one with the highest.
"""
import datetime as dt
import json
import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
NIGHT = ROOT / "results" / "e047-e048"
LIMIT, LEVEL, HELPER_LEVEL = 25.8, 20.9, 18.5  # GB/s: the average over 45 and 450 s at the first slow readings, and the two levels
LOW, HIGH = 19.5, 22.3  # GB/s: slow readings lie between these two
MANY, FEW = 10, 1  # percent of the readings


def slow(gbs):
    """Percent of slow readings."""
    return 100 * ((gbs >= LOW) & (gbs <= HIGH)).mean() if len(gbs) else math.nan


def share(gbs, low):
    """Percent of the readings in the 1 GB/s that begins here."""
    return 100 * ((gbs > low) & (gbs < low + 1)).mean()


def level(gbs, lowest=15):
    """The level as explained above, or None."""
    if not len(gbs):
        return None
    top = max(np.arange(lowest - 0.05, 23, 0.1), key=lambda low: share(gbs, low))
    return top + 0.5 if share(gbs, top) >= max(5, share(gbs, top - 1), share(gbs, top + 1)) else None


def read_log():
    """Time and GB/s of every reading, its half second since the first one, and per half second the average over 45 s (65%) and 450 s (35%)."""
    time, read, written = np.loadtxt(NIGHT / "ram-1.csv.gz", delimiter=",", skiprows=1, usecols=(0, 2, 3), unpack=True)
    traffic, half, short, long, average = np.round(read + written, 1), (2 * (time - time[0])).astype(int), 0, 0, []
    for x in np.bincount(half, traffic) / np.maximum(1, np.bincount(half)):
        short += (x - short) * (1 - math.exp(-0.5 / 45))
        long += (x - long) * (1 - math.exp(-0.5 / 450))
        average.append(0.65 * short + 0.35 * long)
    return time, traffic, half, np.array(average)


def figures(name, run_id, time, traffic, half, average):
    """What the rules need to know about one run."""
    answers = []
    for r in json.loads((ROOT / "results" / "raw" / f"{run_id}.json").read_text(encoding="utf-8"))["repetitions"]:
        if r["gen_ms"] > 1000:  # the first requests of a run write only one token
            end = dt.datetime.fromisoformat(r["started_utc"]).timestamp() + r["wall_ms"] / 1000
            answers.append((end - r["gen_ms"] / 1000, end, r))
    begin, end = answers[0][0], answers[-1][1]
    within = [(time > a) & (time < b) for a, b, _ in answers]
    writing, slow_ones, first = np.any(within, axis=0), (traffic >= LOW) & (traffic <= HIGH), None

    def between(a, b):  # GB/s while writing
        return traffic[writing & (time > a) & (time < b)]

    count, bad = (np.convolve(np.bincount(half[x], minlength=len(average)), np.ones(5), "same") for x in (writing, writing & slow_ones))
    hits = np.flatnonzero((count >= 40) & (bad > count * MANY / 100))  # 2.5 s have about 49, so the edges of an answer do not count
    if len(hits):
        t = time[0] + hits[0] / 2
        first = (average[hits[0]], sum(min(b, t) - a for a, b, _ in answers if a < t) / 60,
                 next(r["temps_c"]["TZS1"] for _, b, r in answers if b > t))
    late = between(end - 600, end)
    # The first token of an answer comes from reading the prompt. Of the others, every round of a helper brings one more than its accepted guesses
    done = [(b - a, (b - a) * traffic[x].mean(), r["gen_tokens"] - 1, r["gen_tokens"] - 1 - (r["draft_accepted"] or 0))
            for (a, b, r), x in zip(answers, within) if r["phase"] == "measured"]
    seconds, gigabytes, tokens, rounds = np.sum(done, axis=0)
    return {"name": name, "id": run_id, "five": [slow(between(t, t + 300)) for t in np.arange(begin, end, 300)],
            "after five": slow(between(begin + 300, end)), "first": first, "highest": average[half[writing]].max(),
            "last": traffic[(time > end - 600) & (time < end)].mean(), "writing": late.mean(), "slow": slow(late), "level": level(late),
            "faster": 100 * (late > HIGH).mean(), "shares": [share(late, low - 0.05) for low in range(15, 24)],
            "gb": gigabytes / tokens, "tps": tokens / seconds, "gb per round": gigabytes / rounds, "ms per round": 1e3 * seconds / rounds}


def show(r, default):
    first = "none" if r["first"] is None else "{:.1f} GB/s, after {:.1f} minutes of writing, at {:.0f} °C".format(*r["first"])
    height = "none" if r["level"] is None else f"{r['level']:.1f} GB/s"
    print(f"\n{r['name']} ({r['id']})",
          f"slow readings per 5 minutes: {' '.join(f'{x:.1f}' for x in r['five'])}%",
          f"average over 45 and 450 s at the first ones: {first}; highest: {r['highest']:.1f} GB/s",
          f"last 10 minutes: {r['last']:.1f} GB/s, {r['writing']:.1f} while writing, {r['slow']:.1f}% slow readings, {r['faster']:.1f}% faster ones, "
          f"level: {height}",
          f"readings at 15, 16 ... 23 GB/s there: {' '.join(f'{x:.1f}' for x in r['shares'])}%",
          f"{r['gb per round']:.2f} GB and {r['ms per round']:.0f} ms per round (without a helper, a round is a token)",
          f"{r['gb']:.2f} GB per token and {r['tps']:.2f} tok/s, so {default['gb'] / r['gb']:.2f}x the default by bytes and "
          f"{r['tps'] / default['tps']:.2f}x by time", sep="\n  ")


def rules(runs, default):
    cpu = [r for r in runs if r["name"] == "server-cpu"]
    helpers = [r for r in runs if r["name"] not in ("server-cpu", "server-default")]
    print("\n1. Everybody, or only the graphics unit?")
    for r in cpu:
        print(f"  server-cpu, {r['after five']:.1f}% slow readings after 5 minutes:",
              "everybody, so the memory controller or the fabric" if r["after five"] >= MANY else
              f"undecided, because its last 10 minutes have a level of {r['level']:.1f} GB/s" if r["level"] else
              "undecided, so it takes stops.py decide" if r["after five"] >= FEW else
              "only the graphics unit" if r["highest"] > LIMIT + 0.5 else "undecided, because it moved too little to be limited")
    print("2. Does only traffic count?")
    for r in helpers:
        more = 100 * (r["last"] / default["last"] - 1)
        print(f"  {r['name']}, {r['last']:.1f} GB/s in the last 10 minutes, {more:+.1f}% against the default:",
              "helpers escape the limit" if r["last"] > 28 and r["slow"] < FEW else "yes" if abs(more) <= 3 else
              "no, computing heats as well" if -10 <= more <= -4 else "undecided")
    print("3. Heat or an estimate?")
    begun = sorted((*r["first"], r["name"]) for r in runs if r["first"])
    print("  " + ", ".join(f"{name} {x:.1f} GB/s at {heat:.0f} °C" for x, _, heat, name in begun) + ":",
          "undecided, because fewer than two runs had slow readings" if len(begun) < 2 else
          "an estimate from traffic" if all(abs(x[0] - LIMIT) <= 0.5 for x in begun) else
          "a real temperature" if begun[0][2] >= begun[-1][2] + 2 else "undecided")
    print("4. Which kind of ceiling?")
    for r in runs:
        if r["level"]:
            print(f"  {r['name']}, {r['level']:.1f} GB/s:", "a fixed share of the bandwidth" if abs(r["level"] - LEVEL) <= 0.6 else
                  "a power budget, which also counts opened rows" if r in cpu else
                  "a share of a program's own traffic" if r in helpers and abs(r["level"] - HELPER_LEVEL) <= 0.6 else "undecided")


if __name__ == "__main__":
    block = json.loads((NIGHT / "state.json").read_text(encoding="utf-8"))["blocks"].get((sys.argv[1:] or ["headline"])[0], {"runs": []})
    found = [(r["name"], r["run_id"]) for r in block["runs"] if r["status"] == "ok" and r["run_id"]]
    if "server-default" not in dict(found):
        raise SystemExit("this block has no finished run of server-default yet")
    log = read_log()
    runs = [figures(*x, *log) for x in found]
    default = {key: np.mean([r[key] for r in runs if r["name"] == "server-default"]) for key in ("last", "gb", "tps")}
    for r in runs:
        show(r, default)
    rules(runs, default)
