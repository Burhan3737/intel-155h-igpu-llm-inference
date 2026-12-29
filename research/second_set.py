r"""Draws the second held-out set. The rule, written before the draw, and the result: research\second-prompt-set.md

    python -I -B research\second_set.py pool     counts what is left per type before drawing
    python -I -B research\second_set.py draw     writes the 15 public prompts and prints the table
    python -I -B research\second_set.py check    draws again in memory and compares the hashes with the files and the table

Starts no engine and downloads nothing that is already in research\prompt-sources. No prompt text is ever printed.
"""
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research"))
import more_prompts  # noqa: E402
import select_prompts  # noqa: E402
from more_prompts import FILLS, KINDS, file_hash  # noqa: E402

SEED = 229
PLACES, RESERVES = 3, 3
SUMMARY_NEEDED = PLACES + RESERVES
FOLDER = ROOT / "research" / "second-set" / "held-out"
RECORD = ROOT / "research" / "second-prompt-set.md"
OWN = {f"{kind}.txt" for kind in KINDS}
DRAWN = {f"{kind}-{n}.txt" for kind in KINDS for n in (2, 3, 4)}


def read(path):
    return path.read_text(encoding="utf-8").strip()


def further():
    """The prompts listed by more_prompts.py, and the (source, ID) of those that a model was asked."""
    record = json.loads((ROOT / "results" / "feasibility" / "more-prompts.json").read_text("utf-8"))
    return record["prompts"], {(a["source"], a["id"]) for run in record["passes"].values() for a in run["answers"]}


def excluded(rows, reopened=frozenset()):
    """What may not be drawn: {(source, ID)}, {hashes}, [texts for the duplicate check], and counts for the record.
    reopened: types whose unasked reserves of more_prompts.py may be drawn."""
    first = more_prompts.used_before(rows)
    listed, asked = further()
    checked = listed
    listed = [p for p in listed if p["type"] not in reopened or (p["source"], p["id"]) in asked]
    keys = {("spec_bench", i) for i in first} | {(p["source"], p["id"]) for p in listed}
    withheld = re.findall(r"(?m)^([0-9a-f]{64})  \S*prompts/", (ROOT / "results" / "withheld-sha256.txt").read_text("utf-8"))
    files = [read(p) for folder in ("bench/prompts", "bench-next/prompts") for p in sorted((ROOT / folder).rglob("*.txt"))]
    hashes = {*first.values(), *(p["sha256"] for p in listed), *withheld, *map(file_hash, files)}
    texts = {(source, i): text for source, i, _, text in rows}
    for p in checked:
        if file_hash(texts.get((p["source"], p["id"]), "")) != p["sha256"]:
            raise SystemExit("results\\feasibility\\more-prompts.json does not fit the source files")
    counts = {"first draw": len(first), "further prompts": len(listed), "prompt files": len(files)}
    return keys, hashes, files + [texts[key] for key in sorted(keys, key=str)], counts


def own_prompts():
    missing = [name for name in sorted(OWN) if not (FOLDER / name).is_file()]
    if missing:
        raise SystemExit(f"own prompts missing: {missing}")
    return {kind: read(FOLDER / f"{kind}.txt") for kind in KINDS}


def eligible(rows, number, kind, keys, hashes, seen, length_rule, limit=None):
    """The prompts of one type in the order of the draw, as (source, ID, text). seen is extended by what is taken."""
    taken = []
    for source, categories in [("spec_bench", select_prompts.CATEGORIES[kind]), *FILLS[kind]]:
        pool = [r for r in rows if r[0] == source and r[2] in categories
                and r[:2] not in keys and file_hash(r[3]) not in hashes]
        for _, i, _, text in sorted(pool, key=lambda r: number[r[:2]]):
            if limit is not None and len(taken) == limit:
                return taken
            failed = set(select_prompts.failed_filters(text, kind))
            if not length_rule:
                failed.discard("summary length")
            words = select_prompts.phrases(text)
            if not failed and not any(select_prompts.alike(words, other) for other in seen):
                seen.append(words)
                taken.append((source, i, text))
    return taken


def prepare():
    rows = more_prompts.all_rows()
    rng = random.Random(SEED)
    number = {row[:2]: rng.random() for row in rows}  # before any filter, so that no filter can reshuffle
    own = own_prompts()

    def left_out(reopened):
        keys, hashes, texts, counts = excluded(rows, reopened)
        return keys, hashes, texts, counts, [select_prompts.phrases(t) for t in [*texts, *own.values()]]

    keys, hashes, texts, counts, seen = left_out(frozenset())
    reopened = frozenset(kind for kind in KINDS
                         if len(eligible(rows, number, kind, keys, hashes, list(seen), kind != "summary")) < PLACES + RESERVES)
    keys, hashes, texts, counts, seen = left_out(reopened)
    counts["types with unasked reserves reopened"] = sorted(reopened)
    long_enough = len(eligible(rows, number, "summary", keys, hashes, list(seen), True))
    length_rule = long_enough >= SUMMARY_NEEDED
    return rows, number, keys, hashes, seen, texts, own, counts, length_rule, long_enough


def draw():
    rows, number, keys, hashes, seen, _, _, _, length_rule, _ = prepare()
    drawn = {}
    for kind in KINDS:
        drawn[kind] = eligible(rows, number, kind, keys, hashes, seen, length_rule or kind != "summary", PLACES + RESERVES)
        if len(drawn[kind]) < PLACES + RESERVES:
            raise SystemExit(f"{kind}: only {len(drawn[kind])} prompts left")
    return drawn


def table(drawn, own):
    """{(type, place): (use, source, ID, words, hash)}"""
    found = {}
    for kind, prompts in drawn.items():
        found[kind, "0"] = (f"{kind}.txt", "own", "-", str(len(own[kind].split())), file_hash(own[kind]))
        for place, (source, i, text) in enumerate(prompts, 1):
            use = f"{kind}-{place + 1}.txt" if place <= PLACES else "reserve"
            found[kind, str(place)] = (use, source, str(i), str(len(text.split())), file_hash(text))
    return found


def pool():
    rows, number, keys, hashes, seen, texts, own, counts, length_rule, long_enough = prepare()
    print("left out:", counts)
    print(f"summaries of 554 to 922 words left: {long_enough}; length rule {'kept' if length_rule else 'dropped'}")
    for kind in KINDS:
        left = eligible(rows, number, kind, keys, hashes, list(seen), length_rule or kind != "summary")
        print(f"{kind}: {len(left)} left, {dict(Counter(source for source, _, _ in left))}")
    # the own prompts against everything that is left out: the highest share of three-word sequences
    others = [select_prompts.phrases(t) for t in texts]
    for kind, text in own.items():
        mine = select_prompts.phrases(text)
        print(f"own {kind}: {len(text.split())} words, highest overlap "
              f"{max(len(mine & o) / len(mine | o) for o in others):.3f}")


def write():
    drawn, own = draw(), own_prompts()
    for kind, prompts in drawn.items():
        for place, (_, _, text) in enumerate(prompts[:PLACES], 1):
            (FOLDER / f"{kind}-{place + 1}.txt").write_bytes((text + "\n").encode("utf-8"))
    print("| Type | Place | File | Source | ID | Words | SHA-256 |\n|---|---|---|---|---|---|---|")
    for (kind, place), (use, source, i, words, sha) in table(drawn, own).items():
        print(f"| {kind} | {place} | {use} | {source} | {i} | {words} | `{sha}` |")


def check():
    expected = table(draw(), own_prompts())
    recorded = {(k, p): (use, source, i, words, sha) for k, p, use, source, i, words, sha in re.findall(
        r"(?m)^\| (\w+) \| (\d) \| ([\w.-]+) \| (\w+) \| ([\w-]+) \| (\d+) \| `([0-9a-f]{64})` \|$",
        RECORD.read_text("utf-8"))}
    wrong = [f"table: {key}" for key in sorted(expected.keys() | recorded.keys()) if expected.get(key) != recorded.get(key)]
    for use, _, _, _, sha in expected.values():
        if use != "reserve":
            path = FOLDER / use
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
                wrong.append(f"file: {use}")
    extra = sorted(p.name for p in FOLDER.iterdir() if p.name not in OWN | DRAWN)
    wrong += [f"unexpected file: {name}" for name in extra]
    print(f"{len(expected)} rows and {len(OWN | DRAWN)} files compared; {len(wrong)} differences")
    for line in wrong:
        print(line)
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    actions = {"pool": pool, "draw": write, "check": check}
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        raise SystemExit(__doc__)
    actions[sys.argv[1]]()
