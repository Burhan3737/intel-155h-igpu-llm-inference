"""Is the processor held at a very low clock speed? Reads the clocks while the CPU writes one short answer.

    python bench\\clock_probe.py [seconds to wait first]

On 2026-12-24, with a closed lid, all cores of this laptop were held at about 0.4 GHz, but only while they had work, so a
reading at rest proves nothing. This starts llama-server without the GPU, asks for 40 tokens and prints the clocks meanwhile.
Clamped: P cores near 400 MHz. Healthy: P cores above their base clock of 1,400 MHz, also on a hot laptop.

Takes under a minute, needs about 9 GB of free RAM, saves nothing and changes no setting. The speed of the answer is
not a benchmark. Exit code: 0 not clamped, 1 clamped, 2 no reading, also if somebody else is using an engine.
"""
import ctypes as C
import datetime as dt
import statistics as st
import sys
import threading
import time

sys.dont_write_bytecode = True
import bench  # noqa: E402
import winsys  # noqa: E402

LIMIT_MHZ = 1000  # the clamp was at 400; the slowest healthy reading under load was about 1,500
# Logical processors and base clocks of the Core Ultra 7 155H, from research/hardware.md
CORES = {"P": (1400, (0, 1, *range(10, 20))), "E": (900, tuple(range(2, 10))), "low-power": (700, (20, 21))}
PATHS = {"clock": r"\Processor Information(*)\% Processor Performance",
         "busy": r"\Processor Information(*)\% Processor Time",
         "zone": r"\Thermal Zone Information(*)\Temperature"}


class Clocks:
    """Clock level (100 = base clock) and load per logical processor, and the thermal zones."""

    def __init__(self):
        self.query, self.counters = C.c_void_p(), {}
        winsys.pdh.PdhOpenQueryW(None, None, C.byref(self.query))
        for key, path in PATHS.items():
            h = C.c_void_p()
            if winsys.pdh.PdhAddEnglishCounterW(self.query, path, None, C.byref(h)) == 0:
                self.counters[key] = h
        winsys.pdh.PdhCollectQueryData(self.query)

    def read(self):
        winsys.pdh.PdhCollectQueryData(self.query)
        return {key: self.values(h) for key, h in self.counters.items()}

    @staticmethod
    def values(h):
        size, count, fmt = C.c_ulong(0), C.c_ulong(0), 0x8200  # as double, not cut off at 100
        winsys.pdh.PdhGetFormattedCounterArrayW(h, fmt, C.byref(size), C.byref(count), None)
        buf = (C.c_ubyte * max(size.value, 1))()
        if not size.value or winsys.pdh.PdhGetFormattedCounterArrayW(h, fmt, C.byref(size), C.byref(count), buf):
            return {}
        items = C.cast(buf, C.POINTER(winsys._CounterItem))
        return {items[i].name: items[i].value.value for i in range(count.value) if items[i].value.status in (0, 1)}


def mhz(rows, kind):
    base, cpus = CORES[kind]
    return [r["clock"][f"0,{n}"] * base / 100 for r in rows for n in cpus if f"0,{n}" in r.get("clock", {})]


def load(rows, kind):
    """How busy these cores were on average, in percent."""
    return st.mean([r["busy"][f"0,{n}"] for r in rows for n in CORES[kind][1] if f"0,{n}" in r.get("busy", {})] or [0])


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 0)
    try:
        with bench.engine_lock("clock_probe.py"):
            if bench.other_engines():
                raise bench.RunError(f"another engine is running: {bench.other_engines()}")
            return probe()
    except bench.RunError as e:
        print("no reading:", e)
        return 2


def probe():
    power = winsys.power()
    print(f"{dt.datetime.now():%H:%M:%S} power {power['source']}, battery {power['battery_percent']}%, "
          f"lid {winsys.laptop()['lid'] or 'unknown'}", flush=True)
    cfg = bench.load_config()
    run = dict(cfg["runs"]["server-default"], args=["-dev", "none"], max_tokens=40)
    rows, phase, halt = {"at rest": [], "loading": [], "answering": [], "done": []}, ["at rest"], threading.Event()

    def sample():
        clocks = Clocks()
        while not halt.wait(1.0):
            rows[phase[0]].append(clocks.read())

    thread, engine = threading.Thread(target=sample, daemon=True), None
    try:
        model = bench.resolve_model(cfg, "main", True)
        bench.WORK.mkdir(exist_ok=True)
        thread.start()
        time.sleep(5)
        engine = bench.LlamaServer(cfg, run, model, None, f"clock-probe-{int(time.time())}")
        phase[0] = "loading"
        engine.start()
        ask = getattr(engine, "complete", None) or engine.generate  # the name differs between harness versions
        phase[0] = "answering"
        answer, _ = ask(f"{model['prompt_prefix']}Name three fruits and say one short sentence about each."
                        f"{model['prompt_suffix']}")
        phase[0] = "done"
        print("answer:", " ".join(answer["output_text"].split())[:100])
    except (bench.RunError, OSError) as e:
        print("no reading:", e)
        return 2
    finally:
        halt.set()
        if engine:
            left = engine.stop()
            bench.remove(engine.log_path)  # a crash here would exit with 1, which means clamped
            if left:
                print("engine processes still running:", left)
    thread.join(5)

    for kind in CORES:
        parts = [f"{name} {st.median(v):5.0f}" for name in ("at rest", "loading", "answering") if (v := mhz(rows[name], kind))]
        print(f"{kind:>9} cores, median MHz: " + ", ".join(parts)
              + f" ({load(rows['answering'], kind):.0f}% busy while answering, base {CORES[kind][0]})")
    zones = {}
    for r in sum(rows.values(), []):
        for name, kelvin in r.get("zone", {}).items():
            zones[name.split(".")[-1]] = max(zones.get(name.split(".")[-1], 0), round(kelvin - 273.15, 1))
    print("highest temperatures in °C:", zones)
    clocks, busy = mhz(rows["answering"], "P"), load(rows["answering"], "P")
    if not clocks or busy < 25:
        print(f"no reading: the P cores were only {busy:.0f}% busy" if clocks else "no reading: Windows returned no clocks")
        return 2
    clamped = st.median(clocks) < LIMIT_MHZ
    print(f"{dt.datetime.now():%H:%M:%S} verdict: {'CLAMPED' if clamped else 'not clamped'}")
    return int(clamped)


if __name__ == "__main__":
    sys.exit(main())
