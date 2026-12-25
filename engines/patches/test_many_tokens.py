r"""Tests of the evaluation in many_tokens.py (E104, E107 and E109), with made-up passes. They need no build, no model and no GPU, and they
change nothing.

    python -B engines\patches\test_many_tokens.py      a few seconds
"""
import itertools
import json
import math
import random
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
import many_tokens as mt  # noqa: E402

CONFIRMED = "".join(f"ggml_vulkan: {k}={v}\n" for k, v in mt.TWO_ROWS.items())


class Meters:
    """In place of the meters: the chip draws 22 W with 8 tokens and 26 W with 16, and a pass moves 5.4 or 5.5 GB."""
    problem = None

    def __init__(self, blocks):
        self.begins, self.blocks, at = {}, [], 100.0
        for k, (tokens, ms) in enumerate(blocks, 1):
            self.begins[k] = at
            self.blocks.append((at, tokens, ms))
            at += sum(ms) / 1000 + 1

    def now(self, t):
        return next(x for x in reversed(self.blocks) if x[0] <= max(t, 100.0))

    def gbs(self, start, end):
        begin, tokens, ms = self.now(start)
        inside = [x for x, at in zip(ms, itertools.accumulate(ms, initial=1000 * begin)) if 1000 * start <= at <= 1000 * end]
        return [(5500 if tokens == 16 else 5400) * len(inside) / sum(inside)] * 20

    def watts(self, start, end):
        return [(26.0, 17.0, 3.0) if self.now(start)[1] == 16 else (22.0, 13.0, 3.0)] * 5


def made_up(late, early, passes=None):
    """The passes of all blocks. In a block of 16 tokens, each token above 8 costs `early` ms at once, and `late` ms in the end."""
    luck, blocks, heat = random.Random(1), [], 0.0
    for tokens in mt.WARM_UP + mt.BLOCKS:
        ms, t, begin, goal = [], 0.0, heat, late - early if tokens == 16 else 0.0
        for _ in range(passes or mt.BLOCK):
            heat = goal + (begin - goal) * math.exp(-t / 60)  # what the heat adds. It stays for a while after the change, for 8 tokens as well
            ms.append(240 + 8 * heat + (8 * early if tokens == 16 else 0) + luck.gauss(0, 4))
            t += ms[-1] / 1000
        blocks.append((tokens, ms))
    return blocks


def summary(blocks, problem=None, log=CONFIRMED):
    """What many_tokens.py would write about these blocks, by headings."""
    parts = {}
    out = "\n".join(json.dumps({"n_prompt": n, "samples_ns": [round(1e6 * x) for x in ms]}) for n, ms in blocks)
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
        s = types.SimpleNamespace(folder=Path(folder), save=lambda title, lines: parts.update({title: "\n".join(lines)}),
                                  during=lambda key, a, b: {"gpu_mhz": 1950, "tzs1_c": 60}[key])
        mt.report_blocks(s, Meters(blocks), problem, out, log)
        json.loads((Path(folder) / "hot.json").read_text(encoding="utf-8"))
    return parts


def verdict(parts):
    return parts["E109: what a token above 8 costs on the hot laptop"]


def cool(each=4.0, saves=6.0, slower=1.0, rounds=mt.ROUNDS):
    """All rounds on the cool laptop, as time_tokens() collects them. Each token above 8 costs `each` ms, 4 rows save `saves` ms with 16 tokens,
    and `slower` is the factor for the second round of the confirmed shape."""
    luck, found = random.Random(2), {}
    for name, (_, sizes) in mt.PROGRAMS.items():
        found[name] = {}
        for i in range(rounds):
            factor = slower if (name, i) == (mt.CONFIRMED, 1) else 1.0
            usual = {n: 160 + 2 * min(n, 7) + each * max(0, n - 8) - (saves * max(0, n - 8) / 8 if name == mt.OTHER else 0) for n in sizes}
            found[name][i] = {"step": f"round-{i + 1}-{name}", "tzs1": 44, "problem": None,
                              "ms": {n: [factor * ms + luck.gauss(0, 0.3) for _ in range(mt.PASSES)] for n, ms in usual.items()},
                              "watts": {n: [(20.0 + 0.4 * n, 12.0 + 0.3 * n, 3.0)] * 2 for n in sizes}}
    return found


def cool_report(found, failed=None):
    parts = {}
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
        s = types.SimpleNamespace(folder=Path(folder), save=lambda title, lines: parts.update({title: "\n".join(lines)}))
        mt.report(s, found, failed, 173.5, {})
        if parts:
            json.loads((Path(folder) / "tokens.json").read_text(encoding="utf-8"))
    return parts


class Cool(unittest.TestCase):
    sizes, shapes = "E104: passes of 8 to 16 tokens with the confirmed shape", "E107: 4 rows per group instead of 2"

    def test_what_a_token_costs(self):
        for each, less in ((4.0, "less"), (6.0, "not less")):
            text = cool_report(cool(each))[self.sizes]
            self.assertAlmostEqual(float(text.split("**Each token above 8 costs ")[1].split(" ")[0]), each, delta=0.1)
            self.assertIn(f"**12 tokens take {less} than {mt.BELOW_MS} ms.**", text)

    def test_four_rows(self):
        for saves, word in ((6.0, "- **Passed.**"), (2.0, "- **Not passed.**")):
            self.assertIn(word, cool_report(cool(saves=saves))[self.shapes])
        found = cool()
        found[mt.OTHER] = {}
        self.assertIn("No verdict", cool_report(found, "made-up failure")[self.shapes])

    def test_a_slow_program_is_named(self):
        name = "Single programs, median of 20 passes in ms"
        self.assertIn("No program was more than 2% slower", cool_report(cool())[name])
        self.assertIn(f"**round-2-{mt.CONFIRMED} was", cool_report(cool(slower=1.05))[name])

    def test_a_stopped_run_has_a_report(self):
        for rounds in (1, 2):
            text = "\n".join(cool_report(cool(rounds=rounds)).values())
            self.assertIn(f"Only {rounds} of {mt.ROUNDS} rounds", text)
            self.assertNotIn("nan", text)
        self.assertEqual(cool_report({name: {} for name in mt.PROGRAMS}), {})


class Hot(unittest.TestCase):
    def test_the_plan(self):
        self.assertEqual(mt.BLOCKS[::2], (8,) * (len(mt.BLOCKS) // 2 + 1))  # every block of 16 tokens lies between two of 8
        self.assertEqual(mt.BLOCKS[1::2], (16,) * (len(mt.BLOCKS) // 2))
        self.assertLess(len(mt.WARM_UP + mt.BLOCKS) * mt.BLOCK * 0.275 / 60 + 10, mt.HOT_MINUTES)  # with time for loading and the memory check
        self.assertLess(mt.START_S[1] + mt.END_S, mt.BLOCK * 0.2)

    def test_verdicts(self):
        for late, early, word, more in ((1.0, 0.1, "Passed", "by both models also in the end"), (1.7, 0.3, "Open", "only by model A"),
                                        (2.05, 1.8, "Open", "by neither model"), (2.6, 0.3, "Not passed", "it costs more")):
            with self.subTest(late=late):
                text = verdict(summary(made_up(late, early)))
                self.assertIn(f"- **{word}.**", text)
                self.assertIn(more, text)
                self.assertEqual("**Start and end differ:**" in text, late - early > mt.DIFFER_MS)
                found = float(text.split("each token above 8 costs ")[1].split(" ms")[0])
                self.assertAlmostEqual(found, late, delta=0.1)
                at_once = float(text.split("The bytes of a token take ")[1].split(" ")[0])
                self.assertAlmostEqual(at_once, 100 / 8 / 22.4, delta=0.1)  # 100 MB more in a pass of 16 tokens, at 22.4 GB/s
                for model, share in mt.SHOWS.items():
                    self.assertAlmostEqual(float(text.split(f" ms by model {model}")[0].split()[-1]), at_once + (found - at_once) / share, delta=0.03)

    def test_no_verdict(self):
        blocks, trial = made_up(1.0, 0.3), made_up(1.0, 0.3, mt.TRIAL)
        for why, text in (("only 2 of 3 blocks", verdict(summary(blocks[:3]))), ("the log does not confirm", verdict(summary(blocks, log=""))),
                          ("this was only a trial", verdict(summary(trial, "this was only a trial")))):
            with self.subTest(why=why):
                self.assertIn(f"**No verdict,** because {why}", text)
                self.assertNotIn("Passed", text)

    def test_the_tables_have_no_gaps(self):
        for passes in (None, mt.TRIAL):
            parts = summary(made_up(1.7, 0.3, passes))
            self.assertEqual(len(parts), 4)
            self.assertNotIn("nan", parts[f"E109: the last {mt.END_S} s of each block"])
        self.assertNotIn("nan", "\n".join(summary(made_up(1.7, 0.3)).values()))


if __name__ == "__main__":
    unittest.main()
