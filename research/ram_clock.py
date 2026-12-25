"""Logs the clock of the RAM and all traffic from and to it, about 20 times a second, beside other tests (E100).

    python -I -B research\\ram_clock.py log results\\e047-e048\\ram-1.csv.gz     until "stop", or for 16 hours
    python -I -B research\\ram_clock.py stop
    python -I -B research\\ram_clock.py show results\\e047-e048\\ram-1.csv.gz [from to]     UTC, for example 09:20 09:50
    python -I -B research\\ram_clock.py show FILE --run results\\raw\\RUN.json     only while this run was writing, minute by minute

It reads counters that the processor keeps anyway, through Intel's own driver "Intel Platform Monitoring Technology", which was already
installed. It needs no administrator rights and changes nothing. What the fields mean, and where that is documented:
research\\new-angles-cooler-ram.md, sections 1, 6 and 7. One line takes about 0.06 ms (calculated). The program runs on the two low-power cores,
which no engine uses, and starts before a session, so that every setup is measured with it. Only one logger may run at a time, because there
is only one stop file.

Columns: time (seconds since 1970), MT/s, GB/s read and GB/s written since the line before, four temperatures of the chip (hexadecimal).
Newer logs have six more, see NEWER: the clock of the fabric, which connects the parts of the chip; in how much of the time since the line before
heat, power or current held back the graphics unit; and the traffic between its part of the chip and the fabric, from two counters. Intel's file
gives 64 bytes per count for these two. On this laptop both stayed at 0 under load (25 December 2026), so they say nothing.
"""
import collections
import csv
import ctypes as C
import datetime as dt
import gzip
import io
import json
import pathlib
import struct
import sys
import time
from ctypes import wintypes as W

HERE = pathlib.Path(__file__).resolve().parent
STOP = HERE.parent / "results" / "ram-clock.stop"  # "stop" writes it, the logger deletes it
EVERY_S = 0.05
LIMIT_S = 16 * 3600
FLUSH_S = 30  # so long the lines stay in memory
RATE = {24: 3200, 36: 4800, 72: 4800, 78: 5200}  # MT/s: the clock of the memory controller in steps of 33.3 MHz, times 4 or 2
LOW_POWER_CORES = 0x300000  # logical processors 20 and 21
TICK = 100 / 38.4e6  # percent of a second: the counters for the limits of the graphics unit run at 38.4 MHz while a limit holds
WORTH = {504: 16e-9, 502: 16e-9, 280: TICK, 290: TICK, 298: TICK, 422: 64e-9, 424: 64e-9}  # field: one count, in GB or in percent of a second
NEWER = ("fabric_mhz", "gpu_heat_pct", "gpu_power_pct", "gpu_current_pct", "gpu_part_0_gbs", "gpu_part_1_gbs")
HEAD = ("time", "mts", "read_gbs", "written_gbs", "temps", *NEWER)
SLOW = 19.5, 22.3  # GB/s read and written: a slow reading, see new-angles-cooler-ram.md, section 7


class Counters:
    """Region 0 of the driver, the one with the number 0x130670b2 on this laptop."""

    def __init__(self):
        self.k, cfg = C.WinDLL("kernel32", use_last_error=True), C.WinDLL("cfgmgr32")
        self.k.CreateFileW.restype = W.HANDLE
        self.k.GetCurrentProcess.restype = W.HANDLE
        self.k.SetProcessAffinityMask.argtypes = [W.HANDLE, C.c_size_t]
        guid = struct.pack("<IHH8B", 0x3dfb2563, 0x5c44, 0x4c59, 0x8d, 0x80, 0xba, 0xea, 0x7d, 0x06, 0xe6, 0xb8)
        n, self.got, self.out = W.ULONG(), W.DWORD(), C.create_string_buffer(4)
        cfg.CM_Get_Device_Interface_List_SizeW(C.byref(n), guid, None, 0)
        path = C.create_unicode_buffer(max(n.value, 1))
        cfg.CM_Get_Device_Interface_ListW(guid, None, path, n, 0)
        if not path.value:
            raise SystemExit("Intel's telemetry driver was not found")
        self.h = W.HANDLE(self.k.CreateFileW(path, 0x80000000, 3, None, 3, 0, None))  # opens for reading only
        self.old = self.counts()

    def field(self, i):
        if not self.k.DeviceIoControl(self.h, 0x99984008, struct.pack("<4I", 0, 0, i, 1), 16, self.out, 4, C.byref(self.got), None):
            raise C.WinError(C.get_last_error())
        return struct.unpack("<I", self.out.raw)[0]

    def counts(self):
        """All counters and the time. Of the 64-bit ones, the lower half is enough: it takes at least 69 GB or 112 s to start over."""
        return [self.field(i) for i in WORTH], time.perf_counter()

    def reading(self):
        """The values for HEAD. The rates are averages since the reading before."""
        (old, t), self.old = self.old, self.counts()
        new, u = self.old
        rates = [(b - a) % 2**32 * worth / (u - t) for a, b, worth in zip(old, new, WORTH.values())]
        step, fabric = self.field(23) >> 16 & 255, (self.field(25) >> 16 & 255) * 100
        return [time.time(), RATE.get(step, step), *rates[:2], f"{self.field(38):08x}", fabric, *rates[2:]]


def line(reading):
    """A reading as a line of the log."""
    now, *others = reading
    return ",".join([f"{now:.3f}", *(f"{x:.1f}" if isinstance(x, float) else str(x) for x in others)]) + "\n"


def log(path):
    path = pathlib.Path(path)
    if path.exists():
        raise SystemExit(f"{path} exists already")
    counters = Counters()
    counters.k.SetProcessAffinityMask(counters.k.GetCurrentProcess(), LOW_POWER_CORES)
    STOP.unlink(missing_ok=True)
    lines, begun = [",".join(HEAD) + "\n"], time.monotonic()
    flushed = begun

    def flush():
        with gzip.open(path, "at", encoding="utf-8", compresslevel=1) as f:  # every part is complete, so a crash costs at most the last one
            f.writelines(lines)
        lines.clear()
    flush()
    print(f"logging to {path}", flush=True)
    while time.monotonic() - begun < LIMIT_S:
        time.sleep(EVERY_S)
        lines.append(line(counters.reading()))
        if time.monotonic() - flushed > FLUSH_S:
            flush()
            flushed = time.monotonic()
            if STOP.exists():
                break
    flush()
    STOP.unlink(missing_ok=True)
    print("stopped", flush=True)


def rows(path, newer=False):
    """(time, MT/s, GB/s read, GB/s written) of every line. With newer=True also a list of the newer columns, empty for an old log."""
    with gzip.open(path, "rb") as f:
        raw = f.read()
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        row = float(r["time"]), int(r["mts"]), float(r["read_gbs"]), float(r["written_gbs"])
        yield (*row, [float(r[name]) for name in NEWER if name in r]) if newer else row


def summary(name, part):
    if not part:
        return f"{name}: no readings"
    clocks, n = collections.Counter(r[1] for r in part), len(part)
    low = [r[2] for r in part if r[1] == 3200]
    full = [r[2] for r in part if r[1] == 5200]
    mean = lambda x: f"{sum(x) / len(x):.1f}" if x else "-"  # noqa: E731
    return (f"{name}: {n} readings, " + ", ".join(f"{100 * c / n:.1f}% at {rate}" for rate, c in clocks.most_common())
            + f" | GB/s read: {mean([r[2] for r in part])}, at 5200 {mean(full)}, at 3200 {mean(low)}")


def print_newer(part):
    """The newer columns, one line for the slow readings and one for the others. Nothing for an old log."""
    groups = {"slow": [], "other": []}
    for r in part:
        if r[4]:
            groups["slow" if SLOW[0] <= r[2] + r[3] <= SLOW[1] else "other"].append(r[4])
    for name, group in groups.items():
        if group:
            n, (fabric, *others) = len(group), zip(*group)
            clocks = ", ".join(f"{100 * c / n:.1f}% at {mhz:.0f} MHz" for mhz, c in collections.Counter(fabric).most_common(3))
            heat, power, current, one, two = (sum(x) / n for x in others)
            print(f"  {n} {name} readings: fabric {clocks} | graphics unit held back by heat {heat:.1f}%, power {power:.1f}%, current "
                  f"{current:.1f}% of the time | traffic of its part of the chip {one:.1f} and {two:.1f} GB/s (unit not checked)")


def show(path, *rest):
    every = list(rows(path, newer=True))
    if rest[:1] == ("--run",):
        rec = json.loads(pathlib.Path(rest[1]).read_text(encoding="utf-8"))
        spans = []
        for r in rec["repetitions"]:  # only the time in which tokens were written
            end = dt.datetime.fromisoformat(r["started_utc"]).timestamp() + r["wall_ms"] / 1000
            spans.append((end - r["gen_ms"] / 1000, end))
        part = [r for r in every if any(a <= r[0] <= b for a, b in spans)]
        print(summary(f"{rec['run_id']}, while writing", part))
        print_newer(part)
        minutes = collections.defaultdict(list)
        for r in part:
            minutes[int((r[0] - spans[0][0]) // 60)].append(r)
        for m, group in sorted(minutes.items()):
            print(summary(f"  minute {m}", group))
        return
    day = dt.datetime.fromtimestamp(every[0][0], dt.timezone.utc).date()
    ends = [dt.datetime.combine(day, dt.time.fromisoformat(x), dt.timezone.utc).timestamp() for x in rest] or [every[0][0], every[-1][0]]
    part = [r for r in every if ends[0] <= r[0] <= ends[1]]
    print(summary(f"{path}", part))
    print_newer(part)


if __name__ == "__main__":
    what, args = (sys.argv[1:2] or [""])[0], sys.argv[2:]
    if what == "log" and len(args) == 1:
        log(args[0])
    elif what == "stop":
        STOP.write_text("stop\n", encoding="utf-8")
        print(f"it stops within {FLUSH_S} s")
    elif what == "show" and args:
        show(*args)
    else:
        raise SystemExit(__doc__)
