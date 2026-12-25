r"""What should a pass through the 9B carry? The counts for research\new-angles-places.md, on the recorded rounds of DFlux. No engine.

    python -I -B research\places.py check          compares the trees here with the older functions in record_rounds.py. Seconds
    python -I -B research\places.py all            all parts, less than half a minute. Or name single parts:
        limits     usable tokens with 7 to 63 places, the most that DFlux's candidates allow, one fixed shape, sharper or flatter odds
        missing    how often DFlux's candidates lack the right token, after first choices only and after a second one
        shapes     39 shapes, with their speed at five prices for each token above 8, and how sure the best number of places is
        second     a second pass of DFlux behind its own guesses (ideal case), blocks from the last offer, copying from the text
        hints      the last offer and the 9B's predictions behind rejected guesses, mixed into DFlux's odds
        helpers    DFlux and DFlash in one tree
        longer     DFlux with 8 to 11 guesses, if the new ones were as good as its last ones

It reads results\recorded-rounds-2\ (the sound recording, E117) and results\drafting-ideas\ (DFlash's rounds of E015 and E032). It only
counts. Every speed is calculated from the counts and from prices that are assumed, not measured. Before counting, a prediction was written
down for each part; the report shows them beside the results.

Words
- Round, usable tokens, offer: see record_rounds.py. A place is one guess in the pass, so 15 places make a pass of 16 tokens.
- Tree by odds: the places go to the most likely guesses, by DFlux's own odds, as in record_rounds.branches() and more_branches.py.
- Main line: DFlux's first choices, one after the other, as they are used today. Detour: a choice that is not the first one.
- End: a guess that nothing follows.
"""
import collections
import gzip
import heapq
import json
import random
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_rounds as rr  # noqa: E402  (before numpy, because it sets the number of numpy's threads)

import numpy as np  # noqa: E402

DATA, LOGS = rr.ROOT / "results" / "recorded-rounds-2", rr.ROOT / "results" / "drafting-ideas"
G, WIDTH = rr.GUESSES, rr.TOP
DEEP = 14                                # guesses with a second block
REPLAYS = 13                             # the exact replay, and 12 in which one round in five starts one token earlier or later
PRICES = 1.5, 2.0, 2.5, 3.0, 3.5         # milliseconds for each token above 8
SIZES = *range(7, 24), 27, 31            # numbers of places in trees by odds
ROUNDS = 280, 212                        # milliseconds of a round today: long texts and cool laptop, both with P7, P10 and N10 (calculated)
BRANCHING, REBUILD = 5.0, 4.5            # milliseconds per round with branches (E015), and for another number of tokens than in the last pass

Place = collections.namedtuple("Place", "chance depth parent right main number")


class Text:
    """A recorded answer. Place i in it means: i + 1 tokens of the answer are known, and a round starts."""

    def __init__(self, name, x):
        self.name, self.x, self.text = name, x, x["answer"].tolist()
        self.starts = len(self.text) - G  # from the first so many places on, 7 real tokens follow
        self.odds = rr.softmax(x["scores"])
        with np.errstate(divide="ignore"):
            self.logs = np.log(self.odds)
        self.order = np.argsort(-self.logs, -1, kind="stable")
        self.real = [rr.located(x["ids"][i], self.after(i)) for i in range(self.starts)]

    def after(self, i, many=G):
        return self.text[i + 1:i + 1 + many]

    def tree(self, i, most, **limits):
        return tree(self.logs[i].tolist(), self.order[i].tolist(), self.real[i], most, **limits)


def tree(logs, order, real, most, detours=99, ends=99):
    """The most likely places, best first, as a list of Place. detours: how many a path may have. ends: how many the tree may have."""
    out, grown, tips, tie = [], set(), 0, 0
    heap = [(-logs[0][0][order[0][0][0]], 0, 0, 0, 0, 0.0, True, -1, 0)]
    while heap and len(out) < most:
        minus, _, depth, before, rank, up, true, parent, turns = heapq.heappop(heap)
        number = order[depth][before][rank]
        new_tip = parent == -1 or parent in grown
        if new_tip and tips >= ends:
            continue
        tips += new_tip
        grown.add(parent)
        here, turned = true and number == real[depth], turns + (rank > 0)
        out.append(Place(float(np.exp(-minus)), depth + 1, parent, here, not turned, number))
        if depth + 1 < len(logs):
            tie += 1
            heapq.heappush(heap, (minus - logs[depth + 1][number][order[depth + 1][number][0]], tie, depth + 1, number, 0, -minus, here,
                                  len(out) - 1, turned))
        if rank + 1 < len(order[depth][before]) and turns < detours:
            tie += 1
            heapq.heappush(heap, (-(up + logs[depth][before][order[depth][before][rank + 1]]), tie, depth, before, rank + 1, up, true, parent, turns))
    return out


def grown(children, root, real, most, depth):
    """The same, but for tokens. children(state, depth) gives (token, state, chance). Returns the number of right guesses."""
    heap, tie, right = [(-c, -k, 0, token, state, True) for k, (token, state, c) in enumerate(children(root, 0))], 0, 0
    heapq.heapify(heap)
    for _ in range(most):
        if not heap:
            break
        _, _, d, token, state, true = heapq.heappop(heap)
        here = true and token == real[d]
        right += here
        if d + 1 < depth:
            for following, after, c in children(state, d + 1):
                if c > 1e-6:
                    tie += 1
                    heapq.heappush(heap, (-c, tie, d + 1, following, after, here))
    return right


def replay(right, end, seed=0):
    """Rounds one after the other. right(place, place of the round before or None) -> right guesses. Returns [(place, usable tokens)]."""
    rnd, at, before, out = random.Random(seed), 0, None, []
    while at < end:
        usable = right(at, before) + 1
        out.append((at, usable))
        step = max(1, usable + rnd.choice((-1, 1))) if seed and rnd.random() < 0.2 else usable
        before, at = at, at + step
    return out


def usable(right, end):
    rounds = replay(right, end)
    return sum(u for _, u in rounds) / len(rounds)


def groups(names):
    prose = [n for n in names if rr.kind(n) in rr.PROSE]
    return {"prose": prose, "code and reasoning": [n for n in names if n not in prose], "all": list(names)}


def middle(values, names):
    values = [values[n] for n in names if n in values]
    return statistics.median(values) if values else float("nan")


def show(label, new, base):
    gain = {n: 100 * (new[n] / base[n] - 1) for n in new}
    print(f"| {label} | " + " | ".join(f"{middle(new, names):.2f} ({middle(gain, names):+.1f}%)" for names in groups(new).values()) + " |", flush=True)


def head(title, first="shape"):
    print(f"\n{title}\n\n| {first} | prose | code and reasoning | all 20 prompts |\n|---|---|---|---|")


# ---------------------------------------------------------------- limits and gaps

def ranks(t, i):
    """The rank of each right token after the right token before it, up to the first one that is no candidate."""
    out, before = [], 0
    for d, k in enumerate(t.real[i]):
        if k < 0:
            break
        out.append(int((t.logs[i, d, before] > t.logs[i, d, before, k]).sum()) + 1)
        before = k
    return out


def limits(texts):
    chain = {n: usable(lambda i, _: rr.right_in_path(rr.chain(t.x["scores"][i]), t.real[i]), t.starts) for n, t in texts.items()}
    trees = {n: [t.tree(i, 63) for i in range(t.starts)] for n, t in texts.items()}
    rank = {n: [ranks(t, i) for i in range(t.starts)] for n, t in texts.items()}
    head("Usable tokens per round, and the gain over 7 guesses in a row (medians)")
    show("7 in a row", chain, chain)
    for many in (7, 11, 13, 15, 17, 19, 23, 31, 63):
        show(f"by odds, {many} places", {n: usable(lambda i, _: sum(p.right for p in trees[n][i][:many]), t.starts) for n, t in texts.items()}, chain)
    for many in (7, 11, 15, 23, 31, 63):  # a right token of rank 3 needs 3 places, because the better ones come first
        show(f"perfect choice, {many} places", {n: usable(lambda i, _: sum(np.cumsum(rank[n][i]) <= many), t.starts) for n, t in texts.items()}, chain)

    # one shape for all rounds: the paths of ranks that were right most often in the other 19 prompts
    paths = {}
    for n, t in texts.items():
        at = replay(lambda i, _: sum(p.right for p in trees[n][i][:15]), t.starts)
        paths[n] = collections.Counter(tuple(rank[n][i][:d]) for i, _ in at for d in range(1, len(rank[n][i]) + 1))
    for many in (15, 23, 31):
        out = {}
        for n, t in texts.items():
            shape = {p for p, _ in sum((paths[m] for m in texts if m != n), collections.Counter()).most_common(many)}
            out[n] = usable(lambda i, _: next((d for d in range(len(rank[n][i])) if tuple(rank[n][i][:d + 1]) not in shape), len(rank[n][i])), t.starts)
        show(f"one fixed shape, {many} places", out, chain)
    for power in (0.7, 0.8, 1.25):  # below 1: flatter odds
        out = {}
        for n, t in texts.items():
            logs = np.log(rr.softmax(t.x["scores"].astype(float) * power))
            out[n] = usable(lambda i, _: sum(p.right for p in tree(logs[i].tolist(), t.order[i].tolist(), t.real[i], 15)), t.starts)
        show(f"odds to the power of {power}, 15 places", out, chain)

    print("\n| places | ends per round, prose / code and reasoning | repeated state updates | chance of the last place, median |\n|---|---|---|---|")
    for many in (7, 11, 15, 23, 31):
        cells = []
        for names in list(groups(texts).values())[:2]:
            ends, again, last = [], [], []
            for n in names:
                for i, _ in replay(lambda i, _: sum(p.right for p in trees[n][i][:many]), texts[n].starts):
                    kept, seen = trees[n][i][:many], set()
                    parents = {p.parent for p in kept}
                    ends.append(sum(k not in parents for k in range(len(kept))))
                    again.append(0)
                    for p in kept:  # a further branch repeats the first token of the pass and the guesses before it
                        again[-1] += p.depth if p.parent in seen else 0
                        seen.add(p.parent)
                    last.append(kept[-1].chance)
            cells.append((statistics.mean(ends), statistics.mean(again), 100 * statistics.median(last)))
        (a, b, c), (d, e, f) = cells
        print(f"| {many} | {a:.1f} / {d:.1f} | {b:.0f} / {e:.0f} | {c:.1f}% / {f:.1f}% |")


def missing(texts):
    print("\nHow often the right token is DFlux's first choice, and how often it is no candidate at all\n")
    print("| place | earlier right tokens | prose: cases, first choice, no candidate | code and reasoning |\n|---|---|---|---|")
    found = collections.defaultdict(list)
    for kind, names in list(groups(texts).items())[:2]:
        for n in names:
            t = texts[n]
            for i, _ in replay(lambda i, _: sum(p.right for p in t.tree(i, 15)), t.starts):
                rank = ranks(t, i)
                for d in range(min(len(rank) + 1, G)):
                    found[kind, d + 1, max(rank[:d], default=1) > 1].append(rank[d] if d < len(rank) else 0)
    for detour in (False, True):
        for d in range(1, G + 1):
            cells = [found[kind, d, detour] for kind in ("prose", "code and reasoning")]
            if all(cells):
                print(f"| {d} | {'at least one second choice or later' if detour else 'first choices only'} | "
                      + " | ".join(f"{len(c)}, {sum(r == 1 for r in c) / len(c):.0%}, {sum(r == 0 for r in c) / len(c):.0%}" for c in cells) + " |")


# ---------------------------------------------------------------- shapes by price

def outline(tree, keep=None):
    """(places, usable tokens, ends) of a part of a tree"""
    keep = set(range(len(tree)) if keep is None else keep)
    parents = {tree[k].parent for k in keep}
    return len(keep), 1 + sum(tree[k].right for k in keep), sum(k not in parents for k in keep)


def with_main_line(tree, many, only_single=False):
    """The whole main line, and the likeliest other places. only_single: of these, just the ones that stand directly beside the main line."""
    main = [k for k, p in enumerate(tree) if p.main]
    others = [k for k, p in enumerate(tree) if not p.main and (not only_single or p.parent == -1 or tree[p.parent].main)]
    return outline(tree, main + others[:many - G])


def by_chance(least, top):
    return lambda tree: outline(tree[:max(G, sum(p.chance >= least for p in tree[:top]))])


def one_of(sizes, least):
    """The size with the best balance, if every place above 7 has to bring at least this chance on average."""
    def pick(tree):
        worth = {many: sum(p.chance - least for p in tree[G:many]) for many in sizes}
        return outline(tree[:max(sizes, key=lambda many: (worth[many], -many))])
    return pick


def shapes(texts):
    ways = {f"by odds, {many} places": ({}, lambda t, many=many: outline(t[:many])) for many in SIZES}
    ways |= {f"by odds, 15 places, but 7 if places 8 to 15 have less than {800 * x:.0f}% together": ({}, one_of((7, 15), x)) for x in (0.03, 0.04, 0.05)}
    ways |= {f"by odds, 7, 15 or 23 places, by a chance of {100 * x:.0f}%": ({}, one_of((7, 15, 23), x)) for x in (0.03, 0.04)}
    ways |= {f"by odds, 7 to {top} places, each with a chance of at least {100 * x:.0f}%": ({}, by_chance(x, top)) for top in (15, 23) for x in (0.03, 0.05)}
    ways |= {f"main line always whole, {many} places": ({}, lambda t, many=many: with_main_line(t, many)) for many in (11, 15, 19)}
    ways |= {f"main line and single second choices, {many} places": ({}, lambda t, many=many: with_main_line(t, many, True)) for many in (11, 15)}
    ways |= {f"at most one detour per path, {many} places": ({"detours": 1}, lambda t, many=many: outline(t[:many])) for many in (11, 15, 19)}
    ways |= {f"at most {ends} ends, 15 places": ({"ends": ends}, lambda t: outline(t[:15])) for ends in (2, 3, 4)}
    trees, runs = {}, {}
    for label, (limits_, pick) in {"7 in a row": ({}, None), **ways}.items():
        key = str(limits_)
        if key not in trees:
            trees[key] = {n: [t.tree(i, 31 if limits_ else 60, **limits_) for i in range(t.starts)] for n, t in texts.items()}
        runs[label] = {}
        for n, t in texts.items():
            table = [pick(x) for x in trees[key][n]] if pick else [
                (G, 1 + rr.right_in_path(rr.chain(t.x["scores"][i]), t.real[i]), 1) for i in range(t.starts)]
            runs[label][n] = [[table[i] for i, _ in replay(lambda i, _: table[i][1] - 1, t.starts, seed)] for seed in range(REPLAYS)]

    def speed(replays, round_ms, price):
        """Usable tokens per millisecond. Another number of tokens than in the round before costs extra."""
        ms = sum(round_ms + (BRANCHING if ends > 1 else 0) + price * max(0, many - G) for r in replays for many, _, ends in r)
        ms += REBUILD * sum(a[0] != b[0] for r in replays for a, b in zip(r, r[1:]))
        return sum(x[1] for r in replays for x in r) / ms

    table = {}
    for round_ms in ROUNDS:
        print(f"\nSpeed against 7 guesses in a row, if a round of today takes {round_ms} ms, and each token above 8 takes ... (calculated; {BRANCHING:.0f} ms "
              f"per round with branches and {REBUILD} ms for a change of the size are taken off; median of all 20 prompts over {REPLAYS} replays)\n")
        print("| shape | places | usable tokens | ends | " + " | ".join(f"{p} ms" for p in PRICES) + " | prose at 2.5 | code and reasoning at 2.5 |\n|"
              + "---|" * (6 + len(PRICES)))
        for label, run in runs.items():
            every = [x for replays in run.values() for r in replays for x in r]
            tokens = {n: statistics.mean(x[1] for r in replays for x in r) for n, replays in run.items()}
            gain = {p: {n: 100 * (speed(run[n], round_ms, p) / speed(runs["7 in a row"][n], round_ms, p) - 1) for n in run} for p in PRICES}
            kinds, table[round_ms, label] = groups(texts), gain
            print(f"| {label} | {statistics.mean(x[0] for x in every):.1f} | {middle(tokens, kinds['all']):.2f} | {statistics.mean(x[2] for x in every):.1f} | "
                  + " | ".join(f"{middle(gain[p], kinds['all']):+.1f}%" for p in PRICES)
                  + f" | {middle(gain[2.5], kinds['prose']):+.1f}% | {middle(gain[2.5], kinds['code and reasoning']):+.1f}% |")

    print("\nHow sure is the number of places? 4,000 times 20 of the 20 prompts, drawn with repetition: the middle 90% of the results\n")
    print("| round | price | best number by the median, by the mean | best by the mean in 90% of the draws | gain with 15 places | 15 minus 11 places | "
          "15 minus 19 places | with the way back to 7 places, minus 15 |\n|" + "---|" * 8)
    rnd, back = random.Random(1), next(label for label in ways if "less than 32%" in label)
    draws = [rnd.choices(list(texts), k=len(texts)) for _ in range(4000)]
    for round_ms in ROUNDS:
        for price in PRICES:
            gain = {many: table[round_ms, f"by odds, {many} places"][price] for many in SIZES} | {"back": table[round_ms, back][price]}

            def middle_90(value):
                values = sorted(map(value, draws))
                return values[len(values) // 20], values[-len(values) // 20 - 1]

            def difference(a, b):
                return "{:+.1f} to {:+.1f}".format(*middle_90(lambda draw: middle(gain[a], draw) - (middle(gain[b], draw) if b else 0)))
            best = [max(SIZES, key=lambda many: average(gain[many].values())) for average in (statistics.median, statistics.mean)]
            print(f"| {round_ms} ms | {price} ms | {best[0]}, {best[1]} | " + "{} to {}".format(*middle_90(
                lambda draw: max(SIZES, key=lambda many: sum(gain[many][n] for n in draw)))) + f" | {difference(15, None)} | {difference(15, 11)} | "
                f"{difference(15, 19)} | {difference('back', 15)} |", flush=True)


# ---------------------------------------------------------------- more blocks

def paths_of(t, i, many):
    """The paths of the many likeliest places, as tokens."""
    out = []
    for p in t.tree(i, many):
        out.append((out[p.parent] if p.parent >= 0 else ()) + (int(t.x["ids"][i][p.depth - 1][p.number]),))
    return set(out)


def with_blocks(t, i, most, inside, rnd):
    """A tree in which a new block of 7 starts behind each path in `inside`. Behind a right path it is the recorded offer for that place, as if
    the 9B's states for the guesses were known. Behind a wrong one it is the offer of a random other place, so wrong paths look as sure."""
    def children(state, _):
        block, k, before, up, path, true = state
        if path in inside:
            block, k, before = i + len(path) if true else rnd.randrange(t.starts), 0, 0
        elif k == G:
            return []
        real = t.text[i + 1 + len(path)]
        return [(token, (block, k + 1, c, up * p, path + (token,), true and token == real), up * p)
                for c, (token, p) in enumerate(zip(t.x["ids"][block][k].tolist(), t.odds[block, k, before].tolist()))]
    return grown(children, (i, 0, 0, 1.0, (), True), t.after(i, DEEP), most, DEEP)


def best_of_last(t, i, before, many):
    """The best guesses of the last offer for the next token, now that the tokens in between are known."""
    k = i - before if before is not None else G
    if k >= G:
        return set()
    known = np.flatnonzero(t.x["ids"][before][k - 1] == t.text[i])
    row = t.odds[before, k, known[0]] if len(known) else t.odds[before, k].mean(0)
    return {(int(t.x["ids"][before][k][c]),) for c in np.argsort(-row)[:many]}


def copied(t, i, right, most=8):
    """Behind 7 right guesses: how many tokens would be right if they were copied from behind the last place with the same 4, 3 or 2 tokens?"""
    known = t.x["prompt"].tolist() + t.text[:i + 1 + G]
    if right == G:
        for size in (4, 3, 2):
            for at in range(len(known) - size - 1, -1, -1):
                if known[at:at + size] == known[-size:]:
                    pairs = list(zip(known[at + size:at + size + most], t.text[i + 1 + G:]))
                    return next((k for k, (a, b) in enumerate(pairs) if a != b), len(pairs))
    return 0


def second(texts):
    for many in (15, 23):
        plain = {n: [sum(p.right for p in t.tree(i, many)) for i in range(t.starts)] for n, t in texts.items()}
        base = {n: usable(lambda i, _: plain[n][i], len(t.text) - DEEP) for n, t in texts.items()}
        head(f"Usable tokens per round with {many} places by odds, and the gain from more blocks (ideal cases)", "blocks")
        show("none", base, base)
        for blocks in (1, 4, 8):
            rnd = random.Random(blocks)
            show(f"a second pass of DFlux, blocks behind the {blocks} likeliest places", {n: statistics.mean(
                usable(lambda i, _: with_blocks(t, i, many, paths_of(t, i, blocks), rnd), len(t.text) - DEEP) for _ in range(3)) for n, t in texts.items()}, base)
        for guesses in (1, 4):
            rnd = random.Random(guesses)
            show(f"in the same pass, behind the last offer's best {guesses} for the next token", {n: statistics.mean(
                usable(lambda i, before: with_blocks(t, i, many, best_of_last(t, i, before, guesses), rnd), len(t.text) - DEEP) for _ in range(3))
                for n, t in texts.items()}, base)
        show("up to 8 copied tokens behind 7 right guesses, for free", {n: usable(lambda i, _: plain[n][i] + copied(t, i, plain[n][i]), len(t.text) - DEEP)
                                                                     for n, t in texts.items()}, base)


# ---------------------------------------------------------------- hints, two helpers, longer lines

def without_before(odds, ids, known=()):
    """The odds of the candidates at each place if the guess before is not known. known: the tokens that are there by now."""
    out, now = [], None
    for k in range(G):
        now = odds[k][0] if now is None else now @ odds[k]
        hit = np.flatnonzero(ids[k] == known[k]) if k < len(known) else ()
        if len(hit):
            now = np.eye(WIDTH)[hit[0]]
        out.append(now)
    return out


def hinted(t, r, what):
    """For the real round number r: a dictionary {token: chance} for each of its 7 places, from the round before."""
    x, out = t.x, [collections.Counter() for _ in range(G)]
    start, last, right = int(x["start"][r]), int(x["start"][r - 1]), int(x["right"][r - 1])
    if "offer" in what:
        rows = without_before(t.odds[last - 1], x["ids"][last - 1], t.text[last:start])
        for d in range(G - (start - last)):
            out[d].update(dict(zip(x["ids"][last - 1][d + start - last].tolist(), (rows[d + start - last] / len(what)).tolist())))
    if "predictions" in what:  # the 9B's ten best tokens behind the guesses that it rejected
        for d in range(G - right):
            row, scores = x["top_ids"][r - 1][right + 1 + d], x["top_scores"][r - 1][right + 1 + d]
            if row[0] >= 0:
                out[d].update(dict(zip(row.tolist(), (rr.softmax(scores) / len(what)).tolist())))
    return out


def hints(texts):
    head("What the round before still knows, mixed into DFlux's odds: 15 places, at the starts of the real rounds", "hint and its weight")
    lacking = collections.defaultdict(list)
    for what in (("offer",), ("predictions",), ("offer", "predictions")):
        for weight in (0.0, 0.05, 0.1, 0.2):
            new, base = {}, {}
            for n, t in texts.items():
                rows = []
                for r in range(1, len(t.x["start"])):
                    i = int(t.x["start"][r]) - 1
                    if i >= t.starts or i + 1 - int(t.x["start"][r - 1]) > G:
                        continue
                    hint, free = hinted(t, r, what), without_before(t.odds[i], t.x["ids"][i])
                    number = [{token: k for k, token in enumerate(row)} for row in t.x["ids"][i].tolist()]
                    real = t.after(i)
                    gap = next((d for d in range(G) if real[d] not in number[d]), None)
                    if not weight and gap is not None:
                        lacking[what, rr.kind(n) in rr.PROSE].append(real[gap] in hint[gap])

                    def children(state, d, weight=weight):
                        before, up = state
                        row, w = free[d] if before is None else t.odds[i, d, before], weight if hint[d] else 0.0
                        out = [(token, (k, up * ((1 - w) * row[k] + w * hint[d][token]))) for token, k in number[d].items()]
                        out += [(token, (None, up * w * c)) for token, c in hint[d].items() if token not in number[d]]
                        return [(token, state, state[1]) for token, state in out]
                    rows.append((1 + grown(children, (0, 1.0), real, 15, G), 1 + sum(p.right for p in t.tree(i, 15))))
                new[n], base[n] = (statistics.mean(column) for column in zip(*rows))
            show(f"{' and '.join(what)}, {weight}", new, base)
    print("\nWhere DFlux's candidates lack the first right token, the hint has it in: " + ", ".join(
        f"{' and '.join(what)} {statistics.mean(x):.0%} of {len(x)} cases ({'prose' if prose else 'code and reasoning'})" for (what, prose), x in lacking.items()))


def helpers(texts):
    """DFlash's logs hold its three best candidates for each place, with their odds."""
    for file, depth in (("e015", 7), ("e032", 11)):
        with gzip.open(LOGS / f"{file}.rounds.json.gz", "rt", encoding="utf-8") as f:
            logs = {a["prompt"]: a for a in json.load(f)}
        head(f"DFlux and DFlash with {depth} guesses in one tree of 15 places, at the starts of DFlash's rounds", "weight of DFlux")
        for weight in (1.0, 0.7, 0.5, 0.0):
            new, base = {}, {}
            for n, t in texts.items():
                rows = []
                for r in logs[n]["rounds"] if n in logs else ():
                    i, tokens = r["at"] - 1, logs[n]["tokens"]
                    if not 0 <= i < t.starts or len(r["candidates"]) < depth or t.text[:i + 1 + depth] != tokens[:i + 1 + depth] or len(tokens) < i + 1 + depth:
                        continue  # from its first other token on, the logged text is another one

                    def children(state, d, weight=weight):
                        before, flux, flash = state
                        out = {}
                        if d < G and flux:
                            for k, token in enumerate(t.x["ids"][i][d].tolist()):
                                out[token] = k, flux * t.odds[i, d, before, k], 0.0
                        for token, c in r["candidates"][d] if flash else ():
                            k, a, _ = out.get(token, (0, 0.0, 0.0))
                            out[token] = k, a, flash * c
                        return [(token, s, weight * s[1] + (1 - weight) * s[2]) for token, s in out.items()]
                    rows.append((1 + grown(children, (0, 1.0, 1.0), t.after(i, depth), 15, depth), 1 + sum(p.right for p in t.tree(i, 15))))
                if len(rows) >= 3:
                    new[n], base[n] = (statistics.mean(column) for column in zip(*rows))
            show(f"{weight}", new, base)


def longer(texts):
    """Places 8 and more come from the last places of an offer that was made so many tokens later."""
    for many in (15, 19):
        base = {n: usable(lambda i, _: sum(p.right for p in t.tree(i, many)), len(t.text) - G - 4) for n, t in texts.items()}
        head(f"DFlux with more than 7 guesses, if the new ones were as good as its last ones, {many} places", "guesses in a row")
        show("7", base, base)
        for more in (1, 2, 4):
            new = {}
            for n, t in texts.items():
                def right(i, _):
                    later, k0 = i + more, G - more
                    ids = [*t.x["ids"][i].tolist(), *t.x["ids"][later][k0:].tolist()]
                    odds = [*t.odds[i], *t.odds[later][k0:]]
                    number = {token: k for k, token in enumerate(t.x["ids"][later][k0 - 1].tolist())}
                    free = without_before(t.odds[later], t.x["ids"][later])[k0]
                    odds[G] = np.array([odds[G][number[token]] if token in number else free for token in ids[G - 1]])

                    def children(state, d):
                        before, up = state
                        return [(token, (k, up * p), up * p) for k, (token, p) in enumerate(zip(ids[d], odds[d][before].tolist()))]
                    return grown(children, (0, 1.0), t.after(i, G + more), many, G + more)
                new[n] = usable(right, len(t.text) - G - 4)
            show(f"{G + more}", new, base)


# ---------------------------------------------------------------- self-test

def check(texts):
    rnd = np.random.default_rng(1)
    for _ in range(300):  # made-up offers: the same trees as in record_rounds.py, which are built in another way
        scores = rnd.normal(size=(G, WIDTH, WIDTH)) * 3
        scores[0] = scores[0, 0]
        odds, real = rr.softmax(scores), rnd.integers(-1, 4, G).tolist()
        real = [int(np.argsort(-odds[d, real[d - 1] if d else 0])[k]) if k >= 0 else -1 for d, k in enumerate(real)]
        logs = np.log(odds)
        mine = tree(logs.tolist(), np.argsort(-logs, -1).tolist(), real, 31)
        for many in (7, 15, 31):
            assert sum(p.right for p in mine[:many]) == rr.right_in_branches(rr.branches(odds, many), real), "tree by odds"
        line = [p for p in tree(logs.tolist(), np.argsort(-logs, -1).tolist(), real, 7, detours=0)]
        assert [p.number for p in line] == rr.chain(scores) and all(p.main for p in line), "main line"
        assert outline(tree(logs.tolist(), np.argsort(-logs, -1).tolist(), real, 15, ends=2))[2] <= 2, "ends"

        def children(state, d):
            return [(k, (k, state[1] * p), state[1] * p) for k, p in enumerate(odds[d, state[0]].tolist())]
        assert grown(children, (0, 1.0), real, 15, G) == sum(p.right for p in mine[:15]), "the same tree by tokens"
    assert replay(lambda i, before: [2, 0, 0, 5, 1][i], 5) == [(0, 3), (3, 6)], "replay"
    small = [Place(.6, 1, -1, True, True, 0), Place(.3, 1, -1, False, False, 1), Place(.3, 2, 0, True, True, 0), Place(.1, 2, 1, False, False, 0)]
    assert outline(small) == (4, 3, 2) and outline(small, [0, 1]) == (2, 2, 2) and with_main_line(small, G, True) == (2, 3, 1), "outline"
    t = texts["factual"]
    for i in range(0, 200, 7):
        assert with_blocks(t, i, 15, set(), random) == sum(p.right for p in t.tree(i, 15)), "no further blocks: the plain tree"
        assert len(paths_of(t, i, 8)) == 8, "paths"
    print("all checks passed")


PARTS = {f.__name__: f for f in (limits, missing, shapes, second, hints, helpers, longer)}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    wanted = sys.argv[1:]
    if not wanted or any(w not in (*PARTS, "check", "all") for w in wanted):
        raise SystemExit(__doc__)
    names = [f"{kind}{number}" for number in ("", "-2", "-3", "-4") for kind in rr.TYPES]
    texts = {}
    for n in names:
        with np.load(DATA / f"{n}.npz") as f:
            texts[n] = Text(n, dict(f))
    for part in ("check",) if "check" in wanted else PARTS if "all" in wanted else wanted:
        (check if part == "check" else PARTS[part])(texts)


if __name__ == "__main__":
    main()
