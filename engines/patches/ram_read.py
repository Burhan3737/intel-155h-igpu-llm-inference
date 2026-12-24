r"""How fast can the processor read this laptop's RAM? This version needs numpy, but no compiler.

    engines\ov-export\venv\Scripts\python.exe -I -B engines\patches\ram_read.py [--threads 2,4,6,8] [--seconds 1] [--repeat 5]

Normally passes.py starts it and adds the engine lock, the sensors and the GPU. One line per measured stretch: number of threads,
start and end on the clock of time.perf_counter(), which all processes share, and GB/s (1 GB = 10^9 bytes).

The threads share a block of 3 GiB, far more than the caches hold (24 MB), so practically every byte comes from RAM. Each thread
lets numpy find the largest number in a piece of 8 MiB, then takes its next piece. Checked in numpy's documentation and in the
source code of version 2.5.5, the one installed here:

- The threads really read at the same time, because numpy releases Python's global lock while it works on plain numbers.
  https://numpy.org/doc/stable/reference/thread_safety.html, and reduce_loop() in umath/ufunc_object.c
- Every byte is read: the function goes through all numbers, and with whole numbers nothing makes it stop early.
  https://numpy.org/doc/stable/reference/generated/numpy.ufunc.reduce.html, and umath/loops_minmax.dispatch.c.src
- Nothing is copied first, because the numbers already have the type of the result.
  https://numpy.org/doc/stable/reference/c-api/iterator.html, NPY_ITER_BUFFERED and NPY_ITER_GROWINNER

Between two pieces, a thread needs the lock for some microseconds. So this reader may stay below the real limit of the RAM:
a high result is proof, a low one is not.
"""
import argparse
import ctypes
import itertools
import sys
import threading
import time

import numpy

PIECE = 8 << 20  # bytes


class Throttling(ctypes.Structure):  # PROCESS_POWER_THROTTLING_STATE
    _fields_ = [(name, ctypes.c_ulong) for name in ("version", "control", "state")]


def full_speed():
    """Asks Windows not to slow this process down to save power. Nothing changes for other programs."""
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
    state = Throttling(1, 1, 0)  # version 1; execution speed; no throttling
    if not k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(state), ctypes.sizeof(state)):  # 4: power throttling
        print("Windows did not accept the request for full speed", file=sys.stderr)


def measure(block, threads, seconds, repeat):
    """Reads without a pause and prints one line per stretch. The first 0.3 seconds are not counted."""
    size, done, stop = PIECE // block.itemsize, [0] * threads, threading.Event()

    def reader(me):
        for i in itertools.cycle(range(me * size, len(block), threads * size)):
            if stop.is_set():
                return
            numpy.maximum.reduce(block[i:i + size])
            done[me] += 1

    pool = [threading.Thread(target=reader, args=(me,), daemon=True) for me in range(threads)]
    for thread in pool:
        thread.start()
    time.sleep(0.3)
    before, begin = sum(done), time.perf_counter()
    for _ in range(repeat):
        time.sleep(seconds)
        now, end = sum(done), time.perf_counter()
        print(f"{threads},{begin:.3f},{end:.3f},{(now - before) * PIECE / (end - begin) / 1e9:.2f}", flush=True)
        before, begin = now, end
    stop.set()
    for thread in pool:
        thread.join()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--threads", default="2,4,6,8", help="numbers of threads, one after the other")
    ap.add_argument("--seconds", type=float, default=1, help="length of one measured stretch")
    ap.add_argument("--repeat", type=int, default=5, help="stretches per number of threads, without a gap")
    ap.add_argument("--pause", type=float, default=0, help="seconds without reading before the next number of threads")
    ap.add_argument("--gib", type=float, default=3, help="size of the block")
    a = ap.parse_args()
    full_speed()
    pieces = int(a.gib * 2**30) // PIECE
    block = numpy.arange(pieces * (PIECE // 4), dtype=numpy.int32)  # real, different contents in every page
    print("threads,start,end,gb_per_s", flush=True)
    for i, threads in enumerate(map(int, a.threads.split(","))):
        if i:
            time.sleep(a.pause)
        measure(block, threads, a.seconds, a.repeat)


if __name__ == "__main__":
    main()
