r"""Records the rounds of DFlux on the 20 tuning prompts once, so that four ideas can be counted on one recording (E049-E052). No build.

    python -I -B research\record_rounds.py check --work DIR   tests this script with made-up data whose right answer is known. Under a
                                                              minute, no engine. DIR takes a few small temporary files
    python -I -B research\record_rounds.py record             makes the recording: 20 to 30 minutes on a quiet laptop, up to twice as
                                                              long beside other work. 9 GB of RAM, 11 GB for the last part. Holds the
                                                              engine lock. After a stop, the same command goes on where it ended
    python -I -B research\record_rounds.py evaluate           counts the four ideas on the recording and compares them with their
                                                              limits. Under a minute, no engine

Predictions and limits were fixed before any recording: experiments\LEDGER.md, rows E049-E052. The ideas: research\new-angles-other-fields.md
Nothing is timed, so other work on the laptop does not change the result. A file named STOP in results\recorded-rounds\ ends the
recording after the current prompt. The .npz files there hold tokens of news articles, so they stay out of the public repository.
DFlux is made by SJTU-DAI-Sys (Shanghai Jiao Tong University, arXiv 2611.33004). Its weights state no licence, so never pass them on.

Words
- Round: the helper, here DFlux, guesses 7 tokens, and the 9B checks them in one pass.
- Usable tokens: the right guesses before the first wrong one, plus one token from the 9B itself.
- State: the numbers into which the 9B turns a token that it reads. DFlux guesses from the states of all tokens so far.
- Offer: what DFlux computes before it picks its guesses. For each of the next 7 tokens it has 16 candidates, and a score for each of
  them after each candidate of the token before.

What is recorded for each prompt
1. The answer, round by round, exactly as the engine writes it with 7 guesses and -ub 128.
2. DFlux's offer at every place of the finished answer. Another way to pick guesses starts its rounds at other places. With all offers
   at hand, it can be replayed exactly.
3. At the start of every round, the offer that DFlux makes if it also gets the states of the guesses that were rejected just before.
4. At the very end, the offers at every place again, made from the states of the 6-bit file of the 9B for the same texts.

When the recording counts
- Before anything is saved, two prompts must give exactly the tokens and counts of the finished count with the same file of DFlux
  (results\feasibility\dflux-7-98k.json).
- Over all 20 prompts, the median must be within 2% of results\feasibility\dflux-7-tuning.json. That count used the 9B's full word table,
  so single guesses may differ.
- The offers of step 2 must lead to the same guesses as the real rounds.

Step 3 needs a rejected token and the right one at the same place of the text, which the engine's memory refuses. So this script makes a
local copy of DFlux's file with one changed setting, dflash.rope.dimension_sections = [0, 128, 0, 0] instead of [128, 0, 0, 0]. Then the
first of a state's position numbers only orders the memory, and the second one says where the token stands in the text. For all other
steps, both numbers are equal and nothing changes. If the copy fails the check with the two prompts, the original file is used for
everything else, and step 3 is left out. The copy is deleted at the end. As a control, known states are stored in the same way now and
then. That must not change the guesses, or E050 does not count.
"""
import argparse
import collections
import contextlib
import ctypes as C
import datetime as dt
import functools
import heapq
import io
import itertools
import json
import mmap
import os
import random
import re
import shutil
import statistics
import struct
import sys
import threading
import time
import zlib
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_test as old  # noqa: E402  (before numpy, because it sets the number of numpy's threads)

import numpy as np  # noqa: E402

ROOT, OUT = old.ROOT, old.ROOT / "results" / "recorded-rounds"
COUNTS = ROOT / "results" / "feasibility"
MODELS = ROOT / "models" / "gguf"
HELPER = "qwen3.5-9b-dflux-Q4_0-d2t98k.gguf"
SIZES = {"Qwen3.5-9B-Q4_K_M.gguf": 5680522464, "Qwen3.5-9B-Q6_K.gguf": 7458301152, HELPER: 988707200}
BIG = {"4-bit": "Qwen3.5-9B-Q4_K_M.gguf", "6-bit": "Qwen3.5-9B-Q6_K.gguf"}
NEEDS_MIB = {"4-bit": 11500, "6-bit": 13500}  # free RAM before loading; what is used is about 2.5 GB less
FLOOR_MIB = 2048                              # below this, the recording ends at once, before Windows has to page

GUESSES, TOP, CONTEXT, LIMIT, PART = 7, 16, 4096, 256, 128  # PART: tokens that the engine computes together, -ub 128
BEST = 10                                     # how many of the 9B's best tokens are kept per position

TYPES = ("code", "factual", "summary", "creative", "reasoning")
PROSE = ("factual", "summary", "creative")
ROUND_MS, BRANCH_MS = 244, 5                  # one round of DFlux on the cool laptop (limits.py), and the extra time for branches (E015)
SPEEDS = {"cool laptop": (164, 244), "continuous writing": (205, 283), "continuous writing with P7, P10 and N10": (205, 260)}
SETTINGS = {"big": BIG["4-bit"], "helper": HELPER, "guesses": GUESSES, "tokens_per_answer": LIMIT, "ubatch": PART, "version": 1}

I, F, B, P, U = old.I, old.F, old.B, old.P, C.c_uint32
Row = old.c_struct("Row", (P, "data"), (C.c_size_t, "n_rows n_embd"))
old.FUNCTIONS += [
    ("llama_batch_ext_init", P, P), ("llama_batch_ext_free", None, P), ("llama_batch_ext_clear", None, P),
    ("llama_batch_ext_add_token", I, P, I, I), ("llama_batch_ext_add_embd", I, P, I, Row),
    ("llama_batch_ext_set_pos", B, P, I, C.POINTER(I)), ("llama_batch_ext_set_output_logits", B, P, I, B),
    ("llama_process", I, P, I, P), ("llama_memory_seq_rm", B, P, I, I, I),
    ("llama_set_embeddings_layer_inp", None, P, U, B), ("llama_get_embeddings_layer_inp", C.POINTER(F), P, U),
    ("llama_model_target_layer_ids", C.POINTER(I), P), ("llama_model_target_layer_ids_n", U, P),
    ("llama_model_dflash_selector_top_k", I, P), ("llama_model_n_embd", I, P), ("llama_set_causal_attn", None, P, B),
    ("llama_vocab_is_eog", B, P, I), ("llama_vocab_mask", I, P)]


# ---------------------------------------------------------------- the engine

LOG_LINES = []
LOGGER = old.LOG(lambda level, text, data: LOG_LINES.append(text or b""))  # has to live as long as the library


@functools.cache
def library():
    """The official DLLs with the graphics backend. Loaded once per process."""
    ggml, lib, model, context = old.library()
    lib.llama_log_set(LOGGER, None)
    ggml.ggml_backend_load_all_from_path(str(old.ENGINE).encode())
    lib.llama_backend_init()
    return lib, model, context


class LoadError(RuntimeError):
    pass


class Engine:
    """The official engine with the 9B and DFlux, driven step by step in the same way as llama-server does it with
    --spec-type draft-dflash2 (server-context.cpp and common\\speculative.cpp of build b13683). One difference: the states pass through
    main memory. The server does that too if LLAMA_DFLASH_DEV=0 is set."""

    def __init__(self, big, helper):
        self.lib, model, context = library()
        self.log_start, self.contexts, self.batches, self.models = len(LOG_LINES), [], [], []
        try:
            self.load(big, helper, model, context)
        except LoadError:
            self.close()  # or 6 GB would stay in use
            raise

    def load(self, big, helper, model, context):
        lib = self.lib
        model.load_mode = 0  # as the server chose in the finished count: read the file, do not map it
        for path in (MODELS / BIG[big], helper):
            self.models.append(self.made(lib.llama_model_load_from_file(str(path).encode(), model)))
        context.n_ctx, context.n_batch, context.n_ubatch, context.swa_full = CONTEXT, 2048, PART, False
        context.n_threads = context.n_threads_batch = 6
        context.n_outputs_max_per_seq = GUESSES + 1
        context.n_rs_seq, context.n_outputs_max, context.ctx_other = GUESSES, GUESSES + 1, None
        self.contexts.append(self.made(lib.llama_init_from_model(self.models[0], context)))
        context.n_rs_seq, context.n_outputs_max, context.ctx_other = 0, 2048, self.contexts[0]
        self.contexts.append(self.made(lib.llama_init_from_model(self.models[1], context)))

        self.vocab = lib.llama_model_get_vocab(self.models[0])
        self.mask = lib.llama_vocab_mask(lib.llama_model_get_vocab(self.models[1]))
        self.layers = lib.llama_model_target_layer_ids(self.models[1])[:lib.llama_model_target_layer_ids_n(self.models[1])]
        self.size = lib.llama_model_n_embd(self.models[0])
        self.helper_size = lib.llama_model_n_embd(self.models[1])
        self.width = self.size * len(self.layers)
        if lib.llama_model_dflash_selector_top_k(self.models[1]) != TOP or self.helper_size < TOP + TOP * TOP:
            raise LoadError("this is not a helper of the expected kind")
        for layer in self.layers:
            lib.llama_set_embeddings_layer_inp(self.contexts[0], layer, True)
        lib.llama_set_embeddings_nextn(self.contexts[1], True, False)
        lib.llama_set_causal_attn(self.contexts[1], False)
        self.batches = [self.made(lib.llama_batch_ext_init(c)) for c in self.contexts]
        self.memories = [lib.llama_get_memory(c) for c in self.contexts]

    def made(self, pointer):
        if not pointer:
            raise LoadError("the engine did not load:\n" + self.log()[-3000:])
        return pointer

    def log(self):
        return b"".join(LOG_LINES[self.log_start:]).decode("utf-8", "replace")

    def tokenize(self, text):
        return old.Engine.tokenize(self, text, True)

    def is_end(self, token):
        return self.lib.llama_vocab_is_eog(self.vocab, token)

    def run(self, which):
        code = self.lib.llama_process(self.contexts[which], 1, self.batches[which])  # 1: decode
        if code:
            raise RuntimeError(f"llama_process returned {code}")

    def add(self, which, i, index, position, scored=False):
        """Position and output flag for the entry that was just added to a batch."""
        lib, batch = self.lib, self.batches[which]
        if index != i or not lib.llama_batch_ext_set_pos(batch, i, (I * len(position))(*position)) \
                or not lib.llama_batch_ext_set_output_logits(batch, i, scored):
            raise RuntimeError(f"the engine refused entry {i} of a batch ({index})")

    def read(self, tokens, first, scored):
        """The 9B reads these tokens, the first of which has the place `first`. Returns their states, and the 9B's scores for all tokens
        of its vocabulary after the last `scored` of them."""
        lib, batch, n = self.lib, self.batches[0], len(tokens)
        lib.llama_batch_ext_clear(batch)
        for i, token in enumerate(tokens):
            self.add(0, i, lib.llama_batch_ext_add_token(batch, 0, int(token)), [first + i], i >= n - scored)
        self.run(0)
        states = [np.ctypeslib.as_array(lib.llama_get_embeddings_layer_inp(self.contexts[0], x), (n, self.size)) for x in self.layers]
        scores = [np.ctypeslib.as_array(lib.llama_get_logits_ith(self.contexts[0], i), (old.VOCAB,)) for i in range(n - scored, n)]
        return np.concatenate(states, 1), np.array(scores)  # both are copies, because the next pass overwrites the engine's own

    def store(self, states, order, places=None):
        """Hands states to DFlux. order: their places in its memory. places: where their tokens stand in the text, if that differs."""
        lib, batch, states = self.lib, self.batches[1], np.ascontiguousarray(states, np.float32)
        entries = list(zip(order, order if places is None else places, strict=True))
        assert len(entries) == len(states)
        for a in range(0, len(states), PART):
            lib.llama_batch_ext_clear(batch)
            for i, (at, place) in enumerate(entries[a:a + PART]):
                row = Row(states.ctypes.data + (a + i) * states.strides[0], 1, self.width)
                self.add(1, i, lib.llama_batch_ext_add_embd(batch, 0, row), [at, place, place, 0])
            self.run(1)

    def guess(self, last, first):
        """DFlux's offer for the 7 tokens after the token `last`, which has the place `first`: candidates [7, 16], and their scores
        [7, candidate before, candidate]. For the first of the 7, there is no candidate before, and all 16 rows are the same."""
        lib, batch = self.lib, self.batches[1]
        lib.llama_batch_ext_clear(batch)
        for i in range(GUESSES + 1):
            self.add(1, i, lib.llama_batch_ext_add_token(batch, 0, self.mask if i else int(last)), [first + i])
        self.run(1)
        rows = np.ctypeslib.as_array(lib.llama_get_embeddings_nextn(self.contexts[1]), (GUESSES + 1, self.helper_size))[1:]
        ids, scores = rows[:, :TOP].astype(np.int32), rows[:, TOP:TOP + TOP * TOP].reshape(GUESSES, TOP, TOP).copy()
        self.undo_helper(first)
        return ids, scores

    def undo_helper(self, place, which=1):
        """Forgets everything from this place on."""
        if not self.lib.llama_memory_seq_rm(self.memories[which], 0, place, -1):
            raise RuntimeError("the engine could not undo its last tokens")

    def undo(self, place):
        self.undo_helper(place, 0)
        self.undo_helper(place, 1)

    def forget(self, only_helper=False):
        for memory in self.memories[only_helper:]:
            self.lib.llama_memory_clear(memory, True)

    def close(self):
        for batch in self.batches:
            self.lib.llama_batch_ext_free(batch)
        for context in reversed(self.contexts):  # the helper's context uses memory of the 9B's, so it goes first
            self.lib.llama_free(context)
        for model in self.models:
            self.lib.llama_model_free(model)


def changed_copy(source, target):
    """A copy of DFlux's file in which the second position number says where a token stands in the text."""
    key = b"dflash.rope.dimension_sections"
    head = struct.pack("<Q", len(key)) + key + struct.pack("<IIQ", 9, 5, 4)  # a list of four 32-bit numbers
    before, after = struct.pack("<4i", 128, 0, 0, 0), struct.pack("<4i", 0, 128, 0, 0)
    with open(source, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        at = data.find(head + before)
        if at < 0 or data.find(key, at + len(head), 64 << 20) >= 0:
            raise SystemExit(f"{Path(source).name} does not hold the expected position setting")
    shutil.copyfile(source, target)
    with open(target, "r+b") as f:
        f.seek(at + len(head))
        f.write(after)


# ---------------------------------------------------------------- picking guesses

def chain(scores):
    """The engine's way: always the best next candidate. Returns the number of the candidate for each of the 7 guesses."""
    path, before = [], 0
    for table in scores:
        before = int(table[before].argmax())
        path.append(before)
    return path


def softmax(scores):
    scores = np.asarray(scores, np.float64)
    e = np.exp(scores - scores.max(-1, keepdims=True))
    return e / e.sum(-1, keepdims=True)


def best_path(odds):
    """The path with the highest expected number of right guesses, where a guess only counts if all before it are right. Worked out
    from the last guess back to the first (dynamic programming)."""
    worth, steps = np.zeros(odds.shape[-1]), []
    for table in odds[::-1]:
        value = table * (1 + worth)  # row: the candidate before; column: this one
        steps.append(value.argmax(1))
        worth = value.max(1)
    path, before = [], 0
    for step in reversed(steps):
        before = int(step[before])
        path.append(before)
    return path


def branches(odds, places=GUESSES):
    """The most likely guesses by the helper's own odds, as in E015. A guess is written as the path that leads to it: (0, 1) means first
    choice, then second."""
    found, queue = set(), [(-p, (k,)) for k, p in enumerate(odds[0][0])]
    heapq.heapify(queue)
    while queue and len(found) < places:
        p, path = heapq.heappop(queue)
        found.add(path)
        if len(path) < len(odds):
            for k, q in enumerate(odds[len(path)][path[-1]]):
                heapq.heappush(queue, (p * q, path + (k,)))
    return found


def located(ids, text):
    """For each following token of the real text its number among the candidates, or -1."""
    return [next((k for k, x in enumerate(row) if x == token), -1) for row, token in zip(ids.tolist(), map(int, text))]


def right_in_path(path, real):
    return next((i for i, (a, b) in enumerate(zip(path, real)) if a != b), min(len(path), len(real)))


def right_in_branches(found, real):
    return next((i for i in range(len(real)) if tuple(real[:i + 1]) not in found), len(real))


# ---------------------------------------------------------------- the recording

def portions(n):
    """The pieces in which the server reads a prompt of n tokens (seen in its logs): the last 4 tokens and the 128 before them apart."""
    cuts = [0, *(c for c in (n - PART - 4, n - 4) if c > 0), n]
    return list(itertools.pairwise(cuts))


Round = collections.namedtuple("Round", "start guess right top_ids top_scores left")


def write_answer(engine, prompt):
    """Lets the engine answer in rounds, with the 9B's best token every time (temperature 0). Returns the answer, its rounds and the states
    of all tokens that were read. Round.start: how many tokens of the answer were known when the round began."""
    n, states, rounds = len(prompt), np.empty((len(prompt) + LIMIT, engine.width), np.float32), []
    engine.forget()
    for a, b in portions(n):
        states[a:b], scores = engine.read(prompt[a:b], a, int(b == n))
        engine.store(states[a:b], range(a, b))
    answer = [int(scores[0].argmax())]
    while len(answer) < LIMIT and not engine.is_end(answer[-1]):
        guesses, most = [], min(GUESSES, LIMIT - len(answer) - 1, CONTEXT - n - 2)
        if most > 0:
            ids, scores = engine.guess(answer[-1], n)
            guesses = [int(ids[k][c]) for k, c in enumerate(chain(scores))][:most]
        rows, scores = engine.read([answer[-1], *guesses], n, 1 + len(guesses))
        engine.store(rows, range(n, n + len(rows)))
        if not (np.isfinite(rows).all() and np.isfinite(scores).all()):
            raise RuntimeError("the engine returned numbers that are not finite")
        best = scores.argmax(1)
        right = right_in_path(guesses, best.tolist())
        states[n:n + right + 1] = rows[:right + 1]
        if guesses:
            order = top(scores)
            rounds.append(Round(len(answer), guesses, right, order, np.take_along_axis(scores, order, 1), rows[right + 1:]))
        n += right + 1
        engine.undo(n)
        for token in best[:right + 1].tolist():
            answer.append(token)
            if engine.is_end(token) or len(answer) == LIMIT:
                break
    return answer, rounds, states[:n]


def top(scores):
    """The places of the highest scores in each row, best first."""
    some = np.argpartition(scores, -BEST, axis=1)[:, -BEST:]
    return np.take_along_axis(some, np.argsort(-np.take_along_axis(scores, some, 1), 1, kind="stable"), 1)


def begin(engine, prompt, states):
    """Empties DFlux's memory and stores the states of the prompt, in the same portions as before."""
    engine.forget(only_helper=True)
    for a, b in portions(len(prompt)):
        engine.store(states[a:b], range(a, b))


def offers_everywhere(engine, prompt, answer, states):
    """DFlux's offer after 1, 2, 3 ... known tokens of the answer."""
    begin(engine, prompt, states)
    n, many = len(prompt), len(answer) - 1
    ids, scores = np.empty((many, GUESSES, TOP), np.int32), np.empty((many, GUESSES, TOP, TOP), np.float32)
    for i in range(many):
        ids[i], scores[i] = engine.guess(answer[i], n + i)
        engine.store(states[n + i:n + i + 1], [n + i])
    return {"ids": ids, "scores": scores}


def offers_with_rejected(engine, prompt, answer, states, rounds):
    """At the start of every round, DFlux's offer if it also gets the states of the guesses that the round before rejected. Two controls:
    - again: once they are taken out, DFlux has to make the guesses of the real round.
    - known: the same if the last 4 states of the text are stored in the same special way as rejected ones, in every fourth such round
      (`tried`). They stand at their usual places, so if the way of storing them works, nothing changes."""
    begin(engine, prompt, states)
    many = len(rounds)
    ids, scores = np.zeros((many, GUESSES, TOP), np.int32), np.zeros((many, GUESSES, TOP, TOP), np.float32)
    used, again, tried, known = np.zeros((4, many), bool)

    def as_usual(r, place):
        offer = engine.guess(answer[r.start - 1], place)
        return [int(offer[0][k][c]) for k, c in enumerate(chain(offer[1]))][:len(r.guess)] == r.guess

    for i, r in enumerate(rounds):
        place, left = len(prompt) + r.start - 1, rounds[i - 1].left if i else ()
        if len(left):
            used[i] = True
            engine.store(left, [place - 1] * len(left), range(place, place + len(left)))
            ids[i], scores[i] = engine.guess(answer[r.start - 1], place)
            engine.undo_helper(place - 1)
            engine.store(states[place - 1:place], [place - 1])
            again[i] = as_usual(r, place)
            if i % 4 == 0 and place > 4:
                last = place - 5  # the last state that stays as it is
                tried[i] = True
                engine.undo_helper(last + 1)
                engine.store(states[last + 1:place], [last] * 4, range(last + 1, place))
                known[i] = as_usual(r, place)
                engine.undo_helper(last)
                engine.store(states[last:place], range(last, place))
        engine.store(states[place:place + r.right + 1], range(place, place + r.right + 1))
    return {"late_ids": ids, "late_scores": scores, "late": used, "again": again, "tried": tried, "known": known}


def read_text(engine, prompt, answer):
    """The states of a finished text."""
    engine.forget()
    text, n = [*prompt, *answer[:-1]], len(prompt)
    states = np.empty((len(text), engine.width), np.float32)
    for a, b in [*portions(n), *((a, min(a + PART, len(text))) for a in range(n, len(text), PART))]:
        states[a:b], _ = engine.read(text[a:b], a, 0)
    return states


def counted(answer, rounds):
    """The same figures as in the finished counts."""
    return {"written_tokens": len(answer), "rounds": len(rounds), "drafted": sum(len(r.guess) for r in rounds),
            "accepted": sum(r.right for r in rounds),
            "accepted_at_least": [sum(r.right >= k for r in rounds) for k in range(1, GUESSES + 1)]}


def usable(count):
    return 1 + count["accepted"] / count["rounds"]


def parting(answer, rounds, ids):
    """Where an answer parts from another one: the number of the first other token, and how far apart the 9B's scores for the two tokens
    were, if it is known. Below about 0.3, rounding alone may have decided."""
    at = old.common(answer, ids)
    for r in rounds:
        if at < len(ids) and r.start <= at <= r.start + r.right:
            row = r.top_ids[at - r.start].tolist()
            if ids[at] in row:
                return at + 1, round(float(r.top_scores[at - r.start][0] - r.top_scores[at - r.start][row.index(ids[at])]), 3)
    return at + 1, None


def differences(answer, rounds, count):
    """What differs from a finished count, as text. Shows no token."""
    found = [f"{k} {v} instead of {count[k]}" for k, v in counted(answer, rounds).items() if v != count[k]]
    if answer != count["token_ids"]:
        at, gap = parting(answer, rounds, count["token_ids"])
        found.append(f"other text from token {at} on, where the 9B's scores for the two tokens are {gap} apart")
    return found


def beside(answer, rounds, count):
    """An answer beside the finished count with the full word table: figures for the report, no verdict."""
    ids, whole = count["token_ids"], len(count["token_ids"]) == count["written_tokens"]
    rest = iter(answer)
    same = answer == ids if whole else all(x in rest for x in ids)  # the server leaves out the tokens of incomplete characters
    line = {"usable": round(usable(counted(answer, rounds)), 4), "usable_in_the_finished_count": round(usable(count), 4), "same_text": same}
    if not same and whole:
        line["first_other_token"], line["scores_apart"] = parting(answer, rounds, ids)
    return line


class Recording:
    """The folder of a recording. What is finished stays finished."""

    def __init__(self, out, settings=SETTINGS):
        self.out, self.file = out, out / "recording.json"
        self.data = {"what": "Counts only, no speeds. The offers are in the .npz files beside this one, which stay on this laptop",
                     "settings": settings, "check": None, "answers": {}, "sessions": []}
        if self.file.exists():
            self.data = json.loads(self.file.read_text("utf-8"))
            if self.data["settings"] != settings:
                raise SystemExit(f"{self.file} was made with other settings: {self.data['settings']}")

    def write(self, name, save):
        """First under another name, so that a crash never leaves half a file."""
        self.out.mkdir(parents=True, exist_ok=True)
        with open(self.out / f"{name}.tmp", "wb") as f:
            save(f)
        os.replace(self.out / f"{name}.tmp", self.out / name)

    def save(self):
        self.write("recording.json", lambda f: f.write(json.dumps(self.data, indent=1).encode()))

    def has(self, name):
        return (self.out / f"{name}.npz").exists()

    def put(self, name, arrays):
        self.write(f"{name}.npz", lambda f: np.savez(f, **arrays))

    def get(self, name):
        with np.load(self.out / f"{name}.npz") as f:
            return dict(f)


def filled(rows, width, fill):
    """Lists of different lengths as one table."""
    return np.array([[*row, *[fill] * (width - len(row))] for row in rows])


def packed(prompt, answer, rounds):
    none = np.full((GUESSES + 1, BEST), -1), np.full((GUESSES + 1, BEST), np.nan)
    tops = [[np.concatenate([x, empty[len(x):]]) for x, empty in zip((r.top_ids, r.top_scores), none)] for r in rounds]
    return {"prompt": np.array(prompt, np.int32), "answer": np.array(answer, np.int32), "start": np.array([r.start for r in rounds], np.int32),
            "guess": filled([r.guess for r in rounds], GUESSES, -1).astype(np.int32), "right": np.array([r.right for r in rounds], np.int32),
            "top_ids": np.array([t[0] for t in tops], np.int32), "top_scores": np.array([t[1] for t in tops], np.float32)}


def record_all(rec, start, plan, strict, counts, ask, stop, rejected=True, six=True):
    """The whole recording. start(size of the 9B, file of DFlux) loads an engine. plan: (prompt, number, tokens). strict, counts: the two
    finished counts by prompt. ask: gives the text of a prompt. stop(): is it time to end? Returns how it ended."""
    plan = sorted(plan, key=lambda p: p[0] not in strict)  # the two prompts of the check come first

    def written(engine, name, number, size):
        prompt = engine.tokenize(ask(name, number))
        if len(prompt) != size:
            raise SystemExit(f"{name}: {len(prompt)} tokens instead of {size}, so this is not the prompt of the finished count")
        return prompt, *write_answer(engine, prompt)

    def finish(engine, name, number, prompt, answer, rounds, states):
        arrays = packed(prompt, answer, rounds) | offers_everywhere(engine, prompt, answer, states)
        if rejected and rec.data["check"]["file"] == "changed copy":
            arrays |= offers_with_rejected(engine, prompt, answer, states, rounds)
        rec.put(name, arrays)
        line = rec.data["answers"][name] = {"number": number, "prompt_tokens": len(prompt), **counted(answer, rounds),
                                            **beside(answer, rounds, counts[name])}
        rec.save()
        print(f"  {name}: {line['rounds']} rounds, {line['usable']:.2f} usable tokens, finished count "
              f"{line['usable_in_the_finished_count']:.2f}, " + ("same text" if line["same_text"] else
              f"other text from token {line.get('first_other_token')} on, scores {line.get('scores_apart')} apart"), flush=True)

    if any(not rec.has(name) for name, *_ in plan):
        done = rec.data["check"]
        for file in [done["file"]] if done and done["passed"] else ("changed copy", "original"):
            try:
                engine = start("4-bit", file)
            except LoadError as e:
                if file == "original":
                    raise
                rec.data.setdefault("all_checks", []).append({"file": file, "passed": False, "differences": "it did not load"})
                print(f"  the changed copy did not load, so the original file is used: {e}", flush=True)
                continue
            if not (done and done["passed"]):
                first = {p[0]: (p, written(engine, *p)) for p in plan if p[0] in strict}
                found = {name: differences(x[1], x[2], strict[name]) for name, (_, x) in first.items()}
                done = rec.data["check"] = {"file": file, "passed": not any(found.values()), "differences": found}
                rec.data.setdefault("all_checks", []).append(done)
                rec.save()
                print(f"  check with the {file}: {'passed, all tokens and counts are the same' if done['passed'] else found}", flush=True)
                if not done["passed"]:
                    engine.close()
                    continue
                for p, x in first.values():
                    finish(engine, *p[:2], *x)
            for p in plan:
                if not rec.has(p[0]):
                    if stop():
                        engine.close()
                        return "stopped"
                    finish(engine, *p[:2], *written(engine, *p))
            engine.close()
            break
        else:
            return "invalid"
    if six and any(not rec.has(f"{name}.6bit") for name, *_ in plan):
        if stop():
            return "stopped"
        engine = start("6-bit", rec.data["check"]["file"])
        if engine is None:
            return "finished, except for the 6-bit part"
        for name, *_ in plan:
            if not rec.has(f"{name}.6bit"):
                if stop():
                    engine.close()
                    return "stopped"
                x = rec.get(name)
                prompt, answer = x["prompt"].tolist(), x["answer"].tolist()
                rec.put(f"{name}.6bit", offers_everywhere(engine, prompt, answer, read_text(engine, prompt, answer)))
                print(f"  {name}: offers from the 6-bit file saved", flush=True)
        engine.close()
    return "finished"


def setting_lines(log):
    """What the engine says about its settings, to compare two logs."""
    return re.findall(r"llama_context: (n_\w+|causal_attn|flash_attn|kv_unified|rs_replay) += (\S+)", log)


def finished_counts():
    """(plan, the two prompts counted with the same file of DFlux, all 20 prompts counted with the full word table)"""
    strict, every = ({a["prompt"]: a for a in json.loads((COUNTS / name).read_text("utf-8"))["answers"]}
                     for name in ("dflux-7-98k.json", "dflux-7-tuning.json"))
    return [(name, a["number"], a["prompt_tokens"]) for name, a in every.items()], strict, every


def record(minutes, rejected, six):
    import bench
    import winsys
    begin, rec, clean = time.monotonic(), Recording(OUT), bench.Sanitizer()
    for name, size in SIZES.items():
        if not (MODELS / name).exists() or (MODELS / name).stat().st_size != size:
            raise SystemExit(f"models\\gguf\\{name} is missing or has another size than {size} bytes")
    if (OUT / "STOP").exists():
        raise SystemExit(f"Not started: there is a file {OUT / 'STOP'}")
    if bench.other_engines():
        raise SystemExit(f"Not started, another engine is running: {bench.other_engines()}")
    copy = MODELS / "dflux-second-position.tmp.gguf"  # models\ is never committed
    session = {"before": old.conditions(winsys), "engines": [], "sha256": {
        x.name: bench.sha256_file(x) for x in (Path(__file__), ROOT / "experiments" / "LEDGER.md", ROOT / "experiments" / "PLAN.md")}}
    lowest = [session["before"]["free_ram_mib"]]

    def guard():
        """Ends the process if RAM gets short or it takes far too long. A lock without its process counts as left over."""
        while True:
            time.sleep(1)
            lowest[0] = min(lowest[0], winsys.memory()["available_mib"])
            if lowest[0] < FLOOR_MIB or time.monotonic() - begin > 60 * (minutes + 10):
                print(f"ENDED: free RAM {lowest[0]:.0f} MiB after {time.monotonic() - begin:.0f} s. What is saved stays valid", flush=True)
                os._exit(3)

    def start(big, file):
        free = winsys.memory()["available_mib"]
        if free < NEEDS_MIB[big]:
            text = f"{free:.0f} MiB of RAM are free, but loading the {big} file needs {NEEDS_MIB[big]}"
            if big == "6-bit":
                print(f"  {text}. Run the same command again later: only this part is missing")
                return None
            raise SystemExit(f"Not started: {text}")
        if file == "changed copy" and not copy.exists():
            changed_copy(MODELS / HELPER, copy)
        engine = Engine(big, copy if file == "changed copy" else MODELS / HELPER)
        buffers, wanted = bench.model_buffers(engine.log()), setting_lines((COUNTS / "dflux-7-98k.engine.log").read_text("utf-8", "replace"))
        other = [f"{' '.join(a)} instead of {' '.join(b)}" for a, b in
                 itertools.zip_longest(setting_lines(engine.log()), wanted, fillvalue=("nothing",)) if a != b]
        session["engines"].append({"file_of_the_9b": BIG[big], "dflux": file, "buffers_mib": buffers, "settings_unlike_the_finished_count": other})
        print(f"loaded the {big} file and DFlux ({file}) after {time.monotonic() - begin:.0f} s: {buffers}"
              + (f". Settings unlike the finished count: {other}" if other else ""), flush=True)
        if buffers.get("Vulkan0", 0) < SIZES[BIG[big]] / 2 ** 20 * 0.8:
            raise SystemExit("The 9B is not on the graphics unit")
        return engine

    def stop():
        return (OUT / "STOP").exists() or time.monotonic() - begin > 60 * minutes

    plan, strict, counts = finished_counts()
    if session["before"]["lid"] == "closed":
        print("The lid is closed, so the chip runs at about 8 W and all of this takes far longer. The counts stay valid")
    with contextlib.ExitStack() as last:
        try:
            last.enter_context(bench.engine_lock(f"Recording of DFlux's rounds (E049-E052), up to {minutes:.0f} minutes"))
        except bench.RunError as e:
            raise SystemExit(f"Not started: {e}") from None
        copy.unlink(missing_ok=True)  # left over from a crash
        last.callback(copy.unlink, missing_ok=True)
        threading.Thread(target=guard, daemon=True).start()
        session["ended"] = "error"
        try:
            session["ended"] = record_all(rec, start, plan, strict, counts, old.question, stop, rejected, six)
        finally:
            session |= {"after": old.conditions(winsys), "seconds": round(time.monotonic() - begin), "peak_ram_mib": old.peak_ram(),
                        "lowest_free_ram_mib": lowest[0]}
            if session["engines"]:
                rec.data["sessions"].append(clean(session))
                rec.save()
    print(f"{session['ended']} after {session['seconds']} s. Free RAM was never below {lowest[0]:.0f} MiB")
    if session["ended"] == "invalid":
        raise SystemExit("The two prompts of the check did not come out as in the finished count. So nothing was recorded, and nothing counts")
    print("Next: python -I -B research\\record_rounds.py evaluate" if session["ended"] != "stopped" else "The same command goes on from here")


# ---------------------------------------------------------------- the evaluation

class Answer:
    """How many guesses would have been right, at every place of a recorded answer, for every way to pick them."""

    def __init__(self, x, six=None):
        self.text, self.starts = x["answer"].tolist(), x["start"].tolist()
        self.right = {"now": [], "branches": [], "path": []}
        for i, (ids, scores) in enumerate(zip(x["ids"], x["scores"])):
            real, odds = located(ids, self.after(i + 1)), softmax(scores)
            self.right["now"].append(right_in_path(chain(scores), real))
            self.right["branches"].append(right_in_branches(branches(odds), real))
            self.right["path"].append(right_in_path(best_path(odds), real))
        if six:
            self.right["6-bit"] = [right_in_path(chain(s), located(ids, self.after(i + 1))) for i, (ids, s) in enumerate(zip(six["ids"], six["scores"]))]
        guesses = [[int(x["ids"][s - 1][k][c]) for k, c in enumerate(chain(x["scores"][s - 1]))] for s in self.starts]
        real = [[g for g in row if g >= 0] for row in x["guess"].tolist()]
        self.same_guesses = [a[:len(b)] == b for a, b in zip(guesses, real)]
        whole = [r + 1 for s, r in zip(self.starts, x["right"].tolist()) if s + GUESSES <= len(self.text)]
        self.real = sum(whole), len(whole)
        self.rejected, self.again, self.known = None, [], []
        if "late" in x:
            with_them = [right_in_path(chain(s), located(ids, self.after(at))) if used else self.right["now"][at - 1]
                         for at, used, ids, s in zip(self.starts, x["late"], x["late_ids"], x["late_scores"])]
            self.rejected = sum(1 + r for r in with_them), sum(1 + self.right["now"][at - 1] for at in self.starts)
            self.again, self.known = x["again"][x["late"]].tolist(), x["known"][x["tried"]].tolist()

    def after(self, known):
        """The next 7 tokens of the real answer, when `known` tokens are there already."""
        return self.text[known:known + GUESSES]

    def replay(self, way):
        """(tokens, rounds) if every round starts where the one before ended. Only rounds that lie completely inside the answer count."""
        at, rounds = 1, 0
        while at + GUESSES <= len(self.text):
            at, rounds = at + self.right[way][at - 1] + 1, rounds + 1
        return at - 1, rounds

    def same_starts(self, way):
        """Usable tokens per round with the formula of E015: the rounds start where the real ones did, and cut-off rounds count too."""
        return 1 + statistics.mean(self.right[way][at - 1] for at in self.starts)


def kind(name):
    return name.split("-")[0]


def per_round(pairs):
    pairs = list(pairs)
    return sum(a for a, _ in pairs) / sum(b for _, b in pairs)


def luck(gains, times=4000):
    """90% range of the median if other prompts of the same sort had been drawn (bootstrap)."""
    rnd = random.Random(1)
    many = sorted(statistics.median(rnd.choices(gains, k=len(gains))) for _ in range(times))
    return [many[times // 20], many[-times // 20 - 1]]


def judge(gains, limit, by_type=None, most_lost=None):
    """A test against its limit. gains: prompt -> gain. by_type: type -> gain of all its rounds together."""
    middle = statistics.median(gains.values())
    losers = [t for t, g in (by_type or {}).items() if most_lost is not None and g < -most_lost - 1e-12]
    return {"median": middle, "range_90": luck(list(gains.values())), "limit": limit, "passed": middle >= limit - 1e-12 and not losers,
            "types_that_lose_too_much": losers, "by_type": by_type, "gains": gains}


def evaluate(out, prompts=20):
    rec = Recording(out)
    names = [n for n in rec.data["answers"] if rec.has(n)]
    if not names or not rec.data["check"]["passed"]:
        raise SystemExit("There is no valid recording yet")
    answers = {n: Answer(rec.get(n), rec.get(f"{n}.6bit") if rec.has(f"{n}.6bit") else None) for n in names}
    replay = {way: {n: a.replay(way) for n, a in answers.items() if way in a.right} for way in ("now", "branches", "path", "6-bit")}
    replayed = {n: per_round([x]) for n, x in replay["now"].items()}
    lines, types = rec.data["answers"], [t for t in TYPES if any(kind(n) == t for n in names)]
    now = {n: lines[n]["usable"] for n in names}  # as in E042: all rounds of the engine, also those that the end of an answer cuts off

    def of_type(pairs, t):
        return per_round(x for n, x in pairs.items() if kind(n) == t)

    def gains(way, cost=1.0):
        return {n: per_round([x]) / replayed[n] / cost - 1 for n, x in replay[way].items()}

    def type_gains(way):
        return {t: of_type(replay[way], t) / of_type(replay["now"], t) - 1 for t in types}

    # is the recording sound?
    ours, theirs = (statistics.median(lines[n][k] for n in names) for k in ("usable", "usable_in_the_finished_count"))
    same = statistics.mean(x for a in answers.values() for x in a.same_guesses)
    real, again_real = statistics.median(per_round([a.real]) for a in answers.values()), statistics.median(replayed.values())
    again, known = [x for a in answers.values() for x in a.again], [x for a in answers.values() for x in a.known]
    controls = {"prompts": [len(names), len(names) == prompts],
                "median usable tokens here and in the finished count": [ours, theirs, abs(ours / theirs - 1) <= 0.02],
                "share of real rounds with the same guesses in the saved offers": [same, same >= 0.95],
                "median of the real rounds and of their replay": [real, again_real, abs(again_real / real - 1) <= 0.02]}
    sound = all(x[-1] for x in controls.values())
    cost = (ROUND_MS + BRANCH_MS) / ROUND_MS
    result = {"what": "Counted on the recording. Every speed is calculated, for this laptop with one RAM stick", "made": f"{dt.datetime.now():%Y-%m-%d %H:%M}",
              "controls": controls, "sound": sound, "same_text_as_the_finished_count": sum(lines[n]["same_text"] for n in names),
              "usable_now": {"median": statistics.median(now.values()), "by_prompt": now, "by_type": {
                  t: 1 + per_round((lines[n]["accepted"], lines[n]["rounds"]) for n in names if kind(n) == t) for t in types}},
              "tests": {}}
    prose = {n: g for n, g in gains("branches", cost).items() if kind(n) in PROSE}
    if prose:
        test = result["tests"]["E049"] = judge(prose, 0.10, {t: (1 + g) / cost - 1 for t, g in type_gains("branches").items()})
        everything = gains("branches", cost)
        more = {n: now[n] * (1 + g) for n, g in gains("branches").items()}  # today's figure, raised by what the replay gains
        starts = {n: a.same_starts("branches") / a.same_starts("now") / cost - 1 for n, a in answers.items()}
        test |= {"idea": "Branches with DFlux, after 5 ms per round, median of the 12 prose prompts", "enough": len(prose) == prompts * 3 // 5,
                 "median_all": statistics.median(everything.values()), "gains_all": everything,
                 "formula_of_E015": {"prose": statistics.median(g for n, g in starts.items() if kind(n) in PROSE), "all": statistics.median(starts.values())},
                 "usable_with_branches": statistics.median(more.values()),
                 "speedup": {k: [statistics.median(now.values()) * token / ms, statistics.median(more.values()) * token / (ms + BRANCH_MS)]
                             for k, (token, ms) in SPEEDS.items()}}
    if again:
        pairs = {n: a.rejected for n, a in answers.items() if a.rejected}
        test = result["tests"]["E050"] = judge({n: a / b - 1 for n, (a, b) in pairs.items()}, 0.03, {t: of_type(pairs, t) - 1 for t in types}, 0.02)
        shares = [statistics.mean(x or [0]) for x in (again, known)]
        test |= {"idea": "Rejected states for one more round, untrained", "enough": len(pairs) == prompts and min(shares) >= 0.95,
                 "rounds_with_rejected_states": len(again), "same_guesses_after_removing_them": shares[0],
                 "rounds_with_known_states_stored_in_the_same_way": len(known), "same_guesses_with_them": shares[1]}
    result["tests"]["E051"] = judge(gains("path"), 0.01, type_gains("path"), 0.01) | {
        "idea": "The best path as a whole instead of step by step", "enough": len(names) == prompts}
    if len(replay["6-bit"]) == len(names):
        result["tests"]["E052"] = judge(gains("6-bit"), 0.04, type_gains("6-bit")) | {
            "idea": "States of the 6-bit file: the most that a correction for the 4-bit file could win", "enough": len(names) == prompts}
    return result


def show(result):
    def pct(x):
        return f"{100 * x:+.1f}%"

    print("Is the recording sound?")
    for name, (*values, passed) in result["controls"].items():
        print(f"  {'yes' if passed else 'NO '}  {name}: {', '.join(f'{v:.3f}' if isinstance(v, float) else str(v) for v in values)}")
    now, tests = result["usable_now"], result["tests"]
    print(f"\nUsable tokens per round now, and the change with each idea (E049: after {BRANCH_MS} ms of extra time per round)\n")
    print("| prompt | now | " + " | ".join(tests) + " |\n|---|---|" + "---|" * len(tests))
    for n, u in now["by_prompt"].items():
        print(f"| {n} | {u:.2f} | " + " | ".join(pct(g[n]) if n in (g := t.get("gains_all", t["gains"])) else "" for t in tests.values()) + " |")
    for t, u in now["by_type"].items():
        print(f"| all {t} | {u:.2f} | " + " | ".join(pct(x["by_type"][t]) for x in tests.values()) + " |")
    print()
    for name, t in tests.items():
        word = "NOT VALID, see above" if not result["sound"] else "OPEN, prompts or checks are missing" if not t["enough"] else "PASSED" if t["passed"] else "MISSED"
        print(f"{name} {word}. {t['idea']}: {pct(t['median'])} (90% range {pct(t['range_90'][0])} to {pct(t['range_90'][1])}), limit {pct(t['limit'])}"
              + (f", loses too much on {', '.join(t['types_that_lose_too_much'])}" if t["types_that_lose_too_much"] else ""))
    if "E049" in tests:
        t = tests["E049"]
        print(f"  E049 at the median of all prompts: {pct(t['median_all'])}. With the formula of E015: {pct(t['formula_of_E015']['prose'])} for prose, "
              f"{pct(t['formula_of_E015']['all'])} for all")
        print(f"  Usable tokens at the median: {now['median']:.2f} now, {t['usable_with_branches']:.2f} with branches")
        for k, (a, b) in t["speedup"].items():
            print(f"  Median speedup, calculated, {k}: {a:.2f}x now, {b:.2f}x with branches")
    if "E050" in tests:
        t = tests["E050"]
        print(f"  E050, controls: DFlux has to make its usual guesses in 95% of the cases. After removing the rejected states: "
              f"{t['same_guesses_after_removing_them']:.1%}. With known states stored in the same way: {t['same_guesses_with_them']:.1%}")
    else:
        print("E050 NOT COUNTED: the recording has no offers with rejected states")
    if "E052" not in tests:
        print("E052 NOT COUNTED YET: the 6-bit part is missing")


# ---------------------------------------------------------------- self-test

WORDS, END = 400, 0  # of the made-up language


def next_word(text):
    """The made-up 9B: its next token depends on the whole text before it."""
    return zlib.crc32(np.array(text, np.int32).tobytes()) % WORDS


@functools.cache
def made_up_offer(text, perfect=False):
    """The made-up DFlux: about 7 of 10 first choices are right."""
    text, ids, tables = list(text), [], []
    for k in range(GUESSES):
        true = next_word(text)
        rng = np.random.default_rng([k, true, len(text)])
        others = rng.permutation(WORDS)
        others = others[others != true][:TOP]
        spot = int(rng.integers(TOP))
        others[spot] = true
        table = rng.normal(size=(TOP, TOP))
        table[:, spot] += 9 if perfect or rng.random() < 0.7 else 0.5
        ids.append(others)
        tables.append(np.tile(table[0], (TOP, 1)) if k == 0 else table)
        text.append(true)
    return np.array(ids, np.int32), np.array(tables, np.float32)


class Pretend:
    """Stands in for the engine. It knows the text only from the states that it was given. So a wrong state, a wrong place or something not
    removed fails here at once, or changes the counts."""
    width = 2  # a made-up state: the number of a text up to this token, and whether it comes from the 6-bit file
    texts, numbers, before = [()], {(): 0}, [None]  # before: the number of the same text without its last token

    def __init__(self, big, broken=False, blind=False):
        """broken: guesses badly. blind: does not see states whose place differs from their order, so the way to store rejected ones fails."""
        self.big, self.broken, self.blind, self.read_so_far, self.rows, self.open = big, broken, blind, [], [], True

    def tokenize(self, text):
        return [zlib.crc32(x.encode()) % (WORDS - 1) + 1 for x in text.split()]

    def is_end(self, token):
        return token == END

    def read(self, tokens, first, scored):
        assert self.open and first == len(self.read_so_far) and len(tokens) <= 2048 and scored <= GUESSES + 1
        states, scores = [], []
        for i, token in enumerate(tokens):
            self.read_so_far.append(int(token))
            text = tuple(self.read_so_far)
            if text not in self.numbers:
                self.numbers[text] = len(self.texts)
                self.texts.append(text)
                self.before.append(self.numbers[text[:-1]])
            states.append((self.numbers[text], self.big == "6-bit"))
            if i >= len(tokens) - scored:
                row = np.random.default_rng(self.numbers[text]).normal(size=WORDS)
                row[next_word(text)] += 20
                scores.append(row)
        return np.array(states, np.float32), np.array(scores, np.float32)

    def store(self, states, order, places=None):
        for state, at, place in zip(states, order, order if places is None else places, strict=True):
            assert not self.rows or at >= max(r[0] for r in self.rows), "an earlier place than the memory holds"
            self.rows.append((at, place, int(state[0]), bool(state[1])))

    def guess(self, last, first):
        assert max(r[0] for r in self.rows) < first, "a place that the memory holds already"
        usual, late = sorted((r for r in self.rows if r[1] < first), key=lambda r: r[1]), [r for r in self.rows if r[1] >= first]
        wanted, number = [], usual[-1][2]
        text = self.texts[number]
        while number:
            wanted.append(number)
            number = self.before[number]
        assert [(r[1], r[2]) for r in usual] == list(enumerate(reversed(wanted))) and len(text) == first, "not the states of the text"
        if late:  # they belong to the guesses after the last right one, and the first of them was wrong
            assert [r[:2] for r in late] == [(first - 1, first + i) for i in range(len(late))], "rejected states at the wrong place"
            assert all((x := self.texts[r[2]])[:first] == text and x[first] != last and len(x) == r[1] + 1 for r in late), "not the rejected states"
        ids, scores = made_up_offer((*text, int(last)), usual[0][3] or bool(late) and first % 2 == 0)
        return ids, -scores if self.broken or self.blind and any(r[0] != r[1] for r in usual) else scores

    def undo_helper(self, place):
        self.rows = [r for r in self.rows if r[0] < place]

    def undo(self, place):
        assert 0 <= len(self.read_so_far) - place <= GUESSES, "the 9B can take back 7 tokens at most"
        del self.read_so_far[place:]
        self.undo_helper(place)

    def forget(self, only_helper=False):
        self.rows = []
        if not only_helper:
            self.read_so_far = []

    def close(self):
        self.open = False


def expected(prompt):
    """What the recording has to find, worked out directly from the made-up models, without any memory."""
    answer = [next_word(prompt)]
    while answer[-1] != END and len(answer) < LIMIT:
        answer.append(next_word([*prompt, *answer]))
    longer, rounds, start = list(answer), [], 1
    while len(longer) < len(answer) + GUESSES:
        longer.append(next_word([*prompt, *longer]))
    while start < len(answer) and min(GUESSES, LIMIT - start - 1) > 0:
        ids, scores = made_up_offer((*prompt, *answer[:start]))
        guess, before = [], 0
        for k in range(GUESSES):
            before = max(range(TOP), key=lambda c: scores[k][before][c])
            guess.append(int(ids[k][before]))
        guess = guess[:LIMIT - start - 1]
        right = 0
        while right < len(guess) and guess[right] == longer[start + right]:
            right += 1
        rounds.append((start, guess, right))
        start += right + 1
    return answer, rounds


def as_count(prompt):
    """A finished count of the made-up models, in the form of dflux-7-98k.json."""
    answer, rounds = expected(prompt)
    return {"token_ids": answer, "written_tokens": len(answer), "prompt_tokens": len(prompt), "rounds": len(rounds),
            "drafted": sum(len(g) for _, g, _ in rounds), "accepted": sum(r for *_, r in rounds),
            "accepted_at_least": [sum(r >= k for *_, r in rounds) for k in range(1, 8)]}


def check(work):
    work.mkdir(parents=True, exist_ok=True)
    for path in work.glob("check-*"):
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    rng = np.random.default_rng(1)

    # the parts that touch the real files, without starting an engine
    import bench
    import winsys
    for module, names in ((bench, "tagged load_prompt engine_lock other_engines model_buffers Sanitizer RunError sha256_file"),
                          (winsys, "memory laptop on_ac Counters")):
        assert all(hasattr(module, n) for n in names.split()), "the harness no longer offers what this script uses"
    old.library()
    plan, strict, counts = finished_counts()
    assert len(plan) == 20 and collections.Counter(kind(p[0]) for p in plan) == dict.fromkeys(TYPES, 4) and set(strict) == {"factual", "creative"}
    assert all(len(strict[n]["token_ids"]) == strict[n]["written_tokens"] == LIMIT for n in strict), "the strict check needs whole answers"
    assert abs(statistics.median(usable(c) for c in counts.values()) - 3.592) < 0.001
    lines = setting_lines((COUNTS / "dflux-7-98k.engine.log").read_text("utf-8", "replace"))
    assert dict(lines[:len(lines) // 2])["n_rs_seq"] == "7" and dict(lines[len(lines) // 2:])["n_rs_seq"] == "0", lines
    key = b"dflash.rope.dimension_sections"
    small = b"GGUF" + bytes(50) + struct.pack("<Q", len(key)) + key + struct.pack("<IIQ4i", 9, 5, 4, 128, 0, 0, 0) + bytes(range(99))
    (work / "check-small.gguf").write_bytes(small)
    changed_copy(work / "check-small.gguf", work / "check-copy.gguf")
    copy = (work / "check-copy.gguf").read_bytes()
    assert copy == small.replace(struct.pack("<4i", 128, 0, 0, 0), struct.pack("<4i", 0, 128, 0, 0)) != small, "changed copy"
    print("harness, official DLLs, finished counts, changed copy: ok")

    # picking guesses, against trying everything
    for _ in range(200):
        odds = softmax(2 * rng.normal(size=(4, 3, 3)))
        every = {path: np.cumprod([odds[k][path[k - 1] if k else 0][c] for k, c in enumerate(path)])
                 for path in itertools.product(range(3), repeat=4)}
        assert best_path(odds) == list(max(every, key=lambda p: every[p].sum())), "best path"
        nodes = {path[:k + 1]: p[k] for path, p in every.items() for k in range(4)}
        assert branches(odds, 5) == set(sorted(nodes, key=lambda x: -nodes[x])[:5]), "branches"
    scores = rng.normal(size=(8, 6000)).astype(np.float32)
    assert (top(scores) == np.argsort(-scores, 1)[:, :BEST]).all(), "top"
    assert [portions(n) for n in (4, 87, 136, 940)] == [[(0, 4)], [(0, 83), (83, 87)], [(0, 4), (4, 132), (132, 136)],
                                                        [(0, 808), (808, 936), (936, 940)]], "portions"
    print("best path, branches, portions: ok")

    # the recording, against the made-up models themselves
    words = "one two three four five six seven eight nine ten".split()
    names = [t if k == 1 else f"{t}-{k}" for k in range(1, 5) for t in TYPES]
    texts = {n: " ".join(words[(i * i + j * (i + 3)) % 10] for j in range(2 + 9 * i)) for i, n in enumerate(names)}
    prompts = {n: Pretend("4-bit").tokenize(t) for n, t in texts.items()}
    made = {n: as_count(p) for n, p in prompts.items()}
    plan, strict, started = [(n, i, len(prompts[n])) for i, n in enumerate(names)], {n: made[n] for n in ("factual", "creative")}, []

    def run(folder, stop=lambda: False, bad=(), blind=False, counts=strict, **more):
        def start(big, file):
            started.append((big, file))
            return Pretend(big, file in bad, blind)
        rec = Recording(work / folder)
        return rec, record_all(rec, start, plan, counts, made, lambda n, _: texts[n], stop, **more)

    with contextlib.redirect_stdout(None):
        rec, ended = run("check-whole")
        assert ended == "finished" and started == [("4-bit", "changed copy"), ("6-bit", "changed copy")], (ended, started)
        for n in names:
            x, (answer, rounds) = rec.get(n), expected(prompts[n])
            assert x["prompt"].tolist() == prompts[n] and x["answer"].tolist() == answer, "answer"
            assert [(s, [t for t in g if t >= 0], r) for s, g, r in zip(x["start"].tolist(), x["guess"].tolist(), x["right"].tolist())] == rounds
            for i in range(len(answer) - 1):
                ids, scores = made_up_offer((*prompts[n], *answer[:i + 1]))
                assert (x["ids"][i] == ids).all() and (x["scores"][i] == scores).all(), "offers"
            late = [i > 0 and rounds[i - 1][2] < len(rounds[i - 1][1]) for i in range(len(rounds))]
            assert x["late"].tolist() == late and x["again"].tolist() == late, "offers with rejected states"
            tried = [late[i] and i % 4 == 0 and len(prompts[n]) + rounds[i][0] > 5 for i in range(len(rounds))]
            assert x["tried"].tolist() == tried and x["known"].tolist() == tried, "known states stored in the same way"
        assert rec.data["answers"]["code"]["same_text"] and all(len(made[n]["token_ids"]) > 1 for n in names)

        # stopped after one or two prompts, and started again each time
        for turn in range(60):
            calls = itertools.count()
            part, ended = run("check-parts", lambda: next(calls) > 1)
            if ended == "finished":
                break
            assert ended == "stopped"
        assert turn > 25 and all((part.get(n)[k] == rec.get(n)[k]).all() for n in names for k in ("answer", "ids", "scores", "late_ids", "again"))
        assert all((part.get(f"{n}.6bit")["scores"] == rec.get(f"{n}.6bit")["scores"]).all() for n in names), "resuming"

        # a copy that does not work, a count that does not fit, and leaving parts out
        plain, ended = run("check-original", bad=("changed copy",))
        assert ended == "finished" and plain.data["check"]["file"] == "original" and "late" not in plain.get("code")
        assert plain.data["all_checks"][0]["differences"]["factual"], "the first check has to say what differs"
        for key, value in (("accepted", 3), ("token_ids", [5] * 9)):
            wrong, ended = run(f"check-{key}", counts=strict | {"creative": strict["creative"] | {key: value}})
            assert ended == "invalid" and not wrong.data["answers"] and not list(wrong.out.glob("*.npz")), "an invalid recording saves nothing"
            assert [bool(x) for x in wrong.data["check"]["differences"].values()] == [False, True], "what differs"
        blind, ended = run("check-blind", blind=True, six=False)
        result = evaluate(blind.out)
        assert ended == "finished" and result["sound"] and result["tests"]["E049"]["enough"] and not result["tests"]["E050"]["enough"], "a trick that fails"
        short, ended = run("check-short", rejected=False, six=False)
        assert ended == "finished" and "late" not in short.get("code") and not short.has("code.6bit")
    print(f"recording, stopping and going on ({turn} stops), refusing: ok")

    # the evaluation of this recording, against counting by hand
    result = evaluate(work / "check-whole")
    assert result["sound"] and set(result["tests"]) == {"E049", "E050", "E051", "E052"} and all(t["enough"] for t in result["tests"].values()), result["controls"]
    for n in names:
        answer, rounds = expected(prompts[n])
        whole = [r + 1 for s, _, r in rounds if s + 7 <= len(answer)]
        today = sum(whole) / len(whole)
        both = [[], []]
        for i, (s, guess, right) in enumerate(rounds):
            real = answer[s:s + 7]
            plain = min(right, len(real)) if len(guess) == 7 else next((k for k, (a, b) in enumerate(zip(offer_path([*prompts[n], *answer[:s]]), real)) if a != b), len(real))
            perfect = i > 0 and rounds[i - 1][2] < len(rounds[i - 1][1]) and (len(prompts[n]) + s - 1) % 2 == 0
            both[0].append(1 + (len(real) if perfect else plain))
            both[1].append(1 + plain)
        assert abs(result["tests"]["E050"]["gains"][n] - (sum(both[0]) / sum(both[1]) - 1)) < 1e-9, "rejected states"
        assert abs((1 + result["tests"]["E052"]["gains"][n]) * today - 8) < 1e-9, "perfect offers bring 8 usable tokens in every round"
        assert abs(result["usable_now"]["by_prompt"][n] - 1 - sum(r for *_, r in rounds) / len(rounds)) < 1e-4, "today's figure"
    print("evaluation of the recording: ok")

    # made-up offers whose result can be worked out on paper
    def paper(folder, first, second, hard, dead_end=False):
        """Every token is the helper's first choice, except every `hard`-th one, which is its second. All answers have 256 tokens."""
        shutil.copytree(work / "check-whole", work / folder)
        rec, m = Recording(work / folder), LIMIT
        for n in names:
            text = np.arange(1000, 1000 + m, dtype=np.int32)
            ids = np.tile(np.arange(TOP, dtype=np.int32), (m - 1, 7, 1))  # candidates 0 to 15 are never right ...
            scores = np.full((m - 1, 7, TOP, TOP), np.log((1 - first - second) / 14), np.float32)
            scores[..., 0], scores[..., 1] = np.log(first), np.log(second)
            if dead_end:  # after the first choice everything is equally likely, after the second the way is clear
                scores[:, 1:, 0] = np.log(1 / TOP)
                scores[:, 1:, 1] = np.log(0.1 / 15)
                scores[:, 1:, 1, 1] = np.log(0.9)
            for i in range(m - 1):
                for k in range(min(7, m - 1 - i)):
                    ids[i, k, 1 if dead_end or (i + 1 + k) % hard == 0 else 0] = text[i + 1 + k]  # ... except this one
            step = 1 if dead_end else hard
            start = np.arange(1, m - 1, step)
            guess = np.array([[ids[s - 1, k, 0] for k in range(7)] for s in start])
            for row, s in zip(guess, start):
                row[max(0, m - s - 1):] = -1
            rec.put(n, {"prompt": text[:9], "answer": text, "start": start, "guess": guess, "right": np.full(len(start), step - 1),
                        "ids": ids, "scores": scores})
            rec.data["answers"][n] |= {"usable": float(step), "usable_in_the_finished_count": float(step),
                                       "accepted": (step - 1) * len(start), "rounds": len(start)}
            (rec.out / f"{n}.6bit.npz").unlink()
        rec.save()
        return evaluate(work / folder)

    cost = 249 / 244
    result = paper("check-paper-1", 0.5, 0.45, 2)  # today 1 right guess per round, with branches first-second or second-first: always 2
    t = result["tests"]["E049"]
    assert result["sound"] and t["passed"] and t["enough"] and set(result["tests"]) == {"E049", "E051"}, result
    assert abs(result["usable_now"]["median"] - 2) < 1e-9 and abs(t["median"] - (3 / 2 / cost - 1)) < 1e-9 and abs(t["median_all"] - t["median"]) < 1e-9
    assert abs(t["speedup"]["continuous writing"][1] - 3 * 205 / 288) < 1e-9 and not result["tests"]["E051"]["passed"]
    result = paper("check-paper-2", 0.9, 0.05, 2)  # so sure of its first choices that no second one gets a place
    assert abs(result["tests"]["E049"]["median"] - (1 / cost - 1)) < 1e-9 and not result["tests"]["E049"]["passed"]
    result = paper("check-paper-3", 0.5, 0.4, 2, dead_end=True)  # today 0 right guesses, along the best path all 7
    assert abs(result["tests"]["E051"]["median"] - 7) < 1e-9 and result["tests"]["E051"]["passed"] and result["usable_now"]["median"] == 1

    def shown():
        with contextlib.redirect_stdout(io.StringIO()) as text:
            show(result)
        return text.getvalue()
    assert "E051 PASSED" in shown() and "E050 NOT COUNTED" in shown() and "NO " not in shown().split("\n\n")[0]
    result["tests"]["E050"] = evaluate(work / "check-blind")["tests"]["E050"]
    assert "E050 OPEN" in shown() and "stored in the same way: 0.0%" in shown()
    del result["tests"]["E050"]
    result["tests"]["E051"]["enough"] = False
    assert "E051 OPEN" in shown()
    rec = Recording(work / "check-paper-3")
    for n in names:
        rec.data["answers"][n]["usable_in_the_finished_count"] = 1.03  # 3% more than recorded here, where 2% are allowed
    rec.save()
    result = evaluate(rec.out)
    assert not result["sound"] and "E049 NOT VALID" in shown() and "PASSED" not in shown(), "a recording that does not fit the finished count"

    # limits, just reached and just missed
    even = {str(i): g for i, g in enumerate([0.0, 0.1, 0.5])}
    assert judge(even, 0.10)["passed"] and not judge(even | {"1": 0.0999}, 0.10)["passed"]
    assert judge(even, 0.03, {"code": -0.02}, 0.02)["passed"] and not judge(even, 0.03, {"code": -0.0201}, 0.02)["passed"]
    assert judge(even, 0.03, {"code": -0.5})["passed"] and judge(even, 0.03)["range_90"] == [0.0, 0.5]
    print("results worked out on paper, limits: ok")
    for path in work.glob("check-*"):
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    print(f"all checks passed, at most {old.peak_ram()} MiB of RAM")


def offer_path(text):
    ids, scores = made_up_offer(tuple(text))
    return [int(ids[k][c]) for k, c in enumerate(chain(scores))]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("check", "record", "evaluate"))
    p.add_argument("--work", type=Path, help="check: folder for temporary files")
    p.add_argument("--minutes", type=float, default=45, help="record: start no further prompt after this time")
    p.add_argument("--without", nargs="*", choices=("rejected", "6-bit"), default=[],
                   help="record: leave out the offers with rejected states (E050) or the 6-bit part (E052)")
    a = p.parse_args()
    if a.step == "check":
        if not a.work:
            p.error("check needs --work")
        check(a.work)
    elif a.step == "record":
        record(a.minutes, "rejected" not in a.without, "6-bit" not in a.without)
    else:
        result = evaluate(OUT)
        (OUT / "evaluation.json").write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
        show(result)


if __name__ == "__main__":
    main()
