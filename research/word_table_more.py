r"""Tests for three more changes of the engine. How they work, and what is expected of them: research\word-table.md
- Patch 0007 (idea N19): the helper DFlux finds its candidates with the 9B's small copy of the word table, not with a table of its own.
- Patch 0006 (idea N20): the samplers, which choose the tokens, get a list of 512 scores instead of all 248,320.
- Patch 0008 (idea N21, part a): the helper's guess always gets an exact score, so that the small copy cannot lose a right one.

    python -I -B research\word_table_more.py count             BEFORE ANY BUILD, in the official engine: how many right guesses would
                                                               patch 0007 lose, and is it still worth it? 7 minutes with the recording
                                                               of record_rounds.py, 12 without it. 12,500 MiB of free RAM
    python -I -B research\word_table_more.py tiny --work DIR   patches 0006 and 0008 with the small Qwen3.5-0.8B: do the switches work,
                                                               do the lists hold the right scores, and does a right guess always win?
                                                               3 minutes, 6,000 MiB
    python -I -B research\word_table_more.py full              patch 0006 with the 9B, at all 14,113 positions of E046. 6 minutes, 13,500 MiB
    python -I -B research\word_table_more.py guesses           patch 0007 with the 9B and DFlux: does the engine lose only the guesses
                                                               that "count" says? 11 minutes with the recording, 13,500 MiB
    python -I -B research\word_table_more.py guesses --new      the same with 20 other prompts, those of E046. The engine first writes
                                                               their answers. About 17 minutes
    python -I -B research\word_table_more.py guesses --only summary
                                                               the same for one prompt, to look into a fault: about 1 minute. It proves
                                                               nothing about the others. The result gets a file of its own
    python -I -B research\word_table_more.py times             how much time do 0006 and 0007 save? 2 minutes, 13,500 MiB. THE ONLY PART
                                                               THAT NEEDS A QUIET LAPTOP: nobody uses it, and no other program works
    python -I -B research\word_table_more.py stop              ends the others within seconds, but not "tiny"

These durations are calculated. All parts hold the engine lock and keep the graphics unit busy, so none may run beside a timed run. All but
"tiny" need an open lid and the charger. The last four run in engines\llama.cpp-b13683-0004-0005-0006-0007-0008\, which
"engines\patches\llama\build.py 0008" makes. --engine FOLDER names another one.

Words
- Round: the helper guesses 7 tokens, and the 9B checks them in one pass.
- Usable tokens: the right guesses before the first wrong one, plus one token from the 9B itself.
- Candidates: the 16 tokens among which DFlux chooses each guess, together with the guess before it.
- Rough score: calculated with the 1,024 columns of the small copy. Exact score: calculated with DFlux's own word table.

Limits, fixed on 25 December 2026, before any run
- count: with one of the four sizes below, at least 3.0 ms per round are left after what the lost guesses cost.
- tiny, full: at every position, the list holds exactly the scores of the whole row. With patch 0008, every guess gets an exact score, a right
  one always wins, and a wrong one changes nothing.
- guesses: no fault of the engine, and at most 0.2 percentage points more of the usable tokens are lost than "count" says.
  Changed on 26 December 2026, AFTER a failed run, see below.
- times: a pass of the helper takes at least 3.0 ms less, and the choice of each further token at least 0.25 ms less.

"guesses" was changed after it had failed
- The run of 26 December 2026, 08:45, had one fault and stays failed (helper-engine.json). The check calculated without any rounding how many
  tokens have a better rough score than a candidate. Up to 10% beyond the 512 tokens with exact scores, it blamed rounding. One candidate was
  there although 565 tokens were better.
- But the engine rounds the inputs of the small copy to 8 bits, as its source says (quantize_q8_1.comp). With that, 509 tokens are better.
- Now the check calculates with this rounding. The 10% stay, and so does the limit "no fault". What the old check would have said is printed.
- A new limit makes up for the closer look: at most 0.8 candidates per 100 places may be on the wrong side of the end of the list, however
  close. Calculated with the 9B's states: 0.01-0.3 from what is left of the rounding, but 4 if the list were 12 tokens too short.
- The old prompts have led to this change, so they cannot confirm it. That takes --new. word_table_more_check.py plants mistakes, and the
  check has to find them.

The results go into results\word-table\ (helper-count.json, short-list.json, helper-engine-*.json, more-times.json), without any text or token.
DFlux is made by SJTU-DAI-Sys (Shanghai Jiao Tong University, arXiv 2611.33004). Its weights state no licence, so never pass them on.
"""
import argparse
import ctypes as C
import datetime as dt
import functools
import json
import os
import statistics
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_in_place as w  # noqa: E402  (first, because it sets the number of numpy's threads)
import record_rounds as r  # noqa: E402

import bench  # noqa: E402
import numpy as np  # noqa: E402
import winsys  # noqa: E402

e, old, new = w.e, w.old, w.new
F, I, P, U = old.F, old.I, old.P, C.c_uint32
NAME, OFFICIAL, ENGINE = "word_table_more.py", "llama.cpp-b13683-vulkan", "llama.cpp-b13683-0004-0005-0006-0007-0008"
LIST, SHARE, KEEP = "LLAMA_WORD_TABLE_SHORT_LIST", "LLAMA_WORD_TABLE_HELPER", "LLAMA_WORD_TABLE_GUESS"  # patches 0006, 0007 and 0008
SHARE_PROOF = b"the helper finds its candidates with the small copy (LLAMA_WORD_TABLE_HELPER="
PROOFS = {e.SWITCH: e.PROOF, w.SWITCH: w.PROOF, LIST: b"samplers get only the tokens with exact logits (LLAMA_WORD_TABLE_SHORT_LIST=1)",
          KEEP: b"the guess of a helper always gets its exact logit (LLAMA_WORD_TABLE_GUESS=1)"}  # what the log says if a switch is on
STEPS = {"count": (12500, 20), "tiny": (6000, 6), "full": (13500, 12), "guesses": (13500, 30), "times": (13500, 6)}  # free MiB, minutes

# The rule for patch 0007. All of it is calculated, for a round with DFlux and one RAM stick
SIZES = (128, 256, 512, 1024)  # so many tokens per guess get an exact score
SAVED, DEARER = (4.8, 167), (0.47, 14)  # ms of work and MB from the RAM per round: saved with 256 of them, and lost again per 256 more
ROUND = 250                    # ms per round, so 1% fewer usable tokens cost 2.5 ms
WORTH, LIST_WORTH = 3.0, 0.25  # ms that patch 0007 has to save per round, and patch 0006 per further token
AROUND = 0.1                   # within 10% of the last place that gets an exact score, rounding may decide
EDGE = 0.008                   # candidates per place that may be on the wrong side of the end of the list
PLACES = 300                   # places of a text at which patch 0008 is tried

old.FUNCTIONS += [
    ("llama_set_embeddings", None, P, old.B), ("llama_get_embeddings", C.POINTER(F), P),
    ("llama_get_sampled_logits_ith", C.POINTER(F), P, I), ("llama_get_sampled_logits_count_ith", U, P, I),
    ("llama_get_sampled_candidates_ith", C.POINTER(I), P, I), ("llama_get_sampled_candidates_count_ith", U, P, I),
    ("llama_sampler_init_greedy", P), ("llama_sampler_sample", I, P, P, I)]


def limit(minutes):
    """Returns a check that ends a step if somebody asks for it or if it takes too long."""
    begin = time.monotonic()

    def go_on():
        if e.REQUEST.exists() or time.monotonic() - begin > 60 * minutes:
            raise TimeoutError("somebody asked for it" if e.REQUEST.exists() else f"the {minutes:g} minutes were over")
    return go_on


def show(*rows):
    """Prints a table. The first row is its head."""
    print()
    for row in (rows[0], ["---"] * len(rows[0]), *rows[1:]):
        print("| " + " | ".join(map(str, row)) + " |")


def finish(name, limits, begin, result, why=None, valid=1, fault=False):
    """Prints the verdict and writes the result. The first limits (valid: how many) only say whether the result counts. fault: something is
    wrong for sure, also if the step ended early. A part never replaces a whole result."""
    good = w.verdict(limits)
    counts = all(met for *_, met in limits[:valid])
    word = "PASSED" if good else "FAILED" if fault else "NOT COMPLETE" if why else "FAILED" if counts else "NOT VALID"
    head = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "verdict": word, "ended_early": why, "limits": limits}
    w.write(f"{name}{'-part' if why else ''}.json",
            {**head, **result, "minutes": round((time.monotonic() - begin) / 60, 1), "peak_ram_mib": old.peak_ram(), **w.files()})
    print(f"\n{word}{f', ended early: {why}' if why else ''}")
    return good


def another(ways, name, switches, outputs, room):
    """One more context for a loaded model, with these switches on and all others off. The settings are those of the other contexts."""
    os.environ.update(switches)
    c = ways.lib.llama_context_default_params()
    c.n_ctx, c.n_batch, c.n_ubatch, c.n_seq_max, c.kv_unified = room, 512, 512, 2, True
    c.n_outputs_max = c.n_outputs_max_per_seq = outputs
    c.n_threads = c.n_threads_batch = 6
    start = len(ways.log)
    context = ways.contexts[name] = ways.lib.llama_init_from_model(ways.model, c)
    for switch in switches:
        del os.environ[switch]
    said = b"".join(ways.log[start:])
    if not context or any((proof in said) != (switch in switches) for switch, proof in PROOFS.items()):
        raise SystemExit("The switches are not on as expected:\n" + b"".join(ways.log[-20:]).decode("utf-8", "replace"))
    ways.lib.llama_set_embeddings_nextn(context, True, False)


# ---------------------------------------------------------------- patch 0007: the texts, and what the helper makes of them

class Engine(r.Engine):
    """The engine of record_rounds.py with the 9B and DFlux. Before each pass, it looks whether it has to end."""

    def __init__(self, go_on):
        self.go_on = go_on
        super().__init__("4-bit", r.MODELS / r.HELPER)

    def run(self, which):
        self.go_on()
        super().run(which)


def planned(fresh=False):
    """The names of the 20 tuning prompts, or of the 20 prompts of E046, which no part of N19 has used before. Never held-out ones."""
    if not fresh:
        return [name for name, *_ in r.finished_counts()[0]]
    return [f"{kind}-e046-{i // len(new.RESERVES) + 1}" for i, (kind, *_) in enumerate(new.chosen()[0])]


def texts(engine, only=None, fresh=False):
    """The prompts with their answers: name, tokens of the prompt, tokens of the answer, and the 9B's states for all of them. The answers to
    the 20 tuning prompts come from the recording. All others are written by the engine. only: the name of one prompt. fresh: those of E046."""
    if fresh:
        for name, (_, source, text) in zip(planned(True), new.chosen()[0]):
            if only in (None, name):
                prompt = engine.tokenize(old.CHAT.format(bench.tagged(text, 900000 + source)))  # as in E046
                answer, _, states = r.write_answer(engine, prompt)
                yield name, prompt, answer, states
        return
    recording = r.Recording(r.OUT)
    for name, number, size in r.finished_counts()[0]:
        if only not in (None, name):
            continue
        x = recording.get(name) if recording.has(name) else None
        prompt = x["prompt"].tolist() if x else engine.tokenize(old.question(name, number))
        if len(prompt) != size:
            raise SystemExit(f"{name}: {len(prompt)} tokens instead of {size}, so this is not the prompt of the finished count")
        if x:
            answer = x["answer"].tolist()
            states = r.read_text(engine, prompt, answer)
        else:
            answer, _, states = r.write_answer(engine, prompt)
        yield name, prompt, answer, states


def offers(engine, prompt, answer, states):
    """What the helper offers for the next 7 tokens, at every place of a finished answer: place, candidates, their scores (both as in
    record_rounds.py), and the helper's final states from which it has made them."""
    r.begin(engine, prompt, states)
    for place, last in enumerate(answer[:-1], len(prompt)):
        ids, scores = engine.guess(last, place)
        final = np.ctypeslib.as_array(engine.lib.llama_get_embeddings(engine.contexts[1]), (r.GUESSES + 1, old.DIM))[1:].copy()
        engine.store(states[place:place + 1], [place])
        yield place, ids, scores, final


class Rough:
    """The first step of patch 0007, calculated beside the engine: rough scores for the helper's own tokens."""

    def __init__(self):
        helper, side = old.Gguf(r.MODELS / r.HELPER), new.Side(e.SIDE)
        (columns, rows), kind, _ = helper.tensors["output.weight"]
        if (columns, kind) != (old.DIM, 2) or helper.tensors["d2t"][:2] != ([rows], 27):  # Q4_0, and a list of 64-bit numbers
            raise SystemExit("this is not DFlux with the expected short word table")
        self.tokens = np.frombuffer(helper.bytes_of("d2t"), "<i8")
        self.table = np.frombuffer(helper.bytes_of("output.weight"), np.uint8).reshape(rows, -1)
        self.row = np.full(old.VOCAB, -1)  # of a token in this table
        self.row[self.tokens] = np.arange(rows)
        self.turn, self.copy = side.turn[0].astype(np.float32).T, np.empty((rows, new.FIRST), np.float32)
        for s in old.parts(rows, 8192):
            self.copy[s] = new.unpack(side.copy[0][self.tokens[s]])

    def places(self, states, ids, rounded=False):
        """For every candidate: how many of the helper's tokens have a better rough score. The last axis of ids are the candidates of one
        state. rounded: with the rounding of the engine's own program for the small copy."""
        states, rows = states.reshape(-1, old.DIM), self.row[ids].reshape(-1, ids.shape[-1])
        if (rows < 0).any():
            raise SystemExit("the helper has a candidate that is not in its own table")
        out = np.empty(rows.shape, np.int32)
        for s in old.parts(len(states)):
            short = states[s] @ self.turn
            rough = (eight_bits(short) if rounded else short) @ self.copy.T
            for scores, mine, place in zip(rough, np.take_along_axis(rough, rows[s], 1), out[s]):
                place[:] = (scores[scores > mine.min()][:, None] > mine).sum(0)
        return out.reshape(ids.shape)

    def exact(self, state, tokens):
        """The scores of some tokens, from the helper's own table."""
        return new.unpack(self.table[self.row[tokens]]) @ state

    def best(self, states):
        """The 16 candidates of each state, calculated with the helper's whole table."""
        scores = np.concatenate([states @ new.unpack(self.table[s]).T for s in old.parts(len(self.table), 8192)], 1)
        return self.tokens[np.argpartition(-scores, r.TOP - 1, 1)[:, :r.TOP]]


def right(ids, scores, answer, keep=None):
    """At every place of an answer, how many guesses are right. keep: which candidates are left, all if it is None."""
    out = []
    for i, (some, table) in enumerate(zip(ids, scores)):
        real = r.located(some, answer[i + 1:i + 1 + r.GUESSES])
        if keep is not None:  # the engine cannot choose what is missing
            table = np.where(keep[i][:, None], table, -np.inf)
            real = [c if c >= 0 and keep[i][k][c] else -1 for k, c in enumerate(real)]
        out.append(r.right_in_path(r.chain(table), real))
    return out


def eight_bits(x):
    """The numbers as the engine's programs for 2 or more tokens round them: groups of 32, each with 8 bits and one common step
    (quantize_q8_1.comp). The step itself is stored with 16 bits."""
    blocks = x.reshape(-1, 32)
    step = np.abs(blocks).max(1, keepdims=True) / 127
    return (np.round(blocks / np.where(step > 0, step, 1)) * step.astype(np.float16)).reshape(x.shape).astype(np.float32)


def line(answer, ways):
    """ways: name -> right guesses at every place. Returns the usable tokens of all rounds that could start in this answer and end before it
    does, and the usable tokens per round if each round starts where the one before has ended."""
    rounds, out = max(0, len(answer) - r.GUESSES), {}
    for way, found in ways.items():
        at, n = 1, 0
        while at + r.GUESSES <= len(answer):
            at, n = at + found[at - 1] + 1, n + 1
        out[way] = [rounds + sum(found[:rounds]), (at - 1) / max(n, 1)]
    return {"rounds": rounds, "ways": out}


def together(lines, way):
    """All answers together: usable tokens per round, the share of them that is lost against today, and the median of the answers."""
    now, then = (sum(x["ways"][name][0] for x in lines.values()) for name in ("now", way))
    rounds = sum(x["rounds"] for x in lines.values())
    return then / max(rounds, 1), 1 - then / max(now, 1), statistics.median(x["ways"][way][1] for x in lines.values())


# ---------------------------------------------------------------- patch 0007 before any build

def saved(n, loss=0.0):
    """Milliseconds of work and megabytes from the RAM that a round saves if n tokens per guess get exact scores. loss: the share of usable
    tokens that is lost, which is turned into milliseconds here. If there are more of them by luck, that does not count."""
    ms, mb = (a - b * (n - 256) / 256 for a, b in zip(SAVED, DEARER))
    return ms - ROUND * max(0.0, loss), mb


def count(minutes):
    begin, why, lines, sample = time.monotonic(), None, {}, []
    missing, candidates, furthest = dict.fromkeys(SIZES, 0), 0, 0
    rough, engine = Rough(), Engine(limit(minutes))
    engine.lib.llama_set_embeddings(engine.contexts[1], True)  # also gives the final states of the helper
    print(f"loaded after {time.monotonic() - begin:.0f} s", flush=True)
    try:
        for name, prompt, answer, states in texts(engine):
            _, ids, scores, final = map(np.array, zip(*offers(engine, prompt, answer, states)))
            places = rough.places(final, ids)
            lines[name] = line(answer, {"now": right(ids, scores, answer), **{n: right(ids, scores, answer, places < n) for n in SIZES}})
            missing, candidates = {n: missing[n] + int((places >= n).sum()) for n in SIZES}, candidates + places.size
            furthest = max(furthest, int(places.max()))
            sample += [(final[at, k].copy(), ids[at, k]) for k, at in enumerate(np.linspace(0, len(ids) - 1, r.GUESSES).astype(int))]
            print(f"  {name}: {len(ids)} places, {lines[name]['ways']['now'][1]:.2f} usable tokens per round, after "
                  f"{time.monotonic() - begin:.0f} s", flush=True)
    except TimeoutError as error:
        why = str(error)
    engine.close()
    if not lines:
        raise SystemExit(f"ended before the first answer was counted: {why}")

    plan, _, finished = r.finished_counts()
    usual = statistics.median(map(r.usable, finished.values()))
    found = {way: together(lines, way) for way in ("now", *SIZES)}
    left = {n: saved(n, found[n][1]) for n in SIZES}
    show(("Tokens per guess with an exact score", "Candidates that are missing", "Usable tokens per round", "Lost", "Median of the answers",
          "MB less per round", "ms less per round, after the loss"),
         ("all, as today", "none", f"{found['now'][0]:.3f}", "", f"{found['now'][2]:.2f}", "", ""),
         *((f"{n:,}", f"{missing[n] / candidates:.3%}", f"{found[n][0]:.3f}", f"{found[n][1]:.2%}", f"{found[n][2]:.2f}", f"{left[n][1]:.0f}",
            f"{left[n][0]:.1f}") for n in SIZES))
    print("\nThe last two columns are calculated, for one RAM stick. Not counted: the tokens that take the places of the missing ones")
    kinds = {t: together(some, 256)[1] for t in r.TYPES if (some := {n: x for n, x in lines.items() if r.kind(n) == t})}
    print("Lost with 256 exact scores, by type: " + ", ".join(f"{t} {x:.2%}" for t, x in kinds.items()))

    again = rough.best(np.stack([state for state, _ in sample]))
    same = statistics.mean(len(np.intersect1d(a, ids)) / r.TOP for a, (_, ids) in zip(again, sample))
    best, median = max(SIZES, key=lambda n: left[n][0]), found["now"][2]
    limits = [(f"all {len(plan)} prompts", str(len(lines)), len(lines) == len(plan)),
              ("at least 98% of the candidates are the same if calculated again", f"{same:.1%}", same >= 0.98),
              (f"median within 5% of the finished count, {usual:.2f}", f"{median:.2f}", abs(median / usual - 1) <= 0.05),
              (f"at least {WORTH} ms less per round", f"{left[best][0]:.1f} ms with {best} exact scores per guess", left[best][0] >= WORTH)]
    return finish("helper-count", limits, begin, {
        "what": "What patch 0007 would change in the guesses of DFlux, counted in the official engine before any build", "best": best,
        "missing_candidates": {n: missing[n] / candidates for n in SIZES}, "furthest_place": furthest,
        "usable": {way: x[0] for way, x in found.items()}, "lost": {n: found[n][1] for n in SIZES}, "lost_with_256_by_type": kinds,
        "calculated_ms_and_mb_less_per_round": left, "answers": lines}, why, valid=3)


def counted():
    """The result of the step count, or {} if it has not passed yet."""
    file = old.OUT / "helper-count.json"
    result = json.loads(file.read_text("utf-8")) if file.exists() else {}
    return result if result.get("verdict") == "PASSED" else {}


# ---------------------------------------------------------------- patch 0007 in the engine

class Pair(Engine):
    """The 9B with its small copy, and the helper in two contexts: as always, and (short) with patch 0007 switched on."""

    def __init__(self, go_on, n):
        self.n, self.short = n, None
        super().__init__(go_on)

    def load(self, big, helper, model, context):
        os.environ[e.SWITCH] = str(e.SIDE)
        super().load(big, helper, model, context)  # leaves the settings of the helper in context
        start = len(r.LOG_LINES)
        os.environ[SHARE] = str(self.n)
        other = self.made(self.lib.llama_init_from_model(self.models[1], context))
        del os.environ[SHARE], os.environ[e.SWITCH]
        said = [b"".join(lines) for lines in (r.LOG_LINES[self.log_start:start], r.LOG_LINES[start:])]
        if e.PROOF not in said[0] or [SHARE_PROOF + b"%d)" % self.n in x for x in said] != [False, True]:
            raise SystemExit("The switches are not on as expected:\n" + self.log()[-2000:])
        self.lib.llama_set_embeddings_nextn(other, True, False)  # both as in record_rounds.py
        self.lib.llama_set_causal_attn(other, False)
        self.short = object.__new__(Engine)
        self.short.__dict__.update(self.__dict__, contexts=[self.contexts[0], other], memories=[self.memories[0], self.lib.llama_get_memory(other)],
                                   batches=[self.batches[0], self.made(self.lib.llama_batch_ext_init(other))])

    def close(self):
        if self.short:  # before the 9B's context, whose small copy it uses
            self.lib.llama_batch_ext_free(self.short.batches[1])
            self.lib.llama_free(self.short.contexts[1])
        super().close()


def differences(rough, n, ids, final, changed):
    """Why candidates of today (ids) are missing among the changed ones. Too far back: their rough score sorts them out, as intended.
    Near-tie: a token with almost the same exact score has their place. Everything else is a fault of the engine, and so is a candidate that
    should be missing but is not, one that the helper does not know, and one that is there twice. Returns
    - how many there are of each kind. The rough scores are calculated with the engine's rounding
    - the faults one by one
    - how many candidates are on the wrong side of place n, without and with the rounding, and how far the furthest are, as shares of n
    - how many faults the check would have found before 26 December 2026, without the rounding"""
    unknown = int((~np.isin(changed, rough.tokens)).sum())
    if unknown:
        return {"too far back": 0, "near-tie": 0, "FAULT": unknown}, [{"kind": "a token that the helper does not know"}] * unknown, {}, unknown
    there = (ids[..., None] == changed[..., None, :]).any(-1)
    exact, rounded = rough.places(final, ids), rough.places(final, ids, True)
    better = np.full(ids.shape, np.inf)  # than the worst of the 16 that the engine offers now
    for i, k, c in np.argwhere(~there):
        lost, *others = rough.exact(final[i, k], np.r_[ids[i, k, c], changed[i, k]])
        better[i, k, c] = lost - min(others)
    tie, twice = ~there & (better <= old.HARD), int((np.diff(np.sort(changed)) == 0).sum())

    def wrong(places):
        return there & (places >= (1 + AROUND) * n) | ~there & ~tie & (places < (1 - AROUND) * n)

    late = rounded >= (1 - AROUND) * n
    faults = [{"kind": "there, but too far back" if there[at] else "missing, but not too far back", "place": int(at[0]), "guess": int(at[1]) + 1,
               "rough_place": int(exact[at]), "rough_place_with_the_rounding": int(rounded[at]),
               "better_than_the_worst_of_16_by": None if there[at] else round(float(better[at]), 3)}
              for at in map(tuple, np.argwhere(wrong(rounded)))] + [{"kind": "a token that is there twice"}] * twice
    found = {"too far back": int((late & ~there).sum()), "near-tie": int((tie & ~late).sum()), "FAULT": len(faults)}
    sides = {}
    for way, places in (("exact", exact), ("rounded", rounded)):
        far = np.sort(np.abs(places / n - 1)[~tie & (there != (places < n))])[::-1]
        sides[way] = [len(far), *(round(float(x), 3) for x in far[:5])]
    return found, faults, sides, int(wrong(exact).sum()) + twice


def apart(ids, scores, other_ids, other_scores):
    """The largest difference between two offers, over all pairs of tokens that both of them have."""
    far, before = 0.0, ([0], [0])  # for the first guess, there is only one token before
    for a, x, b, y in zip(ids, scores, other_ids, other_scores):
        _, *both = np.intersect1d(a, b, return_indices=True)
        far = max(far, float(np.abs(x[np.ix_(before[0], both[0])] - y[np.ix_(before[1], both[1])]).max(initial=0)))
        before = both
    return far


def guesses(minutes, only=None, fresh=False):
    """only: the name of one prompt. fresh: the prompts of E046 instead of the tuning prompts."""
    earlier = counted()
    if not earlier:
        raise SystemExit('Not started: the step "count" has not passed yet')
    begin, why, n, lines, far, same, every = time.monotonic(), None, earlier["best"], {}, 0.0, 0, 0
    differ, details = dict.fromkeys(("too far back", "near-tie", "FAULT"), 0), {}
    edge = before = 0  # candidates on the wrong side of the end of the list, and faults by the check before 26 December 2026
    rough, pair = Rough(), Pair(limit(minutes), n)
    pair.lib.llama_set_embeddings(pair.contexts[1], True)  # also gives the final states of the helper
    print(f"loaded after {time.monotonic() - begin:.0f} s, {n} exact scores per guess", flush=True)
    try:
        for name, prompt, answer, states in texts(pair, only, fresh):
            r.begin(pair.short, prompt, states)
            usual, changed = [], []
            for place, *offer in offers(pair, prompt, answer, states):
                usual.append(offer)
                changed.append(pair.short.guess(answer[place - len(prompt)], place))
                pair.short.store(states[place:place + 1], [place])
            ids, scores, final = map(np.array, zip(*usual))
            ids2, scores2 = map(np.array, zip(*changed))
            found, faults, wrong, by_the_old_check = differences(rough, n, ids, final, ids2)
            differ = {k: differ[k] + v for k, v in found.items()}
            edge, before = edge + wrong.get("rounded", [0])[0], before + by_the_old_check
            details[name] = {"faults": faults, "on_the_wrong_side_of_the_list": wrong, "faults_by_the_old_check": by_the_old_check}
            for a, x, b, y in zip(ids, scores, ids2, scores2):
                far = max(far, apart(a, x, b, y))
                first, second = ([int(some[k][c]) for k, c in enumerate(r.chain(table))] for some, table in ((a, x), (b, y)))
                same, every = same + (first == second), every + 1
            lines[name] = line(answer, {"now": right(ids, scores, answer), n: right(ids2, scores2, answer)})
            print(f"  {name}: {len(ids)} places after {time.monotonic() - begin:.0f} s. Missing candidates so far: {differ}", flush=True)
            if only or faults:
                print(f"    faults: {faults}\n    on the wrong side of the list, how many and how far from its end: {wrong}", flush=True)
    except TimeoutError as error:
        why = str(error)
    pair.close()
    if not lines:
        raise SystemExit(f"ended before the first answer was compared: {why}")

    (usable, loss, median), plan = together(lines, n), planned(fresh)
    allowed = max(0.0, earlier["lost"][str(n)]) + 0.002  # for all prompts together
    print(f"\nAll 7 guesses the same at {same:,} of {every:,} places. Largest difference between two scores of the same tokens: {far:.3f}\n"
          f"The check before 26 December 2026, without the engine's rounding, would have found {before} faults")
    limits = [(f"all {len(plan)} prompts", str(len(lines)), len(lines) == len(plan)),
              ("no fault of the engine", str(differ["FAULT"]), not differ["FAULT"]),
              (f"at most {EDGE * every:.0f} candidates on the wrong side of the end of the list", str(edge), edge <= EDGE * every),
              (f"at most {allowed:.2%} of the usable tokens lost", f"{loss:.2%}", loss <= allowed)]
    name = "helper-engine-" + ("new" if fresh else "tuning") + (f"-only-{only}" if only else "")  # helper-engine.json is the failed run
    return finish(name, limits, begin, {
        "what": "Guesses of DFlux in the patched engine: with its own word table, and with the small copy and exact scores for the best",
        "exact_scores": n, "missing_candidates": differ, "places": every, "same_guesses": same, "largest_difference_of_a_score": far,
        "usable": usable, "lost": loss, "median_of_the_answers": median, "answers": lines, "details": details,
        "prompts": "E046" if fresh else "tuning", "on_the_wrong_side_of_the_list": edge, "faults_by_the_old_check": before,
        "switches": {k: v for k, v in sorted(os.environ.items()) if k.startswith("GGML_VK_")}}, why, fault=bool(differ["FAULT"]))


# ---------------------------------------------------------------- patches 0006 and 0008

class Count(w.Count):
    """One limit more than in word_table_in_place.py: all scores have to be the same, not only the best token."""

    def limits(self):
        unlike = self.positions - self.same
        return [*super().limits(), ("exactly the same scores at every position", f"{unlike} differ", not unlike)]


w.Count = Count


class Lists(w.Ways):
    """Takes the place of the two ways that word_table_in_place.py compares. "small" gives whole rows of scores. "in place" gives the lists of
    patch 0006, which are checked here and turned back into rows."""

    def __init__(self, model, side, outputs, room, direct=True):
        """direct: patch 0005 is switched on as well, for both ways."""
        super().__init__(model, side, outputs=outputs, room=room, in_place=direct)
        if direct:
            self.free("small")
            self.contexts["small"] = self.contexts.pop("in place")
        self.asked = 0
        another(self, "in place", {e.SWITCH: str(side), LIST: "1", **({w.SWITCH: "1"} if direct else {})}, outputs, room)

    def listed(self, i):
        """What a sampler gets for a position: tokens and scores. It asks for the scores first, and only then for the rest."""
        context = self.contexts["in place"]
        scores = self.lib.llama_get_sampled_logits_ith(context, i)
        sizes = self.lib.llama_get_sampled_logits_count_ith(context, i), self.lib.llama_get_sampled_candidates_count_ith(context, i)
        if not scores or sizes != (e.EXACT, e.EXACT):
            raise SystemExit(f"position {i}: a sampler should get {e.EXACT} tokens, not {sizes}")
        ids = np.ctypeslib.as_array(self.lib.llama_get_sampled_candidates_ith(context, i), (e.EXACT,)).copy()
        if ids[0] < 0 or ids[-1] >= old.VOCAB or (np.diff(ids) <= 0).any():
            raise SystemExit(f"position {i}: the tokens of the list are not in rising order")
        return ids, np.ctypeslib.as_array(scores, (e.EXACT,)).copy()

    def scores(self, name, i):
        if name != "in place":
            return super().scores(name, i)
        (ids, scores), row = self.listed(i), np.full(old.VOCAB, -1000, np.float32)
        row[ids] = scores
        self.asked += 1
        if self.asked % 50 == 1:  # now and then also the whole row, as other programs ask for it, and then the list again
            whole, size = super().scores(name, i), self.lib.llama_get_sampled_logits_count_ith(self.contexts[name], i)
            if not np.array_equal(whole, row) or size != old.VOCAB or not all(map(np.array_equal, self.listed(i), (ids, scores))):
                raise SystemExit(f"position {i}: the whole row and the list do not fit together")
        return row


def tiny_guess(work):
    """Patch 0008 with the 0.8B. Its makeshift side file loses some of the best tokens, and this test needs such places. After every token of a
    text, a second chat goes on with a guess. The best token as the guess has to win. A token that the small copy has sorted out has to get an
    exact score, and the winner has to stay the same."""
    old.DIM, side = 1024, e.small_side_file(work)
    ways, lost, faults = e.Both(e.SMALL, side), 0, 0
    another(ways, "kept", {e.SWITCH: str(side), KEEP: "1"}, outputs=64, room=2048)
    for place, token in enumerate(neutral(ways)[:PLACES]):
        rows = []
        for name in ("full", "small"):
            ways.feed(name, [token])
            rows.append(ways.scores(name, 0))
        full, small = rows
        best, out = int(full.argmax()), np.flatnonzero(small < e.UNKNOWN)
        lost += best in out
        for guess, winner in ((best, best), (int(out[997 * place % len(out)]), int(small.argmax()))):
            ways.twin(0, 1)
            ways.feed("kept", [token, guess], [1, 1], [1, 0])
            row = ways.scores("kept", 0)
            ways.drop(1)
            # passes of 1 and of 2 tokens round differently, so near-ties may turn round
            faults += row[guess] < e.UNKNOWN or np.count_nonzero(row > e.UNKNOWN) != e.EXACT or full[winner] - full[row.argmax()] > old.HARD
        ways.feed("kept", [token])
    ways.close()
    print(f"\nPatch 0008: the small copy alone loses the best token at {lost} of {PLACES} places. With the guess, {faults} faults in "
          f"{2 * PLACES} tries")
    print("\nPASSED" if lost and not faults else "\nFAILED" if faults else "\nNOT VALID: nothing was lost, so this shows nothing")
    return bool(lost and not faults)


def tiny(work, has):
    good = []
    for direct in (False, True):
        print(f"\nPatch 0006, with patch 0005 switched {'on' if direct else 'off'}", flush=True)
        good.append(w.tiny(work, functools.partial(Lists, direct=direct)))
    if KEEP in has:
        good.append(tiny_guess(work))
    return all(good)


def full(minutes):
    def write(name, result, keep=w.write):  # the loop is that of word_table_in_place.py, but the result gets its own words and file
        what = "Scores after each position of E046 in the patched engine: whole rows (patches 0004 and 0005) against lists (patch 0006)"
        keep(name.replace("in-place", "short-list"), result | {"what": what})
    w.write = write
    return w.full(minutes, Lists)


# ---------------------------------------------------------------- the time

def turns(ways, one, go_on):
    """Milliseconds of one(way, number) for two ways, which take turns, so that a change of the laptop hits both alike. The first turns are
    left out."""
    found = {name: [] for name in ways}
    for number in range(w.WARM + w.PASSES):
        go_on()
        for name in sorted(ways, reverse=bool(number % 2)):
            found[name].append(one(name, number))
    return [x[w.WARM:] for x in found.values()]


def neutral(engine):
    return engine.tokenize((old.SOURCE / "CONTRIBUTING.md").read_text("utf-8", "replace"))


def helper_times(n, go_on):
    """The helper's pass for 7 guesses, always after the same 512 tokens. First without patch 0007, then with it."""
    pair = Pair(go_on, n)
    text = neutral(pair)[:513]
    states, _ = pair.read(text[:512], 0, 0)
    ways = {"as before": pair, "patch 0007": pair.short}
    for way in ways.values():
        way.store(states, range(512))

    def one(name, _):
        start = time.perf_counter()
        ways[name].guess(text[512], 512)
        return 1000 * (time.perf_counter() - start)
    found = turns(ways, one, go_on)
    pair.close()
    return {"pass of the helper": found}


def sampler_times(go_on):
    """From the end of a pass until a token is chosen, as the server does it at temperature 0. Its other samplers see only 40 tokens. First
    with whole rows, then with the lists of patch 0006."""
    ways, chosen = Lists(old.MODEL, e.SIDE, outputs=8, room=1024), {"small": [], "in place": []}
    ways.free("full")
    text, lib = neutral(ways), ways.lib
    chain = lib.llama_sampler_chain_init(lib.llama_sampler_chain_default_params())
    for sampler in (lib.llama_sampler_init_top_k(40), lib.llama_sampler_init_greedy()):
        lib.llama_sampler_chain_add(chain, sampler)

    def one(name, number):
        ways.feed(name, text[8 * number:8 * number + 8])
        ms = []
        for i in range(w.READ):
            start = time.perf_counter()
            chosen[name].append(lib.llama_sampler_sample(chain, ways.contexts[name], i))
            ms.append(1000 * (time.perf_counter() - start))
        return ms
    both = turns(chosen, one, go_on)
    ways.close()
    if chosen["small"] != chosen["in place"]:
        raise SystemExit("FAILED: the samplers do not choose the same tokens from the lists")
    return {"first token after a pass": [[ms[0] for ms in x] for x in both], "each further token": [[t for ms in x for t in ms[1:]] for x in both]}


def times(minutes, has):
    """has: the switches of the patches that this engine contains."""
    begin, go_on, load = time.monotonic(), limit(minutes), new.quiet(20)
    if load >= new.BUSY:
        raise SystemExit(f"Not measured: other programs use {load}% of the processor, and less than {new.BUSY}% is needed")
    before, found, n = old.conditions(winsys), {}, counted().get("best", 256)
    if SHARE in has:
        found |= helper_times(n, go_on)
    if LIST in has:
        found |= sampler_times(go_on)
    after, load_after = old.conditions(winsys), old.processor_load()

    medians = {what: [statistics.median(x) for x in both] for what, both in found.items()}
    less = {what: a - b for what, (a, b) in medians.items()}
    show(("Median in ms, one RAM stick", "As before", "With the patch", "Saved"),
         *((what, f"{a:.2f}", f"{b:.2f}", f"{less[what]:.2f}") for what, (a, b) in medians.items()))
    limits = [(f"other programs use less than {new.BUSY}% of the processor", f"{load}% before, {load_after}% after", load_after < new.BUSY)]
    for patch, what, wanted in (("0007", "pass of the helper", WORTH), ("0006", "each further token", LIST_WORTH)):
        if what in less:
            limits.append((f"patch {patch}: {what} at least {wanted} ms shorter", f"{less[what]:.2f} ms", less[what] >= wanted))
    return finish("more-times", limits, begin, {
        "what": f"Milliseconds with and without patch 0007 ({n} exact scores per guess) and patch 0006", "one_ram_stick": True,
        "medians_ms": medians, "saved_ms": less, "conditions": [before, after],
        "all_ms": {what: [[round(t, 3) for t in x] for x in both] for what, both in found.items()}})


# ---------------------------------------------------------------- around it

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=(*STEPS, "stop"))
    parser.add_argument("--work", type=Path, metavar="DIR", help="for tiny: a folder for its side file")
    parser.add_argument("--engine", default=ENGINE, metavar="FOLDER", help="a folder in engines\\. count always uses the official one")
    parser.add_argument("--only", metavar="PROMPT", help="for guesses: one of the 20 prompts, for example summary")
    parser.add_argument("--new", action="store_true", help="for guesses: 20 prompts that N19 has not used yet")
    args = parser.parse_args()
    if args.step != "guesses" and (args.only or args.new) or args.only and args.only not in planned(args.new):
        raise SystemExit("--new and --only are for guesses, --only with the name of one of the 20 prompts")
    e.NAME = NAME  # stop() looks for this name in the engine lock
    if args.step == "stop":
        return print(e.stop())
    for switch in (*PROOFS, SHARE):
        os.environ.pop(switch, None)

    old.ENGINE = e.ROOT / "engines" / (OFFICIAL if args.step == "count" else args.engine)
    if not (old.ENGINE / "llama.dll").exists():
        raise SystemExit(f"Not started: there is no engines\\{old.ENGINE.name}\\. The build script engines\\patches\\llama\\build.py makes it")
    dll = (old.ENGINE / "llama.dll").read_bytes()
    has = {switch for switch in (LIST, SHARE, KEEP) if switch.encode() in dll}
    if not {"count": set(), "tiny": {LIST}, "full": {LIST}, "guesses": {SHARE}, "times": has or {LIST}}[args.step] <= has:
        raise SystemExit(f"Not started: engines\\{old.ENGINE.name}\\ does not contain the patch for this step")
    if args.step == "tiny":
        if not args.work:
            raise SystemExit("tiny needs --work DIR")
        e.quietly()
        args.work.mkdir(parents=True, exist_ok=True)
    elif why := new.hindrance():
        raise SystemExit(f"Not started: {why}")
    elif bench.sha256_file(e.SIDE) != e.TESTED:
        raise SystemExit("Not started: models\\gguf\\word-table.gguf is not the file that was tested in E046")
    if args.step == "times" and w.SCAN[0] <= dt.datetime.now().time() <= w.SCAN[1]:
        raise SystemExit("Not started: Windows may scan for viruses until 4:20, so nothing is timed now")
    (need, minutes), free = STEPS[args.step], winsys.memory()["available_mib"]
    if bench.other_engines() or free < need:
        raise SystemExit(f"Not started. Other engines: {bench.other_engines() or 'none'}. Free RAM: {free:.0f} MiB, needed: {need}")
    try:
        with bench.engine_lock(f"{NAME} {args.step}, under {minutes + 2} minutes"):
            emergency = threading.Timer(60 * (minutes + 2), os._exit, [3])  # a lock without its process counts as left over
            emergency.daemon = True
            emergency.start()
            good = {"count": lambda: count(minutes), "tiny": lambda: tiny(args.work.resolve(), has), "full": lambda: full(minutes),
                    "guesses": lambda: guesses(minutes, args.only, args.new), "times": lambda: times(minutes, has)}[args.step]()
    except (bench.RunError, r.LoadError, TimeoutError) as error:
        raise SystemExit(f"Ended: {error}") from None
    raise SystemExit(0 if good else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
