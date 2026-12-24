r"""The official session. Its plan, with the predictions and rules, is results\official-session.md.

    python -B results\official-session\session.py 16         the quality check, then all runs that are still missing
    python -B results\official-session\session.py 16 NAME... the same, then these runs, to repeat failed or disturbed ones

Every call first checks under load that the processor runs at full speed (clock_probe.py). Every other step is an ordinary
run of the harness in bench\. This script adds five things:
- it holds the engine lock from the first step to the last
- it remembers in state.json what has been done, so a later call continues the same session
- it stops an engine that leaves less than 2 GiB of RAM free, because the OpenVINO build needs up to 17.1 GiB
- it leaves out a setup that fails the quality check
- after round 1 it decides by the plan's rule which setups go on, and writes the tables to round-1.md

A file named STOP in this folder ends the session after the current run.
"""
import contextlib
import ctypes
import datetime as dt
import io
import json
import shutil
import statistics
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench"))
import bench  # noqa: E402
import clock_probe  # noqa: E402
import compare  # noqa: E402
import report  # noqa: E402, the other script in this folder
import winsys  # noqa: E402

HERE = Path(__file__).resolve().parent
PLAN = "results/official-session.md"
BASELINE, PROCESSOR = "server-default", "server-cpu"
DRAFTED = ["server-igpu-dflash", "server-igpu-mtp45k-n3", "server-openvino-gpu-dflash"]
ROUND = [BASELINE, *DRAFTED, PROCESSOR]
ORDER = ROUND * 3 + [BASELINE]
CLOSE = 0.85  # "within 15%" in the rule for rounds 2 and 3, see choose()
RESERVE_MIB = 2048
NEEDED_MIB = {"server-openvino-gpu-dflash": 17557 + RESERVE_MIB}  # its measured peak, results\openvino-prep.md
NO_COOLING_S = 15  # the quality check measures no speed, so it need not wait for a cool laptop


class Stop(Exception):
    """Ends the session. A later call continues where it stopped."""


def say(text):
    print(f"{dt.datetime.now():%H:%M:%S} {text}", flush=True)


def load_state():
    path = HERE / "state.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"session": f"{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}", "quality": {}, "left_out": {}, "runs": []}


def save(state):
    (HERE / "state.json").write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")


stopped = {}  # {run ID: why guard_ram() stopped its engine}


def guard_ram():
    """Stops the engine before Windows runs out of RAM. The harness then records the run as failed."""
    class Server(bench.ENGINES["llama-server"]):
        running = None

        def launch(self, cmd):
            super().launch(cmd)
            Server.running = self

        def stop(self):
            Server.running = None
            return super().stop()

    def watch():
        while True:
            time.sleep(1)
            engine, free = Server.running, winsys.memory()["available_mib"]
            if engine and free < RESERVE_MIB:
                run_id = engine.log_path.name.removesuffix(".engine.log")
                stopped[run_id] = f"stopped by session.py, because only {free:.0f} MiB of RAM were free"
                say(stopped[run_id])
                Server.running = None
                engine.proc.kill()

    bench.ENGINES["llama-server"] = Server
    threading.Thread(target=watch, daemon=True).start()


def check_laptop():
    if winsys.laptop()["lid"] == "closed":
        raise Stop("the lid is closed")
    if not winsys.on_ac():
        raise Stop("the charger is not connected")
    if (HERE / "STOP").exists():
        raise Stop("a file named STOP asks for it")


def error(rec):
    """Why a run failed, or None. The harness cannot know that guard_ram() stopped it."""
    return stopped.get(rec["run_id"], rec["error"])


def lacks_ram(name):
    free = winsys.memory()["available_mib"]
    if free < NEEDED_MIB.get(name, 0):
        return f"only {free:.0f} MiB of RAM free, needs {NEEDED_MIB[name]}"


def quality(cfg, state):
    """10 questions for every drafting setup that has no verdict yet. First the reference on the processor, if there is none.

    These runs use other settings than the speed runs, so they get a session name of their own. Otherwise the harness would
    refuse to continue the speed session tonight."""
    session = f"{state['session']}-quality"

    def ask(name):
        check_laptop()
        return bench.execute(cfg, dict(bench.find_run(cfg, name), cooldown_limit_s=NO_COOLING_S), session, "quality", False, reference)

    raw, processor = bench.raw_folder(False), bench.find_run(cfg, PROCESSOR)
    sha = cfg["models"][processor["model"]]["sha256"]
    if not bench.find_reference(raw, sha):
        check_laptop()
        if not bench.record_reference(cfg, dict(processor, cooldown_limit_s=NO_COOLING_S), session):
            check_laptop()
            raise Stop("the reference for the quality check failed")
    reference = bench.find_reference(raw, sha)
    say(f"quality reference: {len(reference['counted'])} of 10 questions usable")
    for name in DRAFTED:
        if name in state["quality"] or name in state["left_out"]:
            continue
        why, found = lacks_ram(name), None
        if not why:
            rec = ask(name)
            check_laptop()  # a run that ended because of the lid or the charger says nothing about the setup
            found = rec["quality"] if rec["status"] == "ok" else None
            why = error(rec) if not found else "; ".join(f"{q}: {x}" for q, x in found["failed"].items())
            state["quality"][name] = {"run_id": rec["run_id"], "passed": found and found["passed"], "why": why}
        if why:
            state["left_out"][name] = why
        save(state)
        say(f"quality of {name}: " + (f"LEFT OUT, {why}" if why else "passed" if found["passed"] else "no verdict"))
    if any(q["passed"] is False for q in state["quality"].values()) and BASELINE not in state["quality"]:
        rec = ask(BASELINE)  # is drafting the cause, or does the plain setup fail as well?
        state["quality"][BASELINE] = {"run_id": rec["run_id"], "passed": (rec.get("quality") or {}).get("passed"), "why": error(rec)}
        save(state)


def measure(cfg, state, n, name):
    """One speed run. Returns True if it worked. n is its number in the plan, or None for a repeated one."""
    check_laptop()
    why = lacks_ram(name)
    if why:
        say(f"run {n}, {name}: skipped, {why}")
        state["runs"].append({"n": n, "name": name, "run_id": None, "status": "skipped", "error": why})
        return save(state)
    say(f"run {n}, {name}")
    rec = bench.execute(cfg, bench.find_run(cfg, name), state["session"])
    if rec["status"] != "ok":
        check_laptop()  # then this run does not count as done, and the next call repeats it
    state["runs"].append({"n": n, "name": name, "run_id": rec["run_id"], "status": rec["status"], "error": error(rec)})
    save(state)
    say(f"run {n}, {name}: {rec['status']}" + (f", {error(rec)}" if error(rec) else ""))
    return rec["status"] == "ok"


def choose(state):
    """{setup: (goes on after round 1?, reason)}. This rule was fixed on 24 December, before any result:
    the baseline always goes on. A drafting setup does if its median speedup over the 20 prompts is within 15% of the best
    drafting setup, or if it is the fastest of all setups for at least one prompt type (median of its four prompts). The
    processor does if its median speed is at most 15% below that of the baseline."""
    mid, out = statistics.median, {}
    worked = [name for name in ROUND[1:] if any(r["name"] == name and r["status"] == "ok" for r in state["runs"])]
    rows = {name: compare.compare(bench.raw_folder(False), BASELINE, name, state["session"])["metrics"]["gen_tps"]["rows"]
            for name in worked}
    speedup = {name: mid(x["ratio"] for x in rows[name]) for name in worked}
    best = max((speedup[name] for name in DRAFTED if name in worked), default=0)
    first = {}  # {setup: the types for which it was the fastest}
    for kind in compare.TYPES:
        by_setup = {BASELINE: 1.0, **{name: mid(x["ratio"] for x in rows[name] if compare.type_of(x["test"]) == kind) for name in worked}}
        first.setdefault(max(by_setup, key=by_setup.get), []).append(kind)
    for name in ROUND[1:]:
        if name in state["left_out"]:
            continue
        if name not in worked:
            out[name] = False, "it has no successful run in round 1"
        elif name == PROCESSOR:
            own, base = (mid(x[side][0] for x in rows[name]) for side in "ba")
            out[name] = own >= CLOSE * base, f"{own:.2f} tok/s at the median, {own / base - 1:+.0%} against the baseline's {base:.2f}"
        else:
            out[name] = (speedup[name] >= CLOSE * best or name in first,
                         f"{speedup[name]:.2f}x at the median, the best drafting setup {best:.2f}x; "
                         f"fastest of all for {', '.join(first.get(name, [])) or 'no type'}")
    return out


def write_report(name):
    """The tables, as a file. They are made between two runs, so that nobody has to do it while an engine is timed."""
    text = io.StringIO()
    try:
        with contextlib.redirect_stdout(text):
            report.tables()
    except Exception as e:  # tables can be made again later, a session cannot
        text.write(f"\nThe report failed: {e!r}\n")
        say(f"the report failed: {e!r}")
    (HERE / name).write_text(text.getvalue(), encoding="utf-8", newline="\n")


def runs(cfg, state, until, extra):
    failures = 0
    for n, name in [*enumerate(ORDER[:until], 1), *((None, name) for name in extra)]:
        done = n and any(r["n"] == n for r in state["runs"])
        goes_on = n is None or n <= len(ROUND) or state["after_round_1"].get(name, [True])[0]
        if done or name in state["left_out"] or not goes_on:
            continue
        worked = measure(cfg, state, n, name)
        if n == len(ROUND):
            state["after_round_1"] = choose(state)
            save(state)
            write_report("round-1.md")
        if n:
            (HERE / f"run-{n:02}.done").touch()
        failures = 0 if worked else failures + 1
        if not worked and name == BASELINE:
            raise Stop("the baseline failed")
        if failures == 2:
            raise Stop("two runs in a row failed")


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    until, extra = int(argv[0]), argv[1:]
    cfg, state = bench.load_config(), load_state()
    unknown = [name for name in extra if name not in ORDER]
    if unknown or not 0 <= until <= len(ORDER):
        say(f"not started: unknown runs {unknown}, or a number that is not between 0 and {len(ORDER)}")
        return 3
    setups = [bench.find_run(cfg, name) for name in dict.fromkeys(ORDER)]
    problem = state["runs"] and bench.join_problem(cfg, setups, state["session"], bench.raw_folder(False), False)
    if problem:
        say(f"not started: {problem}")
        return 3
    guard_ram()
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # no sleep while this process runs; changes no setting
    bench.WORK.mkdir(exist_ok=True)
    try:
        with bench.engine_lock("OFFICIAL SPEED SESSION, please keep the laptop quiet (results\\official-session.md)"):
            plans = bench.raw_folder(False) / "plans"
            plans.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / PLAN, plans / f"{dt.datetime.now():%Y%m%d-%H%M%S}_official-session.md")
            save(state)
            check_laptop()
            clock = clock_probe.probe()  # 0 full speed, 1 held at a very low clock, 2 no reading
            if clock:
                raise Stop("the processor is held at a very low clock" if clock == 1 else "the clock probe gave no reading")
            quality(cfg, state)
            (HERE / "quality.done").touch()
            runs(cfg, state, until, extra)
            write_report("all-runs.md")
    except (Stop, bench.RunError) as e:
        say(f"STOPPED: {e}")
        return 1
    say(f"finished, up to run {until}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
