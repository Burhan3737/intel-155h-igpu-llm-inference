r"""Why do large groups make a pass of 16 tokens slow in the engine, but not in the lab? A diagnosis, never a published speed.

    python -B engines\patches\large_groups_16.py            all three parts: about 15 minutes (estimated), plus cooling
    python -B engines\patches\large_groups_16.py programs   what the driver says about the compiled programs: about 2 minutes, nothing is timed
    python -B engines\patches\large_groups_16.py steps      single matrices of different widths: about 4 minutes, plus the check of the memory
    python -B engines\patches\large_groups_16.py passes     whole passes, with and without merged steps: about 8 minutes, plus the check of the memory
    python -B engines\patches\passes.py stop                ends any of them within seconds, from anywhere

THE QUESTION. With 2 rows per group, a pass of 16 tokens takes 259 ms with large groups (4 threads that add up their parts in shared memory) and 208 to 214 ms
with small ones (1 thread). With 8 tokens, large groups are the faster ones, 174 against 183 ms (E104, E120, E121). In the lab outside the engine, large groups
stay faster with 16 tokens as well (E125). So something that only the engine has makes them slow. All parts use the project's own build, without a new one.

WORDS. The loss: what large groups take more than small ones. A merged step: the engine compiles the program of a matrix again, together with the small steps
that follow it. That happens for 176 of the 249 matrices of the 9B (E031), and the lab has no such programs.

THE PARTS, with predictions and limits, all fixed before the first run
    programs   Do registers run out? The driver reports it as "Scratch Memory Size". Expected: 0 for both kinds of groups with 8 and 16 tokens (80%).
               If large groups with 16 tokens have more than small ones, that is the cause, and nothing else has to be explained first.
    steps      Plain programs, one matrix at a time, as in the lab. Is the loss there at all? It counts from LOSS_PCT on, for 12288 rows x 4096 columns
               and 16 tokens, and it is absent up to NO_LOSS_PCT. If it is there, the width shows where it comes from:
                                                              2048 instead of 4096 columns     4096 x 12288 instead of 12288 x 4096
                   the first cache is too small for the inputs  no loss (below 0.25)             at least the same loss
                   the end of a group (adding up, storing)      the same loss (above 0.75)       a third of the loss
                   the main loop (registers, compiled code)     half of the loss (about 0.5)     the same loss
               The inputs of 16 tokens have 37 KB with 2048 columns and 74 KB with 4096. As soon as a program uses shared memory, 64 KB of the first cache are
               left (chipsandcheese). The numbers are the loss of the second matrix divided by that of the first.
    passes     The real 9B with 8 and 16 tokens, in four ways: as usual, without merged steps (GGML_VK_DISABLE_CODEGEN), with every step alone
               (GGML_VK_PERF_LOGGER puts a barrier behind each one), and with both. It counts only if the loss as usual is at least REPEATS_MS.
               What takes away two thirds of the loss is its cause. What leaves two thirds of it is not.

WHY ALSO BOTH: without merged steps, more matrices can run at the same time, because a merged step may have to wait for the one before it.

LIMITS OF THE METHOD. Reading the RAM and computing overlap, so a loss shows only as far as computing takes longer than reading. The steps read the same matrix
again and again, but each one is larger than the graphics unit's cache of 4 MB. The barriers of the third way make every pass longer, for both kinds of groups.

Everything is saved in results\patches\<time>-large-groups-16...\.

SOURCES, looked up on 25 December 2026:
    chipsandcheese.com/p/intels-ambitious-meteor-lake-igpu: the first cache shrinks from 160 to 64 KB as soon as a program uses shared memory
    Intel's optimization guide for GPUs, 2025-2, "Thread Mapping and GPU Occupancy": 128 KB of shared memory per core, and the sizes that it is rounded up to
    github.com/intel/intel-graphics-compiler: LowerGEPForPrivMem.cpp (when an array may stay in registers), GenTTI.cpp (when a loop is unrolled)
    llama.cpp b13683, ggml/src/ggml-vulkan/: ggml-vulkan.cpp (barriers, statistics), ggml-vulkan-codegen.cpp (merged steps), mul_mat_vec_base.glsl
"""
import json
import re
import statistics
import sys
import time
from datetime import datetime

import many_tokens
import passes
import small_groups
from passes import bench

LARGE, SMALL = "large groups", "small groups"
SHAPES = {LARGE: many_tokens.TWO_ROWS, SMALL: small_groups.SHAPES[small_groups.BEST]}  # both with 2 rows per group and patches 0001 and 0003
SIZES, MINUTES, LIMIT_S = (8, 16), 40, 300
PARTS = "programs", "steps", "passes"

TELL = {"GGML_VK_CODEGEN_VERBOSE": "1", "GGML_VK_PIPELINE_STATS": "mul_mat_vec"}  # the engine names its merged programs, the driver describes all of them
INTEGER = "_q8_1_"  # part of the name of every program that this test is about
SPILL = re.compile("spill|fill|scratch", re.I)

STEPS = (12288, 2048), (12288, 4096), (4096, 4096), (4096, 12288)  # rows and columns, all in the format Q4_K
NARROW, MAIN, WIDE = STEPS[0], STEPS[1], STEPS[3]
STEP_ORDER = LARGE, SMALL, SMALL, LARGE
LOSS_PCT, NO_LOSS_PCT = 10, 3

USUAL, UNMERGED, ALONE, BOTH = "as usual", "without merged steps", "every step alone", "both"
WAYS = {USUAL: {}, UNMERGED: {"GGML_VK_DISABLE_CODEGEN": "1"}, ALONE: {"GGML_VK_PERF_LOGGER": "1"}}
WAYS[BOTH] = {**WAYS[UNMERGED], **WAYS[ALONE]}
PASSES = 12       # of each size, in every program
REPEATS_MS = 25   # E104 against E120: 45 ms
GONE, THERE = 1 / 3, 2 / 3


def run(s, step, cmd, shape, extra, folder="."):
    """Runs one program and returns its output and its log. Only the switches of the patches are confirmed in the log. Single matrices do without the
    switch for the delta-net steps, because the engine may confirm it only once it reaches such a step."""
    print(f"{datetime.now():%H:%M:%S} {step}", flush=True)
    switches = {k: v for k, v in SHAPES[shape].items() if cmd[0] != passes.CHECK or k not in passes.STATE}
    out, log = s.finish(*s.start(step, cmd, {**switches, **extra}, folder), LIMIT_S)
    passes.ready()  # if the lid was closed or the charger pulled out meanwhile, this program does not count
    if missing := passes.silent(switches, log):
        raise passes.Ended(f"the log does not confirm {', '.join(missing)}")
    return out, log


def short(name):
    return name.replace(" ", "-")


# ---------------------------------------------------------------- what the driver says about the programs

def described(log):
    """[(name, is it a merged program, {statistic: value})] of every integer program for matrices that was compiled."""
    found = []
    for line in log.replace("\r", "").splitlines():
        if m := re.search(r"ggml_vulkan: pipeline stats for (\S+):", line):
            found.append((re.sub(r"_ep\d+$", "", m[1]), bool(re.search(r"_ep\d+$", m[1])), {}))
        elif found and (m := re.match(r"ggml_vulkan:   (\S.*): (\S+)$", line)):
            found[-1][2][m[1]] = m[2]
    return [x for x in found if INTEGER in x[0]]


def number(text):
    try:
        return float(text)
    except ValueError:
        return float(text == "true")


def programs(s):
    """One pass for each number of tokens and kind of groups, so that every program belongs to one of them."""
    rows, kept = [], {}
    for shape in SHAPES:
        for tokens in SIZES:
            _, log = run(s, f"programs-{short(shape)}-{tokens}", passes.bench_cmd(str(tokens), 1), shape, TELL)
            found = described(log)
            kept[f"{shape}, {tokens} tokens"] = found
            for merged in (False, True):
                rows.append((shape, tokens, merged, [facts for _, m, facts in found if m == merged]))
    (s.folder / "programs.json").write_text(json.dumps(kept, indent=1), encoding="utf-8")
    keys = list(dict.fromkeys(key for *_, group in rows for facts in group for key in facts))
    lines = [f"| {' | '.join(['Groups', 'Tokens', 'Merged', 'Programs', *keys])} |", "|---" * (4 + len(keys)) + "|"]
    for shape, tokens, merged, group in rows:
        cells = []
        for key in keys:
            values = sorted(number(facts[key]) for facts in group if key in facts)
            cells.append("" if not values else f"{values[0]:g}" if values[0] == values[-1] else f"{values[0]:g} to {values[-1]:g}")
        lines.append(f"| {' | '.join([shape, str(tokens), 'yes' if merged else 'no', str(len(group)), *cells])} |")
    s.save("What the driver says about the programs", [*lines, "", "The lowest and the highest value of all formats and sizes.", "", judge_programs(rows, keys)])


def judge_programs(rows, keys):
    spills = [key for key in keys if SPILL.search(key)]
    if not spills or any(not sum(len(group) for a, b, _, group in rows if (a, b) == (shape, tokens)) for shape in SHAPES for tokens in SIZES):
        return "**No verdict,** because the driver does not report spilled registers, or programs are missing."
    most = {shape: max(number(facts.get(key, "0")) for a, tokens, _, group in rows if (a, tokens) == (shape, 16) for facts in group for key in spills)
            for shape in SHAPES}
    if most[LARGE] > most[SMALL]:
        return (f"**Registers run out only, or more, in large groups with 16 tokens:** {most[LARGE]:g} against {most[SMALL]:g} bytes. That is a cause that can be "
                "removed in the source code.")
    return f"**Registers are not the cause:** with 16 tokens, large groups have {most[LARGE]:g} bytes of scratch memory, and small ones {most[SMALL]:g}."


# ---------------------------------------------------------------- single matrices

def step_name(size, tokens):
    return f"{passes.size_name('q4_K', *size)}_{tokens}"


def step_file(s):
    """Like passes.size_file(), but with more than one number of tokens."""
    file = s.folder / "steps.txt"
    file.write_text("".join(
        f"{passes.MUL_MAT} 0 {rows} {n} 1 1 0 2 {passes.FORMAT_NUMBERS['q4_K']} {columns} {rows} 1 1 0 0 0 0 0 {columns} {n} 1 1 0 0 0 0 {step_name((rows, columns), n)}\n"
        for rows, columns in STEPS for n in SIZES), encoding="utf-8", newline="\n")
    return str(file)


def steps(s):
    """Large, small, small, large, so that a laptop that gets warmer favours neither."""
    cmd, wanted, found = [passes.CHECK, "perf", "-b", "Vulkan0", "--test-file", step_file(s)], {step_name(x, n) for x in STEPS for n in SIZES}, []
    for i, shape in enumerate(STEP_ORDER):
        out, log = run(s, f"steps-{i + 1}-{short(shape)}", cmd, shape, TELL, passes.PATCHED)  # the program takes its DLLs from the folder in which it runs
        ms = {name: float(us) / 1000 for name, us in re.findall(r"MUL_MAT\(name=([^,]+),.* \d+ runs - +([\d.]+) us/run", out)}
        if set(ms) != wanted:
            raise passes.Ended(f"times are missing, only {len(ms)} of {len(wanted)} steps were found")
        if len(described(log)) < len(SIZES):
            raise passes.Ended("the log does not show the integer programs, so these steps ran in others")
        found.append((shape, ms))
        (s.folder / "steps.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    pairs = [dict(found[:2]), dict(found[2:])]  # each has one run with large and one with small groups
    lines = ["| Rows x columns | Tokens | Large groups, ms | Small groups, ms | Loss, ms | Loss | Inputs, KB |", "|---" * 7 + "|"]
    loss = {}
    for size in STEPS:
        for n in SIZES:
            name = step_name(size, n)
            large, small = (statistics.mean(p[shape][name] for p in pairs) for shape in SHAPES)
            loss[size, n] = large - small, 100 * (large / small - 1), [p[LARGE][name] - p[SMALL][name] for p in pairs]
            lines.append(f"| {size[0]} x {size[1]} | {n} | {large:.3f} | {small:.3f} | {loss[size, n][0]:+.3f} | {loss[size, n][1]:+.1f}% | {n * size[1] * 9 / 8 / 1000:.0f} |")
    s.save("Single matrices, plain programs", [*lines, "", "Means of two runs. Negative: large groups are faster.", "", judge_steps(loss)])


def judge_steps(loss):
    ms, percent, both = loss[MAIN, 16]
    if percent <= NO_LOSS_PCT:
        return (f"**Plain programs have no loss** ({percent:+.1f}%, at most {NO_LOSS_PCT}% allowed for this). So the cause is something that only whole passes have: "
                "merged steps, steps at the same time, or the other formats. The part \"passes\" decides between the first two.")
    if percent < LOSS_PCT or min(both) <= 0:
        return f"**Open.** The loss is {percent:+.1f}%, and at least {LOSS_PCT}% on average, with a loss in both pairs, were needed to look for its cause here."
    narrow, wide = loss[NARROW, 16][0] / ms, loss[WIDE, 16][0] / ms
    cause = ("The first cache is too small for the inputs" if narrow < 0.25 and wide > 0.6 else
             "The end of a group costs too much" if narrow > 0.75 and wide < 0.6 else
             "The main loop is slower, so registers or compiled code" if 0.35 <= narrow <= 0.65 and wide > 0.6 else "No single cause fits")
    return (f"**Plain programs have the loss, too** ({percent:+.1f}%). With 2048 columns, it is {narrow:.2f} times as large, and with 4096 rows of 12288 columns "
            f"{wide:.2f} times. **{cause}.**")


# ---------------------------------------------------------------- whole passes

def by_rows(log):
    """{rows of the matrix: ms in a pass of 16 tokens}, the median of the passes, if the GPU log names the rows."""
    parts, found = re.split(r"benchmark (\d+)/\d+: prompt run \d+/\d+", log)[1:], {}
    texts = [text for k, text in zip(parts[::2], parts[1::2]) if int(k) == SIZES.index(16) + 1]
    for text in texts:
        times = {}
        for step, us in re.findall(r"^(.*): \d+ x \S+ us = (\S+) us", text, re.M):
            if m := re.search(r"\bm=(\d+)", step):
                times[int(m[1])] = times.get(int(m[1]), 0) + float(us) / 1000
        for rows, ms in times.items():
            found.setdefault(rows, []).append(ms)
    return {rows: statistics.median(ms) for rows, ms in sorted(found.items())}


def whole_passes(s):
    """Every combination once, then all of them again in the opposite order."""
    order = [(way, shape) for way in WAYS for shape in SHAPES]
    times, rows = {x: [] for x in order}, {}
    try:
        for i, (way, shape) in enumerate([*order, *reversed(order)]):
            s.step = "rest"
            time.sleep(many_tokens.REST_S)
            out, log = run(s, f"passes-{i + 1:02d}-{short(way)}-{short(shape)}", passes.bench_cmd(",".join(map(str, SIZES)), PASSES), shape, WAYS[way])
            ms = passes.samples(out)
            if set(ms) != set(SIZES) or any(len(x) != PASSES for x in ms.values()):
                raise passes.Ended("times are missing")
            on = re.search(r"ggml_vulkan: codegen: (on|off)", log)
            if on and (on[1] == "off") != ("GGML_VK_DISABLE_CODEGEN" in WAYS[way]):
                raise passes.Ended(f"merged steps are {on[1]}, which is wrong here")
            times[way, shape].append({n: statistics.median(x) for n, x in ms.items()})
            if way == ALONE and shape not in rows:
                rows[shape] = by_rows(log)
            print("  " + ", ".join(f"{n} tokens {x:.1f} ms" for n, x in times[way, shape][-1].items()), flush=True)
    finally:
        (s.folder / "passes.json").write_text(json.dumps([[*x, ms] for x, ms in times.items()], indent=1), encoding="utf-8")
        report_passes(s, times, rows)


def report_passes(s, times, rows):
    if not all(times.values()):
        return s.save("Whole passes", ["**No verdict,** because combinations are missing."])
    lines, loss = ["| Way | Tokens | Large groups, ms | Small groups, ms | Loss, ms |", "|---" * 5 + "|"], {}
    for way in WAYS:
        for n in SIZES:
            large, small = ([x[n] for x in times[way, shape]] for shape in SHAPES)
            loss[way, n] = statistics.mean(large) - statistics.mean(small)
            lines.append(f"| {way} | {n} | {many_tokens.with_range(large, 1, statistics.mean)} | {many_tokens.with_range(small, 1, statistics.mean)} | {loss[way, n]:+.1f} |")
    s.save("Whole passes", [*lines, "", f"Means of two programs with {PASSES} passes each, in brackets both of them. Negative: large groups are faster.", "",
                            *judge_passes(loss, all(len(x) == 2 for x in times.values()))])
    if set(rows) == set(SHAPES) and rows[LARGE] and rows[LARGE].keys() == rows[SMALL].keys():
        s.save("Every step alone: which matrices lose?", [
            "| Rows | Large groups, ms | Small groups, ms | Loss, ms |", "|---" * 4 + "|",
            *(f"| {m} | {rows[LARGE][m]:.1f} | {rows[SMALL][m]:.1f} | {rows[LARGE][m] - rows[SMALL][m]:+.1f} |" for m in rows[LARGE]), "",
            "A pass of 16 tokens, by the clock of the graphics unit. The word table has its own row, and it always runs in small groups."])
    else:
        s.save("Every step alone: which matrices lose?", ["The GPU log does not name the rows of the matrices in the expected way. It is kept beside this file."])


def judge_passes(loss, complete):
    usual = loss[USUAL, 16]
    if not complete:
        return ["**No verdict,** because runs are missing."]
    if usual < REPEATS_MS:
        return [f"**No verdict,** because the loss as usual is only {usual:.1f} ms. At least {REPEATS_MS} ms were needed."]
    lines = []
    for way in (UNMERGED, ALONE, BOTH):
        share = loss[way, 16] / usual
        lines.append(f"- **{way.capitalize()}:** {share:.0%} of the loss " + (
            "is left. **So that is its cause.**" if share <= GONE else "is left, so that is not its cause." if share >= THERE else "is left, so that is a part of it."))
    return lines


def main():
    given = sys.argv[1:]
    if len(given) > 1 or given and given[0] not in PARTS:
        raise SystemExit(__doc__)
    chosen = given or PARTS
    with passes.session("-".join(["large-groups-16", *given]), MINUTES) as s:
        if "programs" in chosen:
            programs(s)
        if set(chosen) & {"steps", "passes"}:
            many_tokens.check_memory(s)
        if "steps" in chosen:
            steps(s)
        if "passes" in chosen:
            whole_passes(s)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (passes.Ended, bench.RunError) as e:
        raise SystemExit(str(e))
