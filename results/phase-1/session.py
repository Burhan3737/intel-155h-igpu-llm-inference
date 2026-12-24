r"""Works through the open tests of Phase 1, block after block. What is tested, and why: results\phase-1\plan.md.

    python -B results\phase-1\session.py                 every block of blocks.toml that is not finished yet, in that order
    python -B results\phase-1\session.py 13a 13b         only these blocks
    python -B results\phase-1\session.py --until 07:30   the same, but begins no block that would end later
    python -B results\phase-1\session.py --list          what is done and what is open. Starts nothing
    python -B results\phase-1\session.py --again 25      forgets the result of this block, so that it can be repeated; its records stay

Every test is an ordinary run of the harness in bench\. This script adds:
- it holds the engine lock from the first run to the last
- it remembers in state.json what is done, so the same command continues after a stop or a restart
- every block starts with a check under load that the processor runs at full speed, and is a session of its own
- a block that was interrupted goes on with an extra baseline. If the harness has changed meanwhile, the block starts afresh
- it ends an engine that leaves less than 2 GiB of RAM free or takes far longer than expected. That run counts as failed
- a failed run does not end a block. After two in a row, the baseline has to show that the laptop is not at fault, before anything else is timed
- after every block, it writes the tables to results.md (report.py)

To stop it, create a file named STOP in this folder: it ends after the current run, or at once if the file contains the word now.
Delete the file before you go on. Exit codes: 0 everything asked for is done, 1 stopped, 3 not started.
"""
import argparse
import collections
import ctypes
import datetime as dt
import json
import os
import re
import shutil
import sys
import threading
import time
import tomllib
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / os.environ.get("PHASE1_HARNESS", "bench")))  # the variable is for the tests in test_session.py
import bench  # noqa: E402
import clock_probe  # noqa: E402
import winsys  # noqa: E402

import report  # noqa: E402, the other script in this folder

TASK = "PHASE 1, please keep the laptop quiet (results\\phase-1\\plan.md)"
PLAN = ("plan.md", "blocks.toml")
RESERVE_MIB = 2048  # of RAM that every engine has to leave free
PROBE_MIN = 1.5
EXTRA = -1  # stands for a run of the baseline that is not on the list
NO_COOLING_S = 15  # the ten questions measure no speed, so they need not wait for a cool laptop
SPOILED = re.compile(r"AC power|\blid\b|throttled|another engine is running")  # errors of the harness that do not come from the setup


class Stop(Exception):
    """Ends the call. The next one continues where this one stopped."""


def say(text):
    print(f"{dt.datetime.now():%H:%M:%S} {text}", flush=True)


def load_blocks():
    return tomllib.loads((HERE / "blocks.toml").read_text(encoding="utf-8"))["block"]


def load_state():
    path = HERE / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"blocks": {}, "earlier": []}


def save(state):
    new = HERE / "state.json.tmp"
    new.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    new.replace(HERE / "state.json")


# ---------------------------------------------------------------- the list

def steps(block):
    """Everything a block does, in order: its runs, its baselines once more, then the ten questions."""
    runs = block["runs"] * block.get("rounds", 1) + block["runs"][:block.get("baselines", 1)]
    return [dict(r, kind=block.get("kind")) for r in runs] + [dict(q, kind="quality") for q in block.get("quality", [])]


def timed(block):
    """How many of the steps are timed runs. They come first."""
    return len(steps(block)) - len(block.get("quality", []))


def missing(block, state):
    """The numbers of the steps that still have to be done. If the block was interrupted between two timed runs, an extra baseline comes
    first, because nobody knows what the laptop did meanwhile."""
    todo = steps(block)
    done = {r["step"] for r in state["blocks"].get(block["id"], {}).get("runs", []) if r["status"] != "repeat"}
    left = [i for i in range(len(todo)) if i not in done]
    interrupted = done & set(range(timed(block))) and left and left[0] < timed(block) and todo[left[0]]["run"] != todo[0]["run"]
    return [EXTRA, *left] if interrupted else left


def minutes(block, numbers=None):
    todo = steps(block)
    return sum(todo[max(i, 0)]["min"] for i in (range(len(todo)) if numbers is None else numbers)) + PROBE_MIN


def prepared(cfg, block, step):
    """The run as this block needs it. Entries with prompts of their own, such as the long chats, keep them."""
    run = dict(bench.find_run(cfg, step["run"]), **block.get("change", {}))
    if step["kind"] == "quality":
        return dict(run, cooldown_limit_s=NO_COOLING_S)
    if "set" in block and run["engine"] != "llama-bench" and run["prompt_set"] == cfg["defaults"]["prompt_set"]:
        run["prompt_set"] = block["set"]
    return run


def overview(blocks, state=None):
    """The list as a table. Without a state, as it stands in the plan."""
    def named(b, i, r):
        back, vs = i < b.get("baselines", 1), r.get("vs")
        name = f"**`{r['run']}`**" if back else f"`{r['run']}`"
        asked = "†" if r["run"] in [q["run"] for q in b.get("quality", [])] else ""
        return name + asked + ("" if vs is None else f" (against `{vs}`)" if vs else " (against nothing)")

    lines = ["| Block | What | Ledger | Prompts | Timed runs | Ten questions | Minutes |" + (" Done |" if state else ""),
             "|---|---|---|---|---|---|---|" + ("---|" if state else "")]
    total = collections.Counter()
    for b in blocks:
        todo = steps(b)
        asked = sum(1 + ("reference" in s) for s in todo if s["kind"] == "quality")
        names = ", ".join(named(b, i, r) for i, r in enumerate(b["runs"])) + (f"; all of it {b['rounds']} times" if "rounds" in b else "")
        cells = [b["id"], b["title"], ", ".join(b["ledger"]), b.get("set", ""), f"{timed(b)}: {names}", str(asked or ""), f"{minutes(b):.0f}"]
        if state:
            here, left = state["blocks"].get(b["id"]), [i for i in missing(b, state) if i != EXTRA]
            cells.append("" if not here else f"yes, {here['done']}" if not left else f"{len(todo) - len(left)} of {len(todo)} steps")
        lines.append(f"| {' | '.join(cells)} |")
        total.update(blocks=1, timed=timed(b), asked=asked, minutes=minutes(b))
    lines.append(f"| **All** | {total['blocks']} blocks | | | **{total['timed']}** | **{total['asked']}** | "
                 f"**{total['minutes']:.0f}, about {total['minutes'] / 60:.0f} hours** |" + (" |" if state else ""))
    return "\n".join(lines)


def problems(cfg, blocks):
    """Why these blocks cannot run as they are written."""
    out = []
    for b in blocks:
        unknown = sorted({s["run"] for s in steps(b) if not bench.find_run(cfg, s["run"])})
        if unknown:
            out.append(f"block {b['id']}: not in config.toml: {', '.join(unknown)}. See results\\phase-1\\new-entries.toml")
            continue
        for s in steps(b):
            run = prepared(cfg, b, s)
            why = bench.quality_problem(run, "reference" in s) if s["kind"] == "quality" else bench.headline_problem(run) if s["kind"] else None
            if why:
                out.append(f"block {b['id']}, {s['run']}: {why}")
    return out


# ---------------------------------------------------------------- keeping an eye on the engine

class Guard(threading.Thread):
    """Ends the engine if it leaves too little RAM free or takes far too long, or if somebody wants to stop at once. The harness then
    records the run as failed. why holds the real reason, by run ID; a stop is no reason, because that run will be repeated."""

    def __init__(self):
        super().__init__(daemon=True)
        self.engine, self.limit_min, self.began, self.why, self.over = None, 60, {}, {}, threading.Event()
        for name, kind in list(bench.ENGINES.items()):
            bench.ENGINES[name] = self.watched(kind)
        self.start()

    def watched(self, kind):
        guard = self

        class Watched(kind):
            def launch(self, cmd):
                super().launch(cmd)
                guard.began.setdefault(self.log_path.name, time.monotonic())
                guard.engine = self

            def stop(self):
                guard.engine = None
                return super().stop()

        return Watched

    def run(self):
        while not self.over.wait(1):
            engine = self.engine
            if not engine:
                continue
            free, took = winsys.memory()["available_mib"], (time.monotonic() - self.began[engine.log_path.name]) / 60
            why = (f"ended by session.py, because only {free:.0f} MiB of RAM were free" if free < RESERVE_MIB else
                   f"ended by session.py after {took:.0f} minutes, far more than expected" if took > self.limit_min else None)
            if why or wanted_stop() == "now":
                if why:
                    self.why[engine.log_path.name.removesuffix(".engine.log")] = why
                say(why or "ending the engine, because the file STOP says now")
                self.engine = None
                engine.proc.kill()


def wanted_stop():
    """What the file STOP asks for: None, "now" or "later"."""
    try:
        text = (HERE / "STOP").read_bytes().replace(b"\0", b"").lower()  # PowerShell may write it in UTF-16
    except FileNotFoundError:
        return None
    return "now" if re.search(rb"\bnow\b", text) else "later"


def check_laptop():
    if wanted_stop():
        raise Stop("a file named STOP asks for it")
    if winsys.laptop()["lid"] == "closed":
        raise Stop("the lid is closed")
    if not winsys.on_ac():
        raise Stop("the charger is not connected")


def check_clock():
    """Under load: does the processor run at full speed? A second try, because the first may be spoiled by something short."""
    for _ in range(2):
        check_laptop()
        found = clock_probe.probe()  # 0 full speed, 1 held at a very low clock, 2 no reading
        if found == 0:
            return
    raise Stop("the processor is held at a very low clock" if found == 1 else "the clock probe gave no reading")


# ---------------------------------------------------------------- the work

def perform(cfg, block, here, step, guard):
    """Does one step. Returns (status, why, run ID). status: ok, failed, skipped, spoiled by the state of the laptop, or ended from outside."""
    run, raw = prepared(cfg, block, step), bench.raw_folder(False)
    guard.limit_min = 2 * step["min"] + 20
    if step["kind"] != "quality":
        rec = bench.execute(cfg, run, here["session"], step["kind"])
    else:
        # A session name of its own: these runs have other settings, and one session must not hold the same name with two.
        session, model = f"{here['session']}-quality", cfg["models"][step.get("like", run["model"])]["sha256"]
        reference = bench.find_reference(raw, model)
        if "reference" in step:
            if reference:
                return "ok", "there is a reference already", None
            if bench.record_reference(cfg, run, session):
                return "ok", None, None
            check_laptop()
            return "failed", "the reference could not be recorded", None
        before = [r["status"] for r in here["runs"] if r["name"] == step["run"] and r["kind"] != "quality"]
        if before and "ok" not in before:
            return "skipped", "no timed run of it worked", None
        if not reference:
            return "skipped", "there is no reference to judge it by", None
        rec = bench.execute(cfg, run, session, "quality", against=reference)
    if rec["status"] == "ok":
        return "ok", None, rec["run_id"]
    if rec["run_id"] in guard.why:
        return "failed", guard.why[rec["run_id"]], rec["run_id"]
    laptop = wanted_stop() == "now" or SPOILED.search(rec["error"])
    return "spoiled" if laptop else "ended" if rec.get("stopped") else "failed", rec["error"], rec["run_id"]


def work(cfg, block, state, guard):
    """Does everything that is still missing in this block.

    A run that the laptop spoiled, or that somebody ended, is repeated once, and so is a baseline that failed. If the laptop spoils a run
    twice, or the baseline fails twice, the call ends. Any other failure is a result, and the block goes on."""
    todo, here, clean = steps(block), state["blocks"].get(block["id"]), bench.Sanitizer()
    if here and any(r["run_id"] for r in here["runs"]) and any(i < timed(block) for i in missing(block, state)):
        changed = bench.join_problem(cfg, [prepared(cfg, block, s) for s in todo[:timed(block)]], here["session"], bench.raw_folder(False), False)
        if changed:
            say(f"block {block['id']} starts afresh: {changed}")
            state["earlier"].append(dict(here, id=block["id"], ended=changed))
            here = None
    if not here:
        here = state["blocks"][block["id"]] = {"session": f"{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}", "runs": [], "done": None}
    queue = collections.deque(missing(block, state))
    say(f"block {block['id']}: {block['title']}. {len(queue)} steps, about {minutes(block, queue):.0f} minutes")
    check_clock()
    failures = tries = 0
    while queue:
        check_laptop()
        number = queue[0]
        step = todo[max(number, 0)]
        label = (f"block {block['id']}, " + ("extra baseline" if number == EXTRA else f"step {number + 1} of {len(todo)}")
                 + f", {step['run']}" + (" (ten questions)" if step["kind"] == "quality" else ""))
        say(label)
        status, why, run_id = clean(perform(cfg, block, here, step, guard))
        baseline = number < timed(block) and step["run"] == todo[0]["run"]
        if status == "spoiled" or status == "ended" and (baseline or not tries) or status == "failed" and baseline:
            status, tries = "repeat", tries + 1
        elif status == "ended":
            status = "failed"
        here["runs"].append({"step": number, "name": step["run"], "kind": step["kind"], "status": status, "why": why, "run_id": run_id})
        save(state)
        say(f"{label}: {status}" + (f", {why}" if why else ""))
        if status == "repeat":
            check_laptop()
            if tries == 2:
                raise Stop(f"{step['run']} did not work twice, so something is wrong with the laptop: {why}")
            check_clock()
            continue
        queue.popleft()
        tries, failures = 0, failures + 1 if status == "failed" else 0
        if failures == 2:
            failures = 0
            if queue and queue[0] < timed(block) and todo[queue[0]]["run"] != todo[0]["run"]:
                say("two failures in a row, so the baseline has to show that the laptop is not at fault")
                queue.appendleft(EXTRA)
    here["done"] = f"{dt.datetime.now():%Y-%m-%d %H:%M}"
    save(state)
    say(f"block {block['id']} is finished")


def end_time(text, now):
    """The next time the clock shows this, for example 07:30."""
    at = dt.datetime.combine(now.date(), dt.time.fromisoformat(text))
    return at if at > now else at + dt.timedelta(days=1)


def write_report(blocks, state):
    """Between two blocks, so that nobody has to do it while an engine is timed."""
    try:
        text = report.tables(blocks, state, HERE)
    except Exception as e:  # tables can be made again later, a session cannot
        text = f"The report failed: {e!r}\n"
        say(f"the report failed: {e!r}")
    (HERE / "results.md").write_text(text, encoding="utf-8", newline="\n")


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blocks", nargs="*", help="only these, for example 13a")
    ap.add_argument("--until", metavar="HH:MM", help="begin no block that would end after this time")
    what = ap.add_mutually_exclusive_group()
    what.add_argument("--list", action="store_true", help="show the list and start nothing")
    what.add_argument("--again", action="store_true", help="forget the results of the named blocks and start nothing")
    a = ap.parse_args(argv)
    blocks, state = load_blocks(), load_state()
    unknown = [name for name in a.blocks if name not in [b["id"] for b in blocks]]
    if unknown or a.again and not a.blocks:
        say(f"not started: unknown blocks {', '.join(unknown)}" if unknown else "not started: --again needs the name of a block")
        return 3
    wanted = [b for b in blocks if b["id"] in a.blocks or not a.blocks]
    if a.list:
        print(overview(wanted, state))
        return 0
    if a.again:
        try:
            with bench.engine_lock("session.py --again"):  # never while this script is at work, because it would overwrite the change
                state["earlier"] += [dict(state["blocks"].pop(b["id"]), id=b["id"], ended="to be repeated") for b in wanted if b["id"] in state["blocks"]]
                save(state)
        except bench.RunError as e:
            say(f"nothing changed: {e}")
            return 3
        say(f"to be repeated: {', '.join(b['id'] for b in wanted)}")
        return 0
    cfg, wanted = bench.load_config(), [b for b in wanted if missing(b, state)]
    wrong = problems(cfg, wanted)
    if wrong:
        say("not started: " + "; ".join(wrong))
        return 3
    until = a.until and end_time(a.until, dt.datetime.now())
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # no sleep while this process runs; changes no setting
    bench.WORK.mkdir(exist_ok=True)
    guard = None
    try:
        with bench.engine_lock(TASK):
            guard = Guard()
            kept = bench.raw_folder(False) / "plans"
            kept.mkdir(parents=True, exist_ok=True)
            for name in PLAN:
                shutil.copyfile(HERE / name, kept / f"{dt.datetime.now():%Y%m%d-%H%M%S}_phase-1-{name}")
            for block in wanted:
                ends = dt.datetime.now() + dt.timedelta(minutes=minutes(block, missing(block, state)))
                if until and ends > until:
                    raise Stop(f"block {block['id']} would end at about {ends:%H:%M}, after {until:%H:%M}")
                try:
                    work(cfg, block, state, guard)
                finally:
                    write_report(blocks, state)
    except (Stop, bench.RunError) as e:
        say(f"STOPPED: {e}")
        return 1
    except KeyboardInterrupt:
        say("STOPPED with Ctrl+C")
        return 1
    finally:
        if guard:
            guard.over.set()
    say("finished: everything asked for is done")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
