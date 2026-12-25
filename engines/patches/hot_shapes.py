r"""Questions for the hot laptop, where the RAM decides (E109, E119 and E122 to E124). A diagnosis, never a published speed.

    python -B engines\patches\hot_shapes.py both           E109 and E119 together: about 65 minutes, right after other long runs
    python -B engines\patches\hot_shapes.py 4-rows         E119 alone, about 45 minutes
    python -B engines\patches\hot_shapes.py 16-tokens      E109 alone, about 45 minutes
    python -B engines\patches\hot_shapes.py small-groups   E122: about 16 minutes, right after one of those above
    python -B engines\patches\hot_shapes.py order          E124: about 15 minutes, also on the hot laptop
    python -B engines\patches\hot_shapes.py places         E123: about 3 minutes
    python -B engines\patches\hot_shapes.py trial          both with very short blocks, about 4 minutes. Only shows whether the program works
    python -B engines\patches\passes.py stop               ends any of them within seconds, from anywhere

E119: on the cool laptop, a pass of 8 tokens with 4 rows per group needs 9% less energy than with the confirmed 2 rows and takes 1% longer (E107).
In long texts, heat probably slows the RAM. Is the shape that makes less heat the faster one there?
E109: with small groups of 2 rows for nearly everything, a pass of 16 tokens costs far less than with the large groups that are best for 8 tokens
(E120, E121). How much of the rest disappears while the pass waits for the slow RAM? That decides whether branches with 15 places pay in long texts
(E103).
E122: on the cool laptop, these small groups make a pass of 8 tokens 8 ms longer, and E109 counts that as a part of what the further tokens cost.
How much is it on the hot laptop? A GPU program that reads in the order of the large groups could win back no more than that.
E123: before its first pass, the engine fixes where each intermediate result lies in the memory. llama-bench does that for passes as long as its
test, llama-server for passes of 512 tokens. If that made short passes slower, every speed with the server would suffer from it.
E124: before the RAM can read from a row, it has to open it, and that makes heat, too. Does the hot RAM let more through if the graphics unit reads
the same bytes from about 256 rows of a matrix at once instead of 2,048? (idea H8, research\new-angles-cooler-ram.md, test 2)

All but E123 run in blocks: a warm-up, and then the confirmed or first shape in turns with what is tested. Every block is a program of its own,
because the shape is fixed when the engine starts. For E109 and E119, a block takes about 10 minutes. The RAM follows a change of heat slowly, so
only the last 3 minutes of a block count, and each tested block is compared with the mean of the blocks before and after it. 4 rows come first,
because the heat of 16 tokens would reach into the block after them. For E122 and E124, blocks of about 2 minutes are enough, because both shapes draw
about the same power. Their first part is left out: after the start of a program, even hot RAM is fast for some seconds. Everything is saved in
results\patches\<time>-hot-shapes-...\. Predictions and limits: experiments\LEDGER.md.
"""
import contextlib
import json
import re
import sys

import many_tokens
import passes
import small_groups
from many_tokens import SHOWS, ram_clock
from passes import bench, gpu_sensors

FOUR = "4 rows, large"
SHAPES = {**small_groups.SHAPES, FOUR: many_tokens.FOUR_ROWS}
USUAL, LESS_HEAT, MORE_TOKENS = (small_groups.CONFIRMED, 8), (FOUR, 8), (small_groups.MIXED, 16)  # shape and tokens of a pass
PLANS = {"both": (USUAL, USUAL, LESS_HEAT, USUAL, MORE_TOKENS, USUAL), "4-rows": (USUAL, USUAL, LESS_HEAT, USUAL),
         "16-tokens": (USUAL, USUAL, MORE_TOKENS, USUAL)}
BLOCK, TRIAL, MINUTES = 2400, 60, 85  # passes in a block, and a limit for the whole test
NO_COOLING = {**passes.COOL, "cooldown_limit_s": 12}  # as planned for E109: no waiting for a cool laptop
SHORTER_PCT = 3.0  # E119
LOW = 16, 26  # GB/s. Between them lies every slow level seen so far (research\stops.md), and the full speed is far above
COLUMNS = {**many_tokens.COLUMNS, "level": ("GB/s while slow", ".1f")}

# E122 and E124: a warm-up with the first shape, then first, second, second, first. So an even change of the laptop favours neither
FEW_ROWS, MANY_ROWS = "256 rows at once", "2048 rows at once"  # for passes of 1 token: one row in each large group, or two in each small one
# Without the switch of patch 0001: with 1 token, the engine never comes to its line in the log, and the check of the log ends the test (25 December 2026)
SHAPES |= {FEW_ROWS: {**passes.STATE, "GGML_VK_RM_KQ": "1"}, MANY_ROWS: {**passes.STATE, "GGML_VK_MMV_LARGE_M": "1"}}
TURNS = {"small-groups": (USUAL, (small_groups.MIXED, 8)), "order": ((FEW_ROWS, 1), (MANY_ROWS, 1))}
WARM_UP, SHORT, SHORT_END_S, SHORT_MINUTES = 1200, 600, 100, 25  # passes, passes, the seconds at the end of a block that count, and the limit
COOL_MORE_MS = 8.2  # E120
ORDER_PCT = 3.0     # E124: less than this between the two orders ends the idea

# E123: passes with places that are planned for so many tokens. 496 tokens stand before them, or the context would be too short for a plan of 512
PLANNED, BEFORE, PLACES_PASSES, PLACES_MINUTES = (512, 16, 16, 512), 496, 30, 10
PLACES_SAVE_PCT = 2.0


def time_block(s, gpu, counters, number, shape, tokens, size):
    """One program with so many passes. Returns what many_tokens.block() says about it, and how much the RAM let through while it was slow."""
    proc, files = s.start(f"block-{number}", passes.bench_cmd(str(tokens), size), SHAPES[shape])
    with many_tokens.Meters(proc, files[1], gpu, counters) as meters:
        out, log = s.finish(proc, files, limit=60 * 25)
    passes.ready()
    ms, silent = passes.samples(out).get(tokens, []), passes.silent(SHAPES[shape], log)
    problem = (f"the log does not confirm {', '.join(silent)}" if silent else
               "times are missing" if len(ms) != size or 1 not in meters.begins else meters.problem)
    if problem:
        raise passes.Ended(f"block {number}, {shape}, {tokens} tokens: {problem}")
    b = many_tokens.block(s, meters, meters.begins[1], tokens, ms)
    over = b["begin"] + b["length"]
    b["end"]["level"] = passes.middle([x for x in meters.gbs(over - min(many_tokens.END_S, b["length"]), over) if LOW[0] < x < LOW[1]])
    return {"shape": shape, **b}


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


def means(blocks, name):
    """The mean of every value over the ends of all blocks with this shape."""
    ends = [b["end"] for b in blocks if b["shape"] == name]
    return {key: many_tokens.average([x[key] for x in ends]) for key in COLUMNS}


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


def judge_small_groups(blocks):
    """E122: large and small groups, both with 8 tokens."""
    usual, small = (means(blocks, name) for name, _ in TURNS["small-groups"])
    more = small["ms"] - usual["ms"]
    return [f"- **Small groups make a pass of 8 tokens {abs(more):.1f} ms {'longer' if more > 0 else 'shorter'}:** {small['ms']:.1f} instead of "
            f"{usual['ms']:.1f} ms. On the cool laptop, they made it {COOL_MORE_MS} ms longer (E120).",
            f"- **An eighth of that, {more / 8:.2f} ms, is in E109's price of each token above 8.** What is left without it is the least that a GPU program "
            "could reach that only reads in another order.",
            f"- The RAM moves {small['gb']:.2f} instead of {usual['gb']:.2f} GB per pass, at {small['gbs']:.1f} instead of {usual['gbs']:.1f} GB/s. While it "
            f"is slow, it lets {small['level']:.1f} instead of {usual['level']:.1f} GB/s through. The chip draws {small['chip_w']:.1f} instead of "
            f"{usual['chip_w']:.1f} W."]


def judge_order(blocks):
    """E124: passes of 1 token that read the same bytes in two orders."""
    few, many = (means(blocks, name) for name, _ in TURNS["order"])
    more, level = (100 * (few[key] / many[key] - 1) for key in ("gbs", "level"))
    return [f"- **{FEW_ROWS}: {few['gbs']:.1f} GB/s. {MANY_ROWS}: {many['gbs']:.1f} GB/s.** So few rows get {abs(more):.1f}% {'more' if more > 0 else 'less'} "
            f"through. While the RAM is slow: {few['level']:.1f} against {many['level']:.1f} GB/s, {level:+.1f}%.",
            f"- A pass of 1 token takes {few['ms']:.1f} against {many['ms']:.1f} ms and moves {few['gb']:.2f} against {many['gb']:.2f} GB. {few['slow']:.0%} "
            f"and {many['slow']:.0%} of the readings were slow, and the chip drew {few['chip_w']:.1f} and {many['chip_w']:.1f} W.",
            f"- **{'Ended' if abs(more) < ORDER_PCT else 'Goes on'}.** Less than {ORDER_PCT:g}% between the two ends the idea of a cooler order."]


def run_blocks(s, plan):
    """Times the blocks of a plan, (shape, tokens, passes) each. The finished ones are saved after every block."""
    try:
        counters = ram_clock.Counters()
    except (SystemExit, OSError) as e:
        raise passes.Ended(f"the counters of the RAM cannot be read: {e}") from None
    blocks = []
    with contextlib.closing(gpu_sensors.GpuSensors()) as gpu:
        many_tokens.check_memory(s, NO_COOLING)
        for number, (shape, tokens, size) in enumerate(plan):
            print(f"block {number}: {shape}, {size} passes of {tokens} tokens", flush=True)
            blocks.append(time_block(s, gpu, counters, number, shape, tokens, size))
            print("  at its end: {ms:.1f} ms, {gbs:.1f} GB/s, chip {chip_w:.1f} W".format(**blocks[-1]["end"]), flush=True)
            (s.folder / "blocks.json").write_text(json.dumps(blocks, indent=1), encoding="utf-8")
    s.save(f"The last {many_tokens.END_S} s of each block", [*table(blocks), "", "Means, except for the column Median. GB/s: read and written together."])
    s.save("Minute by minute", minutes(blocks))
    return blocks


def hot(s, plan, size):
    """E109 and E119."""
    blocks, trial = run_blocks(s, [(*x, size) for x in plan]), size < BLOCK
    for i, tested in enumerate(plan):
        if tested == LESS_HEAT:
            s.save("E119: 4 rows instead of 2", judge_shape(blocks[i - 1:i + 2], trial))
        elif tested == MORE_TOKENS:
            s.save(f"E109: what a token above 8 costs on the hot laptop, with this shape for 16 tokens: {MORE_TOKENS[0]}",
                   many_tokens.judge_blocks(blocks[i - 1:i + 2], "this was only a trial" if trial else None))


def in_turns(s, what):
    """E122 and E124."""
    many_tokens.END_S = SHORT_END_S  # many_tokens.block() takes it from there
    one, other = TURNS[what]
    blocks = run_blocks(s, [(*one, WARM_UP), *((*x, SHORT) for x in (one, other, other, one))])[1:]
    if what == "order":
        s.save("E124: the same bytes in two orders", judge_order(blocks))
    else:
        s.save("E122: what small groups cost with 8 tokens on the hot laptop", judge_small_groups(blocks))


def buffers(log):
    """How large the buffer for the intermediate results was in each test of llama-bench, in MiB. It shows whether the plans really differed."""
    parts = re.split(r"benchmark \d+/\d+: starting", log)[1:]
    found = [next(iter(re.findall(r"Vulkan0\s+compute buffer size\s*=\s*([\d.]+) MiB", part)[-1:]), "not in the log") for part in parts]
    return found if len(found) == len(PLANNED) else ["not in the log"] * len(PLANNED)


def places(s):
    """E123. Both passes that matter: 8 tokens with the confirmed shape, and 16 with the best one for them."""
    many_tokens.check_memory(s, NO_COOLING)
    lines, words = ["| Shape | Tokens | Places planned for | Buffer, MiB | ms per pass, median |", "|---" * 5 + "|"], []
    for shape, tokens in (USUAL, MORE_TOKENS):
        cmd = [*passes.bench_cmd(str(tokens), PLACES_PASSES), "-d", str(BEFORE), "-ub", ",".join(map(str, PLANNED))]
        out, log = s.finish(*s.start(f"places-{tokens}", cmd, SHAPES[shape]))
        passes.ready()
        tests, silent = [json.loads(x) for x in out.splitlines() if x.startswith("{")], passes.silent(SHAPES[shape], log)
        if silent or [t["n_ubatch"] for t in tests] != list(PLANNED):
            raise passes.Ended(f"{tokens} tokens: " + (f"the log does not confirm {', '.join(silent)}" if silent else "tests are missing"))
        ms = [passes.middle([ns / 1e6 for ns in t["samples_ns"]]) for t in tests]
        lines += [f"| {shape} | {tokens} | {planned} | {mib} | {x:.1f} |" for planned, mib, x in zip(PLANNED, buffers(log), ms)]
        wide, tight = ([x for planned, x in zip(PLANNED, ms) if planned == n] for n in PLANNED[:2])
        saves = 100 * (1 - many_tokens.average(tight) / many_tokens.average(wide))
        good = saves >= PLACES_SAVE_PCT and max(tight) < min(wide)
        words.append(f"- **{tokens} tokens: {'passed' if good else 'not passed'}.** With places for {PLANNED[1]} tokens, a pass is {abs(saves):.1f}% "
                     f"{'shorter' if saves > 0 else 'longer'} than with places for {PLANNED[0]}.")
    s.save("E123: where the intermediate results lie", [*lines, "", *words, f"- Needed: at least {PLACES_SAVE_PCT:g}% shorter, and both tests with places for "
                                                        f"{PLANNED[1]} tokens faster than both with {PLANNED[0]}."])


def main():
    what = " ".join(sys.argv[1:])
    if what in TURNS:
        with passes.session(f"hot-shapes-{what}", SHORT_MINUTES) as s:
            in_turns(s, what)
    elif what == "places":
        with passes.session("hot-shapes-places", PLACES_MINUTES) as s:
            places(s)
    elif what in (*PLANS, "trial"):
        with passes.session(f"hot-shapes-{what}", MINUTES) as s:
            hot(s, PLANS["both" if what == "trial" else what], TRIAL if what == "trial" else BLOCK)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (passes.Ended, bench.RunError) as e:
        raise SystemExit(str(e))
