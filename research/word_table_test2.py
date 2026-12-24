r"""Test E046 of idea N10: does the small copy of the 9B's word table still find the best token on new texts, and does it save enough time?
Form, texts, limits and prediction were fixed before any result: experiments\LEDGER.md, row E046. Method: research\word-table.md

    python -I -B research\word_table_test2.py check --work DIR   tests this script with made-up numbers. Under a minute, no engine
    python -I -B research\word_table_test2.py fit --work DIR     makes the small copy, beforehand. Processor only, about 2 minutes
    python -I -B research\word_table_test2.py engine --work DIR  reads and answers the texts with the official engine. Under 5 minutes.
                                                                 It holds the engine lock, and nothing else may run beside it
    python -I -B research\word_table_test2.py count --work DIR   counts the lost tokens, times the processor's steps and compares
                                                                 everything with the limits. Under 10 minutes, nothing else beside it

DIR takes about 1.5 GB of temporary files. The result is results\word-table\e046.json, which holds no text of any prompt or answer. The
engine needs about 9 GB of RAM, the other steps stay below 8 GB. Needs numpy and scipy, like word_table_test.py, whose parts it uses.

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
import re
import statistics
import struct
import sys
import time
import zlib
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_test as old  # noqa: E402  (before numpy, because it sets the number of numpy's threads)

import numpy as np  # noqa: E402

FIRST, ALL = 1024, 2048               # columns of the small copy: on the graphics unit, and together with the processor's
FORM, NARROW = (8192, 512), (4096, 256)  # candidates after step 2 and step 3. NARROW was seen in E033 and is counted for information only
LEAST, WANTED, ROOM = 13000, 14000, 20000  # positions that are needed, that are aimed at, and the most that fit
ANSWER = 256                          # tokens per answer, at most
STOP, EMERGENCY = 268, 295            # seconds after the start: the end of all reading, and the end of the process
SAVES, OTHER = 13, 0.3                # ms: the limit, and an allowance for what is not measured here, such as copying the state
BUSY = 5                              # percent of the processor. Times do not count if other programs use more
SETUPS = ("no scores", "word table", "word table and small copy")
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
    import bench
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


def run_engine(work):
    if not (work / "first.gguf").exists():
        raise SystemExit("The small copy is missing. Run the step fit first")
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
        done, speed = collect(engine, notes, prompts, more, chats, begin + STOP)
        print(f"{notes.at} positions from {len(done)} texts after {time.monotonic() - begin:.0f} s", flush=True)
        return {"chats": chats, "passes_ms": times, "texts": done, "reading": speed, "positions": notes.at}

    record = old.use_engine(work, job, EMERGENCY, "Word table test (E046)", Engine, 12000)
    (work / "engine.json").write_text(json.dumps({"processor_load_before": load, **record}), encoding="utf-8")
    if not record["passes_ms"]:
        print("The processor was busy, so nothing was timed. The step count then uses the times of E033")


# ---------------------------------------------------------------- the small copy

def of(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype, function.argtypes = result, arguments
    return function


def dll(name):
    os.add_dll_directory(str(old.ENGINE))
    return C.CDLL(str(old.ENGINE / name))


def pack(x):
    """The numbers in the engine's 4-bit format Q4_0, packed by its own library."""
    x = np.ascontiguousarray(x, np.float32)
    out = np.empty((len(x), x.shape[1] // 32 * 18), np.uint8)
    function = of(dll("ggml-base.dll"), "ggml_quantize_chunk", C.c_size_t, C.c_int, P, P, C.c_int64, C.c_int64, C.c_int64, P)
    if function(2, x.ctypes.data, out.ctypes.data, 0, len(x), x.shape[1], None) != out.nbytes:
        raise RuntimeError("packing failed")
    return out


def unpack(raw):
    """And back: 32 numbers in 18 bytes, which are one common step in 16 bits and 4 bits per number."""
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
    square = old.gram(table, work / "table.npz")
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

    def __init__(self, words, side, form=FORM):
        os.environ.setdefault("KMP_BLOCKTIME", "1")  # has to be set before the library is loaded
        base, cpu = dll("ggml-base.dll"), dll("ggml-cpu-alderlake.dll")

        class Room(C.Structure):  # ggml_init_params
            _fields_ = [("size", C.c_size_t), ("buffer", P), ("no_alloc", C.c_bool)]
        self.compute = of(cpu, "ggml_graph_compute_with_ctx", C.c_int, P, P, C.c_int)
        self.memory = memory = of(base, "ggml_init", P, Room)(Room(256 << 20, None, True))
        new, data_of = of(base, "ggml_new_tensor_2d", P, P, C.c_int, C.c_int64, C.c_int64), of(base, "ggml_get_data", P, P)
        get_rows, mul_mat = of(base, "ggml_get_rows", P, P, P, P), of(base, "ggml_mul_mat", P, P, P, P)
        new_graph, add = of(base, "ggml_new_graph", P, P), of(base, "ggml_build_forward_expand", None, P, P)
        of(cpu, "ggml_cpu_init", None)()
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

        self.form = keep, last = form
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
        if self.compute(self.memory, self.graphs[i], 6):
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

def count(work):
    begin = time.monotonic()

    def say(text):
        print(f"{time.monotonic() - begin:5.0f} s  {text}", flush=True)

    engine = json.loads((work / "engine.json").read_text("utf-8"))
    about, fitted, side = np.load(work / "about.npy"), np.load(work / "fit.npz"), Side(work / "word-table.gguf")
    n = len(about)
    states = np.array(np.load(work / "states.npy", mmap_mode="r")[:n])
    table = old.Table(old.MODEL)
    table.mean = fitted["mean"]
    copy = old.Copy.__new__(old.Copy)  # it was fitted before
    copy.to_rows, copy.to_state = fitted["to_rows"], fitted["to_state"]

    ids, top = old.exact(table, states)
    wrote = about[:, 3]
    agrees = float((ids[:, 0] == wrote)[wrote >= 0].mean())
    say(f"{n} positions. The best token is the one that the engine wrote in {agrees:.2%} of {(wrote >= 0).sum()}")
    places = old.ranks(table, copy, states, ids, (FIRST, ALL))
    by_first, by_all = places[FIRST, 0], places[ALL, 0]  # how many tokens have a better rough score than the best one

    # A token can only get lost if it is too far back in one of the two orders. These few states go through the steps one by one
    risk = np.nonzero((by_first >= NARROW[0]) | (by_all >= NARROW[1]))[0]
    lost = {FORM: {}, NARROW: {}}
    for s in old.parts(min(len(risk), 2000), 200):
        for row, rough in zip(risk[s], side.rough(states[risk[s]])):
            for form, found in lost.items():
                behind = gap(table, side, rough, states[row], ids[row, 0], top[row, 0], form)
                if behind is not None:
                    found[int(row)] = behind
    say(f"{len(risk)} states looked at one by one")

    seen = np.load(work / "rough.npz")
    ours = side.rough(seen["states"])
    shared = float(np.mean([len(np.intersect1d(best(a, FORM[0]), best(b, FORM[0]))) / FORM[0] for a, b in zip(ours, seen["rough"])]))
    say(f"the graphics unit's own rough scores: {shared:.2%} of the best {FORM[0]} tokens are the same. Largest difference between two "
        f"scores {np.abs(ours - seen['rough']).max():.4f}, between the states of its two passes {np.abs(seen['states'] - seen['states_again']).max():.1g}")

    # the processor's steps, once with a cold start after each pass and three more times directly after it, as in a drafting round
    chain = Chain(np.array(table.raw).reshape(table.rows, -1), side)
    sample = np.random.default_rng(46).choice(n, 160, replace=False)
    rough = side.rough(states[sample])
    for i in range(5):
        chain(rough[i], states[sample[i]])
    load = quiet(10)
    chain.ms, times, same = [[], [], []], [[], []], 0
    elsewhere = np.zeros(16 << 20, np.float32)  # 64 MB, more than the processor's caches hold
    for i, row in enumerate(sample):
        if i % 4 == 0:
            elsewhere += 1
            time.sleep(0.15)  # about as long as a pass on the graphics unit
        start = time.perf_counter()
        token = chain(rough[i], states[row])
        times[i % 4 > 0].append(1000 * (time.perf_counter() - start))
        same += int(token == ids[row, 0])
    first_ms, next_ms = map(statistics.median, times)
    say(f"processor: {first_ms:.2f} ms for the first position after a pass, {next_ms:.2f} ms for each further one")

    # the balance
    earlier = json.loads((old.OUT / "prices.json").read_text("utf-8"))["median_ms"]  # E033
    names = ("no scores", "word table", "word table and 1024 columns")
    if engine["passes_ms"]:
        none, full, both = (statistics.median(engine["passes_ms"][name]) for name in SETUPS)
    else:
        none, full, both = (earlier[f"1 | {name}"] for name in names)
    saved = ((full - none) - (both - full) - first_ms - OTHER) * min(1, old.COOL_MS / full)  # a hot laptop's times are translated
    none8, full8, both8 = (earlier[f"8 | {name}"] for name in names)
    rounds = {name: round((full8 - none8) - (both8 - full8) - first_ms - (tokens - 1) * next_ms - OTHER, 1)
              for name, tokens in (("DFlash, 3.27 tokens", 3.27), ("DFlux, 3.59 tokens", 3.59))}

    misses, hard = len(lost[FORM]), sum(x > old.HARD for x in lost[FORM].values())
    limits = [(f"at least {LEAST:,} positions", f"{n:,}", n >= LEAST),
              ("no hard miss", str(hard), hard == 0),
              ("at most 0.05% misses", f"{misses}, {misses / n:.3%}", misses <= 0.0005 * n),
              (f"at least {SAVES} ms saved per plain token", f"{saved:.1f} ms", saved >= SAVES)]
    valid = [("our best token is the one that the engine wrote, in at least 99.5%", f"{agrees:.2%}", agrees >= 0.995),
             ("the graphics unit picks the same candidates, at least 97%", f"{shared:.2%}", shared >= 0.97),
             ("the engine's library finds the same best token, at least 99%", f"{same} of {len(sample)}", same >= 0.99 * len(sample)),
             ("at most 2,000 states were in danger", str(len(risk)), len(risk) <= 2000),
             (f"other programs used less than {BUSY}% of the processor", f"{load}%", load < BUSY)]
    verdict = "NOT VALID" if not all(ok for *_, ok in valid) else "PASSED" if all(ok for *_, ok in limits) else "FAILED"

    kinds, part = np.array([t["kind"] for t in engine["texts"]])[about[:, 0]], about[:, 2]
    groups = {"all": np.ones(n, bool), "prompts and other texts": part == 0, "answers, thinking off": part == 1, "answers, thinking on": part == 2,
              **{kind: kinds == kind for kind in dict.fromkeys(kinds.tolist())}}
    lines = []
    print(f"\n| Positions | Number | Misses | Hard | Furthest back with {FIRST} columns | with {ALL} columns |\n|---|---|---|---|---|---|")
    for name, mine in groups.items():
        gone = [x for row, x in lost[FORM].items() if mine[row]]
        line = {"group": name, "positions": int(mine.sum()), "misses": len(gone), "hard": sum(x > old.HARD for x in gone),
                "furthest_first": int(by_first[mine].max(initial=0)), "furthest_all": int(by_all[mine].max(initial=0))}
        lines.append(line)
        print("| " + " | ".join(str(v) for v in line.values()) + " |")
    print("\n| Limit or condition | Result | Met |\n|---|---|---|")
    for text, value, ok in limits + valid:
        print(f"| {text} | {value} | {'yes' if ok else 'NO'} |")
    print(f"\n{verdict}. With {n} positions, {misses} misses still fit a true rate of up to {old.at_most(misses, n):.3%}, "
          f"{hard} hard ones up to {old.at_most(hard, n):.3%} (95% confidence)")
    print(f"For information: {NARROW[0]}, then {NARROW[1]} candidates lose {len(lost[NARROW])}. Saved per round, calculated: {rounds}")

    result = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "what": "E046: the form with 1,024 + 1,024 columns and 8,192, then 512 candidates",
              "verdict": verdict, "limits": limits, "conditions": valid, "groups": lines,
              "misses_at_most": old.at_most(misses, n), "hard_at_most": old.at_most(hard, n),
              "lost": {f"{keep}, {last}": [{"kind": str(kinds[row]), "source": engine["texts"][about[row, 0]]["source"], "part": int(part[row]),
                                            "place_first": int(by_first[row]), "place_all": int(by_all[row]), "better_by": round(x, 3)}
                                           for row, x in found.items()] for (keep, last), found in lost.items()},
              "furthest_back": {str(k): sorted(map(int, v))[-20:] for k, v in ((FIRST, by_first), (ALL, by_all))},
              "processor_ms": {"first": times[0], "further": times[1], "median": [first_ms, next_ms],
                               "median_of_its_graphs": [round(statistics.median(x), 3) for x in chain.ms]},
              "saved_ms": {"per_plain_token": saved, "per_round_calculated": rounds, "times_from": "E046" if engine["passes_ms"] else "E033"},
              "side_file_sha256": hashlib.sha256((work / "word-table.gguf").read_bytes()).hexdigest(),
              "engine": engine, "seconds": round(time.monotonic() - begin), "peak_ram_mib": old.peak_ram()}
    (old.OUT / "e046.json").write_text(json.dumps(result, indent=1, default=lambda x: x.item()), encoding="utf-8", newline="\n")
    say(f"done, at most {old.peak_ram()} MiB of RAM. Result: {(old.OUT / 'e046.json').relative_to(old.ROOT)}")


# ---------------------------------------------------------------- self-test

class Pretend:
    """Stands in for the engine. A made-up state holds the token, its place in its chat and a number made from all tokens before it."""

    def __init__(self):
        self.chats, self.now, self.last = {}, 0.0, []

    def clock(self):
        return self.now

    def tokenize(self, text, special=False):
        return [zlib.crc32(x.encode()) % 50000 for x in re.findall(r"<\|\w+\|>|</?think>|\n+|\w+|[^\w\n]", text)]

    def feed(self, chats, tokens, scored):
        assert len(chats) == len(tokens) == len(scored) <= 512 and sum(scored) <= 42
        self.now += 0.3 + 0.0085 * len(tokens)
        states, self.last = np.zeros((len(tokens), DIM), np.float32), []
        for i, (chat, token, wanted) in enumerate(zip(chats, tokens, scored)):
            history = self.chats.setdefault(chat, [])
            history.append(token)
            states[i, :3] = token, len(history) - 1, sum(history) % 10007
            self.last.append((31 * sum(history) + len(history)) % 50000 if wanted else None)
        return states

    def best(self, i):
        return self.last[i], self.last[i] % 211 == 0

    def twin(self, chat, other):
        self.chats[other] = list(self.chats[chat])

    def drop(self, chat):
        self.chats.pop(chat, None)


def check(work):
    import bench
    import winsys
    work.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1)
    missing = [name for module, names in ((bench, "tagged engine_lock other_engines"), (winsys, "Counters laptop on_ac memory"))
               for name in names.split() if not hasattr(module, name)]
    assert not missing and bench.tagged("x", 7) == "[Request 000007]\n\nx", f"the harness has changed: {missing}"
    old.library()
    print("harness and official DLLs: ok")

    x = rng.normal(size=(300, 2016)).astype(np.float32)
    assert np.allclose(np.concatenate([unpack(part) for part in halves(x)], 1), old.stored(x), rtol=1e-5, atol=1e-7), "packing"
    for size, n in ((248320, 8192), (8192, 512), (512, 16), (100, 16), (16, 16)):
        scores = rng.normal(size=size).astype(np.float32)
        assert np.array_equal(best(scores, n), np.sort(np.argsort(scores)[size - n:])), "picking"
    print("packing and picking: ok")

    # a made-up table with 6,000 rows, and all steps against a plain calculation
    rows, k, form = 6016, 64, (1024, 128)
    words = rng.integers(0, 256, (rows, 16, 210), np.uint8)
    words[..., 208:210] = np.array([2e-4], "<f2").view(np.uint8)
    data = old.q6_k(words)
    words = words.reshape(rows, -1)
    state = rng.normal(size=DIM).astype(np.float32)
    truth = data @ state
    turn = (0.01 * rng.normal(size=(2 * k, DIM))).astype(np.float16)
    copy = [pack(0.02 * truth.std() * rng.normal(size=(rows, k))) for _ in range(2)]
    write_side_file(work / "made-up.gguf", turn, copy, words)
    side = Side(work / "made-up.gguf")
    assert all(np.array_equal(a, b) for a, b in zip(side.turn + side.copy, [turn[:k], turn[k:], *copy])), "side file"
    assert np.array_equal(np.frombuffer(side.file.bytes_of("rows.sample"), np.uint8), words[::rows // 64].ravel()), "sample of rows"
    assert np.allclose(side.rough(state[None])[0], unpack(copy[0]) @ (turn[:k].astype(np.float32) @ state), rtol=1e-3, atol=1e-3), "rough scores"
    rough = (truth + 0.2 * truth.std() * rng.normal(size=rows)).astype(np.float32)
    chain = Chain(words, side, form)
    token = chain(rough, state)
    first = np.sort(np.argsort(rough)[-form[0]:])
    more = rough[first] + side.further(state, first)
    size = np.abs(truth).max()
    assert np.array_equal(chain.first, first) and np.abs(chain.more - more).max() < 0.02 * size, "further columns"
    assert np.abs(chain.exact - truth[chain.final]).max() < 0.02 * size, "exact scores"
    assert token == truth.argmax() and abs(chain.sure.max() - truth.max()) < 1e-3 * size, "the best token"
    table = old.Made(data)
    assert gap(table, side, rough, state, token, truth.max(), form) is None, "a token that is kept"
    behind = gap(table, side, -100 * truth, state, token, truth.max(), form)  # turned round, so the best tokens come last
    assert behind > truth.max() - np.median(truth), "a token that is lost"
    print("side file and the processor's steps: ok")

    prompts, more = chosen()
    for chats in (40, 8):
        engine, notes = Pretend(), Notes(work)
        done, speed = collect(engine, notes, prompts, more, chats, 215, engine.clock)
        about, states = notes.about[:notes.at], np.array(notes.states[:notes.at, :3])
        assert engine.now < 225 and about[:, 1].min() == old.SKIP and (states[:, 1] == about[:, 1]).all(), "places"
        for number, text in enumerate(done):
            mine = about[:, 0] == number
            for part, written in enumerate(text["answer_tokens"], 1):
                this = np.nonzero(mine & (about[:, 2] == part))[0]
                assert len(this) == written > 0 and (np.diff(about[this, 1]) == 1).all(), "answers"
                assert (states[this[1:], 0] == about[this[:-1], 3]).all(), "every written token is read next"
            shared = about[mine & (about[:, 2] == 0), 1]
            assert len(text["answer_tokens"]) == 2 or len(set(shared.tolist())) == len(shared), "a text is read once"
        answers = sum(sum(t["answer_tokens"]) for t in done)
        print(f"{chats} chats, made-up engine: {notes.at} positions, {answers} of them in answers, from {len(done)} texts in {engine.now:.0f} s")
        assert len(done) >= 20 and (chats == 8 or notes.at >= WANTED), "enough positions"
        del notes
    print(f"all checks passed, at most {old.peak_ram()} MiB of RAM")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("check", "fit", "engine", "count"))
    p.add_argument("--work", type=Path, required=True, help="folder for temporary files, the same for all steps")
    a = p.parse_args()
    {"check": check, "fit": fit, "engine": run_engine, "count": count}[a.step](a.work)


if __name__ == "__main__":
    main()
