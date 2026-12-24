"""Draws the extra benchmark prompts from Spec-Bench. The rule and the result: research/prompt-selection.md

    python -I research/select_prompts.py --pool     only counts what the filters leave; draws nothing
    python -I research/select_prompts.py            shows the draw and compares the prompt files with it
    python -I research/select_prompts.py --write    also writes the prompt files

    --too-short 123 456       source IDs whose answer had fewer than 100 tokens; reserves take their places
    --prompts bench/prompts   another prompt folder than bench-next/prompts

Needs Python 3.9 or newer, no packages. The source file is only parsed, never executed. No prompt text is
printed, because the held-out prompts must stay unseen while tuning.
"""
import argparse
import hashlib
import json
import random
import re
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "research/prompt-sources/spec-bench/question.jsonl"
SOURCE_URL = ("https://raw.githubusercontent.com/hemingkx/Spec-Bench/"
              "fd2c1cd7d2201ef71db4c5f4e455008f017967bf/data/spec_bench/question.jsonl")
SOURCE_SHA256 = "4b6d33e79484f9841c487ee87d1cf6aa8c6066f61d5d482ff09e5a007fafdf04"
SEED = 42

# Every prompt of a category is a candidate.
CATEGORIES = {
    "code": ["coding"],
    "factual": ["stem", "humanities"],
    "summary": ["summarization"],
    "creative": ["writing", "roleplay"],
    "reasoning": ["reasoning", "math", "math_reasoning"],
}
PLACES, RESERVES = 6, 4  # places 1-3 are for tuning, 4-6 are held out

THING = ("image|picture|photo|photograph|screenshot|diagram|figure|chart|graph|map|video|recording|file|document|"
         "spreadsheet|pdf|website|webpage|page|link")
MISSING_MATERIAL = re.compile(
    r"https?://|www\.|\b(attached|attachments?|uploaded|screenshots?)\b"
    rf"|\b(this|these|following|above|below|given|provided)\s+(\w+\s+)?({THING})s?\b", re.I)
CURRENT_EVENTS = re.compile(
    r"\b(latest|newest|most recent|news|nowadays|current events|current affairs|up[- ]to[- ]date)\b", re.I)
MAX_CHARACTERS = 6000
SUMMARY_WORDS = (554, 922)  # within 25% of the 738 words of summary.txt


def failed_filters(text, kind):
    request = text.split(":", 1)[0] if kind == "summary" else text  # an article to summarize is not searched
    checks = {
        "missing material": MISSING_MATERIAL.search(request),
        "current events": CURRENT_EVENTS.search(request),
        "not English": any(c.isalpha() and not unicodedata.name(c, "").startswith("LATIN") for c in text),
        "does not fit": len(text) > MAX_CHARACTERS,
        "summary length": kind == "summary" and not SUMMARY_WORDS[0] <= len(text.split()) <= SUMMARY_WORDS[1],
    }
    return [name for name, hit in checks.items() if hit]


def phrases(text):
    """All three-word sequences, ignoring case and punctuation."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(words[i:i + 3]) for i in range(max(1, len(words) - 2))}


def alike(a, b):
    return len(a & b) / len(a | b) >= 0.5


def candidates(rows, kind):
    """First turns of the categories that feed this type, as (source ID, text)."""
    return [(r["question_id"], r["turns"][0].strip()) for r in rows if r["category"] in CATEGORIES[kind]]


def draw(rows, existing):
    """{type: its first ten prompts as (source ID, text), in draw order}"""
    rng = random.Random(SEED)
    number = {r["question_id"]: rng.random() for r in rows}  # before any filter, so that no filter can reshuffle
    seen, drawn = [phrases(text) for text in existing], {}
    for kind in CATEGORIES:
        drawn[kind] = []
        for source_id, text in sorted(candidates(rows, kind), key=lambda c: number[c[0]]):
            if len(drawn[kind]) == PLACES + RESERVES:
                break
            if not failed_filters(text, kind) and not any(alike(phrases(text), other) for other in seen):
                seen.append(phrases(text))
                drawn[kind].append((source_id, text))
        if len(drawn[kind]) < PLACES + RESERVES:
            raise SystemExit(f"{kind}: only {len(drawn[kind])} prompts pass the filters")
    return drawn


def file_names(kind):
    """The six places in draw order: three for tuning, then three held out."""
    names = [f"{kind}-{n}.txt" for n in (2, 3, 4)]
    return names + [f"held-out/{name}" for name in names]


def uses(kind, ids, too_short):
    """{source ID: file name, "reserve" or "too short"}. Each too short prompt gives its place to the next good reserve."""
    use = {i: "too short" if i in too_short else "reserve" for i in ids}
    good_reserves = [i for i in ids[PLACES:] if i not in too_short]
    for name, i in zip(file_names(kind), ids):
        if i in too_short:
            if not good_reserves:
                raise SystemExit(f"{kind}: no reserve left for {name}")
            i = good_reserves.pop(0)
        use[i] = name
    return use


def read_source():
    if not SOURCE.is_file():
        raise SystemExit(f"Download {SOURCE_URL}\nand save it as {SOURCE}")
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise SystemExit(f"{SOURCE} is not the pinned file: its SHA-256 differs")
    return [json.loads(line) for line in raw.splitlines()]


def show_pool(rows):
    for kind, categories in CATEGORIES.items():
        failed = [failed_filters(text, kind) for _, text in candidates(rows, kind)]
        removed = Counter(name for names in failed for name in names)
        print(f"{kind}: {len(failed)} from {', '.join(categories)}; removed {dict(removed)}; left {failed.count([])}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pool", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--too-short", type=int, nargs="+", default=[], metavar="ID")
    ap.add_argument("--prompts", default="bench-next/prompts", metavar="FOLDER")
    args = ap.parse_args()
    rows = read_source()
    if args.pool:
        return show_pool(rows)

    folder = ROOT / args.prompts
    own = {name for kind in CATEGORIES for name in file_names(kind)}
    existing = [p.read_text(encoding="utf-8") for p in sorted(folder.rglob("*.txt"))
                if p.relative_to(folder).as_posix() not in own]
    if not existing:
        raise SystemExit(f"no prompts found in {folder}")
    drawn = draw(rows, existing)
    unknown = set(args.too_short) - {i for prompts in drawn.values() for i, _ in prompts}
    if unknown:
        raise SystemExit(f"not among the drawn prompts: {sorted(unknown)}")

    state = Counter()
    print("| Type | No. | Use | Source ID | SHA-256 of the file |\n|---|---|---|---|---|")
    for kind, prompts in drawn.items():
        use = uses(kind, [i for i, _ in prompts], args.too_short)
        for no, (source_id, text) in enumerate(prompts, 1):
            content = (text + "\n").encode("utf-8")
            name = use[source_id]
            print(f"| {kind} | {no} | {name} | {source_id} | `{hashlib.sha256(content).hexdigest()}` |")
            if name in own:
                path = folder / name
                if args.write:
                    path.write_bytes(content)
                state["missing" if not path.is_file() else "as drawn" if path.read_bytes() == content else "DIFFERENT"] += 1
    print()
    for kind, prompts in drawn.items():
        words, characters = [len(t.split()) for _, t in prompts], [len(t) for _, t in prompts]
        print(f"{kind}: {min(words)} to {max(words)} words, {min(characters)} to {max(characters)} characters")
    print(f"files in {args.prompts}: {dict(state)}")


if __name__ == "__main__":
    main()
