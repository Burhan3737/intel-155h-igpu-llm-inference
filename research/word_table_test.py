r"""Offline test of idea N10: a copy of the 9B's word table with fewer columns. Predictions and pass limit: research\word-table.md

    python -I -B research\word_table_test.py check               checks the maths with made-up numbers, a few seconds, no engine
    python -I -B research\word_table_test.py texts               shows which texts it would read, no engine
    python -I -B research\word_table_test.py prepare --work DIR  optional: does a part of the maths that needs only the table
    python -I -B research\word_table_test.py states --work DIR   reads texts with the official engine and saves the final states.
                                                                 Under 4 minutes, holds the engine lock
    python -I -B research\word_table_test.py prices --work DIR   times the parts with the official engine, about a minute. Nothing
                                                                 else may run beside it
    python -I -B research\word_table_test.py maths --work DIR    counts the misses. Processor only, about 10 minutes
    python -I -B research\word_table_test.py margins --work DIR  the same for a number of candidates that varies, 4 minutes
    python -I -B research\word_table_test.py processor --work DIR  times picking and exact scoring on the processor, half a minute
    python -I -B research\word_table_test.py side --out FILE     writes the real side file for a patched engine, under a minute

DIR takes about 1 GB of temporary files. Results go to results\word-table\. Needs numpy and scipy, and stays below 8 GB of RAM.

Words: a final state is the 4,096 numbers that the 9B multiplies with its word table (tensor output.weight). The small copy gives
every token a rough score, and the N tokens with the best rough scores are the candidates. A miss is a state whose best token is
not among them.

Which texts: the copy is fitted on llama.cpp's own documents and code and on stored answers to our own five prompts. It is tested
on the 15 prompts drawn from Spec-Bench and on their answers from the official session. Held-out prompts are never read.
"""
import argparse
import contextlib
import ctypes as C
import datetime as dt
import itertools
import json
import os
import statistics
import struct
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "16")  # measured: about a third faster than 6 or 20 threads

import numpy as np  # noqa: E402
from scipy.linalg import eigh  # noqa: E402
from scipy.special import betaincinv  # noqa: E402

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path += [str(ROOT / "research"), str(ROOT / "bench")]
from trim_mtp import Gguf  # noqa: E402

ENGINE = ROOT / "engines" / "llama.cpp-b13683-vulkan"
SOURCE = ROOT / "engines" / "src" / "llama.cpp-b13683" / "src"
MODEL = ROOT / "models" / "gguf" / "Qwen3.5-9B-Q4_K_M.gguf"
OUT = ROOT / "results" / "word-table"
DIM, VOCAB = 4096, 248320

OWN = ("code", "factual", "summary", "creative", "reasoning")  # our own prompts, used for fitting only
CHAT = "<|im_start|>user\n{}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
FIT_FILES = ("tools/server/README.md", "src/llama-sampler.cpp", "CONTRIBUTING.md", "convert_hf_to_gguf.py", "docs/build.md",
             "docs/function-calling.md")
FIT_TOKENS = 1024    # per file
SKIP = 16            # the first tokens of a text have almost no context, so their states are left out
READ_S = 210         # seconds after the start: no new text
COOL_MS = 168        # a one-token pass on the cool laptop (E020), to translate the times of a hot one

COLUMNS = (256, 512, 1024, 2048)         # K, how many columns the small copy has
MIDDLE = (512, 1024)                     # the sizes that are timed and compared
CANDIDATES = (16, 64, 256, 1024, 4096)   # N
BONUS = (0, 1, 2)       # lifts tokens for which the copy leaves out much, in units of the usual left-out score
MARGIN_COLUMNS, MARGINS = (1024,), (2, 4, 6, 8, 10, 12)  # K and M, for a number of candidates that varies
HARD = 0.32             # a lost token that is better by more than this is a hard miss
PICKED = "word table, best 64 picked on the GPU"
POWER, SHRINK = 1.0, 0.1
TWICE, ERROR = 32, 0.08  # the first columns matter most, so the copy also stores their rounding error, in units of ERROR
POOL = ThreadPoolExecutor(12)


# ---------------------------------------------------------------- the engine, called directly

I, F, B, P = C.c_int32, C.c_float, C.c_bool, C.c_void_p
LOG = C.CFUNCTYPE(None, C.c_int, C.c_char_p, P)


def c_struct(name, *fields):
    return type(name, (C.Structure,), {"_fields_": [(field, kind) for kind, names in fields for field in names.split()]})


# Same order as in include/llama.h of build b13683. library() checks the layout against the DLL's own default values.
ModelParams = c_struct(
    "ModelParams", (P, "devices tensor_buft_overrides"), (I, "n_gpu_layers split_mode load_mode lazy_mode main_gpu"),
    (P, "tensor_split progress_callback progress_callback_user_data kv_overrides"),
    (B, "vocab_only check_tensors use_extra_bufts no_host no_alloc load_mtp"))
ContextParams = c_struct(
    "ContextParams", (C.c_uint32, "n_ctx n_batch n_ubatch n_seq_max n_rs_seq n_outputs_max n_outputs_max_per_seq"),
    (I, "n_threads n_threads_batch ctx_type rope_scaling_type pooling_type attention_type flash_attn_type"),
    (F, "rope_freq_base rope_freq_scale yarn_ext_factor yarn_attn_factor yarn_beta_fast yarn_beta_slow"),
    (C.c_uint32, "yarn_orig_ctx"), (P, "cb_eval cb_eval_user_data"), (I, "type_k type_v"), (C.c_size_t, "moe_cache_size"),
    (F, "moe_cache_cpu_share"), (P, "kv_offload_dir abort_callback abort_callback_data"),
    (B, "embeddings offload_kqv no_perf op_offload swa_full kv_unified"), (P, "samplers"), (C.c_size_t, "n_samplers"),
    (P, "ctx_other"))
Batch = c_struct("Batch", (I, "n_tokens"), (C.POINTER(I), "token"), (P, "embd pos n_seq_id seq_id"),
                 (C.POINTER(C.c_int8), "logits"))
ChainParams = c_struct("ChainParams", (B, "no_perf"))
DEFAULTS = {"n_ctx": 512, "n_batch": 2048, "n_ubatch": 512, "n_seq_max": 1, "n_outputs_max": 0, "n_outputs_max_per_seq": 1,
            "ctx_type": 0, "pooling_type": -1, "flash_attn_type": -1, "yarn_beta_slow": -1.0, "yarn_orig_ctx": 0, "type_k": 1,
            "type_v": 1, "moe_cache_size": 0, "embeddings": False, "offload_kqv": True, "no_perf": True, "op_offload": True,
            "swa_full": True, "kv_unified": False, "n_samplers": 0, "ctx_other": None}
FUNCTIONS = [  # name, result, arguments
    ("llama_log_set", None, LOG, P),
    ("llama_backend_init", None),
    ("llama_model_default_params", ModelParams),
    ("llama_context_default_params", ContextParams),
    ("llama_model_load_from_file", P, C.c_char_p, ModelParams),
    ("llama_init_from_model", P, P, ContextParams),
    ("llama_model_get_vocab", P, P),
    ("llama_tokenize", I, P, C.c_char_p, I, C.POINTER(I), I, B, B),
    ("llama_get_memory", P, P),
    ("llama_memory_clear", None, P, B),
    ("llama_decode", I, P, Batch),
    ("llama_synchronize", None, P),
    ("llama_set_embeddings_nextn", None, P, B, B),
    ("llama_get_embeddings_nextn", C.POINTER(F), P),
    ("llama_get_logits_ith", C.POINTER(F), P, I),
    ("llama_adapter_lora_init", P, P, C.c_char_p),
    ("llama_set_adapters_lora", I, P, C.POINTER(P), C.c_size_t, C.POINTER(F)),
    ("llama_sampler_chain_default_params", ChainParams),
    ("llama_sampler_chain_init", P, ChainParams),
    ("llama_sampler_chain_add", None, P, P),
    ("llama_sampler_init_top_k", P, I),
    ("llama_set_sampler", B, P, I, P),
    ("llama_free", None, P),
    ("llama_model_free", None, P),
]


def library():
    """The official DLLs of build b13683 and their default settings. No model, no graphics unit: this starts no engine yet."""
    os.add_dll_directory(str(ENGINE))
    ggml, llama = C.CDLL(str(ENGINE / "ggml.dll")), C.CDLL(str(ENGINE / "llama.dll"))
    ggml.ggml_backend_load_all_from_path.restype, ggml.ggml_backend_load_all_from_path.argtypes = None, [C.c_char_p]
    for name, result, *arguments in FUNCTIONS:
        function = getattr(llama, name)
        function.restype, function.argtypes = result, arguments
    model, context = llama.llama_model_default_params(), llama.llama_context_default_params()
    seen = {name: getattr(context, name) for name in DEFAULTS}
    if seen != DEFAULTS or (model.n_gpu_layers, model.use_extra_bufts, model.load_mtp) != (-1, True, False):
        raise SystemExit(f"The structures do not fit this llama.dll: {seen}")
    return ggml, llama, model, context


class Engine:
    """The official engine, without any change to it or to the model file."""

    def __init__(self):
        ggml, self.lib, model, context = library()
        self.log = []
        self.logger = LOG(lambda level, text, data: self.log.append(text or b""))  # has to live as long as the engine
        self.lib.llama_log_set(self.logger, None)
        ggml.ggml_backend_load_all_from_path(str(ENGINE).encode())
        self.lib.llama_backend_init()
        self.model = self.lib.llama_model_load_from_file(str(MODEL).encode(), model)
        context.n_ctx, context.n_batch, context.n_ubatch = 4096, 512, 512
        context.n_outputs_max = context.n_outputs_max_per_seq = 8
        context.n_threads = context.n_threads_batch = 6
        self.context = self.lib.llama_init_from_model(self.model, context) if self.model else None
        if not self.context:
            raise SystemExit("The engine did not load:\n" + b"".join(self.log[-30:]).decode("utf-8", "replace"))
        self.vocab = self.lib.llama_model_get_vocab(self.model)

    def tokenize(self, text, special=False):
        raw = text.encode()
        room = (I * (len(raw) + 8))()
        n = self.lib.llama_tokenize(self.vocab, raw, len(raw), room, len(room), False, special)
        if n < 0:
            raise RuntimeError("tokenizing failed")
        return room[:n]

    def forget(self):
        self.lib.llama_memory_clear(self.lib.llama_get_memory(self.context), True)

    def decode(self, tokens, scored):
        """One pass. scored: 1 for every token that is to be multiplied with the word table."""
        n = len(tokens)
        code = self.lib.llama_decode(self.context, Batch(n, (I * n)(*tokens), None, None, None, None, (C.c_int8 * n)(*scored)))
        if code:
            raise RuntimeError(f"llama_decode returned {code}")

    def read(self, tokens):
        """The final states of all tokens, and the engine's own scores after the last one."""
        self.forget()
        states = np.empty((len(tokens), DIM), np.float32)
        for a in range(0, len(tokens), 512):
            part = tokens[a:a + 512]
            self.decode(part, [0] * (len(part) - 1) + [int(a + 512 >= len(tokens))])
            self.lib.llama_synchronize(self.context)
            states[a:a + len(part)] = np.ctypeslib.as_array(self.lib.llama_get_embeddings_nextn(self.context), (len(part), DIM))
        return states, np.ctypeslib.as_array(self.lib.llama_get_logits_ith(self.context, -1), (VOCAB,)).copy()

    def passes(self, n, scored):
        """Milliseconds of six equal passes. Two more come before them, in which the engine records its GPU commands."""
        self.forget()
        times = []
        for _ in range(8):
            start = time.perf_counter()
            self.decode([1000] * n, [int(scored)] * n)
            self.lib.llama_synchronize(self.context)
            times.append(round(1000 * (time.perf_counter() - start), 2))
        return times[2:]

    def adapters(self, *files):
        n = len(files)
        self.lib.llama_set_adapters_lora(self.context, (P * max(n, 1))(*files), n, (F * max(n, 1))(*[1.0] * n))

    def close(self):
        self.lib.llama_free(self.context)
        self.lib.llama_model_free(self.model)


def write_side_file(path, k, rotation=None, copy=(), notes=()):
    """A side file as the engine would load it with --lora: the rotation in 16 bits and a small copy with k columns in Q4_0. Without
    data, all values are zero. That is enough to time it, because the engine computes with them all the same."""
    def text(s):
        return struct.pack("<Q", len(s)) + s.encode()

    meta = {"general.type": "adapter", "general.architecture": "qwen35", "adapter.type": "lora", **dict(notes)}
    parts = [("output.weight.lora_a", DIM, k, 1, DIM * k * 2), ("output.weight.lora_b", k, VOCAB, 2, VOCAB * k // 32 * 18)]
    head, at = b"GGUF" + struct.pack("<IQQ", 3, len(parts), len(meta)), 0
    for key, value in meta.items():
        head += text(key) + struct.pack("<I", 8) + text(value)
    for name, columns, rows, kind, size in parts:
        head += text(name) + struct.pack("<IQQIQ", 2, columns, rows, kind, at)
        at += -(-size // 32) * 32
    start = -(-len(head) // 32) * 32
    with open(path, "wb") as f:
        f.write(head)
        f.truncate(start + at)
        if rotation is not None:
            f.seek(start)
            f.write(rotation)
            for piece in copy:  # DIM * k * 2 is a multiple of 32, so the copy follows without a gap
                f.write(piece)


def price(engine, work, deadline):
    """Milliseconds per pass: without the word table, with it, with picking the best 64 on the GPU, and with small copies computed
    on top of it. Three turns, so that the laptop's changing temperature hits all of them alike."""
    copies = {}
    for k in MIDDLE:
        write_side_file(work / f"zeros-{k}.gguf", k)
        copies[k] = engine.lib.llama_adapter_lora_init(engine.model, str(work / f"zeros-{k}.gguf").encode())
        if not copies[k]:
            raise RuntimeError("the side file did not load")

    def picker():
        """A new one every time: the engine ends itself if the same one is attached twice."""
        chain = engine.lib.llama_sampler_chain_init(engine.lib.llama_sampler_chain_default_params())
        engine.lib.llama_sampler_chain_add(chain, engine.lib.llama_sampler_init_top_k(64))
        return chain

    setups = [("no scores", 0, (), None), ("word table", 1, (), None), (PICKED, 1, (), picker)]
    setups += [(f"word table and {k} columns", 1, (copies[k],), None) for k in copies]
    times = {}
    for _ in range(3):
        for n in (1, 8):
            for name, scored, files, sampler in setups:
                if time.monotonic() > deadline:
                    return times
                engine.adapters(*files)
                engine.lib.llama_set_sampler(engine.context, 0, sampler and sampler())
                times.setdefault(f"{n} | {name}", []).extend(engine.passes(n, scored))
    return times


# ---------------------------------------------------------------- the texts

def common(a, b):
    return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))


def question(name, number):
    """The finished prompt, exactly as the harness sends it. The harness refuses held-out prompts here."""
    import bench
    return CHAT.format(bench.tagged(bench.load_prompt(name), number))


def stored_answers():
    """(prompt name, its full text, answer as tokens, answer as text) for our own five prompts, from the tests that counted
    accepted guesses."""
    for folder in ("drafting-ideas", "feasibility"):
        for path in sorted((ROOT / "results" / folder).glob("*.json")):
            data = json.loads(path.read_text("utf-8"))
            for a in data.get("answers", ()) if isinstance(data, dict) else ():
                if a.get("prompt") in OWN and a.get("token_ids"):
                    yield a["prompt"], question(a["prompt"], a["number"]), a["token_ids"], a["text"]


def session_answers():
    """The same for the 15 drawn prompts, from the runs that the state file of the official session names."""
    import bench
    state = json.loads((ROOT / "results" / "official-session" / "state.json").read_text("utf-8"))
    for run in state["runs"]:
        if run["status"] != "ok":
            continue
        record = json.loads((ROOT / "results" / "raw" / f"{run['run_id']}.json").read_text("utf-8"))
        for a in record["repetitions"]:
            if a["phase"] == "measured" and a["prompt"] not in OWN:
                prompt = question(a["prompt"], a["number"])
                if bench.digest(prompt) != a["prompt_sha256"]:
                    raise SystemExit(f"{a['prompt']}: this is not the text that the session sent")
                yield a["prompt"], prompt, [int(x) for x in (a["output_token_ids"] or "").split()], a["output_text"]


def texts(tokenize):
    """What to read. First everything to fit on and one answer to every test prompt, mixed, so that both get the same share if
    the time runs out. Then further answers to the test prompts, those with the largest share of new states first."""
    def sequences(kind, answers):
        """Equal beginnings give equal states, so of a further answer to the same prompt only the new part counts."""
        earlier, out = {}, []
        for name, prompt, ids, text in answers:
            prompt, answer = tokenize(prompt, True), ids or tokenize(text)
            others = earlier.setdefault(tuple(prompt), [])
            same = max((common(answer, other) + 1 for other in others), default=0)
            if len(answer) - same >= 100 and len(prompt) + len(answer) <= 4000:
                out.append({"kind": kind, "name": name, "tokens": prompt + answer, "answer": len(prompt), "turn": len(others),
                            "first": len(prompt) - 1 + same if others else min(SKIP, len(prompt) - 1)})
                others.append(answer)
        return out

    own = [s for s in sequences("fit", stored_answers()) if not s["turn"]]
    files = []
    for name in FIT_FILES:
        tokens = tokenize((SOURCE / name).read_text("utf-8", "replace")[:20000])[:FIT_TOKENS]
        files.append({"kind": "fit", "name": name, "tokens": tokens, "answer": len(tokens), "turn": 0, "first": SKIP})
    fit = [s for pair in itertools.zip_longest(files, own) for s in pair if s]
    test = sequences("test", session_answers())
    once, more = [s for s in test if not s["turn"]], [s for s in test if s["turn"]]
    order = [((i + 0.5) / len(group), s) for group in (once, fit) for i, s in enumerate(group)]
    return [s for _, s in sorted(order, key=lambda x: x[0])] + sorted(more, key=lambda s: s["first"] / len(s["tokens"]))


def show_texts():
    """Without the engine, four characters stand for one token."""
    plan, read, count = texts(lambda text, special=False: [hash(text[i:i + 4]) % VOCAB for i in range(0, len(text), 4)]), 0, {}
    print("kind  text                                 answer  tokens  new states | so far: tokens, states to fit, states to test")
    for s in plan:
        new = len(s["tokens"]) - 1 - s["first"]
        read += len(s["tokens"])
        count[s["kind"]] = count.get(s["kind"], 0) + new
        print(f"{s['kind']:5} {s['name'][:36]:36} {s['turn'] + 1:6} {len(s['tokens']):7} {new:11} | "
              f"{read:6} {count.get('fit', 0):6} {count.get('test', 0):6}")


def conditions(winsys):
    counters = winsys.Counters()
    zones = counters.read().get("thermal_c", {})
    counters.close()
    return {"time": f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}", "lid": winsys.laptop()["lid"], "on_ac": winsys.on_ac(),
            "thermal_c": zones, "free_ram_mib": winsys.memory()["available_mib"]}


def processor_load(seconds=3):
    """How busy the processor is, in percent of all cores."""
    def now():
        idle, kernel, user = C.c_uint64(), C.c_uint64(), C.c_uint64()
        C.WinDLL("kernel32").GetSystemTimes(C.byref(idle), C.byref(kernel), C.byref(user))
        return idle.value, kernel.value + user.value  # the time of the kernel includes idle time
    a = now()
    time.sleep(seconds)
    b = now()
    return round(100 * (1 - (b[0] - a[0]) / (b[1] - a[1])), 1)


def use_engine(work, job, seconds, name="Word table test (E033)", kind=Engine, free_mib=9000, holder=None):
    """Runs job(engine, begin) while this script holds the engine lock, and ends the process if that takes too long. holder: the
    number of the process that started this one, if that one already holds the lock."""
    import bench
    import winsys
    begin, before = time.monotonic(), conditions(winsys)
    if bench.other_engines() or before["free_ram_mib"] < free_mib:
        raise SystemExit(f"Not started. Other engines: {bench.other_engines() or 'none'}. Free RAM: {before['free_ram_mib']} MiB")
    if holder and f"pid {holder}." not in (bench.lock_owner(bench.ROOT / bench.LOCK) or ""):
        raise SystemExit(f"Not started: process {holder} does not hold the engine lock")
    work.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with contextlib.nullcontext() if holder else bench.engine_lock(f"{name}, under {seconds / 60:.0f} minutes"):
        emergency = threading.Timer(seconds, os._exit, [3])  # a lock without its process counts as left over
        emergency.daemon = True
        emergency.start()
        engine = kind()
        print(f"loaded after {time.monotonic() - begin:.0f} s", flush=True)
        engine.lib.llama_set_embeddings_nextn(engine.context, True, False)  # the states of all tokens, not only of scored ones
        record = job(engine, begin)
        buffers = [x.strip() for x in b"".join(engine.log).decode("utf-8", "replace").splitlines() if "buffer size" in x]
        engine.close()
        emergency.cancel()
    seconds = round(time.monotonic() - begin)
    print(f"engine free again after {seconds} s, at most {peak_ram()} MiB of RAM")
    return {**record, "before": before, "after": conditions(winsys), "seconds": seconds, "peak_ram_mib": peak_ram(), "engine_buffers": buffers}


def collect(work):
    def job(engine, begin):
        plan, done, scores, at = texts(engine.tokenize), [], [], 0
        total = sum(len(s["tokens"]) - 1 - s["first"] for s in plan)
        states = np.lib.format.open_memmap(work / "states.npy", "w+", np.float32, (total, DIM))
        for s in plan:
            if time.monotonic() - begin > READ_S:
                break
            rows, last = engine.read(s["tokens"][:-1])  # the state of each token predicts the next one
            rows = rows[s["first"]:]
            states[at:at + len(rows)] = rows
            done.append({**s, "at": at})
            at += len(rows)
            if len(scores) < 12:
                scores.append(last)
        states.flush()
        np.save(work / "scores.npy", np.stack(scores))
        (work / "read.json").write_text(json.dumps(done), encoding="utf-8")
        print(f"{at} states from {len(done)} of {len(plan)} texts after {time.monotonic() - begin:.0f} s", flush=True)
        return {"what": "What the step states has read", "states": at, "texts_read": len(done), "texts_planned": len(plan)}

    record = use_engine(work, job, READ_S + 30)
    (OUT / "states.json").write_text(json.dumps(record, indent=1), encoding="utf-8", newline="\n")


def time_parts(work):
    """The states stay switched on here too. Without them, the engine would also skip most of the last layer for tokens that are not
    scored (crop_before_nextn in qwen35.cpp), and the word table would look dearer than it is."""
    for _ in range(20):
        load = processor_load()
        print(f"processor load {load}%", flush=True)
        if load < 5:
            break
    else:
        raise SystemExit("Not started: something else keeps the processor busy")
    record = use_engine(work, lambda engine, begin: {"all_ms": price(engine, work, begin + 100)}, 130)
    times = record.pop("all_ms")
    record = {"what": "Time of whole passes with the official build b13683. Differences between setups are what counts.",
              "processor_load_before": load, **record, "median_ms": {k: round(statistics.median(v), 1) for k, v in times.items()}, "all_ms": times}
    (OUT / "prices.json").write_text(json.dumps(record, indent=1), encoding="utf-8", newline="\n")
    print("ms per pass, for tokens per pass | what is computed. In brackets: the medians of the three turns")
    for name, ms in record["median_ms"].items():
        turns = [statistics.median(times[name][i:i + 6]) for i in range(0, len(times[name]), 6)]
        print(f"{ms:8.1f}  {name}  ({', '.join(f'{x:.1f}' for x in turns)})")


# ---------------------------------------------------------------- the maths

def parts(n, step=256):
    return [slice(a, min(a + step, n)) for a in range(0, n, step)]


def side_by_side(function, slices):
    list(POOL.map(function, slices))


def q6_k(raw):
    """Rows stored in the engine's 6-bit format Q6_K, as numbers (dequantize_row_q6_K in ggml-quants.c)."""
    b = raw.reshape(-1, 210)  # 256 weights: 128 bytes with the lower 4 bits, 64 with the upper 2, 16 scales, one common scale
    q = np.empty((len(b), 8, 32), np.uint8)
    for half in range(2):
        low, high = b[:, 64 * half:64 * half + 64], b[:, 128 + 32 * half:160 + 32 * half]
        for part in range(4):
            side = low[:, 32 * (part % 2):32 * (part % 2) + 32]
            q[:, 4 * half + part] = ((side & 15) if part < 2 else (side >> 4)) | (((high >> (2 * part)) & 3) << 4)
    scale = b[:, 192:208].view(np.int8) * b[:, 208:210].copy().view("<f2").astype(np.float32)
    return ((q.reshape(-1, 16, 16).astype(np.float32) - 32) * scale[:, :, None]).reshape(len(raw), -1)


def q4_0(x):
    """The same numbers after a trip through the engine's 4-bit format Q4_0 (quantize_row_q4_0_ref in ggml-quants.c)."""
    out = np.empty(x.shape, np.float32)

    def work(s):
        b = x[s].reshape(-1, 32)
        step = np.take_along_axis(b, np.abs(b).argmax(1)[:, None], 1) / -8
        inverse = np.divide(1, step, out=np.zeros_like(step), where=step != 0)
        q = np.minimum(15, (b * inverse + 8.5).astype(np.int8))
        out[s] = ((q - 8) * step.astype(np.float16).astype(np.float32)).reshape(out[s].shape)
    side_by_side(work, parts(len(x)))
    return out


class Table:
    """The word table, decoded step by step, because as 32-bit numbers it would take 4 GB."""
    step = 8192

    def __init__(self, path):
        self.file = Gguf(path)
        (self.cols, self.rows), kind, _ = self.file.tensors["output.weight"]
        if kind != 14:
            raise SystemExit("output.weight is not stored as Q6_K")
        self.raw = np.frombuffer(self.file.bytes_of("output.weight"), np.uint8).reshape(self.rows, -1, 210)
        self.mean = np.zeros(self.cols, np.float32)

    def take(self, which):
        """Chosen rows minus the mean row. That shifts all scores of a state by the same amount, so their order stays."""
        raw = self.raw[which]
        out = np.empty((len(raw), self.cols), np.float32)

        def work(s):
            out[s] = q6_k(raw[s]) - self.mean
        side_by_side(work, parts(len(raw)))
        return out

    def steps(self):
        for a in range(0, self.rows, self.step):
            yield a, self.take(slice(a, min(a + self.step, self.rows)))


def gram(table, file=None):
    """Sets the mean row, and returns how the columns of the table vary together. file keeps both for the next time."""
    if file and file.exists():
        saved = np.load(file)
        table.mean = saved["mean"]
        return saved["square"]
    total, square = np.zeros(table.cols), np.zeros((table.cols, table.cols), np.float32)
    for _, rows in table.steps():
        total += rows.sum(0, dtype=np.float64)
        square += rows.T @ rows
    mean = (total / table.rows).astype(np.float32)
    table.mean = mean
    square -= table.rows * np.outer(mean, mean)
    if file:
        np.savez(file, mean=mean, square=square)
    return square


def exact(table, states, keep=16):
    """Per state the tokens with the best exact scores, best first, and these scores."""
    ids, top = np.zeros((len(states), keep), np.int64), np.full((len(states), keep), -np.inf, np.float32)
    room = np.empty((len(states), table.step), np.float32)  # new memory for every step would cost more time than the maths
    for a, rows in table.steps():
        scores = np.matmul(states, rows.T, out=room[:, :len(rows)])

        def work(s):
            new = np.argpartition(scores[s], -keep, axis=1)[:, -keep:]
            both = np.concatenate([top[s], np.take_along_axis(scores[s], new, 1)], 1)
            order = np.argsort(-both, axis=1)[:, :keep]
            top[s], ids[s] = np.take_along_axis(both, order, 1), np.take_along_axis(np.concatenate([ids[s], new + a], 1), order, 1)
        side_by_side(work, parts(len(states)))
    return ids, top


def spread(states=None, square=None):
    size, axes = eigh(states.T @ states / len(states) if square is None else square, driver="evd", check_finite=False)
    return np.maximum(size, 0), axes


class Copy:
    """row @ to_rows and state @ to_state are short vectors whose product comes close to the exact score, best columns first.

    power says how much the fit favours the directions in which real final states vary. 0 looks at the table alone, as in the paper
    of 2017. 1 gives the smallest mean error for the states it was fitted on."""

    def __init__(self, spectrum, square, n_rows, states=None, power=POWER):
        size, axes = spectrum
        size = (1 - SHRINK) * size + SHRINK * size[:-1].mean()  # new states also vary where the fitted ones hardly did
        root = size ** (power / 2)
        weight, turn = eigh((axes * root).T @ square @ (axes * root), driver="evd", check_finite=False)
        weight, turn = np.maximum(weight[::-1], weight[-1] * 1e-9), turn[:, ::-1].copy()  # a copy, or the products get very slow
        usual = np.sqrt(weight / n_rows)
        self.to_rows = (axes * root) @ turn / usual   # all columns of the copy get the same usual size, which suits 4 bits
        self.to_state = (axes / root) @ turn * usual
        if states is not None:  # only for the bonus
            short = states @ self.to_state
            self.mean, self.square = short.mean(0), (short * short).mean(0)

    def states(self, states, columns):
        """The short states, with the first ones twice, to go with stored()."""
        short = states @ self.to_state[:, :columns - TWICE]
        return np.concatenate([short[:, :TWICE], ERROR * short[:, :TWICE], short[:, TWICE:]], 1)

    def one(self, short, columns):
        """Per state a number close to 1, made of the same columns. Through it, the copy can hold a fixed bonus per token."""
        used = np.r_[0:TWICE, 2 * TWICE:columns]
        weights = (self.mean / self.square)[:columns - TWICE]
        return short[:, used] @ weights / (self.mean[:columns - TWICE] @ weights)

    def left_out(self, squares, columns):
        """Per token the usual size of the score that the first columns leave out. squares: (row @ to_rows) ** 2"""
        return np.sqrt(squares[:, columns - TWICE:] @ self.square[columns - TWICE:])


def stored(short, rounding=True):
    """What the engine would read: the first columns, their rounding error, then the rest, all in Q4_0."""
    first = short[:, :TWICE]
    if not rounding:
        return np.concatenate([first, np.zeros_like(first), short[:, TWICE:]], 1)
    kept = q4_0(first)
    return np.concatenate([kept, q4_0((first - kept) / ERROR), q4_0(short[:, TWICE:])], 1)


def ranks(table, copy, states, ids, columns, bonuses=(0,), rounding=True, keep=None):
    """{(K, bonus): per state, how many tokens have a better rough score than the truly best one}"""
    n, bonus = len(states), any(bonuses)
    to_rows = copy.to_rows if bonus else copy.to_rows[:, :max(columns) - TWICE]
    short = copy.states(states, max(columns))
    best, where = np.unique(ids[:, 0], return_inverse=True)
    best_rows = table.take(best) @ to_rows
    best_stored = stored(best_rows[:, :max(columns) - TWICE], rounding)[where]
    limits, rough, low = {}, np.zeros(n, np.float32), 0  # the rough score of the truly best token, bonus included
    lifts = {}
    for k in columns:
        rough = rough + np.einsum("ij,ij->i", short[:, low:k], best_stored[:, low:k])
        low = k
        for z in bonuses:
            lifts[k, z] = z * copy.one(short, k) if z else 0
            limits[k, z] = rough + lifts[k, z] * copy.left_out(best_rows ** 2, k)[where] if z else rough
    counts = {name: np.zeros(n, np.int64) for name in limits}
    block, few = 1024, 16
    sums, new = (np.empty((block, table.step), np.float32) for _ in range(2))  # used again: new memory is slow
    for a, rows in table.steps():
        rows = rows @ to_rows
        x, left = stored(rows[:, :max(columns) - TWICE], rounding), {}
        if bonus:
            squares = rows * rows
            left = {k: copy.left_out(squares, k) for k in columns}
        if keep is not None:
            keep["copy"][a:a + len(x)] = x
            for k in left:
                keep["left", k][a:a + len(x)] = left[k]
        for now in parts(n, block):
            place = ids[now, 0] - a  # where the truly best tokens are, if they are among these rows
            m, low = len(place), 0
            for k in columns:
                np.matmul(short[now, low:k], x[:, low:k].T, out=(new if low else sums)[:m, :len(x)])

                def work(s):
                    lifted, better = np.empty((few, len(x)), np.float32), np.empty((few, len(x)), bool)
                    for t in parts(s.stop - s.start, few):  # so few states at once that everything stays in the cache
                        t = slice(s.start + t.start, s.start + t.stop)
                        scores, every, size = sums[t, :len(x)], slice(now.start + t.start, now.start + t.stop), t.stop - t.start
                        if low:
                            scores += new[t, :len(x)]
                        for i in np.nonzero((place[t] >= 0) & (place[t] < len(x)))[0]:
                            scores[i, place[t][i]] = -np.inf  # the best token does not compete with itself
                        for z in bonuses:
                            found = scores
                            if z:
                                found = np.multiply(lifts[k, z][every, None], left[k], out=lifted[:size])
                                found += scores
                            np.greater(found, limits[k, z][every, None], out=better[:size])
                            counts[k, z][every] += np.bitwise_count(np.packbits(better[:size], axis=1)).sum(1, dtype=np.int64)
                side_by_side(work, parts(m, 128))
                low = k
    return counts


def gaps(copy, keep, states, ids, top, k, z):
    """Per state and number of candidates: how much worse the best token found is than the truly best one. 0 if that one is found."""
    n_rows, out = len(keep["copy"]), []
    order = n_rows - np.array(CANDIDATES)
    for s in parts(len(states), 128):
        short = copy.states(states[s], k)
        one = copy.one(short, k)
        scores = np.empty((len(short), n_rows), np.float32)
        for r in parts(n_rows, 8192):
            scores[:, r] = short @ keep["copy"][r, :k].astype(np.float32).T
            if z:
                scores[:, r] += z * one[:, None] * keep["left", k][r]
        limit = np.partition(scores, order, axis=1)[:, order]
        found = np.take_along_axis(scores, ids[s], 1)[:, :, None] >= limit[:, None, :]  # state, one of its 16 best tokens, N
        first = np.where(found.any(1), found.argmax(1), top.shape[1] - 1)
        out.append(top[s][:, :1] - np.take_along_axis(top[s], first, 1))
    return np.concatenate(out) if out else np.zeros((0, len(CANDIDATES)))


def at_most(misses, n):
    """The highest true rate that still fits so few misses (95% confidence, Clopper-Pearson)."""
    return float(betaincinv(misses + 1, n - misses, 0.95)) if misses < n else 1.0


def peak_ram():
    """The most RAM this process has used so far, in MiB."""
    class Counters(C.Structure):  # PROCESS_MEMORY_COUNTERS
        _fields_ = [("cb", C.c_uint32), ("faults", C.c_uint32), ("peak", C.c_size_t), ("rest", C.c_size_t * 7)]
    counters, kernel = Counters(), C.WinDLL("kernel32")
    counters.cb = C.sizeof(counters)
    kernel.GetCurrentProcess.restype = P
    kernel.K32GetProcessMemoryInfo.argtypes = [P, P, C.c_uint32]
    kernel.K32GetProcessMemoryInfo(kernel.GetCurrentProcess(), C.byref(counters), counters.cb)
    return round(counters.peak / 2 ** 20)


def prepare(work):
    """The part of the maths that needs only the table. It can run before the states exist."""
    begin = time.monotonic()
    work.mkdir(parents=True, exist_ok=True)
    gram(Table(MODEL), work / "table.npz")
    print(f"table read in {time.monotonic() - begin:.0f} s, at most {peak_ram()} MiB of RAM")


def split(work):
    """Which state is what: the states to fit the copy on, and for all others their use, text, place in the text and the state itself."""
    plan, all_states = json.loads((work / "read.json").read_text("utf-8")), np.load(work / "states.npy", mmap_mode="r")
    fitting = [i for i, s in enumerate(plan) if s["kind"] == "fit"]
    checking = set(fitting[2::5])  # whole texts, kept out of the fit, to choose the bonus. The test texts choose nothing
    use, rows, text, place = [], [], [], []
    for i, s in enumerate(plan):
        for j in range(s["first"], len(s["tokens"]) - 1):
            use.append("check" if i in checking else s["kind"])
            rows.append(s["at"] + j - s["first"])
            text.append(i)
            place.append(j)
    use, rows, text, place = map(np.array, (use, rows, text, place))
    kept = use != "fit"
    return plan, all_states, np.array(all_states[rows[~kept]]), use[kept], text[kept], place[kept], np.array(all_states[rows[kept]])


def within(table, copy, states, ids, columns, margins):
    """Per K: the rough score of the truly best token, and the best rough score. Per (K, M): how many tokens come within M of the best
    rough score. That number is at most a little too high, because it starts from the best rough score among four good tokens."""
    n, low, sums4 = len(states), 0, 0
    rough, first, highest = {}, {}, {k: np.full(n, -np.inf, np.float32) for k in columns}
    counts = {(k, m): np.zeros(n, np.int64) for k in columns for m in margins}
    to_rows, short = copy.to_rows[:, :max(columns) - TWICE], copy.states(states, max(columns))
    good, where = np.unique(ids[:, :4], return_inverse=True)
    good_rows = np.concatenate([stored(table.take(good[p]) @ to_rows) for p in parts(len(good), 4096)])
    where = where.reshape(n, 4)
    for k in columns:
        sums4 = sums4 + np.stack([np.einsum("ij,ij->i", short[:, low:k], good_rows[where[:, c], low:k]) for c in range(4)], 1)
        rough[k], first[k], low = sums4[:, 0], sums4.max(1), k
    block, few = 1024, 16
    sums, new = (np.empty((block, table.step), np.float32) for _ in range(2))
    for _, rows in table.steps():
        x = stored(rows @ to_rows)
        for now in parts(n, block):
            size, low = now.stop - now.start, 0
            for k in columns:
                np.matmul(short[now, low:k], x[:, low:k].T, out=(new if low else sums)[:size, :len(x)])

                def work(s):
                    near = np.empty((few, len(x)), bool)
                    for a in range(s.start, s.stop, few):
                        t = slice(a, min(a + few, s.stop))
                        every, scores = slice(now.start + t.start, now.start + t.stop), sums[t, :len(x)]
                        if low:
                            scores += new[t, :len(x)]
                        highest[k][every] = np.maximum(highest[k][every], scores.max(1))
                        for m in margins:
                            np.greater_equal(scores, first[k][every, None] - m, out=near[:t.stop - t.start])
                            counts[k, m][every] += np.bitwise_count(np.packbits(near[:t.stop - t.start], axis=1)).sum(1, dtype=np.int64)
                side_by_side(work, parts(size, 128))
                low = k
    return rough, highest, counts


def margins(work):
    """A number of candidates that varies: all tokens whose rough score comes within M of the best rough score. Where the model is sure,
    these are few. Thought of after the main test, so its numbers need new texts before they count."""
    begin = time.monotonic()
    plan, _, fit_states, use, text, place, states = split(work)
    test = use == "test"
    text, place, states = text[test], place[test], states[test]
    writing = np.array([p >= plan[t]["answer"] - 1 for t, p in zip(text, place)])
    table = Table(MODEL)
    square = gram(table, work / "table.npz")
    ids, top = exact(table, states)
    print(f"exact scores after {time.monotonic() - begin:.0f} s", flush=True)
    copy = Copy(spread(fit_states), square, table.rows, fit_states)
    rough, highest, counts = within(table, copy, states, ids, MARGIN_COLUMNS, MARGINS)
    result = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "states": len(states), "in_answers": int(writing.sum()), "lines": []}
    print("|    K |  M | misses | hard, at most* | misses in answers | candidates: mean | median | 99% have at most | most | mean in answers |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    second = top[:, 0] - top[:, 1]  # * a miss is hard only if the second best token is worse by more than HARD, or is missing too
    for k in MARGIN_COLUMNS:
        lack = highest[k] - rough[k]
        low = top[:, 0] - rough[k]
        result[f"behind_{k}"] = {"rough_score_of_the_best_token_is_too_low_by": [float(low.mean()), float(low.std())],
                                 "most_behind_the_best_rough_score": sorted(map(float, lack))[-20:]}
        for m in MARGINS:
            c, missed = counts[k, m], lack > m
            line = {"k": k, "m": m, "misses": int(missed.sum()), "second_far": int((missed & (second > HARD)).sum()),
                    "misses_in_answers": int((missed & writing).sum()), "mean": float(c.mean()), "median": float(np.median(c)),
                    "p99": float(np.quantile(c, 0.99)), "most": int(c.max()), "mean_in_answers": float(c[writing].mean()),
                    "above_1024": int((c > 1024).sum()), "above_4096": int((c > 4096).sum())}
            result["lines"].append(line)
            print("| " + " | ".join(f"{v:.0f}" if isinstance(v, float) else str(v) for v in list(line.values())[:10]) + " |", flush=True)
    result["seconds"], result["peak_ram_mib"] = round(time.monotonic() - begin), peak_ram()
    (OUT / "margins.json").write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in result.items() if k.startswith("behind")}), f"{result['seconds']} s, at most {peak_ram()} MiB of RAM")


def fitted_square(work=None):
    """How the final states of the fitting texts vary together. This is all that a new copy needs from the engine, so it is kept, as
    the upper half of a symmetric table."""
    file, half = OUT / "states-square.npy", np.triu_indices(DIM)
    if not file.exists():
        if not work:
            raise SystemExit(f"{file} is missing. The steps states and side --work DIR make it")
        fit_states = split(work)[2]
        np.save(file, (fit_states.T @ fit_states / len(fit_states))[half])
    full = np.zeros((DIM, DIM), np.float32)
    full[half] = np.load(file)
    return full + np.triu(full, 1).T


def side(columns, out, work=None):
    """The real side file for a patched engine. Processor only."""
    begin = time.monotonic()
    os.add_dll_directory(str(ENGINE))
    pack = C.CDLL(str(ENGINE / "ggml-base.dll")).ggml_quantize_chunk
    pack.restype, pack.argtypes = C.c_size_t, [C.c_int, P, P, C.c_int64, C.c_int64, C.c_int64, P]
    table = Table(MODEL)
    square = gram(table, work and work / "table.npz")
    copy = Copy(spread(square=fitted_square(work)), square, table.rows)

    def pieces():
        for _, rows in table.steps():
            short = rows @ copy.to_rows[:, :columns - TWICE]
            first = short[:, :TWICE]
            short = np.ascontiguousarray(np.concatenate([first, (first - q4_0(first)) / ERROR, short[:, TWICE:]], 1), np.float32)
            packed = np.empty((len(short), columns // 32 * 18), np.uint8)
            assert pack(2, short.ctypes.data, packed.ctypes.data, 0, len(short), columns, None) == packed.nbytes
            yield packed.tobytes()

    rotation = copy.states(np.eye(DIM, dtype=np.float32), columns).T.astype(np.float16).tobytes()
    write_side_file(out, columns, rotation, pieces(), {"word_table.columns": str(columns), "word_table.model": MODEL.name})
    print(f"{out}: {out.stat().st_size / 1e6:.0f} MB after {time.monotonic() - begin:.0f} s, at most {peak_ram()} MiB of RAM")


def processor(work):
    """What the last steps would cost on the processor, with the engine's own library: picking the candidates from the rough scores,
    scoring them with 1,024 further columns (Q4_0), and scoring them exactly (Q6_K). The rows come from random places in memory. The
    library copies them before it scores them: with one thread up to 312 rows of the table, with all threads from there on (GET_ROWS
    in ggml-cpu.c). All positions are computed in one go, so the time for waking the threads is missing. word_table_test2.py has it."""
    os.add_dll_directory(str(ENGINE))
    base, cpu = C.CDLL(str(ENGINE / "ggml-base.dll")), C.CDLL(str(ENGINE / "ggml-cpu-alderlake.dll"))

    class Room(C.Structure):  # ggml_init_params
        _fields_ = [("size", C.c_size_t), ("buffer", P), ("no_alloc", B)]

    def of(library, name, result, *arguments):
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments
        return function
    room, free = of(base, "ggml_init", P, Room), of(base, "ggml_free", None, P)
    new, data_of = of(base, "ggml_new_tensor_2d", P, P, C.c_int, C.c_int64, C.c_int64), of(base, "ggml_get_data", P, P)
    get_rows, mul_mat = of(base, "ggml_get_rows", P, P, P, P), of(base, "ggml_mul_mat", P, P, P, P)
    graph, add = of(base, "ggml_new_graph", P, P), of(base, "ggml_build_forward_expand", None, P, P)
    compute = of(cpu, "ggml_graph_compute_with_ctx", C.c_int, P, P, C.c_int)
    of(cpu, "ggml_cpu_init", None)()
    test = room(Room(1 << 20, None, False))
    tensor = new(test, 0, 16, 1)
    assert C.c_uint64.from_address(tensor + 248).value == data_of(tensor), "layout of ggml_tensor"
    free(test)

    def put(tensor, address):
        C.c_uint64.from_address(tensor + 248).value = address

    table, rng, turns = Table(MODEL), np.random.default_rng(5), 24
    states = np.array(np.load(work / "states.npy", mmap_mode="r")[rng.choice(8000, 1500, replace=False)])
    words = np.array(table.raw).reshape(VOCAB, -1)  # in ordinary memory, as a patch would keep it
    further = rng.integers(0, 256, (VOCAB, 32, 18), np.uint8)
    further[:, :, :2] = np.array([0.01], "<f2").view(np.uint8)
    further = further.reshape(VOCAB, -1)
    load, result = processor_load(), {}

    def score(rows, kind, columns, n, fetch):
        """Milliseconds per state for scoring n rows. fetch: from random places, otherwise n rows side by side."""
        hold, copies = [], np.ones((turns, n, rows.shape[1]), np.uint8)
        memory = room(Room(64 << 20, None, True))
        steps, whole = graph(memory), new(memory, 0, rows.shape[1] // 4, VOCAB)
        put(whole, rows.ctypes.data)
        for turn in range(turns):
            state, out = states[turn, :columns].copy(), np.ones(n, np.float32)
            ids = np.sort(rng.choice(VOCAB, n, replace=False)).astype(np.int32)
            hold += [state, out, ids]
            chosen, short = new(memory, kind, columns, n), new(memory, 0, columns, 1)
            put(short, state.ctypes.data)
            put(chosen, copies[turn].ctypes.data if fetch else rows[int(rng.integers(VOCAB - n)):].ctypes.data)
            if fetch:
                which = new(memory, 26, n, 1)
                put(which, ids.ctypes.data)
                fetched = get_rows(memory, whole, which)
                put(fetched, copies[turn].ctypes.data)
                add(steps, fetched)
            scores = mul_mat(memory, chosen, short)
            put(scores, out.ctypes.data)
            add(steps, scores)
        start = time.perf_counter()
        assert compute(memory, steps, 6) == 0
        took = 1000 * (time.perf_counter() - start) / turns
        free(memory)
        return took

    for name, rows, kind, columns, sizes in (("exact", words, 14, DIM, (256, 1024, 4096)), ("1,024 further columns", further, 2, 1024, (4096,))):
        for n in sizes:
            for fetch in (True, False):
                times = [score(rows, kind, columns, n, fetch) for _ in range(5)]
                result[f"{name}, {n} rows{'' if fetch else ' side by side'}"] = round(statistics.median(times), 2)
    rough = rng.normal(size=VOCAB).astype(np.float32)
    for n in (256, 4096):  # a limit from every 16th score, then all scores above it
        times = []
        for _ in range(50):
            start = time.perf_counter()
            some = rough[::16]
            np.flatnonzero(rough >= np.partition(some, len(some) - n // 16)[len(some) - n // 16])
            times.append(1000 * (time.perf_counter() - start))
        result[f"picking about {n}, one thread"] = round(statistics.median(times), 2)

    # the library rounds the state to 8 bits. Does it still find the same best token?
    ids, top = exact(table, states)
    hold, outs, memory = [], np.ones((len(states), 16), np.float32), room(Room(64 << 20, None, True))
    flips = 0
    for a in range(0, len(states), 500):
        steps = graph(memory)
        for i in range(a, a + 500):
            hold.append(words[ids[i]].copy())
            chosen, state = new(memory, 14, DIM, 16), new(memory, 0, DIM, 1)
            put(chosen, hold[-1].ctypes.data)
            put(state, states[i].ctypes.data)
            scores = mul_mat(memory, chosen, state)
            put(scores, outs[i].ctypes.data)
            add(steps, scores)
        assert compute(memory, steps, 6) == 0
    free(memory)
    flips = int((outs.argmax(1) != 0).sum())
    result = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "processor_load_before": load, "threads": 6, "ms_per_position": result,
              "state_rounded_to_8_bits": {"states": len(states), "another_best_token": flips}, "peak_ram_mib": peak_ram()}
    (OUT / "processor.json").write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))


def maths(work, minutes):
    begin = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)

    def say(text):
        print(f"{time.monotonic() - begin:5.0f} s  {text}", flush=True)

    plan, all_states, fit_states, use, text, place, states = split(work)
    test, check = use == "test", use == "check"
    writing = np.array([p >= plan[t]["answer"] - 1 for t, p in zip(text, place)])  # the model's own words, not somebody else's text
    following = np.array([plan[t]["tokens"][p + 1] for t, p in zip(text, place)])
    say(f"{len(fit_states)} states to fit, {check.sum()} to choose the bonus, {test.sum()} to test ({(test & writing).sum()} in answers)")
    table = Table(MODEL)
    square = gram(table, work / "table.npz")
    say("table read")

    # is this table times these states what the engine computes?
    scores = np.load(work / "scores.npy")
    last = np.array([all_states[s["at"] + len(s["tokens"]) - 2 - s["first"]] for s in plan[:len(scores)]])
    ours = np.concatenate([last @ r.T for _, r in table.steps()], 1) + (last @ table.mean)[:, None]
    engine_check = {"texts": len(scores), "largest_difference": float(np.abs(ours - scores).max()),
                    "same_best_token": int((ours.argmax(1) == scores.argmax(1)).sum())}
    say(f"against the engine's own scores: {engine_check}")

    ids, top = exact(table, states)
    agree = float((ids[:, 0] == following)[test & writing].mean()) if (test & writing).any() else None
    say(f"exact scores done. The best token is the one written next in {agree:.1%} of the answer positions" if agree else "exact scores done")

    spectrum = spread(fit_states)
    copy = Copy(spectrum, square, table.rows, fit_states)
    say("copy fitted")
    keep = {"copy": np.empty((table.rows, max(COLUMNS)), np.float16), **{("left", k): np.empty(table.rows, np.float32) for k in COLUMNS}}
    counts = ranks(table, copy, states, ids, COLUMNS, BONUS, keep=keep)
    say("rough scores done")
    chosen = min(BONUS, key=lambda z: sum((counts[k, z][check] >= n).mean() for k in MIDDLE for n in (16, 64, 256)))

    # the tables
    ms, saved = {}, dict.fromkeys(COLUMNS)
    if (OUT / "prices.json").exists():
        ms = json.loads((OUT / "prices.json").read_text("utf-8"))["median_ms"]
    if all(f"1 | word table and {k} columns" in ms for k in MIDDLE):
        full = ms["1 | word table"]
        small, large = (ms[f"1 | word table and {k} columns"] - full for k in MIDDLE)
        # what the table costs today, minus picking the candidates, minus 0.5 ms for scoring them exactly (an assumption that is
        # too low for more than 1,024 candidates, see processor.json),
        # minus the small copy. Only two sizes are timed, so the others lie on a straight line through them. If the laptop was
        # hot, all parts took longer, so the result is translated to a cool one
        most = full - ms["1 | no scores"] - max(0, ms[f"1 | {PICKED}"] - full) - 0.5
        saved = {k: (most - small - (large - small) * (k - MIDDLE[0]) / (MIDDLE[1] - MIDDLE[0])) * min(1, COOL_MS / full) for k in COLUMNS}

    def in_text(row):
        """Is the best token already part of the text, such as a name from the question?"""
        return int(ids[row, 0]) in plan[text[row]]["tokens"][:place[row] + 1]

    groups = {"answers": test & writing, "prompts": test & ~writing, "all": test}
    result = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "engine_check": engine_check, "agrees_with_written_token": agree,
              "states": {"fit": len(fit_states), "check": int(check.sum()), **{g: int(m.sum()) for g, m in groups.items()}},
              "bonus": chosen, "misses": [], "without_bonus": [], "lost": [], "compared": []}
    vocabulary = table.file.meta["tokenizer.ggml.tokens"]
    print(f"\nBonus {chosen}, chosen on the check texts. Share of test states that miss (hard ones: better by more than {HARD})\n")
    print("|    K |    N | answers | prompts | all | all, at most | not yet in the text | hard | hard, at most | saves, ms per plain token |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for k in COLUMNS:
        rank = counts[k, chosen]
        missed = np.nonzero(test & (rank >= min(CANDIDATES)))[0]
        gap = gaps(copy, keep, states[missed], ids[missed], top[missed], k, chosen)
        known = np.array([in_text(row) for row in missed], bool)
        for column, n in enumerate(CANDIDATES):
            hard = int((gap[:, column] > HARD).sum())
            line = {"k": k, "n": n, **{g: int((rank[m] >= n).sum()) for g, m in groups.items()}, "hard": hard, "saves_ms": saved[k],
                    "not_yet_in_text": int(((rank[missed] >= n) & ~known).sum())}
            line["at_most"], line["hard_at_most"] = at_most(line["all"], test.sum()), at_most(hard, test.sum())
            line["passes"] = bool(test.sum() >= 8000 and hard == 0 and line["all"] <= 0.0005 * test.sum() and (saved[k] or 0) >= 13)
            result["misses"].append(line)
            result["without_bonus"].append({"k": k, "n": n, **{g: int((counts[k, 0][m] >= n).sum()) for g, m in groups.items()}})
            shares = [f"{line[g] / max(m.sum(), 1):.2%}" for g, m in groups.items()]
            print(f"| {k} | {n} | {' | '.join(shares)} | {line['at_most']:.2%} | {line['not_yet_in_text']} | {hard} | "
                  f"{line['hard_at_most']:.2%} | {'?' if saved[k] is None else f'{saved[k]:.1f}'}{' PASSES' if line['passes'] else ''} |")
        if k == MIDDLE[1]:
            for row, g, old in zip(missed, gap, known):
                if rank[row] >= 64:
                    result["lost"].append({"prompt": plan[text[row]]["name"], "token": vocabulary[ids[row, 0]], "rank": int(rank[row]),
                                           "gap_64": round(float(g[1]), 2), "already_in_text": bool(old), "in_answer": bool(writing[row])})
    say("tables done")

    def save():
        result["seconds"], result["peak_ram_mib"] = round(time.monotonic() - begin), peak_ram()
        (OUT / "misses.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    save()
    del keep, all_states

    # other ways to make the copy, on every fifth test state
    some = np.nonzero(test)[0][::5]

    def compare(name, other, rounding=True):
        found = ranks(table, other, states[some], ids[some], MIDDLE, rounding=rounding)
        line = {"copy": name, "states": len(some),
                **{f"K {k}, N {n}": float((found[k, 0] >= n).mean()) for k in MIDDLE for n in (16, 64, 256)}}
        result["compared"].append(line)
        say("; ".join(f"{k}: {v:.2%}" if isinstance(v, float) else str(v) for k, v in line.items()))
        save()

    print(f"\nOther ways to make the copy, on {len(some)} test states, without a bonus")
    ways = [("as above", lambda: copy, True),
            ("from the table alone, as in the paper of 2017", lambda: Copy(spectrum, square, table.rows, fit_states, 0), True),
            ("without rounding to 4 bits", lambda: copy, False),
            ("fitted on half of the states", lambda: Copy(spread(fit_states[::2]), square, table.rows, fit_states[::2]), True),
            ("power 1.5", lambda: Copy(spectrum, square, table.rows, fit_states, 1.5), True),
            ("power 0.5", lambda: Copy(spectrum, square, table.rows, fit_states, 0.5), True)]
    longest = 0
    for name, make, rounding in ways:
        started = time.monotonic()
        if started - begin + 1.2 * longest > 60 * minutes:
            say("no time left for the other comparisons")
            break
        compare(name, make(), rounding)
        longest = max(longest, time.monotonic() - started)
    say(f"done, at most {peak_ram()} MiB of RAM. Results: {OUT.relative_to(ROOT)}")


# ---------------------------------------------------------------- self-test

class Made(Table):
    """A made-up table that behaves like the real one."""
    step = 1500

    def __init__(self, data):
        self.data, (self.rows, self.cols), self.mean = data, data.shape, np.zeros(data.shape[1], np.float32)

    def take(self, which):
        return self.data[which] - self.mean


def check(work):
    rng = np.random.default_rng(1)

    # the two storage formats, against a plain copy of the C loops
    raw = rng.integers(0, 256, (300, 2, 210), np.uint8)
    raw[..., 208:210] = rng.uniform(0.001, 0.01, (300, 2, 1)).astype("<f2").view(np.uint8)
    slow = np.empty((300, 2, 256), np.float32)
    for row, block in itertools.product(range(300), range(2)):
        b = raw[row, block].tobytes()
        ql, qh, scales, d = b[:128], b[128:192], struct.unpack("16b", b[192:208]), struct.unpack("<e", b[208:])[0]
        for i in range(256):
            half, seg, l = i // 128, i % 128 // 32, i % 32
            low = ql[64 * half + 32 * (seg % 2) + l]
            q = (low & 15 if seg < 2 else low >> 4) | (qh[32 * half + l] >> 2 * seg & 3) << 4
            slow[row, block, i] = d * scales[i // 16] * (q - 32)
    assert np.allclose(q6_k(raw), slow.reshape(300, -1), rtol=1e-6), "q6_k"
    x = rng.normal(size=(300, 96)).astype(np.float32)
    x[7] = 0
    for row, start in itertools.product(range(300), (0, 32, 64)):
        block = x[row, start:start + 32]
        step = max(block, key=abs) / np.float32(-8)
        inverse = np.float32(1) / step if step else np.float32(0)
        want = [(min(15, int(v * inverse + np.float32(8.5))) - 8) * float(np.float16(step)) for v in block]
        assert np.allclose(q4_0(x[row:row + 1])[0, start:start + 32], want, rtol=1e-6), "q4_0"
    print("storage formats: ok")
    library()
    print("structures of the official DLLs: ok")

    # a table and states with a few strong directions and some noise
    def made(n, inner, noise):
        return (rng.normal(size=(n, inner)) @ rng.normal(size=(inner, 256)) / inner ** 0.5 + noise * rng.normal(size=(n, 256))).astype(np.float32)
    table, all_states = Made(made(5000, 60, 0.5)), made(1200, 50, 0.3) + 0.5
    fit_states, states = all_states[:900], all_states[900:]
    square = gram(table)
    centred = table.data - table.data.mean(0)
    assert np.allclose(square, centred.T @ centred, atol=1e-3 * np.abs(square).max()), "gram"
    ids, top = exact(table, states)
    truth = states @ centred.T
    assert (ids == np.argsort(-truth, axis=1)[:, :16]).mean() > 0.999 and np.allclose(top, -np.sort(-truth, axis=1)[:, :16], rtol=1e-3), "exact"

    spectrum = spread(fit_states)
    copy = Copy(spectrum, square, table.rows, fit_states)
    full = copy.states(states, 256 + TWICE) @ stored(centred @ copy.to_rows, False).T
    assert np.allclose(full, truth, atol=2e-3 * np.abs(truth).max()), "with all columns, the copy has to be exact"
    assert 0.8 < (centred @ copy.to_rows).std(0).min() < 1.2, "columns of equal size"
    print("exact scores and the full copy: ok")

    # ranks and gaps, against sorting everything
    columns, bonuses = (64, 128, 256), (0, 2)
    keep = {"copy": np.empty((5000, 256), np.float16), **{("left", k): np.empty(5000, np.float32) for k in columns}}
    counts = ranks(table, copy, states, ids, columns, bonuses, keep=keep)
    long_rows = centred @ copy.to_rows
    x = stored(long_rows[:, :256 - TWICE])
    everybody = np.arange(len(states))
    for k, z in itertools.product(columns, bonuses):
        short = copy.states(states, k)
        rough = short @ x[:, :k].T
        rough = rough + z * copy.one(short, k)[:, None] * copy.left_out(long_rows ** 2, k)
        rank = (rough > rough[everybody, ids[:, 0]][:, None]).sum(1)
        assert np.abs(rank - counts[k, z]).max() <= 1, "ranks"
        order = np.argsort(-rough, axis=1)
        gap = gaps(copy, keep, states, ids, top, k, z)
        for column, n in enumerate(CANDIDATES[:3]):
            best_found = np.take_along_axis(truth, order[:, :n], 1).max(1)
            want = np.minimum(top[:, 0] - best_found, top[:, 0] - top[:, -1])
            assert np.mean(np.abs(gap[:, column] - want) < 1e-2 * np.abs(truth).max()) > 0.98, "gaps"
        print(f"K {k}, bonus {z}: {(rank >= 16).mean():.1%} miss with 16 candidates")
    one = copy.one(copy.states(fit_states, 256), 256)
    print(f"the constant: {one.mean():.3f} on average, {one.std():.3f} spread")
    old = Copy(spectrum, square, table.rows, fit_states, 0)
    plain = ranks(table, old, states, ids, (64,))[64, 0]
    print(f"K 64 from the table alone: {(plain >= 16).mean():.1%} miss with 16 candidates")
    assert abs(at_most(0, 8000) - 0.000374) < 1e-6 and at_most(3, 100) > 0.07, "confidence limits"

    if work:
        work.mkdir(parents=True, exist_ok=True)
        write_side_file(work / "side.gguf", 64)
        side = Gguf(work / "side.gguf")
        assert {n: (d, k) for n, (d, k, _) in side.tensors.items()} == {
            "output.weight.lora_a": ([DIM, 64], 1), "output.weight.lora_b": ([64, VOCAB], 2)}, "side file"
        assert len(side.bytes_of("output.weight.lora_b")) == VOCAB * 36 and side.meta["adapter.type"] == "lora", "side file"
        print("side file: ok")
    print(f"all checks passed, at most {peak_ram()} MiB of RAM")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("check", "texts", "prepare", "states", "prices", "maths", "margins", "processor", "side"))
    p.add_argument("--work", type=Path, help="folder for temporary files")
    p.add_argument("--columns", type=int, default=1024, help="side: size of the small copy")
    p.add_argument("--out", type=Path, help="side: the file to write")
    p.add_argument("--minutes", type=float, default=9, help="maths: no further comparison after this time")
    a = p.parse_args()
    if a.step in ("prepare", "states", "prices", "maths", "margins", "processor") and not a.work:
        p.error(f"{a.step} needs --work")
    if a.step == "side" and not a.out:
        p.error("side needs --out")
    {"check": lambda: check(a.work), "texts": show_texts, "prepare": lambda: prepare(a.work), "states": lambda: collect(a.work),
     "prices": lambda: time_parts(a.work), "maths": lambda: maths(a.work, a.minutes),
     "margins": lambda: margins(a.work), "processor": lambda: processor(a.work),
     "side": lambda: side(a.columns, a.out, a.work)}[a.step]()


if __name__ == "__main__":
    main()
