r"""Does the heat of the chip slow the RAM (E108)? Does less heat bring its speed back (E110, E118)? Predictions and limits: experiments\LEDGER.md

    python -B research\heat_test.py check          judges made-up logs, without an engine. Has to pass before the first run. Half a minute
    python -B research\heat_test.py chip           E108, on a laptop that is still warm from other runs: 48 to 60 minutes
    python -B research\heat_test.py chip-long      E108 with a longer last phase with heat, to see how far the RAM can fall: 58 to 70 minutes
    python -B research\heat_test.py host           E110, by hand, only after E108: two power modes of Windows, 64 to 77 minutes
    python -B research\heat_test.py cores          E110, second part: the engine on the two low-power cores, 40 to 52 minutes
    python -B research\heat_test.py efficiency     E110, only the power mode "Best power efficiency": 40 to 52 minutes
    python -B research\heat_test.py graphics-plan  E118, needs the approval of the laptop's owner, see below. 5 minutes, or 66 to 79
    python -B research\heat_test.py lenovo         E154, by hand: Lenovo's mode "Extreme Performance" against "automatic". Somebody has to press Fn+Q
                                                   twice, when the program asks for it. 40 to 58 minutes
    python -B research\heat_test.py clock-info     what the graphics driver says about its clock. It only reads. A few seconds
    python -B research\heat_test.py chip 0.1       a rehearsal: each phase takes a tenth of its time, and the verdict means nothing. 8 minutes
    python -B research\heat_test.py stop           ends a running test within seconds, from another window
    python -B research\heat_test.py show FOLDER    judges a saved run once more

An engine writes one answer after the other, with its settings from bench\config.toml and four of the project's own tuning prompts. The fifth, the
summary, is left out: in E047, the rounds of DFlash were 10-13% shorter with summaries, probably because the RAM rests while their long prompts are
read. chip adds heat from the processor: programs that only calculate, with so little data that it stays in the small cache of their core.

host, cores and graphics-plan change one setting at a time. The RAM follows a change of heat only slowly, so each phase takes 12 minutes. By the
models A and B in results\heat\budget.md, its last 3 minutes then show 87 or 64% of the effect, and after 6 minutes it would be 51 or 29%. A setting
that ends between noise and limit is called open for this reason. The energy-saving mode of Windows for the engine was dropped: it acts on the same
2 to 3 W of the processor cores as the low-power cores, and saves less. If a test ends early, a setting still gets its verdict if the phase after it
was over.

graphics-plan sets "Intel(R) Graphics Power Plan", a power setting of Windows, to "Maximum Battery Life". It only starts with the additional argument
--approved, which says that the owner of the laptop has allowed it. First comes a look of 2 minutes: if the graphics clock stays within 3%, it ends
with "changes nothing". Before the first change, the old values go into a file.

clock (E116) has ended: Intel's driver does not let programs control the clock of this graphics unit, see clock-info. Its code stays, but locked.

Lenovo's own mode, which may decide about the fan, is only read: at the start, in the middle of each phase and at the end. Everything goes into
results\heat\<date>-<time>\: ram.csv.gz as from ram_clock.py, rounds.csv.gz with a line per token (with a helper: per round), sensors.csv.gz with a
line per second, run.json and summary.md. GB/s means read and written together, by all programs.

It needs an open lid, the charger, 13,500 MiB of free RAM and no other engine. It does not run between 3:25 and 4:20, because Windows may scan for
viruses then, and it holds the engine lock. However it ends, its programs end with it, and every setting goes back to what it was: the power mode to
"Balanced", the other power setting to its old values, the graphics clock to its normal range. If it was killed in such a phase, its next start or
"stop" does that, so run "stop" before anything else is timed. This is a diagnosis: no speed from it is a result.
"""
import contextlib
import ctypes as C
import datetime as dt
import gzip
import http.client
import itertools
import json
import mmap
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import winreg
from ctypes import wintypes as W
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "research"), str(ROOT / "bench")]
import bench  # noqa: E402
import gpu_sensors  # noqa: E402
import winsys  # noqa: E402
import ram_clock  # noqa: E402
from ram_rules import HIGH, LEVEL, LOW, MANY, share, slow  # noqa: E402

CLOCK_APPROVED = False  # "clock" changes a setting of the graphics driver. Only the owner of the laptop can allow that, and then changes this by hand
NAME, OUT = "heat_test.py", ROOT / "results" / "heat"
STOP, CHANGED, LIMITED = OUT / "STOP", OUT / "POWER-MODE-IS-CHANGED", OUT / "GRAPHICS-CLOCK-IS-LIMITED"
PLAN = OUT / "GRAPHICS-PLAN-IS-CHANGED"  # holds the old values, so that they can come back even after a crash
MINUTES, FREE_MIB, SCAN = 84, 13500, (dt.time(3, 25), dt.time(4, 20))
MODES = ("Best performance", "Best power efficiency")  # power modes of Windows. It has to be "Balanced" before and after
GRAPHICS = "44f3beca-a7c0-460e-9df2-bb8b99e0cba6", "3619c3f2-afb2-4afc-b0e9-e7fef372de36"  # "Intel(R) Graphics Power Plan": its group and itself
BATTERY_LIFE, SAME_CLOCK = 0, 0.03  # "Maximum Battery Life" (1 is "Balanced", 2 "Maximum Performance"). Clocks within 3% count as the same
# Lenovo's own modes, by two numbers in the registry. What they mean comes from the code of a public tool, not from Lenovo
LENOVO = {(2, 0): "automatic", (1, 1): "Battery Saving", (1, 3): "Extreme Performance"}
# Test: its setup, what it writes in one step, and its phases: name, minutes, and watts, the setting, or the highest clock in MHz
TESTS = {
    "chip": ("server-default", "token", [("as it is", 6, None), ("6 W more", 10, 6), ("without", 8, None), ("12 W more", 10, 12), ("without", 8, None)]),
    # Only 10 W, because this laptop holds the chip at 28 W. With 12 W more it would get there, and the graphics unit might have to slow down
    "chip-long": ("server-default", "token", [("as it is", 6, None), ("6 W more", 10, 6), ("without", 8, None), ("10 W more", 20, 10),
                                              ("without", 8, None)]),
    "host": ("server-igpu-dflux", "round", [
        ("as it is", 12, None), ('power mode "Best power efficiency"', 12, MODES[1]), ("as it is", 12, None),
        ('power mode "Best performance"', 12, MODES[0]), ("as it is", 12, None)]),
    "cores": ("server-igpu-dflux", "round", [("as it is", 12, None), ("engine on the low-power cores", 12, "cores"), ("as it is", 12, None)]),
    # The only setting that passed the short look of 27 December 2026
    "efficiency": ("server-igpu-dflux", "round", [
        ("as it is", 12, None), ('power mode "Best power efficiency"', 12, MODES[1]), ("as it is", 12, None)]),
    "graphics-plan": ("server-igpu-dflux", "round", [
        ("as it is", 12, None), ('"Maximum Battery Life"', 12, "battery life"), ("as it is", 12, None),
        ('"Maximum Battery Life" again', 12, "battery life"), ("as it is", 12, None)]),
    # Programs cannot change this mode, so somebody presses Fn+Q. It begins with the mode that is tested, and judge_lenovo() turns the comparison around
    "lenovo": ("server-igpu-dflux", "round", [("Extreme Performance", 12, None), ("automatic", 12, "automatic"), ("Extreme Performance again", 12, None)]),
    "clock": ("server-igpu-dflux", "round", [("as it is", 6, None), ("at most 1,400 MHz", 6, 1400), ("as it is", 6, None), ("at most 1,000 MHz", 6, 1000),
                                             ("as it is", 6, None)])}
CHIP = "chip", "chip-long"
LENOVO_MINUTES, PRESS_S = 58, 240  # the longest run of "lenovo", and how long it waits for somebody to press Fn+Q
FREE_MHZ = 1500  # with a higher clock than this, the graphics unit has no limit from "clock"
WARM_PCT, WARM_S = 30, (120, 720)  # the phases begin with so many slow readings in the last 2 minutes, or after 12 minutes at the latest
LAST_S = 180  # of each phase count
SPANS = {"first 10 s": (0, 10), "first 30 s": (0, 30), "minute 2": (60, 120)}
# GB/s that the RAM allows server-default: a - b x the watts of the chip, smoothed over so many seconds, but at least so much
MODELS = {"A": (44.39, 1.0101, 320, 20.9), "B": (37.73, 0.6942, 538, 0),  # from results\heat\budget.md
          "two steps": (39.4, 0.776, 497, 17.3)}  # thought of after a look at the log of E047, so only new runs can test it
FULL = 33.3  # GB/s of server-default as long as nothing limits the RAM
# s until a third of the way is left after a change of heat with DFlux. The models have 320 and 538 s, but a faster RAM makes the chip draw a little
# more, so the change ends earlier
FOLLOWS = {"A": 255, "B": 458}
CORES = (*range(2, 10), 18, 16)  # where the heat is made: the eight efficient cores, then two of the six fast ones
LOW_POWER, ALL = 0x300000, (1 << os.cpu_count()) - 1
SENSORS = ("time", "chip_w", "cores_w", "gpu_w", "gpu_mhz", "tzs0_c", "tzs1_c")
AHEAD = time.time() - time.perf_counter()  # only perf_counter() can tell two rounds apart: time() moves in steps of 16 ms here
NAN = float("nan")


class Ended(Exception):
    """Why a test ended before its time, or did not start."""


# ---------------------------------------------------------------- settings of Windows and of the graphics driver

k32 = C.WinDLL("kernel32", use_last_error=True)
k32.GetCurrentProcess.restype = k32.GetCurrentThread.restype = W.HANDLE
k32.SetProcessAffinityMask.argtypes = k32.SetThreadAffinityMask.argtypes = [W.HANDLE, C.c_size_t]
k32.SetProcessInformation.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]
k32.SetPriorityClass.argtypes = [W.HANDLE, W.DWORD]


def worked(ok, what):
    if not ok:
        raise Ended(f"{what} failed: {C.WinError(C.get_last_error())}")


def energy_saving(process, on):
    """The energy-saving mode of Windows for one program: True, False, or None to leave it to Windows."""
    state = (W.DWORD * 3)(1, on is not None, bool(on))  # version, whether it is decided here, and how
    worked(k32.SetProcessInformation(process, 4, state, C.sizeof(state)), "the energy-saving mode")


def power_mode(name):
    """Sets the power mode of Windows. While it is not "Balanced", a file says so."""
    guid = next(g for g, n in winsys.POWER_MODES.items() if n.startswith(name))
    CHANGED.touch()
    code = winsys.powrprof.PowerSetActiveOverlayScheme(C.byref((C.c_ubyte * 16)(*uuid.UUID(guid).bytes_le)))
    time.sleep(1)
    if code or winsys.power()["windows_power_mode"]["guid"] != guid:
        raise Ended(f"Windows did not switch to the power mode {name}")
    if name == "Balanced":
        CHANGED.unlink()


def lenovo_mode():
    """Lenovo's own mode. It is only read, and a failure must never end a run."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\LITSSVC\LNBITS\IC\MMC") as key:
            numbers = tuple(int(winreg.QueryValueEx(key, name)[0]) for name in ("AutomaticModeSetting", "CurrentSetting"))
        return LENOVO.get(numbers) or "unknown ({}, {})".format(*numbers)
    except Exception:
        return "not readable"


class Properties(C.Structure):  # zes_freq_properties_t in Intel's zes_api.h
    _fields_ = [("stype", C.c_int), ("next", C.c_void_p), ("type", C.c_int), ("on_part", C.c_ubyte), ("part", C.c_uint32),
                ("can_control", C.c_ubyte), ("events", C.c_ubyte), ("low", C.c_double), ("high", C.c_double)]


class Range(C.Structure):  # zes_freq_range_t
    _fields_ = [("low", C.c_double), ("high", C.c_double)]


class GraphicsClock:
    """The clock of the graphics unit in MHz, through Intel's driver. Only set() changes something. While the clock is limited, a file says so."""
    file = LIMITED

    def __init__(self):
        self.driver = gpu_sensors._Driver()
        self.unit = self.driver.entry("zesDeviceEnumFrequencyDomains", "zesFrequencyGetProperties", 0x9)

    def call(self, name, data):
        gpu_sensors._call(self.driver.lib, name, self.unit, C.byref(data))
        return data

    def properties(self):
        return self.call("zesFrequencyGetProperties", Properties(stype=0x9))

    def range(self):
        return self.call("zesFrequencyGetRange", Range())

    def set(self, low, high):
        self.call("zesFrequencySetRange", Range(low, high))
        time.sleep(0.5)

    def limit(self, mhz):
        p = self.properties()
        if not p.can_control:  # by Intel's guide, nobody may set a range then
            raise OSError("it reports that programs cannot control the clock")
        if 0 <= (high := self.range().high) <= FREE_MHZ:
            raise OSError(f"it already allows no more than {high:.0f} MHz")
        self.file.touch()
        self.set(p.low, mhz)
        if abs(self.range().high - mhz) > 50:
            raise OSError(f"it still allows {self.range().high:.0f} MHz")

    def free(self):
        p = self.properties()
        for low, high in ((-1, -1), (p.low, p.high)):  # as Intel documents it, and if that is not enough, the lowest and the highest clock
            with contextlib.suppress(OSError):  # a driver that has refused the limit refuses this as well
                self.set(low, high)
            if not 0 <= self.range().high <= FREE_MHZ:  # a negative number means that there is no limit
                return self.file.unlink(missing_ok=True)
        raise OSError(f"it allows no more than {self.range().high:.0f} MHz")


def limit_clock(mhz):
    try:
        GraphicsClock().limit(mhz)
    except OSError as e:
        raise Ended(f"Intel's graphics driver did not limit the clock to {mhz:,} MHz, so this test is not possible here: {e}")


def powercfg(option, *args):
    """Runs this program of Windows and returns what it prints. The check puts a stand-in in its place."""
    program = Path(os.environ["SystemRoot"]) / "System32" / "powercfg.exe"
    try:
        done = subprocess.run([program, option, *map(str, args)], capture_output=True, text=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Ended(f"powercfg {option} failed: {e!r}")
    if done.returncode:
        raise Ended(f"powercfg {option} failed: {' '.join((done.stderr or done.stdout).split())}")
    return done.stdout


def graphics_plan(scheme="SCHEME_CURRENT"):
    """Windows' power setting for the graphics unit in this power plan, for the charger and for the battery. It only reads."""
    text = powercfg("/qh", scheme, *GRAPHICS)
    name, numbers = re.search(r"\b[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", text, re.I), re.findall(r"\b0x([0-9a-f]{8})\b", text, re.I)
    if not name or len(numbers) != 2:
        raise Ended("the power setting for the graphics unit cannot be read")
    return {"scheme": name[0], "charger": int(numbers[0], 16), "battery": int(numbers[1], 16)}


def change_plan():
    """Sets "Maximum Battery Life" for the time on the charger. The old values are on the disk before anything changes."""
    old, new = graphics_plan(), PLAN.with_suffix(".new")
    if PLAN.exists() or old["charger"] == BATTERY_LIFE:
        raise Ended('the power setting for the graphics unit is "Maximum Battery Life" already')
    with open(new, "w", encoding="utf-8") as f:
        f.write(json.dumps(old))
        f.flush()
        os.fsync(f.fileno())
    new.replace(PLAN)  # so this file never exists without its content
    powercfg("/setacvalueindex", old["scheme"], *GRAPHICS, BATTERY_LIFE)
    powercfg("/setactive", "SCHEME_CURRENT")  # only this lets a new value count
    if graphics_plan(old["scheme"]) != old | {"charger": BATTERY_LIFE}:
        raise Ended("Windows did not change the power setting for the graphics unit")


def restore_plan():
    """Brings the old values back and reads them again. Only if they are right, the file with them goes."""
    old = json.loads(PLAN.read_text(encoding="utf-8"))
    for option, source in (("/setacvalueindex", "charger"), ("/setdcvalueindex", "battery")):
        if graphics_plan(old["scheme"])[source] != old[source]:
            powercfg(option, old["scheme"], *GRAPHICS, old[source])
    powercfg("/setactive", "SCHEME_CURRENT")
    if (now := graphics_plan(old["scheme"])) != old:
        raise Ended(f"the power setting for the graphics unit is {now} instead of {old}")
    PLAN.unlink()


def clock_info():
    """What Intel's driver says about the clock of the graphics unit. It only reads."""
    clock = GraphicsClock()
    p, now = clock.properties(), clock.driver.clock()
    print(f"Can programs control the clock (canControl)? {'Yes' if p.can_control else 'No, so the test clock is not possible'}\n"
          f"Lowest and highest clock: {p.low:.0f} and {p.high:.0f} MHz\n"
          f"Clock at the moment: {now.get('gpu_mhz', '?')} MHz of {now.get('gpu_allowed_mhz', '?')} allowed. An idle graphics unit runs slowly\n"
          f"Reason for a limit: {', '.join(now['gpu_limited_by']) or 'none'}")
    try:
        now = clock.range()
        print(f"Range at the moment: {now.low:.0f} to {now.high:.0f} MHz. A negative number means that there is no limit")
    except OSError as e:
        print(f"Range at the moment: unknown, {e}")
    print("Nothing was changed")


def repair():
    """Takes back what a test has changed, if anything. If one part of it fails, the others still go back."""
    failed = []
    for file, undo, done, advice in (
            (LIMITED, lambda: GraphicsClock().free(), "The graphics clock has its normal range again.",
             "The graphics clock may still be limited. If nothing else helps, restart the laptop and check with clock-info"),
            (CHANGED, lambda: power_mode("Balanced"), 'The power mode is "Balanced" again.', 'Or choose "Balanced" in the power settings of Windows'),
            (PLAN, restore_plan, "The power setting for the graphics unit has its old values again.",
             f"The old values are in {PLAN}. By hand: powercfg /setacvalueindex SCHEME {' '.join(GRAPHICS)} VALUE, "
             "then powercfg /setactive SCHEME_CURRENT")):
        if file.exists():
            try:
                undo()
                print(done, flush=True)
            except Exception as e:
                failed.append(f"{e}. {advice}.")
    if failed:
        raise Ended(" ".join(['A setting did not go back. Run "stop" again before anything is timed.', *failed]))


def make_heat(number):
    """One of the programs that make heat. It multiplies two matrices of 4 KB again and again. How many of them work is in a byte that all
    of them share with the test. The others sleep."""
    worked(k32.SetProcessAffinityMask(k32.GetCurrentProcess(), 1 << CORES[number]), "choosing the core")
    worked(k32.SetPriorityClass(k32.GetCurrentProcess(), 0x4000), "the lower priority")  # so that the engine goes first
    energy_saving(k32.GetCurrentProcess(), False)
    shared, a = mmap.mmap(-1, 8, tagname=NAME), np.random.default_rng(1).random((32, 32), np.float32)
    b, c = a.T.copy(), np.empty_like(a)
    while True:
        if number < shared[0]:
            for _ in range(500):
                np.matmul(a, b, out=c)
        else:
            time.sleep(0.02)


# ---------------------------------------------------------------- the test

def hindrance():
    """Why nothing may run now, or None."""
    return ("the file STOP asks for it" if STOP.exists() else "the lid is closed" if winsys.laptop()["lid"] == "closed" else
            None if winsys.on_ac() else "the charger is not connected")


def limit(factor, test=None):
    """How many minutes a test may take at most. A rehearsal gets 20, and it ends by itself after them, like a real test after its own."""
    return (LENOVO_MINUTES if test == "lenovo" else MINUTES) if factor >= 1 else 20


def refusal(factor=1, test=None):
    now = dt.datetime.now()
    end = now + dt.timedelta(minutes=limit(factor, test))
    if any(now < dt.datetime.combine(day, SCAN[1]) and end > dt.datetime.combine(day, SCAN[0]) for day in (now.date(), end.date())):
        return "it would run between 3:25 and 4:20, when Windows may scan for viruses"
    if others := bench.other_engines():
        return f"another engine is running, {others}"
    if (free := winsys.memory()["available_mib"]) < FREE_MIB:
        return f"{free:.0f} MiB of RAM are free, and {FREE_MIB} are needed"
    if hidden := bench.hidden_settings():
        return f"{' and '.join(hidden)} may change the engine's settings"
    return hindrance()


class Laptop:
    """The engine, the programs that make heat, and everything that is logged meanwhile."""

    def __init__(self, run, folder):
        self.run, self.folder, self.why, self.over = run, folder, None, threading.Event()
        self.ram, self.lines, self.rounds, self.sensors = [], [], [], []
        self.engine, self.heaters, self.programs, self.setting, self.tokens = None, [], {}, None, 0
        self.shared = mmap.mmap(-1, 8, tagname=NAME)
        self.shared[0] = 0
        emergency = threading.Timer(60 * limit(run.get("factor", 1), run["test"]), self.give_up)
        emergency.daemon = True
        emergency.start()
        self.job(self.watch)
        self.job(self.read_ram)

    now = staticmethod(time.time)

    def job(self, work, *args):
        """Starts a thread. If it fails, the test ends."""
        def guarded():
            try:
                work(*args)
            except (Exception, SystemExit) as e:
                if not self.over.is_set():
                    self.why = self.why or f"{work.__name__} failed: {e!r}"
        threading.Thread(target=guarded, daemon=True).start()

    def watch(self):
        """Once a second: the sensors, and whether the test may go on. If not, its programs end at once, also while the engine is loading."""
        gpu, counters = gpu_sensors.GpuSensors(), winsys.Counters()
        while not self.over.wait(1):
            if why := hindrance():
                self.why = self.why or why
                for program in (self.engine and self.engine.proc, *self.heaters):
                    if program:
                        program.kill()
            g, zones = gpu.read(), counters.read().get("thermal_c", {})
            self.sensors.append([time.time(), *(g.get(k, NAN) for k in ("package_w", "cores_w", "gpu_w", "gpu_mhz")),
                                 *(zones.get(z, NAN) for z in ("TZS0", "TZS1"))])
        gpu.close()
        counters.close()

    def read_ram(self):
        """20 times a second, on a low-power core, as beside the runs of E047."""
        k32.SetThreadAffinityMask(k32.GetCurrentThread(), LOW_POWER)
        counters = ram_clock.Counters()
        while not self.over.is_set():
            time.sleep(ram_clock.EVERY_S)
            reading = counters.reading()
            self.ram.append([reading[0], reading[2] + reading[3]])
            self.lines.append(ram_clock.line(reading))

    def write(self, prompts):
        """One answer after the other. Every token, or every round of a helper, gets a line: when it came, the ms since the one before (0 for
        the first of an answer), how many tokens it brought, and the number of the answer."""
        questions = ((prompt, 1000 * i + lap) for lap in itertools.count(1) for i, prompt in enumerate(prompts, 1) if prompt != "summary")
        for n, (prompt, number) in enumerate(questions):  # with the same numbers as in the long runs of the harness
            body = {"prompt": self.engine.prompt(prompt, number), **self.engine.body(None)}
            self.tokens, began, last = 0, None, 0
            c = http.client.HTTPConnection("127.0.0.1", self.engine.port, timeout=60)
            c.request("POST", "/completion", json.dumps(body), {"Content-Type": "application/json"})
            reply = c.getresponse()
            for text in reply:
                now = AHEAD + time.perf_counter()
                if text.startswith(b"data: {") and json.loads(text[6:]).get("content"):
                    if now - last > bench.SAME_ROUND_S:
                        self.rounds.append([now, 1e3 * (now - began) if began else 0, 0, n])
                        began = now
                    last = now
                    self.rounds[-1][2] += 1
                    self.tokens += 1
            c.close()
            if not self.tokens:
                raise OSError(f"the engine wrote nothing, HTTP {reply.status}")

    def wait(self, seconds):
        end = time.time() + seconds
        while not self.why and time.time() < end:
            time.sleep(min(0.1, max(0, end - time.time())))
        if self.why:
            raise Ended(self.why)

    def log(self):
        return {"run": self.run, "ram": np.array(list(self.ram), float).reshape(-1, 2),
                "rounds": np.array(list(self.rounds), float).reshape(-1, 4), "sensors": np.array(list(self.sensors), float).reshape(-1, len(SENSORS))}

    def find_heat(self, wanted):
        """How many programs make so many watts. Also what they read from the RAM, as long as no engine runs."""
        self.heaters = [winsys.Proc([sys.executable, "-I", "-B", __file__, "heat", str(i)], subprocess.DEVNULL, subprocess.DEVNULL,
                                    {**os.environ, "OPENBLAS_NUM_THREADS": "1"}, str(ROOT)) for i in range(len(CORES))]
        self.wait(6)
        counts, table = (0, 2, 4, 6, 8, 9, 10), []
        for n in counts:
            self.shared[0] = n
            self.wait(3)
            begin = time.time()
            self.wait(7)
            w = window(self.log(), begin, time.time(), writing=False)
            table.append({"programs": n, "chip_w": w["chip_w"], "gbs": w["gbs"]})
            print(f"  {n} programs for the heat: chip {w['chip_w']:.1f} W, all programs {w['gbs']:.1f} GB/s", flush=True)
        self.shared[0] = 0
        watts = [row["chip_w"] for row in table]
        if np.isnan(watts).any() or any(p.popen.poll() is not None for p in self.heaters):
            raise Ended("the programs for the heat did not run, or the power of the chip cannot be read")
        each = (watts[4] - watts[1]) / 6  # the first program also wakes up the chip, so only the later ones show what one of them adds
        extra = [2 * each + x - watts[1] for x in watts[1:]]
        self.programs = {w: round(float(np.interp(w, extra, counts[1:]))) for w in wanted}
        self.run["heat"], self.run["programs"] = table, self.programs

    def start(self, setup):
        """Starts the engine as the harness does, and lets it write."""
        cfg = bench.load_config()
        run = bench.find_run(cfg, setup)
        draft = bench.resolve_model(cfg, run["draft_model"], False) if run["draft_model"] else None
        engine = bench.LlamaServer(cfg, run, bench.resolve_model(cfg, run["model"], True), draft, "heat-test")
        engine.version()
        bench.WORK.mkdir(exist_ok=True)
        engine.log_path.unlink(missing_ok=True)
        bench.fill_ram()
        self.wait(2)
        self.engine = engine
        engine.start()
        self.job(self.write, cfg["prompt_sets"]["five"])

    def look(self, setting, factor):
        """How E118 begins: a minute without the setting and a minute with it. False if the graphics clock stays the same."""
        clocks = []
        for now in (None, setting):
            self.switch(now)
            self.wait(60 * factor)
            clocks.append(window(self.log(), self.now() - 30 * factor, self.now())["gpu_mhz"])
        self.switch(None)
        print("  a first look: the graphics unit runs at {:.0f} MHz without the setting and at {:.0f} with it".format(*clocks), flush=True)
        if np.isnan(clocks).any():
            raise Ended("the graphics clock cannot be read")
        self.run["look_mhz"] = clocks
        return not same_clock(*clocks)

    def warm_up(self, factor):
        begin, share = self.now(), 0
        while self.now() - begin < WARM_S[0] * factor or share < WARM_PCT and self.now() - begin < WARM_S[1] * factor:
            self.wait(10 * factor)
            share = window(self.log(), self.now() - 120 * factor, self.now())["slow"]
        self.run["warm_up_s"], self.run["slow_at_start_pct"] = round(self.now() - begin), share
        print(f"  writing for {self.now() - begin:.0f} s, {share:.0f}% slow readings", flush=True)

    def switch(self, setting):
        """Ends the setting before and begins this one. The extra heat is a number of watts, the limit for the clock one of MHz."""
        before, self.setting = self.setting, setting
        self.shared[0] = self.programs.get(setting, 0)
        if self.run["test"] == "clock":
            repair()
            if setting:
                limit_clock(setting)
        if "cores" in (before, setting):
            worked(k32.SetProcessAffinityMask(int(self.engine.proc.popen._handle), LOW_POWER if setting == "cores" else ALL), "choosing the cores")
        if before in MODES or setting in MODES:
            power_mode(setting if setting in MODES else "Balanced")
        if before == "battery life":
            restore_plan()
        if setting == "battery life":
            change_plan()

    def wait_for_mode(self, wanted):
        """Lenovo's mode can only be changed with Fn+Q. The engine goes on writing, and the phase begins after the change."""
        end = self.now() + PRESS_S
        if lenovo_mode() != wanted:
            print(f"  PRESS FN+Q NOW, until the mode is {wanted}", flush=True)
        while lenovo_mode() != wanted:
            if self.now() > end:
                raise Ended(f"nobody changed Lenovo's mode to {wanted}")
            self.wait(1)
        print(f"  Lenovo's mode is {wanted}", flush=True)

    def phase(self, name, seconds, setting):
        end = self.now() + 40
        while not 10 <= self.tokens <= 150 and self.now() < end:  # so that no prompt is read right after the switch
            self.wait(0.1)
        phase = {"name": name, "begin": self.now(), "end": self.now()}
        self.run["phases"].append(phase)
        try:
            self.switch(setting)
            while (left := phase["begin"] + seconds - self.now()) > 0.2:
                self.wait(min(60, left))
                if self.run["test"] == "lenovo" and (mode := lenovo_mode()) != (setting or "Extreme Performance"):
                    raise Ended(f"Lenovo's mode changed to {mode} within a phase")
                if "lenovo" not in phase and self.now() - phase["begin"] >= seconds / 2:
                    phase["lenovo"] = lenovo_mode()
                w = window(self.log(), self.now() - 60, self.now())
                print(f"  {dt.datetime.fromtimestamp(self.now()):%H:%M} {name}: {w['gbs']:.1f} GB/s, {w['slow']:.0f}% slow readings, {w['ms']:.0f} ms, "
                      f"chip {w['chip_w']:.1f} W, graphics unit {w['gpu_mhz']:.0f} MHz, TZS1 {w['tzs1_c']:.0f} °C", flush=True)
        finally:
            phase["end"] = self.now()
        self.save()

    def carry_out(self, factor):
        """The whole test. However it ends, close() takes back what it has changed."""
        test = self.run["test"]
        setup, _, plan = TESTS[test]
        try:
            self.wait(3)
            if test in CHIP:
                self.find_heat([setting for *_, setting in plan if setting])
            self.start(setup)
            if test != "graphics-plan" or self.look("battery life", factor):
                self.warm_up(factor)
                for name, minutes, setting in plan:
                    if test == "lenovo":
                        self.wait_for_mode(setting or "Extreme Performance")
                    self.phase(name, 60 * minutes * factor, setting)
        except (Ended, bench.RunError, KeyboardInterrupt) as e:
            self.run["ended_early"] = self.why or str(e) or "Ctrl+C"
        finally:
            self.close()

    def save(self):
        save(self.folder, self.run, list(self.lines), list(self.rounds), list(self.sensors))

    def give_up(self):
        """If the test hangs. Windows ends its programs together with it."""
        self.why = self.why or "it took too long"
        if not self.over.wait(30):
            last = threading.Thread(target=repair, daemon=True)  # beside this one, because the graphics driver may be what hangs
            last.start()
            last.join(10)
            os._exit(3)

    def close(self):
        self.over.set()
        try:
            for program in self.heaters:
                program.stop()
            if self.engine:
                self.engine.stop()
                self.run["passes_of_4_ms"] = bench.last_four(self.engine.log_text())
                self.engine.log_path.unlink(missing_ok=True)
        finally:
            try:
                repair()
                if "plan_before" in self.run:
                    self.run["plan_after"] = graphics_plan()
            finally:
                self.run["lenovo_at_end"] = lenovo_mode()
                self.save()


def running():
    return NAME in (bench.lock_owner(ROOT / bench.LOCK) or "")


def run_test(test, factor, approved=False):
    if not running():
        repair()
    if test == "clock" and not CLOCK_APPROVED:
        raise Ended("not started: changing the clock is a change of a driver setting, and only the owner of the laptop can allow that")
    if test == "graphics-plan" and not approved:
        raise Ended("not started: this changes a power setting of Windows, and only the owner of the laptop can allow that. The additional argument "
                    "--approved says that this has happened")
    if why := refusal(factor, test):
        raise Ended(f"not started: {why}")
    k32.SetErrorMode(0x8003)  # no error windows that wait for a click
    with bench.engine_lock(f"research\\{NAME} {test}, under {limit(factor, test)} minutes"):
        mode = winsys.power()["windows_power_mode"]["name"]
        if test == "lenovo" and lenovo_mode() != "Extreme Performance":
            raise Ended(f"not started: Lenovo's mode is {lenovo_mode()} instead of Extreme Performance")
        if not mode.startswith("Balanced"):
            raise Ended(f'not started: the power mode is "{mode}" instead of "Balanced"')
        (setup, _, plan), now, lenovo = TESTS[test], dt.datetime.now().astimezone(), lenovo_mode()
        for setting in [s for *_, s in plan if test == "clock" and s or s in MODES]:  # briefly, so that a refusal ends the test before the engine loads
            try:
                (limit_clock if test == "clock" else power_mode)(setting)
            finally:
                repair()
        run = {"test": test, "made": f"{now:%Y-%m-%d %H:%M (UTC%z)}", "setup": setup, "ram_sticks": 1, "factor": factor,
               "others_pct": winsys.cpu_load(), "lenovo_at_start": lenovo, "phases": [], "ended_early": None}
        if test == "graphics-plan":
            run["plan_before"] = graphics_plan()
        folder = OUT / f"{now:%Y-%m-%d-%H%M}"
        folder.mkdir()
        Laptop(run, folder).carry_out(factor)
    lines = report(load(folder))[0]
    (folder / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(["", *lines, "", str(folder)]))


def stop():
    end, found = time.monotonic() + 40, running()
    try:
        if found:
            STOP.touch()
        while running() and time.monotonic() < end:
            time.sleep(0.2)
    finally:
        STOP.unlink(missing_ok=True)
    if running():
        return "still running after 40 s"
    repair()  # in case the test could not do that itself
    return "stopped, the engine lock is free" if found else "nothing to stop"


# ---------------------------------------------------------------- the evaluation

def save(folder, run, ram, rounds, sensors):
    """ram: lines as from ram_clock.py. rounds and sensors: rows of numbers."""
    for name, head, lines in (("ram", ram_clock.HEAD, ram), ("rounds", ("time", "ms", "tokens", "answer"), rounds), ("sensors", SENSORS, sensors)):
        with gzip.open(folder / f"{name}.csv.gz", "wt", encoding="utf-8", newline="\n", compresslevel=1) as f:
            f.write(",".join(head) + "\n")
            f.writelines(x if isinstance(x, str) else ",".join(f"{v:.3f}" for v in x) + "\n" for x in lines)
    (folder / "run.json").write_text(json.dumps(run, indent=1, default=float) + "\n", encoding="utf-8", newline="\n")


def load(folder):
    def table(name, columns):
        return np.loadtxt(folder / f"{name}.csv.gz", delimiter=",", skiprows=1, usecols=columns, ndmin=2).reshape(-1, len(columns))
    ram = table("ram", (0, 2, 3))
    return {"run": json.loads((folder / "run.json").read_text(encoding="utf-8")), "ram": np.c_[ram[:, 0], ram[:, 1] + ram[:, 2]],
            "rounds": table("rounds", range(4)), "sensors": table("sensors", range(len(SENSORS)))}


def mean(values):
    values = values[~np.isnan(values)]
    return float(values.mean()) if len(values) else NAN


def levels(gbs):
    """The levels of a limit, as (GB/s, percent of the readings within 0.5 GB/s): every peak up to 23 GB/s with at least 10% of them. In E047,
    server-cpu had two, 22.6 and later 18.7 GB/s."""
    lows = np.arange(9.95, 22.5, 0.1)
    shares = [share(gbs, low) for low in lows] if len(gbs) else []
    return [(float(lows[i] + 0.5), float(s)) for i, s in enumerate(shares)
            if s >= MANY and s > max(shares[max(0, i - 10):i], default=0) and s >= max(shares[i:i + 11])]


def told(peaks):
    return ", ".join(f"{gbs:.1f} ({percent:.0f}%)" for gbs, percent in peaks) or "none"


def window(log, begin, end, writing=True):
    """Everything between two times. The traffic only counts while tokens are written, so that reading a prompt does not disturb it."""
    (t, gbs), (at, ms, _, _), sensors = log["ram"].T, log["rounds"].T, log["sensors"]
    counts = (t > begin) & (t <= end)
    if writing:
        counts &= np.r_[ms, 0][np.searchsorted(at, t)] > 0  # the next token belongs to the same answer as the last one
    x, now = gbs[counts], sensors[(sensors[:, 0] > begin) & (sensors[:, 0] <= end)]
    return {"gbs": mean(x), "lower": 100 * mean(1.0 * (x < LOW)), "slow": slow(x), "faster": 100 * mean(1.0 * (x > HIGH)), "levels": levels(x),
            "ms": mean(ms[(at > begin) & (at <= end) & (ms > 0)]), **dict(zip(SENSORS[1:], map(mean, now.T[1:])))}


def judge_chip(last, first):
    """E108. Each phase with extra heat is judged by itself, against the average of the phases before and after it."""
    lines, kinds = [], []
    for i in (1, 3):
        before, now, after = last[i - 1:i + 2]
        usual, early = (before["gbs"] + after["gbs"]) / 2, before["gbs"] - first[i]["gbs"]
        fall, half = 100 * (1 - now["gbs"] / usual), (before["gbs"] - now["gbs"]) / 2
        kinds.append("REFUTED" if abs(fall) <= 3 else "UNDECIDED" if not fall >= 10 else "AT ONCE" if early > half else "SHOWN")
        lines.append(f"- With {now['chip_w'] - (before['chip_w'] + after['chip_w']) / 2:.1f} W more, {now['gbs']:.1f} instead of {usual:.1f} GB/s, so "
                     f"{fall:.1f}% less. In the first 10 s, it was {early:.1f} GB/s less than before: **{kinds[-1]}**")
        if now["gpu_mhz"] < 0.97 * min(before["gpu_mhz"], after["gpu_mhz"]):
            lines.append(f"  - But the graphics unit ran at {now['gpu_mhz']:.0f} instead of {before['gpu_mhz']:.0f} MHz, so a power limit had a part "
                         "in it")
    word = next((k for k in ("SHOWN", "AT ONCE", "UNDECIDED") if k in kinds), "REFUTED")
    meaning = {"SHOWN": "the heat of the chip slows the RAM", "REFUTED": "the heat of the chip makes no difference for the RAM",
               "UNDECIDED": "the fall lies between the limits, 3 and 10%",
               "AT ONCE": "the RAM gets slower, but most of that comes within 10 s, so a shared power limit is more likely than heat"}
    return [f"**{word}:** {meaning[word]}.", *lines], word


def judge_floor(w, minutes):
    """E108, the second question: can the RAM fall below its usual slow level, 20.9 GB/s with server-default? w: the last 3 minutes with the most
    heat. Rules from 25 December 2026, about 10:00 (UTC-5), after a look at the levels of E047 and before any heat test."""
    lowest = w["levels"][0][0] if w["levels"] else NAN
    word = ("A SECOND STEP" if lowest <= LEVEL - 1.5 else "A LOWER LEVEL" if lowest < LEVEL - 0.6 else
            "ONE FLOOR" if w["levels"] and w["faster"] <= 20 else "NOT REACHED")
    meaning = {"A SECOND STEP": "at least 10% of the readings gather around a level of their own, at least 1.5 GB/s below the usual one. So "
                                f"{LEVEL} GB/s is no floor, and model A is wrong for so much heat",
               "A LOWER LEVEL": f"the level itself has sunk from its usual {LEVEL} GB/s. So this is no floor, and model B is closer than A",
               "ONE FLOOR": f"the RAM was slow nearly all the time, but not slower than its usual {LEVEL} GB/s, as model A says"
                            + ". But so few minutes may be too short for a second step" * (minutes < 15),
               "NOT REACHED": f"{w['faster']:.0f}% of the readings were still fast, so this heat was not enough to show a floor or a second step"}
    return (f"- **{word}:** {meaning[word]}. With the most heat, the levels were {told(w['levels'])} GB/s, and {w['lower']:.0f}% of the readings "
            f"lay below {LOW}"), word


def expected(log, phases, a, b, seconds, least):
    """GB/s in the last 3 minutes of every phase, as a model says from the measured watts. It starts with the heat that fits the traffic of the first
    2 minutes, because nobody knows how warm the laptop was before."""
    begin = phases[0]["begin"]
    t, watts = log["sensors"][(log["sensors"][:, 0] > begin) & (log["sensors"][:, 1] > 0), :2].T
    heat, allowed = (a - window(log, begin, begin + 120)["gbs"]) / b, []
    for step, w in zip(np.diff(t, prepend=begin), watts):
        heat += (1 - np.exp(-step / seconds)) * (w - heat)
        allowed.append(min(max(a - b * heat, least), FULL))
    return [mean(np.array(allowed)[(t > p["end"] - LAST_S) & (t <= p["end"])]) for p in phases]


def models_table(log, phases, last):
    lines = ["", "What the models say from the measured watts, in GB/s. A and B are from `results/heat/budget.md`. The one with two steps came after a "
             "look at the log of E047. Off by: root mean square of all phases but the first, where all of them start from the measured traffic.", "",
             f"| Last 3 minutes of | {' | '.join(p['name'] for p in phases)} | Off by |", "|" + "---|" * (len(phases) + 2),
             f"| Measured | {' | '.join('{gbs:.1f}'.format(**w) for w in last)} | |"]
    for name, numbers in MODELS.items():
        values = expected(log, phases, *numbers)
        off = np.sqrt(np.mean([(x - w["gbs"]) ** 2 for x, w in zip(values[1:], last[1:])]))
        lines.append(f"| {name if ' ' in name else f'Model {name}'} | {' | '.join(f'{x:.1f}' for x in values)} | {off:.1f} |")
    return lines


def shown(minutes, seconds):
    """Which part of the effect of more or less heat the last 3 minutes of a phase show, against the phases before and after it: the phase itself is too
    short for all of it, and the one after it still has some of it. seconds: see FOLLOWS."""
    left = np.exp((np.arange(LAST_S) + 0.5 - 60 * minutes) / seconds).mean()
    return 1 - left - (1 - np.exp(-60 * minutes / seconds)) * left / 2


def judge_settings(last, plan):
    """E110, E116 and E118. A setting gets a run of its own if its rounds are at least 5% shorter than in the phases before and after it. Less than 3%
    are noise. In between it is open, because the phases do not show the whole effect. If a setting has two phases, their mean counts. A limit for
    the clock has no verdict if the graphics unit did not follow it, or was not free before and after. Phases that did not reach their full time are
    missing in last."""
    minutes = plan[1][1]
    a, b = (shown(minutes, seconds) for seconds in FOLLOWS.values())
    lines = [f"A phase of {minutes} minutes shows about {100 * a:.0f}% (model A) or {100 * b:.0f}% (model B) of what a change of heat does in the "
             "end.", ""]
    kinds = []
    for setting in dict.fromkeys(setting for *_, setting in plan if setting):
        gains, all_followed = [], True
        for i, (name, *_, own) in enumerate(plan):
            if own != setting:
                continue
            if len(last) < i + 2:
                lines.append(f"- {name}: nothing, because the run ended before this phase and the one after it were over")
                continue
            before, now, after = last[i - 1:i + 2]
            usual, clocks = {k: (before[k] + after[k]) / 2 for k in ("ms", "chip_w", "gpu_mhz", "tzs1_c")}, [w["gpu_mhz"] for w in (before, now, after)]
            gain = 100 * (1 - now["ms"] / usual["ms"])
            gains.append(gain)
            lines.append(f"- {name}: {now['ms']:.0f} instead of {usual['ms']:.0f} ms per round, so {abs(gain):.1f}% {'shorter' if gain > 0 else 'longer'}. "
                         f"Chip {now['chip_w']:.1f} instead of {usual['chip_w']:.1f} W, graphics unit {now['gpu_mhz']:.0f} instead of "
                         f"{usual['gpu_mhz']:.0f} MHz, TZS1 {now['tzs1_c']:.1f} instead of {usual['tzs1_c']:.1f} °C")
            if not (isinstance(setting, str) or clocks[0] > FREE_MHZ and clocks[1] <= setting + 50 and clocks[2] > FREE_MHZ):
                all_followed = False
                lines.append("  - The clock did not change as planned. Before, during and after this phase: {:.0f}, {:.0f} and {:.0f} MHz".format(*clocks))
            if setting == MODES[0]:
                old, new = before["lenovo"], now["lenovo"]
                lines.append("  - Lenovo's own mode " + (
                    "was not readable, so it is open whether the fan got another setting" if "not readable" in (old, new) else
                    f"followed, from {old} to {new}" if old != new else
                    f"did not follow, it was {new} before and during this phase. So this probably tested only the processor's settings, and it says "
                    "nothing about the fan"))
        gain = mean(np.array(gains))
        kinds.append("NO VERDICT" if not gains or not all_followed else "A RUN OF ITS OWN" if gain >= 5 else "NOISE" if abs(gain) < 3 else
                     "SLOWER" if gain < 0 else "OPEN")
        lines.append(f"  - **{kinds[-1]}**" + f", with {abs(gain):.1f}% {'shorter' if gain > 0 else 'longer'} rounds on average" * (len(gains) > 1) + {
            "A RUN OF ITS OWN": f". If all of it comes from less heat, it would be {gain / a:.0f} to {gain / b:.0f}% in the end",
            "OPEN": f". It is below the limit of 5%, but if all of it comes from less heat, it would be {gain / a:.1f} to {gain / b:.1f}% in the end. "
                    "Longer phases would tell",
            "NOISE": f". Up to 3% could hide in it, which would be {3 / a:.1f} to {3 / b:.1f}% in the end"}.get(kinds[-1], ""))
    return lines, ", ".join(kinds)


def judge_lenovo(last):
    """E154. Here the phase in the middle is the one without the tested mode, so the comparison goes the other way round than in judge_settings()."""
    if len(last) < 3:
        return ["- Nothing to judge, because not all three phases were over"], "NO VERDICT"
    first, old, again = last
    new = {k: (first[k] + again[k]) / 2 for k in ("ms", "gbs", "slow", "chip_w", "gpu_mhz", "tzs0_c", "tzs1_c")}
    gain, apart = 100 * (1 - new["ms"] / old["ms"]), 100 * abs(first["ms"] / again["ms"] - 1)
    word = "A RUN OF ITS OWN" if gain >= 5 else "OPEN" if gain >= 3 else "NOISE" if gain > -3 else "SLOWER"
    return [f"- **{word}:** with \"Extreme Performance\", {new['ms']:.0f} instead of {old['ms']:.0f} ms per round, so {abs(gain):.1f}% "
            f"{'shorter' if gain > 0 else 'longer'}. RAM {new['gbs']:.1f} instead of {old['gbs']:.1f} GB/s, slow readings {new['slow']:.0f} instead of "
            f"{old['slow']:.0f}%, chip {new['chip_w']:.1f} instead of {old['chip_w']:.1f} W, graphics unit {new['gpu_mhz']:.0f} instead of "
            f"{old['gpu_mhz']:.0f} MHz, TZS0 {new['tzs0_c']:.1f} instead of {old['tzs0_c']:.1f} °C, TZS1 {new['tzs1_c']:.1f} instead of "
            f"{old['tzs1_c']:.1f} °C", f"- The two phases with it are {apart:.1f}% apart"], word


def ending(log, end):
    """The graphics clock and TZS1 in the last 10 s of a phase, and by how much TZS1 had changed within a minute. It reports whole degrees, so one
    step within this minute is 1 °C, whatever the real change was."""
    now, before = window(log, end - 10, end), window(log, end - 70, end - 60)
    return now["gpu_mhz"], now["tzs1_c"], round(now["tzs1_c"] - before["tzs1_c"], 1)


def same_clock(before, now):
    return abs(now / before - 1) <= SAME_CLOCK


def course(log, phases, step):
    """Every phase in parts of 3 minutes: how fast does the RAM follow, and at which levels is it?"""
    lines = ["", f"| Phase | Minutes | GB/s | ms per {step} | Levels, and readings within 0.5 GB/s | Readings below {LOW} GB/s | Chip | "
             "Graphics unit | TZS1 |", "|" + "---|" * 9]
    for p in phases:
        for a in np.arange(0, p["end"] - p["begin"] - 60, LAST_S):
            b = min(a + LAST_S, p["end"] - p["begin"])
            w = window(log, p["begin"] + a, p["begin"] + b)
            lines.append(f"| {p['name']} | {a / 60:.0f} to {b / 60:.0f} | {w['gbs']:.1f} | {w['ms']:.0f} | {told(w['levels'])} | {w['lower']:.0f}% | "
                         f"{w['chip_w']:.1f} W | {w['gpu_mhz']:.0f} MHz | {w['tzs1_c']:.0f} °C |")
    return lines


def report(log):
    """The summary as lines of Markdown, and the verdict in a word."""
    run = log["run"]
    (setup, step, plan), phases, look = TESTS[run["test"]], run["phases"], run.get("look_mhz")
    last = [{**window(log, p["end"] - min(LAST_S, (p["end"] - p["begin"]) / 2), p["end"]), "lenovo": p.get("lenovo", "not readable")} for p in phases]
    ends = [ending(log, p["end"]) for p in phases]
    whole = sum(p["end"] - p["begin"] > 60 * minutes * run["factor"] - 1 for p, (_, minutes, _) in zip(phases, plan))  # only the last one can be cut off
    early = f"it ended early: {run['ended_early'] or 'the reason was not saved'}." if run["ended_early"] or whole < len(plan) else None
    if look and same_clock(*look):
        verdict, word = ["**CHANGES NOTHING:** a minute after the change to \"Maximum Battery Life\", the graphics unit still ran at {1:.0f} MHz while "
                         "writing, instead of {0:.0f}. So the test ended after this first look.".format(*look)], "CHANGES NOTHING"
    elif run["test"] not in CHIP:
        verdict, word = judge_lenovo(last[:whole]) if run["test"] == "lenovo" else judge_settings(last[:whole], plan)
        verdict = [f"**This run is not complete:** {early}", "", *verdict] if early else verdict
        if look:
            verdict.append("- In the first look, the graphics unit ran at {1:.0f} MHz with the setting and at {0:.0f} without it".format(*look))
    elif early:
        verdict, word = [f"**NO VERDICT:** {early}"], "NO VERDICT"
    else:
        verdict, word = judge_chip(last, [window(log, p["begin"], p["begin"] + 10) for p in phases])
        floor, second = judge_floor(last[3], plan[3][1])
        verdict, word = [*verdict, floor], f"{word}, {second}"
    for n, (p, (_, _, change)) in enumerate(zip(phases[:whole], ends), 1):
        if abs(change) > 1:
            verdict.append(f"- {(p['end'] - p['begin']) / 60:.2g} minutes were too short for phase {n}, {p['name']}: in its last minute, TZS1 still "
                           f"changed by {change:+.1f} °C")
    lines = [f"# Heat test `{run['test']}`, {run['made']}", "", f"`{setup}` wrote without pauses. One RAM stick, lid open, charger connected. A "
             "diagnosis: no speed from it is a result. Predictions and limits: `experiments/LEDGER.md`, E108, E110, E116, E118 and E154.", "", *verdict, ""]
    if run["factor"] != 1:
        lines += [f"**A rehearsal with {100 * run['factor']:.0f}% of the time: the verdict means nothing.**", ""]
    lines += [f"Before the phases, it wrote for {run['warm_up_s']} s. In the last 2 minutes of that, {run['slow_at_start_pct']:.0f}% of the readings "
              f"were slow (at least {WARM_PCT}% wanted). Other programs used {run['others_pct']}% of the processor. A pass of 4 tokens took "
              f"{run.get('passes_of_4_ms') or NAN:.0f} ms, normal are 175 to 179.", ""] if "warm_up_s" in run else []
    start, end = (run.get(f"lenovo_at_{x}", "unknown") for x in ("start", "end"))
    lines += [f"Lenovo's own mode was {start} at the start and {end} at the end."
              f"{'' if start == end else ' **Check it before anything else is timed.**'}", ""]
    if "plan_before" in run:
        old, new = run["plan_before"], run.get("plan_after")
        lines += [f"Windows' power setting for the graphics unit was {old['charger']} with the charger and {old['battery']} on battery (0 is Maximum "
                  "Battery Life, 1 Balanced, 2 Maximum Performance). "
                  f"{'Afterwards, both were the same again.' if new == old else f'**Check it: afterwards, it was {new}.**'}", ""]
    if not phases:
        return lines, word
    lines += [f"| Last 3 minutes of | GB/s | Readings below {LOW} GB/s, slow ones, above {HIGH} | Levels, and readings within 0.5 GB/s | ms per {step} | "
              f"GB per {step} | Chip, cores, graphics unit | Its clock | TZS0, TZS1 | At the end: its clock, TZS1, change of TZS1 within a minute | "
              "Halfway: Lenovo's mode |", "|" + "---|" * 11]
    for p, w, (mhz, heat, change) in zip(phases, last, ends):
        lines.append(f"| {p['name']} | {w['gbs']:.1f} | {w['lower']:.0f}, {w['slow']:.0f} and {w['faster']:.0f}% | {told(w['levels'])} | "
                     f"{w['ms']:.0f} | {w['gbs'] * w['ms'] / 1e3:.1f} | {w['chip_w']:.1f}, {w['cores_w']:.1f}, {w['gpu_w']:.1f} W | "
                     f"{w['gpu_mhz']:.0f} MHz | {w['tzs0_c']:.0f}, {w['tzs1_c']:.0f} °C | {mhz:.0f} MHz, {heat:.1f} °C, {change:+.1f} °C | "
                     f"{p.get('lenovo', '-')} |")
    if run["test"] in CHIP and not early:
        lines += models_table(log, phases, last)
    lines += course(log, phases, step)
    lines += ["", "| After the switch to | " + " | ".join(SPANS) + " |", "|" + "---|" * (len(SPANS) + 1)]
    for p in phases[1:]:
        cells = [window(log, p["begin"] + a, p["begin"] + b) if p["begin"] + b <= p["end"] + 1 else None for a, b in SPANS.values()]
        lines.append(f"| {p['name']} | " + " | ".join(f"{w['gbs']:.1f} GB/s, {w['ms']:.0f} ms" if w else "-" for w in cells) + " |")
    if "heat" in run:
        lines += ["", "Heat without the engine: " + ", ".join(f"{r['programs']} programs {r['chip_w']:.1f} W and {r['gbs']:.1f} GB/s" for r in run["heat"])
                  + ". In the phases: " + ", ".join(f"{n} programs for {w} W" for w, n in run["programs"].items()) + "."]
    return lines, word


# ---------------------------------------------------------------- the check without an engine

# Test, GB/s that each phase reaches, how fast (after so many seconds, a third of the way is left), the right verdict, the graphics clocks, and whether
# the slow level itself sinks. Otherwise, the RAM below 20.9 GB/s takes turns between that and a second step at 17.3
USUAL = (1950,) * 9
CASES = [("chip", (26, 21, 26, 21, 26), 120, "SHOWN, ONE FLOOR"), ("chip", (26, 25.8, 26, 25.6, 26), 120, "REFUTED, NOT REACHED"),
         ("chip", (26, 24.4, 26, 24.4, 26), 120, "UNDECIDED, NOT REACHED"), ("chip", (26, 21, 26, 21, 26), 1, "AT ONCE, ONE FLOOR"),
         ("chip", (26, 21), 120, "NO VERDICT"), ("chip-long", (26, 22, 25, 19.1, 25), 120, "SHOWN, A SECOND STEP"),
         ("chip-long", (26, 22, 25, 19.8, 25), 120, "SHOWN, A LOWER LEVEL", USUAL, True),
         ("host", (24, 25.8, 24, 24.1, 24), 5, "A RUN OF ITS OWN, NOISE"), ("host", (24, 22.6, 24, 25, 24), 5, "SLOWER, OPEN"),
         ("host", (24, 25.8, 24, 24.1), 5, "A RUN OF ITS OWN, NO VERDICT"), ("lenovo", (26, 24, 26), 5, "A RUN OF ITS OWN"), ("lenovo", (24, 26, 24), 5, "SLOWER"), ("lenovo", (25, 24.9, 25), 5, "NOISE"),
         ("lenovo", (25, 24.05, 25), 5, "OPEN"), ("lenovo", (26, 24), 5, "NO VERDICT"), ("cores", (24, 25, 24), 5, "OPEN"), ("cores", (24, 25.8), 5, "NO VERDICT"),
         ("graphics-plan", (24, 25.8, 24, 25.2, 24), 5, "A RUN OF ITS OWN"), ("graphics-plan", (24, 25.8, 24, 24.3, 24), 5, "OPEN"),
         ("graphics-plan", (24, 25.8, 24, 22), 5, "A RUN OF ITS OWN"),
         ("clock", (22, 24.5, 22, 21.1, 22), 60, "A RUN OF ITS OWN, SLOWER", (1950, 1400, 1950, 1000, 1950)),
         ("clock", (22, 24.5, 22, 22.9, 22), 60, "NO VERDICT, OPEN", (1950, 1950, 1950, 1000, 1950))]


class StandIn(GraphicsClock):
    """In place of the graphics driver. It works as documented, or does not know -1, or refuses every change, or says beforehand that it will."""
    file = OUT / "check-clock"

    def __init__(self, kind):
        self.kind, self.high = kind, 2250

    def call(self, name, data):
        if name == "zesFrequencySetRange":
            if self.kind == "refuses" or self.kind == "does not know -1" and data.high < 0:
                raise OSError(self.kind)
            self.high = data.high if data.high > 0 else 2250
        elif name == "zesFrequencyGetRange":
            data.high = self.high
        else:
            data.can_control, data.high = self.kind != "allows no control", 2250
        return data


def made_up(folder, test, goals, seconds, clocks=USUAL, sinks=False):
    """Saves the log of a run that never was, in which a token takes 5.5 GB. With the mode "Best performance", TZS1 rises by 2 °C per minute."""
    rng, plan = np.random.default_rng(1), TESTS[test][2]
    edges, now, phases, parts = 1e9 + 60 * np.cumsum([0, *(minutes for _, minutes, _ in plan)]), goals[0], [], []
    for (name, _, setting), a, b, goal, clock in zip(plan, edges, edges[1:], goals, clocks):
        t = np.arange(a, b, 0.05)
        gbs = goal + (now - goal) * np.exp((a - t) / seconds)
        now = gbs[-1]
        parts.append((t, gbs, np.full(len(t), 18.0 + (setting if test in CHIP and setting else 0)), np.full(len(t), float(clock)),
                      57 + (t - a) // 30 * (setting == MODES[0])))
        phases.append({"name": name, "begin": a, "end": b - 0.01, "lenovo": "automatic"})  # the first reading of the next phase comes at b
    t, gbs, chip, mhz, tzs1 = map(np.concatenate, zip(*parts))
    lots = rng.random(len(t))
    below = gbs if sinks else np.where(lots < (20.9 - gbs) / (20.9 - 17.3), 17.3, 20.9)
    seen = np.where(gbs < 20.9, below, np.where(lots < (33.5 - gbs) / (33.5 - 20.9), 20.9, 33.5)) + rng.normal(0, 0.2, len(t))
    moved = np.cumsum(gbs) * 0.05
    at = np.interp(np.arange(5.5, moved[-1], 5.5), moved, t)
    save(folder, {"test": test, "made": "never", "factor": 1, "phases": phases, "ended_early": None, "lenovo_at_start": "automatic",
                  "lenovo_at_end": "automatic"},
         [ram_line(a, b) for a, b in zip(t, seen)],
         [[a, ms if i % 256 else 0, 1, i // 256] for i, (a, ms) in enumerate(zip(at, 1e3 * np.diff(at, prepend=at[0])))],
         [[a, w, 4, 9.5, f, 69, z] for a, w, f, z in zip(t[::20], chip[::20], mhz[::20], tzs1[::20])])


def ram_line(t, gbs):
    return ram_clock.line([t, 5200, float(gbs), 0.0, "00000000", 1800, 0.0, 0.0, 0.0, 0.0, 0.0])


# What powercfg /qh printed on this laptop on 25 December 2026
POWERCFG = """Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)
  GUID Alias: SCHEME_BALANCED
  Subgroup GUID: 44f3beca-a7c0-460e-9df2-bb8b99e0cba6  (Intel(R) Graphics Settings)
    Power Setting GUID: 3619c3f2-afb2-4afc-b0e9-e7fef372de36  (Intel(R) Graphics Power Plan)
      Possible Setting Index: 000
      Possible Setting Friendly Name: Maximum Battery Life
      Possible Setting Index: 001
      Possible Setting Friendly Name: Balanced
      Possible Setting Index: 002
      Possible Setting Friendly Name: Maximum Performance
    Current AC Power Setting Index: 0x{:08x}
    Current DC Power Setting Index: 0x{:08x}
"""


class NoPowercfg:
    """In place of powercfg. It keeps the values itself, and like in Windows, a new one only counts after /setactive. refuses: options that fail once."""

    def __init__(self, charger, battery, *refuses):
        self.saved = {"/setacvalueindex": charger, "/setdcvalueindex": battery}
        self.active, self.refuses, self.calls = dict(self.saved), list(refuses), 0

    def __call__(self, option, *args):
        self.calls += 1
        if option in self.refuses:
            self.refuses.remove(option)
            raise Ended(f"powercfg {option} failed: made up")
        if option == "/qh" and args[1:] == GRAPHICS:
            return POWERCFG.format(*self.saved.values())
        if option == "/setactive" and args == ("SCHEME_CURRENT",):
            self.active = dict(self.saved)
        elif option in self.saved and args[:3] == (POWERCFG[19:55], *GRAPHICS):
            if not PLAN.exists():
                raise AssertionError("the old values have to be saved before any change")
            self.saved[option] = args[3]
        else:
            raise AssertionError(f"powercfg does not know {option} {args}")
        return ""

    def is_back(self, *old):
        return tuple(self.saved.values()) == tuple(self.active.values()) == old and not PLAN.exists()


class NoLaptop(Laptop):
    """In place of the laptop and its engine, for E118. Its time jumps instead of passing. While "Maximum Battery Life" counts, the graphics unit has
    another clock, and the RAM delivers 24.5 instead of 22 GB/s. trouble: what happens in the first phase with the setting."""

    def __init__(self, folder, windows, mhz, trouble):
        self.run = {"test": "graphics-plan", "made": "never", "factor": 1, "others_pct": 0, "lenovo_at_start": "automatic", "phases": [],
                    "ended_early": None, "plan_before": graphics_plan()}
        self.folder, self.why, self.over, self.engine, self.heaters, self.programs, self.setting = folder, None, threading.Event(), None, [], {}, None
        self.ram, self.lines, self.rounds, self.sensors, self.shared, self.tokens = [], [], [], [], [0], 50
        self.time, self.windows, self.mhz, self.trouble = 1e9, windows, mhz, trouble

    def now(self):
        return self.time

    def start(self, setup):
        pass

    def wait(self, seconds):
        saving = self.windows.active["/setacvalueindex"] == BATTERY_LIFE
        if self.trouble and saving and self.run["phases"]:
            raise self.trouble
        gbs, begin, self.time = 24.5 if saving else 22.0, self.time, self.time + seconds
        for t in np.arange(begin, self.time, 0.25):
            self.ram.append([t, gbs])
            self.lines.append(ram_line(t, gbs))
        n = int(seconds * gbs / 6.9)
        self.rounds += [[begin + (i + 1) * seconds / n, 1e3 * seconds / n, 3, 0] for i in range(n)]
        self.sensors += [[t, 22, 2.5, 13.6, self.mhz if saving else 1950, 69, 62] for t in np.arange(begin, self.time, 1)]


def check_plan(folder):
    """E118 without the laptop: does every way out bring the old values back? Nothing here can reach the real powercfg."""
    wrong, old = 0, (1, 2)  # different ones, so that the charger and the battery cannot be mixed up
    files = {name: OUT / f"check-{name}" for name in ("STOP", "CHANGED", "LIMITED", "PLAN")}

    def told_right(title, right):
        print(f"E118, {title}: {'right' if right else 'WRONG'}")
        return int(not right)

    for title, mhz, trouble, refuses, verdict in (
            ("the clock falls and rounds get shorter", 1300, None, [], "A RUN OF ITS OWN"), ("the clock stays", 1950, None, [], "CHANGES NOTHING"),
            ("an error in a phase with the setting", 1300, Ended("made up"), [], "NO VERDICT"),
            ("Ctrl+C in a phase with the setting", 1300, KeyboardInterrupt(), [], "NO VERDICT"),
            ("a mistake in this program", 1300, ValueError("made up"), [], "NO VERDICT"),
            ("Windows refuses the change", 1300, None, ["/setacvalueindex"], "NO VERDICT")):
        windows = NoPowercfg(*old, *refuses)
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        with mock.patch.multiple(sys.modules[__name__], powercfg=windows, **files), contextlib.redirect_stdout(None):
            with contextlib.suppress(ValueError):
                NoLaptop(folder, windows, mhz, trouble).carry_out(1)
            back = windows.is_back(*old)
        lines, word = report(load(folder))
        wrong += told_right(f"{title}, so {verdict}, and the old values are back", back and word == verdict)
    for title, refuses in (("a killed program, then stop", []), ("a killed program, and Windows refuses the first stop", ["/setacvalueindex"])):
        windows = NoPowercfg(*old)
        with mock.patch.multiple(sys.modules[__name__], powercfg=windows, running=lambda: False, **files), contextlib.redirect_stdout(None):
            change_plan()  # and then the program is gone
            changed, windows.refuses = windows.active["/setacvalueindex"] == BATTERY_LIFE and PLAN.exists(), refuses
            refused = False
            for _ in range(1 + len(refuses)):
                try:
                    stop()
                except Ended:
                    refused = PLAN.exists()
            wrong_before, back = refused != bool(title.count("refuses")), windows.is_back(*old)
        wrong += told_right(title, changed and back and not wrong_before)
    windows = NoPowercfg(*old)
    with mock.patch.multiple(sys.modules[__name__], powercfg=windows, running=lambda: False, refusal=lambda factor=1: "this is only the check", **files):
        try:
            said = run_test("graphics-plan", 1)
        except Ended as e:
            said = str(e)
    return wrong + told_right("no start without the approval of the owner", "only the owner" in str(said) and not windows.calls)


def check():
    folder, wrong = OUT / "check", 0
    for test, goals, seconds, right, *more in CASES:
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        made_up(folder, test, goals, seconds, *more)
        lines, word = report(load(folder))
        short = int(test == "host" and len(goals) > 3)  # so many phases have to be called too short
        good = word == right and sum("too short for phase" in line for line in lines) == short and not any("nan" in line for line in lines)
        wrong += not good
        print("\n".join(["", *itertools.takewhile(lambda line: not line.startswith("|"), lines),
                         f"-> {'right' if good else f'WRONG, it should be {right}, with {short} phases that were too short'}"]))
    print(f"\n{len(CASES) - wrong} of {len(CASES)} verdicts are right")
    wrong += check_plan(folder)
    shutil.rmtree(folder)
    for minutes, seconds, right in ((6, 255, 0.51), (12, 255, 0.87), (6, 458, 0.29), (12, 458, 0.64)):  # simulated with heat_budget.py, phases of `cores`
        good = abs(shown(minutes, seconds) - right) <= 0.011
        wrong += not good
        print(f"What {minutes} minutes show if a third is left after {seconds} s: {shown(minutes, seconds):.2f}, simulated {right}: "
              f"{'right' if good else 'WRONG'}")
    for kind, limited in (("works as documented", 1400), ("does not know -1", 1400), ("refuses", 2250), ("allows no control", 2250)):
        clock = StandIn(kind)
        with contextlib.suppress(OSError):
            clock.limit(1400)
        reached = clock.high
        clock.free()
        right = reached == limited and clock.high == 2250 and not clock.file.exists()
        wrong += not right
        print(f"The limit for the clock is set and taken back, with a driver that {kind}: {'right' if right else 'WRONG'}")
    for mode, said in (("automatic", "did not follow"), ("Extreme Performance", "followed, from automatic"), ("not readable", "was not readable")):
        phases = [{"ms": 300, "chip_w": 23, "gpu_mhz": 1950, "tzs1_c": 62, "lenovo": x} for x in ("automatic",) * 3 + (mode, "automatic")]
        right = sum(said in line for line in judge_settings(phases, TESTS["host"][2])[0]) == 1
        wrong += not right
        print(f"With \"Best performance\", Lenovo's own mode is {mode}: {'right' if right else 'WRONG'}")
    print(f"Lenovo's own mode at the moment: {lenovo_mode()}")
    try:
        print("Windows' power setting for the graphics unit at the moment: {charger} with the charger, {battery} on battery".format(**graphics_plan()))
    except Ended as e:
        print(e)
    print("Everything is right" if not wrong else f"{wrong} MISTAKES, so do not use the program")
    return wrong


def main():
    what, *rest = sys.argv[1:] or [""]
    approved = "--approved" in rest
    rest = [x for x in rest if x != "--approved"]
    if what == "heat":
        return make_heat(int(rest[0]))
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    OUT.mkdir(parents=True, exist_ok=True)
    if what == "stop":
        print(stop())
    elif what == "check":
        return check()
    elif what == "clock-info":
        clock_info()
    elif what == "show" and rest:
        print("\n".join(report(load(Path(rest[0])))[0]))
    elif what in TESTS:
        run_test(what, float(rest[0]) if rest else 1, approved)
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Ended, bench.RunError) as error:
        raise SystemExit(str(error))
