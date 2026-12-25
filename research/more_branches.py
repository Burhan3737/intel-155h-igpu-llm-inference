r"""Counts branches with more than 7 places on the recording for E049 (idea N25, tests E103 and E105). It starts no engine and times nothing.

    python -B research\more_branches.py

Until now, all counts of branches stopped at 7 places, because a pass of more than 8 tokens was very slow. The patch P9 changes that. The
places go to the most likely paths by DFlux's own odds, as in E049, and every round starts where the one before ended. Prediction and
limit: experiments\LEDGER.md, rows E103 to E105.
"""
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_rounds as rr  # noqa: E402

PLACES = (7, 8, 9, 10, 11, 12, 13, 15, 19, 23)
ROUND_MS, HANDLING_MS = 212, 5  # a round in continuous writing with P7, P10 and N10 (calculated), and the extra time for branches


def usable(text, right):
    """Tokens per round when every round starts where the one before ended, as in record_rounds.Answer.replay()."""
    at, rounds = 1, 0
    while at + rr.GUESSES <= len(text):
        at, rounds = at + right[at - 1] + 1, rounds + 1
    return (at - 1) / rounds


def copied(tokens, most=8, least=2, longest=8):
    """The tokens that followed when the last ones stood in the text before: the longest match wins, then the latest one (E105)."""
    for size in range(min(longest, len(tokens) - 1), least - 1, -1):
        end = tokens[-size:]
        for at in range(len(tokens) - size - 1, -1, -1):
            if tokens[at:at + size] == end:
                return tokens[at + size:at + size + most]
    return []


def main():
    rec = rr.Recording(rr.OUT)
    names = [n for n in rec.data["answers"] if rec.has(n)]
    now, copy, many = {}, {}, {n: {} for n in PLACES}
    for name in names:
        x = rec.get(name)
        text = x["answer"].tolist()
        right = {n: [] for n in (0, "copy", *PLACES)}
        before = x["prompt"].tolist()
        for i, (ids, scores) in enumerate(zip(x["ids"], x["scores"])):
            real, odds = rr.located(ids, text[i + 1:i + 1 + rr.GUESSES]), rr.softmax(scores)
            right[0].append(rr.right_in_path(rr.chain(scores), real))
            guess, truth = copied(before + text[:i + 1]), text[i + 1:i + 9]
            right["copy"].append(max(right[0][-1], next((k for k, (a, b) in enumerate(zip(guess, truth)) if a != b), min(len(guess), len(truth)))))
            for n in PLACES:
                right[n].append(rr.right_in_branches(rr.branches(odds, n), real))
        now[name] = usable(text, right[0])
        copy[name] = usable(text, right["copy"])
        for n in PLACES:
            many[n][name] = usable(text, right[n])
    prose = [n for n in names if rr.kind(n) in rr.PROSE]
    other = [n for n in names if n not in prose]
    print(f"{len(names)} prompts, {len(prose)} of them prose. Usable tokens today, median: all {statistics.median(now.values()):.2f}, "
          f"prose {statistics.median(now[n] for n in prose):.2f}")
    print("\n| Places | Tokens in the pass | Prose: more usable tokens | Code and reasoning | All 20 | Prose after 2 / 3 / 4 / 5 / 7 ms per token above 8 | "
          "+10% for prose holds up to |\n|---|---|---|---|---|---|---|")
    for n in PLACES:
        gain = {k: many[n][k] / now[k] for k in names}
        g = statistics.median(gain[k] for k in prose)
        extra = max(n - 7, 0)
        after = [f"{100 * (g * ROUND_MS / (ROUND_MS + HANDLING_MS + ms * extra) - 1):+.1f}" for ms in (2, 3, 4, 5, 7)]
        most = f"{(g / 1.10 * ROUND_MS - ROUND_MS - HANDLING_MS) / extra:.1f} ms per token" if extra else ""
        print(f"| {n} | {n + 1} | {100 * (g - 1):+.1f}% | {100 * (statistics.median(gain[k] for k in other) - 1):+.1f}% | "
              f"{100 * (statistics.median(gain.values()) - 1):+.1f}% | {' / '.join(after)}% | {most} |")
    middle = [100 * (statistics.median(copy[k] / now[k] for k in part) - 1) for part in (prose, other, names)]
    print("\nE105, a copied guess of up to 8 tokens beside DFlux's 7, without any cost: prose {:+.1f}%, code and reasoning {:+.1f}%, all {:+.1f}%".format(*middle))
    print("\nUsable tokens by prompt: today, then with 7, 11 and 15 places, then with a copied guess")
    for k in names:
        print(f"  {k:12s} {now[k]:.2f} | {many[7][k]:.2f} {many[11][k]:.2f} {many[15][k]:.2f} | {copy[k]:.2f}")


if __name__ == "__main__":
    main()
