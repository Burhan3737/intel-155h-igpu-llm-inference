r"""Short tests of the RAM and of our patches, pass by pass. A diagnosis, never a published speed.

Without a build:
    python -B engines\patches\passes.py ram-py    the practical limit of the RAM                      2 minutes, plus cooling
    python -B engines\patches\passes.py ram-long  does the RAM get slower when it is hot?             10 minutes, plus cooling

After a build with build.cmd:
    python -B engines\patches\passes.py ram       ram-py again, with the compiled reader              2 minutes, plus cooling
    python -B engines\patches\passes.py shapes    patch 0002: which shape reads fastest?              4 minutes
    python -B engines\patches\passes.py confirm GGML_VK_RM_KQ_INT=2 ...   the best one again          3 minutes
    python -B engines\patches\passes.py state     patch 0003: the state goes straight into the cache  3 minutes
    python -B engines\patches\passes.py limit     patch 0001: passes of 9 to 32 tokens                6 minutes
    python -B engines\patches\passes.py check GGML_VK_GDN_DIRECT_STATE=1 ...   are the results still right?   length unknown

Each test holds the engine lock and saves everything in results\patches\<time>-<test>\. The RAM tests first wait until the laptop
is as cool as for a benchmark, 10 minutes at most. The patches are compared with a control that takes turns with the variants:
the same DLL without the variables. The harness in bench\ confirms what looks good here.
Predictions and limits: research\round-anatomy.md, section 6.
"""
import csv
import datetime as dt
import json
import os
import re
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

OFFICIAL, PATCHED = "engines/llama.cpp-b13683-vulkan", "engines/llama.cpp-b13683-own"
READERS = {"ram-py": ["engines/ov-export/venv/Scripts/python.exe", "-I", "-B", "engines/patches/ram_read.py"],  # the Python with numpy
           "ram": ["engines/src/ram-read/ram-read.exe"]}
COOL = {"start_temp_c": {"TZS0": 52, "TZS1": 45}, "start_load_pct": 5, "cooldown_limit_s": 600}  # the harness's rule, less patient
CHECK = "engines/build/b13683/t/test-backend-ops.exe"
MODEL = "models/gguf/Qwen3.5-9B-Q4_K_M.gguf"
PASS_GB = 5.097      # weights that one pass reads
THEORY = 41.6        # GB/s of one DDR5-5200 stick
LIMIT_S = 180        # per process
CHECK_LIMIT_S = 900

# What llama.cpp's own check compares: matrix steps in the formats of the 9B and its helper, and the delta-net step.
CHECKED = {"matrices": ["-o", "MUL_MAT", "-p", "type_a=(q4_K|q5_K|q6_K|q8_0|q4_0)"],
           "states": ["-o", "GATED_DELTA_NET,GATED_DELTA_NET_CACHE_FUSION"]}

# Each run tries one shape for passes of 8 tokens (integer programs) and one for 1 token (float programs).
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


class Session:
    """The engine lock, the sensors and the folder of one test."""

    def __init__(self, name):
        self.folder = ROOT / "results" / "patches" / f"{dt.datetime.now():%Y-%m-%d-%H%M}-{name}"
        self.clean, self.step, self.over, self.sensors = bench.Sanitizer(), "start", threading.Event(), []
        self.lock = bench.engine_lock(f"short test, passes.py {name}")

    def __enter__(self):
        if winsys.laptop()["lid"] == "closed" or not winsys.on_ac():
            raise SystemExit("Open the lid and connect the charger first")
        self.lock.__enter__()
        self.folder.mkdir(parents=True)
        self.sampler = threading.Thread(target=self._sample, daemon=True)
        self.sampler.start()
        return self

    def __exit__(self, *error):
        self.over.set()
        self.sampler.join(5)
        self.lock.__exit__(*error)
        if self.sensors:
            with open(self.folder / "conditions.csv", "w", newline="", encoding="utf-8") as f:
                out = csv.DictWriter(f, self.sensors[0])
                out.writeheader()
                out.writerows(self.sensors)

    def _sample(self):
        gpu, counters = gpu_sensors.GpuSensors(), winsys.Counters()
        while not self.over.wait(1):
            g, c = gpu.read(), counters.read()
            zones = c.get("thermal_c", {})
            self.sensors.append({"unix_time": round(time.time(), 2), "clock": round(time.perf_counter(), 2), "step": self.step,
                                 "lid": winsys.laptop()["lid"], "tzs0_c": zones.get("TZS0"), "tzs1_c": zones.get("TZS1"),
                                 "gpu_mhz": g.get("gpu_mhz"), "gpu_limited_by": " + ".join(g.get("gpu_limited_by", [])),
                                 "cpu_mhz": c.get("loaded_mhz"), "chip_w": g.get("package_w")})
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
        return proc, files

    def finish(self, proc, files, limit=LIMIT_S, must_pass=True):
        try:
            code = proc.popen.wait(limit)
        except subprocess.TimeoutExpired:
            code = f"stopped after {limit} s"
        finally:
            proc.stop()
        texts = [f.read_text("utf-8", "replace") for f in files]
        for f, text in zip(files, texts):  # without paths and names that belong to this computer
            f.write_text(self.clean(text), encoding="utf-8", newline="\n")
        if code != 0 and must_pass:
            raise SystemExit(f"{files[0].stem} failed ({code}):\n{texts[1][-1500:]}")
        return texts

    def save(self, title, lines):
        text = "\n".join([f"# {title}", "", f"{dt.datetime.now():%Y-%m-%d %H:%M}, one 32 GB RAM stick, llama.cpp b13683. "
                          "A diagnosis, not a speed result.", "", *lines, ""])
        (self.folder / "summary.md").write_text(text, encoding="utf-8", newline="\n")
        print(text)


def bench_cmd(sizes, reps, folder=PATCHED, written=0):
    return [f"{folder}/llama-bench.exe", "-m", MODEL, "-dev", "Vulkan0", "-ngl", "99", "-o", "jsonl", "--offline", "--progress", "-v",
            "-p", sizes, "-n", str(written), "-r", str(reps)]


def samples(text):
    """{tokens read per repetition: [milliseconds, ...]}, with 0 for repetitions that only write."""
    return {r["n_prompt"]: [ns / 1e6 for ns in r["samples_ns"]] for r in map(json.loads, filter(lambda x: x.startswith("{"), text.splitlines()))}


def middle(values):
    return statistics.median(values) if values else float("nan")


def compare(name, title, runs, sizes, reps):
    """Runs (label, variables, folder) one after the other. A run without variables is a control. Every other run is compared
    with the mean of the controls before and after it, because warming up slows all of them."""
    with Session(name) as s:
        rows = []
        for i, (label, extra, folder) in enumerate(runs):
            step = f"{i + 1:02d}"
            print(f"{dt.datetime.now():%H:%M:%S} {step} {label}", flush=True)
            out, log = s.finish(*s.start(step, bench_cmd(sizes, reps, folder), extra))
            missing = [f"{k}={v}" for k, v in extra.items() if f"ggml_vulkan: {k}={v}\n" not in log.replace("\r", "")]
            if missing:
                raise SystemExit(f"{label}: the log does not confirm {', '.join(missing)}")
            rows.append((label, {n: statistics.median(ms) for n, ms in samples(out).items()}, not extra and folder == PATCHED, s.tzs1(step)))
        counts = [int(n) for n in sizes.split(",")]
        head = "| Run | " + " | ".join(f"{n} token{'s' if n > 1 else ''}, ms | against control" for n in counts) + " | TZS1 |"
        lines = [head, "|---" * (head.count("|") - 1) + "|"]
        for i, (label, ms, control, tzs1) in enumerate(rows):
            before = next((r for r in reversed(rows[:i]) if r[2]), None)
            after = next((r for r in rows[i + 1:] if r[2]), None)
            near = [r for r in (before, after) if r]
            cells = []
            for n in counts:
                other = statistics.mean(r[1][n] for r in near) if near else None
                cells.append(f"{ms[n]:.1f} | {100 * (ms[n] / other - 1):+.1f}%" if other else f"{ms[n]:.1f} | ")
            lines.append(f"| {label} | " + " | ".join(cells) + f" | {tzs1} |")
        lines += ["", "Control rows show how much two identical runs differ. A variant counts only if it differs by clearly more."]
        s.save(title, lines)


def stretches(text):
    """What a RAM reader printed: {threads: [(start, end, GB/s), ...]}, with the times of time.perf_counter()."""
    found = {}
    for r in csv.DictReader(text.splitlines()):
        found.setdefault(int(r["threads"]), []).append((float(r["start"]), float(r["end"]), float(r["gb_per_s"])))
    return found


def ram(name):
    """The processor alone, the GPU alone, then both at the same time. Each reads as fast as it can."""
    with Session(name) as s:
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
    with Session("ram-long") as s:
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


def check(extra):
    """llama.cpp's own check: single steps on the GPU must give the same results as on the processor. First without the variables, then
    with them."""
    with Session("check") as s:
        lines, logs = ["| Steps | Variables | Result |", "|---|---|---|"], ""
        for name, variables in (("without", {}), ("with", extra)):
            for steps, args in CHECKED.items():
                step = f"{steps}-{name}"
                print(f"{dt.datetime.now():%H:%M:%S} {step}", flush=True)
                # The program takes its DLLs from the folder in which it runs.
                out, log = s.finish(*s.start(step, [CHECK, "test", "-b", "Vulkan0", *args], variables, PATCHED), CHECK_LIMIT_S, False)
                passed = re.findall(r"\d+/\d+ tests passed", out)
                lines.append(f"| {steps} | {name} | {passed[-1] if passed else f'no result, see {step}.log'} |")
                logs += log
        silent = [f"{k}={v}" for k, v in extra.items() if f"ggml_vulkan: {k}={v}\n" not in logs.replace("\r", "")]
        lines += ["", f"Variables: {', '.join(f'{k}={v}' for k, v in extra.items())}.",
                  f"**Not confirmed by the log: {', '.join(silent)}.**" if silent else "The log confirms every one of them."]
        s.save("llama.cpp's own check of single GPU steps", lines)


def main():
    test, given = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    control = ("control", {}, PATCHED)
    if test in READERS:
        ram(test)
    elif test == "ram-long":
        ram_long()
    elif test == "check" and given:
        check(dict(x.split("=", 1) for x in given))
    elif test == "shapes":
        runs = [("official DLL", {}, OFFICIAL), control]
        for i, (label, extra) in enumerate(SHAPES):
            runs.append((label, extra, PATCHED))
            if i % 2 or i == len(SHAPES) - 1:
                runs.append(control)
        compare(test, "Patch 0002: shapes of the few-token programs", runs, "1,8", 12)
    elif test == "confirm" and given:
        extra = dict(x.split("=", 1) for x in given)
        compare(test, "Patch 0002 again: " + " ".join(given), [control, (" ".join(given), extra, PATCHED)] * 4 + [control], "1,8", 20)
    elif test == "state":
        direct = ("state straight into the cache", {"GGML_VK_GDN_DIRECT_STATE": "1"}, PATCHED)
        compare(test, "Patch 0003: the state goes straight into the cache", [control, direct] * 4 + [control], "1,8", 20)
    elif test == "limit":
        runs = [(f"limit {n}", {"GGML_VK_MMV_MAX_COLS": str(n)}, PATCHED) for n in (16, 32, 32, 16)]
        compare(test, "Patch 0001: the limit for the few-token programs", [control, *runs, control, ("official DLL", {}, OFFICIAL)],
                "1,8,9,12,16,24,32,33", 8)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
