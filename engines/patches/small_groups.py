r"""Passes of 8, 12 and 16 tokens with other shapes of the GPU program, above all small groups (E120). A diagnosis, never a published speed.

    python -B engines\patches\small_groups.py                  every shape once: about 4 minutes, plus cooling
    python -B engines\patches\small_groups.py partly           E121: large groups only for the matrices with few rows, about 4 minutes
    python -B engines\patches\small_groups.py confirm "NAME"   one of them against the confirmed shape, in four pairs: about 5 minutes
    python -B engines\patches\passes.py stop                   ends either of them within seconds, from anywhere

E104 found that each token above 8 costs 10.6 ms with the confirmed shape: 2 rows per group, and large groups of four GPU threads. That shape was
chosen for passes of 8 tokens (E036). With 16 tokens, another one may be better, and the switches for it are all in the project's own build:
    rows per group      a group fetches the inputs of all tokens once for its rows, so more rows mean fewer fetches, but more running totals
    large groups        four threads share a row and add up their parts in shared memory. Small groups are a single thread without it
    16 per thread       half as many workers per thread, so each running total takes half as many registers

Every program times all three sizes. The confirmed shape comes first and last, so a laptop that gets warmer would show. Then the time of each further
token is split into a part that shrinks with the rows (fetching) and a part that does not (computing). The second part is the least that any
better shape could reach. Everything is saved in results\patches\<time>-small-groups\. Predictions and limits: experiments\LEDGER.md, row E120.
"""
import contextlib
import json
import sys

import many_tokens
import passes
from passes import bench, gpu_sensors

SMALL = passes.CHECK_WITH  # patches 0003 and 0001, and no switch for large groups
SIZES = 8, 12, 16
CONFIRMED = "2 rows, large"
SHAPES = {CONFIRMED: many_tokens.TWO_ROWS,
          "1 row": SMALL,
          "2 rows": {**SMALL, "GGML_VK_RM_KQ_INT": "2"},
          "4 rows": {**SMALL, "GGML_VK_RM_KQ_INT": "4"},
          "2 rows, 16 per thread": {**SMALL, "GGML_VK_RM_KQ_INT": "2", "GGML_VK_MMVQ_SUBGROUP": "16"},
          "4 rows, 16 per thread": {**SMALL, "GGML_VK_RM_KQ_INT": "4", "GGML_VK_MMVQ_SUBGROUP": "16"}}
FIRST = tuple(SHAPES)  # what E120 compared
# E121, thought of after E120: large groups only for the matrices with few rows, which do not fill the graphics unit with small ones. The 9B has
# matrices with 32, 1024, 4096, 8192 and 12288 rows
BEST = "2 rows"
PARTLY = {f"2 rows, large up to {n} rows": {**SHAPES[BEST], "GGML_VK_MMVQ_LARGE_M": str(n)} for n in (32, 1024, 4096)}
SHAPES |= PARTLY
MIXED = "2 rows, large up to 32 rows"  # what E121 chose
PASSES, PAIRS, MINUTES = 12, 4, 20
LIMIT_MS = 215  # E120: with 16 tokens, a shape has to be at least this fast
SAVES_MS = 2    # E121: from here on, a mixture is used instead of small groups for everything


def run(s, order):
    """Times the shapes in this order. Returns [(name, {tokens: ms}, {tokens: watts of the chip})]. A shape that fails is left out."""
    many_tokens.PROGRAMS, many_tokens.PASSES = {name: (extra, SIZES) for name, extra in SHAPES.items()}, PASSES
    rows = []
    with contextlib.closing(gpu_sensors.GpuSensors()) as gpu:
        for i, name in enumerate(order):
            try:
                r = many_tokens.measure(s, name, i, gpu)
            except passes.Ended as e:
                if name == CONFIRMED:
                    raise
                passes.ready()
                print(f"  failed: {' '.join(str(e).split())[:300]}", flush=True)
                continue
            ms = {n: passes.middle(times) for n, times in r["ms"].items()}
            rows.append((name, ms, {n: many_tokens.average([w[0] for w in r["watts"][n]]) for n in SIZES}))
            print("  " + ", ".join(f"{n} tokens {x:.1f} ms" for n, x in ms.items()), flush=True)
            (s.folder / "shapes.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return rows


def table(rows):
    lines = ["| Shape | 8 tokens, ms | 12 tokens, ms | 16 tokens, ms | Each token from 13 to 16, ms | Chip at 16 tokens, W |", "|---" * 6 + "|"]
    return lines + [f"| {name} | " + " | ".join(f"{ms[n]:.1f}" for n in SIZES) + f" | {(ms[16] - ms[12]) / 4:.1f} | {watts[16]:.1f} |"
                    for name, ms, watts in rows]


def every_shape(s):
    rows = run(s, [*FIRST, CONFIRMED])
    s.save(f"Every shape once, median of {PASSES} passes", table(rows))
    others = [r for r in rows if r[0] != CONFIRMED]
    if not others:
        return
    best = min(others, key=lambda r: r[1][16])
    lines = [f"- **Fastest with 16 tokens:** {best[0]}, {best[1][16]:.1f} ms. The limit is {LIMIT_MS} ms, so it "
             + ("goes on to the four pairs." if best[1][16] <= LIMIT_MS else "**has not passed.**")]
    each = {name: (ms[16] - ms[12]) / 4 for name, ms, _ in others}
    if {"1 row", "2 rows"} <= each.keys():
        fetching = 2 * (each["1 row"] - each["2 rows"])
        lines.append(f"- **What a further token costs with small groups,** from 1 and 2 rows: about {fetching:.1f} ms for fetching with 1 row, half of it with "
                     f"2 rows, and {each['1 row'] - fetching:.1f} ms that more rows cannot save.")
        if "4 rows" in each:
            lines.append(f"- By that, 4 rows would take {each['1 row'] - 0.75 * fetching:.1f} ms for each further token. Measured: {each['4 rows']:.1f} ms. "
                         "Much more means that something else runs out, such as the registers.")
    s.save("What that means", lines)


def partly(s):
    """E121. Small groups for everything come first, in the middle and last."""
    one, two, three = PARTLY
    rows = run(s, [BEST, one, two, BEST, three, two, one, BEST])
    s.save(f"Large groups only for the small matrices, median of {PASSES} passes", table(rows))
    times = {name: [ms[16] for x, ms, _ in rows if x == name] for name in (BEST, *PARTLY)}
    if not all(times.values()):
        return
    usual = many_tokens.average(times[BEST])
    lines = [f"- {name}: {many_tokens.with_range(times[name], 1, many_tokens.average)} ms with 16 tokens, "
             f"{many_tokens.average(times[name]) - usual:+.1f} ms against small groups for everything" for name in PARTLY]
    best = min(PARTLY, key=lambda name: many_tokens.average(times[name]))
    s.save("E121", [f"- Small groups for everything: {many_tokens.with_range(times[BEST], 1, many_tokens.average)} ms with 16 tokens", *lines,
                    f"- **{'Used from now on: ' + best if usual - many_tokens.average(times[best]) >= SAVES_MS else 'Small groups for everything stay'}.** "
                    f"A mixture has to save at least {SAVES_MS} ms."])


def confirm(s, name):
    rows = run(s, [x for i in range(PAIRS) for x in ((CONFIRMED, name) if i % 2 == 0 else (name, CONFIRMED))])
    s.save(f"{name}, against the confirmed shape", table(rows))
    pairs = [dict((r[0], r[1][16]) for r in rows[i:i + 2]) for i in range(0, len(rows), 2)]
    if len(rows) == 2 * PAIRS:
        saved, ms = [p[CONFIRMED] - p[name] for p in pairs], [p[name] for p in pairs]
        good = passes.middle(ms) <= LIMIT_MS and min(saved) > 0
        s.save("Verdict", [f"- 16 tokens take {many_tokens.with_range(ms)} ms, {many_tokens.with_range(saved)} ms less than with the confirmed shape.",
                           f"- **{'Passed' if good else 'Not passed'}.** Needed: a median of at most {LIMIT_MS} ms, and faster in all {PAIRS} pairs."])


def main():
    what = sys.argv[1:]
    if what not in ([], ["partly"]) and not (len(what) == 2 and what[0] == "confirm" and what[1] in SHAPES and what[1] != CONFIRMED):
        raise SystemExit(__doc__)
    with passes.session("-".join(["small-groups", *what[:1]]), MINUTES) as s:
        many_tokens.check_memory(s)
        confirm(s, what[1]) if what[1:] else partly(s) if what else every_shape(s)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (passes.Ended, bench.RunError) as e:
        raise SystemExit(str(e))
