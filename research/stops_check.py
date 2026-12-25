r"""Tests of stops.py. They need no model, no graphics unit and no engine: a pretend laptop stands in for all of that.

    python -B research\stops_check.py              everything, about half a minute
    python -B research\stops_check.py Verdicts     only this group

The pretend laptop has a clock of its own, so minutes pass in a moment. Its RAM heats up with the traffic. Whenever it is too hot, the
next slot of 125.44 ms is slow, for the graphics unit and the processor ("ram") or for the graphics unit alone ("gpu"). Do not run the
tests while a benchmark is running.
"""
import contextlib
import datetime as dt
import io
import itertools
import json
import os
import random
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["OPENBLAS_NUM_THREADS"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import stops  # noqa: E402

MS, GBS = {1: 166.8, 4: 172.6, 8: 193.0, 512: 3900.0}, {1: 30.6, 4: 29.5, 8: 28.5, 512: 5.0}  # 8 tokens: their weights, and 8% more
OPEN = {"laptop": lambda: {"lid": "open", "user": "away", "changes": []}, "on_ac": lambda: True, "memory": lambda: {"available_mib": 16000.0},
        "cpu_load": lambda: 1.0}


def tearDownModule():
    with contextlib.suppress(OSError):  # not empty, because another run of the tests still uses it
        (stops.ROOT / "research" / ".work").rmdir()


class Pretend:
    """kind: what a slow slot slows down. "ram": everything. "gpu": only the graphics unit. "own": the same, and only its own traffic
    counts as heat. "none": it never gets hot. "even": hot RAM makes the processor 15% slower without dips.
    depth: the speed in a slow slot. real: ms of real time per pass. longer: every pass takes so much longer, whatever the heat, and starting:
    only the first so many passes do."""

    def __init__(self, minutes, kind="ram", depth=0.615, seed=0, warm=0.0, real=0.0, limit=24.5, noise=0.004, longer=1.0, starting=10 ** 9):
        self.longer, self.starting = longer, starting
        self.t, self.end, self.kind, self.depth, self.real, self.limit, self.noise = 0.0, 60e3 * minutes, kind, depth, real, limit, noise
        self.random, self.phase, self.k, self.slow = np.random.default_rng(seed), random.Random(seed).random() * 125, None, False
        self.heat, self.sensors, self.pings, self.closed = np.array([0.0, warm * 24.5]), [], None, False

    def now(self):
        return self.t

    def check(self):
        if self.t > self.end:
            raise stops.Ended("its time was over")
        if (stops.OUT / stops.STOP).exists():
            raise stops.Ended("somebody asked for it")

    def _slot(self):
        k = int((self.t - self.phase + 1e-6) // 125.44)  # a little more, or rounding could keep the clock at a border for ever
        if k != self.k:
            self.k = k
            hot = self.heat @ (0.25, 0.75) + 0.3 * self.random.standard_normal() > self.limit
            self.slow = bool(hot and self.kind != "none")
        return self.phase + (k + 1) * 125.44 - self.t

    def _pass_time(self, ms, traffic):
        self.heat += (traffic - self.heat) * -np.expm1(-ms / np.array([12e3, 150e3]))
        self.t += ms

    def _work(self, work, traffic):
        while work > 1e-6:
            left = self._slot()
            speed = self.depth if self.slow else 1.0
            step = min(left, work / speed)
            if self.pings is not None:
                for at in np.arange(0, step, 2.6):
                    wait = 1.0 if not self.slow else 1.5 if self.kind == "ram" else 0.8
                    self.pings.append((self.t + at, 6.5 * wait * np.exp(0.2 * self.random.standard_normal())))
            self._pass_time(step, traffic * speed)
            work -= step * speed

    def gpu(self, tokens=1):
        self.check()
        if self.real:
            time.sleep(self.real / 1e3)
        start = self.t
        self.starting -= 1
        self._work(MS[tokens] * (1 + self.noise * self.random.standard_normal()) * (self.longer if self.starting >= 0 else 1), GBS[tokens])
        return start, self.t - start

    def wait(self, ms):
        self.check()
        self._pass_time(ms, 0.0)

    def read(self, seconds):
        self.check()
        start, values = self.t, []
        for _ in range(int(1e3 * seconds / stops.BIN)):
            point = 0.0
            for _ in range(5):
                self._slot()
                speed = self.depth if self.slow and self.kind == "ram" else 0.85 if self.kind == "even" and self.heat[1] > 15 else 1.0
                point += 33.7 * speed / 5
                self._pass_time(stops.BIN / 5, 33.7 * speed if self.kind != "own" else 0.0)
            values.append(point * (1 + 0.03 * self.random.standard_normal()) * (0.5 if self.random.random() < 0.01 else 1))  # hiccups
        return start, np.array(values)

    def ping(self, on):
        pings, self.pings = self.pings, [] if on else None
        return pings

    def close(self):
        self.closed = True


class Case(unittest.TestCase):
    """Lock, results and the state of the laptop are the test's own."""

    def setUp(self):
        work = stops.ROOT / "research" / ".work"  # git leaves folders with this name out, also after a crash
        work.mkdir(exist_ok=True)
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory(dir=work, prefix="stops-check-")))
        self.enterContext(mock.patch.object(stops, "OUT", self.dir / "stops"))
        self.enterContext(mock.patch.multiple(stops.bench, LOCK=str(self.dir / "IN-USE.txt"), other_engines=lambda: ""))
        self.enterContext(mock.patch.multiple(stops.winsys, **OPEN))
        self.enterContext(mock.patch.object(stops, "SCAN", (dt.time(23, 59, 59), dt.time(0, 0))))  # so that the tests also work at 3:30
        self.fill = self.enterContext(mock.patch.object(stops, "fill"))
        self.out = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.out))

    def tearDown(self):
        self.assertFalse((self.dir / "IN-USE.txt").exists(), "the lock was left behind")

    def play(self, part, slow_loads=0, **options):
        """Runs a part on a pretend laptop, on which every pass takes longer after the first slow_loads loads. Returns its record and the
        laptop after the last load."""
        self.made = []

        def laptop(minutes):
            self.made.append(Pretend(minutes, **({"longer": 1.07} if len(self.made) < slow_loads else {}), **options))
            return self.made[-1]
        return stops.run(part, laptop), self.made[-1]


class Verdicts(Case):
    def verdict(self, part="decide", **options):
        r, laptop = self.play(part, **options)
        self.assertTrue(laptop.closed)
        self.assertIsNone(r["ended_early"])
        self.assertLess(laptop.t, 60e3 * stops.MINUTES[part] - 30e3, "no time left to load the model")
        return "\n".join(r["verdict"]), r

    def test_ram_side(self):
        for seed in range(4):
            text, r = self.verdict(kind="ram", seed=seed, warm=0.5 * (seed % 2))
            self.assertIn("**RAM SIDE", text)
            self.assertIn("both have about the same ceiling", text)
            self.assertTrue(r["same_clock"], text)
            self.assertGreater(r["ping_ratio"], 1.3)

    def test_graphics_side(self):
        for seed in range(4):
            text, r = self.verdict(kind="gpu", seed=seed)
            self.assertIn("**GRAPHICS SIDE", text)
            self.assertNotIn("only its own traffic", text)
            self.assertLess(r["ping_ratio"], 0.95)

    def test_graphics_side_that_the_processor_does_not_heat(self):
        """While the processor reads, the graphics unit recovers. That is an answer too, and no reason for "no verdict"."""
        for seed in range(2):
            text, _ = self.verdict(kind="own", seed=seed)
            self.assertIn("**GRAPHICS SIDE", text)
            self.assertIn("only its own traffic counts", text)

    def test_other_depths(self):
        for depth, words in ((0.5, "the processor has a lower ceiling"), (0.75, "the processor has a higher ceiling")):
            text, _ = self.verdict(kind="ram", depth=depth, seed=3)
            self.assertIn(words, text)

    def test_evenly_slower_processor_is_undecided(self):
        text, _ = self.verdict(kind="even", seed=1)
        self.assertIn("**UNDECIDED", text)

    def test_a_cold_laptop_gives_no_verdict(self):
        text, r = self.verdict(kind="none")
        self.assertIn("NO VERDICT", text)
        self.assertGreater(r["heated_s"], stops.HEAT_S)

    def test_slowly_heating_still_fits_into_the_time(self):
        for part in stops.PARTS:
            _, laptop = self.play(part, limit=26.5)
            self.assertLess(laptop.t, 60e3 * stops.MINUTES[part] - 30e3, part)

    def test_rests(self):
        text, r = self.verdict("rests", seed=2)
        self.assertIn("**RESTS DO NOT PAY", text)
        self.assertIn("like standing idle", text)
        self.assertEqual(len(r["rests"]), 15)

    def test_rests_that_pay(self):
        """If a rest switched the slow slots off for a long time, the verdict would say so."""
        real_wait = Pretend.wait

        def wait(self, ms):
            real_wait(self, ms)
            self.heat[:] = 0
        with mock.patch.object(Pretend, "wait", wait):
            self.assertIn("**RESTS PAY, best: 0.5 s", self.verdict("rests", seed=2)[0])

    def test_traffic(self):
        text, r = self.verdict("traffic", seed=4)
        self.assertIn("GB/s ARE FREE", text)
        self.assertEqual(len(r["levels"]), 6)
        self.assertIn("8 tokens heat the RAM more", text)

    def test_traffic_without_extra_heat(self):
        with mock.patch.dict(GBS, {8: 26.4}):  # only their weights
            self.assertIn("8 tokens heat the RAM hardly more", self.verdict("traffic", seed=4)[0])

    def test_a_ram_that_stays_slow_all_the_time(self):
        """So hot that even slow slots do not cool it. The depth then comes from the reading before the heating up."""
        real = Pretend._slot

        def slot(self):
            left = real(self)
            self.slow = self.slow or self.t > 60e3
            return left
        with mock.patch.object(Pretend, "_slot", slot):
            self.assertIn("**RAM SIDE", self.verdict(kind="ram", seed=1, warm=0.9)[0])

    def test_a_saved_run_gets_the_same_verdict_again(self):
        _, r = self.verdict(kind="ram", seed=5)
        file, = (self.dir / "stops").glob("*.json")
        with mock.patch.object(sys, "argv", ["stops.py", "show", str(file)]):
            before = len(self.out.getvalue())
            stops.main()
        self.assertEqual(self.out.getvalue()[before:].strip(), "\n".join(r["verdict"]).strip())

    def test_the_record_says_nothing_about_people_or_folders(self):
        self.play("decide", seed=6)
        text = next((self.dir / "stops").glob("*.json")).read_text(encoding="utf-8")
        for word in ("away", "present", '"user"', "Users", "C:\\\\"):
            self.assertNotIn(word, text)


class Finding(Case):
    """The functions that find slots and dips."""

    def passes(self, seed=0, n=150, tokens=1, share=0.45, noise=0.004, clock=125.44):
        rng, t, out = np.random.default_rng(seed), 1000.0, []
        first, slow = rng.uniform(0, clock), rng.random(2000) < share
        for _ in range(n):
            work, start = MS[tokens] * (1 + noise * rng.standard_normal()), t
            while work > 1e-9:
                k = int((t - first + 1e-6) // clock)
                speed = stops.DEEP if slow[k] else 1
                step = min(first + (k + 1) * clock - t, work / speed)
                t, work = t + step, work - step * speed
            out.append((start, t - start))
            t += 0.03
        return out, first, slow

    def test_clock_and_slots(self):
        for seed in range(6):
            passes, first, slow = self.passes(seed)
            T, start, error, found = stops.slots(passes, MS[1])
            self.assertAlmostEqual(T, 125.44, delta=0.1)
            self.assertLess(abs((start - first + T / 2) % T - T / 2), 6)
            shift = round((start - first) / T)
            right = np.mean([bool(slow[k + shift]) == bool(v) for k, v in found.items() if 0 <= k + shift < 2000])
            self.assertGreater(right, 0.93)
            mixed = [(p[0], ms) for p, ms in zip(passes, np.random.default_rng(1).permutation([p[1] for p in passes]))]
            starts = np.cumsum([1000.0] + [p[1] + 0.03 for p in mixed])[:-1]
            self.assertGreater(stops.slots(list(zip(starts, [p[1] for p in mixed])), MS[1])[2], 1.8 * error)

    def test_a_pause_between_passes(self):
        """The clock goes on while nothing runs, or while the processor reads."""
        for seed in range(4):
            a, first, _ = self.passes(seed, 130)
            T, start, _, _ = stops.slots(a[:40] + a[80:], MS[1])
            border = stops.near(T, start, a[60][0])
            self.assertLess(abs(border - stops.near(125.44, first, border)), 8)

    def test_the_hot_series_of_24_december(self):
        """Real passes of 1 token: the clock is there, and it is gone if the same passes come in another order."""
        rows = json.loads((stops.ROOT / "results" / "first-session" / "083107_hot-passes.json").read_text(encoding="utf-8"))["rows"]
        ms = np.array(rows[6]["samples_ns"]) / 1e6

        def line(lengths):
            return list(zip(np.cumsum([0.0, *(lengths + 0.028)])[:-1], lengths))
        T, _, error, found = stops.slots(line(ms), 166.8)
        self.assertAlmostEqual(T, 125.44, delta=0.12)
        self.assertGreater(stops.slots(line(np.random.default_rng(2).permutation(ms)), 166.8)[2], 1.25 * error)
        self.assertTrue(0.4 < np.mean(list(found.values())) < 0.6)

    def test_share(self):
        for share in (0.0, 0.2, 0.5, 1.0):
            passes, first, slow = self.passes(1, 400, share=share)
            a, b = (int((t - first) // 125.44) for t in (passes[0][0], passes[-1][0]))
            self.assertAlmostEqual(stops.share(passes, MS[1]), slow[a:b].mean(), delta=0.02)

    def test_full_speed_on_a_laptop_that_is_already_slow(self):
        self.assertAlmostEqual(stops.full_speed(self.passes(2, 300, share=0.5)[0]), MS[1], delta=1.5)

    def test_dips(self):
        rng = np.random.default_rng(0)
        flat = 33.7 * (1 + 0.03 * rng.standard_normal(1600))
        flat[rng.integers(0, 1600, 30)] *= 0.3  # hiccups of 5 ms
        self.assertEqual(stops.dips(0.0, flat)["slow"], 0)
        t = (np.arange(1600) + 0.5) * stops.BIN + 5000
        slots = ((t - 40) // 125.44).astype(int)
        slow = rng.random(slots.max() + 1) < 0.4
        d = stops.dips(5000.0, flat * np.where(slow[slots], 0.615, 1), 33.7)
        self.assertAlmostEqual(d["slow"], slow[slots].mean(), delta=0.04)
        self.assertAlmostEqual(d["depth"], 0.615, delta=0.02)
        self.assertLess(abs(d["border"] - stops.near(125.44, 40, d["border"])), 6)
        self.assertGreater(d["explained"], 0.7)

    def test_a_reading_that_is_slow_all_the_time(self):
        d = stops.dips(0.0, np.full(1600, 20.7), 33.7)
        self.assertEqual(d["slow"], 1)
        self.assertAlmostEqual(d["depth"], 0.614, delta=0.001)
        self.assertAlmostEqual(d["level"], 20.7, delta=0.001)
        self.assertNotIn("clock", d)

    def test_curve_keeps_every_byte(self):
        pieces = [[(t, t + 0.9) for t in np.arange(100 + 0.3 * me, 199, 1.0)] for me in range(4)]
        gbs = stops.curve(pieces, 100.0, 200.0)
        self.assertAlmostEqual(gbs.sum() * stops.BIN * 1e6, sum(map(len, pieces)) * stops.PIECE, delta=stops.PIECE / 1e3)
        self.assertEqual(len(gbs), 20)


class Around(Case):
    """Starting, refusing and stopping."""

    def refused(self, why, part="decide", now=None):
        self.assertIn(why, stops.refusal(part, now) or "")

    def test_it_starts_on_a_ready_laptop(self):
        self.assertIsNone(stops.refusal("decide"))

    def test_refusals(self):
        with mock.patch.object(stops.winsys, "laptop", lambda: {"lid": "closed"}):
            self.refused("lid")
        with mock.patch.object(stops.winsys, "on_ac", lambda: False):
            self.refused("charger")
        with mock.patch.object(stops.winsys, "memory", lambda: {"available_mib": 11000.0}):
            self.refused("RAM")
        with mock.patch.object(stops.bench, "other_engines", lambda: "llama-server.exe (pid 1)"):
            self.refused("llama-server")
        stops.OUT.mkdir()
        (stops.OUT / stops.STOP).touch()
        self.refused("Delete it first")
        with self.assertRaises(stops.Ended):
            stops.run("decide", Pretend)
        self.assertEqual(list(stops.OUT.glob("*.json")), [])

    def test_the_time_of_the_virus_scan(self):
        with mock.patch.object(stops, "SCAN", (dt.time(3, 25), dt.time(4, 20))):
            for clock, free in (("03:15", True), ("03:17", False), ("03:25", False), ("04:19", False), ("04:20", True), ("23:59", True)):
                now = dt.datetime.fromisoformat(f"2026-12-25T{clock}:00")
                self.assertEqual(stops.refusal("decide", now) is None, free, clock)

    def test_slow_memory_is_filled_and_loaded_again(self):
        for slow in range(3):
            r, _ = self.play("decide", slow, warm=0.9)
            self.assertIsNone(r["ended_early"])
            self.assertEqual([ms > 180 for ms in r["probes"]], [True] * slow + [False])
            self.assertEqual(self.fill.call_count, slow + 1)
            self.assertTrue(all(laptop.closed for laptop in self.made))
            self.assertLess(r["base"], 168)
            self.fill.reset_mock()

    def test_three_slow_loads_end_it(self):
        r, _ = self.play("decide", 3)
        self.assertEqual((len(self.made), len(r["probes"]), self.fill.call_count), (3, 3, 3))
        self.assertTrue(all(laptop.closed for laptop in self.made))
        self.assertIn("another reason than heat", r["ended_early"])
        self.assertIn("NO VERDICT", "\n".join(r["verdict"]))
        self.assertEqual(len(list(stops.OUT.glob("*.json"))), 1)

    def test_a_slow_start_of_some_seconds_does_not_count(self):
        r, _ = self.play("decide", warm=0.9, longer=1.07, starting=28)
        self.assertEqual(len(r["probes"]), 1)

    def test_some_longer_passes_do_not_count(self):
        """Heat and other programs make some passes longer, slow memory all of them. Here it is three of four, by a quarter."""
        real, count = Pretend.gpu, itertools.count()

        def gpu(self, tokens=1):
            start, ms = real(self, tokens)
            return start, ms * (1.25 if tokens == 4 and next(count) % 4 else 1)
        with mock.patch.object(Pretend, "gpu", gpu):
            r, _ = self.play("decide", warm=0.9)
        self.assertIsNone(r["ended_early"])
        self.assertEqual(len(r["probes"]), 1)
        self.assertLess(r["probes"][0], 175)

    def test_filling_that_fails(self):
        self.fill.side_effect = stops.Ended("filling the RAM failed")
        with self.assertRaises(IndexError):  # nothing was loaded
            self.play("decide")
        saved = json.loads(next(stops.OUT.glob("*.json")).read_text(encoding="utf-8"))
        self.assertIn("filling the RAM failed", saved["ended_early"])

    def test_the_lock_of_somebody_else(self):
        with stops.bench.engine_lock("another test"):
            with self.assertRaises(stops.bench.RunError):
                stops.run("decide", Pretend)
            self.assertIn("nothing to stop", stops.stop())

    def test_stop_ends_it_within_seconds(self):
        for part in stops.PARTS:
            with self.subTest(part):
                done = []
                thread = threading.Thread(target=lambda: done.append(stops.run(part, lambda m: Pretend(m, real=20.0))))
                thread.start()
                while not (self.dir / "IN-USE.txt").exists():
                    time.sleep(0.01)
                time.sleep(0.5)
                begin = time.monotonic()
                self.assertEqual(stops.stop(), "stopped, the engine lock is free")
                self.assertLess(time.monotonic() - begin, 3)
                thread.join(5)
                self.assertEqual(done[0]["ended_early"], "somebody asked for it")
                self.assertIn("NO VERDICT", "\n".join(done[0]["verdict"]))
                self.assertFalse((stops.OUT / stops.STOP).exists())

    def test_nothing_to_stop(self):
        self.assertIn("nothing to stop", stops.stop())

    def test_an_early_end_keeps_what_was_measured(self):
        r, _ = self.play("decide", kind="ram", warm=0.9)
        self.assertEqual(len(r["turns"]), 6)
        with mock.patch.dict(stops.MINUTES, {"decide": 1.7}):
            r, _ = self.play("decide", kind="ram", warm=0.9)
        self.assertEqual(r["ended_early"], "its time was over")
        self.assertGreater(len(r["heating"]), 50)
        self.assertTrue(1 <= len(r["turns"]) <= 3)
        self.assertIn("NO VERDICT: it ended too early", "\n".join(r["verdict"]))


class RealParts(Case):
    """The parts that touch the real RAM, for a moment and with one thread. No engine."""

    def laptop(self):
        lap = object.__new__(stops.Laptop)
        lap.zero, lap.end, lap.why, lap.used, lap.pinging = time.perf_counter(), 60e3, None, 0, False
        lap.block = np.arange(16 << 20, dtype=np.int32)  # 64 MiB
        lap.lines = np.random.default_rng(1).integers(0, len(lap.block) // 16, (64, 256)) * 16
        return lap

    def test_reading(self):
        with mock.patch.object(stops, "THREADS", 1):
            start, gbs = self.laptop().read(0.3)
        self.assertEqual(len(gbs), 60)
        self.assertTrue(1 < np.median(gbs) < 41.6, np.median(gbs))

    def test_ping(self):
        lap = self.laptop()
        lap.ping(True)
        time.sleep(0.3)
        pings = lap.ping(False)
        self.assertGreater(len(pings), 30)
        self.assertTrue(0.5 < np.median([us for _, us in pings]) < 500)

    def test_the_lid_ends_it(self):
        lap = self.laptop()
        lap.why = "the lid is closed"
        with self.assertRaises(stops.Ended):
            lap.check()

    def test_the_structures_of_the_engine(self):
        """word_table_test.py checks its structures against the official llama.dll. No model is loaded."""
        import word_table_test
        _, lib, _, _ = word_table_test.library()
        self.assertTrue(all(hasattr(lib, name) for name in ("llama_decode", "llama_synchronize", "llama_memory_clear")))
        self.assertIn("llama.cpp-b13683-vulkan", str(word_table_test.ENGINE))


if __name__ == "__main__":
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x4000)  # below normal
    unittest.main(verbosity=1)
