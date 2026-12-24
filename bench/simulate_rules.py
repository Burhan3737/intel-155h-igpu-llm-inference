"""Why a baseline that moved no longer discards a session: simulated sessions, judged with and without that rule.

    python bench\\simulate_rules.py        about two minutes, no engine

Until 2026-12-24, experiments/RULES.md discarded a session if the baseline moved more than 5% from its first to its last run,
unless the gain was 1.5x or more. compare.py now only reports that change, because a gain already has to exceed the spread of
all baseline runs.

One session: three alternating rounds of A and B and a rerun of A, 20 prompts asked once each. The speed of a run is random,
and so is that of each answer in it. Both figures come from research/method-review.md: runs of the same setup have a standard
deviation of 9.5%, answers one of 3%. The new harness should be steadier, so half and a quarter of the 9.5% are tried, too.
The noise of a run either hits all prompts alike or each type on its own; the table shows the less favourable of the two.
400 sessions per case, or 4,000 for a setting without any effect (1.0x), because wrong verdicts are rare.
"""
import random
import sys

import compare

OLD_LIMIT = 0.05
PROMPTS = [f"{t}{n}" for n in ("", "-2", "-3", "-4") for t in compare.TYPES]
WITHIN = 0.03


def session(rng, gain, between, shared):
    """({prompt: [tok/s]} for each run of A, the same for B)"""
    runs = []
    for i in range(2 * compare.ROUNDS + 1):
        whole = rng.gauss(1, between)
        speed = {t: 5 * (whole if shared else rng.gauss(1, between)) * (gain if i % 2 else 1) for t in compare.TYPES}
        runs.append({p: [speed[compare.type_of(p)] * rng.gauss(1, WITHIN)] for p in PROMPTS})
    return runs[::2], runs[1::2]


def judged(gain, between, shared, sessions=400, seed=1):
    """Shares of the sessions by verdict, under the old rule and the new one. The sessions are the same for both."""
    rng, out = random.Random(seed), {rule: dict.fromkeys(("confirmed", "false gain", "false loss", "discarded", "unstable"), 0) for rule in ("old", "new")}
    for _ in range(sessions):
        r = compare.compare_metric(*session(rng, gain, between, shared), False, compare.ROUNDS)
        for rule, share in out.items():
            if rule == "old" and compare.spread([r["a_scores"][0], r["a_scores"][-1]]) > OLD_LIMIT and not r["big"]:
                share["discarded"] += 1 / sessions
                continue
            share["confirmed"] += (gain > 1 and r["verdict"] == "faster") / sessions
            share["false gain"] += (gain == 1 and r["verdict"] == "faster") / sessions
            share["false loss"] += (r["verdict"] == "slower") / sessions
            share["unstable"] += r["unstable"] / sessions
    return out


def main():
    print("| Noise between runs | True gain | Discarded by the old rule | Confirmed, old / now | False gains, old / now | False losses, old / now | Labelled unstable now |")
    print("|---|---|---|---|---|---|---|")
    for between in (0.095, 0.0475, 0.024):
        for gain in (1.0, 1.1, 1.2, 1.3, 1.6, 2.0):
            both = [judged(gain, between, shared, 4000 if gain == 1 else 400) for shared in (True, False)]

            def worst(rule, what, pick=max):
                share = pick(x[rule][what] for x in both)
                return f"{share:.1%}" if 0 < share < 0.02 else f"{share:.0%}"
            confirmed, gains, losses = (f"{worst('old', what, pick)} / {worst('new', what, pick)}"
                                        for what, pick in (("confirmed", min), ("false gain", max), ("false loss", max)))
            print(f"| {between:.1%} | {gain:.1f}x | {worst('old', 'discarded')} | {confirmed if gain > 1 else '-'} "
                  f"| {gains if gain == 1 else '-'} | {losses} | {worst('new', 'unstable')} |", flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
