r"""Does the engine with patch 0004 find the same tokens as with the full word table? (idea N10, research\word-table.md)

    python -I -B research\word_table_engine.py tiny --work DIR    with the small Qwen3.5-0.8B and a side file made for it. Shows that
                                                                  the switch works and that every step does what it should. Little
                                                                  load, 1-3 minutes, 2 GB of RAM
    python -I -B research\word_table_engine.py full               with the 9B and models\gguf\word-table.gguf, on at least 30,000
                                                                  tokens. About 15 minutes (calculated), 25 at most (--minutes N),
                                                                  12 GB of free RAM. Lid open, charger connected. The result is
                                                                  results\word-table\engine.json, without any text
    python -I -B research\word_table_engine.py full --work DIR    a dry run of "full" with the 0.8B and 1,500 tokens. Little load, about
                                                                  2 minutes
    python -I -B research\word_table_engine.py full --engine FOLDER --pass 8
                                                                  the same check for another build in engines\ and for passes of 8
                                                                  tokens, as with a helper. Such passes run other GPU programs than
                                                                  passes of 256. Variables like GGML_VK_... count as they are set. At
                                                                  least 14,000 tokens, about 15-20 minutes (calculated). The result
                                                                  gets a file of its own, engine-FOLDER-8.json
    python -I -B research\word_table_engine.py stop               ends "full" within seconds. What it has counted so far is kept in
                                                                  results\word-table\engine-part.json

Both ways run in the same patched engine, engines\llama.cpp-b13683-word-table\: once without LLAMA_WORD_TABLE and once with it, on the
same passes. It holds the engine lock. Nothing here is timed, so other programs do no harm, but "full" keeps the graphics unit busy.

The 0.8B has the same architecture and the same tokens as the 9B, but its final states have only 1,024 numbers. So its side file holds
the main half of the table in the first part and the rest in the further part. Step 2 is therefore really needed, as with the 9B.
"""
import argparse
import ctypes as C
import datetime as dt
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "6")
os.environ["KMP_BLOCKTIME"] = "1"  # as in every comparison with this patch
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_test as old  # noqa: E402
import word_table_test2 as new  # noqa: E402

import bench  # noqa: E402
import numpy as np  # noqa: E402
import winsys  # noqa: E402

ROOT, I, P = old.ROOT, old.I, old.P
old.ENGINE = ROOT / "engines" / "llama.cpp-b13683-word-table"
SMALL = ROOT / "models" / "gguf" / "Qwen3.5-0.8B-Q4_K_M.gguf"
SIDE, TESTED = ROOT / "models" / "gguf" / "word-table.gguf", "1dad030115c8e582d3587ca230345aa5fadd40e9b2696be302c44d01128c1a12"
NAME, REQUEST = "word_table_engine.py", old.OUT / "STOP"  # while this file exists, "full" ends and does not start
WANTED, LOSSES = 30000, 0.0005     # positions, and the share of lost tokens that is allowed. Hard ones and faults: none
PASS, CONTROL = 256, 1500          # tokens per pass. Control: so many positions twice without the switch, in passes of 256 and of 8
SHORT = 14000                      # positions wanted with shorter passes: all texts of E046
SAMPLE = 100                       # one of so many positions is compared with the plain calculation, even if both ways agree
DRY = 1500                         # positions in a dry run with the 0.8B
SWITCH, PROOF = "LLAMA_WORD_TABLE", b"small copy of the word table in use"
MORE, EXACT, SURE = 8192, 512, 16  # the candidates of steps 2, 3 and 4, as in the patch
PROMPT = "The three primary colours are"
UNKNOWN = -999                     # the patch gives -1000 to every token without an exact score


def quietly():
    """Lowest priority and only the efficiency cores, for this process and everything it starts."""
    k32 = C.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = P
    k32.SetPriorityClass.argtypes, k32.SetProcessAffinityMask.argtypes = [P, C.c_uint32], [P, C.c_size_t]
    k32.SetPriorityClass(k32.GetCurrentProcess(), 0x40)
    k32.SetProcessAffinityMask(k32.GetCurrentProcess(), 0x3FC)


class Both:
    """A model, loaded once, in two contexts: with the full word table and with the small copy."""

    def __init__(self, model, side, outputs=64, chats=2, room=2048):
        ggml, self.lib, params, _ = old.library()
        self.log = []
        self.logger = old.LOG(lambda level, text, data: self.log.append(text or b""))
        self.lib.llama_log_set(self.logger, None)
        ggml.ggml_backend_load_all_from_path(str(old.ENGINE).encode())
        self.lib.llama_backend_init()
        self.model = self.lib.llama_model_load_from_file(str(model).encode(), params)
        self.contexts, self.vocab = {}, self.lib.llama_model_get_vocab(self.model) if self.model else None
        for name in ("full", "small"):
            os.environ.pop(SWITCH, None)
            if name == "small":
                os.environ[SWITCH] = str(side)
            c = self.lib.llama_context_default_params()
            c.n_ctx, c.n_batch, c.n_ubatch, c.n_seq_max, c.kv_unified = room, 512, 512, chats, True
            c.n_outputs_max = c.n_outputs_max_per_seq = outputs
            c.n_threads = c.n_threads_batch = 6
            start = len(self.log)
            self.contexts[name] = self.model and self.lib.llama_init_from_model(self.model, c)
            said = PROOF in b"".join(self.log[start:])
            if not self.contexts[name] or said != (name == "small"):
                raise SystemExit(f"Context {name!r} did not start as expected:\n" + b"".join(self.log[-20:]).decode("utf-8", "replace"))
            self.lib.llama_set_embeddings_nextn(self.contexts[name], True, False)  # also gives the final states
        os.environ.pop(SWITCH, None)

    tokenize = old.Engine.tokenize

    def forget(self):
        for context in self.contexts.values():
            self.lib.llama_memory_clear(self.lib.llama_get_memory(context), True)

    def feed(self, name, tokens, chats=None, wanted=None):
        """One pass. wanted: 1 for every token whose scores are needed. Returns the final states of all tokens."""
        n, context = len(tokens), self.contexts[name]
        ids, one = (I * n)(*(chats or [0] * n)), (I * n)(*[1] * n)
        lists = (P * n)(*[C.addressof(ids) + 4 * i for i in range(n)])
        batch = old.Batch(n, (I * n)(*tokens), None, None, C.cast(one, P), C.cast(lists, P), (C.c_int8 * n)(*(wanted or [1] * n)))
        if code := self.lib.llama_decode(context, batch):
            raise SystemExit(f"llama_decode returned {code}")
        self.lib.llama_synchronize(context)
        return np.ctypeslib.as_array(self.lib.llama_get_embeddings_nextn(context), (n, old.DIM)).copy()

    def twin(self, chat, other):
        for context in self.contexts.values():
            self.lib.llama_memory_seq_cp(self.lib.llama_get_memory(context), chat, other, -1, -1)

    def drop(self, chat):
        for context in self.contexts.values():
            self.lib.llama_memory_seq_rm(self.lib.llama_get_memory(context), chat, -1, -1)

    def scores(self, name, i):
        return np.ctypeslib.as_array(self.lib.llama_get_logits_ith(self.contexts[name], i), (old.VOCAB,)).copy()

    def close(self):
        for context in self.contexts.values():
            self.lib.llama_free(context)
        self.lib.llama_model_free(self.model)


# ---------------------------------------------------------------- the small model

def small_side_file(work):
    """Makes the side file of the 0.8B, if it is not in this folder yet."""
    path = work / "small-word-table.gguf"
    if path.exists():
        return path
    file = old.Gguf(SMALL)
    (cols, rows), kind, _ = file.tensors["token_embd.weight"]  # this model uses one table for reading and writing
    if (cols, rows, kind) != (1024, old.VOCAB, 14):
        raise SystemExit("this is not the expected 0.8B")
    raw = np.frombuffer(file.bytes_of("token_embd.weight"), np.uint8).reshape(rows, -1)
    square = np.zeros((cols, cols), np.float32)
    for s in old.parts(rows, 8192):
        x = old.q6_k(raw[s])
        square += x.T @ x
    axes, half = np.linalg.eigh(square)[1][:, ::-1].T, cols // 2  # the most important direction first
    turns = [np.zeros((new.FIRST, cols), np.float16) for _ in range(2)]
    turns[0][:half], turns[1][:half] = axes[:half], axes[half:]
    copies = [np.empty((rows, new.FIRST // 32 * 18), np.uint8) for _ in range(2)]
    for s in old.parts(rows, 8192):
        x = old.q6_k(raw[s])
        for turn, copy in zip(turns, copies):
            copy[s] = new.pack(x @ turn.astype(np.float32).T)
    new.write_gguf(work / "part.tmp", {"general.architecture": "word-table", "general.name": f"test copy of the word table of {SMALL.name}"},
                   [("turn.first", cols, new.FIRST, 1, turns[0]), ("copy.first", new.FIRST, rows, 2, copies[0]),
                    ("turn.further", cols, new.FIRST, 1, turns[1]), ("copy.further", new.FIRST, rows, 2, copies[1]),
                    ("rows.sample", cols, 64, 14, raw[np.arange(64) * (rows // 64)])])
    return (work / "part.tmp").rename(path)


class Judge:
    """Compares positions with a plain calculation of steps 1 to 3 from their final states, and explains every other best token."""

    def __init__(self):
        self.rows, self.states = [], []

    def add(self, form, full, small, state):
        known, best, other = np.flatnonzero(small > UNKNOWN), int(full.argmax()), int(small.argmax())
        self.rows.append({"form": form, "best": best, "other": other, "known": known, "gap": float(full[best] - full[other]),
                          "far": float(np.abs(full[known] - small[known]).max())})
        self.states.append(state)

    def explain(self, side):
        """A token can differ for three reasons. Near-tie: the full table itself rates both tokens almost the same. Lost: the calculation
        does not have the best token among its 512 either, so that is the side file's doing. Anything else is a fault of the engine, and
        so are 512 tokens that do not fit the calculation, even if the best one is among them."""
        for part in old.parts(len(self.rows), 64):
            for row, scores, state in zip(self.rows[part], side.rough(np.stack(self.states[part])), self.states[part]):
                more = new.best(scores, MORE)
                wanted = more[new.best(scores[more] + side.further(state, more), EXACT)]
                row["same"] = len(np.intersect1d(wanted, row["known"])) / EXACT
                row["alone"] = len(np.intersect1d(new.best(scores, EXACT), row["known"])) / EXACT  # what would be left without step 2
                found = row["best"] in row["known"]
                row["why"] = ("FAULT" if len(row["known"]) != EXACT or row["same"] < 0.97 else "same" if row["best"] == row["other"]
                              else "lost" if not found and row["best"] not in wanted else "near-tie" if found and row["gap"] <= old.HARD
                              else "FAULT")

    def show(self):
        print("\n| Passes | Positions | Same best token | Near-tie | Lost, also by calculation | Fault | Same 512 as calculated | Without step 2 "
              "| Largest difference of a score |\n|---|---|---|---|---|---|---|---|---|")
        for form in dict.fromkeys(r["form"] for r in self.rows):
            rows = [r for r in self.rows if r["form"] == form]
            print(f"| {form} | {len(rows)} | " + " | ".join(str(sum(r["why"] == why for r in rows)) for why in ("same", "near-tie", "lost", "FAULT"))
                  + f" | {min(r['same'] for r in rows):.1%} or more | {np.mean([r['alone'] for r in rows]):.0%} "
                  f"| {max(r['far'] for r in rows):.2f} |")
        for r in self.rows:
            if r["why"] != "same":
                print(f"{r['why']}: the full table rates its best token {r['gap']:.3f} higher than the other one")
        return all(r["why"] != "FAULT" for r in self.rows)


def tiny(work):
    old.DIM = 1024
    side = small_side_file(work)
    print("side file for the 0.8B ready", flush=True)
    written = answers(side)
    both, judge = Both(SMALL, side), Judge()
    print("the engine says that the switch is on with the variable, and not without it", flush=True)
    text = both.tokenize((old.SOURCE / "CONTRIBUTING.md").read_text("utf-8", "replace")[:3000])

    def compare(form, tokens, chats=None, wanted=None, ask=None):
        states = {name: both.feed(name, tokens, chats, wanted) for name in ("full", "small")}
        if np.abs(states["full"] - states["small"]).max() > 0:
            raise SystemExit(f"{form}: the final states differ")
        for i in range(len(tokens)) if ask is None else ask:
            judge.add(form, both.scores("full", i), both.scores("small", i), states["small"][i])

    both.forget()
    for a in range(0, 192, 64):
        compare("64 tokens at once", text[a:a + 64])
    for a in range(192, 256, 8):
        compare("8 tokens, as with a helper", text[a:a + 8], ask=range(a // 8 % 8 + 1))
    for a in range(256, 280):
        compare("1 token, as without one", text[a:a + 1])
    both.forget()
    chats = [int(i % 3 == 0) for i in range(60)]  # chat 1 gets every third token. The engine then sorts its rows, and back again
    compare("2 chats of different length", text[:60], chats)
    both.forget()
    compare("only some tokens scored", text[:40], None, [int(i in (3, 17, 39)) for i in range(40)], ask=(39, 3, 17))
    start, *ends = (both.tokenize(x) for x in (PROMPT, *(PROMPT + x for x in written)))
    parted = old.common(*ends)
    if parted < min(map(len, ends)):  # why did the server write another word? The same place once more
        both.forget()
        compare("where the server's answers part", ends[0][:parted], wanted=[0] * (parted - 1) + [1], ask=(parted - 1,))
    both.close()
    judge.explain(new.Side(side))
    good = judge.show()
    print("\nPASSED" if good and all(written) else "\nFAILED")
    return good and all(written)


def answers(side):
    """The official server with our llama.dll: does it start and answer, without and with the switch? Returns the two answers."""
    texts, body = [], {"prompt": PROMPT, "n_predict": 40, "temperature": 0, "cache_prompt": False}
    for on in (False, True):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{s.getsockname()[1]}"
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(bench.ENV_PREFIXES)} | {"KMP_BLOCKTIME": "1"}
        log = side.with_name(f"server-{'with' if on else 'without'}.log")
        with open(log, "wb") as out:
            proc = winsys.Proc([str(old.ENGINE / "llama-server.exe"), "-m", str(SMALL), "--port", url.rsplit(":", 1)[1], "-c", "1024", "-np", "1"],
                               out, subprocess.STDOUT, env | ({SWITCH: str(side)} if on else {}), str(ROOT))
        try:
            end = time.monotonic() + 60
            while True:
                try:
                    urllib.request.urlopen(url + "/health", timeout=2).read()
                    break
                except OSError:
                    if proc.popen.poll() is not None or time.monotonic() > end:
                        raise SystemExit("the server did not start:\n" + log.read_text("utf-8", "replace")[-1500:]) from None
                    time.sleep(0.3)
            request = urllib.request.Request(url + "/completion", json.dumps(body).encode(), {"Content-Type": "application/json"})
            texts.append(json.loads(urllib.request.urlopen(request, timeout=60).read())["content"])
        finally:
            proc.stop()
        if (PROOF in log.read_bytes()) != on:
            raise SystemExit(f"the server's log does not fit, see {log.name}")
    same = "the same" if texts[0] == texts[1] else "not quite the same"
    print(f"the official server starts and answers without and with the switch, {same}", flush=True)
    return texts


# ---------------------------------------------------------------- the 9B

def plan(both):
    """What to read, as (group, kind, common beginning, its notes from E046, branches). A branch is a further part that follows this
    beginning: (tokens, place of the first new one, notes from E046). First all texts of E046, then the 15 drawn tuning prompts with
    their answers from the official session, on which the side file was fitted, then further new texts of the kinds that E046 has used to
    fill up. Held-out prompts are never read."""
    about, best = np.load(old.OUT / "e046-about.npy"), np.load(old.OUT / "e046-places.npz")["best"]
    prompts, more = new.chosen()
    texts, used = prompts + more, int(about[-1, 0]) + 1

    def forms(source, text):
        return [both.tokenize(form.format(bench.tagged(text, 900000 + source)), True) for form in new.FORMS]

    def notes(which):
        """Place -> the best token by calculation, and the one that the official engine wrote there (-1: a place inside a prompt)."""
        rows = np.flatnonzero(which)
        return dict(zip(about[rows, 1].tolist(), zip(best[rows].tolist(), about[rows, 3].tolist())))

    for number, (kind, source, text) in enumerate(texts[:used]):
        mine, branches = about[:, 0] == number, []
        first, second = forms(source, text)
        start = old.common(first, second) if number < len(prompts) else int(about[mine, 1].max()) + 1
        for form, tokens in enumerate((first, second)[:2 if number < len(prompts) else 0], 1):
            wrote = about[mine & (about[:, 2] == form), 3].tolist()[:-1]  # the last token of an answer was never read
            branches.append((tokens[start:] + wrote, start, notes(mine & ((about[:, 2] == form) | (about[:, 2] == 0)))))
        yield "texts of E046", kind, first[:start], notes(mine & (about[:, 2] == 0) & (about[:, 1] < start)), branches

    grouped = {}
    for t in old.texts(both.tokenize):
        if t["kind"] == "test":
            grouped.setdefault(tuple(t["tokens"][:t["answer"]]), []).append(t)
    for prompt, answers in grouped.items():
        yield ("answers of the official session", answers[0]["name"], list(prompt), {},
               [(t["tokens"][t["answer"]:], max(t["first"], t["answer"]), {}) for t in answers])
    for kind, source, text in texts[used:]:
        yield "further new texts", kind, forms(source, text)[0], {}, []


def full(minutes, small=None, load=Both, name="engine"):
    """small: a folder for the side file of the 0.8B, for a dry run with that model."""
    begin, positions, judge, texts, why, control = time.monotonic(), 0, Judge(), [], None, None
    model, side = (SMALL, small_side_file(small)) if small else (old.MODEL, SIDE)
    if small:
        old.DIM = 1024
    elif bench.sha256_file(side) != TESTED:
        raise SystemExit("models\\gguf\\word-table.gguf is not the file that was tested in E046")
    both, enough = load(model, side, outputs=256, room=6144), DRY if small else WANTED if PASS == 256 else min(WANTED, SHORT)
    as_before, official = [0, 0], [0, 0]
    print(f"loaded after {time.monotonic() - begin:.0f} s", flush=True)

    def go_on():
        if REQUEST.exists() or time.monotonic() - begin > 60 * minutes:
            raise TimeoutError("somebody asked for it" if REQUEST.exists() else f"the {minutes:g} minutes were over")

    def read(chat, tokens, place, first, known):
        """Reads tokens both ways and compares the best token after each of them, from the place first on."""
        nonlocal positions
        for a in range(0, len(tokens), PASS):
            go_on()
            part = tokens[a:a + PASS]
            wanted = [int(place + a + i >= first) for i in range(len(part))]
            states = [both.feed(name, part, [chat] * len(part), wanted) for name in ("full", "small")]
            if np.abs(states[0] - states[1]).max() > 0:
                raise SystemExit("the final states differ between the two ways")
            for i in np.flatnonzero(wanted).tolist():
                a_full, a_small, at = both.scores("full", i), both.scores("small", i), place + a + i
                best, other = int(a_full.argmax()), int(a_small.argmax())
                positions += 1
                if at in known:
                    calculated, written = known[at]
                    as_before[0] += calculated == other
                    as_before[1] += 1
                    official[0] += written == best
                    official[1] += written >= 0
                if best != other or positions % SAMPLE == 0:
                    judge.add((len(texts), at), a_full, a_small, states[1][i])

    try:
        for group, kind, start, known, branches in plan(both):
            before = positions
            both.forget()
            read(0, start, 0, old.SKIP, known)
            for tokens, first, best in branches:
                both.twin(0, 1)
                read(1, tokens, len(start), first, best)
                both.drop(1)
            texts.append({"group": group, "kind": kind, "positions": positions - before})
            if positions // 5000 > before // 5000:
                print(f"{positions:,} positions after {time.monotonic() - begin:.0f} s", flush=True)
            if positions >= enough:
                break
        # How many best tokens change without the switch, only because the same text is read in smaller passes?
        tokens, seen = both.tokenize((old.SOURCE / old.FIT_FILES[0]).read_text("utf-8", "replace")[:20000])[:64 if small else CONTROL], []
        for size in (256, 8):
            both.forget()
            seen.append([])
            for a in range(0, len(tokens), size):
                go_on()
                both.feed("full", tokens[a:a + size])
                seen[-1] += [int(both.scores("full", i).argmax()) for i in range(len(tokens[a:a + size]))]
        control = {"positions": len(tokens), "other_best_token": sum(x != y for x, y in zip(*seen))}
    except TimeoutError as e:
        why = str(e)
    said = sorted({line.decode("utf-8", "replace").strip() for line in getattr(both, "log", ()) if b"shared inputs" in line})
    both.close()
    switches = {k: v for k, v in sorted(os.environ.items()) if k.startswith("GGML_VK_")}
    if PASS <= 16 and int(switches.get("GGML_VK_MMVQ_SHARED_FROM") or 0) in range(1, PASS + 1) and not any("in use for" in s for s in said):
        raise SystemExit("NOT VALID: GGML_VK_MMVQ_SHARED_FROM is set, but the engine never said that shared inputs are in use")

    judge.explain(new.Side(side))
    number = {"near-tie": 0, "miss": 0, "hard miss": 0, "FAULT": 0}
    for r in judge.rows:
        r["why"] = {"lost": "hard miss" if r["gap"] > old.HARD else "miss"}.get(r["why"], r["why"])
        if r["why"] != "same":
            number[r["why"]] += 1
    lost, sample = number["miss"] + number["hard miss"], [r for r in judge.rows if r["best"] == r["other"]]
    limits = [(f"at least {enough:,} positions", f"{positions:,}", positions >= enough),
              ("no fault of the engine", str(number["FAULT"]), not number["FAULT"]),
              ("no hard miss", str(number["hard miss"]), not number["hard miss"]),
              (f"at most {LOSSES:.2%} misses", f"{lost}, {lost / max(positions, 1):.3%}", lost <= LOSSES * positions)]
    rest = all(met for *_, met in limits[1:])
    verdict = "FAILED" if not rest else "PASSED" if limits[0][2] else "NOT COMPLETE"
    result = {"made": f"{dt.datetime.now():%Y-%m-%d %H:%M}", "model": model.name,
              "what": "Best token after each position in the patched engine: full word table against small copy",
              "verdict": verdict, "ended_early": why, "limits": limits, "positions": positions, "differ": number,
              "near_ties_share": number["near-tie"] / max(positions, 1), "control_full_table_passes_of_256_against_8": control,
              "same_as_calculated_in_E046": as_before, "without_the_switch_as_the_official_engine_wrote_in_E046": official,
              "compared_with_the_calculation": len(judge.rows),
              "least_agreement_of_the_512": min((r["same"] for r in judge.rows), default=None),
              "largest_difference_of_a_score": max((r["far"] for r in judge.rows), default=None), "texts": texts,
              "where": [{"text": r["form"][0], "place": r["form"][1], "why": r["why"], "better_by": round(r["gap"], 3)}
                        for r in judge.rows if r["why"] != "same"],
              "minutes": round((time.monotonic() - begin) / 60, 1), "peak_ram_mib": old.peak_ram(),
              "tokens_per_pass": PASS, "engine": old.ENGINE.name, "switches": switches, "log": said,
              "vulkan_sha256": bench.sha256_file(old.ENGINE / "ggml-vulkan.dll"),
              "engine_sha256": bench.sha256_file(old.ENGINE / "llama.dll"), "side_file_sha256": bench.sha256_file(side)}
    file = (small or old.OUT) / (f"{name}.json" if limits[0][2] else f"{name}-part.json")  # a part never replaces a whole result
    file.with_suffix(".tmp").write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
    os.replace(file.with_suffix(".tmp"), file)
    print("\n| Limit | Result | Met |\n|---|---|---|")
    for text, found, met in limits:
        print(f"| {text} | {found} | {'yes' if met else 'NO'} |")
    print(f"\n{verdict}{f', ended early: {why}' if why else ''}. Near-ties: {number['near-tie']} ({result['near_ties_share']:.2%}). "
          f"Full table twice, in passes of 256 and of 8 tokens: {control}.\nWith the switch, the same token as calculated in E046: "
          f"{as_before[0]:,} of {as_before[1]:,}. Without it, the same as the official engine wrote there: {official[0]:,} of {official[1]:,}."
          f"\nThe 512 agree with the calculation by {result['least_agreement_of_the_512'] or 0:.1%} or more, in "
          f"{len(sample)} positions without and {len(judge.rows) - len(sample)} with a difference.\n{result['minutes']} minutes, at most "
          f"{result['peak_ram_mib']} MiB of RAM. {file}")
    return verdict == "PASSED"


def stop():
    lock = bench.ROOT / bench.LOCK
    if NAME not in (bench.lock_owner(lock) or ""):
        return "nothing to stop: this test is not running"
    REQUEST.touch()
    try:
        end = time.monotonic() + 30
        while NAME in (bench.lock_owner(lock) or "") and time.monotonic() < end:
            time.sleep(0.2)
    finally:
        REQUEST.unlink(missing_ok=True)
    return "still running after 30 s" if NAME in (bench.lock_owner(lock) or "") else "stopped, the engine lock is free"


def main():
    global PASS
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("tiny", "full", "stop"))
    parser.add_argument("--work", type=Path, metavar="DIR", help="for tiny, and for a dry run of full with the 0.8B")
    parser.add_argument("--minutes", type=float, default=25)
    parser.add_argument("--engine", default=old.ENGINE.name, metavar="FOLDER", help="for full: a folder in engines\\")
    parser.add_argument("--pass", type=int, default=PASS, choices=(8, 256), dest="size", help="for full: tokens per pass")
    args = parser.parse_args()
    usual = (args.engine, args.size) == (old.ENGINE.name, PASS)
    if not usual and args.step == "tiny":
        raise SystemExit("--engine and --pass are only for full")
    name, PASS = "engine" if usual else f"engine-{args.engine}-{args.size}", args.size
    old.ENGINE = ROOT / "engines" / args.engine
    if args.step == "stop":
        return print(stop())
    if args.step == "full":
        dll = old.ENGINE / "llama.dll"
        if not dll.exists() or SWITCH.encode() not in dll.read_bytes():
            raise SystemExit(f"Not started: engines\\{args.engine}\\ does not contain patch 0004")
        if reason := new.hindrance():
            raise SystemExit(f"Not started: {reason}")
        if bench.other_engines() or winsys.memory()["available_mib"] < 12000:
            raise SystemExit(f"Not started. Other engines: {bench.other_engines() or 'none'}. Free RAM: {winsys.memory()['available_mib']} MiB")
        if args.work:
            quietly()
            args.work.mkdir(parents=True, exist_ok=True)
        with bench.engine_lock(f"{NAME} full, under {args.minutes + 2:g} minutes"):
            emergency = threading.Timer(60 * args.minutes + 120, os._exit, [3])
            emergency.daemon = True
            emergency.start()
            raise SystemExit(0 if full(args.minutes, args.work and args.work.resolve(), name=name) else 1)
    if not args.work:
        raise SystemExit("tiny needs --work DIR")
    quietly()
    args.work.mkdir(parents=True, exist_ok=True)
    if bench.other_engines() or winsys.memory()["available_mib"] < 6000:
        raise SystemExit(f"Not started. Other engines: {bench.other_engines() or 'none'}. Free RAM: {winsys.memory()['available_mib']} MiB")
    with bench.engine_lock(f"{NAME} tiny, under 4 minutes"):
        emergency = threading.Timer(240, os._exit, [3])  # a lock without its process counts as left over
        emergency.daemon = True
        emergency.start()
        good = tiny(args.work.resolve())
    raise SystemExit(0 if good else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
