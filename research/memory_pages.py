r"""Does filling the RAM once make slow passes fast again? A diagnosis, never a published speed.

    python -B research\memory_pages.py test    three loads of the 9B with short passes, then the RAM is filled once,     about 2 minutes,
                                               then three more. If that is not enough, once more with nearly all of it    plus cooling
    python -B research\memory_pages.py fill    only fills the RAM once and gives it back                                   seconds

To end a running test within seconds: python -B engines\patches\passes.py stop

Why: research\stops.md, section "Round 3 of the official session". Some runs on the graphics unit are 5-15% slower from their first second
on. In each of them, Windows took longer to hand out the memory for the model. Likeliest reason: the free memory is broken up into small
pages. Each load is judged by two things: how long Windows takes to hand out the memory (from the log line "loading model tensors" to
"offloading output layer"), and how long a pass of 4 tokens takes. Predictions and limits: experiments\LEDGER.md.
Results: results\patches\<time>-pages\.
"""
import ctypes
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
if sys.argv[1:2] != ["fill"]:  # filling needs nothing else
    sys.path.insert(0, str(ROOT / "engines" / "patches"))
    import passes  # noqa: E402  (brings bench and winsys along)

GIB = 1 << 30
FILL_GIB = 14
LEAVE_GIB = 2        # always stays free, and the second time everything else is filled
NORMAL_MS = 176      # a pass of 4 tokens, written down before the first run
NORMAL_S = 0.45      # handing out the memory
MARKS = b"loading model tensors", b"offloading output layer"


class Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32), *((x, ctypes.c_uint64) for x in (
        "total", "available", "total_page", "available_page", "total_virtual", "available_virtual", "extended"))]


def available():
    m = Memory(length=ctypes.sizeof(Memory))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise ctypes.WinError()
    return m.available


def fill(size):
    """Writes to so many bytes of new memory. They are free again when this program ends."""
    size = min(size, available() - LEAVE_GIB * GIB)  # other programs keep their memory
    if size <= 0:
        raise SystemExit("not enough free RAM")
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.VirtualAlloc.restype, k.VirtualAlloc.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
    start = time.perf_counter()
    block = k.VirtualAlloc(None, size, 0x3000, 0x04)  # reserve and commit, read and write
    if not block:
        raise ctypes.WinError(ctypes.get_last_error())
    ctypes.memset(block, 1, size)
    print(f"filled {size / GIB:.1f} GiB in {time.perf_counter() - start:.1f} s", flush=True)


def fill_apart(size):
    """In a program of its own, because only its end gives all the memory back at once."""
    done = subprocess.run([sys.executable, "-I", "-B", __file__, "fill", str(size)], capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise passes.Ended(f"filling the RAM failed: {done.stderr[-300:]}")
    time.sleep(2)
    return done.stdout.strip()


def load(s, step):
    """One load of the 9B in the official engine, then 40 passes of 4 tokens."""
    free = available() / (1 << 20)
    proc, files = s.start(step, passes.bench_cmd("4", 40, passes.OFFICIAL))
    seen, end = {}, time.monotonic() + 60
    while len(seen) < 2 and proc.popen.poll() is None and time.monotonic() < end:
        log, now = files[1].read_bytes(), time.perf_counter()
        for mark in MARKS:
            if mark in log:
                seen.setdefault(mark, now)
        time.sleep(0.004)
    out, _ = s.finish(proc, files)
    passes.ready()
    times = passes.samples(out)[4]
    row = {"step": step, "free": free, "handed": seen[MARKS[1]] - seen[MARKS[0]] if len(seen) == 2 else None,
           "ms": statistics.median(times), "fastest": min(times), "tzs1": s.tzs1(step)}
    print(f"{step}: {row['ms']:.1f} ms, memory after {row['handed'] or float('nan'):.2f} s, {free:.0f} MiB free", flush=True)
    return row


def test():
    with passes.session("pages") as s:
        cooled = passes.bench.cool_down({**passes.COOL, "cooldown_limit_s": 60})  # each load is a rest of its own
        rows, notes = [], []
        try:
            rows += [load(s, f"before-{i + 1}") for i in range(3)]
            for name, size in ("filled", FILL_GIB * GIB), ("filled-more", 1 << 40):
                notes.append(f"Before {name}-1: {fill_apart(size)}.")
                rows += [load(s, f"{name}-{i + 1}") for i in range(3)]
                if statistics.median(r["ms"] for r in rows[-3:]) <= NORMAL_MS:
                    break
        finally:
            lines = ["| Load | Free RAM before, MiB | Memory handed out after, s | Pass of 4 tokens, ms | Fastest, ms | TZS1 |", "|---" * 6 + "|"]
            lines += [f"| {r['step']} | {r['free']:.0f} | {'?' if r['handed'] is None else format(r['handed'], '.2f')} | {r['ms']:.1f} | "
                      f"{r['fastest']:.1f} | {r['tzs1']} |" for r in rows]
            s.save("Does filling the RAM once help?", [*lines, "", *notes, "",
                   f"Start: {passes.bench.degrees(cooled['thermal_c'])}{', still warm' * cooled['warm']}.", "", judge(rows)])


def judge(rows):
    parts = [[r for r in rows if r["step"].startswith(name + "-") and r["step"][len(name) + 1:].isdigit()]
             for name in ("before", "filled", "filled-more")]
    before, *after = [statistics.median(r["ms"] for r in part) if len(part) == 3 else None for part in parts]
    last = next((x for x in reversed(after) if x), None)
    if before is None or last is None:
        return "**No verdict,** because loads are missing."
    if before <= NORMAL_MS:
        return f"**Nothing to repair:** {before:.1f} ms before filling already. The test says nothing about the remedy. After it: {last:.1f} ms."
    return (f"**{'It helps' if last <= NORMAL_MS else 'It does not help enough'}:** {before:.1f} ms before, {last:.1f} ms after. "
            f"Normal: at most {NORMAL_MS} ms, and the memory handed out within {NORMAL_S} s.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == ["fill"]:
        fill(int(sys.argv[2]) if len(sys.argv) > 2 else FILL_GIB * GIB)
    elif sys.argv[1:] == ["test"]:
        try:
            test()
        except (passes.Ended, passes.bench.RunError) as e:
            raise SystemExit(str(e))
    else:
        raise SystemExit(__doc__)
