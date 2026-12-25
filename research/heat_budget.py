r"""Does the RAM have a heat budget? Compares five simple models with the long runs of E047, and predicts E108, E109 and E110 with them.

    python -B research\heat_budget.py check      made-up runs in which the right model is known. Has to pass first. Under half a minute
    python -B research\heat_budget.py            the real runs. Prints the result and saves it as results\heat\budget.md. Under a minute
    python -B research\heat_budget.py minutes    the real runs minute by minute, only on the screen

It starts no engine and only reads finished files, but never run it beside a timed run. GB/s means read and written together, by all programs, while
tokens are written. A unit is a token, or a round with a helper. One RAM stick.

The models say how much traffic the RAM allows while it is the limit:
  0  one level for every setup: 1 number, for comparison
  A  as B, but never below 20.9 GB/s: 3 numbers. A floor alone says nothing about server-default, which stays above it
  B  a - b x the watts of the chip, smoothed with one time constant: 3 numbers
  C  a - b x TZS1, the sensor on the board: 2 numbers
  D  as B, minus c x the RAM's own traffic, smoothed over 45 s as in stops.md: 4 numbers

These rules were fixed on 25 December 2026, about 09:00 (UTC-5), before any of the models had met a minute of these runs. But the idea behind B came
from the averages of four of them, so a good fit describes this night and proves nothing:
- A minute counts while the RAM is the limit: at least 30 s of writing, at least 10% of the readings at most 22.3 GB/s, and a unit takes at least 5%
  longer than at full speed (FULL below). With server-cpu, it has to take at least 10% longer than a slower clock could explain. That is at most the
  time in its first three minutes x their clock / the clock now.
- Every run is predicted from the other ones, because the minutes of one run are not independent. A model sees the watts or the TZS1 of that run, but
  not its traffic in the minutes that count. The error of a run is the root mean square over these minutes, and every run weighs the same.
- The best model is the one with the smallest error over all runs. If one with fewer numbers is at most 0.2 GB/s worse, that one is taken.
"""
import datetime as dt
import itertools
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # one core is enough

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NIGHT, OUT, NAN = ROOT / "results" / "e047-e048", ROOT / "results" / "heat", float("nan")
LOW, HIGH, FLOOR = 19.5, 22.3, 20.9  # GB/s: slow readings lie between the first two, as in ram_rules.py, and around the third
FULL = {"server-default": 165.0, "server-igpu-dflash": 236.8, "server-igpu-dflux": 235.3}  # ms per unit at full speed, from stops_model.py, setup()
GPU_MHZ, REST_W = 1950, 5.0  # the usual clock of the graphics unit, and the power of the chip between the runs, which nobody logged
OWN_S, MARGIN = 45, 0.2  # s, the smoothing in model D, and GB/s, the margin in the last rule
TAUS = np.geomspace(10, 1280, 29)  # s, the time constants that are tried
OWN = np.array([0, 0.25, 0.5, 1, 2, 4, 8])  # the values of c that are tried. 0 is model B
EDGES = np.arange(5, 60.1, 0.25)  # W, where the line of model A may reach the floor
KINDS = {"0": "one level for every setup", "A": "a straight line in watts that never falls below 20.9 GB/s", "B": "a straight line in watts",
         "C": "a straight line in TZS1", "D": "a straight line in watts, minus a part for the RAM's own traffic"}
NUMBERS = {"0": 1, "A": 3, "B": 3, "C": 2, "D": 4}
SENSORS = {"chip": ("package_w",), "gpu": ("gpu_w",), "cores": ("cores_w",), "gpu_mhz": ("gpu_mhz",), "mhz": ("loaded_mhz",), "p_mhz": ("clock_mhz", "P"),
           "e_mhz": ("clock_mhz", "E"), "p_busy": ("busy_pct", "P"), "e_busy": ("busy_pct", "E"), "tzs0": ("thermal_c", "TZS0"),
           "tzs1": ("thermal_c", "TZS1")}  # mhz: the average of all cores, weighted by how busy they are
# The phases of E110 and the blocks of E109 as first planned: with the change (1) or without it. Because of the result, both tests got longer ones on
# 25 December 2026. What these show stands in heat_test.py (FOLLOWS) and in engines\patches\many_tokens.py (SHOWS)
HOST, HOT = (0, 1, 0, 1, 0, 1, 0, 1, 0), (1, 0, 0, 1, 0, 1, 0)
LONG, LONG_MIN = (1, 0, 1, 0), 7.9  # a longer version of E109, and the minutes of its blocks (1,800 passes)
MORE = "8 more tokens per pass"
CHANGES = {  # of a round with DFlux: ms at full speed, GB, J of the whole chip at full speed, more usable tokens, and the sources
    "P7": (-17.7, 0.0, -0.6, 0.0, "E036, E084; J: the pass alone, round-anatomy.md"),
    "P10": (-3.7, -0.10, -0.05, 0.0, "E037, round-anatomy.md; J: unclear, -3.5 to +1.5%"),
    # J of N10: 23.7 ms less at 24 W for the graphics unit, 10.5 ms more at 28 W for the processor
    "N10": (-13.0, -0.683, -0.3, 0.0, "word-table.md; J: calculated"),
    MORE: (33.0, 0.0, 1.3, 0.213, "ms: predicted in E104; J: E036; usable tokens: E103, before any cost")}


# ---------------------------------------------------------------- the runs

def mean(values):
    values = np.asarray(values, float)
    values = values[np.isfinite(values)]
    return float(values.mean()) if len(values) else NAN


def rms(values):
    return math.sqrt(np.mean(np.square(values)))


def typical(x):
    """The middle of the narrowest range that holds half of the readings. An average lies between two levels, this usually does not."""
    x, half = np.sort(x), len(x) // 2
    if half < 1:
        return NAN
    i = np.argmin(x[half:] - x[:len(x) - half])
    return (x[i] + x[i + half]) / 2


def number(sample, path):
    for key in path:
        sample = (sample or {}).get(key)
    return NAN if sample is None else sample


def inside(t, answers):
    """Which of these times lie within an answer?"""
    i = np.searchsorted(answers[:, 0], t, "right") - 1
    return (i >= 0) & (t <= answers[i, 1])


def real():
    """The finished long runs: names, records, and time and GB/s of the RAM log. If a run was repeated, its last try counts."""
    runs = json.loads((NIGHT / "state.json").read_text(encoding="utf-8"))["blocks"]["headline"]["runs"]
    ids = sorted({r["step"]: r["run_id"] for r in runs if r["status"] == "ok" and r["run_id"]}.values())
    records = [json.loads((ROOT / "results" / "raw" / f"{i}.json").read_text(encoding="utf-8")) for i in ids]
    time, read, written = np.loadtxt(NIGHT / "ram-1.csv.gz", delimiter=",", skiprows=1, usecols=(0, 2, 3), unpack=True)
    return [i[17:].split("_")[0] for i in ids], records, time, read + written


def parse(name, record, time, gbs):
    """One run: its answers (begin, end, units), the power of the chip from start to end, its speed with each prompt, and the RAM log and all
    sensors while tokens are written."""
    reps = record["repetitions"]
    began = [dt.datetime.fromisoformat(r["started_utc"]).timestamp() for r in reps]
    zero = np.median([t - r["t_start_s"] for t, r in zip(began, reps)])
    long = [(t, r) for t, r in zip(began, reps) if r["gen_ms"] > 1000]  # the first requests of a run write only one token
    # The first token of an answer comes from reading the prompt. Of the others, every round of a helper brings one more than its accepted guesses
    answers = np.array([(t + (r["wall_ms"] - r["gen_ms"]) / 1e3, t + r["wall_ms"] / 1e3, r["gen_tokens"] - 1 - (r["draft_accepted"] or 0))
                        for t, r in long])
    sensors = np.array([[x["t_s"] + zero, *(number(x, path) for path in SENSORS.values())] for x in record["samples"]], float)
    writing, done = inside(time, answers), {}
    for _, r in long:
        if r["phase"] == "measured":
            tokens, ms = done.get(r["prompt"], (0, 0))
            done[r["prompt"]] = tokens + r["gen_tokens"] - 1, ms + r["gen_ms"]
    run = {"name": name, "answers": answers, "chip": sensors[np.isfinite(sensors[:, 1]), :2],
           "speeds": {prompt: 1e3 * tokens / ms for prompt, (tokens, ms) in done.items()},
           "log": (time[writing], gbs[writing]), "sensors": sensors[inside(sensors[:, 0], answers)]}
    run["minutes"] = [window(run, t, t + 60) | {"minute": i} for i, t in enumerate(np.arange(answers[0, 0], answers[-1, 1], 60))]
    return run


def window(run, begin, end):
    """Averages between two times, only while tokens are written."""
    (time, gbs), answers, sensors = run["log"], run["answers"], run["sensors"]
    x, s = gbs[(time > begin) & (time <= end)], sensors[(sensors[:, 0] > begin) & (sensors[:, 0] <= end)]
    spent = np.clip(np.minimum(answers[:, 1], end) - np.maximum(answers[:, 0], begin), 0, None)
    units = (answers[:, 2] * spent / (answers[:, 1] - answers[:, 0])).sum()
    r = dict(zip(SENSORS, map(mean, s.T[1:])), seconds=spent.sum(), gbs=mean(x), typical=typical(x), lower=100 * mean(x < LOW),
             slow=100 * mean((x >= LOW) & (x <= HIGH)), faster=100 * mean(x > HIGH), ms=1e3 * spent.sum() / units if units else NAN)
    return r | {"gb": r["gbs"] * r["ms"] / 1e3, "joule": r["chip"] * r["ms"] / 1e3}


def mark(run, strict):
    """Decides which minutes count, by the first rule at the top. Without strict, the clock of server-cpu does not matter."""
    first, cpu = [r for r in run["minutes"] if r["seconds"] >= 30][:3], run["name"] == "server-cpu"
    ms, mhz = (mean([r[k] for r in first]) for k in ("ms", "mhz"))
    run["full"], clock, key = (ms, mhz, "mhz") if cpu else (FULL.get(run["name"], ms), GPU_MHZ, "gpu_mhz")
    for r in run["minutes"]:
        r["alone"] = run["full"] * clock / max(r[key], 1)  # ms per unit, if only the clock had changed
        least = 1.05 * run["full"] if cpu and not strict else (1.10 if cpu else 1.05) * r["alone"]
        r["counts"] = bool(r["seconds"] >= 30 and r["slow"] + r["lower"] >= 10 and r["ms"] >= least)


def build(names, records, time, gbs, strict=True):
    """A whole night: its runs, the minutes that count, and what the models need to know about them."""
    runs = [parse(*x, time, gbs) for x in zip(names, records)]
    zero = math.floor(runs[0]["chip"][0, 0])
    n = math.ceil(runs[-1]["answers"][-1, 1]) - zero
    at, second = np.arange(n) + zero + 0.5, np.floor(time - zero).astype(int)
    here = (second >= 0) & (second < n)
    count = np.bincount(second[here], minlength=n)
    known = np.flatnonzero(count)
    traffic = np.interp(np.arange(n), known, np.bincount(second[here], gbs[here], n)[known] / count[known])
    watts, label, rows = np.full(n, REST_W), np.full(n, -1), []
    for i, run in enumerate(runs):
        run["title"] = names[i] + (f" ({names[:i + 1].count(names[i])})" if names.count(names[i]) > 1 else "")
        t, chip = run["chip"].T
        within = (at >= t[0]) & (at <= t[-1])
        watts[within] = np.interp(at[within], t, chip)
        mark(run, strict)
        writing, minute = inside(at, run["answers"]), np.floor((at - run["answers"][0, 0]) / 60)
        for r in run["minutes"]:
            if r["counts"]:
                label[writing & (minute == r["minute"])] = len(rows)
                rows.append((i, r["gbs"], r["tzs1"]))
    of, y, board = np.array(rows, float).reshape(-1, 3).T
    return {"runs": runs, "of": of.astype(int), "y": y, "board": board, **features(watts, traffic, label, len(rows))}


# ---------------------------------------------------------------- the models

def features(watts, traffic, label, count):
    """In the seconds that count, a model allows a - b x heat - c x own traffic. In all others, the traffic is the measured one. Every step of this is
    linear, so the average of a minute is always a x one - b x x + rest. These three, for every c and every time constant, are calculated here."""
    lag, k, c = 1 - np.exp(-1 / TAUS), 1 - math.exp(-1 / OWN_S), OWN[:, None]
    one, x, rest = (np.zeros((len(OWN), wide, count)) for wide in (1, len(TAUS), 1))
    s, h_one, h_x, h_rest = np.full(len(TAUS), REST_W), *(np.zeros((len(OWN), wide)) for wide in (1, len(TAUS), 1))
    for i, j in enumerate(label.tolist()):
        s += lag * (watts[i] - s)
        if j < 0:
            g_one, g_x, g_rest = 0.0, 0.0, traffic[i]
        else:
            g_one, g_x, g_rest = 1 - c * h_one, s - c * h_x, -c * h_rest
            one[..., j] += g_one
            x[..., j] += g_x
            rest[..., j] += g_rest
        h_one += k * (g_one - h_one)
        h_x += k * (g_x - h_x)
        h_rest += k * (g_rest - h_rest)
    n = np.bincount(label[label >= 0], minlength=count)
    return {"one": one / n, "x": x / n, "rest": rest / n}


def line(p, q, z, u):
    """The a and the b >= 0 that bring a x p - b x q closest to z, and the squared error that is left. The last axis holds the minutes, and u their
    weights."""
    pp, pq, qq, pz, qz = ((u * v).sum(-1) for v in (p * p, p * q, q * q, p * z, q * z))
    b = np.maximum(0, (pq * pz - pp * qz) / np.maximum(pp * qq - pq * pq, 1e-9))
    a = (pz + b * pq) / pp
    return a, b, (u * (a[..., None] * p - b[..., None] * q - z) ** 2).sum(-1)


def floored(x, y, u):
    """Model A for one time constant, written as FLOOR + b x (edge - x), as long as x is below the edge. Returns the squared error, a and b."""
    z = np.maximum(0, EDGES[:, None] - x)
    top, bottom = (z * (y - FLOOR)) @ u, (z * z) @ u
    b = np.maximum(0, top / np.maximum(bottom, 1e-9))
    e = ((y - FLOOR) ** 2) @ u - 2 * b * top + b * b * bottom
    i = e.argmin()
    return e[i], FLOOR + b[i] * EDGES[i], b[i]


def fit(night, kind, without=()):
    """The numbers of a model, from all runs except for these. Every run weighs the same."""
    y, of, x = night["y"], night["of"], night["x"]
    u = np.where(np.isin(of, list(without)), 0, 1 / np.bincount(of)[of])
    m = {"kind": kind, "b": 0.0, "c": 0.0, "tau": TAUS[0], "floor": 1.0}  # nothing stops completely
    if kind == "A":
        _, a, b, tau = min((*floored(row, y, u), tau) for row, tau in zip(x[0], TAUS))
        return m | {"a": a, "b": b, "tau": tau, "floor": FLOOR}
    if kind in "0C":
        a, b, _ = line(np.ones((1, len(y))), (night["board"] if kind == "C" else 0 * y)[None], y, u)
        return m | {"a": a[0], "b": b[0]}
    some = slice(0, 1) if kind == "B" else slice(1, None)
    a, b, e = line(night["one"][some], x[some], y - night["rest"][some], u)
    i, j = np.unravel_index(e.argmin(), e.shape)
    return m | {"a": a[i, j], "b": b[i, j], "c": OWN[some][i], "tau": TAUS[j]}


def predict(night, m):
    """GB/s in every minute that counts, as a model says."""
    if m["kind"] == "C":
        return m["a"] - m["b"] * night["board"]
    i, j = np.flatnonzero(OWN == m["c"])[0], np.flatnonzero(TAUS == m["tau"])[0]
    return np.maximum(m["floor"], m["a"] * night["one"][i, 0] - m["b"] * night["x"][i, j] + night["rest"][i, 0])


def judge(night, skip=()):
    """Every model predicts every run from the other ones. Runs in skip are left out completely. Returns the results and the best model."""
    of, result = night["of"], {}
    runs = [r for r in sorted(set(of.tolist())) if r not in skip]
    default = [r for r in runs if night["runs"][r]["name"] == "server-default"]

    def errors(m, r):
        e = (predict(night, m) - night["y"])[of == r]
        return rms(e), e.mean()

    for kind in KINDS:
        fits = {r: fit(night, kind, [*skip, r]) for r in runs}
        found = {r: errors(m, r) for r, m in fits.items()}
        both = fit(night, kind, [*skip, *default]) if 0 < len(default) < len(runs) else None
        result[kind] = {"all": fit(night, kind, skip), "fits": list(fits.values()), "errors": found, "error": rms([e for e, _ in found.values()]),
                        "default": rms([errors(both, r)[0] for r in default]) if both else NAN}
    least = min(x["error"] for x in result.values())
    return result, min((k for k in KINDS if result[k]["error"] <= least + MARGIN), key=lambda k: (NUMBERS[k], result[k]["error"]))


def variants(night, loose):
    """Which model is the best if something is changed?"""
    out = {f"Without `{night['runs'][r]['title']}`": judge(night, [r])[1] for r in sorted(set(night["of"].tolist()))}
    return out | {"If the clock of `server-cpu` did not matter for its minutes": judge(loose)[1]}


def as_watts(night, m):
    """Model C as a line in watts, through what TZS1 did in these runs. The other models already are one."""
    if m["kind"] != "C":
        return m
    x = night["x"][0]
    a, b, e = line(np.ones_like(x), x, -night["board"], 1 / np.bincount(night["of"])[night["of"]])
    j = e.argmin()
    return m | {"a": m["a"] + m["b"] * a[j], "b": m["b"] * b[j], "tau": TAUS[j]}


# ---------------------------------------------------------------- predictions

def work(runs):
    """What a unit needs, as the average of these runs at their end: GB, ms now and at full speed, and the chip's power in two parts. wait: W that
    are always there, found from how the power changed with the speed. joule: J that every unit adds."""
    found = []
    for run in runs:
        rows = [r for r in run["minutes"] if r["seconds"] >= 30 and math.isfinite(r["chip"] + r["ms"])]
        end = ([r for r in rows if r["counts"]] or rows)[-10:]
        gb, ms, chip = (mean([r[k] for r in end]) for k in ("gb", "ms", "chip"))
        speed, power = np.array([[1e3 / r["ms"], r["chip"]] for r in rows]).T
        wait = line(np.ones((1, len(rows))), -speed[None], power, np.ones(len(rows)))[0][0]
        wait = min(max(wait, 0.0), chip)
        found.append({"gb": gb, "ms": ms, "full": run["full"], "chip": chip, "wait": wait, "joule": (chip - wait) * ms / 1e3})
    return {k: mean([x[k] for x in found]) for k in found[0]}


def steady(m, job, watts=0.0, joules=0.0):
    """GB/s, and watts of the chip, after a long time with this work. watts and joules: what is added, all the time or per unit."""
    each = (job["joule"] + joules) / job["gb"]
    g = (m["a"] - m["b"] * (job["wait"] + watts)) / (1 + m["c"] + m["b"] * each)
    g = min(max(g, m["floor"]), 1e3 * job["gb"] / job["full"])
    return g, job["wait"] + watts + each * g


def play(m, job, plan):
    """GB/s second by second, on a laptop that has done this work for a long time. plan: seconds, more watts, more J per unit."""
    heat, s = map(float, steady(m, job))
    a, b, c, floor = (float(m[k]) for k in ("a", "b", "c", "floor"))
    lag, own, fastest, out = 1 - math.exp(-1 / m["tau"]), 1 - math.exp(-1 / OWN_S), 1e3 * job["gb"] / job["full"], []
    for seconds, watts, joules in plan:
        base, each = job["wait"] + watts, (job["joule"] + joules) / job["gb"]
        for _ in range(int(seconds)):
            g = min(max(a - b * s - c * heat, floor), fastest)
            s += lag * (base + each * g - s)
            heat += own * (g - heat)
            out.append(g)
    return np.array(out)


def chip_test(m, job):
    """E108 as planned. GB/s in the last 3 minutes with 6 and with 12 W more, and by how many percent that is below the phases beside it."""
    plan = [(360, 0, 0), (600, 6, 0), (480, 0, 0), (600, 12, 0), (480, 0, 0)]
    g = play(m, job, plan)
    last = [g[end - 180:end].mean() for end in itertools.accumulate(seconds for seconds, *_ in plan)]
    return last[1], last[3], *(100 * (1 - last[i] / ((last[i - 1] + last[i + 1]) / 2)) for i in (1, 3))


def two_thirds(m, job, watts=6):
    """After how many seconds do 6 W more show two thirds of their effect?"""
    full = steady(m, job)[0] - steady(m, job, watts)[0]
    if full < 0.02:
        return NAN
    g = play(m, job, [(6 * m["tau"] + 600, watts, 0)])
    return float(np.argmax(g[0] - g >= full * 2 / 3))


def seen(m, job, order, minutes, last_s, **more):
    """The share of the full effect of a change that a test in phases shows: the end of each phase with it, against the ends of both phases beside
    it. more: the change, as watts or joules for steady()."""
    full, n = steady(m, job, **more)[0] - steady(m, job)[0], round(60 * minutes)
    if abs(full) < 0.02:
        return NAN
    g = play(m, job, [(n, on * more.get("watts", 0), on * more.get("joules", 0)) for on in order])
    ends = [g[(i + 1) * n - last_s:(i + 1) * n].mean() for i in range(len(order))]
    found = [ends[i] - (ends[i - 1] + ends[i + 1]) / 2 for i in range(1, len(order) - 1) if order[i - 1:i + 2] == (0, 1, 0)]
    return np.mean(found) / full


def needed(m, job, order, last_s, **more):
    """How many minutes a phase needs until such a test shows 80%."""
    lengths = (5, 6, 8, 10, 12, 15, 20, 30)
    return next((f"{x} minutes" for x in lengths if seen(m, job, order, x, last_s, **more) >= 0.8), "more than 30 minutes")


def changed(m, job, ms, gb, joules):
    """The new time of a unit as a share of the old one. A change that saves time at full speed also saves the power that is always there, for that
    time. So only the rest of its joules counts as less work."""
    new = job | {"gb": job["gb"] + gb, "full": job["full"] + ms, "joule": job["joule"] + joules - ms / 1e3 * job["wait"]}
    return (new["gb"] / steady(m, new)[0]) / (job["gb"] / steady(m, job)[0])


def together(names):
    """Several changes at once: their sums."""
    return *(sum(CHANGES[name][i] for name in names) for i in range(4)), "the sums"


# ---------------------------------------------------------------- the report

HEAD = ("GB/s", "Readings below 19.5, slow, above 22.3", "Typical reading", "Chip, graphics unit, cores", "Graphics clock",
        "Clock of the busy, fast and efficient cores", "TZS0, TZS1", "ms per unit", "GB per unit", "J per unit")


def cells(r):
    return (f"{r['gbs']:.1f}", f"{r['lower']:.0f}, {r['slow']:.0f}, {r['faster']:.0f}%", f"{r['typical']:.1f}",
            f"{r['chip']:.1f}, {r['gpu']:.1f}, {r['cores']:.1f} W", f"{r['gpu_mhz']:.0f} MHz",
            f"{r['mhz']:.0f}, {r['p_mhz']:.0f}, {r['e_mhz']:.0f} MHz", f"{r['tzs0']:.0f}, {r['tzs1']:.0f} °C", f"{r['ms']:.0f}", f"{r['gb']:.2f}",
            f"{r['joule']:.1f}")


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(row) + " |" for row in rows), ""]


def by_minute(night):
    for run in night["runs"]:
        print(f"\n{run['title']}, {run['full']:.0f} ms per unit at full speed")
        print("\n".join(table(("Minute", *HEAD, "ms by the clock alone", "Counts"), [
            (str(r["minute"] + 1), *cells(r), f"{r['alone']:.0f}", "yes" if r["counts"] else "") for r in run["minutes"]])))


def formula(m):
    if m["kind"] == "0":
        return f"{m['a']:.1f}"
    if m["kind"] == "C":
        return f"{m['a']:.1f} - {m['b']:.2f} x TZS1"
    end = {"A": ", at least 20.9", "B": "", "D": f" - {m['c']:.2f} x own GB/s"}[m["kind"]]
    return f"{m['a']:.1f} - {m['b']:.2f} x W over {m['tau']:.0f} s{end}"


def ranges(fits):
    """How far the numbers of a model move if one run is missing."""
    (a0, a1), (b0, b1), (t0, t1) = ((min(m[k] for m in fits), max(m[k] for m in fits)) for k in ("a", "b", "tau"))
    if fits[0]["kind"] == "0":
        return f"{a0:.1f} to {a1:.1f}"
    return f"{b0:.2f} to {b1:.2f}" + (f", {t0:.0f} to {t1:.0f} s" if fits[0]["kind"] != "C" else "")


def doubts(night, result, best, others):
    """Every reason not to trust the best model that these numbers show themselves."""
    runs, fits = night["runs"], result[best]["fits"]
    out = [f"{what}, model {winner} would be the best." for what, winner in others.items() if winner != best]
    slopes, lags = ([m[k] for m in fits] for k in ("b", "tau"))
    if max(slopes) > 1.5 * min(slopes):
        out.append(f"Its slope depends on which run is missing: {min(slopes):.2f} to {max(slopes):.2f}.")
    if best in "ABD" and max(lags) > 3 * min(lags):
        out.append(f"Its time constant depends on which run is missing: {min(lags):.0f} to {max(lags):.0f} s.")
    if best in "ABD" and result[best]["all"]["tau"] in (TAUS[0], TAUS[-1]):
        out.append(f"Its time constant is at the edge of what was tried, {TAUS[0]:.0f} to {TAUS[-1]:.0f} s.")
    if best != "0" and result[best]["error"] > result["0"]["error"] / 2:
        out.append("It is less than twice as good as one level for every setup.")
    for i, run in enumerate(runs):
        n = int((night["of"] == i).sum())
        if n < 10:
            out.append(f"{f'Only {n}' if n else 'No'} minutes of `{run['title']}` count." + (
                " Only this run draws enough power to tell a floor (A) from a line (B)." if run["name"] == "server-cpu" else ""))
    ends = [window(run, run["answers"][-1, 1] - 600, run["answers"][-1, 1]) for run in runs]
    default = [r for r, run in zip(ends, runs) if run["name"] == "server-default"]
    if len(default) < 2:
        out.append("`server-default` ran only once, so nothing shows how much the night itself changed.")
    elif abs(default[0]["gbs"] - default[-1]["gbs"]) > 1:
        out.append("In their last 10 minutes, the runs of `server-default` differ by more than 1 GB/s: "
                   + ", then ".join(f"{r['gbs']:.1f} at {r['chip']:.1f} W and {r['tzs1']:.0f} °C" for r in default) + ".")
    alike = np.corrcoef([r["chip"] for r in ends], [r["tzs1"] for r in ends])[0, 1]
    if alike > 0.9:
        out.append(f"Watts and TZS1 rise together (correlation of the runs {alike:.2f}), so B and C are hard to tell apart.")
    return out


def processor(run):
    """server-cpu: does the RAM slow it down, or the processor's clock? Returns lines for the report and the verdict."""
    rows, keys = [r for r in run["minutes"] if r["seconds"] >= 30], ("gbs", "typical", "ms", "mhz", "p_busy", "e_busy", "chip")
    start, end = ({k: mean([r[k] for r in some]) for k in keys} for some in (rows[:3], rows[-10:]))

    def since(key, share):
        """The first of two minutes in a row in which a value is at most this share of the one at the start."""
        low = [r[key] <= share * start[key] for r in rows]
        return next((i for i, pair in enumerate(zip(low, low[1:])) if all(pair)), None)

    def told(i):
        return "never" if i is None else f"from minute {rows[i]['minute'] + 1} on"

    at, alone = since("gbs", 0.9), start["ms"] * start["mhz"] / end["mhz"]
    lines = [f"- **First 3 minutes:** {start['gbs']:.1f} GB/s, {start['ms']:.0f} ms per token, busy cores at {start['mhz']:.0f} MHz, chip "
             f"{start['chip']:.1f} W. **Last 10:** {end['gbs']:.1f} GB/s (typical reading {end['typical']:.1f}), {end['ms']:.0f} ms, {end['mhz']:.0f} MHz, "
             f"{end['chip']:.1f} W.",
             f"- **At least 5% lower than at the start:** the traffic {told(since('gbs', 0.95))}, the clock {told(since('mhz', 0.95))}."]
    if at is None:
        return [*lines, "- **NO FALL:** the traffic never stayed 10% below its start."], "NO FALL"
    traffic, clock = (rows[at][k] / start[k] for k in ("gbs", "mhz"))
    word = "THE RAM" if clock >= 0.97 else "THE CLOCK" if clock <= traffic + 0.03 else "BOTH"
    meaning = {"THE RAM": "the traffic fell first, while the clock stayed within 3%",
               "THE CLOCK": "the clock had fallen as far, so it may explain the traffic", "BOTH": "the clock had fallen as well, but not as far"}
    lines.append(f"- **{word}:** when the traffic was 10% lower, {told(at)}, it was at {100 * traffic:.0f}% of its start and the clock at "
                 f"{100 * clock:.0f}%. So {meaning[word]}.")
    if end["ms"] > 1.03 * start["ms"]:
        share = 100 * min(1, max(0, (alone - start["ms"]) / (end["ms"] - start["ms"])))
        lines.append(f"- **What the clock alone explains at the end:** at most {alone:.0f} of the {end['ms']:.0f} ms, so at most {share:.0f}% of the time "
                     "that was added. If the RAM was the limit, it is less.")
    lines.append(f"- The fast cores were busy for {start['p_busy']:.0f}% of the time at the start and {end['p_busy']:.0f}% at the end, the efficient ones "
                 f"for {start['e_busy']:.0f} and {end['e_busy']:.0f}%. Work that moves to these gets slower, too, and the clock does not show it.")
    return lines, word


def predictions(night, result, best, models, default, tests):
    """The part of the report about E108."""
    job, rows = work(default), []

    def told(g):
        return f"{g:.1f} GB/s, {g / job['gb']:.1f} tok/s"

    for k, m in models.items():
        six, twelve, less, more = chip_test(m, job)
        late = two_thirds(m, job)
        rows.append((f"**{k}**" if k == best else k, told(steady(m, job)[0]), told(six), told(steady(m, job, 6)[0]), told(twelve),
                     told(steady(m, job, 12)[0]), f"{less:.0f} and {more:.0f}%", f"{late / 60:.1f} minutes" if math.isfinite(late) else "no effect"))
    some = np.array([chip_test(as_watts(night, m), job)[:2] for m in result[best]["fits"]])
    (a, b), (c, d) = some.min(0), some.max(0)
    return ["## Predictions for E108: `server-default`, with heat from the processor", "",
            f"Heat tests that were already there: {', '.join(tests) or 'none'}. The predictions assume that a watt counts the same wherever it is made.", "",
            *table(("Model", "Without", "6 W more, minutes 8 to 10", "6 W, in the end", "12 W more, minutes 8 to 10", "12 W, in the end",
                    "Fall that E108 would report", "Two thirds of the effect of 6 W after"), rows),
            f"If one run is missing, model {best} expects {a:.1f} to {c:.1f} GB/s with 6 W more, and {b:.1f} to {d:.1f} with 12 W more (minutes 8 to 10).", ""]


def phases(best, models, default, flux):
    """The part of the report about E110 and E109."""
    job, wait, rows = work(flux), work(default)["wait"], []
    # E109: the plain 9B in the own build. GB of a pass in llama-bench (round-anatomy.md, section 9), ms from E104 (predicted), J from E036
    eight, (ms, _, joules, *_) = {"gb": 5.36, "full": 174.0, "wait": wait, "joule": max(0.0, 4.3 - 0.1766 * wait)}, CHANGES[MORE]
    more = joules - ms / 1e3 * wait
    for k, m in models.items():
        host, hot = seen(m, job, HOST, 6, 180, watts=-1.0), seen(m, eight, HOT, 4.4, 120, joules=more)
        slower, faster = steady(m, eight | {"full": eight["full"] + ms}, joules=more)[0], steady(m, eight)[0]
        token, longer = 1e3 * eight["gb"] * (1 / slower - 1 / faster) / 8, seen(m, eight, LONG, LONG_MIN, 120, joules=more)
        rows.append((f"**{k}**" if k == best else k,
                     *(("no effect", "-") if math.isnan(host) else (f"{100 * host:.0f}%", needed(m, job, HOST, 180, watts=-1.0))),
                     *(("no effect", "-", "-") if math.isnan(hot) else
                       (f"{100 * hot:.0f}%", f"{100 * longer:.0f}%", needed(m, eight, HOT, 120, joules=more))),
                     f"{token:.1f} ms", "-" if math.isnan(hot) else f"{token * hot:.1f} ms"))
    return ["## What the phases of E110 and the blocks of E109 would show", "",
            "E110: DFlux with 1 W less, 6 minutes per phase, of which the last 3 count. E109: passes of 16 instead of 8 tokens, 4.4 minutes per block, of "
            "which the last 2 count. Its limit is 2.1 ms for each token above 8. The share is that of the full effect, which comes after a long time.", "",
            *table(("Model", "E110 shows", "80% would need phases of", "E109 shows", f"Its longer version shows ({LONG_MIN} minutes per block)",
                    "80% would need blocks of", "Each token above 8, in the end", "As E109 would show it"), rows)]


def plans(best, models, default, flux):
    """The part of the report about DFlux with the planned changes."""
    job, rows, kind = work(flux), [], best if best in "BCD" else "B"
    base = max((run["speeds"] for run in default), key=lambda speeds: np.median(list(speeds.values())))
    ratio = np.median([speed / base[prompt] for prompt, speed in flux[-1]["speeds"].items() if prompt in base])
    views = ((models["0"], job), (models[kind], job | {"wait": 0.0, "joule": job["chip"] * job["ms"] / 1e3}), (models[kind], job))
    three = [name for name in CHANGES if name != MORE]
    lots = {"As measured": (0, 0, 0, 0, "E047"), **CHANGES, " + ".join(three): together(three), "All four": together(CHANGES)}
    for name, (ms, gb, joules, usable, source) in lots.items():
        shares = [changed(m, x, ms, gb, joules) for m, x in views]
        rows.append((name, f"{ms:+.1f} ms, {gb:+.2f} GB, {joules:+.2f} J", source,
                     *(f"{job['ms'] * x:.0f} ms, {ratio * (1 + usable) / x:.2f}x" for x in shares)))
    less = [job["ms"] * (1 - changed(models[kind], job, 0, *x)) for x in ((-0.1, 0), (0, -0.1))]
    return ["## DFlux in long texts with the planned changes", "",
            f"Calculated from the measured {job['ms']:.0f} ms, {job['gb']:.2f} GB and {job['chip']:.1f} W per round, and from {ratio:.2f}x against the faster "
            "run of `server-default`. The recording behind E103 missed one of its own controls.", "",
            *table(("Change", "Per round at full speed", "Sources", "Only bytes count (0, or A at its floor)", f"Model {kind}, all energy belongs to the rounds",
                    f"Model {kind}, {job['wait']:.0f} W are always there"), rows),
            "The last column follows from how little the chip's power fell when DFlux got slower. There, 100 MB less make a round "
            f"{less[0]:.0f} ms shorter, and 0.1 J less {less[1]:.1f} ms.", ""]


def report(night, result, best, others, made, tests=()):
    """The result as lines of Markdown. others: the best model if something is changed. tests: the heat tests that are already there."""
    runs, models, off = night["runs"], {k: as_watts(night, result[k]["all"]) for k in KINDS}, {k: x["error"] for k, x in result.items()}
    default, flux, cpu = ([run for run in runs if run["name"] == name] for name in ("server-default", "server-igpu-dflux", "server-cpu"))
    counted, setups = sorted(set(night["of"].tolist())), len({run["name"] for run in runs})
    second = min((k for k in KINDS if k != best), key=off.get)
    lines = [
        "# A heat budget for the RAM?", "",
        f"Calculated by `research/heat_budget.py` on {made} from {len(runs)} long runs of E047. **These are {setups} setups on one laptop with one RAM stick, "
        "one after the other in one night, and the idea came from the averages of the same runs. So this describes that night and proves nothing.** The "
        "models and the rules were fixed beforehand, at the top of the program. GB/s means read and written together, while tokens are written. A unit is "
        "a token, or a round with a helper.", "",
        f"**Best description: model {best}, {KINDS[best]}.** If it has to predict a run from the other ones, it is off by {off[best]:.1f} GB/s. The next "
        f"one, {second}, is off by {off[second]:.1f}, and one level for every setup by {off['0']:.1f}.", "",
        "**Reasons for doubt, as far as the numbers show them:**", "",
        *(f"- {x}" for x in doubts(night, result, best, others) or ["None of the checks found one."]), "", "## The runs", ""]
    rows = []
    for run in runs:
        begin, end = run["answers"][0, 0], run["answers"][-1, 1]
        for i in range(max(1, math.ceil((end - begin) / 600 - 0.2))):  # 2 minutes at the end get no line of their own
            some = [r for r in run["minutes"] if r["minute"] // 10 == i]
            rows.append((f"`{run['title']}`, minutes {10 * i + 1} to {some[-1]['minute'] + 1}",
                         *cells(window(run, begin + 600 * i, begin + 600 * (i + 1))), f"{sum(r['counts'] for r in some)} of {len(some)}"))
    lines += [*table(("Run", *HEAD, "Minutes that count"), rows), "## The models", "",
              "The errors are in GB/s, with the average deviation in brackets. Plus means that the model expects too much traffic.", ""]
    rows = [(f"**{k}**" if k == best else k, formula(x["all"]), ranges(x["fits"]), *("{:.1f} ({:+.1f})".format(*x["errors"][r]) for r in counted),
             f"{x['error']:.2f}", f"{x['default']:.1f}") for k, x in result.items()]
    lines += table(("Model", "GB/s allowed, from all runs", "Slope and time constant if one run is missing", *(f"`{runs[r]['title']}`" for r in counted),
                    "All runs", "Default runs, if none of them is used"), rows)
    if cpu:
        lines += ["## `server-cpu`: the RAM or the clock?", "", *processor(cpu[0])[0], ""]
    if default:
        lines += predictions(night, result, best, models, default, tests)
    if default and flux:
        lines += [*phases(best, models, default, flux), *plans(best, models, default, flux)]
    return [*lines, "## Limits", "",
            "- The runs came one after the other, so a warmer room looks like a difference between the setups.",
            "- A watt of the processor counts like one of the graphics unit. Only `server-cpu` heats mostly the processor, so if its run does not fit, "
            "that may be the reason.",
            "- The power of the chip also follows the speed: with a slower RAM, it falls a little. The power of the RAM itself was not measured.",
            f"- Between the runs, nobody logged the power. {REST_W:.0f} W are assumed.",
            "- Averages contain the short gaps within a round. With a helper, they can lie up to about 1 GB/s below the level of the RAM, which counts "
            "against model A. The typical reading hardly has this problem."]


# ---------------------------------------------------------------- the check with made-up runs

# Name, GB per unit, ms at full speed, W that are always there, J per unit, and by how many °C the board is warmer than the watts say
SETUPS = [("server-default", 5.5, 165.0, 16.3, 0.37, 2.5), ("server-igpu-dflash", 6.8, 236.8, 17.2, 1.9, 2.0),
          ("server-igpu-dflux", 6.7, 235.3, 17.2, 1.9, -2.0), ("server-cpu", 5.4, 167.0, 28.0, 0.0, 0.0), ("server-default", 5.5, 165.0, 16.3, 0.37, -2.5)]
TRUTHS = {"A": {"a": 46, "b": 1.1, "c": 0, "tau": 300, "floor": FLOOR}, "B": {"a": 46, "b": 1.1, "c": 0, "tau": 300, "floor": 1},
          "C": {"a": 46, "b": 1.1, "c": 0, "tau": 400, "floor": 1}, "D": {"a": 69, "b": 1.65, "c": 0.5, "tau": 300, "floor": 1}}
BOARD_S, PER_W = 400, 1.2  # the board follows the watts so slowly (s), and so far (°C per W)
LASTS, READS, ANSWERS = 2700, 100, 42  # s from one run to the next, s of reading at its start, and its answers, each with 50 s of writing and 3 s of reading


def made_up(kind, seed, clock=False):
    """Five runs that never were, in the form of the real ones. The board is warmer or cooler than its watts say, and only in C the RAM cares about
    that. With clock, server-cpu slows down through its clock alone."""
    rng, m, start = np.random.default_rng(seed), TRUTHS[kind], 1.8e9
    lag, board_lag, own = (1 - math.exp(-1 / s) for s in (m["tau"], BOARD_S, OWN_S))
    s = board = REST_W
    heat, records, gbs, last = 0.0, [], [], READS + 53 * ANSWERS
    for name, gb, full, wait, joule, warmer in SETUPS:
        fastest, noise, by_clock = 1e3 * gb / full, rng.normal(0, 0.3, LASTS // 60), clock and name == "server-cpu"
        lots, zero, units, samples = rng.random((LASTS, 20)), start + LASTS * len(records), 0.0, []
        utc = [dt.datetime.fromtimestamp(zero + x, dt.timezone.utc).isoformat() for x in range(LASTS)]
        reps = [{"prompt": "p", "phase": "warmup", "started_utc": utc[5], "t_start_s": 5.0, "gen_tokens": 1, "gen_ms": 0.001, "wall_ms": 900.0,
                 "draft_accepted": None}]
        for second in range(LASTS):
            mhz, place, w, g, readings = 3500.0, (second - READS) % 53, REST_W, 0.3, np.full(20, 0.3)
            if by_clock:
                mhz -= 1500 * min(1, max(0, (second - 400) / 1600))
            if second < READS or second < last and place >= 50:  # it reads a prompt
                w, g, readings = 24.0, 12.0, np.full(20, 12.0)
            elif second < last:
                g = max(m["floor"], m["a"] - m["b"] * (s + (warmer / PER_W if kind == "C" else 0)) - m["c"] * heat) + noise[second // 60]
                g = fastest * mhz / 3500 if by_clock else min(g, fastest)
                w, units = wait + joule * g / gb, units + g / gb
                mixed = np.where(lots[second] < (fastest - g) / (fastest - FLOOR), FLOOR, fastest)
                readings = np.full(20, g) if by_clock or g <= FLOOR else mixed
                if place == 49:  # the last second of an answer. The writing began 49 s ago, and the reading 52 s ago
                    guesses = None if name in ("server-default", "server-cpu") else round(2.6 * units)
                    reps.append({"prompt": f"p{len(reps) % 20}", "phase": "warmup" if len(reps) <= 5 else "measured", "started_utc": utc[second - 52],
                                 "t_start_s": second - 52.0, "gen_tokens": round(units) + 1 + (guesses or 0), "gen_ms": 50e3, "wall_ms": 53e3,
                                 "draft_accepted": guesses})
                    units = 0.0
            s, board, heat = s + lag * (w - s), board + board_lag * (w - board), heat + own * (g - heat)
            gbs.append(readings)
            samples.append({"t_s": second + 1.0, "package_w": w, "gpu_w": 10.0, "cores_w": 4.0, "gpu_mhz": 1950, "loaded_mhz": mhz,
                            "clock_mhz": {"P": mhz, "E": 2500}, "busy_pct": {"P": 50.0, "E": 3.0},
                            "thermal_c": {"TZS0": 70.0, "TZS1": round(35 + PER_W * board + warmer)}})
        records.append({"repetitions": reps, "samples": samples})
    gbs = np.concatenate(gbs)
    return [name for name, *_ in SETUPS], records, start + np.arange(1, len(gbs) + 1) / 20, gbs + rng.normal(0, 0.2, len(gbs))


def check():
    """Returns the number of mistakes."""
    needs = [dict(zip(("gb", "full", "wait", "joule"), numbers)) for _, *numbers, _ in SETUPS]
    wrong, nights = 0, [*itertools.product(TRUTHS, range(3), [False]), ("B", 3, True)]
    # Both values calculated by hand: a delay of 300 / (1 + 1.1 x 1.9 / 6.7) s, and (6.7 - 0.683 + 1.1 x 1.8236) / (6.7 + 1.1 x 1.9)
    for what, value, right in (("share of the effect that E110 shows", seen(TRUTHS["B"], needs[2], HOST, 6, 180, watts=-1.0), 0.500),
                               ("time of a round with N10", changed(TRUTHS["B"], needs[2], *CHANGES["N10"][:3]), 0.9127)):
        wrong += (bad := abs(value - right) > 0.005)
        print(f"The {what}: {value:.4f}, by hand {right:.4f} -> {'WRONG' if bad else 'right'}")
    for kind, seed, clock in nights:
        data = made_up(kind, seed, clock)
        night = build(*data)
        (result, best), cpu = judge(night), next(i for i, run in enumerate(night["runs"]) if run["name"] == "server-cpu")
        true = chip_test(TRUTHS[kind], needs[0])[:2]
        found = chip_test(as_watts(night, result[best]["all"]), work([run for run in night["runs"] if run["name"] == "server-default"]))[:2]
        verdict, counts = processor(night["runs"][cpu])[1], int((night["of"] == cpu).sum())
        if clock:  # without this run, a floor and a line look the same, so any model may win
            right = verdict == "THE CLOCK" and counts == 0
        else:
            near = all(abs(x / y - 1) <= 0.1 for x, y in zip(found, true))
            right = best in ("BD" if kind == "D" else kind) and verdict == "THE RAM" and counts > 0 and near
        wrong += not right
        print(f"Truth {kind}{', and server-cpu slowed by its clock' if clock else ''}: model {best}, {formula(result[best]['all'])}. Errors: "
              + ", ".join(f"{k} {x['error']:.2f}" for k, x in result.items())
              + " GB/s. With 6 and 12 W more: {:.1f} and {:.1f} GB/s, right are {:.1f} and {:.1f}".format(*found, *true)
              + f". server-cpu: {verdict}, {counts} minutes count -> {'right' if right else 'WRONG'}", flush=True)
        if clock or (kind, seed) == ("C", 0):
            text = report(night, result, best, variants(night, build(*data, strict=False)), "a made-up night")
            print(f"  its report has {len(text)} lines, {sum('nan' in x for x in text)} of them with a missing number")
    print("\nEverything is right" if not wrong else f"\n{wrong} MISTAKES, so do not use the program")
    return int(wrong)


def main():
    what = (sys.argv[1:] or ["real"])[0]
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if what not in ("real", "check", "minutes"):
        print(__doc__)
        return 2
    if (ROOT / "engines" / "IN-USE.txt").exists():
        raise SystemExit("an engine is in use (engines\\IN-USE.txt), and nothing may run beside a timed run")
    if what == "check":
        return check()
    data = real()
    night = build(*data)
    if what == "minutes":
        return by_minute(night)
    if len(set(night["of"].tolist())) < 3:
        raise SystemExit("the RAM was the limit in fewer than three runs, so the models cannot be compared. For details: minutes")
    (result, best), now = judge(night), dt.datetime.now().astimezone()
    lines = report(night, result, best, variants(night, build(*data, strict=False)), f"{now:%Y-%m-%d at %H:%M (UTC%z)}",
                   [path.parent.name for path in sorted(OUT.glob("*/run.json"))])
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "budget.md"
    if path.exists():  # predictions must not be replaced
        path = OUT / f"budget-{now:%Y-%m-%d-%H%M}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join([*lines, "", str(path)]))


if __name__ == "__main__":
    sys.exit(main())
