r"""How long passes of 8 to 16 tokens take with the patches 0001 to 0003, and how much energy. A diagnosis, never a published speed.

    python -B engines\patches\many_tokens.py         the cool laptop (E104, E107): about 7 minutes, plus cooling, and the first time
                                                     about 2 more, because the driver has to compile its programs
    python -B engines\patches\many_tokens.py hot     the hot laptop (E109): about 45 minutes, right after other long runs
    python -B engines\patches\many_tokens.py trial   the same with very short blocks, about 3 minutes. Only shows whether the program works
    python -B engines\patches\passes.py stop         ends any of them within seconds, from anywhere

In the official engine, a pass of 9 tokens takes three times as long as one of 8. Patch 0001 removes that jump. If tokens above 8 are cheap
then, a helper can offer more guesses per round, as branches (idea N25, E103). So the time for each token above 8 is what counts here.

The cool laptop: every round times two shapes of patch 0002, both together with patches 0001 and 0003:
    2 rows per group    the shape that E036 has confirmed. Its times are the result of E104
    4 rows per group    the one other shape that may be faster with more than 8 tokens, by calculation (E107)
From round to round, the order of programs and sizes turns around, so that a laptop that gets warmer favours none of them. Beside the times
stands the energy of a pass: in long texts, heat may slow the RAM down, so a shape that needs less energy may be worth more there than one
that is a little faster. The power of the RAM itself cannot be read. Along the way, passes of 4 tokens are timed for another purpose: before
E089 to E093, the harness needs to know how long they normally take with these patches (results\own-builds\plan.md).

The hot laptop: its RAM often delivers only about 21 GB/s. A pass then waits so long for the weights that more tokens in it may cost little
time. But they also heat the chip, and if that slows the RAM further, it takes minutes to show. So passes of 8 and 16 tokens take turns in
long blocks, with the confirmed shape and only about a second between them: 8 tokens as a warm-up, then 8, 16 and 8, each for about 10 minutes. The
last 3 minutes of the blocks are judged. The start of each block shows what more tokens cost before their heat acts. Even blocks of this length do
not show all of its effect, so the verdict also takes into account what a token would cost in the end.

First comes the check of the memory that the harness does before every timed run. The tests ask nothing. They need an open lid, the charger
and a quiet laptop, and they hold the engine lock. Everything is saved in results\patches\<time>-tokens\, <time>-tokens-hot\ or
<time>-tokens-trial\. If a test ends early, its finished parts stay there. Predictions and limits: experiments\LEDGER.md, rows E103, E104, E107
and E109. Reasons: research\vulkan-small-batches.md.
"""
import contextlib
import ctypes
import gzip
import itertools
import json
import re
import statistics
import sys
import threading
import time
from datetime import datetime

import passes
from passes import bench, gpu_sensors

sys.path.append(str(passes.ROOT / "research"))
import ram_clock  # noqa: E402

WITH = {**passes.CHECK_WITH, "GGML_VK_MMVQ_LARGE_M": "12288"}  # patches 0003 and 0001, and the larger groups of patch 0002
TWO_ROWS, FOUR_ROWS = {**WITH, "GGML_VK_RM_KQ_INT": "2"}, {**WITH, "GGML_VK_RM_KQ_INT": "4"}
CONFIRMED, OTHER, FURTHER = "2 rows", "4 rows", "2 rows, further sizes"
PROGRAMS = {CONFIRMED: (TWO_ROWS, (8, 12, 16)), OTHER: (FOUR_ROWS, (8, 12, 16)),
            FURTHER: (TWO_ROWS, (1, 4, 8, 10, 14))}  # 4 tokens: only for normal_value()
SIZES = 1, 4, 8, 10, 12, 14, 16
ROUNDS, PASSES, MINUTES = 4, 20, 25  # 20 passes take 3.3 to 4.2 s, enough for two or three readings of the watts
READINGS = 3      # so many readings of the watts, from all rounds together, a size needs at least
REST_S = 6        # before every program: after 5 to 6 s of rest, hot RAM is as fast as before for about 20 s (research\stops.md). So no
                  # program has more than 20 s of passes
LIMIT_S = 300     # for one program. In E085, the first use of a shape took 8 to 16 s longer, because the driver had to compile it
PREDICTED = {8: "174", 10: "182", 12: "190 (183-205)", 16: "207 (195-240)"}  # E104
BELOW_MS = 195    # E104: 60% that 12 tokens stay below it
ALLOWED_MS = 2.1  # E103: with 15 places, everything that a token above 8 costs may take this long. Also the limit of E109
SAVES_MS = 4      # E107: with 4 rows, a pass of 16 tokens has to be shorter by this much, and shorter in every round

# The hot laptop, E109. A block has BLOCK passes of the same size, which makes about 10 minutes at 250 ms each. The first plan had five blocks of 1,000
# passes after a warm-up with 16 and 8 tokens. But the RAM follows the heat of the chip slowly, and they would have shown only 53 or 21% of its effect,
# by the models A and B in results\heat\budget.md. The warm-up has 8 tokens, because 16 would heat the first block that counts.
WARM_UP, BLOCKS, BLOCK = (8,), (8, 16, 8), 2400
SHOWS = {"A": 0.90, "B": 0.58}  # simulated with both models, for these blocks on a laptop that comes from other long runs. More, if it was cooler
NAMES = [*["warm-up"] * len(WARM_UP), *range(1, len(BLOCKS) + 1)]
TRIAL = 60        # passes in a block of the trial
START_S = 5, 25   # the start of a block. The change is a rest of about a second, and after that even hot RAM is fast for some seconds
END_S = 180       # the end of a block, which is judged
PARTS = 6         # the end is also shown in so many parts, because there is only one block of 16 tokens
DIFFER_MS = 0.5   # if start and end differ by more than this for each token above 8, the verdict says so
HOT_MINUTES = 65  # a limit, not the expected time
HOT_PREDICTED = {8: "262 (250-275), after E047 241 (230-262)", 16: "268 (255-290), after E047 264 (250-285)"}

POWER = "package_w", "gpu_w", "cores_w"  # in bench\gpu_sensors.py: the whole chip, its graphics unit and its processor cores. Not the RAM
EDGE_S = 0.1  # the meters know every time only to about 0.05 s


def check_memory(s, start_rule=passes.COOL):
    """The same as bench.check_memory(), which writes into the record of a run: fills the RAM once, waits for a cool and quiet laptop, and
    times 40 passes of 4 tokens in the official engine. Slow memory would make every pass longer, so nothing else is timed then. Returns the
    time of such a pass."""
    lines = ["| Probe | RAM filled | A pass of 4 tokens | Before it |", "|---" * 4 + "|"]
    try:
        for i in range(1, bench.PROBES + 1):
            filled, start = bench.fill_ram(), bench.cool_down(start_rule)
            out, _ = s.finish(*s.start(f"probe-{i}", passes.bench_cmd("4", 40, passes.OFFICIAL)))
            passes.ready()
            times = passes.samples(out).get(4, [])
            if len(times) != 40:
                raise passes.Ended("times of the probe are missing")
            ms = bench.lowest(times[-bench.LAST:])
            lines.append(f"| {i} | {filled} MiB | {ms:.1f} ms | {bench.degrees(start['thermal_c'])} after {start['waited_s']:.0f} s"
                         f"{', still warm' * start['warm']}{', laptop busy' * start['busy']} |")
            if ms <= bench.PASS_MS:
                time.sleep(bench.REST_S)
                return ms
    finally:
        s.save("The memory", [*lines, "", f"Normal is up to {bench.PASS_MS} ms, in the lowest eighth of the last {bench.LAST} of 40 passes."])
    raise passes.Ended(f"the memory was slow {bench.PROBES} times, so nothing was timed")


# ---------------------------------------------------------------- the meters

class Meters:
    """Reads the watts beside a program of llama-bench, and with counters also the traffic of the RAM. From the log of the program it takes when
    each of its tests began. All times are those of time.perf_counter(). An error ends only the readings, and problem then says why."""

    def __init__(self, proc, log, gpu, counters=None):
        self.begins, self.power, self.traffic, self.problem = {}, [], [], None  # begins: {number of the test, from 1 on: time}
        self.over = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(proc, log, gpu, counters), daemon=True)
        self.thread.start()

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.over.set()
        self.thread.join(5)

    def _run(self, proc, log, gpu, counters):
        try:
            use_low_power_cores()
            if counters:
                counters.reading()  # it covers the time since the counters were opened. The next one starts here
            text, last, since = b"", None, None
            with open(log, "rb") as f:
                while proc.popen.poll() is None and not self.over.wait(ram_clock.EVERY_S):
                    now = time.perf_counter()
                    text = text[-200:] + f.read()
                    for k in re.findall(rb"benchmark (\d+)/\d+: prompt run 1/", text):
                        self.begins.setdefault(int(k), now)
                    reading = gpu.read()
                    if reading != last:  # a new one. Its watts are averages since the one before
                        if since and all(key in reading for key in POWER):
                            self.power.append((since, now, *(reading[key] for key in POWER)))
                        since, last = now if last is not None and reading else None, reading
                    if counters:
                        self.traffic.append((now, counters.reading()))
        except Exception as e:
            self.problem = repr(e)

    def watts(self, start, end):
        """The values of POWER, for every reading that lies completely between two times. Each one covers about a second."""
        return [w for since, seen, *w in self.power if start + EDGE_S <= since and seen <= end]

    def gbs(self, start, end):
        """GB/s read and written together, for every reading between two times."""
        return [r[2] + r[3] for seen, r in self.traffic if start < seen <= end]


def use_low_power_cores():
    """Keeps this thread, but not the programs it watches, on the two cores where ram_clock.py runs as well."""
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentThread.restype = ctypes.c_void_p
    kernel.SetThreadAffinityMask(ctypes.c_void_p(kernel.GetCurrentThread()), ctypes.c_size_t(ram_clock.LOW_POWER_CORES))


def average(values):
    return statistics.mean(values) if values else float("nan")


def slow_share(gbs):
    return average([ram_clock.SLOW[0] <= x <= ram_clock.SLOW[1] for x in gbs])


def mean_watts(readings):
    """The mean of each value in POWER."""
    return [average([r[k] for r in readings]) for k in range(len(POWER))]


def joules(readings, ms):
    """The energy of a pass, for each value in POWER: the mean power times the mean time."""
    return [w * average(ms) / 1000 for w in mean_watts(readings)]


def with_range(values, digits=1, of=statistics.median):
    """The median, or what else is asked for, and in brackets the lowest and the highest value, if there are several."""
    return f"{of(values):.{digits}f}" + f" ({min(values):.{digits}f} to {max(values):.{digits}f})" * (len(values) > 1)


# ---------------------------------------------------------------- the cool laptop, E104 and E107

def measure(s, name, i, gpu):
    """One program, with its sizes upwards in rounds 1 and 3 and downwards in 2 and 4. llama-bench runs one pass of every size before it
    measures that size, so the time in which the driver compiles its programs does not count."""
    extra, sizes = PROGRAMS[name]
    step = f"round-{i + 1}-{name.replace(',', '').replace(' ', '-')}"
    s.step = "rest"
    time.sleep(REST_S)
    print(f"{datetime.now():%H:%M:%S} {step}", flush=True)
    order = sizes[::-1] if i % 2 else sizes
    proc, files = s.start(step, passes.bench_cmd(",".join(map(str, order)), PASSES), extra)
    with Meters(proc, files[1], gpu) as meters:
        out, log = s.finish(proc, files, LIMIT_S)
    passes.ready()  # if the lid was closed or the charger pulled out meanwhile, this program does not count
    ms = passes.samples(out)
    if passes.silent(extra, log):
        raise passes.Ended(f"the log does not confirm {', '.join(passes.silent(extra, log))}")
    if set(ms) != set(sizes) or any(len(times) != PASSES for times in ms.values()):
        raise passes.Ended("times are missing")
    begins = {n: meters.begins.get(k) for k, n in enumerate(order, 1)}
    return {"step": step, "tzs1": s.tzs1(step), "ms": {n: ms[n] for n in sizes}, "problem": meters.problem,
            "watts": {n: meters.watts(begins[n], begins[n] + sum(ms[n]) / 1000) if begins[n] else [] for n in sizes}}


def time_tokens(s, probe):
    """All rounds. If the other shape fails, it is left out from then on, and the confirmed one goes on. probe: what check_memory() returned."""
    found, failed = {name: {} for name in PROGRAMS}, None  # {program: {round: what measure() returned}}
    with contextlib.closing(gpu_sensors.GpuSensors()) as gpu:
        try:
            for i in range(ROUNDS):
                for name in reversed(PROGRAMS) if i % 2 else PROGRAMS:
                    if name == OTHER and failed:
                        continue
                    try:
                        found[name][i] = measure(s, name, i, gpu)
                    except passes.Ended as e:
                        if name != OTHER:
                            raise
                        passes.ready()
                        failed = " ".join(str(e).split())
                        print(f"  failed: {failed}", flush=True)
        finally:
            report(s, found, failed, probe, gpu.problems)


def by_round(rounds, of=statistics.median):
    """{round: {tokens: ms}}, with one value for the passes of each size."""
    return {i: {n: of(times) for n, times in r["ms"].items()} for i, r in rounds.items()}


def energy(rounds):
    """{round: {tokens: what joules() returns}}, without the sizes for which no watts were read."""
    return {i: {n: joules(r["watts"][n], times) for n, times in r["ms"].items() if r["watts"][n]} for i, r in rounds.items()}


def each_above_8(rounds, n):
    """What each token above 8 costs in a pass of n tokens, by round, against the 8 tokens of the same program."""
    return [(x[n] - x[8]) / (n - 8) for x in rounds.values()]


def report(s, found, failed, probe, problems):
    if not any(found.values()):
        return
    ms = {name: by_round(rounds) for name, rounds in found.items()}
    kept = {name: {f"round {i + 1}": {"median_ms": ms[name][i], "watts": r["watts"]} for i, r in rounds.items()} for name, rounds in found.items()}
    (s.folder / "tokens.json").write_text(json.dumps({"probe_ms": probe, "watts_of": POWER, "failed": failed, **kept}, indent=1), encoding="utf-8")
    s.save(f"Single programs, median of {PASSES} passes in ms", programs(found, ms))
    s.save("E104: passes of 8 to 16 tokens with the confirmed shape", sizes_table(found, ms))
    s.save("E107: 4 rows per group instead of 2", shapes_table(ms, failed))
    s.save("The energy of a pass", energy_table(found, problems))
    if found[FURTHER]:
        s.save("For E089 to E093: the normal time of a pass of 4 tokens", normal_value(found[FURTHER], probe))


def programs(found, ms):
    heads = [f"{n} token{'s' if n > 1 else ''}" for n in SIZES]
    lines = [f"| Program | {' | '.join(heads)} | TZS1 |", "|---" * (len(SIZES) + 2) + "|"]
    for i in range(ROUNDS):
        for name in PROGRAMS:
            if i in found[name]:
                cells = [f"{ms[name][i][n]:.1f}" if n in ms[name][i] else "" for n in SIZES]
                lines.append(f"| {found[name][i]['step']} | {' | '.join(cells)} | {found[name][i]['tzs1']} |")
    slow = slower(found)
    return [*lines, "", *([f"**{step} was {percent:.1f}% slower than the other rounds at all sizes.** That looks like slow memory or a warm laptop, so "
                           "time everything again." for step, percent in slow] or ["No program was more than 2% slower than the other rounds."])]


def slower(found):
    """(program, percent) for every program that was slower than it usually is by more than bench.SLOWER, by the lowest eighth of the passes
    of each size, and at the median of its sizes."""
    out = []
    for rounds in found.values():
        low = by_round(rounds, bench.lowest)
        for i, r in rounds.items():
            ratio = statistics.median(ms / statistics.median(other[n] for other in low.values()) for n, ms in low[i].items())
            if ratio > 1 + bench.SLOWER:
                out.append((r["step"], 100 * (ratio - 1)))
    return out


def sizes_table(found, ms):
    main, further = ms[CONFIRMED], ms[FURTHER]
    both = [i for i in main if i in further]
    if not both:
        return ["No round is complete."]
    lines = ["| Tokens | ms per pass | ms for each token above 8 | In passes of 1 token | Predicted, ms |", "|---" * 5 + "|"]
    for n in SIZES:
        rounds = main if n in PROGRAMS[CONFIRMED][1] else further
        each = with_range(each_above_8(rounds, n), 2) if n > 8 else ""
        lines.append(f"| {n} | {with_range([x[n] for x in rounds.values()])} | {each} | "
                     f"{statistics.median(rounds[i][n] / further[i][1] for i in both):.2f} | {PREDICTED.get(n, '')} |")
    twelve = statistics.median(x[12] for x in main.values())
    low = statistics.median(each_above_8(by_round(found[CONFIRMED], bench.lowest), 16))
    return [*lines, "", *([] if len(both) == ROUNDS else [f"**Only {len(both)} of {ROUNDS} rounds.**", ""]),
            "Medians of the rounds, in brackets the lowest and the highest round. Every size is compared with the 8 tokens of its own program.", "",
            f"- **Each token above 8 costs {with_range(each_above_8(main, 16), 2)} ms,** from passes of 8 and 16 tokens. By the lowest eighth of the "
            f"passes, which heat hardly touches: {low:.2f} ms. Predicted were about 4 ms (2.5-8).",
            f"- **12 tokens take {'less' if twelve < BELOW_MS else 'not less'} than {BELOW_MS} ms.** Predicted: 60% that they do.",
            f"- **E103 allows about {ALLOWED_MS} ms for everything that a token above 8 costs.** These passes score only their last token. Scoring one "
            "more and handing over its scores takes about 0.4 ms (calculated). The processor's part of N10 comes on top, but only for the tokens "
            "that the server looks at."]


def shapes_table(ms, failed):
    two, four = ms[CONFIRMED], ms[OTHER]
    both = [i for i in two if i in four]
    note = [f"**With 4 rows, a program failed:** {failed}", ""] if failed else []
    if not both:
        return [*note, "**No verdict,** because no round is complete."]
    lines = ["| Tokens | 2 rows, ms | 4 rows, ms | Difference in the same round, ms |", "|---" * 4 + "|"]
    for n in PROGRAMS[OTHER][1]:
        lines.append(f"| {n} | {statistics.median(two[i][n] for i in both):.1f} | {statistics.median(four[i][n] for i in both):.1f} | "
                     f"{with_range([four[i][n] - two[i][n] for i in both])} |")
    less = [two[i][16] - four[i][16] for i in both]
    each = with_range([(four[i][16] - two[i][8]) / 8 for i in both], 2)
    lines += ["", *note, f"- **A pass of 16 tokens with 4 rows, against 8 tokens with 2 rows:** {each} ms for each token above 8."]
    if len(both) < ROUNDS:
        return [*lines, f"- **No verdict,** because only {len(both)} of {ROUNDS} rounds are complete."]
    passed = statistics.median(less) >= SAVES_MS and min(less) > 0
    return [*lines, f"- **{'Passed' if passed else 'Not passed'}.** With 4 rows, a pass of 16 tokens is {statistics.median(less):.1f} ms shorter, and shorter "
            f"in {sum(x > 0 for x in less)} of {ROUNDS} rounds. Needed: at least {SAVES_MS} ms, and shorter in every round.",
            *(["- **Before any use:** the check of the results (E038), with this shape and with 16 tokens."] if passed else [])]


def energy_table(found, problems):
    of, lines = {name: energy(rounds) for name, rounds in found.items()}, []
    for name, rounds in found.items():
        for n in PROGRAMS[name][1]:
            readings, each = [w for r in rounds.values() for w in r["watts"][n]], [x[n] for x in of[name].values() if n in x]
            if len(readings) >= READINGS:
                lines.append(f"| {name} | {n} | {' | '.join(f'{w:.1f}' for w in mean_watts(readings))} | "
                             f"{' | '.join(with_range([x[k] for x in each], 2) for k in (0, 1))} | {len(readings)} |")
    wrong = {**problems, **{r["step"]: r["problem"] for rounds in found.values() for r in rounds.values() if r["problem"]}}
    notes = [f"- **Readings are missing.** {name}: {why}" for name, why in wrong.items()]
    if not lines:
        return ["**No size has enough readings.**", "", *notes]
    for name, a, b in ((FURTHER, 1, 8), (CONFIRMED, 8, 16), (OTHER, 8, 16)):
        each = [(x[b][0] - x[a][0]) / (b - a) for x in of[name].values() if a in x and b in x]
        if each:
            notes.append(f"- **Each of the tokens {a + 1} to {b} needs {with_range(each, 3)} J of the chip** ({name}).")
    for n in PROGRAMS[OTHER][1]:
        change = [100 * (x[n][0] / of[CONFIRMED][i][n][0] - 1) for i, x in of[OTHER].items() if n in x and n in of[CONFIRMED].get(i, {})]
        if change:
            notes.append(f"- **4 rows instead of 2, with {n} tokens:** the energy of the chip changes by {with_range(change)}% in the same round. It is "
                         f"lower in {sum(x < 0 for x in change)} of {len(change)} rounds.")
    return ["| Program | Tokens | Chip, W | Graphics unit, W | Cores, W | Joules of a pass, chip | Joules, graphics unit | Readings |",
            "|---" * 8 + "|", *lines, "", *notes,
            f"- **How sure this is:** in brackets stand the lowest and the highest round. Each round has only two or three readings for a size, so a "
            f"difference between the two shapes counts as shown only if all {ROUNDS} rounds agree on it.",
            "- **How it was read:** a reading is the average of about a second, and only those count that lie completely within the passes of one size. "
            f"A size needs at least {READINGS} of them. The joules are the mean watts, times the mean time of a pass. The RAM is not included.",
            "- **No limit was fixed for these values.** The verdicts above go by time alone."]


def normal_value(rounds, probe):
    """After every timed run, the harness checks how long its passes of 4 tokens took, see check_passes() in bench.py. The patches make them
    shorter, so slow memory would stay unseen unless a setup with them gets a normal value of its own. Patch 0001 changes nothing here."""
    ms = statistics.median(low[4] for low in by_round(rounds, bench.lowest).values())
    return [f"- **{ms:.1f} ms with patches 0002 and 0003,** in the lowest eighth of the passes. The probe with the official engine took {probe:.1f} ms.",
            f"- So the normal value of a server with these two patches is about {ms / probe:.3f} times that of the same helper in the official engine. "
            "What it is for: results\\own-builds\\plan.md."]


# ---------------------------------------------------------------- the hot laptop, E109

def hot(s, size):
    """All blocks in one program, so that the model stays loaded and the RAM hardly rests. size: passes in a block."""
    try:
        counters = ram_clock.Counters()  # first of all, because without them the test would say nothing
    except (SystemExit, OSError) as e:
        raise passes.Ended(f"the counters of the RAM cannot be read: {e}") from None
    with contextlib.closing(gpu_sensors.GpuSensors()) as gpu:
        check_memory(s, {**passes.COOL, "cooldown_limit_s": 12})  # no waiting for a cool laptop. After 12 s of rest, even hot RAM is fast enough
        order = WARM_UP + BLOCKS
        print(f"{datetime.now():%H:%M:%S} {len(order)} blocks of {size} passes, one right after the other", flush=True)
        proc, files = s.start("blocks", passes.bench_cmd(",".join(map(str, order)), size), TWO_ROWS)
        with Meters(proc, files[1], gpu, counters) as meters:
            try:
                s.finish(proc, files, limit=60 * HOT_MINUTES)
                passes.ready()
            finally:  # after an early end, the finished blocks are reported as well
                save_readings(s, meters)
                report_blocks(s, meters, "this was only a trial" if size < BLOCK else None, *(f.read_text(encoding="utf-8") for f in files))


def save_readings(s, meters):
    """Every reading of the RAM, in the form that "ram_clock.py show" understands, and when each block began, by the clock in conditions.csv."""
    (s.folder / "begins.json").write_text(json.dumps(meters.begins), encoding="utf-8")
    with gzip.open(s.folder / "ram-blocks.csv.gz", "wt", encoding="utf-8", newline="\n") as f:
        f.write(",".join(ram_clock.HEAD) + "\n")
        f.writelines(ram_clock.line(reading) for _, reading in meters.traffic)


COLUMNS = {"ms": ("ms per pass", ".1f"), "median_ms": ("Median", ".1f"), "gb": ("GB of a pass", ".2f"), "gbs": ("GB/s", ".1f"),
           "slow": ("Slow readings", ".0%"), "chip_w": ("Chip, W", ".1f"), "gpu_w": ("Graphics unit, W", ".1f"), "cores_w": ("Cores, W", ".1f"),
           "chip_j": ("Joules of a pass, chip", ".2f"), "gpu_j": ("Joules, graphics unit", ".2f"), "mhz": ("Clock, MHz", ".0f"), "tzs1": ("TZS1", ".0f")}


def window(s, meters, begin, ms, start, end):
    """The passes that lie completely between two seconds of a block, and what the meters showed meanwhile. For COLUMNS."""
    inside = [x for x, over in zip(ms, itertools.accumulate(ms)) if over - x >= 1000 * start and over <= 1000 * end]
    a, b = begin + start, begin + end
    gbs, readings = meters.gbs(a, b), meters.watts(a, b)
    (chip_w, gpu_w, cores_w), (chip_j, gpu_j, _) = mean_watts(readings), joules(readings, inside)
    return {"ms": average(inside), "median_ms": passes.middle(inside), "gb": average(gbs) * average(inside) / 1000, "gbs": average(gbs),
            "slow": slow_share(gbs), "chip_w": chip_w, "gpu_w": gpu_w, "cores_w": cores_w, "chip_j": chip_j, "gpu_j": gpu_j,
            "mhz": s.during("gpu_mhz", a, b), "tzs1": s.during("tzs1_c", a, b)}


def block(s, meters, begin, tokens, ms):
    """A finished block: its start, its end, the parts of its end and all of its full minutes."""
    length = sum(ms) / 1000
    end = min(END_S, length)
    return {"tokens": tokens, "begin": begin, "length": length, "start": window(s, meters, begin, ms, *START_S),
            "end": window(s, meters, begin, ms, length - end, length),
            "parts": [window(s, meters, begin, ms, length - end * (PARTS - k) / PARTS, length - end * (PARTS - 1 - k) / PARTS) for k in range(PARTS)],
            "minutes": [window(s, meters, begin, ms, 60 * m, 60 * m + 60) for m in range(int(length // 60))]}


def report_blocks(s, meters, problem, out, log):
    done = [json.loads(x) for x in out.splitlines() if x.startswith("{") and x.endswith("}")]
    blocks = [block(s, meters, meters.begins[k], r["n_prompt"], [ns / 1e6 for ns in r["samples_ns"]]) for k, r in enumerate(done, 1)
              if k in meters.begins]
    (s.folder / "hot.json").write_text(json.dumps(blocks, indent=1), encoding="utf-8")
    if passes.silent(TWO_ROWS, log):
        problem = f"the log does not confirm {', '.join(passes.silent(TWO_ROWS, log))}"
    elif meters.problem:
        problem = f"the meters stopped: {meters.problem}"
    if blocks:
        rests = [b["begin"] - a["begin"] - a["length"] for a, b in zip(blocks, blocks[1:])]
        s.save(f"E109: the last {END_S} s of each block", [*blocks_table(blocks, "end"), "",
               f"Means, except for the column Median. GB/s: read and written together. Slow readings: {ram_clock.SLOW[0]} to {ram_clock.SLOW[1]} GB/s. If the "
               "clock was lower in some blocks, conditions.csv names the reasons."])
        s.save(f"E109: the start of each block, seconds {START_S[0]} to {START_S[1]}", [*blocks_table(blocks, "start"), "",
               f"Between two blocks lay {min(rests, default=0):.1f} to {max(rests, default=0):.1f} s, with one pass that does not count. After such a rest, "
               "even hot RAM is fast for some seconds, so they are left out."])
        s.save("E109: minute by minute", minutes_table(blocks))
    s.save("E109: what a token above 8 costs on the hot laptop", judge_blocks(blocks[len(WARM_UP):], problem))


def blocks_table(blocks, part):
    heads = ["Block", "Tokens", *(head for head, _ in COLUMNS.values())]
    return [f"| {' | '.join(heads)} |", "|---" * len(heads) + "|",
            *[f"| {name} | {b['tokens']} | {' | '.join(format(b[part][key], digits) for key, (_, digits) in COLUMNS.items())} |"
              for name, b in zip(NAMES, blocks)]]


def minutes_table(blocks):
    """Shows how fast the passes follow a change of block."""
    most = max(len(b["minutes"]) for b in blocks)
    lines = [f"| {' | '.join(['Block', 'Tokens', *(f'Minute {m + 1}' for m in range(most))])} |", "|---" * (most + 2) + "|"]
    for name, b in zip(NAMES, blocks):
        cells = [f"{x['ms']:.1f} ms, {x['tzs1']:.0f} °C" for x in b["minutes"]]
        lines.append(f"| {' | '.join([str(name), str(b['tokens']), *cells, *[''] * (most - len(cells))])} |")
    return lines


def each_token(blocks, key, part=lambda b: b["end"]):
    """What a token above 8 adds to a value at the end of a block, for every block of 16 tokens. It is compared with the mean of the two blocks
    beside it, because the laptop may still get hotter."""
    at = [part(b)[key] for b in blocks]
    return [(at[i] - (at[i - 1] + at[i + 1]) / 2) / 8 for i in range(1, len(at) - 1) if blocks[i]["tokens"] == 16]


def at_changes(blocks, part):
    """What a token above 8 costs in ms after each change of block: part(block) against the end of the block before, whose heat the laptop still
    has. The short rest between them favours both sizes, and the changes go up as often as down, so at the mean it cancels out."""
    return [(part(b)["ms"] - a["end"]["ms"]) / (b["tokens"] - a["tokens"]) for a, b in zip(blocks, blocks[1:])]


def judge_blocks(blocks, problem):
    if not problem and len(blocks) < len(BLOCKS):
        problem = f"only {len(blocks)} of {len(BLOCKS)} blocks are complete"
    end, start = each_token(blocks, "ms"), at_changes(blocks, lambda b: b["start"])
    if not end:
        return [f"**No verdict,** because {problem}."]
    minutes = [statistics.mean(at_changes(blocks, lambda b: b["minutes"][m])) for m in range(min(len(b["minutes"]) for b in blocks))]
    chip, gpu, gb = (each_token(blocks, key) for key in ("chip_j", "gpu_j", "gb"))
    of = {n: [b["end"] for b in blocks if b["tokens"] == n] for n in (8, 16)}
    late, early = statistics.mean(end), statistics.mean(start)
    parts = [statistics.mean(each_token(blocks, "ms", lambda b: b["parts"][k])) for k in range(PARTS)]
    at_once = min(max(0.0, 1000 * statistics.mean(gb) / average([x["gbs"] for x in of[8]])), max(late, 0.0))  # what its bytes take. It does not grow
    in_the_end = {model: at_once + (late - at_once) / share for model, share in SHOWS.items()}
    lines = [f"- **At the end of the blocks, each token above 8 costs {with_range(end, 2, statistics.mean)} ms.** Each block of 16 tokens is compared "
             f"with the mean of the two beside it. By the median pass instead of the mean one, it is {statistics.mean(each_token(blocks, 'median_ms')):.2f} "
             f"ms. In the {PARTS} parts of this end: {', '.join(f'{x:.2f}' for x in parts)} ms.",
             "- **In still longer texts, it may cost more:** " + " and ".join(f"{x:.2f} ms by model {model}" for model, x in in_the_end.items())
             + f", because blocks of this length show about {' or '.join(f'{share:.0%}' for share in SHOWS.values())} of what heat does "
             f"(results\\heat\\budget.md). The bytes of a token take {at_once:.2f} ms from the start, and this part does not grow.",
             f"- **At the start, it costs {with_range(start, 2, statistics.mean)} ms.** The start of each block is compared with the end of the one before, whose heat "
             "the laptop still has. So this is the cost without the additional heat.",
             f"- **By full minutes since the change of block:** {', '.join(f'{x:.2f}' for x in minutes)} ms. If this still grows in the last minutes, the heat "
             "has not had its full effect, and longer blocks would show a higher cost.",
             f"- **Each token above 8 needs {with_range(chip, 2, statistics.mean)} J of the chip,** {with_range(gpu, 2, statistics.mean)} J of that in the graphics "
             f"unit. It moves {1000 * statistics.mean(gb):.0f} MB.",
             *[f"- **A pass of {n} tokens** takes {with_range([x['ms'] for x in of[n]], 1, statistics.mean)} ms at the end of a block. Predicted: "
               f"{HOT_PREDICTED[n]} ms." for n in (8, 16)],
             f"- **Was the RAM slow?** With 8 tokens, it delivered {average([x['gbs'] for x in of[8]]):.1f} GB/s, and {average([x['slow'] for x in of[8]]):.0%} of "
             "the readings were slow. If most of them were neither slow nor below that, the laptop was not hot, and this test says nothing about long texts.",
             "- **Not in these passes:** scoring more than one token and the processor's part of N10 (about 0.7 ms for each token above 8, calculated), "
             "the attention to a longer text, and the cost of branches themselves."]
    if problem:
        return [*lines, f"- **No verdict,** because {problem}."]
    differ = (f"**Start and end differ:** {early:.2f} ms without the additional heat, {late:.2f} ms with it." if abs(late - early) > DIFFER_MS
              else f"Start and end agree within {DIFFER_MS} ms, so the additional heat costs little in blocks of this length.")
    good = [model for model, x in in_the_end.items() if x <= ALLOWED_MS]
    word, why = (("Not passed", "At the end of the blocks, it costs more.") if late > ALLOWED_MS else
                 ("Passed", "It costs less, by both models also in the end.") if len(good) == len(SHOWS) else
                 ("Open", "At the end of the blocks, it costs less, but in the end " + (
                     f"only by model {' and '.join(good)}. E108 tells which model is closer." if good else "by neither model.")))
    return [*lines, f"- **{word}.** The limit is {ALLOWED_MS} ms for each token above 8. {why} {differ}"]


def main():
    what = " ".join(sys.argv[1:])
    if what in ("hot", "trial"):
        with passes.session(f"tokens-{what}", HOT_MINUTES) as s:
            hot(s, BLOCK if what == "hot" else TRIAL)
    elif what:
        raise SystemExit(__doc__)
    else:
        with passes.session("tokens", MINUTES) as s:
            time_tokens(s, check_memory(s))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (passes.Ended, bench.RunError) as e:
        raise SystemExit(str(e))
