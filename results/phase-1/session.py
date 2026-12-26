r"""Works through the open tests of Phase 1, block after block. What is tested, and why: results\phase-1\plan.md. It also does the list in
another folder, such as that for E047 and E048: results\e047-e048\plan.md.

    python -B results\phase-1\session.py                 every block of blocks.toml that is not finished yet and does not wait, in that order
    python -B results\phase-1\session.py 13a 13b         only these blocks
    python -B results\phase-1\session.py --folder DIR    the list in this folder. DIR comes before everything else, then as here
    python -B results\phase-1\session.py --until 07:30   the same, but begins no block that would end later
    python -B results\phase-1\session.py --list          what is done and what is open. Starts nothing
    python -B results\phase-1\session.py --again 25      forgets the result of this block, so that it can be repeated; its records stay

Every test is an ordinary run of the harness in bench\. This script adds:
- it holds the engine lock from the first run to the last. Only programs that take the lock themselves get it meanwhile
- it remembers in state.json what is done, so the same command continues after a stop or a restart
- every block starts with a check under load that the processor runs at full speed, and is a session of its own
- a block that was interrupted goes on with an extra baseline. If the harness has changed meanwhile, the block starts afresh
- it ends an engine that leaves less than 2 GiB of RAM free or takes far longer than expected. That run counts as failed
- a failed run does not end a block. After two in a row, the baseline has to show that the laptop is not at fault, before anything else is timed
- a run that the laptop has spoiled, for example because the probe of its memory stayed slow, is repeated once. The second time, the call ends
- a timed run whose passes all took over 2% longer than normal, because the GPU got slow memory, is repeated once, right away, whatever its
  speed was. The second run counts in any case, and the call goes on. Which setups have a normal value: check_passes() in bench.py
- no timed run touches the time from 03:30 to 04:20, when Windows may scan for viruses. Blocks that time nothing are done then, if there
  are any that can begin. Otherwise it waits
- a block can wait for others: for their end, for a passed check, or for a faster setup. Meanwhile, the next one on the list begins
- a block marked "later" in blocks.toml starts only if its name is given, because a result has to call for it first. The plan says which one
- a block marked "final" uses the held-out prompts, to confirm a finished choice. It begins afresh if one of its runs was ended from outside, because
  "compare" refuses an interrupted session there
- with --until, nothing goes ahead of a block that waits for the end of the closed hours if that one would then no longer be done in time
- in blocks that ask for it, a run that other programs disturbed is repeated once at the end, followed by a baseline
- after every block, it writes the tables to results.md (report.py)

To stop it, create a file named STOP in the folder of the list: it ends after the current run, or at once if the file contains the word
now. Delete the file before you go on. Exit codes: 0 everything asked for is done, 1 stopped or something is left, 3 not started.
"""
import argparse
import collections
import contextlib
import ctypes
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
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
import compare  # noqa: E402
import winsys  # noqa: E402

import report  # noqa: E402, the other script in this folder

TASK = "PHASE 1, please keep the laptop quiet (results\\phase-1\\plan.md)"
PLAN = ("plan.md", "blocks.toml")
RESERVE_MIB = 2048  # of RAM that every engine has to leave free
PROBE_MIN = 1.5
EXTRA = -1  # stands for a run of the baseline that is not on the list
NO_COOLING_S = 15  # the ten questions measure no speed, so they need not wait for a cool laptop
CLOSED = dt.time(3, 30), dt.time(4, 20)  # Windows starts a virus scan at this hour if nobody uses the laptop
MARGIN_MIN = 5  # a timed run has to be over this long before
LAST_LINE_S = 6  # until watched_run.py has written what other programs did during the last answer
SLOWEST_TPS = 4.6  # the least that server-default writes in continuous writing, by the prediction of E047
UNFINISHED = 2  # so many answers of the count for E048 may reach the token limit, by experiments\RULES.md
USABLE = 4.5  # usable tokens per round that this count has to find at the median, by the same rules. Otherwise the long comparison is not worth its night
SPOILED = re.compile(r"AC power|\blid\b|throttled|another engine is running|the probe before the run|filling the RAM")  # errors that do not come from the setup


class Stop(Exception):
    """Ends the call. The next one continues where this one stopped."""


def now():
    return dt.datetime.now()


def say(text):
    print(f"{now():%H:%M:%S} {text}", flush=True)


def load_list():
    """blocks.toml: the blocks, and for another list than Phase 1 also its title, an introduction for its report and the text for the lock."""
    return tomllib.loads((HERE / "blocks.toml").read_text(encoding="utf-8"))


def load_blocks():
    return load_list()["block"]


def load_state():
    path = HERE / "state.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"blocks": {}, "earlier": []}


def put(name, text, tries=40):
    """Writes a file in this folder, so that it is always complete. Another program, such as a virus scanner, may hold the old one for a moment,
    and that is no reason to end a night."""
    new = HERE / f"{name}.tmp"
    for left in reversed(range(tries)):
        try:
            new.write_text(text, encoding="utf-8", newline="\n")
            return new.replace(HERE / name)
        except PermissionError:
            if not left:
                raise
            time.sleep(0.25)


def save(state):
    put("state.json", json.dumps(state, indent=1, ensure_ascii=False))


# ---------------------------------------------------------------- the list

def steps(block):
    """Everything a block does, in order: its runs, round after round (compare.in_turns), its baselines once more, then the ten questions, or
    programs."""
    runs = compare.in_turns(block.get("runs", []), block.get("rounds", 1), block.get("baselines", 1))
    return [dict(r, kind=block.get("kind")) for r in runs] + [dict(q, kind="quality") for q in block.get("quality", [])] + [
        dict(p, kind="program") for p in block.get("programs", [])]


def command(step):
    """A program and what it shall do, without the options for Python itself."""
    return " ".join(x for x in step["run"].split() if not x.startswith("-"))


def timed(block):
    """How many of the steps are ordinary runs. They come first."""
    return len(steps(block)) - len(block.get("quality", [])) - len(block.get("programs", []))


def clocked(block, number):
    """Does this step measure a speed, so that the laptop has to be cool and quiet?"""
    return number < timed(block) and not block.get("untimed")


def done(block, state):
    """The runs of this block that count. If somebody has changed its list since, a step only counts if it is still the same run."""
    todo = steps(block)

    def same(r):
        s = todo[r["step"]] if r["step"] < len(todo) else None
        return r["step"] == EXTRA or s and (r["name"], r["kind"]) == (command(s) if s["kind"] == "program" else s["run"], s["kind"])
    return [r for r in state["blocks"].get(block["id"], {}).get("runs", []) if r["status"] != "repeat" and same(r)]


def missing(block, state):
    """The numbers of the steps that still have to be done. Once all runs are there, the disturbed ones come again, each only once. If the
    last run is then none of the baseline, another baseline follows."""
    todo = steps(block)
    runs = done(block, state)
    tried = collections.Counter(r["step"] for r in runs)
    left, ordinary = [i for i in range(len(todo)) if i not in tried], [r for r in runs if r["step"] < timed(block)]
    if ordinary and not any(i < timed(block) for i in left):
        again = [r["step"] for r in ordinary if r.get("disturbed") and r["step"] != EXTRA and tried[r["step"]] == 1]
        last = again[-1] if again else ordinary[-1]["step"]
        if (again or tried[last] > 1) and todo[max(last, 0)]["run"] != todo[0]["run"]:
            again.append(EXTRA)
        left = again + left
    return left


def resumed(block, state):
    """The same for a block that begins now. If it was interrupted between two timed runs, an extra baseline comes first, because nobody
    knows what the laptop did meanwhile."""
    left = missing(block, state)
    begun = any(r["status"] != "repeat" and clocked(block, r["step"]) for r in state["blocks"].get(block["id"], {}).get("runs", []))
    todo = steps(block)
    return [EXTRA, *left] if begun and left and clocked(block, left[0]) and todo[max(left[0], 0)]["run"] != todo[0]["run"] else left


def minutes(block, numbers=None):
    todo = steps(block)
    numbers = range(len(todo)) if numbers is None else numbers
    return sum(todo[max(i, 0)]["min"] for i in numbers) + PROBE_MIN * any(clocked(block, i) for i in numbers)


def opening(at, length):
    """When a timed run of so many minutes may begin: at once, or after the closed hours if it would touch them."""
    for day in (at.date(), at.date() + dt.timedelta(days=1)):
        begin, end = (dt.datetime.combine(day, t) for t in CLOSED)
        if at < end and at + dt.timedelta(minutes=length + MARGIN_MIN) > begin:
            return end
    return at


def end_of(block, numbers, at):
    """When these steps would be done if they began at this time."""
    todo = steps(block)
    for i, number in enumerate(numbers):
        length = todo[max(number, 0)]["min"] + PROBE_MIN * (not i and clocked(block, number))
        at = (opening(at, length) if clocked(block, number) else at) + dt.timedelta(minutes=length)
    return at


def with_real_times(cfg, blocks):
    """A headline run lasts at least as long as its settings say, plus the answer that is being written at the end, and the cooling before
    it. So nobody has to change two files if the time is raised."""
    for r, run in ((r, bench.find_run(cfg, r["run"])) for b in blocks if b.get("kind") == "headline" for r in b["runs"]):
        r["min"] = max(r["min"], round(run["headline_warmup_minutes"] + run["headline_minutes"] + run["max_tokens"] / SLOWEST_TPS / 60 + 4.5, 1))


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
        names = ", ".join(named(b, i, r) for i, r in enumerate(b.get("runs", [])))
        names += f"; all of it {b['rounds']} times, every second time with the others in reverse order" if "rounds" in b else ""
        count = sum(clocked(b, i) for i in range(len(todo)))
        cells = [b["id"], b["title"], ", ".join(b["ledger"]), ", ".join(x for x in (b.get("set"), b.get("final") and "held-out") if x),
                 f"{count}: {names}" if count else ", ".join([*([names] if names else []), *(f"`{command(p)}`" for p in b.get("programs", []))]),
                 str(asked or ""), f"{minutes(b):.0f}"]
        if state:
            here, left = state["blocks"].get(b["id"]), [i for i in missing(b, state) if i != EXTRA]
            cells.append("" if not here else f"yes, {here['done']}" if not left else f"{len(todo) - len(left)} of {len(todo)} steps")
        lines.append(f"| {' | '.join(cells)} |")
        total.update(blocks=1, timed=count, asked=asked, minutes=minutes(b))
    lines.append(f"| **All** | {total['blocks']} blocks | | | **{total['timed']}** | **{total['asked']}** | "
                 f"**{total['minutes']:.0f}, about {total['minutes'] / 60:.0f} hours** |" + (" |" if state else ""))
    return "\n".join(lines)


def problems(cfg, blocks):
    """Why these blocks cannot run as they are written."""
    out, known = [], {b["id"] for b in load_blocks()}
    for b in blocks:
        named = {*b.get("after", []), *b.get("worked", []), *b.get("faster", {}).get("in", []), *([b["count"]] if "count" in b else []),
                 *(p["of"] for p in b.get("programs", []) if "of" in p)}
        scripts = [command(p).split()[0] for p in b.get("programs", [])]
        out += [f"block {b['id']}: there is no {x}" for x in [*(f"block {n}" for n in sorted(named - known)), *(s for s in scripts if not (ROOT / s).is_file())]]
        unknown = sorted({s["run"] for s in steps(b) if s["kind"] != "program" and not bench.find_run(cfg, s["run"])})
        if unknown:
            out.append(f"block {b['id']}: not in config.toml: {', '.join(unknown)}. See results\\phase-1\\new-entries.toml")
            continue
        for s in (s for s in steps(b) if s["kind"] != "program"):
            run = prepared(cfg, b, s)
            why = bench.quality_problem(run, "reference" in s) if s["kind"] == "quality" else bench.headline_problem(run) if s["kind"] else None
            if b.get("final") and s["kind"] != "quality":
                why = why or bench.final_problem(cfg, run)
            if why:
                out.append(f"block {b['id']}, {s['run']}: {why}")
    return out


# ---------------------------------------------------------------- what a block waits for

def read(run_id):
    return json.loads((bench.raw_folder(False) / f"{run_id}.json").read_text(encoding="utf-8"))


def finished_runs(state, block_id, names=None):
    """The IDs of all ordinary runs of this block that worked, in the order in which they ran."""
    return [r["run_id"] for r in state["blocks"].get(block_id, {}).get("runs", [])
            if r["status"] == "ok" and r["run_id"] and r["kind"] != "quality" and (not names or r["name"] in names)]


def passed(state, name):
    """Has this setup passed the ten questions in this list?"""
    asked = [r["run_id"] for here in state["blocks"].values() for r in here["runs"] if r["name"] == name and r["kind"] == "quality" and r["run_id"]
             and r["status"] == "ok"]
    return bool(asked) and read(asked[-1])["quality"]["passed"] is True


def was_faster(block, state, run, than):
    """Was the median speedup of one setup above that of the other in this block?"""
    def speedup(name):
        c = compare.compare(bench.raw_folder(False), block["runs"][0]["run"], name, state["blocks"][block["id"]]["session"], block.get("kind") == "headline",
                            alone=True)
        return c["metrics"]["gen_tps"]["ratio"]
    try:
        return speedup(run) > speedup(than)
    except (compare.CompareError, KeyError):  # one of them did not work
        return False


def thinking_problem(rec, run):
    """Why the headline with thinking on cannot begin with these settings, or None. rec: the count before it. The rules: experiments\\RULES.md,
    "DFlux and thinking on"."""
    answers = [r for r in rec["repetitions"] if r["phase"] == "measured"]
    cut = [r for r in answers if r["stop_reason"] == "limit"]
    if len(cut) > UNFINISHED and run["max_tokens"] <= rec["config"]["max_tokens"]:
        return (f"{len(cut)} of the {len(answers)} answers of the count reached the limit of {rec['config']['max_tokens']} tokens. Raise it for both sides, "
                "in the line thinking of config.toml: max_tokens = 8192, context = 12288, request_limit_s = 7200")
    usable = ((rec.get("totals") or {}).get("all prompts") or {}).get("tokens_per_round") or 0
    if usable < USABLE:
        return (f"the count found {usable:g} usable tokens per round at the median, and the long comparison needs at least {USABLE:g}. Next is the short one, "
                "indicative only (experiments\\RULES.md): bench.py run server-default+thinking server-igpu-dflash+thinking --set five --rerun-first")
    tokens = sum(run["max_tokens"] if r in cut else r["gen_tokens"] for r in answers)
    needed = 10 * math.ceil(tokens / SLOWEST_TPS / 600)
    if run["headline_minutes"] < needed:
        return (f"server-default may need {needed} minutes for {len(answers)} answers of this length. Both sides get the same time, so write "
                f"headline_minutes = {needed} in the line thinking of config.toml")
    return None


def waits_for(cfg, block, blocks, state):
    """Why this block cannot begin yet, or None. The conditions are in blocks.toml."""
    every = {b["id"]: b for b in blocks}

    def over(name):  # disturbed runs may still have to be repeated
        return state["blocks"].get(name) and {*range(len(steps(every[name])))} <= {r["step"] for r in done(every[name], state)}
    for name in [*block.get("after", []), *block.get("worked", [])]:
        if not over(name):
            return f"block {name} comes first"
        if name in block.get("worked", []) and any(r["status"] in ("failed", "skipped") for r in state["blocks"][name]["runs"]):
            return f"block {name} did not work"
    if "passed" in block and not passed(state, block["passed"]):
        return f"{block['passed']} has not passed the ten questions"
    if "faster" in block:
        run, than, where = (block["faster"][key] for key in ("run", "than", "in"))
        if not any(over(name) and was_faster(every[name], state, run, than) for name in where):
            return f"{run} was not faster than {than} yet"
    if "file" in block and not any(ROOT.glob(block["file"])):
        return f"there is no {block['file']} yet"
    if "unless" in block and any(ROOT.glob(block["unless"])):
        return f"it is not needed, because there is {block['unless']}"
    for p in block.get("programs", []):
        if "of" in p and not {p["runs"][0]} < {read(x)["config"]["name"] for x in finished_runs(state, p["of"], p["runs"])}:
            return f"block {p['of']} has nothing to read back"
    if "count" in block:
        counted = finished_runs(state, block["count"])
        return thinking_problem(read(counted[-1]), bench.find_run(cfg, block["runs"][0]["run"])) if counted else f"block {block['count']} comes first"
    return None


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

def slow_before(here, number):
    """Has this step just been repeated because of slow memory? Then its next run counts in any case."""
    for r in reversed(here["runs"]):
        if r["step"] == number:
            if r["status"] != "repeat":
                return False
            if r.get("slow"):
                return True
    return False


def perform(cfg, block, state, step, guard, repeat_slow=False):
    """Does one step. Returns (status, why, run ID). status: ok, failed, skipped, spoiled by the state of the laptop, slow because of its memory
    (only with repeat_slow), or ended from outside."""
    run, raw, here = prepared(cfg, block, step), bench.raw_folder(False), state["blocks"][block["id"]]
    guard.limit_min = 2 * step["min"] + 20
    if step.get("passed") and not passed(state, step["run"]):
        return "skipped", "it has not passed the ten questions", None
    if step["kind"] != "quality":
        rec = bench.execute(cfg, run, here["session"], step["kind"], block.get("final", False), repeat_slow=repeat_slow)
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
    if rec["repeated"]:
        return "slow", rec["error"], rec["run_id"]
    if rec["run_id"] in guard.why:
        return "failed", guard.why[rec["run_id"]], rec["run_id"]
    laptop = wanted_stop() == "now" or SPOILED.search(rec["error"])
    return "spoiled" if laptop else "ended" if rec.get("stopped") else "failed", rec["error"], rec["run_id"]


def program(step, more, output):
    """Runs a program that takes the engine lock itself. Returns (status, why). What it writes goes to the screen and to this file."""
    proc = winsys.Proc([sys.executable, "-u", *step["run"].split(), *more], subprocess.PIPE, subprocess.STDOUT, dict(os.environ), str(ROOT))
    clean, lines, began, why = bench.Sanitizer(), [f"{now():%Y-%m-%d %H:%M} python {step['run']} {' '.join(more)}".rstrip()], time.monotonic(), None

    def listen():
        for line in proc.popen.stdout:
            lines.append(clean(line.decode("utf-8", "replace").rstrip()))
            print(f"  {lines[-1]}", flush=True)
    listener = threading.Thread(target=listen, daemon=True)
    listener.start()
    try:
        while proc.popen.poll() is None and not why:
            took = (time.monotonic() - began) / 60
            why = ("the file STOP says now" if wanted_stop() == "now" else
                   f"ended by session.py after {took:.0f} minutes, far more than expected" if took > 2 * step["min"] + 20 else None)
            time.sleep(0.5)
    finally:
        proc.stop()
        listener.join(10)
        proc.popen.stdout.close()
        with open(output, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n".join([*lines, *([f"ENDED: {why}"] if why else []), "", ""]))
    code, said = proc.popen.returncode, next((x for x in reversed(lines[1:]) if x.strip()), "it said nothing")
    if why:
        return "repeat" if wanted_stop() == "now" else "failed", why
    return ("failed", f"exit code {code}: {said}") if code else ("ok", None)


def run_programs(block, state, held, task):
    """Does all that is missing in a block of programs. held: what holds the engine lock. If one fails, the others have nothing to work with."""
    here = state["blocks"].setdefault(block["id"], {"session": None, "runs": [], "done": None})
    for number in missing(block, state):
        check_laptop()
        step = steps(block)[number]
        say(f"block {block['id']}: {command(step)}, about {step['min']:g} minutes")
        if any(r["status"] in ("failed", "skipped") for r in here["runs"]):
            status, why = "skipped", "the program before it failed"
        else:
            held.close()
            try:
                status, why = program(step, finished_runs(state, step["of"], step["runs"]) if "of" in step else [], HERE / f"output-{block['id']}.txt")
            finally:
                held.enter_context(bench.engine_lock(task))
        here["runs"].append({"step": number, "name": command(step), "kind": "program", "status": status, "why": why, "run_id": None})
        save(state)
        say(f"block {block['id']}: {status}" + (f", {why}" if why else ""))
        if status == "repeat":
            raise Stop(why)
    here["done"] = f"{now():%Y-%m-%d %H:%M}"
    save(state)


def look_for_disturbances(here):
    """Notes for every run whether other programs disturbed it too much. The rule, fixed before any result: results\\official-session.md."""
    time.sleep(LAST_LINE_S)
    log = report.background(HERE)
    for r in here["runs"]:
        if r["status"] == "ok" and r["run_id"] and r["kind"] != "quality" and "disturbed" not in r:
            text = report.disturbed(read(r["run_id"]), log)
            r["disturbed"] = text.strip("*") if text.startswith("**") else ""


def broken_off(block, here):
    """Was a run of a block with held-out prompts ended from outside? "compare" then refuses the whole session. That includes a run without an end,
    because this script was killed or the laptop went down."""
    if not block.get("final"):
        return False
    ended = [read(r["run_id"]) for r in here["runs"] if r["run_id"] and r["kind"] != "quality"]
    traces = [json.loads(p.read_text(encoding="utf-8")) for p in bench.raw_folder(False).glob("*.running") if not p.with_suffix(".json").exists()]
    return any(r.get("stopped") for r in [*ended, *(t for t in traces if t["session"] == here["session"])])


def afresh(cfg, block, state):
    """If the harness has changed since the first runs of an unfinished block, nothing can be added to them. Then the block begins again."""
    here = state["blocks"].get(block["id"])
    if not here or not any(r["run_id"] for r in here["runs"]) or not any(i < timed(block) for i in missing(block, state)):
        return False
    changed = bench.join_problem(cfg, [prepared(cfg, block, s) for s in steps(block)[:timed(block)]], here["session"], bench.raw_folder(False),
                                 block.get("final", False))
    if not changed and broken_off(block, here):
        changed = "one of its runs was ended from outside, and a result on the held-out prompts must not rest on an interrupted session"
    if changed:
        say(f"block {block['id']} starts afresh: {changed}")
        state["earlier"].append(dict(state["blocks"].pop(block["id"]), id=block["id"], ended=changed))
    return bool(changed)


def work(cfg, block, state, guard, numbers):
    """Does these steps of a block. Returns False if the block is finished, or True if it has to go on later: after the closed hours, or
    because disturbed runs come again.

    A run that the laptop spoiled, or that somebody ended, is repeated once, and so is a baseline that failed. If the laptop spoils a run
    twice, or the baseline fails twice, the call ends. A run with slow memory is repeated once, too, but that never ends the call. Any other
    failure is a result, and the block goes on."""
    todo, clean, queue = steps(block), bench.Sanitizer(), collections.deque(numbers)
    here = state["blocks"].setdefault(block["id"], {"session": f"{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}", "runs": [], "done": None})
    say(f"block {block['id']}: {block['title']}. {len(queue)} steps, about {minutes(block, queue):.0f} minutes")
    if clocked(block, queue[0]):
        check_clock()
    failures = tries = 0
    while queue:
        check_laptop()
        number, at = queue[0], now()
        step = todo[max(number, 0)]
        if clocked(block, number) and opening(at, step["min"]) > at:
            say(f"block {block['id']} goes on after {CLOSED[1]:%H:%M}")
            return True
        label = (f"block {block['id']}, " + ("extra baseline" if number == EXTRA else f"step {number + 1} of {len(todo)}")
                 + f", {step['run']}" + (" (ten questions)" if step["kind"] == "quality" else ""))
        say(label)
        status, why, run_id = clean(perform(cfg, block, state, step, guard, clocked(block, number) and not slow_before(here, number)))
        slow = status == "slow"
        baseline = clocked(block, number) and step["run"] == todo[0]["run"]
        if slow or status == "spoiled" or status == "ended" and (baseline or not tries) or status == "failed" and baseline:
            status, tries = "repeat", tries + (not slow)
        elif status == "ended":
            status = "failed"
        level = read(run_id).get("passes_of_4") if run_id and clocked(block, number) else None
        here["runs"].append({"step": number, "name": step["run"], "kind": step["kind"], "status": status, "why": why, "run_id": run_id,
                             **({"passes_of_4": level} if level else {}), **({"slow": True} if slow else {})})
        save(state)
        say(f"{label}: {status}" + (f", {why}" if why else ""))
        if slow:
            continue
        if broken_off(block, here):
            check_laptop()
            raise Stop("a run with held-out prompts was ended from outside, so the next call begins this block afresh")
        if status == "repeat":
            check_laptop()
            if tries == 2:
                raise Stop(f"{step['run']} did not work twice, so something is wrong with the laptop: {why}")
            if clocked(block, number):
                check_clock()
            continue
        queue.popleft()
        tries, failures = 0, failures + 1 if status == "failed" else 0
        if failures == 2:
            failures = 0
            if queue and clocked(block, queue[0]) and todo[queue[0]]["run"] != todo[0]["run"]:
                say("two failures in a row, so the baseline has to show that the laptop is not at fault")
                queue.appendleft(EXTRA)
    if block.get("repeat_disturbed"):
        look_for_disturbances(here)
        save(state)
        if missing(block, state):
            say(f"block {block['id']}: other programs disturbed " + ", ".join(f"{r['name']} ({r['disturbed']})" for r in here["runs"] if r.get("disturbed")))
            return True
    here["done"] = f"{now():%Y-%m-%d %H:%M}"
    save(state)
    say(f"block {block['id']} is finished")
    return False


def in_time(waiting, at, until):
    """How many of these blocks would be done by then if they followed each other from this time on? waiting: (block, its open steps)."""
    number = 0
    for block, steps_left in waiting:
        at = end_of(block, steps_left, at)
        number += at <= until
    return number


def go_through(cfg, blocks, wanted, state, guard, held, task, until):
    """Always does the first block on the list that can begin, until nothing is left."""
    orderly = None  # the block that this call has just left. It goes on first, and without an extra baseline
    while True:
        later, closed, waiting = [], None, []  # waiting: for the end of the closed hours, or for a block that does
        todo = sorted((b for b in wanted if missing(b, state)), key=lambda b: b["id"] != orderly)
        if not todo:
            return
        for block in todo:
            numbers, at = (missing if block["id"] == orderly else resumed)(block, state), now()
            speed, ends = clocked(block, numbers[0]), end_of(block, numbers, at)
            why = waits_for(cfg, block, blocks, state)
            if not why and until and ends > until:
                why = f"would end at about {ends:%H:%M}, after {until:%H:%M}"
            opens = opening(at, PROBE_MIN + steps(block)[max(numbers[0], 0)]["min"])
            if not why and speed and (closed or opens > at):
                closed, why = closed or opens, "it is timed, so it waits for the end of the closed hours"
                waiting.append((block, numbers))
            elif why and {b["id"] for b, _ in waiting} & {*block.get("after", []), *block.get("worked", [])}:
                waiting.append((block, numbers))
            elif not why and waiting and until and in_time(waiting, max(closed, ends), until) < in_time(waiting, closed, until):
                why = f"it would keep block {waiting[0][0]['id']}, or what follows it, from being done by {until:%H:%M}"
            if not why:
                break
            later.append(f"block {block['id']}: {why}")
        else:
            if not closed:
                raise Stop("nothing else can begin. " + "; ".join(later))
            say(f"no timed run may touch the time from {CLOSED[0]:%H:%M} to {CLOSED[1]:%H:%M}, because Windows may scan for viruses then. Waiting")
            while now() < closed:
                check_laptop()
                time.sleep(1)
            continue
        if afresh(cfg, block, state):
            orderly = None
            continue
        try:
            if "programs" in block:
                run_programs(block, state, held, task)
            else:
                orderly = None if speed else orderly
                orderly = block["id"] if work(cfg, block, state, guard, numbers) else orderly
        finally:
            write_report(blocks, state)


def end_time(text, now):
    """The next time the clock shows this, for example 07:30."""
    at = dt.datetime.combine(now.date(), dt.time.fromisoformat(text))
    return at if at > now else at + dt.timedelta(days=1)


def write_report(blocks, state):
    """Between two blocks, so that nobody has to do it while an engine is timed."""
    try:
        text = report.tables(blocks, state, HERE, load_list())
    except Exception as e:  # tables can be made again later, a session cannot
        text = f"The report failed: {e!r}\n"
        say(f"the report failed: {e!r}")
    try:
        put("results.md", text)
    except PermissionError as e:
        say(f"results.md could not be written: {e!r}")


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("blocks", nargs="*", help="only these, for example 13a")
    ap.add_argument("--folder", metavar="DIR", help="the folder with the list, seen from the project folder. Usually this script's own")
    ap.add_argument("--until", metavar="HH:MM", help="begin no block that would end after this time")
    what = ap.add_mutually_exclusive_group()
    what.add_argument("--list", action="store_true", help="show the list and start nothing")
    what.add_argument("--again", action="store_true", help="forget the results of the named blocks and start nothing")
    a = ap.parse_args(argv)
    global HERE
    HERE = ROOT / a.folder if a.folder else HERE
    if not (HERE / "blocks.toml").is_file():
        say(f"not started: there is no blocks.toml in {a.folder}")
        return 3
    blocks, state, task = load_blocks(), load_state(), load_list().get("task", TASK)
    unknown = [name for name in a.blocks if name not in [b["id"] for b in blocks]]
    if unknown or a.again and not a.blocks:
        say(f"not started: unknown blocks {', '.join(unknown)}" if unknown else "not started: --again needs the name of a block")
        return 3
    wanted = [b for b in blocks if b["id"] in a.blocks or not a.blocks and "later" not in b]
    if a.list:
        print(overview(wanted, state))
        for b in (b for b in blocks if "later" in b and b not in wanted):
            print(f"Waiting, starts only if its name is given: {b['id']} ({minutes(b):.0f} minutes). For: {b['later']}")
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
    with_real_times(cfg, wanted)
    until = a.until and end_time(a.until, now())
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # no sleep while this process runs; changes no setting
    bench.WORK.mkdir(exist_ok=True)
    guard = None
    try:
        with contextlib.ExitStack() as held:
            held.enter_context(bench.engine_lock(task))
            guard = Guard()
            kept = bench.raw_folder(False) / "plans"
            kept.mkdir(parents=True, exist_ok=True)
            for name in PLAN:
                shutil.copyfile(HERE / name, kept / f"{now():%Y%m%d-%H%M%S}_{HERE.name}-{name}")
            go_through(cfg, blocks, wanted, state, guard, held, task, until)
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
