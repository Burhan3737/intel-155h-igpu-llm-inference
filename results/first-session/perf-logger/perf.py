r"""K5: where does the GPU spend its time in one pass through the 9B? A diagnosis, never a speed result.

    python -B results\first-session\perf-logger\perf.py

Runs llama-bench five times and saves its raw output, the commands and the conditions in this folder. It holds the engine lock
meanwhile. Settings, read in ggml-vulkan.cpp at tag b13683:
- GGML_VK_PERF_LOGGER (any value) prints the time of every kind of operation after every pass. To measure them one by one, it
  makes each operation wait for the one before it, and it switches off the reuse of recorded commands. So every pass is slower.
- GGML_VK_PERF_LOGGER_CONCURRENT (any value, together with the first one) times the groups of operations that really run at the
  same time, without extra waiting.
- GGML_VK_PERF_LOGGER_FREQUENCY=N, not used here, prints only every N-th pass.
- GGML_VK_SYNC_LOGGER (any value) prints every operation in order, and "sync" wherever one has to wait for those before it. It
  prints only while a pass is being recorded. From the third identical pass on, llama.cpp reuses the recording and prints nothing.
"""
import csv
import datetime as dt
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "bench"))
import bench  # noqa: E402
import gpu_sensors  # noqa: E402
import winsys  # noqa: E402

EXE = "engines/llama.cpp-b13683-vulkan/llama-bench.exe"
COMMON = ["-m", "models/gguf/Qwen3.5-9B-Q4_K_M.gguf", "-dev", "Vulkan0", "-ngl", "99", "-o", "jsonl", "--offline", "--progress"]
LOGGER = {"GGML_VK_PERF_LOGGER": "1"}
JOBS = [
    ("1-without-logger", {}, ["-p", "1,8", "-n", "0", "-r", "20"]),
    ("2-passes", LOGGER, ["-p", "1,4,8,9,16,32,33", "-n", "0", "-r", "2"]),
    ("3-writing", LOGGER, ["-p", "0", "-n", "16", "-r", "1"]),
    ("4-passes-grouped", {**LOGGER, "GGML_VK_PERF_LOGGER_CONCURRENT": "1"}, ["-p", "1,8,9", "-n", "0", "-r", "2"]),
    ("5-waits", {"GGML_VK_SYNC_LOGGER": "1"}, ["-p", "1,8", "-n", "0", "-r", "1"]),
]
LIMIT_S = 90  # per job


def main():
    if (HERE / "conditions.csv").exists():
        raise SystemExit("This folder already holds a run. Copy perf.py to a new folder first, or its logs would be overwritten.")
    clean, step, over = bench.Sanitizer(), ["start"], threading.Event()
    winsys.laptop()  # starts to watch the lid
    rows = []

    def sample():
        sensors, counters = gpu_sensors.GpuSensors(), winsys.Counters()
        while not over.wait(1):
            g, zones = sensors.read(), counters.read().get("thermal_c", {})
            rows.append({"time": f"{dt.datetime.now():%H:%M:%S}", "job": step[0], "lid": winsys.laptop()["lid"], "tzs0_c": zones.get("TZS0"),
                         "tzs1_c": zones.get("TZS1"), "gpu_mhz": g.get("gpu_mhz"), "gpu_busy_pct": g.get("gpu_busy_pct"),
                         "gpu_limited_by": " + ".join(g.get("gpu_limited_by", [])), "chip_w": g.get("package_w")})
        sensors.close()
        counters.close()

    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(bench.ENV_PREFIXES)}
    notes = []
    with bench.engine_lock("K5 diagnosis: time per GPU operation, under 5 minutes"):
        threading.Thread(target=sample, daemon=True).start()
        for name, extra, args in JOBS:
            step[0], raw = name, [HERE / f"{name}.{kind}" for kind in ("jsonl.tmp", "log.tmp")]
            shown = " ".join([*(f'$env:{k}="{v}";' for k, v in extra.items()), EXE.replace("/", "\\"), *COMMON, *args])
            print(f"{dt.datetime.now():%H:%M:%S} {name}", flush=True)
            with open(raw[0], "wb") as out, open(raw[1], "wb") as log:
                proc = winsys.Proc([str(ROOT / EXE), *COMMON, *args], out, log, {**env, **extra}, str(ROOT))
                try:
                    code = proc.popen.wait(LIMIT_S)
                except subprocess.TimeoutExpired:
                    code = f"stopped after {LIMIT_S} s"
                finally:
                    proc.stop()
            for path in raw:  # without paths and names that belong to this computer
                (HERE / path.stem).write_text(clean(path.read_text("utf-8", "replace")), encoding="utf-8", newline="\n")
                bench.remove(path)
            results = [json.loads(x) for x in (HERE / f"{name}.jsonl").read_text("utf-8").splitlines() if x.startswith("{")]
            mine = [r for r in rows if r["job"] == name]
            busy = [r["gpu_mhz"] for r in mine if (r["gpu_busy_pct"] or 0) >= 50 and r["gpu_mhz"]]
            board = [r["tzs1_c"] for r in mine if r["tzs1_c"]]
            notes += [f"## {name}", "", f"    {shown}", "",
                      f"- Exit code {code}. TZS1 {min(board, default='?')} to {max(board, default='?')} °C, "
                      f"GPU at {statistics.median(busy) if busy else '?'} MHz while busy, lid {', '.join(sorted({str(r['lid']) for r in mine}))}.",
                      "- Time per pass: " + ", ".join(
                          f"{r['n_prompt'] or 1} token{'s' if r['n_prompt'] > 1 else ''}{' (writing)' if r['n_gen'] else ''} "
                          f"{statistics.median(r['samples_ns']) / 1e6 / (r['n_gen'] or 1):.0f} ms" for r in results) + ".", ""]
            time.sleep(1)
    over.set()
    with open(HERE / "conditions.csv", "x", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, rows[0])
        out.writeheader()
        out.writerows(rows)
    head = ["# K5: time per GPU operation", "", f"**24 December 2026, {rows[0]['time'][:5]}. A diagnosis, not a speed result:** the logger slows "
            "every pass, and nothing waited for a cool laptop. One 32 GB RAM stick, llama.cpp b13683 (Vulkan), Qwen3.5-9B Q4_K_M.", "",
            "- `*.log`: the logger's raw output, one block per pass. `--progress` marks which test a block belongs to; the first block of "
            "a test is its warm-up.", "- `*.jsonl`: llama-bench's own times. `conditions.csv`: temperatures, GPU clock, lid, once a second.",
            "- `MUL_MAT_VEC` in a name means that llama.cpp used its program for few tokens, `MUL_MAT` the one for many.",
            "- What the settings do: see the top of `perf.py`.", ""]
    (HERE / "commands-and-conditions.md").write_text("\n".join(head + notes), encoding="utf-8", newline="\n")
    print("\n".join(notes))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
