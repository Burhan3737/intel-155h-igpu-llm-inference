"""Counts what the 9B's late predictions are worth as votes on DFlux's next block (idea N24, test E102). It starts no engine and times nothing.
It needs the recording for E049. How it works, the limit and the prediction: research/new-angles-better-blocks.md, idea 1.

    python -B research\\late_votes.py
"""
import itertools, statistics as st, numpy as np
from pathlib import Path
OWN = ("code", "factual", "summary", "creative", "reasoning")  # the weights are set on these five prompts

def logs(x):  # raw scores -> logarithms of the odds
    x = np.asarray(x, float) - np.max(x, -1, keepdims=True)
    return x - np.log(np.exp(x).sum(-1, keepdims=True))

def usable(x, one, more):  # weights of the 9B's old predictions after one equal token, and after two or more
    text, starts, total = x["answer"].tolist(), x["start"].tolist(), 0
    for i, s in enumerate(starts):
        ids, offer, picks, before = x["ids"][s - 1], logs(x["scores"][s - 1]), [], 0
        for j in range(7):
            row = offer[j][before].copy()
            if i and j:
                m, old = int(x["right"][i - 1]), x["guess"][i - 1].tolist()
                for k in (m + j, m + j + 1, m + j - 1):  # the old guess at the same place of the text, then one beside it
                    if k < 7 and old[k] == picks[-1]:
                        two = j > 1 and k > m and old[k - 1] == picks[-2]
                        late = dict(zip(x["top_ids"][i - 1][k + 1].tolist(), logs(x["top_scores"][i - 1][k + 1])))
                        row += (more if two else one) * np.array([late.get(t, min(late.values()) - 1) for t in ids[j].tolist()])
                        break
            before = int(row.argmax())
            picks.append(int(ids[j][before]))
        total += 1 + next((n for n, (a, b) in enumerate(zip(picks, text[s:s + 7])) if a != b), len(text[s:s + 7]))
    return total / len(starts)

data = {p.stem: dict(np.load(p)) for p in Path("results/recorded-rounds").glob("*.npz") if not p.stem.endswith("6bit")}
now = {n: usable(x, 0, 0) for n, x in data.items()}
grid = itertools.product((0, .1, .2, .4, .7, 1), (0, .2, .4, .7, 1, 1.5))
best = max(grid, key=lambda w: st.mean(usable(data[n], *w) / now[n] for n in OWN))
new = {n: usable(x, *best) for n, x in data.items()}
print("weights", best, "| median of the other 15 prompts", st.median(new[n] / now[n] - 1 for n in data if n not in OWN))
for kind in OWN:
    rounds = {n: len(x["start"]) for n, x in data.items() if n.split("-")[0] == kind}
    print(kind, sum(new[n] * r for n, r in rounds.items()) / sum(now[n] * r for n, r in rounds.items()) - 1)
