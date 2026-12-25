r"""Does patch 0005 choose the same tokens as patch 0004 alone, and is it faster? (idea N16, research\word-table.md)

    python -I -B research\word_table_in_place.py tiny --work DIR   with the small Qwen3.5-0.8B: shows that the switch works and that
                                                                   every step gives the same scores. Little load, about a minute,
                                                                   2 GB of RAM
    python -I -B research\word_table_in_place.py full              with the 9B, at all 14,113 positions of E046. About 6 minutes
                                                                   (calculated), 12 at most (--minutes N). Nothing is timed, so other
                                                                   programs do no harm, but it keeps the graphics unit busy
    python -I -B research\word_table_in_place.py times             with the 9B, about 2 minutes. THE ONLY PART THAT NEEDS A QUIET
                                                                   LAPTOP: nobody uses it, and no other program works
    python -I -B research\word_table_in_place.py times --engine llama.cpp-b13683-word-table
                                                                   the same for the build that has only patch 0004. It shows before any
                                                                   further build whether patch 0005 can save enough
    python -I -B research\word_table_in_place.py stop              ends "full" or "times" within seconds

"full" and "times" need 13,500 MiB of free RAM, an open lid and the charger. All parts hold the engine lock. Except for the fourth line,
they run in engines\llama.cpp-b13683-0004-0005\, which "engines\patches\llama\build.py 0005" makes.

The model is loaded once, and each way of finding the best tokens has a context of its own: the full word table (no switch), its small
copy (patch 0004), and the small copy with its candidates multiplied where they lie (patches 0004 and 0005). All get the same passes.

Limits, fixed before any run: the same best token at every position, and at most 1.0 ms per further token. The results go into
results\word-table\ (in-place.json, times-ENGINE.json), without any text.
"""
import argparse
import datetime as dt
import json
import os
import statistics
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_engine as e  # noqa: E402

import bench  # noqa: E402
import numpy as np  # noqa: E402
import winsys  # noqa: E402

old, new = e.old, e.new
NAME, ENGINE = "word_table_in_place.py", "llama.cpp-b13683-0004-0005"
SWITCH, PROOF = "LLAMA_WORD_TABLE_IN_PLACE", b"rows of the word table are multiplied in place (LLAMA_WORD_TABLE_IN_PLACE=1)"
WAYS = {"full": "full word table", "small": "small copy", "in place": "small copy, in place"}
LIMIT = 1.0                        # ms per further token with both patches, at most
WORTH = 1.9                        # ms per further token with patch 0004 alone. Below that, patch 0005 saves less than 4 ms per round
WARM, PASSES, READ = 10, 60, 4     # passes of 8 tokens that do not count, that count, and positions read after each: as in a usual round
SCAN = dt.time(3, 25), dt.time(4, 20)  # Windows may scan for viruses at this time, so nothing is timed
FREE_MIB = 13500


class Ways(e.Both):
    """The two contexts of word_table_engine.py, and a third one with patch 0005 switched on."""

    def __init__(self, model, side, outputs, room, in_place=True):
        super().__init__(model, side, outputs=outputs, room=room)
        if not in_place:
            return
        os.environ.update({e.SWITCH: str(side), SWITCH: "1"})
        c = self.lib.llama_context_default_params()
        c.n_ctx, c.n_batch, c.n_ubatch, c.n_seq_max, c.kv_unified = room, 512, 512, 2, True
        c.n_outputs_max = c.n_outputs_max_per_seq = outputs
        c.n_threads = c.n_threads_batch = 6
        start = len(self.log)
        context = self.contexts["in place"] = self.lib.llama_init_from_model(self.model, c)
        for name in (e.SWITCH, SWITCH):
            del os.environ[name]
        said = [PROOF in b"".join(lines) for lines in (self.log[:start], self.log[start:])]
        if not context or said != [False, True]:
            raise SystemExit("Patch 0005 is not switched on as expected:\n" + b"".join(self.log[-20:]).decode("utf-8", "replace"))
        self.lib.llama_set_embeddings_nextn(context, True, False)

    def free(self, name):
        self.lib.llama_free(self.contexts.pop(name))

    def sift(self, name, i):
        """Milliseconds until the scores of a position are there, and until they have been read once, as the choice of a token does."""
        a = time.perf_counter()
        pointer = self.lib.llama_get_logits_ith(self.contexts[name], i)
        b = time.perf_counter()
        row = np.ctypeslib.as_array(pointer, (old.VOCAB,))
        c = time.perf_counter()
        row.max()
        return 1000 * (b - a), 1000 * (time.perf_counter() - c)


# ---------------------------------------------------------------- the same tokens?

class Count:
    """Compares the scores of both ways, position by position."""

    def __init__(self):
        self.text, self.positions, self.same, self.far, self.other, self.broken = 0, 0, 0, 0.0, [], 0

    def add(self, place, small, direct):
        """Returns the best token of the new way."""
        self.positions += 1
        best = int(direct.argmax())
        if np.array_equal(small, direct):
            self.same += 1
        else:
            self.far = max(self.far, float(np.abs(small - direct).max()))
        if best != small.argmax():
            self.other.append([self.text, place])
        self.broken += any(np.count_nonzero(x > e.UNKNOWN) != e.EXACT for x in (small, direct))
        return best

    def limits(self):
        return [("the same best token at every position", f"{len(self.other)} differ", not self.other),
                (f"{e.EXACT} tokens with an exact score at every position", f"{self.broken} without", not self.broken)]


def compare(ways, count, tokens, chats=None, wanted=None, ask=None, place=0):
    """One pass both ways. ask: the positions whose scores are read, in this order. Returns the best token of each."""
    states = [ways.feed(name, tokens, chats, wanted) for name in ("small", "in place")]
    if not np.array_equal(*states):
        raise SystemExit("the final states of the same pass differ, so nothing can be compared")
    ask = np.flatnonzero(wanted or [1] * len(tokens)).tolist() if ask is None else ask
    return {place + i: count.add(place + i, ways.scores("small", i), ways.scores("in place", i)) for i in ask}


def verdict(limits):
    print("\n| Limit | Result | Met |\n|---|---|---|")
    for text, found, met in limits:
        print(f"| {text} | {found} | {'yes' if met else 'NO'} |")
    return all(met for *_, met in limits)


def tiny(work, load=Ways):
    old.DIM = 1024
    ways = load(e.SMALL, e.small_side_file(work), outputs=64, room=2048)
    ways.free("full")
    print("the engine says that each switch is on where it should be, and nowhere else", flush=True)
    text = ways.tokenize((old.SOURCE / "CONTRIBUTING.md").read_text("utf-8", "replace")[:3000])
    forms = {
        "64 tokens at once": [(text[a:a + 64],) for a in range(0, 192, 64)],
        "64 tokens, read in another order": [(text[:64], None, None, [*range(63, -1, -5), *range(0, 64, 3)])],
        "8 tokens, as with a helper": [(text[a:a + 8], None, None, range(a // 8 % 8 + 1)) for a in range(0, 128, 8)],
        "1 token, as without one": [(text[a:a + 1],) for a in range(24)],
        "2 chats of different length": [(text[:60], [int(i % 3 == 0) for i in range(60)])],  # the engine sorts its rows, and back again
        "only some tokens scored": [(text[:40], None, [int(i in (3, 17, 39)) for i in range(40)], (39, 3, 17))],
    }
    print("\n| Passes | Positions | Same best token | All scores the same | Largest difference |\n|---|---|---|---|---|")
    limits = []
    for form, passes in forms.items():
        count = Count()
        ways.forget()
        for one in passes:
            compare(ways, count, *one)
        print(f"| {form} | {count.positions} | {count.positions - len(count.other)} | {count.same} | {count.far:.4f} |", flush=True)
        limits += [(f"{form}: {text}", *rest) for text, *rest in count.limits()]
    ways.close()
    good = all(met for *_, met in limits) or verdict(limits)
    print("\nPASSED" if good else "\nFAILED")
    return good


def full(minutes, load=Ways):
    begin, count, why, as_calculated = time.monotonic(), Count(), None, 0
    everything = len(np.load(old.OUT / "e046-about.npy"))
    ways = load(old.MODEL, e.SIDE, outputs=e.PASS, room=6144)
    ways.free("full")
    print(f"loaded after {time.monotonic() - begin:.0f} s", flush=True)

    def read(chat, tokens, place, first, known):
        nonlocal as_calculated
        for a in range(place, place + len(tokens), e.PASS):
            if e.REQUEST.exists() or time.monotonic() - begin > 60 * minutes:
                raise TimeoutError("somebody asked for it" if e.REQUEST.exists() else f"the {minutes:g} minutes were over")
            part = tokens[a - place:a - place + e.PASS]
            best = compare(ways, count, part, [chat] * len(part), [int(a + i >= first) for i in range(len(part))], place=a)
            as_calculated += sum(known[at][0] == token for at, token in best.items() if at in known)

    try:
        for count.text, (group, _, start, known, branches) in enumerate(e.plan(ways)):
            if group != "texts of E046":
                break
            before = count.positions
            ways.forget()
            read(0, start, 0, old.SKIP, known)
            for tokens, first, best in branches:
                ways.twin(0, 1)
                read(1, tokens, len(start), first, best)
                ways.drop(1)
            if count.positions // 5000 > before // 5000:
                print(f"{count.positions:,} positions after {time.monotonic() - begin:.0f} s", flush=True)
    except TimeoutError as error:
        why = str(error)
    ways.close()

    limits = [(f"all {everything:,} positions of E046", f"{count.positions:,}", count.positions == everything), *count.limits()]
    good = verdict(limits)
    word = "PASSED" if good else "NOT COMPLETE" if all(met for *_, met in limits[1:]) else "FAILED"
    result = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "model": old.MODEL.name,
              "what": "Best token after each position of E046 in the patched engine: patch 0004 alone against patches 0004 and 0005",
              "verdict": word, "ended_early": why, "limits": limits, "positions": count.positions, "other_best_token": count.other,
              "all_scores_the_same": count.same, "largest_difference_of_a_score": count.far,
              "same_as_calculated_with_the_full_table_in_E046": as_calculated,
              "minutes": round((time.monotonic() - begin) / 60, 1), "peak_ram_mib": old.peak_ram(), **files()}
    write("in-place.json" if limits[0][2] else "in-place-part.json", result)  # a part never replaces a whole result
    print(f"\n{word}{f', ended early: {why}' if why else ''}. All {old.VOCAB:,} scores the same in {count.same:,} positions, largest difference "
          f"{count.far:.4f}. The best token that E046 calculated with the full table: {as_calculated:,} times")
    return good


# ---------------------------------------------------------------- the time

def times(both, load=Ways):
    """both: does this engine contain patch 0005, too?"""
    ways = load(old.MODEL, e.SIDE, outputs=8, room=1024, in_place=both)
    text, names = ways.tokenize((old.SOURCE / "CONTRIBUTING.md").read_text("utf-8", "replace")), list(ways.contexts)
    found, load_before, before = {name: [] for name in names}, new.quiet(20), old.conditions(winsys)
    if load_before >= new.BUSY:
        raise SystemExit(f"Not measured: other programs use {load_before}% of the processor, and less than {new.BUSY}% is needed")
    for number in range(WARM + PASSES):
        if e.REQUEST.exists():
            raise SystemExit("ended early: somebody asked for it")
        first = number % len(names)
        for name in names[first:] + names[:first]:  # they take turns, so that a change of the laptop hits all alike
            start = time.perf_counter()
            ways.feed(name, text[8 * number:8 * number + 8])
            found[name].append((1000 * (time.perf_counter() - start), [ways.sift(name, i) for i in range(READ)]))
    after, load_after = old.conditions(winsys), old.processor_load()
    ways.close()

    middle, lines = statistics.median, {}
    print(f"\nMedians of {PASSES} passes of 8 tokens in ms, one RAM stick. For a token: until its scores are there and have been read once\n\n"
          f"| Way | Pass | First token | Each further one, in brackets the reading | {READ} tokens | Pass and tokens |\n|---|---|---|---|---|---|")
    for name, passes in found.items():
        passes = passes[WARM:]
        lines[name] = {"pass": middle(p for p, _ in passes), "first": middle(sum(t[0]) for _, t in passes),
                       "further": middle(sum(x) for _, t in passes for x in t[1:]), "of_that_reading": middle(x[1] for _, t in passes for x in t[1:]),
                       "all": middle(sum(map(sum, t)) for _, t in passes), "round": middle(p + sum(map(sum, t)) for p, t in passes)}
        one = lines[name]
        print(f"| {WAYS[name]} | {one['pass']:.1f} | {one['first']:.2f} | {one['further']:.2f} ({one['of_that_reading']:.2f}) | {one['all']:.2f} "
              f"| {one['round']:.1f} |")
    limits = [(f"other programs use less than {new.BUSY}% of the processor", f"{load_before}% before, {load_after}% after", load_after < new.BUSY)]
    if both:
        limits.append((f"at most {LIMIT} ms per further token", f"{lines['in place']['further']:.2f} ms", lines["in place"]["further"] <= LIMIT))
        saved = lines["small"]["all"] - lines["in place"]["all"]
        print(f"\nPatch 0005 saves {saved:.1f} ms in {READ} tokens")
    else:
        limits.append((f"worth patch 0005: at least {WORTH} ms per further token", f"{lines['small']['further']:.2f} ms",
                       lines["small"]["further"] >= WORTH))
    good = verdict(limits)
    write(f"times-{old.ENGINE.name}.json",
          {"made": before["time"], "model": old.MODEL.name, "what": f"Milliseconds for a pass of 8 tokens and for the scores of {READ} of them",
           "one_ram_stick": True, "limits": limits, "medians_ms": {name: {k: round(v, 3) for k, v in one.items()} for name, one in lines.items()},
           "conditions": [before, after], "passes": [WARM, PASSES], **files(),
           "all_ms": {name: [[round(p, 2), [[round(x, 3) for x in y] for y in t]] for p, t in passes] for name, passes in found.items()}})
    return good


# ---------------------------------------------------------------- around it

def files():
    return {"engine": old.ENGINE.name, "engine_sha256": bench.sha256_file(old.ENGINE / "llama.dll"), "side_file_sha256": e.TESTED}


def write(name, result):
    path = old.OUT / name
    path.with_suffix(".tmp").write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
    os.replace(path.with_suffix(".tmp"), path)
    print(f"\n{path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("tiny", "full", "times", "stop"))
    parser.add_argument("--work", type=Path, metavar="DIR", help="for tiny: a folder for its side file")
    parser.add_argument("--minutes", type=float, default=12, help="for full")
    parser.add_argument("--engine", default=ENGINE, metavar="FOLDER", help="for times: a folder in engines\\")
    args = parser.parse_args()
    e.NAME = NAME  # stop() looks for this name in the engine lock
    if args.step == "stop":
        return print(e.stop())

    old.ENGINE = e.ROOT / "engines" / args.engine
    if not (old.ENGINE / "llama.dll").exists():
        raise SystemExit(f"Not started: there is no engines\\{args.engine}\\. The build script engines\\patches\\llama\\build.py makes it")
    both = SWITCH.encode() in (old.ENGINE / "llama.dll").read_bytes()
    if args.step == "tiny":
        if not args.work:
            raise SystemExit("tiny needs --work DIR")
        e.quietly()
        args.work.mkdir(parents=True, exist_ok=True)
    elif why := new.hindrance():
        raise SystemExit(f"Not started: {why}")
    elif bench.sha256_file(e.SIDE) != e.TESTED:
        raise SystemExit("Not started: models\\gguf\\word-table.gguf is not the file that was tested in E046")
    if args.step != "times" and not both:
        raise SystemExit(f"Not started: engines\\{args.engine}\\ does not contain patch 0005")
    if args.step == "times" and SCAN[0] <= dt.datetime.now().time() <= SCAN[1]:
        raise SystemExit("Not started: Windows may scan for viruses until 4:20, so nothing is timed now")
    free, need = winsys.memory()["available_mib"], 6000 if args.step == "tiny" else FREE_MIB
    if bench.other_engines() or free < need:
        raise SystemExit(f"Not started. Other engines: {bench.other_engines() or 'none'}. Free RAM: {free} MiB, needed: {need}")
    minutes = {"tiny": 4, "full": args.minutes + 2, "times": 6}[args.step]
    with bench.engine_lock(f"{NAME} {args.step}, under {minutes:g} minutes"):
        emergency = threading.Timer(60 * minutes, os._exit, [3])  # a lock without its process counts as left over
        emergency.daemon = True
        emergency.start()
        good = tiny(args.work.resolve()) if args.step == "tiny" else full(args.minutes) if args.step == "full" else times(both)
    raise SystemExit(0 if good else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
