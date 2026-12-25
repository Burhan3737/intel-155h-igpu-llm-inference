r"""Why does the warm laptop slow down in short bursts: is it the RAM or only the graphics unit? The test for research\stops.md

    python -I -B research\stops.py decide     the deciding part, 8 minutes at most: once the graphics unit has become slow, the
                                              processor alone reads the RAM. Is it slowed in the same way?
    python -I -B research\stops.py rests      what a rest of 0.5, 1, 2 or 4 s brings, and reading a prompt for 4 s. 12 minutes at most
    python -I -B research\stops.py traffic    how much RAM traffic the hot laptop allows, and whether passes of 8 tokens heat it more.
                                              14 minutes at most
    python -I -B research\stops.py stop       ends a running part within seconds, from another window
    python -I -B research\stops.py show FILE  judges a saved run once more

It needs an open lid, the charger, 12,000 MiB of free RAM and a quiet laptop, but no cool one: the test heats it up by itself, and
a warm start only makes that shorter. It does not run between 3:25 and 4:20, because Windows may scan for viruses then. It uses the
official engine without any change, and holds the engine lock. No speed measured here is a result, only a diagnosis.

Each part first fills the RAM once and checks with short passes that the graphics unit has its normal speed, because some runs are
slower from the start for another reason than heat. If it does not, it loads the model again, three tries at most. That takes about
25 seconds per try, on top of the minutes above.

Everything goes into results\stops\<time>-<part>.json, also when it ends early. How the verdicts are made, and what is expected:
research\stops.md. Both were fixed before the first run. The tests, with a pretend laptop: research\stops_check.py. They have to
pass before the first run.
"""
import argparse
import ctypes as C
import datetime as dt
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("KMP_BLOCKTIME", "1")  # the engine's processor threads sleep between passes instead of spinning
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "research"), str(ROOT / "bench"), str(ROOT / "engines" / "patches")]
import bench  # noqa: E402
import numpy as np  # noqa: E402
import winsys  # noqa: E402

NAME, OUT = "stops.py", ROOT / "results" / "stops"
STOP = "STOP"                           # while a file with this name lies in results\stops\, a running part ends and none starts
SCAN = dt.time(3, 25), dt.time(4, 20)
FREE_MIB = 12000
MINUTES = {"decide": 8, "rests": 12, "traffic": 14}
PASS_GB = 5.097                         # all weights of the 9B, read once per pass

SLOT, DEEP, DEEP_8 = 125.44, 0.615, 0.66  # ms, and the speed within a slow slot, also for passes of 8 tokens: from the hot series
                                        # of 24 December
HOT, WARM = 0.3, 0.2                    # share of slow slots: heated up from here on, and the least that a verdict needs
HEAT_S = 270                            # heating up ends after this, slow or not
THREADS, PIECE, BIN = 4, 8 << 20, 5.0   # the processor's reading: threads, bytes per piece, ms per point of the curve
DIP_MS = 60                             # shorter dips of the processor's reading are hiccups, not slow slots
NORMAL_MS, TRIES, LAST = bench.PASS_MS, bench.PROBES, bench.LAST  # the harness's own probe of the memory: a pass of 4 tokens right after
                                        # loading takes at most this. Otherwise, it is loaded again. Of 40 passes, only the last ones count
CEILING, THEORY = 20.9, 41.6            # GB/s: what the RAM lets through in a slow slot of the graphics unit (other programs included), and
                                        # its theoretical bandwidth. research\new-angles-cooler-ram.md, section 7


class Ended(Exception):
    """Why a part ended before its time, or did not start."""


# ---------------------------------------------------------------- the laptop

class Laptop:
    """The graphics unit, the processor and a clock in ms. The tests put a pretend one in its place."""

    def __init__(self, minutes):
        import ram_read
        import word_table_test as engine
        ram_read.full_speed()
        self.zero, self.end, self.why, self.sensors, self.used = time.perf_counter(), 60e3 * minutes, None, [], 0
        self.over, self.loading, self.pinging = threading.Event(), True, False
        self.watcher = threading.Thread(target=self._watch, daemon=True)
        self.watcher.start()
        # Real, different numbers in every page. 1.5 GiB is far more than the caches hold
        self.block = np.arange((3 << 29) // 4, dtype=np.int32)
        self.lines = np.random.default_rng(1).integers(0, len(self.block) // 16, (4096, 256)) * 16
        self.engine = engine.Engine()
        self.loading = False

    def now(self):
        return 1e3 * (time.perf_counter() - self.zero)

    def check(self):
        if self.now() > self.end:
            raise Ended("its time was over")
        if (OUT / STOP).exists():
            raise Ended("somebody asked for it")
        if self.why:
            raise Ended(self.why)

    def gpu(self, tokens=1):
        """One pass. Returns its start and its length."""
        self.check()
        lib, context = self.engine.lib, self.engine.context
        if self.used + tokens > 512:  # every pass sees a short text, as in the hot series
            lib.llama_memory_clear(lib.llama_get_memory(context), False)
            self.used = 0
        start = self.now()
        self.engine.decode([1000] * tokens, [0] * (tokens - 1) + [1])
        lib.llama_synchronize(context)
        self.used += tokens
        return start, self.now() - start

    def wait(self, ms):
        self.check()
        time.sleep(ms / 1e3)

    def read(self, seconds):
        """The processor alone reads as fast as it can. Returns the start and the traffic in GB/s, one value per BIN."""
        self.check()
        size, stop, done = PIECE // self.block.itemsize, threading.Event(), [[] for _ in range(THREADS)]

        def reader(me):
            at, last = me * size, len(self.block) - size
            while not stop.is_set():
                start = self.now()
                np.maximum.reduce(self.block[at:at + size])
                done[me].append((start, self.now()))
                at += THREADS * size
                if at > last:
                    at = me * size

        pool = [threading.Thread(target=reader, args=(me,), daemon=True) for me in range(THREADS)]
        start = self.now()
        for thread in pool:
            thread.start()
        try:
            while self.now() < start + 1e3 * seconds:
                time.sleep(0.05)
                self.check()
        finally:
            stop.set()
            for thread in pool:
                thread.join()
        return start, curve(done, start, start + 1e3 * seconds)

    def ping(self, on):
        """A very light reader beside the graphics unit: 256 numbers from random places, about 400 times a second, on a low-power
        core that does not share the large cache. That is under 0.1% of the traffic. Off: returns (time, microseconds) of each."""
        if on:
            self.pings, self.pinging = [], True
            slow = max(n for n, (kind, _) in winsys.core_types().items() if kind == "LP-E")

            def work():
                k32 = C.WinDLL("kernel32")
                k32.GetCurrentThread.restype, k32.SetThreadAffinityMask.argtypes = C.c_void_p, [C.c_void_p, C.c_size_t]
                k32.SetThreadAffinityMask(k32.GetCurrentThread(), 1 << slow)
                while self.pinging:
                    for places in self.lines:
                        start = time.perf_counter()
                        self.block[places]
                        self.pings.append((1e3 * (start - self.zero), 1e6 * (time.perf_counter() - start)))
                        time.sleep(0.002)
                        if not self.pinging:
                            break

            self.pinger = threading.Thread(target=work, daemon=True)
            self.pinger.start()
            return None
        self.pinging = False
        self.pinger.join()
        return self.pings

    def _watch(self):
        """Once per second: heat, clock and power for the record, and whether the lid is still open and the charger connected."""
        import gpu_sensors
        gpu, counters = gpu_sensors.GpuSensors(), winsys.Counters()
        while not self.over.wait(1):
            self.why = hindrance() or self.why
            if self.loading and (self.why or (OUT / STOP).exists()):  # loading cannot be interrupted, so the whole program ends
                (ROOT / bench.LOCK).unlink(missing_ok=True)
                os._exit(3)
            g, zones = gpu.read(), counters.read().get("thermal_c", {})
            self.sensors.append({"s": round(self.now() / 1e3, 1), "tzs0_c": zones.get("TZS0"), "tzs1_c": zones.get("TZS1"),
                                 "gpu_mhz": g.get("gpu_mhz"), "chip_w": g.get("package_w")})
        gpu.close()
        counters.close()

    def close(self):
        self.over.set()
        self.pinging = False
        self.watcher.join(5)
        self.engine.close()


def curve(threads, start, end):
    """Pieces that threads have read, as (start, end) in ms, turned into GB/s, one value per BIN."""
    edges, total = np.arange(start, end + BIN / 2, BIN), 0
    for pieces in filter(None, threads):
        times = np.array(pieces).ravel()
        read = np.repeat(np.arange(len(pieces) + 1), 2)[1:-1] * PIECE  # grows during a piece, stands still between two
        total = total + np.interp(edges, times, read)
    return np.diff(total) / BIN / 1e6


# ---------------------------------------------------------------- the judges

def full_speed(passes):
    """How long an undisturbed pass takes: the middle of the fastest fifth."""
    ms = np.sort([p[1] for p in passes])
    return float(np.median(ms[:max(1, len(ms) // 5)]))


def share(passes, base, deep=DEEP):
    """Which part of the time was slow, from the mean length of the passes."""
    return float(np.clip((1 - base / np.mean([p[1] for p in passes])) / (1 - deep), 0, 1))


def slots(passes, base, clocks=np.arange(125.0, 125.91, 0.05), steps=48):
    """Finds the clock behind the slow slots. Every loss has to be made of slow slots, and a slot that lies across the border of two
    passes counts for both. Dynamic programming finds the best row of slots for each clock. Returns (clock, start of a slot, error,
    {number of the slot: slow or not})."""
    T = np.repeat(clocks, steps)
    first = np.tile(np.arange(steps) / steps, len(clocks)) * T
    zero = passes[0][0]
    fast, slow, back, last = np.zeros(len(T)), np.zeros(len(T)), [], np.full(len(T), -10.0)
    for start, ms in passes:
        a, z = (start - zero - first) / T, (start - zero + ms - first) / T
        k0, k1 = np.floor(a), np.floor(z)
        gap, one, was = k0 != last, k0 == k1, slow < fast     # gap: the slot has changed while nothing ran
        both = np.minimum(fast, slow)
        fast, slow = np.where(gap, both, fast), np.where(gap, both, slow)
        whole, lost = T * (1 - DEEP), ms - base
        head, tail, between = (k0 + 1 - a) * whole, (z - k1) * whole, np.maximum(k1 - k0 - 1, 0)

        def cost(h, t):
            rest = lost - h * head - t * tail
            return np.minimum((rest - np.clip(np.rint(rest / whole), 0, between) * whole) ** 2, 64.0)

        ways = np.stack([fast + cost(0, 0), slow + cost(1, 0), fast + cost(0, 1), slow + cost(1, 1)])
        alone = np.stack([fast + np.minimum(lost ** 2, 64), slow + np.minimum((lost - ms * (1 - DEEP)) ** 2, 64)])
        back.append((np.where(one, 0, ways[1] < ways[0]), np.where(one, 1, ways[3] < ways[2]), k0, k1, gap, was))
        fast, slow, last = np.where(one, alone[0], ways[:2].min(axis=0)), np.where(one, alone[1], ways[2:].min(axis=0)), k1
    best = int(np.minimum(fast, slow).argmin())
    found, now, whole = {}, int(slow[best] < fast[best]), T[best] * (1 - DEEP)
    for (start, ms), (to_fast, to_slow, k0, k1, gap, was) in zip(reversed(passes), reversed(back)):
        a, z, k0, k1 = (start - zero - first[best]) / T[best], (start - zero + ms - first[best]) / T[best], int(k0[best]), int(k1[best])
        before = int((to_slow if now else to_fast)[best])
        found[k1], found[k0] = now, before
        if k1 - k0 == 2:  # one whole slot between the two at the ends
            rest = ms - base - before * (k0 + 1 - a) * whole - now * (z - k1) * whole
            found[k0 + 1] = int(rest > whole / 2)
        now = int(was[best]) if gap[best] else before
    return float(T[best]), float(zero + first[best]), float(np.minimum(fast, slow)[best] / len(passes)), found


def dips(start, gbs, control=0.0):
    """The processor's reading: which part of the time was slow, how deep, how long, and on which clock. control: its full speed,
    from before the heating up."""
    v = np.convolve(gbs, np.ones(3) / 3, "same")[2:-2]  # over 15 ms
    top = float(np.percentile(v, 90))
    slow = v < (1 + DEEP) / 2 * max(top, 0.97 * control)
    edges = np.flatnonzero(np.diff(np.r_[0, slow, 0]))
    for a, b in zip(edges[::2], edges[1::2]):
        slow[a:b] = (b - a) * BIN >= DIP_MS
    lengths = [(b - a) * BIN for a, b in zip(edges[::2], edges[1::2]) if (b - a) * BIN >= DIP_MS]
    result = {"slow": float(slow.mean()), "gbs": float(np.mean(gbs)), "top": top, "dips": len(lengths)}
    if slow.any():
        # If nearly everything is slow, there is no fast stretch to compare with, so its speed before the heating up has to serve
        fast = float(np.median(v[~slow])) if slow.mean() < 0.95 else control
        result["level"] = float(np.median(v[slow]))  # GB/s in a dip
        result["depth"], result["ms"] = result["level"] / fast, float(np.median(lengths))
    if slow.any() and slow.mean() < 0.95:
        t, fits = start + (np.arange(len(gbs)) + 0.5) * BIN, []
        for T in np.arange(124.8, 126.11, 0.1):
            for phase in np.arange(0, T, T / 48):
                k, x = np.divmod(t - t[0] - phase, T)
                inside = np.abs(x / T - 0.5) < 0.5 - BIN / 2 / T  # not the points that lie across the border of two slots
                k, y = (k[inside] - k[0]).astype(int), gbs[inside]
                mean = np.bincount(k, y) / np.maximum(np.bincount(k), 1)
                fits.append((float(((y - mean[k]) ** 2).mean()), T, t[0] + phase))
        error, result["clock"], first = min(fits)
        result["border"] = near(result["clock"], first, t[len(t) // 2])
        result["explained"] = float(1 - error / np.var(gbs))
    return result


def near(T, first, t):
    """The border between two slots that lies next to the time t."""
    return float(first + T * np.round((t - first) / T))


def middle(values):
    values = [x for x in values if x is not None]
    return float(np.median(values)) if values else float("nan")


def judge_decide(r):
    """The verdict of the deciding part. Its limits were fixed before the first run."""
    base, cool, turns = r["base"], r["cool"], r["turns"]
    before = share(r["ping"]["gpu"], base)
    gpu = [share(turn["gpu"], base) for turn in turns]
    cpu = [dips(turn["start"], np.array(turn["cpu"]), cool["top"]) for turn in turns]
    lines = [f"An undisturbed pass takes {base:.1f} ms. After heating up for {r['heated_s']:.0f} s, the graphics unit was slow "
             f"{100 * before:.0f}% of the time. Then both took turns:", "",
             "| Turn | Processor: slow | Its speed in a dip | Length of a dip | Graphics unit right after it: slow |", "|---|---|---|---|---|"]
    for i, (g, c) in enumerate(zip(gpu, cpu), 1):
        dip = f"{100 * c['depth']:.0f}% | {c['ms']:.0f} ms" if "depth" in c else "|"
        lines.append(f"| {i} | {100 * c['slow']:.0f}% | {dip} | {100 * g:.0f}% |")
    if turns:
        lines += ["", f"The processor read {cool['gbs']:.1f} GB/s before the heating up, {middle([c['gbs'] for c in cpu]):.1f} GB/s after it."]

    clocks, away = [], []
    for turn, g, c in zip(turns, gpu, cpu):
        if c.get("explained", 0) > 0.5 and g >= WARM / 2:
            T, first, _, _ = slots(turn["before"] + turn["gpu"], base)
            clocks.append(c["clock"])
            away.append(abs(c["border"] - near(T, first, c["border"])))
    if away:
        lines.append(f"Slots of {middle(clocks):.1f} ms explain most of the ups and downs of its reading. They begin {middle(away):.0f} ms "
                     f"beside those of the graphics unit. By chance, it would be about {SLOT / 4:.0f} ms.")
        r["same_clock"] = middle(away) < 12
    if before >= WARM:
        T, first, _, found = slots(r["ping"]["gpu"], base)
        kind = {0: [], 1: []}
        for t, us in r["ping"]["pings"]:
            x = (t - first) / T
            if abs(x % 1 - 0.5) < 0.4 and int(x // 1) in found:
                kind[found[int(x // 1)]].append(us)
        if min(map(len, kind.values())) >= 50:
            r["ping_ratio"] = ratio = float(np.median(kind[1]) / np.median(kind[0]))
            lines.append(f"In the graphics unit's slow slots, the light reader's waits change by {100 * (ratio - 1):+.0f}%, from "
                         f"{np.median(kind[0]):.1f} to {np.median(kind[1]):.1f} microseconds. Longer waits speak for the RAM side, shorter "
                         "ones for the graphics unit.")

    slow, speed = middle([c["slow"] for c in cpu]), middle([c["gbs"] for c in cpu]) / cool["gbs"]
    depth, length = middle([c.get("depth") for c in cpu]), middle([c.get("ms") for c in cpu])
    if before < WARM:
        verdict = "NO VERDICT: the graphics unit did not get slow enough. Start again at once, while the laptop is warm"
    elif len(turns) < 4:
        verdict = "NO VERDICT: it ended too early"
    elif slow >= 0.15 and 0.45 <= depth <= 0.8 and length >= 80:
        # The limits are the old ones. What the depth means was corrected on 25 December 2026, before the first run: it is no lower clock
        # of the RAM, because that stays at 5200 MT/s in the slow slots
        if 0.57 <= depth <= 0.67:
            meaning = "both have about the same ceiling. That fits a heat limit in the memory controller"
        elif 0.55 <= depth <= 0.7:
            meaning = "it stays open whether both have the same ceiling"
        else:
            meaning = f"the processor has a {'lower' if depth < 0.55 else 'higher'} ceiling. That rather fits a power budget, which " \
                      "also counts how often rows of the RAM are opened"
        level = middle([c.get("level") for c in cpu])
        verdict = f"RAM SIDE: the processor alone is slowed in the same way. In a dip, it reads {level:.1f} GB/s, {100 * depth:.0f}% " \
                  f"of its speed. In a slow slot, the graphics unit gets {CEILING} GB/s, half of the theoretical {THEORY}. So {meaning}"
    elif slow <= 0.03 and speed >= 0.95:
        verdict = "GRAPHICS SIDE: right after the slow passes, the processor reads the RAM at full speed"
        if middle(gpu) < before / 2:  # otherwise, the limiter would also count what the processor reads
            verdict += ". That even rests the graphics unit, so only its own traffic counts"
    else:
        verdict = f"UNDECIDED: the processor reads at {100 * speed:.0f}% of its speed and is slow {100 * slow:.0f}% of the time"
    return [*lines, "", f"**{verdict}.**"]


def judge_rests(r):
    steady, lines, gains = np.mean([p[1] for p in r["steady"]]), [], {}
    for one in r["rests"]:
        ms = [p[1] for p in one["gpu"]]
        slow = next((i for i in range(len(ms) - 2) if np.mean(ms[i:i + 3]) > 1.04 * r["base"]), len(ms))
        full = sum(ms[:slow]) / 1e3
        with_rest = (len(ms) * steady) / (sum(ms) + one["rest_ms"]) - 1
        gains.setdefault((one["kind"], one["rest_ms"] if one["kind"] == "idle" else 4000), []).append((full, with_rest, one["rest_ms"]))
    lines += [f"Without a rest, a pass takes {steady:.0f} ms on the hot laptop, {r['base']:.0f} ms at full speed.", "",
              "| Rest | Seconds at full speed afterwards | Speed over rest and the 20 s after it, against no rest |", "|---|---|---|"]
    for (kind, ms), found in sorted(gains.items(), key=lambda x: (x[0][0] != "idle", x[0][1])):
        name = f"{ms / 1e3:g} s" if kind == "idle" else f"reading a prompt, {middle([x[2] for x in found]) / 1e3:.1f} s"
        lines.append(f"| {name} | {middle([x[0] for x in found]):.0f} ({', '.join(f'{x[0]:.0f}' for x in found)}) | "
                     f"{100 * np.mean([x[1] for x in found]):+.1f}% ({', '.join(f'{100 * x[1]:+.1f}' for x in found)}) |")
    if share(r["steady"], r["base"]) < WARM:
        return [*lines, "", "**NO VERDICT: the laptop did not get slow enough. Start again at once, while it is warm.**"]
    idle = {ms: [x[1] for x in found] for (kind, ms), found in gains.items() if kind == "idle"}
    pays = [ms for ms, x in idle.items() if np.mean(x) >= 0.02 and min(x) > 0]
    free = [ms for ms, x in idle.items() if np.mean(x) >= -0.01]
    verdict = f"RESTS PAY, best: {max(pays, key=lambda ms: np.mean(idle[ms])) / 1e3:g} s" if pays else \
        f"RESTS DO NOT PAY. Up to {max(free) / 1e3:g} s cost less than 1%" if free else \
        "RESTS DO NOT PAY, and even the shortest one costs time"
    prompt = middle([x[0] for (kind, _), found in gains.items() if kind == "prompt" for x in found])
    four = middle([x[0] for (kind, ms), found in gains.items() if kind == "idle" and ms == 4000 for x in found])
    more = "" if np.isnan(prompt) or np.isnan(four) else \
        f" Reading a prompt rests the RAM {'like' if prompt >= 0.6 * four else 'less than'} standing idle: {prompt:.0f} against " \
        f"{four:.0f} s at full speed."
    return [*lines, "", f"**{verdict}.**{more}"]


def judge_traffic(r):
    lines, found = ["| Tokens per pass | Wait after each | Traffic | Part of the time slow |", "|---|---|---|---|"], []
    for level in r["levels"]:
        half = [p for p in level["gpu"] if p[0] >= level["gpu"][0][0] + 0.5 * (level["gpu"][-1][0] - level["gpu"][0][0])]
        gb = PASS_GB * (len(half) - 1) / (half[-1][0] - half[0][0]) * 1e3
        slow = share(half, r["base"]) if level["tokens"] == 1 else share(half, r["base_8"], DEEP_8)
        found.append((level["tokens"], level["wait_ms"], gb, slow))
        lines.append(f"| {level['tokens']} | {level['wait_ms']:.0f} ms | {gb:.1f} GB/s | {100 * slow:.0f}% |")
    lines.append("\nOnly the second half of each level counts. The traffic counts the weights, 5.1 GB per pass whatever its size.")
    ones = sorted((x for x in found if x[0] == 1), key=lambda x: x[1])
    if not ones or ones[0][3] < WARM:
        return [*lines, "", "**NO VERDICT: the laptop did not get slow enough. Start again at once, while it is warm.**"]
    free = [x[2] for x in ones if x[3] < 0.05]
    verdict = f"ABOUT {max(free):.0f} GB/s ARE FREE of slow slots, against {ones[0][2]:.0f} without a wait" if free else \
        f"EVEN {min(x[2] for x in ones):.0f} GB/s ARE TOO MUCH for the hot laptop"
    eight = [x for x in found if x[0] == 8]
    beside = [x for x in ones if x[1] and abs(x[1] - 27) < 15]
    more = ""
    if eight and beside:
        gap = eight[0][3] - beside[0][3]
        more = (f" Passes of 8 tokens are slow {100 * eight[0][3]:.0f}% of the time, single tokens with waits {100 * beside[0][3]:.0f}%. "
                "At full speed, both would read nearly the same weights per second, so 8 tokens heat the RAM "
                f"{'more' if gap > 0.1 else 'hardly more'} per pass.")
    return [*lines, "", f"**{verdict}.**{more}"]


JUDGES = {"decide": judge_decide, "rests": judge_rests, "traffic": judge_traffic}


# ---------------------------------------------------------------- the parts

def heat_up(laptop, r, keep):
    """Single tokens without a pause until slow slots fill HOT of the last 15 s."""
    begin, passes = laptop.now(), r.setdefault("heating", [])
    while True:
        passes.append(laptop.gpu())
        recent = [p for p in passes if p[0] > passes[-1][0] - 15e3]
        r["base"] = full_speed(r["first"] + passes)
        r["hot"], r["heated_s"] = share(recent, r["base"]), (laptop.now() - begin) / 1e3
        if r["heated_s"] > 20 and r["hot"] >= HOT or r["heated_s"] > HEAT_S:
            break
    print(f"  {'slow' if r['hot'] >= HOT else 'NOT slow enough'} after {r['heated_s']:.0f} s: {100 * r['hot']:.0f}% of the time", flush=True)
    keep()


def write(laptop, seconds, tokens=1, wait=0.0):
    """Passes for so many seconds, each followed by a wait."""
    begin, passes = laptop.now(), []
    while laptop.now() < begin + 1e3 * seconds:
        passes.append(laptop.gpu(tokens))
        if wait:
            laptop.wait(wait)
    return passes


def decide(laptop, r, keep):
    start, gbs = laptop.read(4)
    r["cool"] = dips(start, gbs[len(gbs) // 4:], 0.0)
    r["cool_curve"] = gbs.round(1).tolist()
    print(f"  the processor reads {r['cool']['gbs']:.1f} GB/s before heating up", flush=True)
    r["first"] = write(laptop, 5)
    heat_up(laptop, r, keep)
    laptop.ping(True)
    try:
        passes = write(laptop, 30)
    finally:
        pings = laptop.ping(False)
    r["ping"] = {"gpu": passes, "pings": [(round(t, 1), round(us, 2)) for t, us in pings]}
    keep()
    r["turns"], before = [], passes[-40:]
    for i in range(6):
        start, gbs = laptop.read(8)
        after = write(laptop, 8)
        r["turns"].append({"start": start, "cpu": gbs.round(1).tolist(), "gpu": after, "before": before})
        before = after
        print(f"  turn {i + 1} of 6", flush=True)


def rests(laptop, r, keep):
    r["first"] = write(laptop, 5)
    heat_up(laptop, r, keep)
    r["steady"], r["rests"] = write(laptop, 40)[-150:], []
    kinds = [("idle", 500), ("idle", 1000), ("idle", 2000), ("idle", 4000), ("prompt", 0)]
    for turn in range(3):
        for kind, ms in kinds[turn:] + kinds[:turn]:  # another order each time
            start = laptop.now()
            if kind == "idle":
                laptop.wait(ms)
            else:
                laptop.gpu(512)
            r["rests"].append({"kind": kind, "rest_ms": ms or laptop.now() - start, "gpu": write(laptop, 20)})
        print(f"  turn {turn + 1} of 3", flush=True)


def traffic(laptop, r, keep):
    r["first"] = write(laptop, 5)
    r["base_8"] = full_speed(write(laptop, 5, 8))
    heat_up(laptop, r, keep)
    write(laptop, 40)
    r["levels"] = []
    for tokens, wait in ((1, 0), (1, 27), (8, 0), (1, 47), (1, 72), (1, 0)):
        r["levels"].append({"tokens": tokens, "wait_ms": wait, "gpu": write(laptop, 70, tokens, wait)})
        print(f"  {tokens} token{'s' * (tokens > 1)}, {wait} ms of waiting: done", flush=True)


PARTS = {"decide": decide, "rests": rests, "traffic": traffic}


# ---------------------------------------------------------------- around them

def fill():
    """Takes 14 GiB of RAM once and gives them back. That is a program of its own, because only its end gives back everything at once."""
    done = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "research" / "memory_pages.py"), "fill"], capture_output=True, text=True,
                          timeout=120)
    if done.returncode:
        raise Ended(f"filling the RAM failed: {done.stderr[-300:]}")
    time.sleep(2)


def loaded(laptop, minutes, r):
    """Fills the RAM and loads the engine, until the graphics unit has its normal speed, measured as in bench.check_memory(). The first half
    of the short passes does not count, because other work on the processor can slow them down for some seconds after loading. Of the
    others, the lowest eighth decides: slow memory makes every pass longer, heat and other programs only some."""
    r["probes"] = []
    for _ in range(TRIES):
        fill()
        machine = laptop(minutes)
        try:
            for _ in range(10):
                machine.gpu()  # the engine records its commands for the graphics unit
            r["probes"].append(round(float(bench.lowest([machine.gpu(4)[1] for _ in range(40)][-LAST:])), 1))
        except BaseException:
            machine.close()
            raise
        print(f"loaded after {machine.now() / 1e3:.0f} s, {r['probes'][-1]} ms for a pass of 4 tokens", flush=True)
        if r["probes"][-1] <= NORMAL_MS:
            return machine
        machine.close()
    raise Ended(f"passes of 4 tokens took {', '.join(f'{ms:.0f}' for ms in r['probes'])} ms instead of at most {NORMAL_MS}, so every pass would "
                "be slower for another reason than heat")


def hindrance():
    """Why nothing may run now, or None."""
    if winsys.laptop()["lid"] == "closed":
        return "the lid is closed"
    if not winsys.on_ac():
        return "the charger is not connected"
    return None


def refusal(part, now=None):
    """Why a part may not start, or None."""
    now = now or dt.datetime.now()
    if why := hindrance():
        return why
    if (OUT / STOP).exists():
        return f"the file results\\stops\\{STOP} asks for it. Delete it first"
    end = now + dt.timedelta(minutes=MINUTES[part] + 2)
    for day in {now.date(), end.date()}:
        if now < dt.datetime.combine(day, SCAN[1]) and end > dt.datetime.combine(day, SCAN[0]):
            return "it would run between 3:25 and 4:20, when Windows may scan for viruses"
    if others := bench.other_engines():
        return f"another engine is running, {others}"
    if (free := winsys.memory()["available_mib"]) < FREE_MIB:
        return f"{free:.0f} MiB of RAM are free, and {FREE_MIB} are needed"
    return None


def run(part, laptop=Laptop):
    """Runs a part under the engine lock and returns its record. laptop: the tests bring their own."""
    if why := refusal(part):
        raise Ended(f"not started: {why}")
    OUT.mkdir(parents=True, exist_ok=True)
    C.windll.kernel32.SetErrorMode(0x8003)  # no error windows that wait for a click
    with bench.engine_lock(f"research\\{NAME} {part}, under {MINUTES[part] + 3} minutes"):
        emergency = threading.Timer(60 * (MINUTES[part] + 2.5), os._exit, [3])  # a lock without its process counts as left over
        emergency.daemon = True
        emergency.start()
        path = OUT / f"{dt.datetime.now():%Y-%m-%d-%H%M}-{part}.json"
        r = {"part": part, "made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "one_ram_stick": True, "engine": "llama.cpp b13683, official",
             "others_pct": winsys.cpu_load(), "ended_early": None}
        if (r["others_pct"] or 0) >= 5:
            print(f"Other programs use {r['others_pct']}% of the processor. The test goes on, but a quiet laptop is better", flush=True)
        machine = None

        def keep():
            if machine:
                r["sensors"], r["seconds"] = list(machine.sensors), round(machine.now() / 1e3)
            path.with_suffix(".tmp").write_text(json.dumps(r, default=float), encoding="utf-8", newline="\n")
            os.replace(path.with_suffix(".tmp"), path)

        try:
            machine = loaded(laptop, MINUTES[part], r)
            PARTS[part](machine, r, keep)
        except (Ended, KeyboardInterrupt) as e:
            r["ended_early"] = str(e) or "Ctrl+C"
        finally:
            if machine:
                machine.close()
            emergency.cancel()
        r["verdict"] = judged(r)
        keep()
    print("\n".join(["", *r["verdict"], "", str(path)]))
    return r


def judged(r):
    try:
        lines = JUDGES[r["part"]](r)
    except (KeyError, IndexError, ValueError, ZeroDivisionError):
        lines = ["**NO VERDICT: it ended too early.**"]
    return [*lines, *([f"Ended early: {r['ended_early']}."] if r["ended_early"] else [])]


def stop():
    lock = ROOT / bench.LOCK

    def running():
        return NAME in (bench.lock_owner(lock) or "")
    if not running():
        return f"nothing to stop: {NAME} is not running"
    (OUT / STOP).touch()
    try:
        end = time.monotonic() + 30
        while running() and time.monotonic() < end:
            time.sleep(0.2)
    finally:
        (OUT / STOP).unlink(missing_ok=True)
    return "still running after 30 s" if running() else "stopped, the engine lock is free"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("part", choices=(*PARTS, "stop", "show"))
    parser.add_argument("file", nargs="?", type=Path)
    args = parser.parse_args()
    if args.part == "stop":
        return print(stop())
    if args.part == "show":
        return print("\n".join(judged(json.loads(args.file.read_text(encoding="utf-8")))))
    return run(args.part)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (Ended, bench.RunError) as error:
        raise SystemExit(str(error))
