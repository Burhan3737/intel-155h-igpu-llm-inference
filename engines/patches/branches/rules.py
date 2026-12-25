r"""The rules for a pass with branches (idea N25), written down once in plain Python. The patches 0009 to 0012 follow the same rules in C++ and
in the GPU programs, and test_branches.py checks both.

    python -I -B engines\patches\branches\rules.py      checks the rules with made-up numbers. Seconds, no engine

Words
- Pass: one run through the 9B. Its first token, row 0, is the last token that was written. The other rows are guesses.
- Tree: every guess names its parent, the row that it follows. A plain chain is a tree in which every row follows the one before.
- Path of a row: row 0, then guess after guess up to this row. These rows are its ancestors.
- Short mix: a layer that mixes every token with the three tokens before it.
- Running state: a layer that carries a summary along and changes it with every token, like a reducer.
- To accept a row: the text goes on after it. Its path stays, all other guesses are forgotten.

What has to be true: every row of a tree gets the same result as in a plain chain that holds only its path.
"""
import heapq
import sys

import numpy as np

sys.dont_write_bytecode = True

LOOK = 4                                         # the short mix sees the token itself and three before it
BACK, SAVE, WRITE = 1 << 16, 1 << 17, 1 << 18    # what a step of the running state does beside the update, see steps()


# ---------------------------------------------------------------- which guesses, and in which order

def choose(odds, places):
    """The most likely paths through the helper's candidates. odds[place][candidate before][candidate]: the first place has no candidate
    before it and uses row 0. Returns the paths, for example (0, 1): first the best candidate, then the second best after it. A path is always
    more likely than its continuations, so a parent is found before its children. The same choice as branches() in research\\record_rounds.py."""
    found, queue = [], [(-p, (k,)) for k, p in enumerate(odds[0][0])]
    heapq.heapify(queue)
    while queue and len(found) < places:
        p, path = heapq.heappop(queue)
        found.append(path)
        if len(path) < len(odds):
            for k, q in enumerate(odds[len(path)][path[-1]]):
                heapq.heappush(queue, (p * q, path + (k,)))
    return found


def in_order(found):
    """The rows of the pass for paths in the order of choose(): depth first, the likeliest continuation first, so that most rows directly
    follow their parent. Returns the paths in this order and the parent of every row, with row 0 for the last written token."""
    after = {}
    for path in found:  # likeliest first, so the lists are in the right order, too
        after.setdefault(path[:-1], []).append(path)
    order, parents, waiting = [()], [-1], [(path, 0) for path in reversed(after.get((), []))]
    while waiting:
        path, parent = waiting.pop()
        order.append(path)
        parents.append(parent)
        waiting += [(p, len(order) - 1) for p in reversed(after.get(path, []))]
    return order[1:], parents


def follow(tokens, parents, best):
    """The way of the 9B through the tree. best[row]: the token that it writes after this row. Returns the accepted rows, row 0 first."""
    rows = [0]
    while True:
        after = [i for i, p in enumerate(parents) if p == rows[-1] and tokens[i] == best[rows[-1]]]
        if not after:
            return rows
        rows.append(after[0])


# ---------------------------------------------------------------- the lists that the layers need

def path(parents, row):
    """The rows from row 0 to this one."""
    rows = [row]
    while parents[rows[-1]] >= 0:
        rows.append(parents[rows[-1]])
    return rows[::-1]


def depths(parents):
    """Attention: a row stands at the place in the text of row 0, plus its depth."""
    return [len(path(parents, i)) - 1 for i in range(len(parents))]


def visible(parents):
    """Attention: a row sees the text before the pass, and of the pass only its own path."""
    return [set(path(parents, i)) for i in range(len(parents))]


def columns(parents, look=LOOK):
    """Short mix: where a row finds its three predecessors and itself. Numbers below look - 1 are the last tokens before the pass, the
    others are row + look - 1."""
    before = list(range(look - 1))
    return [(before + [r + look - 1 for r in path(parents, i)])[-look:] for i in range(len(parents))]


def window(accepted, look=LOOK):
    """Short mix, in the pass after: which columns of [three tokens before the last pass | rows of the last pass] come right before it."""
    return (list(range(look - 1)) + [r + look - 1 for r in accepted])[1 - look:]


def steps(parents):
    """Running state: the list of updates. A step is a row number plus what else it does.
        BACK   first take the saved copy of the state, the one after row 0
        SAVE   keep a copy of the state after this update
        WRITE  write the result of this row. Without it, the step only repeats an ancestor
    A row that directly follows its parent needs one step. Any other row goes back to the saved copy and repeats its ancestors first."""
    out, last = [WRITE | SAVE], 0
    for row in range(1, len(parents)):
        again = [] if parents[row] == last else path(parents, row)[1:-1]
        flags = BACK if parents[row] != last else 0
        for r in again:
            out.append(r | flags)
            flags = 0
        out.append(row | WRITE | flags)
        last = row
    return out


# ---------------------------------------------------------------- a small model that reads passes with these lists, like the engine

class Small:
    """Three layers on top of each other: short mix, running state, attention. All numbers are made up. A pass keeps its inputs, and the
    next pass first repeats the accepted ones, as llama.cpp does. wrong: breaks one rule on purpose."""

    def __init__(self, seed=0, channels=6, heads=2, size=4, wrong=None):
        r = np.random.default_rng(seed)
        self.words = r.normal(size=(50, channels))
        self.kernel = r.normal(size=(channels, LOOK))
        self.heads, self.size, self.wrong = heads, size, wrong
        self.turn = {k: r.normal(size=(channels, heads, size)) for k in "qkv"}
        self.turn |= {k: r.normal(size=(channels, heads)) for k in "gb"}
        self.look_q, self.look_k = r.normal(size=(2, heads * size, 5))
        self.look_v = r.normal(size=(heads * size, 3))
        self.clear()

    def clear(self):
        self.before = np.zeros((LOOK - 1, self.words.shape[1]))          # the three tokens before the last pass
        self.state = np.zeros((self.heads, self.size, self.size))        # the running state before the last pass
        self.kept, self.accepted, self.next, self.pending = None, [], 0, None
        self.cells = []                                                  # attention: (place in the text, key, value)

    def turned(self, mixed):
        """q, k, v, gate and strength of the update for each row, from the output of the short mix."""
        out = {name: np.tensordot(mixed, t, 1) for name, t in self.turn.items()}
        for name in "qk":  # length 1, as in the 9B. Without that, the state grows without end
            out[name] = out[name] / np.linalg.norm(out[name], axis=-1, keepdims=True)
        return out | {"g": -np.exp(out["g"]), "b": 1 / (1 + np.exp(-out["b"]))}

    @staticmethod
    def update(state, x, row):
        """One token changes the state. The same formula as in gated_delta_net.comp."""
        gate = np.exp(x["g"][row])[:, None, None]
        known = np.einsum("hkv,hk->hv", gate * state, x["k"][row])
        change = (x["v"][row] - known) * x["b"][row][:, None]
        return gate * state + x["k"][row][:, :, None] * change[:, None, :]

    def read(self, tokens, parents=None, keep=True):
        """One pass. Returns the results of all rows after each of the three layers."""
        n, broken = len(tokens), self.wrong
        chain = [i - 1 for i in range(n)]
        parents = chain if parents is None else parents
        x = self.words[tokens]

        # short mix
        if self.kept is None:
            before = self.before
        else:
            last = list(range(len(self.accepted))) if broken == "window" else self.accepted
            before = np.concatenate([self.before, self.kept["x"]])[window(last)]
        around = columns(chain if broken == "columns" else parents)
        mixed = np.einsum("nlc,cl->nc", np.concatenate([before, x])[np.array(around)], self.kernel)
        mixed = mixed / (1 + np.exp(-mixed))

        # running state: first repeat what was accepted of the last pass, then go through the list
        state = self.state
        for i, row in enumerate(self.accepted):
            state = self.update(state, self.kept, i if broken == "replay" else row)
        now, committed, saved = self.turned(mixed), state, None
        summed = np.full((n, self.heads, self.size), np.nan)
        for step in steps(parents):
            row = step & 0xffff
            if broken == "again" and not step & WRITE:
                continue
            if step & BACK and broken != "back":
                state = saved
            state = self.update(state, now, row)
            if step & SAVE:
                saved = state
            if step & WRITE:
                summed[row] = np.einsum("hkv,hk->hv", state, now["q"][row]) / np.sqrt(self.size)
        summed = summed.reshape(n, -1)

        # attention
        first, seen = self.next, visible(chain if broken == "mask" else parents)
        places = range(n) if broken == "places" else depths(parents)
        places = [first + d for d in places]
        cells = self.cells + [(p, key, value) for p, key, value in zip(places, summed @ self.look_k, summed @ self.look_v)]
        looked = np.empty((n, 3))
        for i in range(n):
            mine = cells[:len(self.cells)] + [cells[len(self.cells) + j] for j in sorted(seen[i])]
            scores = np.array([key @ (summed[i] @ self.look_q) - 0.3 * (places[i] - p) for p, key, _ in mine])
            share = np.exp(scores - scores.max())
            looked[i] = share @ np.array([value for *_, value in mine]) / share.sum()

        if keep:
            self.before, self.state, self.kept = before, committed, {"x": x, **now}
            self.pending = parents, cells[len(self.cells):]
        else:  # a long pass is not kept and cannot be undone
            self.before, self.state, self.kept, self.accepted = np.concatenate([before, x])[1 - LOOK:], state, None, []
            self.cells, self.next = cells, first + n
        return mixed, summed, looked

    def accept(self, row):
        parents, cells = self.pending
        self.accepted = path(parents, row)
        self.cells = self.cells + [cells[r] for r in self.accepted]
        self.next += len(self.accepted)
        self.pending = None


def plain(model, tokens, last):
    """The same three layers for a text without any passes, branches or lists. Written on its own, as the measure for Small.read(). Returns the
    results of the last rows."""
    x = np.array([model.words[t] for t in tokens])
    padded = np.concatenate([np.zeros((LOOK - 1, x.shape[1])), x])
    mixed = sum(padded[i:i + len(x)] * model.kernel[:, i] for i in range(LOOK))  # column 3 of the kernel belongs to the token itself
    mixed = mixed / (1 + np.exp(-mixed))
    summed, now = np.empty((len(x), model.heads, model.size)), model.turned(mixed)
    for h in range(model.heads):
        state = np.zeros((model.size, model.size))
        for i, (q, k, v, g, b) in enumerate(zip(*(now[name][:, h] for name in "qkvgb"))):
            old = np.exp(g) * state
            state = old + np.outer(k, (v - k @ old) * b)
            summed[i, h] = q @ state / np.sqrt(model.size)
    summed = summed.reshape(len(x), -1)
    looked = []
    for i in range(len(x) - last, len(x)):
        scores = (summed[:i + 1] @ model.look_k) @ (summed[i] @ model.look_q) - 0.3 * (i - np.arange(i + 1))
        share = np.exp(scores - scores.max())
        looked.append(share @ (summed[:i + 1] @ model.look_v) / share.sum())
    return mixed[-last:], summed[-last:], np.array(looked)


# ---------------------------------------------------------------- the checks

def some_tree(r, n, kind):
    """Parents for a pass of n tokens."""
    if kind == "chain":
        return [i - 1 for i in range(n)]
    if kind == "star":  # all guesses for the same place
        return [-1] + [0] * (n - 1)
    if kind == "comb":  # a chain in which every row has a second guess beside it
        return [-1] + [max(0, i - 1 - (i % 2 == 0)) for i in range(1, n)]
    if kind == "wide":  # any earlier row can be the parent, in any order
        return [-1] + [int(r.integers(i)) for i in range(1, n)]
    odds = r.dirichlet(np.full(16, 0.3), size=(7, 16))
    return in_order(choose(odds, n - 1))[1]


def furthest(model, text, tokens, parents, got):
    """The largest difference between the rows of a pass and a plain text that ends with their path. The rows that nothing follows are enough
    for the plain texts, because each of these also holds the results of all its ancestors."""
    worst, ends = 0.0, set(range(len(tokens))) - set(parents)
    for end in ends:
        rows = path(parents, end)
        for layer, want in zip(got, plain(model, text + [tokens[r] for r in rows], len(rows))):
            worst = max(worst, float(np.abs(layer[rows] - want).max()))
    return worst


def story(seed, wrong=None):
    """A text of several passes: a long one, then trees and single tokens, each with a random row accepted. Returns the largest difference."""
    r, worst, text = np.random.default_rng(seed), 0.0, []
    model = Small(seed, wrong=wrong)
    tokens = r.integers(50, size=int(r.integers(1, 9))).tolist()
    model.read(tokens, keep=False)
    text += tokens
    for kind in r.permutation(["chain", "star", "comb", "wide", "odds", "odds", "single", "long"]).tolist():
        n = 1 if kind == "single" else 20 if kind == "long" else int(r.choice([2, 5, 8, 12, 16]))
        kind = "chain" if kind in ("single", "long") else kind
        tokens, parents = r.integers(50, size=n).tolist(), some_tree(r, n, kind)
        keep = 2 <= n <= 16  # as in the engine: single tokens and long passes are not kept
        worst = max(worst, furthest(model, text, tokens, parents, model.read(tokens, parents, keep)))
        row = int(r.integers(n)) if keep else n - 1
        if keep:
            model.accept(row)
        text += [tokens[i] for i in path(parents, row)]
    return worst


WRONG = {"columns": "the short mix takes the three rows before, not the three ancestors",
         "window": "after a tree, the short mix goes on as if the first rows had been accepted",
         "back": "the running state does not go back at a new branch",
         "again": "the running state goes back, but does not repeat the ancestors",
         "replay": "after a tree, the first rows are repeated, not the accepted ones",
         "mask": "attention sees all rows before, not only the path",
         "places": "attention counts rows, not the depth"}


def check():
    r = np.random.default_rng(1)
    for _ in range(200):
        odds = r.dirichlet(np.full(16, 0.3), size=(7, 16))
        for places in (7, 11, 15):
            found = choose(odds, places)
            order, parents = in_order(found)
            assert sorted(order) == sorted(found) and len(order) == places and len(parents) == places + 1
            assert all(p < i for i, p in enumerate(parents)) and parents[0] == -1
            assert all((order[p - 1] if p else ()) == order[i][:-1] for i, p in enumerate(parents[1:]))
            assert max(depths(parents)) <= 7 and len(steps(parents)) <= len(parents) ** 2
            chances = [float(np.prod([odds[d][p[d - 1] if d else 0][k] for d, k in enumerate(p)])) for p in found]
            assert all(a >= b * (1 - 1e-12) for a, b in zip(chances, chances[1:]))
    assert steps([-1, 0, 1]) == [WRITE | SAVE, 1 | WRITE, 2 | WRITE]  # a chain needs one step for each row
    assert steps([-1, 0, 1, 1, 0]) == [WRITE | SAVE, 1 | WRITE, 2 | WRITE, 1 | BACK, 3 | WRITE, 4 | WRITE | BACK]
    assert columns([-1, 0, 1, 1, 0]) == [[0, 1, 2, 3], [1, 2, 3, 4], [2, 3, 4, 5], [2, 3, 4, 6], [1, 2, 3, 7]]
    assert window([0]) == [1, 2, 3] and window([0, 1, 4]) == [3, 4, 7] and window([]) == [0, 1, 2]
    assert follow([9, 5, 6, 7], [-1, 0, 1, 0], [7, 0, 0, 1]) == [0, 3] and follow([9, 5], [-1, 0], [4, 0]) == [0]

    worst = max(story(seed) for seed in range(20))
    print(f"The rules: in 20 made-up texts with 8 passes each, the results of trees and plain texts differ by at most {worst:.1e}.")
    assert worst < 1e-9
    for name, meaning in WRONG.items():
        noticed = sum(story(seed, name) > 1e-6 for seed in range(8))
        print(f"Broken on purpose: {meaning}: noticed in {noticed} of 8 texts.")
        assert noticed >= 6
    print("All checks passed.")


if __name__ == "__main__":
    check()
