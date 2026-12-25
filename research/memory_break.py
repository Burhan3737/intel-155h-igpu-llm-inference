"""Breaks up the free RAM on purpose. Reasons, predictions and limits: research/new-angles-gpu-memory.md. Never a published speed.
To end it within seconds: python -B engines/patches/passes.py stop"""
import ctypes, statistics, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import memory_pages as m

PLAIN, WHOLE, PIECE = 0x3000, 0x20403000, 65536  # ordinary pages; whole pieces of 64 KB, as far as Windows finds any
k = ctypes.WinDLL("kernelbase", use_last_error=True)
k.VirtualAlloc2.restype = ctypes.c_void_p
k.VirtualAlloc2.argtypes = [ctypes.c_void_p] * 2 + [ctypes.c_size_t] + [ctypes.c_uint32] * 2 + [ctypes.c_void_p, ctypes.c_uint32]
k.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]

def take(size, kind):
    start = k.VirtualAlloc2(None, None, size, kind, 4, None, 0)
    if not start:
        raise ctypes.WinError(ctypes.get_last_error())
    ctypes.memset(start, 1, size)
    return start

def break_up():
    size = (m.available() - m.LEAVE_GIB * m.GIB) // PIECE * PIECE
    start = take(size, WHOLE)
    for piece in range(start, start + size, PIECE):  # keep 4 KB, give back 60
        if not k.VirtualFree(piece + 4096, PIECE - 4096, 0x4000):
            raise ctypes.WinError(ctypes.get_last_error())
    return start, take(m.LEAVE_GIB * m.GIB, WHOLE)  # and hold the whole pieces that were left

def sign():
    times = []
    for kind in PLAIN, WHOLE:
        begin = time.perf_counter()
        start = take(m.GIB, kind)
        times.append(time.perf_counter() - begin)
        k.VirtualFree(start, 0, 0x8000)
    return times[1] / times[0]

def test(s):
    seen, signs = {}, {}

    def load(step):
        m.load(s, step)
        ms = m.passes.samples((s.folder / f"{step}.out").read_text("utf-8"))[4]
        seen[step] = statistics.quantiles(ms[-20:], n=8, method="inclusive")[0], statistics.median(ms[:20])

    m.fill_apart(m.FILL_GIB * m.GIB)
    m.passes.bench.cool_down({**m.passes.COOL, "cooldown_limit_s": 60})
    load("whole")
    signs["whole"] = sign()
    for step in "broken-1", "broken-2":
        held = break_up()  # again before each load, because Windows may have repaired something
        load(step)
        if step == "broken-2":
            signs["broken"] = sign()
        for start in held:
            k.VirtualFree(start, 0, 0x8000)
    m.fill_apart(m.FILL_GIB * m.GIB)
    load("repaired-1")
    load("repaired-2")
    signs["repaired"] = sign()
    whole, *broken = (seen[x][0] for x in ("whole", "broken-1", "broken-2"))
    verdict = ("No verdict, the start was not normal" if whole > m.NORMAL_MS else
               "Idea ended, the last passes stay normal" if max(broken) <= 1.01 * whole else
               "Open" if min(broken) < 1.03 * whole else
               "Slow, but filling does not repair it" if max(seen[x][0] for x in ("repaired-1", "repaired-2")) > m.NORMAL_MS else
               "Shown, and filling repairs it")
    s.save("Does broken RAM make passes slow?", [f"**{verdict}.** Passes of 4 tokens, in ms:", "",
           "| Load | Last 20, one in eight is faster | First 20, median |", "|---|---|---|",
           *(f"| {step} | {x:.1f} | {y:.1f} |" for step, (x, y) in seen.items()), "",
           "Sign: " + ", ".join(f"{name} {x:.2f}" for name, x in signs.items()) + "."])

if __name__ == "__main__":
    try:
        with m.passes.session("pieces") as session:
            test(session)
    except (m.passes.Ended, m.passes.bench.RunError) as e:
        raise SystemExit(str(e))
