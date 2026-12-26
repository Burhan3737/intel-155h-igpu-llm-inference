r"""Tests of this folder: the list, its new entries, the plan and harness.diff belong together, also after somebody has taken a change out, added
one, or chosen the other set of changes. They start no real engine and write only to a temporary folder of the harness.

    python -B results\own-builds\test_own_builds.py [name of a class or test]

List and EngineFolder take less than a minute, the other three about five minutes. Never beside a timed run.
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

WRITTEN, BLOCKS, PLAN = ((HERE / name).read_text(encoding="utf-8") for name in ("new-entries.toml", "blocks.toml", "plan.md"))
IN_USE = (bench.BENCH / "config.toml").read_text(encoding="utf-8")
KNOWN = "own_files" in bench.Engine.own_build.__code__.co_consts  # is harness.diff applied?
SETS = {"set-p7": "both", "set-p12": "both-shared"}  # the two sets of changes, and the engine that each of them needs
CHOICE = re.compile(r'^(server-both-\w+-all .*? base = "server-both-\w+-)(set-p\d+)"', re.M)  # the one line that chooses between them
CHANGES = {"p7": r"GGML_VK_(?:RM_\w+|MMVQ?_LARGE_M|MMVQ_SUBGROUP)", "p12": r"GGML_VK_MMVQ_SHARED_\w+", "p10": "GGML_VK_GDN_DIRECT_STATE",  # their switches
           "n10": "LLAMA_WORD_TABLE", "n16": "LLAMA_WORD_TABLE_IN_PLACE"}
NEEDS = {"n16": "n10"}  # N16 does nothing without N10
WAITS = ("p7", "p12", "p10")  # the setups without these changes are not in the list, and neither is the control. See "What waits" in plan.md
NOT_BUILT = "not built yet"  # stands in new-entries.toml in place of a hash


def with_set(name, entries):
    """The entries after the one line has been changed."""
    return CHOICE.sub(rf'\g<1>{name}"', entries)


LINE_IN_USE = CHOICE.search(IN_USE)  # once the entries are in the harness, this line counts, and the one in new-entries.toml no longer matters
ENTRIES = with_set(LINE_IN_USE[2], WRITTEN) if LINE_IN_USE else WRITTEN
CHOSEN = CHOICE.search(ENTRIES)[2]
NEW = tomllib.loads(ENTRIES)
ADDED = any(name in tomllib.loads(IN_USE)["engines"] for name in NEW["engines"])  # are the new entries in the harness yet?


def full_config(_=None, entries=ENTRIES):
    """The configuration with these new entries, whether or not some are in it already. Checked by the harness itself."""
    cfg, new = tomllib.loads(IN_USE), tomllib.loads(entries)
    cfg["engines"].update(new["engines"])
    cfg["runs"] = {**{name: run for name, run in cfg["runs"].items() if name not in NEW["runs"]}, **new["runs"]}
    with mock.patch.object(tomllib, "load", lambda _: cfg):
        return bench.load_config(), None


def still_on(without, on):
    """The changes that are left in the setup without this one."""
    return [c for c in on if c != without and NEEDS.get(c) != without]


def corrected(entries, blocks, gone=(), n16=False):
    """Both files after the corrections by hand that new-entries.toml describes: these changes taken out, or N16 added. P12 is not among them. It
    is taken out by choosing the other set, and the values of all others stand in one line."""
    line = re.search(r"^server-both-\w+-set-p7 .*? env = \{(.*?)\}.*\n", entries, re.M)
    values = line[1].strip().split(", ")
    on = [c for c, p in CHANGES.items() if any(re.match(f"{p} =", x) for x in values) or c == "p12" and CHOICE.search(entries)[2] == "set-p12"]
    kept = [x for x in values if not any(re.match(f"{CHANGES[c]} =", x) for c in gone)] + ['LLAMA_WORD_TABLE_IN_PLACE = "1"'] * n16
    entries = entries.replace(line[0], line[0].replace(f"{{{line[1]}}}", f"{{ {', '.join(kept)} }}"))
    left = [c for c in on if c not in gone]
    lost = [c for c in on if c in gone or not still_on(c, left)] if gone else []
    run = r'(?:\{ run = ")?server-both-\w+-no-'  # how the line of a setup begins, in both files
    files = [re.sub(rf"(?m)^( *)# (?={run}n16\b)", r"\1", x) if n16 else x for x in (entries, blocks)]
    return ["".join(x for x in file.splitlines(True) if not any(re.match(rf" *{run}{c}\b", x) for c in lost)) for file in files]


def with_a_third_round(blocks):
    """The list after the correction by hand that the plan describes: the # in front of the last three lines of its long runs is gone."""
    before, mark, after = blocks.partition("    # For a third round")
    note, lines = after.split("\n", 1)
    return f"{before}{mark}{note}\n" + re.sub(r"(?m)^    # (?=\{ run = )", "    ", lines, count=3)


class List(test_bench.Folder):
    def parts(self, blocks):
        """The setups that answer the ten questions, and those in continuous writing, in the order of the list."""
        listed = {b["id"]: b for b in tomllib.loads(blocks)["block"]}
        return [q["run"] for q in listed["questions"]["quality"]], listed["headline"]["runs"], list(listed.values())

    def fits(self, entries=ENTRIES, blocks=BLOCKS):
        """Every setup does what its name says, runs in the engine that holds its changes, and every change that is on has a setup without it. The
        list is a mirror, and in its middle are the setups that do not wait. Returns the changes that are on."""
        cfg, _ = full_config(entries=entries)
        asked, runs, listed = self.parts(blocks)
        with mock.patch.object(session, "load_blocks", lambda: listed):
            self.assertEqual(session.problems(cfg, listed), [])
        names = [r["run"] for r in runs]
        _, official, every = names[:3]
        control = every.removesuffix("-all")
        others = [n for n in cfg["runs"] if n.startswith(f"{control}-")]
        off, same = (cfg["engines"][name]["switches"] for name in SETS.values())
        self.assertEqual(off, same, "a setup without a change has to fit both engines")

        def active(name):
            return {k: v for k, v in cfg["runs"][name]["env"].items() if v != off.get(k, v)}

        def part(name, change):
            return {k: v for k, v in active(name).items() if re.fullmatch(CHANGES[change], k)}
        parts, p12 = {c: part(every, c) for c in CHANGES}, part(f"{control}-set-p12", "p12")
        self.assertEqual(sum(map(len, parts.values())), len(active(every)), "every switch belongs to one change")
        on = [c for c in CHANGES if parts[c]]
        self.assertTrue(on and all(NEEDS.get(c, c) in on for c in on), on)
        self.assertTrue(p12 and parts["p12"] in ({}, p12), "all changes together have P12 as in its own set, or not at all")
        old = {k: v for c in on if c != "p12" for k, v in parts[c].items()}  # the set without P12
        single = {f"{control}-no-{c}": {k: v for x in still_on(c, on) for k, v in parts[x].items()} for c in on if c != "p12" and still_on(c, on)}
        new = {f"{control}-set-p12": {**old, **p12}, **({f"{control}-no-p12": old} if old else {})}
        self.assertEqual({n: active(n) for n in (official, control, *others)},
                         {official: {}, control: {}, every: active(every), f"{control}-set-p7": old, **new, **single})
        middle = [n for n in single if n.rsplit("-no-", 1)[1] not in WAITS]
        self.assertEqual(names, ["server-default", official, every, *middle, every, official])
        self.assertEqual([r.get("vs") for r in runs], [None, None, None, *[every] * len(middle), official, None])
        self.assertCountEqual(asked, [every, *middle])
        self.assertEqual([r.get("passed", False) for r in runs], [n in asked for n in names])
        shared = {*new, *([control, every, *single] if "p12" in on else [])}  # what runs with the newer file
        for name in (official, control, *others):
            run, model = cfg["runs"][name], cfg["runs"][official]
            self.assertEqual({k: run[k] for k in ("model", "draft_model", "args", "row")}, {k: model[k] for k in ("model", "draft_model", "args", "row")})
            build = "llama_cpp" if name == official else SETS["set-p12" if name in shared else "set-p7"]
            self.assertEqual((run["env"].get("KMP_BLOCKTIME"), run["build"]), ("1", build), name)
            self.assertEqual(run["to_beat"], official if name in others else None)
        self.assertNotIn("KMP_BLOCKTIME", cfg["runs"]["server-default"]["env"])
        if KNOWN:  # what the harness wants of every configuration. harness.diff changes both of these tests
            with mock.patch.object(test_bench, "CONFIG", cfg):
                for test in ("test_one_change_per_run", "test_switches_of_our_own_build"):
                    test_bench.Configuration(test).debug()
        return on

    def test_the_list_as_it_is(self):
        self.fits()

    def versions(self):
        """Both files with either set of changes, as they are and with N16 as a further change."""
        for name in SETS:
            files = with_set(name, ENTRIES), BLOCKS
            yield files
            if "n16" not in self.fits(*files):
                yield corrected(*files, n16=True)

    def test_changes_can_be_added_and_taken_out(self):
        for files in self.versions():
            on = self.fits(*files)
            others = [c for c in on if c != "p12"]
            for gone in (x for n in range(1, len(others) + ("p12" in on)) for x in itertools.combinations(others, n)):
                left = [c for c in on if c not in gone]
                if all(NEEDS.get(c, c) in left for c in left):
                    with self.subTest(on=on, gone=gone):
                        new = corrected(*files, gone)
                        self.assertEqual(self.fits(*new), left)
                        self.assertEqual(self.round(new[1]), 6 + sum(c not in WAITS and bool(still_on(c, left)) for c in left))
                        halves = ((new[0], files[1]), (files[0], new[1])) if new[1] != files[1] else ()  # only one of the two files was corrected
                        for half in halves:
                            self.assertRaises(AssertionError, self.fits, *half)

    def test_one_line_chooses_the_set(self):
        """And a change that was only half made does not pass: the switch of P12 without its file, or its file without the switch."""
        texts = {name: with_set(name, ENTRIES) for name in SETS}
        lines = [x.splitlines() for x in texts.values()]
        self.assertEqual(sum(a != b for a, b in zip(*lines, strict=True)), 1)
        self.assertEqual(["p12" in self.fits(x) for x in texts.values()], [False, True])
        for name, value in (("set-p7", "2"), ("set-p12", "0")):
            other = next(engine for x, engine in SETS.items() if x != name)
            for half in (f'build = "{other}"', f'env = {{ GGML_VK_MMVQ_SHARED_FROM = "{value}" }}'):
                with self.subTest(set=name, half=half):
                    self.assertRaises(AssertionError, self.fits, CHOICE.sub(rf"\g<0>, {half}", texts[name]))

    def test_every_value_stands_in_one_line_only(self):
        """So another shape for P7, or an extra switch for the helper, needs one correction."""
        lines = re.findall(rf'^server-both-\w+-(\S+) .*?[{{,] (?:{"|".join(CHANGES.values())}) = "(?!0")', ENTRIES, re.M)
        self.assertLessEqual(set(lines), set(SETS))
        self.assertEqual(len(lines), len(set(lines)))
        more = ENTRIES.replace('_LARGE_M = "12288", ', '_LARGE_M = "12288", GGML_VK_RM_STDQ_INT = "4", ')
        self.assertEqual(self.fits(more), self.fits())

    def test_the_other_helper(self):
        entries, blocks = (x.replace("dflux", "dflash") for x in (ENTRIES, BLOCKS))
        self.fits(entries, blocks)
        self.assertIn("server-both-dflash-all", blocks)

    def test_the_new_entries_are_the_ones_in_use(self):
        if not ADDED:
            self.skipTest("the new entries are not in config.toml yet")
        self.assertTrue(KNOWN, "harness.diff is not applied. Without it, the harness would take these folders for official ones")
        now = tomllib.loads(IN_USE)
        for kind, entries in NEW.items():
            self.assertEqual({name: now[kind].get(name) for name in entries}, entries)

    def test_p12_has_what_it_needs(self):
        if CHOSEN != "set-p12":
            return
        row = re.search(r"^\| E128 \|.*", test_session.LEDGER, re.M)
        found = {"the hash of its ggml-vulkan.dll in the entries": NOT_BUILT not in NEW["engines"][SETS[CHOSEN]]["own_files"].values(),
                 "a result for E128 in the ledger": bool(row) and "| No result yet |" not in row[0],
                 "its predictions in plan.md": "| *open* |" not in PLAN}
        missing = [what for what, there in found.items() if not there]
        if missing and not ADDED:
            self.skipTest(f"P12 still needs {', '.join(missing)}")
        self.assertEqual(missing, [], "P12 still needs this, or the other set has to be chosen")

    def test_the_ten_questions_belong_to_this_set(self):
        """The driver remembers a setup that has passed by its name, and both sets use the same names. So after a change of the set, the questions
        have to be answered again. The normal values follow from them."""
        path, (cfg, _) = HERE / "state.json", full_config()
        state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"blocks": {}}
        for r in state["blocks"].get("questions", {}).get("runs", []):
            record = ROOT / "results/raw" / f"{r['run_id']}.json"
            if r["status"] == "ok" and record.is_file():
                then, run = json.loads(record.read_text(encoding="utf-8"))["config"], cfg["runs"][r["name"]]
                switches = {k: run["env"][k] for k in cfg["engines"][run["build"]]["switches"]}
                self.assertEqual((then["build"], {k: then["env"].get(k) for k in switches}), (run["build"], switches),
                                 f"{r['name']} answered the questions with other changes. Repeat them, see plan.md")
                self.assertIn(r["name"], bench.NORMAL_MS, "it has no normal value yet, see plan.md")

    def test_the_shape_is_the_one_that_was_chosen(self):
        found = {name: sorted((ROOT / "results/patches").glob(f"*/{name}")) for name in ("choice.json", "tiny.json")}
        chosen = {k: v for paths in found.values() if paths for k, v in json.loads(paths[-1].read_text(encoding="utf-8")).items()}
        used = dict(re.findall(rf'({CHANGES["p7"]}) = "(\w+)"', re.search(r"^server-both-\w+-set-p7 .*", ENTRIES, re.M)[0]))
        used.pop("GGML_VK_RM_STDQ_INT", None)  # may come with it for the helper's sake (E084)
        chosen.pop("GGML_VK_RM_STDQ_INT", None)
        self.assertEqual(used, chosen if "p7" in self.fits() else {}, "in new-entries.toml, and chosen by the tests of the shapes")

    def test_the_files_are_the_ones_that_were_tested(self):
        known = "".join((ROOT / x).read_text(encoding="utf-8") for x in ("engines/VERSIONS.md", "models/MANIFEST.md"))
        without, with_p12 = (NEW["engines"][name]["own_files"] for name in SETS.values())
        for name, found in (*without.items(), *with_p12.items()):
            if found != NOT_BUILT:
                self.assertRegex(known, rf"{re.escape(name.split('/')[-1])}`.*{found}", name)
        self.assertEqual({name for name in without.keys() | with_p12.keys() if without.get(name) != with_p12.get(name)}, {"ggml-vulkan.dll"},
                         "nothing else may differ between the two sets")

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

    def test_the_evening_adds_up(self):
        """The latest start in the plan is the latest time for the first timed run, minus the minutes of all steps before it."""
        steps = re.findall(r"^\| \d+ \| (.*) \| (\d+) \|$", PLAN.partition("\n## All commands in order\n")[2], re.M)
        before = list(itertools.takewhile(lambda step: " headline " not in step[0], steps))
        self.assertTrue(0 < len(before) < len(steps), "the timed runs are one of the steps")
        first, stated = (dt.datetime.fromisoformat(f"2026-12-25 {re.search(x, PLAN, re.M)[1]}") for x in (
            r"^\| until (\d\d:\d\d) \|", r"\*\*Latest start: (\d\d:\d\d)\.\*\*"))
        latest = first - dt.timedelta(minutes=sum(int(minutes) for _, minutes in before))
        self.assertTrue(stated <= latest < stated + dt.timedelta(minutes=10), f"the steps before the timed runs leave time until {latest:%H:%M}")

    def night(self, start, blocks, entries=ENTRIES):
        (self.dir / "blocks.toml").write_text(blocks, encoding="utf-8")
        with mock.patch.object(test_bench, "CONFIG", full_config(entries=entries)[0]):
            return test_session.night(self.dir, start.isoformat(), "08:00")[0]

    def test_what_fits_into_a_night(self):
        """For every start, as the plan says: its table is for the list as it is, the sentence below it for one change more. With fewer, there is more
        room. The ten questions are answered before that, by day."""
        usual = re.findall(r"^\| until (\d\d:\d\d) \|", PLAN, re.M)
        further = re.findall(r"\d\d:\d\d", re.search(r"^\*\*With N16 as a further change,\*\* .*", PLAN, re.M)[0])
        limits = {7: usual, 8: further}
        self.assertEqual([len(x) for x in limits.values()], [3, 3])
        closed = [dt.datetime(2026, 12, 26, 3, 30), dt.datetime(2026, 12, 26, 4, 20)]
        for entries, listed in self.versions():
            count = self.round(listed)
            asked = listed[listed.index('[[block]]\nid = "questions"'):listed.index('[[block]]\nid = "headline"')]
            blocks = listed.replace(asked, "").replace('after = ["questions"]\n', "")
            until = [dt.datetime.fromisoformat(f"2026-12-{26 if time < '12' else 25} {time}") for time in limits.get(count, usual)]
            for late in range(0, 360, 10):
                start = dt.datetime(2026, 12, 25, 21) + dt.timedelta(minutes=late)
                with self.subTest(start=f"{start:%H:%M}", runs=count):
                    steps = self.night(start, blocks, entries)
                    timed = [x[:2] for x in steps if x[2] == "headline"]
                    self.assertFalse([x for x in timed if x[0] < closed[1] and x[1] > closed[0]])
                    held = (len(timed) == count and timed[-1][1] < closed[0], "read-back" in [x[2] for x in steps], len(timed) == count)
                    for limit, kept in zip(until, held):
                        self.assertTrue(kept == (start <= limit) or kept and count not in limits)

    def round(self, blocks):
        """How many timed runs the night has: 7 as the list stands."""
        return len(session.steps(self.parts(blocks)[2][1]))

    def test_a_third_round_goes_on_where_the_night_has_ended(self):
        long = [self.parts(blocks)[2][1] for blocks in (BLOCKS, with_a_third_round(BLOCKS))]
        before, after = ([s["run"] for s in session.steps(b)] for b in long)
        self.assertEqual((after[:len(before)], len(after)), (before, len(before) + 3), "what is done keeps its number")
        state = {"blocks": {"headline": {"runs": [{"step": n, "name": x, "kind": "headline", "status": "ok"} for n, x in enumerate(before)]}}}
        left = session.resumed(long[1], state)
        self.assertEqual(left, [session.EXTRA, *range(len(before), len(after))], "an extra baseline comes first")
        ran = [*before, *(after[max(n, 0)] for n in left)]
        for baseline in ran[:2]:
            records = [{"run_id": str(n), "status": "ok", "config": {"name": x}} for n, x in enumerate(ran) if x in (baseline, ran[2])]
            self.assertEqual(session.compare.rounds_of(records, [baseline, ran[2]])[0], 3, f"all changes against {baseline}")


class EngineFolder(unittest.TestCase):
    """The engine folders of both sets, as far as somebody has made them. The one of the chosen set has to be there once the entries are in use."""

    def test_only_our_files_differ_from_the_official_folder(self):
        official = ROOT / tomllib.loads(IN_USE)["engines"]["llama_cpp"]["dir"]
        needed, made = ROOT / NEW["engines"][SETS[CHOSEN]]["dir"], [e for e in NEW["engines"].values() if (ROOT / e["dir"]).is_dir()]
        if ADDED and official.is_dir():
            self.assertTrue(needed.is_dir(), f"there is no {needed.name}, but this set is chosen")
        if not made:
            self.skipTest("neither of the two folders exists yet")

        def files(folder):
            return {p.relative_to(folder).as_posix(): bench.sha256_file(p) for p in folder.rglob("*") if p.is_file()}
        usual = files(official)
        for engine in made:
            with self.subTest(folder=engine["dir"]):
                ours, tested = files(ROOT / engine["dir"]), engine["own_files"]
                self.assertEqual(ours.keys(), usual.keys())
                self.assertEqual({name: found for name, found in ours.items() if found != usual[name]}, {name: x for name, x in tested.items() if "/" not in name})
                for name in (x for x in tested if "/" in x):
                    self.assertEqual(bench.sha256_file(ROOT / name), tested[name], name)


@unittest.skipUnless(KNOWN, "harness.diff is not applied yet")
class Prepared(test_session.NightCalls):
    """The whole list with the stand-in engine, which names the active switches in its log like the real one. The tests are in the classes below."""
    blocks, entries = BLOCKS, ENTRIES

    def setUp(self):
        with mock.patch.object(test_session, "full_config", lambda _=None: full_config(entries=self.entries)):
            super().setUp()
        listed = {b["id"]: b for b in tomllib.loads(BLOCKS)["block"]}
        self.names, self.asked = [r["run"] for r in listed["headline"]["runs"]], [q["run"] for q in listed["questions"]["quality"]]
        self.official, self.every = self.names[1:3]
        for name, engine in tomllib.loads(self.entries)["engines"].items():
            self.cfg["engines"][name] = {**self.stand_ins(engine), "port": self.cfg["engines"]["llama_cpp"]["port"]}
        for run in (self.cfg["defaults"], *self.cfg["runs"].values()):
            run.update(headline_warmup_minutes=0.02, headline_minutes=0.05)
        for name, tps in (("server-default", "300"), (self.official, "500")):
            self.cfg["runs"][name]["env"]["LLAMA_FAKE_TPS"] = tps
        (self.dir / "research").mkdir()
        (self.dir / "research/read_back.py").write_text(test_session.SCRIPT, encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(bench.record_reference(self.cfg, bench.find_run(self.cfg, "server-cpu"), "earlier"))


class Rehearsal(Prepared):
    def test_the_night_and_a_third_round(self):
        every, first = self.every, "server-default"
        self.set_clock("21:30")
        self.assertEqual(self.go("--until", "08:00"), 0, self.out.getvalue())
        self.assertEqual([r[1:] for r in self.ran("headline")], [(n, "ok") for n in (*self.names, first)])
        here, text = self.state("headline")["session"], (self.here / "results.md").read_text(encoding="utf-8")
        self.assertNotIn("The report failed", text)
        for name in self.asked:
            self.assertRegex(text, rf"\| `{name}` \| `{first if name == every else every}` \| .*\| passed \|")
        for name, other in ((self.official, first), (every, first), (every, self.official)):
            self.assertEqual(text.count(f"| `{name}` | `{other}` |"), 1, "only once, although these runs stand in the list twice")
        told = (self.here / "output-read-back.txt").read_text(encoding="utf-8")
        self.assertEqual([r["name"] for r in self.state("headline")["runs"] if r["run_id"] in told], [first, every, every, first])
        pairs = {(first, every): f"MAIN COMPARISON: our build against {self.official}", (self.official, every): "MAIN COMPARISON: A is the best setup without"}
        for name in self.asked:
            x, y = self.cfg["runs"][name]["env"], self.cfg["runs"][every]["env"]
            if name != every:
                pairs[name, every] = f"the difference shows what {' and '.join(k for k in x if x[k] != y[k])} contributes: same DLL"
        for (a, b), expected in pairs.items():
            self.assertEqual(self.main("compare", a, b, "--headline", "--session", here), 0, self.out.getvalue())
            self.assertIn(expected, self.out.getvalue())
            self.assertIn("WARNING: no control in this session", self.out.getvalue(), "the plan says so")
        self.write(with_a_third_round(BLOCKS))
        self.assertEqual(self.go("headline"), 0, self.out.getvalue())
        self.assertEqual(self.state("headline")["session"], here, "the same session goes on")
        self.assertEqual([r[1] for r in self.ran("headline")], [*self.names, first, first, self.official, every, first], "with an extra baseline")
        for baseline in (first, self.official):
            self.assertEqual(self.main("compare", baseline, every, "--headline", "--session", here), 0, self.out.getvalue())
            self.assertIn("3 alternating round(s)", self.out.getvalue())

    def test_a_setup_that_fails_the_questions_is_left_out(self):
        faults = dict(zip(reversed(self.asked), ("old-file", "wrong-answer")))  # the first one names no switch in its log
        for name, fault in faults.items():
            self.cfg["runs"][name]["env"]["LLAMA_FAKE"] = fault
        self.go("questions", "headline")
        self.assertEqual({r[1] for r in self.ran("headline") if r[2] != "ok"}, set(faults), self.out.getvalue())
        self.assertIn("the engine's log does not confirm ", (self.here / "results.md").read_text(encoding="utf-8"))


class WithP12(Prepared):
    entries = with_set("set-p12", ENTRIES)

    def test_a_device_that_refuses_the_program_is_noticed(self):
        """The log then names the switch all the same, and the usual program runs."""
        for name in self.asked:
            self.cfg["runs"][name]["env"]["LLAMA_FAKE"] = "refused"
        self.go("questions")
        runs = self.state("questions")["runs"]
        self.assertEqual([(r["name"], r["status"]) for r in runs], [(name, "failed") for name in self.asked], self.out.getvalue())
        for r in runs:
            self.assertIn('does not confirm GGML_VK_MMVQ_SHARED_FROM with "shared inputs in use for q4_0" and ', r["why"])

    def test_the_questions_pass(self):
        self.check(SETS["set-p12"])

    def check(self, build):
        self.assertEqual(self.go("questions"), 0, self.out.getvalue())
        self.assertEqual([r[1:] for r in self.ran("questions")], [(name, "ok") for name in self.asked])
        self.assertEqual({session.read(r["run_id"])["config"]["build"] for r in self.state("questions")["runs"]}, {build})


class WithoutP12(WithP12):
    entries = with_set("set-p7", ENTRIES)
    test_a_device_that_refuses_the_program_is_noticed = None  # nothing to refuse

    def test_the_questions_pass(self):
        self.check(SETS["set-p7"])


if __name__ == "__main__":
    unittest.main()
