r"""Runs the open checks of ENGINE-CHECKS.md with the real engine, but only with the tiny model. About 18 minutes, never more than 20.

    python -B bench-next\engine_checks.py                all checks, the most urgent first
    python -B bench-next\engine_checks.py ties exam      only these
    python -B bench-next\engine_checks.py --minutes 10   the same with another limit
    python -B bench-next\engine_checks.py stop           from another window: ends a running call within seconds

Nothing here is a result: the tiny model shows that something works, never how fast it is. The laptop needs its charger and an open lid,
but it need not be cool. The call holds the engine lock from the first check to the last, and it writes only to results\smoke\.

A check has PASSED or FAILED, or it is NOT SHOWN: nothing went wrong, but the case it waits for did not come up. After a failure, the
others go on. When the time is over, the run in progress is ended, and what is left is NOT RUN. The table at the end is also saved, as
results\smoke\engine-checks-<time>.txt. Exit code: 0 if no check failed and none is missing, otherwise 1.
"""
import argparse
import contextlib
import datetime as dt
import io
import json
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
import bench  # noqa: E402
import exam  # noqa: E402
import winsys  # noqa: E402

LIMIT_MIN = 20
AT_ONCE = ("--cooldown-limit", "0")
OUTSIDE = "the engine was ended from outside (exit code 4294967295)"  # what the record has to say after Stop-Process


class Fault(Exception):
    """The check found something wrong."""


class Unclear(Exception):
    """Nothing went wrong, but the check did not show what it is for."""


class Ended(KeyboardInterrupt):
    """The time is over, or somebody asked for the end. The harness handles it like Ctrl+C."""


def need(true, otherwise):
    if not true:
        raise Fault(otherwise)


# ---------------------------------------------------------------- calling the harness

def run(*args, works=True):
    """Gives bench.py this command, as a person would, and returns the new records in the order in which they ran."""
    folder = bench.raw_folder(True)
    before = set(folder.glob("*.json"))
    print(f"\n> bench.py {' '.join(args)}", flush=True)
    bench.main(list(args))
    records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(set(folder.glob("*.json")) - before, key=lambda p: p.stat().st_mtime_ns)]
    need(records, "bench.py recorded nothing")
    for r in records if works else ():
        need(r["status"] == "ok", f"{r['run_id']} failed: {r['error']}")
    return records


def compared(records, *names_and_flags):
    """What compare says about these records."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = bench.main(["compare", *names_and_flags, "--smoke", "--session", records[0]["session"]])
    print(out.getvalue(), flush=True)
    need(code == 0, f"compare refused: {' '.join(out.getvalue().split())[:300]}")
    return out.getvalue()


def measured(record):
    return [r for r in record["repetitions"] if r["phase"] == "measured"]


# ---------------------------------------------------------------- the checks. Each returns what it has seen, in one line

def drafting(_):
    """The harness fails a run whose helper makes no guesses. A helper that works must never trigger that."""
    names = ("smoke-server-default", "smoke-server-draft")
    records = run("run", *names, "--set", "short", *AT_ONCE)
    counts = [r["draft_tokens"] or 0 for r in measured(records[1])]
    need(all(counts), f"answers without guesses: {counts.count(0)} of {len(counts)}")
    need("Tokens per drafting round of B" in compared(records, *names), "compare does not show the tokens per round")
    return records, f"guesses in {len(counts)} of {len(counts)} answers, {records[1]['results']['factual']['tokens_per_round']} usable tokens per round"


def headline(_):
    """Writing without pauses, for the set time, until every prompt was answered."""
    names = ("server-default", "server-gpu")
    records = run("headline", *names, "--smoke", *AT_ONCE)
    for r in records:
        h, minutes = r["headline"], r["config"]["headline_minutes"]
        need(h["measured_s"] > 60 * minutes - 1, f"{r['run_id']} measured only {h['measured_s']} s instead of {minutes:g} minutes")
        need(len(r["results"]) == 20 and all(x["gen_tps"] and x["answer_tps"] for x in r["results"].values()), f"{r['run_id']}: prompts without a speed")
        need(h["longest_pause_s"] < 1, f"{r['run_id']} paused for {h['longest_pause_s']} s between two answers")
    need("measured without pauses: A " in compared(records, *names, "--headline"), "compare does not show how long both sides were measured")
    return records, " and ".join(f"{r['headline']['answers']} answers in {r['headline']['measured_s']:.0f} s" for r in records) + \
        f", longest pause {max(r['headline']['longest_pause_s'] for r in records):.2f} s"


def thinking(_):
    """The mark that ends the thoughts has to arrive as normal text. Otherwise nobody can tell them from the answer."""
    names = ("server-default+thinking", "server-gpu+thinking")
    records = run("run", *names, "--set", "five", "--smoke", *AT_ONCE)
    answers = [measured(r) for r in records]
    every, finished = sum(answers, []), [[r for r in side if r["stop_reason"] != "limit"] for side in answers]
    need(all(r["thinking_tokens"] + r["answer_tokens"] == r["gen_tokens"] for r in every), "the tokens of thinking and answer do not add up")
    marked = sum(bench.END_OF_THINKING in r["output_text"] for r in every)
    need(marked or not any(finished), f"no answer holds the mark {bench.END_OF_THINKING}, although {len(sum(finished, []))} were finished")
    if not all(finished):
        raise Unclear(f"one side finished no answer within {records[0]['config']['max_tokens']} tokens. {marked} of {len(every)} answers hold the mark")
    need("Thinking on for both sides" in compared(records, *names), "compare does not say that both sides were thinking")
    return records, f"{marked} of {len(every)} answers hold the mark, {len(sum(finished, []))} were finished"


def ties(_):
    """Two chips round differently, so some answers differ. At each of these places, the plain setup has to find its own word again."""
    names = ("server-default", "server-cpu")
    records = run("run", *names, "--set", "five", "--smoke", *AT_ONCE)
    records += run("ties", *names, "--smoke", "--session", records[0]["session"])
    found = [r for r in records[-1]["results"].values() if not r.get("identical")]
    if not found:
        raise Unclear(f"all {len(records[-1]['results'])} answers are identical, so there was nothing to explain")
    again = sum(r["plain_rank"] in (1, 2) for r in found)
    need(again == len(found), f"in {len(found) - again} of {len(found)} places, the plain setup's own word is not among its two likeliest")
    return records, records[-1]["ties"]["summary"]


def stopped(watch):
    """A run whose engine somebody ends from another window. The record has to tell this from a crash."""
    done = threading.Event()

    def end():
        while not done.wait(0.3):
            engine = watch.engine
            if engine and sum(map(len, bench.printed_by_slot(engine.log_text()).values())) >= 3:  # so many answers are there
                subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", f"Stop-Process -Id {engine.proc.pid} -Force"],
                               creationflags=0x08000000, timeout=60)
                return
    other = threading.Thread(target=end, daemon=True)
    other.start()
    try:
        records = run("run", "smoke-server-default", *AT_ONCE, works=False)
    finally:
        done.set()
        other.join()
    r = records[0]
    need((r["status"], r["error"], r["stopped"]) == ("failed", OUTSIDE, True), f"the record says {r['status']}, {r['error']!r}, stopped: {r['stopped']}")
    return records, f"the record says: {r['error']}"


def exams(_):
    """From the first question to the verdict, with the near-tie check of every wrong answer."""
    records = run("exam", *exam.REFERENCES, "server-gpu", "server-split", "--smoke")
    asked, looked = ([r for r in records if r["kind"] == kind] for kind in ("exam", "ties"))
    need([len(r["results"]) for r in asked] == [len(exam.QUESTIONS[exam.FIRST])] * 4, "not every setup has answered every question")
    for r in asked[2:]:
        need(not r["exam"]["wrong"] or r["run_id"] in [t["ties"]["runs"][1] for t in looked], f"no near-tie check followed the wrong answers of {r['run_id']}")
    return records, (f"{asked[0]['exam']['right']} questions count, {exam.MIN_COUNTED} are needed for a verdict. Then: "
                     + ", ".join(f"{r['config']['name']} {r['exam']['verdict']} with {len(r['exam']['wrong'])} wrong" for r in asked[2:]))


CHECKS = {"drafting": drafting, "headline": headline, "stopped": stopped, "thinking": thinking, "ties": ties, "exam": exams}  # in this order


# ---------------------------------------------------------------- one call

class Watch:
    """Ends the call when its time is over or somebody asks for it: it ends the engine, and no other one starts. The harness still
    saves the record of that run."""

    def __init__(self, minutes):
        self.minutes, self.end, self.why, self.engine, self.over = minutes, time.monotonic() + 60 * minutes, None, None, threading.Event()
        self.thread = threading.Thread(target=self.look, daemon=True)

    def watched(self, kind):
        watch = self

        class Watched(kind):
            def launch(self, cmd):
                if watch.why:
                    raise Ended(watch.why)
                super().launch(cmd)
                watch.engine = self

            def stop(self):
                watch.engine = None
                return super().stop()

        return Watched

    def look(self):
        while not self.over.wait(0.5):
            self.why = self.why or ("somebody asked for it" if stop_file().exists() else
                                    f"the {self.minutes:g} minutes are over" if time.monotonic() > self.end else None)
            engine = self.engine
            if self.why and engine:
                engine.proc.kill()

    def __enter__(self):
        self.usual = bench.ENGINES, bench.engine_lock
        bench.ENGINES = {name: self.watched(kind) for name, kind in bench.ENGINES.items()}
        bench.engine_lock = lambda task: contextlib.nullcontext()  # this call already holds it
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.over.set()
        self.thread.join()
        bench.ENGINES, bench.engine_lock = self.usual


def stop_file():
    return bench.RESULTS / "smoke" / "STOP"


def attempt(check, watch):
    try:
        records, seen = check(watch)
        return "PASSED", f"{seen} ({', '.join(r['run_id'][-4:] for r in records)})"
    except Unclear as e:
        return "NOT SHOWN", str(e)
    except Fault as e:
        return "FAILED", str(e)
    except SystemExit as e:
        return "FAILED", f"bench.py refused the command: {e}"
    except Exception as e:  # a fault of the harness is what these checks look for
        return "FAILED", repr(e)


def perform(names, minutes):
    results, why, began = {}, None, time.monotonic()
    try:
        with bench.engine_lock(f"engine_checks.py, only the tiny model, at most {minutes:g} minutes"), Watch(minutes) as watch:
            for name in names:
                found = attempt(CHECKS[name], watch)
                if found[0] == "PASSED" or not watch.why:  # otherwise the end came in the middle of it
                    results[name] = found
                    print(f"\n{name}: {found[0]}. {found[1]}", flush=True)
                if watch.why and len(results) < len(names):
                    raise Ended(watch.why)
    except bench.RunError as e:  # the lock
        print(e)
        return 1
    except KeyboardInterrupt as e:
        why = str(e) or "Ctrl+C"
    left = [n for n in names if n not in results]
    lines = [f"Engine checks with the tiny model, {dt.datetime.now():%Y-%m-%d %H:%M}, {(time.monotonic() - began) / 60:.0f} minutes. No findings.",
             *([f"ENDED EARLY: {why}"] if why else []), "",
             *(f"{name:10} {results[name][0]:10} {results[name][1]}" if name in results else f"{name:10} NOT RUN" for name in names)]
    text = bench.Sanitizer()("\n".join(lines) + "\n")
    path = bench.RESULTS / "smoke" / f"engine-checks-{dt.datetime.now():%Y%m%d-%H%M%S}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"\n{text}\nSaved as results\\smoke\\{path.name}", flush=True)
    return int(bool(left) or any(status == "FAILED" for status, _ in results.values()))


def stop():
    """Ends a running call, and waits until its engine is gone and the lock is free."""
    def running():
        return "engine_checks.py" in (bench.lock_owner(bench.ROOT / bench.LOCK) or "")
    if not running():
        print("nothing to stop: engine_checks.py is not running")
        return 0
    stop_file().parent.mkdir(parents=True, exist_ok=True)
    stop_file().touch()
    try:
        end = time.monotonic() + 60
        while running() and time.monotonic() < end:
            time.sleep(0.2)
    finally:
        stop_file().unlink(missing_ok=True)
    print("it still runs after a minute" if running() else "stopped, the engine lock is free")
    return int(running())


def not_ready():
    """Why nothing may start, or None."""
    if winsys.laptop()["lid"] == "closed":
        return "the lid is closed. The chip then gets so little power that the harness would end its runs"
    if not winsys.on_ac():
        return "the charger is not connected"
    if stop_file().exists():
        return "a file results\\smoke\\STOP is left over. Delete it first"
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("checks", nargs="*", metavar="CHECK", help=f"only these: {', '.join(CHECKS)}. Or stop")
    ap.add_argument("--minutes", type=float, default=LIMIT_MIN, help=f"the end, whatever is still open then. Usually {LIMIT_MIN}")
    a = ap.parse_args(argv)
    if a.checks == ["stop"]:
        return stop()
    unknown = [name for name in a.checks if name not in CHECKS]
    if unknown:
        ap.error(f"unknown: {', '.join(unknown)}. There are {', '.join(CHECKS)}")
    if not_ready():
        print(f"refused: {not_ready()}")
        return 1
    return perform(a.checks or list(CHECKS), a.minutes)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
