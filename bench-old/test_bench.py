"""Checks of the parts that decide whether a number is right. No engine needed.

    python bench\\test_bench.py
"""
import csv
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import bench
import winsys

LOG = """\
slot print_timing: id  0 | task 41 | prompt eval time =      33.44 ms /    15 tokens (    2.23 ms per token,   448.59 tokens per second)
slot print_timing: id  0 | task 41 |        eval time =     503.89 ms /    40 tokens (   12.92 ms per token,    77.40 tokens per second)
"""


class Timings(unittest.TestCase):
    def test_printed_lines(self):
        self.assertEqual(bench.printed_timings(LOG), {"prompt": 448.59, "gen": 77.40})
        self.assertEqual(bench.printed_timings("nothing"), {})

    def test_metrics_match_what_the_engine_printed(self):
        # Shape of llama-server b13683's final event, together with the log lines above.
        m = bench.llama_metrics({"stop_type": "limit", "timings": {
            "cache_n": 0, "prompt_n": 15, "prompt_ms": 33.438, "prompt_per_second": 448.59,
            "predicted_n": 40, "predicted_ms": 503.889, "predicted_per_second": 39 / 0.503889}})
        self.assertAlmostEqual(m["gen_tps"], 77.40, places=2)
        self.assertIsNone(m["draft_tokens"])

    def test_draft_acceptance_is_pooled(self):
        rep = {"phase": "measured", "prompt_tokens": 9, "gen_tokens": 9, "prompt_tps": 1, "gen_tps": 1, "ttft_ms": 1}
        r = bench.summarize([{**rep, "draft_tokens": 10, "draft_accepted": 5},
                             {**rep, "draft_tokens": 30, "draft_accepted": 25},
                             {**rep, "phase": "warmup", "draft_tokens": 99, "draft_accepted": 0}])
        self.assertEqual((r["draft_tokens"], r["draft_accepted"], r["draft_acceptance"]), (40, 30, 0.75))


class RepChecks(unittest.TestCase):
    good = {"prompt_tokens_cached": 0, "prompt_tokens": 100, "gen_tokens": 100, "gen_tps": 10.0,
            "prompt_tps": 50.0, "printed_gen_tps": 10.0, "gen_tps_client": 10.0, "draft_tokens": None}
    run_ = {"engine": "llama-server", "context": 4096, "draft_model": None, "args": []}

    def test_good(self):
        self.assertEqual(bench.check_rep(self.good, self.run_), [])

    def test_rejected(self):
        for bad in ({"prompt_tokens_cached": 1}, {"gen_tps": None}, {"printed_gen_tps": 10.5},
                    {"prompt_tokens": 4000}):
            with self.assertRaises(bench.RunError, msg=str(bad)):
                bench.check_rep({**self.good, **bad}, self.run_)

    def test_stats(self):
        self.assertEqual(bench.stats([1, 2, 3, 4, 10]),
                         {"n": 5, "median": 3, "min": 1, "max": 10, "stdev": 3.536})


class Privacy(unittest.TestCase):
    def test_sanitizer(self):
        s = bench.Sanitizer(r"C:\work\proj", {"USERPROFILE": r"C:\Users\Jane Doe", "USERNAME": "jdoe",
                                              "COMPUTERNAME": "JANE-PC"})
        for text in (r"C:\work\proj\m.gguf", "C:/work/proj/m.gguf", r"c:\\work\\proj\\m.gguf"):
            self.assertTrue(s(text).startswith("<project>"), text)
        out = s({"a": [r"C:\\Users\\Jane Doe\\x", "host jane-pc user JDOE", "ssh-ed25519 AAAAC3Nz/+x="]})
        for secret in ("Jane", "jane", "JDOE", "AAAAC3"):
            self.assertNotIn(secret, str(out))
        self.assertEqual(s("jdoes adjdoe"), "jdoes adjdoe")


class Saving(unittest.TestCase):
    def test_summary_appends_and_rejects_other_columns(self):
        with tempfile.TemporaryDirectory(dir=bench.BENCH) as d:
            p = Path(d) / "summary.csv"
            for i in ("a", "b"):
                bench.append_summary(p, [{"run_id": i}])
            with open(p, newline="", encoding="utf-8") as f:
                self.assertEqual([r["run_id"] for r in csv.DictReader(f)], ["a", "b"])
            p.write_text("other\n1\n", encoding="utf-8")
            with self.assertRaises(OSError):
                bench.append_summary(p, [{"run_id": "c"}])
            self.assertEqual(p.read_text(encoding="utf-8"), "other\n1\n")


class Processes(unittest.TestCase):
    def test_stop_also_ends_grandchildren(self):
        code = "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);time.sleep(60)"
        p = winsys.Proc([sys.executable, "-c", code], subprocess.DEVNULL, subprocess.DEVNULL, None, None)
        end = time.time() + 10
        while len(p.pids()) < 2 and time.time() < end:
            time.sleep(0.1)
        self.assertGreaterEqual(len(p.pids()), 2)
        self.assertEqual(p.stop(), [])
        self.assertIsNotNone(p.popen.poll())


if __name__ == "__main__":
    unittest.main()
