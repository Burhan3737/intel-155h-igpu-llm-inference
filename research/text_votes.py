r"""Counts what the text itself is worth as votes on DFlux's candidates (idea N22, test E106). It starts no engine and times nothing.
It needs the recording for E049. The idea and its limit: research\new-angles-fewer-bytes.md, idea 2.

    python -B research\text_votes.py

Before each block, the program knows which token followed which in the prompt and the answer so far. For every guess, DFlux's odds p for its
16 candidates become (1 - w) * p + w * q. q is the share of each candidate among the tokens that followed the last two tokens before, or
the last one if those two never stood there. w grows with the number of cases n: weight * n / (n + 1). The two weights are set on the own
five prompts and judged on the other 15. Every round starts where the one before ended, as in record_rounds.py.
"""
import collections
import itertools
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_rounds as rr  # noqa: E402

import numpy as np  # noqa: E402

OWN = ("code", "factual", "summary", "creative", "reasoning")


class Text:
    def __init__(self, x):
        self.prompt, self.text = x["prompt"].tolist(), x["answer"].tolist()
        self.ids, self.odds = x["ids"].tolist(), rr.softmax(x["scores"])

    def usable(self, one, two):
        """Usable tokens per round. one, two: the weights of the votes after one equal token and after two."""
        after = collections.defaultdict(collections.Counter)
        seen = []

        def learn(token):
            if seen:
                after[seen[-1]][token] += 1
            if len(seen) > 1:
                after[seen[-2], seen[-1]][token] += 1
            seen.append(token)

        for t in self.prompt:
            learn(t)
        learn(self.text[0])
        at, rounds = 1, 0
        while at + rr.GUESSES <= len(self.text):
            picks, before = [], 0
            for ids, table in zip(self.ids[at - 1], self.odds[at - 1]):
                row = table[before]
                last = (seen + picks)[-2:]
                for key, weight in ((tuple(last), two), (last[-1], one)):
                    votes = after.get(key)
                    if votes and weight:
                        n = sum(votes.values())
                        w = weight * n / (n + 1)
                        row = (1 - w) * row + w * np.array([votes[t] / n for t in ids])
                        break
                before = int(row.argmax())
                picks.append(ids[before])
            right = next((k for k, (a, b) in enumerate(zip(picks, self.text[at:at + rr.GUESSES])) if a != b), rr.GUESSES)
            for t in self.text[at:at + right + 1]:
                learn(t)
            at, rounds = at + right + 1, rounds + 1
        return (at - 1) / rounds


def main():
    rec = rr.Recording(rr.OUT)
    texts = {n: Text(rec.get(n)) for n in rec.data["answers"] if rec.has(n)}
    now = {n: t.usable(0, 0) for n, t in texts.items()}
    pairs = list(itertools.product((0, 0.05, 0.1, 0.2, 0.35), (0, 0.1, 0.2, 0.35, 0.5)))
    best = max(pairs, key=lambda w: statistics.mean(texts[n].usable(*w) / now[n] for n in OWN))
    new = {n: t.usable(*best) for n, t in texts.items()}
    gain = {n: 100 * (new[n] / now[n] - 1) for n in texts}
    rest = [n for n in texts if n not in OWN]
    print(f"weights after one and two equal tokens: {best}")
    print(f"usable tokens, median of all: {statistics.median(now.values()):.2f} now, {statistics.median(new.values()):.2f} with votes")
    print(f"gain at the median: the 15 prompts that did not set the weights {statistics.median(gain[n] for n in rest):+.1f}%, own five {statistics.median(gain[n] for n in OWN):+.1f}%")
    for t in rr.TYPES:
        print(f"  {t}: " + ", ".join(f"{gain[n]:+.1f}%" for n in texts if rr.kind(n) == t))


if __name__ == "__main__":
    main()
