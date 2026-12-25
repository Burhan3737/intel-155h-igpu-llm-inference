r"""Repeats every calculation behind stops.md: the rhythm of the slowdown, the heat models and the outlook for long texts.

    python -B research\stops_model.py                all parts, about two minutes on one core at low priority
    python -B research\stops_model.py clock test     only these parts
    python -B research\stops_model.py level RUN      did every pass of these runs have its normal speed? (names of their files in results\raw\,
                                                     without endings)
    python -B research\stops_model.py nights RUN     nights, together with further runs

passes      the 17 series of 300 passes: mean times, losses, clock, power and temperature (measured)
clock       slots of equal length fitted to the single passes, the same passes in random order, depth, shared losses (measured)
runs        rounds 1 and 2 of the official session: rests, long and short prompts, lost time, rounds with a helper, the processor (measured)
nights      all rounds of the official session: does a slower run just have more slow slots, or does every pass take longer? How long did
            Windows take to hand out the memory for the model? And how do slow slots depend on the board's temperature? (measured)
remedy      the single passes of the six loads in E099, before and after the RAM was filled once (measured)
long        the long runs of E047 and the short ones of the same night, from the log of the RAM: how long the full speed lasts, the levels
            of the traffic, their rhythm, and the shape of a round (measured)
level       only for the runs named after it: the passes of 4 tokens against those of rounds 1 and 2 (measured)
models      90 variants of a heat model, fitted to the hot series and two runs of the default, then checked by replaying the runs
outlook     half an hour of writing without a pause, for every setup (calculated)
ideas       what the open ideas would bring, on the cool laptop and in long texts (calculated)
test        what stops.py should show (calculated)
correction  models, outlook and test once more, if every pass of the hot series moved 5% more bytes than real writing (calculated)

It needs numpy and scipy, starts no engine, writes nothing and reads only files in results\. All of them are in the repository, except for
nights, remedy and long: while a run has no copy in results\public\, they read the original, and long needs the log ram-1.csv.gz in
results\e047-e048\. All random draws have fixed seeds, so it always prints the same numbers. Do not run it beside a benchmark: one busy core
is enough to disturb it.
"""
import csv
import ctypes
import datetime as dt
import functools
import json
import math
import os
import re
import sys
import time
import traceback
from pathlib import Path

for threads in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(threads, "1")

import numpy as np  # noqa: E402
from scipy.optimize import lsq_linear  # noqa: E402
from scipy.signal import lfilter  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402

RESULTS = Path(__file__).resolve().parent.parent / "results"
PUBLIC = RESULTS / "public"  # records without the texts of some answers and without notes on who used the laptop
SERIES = ("083107_hot-passes", "083215_hot-one-token-other-program", "083317_hot-one-token-default")
RUNS = {  # official session: d default, c processor, f DFlash, m MTP; rounds 1 and 2. q and qm: the quality questions with DFlash and MTP
    "d1": "20261224T144724Z_server-default_7ea8", "d2": "20261224T174406Z_server-default_f82b",
    "c1": "20261224T160525Z_server-cpu_1c1d", "c2": "20261224T183656Z_server-cpu_be40",
    "f1": "20261224T151322Z_server-igpu-dflash_a2ea", "f2": "20261224T180727Z_server-igpu-dflash_7c09",
    "m1": "20261224T152752Z_server-igpu-mtp45k-n3_6581", "m2": "20261224T182152Z_server-igpu-mtp45k-n3_5c11",
    "q": "20261224T143636Z_server-igpu-dflash_quality_1e64", "qm": "20261224T143912Z_server-igpu-mtp45k-n3_quality_6c93"}

GB = 5.097  # weights that one pass through the 9B reads
EXTRA = 0.263 / GB  # what every pass of llama-bench moves on top of real writing, as a share of the weights (round-anatomy.md, section 9)
BASE = {1: 166.8, 4: 172.6, 8: 193.0}  # ms per pass without slow slots, by tokens per pass
DEPTH = {1: 0.39, 4: 0.39, 8: 0.335}  # share of the speed that a slow slot costs
WATT = {1: 17.2, 4: 19.4, 8: 22.6}  # chip power in the hot series
GAP = 0.028  # ms between two passes, from the totals in the engine's log
SLOT = 0.12544  # s
STEP = 0.25  # s, the grid on which the heat models are fitted


def spread(values, digits=2, low=5, high=95):
    mid, a, b = np.percentile(values, [50, low, high])
    return f"{mid:.{digits}f} ({a:.{digits}f} to {b:.{digits}f})"


# ---------------------------------------------------------------- reading the files

def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@functools.cache
def series():
    """The 17 series: tokens per pass, the time of each pass (ms) and the start (UTC, to the second)."""
    rows = [r for name in SERIES for r in load_json(RESULTS / "first-session" / f"{name}.json")["rows"]]
    return [(r["n_prompt"], np.array(r["samples_ns"]) / 1e6, dt.datetime.fromisoformat(r["test_time"].replace("Z", "+00:00"))) for r in rows]


@functools.cache
def marks():
    """Start and end of the first 15 series on the engine's clock (ms)."""
    text = (RESULTS / "first-session" / f"{SERIES[0]}.engine.log").read_text(encoding="utf-8", errors="replace")
    return ([float(x) for x in re.findall(r"load time =\s+([\d.]+) ms", text)],
            [float(x) for x in re.findall(r"total time =\s+([\d.]+) ms /\s+\d+ tokens", text)])


@functools.cache
def record(key):
    """The saved record of a run. key: a short name from RUNS, or the full name of the run."""
    name = f"{RUNS.get(key, key)}.json"
    return load_json(next(p for p in (PUBLIC / "raw" / name, RESULTS / "raw" / name) if p.exists()))


def log(key):
    """The engine's log of a run, line by line, with the time of each line in seconds since the engine started (None for lines without one)."""
    with (RESULTS / "raw" / f"{RUNS.get(key, key)}.engine.log").open(encoding="utf-8", errors="replace") as file:
        for line in file:
            t = re.match(r"(\d+)\.(\d+)\.(\d{3})\.(\d{3}) ", line)
            yield t and int(t[1]) * 60 + int(t[2]) + int(t[3]) / 1e3 + int(t[4]) / 1e6, line


@functools.cache
def loading(key):
    """Free RAM before the model was loaded (MiB), and how long it took until Windows had handed out the memory for the 9B's weights on the
    graphics unit (s). Nothing has been computed until then. nan for a run on the processor."""
    free = begin = took = math.nan
    for t, line in log(key):
        if m := re.search(r"- CPU\s+: .*, (\d+) MiB free\)", line):
            free = float(m[1])
        elif t and "loading model tensors" in line:
            begin = t
        elif t and "offloading output layer" in line:
            took = t - begin
        elif (m := re.search(r"Vulkan0 model buffer size =\s+([\d.]+) MiB", line)) and float(m[1]) > 4000:
            return free, took
    return free, math.nan


@functools.cache
def tasks(key):
    """All requests of one run, from the engine's log. Times in seconds since the engine started: start and end, and when the state was saved,
    right before the last 4 tokens of the prompt. Reading and writing (ms and tokens), how many tokens were there at each progress line, and
    with a helper the number of rounds and the time for its guesses (ms)."""
    out, by, task = [], {}, None
    for t, line in log(key):
        named = re.search(r"\| task (\d+) \|", line)
        task = int(named[1]) if named else task
        if named and t:
            if "processing task" in line:
                by[task] = dict(task=task, start=t, lines=[])
                out.append(by[task])
            elif out and out[-1]["task"] == task:
                a = out[-1]
                if m := re.search(r"n_gen =\s+(\d+), tg =", line):
                    a["lines"].append((t, int(m[1])))
                if "created context checkpoint" in line:
                    a["state"] = t
                if m := re.search(r"prompt eval time =\s+([\d.]+) ms /\s+(\d+) tokens", line):
                    a.update(read_ms=float(m[1]), read_n=int(m[2]), end=t)
                elif m := re.search(r"  eval time =\s+([\d.]+) ms /\s+(\d+) tokens", line):
                    a.update(write_ms=float(m[1]), write_n=int(m[2]))
        if task in by and (m := re.search(r"#calls\(b,g,a\) =\s+\d+\s+(\d+)\s+\d+", line)):
            spent = re.search(r"dur\(b,g,a\) = [\d.]+, ([\d.]+),", line)
            by[task].update(calls=int(m[1]), guessing=float(spent[1]) if spent else math.nan)  # running totals
    calls, guessing = 0, 0.0
    for a in out:
        if "calls" in a:
            if a["calls"] < calls:
                calls, guessing = 0, 0.0
            a.update(rounds=a["calls"] - calls, guess_ms=a["guessing"] - guessing)
            calls, guessing = a["calls"], a["guessing"]
    return [a for a in out if "write_n" in a]


def answers(key):
    """The answers of one run, without the requests that only read a prompt."""
    return [a for a in tasks(key) if a["write_n"] > 5]


def steps(a):
    """The writing of one answer in stretches of about 3 s: start, seconds and tokens of each."""
    line = [(a["end"] - a["write_ms"] / 1e3, 0)] + a["lines"] + [(a["end"], a["write_n"])]
    return [(t0, t1 - t0, n1 - n0) for (t0, n0), (t1, n1) in zip(line, line[1:]) if n1 > n0]


@functools.cache
def prompts():
    """The 20 prompts: tokens, reading times (s), rounds and ms per round with DFlash, and the rounds with DFlux (counted in E042)."""
    d, f, c = ([r for r in record(k)["repetitions"] if r["phase"] == "measured"] for k in ("d1", "f1", "c1"))
    logs = [[a for a in answers(k) if a["write_n"] > 20][5:] for k in ("f1", "f2")]  # the first five are the warm-up
    flux = {a["prompt"]: a for a in load_json(PUBLIC / "feasibility" / "dflux-7-tuning.json")["answers"]}
    out = []
    for i, (a, b) in enumerate(zip(*logs)):
        name = f[i]["prompt"]
        out.append(dict(name=name, type=name.split("-")[0], tokens=a["write_n"], rounds=a["rounds"],
                        round_ms=(a["write_ms"] / a["rounds"] + b["write_ms"] / b["rounds"]) / 2,
                        flux_rounds=flux[name]["rounds"], flux_tokens=flux[name]["written_tokens"],
                        read=dict(default=d[i]["prompt_ms"] / 1e3, helper=f[i]["prompt_ms"] / 1e3, cpu=c[i]["prompt_ms"] / 1e3)))
    return out


# ---------------------------------------------------------------- passes

def undisturbed(i):
    """ms per pass of series i without slow slots. Series 15 used another GPU program."""
    return 172.6 if i == 15 else BASE[series()[i][0]]


def passes():
    load, end = marks()
    print("Series of 300 passes: tokens, mean time, time lost per pass, start on the engine's clock")
    for i, (p, ms, _) in enumerate(series()):
        begin = f", from {load[i] / 1e3:6.1f} s" if i < 15 else ""
        print(f"  series {i:2}, {p} tokens: {ms.mean():6.1f} ms, {ms.mean() - undisturbed(i):5.1f} lost{begin}")
    print("  gaps between the first 15 series (s):", " ".join(f"{(b - a) / 1e3:.1f}" for a, b in zip(end, load[1:])))
    with (PUBLIC / "first-session" / "20261224-074241_log.csv").open(encoding="utf-8", newline="") as file:
        log = [(dt.datetime.fromisoformat(r["time"]), r) for r in csv.DictReader(file)]
    top = count = 0
    print("Power and sensors during each series: chip (W), graphics (W), TZS1 (C)")
    for i, (p, ms, start) in enumerate(series()):
        here = [r for t, r in log if start + dt.timedelta(seconds=3) <= t <= start + dt.timedelta(seconds=float(ms.sum() / 1e3))]
        mean = {k: np.mean([float(r[k]) for r in here if r[k]] or [math.nan]) for k in ("chip_w", "gpu_w", "tzs1_c")}
        clocks = [float(r["gpu_mhz"]) for r in here if r["gpu_mhz"]]
        top, count = top + clocks.count(1950), count + len(clocks)
        print(f"  series {i:2}, {p} tokens: {mean['chip_w']:.1f}  {mean['gpu_w']:.1f}  {mean['tzs1_c']:.1f}")
    print(f"  graphics clock at 1,950 MHz in {top} of {count} readings")


# ---------------------------------------------------------------- the clock

def starts(ms, gap=0.0):
    return np.concatenate([[0], np.cumsum(ms + gap)])[:-1]


def piece(i):
    """Tokens and pass times of series i, without its first passes where those still ran at full speed."""
    p, ms, _ = series()[i]
    return p, ms[{2: 60, 15: 110, 16: 75}.get(i, 0):]


def slot_error(start, length, loss, T, phase, depth, cap=8.0):
    """Fits a sequence of equal slots, each slow or fast, to a series of passes. The best sequence is found exactly (dynamic programming).

    start, length, loss: of each pass (ms). T, depth: slot lengths (ms) and shares of speed lost, of the same size. phase: where the slots
    begin, as shares of a slot. Returns the mean squared error per pass, each one at most cap squared, for every pair of T and phase."""
    T, depth, cap = T[:, None].astype(np.float32), depth[:, None].astype(np.float32), np.float32(cap * cap)
    shift, full = phase[None, :].astype(np.float32) * T, T * depth
    fast = np.zeros((T.size, phase.size), np.float32)
    slow = fast.copy()
    for a, d, l in zip(start, length, loss):
        x0, x1 = (a - shift) / T, (a + d - shift) / T
        k0, k1 = np.floor(x0), np.floor(x1)
        first, last, inner = (k0 + 1 - x0) * full, (x1 - k1) * full, np.maximum(k1 - k0 - 1, 0)

        def cost(f, b):
            rest = l - f * first - b * last
            e = rest - np.clip(np.rint(rest / full), 0, inner) * full
            return np.minimum(e * e, cap)

        n0, n1 = np.minimum(fast + cost(0, 0), slow + cost(1, 0)), np.minimum(fast + cost(0, 1), slow + cost(1, 1))
        same = k1 == k0  # the pass lies inside one slot
        if same.any():
            n0 = np.where(same, fast + np.minimum(l * l, cap), n0)
            n1 = np.where(same, slow + np.minimum((l - depth * d) ** 2, cap), n1)
        fast, slow = n0, n1
    return np.minimum(fast, slow) / len(loss)


def slots(start, length, loss, T, phase, depth, cap=10.0):
    """The most likely sequence for one slot length. Returns the number of the first slot, then 1 (slow), 0 (fast) or nan (undecided) for
    each slot, and what stays unexplained of each pass (ms)."""
    full, best, back = T * depth, {0: 0.0, 1: 0.0}, []
    for a, d, l in zip(start, length, loss):
        x0, x1 = a / T - phase, (a + d) / T - phase
        k0, k1 = math.floor(x0), math.floor(x1)
        new, how = {}, {}
        for last in (0, 1):
            found = []
            for first in (0, 1):
                if k0 == k1:
                    if first != last:
                        continue
                    inner, e = 0, l - depth * d * first
                else:
                    rest = l - first * (k0 + 1 - x0) * full - last * (x1 - k1) * full
                    inner = min(max(round(rest / full), 0), k1 - k0 - 1)
                    e = rest - inner * full
                found.append((best[first] + min(e * e, cap * cap), first, inner, e))
            new[last], *how[last] = min(found, key=lambda x: x[0])
        back.append((k0, k1, how))
        best = new
    last, seq, left = min(best, key=best.get), {}, []
    for k0, k1, how in reversed(back):
        first, inner, e = how[last]
        seq[k1], seq[k0] = last, first
        for k in range(k0 + 1, k1):  # slots inside one pass can change places, only their number is known
            seq[k] = inner / (k1 - k0 - 1)
        left.append(e)
        last = first
    x = np.array([seq[k] for k in range(min(seq), max(seq) + 1)], float)
    return min(seq), np.where((x > 0) & (x < 1), np.nan, x), np.array(left[::-1])


def best_slots(i):
    """Error, slot length, phase, depth and undisturbed pass time that fit series i best."""
    p, ms = piece(i)
    T, phase, best = np.arange(125.0, 126.0, 0.02), np.arange(0, 1, 1 / 32), (1e9,)
    for base in (192.6 if p == 8 else undisturbed(i)) + np.array([-1, 0, 1]):
        for depth in np.arange(0.30, 0.47, 0.01):
            e = slot_error(starts(ms), ms, ms - base, T, phase, np.full(T.size, depth), cap=10.0)
            j, k = np.unravel_index(np.argmin(e), e.shape)
            if e[j, k] < best[0]:
                best = (float(e[j, k]), float(T[j]), float(phase[k]), float(depth), float(base))
    return best


def wide(p, ms, base):
    """Slot lengths from 100 to 150 ms: the best one, its error, and the typical and the lowest error more than 0.5 ms away from it."""
    T, phase = np.exp(np.arange(np.log(100), np.log(150), 1e-4)), np.arange(0, 1, 1 / 16)
    depth = 0.35 if p == 8 else 0.40
    e = np.concatenate([slot_error(starts(ms), ms, ms - base, c, phase, np.full(c.size, depth)).min(1) for c in np.array_split(T, 4)])
    j = int(np.argmin(e))
    far = e[np.abs(T - T[j]) > 0.5]
    return T[j], e[j], np.median(far), far.min()


def one_clock():
    """One clock for series 2-14 together, through the pauses between them? Phase of every 60 passes on the engine's time axis."""
    load, windows = marks()[0], []
    for i in range(2, 15):
        p, ms, _ = series()[i]
        t = load[i] + starts(ms, GAP)
        windows += [(i, p, t[k:k + 60], ms[k:k + 60]) for k in range(60 if i == 2 else 0, 241, 60)]
    zero = windows[0][2][0]
    T, phase = np.append(np.arange(125.30, 125.60, 0.001), 125.44), np.arange(0, 1, 1 / 64)
    e = np.array([slot_error(t - zero, ms, ms - BASE[p], T, phase, np.full(T.size, DEPTH[p]), cap=10.0) for _, p, t, ms in windows])
    print(f"One clock for series 2-14, over {(windows[-1][2][-1] - zero) / 1e3:.0f} s. Phase of every 60 passes at 125.44 ms, as a share of a slot:")
    for i in range(2, 15):
        print(f"  series {i:2}:", " ".join(f"{x.argmin() / 64:.2f}" for w, x in zip(windows, e[:, -1]) if w[0] == i))
    whole = e.mean(0).min(1)
    print(f"  one phase for all: best slot length {T[whole.argmin()]:.3f} ms with error {whole.min():.1f}, typical error {np.median(whole):.1f};"
          f" a phase of its own for each part: {e[:, -1].min(1).mean():.1f}")


def depths():
    print("Speed in a slow slot, with the range in which the error stays within 5% of the best; error at the best depth, at 50% and at 75%")
    R, phase, found = np.arange(0.24, 0.561, 0.01), np.arange(0, 1, 1 / 64), {}
    for i in range(3, 17):
        p, ms = piece(i)
        tried = [slot_error(starts(ms, GAP), ms, ms - undisturbed(i) - b, np.full(R.size, 125.42), phase, R).min(1) for b in (-1, 0, 1)]
        e = min(tried, key=np.min)
        near = R[e <= e.min() * 1.05]
        found.setdefault(p, []).append(1 - R[e.argmin()])
        print(f"  series {i:2}, {p} tokens: {found[p][-1]:.0%} ({1 - near.max():.0%}-{1 - near.min():.0%}), "
              f"error {e.min():.1f}, {e[np.abs(R - .5).argmin()]:.1f}, {e[np.abs(R - .25).argmin()]:.1f}")
    for p, v in found.items():
        print(f"  {p} tokens: {min(v):.0%}-{max(v):.0%} of the full speed")


def thermostat(fits):
    def after(x, fast):
        """Share of slow slots right after a slow one and then so many fast ones."""
        hits = [x[j] for j in range(fast + 1, len(x)) if x[j - fast - 1] == 1 and (x[j - fast:j] == 0).all() and not np.isnan(x[j])]
        return f"{np.mean(hits):4.0%} of {len(hits):3}" if hits else "-"

    print("Slow share in each third of a series | next slot slow: after a slow one | after 1, 2 and 3 fast ones")
    for i in range(1, 17):
        p, ms, _ = series()[i]
        a = {1: 180, 2: 36, 15: 110, 16: 75}.get(i, 0)
        _, T, phase, depth, base = fits.get(i, (0, 125.42, 0, 0.39, 172.6))
        t, x = starts(ms[a:], GAP), ms[a:]
        if i < 3:  # these pieces start earlier than the fitted ones, so they get their own phase
            phase = min(np.arange(0, 1, 1 / 64), key=lambda q: np.minimum(slots(t, x, x - base, T, q, depth)[2] ** 2, 100).mean())
        first, seq, _ = slots(t, x, x - base, T, phase, depth)
        thirds = " ".join(f"{np.nanmean(y):.2f}" for y in np.array_split(seq, 3))
        print(f"  series {i:2}, {p} tokens: {thirds} | {after(seq, 0)} | {after(seq, 1)}, {after(seq, 2)}, {after(seq, 3)}")
        if i == 1:
            at = marks()[0][1] + starts(ms, GAP)[a] + (phase + first + int(np.argmax(seq == 1))) * T
            print(f"  first slow slot: {at / 1e3:.0f} s after the engine's start")


def shared():
    """Do neighbouring passes share one loss? A complete stop lies inside one pass, so every loss would be a multiple of one stop. A slow slot
    across a border gives two odd losses, but together they make a full one again."""
    rng, full, groups, pairs = np.random.default_rng(5), {1: 48.9, 4: 48.9, 8: 42.0}, {}, []

    def off(x, f):
        return np.abs(x - f * np.round(x / f))

    def chains(loss):
        """Runs of 1 to 6 passes with a loss, between two passes without one."""
        out, i = [], 0
        while i < len(loss):
            k = i
            while k < len(loss) and loss[k] >= 4.0:
                k += 1
            if 0 < i < k < len(loss) and k - i <= 6:
                out.append(loss[i:k])
            i = max(k, i + 1)
        return out

    print("Losses shared by neighbours: distance to a multiple of a full loss for the sums of such chains, by chance, share of 1,000 draws as good")
    for i in range(1, 17):
        p, ms, _ = series()[i]
        f, loss = full[p], ms - undisturbed(i)
        c = [x for x in chains(loss[60:] if i < 3 else loss) if len(x) >= 2]
        if len(c) >= 5:
            one, sums, cut = np.concatenate(c), np.array([x.sum() for x in c]), np.cumsum([len(x) for x in c])[:-1]
            chance = np.array([off(np.array([x.sum() for x in np.split(rng.permutation(one), cut)]), f).mean() for _ in range(1000)])
            mine = off(sums, f).mean()
            print(f"  series {i:2}, {p} tokens, {len(c):3} chains: {mine:4.1f} ms, by chance {chance.mean():4.1f} ms, {(chance <= mine).mean():.3f}")
            g = groups.setdefault("8 tokens" if p == 8 else "1 or 4 tokens", ([], []))
            g[0].append(off(sums, f)), g[1].append(chance.mean())
        else:
            print(f"  series {i:2}, {p} tokens: only {len(c)} chains")
        pairs += [x.sum() / f for x in chains(loss) if len(x) == 2 and all(6 < y < f - 6 for y in x)]
    for name, (mine, chance) in groups.items():
        print(f"  {name}: {np.concatenate(mine).mean():.1f} ms, by chance {np.mean(chance):.1f} ms")
    print(f"  {len(pairs)} pairs with an odd loss each: together {np.median(pairs):.2f} of a full one at the median")


def clock():
    fits = {i: best_slots(i) for i in range(2, 17)}
    print("Best slot length for each series, its error, and the speed in a slow slot")
    for i, (error, T, _, depth, _) in fits.items():
        print(f"  series {i:2}, {series()[i][0]} tokens: {T:.2f} ms, error {error:.1f}, {1 - depth:.0%}")
    T = [fits[i][1] for i in range(3, 17)]
    print(f"  the 14 series on the hot laptop: {min(T):.2f}-{max(T):.2f} ms")
    rng = np.random.default_rng(1)
    print("Slot lengths from 100 to 150 ms: best length and error (typical and lowest error elsewhere), then the same passes in random order")
    for i in range(3, 17):
        p, ms = piece(i)
        a, b = wide(p, ms, undisturbed(i)), wide(p, rng.permutation(ms), undisturbed(i))
        print("  series %2d: %.2f ms, %.1f (%.1f, %.1f) | random order: %.2f ms, %.1f (%.1f, %.1f)" % (i, *a, *b))
    one_clock()
    depths()
    thermostat(fits)
    shared()


# ---------------------------------------------------------------- the official session

def lost(key):
    """Undisturbed ms per token in a run, and the share of its writing time that was lost."""
    rows = []
    for a in answers(key):
        if a["write_n"] > 20:
            per = [(s * 1e3 / n, n) for _, s, n in steps(a)]
            long = sorted(ms for ms, n in per if n >= 10)
            rows.append((a["write_ms"], a["write_n"], np.median(long[:3]) if len(long) >= 3 else min(ms for ms, _ in per)))
    took, tokens, fast = np.array(rows).T
    best = np.median(np.sort(fast)[:8])
    return best, 1 - tokens.sum() * best / took.sum()


def runs():
    for key in ("d1", "d2"):
        lasted, per = {}, {}
        for i, a in enumerate(answers(key)):
            long, begin = a["read_ms"] > 4000, a["end"] - a["write_ms"] / 1e3
            if i >= 8:
                slow = [t - begin for t, s, n in steps(a) if n >= 8 and s * 1e3 / n > 165 * 1.05]
                lasted.setdefault("11-14 s" if long else "5-6 s", []).append(slow[0] if slow else a["write_ms"] / 1e3)
            if i >= 7:
                per.setdefault("long" if long else "short", []).append(a["write_ms"] / a["write_n"])
        print(f"Default, run {key}: full speed after rests of", "; of ".join(f"{k}: {spread(v, 0, 0, 100)} s" for k, v in sorted(lasted.items())))
        print("  ms per token after", "; after ".join(f"{k} prompts: {np.mean(v):.1f} ({min(v):.1f}-{max(v):.1f})" for k, v in sorted(per.items())))
    for key in ("d1", "d2", "c1", "c2"):
        print("%s: undisturbed %.1f ms per token, lost %.1f%% of the writing time" % (RUNS[key][17:], *(np.array(lost(key)) * (1, 100))))
    for key in ("q", "qm"):
        print(f"{RUNS[key][17:]}, ms per round (and rounds) of each answer:", " ".join(
            f"{a['write_ms'] / a['rounds']:.0f} ({a['rounds']})" for a in answers(key) if a.get("rounds")), "|", record(key).get("warnings"))
    for key in ("f1", "f2", "m1", "m2"):
        last = [a for a in answers(key) if a["write_n"] > 20 and a.get("rounds")][5:]
        for name, some in (("short", [a for a in last if a["read_ms"] <= 4000]), ("long", [a for a in last if a["read_ms"] > 4000])):
            if some:
                v = [a["write_ms"] / a["rounds"] for a in some]
                print(f"{RUNS[key][17:]}: {len(v)} answers after {name} prompts, {min(v):.0f}-{max(v):.0f} ms per round, median {np.median(v):.0f}")
    usable = [np.median([p["tokens"] / p["rounds"] for p in prompts()]), np.median([p["flux_tokens"] / p["flux_rounds"] for p in prompts()])]
    print("Usable tokens per round, median of the 20 prompts: DFlash %.2f, DFlux %.2f" % tuple(usable))
    print(f"Reads while writing at full speed: default {GB / .165:.1f} GB/s, DFlash {6.08 / .2368:.1f} GB/s")
    for key, base in (("c1", 163.5), ("c2", 164.8)):
        samples, reps, watts = record(key)["samples"], record(key)["repetitions"], {}
        shift = np.median([r["t_start_s"] - a["start"] for r, a in zip(reps, answers(key))]) if len(reps) == len(answers(key)) else 0
        for t, s, n in (x for a in answers(key) for x in steps(a) if x[2] >= 12 and x[0] > 300):
            here = [x["package_w"] for x in samples if t + shift + .5 <= x["t_s"] <= t + s + shift - .3 and x.get("package_w") is not None]
            if here:
                watts.setdefault("slowed" if s * 1e3 / n > base * 1.05 else "at full speed", []).append(np.mean(here))
        print(f"Processor, run {key}: chip power", ", ".join(f"{k} {np.mean(v):.1f} W ({len(v)} stretches)" for k, v in sorted(watts.items())))


# ---------------------------------------------------------------- all rounds of the official session

MORE = []  # names of further runs, from the command line
SLOWER = 0.02  # so much longer passes of 4 tokens mean that every pass of a run was slower. Normal runs: within 0.6%, slow ones: from 4.4% on


def session():
    """The finished runs of the official session by setup, with number and name, and the names of its two quality runs with llama.cpp. OpenVINO
    only had one round."""
    state, out = load_json(RESULTS / "official-session" / "state.json"), {}
    for r in state["runs"]:
        if r["status"] == "ok" and "openvino" not in r["name"]:
            out.setdefault(r["name"], []).append((r["n"], r["run_id"]))
    return out, [q["run_id"] for name, q in state["quality"].items() if "openvino" not in name]


@functools.cache
def reading(key):
    """For each request after the first: tokens in the prompt, ms for reading it without its last 4 tokens, and ms for these 4. They always get
    a pass of their own, which begins when the state has been saved. The log shows no other single pass."""
    out = []
    for a in tasks(key)[1:]:
        last = (a["end"] - a["state"]) * 1e3 - a["write_ms"] if "state" in a else math.nan
        out.append((a["read_n"], a["read_ms"] - last, last))
    return np.array(out)


@functools.cache
def units(key):
    """For each answer: ms per round with a helper. Without one, ms per pass among the first 100 tokens or so, which come right after a rest."""
    some = [a for a in answers(key) if a["write_n"] > 20]
    if any(a.get("rounds") for a in some):
        return np.array([a["write_ms"] / (a.get("rounds") or math.nan) for a in some])
    return np.array([s * 1e3 / (n - 1) for _, s, n in (steps(a)[0] for a in some)])


def slowed(key, base):
    """Share of slow slots after 90, 140 and 190 tokens of the answers, and how long they usually run at full speed (s)."""
    took, more, lasted = np.zeros(3), np.zeros(3), []
    for a in answers(key):
        if a["write_n"] > 200:
            done, first = 0, None
            for t, s, n in steps(a):
                passes = n - (done == 0)  # the first token needs no pass of its own
                if done >= 90:
                    i = min(2, (done - 90) // 50)
                    took[i], more[i] = took[i] + s * 1e3, more[i] + s * 1e3 - passes * base
                if first is None and s * 1e3 > passes * base * 1.05:
                    first = t - (a["end"] - a["write_ms"] / 1e3)
                done += n
            lasted.append(a["write_ms"] / 1e3 if first is None else first)
    return more / took / 0.39, np.median(lasted)


def number(x, *path):
    for p in path:
        x = x.get(p) if isinstance(x, dict) else None
    return math.nan if x is None else float(x)


@functools.cache
def others():
    """Time and share of the processor that other programs used (%), every 5 s, as far as the session's own logs are there."""
    out = []
    for path in sorted((RESULTS / "official-session").glob("others-*.csv")):
        with path.open(encoding="utf-8", newline="") as file:
            out += [(dt.datetime.fromisoformat(r["time_utc"]), float(r["cpu_other_pct"])) for r in csv.DictReader(file) if r["cpu_other_pct"]]
    return out


def conditions(key):
    r = record(key)
    on = [x for x in r["samples"] if number(x, "package_w") > 12] or r["samples"]  # not during the rests. The oldest records have no power

    def mean(some, *path):
        v = np.array([number(x, *path) for x in some])
        return v[np.isfinite(v)].mean() if np.isfinite(v).any() else math.nan

    begin, during = r.get("start", {}).get("time_utc"), []
    if begin:
        begin = dt.datetime.fromisoformat(begin.replace("Z", "+00:00"))
        during = [x for t, x in others() if begin <= t <= begin + dt.timedelta(seconds=r["samples"][-1]["t_s"])]
    clock = np.array([number(x, "gpu_mhz") for x in on])
    clock = np.median(clock[np.isfinite(clock)]) if np.isfinite(clock).any() else math.nan
    return (f"TZS1 {number(r, 'start', 'thermal_c', 'TZS1'):.0f} C before, {mean(on[-60:], 'thermal_c', 'TZS1'):.0f} C at the end | "
            f"chip {mean(on, 'package_w'):.1f} W, cores {mean(on, 'cores_w'):.1f}, graphics {mean(on, 'gpu_w'):.1f} at {clock:.0f} MHz | "
            f"processor {mean(on, 'cpu_load_pct'):.1f}% busy, other programs {np.mean(during) if during else math.nan:.1f}% | free RAM before {number(r, 'conditions_before', 'available_mib') / 1024:.1f} GiB")


def show(n, key, before):
    """Prints one run and compares it with the mean of the runs before, request by request. Returns the changes that matter."""
    x, u, early = reading(key), units(key), np.array([a["write_n"] == 1 for a in tasks(key)[1:]])
    old, old_u, long = np.mean([reading(k) for k in before], axis=0), np.mean([units(k) for k in before], axis=0), x[:, 0] > 500
    single, unit, late = np.nanmedian(x[:, 2] / old[:, 2]) - 1, np.nanmedian(u / old_u) - 1, np.array_split(x[~early, 2], 2)
    helper = [a["guess_ms"] / a["rounds"] for a in answers(key) if a["write_n"] > 20 and a.get("rounds")]
    print(f"  run {n}: passes of 4 tokens {np.nanmedian(x[early, 2]):.0f} ms right after loading, {np.nanmedian(late[0]):.0f} and {np.nanmedian(late[1]):.0f} in the "
          f"two halves, lowest {np.nanpercentile(x[:, 2], 12.5):.0f} ({single:+.1%})")
    print(f"    {'a round' if helper else 'passes of 1 token at full speed'} {np.nanmedian(u):.1f} ms ({unit:+.1%})"
          + (f", of that the guesses {np.median(helper):.1f}" if helper else "")
          + f" | reading long prompts {np.nanmedian(x[long, 1] / old[long, 1]) - 1:+.1%}, short ones {np.nanmedian(x[~long, 1] - old[~long, 1]):+.0f} ms")
    if not helper:
        whole = np.array([a["write_ms"] / (a["write_n"] - 1) for a in answers(key) if a["write_n"] > 20])
        share, lasted = slowed(key, np.nanpercentile(u, 12.5))
        print(f"    whole answers {np.median(whole):.1f} ms per token | slow slots after 90, 140 and 190 tokens: {', '.join(f'{s:.0%}' for s in share)}"
              f" of the time | full speed for {lasted:.0f} s")
    print(f"    {conditions(key)}")
    return single, unit


def lowest(key):
    """The passes of 4 tokens without slow slots (ms): only one in eight is shorter."""
    return np.nanpercentile(reading(key)[:, 2], 12.5)


def usual():
    """The lowest passes of 4 tokens in rounds 1 and 2, for each setup (ms)."""
    return {name: np.mean([lowest(key) for _, key in keys[:2]]) for name, keys in session()[0].items() if name != "server-cpu"}


def longer(key):
    """How much longer the passes of 4 tokens took than usual. A setup that is not in the official session is compared with DFlash."""
    return lowest(key) / usual().get(key[17:].split("_")[0], usual()["server-igpu-dflash"]) - 1


def level():
    for key in MORE:
        if math.isfinite(loading(key)[1]):
            print(f"{key}: passes of 4 tokens {lowest(key):.0f} ms, {longer(key):+.1%} against rounds 1 and 2, {len(reading(key))} requests:",
                  "every pass was SLOWER, and not because of heat" if longer(key) > SLOWER else "normal")
        else:
            print(f"{key}: no weights on the graphics unit, so this check says nothing")


def warmth(key):
    """For each long answer of the default: TZS1 while it was written (C), and the share of slow slots after its first 140 tokens."""
    r, base, out = record(key), np.nanpercentile(units(key), 12.5), []
    shift = np.median([x["t_start_s"] - a["start"] for x, a in zip(r["repetitions"], tasks(key))])
    t, board = np.array([(x["t_s"], number(x, "thermal_c", "TZS1")) for x in r["samples"]]).T
    for a in answers(key):
        took = made = done = 0
        for _, s, n in steps(a):
            if done >= 140:
                took, made = took + s * 1e3, made + n
            done += n
        here = (t >= a["end"] - a["write_ms"] / 1e3 + shift) & (t <= a["end"] + shift)
        if done >= 180 and made and here.any():
            out.append((np.nanmean(board[here]), (1 - base * made / took) / 0.39))
    return np.array(out)


def by_prompt(key):
    """The default's answers by type of prompt: ms per token at the median, and the share of slow slots in whole answers."""
    base, kinds = np.nanpercentile(units(key), 12.5), {}
    for r, a in zip(record(key)["repetitions"], answers(key)):
        if r["phase"] == "measured":
            kinds.setdefault(r["prompt"].split("-")[0], []).append(a["write_ms"] / (a["write_n"] - 1))
    return base, {kind: (np.median(ms), (1 - base / np.median(ms)) / 0.39) for kind, ms in kinds.items()}


def nights():
    print("Every run against the mean of the first two with the same setup. If the passes of 4 tokens take at least 1.2% longer (2 ms), every pass\n"
          "is slower, and heat alone cannot be the reason. If they do not, a slower run only had more slow slots.")
    (every, quality), changes, loads = session(), [], []
    print("Loading, in the order of time: free RAM before | until Windows had handed out the memory for the weights | the lowest passes of 4 tokens")
    for key in sorted([key for some in every.values() for _, key in some] + quality + MORE):
        free, took = loading(key)
        if math.isfinite(took):
            loads.append((took, longer(key)))
            print(f"  {key[:15]} {key[17:].rsplit('_', 1)[0]}: {free:.0f} MiB | {took:.2f} s | {lowest(key):.0f} ms ({loads[-1][1]:+.1%})")
    for text, some in (("at most 0.45 s", [x for x in loads if x[0] <= 0.45]), ("longer", [x for x in loads if x[0] > 0.45])):
        print(f"  handed out after {text}: {len(some)} runs, {min(x[1] for x in some):+.1%} to {max(x[1] for x in some):+.1%}, rank correlation of time and "
              f"change {spearmanr(*zip(*some)).statistic:.2f}")
    for name, keys in every.items():
        print(name)
        changes += [(n, *show(n, key, [k for _, k in keys[:2]])) for n, key in keys]
    print("Change of the passes of 4 tokens, in the order of the runs:", ", ".join(f"{n}: {single:+.1%}" for n, single, _ in sorted(changes)))
    print("  no measurable change: up to 1.2%. Every pass slower:", ", ".join(str(n) for n, single, _ in sorted(changes) if single >= .012) or "in no run")
    for n, key in every.get("server-cpu", [])[2:]:
        ms = np.median(units(key))
        print(f"Processor, run {n}, at full speed: {ms:.1f} ms per pass.", "At most 168, so only the graphics unit is slower" if ms <= 168 else
              "At least 172, so the RAM is slower for everything" if ms >= 172 else "Between 168 and 172, so this stays open")
    plain = [key for _, key in every["server-default"]] + [key for key in MORE if "_server-default_" in key]
    print("The default's last ten long answers: TZS1 (C), and the share of slow slots after the first 140 tokens")
    for key in sorted(plain):
        if len(x := warmth(key)[-10:]) == 10:
            print(f"  {key}: {np.median(x[:, 0]):.0f}, {np.median(x[:, 1]):.0%} ({x[:, 1].min():.0%} to {x[:, 1].max():.0%})")
    for key in quality + MORE:
        print(f"{key}, {len(reading(key))} requests\n    {conditions(key)}")
        if key in plain:
            base, kinds = by_prompt(key)
            print(f"    at full speed {base:.1f} ms per pass | " + ", ".join(f"{k} {ms:.0f} ms with {slow:.0%} slow slots" for k, (ms, slow) in kinds.items()))


def remedy():
    """E099. llama-bench measures 40 passes after each load, so a slowdown of some seconds shows in the first ones only."""
    name = "2026-12-25-0302-pages"
    sensors = next((p for p in (PUBLIC / "patches" / name / "conditions.csv", RESULTS / "patches" / name / "conditions.csv") if p.exists()), None)
    rows = []
    if sensors:
        with sensors.open(encoding="utf-8", newline="") as file:
            rows = [r for r in csv.DictReader(file) if r["gpu_mhz"] and float(r["gpu_mhz"]) >= 1900 and r["chip_w"]]
    print("Passes of 4 tokens after each load of E099 (ms): the first 20 and the last 10 at the median | chip power, second by second (W)")
    for path in sorted((RESULTS / "patches" / name).glob("*.out"), key=lambda p: (p.name[:6] != "before", p.name)):
        ms = np.array(next(json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.startswith("{"))["samples_ns"]) / 1e6
        watts = " ".join(f"{float(r['chip_w']):.0f}" for r in rows if r["step"] == path.stem)
        print(f"  {path.stem}: {np.median(ms[:20]):.0f}, {np.median(ms[-10:]):.0f} | {watts}")


# ---------------------------------------------------------------- the long runs of E047, from the log of the RAM

LEVELS = {  # GB/s, read and written together: full speed, then the slow level or both slow levels, as the readings show them
    "server-default": (34.1, 20.9), "server-igpu-dflash": (29.9, 20.2), "server-igpu-dflux": (29.9, 19.9), "server-cpu": (32.5, 22.7, 18.8)}
READING = 0.051  # s, the time that one reading covers


@functools.cache
def traffic():
    """The log of ram_clock.py: the end of every reading (UTC, s), and the GB/s read and written together since the one before."""
    t, read, written = np.loadtxt(RESULTS / "e047-e048" / "ram-1.csv.gz", delimiter=",", skiprows=1, usecols=(0, 2, 3), unpack=True)
    return t, read + written


def written(key):
    """The answers of a run: begin and end of the writing (UTC, s), tokens, tokens or rounds after the first token, and s for reading the prompt."""
    out = []
    for r in record(key)["repetitions"]:
        if r["gen_tokens"] > 20:
            end = dt.datetime.fromisoformat(r["started_utc"]).timestamp() + r["wall_ms"] / 1e3
            out.append((end - r["gen_ms"] / 1e3, end, r["gen_tokens"], r["gen_tokens"] - 1 - (r["draft_accepted"] or 0), r["prompt_ms"] / 1e3))
    return out


def full_speed(key, slow):
    """Where the first 10 s of writing begin in which a fifth of the readings are at most this slow (GB/s): seconds of writing, seconds since the
    first token, and tokens until then. The first answer is left out of the search, because the graphics programs are compiled meanwhile."""
    (t, gbs), every, wrote, made = traffic(), written(key), 0, 0
    rows = []
    for n, (a, b, tokens, _, _) in enumerate(every):
        here = (t > a + 0.3) & (t < b)  # the first readings still contain the end of reading the prompt
        if n:
            rows.append(np.c_[wrote + t[here] - a, t[here] - every[0][0], made + tokens * (t[here] - a) / (b - a), gbs[here] < slow])
        wrote, made = wrote + b - a, made + tokens
    rows, count = np.concatenate(rows), round(10 / READING)
    hits = np.flatnonzero(np.convolve(rows[:, 3], np.ones(count), "valid") >= count / 5)
    return rows[hits[0], :3] if len(hits) else None, wrote, made


def while_writing(key, begin, end):
    """Time and GB/s of the readings while a run was writing, between two times since its first token (s)."""
    (t, gbs), every = traffic(), written(key)
    here = np.any([(t > max(a + 0.1, every[0][0] + begin)) & (t < min(b, every[0][0] + end)) for a, b, *_ in every], axis=0)
    return t[here], gbs[here]


def jumps(key, high, low, begin, end):
    """When the traffic changed between two levels (UTC, s). Every change lies within a reading, and the height of this reading shows where."""
    t, gbs = while_writing(key, begin, end)
    share = np.clip((gbs - low) / (high - low), 0, 1)
    before, at, after = share[:-2], share[1:-1], share[2:]
    joined = (t[2:] - t[:-2]) < 3 * READING
    down, up = joined & (before > .85) & (after < .15), joined & (before < .15) & (after > .85)
    return np.sort(np.r_[t[1:-1][down] - (1 - at[down]) * READING, t[1:-1][up] - at[up] * READING])


def beat(times):
    """The period between 100 and 160 ms that these times fit best (ms), how well (1: a perfect clock), and how well random times would do."""
    periods = np.arange(100, 160, .02)
    fit = np.abs(np.concatenate([np.exp(2j * np.pi * np.outer(1e3 / p, times - times[0])).mean(1) for p in np.split(periods, 10)]))
    chance = math.sqrt(math.log(max(2, (times[-1] - times[0]) * (1 / .1 - 1 / .16))) / len(times))
    return periods[fit.argmax()], fit.max(), chance


def shape(key, begin, end, shortest, longest, keep):
    """All readings of similar rounds on top of each other: length of a round (ms), GB per round, the usual GB/s, the GB/s of the 30 ms with the
    least traffic, and how many ms each round would save if it always ran at the usual GB/s."""
    t, gbs = while_writing(key, begin, end)
    periods, size, where, height, lengths = np.arange(shortest, longest, .5) / 1e3, round(9 * (shortest + longest) / 2e3 / READING), [], [], []
    for x, y in zip(np.split(t, range(size, len(t), size)), np.split(gbs, range(size, len(t), size))):
        if len(x) < size or np.diff(x).max() > .1 or not keep(y):
            continue
        z = np.exp(-2j * np.pi * np.outer(1 / periods, x - x.mean())) @ (y - y.mean())
        best = np.abs(z).argmax()
        if np.abs(z[best]) ** 2 / (size * ((y - y.mean()) ** 2).sum()) > .2 and 0 < best < len(periods) - 1:  # a clear rhythm of rounds
            where.append(((x - x.mean()) / periods[best] + np.angle(z[best]) / (2 * np.pi)) % 1)
            height.append(y)
            lengths.append(periods[best])
    where, height, length = np.concatenate(where), np.concatenate(height), np.median(lengths)
    steps_of_10 = np.round(length * 100).astype(int)
    profile = np.array([height[(where * steps_of_10).astype(int) == i].mean() for i in range(steps_of_10)])
    usual, least = np.median(np.sort(profile)[steps_of_10 // 2:]), np.convolve(np.r_[profile, profile[:2]], np.ones(3) / 3, "valid").min()
    return 1e3 * length, height.mean() * length, usual, least, 1e3 * length * (1 - height.mean() / usual), len(lengths)


def long():
    blocks = load_json(RESULTS / "e047-e048" / "state.json")["blocks"]
    every = [(kind, r["name"], r["run_id"]) for kind in ("headline", "short") for r in blocks[kind]["runs"] if r["status"] == "ok"]
    print("How long does the full speed last? Until a fifth of the readings are slow for 10 s. GB/s means read and written together")
    for kind, name, key in every:
        found, wrote, made = full_speed(key, LEVELS[name][1] + 1.8)
        text = f"not within {wrote / 60:.1f} min of writing, {made} tokens" if found is None else (
            f"{found[0] / 60:.1f} min of writing, {found[1] / 60:.1f} min since the first token, {found[2]:.0f} tokens")
        print(f"  {name}, {kind}: {text}")
    print("ms per token or round, and tok/s, for every 3 minutes since the first token")
    for kind, name, key in every:
        some, row = written(key), []
        for i in range(10):
            part = [x for x in some if 180 * i <= (x[0] + x[1]) / 2 - some[0][0] < 180 * (i + 1)]
            if part:
                s, tokens, units_ = sum(b - a for a, b, *_ in part), sum(x[2] - 1 for x in part), sum(x[3] for x in part)
                row.append(f"{1e3 * s / units_:.0f} ({tokens / s:.1f})")
        print(f"  {name}, {kind}: " + ", ".join(row))
    print("Readings within 0.8 GB/s of each level while writing, those closer to the slow levels than to the full speed, and the mean of all, by minutes "
          "since the first token")
    for kind, name, key in every:
        for a, b in ((0, 3), (3, 6), (6, 9), (9, 12), (12, 15), (15, 20), (20, 31)):
            _, gbs = while_writing(key, 60 * a, 60 * b)
            if len(gbs) > 300:
                print(f"  {name}, {kind}, {a}-{b}: " + ", ".join(f"{x}: {np.mean(np.abs(gbs - x) < .8):.0%}" for x in LEVELS[name]) +
                      f" | slow {np.mean(gbs < sum(LEVELS[name][:2]) / 2):.0%} | mean {gbs.mean():.1f}")
    print("A second slow level with a helper? Stretches of at least 0.5 s in which the average over 7 readings (one round) is below 18.3 GB/s")
    for name, key in [(name, key) for kind, name, key in every if kind == "headline" and "dfl" in name]:
        t, gbs = while_writing(key, 300, 1860)
        low = np.flatnonzero(np.diff(np.r_[0, np.convolve(gbs, np.ones(7) / 7, "valid") < 18.3, 0]))
        found = [(t[a], t[b - 1] - t[a], np.median(gbs[a:b + 6])) for a, b in zip(low[::2], low[1::2]) if .5 <= t[b - 1] - t[a] < 30]
        found = [x for x in found if x[2] > 10]  # almost no traffic: a graphics program is compiled
        print(f"  {name}: {sum(x[1] for x in found):.0f} s in all" + "".join(
            f", {dt.datetime.fromtimestamp(a, dt.timezone.utc):%H:%M:%S} UTC {s:.1f} s at {level_:.1f} GB/s" for a, s, level_ in found))
    print("The changes between two levels: how many, the period that they fit best, how well (1: a perfect clock), and how well by chance")
    for kind, name, key in every:
        for pair, a, b in ((LEVELS[name][:2], 3, 10), (LEVELS[name][:2], 10, 31), (LEVELS[name][1:], 12, 14), (LEVELS[name][1:], 14, 16), (LEVELS[name][1:], 16, 18)):
            if len(pair) == 2 and len(times := jumps(key, *pair, 60 * a, 60 * b)) >= 20:
                print(f"  {name}, {kind}, {pair[0]} and {pair[1]} GB/s, minutes {a}-{b}: {len(times)}, " + "{:.2f} ms, {:.2f} ({:.2f})".format(*beat(times)))
    print("The shape of a round: ms, GB, usual GB/s, GB/s in the 30 ms with the least traffic, ms that a round would save without this dip, stretches used")
    for kind, name, key in every:
        if "dfl" in name:
            slow_only = kind == "headline"
            print(f"  {name}, {kind}: " + "{:.0f} ms, {:.2f} GB, {:.1f}, {:.1f}, {:.1f} ms, {}".format(
                *(shape(key, 840, 1860, 315, 390, lambda y: np.mean(y > 23) < .03) if slow_only else shape(key, 60, 900, 215, 262, lambda y: y.mean() > 26))))
    print("Reading a prompt as a rest: seconds at full speed at the begin of the answers after minute 12, by the time for reading (s), at the median")
    for kind, name, key in every:
        (t, gbs), some, found = traffic(), written(key), {}
        for a, b, _, _, read in some:
            if a > some[0][0] + 720 and kind == "headline":
                here = (t > a + .1) & (t < b)
                low = gbs[here] < LEVELS[name][1] + 1.8
                first = np.flatnonzero(low[:-1] & low[1:])
                found.setdefault("under 3" if read < 3 else "over 6" if read > 6 else "3-6", []).append(t[here][first[0]] - a if len(first) else b - a)
        if found:
            print(f"  {name}: " + ", ".join(f"{k} s: {np.median(v):.1f} ({len(v)} answers)" for k, v in sorted(found.items(), reverse=True)))


# ---------------------------------------------------------------- heat models

@functools.cache
def history(key):
    """What happened during the hot series ("e") or a run of the default, every 0.25 s: traffic of the weights (GB/s), tokens per pass or
    reading, chip power (W), and whether slots were slow (1), not slow (0) or unclear (nan)."""
    if key == "e":
        load, end = marks()
        n = int((end[14] / 1e3 + 1) / STEP)
        traffic, on, kind = np.zeros(n), np.full(n, np.nan), np.zeros(n)
        for i in range(15):
            p, ms, _ = series()[i]
            ms = ms + GAP
            t = load[i] / 1e3 + np.concatenate([[0], np.cumsum(ms)]) / 1e3
            g, read = np.arange(int(t[0] / STEP) + 1, int(t[-1] / STEP)), np.arange(len(t)) * GB
            traffic[g], kind[g] = (np.interp((g + 1) * STEP, t, read) - np.interp(g * STEP, t, read)) / STEP, p
            near = np.interp(g * STEP, t[:-1], [ms[max(0, k - 25):k + 25].mean() for k in range(len(ms))])
            on[g] = np.where(near > BASE[p] * 1.05, 1, np.where(near < BASE[p] * 1.015, 0, np.nan))
        return dict(traffic=traffic, on=on, kind=kind, power=np.select([kind == p for p in WATT], list(WATT.values()), 0.0))
    n = int((answers(key)[-1]["end"] + 1) / STEP)
    traffic, on, reading = np.zeros(n), np.full(n, np.nan), np.zeros(n)
    for a in answers(key):
        begin = a["end"] - a["write_ms"] / 1e3
        reading[int((begin - a["read_ms"] / 1e3) / STEP):int(begin / STEP)] = 1
        for t, s, tokens in steps(a):
            if s >= 1:
                ms, part = s * 1e3 / tokens, slice(int(t / STEP), int((t + s) / STEP))
                traffic[part] = GB / ms * 1e3
                if tokens >= 8:
                    on[part] = 1 if ms > 165 * 1.05 else 0 if ms < 165 * 1.02 else np.nan
    watt = [(x["t_s"], x["package_w"]) for x in record(key)["samples"] if x.get("package_w") is not None]
    return dict(traffic=traffic, on=on, reading=reading, power=np.interp(np.arange(n) * STEP, *zip(*watt)))


def low_pass(x, tau):
    a = STEP / tau if tau > STEP else 1.0
    return lfilter([a], [1, -(1 - a)], x)


def fit(m):
    """m: time constants of the heat stores (taus, s), how many of the longest start warm (ns), extra heat of 8-token passes per GB (k8), heat
    per W of chip power (c) and heat while a prompt is read (hread, both as GB/s), and what every pass of the hot series moved on top of real
    writing (extra, as a share of the weights). Finds the weight of each store and its state at the start, so that the sum of all stores is at
    the limit (1) while slots are slow, and at most there while they are not."""
    taus, ns, keys, parts, on = m["taus"], m["ns"], ("e", "d1", "d2"), [], []
    for r, key in enumerate(keys):
        h = history(key)
        if key == "e":
            more = np.select([h["kind"] == 8, h["kind"] == 4], [m["k8"], 1 + (m["k8"] - 1) * 0.19], 1.0)
            heat = h["traffic"] * (more + m.get("extra", 0.0))
        else:
            heat = h["traffic"] + h["reading"] * m["hread"]
        heat = heat + m["c"] * np.where(h["traffic"] > 0, h["power"] - 17.0, 0)
        at = np.arange(0, len(heat), 4)
        warm = np.zeros((len(at), ns * len(keys)))
        for q in range(ns):
            warm[:, r * ns + q] = np.exp(-at * STEP / taus[len(taus) - ns + q])
        parts.append(np.hstack([np.array([low_pass(heat, tau) for tau in taus]).T[at], warm]))
        on.append(h["on"][at])
    A, on, n = np.vstack(parts), np.concatenate(on), len(taus)
    low = np.r_[np.zeros(n), np.full(A.shape[1] - n, -0.02)]
    high = np.r_[np.full(n, np.inf), np.full(A.shape[1] - n, 0.6)]
    slow, fast, above = on == 1, on == 0, np.zeros(len(on), bool)
    for _ in range(30):
        use = slow | above
        w = lsq_linear(A[use], np.ones(use.sum()), bounds=(low, high)).x
        now = fast & (A @ w > 1)
        if (now == above).all():
            break
        above = now
    return dict(m, w=w[:n], start={key: np.r_[np.zeros(n - ns), w[n + r * ns:n + (r + 1) * ns]] for r, key in enumerate(keys)})


def work(m, gb, ms, r, k, watt):
    """One kind of work: ms per pass or round at full speed, share r lost in a slow slot, heat at full speed (h) and in a slow slot (hs).
    k: heat per GB, compared with passes of 1 token."""
    full, chip = gb / ms * 1e3, m["c"] * (watt - 17.0)
    return dict(ms=ms, r=r, h=full * k + chip, hs=full * (1 - r) * k + chip)


def simulate(phases, m, state):
    """Phases: ("idle" or "read", seconds, None) or ("write", passes or rounds, work). Once per slot, the sum of the heat stores is compared
    with the limit: from 1 on, the slot is slow. Returns kind, seconds and share of slow slots for each phase, and the last state."""
    w, taus, th, out = [float(x) for x in m["w"]], m["taus"], [float(x) for x in state], []
    stores, share = range(len(taus)), [1 - math.exp(-SLOT / t) for t in taus]
    for what, amount, job in phases:
        if what != "write":
            h = m["hread"] if what == "read" else 0.0
            for i in stores:
                th[i] += (w[i] * h - th[i]) * (1 - math.exp(-amount / taus[i]))
            out.append((what, amount, 0.0))
            continue
        fast = SLOT * 1e3 / job["ms"]
        seconds = slow = count = 0.0
        while amount > 1e-9:
            s = sum(th) >= 1.0
            done, h = (fast * (1 - job["r"]), job["hs"]) if s else (fast, job["h"])
            if done <= amount:
                for i in stores:
                    th[i] += (w[i] * h - th[i]) * share[i]
                q = 1.0
            else:
                q = amount / done
                for i in stores:
                    th[i] += (w[i] * h - th[i]) * (1 - math.exp(-SLOT * q / taus[i]))
            amount = amount - done if q == 1.0 else 0.0
            seconds, slow, count = seconds + SLOT * q, slow + s * q, count + q
        out.append((what, seconds, slow / count if count else 0.0))
    return out, th


def warm(m):
    """State at the start of a run in the official session."""
    return (m["start"]["d1"] + m["start"]["d2"]) / 2


def replay(key, m, job, state, unit="write_n"):
    """A run of the official session with its own pauses and prompts. Returns seconds and slow share for the writing of each answer."""
    phases, before = [], 0.0
    for a in answers(key):
        begin = a["end"] - a["write_ms"] / 1e3
        read = a["read_ms"] / 1e3
        phases += [("idle", max(0.0, begin - read - before), None), ("read", read, None), ("write", a[unit], job)]
        before = a["end"]
    return [x[1:] for x in simulate(phases, m, state)[0] if x[0] == "write"]


def hot(m):
    """Mean ms per pass in the first 15 series, calculated."""
    more = {1: 1.0, 4: 1 + (m["k8"] - 1) * 0.19, 8: m["k8"]}
    job = {p: work(m, GB, BASE[p], DEPTH[p], more[p] + m.get("extra", 0.0), WATT[p]) for p in BASE}
    load, end = marks()
    phases = [("idle", load[0] / 1e3, None)]
    for i in range(15):
        phases += [("write", 300, job[series()[i][0]])] + ([("idle", max(0, (load[i + 1] - end[i]) / 1e3), None)] if i < 14 else [])
    return np.array([x[1] * 1e3 / 300 for x in simulate(phases, m, m["start"]["e"])[0] if x[0] == "write"])


def judged(m):
    """Fits a model and adds its errors when only the schedule of the work goes in (ms), and the slow shares it gives for the helpers."""
    m = fit(m)
    e, d = hot(m) - [series()[i][1].mean() for i in range(15)], []
    for key in ("d1", "d2"):
        took = replay(key, m, work(m, GB, 165.0, .39, 1, 18.4), m["start"][key])
        d += [s * 1e3 / a["write_n"] - a["write_ms"] / a["write_n"] for (s, _), a in zip(took, answers(key))][1:]
    helpers = {}
    for key, job in (("f1", work(m, 6.08, 236.8, .335, m["k8"], 25.0)), ("m1", work(m, 6.06, 209.4, .36, 1 + (m["k8"] - 1) * 0.19, 22.0))):
        took = np.array(replay(key, m, job, warm(m), "rounds"))
        helpers[key] = np.average(took[:, 1], weights=took[:, 0])
    return dict(m, hot=np.sqrt((e ** 2).mean()), default=np.sqrt(np.mean(np.square(d))), bias=np.mean(d), answers=len(d), helpers=helpers)


@functools.cache
def family(extra):
    """The 90 variants. extra: see fit."""
    out = []
    for taus, ns in (([1, 4, 15, 60, 240, 1000], 2), ([5, 30, 150, 600], 1), ([10, 60, 350, 2000], 1), ([15, 120, 800], 1), ([20, 400], 1)):
        for k8, c in ((1.08, 0), (1.12, 0), (1.04, 0.2), (1.0, 0.2), (1.0, 0.35), (1.0, 0.5)):
            out += [judged(dict(taus=[float(t) for t in taus], ns=ns, k8=k8, c=c, hread=float(h), extra=extra)) for h in (0, 5, 10)]
    return out


def accepted(extra=0.0):
    return [m for m in family(extra) if m["hot"] <= 3.0 and m["default"] <= 3.0]


def slows_at(key, per_token, base):
    """Start of the first answer that takes 3% longer per token than undisturbed ones, if the next one does so, too (s)."""
    return next((a["start"] for a, x, y in zip(answers(key), per_token, per_token[1:]) if min(x, y) > base * 1.03), math.nan)


def models():
    good, everyone = accepted(), family(0.0)
    print(f"{len(good)} of {len(everyone)} variants keep both errors at or below 3 ms")
    for taus in dict.fromkeys(tuple(m["taus"]) for m in everyone):
        print(f"  heat stores of {', '.join(f'{t:.0f}' for t in taus)} s: {sum(tuple(m['taus']) == taus for m in good)} accepted")
    print(f"  only heat from traffic: {sum(m['c'] == 0 for m in good)}; heat from the chip, too: {sum(m['c'] > 0 for m in good)}")
    print("  errors: hot series", spread([m["hot"] for m in good], 1, 0, 100), "ms;", good[0]["answers"], "answers of the default",
          spread([m["default"] for m in good], 1, 0, 100), "ms")
    print("  steady limit:", spread([1 / m["w"].sum() for m in good], 1, 0, 100), "GB/s")
    print("  not fitted, share of slow slots in short answers: DFlash", spread([m["helpers"]["f1"] for m in good], 2, 0, 100), "| MTP",
          spread([m["helpers"]["m1"] for m in good], 2, 0, 100))
    real = [series()[i][1].mean() for i in range(15)]
    best = hot(min(good, key=lambda m: m["hot"] ** 2 + m["default"] ** 2))
    print("  hot series, measured/calculated with the best variant (ms):", " ".join(f"{a:.0f}/{b:.0f}" for a, b in zip(real, best)))
    print("One heat store alone: errors of the hot series and of the default (ms)")
    for tau in (30, 47, 80, 200, 400):
        m = judged(dict(taus=[float(tau)], ns=1, k8=1.08, c=0.0, hread=5.0))
        print(f"  {tau} s: {m['hot']:.1f} and {m['default']:.1f}")
    four = dict(taus=[5.0, 30.0, 150.0, 600.0], ns=1, c=0.0, hread=5.0, k8=1.08)
    print("Passes of 8 tokens, ms: measured", " ".join(f"{real[i]:.0f}" for i in (5, 8, 11, 14)))
    for name, change in (("same heat per GB", dict(k8=1.0)), ("8% more heat", {}), ("heat from the chip instead", dict(k8=1.0, c=0.35))):
        print(f"  {name}:", " ".join(f"{hot(fit({**four, **change}))[i]:.0f}" for i in (5, 8, 11, 14)))
    print("Extra heat of 8-token passes: error of the hot series (ms):",
          ", ".join(f"{k - 1:+.0%} {judged({**four, 'k8': k})['hot']:.1f}" for k in (.95, 1.0, 1.04, 1.08, 1.12, 1.16, 1.2)))
    print("Heat while a prompt is read, as GB/s (writing: 30.9): error of the default (ms):",
          ", ".join(f"{h:.0f} {judged({**four, 'hread': float(h)})['default']:.1f}" for h in (0, 5, 10, 15, 20, 25, 30.9)))
    for key, base in (("c1", 163.5), ("c2", 164.8)):
        own = slows_at(key, [a["write_ms"] / a["write_n"] for a in answers(key)], base)
        took = [replay(key, m, work(m, GB, base, .39, 1, 18.4), warm(m)) for m in good]
        model = [slows_at(key, [s * 1e3 / a["write_n"] for (s, _), a in zip(x, answers(key))], base) for x in took]
        print(f"Processor, run {key}: slows down from {own:.0f} s on; a GPU with the same traffic would from", spread(model, 0, 0, 100), "s on")


# ---------------------------------------------------------------- long texts

def setup(name, m, over=None, idea=None):
    """For each of the 20 prompts: passes or rounds per answer, and what one of them costs.

    name: default, or dflash or dflux with +p7, +p10 and +n10. over: other values than the likely ones below. idea: a further change of the
    time per round (ms, at full speed), of its reads (gb) and of the usable tokens (prose, other: +0.1 is 10% more; other may be a dict)."""
    o = dict(p7=16.0, p10=2.4, n10=12.0, flux=1.5, rflash=.335, rp7=.36, watt=25.0, kp7=1.0, base=165.0) | (over or {})
    out = []
    for p in prompts():
        if name == "default":
            units, ms, gb, r, watt, extra = p["tokens"] - 1, o["base"], GB, .39, 18.4, 0.0
        else:
            units, ms, gb = p["rounds"], p["round_ms"], 6.08
            if "dflux" in name:
                units, ms, gb = p["flux_rounds"] * p["tokens"] / p["flux_tokens"], ms - o["flux"], 5.96
            r, watt, extra = o["rflash"], o["watt"], (m["k8"] - 1) * gb
            if "p7" in name:
                ms, r, extra = ms - o["p7"], o["rp7"], extra * o["kp7"]
            if "p10" in name:
                ms, gb = ms - o["p10"], gb - 0.10
            if "n10" in name:
                ms, gb = ms - o["n10"], gb - 0.683
                r *= 1 - 10 / ms  # 10 ms on the processor, almost without reads
        if idea:
            waits = r * ms + .385 * idea.get("gb", 0) / 0.0306  # ms that a slow slot can cost; the RAM reads 30.6 MB per ms
            ms, gb, extra = ms + idea.get("ms", 0), gb + idea.get("gb", 0), extra * (1 + idea.get("gb", 0) / gb)
            r = min(.39, waits / ms)
            more = idea.get("prose" if p["type"] in ("factual", "summary", "creative") else "other", 0.0)
            units /= 1 + (more[p["name"]] if isinstance(more, dict) else more)
        full, chip = (gb + extra) / ms * 1e3, m["c"] * (watt - 17.0)
        out.append((units, dict(ms=ms, r=r, h=full + chip, hs=full * (1 - r) + chip)))
    return out


def headline(name, m, cool=1.0, over=None, idea=None):
    """The planned long run: read all prompts once, write for 5 minutes, then for at least 25 more through the 20 prompts in turn. cool: how
    much better the laptop is cooled than in the fitted runs. Returns tokens per second for each prompt, ms per unit and slow share."""
    jobs, m = setup(name, m, over, idea), dict(m, w=np.array(m["w"]) / cool)
    read = [p["read"]["default" if name == "default" else "helper"] for p in prompts()]
    _, th = simulate([("read", s, None) for s in read], m, warm(m))
    done, took, slow = np.zeros(20), np.zeros(20), 0.0
    for minutes, least in ((5, 0), (25, 20)):
        t, i = 0.0, 0
        done[:], took[:], slow = 0, 0, 0.0
        while t < minutes * 60 or i < least:
            j = i % 20
            ((_, a, _), (_, b, s)), th = simulate([("read", read[j], None), ("write", *jobs[j])], m, th)
            done[j], took[j], slow, t, i = done[j] + 1, took[j] + b, slow + b * s, t + a + b, i + 1
    tokens = np.array([p["tokens"] - 1 for p in prompts()])
    return dict(tps=done * tokens / took, ms=took.sum() * 1e3 / (done * [u for u, _ in jobs]).sum(), slow=slow / took.sum())


def still(name, m, over=None, idea=None):
    """Speedup at the median of the 20 prompts without any slow slot."""
    return np.median([a * x["ms"] / (b * y["ms"]) for (a, x), (b, y) in zip(setup("default", m, over), setup(name, m, over, idea))])


def drawn(rng, pool):
    """One draw: an accepted model, the same with more heat while reading (for the helpers), uncertain values, and slightly other cooling."""
    m, more = pool[rng.integers(len(pool))], rng.uniform(0, 6)
    over = dict(p7=rng.triangular(9, 15, 17), p10=rng.triangular(1.0, 2.4, 3.2), n10=rng.triangular(7, 12, 15), flux=rng.triangular(-6, 1.5, 6),
                rflash=rng.uniform(.32, .36), rp7=rng.uniform(.34, .38), watt=rng.uniform(24, 26.5), kp7=rng.uniform(.8, 1),
                base=rng.uniform(164.3, 166.0))
    return m, dict(m, hread=m["hread"] + more), over, rng.uniform(0.93, 1.07)


TYPES = ("code", "factual", "summary", "creative", "reasoning")
ALL = "+p7+p10+n10"


def draws(n, seed, pool, names):
    """Speedup at the median, ms per round, slow share and speedup by type, for each setup in each draw. Both sides share the values."""
    rng, out = np.random.default_rng(seed), {name: [] for name in ("default", *names)}
    for _ in range(n):
        m, helped, over, cool = drawn(rng, pool)
        d = headline("default", m, cool, over)
        out["default"].append((np.median(d["tps"]), d["ms"], d["slow"]))
        for name in names:
            h = headline(name, helped, cool, over)
            s = h["tps"] / d["tps"]
            by = [np.median([x for x, p in zip(s, prompts()) if p["type"] == t]) for t in TYPES]
            out[name].append((np.median(s), h["ms"], h["slow"], *by))
    return {name: np.array(rows) for name, rows in out.items()}


def rested(m, job, every, rest):
    """Passes or rounds per second if every so many seconds of writing are followed by a rest that counts as writing time."""
    th, t, done, took = warm(m), 0.0, 0.0, 0.0
    while t < 1800:
        n = every * 1e3 / job["ms"]
        out, th = simulate([("write", n, job), ("idle", rest, None)], m, th)
        s = sum(x[1] for x in out)
        t += s
        if t > 600:
            done, took = done + n, took + s
    return done / took


def processor(m):
    """The processor alone in the long run. Its runs slow down later, so the heat weights are divided by one factor, and the state at the start
    is free: the pair with the smallest error in both runs. Returns that error (ms per token), the factor and tokens per second."""
    best = (1e9,)
    for q in np.arange(1.0, 1.22, 0.02):
        for f in (0.4, 0.7, 1.0):
            mm, e = dict(m, w=np.array(m["w"]) / q), []
            for key, base in (("c1", 163.0), ("c2", 165.5)):
                job = dict(ms=base, r=.39, h=GB * 1e3 / base, hs=GB * 1e3 / base * .61)
                e += [(s * 1e3 - a["write_ms"]) / a["write_n"] for (s, _), a in zip(replay(key, mm, job, warm(m) * f), answers(key))][1:]
            best = min(best, (np.sqrt(np.mean(np.square(e))), q, f))
    error, q, f = best
    m, base, read = dict(m, w=np.array(m["w"]) / q), 164.2, [p["read"]["cpu"] for p in prompts()]
    job = dict(ms=base, r=.39, h=GB * 1e3 / base, hs=GB * 1e3 / base * .61)
    _, th = simulate([("read", s, None) for s in read], m, warm(m) * f)
    done, took = np.zeros(20), np.zeros(20)
    for minutes in (5, 25):
        t, i = 0.0, 0
        done[:], took[:] = 0, 0
        while t < minutes * 60 or minutes == 25 and i < 20:
            j = i % 20
            tokens = prompts()[j]["tokens"] - 1 if minutes == 25 else 255
            ((_, a, _), (_, b, _)), th = simulate([("read", read[j], None), ("write", tokens, job)], m, th)
            done[j], took[j], t, i = done[j] + tokens, took[j] + b, t + a + b, i + 1
    return error, q, done / took


def likely(good):
    """The long run with the likely values, for each of the given models."""
    names = ("default", "dflash", "dflux", "dflux" + ALL, "dflash" + ALL)
    plain = {n: [headline(n, m) for m in good] for n in names}
    print("  default:", spread([np.median(x["tps"]) for x in plain["default"]], 2, 0, 100), "tok/s,", spread([x["ms"] for x in plain["default"]], 0, 0, 100), "ms")
    for name in names[1:]:
        s = [np.median(x["tps"] / y["tps"]) for x, y in zip(plain[name], plain["default"])]
        print(f"  {name}: {spread(s, 2, 0, 100)}x, {spread([x['ms'] for x in plain[name]], 0, 0, 100)} ms per round")


def outlook():
    good = accepted()
    names = ("dflash", "dflux", "dflash+p7", "dflux+p7", "dflux+n10", "dflux+p7+p10", "dflux+p7+n10", "dflux+p10+n10", "dflux" + ALL, "dflash" + ALL)
    r = draws(60, 1, good, names)
    d = r["default"]
    print("Speedup at the median of the 20 prompts, from 60 draws: middle and 5-95%, ms per round, slow share, chance of 3.00x, by type")
    print(f"  default: {spread(d[:, 0])} tok/s, {spread(d[:, 1], 0)} ms per token, slow {spread(d[:, 2])}")
    for name in names:
        x = r[name]
        print(f"  {name}: {spread(x[:, 0])}x, {spread(x[:, 1], 0)} ms, slow {spread(x[:, 2])}, {(x[:, 0] >= 3).mean():.0%} |",
              " ".join(f"{t} {v:.1f}" for t, v in zip(TYPES, np.median(x[:, 3:], axis=0))))
    for text, a, b in (("DFlux over DFlash", "dflux", "dflash"), ("P7 alone, DFlash", "dflash+p7", "dflash"), ("P7 alone, DFlux", "dflux+p7", "dflux"),
                       ("P7 beside P10 and N10", "dflux" + ALL, "dflux+p10+n10"), ("N10 alone", "dflux+n10", "dflux"),
                       ("N10 beside P7 and P10", "dflux" + ALL, "dflux+p7+p10"), ("P10 beside P7 and N10", "dflux" + ALL, "dflux+p7+n10"),
                       ("all three", "dflux" + ALL, "dflux")):
        print(f"  {text}: {spread(r[a][:, 0] / r[b][:, 0])}x")
    print("The accepted models with the likely values, without other uncertainties: middle, lowest and highest")
    likely(good)
    for text, pool in (("Only heat from traffic", [m for m in good if m["c"] == 0]), ("Heat from the chip, too", [m for m in good if m["c"] > 0])):
        some = ("dflash", "dflux", "dflux" + ALL)
        r = draws(50, 3, pool, some)
        print(f"{text} ({len(pool)} models):", "; ".join(f"{n} {spread(r[n][:, 0])}x" for n in some))
    cool = {n: np.median(headline(n, good[0], 1.6)["tps"] / headline("default", good[0], 1.6)["tps"]) for n in ("dflash", "dflux", "dflux" + ALL)}
    print(f"With cooling that removes all slow slots: default {np.median(headline('default', good[0], 1.6)['tps']):.2f} tok/s;",
          "; ".join(f"{n} {x:.2f}x" for n, x in cool.items()))
    cpu = [(*processor(m), headline("default", m)["tps"]) for m in good[::2]]
    print("Processor alone:", spread([np.median(x[2]) for x in cpu], 2, 0, 100), "tok/s,",
          spread([np.median(x[2] / x[3]) for x in cpu], 2, 0, 100), "x the default; error in its two runs", spread([x[0] for x in cpu], 1, 0, 100), "ms")
    print("Rests inside long answers that count as writing time, change of the speed at the middle of the models:")
    for name in ("default", "dflash", "dflux" + ALL):
        for every in (5, 20):
            v = []
            for rest in (0.5, 1, 2, 4):
                jobs = [(m, setup(name, m)[0][1]) for m in good[::6]]
                v.append(f"{rest} s {np.median([rested(m, job, every, rest) / rested(m, job, every, 0) - 1 for m, job in jobs]):+.1%}")
            print(f"  {name}, after every {every} s:", ", ".join(v))
    v = []
    for m in good[::2]:  # answers of 2,050 tokens and 4.2 usable tokens per round, as predicted in E048
        out = []
        for tokens, job in ((2050, work(m, GB, 165.0, .39, 1, 18.4)), (2050 / 4.2, work(m, 6.08, 238.5, .335, m["k8"], 25.0))):
            th, t, units, took = warm(m), 0.0, 0.0, 0.0
            while t <= 3600:
                o, th = simulate([("read", 2.0, None), ("write", tokens, job)], m, th)
                t += o[0][1] + o[1][1]
                if t > 300:
                    units, took = units + tokens, took + o[1][1]
            out.append(took * 1e3 / units)
        v.append((*out, 4.2 * out[0] / out[1]))
    v = np.array(v)
    print(f"Thinking on, first hour: default {spread(v[:, 0], 0)} ms per token, DFlash {spread(v[:, 1], 0)} ms per round, {spread(v[:, 2])}x")


# ---------------------------------------------------------------- the open ideas

E032 = {"code": .28, "reasoning": .29, "code-2": .23, "code-3": .16, "code-4": .17, "reasoning-2": -.05, "reasoning-3": .17, "reasoning-4": -.02}
FASTER = {"N16": dict(ms=(-6.5, -5, -3)), "N20": dict(ms=(-2.0, -1.75, -1.5), gb=-0.03),
          "N19": dict(ms=(-4.7, -3.7, -2.7), gb=-0.169, prose=(-.005, -.003, 0), other=(-.005, -.003, 0))}
IDEAS = [  # name, compared with, and changes per round: a number, or (lowest, likely, highest). Sources: IDEAS.md and LEDGER.md in experiments
    ("rule of thumb: 5 ms less computing", ("dflux", "dflux" + ALL), dict(ms=-5.0)),
    ("rule of thumb: 100 MB less to read", ("dflux", "dflux" + ALL), dict(ms=-3.3, gb=-0.1)),
    ("P9: 11 guesses instead of 7", ("dflash", "dflash" + ALL), dict(ms=(24, 30, 60), prose=(0, .01, .02), other=E032)),
    ("N4: branches", ("dflux", "dflux+p7+p10", "dflux" + ALL), dict(ms=5.0, prose=(.08, .112, .153), other=(0, .01, .02))),
    ("N1: 2-bit word table, no helper", ("default",), dict(ms=-6.5, gb=-0.5)),
    ("N1: 2-bit word table instead of N10", ("dflux+p7+p10",), dict(ms=(-6, -4, -2), gb=-0.5)),
    ("N16: faster sifting", ("dflux" + ALL,), FASTER["N16"]),
    ("N19: one small word table for both", ("dflux" + ALL,), FASTER["N19"]),
    ("N20: hand over only 512 scores", ("dflux" + ALL,), FASTER["N20"]),
    ("E029: helper with 44,947 words", ("dflash", "dflash" + ALL), dict(ms=(-4, -2, 0), gb=-0.123, prose=(-.021, -.015, -.008), other=(-.08, -.04, 0))),
    ("E029: helper layers in 3 bits", ("dflash", "dflash" + ALL), dict(ms=(-5, -2, 0), gb=-0.16, prose=(-.06, -.04, -.021))),
]


def ideas():
    rng, good, found, bases = np.random.default_rng(7), accepted(), {}, {}

    def pick(change):
        return {k: rng.triangular(*v) if isinstance(v, tuple) else v for k, v in change.items()}

    for _ in range(40):
        m, helped, over, cool = drawn(rng, good)
        picked = [(name, on, pick(change)) for name, on, change in IDEAS]
        three = [c for name, _, c in picked if name[:3] in FASTER]
        picked.append(("N16, N19 and N20 together", ("dflux" + ALL,), {k: sum(c.get(k, 0) for c in three) for k in ("ms", "gb", "prose", "other")}))
        d, now = headline("default", m, cool, over)["tps"], {}
        for name, on, change in picked:
            for base in on:
                mm = m if base == "default" else helped
                if base not in now:
                    now[base] = np.median(headline(base, mm, cool, over)["tps"] / d), still(base, mm, over)
                    bases.setdefault(base, []).append(now[base])
                x = np.median(headline(base, mm, cool, over, change)["tps"] / d), still(base, mm, over, change)
                found.setdefault((name, base), []).append((x[0] / now[base][0] - 1, x[1] / now[base][1] - 1, x[0]))
    print("Change of the speedup at the median of the 20 prompts, 40 draws (middle, 5-95%), in % | long texts | cool laptop | chance of 3.00x in long texts")
    for (name, base), v in found.items():
        long, short, x = np.array(v).T
        print(f"  {name}, on {base}: {spread(long * 100, 1)} | {spread(short * 100, 1)} | {(x >= 3).mean():.0%}")
    print("Without any idea: long texts, cool laptop, chance of 3.00x, and what is missing at the median for a chance of 80%")
    for base, v in bases.items():
        if base != "default":
            long, short = np.array(v).T
            print(f"  {base}: {spread(long)}x, {spread(short)}x, {(long >= 3).mean():.0%}, {3 / np.percentile(long, 20) - 1:+.1%}")


# ---------------------------------------------------------------- the test

def test(good=None):
    good = good or accepted()
    for text, key in (("cool, as in the official session", None), ("warm, as in the hot series", "e")):
        first, third = [], []
        for m in good:
            th, t, a, b = m["start"][key] if key else warm(m), 0.0, None, None
            while t < 420:
                out, th = simulate([("write", 5000 / 166.8, work(m, GB, 166.8, .39, 1, 18.4))], m, th)
                t += out[0][1]
                a, b = a or (t if out[0][2] > 0 else None), b or (t if out[0][2] >= .3 else None)
            first.append(a or 999), third.append(b or 999)
        print(f"Start {text}: first slow slots after {spread(first, 0, 0, 100)} s, 30% slow after {spread(third, 0, 0, 100)} s")

    def after(m, what, rest):
        """Laptop hot from 15 minutes of writing, then a rest: seconds until 30% of the slots are slow again."""
        job, t = work(m, GB, 166.8, .39, 1, 18.4), 0.0
        _, th = simulate([("write", 4500, job), (what, rest, None)], m, m["start"]["d1"])
        while t < 200:
            out, th = simulate([("write", 1000 / 166.8, job)], m, th)
            t += out[0][1]
            if out[0][2] >= .3:
                break
        return t

    print("Full speed after a rest:", "; ".join(f"{r} s: {spread([after(m, 'idle', r) for m in good], 0, 0, 100)} s" for r in (.5, 1, 2, 4, 7, 10, 20, 60)))
    print("  after reading a prompt for 4 s:", spread([after(m, "read", 4) for m in good], 0, 0, 100), "s")
    pays = {r: [rested(m, work(m, GB, 166.8, .39, 1, 18.4), 20, r) / rested(m, work(m, GB, 166.8, .39, 1, 18.4), 20, 0) - 1 for m in good[::3]] for r in (.5, 1, 2, 4)}
    print("  speed with a rest after every 20 s:", "; ".join(f"{r} s: {spread(np.array(v) * 100, 1, 0, 100)}%" for r, v in pays.items()))
    states = [simulate([("write", 1200, work(m, GB, 166.8, .39, 1, 18.4))], m, m["start"]["e"])[1] for m in good]  # 4 minutes of writing
    for tokens, wait in ((1, 0), (1, 27), (1, 47), (1, 72), (8, 0)):
        ms, v = BASE[tokens] + wait, []
        for m, th in zip(good, states):
            job = work(m, GB, ms, DEPTH[tokens] * BASE[tokens] / ms, m["k8"] if tokens == 8 else 1, WATT[tokens] + 1)
            v.append(simulate([("write", 20e3 / ms, job), ("write", 50e3 / ms, job)], m, th)[0][1][2])
        print(f"Passes of {tokens} tokens with waits of {wait} ms: slow {spread(np.array(v) * 100, 0, 0, 100)}% of the time")
    speed, slow = [], []
    for m, th in zip(good, states):
        turn = [("write", 195, work(m, 1.0, 1e3 / 33.5, .385, 1, 25.8)), ("write", 40, work(m, GB, 166.8, .39, 1, 18.4))]
        out = np.array([x[1:] for x in simulate(turn * 6, m, th)[0][::2]])
        speed.append(6 * 195 / out[:, 0].sum()), slow.append(np.average(out[:, 1], weights=out[:, 0]) * 100)
    print(f"Processor reading in turns of 8 s: {spread(speed, 1, 0, 100)} GB/s instead of 33.5, slow {spread(slow, 0, 0, 100)}% of the time")


def correction():
    """Real writing moves fewer bytes per pass than llama-bench did in the hot series, so there the RAM should get as hot a little later."""
    for text, extra in (("As in models", 0.0), (f"With {EXTRA:.1%} more bytes in every pass of the hot series", EXTRA)):
        good = accepted(extra)
        print(f"{text}: {len(good)} of {len(family(extra))} variants accepted")
        if not good:
            good = sorted(family(extra), key=lambda m: m["hot"] ** 2 + m["default"] ** 2)[:10]
            print("  so from here on the ten with the smallest errors")
        print("  errors: hot series", spread([m["hot"] for m in good], 1, 0, 100), "ms; default", spread([m["default"] for m in good], 1, 0, 100),
              "ms, calculated minus measured", spread([m["bias"] for m in good], 1, 0, 100))
        print("  steady limit:", spread([1 / m["w"].sum() for m in good], 1, 0, 100), "GB/s")
        likely(good)
        test(good)


PARTS = dict(passes=passes, clock=clock, runs=runs, nights=nights, remedy=remedy, long=long, level=level, models=models, outlook=outlook,
             ideas=ideas, test=test, correction=correction)


def main(names):
    further = [name for name in names if name not in PARTS]
    if any(not (RESULTS / "raw" / f"{name}.engine.log").is_file() for name in further) or bool(further) != ("level" in names) and "nights" not in names:
        print(__doc__)
        return 2
    names = [name for name in names if name in PARTS]
    MORE.extend(further)
    if os.name == "nt":  # below normal priority
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000)
    failed = 0
    for name in names or [name for name in PARTS if name != "level"]:
        begin = time.time()
        print(f"\n=== {name} ===", flush=True)
        try:
            PARTS[name]()
        except Exception:
            traceback.print_exc()
            failed += 1
        print(f"({time.time() - begin:.0f} s)", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
