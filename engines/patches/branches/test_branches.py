r"""Is a pass with branches right? (idea N25, patches 0009, 0010 and 0012)

    python -I -B engines\patches\branches\test_branches.py check     tests this program with made-up layers, some of them broken on purpose.
                                                                     Half a minute, no engine
    python -I -B engines\patches\branches\test_branches.py nodes     after the step trees of build.py: the two new GPU programs alone, with
                                                                     random numbers. Half a minute, hardly any memory
    python -I -B engines\patches\branches\test_branches.py engine    after its step llama: whole passes with the small Qwen3.5-0.8B. About a
                                                                     minute, 3 GB of RAM
    python -I -B engines\patches\branches\test_branches.py stop      ends it within seconds

    --control       for nodes and engine: only what works without branches, with the folder engines\llama.cpp-b13683-own\. This way, most of
                    this program can be tried before anything is built
    --cpu           on the processor instead (patch 0012, after the step cpu). It shows whether a fault is in llama.dll or in a GPU program
    --big           for engine: with the 9B, as the last check before a timed run. 2 to 3 minutes, 9 GB of RAM
    --plain         without the switches of the other patches. It shows whether a fault comes from them
    --engine NAME   another folder below engines\

The minutes are estimates. Nothing is timed, so other programs do no harm. It runs with the lowest priority on the 8 efficiency cores and
holds the engine lock. The words row, tree, path and place are explained in rules.py.

What has to be true
- nodes: every row of a tree gives the same numbers as a plain calculation in which its running state continues from the state of its parent.
- engine: every row of a tree gets the same scores as the last token of a plain chain that holds only its path. The chain is read by a
  context without LLAMA_BRANCHES, afresh for each path. Then the text goes on from any row, and the next pass is compared in the same way.
  So a guess that was not really forgotten shows up there.

When two scores count as the same: passes of other lengths use other GPU programs, which round differently. How much that is, is measured
with plain chains in passes of two lengths. A row is a fault if its scores differ by more than three times that, or if it has another best
token that the plain chain rates lower by more than 0.32 (the limit for a near-tie in all checks of this project). To show that these
limits are strict enough, some trees are also compared with the wrong chain on purpose, and that has to be noticed.
"""
import argparse
import ctypes as C
import itertools
import os
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "6")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT, ENGINES = HERE.parents[2], HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "research")]
import record_rounds as rr  # noqa: E402  (before numpy, because it sets the number of numpy's threads)

import bench  # noqa: E402
import ggml_direct  # noqa: E402
import numpy as np  # noqa: E402
import rules  # noqa: E402
import winsys  # noqa: E402

old, I, P = rr.old, rr.I, rr.P
NAME, REQUEST = "test_branches.py", HERE / "STOP"  # while this file exists, nothing starts and a running test ends
SMALL = ROOT / "models" / "gguf" / "Qwen3.5-0.8B-Q4_K_M.gguf"
SWITCHES = {"GGML_VK_MMV_MAX_COLS": "16", "GGML_VK_RM_KQ_INT": "2", "GGML_VK_MMVQ_LARGE_M": "12288", "GGML_VK_GDN_DIRECT_STATE": "1",
            "GGML_VK_MMVQ_SHARED_FROM": "2"}  # as in a timed run with branches, but without the small copy of the word table
NEW = [("llama_batch_ext_set_parent", rr.B, P, I, I), ("llama_memory_seq_commit_path", rr.B, P, I, I, I),
       ("llama_supports_branches", rr.B, P, C.POINTER(I))]  # patch 0010
MEMORY = [("llama_state_seq_get_size", C.c_size_t, P, I), ("llama_state_seq_get_data", C.c_size_t, P, P, C.c_size_t, I),
          ("llama_state_seq_set_data", C.c_size_t, P, P, C.c_size_t, I)]

ROWS = 16                                     # the longest pass that can be undone: the last written token and 15 guesses
KINDS = ("odds", "comb", "wide", "star", "chain")  # see some_tree() in rules.py. "odds" looks like the trees from DFlux's own odds
HEADS, SIZE, CHANNELS = 32, 128, 12288        # the running state and the short mix of one layer of the 9B
SAME = 1e-4                                   # nodes: largest difference that still counts as rounding, as a share of the largest number
LEAVES = 8                                    # engine: at most so many paths of a tree are read as plain chains


def go_on():
    if REQUEST.exists():
        raise SystemExit("Stopped")


def chain_of(n):
    return [i - 1 for i in range(n)]


# ---------------------------------------------------------------- single nodes: the layer with the running state

def update(state, k, v, gate, beta):
    """One token changes the state [head, value, key]. The formula of ggml_compute_forward_gated_delta_net_one_chunk() in ops.cpp."""
    state = state * np.exp(gate)[:, None]
    change = (v - np.einsum("hvk,hk->hv", state, k)) * beta
    return state + change[:, :, None] * k[:, None]


def result(state, q):
    return np.einsum("hvk,hk->hv", state, q) / np.sqrt(q.shape[-1])


def repeated(c):
    """The state after the accepted rows of the pass before."""
    state = c["state"]
    for row in c["again"]:
        state = update(state, c["pk"][row], c["pv"][row], c["pgb"][row], c["pgb"][ROWS + row])
    return state


def by_hand(c):
    """The results of all rows and the state to be stored. No list of steps: every row simply continues from the state of its parent."""
    stored, states, out = repeated(c), [], []
    for row, parent in enumerate(c["parents"]):
        states.append(update(states[parent] if row else stored, *(c[name][row] for name in "kvgb")))
        out.append(result(states[row], c["q"][row]))
    return np.array(out), stored if c["keep"] else states[-1]


def pretend_delta(c, steps, direct):
    """In place of the GPU program: follows the list as gated_delta_net.comp does. Only for the command check."""
    state = stored = repeated(c)
    saved, out = None, np.full(c["q"].shape, np.nan)
    for step in steps or [row | rules.WRITE for row in range(len(out))]:
        row = step & 0xffff
        state = update(saved if step & rules.BACK else state, *(c[name][row] for name in "kvgb"))
        if step & rules.SAVE:
            saved = state
        if step & rules.WRITE:
            out[row] = result(state, c["q"][row])
    return out, stored if c["keep"] else state


def made_up(r, parents, again):
    """Random numbers for one node. again: the accepted rows of the pass before, which it repeats first."""
    def unit(n):
        x = r.normal(size=(n, HEADS, SIZE))
        return x / np.linalg.norm(x, axis=-1, keepdims=True)

    def gates(n):
        return -np.exp(r.normal(-2, 1, (n, HEADS, 1)))

    def strengths(n):
        return 1 / (1 + np.exp(-r.normal(size=(n, HEADS, 1))))

    n = len(parents)
    c = {"q": unit(n), "k": unit(n), "v": r.normal(size=(n, HEADS, SIZE)), "g": gates(n), "b": strengths(n),
         "state": r.normal(0, 0.1, (HEADS, SIZE, SIZE)), "pk": unit(ROWS), "pv": r.normal(size=(ROWS, HEADS, SIZE)),
         "pgb": np.concatenate([gates(ROWS), strengths(ROWS)])}
    c = {name: x.astype(np.float32) for name, x in c.items()}
    return c | {"parents": parents, "again": again, "keep": 2 <= n <= ROWS}  # as in the engine: other passes cannot be undone


def delta_cases(r, control):
    """Yields (what it shows, the numbers, the list of steps, whether this list is wrong on purpose). Without a list, the node is an ordinary
    one for the official program. An empty list stands for all rows in their order."""
    for n in (1, 8, ROWS, 40):
        yield "official program", made_up(r, chain_of(n), list(range(int(r.integers(4))))), None, False
    if control:
        return
    for n in (1, 40):
        yield "no steps given", made_up(r, chain_of(n), [0, 2, 5]), [], False
    for n, kind in itertools.product((8, 12, ROWS), KINDS):
        parents = rules.some_tree(r, n, kind)
        c = made_up(r, parents, rules.path(rules.some_tree(r, ROWS, "wide"), int(r.integers(ROWS))))
        yield kind, c, rules.steps(parents), False
        if parents != chain_of(n):
            yield kind, c, rules.steps(chain_of(n)), True


# ---------------------------------------------------------------- single nodes: the short mix

def mixed(x, kernel, window, look, silu):
    """Every row mixes four columns of [three tokens before | the rows of this pass]."""
    y = np.einsum("nlc,cl->nc", np.concatenate([window, x])[rules.columns(chain_of(len(x))) if look is None else look], kernel)
    return y / (1 + np.exp(-y)) if silu else y


def mix_cases(r, control):
    for n in (1, 8, ROWS, 40):
        yield "official program", chain_of(n), None, False
    if control:
        return
    for n, kind in itertools.product((8, 12, ROWS), KINDS):
        parents = rules.some_tree(r, n, kind)
        yield kind, parents, rules.columns(parents), False
        if parents != chain_of(n):
            yield kind, parents, rules.columns(chain_of(n)), True


# ---------------------------------------------------------------- single nodes: on a device of the engine

def on_device(ggml, device):
    """Both nodes in the form in which patch 0010 makes them, as the two functions that nodes() needs."""
    def delta(c, steps, direct):
        n, state = len(c["parents"]), HEADS * SIZE * SIZE
        results = n * HEADS * SIZE
        with ggml.graph(device) as g:
            held, count = g.put(c["state"]), g.put(np.array([len(c["again"])], np.int32))
            node = g.call("ggml_gated_delta_net_ext", *(g.put(c[name]) for name in "qkvgb"), held, *(g.put(c[name]) for name in ("pk", "pv", "pgb")),
                          count, c["keep"])
            if steps is not None:
                rows = c["again"] + [0] * (ROWS - len(c["again"]))
                node.contents.op_params[3] = 1
                node.contents.src[9] = g.put(np.array([len(c["again"]), len(steps), *rows, *steps], np.int32))
            new, out = g.call("ggml_view_1d", node, state, 4 * results), g.call("ggml_view_1d", node, results, 0)
            if direct:  # into the memory of the old state, as in the engine. With patch 0003, the program itself writes there
                new = g.call("ggml_cpy", new, g.call("ggml_view_1d", held, state, 0))
            new, out = g.run(new, out)
        return out.reshape(n, HEADS, SIZE), new.reshape(HEADS, SIZE, SIZE)

    def mix(x, kernel, window, look, silu):
        with ggml.graph(device) as g:
            node = g.call("ggml_ssm_conv", g.put(np.concatenate([window, x]).T), g.put(kernel))
            if look is not None:
                tree = g.call("ggml_new_tensor_2d", ggml_direct.F32, CHANNELS, len(x))
                tree.contents.op = node.contents.op
                tree.contents.op_params[0] = 1
                for i, source in enumerate((x, kernel, window, np.array(look, np.int32))):
                    tree.contents.src[i] = g.put(source)
                node = tree
            out, = g.run(g.call("ggml_silu", node) if silu else node)
        return out.reshape(len(x), CHANNELS)

    return delta, mix


def nodes(delta, mix, control=False):
    """Compares both nodes with the calculations by hand. Returns whether everything is as it should be."""
    r, found = np.random.default_rng(1), []

    def add(layer, kind, broken, pairs):
        apart = [float(np.abs(got - want).max() / np.abs(want).max()) for got, want in pairs]
        found.append((layer, kind, broken, max(apart) if all(np.isfinite(apart)) else np.inf))

    for kind, c, steps, broken in delta_cases(r, control):
        want = by_hand(c)
        for direct in (False, True):
            go_on()
            add("running state", kind, broken, zip(delta(c, steps, direct), want))
    for kind, parents, look, broken in mix_cases(r, control):
        x, kernel, window = (r.normal(size=size).astype(np.float32) for size in ((len(parents), CHANNELS), (CHANNELS, 4), (3, CHANNELS)))
        for silu in (False, True):
            go_on()
            add("short mix", kind, broken, [(mix(x, kernel, window, look, silu), mixed(x, kernel, window, rules.columns(parents), silu))])

    print(f"\n| Layer | Tree | Nodes | Largest difference | At most {SAME:.0e} | Wrong list on purpose: smallest difference |\n|---|---|---|---|---|---|")
    good = True
    for layer, kind in dict.fromkeys(f[:2] for f in found):
        right, wrong = ([f[3] for f in found if f[:3] == (layer, kind, broken)] for broken in (False, True))
        fits, noticed = max(right) <= SAME, all(x > 100 * SAME for x in wrong)
        good = good and fits and noticed
        print(f"| {layer} | {kind} | {len(right)} | {max(right):.1e} | {'yes' if fits else 'NO'} "
              f"| {f'{min(wrong):.1e}' + ('' if noticed else ', NOT NOTICED') if wrong else '-'} |")
    return good


# ---------------------------------------------------------------- whole passes

class Refused(RuntimeError):
    pass


class Engine:
    """One model in two contexts: "tree" is made with LLAMA_BRANCHES=1. "chain" is made without it and serves as the measure."""

    def __init__(self, model, gpu, control):
        self.lib, params, context = rr.library()
        self.nothing = (P * 1)(None)  # an empty list of devices: everything runs on the processor
        params.load_mode = 0
        if not gpu:
            params.devices, params.n_gpu_layers = C.cast(self.nothing, P), 0
        self.model = self.made(self.lib.llama_model_load_from_file(str(model).encode(), params))
        self.vocab = self.lib.llama_model_get_vocab(self.model)
        context.n_ctx, context.n_batch, context.n_ubatch, context.swa_full = 1024, 512, 128, False
        context.n_rs_seq, context.n_outputs_max, context.n_outputs_max_per_seq = ROWS - 1, ROWS, ROWS
        context.n_threads = context.n_threads_batch = 6
        context.offload_kqv = context.op_offload = gpu
        self.contexts, self.batches = {}, {}
        for name in ("chain", "tree"):
            wanted, start = name == "tree" and not control, len(rr.LOG_LINES)
            os.environ["LLAMA_BRANCHES"] = str(int(wanted))
            self.contexts[name] = self.made(self.lib.llama_init_from_model(self.model, context))
            if (b"accepts trees of up to 16 tokens" in b"".join(rr.LOG_LINES[start:])) != wanted:
                raise SystemExit(f"The context {name!r} does not say what it should:\n{self.log()[-3000:]}")
            self.batches[name] = self.made(self.lib.llama_batch_ext_init(self.contexts[name]))

    @staticmethod
    def log():
        return b"".join(rr.LOG_LINES).decode("utf-8", "replace")

    def made(self, pointer):
        if not pointer:
            raise SystemExit(f"The engine did not load:\n{self.log()[-3000:]}")
        return pointer

    def forget(self, name):
        self.lib.llama_memory_clear(self.lib.llama_get_memory(self.contexts[name]), True)

    def read(self, name, tokens, first, parents=None, scored=None):
        """One pass. Returns the scores after the last `scored` tokens, or after all of them."""
        lib, batch, n = self.lib, self.batches[name], len(tokens)
        scored = n if scored is None else scored
        lib.llama_batch_ext_clear(batch)
        for i, token in enumerate(tokens):
            if lib.llama_batch_ext_add_token(batch, 0, token) != i or not lib.llama_batch_ext_set_pos(batch, i, (I * 1)(first + i)) \
                    or not lib.llama_batch_ext_set_output_logits(batch, i, i >= n - scored) \
                    or parents and not lib.llama_batch_ext_set_parent(batch, i, parents[i]):
                raise RuntimeError(f"the engine did not take entry {i} into a batch:\n{self.log()[-1000:]}")
        if code := lib.llama_process(self.contexts[name], 1, batch):  # 1: decode
            raise Refused(f"llama_process returned {code}:\n{self.log()[-1000:]}")
        return np.array([np.ctypeslib.as_array(lib.llama_get_logits_ith(self.contexts[name], i), (old.VOCAB,)) for i in range(n - scored, n)])

    def commit(self, place, leaf):
        """The text goes on after this row, whose next place is `place`."""
        return self.lib.llama_memory_seq_commit_path(self.contexts["tree"], 0, place, leaf)

    def undo(self, place):
        """The usual way for chains: forgets everything from this place on."""
        return self.lib.llama_memory_seq_rm(self.lib.llama_get_memory(self.contexts["tree"]), 0, place, -1)

    def reload(self):
        """Saves the memory, clears it and loads it again."""
        context = self.contexts["tree"]
        size = self.lib.llama_state_seq_get_size(context, 0)
        data = (C.c_uint8 * size)()
        saved = self.lib.llama_state_seq_get_data(context, data, size, 0)
        self.forget("tree")
        return size > 0 and saved == size and self.lib.llama_state_seq_set_data(context, data, size, 0) == size

    def refusals(self, text, words):
        """What the engine has to refuse. Returns the findings and the tokens with which the text goes on."""
        lib, count, place, tokens, parents = self.lib, I(), len(text), words[:3], [-1, 0, 0]

        def refused(name, *arguments):
            try:
                self.read(name, *arguments)
            except Refused:
                return True
            return False

        self.forget("chain")
        self.read("chain", text, 0, scored=0)
        found = [("the context with the switch says that it accepts 16 rows",
                  lib.llama_supports_branches(self.contexts["tree"], C.byref(count)) and count.value == ROWS),
                 ("the one without it says no", not lib.llama_supports_branches(self.contexts["chain"], None)),
                 ("and refuses a tree", refused("chain", tokens, place, parents)),
                 ("a tree at a wrong place is refused", refused("tree", tokens, place + 1, parents))]
        self.read("tree", tokens, place, parents)
        found += [("after a tree, no other pass before the commit", refused("tree", tokens[:1], place + 3)),
                  ("and nothing is saved before it", lib.llama_state_seq_get_size(self.contexts["tree"], 0) == 0),
                  ("a commit with a wrong place is refused", not self.commit(place + 3, 2)),
                  ("the right one works", self.commit(place + 2, 2))]
        return found, [tokens[0], tokens[2]]

    def close(self):
        for batch in self.batches.values():
            self.lib.llama_batch_ext_free(batch)
        for context in self.contexts.values():
            self.lib.llama_free(context)
        self.lib.llama_model_free(self.model)


class Pretend:
    """In place of the engine: the made-up layers of rules.py. Only for the command check. wrong: breaks one rule on purpose."""

    def __init__(self, wrong=None):
        self.models = {"tree": rules.Small(3, wrong=wrong), "chain": rules.Small(3)}
        self.table = np.random.default_rng(3).normal(size=(3, 500))  # turns a result into scores

    def forget(self, name):
        self.models[name].clear()

    def read(self, name, tokens, first, parents=None, scored=None):
        looked = self.models[name].read(tokens, parents, 2 <= len(tokens) <= ROWS)[-1]
        return (looked @ self.table)[len(tokens) - (len(tokens) if scored is None else scored):]

    def commit(self, place, leaf):
        self.models["tree"].accept(leaf)
        return self.models["tree"].next == place

    def undo(self, place):
        model = self.models["tree"]
        if model.pending:
            model.accept(place - model.next - 1)
        return model.next == place

    def reload(self):
        return True

    def refusals(self, text, words):
        return [], []


class Judge:
    def __init__(self):
        self.rows, self.rounding, self.broken = [], [], []

    @staticmethod
    def look(got, want):
        """By how much the plain chain rates its own best token above the one found, and the usual difference between two scores."""
        return float(want.max() - want[got.argmax()]), float(np.sqrt(np.mean(np.square(got.astype(np.float64) - want))))

    def limit(self):
        return 3 * max(self.rounding, default=0) + 0.01

    def is_fault(self, gap, apart):
        return not (gap <= old.HARD and apart <= self.limit())  # also a fault if one of them is not a number

    def faults(self):
        return [row for row in self.rows if self.is_fault(*row[-2:])]

    def noticed(self):
        """The share of the wrong comparisons that counts as a fault."""
        return sum(self.is_fault(*pair) for pair in self.broken) / len(self.broken) if self.broken else None

    def show(self):
        print(f"\n| Pass | Rows of it | Compared | Same best token | Near-tie | Fault | Largest usual difference, at most {self.limit():.3f} "
              "|\n|---|---|---|---|---|---|---|")
        for kind, n in dict.fromkeys(row[:2] for row in self.rows):
            rows = [row for row in self.rows if row[:2] == (kind, n)]
            bad = sum(self.is_fault(*row[-2:]) for row in rows)
            same = sum(row[3] == 0 for row in rows if not self.is_fault(*row[-2:]))
            print(f"| {kind} | {n} | {len(rows)} | {same} | {len(rows) - bad - same} | {bad} | {max(row[4] for row in rows):.3f} |")
        for kind, n, row, gap, apart in self.faults()[:20]:
            print(f"FAULT: {kind}, {n} rows, row {row}: the best token is another one by {gap:.3f}, the scores usually differ by {apart:.3f}")
        print(f"Rounding, measured with plain chains in passes of two lengths: scores usually differ by up to {max(self.rounding, default=0):.3f}")


def plan(sizes, control):
    """The passes of a text: trees of all kinds, and between them everything else that happens in a chat."""
    others = [("undone", 8), ("single", 1), ("undone", ROWS), ("long", 20), ("saved", 0), ("undone", 12), ("refused", 3)]
    if control:
        return others[:-1] * 3
    trees = [(kind, n) for n in sizes for kind in KINDS]
    return [step for pair in itertools.zip_longest(trees, others) for step in pair if step]


def story(e, passes, words, start):
    """A text of many passes in the context "tree". Every row of every pass is compared with a plain chain. After each pass, the text goes on
    from any of its rows. undone: a chain that is taken back in the usual way. long: too many tokens to be taken back."""
    r, judge, findings, text = np.random.default_rng(2), Judge(), [], list(words[:start])
    e.forget("tree")
    e.read("tree", text, 0, scored=0)

    def plain(tokens, rows=0, scored=None):
        """These tokens as a plain chain after the text. rows: fills up the pass, because other lengths use other programs."""
        e.forget("chain")
        e.read("chain", text, 0, scored=0)
        return e.read("chain", tokens + tokens[:1] * (rows - len(tokens)), len(text), scored=scored)

    for kind, n in passes:
        go_on()
        if kind == "saved":
            findings.append(("a saved memory can be loaded again", e.reload()))
            continue
        if kind == "refused":
            found, more = e.refusals(text, words)
            findings += found
            text += more
            continue
        place, tree, tokens = len(text), kind in KINDS, r.choice(words, n).tolist()
        parents = rules.some_tree(r, n, kind if tree else "chain")
        if n > ROWS:
            judge.rows.append((kind, n, n - 1, *judge.look(e.read("tree", tokens, place, scored=1)[0], plain(tokens, scored=1)[0])))
            text += tokens
            continue
        got, seen = e.read("tree", tokens, place, parents if tree else None), set()
        for end in r.permutation(sorted(set(range(n)) - set(parents)))[:LEAVES].tolist():
            path = rules.path(parents, end)
            chain = [tokens[row] for row in path]
            want = plain(chain, n)
            judge.rows += [(kind, n, row, *judge.look(got[row], want[i])) for i, row in enumerate(path) if row not in seen]
            seen.update(path)
        judge.rounding += [judge.look(a, b)[1] for a, b in zip(plain(chain[:5]), want)]
        if kind == "comb":  # on purpose: rows that are not a chain, compared with the same tokens as a chain
            judge.broken += [judge.look(got[row], wrong) for row, wrong in enumerate(plain(tokens))
                             if rules.path(parents, row) != list(range(row + 1))]
        path = rules.path(parents, int(r.integers(n)))
        if not (e.commit(place + len(path), path[-1]) if tree else e.undo(place + len(path))):
            raise SystemExit(f"FAILED: the engine cannot go on from row {path[-1]} of a pass of the kind {kind!r}")
        text += [tokens[row] for row in path]
    return judge, findings


def engine(model, gpu, control, sizes):
    begin = time.monotonic()
    e = Engine(model, gpu, control)
    words = old.Engine.tokenize(e, (old.SOURCE / "CONTRIBUTING.md").read_text("utf-8", "replace")[:3000])
    print(f"{model.name} loaded after {time.monotonic() - begin:.0f} s", flush=True)
    judge, findings = story(e, plan(sizes, control), words, 24)
    if gpu and not control:
        findings.append(("the GPU program for trees was in use", "passes over trees of guesses" in e.log()))
    said = dict.fromkeys(line for line in e.log().splitlines() if line.startswith("ggml_vulkan: ") and ("=" in line or " in use" in line))
    e.close()
    judge.show()
    if not control:
        findings.append((f"the wrong comparisons were noticed, {judge.noticed():.0%} of {len(judge.broken)} (at least 90%)", judge.noticed() >= 0.9))
    for what, right in findings:
        print(f"{'yes' if right else 'NO '}  {what}")
    print("\nSwitches in the log:", *said or ["none"], sep="\n")
    print(f"{time.monotonic() - begin:.0f} s, at most {old.peak_ram()} MiB of RAM")
    return not judge.faults() and all(right for _, right in findings)


# ---------------------------------------------------------------- commands

def check():
    """Tests this program itself. The made-up layers have to pass, and each broken rule has to be noticed."""
    rules.check()
    good = nodes(pretend_delta, mixed)
    for wrong in (None, *rules.WRONG):
        judge, _ = story(Pretend(wrong), plan((8,), False), list(range(50)), ROWS + 2)
        faults, noticed = len(judge.faults()), judge.noticed()
        fits = faults > 0 if wrong else not faults and noticed >= 0.9
        good = good and fits
        print(f"{rules.WRONG.get(wrong, 'nothing is broken')}: {faults} of {len(judge.rows)} rows are faults{'' if fits else '. UNEXPECTED'}")
    return good


def quietly():
    """Lowest priority and only the efficiency cores."""
    k32 = C.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = P
    k32.SetPriorityClass.argtypes, k32.SetProcessAffinityMask.argtypes = [P, C.c_uint32], [P, C.c_size_t]
    k32.SetPriorityClass(k32.GetCurrentProcess(), 0x40)
    k32.SetProcessAffinityMask(k32.GetCurrentProcess(), 0x3FC)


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


def run(args):
    folder = ENGINES / (args.engine or "llama.cpp-b13683-" + ("own" if args.control else "branches-cpu" if args.cpu else
                                                              "shared-trees" if args.step == "nodes" else "branches"))
    if not (folder / "ggml-vulkan.dll").exists():
        raise SystemExit(f"Not started: there is no engine in {folder}. The folders for branches come from build.py")
    free, needed = winsys.memory()["available_mib"], 2000 if args.step == "nodes" else 10500 if args.big else 6000
    if REQUEST.exists() or bench.other_engines() or free < needed:
        raise SystemExit(f"Not started. Other engines: {bench.other_engines() or 'none'}. Free RAM: {free} MiB, needed: {needed}. "
                         f"{REQUEST} exists: {REQUEST.exists()}")
    quietly()
    for name in [k for k in os.environ if k.upper().startswith(bench.ENV_PREFIXES)]:
        del os.environ[name]
    os.environ |= {"KMP_BLOCKTIME": "1"} | ({} if args.plain else SWITCHES)
    minutes = 3 if args.step == "nodes" else 10 if args.big or args.cpu else 5
    with bench.engine_lock(f"{NAME} {args.step}, under {minutes} minutes"):
        emergency = threading.Timer(60 * minutes, os._exit, [3])  # a lock without its process counts as left over
        emergency.daemon = True
        emergency.start()
        if args.step == "nodes":
            ggml = ggml_direct.Ggml(folder)
            good = nodes(*on_device(ggml, "CPU" if args.cpu else "Vulkan0"), args.control)
            if not args.cpu:
                proofs = [] if args.plain else ["GGML_VK_GDN_DIRECT_STATE=1"]
                for proof in proofs + ([] if args.control else ["passes over trees of guesses"]):
                    print(f"{'yes' if ggml.said(proof) else 'NO '}  the log says {proof!r}")
                    good = good and ggml.said(proof)
            return good
        old.ENGINE = folder
        old.FUNCTIONS += MEMORY + ([] if args.control else NEW)
        return engine(old.MODEL if args.big else SMALL, not args.cpu, args.control, (ROWS, 8) if args.big or args.cpu else (ROWS, 12, 8))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("check", "nodes", "engine", "stop"))
    for name in ("control", "cpu", "big", "plain"):
        parser.add_argument(f"--{name}", action="store_true")
    parser.add_argument("--engine", metavar="NAME")
    args = parser.parse_args()
    if args.step == "stop":
        return print(stop())
    try:
        good = check() if args.step == "check" else run(args)
    except (bench.RunError, ggml_direct.GgmlError, Refused) as e:
        raise SystemExit(f"FAILED: {e}") from None
    print("\nPASSED" if good else "\nFAILED")
    raise SystemExit(0 if good else 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
