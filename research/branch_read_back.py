r"""Reads the texts of a run of branch_rounds.py back (E145 in experiments\LEDGER.md): is every token the 9B's first choice in its own context, or a
near-tie? The rules, the limits and the reading itself are those of read_back.py, unchanged, as for the long texts of E047.

    python -I -B research\branch_read_back.py check           tests this script with made-up data. Seconds, no engine
    python -I -B research\branch_read_back.py count FOLDER    reads the texts of a run in results\branches\, first those with branches, then those of
                                                              the chain. About 5 minutes (calculated), at most 20. Nothing is timed, so the laptop
                                                              may be busy. It holds the engine lock and needs 9 GB of free RAM
    python -I -B research\branch_read_back.py stop            ends a count within seconds. The same command then begins again with the way that is
                                                              missing

The plain 9B in the official engine reads each text, without a helper and without any change of ours. A token is clearly wrong if the 9B rates another
one more than 0.32 higher. PASSED: per 10,000 tokens, at most 1.5 times as many clearly wrong ones as in the texts of server-default, plus 1. The
default's texts are those of E047, which were counted before: none of 8,750 tokens. So the limit is 1 per 10,000. A run has only about 5,000 tokens
per way, so no clearly wrong token means PASSED, 1 or 2 mean OPEN, and from 3 on it is FAILED (calculated with read_back.verdict).

The chain is read as well, because both ways use the same engine: a fault in both of them does not come from the branches. If a way wrote a second text
that differs from its first one, as the step blocks may, both are read. The results go to results\read-back\ and are never overwritten. They name single
words only where read_back.py allows it.
"""
import argparse
import contextlib
import json
import signal
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import read_back as rb  # noqa: E402  (before numpy, because it sets the number of numpy's threads)
import read_back_official as official  # noqa: E402

import bench  # noqa: E402
import numpy as np  # noqa: E402

official.NAME = NAME = "branch_read_back.py"  # its stop() looks for this name in the engine lock
PLAIN = "20261225T104136Z_headline_server-default.json"  # E047, in results\read-back\
WAYS, PROMPTS, MINUTES = ("branches", "chain"), 20, 20


def numbers():
    """prompt -> the number with which the harness and branch_rounds.py mark it."""
    import record_rounds
    return {name: number for name, number, _ in record_rounds.finished_counts()[0]}


def load(folder):
    """What a run says about itself, and way -> prompt -> its different texts as tokens."""
    run, found = json.loads((folder / "run.json").read_text("utf-8")), {way: {} for way in WAYS}
    with np.load(folder / "texts.npz") as f:
        for key in f.files:
            prompt, way, *again, kind = key.split(".")
            if kind == "tokens":
                found[way].setdefault(prompt, []).append(f[key].tolist())
    for way, texts in found.items():
        if len(texts) != PROMPTS:
            raise SystemExit(f"{folder.name} is incomplete: {way} has finished {len(texts)} of {PROMPTS} prompts, so there would be no verdict")
    return run, found


def count(folder, use=rb.old.use_engine, table=None, marks=None):
    plain_file = rb.OUT / PLAIN
    plain = json.loads(plain_file.read_text("utf-8"))
    if plain["setup"] != rb.PLAIN or plain["clearly_wrong_above"] != rb.WRONG:
        raise SystemExit(f"{plain_file} is not a count of {rb.PLAIN} by the same rules")
    run, texts = load(folder)
    files = {way: rb.OUT / f"{folder.name}_{way}.json" for way in WAYS}
    todo = [way for way in WAYS if not files[way].exists()]

    def job(engine, begin):
        words, prompts = table or rb.old.Table(rb.old.MODEL), {}
        for name, number in (marks or numbers()).items():
            if name in run["prompt_tokens"]:
                prompts[name] = number, engine.tokenize(rb.old.question(name, number), True)
                if len(prompts[name][1]) != run["prompt_tokens"][name]:
                    raise SystemExit(f"{name}: this is not the prompt of the run")
        for way in todo:
            print(way, flush=True)
            items = [rb.Text({"prompt": name, "number": prompts[name][0]}, prompts[name][1] + answer, len(prompts[name][1]))
                     for name, answers in texts[way].items() for answer in answers]
            figures = rb.tally(rb.judge(engine, words, items, begin), [], words.file.meta["tokenizer.ggml.tokens"])
            rb.save(files[way], setup=f"{way} of {folder.name}", limit_from=PLAIN, engine_of_the_texts=run["engine"], **rb.verdict(figures, plain, False),
                    **figures)
        return {}

    if todo:
        sizes = [run["prompt_tokens"][name] + len(answer) for way in todo for name, answers in texts[way].items() for answer in answers]
        use(rb.OUT, job, 60 * MINUTES, f"{NAME} count (E145)", lambda: rb.Engine(max(sizes)), 9000)
    rb.report([plain_file, *files.values()])
    results = {way: json.loads(file.read_text("utf-8")) for way, file in files.items()}
    for way, x in results.items():
        for w in x["wrong"]:
            print(f"{way}, {w['prompt']}, token {w['token']}: {w['behind']} behind the 9B's first choice")
    return {way: x["verdict"] for way, x in results.items()}


def check():
    """A made-up run, read by the made-up engine of read_back.py."""
    scratch = rb.old.ROOT / ".agentTempWork"
    scratch.mkdir(exist_ok=True)
    data = np.empty((20000, 256), np.float32)  # as in read_back.py: a first choice, a near-tie, a clearly wrong token and an unrelated one
    data[::4], data[3::4] = np.random.default_rng(1).normal(size=(2, 5000, 256))
    data[1::4], data[2::4] = 0.9995 * data[::4], 0.997 * data[::4]
    table, engine, marks = rb.old.Made(data), rb.Pretend(data), numbers()
    table.file = SimpleNamespace(meta={"tokenizer.ggml.tokens": [f"word {i}" for i in range(len(data))]})
    asked = {name: engine.tokenize(rb.old.question(name, number), True) for name, number in marks.items()}
    assert len(marks) == PROMPTS

    def answer(name, near=(), wrong=()):
        tokens = list(asked[name])
        for place in range(250):
            tokens.append(int(engine.first(tokens)[-1]) + (1 if place in near else 2 if place in wrong else 0))
        return np.array(tokens[len(asked[name]):], np.int32)

    def use(out, job, *rest):
        """Takes the place of use_engine(). No engine, no lock."""
        return job(engine, time.monotonic())

    with tempfile.TemporaryDirectory(dir=scratch) as folder:
        folder = Path(folder)
        rb.OUT = folder / "read-back"
        rb.OUT.mkdir()
        rb.save(rb.OUT / PLAIN, setup=rb.PLAIN, tokens=8750, tokens_not_checked=0, not_first=52, clearly_wrong=0, per_10000=0.0)

        def made(name, faults, near=(), again=False, left_out=()):
            """faults: how many clearly wrong tokens the text with branches of each prompt has."""
            texts = {f"{x}.{way}.tokens": answer(x, near, range(10, 10 + faults.get(x, 0)) if way == "branches" else ())
                     for x in marks for way in WAYS if (x, way) not in left_out}
            if again:
                texts["code.branches.again.tokens"] = answer("code", wrong=(100,))
            (folder / name).mkdir()
            np.savez(folder / name / "texts.npz", **texts, **{k.replace(".tokens", ".text"): np.array("not used") for k in texts})
            (folder / name / "run.json").write_text(json.dumps({"engine": "made up", "prompt_tokens": {k: len(v) for k, v in asked.items()}}), "utf-8")
            return folder / name

        def result(name, way):
            return json.loads((rb.OUT / f"{name}_{way}.json").read_text("utf-8"))

        with contextlib.redirect_stdout(sys.stderr if "-v" in sys.argv else open(folder / "screen.txt", "w", encoding="utf-8")) as screen:
            good = made("good", {}, near=(3, 7))
            assert count(good, use, table) == dict.fromkeys(WAYS, "PASSED"), "near-ties are allowed"
            x = result("good", "branches")
            assert (x["tokens"], x["not_first"], x["clearly_wrong"], x["limit"]) == (5000, 40, 0, 1.0), "counting"
            read = len(engine.saved)
            count(good, None, table)  # everything is saved already, so this must not start an engine
            assert read == len(engine.saved) == 2 * PROMPTS
            for name, faults, verdict in (("two", {"code": 1, "summary-2": 1}, "OPEN"), ("three", {"factual": 3}, "FAILED")):
                assert count(made(name, faults), use, table) == {"branches": verdict, "chain": "PASSED"}, f"{name} clearly wrong tokens"
            assert [("written" in w, w["token"]) for w in result("two", "branches")["wrong"]] == [(True, 11), (False, 11)], "words of articles stay out"
            assert count(made("again", {}, again=True), use, table)["branches"] == "OPEN" and result("again", "branches")["tokens"] == 5250, "a second text"
            screen.close()
        try:
            count(made("incomplete", {}, left_out=[("code", "chain")]), None, table)
        except SystemExit as e:
            print(f"refused, as it should be: {e}")
        else:
            raise AssertionError("an incomplete run was not refused")
    print("counting, limits, second texts and stored results: ok\nAll checks passed.")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    signal.signal(signal.SIGINT, signal.default_int_handler)  # the watch needs it, and some shells switch it off for programs in the background
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("check", "count", "stop"))
    p.add_argument("folder", nargs="?", type=Path, help="count: a folder in results\\branches\\")
    a = p.parse_args()
    if a.step == "check":
        return check()
    if a.step == "stop":
        return print(official.stop())
    if not a.folder:
        p.error("count needs the folder of a run")
    if (rb.OUT / "STOP").exists():
        raise SystemExit(f"{rb.OUT / 'STOP'} is still there from an earlier request. Delete it first")
    watch = official.Watch()
    watch.start()
    try:
        return int(set(count(a.folder.resolve()).values()) != {"PASSED"})
    except KeyboardInterrupt:
        print("Stopped. The same command begins again with the way that is missing")
        return 1
    except bench.RunError as e:  # the engine lock is taken
        raise SystemExit(str(e)) from None
    finally:
        watch.over.set()


if __name__ == "__main__":
    sys.exit(main())
