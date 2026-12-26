r"""Writes whole answers with branches and with the usual chain of 7 guesses, in turns and in one program (idea N25). This is the smallest version
of branches that can be timed, before anybody builds them into llama-server.

    python -I -B research\branch_rounds.py check      tests this program with a made-up model whose right answers are known. Under a minute,
                                                      no engine
    python -I -B research\branch_rounds.py count      both ways without times: usable tokens per round, and whether both write the same text.
                                                      The laptop may be busy. About 20 minutes for all 20 prompts
    python -I -B research\branch_rounds.py timed      the same on a quiet laptop, with times. It writes for 5 minutes to get warm, and then on
                                                      without pauses. About 25 minutes
    python -I -B research\branch_rounds.py timed --cool --prompts 5
                                                      with a pause before each answer until the laptop is cool. About 30 minutes, and up to 2
                                                      hours with all 20 prompts
    python -I -B research\branch_rounds.py blocks     each way alone (E145): 20 prompts with the chain, 20 with branches, 20 with branches, 20 with the
                                                      chain, after 8 minutes to get warm and without pauses. About 35 minutes, quiet laptop
    python -I -B research\branch_rounds.py show FOLDER [--text PROMPT]
                                                      the report of a saved run once more. With a prompt: its two texts
    python -I -B research\branch_rounds.py stop       ends a run within seconds. Finished answers stay in its folder

    --prompts N      only the first N of the 20 tuning prompts. In 5, 10 and 15 of them, every type is there equally often
    --places N       branches: at most so many guesses per round, up to 15
    --worth X        branches: if the guesses from the 8th on bring fewer usable tokens than this by DFlux's own odds, only the first 7 are
                     sent. 0: never. Where 0.32 comes from: research\new-angles-places.md
    --engine NAME    a folder below engines\. Usually llama.cpp-b13683-branches, from engines\patches\branches\build.py
    NAME=VALUE       other values for the engine's switches, see SWITCHES. NAME= leaves one out. For example, GGML_VK_MMVQ_SHARED_FROM=9
                     keeps the program with shared inputs for passes of more than 8 tokens

All minutes are estimates. It needs 15,000 MiB of free RAM, or 12,500 with LLAMA_WORD_TABLE= (both estimated). Run
engines\patches\branches\test_branches.py first: this program does not notice if a pass with branches is wrong, only that the text changes. A
prediction belongs into experiments\LEDGER.md before the first run.

What was counted on recordings (new-angles-places.md), at the median of the 20 prompts: 3.65 usable tokens per round with the chain and 4.37
with branches.

How a round goes
1. guess: DFlux offers 16 candidates for each of the next 7 places. Its reading of the states from the round before is part of this time,
   because the engine only starts it in step 5.
2. choose: the chain takes the best candidate again and again. Branches take the likeliest paths. Guesses with the same beginning share it.
3. pass: the 9B reads the last written token and all guesses at once.
4. accept: the best token of the 9B is followed from row to row. The accepted path stays in its memory, the rest is forgotten.
5. store: DFlux gets the states of the accepted tokens.

Both ways use the same two models, engine and switches, and take turns: chain, branches, branches, chain, and so on. The chain begins, and at
the end it writes the first answer once more, which shows how much the laptop has changed. So both write on an equally warm laptop. How warm one
of them alone would make it, this does not show. The states pass through main memory, and Python picks the guesses, so both are a little slower
than a server would be. That is why the speeds are a diagnosis, never a result.

Why the step blocks: in E141, branches drew 1.9 W more than the chain, and in turns both share that heat. The passes there had two levels, with fast
and with slow RAM, and branches had more of the fast ones. Blocks show whether both stay so if each way writes alone for about 6 minutes. A
pass counts as fast below 200 ms with 8 rows and below 232 ms with 16. Between these levels, E141 had hardly any passes. Other sizes are left
out. The share of fast passes explains a result, but decides nothing. What the RAM recovers while a prompt is read belongs to the result. The
texts are read back with research\branch_read_back.py.

Each run gets a folder in results\branches\: summary.md and run.json with figures only. The .npz and .gz files hold the texts, the single
rounds and the sensors. They stay out of the public repository, because some answers are about news articles. DFlux is made by SJTU-DAI-Sys
(Shanghai Jiao Tong University, arXiv 2611.33004). Its weights state no licence, so never pass them on.
"""
import argparse
import contextlib
import ctypes as C
import datetime as dt
import gzip
import io
import itertools
import json
import math
import os
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engines" / "patches" / "branches"), str(ROOT / "research")]
import record_rounds as rr  # noqa: E402  (before numpy, because it sets the number of numpy's threads)

import bench  # noqa: E402
import gpu_sensors  # noqa: E402
import numpy as np  # noqa: E402
import ram_clock  # noqa: E402
import rules  # noqa: E402
import winsys  # noqa: E402

old, I, B, P = rr.old, rr.I, rr.B, rr.P
NAME, OUT = "branch_rounds.py", ROOT / "results" / "branches"
STOP = OUT / "STOP"
WAYS = ("chain", "branches")
SWITCHES = {"GGML_VK_MMV_MAX_COLS": "16",       # patch 0001: passes of up to 16 tokens at full speed
            "GGML_VK_MMVQ_SHARED_FROM": "2",    # 0014: the program with shared inputs from 2 tokens on
            "GGML_VK_RM_KQ_INT": "2", "GGML_VK_MMVQ_LARGE_M": "12288",  # 0002: for the matrices that keep today's program
            "GGML_VK_GDN_DIRECT_STATE": "1",    # 0003
            "LLAMA_WORD_TABLE": str(rr.MODELS / "word-table.gguf"),     # 0004
            "KMP_BLOCKTIME": "1"}
# What the engine's log says if a switch works. For the others, it repeats NAME=VALUE
PROOFS = {"LLAMA_WORD_TABLE": "small copy of the word table in use", "GGML_VK_MMVQ_SHARED_FROM": "shared inputs in use", "KMP_BLOCKTIME": ""}
TREES = "passes over trees of guesses"          # the same for patch 0009
NEW = [("llama_batch_ext_set_parent", B, P, I, I), ("llama_memory_seq_commit_path", B, P, I, I, I),  # patch 0010
       ("llama_detokenize", I, P, C.POINTER(I), I, P, I, B, B)]

GUESSES, LIMIT = rr.GUESSES, rr.LIMIT           # 7 places ahead, 256 tokens per answer
PARTS = ("guess", "choose", "pass", "accept", "store")
NEEDS_MIB, WORD_TABLE_MIB = 12500, 2500         # the small copy of the word table belongs to a context of the 9B, and there are two
OTHERS_PCT, WARM_S = 5, {"timed": 300, "blocks": 480}  # what other programs may use of the processor before a timed run, and its warm-up
BLOCKS = (*WAYS, *WAYS[::-1])                   # the step blocks: who writes all prompts, one after the other. Blocks 1 and 2 are a pair, 3 and 4, too
FAST_MS = {GUESSES + 1: 200, 16: 232}           # rows of a pass -> it had fast RAM if it took less. From E141, fixed before the first run of blocks
AT_LEAST = 0.05                                 # the limit of E145 for the gain over all blocks. In addition, each pair has to be above 0
SCAN = dt.time(3, 25), dt.time(4, 20)           # Windows may scan for viruses then
COOL = {"start_temp_c": {"TZS0": 52, "TZS1": 45}, "start_load_pct": 5, "cooldown_limit_s": 15}  # the rule of the harness, in steps of 15 s
COOL_S = 600                                    # so long at most
SENSORS = ("time", "gbs", "chip_w", "gpu_mhz", "tzs1_c")
NAN = float("nan")


class Ended(Exception):
    """Why a run ended before its time, or did not start."""


# ---------------------------------------------------------------- one way to write

class Best(dict):
    """The 9B's best token after each row of the last pass. Only the rows of the accepted path are looked up, because the small copy of the word
    table has to work for every row that somebody asks for."""

    def __init__(self, way):
        super().__init__()
        self.way = way

    def __missing__(self, row):
        scores = np.ctypeslib.as_array(self.way.lib.llama_get_logits_ith(self.way.contexts[0], row), (old.VOCAB,))
        self[row] = token = int(scores.argmax())
        if not np.isfinite(scores[token]):
            raise Ended("the engine returned numbers that are not finite")
        return token


def chance(odds, path):
    """How likely a guess and all guesses before it are right, by the helper's own odds."""
    return math.prod(odds[i][path[i - 1] if i else 0][k] for i, k in enumerate(path))


class Way(rr.Engine):
    """One way to write, with a context of the 9B of its own. The two models and DFlux's context serve both ways, because only one of them writes
    at a time. Everything that is not here works as in record_rounds.py."""

    def __init__(self, models, branches, places, worth, helper=None):
        self.lib, _, context = rr.library()
        self.log_start, self.models, self.guest = len(rr.LOG_LINES), [], helper is not None
        self.branches, self.places, self.worth, self.rows = branches, places, worth, (places if branches else GUESSES) + 1
        lib = self.lib
        context.n_ctx, context.n_batch, context.n_ubatch, context.swa_full = rr.CONTEXT, 2048, rr.PART, False
        context.n_threads = context.n_threads_batch = 6
        context.n_rs_seq, context.n_outputs_max, context.n_outputs_max_per_seq, context.ctx_other = self.rows - 1, self.rows, self.rows, None
        os.environ["LLAMA_BRANCHES"] = str(int(branches))  # the engine reads it whenever it makes a context
        big = self.made(lib.llama_init_from_model(models[0], context))
        os.environ["LLAMA_BRANCHES"] = "0"
        if (f"accepts trees of up to {self.rows} tokens" in self.log()) != branches:
            raise rr.LoadError(f"the engine does not say what it should about branches:\n{self.log()[-3000:]}")
        if not helper:
            context.n_rs_seq, context.n_outputs_max, context.n_outputs_max_per_seq, context.ctx_other = 0, 2048, GUESSES + 1, big
            helper = self.made(lib.llama_init_from_model(models[1], context))
            lib.llama_set_embeddings_nextn(helper, True, False)
            lib.llama_set_causal_attn(helper, False)
        self.contexts = [big, helper]

        self.vocab = lib.llama_model_get_vocab(models[0])
        self.mask = lib.llama_vocab_mask(lib.llama_model_get_vocab(models[1]))
        self.layers = lib.llama_model_target_layer_ids(models[1])[:lib.llama_model_target_layer_ids_n(models[1])]
        self.size, self.helper_size = lib.llama_model_n_embd(models[0]), lib.llama_model_n_embd(models[1])
        self.width = self.size * len(self.layers)
        if lib.llama_model_dflash_selector_top_k(models[1]) != rr.TOP or self.helper_size < rr.TOP + rr.TOP ** 2:
            raise rr.LoadError("this is not a helper of the expected kind")
        for layer in self.layers:
            lib.llama_set_embeddings_layer_inp(big, layer, True)
        self.batches = [self.made(lib.llama_batch_ext_init(c)) for c in self.contexts]
        self.memories = [lib.llama_get_memory(c) for c in self.contexts]

    def close(self):
        if self.guest:
            del self.contexts[1]  # it belongs to the other way
        super().close()

    def choose(self, ids, scores, most):
        """The guesses of a round, at most so many places ahead, and for each row of the pass the row that it follows."""
        if not self.branches:
            guesses = [int(ids[k][c]) for k, c in enumerate(rr.chain(scores))][:most]
            return guesses, list(range(-1, len(guesses)))
        odds = rr.softmax(scores[:most]).tolist()
        found = rules.choose(odds, self.places)
        if sum(chance(odds, path) for path in found[GUESSES:]) < self.worth:
            found = found[:GUESSES]
        order, parents = rules.in_order(found)
        return [int(ids[len(path) - 1][path[-1]]) for path in order], parents

    def look(self, tokens, first, parents):
        """The 9B reads the rows of a round. Returns their states and its best token after each of them."""
        lib, batch, n = self.lib, self.batches[0], len(tokens)
        lib.llama_batch_ext_clear(batch)
        for i, token in enumerate(tokens):
            self.add(0, i, lib.llama_batch_ext_add_token(batch, 0, token), [first + i], True)
            if self.branches and not lib.llama_batch_ext_set_parent(batch, i, parents[i]):
                raise Ended(f"the engine refused row {i} after row {parents[i]}")
        self.run(0)
        states = [np.ctypeslib.as_array(lib.llama_get_embeddings_layer_inp(self.contexts[0], x), (n, self.size)) for x in self.layers]
        return np.concatenate(states, 1), Best(self)

    def accept(self, first, rows):
        """Keeps these rows of the last pass in the 9B's memory and forgets all others."""
        place = first + len(rows)
        if not self.branches:
            self.undo_helper(place, 0)
        elif not self.lib.llama_memory_seq_commit_path(self.contexts[0], 0, place, rows[-1]):
            raise Ended(f"the engine could not go on from row {rows[-1]}")

    def hand_over(self, states, first, rows):
        """Gives DFlux the states of the accepted rows. The chain hands over all rows and takes the wrong ones back, as the server does. Branches
        fill up with copies to the same 8 rows, because other numbers of rows use other GPU programs, which round differently."""
        if self.branches:
            states = states[rows + rows[-1:] * (GUESSES + 1 - len(rows))]
        self.store(states, range(first, first + len(states)))
        self.undo_helper(first + len(rows))

    def finish(self):
        """Waits until the graphics unit has nothing more to do."""
        for context in self.contexts:
            self.lib.llama_synchronize(context)

    def text(self, tokens):
        room = C.create_string_buffer(64 * len(tokens) + 64)
        n = self.lib.llama_detokenize(self.vocab, (I * len(tokens))(*tokens), len(tokens), room, len(room), False, False)
        return room.raw[:max(n, 0)].decode("utf-8", "replace")


def write_answer(way, prompt, go_on=lambda: None, limit=LIMIT):
    """One answer with the 9B's best token every time. Returns its tokens, the seconds after the first one, and a row for each round: when it
    began, how many rows its pass had, how many usable tokens it brought, and the ms of its parts. As in the finished counts, a last pass without
    any guess is no round."""
    clock, n, rounds = time.perf_counter, len(prompt), []
    way.forget()
    for a, b in rr.portions(n):
        go_on()
        states, scores = way.read(prompt[a:b], a, int(b == n))
        way.store(states, range(a, b))
    answer = [int(scores[0].argmax())]
    way.finish()
    begin = clock()
    while len(answer) < limit and not way.is_end(answer[-1]):
        go_on()
        most = min(GUESSES, limit - len(answer) - 1, rr.CONTEXT - n - way.rows - 1)
        times = [clock()]
        offer = way.guess(answer[-1], n) if most > 0 else None
        times.append(clock())
        guesses, parents = way.choose(*offer, most) if offer else ([], [-1])
        tokens = [answer[-1], *guesses]
        times.append(clock())
        states, best = way.look(tokens, n, parents)
        times.append(clock())
        rows = rules.follow(tokens, parents, best)
        new = [best[row] for row in rows]
        way.accept(n, rows)
        times.append(clock())
        way.hand_over(states, n, rows)
        times.append(clock())
        if guesses:
            rounds.append([times[0], len(tokens), len(rows), *(1000 * (b - a) for a, b in itertools.pairwise(times))])
        n += len(rows)
        for token in new:
            answer.append(token)
            if way.is_end(token) or len(answer) == limit:
                break
    way.finish()
    return answer, clock() - begin, rounds


# ---------------------------------------------------------------- the run

def hindrance(timed):
    """Why nothing may go on, or None."""
    if STOP.exists():
        return f"the file results\\branches\\{STOP.name} asks for it"
    if timed and winsys.laptop()["lid"] == "closed":
        return "the lid is closed"
    return "the charger is not connected" if timed and not winsys.on_ac() else None


def refusal(timed, minutes, needs_mib):
    now = dt.datetime.now()
    end = now + dt.timedelta(minutes=minutes)
    if timed and any(now < dt.datetime.combine(day, SCAN[1]) and end > dt.datetime.combine(day, SCAN[0]) for day in (now.date(), end.date())):
        return "it could run between 3:25 and 4:20, when Windows may scan for viruses"
    if others := bench.other_engines():
        return f"another engine is running, {others}"
    if (free := winsys.memory()["available_mib"]) < needs_mib:
        return f"{free:,.0f} MiB of RAM are free, and {needs_mib:,} are needed"
    if hidden := bench.hidden_settings():
        return f"{' and '.join(hidden)} may change the engine's settings"
    if timed and not (mode := winsys.power()["windows_power_mode"]["name"]).startswith("Balanced"):
        return f'the power mode is "{mode}" instead of "Balanced"'
    if timed and (load := winsys.cpu_load()) > OTHERS_PCT:
        return f"other programs use {load}% of the processor"
    return hindrance(timed)


class Watch:
    """Once a second: the sensors, and whether the run may go on."""

    def __init__(self, timed):
        self.timed, self.rows, self.why, self.over = timed, [], None, threading.Event()
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()

    def work(self):
        sensors = []
        try:
            for kind in (gpu_sensors.GpuSensors, winsys.Counters):
                sensors.append(kind())
            (gpu, counters), ram = sensors, ram_clock.Counters()
            while not self.over.wait(1):
                self.why = self.why or hindrance(self.timed)
                if (free := winsys.memory()["available_mib"]) < rr.FLOOR_MIB:
                    print(f"ENDED: only {free:,.0f} MiB of RAM are free. Finished answers are saved", file=sys.stderr, flush=True)
                    os._exit(3)  # at once, before Windows has to page. A lock without its process counts as left over
                g, zones, r = gpu.read(), counters.read().get("thermal_c", {}), ram.reading()
                row = time.time(), r[2] + r[3], g.get("package_w"), g.get("gpu_mhz"), zones.get("TZS1")
                self.rows.append([NAN if x is None else float(x) for x in row])
        except (Exception, SystemExit) as e:  # without this thread, nothing could be stopped any more
            self.why = self.why or f"the sensors failed: {e!r}"
        finally:
            for sensor in sensors:
                sensor.close()

    def close(self):
        self.over.set()
        self.thread.join(5)

    def go_on(self):
        if self.why:
            raise Ended(self.why)

    def cool(self):
        """Waits by the rule of the harness, in steps, so that a stop also works here. Returns the seconds."""
        begin = time.monotonic()
        while time.monotonic() - begin < COOL_S:
            self.go_on()
            with contextlib.redirect_stdout(io.StringIO()):  # every step would say the same
                state = bench.cool_down(COOL)
            if state["waited_s"] < COOL["cooldown_limit_s"]:  # it was cool and quiet for long enough
                break
        return round(time.monotonic() - begin)

    def during(self, begin, end):
        """The average of each sensor between two times."""
        rows = np.array([r for r in list(self.rows) if begin < r[0] <= end], float).reshape(-1, len(SENSORS))
        return {name: round(float(np.nanmean(x)), 2) if np.isfinite(x).any() else None for name, x in zip(SENSORS[1:], rows.T[1:])}


def load(ways, models, places, worth):
    """Puts both ways, on one copy of the models, into ways and models. The caller closes what is there, also after an error."""
    lib, model, _ = rr.library()
    model.load_mode = 0
    for name in (rr.BIG["4-bit"], rr.HELPER):
        file = rr.MODELS / name
        if not file.exists() or file.stat().st_size != rr.SIZES[name]:
            raise Ended(f"models\\gguf\\{name} is missing or has another size than {rr.SIZES[name]} bytes")
        models.append(lib.llama_model_load_from_file(str(file).encode(), model))
        if not models[-1]:
            raise Ended(f"{name} did not load:\n{b''.join(rr.LOG_LINES[-20:]).decode('utf-8', 'replace')}")
    ways["chain"] = Way(models, False, places, worth)
    ways["branches"] = Way(models, True, places, worth, ways["chain"].contexts[1])


def questions(way, count):
    """The first prompts of the 20 tuning prompts as (name, tokens), one of each type in turn, and the finished counts of all of them."""
    plan, _, finished = rr.finished_counts()
    groups = {}
    for entry in plan:
        groups.setdefault(rr.kind(entry[0]), []).append(entry)
    found = []
    for name, number, size in [x for turn in itertools.zip_longest(*groups.values()) for x in turn if x][:count]:
        tokens = way.tokenize(old.question(name, number))
        if len(tokens) != size:
            raise Ended(f"{name}: {len(tokens)} tokens instead of {size}, so this is not the prompt of the finished count")
        found.append((name, tokens))
    return found, finished


def get_ready(ways, prompt, switches, go_on):
    """A pass of every size with both ways, because the engine compiles its programs for the graphics unit when it first needs them. Then its log
    has to show that every switch works. Returns what the log says about them, and where the weights are."""
    for way in ways.values():
        for limit in (*range(2, GUESSES + 3), 40):  # an answer of so many tokens begins with a round that looks up to limit - 2 places ahead
            write_answer(way, prompt, go_on, limit)
    log = b"".join(rr.LOG_LINES).decode("utf-8", "replace")
    if missing := [k for k, v in switches.items() if PROOFS.get(k, f"{k}={v}") not in log]:
        raise Ended(f"the log does not show that these switches work: {', '.join(missing)}. NAME= leaves one out")
    if TREES not in log:
        raise Ended("the log does not show that the graphics unit has computed a pass with branches")
    buffers = bench.model_buffers(log)
    if buffers.get("Vulkan0", 0) < 0.8 * rr.SIZES[rr.BIG["4-bit"]] / 2 ** 20:
        raise Ended(f"the 9B is not on the graphics unit: {buffers}")
    return [x for x in dict.fromkeys(log.splitlines()) if x.startswith("ggml_vulkan: ") and ("=" in x or " in use" in x or TREES in x)], buffers


def parting(way, prompt, one, two):
    """Where two answers to the same prompt part, and how far apart the 9B's scores for the two next tokens are there, in a plain reading."""
    at = old.common(one, two)
    if at == min(len(one), len(two)):
        return {"same": len(one) == len(two), "first_other_token": at + 1, "scores_apart": None}
    text, n = [*prompt, *one[:at]], len(prompt)
    way.forget()
    for a, b in [*rr.portions(n), *((a, min(a + rr.PART, len(text))) for a in range(n, len(text), rr.PART))]:
        _, scores = way.read(text[a:b], a, int(b == len(text)))
    return {"same": False, "first_other_token": at + 1, "scores_apart": round(abs(float(scores[0][one[at]] - scores[0][two[at]])), 3)}


def save(folder, run, rounds, sensors, texts):
    (folder / "run.json").write_text(json.dumps(run, indent=1, default=float) + "\n", encoding="utf-8", newline="\n")
    for name, head, rows in (("rounds", ("answer", "begin", "rows", "usable", *PARTS), rounds), ("sensors", SENSORS, list(sensors))):
        with gzip.open(folder / f"{name}.csv.gz", "wt", encoding="utf-8", newline="\n", compresslevel=1) as f:
            f.writelines(",".join(row) + "\n" for row in [head, *([f"{x:.3f}" for x in row] for row in rows)])
    np.savez(folder / "texts.npz", **texts)


def fast_passes(rows):
    """How many passes of an answer had fast RAM, and how many have a size that can be judged."""
    limits = [(FAST_MS[row[1]], row[3 + PARTS.index("pass")]) for row in rows if row[1] in FAST_MS]
    return sum(ms < limit for limit, ms in limits), len(limits)


def carry_out(args, folder, switches):
    timed, blocks, begin, clean = args.step in WARM_S, args.step == "blocks", time.monotonic(), bench.Sanitizer()
    run = {"what": "Branches against the chain of 7 guesses, own program. A diagnosis: no speed from it is a result, and after the step count, no time in "
                   "here means anything",
           "step": args.step, "made": f"{dt.datetime.now().astimezone():%Y-%m-%d %H:%M (UTC%z)}", "ram_sticks": 1, "cool": args.cool,
           "places": args.places, "worth": args.worth, "tokens_per_answer": LIMIT, "engine": old.ENGINE.name,
           "switches": {k: Path(v).name for k, v in switches.items()},
           "sha256": {f.name: bench.sha256_file(f) for f in (Path(__file__), Path(rules.__file__), old.ENGINE / "ggml-vulkan.dll", old.ENGINE / "llama.dll")},
           "before": old.conditions(winsys), "answers": [], "texts": {}, "ended_early": "an error, see the messages on the screen"}
    rounds, texts, written, ways, models, watch = [], {}, {}, {}, [], Watch(timed)
    try:
        if timed:
            run["filled_mib"] = bench.fill_ram()
            time.sleep(2)
        load(ways, models, args.places, args.worth)
        plan, finished = questions(ways["chain"], args.prompts)
        run["finished_count"] = {name: round(rr.usable(finished[name]), 4) for name, _ in plan}
        run["prompt_tokens"] = {name: len(prompt) for name, prompt in plan}
        print(f"loaded after {time.monotonic() - begin:.0f} s, {run['engine']}", flush=True)
        run["log"], run["buffers_mib"] = get_ready(ways, min((prompt for _, prompt in plan), key=len), switches, watch.go_on)
        print(f"ready after {time.monotonic() - begin:.0f} s, every switch works", flush=True)
        if timed and not args.cool:
            warm = time.monotonic()
            for (_, prompt), name in zip(itertools.cycle(plan), itertools.cycle((*WAYS, *WAYS[::-1]))):
                if time.monotonic() - warm > WARM_S[args.step]:
                    break
                write_answer(ways[name], prompt, watch.go_on)
            print(f"wrote for {time.monotonic() - warm:.0f} s to get warm", flush=True)

        turns = [(i, name) for i in range(len(plan)) for name in (WAYS[::-1] if i % 2 else WAYS)]
        if blocks:
            turns = [(i, name) for name in BLOCKS for i in range(len(plan))]
        elif timed:
            turns.append((0, "chain"))
        for number, (i, name) in enumerate(turns, 1):
            prompt, tokens = plan[i]
            again = (prompt, name) in written
            waited = watch.cool() if args.cool else 0
            answer, seconds, rows = write_answer(ways[name], tokens, watch.go_on)
            end, table = time.time(), np.array(rows, float).reshape(-1, 3 + len(PARTS))
            rounds += [[number, *row] for row in rows]
            line = {"prompt": prompt, "way": name, "again": again, "tokens": len(answer), "seconds": round(seconds, 4), "rounds": len(rows),
                    "usable": int(table[:, 2].sum()), "long_passes": int((table[:, 1] > GUESSES + 1).sum()), "waited_s": waited,
                    "ms": dict(zip(PARTS, table[:, 3:].mean(0).round(3).tolist())) if rows else None, **watch.during(end - seconds, end)}
            if blocks:
                line |= {"block": (number - 1) // len(plan) + 1, "fast_passes": fast_passes(rows), "same_text": not again or answer == written[prompt, name]}
                if not line["same_text"]:
                    texts[f"{prompt}.{name}.again.tokens"] = np.array(answer, np.int32)
            run["answers"].append(line)
            if not again:
                written[prompt, name] = answer
                texts[f"{prompt}.{name}.tokens"], texts[f"{prompt}.{name}.text"] = np.array(answer, np.int32), np.array(ways[name].text(answer))
            save(folder, run, rounds, watch.rows, texts)
            print(f"  {number} of {len(turns)}: {prompt}, {name}: {len(answer)} tokens" + (
                f", {per_round(line):.2f} usable per round" + (f", {round_ms(line):.0f} ms, {speed(line):.2f} tokens/s" if timed else "") if rows else ""),
                flush=True)
        for prompt, tokens in () if blocks else plan:  # nothing here is timed any more. The texts of blocks are read back as a whole
            watch.go_on()
            run["texts"][prompt] = parting(ways["chain"], tokens, *(written[prompt, name] for name in WAYS))
        run["ended_early"] = None
    except (Ended, bench.RunError, RuntimeError, KeyboardInterrupt) as e:
        run["ended_early"] = clean(watch.why or str(e) or "Ctrl+C")
    finally:
        run |= {"after": old.conditions(winsys), "minutes": round((time.monotonic() - begin) / 60, 1), "peak_ram_mib": old.peak_ram()}
        save(folder, run, rounds, watch.rows, texts)
        for way in reversed(list(ways.values())):  # the chain last, because DFlux's context belongs to it
            way.close()
        for model in models if len(ways) == len(WAYS) else ():  # otherwise a half-made context may still use them, and the program ends anyway
            rr.library()[0].llama_model_free(model)
        watch.close()
    return run


def start(args):
    timed, folder = args.step in WARM_S, ROOT / "engines" / args.engine
    minutes = (180 if args.cool else 60) if timed else 90
    if not (folder / "llama.dll").exists():
        raise Ended(f"not started: there is no engine in {folder}. It comes from engines\\patches\\branches\\build.py")
    if not 1 <= args.places <= 15 or not 1 <= args.prompts <= 20:
        raise Ended("not started: --places goes from 1 to 15, and --prompts from 1 to 20")
    if args.cool and args.step == "blocks":
        raise Ended("not started: blocks are for the hot laptop, so they have no pauses")
    switches = {k: v for k, v in (SWITCHES | dict(x.split("=", 1) for x in args.switches)).items() if v}
    if why := refusal(timed, minutes, NEEDS_MIB + WORD_TABLE_MIB * ("LLAMA_WORD_TABLE" in switches)):
        raise Ended(f"not started: {why}")
    for name in [k for k in os.environ if k.upper().startswith(bench.ENV_PREFIXES)]:
        del os.environ[name]
    os.environ.update(switches)
    old.ENGINE = folder
    old.FUNCTIONS += NEW
    C.WinDLL("kernel32").SetErrorMode(0x8003)  # no error windows that wait for a click
    with bench.engine_lock(f"research\\{NAME} {args.step}, under {minutes} minutes"):
        emergency = threading.Timer(60 * minutes, os._exit, [3])
        emergency.daemon = True
        emergency.start()
        out = OUT / f"{dt.datetime.now():%Y-%m-%d-%H%M}-{args.step}"
        out.mkdir(parents=True)
        if args.step == "blocks":  # if the process is ended from outside, this text stays
            (out / "summary.md").write_text(f"# INCOMPLETE: this run did not reach its end\n\nWhat is finished is saved. `python -I -B research\\{NAME} show` "
                                            "with this folder shows it.\n", encoding="utf-8", newline="\n")
        run = carry_out(args, out, switches)
    lines = reported(run)
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(["", *lines, "", str(out)]))
    return not run["ended_early"]


def stop():
    def running():
        return NAME in (bench.lock_owner(ROOT / bench.LOCK) or "")

    if not running():
        return "nothing to stop"
    end = time.monotonic() + 60  # reading a long prompt or compiling can take some seconds
    OUT.mkdir(parents=True, exist_ok=True)
    STOP.touch()
    try:
        while running() and time.monotonic() < end:
            time.sleep(0.2)
    finally:
        STOP.unlink(missing_ok=True)
    return "still running after 60 s" if running() else "stopped, the engine lock is free"


# ---------------------------------------------------------------- the report

def per_round(line):
    return line["usable"] / line["rounds"]


def round_ms(line):
    return sum(line["ms"].values())


def speed(line):
    """Tokens per second after the first one, which still belongs to the prompt."""
    return (line["tokens"] - 1) / line["seconds"]


def compared(run, figure):
    """A figure for both ways: prompt -> (chain, branches), only for prompts that both have finished."""
    lines = {(a["prompt"], a["way"]): a for a in run["answers"] if not a["again"] and a["rounds"]}
    return {name: tuple(figure(lines[name, way]) for way in WAYS) for name, _ in lines if all((name, way) in lines for way in WAYS)}


def change(pairs):
    """The median over the prompts of what branches change, and the range that other prompts of the same sort would give in 90 of 100 cases."""
    changes = [b / a - 1 for a, b in pairs]
    return statistics.median(changes), rr.luck(changes)


def report(run):
    timed, both = run["step"] == "timed", compared(run, per_round)
    lines = [f"# Branches against the chain, `{run['step']}`, {run['made']}", "",
             f"Engine `{run['engine']}`, one RAM stick. At most {run['places']} guesses per round, and only 7 if the others are worth less than {run['worth']} "
             f"tokens. {len(both)} prompts, up to {run['tokens_per_answer']} tokens each, temperature 0, thinking off. "
             + ("With a pause before each answer until the laptop was cool. " if run["cool"] else "Without pauses, after 5 minutes to get warm. ") * timed
             + "**A diagnosis: no speed from it is a result.**", ""]
    if run["ended_early"]:
        lines += [f"**It ended early:** {run['ended_early']}. What follows holds only the finished prompts.", ""]
    if not both:
        return [*lines, "No prompt was finished by both ways."]

    def pct(x):
        return f"{100 * x:+.1f}%"

    figures = [("Usable tokens per round", per_round, ".2f")] + [("Time per round, ms", round_ms, ".0f"), ("Tokens per second", speed, ".2f")] * timed
    lines += ["| Median of the prompts | Chain of 7 | Branches | Change, median of the prompts | 90% range |", "|---|---|---|---|---|"]
    for name, figure, form in figures:
        pairs = compared(run, figure).values()
        middle, (low, high) = change(pairs)
        lines.append(f"| {name} | {statistics.median(a for a, _ in pairs):{form}} | {statistics.median(b for _, b in pairs):{form}} | {pct(middle)} | "
                     f"{pct(low)} to {pct(high)} |")
    counted, ours = (statistics.median(x) for x in ([run["finished_count"][name] for name in both], [a for a, _ in both.values()]))
    with_branches = [a for a in run["answers"] if a["way"] == "branches"]
    longer = sum(a["long_passes"] for a in with_branches) / max(1, sum(a["rounds"] for a in with_branches))
    lines += ["", f"Check: the chain has {pct(ours / counted - 1)} usable tokens against the finished count of the same prompts, {counted:.2f}. "
              + ("That is within 2%, as it should be." if abs(ours / counted - 1) <= 0.02 else "**MORE THAN 2% APART, so something may be wrong here.**"),
              f"With branches, {longer:.0%} of the rounds sent more than 7 guesses."]
    if timed:
        rows = {way: [a for a in run["answers"] if a["way"] == way and a["ms"] and not a["again"]] for way in WAYS}
        means = {way: {part: statistics.fmean(a["ms"][part] for a in rows[way]) for part in PARTS} for way in WAYS}
        lines += ["", "| Parts of a round, ms on average | " + " | ".join(PARTS) + " |", "|---|" + "---|" * len(PARTS),
                  *(f"| {way} | " + " | ".join(f"{means[way][part]:.1f}" for part in PARTS) + " |" for way in WAYS),
                  "", "| During the answers, on average | GB/s in the RAM | Chip | Graphics unit | TZS1 |", "|---|---|---|---|---|"]
        for way in WAYS:
            sensors = [statistics.fmean([a[k] for a in rows[way] if a[k] is not None] or [NAN]) for k in SENSORS[1:]]
            lines.append("| {} | {:.1f} | {:.1f} W | {:.0f} MHz | {:.0f} °C |".format(way, *sensors))
        if last := [a for a in run["answers"] if a["again"]]:
            first = next(a for a in run["answers"] if a["prompt"] == last[0]["prompt"] and a["way"] == "chain")
            lines += ["", f"The first answer of the chain, once more at the end: {pct(speed(last[0]) / speed(first) - 1)}. Less than 3% is noise."]
    lines += ["", "| Prompt | Usable tokens: chain, branches | " + "ms per round: chain, branches | Tokens/s: chain, branches | Change | " * timed + "Texts |",
              "|---|---|" + "---|---|---|" * timed + "---|"]
    ms, fast = compared(run, round_ms), compared(run, speed)
    for name, (a, b) in both.items():
        seen = run["texts"].get(name)
        text = ("not compared" if not seen else "the same" if seen["same"] else f"part at token {seen['first_other_token']}, " + (
            "where one of them ends" if seen["scores_apart"] is None else f"scores {seen['scores_apart']:.3f} apart"
            + (", MORE THAN A NEAR-TIE" if seen["scores_apart"] > old.HARD else "")))
        lines.append(f"| {name} | {a:.2f}, {b:.2f} | " + (f"{ms[name][0]:.0f}, {ms[name][1]:.0f} | {fast[name][0]:.2f}, {fast[name][1]:.2f} | "
                                                         f"{pct(fast[name][1] / fast[name][0] - 1)} | " if timed else "") + f"{text} |")
    figure, what = (speed, "Tokens per second") if timed else (per_round, "Usable tokens per round")
    kinds = {}
    for name, (a, b) in compared(run, figure).items():
        kinds.setdefault(rr.kind(name), []).append(b / a - 1)
    lines += ["", f"{what}, change by type, median: " + ", ".join(f"{kind} {pct(statistics.median(x))}" for kind, x in kinds.items()) + "."]
    return lines


def added(run, pairs, summaries=True):
    """The step blocks: prompt -> way -> its answers in these pairs of blocks, added up. A pair counts for a prompt only if both ways have finished it."""
    lines, found = {(a["prompt"], (a["block"] + 1) // 2, a["way"]): a for a in run["answers"] if a["rounds"]}, {}
    for prompt in dict.fromkeys(a["prompt"] for a in run["answers"]):
        both = [pair for pair in pairs if all((prompt, pair, way) in lines for way in WAYS)]
        if both and (summaries or rr.kind(prompt) != "summary"):
            found[prompt] = {}
            for way in WAYS:
                parts = [lines[prompt, pair, way] for pair in both]
                found[prompt][way] = {"tokens": sum(a["tokens"] - 1 for a in parts), "ms": sum(round_ms(a) * a["rounds"] for a in parts), "parts": parts,
                                      **{k: sum(a[k] for a in parts) for k in ("seconds", "rounds", "usable")}}
    return found


PER_PROMPT = {"Tokens per second": ("tokens", "seconds", ".2f"), "Usable tokens per round": ("usable", "rounds", ".2f"), "ms per round": ("ms", "rounds", ".0f")}


def changes(sums, figure="Tokens per second"):
    """prompt -> (chain, branches) for one of the figures above."""
    over, under, _ = PER_PROMPT[figure]
    return {prompt: tuple(ways[way][over] / ways[way][under] for way in WAYS) for prompt, ways in sums.items()}


def blocks_pass(run):
    """Whether the limits of E145 for the speed hold. None: there is no verdict, because the run is incomplete or had fewer prompts."""
    if run["ended_early"] or len(added(run, (1, 2))) != 20 or len(run["answers"]) != 80:
        return None
    middle = {pairs: change(changes(added(run, pairs)).values())[0] for pairs in ((1, 2), (1,), (2,))}
    return middle[1, 2] >= AT_LEAST and middle[1,] > 0 and middle[2,] > 0


def report_blocks(run):
    def pct(x):
        return f"{100 * x:+.1f}%"

    done, prompts, passed = len(run["answers"]), len(run["prompt_tokens"]) if "prompt_tokens" in run else 0, blocks_pass(run)
    lines = [f"# {'INCOMPLETE: b' if run['ended_early'] else 'B'}ranches against the chain, each way alone in blocks, {run['made']}", "",
             f"Engine `{run['engine']}`, one RAM stick. Blocks: {', '.join(BLOCKS)}, {prompts} prompts each, up to {run['tokens_per_answer']} tokens per answer, "
             f"temperature 0, thinking off. Without pauses, after {WARM_S['blocks'] // 60} minutes to get warm. At most {run['places']} guesses per round, and only 7 "
             f"if the others are worth less than {run['worth']} tokens. **A diagnosis: no speed from it is a result.**", ""]
    if run["ended_early"]:
        lines += [f"**INCOMPLETE. It ended early:** {run['ended_early']}. {done} of {len(BLOCKS) * prompts} answers are finished. What follows holds only prompts "
                  "that both ways have finished in the same pair of blocks, and there is no verdict.", ""]
    else:
        lines += ["**Limits of E145 for the speed** (at least +5% at the median over all blocks, and each pair above 0): " +
                  ("no verdict, because it was not the whole test." if passed is None else "**PASSED.**" if passed else "**FAILED.**"), ""]
    for title, pairs in {"All blocks": (1, 2), "First pair, chain then branches": (1,), "Second pair, branches then chain": (2,)}.items():
        sums = added(run, pairs)
        lines += [f"## {title}", ""]
        if not sums:
            lines += ["No prompt was finished by both ways.", ""]
            continue
        lines += [f"| {len(sums)} prompts | Chain of 7 | Branches | Change, median of the prompts | 90% range |", "|---|---|---|---|---|"]
        rows = [(name, name, sums) for name in PER_PROMPT]
        if less := added(run, pairs, summaries=False):
            rows.insert(1, ("The same without summaries", "Tokens per second", less))
        for label, name, some in rows:
            values, form = changes(some, name).values(), PER_PROMPT[name][2]
            middle, (low, high) = change(values)
            lines.append(f"| {label} | {statistics.median(a for a, _ in values):{form}} | {statistics.median(b for _, b in values):{form}} | {pct(middle)} | "
                         f"{pct(low)} to {pct(high)} |")
        parts = {way: [a for ways in sums.values() for a in ways[way]["parts"]] for way in WAYS}
        shares = [(sum(a["fast_passes"][0] for a in parts[way]), sum(a["fast_passes"][1] for a in parts[way])) for way in WAYS]
        lines.append("| Passes with fast RAM | " + " | ".join(f"{fast / judged:.0%}" if judged else "-" for fast, judged in shares) + " | | |")
        for key, name in (("gbs", "GB/s in the RAM"), ("chip_w", "Chip, W"), ("tzs1_c", "TZS1, °C")):
            means = []
            for way in WAYS:  # long answers count more
                known = [(a[key], a["seconds"]) for a in parts[way] if a[key] is not None]
                means.append(f"{sum(x * s for x, s in known) / sum(s for _, s in known):.1f}" if known else "-")
            lines.append(f"| {name} | " + " | ".join(means) + " | | |")
        kinds = {}
        for name, (a, b) in changes(sums).items():
            kinds.setdefault(rr.kind(name), []).append(b / a - 1)
        lines += ["", "Tokens per second, change by type, median: " + ", ".join(f"{kind} {pct(statistics.median(x))}" for kind, x in kinds.items()) + ".", ""]
    by_block = {(a["block"], a["prompt"]): speed(a) for a in run["answers"] if a["rounds"]}
    for way, first, last in (("chain", 1, 4), ("branches", 2, 3)):
        if later := [by_block[last, p] / by_block[first, p] - 1 for b, p in by_block if b == first and (last, p) in by_block]:
            lines.append(f"- {way}: block {last} against block {first}, tokens per second: {pct(statistics.median(later))} (median)")
    other = [f"{a['prompt']} ({a['way']})" for a in run["answers"] if not a["same_text"]]
    lines += [f"- Second texts that differ from the first ones of the same way: {', '.join(other) or 'none'}"]
    lines += ["", "| Prompt | Tokens/s, first pair: chain, branches | Second pair: chain, branches | Change over all blocks |", "|---|---|---|---|"]
    one, two = (changes(added(run, (pair,))) for pair in (1, 2))
    for name, (a, b) in changes(added(run, (1, 2))).items():
        lines.append(f"| {name} | " + " | ".join("{:.2f}, {:.2f}".format(*x[name]) if name in x else "-" for x in (one, two)) + f" | {pct(b / a - 1)} |")
    return lines


def reported(run):
    return (report_blocks if run["step"] == "blocks" else report)(run)


def show(folder, prompt):
    if not prompt:
        return print("\n".join(reported(json.loads((folder / "run.json").read_text(encoding="utf-8")))))
    with np.load(folder / "texts.npz") as f:
        for way in WAYS:
            print(f"--- {prompt}, {way}\n{f[f'{prompt}.{way}.text']}\n")


# ---------------------------------------------------------------- the check without an engine

class Pretend(Way):
    """Stands in for the engine. The right next token depends on the whole text before it, and a state is that text. So a wrong parent, a wrong
    place or something that was not forgotten changes the answer or fails at once. wrong: after a pass, it goes on as if the first rows had
    been accepted."""

    def __init__(self, branches, places=15, worth=0.32, wrong=False):
        self.branches, self.places, self.worth, self.rows = branches, places, worth, (places if branches else GUESSES) + 1
        self.wrong, self.known, self.stored, self.last = wrong, (), [], None

    def forget(self, only_helper=False):
        self.known, self.stored = (), []

    def finish(self):
        pass

    def close(self):
        pass

    def text(self, tokens):
        return " ".join(map(str, tokens))

    def is_end(self, token):
        return token == rr.END

    def read(self, tokens, first, scored):
        assert first == len(self.known)
        states = np.empty(len(tokens), object)
        for i, token in enumerate(tokens):
            states[i] = self.known = (*self.known, token)
        return states, np.eye(rr.WORDS)[[rr.next_word(self.known)]]

    def store(self, states, order, places=None):
        assert list(order) == list(range(len(self.stored), len(self.stored) + len(states)))
        self.stored += list(states)

    def undo_helper(self, place, which=1):
        del self.stored[place:]

    def guess(self, last, first):
        assert first == len(self.known) and self.stored == [self.known[:i + 1] for i in range(first)], "DFlux has the wrong states"
        return rr.made_up_offer((*self.known, last))

    def look(self, tokens, first, parents):
        assert first == len(self.known) and parents[0] == -1 and len(tokens) <= self.rows
        self.last = np.empty(len(tokens), object)
        for i, (token, parent) in enumerate(zip(tokens, parents, strict=True)):
            assert self.branches or parent == i - 1
            self.last[i] = (*(self.last[parent] if i else self.known), token)
        return self.last, {i: rr.next_word(text) for i, text in enumerate(self.last)}

    def accept(self, first, rows):
        self.known = self.last[len(rows) - 1 if self.wrong else rows[-1]]
        assert len(self.known) == first + len(rows), "the accepted rows are no path"


def check():
    r, prompts = np.random.default_rng(1), []
    for size in (5, 40, 200, 90, 17, 60, 3, 131, 132, 133, 75, 28):
        text = r.integers(1, rr.WORDS, size=size).tolist()
        plain, known = [rr.next_word(text)], [*text]
        while len(plain) < LIMIT and plain[-1] != rr.END:
            known.append(plain[-1])
            plain.append(rr.next_word(known))
        prompts.append((text, plain))
    usable = {}
    for name, settings in {"chain": (False,), "15 places": (True, 15, 0), "15 places or 7": (True, 15, 0.32), "11 places": (True, 11, 0),
                           "1 place": (True, 1, 0.32)}.items():
        rows = []
        for text, plain in prompts:
            answer, _, rounds = write_answer(Pretend(*settings), text)
            assert answer == plain, f"{name}: this is not the text that the made-up model writes"
            rows += rounds
        usable[name] = sum(x[2] for x in rows) / len(rows)
        sizes = sorted({int(x[1]) for x in rows})
        print(f"{name}: the right text in all {len(prompts)} answers, {usable[name]:.2f} usable tokens per round, passes of {sizes} rows")
        assert max(sizes) == (8 if name == "chain" else settings[1] + 1)
    assert min(usable["15 places"], usable["15 places or 7"]) > usable["chain"] > usable["1 place"]
    try:
        noticed = any(write_answer(Pretend(True, wrong=True), text)[0] != plain for text, plain in prompts)
    except AssertionError:
        noticed = True
    print(f"Broken on purpose, the wrong rows accepted: {'noticed' if noticed else 'NOT NOTICED'}")
    assert noticed

    def line(prompt, way, rounds, usable, ms, again=False):
        return {"prompt": prompt, "way": way, "again": again, "tokens": usable + 1, "seconds": rounds * ms / 1000, "rounds": rounds, "usable": usable,
                "long_passes": rounds if way == "branches" else 0, "waited_s": 0, "ms": dict.fromkeys(PARTS, ms / 5), "gbs": 25.0, "chip_w": 20.0,
                "gpu_mhz": 2000.0, "tzs1_c": None}

    names = "code", "summary", "code-2"
    run = {"step": "timed", "made": "now", "engine": "made up", "places": 15, "worth": 0.32, "tokens_per_answer": 256, "cool": False, "ended_early": None,
           "finished_count": dict.fromkeys(names, 3.0), "texts": {"code": {"same": True}, "summary": {"same": False, "first_other_token": 9, "scores_apart": 0.5}},
           "answers": [line(x, way, 10, *figures) for x in names for way, figures in (("chain", (30, 280)), ("branches", (42, 294)))]
           + [line("code", "chain", 10, 30, 308, True)]}
    (middle, _), text = change(compared(run, speed).values()), "\n".join(report(run))
    assert abs(middle - (42 / 294) / (30 / 280) + 1) < 1e-9  # a third faster
    assert all(x in text for x in ("+33.3%", "MORE THAN A NEAR-TIE", "not compared", "-9.1%", "within 2%"))
    assert "MORE THAN 2% APART" in "\n".join(report(run | {"step": "count", "finished_count": dict.fromkeys(names, 3.1)}))
    print("The report gives the right figures for made-up answers.")
    check_blocks(line, [text for text, _ in prompts], [plain for _, plain in prompts])
    print("All checks passed.")


def check_blocks(line, prompts, plain):
    """The step blocks, from the first answer to the report, with the made-up model in the place of the engine and of the sensors."""
    names = [f"{kind}{n}" for n in ("", "-2", "-3") for kind in ("code", "factual", "summary", "creative")]
    plan = list(zip(names, prompts, strict=True))

    class NoSensors:
        """Lets the run go on for so many answers after the warm-up."""
        def __init__(self, answers=10 ** 9):
            self.rows, self.why, self.left, self.asked = [], None, answers, []

        def go_on(self):
            if self.left < 0:
                self.why = "somebody stopped it"
                raise Ended(self.why)

        def during(self, begin, end):
            self.left -= 1
            return {"gbs": 25.0, "chip_w": 20.0, "gpu_mhz": 2000.0, "tzs1_c": None}

        def close(self):
            pass

    def load_made_up(ways, models, places, worth):
        ways |= {"chain": Pretend(False), "branches": Pretend(True, places, worth)}

    def whole(step, watch):
        args = argparse.Namespace(step=step, cool=False, places=15, worth=0.32, prompts=len(plan))
        with tempfile.TemporaryDirectory(dir=scratch) as folder, mock.patch.multiple(
                sys.modules[__name__], load=load_made_up, questions=lambda way, count: (plan, dict.fromkeys(names, [(3, 1)])), get_ready=lambda *_: ([], {}),
                Watch=lambda timed: watch, WARM_S=dict.fromkeys(WARM_S, 0)), mock.patch.multiple(
                bench, fill_ram=lambda: 0, sha256_file=lambda path: ""), mock.patch.multiple(old, conditions=lambda _: {}), mock.patch.object(
                rr, "usable", lambda count: 3.0), mock.patch.object(time, "sleep"), contextlib.redirect_stdout(io.StringIO()):
            run = carry_out(args, Path(folder), {})
            with np.load(Path(folder) / "texts.npz") as f:
                saved = {k: f[k].tolist() for k in f.files if k.endswith(".tokens")}
            return run, json.loads((Path(folder) / "run.json").read_text(encoding="utf-8")), saved

    scratch = ROOT / ".agentTempWork"
    scratch.mkdir(exist_ok=True)
    run, saved, texts = whole("blocks", NoSensors())
    n = len(plan)
    assert [a["way"] for a in run["answers"]] == [way for way in BLOCKS for _ in names], "the order of the blocks"
    assert [a["prompt"] for a in run["answers"]] == names * 4 and [a["block"] for a in run["answers"]] == [b for b in (1, 2, 3, 4) for _ in names]
    assert texts == {f"{name}.{way}.tokens": x for name, x in zip(names, plain) for way in WAYS} and all(a["same_text"] for a in run["answers"])
    assert not saved["ended_early"] and blocks_pass(saved) is None and "INCOMPLETE" not in "\n".join(reported(saved)), "fewer than 20 prompts give no verdict"
    turns = whole("timed", NoSensors())[0]["answers"]
    assert [(a["prompt"], a["way"], a["again"]) for a in turns] == [
        (name, way, False) for i, name in enumerate(names) for way in (WAYS[::-1] if i % 2 else WAYS)] + [(names[0], "chain", True)] and "block" not in turns[0]
    for finished in (3, n + 5, 3 * n):  # stopped in the first, in the second and before the last block
        run, saved, texts = whole("blocks", NoSensors(finished - 1))
        text = "\n".join(reported(saved))
        assert len(saved["answers"]) == finished and saved["ended_early"] == "somebody stopped it" and blocks_pass(saved) is None, "a run that was cut off"
        assert text.startswith("# INCOMPLETE") and f"{finished} of {4 * n} answers" in text and len(texts) == min(finished, 2 * n), "its report"
        assert len(added(saved, (1, 2))) == max(0, min(finished - n, n)) and not added(saved, (2,)), "only whole pairs count"
    print("blocks: the right order and texts, and a run that is cut off stays saved and is called incomplete.")

    assert fast_passes([[0, 8, 1, 0, 0, 199, 0, 0], [0, 8, 1, 0, 0, 200, 0, 0], [0, 16, 1, 0, 0, 231, 0, 0], [0, 5, 1, 0, 0, 9, 0, 0]]) == (2, 3)
    names = [f"{kind}{n}" for n in ("", "-2", "-3", "-4") for kind in ("code", "factual", "summary", "creative", "reasoning")]

    def made(first, second, ms=280, **changed):
        """first and second: usable tokens of branches in the two pairs, against 30 of the chain, both in 10 rounds."""
        answers = []
        for block, way in enumerate(BLOCKS, 1):
            for x in names:
                usable = 30 if way == "chain" else 30 if x.startswith("summary") else first if block == 2 else second
                answers.append(line(x, way, 10, usable, ms) | {"block": block, "same_text": True, "fast_passes": (2, 8) if way == "chain" else (4, 8)})
        return {"step": "blocks", "made": "now", "engine": "made up", "places": 15, "worth": 0.32, "tokens_per_answer": 256, "ended_early": None, "texts": {},
                "prompt_tokens": dict.fromkeys(names, 9), "answers": answers} | changed

    good = made(36, 33)
    text = "\n".join(reported(good))
    assert blocks_pass(good) and "**PASSED.**" in text
    assert [round(change(changes(added(good, pairs)).values())[0], 9) for pairs in ((1, 2), (1,), (2,))] == [0.15, 0.2, 0.1]
    assert all(x in text for x in ("| Tokens per second | 10.71 | 12.32 | +15.0% |", "| The same without summaries |", "| Passes with fast RAM | 25% | 50% |",
                                   "| GB/s in the RAM | 25.0 | 25.0 |", "| TZS1, °C | - | - |", "summary +0.0%", "chain: block 4 against block 1"))
    assert blocks_pass(made(31, 31)) is False, "3.3% is not enough"
    assert blocks_pass(made(40, 30)) is False and blocks_pass(made(29, 40)) is False, "both pairs have to be above 0"
    assert blocks_pass(made(36, 33, ended_early="stopped")) is None
    print("blocks: the right figures, and the limits of E145 hold.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("check", "count", "timed", "blocks", "show", "stop"))
    parser.add_argument("switches", nargs="*", metavar="NAME=VALUE", help="for count, timed and blocks. For show: the folder")
    parser.add_argument("--cool", action="store_true")
    parser.add_argument("--prompts", type=int, default=20)
    parser.add_argument("--places", type=int, default=15)
    parser.add_argument("--worth", type=float, default=0.32)
    parser.add_argument("--engine", default="llama.cpp-b13683-branches", metavar="NAME")
    parser.add_argument("--text", metavar="PROMPT")
    args = parser.parse_args()
    if args.step == "check":
        return check()
    if args.step == "stop":
        return print(stop())
    if args.step == "show":
        if len(args.switches) != 1:
            raise Ended("show needs the folder of a run")
        return show(Path(args.switches[0]), args.text)
    if wrong := [x for x in args.switches if "=" not in x]:
        raise Ended(f"not started: {', '.join(wrong)} is no NAME=VALUE")
    if not start(args):
        raise SystemExit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (Ended, bench.RunError) as e:
        raise SystemExit(f"Ended: {e}")
