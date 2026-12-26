r"""Tests of passes.py. They need no build, no model and no GPU: this file also stands in for the engine, with made-up times.

    python -B engines\patches\test_passes.py              everything, one test after another, under two minutes
    python -B engines\patches\test_passes.py Tiny Check   only these groups

Windows only, like passes.py itself. Do not run them while a benchmark is running.
"""
import json
import os
import sys
import time
from pathlib import Path

# How the GPU log of E031 names the two tiny matrices of a delta-net layer, the first one with the small steps beside it
FIRST = "RMS_NORM+SCALE RMS_NORM(128,16,8,1), RMS_NORM+SCALE RMS_NORM(128,16,8,1), MUL_MAT+RESHAPE+ADD+SOFTPLUS+MUL MUL_MAT_VEC q8_0 m=32 n=8 k=4096"
SECOND = "MUL_MAT+RESHAPE+SIGMOID MUL_MAT_VEC q8_0 m=32 n=8 k=4096"


# ---------------------------------------------------------------- the stand-in

def engine(plan, run, program, *args):
    """Plays llama-bench or llama.cpp's own check, and reads their real command lines. The plan says what a set of switches does. Its keys
    are "SWITCH=1 SWITCH=2", "control" for our build without switches and "official". An entry can hold:
        "1", "8"                        how many percent longer a pass of so many tokens takes
        "tiny"                          milliseconds per pass for the steps with the tiny matrices
        "layers"                        in how many layers the first tiny matrix runs without the second one: 7 in the real log
        "guess"                         how many percent longer the matrices of the helpers take
        "states", "matrices", "merged"  the numbers of the steps that fail in this part of the check
        "sizes", "sizes-1"              the names of the real sizes that fail with 8 tokens, and with 1
        "guard", "lost"                 the names of the real sizes with a NaN in a guard, and of those that crash
        "proof"                         how the log lines that confirm the switches end. None: they are missing
        "sleep", "exit"                 seconds to wait at the start, and the exit code of a crash
    "drift" stands beside the keys: every run is slower than the one before by this share."""
    plan, flags = json.loads(plan), dict(zip(args, args[1:]))
    switches = sorted(f"{k}={v}" for k, v in os.environ.items() if k.startswith("GGML_VK_") and "LOGGER" not in k)
    entry = plan.get(" ".join(switches) or ("official" if "-vulkan/" in program else "control"), {})
    print(f"loaded {Path.home()}\\model.gguf", file=sys.stderr, flush=True)
    time.sleep(entry.get("sleep", 0))
    if entry.get("proof", "") is not None:
        for switch in switches:
            print(f"ggml_vulkan: {switch}{entry.get('proof', '')}", file=sys.stderr)
    if "exit" in entry:
        print("device lost", file=sys.stderr)
        return entry["exit"]
    warm = 1 + plan.get("drift", 0) * int(run)
    if "perf" in args:
        for line in Path(flags["--test-file"]).read_text(encoding="utf-8").splitlines():
            single_step(line.split(), warm * (1 + entry.get("guess", 0) / 100))
        return 0
    if "llama-bench" not in program:
        if "--test-file" in flags:
            return real_size(Path(flags["--test-file"]).read_text(encoding="utf-8").splitlines(), entry)
        part = {"GATED_DELTA_NET,GATED_DELTA_NET_CACHE_FUSION": "states", "MUL_MAT": "matrices"}.get(flags.get("-o"), "merged")
        failing = entry.get(part, [])
        for i in range(10):
            print("[MUL_MAT] ERR = 0.1 > 0.0005 " * (i in failing) + f"  MUL_MAT(type_a=q4_K,n={i}): \033[1;3{'1mFAIL' if i in failing else '2mOK'}\033[0m")
        print(f"  {10 - len(failing)}/10 tests passed")
        return 1 if failing else 0
    for size in flags["-p"].split(","):
        ms = {"1": 168, "8": 193}[size] * warm * (1 + entry.get(size, 0) / 100)
        print(json.dumps({"n_prompt": int(size), "n_gen": 0, "samples_ns": [int(ms * 1e6)] * int(flags["-r"])}))
    if os.environ.get("GGML_VK_PERF_LOGGER") == os.environ.get("GGML_VK_PERF_LOGGER_CONCURRENT") == "1":
        gpu_log(int(flags["-r"]), 1000 * warm * entry.get("tiny", 2.7), entry.get("layers", 7))
    return 0


def real_size(lines, entry):
    """llama.cpp's own check of one real size. With more lines, the guards of the later ones would hold the rest of the earlier ones."""
    assert len(lines) == 1, lines
    name = lines[0].split()[-1]
    if name in entry.get("lost", []):
        return 3
    part = "sizes" if lines[0].split()[3] == "8" else f"sizes-{lines[0].split()[3]}"
    guard, fails = name in entry.get("guard", []), name in entry.get(part, [])
    print("[NONE] NaN at index 61 (Vulkan0=-nan CPU=-nan) " * guard + "[MUL_MAT] ERR = 0.1 > 0.0005 " * fails +
          f"  MUL_MAT(name={name}): \033[1;3{'1mFAIL' if guard or fails else '2mOK'}\033[0m")
    print(f"  {0 if guard or fails else 1}/1 tests passed")
    return int(guard or fails)


def single_step(case, factor):
    """What the engine's own timing prints for one line of a test file, at 27 GB/s for 4-bit weights. It reads the line as the engine does."""
    step, kind, rows, tokens, *_, parameters, inputs, weights, columns, height = case[:11]
    assert (step, kind, parameters, inputs, weights, height) == ("28", "0", "0", "2", "2", rows) and len(case) == 27, case
    us = int(rows) * int(columns) * 18 / 32 / 27e9 * 1e6 * factor
    print(f"  MUL_MAT(name={case[-1]},type=f32,ne=[{rows},{tokens},1,1],op_params=[0,0,0,0],sources=q4_0[{columns},{rows},1,1],"
          f"f32[{columns},{tokens},1,1]):        1214 runs - {us:8.2f} us/run -    27744 kB/run - \033[1;34m  27.00 GB/s\033[0m")


def gpu_log(passes_, us, layers):
    """Lines as in the real log. The warm-up is far too slow, and the passes differ, with the right time in the middle."""
    for i in range(passes_ + 1):
        time_ = us * (1 + (i - (passes_ + 1) / 2) / 100) if i else 1e6
        print(f"llama-bench: benchmark 1/1: {f'prompt run {i}/{passes_}' if i else 'warmup prompt run'}",
              "----------------", "Vulkan Timings:", "GATED_DELTA_NET: 24 x 88.482 us = 2123.58 us",
              f"GET_ROWS, {FIRST}: {layers} x 1 us = {time_ / 4:g} us (20.0672 GFLOPS/s)",
              f"{SECOND}: 7 x 1 us = {time_ / 4:g} us (27.9228 GFLOPS/s)",
              "MUL_MAT_VEC q4_K m=12288 n=8 k=4096, MUL_MAT_VEC q4_K m=12288 n=8 k=4096: 31 x 1936.46 us = 60030.2 us (831.63 GFLOPS/s)",
              f"{FIRST}, {SECOND}: 17 x 1 us = {time_ / 2:g} us (50.3646 GFLOPS/s)", "Total time: 1.67322e+05 us.", sep="\n", file=sys.stderr)


if sys.argv[1:2] == ["engine"]:  # before the other imports: the stand-in starts about 170 times, and they take longer than its work
    sys.exit(engine(*sys.argv[2:]))

# ruff: noqa: E402
import ast
import contextlib
import hashlib
import io
import itertools
import secrets
import shutil
import struct
import threading
import unittest
from collections import Counter
from unittest import mock

sys.dont_write_bytecode = True
import passes

HERE = Path(__file__).resolve().parent
PYTHON = getattr(sys, "_base_executable", None) or sys.executable  # in a virtual environment, the other one only starts this one


# ---------------------------------------------------------------- helpers

def matrices(path):
    """(name, number of the format, rows, columns) of every matrix in a GGUF file, from its header."""
    plain = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}  # bytes per value of these types
    with open(path, "rb") as f:
        def read(form):
            return struct.unpack(f"<{form}", f.read(struct.calcsize(f"<{form}")))

        def skip(kind):
            if kind == 8:  # a text
                f.seek(read("Q")[0], 1)
            elif kind == 9:  # a list
                inner, n = read("IQ")
                if inner in plain:
                    f.seek(plain[inner] * n, 1)
                else:
                    for _ in range(n):
                        skip(inner)
            else:
                f.seek(plain[kind], 1)

        _, _, tensors, settings = read("4sIQQ")
        for _ in range(settings):
            skip(8)
            skip(read("I")[0])
        for _ in range(tensors):
            name = f.read(read("Q")[0]).decode()
            size, (kind, _) = read("Q" * read("I")[0]), read("IQ")
            if len(size) >= 2 and set(size[2:]) <= {1}:
                yield name, kind, size[1], size[0]


def switches(text):
    return dict(x.split("=") for x in text.split())


def shape(i):
    return passes.text(passes.SHAPES[i][1])


def rows(for_8, for_1=(0,) * 7, drift=0.0):
    """The runs of `shapes` in their real order, with a made-up change in percent for each shape. None: its run failed."""
    order, done = ["official", "control"], []
    for i in range(7):
        order += [i] + (["control"] if i % 2 or i == 6 else [])
    for n, x in enumerate(order):
        change_8, change_1 = (for_8[x], for_1[x]) if isinstance(x, int) else (0, 0)
        warm = 1 + drift * n
        ms = {} if change_8 is None else {1: 168 * warm * (1 + change_1 / 100), 8: 193 * warm * (1 + change_8 / 100)}
        done.append({"label": str(x), "extra": passes.SHAPES[x][1] if isinstance(x, int) else {}, "control": x == "control", "ms": ms,
                     "tzs1": 50, "problem": None if ms else "failed"})
    return done


class Sensors:
    def read(self):
        return {"thermal_c": {"TZS0": 50.0, "TZS1": 44.0}, "gpu_mhz": 1950, "gpu_limited_by": [], "loaded_mhz": 3000, "package_w": 20.0}

    def close(self):
        pass


class WithStandIn(unittest.TestCase):
    """A test with the stand-in. Lock, results and sensors are its own, in a folder that is deleted afterwards."""

    def setUp(self):
        self.dir = HERE / ".work" / f"test-{secrets.token_hex(4)}"
        self.dir.mkdir(parents=True)
        self.addCleanup(self.clean_up)
        self.plan, self.laptop, self.started, runs, real_start = {}, {"lid": "open", "user": "away"}, [], itertools.count(), passes.Session.start

        def start(session, step, cmd, extra=None, folder="."):
            """Starts the stand-in instead of the engine."""
            if cmd[0] == passes.CHECK:
                self.assertEqual(folder, passes.PATCHED, "the check has to run in the folder with our DLL")
            plan = json.dumps({" ".join(sorted(k.split())): v for k, v in self.plan.items()})
            proc, files = real_start(session, step, [PYTHON, "-B", __file__, "engine", plan, str(next(runs)), *cmd], extra)
            self.started.append(proc)
            return proc, files

        for target, new in ((passes, {"RESULTS": self.dir / "results"}),
                            (passes.Session, {"start": start}),
                            (passes.bench, {"LOCK": str(self.dir / "IN-USE.txt"),
                                            "cool_down": lambda run: {**Sensors().read(), "warm": False, "busy": False}}),
                            (passes.winsys, {"laptop": lambda: dict(self.laptop), "on_ac": lambda: True, "Counters": Sensors}),
                            (passes.gpu_sensors, {"GpuSensors": Sensors})):
            self.enterContext(mock.patch.multiple(target, **new))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        passes.RESULTS.mkdir()

    def tearDown(self):
        self.assertFalse((self.dir / "IN-USE.txt").exists(), "the lock was left behind")
        self.assertTrue(all(proc.popen.poll() is not None for proc in self.started), "a program is still running")

    def clean_up(self):
        shutil.rmtree(self.dir, ignore_errors=True)
        with contextlib.suppress(OSError):
            self.dir.parent.rmdir()  # fails if somebody else is testing, too

    def command(self, *args):
        """Runs a command of passes.py."""
        with mock.patch.object(sys, "argv", ["passes.py", *args]):
            passes.main()

    def ended(self, *args):
        """Runs a command that has to end early, and returns the reason."""
        with self.assertRaises(passes.Ended) as e:
            self.command(*args)
        return str(e.exception)

    def summary(self, test):
        return next(passes.RESULTS.glob(f"*-{test}/summary.md")).read_text(encoding="utf-8")

    def steps(self):
        return sorted(p.stem for p in passes.RESULTS.glob("*/*.out"))

    def chosen(self, file, text=""):
        """As if an earlier test had chosen these switches."""
        folder = passes.RESULTS / "2026-01-01-0000-break"
        folder.mkdir(exist_ok=True)
        (folder / file).write_text(json.dumps(switches(text)), encoding="utf-8")


# ---------------------------------------------------------------- the choice of a shape

class Choice(unittest.TestCase):
    def test_the_fastest_shape_for_8_tokens(self):
        self.assertEqual(passes.choose(rows([-2.5, 1, -0.5, -3.1, 0, -1, -2.9])), switches("GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_SUBGROUP=16"))
        self.assertEqual(passes.choose(rows([0, 0, 0, 0, 0, 0, -2.4])), switches("GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288"))

    def test_none_below_2_percent(self):
        self.assertEqual(passes.choose(rows([-1.9, 1, -0.5, 3, 0, -1, -1.99])), {})
        self.assertEqual(passes.choose(rows([5, 1, 2, 3, 1, 1, 1])), {})
        self.assertEqual(passes.choose(rows([-1.9, 0, 0, 0, 0, 0, 0], [-8, 0, 0, 0, 0, 0, 0])), {}, "1 token alone starts no second test")
        self.assertEqual(passes.choose(rows([-2.01, 0, 0, 0, 0, 0, 0])), switches("GGML_VK_RM_KQ_INT=2"))

    def test_the_best_shape_for_1_token_comes_along(self):
        # The last three shapes have no switch for 1 token, so what they show there cannot count.
        self.assertEqual(passes.choose(rows([0, -2.6, 0, 0, 0, 0, 0], [-4, -3, 1, 0, -9, -9, -9])),
                         switches("GGML_VK_RM_KQ_INT=4 GGML_VK_MMV_LARGE_M=12288"))
        self.assertEqual(passes.choose(rows([0, -2.6, 0, 0, 0, 0, 0], [-1, -1.5, 1, 0, -9, -9, -9])), switches("GGML_VK_RM_KQ_INT=4"))

    def test_a_laptop_that_warms_up(self):
        # Every run is 1% slower than the one before, so only the controls beside a shape show that it is faster.
        self.assertEqual(passes.choose(rows([0, 0, 0, 0, -2.8, 0, 0], drift=0.01)), switches("GGML_VK_MMVQ_LARGE_M=32"))
        for drift in (0.01, -0.01):
            self.assertEqual(passes.choose(rows([0] * 7, drift=drift)), {}, "a steady change alone is no gain")

    def test_failed_runs(self):
        self.assertEqual(passes.choose(rows([None, -2.2, None, None, 0, 0, None])), switches("GGML_VK_RM_KQ_INT=4"))
        self.assertEqual(passes.choose(rows([None] * 7)), {})


# ---------------------------------------------------------------- break

class Break(WithStandIn):
    def test_with_a_good_shape(self):
        good = "GGML_VK_RM_KQ_INT=2 GGML_VK_MMVQ_LARGE_M=12288"
        self.plan = {"drift": 0.002, good: {"8": -4}, "GGML_VK_GDN_DIRECT_STATE=1": {"8": -1.5, "1": -1}}
        self.command("break")
        text = self.summary("break")
        self.assertIn(f"Gets the second test:** `{good}`", text)
        self.assertRegex(text, r"\*\*Passed\.\*\* A pass of 8 tokens takes -(2\.9|3\.0) ms")
        self.assertIn("(-4.0%) on average, and it is shorter in 4 of 4 pairs. Needed: at least 3% less", text)
        self.assertNotIn("Ended early", text)
        self.assertEqual(len(self.steps()), 13 + 9 + 9)
        self.assertEqual(passes.last("choice.json"), switches(good))
        logs = "".join(p.read_text(encoding="utf-8") for p in passes.RESULTS.glob("*/*.log"))
        self.assertIn("loaded", logs)
        self.assertNotIn(str(Path.home()), logs + text, "saved files must not name private folders")
        self.assertGreater(next(passes.RESULTS.glob("*/conditions.csv")).read_text(encoding="utf-8").count("\n"), 3)

    def test_without_a_good_shape(self):
        self.plan = {shape(0): {"8": -1.9}, "GGML_VK_GDN_DIRECT_STATE=1": {"8": -0.5}}
        self.command("break")
        text = self.summary("break")
        self.assertIn("No second test,** because no shape saves 2% with 8 tokens", text)
        self.assertIn("**Not passed.** A pass of 8 tokens takes -1.0 ms", text)
        self.assertEqual((len(self.steps()), passes.last("choice.json")), (13 + 9, {}))

    def test_a_variant_may_fail(self):
        self.plan = {shape(1): {"8": -3}, "GGML_VK_RM_KQ_INT=4": {"8": -3.5}, shape(2): {"exit": 3},
                     shape(3): {"proof": " is not supported and has no effect", "8": -50}}
        self.command("break")
        text = self.summary("break")
        self.assertIn("16 per thread; 1 token: 1 row** failed: shapes-06 failed, exit code 3", text)
        self.assertIn("does not confirm GGML_VK_RM_KQ_INT=2", text)
        self.assertIn("Gets the second test:** `GGML_VK_RM_KQ_INT=4`", text)

    def test_a_control_must_not_fail(self):
        self.plan = {"control": {"exit": 5}}
        self.assertIn("shapes-02 failed, exit code 5", self.ended("break"))
        for part in ("Only 1 of 13 runs", "No choice", "Ended early"):
            self.assertIn(part, self.summary("break"))

    def test_stop(self):
        self.plan, said = {shape(1): {"sleep": 60}}, []

        def stop_the_fourth_run():
            while not any("loaded" in p.read_text(encoding="utf-8") for p in passes.RESULTS.glob("*/shapes-04.log")):
                time.sleep(0.1)
            start = time.monotonic()
            said.extend((passes.stop(), time.monotonic() - start))

        thread = threading.Thread(target=stop_the_fourth_run, daemon=True)
        thread.start()
        self.assertIn("somebody asked for it", self.ended("break"))
        thread.join(40)
        self.assertEqual(said[0], "stopped, the engine lock is free")
        self.assertLess(said[1], 5)
        for part in ("Only 3 of 13 runs", "Reason:** somebody asked for it"):
            self.assertIn(part, self.summary("break"))
        self.assertFalse((passes.RESULTS / passes.STOP).exists())

    def test_its_minutes_are_over(self):
        self.plan, start = {"control": {"sleep": 30}}, time.monotonic()
        self.assertIn("its 0.05 minutes were over", self.ended("break", "0.05"))
        self.assertLess(time.monotonic() - start, 8)

    def test_the_lid_closes(self):
        self.plan = {shape(0): {"sleep": 1.5}}
        threading.Timer(1.2, lambda: self.laptop.update(lid="closed")).start()
        self.assertIn("the lid is closed", self.ended("break"))
        self.assertIn("of 13 runs.**", self.summary("break"))

    def test_nothing_starts_beside_another_engine_or_a_stop_file(self):
        lock = self.dir / "IN-USE.txt"
        lock.write_text(f"another program, pid {os.getpid()}", encoding="utf-8")
        with self.assertRaisesRegex(passes.bench.RunError, "refused"):
            self.command("break")
        self.assertIn("nothing to stop", passes.stop())
        lock.unlink()
        (passes.RESULTS / passes.STOP).touch()
        self.assertIn("refused", self.ended("break"))
        self.assertEqual(list(passes.RESULTS.glob("*/")), [], "a refused start must not leave a folder behind")

    def test_it_is_still_the_one_from_before_its_first_run(self):
        """The shapes, the rule and the limits were committed on 24 December 2026, before the first run of our own build. Whoever changes
        them on purpose plans a new test, with its own prediction, and also changes the fingerprint here."""
        source = Path(passes.__file__).read_text(encoding="utf-8")
        parts = {x.name if hasattr(x, "name") else ast.unparse(x.targets[0]): ast.get_source_segment(source, x)
                 for x in ast.parse(source).body if isinstance(x, (ast.FunctionDef, ast.ClassDef, ast.Assign))}
        fixed = ("MODEL STATE FOR_8 FOR_1 SHAPES SAVES_PCT SAME_PCT CONTROL bench_cmd samples middle silent compare against fastest choose "
                 "judge_shapes judge_pairs shapes state confirm short_break").split()
        self.assertEqual(hashlib.sha256("\n".join(parts[x] for x in fixed).encode()).hexdigest()[:16], "9ae457b79b84f916")


# ---------------------------------------------------------------- confirm, helper and more

SHAPE = "GGML_VK_MMVQ_LARGE_M=12288 GGML_VK_RM_KQ_INT=2"


class Confirm(WithStandIn):
    """The second test of a shape decides which one the later tests take."""

    def test_passed(self):
        self.plan = {SHAPE: {"8": -8}}
        self.command("confirm", *SHAPE.split())
        self.assertIn("**Passed.**", self.summary("confirm"))
        self.assertEqual(passes.last("choice.json"), switches(SHAPE))

    def test_not_passed(self):
        self.chosen("choice.json", SHAPE)
        self.plan = {SHAPE: {"8": -2.9}}
        self.command("confirm", *SHAPE.split())
        self.assertIn("**Not passed.**", self.summary("confirm"))
        self.assertEqual(passes.last("choice.json"), {})

    def test_no_verdict_changes_nothing(self):
        self.chosen("choice.json", SHAPE)
        self.plan = {SHAPE: {"exit": 3}}
        self.command("confirm", *SHAPE.split())
        self.assertIn("**No verdict,**", self.summary("confirm"))
        self.assertEqual(passes.last("choice.json"), switches(SHAPE))


class Helper(WithStandIn):
    def test_a_guess_that_gets_faster_or_hardly_slower(self):
        self.chosen("choice.json", SHAPE)
        for percent, change in ((-5, r"-1\.[89] ms with our DFlash and -1\.[67]"), (2, r"\+0\.[78] ms with our DFlash and \+0\.[67]")):
            with self.subTest(percent):
                self.plan = {"drift": 0.01, SHAPE: {"guess": percent}}
                self.command("helper")
                self.assertRegex(self.summary("helper"), rf"\*\*Harmless\.\*\* A guess takes {change} ms with DFlux")
                self.assertIn(f"`{passes.text(switches(SHAPE))}`", self.summary("helper"))
                shutil.rmtree(next(passes.RESULTS.glob("*-helper")))

    def test_a_guess_that_gets_slower(self):
        four_rows = f"{SHAPE} GGML_VK_RM_STDQ_INT=4"
        self.plan = {four_rows: {"guess": 5}}
        self.command("helper", *four_rows.split())
        text = self.summary("helper")
        self.assertRegex(text, r"\*\*Not harmless\.\*\* A guess takes \+1\.[78] ms")
        self.assertIn("| q4_0_4096x12288 | 6, 5 times | 1.05 | +0.05 |", text)
        self.assertEqual(self.steps(), [f"helper-{i:02d}" for i in range(1, 6)])

    def test_no_verdict_without_the_switches(self):
        self.plan = {SHAPE: {"proof": None}}
        self.assertIn("does not confirm", self.ended("helper", *SHAPE.split()))
        self.assertIn("**No verdict,**", self.summary("helper"))

    def test_it_needs_a_shape(self):
        for test in ("helper", "more"):
            self.assertIn("no shape was chosen", self.ended(test))
        self.assertEqual(self.started, [])


class More(WithStandIn):
    def with_(self, extra):
        return passes.text(switches(f"{SHAPE} {extra}"))

    def test_a_further_shape_is_faster(self):
        self.chosen("choice.json", SHAPE)
        four, sixteen = self.with_("GGML_VK_RM_KQ_INT=4"), self.with_("GGML_VK_MMVQ_SUBGROUP=16")
        self.plan = {"drift": 0.003, SHAPE: {"8": -8}, four: {"8": -10}, sixteen: {"8": -9}}
        self.command("more")
        text = self.summary("more")
        self.assertRegex(text, r"\*\*4 rows is the fastest of them, -2\.\d%\.\*\* Next: `passes\.py confirm ")
        self.assertIn(f"confirm {four}`", text)
        self.assertEqual((len(self.steps()), text.count("| the shape chosen last |")), (11, 5))
        self.assertEqual(passes.last("choice.json"), switches(SHAPE), "only its second test may replace the shape")

    def test_none_is_faster(self):
        self.plan = {SHAPE: {"8": -8}, self.with_("GGML_VK_RM_KQ_INT=4"): {"8": -9}}
        self.command("more", *SHAPE.split())
        self.assertIn("**4 rows is the fastest of them, -1.1%.** That is not enough", self.summary("more"))


# ---------------------------------------------------------------- tiny

class Tiny(WithStandIn):
    LARGER = "GGML_VK_MMVQ_LARGE_M=32"

    def test_passed(self):
        self.plan = {"drift": 0.01, self.LARGER: {"tiny": 1.5}}
        self.command("tiny")
        text = self.summary("tiny")
        self.assertIn("**Passed.** With larger groups, these steps take -1.2", text)
        self.assertIn("All runs with: `no other switch`", text)
        self.assertEqual((text.count("| control |"), text.count("| larger groups |"), len(self.steps())), (4, 3, 7))
        self.assertEqual((passes.last("tiny.json"), passes.last("choice.json")), (switches(self.LARGER), {}))

    def test_not_passed_below_the_limit(self):
        self.plan = {"drift": 0.01, self.LARGER: {"tiny": 1.93}}
        self.command("tiny")
        self.assertIn("**Not passed.**", self.summary("tiny"))
        self.assertEqual([json.loads(p.read_text(encoding="utf-8")) for p in passes.RESULTS.glob("*/tiny.json")], [{}])

    def test_both_sides_get_the_chosen_shape(self):
        self.plan = {"GGML_VK_RM_KQ_INT=2": {"tiny": 2.6}, f"GGML_VK_RM_KQ_INT=2 {self.LARGER}": {"tiny": 1.6}}
        self.chosen("choice.json", "GGML_VK_RM_KQ_INT=2")
        self.command("tiny")
        self.assertIn("take -1.00 ms", self.summary("tiny"))
        self.assertIn("All runs with: `GGML_VK_RM_KQ_INT=2`", self.summary("tiny"))
        self.assertEqual((passes.last("choice.json"), passes.last("tiny.json")), (switches("GGML_VK_RM_KQ_INT=2"), switches(self.LARGER)))

    def test_not_needed_if_the_shape_has_larger_groups(self):
        self.chosen("choice.json", "GGML_VK_MMVQ_LARGE_M=12288")
        self.command("tiny")
        self.assertEqual(self.started, [])

    def test_no_verdict_without_all_matrices_or_the_switch(self):
        for entry, reason in (({"layers": 6}, "has 47 tiny matrices instead of 48"), ({"proof": None}, f"does not confirm {self.LARGER}")):
            with self.subTest(reason):
                self.plan = {self.LARGER: entry}
                self.assertIn(reason, self.ended("tiny"))
                self.assertIn("**No verdict,**", self.summary("tiny"))
                self.assertEqual(list(passes.RESULTS.glob("*/tiny.json")), [])
                shutil.rmtree(next(passes.RESULTS.glob("*-tiny")))

    def test_the_real_log(self):
        """The GPU log of E031, two passes of 8 tokens."""
        log = (passes.ROOT / "results/first-session/perf-logger/4-passes-grouped.log").read_text(encoding="utf-8")
        log = log[log.index("benchmark 2/3: warmup"):log.index("benchmark 3/3: warmup")]
        self.assertEqual([round(ms, 3) for ms in passes.tiny_ms(log)], [2.704, 2.673])


# ---------------------------------------------------------------- check

class Check(WithStandIn):
    USUAL = "GGML_VK_GDN_DIRECT_STATE=1 GGML_VK_MMV_MAX_COLS=32 GGML_VK_RM_KQ_INT=2"

    def test_the_same_steps_fail(self):
        self.plan = {"control": {"matrices": [3]}, self.USUAL: {"matrices": [3]}}
        self.command("check")
        for part in ("**Passed:**", "| matrices | with | 9/10 passed |", "| states | without | 10/10 passed |"):
            self.assertIn(part, self.summary("check"))

    def test_other_steps_fail(self):
        self.plan = {"control": {"matrices": [3]}, self.USUAL: {"matrices": [4]}}
        self.command("check")
        for part in ("**Not passed:**", "Fail only with the switches (matrices), 1 in total", "`MUL_MAT(type_a=q4_K,n=4)`"):
            self.assertIn(part, self.summary("check"))

    def test_no_verdict_after_a_crash(self):
        self.plan = {self.USUAL: {"exit": 3}}
        self.command("check")
        self.assertIn("**No verdict,**", self.summary("check"))

    def test_no_verdict_if_the_log_does_not_confirm_the_switches(self):
        self.plan = {self.USUAL: {"proof": None}}
        self.command("check")
        self.assertIn("Not confirmed by the log: GGML_VK_GDN_DIRECT_STATE=1", self.summary("check"))
        self.assertIn("**No verdict,**", self.summary("check"))

    def test_it_takes_the_chosen_shape(self):
        self.chosen("choice.json", "GGML_VK_MMVQ_LARGE_M=32")
        self.command("check")
        self.assertIn("`GGML_VK_GDN_DIRECT_STATE=1 GGML_VK_MMV_MAX_COLS=32 GGML_VK_MMVQ_LARGE_M=32`", self.summary("check"))
        self.assertIn("**Passed:**", self.summary("check"))

    def test_merged_steps_run_again_with_larger_groups(self):
        """The cases for merged steps have more than 32 rows, so one part raises the limit."""
        switched_on = "GGML_VK_GDN_DIRECT_STATE=1 GGML_VK_MMV_MAX_COLS=32 GGML_VK_MMVQ_LARGE_M=32 GGML_VK_RM_KQ_INT=4"
        self.plan = {switched_on.replace("LARGE_M=32", "LARGE_M=2048"): {"merged": [5]}}
        self.chosen("choice.json", "GGML_VK_RM_KQ_INT=4")
        self.chosen("tiny.json", "GGML_VK_MMVQ_LARGE_M=32")
        self.command("check")
        for part in (f"`{switched_on}`", "| merged | with | 10/10 passed |", "| merged-large | with | 9/10 passed |", "**Not passed:**",
                     "Fail only with the switches (merged-large), 1 in total"):
            self.assertIn(part, self.summary("check"))
        self.assertEqual(len(self.steps()), 12)

    def test_the_real_sizes(self):
        """A shape with larger groups for all of the 9B's matrices, but not for its word table."""
        self.chosen("choice.json", SHAPE)
        self.plan = {f"GGML_VK_GDN_DIRECT_STATE=1 GGML_VK_MMV_MAX_COLS=32 {SHAPE}": {"sizes": ["q5_K_8192x4096"]}}
        self.command("check")
        for part in ("| sizes | without | 18/18 passed |", "| sizes | with | 17/18 passed |", "Fail only with the switches (sizes), 1 in total",
                     "`MUL_MAT(name=q5_K_8192x4096)`", "**Not passed:**"):
            self.assertIn(part, self.summary("check"))
        self.assertNotIn("merged-large", self.summary("check"), "merged already runs with larger groups everywhere")
        cases = [x.split() for x in next(passes.RESULTS.glob("*/sizes.txt")).read_text(encoding="utf-8").splitlines()]
        rows = [int(x[2]) for x in cases if x[-1].startswith("q6_K")]
        self.assertEqual({len(x) for x in cases}, {27})
        self.assertTrue(max(rows) > 12288 >= sorted(rows)[-2], "both programs for this format have to run")

    def test_the_real_sizes_with_1_token(self):
        """Other programs compute a pass of 1 token. The cases with 8 tokens stay as they were."""
        self.plan = {self.USUAL: {"sizes-1": ["q4_K_4096x4096"]}}
        self.command("check")
        for part in ("| sizes | with | 18/18 passed |", "| sizes-1 | without | 18/18 passed |", "| sizes-1 | with | 17/18 passed |",
                     "Fail only with the switches (sizes-1), 1 in total", "**Not passed:**"):
            self.assertIn(part, self.summary("check"))
        eight, one = ([x.split() for x in next(passes.RESULTS.glob(f"*/{f}")).read_text(encoding="utf-8").splitlines()]
                      for f in ("sizes.txt", "sizes-1.txt"))
        self.assertEqual([(len(x), x[3], x[19]) for x in eight], [(27, "8", "8")] * 18)
        self.assertEqual(one, [[*x[:3], "1", *x[4:19], "1", *x[20:]] for x in eight])

    def test_no_verdict_if_a_real_size_gave_no_result(self):
        """Also if the same one is missing on both sides: 17 of 17 would look like a pass."""
        for problem in ("guard", "lost"):
            with self.subTest(problem):
                self.plan = {switches: {problem: ["q4_0_4096x4096"]} for switches in ("control", self.USUAL)}
                self.command("check")
                self.assertIn("| sizes | without | no result, see sizes-without.out and .log |", self.summary("check"))
                self.assertIn("**No verdict,**", self.summary("check"))
                shutil.rmtree(next(passes.RESULTS.glob("*-check")))

    def test_the_sizes_are_those_of_the_real_files(self):
        """Reads only the headers of the model files. Left out where they are missing."""
        def sizes(file):
            path = passes.ROOT / "models" / "gguf" / file
            if not path.exists():
                self.skipTest(f"{file} is not here")
            return Counter(matrices(path))

        names, last = {2: "q4_0", 8: "q8_0", 12: "q4_K", 13: "q5_K", 14: "q6_K"}, 16384
        real = {(names[kind], min(rows, last), columns) for name, kind, rows, columns in sizes("Qwen3.5-9B-Q4_K_M.gguf")
                if kind in names and name != "token_embd.weight"}
        self.assertEqual(real, set(passes.SIZES))
        for i, file in enumerate(("qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf", "qwen3.5-9b-dflux-Q4_0-d2t98k.gguf")):
            real = Counter()
            for name, kind, rows, columns in sizes(file):
                if kind == 2:
                    real["q4_0", min(rows, last), columns] += max(1, rows // last)
            self.assertEqual(real, {x: n[i] for x, n in passes.HELPERS.items() if n[i]}, file)

    def test_no_larger_groups_if_tiny_did_not_pass(self):
        self.chosen("tiny.json")
        self.command("check")
        self.assertIn(f"`{self.USUAL}`", self.summary("check"))
        self.assertIn("**Passed:**", self.summary("check"))
        self.assertEqual(self.steps(),
                         [f"{part}-{name}" for part in ("matrices", "merged", "sizes-1", "sizes", "states") for name in ("with", "without")])

    def test_the_larger_limit_wins(self):
        self.chosen("choice.json", "GGML_VK_MMVQ_LARGE_M=12288")
        self.chosen("tiny.json", "GGML_VK_MMVQ_LARGE_M=32")
        self.command("check")
        self.assertIn("GGML_VK_MMVQ_LARGE_M=12288`", self.summary("check"))


if __name__ == "__main__":
    if busy := passes.bench.lock_owner(passes.ROOT / passes.bench.LOCK):
        sys.exit(f"not now, an engine is in use: {busy}")
    unittest.main()
