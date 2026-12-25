r"""Which GPU program gets the most out of the RAM when the laptop is hot? No build of the engine. A diagnosis, never a published speed.

    python -B engines\patches\kernel_lab_hot.py            right after other long runs: about 13 minutes, 15 at most
    python -B engines\patches\kernel_lab_hot.py address    the same with the other way to share the inputs, see kernel_lab.py
    python -B engines\patches\passes.py stop               ends it within seconds, from anywhere. What was measured until then is still reported

WHY. On the hot laptop, the RAM decides how long a pass takes. How much it lets through seems to depend on the order in which a program reads: with small
groups, 22.4 instead of 25.2 GB/s got through, although the chip drew less power (first three blocks of E122). A possible reason: the RAM has to open a
page before it can read from it, which costs time and makes heat. So it may help to read much of a page at the same moment. In small groups, a thread reads
about 72 bytes of a row at a time. In large groups, 4 threads read 288 bytes of a row side by side. With shared inputs and 16 threads, a group reads 8
whole rows of 4,096 weights in one go, 18 KB.

HOW. The programs of kernel_lab.py take turns without a pause, 2 seconds each, so all of them meet the same heat. The first 0.4 s of such a slice are left
out, because the RAM is limited in slots of 125 ms. From round to round, the order turns around. 11 rounds warm the laptop up, and 16 count. The memory is
neither filled nor checked before, because all programs read from the same place. First, every program has to agree with numpy. One control has the shape
of the official engine, so the test also shows what the confirmed shape of patch 0002 (2 rows in large groups) saves on the hot laptop. Three programs only
read the same weights, with just enough maths that the compiler keeps the reads: in the order of small groups, in that of large groups, and as linear as
possible. There, the 16 threads of a group read the 18 KB of 8 rows side by side, 256 bytes each at a time.

LIMITS, fixed before the first run, all by the medians of the rounds that count:
    (i)    The order counts, if the linear reader gets at least 5% more GB/s through than the one in the order of large groups.
    (ii)   Shared inputs are worth a patch for long texts with 8 tokens, if the best of them takes at least 3% less time for the six steps than the
           confirmed shape, and less in at least 80% of the rounds.
    (iii)  Branches with 15 places are possible, if a token above 8 costs at most 2.8 ms: 16 tokens with the best shared inputs, against 8 tokens with the
           best program of all. The difference of the six steps is scaled to a whole pass as in kernel_lab.py. Added to that is the time for the 34 MB of
           intermediate results that every further token moved in E109, because the lab does not have them.

EXPECTED: the numbers in programs(), in ms for the six steps. They are guesses from E109 and the first three blocks of E122, written down on 25 December
2026 before the first run and without any result of the lab. They make about 9% for (i), 6% less time for (ii), and 2.7 ms for (iii).

WHAT IT CAN TELL APART. A program may do well because it reads from few rows at the same time, or because it reads long stretches of each. Shared inputs
with 16 threads and the confirmed shape both read from about 512 rows at once (calculated), but in stretches of 2,304 and 288 bytes. With 32 instead of 16
threads, the stretches stay the same, and the rows are half as many.

WHAT IT CANNOT SHOW: how much heat a program makes by itself, because all of them share it. Everything else that kernel_lab.py says about its limits holds
here as well. Results: results\patches\<time>-kernel-lab-hot\. slices.json has every slice, ram-blocks.csv.gz all readings of the RAM.
"""
import contextlib
import json
import statistics
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))  # the Python with numpy does not look there by itself
import kernel_lab as lab  # noqa: E402

if sys.argv[1:2] != [lab.CHILD]:  # as in kernel_lab.py
    import many_tokens
    import passes
    from hot_shapes import LOW
    from many_tokens import ram_clock
    from passes import gpu_sensors

APART, SIDE_BY_SIDE, LINEAR = "only reads, order of small groups", "only reads, order of large groups", "only reads, as linear as possible"
ONE_ROW = "1 row, small groups"
lab.ALL.update({ONE_ROW: ({"rows": 1}, {}), APART: ({"threads": 1, "rows": 2}, {}), SIDE_BY_SIDE: ({"threads": 4, "rows": 2}, {}),
                LINEAR: ({"threads": 16, "rows": 8}, {})})
USUAL, OFFICIAL = (lab.LARGE, 8), (ONE_ROW, 8)  # the confirmed shape of patch 0002, and the one of the official engine

WARM_UP, ROUNDS = 11, 16        # one round takes about 27 s
SLICE_S, SKIP_S = 2.0, 0.4      # one program at a time, and the part at its beginning that does not count
BATCH, AHEAD = 4, 3             # layers that are put into the queue together, and how many of such batches wait there, so that the graphics unit never rests
MINUTES, STOP_S = 15, 13.5 * 60  # for everything, and when the lab begins no further slice
ORDER_PCT, SHORTER_PCT, SHARE, ALLOWED_MS = 5, 3, 0.8, 2.8  # the limits
RESULTS_MB = 34                 # of intermediate results for each token above 8, E109


def programs(way):
    """{(program, tokens): ms for the six steps, as expected on the hot laptop}. The programs that only read have 0 tokens."""
    shared = {(f"shared inputs, {way}, {threads} threads", tokens): ms
              for threads, both in ((8, (4.8, 5.0)), (16, (4.6, 4.8)), (32, (4.6, 4.8))) for tokens, ms in zip((8, 16), both)}
    return {USUAL: 4.9, OFFICIAL: 5.5, (lab.SMALL, 8): 5.5, (lab.SMALL, 16): 5.9, **shared, (APART, 0): 5.3, (SIDE_BY_SIDE, 0): 4.8, (LINEAR, 0): 4.4}


# ---------------------------------------------------------------- in the Python with numpy

def reader(name):
    """A program that only reads the weights. Every thread stores the sum of the words that it has read."""
    threads = lab.shape(name)[0] // 8
    if name == LINEAR:
        body = ["const uint words = ncols / 256 * 36 * 8;  // in the 8 rows of a group",
                "global const uint *from = weights + first_block * 36 + get_group_id(0) * words;",
                f"for (uint at = get_sub_group_id() * 64; at < words; at += {64 * threads}) {{",
                "const uint8 y = intel_sub_group_block_read8(from + at);",
                "sum += y.s0 + y.s1 + y.s2 + y.s3 + y.s4 + y.s5 + y.s6 + y.s7;", "}"]
    else:  # the reads and the loop of lab.today()
        turn = ["{", "const uint at = col / 32;"]
        for n in range(2):
            turn += [f"const uint b{n} = start + {n} * blocks * 8 + at, k{n} = b{n} % 8 * 8 + first;",
                     f"global const uint *w{n} = weights + b{n} / 8 * 36, *p{n} = w{n} + 4 + k{n} / 16 * 8 + k{n} % 8;",
                     f"const uint4 a{n} = WORDS(p{n}, 0) + WORDS(w{n}, 0);", f"sum += a{n}.x + a{n}.y + a{n}.z + a{n}.w;"]
        turn += [f"col += {128 * threads};", "}"]
        body = ["const uint tid = get_local_id(0), blocks = ncols / 256, first = tid % 2 * 4;",
                "const uint start = (first_block + get_group_id(0) * 2 * blocks) * 8;",
                f"uint col = tid * 16, turns = ncols / {128 * threads};",
                "while (turns >= 4) {", *(turn * 4), "turns -= 4;", "}", "while (turns > 0) {", *turn, "turns -= 1;", "}"]
    return ["uint sum = 0;", *body, "sum = sub_group_reduce_add(sum);",
            "if (get_sub_group_local_id() == 0) ((global uint *)results)[get_group_id(0) * get_num_sub_groups() + get_sub_group_id()] = sum;"]


def source(name, tokens):
    if tokens:
        return lab.source(name, tokens)
    return "\n".join([
        lab.HEAD, f"__attribute__((intel_reqd_sub_group_size(8))) __attribute__((reqd_work_group_size({lab.shape(name)[0]}, 1, 1)))",
        "kernel void matrix_step(global const uint *restrict weights, global const uint *restrict inputs, global float *restrict results,",
        "                        const uint first_block, const uint nrows, const uint ncols)", "{", *reader(name), "}", ""])


def child(way, order=None):
    """Checks the programs and lets them take turns. Prints one line of JSON for every slice. order: another order, see kernel_lab_blocks.py."""
    import numpy as np
    started = time.perf_counter()
    lab.CALLS.update(clFlush=(lab.I, lab.P), clGetEventInfo=lab.ASK)
    gpu, rng = lab.Gpu(), np.random.default_rng(1)
    lab.say(**gpu.about())
    most_rows, most_columns = (max(x) for x in zip(*lab.LAYER))
    weights = lab.random_blocks(np, rng, lab.LAYER[0][0] * lab.LAYER[0][1] // 256, 1, 0.0005, 0.002)
    inputs = lab.random_blocks(np, rng, 16 * most_columns // 128, 4, (0.01, 10), (1, 300))
    marks = np.full(16 * most_rows + 1000, lab.MARK, np.float32)
    buffers = [gpu.make("clCreateBuffer", gpu.context, 1, size, None) for size in (lab.COPIES * weights.nbytes, inputs.nbytes, marks.nbytes)]
    for i in range(lab.COPIES):
        gpu.copy("clEnqueueWriteBuffer", buffers[0], weights, i * weights.nbytes)
    gpu.copy("clEnqueueWriteBuffer", buffers[1], inputs)

    rows, columns = lab.CHECKS[0]
    w = weights[lab.FIRST:][:rows * columns // 256]
    right, heads, others = lab.reference(np, w, inputs, rows, columns), int(w[:, :4].sum(dtype=np.uint64)), int(w[:, 4:].sum(dtype=np.uint64))

    def is_right(name, tokens, kernel):
        """Compares with numpy. A program that only reads has to come to the right sum: the linear one reads every word once. The others read the first
        four words of a block 16 times and the rest twice, once for each half of a byte."""
        got = marks.copy()
        gpu.copy("clEnqueueWriteBuffer", buffers[2], marks)
        event = gpu.step(name, kernel, buffers, lab.FIRST, rows, columns)
        gpu.copy("clEnqueueReadBuffer", buffers[2], got)  # waits for the step
        gpu.ms(event)
        if tokens:
            return bool(abs(got[:tokens * rows].reshape(tokens, rows) - right[:tokens]).max() <= lab.TOLERANCE * abs(right).max())
        workers, rows_of_group = lab.shape(name)
        sums = got[:rows // rows_of_group * workers // 8].view(np.uint32)
        return (int(sums.sum(dtype=np.uint64)) - (heads + others if name == LINEAR else 16 * heads + 2 * others)) % 2**32 == 0

    good, todo = [], list(programs(way))
    with ThreadPoolExecutor(lab.BUILDERS) as pool:
        for (name, tokens), (known, kernel) in zip(todo, pool.map(lambda x: gpu.build(source(*x)), todo)):
            fine = bool(kernel) and is_right(name, tokens, kernel)
            lab.say(program=name, tokens=tokens, right=fine, **known)
            if fine:
                good.append((name, tokens, kernel))
    if USUAL not in [x[:2] for x in good]:
        raise RuntimeError("the confirmed shape does not work here, so there is nothing to compare with")

    pending, at = deque(), 0

    def put(name, kernel):
        """Puts a batch of layers into the queue."""
        nonlocal at
        events = []
        for nrows, ncols in lab.LAYER * BATCH:
            size = nrows * ncols // 256
            at = at if at + size <= lab.COPIES * len(weights) else 0
            events.append(gpu.step(name, kernel, buffers, at, nrows, ncols))
            at += size
        gpu.do("clFlush", gpu.queue)
        pending.append(events)

    def wait():
        """Waits for the oldest batch. Returns when it was over, and the ms of its steps, a list for each layer. It asks now and then instead of waiting in
        the driver, which might keep a core of the processor busy."""
        events = pending.popleft()
        while (status := int.from_bytes(gpu.ask("clGetEventInfo", events[-1], 0x11D3), "little", signed=True)) > 0:
            time.sleep(0.002)
        if status < 0:
            raise RuntimeError(f"a step failed: OpenCL error {status}")
        over, ms = time.perf_counter(), [gpu.ms(event) for event in events]
        return over, [ms[k:k + len(lab.LAYER)] for k in range(0, len(ms), len(lab.LAYER))]

    turns = order(good) if order else [(i, *x) for i in range(1, WARM_UP + ROUNDS + 1) for x in (good if i % 2 else good[::-1])]
    for i, name, tokens, kernel in turns:
        begin = over = time.perf_counter()
        if begin - started > STOP_S:  # only if compiling took far too long
            break
        layers, since = [], None
        for _ in range(AHEAD):
            put(name, kernel)
        while pending:
            before = over
            over, ms = wait()
            if before - begin >= SKIP_S:
                since = since or before
                layers += ms
            if over - begin < SLICE_S:
                put(name, kernel)
        if layers:
            lab.say(program=name, tokens=tokens, round=i, begin=since, end=over, layers=len(layers), ms=[statistics.mean(step) for step in zip(*layers)])
    lab.say(done=True)


# ---------------------------------------------------------------- the report

def real(values):
    """Without the gaps: a slice may have no reading of the watts, or no slow one of the RAM."""
    return [x for x in values if x == x]


def counted(slices, key, value="ms"):
    """{round: value} of a program, for the rounds that count."""
    return {i: x[value] for i, x in slices.get(key, {}).items() if i > WARM_UP}


def against(slices, key, other):
    """How many percent more time than another program in the same round, for every round that counts."""
    a, b = counted(slices, key), counted(slices, other)
    return [100 * (a[i] / b[i] - 1) for i in a if i in b]


def report(s, meters, way, out):
    """Everything that was measured so far. Returns whether the lab got to its end."""
    many_tokens.save_readings(s, meters)
    found, slices = [json.loads(x) for x in out.splitlines() if x.startswith("{") and x.endswith("}")], {}
    for x in found:
        if "round" in x:
            gbs, watts = meters.gbs(x["begin"], x["end"]), meters.watts(x["begin"], x["end"])
            x.update(six_ms=x["ms"], ms=sum(x["ms"]), gbs=many_tokens.average(gbs), level=passes.middle([y for y in gbs if LOW[0] < y < LOW[1]]),
                     slow=many_tokens.slow_share(gbs), chip_w=many_tokens.average([w[0] for w in watts]))
            slices.setdefault((x["program"], x["tokens"]), {})[x["round"]] = x
    (s.folder / "slices.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    problems = [f"- **{x['program']}, {x['tokens']} tokens: {'refused by the compiler' if 'failed' in x else 'wrong results'}, so it was left out.** "
                f"{' '.join(x['log'].split())[:600]}" for x in found if x.get("right") is False]
    if meters.problem:
        problems.append(f"- **The meters stopped:** {meters.problem}")
    if problems:
        s.save("Problems", problems)
    if counted(slices, USUAL):
        s.save("On the hot laptop", table(slices, way))
        s.save("The verdicts", judge(slices, way))
        begin, end = (of(x[key] for part in slices.values() for i, x in part.items() if i > WARM_UP) for of, key in ((min, "begin"), (max, "end")))
        s.save("Meanwhile", [f"- **Clock of the graphics unit:** {s.during('gpu_mhz', begin, end):.0f} MHz. **TZS1:** {s.during('tzs1_c', begin, end):.0f} °C "
                             "(medians)."])
    if slices.get(USUAL):
        s.save("How hot was it?", [f"The six steps with the confirmed shape and 8 tokens, round by round, in ms. The first {WARM_UP} are the warm-up:", "",
                                   ", ".join(f"{x['ms']:.2f}" for _, x in sorted(slices[USUAL].items()))])
    return any("done" in x for x in found)


def table(slices, way):
    lines = ["| Program | Tokens | Six steps, ms | Expected | Against the confirmed shape | GB/s | GB/s while slow | Slow readings | Chip, W | Whole pass, ms |",
             "|---" * 10 + "|"]
    for key, expected in programs(way).items():
        ms = counted(slices, key)
        if ms:
            gbs, level, slow, watts = (passes.middle(real(counted(slices, key, x).values())) for x in ("gbs", "level", "slow", "chip_w"))
            whole = f"{lab.whole_pass(passes.middle(list(ms.values())), key[1]):.0f}" if key[1] else "-"
            lines.append(f"| {key[0]} | {key[1] or '-'} | {many_tokens.with_range(list(ms.values()), 2)} | {expected} | "
                         f"{passes.middle(against(slices, key, USUAL)):+.1f}% | {gbs:.1f} | {level:.1f} | {slow:.0%} | {watts:.1f} | {whole} |")
    n = len(counted(slices, USUAL))
    return [*lines, "", *([] if n == ROUNDS else [f"**Only {n} of {ROUNDS} rounds.**", ""]),
            f"The confirmed shape: {lab.LARGE}, 8 tokens. That of the official engine: {ONE_ROW}. Medians of {n} slices, in brackets the lowest and the highest. Every slice "
            f"is the mean of 1.6 s. GB/s: everything that the RAM reads and writes, by its counters. While slow: the median of the readings between {LOW[0]} and {LOW[1]} "
            f"GB/s. Slow readings: {ram_clock.SLOW[0]} to {ram_clock.SLOW[1]} GB/s. Whole pass: calculated as in kernel_lab.py, with the small steps of the cool laptop, so "
            "it is too short."]


def judge(slices, way):
    lines, new = [], [key for key in programs(way) if key[0].startswith("shared") and counted(slices, key)]

    def middle(key):
        return passes.middle(list(counted(slices, key).values()))
    more = against(slices, (SIDE_BY_SIDE, 0), (LINEAR, 0))  # so much longer the same weights take in the order of large groups
    if more:
        lines.append(f"- **(i) The order {'counts' if passes.middle(more) >= ORDER_PCT else 'does not count'}.** The linear reader gets "
                     f"{many_tokens.with_range(more)}% more GB/s through than the one in the order of large groups. Needed: at least {ORDER_PCT}%. In the order of small "
                     f"groups, the same weights take {passes.middle(against(slices, (APART, 0), (SIDE_BY_SIDE, 0))):+.1f}% time against that of large groups.")
    for_8, for_16 = ([key for key in new if key[1] == n] for n in (8, 16))
    if for_8:
        best = min(for_8, key=middle)
        less = [-x for x in against(slices, best, USUAL)]
        often = sum(x > 0 for x in less)
        passed = passes.middle(less) >= SHORTER_PCT and often >= SHARE * len(less)
        lines += [f"- **(ii) {'Passed' if passed else 'Not passed'} with 8 tokens.** {best[0]}: {many_tokens.with_range(less)}% less time than the confirmed shape, and "
                  f"less in {often} of {len(less)} rounds. Needed: at least {SHORTER_PCT}%, and {SHARE:.0%} of the rounds.",
                  f"- **Against the shape of the official engine,** 8 tokens take {-passes.middle(against(slices, USUAL, OFFICIAL)):.1f}% less time with the confirmed shape, "
                  f"and {-passes.middle(against(slices, best, OFFICIAL)):.1f}% less with {best[0]}. This is only about the six steps."]
    if for_16:
        best, short = min(for_16, key=middle), min((key for key in programs(way) if key[1] == 8 and counted(slices, key)), key=middle)
        a, b, gbs = counted(slices, best), counted(slices, short), passes.middle(real(counted(slices, best, "gbs").values()))
        work = passes.middle([lab.whole_pass(a[i], 16) - lab.whole_pass(b[i], 8) for i in a if i in b]) / 8
        each = work + RESULTS_MB / gbs
        lines.append(f"- **(iii) {'Passed' if each <= ALLOWED_MS else 'Not passed'}: a token above 8 costs {each:.1f} ms** (calculated). 16 tokens with {best[0]}, against 8 "
                     f"with {short[0]}: {work:.1f} ms, plus {RESULTS_MB / gbs:.1f} ms for its intermediate results. Allowed: {ALLOWED_MS} ms.")
    return lines or ["**No verdict,** because programs are missing."]


def main():
    way = " ".join(sys.argv[1:]) or lab.WAYS[0]
    if way not in lab.WAYS:
        raise SystemExit(__doc__)
    with passes.session("kernel-lab-hot", MINUTES) as s:
        try:
            counters = ram_clock.Counters()
        except (SystemExit, OSError) as e:
            raise passes.Ended(f"the counters of the RAM cannot be read: {e}") from None
        cmd = [passes.READERS["ram-py"][0], "-I", "-B", "engines/patches/kernel_lab_hot.py", lab.CHILD, way]  # the Python with numpy
        with contextlib.closing(gpu_sensors.GpuSensors()) as gpu:
            proc, files = s.start("hot", cmd, {"NEO_CACHE_PERSISTENT": "0"})
            with many_tokens.Meters(proc, files[1], gpu, counters) as meters:
                try:
                    s.finish(proc, files, 60 * MINUTES, must_pass=False)
                finally:  # after an early end, what was measured so far is reported as well
                    done = report(s, meters, way, files[0].read_text(encoding="utf-8"))
        if not done:
            raise passes.Ended(f"the lab did not get to its end. Its last messages: {' '.join(files[1].read_text(encoding='utf-8')[-1500:].split()) or 'none'}")
        passes.ready()  # if the lid was closed or the charger pulled out meanwhile, nothing here counts


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.argv[1:2] == [lab.CHILD]:
        child(sys.argv[2])
    else:
        try:
            main()
        except (passes.Ended, passes.bench.RunError) as e:
            raise SystemExit(str(e))
