r"""Does the step "guesses" of word_table_more.py find mistakes of the engine? No engine, no graphics unit.

    python -I -B research\word_table_more_check.py             about 2.5 minutes, 2 GB of RAM, two threads. It writes nothing

Final states of the 9B from E046 stand in for those of the helper. Patch 0007 is calculated from them with the engine's rounding and a
little more noise, once as it should be and then with one planted mistake at a time. The check has to pass the first and find the others. It
needs results\word-table\e046-states.npy, which is not in the repository.
"""
import os
import sys
from pathlib import Path

os.environ["OPENBLAS_NUM_THREADS"] = "2"
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_more as m  # noqa: E402

import numpy as np  # noqa: E402

N, PLACES, CHUNK = 512, 300, 16384  # exact scores per guess, places with 7 guesses each, and the rows that the patch copies at once
GUESSES, TOP = m.r.GUESSES, m.r.TOP
NOISE = 1e-6                         # of the state's length: the engine adds up in another order than numpy


def engine(rough, final, exact_scores, copy, size=N, slip=None, turn=None):
    """The candidates as patch 0007 finds them. exact_scores: of all the helper's tokens. copy: the helper's rows of the small copy. size: of
    the list. slip: a mistake for one state, turn: which state's list each state gets."""
    states, dice = final.reshape(-1, final.shape[-1]), np.random.default_rng(1)
    out = np.empty((len(states), TOP), np.int64)
    for s in m.old.parts(len(states)):
        short = states[s] @ rough.turn
        short += NOISE * np.linalg.norm(short, axis=1, keepdims=True) * dice.standard_normal(short.shape, np.float32)
        scores = m.eight_bits(short.astype(np.float32)) @ copy.T
        lists = [np.argpartition(-x, size)[:size] for x in scores]
        for j in range(len(scores)):
            i = s.start + j
            rows = lists[turn(j, len(lists)) if turn else j]
            exact = exact_scores[i, rows]
            if slip and slip[0] == i:
                rows, exact = slip[1](rows, exact, scores[j])
            out[i] = rough.tokens[rows[np.argsort(-exact)[:TOP]]]
    return out.reshape(*final.shape[:2], TOP)


def main():
    rough = m.Rough()
    saved = np.load(m.old.OUT / "e046-states.npy", mmap_mode="r")
    final = np.array(saved[:6 * PLACES * GUESSES:6]).reshape(PLACES, GUESSES, -1)
    flat = final.reshape(PLACES * GUESSES, -1)
    exact_scores = np.concatenate([flat @ m.new.unpack(rough.table[s]).T for s in m.old.parts(len(rough.table), 8192)], 1)
    ids = rough.tokens[np.stack([np.argpartition(-x, TOP)[:TOP] for x in exact_scores])].reshape(PLACES, GUESSES, TOP)
    known = {rounded: rough.places(final, ids, rounded) for rounded in (False, True)}
    rough.places = lambda states, tokens, rounded=False: known[rounded]  # the same for all mistakes, and slow to calculate
    good, places = engine(rough, final, exact_scores, rough.copy), known[True]
    spot = 1234  # the state that gets a mistake of its own

    def replaced(low, high, other):
        """One candidate whose rough score has a place from low to high is changed by hand: lost, or there although it is too far back."""
        changed = good.copy()
        for i, k, c in np.argwhere((places >= low) & (places < high)):
            mine, worst = changed[i, k], np.argmin(rough.exact(final[i, k], changed[i, k]))
            lost, least = rough.exact(final[i, k], np.r_[ids[i, k, c], mine[worst]])
            if other == "lost" and ids[i, k, c] in mine and lost - least > 2:  # an unimportant token takes its place
                mine[mine == ids[i, k, c]] = np.setdiff1d(rough.tokens[:99], mine)[0]
                return changed
            if other == "there" and ids[i, k, c] not in mine:
                mine[worst] = ids[i, k, c]
                return changed
        raise SystemExit(f"no candidate for this mistake between {low} and {high}")

    def edited(change):
        changed = good.copy()
        change(changed[5, 2])
        return changed

    def twice(x):
        x[3] = x[4]

    def stranger(x):
        x[3] = np.setdiff1d(np.arange(m.old.VOCAB), rough.tokens)[0]

    order = np.argsort(rough.tokens)  # the patch copies the rows in the order of all tokens
    whole = m.new.unpack(m.new.Side(m.e.SIDE).copy[0][:4 * CHUNK])  # the first four chunks

    def chunk(first, last):
        """Tokens first to last get the row of the token after them, as if a chunk had been copied from the wrong place."""
        copy, rows = rough.copy.copy(), order[(rough.tokens[order] >= first) & (rough.tokens[order] < last)]
        copy[rows] = whole[rough.tokens[rows] + 1]
        return copy

    def ways():
        yield "nothing wrong", False, good
        yield "a candidate is lost, first places", True, replaced(0, 20, "lost")
        yield "a candidate is lost, places 400-460 of 512", True, replaced(400, 460, "lost")
        yield "a candidate is there, places 565-650", True, replaced(565, 650, "there")
        yield "the list is 12 tokens too short", True, engine(rough, final, exact_scores, rough.copy, N - 12)
        yield "the list is 12 tokens too long", True, engine(rough, final, exact_scores, rough.copy, N + 12)
        yield "wrong index: one guess gets the tokens one row further", True, engine(
            rough, final, exact_scores, rough.copy, slip=(spot, lambda rows, exact, _: ((rows + 1) % len(rough.tokens), exact)))
        yield "wrong index: guesses get the list of their neighbour", True, engine(
            rough, final, exact_scores, rough.copy, turn=lambda j, n: (j + 1) % n)
        yield "wrong order: one guess takes the 16 best rough scores", True, engine(
            rough, final, exact_scores, rough.copy, slip=(spot, lambda rows, exact, scores: (rows, scores[rows])))
        yield "wrong order: exact scores one place further", True, engine(
            rough, final, exact_scores, rough.copy, slip=(spot, lambda rows, exact, _: (rows, np.roll(exact, 1))))
        yield "a chunk is copied one row too early", True, engine(rough, final, exact_scores, chunk(CHUNK, 2 * CHUNK))
        yield "only the last 256 rows before the border of a chunk", True, engine(rough, final, exact_scores, chunk(CHUNK - 256, CHUNK))
        yield "only the last row before the border of a chunk", None, engine(rough, final, exact_scores, chunk(CHUNK - 1, CHUNK))
        yield "a token is there twice", True, edited(twice)
        yield "a token that the helper does not know", True, edited(stranger)

    rows, fine = [], True
    for name, wanted, changed in ways():
        found, _, sides, before = m.differences(rough, N, ids, final, changed)
        edge = sides.get("rounded", [0])[0]
        noticed = found["FAULT"] > 0 or edge > m.EDGE * PLACES
        fine &= wanted in (None, noticed)
        rows.append((name, found["FAULT"], edge, before, "yes" if noticed else "no", {None: "either", True: "yes", False: "no"}[wanted]))
        print(f"{name}: done", flush=True)
    m.show(("Mistake", "Faults", f"Wrong side of the list (allowed: {m.EDGE * PLACES:.0f})", "Faults by the old check", "Noticed", "Wanted"), *rows)
    print("\nPASSED" if fine else "\nFAILED")
    raise SystemExit(0 if fine else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
