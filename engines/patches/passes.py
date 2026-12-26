r"""Short tests of the RAM and of our patches, pass by pass. A diagnosis, never a published speed.

Without a build:
    python -B engines\patches\passes.py ram-py    the practical limit of the RAM                      2 minutes, plus cooling
    python -B engines\patches\passes.py ram-long  does the RAM get slower when it is hot?             10 minutes, plus cooling

After a build with build.cmd:
    python -B engines\patches\passes.py break     shapes, then state, then confirm with the best      about 8 minutes, 12 at most
                                                  shape. Left out if no shape saves 2%. "break 15" allows 15 minutes
    python -B engines\patches\passes.py tiny      patch 0002: larger groups for the 48 matrices       1 minute
                                                  with only 32 rows, together with the shape that was
                                                  chosen last. After break, before check
    python -B engines\patches\passes.py check     are the results still right? With what break and    unknown, 110 minutes at most
                                                  tiny chose last. Both also take NAME=VALUE ... instead
    python -B engines\patches\passes.py helper    does the shape that was chosen last make guessing   under 2 minutes
                                                  slower? Also takes NAME=VALUE ... instead
    python -B engines\patches\passes.py more      three further shapes against the one chosen last    3 minutes

    python -B engines\patches\passes.py shapes    patch 0002: which shape reads fastest?              3 minutes
    python -B engines\patches\passes.py state     patch 0003: the state goes straight into the cache  2 minutes
    python -B engines\patches\passes.py confirm GGML_VK_RM_KQ_INT=2 ...   the best shape again        2 minutes
    python -B engines\patches\passes.py limit     patch 0001: passes of 9 to 32 tokens                6 minutes
    python -B engines\patches\passes.py ram       ram-py again, with the compiled reader              2 minutes, plus cooling

To end a running test within seconds, from anywhere:
    python -B engines\patches\passes.py stop

No test asks anything. Each one holds the engine lock and saves everything in results\patches\<time>-<test>\. If it ends early, its
finished parts stay there. The RAM tests first wait until the laptop is as cool as for a benchmark, 10 minutes at most, break
only 1 minute. The patches are compared with a control that takes turns with the variants: the same DLL without the switches (in
tiny, only without its own switch, in more, with the shape chosen last). The harness in bench\ confirms what looks good here.
Predictions and limits: research\round-anatomy.md, section 6.
"""
import _thread
import contextlib
import csv
import ctypes
import datetime as dt
import json
import os
import re
import signal
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench"))
import bench  # noqa: E402
import gpu_sensors  # noqa: E402
import winsys  # noqa: E402

RESULTS = ROOT / "results" / "patches"
STOP = "STOP"  # while a file with this name lies in results\patches\, a running test ends and none starts
OFFICIAL, PATCHED = "engines/llama.cpp-b13683-vulkan", "engines/llama.cpp-b13683-own"
READERS = {"ram-py": ["engines/ov-export/venv/Scripts/python.exe", "-I", "-B", "engines/patches/ram_read.py"],  # the Python with numpy
           "ram": ["engines/src/ram-read/ram-read.exe"]}
COOL = {"start_temp_c": {"TZS0": 52, "TZS1": 45}, "start_load_pct": 5, "cooldown_limit_s": 600}  # the harness's rule, less patient
CHECK = "engines/build/b13683/t/test-backend-ops.exe"
MODEL = "models/gguf/Qwen3.5-9B-Q4_K_M.gguf"
PASS_GB = 5.097      # weights that one pass reads
THEORY = 41.6        # GB/s of one DDR5-5200 stick
LIMIT_S = 180        # per process

# What llama.cpp's own check compares, with the minutes that each part may take: the delta-net step, matrix steps in the formats of the
# 9B and its helper, and matrix steps that are merged with the small steps after them, as the engine does it with most of the 9B's.
FORMATS = ["-p", "type_a=(q4_K|q5_K|q6_K|q8_0|q4_0)"]
MERGED = ["-o", "MUL_MAT_ADD,MUL_MAT_EPILOGUE,MUL_MAT_BRANCHES", *FORMATS]
CHECKED = {"states": (15, ["-o", "GATED_DELTA_NET,GATED_DELTA_NET_CACHE_FUSION"]),
           "sizes": (10, None),  # the real sizes, see below
           "sizes-1": (10, None),  # the same with 1 token, which other programs compute
           "matrices": (15, ["-o", "MUL_MAT", *FORMATS]),
           "merged": (10, MERGED),
           "merged-large": (10, MERGED)}  # again with larger groups for up to MERGED_ROWS rows, if they are on, but for fewer rows
MERGED_ROWS = 2048  # the cases for merged steps have 64 to 2048

# The matrices in their real sizes, (format, rows, columns), checked with 8 tokens and with 1. 16384 rows stand in for the word tables with 248320 and
# 98304: above the limit for larger groups, every number of rows runs the same program. The helpers' sizes come with how often each occurs
# in one guess of our DFlash and of DFlux. A short word table is six times 16384 rows.
SIZES = [("q8_0", 32, 4096), ("q4_K", 1024, 4096), ("q6_K", 1024, 4096), ("q4_K", 4096, 4096), ("q5_K", 4096, 4096), ("q4_K", 4096, 12288),
         ("q6_K", 4096, 12288), ("q4_K", 8192, 4096), ("q5_K", 8192, 4096), ("q4_K", 12288, 4096), ("q6_K", 16384, 4096)]
HELPERS = {("q4_0", 1024, 4096): (12, 20), ("q4_0", 4096, 4096): (12, 10), ("q4_0", 4096, 12288): (6, 5), ("q4_0", 12288, 4096): (12, 10),
           ("q4_0", 4096, 32768): (1, 0), ("q4_0", 4096, 20480): (0, 1), ("q4_0", 16384, 4096): (6, 6)}
HELPER_NAMES = "our DFlash", "DFlux"
FORMAT_NUMBERS, MUL_MAT = {"q4_0": 2, "q8_0": 8, "q4_K": 12, "q5_K": 13, "q6_K": 14}, 28  # in ggml.h of b13683
HARMLESS_MS = 1.0  # a guess may take this much longer
STATE = {"GGML_VK_GDN_DIRECT_STATE": "1"}
CHECK_WITH = {**STATE, "GGML_VK_MMV_MAX_COLS": "32"}  # plus a shape
ANY_SHAPE = {"GGML_VK_RM_KQ_INT": "2"}  # if none was chosen

# Each run tries one shape for passes of 8 tokens and one for 1 token. Every switch acts on only one of the two.
FOR_8 = {"GGML_VK_RM_KQ_INT", "GGML_VK_RM_STDQ_INT", "GGML_VK_MMVQ_SUBGROUP", "GGML_VK_MMVQ_LARGE_M"}  # integer programs
FOR_1 = {"GGML_VK_RM_KQ", "GGML_VK_RM_STDQ", "GGML_VK_MMV_LARGE_M"}  # float programs
SHAPES = [
    ("2 rows; 1 token: large groups up to 12288 rows", {"GGML_VK_RM_KQ_INT": "2", "GGML_VK_MMV_LARGE_M": "12288"}),
    ("4 rows; 1 token: 4 rows", {"GGML_VK_RM_KQ_INT": "4", "GGML_VK_RM_KQ": "4"}),
    ("16 per thread; 1 token: 1 row", {"GGML_VK_MMVQ_SUBGROUP": "16", "GGML_VK_RM_KQ": "1"}),
    ("2 rows, 16 per thread; 1 token: large groups everywhere",
     {"GGML_VK_RM_KQ_INT": "2", "GGML_VK_MMVQ_SUBGROUP": "16", "GGML_VK_MMV_LARGE_M": "300000"}),
    ("large groups up to 32 rows", {"GGML_VK_MMVQ_LARGE_M": "32"}),
    ("large groups up to 12288 rows", {"GGML_VK_MMVQ_LARGE_M": "12288"}),
    ("2 rows, large groups up to 12288 rows", {"GGML_VK_RM_KQ_INT": "2", "GGML_VK_MMVQ_LARGE_M": "12288"}),
]
# The 48 matrices with only 32 rows, two in each delta-net layer. Their few groups leave most of the GPU idle, larger ones use more of it.
TINY = {"GGML_VK_MMVQ_LARGE_M": "32"}
TINY_STEP, TINY_COUNT = "q8_0 m=32 ", 48  # in the GPU log, per pass
TINY_SAVES_MS = 0.8
# Thought of after the first results of E036, so they are a test of their own. Each one changes the shape chosen last.
MORE = [("4 rows", {"GGML_VK_RM_KQ_INT": "4"}), ("16 per thread", {"GGML_VK_MMVQ_SUBGROUP": "16"}),
        ("4 rows, 16 per thread", {"GGML_VK_RM_KQ_INT": "4", "GGML_VK_MMVQ_SUBGROUP": "16"})]
MORE_SAVES_PCT = 1.5
GPU_LOG = {"GGML_VK_PERF_LOGGER": "1", "GGML_VK_PERF_LOGGER_CONCURRENT": "1"}  # as in E031: steps that run at the same time get one time

SAVES_PCT = 2.0      # from here on, a shape gets the second test
SAME_PCT = 3.0       # our build without switches may differ this much from the official one
CONTROL = ("control", {}, PATCHED)


class Ended(Exception):
    """Why a test, or one of its programs, ended before its time."""


@contextlib.contextmanager
def session(name, minutes=None):
    """The engine lock, the folder and the sensors of one test, and its end: by itself, by STOP, by Ctrl+C or after so many minutes."""
    if (RESULTS / STOP).exists():
        raise Ended(f"refused: results\\patches\\{STOP} exists. Delete it first")
    ready()
    signal.signal(signal.SIGINT, signal.default_int_handler)  # a background process may have inherited "ignore"
    ctypes.windll.kernel32.SetErrorMode(0x8003)  # no error windows that wait for a click, also for the programs started here
    with bench.engine_lock(f"short test, passes.py {name}"):
        s = Session(name, minutes)
        try:
            yield s
        except (KeyboardInterrupt, Ended, bench.RunError) as e:
            reason = s.why or str(e) or "Ctrl+C"
            s.save("Ended early", [f"**Reason:** {reason}", "", "What is above was finished before. A part without all its runs says so."])
            raise Ended(f"ended early: {reason}") from None
        finally:
            s.close()


def ready():
    if winsys.laptop()["lid"] == "closed":
        raise Ended("the lid is closed")
    if not winsys.on_ac():
        raise Ended("the charger is not connected")


class Session:
    def __init__(self, name, minutes):
        self.name, self.minutes, self.why, self.step = name, minutes, None, "start"
        self.folder = RESULTS / f"{dt.datetime.now():%Y-%m-%d-%H%M}-{name}"
        self.folder.mkdir(parents=True)
        self.clean, self.over, self.sensors, self.parts, self.running = bench.Sanitizer(), threading.Event(), [], [], []
        self.end = time.monotonic() + 60 * minutes if minutes else float("inf")
        self.threads = [threading.Thread(target=work, daemon=True) for work in (self._watch, self._sample)]
        for thread in self.threads:
            thread.start()

    def close(self):
        self.over.set()
        for proc in self.running:
            proc.stop()
        for thread in self.threads:
            thread.join(5)
        if self.sensors:
            with open(self.folder / "conditions.csv", "w", newline="", encoding="utf-8") as f:
                out = csv.DictWriter(f, self.sensors[0])
                out.writeheader()
                out.writerows(self.sensors)

    def _watch(self):
        """Raises KeyboardInterrupt in the main thread when the test has to end."""
        while not self.over.wait(0.5):
            if (RESULTS / STOP).exists():
                self.why = "somebody asked for it"
            elif time.monotonic() > self.end:
                self.why = f"its {self.minutes:g} minutes were over"
            if self.why:
                _thread.interrupt_main()
                return

    def _sample(self):
        gpu, counters = gpu_sensors.GpuSensors(), winsys.Counters()
        while not self.over.wait(1):
            g, c, laptop = gpu.read(), counters.read(), winsys.laptop()
            zones = c.get("thermal_c", {})
            self.sensors.append({"unix_time": round(time.time(), 2), "clock": round(time.perf_counter(), 2), "step": self.step,
                                 "lid": laptop["lid"], "tzs0_c": zones.get("TZS0"), "tzs1_c": zones.get("TZS1"),
                                 "gpu_mhz": g.get("gpu_mhz"), "gpu_limited_by": " + ".join(g.get("gpu_limited_by", [])),
                                 "cpu_mhz": c.get("loaded_mhz"), "chip_w": g.get("package_w"), "user": laptop["user"]})
        gpu.close()
        counters.close()

    def tzs1(self, step):
        return max((s["tzs1_c"] for s in self.sensors if s["step"] == step and s["tzs1_c"]), default=None)

    def during(self, key, start, end):
        """The median of a sensor between two times of time.perf_counter()."""
        return middle([s[key] for s in self.sensors if start <= s["clock"] <= end and s[key] is not None])

    def start(self, step, cmd, extra=None, folder="."):
        """Starts a program inside a folder of the project, with its output in the folder of this test."""
        self.step = step
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(bench.ENV_PREFIXES)}
        files = [self.folder / f"{step}.{kind}" for kind in ("out", "log")]
        with open(files[0], "wb") as out, open(files[1], "wb") as log:
            proc = winsys.Proc([str(ROOT / cmd[0]), *cmd[1:]], out, log, {**env, **(extra or {})}, str(ROOT / folder))
        self.running.append(proc)
        return proc, files

    def finish(self, proc, files, limit=LIMIT_S, must_pass=True):
        """Waits for the program and returns its output and its log."""
        end, code, texts = time.monotonic() + limit, None, []
        try:
            while code is None and time.monotonic() < end:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    code = proc.popen.wait(0.5)
        finally:
            proc.stop()
            for f in files:
                texts.append(f.read_text("utf-8", "replace"))
                f.write_text(self.clean(texts[-1]), encoding="utf-8", newline="\n")  # without paths and names of this computer
        if code != 0 and must_pass:
            what = f"stopped after {limit} s" if code is None else f"exit code {code}"
            raise Ended(f"{files[0].stem} failed, {what}: {self.clean(texts[1][-600:]).strip()}")
        return texts

    def save(self, title, lines):
        """Adds a part to the summary and writes the file again, so that an early end loses nothing."""
        self.parts += [f"## {title}", "", *lines, ""]
        head = [f"# passes.py {self.name}", "", f"{dt.datetime.now():%Y-%m-%d %H:%M}, one 32 GB RAM stick, llama.cpp b13683. A diagnosis, "
                "not a speed result.", ""]
        (self.folder / "summary.md").write_text("\n".join(head + self.parts), encoding="utf-8", newline="\n")
        print("\n".join(["", f"## {title}", "", *lines, ""]), flush=True)


def bench_cmd(sizes, reps, folder=PATCHED, written=0):
    return [f"{folder}/llama-bench.exe", "-m", MODEL, "-dev", "Vulkan0", "-ngl", "99", "-o", "jsonl", "--offline", "--progress", "-v",
            "-p", sizes, "-n", str(written), "-r", str(reps)]


def samples(text):
    """{tokens read per repetition: [milliseconds, ...]}, with 0 for repetitions that only write."""
    return {r["n_prompt"]: [ns / 1e6 for ns in r["samples_ns"]] for r in map(json.loads, filter(lambda x: x.startswith("{"), text.splitlines()))}


def middle(values):
    return statistics.median(values) if values else float("nan")


def silent(extra, log):
    """The switches that the log does not confirm."""
    return [f"{k}={v}" for k, v in extra.items() if f"ggml_vulkan: {k}={v}\n" not in log.replace("\r", "")]


def text(extra):
    return " ".join(f"{k}={v}" for k, v in extra.items())


# ---------------------------------------------------------------- the patches

def compare(s, name, title, runs, sizes, reps, judge=lambda rows, complete: []):
    """Runs (label, switches, folder) one after the other. A run without switches is a control. Every other run is compared with the
    mean of the controls right before and after it, because warming up slows all of them. A variant that fails is noted, and the test
    goes on. If a control fails, it ends."""
    rows, counts = [], [int(n) for n in sizes.split(",")]
    try:
        for i, (label, extra, folder) in enumerate(runs):
            step, ms, problem = f"{name}-{i + 1:02d}", {}, None
            print(f"{dt.datetime.now():%H:%M:%S} {step} {label}", flush=True)
            try:
                out, log = s.finish(*s.start(step, bench_cmd(sizes, reps, folder), extra))
                if silent(extra, log):
                    raise Ended(f"the log does not confirm {', '.join(silent(extra, log))}")
                ms = {n: statistics.median(times) for n, times in samples(out).items()}
                if set(ms) != set(counts):
                    raise Ended("times are missing")
            except Ended as e:
                if not extra:
                    raise
                ms, problem = {}, str(e)
                print(f"  failed: {problem}", flush=True)
            ready()  # if the lid was closed or the charger pulled out meanwhile, this run does not count
            rows.append({"label": label, "extra": extra, "control": not extra and folder == PATCHED, "ms": ms, "tzs1": s.tzs1(step),
                         "problem": problem})
    finally:
        complete = len(rows) == len(runs)
        s.save(title, [*table(rows, counts), *([] if complete else ["", f"**Only {len(rows)} of {len(runs)} runs.**"]), "",
                       *judge(rows, complete)])
    return rows


def against(rows, i, n):
    """How many milliseconds, and how many percent, a pass of n tokens takes more than in the controls right before and after it."""
    beside = [next((r["ms"][n] for r in part if r["control"]), None) for part in (reversed(rows[:i]), rows[i + 1:])]
    beside = [ms for ms in beside if ms]
    if not beside or n not in rows[i]["ms"]:
        return None
    other = statistics.mean(beside)
    return rows[i]["ms"][n] - other, 100 * (rows[i]["ms"][n] / other - 1)


def table(rows, counts):
    head = "| Run | " + " | ".join(f"{n} token{'s' if n > 1 else ''}, ms | against control" for n in counts) + " | TZS1 |"
    lines = [head, "|---" * (head.count("|") - 1) + "|"]
    for i, r in enumerate(rows):
        cells = []
        for n in counts:
            change = against(rows, i, n)
            cells += [f"{r['ms'][n]:.1f}" if n in r["ms"] else "failed", f"{change[1]:+.1f}%" if change else ""]
        lines.append(f"| {r['label']} | " + " | ".join(cells) + f" | {r['tzs1']} |")
    failed = [f"- **{r['label']}** failed: {' '.join(r['problem'].split())}" for r in rows if r["problem"]]
    return [*lines, "", "Control rows show how much two identical runs differ. A variant counts only if it differs by clearly more.",
            *([""] if failed else []), *failed]


def fastest(rows, group, n):
    """(percent, label, switches) of the run that is fastest with n tokens, among those with a switch of this group."""
    found = []
    for i, r in enumerate(rows):
        change, switches = against(rows, i, n), {k: v for k, v in r["extra"].items() if k in group}
        if change and switches:
            found.append((change[1], r["label"], switches))
    return min(found, key=lambda x: x[0], default=None)


def choose(rows):
    """The switches for the second test, or {} if it is left out. The rule was fixed before the first run: with 8 tokens, the shape that
    is fastest against its controls, if it saves at least 2%. The best shape for 1 token comes along, if it saves 2% there as well."""
    best = [fastest(rows, group, n) for group, n in ((FOR_8, 8), (FOR_1, 1))]
    good = [x[2] if x and x[0] <= -SAVES_PCT else {} for x in best]
    return {**good[0], **good[1]} if good[0] else {}


def judge_shapes(rows, complete):
    if not complete:
        return ["**No choice,** because runs are missing."]
    lines = [f"- **The official build against ours without switches:** {against(rows, 0, 1)[1]:+.1f}% with 1 token, "
             f"{against(rows, 0, 8)[1]:+.1f}% with 8. Up to {SAME_PCT:g}% is allowed."]
    if max(abs(against(rows, 0, n)[1]) for n in (1, 8)) > SAME_PCT:
        lines.append("- **That is too much.** The shapes can still be compared with each other, but not with the official build.")
    for group, n in ((FOR_8, 8), (FOR_1, 1)):
        best = fastest(rows, group, n)
        lines.append(f"- **Fastest with {n} token{'s' if n > 1 else ''}:** " + (f"{best[1]}, {best[0]:+.1f}%, `{text(best[2])}`." if best else "none."))
    chosen = choose(rows)
    return lines + [f"- **Gets the second test:** `{text(chosen)}`." if chosen else
                    f"- **No second test,** because no shape saves {SAVES_PCT:g}% with 8 tokens."]


def judge_pairs(needed, unit):
    """The limits of E036 and E037: with 8 tokens, shorter in every pair, and on average by at least so much."""
    def judge(rows, complete):
        found = [against(rows, i, 8) for i, r in enumerate(rows) if r["extra"]]
        if not complete or None in found:
            return ["**No verdict,** because runs are missing or failed."]
        ms, percent = (statistics.mean(x[k] for x in found) for k in (0, 1))
        shorter = sum(x[0] < 0 for x in found)
        passed = -(percent if unit == "%" else ms) >= needed and shorter == len(found)
        return [f"**{'Passed' if passed else 'Not passed'}.** A pass of 8 tokens takes {ms:+.1f} ms ({percent:+.1f}%) on average, and it is "
                f"shorter in {shorter} of {len(found)} pairs. Needed: at least {needed}{unit} less, and shorter in every pair."]
    return judge


def shapes(s):
    runs = [("official DLL", {}, OFFICIAL), CONTROL]
    for i, (label, extra) in enumerate(SHAPES):
        runs.append((label, extra, PATCHED))
        if i % 2 or i == len(SHAPES) - 1:
            runs.append(CONTROL)
    chosen = choose(compare(s, "shapes", "Patch 0002: shapes of the few-token programs", runs, "1,8", 12, judge_shapes))
    (s.folder / "choice.json").write_text(json.dumps(chosen), encoding="utf-8")
    return chosen


def state(s):
    direct = ("state straight into the cache", STATE, PATCHED)
    compare(s, "state", "Patch 0003: the state goes straight into the cache", [CONTROL, direct] * 4 + [CONTROL], "1,8", 20, judge_pairs(2, " ms"))


def confirm(s, extra):
    compare(s, "confirm", f"Patch 0002 again: {text(extra)}", [CONTROL, (text(extra), extra, PATCHED)] * 4 + [CONTROL], "1,8", 20,
            judge_pairs(3, "%"))


def limit(s):
    runs = [(f"limit {n}", {"GGML_VK_MMV_MAX_COLS": str(n)}, PATCHED) for n in (16, 32, 32, 16)]
    compare(s, "limit", "Patch 0001: the limit for the few-token programs", [CONTROL, *runs, CONTROL, ("official DLL", {}, OFFICIAL)],
            "1,8,9,12,16,24,32,33", 8)


def short_break(minutes):
    """Everything that a break of about 10 minutes has room for."""
    with session("break", minutes) as s:
        cooled = bench.cool_down({**COOL, "cooldown_limit_s": 60})
        s.save("Start", [f"{bench.degrees(cooled['thermal_c'])}{', still warm' * cooled['warm']}{', laptop busy' * cooled['busy']}."])
        chosen = shapes(s)
        state(s)
        if chosen:
            confirm(s, chosen)
        s.save("Next", ["`passes.py check` compares the results with those of the processor. It is needed before any run in the harness."])


def last(file):
    """The switches that a test has chosen last: a shape in choice.json, larger groups in tiny.json."""
    found = sorted(RESULTS.glob(f"*/{file}"))
    return json.loads(found[-1].read_text(encoding="utf-8")) if found else {}


def tiny_ms(log):
    """How long the steps with the tiny matrices take in each pass, without the warm-up. A line of the GPU log reads
    "<step>, <step>: 17 x 83.2 us = 1415.5 us": 17 times, these steps ran at the same time, and that took 83.2 us on average."""
    passes = []
    for part in re.split(r"prompt run \d+/\d+", log)[1:]:
        lines = [(int(times) * steps.count(TINY_STEP), float(us))
                 for steps, times, us in re.findall(r"^(.*): (\d+) x \S+ us = (\S+) us", part, re.M)]
        if sum(n for n, _ in lines) != TINY_COUNT:
            raise Ended(f"a pass in the GPU log has {sum(n for n, _ in lines)} tiny matrices instead of {TINY_COUNT}")
        passes.append(sum(us for n, us in lines if n) / 1000)
    if not passes:
        raise Ended("the log shows no pass")
    return passes


def tiny(shape):
    """Larger groups for the tiny matrices, together with a shape. The GPU log slows every pass, and whole passes vary too much to show
    so little. So only the steps with these matrices count, and the small steps that run at the same time."""
    with session("tiny") as s:
        rows, runs = [], 7
        try:
            for i in range(runs):
                step, extra = f"tiny-{i + 1}", {**shape, **(TINY if i % 2 else {})}
                print(f"{dt.datetime.now():%H:%M:%S} {step} {text(extra)}", flush=True)
                out, log = s.finish(*s.start(step, bench_cmd("8", 5), {**extra, **GPU_LOG}))
                if silent(extra, log):
                    raise Ended(f"the log does not confirm {', '.join(silent(extra, log))}")
                ready()  # as in compare()
                rows.append({"control": not i % 2, "ms": {8: middle(tiny_ms(log))}, "pass": middle(samples(out).get(8)), "tzs1": s.tzs1(step)})
        finally:
            lines = ["| Run | Steps with the tiny matrices, ms | against control | Whole pass, ms | TZS1 |", "|---" * 5 + "|"]
            for i, r in enumerate(rows):
                change = against(rows, i, 8)
                lines.append(f"| {'control' if r['control'] else 'larger groups'} | {r['ms'][8]:.2f} | {f'{change[0]:+.2f}' if change else ''} | "
                             f"{r['pass']:.0f} | {r['tzs1']} |")
            s.save("Patch 0002: larger groups for the 48 tiny matrices, passes of 8 tokens",
                   [*lines, "", f"All runs with: `{text(shape) or 'no other switch'}`.", "", judge_tiny(s, rows, len(rows) == runs)])


def judge_tiny(s, rows, complete):
    if not complete:
        return "**No verdict,** because runs are missing."
    ms = statistics.mean(against(rows, i, 8)[0] for i, r in enumerate(rows) if not r["control"])
    (s.folder / "tiny.json").write_text(json.dumps(TINY if -ms >= TINY_SAVES_MS else {}), encoding="utf-8")
    return (f"**{'Passed' if -ms >= TINY_SAVES_MS else 'Not passed'}.** With larger groups, these steps take {ms:+.2f} ms per pass on average. "
            f"Needed: at least {TINY_SAVES_MS} ms less.")


def again(s, extra):
    """The second test of a shape on its own. Its verdict replaces the earlier choice, so that tiny, helper and check take the right one."""
    confirm(s, extra)
    verdict = next((x for x in s.parts if x.startswith(("**Passed.**", "**Not passed.**"))), None)
    if verdict:
        (s.folder / "choice.json").write_text(json.dumps(extra if verdict.startswith("**Passed") else {}), encoding="utf-8")


def turns(s, name, runs, cmd, times, folder="."):
    """For the tests that came later: runs (label, switches, is it a control) one after the other. The first failure ends the test, but the
    finished runs are in the list by then."""
    for i, (label, extra, control) in enumerate(runs):
        step = f"{name}-{i + 1:02d}"
        print(f"{dt.datetime.now():%H:%M:%S} {step} {label}", flush=True)
        out, log = s.finish(*s.start(step, cmd, extra, folder))
        if silent(extra, log):
            raise Ended(f"the log does not confirm {', '.join(silent(extra, log))}")
        ready()  # as in compare()
        yield {"label": label, "extra": extra, "control": control, "ms": times(out), "tzs1": s.tzs1(step)}


def size_name(kind, rows, columns):
    return f"{kind}_{rows}x{columns}"


def size_file(s, sizes, tokens=8):
    """Writes these sizes as cases for llama.cpp's own check. Each line has the number of the step, the format and size of its result, its
    parameters (none), then format, size and four zeros for both inputs, which stands for "stored without gaps", and a name."""
    lines = [f"{MUL_MAT} 0 {rows} {tokens} 1 1 0 2 {FORMAT_NUMBERS[kind]} {columns} {rows} 1 1 0 0 0 0 0 {columns} {tokens} 1 1 0 0 0 0 "
             f"{size_name(kind, rows, columns)}\n" for kind, rows, columns in sizes]
    file = s.folder / ("sizes.txt" if tokens == 8 else f"sizes-{tokens}.txt")
    file.write_text("".join(lines), encoding="utf-8", newline="\n")
    return str(file)


def guess_ms(out):
    """How long each size took, and what that makes for a guess of each helper."""
    found = {name: float(us) / 1000 for name, us in re.findall(r"MUL_MAT\(name=([^,]+),.* \d+ runs - +([\d.]+) us/run", out)}
    if set(found) != {size_name(*x) for x in HELPERS}:
        raise Ended(f"times are missing, only {len(found)} of {len(HELPERS)} sizes were found")
    return {**found, **{helper: sum(n[i] * found[size_name(*x)] for x, n in HELPERS.items()) for i, helper in enumerate(HELPER_NAMES)}}


def helper(s, extra):
    """The matrix steps of both helpers, one size after the other. The switches of patch 0002 go by the number of rows, so they change these
    matrices as well. llama-bench cannot load a helper without the 9B, and the harness shows only whole guesses."""
    rows, runs = [], [("control", {}, True), ("with the switches", extra, False)] * 2 + [("control", {}, True)]
    cmd = [CHECK, "perf", "-b", "Vulkan0", "--test-file", size_file(s, HELPERS)]
    try:
        for row in turns(s, "helper", runs, cmd, guess_ms, PATCHED):
            rows.append(row)
    finally:
        s.save("The helpers' matrices with 8 tokens, each size on its own",
               [*helper_table(rows), "", f"Switches: `{text(extra)}`.", "", judge_helper(rows, len(rows) == len(runs))])


def change_ms(rows, key):
    """What the variants take more than the controls beside them, on average."""
    return statistics.mean(against(rows, i, key)[0] for i, r in enumerate(rows) if not r["control"])


def helper_table(rows):
    if len(rows) < 2:
        return ["No pair is complete."]
    lines = ["| Matrix, rows x columns | In a guess of our DFlash, DFlux | Control, ms | Change, ms |", "|---" * 4 + "|"]
    for key in rows[0]["ms"]:
        often = next((f"{n[0]}, {n[1]} times" for x, n in HELPERS.items() if size_name(*x) == key), "**all of them together, calculated**")
        lines.append(f"| {key} | {often} | {middle([r['ms'][key] for r in rows if r['control']]):.2f} | {change_ms(rows, key):+.2f} |")
    return [*lines, "", f"TZS1: {', '.join(str(r['tzs1']) for r in rows)} °C."]


def judge_helper(rows, complete):
    if not complete:
        return "**No verdict,** because runs are missing."
    changes = [change_ms(rows, name) for name in HELPER_NAMES]
    return (f"**{'Harmless' if max(changes) <= HARMLESS_MS else 'Not harmless'}.** A guess takes "
            f"{' and '.join(f'{ms:+.1f} ms with {name}' for ms, name in zip(changes, HELPER_NAMES))}. Allowed: at most {HARMLESS_MS:g} ms more.")


def more(s, shape):
    """Further shapes, with the one chosen last as their control."""
    rows, best = [], ("the shape chosen last", shape, True)
    a, b, c = [(label, {**shape, **extra}, False) for label, extra in MORE]
    runs = [best, a, b, best, c, best, a, b, best, c, best]
    try:
        for row in turns(s, "more", runs, bench_cmd("8", 20), lambda out: {8: middle(samples(out).get(8))}):
            rows.append(row)
    finally:
        lines = ["| Run | 8 tokens, ms | Against the shape chosen last | TZS1 |", "|---" * 4 + "|"]
        for i, r in enumerate(rows):
            change = None if r["control"] else against(rows, i, 8)
            lines.append(f"| {r['label']} | {r['ms'][8]:.1f} | {f'{change[1]:+.1f}%' if change else ''} | {r['tzs1']} |")
        s.save("Patch 0002: further shapes", [*lines, "", f"Chosen last: `{text(shape)}`.", "", judge_more(rows, len(rows) == len(runs))])


def judge_more(rows, complete):
    """The fastest further shape gets the second test, if it is shorter in both pairs, and by enough on average."""
    if not complete:
        return "**No verdict,** because runs are missing."
    found = {}
    for i, r in enumerate(rows):
        if not r["control"]:
            found.setdefault(r["label"], []).append((against(rows, i, 8)[1], r["extra"]))
    label, pairs = min(found.items(), key=lambda x: statistics.mean(p for p, _ in x[1]))
    percent = statistics.mean(p for p, _ in pairs)
    good = percent <= -MORE_SAVES_PCT and all(p < 0 for p, _ in pairs)
    return f"**{label} is the fastest of them, {percent:+.1f}%.** " + (
        f"Next: `passes.py confirm {text(pairs[0][1])}`." if good else
        f"That is not enough, so the shape chosen last stays. Needed: at least {MORE_SAVES_PCT}% less, and shorter in both pairs.")


def alone(s, step, file, switches, seconds):
    """The check of the real sizes, every line of the file in a program of its own. Returns the output and the log of all of them together, and
    [passed, all], or None if one of them gave no usable result.

    Around every tensor, the check puts guards of 1024 numbers, which no step may change. It fills them with random numbers for its own cases, but not
    for cases from a file. There they hold what the driver left in this memory, such as the weights of an earlier case, and that may be NaN. The check
    counts a NaN in a guard as a failure ("[NONE] NaN at index"), although the matrix step ("[MUL_MAT]") is right. The memory of a new program holds only
    zeros. If a guard has a NaN all the same, nothing is judged: no case is repeated until it passes."""
    end, texts, counts = time.monotonic() + seconds, ([], []), []
    one = s.folder / f"{step}.txt"
    try:
        for i, line in enumerate(Path(file).read_text(encoding="utf-8").splitlines(), 1):
            one.write_text(f"{line}\n", encoding="utf-8", newline="\n")
            proc, files = s.start(f"{step}-{i:02d}", [CHECK, "test", "-b", "Vulkan0", "--test-file", str(one)], switches, PATCHED)
            result = s.finish(proc, files, max(1, end - time.monotonic()), False)
            for whole, text_, part in zip(texts, result, files):
                whole.append(text_)
                part.unlink()
            guard = re.search(r"\[NONE\] NaN", result[0])
            counts.append(None if guard else re.search(r"(\d+)/(\d+) tests passed", result[0]))
    finally:
        one.unlink(missing_ok=True)
        out, log = map("".join, texts)
        for kind, text_ in (("out", out), ("log", log)):
            (s.folder / f"{step}.{kind}").write_text(s.clean(text_), encoding="utf-8", newline="\n")
    return out, log, all(counts) and [str(sum(int(x[i]) for x in counts)) for i in (1, 2)]


def check(extra):
    """llama.cpp's own check: single steps on the GPU must give the same results as on the processor. First without the switches, then
    with them. The delta-net steps come first, because patch 0003 changes the most there."""
    larger = 0 < int(extra.get("GGML_VK_MMVQ_LARGE_M", 0)) < MERGED_ROWS
    parts = {k: v for k, v in CHECKED.items() if k != "merged-large" or larger}
    with session("check") as s:
        lines, found, logs, both = ["| Steps | Switches | Result | Minutes |", "|---|---|---|---|"], {}, "", (("without", {}), ("with", extra))
        try:
            for steps, (minutes, args) in parts.items():
                tokens = {"sizes": 8, "sizes-1": 1}.get(steps)
                file = size_file(s, [*SIZES, *HELPERS], tokens) if tokens else None
                for name, switches in both:
                    if steps == "merged-large" and switches:
                        switches = {**switches, "GGML_VK_MMVQ_LARGE_M": str(MERGED_ROWS)}
                    ready()
                    step, clock = f"{steps}-{name}", time.monotonic()
                    print(f"{dt.datetime.now():%H:%M:%S} {step}", flush=True)
                    # The program takes its DLLs from the folder in which it runs.
                    if file:
                        out, log, passed = alone(s, step, file, switches, 60 * minutes)
                    else:
                        out, log = s.finish(*s.start(step, [CHECK, "test", "-b", "Vulkan0", *args], switches, PATCHED), 60 * minutes, False)
                        passed = next(reversed(re.findall(r"(\d+)/(\d+) tests passed", out)), None)
                    out = re.sub(r"\x1b\[[0-9;]*m", "", out)
                    found[steps, name] = passed, set(re.findall(r"  ([A-Z]\w*\(.*\)): .*FAIL\s*$", out, re.M))  # the reason stands before the name
                    logs += log
                    lines.append(f"| {steps} | {name} | {'/'.join(passed) + ' passed' if passed else f'no result, see {step}.out and .log'} | "
                                 f"{(time.monotonic() - clock) / 60:.1f} |")
        finally:
            s.save("llama.cpp's own check of single GPU steps",
                   [*lines, "", f"Switches: `{text(extra)}`.", "",
                    *(["Each of the real sizes ran in a program of its own, so that the guards around its tensors start with zeros instead of the rest of an "
                       "earlier case. A NaN in a guard would mean no result.", ""] if "sizes" in parts else []),
                    *judge_check(parts, found, silent(extra, logs))])


def judge_check(parts, found, missing):
    """The limit of E038: exactly as many steps pass with the switches as without."""
    lines, results = [], {steps: [found.get((steps, name), (None, set())) for name in ("without", "with")] for steps in parts}
    for steps, (without, with_) in results.items():
        new = sorted(with_[1] - without[1])
        if new:
            lines += [f"**Fail only with the switches ({steps}), {len(new)} in total:**", "", *[f"- `{x}`" for x in new[:20]], ""]
    if missing:
        lines += [f"**Not confirmed by the log: {', '.join(missing)}.**", ""]
    if missing or any(not r[0] or int(r[0][1]) == 0 for pair in results.values() for r in pair):
        return [*lines, "**No verdict,** because results or confirmations are missing."]
    passed = all(without[0] == with_[0] and not with_[1] - without[1] for without, with_ in results.values())
    return [*lines, "**Passed:** exactly the same steps pass with the switches as without." if passed else
            "**Not passed:** the results change with the switches."]


# ---------------------------------------------------------------- the RAM

def stretches(text):
    """What a RAM reader printed: {threads: [(start, end, GB/s), ...]}, with the times of time.perf_counter()."""
    found = {}
    for r in csv.DictReader(text.splitlines()):
        found.setdefault(int(r["threads"]), []).append((float(r["start"]), float(r["end"]), float(r["gb_per_s"])))
    return found


def ram(name):
    """The processor alone, the GPU alone, then both at the same time. Each reads as fast as it can."""
    with session(name) as s:
        cooled = bench.cool_down(COOL)
        print("the processor alone", flush=True)
        alone = stretches(s.finish(*s.start("cpu-alone", READERS[name]))[0])

        print("the GPU alone, then both together", flush=True)
        gpu, files = s.start("gpu", bench_cmd("0", 400, OFFICIAL, written=1))
        while gpu.popen.poll() is None and b"generation run 1/" not in files[1].read_bytes():
            time.sleep(0.02)
        clock = time.perf_counter()
        time.sleep(8)
        quiet = [(clock, time.perf_counter())]  # when only the GPU reads
        both = stretches(s.finish(*s.start("both", [*READERS[name], "--repeat", "6", "--pause", "4"]))[0])
        tokens = []  # start and end of every written token
        for ms in samples(s.finish(gpu, files)[0])[0]:
            tokens.append((clock, clock + ms / 1000))
            clock += ms / 1000
        spans = {n: (found[0][0], found[-1][1]) for n, found in both.items()}
        starts = [start for start, _ in spans.values()]
        quiet += [(end + 0.5, start - 0.5) for (_, end), start in zip(spans.values(), [*starts[1:], float("inf")])]

        def gpu_speed(*where):
            """GB/s while the GPU wrote the tokens that lie within these spans of time."""
            return PASS_GB / middle([b - a for start, end in where for a, b in tokens if start <= a and b <= end])

        cpu_alone = {n: middle([gb for *_, gb in found]) for n, found in alone.items()}
        totals = {}
        lines = ["| Threads | Processor alone | Beside the GPU: processor | GPU | Together | Of 41.6 | GPU clock |", "|---" * 7 + "|"]
        for n, found in both.items():
            cpu, other = middle([gb for *_, gb in found]), gpu_speed(spans[n])
            totals[n] = cpu + other
            lines.append(f"| {n} | {cpu_alone[n]:.1f} | {cpu:.1f} | {other:.1f} | {totals[n]:.1f} | {100 * totals[n] / THEORY:.0f}% | "
                         f"{s.during('gpu_mhz', *spans[n]):.0f} MHz |")
        gpu_alone, cpu_n, both_n = gpu_speed(*quiet), max(cpu_alone, key=cpu_alone.get), max(totals, key=totals.get)
        single = max(cpu_alone[cpu_n], gpu_alone)
        best = max(single, totals[both_n])
        repeats = [[gb for *_, gb in found] for found in (*alone.values(), *both.values())] + [[gpu_speed(q) for q in quiet]]
        lines += ["", "All speeds in GB/s.", "",
                  f"- **The processor alone:** at best {cpu_alone[cpu_n]:.1f}, with {cpu_n} threads.",
                  f"- **The GPU alone, writing without drafting:** {gpu_alone:.1f} on average over a whole token "
                  f"({1000 * PASS_GB / gpu_alone:.0f} ms), small steps and waits included.",
                  f"- **Both together:** at best {totals[both_n]:.1f}, with {both_n} threads. Against the better one alone: "
                  f"{100 * (totals[both_n] / single - 1):+.0f}%.",
                  f"- **Identical repeats** differ by up to {max(100 * (max(r) / min(r) - 1) for r in repeats):.1f}%. Up to 5% is allowed.",
                  f"- **Start:** {bench.degrees(cooled['thermal_c'])}{', still warm' * cooled['warm']}{', laptop busy' * cooled['busy']}. "
                  f"**Highest TZS1:** {s.tzs1('cpu-alone')} °C with the processor alone, {s.tzs1('both')} °C together."]
        if cpu_alone[8] > 1.03 * cpu_alone[6]:
            lines.append("- **The processor still gets faster from 6 to 8 threads,** so the reader is its limit, not the RAM.")
        lines.append("")
        if best > THEORY:
            lines.append(f"**{best:.1f} GB/s is more than this RAM can deliver in theory, so something in this test is wrong.**")
        elif name == "ram-py":
            lines.append(f"**At least {best:.1f} GB/s are possible.** This reader runs in Python and may stay below the real limit. So 36 GB/s "
                         "or more is proof, but a lower value is not.")
        else:
            lines.append(f"**Practical limit: {best:.1f} GB/s.**")
        lines += ["", "What follows from it: research\\round-anatomy.md, section 6, test 1."]
        s.save("The practical limit of the RAM", lines)


def ram_long():
    """Does hot RAM get slower? The processor reads for 10 minutes without a pause, which also heats the laptop."""
    with session("ram-long") as s:
        cooled = bench.cool_down(COOL)
        print("the processor reads for 10 minutes", flush=True)
        reader = s.start("cpu-long", [*READERS["ram-py"], "--threads", "6", "--repeat", "600"])
        seconds = stretches(s.finish(*reader, limit=700)[0])[6]
        speeds, lines = [], ["| Minute | GB/s | TZS1 | Clock of the busy cores | Chip power |", "|---" * 5 + "|"]
        for i in range(0, len(seconds), 60):
            part = seconds[i:i + 60]
            when = part[0][0], part[-1][1]
            speeds.append(middle([gb for *_, gb in part]))
            lines.append(f"| {i // 60 + 1} | {speeds[-1]:.1f} | {s.during('tzs1_c', *when):.0f} °C | {s.during('cpu_mhz', *when):.0f} MHz | "
                         f"{s.during('chip_w', *when):.0f} W |")
        lines += ["", f"- **The last minute against the first:** {100 * (speeds[-1] / speeds[0] - 1):+.1f}%.",
                  f"- **Start:** {bench.degrees(cooled['thermal_c'])}{', still warm' * cooled['warm']}{', laptop busy' * cooled['busy']}.",
                  "- **If the clock falls as well,** the processor may be the cause, not the RAM.", "",
                  "What it is for: research\\round-anatomy.md, section 6."]
        s.save("Does the RAM get slower when it is hot?", lines)


# ---------------------------------------------------------------- the command line

def stop():
    """Ends a running test of this program, and waits until its engine is gone and the lock is free."""
    def running():
        return "passes.py" in (bench.lock_owner(ROOT / bench.LOCK) or "")
    if not running():
        return "nothing to stop: passes.py is not running"
    (RESULTS / STOP).touch()
    try:
        end = time.monotonic() + 30
        while running() and time.monotonic() < end:
            time.sleep(0.2)
    finally:
        (RESULTS / STOP).unlink()
    if running():
        raise Ended(f"it still runs after 30 s: {bench.lock_owner(ROOT / bench.LOCK)}")
    return "stopped, the engine lock is free"


def main():
    test, given = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    switches = dict(x.split("=", 1) for x in given if "=" in x)
    if test in READERS:
        ram(test)
    elif test == "ram-long":
        ram_long()
    elif test == "break":
        short_break(float(given[0]) if given else 12)
    elif test == "tiny":
        shape = switches or last("choice.json")
        if "GGML_VK_MMVQ_LARGE_M" in shape:
            print(f"not needed: this shape has larger groups already, {text(shape)}")
        else:
            tiny(shape)
    elif test in ("helper", "more"):
        shape = switches or last("choice.json")
        if not shape:
            raise Ended("no shape was chosen so far")
        with session(test) as s:
            {"helper": helper, "more": more}[test](s, shape)
    elif test == "check":
        check(switches or {**CHECK_WITH, **last("tiny.json"), **(last("choice.json") or ANY_SHAPE)})
    elif test in ("shapes", "state", "limit") or test == "confirm" and switches:
        with session(test) as s:
            {"shapes": shapes, "state": state, "limit": limit, "confirm": lambda s: again(s, switches)}[test](s)
    elif test == "stop":
        print(stop())
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (Ended, bench.RunError) as e:
        raise SystemExit(str(e))
