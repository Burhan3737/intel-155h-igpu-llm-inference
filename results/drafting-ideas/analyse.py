r"""Replays the logged drafting rounds and prints the numbers used in results\drafting-ideas.md. Runs no engine.

    python -B results\drafting-ideas\analyse.py [2] [3] [4] [6] [7] [8] [lean] [price] [shapes] [branches] [all] [e015] [official] [e032] [all20]
    only these parts; default: everything

Reads NAME.json (counts) and NAME.rounds.json.gz (written by run_ideas.py). The second file has one entry per drafting
round: the draft's three best candidates for every guess, how many guesses the 9B accepted, and where in the answer the
round started. It also holds the 9B's ten best tokens for every written token, except for the first parts of characters
that consist of several tokens: the server leaves those out.

A replay changes what happens inside a round and keeps the places where the measured rounds started. With another setting
they would start elsewhere, so replays are estimates. Speedups are calculated from token counts and measured passes, not timed.
"""
import gzip
import heapq
import itertools
import json
import math
import random
import re
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "feasibility"
TYPES = ["code", "factual", "summary", "creative", "reasoning"]
PROSE = ["factual", "summary", "creative"]
# Costs in milliseconds on the cool laptop, measured on 24 December (results\\first-session.md).
TOKEN = 164  # one token without a helper, server-default
PASS = {1: 168, 2: 171, 4: 174, 8: 193}  # one pass through the 9B with so many tokens (llama-bench)
TWO_STEP = 6.5  # saved per pass by the two-step word table, at most
REST = 8  # everything else in a round: 201 ms for checking and the rest, minus the pass of 8 tokens
DFLASH = 42.6  # all guesses of one round
READ = 5108 / TOKEN  # MB per ms while the 9B reads its weights; used to price files of another size
MTP = 13.2  # one guess with 45,301 rows: the first answer of our run at full speed, before the laptop warmed up
ROW = 3360 / 1e6  # MB per row of the word table
SMALL = 28.2  # one guess of the 0.8B: the fastest of our five answers, and only true with a patch for a cheap undo
# Per round, and per guess made
DRAFT_COST = {"dflash-7": (DFLASH, 0), "dflash-7-45k": (DFLASH - 122.9 / READ, 0), "dflash-7-q3": (DFLASH - 178.3 / READ, 0),
              "dflash-7-q2": (DFLASH - 314.1 / READ, 0), "mtp-3-45k": (0, MTP), "mtp-3-98k": (0, MTP + (98304 - 45301) * ROW / READ),
              "mtp-3": (0, MTP + (248320 - 45301) * ROW / READ), "small-3": (0, SMALL)}


def check(guesses):
    """Milliseconds for the pass that checks so many guesses. Sizes in between are interpolated."""
    n = guesses + 1
    if n in PASS:
        return PASS[n]
    low, high = max(k for k in PASS if k < n), min(k for k in PASS if k > n)
    return PASS[low] + (PASS[high] - PASS[low]) * (n - low) / (high - low)


def counts(name, folder=HERE, total=len(TYPES)):
    """The answers of a finished run by prompt, or nothing."""
    path = folder / f"{name}.json"
    answers = json.loads(path.read_text(encoding="utf-8"))["answers"] if path.exists() else []
    return {a["prompt"]: a for a in answers} if len(answers) == total else {}


def logged(name):
    path = HERE / f"{name}.rounds.json.gz"
    if not path.exists():
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return {a["prompt"]: a for a in json.load(f)}


def usable(a):
    return 1 + a["accepted"] / a["rounds"]


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else float("nan")


def show(title, head, rows):
    print(f"\n{title}\n")
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(x if isinstance(x, str) else f"{x:.2f}" for x in r) + " |")


def pct(x):
    return f"{100 * x:+.1f}%"


# Idea 2 and idea 8: measured counts

def idea2():
    full, rows = counts("mtp-3", OLD), []
    rows.append(["All 248,320 (old run)", *(usable(full[t]) for t in TYPES), statistics.median(usable(a) for a in full.values())])
    for name, label in (("mtp-3", "All 248,320 (logged run)"), ("mtp-3-98k", "98,304"), ("mtp-3-45k", "45,301")):
        if new := counts(name):
            rows.append([label, *(usable(new[t]) for t in TYPES), statistics.median(usable(a) for a in new.values())])
            rows.append(["change against the old run", *(pct(usable(new[t]) / usable(full[t]) - 1) for t in TYPES), ""])
    show("Idea 2: usable tokens per round, MTP with 3 guesses", ["Rows", *TYPES, "median"], rows)
    for name in ("mtp-3", "mtp-3-98k", "mtp-3-45k"):
        if new := counts(name):
            same = {t: next((i for i, (x, y) in enumerate(zip(new[t]["token_ids"], full[t]["token_ids"]), 1) if x != y), None)
                    for t in TYPES}
            print(f"{name}: first token that differs from the old run: {same}; rounds {[new[t]['rounds'] for t in TYPES]}, "
                  f"accepted {[new[t]['accepted'] for t in TYPES]}")


def idea8():
    if new := counts("small-3"):
        show("Idea 8: usable tokens per round, 0.8B with 3 guesses", ["", *TYPES, "median"], [
            ["predicted", 3.29, 2.48, 2.28, 1.98, 3.63, 2.48],
            ["measured", *(usable(new[t]) for t in TYPES), statistics.median(usable(a) for a in new.values())]])


# Idea 3: guesses that the 9B rejected although they were its close second choice

def rejected(a):
    """For every round that ended at a wrong guess: place of that guess, its rank for the 9B, distance to the 9B's choice."""
    for r in a["rounds"]:
        k, i = r["accepted"], r["at"] + r["accepted"]
        if k < r["checked"] and i < len(a["tokens"]):
            top = a["top10"][i][1]
            ranks = [t for t, _ in top]
            guess = r["candidates"][k][0][0]
            rank = ranks.index(guess) + 1 if guess in ranks else None
            yield {"place": k, "rank": rank, "gap": top[0][1] - top[rank - 1][1] if rank else None, "at": i, "guess": guess}


def continuation(a):
    """Expected further accepted guesses after guess k was accepted, from this answer's own rates."""
    n = max(r["checked"] for r in a["rounds"])
    reach = [sum(r["accepted"] >= k for r in a["rounds"]) for k in range(n + 1)]
    return [sum(reach[k + 1:]) / reach[k] if reach[k] else 0 for k in range(n + 1)]


def judged():
    """Close calls judged by the Q6_K file on the same text: {prompt: {place: (gap for Q4_K_M, gap for Q6_K)}}.

    Both gaps are first choice minus second choice of Q4_K_M, so a negative second gap means that Q6_K prefers the other."""
    path, out = HERE / "q6-check.places.json", {}
    if not path.exists():
        return out
    answers = {a["prompt_sha256"]: a for a in logged("dflash-7").values()}
    for c in json.loads(path.read_text(encoding="utf-8")):
        a = answers[c["prompt_sha256"]]
        out[a["prompt"]] = found = {}
        for i, top in c["places"]:
            (one, p1), (two, p2) = a["top10"][i][1][:2]
            other = dict(map(tuple, top))
            if one in other and two in other:
                found[i] = (p1 - p2, other[one] - other[two])
    return out


def idea3(limits=(0.1, 0.25, 0.5, 1.0)):
    calls = judged()
    pairs = [g for places in calls.values() for g in places.values()]
    if pairs:
        limit = statistics.median(abs(b - a) for a, b in pairs)
        limits = sorted({*limits, round(limit, 3)})
        print(f"\nIdea 3: {len(pairs)} close calls (Q4_K_M gap below 1) judged by Q6_K. Median change of the gap: {limit:.3f}. "
              f"Q6_K prefers the other token in {100 * mean(b < 0 for _, b in pairs):.0f}% of them")
        for lo, hi in ((0, 0.1), (0.1, 0.25), (0.25, 0.5), (0.5, 1)):
            part = [b < 0 for a, b in pairs if lo <= a < hi]
            print(f"  gap {lo} to {hi}: {sum(part)} of {len(part)}")
    for name in ("dflash-7", "mtp-3-98k"):
        if not (run := logged(name)):
            continue
        rows = []
        for t in TYPES:
            a = run[t]
            wrong, extra, n, base = list(rejected(a)), continuation(a), len(a["rounds"]), usable_of(a["rounds"])
            cells = []
            for limit in limits:
                hit = [w for w in wrong if w["rank"] == 2 and w["gap"] < limit]
                low, high = len(hit) / n, sum(1 + extra[w["place"] + 1] for w in hit) / n
                q6 = [calls[t][w["at"]][1] < 0 for w in hit if name == "dflash-7" and w["at"] in calls.get(t, {})]
                cells.append(f"{len(hit)}: {pct(low / base)} to {pct(high / base)}" + (f", Q6_K agrees with {sum(q6)}" if q6 else ""))
            rows.append([t, str(n), str(len(wrong)), str(sum(w["rank"] == 2 for w in wrong)), base, *cells])
        show(f"Idea 3, {name}: rounds ended by the 9B's second choice, and the gain if it had been accepted (only that token, or "
             "with the usual continuation)", ["prompt", "rounds", "ended by a wrong guess", "guess was second choice",
                                             "usable now", *(f"gap below {x}" for x in limits)], rows)


def usable_of(rounds):
    return 1 + mean(r["accepted"] for r in rounds)


# Idea 4: branches

def walk(r, tokens, tree):
    """How many tokens of the real answer the tree contains. A path is a tuple of ranks: (0, 1) = first choice, then second."""
    path = ()
    while len(path) < len(r["candidates"]) and r["at"] + len(path) < len(tokens):
        ids = [t for t, _ in r["candidates"][len(path)]]
        real = tokens[r["at"] + len(path)]
        if real not in ids or path + (ids.index(real),) not in tree:
            break
        path += (ids.index(real),)
    return len(path)


def chain(n):
    return {(0,) * k for k in range(1, n + 1)}


def best_by_draft(r, places):
    """The most likely guesses according to the draft's own probabilities."""
    tree, queue = set(), [(-1.0, ())]
    while queue and len(tree) < places + 1:
        p, path = heapq.heappop(queue)
        tree.add(path)
        if len(path) < len(r["candidates"]):
            for k, (_, q) in enumerate(r["candidates"][len(path)]):
                heapq.heappush(queue, (p * q, path + (k,)))
    return tree - {()}


def idea4():
    if not (run := logged("dflash-7")):
        return
    planned = chain(5) | {(1,), (0, 1)}
    rows = []
    for t in TYPES:
        a = run[t]
        first = [r for r in a["rounds"] if r["at"] < len(a["tokens"])]
        value = {}
        for label, tree in (("now", lambda r: chain(7)), ("planned", lambda r: planned), ("by draft", lambda r: best_by_draft(r, 7)),
                            ("14 by draft", lambda r: best_by_draft(r, 14))):
            value[label] = 1 + mean(walk(r, a["tokens"], tree(r)) for r in first)

        def hit(place, ranks):
            """Rounds that failed exactly at this guess, and how often the right token was among the draft's other choices."""
            failed = [r for r in first if r["accepted"] == place and r["at"] + place < len(a["tokens"])]
            return f"{sum(a['tokens'][r['at'] + place] in [x for x, _ in r['candidates'][place][1:ranks]] for r in failed)} of {len(failed)}"
        rows.append([t, hit(0, 2), hit(0, 3), hit(1, 2), hit(1, 3), value["now"],
                     *(f"{value[k]:.2f} ({pct(value[k] / value['now'] - 1)})" for k in ("planned", "by draft", "14 by draft"))])
    show("Idea 4, DFlash: where the right token was when a guess failed, and usable tokens per round with branches",
         ["prompt", "guess 1 wrong, right token was 2nd choice", "2nd or 3rd", "guess 2 wrong, right token was 2nd choice",
          "2nd or 3rd", "7 in a chain (now)", "chain of 5 plus 2nd choices for guesses 1 and 2", "best 7 by the draft's own odds",
          "best 14 by the draft's own odds"], rows)


# Idea 6: both helpers together

def idea6():
    d, m = logged("dflash-7"), logged("mtp-3-98k")
    if not d or not m:
        return
    rows, everything = [], []
    for t in TYPES:
        a, b = d[t], m[t]
        same = next((i for i, (x, y) in enumerate(zip(a["tokens"], b["tokens"])) if x != y), min(len(a["tokens"]), len(b["tokens"])))
        other = {r["at"]: r for r in b["rounds"]}
        pairs = [(r, other[r["at"]]) for r in a["rounds"] if r["at"] in other and r["at"] + 3 <= same]
        res = []
        for x, y in pairs:
            text = a["tokens"][x["at"]:]
            dg, mg = [c[0][0] for c in x["candidates"]], [c[0][0] for c in y["candidates"]]
            alone = first_wrong(dg, text)
            by_mtp = first_wrong(mg, text)
            best = 0  # a perfect referee: at every place it picks whichever helper is right
            while best < min(len(dg), len(text)) and (dg[best] == text[best] or best < len(mg) and by_mtp > best):
                best += 1
            in_top3 = any(tok == text[0] for tok, _ in x["candidates"][0])
            res.append((alone >= 1, by_mtp >= 1, alone >= 1 or by_mtp >= 1, alone, best, in_top3))
        everything += res
        rows.append(summary6(t, len(a["rounds"]), res))
    rows.append(summary6("all", sum(len(a["rounds"]) for a in d.values()), everything))
    show("Idea 6: rounds of both runs that started at the same token of the same text",
         ["prompt", "DFlash rounds", "comparable", "DFlash guess 1 right", "MTP guess 1 right", "at least one right",
          "usable, DFlash alone", "usable, perfect referee", "gain at most"], rows)


def first_wrong(guesses, text):
    return next((i for i, (g, t) in enumerate(zip(guesses, text)) if g != t), min(len(guesses), len(text)))


def summary6(label, total, res):
    if not res:
        return [label, str(total), "0", *[""] * 6]
    alone, best = 1 + mean(r[3] for r in res), 1 + mean(r[4] for r in res)
    return [label, str(total), str(len(res)), *(f"{100 * mean(r[k] for r in res):.0f}%" for k in range(3)), alone, best, pct(best / alone - 1)]


# Idea 7: how many guesses

def replay(rounds, cost, n, p_min):
    """Calculated speedup with at most n guesses, stopping at the first guess below p_min. Needs a run with at least n."""
    fixed, each = cost
    tokens = ms = 0
    for r in rounds:
        odds = [c[0][1] for c in r["candidates"][:n]]
        sent = next((i for i, p in enumerate(odds) if p < p_min), len(odds))
        made = min(sent + 1, len(odds))  # the guess that falls below the limit has already been paid for
        tokens += min(r["accepted"], sent) + 1
        ms += fixed + each * made + check(sent) + REST
    return tokens / len(rounds), TOKEN * tokens / ms


def idea7():
    for name, start in (("dflash-7", (7, 0)), ("mtp-3-98k", (3, 0)), ("mtp-3-45k", (3, 0))):
        if name not in DRAFT_COST or not (run := logged(name)):
            continue
        grid = {(n, p): {t: replay(run[t]["rounds"], DRAFT_COST[name], n, p) for t in TYPES}
                for n in range(1, start[0] + 1) for p in (0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6)}
        score = {k: mean(v[t][1] / grid[start][t][1] for t in PROSE) for k, v in grid.items()}
        median = {k: statistics.median(x[1] for x in v.values()) for k, v in grid.items()}
        keep = sorted(score, key=lambda k: -score[k])[:4]
        keep += [k for k in [start, *((n, 0) for n in range(start[0], 0, -1))] if k not in keep]
        show(f"Idea 7, {name}: calculated speedup (tokens per round) with other limits",
             ["guesses", "p-min", *TYPES, "median", "prose against the measured setting"],
             [[str(n), str(p), *(f"{grid[n, p][t][1]:.2f} ({grid[n, p][t][0]:.2f})" for t in TYPES), median[n, p],
               pct(score[n, p] - 1)] for n, p in keep])
    if run := logged("mtp-3-98k"):  # how far can a replay be trusted? Real runs with 1 and 2 guesses exist for the full table.
        real = {n: counts(f"mtp-{n}", OLD) for n in (1, 2)}
        show("Check of the replay: usable tokens per round, replayed from the run with 3 guesses against real runs",
             ["guesses", "", *TYPES], [row for n in real for row in (
                 [str(n), "replayed", *(replay(run[t]["rounds"], (0, 0), n, 0)[0] for t in TYPES)],
                 [str(n), "real", *(usable(real[n][t]) for t in TYPES)])])


# A leaner DFlash file

def guessing_time(name):
    """Milliseconds of guessing per round, one value per answer, from the engine's own log. The runs were not speed tests."""
    log = (HERE / f"{name}.engine.log").read_text(encoding="utf-8")
    out, before = [], (0, 0.0)
    for calls, ms in re.findall(r"statistics .*?#calls\(b,g,a\) =\s*\d+\s+(\d+)\s.*?dur\(b,g,a\) = [\d.]+, ([\d.]+),", log):
        out.append((float(ms) - before[1]) / (int(calls) - before[0]))
        before = int(calls), float(ms)
    return out


def lean():
    names = [n for n in ("dflash-7", "dflash-7-45k", "dflash-7-q3", "dflash-7-q2") if counts(n)]
    base, rows = counts("dflash-7"), []
    for name in names:
        a = counts(name)
        cost = DRAFT_COST[name][0] + check(7) + REST
        speed = [TOKEN * usable(a[t]) / cost for t in TYPES]
        rows.append([name, *(f"{usable(a[t]):.2f} ({pct(usable(a[t]) / usable(base[t]) - 1)})" for t in TYPES),
                     f"{cost:.1f}", statistics.median(speed), " / ".join(f"{x:.0f}" for x in guessing_time(name))])
    show("Leaner DFlash files: usable tokens per round", ["file", *TYPES, "ms per round, calculated", "median speedup, calculated",
                                                         "ms of guessing per round in these runs"], rows)


# All helpers side by side, and shapes that were tried after the planned ones

def price(name, places):
    """Milliseconds per round if so many places are checked in one pass."""
    fixed, each = DRAFT_COST[name]
    return fixed + each * int(name.split("-")[1]) + check(places) + REST


def prices():
    rows = []
    for name in ("mtp-3", "mtp-3-98k", "mtp-3-45k", "small-3", "dflash-7"):
        if a := counts(name) or counts(name, OLD):
            ms = price(name, int(name.split("-")[1]))
            speed = [TOKEN * usable(a[t]) / ms for t in TYPES]
            rows.append([name, f"{DRAFT_COST[name][1]:.1f}", f"{ms:.0f}", f"{ms / TOKEN:.2f}", *speed, statistics.median(speed)])
    show("Calculated speedup of every helper as it is", ["helper", "ms per guess", "ms per round", "in plain tokens", *TYPES, "median"], rows)


def side_places(r, places):
    """A chain plus the most likely second and third choices as dead ends. MTP knows no guesses behind them."""
    n, p, ends = len(r["candidates"]), 1, []
    for i, choices in enumerate(r["candidates"]):
        ends += [(p * q, (0,) * i + (k,)) for k, (_, q) in enumerate(choices) if k]
        p *= choices[0][1]
    return chain(n) | {path for _, path in sorted(ends, reverse=True)[:max(0, places - n)]}


def expected(r, tree):
    """Accepted guesses that the draft's own probabilities promise for a tree."""
    return sum(math.prod(r["candidates"][i][k][1] for i, k in enumerate(path)) for path in tree if len(path) <= len(r["candidates"]))


def two_chains(r):
    """Two chains of 3 guesses if the draft expects more from them than from one chain of 7."""
    paths = list(itertools.product(range(3), repeat=min(3, len(r["candidates"]))))
    parts = lambda *chosen: {path[:i] for path in chosen for i in range(1, len(path) + 1)}
    best = max(paths, key=lambda p: expected(r, parts(p)))
    both = parts(best, max(paths, key=lambda p: expected(r, parts(best, p))))
    return both if expected(r, both) > expected(r, chain(7)) else chain(7)


def shapes():
    rows = []
    jumpless = PASS[8] + 7 * (PASS[8] - PASS[4]) / 4  # a pass of 15 tokens if it grew no faster than from 4 to 8
    for label, name, tree, ms in (
            ("DFlash, one chain of 7", "dflash-7", lambda r: chain(7), price("dflash-7", 7)),
            ("DFlash, two chains of 3 when unsure", "dflash-7", two_chains, price("dflash-7", 7)),
            ("DFlash, 14 places, if passes over 8 tokens did not jump", "dflash-7", lambda r: best_by_draft(r, 14), DFLASH + jumpless + REST),
            ("MTP, 45,301 rows, 3 guesses", "mtp-3-45k", lambda r: chain(3), price("mtp-3-45k", 3)),
            ("the same with 2 side places", "mtp-3-45k", lambda r: side_places(r, 5), price("mtp-3-45k", 5)),
            ("the same with the two-step word table", "mtp-3-45k", lambda r: side_places(r, 5), price("mtp-3-45k", 5) - TWO_STEP)):
        run = logged(name)
        tokens = [1 + mean(walk(r, run[t]["tokens"], tree(r)) for r in run[t]["rounds"] if r["at"] < len(run[t]["tokens"])) for t in TYPES]
        speed = [TOKEN * x / ms for x in tokens]
        rows.append([label, *(f"{v:.2f} ({x:.2f})" for v, x in zip(speed, tokens)), statistics.median(speed)])
    show("Other shapes, tried after the results of idea 4: calculated speedup (tokens per round)", ["shape", *TYPES, "median"], rows)


# What branches cost (research\\branching-drafts.md)

STATE = 24 * 32 * 128 * 128 * 4 / 1e6  # MB: running state of the 24 delta-net layers, 32 heads with 128 x 128 numbers each
ALL_STATE = 60.8 * 2**20 / 1e6  # MB: the same with the stored inputs of one pass, from llama.cpp's log
WINDOWS = (8 * 4 - 11) * 8192 * 4 * 24 * 2 / 1e6  # MB: 8 rows with 4 inputs each instead of 11 shared ones, read and written


def branches():
    if not (run := logged("dflash-7")):
        return
    luck, rows, ends, now, new = random.Random(1), [], {}, {}, {}
    for t in TYPES:
        a = run[t]
        inside = [r for r in a["rounds"] if r["at"] < len(a["tokens"])]
        trees = [best_by_draft(r, 7) for r in inside]
        tips = [sum(not any(q[:-1] == p for q in tree) for p in tree) for tree in trees]
        pairs = [(1 + walk(r, a["tokens"], chain(7)), 1 + walk(r, a["tokens"], tree)) for r, tree in zip(inside, trees)]
        ends[t], now[t], new[t] = mean(tips), mean(x for x, _ in pairs), mean(y for _, y in pairs)
        draws = sorted(sum(y for _, y in some) / sum(x for x, _ in some) - 1
                       for some in (luck.choices(pairs, k=len(pairs)) for _ in range(2000)))
        rows.append([t, str(len(pairs)), now[t], new[t], pct(new[t] / now[t] - 1), f"{pct(draws[100])} to {pct(draws[1899])}", ends[t],
                     f"{mean(n == 1 for n in tips):.0%}"])
    show("Branches: 7 places by the draft's own odds, before costs", ["prompt", "rounds", "usable tokens now", "with branches", "gain",
         "90% range from the luck of the rounds", "branch ends per round", "rounds without a branch"], rows)
    rows = []
    for label, ms in (("no costs", lambda n: 0), ("A, 2 ms", lambda n: 2), ("A, 5 ms", lambda n: 5), ("B, 7 ms", lambda n: 7),
                      ("B, 13 ms", lambda n: 13), ("C, a full copy per extra branch", lambda n: 2 * ALL_STATE / READ * (n - 1)),
                      ("D, a full state per branch end", lambda n: (WINDOWS + (3 * n - 1) * STATE) / READ)):
        cost = {t: ms(ends[t]) for t in TYPES}
        speed = {t: TOKEN * new[t] / (price("dflash-7", 7) + cost[t]) for t in TYPES}
        rows.append([label, *(f"{pct(new[t] / now[t] / (1 + cost[t] / price('dflash-7', 7)) - 1)} ({cost[t]:.1f} ms)" for t in TYPES),
                     statistics.median(speed.values())])
    show("What is left after the costs per round", ["way", *TYPES, "median speedup"], rows)
    print(f"State {STATE:.1f} MB, once through the RAM {STATE / READ:.1f} ms. Full copy {2 * ALL_STATE / READ:.1f} ms. Windows {WINDOWS / READ:.1f} ms")


# E015 and E032: all 20 tuning prompts, and 11 guesses instead of 7

BRANCH_MS = 5  # extra time per round for branches, the upper end of way A in research\\branching-drafts.md
BRANCH_LIMIT, GUESS_LIMIT = 0.10, 1.24  # set in experiments\\LEDGER.md before the runs
N10 = 212  # ms per round with the smaller word table and four other changes, calculated in research\\round-anatomy.md, section 5
ROUND_1 = "20261224T151322Z_server-igpu-dflash_a2ea.json"  # the official session's first run with DFlash


def verdict(passed, done, planned):
    if done < planned:
        return f"no verdict, because only {done} of {planned} prompts are done"
    return "**passed**" if passed else "**missed**"


def e015():
    if not (run := logged("e015")):
        return
    ms, old, rows, tokens, left = price("dflash-7", 7), logged("dflash-7"), [], {}, {}
    for p, a in run.items():
        inside = [r for r in a["rounds"] if r["at"] < len(a["tokens"])]
        now, new = (1 + mean(walk(r, a["tokens"], tree(r)) for r in inside) for tree in (lambda r: chain(7), lambda r: best_by_draft(r, 7)))
        tokens[p], left[p] = usable_of(a["rounds"]), new / now / (1 + BRANCH_MS / ms) - 1
        rows.append([p, str(len(a["rounds"])), tokens[p], TOKEN * tokens[p] / ms, new, pct(new / now - 1), pct(left[p])])
    show("E015: DFlash with 7 guesses on the tuning prompts", ["prompt", "rounds", "usable tokens", "calculated speedup",
         "usable tokens with branches", "gain before costs", f"gain after {BRANCH_MS} ms per round"], rows)
    print()
    for label, some in (("all", list(run)), ("own", [p for p in run if p in TYPES]), ("drawn", [p for p in run if p not in TYPES]),
                        *((t, [p for p in run if p.split("-")[0] == t]) for t in TYPES)):
        if some:
            middle = statistics.median(tokens[p] for p in some)
            print(f"Median of {len(some):2} prompts, {label}: {middle:.2f} usable tokens, {TOKEN * middle / ms:.2f}x (calculated); "
                  f"branches {pct(statistics.median(left[p] for p in some))} after costs")
    prose = [left[p] for p in run if p.split("-")[0] in PROSE] or [float("nan")]
    print(f"Limit for branches: at least {pct(BRANCH_LIMIT)} at the median of the 12 prose prompts. Here: "
          f"{pct(statistics.median(prose))} on {len(prose)}, {verdict(statistics.median(prose) >= BRANCH_LIMIT, len(prose), 12)}")
    firmness({p: run[p] for p in run if p.split("-")[0] in PROSE}, ms)
    same = [p for p in old if p in run and old[p]["tokens"] == run[p]["tokens"]
            and [r["accepted"] for r in old[p]["rounds"]] == [r["accepted"] for r in run[p]["rounds"]]]
    print(f"Same answer and same rounds as in the run of 24 December, 08:39: {len(same)} of {len([p for p in old if p in run])} own prompts")


def firmness(run, ms):
    """How much the figure for branches depends on the cost, on the last round of every answer and on the luck of the rounds."""
    def pairs(a, whole):
        return [(1 + walk(r, a["tokens"], chain(7)), 1 + walk(r, a["tokens"], best_by_draft(r, 7))) for r in a["rounds"]
                if r["at"] + (8 if whole else 1) <= len(a["tokens"])]

    def middle(found, cost=BRANCH_MS):
        return statistics.median(sum(y for _, y in x) / sum(x for x, _ in x) / (1 + cost / ms) - 1 for x in found.values())

    rounds, rnd = {p: pairs(a, False) for p, a in run.items()}, random.Random(1)
    luck = sorted(middle({p: rnd.choices(x, k=len(x)) for p, x in rounds.items()}) for _ in range(2000))
    whole = middle({p: pairs(a, True) for p, a in run.items()})
    print("The same median: " + ", ".join(f"{pct(middle(rounds, c))} at {c} ms per round" for c in (2, 4, 5))
          + f"; {pct(whole)} without the rounds that the end of an answer cuts off; 90% range from the luck of the rounds "
          f"{pct(luck[100])} to {pct(luck[1899])}")
    now = {p: usable_of(a["rounds"]) for p, a in run.items()}
    new = [now[p] * sum(y for _, y in x) / sum(x for x, _ in x) / (1 + BRANCH_MS / ms) for p, x in rounds.items()]
    print(f"Read differently, as the gain of the median speed of these prompts: {pct(statistics.median(new) / statistics.median(now.values()) - 1)}")


def official():
    """E015 beside the DFlash run of round 1 of the official session, which had no step log and the default batch size."""
    if not (run := counts("e015", total=20)):
        return
    first = json.loads((HERE.parent / "raw" / ROUND_1).read_text(encoding="utf-8"))
    rows, same, pairs = [], 0, []
    for r in (r for r in first["repetitions"] if r["phase"] == "measured" and r["prompt"] in run):
        a, ids = run[r["prompt"]], [int(x) for x in (r["output_token_ids"] or "").split()]  # one answer has no list, see run_ideas.py
        differ = next((i for i, (x, y) in enumerate(zip(a["token_ids"], ids), 1) if x != y), None)
        equal = (a["drafted"], a["accepted"], a["text_sha256"]) == (r["draft_tokens"], r["draft_accepted"], r["output_sha256"])
        same += equal
        # The formula of results\\official-session\\report.py for both. It also counts the passes without guesses at the end.
        x, y = ((n - 1) / (n - 1 - k) for n, k in ((r["gen_tokens"], r["draft_accepted"]), (a["written_tokens"], a["accepted"])))
        pairs.append((x, y))
        rows.append([r["prompt"], f"{r['draft_accepted']} of {r['draft_tokens']}", f"{a['accepted']} of {a['drafted']}", x, y,
                     pct(y / x - 1), "none" if differ is None else str(differ), "yes" if equal else "no"])
    show("E015 against round 1 of the official session", ["prompt", "accepted, round 1", "accepted, E015", "usable, round 1", "usable, E015",
         "change", "first other token", "identical"], rows)
    print(f"\nIdentical text and counts: {same} of {len(rows)}. Median usable tokens by the report's formula: "
          f"{statistics.median(x for x, _ in pairs):.2f} in round 1, {statistics.median(y for _, y in pairs):.2f} here")


def e032():
    seven, eleven = logged("e015"), logged("e032")
    rows, hits = [], 0
    for p in (p for p in eleven if p in seven):
        x, y = usable_of(seven[p]["rounds"]), usable_of(eleven[p]["rounds"])
        hits += y / x >= GUESS_LIMIT
        texts = seven[p]["tokens"], eleven[p]["tokens"]
        same = next((i for i, (k, m) in enumerate(zip(*texts)) if k != m), min(map(len, texts)))
        rows.append([p, x, y, y / x, "yes" if y / x >= GUESS_LIMIT else "no", f"{same} of {len(texts[0])}"])
    if rows:
        show("E032: 11 guesses instead of 7", ["prompt", "usable tokens with 7", "with 11", "times", f"at least {GUESS_LIMIT}",
             "tokens before the texts part"], rows)
        # With the fix, 12 tokens should cost 1.3 times as much as one, and 4 more guesses about 4 ms (research\\vulkan-small-batches.md)
        longer, middle = (DFLASH + 4 + 1.3 * PASS[1] + REST) / price("dflash-7", 7), statistics.median(r[3] for r in rows)
        print(f"\nMedian: {middle:.2f} times. After the fix for longer passes, that would be {pct(middle / longer - 1)} speed (calculated)")
        print(f"\nLimit: at least {GUESS_LIMIT} times on 4 of 8 prompts. Here: {hits} of {len(rows)}, {verdict(hits >= 4, len(rows), 8)}")


# Which combination comes closest to 3x?

def factors(run):
    """For every prompt of a logged run: usable tokens now, and the factors for branches, near-misses at the honest limit
    and near-misses with a gap up to 1."""
    limit = statistics.median(abs(b - a) for places in judged().values() for a, b in places.values())
    now, branches, near, nearer = {}, {}, {}, {}
    for t, a in run.items():
        extra = continuation(a)
        now[t] = usable_of(a["rounds"])
        inside = [r for r in a["rounds"] if r["at"] < len(a["tokens"])]
        branches[t] = mean(walk(r, a["tokens"], best_by_draft(r, 7)) + 1 for r in inside) / mean(
            walk(r, a["tokens"], chain(7)) + 1 for r in inside)
        for gain, most in ((near, limit), (nearer, 1)):
            hit = [w for w in rejected(a) if w["rank"] == 2 and w["gap"] < most]
            gain[t] = 1 + sum(1 + extra[w["place"] + 1] for w in hit) / len(a["rounds"]) / now[t]
    return now, branches, near, nearer


def combine():
    now, branches, near, nearer = factors(logged("dflash-7"))
    trained = dict.fromkeys(TYPES, 1.10)
    q3 = check(0) * (1 - 4226 / 5097)  # MB read per pass by the Q3_K_M and the Q4_K_M file. The extra tokens are computing
    rows, tokens, ms = [], dict(now), DFLASH + check(7) + REST
    for label, factor, saved in (("DFlash as it is", None, 0), ("+ branches", branches, 0), ("+ two-step word table", None, TWO_STEP),
                                 ("+ draft trained further (assumed)", trained, 0), ("+ near-misses at the honest limit", near, 0),
                                 ("+ 9B at 3 bits (Q3_K_M)", None, q3), ("same, near-misses with a gap up to 1", {
                                     t: nearer[t] / near[t] for t in TYPES}, 0)):
        tokens = {t: tokens[t] * (factor[t] if factor else 1) for t in TYPES}
        ms -= saved
        speed = {t: TOKEN * min(tokens[t], 8) / ms for t in TYPES}
        rows.append([label, *(speed[t] for t in TYPES), statistics.median(tokens.values()), f"{ms:.0f}", statistics.median(speed.values())])
    show("Calculated speedup when steps are added one after the other", ["step", *TYPES, "median tokens", "ms per round",
                                                                         "median speedup"], rows)
    print(f"3x needs {3 * (DFLASH + check(7) + REST) / TOKEN:.2f} usable tokens per round at today's price")


def combine20():
    """The steps of combine() on all 20 tuning prompts, with the cost of branches, on the cool laptop and in continuous writing."""
    if len(run := logged("e015")) < 20:
        return
    now, branches, near, _ = factors(run)
    own = [p for p in run if p in TYPES]
    # Continuous writing: one token takes 209 instead of 168 ms, a pass of 8 tokens 230 instead of 193 (E021). I assume that
    # the helper, which nobody has timed there, slows down like a single token.
    token = {"cool": TOKEN, "hot": TOKEN * 209 / 168}
    ms = {"cool": DFLASH + check(7) + REST, "hot": DFLASH * 209 / 168 + 230 + REST}
    first, tokens, rows = dict(ms), dict(now), []
    for label, factor, extra in (("DFlash as it is", None, 0), (f"+ branches, {BRANCH_MS} ms per round", branches, BRANCH_MS),
                                 ("+ two-step word table", None, -TWO_STEP), ("+ draft trained further (assumed)", dict.fromkeys(run, 1.10), 0),
                                 ("+ near-misses at the honest limit", near, 0)):
        tokens = {p: min(tokens[p] * (factor[p] if factor else 1), 8) for p in run}
        ms = {k: v + extra for k, v in ms.items()}
        speed = {k: {p: token[k] * tokens[p] / ms[k] for p in run} for k in ms}
        rows.append([label, statistics.median(tokens.values()), statistics.median(speed["cool"][p] for p in own),
                     *(x for k in ms for x in (statistics.median(speed[k].values()), str(sum(v >= 3 for v in speed[k].values()))))])
    show("The same steps on all 20 tuning prompts, calculated", ["step", "median tokens, 20 prompts", "own 5, cool", "all 20, cool",
         "at 3x or more", "all 20, continuous", "at 3x or more"], rows)
    middle = statistics.median(now.values())
    print("\n3x at the median of the 20 prompts needs " + "; ".join(
        f"{k}: {3 * first[k] / token[k]:.2f} usable tokens at today's {first[k]:.0f} ms per round, or a round of {middle * token[k] / 3:.0f} ms "
        f"with today's {middle:.2f} tokens" for k in first))
    for label, tokens, more in (("as it is", now, 0), ("with branches", {p: now[p] * branches[p] for p in run}, BRANCH_MS)):
        speed = TOKEN * statistics.median(tokens.values()) / (N10 + more)
        print(f"With a round of {N10} ms (cool): DFlash {label} {speed:.2f}x, so 3x needs {pct(3 / speed - 1)} usable tokens")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ideas = {"2": idea2, "3": idea3, "4": idea4, "6": idea6, "7": idea7, "8": idea8, "lean": lean, "price": prices, "shapes": shapes, "branches": branches,
             "all": combine, "e015": e015, "official": official, "e032": e032, "all20": combine20}
    for k in sys.argv[1:] or ideas:
        ideas[k]()


if __name__ == "__main__":
    main()
