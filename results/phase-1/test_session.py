r"""Tests of session.py, report.py and the lists beside them and in results\e047-e048, with the stand-in engine of the harness. They start no real
engine and write only to a temporary folder of the harness.

    python -B results\phase-1\test_session.py [name of a class or test]

Lists, NightList and Small take a second, Work about 5 minutes, Night and NightRehearsal about 4. Rehearsal goes through every real block and the
commands of plan.md with the stand-in engine, about 20 minutes. Never beside a timed run.
The variable PHASE1_HARNESS names another folder than bench, for example bench-next.
"""
import contextlib
import csv
import datetime as dt
import io
import json
import re
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import session  # noqa: E402, puts the harness on the path
import report  # noqa: E402
import bench  # noqa: E402
import clock_probe  # noqa: E402
import compare  # noqa: E402
import test_bench  # noqa: E402, for its laboratory
import watched_run  # noqa: E402
import winsys  # noqa: E402

HERE, ROOT = session.HERE, session.ROOT
BLOCKS = session.load_blocks()
NOW = [b for b in BLOCKS if "later" not in b]  # the others start only if their name is given
NIGHT = ROOT / "results/e047-e048"
PLAN = (HERE / "plan.md").read_text(encoding="utf-8")
LEDGER = (ROOT / "experiments/LEDGER.md").read_text(encoding="utf-8")
ROWS = {*range(1, 10), 13, 16, 17, *range(19, 30)}  # Phase 1


def full_config(folder):
    """The configuration with the new entries, as if somebody had copied them in. Read by the harness itself."""
    text = (bench.BENCH / "config.toml").read_text(encoding="utf-8")
    new = (HERE / "new-entries.toml").read_text(encoding="utf-8").split("[runs]\n", 1)[1]
    wanted = re.findall(r"^([\w-]+)\s*= \{", new, re.M)
    if not any(re.search(rf"^{name}\s*=", text, re.M) for name in wanted):
        before, mark, after = text.partition("# ---------------------------------------------------------------- smoke tests\n")
        assert mark
        text = f"{before}{new}\n{mark}{after}"
    path = folder / "config.toml"
    path.write_text(text, encoding="utf-8")
    return bench.load_config(path), wanted


def section(title):
    """This part of the plan, up to the next heading of the same level."""
    return PLAN.split(f"\n## {title}", 1)[1].split("\n## ", 1)[0]


def named_in(title):
    """The runs in the first column of the tables of this part."""
    return {name for cell in re.findall(r"^\| ([^|]+) \|", section(title), re.M) for name in re.findall(r"`([\w-]+)`", cell)}


def bench_tests(run):
    """The tests of a llama-bench run: (kind, tokens, tokens already in the chat)."""
    return {(key, n, depth) for key in ("n_prompt", "n_gen") for n in run.get(key) or [] for depth in run.get("n_depth") or [0]}


class Lists(test_bench.Folder):
    """blocks.toml, new-entries.toml, plan.md and the ledger belong together."""

    def setUp(self):
        super().setUp()
        self.cfg, self.new = full_config(self.dir)

    def test_every_block_can_run(self):
        self.assertEqual(session.problems(self.cfg, BLOCKS), [])
        self.assertEqual(len({b["id"] for b in BLOCKS}), len(BLOCKS))
        for b in BLOCKS:
            todo = session.steps(b)
            self.assertLessEqual(session.minutes(b), 300 if b.get("rounds", 1) > 2 else 120, b["id"])
            self.assertEqual(todo[0]["run"], todo[session.timed(b) - b.get("baselines", 1)]["run"], "the baseline comes again")
            self.assertGreater(session.timed(b), 2)
            for s in todo[:session.timed(b)]:
                run = session.prepared(self.cfg, b, s)
                answers = bench.repetitions(self.cfg, run) * (len(self.cfg["prompt_sets"][run["prompt_set"]]) if run["engine"] != "llama-bench" else 1)
                self.assertGreaterEqual(answers, bench.MIN_ANSWERS, s["run"])

    def test_every_comparison_is_possible(self):
        """Both sides measure the same thing with the same prompts, and the harness finds a test in common."""
        for b in BLOCKS:
            names = [r["run"] for r in b["runs"]]
            self.assertEqual(len(set(names)), len(names), b["id"])
            compared = {n for pair in report.pairs(b) for n in pair}
            for name, other in report.pairs(b):
                self.assertIn(other, names)
                x, y = (session.prepared(self.cfg, b, next(s for s in session.steps(b) if s["run"] == n)) for n in (name, other))
                for key in ("engine", "mode", "prompt_set") if x["engine"] != "llama-bench" else ("engine",):
                    self.assertEqual(x[key], y[key], (b["id"], name, other))
                self.assertTrue(x["engine"] != "llama-bench" or bench_tests(x) & bench_tests(y), (b["id"], name, other))
            self.assertEqual(set(names[b.get("baselines", 1):]) - compared, set(), "a run without any comparison")

    def test_the_new_entries_are_all_used(self):
        self.assertGreater(len(self.new), 5)
        used, by_hand = {r["run"] for b in BLOCKS for r in b["runs"]} | named_in("What waits"), section("Row 4")
        self.assertEqual([n for n in self.new if n not in used and not re.search(rf" {n} ", by_hand)], [])

    def test_the_plan_shows_this_list(self):
        self.assertTrue(session.overview(NOW) in PLAN, session.overview(NOW))

    def test_the_first_contact_with_a_real_engine(self):
        """The command in the plan covers every flag that is marked as untried, except those that need a real helper."""
        names = re.search(r"bench\.py run ([^\n]+) --smoke", PLAN)[1].split()
        used = {s["run"] for b in NOW for s in session.steps(b)}
        self.assertEqual(set(names) - used, set())

        def flags(name):
            return {x.split()[0] for x in bench.untried(self.cfg, bench.find_run(self.cfg, name))}
        for name in names:
            bench.smoke_version(self.cfg, bench.find_run(self.cfg, name))
        later = {x for name in used for x in flags(name)} - {x for name in names for x in flags(name)}
        self.assertEqual({x for x in later if f"`{x}`" not in PLAN.split("## Start", 1)[0]}, set())

    def test_nothing_is_left_out_silently(self):
        """Every entry of Phase 1 is in a block, or the plan says why it waits or is left out."""
        waits, left_out = named_in("What waits"), named_in("Left out")
        used = {s["run"] for b in BLOCKS for s in session.steps(b)}  # the blocks that wait are among them
        entries = {name for name, run in self.cfg["runs"].items() if run.get("row") in ROWS - {4}}  # row 4 is done by hand
        self.assertEqual(entries - used - waits - left_out, set())
        self.assertEqual((waits & left_out, (waits | left_out) & used), (set(), set()), "named twice, or named and still in a block")
        self.assertEqual((waits | left_out) - entries, set(), "unknown names")
        blocks = dict(re.findall(r"^\| ([\w-]+) \| (\d+) \|", section("What waits"), re.M))
        self.assertEqual(blocks, {b["id"]: f"{session.minutes(b):.0f}" for b in BLOCKS if b not in NOW}, "the blocks that wait, with their minutes")
        self.assertEqual({row for row in ROWS if not re.search(rf"^\| {row}(, K\d)? \|", PLAN, re.M)}, set(), "rows that the plan does not mention")

    def test_every_block_has_its_predictions(self):
        rows = {m[1]: m[0] for m in re.finditer(r"^\| (E\d{3}) \|.*$", LEDGER, re.M)}
        for b in BLOCKS:
            for row in b["ledger"]:
                self.assertTrue(row in rows, f"{row} is missing")
                self.assertTrue("results\\phase-1" in rows[row], f"{row} does not point here")
                self.assertTrue(re.search(rf"[Bb]locks? [^|]*\b{re.escape(b['id'])}\b", rows[row]), f"{row} does not name block {b['id']}")


SMALL = """
[[block]]
id = "a"
title = "First"
ledger = ["E900"]
set = "short"
runs = [
    { run = "server-default", min = 1 },
    { run = "server-fa-off", min = 1 },
    { run = "server-ctx32k", min = 1 },
]
quality = [
    { run = "server-cpu", min = 1, reference = true },
    { run = "server-fa-off", min = 1 },
]

[[block]]
id = "b"
title = "Second"
ledger = ["E901"]
rounds = 3
change = { n_prompt = [512] }
runs = [
    { run = "bench-default", min = 1 },
    { run = "bench-ub128", min = 1 },
]
"""


class Calls(test_bench.Lab):
    """Whole calls of session.py."""
    blocks = SMALL

    def setUp(self):
        folder = test_bench.Folder()
        folder.setUp()  # only for the moment, to read the configuration with the new entries
        try:
            cfg, _ = full_config(folder.dir)
        finally:
            folder.doCleanups()
        with mock.patch.object(test_bench, "CONFIG", cfg):
            super().setUp()
        self.here = self.dir / "phase-1"
        self.here.mkdir()
        (self.here / "blocks.toml").write_text(self.blocks, encoding="utf-8")
        (self.here / "plan.md").write_text("The plan\n", encoding="utf-8")
        self.probes, self.clock = 0, 0
        self.ahead = dt.datetime.combine(dt.date.today(), dt.time(12)) - dt.datetime.now()  # at noon, far from the closed hours

        def probe():
            self.probes += 1
            return self.clock
        for p in (mock.patch.object(session, "HERE", self.here), mock.patch.object(session, "NO_COOLING_S", 0),
                  mock.patch.object(session, "now", lambda: dt.datetime.now() + self.ahead),
                  mock.patch.object(clock_probe, "probe", probe), mock.patch.object(session.ctypes, "windll", mock.MagicMock())):
            p.start()
            self.addCleanup(p.stop)

    def go(self, *args):
        self.out = io.StringIO()
        self.out.reconfigure = lambda **_: None
        with contextlib.redirect_stdout(self.out):
            code = session.main(list(args))
        self.assertFalse((self.dir / bench.LOCK).exists(), "the lock is still there")
        self.assertEqual([p for p in (self.dir / "work").iterdir()], [], "temporary files left behind")
        return code

    def state(self, block):
        return json.loads((self.here / "state.json").read_text(encoding="utf-8"))["blocks"].get(block)

    def ran(self, block):
        return [(r["step"], r["name"], r["status"]) for r in self.state(block)["runs"]]

    def records(self):
        return sorted((self.dir / "results" / "raw").glob("*Z_*.json"))

    def during(self, name, what, times=1, before=False):
        """Calls what() right after the engine of this run has started, or right before, for the first few times."""
        left, launch = [times], test_bench.Standin.launch

        def hook(engine, cmd):
            now = engine.run["name"] == name and left[0]
            left[0] -= bool(now)
            if now and before:
                what(engine)
            launch(engine, cmd)
            if now and not before:
                what(engine)
        p = mock.patch.object(test_bench.Standin, "launch", hook)
        p.start()
        self.addCleanup(p.stop)


class Work(Calls):
    def test_works_through_the_list_and_remembers_it(self):
        self.assertEqual(self.go(), 0, self.out.getvalue())
        self.assertEqual(self.ran("a"), [(0, "server-default", "ok"), (1, "server-fa-off", "ok"), (2, "server-ctx32k", "ok"), (3, "server-default", "ok"),
                                         (4, "server-cpu", "ok"), (5, "server-fa-off", "ok")])
        self.assertEqual([n for _, n, _ in self.ran("b")], ["bench-default", "bench-ub128"] * 3 + ["bench-default"])
        self.assertEqual(self.probes, 2, "one check of the clock per block")
        records = [json.loads(p.read_text(encoding="utf-8")) for p in self.records() if "quality-reference" not in p.name]
        sessions = {r["config"]["name"]: r["session"] for r in records if r["kind"] != "quality"}
        self.assertEqual(sessions["server-fa-off"], sessions["server-default"])
        self.assertNotEqual(sessions["server-default"], sessions["bench-default"], "a session per block")
        self.assertTrue(all(r["session"].endswith("-quality") == (r["kind"] == "quality") for r in records))
        self.assertEqual({tuple(r["config"]["n_prompt"]) for r in records if r["config"]["engine"] == "llama-bench"}, {(512,)}, "change reaches both sides")
        self.assertEqual({r["config"]["prompt_set"] for r in records if r["config"]["name"] == "server-ctx32k"}, {"short"})
        text = (self.here / "results.md").read_text(encoding="utf-8")
        for expected in ("## Block a: First", "| `server-fa-off` | `server-default` | writing, tok/s |", "factual ", "| passed |", "## Block b: Second",
                         "| `bench-ub128` | `bench-default` |", "pp512 ", "one round, indicative only", "Session `"):
            self.assertIn(expected, text)
        self.assertNotIn("failed", text)
        self.assertEqual({p.name.split("_phase-1-")[1] for p in (self.dir / "results/raw/plans").glob("*_phase-1-*")}, set(session.PLAN))
        before = self.records()
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.records(), before, "nothing is measured twice")
        self.assertEqual(self.go("--list"), 0)
        self.assertEqual(self.out.getvalue().count("| yes, 20"), 2, self.out.getvalue())
        self.assertEqual(self.go("--again", "b"), 0)
        self.assertIsNone(self.state("b"))
        self.assertIsNotNone(self.state("a"))
        self.assertEqual(self.go("--again"), 3, "never everything at once")

    def test_a_block_that_waits_starts_only_by_its_name(self):
        (self.here / "blocks.toml").write_text(SMALL.replace('title = "Second"\n', 'title = "Second"\nlater = "a result of block a"\n'), encoding="utf-8")
        self.assertEqual(self.go("--list"), 0)
        self.assertIn("\nWaiting, starts only if its name is given: b (8 minutes). For: a result of block a\n", self.out.getvalue())
        self.assertNotIn("| b |", self.out.getvalue())
        self.assertEqual(self.go(), 0, self.out.getvalue())
        self.assertEqual((bool(self.state("a")["done"]), self.state("b")), (True, None))
        self.assertEqual(self.go("b"), 0, self.out.getvalue())
        self.assertEqual(len(self.ran("b")), 7)
        self.assertEqual(self.go("--list", "b"), 0)
        self.assertIn("| b |", self.out.getvalue())
        self.assertNotIn("Waiting", self.out.getvalue())

    def test_stops_after_the_current_run_and_goes_on_later(self):
        self.during("server-fa-off", lambda _: (self.here / "STOP").touch())
        self.assertEqual(self.go("a"), 1)
        self.assertIn("STOPPED: a file named STOP asks for it", self.out.getvalue())
        self.assertEqual([x[1:] for x in self.ran("a")], [("server-default", "ok"), ("server-fa-off", "ok")])
        self.assertIn("not finished", (self.here / "results.md").read_text(encoding="utf-8"))
        first = self.state("a")["session"]
        self.assertEqual(self.go("a"), 1, "as long as the file is there")
        (self.here / "STOP").unlink()
        self.assertEqual(self.go("a"), 0, self.out.getvalue())
        self.assertEqual(self.state("a")["session"], first)
        self.assertEqual([x[:2] for x in self.ran("a")][2:5], [(-1, "server-default"), (2, "server-ctx32k"), (3, "server-default")])
        self.assertEqual(compare.compare(bench.raw_folder(False), "server-default", "server-fa-off", first)["metrics"]["gen_tps"]["a_scores"].__len__(), 3)

    def test_stops_at_once(self):
        self.cfg["runs"]["server-fa-off"]["env"]["LLAMA_FAKE_TPS"] = "30"  # more than a second per answer
        self.during("server-fa-off", lambda _: threading.Timer(2, lambda: (self.here / "STOP").write_text("Now, please", encoding="utf-16")).start())
        self.assertEqual(self.go("a"), 1)
        self.assertEqual(self.ran("a")[-1], (1, "server-fa-off", "repeat"))
        self.assertIn("ending the engine, because the file STOP says now", self.out.getvalue())
        (self.here / "STOP").unlink()
        self.assertEqual(self.go("a"), 0, self.out.getvalue())
        self.assertEqual([x for x in self.ran("a") if x[0] < 2], [(0, "server-default", "ok"), (1, "server-fa-off", "repeat"), (-1, "server-default", "ok"),
                                                                  (1, "server-fa-off", "ok")])

    def test_a_failure_is_a_result(self):
        for name in ("server-fa-off", "server-ctx32k"):
            self.cfg["runs"][name]["env"]["LLAMA_FAKE"] = "die"
        self.assertEqual(self.go("a"), 0, self.out.getvalue())
        self.assertEqual(self.ran("a"), [(0, "server-default", "ok"), (1, "server-fa-off", "failed"), (2, "server-ctx32k", "failed"), (3, "server-default", "ok"),
                                         (4, "server-cpu", "ok"), (5, "server-fa-off", "skipped")])
        self.assertIn("server-fa-off failed: engine exited with code 3", (self.here / "results.md").read_text(encoding="utf-8"))

    def test_the_baseline_may_fail_once(self):
        def dies(engine):  # the record keeps the settings of the entry
            engine.run = {**engine.run, "env": {**engine.run["env"], "LLAMA_FAKE": "die"}}
        self.during("server-default", dies, times=3, before=True)
        self.assertEqual(self.go(), 1)
        self.assertEqual(self.ran("a"), [(0, "server-default", "repeat")] * 2)
        self.assertIn("server-default did not work twice", self.out.getvalue())
        self.assertIsNone(self.state("b"), "nothing else is started")
        self.assertEqual(self.go("a"), 0, self.out.getvalue())
        self.assertEqual(self.ran("a")[2:5], [(0, "server-default", "repeat"), (0, "server-default", "ok"), (1, "server-fa-off", "ok")],
                         "no extra baseline before the first one")

    def test_an_engine_that_somebody_ended_gets_a_second_try(self):
        for name, times, code, last in (("server-fa-off", 1, 0, "ok"), ("server-fa-off", 2, 0, "failed"), ("server-default", 2, 1, "repeat")):
            with self.subTest(name=name, times=times):
                (self.here / "state.json").unlink(missing_ok=True)
                self.during(name, lambda e: threading.Timer(1.5, e.proc.kill).start(), times)
                self.cfg["runs"][name]["env"]["LLAMA_FAKE_TPS"] = "30"
                self.assertEqual(self.go("a"), code, self.out.getvalue())
                self.assertEqual([s for _, n, s in self.ran("a") if n == name][:2], ["repeat", last])
                self.cfg["runs"][name]["env"].pop("LLAMA_FAKE_TPS")

    def test_a_slow_probe_is_no_result_of_the_setup(self):
        """If the memory stays slow, the run comes again. The second time, the call ends."""
        self.cfg["runs"]["server-fa-off"]["cooldown_limit_s"] = 1e-9  # only runs that wait for a cool laptop get a probe
        for slow, code, found in ((3, 0, ["repeat", "ok"]), (6, 1, ["repeat", "repeat"])):
            with self.subTest(slow=slow), mock.patch.object(bench, "time_passes", side_effect=[[182.0] * 40] * slow + [[174.0] * 40] * 9):
                (self.here / "state.json").unlink(missing_ok=True)
                self.assertEqual(self.go("a"), code, self.out.getvalue())
                self.assertEqual([s for _, name, s in self.ran("a") if name == "server-fa-off"][:2], found)
        self.assertIn("server-fa-off did not work twice, so something is wrong with the laptop: the probe before the run was slow 3 times: 182, 182, 182 ms",
                      self.out.getvalue())

    def test_a_file_that_another_program_holds_for_a_moment(self):
        for name, write in (("state.json", lambda: session.save({"blocks": {}, "earlier": [1]})), ("results.md", lambda: session.put("results.md", "new"))):
            with self.subTest(name=name):
                (self.here / name).write_text("old", encoding="utf-8")
                held = open(self.here / name, encoding="utf-8")  # as long as it is open, Windows does not let anybody replace the file
                self.assertRaises(PermissionError, session.put, name, "new", 2)
                self.assertEqual((self.here / name).read_text(encoding="utf-8"), "old", "never half a file")
                threading.Timer(0.6, held.close).start()
                write()
                self.assertNotEqual((self.here / name).read_text(encoding="utf-8"), "old")
        out = io.StringIO()
        with open(self.here / "results.md", encoding="utf-8"), mock.patch.object(session.time, "sleep"), contextlib.redirect_stdout(out):
            session.write_report([], {"blocks": {}, "earlier": []})
        self.assertIn("results.md could not be written: PermissionError", out.getvalue())

    def takes(self, **times):
        """From now on, the engine's log says that a pass of 4 tokens took so many ms: one number for each run of a setup, one after the other."""
        launch = test_bench.Standin.launch

        def hook(engine, cmd):
            left = times.get(engine.run["name"].replace("-", "_"))
            if left:
                engine.run = {**engine.run, "env": {**engine.run["env"], "LLAMA_FAKE_PASS_MS": str(left.pop(0))}}
            launch(engine, cmd)
        p = mock.patch.object(test_bench.Standin, "launch", hook)
        p.start()
        self.addCleanup(p.stop)
        return times

    def test_a_run_with_slow_memory_comes_again_once(self):
        """The first run counts only if its passes had their normal speed, the second one in any case. Nothing is stopped because of that."""
        (self.here / "blocks.toml").write_text("""[[block]]
id = "a"
title = "First"
ledger = ["E001"]
set = "short"
runs = [{ run = "server-default", min = 1 }, { run = "server-fa-off", min = 1 }, { run = "server-ctx32k", min = 1 }, { run = "server-cpu", min = 1 }]
""", encoding="utf-8")
        times = self.takes(server_default=[175.2, 188.1, 174.9], server_fa_off=[190.0, 191.0, 175.0], server_ctx32k=[180.0])
        self.assertEqual(self.go(), 0, self.out.getvalue())
        self.assertEqual(self.ran("a"), [(0, "server-default", "ok"), (1, "server-fa-off", "repeat"), (1, "server-fa-off", "ok"), (2, "server-ctx32k", "ok"),
                                         (3, "server-cpu", "ok"), (4, "server-default", "repeat"), (4, "server-default", "ok")])
        self.assertEqual(times, {"server_default": [], "server_fa_off": [175.0], "server_ctx32k": []}, "never a third try")
        runs = self.state("a")["runs"]
        self.assertEqual([(r.get("passes_of_4") or {}).get("slower_pct") for r in runs], [0.1, 6.2, 6.8, 0.6, None, 7.5, -0.1])
        self.assertEqual([r.get("slow", False) for r in runs], [False, True, False, False, False, True, False])
        self.assertEqual(self.probes, 1, "no other check of the clock in between")
        text, ids = (self.here / "results.md").read_text(encoding="utf-8"), [r["run_id"] for r in runs]
        for expected in (f"- `server-fa-off` `{ids[1][-4:]}`: 190.0 ms, normal is 178.9 (+6.2%), **slow memory, so it was repeated and does not count**\n",
                         f"- `server-fa-off` `{ids[2][-4:]}`: 191.0 ms, normal is 178.9 (+6.8%), **slow memory, but as the second try it counts**\n",
                         f"- `server-ctx32k` `{ids[3][-4:]}`: 180.0 ms, normal is 178.9 (+0.6%)\n",
                         f"- `server-default` `{ids[5][-4:]}`: 188.1 ms, normal is 175 (+7.5%), **slow memory, so it was repeated and does not count**\n",
                         f"- `server-default` `{ids[6][-4:]}`: 174.9 ms, normal is 175 (-0.1%)\n",
                         f"- `server-fa-off` `{ids[2][-4:]}`: slow memory: a pass of 4 tokens took 191.0 ms"):
            self.assertIn(expected, text)
        c = compare.compare(bench.raw_folder(False), "server-default", "server-fa-off", self.state("a")["session"], alone=True)
        self.assertEqual((c["rounds"], c["a_runs"]), (1, [ids[0], ids[6]]))
        self.assertEqual([n for n in c["notes"] if "by hand" in n], [])

    def test_the_second_try_counts_also_after_a_break(self):
        self.takes(server_fa_off=[190.0, 191.0, 175.0], server_default=[175.0] * 9)
        self.during("server-fa-off", lambda _: (self.here / "STOP").touch())
        self.assertEqual(self.go("a"), 1)
        self.assertEqual(self.ran("a"), [(0, "server-default", "ok"), (1, "server-fa-off", "repeat")])
        (self.here / "STOP").unlink()
        self.assertEqual(self.go("a"), 0, self.out.getvalue())
        self.assertEqual(self.ran("a")[2:5], [(-1, "server-default", "ok"), (1, "server-fa-off", "ok"), (2, "server-ctx32k", "ok")])

    def test_too_little_ram_or_far_too_long(self):
        real, low = winsys.memory, []
        self.cfg["runs"]["server-fa-off"]["env"]["LLAMA_FAKE_TPS"] = "5"
        self.cfg["runs"]["server-ctx32k"]["env"]["LLAMA_FAKE_TPS"] = "5"
        self.during("server-fa-off", lambda _: low.append(1))
        self.during("server-ctx32k", lambda _: low.clear())
        (self.here / "blocks.toml").write_text(SMALL.replace('"server-ctx32k", min = 1', '"server-ctx32k", min = -9.97'), encoding="utf-8")
        with mock.patch.object(winsys, "memory", lambda: {**real(), **({"available_mib": 1500.0} if low else {"available_mib": 9000.0})}):
            self.assertEqual(self.go("a"), 0, self.out.getvalue())
        why = {r["name"]: r["why"] for r in self.state("a")["runs"] if r["status"] == "failed"}
        self.assertIn("only 1500 MiB of RAM were free", why["server-fa-off"])
        self.assertIn("far more than expected", why["server-ctx32k"])

    def test_the_laptop_has_to_be_ready(self):
        for spoil, reason in ((lambda: self.laptop.update(lid="closed"), "the lid is closed"), (lambda: setattr(self, "clock", 1), "very low clock"),
                              (lambda: setattr(self, "clock", 2), "gave no reading")):
            spoil()
            self.assertEqual(self.go(), 1)
            self.assertIn(reason, self.out.getvalue())
            self.assertEqual(self.records(), [])
            self.laptop["lid"], self.clock = "open", 0
        with mock.patch.object(winsys, "on_ac", return_value=False):
            self.assertEqual(self.go(), 1)
        self.assertIn("the charger is not connected", self.out.getvalue())

    def test_a_lid_closed_during_a_run(self):
        self.cfg["runs"]["server-fa-off"]["env"]["LLAMA_FAKE_TPS"] = "30"
        self.during("server-fa-off", lambda _: self.laptop.update(lid="closed"))
        self.assertEqual(self.go("a"), 1)
        self.assertEqual(self.ran("a")[-1], (1, "server-fa-off", "repeat"))
        self.assertIn("STOPPED: the lid is closed", self.out.getvalue())
        self.laptop["lid"] = "open"
        self.assertEqual(self.go("a"), 0, self.out.getvalue())

    def test_a_changed_harness_starts_the_block_afresh(self):
        self.during("server-fa-off", lambda _: (self.here / "STOP").touch())
        self.go("a")
        (self.here / "STOP").unlink()
        first = self.state("a")["session"]
        with mock.patch.object(bench, "harness", lambda: {"bench.py": "another version"}):
            self.assertEqual(self.go("a"), 0, self.out.getvalue())
        self.assertNotEqual(self.state("a")["session"], first)
        self.assertEqual([x[0] for x in self.ran("a")], [0, 1, 2, 3, 4, 5])
        kept = json.loads((self.here / "state.json").read_text(encoding="utf-8"))["earlier"]
        self.assertEqual([(k["id"], k["session"], len(k["runs"])) for k in kept], [("a", first, 2)])

    def test_a_block_with_held_out_prompts(self):
        """Its result must not rest on an interrupted session. So after a run that was ended from outside, the block begins afresh."""
        only_a = SMALL.split("quality = [")[0].replace('set = "short"\n', 'set = "short"\nfinal = true\n')
        (self.here / "blocks.toml").write_text(only_a, encoding="utf-8")
        self.cfg["runs"]["server-fa-off"]["env"]["LLAMA_FAKE_TPS"] = "30"  # more than a second per answer
        self.during("server-fa-off", lambda _: threading.Timer(2, lambda: (self.here / "STOP").write_text("now", encoding="utf-8")).start())
        self.assertEqual(self.go(), 1)
        self.assertIn("STOPPED: a file named STOP asks for it", self.out.getvalue())
        first = self.state("a")["session"]
        (self.here / "STOP").unlink()
        self.assertEqual(self.go(), 0, self.out.getvalue())
        self.assertIn("block a starts afresh: one of its runs was ended from outside", self.out.getvalue())
        self.assertNotEqual(self.state("a")["session"], first)
        self.assertEqual(self.ran("a"), [(0, "server-default", "ok"), (1, "server-fa-off", "ok"), (2, "server-ctx32k", "ok"), (3, "server-default", "ok")])
        records = [json.loads(p.read_text(encoding="utf-8")) for p in self.records()]
        self.assertEqual({(r["final"], x["prompt"]) for r in records for x in r["repetitions"] if x["phase"] == "measured"}, {(True, "held-out/factual")})
        text = (self.here / "results.md").read_text(encoding="utf-8")
        self.assertIn("Prompts: short. Held-out prompts.", text)
        self.assertNotIn("w0 w1", text + self.out.getvalue(), "no answers")
        # The script itself may have to end a run, too
        (self.here / "blocks.toml").write_text(only_a.replace('"server-fa-off", min = 1', '"server-fa-off", min = -9.97'), encoding="utf-8")
        (self.here / "state.json").unlink()
        self.cfg["runs"]["server-fa-off"]["env"]["LLAMA_FAKE_TPS"] = "5"
        self.assertEqual(self.go(), 1)
        self.assertEqual(self.ran("a")[-1], (1, "server-fa-off", "failed"))
        self.assertIn("STOPPED: a run with held-out prompts was ended from outside, so the next call begins this block afresh", self.out.getvalue())
        (self.here / "blocks.toml").write_text(SMALL.replace("rounds = 3\n", "rounds = 3\nfinal = true\n"), encoding="utf-8")
        self.assertEqual(self.go("b"), 3)
        self.assertIn("block b, bench-default: there are no held-out prompts for bench-default", self.out.getvalue())

    def test_refusals(self):
        self.assertEqual(self.go("nonsense"), 3)
        soon = (session.now() + dt.timedelta(minutes=3)).strftime("%H:%M")
        self.assertEqual(self.go("--until", soon), 1)
        self.assertIn("would end at about", self.out.getvalue())
        (self.here / "blocks.toml").write_text(SMALL.replace("bench-ub128", "bench-ub64"), encoding="utf-8")
        self.assertEqual(self.go(), 3)
        self.assertIn("block b: not in config.toml: bench-ub64. See results\\phase-1\\new-entries.toml", self.out.getvalue())
        self.assertEqual(self.records(), [])
        with mock.patch.object(bench, "engine_lock", side_effect=bench.RunError("refused: an engine is in use: somebody")):
            self.assertEqual(self.go("a"), 1)
            self.assertEqual(self.go("--again", "a"), 3)
        self.assertIn("nothing changed: refused", self.out.getvalue())

    def test_a_broken_report_does_not_stop_the_work(self):
        with mock.patch.object(report, "tables", side_effect=ValueError("broken")):
            self.assertEqual(self.go("b"), 0, self.out.getvalue())
        self.assertIn("The report failed: ValueError('broken')", (self.here / "results.md").read_text(encoding="utf-8"))


SCRIPT = """import pathlib, sys
print("called with", *sys.argv[1:])
if pathlib.Path("engines/IN-USE.txt").exists():
    sys.exit("the engine lock is not free")
if sys.argv[1] == "wait":
    import time
    time.sleep(60)
sys.exit("something went wrong" if sys.argv[1] == "fail" else 0)
"""

TWO = """
[[block]]
id = "timed"
title = "Three timed runs"
ledger = ["E900"]
set = "short"
repeat_disturbed = true
runs = [
    { run = "server-default", min = 1 },
    { run = "server-fa-off", min = 1 },
]

[[block]]
id = "other"
title = "Another timed block"
ledger = ["E901"]
set = "short"
runs = [
    { run = "server-gpu", min = 1 },
]

[[block]]
id = "count"
title = "Only counts"
ledger = ["E902"]
set = "short"
untimed = true
baselines = 0
runs = [
    { run = "server-ctx32k", min = 1 },
]
"""


class NightCalls(Calls):
    """With a clock that a test can set, and a small program in place of the others."""
    blocks = TWO

    def setUp(self):
        super().setUp()
        (self.dir / "other.py").write_text(SCRIPT, encoding="utf-8")
        for p in (mock.patch.object(session, "ROOT", self.dir), mock.patch.object(session, "LAST_LINE_S", 0)):
            p.start()
            self.addCleanup(p.stop)

    def write(self, text):
        (self.here / "blocks.toml").write_text(text, encoding="utf-8")

    def set_clock(self, time):
        """From now on, the script believes that this is the time."""
        self.ahead = dt.datetime.fromisoformat(f"2026-12-25 {time}") - dt.datetime.now()


class Night(NightCalls):
    """What the list for E047 and E048 needs in addition: other programs, conditions, the closed hours and disturbed runs."""

    def test_nothing_timed_runs_at_the_closed_hours(self):
        self.set_clock("03:20")
        self.during("server-default", lambda _: self.set_clock("03:29"))
        self.during("server-ctx32k", lambda _: self.set_clock("04:19:57"))
        self.assertEqual(self.go(), 0, self.out.getvalue())
        self.assertEqual(self.ran("timed"), [(0, "server-default", "ok"), (1, "server-fa-off", "ok"), (2, "server-default", "ok")],
                         "no extra baseline after a pause that was planned")
        text = self.out.getvalue()
        for earlier, later in (("block timed goes on after 04:20", "block count: Only counts"), ("block count is finished", "Waiting"),
                               ("Waiting", "step 2 of 3, server-fa-off: ok"), ("block timed is finished", "block other: Another")):
            self.assertLess(text.index(earlier), text.index(later), text)

    def test_nothing_begins_that_would_touch_the_closed_hours(self):
        self.set_clock("03:26")
        self.assertEqual(self.go("timed", "--until", "04:10"), 1)
        self.assertIn("block timed: would end at about 04:24, after 04:10", self.out.getvalue())
        self.during("server-ctx32k", lambda _: (self.here / "STOP").touch())
        self.assertEqual(self.go(), 1)
        self.assertEqual([bool(self.state(b)) for b in ("timed", "other", "count")], [False, False, True], self.out.getvalue())

    def test_a_disturbed_run_comes_again_with_a_baseline(self):
        def busy(rec, _):
            """As if another program had been busy during the first run of server-fa-off."""
            first = min(p.stem for p in self.records() if "server-fa-off" in p.name)
            return "**5 of 5**" if rec["run_id"] == first else "0 of 5"
        with mock.patch.object(report, "disturbed", busy):
            self.assertEqual(self.go("timed"), 0, self.out.getvalue())
            runs = self.state("timed")["runs"]
            self.assertEqual([(r["step"], r["name"], r["disturbed"]) for r in runs], [
                (0, "server-default", ""), (1, "server-fa-off", "5 of 5"), (2, "server-default", ""), (1, "server-fa-off", ""), (-1, "server-default", "")])
            self.assertIn("other programs disturbed server-fa-off (5 of 5)", self.out.getvalue())
            self.assertIn("| **5 of 5** |", (self.here / "results.md").read_text(encoding="utf-8"))
            # If there is no time for that, everything else goes on, and the repetition is left for later.
            (self.here / "state.json").unlink()
            for p in self.records():
                p.unlink()
            with mock.patch.object(session, "end_of", lambda block, numbers, at: at + dt.timedelta(hours=9 * (session.EXTRA in numbers))):
                self.assertEqual(self.go("--until", f"{session.now() + dt.timedelta(hours=1):%H:%M}"), 1, self.out.getvalue())
            self.assertIn("nothing else can begin. block timed: would end at about", self.out.getvalue())
            self.assertTrue(self.state("other")["done"] and self.state("count")["done"] and not self.state("timed")["done"])
            self.assertEqual(self.go("timed"), 0, self.out.getvalue())
            self.assertEqual([r[0] for r in self.ran("timed")], [0, 1, 2, -1, 1, -1], "somebody may have used the laptop meanwhile")

    def test_programs(self):
        self.write(TWO.split("[[block]]\nid = \"other\"")[0] + """
[[block]]
id = "after"
title = "Gets the names of the runs"
ledger = ["E903"]
after = ["timed"]
programs = [
    { run = "-I -B other.py count", of = "timed", runs = ["server-default", "server-fa-off"], min = 1 },
    { run = "-I -B other.py fail", min = 1 },
    { run = "-I -B other.py third", min = 1 },
]

[[block]]
id = "never"
title = "Its condition is not met"
ledger = ["E904"]
worked = ["after"]
programs = [{ run = "-I -B other.py fourth", min = 1 }]
""")
        self.assertEqual(self.go(), 1)
        self.assertIn("STOPPED: nothing else can begin. block never: block after did not work", self.out.getvalue())
        self.assertEqual(self.ran("after"), [(0, "other.py count", "ok"), (1, "other.py fail", "failed"), (2, "other.py third", "skipped")])
        output = (self.here / "output-after.txt").read_text(encoding="utf-8")
        ids = [r["run_id"] for r in self.state("timed")["runs"]]
        self.assertIn(f"called with count {' '.join(ids)}\n", output)
        self.assertIn("exit code 1: something went wrong", self.out.getvalue())
        self.assertIn("| `other.py fail` | failed: exit code 1: something went wrong |", (self.here / "results.md").read_text(encoding="utf-8"))

    def test_a_program_ends_at_once_if_somebody_asks(self):
        self.write('[[block]]\nid = "p"\ntitle = "One program"\nledger = ["E903"]\nprograms = [{ run = "-I -B other.py wait", min = 1 }]\n')
        timer = threading.Timer(3, lambda: (self.here / "STOP").write_text("now", encoding="utf-8"))
        timer.start()
        began = dt.datetime.now()
        self.assertEqual(self.go(), 1)
        self.assertLess(dt.datetime.now() - began, dt.timedelta(seconds=20))
        self.assertEqual(self.ran("p"), [(0, "other.py wait", "repeat")])
        self.assertIn("ENDED: the file STOP says now", (self.here / "output-p.txt").read_text(encoding="utf-8"))
        (self.here / "STOP").unlink()
        self.write((self.here / "blocks.toml").read_text(encoding="utf-8").replace("other.py wait", "other.py quick"))
        self.assertEqual(self.go(), 0, self.out.getvalue())

    def test_the_list_may_be_in_another_folder(self):
        other = self.dir / "somewhere"
        other.mkdir()
        for name in session.PLAN:
            (other / name).write_text((self.here / name).read_text(encoding="utf-8").replace("Only counts", "In another folder"), encoding="utf-8")
        self.assertEqual(self.go("--folder", "somewhere", "count"), 0, self.out.getvalue())
        self.assertIn("In another folder", (other / "results.md").read_text(encoding="utf-8"))
        self.assertTrue(list((self.dir / "results/raw/plans").glob("*_somewhere-plan.md")))
        self.assertFalse((self.here / "state.json").exists())
        self.assertEqual(self.go("--folder", "nowhere"), 3)

    def test_unknown_names_in_the_list(self):
        self.write(TWO.replace('set = "short"\nuntimed', 'after = ["nonsense"]\nset = "short"\nuntimed')
                   + '[[block]]\nid = "p"\ntitle = "x"\nledger = []\nprograms = [{ run = "-B missing.py", min = 1 }]\n')
        self.assertEqual(self.go(), 3)
        self.assertIn("block count: there is no block nonsense; block p: there is no missing.py", self.out.getvalue())


class NightRehearsal(NightCalls):
    """The real list for E047 and E048, from the first block to the last. The programs only print what they were called with."""
    blocks = (NIGHT / "blocks.toml").read_text(encoding="utf-8")

    def setUp(self):
        super().setUp()
        for run in (self.cfg["defaults"], *self.cfg["runs"].values()):
            run.update(headline_warmup_minutes=0.02, headline_minutes=0.1)
        self.cfg["variations"]["thinking"]["headline_minutes"] = 0.1
        for script in ("research/read_back.py", "research/record_rounds.py", "research/word_table_engine.py", "engines/patches/passes.py"):
            (self.dir / script).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / script).write_text(SCRIPT, encoding="utf-8")
        (self.dir / "results/patches/x").mkdir(parents=True)
        (self.dir / "results/patches/x/choice.json").write_text("{}", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(bench.record_reference(self.cfg, bench.find_run(self.cfg, "server-cpu"), "earlier"))
        for name, tps in (("server-default", "300"), ("server-igpu-dflash", "500"), ("server-igpu-dflux", "900")):
            self.cfg["runs"][name]["env"]["LLAMA_FAKE_TPS"] = tps

    def finished_in_order(self):
        """All blocks with results, by the time at which they ended."""
        return re.findall(r"block ([\w-]+)(?: is finished|: ok$)", self.out.getvalue(), re.M)

    def test_both_nights(self):
        self.set_clock("23:00")  # only the seconds that all of this really takes go by, so with an earlier start there would be time for the rest
        with mock.patch.object(session, "thinking_problem", return_value=None):
            self.assertEqual(self.go("--until", "08:00"), 1)
        self.assertIn("STOPPED: nothing else can begin. block thinking: would end at about", self.out.getvalue())
        self.assertEqual(list(dict.fromkeys(self.finished_in_order())), [
            "questions", "trial", "short", "recording", "headline", "read-back", "count", "e086", "e038"], self.out.getvalue())
        self.assertEqual([r[1:] for r in self.ran("headline")], [(n, "ok") for n in (
            "server-default", "server-igpu-dflash", "server-igpu-dflux", "server-cpu", "server-default")])
        ids = [r["run_id"] for r in self.state("headline")["runs"] if r["name"] != "server-cpu"]
        self.assertIn(f"called with count {' '.join(ids)}\n", (self.here / "output-read-back.txt").read_text(encoding="utf-8"))
        # The second night
        self.set_clock("21:05")
        self.assertEqual(self.go("thinking", "thinking-read-back"), 1)
        self.assertIn("block thinking: the count found 2.025 usable tokens per round at the median, and the long comparison needs at least 4.5",
                      self.out.getvalue())
        with mock.patch.object(session, "USABLE", 2):
            self.assertEqual(self.go("thinking", "thinking-read-back"), 1)
        self.assertIn("block thinking: server-default may need 10 minutes for 20 answers of this length", self.out.getvalue())
        with mock.patch.object(session, "thinking_problem", return_value=None):
            self.assertEqual(self.go("thinking", "thinking-read-back"), 0, self.out.getvalue())
        self.assertEqual([r[1] for r in self.ran("thinking")], ["server-default+thinking", "server-igpu-dflash+thinking", "server-default+thinking"])
        text = (self.here / "results.md").read_text(encoding="utf-8")
        for expected in ("# E047 and E048: DFlux, and thinking on\n", "## Block short: ", "| `server-igpu-dflux` | `server-default` | writing, tok/s |",
                         "| see RULES.md |", "| `research/read_back.py trial` | ok |", "| `server-igpu-dflash+thinking` | `server-default+thinking` |"):
            self.assertIn(expected, text)
        self.assertNotIn("The report failed", text)
        c = compare.compare(bench.raw_folder(False), "server-default+thinking", "server-igpu-dflash+thinking", self.state("thinking")["session"], True)
        self.assertEqual((c["kind"], c["rounds"]), ("headline", 1))

    def test_if_dflux_fails_the_ten_questions(self):
        self.cfg["runs"]["server-igpu-dflux"]["env"]["LLAMA_FAKE"] = "wrong-answer"
        (self.dir / "results/patches/x/choice.json").unlink()
        self.assertEqual(self.go("questions", "short", "recording", "headline", "e038"), 1)
        self.assertIn("block short: server-igpu-dflux has not passed the ten questions; block recording: server-igpu-dflux was not faster than", self.out.getvalue())
        self.assertIn("block e038: there is no results/patches/*/choice.json yet", self.out.getvalue())
        self.assertEqual([r[1:] for r in self.ran("headline")], [("server-default", "ok"), ("server-igpu-dflash", "ok"), ("server-igpu-dflux", "skipped"),
                                                                 ("server-cpu", "ok"), ("server-default", "ok")])

    def test_if_dflux_is_only_faster_in_the_headline(self):
        self.cfg["runs"]["server-igpu-dflux"]["env"]["LLAMA_FAKE_TPS"] = "400"
        self.during("server-igpu-dflash", lambda _: self.cfg["runs"]["server-igpu-dflux"]["env"].update(LLAMA_FAKE_TPS="900"))
        self.assertEqual(self.go("questions", "short", "recording", "headline"), 0, self.out.getvalue())
        self.assertEqual(list(dict.fromkeys(self.finished_in_order())), ["questions", "short", "headline", "recording"])


class Logs(test_bench.Folder):
    def test_the_log_of_other_programs(self):
        with open(self.dir / "others-1.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, watched_run.COLUMNS)
            w.writeheader()
            w.writerow({"time_utc": "2026-12-25T08:00:05+00:00", "cpu_other_pct": 7.5, "cpu_defender_pct": 6.25})
        self.assertEqual(report.background(self.dir), [(dt.datetime(2026, 12, 25, 8, 0, 5, tzinfo=dt.timezone.utc), 7.5, 6.25)])


def night(folder, start, until, files=("results/patches/*/choice.json",)):
    """A night by the real rules of the driver, in which every step only moves the clock on, by as many minutes as the list says. Every check
    is passed, and of the files that a block may ask for, only these are there. Returns the steps as (begin, end, block, name), and what the
    driver says at the end."""
    clock, done = [dt.datetime.fromisoformat(start)], []

    def go_on(minutes):
        clock[0] += dt.timedelta(minutes=minutes)

    def note(block, step):
        begin = clock[0]
        go_on(step["min"])
        done.append((begin, clock[0], block, session.command(step)))

    def perform(cfg, block, state, step, guard, repeat_slow):
        note(block["id"], step)
        return "ok", None, step["run"]

    def program(step, more, output):
        note(output.stem.removeprefix("output-"), step)
        return "ok", None
    fakes = {"HERE": folder, "ROOT": mock.Mock(glob=lambda x: [x] * (x in files)), "now": lambda: clock[0], "perform": perform, "program": program,
             "check_clock": lambda: go_on(session.PROBE_MIN), "afresh": lambda *_: False, "passed": lambda *_: True, "was_faster": lambda *_: True,
             "read": lambda name: {"config": {"name": name}}, "thinking_problem": lambda *_: "not decided yet",
             **dict.fromkeys(("check_laptop", "save", "write_report", "look_for_disturbances"), lambda *_: None)}
    with mock.patch.multiple(session, **fakes), mock.patch.object(session.time, "sleep", lambda _: go_on(1)), \
            mock.patch.object(bench, "engine_lock", lambda _: contextlib.nullcontext()), contextlib.redirect_stdout(io.StringIO()):
        blocks = session.load_blocks()
        session.with_real_times(test_bench.CONFIG, blocks)
        try:
            session.go_through(test_bench.CONFIG, blocks, blocks, {"blocks": {}, "earlier": []}, None, contextlib.ExitStack(), "", session.end_time(until, clock[0]))
        except session.Stop as e:
            return done, str(e)
    return done, "everything is done"


class NightList(unittest.TestCase):
    """results\\e047-e048: the list, its plan and the rules belong together."""

    def setUp(self):
        with mock.patch.object(session, "HERE", NIGHT):
            self.listed, self.plan = session.load_list(), (NIGHT / "plan.md").read_text(encoding="utf-8")
        self.every, self.cfg = {b["id"]: b for b in self.listed["block"]}, test_bench.CONFIG

    def test_every_block_can_run_and_is_in_the_plan(self):
        with mock.patch.object(session, "HERE", NIGHT):
            self.assertEqual(session.problems(self.cfg, self.listed["block"]), [])
        self.assertTrue(session.overview(self.listed["block"]) in self.plan, session.overview(self.listed["block"]))
        for b in self.listed["block"]:
            for row in b["ledger"]:
                self.assertIn(f"| {row} |", LEDGER)

    def test_the_commands_of_the_ledger_are_in_the_list(self):
        def names(block):
            return [s["run"] for s in session.steps(self.every[block])]
        self.assertEqual(names("short"), ["server-default", "server-igpu-dflux", "server-igpu-dflash"])
        self.assertEqual(names("headline"), ["server-default", "server-igpu-dflash", "server-igpu-dflux", "server-cpu", "server-default"])
        self.assertEqual(names("thinking"), ["server-default+thinking", "server-igpu-dflash+thinking", "server-default+thinking"])
        self.assertEqual(session.prepared(self.cfg, self.every["count"], session.steps(self.every["count"])[0])["cooldown_limit_s"], 0)

    def test_the_times_fit_the_settings(self):
        before = {k: session.minutes(b) for k, b in self.every.items()}
        session.with_real_times(self.cfg, self.listed["block"])
        self.assertEqual({k: session.minutes(b) for k, b in self.every.items()}, before)
        begin = dt.datetime(2026, 12, 25, 21, 10)
        ends = session.end_of(self.every["thinking"], range(3), begin)
        self.assertEqual((ends.day, ends.hour), (26, 7), "two runs before the closed hours, one after")
        for time in re.findall(r"by (\d\d:\d\d)", self.plan):
            at = dt.datetime.fromisoformat(f"2026-12-25 {time}")
            took = session.end_of(self.every["thinking"], range(3), at) - at
            self.assertLess(took, dt.timedelta(hours=10.5), "the plan promises a start without a long wait")

    def test_what_fits_into_the_first_night(self):
        """For every start, as the table in the plan says. A later start must never cost the headline before anything else."""
        limits = [dt.datetime.fromisoformat(f"2026-12-{26 if time < '12' else 25} {time}") for time in re.findall(r"^\| \| until (\d\d:\d\d) \|", self.plan, re.M)]
        self.assertEqual(len(limits), 4)
        for late in range(0, 321, 10):
            start = dt.datetime(2026, 12, 25, 21) + dt.timedelta(minutes=late)
            with self.subTest(start=f"{start:%H:%M}"):
                steps, _ = night(NIGHT, start.isoformat(), "08:00")
                names = [block for *_, block, _ in steps]
                self.assertEqual((names.count("headline"), names.count("read-back")), (5, 1))
                if start <= limits[0]:
                    self.assertEqual(list(dict.fromkeys(names))[4:], ["headline", "read-back", "count", "e086", "e038"])
                self.assertEqual(names.count("e038"), start <= limits[1])
                self.assertGreaterEqual(names.count("count") + names.count("e086") // 2, 1 + (start <= limits[2]))
                for begin, end, block, name in steps:
                    closed = [dt.datetime.combine(end.date(), t) for t in session.CLOSED]
                    self.assertFalse(block in ("short", "headline") and begin < closed[1] and end > closed[0], f"{name} at {begin:%H:%M}")

    def test_a_result_that_is_there_is_not_made_again(self):
        steps, why = night(NIGHT, "2026-12-26 01:00", "08:00", ("results/patches/*/choice.json", "results/word-table/engine.json"))
        self.assertIn("block e086: it is not needed, because there is results/word-table/engine.json", why)
        names = [block for *_, block, _ in steps]
        self.assertEqual([names.count(x) for x in ("headline", "read-back", "e086", "e038")], [5, 1, 0, 0], "E038 must not take the time of the headline")


class Rehearsal(Calls):
    """Every real block, from its first run to its tables. Only the engine and the model files are not the real ones."""
    blocks = (HERE / "blocks.toml").read_text(encoding="utf-8")

    def setUp(self):
        super().setUp()
        for run in self.cfg["runs"].values():
            run.update(headline_warmup_minutes=0.02, headline_minutes=0.1)

    def rehearse(self, block):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(bench.record_reference(self.cfg, bench.find_run(self.cfg, "server-cpu"), "earlier"))
        self.assertEqual(self.go(block["id"]), 0, self.out.getvalue())
        self.assertEqual([x[2] for x in self.ran(block["id"])], ["ok"] * len(session.steps(block)), self.out.getvalue())
        text = (self.here / "results.md").read_text(encoding="utf-8")
        for name, other in report.pairs(block):
            row = next((line for line in text.splitlines() if line.startswith(f"| `{name}` | `{other}` |")), "")
            self.assertRegex(row, r" \d+\.\d\dx \|", f"{name} against {other}: no comparison")
            asked = name in [q["run"] for q in block.get("quality", []) if "reference" not in q]
            self.assertEqual("| passed |" in row, asked, row)
        self.assertNotIn("The report failed", text)
        self.assertEqual("| diagnosis |" in text, "diagnosis" in block)
        self.assertEqual("| another model file |" in text, block["id"] in ("13a", "13b", "19b"))
        self.assertEqual("by tokens already in the chat" in text, block["id"] in ("3", "24"))
        self.assertEqual("time for a pass, by its tokens" in text, block["id"] in ("19", "25-passes", "27b"))
        self.assertEqual("a round costs" in text, block["id"] in ("T2-gpu", "T2-cpu", "7", "20", "20-cpu", "27a", "C3"))

    def commands(self, section):
        """The harness commands of one section of the plan, each as a list of arguments."""
        part = PLAN.split(f"\n## {section}", 1)[1].split("\n## ", 1)[0]
        return [re.split(r"\s+#", x)[0].split() for x in re.findall(r"^\s*python -B bench\\bench\.py (.+)$", part, re.M)]

    def test_the_first_contact_as_written_in_the_plan(self):
        command = self.commands("Before the first block")[0]
        self.assertIn("--smoke", command)
        self.assertEqual(self.main(*command), 0, self.out.getvalue())
        self.assertEqual(self.records(), [], "nothing in the real results")

    def test_row_4_as_written_in_the_plan(self):
        sessions = []
        for command in self.commands("Row 4 by hand"):
            if "--session" not in command:
                known = {json.loads(p.read_text(encoding="utf-8"))["session"] for p in self.records()}
            else:
                command = [sessions[-1] if x == "ID" else x for x in command]
            self.assertEqual(self.main(*command), 0, self.out.getvalue())
            if "--session" not in command:
                sessions += {json.loads(p.read_text(encoding="utf-8"))["session"] for p in self.records()} - known
        self.assertEqual(len(sessions), 2)
        names = [json.loads(p.read_text(encoding="utf-8"))["config"]["name"] for p in self.records()]
        self.assertEqual(len(names), 11)
        for a, b in (("bench-cpu", "bench-cpu-performance"), ("bench-default", "bench-default-efficiency"), ("bench-cpu", "bench-cpu-efficiency")):
            self.assertEqual(self.main("compare", a, b, "--session", sessions[0]), 0, self.out.getvalue())
        self.assertEqual(self.main("compare", "server-default", "server-default-extreme", "--headline", "--session", sessions[1]), 0, self.out.getvalue())


for each in BLOCKS:
    setattr(Rehearsal, f"test_{each['id'].replace('-', '_')}", lambda self, block=each: self.rehearse(block))


class Small(unittest.TestCase):
    def test_end_time(self):
        now = dt.datetime(2026, 12, 25, 23, 30)
        self.assertEqual(session.end_time("23:45", now), dt.datetime(2026, 12, 25, 23, 45))
        self.assertEqual(session.end_time("07:30", now), dt.datetime(2026, 12, 26, 7, 30))

    def test_the_closed_hours(self):
        def at(day, hour, minute=0):
            return dt.datetime(2026, 12, day, hour, minute)
        for begin, minutes, expected in ((at(25, 2), 85, at(25, 2)), (at(25, 2), 86, at(25, 4, 20)), (at(25, 3, 40), 1, at(25, 4, 20)),
                                         (at(25, 4, 20), 500, at(25, 4, 20)), (at(25, 22), 325, at(25, 22)), (at(25, 22), 326, at(26, 4, 20))):
            self.assertEqual(session.opening(begin, minutes), expected, (begin, minutes))
        block = {"id": "x", "runs": [{"run": "a", "min": 60}, {"run": "b", "min": 60}]}  # 1.5 minutes for the check of the clock come first
        self.assertEqual(session.end_of(block, [0, 1, 2], at(25, 0)), at(25, 3, 1) + dt.timedelta(seconds=30))
        self.assertEqual(session.end_of(block, [0, 1, 2], at(25, 1)), at(25, 5, 20))
        self.assertEqual(session.end_of({**block, "untimed": True}, [0, 1], at(25, 3)), at(25, 5))

    def test_what_is_missing(self):
        block = {"id": "x", "runs": [{"run": "a", "min": 1}, {"run": "b", "min": 1}, {"run": "c", "min": 1}]}

        def left(*runs, resumed=False):
            state = {"blocks": {"x": {"runs": [{"step": n, "name": "abca"[n], "kind": None, "status": s, "disturbed": d} for n, s, d in runs]}}}
            return (session.resumed if resumed else session.missing)(block, state)
        fine = [(n, "ok", "") for n in range(4)]
        self.assertEqual((left(), left(*fine)), ([0, 1, 2, 3], []))
        self.assertEqual(left(*fine[:2]), [2, 3])
        self.assertEqual(left(*fine[:2], resumed=True), [-1, 2, 3])
        self.assertEqual(left(*fine[:3], resumed=True), [3], "the baseline is next in any case")
        disturbed = [fine[0], (1, "ok", "9 of 20"), (2, "ok", "8 of 20"), fine[3]]
        self.assertEqual(left(*disturbed), [1, 2, -1])
        self.assertEqual(left(*disturbed, (1, "ok", "")), [2, -1])
        self.assertEqual(left(*disturbed, (1, "repeat", ""), (1, "failed", ""), (2, "ok", "7 of 20")), [-1], "only once, whatever comes of it")
        self.assertEqual(left(*disturbed, (1, "ok", ""), (2, "ok", ""), (-1, "ok", "")), [])
        self.assertEqual(left((0, "ok", "9 of 20"), *fine[1:]), [0], "this is a baseline itself")

    def test_a_list_that_somebody_has_changed_since(self):
        """A step only counts if it is still the same run. More rounds change nothing of what is done."""
        runs = [{"run": x, "min": 1} for x in "abc"]
        state = {"blocks": {"x": {"runs": [{"step": n, "name": x, "kind": None, "status": "ok"} for n, x in enumerate("abca")]}}}
        for change, left in (({}, []), ({"rounds": 3}, [*range(4, 10)]), ({"runs": [*runs, {"run": "a", "min": 1}, {"run": "b", "min": 1}]}, [4, 5]),
                             ({"runs": [runs[0], runs[1], {"run": "d", "min": 1}, runs[2]]}, [2, 3, 4])):
            block = {"id": "x", "runs": runs, **change}
            self.assertEqual((session.missing(block, state), session.resumed(block, state)), (left, [-1, *left] if left else []), change)
        self.assertEqual(session.missing({"id": "x", "runs": runs, "kind": "headline"}, state), [0, 1, 2, 3], "another kind of run")

    def test_the_baselines_open_every_round(self):
        runs = [{"run": x} for x in "abc"]
        for more, order in (({}, "abca"), ({"rounds": 2}, "abcacba"), ({"rounds": 3}, "abcacbabca"), ({"baselines": 2}, "abcab"),
                            ({"baselines": 2, "rounds": 2}, "abcabcab"), ({"baselines": 0}, "abc")):
            self.assertEqual("".join(s["run"] for s in session.steps({"runs": runs, **more})), order, more)

    def test_when_thinking_on_may_be_timed(self):
        def rec(*tokens, usable=5.0):
            return {"config": {"max_tokens": 4096}, "totals": {"all prompts": {"tokens_per_round": usable}}, "repetitions": [
                {"phase": "warmup", "gen_tokens": 9999, "stop_reason": "limit"}, *(
                {"phase": "measured", "gen_tokens": n, "stop_reason": "limit" if n == 4096 else "eos"} for n in tokens)]}
        run = {"max_tokens": 4096, "headline_minutes": 160}
        self.assertIsNone(session.thinking_problem(rec(*[2000] * 20), run))  # 40,000 tokens at 4.6 tok/s are 145 minutes
        self.assertIn("may need 170 minutes for 20 answers", session.thinking_problem(rec(*[2300] * 20), run))
        self.assertIsNone(session.thinking_problem(rec(*[2300] * 20), {**run, "headline_minutes": 170}))
        self.assertIsNone(session.thinking_problem(rec(*[4096] * 2, *[1900] * 18), run), "two of 20 may reach the limit")
        self.assertIn("3 of the 20 answers of the count reached the limit of 4096 tokens", session.thinking_problem(rec(*[4096] * 3, *[1500] * 17), run))
        raised = session.thinking_problem(rec(*[4096] * 3, *[1500] * 17), {**run, "max_tokens": 8192})  # they may now take twice as long
        self.assertIn("may need 190 minutes", raised)
        for usable, enough in ((4.5, True), (4.499, False), (None, False)):
            why = session.thinking_problem(rec(*[2000] * 20, usable=usable), run)
            self.assertEqual(why is None, enough, why)
        self.assertIn("the count found 4.499 usable tokens per round at the median, and the long comparison needs at least 4.5. Next is the short one",
                      session.thinking_problem(rec(*[2000] * 20, usable=4.499), run))

    def test_who_goes_on(self):
        def c(kind="standard", passed=True, **ratios):
            return {"kind": kind, "quality": {"passed": passed}, "metrics": {m: {"ratio": r, "noise": 0.01} for m, r in ratios.items()}}
        for result, expected in (
                (c(gen_tps=1.03, prompt_tps=0.98), "**yes: writing**"), (c(gen_tps=1.02, prompt_tps=1.0), "no"),
                (c(gen_tps=1.2, prompt_tps=0.9), "**yes: writing**"), (c(gen_tps=1.2, prompt_tps=1.2), "**yes: writing and reading**"),
                (c(gen_tps=0.8, prompt_tps=1.2), "no, only reading is better"),
                (c(gen_tps=1.2, passed=False), "**no: wrong answers**"), (c(gen_tps=1.2, passed=None), "**yes: writing**"),
                (c("parallel", total_tps=1.8, gen_tps=0.8), "**yes: all chats together**"), (c("answer", answer_s=0.5), "no")):
            self.assertEqual(report.goes_on(result), expected)
        noisy = {"kind": "standard", "quality": {"passed": True}, "metrics": {"gen_tps": {"ratio": 1.05, "noise": 0.08}}}
        self.assertEqual(report.goes_on(noisy), "no", "less than the spread of the baseline")
        self.assertEqual(report.goes_on(c(gen_tps=9), "diagnosis"), "diagnosis")

    def test_pairs(self):
        block = {"baselines": 2, "runs": [{"run": "a"}, {"run": "b"}, {"run": "c"}, {"run": "d", "vs": "b"}, {"run": "e", "vs": ""}]}
        self.assertEqual(report.pairs(block), [("c", "a"), ("d", "b")])
        mirror = {"runs": [{"run": "a"}, {"run": "b"}, {"run": "c"}, {"run": "c", "vs": "b"}, {"run": "b"}, {"run": "a", "vs": ""}]}
        self.assertEqual(report.pairs(mirror), [("b", "a"), ("c", "a"), ("c", "b")], "each only once, although the runs stand there twice")

    def test_disturbed_answers(self):
        start = dt.datetime(2026, 12, 25, 8, tzinfo=dt.timezone.utc)
        answers = [{"phase": "measured", "started_utc": (start + dt.timedelta(seconds=60 * i)).isoformat(), "t_start_s": 0, "t_end_s": 30} for i in range(3)]
        log = [(start + dt.timedelta(seconds=s), 20.0 if 60 <= s < 95 else 1.0, 0.3) for s in range(0, 170, 5)]
        self.assertEqual(report.disturbed({"repetitions": answers}, log), "**1 of 3**")
        self.assertEqual(report.disturbed({"repetitions": answers[1:2] + answers[2:] * 4}, log), "1 of 5")
        scan = [(at, others, 12.0 if others > 5 else 0.3) for at, others, _ in log]
        self.assertEqual(report.disturbed({"repetitions": answers[1:2] + answers[2:] * 4}, scan), "**1 of 5, virus scan**", "a scan always counts")
        self.assertEqual(report.disturbed({"repetitions": answers}, []), "?")

    def test_same_text(self):
        def rec(*texts):
            return {"repetitions": [{"phase": "measured", "prompt": f"p{i}", "number": 1, "output_sha256": t} for i, t in enumerate(texts)]}
        self.assertEqual(report.same_text(rec("x", "y", "z"), rec("x", "Y", "z")), "2 of 3")
        self.assertEqual(report.same_text(rec(None), rec(None)), "")

    def test_usable_tokens(self):
        def c(**tokens):
            return {"tokens_per_round": tokens, "metrics": {"gen_tps": {"rows": [{"test": "x", "ratio": 2.0}, {"test": "y", "ratio": 1.0}]}}}
        self.assertEqual(report.per_round(c()), "")
        self.assertEqual(report.per_round(c(x=[None, 3.0], y=[None, 2.0])), "2.50, a round costs 1.75 normal tokens")
        self.assertEqual(report.per_round(c(x=[3.0, 4.0], y=[2.0, 3.0])), "2.50 → 3.50")
        self.assertEqual(report.per_round(c(x=[3.0, None])), "3.00 → no drafting")

    def test_by_length(self):
        def rec(depths=None, **speeds):
            return {"status": "ok", "config": {"name": "x", "engine": "llama-bench", "n_depth": depths},
                    "results": {t.replace("_", "@"): {"samples_tps": [v]} for t, v in speeds.items()}}
        self.assertEqual(report.by_length([rec(pp512=130.0, pp2048=125.0, tg128=6.0)]), [], "only two lengths")
        self.assertEqual(report.by_length([rec(pp1=5.0, pp8=40.0)])[-1], "| `x` | time for a pass, by its tokens | 1: 200 ms (1.00x), 8: 200 ms (1.00x) |",
                         "enough for small passes")
        self.assertEqual(report.by_length([rec(pp1=5.0, pp8=40.0, pp9=15.0)])[-1],
                         "| `x` | time for a pass, by its tokens | 1: 200 ms (1.00x), 8: 200 ms (1.00x), 9: 600 ms (3.00x) |")
        self.assertEqual(report.by_length([rec([0, 2048, 4096], tg128=6.0, tg128_d2048=5.4, tg128_d4096=3.0)])[-1],
                         "| `x` | writing, by tokens already in the chat | 0: 6.00 (1.00x), 2,048: 5.40 (0.90x), 4,096: 3.00 (0.50x) |")

    def test_verdict(self):
        self.assertEqual(report.verdict({"verdict": "indicative", "why": "one round"}), "one round")
        self.assertEqual(report.verdict({"verdict": "faster", "why": "ranges apart"}), "faster, ranges apart")
        big = {"verdict": "indicative", "why": "one round", "big": True, "ratio": 2.2, "against": {"usual": 2.31, "fastest": 2.2}}
        self.assertEqual(report.verdict(big), "one round; 2.31x against its usual speed")
        self.assertEqual(report.verdict({**big, "ratio": 2.31}), "one round", "both figures are the same")
        self.assertEqual(report.verdict({"verdict": "no effect", "why": "within the noise", "smallest": 1.02}),
                         "no effect, within the noise; smallest gain it could show 2.0%")


if __name__ == "__main__":
    unittest.main()
