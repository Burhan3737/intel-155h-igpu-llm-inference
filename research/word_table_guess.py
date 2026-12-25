r"""Idea N21, parts b and c: can N10 end its search early if the helper's guess is clearly ahead, and is half of its small copy enough?

    python -I -B research\word_table_guess.py check    tests the counting with made-up numbers, a few seconds
    python -I -B research\word_table_guess.py count    counts with the final states of E046. Processor only, 4-8 minutes (calculated) on the
                                                       8 slower cores at the lowest priority, 3 GB of RAM

No engine is started. But the count reads a lot from the RAM and would slow down a timed run, so it does not start while a file *.running
lies in results\raw\, and it ends when one appears.

How N10 works (research\word-table.md): the graphics unit gives all 248,320 tokens a rough score, made from 1,024 columns. The processor
keeps the best 8,192, adds 1,024 further columns for these, and gives the best 512 their exact scores. In a round with a helper, every
checked place but the last one has a guess, and most of the guesses are right.

b) Skip the search. The exact score of one guess costs almost nothing. If it lies far enough above the rough scores of all other tokens, no
   other token can win, and the processor can leave out the rest.
c) Only 512 columns on the graphics unit. The processor adds the other 1,536 for its 8,192 candidates.

A right guess is the truly best token of a place, so that token stands for it here. The truly second-best one stands for a wrong guess.

Limits, from research\new-angles-fewer-bytes.md, fixed before the run (experiments\LEDGER.md, E098)
- c is dropped if more than 5 of the 14,113 truly best tokens lie beyond place 8,192 with 512 columns.
- b is dropped if the search can be skipped at fewer than 40% of the places in answers. "Far enough" is the smallest margin with which the
  second-best token is never taken for the best one, at any of the 14,113 places.

The result is results\word-table\guess.json, without any text or token.
"""
import argparse
import datetime as dt
import itertools
import json
import os
import sys
import threading
import time
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "8"  # one for each core that quietly() leaves
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_engine as e  # noqa: E402

import bench  # noqa: E402
import numpy as np  # noqa: E402
import winsys  # noqa: E402

old, new = e.old, e.new
SIZES = (512, 1024)                   # columns on the graphics unit
KEPT, LOST, SKIPPED = e.MORE, 5, 0.4  # the processor's candidates, and the limits for c and b
STEP = 4096                           # rows of the small copy that are looked at together
MINUTES, FREE_MIB = 25, 5000
RUNS, OUT = old.ROOT / "results" / "raw", old.OUT / "guess.json"


def alone():
    """Ends this program if a timed run is active."""
    if run := next(RUNS.glob("*.running"), None):
        raise SystemExit(f"Not started, or ended early: a timed run is active, {run.name}")


class Table(old.Table):
    """The 9B's word table. Reading all of it also gives its mean row, because the small copy was made from the rows minus that one."""

    def steps(self):
        total = np.zeros(self.cols)
        for a, rows in super().steps():
            alone()
            total += rows.sum(0, dtype=np.float64)
            yield a, rows
        self.middle = (total / self.rows).astype(np.float32)


def rough(copy, short, best, step=STEP):
    """What the graphics unit would see, for each size of the small copy. Per state: how many tokens have a better rough score than the truly
    best one, the two highest rough scores, and their tokens. short: the states after the rotation."""
    n, mine = len(short), new.unpack(copy[best])
    own = {k: np.einsum("ij,ij->i", short[:, :k], mine[:, :k]) for k in SIZES}
    place = {k: np.zeros(n, np.int64) for k in SIZES}
    high, who = {k: np.full((n, 2), -np.inf, np.float32) for k in SIZES}, {k: np.zeros((n, 2), np.int64) for k in SIZES}
    sums, more = (np.empty((n, step), np.float32) for _ in range(2))
    for s in old.parts(len(copy), step):
        alone()
        rows, low = np.empty((s.stop - s.start, short.shape[1]), np.float32), 0

        def read(t):
            rows[t] = new.unpack(copy[s][t])
        old.side_by_side(read, old.parts(len(rows)))
        for k in SIZES:
            np.matmul(short[:, low:k], rows[:, low:k].T, out=(more if low else sums)[:, :len(rows)])

            def look(t):
                scores, token = sums[t, :len(rows)], best[t] - s.start
                if low:
                    scores += more[t, :len(rows)]
                better, here = scores > own[k][t, None], np.flatnonzero((token >= 0) & (token < len(rows)))
                better[here, token[here]] = False  # the best token does not compete with itself
                place[k][t] += better.sum(1)
                two = np.argpartition(scores, -2, 1)[:, -2:]
                both = np.concatenate([high[k][t], np.take_along_axis(scores, two, 1)], 1)
                order = np.argsort(-both, 1)[:, :2]
                high[k][t] = np.take_along_axis(both, order, 1)
                who[k][t] = np.take_along_axis(np.concatenate([who[k][t], two + s.start], 1), order, 1)
            old.side_by_side(look, old.parts(n))
            low = k
    return place, high, who


def leads(ids, top, high, who):
    """For the 16 truly best tokens of each state: how far the exact score lies above the best rough score of all other tokens."""
    return top - np.where(who[:, :1] == ids, high[:, 1:], high[:, :1])


def found_instead(table, side, state, short, k):
    """The exact score of the best token that N10 still finds if the graphics unit has only k columns."""
    cut = k // 32 * 18  # 32 numbers take 18 bytes
    scores = np.concatenate([new.unpack(side.copy[0][s, :cut]) @ short[:k] for s in old.parts(old.VOCAB, 8192)])
    first = new.best(scores, KEPT)
    more = scores[first] + new.unpack(side.copy[0][first, cut:]) @ short[k:] + side.further(state, first)
    return float((table.take(first[new.best(more, e.EXACT)]) @ state).max())


def count():
    begin = time.monotonic()
    about, known, side = np.load(old.OUT / "e046-about.npy"), np.load(old.OUT / "e046-places.npz"), new.Side(e.SIDE)
    states, table = np.array(np.load(old.OUT / "e046-states.npy", mmap_mode="r")[:len(about)], np.float32), Table(old.MODEL)
    ids, top = old.exact(table, states)
    top -= (states @ table.middle)[:, None]  # now on the same scale as the rough scores
    table.mean = table.middle
    print(f"exact scores after {time.monotonic() - begin:.0f} s", flush=True)
    short, rest = (states @ turn.astype(np.float32).T for turn in side.turn)
    place, high, who = rough(side.copy[0], short, ids[:, 0])
    print(f"rough scores after {time.monotonic() - begin:.0f} s", flush=True)

    part = about[:, 2]
    groups = {"answers": part > 0, "answers, thinking off": part == 1, "answers, thinking on": part == 2, "prompts and other texts": part == 0}
    lines, lost = {}, {}
    for k in SIZES:
        lead = leads(ids, top, high[k], who[k])
        # for information: a margin that grows with the part of the state that the rough scores leave out
        sized = lead / np.sqrt((short[:, k:] ** 2).sum(1) + (rest ** 2).sum(1))[:, None]
        margin, sized_margin = lead[:, 1].max(), sized[:, 1].max()
        gone = np.flatnonzero(place[k] >= KEPT)
        lost[k] = [{"part": int(part[i]), "place": int(place[k][i]),
                    "better_by": round(float(top[i, 0]) - found_instead(table, side, states[i], short[i], k), 3)} for i in gone[:100]]
        lines[k] = {"beyond": len(gone), "beyond_in_answers": int((part[gone] > 0).sum()), "margin": float(margin),
                    "skipped": {name: float((lead[mine, 0] > margin).mean()) for name, mine in groups.items()},
                    "skipped_with_sized_margin": {name: float((sized[mine, 0] > sized_margin).mean()) for name, mine in groups.items()},
                    "margin_against_the_15_next_tokens": float(lead[:, 1:].max()), "furthest_places": sorted(map(int, place[k]))[-20:]}

    print(f"\n| Columns | Best tokens beyond place {KEPT:,}, in answers | Margin | Search skipped in answers, thinking off, on, elsewhere "
          "| In answers, with a margin by size |\n|---|---|---|---|---|")
    for k, x in lines.items():
        print(f"| {k:,} | {x['beyond']}, {x['beyond_in_answers']} | {x['margin']:.2f} | {', '.join(f'{v:.1%}' for v in x['skipped'].values())} "
              f"| {x['skipped_with_sized_margin']['answers']:.1%} |")
    for k, some in lost.items():
        for x in some:
            print(f"with {k} columns, a best token lies at place {x['place']:,} ({'in an answer' if x['part'] else 'in a prompt or other text'}). "
                  f"It is better by {x['better_by']} than the best one that is still found")

    shares = {k: lines[k]["skipped"]["answers"] for k in SIZES}
    same = float((ids[:, 0] == known["best"]).mean())
    near = float((np.abs(place[1024] - known["by_first"]) <= 2 + 0.05 * known["by_first"]).mean())
    valid = [("all 14,113 places of E046", f"{len(about):,}", len(about) == 14113),
             ("the same best token as in E046, at least 99.9%", f"{same:.2%}", same >= 0.999),
             ("with 1,024 columns, the same places as in E046 (within 5%), at least 99%", f"{near:.2%}", near >= 0.99)]
    limits = [(f"c: with 512 columns, at most {LOST} best tokens beyond place {KEPT:,}", str(lines[512]["beyond"]), lines[512]["beyond"] <= LOST),
              (f"b: with 1,024 columns, the search is skipped in at least {SKIPPED:.0%} of the places in answers", f"{shares[1024]:.1%}",
               shares[1024] >= SKIPPED),
              ("b and c together: the same with 512 columns", f"{shares[512]:.1%}", shares[512] >= SKIPPED)]
    print("\n| Limit or condition | Result | Met |\n|---|---|---|")
    for text, found, met in limits + valid:
        print(f"| {text} | {found} | {'yes' if met else 'NO'} |")
    counts = all(met for *_, met in valid)
    result = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "what": "E098: idea N21, parts b and c, counted with the final states of E046",
              "verdict": {text[:text.index(":")]: "passed" if met else "dropped" for text, _, met in limits} if counts else "NOT VALID",
              "limits": limits, "conditions": valid, "places_by_group": {name: int(mine.sum()) for name, mine in groups.items()},
              "by_columns": lines, "lost": lost, "side_file_sha256": e.TESTED, "seconds": round(time.monotonic() - begin),
              "peak_ram_mib": old.peak_ram()}
    OUT.with_suffix(".tmp").write_text(json.dumps(result, indent=1, default=lambda x: x.item()), encoding="utf-8", newline="\n")
    os.replace(OUT.with_suffix(".tmp"), OUT)
    print(f"\n{result['verdict']}\n{result['seconds']} s, at most {result['peak_ram_mib']} MiB of RAM. {OUT}")


def check():
    """The counting against a plain calculation, for a made-up small copy with 1,000 rows."""
    rng, n, size = np.random.default_rng(1), 300, 1000
    copy = rng.integers(0, 256, (size, 32, 18), np.uint8)
    copy[:, :, :2] = rng.uniform(0.01, 0.1, (size, 32, 1)).astype("<f2").view(np.uint8)  # the common step of 32 numbers
    copy, short = copy.reshape(size, -1), rng.normal(size=(n, 1024)).astype(np.float32)
    ids, top = np.stack([rng.permutation(size)[:16] for _ in range(n)]), rng.normal(size=(n, 16)).astype(np.float32)
    place, high, who = rough(copy, short, ids[:, 0], step=300)
    for k in SIZES:
        scores = short[:, :k] @ new.unpack(copy)[:, :k].T
        assert np.abs((scores > np.take_along_axis(scores, ids[:, :1], 1)).sum(1) - place[k]).max() <= 1, "places"
        found = leads(ids, top, high[k], who[k])
        for i, c in itertools.product(range(n), range(16)):
            assert abs(found[i, c] - (top[i, c] - np.delete(scores[i], ids[i, c]).max())) < 1e-3, "leads"
    print("check passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("check", "count"))
    step = parser.parse_args().step
    e.quietly()
    alone()
    if step == "check":
        return check()
    if OUT.exists() and json.loads(OUT.read_text("utf-8"))["verdict"] != "NOT VALID":
        raise SystemExit("Not started: the count already has its result, results\\word-table\\guess.json")
    if (free := winsys.memory()["available_mib"]) < FREE_MIB:
        raise SystemExit(f"Not started: {FREE_MIB} MiB of RAM have to be free, not only {free:.0f}")
    if bench.sha256_file(e.SIDE) != e.TESTED:
        raise SystemExit("Not started: models\\gguf\\word-table.gguf is not the file that was tested in E046")
    emergency = threading.Timer(60 * MINUTES, os._exit, [3])
    emergency.daemon = True
    emergency.start()
    count()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
