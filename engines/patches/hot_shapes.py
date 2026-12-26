r"""Questions for the hot laptop, where the RAM decides (E109, E119, E122 to E124, E128, E142). A diagnosis, never a published speed.

    python -B engines\patches\hot_shapes.py both           E109 and E119 together: about 65 minutes, right after other long runs
    python -B engines\patches\hot_shapes.py 4-rows         E119 alone, about 45 minutes
    python -B engines\patches\hot_shapes.py 16-tokens      E109 alone, about 45 minutes
    python -B engines\patches\hot_shapes.py small-groups   E122: about 16 minutes, right after one of those above
    python -B engines\patches\hot_shapes.py order          E124: about 15 minutes, also on the hot laptop
    python -B engines\patches\hot_shapes.py shared         E128: about 17 minutes, 20 at most, also on the hot laptop. Needs the build with patch 0014,
                                                           and check_shared.py has to pass before. "shared --engine NAME" takes another folder in
                                                           engines\ instead of llama.cpp-b13683-shared
    python -B engines\patches\hot_shapes.py threads        E142: about 14 minutes, 17 at most, right after other long runs. Before it, both check_shared.py
                                                           and "check_shared.py 64" have to pass. It takes --engine NAME, too
    python -B engines\patches\hot_shapes.py word-table     large groups for the word table as well: about 15 minutes, also on the hot laptop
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
E128: with shared inputs (patch 0014), the graphics unit also reads from only 256 rows at once, and 8 rows share the inputs that they need. Outside the
engine, that took 16% less time on the hot laptop (E126, E127). How much is left of it in whole passes, and what does a token above 8 cost then?
E142: shared inputs with 64 instead of 32 threads per group, so the graphics unit reads from 128 rows at once instead of 256. Does that save time on the hot
laptop, with 8 tokens? Expected, written down before any run: 2% less time per pass (from 8% less to 5% more), and 35% that it passes. Limit: at least 3% less
in both pairs of blocks. No verdict unless the RAM delivers less than 28 GB/s in both blocks with 32 threads: that is about the middle between its full speed
(33) and the slow level with this program (22.4, E128). The share of slow readings decides nothing.
The word table: with more than 12,288 rows, it is the one matrix that keeps small groups in the confirmed shape. Large ones should save about 3.5 ms per
pass (calculated from E122). That is only 1.5%, so this test may well show nothing.

All but E123 run in blocks: a warm-up, and then the confirmed or first shape in turns with what is tested. Every block is a program of its own,
because the shape is fixed when the engine starts. For E109 and E119, a block takes about 10 minutes. The RAM follows a change of heat slowly, so
only the last 3 minutes of a block count, and each tested block is compared with the mean of the blocks before and after it. 4 rows come first,
because the heat of 16 tokens would reach into the block after them. For all others, blocks of about 2 minutes have to be enough. Their first part is
left out: after the start of a program, even hot RAM is fast for some seconds. Everything is saved in results\patches\<time>-hot-shapes-...\.
Predictions and limits: experiments\LEDGER.md.
"""
import contextlib
import json
import re
import sys

import many_tokens
import passes
import shared_inputs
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
# Without the switch of patch 0001: with 1 token, the engine never comes to its line in the log, and the check of the log ends the test (25 December 2026).
# 256 rows need both switches. With the first one alone, the larger matrices keep small groups, and those read from 1,024 rows at once
SHAPES |= {FEW_ROWS: {**passes.STATE, "GGML_VK_RM_KQ": "1", "GGML_VK_MMV_LARGE_M": "300000"}, MANY_ROWS: {**passes.STATE, "GGML_VK_MMV_LARGE_M": "1"}}
TABLES = "2 rows, large for the word table, too"
SHAPES[TABLES] = {**many_tokens.TWO_ROWS, "GGML_VK_MMVQ_LARGE_M": "300000"}
TURNS = {"small-groups": (USUAL, (small_groups.MIXED, 8)), "order": ((FEW_ROWS, 1), (MANY_ROWS, 1)), "word-table": (USUAL, (TABLES, 8))}
WARM_UP, SHORT, SHORT_END_S, SHORT_MINUTES = 1200, 600, 100, 25  # passes, passes, the seconds at the end of a block that count, and the limit
COOL_MORE_MS = 8.2  # E120
ORDER_PCT = 3.0     # E124: less than this between the two orders ends the idea

# E128: shape, tokens and passes of each block. That makes 4 minutes for the warm-up and a little over 2 for each other block, by the times that E122 measured
# and E128 expects. If the new program were 10% slower than the confirmed shape instead, all of it would still fit into the 20 minutes
NEW = shared_inputs.NEW
SHAPES[NEW] = shared_inputs.SWITCHES
SHARED = (*USUAL, 1000), (*USUAL, 540), (NEW, 8, 640), (NEW, 16, 580), (NEW, 8, 640), (*USUAL, 540)
SHARED_MINUTES = 20
SHARED_PCT, SHARED_EACH_MS = 5.0, 2.8  # its limits, fixed before any run: so much less time with 8 tokens in both pairs, so much more for each token above 8
HOT_GBS = 26  # the laptop is hot if both blocks with the confirmed shape get less through. Hot, it was 23.6 to 25.2 so far, cool 32.7 (E109, E122)

# E142: the warm-up has the confirmed shape, because that heats more (E128). By E128's times, that makes 3 minutes for it and 2 for each other block. If 64
# threads were 10% slower, all of it would still fit into the time. The first run (26 December 2026) ended after 13 minutes, before its last block
MORE_THREADS = "shared inputs, 64 threads"
SHAPES[MORE_THREADS] = {**shared_inputs.SWITCHES, "GGML_VK_MMVQ_SHARED_THREADS": "64"}
THREADS = (*USUAL, 700), (NEW, 8, 520), (MORE_THREADS, 8, 520), (MORE_THREADS, 8, 520), (NEW, 8, 520)
THREADS_MINUTES, THREADS_END_S = 17, 90  # the seconds at the end of a block that count: with 100, a faster block would keep more of its fast start
THREADS_PCT, THREADS_HOT_GBS = 3.0, 28   # its limits, fixed before any run

# E123: passes with places that are planned for so many tokens. 496 tokens stand before them, or the context would be too short for a plan of 512
PLANNED, BEFORE, PLACES_PASSES, PLACES_MINUTES = (512, 16, 16, 512), 496, 30, 10
PLACES_SAVE_PCT = 2.0


def time_block(s, gpu, counters, number, shape, tokens, size, folder):
    """One program with so many passes. Returns what many_tokens.block() says about it, and how much the RAM let through while it was slow."""
    proc, files = s.start(f"block-{number}", passes.bench_cmd(str(tokens), size, folder), SHAPES[shape])
    with many_tokens.Meters(proc, files[1], gpu, counters) as meters:
        out, log = s.finish(proc, files, limit=60 * 25)
    passes.ready()
    ms, silent = passes.samples(out).get(tokens, []), shared_inputs.silent(SHAPES[shape], log, tokens)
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


def judge_tables(blocks):
    """The confirmed shape, without and with large groups for the word table, both with 8 tokens."""
    usual, large = (means(blocks, name) for name, _ in TURNS["word-table"])
    more = large["ms"] - usual["ms"]
    return [f"- **With large groups for the word table as well, a pass of 8 tokens is {abs(more):.1f} ms {'longer' if more > 0 else 'shorter'}:** "
            f"{large['ms']:.1f} instead of {usual['ms']:.1f} ms, {100 * more / usual['ms']:+.1f}%. Expected: about 3.5 ms shorter (calculated from E122).",
            f"- While the RAM is slow, it lets {large['level']:.1f} instead of {usual['level']:.1f} GB/s through. The chip draws {large['chip_w']:.1f} instead of "
            f"{usual['chip_w']:.1f} W.",
            "- **No limit was fixed.** Less than 3% is noise. The helper's word table is not in these passes. passes.py helper times it on its own."]


def judge_shared(blocks):
    """E128. The blocks: the confirmed shape, shared inputs with 8, with 16 and again with 8 tokens, the confirmed shape."""
    first, eight, sixteen, again, last = (b["end"] for b in blocks)
    usual, new = ({key: (a[key] + b[key]) / 2 for key in COLUMNS} for a, b in ((first, last), (eight, again)))
    less = [100 * (1 - b["ms"] / a["ms"]) for a, b in ((first, eight), (last, again))]
    each, hot = (sixteen["ms"] - min(usual["ms"], new["ms"])) / 8, max(first["gbs"], last["gbs"]) < HOT_GBS
    word = {True: "passed", False: "not passed"} if hot else dict.fromkeys((True, False), "no verdict")
    return [f"- **8 tokens: {word[min(less) >= SHARED_PCT]}.** Shared inputs take {less[0]:.1f} and {less[1]:.1f}% less time than the confirmed "
            f"shape in the two pairs of blocks, on average {new['ms']:.1f} instead of {usual['ms']:.1f} ms. Needed: at least {SHARED_PCT:g}% in both. Expected: 13% (5 to "
            "18).",
            f"- **More tokens: {word[each <= SHARED_EACH_MS]}.** A pass of 16 tokens takes {sixteen['ms']:.1f} ms. Against 8 tokens with the faster of "
            f"the two shapes, each token above 8 costs {each:.2f} ms. Allowed: {SHARED_EACH_MS} ms. Expected: 2.5 ms (1.5 to 5).",
            f"- **The RAM:** {new['gbs']:.1f} instead of {usual['gbs']:.1f} GB/s with 8 tokens, and {sixteen['gbs']:.1f} with 16. While it is slow, it lets "
            f"{new['level']:.1f} instead of {usual['level']:.1f} GB/s through, and {sixteen['level']:.1f} with 16. A pass moves {new['gb']:.2f} instead of {usual['gb']:.2f} GB, "
            f"and {sixteen['gb']:.2f} with 16. The chip draws {new['chip_w']:.1f} instead of {usual['chip_w']:.1f} W, and {sixteen['chip_w']:.1f} with 16.",
            f"- **Was the laptop hot? {'Yes' if hot else 'No, so this test says nothing about long texts'}.** With the confirmed shape, the RAM delivered {first['gbs']:.1f} and "
            f"{last['gbs']:.1f} GB/s. Below {HOT_GBS} in both blocks counts as hot. {usual['slow']:.0%} of the readings were slow.",
            "- **Not in these passes:** scoring more than one token, and the processor's part of N10, about 0.7 ms for each token above 8 (calculated)."]


def run_blocks(s, plan, folder=passes.PATCHED):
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
            blocks.append(time_block(s, gpu, counters, number, shape, tokens, size, folder))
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
    """E122, E124 and the word table."""
    many_tokens.END_S = SHORT_END_S  # many_tokens.block() takes it from there
    one, other = TURNS[what]
    blocks = run_blocks(s, [(*one, WARM_UP), *((*x, SHORT) for x in (one, other, other, one))])[1:]
    if what == "order":
        s.save("E124: the same bytes in two orders", judge_order(blocks))
    elif what == "word-table":
        s.save("Large groups for the word table as well", judge_tables(blocks))
    else:
        s.save("E122: what small groups cost with 8 tokens on the hot laptop", judge_small_groups(blocks))


def shared(s):
    """E128. All blocks run from the same new build, so only the switches differ."""
    many_tokens.END_S = SHORT_END_S
    s.save("The engine", [shared_inputs.engine(timed=True)])
    s.save("E128: shared inputs on the hot laptop", judge_shared(run_blocks(s, SHARED, shared_inputs.FOLDER)[1:]))


def judge_threads(blocks):
    """E142. The blocks: shared inputs with 32, 64, 64 and 32 threads per group, all with 8 tokens."""
    first, one, two, last = (b["end"] for b in blocks)
    usual, more = ({key: (a[key] + b[key]) / 2 for key in COLUMNS} for a, b in ((first, last), (one, two)))
    less = [100 * (1 - b["ms"] / a["ms"]) for a, b in ((first, one), (last, two))]
    hot = max(first["gbs"], last["gbs"]) < THREADS_HOT_GBS
    word = "no verdict" if not hot else "passed" if min(less) >= THREADS_PCT else "not passed"
    return [f"- **64 threads per group: {word}.** They take {less[0]:.1f} and {less[1]:.1f}% less time than 32 in the two pairs of blocks (a minus: more time), on "
            f"average {more['ms']:.1f} instead of {usual['ms']:.1f} ms. Needed: at least {THREADS_PCT:g}% in both. Expected: 2% (from 8% less to 5% more).",
            f"- **The RAM:** {more['gbs']:.1f} instead of {usual['gbs']:.1f} GB/s. A pass moves {more['gb']:.2f} instead of {usual['gb']:.2f} GB. The chip draws "
            f"{more['chip_w']:.1f} instead of {usual['chip_w']:.1f} W.",
            f"- **Was the laptop hot? {'Yes' if hot else 'Not in both blocks, so this test says nothing about long texts'}.** With 32 threads, the RAM delivered "
            f"{first['gbs']:.1f} and {last['gbs']:.1f} GB/s. Below {THREADS_HOT_GBS} in both blocks counts as hot. The share of slow readings decides nothing."]


def threads(s):
    """E142. All blocks run from the same build, so only the switches differ."""
    many_tokens.END_S = THREADS_END_S
    s.save("The engine", [shared_inputs.engine(timed=True, threads=(32, 64))])
    s.save("E142: 64 instead of 32 threads per group on the hot laptop", judge_threads(run_blocks(s, THREADS, shared_inputs.FOLDER)[1:]))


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
    given = sys.argv[1:]
    what = " ".join(shared_inputs.take_engine(given) if given[:1] in (["shared"], ["threads"]) else given)  # the other tests have their fixed folders
    if what in TURNS:
        with passes.session(f"hot-shapes-{what}", SHORT_MINUTES) as s:
            in_turns(s, what)
    elif what == "shared":
        with passes.session("hot-shapes-shared", SHARED_MINUTES) as s:
            shared(s)
    elif what == "threads":
        with passes.session("hot-shapes-threads", THREADS_MINUTES) as s:
            threads(s)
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
