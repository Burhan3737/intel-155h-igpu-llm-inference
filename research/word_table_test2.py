r"""Test E046 of idea N10: does the small copy of the 9B's word table still find the best token on new texts, and does it save enough time?
Form, texts, limits and prediction were fixed before any result: experiments\LEDGER.md, row E046. Method: research\word-table.md

The whole test, for a break between benchmark runs:
    python -I -B research\word_table_test2.py break --work DIR   asks nothing, holds the engine lock all the time, and ends by itself
                                                                 after 25 minutes at the latest, or after --minutes N. The lid has to
                                                                 be open and the charger connected
    python -I -B research\word_table_test2.py stop               ends it within seconds, from anywhere. Finished steps are kept: the
                                                                 same break command goes on after them

Its steps. Each can also run alone, in this order and with the same DIR:
    fit      makes the small copy. Processor only, can be done beforehand
    engine   reads and answers the texts with the official engine, under 5 minutes. Nothing else may run beside it
    count    counts the lost tokens. Processor only
    judge    times the processor's steps and compares everything with the limits. Nothing else may run beside it

DIR takes about 1.5 GB of temporary files. The result is results\word-table\e046.json, which holds no text of any prompt or answer. The
engine needs about 9 GB of RAM, the other steps stay below 8 GB. Needs numpy and scipy, like word_table_test.py, whose parts it uses.
word_table_test2_check.py tests this script with made-up data, without the engine.

The form that is tested. A final state is the 4,096 numbers that the 9B multiplies with its word table (tensor output.weight):
1. The graphics unit gives all 248,320 tokens a rough score, with a small copy of the table that has 1,024 columns.
2. The processor keeps the best 8,192 tokens and adds the scores of 1,024 further columns.
3. It keeps the best 512 of them and scores these exactly, with the original rows. The best 16 are then scored once more, because the
   engine's library rounds the state to 8 bits and would otherwise decide near-ties at random.
A miss is a state whose truly best token is not among the 512. It is a hard miss if that token is better by more than 0.32 than the best
one found.
"""
import argparse
import ctypes as C
import datetime as dt
import hashlib
import itertools
import json
import os
import random
import signal
import statistics
import struct
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_test as old  # noqa: E402  (before numpy, because it sets the number of numpy's threads)

import bench  # noqa: E402
import numpy as np  # noqa: E402
import winsys  # noqa: E402
from trim_mtp import BLOCKS  # noqa: E402

FIRST, ALL = 1024, 2048               # columns of the small copy: on the graphics unit, and together with the processor's
FORM, NARROW = (8192, 512), (4096, 256)  # candidates after step 2 and step 3. NARROW was seen in E033 and is counted for information only
LEAST, WANTED, ROOM = 13000, 14000, 20000  # positions that are needed, that are aimed at, and the most that fit
ANSWER = 256                          # tokens per answer, at most
READ_S, EMERGENCY = 268, 295          # seconds after the start: the end of all reading, and the end of the process
SAVES, OTHER = 13, 0.3                # ms: the limit, and an allowance for what is not measured here, such as copying the state
BUSY = 5                              # percent of the processor. Times do not count if other programs use more
SETUPS = ("no scores", "word table", "word table and small copy")
NAME = "Word table test (E046)"
STEPS = ("fit", "engine", "count", "judge")
FREE_MIB, ENGINE_MIB = 8000, 12000    # free RAM that a step needs at its start, and the step engine
LONGEST = 25                          # minutes until a break ends at the latest
REQUEST = "STOP"                      # while a file with this name lies in results\word-table\, a running break ends and none starts
KEPT = "Finished steps are kept, and the same command goes on after them"
DIM, TWICE, I, P = old.DIM, old.TWICE, old.I, old.P

old.FUNCTIONS += [("llama_memory_seq_cp", None, P, I, I, I, I), ("llama_memory_seq_rm", C.c_bool, P, I, I, I),
                  ("llama_vocab_is_eog", C.c_bool, P, I)]


# ---------------------------------------------------------------- the texts

# The reserves of the draw in research\prompt-selection.md, section 6: places 7 to 10 of each type, as source ID and start of the hash
RESERVES = {
    "code": ((124, "bac1a4969c0866a8"), (130, "2e1a930eb124ff2d"), (129, "7fceced6841ad784"), (121, "d9e275c61c8ffe1b")),
    "factual": ((154, "1acd207172b045e6"), (149, "eb39bfc7be4a7d87"), (156, "9139a8bdcce55bfc"), (158, "be78684bcbf3213f")),
    "summary": ((256, "a9b72181a7c81c69"), (266, "24256927e39313d1"), (258, "400877754f8950b7"), (270, "eb93ae4e3ba7b918")),
    "creative": ((91, "c66b87f5ded4e502"), (97, "f41208b96e1d6d10"), (84, "1bf5e5354ff6ff5a"), (83, "f895fbbe89c6ce02")),
    "reasoning": ((108, "80b046c84757cf41"), (414, "b8eb18cb5744c69f"), (439, "99719b2d3925897a"), (434, "dfd6ec073613b074")),
}
MORE = ("extraction", "rag")  # categories that no prompt of ours comes from
TAKEN = {122, 125, 127, 148, 151, 147, 278, 246, 311, 100, 82, 93, 475, 449, 423,  # places 1 to 3, for tuning. E033 has read them
         123, 126, 128, 160, 159, 150, 257, 264, 269, 90, 88, 94, 405, 456, 107}   # places 4 to 6, held out. Never read here
FORMS = (old.CHAT, "<|im_start|>user\n{}<|im_end|>\n<|im_start|>assistant\n<think>\n")  # thinking off, thinking on


def chosen():
    """The 20 reserve prompts, and the texts that are read if time is left. Each as (type, source ID, text), in a fixed order."""
    import select_prompts
    rows = select_prompts.read_source()  # refuses any other version of the file
    draw = random.Random(select_prompts.SEED)
    number = {r["question_id"]: draw.random() for r in rows}  # the same draw as for our prompts
    texts = {r["question_id"]: (r["category"], r["turns"][0].strip()) for r in sorted(rows, key=lambda r: number[r["question_id"]])}
    prompts = []
    for place in range(4):
        for kind, group in RESERVES.items():
            source, digest = group[place]
            text = texts[source][1]
            if source in TAKEN or not hashlib.sha256((text + "\n").encode()).hexdigest().startswith(digest):
                raise SystemExit(f"Source {source} is not the reserve prompt that was drawn")
            prompts.append((kind, source, text))
    groups = [[(kind, source, text) for source, (category, text) in texts.items() if category == kind] for kind in MORE]
    more = [t for pair in itertools.zip_longest(*groups) for t in pair if t]
    if TAKEN & {source for _, source, _ in more}:
        raise SystemExit("A tuning or held-out prompt is among the texts")
    return prompts, more


# ---------------------------------------------------------------- the engine

class Engine(old.Engine):
    """The official engine, here also with many chats at once. That writes many more tokens per second than one chat after another."""

    def many(self, sizes):
        """A context for many chats instead of the one for a single chat. Returns how many: the first of these sizes that fits."""
        self.lib.llama_free(self.context)
        for chats in sizes:
            context = self.lib.llama_context_default_params()
            context.n_ctx, context.n_batch, context.n_ubatch, context.kv_unified = 20480, 512, 512, True
            context.n_seq_max = context.n_outputs_max = chats + 2  # a copied chat needs a free place when it goes its own way
            context.n_outputs_max_per_seq = 8
            context.n_threads = context.n_threads_batch = 6
            self.context = self.lib.llama_init_from_model(self.model, context)
            if self.context:
                self.lib.llama_set_embeddings_nextn(self.context, True, False)  # the states of all tokens
                return chats
        raise RuntimeError("no room for several chats")

    def feed(self, chats, tokens, scored):
        """One pass: the next tokens of any chats, and for each of them whether it needs scores. Returns the final states."""
        n = len(tokens)
        ids, one = (I * n)(*chats), (I * n)(*[1] * n)
        lists = (P * n)(*[C.addressof(ids) + 4 * i for i in range(n)])
        code = self.lib.llama_decode(self.context, old.Batch(n, (I * n)(*tokens), None, None, C.cast(one, P), C.cast(lists, P),
                                                             (C.c_int8 * n)(*scored)))
        if code:
            raise RuntimeError(f"llama_decode returned {code}")
        self.lib.llama_synchronize(self.context)
        return np.ctypeslib.as_array(self.lib.llama_get_embeddings_nextn(self.context), (n, DIM))

    def scores(self, i):
        return np.ctypeslib.as_array(self.lib.llama_get_logits_ith(self.context, i), (old.VOCAB,))

    def best(self, i):
        """The best token after token i of the last pass, and whether it ends the answer."""
        token = int(self.scores(i).argmax())
        return token, self.lib.llama_vocab_is_eog(self.vocab, token)

    def twin(self, chat, other):
        self.lib.llama_memory_seq_cp(self.lib.llama_get_memory(self.context), chat, other, -1, -1)

    def drop(self, chat):
        self.lib.llama_memory_seq_rm(self.lib.llama_get_memory(self.context), chat, -1, -1)


def price(engine, copy):
    """Milliseconds of one-token passes without the word table, with it, and with the small copy on top. Six turns, so that the
    laptop's changing temperature hits all three alike."""
    times = {name: [] for name in SETUPS}
    for _ in range(6):
        for name, scored, files in zip(SETUPS, (0, 1, 1), ((), (), (copy,))):
            engine.adapters(*files)
            times[name] += engine.passes(1, scored)
    engine.adapters()
    return times


def rough_on_gpu(engine, copy, file):
    """What the graphics unit itself makes of the small copy, for 8 tokens of a text used for fitting: its scores with the copy on top,
    minus its scores without. The step count compares them with its own numbers."""
    tokens = engine.tokenize((old.SOURCE / "CONTRIBUTING.md").read_text("utf-8", "replace")[:4000])[:136]
    seen = []
    for files in ((), (copy,)):
        engine.adapters(*files)
        engine.forget()
        engine.decode(tokens[:-8], [0] * (len(tokens) - 8))
        engine.decode(tokens[-8:], [1] * 8)
        engine.lib.llama_synchronize(engine.context)
        states = np.ctypeslib.as_array(engine.lib.llama_get_embeddings_nextn(engine.context), (8, DIM)).copy()
        seen.append((states, np.stack([engine.scores(i).copy() for i in range(8)])))
    engine.adapters()
    np.savez(file, states=seen[0][0], states_again=seen[1][0], rough=seen[1][1] - seen[0][1])


class Notes:
    """What is kept of the passes: the final states, and for each its text, its place in it, its part (0 prompt, 1 answer with thinking
    off, 2 answer with thinking on) and the token that the engine then wrote, or -1."""

    def __init__(self, work):
        self.work, self.at = work, 0
        self.states = np.lib.format.open_memmap(work / "states.npy", "w+", np.float32, (ROOM, DIM))
        self.about = np.zeros((ROOM, 4), np.int32)

    def add(self, states, text, place, part, wrote):
        about = np.stack(np.broadcast_arrays(text, place, part, wrote), 1)
        use = np.nonzero(about[:, 1] >= old.SKIP)[0][:ROOM - self.at]  # the first tokens of a text have almost no context
        end = self.at + len(use)
        self.states[self.at:end], self.about[self.at:end] = states[use], about[use]
        self.at = end

    def save(self):
        self.states.flush()
        np.save(self.work / "about.npy", self.about[:self.at])


def collect(engine, notes, prompts, more, chats, deadline, clock=time.monotonic):
    """Reads and answers the texts in the order fixed for E046. Returns what was done, without any text, and the reading speed."""
    done, speed, half = [], {"tokens": 0, "seconds": 0.0}, chats // 2

    def forms(source, text):
        return [engine.tokenize(form.format(bench.tagged(text, 900000 + source)), True) for form in FORMS]

    def read(number, chat, tokens, enough):
        """Reads a text in parts. Returns how many tokens were read before the time was over or there were enough positions."""
        for a in range(0, len(tokens), 512):
            if clock() > deadline or notes.at >= enough:
                return a
            part, start = tokens[a:a + 512], clock()
            notes.add(engine.feed([chat] * len(part), part, [0] * len(part)), number, np.arange(a, a + len(part)), 0, -1)
            speed["tokens"] += len(part)
            speed["seconds"] += clock() - start
        return len(tokens)

    def spare():
        """Seconds left for writing. Reading is faster, so the time for reading up to the wanted number of positions is taken off."""
        return deadline - clock() - max(0, WANTED - notes.at) * speed["seconds"] / speed["tokens"]

    waves = [prompts[a:a + half] for a in range(0, len(prompts), half)]
    for w, wave in enumerate(waves):
        first, starts, ends, live = len(done), [], [], {}  # live: chat -> its text, the place of its next token, its form, that token
        for i, (kind, source, text) in enumerate(wave):
            both = forms(source, text)
            same = old.common(*both)  # both chats begin alike, so this part is read once
            if read(first + i, i, both[0][:same], ROOM) < same:
                raise RuntimeError("the time was over before all prompts were read")
            engine.twin(i, i + half)
            starts.append(same)
            ends.append([tokens[same:] for tokens in both])
            done.append({"kind": kind, "source": source, "prompt_tokens": [len(t) for t in both], "answer_tokens": [0, 0]})
        for f in (0, 1):  # the different ends, in one pass for all prompts
            n = len(ends[0][f])
            if any(e[f] != ends[0][f] for e in ends):
                raise RuntimeError("the prompts do not end alike")
            states = engine.feed([i + f * half for i in range(len(wave)) for _ in range(n)], ends[0][f] * len(wave),
                                 ([0] * (n - 1) + [1]) * len(wave))
            for i, start in enumerate(starts):
                token, over = engine.best(i * n + n - 1)
                notes.add(states[i * n:i * n + n], first + i, np.arange(start, start + n), [0] * (n - 1) + [f + 1], [-1] * (n - 1) + [token])
                done[first + i]["answer_tokens"][f] = 1
                if not over:
                    live[i + f * half] = [first + i, start + n, f, token]
        notes.save()

        later = len(waves) - 1 - w
        kept_back = spare() * later / (later + 1)
        for _ in range(ANSWER - 1):
            if not live or spare() <= kept_back:
                break
            now = list(live)
            states = engine.feed(now, [live[c][3] for c in now], [1] * len(now))
            found = [engine.best(i) for i in range(len(now))]
            text, place, form, _ = zip(*live.values())
            notes.add(states, text, place, np.add(form, 1), [token for token, _ in found])
            for chat, (token, over) in zip(now, found):
                about = live[chat]
                about[1], about[3] = about[1] + 1, token
                done[about[0]]["answer_tokens"][about[2]] += 1
                if over:
                    del live[chat]
        for chat in range(2 * half):
            engine.drop(chat)

    for kind, source, text in more:
        if clock() > deadline or notes.at >= WANTED:
            break
        n = read(len(done), 0, forms(source, text)[0], WANTED)
        engine.drop(0)
        done.append({"kind": kind, "source": source, "prompt_tokens": [n], "answer_tokens": []})
    notes.save()
    return done, speed


def quiet(tries):
    """Waits until the rest of the laptop hardly uses the processor. Returns the last reading, in percent."""
    for _ in range(tries):
        load = old.processor_load()
        print(f"processor load {load}%", flush=True)
        if load < BUSY:
            break
    return load


def run_engine(work, holder=None):
    prompts, more = chosen()
    load = quiet(5)

    def job(engine, begin):
        copy = engine.lib.llama_adapter_lora_init(engine.model, str(work / "first.gguf").encode())
        if not copy:
            raise RuntimeError("the small copy did not load")
        times = price(engine, copy) if load < BUSY else {}
        rough_on_gpu(engine, copy, work / "rough.npz")
        chats = engine.many((40, 8))
        print(f"timed after {time.monotonic() - begin:.0f} s. Now {chats} chats", flush=True)
        notes = Notes(work)
        done, speed = collect(engine, notes, prompts, more, chats, begin + READ_S)
        print(f"{notes.at} positions from {len(done)} texts after {time.monotonic() - begin:.0f} s", flush=True)
        return {"chats": chats, "passes_ms": times, "texts": done, "reading": speed, "positions": notes.at}

    record = old.use_engine(work, job, EMERGENCY, NAME, Engine, ENGINE_MIB, holder)
    (work / "engine.json").write_text(json.dumps({"processor_load_before": load, **record}), encoding="utf-8")
    if not record["passes_ms"]:
        print("The processor was busy, so nothing was timed. The step judge then uses the times of E033")


# ---------------------------------------------------------------- the small copy

def of(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype, function.argtypes = result, arguments
    return function


def dll(name):
    os.add_dll_directory(str(old.ENGINE))
    return C.CDLL(str(old.ENGINE / name))


def pack(x, kind=2):
    """The numbers in one of the engine's formats, packed by its own library. 2: Q4_0, 4 bits. 14: Q6_K, 6 bits."""
    x, (numbers, size) = np.ascontiguousarray(x, np.float32), BLOCKS[kind]
    out = np.empty((len(x), x.shape[1] // numbers * size), np.uint8)
    function = of(dll("ggml-base.dll"), "ggml_quantize_chunk", C.c_size_t, C.c_int, P, P, C.c_int64, C.c_int64, C.c_int64, P)
    if function(kind, x.ctypes.data, out.ctypes.data, 0, len(x), x.shape[1], None) != out.nbytes:
        raise RuntimeError("packing failed")
    return out


def unpack(raw):
    """Back from Q4_0: 32 numbers in 18 bytes, which are one common step in 16 bits and 4 bits per number."""
    b = raw.reshape(-1, 18)
    q = np.concatenate([b[:, 2:] & 15, b[:, 2:] >> 4], 1).astype(np.float32) - 8
    return (q * b[:, :2].copy().view("<f2").astype(np.float32)).reshape(len(raw), -1)


def halves(short):
    """The two parts of the small copy: its first columns, their rounding error, then the rest, cut after 1,024 columns."""
    first = short[:, :TWICE]
    x = np.concatenate([first, (first - old.q4_0(first)) / old.ERROR, short[:, TWICE:]], 1)
    return pack(x[:, :x.shape[1] // 2]), pack(x[:, x.shape[1] // 2:])


def write_gguf(path, meta, tensors):
    """tensors: (name, columns, rows, type number, finished bytes as an array)"""
    def text(s):
        return struct.pack("<Q", len(s)) + s.encode()

    head, at = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(meta)), 0
    for key, value in meta.items():
        head += text(key) + struct.pack("<I", 8) + text(value)
    for name, columns, rows, kind, data in tensors:
        head += text(name) + struct.pack("<IQQIQ", 2, columns, rows, kind, at)
        at += -(-data.nbytes // 32) * 32
    with open(path, "wb") as f:
        f.write(head + bytes(-len(head) % 32))
        for *_, data in tensors:
            f.write(data.tobytes() + bytes(-data.nbytes % 32))


def write_side_file(path, turn, copy, words):
    """The file for the patched engine: rotation and small copy, each in two parts, and 64 rows of the original table. By these rows,
    the engine sees whether the file belongs to the loaded model."""
    k, n = len(turn) // 2, len(words)
    parts = [("turn.first", DIM, k, 1, turn[:k]), ("copy.first", 32 * copy[0].shape[1] // 18, n, 2, copy[0]),
             ("turn.further", DIM, k, 1, turn[k:]), ("copy.further", 32 * copy[1].shape[1] // 18, n, 2, copy[1]),
             ("rows.sample", DIM, 64, 14, words[np.arange(64) * (n // 64)])]
    write_gguf(path, {"general.architecture": "word-table", "general.name": f"small copy of the word table of {old.MODEL.name}"}, parts)


class Side:
    """The side file, read back. Part 0 is for the graphics unit, part 1 for the processor."""

    def __init__(self, path):
        self.file = old.Gguf(path)

        def take(name, kind):
            return np.frombuffer(self.file.bytes_of(name), kind).reshape(self.file.tensors[name][0][1], -1)
        self.turn, self.copy = ([take(f"{what}.{part}", kind) for part in ("first", "further")] for what, kind in (("turn", "<f2"), ("copy", np.uint8)))

    def rough(self, states):
        """The rough scores of all tokens from the first 1,024 columns, one row per state."""
        short, copy = states @ self.turn[0].astype(np.float32).T, self.copy[0]
        out = np.empty((len(states), len(copy)), np.float32)
        for s in old.parts(len(copy), 16384):
            x = np.empty((s.stop - s.start, short.shape[1]), np.float32)

            def work(t):
                x[t] = unpack(copy[s][t])
            old.side_by_side(work, old.parts(len(x), 1024))
            out[:, s] = short @ x.T
        return out

    def further(self, state, tokens):
        """What the further columns add for some tokens."""
        return unpack(self.copy[1][tokens]) @ (self.turn[1].astype(np.float32) @ state)


def second_moment():
    """How all 22,165 final states read for E033 vary together: a full table, or the upper half of it."""
    saved = np.load(old.OUT / "states-square-all.npy").astype(np.float32)
    if saved.ndim == 2:
        return saved
    full = np.zeros((DIM, DIM), np.float32)
    full[np.triu_indices(DIM)] = saved
    return full + np.triu(full, 1).T


def fit(work):
    begin = time.monotonic()
    work.mkdir(parents=True, exist_ok=True)
    table = old.Table(old.MODEL)
    square = old.gram(table)
    print(f"table read after {time.monotonic() - begin:.0f} s", flush=True)
    copy = old.Copy(old.spread(square=second_moment()), square, table.rows)
    # A power of two moves the rotation to where 16 bits are most precise. The products stay the same
    scale = 2.0 ** -round(float(np.log2(np.abs(copy.to_state[:, :ALL - TWICE]).max())))
    copy.to_rows, copy.to_state = (np.ascontiguousarray(x[:, :ALL - TWICE], np.float32) for x in (copy.to_rows / scale, copy.to_state * scale))
    np.savez(work / "fit.npz", to_rows=copy.to_rows, to_state=copy.to_state, mean=table.mean)
    turn = np.ascontiguousarray(copy.states(np.eye(DIM, dtype=np.float32), ALL).T.astype(np.float16))
    parts = [np.empty((table.rows, FIRST // 32 * 18), np.uint8) for _ in range(2)]
    for a, rows in table.steps():
        for part, packed in zip(parts, halves(rows @ copy.to_rows)):
            part[a:a + len(rows)] = packed
    write_side_file(work / "word-table.gguf", turn, parts, table.raw.reshape(table.rows, -1))
    # the first part once more, in the format that the official engine accepts with --lora
    write_gguf(work / "first.gguf", {"general.type": "adapter", "general.architecture": "qwen35", "adapter.type": "lora"},
               [("output.weight.lora_a", DIM, FIRST, 1, turn[:FIRST]), ("output.weight.lora_b", FIRST, table.rows, 2, parts[0])])
    print(f"copy written after {time.monotonic() - begin:.0f} s, at most {old.peak_ram()} MiB of RAM. Scale of the rotation: {scale:g}")


# ---------------------------------------------------------------- the processor's steps

def best(scores, n):
    """The places of the n highest scores, in rising order. A limit taken from every 16th score first sorts out most of the others."""
    few, left = scores[::16], ()
    m = len(few) - n // 16 - 5 * int((n / 16) ** 0.5) - 1
    if m > len(few) // 2:
        left = np.flatnonzero(scores >= np.partition(few, m)[m])
    if len(left) < n:
        left = np.arange(len(scores))
    pool = scores[left]
    found = np.argpartition(pool, len(pool) - n)[len(pool) - n:]
    found.sort()
    return left[found]


class Chain:
    """Steps 2 and 3 for one state at a time, done by the engine's own library on six threads, with the same operations as in the patch.
    The threads go to sleep 1 ms after their work. By default, they would keep spinning through the next pass of the graphics unit."""

    def __init__(self, words, side):
        os.environ["KMP_BLOCKTIME"] = "1"  # has to be set before the library is loaded
        base, cpu = dll("ggml-base.dll"), dll("ggml-cpu-alderlake.dll")

        class Room(C.Structure):  # ggml_init_params
            _fields_ = [("size", C.c_size_t), ("buffer", P), ("no_alloc", C.c_bool)]
        # the processor as a backend, like in the patch, because that uses its working memory again. ggml_graph_compute_with_ctx takes
        # new memory for every call, until none is left
        self.backend, self.compute = of(cpu, "ggml_backend_cpu_init", P)(), of(base, "ggml_backend_graph_compute", C.c_int, P, P)
        of(cpu, "ggml_backend_cpu_set_n_threads", None, P, C.c_int)(self.backend, 6)
        memory = of(base, "ggml_init", P, Room)(Room(16 << 20, None, True))
        new, data_of = of(base, "ggml_new_tensor_2d", P, P, C.c_int, C.c_int64, C.c_int64), of(base, "ggml_get_data", P, P)
        get_rows, mul_mat = of(base, "ggml_get_rows", P, P, P, P), of(base, "ggml_mul_mat", P, P, P, P)
        new_graph, add = of(base, "ggml_new_graph", P, P), of(base, "ggml_build_forward_expand", None, P, P)
        self.held = []  # the arrays have to live as long as the graphs that use them

        def at(tensor, array):
            C.c_uint64.from_address(tensor + 248).value = array.ctypes.data
            if data_of(tensor) != array.ctypes.data:
                raise RuntimeError("the layout of ggml_tensor has changed")
            self.held.append(array)
            return tensor

        def graph(*tensors):
            steps = new_graph(memory)
            for tensor in tensors:
                add(steps, tensor)
            return steps

        def scored(rows, kind, columns, which, state, out):
            """Copies the chosen rows as they are, which needs a made-up type with 4 bytes per number, and then scores them."""
            n, size = len(which), rows.shape[1]
            near = np.zeros((n, size), np.uint8)
            fetched = at(get_rows(memory, at(new(memory, 0, size // 4, len(rows)), rows), at(new(memory, 26, n, 1), which)), near)
            return fetched, at(mul_mat(memory, at(new(memory, kind, columns, n), near), state), out)

        self.form = keep, last = FORM
        turn, copy = np.array(side.turn[1]), np.array(side.copy[1])  # in ordinary memory
        self.state, self.top, self.sure = np.zeros(DIM, np.float32), np.zeros(16, np.int32), np.zeros(16, np.float32)
        self.first, self.more = np.zeros(keep, np.int32), np.zeros(keep, np.float32)
        self.final, self.exact = np.zeros(last, np.int32), np.zeros(last, np.float32)
        state = at(new(memory, 0, DIM, 1), self.state)
        short = at(mul_mat(memory, at(new(memory, 1, DIM, len(turn)), turn), state), np.zeros(len(turn), np.float32))
        rows = at(get_rows(memory, at(new(memory, 14, DIM, len(words)), words), at(new(memory, 26, 16, 1), self.top)), np.zeros((16, DIM), np.float32))
        self.graphs = [graph(short, *scored(copy, 2, len(turn), self.first, short, self.more)),
                       graph(*scored(words, 14, DIM, self.final, state, self.exact)),
                       graph(rows, at(mul_mat(memory, rows, state), self.sure))]
        self.ms = [[], [], []]

    def run(self, i):
        start = time.perf_counter()
        if self.compute(self.backend, self.graphs[i]):
            raise RuntimeError("the engine's library failed")
        self.ms[i].append(1000 * (time.perf_counter() - start))

    def __call__(self, rough, state):
        """The best token of this state."""
        self.state[:] = state
        self.first[:] = best(rough, self.form[0])
        self.run(0)
        self.more += rough[self.first]
        self.final[:] = self.first[best(self.more, self.form[1])]
        self.run(1)
        self.top[:] = self.final[best(self.exact, 16)]
        self.run(2)
        return int(self.top[self.sure.argmax()])


def gap(table, side, rough, state, truth, highest, form):
    """None if the truly best token survives steps 2 and 3. Otherwise: by how much its score is higher than the best one that does."""
    first = best(rough, form[0])
    final = first[best(rough[first] + side.further(state, first), form[1])]
    return None if truth in final else float(highest - (table.take(final) @ state).max())


# ---------------------------------------------------------------- counting

def teller():
    """Prints with the seconds since now."""
    begin = time.monotonic()
    return lambda text: print(f"{time.monotonic() - begin:5.0f} s  {text}", flush=True)


def hard(gaps):
    """How many of these lost tokens are hard misses."""
    return sum(x > old.HARD for x in gaps)


def count(work):
    """Which truly best tokens get lost, and does the graphics unit compute the same rough scores?"""
    say = teller()
    about, fitted, side = np.load(work / "about.npy"), np.load(work / "fit.npz"), Side(work / "word-table.gguf")
    states = np.array(np.load(work / "states.npy", mmap_mode="r")[:len(about)])
    table = old.Table(old.MODEL)
    table.mean = fitted["mean"]
    copy = old.Copy.__new__(old.Copy)  # it was fitted before
    copy.to_rows, copy.to_state = fitted["to_rows"], fitted["to_state"]

    ids, top = old.exact(table, states)
    wrote = about[:, 3]
    agrees = float((ids[:, 0] == wrote)[wrote >= 0].mean())
    say(f"{len(about)} positions. The best token is the one that the engine wrote in {agrees:.2%} of {(wrote >= 0).sum()}")
    places = old.ranks(table, copy, states, ids, (FIRST, ALL))
    by_first, by_all = places[FIRST, 0], places[ALL, 0]  # how many tokens have a better rough score than the best one

    # A token can only get lost if it is too far back in one of the two orders. These few states go through the steps one by one
    risk = np.nonzero((by_first >= NARROW[0]) | (by_all >= NARROW[1]))[0]
    lost = {FORM: [], NARROW: []}
    for s in old.parts(min(len(risk), 2000), 200):
        for row, rough in zip(risk[s], side.rough(states[risk[s]])):
            for form, found in lost.items():
                behind = gap(table, side, rough, states[row], ids[row, 0], top[row, 0], form)
                if behind is not None:
                    found.append((int(row), behind))
    say(f"{len(risk)} states looked at one by one")

    seen = np.load(work / "rough.npz")
    ours = side.rough(seen["states"])
    shared = float(np.mean([len(np.intersect1d(best(a, FORM[0]), best(b, FORM[0]))) / FORM[0] for a, b in zip(ours, seen["rough"])]))
    say(f"the graphics unit's own rough scores: {shared:.2%} of the best {FORM[0]} tokens are the same. Largest difference between two "
        f"scores {np.abs(ours - seen['rough']).max():.4f}, between the states of its two passes {np.abs(seen['states'] - seen['states_again']).max():.1g}")
    np.savez(work / "places.npz", best=ids[:, 0], by_first=by_first, by_all=by_all)
    (work / "count.json").write_text(json.dumps({"agrees": agrees, "shared": shared, "at_risk": len(risk), "lost": list(lost.values())}),
                                     encoding="utf-8")


# ---------------------------------------------------------------- the verdict

def on_processor(chain, rough, states, tokens):
    """Times the processor's steps for some states: once with a cold start after each pass, and three more times directly after it, as
    in a drafting round. Returns both lists of milliseconds, how often the right token came out, and the load by other programs."""
    for i in range(5):
        chain(rough[i], states[i])
    load = quiet(10)
    chain.ms, times, same = [[], [], []], [[], []], 0
    elsewhere = np.zeros(16 << 20, np.float32)  # 64 MB, more than the processor's caches hold
    for i, token in enumerate(tokens):
        if i % 4 == 0:
            elsewhere += 1
            time.sleep(0.15)  # about as long as a pass on the graphics unit
        start = time.perf_counter()
        found = chain(rough[i], states[i])
        times[i % 4 > 0].append(1000 * (time.perf_counter() - start))
        same += int(found == token)
    return times, same, load


def balance(plain, eight, first_ms, next_ms):
    """Milliseconds saved per plain token, and for information per round of a helper. plain, eight: how long a pass of 1 token and of 8
    tokens takes without the word table, with it, and with the small copy on top."""
    none, full, both = plain
    saved = ((full - none) - (both - full) - first_ms - OTHER) * min(1, old.COOL_MS / full)  # a hot laptop's times are translated
    none, full, both = eight
    rounds = {name: round((full - none) - (both - full) - first_ms - (tokens - 1) * next_ms - OTHER, 1)
              for name, tokens in (("DFlash, 3.27 tokens", 3.27), ("DFlux, 3.59 tokens", 3.59))}
    return saved, rounds


def decide(n, misses, hard_ones, saved, agrees, shared, same, sampled, at_risk, load):
    """The limits and the conditions fixed for E046, each as (text, result, met), and the verdict."""
    limits = [(f"at least {LEAST:,} positions", f"{n:,}", n >= LEAST),
              ("no hard miss", str(hard_ones), hard_ones == 0),
              ("at most 0.05% misses", f"{misses}, {misses / n:.3%}", misses <= 0.0005 * n),
              (f"at least {SAVES} ms saved per plain token", f"{saved:.2f} ms", saved >= SAVES)]
    valid = [("our best token is the one that the engine wrote, in at least 99.5%", f"{agrees:.2%}", agrees >= 0.995),
             ("the graphics unit picks the same candidates, at least 97%", f"{shared:.2%}", shared >= 0.97),
             ("the engine's library finds the same best token, at least 99%", f"{same} of {sampled}", same >= 0.99 * sampled),
             ("at most 2,000 states were in danger", str(at_risk), at_risk <= 2000),
             (f"other programs used less than {BUSY}% of the processor", f"{load}%", load < BUSY)]
    verdict = "NOT VALID" if not all(met for *_, met in valid) else "PASSED" if all(met for *_, met in limits) else "FAILED"
    return limits, valid, verdict


def settled():
    """Refuses to go on if the test has its result already, so that no second run can replace it."""
    file = old.OUT / "e046.json"
    if file.exists() and (verdict := json.loads(file.read_text("utf-8"))["verdict"]) != "NOT VALID":
        raise SystemExit(f"Not started: the test already has its result, {verdict}. See results\\word-table\\e046.json")


def judge(work):
    """Times the processor's steps, compares everything with the limits and writes the result."""
    say, begin = teller(), time.monotonic()
    settled()
    engine, found = (json.loads((work / f"{name}.json").read_text("utf-8")) for name in ("engine", "count"))
    about, places, side = np.load(work / "about.npy"), np.load(work / "places.npz"), Side(work / "word-table.gguf")
    n, tokens, by_first, by_all = len(about), places["best"], places["by_first"], places["by_all"]
    lost, narrow = map(dict, found["lost"])  # position -> how much better the lost token is

    table = old.Table(old.MODEL)
    chain = Chain(np.array(table.raw).reshape(table.rows, -1), side)
    sample = np.random.default_rng(46).choice(n, 160, replace=False)
    states = np.array(np.load(work / "states.npy", mmap_mode="r")[sample])
    times, same, load = on_processor(chain, side.rough(states), states, tokens[sample])
    first_ms, next_ms = map(statistics.median, times)
    say(f"processor: {first_ms:.2f} ms for the first position after a pass, {next_ms:.2f} ms for each further one")

    earlier = json.loads((old.OUT / "prices.json").read_text("utf-8"))["median_ms"]  # E033
    plain, eight = ([earlier[f"{size} | {name}"] for name in ("no scores", "word table", "word table and 1024 columns")] for size in (1, 8))
    if engine["passes_ms"]:
        plain = [statistics.median(engine["passes_ms"][name]) for name in SETUPS]
    saved, rounds = balance(plain, eight, first_ms, next_ms)
    limits, valid, verdict = decide(n, len(lost), hard(lost.values()), saved, found["agrees"], found["shared"], same, len(sample),
                                    found["at_risk"], load)

    kinds, part = np.array([t["kind"] for t in engine["texts"]])[about[:, 0]], about[:, 2]
    groups = {"all": np.ones(n, bool), "prompts and other texts": part == 0, "answers, thinking off": part == 1, "answers, thinking on": part == 2,
              **{kind: kinds == kind for kind in dict.fromkeys(kinds.tolist())}}
    lines = []
    print(f"\n| Positions | Number | Misses | Hard | Furthest back with {FIRST} columns | with {ALL} columns |\n|---|---|---|---|---|---|")
    for name, mine in groups.items():
        gone = [x for row, x in lost.items() if mine[row]]
        lines.append({"group": name, "positions": int(mine.sum()), "misses": len(gone), "hard": hard(gone),
                      "furthest_first": int(by_first[mine].max(initial=0)), "furthest_all": int(by_all[mine].max(initial=0))})
        print("| " + " | ".join(str(v) for v in lines[-1].values()) + " |")
    print("\n| Limit or condition | Result | Met |\n|---|---|---|")
    for text, value, met in limits + valid:
        print(f"| {text} | {value} | {'yes' if met else 'NO'} |")
    print(f"\n{verdict}. With {n} positions, {len(lost)} misses still fit a true rate of up to {old.at_most(len(lost), n):.3%}, "
          f"{hard(lost.values())} hard ones up to {old.at_most(hard(lost.values()), n):.3%} (95% confidence)")
    print(f"For information: {NARROW[0]}, then {NARROW[1]} candidates lose {len(narrow)}. Saved per round, calculated: {rounds}")

    def details(gone):
        return [{"kind": str(kinds[row]), "source": engine["texts"][about[row, 0]]["source"], "part": int(part[row]),
                 "place_first": int(by_first[row]), "place_all": int(by_all[row]), "better_by": round(x, 3)} for row, x in gone.items()]

    with open(work / "word-table.gguf", "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    result = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "what": "E046: the form with 1,024 + 1,024 columns and 8,192, then 512 candidates",
              "verdict": verdict, "limits": limits, "conditions": valid, "groups": lines,
              "misses_at_most": old.at_most(len(lost), n), "hard_at_most": old.at_most(hard(lost.values()), n),
              "lost": {f"{keep}, {last}": details(gone) for (keep, last), gone in ((FORM, lost), (NARROW, narrow))},
              "furthest_back": {str(k): sorted(map(int, v))[-20:] for k, v in ((FIRST, by_first), (ALL, by_all))},
              "processor_ms": {"first": times[0], "further": times[1], "median": [first_ms, next_ms],
                               "median_of_its_graphs": [round(statistics.median(x), 3) for x in chain.ms]},
              "saved_ms": {"per_plain_token": saved, "per_round_calculated": rounds, "times_from": "E046" if engine["passes_ms"] else "E033"},
              "side_file_sha256": digest, "engine": engine, "seconds": round(time.monotonic() - begin), "peak_ram_mib": old.peak_ram()}
    unfinished = old.OUT / "e046.tmp"
    unfinished.write_text(json.dumps(result, indent=1, default=lambda x: x.item()), encoding="utf-8", newline="\n")
    unfinished.replace(old.OUT / "e046.json")
    say(f"done, at most {old.peak_ram()} MiB of RAM. Result: results\\word-table\\e046.json"
        + (". It does not count, so this step can be repeated" if verdict == "NOT VALID" else ""))


# ---------------------------------------------------------------- one step, or all of them in a break

def run_step(step, work, holder=None):
    """A mark says that the files of a step are complete. A step takes away its own mark and those of all later steps first."""
    place, marks = STEPS.index(step), [work / f"{name}.done" for name in STEPS]
    for name, mark in zip(STEPS[:place], marks):
        if not mark.exists():
            raise SystemExit(f"Not started: the step {name} has not finished in this folder")
    work.mkdir(parents=True, exist_ok=True)
    for mark in marks[place:]:
        mark.unlink(missing_ok=True)
    if step == "judge":
        judge(work)  # it gets no mark, because its result says by itself whether it counts
        return
    {"fit": fit, "engine": lambda work: run_engine(work, holder), "count": count}[step](work)
    marks[place].touch()


def program(step, work):
    return [sys.executable, "-I", "-B", "-u", str(Path(__file__).resolve()), step, "--work", str(work), "--holder", str(os.getpid())]


def hindrance():
    """Why a break may not start or go on, or None."""
    if (old.OUT / REQUEST).exists():
        return f"the file results\\word-table\\{REQUEST} asks for it"
    if winsys.laptop()["lid"] == "closed":
        return "the lid is closed"
    if not winsys.on_ac():
        return "the charger is not connected"
    return None


def one_break(work, minutes=LONGEST):
    """All steps that have not finished in this folder yet. Each one is a program of its own, because that can be ended at any moment.
    This one holds the engine lock for all of them, and watches."""
    minutes = min(minutes, LONGEST)
    end = time.monotonic() + 60 * minutes - 10  # ending takes a moment, too
    settled()
    why = hindrance() or bench.other_engines() and f"another engine is running, {bench.other_engines()}"
    if why:
        raise SystemExit(f"Not started: {why}")
    signal.signal(signal.SIGINT, signal.default_int_handler)  # a program in the background may have inherited "ignore"
    C.windll.kernel32.SetErrorMode(0x8003)  # no error windows that wait for a click, also for the steps
    clean = {name: value for name, value in os.environ.items() if not name.upper().startswith(bench.ENV_PREFIXES)}
    work.mkdir(parents=True, exist_ok=True)
    steps = [step for step in STEPS if not (work / f"{step}.done").exists()]
    with bench.engine_lock(f"{NAME}, word_table_test2.py break, {minutes:g} minutes at most"):
        for step in steps:
            free, need = winsys.memory()["available_mib"], ENGINE_MIB if "engine" in steps[steps.index(step):] else FREE_MIB
            if free < need:
                why = f"{need} MiB of RAM have to be free, not only {free:.0f}"
            if why:
                raise SystemExit(f"Ended before the step {step}: {why}. {KEPT}")
            print(f"{dt.datetime.now():%H:%M:%S}  {step}", flush=True)
            with open(work / f"{step}.log", "wb") as out, open(work / f"{step}.log", encoding="utf-8", errors="replace") as log:
                proc, code = winsys.Proc(program(step, work), out, subprocess.STDOUT, clean, str(old.ROOT)), None
                try:
                    while (code := proc.popen.poll()) is None and not why:
                        time.sleep(0.5)
                        why = hindrance() or time.monotonic() > end and f"its {minutes:g} minutes are over"
                        print(log.read(), end="", flush=True)
                except KeyboardInterrupt:
                    why = "Ctrl+C"
                finally:
                    left = proc.stop()
                    print(log.read(), end="", flush=True)
                    if left:
                        print(f"these processes did not end: {left}", flush=True)
            if code != 0:  # if the step has finished in the last moment, it counts
                raise SystemExit(f"Ended early, in the step {step}: {why or f'it failed with exit code {code}'}. {KEPT}")
    print(f"{dt.datetime.now():%H:%M:%S}  all steps finished, the engine lock is free")


def stop():
    """Ends a running break, and waits until its step has ended and the engine lock is free."""
    def running():
        return "word_table_test2.py break" in (bench.lock_owner(bench.ROOT / bench.LOCK) or "")
    if not running():
        return "nothing to stop: no break of this test is running"
    request, end = old.OUT / REQUEST, time.monotonic() + 30
    request.touch()
    try:
        while running() and time.monotonic() < end:
            time.sleep(0.2)
    finally:
        request.unlink(missing_ok=True)
    if running():
        raise SystemExit(f"it still runs after 30 s: {bench.lock_owner(bench.ROOT / bench.LOCK)}")
    return "stopped, the engine lock is free"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("break", "stop", *STEPS))
    p.add_argument("--work", type=Path, help="folder for temporary files, the same for all steps")
    p.add_argument("--minutes", type=float, default=LONGEST, help=f"break: when it ends at the latest, at most {LONGEST}")
    p.add_argument("--holder", type=int, help="only for break, which gives its steps the number of the process that holds the engine lock")
    a = p.parse_args()
    if a.what == "stop":
        print(stop())
    elif not a.work:
        p.error(f"{a.what} needs --work")
    elif a.what == "break":
        one_break(a.work.resolve(), a.minutes)
    else:
        run_step(a.what, a.work.resolve(), a.holder)


if __name__ == "__main__":
    try:
        main()
    except bench.RunError as e:  # the engine lock is taken
        raise SystemExit(str(e)) from None
