r"""Reads the texts of the official session back (E113 in experiments\LEDGER.md). The rules, the limits and the reading itself are those of
read_back.py, unchanged. This script adds a stop, a way to go on after it, and the number of texts that are the same.

    python -I -B research\read_back_official.py check --work DIR   tests this script with made-up data. A few seconds, no engine
    python -I -B research\read_back_official.py count              reads all texts. About 20 minutes (calculated), at most 70. It holds the
                                                                   engine lock and needs 9 GB of free RAM
    python -I -B research\read_back_official.py stop               ends a running count within seconds

After a stop or a crash, the same command goes on and loses at most the text that was being read. Until the result of a setup is saved,
its finished texts are in results\read-back\, in a file that ends in .progress.tmp. Results are never overwritten.

Which texts: every answer in the three rounds of the official session, warm-ups included, first those of server-default, then DFlash, then
MTP. The fourth run of server-default, which closed round 3, counts too. The rounds partly hold the same texts, so each different text is
read once, and the result says how many answers there were. The result of server-default is saved before any text of a helper is read.
Nothing here is a speed, so other programs do no harm.
"""
import _thread
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import read_back as rb  # noqa: E402  (before numpy, because it sets the number of numpy's threads)

import bench  # noqa: E402
import numpy as np  # noqa: E402

NAME = "read_back_official.py"
RUNS = (  # session 20261224T142107Z
    "20261224T144724Z_server-default_7ea8", "20261224T174406Z_server-default_f82b", "20261225T060327Z_server-default_5bd4",
    "20261225T073243Z_server-default_a075",
    "20261224T151322Z_server-igpu-dflash_a2ea", "20261224T180727Z_server-igpu-dflash_7c09", "20261225T062831Z_server-igpu-dflash_6139",
    "20261224T152752Z_server-igpu-mtp45k-n3_6581", "20261224T182152Z_server-igpu-mtp45k-n3_5c11",
    "20261225T064637Z_server-igpu-mtp45k-n3_2097")
MINUTES = 70  # then the process ends itself
RULES = hashlib.sha256(Path(rb.__file__).read_bytes()).hexdigest()  # what was read by other rules does not count


# ---------------------------------------------------------------- the count

def load(run_ids):
    """{setup: its runs}, in the given order, then the session and the kind of run."""
    runs = {}
    for run_id in run_ids:
        record = rb.load(run_id)
        runs.setdefault(record["config"]["name"], []).append(record)
    sessions = {(record["session"], record["kind"]) for records in runs.values() for record in records}
    if len(sessions) != 1 or next(iter(runs)) != rb.PLAIN:
        raise SystemExit(f"The runs have to be from one session, and those of {rb.PLAIN} have to come first")
    return runs, *sessions.pop()


def key(text):
    """The same for the same prompt, answer and rules. It shows none of them."""
    return hashlib.sha256(json.dumps([RULES, text.rep["prompt_sha256"], text.tokens[text.start:]]).encode()).hexdigest()


def finished(progress):
    """{key: figures} of the texts that are read already. A line that was cut off does not count."""
    found = {}
    for line in progress.read_text("utf-8").splitlines() if progress.exists() else ():
        with contextlib.suppress(ValueError):
            entry = json.loads(line)
            found[entry["key"]] = entry["figures"]
    return found


def together(parts, left_out):
    """The figures of a setup from those of its texts, in the form of read_back.tally()."""
    tokens, not_first, wrong = (sum(part[name] for part in parts) for name in ("tokens", "not_first", "clearly_wrong"))
    return {"tokens": tokens, "tokens_not_checked": sum(rep["gen_tokens"] for rep in left_out), "not_first": not_first, "clearly_wrong": wrong,
            "per_10000": 1e4 * wrong / max(tokens, 1), "wrong": [x for part in parts for x in part["wrong"]],
            "answers": [x for part in parts for x in part["answers"]]}


def count(run_ids=RUNS, use=rb.old.use_engine, table=None):
    """Reads what is still missing, text by text, and shows all results."""
    runs, session, kind = load(run_ids)
    files = {name: rb.OUT / f"{session}_{kind}_{name}.json" for name in runs}  # the names that read_back.py would use
    todo = [name for name in runs if not files[name].exists()]

    def job(engine, begin):
        words = table or rb.old.Table(rb.old.MODEL)
        for name in todo:
            texts, left_out = rb.texts(engine, runs[name])
            progress = files[name].with_suffix(".progress.tmp")
            done, new = finished(progress), 0
            for n, text in enumerate(texts, 1):
                if key(text) in done:
                    continue
                with contextlib.redirect_stdout(io.StringIO()):  # it would print a line for every text
                    figures = rb.tally(rb.judge(engine, words, [text], begin), [], words.file.meta["tokenizer.ggml.tokens"])
                with open(progress, "a", encoding="utf-8", newline="\n") as f:
                    f.write("\n" + json.dumps({"key": key(text), "figures": figures}))  # the line break comes first, see finished()
                done[key(text)], new = figures, new + 1
                if new % 10 == 0 or n == len(texts):
                    print(f"{time.monotonic() - begin:5.0f} s  {name}: text {n} of {len(texts)}", flush=True)
            result = together([done[key(text)] for text in texts], left_out)
            if name != rb.PLAIN:
                plain = json.loads(files[rb.PLAIN].read_text("utf-8"))
                result = {**rb.verdict(result, plain, runs[name][0]["config"]["thinking"]), **result}
            answers = sum(rep["gen_tokens"] >= 2 for record in runs[name] for rep in record["repetitions"])
            different = len(texts) + len(left_out)
            part = files[name].with_suffix(".tmp")  # so that a stop cannot leave half a result behind
            part.unlink(missing_ok=True)
            rb.save(part, setup=name, runs=[record["run_id"] for record in runs[name]], answers_in_all_runs=answers, different_texts=different,
                    repeats=answers - different, **result)
            os.replace(part, files[name])
            progress.unlink(missing_ok=True)
        return {}

    if todo:
        different = {(rep["prompt_sha256"], rep["output_sha256"]): rep["prompt_tokens"] + rep["gen_tokens"]
                     for name in todo for record in runs[name] for rep in record["repetitions"] if rep["gen_tokens"] >= 2}
        # slow estimates for a hot laptop: reading 100 tokens per second, and 6 s per text for going through the whole word table
        minutes = (60 + sum(different.values()) / 100 + 6 * len(different)) / 60
        print(f"{', '.join(todo)}: about {len(different)} different texts, {minutes:.0f} minutes (calculated)", flush=True)
        use(rb.OUT, job, 60 * MINUTES, f"{NAME} count (E113)", lambda: rb.Engine(max(different.values())), 9000)
    rb.report(files.values())
    print()
    for name, file in files.items():
        x = json.loads(file.read_text("utf-8"))
        print(f"{name}: {x['answers_in_all_runs']} answers in {len(x['runs'])} runs, of these {x['different_texts']} different texts and "
              f"{x['repeats']} repeats")


# ---------------------------------------------------------------- stopping

class Watch(threading.Thread):
    """Ends the count when a file STOP appears: first politely, so that the engine lock is given back, and after 10 s at once. A lock whose
    process has ended counts as given back, too."""

    def __init__(self):
        super().__init__(daemon=True)
        self.over = threading.Event()

    def run(self):
        while not self.over.wait(0.25):
            if (rb.OUT / "STOP").exists():
                _thread.interrupt_main()
                if not self.over.wait(10):
                    os._exit(3)
                return


def stop():
    """Asks a running count to end, and waits until its process is gone. Only then is all of its memory free."""
    request, owner = rb.OUT / "STOP", bench.lock_owner(bench.ROOT / bench.LOCK) or ""
    if NAME not in owner:
        return "nothing to stop: this count is not running"
    process, end = int(re.search(r"\bpid (\d+)", owner)[1]), time.monotonic() + 30
    request.touch()
    try:
        while process in bench.winsys.processes() and time.monotonic() < end:
            time.sleep(0.2)
    finally:
        request.unlink(missing_ok=True)
    return "still running after 30 s" if process in bench.winsys.processes() else "stopped, the engine lock is free"


# ---------------------------------------------------------------- self-test

class Interrupted(rb.Pretend):
    """The stand-in engine of read_back.py. Somebody stops the count once, before it reads the text after so many."""

    def __init__(self, data, after):
        super().__init__(data)
        self.after = after

    def read(self, tokens):
        if len(self.saved) == self.after:
            self.after = None
            raise KeyboardInterrupt
        return super().read(tokens)


def check(work):
    """A made-up session with a stop in the middle. In the end, the figures have to be those that read_back.py gives without a stop."""
    work.mkdir(parents=True, exist_ok=True)
    folder = tempfile.TemporaryDirectory(dir=work)
    rb.RAW, first, second = (Path(folder.name) / name for name in ("raw", "first", "second"))
    for path in (rb.RAW, first, second):
        path.mkdir()
    rb.OUT = first

    data = np.empty((20000, 256), np.float32)  # as in read_back.py: a first choice, a near-tie, a clearly wrong token and an unrelated one
    data[::4], data[3::4] = np.random.default_rng(1).normal(size=(2, 5000, 256))
    data[1::4], data[2::4] = 0.9995 * data[::4], 0.997 * data[::4]
    table, engine = rb.old.Made(data), Interrupted(data, 3)
    table.file = SimpleNamespace(meta={"tokenizer.ggml.tokens": [f"word {i}" for i in range(len(data))]})

    def answer(prompt, number, n=120, near=(), wrong=(), **changes):
        """An answer as the harness saves it: each token is the first choice, except for near-ties and clearly wrong ones at these places."""
        text = rb.FORMS[False].format(bench.tagged(bench.load_prompt(prompt), number))
        tokens = engine.tokenize(text)
        start = len(tokens)
        for place in range(n):
            tokens.append(int(engine.first(tokens)[-1]) + (1 if place in near else 2 if place in wrong else 0))
        ids = tokens[start:]
        return {"prompt": prompt, "phase": "measured", "number": number, "prompt_tokens": start, "gen_tokens": n, "stop_reason": "limit",
                "prompt_sha256": bench.digest(text), "output_sha256": bench.digest(ids), "output_text": "".join(f"t{i};" for i in ids),
                "output_token_ids": " ".join(map(str, ids)), **changes}

    def run(name, *answers):
        run_id = f"{len(list(rb.RAW.iterdir()))}_{name}"
        record = {"run_id": run_id, "session": "made-up", "status": "ok", "final": False, "kind": "standard", "model": {"file": rb.old.MODEL.name},
                  "config": {"name": name, "thinking": False, "temperature": 0}, "repetitions": answers}
        (rb.RAW / f"{run_id}.json").write_text(json.dumps(record), encoding="utf-8")
        return run_id

    same = [answer("code", 1001, wrong={10}), answer("factual", 2001), answer("summary", 3001, near={5}), answer("reasoning", 5001)]
    one, other = answer("creative", 4001, wrong={3}), answer("creative", 4001, near={3})
    good = [answer("code", 1001, wrong={10, 50}), answer("factual", 2001), answer("creative", 4001, near={7})]
    bad = [answer("code", 1001, wrong=range(0, 100, 10)), answer("factual", 2001),
           answer("summary", 3001, 50, output_token_ids=None, output_text="t1;")]  # the last one cannot be checked
    runs = [run(rb.PLAIN, answer("code", 1990, 1), *same, one), run(rb.PLAIN, *same, other), run(rb.PLAIN, *same, one),
            run(rb.PLAIN, *same, other), *(run("good", *good) for _ in range(3)), *(run("bad", *bad) for _ in range(3))]

    def use(out, job, *rest):
        """Takes the place of use_engine(). No engine, no lock."""
        return job(engine, time.monotonic())

    try:
        count(runs, use, table)
    except KeyboardInterrupt:
        pass
    else:
        raise AssertionError("the stop in the middle did not happen")
    progress = first / f"made-up_standard_{rb.PLAIN}.progress.tmp"
    assert len(finished(progress)) == 3 and not list(first.glob("*.json")), "after a stop, the finished texts are kept, and no result is saved"
    with open(progress, "a", encoding="utf-8") as f:
        f.write('\n{"key": "cut o')  # as if the process had ended while it wrote
    count(runs, use, table)
    assert engine.saved == [0] * 6 + [1] * 3 + [2] * 2, "every different text is read once, and server-default is saved before the others begin"
    assert not list(first.glob("*.tmp")), "nothing temporary stays behind"
    count(runs, None, table)  # everything is saved already, so this must not start an engine

    rb.OUT, rb.BLOCK = second, 1  # one text at a time, as here. Several at once would be rounded a little differently
    rb.count(runs, lambda out, job, *rest: job(rb.Pretend(data), time.monotonic()), table)
    results = {}
    for name in (rb.PLAIN, "good", "bad"):
        results[name], want = (json.loads((path / f"made-up_standard_{name}.json").read_text("utf-8")) for path in (first, second))
        assert all(results[name][k] == v for k, v in want.items() if k != "made"), f"{name}: not as in read_back.py"
    numbers = [(x["answers_in_all_runs"], x["different_texts"], x["repeats"]) for x in results.values()]
    assert numbers == [(20, 6, 14), (9, 3, 6), (9, 3, 6)], "repeats"
    assert [results[name]["verdict"] for name in ("good", "bad")] == ["OPEN", "FAILED"], "verdicts"
    try:
        count(runs[4:], None, table)
    except SystemExit as e:
        print(f"refused, as it should be: {e}")
    else:
        raise AssertionError("a count without server-default was not refused")
    print("counting, going on after a stop, and the figures: ok")

    (second / "STOP").touch()
    watch, begin = Watch(), time.monotonic()
    try:
        watch.start()
        while time.monotonic() - begin < 5:
            time.sleep(0.01)
        raise AssertionError("nobody noticed the file STOP")
    except KeyboardInterrupt:
        print(f"a file STOP is noticed after {time.monotonic() - begin:.1f} s: ok")
    finally:
        watch.over.set()
    folder.cleanup()
    print("all checks passed")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    signal.signal(signal.SIGINT, signal.default_int_handler)  # Watch needs it, and some shells switch it off for programs in the background
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=("check", "count", "stop"))
    p.add_argument("--work", type=Path, metavar="DIR", help="check: folder for temporary files")
    a = p.parse_args()
    if a.step == "check":
        return check(a.work) if a.work else p.error("check needs --work")
    if a.step == "stop":
        return print(stop())
    if (rb.OUT / "STOP").exists():
        raise SystemExit(f"{rb.OUT / 'STOP'} is still there from an earlier request. Delete it first")
    watch = Watch()
    watch.start()
    try:
        count()
    except KeyboardInterrupt:
        print("Stopped. The same command goes on with the texts that are missing")
        return 1
    except bench.RunError as e:  # the engine lock is taken
        raise SystemExit(str(e)) from None
    finally:
        watch.over.set()


if __name__ == "__main__":
    sys.exit(main())
