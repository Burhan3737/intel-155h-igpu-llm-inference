r"""Two questions for the hot laptop, where the RAM decides (E109 and E119). A diagnosis, never a published speed.

    python -B engines\patches\hot_shapes.py both        both questions: about 65 minutes, right after other long runs
    python -B engines\patches\hot_shapes.py 4-rows      E119 alone, about 45 minutes
    python -B engines\patches\hot_shapes.py 16-tokens   E109 alone, about 45 minutes
    python -B engines\patches\hot_shapes.py trial       both with very short blocks, about 4 minutes. Only shows whether the program works
    python -B engines\patches\passes.py stop            ends any of them within seconds, from anywhere

E119: on the cool laptop, a pass of 8 tokens with 4 rows per group needs 9% less energy than with the confirmed 2 rows and takes 1% longer (E107).
In long texts, heat probably slows the RAM. Is the shape that makes less heat the faster one there?
E109: with small groups of 2 rows for nearly everything, a pass of 16 tokens costs far less than with the large groups that are best for 8 tokens (E120, E121). How much of the
rest disappears while the pass waits for the slow RAM? That decides whether branches with 15 places pay in long texts (E103).

The passes run in blocks of about 10 minutes: the confirmed shape with 8 tokens as a warm-up, and then in turns with what is tested. Every block is a
program of its own, because the shape is fixed when the engine starts. The RAM follows a change of heat slowly, so only the last 3 minutes of a block
count, and each tested block is compared with the mean of the blocks before and after it. 4 rows come first, because the heat of 16 tokens would reach
into the block after them. Everything is saved in results\patches\<time>-hot-shapes-...\. Predictions and limits: experiments\LEDGER.md.
"""
import contextlib
import json
import sys

import many_tokens
import passes
import small_groups
from many_tokens import COLUMNS, END_S, SHOWS, ram_clock
from passes import bench, gpu_sensors

FOUR = "4 rows, large"
SHAPES = {**small_groups.SHAPES, FOUR: many_tokens.FOUR_ROWS}
USUAL, LESS_HEAT, MORE_TOKENS = (small_groups.CONFIRMED, 8), (FOUR, 8), (small_groups.MIXED, 16)  # shape and tokens of a pass
PLANS = {"both": (USUAL, USUAL, LESS_HEAT, USUAL, MORE_TOKENS, USUAL), "4-rows": (USUAL, USUAL, LESS_HEAT, USUAL),
         "16-tokens": (USUAL, USUAL, MORE_TOKENS, USUAL)}
BLOCK, TRIAL, MINUTES = 2400, 60, 85  # passes in a block, and a limit for the whole test
SHORTER_PCT = 3.0  # E119


def time_block(s, gpu, counters, number, shape, tokens, size):
    """One program with so many passes. Returns what many_tokens.block() says about it."""
    proc, files = s.start(f"block-{number}", passes.bench_cmd(str(tokens), size), SHAPES[shape])
    with many_tokens.Meters(proc, files[1], gpu, counters) as meters:
        out, log = s.finish(proc, files, limit=60 * 25)
    passes.ready()
    ms, silent = passes.samples(out).get(tokens, []), passes.silent(SHAPES[shape], log)
    problem = (f"the log does not confirm {', '.join(silent)}" if silent else
               "times are missing" if len(ms) != size or 1 not in meters.begins else meters.problem)
    if problem:
        raise passes.Ended(f"block {number}, {shape}, {tokens} tokens: {problem}")
    return {"shape": shape, **many_tokens.block(s, meters, meters.begins[1], tokens, ms)}


def table(blocks):
    heads = ["Block", "Shape", "Tokens", *(head for head, _ in COLUMNS.values())]
    return [f"| {' | '.join(heads)} |", "|---" * len(heads) + "|",
            *[f"| {i or 'warm-up'} | {b['shape']} | {b['tokens']} | "
              f"{' | '.join(format(b['end'][key], digits) for key, (_, digits) in COLUMNS.items())} |" for i, b in enumerate(blocks)]]


def minutes(blocks):
    most = max(len(b["minutes"]) for b in blocks)
    lines = ["| Shape | Tokens | " + " | ".join(f"Minute {m + 1}" for m in range(most)) + " |", "|---" * (most + 2) + "|"]
    for b in blocks:
        cells = ["{ms:.1f} ms, {gbs:.1f} GB/s".format(**x) for x in b["minutes"]]
        lines.append(f"| {' | '.join([b['shape'], str(b['tokens']), *cells, *[''] * (most - len(cells))])} |")
    return lines


def judge_shape(three, trial):
    """E119: a shape between two blocks with the confirmed one."""
    before, now, after = (b["end"] for b in three)
    usual = {key: (before[key] + after[key]) / 2 for key in COLUMNS}
    gain, joules = (100 * (1 - now[key] / usual[key]) for key in ("ms", "chip_j"))
    drift = 100 * (after["ms"] / before["ms"] - 1)
    lines = [f"- **{three[1]['shape']}: {now['ms']:.1f} instead of {usual['ms']:.1f} ms per pass of 8 tokens, {abs(gain):.1f}% "
             f"{'shorter' if gain > 0 else 'longer'}.** The chip draws {now['chip_w']:.1f} instead of {usual['chip_w']:.1f} W and needs {abs(joules):.1f}% "
             f"{'less' if joules > 0 else 'more'} energy per pass. The RAM delivers {now['gbs']:.1f} instead of {usual['gbs']:.1f} GB/s.",
             f"- **In still longer texts,** it would be {' or '.join(f'{gain / share:.1f}% (model {model})' for model, share in SHOWS.items())}, if all of it "
             "comes from less heat: a block of this length shows only a part of that.",
             f"- **How steady the laptop was:** the confirmed shape took {abs(drift):.1f}% {'longer' if drift > 0 else 'shorter'} in the block after it than in "
             f"the one before, and {usual['slow']:.0%} of the readings in these two were slow."]
    if trial:
        return [*lines, "- **No verdict,** this was only a trial."]
    word = "Not passed" if gain < SHORTER_PCT else "Passed" if gain > abs(drift) else "Open"
    return [*lines, f"- **{word}.** Needed: at least {SHORTER_PCT:.0f}% shorter than the mean of the blocks beside it"
            + (", but these two differ by more than that." if word == "Open" else ".")]


def hot(s, plan, size):
    try:
        counters = ram_clock.Counters()
    except (SystemExit, OSError) as e:
        raise passes.Ended(f"the counters of the RAM cannot be read: {e}") from None
    blocks, trial = [], size < BLOCK
    with contextlib.closing(gpu_sensors.GpuSensors()) as gpu:
        many_tokens.check_memory(s, {**passes.COOL, "cooldown_limit_s": 12})  # as planned for E109: no waiting for a cool laptop
        for number, (shape, tokens) in enumerate(plan):
            print(f"block {number}: {shape}, {size} passes of {tokens} tokens", flush=True)
            blocks.append(time_block(s, gpu, counters, number, shape, tokens, size))
            print("  at its end: {ms:.1f} ms, {gbs:.1f} GB/s, chip {chip_w:.1f} W".format(**blocks[-1]["end"]), flush=True)
            (s.folder / "blocks.json").write_text(json.dumps(blocks, indent=1), encoding="utf-8")
    s.save(f"The last {END_S} s of each block", [*table(blocks), "", "Means, except for the column Median. GB/s: read and written together."])
    s.save("Minute by minute", minutes(blocks))
    for i, tested in enumerate(plan):
        if tested == LESS_HEAT:
            s.save("E119: 4 rows instead of 2", judge_shape(blocks[i - 1:i + 2], trial))
        elif tested == MORE_TOKENS:
            s.save(f"E109: what a token above 8 costs on the hot laptop, with this shape for 16 tokens: {MORE_TOKENS[0]}",
                   many_tokens.judge_blocks(blocks[i - 1:i + 2], "this was only a trial" if trial else None))


def main():
    what = " ".join(sys.argv[1:])
    if what not in (*PLANS, "trial"):
        raise SystemExit(__doc__)
    with passes.session(f"hot-shapes-{what}", MINUTES) as s:
        hot(s, PLANS["both" if what == "trial" else what], TRIAL if what == "trial" else BLOCK)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (passes.Ended, bench.RunError) as e:
        raise SystemExit(str(e))
