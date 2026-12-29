r"""Quick tests for assistant.py and results\assistant\questions.toml, without an engine: python -B research\test_assistant.py. Under a minute.

They work the right answers out again, grade many forms of right and wrong answers, judge made-up logs, and run whole parts with a stand-in that
takes the place of the engine.
"""
import contextlib
import dataclasses
import datetime as dt
import io
import itertools
import json
import math
import re
import secrets
import shutil
import sys
import time
import unittest
from collections import Counter
from fractions import Fraction
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import assistant  # noqa: E402
import bench  # noqa: E402  (assistant has added its folder to the path)
import winsys  # noqa: E402

DATA = assistant.load_questions()
Q = {q["id"]: q for q in DATA["question"] + DATA["long"]}
PARTS = assistant.PARTS


def quiet():
    return contextlib.redirect_stdout(io.StringIO())


def reading_days(pages=336, day=0):
    while pages > 0:
        day += 1
        pages -= 24 if day <= 7 else 28
    return day


# The answers that are numbers, worked out again. The programs in the questions are run instead, see below
CALCULATED = {
    "violin-strings": len("GDAE"), "paint": 7.5 / 3 * 8, "rent-shares": 1260 / (2 + 3 + 4) * 4, "savings": 2000 * 1.03 ** 2,
    "parking": 3 + 2 * math.ceil((4 * 60 + 20 - 60) / 60), "phone-payments": (480 - 120) / 9, "neither-of-both": 28 - (17 + 12 - 6),
    "reading-days": reading_days(), "laps": 18 * 400 / 1000, "download-time": 3.6 * 1000 * 8 / 48 / 60, "feet-and-inches": (8 * 12 + 3) * 2.54,
    "hours-to-seconds": 2 * 3600 + 35 * 60, "metres-per-second": 90 * 1000 / 3600, "bottles": 6 * 750, "ferry": 84 - 31 + 12 + 9,
    "pottery-course": 90 - 20, "marbles": len(("red", "blue", "green")) + 1, "coffee-stamps": 23 + 23 // 5,
    "five-chairs": next(c for c in range(1, 6) if c > 3 and abs(c - 3) != 1), "spreadsheet": (2 + 3 + 7) * 4}


class Questions(unittest.TestCase):
    def test_file(self):
        self.assertEqual(assistant.faults_of(DATA), [])
        topics = Counter(q["topic"] for q in DATA["question"])
        self.assertEqual(sum(topics.values()), 48)
        self.assertEqual(len(topics), 7)
        self.assertGreaterEqual(min(topics.values()), 6)

    def test_a_mistake_in_the_file_is_found(self):
        broken = json.loads(json.dumps(DATA))
        broken["question"][0] = dict(broken["question"][0], kind="choice", options=["Peru", "Chile"], answer="Brazil")
        self.assertTrue(any("not one of the options" in x for x in assistant.faults_of(broken)))

    def test_calculated_answers(self):
        for name, value in CALCULATED.items():
            with self.subTest(name):
                self.assertAlmostEqual(Q[name]["answer"], value, places=6)

    def test_programs(self):
        run = set()
        for q in DATA["question"]:
            code = re.search(r"```python\n(.*?)```", q["ask"], re.S)
            if not code:
                continue
            run.add(q["id"])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                exec(code[1], {})  # only the few lines written for questions.toml
            with self.subTest(q["id"]):
                self.assertEqual(out.getvalue().strip(), str(q["answer"]) if q["kind"] == "number" else q["accept"][0])
        numbers = {q["id"] for q in DATA["question"] if q["kind"] == "number"}
        self.assertEqual(numbers - run, set(CALCULATED), "a number that nobody has worked out again")

    def test_logic_and_lists(self):
        queues = [p for p in itertools.permutations(("Ana", "Ben", "Carl", "Dora"))
                  if p[0] == "Carl" and p.index("Ana") == p.index("Ben") + 1 and p.index("Dora") > p.index("Ana")]
        self.assertEqual([p[-1] for p in queues], [Q["queue"]["answer"]])
        ages = [p for p in itertools.permutations(("Sam", "Pia", "Quinn", "Rosa"))  # the oldest first
                if p.index("Sam") < p.index("Pia") < p.index("Quinn") < p.index("Rosa")]
        self.assertEqual([p[1] for p in ages], [Q["second-oldest"]["answer"]])
        true_labels = {box: (box == "A") + (box != "B") + (box != "A") for box in "ABC"}
        self.assertEqual([box for box, n in true_labels.items() if n == 1], [Q["three-boxes"]["answer"]])
        squares = [x for x in Q["square-number"]["options"] if math.isqrt(int(x)) ** 2 == int(x)]
        self.assertEqual(squares, [Q["square-number"]["answer"]])
        self.assertEqual(max(Q["largest-fraction"]["options"], key=Fraction), Q["largest-fraction"]["answer"])


GRADES = [  # question, answer, right?
    ("paint", "One room needs 2.5 litres.\n\nAnswer: 20", True),
    ("paint", "**Answer:** 20 litres", True),
    ("paint", "**Answer**: 20", True),
    ("paint", "- Final answer: **20 litres**.", True),
    ("paint", "Answer: \\boxed{20}", True),
    ("paint", "Answer: 8 x 2.5 = 20 litres", True),
    ("paint", "Answer: twenty", True),
    ("paint", "Answer:\n\n20 litres\n\nTell me if you need more.", True),
    ("paint", "The answer is 20.", True),
    ("paint", "So **20 litres** are enough for 8 rooms.", True),
    ("paint", "Answer: 2.5", False),
    ("paint", "Answer: 20\n\nNo, that was wrong.\n\nAnswer: 25", False),
    ("paint", "Answer: 200", False),
    ("paint", "I am not sure.", False),
    ("savings", "Answer: 2,121.80 euros", True),
    ("savings", "Answer: 2121,80", True),
    ("savings", "Answer: 2,120", False),
    ("hours-to-seconds", "Answer: 9 300 seconds", True),
    ("hours-to-seconds", "Answer: 9,300", True),
    ("feet-and-inches", "Answer: 251.5", False),
    ("laps", "$18 \\times 400 = 7{,}200$ m\n\n**Answer:** $7.2$ km", True),
    ("reading-days", "Answer: Day 13", True),
    ("reading-days", "Answer: the 13th day", True),
    ("coffee-stamps", "Answer: twenty-seven", True),
    ("calls-itself", "Answer: one hundred and five", False),  # words are only read up to 99
    ("three-boxes", "Answer: Box B", True),
    ("three-boxes", "Answer: B, because A and C do not fit", False),  # names all three
    ("three-boxes", "Answer: C", False),
    ("charger-light", "Answer: The charger (not the battery)", True),
    ("charger-light", "Answer: battery", False),
    ("warranty", "Answer: No.", True),
    ("warranty", "Answer: Yes, it does not matter", False),
    ("cousins", "Answer: **Yes**", True),
    ("largest-fraction", "Answer: $\\frac{5}{12}$", True),
    ("largest-fraction", "Answer: 2/5", False),
    ("safe-dish", "Answer: Chickpea stew with tomatoes", True),
    ("safe-dish", "Answer: C: chickpea stew", True),
    ("safe-dish", "Answer: D: rice with vegetables and almonds", False),
    ("phone-plan", "Answer: Plan M", True),
    ("phone-plan", "Answer: Plan XL", False),
    ("part-of-a-word", "Answer: `ARD`", True),
    ("part-of-a-word", "Answer: ard", False),
    ("part-of-a-word", "Answer: GARD", False),
    ("last-entry", "Answer: 20:15", True),
    ("last-entry", "Answer: 8:15 PM", True),
    ("last-entry", "Answer: 17:15", False),
    ("frankenstein", "Answer: Mary Shelley", True),
    ("frankenstein", "Answer: Percy Bysshe Shelley", False),
    ("air", "Answer: Nitrogen (N₂)", True),
    ("air", "Answer: Oxygen", False),
    ("misspelled", "Answer: seperate (right: separate)", True),
    ("square-number", "Answer: 121 = 11²", True)]


class Grading(unittest.TestCase):
    def test_answers(self):
        for name, text, right in GRADES:
            with self.subTest(name, text=text):
                self.assertEqual(assistant.grade(Q[name], text)[0], right, assistant.grade(Q[name], text))

    def test_unfinished_and_empty(self):
        self.assertEqual(assistant.grade(Q["paint"], "Answer: 20", "limit")[:2], (False, "reached the token limit"))
        self.assertEqual(assistant.grade(Q["paint"], " \n")[:2], (False, "empty answer"))
        self.assertFalse(assistant.grade(Q["paint"], "Answer:")[0])

    def test_marked(self):
        self.assertTrue(assistant.grade(Q["paint"], "Answer: 20")[2])
        self.assertFalse(assistant.grade(Q["paint"], "It is 20")[2])

    def test_the_first_line_counts_for_long_inputs(self):
        text = "Answer: Henrik Solberg\n\nA report about the centre.\n\nThe answer: somebody else"
        self.assertTrue(assistant.grade(Q["spare-key"], text, "stop", True)[0])
        self.assertFalse(assistant.grade(Q["spare-key"], text)[0])

    def test_what_was_said_fits_into_a_table(self):
        self.assertNotIn("|", assistant.grade(Q["paint"], "Answer: 3 | 4")[1])


class Requests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(bench, "load_prompt", lambda name: f"The prompt {name}.")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.jobs = assistant.requests(PARTS["u1"], DATA)

    def test_pairs(self):
        self.assertEqual(len(self.jobs), 2 * (48 + 20))
        for a, b in zip(self.jobs[::2], self.jobs[1::2]):
            self.assertEqual((a.name, a.kind), (b.name, b.kind))
            self.assertNotEqual(a.brief, b.brief)
        first = Counter((job.kind, job.brief) for job in self.jobs[::2])
        self.assertEqual(dict(first), {("question", False): 24, ("question", True): 24, ("tuning", False): 10, ("tuning", True): 10})

    def test_the_sentence(self):
        for job in self.jobs:
            self.assertEqual("Answer briefly." in job.text, job.brief, job.name)
            self.assertEqual('"Answer:"' in job.text, job.kind == "question", job.name)
        self.assertTrue(next(job for job in self.jobs if job.brief and job.kind == "tuning").text.endswith("\n\nAnswer briefly."))

    def test_order(self):
        self.assertEqual([job.name for job in self.jobs[::2] if job.kind == "tuning"], assistant.TUNING)
        asked = [job.name for job in self.jobs[::2] if job.kind == "question"]
        for part in ("u2-9b", "u4", "thinking-lfm3"):
            self.assertEqual([job.name for job in assistant.requests(PARTS[part], DATA)], asked)
        self.assertEqual(len({Q[name]["topic"] for name in asked[:7]}), 7)
        kinds = [job.kind for job in self.jobs[::2]]
        self.assertLessEqual(max(len(list(group)) for _, group in itertools.groupby(kinds)), 3, "the tuning prompts are not spread evenly")

    def test_limits(self):
        self.assertEqual({job.limit for job in self.jobs}, {1024, 2048})
        self.assertEqual({job.limit for job in assistant.requests(PARTS["thinking-9b"], DATA)}, {1024 + 512})

    def test_rehearsal(self):
        self.assertEqual(len(assistant.requests(PARTS["u1"], DATA, trial=True)), 2 * 3)


class LongInputs(unittest.TestCase):
    def setUp(self):
        self.long, self.size = DATA["long"], assistant.SIZES["4k"] - assistant.AROUND
        self.book = assistant.log_book(self.long, self.size)

    def test_the_search_finds_the_entry(self):
        for seed in (assistant.SEED, assistant.SEED + 1, 1, 2, 3):
            book = assistant.log_book(self.long, self.size, seed)
            for q in self.long:
                with self.subTest(q["id"], seed=seed):
                    self.assertTrue(any(q["entry"] in e for e in assistant.search(q["ask"], book, 900)))

    def test_size(self):
        for q in self.long:
            for size, wanted in assistant.SIZES.items():
                tokens = assistant.rough_tokens(assistant.long_request(q, self.book, size)[0])
                with self.subTest(q["id"], size=size, tokens=tokens):
                    self.assertLess(abs(tokens / wanted - 1), 0.1)

    def test_always_the_same(self):
        self.assertEqual(self.book, assistant.log_book(self.long, self.size))

    def test_only_one_entry_has_the_answer(self):
        others = [e.split(": ", 1)[1] for e in self.book if not any(q["entry"] in e for q in self.long)]
        self.assertEqual(len(others), len(self.book) - 3)
        text = " ".join(others)
        for word in ("day", "boiler", "folding", "tuner", "Henrik", "Solberg", "Achterberg"):  # "day" covers all days of the week
            self.assertNotRegex(text, rf"(?i){word}\b")
        self.assertNotRegex(text, r"\b(26|34)\b")

    def test_thirds(self):
        places = [next(i for i, e in enumerate(self.book) if q["entry"] in e) / len(self.book) for q in self.long]
        self.assertEqual([int(3 * p) for p in places], [0, 1, 2])


class Verdicts(unittest.TestCase):
    def test_u1(self):
        both, one, neither = {"a": 0.2, "b": 0.3}, {"a": 0.19, "b": 0.3}, {"a": 0.1, "b": 0.1}
        for saved, more_wrong, n, verdict in (
                (both, 4, 144, "goes on"), (both, 5, 144, "ends"), (one, 4, 144, "goes on in part, only for b"), (one, 5, 144, "ends"),
                (neither, -2, 144, "ends"), (neither, 0, 48, "ends"), (both, 0, 96, "open, because only 96 of 144 pairs are there")):
            with self.subTest(saved=saved, more_wrong=more_wrong, n=n):
                self.assertEqual(assistant.verdict_u1(saved, more_wrong, n), verdict)

    def test_u2(self):
        for ratio, fewer, low, verdict in ((1.2, 4, 1.01, "goes on"), (1.19, 0, 1.1, "ends"), (1.8, 5, 1.4, "ends"), (1.2, 0, 1.0, "open"),
                                           (1.3, -3, 1.1, "goes on"), (1.3, 5, 0.9, "ends")):
            with self.subTest(ratio=ratio, fewer=fewer, low=low):
                self.assertEqual(assistant.verdict_u2(ratio, fewer, low), verdict)

    def test_choose(self):
        self.assertEqual(assistant.choose({"minicpm5": 10, "minicpm5-no-fusion": 10.4}), "minicpm5")
        self.assertEqual(assistant.choose({"minicpm5": 10, "minicpm5-no-fusion": 10.6}), "minicpm5-no-fusion")
        self.assertEqual(assistant.choose({"minicpm5-no-fusion": 9}), "minicpm5-no-fusion")
        self.assertEqual(assistant.choose({"minicpm5": 9}), "minicpm5")
        self.assertIsNone(assistant.choose({}))

    def test_wait_for(self):
        rows = [{"wait_s": 47.0, "tokens": 256, "tps": 16.0}]
        self.assertAlmostEqual(assistant.wait_for(rows, 256), 47)
        self.assertAlmostEqual(assistant.wait_for(rows, 64), 47 - 192 / 16)

    def test_per_minute(self):
        fast, slow = ([{"right": i != 0, "wait_s": s} for i in range(4)] for s in (5.0, 10.0))
        self.assertAlmostEqual(assistant.per_minute(slow), 60 * 3 / 40)
        self.assertAlmostEqual(assistant.times_better(list(zip(slow, fast))), 2)
        with mock.patch.object(assistant, "DRAWS", 200):
            low, high = assistant.spread(list(zip(slow, fast)), assistant.times_better)
        self.assertAlmostEqual(low, 2)
        self.assertAlmostEqual(high, 2)


class Start(unittest.TestCase):
    """May a part start, and may it go on?"""

    def test_scan(self):
        class Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 27, *self.time)
        with mock.patch.object(assistant.dt, "datetime", Clock), mock.patch.object(winsys, "memory", lambda: {"available_mib": 25000.0}):
            for self.time, part, free in (((22, 0), "u1", True), ((2, 30), "u1", False), ((2, 30), "u4", True), ((3, 30), "u4", False),
                                          ((4, 20), "u1", True), ((23, 50), "u1", True)):
                with self.subTest(self.time, part=part):
                    self.assertEqual(assistant.obstacle(PARTS[part], PARTS[part].setup) is None, free)

    def test_ram(self):
        now = dataclasses.replace(PARTS["u3-openvino"], minutes=0)
        with mock.patch.object(assistant, "SCAN", (dt.time(0), dt.time(0))):  # so that the hour of this test does not matter
            for free, enough in ((14000.0, False), (20000.0, True)):
                with mock.patch.object(winsys, "memory", lambda: {"available_mib": free}):
                    self.assertEqual(assistant.obstacle(now, "9b-openvino") is None, enough)

    def guard(self, why, free):
        guard = assistant.Guard(1)
        guard.engine = mock.Mock()
        with mock.patch.object(assistant, "hindrance", lambda: why), mock.patch.object(winsys, "memory", lambda: {"available_mib": free}):
            guard.run()  # returns after the first look, a second later
        return guard

    def test_guard(self):
        lid, ram = self.guard("the lid is closed", 9000.0), self.guard(None, 1000.0)
        for guard in (lid, ram):
            guard.engine.proc.kill.assert_called_once()
        self.assertEqual((lid.why, lid.all_over), ("the lid is closed", True))
        self.assertFalse(ram.all_over)
        self.assertIn("RAM", ram.why)

    def test_guard_without_an_engine(self):
        guard = assistant.Guard(1)
        with mock.patch.object(assistant, "hindrance", lambda: "the lid is closed"), \
                mock.patch.object(assistant._thread, "interrupt_main") as interrupt:
            guard.run()
        interrupt.assert_called_once()


# ---------------------------------------------------------------- whole parts, with a stand-in for the engine

def right_answer(q):
    return q["answer"] if "answer" in q else q["accept"][0]


class StandIn:
    """Answers at once. The class attributes say how, so that a test can change them."""
    guesses_in_log = False
    broken, started, speed, thoughts, more = (), [], {}, "First I count.", {}

    def __init__(self, cfg, run, model, helper, tag):
        self.run, self.model, self.proc, self.peak, self.command, self.ready_s = run, model, None, {}, [], 1.0
        self.log_path, self.out_path = bench.WORK / f"{tag}.engine.log", bench.WORK / f"{tag}.stdout.jsonl"

    def version(self):
        return "a stand-in"

    def start(self):
        self.started.append(self.run["name"])
        if self.run["name"] in self.broken:
            raise bench.RunError("it did not start")
        self.log_path.write_text("", encoding="utf-8")
        self.proc = mock.Mock()

    def stop(self):
        return []

    def log_text(self, offset=0):
        return ""

    def tokens(self, text):
        return text.split()

    def chat(self, messages, limit, need_text, thinking):
        if self.run["parallel"] > 1:
            time.sleep(0.01)  # or a whole batch would take 0.00 s
        asked = messages[0]["content"]
        q = next((q for q in Q.values() if q["ask"].strip() in asked), None)
        text = "A short text." if "Answer briefly." in asked else "A text that is much longer."
        if q:
            text = f"Some words.\n\nAnswer: {right_answer(q)}"
        thoughts = self.thoughts if thinking else ""
        tokens, tps = len(f"{thoughts} {text}".split()), self.speed.get(self.run["name"], 10.0)
        return {"prompt_tokens": 100, "prompt_tokens_cached": 0, "prompt_ms": 500.0, "gen_tokens": tokens, "gen_tps": tps, "gen_tps_client": tps,
                "draft_tokens": 7, "draft_accepted": 3, "stop_reason": "stop", "ttft_ms": 500.0, "wall_ms": 500.0 + 1e3 * tokens / tps,
                "output_text": text, **({"thinking_text": thoughts} if thoughts else {}), **self.more}, {}


class WholeParts(unittest.TestCase):
    def setUp(self):
        self.folder = bench.BENCH / ".work" / f"test-{secrets.token_hex(4)}"
        self.folder.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        start = {"warm": False, "busy": False, "thermal_c": {"TZS0": 50.0, "TZS1": 44.0}, "cpu_load_pct": 1.0}
        model = {"path": "a file", "size_bytes": 1, "actual_sha256": "0", "helper": "a helper by somebody"}
        for where, name, new in (
                (bench, "WORK", self.folder), (bench, "raw_folder", lambda smoke: self.folder / "raw"), (bench, "check_memory", mock.Mock()),
                (bench, "cool_down", lambda run: start), (bench, "conditions", dict), (bench, "GpuSensors", mock.Mock()),
                (bench, "check_laptop", lambda sampler: None), (bench, "resolve_model", lambda cfg, name, template: dict(model, name=name)),
                (winsys, "Sampler", lambda *a, **b: mock.Mock(rows=[{"available_mib": 9000.0, "thermal_c": {"TZS0": 60.0, "TZS1": 55.0}}])),
                (assistant, "ENGINES", {"llama-server": StandIn, "ovms": StandIn}), (assistant, "FILES", {}), (assistant, "DRAWS", 200),
                (assistant, "refusal", lambda: None), (assistant, "obstacle", lambda part, setup: None), (assistant, "hindrance", lambda: None),
                (assistant.Talk, "pause", lambda talk: None), (StandIn, "started", []), (StandIn, "broken", ()), (StandIn, "speed", {}),
                (StandIn, "more", {}), (StandIn, "thoughts", "First I count.")):
            patcher = mock.patch.object(where, name, new)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.cfg = assistant.config()
        self.log = assistant.Log(self.folder / "evening")
        self.log.run["starts"].append({"questions_sha256": bench.sha256_file(assistant.QUESTIONS)})

    def run_parts(self, *names):
        with quiet():
            return assistant.run_parts(self.log, self.cfg, DATA, [PARTS[name] for name in names])

    def rows(self):
        return [json.loads(x) for x in self.log.answers.read_text(encoding="utf-8").splitlines()]

    def report(self):
        with quiet():
            return assistant.report(self.log.folder)

    def test_u1(self):
        self.assertEqual(self.run_parts("u1"), 0)
        rows = [r for r in self.rows() if r["phase"] == "measured"]
        self.assertEqual(len(rows), 2 * (48 + 20))
        self.assertTrue(all(r["right"] for r in rows if r["kind"] == "question"))
        self.assertTrue(all(isinstance(r[key], (int, float)) for r in rows for key in ("reading_s", "writing_s", "wait_s", "tokens", "tzs1_c")))
        text = self.report()
        self.assertIn("## U1, shorter answers: open, because only 48 of 144 pairs are there\n", text)
        self.assertIn("SJTU-DAI-Sys", text)
        self.assertIn("None of this counts toward the 3x target", text)
        self.assertEqual((self.log.folder / "summary.md").read_text(encoding="utf-8"), text)

    def test_no_answers_about_the_articles_in_the_public_file(self):
        self.run_parts("u1")
        for line in self.log.answers.read_text(encoding="utf-8").splitlines():
            self.assertTrue(line.startswith('{"prompt": '))
            row = json.loads(line)
            if row["prompt"] in assistant.ARTICLES:
                self.assertIsNone(row["text"])
        kept = json.loads(self.log.raw.read_text(encoding="utf-8"))["answers"]
        self.assertEqual(Counter(r["prompt"] for r in kept), Counter({p: 2 for p in assistant.ARTICLES}))
        self.assertTrue(all(r["text"] for r in kept))

    def test_u2(self):
        StandIn.speed = {"minicpm5-default": 10.0, "minicpm5-no-fusion": 15.0, "lfm3-default": 40.0}
        self.assertEqual(self.run_parts(*assistant.TESTS["u2"]), 0)
        self.assertEqual(self.log.run["minicpm5"], "minicpm5-no-fusion")
        self.assertEqual({a["part"]: a["setup"] for a in self.log.run["attempts"]}["u2-minicpm5"], "minicpm5-no-fusion")
        text = self.report()
        self.assertIn("LFM3-1.7B goes on", text)
        self.assertIn("48 of 48", text)

    def test_the_main_evening(self):
        self.assertEqual(self.run_parts(*assistant.TESTS["all"]), 0)
        self.assertEqual([a["thinking"] for a in self.log.run["attempts"]], [False] * 10)
        text = self.report()
        self.assertIn("## U1, shorter answers: goes on in part, only for the tuning prompts\n", text)  # the stand-in is only shorter there
        self.assertIn("Here +0 in 144 pairs", text)
        for missing in ("not measured", "not complete", "open"):
            self.assertNotIn(missing, "".join(line for line in text.splitlines() if line.startswith("## ")))

    def test_thinking(self):
        self.assertEqual(self.run_parts("thinking-lfm3"), 0)
        rows = [r for r in self.rows() if r["phase"] == "measured"]
        self.assertEqual({(r["thinking"], r["thinking_tokens"], r["thoughts"]) for r in rows}, {(True, 3, "First I count.")})
        self.assertEqual(self.log.run["attempts"][0]["config"]["args"][-2:], ["--reasoning-budget", "512"])
        self.assertFalse([w for w in self.log.run["attempts"][0]["warnings"] if "thinking" in w])

    def test_too_many_thoughts(self):
        StandIn.thoughts = "word " * 600
        self.run_parts("thinking-lfm3")
        self.assertEqual(sum("the limit is 512" in w for w in self.log.run["attempts"][0]["warnings"]), 48 + 7)  # with the seven of the warm-up

    def test_thoughts_that_the_engine_left_in_the_answer(self):
        StandIn.more = {"output_text": "Let me see.\n</think>\n\nAnswer: 20"}
        self.run_parts("u2-9b")
        row = next(r for r in self.rows() if r["phase"] == "measured" and r["prompt"] == "paint")
        self.assertEqual((row["thoughts"], row["text"].strip(), row["right"]), ("Let me see.", "Answer: 20", True))
        self.assertTrue(any("although it is off" in w for w in self.log.run["attempts"][0]["warnings"]))

    def test_u3(self):
        self.assertEqual(self.run_parts(*assistant.TESTS["u3"]), 0)
        rows = [r for r in self.rows() if r["phase"] == "measured"]
        self.assertEqual(Counter(r["size"] for r in rows), Counter({"4k": 9, "1k": 9}))
        self.assertTrue(all(r["right"] for r in rows))
        text = self.report()
        self.assertIn("9B in OpenVINO with DFlash", text)
        self.assertIn("a helper by somebody", text)

    def test_u3_with_the_other_helper(self):
        StandIn.broken = ("ovms-gpu-dflash",)
        self.assertEqual(self.run_parts("u3-openvino-helper"), 0)
        self.assertEqual([(a["setup"], a["status"]) for a in self.log.run["attempts"]], [("9b-openvino-dflash", "failed"), ("9b-openvino-mtp", "ok")])
        self.assertIn("9B in OpenVINO with MTP", self.report())

    def test_u4(self):
        self.assertEqual(self.run_parts("u4"), 0)
        batches = self.log.run["attempts"][0]["batches"]
        self.assertEqual([(b["kind"], b["answers"]) for b in batches], [("tuning", 8)] * 3 + [("question", 48)])
        self.assertEqual(self.log.run["attempts"][0]["config"]["parallel"], 8)
        self.assertIn("tok/s in all", self.report())

    def test_a_part_that_fails_is_repeated_once(self):
        StandIn.broken = ("server-igpu-dflux",)
        self.assertEqual(self.run_parts("u2-9b", "u2-lfm3"), 1)
        self.assertEqual([(a["part"], a["attempt"], a["status"]) for a in self.log.run["attempts"]],
                         [("u2-9b", 1, "failed"), ("u2-9b", 2, "failed"), ("u2-lfm3", 1, "ok")])

    def test_bad_answers_end_the_part(self):
        for more, why in (({"prompt_tokens_cached": 50}, "cache"), ({"draft_tokens": 0, "gen_tokens": 100}, "no guesses"),
                          ({"prompt_tokens": 4000, "gen_tokens": 200}, "do not fit")):
            StandIn.more = more
            self.run_parts("u2-9b")
            self.assertIn(why, self.log.run["attempts"][-1]["error"])

    def test_going_on_later(self):
        self.run_parts("u2-lfm3")
        self.log = assistant.Log(self.log.folder)
        self.assertEqual(self.run_parts("u2-lfm3"), 0)
        self.assertEqual(len(StandIn.started), 1)

    def test_an_end_that_was_not_recorded(self):
        self.log.begin(PARTS["u2-lfm3"], "lfm3")
        self.log = assistant.Log(self.log.folder)
        self.assertEqual(self.log.run["attempts"][0]["status"], "stopped")
        self.run_parts("u2-lfm3")
        self.assertEqual([(a["attempt"], a["status"]) for a in self.log.run["attempts"]], [(1, "stopped"), (2, "ok")])
        self.assertIn("48 of 48", self.report())  # only the answers of the second try count

    def test_a_stop_ends_everything(self):
        guard, gone = mock.Mock(why="the file STOP asks for it", all_over=True), bench.RunError("it is gone")
        with mock.patch.object(assistant, "Guard", lambda minutes: guard), mock.patch.object(StandIn, "chat", side_effect=gone):
            self.assertEqual(self.run_parts("u2-lfm3", "u2-9b"), 1)
        self.assertEqual([(a["status"], a["error"]) for a in self.log.run["attempts"]], [("stopped", "the file STOP asks for it")])

    def test_rehearsal(self):
        self.log.run["trial"] = True
        self.assertEqual(self.run_parts(*assistant.TESTS["trial"]), 0)
        self.assertLess(len(self.rows()), 150)
        self.assertIn("only a rehearsal", self.report())

    def command(self, *argv):
        """The exit code of a whole command, with its folders of results in the temporary folder."""
        with mock.patch.object(assistant, "OUT", self.folder), mock.patch.object(bench, "engine_lock", lambda task: contextlib.nullcontext()), \
                mock.patch.object(bench, "plans", lambda smoke: {}), mock.patch.object(winsys, "hardware", dict), quiet():
            return assistant.main(list(argv))

    def test_commands(self):
        (self.folder / "plan.md").write_text("A plan.\n", encoding="utf-8")
        self.assertEqual(self.command("trial"), 0)
        trial, = self.folder.glob("trial-*")
        (trial / "summary.md").unlink()
        self.assertEqual(self.command("report"), 0)  # there is no other folder with answers
        self.assertTrue((trial / "summary.md").exists())
        self.assertEqual(self.command("u2", "--folder", str(trial)), 3, "a rehearsal must not become a result")
        self.assertEqual(self.command("one", "lfm3", "--thinking"), 0)
        run = json.loads(next(self.folder.glob("20*/run.json")).read_text(encoding="utf-8"))
        self.assertEqual([(a["part"], a["thinking"], a["status"]) for a in run["attempts"]], [("one-lfm3-thinking", True, "ok")])

    def test_nothing_starts_if_it_may_not(self):
        (self.folder / "plan.md").write_text("A plan.\n", encoding="utf-8")
        for name, new in (("refusal", lambda: "the lid is closed"), ("obstacle", lambda part, setup: "it is too late")):
            with mock.patch.object(assistant, name, new):
                self.assertEqual(self.command("u4"), 3)
        self.assertEqual(StandIn.started, [])


class Judging(unittest.TestCase):
    """The report about made-up logs."""

    def setUp(self):
        self.folder = bench.BENCH / ".work" / f"test-{secrets.token_hex(4)}"
        self.folder.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        patcher = mock.patch.object(assistant, "DRAWS", 200)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.attempts, self.lines = [], []

    def add(self, part, setup, wait, brief=False, wrong=0, kind="question", **more):
        """All requests of a kind, answered in this many seconds each, and the first ones of them wrong."""
        if part not in [a["part"] for a in self.attempts]:
            self.attempts.append({"part": part, "attempt": 1, "setup": setup, "status": "ok", "error": None, "warnings": [], "probes": [], "batches": []})
        for i, name in enumerate(assistant.TUNING if kind == "tuning" else [q["id"] for q in DATA[kind]]):
            text = "A text." if kind == "tuning" else "Answer: I do not know" if i < wrong else f"Answer: {right_answer(Q[name])}"
            self.lines.append({
                "prompt": name, "kind": kind, "part": part, "attempt": 1, "phase": "measured", "setup": setup, "brief": brief, "thinking": False,
                "started_utc": f"2020-01-01T10:{i:02}:00+00:00", "reading_s": 1.0, "writing_s": wait - 1, "wait_s": wait, "prompt_tokens": 100,
                "tokens": 100, "thinking_tokens": 0, "tps": 15.0, "stop_reason": "stop", "right": None if kind == "tuning" else i >= wrong,
                "why": None, "marked": True, "text": text, **more})

    def judge(self):
        run = {"trial": False, "minicpm5": None, "attempts": self.attempts, "starts": [{"questions_sha256": bench.sha256_file(assistant.QUESTIONS)}]}
        (self.folder / "run.json").write_text(json.dumps(run), encoding="utf-8")
        (self.folder / "answers.jsonl").write_text("".join(json.dumps(x) + "\n" for x in self.lines), encoding="utf-8")
        return assistant.report(self.folder)

    def u1(self, nine=0, minicpm5=0, lfm3=0):
        """All three models with and without the sentence. With it, every answer is finished 40% sooner, and so many more are wrong. Below zero, so
        many are wrong without it instead."""
        for brief, wait in ((False, 10.0), (True, 6.0)):
            self.add("u1", "9b-dflux", wait, brief, kind="tuning")
            for part, setup, more in (("u1", "9b-dflux", nine), ("u2-minicpm5", "minicpm5", minicpm5), ("u2-lfm3", "lfm3", lfm3)):
                self.add(part, setup, wait, brief, wrong=max(0, more if brief else -more))

    def test_u1_goes_on(self):
        self.u1(nine=2, minicpm5=1, lfm3=1)
        text = self.judge()
        self.assertIn("## U1, shorter answers: goes on\n", text)
        self.assertIn("**40%**", text)
        self.assertIn("Here +4 in 144 pairs", text)

    def test_u1_ends(self):
        self.u1(nine=2, minicpm5=2, lfm3=1)
        text = self.judge()
        self.assertIn("## U1, shorter answers: ends\n", text)
        self.assertNotIn("The sentence is not for", text)
        self.assertIn('"I do not know"', text)

    def test_u1_is_not_for_one_of_the_models(self):
        self.u1(minicpm5=5, lfm3=-2)
        text = self.judge()
        self.assertIn("## U1, shorter answers: goes on, but not for MiniCPM5\n", text)
        self.assertIn("**The sentence is not for MiniCPM5:** there alone, 5 more answers are wrong with it.", text)
        for line in ("| 9B with DFlux | 48 | 40% | 48 | 48 | 0 | 0 | **+0** |", "| MiniCPM5 | 48 | 40% | 48 | 43 | 5 | 0 | **+5** |",
                     "| LFM3-1.7B | 48 | 40% | 46 | 48 | 0 | 2 | **-2** |"):
            self.assertIn(line, text)

    def test_unfinished_answers_do_not_count_in_the_times(self):
        self.u1()
        long = next(x for x in self.lines if x["kind"] == "tuning" and not x["brief"])
        long.update(stop_reason="limit", why="reached the token limit", wait_s=200.0)
        self.assertIn("the tuning prompts, 19 of 20 pairs", self.judge())

    def test_u2(self):
        self.add("u2-9b", "9b-dflux", 8.0, wrong=8)
        self.add("u2-minicpm5", "minicpm5", 6.0, wrong=9)
        self.add("u2-lfm3", "lfm3", 3.0, wrong=20)
        text = self.judge()
        self.assertIn("## U2, another kind of model: MiniCPM5 goes on; LFM3-1.7B ends\n", text)
        self.assertRegex(text, r"- MiniCPM5: 1\.30x as many right answers per minute, 1 fewer right, .* \*\*goes on\*\*")
        self.assertRegex(text, r"- LFM3-1\.7B: 1\.87x as many right answers per minute, 12 fewer right, .* \*\*ends\*\*")

    def test_u3(self):
        for part, setup, size, wait in (("u3-9b", "9b-dflux", "4k", 47.0), ("u3-9b", "9b-dflux", "1k", 24.0),
                                        ("u3-openvino", "9b-openvino", "4k", 54.0), ("u3-openvino-helper", "9b-openvino-dflash", "4k", 40.0)):
            self.add(part, setup, wait, kind="long", size=size, tokens=256)
        text = self.judge()
        self.assertIn("## U3, long inputs: a search that picks 1,000 tokens first goes on; OpenVINO with a helper ends\n", text)
        for change in ("49% shorter", "15% shorter", "15% longer"):
            self.assertIn(change, text)

    def test_u4(self):
        for speeds, verdict in (((31.0, 29.0, 33.0), "goes on"), ((28.0, 29.0, 33.0), "ends")):
            self.attempts, self.lines = [], []
            self.add("u4", "9b", 20.0, wrong=8)
            self.attempts[0]["batches"] = [*({"kind": "tuning", "answers": 8, "tokens": 2048, "seconds": 66.0, "tps": x} for x in speeds),
                                           {"kind": "question", "answers": 48, "tokens": 4800, "seconds": 160.0, "tps": 30.0}]
            text = self.judge()
            self.assertIn(f"## U4, eight chats at once: {verdict}\n", text)
            self.assertIn("40 right in 160 s, **15.0 right per minute**", text)

    def test_other_programs(self):
        self.add("u2-9b", "9b-dflux", 8.0)  # one answer a minute, from 10:00 on
        shares = {"10:00:05": 1.0, "10:00:10": 2.0, "10:00:30": 90.0, "10:01:05": 9.0, "10:01:10": 8.0}  # at 10:00:30, no answer is written
        (self.folder / "others-1.csv").write_text(
            "time_utc,cpu_other_pct\n" + "".join(f"2020-01-01T{t}+00:00,{x}\n" for t, x in shares.items()), encoding="utf-8")
        with mock.patch.object(assistant, "OUT", self.folder):
            self.assertIn("| 1 of 2 |", self.judge())

    def test_answers_are_graded_again(self):
        self.add("u2-9b", "9b-dflux", 8.0)
        self.lines[0]["right"] = False
        self.assertIn("1 answers are graded differently now", self.judge())

    def test_nothing_measured(self):
        text = self.judge()
        self.assertEqual(text.count("not measured"), 4)
        self.assertNotIn("DFlux is by", text)

    def test_wording_for_the_public(self):
        self.u1(nine=5)
        self.assertNotRegex(self.judge(), r"(?i)\bthe user\b|\bagents?\b|\borchestrator\b|\bcoordinator\b")

    def test_nothing_was_replaced_in_the_text(self):
        """The Sanitizer replaces the name of the Windows account. If that is also a word of the report, a sentence would be broken."""
        self.u1(nine=5)
        self.assertNotRegex(self.judge(), "<(user|host|home|project)>")


class Settings(unittest.TestCase):
    def setUp(self):
        self.cfg = assistant.config()

    def test_every_setup(self):
        for name in assistant.SETUPS:
            run = assistant.settings(self.cfg, assistant.Part("test", name, 1), name)
            with self.subTest(name):
                self.assertIn(run["model"], self.cfg["models"])
                self.assertEqual(run["temperature"], 0)
                self.assertFalse(run["caching"])
                self.assertTrue(bench.ARGS[run["engine"]](self.cfg, run))

    def test_flags(self):
        run = assistant.settings(self.cfg, PARTS["thinking-9b"], "9b-dflux")
        args = bench.server_args(self.cfg, run)
        self.assertEqual(args[args.index("--reasoning-budget") + 1], "512")
        self.assertEqual(args[args.index("--spec-draft-n-max") + 1], "7")
        args = bench.server_args(self.cfg, assistant.settings(self.cfg, PARTS["u4"], "9b"))
        self.assertEqual((args[args.index("-np") + 1], args[args.index("-c") + 1]), ("8", "32768"))
        self.assertIn("LFM3", " ".join(bench.server_args(self.cfg, assistant.settings(self.cfg, PARTS["u2-lfm3"], "lfm3"))))
        run = assistant.settings(self.cfg, PARTS["u2-minicpm5-20"], "minicpm5-20")
        args = bench.server_args(self.cfg, run)
        self.assertEqual((args.count("-ub"), args[args.index("-ub") + 1], run["env"]["GGML_VK_DISABLE_FUSION"]), (1, "20", "1"))

    def test_parts(self):
        tests = assistant.TESTS
        self.assertEqual(assistant.TUNING, self.cfg["prompt_sets"]["standard"])
        self.assertEqual(set(tests["trial"]), set(PARTS))
        self.assertEqual({*tests["all"], *tests["u2-thinking"], *tests["u2-again"]}, set(PARTS))
        self.assertFalse([name for name in tests["all"] if PARTS[name].thinking])
        self.assertEqual([sum(PARTS[name].minutes for name in tests[test]) for test in ("all", "u2-thinking")], [168, 115])  # as in the plan
        self.assertEqual([PARTS[name].briefs for name in assistant.BOTH_WAYS], [(False, True)] * 3)


if __name__ == "__main__":
    unittest.main()
