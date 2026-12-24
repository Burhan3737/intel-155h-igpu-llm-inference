r"""Tests word_table_test2.py (E046) with small made-up data for which the right answer is known. No engine, no graphics unit.

    python -I -B research\word_table_test2_check.py --work DIR               all parts
    python -I -B research\word_table_test2_check.py --work DIR --only rules  one part

steps    the choice of the 8,192, then 512, then 16 candidates, against sorting everything. With the engine's own library, like the test
rules    every limit and condition of E046, on both sides of it, and the balance of the times
reading  reads and answers the real texts with a pretend engine, for 40 and for 8 chats at once, and checks every noted position
whole    all steps of the test and all their files, with a small made-up model. For ten planted tokens, it is known which ones the small
         copy loses, and by how much. All other positions are compared with a plain calculation
start    the engine lock, free RAM, the lid, the charger, the request to stop, the time limit, and steps that fail

It writes only into DIR and uses a lock file of its own there. What it cannot test: the calls of the real engine, and real speeds.
"""
import argparse
import contextlib
import ctypes as C
import io
import json
import os
import re
import shutil
import sys
import threading
import time
import types
import zlib
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_test2 as new  # noqa: E402

import numpy as np  # noqa: E402

old, bench, winsys = new.old, new.bench, new.winsys

TOKENS, WIDTH, INNER = 6016, 512, 120  # of the made-up model: tokens, numbers per state, and directions in which states usually vary
STRENGTH = 0.98 ** np.arange(INNER)
PLANTED = (("far", 1.0), ("middle", 0.8), ("narrow", 0.6), ("near", 0.7), ("far", 0.1),  # where the token stands in the rough order, and
           ("middle", 0.2), ("narrow", 0.2), ("near", 0.1), ("far", 0.5), ("far", 0.25))  # by how much it is truly the best one
LOST = {"far": (True, True), "middle": (True, True), "narrow": (False, True), "near": (False, False)}  # with FORM, with NARROW
LAPTOP = {"lid": "open"}


@contextlib.contextmanager
def silent():
    """Keeps what the script prints, and shows it only if something fails."""
    text = io.StringIO()
    try:
        with contextlib.redirect_stdout(text):
            yield text
    except BaseException:
        print(text.getvalue())
        raise


def refused(function, *given, kind=SystemExit, **named):
    """The reason why a call ends itself."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            function(*given, **named)
    except kind as e:
        return str(e)
    raise AssertionError("this should have been refused")


# ---------------------------------------------------------------- the choice of the candidates

def check_steps(folder):
    old.library()  # the structures of the official DLLs
    rng = np.random.default_rng(1)
    x = rng.normal(size=(300, 2016)).astype(np.float32)
    assert np.allclose(np.concatenate([new.unpack(part) for part in new.halves(x)], 1), old.stored(x), rtol=1e-5, atol=1e-7), "packing"
    for size, n in ((248320, 8192), (248320, 4096), (8192, 512), (512, 16), (100, 16), (16, 16)):
        scores = rng.normal(size=size).astype(np.float32)
        assert np.array_equal(new.best(scores, n), np.sort(np.argsort(scores)[size - n:])), "picking"

    # 12,032 made-up rows and a made-up side file, both in the real width
    rows, k, (keep, last) = 12032, new.FIRST, new.FORM
    assert (keep, last) == (8192, 512)
    words = rng.integers(0, 256, (rows, 16, 210), np.uint8)
    words[..., 208:210] = np.array([2e-4], "<f2").view(np.uint8)
    table = types.SimpleNamespace(take=lambda which: old.q6_k(words[which]))

    def exactly(state):
        return np.concatenate([table.take(s) @ state for s in old.parts(rows, 1024)])
    size = exactly(rng.normal(size=new.DIM).astype(np.float32)).std()
    turn = (0.01 * rng.normal(size=(2 * k, new.DIM))).astype(np.float16)
    copy = [new.pack(0.005 * size * rng.normal(size=(rows, k))) for _ in range(2)]
    new.write_side_file(folder / "made-up.gguf", turn, copy, words.reshape(rows, -1))
    side = new.Side(folder / "made-up.gguf")
    assert all(np.array_equal(a, b) for a, b in zip(side.turn + side.copy, [turn[:k], turn[k:], *copy])), "side file"
    assert np.array_equal(np.frombuffer(side.file.bytes_of("rows.sample"), np.uint8), words[::rows // 64].ravel()), "sample of rows"

    chain = new.Chain(words.reshape(rows, -1), side)
    for _ in range(4):
        state = rng.normal(size=new.DIM).astype(np.float32)
        truth = exactly(state)
        assert np.allclose(side.rough(state[None])[0], new.unpack(copy[0]) @ (turn[:k].astype(np.float32) @ state), atol=1e-3 * size), "rough scores"
        rough = (truth + 0.2 * size * rng.normal(size=rows)).astype(np.float32)
        token = chain(rough, state)
        first = np.sort(np.argsort(rough)[-keep:])
        more = rough[first] + new.unpack(copy[1][first]) @ (turn[k:].astype(np.float32) @ state)
        final = first[np.argsort(more)[-last:]]
        top = chain.final[np.argsort(truth[chain.final])[-16:]]
        assert np.array_equal(chain.first, first) and np.abs(chain.more - more).max() < 0.02 * size, "step 2, further columns"
        assert len(np.setdiff1d(chain.final, final)) <= 5, "step 2, the 512 best"  # the library rounds, so a few at the border differ
        assert np.abs(chain.exact - truth[chain.final]).max() < 0.05 * size and len(np.setdiff1d(chain.top, top)) <= 2, "step 3"
        assert token == truth.argmax() and abs(chain.sure.max() - truth.max()) < 1e-3 * size, "the best token"

    # the best token stands exactly at the last place that is kept, or one place behind it
    token, others = int(truth.argmax()), np.delete(np.arange(rows), truth.argmax())
    for kept_first in (True, False):
        for kept_last in (True, False):
            rough = rng.normal(size=rows).astype(np.float32)
            order = others[np.argsort(-rough[others])]
            ahead = keep - 1 if kept_first else keep
            rough[token] = (rough[order[ahead - 1]] + rough[order[ahead]]) / 2
            ahead = last - 1 if kept_last else last
            lift = (rough[order[ahead - 1]] + rough[order[ahead]]) / 2 - rough[token]
            made = types.SimpleNamespace(further=lambda state, tokens: np.where(tokens == token, lift, 0).astype(np.float32))
            behind = new.gap(table, made, rough, state, token, truth.max(), new.FORM)
            if kept_first and kept_last:
                assert behind is None, "a token in the last place that counts"
            else:
                assert abs(behind - (truth.max() - truth[order[:last]].max())) < 1e-3 * size, "a token just behind it"


# ---------------------------------------------------------------- the limits

def check_rules(folder):
    missing = [name for module, names in ((bench, "ROOT LOCK ENV_PREFIXES RunError tagged engine_lock lock_owner other_engines"),
                                          (winsys, "Counters Proc laptop on_ac memory")) for name in names.split() if not hasattr(module, name)]
    assert not missing and bench.tagged("x", 7) == "[Request 000007]\n\nx", f"the harness has changed: {missing}"
    assert (new.FIRST, new.ALL, new.FORM, new.LEAST, new.SAVES, old.HARD) == (1024, 2048, (8192, 512), 13000, 13, 0.32), "the form fixed for E046"

    just = {"n": 13000, "misses": 6, "hard_ones": 0, "saved": 13.0, "agrees": 0.995, "shared": 0.97, "same": 159, "sampled": 160,
            "at_risk": 2000, "load": 4.9}
    cases = [({}, "PASSED", None), ({"n": 14000, "misses": 7}, "PASSED", None),
             ({"n": 12999}, "FAILED", 0), ({"hard_ones": 1}, "FAILED", 1), ({"misses": 7}, "FAILED", 2), ({"saved": 12.99}, "FAILED", 3),
             ({"agrees": 0.9949}, "NOT VALID", 4), ({"shared": 0.9699}, "NOT VALID", 5), ({"same": 158}, "NOT VALID", 6),
             ({"at_risk": 2001}, "NOT VALID", 7), ({"load": 5.0}, "NOT VALID", 8), ({"load": 5.0, "hard_ones": 1}, "NOT VALID", None)]
    for change, want, broken in cases:
        limits, valid, verdict = new.decide(**{**just, **change})
        assert verdict == want, f"{change}: {verdict} instead of {want}"
        if broken is not None:
            assert [not met for *_, met in limits + valid] == [i == broken for i in range(9)], f"{change}: another line is broken"
    assert new.hard([0.1, 0.32, 0.33, 5]) == 2 and new.hard([]) == 0, "hard misses"

    saved, rounds = new.balance((100, 124, 130), (120, 150, 157), 3, 2)
    assert abs(saved - 14.7) < 1e-9, "balance"  # 24 for the table - 6 for the copy - 3 for the processor - 0.3
    assert rounds == {"DFlash, 3.27 tokens": round(30 - 7 - 3 - 2.27 * 2 - 0.3, 1), "DFlux, 3.59 tokens": round(30 - 7 - 3 - 2.59 * 2 - 0.3, 1)}
    assert abs(new.balance((180, 210, 220), (1, 1, 1), 3, 2)[0] - 16.7 * 168 / 210) < 1e-9, "a hot laptop"


# ---------------------------------------------------------------- a small made-up model and a pretend engine

@contextlib.contextmanager
def tiny(folder):
    """The sizes of the made-up model instead of the real ones."""
    with mock.patch.multiple(new, DIM=WIDTH, FIRST=64, ALL=128, FORM=(1024, 128), NARROW=(512, 64)), \
            mock.patch.multiple(old, DIM=WIDTH, MODEL=folder / "model.gguf"), mock.patch.object(old.Table, "step", 1500):
        yield World(folder)


class World:
    """The rows of the table and the final states vary in 120 common directions. The first ten rows also have a part in a direction of
    their own, in which no usual state varies. So the small copy leaves it out, and a state with such a part prefers a token that the
    copy cannot rank. The table is zero in the first three columns, so the first three numbers of a state change no score."""

    def __init__(self, folder):
        rng = np.random.default_rng(3)
        self.axes = np.pad(np.linalg.qr(rng.normal(size=(WIDTH - 3, WIDTH - 3)))[0], ((0, 0), (3, 0)))
        rows = rng.normal(size=(TOKENS, INNER)) * STRENGTH @ self.axes[:INNER] + 2 * self.axes[5]  # like the real one, with a mean row
        rows[:len(PLANTED)] += 3 * self.axes[INNER:INNER + len(PLANTED)]
        packed = new.pack(rows, 14)
        new.write_gguf(folder / "model.gguf", {}, [("output.weight", WIDTH, TOKENS, 14, packed)])
        self.data = old.q6_k(packed)
        usual = self.states(rng.normal(size=(4000, INNER)))
        np.save(old.OUT / "states-square-all.npy", (usual.T @ usual / len(usual))[np.triu_indices(WIDTH)])
        times = {"1 | no scores": 150, "1 | word table": 178, "1 | word table and 1024 columns": 184,
                 "8 | no scores": 160, "8 | word table": 190, "8 | word table and 1024 columns": 197}
        (old.OUT / "prices.json").write_text(json.dumps({"median_ms": times}), encoding="utf-8")

    def states(self, numbers):
        return (numbers * STRENGTH @ self.axes[:INNER]).astype(np.float32)

    def plant(self, turn, copy):
        """For each planted token a state that prefers it by exactly so much, while the small copy ranks it as wanted."""
        usual = self.states(np.random.default_rng(4).normal(size=(3000, INNER)))
        short, out = usual @ turn.T, []
        first, every = short[:, :64] @ copy[:, :64].T, short @ copy.T
        for token, (where, margin) in enumerate(PLANTED):
            by_first, by_all = ((x > x[:, [token]]).sum(1) for x in (first, every))
            fits = {"far": by_first >= 2000, "middle": (by_first < 900) & (by_all >= 200),
                    "narrow": (by_first < 400) & (by_all >= 75) & (by_all < 110), "near": (by_first < 400) & (by_all < 40)}[where]
            state, own = usual[np.flatnonzero(fits)[0]].copy(), self.axes[INNER + token]
            for _ in range(20):
                scores = self.data @ state
                lead = scores[token] - np.delete(scores, token).max()
                state += ((margin - lead) / (self.data[token] @ own) * own).astype(np.float32)
            out.append(state)
        return np.array(out)


def checksum(tokens):
    return zlib.crc32(np.array(tokens, np.int32).tobytes())


class Pretend:
    """Stands in for the engine and computes with the made-up model. A final state follows from all tokens up to it. Its first three
    numbers are the token, its place and a checksum of all tokens so far, each divided by 65,536."""

    def __init__(self, world, planted=()):
        self.world, self.planted = world, list(planted)
        self.lib, self.log, self.context, self.model = self, [b"made-up buffer size = 1 MiB\n"], None, None
        self.chats, self.said, self.now, self.counted, self.files = {}, {}, 0.0, 0, ()
        self.states, self.rows = np.zeros((512, WIDTH), np.float32), None  # every pass writes into the same memory, like the engine

    def clock(self):
        return self.now

    # what class Engine offers
    def tokenize(self, text, special=False):
        return [zlib.crc32(x.encode()) % 50000 for x in re.findall(r"<\|\w+\|>|</?think>|\n+|\w+|[^\w\n]", text)]

    def feed(self, chats, tokens, scored):
        n = len(tokens)
        assert len(chats) == n == len(scored) <= 512 and sum(scored) <= 42, "more than the context allows"
        self.now += 0.3 + 0.0085 * n
        numbers, notes, self.sums = np.empty((n, INNER)), np.empty((n, 3)), []
        for i, (chat, token) in enumerate(zip(chats, tokens)):
            history = self.chats.setdefault(chat, [])
            history.append(token)
            self.sums.append(checksum(history))
            numbers[i], notes[i] = np.random.default_rng(self.sums[i]).normal(size=INNER), (token, len(history) - 1, self.sums[i] % 65536)
        self.states[:n] = self.world.states(numbers)
        for i in np.flatnonzero(notes[:, 1] >= old.SKIP):
            self.counted += 1
            if self.planted and self.counted % 1000 == 500:
                self.states[i] = self.planted.pop(0)
        self.states[:n, :3] = notes / 65536
        if any(scored):
            self.rows = self.states[:n] @ self.world.data.T
            for a, b in self.files:
                self.rows += self.states[:n] @ a.T @ b.T
        return self.states[:n]

    def decode(self, tokens, scored):
        self.feed([0] * len(tokens), tokens, scored)

    def scores(self, i):
        return self.rows[i]

    def best(self, i):
        token = int(self.rows[i].argmax())
        self.said[self.sums[i]] = token
        return token, token % 211 == 0

    def forget(self):
        self.chats.clear()

    def twin(self, chat, other):
        self.chats[other] = list(self.chats[chat])

    def drop(self, chat):
        self.chats.pop(chat, None)

    def many(self, sizes):
        self.forget()
        self.counted = 0
        return sizes[0]

    def adapters(self, *files):
        self.files = files

    def passes(self, n, scored):
        return [(100.0, 130.0, 135.0)[scored + len(self.files)]] * 6

    def close(self):
        self.log.append(b"closed\n")

    # what the engine's library offers
    def llama_adapter_lora_init(self, model, path):
        file = old.Gguf(path.decode())
        a, b = (np.frombuffer(file.bytes_of(f"output.weight.lora_{x}"), kind) for x, kind in (("a", "<f2"), ("b", np.uint8)))
        return a.reshape(-1, WIDTH).astype(np.float32), new.unpack(b.reshape(TOKENS, -1))

    def llama_get_embeddings_nextn(self, context):
        return self.states.ctypes.data_as(C.POINTER(C.c_float))

    def llama_synchronize(self, context):
        pass

    def llama_set_embeddings_nextn(self, context, on, only_scored):
        assert on and not only_scored


def check_reading(folder):
    with tiny(folder) as world:
        prompts, more = new.chosen()
        assert len(prompts) == 20 and {kind for kind, *_ in prompts} == set(old.OWN) and {kind for kind, *_ in more} == set(new.MORE), "texts"
        for chats in (40, 8):
            engine, notes = Pretend(world), new.Notes(folder)
            done, speed = new.collect(engine, notes, prompts, more, chats, 215, engine.clock)
            about = notes.about[:notes.at]
            found = np.column_stack([about, np.rint(notes.states[:notes.at, :3] * 65536).astype(np.int64)]).tolist()
            wanted, answers = [], 0
            for number, (text, (kind, source, words)) in enumerate(zip(done, prompts + more)):
                assert (text["kind"], text["source"]) == (kind, source), "order of the texts"
                forms = [engine.tokenize(form.format(bench.tagged(words, 900000 + source)), True) for form in new.FORMS]
                assert forms[0] != forms[1] and text["prompt_tokens"] in ([len(x) for x in forms], [min(len(forms[0]), text["prompt_tokens"][0])])
                both = old.common(*forms) if number < 20 else text["prompt_tokens"][0]
                history = [(forms[0], place, 0) for place in range(both)]
                for f, form in enumerate(forms[:len(text["answer_tokens"])]):
                    whole = list(form)
                    for _ in range(text["answer_tokens"][f]):
                        whole.append(engine.said[checksum(whole)])
                    ends = [token % 211 == 0 for token in whole[len(form):]]
                    assert not any(ends[:-1]) and (ends[-1] or len(ends) == new.ANSWER or engine.now > 200), "an answer that ends too late or too early"
                    history += [(whole, place, 0 if place < len(form) - 1 else f + 1) for place in range(both, len(whole) - 1)]
                    answers += text["answer_tokens"][f]
                wanted += [[number, place, part, tokens[place + 1] if part else -1, tokens[place], place, checksum(tokens[:place + 1]) % 65536]
                           for tokens, place, part in history if place >= old.SKIP]
            assert sorted(found) == sorted(wanted), "every position once, with its text, place, part and next token, after the right tokens"
            assert engine.now < 225 and len(done) >= 20 and (chats == 8 or notes.at >= new.WANTED), "enough positions in time"
            assert speed["tokens"] > 5000 and 0 < speed["seconds"] < engine.now, "reading speed"
            print(f"  {chats} chats: {notes.at} positions, {answers} of them in answers, from {len(done)} texts in {engine.now:.0f} made-up seconds")
            del notes


# ---------------------------------------------------------------- all steps

def plainly(world, turn, copy, states):
    """The right answer, by sorting all tokens. The lost ones of both forms as {position: how much better}, and the places of the best token."""
    lost, places = ({}, {}), []
    for a in range(0, len(states), 500):
        scores, short = states[a:a + 500] @ world.data.T, states[a:a + 500] @ turn.T
        first, every = short[:, :64] @ copy[:, :64].T, short @ copy.T
        token, order = scores.argmax(1), np.argsort(-first, axis=1)
        places += [np.stack([(x > np.take_along_axis(x, token[:, None], 1)).sum(1) for x in (first, every)], 1)]
        for i, best in enumerate(token):
            for (keep, last), gone in zip((new.FORM, new.NARROW), lost):
                kept = order[i, :keep]
                kept = kept[np.argsort(-every[i, kept])[:last]]
                if best not in kept:
                    gone[a + i] = float(scores[i, best] - scores[i, kept].max())
    return lost, np.concatenate(places)


def check_whole(folder):
    work, result = folder / "whole", old.OUT / "e046.json"
    with tiny(folder) as world, mock.patch.object(time, "sleep"):  # the pauses only matter for real times
        assert "step fit has not finished" in refused(new.run_step, "engine", work), "steps in order"
        def spoil(paths):
            """What a step leaves behind if it is ended while it writes."""
            for path in paths:
                path.write_bytes(b"half")
        with silent():
            new.run_step("fit", work)
        fitted = set(work.iterdir())
        spoil(path for path in fitted if path.suffix != ".done")
        with silent():
            new.run_step("fit", work)
        side = new.Side(work / "word-table.gguf")
        turn, copy = np.concatenate(side.turn).astype(np.float32), np.concatenate([new.unpack(x) for x in side.copy], 1)
        usual = world.states(np.random.default_rng(5).normal(size=(200, INNER)))
        truth = usual @ (world.data - world.data.mean(0)).T
        assert (usual @ turn.T @ copy.T - truth).std() < 0.05 * truth.std(), "all columns together come close to the exact scores"
        planted = world.plant(turn, copy)
        expected, _ = plainly(world, turn, copy, planted)
        for form, gone in enumerate(expected):
            want = {i: margin for i, (where, margin) in enumerate(PLANTED) if LOST[where][form]}
            assert gone.keys() == want.keys() and all(abs(gone[i] - want[i]) < 1e-3 for i in want), "the planted tokens are as wanted"

        prompts, more = new.chosen()
        for case, states, load in (("with planted tokens", planted, 1.0), ("without them, on a busy laptop", (), 9.0)):
            engine = Pretend(world, states)
            spoil(path for path in work.iterdir() if path not in fitted)
            with silent(), mock.patch.object(new, "Engine", lambda: engine), mock.patch.object(old, "processor_load", lambda: load):
                new.run_step("engine", work)
            assert engine.log[-1] == b"closed\n" and not Path(bench.LOCK).exists() and not engine.planted, "end of the engine"
            assert "step count has not finished" in refused(new.run_step, "judge", work), "steps in order"
            with silent():
                new.run_step("count", work)
            with silent() as text:
                new.run_step("judge", work)
            got, about = json.loads(result.read_text("utf-8")), np.load(work / "about.npy")
            n, seen = len(about), np.array(np.load(work / "states.npy", mmap_mode="r")[:len(about)])
            lost, places = plainly(world, turn, copy, seen)
            for i, state in enumerate(states):
                row, = np.flatnonzero((seen[:, 3:] == state[3:]).all(1))
                assert [row in gone for gone in lost] == list(LOST[PLANTED[i][0]]), "every planted token was read once"
            misses, hard = len(lost[0]), sum(x > 0.32 for x in lost[0].values())
            assert (misses, hard) == ((6, 3) if len(states) else (0, 0)), f"{misses} misses, {hard} hard ones"

            texts, count = got["engine"]["texts"], np.load(work / "places.npz")
            for name, gone in zip(("1024, 128", "512, 64"), lost):
                want = [(texts[about[i, 0]]["kind"], texts[about[i, 0]]["source"], about[i, 2], x) for i, x in sorted(gone.items())]
                have = [(x["kind"], x["source"], x["part"], x["better_by"]) for x in got["lost"][name]]
                assert len(want) == len(have) and all(a[:3] == b[:3] and abs(a[3] - b[3]) < 2e-3 for a, b in zip(want, have)), "the lost tokens"
            assert all(np.abs(places[:, i] - count[name]).max() <= 5 for i, name in enumerate(("by_first", "by_all"))), "places"
            for line in got["groups"]:
                mine = {"all": about[:, 0] >= 0, "prompts and other texts": about[:, 2] == 0, "answers, thinking off": about[:, 2] == 1,
                        "answers, thinking on": about[:, 2] == 2}.get(line["group"], np.array([texts[i]["kind"] == line["group"] for i in about[:, 0]]))
                gone = [x for i, x in lost[0].items() if mine[i]]
                assert (line["positions"], line["misses"], line["hard"]) == (mine.sum(), len(gone), sum(x > 0.32 for x in gone)), "groups"
            assert len(got["groups"]) == 4 + len(old.OWN) + len(new.MORE), "all groups"

            first, further = got["processor_ms"]["first"], got["processor_ms"]["further"]
            assert (len(first), len(further)) == (40, 120) and min(first + further) > 0, "times of the processor"
            assert got["processor_ms"]["median"] == [np.median(first), np.median(further)] and len(got["processor_ms"]["median_of_its_graphs"]) == 3
            table, copied, full, source = (30, 5, 130, "E046") if load < 5 else (28, 6, 178, "E033")
            saved = (table - copied - np.median(first) - 0.3) * min(1, 168 / full)
            assert got["saved_ms"]["times_from"] == source and abs(got["saved_ms"]["per_plain_token"] - saved) < 1e-6, "saved time"
            assert [met for *_, met in got["limits"]] == [n >= 13000, hard == 0, misses <= 0.0005 * n, saved >= 13], "limits"
            assert all(met for *_, met in got["conditions"]) and [x for _, x, _ in got["conditions"]][:2] == ["100.00%", "100.00%"], "conditions"
            assert got["verdict"] == ("FAILED" if len(states) else "PASSED") and f"\n{got['verdict']}. With {n} positions, {misses} " in text.getvalue()
            assert not any(piece.strip() in result.read_text("utf-8") for *_, words in prompts + more for piece in words.split("\n") if len(piece) > 30)
            assert "already has its result" in refused(new.run_step, "judge", work) and "already has" in refused(new.one_break, work), "one result only"
            print(f"  {case}: {n} positions, {misses} misses, {hard} hard ones, {got['verdict']}, saves {saved:.1f} made-up ms")
            result.unlink()

        with silent(), mock.patch.object(old, "processor_load", lambda: 9.0):
            new.run_step("judge", work)
        assert json.loads(result.read_text("utf-8"))["verdict"] == "NOT VALID", "times beside another program do not count"
        with silent():
            new.run_step("judge", work)
        assert json.loads(result.read_text("utf-8"))["verdict"] == "PASSED", "after that, the step can be repeated"
        result.unlink()

        def broken(work):
            raise ValueError("on purpose")
        marks = ["fit.done", "engine.done", "count.done"]
        assert sorted(p.name for p in work.glob("*.done")) == sorted(marks), "marks"
        with mock.patch.object(new, "count", broken):
            refused(new.run_step, "count", work, kind=ValueError)
        assert sorted(p.name for p in work.glob("*.done")) == ["engine.done", "fit.done"], "a step that breaks off gets no mark"
        with mock.patch.object(new, "fit", lambda work: None):
            new.run_step("fit", work)
        assert [p.name for p in work.glob("*.done")] == ["fit.done"], "a new small copy makes everything after it out of date"


# ---------------------------------------------------------------- lock, start and end

def check_start(folder):
    lock, work = Path(bench.LOCK), folder / "start"
    others = "another test, started now, pid 4. In use as long as this process exists.\n"  # process 4 is Windows itself

    def use(job=lambda engine, begin: {"lock": lock.read_text("utf-8")}, seconds=60, **given):
        with silent():
            return old.use_engine(work, job, seconds, kind=lambda: mock.MagicMock(log=[]), **given)

    def fails(engine, begin):
        raise ValueError("on purpose")
    mine = f"pid {os.getpid()}."
    assert mine in use()["lock"] and not lock.exists(), "the engine runs under the lock, and frees it"
    lock.write_text(others.replace("pid 4.", "pid 3."), "utf-8")  # no process has an odd number
    assert mine in use()["lock"] and not lock.exists(), "a lock that is left over"
    assert "Free RAM: 20000" in refused(use, free_mib=20001) and not lock.exists(), "too little RAM"
    with mock.patch.object(bench, "other_engines", lambda: "llama-server.exe (pid 8)"):
        assert "llama-server" in refused(use) and "llama-server" in refused(new.one_break, work) and not lock.exists(), "another engine"
    refused(use, fails, kind=ValueError)
    assert not lock.exists(), "the lock is free after an error"
    assert "does not hold" in refused(use, holder=4), "a holder without a lock"
    lock.write_text(others, "utf-8")
    assert "an engine is in use: another test" in refused(use, kind=bench.RunError), "somebody else's lock"
    assert use(holder=4)["lock"] == others == lock.read_text("utf-8"), "under the lock of the process that started this one"
    assert "does not hold" in refused(use, holder=os.getpid()) and lock.read_text("utf-8") == others, "a wrong holder"
    assert "an engine is in use" in refused(new.one_break, work, kind=bench.RunError) and lock.read_text("utf-8") == others, "break under another lock"
    assert "nothing to stop" in new.stop() and lock.read_text("utf-8") == others, "stop leaves others alone"
    lock.unlink()
    with mock.patch.object(os, "_exit") as end:
        use(lambda engine, begin: time.sleep(0.5) or {}, 0.1)
        end.assert_called_once_with(3)

    def attempt(minutes=25, slow=None, broken=None):
        """A break with made-up steps. Returns which ones began, why it ended, and what was printed."""
        def program(step, work):
            act = "time.sleep(20)" if step == slow else "sys.exit(3)" if step == broken else ""
            return [sys.executable, "-I", "-S", "-u", "-c", "import os, pathlib, sys, time\n"
                    f"print('process', os.getpid(), 'begin', {step!r}, pathlib.Path({str(lock)!r}).read_text())\n{act}\npathlib.Path({str(work / f'{step}.done')!r}).touch()"]
        text, reason, begin = io.StringIO(), None, time.monotonic()
        with mock.patch.object(new, "program", program), contextlib.redirect_stdout(text):
            try:
                new.one_break(work, minutes)
            except SystemExit as e:
                reason = str(e)
        assert not lock.exists() and time.monotonic() - begin < 15, "a break ends in time and frees the lock"
        assert not {int(x) for x in re.findall(r"process (\d+) begin", text.getvalue())} & set(winsys.processes()), "no step goes on after it"
        return re.findall(r"begin (\w+)", text.getvalue()), reason, text.getvalue()

    def marks():
        return "".join(step[0] for step in new.STEPS[:3] if (work / f"{step}.done").exists())

    def again(*steps):
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir()
        for step in steps:
            (work / f"{step}.done").touch()

    def later(first, then, calls=3):
        """Gives one value for some calls, and another one from there on."""
        left = [first] * calls
        return lambda: left.pop() if left else then

    again()
    began, reason, text = attempt(1000)
    assert began == list(new.STEPS) and reason is None and marks() == "fec", "all steps in order"
    assert len(set(re.findall(r"begin \w+ (.*)", text))) == 1 and f"word_table_test2.py break, 25 minutes at most, started" in text and mine in text, \
        "one lock for all steps"

    again()
    answers = []
    timer = threading.Timer(1.5, lambda: answers.append(new.stop()))
    timer.start()
    began, reason, _ = attempt(slow="engine")
    timer.join()
    assert began == ["fit", "engine"] and "in the step engine: the file" in reason and marks() == "f", "the request to stop"
    assert answers == ["stopped, the engine lock is free"] and not (old.OUT / new.REQUEST).exists(), "stop waits for the end"
    assert attempt()[:2] == (["engine", "count", "judge"], None) and marks() == "fec", "the same command goes on after the finished step"

    again("fit")
    began, reason, _ = attempt(minutes=0.2, slow="engine")  # ends 10 seconds earlier, so after 2 seconds
    assert began == ["engine"] and "its 0.2 minutes are over" in reason and marks() == "f", "the time limit"
    began, reason, _ = attempt(broken="count")
    assert began == ["engine", "count"] and "in the step count: it failed with exit code 3" in reason and marks() == "fe", "a step that fails"

    again()
    for name, good, bad, why in (("laptop", {"lid": "open"}, {"lid": "closed"}, "the lid is closed"), ("on_ac", True, False, "the charger is not connected")):
        with mock.patch.object(winsys, name, lambda: bad):
            assert attempt()[:2] == ([], f"Not started: {why}"), why
        with mock.patch.object(winsys, name, later(good, bad)):
            began, reason, _ = attempt(slow="fit")
            assert began == ["fit"] and f"in the step fit: {why}" in reason and marks() == "", why
    for free, done, want in ((11999, "", []), (11999, "fe", ["count", "judge"]), (7999, "fe", []), (12000, "", list(new.STEPS))):
        again(*[step for step in new.STEPS if step[0] in done])
        with mock.patch.object(winsys, "memory", lambda: {"available_mib": free}):
            began, reason, _ = attempt()
            assert began == want and (reason is None) == bool(want), f"{free} MiB free"
    again()
    with mock.patch.object(new, "hindrance", mock.Mock(side_effect=[None, None, KeyboardInterrupt])):
        assert "in the step fit: Ctrl+C" in attempt(slow="fit")[1], "Ctrl+C"
    (old.OUT / new.REQUEST).touch()
    assert attempt()[:2] == ([], f"Not started: the file results\\word-table\\{new.REQUEST} asks for it"), "a request that was there before"
    (old.OUT / new.REQUEST).unlink()
    assert "nothing to stop" in new.stop() and not (old.OUT / new.REQUEST).exists(), "nothing to stop"

    again("fit", "engine", "count")  # and once with the real program, which fails at once, because the files are missing
    text = io.StringIO()
    with contextlib.redirect_stdout(text), contextlib.suppress(SystemExit):
        new.one_break(work)
    assert "judge" in text.getvalue() and ("engine.json" in text.getvalue() or "already has its result" in text.getvalue()) and not lock.exists(), \
        "the real program starts"


PARTS = {"steps": check_steps, "rules": check_rules, "reading": check_reading, "whole": check_whole, "start": check_start}


def run(work, names=tuple(PARTS)):
    folder = work.resolve() / "check"
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "results").mkdir(parents=True)
    with mock.patch.multiple(bench, LOCK=str(folder / "lock.txt"), other_engines=lambda: ""), \
            mock.patch.multiple(winsys, laptop=lambda: LAPTOP, on_ac=lambda: True, memory=lambda: {"available_mib": 20000}), \
            mock.patch.multiple(old, OUT=folder / "results", processor_load=lambda: 1.0):
        for name in names:
            begin = time.monotonic()
            PARTS[name](folder)
            print(f"{name}: ok, {time.monotonic() - begin:.0f} s", flush=True)
    shutil.rmtree(folder, ignore_errors=True)
    print(f"all checks passed, at most {old.peak_ram()} MiB of RAM")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--work", type=Path, required=True, help="folder for temporary files. They go into its folder check")
    p.add_argument("--only", choices=PARTS)
    a = p.parse_args()
    run(a.work, (a.only,) if a.only else tuple(PARTS))


if __name__ == "__main__":
    main()
