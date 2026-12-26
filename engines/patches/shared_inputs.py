r"""From how many tokens on does the GPU program with shared inputs pay on the cool laptop? A diagnosis, never a published speed.

    python -B engines\patches\shared_inputs.py                  about 7 minutes, plus cooling
    python -B engines\patches\shared_inputs.py --engine NAME    the same with another folder in engines\ instead of llama.cpp-b13683-shared
    python -B engines\patches\passes.py stop                    ends it within seconds, from anywhere

It needs the build with patch 0014 (engines\patches\branches\build.py), and check_shared.py has to pass before, for the same folder. check_shared.py and
hot_shapes.py take the build, its switches and the option --engine from here.

WHY. On the hot laptop, the RAM decides how long a pass takes, and there the new program gets more out of it (E126 to E128). In short answers, the RAM mostly
runs at full speed. There, the same way of working took 6% more time than P7's shape with 8 tokens, and 12% less than small groups with 16 (E126, outside the
engine). So for short answers, it may only pay from a certain number of tokens on. GGML_VK_MMVQ_SHARED_FROM sets this number, and this test looks for it.

HOW. Four rounds with three programs, all from the same build. From round to round, the order of programs and sizes turns around:
    P7              today's program in the confirmed shape: 2 rows in large groups, with 2 to 8 tokens
    small groups    today's best shape for more than 8 tokens: large groups only for up to 32 rows (E120, E121)
    shared inputs   the new program, with all sizes

RULE, fixed before the first run: shared inputs are used in short answers from the smallest number of tokens on, at which they take no longer than today's best
shape, and no longer at any larger size either. All by the medians of the four rounds. For long texts, E128 decides. There is no verdict if P7 needs more than
185 ms for 8 tokens in any round: on the cool laptop, it took 173 to 178 (E104, E120), and once the RAM slows down, 193 and more (E122).

EXPECTED, written down on 25 December 2026, before the patch was compiled, and calculated from E126: 181 ms with 8 tokens (174-192) against 174 with P7. 188 ms
with 16 (178-205) against 208 with small groups. So the number is 9 (65%), or between 5 and 8 (20%).

Everything is saved in results\patches\<time>-shared-inputs\.
"""
import json
import re
import sys
import time
from datetime import datetime

import many_tokens
import passes
import small_groups
from many_tokens import with_range
from passes import bench

FOLDER = "engines/llama.cpp-b13683-shared"  # the confirmed build with patch 0014. The option --engine changes it, see take_engine()
SWITCHES = {**many_tokens.TWO_ROWS, "GGML_VK_MMVQ_SHARED_FROM": "2"}  # on top of P7's shape, which the 48 matrices with only 32 rows keep
FORMATS = "q4_K", "q5_K", "q6_K"  # of the 9B's other matrices
PASSED = "**Everything passed** for {} with {} threads per group."  # what check_shared.py writes, and what a timed test looks for

P7, SMALL, NEW = "P7", "small groups", "shared inputs"
PROGRAMS = {P7: (many_tokens.TWO_ROWS, (2, 4, 5, 6, 8)), SMALL: (small_groups.SHAPES[small_groups.MIXED], (9, 12, 16)),
            NEW: (SWITCHES, (2, 4, 5, 6, 8, 9, 12, 16))}
SIZES = PROGRAMS[NEW][1]
ROUNDS, PASSES, MINUTES = 4, 12, 25  # the longest program has about 18 s of passes, see REST_S in many_tokens.py
SO_FAR_MS = 4.3  # for each token above 8, E120
COOL_MS = 185    # see RULE


def take_engine(given):
    """Uses the folder that "--engine NAME" names from now on, if the command line has that option. Returns the rest of the command line."""
    global FOLDER
    if "--engine" in given:
        at = given.index("--engine")
        name, given = "".join(given[at + 1:at + 2]), given[:at] + given[at + 2:]
        FOLDER = f"engines/{name}"
        if not re.fullmatch(r"[\w.-]*\w", name):
            raise passes.Ended("--engine needs the name of a folder in engines\\, such as llama.cpp-b13683-shared")
    return given


def engine(timed=False, threads=(32,)):
    """Which build this is, for the results. Ends the test if there is none, or before a timed test, if exactly this DLL has not passed check_shared.py with
    each of these numbers of threads per group."""
    dll = passes.ROOT / FOLDER / "ggml-vulkan.dll"
    if not dll.exists():
        raise passes.Ended(f"there is no build in {FOLDER} yet")
    digest = bench.sha256_file(dll)[:16]
    checks = [p.read_text(encoding="utf-8") for p in passes.RESULTS.glob("*-check-shared/summary.md")] if timed else []
    for n in threads if timed else ():
        if not any(digest in x and PASSED.format(FOLDER, n) in x for x in checks):
            raise passes.Ended(f"check_shared.py has not passed yet for the DLL in {FOLDER} ({digest}...) with {n} threads per group")
    return f"Build: `{FOLDER}`, its ggml-vulkan.dll has the SHA-256 `{digest}`..."


def silent(extra, log, tokens=None):
    """What the log does not confirm: switches, and with shared inputs also the formats that have to use them. tokens: if all passes had this size, the first
    one with shared inputs has to have it, too."""
    formats, first = FORMATS if "GGML_VK_MMVQ_SHARED_FROM" in extra else (), f"first with {tokens} tokens" if tokens else ""
    used = f"{extra.get('GGML_VK_MMVQ_SHARED_THREADS', 32)} threads.*{first}"
    return [*passes.silent(extra, log), *(f"shared inputs for {x}" for x in formats if not re.search(f"shared inputs in use for {x}: {used}", log))]


def measure(s, name, i):
    """One program. Returns the median time of a pass for each of its sizes. llama-bench runs one pass of every size before it measures that size, so the
    time in which the driver compiles its programs does not count."""
    (extra, sizes), step = PROGRAMS[name], f"round-{i + 1}-{name.replace(' ', '-')}"
    s.step = "rest"
    time.sleep(many_tokens.REST_S)
    print(f"{datetime.now():%H:%M:%S} {step}", flush=True)
    order = ",".join(map(str, sizes[::-1] if i % 2 else sizes))
    out, log = s.finish(*s.start(step, passes.bench_cmd(order, PASSES, FOLDER), extra), many_tokens.LIMIT_S)
    passes.ready()  # if the lid was closed or the charger pulled out meanwhile, this program does not count
    ms, missing = passes.samples(out), silent(extra, log)
    if missing or set(ms) != set(sizes):
        raise passes.Ended(f"{step}: " + (f"the log does not confirm {', '.join(missing)}" if missing else "times are missing"))
    return {n: passes.middle(ms[n]) for n in sizes}


def time_sizes(s):
    found = {name: [] for name in PROGRAMS}
    try:
        for i in range(ROUNDS):
            for name in reversed(PROGRAMS) if i % 2 else PROGRAMS:
                found[name].append(measure(s, name, i))
    finally:
        (s.folder / "sizes.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
        rounds = min(map(len, found.values()))
        if rounds:
            s.save(f"Medians of {PASSES} passes", report(found, rounds))


def report(found, rounds):
    today, new = [{**a, **b} for a, b in zip(found[P7], found[SMALL])][:rounds], found[NEW][:rounds]
    more = {n: [b[n] - a[n] for a, b in zip(today, new)] for n in SIZES}
    each = [(b[16] - min(a[8], b[8])) / 8 for a, b in zip(today, new)]
    lines = ["| Tokens | Today's best shape, ms | Shared inputs, ms | Difference in the same round, ms |", "|---" * 4 + "|",
             *[f"| {n} | {with_range([x[n] for x in today])} | {with_range([x[n] for x in new])} | {with_range(more[n])} |" for n in SIZES], "",
             f"Medians of {rounds} rounds, in brackets the lowest and the highest. Today's best shape: P7 for up to 8 tokens, small groups for more.", "",
             f"- **Each token above 8 costs {with_range(each, 2)} ms,** from 16 tokens with shared inputs against 8 with the faster one. So far: {SO_FAR_MS} ms (E120)."]
    if rounds < ROUNDS:
        return [*lines, f"- **No verdict,** because only {rounds} of {ROUNDS} rounds are complete."]
    if (slowest := max(x[8] for x in found[P7])) > COOL_MS:
        return [*lines, f"- **No verdict,** because P7 needed up to {slowest:.1f} ms for 8 tokens. Above {COOL_MS} ms, the RAM does not run at full speed any more."]
    first = next((n for n in SIZES if all(passes.middle(more[m]) <= 0 for m in SIZES if m >= n)), None)
    return [*lines, f"- **For short answers: `GGML_VK_MMVQ_SHARED_FROM={first}`.** From there on, shared inputs take no longer at any of these sizes." if first else
            "- **Not for short answers.** Even with 16 tokens, shared inputs take longer than today's best shape."]


def main():
    if take_engine(sys.argv[1:]):
        raise SystemExit(__doc__)
    with passes.session("shared-inputs", MINUTES) as s:
        s.save("The engine", [engine(timed=True)])
        many_tokens.check_memory(s)
        time_sizes(s)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (passes.Ended, bench.RunError) as e:
        raise SystemExit(str(e))
