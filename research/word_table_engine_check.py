r"""Tests the step "full" of word_table_engine.py with a pretend engine. No engine, no graphics unit.

    python -I -B research\word_table_engine_check.py --work DIR

plan    reads the real texts. Every position noted in E046 has to come up again, after exactly the same tokens as there
ends    a request to stop or the time limit ends it, and what was counted so far does not replace a whole result
names   five planted differences, with real final states and the real side file, have to get the right names

About a minute at the lowest priority, 1.5 GB of RAM. It writes only into DIR. It needs the Python package tokenizers, the tokenizer in
models\openvino\, and three files of E046 in results\word-table\ that are not in the repository (e046-*.np*).
"""
import argparse
import contextlib
import io
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import word_table_engine as e  # noqa: E402

import numpy as np  # noqa: E402
from tokenizers import Tokenizer  # noqa: E402

old, new, NOTES = e.old, e.new, e.old.OUT
TOKENS = Tokenizer.from_file(str(e.ROOT / "models" / "openvino" / "Qwen3.5-9B-int4-ov" / "tokenizer.json"))
ABOUT, BEST = np.load(NOTES / "e046-about.npy"), np.load(NOTES / "e046-places.npz")["best"]
STATES = np.load(NOTES / "e046-states.npy", mmap_mode="r")
PLANTED = {9: ("near-tie", 0.05), 50: ("hard miss", 1.0), 90: ("miss", 0.1), 130: ("FAULT", None), 170: ("FAULT", 2.0)}  # position in the
# first text of E046 -> its right name, and by how much the full table prefers another token. 130: the engine loses a token that the
# calculation finds. 170: the engine has scored the best token, but takes another one


def tokenize(text):
    return TOKENS.encode(text, add_special_tokens=False).ids


class Pretend:
    """Knows what each chat has read so far. Where E046 has noted this text, it gives that final state and that best token."""
    known, planted, passes, stop_at = {}, {}, 0, None

    def __init__(self, model, side, outputs=64, chats=2, room=2048):
        self.outputs, self.room, self.chats = outputs, room, {}

    def tokenize(self, text, special=False):
        return tokenize(text)

    def forget(self):
        self.chats = {name: {0: []} for name in ("full", "small")}

    def twin(self, chat, other):
        for chats in self.chats.values():
            chats[other] = list(chats[chat])

    def drop(self, chat):
        for chats in self.chats.values():
            del chats[chat]

    def feed(self, name, tokens, chats=None, wanted=None):
        Pretend.passes += 1
        if Pretend.passes == Pretend.stop_at:
            e.REQUEST.touch()
        chat = (chats or [0])[0]
        read, self.rows = self.chats[name][chat], []
        for token in tokens:
            read.append(token)
            self.rows.append(Pretend.known.get(hash(tuple(read)), -1))
        assert sum(wanted or [1] * len(tokens)) <= self.outputs and len(tokens) <= 512, "too many tokens for one pass"
        assert len(read) + (len(self.chats[name][0]) if chat else 0) <= self.room, "the chats do not fit"
        return np.stack([STATES[row] if row >= 0 else np.zeros(old.DIM, np.float32) for row in self.rows])

    def scores(self, name, i):
        row = self.rows[i]
        if row in Pretend.planted:
            return Pretend.planted[row][name == "small"].copy()
        out = np.zeros(old.VOCAB, np.float32)
        out[BEST[row] if row >= 0 else 7] = 1
        return out

    def close(self):
        pass


def histories():
    """All chats of E046, put together from its notes in another way than in the script: what was read up to a position -> its row."""
    prompts, more = new.chosen()
    for number, (_, source, text) in enumerate((prompts + more)[:ABOUT[-1, 0] + 1]):
        rows = np.flatnonzero(ABOUT[:, 0] == number)
        for part in (1, 2):
            mine = {int(ABOUT[r, 1]): int(r) for r in rows if ABOUT[r, 2] == part}
            chat = tokenize(new.FORMS[part - 1].format(e.bench.tagged(text, 900000 + source))) + [int(ABOUT[r, 3]) for r in mine.values()]
            for r in rows:
                place = int(ABOUT[r, 1])
                if ABOUT[r, 2] == part or ABOUT[r, 2] == 0 and (part == 1 or place < min(mine, default=0)):
                    Pretend.known[hash(tuple(chat[:place + 1]))] = int(r)


def run(work, minutes=60, name="engine.json"):
    """Runs the step without its messages, and returns what it has written."""
    with contextlib.redirect_stdout(io.StringIO()):
        e.full(minutes, load=Pretend)
    return json.loads((work / name).read_text("utf-8"))


def plan(work):
    class Agrees(e.Judge):  # the made-up scores do not fit the calculation, so it is left out here
        def explain(self, side):
            for row in self.rows:
                row["same"], row["why"] = 1.0, "same"
    real, e.Judge = e.Judge, Agrees
    try:
        whole = run(work)
        groups = {}
        for text in whole["texts"]:
            groups[text["group"]] = groups.get(text["group"], 0) + text["positions"]
        assert whole["verdict"] == "PASSED" and whole["same_as_calculated_in_E046"] == [len(ABOUT)] * 2, whole["same_as_calculated_in_E046"]
        assert groups["texts of E046"] == len(ABOUT) and whole["positions"] == sum(groups.values()) >= e.WANTED, groups
        wrote = ABOUT[:, 3] >= 0
        assert whole["without_the_switch_as_the_official_engine_wrote_in_E046"] == [int((ABOUT[wrote, 3] == BEST[wrote]).sum()), int(wrote.sum())]
        print(f"plan: every position of E046 found again, after the same tokens. Positions: {groups}")

        before = (work / "engine.json").read_bytes()
        Pretend.stop_at = Pretend.passes + 20
        part = run(work, name="engine-part.json")
        e.REQUEST.unlink()
        assert part["verdict"] == "NOT COMPLETE" and part["ended_early"] == "somebody asked for it" and part["positions"] > 0, part
        part = run(work, 0.02, "engine-part.json")
        assert part["verdict"] == "NOT COMPLETE" and part["ended_early"].endswith("minutes were over"), part
        assert (work / "engine.json").read_bytes() == before, "a part has replaced the whole result"
        print("ends: a request to stop and the time limit end it, and the whole result stays")
    finally:
        e.Judge = real


def names(work):
    side, file = new.Side(e.SIDE), old.Gguf(old.MODEL)
    table = np.frombuffer(file.bytes_of("output.weight"), np.uint8).reshape(old.VOCAB, -1)
    for (i, (name, by)), rough in zip(PLANTED.items(), side.rough(np.array(STATES[list(PLANTED)]))):
        more = new.best(rough, e.MORE)
        keep = more[new.best(rough[more] + side.further(np.array(STATES[i]), more), e.EXACT)]
        full, small = np.full(old.VOCAB, -50, np.float32), np.full(old.VOCAB, -1000, np.float32)
        full[keep] = small[keep] = old.q6_k(table[keep]) @ np.array(STATES[i])
        best, second = keep[np.argsort(-full[keep])[:2]]
        outside = np.setdiff1d(np.arange(e.EXACT + 1), keep)[0]  # a token that the small copy does not have among its 512
        if name.endswith("miss"):
            full[outside] = full[best] + by
        elif by is None:
            small[best], small[outside] = -1000, -40
        else:
            small[second], full[second] = small[best] + 0.001, full[best] - by
        Pretend.planted[i] = full, small
    e.WANTED, e.SAMPLE, e.CONTROL = int((ABOUT[:, 0] == 0).sum()), 10**9, 64
    result = run(work)
    found = {d["place"] - old.SKIP: (d["why"], d["better_by"]) for d in result["where"]}
    assert result["verdict"] == "FAILED" and found.keys() == PLANTED.keys(), found
    assert all(found[i][0] == name and by in (None, found[i][1]) for i, (name, by) in PLANTED.items()), found
    print(f"names: all five planted differences got the right name: {found}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, required=True, metavar="DIR")
    work = parser.parse_args().work.resolve()
    e.quietly()
    work.mkdir(parents=True, exist_ok=True)
    for name in ("e046-about.npy", "e046-places.npz"):
        shutil.copyfile(NOTES / name, work / name)
    old.OUT, e.REQUEST = work, work / "STOP"
    histories()
    plan(work)
    names(work)
    print("PASSED")


if __name__ == "__main__":
    main()
