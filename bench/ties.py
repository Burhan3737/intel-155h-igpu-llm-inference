"""The near-tie check: was the plain setup nearly undecided where another setup first wrote something else?

Drafting changes how the engine batches its arithmetic, and that shifts the last decimals of every probability. If two words
were almost equally likely, this is enough to pick the other one, and the rest of the answer then differs as well. Such a
difference is harmless. If the plain setup was sure of its word, something else went wrong.
"""
import statistics

COUNT = 10  # likeliest tokens to ask for: two for the gap, the others to find the word of the other setup if it is not one of them


def pairs(a, b):
    """The answers of two runs to identical requests, for the check. a is the plain run."""
    def measured(rec):
        return {(r["prompt"], r["number"]): r for r in rec["repetitions"] if r["phase"] == "measured"}
    x, y, out = measured(a), measured(b), []
    for key in x:
        if key in y and x[key]["prompt_sha256"] == y[key]["prompt_sha256"]:
            sides = x[key], y[key]
            ids = [[int(i) for i in s["output_token_ids"].split()] if s.get("output_token_ids") else None for s in sides]
            out.append({"prompt": key[0], "number": key[1], "prompt_sha256": x[key]["prompt_sha256"],
                        "plain": sides[0]["output_text"], "other": sides[1]["output_text"], "ids": ids if all(ids) else None})
    return out


def first_difference(plain, other):
    """Position of the first token ID that differs, or None if both lists are equal."""
    if plain == other:
        return None
    return next((i for i, (x, y) in enumerate(zip(plain, other)) if x != y), min(len(plain), len(other)))


def judge(likeliest, plain, other):
    """likeliest: (ID, text, probability) of the plain setup's likeliest tokens at the first difference, best first.
    plain and other: the ID that each setup wrote there, or None where its answer had ended."""
    def find(token):
        """(place among the likeliest, from 1, and text). The token that ends an answer has no text."""
        for n, (i, text, _) in enumerate(likeliest, 1):
            if not text if token is None else i == token:
                return n, text or "(end)"
        return None, "(end)" if token is None else f"token {token}"
    (plain_rank, plain_word), (other_rank, other_word) = find(plain), find(other)
    first, second = likeliest[:2]
    return {"gap_points": round(100 * (first[2] - second[2]), 2), "first_pct": round(100 * first[2], 2),
            "second_pct": round(100 * second[2], 2), "plain_rank": plain_rank, "other_rank": other_rank,
            # Then the gap is exactly the distance between the two words. The plain setup's own word can be second here,
            # because reading the answer in one go shifts the last decimals, too.
            "between_these_two": {plain_rank, other_rank} == {1, 2}, "plain_word": plain_word, "other_word": other_word}


def describe(r, words=True):
    """One result in words. words: may the two words be shown?"""
    if r.get("identical"):
        return "the same answer as that of the plain setup"
    shown = f": {r['plain_word']!r} or {r['other_word']!r}" if words else ""
    return (f"first difference at token {r['position']}{shown}, the two likeliest are {r['gap_points']:.1f} points apart"
            + ("" if r["between_these_two"] else ", BUT THE DIFFERENCE IS NOT BETWEEN THESE TWO"))


def summary(results):
    """One line for the report. results: {prompt: judge() or {"identical": True}}"""
    found = {p: r for p, r in results.items() if not r.get("identical")}
    if not found:
        return f"all {len(results)} answers are identical"
    gaps = {p: r["gap_points"] for p, r in found.items()}
    worst = max(gaps, key=gaps.get)
    return (f"{len(found)} of {len(results)} answers differ. Where they first do, the plain setup's two likeliest words were "
            f"{statistics.median(gaps.values()):.1f} percentage points apart (median; most {gaps[worst]:.1f}, in {worst}), and "
            f"{sum(r['between_these_two'] for r in found.values())} of {len(found)} differences were between these two words")
