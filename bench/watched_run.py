"""Starts a command once the laptop is plugged in, quiet and cool, and logs meanwhile how much other programs use.

    python bench\\watched_run.py <new log.csv> <command ...>
    python bench\\watched_run.py results\\raw\\server-cpu-3.background.csv python bench\\bench.py run server-cpu --rounds 1

It waits by the same start rule as bench.py: charger power, and a cool and quiet laptop as defined in config.toml. After
20 minutes without that it gives up and starts nothing (exit code 3), while bench.py starts and marks the run as warm.
Otherwise it returns the command's exit code.

Every 5 s it logs the processor share of the engine, the harness and all other programs, and every 10 s the GPU share.
Repeat a run if the others averaged over 5% during a measured answer. It only reads system counters. The names of
other programs are shown at the end and never saved.
"""
import csv
import ctypes as C
import datetime as dt
import os
import subprocess
import sys
import time

sys.dont_write_bytecode = True
import bench  # noqa: E402
import winsys  # noqa: E402

GIVE_UP_S = 1200
COLUMNS = ["time_utc", "cpu_total_pct", "cpu_engine_pct", "cpu_harness_pct", "cpu_other_pct", "cpu_defender_pct",
           "gpu_engine_pct", "gpu_other_pct", "lowest_available_mib"]
DEFENDER = ("msmpeng.exe", "mpcmdrun.exe")


class Gpu:
    def __init__(self):
        self.query, self.counter, pdh = C.c_void_p(), C.c_void_p(), winsys.pdh
        path = r"\GPU Engine(*)\Utilization Percentage"
        self.ok = (pdh.PdhOpenQueryW(None, None, C.byref(self.query)) == 0
                   and pdh.PdhAddEnglishCounterW(self.query, path, None, C.byref(self.counter)) == 0)
        if self.ok:
            pdh.PdhCollectQueryData(self.query)

    def read(self):
        """{pid: use in percent of one GPU engine}"""
        size, count, out, pdh = C.c_ulong(0), C.c_ulong(0), {}, winsys.pdh
        if not self.ok or pdh.PdhCollectQueryData(self.query):
            return out
        pdh.PdhGetFormattedCounterArrayW(self.counter, 0x200, C.byref(size), C.byref(count), None)
        buf = (C.c_ubyte * max(size.value, 1))()
        if not size.value or pdh.PdhGetFormattedCounterArrayW(self.counter, 0x200, C.byref(size), C.byref(count), buf):
            return out
        items = C.cast(buf, C.POINTER(winsys._CounterItem))
        for item in items[:count.value]:
            if item.value.status in (0, 1) and item.value.value > 0:
                pid = int(item.name.split("_")[1])
                out[pid] = out.get(pid, 0) + item.value.value
        return out


def own_pids(table):
    """This process and everything started from it."""
    own, grew = {os.getpid()}, True
    while grew:
        new = {pid for pid, (_, parent, _) in table.items() if parent in own} - own
        own, grew = own | new, bool(new)
    return own


def wait_until_ready():
    try:
        start = bench.cool_down(dict(bench.load_config()["defaults"], cooldown_limit_s=GIVE_UP_S))
    except bench.RunError as e:
        print(f"not started: {e}")
        return False
    ready = not start["warm"] and not start["busy"]
    print(f"{dt.datetime.now():%H:%M:%S} {'starting' if ready else 'not started'}: processor {start['cpu_load_pct']}% busy, "
          f"{bench.degrees(start['thermal_c'])}", flush=True)
    return ready


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    if not wait_until_ready():
        return 3
    cores, gpu, others = os.cpu_count(), Gpu(), {}
    with open(sys.argv[1], "x", newline="", encoding="utf-8") as f:
        log = csv.writer(f)
        log.writerow(COLUMNS)
        child = subprocess.Popen(sys.argv[2:])
        before, t_before, total_before, n, gpu_use = winsys.processes(), time.perf_counter(), winsys._cpu_times(), 0, {}
        while child.poll() is None:
            lowest, end = winsys.memory()["available_mib"], time.perf_counter() + 5
            while time.perf_counter() < end and child.poll() is None:
                time.sleep(0.5)
                lowest = min(lowest, winsys.memory()["available_mib"])
            now, t, total = winsys.processes(), time.perf_counter(), winsys._cpu_times()
            own, share, by_name = own_pids(now), {"engine": 0.0, "harness": 0.0, "other": 0.0, "defender": 0.0}, {}
            for pid, (name, _, used) in now.items():
                if pid == 0:  # the idle process
                    continue
                old = before.get(pid)
                pct = (used - (old[2] if old and old[0] == name else 0.0)) / ((t - t_before) * cores) * 100
                if pid in own:
                    share["engine" if name.lower().startswith("llama-") else "harness"] += pct
                    continue
                share["other"] += pct
                share["defender"] += pct if name.lower() in DEFENDER else 0
                by_name[name] = by_name.get(name, 0.0) + pct
            for name, pct in by_name.items():
                others.setdefault(name, []).append(pct)
            n += 1
            if n % 2 == 0:
                gpu_use = gpu.read()
            engine_gpu = sum(v for pid, v in gpu_use.items() if pid in own)
            log.writerow([dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), winsys._load(total_before, total),
                          *(round(share[k], 2) for k in ("engine", "harness", "other", "defender")),
                          round(engine_gpu, 1), round(sum(gpu_use.values()) - engine_gpu, 1), lowest])
            f.flush()
            before, t_before, total_before = now, t, total
    busiest = sorted(((sum(v) / max(n, 1), max(v), name) for name, v in others.items()), reverse=True)[:5]
    print("other programs, average and highest processor share: "
          + ", ".join(f"{name} {mean:.1f}% / {top:.1f}%" for mean, top, name in busiest))
    return child.returncode


if __name__ == "__main__":
    sys.exit(main())
