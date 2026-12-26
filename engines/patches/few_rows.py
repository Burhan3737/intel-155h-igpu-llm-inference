r"""Passes of 1 token that read from few rows of a matrix at once: is it the reading or the calculating? A diagnosis, never a published speed.

    python -B engines\patches\few_rows.py calculating    about 4 minutes (estimated), plus the check of the memory
    python -B engines\patches\few_rows.py blocks         about 12 minutes (estimated), right after other long runs
    python -B engines\patches\passes.py stop             ends either of them within seconds, from anywhere

THE QUESTION. In E124, passes of 1 token took 176 ms with 256 rows at once and 222 ms with 2,048. The two shapes run different programs, so the slower one could
simply calculate more slowly. And neither of them is the shape of the official engine, which mixes both kinds (read from the source): 512 rows for matrices of up to
8,192 rows, except Q6_K from 4,096 rows on, and 2,048 for all others. By weight, that is 35 and 65% of the 9B.

THE PARTS, with predictions and limits, all fixed before the first run
    calculating   Matrices that fit into the graphics unit's cache of 4 MB, so that the RAM hides nothing. Their time, scaled up to 12288 rows x 4096 columns, is what
                  that matrix would need for calculating alone. Compared with NEEDED_MS, the time in which the RAM delivers it at the 24.8 GB/s that the slow shape got
                  in E124. At most OUT of it: calculating cannot be the reason (expected with 85%). At least IN: it can. Between them: open.
                  Beside it, without a limit, two large matrices at the full speed of the RAM. Expected there: 2,048 rows take 0 to 5% longer than 256.
    blocks        Whole passes of the 9B: the usual shape as a warm-up of 4 minutes, then usual, few, few, usual, about 2 minutes each. E124 began with few rows, this
                  one ends with the usual shape, so a laptop that only gets slower would favour nobody twice. Expected: 14% less time than usual (5 to 20).
                  Passed: at least SHORTER_PCT% less time in both pairs, first with second and last with third. It only counts as hot if both usual blocks get less than
                  HOT_GBS GB/s through. If it passes, whole answers come next, and before them the check of the results for these switches.

Everything is saved in results\patches\<time>-few-rows-...\.
"""
import json
import re
import statistics
import sys
from datetime import datetime

import hot_shapes
import large_groups_16 as first
import many_tokens
import passes
from passes import bench

FEW, MIDDLE, MANY, USUAL = "256 rows", "512 rows", "2048 rows", "usual"
SHAPES = {FEW: {"GGML_VK_RM_KQ": "1", "GGML_VK_MMV_LARGE_M": "300000"}, MIDDLE: {"GGML_VK_MMV_LARGE_M": "300000"}, MANY: {"GGML_VK_MMV_LARGE_M": "1"}}
CACHED, LARGE = [("q4_K", 4096, 1024), ("q6_K", 3072, 1024)], [("q4_K", 12288, 4096), ("q6_K", 4096, 12288)]  # format, rows, columns
SCALED = 12288 * 4096  # weights
NEEDED_MS = SCALED * 144 / 256 / 24.8e9 * 1000  # Q4_K: 144 bytes for 256 weights
OUT, IN = 0.70, 0.95
SHORTER_PCT, HOT_GBS = 5.0, 28
MINUTES, LIMIT_S = 25, 300


def case_file(s):
    """The same kind of lines as in passes.size_file(), but with 1 token."""
    file = s.folder / "steps.txt"
    file.write_text("".join(
        f"{passes.MUL_MAT} 0 {rows} 1 1 1 0 2 {passes.FORMAT_NUMBERS[kind]} {columns} {rows} 1 1 0 0 0 0 0 {columns} 1 1 1 0 0 0 0 "
        f"{passes.size_name(kind, rows, columns)}\n" for kind, rows, columns in CACHED + LARGE), encoding="utf-8", newline="\n")
    return str(file)


def measure(s, step, cmd, shape):
    print(f"{datetime.now():%H:%M:%S} {step}", flush=True)
    out, log = s.finish(*s.start(step, cmd, {**SHAPES[shape], **first.TELL}, passes.PATCHED), LIMIT_S)
    passes.ready()
    if missing := passes.silent(SHAPES[shape], log):
        raise passes.Ended(f"the log does not confirm {', '.join(missing)}")
    ms = {name: float(us) / 1000 for name, us in re.findall(r"MUL_MAT\(name=([^,]+),.* \d+ runs - +([\d.]+) us/run", out)}
    if set(ms) != {passes.size_name(*x) for x in CACHED + LARGE}:
        raise passes.Ended(f"times are missing, only {len(ms)} of {len(CACHED + LARGE)} steps were found")
    names = re.findall(r"ggml_vulkan: pipeline stats for (\S+):", log)
    if not names or any(first.INTEGER in name for name in names):
        raise passes.Ended("the log does not show the programs that the engine uses for 1 token")
    return ms


def scaled(ms, size):
    """What 12288 x 4096 weights take at the pace of this matrix."""
    return ms[passes.size_name(*size)] * SCALED / (size[1] * size[2])


def calculating(s):
    many_tokens.check_memory(s)
    cmd, found = [passes.CHECK, "perf", "-b", "Vulkan0", "--test-file", case_file(s)], {shape: [] for shape in SHAPES}
    for i, order in enumerate((list(SHAPES), list(reversed(SHAPES)))):
        for shape in order:
            found[shape].append(measure(s, f"round-{i + 1}-{shape.replace(' ', '-')}", cmd, shape))
            (s.folder / "steps.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    sizes = CACHED + LARGE
    lines = [f"| Rows at once | {' | '.join(passes.size_name(*x) for x in sizes)} |", "|---" * (1 + len(sizes)) + "|",
             *(f"| {shape} | {' | '.join(many_tokens.with_range([scaled(ms, x) for ms in rounds], 3, statistics.mean) for x in sizes)} |"
               for shape, rounds in found.items())]
    share = [scaled(ms, CACHED[0]) / NEEDED_MS for ms in found[MANY]]
    word = ("Calculating cannot be the reason" if max(share) <= OUT else "Calculating can be the reason" if min(share) >= IN else "Open")
    s.save("Calculating and reading", [
        *lines, "", "ms for 50.3 million weights, means of two rounds, in brackets both of them. The first two matrices fit into the cache of 4 MB.", "",
        f"**{word}:** with 2,048 rows at once, calculating takes {' and '.join(f'{x:.0%}' for x in share)} of the {NEEDED_MS:.2f} ms that the slow RAM needs. "
        f"Limits: at most {OUT:.0%}, and at least {IN:.0%}."])


def blocks(s):
    hot_shapes.SHAPES |= {USUAL: {**passes.STATE}, FEW: {**passes.STATE, **SHAPES[FEW]}}
    many_tokens.END_S = hot_shapes.SHORT_END_S  # many_tokens.block() takes it from there
    plan = [(USUAL, 1, hot_shapes.WARM_UP), *((shape, 1, hot_shapes.SHORT) for shape in (USUAL, FEW, FEW, USUAL))]
    a, b, c, d = (x["end"] for x in hot_shapes.run_blocks(s, plan)[1:])
    less, hot = [100 * (1 - few["ms"] / usual["ms"]) for usual, few in ((a, b), (d, c))], max(a["gbs"], d["gbs"]) < HOT_GBS
    word = "No verdict, the laptop was not hot" if not hot else "Passed" if min(less) >= SHORTER_PCT else "Not passed"
    s.save("256 rows at once against the usual shape, 1 token", [
        f"- **{word}.** With 256 rows, a pass takes {less[0]:.1f} and {less[1]:.1f}% less time in the two pairs. Needed: at least {SHORTER_PCT:g}% in both.",
        f"- GB/s: {a['gbs']:.1f}, {b['gbs']:.1f}, {c['gbs']:.1f}, {d['gbs']:.1f}. While the RAM is slow: {a['level']:.1f}, {b['level']:.1f}, {c['level']:.1f}, "
        f"{d['level']:.1f}. In the order usual, few, few, usual.",
        "- The column \"Slow readings\" counts only 19.5 to 22.3 GB/s. With few rows, the slow level lies above that, so the column says nothing about them."])


def main():
    parts = {"calculating": calculating, "blocks": blocks}
    if len(sys.argv) != 2 or sys.argv[1] not in parts:
        raise SystemExit(__doc__)
    with passes.session(f"few-rows-{sys.argv[1]}", MINUTES) as s:
        parts[sys.argv[1]](s)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (passes.Ended, bench.RunError) as e:
        raise SystemExit(str(e))
