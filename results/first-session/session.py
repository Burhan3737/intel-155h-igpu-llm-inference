r"""The first session with an open lid: steps a to e of results\first-session.md. Written on 2026-12-24.

    python -B results\first-session\session.py [steps]      for example "a b c"; without steps, all of them

It holds engines\IN-USE.txt while it runs. Every 5 seconds log.csv gets one line: step, lid, user presence, chip power,
clocks, temperatures, and how much of the processor other programs use (without their names). Steps a and c run the
tested harness in bench\. The others call llama-bench directly, with the harness's start rule and clock guard.

It stops if the lid closes, the charger is unplugged, or the processor is held at a very low clock. It changes no
setting, closes no program and never overwrites a file.
"""
import csv
import ctypes as C
import datetime as dt
import json
import shutil
import subprocess
import sys
import threading
import time
import uuid
from ctypes import wintypes as W
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bench"))
sys.path.append(str(ROOT / "bench-next"))  # only for gpu_sensors, which bench\ does not have yet
import bench  # noqa: E402
import gpu_sensors  # noqa: E402
import watched_run  # noqa: E402
import winsys  # noqa: E402

OUT = Path(__file__).resolve().parent
LOCK = ROOT / "engines" / "IN-USE.txt"
PLANS = ROOT / "results" / "raw" / "plans"
PREDICTIONS = ("experiments/LEDGER.md", "experiments/PLAN.md", "results/first-session.md")
HARNESS = "b99fc216"  # the SHA-256 of the bench.py that this session was checked with starts like this
MAIN = "models/gguf/Qwen3.5-9B-Q4_K_M.gguf"
COPY = "models/gguf/Qwen3.5-9B-Q4_K_M-table-q2k.gguf"

EVERY_S = 5.0
COOLING_LIMIT_S = 900  # then a run starts anyway and is recorded as warm or busy
SIZES = [1, 2, 4, 8, 9, 16, 32, 33]
GPU, CPU = ["-dev", "Vulkan0", "-ngl", "99"], ["-dev", "none"]
RULE = {"TZS0": 52, "TZS1": 45}         # the start rule for every comparison
RULE_CPU_T1 = {"TZS0": 61, "TZS1": 49}  # as warm as the start of a CPU run that then held 6.1-6.2 tok/s


class Stop(Exception):
    pass


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def say(text):
    print(f"{dt.datetime.now():%H:%M:%S} {text}", flush=True)


# ---------------------------------------------------------------- lid and presence, as Windows reports them

class _Setting(C.Structure):  # POWERBROADCAST_SETTING
    _fields_ = [("guid", C.c_ubyte * 16), ("length", W.DWORD), ("value", W.DWORD)]


_Callback = C.WINFUNCTYPE(W.ULONG, C.c_void_p, W.ULONG, C.POINTER(_Setting))


class _Subscription(C.Structure):  # DEVICE_NOTIFY_SUBSCRIBE_PARAMETERS
    _fields_ = [("callback", _Callback), ("context", C.c_void_p)]


class Laptop:
    """Lid and user presence. Windows reports both at once, and again after every change."""
    SETTINGS = {"ba3e0f4d-b817-4094-a2d1-d56379e6a0f3": ("lid", {0: "closed", 1: "open"}),
                "3c0f4548-c03f-4c4d-b9f2-237ede686376": ("user", {0: "present", 2: "away"})}

    def __init__(self):
        self.now, self.changes, self.handles = {"lid": "?", "user": "?"}, [], []
        self.subscription = _Subscription(_Callback(self._changed), None)  # must stay alive while registered
        register = winsys.powrprof.PowerSettingRegisterNotification
        register.argtypes = [C.c_void_p, W.DWORD, C.c_void_p, C.c_void_p]
        for guid in self.SETTINGS:
            key, handle = (C.c_ubyte * 16)(*uuid.UUID(guid).bytes_le), C.c_void_p()
            if register(key, 2, C.byref(self.subscription), C.byref(handle)) == 0:
                self.handles.append(handle)
        time.sleep(0.5)

    def _changed(self, context, kind, setting):
        name, names = self.SETTINGS.get(str(uuid.UUID(bytes_le=bytes(setting[0].guid))), (None, {}))
        if name:
            self.now[name] = names.get(setting[0].value, str(setting[0].value))
            self.changes.append({"time": now(), name: self.now[name]})
        return 0

    def close(self):
        for handle in self.handles:
            winsys.powrprof.PowerSettingUnregisterNotification(handle)
        self.handles = []


# ---------------------------------------------------------------- the log

class Log(threading.Thread):
    COLUMNS = ["time", "step", "lid", "user", "chip_w", "cores_w", "gpu_w", "gpu_mhz", "gpu_allowed_mhz", "gpu_limited_by",
               "gpu_busy_pct", "p_core_mhz", "e_core_mhz", "busy_cores", "tzs0_c", "tzs1_c", "charger", "battery_mw",
               "others_cpu_pct", "defender_cpu_pct", "free_ram_mib"]

    def __init__(self, session, path):
        super().__init__(daemon=True)
        self.session, self.path, self.halt = session, path, threading.Event()
        self.cost, self.problems = {}, []

    def run(self):
        gpu_sensors.INTERVAL_S, gpu_sensors.STALE_S = EVERY_S, 2.5 * EVERY_S  # power is averaged over these 5 seconds
        sensors, counters, cores = gpu_sensors.GpuSensors(), winsys.Counters(), bench.os.cpu_count()
        before, t_before, begin, n = watched_run.processes(), time.perf_counter(), time.monotonic(), 0
        with open(self.path, "x", newline="", encoding="utf-8") as f:
            out = csv.writer(f)
            out.writerow(self.COLUMNS)
            while not self.halt.wait(EVERY_S):
                try:
                    if self.session.laptop.now["lid"] == "closed":
                        self.session.stop("the lid was closed")
                    after, t = watched_run.processes(), time.perf_counter()
                    own, others, defender = watched_run.own_pids(after), 0.0, 0.0
                    for pid, (name, _, used) in after.items():
                        if pid and pid not in own:
                            old = before.get(pid)
                            share = (used - (old[2] if old and old[0] == name else 0.0)) / ((t - t_before) * cores) * 100
                            others += share
                            defender += share if name.lower() in watched_run.DEFENDER else 0.0
                    before, t_before = after, t
                    g, c = sensors.read(), counters.read()
                    clocks, zones = c.get("clock_mhz", {}), c.get("thermal_c", {})
                    out.writerow([now(), self.session.step, self.session.laptop.now["lid"], self.session.laptop.now["user"],
                                  g.get("package_w"), g.get("cores_w"), g.get("gpu_w"), g.get("gpu_mhz"),
                                  g.get("gpu_allowed_mhz"), " + ".join(g.get("gpu_limited_by", [])), g.get("gpu_busy_pct"),
                                  clocks.get("P"), clocks.get("E"), c.get("busy_cores"), zones.get("TZS0"), zones.get("TZS1"),
                                  int(winsys.on_ac()), winsys.battery().get("battery_mw"), round(others, 2),
                                  round(defender, 2), winsys.memory()["available_mib"]])
                    f.flush()
                    n += 1
                    self.cost = {"cpu_ms_per_line": round(1e3 * time.thread_time() / n, 1), "sensors": sensors.cost,
                                 "pct_of_one_core": round(100 * time.thread_time() / (time.monotonic() - begin), 3)}
                except Exception as e:  # the log must never break a measurement, but must not hide a problem
                    self.problems.append(f"{now()} {e!r}")
        self.problems += [f"{k}: {v}" for k, v in sensors.problems.items()]
        sensors.close()
        counters.close()


# ---------------------------------------------------------------- the steps

class Session:
    def __init__(self):
        self.cfg, self.laptop, self.step, self.abort, self.reason = bench.load_config(), Laptop(), "start", None, None
        self.clean = bench.Sanitizer()

    def stop(self, reason):
        """Called by the log thread. Ends what is running; the main thread then notices the reason."""
        self.reason = self.reason or reason
        abort = self.abort
        if abort:
            abort()

    def check(self):
        if self.reason:
            raise Stop(self.reason)

    def child(self, *args):
        """Runs one of the harness's scripts and returns its exit code. Ending it also ends its engine."""
        self.check()
        p = subprocess.Popen([sys.executable, "-B", *args], cwd=ROOT)
        self.abort = p.kill
        code = p.wait()
        self.abort = None
        self.check()
        return code

    def bench(self, name, args, rule=None, env=None):
        """One direct call of llama-bench. Saves the result of every repetition, one sample per second, and the engine's log."""
        self.check()
        run = dict(self.cfg["runs"]["bench-gpu"], name=name, env=env or {}, cooldown_limit_s=COOLING_LIMIT_S)
        start = bench.cool_down(dict(run, start_temp_c=rule)) if rule else None
        self.check()
        if start:
            say(f"{name}: starting at {bench.degrees(start['thermal_c'])} after {start['waited_s']:.0f} s"
                + (", still warm" if start["warm"] else "") + (", processor busy" if start["busy"] else ""))
        else:
            say(f"{name}: starting at once, without cooling")
        args = [str(a) for a in ([] if "-m" in args else ["-m", MAIN]) + args + ["--delay", 0, "-o", "jsonl", "--offline", "-v"]]
        engine = bench.LlamaBench(self.cfg, run, None, None, f"{name}-{int(time.time())}")
        rec = {"name": name, "error": None, "started": now(), "start": start, "env": run["env"], "args": args}
        engine.launch([engine.exe("llama-bench.exe"), *args])
        sampler, rec["t0"] = winsys.Sampler(engine.proc), dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
        sampler.start()
        self.abort = engine.proc.kill
        try:
            rec["modules"] = engine.wait(sampler)
        except bench.RunError as e:
            rec["error"] = str(e)
        finally:
            self.abort = None
            sampler.stop()
            left = engine.stop()
            rec.update(finished=now(), samples=sampler.rows, sampler_errors=sampler.errors, memory=engine.peak,
                       longest_low_clock_s=winsys.low_clock_seconds(sampler.rows),
                       buffers_mib=bench.model_buffers(engine.log_text()), log_facts=bench.log_facts(engine.log_text()),
                       rows=[json.loads(x) for x in engine.out_path.read_text("utf-8", "replace").splitlines() if x.startswith("{")])
            stem = f"{dt.datetime.now():%H%M%S}_{name}"
            with open(OUT / f"{stem}.json", "x", encoding="utf-8", newline="\n") as f:
                json.dump(self.clean(rec), f, indent=1, ensure_ascii=False)
            with open(OUT / f"{stem}.engine.log", "x", encoding="utf-8", newline="\n") as f:
                f.write(self.clean(engine.log_text()))
            for p in (engine.log_path, engine.out_path):
                bench.remove(p)
        self.check()
        if left:
            raise Stop(f"engine processes still running: {left}")
        if rec["error"]:
            raise Stop(f"{name}: {rec['error']}")
        say(f"{name}: done, {len(rec['rows'])} results, {stem}.json")

    def a(self):
        code = self.child("bench/clock_probe.py")
        if code:
            raise Stop("the probe says CLAMPED" if code == 1 else f"the probe gave no reading (exit code {code})")

    def b(self):
        sizes = ",".join(map(str, SIZES + SIZES[::-1]))  # up, then down: warming up cannot look like an effect of size
        self.bench("t1-gpu", [*GPU, "-p", sizes, "-n", 0, "-r", 20], RULE)
        self.bench("t1-cpu", [*CPU, "-p", sizes, "-n", 0, "-r", 12], RULE_CPU_T1)

    def c(self):
        code = self.child("bench/bench.py", "run", "server-default", "server-igpu-dflash", "--set", "short", "--rerun-first",
                          "--cooldown-limit", str(COOLING_LIMIT_S))
        if code:
            raise Stop("the harness reported a failed run")

    def d(self):
        if not (ROOT / COPY).is_file():
            return say("step d skipped: there is no copy with a 2-bit word table")
        models = [x for m in [MAIN, COPY] * 4 + [MAIN] for x in ("-m", m)]  # every copy stands between two originals
        self.bench("word-table", [*models, *GPU, "-p", 0, "-n", 64, "-r", 2], RULE)

    def e(self):
        self.bench("hot-passes", [*GPU, "-p", ",".join(["1,4,8"] * 5), "-n", 0, "-r", 300])
        self.bench("hot-one-token-other-program", [*GPU, "-p", 1, "-n", 0, "-r", 300], env={"GGML_VK_FORCE_MMVQ": "1"})
        self.bench("hot-one-token-default", [*GPU, "-p", 1, "-n", 0, "-r", 300])


def not_ready(session):
    if LOCK.exists():
        return f"the engine lock is taken: {LOCK.read_text('utf-8', 'replace').strip()}"
    busy = sorted({name for name, *_ in watched_run.processes().values() if name.lower().startswith("llama-")})
    if busy:
        return f"still running: {', '.join(busy)}"
    if not bench.sha256_file(bench.BENCH / "bench.py").startswith(HARNESS):
        return "bench\\bench.py is not the version this session was checked with"
    if session.laptop.now["lid"] != "open":
        return f"the lid is {session.laptop.now['lid']}"
    return None if winsys.on_ac() else "the charger is not connected"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    steps, session, code = sys.argv[1:] or list("abcde"), Session(), 0
    problem = not_ready(session)
    if problem:
        say(f"not started: {problem}")
        return 3
    mark = f"First session with an open lid, steps {' '.join(steps)} (results\\first-session.md), started {now()}"
    with open(LOCK, "x", encoding="utf-8") as f:
        f.write(mark + "\n")
    C.windll.kernel32.SetThreadExecutionState(0x80000001)  # no sleep while this process runs; changes no setting
    stamp = f"{dt.datetime.now():%Y%m%d-%H%M%S}"
    log, record = Log(session, OUT / f"{stamp}_log.csv"), {"mark": mark, "steps": []}
    try:
        PLANS.mkdir(parents=True, exist_ok=True)
        record["plans_sha256"] = {p: bench.sha256_file(ROOT / p) for p in PREDICTIONS}
        for p in PREDICTIONS:
            shutil.copyfile(ROOT / p, PLANS / f"{stamp}_{Path(p).name}")
        bench.WORK.mkdir(exist_ok=True)
        log.start()
        record["models_sha256"] = {m: bench.sha256_file(ROOT / m) for m in (MAIN, COPY) if (ROOT / m).is_file()}
        if record["models_sha256"][MAIN] != session.cfg["models"]["main"]["sha256"]:
            raise Stop("the model file has changed")
        for name in steps:
            session.step = name
            say(f"---- step {name}")
            record["steps"].append({"step": name, "started": now()})
            getattr(session, name)()
            record["steps"][-1]["finished"] = now()
            (OUT / f"{stamp}_step-{name}.done").touch()
    except (Stop, bench.RunError) as e:
        record["stopped"], code = str(e), 1
        say(f"STOPPED in step {session.step}: {e}")
    finally:
        log.halt.set()
        if log.is_alive():
            log.join(15)
        record.update(finished=now(), changes=session.laptop.changes, log_cost=log.cost, log_problems=log.problems)
        session.laptop.close()
        with open(OUT / f"{stamp}_session.json", "x", encoding="utf-8", newline="\n") as f:
            json.dump(session.clean(record), f, indent=1, ensure_ascii=False)
        if LOCK.exists() and LOCK.read_text("utf-8").strip() == mark:
            LOCK.unlink()
        say(f"end of the session; lid and presence: {session.laptop.changes}; cost of the log: {log.cost}; problems: {log.problems}")
    return code


if __name__ == "__main__":
    sys.exit(main())
