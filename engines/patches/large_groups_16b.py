r"""Large groups lose time from 9 tokens on. Is it the size of their shared memory, or the compiled loop? A diagnosis, never a published speed.

    python -B engines\patches\large_groups_16b.py      about 10 minutes (estimated), plus cooling. No build is needed
    python -B engines\patches\passes.py stop           ends it within seconds, from anywhere

WHAT IS KNOWN (large_groups_16.py, 25 December 2026). With 16 tokens and 2 rows per group, large groups (4 threads with shared memory) take 1.5 to 1.6 ms for
50 million weights, at every width and height that was tested. Small groups (1 thread, no shared memory) take 1.1 ms, and large groups in the lab 0.83 ms.
So the time goes with the weights, and neither with the groups nor with the size of the inputs. Merged steps, parallel steps and spilled registers are not
the cause. With 8 tokens, a matrix waits for the RAM (at least 0.8 ms), so computing that is just as slow per token would not show there.

THE IDEA. A matrix of 2.4 MB fits into the graphics unit's own cache of 4 MB. The RAM then hides nothing, and the time for computing shows with 8 tokens, too.
A group needs 128 bytes of shared memory for each row and token, rounded up to 2, 4 or 8 KB (Intel's optimization guide). The threads of a core are enough for
32 large groups, and its shared memory has 128 KB:
    rows   8 tokens         9 tokens           16 tokens
    1      2 KB             2 KB               2 KB
    2      2 KB             4 KB, a step       4 KB: all 128 KB of a core
    4      4 KB             8 KB, a step       8 KB: more than a core has, and the registers run out

PREDICTIONS AND LIMITS, fixed before the first run. All of them are for the matrix of 4096 rows x 1024 columns.
    The gate   With 16 tokens and 2 rows, large groups take at least GATE times as long as small ones. Otherwise the loss needs the RAM, and there is no verdict.
    The step   The time with 9 tokens divided by that with 8, 2 rows. One token more is worth 1.125.
                   large at least STEP, small at most SMOOTH    the size of the shared memory is the cause (expected with 50%)
                   large at most SMOOTH                         it is not. The compiled loop is left (35%)
                   anything else                                open (15%)
    One row    With 16 tokens, large groups with 1 row have only 2 KB. If the shared memory is the cause, they take at most ONE_ROW times as long as small groups
               with 1 row. This has to agree with the step, or the verdict is open.
    The width  Only if the shared memory is the cause: does it take away the first cache, or do threads stay idle? With 512 columns the inputs of 16 tokens have
               9 KB, with 2048 columns 37 KB, and both matrices have as many weights. The narrow one takes at most CACHE times as long: the cache.
               At least THREADS times: idle threads. Between them: open.
Each verdict has to be the same in both rounds. The table also shows 4 rows, without a limit, because two causes would slow them down.

LIMITS OF THE METHOD. Between two steps the engine waits for the first one to end. That costs all shapes about the same and makes every ratio a little smaller.
Whether the matrix really stays in the cache of 4 MB is not measured. It shows in the times: at 30 GB/s, reading it from the RAM alone would take 0.08 ms.

Everything is saved in results\patches\<time>-large-groups-16b\.
"""
import json
import re
import statistics
import sys
from datetime import datetime

import large_groups_16 as first
import many_tokens
import passes
import small_groups
from passes import bench

SHAPES = {"large, 1 row": many_tokens.WITH, "large, 2 rows": many_tokens.TWO_ROWS, "large, 4 rows": many_tokens.FOUR_ROWS,
          "small, 1 row": small_groups.SHAPES["1 row"], "small, 2 rows": small_groups.SHAPES["2 rows"]}
CACHED, NARROW, WIDE, CONTROL = (4096, 1024), (8192, 512), (2048, 2048), (12288, 4096)  # rows and columns, Q4_K. Only the control is larger than the cache
TOKENS = {CACHED: (8, 9, 10, 12, 14, 16), NARROW: (8, 16), WIDE: (8, 16), CONTROL: (8, 16)}
CASES = [(size, n) for size, sizes in TOKENS.items() for n in sizes]
FORCED = {"GGML_VK_FORCE_MMVQ": "1"}  # the integer programs also for narrow matrices
GATE, STEP, SMOOTH, ONE_ROW, CACHE, THREADS = 1.25, 1.35, 1.25, 1.10, 0.80, 0.95
MINUTES, LIMIT_S = 30, 300


def case_file(s):
    """The same kind of lines as in large_groups_16.step_file()."""
    file = s.folder / "steps.txt"
    file.write_text("".join(
        f"{passes.MUL_MAT} 0 {rows} {n} 1 1 0 2 {passes.FORMAT_NUMBERS['q4_K']} {columns} {rows} 1 1 0 0 0 0 0 {columns} {n} 1 1 0 0 0 0 "
        f"{first.step_name((rows, columns), n)}\n" for (rows, columns), n in CASES), encoding="utf-8", newline="\n")
    return str(file)


def measure(s, step, cmd, shape):
    """{name of the case: ms} for one shape."""
    print(f"{datetime.now():%H:%M:%S} {step}", flush=True)
    switches = {k: v for k, v in SHAPES[shape].items() if k not in passes.STATE}  # these steps have no delta-net, so the log would not confirm it
    out, log = s.finish(*s.start(step, cmd, {**switches, **first.TELL, **FORCED}, passes.PATCHED), LIMIT_S)
    passes.ready()
    if missing := passes.silent(switches, log):
        raise passes.Ended(f"the log does not confirm {', '.join(missing)}")
    ms = {name: float(us) / 1000 for name, us in re.findall(r"MUL_MAT\(name=([^,]+),.* \d+ runs - +([\d.]+) us/run", out)}
    if set(ms) != {first.step_name(*case) for case in CASES}:
        raise passes.Ended(f"times are missing, only {len(ms)} of {len(CASES)} steps were found")
    if len(first.described(log)) < len(TOKENS[CACHED]):
        raise passes.Ended("the log does not show an integer program for every number of tokens")
    return ms


def judge(ms):
    """(verdict, the ratios behind it) for {shape: {name of the case: ms}}."""
    def at(shape, size, n):
        return ms[shape][first.step_name(size, n)]
    r = {"gate": at("large, 2 rows", CACHED, 16) / at("small, 2 rows", CACHED, 16),
         "large step": at("large, 2 rows", CACHED, 9) / at("large, 2 rows", CACHED, 8),
         "small step": at("small, 2 rows", CACHED, 9) / at("small, 2 rows", CACHED, 8),
         "one row": at("large, 1 row", CACHED, 16) / at("small, 1 row", CACHED, 16),
         "width": at("large, 2 rows", NARROW, 16) / at("large, 2 rows", WIDE, 16)}
    if r["gate"] < GATE:
        return "No verdict: the loss is not there without the RAM", r
    if r["large step"] >= STEP and r["small step"] <= SMOOTH and r["one row"] <= ONE_ROW:
        how = "the first cache" if r["width"] <= CACHE else "idle threads" if r["width"] >= THREADS else "how is open"
        return f"The size of the shared memory is the cause ({how})", r
    if r["large step"] <= SMOOTH and r["one row"] > ONE_ROW:
        return "The size of the shared memory is not the cause, so the compiled loop is left", r
    return "Open", r


def report(s, rounds):
    mean = {shape: {name: statistics.mean(r[shape][name] for r in rounds) for name in rounds[0][shape]} for shape in SHAPES}
    lines = [f"| Rows x columns | Tokens | {' | '.join(SHAPES)} |", "|---" * (2 + len(SHAPES)) + "|"]
    for size, n in CASES:
        lines.append(f"| {size[0]} x {size[1]} | {n} | {' | '.join(f'{mean[shape][first.step_name(size, n)]:.4f}' for shape in SHAPES)} |")
    s.save("Single matrices, ms", [*lines, "", f"Means of {len(rounds)} rounds. All matrices except the last fit into the cache of 4 MB."])
    judged = [judge(x) for x in (*rounds, mean)]
    lines = [f"| | {' | '.join(judged[0][1])} | Verdict |", "|---" * (2 + len(judged[0][1])) + "|"]
    for name, (verdict, ratios) in zip([*(f"Round {i + 1}" for i in range(len(rounds))), "Mean"], judged):
        lines.append(f"| {name} | {' | '.join(f'{x:.2f}' for x in ratios.values())} | {verdict} |")
    same = len({verdict for verdict, _ in judged}) == 1
    s.save("Verdict", [*lines, "", f"**{judged[-1][0] if same and len(rounds) == 2 else 'Open, because the rounds do not agree or one is missing'}.**"])


def main():
    if sys.argv[1:]:
        raise SystemExit(__doc__)
    with passes.session("large-groups-16b", MINUTES) as s:
        many_tokens.check_memory(s)
        cmd, rounds = [passes.CHECK, "perf", "-b", "Vulkan0", "--test-file", case_file(s)], []
        for i, order in enumerate((list(SHAPES), list(reversed(SHAPES)))):  # turned around, so that a warmer laptop favours no shape
            found = {}
            for shape in order:
                found[shape] = measure(s, f"round-{i + 1}-{shape.replace(',', '').replace(' ', '-')}", cmd, shape)
                (s.folder / "steps.json").write_text(json.dumps([*rounds, found], indent=1), encoding="utf-8")
            rounds.append(found)
            report(s, rounds)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (passes.Ended, bench.RunError) as e:
        raise SystemExit(str(e))
