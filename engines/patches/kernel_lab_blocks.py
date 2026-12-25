r"""Does the new GPU program keep its lead on the hot laptop when it runs alone, minute after minute, as in a long text? (E127) No build of the engine. A
diagnosis, never a published speed.

    python -B engines\patches\kernel_lab_blocks.py    right after other long runs: about 13 minutes
    python -B engines\patches\passes.py stop          ends it within seconds, from anywhere. What was measured until then is still reported

In kernel_lab_hot.py, all programs took turns every 2 seconds, so they shared the same heat. There, shared inputs with 32 threads were 18% faster than the
confirmed shape of patch 0002, both with 8 tokens. But a program that reads more per second also heats the RAM more. So here, each of the two runs alone in
blocks: the confirmed shape for 4 minutes as a warm-up, then the new program, the confirmed shape, the new program and the confirmed shape, about 2 minutes
each. The last 100 s of a block count. Each block of the new program is compared with the mean of the two beside it.

Limit, fixed before the first run: at least 5% less time for the six steps in both blocks of the new program.
"""
import contextlib
import json
import statistics
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))  # the Python with numpy does not look there by itself
import kernel_lab_hot as hot  # noqa: E402
lab = hot.lab

WAY = "broadcast"
USUAL, NEW = hot.USUAL, (f"shared inputs, {WAY}, 32 threads", 8)
PLAN = (USUAL, 120), (NEW, 65), (USUAL, 65), (NEW, 65), (USUAL, 65)  # program and slices of 2 s
COUNTED = 50  # slices at the end of a block
SHORTER_PCT = 5
hot.programs = lambda way: {USUAL: 5.56, NEW: 4.95}


def order(good):
    kernels, i = {x[:2]: x for x in good}, 0
    for key, slices in PLAN:
        for _ in range(slices):
            i += 1
            yield i, *kernels[key]


def report(s, meters, out):
    hot.many_tokens.save_readings(s, meters)
    found = [json.loads(x) for x in out.splitlines() if x.startswith("{") and x.endswith("}")]
    slices, blocks, first = {x["round"]: x for x in found if "round" in x}, [], 0
    for x in slices.values():
        gbs, watts = meters.gbs(x["begin"], x["end"]), meters.watts(x["begin"], x["end"])
        x.update(six_ms=x["ms"], ms=sum(x["ms"]), gbs=hot.many_tokens.average(gbs), slow=hot.many_tokens.slow_share(gbs),
                 level=hot.passes.middle([y for y in gbs if hot.LOW[0] < y < hot.LOW[1]]), chip_w=hot.many_tokens.average([w[0] for w in watts]))
    (s.folder / "slices.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    lines = ["| Block | Program | Six steps, ms | GB/s | GB/s while slow | Chip, W | TZS1 | Every 20 s, ms |", "|---" * 8 + "|"]
    for number, ((name, tokens), size) in enumerate(PLAN):
        part = [slices[i] for i in range(first + 1, first + size + 1) if i in slices]
        first += size
        if len(part) < size:
            lines.append(f"| {number} | {name}, {tokens} tokens | not finished |")
            break
        end = part[-COUNTED:]
        mean = {key: statistics.mean(hot.real([x[key] for x in end]) or [float("nan")]) for key in ("ms", "gbs", "level", "chip_w")}
        blocks.append(mean["ms"])
        pieces = ", ".join(f"{statistics.mean(x['ms'] for x in part[k:k + 10]):.2f}" for k in range(0, size - 4, 10))
        lines.append(f"| {number or 'warm-up'} | {name}, {tokens} tokens | {mean['ms']:.2f} | {mean['gbs']:.1f} | {mean['level']:.1f} | {mean['chip_w']:.1f} | "
                     f"{s.during('tzs1_c', end[0]['begin'], end[-1]['end']):.0f} | {pieces} |")
    s.save("Blocks", [*lines, "", f"Means over the last {COUNTED} slices of a block, about 100 s. GB/s: everything that the RAM reads and writes, by its counters."])
    if len(blocks) == len(PLAN):
        less = [100 * (1 - blocks[k] / statistics.mean((blocks[k - 1], blocks[k + 1]))) for k in (1, 3)]
        s.save("The verdict", [f"- **{'Passed' if min(less) >= SHORTER_PCT else 'Not passed'}.** The new program takes {less[0]:.1f} and {less[1]:.1f}% less time than the "
                               f"confirmed shape in the blocks beside it. Needed: at least {SHORTER_PCT}% in both."])
    return any("done" in x for x in found)


def main():
    passes = hot.passes
    with passes.session("kernel-lab-blocks", hot.MINUTES) as s:
        try:
            counters = hot.ram_clock.Counters()
        except (SystemExit, OSError) as e:
            raise passes.Ended(f"the counters of the RAM cannot be read: {e}") from None
        cmd = [passes.READERS["ram-py"][0], "-I", "-B", "engines/patches/kernel_lab_blocks.py", lab.CHILD]  # the Python with numpy
        with contextlib.closing(hot.gpu_sensors.GpuSensors()) as gpu:
            proc, files = s.start("blocks", cmd, {"NEO_CACHE_PERSISTENT": "0"})
            with hot.many_tokens.Meters(proc, files[1], gpu, counters) as meters:
                try:
                    s.finish(proc, files, 60 * hot.MINUTES, must_pass=False)
                finally:  # after an early end, what was measured so far is reported as well
                    done = report(s, meters, files[0].read_text(encoding="utf-8"))
        if not done:
            raise passes.Ended(f"it did not get to its end. The last messages: {' '.join(files[1].read_text(encoding='utf-8')[-1500:].split()) or 'none'}")
        passes.ready()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == [lab.CHILD]:
        hot.child(WAY, order)
    else:
        try:
            main()
        except (hot.passes.Ended, hot.passes.bench.RunError) as e:
            raise SystemExit(str(e))
