r"""Tests of this folder: the list, its new entries, the plan and harness.diff belong together, also after somebody has taken a change out or
added one. They start no real engine and write only to a temporary folder of the harness.

    python -B results\own-builds\test_own_builds.py [name of a class or test]

List and EngineFolder take a few seconds, Rehearsal about four minutes. Never beside a timed run.
The variable PHASE1_HARNESS names another folder than bench.
"""
import contextlib
import datetime as dt
import io
import itertools
import json
import re
import sys
import tomllib
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "phase-1"))
import session  # noqa: E402, puts the harness on the path
import bench  # noqa: E402
import test_bench  # noqa: E402
import test_session  # noqa: E402

ENTRIES, BLOCKS, PLAN = ((HERE / name).read_text(encoding="utf-8") for name in ("new-entries.toml", "blocks.toml", "plan.md"))
IN_USE = (bench.BENCH / "config.toml").read_text(encoding="utf-8")
ADDED = "[engines.both]" in IN_USE  # are the new entries in the harness yet?
KNOWN = "own_files" in bench.Engine.own_build.__code__.co_consts  # is harness.diff applied?
CHANGES = {"p7": r"GGML_VK_(?:RM_\w+|MMVQ?_LARGE_M|MMVQ_SUBGROUP)", "p10": "GGML_VK_GDN_DIRECT_STATE",  # their switches
           "n10": "LLAMA_WORD_TABLE", "n16": "LLAMA_WORD_TABLE_IN_PLACE"}
NEEDS = {"n16": "n10"}  # N16 does nothing without N10


def full_config(_=None, entries=ENTRIES):
    """The configuration with these new entries, whether or not some are in it already. Checked by the harness itself."""
    cfg, new, listed = map(tomllib.loads, (IN_USE, entries, ENTRIES))
    cfg["engines"]["both"] = new["engines"]["both"]
    cfg["runs"] = {**{name: run for name, run in cfg["runs"].items() if name not in listed["runs"]}, **new["runs"]}
    with mock.patch.object(tomllib, "load", lambda _: cfg):
        return bench.load_config(), None


def still_on(without, on):
    """The changes that are left in the setup without this one."""
    return [c for c in on if c != without and NEEDS.get(c) != without]


def corrected(entries, blocks, gone=(), n16=False):
    """Both files after the corrections by hand that new-entries.toml describes: these changes taken out, or N16 added."""
    on = [c for c, switch in CHANGES.items() if re.search(rf'[{{,] {switch} = "(?!0")', entries)]
    for name in ("all", "no-p7"):
        found = re.search(rf"^server-both-\w+-{name} .*? env = \{{(.*?)\}}.*\n", entries, re.M)
        if found:
            kept = [x for x in found[1].strip().split(", ") if not any(re.match(f"{CHANGES[c]} =", x) for c in gone)]
            kept += ['LLAMA_WORD_TABLE_IN_PLACE = "1"'] * n16
            entries = entries.replace(found[0], found[0].replace(f"{{{found[1]}}}", f"{{ {', '.join(kept)} }}"))
    left = [c for c in on if c not in gone]
    lost = [c for c in on if c in gone or not still_on(c, left)] if gone else []
    run = r'(?:\{ run = ")?server-both-\w+-no-'  # how the line of a setup begins, in both files
    files = [re.sub(rf"(?m)^( *)# (?={run}n16\b)", r"\1", x) if n16 else x for x in (entries, blocks)]
    return ["".join(x for x in file.splitlines(True) if not any(re.match(rf" *{run}{c}\b", x) for c in lost)) for file in files]


class List(test_bench.Folder):
    def parts(self, blocks):
        """The setups that answer the ten questions, and those in continuous writing, in the order of the list."""
        listed = {b["id"]: b for b in tomllib.loads(blocks)["block"]}
        return [q["run"] for q in listed["questions"]["quality"]], listed["headline"]["runs"], list(listed.values())

    def fits(self, entries=ENTRIES, blocks=BLOCKS):
        """Every setup does what its name says, and every change that is on has a setup without it. Returns the changes that are on."""
        cfg, _ = full_config(entries=entries)
        asked, runs, listed = self.parts(blocks)
        with mock.patch.object(session, "load_blocks", lambda: listed):
            self.assertEqual(session.problems(cfg, listed), [])
        first, official, control, *others = (r["run"] for r in runs)
        every = f"{control}-all"
        off = cfg["engines"]["both"]["switches"]

        def active(name):
            return {k: v for k, v in cfg["runs"][name]["env"].items() if v != off.get(k, v)}
        parts = {c: {k: v for k, v in active(every).items() if re.fullmatch(p, k)} for c, p in CHANGES.items()}
        self.assertEqual(sum(map(len, parts.values())), len(active(every)), "every switch belongs to one change")
        on = [c for c in CHANGES if parts[c]]
        self.assertTrue(on and all(NEEDS.get(c, c) in on for c in on), on)
        single = {f"{control}-no-{c}": {k: v for x in still_on(c, on) for k, v in parts[x].items()} for c in on if still_on(c, on)}
        self.assertEqual({n: active(n) for n in (official, control, *others)}, {official: {}, control: {}, every: active(every), **single})
        self.assertCountEqual(asked, [every, *single])
        self.assertEqual((first, len(others)), ("server-default", 1 + len(single)))
        for r in runs[1:]:
            run, same = cfg["runs"][r["run"]], cfg["runs"][official]
            self.assertEqual({k: run[k] for k in ("model", "draft_model", "args", "row")}, {k: same[k] for k in ("model", "draft_model", "args", "row")})
            self.assertEqual((run["env"].get("KMP_BLOCKTIME"), run["build"]), ("1", "llama_cpp" if r["run"] == official else "both"))
            self.assertEqual(r.get("vs"), {official: None, control: official, every: None}.get(r["run"], every))
            self.assertEqual((r.get("passed", False), run["to_beat"]), (True, official) if r["run"] in asked else (False, None))
        self.assertNotIn("KMP_BLOCKTIME", cfg["runs"]["server-default"]["env"])
        with mock.patch.object(test_bench, "CONFIG", cfg):  # what the harness wants of every configuration
            for test in ("test_one_change_per_run", "test_switches_of_our_own_build")[:1 + KNOWN]:
                test_bench.Configuration(test).debug()
        return on

    def test_the_list_as_it_is(self):
        self.fits()

    def versions(self):
        """Both files as they are, and with N16 as another change."""
        yield ENTRIES, BLOCKS
        if "n16" not in self.fits():
            yield corrected(ENTRIES, BLOCKS, n16=True)

    def test_changes_can_be_added_and_taken_out(self):
        for files in self.versions():
            on = self.fits(*files)
            for gone in (x for n in range(1, len(on)) for x in itertools.combinations(on, n)):
                left = [c for c in on if c not in gone]
                if all(NEEDS.get(c, c) in left for c in left):
                    with self.subTest(on=on, gone=gone):
                        new = corrected(*files, gone)
                        self.assertEqual(self.fits(*new), left)
                        self.assertEqual(len(session.steps(self.parts(new[1])[2][1])), 5 + sum(bool(still_on(c, left)) for c in left))
                        for half in ((new[0], files[1]), (files[0], new[1])):  # only one of the two files was corrected
                            self.assertRaises(AssertionError, self.fits, *half)

    def test_the_shape_stands_in_one_line_only(self):
        self.assertLessEqual(len(re.findall(rf'^server-.*[{{,] {CHANGES["p7"]} = ', ENTRIES, re.M)), 1)
        more = ENTRIES.replace('_LARGE_M = "12288", ', '_LARGE_M = "12288", GGML_VK_RM_STDQ_INT = "4", ')
        self.assertEqual(self.fits(more), self.fits())

    def test_the_other_helper(self):
        entries, blocks = (x.replace("dflux", "dflash") for x in (ENTRIES, BLOCKS))
        self.fits(entries, blocks)
        self.assertIn("server-both-dflash-all", blocks)

    def test_the_new_entries_are_the_ones_in_use(self):
        if not ADDED:
            self.skipTest("the new entries are not in config.toml yet")
        self.assertTrue(KNOWN, "harness.diff is not applied. Without it, the harness would take our folder for an official one")
        new, now = tomllib.loads(ENTRIES), tomllib.loads(IN_USE)
        self.assertEqual(now["engines"]["both"], new["engines"]["both"])
        self.assertEqual({n: now["runs"].get(n) for n in new["runs"]}, new["runs"])

    def test_the_shape_is_the_one_that_was_chosen(self):
        found = {name: sorted((ROOT / "results/patches").glob(f"*/{name}")) for name in ("choice.json", "tiny.json")}
        chosen = {k: v for paths in found.values() if paths for k, v in json.loads(paths[-1].read_text(encoding="utf-8")).items()}
        used = dict(re.findall(rf'({CHANGES["p7"]}) = "(\w+)"', re.search(r"^server-both-\w+-all .*", ENTRIES, re.M)[0]))
        used.pop("GGML_VK_RM_STDQ_INT", None)  # may come with it for the helper's sake (E084)
        chosen.pop("GGML_VK_RM_STDQ_INT", None)
        self.assertEqual(used, chosen if "p7" in self.fits() else {}, "in new-entries.toml, and chosen by the tests of the shapes")

    def test_the_files_are_the_ones_that_were_tested(self):
        known = "".join((ROOT / x).read_text(encoding="utf-8") for x in ("engines/VERSIONS.md", "models/MANIFEST.md"))
        for name, found in tomllib.loads(ENTRIES)["engines"]["both"]["own_files"].items():
            self.assertRegex(known, rf"{re.escape(name.split('/')[-1])}`.*{found}", name)

    def test_the_plan_shows_this_list(self):
        listed = tomllib.loads(BLOCKS)["block"]
        self.assertTrue(session.overview(listed) in PLAN, session.overview(listed))
        rows = sorted({x for b in listed for x in b["ledger"]})
        for row in rows:
            self.assertIn(row, PLAN)
        missing = [row for row in rows if f"| {row} | " not in test_session.LEDGER]
        if missing:
            self.skipTest(f"not in the ledger yet: {', '.join(missing)}")

    def test_the_times_fit_the_settings(self):
        cfg, _ = full_config()
        listed = tomllib.loads(BLOCKS)["block"]
        before = [session.minutes(b) for b in listed]
        session.with_real_times(cfg, listed)
        self.assertEqual([session.minutes(b) for b in listed], before)

    def night(self, start, blocks, entries=ENTRIES):
        (self.dir / "blocks.toml").write_text(blocks, encoding="utf-8")
        with mock.patch.object(test_bench, "CONFIG", full_config(entries=entries)[0]):
            return test_session.night(self.dir, start.isoformat(), "08:00")[0]

    def test_what_fits_into_a_night(self):
        """For every start, as the plan says: its table is for three changes, the sentence below it for four. With fewer, there is more room."""
        three = list(zip(*re.findall(r"^\| until (\d\d:\d\d) \| until (\d\d:\d\d) \|", PLAN, re.M)))
        four = re.findall(r"\d\d:\d\d", re.search(r"^\*\*With N16 as a fourth change,\*\* .*", PLAN, re.M)[0])
        limits = {8: three, 9: [four[:3], four[3:]]}
        self.assertEqual([len(x) for n in limits for x in limits[n]], [3] * 4)
        closed = [dt.datetime(2026, 12, 26, 3, 30), dt.datetime(2026, 12, 26, 4, 20)]
        for entries, listed in self.versions():
            count = self.round(listed)
            asked = listed[listed.index('[[block]]\nid = "questions"'):listed.index('[[block]]\nid = "headline"')]
            for by_day, blocks in enumerate((listed, listed.replace(asked, "").replace('after = ["questions"]\n', ""))):
                until = [dt.datetime.fromisoformat(f"2026-12-{26 if time < '12' else 25} {time}") for time in limits.get(count, three)[by_day]]
                for late in range(0, 360, 10):
                    start = dt.datetime(2026, 12, 25, 21) + dt.timedelta(minutes=late)
                    with self.subTest(start=f"{start:%H:%M}", runs=count, asked_by_day=bool(by_day)):
                        steps = self.night(start, blocks, entries)
                        timed = [x[:2] for x in steps if x[2] == "headline"]
                        self.assertFalse([x for x in timed if x[0] < closed[1] and x[1] > closed[0]])
                        held = (len(timed) == count and timed[-1][1] < closed[0], "read-back" in [x[2] for x in steps], len(timed) == count)
                        for limit, kept in zip(until, held):
                            self.assertTrue(kept == (start <= limit) or kept and count not in limits)

    def round(self, blocks):
        """How many timed runs one round has: 8 with three changes."""
        return len(session.steps(self.parts(blocks)[2][1]))

    def test_what_the_plan_says_about_more_rounds(self):
        def timed(rounds, start):
            steps = self.night(dt.datetime.fromisoformat(start), BLOCKS.replace('kind = "headline"\n', f'kind = "headline"\nrounds = {rounds}\n'))
            return [x[2] for x in steps].count("headline"), [x[2] for x in steps].count("read-back")
        count, two = self.round(BLOCKS), re.search(r"\*\*Two rounds in one night\*\* .*? by (\d\d:\d\d), with three changes", PLAN)[1]
        if count <= 8:
            self.assertEqual(timed(2, f"2026-12-25 {two}"), (2 * count - 1, 1))
        steps = [r["run"] for r in session.steps({"runs": self.parts(BLOCKS)[1], "rounds": 3})]
        self.assertEqual((len(steps), steps[count - 1]), (3 * count - 2, "server-default"), "the last run of one round is the first of the second")


class EngineFolder(unittest.TestCase):
    """engines\\llama.cpp-b13683-both, once somebody has made it."""

    def test_only_our_files_differ_from_the_official_folder(self):
        engines = tomllib.loads(IN_USE)["engines"]
        both, official = tomllib.loads(ENTRIES)["engines"]["both"], ROOT / engines["llama_cpp"]["dir"]
        ours = ROOT / both["dir"]
        if not ours.is_dir():
            self.skipTest("the folder does not exist yet")
        files = {side: {p.relative_to(side).as_posix(): bench.sha256_file(p) for p in side.rglob("*") if p.is_file()} for side in (ours, official)}
        self.assertEqual(files[ours].keys(), files[official].keys())
        differ = {name: found for name, found in files[ours].items() if found != files[official][name]}
        self.assertEqual(differ, {name: found for name, found in both["own_files"].items() if "/" not in name})
        for name, tested in both["own_files"].items():
            if "/" in name:
                self.assertEqual(bench.sha256_file(ROOT / name), tested, name)


@unittest.skipUnless(KNOWN, "harness.diff is not applied yet")
class Rehearsal(test_session.NightCalls):
    """The whole list with the stand-in engine, which names the active switches in its log like the real one."""
    blocks = BLOCKS

    def setUp(self):
        with mock.patch.object(test_session, "full_config", full_config):
            super().setUp()
        listed = {b["id"]: b for b in tomllib.loads(BLOCKS)["block"]}
        self.names, self.asked = [r["run"] for r in listed["headline"]["runs"]], [q["run"] for q in listed["questions"]["quality"]]
        self.official, self.control = self.names[1:3]
        both = self.stand_ins(tomllib.loads(ENTRIES)["engines"]["both"])
        self.cfg["engines"]["both"] = {**both, "port": self.cfg["engines"]["llama_cpp"]["port"]}
        for run in (self.cfg["defaults"], *self.cfg["runs"].values()):
            run.update(headline_warmup_minutes=0.02, headline_minutes=0.05)
        for name, tps in (("server-default", "300"), (self.official, "500"), (self.control, "500")):
            self.cfg["runs"][name]["env"]["LLAMA_FAKE_TPS"] = tps
        (self.dir / "research").mkdir()
        (self.dir / "research/read_back.py").write_text(test_session.SCRIPT, encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(bench.record_reference(self.cfg, bench.find_run(self.cfg, "server-cpu"), "earlier"))

    def test_one_round_and_two_more(self):
        every, first = f"{self.control}-all", "server-default"
        self.set_clock("21:30")
        self.assertEqual(self.go("--until", "08:00"), 0, self.out.getvalue())
        self.assertEqual([r[1:] for r in self.ran("headline")], [(n, "ok") for n in (*self.names, first)])
        here, text = self.state("headline")["session"], (self.here / "results.md").read_text(encoding="utf-8")
        self.assertNotIn("The report failed", text)
        for name in self.asked:
            self.assertRegex(text, rf"\| `{name}` \| `{first if name == every else every}` \| .*\| passed \|")
        told = (self.here / "output-read-back.txt").read_text(encoding="utf-8")
        self.assertEqual([r["name"] for r in self.state("headline")["runs"] if r["run_id"] in told], [first, self.control, every, first])
        pairs = {(first, every): f"MAIN COMPARISON: our build against {self.official}", (self.official, every): "MAIN COMPARISON: A is the best setup without",
                 (self.official, self.control): "the difference shows what our compiler alone has changed"}
        for name in self.asked:
            x, y = self.cfg["runs"][name]["env"], self.cfg["runs"][every]["env"]
            if name != every:
                pairs[name, every] = f"the difference shows what {' and '.join(k for k in x if x[k] != y[k])} contributes: same DLL"
        for (a, b), expected in pairs.items():
            self.assertEqual(self.main("compare", a, b, "--headline", "--session", here), 0, self.out.getvalue())
            self.assertIn(expected, self.out.getvalue())
        self.write(BLOCKS.replace('kind = "headline"\n', 'kind = "headline"\nrounds = 3\n'))
        self.assertEqual(self.go("headline"), 0, self.out.getvalue())
        self.assertEqual(self.state("headline")["session"], here, "the same session goes on")
        self.assertEqual([r[1] for r in self.ran("headline")], [*self.names, first, first, *self.names[1:], *self.names, first], "with an extra baseline")

    def test_a_setup_that_fails_the_questions_is_left_out(self):
        faults = dict(zip(reversed(self.asked), ("old-file", "wrong-answer")))  # the first one names no switch in its log
        for name, fault in faults.items():
            self.cfg["runs"][name]["env"]["LLAMA_FAKE"] = fault
        self.go("questions", "headline")
        self.assertEqual({r[1] for r in self.ran("headline") if r[2] != "ok"}, set(faults), self.out.getvalue())
        self.assertIn("the engine's log does not confirm ", (self.here / "results.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
