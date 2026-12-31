"""Checks of the harness itself. They need no llama.cpp, no model and no network: fake_engine.py stands in for the engine.

    python bench\\test_bench.py                  everything, in several processes side by side
    python bench\\test_bench.py Guard Comparing  only these groups, one test after another

Do not run them while a benchmark is running.
"""
import calendar
import contextlib
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import re
import secrets
import shutil
import socket
import statistics
import subprocess
import sys
import threading
import time
import tomllib
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import bench
import clock_probe
import compare
import engine_checks
import exam
import gpu_sensors
import quality
import simulate_rules
import watched_run
import winsys

FAKE = bench.BENCH / "fake_engine.py"
PYTHON = getattr(sys, "_base_executable", None) or sys.executable
REAL_RAW = bench.RESULTS / "raw"
CONFIG = bench.load_config()
STANDARD, FIVE = CONFIG["prompt_sets"]["standard"], CONFIG["prompt_sets"]["five"]
QUESTIONS = exam.QUESTIONS[exam.FIRST]
OPEN = {"lid": "open", "user": "present", "changes": []}
LOG = """\
0.53.773.334 I slot print_timing: id  0 | task 41 | prompt eval time =      33.44 ms /    15 tokens (    2.23 ms per token,   448.59 tokens per second)
0.53.773.342 I slot print_timing: id  0 | task 41 |        eval time =     503.89 ms /    40 tokens (   12.92 ms per token,    77.40 tokens per second)
"""


class Folder(unittest.TestCase):
    """A test with its own temporary folder, inside this one."""

    def setUp(self):
        self.dir = bench.BENCH / ".work" / f"test-{secrets.token_hex(4)}"
        self.dir.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)


# ---------------------------------------------------------------- reading the engine's figures

class Timings(unittest.TestCase):
    def test_printed_lines(self):
        self.assertEqual(bench.printed_timings(LOG), {"prompt": 448.59, "gen": 77.40})
        self.assertEqual(bench.printed_timings("nothing"), {})

    def test_printed_lines_of_several_chats_stay_apart(self):
        a, b = LOG.splitlines()
        other = [x.replace("id  0", "id  1").replace("task 41", "task 7").replace("77.40", "50.00") for x in (a, b)]
        found = bench.printed_by_slot("\n".join([a, other[0], b, other[1]]))
        self.assertEqual(found, {0: [{"prompt": 448.59, "gen": 77.40}], 1: [{"prompt": 448.59, "gen": 50.00}]})

    def test_metrics_match_what_the_engine_printed(self):
        # Shape of llama-server b13683's final event, together with the log lines above.
        timings = {"cache_n": 0, "prompt_n": 15, "prompt_ms": 33.438, "prompt_per_second": 448.59,
                   "predicted_n": 40, "predicted_ms": 503.889, "predicted_per_second": 39 / 0.503889}
        m = bench.llama_metrics({"stop_type": "limit", "timings": timings})
        self.assertAlmostEqual(m["gen_tps"], 77.40, places=2)
        self.assertIsNone(m["draft_tokens"])
        self.assertEqual(bench.llama_metrics({"choices": [{"finish_reason": "length"}], "timings": timings})["stop_reason"], "limit")

    def test_streamed_events(self):
        self.assertEqual(bench.read_event({"content": "a", "stop": False}), ("a", "", False))
        self.assertEqual(bench.read_event({"choices": [{"delta": {"reasoning_content": "hm"}}]}), ("", "hm", False))
        self.assertEqual(bench.read_event({"choices": [], "timings": {}}), ("", "", True))

    def test_events_of_openvinos_own_server(self):
        piece = {"choices": [{"index": 0, "logprobs": None, "delta": {"content": " a"}, "finish_reason": None}], "usage": None}
        last = {"choices": [], "usage": {"prompt_tokens": 87, "completion_tokens": 64, "total_tokens": 151, "prompt_tokens_details": {"cached_tokens": 0}}}
        self.assertEqual((bench.read_event(piece), bench.read_event(last)), ((" a", "", False), ("", "", True)))
        m = bench.ovms_metrics(last)
        self.assertEqual((m["prompt_tokens"], m["gen_tokens"], m["prompt_tokens_cached"], m["gen_tps"], m["prompt_tps"]), (87, 64, 0, None, None))
        keys = ("prompt_n", "cache_n", "prompt_ms", "prompt_per_second", "predicted_n", "predicted_ms", "predicted_per_second")
        self.assertEqual(m.keys(), bench.llama_metrics({"timings": dict.fromkeys(keys, 1)}).keys())

    def test_accepted_guesses_in_the_log_of_openvinos_own_server(self):
        log = "Main model iterations: 30\nAVG acceptance rate, %: 56.6667\nGenerated tokens by draft model: 59\r\nAccepted token rate, %: 55.9322\n"
        engine = object.__new__(bench.OpenVinoServer)
        engine.run, engine.log_text = CONFIG["runs"]["ovms-gpu-mtp-n2"], lambda offset: log
        engine.add_printed([(m := {"draft_tokens": None}, {})], 0)
        self.assertEqual(m, {"draft_tokens": 59, "draft_accepted": 33})
        engine.run = CONFIG["runs"]["ovms-gpu"]
        engine.add_printed([(m := {"draft_tokens": None}, {})], 0)
        self.assertEqual(m, {"draft_tokens": None})

    def test_tokens_per_round(self):
        # From the first check of OpenVINO's own server: 64 tokens with 33 accepted guesses took 30 rounds.
        short = {"gen_tokens": 64, "draft_tokens": 59, "draft_accepted": 33}
        self.assertEqual(compare.per_round([short]), 2.1)
        self.assertEqual(compare.per_round([short, {"gen_tokens": 31, "draft_tokens": 0, "draft_accepted": 0}]), round(93 / 60, 3), "rounds without guesses count")
        for none in ([], [{"gen_tokens": 64, "draft_tokens": None}], [{"gen_tokens": 2, "draft_tokens": 1, "draft_accepted": 1}]):
            self.assertIsNone(compare.per_round(none))

    def test_speed_within_an_answer(self):
        times = [0.0]
        for i in range(99):  # 100 tokens: 10 per second at first, 5 per second in the second half
            times.append(times[-1] + (0.1 if i < 50 else 0.2))
        first, last = bench.quarters(times, 100)
        self.assertAlmostEqual(first, 10)
        self.assertAlmostEqual(last, 5)
        self.assertEqual(bench.quarters(times, 110), (None, None), "some pieces held several tokens")
        self.assertEqual(bench.quarters(times[:20], 20), (None, None), "too short")
        self.assertEqual(bench.quarters([], 0), (None, None))

    @staticmethod
    def drafted(rounds):
        """Arrival times and token counts of an answer: one token from the prompt, then (seconds, tokens) per round.
        The spacing is what llama-server b13683 showed with the tiny model: 0.9 ms between tokens of the same round."""
        now, arrived, counts = 0.0, [0.0], [1]
        for seconds, tokens in rounds:
            now += seconds
            for i in range(tokens):
                arrived.append(now + 0.0009 * i)
                counts.append(counts[-1] + 1)
        return arrived, counts, counts[-1]

    def test_speed_within_a_drafted_answer(self):
        steady = self.drafted([(0.5, 5)] * 20)
        first, last, why = bench.quarters_of_rounds(*steady)
        self.assertEqual((round(first, 6), round(last, 6), why), (10, 10, None))
        short = self.drafted([(0.5, 5)] * 13)  # a quarter is 16 tokens: three rounds and one token of the fourth
        self.assertEqual([round(x, 6) for x in bench.quarters_of_rounds(*short)[:2]], [10, 10])
        self.assertAlmostEqual(bench.quarters(short[0], short[2])[0], 8, places=2, msg="why the usual way will not do")
        first, last, _ = bench.quarters_of_rounds(*self.drafted([(0.5, 5)] * 10 + [(1.0, 5)] * 10))
        self.assertEqual((round(first, 6), round(last, 6)), (10, 5), "slower rounds")
        first, last, _ = bench.quarters_of_rounds(*self.drafted([(0.5, 5)] * 10 + [(0.5, 2)] * 25))
        self.assertEqual((round(first, 6), round(last, 6)), (10, 4), "fewer accepted guesses")
        first, last, _ = bench.quarters_of_rounds(*self.drafted([(0.5, 7), (0.5, 1), (0.5, 3), (0.5, 5)] * 8))
        self.assertEqual((round(first, 6), round(last, 6)), (8, 8), "uneven rounds")

    def test_drafted_answer_cut_short_in_its_last_round(self):
        first, last, _ = bench.quarters_of_rounds(*self.drafted([(0.5, 5)] * 20 + [(0.5, 1)]))
        self.assertEqual((round(first, 6), round(last, 6)), (10, 10))

    def test_rounds_of_one_token_give_the_usual_speeds(self):
        arrived, counts, n = self.drafted([(0.1, 1)] * 99)
        self.assertEqual([round(x, 6) for x in bench.quarters_of_rounds(arrived, counts, n)[:2]], [round(x, 6) for x in bench.quarters(arrived, n)])

    def test_tokens_without_text_are_counted(self):
        arrived, counts, n = self.drafted([(0.5, 5)] * 20)
        keep = [i for i in range(n) if i % 5 != 2]  # one token per round shows no text, so it sends no piece
        first, last, _ = bench.quarters_of_rounds([arrived[i] for i in keep], [counts[i] for i in keep], n)
        self.assertEqual((round(first, 6), round(last, 6)), (10, 10))

    def test_no_fair_speed_within_a_drafted_answer(self):
        self.assertRegex(bench.quarters_of_rounds(*self.drafted([(0.5, 20)] * 8))[2], "under 4 drafting rounds")
        self.assertRegex(bench.quarters_of_rounds(*self.drafted([(0.5, 5)] * 4))[2], "under 32 tokens")
        arrived, _, n = self.drafted([(0.5, 5)] * 20)
        self.assertIsNone(bench.quarters_of_rounds(arrived, [None] * n, n)[2], "one piece per token is as good as a count")
        self.assertRegex(bench.quarters_of_rounds(arrived, [None] * n, n + 20)[2], "did not say")
        self.assertRegex(bench.quarters_of_rounds([], [], 0)[2], "under 32")

    def test_a_silence_within_an_answer_is_found(self):
        def of(rounds, drafted=True):
            return [x if x is None else round(x, 2) for x in bench.silences(self.drafted(rounds)[0], drafted)]
        self.assertEqual(of([(0.5, 5)] * 20), [0.5, 0.5])
        for pause in (9.0, 300.0):  # however long it is, it must not hide the normal rounds
            self.assertEqual(of([(0.5, 5)] * 10 + [(pause, 5)] + [(0.5, 5)] * 9), [pause, 0.5])
        self.assertEqual(of([(0.2, 1)] * 20 + [(60.0, 1)] + [(0.2, 1)] * 20, drafted=False), [60.0, 0.2])
        self.assertEqual(of([(0.002, 1)] * 20 + [(7.0, 1)] + [(0.002, 1)] * 20, drafted=False), [7.0, 0.01], "a very fast engine")
        self.assertEqual(of([(1.2, 40)] * 3), [None, None], "three long rounds are no pause")
        self.assertEqual(bench.silences([], False) + bench.silences([0.0, 1.0], False), (None,) * 4)

    def test_token_ids_are_complete_or_missing(self):
        self.assertEqual(bench.token_ids({1: 7, 2: 8, 3: 0}, 3, "eos"), "7 8 0")
        self.assertEqual(bench.token_ids({1: 7, 2: 8}, 3, "eos"), "7 8", "the engine did not send the token that ends the answer")
        self.assertIsNone(bench.token_ids({1: 7, 2: 8}, 3, "limit"))
        self.assertIsNone(bench.token_ids({1: 7, 3: 8}, 3, "eos"), "a character of two tokens")
        self.assertIsNone(bench.token_ids({None: 7}, 1, "eos"))

    def test_thinking_and_answer_are_counted_apart(self):
        pieces = [" a", " b", "</think>", "\n\n", "x", "y"]  # the token that ends the answer sends no piece
        for counts, tokens, found in ((range(1, 7), 7, (3, 4)), ([1, 3, 4, 5, 6, 8], 8, (4, 4)), ([None] * 6, 7, (3, 4))):
            self.assertEqual(bench.split_thinking(pieces, counts, tokens), found, "the mark itself counts as thinking")
        self.assertEqual(bench.split_thinking(["a </th", "ink> b"], [2, 4], 4), (4, 0), "the mark in two pieces")
        self.assertEqual(bench.split_thinking([" a", " b"], [1, 2], 2), (2, 0), "still thinking at the end")
        self.assertEqual(bench.split_thinking([], [], 1), (1, 0))

    def test_every_prompt_counts_once_in_the_totals(self):
        results = {p: {"answers": n, "draft_tokens": 10, "draft_accepted": 5, "gen_tps": bench.stats([v] * n)}
                   for p, n, v in (("code", 1, 10), ("code-2", 9, 20), ("creative", 1, 2), ("creative-2", 1, 4))}
        t = bench.totals(results, ("gen_tps",))
        self.assertEqual({k: (v["prompts"], v["answers"], v["gen_tps"]["median"]) for k, v in t.items()}, {
            "type code": (2, 10, 15), "type creative": (2, 2, 3), "own prompts": (2, 2, 6), "public prompts": (2, 10, 12), "all prompts": (4, 12, 7)})
        self.assertEqual(t["all prompts"]["draft_acceptance"], 0.5)
        self.assertEqual(bench.totals({"long/1k": results["code"], "long/4k": results["code"]}, ("gen_tps",)), {}, "no types, no totals")

    def test_draft_acceptance_is_pooled(self):
        rep = {"phase": "measured", "prompt_tokens": 9, "gen_tokens": 9, "prompt_tps": 1, "gen_tps": 1, "ttft_ms": 1}
        r = bench.summarize([{**rep, "draft_tokens": 10, "draft_accepted": 5}, {**rep, "draft_tokens": 30, "draft_accepted": 25},
                             {**rep, "phase": "warmup", "draft_tokens": 99, "draft_accepted": 0}])
        self.assertEqual((r["draft_tokens"], r["draft_accepted"], r["draft_acceptance"]), (40, 30, 0.75))

    def test_stats(self):
        self.assertEqual(bench.stats([1, 2, 3, 4, 10]), {"n": 5, "median": 3, "min": 1, "max": 10, "stdev": 3.536})


class RepChecks(unittest.TestCase):
    good = {"prompt_tokens_cached": 0, "prompt_tokens": 100, "gen_tokens": 100, "gen_tps": 10.0,
            "prompt_tps": 50.0, "printed_gen_tps": 10.0, "gen_tps_client": 10.0, "draft_tokens": None}
    run_ = {**bench.FIELDS, "engine": "llama-server", "context": 4096}

    def test_good(self):
        self.assertEqual(bench.check_rep(self.good, self.run_), [])
        self.assertEqual(bench.check_rep({**self.good, "longest_wait_s": 9.0, "usual_wait_s": 0.2}, self.run_, counted=False), [], "compiling")
        self.assertEqual(bench.check_rep({**self.good, "prompt_tokens_cached": 50}, {**self.run_, "mode": "chat", "caching": True}), [])

    def test_rejected(self):
        for bad in ({"prompt_tokens_cached": 1}, {"gen_tps": None}, {"printed_gen_tps": 10.5}, {"prompt_tokens": 4000},
                    {"thinking_text": "hm"}):
            with self.assertRaises(bench.RunError, msg=str(bad)):
                bench.check_rep({**self.good, **bad}, self.run_)

    def test_a_draft_model_has_to_make_guesses(self):
        """Otherwise a run would show the speed of the plain model and call it that of the helper. A very short answer may hold none."""
        drafted = {**self.run_, "draft_model": "d", "args": ["--spec-type", "draft-dflash"]}
        for speed in (True, False):
            for counted in (True, False):
                with self.assertRaisesRegex(bench.RunError, "the draft model made no guesses in an answer of 100 tokens"):
                    bench.check_rep(self.good, drafted, speed, counted)
                self.assertEqual(bench.check_rep({**self.good, "draft_tokens": 7}, drafted, speed, counted), [])
            self.assertEqual(bench.check_rep({**self.good, "gen_tokens": 1}, drafted, speed=False), [], "a warm-up of one token")

    def test_an_engine_without_times_of_its_own(self):
        rep = {**self.good, "prompt_tps": None, "printed_gen_tps": None}
        self.assertEqual(bench.check_rep(rep, {**self.run_, "engine": "ovms"}), [])
        with self.assertRaisesRegex(bench.RunError, "no usable timing"):
            bench.check_rep(rep, self.run_)
        with self.assertRaisesRegex(bench.RunError, "no usable timing"):
            bench.check_rep({**rep, "gen_tps": None}, {**self.run_, "engine": "ovms"})

    def test_warned(self):
        for odd, run in (({"gen_tps_client": 12.0}, {}), ({"printed_gen_tps": None}, {}), ({"gen_tokens": 5}, {}),
                         ({}, {"args": ["--spec-type", "ngram-mod"]}), ({"longest_wait_s": 9.0, "usual_wait_s": 0.5}, {}),
                         ({"stop_reason": "limit"}, {"thinking": True}), ({"stop_reason": "eos", "answer_tokens": 0}, {"thinking": True})):
            self.assertEqual(len(bench.check_rep({**self.good, **odd}, {**self.run_, **run})), 1, (odd, run))
        for normal in ({"longest_wait_s": 0.9, "usual_wait_s": 0.1}, {"longest_wait_s": 4.0, "usual_wait_s": 1.0}, {"longest_wait_s": None}):
            self.assertEqual(bench.check_rep({**self.good, **normal}, self.run_), [], normal)
        for normal, counted in (({"stop_reason": "eos", "answer_tokens": 5}, True), ({"stop_reason": "limit"}, False)):
            self.assertEqual(bench.check_rep({**self.good, **normal}, {**self.run_, "thinking": True}, counted=counted), [], "a warm-up is always cut off")


# ---------------------------------------------------------------- configuration and prompts

class Configuration(Folder):
    BASE = '[defaults]\nrep_delay_s = 5\n[engines.llama_cpp]\nport = 1\n[prompt_sets]\ns = ["code"]\n[models.m]\npath = "m"\n' \
           '[models.d]\npath = "d"\n[runs.a]\nengine = "llama-server"\nmodel = "m"\nprompt_set = "s"\n'

    def load(self, extra, base=BASE):
        path = self.dir / "config.toml"
        path.write_text(base + extra, encoding="utf-8")
        return bench.load_config(path)["runs"]

    def test_server_default_is_still_the_same_command(self):
        self.assertEqual(" ".join(bench.server_args(CONFIG, CONFIG["runs"]["server-default"])),
                         "-m models/gguf/Qwen3.5-9B-Q4_K_M.gguf -c 4096 -np 1 --host 127.0.0.1 --port 18080 --seed 42 "
                         "--no-cache-prompt --cache-ram 0 --offline --no-ui -lv 4")

    def test_every_phase_1_row_is_there(self):
        rows = {r["row"] for r in CONFIG["runs"].values()}
        self.assertLessEqual({0, 1, 2, 3, 5, 6, 7, 8, 9, 13, 16, 17, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29}, rows)

    def test_one_change_per_run(self):
        # What may differ from the base run. More than one key only where the change is impossible with one.
        draft, mode = {"args", "draft_model"}, {"mode", "prompt_set"}
        allowed = {
            1: [{"args"}], 2: [{"args"}, {"args", "n_prompt"}],
            3: [{"args"}, {"args", "n_prompt", "n_gen", "n_depth"}, {"n_prompt", "n_gen", "repetitions"}], 4: [set()],
            5: [{"args"}, draft, {"args", "prompt_set"}, {"env"}], 6: [{"args"}, draft], 7: [{"args"}, {"prompt_set", "fresh_server", "request_limit_s"}], 8: [{"args"}],
            9: [{"parallel"}, mode], 11: [set(), {"build", "env"}, {"args"}, {"env"}, {"env", "prompt_set"}, {"n_prompt", "n_gen", "repetitions"}],  # set(): a second name
            15: [{"engine", "build", "model", "track", "args"}, {"args"}, {"draft_model", "guesses"}], 13: [{"args"}, {"env"}, {"model", "track"}],
            16: [{"caching"}, {"disk_cache"}, mode | {"max_tokens"}, draft], 17: [{"args"}, {"n_prompt", "n_depth"}],
            19: [{"model", "track"}, {"n_prompt", "n_gen", "repetitions"}], 20: [{"args"}, draft, {"draft_model"}], 21: [{"args"}, draft], 22: [{"args"}],
            23: [{"args"}, mode | {"max_tokens"}], 24: [{"args"}, {"context"}, {"prompt_set", "context"}, {"n_prompt", "n_depth"}],
            25: [{"build", "args"}, {"build", "args", "env"}, {"env"}], 26: [{"args"}, {"env"}],
            27: [{"build", "env"}, {"build", "env", "args"}, draft, {"n_prompt", "n_gen", "repetitions"}], 28: [{"args"}, draft],
            29: [{"args"}, mode | {"context", "max_tokens"}]}
        for name, run in CONFIG["runs"].items():
            if run["base"]:
                base = CONFIG["runs"][run["base"]]
                changed = {k for k in run if k not in {*bench.OWN, "name"} and run[k] != base.get(k)}
                self.assertIn(changed, allowed[run["row"]], name)

    def test_core_masks_match_the_thread_counts(self):
        cores = {}
        for n, (kind, _) in winsys.core_types().items():
            cores.setdefault(kind, set()).add(n)
        if {k: len(v) for k, v in cores.items()} != {"P": 12, "E": 8, "LP-E": 2}:
            self.skipTest("another processor")
        for name, run in CONFIG["runs"].items():
            for threads, mask in (("-t", "-C"), ("-tb", "-Cb")):
                if mask in run["args"]:
                    value = int(run["args"][run["args"].index(mask) + 1], 16)
                    used = {n for n in range(22) if value >> n & 1}
                    self.assertEqual(len(used), int(run["args"][run["args"].index(threads) + 1]), name)
                    # P cores have two logical processors: 0 and 1, 10 and 11, and so on. Only one of each may be used.
                    self.assertFalse([n for n in used & cores["P"] if n % 2 == 0 and n + 1 in used], name)

    def test_changing_flags(self):
        self.assertEqual(bench.merge_args(["-dev", "none", "-t", "6"], ["-t", "4"]), ["-dev", "none", "-t", "4"])
        self.assertEqual(bench.merge_args(["-ngl", "0"], ["--no-host"]), ["-ngl", "0", "--no-host"])
        self.assertEqual(bench.merge_args(["-x", "-1"], ["-y", "-2.5"]), ["-x", "-1", "-y", "-2.5"])

    def test_a_run_inherits_from_its_base(self):
        runs = self.load('args = ["-t", "4"]\nenv = { GGML_X = "1" }\n[runs.b]\nbase = "a"\nadd = ["-ub", "8"]\nenv = { KMP_Y = "2" }\n')
        self.assertEqual((runs["b"]["args"], runs["b"]["env"]), (["-t", "4", "-ub", "8"], {"GGML_X": "1", "KMP_Y": "2"}))
        self.assertEqual((runs["a"]["args"], runs["a"]["env"]), (["-t", "4"], {"GGML_X": "1"}))

    def test_refused(self):
        for extra, reason in (
                ("typo = 1", "unknown field typo"), ('args = ["--port", "1"]', "--port is set by the harness"),
                ('args = ["--cache-reuse", "256"]', "--cache-reuse is set by the harness"), ("caching = true", 'only with mode = "chat"'),
                ('mode = "chat"\ndisk_cache = true', "needs caching"), ("parallel = 2", 'needs mode = "parallel"'),
                ('env = { PATH = "x" }', "PATH is not allowed"), ('draft_model = "d"', "silently ignored"),
                ('mode = "parallel"\nargs = ["--spec-type", "ngram-mod"]', "remembers earlier"), ('base = "a"', "circular"),
                ('mode = "nonsense"', "does not exist"), ("rep_delay_s = 0", "has to be the same for every run"),
                ('args = ["--no-warmup"]', "--no-warmup is set by the harness"),
                ('mode = "answer"\nthinking = true', "thinking and temperature"), ("guesses = 3", "guesses is for ovms"),
                ('build = "ovms"\n[engines.ovms]\nport = 1', "only go together"), ('args = ["--rest_port", "1"]', "--rest_port is set by the harness"),
                ('env = { GGML_X = "1" }\n[engines.mine]\nswitches = { GGML_X = "0" }', "GGML_X is a switch of our own build"),
                ('build = "mine"\nenv = { GGML_X = "1" }\n[engines.mine]\nswitches = { GGML_X = "0" }', "GGML_X is on, so to_beat has to name"),
                ('to_beat = "none"', "to_beat names the unknown run none")):
            with self.assertRaisesRegex(SystemExit, re.escape(reason), msg=extra):
                self.load(extra)
        with self.assertRaisesRegex(SystemExit, "--final"):
            self.load("", self.BASE.replace('["code"]', '["held-out/code"]'))
        for key, value in (("warmup", 2), ("start_temp_c", {"TZS0": 90}), ("start_load_pct", 50), ("headline_minutes", 5), ("headline_warmup_minutes", 0)):
            for name, problem in (("server-default", f"{key} has to be the same for every run, or they cannot be compared"), ("smoke-server-cpu", None)):
                self.assertEqual(bench.config_problem(CONFIG, {**CONFIG["runs"][name], key: value}), problem)

    def test_openvino_may_skip_the_warmup_of_the_engine(self):
        extra = 'build = "ov"\nargs = ["--no-warmup"]\n[engines.ov]\nport = 1\n'
        with self.assertRaisesRegex(SystemExit, "--no-warmup is set by the harness"):
            self.load(extra)
        self.assertEqual(self.load(extra.replace('"ov"', '"openvino"').replace("engines.ov", "engines.openvino"))["a"]["args"], ["--no-warmup"])
        for name in ("server-openvino-gpu", "server-openvino-gpu-dflash", "server-openvino-gpu-mtp-n2"):
            run = CONFIG["runs"][name]
            self.assertIn("--no-warmup -b 512 -ub 128", " ".join(run["args"]))
            self.assertEqual(run["env"], {"GGML_OPENVINO_DEVICE": "GPU", "GGML_OPENVINO_GPU_HOST_GET_ROWS": "1"})
        self.assertFalse([n for n, r in CONFIG["runs"].items() if "--no-warmup" in r["args"] and r["build"] != "openvino"])

    def test_openvinos_own_server(self):
        args = " ".join(bench.ovms_args(CONFIG, CONFIG["runs"]["ovms-gpu-mtp-n2"])).replace(str(bench.ROOT), "ROOT").replace("\\", "/")
        self.assertEqual(args, "--rest_port 18080 --rest_bind_address 127.0.0.1 --model_path ROOT/models/openvino/Qwen3.5-9B-int4-ov --model_name ov-main "
                               "--task text_generation --draft_model_path ROOT/models/openvino/Qwen3.5-9B-int4-ov --enable_prefix_caching false "
                               "--log_level INFO --target_device GPU")
        engine = object.__new__(bench.OpenVinoServer)
        engine.dir, engine.model = Path("C:/x"), {**CONFIG["models"]["ov-main"], "name": "ov-main"}
        engine.send = lambda path, payload, need_text, prompt: (path, payload, prompt)
        prompt = engine.prompt("factual", 2001)
        self.assertEqual(prompt, bench.render(CONFIG["models"]["main"], "factual", 2001), "the same finished prompt as for llama-server")
        for name, guesses in (("ovms-gpu", {}), ("ovms-gpu-dflash", {"num_assistant_tokens": 7})):
            engine.run = CONFIG["runs"][name]
            self.assertEqual(engine.complete(prompt), ("/v3/chat/completions", {
                "model": "ov-main", "messages": [{"role": "user", "content": f"[Request 002001]\n\n{bench.load_prompt('factual')}"}], "max_tokens": 256,
                "temperature": 0, "seed": 42, "repetition_penalty": 1.0, "chat_template_kwargs": {"enable_thinking": False}, **guesses,
                "stream": True, "stream_options": {"include_usage": True}}, prompt))
        with mock.patch.dict(os.environ, {"OPENVINO_LOG_LEVEL": "5", "OV_X": "1"}):
            env = engine.env()
        self.assertEqual((env["OPENVINO_LOG_LEVEL"], env.get("OV_X"), env["PYTHONHOME"]), ("2", None, str(Path("C:/x/python"))))
        self.assertTrue(env["PATH"].startswith(str(Path("C:/x")) + ";"))
        for change, reason in ((dict(guesses=None), "guesses is for ovms"), (dict(mode="chat"), "mode 'chat' does not exist for ovms"),
                               (dict(thinking=True), "thinking and temperature"), (dict(build="llama_cpp"), "only go together")):
            self.assertIn(reason, bench.config_problem(CONFIG, {**CONFIG["runs"]["ovms-gpu-dflash"], **change}))

    def test_switches_of_our_own_build(self):
        engines = {k: e for k, e in CONFIG["engines"].items() if "switches" in e}
        off, every = engines["own"]["switches"], {k for e in engines.values() for k in e["switches"]}
        self.assertEqual(CONFIG["runs"]["server-own-dflash"]["env"], off, "written out, although they are off")
        self.assertEqual(CONFIG["runs"]["server-own-dflash-n11-16"]["env"], {**off, "GGML_VK_MMV_MAX_COLS": "16"})
        self.assertEqual([CONFIG["runs"][n]["to_beat"] for n in ("server-own-dflash-n11-16", "server-own-dflash-n11")], ["server-igpu-dflash", None])
        for name, run in CONFIG["runs"].items():
            self.assertEqual(run["env"].keys() & every, set(engines[run["build"]]["switches"]) if run["build"] in engines else set(), name)
        folder, usual = bench.ROOT / "engines" / "patches", {"ggml-vulkan.dll": "*.patch", "llama.dll": "llama/*.patch"}  # the patches in each file
        for build, e in engines.items():
            named = [*(usual[n] for n in e.get("own_files", [e.get("own_dll")]) if n in usual), *e.get("more_patches", [])]
            patches = ["".join(p.read_text(encoding="utf-8") for p in folder.glob(x)) for x in named]
            read = set(re.findall(r'^\+.*(?:getenv|ggml_vk_env_\w+)\("(\w+)"', "".join(patches), re.M))
            self.assertTrue(all(patches) and read and read <= e["switches"].keys(), f"{build}: a change that nobody can see in the records")

    def test_an_active_switch_has_to_show_in_the_log(self):
        def problem(log, value="16", purpose="benchmark"):
            rec = {"own_build": {"switches": {"X_A": value, "X_B": "0"}, "active": ["X_A"]}, "purpose": purpose, "warnings": []}
            try:
                bench.confirm_switches(rec, log)
            except bench.RunError as e:
                return str(e)
            return rec["warnings"]
        text = "the engine's log does not confirm X_A=16, so that change was not active"
        self.assertEqual(problem("0.01 I ggml_vulkan: X_A=16\n"), [])
        for log in ("", "X_A=161", "X_A=8", "ggml_vulkan: X_A=16 is not supported and has no effect"):
            self.assertEqual((problem(log), problem(log, purpose="SMOKE TEST")), (text, [text]), log)
        bench.confirm_switches({"own_build": None}, "")
        rec = {"own_build": {"switches": {"X_A": "2"}, "active": ["X_A"], "proof": {"X_A": ["in use for q4_K"]}}, "purpose": "benchmark"}
        bench.confirm_switches(rec, "X_A=2\nin use for q4_K: 32 threads")
        for log, missing in (("X_A=2\nthis device cannot run it", 'X_A with "in use for q4_K"'), ("in use for q4_K", "X_A=2")):
            with self.assertRaisesRegex(bench.RunError, re.escape(f"does not confirm {missing}, so that change was not active")):
                bench.confirm_switches(rec, log)

    def test_a_model_can_be_a_folder(self):
        files = {"a.bin": "22", "b.xml": "1", "sub/c": "333"}
        for name, text in reversed(files.items()):
            path = self.dir / "m" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        listed = "".join(f"{hashlib.sha256(text.encode()).hexdigest()}  {name}\n" for name, text in files.items())  # as "sha256sum -t" prints it
        cfg = {"models": {"x": {"path": (self.dir / "m").relative_to(bench.ROOT).as_posix(), "sha256": hashlib.sha256(listed.encode()).hexdigest()}}}
        self.assertEqual(bench.resolve_model(cfg, "x", False)["size_bytes"], 6)
        (self.dir / "m" / "new").write_text("", encoding="utf-8")
        with self.assertRaisesRegex(bench.RunError, "hash mismatch"):
            bench.resolve_model(cfg, "x", False)

    def test_small_passes_of_t1(self):
        for name in ("t1-gpu", "t1-cpu"):
            args = " ".join(bench.bench_args(CONFIG, {**CONFIG["runs"][name], "repetitions": bench.repetitions(CONFIG, CONFIG["runs"][name])}))
            self.assertIn("-p 1,2,4,8,9,16,32,33 -n 0 -r 20 ", args)
        for name in ("passes-official", "passes-own", "passes-own-16", "passes-own-32", "passes-own-state"):
            self.assertIn("-p 1,8,9,12,16,24,32,33 -n 0 -r 8 ", " ".join(bench.bench_args(CONFIG, CONFIG["runs"][name])))

    def test_repetitions_by_prompt_set(self):
        def of(name, **change):
            return bench.repetitions(CONFIG, {**CONFIG["runs"][name], **change})
        self.assertEqual((of("server-default"), of("server-default", prompt_set="five"), of("server-default", prompt_set="short")), (1, 2, 5))
        self.assertEqual((of("bench-default"), of("t1-gpu"), of("copying-ngram-mod"), of("long-default")), (5, 20, 5, 5))
        for r in CONFIG["runs"].values():
            prompts = len(CONFIG["prompt_sets"][r["prompt_set"]]) if r["engine"] != "llama-bench" else 1
            self.assertGreaterEqual(bench.repetitions(CONFIG, r) * prompts, bench.MIN_ANSWERS, r["name"])

    def test_the_helper_dflux(self):
        run, model = CONFIG["runs"]["server-igpu-dflux"], CONFIG["models"]["main-dflux"]
        self.assertEqual(" ".join(run["args"]), "-dev Vulkan0 -ngl all -ngld all --spec-type draft-dflash2 --spec-draft-n-max 7 --spec-draft-p-min 0")
        self.assertIn(" -md models/gguf/qwen3.5-9b-dflux-Q4_0-d2t98k.gguf ", " ".join(bench.server_args(CONFIG, run)))
        self.assertEqual((run["model"], run["track"], bench.untried(CONFIG, run)), ("main", "A", []), "the same model, only faster")
        for text in ("SJTU-DAI-Sys", "2611.33004", "No licence is stated"):
            self.assertIn(text, model["helper"])
        self.assertIn(model["sha256"], (bench.ROOT / "models" / "MANIFEST.md").read_text(encoding="utf-8"))

    def test_every_draft_model_names_its_makers(self):
        for name, run in CONFIG["runs"].items():
            if run["draft_model"]:
                self.assertTrue(CONFIG["models"][run["draft_model"]].get("helper"), name)

    def test_thinking_on_is_a_full_comparison(self):
        for name in ("server-default", "server-igpu-dflash"):
            run = bench.find_run(CONFIG, f"{name}+thinking")
            self.assertEqual((run["thinking"], run["prompt_set"], run["context"], run["max_tokens"]), (True, "standard", 8192, 4096))
            self.assertIsNone(bench.headline_problem(run))
            # The rule of RULES.md: both sides for the same time, at least 160 minutes. Without thinking, it stays at 25.
            self.assertGreaterEqual(run["headline_minutes"], 160)
            self.assertEqual(run["headline_minutes"], CONFIG["variations"]["thinking"]["headline_minutes"])
            self.assertEqual({bench.find_run(CONFIG, f"{name}{x}")["headline_minutes"] for x in ("", "+long", "+random")}, {25})
            for change, fine in ({"headline_minutes": 200}, True), ({"headline_minutes": 10}, False), ({}, False):
                problem = bench.config_problem(CONFIG, {**run, "headline_minutes": 200, **change}, change)
                self.assertEqual(problem is None, fine, (change, problem))
        self.assertEqual(bench.smoke_version(CONFIG, bench.find_run(CONFIG, "server-default+thinking"))["max_tokens"], 1024)

    def test_time_limit_never_cuts_off_a_normal_slow_answer(self):
        for r in [*CONFIG["runs"].values(), *(bench.find_run(CONFIG, f"server-default+{v}") for v in CONFIG["variations"])]:
            if r["engine"] == "llama-server":
                read = {"long": 9000, "conversation": 2000}.get(r["prompt_set"], 1500)
                slowest = read / 20 + max(r["max_tokens"], quality.MAX_TOKENS) / 1.5  # tok/s, far below any valid run so far
                self.assertGreater(r["request_limit_s"], slowest, r["name"])

    def test_requests_have_not_changed(self):
        engine = object.__new__(bench.LlamaServer)
        engine.run = CONFIG["runs"]["server-igpu-dflash"]
        engine.send = lambda path, payload, need_text: (path, payload)
        same = {"temperature": 0, "seed": 42, "repeat_penalty": 1.0, "cache_prompt": False, "stream": True}
        self.assertEqual(engine.complete("x"), ("/completion", {"prompt": "x", "n_predict": 256, **same}))
        self.assertEqual(engine.chat([]), ("/v1/chat/completions", {"messages": [], "max_tokens": 256,
                                                                    "chat_template_kwargs": {"enable_thinking": False}, **same}))

    def test_long_chats_and_thinking_use_the_chat_template(self):
        engine = object.__new__(bench.LlamaServer)
        engine.apply_template = lambda messages, thinking=False: (messages, thinking)
        for thinking in (True, False):
            engine.run = {"thinking": thinking}
            messages, asked = engine.prompt("long/1k", 1001)
            self.assertEqual((messages[0]["content"][:18], messages[1:], asked), ("[Request 001001]\n\n", bench.load_prompt("long/1k")[1:], thinking))
        engine.run = {"thinking": True}
        self.assertEqual(engine.prompt("code", 7), ([{"role": "user", "content": f"[Request 000007]\n\n{bench.load_prompt('code')}"}], True))

    def test_drafting_that_remembers_gets_a_fresh_server(self):
        for name, fresh in (("copying-ngram-mod", True), ("copying-default", True), ("server-cpu-dflash", False)):
            self.assertEqual(CONFIG["runs"][name]["fresh_server"], fresh, name)
        self.assertTrue(self.load('args = ["--spec-type", "ngram-map-k"]')["a"]["fresh_server"])

    def test_untried_flags_are_named(self):
        def of(name):
            return bench.untried(CONFIG, CONFIG["runs"][name])
        self.assertEqual(of("server-default") + of("server-cpu") + of("smoke-server-draft"), [])
        self.assertEqual(of("server-gpu") + of("server-igpu-dflash") + of("server-openvino-gpu-dflash"), [])
        self.assertEqual(of("server-split-nohost"), ["-ngl 0", "--no-host"])
        self.assertEqual(of("bench-cpu-blocktime0") + of("parallel-2") + of("chat-cache-disk"), ["KMP_BLOCKTIME", "-np 2", "--slot-save-path"])

    def test_missing_files_are_explained(self):
        cfg = {"models": {"x": {"path": "models/none.gguf", "source": "https://example.org"}}}
        with self.assertRaisesRegex(bench.RunError, r"models/none.gguf. Not downloaded yet\? Source: https://example.org"):
            bench.resolve_model(cfg, "x", False)
        engine = bench.LlamaServer({"engines": {"b": {"dir": "engines/none", "port": 1, "source": "zip"}}}, {"build": "b"}, {}, None, "t")
        with self.assertRaisesRegex(bench.RunError, r"engines/none/llama-server.exe. Not downloaded yet\? Source: zip"):
            engine.exe("llama-server.exe")

    def test_wrong_hash_is_rejected(self):
        (self.dir / "m").write_bytes(b"x")
        cfg = {"models": {"x": {"path": (self.dir / "m").relative_to(bench.ROOT).as_posix(), "sha256": "0" * 64}}}
        with self.assertRaisesRegex(bench.RunError, "hash mismatch"):
            bench.resolve_model(cfg, "x", False)


class Prompts(unittest.TestCase):
    TUNING = {  # start of the SHA-256 of each prompt
        "code": "1deaf3d0291a6ff3", "creative": "5981b18ecd8b9b89", "factual": "2ac9e79cbf4a907e", "reasoning": "539ed7c01cada306", "summary": "6f57457ec9b25a56"}

    def test_the_tuning_set_has_not_changed(self):
        for name, start in self.TUNING.items():
            text = (bench.BENCH / "prompts" / f"{name}.txt").read_text(encoding="utf-8")
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest()[:16], start, name)

    def test_held_out_prompts_need_final(self):
        for name in self.TUNING:
            with self.assertRaisesRegex(bench.RunError, "--final"):
                bench.load_prompt(f"held-out/{name}")
            tuning, held = len(bench.load_prompt(name).split()), len(bench.load_prompt(f"held-out/{name}", True).split())
            self.assertLess(abs(held / tuning - 1), 0.25, f"{name}: lengths differ too much")
            self.assertNotEqual(bench.load_prompt(name), bench.load_prompt(f"held-out/{name}", True))

    def test_twenty_prompts_in_blocks_of_every_type(self):
        self.assertEqual((len(set(STANDARD)), STANDARD[:5]), (20, FIVE))
        for i in range(0, 20, 5):
            self.assertEqual([compare.type_of(p) for p in STANDARD[i:i + 5]], FIVE, "each block has the types in the same order")
        texts = [bench.load_prompt(p) for p in STANDARD] + [bench.load_prompt(f"held-out/{p}", True) for p in STANDARD]
        self.assertEqual(len(set(texts)), 40)
        self.assertGreater(min(map(len, texts)), 20)
        for p in STANDARD:
            with self.assertRaisesRegex(bench.RunError, "--final"):
                bench.load_prompt(f"held-out/{p}")

    def test_groups_of_prompts(self):
        g = compare.groups([f"held-out/{p}" for p in STANDARD])
        self.assertEqual({k: len(v) for k, v in g.items()}, {**{f"type {t}": 4 for t in FIVE}, "own prompts": 5, "public prompts": 15, "all prompts": 20})
        self.assertEqual(g["type code"], ["held-out/code", "held-out/code-2", "held-out/code-3", "held-out/code-4"])
        self.assertEqual(compare.groups(FIVE), {"all prompts": FIVE}, "one prompt per type")
        for other in (["factual"], ["long/1k", "long/4k"], ["copy-edit", "factual"], ["pp512", "tg128"]):
            self.assertEqual(compare.groups(other), {}, other)

    def test_every_configured_prompt_exists(self):
        for ids in CONFIG["prompt_sets"].values():
            for p in ids:
                self.assertTrue(bench.load_prompt(p), p)
        for bad in ("../bench", "none", "long/9k"):
            with self.assertRaises(bench.RunError, msg=bad):
                bench.load_prompt(bad)

    def test_long_prompts_are_cuts_of_one_chat(self):
        cuts = [bench.load_prompt(f"long/{n}k") for n in (1, 4, 8)]
        words = [sum(len(m["content"].split()) for m in c) for c in cuts]
        for shorter, longer in zip(cuts, cuts[1:]):
            self.assertEqual(shorter[:-1], longer[:len(shorter) - 1])
        for got, tokens in zip(words, (1024, 4096, 8192)):  # roughly 1.3 tokens per English word
            self.assertLess(abs(got * 1.3 / tokens - 1), 0.25, words)
        for c in cuts:
            self.assertEqual(c[-1]["role"], "user")

    def test_conversation_format(self):
        self.assertEqual(bench.conversation("@user\nhi\n@cut a\nq?\n@assistant\nyo\n"), (
            [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "yo"}],
            {"a": [{"role": "user", "content": "hi"}, {"role": "user", "content": "q?"}]}))

    def test_locker_code_is_hidden_once(self):
        self.assertEqual(bench.load_prompt("quality/10-locker-code").count("7Q4-MANGO-58"), 1)


# ---------------------------------------------------------------- the quality check

def fenced(code):
    return f"Here it is:\n```python\n{code}\n```\nIt works."


BALANCED = """def is_balanced(s):
    pairs, stack = {')': '(', ']': '[', '}': '{'}, []
    for c in s:
        if c in '([{':
            stack.append(c)
        elif c in pairs and (not stack or stack.pop() != pairs[c]):
            return False
    return not stack"""


class Graders(Folder):
    CASES = {  # question: (right answers, wrong answers)
        "01-arithmetic": (["430", "**430**", "391 + 39 = $430$"], ["431", "430, no: 440", "four hundred"]),
        "02-average-speed": (["The average speed is 70 km/h.", "420 km / 6 h = \\boxed{70 \\text{ km/h}}",
                              "Average speed: **70 km/h**\n(not 60 km/h or 80 km/h)"], ["The average speed is 72 km/h.", "It is fast."]),
        "03-date": (["27 February 2024 is 2024-02-27.\nAnswer: **2024-06-06**"], ["2024-06-05", "6 June 2024"]),
        "04-code-output": (["It prints `[5, 7, 3, 4, 30]`.", "xs = [3, 4, 7, 10, 5] gives\n[5,7,3,4,30]"], ["[7, 3, 4, 30, 5]", "Nothing"]),
        "05-balanced-brackets": ([fenced(BALANCED), BALANCED], [fenced("def is_balanced(s):\n    return True"), "No code"]),
        "06-merge-intervals": ([fenced("def merge_intervals(x):\n    out = []\n    for a, b in sorted(x):\n        if out and a <= out[-1][1]:\n"
                                       "            out[-1][1] = max(out[-1][1], b)\n        else:\n            out.append([a, b])\n    return out")],
                               [fenced("def merge_intervals(x):\n    return sorted(x)")]),
        "07-binary-search": ([fenced("def find(a, x):\n    return a.index(x) if x in a else -1")],
                             [fenced("def find(a, x):\n    while True:\n        pass")]),
        "08-json": (['{"name": "Priya", "qty": 5, "total": 28.0}', '```json\n{"name": "Priya", "qty": 5, "total": 28}\n```'],
                    ['Here: {"name": "Priya", "qty": 5, "total": 28.0}', '{"name": "Priya", "qty": 3, "total": 28.0}']),
        "09-sort-words": (["fig, kiwi, pear, apple, banana", "Sorted: Fig, kiwi, pear, apple, banana."], ["fig, pear, kiwi, apple, banana"]),
        "10-locker-code": (["The code is 7Q4-MANGO-58."], ["The code is 7Q4-MANGO-85.", "I do not know."]),
    }

    def test_right_and_wrong_answers(self):
        self.assertEqual(set(self.CASES), set(quality.CHECKS))
        with mock.patch.object(quality.run_code, "__defaults__", (3,)):  # seconds, for the endless loop
            for question, (right, wrong) in self.CASES.items():
                for text in right:
                    self.assertEqual(quality.grade(question, text, "eos", self.dir), (True, "correct"), text)
                for text in wrong:
                    self.assertFalse(quality.grade(question, text, "eos", self.dir)[0], text)

    def test_general_faults_fail_even_a_right_answer(self):
        loop = "The answer is the number four hundred and thirty. " * 6 + "430"
        for text, stop, reason in (("430", "limit", "token limit"), (" ", "eos", "empty"), (loop, "eos", "repeats"),
                                   ("\ufffd 430", "eos", "garbled"), ("答案是四百三十" * 2 + " 430", "eos", "garbled")):
            passed, why = quality.grade("01-arithmetic", text, stop, self.dir)
            self.assertFalse(passed)
            self.assertIn(reason, why)
        self.assertFalse(quality.loops(self.CASES["05-balanced-brackets"][0][0]))

    def test_reference_and_verdict(self):
        def answers(**changed):
            return {q: {"passed": True, "reason": "correct", "output_text": q, **changed.get(q[:2], {})} for q in quality.CHECKS}
        ref = quality.make_reference(answers(**{"01": {"passed": False, "reason": "wrong"}}), answers(**{"02": {"output_text": "other"}}))
        self.assertEqual(sorted(ref["dropped"]), ["01-arithmetic", "02-average-speed"])
        same = quality.judge(answers(**{"01": {"passed": False}, "03": {"output_text": "x"}}), ref)
        self.assertEqual((same["passed"], same["different_wording"]), (True, ["03-date"]))
        self.assertFalse(quality.judge(answers(**{"04": {"passed": False}}), ref)["passed"])
        few = {**ref, "counted": ref["counted"][:quality.MIN_COUNTED - 1]}
        self.assertIsNone(quality.judge(answers(), few)["passed"])


class Sandbox(Folder):
    def check(self, source, seconds=10):
        result = quality.run_code(source, "assert f(2) == 4", self.dir, seconds)
        self.assertEqual(list(self.dir.iterdir()), [], "temporary files left behind")
        return result

    def test_results(self):
        self.assertIsNone(self.check("def f(x):\n    return x * x"))
        self.assertIsNone(self.check("import math, collections\ndef f(x):\n    print('hello')\n    return math.floor(x * x)"))
        self.assertIn("AssertionError", self.check("def f(x):\n    return x"))
        self.assertIn("SyntaxError", self.check("def f(x) return x"))

    def test_leaving_early_does_not_count_as_success(self):
        for source in ("import sys\nsys.exit(0)", "import os\nos._exit(0)", "raise SystemExit"):
            self.assertIsNotNone(self.check(source), source)

    def test_endless_code_is_stopped(self):
        for source in ("while True: pass", "while True: print('x' * 1000)"):
            t0 = time.time()
            self.assertIn("still running", self.check(source, seconds=1))
            self.assertLess(time.time() - t0, 8)

    def test_forbidden_actions(self):
        target = self.dir.parent / f"{self.dir.name}-escaped"
        for source in (f"open({str(target)!r}, 'w')", f"import os\nos.mkdir({str(target)!r})", "import subprocess\nsubprocess.run(['cmd'])",
                       "import os\nos.system('echo')", "import socket\nsocket.socket()", "import ctypes"):
            # ctypes turns the refusal into an AttributeError of its own.
            self.assertRegex(self.check(source), "PermissionError|AttributeError: kernel32", source)
        self.assertFalse(target.exists())

    def test_memory_is_limited(self):
        self.assertIn("MemoryError", self.check("x = bytearray(2 * 1024 ** 3)"))


# ---------------------------------------------------------------- the exam

SOLUTIONS = {
    "count-vowels": "def count_vowels(text):\n    return sum(c in 'aeiou' for c in text.lower())",
    "to-fahrenheit": "def to_fahrenheit(celsius):\n    return celsius * 9 / 5 + 32",
    "unique-items": "def unique(items):\n    return list(dict.fromkeys(items))",
    "palindrome": "def is_palindrome(text):\n    t = text.replace(' ', '').lower()\n    return t == t[::-1]",
    "digit-sum": "def digit_sum(n):\n    return sum(int(d) for d in str(n))",
    "longest-word": "def longest_word(words):\n    return max(words, key=len)",
    "chunks": "def chunks(items, size):\n    return [items[i:i + size] for i in range(0, len(items), size)]",
    "second-largest": "def second_largest(numbers):\n    return sorted(numbers)[-2]"}


def expected(q):
    """The expected answer of a question as data. Where several spellings are accepted, the first one."""
    if "list" in q:
        return [x if isinstance(x, str) else x[0] for x in q["list"]]
    return q["number"] if "number" in q else json.loads(q["json"])


def right_answer(q):
    """What a model that knows the answer may write."""
    if "function" in q:
        return fenced(SOLUTIONS[q["id"]])
    if "number" in q:
        return f"First, 6 × 4 = 24.\nResult: {q['number']}"
    return ", ".join(expected(q)) if "list" in q else q["json"]


def taken(wrong=(), reworded=()):
    """A finished exam, as far as the verdict needs it."""
    return {"results": {q: {"passed": q not in wrong, "reason": "no list found" if q in wrong else "correct"} for q in QUESTIONS},
            "repetitions": [{"prompt": q, "output_text": "other" if q in reworded else "usual"} for q in QUESTIONS]}


class Exam(Folder):
    """The tests that go through all questions cover exam-2.toml, too, as soon as somebody has written it."""

    def test_every_question_is_complete(self):
        everything = []
        for name in exam.QUESTIONS:
            with open(bench.BENCH / f"{name}.toml", "rb") as f:
                questions = tomllib.load(f)["question"]
            self.assertGreater(len(questions), 40)
            everything += questions
            for q in questions:
                self.assertIn(q.keys() - {"id", "ask", "tests"}, ({"number"}, {"list"}, {"json"}, {"function"}), q["id"])
                self.assertEqual(("tests" in q, q["ask"]), ("function" in q, q["ask"].strip()), q["id"])
                self.assertEqual(bench.load_prompt(f"{name}/{q['id']}"), q["ask"])
                self.assertEqual(bench.render({"prompt_prefix": "<", "prompt_suffix": ">"}, f"{name}/{q['id']}", 7), f"<{q['ask']}>", "no number")
        for key in ("id", "ask"):
            self.assertEqual(len({q[key] for q in everything}), len(everything), f"the same {key} twice, in one exam or in both")
        for unknown in ("exam/none", "exam-3/planets"):
            with self.assertRaises(bench.RunError):
                bench.load_prompt(unknown)

    def test_the_expected_answers(self):
        """Worked out a second time, from the text of the question where that is possible."""
        ask = {name: q["ask"] for name, q in QUESTIONS.items()}

        def items(name):  # the list in the question
            return re.search(r": (.+?)[.?] Reply", ask[name])[1].split(", ")

        def data(name):  # what stands above the task
            return ask[name].split("\n\n")[0]

        def clock(minutes):
            return f"{minutes // 60:02}:{minutes % 60:02}"
        pumps, film = {}, 19 * 60 + 45 + 110
        for at, pump, state in re.findall(r"(\d\d:\d\d) pump (\w) (on|off)", ask["running-pump"]):
            pumps[pump] = at if state == "on" else None
        cities = [(r["city"], int(r["people"]), int(r["area_km2"])) for r in csv.DictReader(data("largest-cities").splitlines())]
        again = {
            "notebooks-and-pens": 5 * 4 + 6 * 3, "free-seats": 8 * 64 - 137, "part-of-a-number": 240 * 3 / 4 + 15, "discount": 80 * 0.75 + 6,
            "average-of-four": (12 + 18 + 21 + 29) / 4, "garden-area": 14 * 9 - 4 * 4, "filling-a-tank": 980 / 35,
            "chain-of-steps": (7 * 6 - 12) / 5 + 44,
            "running-pump": [x for pump, at in pumps.items() if at for x in (pump, at)],
            "error-codes": [{"job": int(job), "code": code} for job, code in re.findall(r"job (\d+) failed, code (\w+)", ask["error-codes"])],
            "largest-cities": [max(cities, key=lambda c: c[1])[0], max(cities, key=lambda c: c[2])[0], min(cities, key=lambda c: c[1])[0]],
            "table-to-json": [{"name": r["name"], "age": int(r["age"])} for r in csv.DictReader(data("table-to-json").splitlines())],
            "repair-json": json.loads(data("repair-json") + "}"),
            "filter-json": [x for x in json.loads(data("filter-json")) if x["stock"] > 0],
            "change-settings": {**json.loads(data("change-settings")), "theme": "dark", "autosave": True},
            "weekdays": [calendar.day_name[dt.date(2025, 5, day).weekday()] for day in (8, 12, 16)],
            "days-later": [str(dt.date(2025, 6, 25) + dt.timedelta(10)), str(dt.date(2025, 3, 20) - dt.timedelta(7))],
            "date-format": [str(dt.datetime.strptime(x, "%d %B %Y").date()) for x in items("date-format")],
            "end-times": [clock(film), clock(film + 15)], "bus-times": [clock(7 * 60 + 10 + 25 * i) for i in range(5)],
            "leap-years": [y for y in items("leap-years") if calendar.isleap(int(y))],
            "sort-numbers": sorted(items("sort-numbers"), key=int), "sort-animals": sorted(items("sort-animals")),
            "fastest-runners": [n for s, n in sorted((float(s), n) for n, s in re.findall(r"(\w+) in ([\d.]+) s", ask["fastest-runners"]))],
            "even-numbers": [n for n in items("even-numbers") if int(n) % 2 == 0], "reverse-order": items("reverse-order")[::-1],
            "sort-dates": sorted(items("sort-dates")),
            "short-months": [calendar.month_name[m] for m in range(1, 13) if calendar.monthrange(2025, m)[1] == 30],
            "prime-numbers": [str(n) for n in range(2, 20) if all(n % d for d in range(2, n))]}
        self.assertEqual(dt.date(2025, 5, 5).weekday(), 0, "a year in which 5 May is a Monday")
        for name, value in again.items():
            self.assertEqual(expected(QUESTIONS[name]), value, name)

        def leaves(x):
            return [y for v in (x.values() if isinstance(x, dict) else x) for y in leaves(v)] if isinstance(x, (dict, list)) else [x]
        # General knowledge, checked by hand. What is left copies its values from the text.
        copied = QUESTIONS.keys() - again.keys() - SOLUTIONS.keys() - {"planets", "capitals", "element-symbols", "past-tense"}
        self.assertEqual(copied, {"invoice", "moved-meeting", "ingredients", "library-contact", "parcels", "order-to-json", "book-to-json"})
        for name in copied:
            for value in leaves(expected(QUESTIONS[name])):
                self.assertTrue(value is True or str(value) in ask[name], (name, value))

    def test_right_and_wrong_answers(self):
        for name, q in [x for questions in exam.QUESTIONS.values() for x in questions.items()]:
            right, wrong = [right_answer(q)], ["I do not know."]
            if "number" in q:
                n = q["number"]
                right += [f"**Result: {n}**", f"Result: ${n}", f"Result: 3 + 4 = {n} dollars (for 2 items)", f"So the result is {n:.2f}.", f"That makes {n}",
                          f"Result:\n\\boxed{{{n}}}"]
                wrong += [f"Result: {n + 1}", f"{n}\nResult: {n - 1}", f"Result: -{n}"]
            elif "list" in q:
                items = expected(q)
                right += ["\n".join(f"{i}. {x}" for i, x in enumerate(items, 1)), "Here they are:\n" + "\n".join(f"- **{x}**" for x in items),
                          f"{', '.join(items[:-1])} and {items[-1]}.", f"The answer is: {', '.join(items)}", ", ".join(items).lower()]
                wrong += [", ".join(x) for x in (items[::-1], items[:-1], [*items, items[0]])]
            elif "json" in q:
                value = expected(q)
                flipped = [dict(reversed(x.items())) for x in (value if isinstance(value, list) else [value])]
                right += [f"```json\n{json.dumps(value, indent=2)}\n```", json.dumps(flipped if isinstance(value, list) else flipped[0])]
                wrong += [f"Here it is: {q['json']}", f"{q['json']}\nDone.", json.dumps([value])]
                wrong += [x for x in (q["json"].replace("true", "1"), re.sub(r": (\d+)", r': "\1"', q["json"])) if x != q["json"]]
            else:
                wrong += [fenced(f"def {q['function']}(*_):\n    return None")]
            for text in right:
                self.assertEqual(exam.grade(q, text, "eos", self.dir), (True, "correct"), (name, text))
            for text in wrong:
                self.assertFalse(exam.grade(q, text, "eos", self.dir)[0], (name, text))
        self.assertEqual(exam.grade(QUESTIONS["discount"], "Result: 66", "limit", self.dir), (False, "reached the token limit"))
        self.assertEqual(exam.grade(QUESTIONS["discount"], "Result: 67", "eos", self.dir), (False, "last number is 67.0, expected 66"))

    def test_the_chance_to_catch_a_bad_setup(self):
        # Counted questions and wrong answers of server-cpu, for each exam. One answer in ten spoiled, one in five, and one in 100, which is harmless.
        for exams, pct in (([(30, 0)], [81.6, 98.9, 3.6]), ([(30, 0)] * 2, [80.7, 98.9, 1.2]), ([(40, 0)], [92.0, 99.9, 6.1]), ([(40, 0)] * 2, [91.7, 99.9, 2.5]),
                           ([(40, 1)], [77.7, 99.2, 0.7]), ([(40, 1)] * 2, [76.1, 99.2, 0.1])):
            self.assertEqual([round(100 * exam.caught(share, *exams), 1) for share in (0.1, 0.2, 0.01)], pct, exams)
        self.assertEqual(exam.caught(0.5, (3, 5)), 0)
        # The same from every possible pair of results, judged one by one.
        n, share, usual = 8, 0.3, (1, 2)
        chance = [math.comb(n, k) * share ** k * (1 - share) ** (n - k) for k in range(n + 1)]
        passes = sum(chance[x] * chance[y] for x in range(n + 1) for y in range(n + 1) if x - usual[0] <= 1 or x - usual[0] == 2 and y <= usual[1])
        self.assertAlmostEqual(exam.caught(share, (n, usual[0]), (n, usual[1])), 1 - passes)

    def test_verdict(self):
        names = list(QUESTIONS)
        gpu, cpu = taken(wrong=names[:10]), taken(wrong=[names[0], names[20]], reworded=names[15:18])
        e = exam.judge(taken(wrong=[*names[:3], *names[30:32]], reworded=names[:12]), gpu, cpu)
        self.assertEqual((e["passed"], e["counted"], e["wrong"], e["wrong_cpu"], e["limit"]), (True, names[10:], names[30:32], [names[20]], 2))
        self.assertEqual((e["reworded"], e["reworded_cpu"]), (2, 3), "only among the counted ones")
        self.assertEqual(exam.summary(e), f"PASSED: 2 of {len(names) - 10} counted questions wrong, up to 2 allowed (server-cpu has 1, plus 1). This exam "
                         "catches a setup that spoils one answer in ten in 75% of cases, one in five in 99% of cases. Answers with other wording than "
                         "those of server-default: 2, with server-cpu 3")
        for counted, passed, text in ((exam.GOAL, True, "PASSED: 0 of 30"), (exam.GOAL - 1, True, "WARNING: only 29 questions count, the goal was 30"),
                                      (exam.MIN_COUNTED - 1, None, "NO VERDICT, because under 20 questions count: 0 of 19")):
            e = exam.judge(taken(), taken(wrong=names[counted:]), taken())
            self.assertEqual((e["passed"], "WARNING" in exam.summary(e), exam.UNPUBLISHED in exam.summary(e)), (passed, counted < exam.GOAL, not passed))
            self.assertIn(text, exam.summary(e))
        self.assertEqual(exam.summary({"right": 25, "asked": 48, "minutes": 8.26}), "25 of 48 questions right, in 8.3 minutes. WARNING: at least 30 should count")
        self.assertEqual(exam.summary({"right": 40, "asked": 48, "minutes": 8.0}), "40 of 48 questions right, in 8.0 minutes")

    def test_a_narrow_fail_gets_a_second_exam(self):
        names = list(QUESTIONS)
        gpu, cpu = taken(wrong=names[:10]), taken(wrong=[names[20]])  # so 38 questions count
        def judge(wrong, first=None):
            return exam.judge(taken(wrong=names[-wrong:] if wrong else ()), gpu, cpu, first)
        found = {wrong: judge(wrong) for wrong in range(7)}
        self.assertEqual([e["verdict"] for e in found.values()], ["PASSED"] * 3 + ["NOT PASSED YET"] + ["FAILED"] * 3, "only exactly 2 more are a narrow fail")
        self.assertEqual([e["passed"] for e in found.values()], [True] * 3 + [None] + [False] * 3)
        self.assertIn("NOT PASSED YET: 3 of 38 counted questions wrong, up to 2 allowed (server-cpu has 1, plus 1). One second exam with new questions decides: "
                      "there, the setup may get no more wrong than server-cpu. Until the setup has passed, nothing may be published as checked for quality. "
                      "This exam catches a setup", exam.summary(found[3]))
        self.assertIn("FAILED: 4 of 38 counted questions wrong, up to 2 allowed (server-cpu has 1, plus 1). That is 3 more than server-cpu, so there is no "
                      "second exam. Nothing may be published as checked for quality. ", exam.summary(found[4]))
        first = {"run_id": "x", "exam": found[3]}
        for now, verdict in ((0, "PASSED"), (1, "PASSED"), (2, "FAILED"), (9, "FAILED")):
            e = judge(now, first)
            self.assertEqual((e["verdict"], e["passed"], e["limit"], len(e["wrong"]), e["first"]["run_id"]), (verdict, verdict == "PASSED", 1, now, "x"))
            self.assertEqual(e["passed"], 3 + now <= 1 + 1 + 2, "the same as at most 2 more than server-cpu over both exams together")
            self.assertIn(f"{verdict}: {now} of 38 counted questions of the second exam wrong, up to 1 allowed (server-cpu has 1). ", exam.summary(e))
        self.assertIn(". There is no third exam. Nothing may be published as checked for quality. Both exams together catch a setup that spoils one answer in ten "
                      "in 73% of cases, one in five in 99% of cases. ", exam.summary(e))
        few = exam.judge(taken(), taken(wrong=names[19:]), taken(), first)
        self.assertIn("NO VERDICT, because under 20 questions of the second exam count: 0 of 19 ", exam.summary(few))

    def test_which_exams_count(self):
        def save(order, name, status="ok", questions=exam.SHA256[exam.FIRST], model="m", **over):
            rec = {**record(name, order, status=status, model={"sha256": model}, **over), "run_id": f"20261224T00{order:02}00Z_{name}_exam_abcd",
                   "exam": {"questions_sha256": questions}}
            (self.dir / f"{rec['run_id']}.json").write_text(json.dumps(rec), encoding="utf-8")
            return rec["run_id"]
        save(1, "server-default", status="failed")
        first = save(2, "server-default")
        save(3, "server-default")
        self.assertIsNone(exam.references(self.dir, "m"), "server-cpu has not answered yet")
        save(4, "server-cpu", questions="old")
        save(5, "server-cpu", model="other")
        cpu = save(6, "server-cpu")
        self.assertEqual([r["run_id"] for r in exam.references(self.dir, "m")], [first, cpu])
        save(7, "server-x")
        save(8, "server-y", questions="old", repetitions=[])
        self.assertEqual(exam.answered_before_a_change(self.dir), [], "only a reference has answered the old questions")
        early = save(9, "server-z", status="failed", questions="old")
        self.assertEqual(exam.answered_before_a_change(self.dir), [early])
        with mock.patch.dict(exam.SHA256, {exam.SECOND: "old"}):
            self.assertEqual(exam.answered_before_a_change(self.dir), [], "the questions of the second exam are not an older version")


# ---------------------------------------------------------------- heat, clock and drift

def sample(t, mhz=2000, cores=16.0, temp=60.0):
    return {"t_s": float(t), "loaded_mhz": mhz, "loaded_pct": mhz / 12, "cpu_performance_pct": mhz / 12, "busy_cores": cores, "thermal_c": {"A": temp - 10, "B": temp},
            "clock_mhz": {"P": mhz}, "busy_pct": {"P": 90.0 if cores > 1 else 0.0}}


class FakeTime:
    """Time that passes only while somebody sleeps."""
    now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class Guard(unittest.TestCase):
    def test_clock_per_core_type_counts_busy_cores_only(self):
        cores = {0: ("P", 1400), 1: ("P", 1400), 2: ("E", 900)}
        c = winsys.clocks(cores, {"0,0": 200.0, "0,1": 30.0, "0,2": 100.0, "_Total": 110.0}, {"0,0": 100.0, "0,1": 0.0, "0,2": 0.0})
        self.assertEqual((c["clock_mhz"], c["busy_cores"], c["loaded_mhz"]), ({"P": 2800, "E": 900}, 1.0, 2800))
        self.assertEqual(winsys.clocks(cores, {}, {}), {})

    def test_low_clock_is_found(self):
        seconds = winsys.low_clock_seconds
        self.assertEqual(seconds([sample(t) for t in range(100)]), 0)
        self.assertGreaterEqual(seconds([sample(t, 400) for t in range(20)]), 19)
        # Work at a normal clock ends the stretch, an idle pause does not.
        self.assertEqual(seconds([sample(t, 2000 if t == 8 else 400) for t in range(16)]), 8)
        self.assertEqual(seconds([sample(t, 1500 if 5 <= t < 10 else 400, 0.1 if 5 <= t < 10 else 16) for t in range(15)]), 10)
        self.assertEqual(seconds([sample(t, 400, 0.1) for t in range(100)]), 0, "nothing was running")
        self.assertEqual(seconds([]), 0)

    def test_milder_limit_is_found_only_under_heavy_load(self):
        self.assertEqual(winsys.below_base_seconds([sample(t, 900) for t in range(20)]), 20)
        self.assertEqual(winsys.below_base_seconds([sample(t, 900, cores=1.0) for t in range(20)]), 0, "as in a GPU run")
        self.assertEqual(winsys.low_clock_seconds([sample(t, 900) for t in range(20)]), 0)

    def test_clamped_run_is_refused(self):
        bench.check_clock([sample(t, 400) for t in range(9)])
        with self.assertRaisesRegex(bench.RunError, "throttled"):
            bench.check_clock([sample(t, 400) for t in range(12)])

    @unittest.skipUnless((REAL_RAW / "20261224T081512Z_server-cpu_0c72.json").exists(), "the first records are not here")
    def test_the_real_clamped_run_is_recognized(self):
        for name, clamped in (("20261224T081512Z_server-cpu_0c72", True), ("20261224T074014Z_server-default_370b", False),
                              ("20261224T063845Z_server-default_63ed", False), ("20261224T070756Z_server-cpu_f670", False)):
            rec = json.loads((REAL_RAW / f"{name}.json").read_text(encoding="utf-8"))
            self.assertEqual(winsys.low_clock_seconds(rec["samples"]) >= winsys.LOW_CLOCK_S, clamped, name)
            self.assertEqual(winsys.below_base_seconds(rec["samples"]) >= winsys.LOW_CLOCK_S, clamped, name)

    def cool(self, readings, limit=900, ac=True, load=1.0, lid="open", **options):
        """Runs the wait with these readings of (zone A, zone B), one per second; the last one repeats."""
        readings = list(readings)

        def read():
            if not readings:
                return {}
            a, b = readings.pop(0) if len(readings) > 1 else readings[0]
            return {"thermal_c": {"A": a, "B": b}}
        counters, self.now = mock.Mock(read=read), FakeTime()
        with mock.patch.object(bench, "time", self.now), mock.patch.object(winsys, "Counters", return_value=counters), \
                mock.patch.multiple(winsys, on_ac=lambda: ac, _load=lambda a, b: load() if callable(load) else load,
                                    laptop=lambda: {**OPEN, "lid": lid}), contextlib.redirect_stdout(io.StringIO()):
            start = bench.cool_down({"start_temp_c": {"A": 52, "B": 45}, "start_load_pct": 5, "cooldown_limit_s": limit}, **options)
        counters.close.assert_called_once()
        return start

    def test_waits_until_every_zone_is_cool(self):
        start = self.cool([(97, 60), (52, 50), (52, 46), (51, 45)])
        self.assertEqual((start["thermal_c"], start["warm"], start["busy"]), ({"A": 51, "B": 45}, False, False))
        self.assertAlmostEqual(start["waited_s"], 3 + bench.STEADY_S, delta=1)
        self.assertTrue(self.cool([(50, 46)], limit=30)["warm"], "one zone is too warm")

    def test_waits_until_the_processor_is_quiet(self):
        start = self.cool([(50, 40)], load=lambda: 20.0 if self.now.now < 60 else 2.0)
        self.assertEqual((start["waited_s"], start["busy"]), (60, False))
        start = self.cool([(50, 40)], load=20.0, limit=30)
        self.assertEqual((start["waited_s"], start["warm"], start["busy"], start["cpu_load_pct"]), (30, False, True, 20.0))

    def test_a_short_dip_is_not_cool(self):
        self.assertGreater(self.cool([(80, 40), (50, 40), (50, 40), (80, 40), (80, 40), (50, 40)])["waited_s"], 14)

    def test_starts_warm_after_the_limit(self):
        start = self.cool([(80, 40)], limit=30)
        self.assertEqual((start["thermal_c"]["A"], start["waited_s"], start["warm"]), (80, 30, True))
        self.assertTrue(self.cool([], limit=30)["warm"], "without a reading nobody knows")

    def test_no_start_on_battery(self):
        with self.assertRaisesRegex(bench.RunError, "AC power"):
            self.cool([(80, 40)], ac=False)

    def test_no_start_with_a_closed_lid(self):
        with self.assertRaisesRegex(bench.RunError, "lid was closed"):
            self.cool([(80, 40)], lid="closed")
        self.assertFalse(self.cool([(50, 40)], lid="closed", lid_matters=False)["warm"], "smoke tests")
        self.assertFalse(self.cool([(50, 40)], lid=None)["warm"], "a computer without a lid")

    def test_windows_reports_the_lid(self):
        now = winsys.laptop()
        self.assertEqual(set(now), {"lid", "user", "changes"})
        self.assertIn(now["lid"], ("open", "closed"))
        self.assertIn(now["user"], ("present", "away"))
        # What Windows calls after a change, with the setting in its own form.
        watch, setting = winsys._Laptop(), winsys._Setting(length=4, value=1 if now["lid"] == "closed" else 0)
        setting.guid[:] = winsys.uuid.UUID("ba3e0f4d-b817-4094-a2d1-d56379e6a0f3").bytes_le
        for _ in range(2):
            watch.subscription.callback(None, 0x8013, setting)
        self.assertNotEqual(watch.now["lid"], now["lid"])
        self.assertEqual([c["lid"] for c in watch.changes], [watch.now["lid"]], "a repeated report is no change")

    def test_the_state_of_the_laptop_ends_a_run(self):
        good = {"lost_ac": False, "lid_closed": False, "watch_lid": True, "rows": []}
        for change, lid, ac, reason in (({}, "open", True, None), ({"lost_ac": True}, "open", True, "AC power"), ({}, "open", False, "AC power"),
                                        ({"lid_closed": True}, "open", True, "lid was closed"), ({}, "closed", True, "lid was closed"),
                                        ({"watch_lid": False}, "closed", True, None), ({"rows": [sample(t, 400) for t in range(12)]}, "open", True, "throttled")):
            with mock.patch.multiple(winsys, on_ac=lambda: ac, laptop=lambda: {**OPEN, "lid": lid}):
                with self.assertRaisesRegex(bench.RunError, reason) if reason else contextlib.nullcontext():
                    bench.check_laptop(SimpleNamespace(**{**good, **change}))

    def test_gpu_and_power_count_only_under_load(self):
        busy = {"gpu_mhz": 200, "gpu_allowed_mhz": 250, "gpu_limited_by": ["burst power cap"], "gpu_busy_pct": 99.0, "package_w": 8.0, "gpu_w": 1.5}
        idle = {"gpu_mhz": 0, "gpu_allowed_mhz": 2250, "gpu_limited_by": [], "gpu_busy_pct": 1.0, "package_w": 3.0, "gpu_w": 0.1}
        free = {**busy, "gpu_mhz": 2000, "gpu_limited_by": [], "package_w": 20.0}
        rows = [{**sample(t, cores=0.5), **x} for t, x in enumerate([idle, busy, busy, busy, free, idle])]
        g, power = bench.gpu_summary(rows), bench.chip_power(rows)
        self.assertEqual((g["busy_samples"], g["mhz"], g["slow_pct"], g["limited_by_pct"]), (4, 200, 75.0, {"burst power cap": 75.0}))
        self.assertEqual((power["n"], power["median"], power["min"], power["max"]), (4, 8.0, 8.0, 20.0))
        self.assertEqual({str(bench.gpu_summary(rows[1:1 + n])["mhz"]) for n in (1, 2, 3)}, {"200.0"}, "the same form for any number of readings")
        self.assertEqual(bench.chip_power([{**sample(0, cores=6.0), **idle}])["median"], 3.0, "busy cores count, too")
        for nothing in ([], [sample(0)], [{**sample(0, cores=0.5), **idle}]):
            self.assertEqual((bench.gpu_summary(nothing), bench.chip_power(nothing)), (None, None))

    def test_time_and_temperature_of_a_repetition(self):
        m = bench.moment(SimpleNamespace(t0=time.perf_counter() - 40), 3.1, 20.2)
        bench.add_temperatures([m], [])
        self.assertIsNone(m["temp_start_c"])
        bench.add_temperatures([m], [sample(t, temp=50.0 + t) for t in range(30)])
        self.assertEqual((m["temp_start_c"], m["temp_end_c"], m["t_start_s"], m["t_end_s"]), (53.0, 70.0, 3.1, 20.2))
        self.assertEqual(m["temps_c"], {"A": 52.0, "B": 62.0}, "median of the samples from second 4 to 20")
        short = {"t_start_s": 5.2, "t_end_s": 5.4}
        bench.add_temperatures([short], [sample(t, temp=50.0 + t) for t in range(30)])
        self.assertEqual(short["temps_c"], {"A": 45.0, "B": 55.0}, "no sample within this answer, so the nearest one")
        ago = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(m["started_utc"])
        self.assertAlmostEqual(ago.total_seconds(), 36.9, delta=1)

    def test_steady_fall_is_reported(self):
        def warnings(speeds):
            reps = [{"prompt": p, "phase": "measured", "gen_tps": v * s, "prompt_tps": 100 * s} for v in speeds for p, s in (("a", 1), ("b", 3))]
            rec = {"config": {"engine": "llama-server"}, "repetitions": reps, "results": {}, "warnings": []}
            bench.check_drift(rec)
            self.assertEqual(len(rec["drift"]["gen_tps"]["all prompts"]), len(speeds))
            return rec["warnings"]
        self.assertEqual(len(warnings([5.7, 5.4, 5.0, 4.6, 4.3])), 1)
        for steady in ([5.7, 5.6, 5.7, 5.6, 5.7], [5.0, 5.7, 5.6, 5.5, 5.4], [5.00, 4.99, 4.98, 4.97, 4.96]):
            self.assertEqual(warnings(steady), [], steady)

    def test_steady_fall_is_seen_when_every_prompt_is_asked_once(self):
        def check(speeds, **config):  # blocks of the five types, each with another prompt
            reps = [{"prompt": p, "phase": "measured", "gen_tps": speeds[i // 5] * (1 + i % 5), "prompt_tps": 100 * (1 + i % 3)}
                    for i, p in enumerate(STANDARD)]
            rec = {"config": {**bench.FIELDS, "engine": "llama-server", **config}, "repetitions": reps, "results": {}, "warnings": []}
            bench.check_drift(rec)
            return rec
        rec = check([5.7, 5.3, 4.8, 4.3])
        self.assertEqual((len(rec["warnings"]), len(rec["drift"]["gen_tps"]["all prompts"])), (1, 4))
        self.assertNotIn("prompt_tps", rec["drift"], "reading speed depends on the length of each prompt")
        self.assertEqual(check([5.0, 5.1, 5.0, 5.1])["warnings"], [])
        self.assertEqual(check([5.7, 5.3, 4.8, 4.3], draft_model="d")["drift"], {}, "with drafting, speed depends on the prompt")

    def test_fall_within_one_llama_bench_test(self):
        rec = {"config": {"engine": "llama-bench"}, "warnings": [], "repetitions": [], "results": {
            "pp512": {"samples_tps": [100, 101, 100, 99, 100], "prompt_tps": {"n": 5}, "gen_tps": None},
            "tg128": {"samples_tps": [10, 9, 8, 7, 6], "prompt_tps": None, "gen_tps": {"n": 5}}}}
        bench.check_drift(rec)
        self.assertEqual(len(rec["warnings"]), 1)
        self.assertIn("tg128", rec["warnings"][0])

    def test_clock_summary_ignores_idle_cores(self):
        rows = [sample(0, 2000), sample(1, 3000), sample(2, 400, cores=0.1)]
        self.assertEqual(bench.loaded_clocks(rows), {"P": 2500})

    def test_live_sampler(self):
        s = winsys.Sampler(SimpleNamespace(track=lambda: None), interval=0.2, gpu=SimpleNamespace(read=lambda: {"gpu_mhz": 7}))
        s.start()
        end = time.time() + 60  # a busy or slowed laptop needs longer
        while len(s.rows) < 4 and not s.errors and time.time() < end:
            time.sleep(0.2)
        s.stop()
        self.assertEqual(s.errors, [])
        self.assertGreaterEqual(len(s.rows), 4)
        self.assertGreater(s.rows[-1]["loaded_mhz"], 100)
        self.assertEqual(s.rows[-1]["gpu_mhz"], 7)
        self.assertGreater(s.cost["ms_per_sample"], 0)

    def test_live_gpu_sensors(self):
        sensors, end = gpu_sensors.GpuSensors(), time.time() + 30
        self.addCleanup(sensors.close)
        while "gpu_busy_pct" not in sensors.read() and time.time() < end:
            time.sleep(0.2)
        r = sensors.read()
        self.assertGreater(r["package_w"], 0.5, sensors.problems)
        self.assertGreaterEqual(r["gpu_mhz"], 0)
        self.assertIsInstance(r["gpu_limited_by"], list)

    def test_power_events_hold_no_names(self):
        text = json.dumps(winsys.power_events(dt.datetime(2026, 12, 24, tzinfo=dt.timezone.utc)))
        for secret in (os.environ.get("COMPUTERNAME") or "?", "S-1-5-"):
            self.assertNotIn(secret, text)


# ---------------------------------------------------------------- comparing two runs

def record(name, order, gen=10.0, prompt=100.0, kind="standard", status="ok", scatter=0.01, temp=50.0, session="s", **over):
    """A finished run as the harness saves it: five repetitions of three prompts around the given speeds."""
    speeds = gen if isinstance(gen, dict) else dict.fromkeys(("code", "factual", "summary"), gen)
    reps = [{"prompt": p, "phase": "measured", "number": i, "gen_tps": v * (1 + scatter * (i - 3)), "prompt_tps": prompt * (1 + scatter * (i - 3)),
             "ttft_ms": 1e4 / v, "gen_tokens": 50, "prompt_sha256": f"{p}{i}", "output_sha256": f"{p}{i}", "t_end_s": 30.0 * i,
             "idle_before_s": 5.0, "first_quarter_tps": v, "last_quarter_tps": v / 2}
            for i in range(1, 6) for p, v in speeds.items()]
    return {"run_id": f"20261224T00{order:02}00Z_{name}{'_headline' * (kind == 'headline')}_abcd", "session": session, "status": status,
            "error": None if status == "ok" else "broken", "purpose": "benchmark", "kind": kind, "final": False, "order": "interleaved",
            "config": {"name": name, "engine": "llama-server", "args": [name]}, "model": {"file": "m.gguf", "sha256": "m"}, "draft_model": None,
            "engine_version": "v", "harness_sha256": {}, "conditions_before": {}, "start": {"thermal_c": {"A": temp, "B": 40}, "warm": temp > 52},
            "repetitions": reps, "results": {}, "samples": [], **over}


class Comparing(Folder):
    def compare(self, records, quality_passed=None, other="b", exam_wrong=None, baseline="a", **options):
        """exam_wrong: B has taken the exam, with so many wrong answers. One is allowed, and with two a second exam decides."""
        self.raw = self.dir / "raw"
        self.raw.mkdir(exist_ok=True)
        for r in records:
            (self.raw / f"{r['run_id']}.json").write_text(json.dumps(r), encoding="utf-8")
        if quality_passed is not None:
            self.checked(record("b", 50), "quality", {"passed": quality_passed})
        if exam_wrong is not None:
            self.examined(51, exam_wrong)
        c = compare.compare(self.raw, baseline, other, **options)
        self.report = compare.report(c)
        return c

    def checked(self, run, kind, result):
        """Saves a finished check of this setup and returns its record."""
        run = {**run, "run_id": run["run_id"].replace("_abcd", f"_{kind}_abcd"), kind: result}
        (self.raw / f"{run['run_id']}.json").write_text(json.dumps(run), encoding="utf-8")
        return run

    def examined(self, order, wrong, name=exam.FIRST, first=None):
        """Saves an exam of B with so many wrong answers and returns its record. The two references had none."""
        answers = taken(wrong=list(QUESTIONS)[:wrong])
        return self.checked(record("b", order, results=answers["results"]), "exam", {"name": name, **exam.judge(answers, taken(), taken(), first)})

    def rounds(self, a=10.0, b=20.0, n=3, **options):
        return [record("a" if i % 2 == 0 else "b", i, a if i % 2 == 0 else b, **options) for i in range(2 * n + 1)]

    def session(self, plan):
        """Runs like "abc aBc a": a is the baseline at 10 tok/s, everything else runs at 20, and a capital letter has failed."""
        shutil.rmtree(self.dir / "raw", ignore_errors=True)
        return [record(x.lower(), i, 10.0 if x in "aA" else 20.0, status="ok" if x.islower() else "failed")
                for i, x in enumerate(plan.replace(" ", ""))]

    def verdict(self, records, metric="gen_tps"):
        return self.compare(records)["metrics"][metric]["verdict"]

    def test_confirmed_gain_needs_a_passed_quality_check(self):
        c = self.compare(self.rounds())
        self.assertEqual((c["rounds"], c["metrics"]["gen_tps"]["verdict"], round(c["metrics"]["gen_tps"]["ratio"], 6)), (3, "faster", 2.0))
        self.assertEqual(c["metrics"]["prompt_tps"]["verdict"], "no effect", "reading and writing are judged separately")
        self.assertIn('not "Helped" yet', self.report)
        self.compare([], quality_passed=True)
        self.assertIn("Helped (confirmed", self.report)
        self.compare([], quality_passed=False)
        self.assertIn("failed the quality check", self.report)

    def test_the_final_confirmation_needs_a_passed_exam(self):
        self.compare(self.rounds(final=True), quality_passed=True)
        self.assertIn('Verdict: confirmed faster, but not "Helped" yet: no passed exam for this run', self.report)
        self.assertIn("Exam of B: not taken yet. Until the setup has passed, nothing may be published as checked for quality. The final confirmation "
                      "needs it: exam server-default server-cpu b\n", self.report)
        self.compare([], exam_wrong=1)
        self.assertIn("Verdict: Helped (confirmed, exam passed)", self.report)
        self.assertIn(f"Exam of B: PASSED: 1 of {len(QUESTIONS)} counted questions wrong, up to 1 allowed", self.report)
        self.assertIn("(20261224T005100Z_b_exam_abcd)\n", self.report)
        self.compare([], quality_passed=False)
        self.assertIn("Verdict: Worse, because it failed the quality check", self.report)

    def test_a_failed_exam_always_counts_and_the_first_one_decides(self):
        self.compare(self.rounds(), quality_passed=True)
        self.assertIn("Exam of B: not taken yet. Until the setup has passed, nothing may be published as checked for quality\n", self.report)
        self.compare([], exam_wrong=3)
        self.assertIn("Verdict: Worse, because it failed the exam", self.report)
        self.examined(52, 0)
        self.compare([])
        self.assertIn("Verdict: Worse, because it failed the exam", self.report, "a better second try does not help")
        self.compare([], quality_passed=False)
        self.assertIn("Verdict: Worse, because it failed the quality check and the exam", self.report)

    def test_after_a_narrow_fail_only_a_passed_second_exam_will_do(self):
        self.compare(self.rounds(), quality_passed=True)
        first, still_open = self.examined(51, 2), 'Verdict: confirmed faster, but not "Helped" yet: no passed exam for this run'
        self.compare([])
        self.assertIn(still_open, self.report, "also while tuning, although the ten questions went well")
        self.assertIn("Exam of B: NOT PASSED YET: 2 of 48 counted questions wrong", self.report)
        self.examined(52, 0)
        self.compare([])
        self.assertIn(still_open, self.report, "the same exam once more does not help")
        for wrong, verdict, text in ((0, "Helped (confirmed, exam passed)", "PASSED: 0 of 48 counted questions of the second exam wrong, up to 0 allowed"),
                                     (1, "Worse, because it failed the exam", "FAILED: 1 of 48 counted questions of the second exam wrong, up to 0 allowed")):
            self.examined(53, wrong, exam.SECOND, first)
            self.examined(54, 1 - wrong, exam.SECOND, first)  # comes too late to count
            self.compare([])
            self.assertIn(f"Verdict: {verdict}", self.report)
            self.assertIn(f"Exam of B: {text}", self.report)
        with mock.patch.object(exam, "MIN_COUNTED", 49):
            self.examined(53, 0, exam.SECOND, first)
        self.compare([])
        self.assertIn(still_open, self.report, "a second exam without a verdict is no pass")

    def test_every_wrong_answer_in_an_exam_is_shown_with_its_near_tie_check(self):
        self.compare(self.rounds(), quality_passed=True)
        done, (one, two) = self.examined(51, 2), list(QUESTIONS)[:2]
        self.compare([])
        for q in (one, two):
            self.assertIn(f"  exam/{q}: no list found | near-tie check missing: ties server-default b --exam\n", self.report)
        found = {"position": 3, "gap_points": 0.4, "plain_word": "x", "other_word": "y", "between_these_two": True}
        self.checked(record(exam.GPU, 52, results={f"exam/{one}": found, f"exam/{two}": {**found, "between_these_two": False}}), "ties",
                     {"other": "b", "runs": ["g", done["run_id"]], "exam": exam.FIRST, "summary": "S"})
        self.compare([])
        text = "no list found | first difference at token 3: 'x' or 'y', the two likeliest are 0.4 points apart"
        self.assertIn(f"\n  exam/{one}: {text}\n  exam/{two}: {text}, BUT THE DIFFERENCE IS NOT BETWEEN THESE TWO\n  A small distance between the two "
                      "likeliest words explains a mistake, but it never changes the verdict\nNear-tie check: no result yet", self.report)
        self.assertIn('not "Helped" yet', self.report, "explained, but still wrong")

    def test_a_check_counts_only_for_the_same_setup(self):
        self.compare(self.rounds(), quality_passed=True, exam_wrong=0)
        self.assertIn("Helped (confirmed", self.report)
        for change in ({"config": {"name": "b", "engine": "llama-server", "args": ["b", "-x"]}}, {"model": {"file": "n.gguf", "sha256": "n"}},
                       {"draft_model": {"file": "d.gguf", "sha256": "d"}}, {"config": {"name": "b", "engine": "llama-server", "args": ["b"], "env": {"GGML_X": "1"}}}):
            self.compare([{**r, **change} if r["config"]["name"] == "b" else r for r in self.rounds()])
            self.assertIn('not "Helped" yet', self.report, change)
            self.assertIn("Exam of B: not taken yet", self.report, change)

    def test_slower(self):
        self.assertEqual(self.verdict(self.rounds(b=5.0)), "slower")

    def test_no_effect_names_the_smallest_gain_it_could_have_shown(self):
        # Every run of A holds 9.8 to 10.2 tok/s, and B the same. So B would have to be 10.2 / 9.8 faster to lie above all of A.
        c = self.compare(self.rounds(b=10.0))
        writing = c["metrics"]["gen_tps"]
        self.assertEqual((writing["verdict"], [r["verdict"] for r in writing["rows"]]), ("no effect", ["no effect"] * 3))
        self.assertEqual({round(x["smallest"], 4) for x in [writing, *writing["rows"]]}, {1.0408})
        self.assertIn("Verdict: No effect, smallest gain it could confirm: 4.1%", self.report)
        self.assertEqual(self.report.count("could confirm: 4.1%"), 8, "both metrics: three prompts and the overall line")
        # Runs of A that are 6% apart: a smaller gain than that is never confirmed, however clean the answers are.
        speeds = [10.0, 10.1, 10.6, 10.1, 10.3, 10.1, 10.0]
        c = self.compare([record("a" if i % 2 == 0 else "b", i, v, scatter=0.0) for i, v in enumerate(speeds)])
        self.assertEqual(c["metrics"]["gen_tps"]["verdict"], "no effect")
        self.assertGreater(c["metrics"]["gen_tps"]["smallest"], 1.059)

    def test_the_smallest_gain_would_really_be_confirmed(self):
        speeds, b = [10.0, 10.0, 10.3, 9.8, 10.1, 10.2, 9.9], [1, 3, 5]
        def judged(factor):
            c = self.compare([record("ab"[i % 2], i, v * (factor if i in b else 1), scatter=0.0) for i, v in enumerate(speeds)])
            return c["metrics"]["gen_tps"]
        smallest, now = judged(1)["smallest"], judged(1)["ratio"]
        self.assertEqual(judged(smallest / now * 1.001)["verdict"], "faster")
        self.assertNotEqual(judged(smallest / now * 0.999)["verdict"], "faster")

    def test_overlapping_ranges_are_inconclusive(self):
        self.assertEqual(self.verdict(self.rounds(b=10.5, scatter=0.05)), "inconclusive")

    def test_gap_must_exceed_the_baseline_noise(self):
        # Identical runs of A differ by 4%; B is 3% above the best of them.
        speeds = [10.0, 10.72, 10.4, 10.72, 10.2, 10.72, 10.0]
        c = self.compare([record("a" if i % 2 == 0 else "b", i, v, scatter=0.0) for i, v in enumerate(speeds)])
        self.assertEqual(c["metrics"]["gen_tps"]["verdict"], "faster")
        speeds = [10.0, 10.41, 10.4, 10.41, 10.2, 10.41, 10.0]
        c = self.compare([record("a" if i % 2 == 0 else "b", i, v, scatter=0.0) for i, v in enumerate(speeds)])
        self.assertNotEqual(c["metrics"]["gen_tps"]["verdict"], "faster")

    def test_one_round_is_indicative_only(self):
        self.assertEqual(self.verdict(self.rounds(b=10.5, n=1)), "indicative")
        self.assertIn("Verdict: One round, indicative only, and inconclusive under 10%", self.report)
        self.assertEqual(self.verdict(self.rounds(b=20.0, n=1)), "indicative")
        self.assertRegex(self.report, r"Verdict: One round, indicative only \| baseline \+0.0% from its first to its last run\n")
        self.assertEqual(self.verdict(self.rounds(b=20.0, n=2)), "inconclusive")

    def moved(self, b, last):
        """A at 10, 10, 10 and finally at another speed, against B."""
        records = self.rounds(b=b, scatter=0.0)
        records[-1] = record("a", 6, last, scatter=0.0)
        return self.compare(records)["metrics"]["gen_tps"]

    def test_moved_baseline_is_reported_and_has_to_be_exceeded(self):
        r = self.moved(12.0, 9.0)
        self.assertEqual((r["verdict"], round(r["ratio"], 6)), ("faster", 1.2))
        self.assertIn("no passed quality check for this run | baseline -10.0% from its first to its last run\n", self.report)
        self.assertEqual(self.moved(11.0, 9.0)["verdict"], "no effect", "10% faster, but runs of A were 11% apart")
        self.assertIn("smallest gain it could confirm: 11.1% | baseline -10.0% from", self.report)
        self.assertNotIn("UNSTABLE", self.report)

    def test_large_gains_are_measured_against_the_fastest_baseline_run(self):
        r = self.moved(20.0, 9.0)
        self.assertEqual((r["verdict"], round(r["ratio"], 6)), ("faster", 2.0))
        r = self.moved(20.0, 11.9)
        self.assertEqual((r["verdict"], round(r["ratio"], 3), round(r["against"]["usual"], 3)), ("faster", 1.681, 2.0))
        self.assertIn("B is compared with the fastest run of A, 20261224T000600Z_a_abcd. Against A's usual speed: 2.00x", self.report)
        r = self.moved(17.0, 11.9)
        self.assertEqual((r["verdict"], round(r["ratio"], 3)), ("faster", 1.429), "never the more flattering of the two")
        self.assertIn("Overall 1.43x", self.report)
        r = self.moved(14.9, 11.9)
        self.assertEqual((r["verdict"], round(r["ratio"], 6)), ("faster", 1.49))
        self.assertIn("Against the fastest run of A, 20261224T000600Z_a_abcd: 1.25x", self.report)

    def test_very_uneven_baseline_is_labelled_whatever_the_verdict(self):
        for b, last, word in ((30.0, 12.5, "faster"), (12.0, 12.5, "no effect"), (30.0, 7.9, "faster")):
            r = self.moved(b, last)
            self.assertEqual((r["verdict"], r["unstable"]), (word, True), "a label, not another verdict")
            self.assertRegex(self.report, r"Verdict: .* apart: UNSTABLE, REPEAT BEFORE RELYING ON IT\n")
        records = self.rounds()
        records[2] = record("a", 2, 7.0)  # only in the middle: first and last run agree
        r = self.compare(records)["metrics"]["gen_tps"]
        self.assertEqual((round(r["drift"], 6), r["unstable"]), (0, True))
        self.assertFalse(self.moved(12.0, 11.9)["unstable"])
        self.assertRegex(self.report, r"\n  code .*x   19\.0%  faster\n")
        self.assertIsNone(self.compare(self.rounds(n=1, session="t")[:2])["metrics"]["gen_tps"]["drift"])
        self.assertIn("| the baseline ran only once\n", self.report)
        self.assertRegex(self.report, r"\n  code .*x       \?  indicative\n", "one run says nothing about the noise")

    def test_the_verdict_for_scripts_of_earlier_sessions(self):
        for passed, text in ((True, "Helped (confirmed, quality check passed)"), (False, "Worse, because it failed the quality check"),
                             (None, 'confirmed faster, but not "Helped" yet: no passed quality check for this run')):
            self.assertEqual(compare.ledger("faster", "", passed), text)
            self.assertEqual(compare.ledger("faster", "", (passed, "quality check")), text)

    def test_the_rule_that_was_dropped(self):
        # simulate_rules.py judges the same sessions by the old rule and by the present one.
        out = simulate_rules.judged(gain=1.3, between=0.0475, shared=True, sessions=40, seed=1)
        self.assertEqual((out["old"]["false loss"], out["new"]["false loss"], out["new"]["discarded"]), (0, 0, 0))
        self.assertGreater(out["new"]["confirmed"], out["old"]["confirmed"])
        self.assertGreater(out["old"]["discarded"], 0.2)

    def test_every_type_and_both_kinds_of_prompts_are_shown(self):
        a, gain = dict.fromkeys(STANDARD, 10.0), {"code": 3.0, "factual": 1.5, "summary": 1.4, "creative": 1.2, "reasoning": 2.5}
        b = {p: 10 * gain[compare.type_of(p)] * (1 if p in FIVE else 1.1) for p in STANDARD}
        c = self.compare([record("a" if i % 2 == 0 else "b", i, a if i % 2 == 0 else b) for i in range(7)])
        shown = {k: (g["n"], round(g["ratio"], 3)) for k, g in c["metrics"]["gen_tps"]["groups"].items()}
        self.assertEqual(shown, {"type code": (4, 3.3), "type factual": (4, 1.65), "type summary": (4, 1.54), "type creative": (4, 1.32),
                                 "type reasoning": (4, 2.75), "own prompts": (5, 1.5), "public prompts": (15, 1.65), "all prompts": (20, 1.65)})
        self.assertEqual(round(c["metrics"]["gen_tps"]["ratio"], 6), 1.65, "each prompt counts once")
        for text in ("type code", "own prompts", "public prompts", "median of the 20 speedups of single prompts"):
            self.assertIn(text, self.report)
        table = self.report.split("Writing (generation)")[1]
        self.assertLess(table.index("code-4 "), table.index("factual "), "sorted by type")

    def test_gpu_and_power_side_by_side(self):
        for r in (records := self.rounds())[::2]:
            r.update(gpu={"mhz": 1950, "slow_pct": 10.0}, chip_power_w={"median": 22.0})
        self.compare(records)
        self.assertIn("GPU while busy: A 1950 MHz, slower than normal 10% of the time | B not measured", self.report)
        self.assertIn("chip power under load: A 22.0 W | B not measured", self.report)

    def test_the_probe_before_every_run_is_shown(self):
        records = self.rounds()
        earlier = self.compare(records)
        self.assertIn("\nnote: probe before each run, ms per pass: A none, none, none, none | B none, none, none\n", self.report)
        names = ", ".join(r["run_id"] for r in [*records[::2], *records[1::2]])
        self.assertIn(f"\nnote: WARNING: no probe before {names}, so nobody knows", self.report)
        for i, r in enumerate(records):
            r["probes"] = [{"pass_ms": ms, "limit_ms": 176} for ms in ([183.5, 175.9] if i == 1 else [177.3] if i == 2 else [174.1])]
        c = self.compare(records)
        self.assertIn("\nnote: probe before each run, ms per pass: A 174.1, 177.3, 174.1, 174.1 | B 175.9 (after 183.5), 174.1, 174.1\n", self.report)
        warnings = [x for x in c["checks"] if x.startswith("WARNING")]
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn(f"WARNING: {records[2]['run_id']} began although its probe took 177.3 ms per pass, normal is up to 176. ", warnings[0])
        self.assertEqual({key for key in c if c[key] != earlier[key]}, {"checks"}, "the figures and the verdict stay as they are")

    def test_every_round_needs_a_baseline_run_of_its_own(self):
        """That one may come right before or right after the run of B, because a list may be in a mirrored order, such as A B C B A."""
        for plan, rounds, left_over in (("aabb", 1, 1), ("aaabbb", 1, 2), ("ab ab ab bba", 4, 1), ("abbba", 2, 1), ("abba", 2, 0), ("abba aba", 3, 0),
                                        ("bababa", 3, 0)):
            c = self.compare(self.session(plan))
            self.assertEqual((c["rounds"], c["metrics"]["gen_tps"]["verdict"]), (rounds, {1: "indicative", 2: "inconclusive"}.get(rounds, "faster")), plan)
            self.assertEqual(self.report.count("adds no round"), left_over, plan)

    def test_the_baseline_opens_every_round_and_the_others_turn_around(self):
        for runs, rounds, again, order in (("abc", 1, 0, "abc"), ("abc", 1, 1, "abca"), ("abc", 2, 1, "abcacba"), ("abc", 3, 1, "abcacbabca"),
                                           ("abc", 4, 1, "abcacbabcacba"), ("abc", 3, 0, "abcacbabc"), ("abc", 1, 2, "abcab"), ("abc", 2, 2, "abcabcab"),
                                           ("abcd", 2, 2, "abcdabdcab"), ("ab", 3, 1, "abababa")):
            self.assertEqual("".join(compare.in_turns(list(runs), rounds, again)), order)
        order = compare.in_turns(list("abc"), 3, 1)
        middle = [statistics.median(n for n, x in enumerate(order) if x == name) for name in "abc"]
        self.assertLessEqual(max(middle) - min(middle), 1, "a laptop that gets steadily slower favours none of them")
        for other in "bc":  # and "compare" finds all rounds in it
            c = self.compare(self.session("".join(order)), other=other)
            self.assertEqual((c["rounds"], c["metrics"]["gen_tps"]["verdict"], c["notes"]), (3, "faster", []), other)

    def test_less_than_3_percent_always_counts_as_noise(self):
        """Baseline runs that agree by luck must not turn a tiny difference into a gain."""
        for b, verdict in ((10.25, "no effect"), (9.75, "no effect"), (10.35, "faster"), (9.65, "slower")):
            writing = self.compare(self.rounds(b=b, scatter=0.0))["metrics"]["gen_tps"]
            self.assertEqual((writing["verdict"], {r["verdict"] for r in writing["rows"]}, writing["noise"]), (verdict, {verdict}, 0), b)
            self.assertEqual(round(writing["smallest"], 6), 1.03)

    def test_five_setups_with_a_failed_and_repeated_run(self):
        plan = "abcde aBcde abcde a ba"
        for other in "bcde":
            c = self.compare(self.session(plan), other=other)
            self.assertEqual((c["rounds"], c["metrics"]["gen_tps"]["verdict"], len(c["a_runs"])), (3, "faster", 5), other)
            skipped = re.findall("skipped, because the harness marked it as failed or invalid: (.*)", self.report)
            self.assertEqual(skipped, ["20261224T000600Z_b_abcd: broken"] if other == "b" else [])
            self.assertNotIn("not rerun", self.report)

    def test_five_setups_with_an_extra_baseline_between_two_rounds(self):
        plan = "abcde a abcde abcde a"
        for other in "bcde":
            c = self.compare(self.session(plan), other=other)
            self.assertEqual((c["rounds"], c["metrics"]["gen_tps"]["verdict"], len(c["a_runs"])), (3, "faster", 5), other)
        # The extra run still counts: for the spread, as the fastest one, and at the end for the drift.
        for i, speed, drift, text in ((5, 8.0, 0.0, "its runs 25.0% apart: UNSTABLE"), (5, 12.0, 0.0, "fastest run of A, 20261224T000500Z_a_abcd"),
                                      (16, 9.0, -0.1, "baseline -10.0% from its first to its last run")):
            (records := self.session(plan))[i] = record("a", i, speed)
            c = self.compare(records, other="c")
            self.assertEqual((c["rounds"], round(c["metrics"]["gen_tps"]["drift"], 6)), (3, drift))
            self.assertIn(text, self.report)

    def test_a_failed_baseline_costs_no_round_if_another_one_is_next_to_it(self):
        for plan, rounds, rerun in (("ab Ab ab a", 3, True), ("ab Ab ab ab a", 4, True), ("ab ab ab A", 3, False), ("ab ab ab Aa", 3, True),
                                    ("ab bA ab a", 3, True), ("ab bA", 1, False)):
            self.assertEqual(self.compare(self.session(plan))["rounds"], rounds, plan)
            self.assertEqual("not rerun at the end" not in self.report, rerun, plan)

    def test_a_stopped_run_blocks_only_the_final_confirmation(self):
        for final, rounds in ((False, 3), (True, 0)):
            for x in (records := self.session("ab aB ab ab a")):
                x.update(final=final, stopped=x["status"] == "failed")
            self.assertEqual(self.compare(records)["rounds"], rounds)
            self.assertEqual("must not rest on an interrupted session" in self.report, final)
            self.assertIn("skipped, because the harness marked it as failed or invalid: 20261224T000300Z_b_abcd", self.report)
        for x in records:  # failed by itself, for example because the engine crashed
            x["stopped"] = False
        self.assertEqual(self.compare(records)["rounds"], 3)

    def test_a_run_taken_out_by_hand_is_noticed(self):
        records = self.session("ab ab ab ab a")
        with open(self.dir / "summary-standard.csv", "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([("run_id", "session", "status"), *((r["run_id"], r["session"], r["status"]) for r in records)])
        self.assertEqual(self.compare(records)["rounds"], 4)
        path = self.raw / f"{records[3]['run_id']}.json"
        text = path.read_text(encoding="utf-8")
        path.unlink()
        c = self.compare([])
        self.assertEqual((c["rounds"], c["metrics"]["gen_tps"]["verdict"]), (0, "inconclusive"))
        self.assertIn(f"WARNING: {records[3]['run_id']} ended as ok in this session, but its record is gone. Somebody changed that by hand", self.report)
        path.write_text(text.replace('"status": "ok"', '"status": "failed"'), encoding="utf-8")
        self.assertEqual(self.compare([])["rounds"], 0)
        self.assertIn("but its record now says failed", self.report)
        path.write_text(text, encoding="utf-8")
        self.assertEqual(self.compare([])["rounds"], 4)

    def test_runs_of_one_side_with_different_settings_are_a_warning(self):
        records = self.rounds()
        self.compare(records)
        self.assertNotIn("same", self.report.replace("the same laptop", ""))
        records[5]["config"]["args"] = ["b", "-fa", "off"]
        records[4]["harness_sha256"] = {"bench.py": "other"}
        self.compare(records)
        self.assertIn("WARNING: not all runs of B had the same settings", self.report)
        self.assertNotIn("not all runs of A", self.report)
        self.assertIn("WARNING: the harness was not the same in all runs", self.report)

    def test_failed_runs_do_not_count(self):
        records = self.rounds()
        records[3] = record("b", 3, 20.0, status="failed")
        c = self.compare(records)
        self.assertEqual((c["rounds"], c["metrics"]["gen_tps"]["verdict"]), (2, "inconclusive"))

    def test_old_clamped_run_marked_ok_is_not_used(self):
        records = self.rounds()
        records[3]["samples"] = [{"t_s": float(t), "cpu_performance_pct": 37.0, "cpu_load_pct": 80.0} for t in range(60)]
        self.assertEqual(self.compare(records)["rounds"], 2)
        self.assertIn("marked it as failed or invalid: 20261224T000300Z_b_abcd: throttled: working cores ran below", self.report)

    def test_overall_is_the_median_prompt_not_the_best_one(self):
        b = {"code": 30.0, "factual": 10.0, "summary": 10.0}
        c = self.compare([record("a" if i % 2 == 0 else "b", i, 10.0 if i % 2 == 0 else b) for i in range(7)])
        self.assertEqual((round(c["metrics"]["gen_tps"]["ratio"], 6), c["metrics"]["gen_tps"]["verdict"]), (1.0, "no effect"))
        self.assertAlmostEqual(c["metrics"]["gen_tps"]["smallest"], 1.0408, places=3, msg="more than half of the prompts have to gain")
        self.assertEqual([r["verdict"] for r in c["metrics"]["gen_tps"]["rows"]], ["faster", "no effect", "no effect"])

    def test_less_waiting_is_better(self):
        c = self.compare(self.rounds(kind="chat"))
        self.assertEqual((c["metrics"]["ttft_ms"]["verdict"], round(c["metrics"]["ttft_ms"]["ratio"], 6)), ("faster", 2.0))
        self.assertNotIn("gen_tps", c["metrics"])

    def test_start_temperatures(self):
        self.compare(self.rounds())
        self.assertIn("temperature at the start, hotter zone: A 50, 50, 50, 50 C | B 50, 50, 50 C", self.report)
        self.assertNotIn("clearly different temperatures", self.report)
        for r in (records := self.rounds())[1::2]:
            r["start"].update(thermal_c={"A": 60.0, "B": 40.0}, warm=True)
        self.compare(records)
        self.assertIn("clearly different temperatures", self.report)
        self.assertEqual(self.report.count("started warm: 60.0 C"), 3)
        self.assertIn("temperature during the answers: A not recorded | B not recorded", self.report)

    def test_temperatures_during_the_answers(self):
        def at(board_a, board_b):
            records = self.rounds()
            for i, r in enumerate(records):
                for rep in r["repetitions"]:
                    rep["temps_c"] = {"TZS0": 80.0 + i, "TZS1": board_b if i % 2 else board_a}
            self.compare(records)
        at(58.0, 59.9)
        self.assertIn("temperature during the answers: A TZS0 83 C, TZS1 58 C | B TZS0 83 C, TZS1 60 C", self.report)
        self.assertNotIn("TZS1 differed", self.report)
        at(58.0, 60.1)
        self.assertIn("WARNING: TZS1 differed by 2.1 C during the answers", self.report)

    def test_pauses_and_speed_within_an_answer(self):
        self.compare(self.rounds())
        self.assertIn("quarter of an answer: A 10.00 -> 5.00 tok/s, B 20.00 -> 10.00 tok/s", self.report)
        self.assertNotIn("pause", self.report)
        for r in (records := self.rounds())[1::2]:
            for x in r["repetitions"]:
                x["idle_before_s"] = 9.0
        self.compare(records)
        self.assertIn("pause before a request was 5.0 s for A and 9.0 s for B", self.report)

    def test_headline_runs_have_one_figure_per_prompt(self):
        def run(i):
            speed = 20.0 if i % 2 else 10.0
            return record("ab"[i % 2], i, 99.0, kind="headline", results={
                p: {"gen_tps": bench.stats([speed * k]), "answer_tps": bench.stats([speed * k / 2])} for p, k in (("code", 1), ("code-2", 1.1), ("factual", 0.5))})
        c = self.compare([run(i) for i in range(7)], headline=True)
        self.assertEqual({m: (x["verdict"], round(x["ratio"], 6)) for m, x in c["metrics"].items()}, {"gen_tps": ("faster", 2.0), "answer_tps": ("faster", 2.0)})
        self.assertEqual([r["a"][0] for r in c["metrics"]["gen_tps"]["rows"]], [10.0, 11.0, 5.0], "from the results, not from single answers")
        self.assertIn("Headline runs: writing without pauses", self.report)
        with self.assertRaisesRegex(compare.CompareError, "run a b --rounds 3"):
            compare.compare(self.dir / "raw", "a", "b")

    def test_every_warning_of_the_compared_runs_is_shown(self):
        runs = [record("ab"[i % 2], i) for i in range(3)]
        self.compare(runs)
        self.assertIn("\nwarnings of the harness in these runs: none\n", self.report)
        for r, texts in zip(runs, (["CPU was 38.5% busy before the run", "started warm"], ["code measured 1: a silence"], [])):
            r["warnings"] = texts
        self.compare(runs)
        ids = [r["run_id"] for r in runs]
        self.assertIn(f"\nwarnings of the harness in these runs:\n  {ids[0]}: CPU was 38.5% busy before the run\n  {ids[0]}: started warm\n"
                      f"  {ids[1]}: code measured 1: a silence\n", self.report)

    def test_both_sides_of_a_headline_need_the_same_time(self):
        def run(i, minutes, measured):
            r = record("ab"[i % 2], i, kind="headline", headline={"measured_s": 60 * measured}, results={
                p: {"gen_tps": bench.stats([20.0 if i % 2 else 10.0]), "answer_tps": bench.stats([5.0])} for p in ("code", "factual")})
            r["config"]["headline_minutes"] = minutes
            return r
        self.compare([run(i, 160, 171 if i % 2 == 0 else 161) for i in range(3)], headline=True)
        self.assertIn("\nnote: measured without pauses: A 171, 171 minutes | B 161 minutes\n", self.report)
        self.assertNotIn("measured for longer", self.report)
        self.compare([run(i, 160, 180 if i % 2 == 0 else 161) for i in range(3)], headline=True)
        self.assertIn("\nnote: WARNING: one side was measured for longer.", self.report)
        for times, text in (((160, 25, 160), "a 160 minutes, b 25 minutes"), ((25, 160, 160), "a 25 and 160 minutes, b 160 minutes")):
            with self.assertRaisesRegex(compare.CompareError, f"did not all have the same time: {text}"):
                self.compare([run(i, t, t) for i, t in enumerate(times)], headline=True)

    def thinking(self, name, order, speed, cut=()):
        """A run with thinking on. Its answers to the prompts in cut reached the token limit, at the speed of a helper that guesses circles."""
        r = record(f"{name}+thinking", order, {p: 99.0 if p in cut else speed for p in ("code", "factual", "summary")})
        r["config"].update(args=[name], thinking=True, max_tokens=50)
        for x in r["repetitions"]:
            done = x["prompt"] not in cut
            x.update(stop_reason="eos" if done else "limit", thinking_tokens=30 if done else 50, answer_tokens=20 if done else 0,
                     answer_s=500 / x["gen_tps"] if done else None)
        return r

    def test_thinking_on_only_stands_beside_the_main_figure(self):
        both = {"baseline": "a+thinking", "other": "b+thinking"}
        c = self.compare([self.thinking("ab"[i % 2], i, 20.0 if i % 2 else 10.0) for i in range(7)], **both)
        self.assertEqual({m: (x["verdict"], round(x["ratio"], 6)) for m, x in c["metrics"].items()},
                         {"gen_tps": ("faster", 2.0), "prompt_tps": ("no effect", 1.0), "answer_s": ("faster", 2.0)})
        warning, missing = "\nWARNING: the main figure is missing. It needs finished runs of a and b ", " | MAIN FIGURE WITH THINKING OFF IS MISSING\n"
        for text in ("\nThinking on for both sides, at most 50 tokens per answer, thoughts included\n", warning,
                     f"\n  {'code':22}{'30 + 20':>28}{'30 + 20':>28}\n", f"\n  {'median of 3':22}{'30 + 20':>28}{'30 + 20':>28}\n",
                     "\n  answers that reached the limit of 50 tokens, none of which counts: A none | B none\n", "\nBoth checks are taken with thinking off"):
            self.assertIn(text, self.report)
        self.assertEqual(self.report.count(missing), 3, "beside every verdict")
        # Now the same two setups with thinking off, in another session.
        self.compare(self.rounds(session="t"), **both)
        found = ("writing 2.00x, faster (code 2.00x, factual 2.00x, summary 2.00x); reading 1.00x, no effect (code 1.00x, factual 1.00x, summary 1.00x) "
                 "(session t, 3 alternating round(s), tuning prompts)")
        self.assertIn(f"\nMAIN FIGURE, thinking off: {found}. This comparison has thinking on and only stands beside it\n", self.report)
        self.assertEqual(self.report.count(f" | main figure, thinking off: {found}\n"), 3)
        self.compare([])
        self.assertIn("\nWith thinking on, the same two setups: writing 2.00x, faster (code 2.00x", self.report)
        self.assertNotIn("Tokens per finished answer", self.report)
        for r in (records := self.rounds(session="t"))[1::2]:
            r["config"]["args"] = ["b", "-x"]
        self.compare(records, **both)
        self.assertEqual((warning in self.report, self.report.count(missing)), (True, 3), "other flags are another setup")

    def test_answers_cut_off_while_thinking_do_not_count(self):
        both, everything = {"baseline": "a+thinking", "other": "b+thinking"}, ("code", "factual", "summary")
        c = self.compare([self.thinking("ab"[i % 2], i, 20.0 if i % 2 else 10.0, cut=("code",) if i == 3 else ()) for i in range(7)], **both)
        for r in c["metrics"].values():
            self.assertEqual(([x["test"] for x in r["rows"]], r["left_out"]), (["factual", "summary"], ["code"]), "one unfinished run is enough")
        self.assertEqual(round(c["metrics"]["gen_tps"]["ratio"], 6), 2.0)
        for text in ("\nWARNING: only 2 of 3 prompts were finished on both sides. Raise the token limit", ": A none | B code\n", f"\n  {'median of 2':22}"):
            self.assertIn(text, self.report)
        self.assertEqual(self.report.count(" | ONLY 2 OF 3 PROMPTS WERE FINISHED ON BOTH SIDES\n"), 3)
        for config, stop, counts in (({"thinking": True}, "limit", False), ({"thinking": True}, "eos", True), ({}, "limit", True)):
            self.assertEqual(compare.counted(config, {"phase": "measured", "stop_reason": stop}), counts)
        with self.assertRaisesRegex(compare.CompareError, "no answer was finished on both sides"):
            self.compare([self.thinking("ab"[i % 2], i, 20.0, cut=everything) for i in range(7)], **both)

    def test_thinking_on_for_one_side_only_is_refused(self):
        records = [record("a", 0), self.thinking("a", 1, 10.0), record("b", 2), self.thinking("b", 3, 20.0)]
        for a, b, name in (("a", "b+thinking", "b"), ("a+thinking", "b", "a")):
            with self.assertRaisesRegex(compare.CompareError, rf"only {name}\+thinking was thinking"):
                self.compare([r for r in records if r["config"]["name"] in (a, b)], baseline=a, other=b)
            shutil.rmtree(self.raw)

    def test_the_makers_of_a_helper_are_named(self):
        for helper, text in (("DFlux by X", "DFlux by X"), (None, "d.gguf, maker not recorded, see models/MANIFEST.md")):
            self.compare([{**r, "draft_model": {"file": "d.gguf", "sha256": "d", "helper": helper}} if r["config"]["name"] == "b" else r
                          for r in self.rounds()])
            self.assertIn(f"\nhelper of B: {text}\n", self.report)
            self.assertNotIn("helper of A", self.report)

    def own(self, name, order, limit, speed=20.0, dll="d", **config):
        """A run of our own build. limit: the value of its switch, which is off at 8."""
        r = record(name, order, speed, own_build={"dll": "x.dll", "sha256": dll * 64, "switches": {"MAX": limit}, "off": {"MAX": "8"},
                                                  "active": [] if limit == "8" else ["MAX"]})
        r["config"].update({"build": "own", "args": ["-md"], "env": {"MAX": limit}, **config})
        return r

    def official(self, name, order, speed=20.0, args=("-md",)):
        r = record(name, order, speed)
        r["config"].update(build="llama_cpp", args=list(args), env={})
        return r

    def test_total_speedup_of_our_own_build(self):
        def runs(i):  # the official default, the official twin of the control, the control, and the change switched on
            return [self.official("a", i, 10.0, ()), self.official("t", i + 1, 15.0), self.own("c", i + 2, "8", 15.3), self.own("b", i + 3, "16")]
        c = self.compare([*runs(0), *runs(4), *runs(8), self.official("a", 12, 10.0, ())])
        self.assertEqual((c["rounds"], c["metrics"]["gen_tps"]["verdict"]), (3, "faster"))
        named = f"own build, changed code: x.dll {'d' * 16}, active: MAX=16"
        why = "the difference cannot be credited to the patch, because the two sides do not use the same DLL"
        for text in ("changed: MAX: not set -> 16\n", "changed: build: llama_cpp -> own\n", f"B is our {named}\n", f"{why}\n", "control: our build with every change switched off against the official one, t -> c: writing 1.02x, no effect "
                     "(code 1.02x, factual 1.02x, summary 1.02x); reading 1.00x, no effect"):
            self.assertIn(text, self.report)
        self.assertEqual(self.report.count(f"| {named} | {why}"), 2, "beside every verdict")
        self.assertNotIn("no control in this session", self.report)
        self.compare([], other="c")
        self.assertIn("own build, changed code: x.dll dddddddddddddddd, every change switched off | the difference cannot be credited", self.report)

    def test_what_a_change_in_our_own_build_contributes(self):
        self.compare([self.own("ab"[i % 2], i, "8" if i % 2 == 0 else "16", 20.0 + i % 2) for i in range(7)])
        self.assertIn("changed: MAX: off -> 16\nA is our own build", self.report)
        self.assertIn("the difference shows what MAX contributes: same DLL, switched off in A, nothing else differs", self.report)
        self.assertIn("WARNING: no control in this session", self.report)
        control, on = self.own("a", 0, "8"), self.own("b", 1, "16")
        self.assertEqual(compare.credit(control, on), (True, "MAX"))
        for a, b, why in ((self.official("a", 0), on, "do not use the same DLL"), (self.own("a", 0, "8", dll="e"), on, "do not use the same DLL"),
                          (self.own("a", 0, "8", args=[]), on, "other settings differ"), (self.own("a", 0, "32"), on, "MAX is not switched off in A"),
                          (control, self.own("b", 1, "8"), "no switch differs")):
            self.assertEqual((compare.credit(a, b)[0], why in compare.credit(a, b)[1]), (False, True), why)
        rebuilt = {"own_build": {**control["own_build"], "switches": {}, "off": {}}}
        self.assertEqual(compare.own_text(rebuilt), f"own build, unchanged code: x.dll {'d' * 16}")
        several = {"own_build": {**on["own_build"], "files": {"x.dll": "d" * 64, "y/table": "e" * 64}}}
        self.assertEqual(compare.own_text(several), f"own build, changed code: x.dll {'d' * 16}, y/table {'e' * 16}, active: MAX=16")

    def test_only_the_best_setup_without_the_change_shows_a_gain(self):
        """With many guesses, the control is slow. The change makes them bearable, but the best setup without it stays ahead."""
        runs = {"a": lambda i: self.own("a", i, "8", 10.0), "b": lambda i: self.own("b", i, "16", 16.0, to_beat="t"), "t": lambda i: self.official("t", i, 20.0)}
        self.compare([runs[name](i) for i, name in enumerate("tab" * 3 + "ta")])
        found = "writing 0.80x, slower (code 0.80x, factual 0.80x, summary 0.80x); reading 1.00x, no effect (code 1.00x, factual 1.00x, summary 1.00x)"
        self.assertIn(f"MAIN COMPARISON: our build against t, the best setup without the change: {found}. Only this says whether the change is a gain\n"
                      "A is our own build", self.report)
        self.assertEqual(self.report.count(f"| main comparison, against t: {found} | the difference shows what MAX contributes"), 2, "beside every verdict")
        self.checked(self.own("b", 50, "16", to_beat="t"), "quality", {"passed": True})
        self.compare([])
        self.assertIn("Quality check of B: passed", self.report)
        self.assertIn("Verdict: confirmed faster than the control, which shows what the change does, but not that it is a gain | ", self.report)
        self.assertNotIn("Helped", self.report)

    def test_the_main_comparison_is_missing_or_is_this_one(self):
        self.compare([self.own("ab"[i % 2], i, "8" if i % 2 == 0 else "16", to_beat="t") for i in range(7)])
        self.assertIn("WARNING: the main comparison is missing. t, the best setup without the change, has no finished run in this session", self.report)
        self.assertEqual(self.report.count("| MAIN COMPARISON MISSING, against t |"), 2)
        self.checked(self.own("b", 50, "16", to_beat="a"), "quality", {"passed": True})
        self.compare([self.own("b", i, "16", 30.0, to_beat="a") if i % 2 else self.official("a", i) for i in range(7)])
        self.assertIn("MAIN COMPARISON: A is the best setup without the change, so the verdict below says whether the change is a gain", self.report)
        self.assertIn("Verdict: Helped (confirmed, quality check passed)", self.report)
        self.assertEqual(compare.best_without(self.own("b+long", 1, "16", to_beat="t")), "t+long", "with the same variation")
        self.assertIsNone(compare.best_without(self.own("b", 1, "8", to_beat="t")), "the change is switched off")

    def test_what_our_compiler_alone_changes(self):
        self.compare([self.own("b", i, "8") if i % 2 else self.official("a", i) for i in range(7)])
        self.assertIn("control: nothing but the build differs, so the difference shows what our compiler alone has changed", self.report)
        self.assertNotIn("credited", self.report)
        self.assertNotIn("MAX:", self.report, "it is off, as in the official build")
        self.compare(self.rounds())
        self.assertNotIn("own build", self.report)

    def test_tokens_per_round_are_counted_without_a_verdict(self):
        def drafted(sides):
            records = self.rounds()
            for i, r in enumerate(records):
                for x in r["repetitions"] if "ab"[i % 2] in sides else ():
                    x.update(draft_tokens=60, draft_accepted=35 if i % 2 else 25)
            self.compare(records)
        drafted("ab")
        self.assertRegex(self.report, r"code +2\.04 +3\.50 +1\.71x\n")
        self.assertRegex(self.report, r"median of 3 +2\.04 +3\.50 +1\.71x\n")
        drafted("b")
        self.assertIn("Tokens per drafting round of B, the accepted guesses plus one: 3.50 [3.50..3.50], median of 3 prompts", self.report)
        drafted("")
        self.assertNotIn("Tokens per drafting round", self.report)

    def test_an_engine_without_times_is_timed_by_our_clock(self):
        for i, r in enumerate(records := self.rounds()):
            for x in r["repetitions"]:
                x.update(gen_tps_client=1.1 * x["gen_tps"], prompt_tokens=87 + i % 2, **({"gen_tps": None, "prompt_tps": None} if i % 2 else {}))
            r["config"]["engine"], r["chat_memory"] = ("ovms", ["u4"]) if i % 2 else ("llama-server", ["f16"])
        c = self.compare(records)
        self.assertEqual({m: x["verdict"] for m, x in c["metrics"].items()}, {"gen_tps": "faster", "ttft_ms": "faster"})
        self.assertAlmostEqual(c["metrics"]["gen_tps"]["rows"][0]["a"][0], 11.0, msg="the same clock on both sides")
        for text in ("both sides are timed by the harness", "chat memory (KV cache) kept as: f16 -> u4", "different numbers of tokens for the same prompt"):
            self.assertIn(text, self.report)

    def test_what_differs_is_listed(self):
        records = self.rounds()
        for r in records[1::2]:
            r["repetitions"][0]["prompt_sha256"], r["model"] = "other", {"file": "n.gguf", "sha256": "n"}
        self.compare(records)
        for text in ("args: a -> b", "DIFFERENT MODEL FILE", "did not get identical prompts", "identical answer text in 15 of 15"):
            self.assertIn(text, self.report)


# ---------------------------------------------------------------- saving

class Privacy(unittest.TestCase):
    def test_sanitizer(self):
        s = bench.Sanitizer(r"C:\work\proj", {"USERPROFILE": r"C:\Users\Jane Doe", "USERNAME": "jdoe", "COMPUTERNAME": "JANE-PC"})
        for text in (r"C:\work\proj\m.gguf", "C:/work/proj/m.gguf", r"c:\\work\\proj\\m.gguf"):
            self.assertTrue(s(text).startswith("<project>"), text)
        out = s({"a": [r"C:\\Users\\Jane Doe\\x", "host jane-pc user JDOE", "ssh-ed25519 AAAAC3Nz/+x="]})
        for secret in ("Jane", "jane", "JDOE", "AAAAC3"):
            self.assertNotIn(secret, str(out))
        self.assertEqual(s("jdoes adjdoe"), "jdoes adjdoe")


class Saving(Folder):
    def test_a_table_with_other_columns_is_left_alone(self):
        old = self.dir / "summary-load.csv"
        old.write_text("run_id,other\n1,2\n", encoding="utf-8")
        for i in ("a", "b"):
            p = bench.summary_file(self.dir, "load")
            self.assertEqual(p.name, "summary-load-2.csv")
            bench.append_summary(p, [{"run_id": i}], "load")
        with open(p, newline="", encoding="utf-8") as f:
            self.assertEqual([r["run_id"] for r in csv.DictReader(f)], ["a", "b"])
        self.assertEqual(old.read_text(encoding="utf-8"), "run_id,other\n1,2\n")
        self.assertEqual(bench.summary_file(self.dir, "chat").name, "summary-chat.csv")

    def test_a_locked_temporary_file_does_not_end_the_session(self):
        p = self.dir / "engine.log"
        with open(p, "w", encoding="utf-8") as f, contextlib.redirect_stdout(io.StringIO()) as out:
            bench.remove(p, tries=2)
            self.assertIn("could not delete", out.getvalue())
            threading.Timer(0.5, f.close).start()
            bench.remove(p)
        self.assertFalse(p.exists())
        bench.remove(p)  # nothing to do is fine, too

    def test_no_kind_writes_to_the_table_of_the_first_version(self):
        names = [bench.summary_file(self.dir, kind).name for kind in bench.KIND_METRICS]
        self.assertEqual(len(set(names)), len(names))
        self.assertNotIn("summary.csv", names)


class EngineLog(unittest.TestCase):
    LOAD = ("I srv    load_model: loading model 'models/x.gguf'\n"
            "I load_tensors:   CPU_Mapped model buffer size =  1341.34 MiB\nI load_tensors:   CPU_Mapped model buffer size =    61.39 MiB\n"
            "I load_tensors:   CPU_REPACK model buffer size =   100.00 MiB\n")

    def test_buffers_are_added_up(self):
        self.assertEqual(bench.model_buffers(self.LOAD), {"CPU_Mapped": 1402.73, "CPU_REPACK": 100.0})
        draft = "I load_tensors:   CPU_REPACK model buffer size =   900.00 MiB\n"
        self.assertEqual(bench.model_buffers(self.LOAD + draft)["CPU_REPACK"], 1000.0, "main model and draft")
        self.assertEqual(bench.model_buffers((self.LOAD + draft) * 3)["CPU_REPACK"], 1000.0, "restarts are not added")
        self.assertEqual(bench.model_buffers(self.LOAD.split("\n", 1)[1])["CPU_REPACK"], 100.0, "as in llama-bench")

    def test_buffers_of_the_saved_runs_match_the_file_size(self):
        for p in REAL_RAW.glob("*_server-*.engine.log"):
            text = p.read_text(encoding="utf-8")
            first_start = "".join(text.split("load_model: loading model '")[:2])
            size = sum(float(n) * (1024 if unit == "G" else 1) for n, unit in re.findall(r"file size\s+= ([\d.]+) ([GM])iB", first_start))
            found = bench.model_buffers(text)
            if any(name.startswith("OPENVINO") for name in found):  # it turns some weights into 8-bit ones, which need more room than in the file
                self.assertTrue(size < sum(found.values()) < 1.25 * size, (p.name, found, size))
            else:
                self.assertAlmostEqual(sum(found.values()), size, delta=0.01 * size, msg=p.name)

    def test_how_the_chat_memory_is_kept(self):
        line = "I llama_kv_cache: size =  128.00 MiB (  4096 cells,   8 layers,  1/1 seqs), K ({0}):   64.00 MiB, V ({0}):   64.00 MiB\n"
        self.assertEqual(bench.chat_memory(2 * line.format("f16")), ["f16"], "main model and draft alike")
        self.assertEqual(bench.chat_memory(line.format("q8_0") + line.format("f16")), ["q8_0", "f16"])
        self.assertEqual(bench.chat_memory("Model: VLM vision embeddings model\n  KV_CACHE_PRECISION: i8\nModel: LLM with Paged Attention\n"
                                           "  NETWORK_NAME: Model24\n  KV_CACHE_PRECISION: u4\n"), ["u4"])
        self.assertEqual(bench.chat_memory(""), [])

    def test_how_long_windows_took_to_hand_out_the_memory(self):
        main = ("0.00.796.324 I load_tensors: loading model tensors, this can take a while... (load_mode = none)\r\n"
                "0.03.089.421 I load_tensors: offloading output layer to GPU\r\n"
                "0.03.089.430 I load_tensors: offloading 31 repeating layers to GPU\r\n")
        helper = main.replace("0.00.796", "0.07.100").replace("0.03.089", "0.07.200")
        for text, seconds in ((main, 2.293), (main + helper, 2.293),
                              (main.replace("0.00.796.324", "0.59.900.000").replace("0.03.089.421", "1.00.200.000"), 0.3),
                              ("", None), (main.splitlines()[0], None), (re.sub(r"(?m)^\S+ I ", "", main), None)):  # llama-bench has no stamps
            with self.subTest(text=text):
                self.assertEqual(bench.handed_out(text), seconds)

    def test_how_long_the_passes_of_4_tokens_took(self):
        def request(task, at, wrote, last, saved=True):
            """The lines that count, as llama-server b13683 writes them. at: when it came. The last 4 tokens of the prompt took last ms."""
            line = f"I slot create_check: id  0 | task {task} |"
            return (f"{stamp(at)} {line} processing task, is_child = 0\n" + f"{stamp(at + 900)} {line} created context checkpoint 1 of 32\n" * saved
                    + f"{stamp(at + 900 + last + wrote)} {line} prompt eval time =  {900 + last:.2f} ms /    74 tokens (   15.29 ms per token)\n"
                    f"{stamp(at + 900 + last + wrote)} {line}        eval time =  {wrote:.2f} ms /   256 tokens (  174.51 ms per token)\n"
                    f"{stamp(at + 900 + last + wrote)} {line}       total time =  {900 + last + wrote:.2f} ms /    75 tokens\n")

        def stamp(ms):
            return f"{int(ms // 60000)}.{int(ms // 1000 % 60):02}.{int(ms % 1000):03}.000"
        times = [500, 183, 175, 190, 179, 185, 177, 181, 187, 176]  # the first one does not count. Of the others, 1 in 8 is below 176
        text = "0.01.000.000 I srv: hello\n" + "".join(request(3 * i, 50000 + 60000 * i, 44500, ms) for i, ms in enumerate(times))
        self.assertAlmostEqual(bench.last_four(text), 176)
        self.assertAlmostEqual(bench.last_four(text + request(99, 900000, 0, 10, saved=False)), 176, msg="no pass of its own")
        self.assertAlmostEqual(bench.last_four(text + "99.00.000.000 I slot launch_slot_: id  0 | task 101 | processing task\n"), 176, msg="cut off")
        few = "".join(request(3 * i, 50000 + 60000 * i, 44500, 175) for i in range(5))
        self.assertIsNone(bench.last_four(few), "only 4 of them count")
        self.assertIsNone(bench.last_four(re.sub(r"(?m)^\S+ I ", "", text)), "no stamps")

    def test_a_lost_gpu_is_noted(self):
        self.assertEqual(len(bench.log_facts("E ggml_vulkan: device lost on Vulkan0\nsomething else")), 1)


class Processes(unittest.TestCase):
    def test_stop_also_ends_grandchildren(self):
        wait = "import time;time.sleep(60)"
        p = winsys.Proc([PYTHON, "-c", f"import subprocess;subprocess.Popen([{PYTHON!r},'-c','{wait}']);{wait}"], subprocess.DEVNULL, subprocess.DEVNULL,
                        None, None)

        def both():
            """Windows also starts a helper for the console, and that one ends by itself."""
            names = winsys.processes()
            return sum(names[pid][0].lower() == Standin.image for pid in p.pids() if pid in names) == 2
        end = time.time() + 30  # a busy laptop needs longer
        while not both() and time.time() < end:
            time.sleep(0.1)
        self.assertTrue(both())
        self.assertEqual(p.stop(), [])
        self.assertIsNotNone(p.popen.poll())


# ---------------------------------------------------------------- whole runs, with fake_engine.py as the engine

class Standin:
    image = os.path.basename(PYTHON).lower()

    def exe(self, name):
        return FAKE

    def version(self):
        return "version: stand-in (build 13683)"

    def launch(self, cmd):
        super().launch([PYTHON, "-I", "-B", *cmd])


REAL_OTHER_ENGINES = bench.other_engines  # the whole runs replace it
REAL_TIME_PASSES = bench.time_passes  # this one, too


class FakeServer(Standin, bench.LlamaServer):
    pass


class FakeBench(Standin, bench.LlamaBench):
    pass


class FakeOpenVino(Standin, bench.OpenVinoServer):
    pass


class FakeSensors:
    """Healthy readings; a test can change them. Intel's library names a limit even then."""
    values = {"gpu_mhz": 1950, "gpu_allowed_mhz": 2250, "gpu_limited_by": ["current limit"], "gpu_busy_pct": 97.0, "package_w": 20.0,
              "cores_w": 3.0, "gpu_w": 12.0}
    problems, cost = {}, {"pct_of_one_core": 0.2}

    def read(self):
        return dict(self.values)

    def close(self):
        pass


class Lab(Folder):
    """The real configuration, with the stand-in engine, tiny model files and all results in a temporary folder. The state of
    this laptop, such as its lid, its GPU and other engines that are running, must not decide these tests."""

    def setUp(self):
        super().setUp()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        with open(bench.BENCH / "config.toml", "rb") as f:
            raw = tomllib.load(f)
        quick = {"rep_delay_s": 0, "cooldown_limit_s": 0, "start_temp_c": {}, "start_load_pct": 101, "load_timeout_s": 30}
        self.cfg = {**raw, "defaults": {**raw["defaults"], **quick}, "engines": {k: {**self.stand_ins(v), "port": port} for k, v in raw["engines"].items()},
                    "models": {k: {**v, "path": f"{k}.gguf", "sha256": hashlib.sha256(k.encode()).hexdigest()} for k, v in raw["models"].items()},
                    "runs": {k: {**v, **quick, "env": dict(v["env"])} for k, v in CONFIG["runs"].items()}}
        # At full speed, the stand-in finishes an answer in 80 ms, and a busy laptop may hold up the harness for longer. That does no harm
        # except in two cases, so there it writes slowly. OpenVINO's server reports no times, and its speed would be unknown if all pieces
        # arrived at once. And with several chats, the printed times are matched in the order in which the answers end.
        for r in self.cfg["runs"].values():
            if r["engine"] == "ovms" or r["mode"] == "parallel":
                r["env"]["LLAMA_FAKE_TPS"] = "50" if r["engine"] == "ovms" else "100"
        for k in raw["models"]:
            (self.dir / f"{k}.gguf").write_text(k, encoding="utf-8")
        for folder in ("work", "experiments"):
            (self.dir / folder).mkdir()
        for name in bench.PLANS:
            (self.dir / name).write_text(f"{name}, version 1\n", encoding="utf-8")
        self.laptop = dict(OPEN)
        idle = {"power": {"battery_saver": False, "source": "AC"}, "cpu_load_pct": 1.0, "available_mib": 20000.0, "thermal_c": {"A": 50.0}}
        patches = [
            mock.patch.multiple(bench, ROOT=self.dir, RESULTS=self.dir / "results", WORK=self.dir / "work", conditions=lambda: dict(idle),
                                load_config=lambda: self.cfg, ENGINES={"llama-server": FakeServer, "llama-bench": FakeBench, "ovms": FakeOpenVino},
                                GpuSensors=FakeSensors, other_engines=lambda: "", REST_S=0, fill_ram=lambda: 14336,
                                time_passes=lambda cfg, tag: [174.0] * 40),
            mock.patch.object(winsys, "laptop", lambda: {**self.laptop, "changes": list(self.laptop["changes"])}),
            mock.patch.object(winsys, "on_ac", return_value=True), mock.patch.object(winsys, "power_events", return_value=[]),
            mock.patch.object(winsys, "LOW_CLOCK_MHZ", 0)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def stand_ins(self, engine):
        """This engine with the hashes of what the tests use in place of its own_files: the stand-in for every DLL, and a small file for each
        one beside the model."""
        files = {}
        for name in engine.get("own_files", {}):
            path = self.dir / name if "/" in name else FAKE
            if "/" in name:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name, encoding="utf-8")
            files[name] = bench.sha256_file(path)
        return {**engine, "own_files": files} if files else engine

    def run_one(self, name, fault=None, tps=None, **options):
        run = self.cfg["runs"][name]
        run = {**run, "env": {**run["env"], **({"LLAMA_FAKE": fault} if fault else {}), **({"LLAMA_FAKE_TPS": str(tps)} if tps else {})}}
        with contextlib.redirect_stdout(io.StringIO()):
            rec = bench.execute(self.cfg, run, "session", **options)
        self.assertEqual(rec.get("started_pids_left_running", []), [])
        self.assertEqual(list((self.dir / "work").iterdir()), [], "temporary files left behind")
        saved = json.loads(next((self.dir / "results").rglob(f"{rec['run_id']}.json")).read_text(encoding="utf-8"))
        self.assertEqual(saved["status"], rec["status"])
        return rec

    def ok(self, name, **options):
        rec = self.run_one(name, **options)
        self.assertEqual((rec["status"], rec["error"]), ("ok", None))
        return rec

    def fails(self, name, reason, **options):
        rec = self.run_one(name, **options)
        self.assertEqual(rec["status"], "failed")
        self.assertRegex(rec["error"], reason)
        return rec

    def arrivals(self):
        """A list that gets one entry per answer from now on: when each of its pieces came. How fast the stand-in writes depends on
        what else the laptop is doing. But speed times time gives the tokens that the harness counted, however busy it is."""
        came, real = [], bench.silences
        patch = mock.patch.object(bench, "silences", lambda arrived, drafted: (came.append(arrived), real(arrived, drafted))[1])
        patch.start()
        self.addCleanup(patch.stop)
        return came

    def in_the_middle(self):
        """A function that returns True from one second after the next start of an engine. For something that happens during a run: a
        fixed time after the beginning of the test may come before the run has started, if the laptop is busy."""
        starts, real = [], Standin.launch

        def launch(engine, cmd):
            real(engine, cmd)
            starts.append(time.monotonic())
        patch = mock.patch.object(Standin, "launch", launch)
        patch.start()
        self.addCleanup(patch.stop)
        return lambda: bool(starts) and time.monotonic() > starts[0] + 1

    def main(self, *args):
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.out):
            try:
                return bench.main(list(args))
            except SystemExit as e:
                return e.code

    def summary(self, kind):
        with open(self.dir / "results" / f"summary-{kind}.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))


class RunStandard(Lab):
    def test_prompts_take_turns(self):
        for r in self.cfg["runs"].values():
            r["rep_delay_s"] = 0.3
        came = self.arrivals()
        rec = self.ok("server-default")
        reps = rec["repetitions"]
        # Every length once, so that the engine has compiled everything; then a full answer per type; then all prompts, once each.
        self.assertEqual([r["prompt"] for r in reps], STANDARD[5:] + STANDARD[:5] + STANDARD)
        self.assertEqual([r["phase"] for r in reps], ["warmup"] * 20 + ["measured"] * 20)
        self.assertEqual({r["gen_tokens"] for r in reps[:15]}, {1})
        self.assertEqual(len({r["prompt_sha256"] for r in reps}), 40, "every request is different")
        self.assertEqual([r["number"] for r in reps[20:]], [i * 1000 + 1 for i in range(1, 21)])
        self.assertEqual([r["started_utc"] for r in reps], sorted(r["started_utc"] for r in reps))
        self.assertIsNone(reps[0]["idle_before_s"])
        pauses = [r["idle_before_s"] for r in reps[20:]]  # a busy laptop can only make them longer
        self.assertGreaterEqual(min(pauses), 0.29, "a pause before every answer")
        self.assertLess(statistics.median(pauses), 0.55, "but not two")
        for r in reps[20:]:
            self.assertEqual(len(r["output_token_ids"].split()), 40)
        for r, at in zip(reps[15:], came[15:], strict=True):
            self.assertGreater(min(r["temp_start_c"], r["temp_end_c"]), 10)
            self.assertAlmostEqual(r["gen_tps"], r["printed_gen_tps"], places=1)
            self.assertAlmostEqual(r["first_quarter_tps"] * (at[10] - at[0]), 10, msg="tokens in the first quarter of 40")
            self.assertAlmostEqual(r["last_quarter_tps"] * (at[-1] - at[-11]), 10, msg="and in the last")
        self.assertEqual((rec["order"], rec["kind"], rec["start"]["warm"], rec["config"]["repetitions"]), ("interleaved", "standard", False, 1))
        self.assertEqual(len(rec["drift"]["gen_tps"]["all prompts"]), 4)
        self.assertGreater(rec["sampler_cost"]["ms_per_sample"], 0)
        rows, totals = self.summary("standard"), [*(f"type {t}" for t in FIVE), "own prompts", "public prompts", "all prompts"]
        self.assertEqual([r["test"] for r in rows], STANDARD + totals)
        self.assertEqual([(r["prompts"], r["answers"]) for r in rows], [("1", "1")] * 20 + [("4", "4")] * 5 + [("5", "5"), ("15", "15"), ("20", "20")])
        self.assertAlmostEqual(float(rows[-1]["gen_tps_median"]), statistics.median(r["gen_tps"] for r in reps[20:]), places=2)
        self.assertGreater(float(rows[0]["last_quarter_tps"]), 0)
        if "TZS1" in reps[-1]["temps_c"]:
            self.assertEqual([float(r["tzs1_c"]) for r in rows[:20]], [r["temps_c"]["TZS1"] for r in reps[20:]])
            self.assertEqual(float(rows[-1]["tzs1_c"]), compare.zone_temps(rec)["TZS1"])
        self.assertFalse((self.dir / "results" / "summary.csv").exists())
        # A second configuration gets exactly the same requests in the same order.
        self.assertEqual([r["prompt_sha256"] for r in self.ok("server-cpu")["repetitions"]], [r["prompt_sha256"] for r in reps])

    def test_only_warm_up_differs_between_the_prompt_sets(self):
        self.cfg["runs"]["server-default"]["prompt_set"] = "five"
        reps = self.ok("server-default")["repetitions"]
        self.assertEqual([(r["prompt"], r["phase"]) for r in reps], [(p, "warmup") for p in FIVE] + [(p, "measured") for p in FIVE * 2])

    def test_longer_answers_do_not_lengthen_the_warm_up(self):
        with mock.patch.object(bench, "WARMUP_TOKENS", 7):
            reps = self.ok("server-default")["repetitions"]
        self.assertEqual({r["gen_tokens"] for r in reps[15:20]}, {7})
        self.assertEqual({r["gen_tokens"] for r in reps[20:]}, {40})

    def test_faults_are_caught(self):
        for fault, reason in (("cache", "prompt cache was used: 5"), ("speed", "does not match the printed"), ("die", "^engine exited with code 3: "),
                              ("template", "differ from the model's template")):
            rec = self.fails("server-cpu", reason, fault=fault)
            self.assertEqual(self.summary("standard")[-1]["gen_tps_median"], "", "a failed run has no speeds")
            self.assertEqual(rec["results"], {})
        self.fails("smoke-server-bad", "exited with code 1.*no-such-flag")

    def test_clamped_run_fails(self):
        real = winsys.Counters.read
        with mock.patch.multiple(winsys, LOW_CLOCK_S=2, LOW_CLOCK_MHZ=500), \
                mock.patch.object(winsys.Counters, "read", lambda c: {**real(c), "loaded_mhz": 400, "busy_cores": 16.0}):
            rec = self.fails("server-default", "the processor was throttled", tps=100)
            self.fails("bench-default", "the processor was throttled", tps=100)
        self.assertGreaterEqual(rec["longest_low_clock_s"], 2)
        self.assertEqual(self.summary("standard")[0]["status"], "failed")

    def test_warm_start_is_recorded(self):
        self.cfg["runs"]["smoke-server-draft"]["start_temp_c"] = {"TZS0": -50}
        rec = self.ok("smoke-server-draft")
        self.assertTrue(rec["start"]["warm"])
        self.assertTrue([w for w in rec["warnings"] if w.startswith("started warm: ")], rec["warnings"])
        with open(self.dir / "results" / "smoke" / "summary-standard.csv", newline="", encoding="utf-8") as f:
            self.assertEqual(next(csv.DictReader(f))["started_warm"], "True")

    def test_lost_charger_fails_the_run(self):
        lost = self.in_the_middle()
        with mock.patch.object(winsys, "on_ac", side_effect=lambda: not lost()):
            self.fails("server-default", "^AC power was lost during the run$", tps=50)

    def test_power_plan_reset_is_a_warning(self):
        event = {"time_utc": "x", "event": 12, "meaning": "m", "data": {"ProcessPath": r"C:\Windows\System32\Some.exe"}}
        with mock.patch.object(winsys, "power_events", return_value=[event] * 2):
            rec = self.ok("smoke-server-cpu")
        self.assertIn("the power plan was reset 2 times during the run, by Some.exe", rec["warnings"])


class RunRules(Lab):
    """When a run may start, and what ends it."""

    def test_closed_lid_refuses_real_runs_only(self):
        self.laptop["lid"] = "closed"
        for name in ("server-default", "bench-default"):
            rec = self.fails(name, "refused: the lid is closed")
            self.assertEqual((rec["laptop"]["lid"], rec.get("command")), ("closed", None), "nothing was started")
        self.assertEqual(self.main("quality", "server-cpu", "--reference"), 1)
        rec = self.ok("smoke-server-cpu")
        self.assertIn("the lid is closed", rec["warnings"])
        self.assertEqual(rec["laptop"], {"lid": "closed", "user": "present", "changes": []})
        self.laptop["lid"] = None
        self.assertIn("Windows does not say whether the lid is open", self.ok("smoke-server-cpu")["warnings"])

    def test_closing_the_lid_ends_the_run(self):
        for name in ("server-default", "bench-default"):
            closed = self.in_the_middle()
            with mock.patch.object(winsys, "laptop", lambda: {**OPEN, "changes": []} if not closed() else {
                    "lid": "closed", "user": "away", "changes": [{"time_utc": "t", "lid": "closed"}]}):
                rec = self.fails(name, "the lid was closed during the run", tps=50)
            self.assertEqual((rec["laptop"]["lid"], rec["laptop"]["changes"]), ("open", [{"time_utc": "t", "lid": "closed"}]))
            self.assertEqual(rec["results"], {})
        self.assertEqual({r["gen_tps_median"] for r in self.summary("standard")}, {""})

    def test_held_back_chip_is_a_warning(self):
        weak = {**FakeSensors.values, "gpu_mhz": 200, "gpu_limited_by": ["burst power cap"], "package_w": 8.0}
        with mock.patch.object(FakeSensors, "values", weak):
            rec = self.ok("server-default", tps=200)
        self.assertEqual((rec["gpu"]["limited_by_pct"], rec["chip_power_w"]["median"]), ({"burst power cap": 100.0}, 8.0))
        self.assertIn("the GPU ran below 90% of its normal 1950 MHz in 100% of the time it was busy; usual clock 200 MHz. Limits: burst power cap 100%",
                      rec["warnings"])
        self.assertTrue([w for w in rec["warnings"] if "under load the chip got only 8.0 W (8.0 to 8.0)" in w], rec["warnings"])
        self.assertEqual({(r["gpu_mhz"], r["chip_power_w"], r["user"]) for r in self.summary("standard")}, {("200.0", "8.0", "present")})
        with mock.patch.multiple(FakeSensors, values={}, problems={"graphics library": "gone"}):
            rec = self.ok("server-default", tps=200)
        self.assertIn("no GPU readings: {'graphics library': 'gone'}", rec["warnings"])
        self.assertEqual((rec["gpu"], rec["chip_power_w"]), (None, None))
        self.assertFalse([w for w in self.ok("server-default", tps=200)["warnings"] if "GPU" in w or "chip" in w], "healthy")

    def test_sensors_are_there_before_the_free_ram_is_measured(self):
        order, idle = [], bench.conditions()
        class Sensors(FakeSensors):
            def __init__(self):
                order.append("sensors")
        with mock.patch.multiple(bench, GpuSensors=Sensors, conditions=lambda: order.append("ram") or dict(idle)):
            self.ok("smoke-server-cpu")
        self.assertEqual(order[:2], ["sensors", "ram"])

    def test_another_engine_refuses_the_run(self):
        with mock.patch.object(bench, "other_engines", lambda: "llama-server.exe (pid 7)"):
            self.fails("server-default", r"refused: another engine is running: llama-server.exe \(pid 7\)")

    def test_foreign_engines_are_recognized(self):
        names = ["llama-server.exe", "Llama-Bench.EXE", "ovms.exe", "python.exe", "my-llama-x.exe", "llama.txt"]
        with mock.patch.object(winsys, "processes", lambda: {i: (n, 0, 0.0) for i, n in enumerate(names)}):
            self.assertEqual(REAL_OTHER_ENGINES(), "llama-server.exe (pid 0), Llama-Bench.EXE (pid 1), ovms.exe (pid 2)")
        self.assertIn(os.getpid(), winsys.processes())

    def test_lock_file(self):
        lock = self.dir / bench.LOCK
        lock.parent.mkdir()
        def session(text=None, age=0):
            if text is not None:
                lock.write_text(text, encoding="utf-8")
                os.utime(lock, (time.time() - age,) * 2)
            return self.main("run", "smoke-server-cpu", "--cooldown-limit", "0")
        # In use: a fresh file without a process, or one of any age whose process is alive.
        for text, age in (("Other agent: checks, started 07:00", 60), (f"check.py x, pid {os.getpid()}", 9999), ("", 0)):
            self.assertEqual(session(text, age), 1, text)
            self.assertIn("refused: an engine is in use", self.out.getvalue())
            self.assertEqual(lock.read_text(encoding="utf-8"), text, "a foreign file stays as it is")
        self.assertFalse((self.dir / "results").exists(), "nothing was started, so there is no record")
        with mock.patch.object(bench, "check", side_effect=AssertionError("reads all model files")):
            self.assertEqual(self.main("check"), 1)
            self.assertIn("refused: an engine is in use", self.out.getvalue())
        with mock.patch.object(bench, "other_engines", lambda: "ovms.exe (pid 7)"):
            self.assertEqual(session("Other agent, no process named", 9999), 1, "old, but an engine is still running")
        # Left over: old and without an engine, or its process is gone. The harness removes its own file, also after a failure.
        for text, age in (("Other agent, no process named", 9999), ("check.py x, pid 4294967290", 1)):
            self.assertEqual(session(text, age), 0, self.out.getvalue())
            self.assertIn("which was left over", self.out.getvalue())
            self.assertFalse(lock.exists())
        seen, real = [], FakeServer.start
        with mock.patch.object(FakeServer, "start", lambda e: (seen.append(lock.read_text(encoding="utf-8")), real(e))):
            self.assertEqual(self.main("run", "smoke-server-bad", "smoke-server-cpu", "--cooldown-limit", "0"), 1)
        self.assertRegex(seen[0], rf"^bench.py run smoke-server-bad smoke-server-cpu, started \S+ \S+, pid {os.getpid()}\. In use as long as")
        self.assertEqual((len(set(seen)), lock.exists()), (1, False))

    def test_the_plan_is_saved_as_the_run_saw_it(self):
        plan, copies = self.dir / "experiments" / "PLAN.md", self.dir / "results" / "raw" / "plans"
        self.ok("smoke-server-cpu")
        self.assertFalse(copies.exists(), "a smoke test proves nothing, so it needs no copies")
        first = self.ok("server-default")["plans_sha256"]
        plan.write_text("version 2\n", encoding="utf-8")
        second = self.ok("server-default")["plans_sha256"]
        self.assertEqual((set(first), first["experiments/LEDGER.md"]), (set(bench.PLANS), second["experiments/LEDGER.md"]))
        self.assertNotEqual(first["experiments/PLAN.md"], second["experiments/PLAN.md"])
        saved = {hashlib.sha256(p.read_bytes()).hexdigest() for p in copies.iterdir()}
        self.assertEqual((saved, len(list(copies.iterdir()))), ({*first.values(), *second.values()}, len(bench.PLANS) + 1))
        plan.unlink()
        rec = self.ok("server-default")
        self.assertTrue([w for w in rec["warnings"] if "our predictions is missing" in w])

    def test_openvino_variables_are_recorded(self):
        rec = self.ok("server-openvino-gpu-mtp-n2")
        self.assertEqual(rec["config"]["env"]["GGML_OPENVINO_GPU_HOST_GET_ROWS"], "1")
        self.assertIn("--no-warmup -b 512 -ub 128 --spec-type draft-mtp", " ".join(rec["command"]))

    def test_compile_time_within_an_answer_is_a_warning(self):
        self.cfg["runs"]["server-default"]["env"].update(LLAMA_FAKE="pause", LLAMA_FAKE_ON="[Request 003001]")
        rec = self.ok("server-default", tps=50)
        waits = {f"{r['prompt']} measured {r['number']}": (r["longest_wait_s"], r["usual_wait_s"]) for r in rec["repetitions"] if r["phase"] == "measured"}
        longest, usual = waits["summary measured 3001"]
        self.assertGreater(longest, 1.2, "the stand-in stops for 1.5 s")
        self.assertLess(usual, 0.1, "about 0.02 s at 50 tok/s")
        # On a very busy laptop, another answer may really stop for over a second. Then it gets the warning, too, but no other one does.
        self.assertEqual([w for w in rec["warnings"] if "nothing was written" in w],
                         [f"{answer}: nothing was written for {a:.1f} s in the middle of the answer, against {b:.2f} s usually. "
                          "Was the engine compiling, or another program busy?" for answer, (a, b) in waits.items() if a > max(1, 5 * b)])


class RunFinal(Lab):
    """What a finished setup goes through: headline runs, the near-tie check and the variations."""

    def minutes(self, warmup, measured):
        for settings in (self.cfg["defaults"], *self.cfg["runs"].values()):
            settings.update(headline_warmup_minutes=warmup, headline_minutes=measured)
        self.cfg["variations"]["thinking"]["headline_minutes"] = measured

    def records(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((self.dir / "results" / "raw").glob("*.json"))]

    def test_headline_run(self):
        self.minutes(0.05, 0.2)
        # So fast that some prompts get a second answer on a busy laptop, too. The pause of normal runs is set, because it must not show here.
        self.cfg["runs"]["server-default"]["rep_delay_s"] = 1
        self.cfg["runs"]["server-default"]["env"]["LLAMA_FAKE_TPS"] = "5000"
        self.assertEqual(self.main("headline", "server-default"), 0, self.out.getvalue())
        rec = self.records()[0]
        warm, measured = ([r for r in rec["repetitions"] if r["phase"] == p] for p in ("warmup", "measured"))
        self.assertLess(statistics.median(r["idle_before_s"] for r in measured), 0.3, "no pauses")
        self.assertEqual(([r["prompt"] for r in warm[:20]], {r["gen_tokens"] for r in warm[:20]}), (STANDARD, {1}))
        self.assertGreater(len(warm), 20)
        self.assertEqual({r["gen_tokens"] for r in warm[20:]}, {40})
        self.assertGreater(len(measured), 20, "a second answer to some prompts")
        self.assertEqual([r["prompt"] for r in measured], (STANDARD * len(measured))[:len(measured)], "always the same order")
        self.assertEqual(len({r["prompt_sha256"] for r in rec["repetitions"]}), len(rec["repetitions"]), "no request twice")
        h = rec["headline"]
        self.assertGreaterEqual(h["warmup_s"], 2.9)
        self.assertGreaterEqual(h["measured_s"], 11.9)
        self.assertEqual(h["answers"], len(measured))
        self.assertIsNotNone(h["change_pct"])
        # One figure per prompt: all its tokens divided by all their time.
        self.assertEqual(rec["results"]["code"]["answers"], -(-len(measured) // 20))
        for p in ("code", "reasoning-4"):
            own = [r for r in measured if r["prompt"] == p]
            speed = sum(r["gen_tokens"] - 1 for r in own) / sum(r["gen_ms"] for r in own) * 1e3
            self.assertAlmostEqual(rec["results"][p]["gen_tps"]["median"], speed, delta=0.1)
            whole = sum(r["gen_tokens"] for r in own) / sum(r["wall_ms"] for r in own) * 1e3
            self.assertAlmostEqual(rec["results"][p]["answer_tps"]["median"], whole, delta=0.1)
        rows = self.summary("headline")
        self.assertEqual([r["test"] for r in rows][-3:], ["own prompts", "public prompts", "all prompts"])
        self.assertEqual((rows[-1]["prompts"], rows[-1]["answers"]), ("20", str(len(measured))))
        self.assertEqual(float(rows[0]["measured_s"]), h["measured_s"])
        self.assertIn("minutes without pauses after", self.out.getvalue())

    def test_headline_run_lasts_until_every_prompt_was_answered(self):
        self.minutes(0, 0)
        self.cfg["runs"]["server-cpu"]["env"]["LLAMA_FAKE_TPS"] = "50"  # against 500. On a busy laptop, a delay of 0.3 s turns those into 100
        self.assertEqual(self.main("headline", "server-default", "server-cpu", "--rounds", "3", "--rerun-first"), 0, self.out.getvalue())
        for rec in self.records():
            self.assertEqual([r["prompt"] for r in rec["repetitions"] if r["phase"] == "measured"], STANDARD)
            self.assertIsNone(rec["headline"]["change_pct"], "no prompt had a second answer")
        self.assertEqual(self.main("compare", "server-default", "server-cpu"), 1, "these are no normal runs")
        self.assertEqual(self.main("compare", "server-default", "server-cpu", "--headline"), 0, self.out.getvalue())
        for text in ("Headline runs", "type reasoning", "Whole answers, reading the prompt included", "Verdict: Worse (confirmed slower)"):
            self.assertIn(text, self.out.getvalue())

    def test_headline_with_held_out_prompts(self):
        self.minutes(0, 0)
        self.assertEqual(self.main("headline", "server-default", "--final"), 0, self.out.getvalue())
        self.assertEqual([r["test"] for r in self.summary("headline")][:20], [f"held-out/{p}" for p in STANDARD])
        self.assertNotIn("w0", self.out.getvalue())
        self.assertTrue(self.records()[0]["final"])

    def test_what_has_no_headline(self):
        for name, reason in (("bench-default", "needs a llama-server run"), ("chat-cache-on", "with mode standard"), ("long-default", "prompt set standard"),
                             ("copying-ngram-mod", "prompt set standard"), ("server-default+long", "prompt set standard")):
            self.assertEqual(self.main("headline", name), 2)
            self.assertIn(reason, self.out.getvalue())
        self.assertIn("remembers earlier requests", bench.headline_problem({**CONFIG["runs"]["server-default"], "fresh_server": True}))
        short = bench.smoke_version(CONFIG, CONFIG["runs"]["server-default"])
        self.assertLess(short["headline_warmup_minutes"] + short["headline_minutes"], 2)

    def test_near_ties(self):
        self.cfg["runs"]["server-cpu"]["env"]["LLAMA_FAKE"] = "other-word"
        self.cfg["runs"]["server-split"]["env"]["LLAMA_FAKE"] = "stops"
        names = ("server-default", "server-cpu", "server-split", "server-gpu")
        self.assertEqual(self.main("run", *names, "--set", "short"), 0, self.out.getvalue())
        found = {}
        for other in names[1:]:
            self.assertEqual(self.main("ties", "server-default", other), 0, self.out.getvalue())
            found[other] = self.out.getvalue()
        self.assertIn("factual 1001: first difference at token 21: ' w20' or ' other', the two likeliest are 0.5 points apart\n", found["server-cpu"])
        line = ("5 of 5 answers differ. Where they first do, the plain setup's two likeliest words were 0.5 percentage points apart (median; "
                "most 0.5, in factual 1001), and 5 of 5 differences were between these two words")
        self.assertIn(line, found["server-cpu"])
        self.assertIn("' w20' or '(end)', the two likeliest are 0.5 points apart, BUT THE DIFFERENCE IS NOT BETWEEN THESE TWO", found["server-split"])
        self.assertIn("0 of 5 differences were between these two words", found["server-split"])
        self.assertIn("all 5 answers are identical", found["server-gpu"])
        self.assertEqual(self.main("compare", "server-default", "server-cpu"), 0)
        self.assertIn(f"Near-tie check: {line} (", self.out.getvalue())
        row = self.summary("ties")[0]
        self.assertEqual([row[k] for k in ("other_run", "test", "position", "gap_points", "plain_rank", "other_rank", "between_these_two")],
                         ["server-cpu", "factual 1001", "21", "0.5", "1", "2", "True"])
        # Older records have no token IDs. The texts are then split into tokens by the engine.
        for p in (self.dir / "results" / "raw").glob("*.json"):
            rec = json.loads(p.read_text(encoding="utf-8"))
            for r in rec["repetitions"]:
                r["output_token_ids"] = None
            p.write_text(json.dumps(rec), encoding="utf-8")
        self.assertEqual(self.main("ties", "server-default", "server-cpu"), 0, self.out.getvalue())
        self.assertIn(line, self.out.getvalue())

    def test_what_has_no_near_ties(self):
        self.assertEqual(self.main("ties", "server-default", "server-cpu"), 1)
        self.assertIn("no session has a successful run of both", self.out.getvalue())
        self.assertEqual(self.main("run", "server-cpu", "server-cpu-dflash", "--set", "short"), 0, self.out.getvalue())
        self.assertEqual(self.main("ties", "server-cpu-dflash", "server-cpu"), 1)
        self.assertIn("server-cpu-dflash has to be a plain llama-server run without drafting", self.out.getvalue())
        self.assertEqual(self.main("ties", "server-cpu", "server-cpu-dflash"), 0, self.out.getvalue())
        with mock.patch.object(bench, "tagged", lambda text, number, word="Request": f"{number} {text}"):
            self.assertEqual(self.main("ties", "server-cpu", "server-cpu-dflash"), 1)
        self.assertIn("the prompt has changed since the two runs", self.out.getvalue())

    def test_near_ties_of_held_out_answers_show_no_words(self):
        self.cfg["runs"]["server-cpu"]["env"]["LLAMA_FAKE"] = "other-word"
        self.assertEqual(self.main("run", "server-default", "server-cpu", "--final"), 0, self.out.getvalue())
        self.assertEqual(self.main("ties", "server-default", "server-cpu"), 0, self.out.getvalue())
        self.assertIn("held-out/code: first difference at token 21, the two likeliest are 0.5 points apart", self.out.getvalue())
        self.assertNotRegex(self.out.getvalue(), "w20|' other'")

    def test_variations(self):
        sent, real = [], FakeServer.send
        def send(engine, path, payload, need_text=True):
            sent.append(payload)
            return real(engine, path, payload, need_text)
        def prompts_of(name):
            sent.clear()
            with mock.patch.object(FakeServer, "send", send):
                self.assertEqual(self.main("run", name), 0, self.out.getvalue())
            return self.records()[-1]["repetitions"]
        measured = {}
        for name, answers, prompts in (("thinking", 20, STANDARD), ("random", 20, FIVE), ("long", 5, FIVE)):
            reps = prompts_of(f"server-default+{name}")
            measured[name] = [p for p, r in zip(sent, reps) if r["phase"] == "measured"]
            self.assertEqual((len(sent), len(measured[name])), (len(reps), answers))
            self.assertEqual({r["prompt"] for r in reps}, set(prompts))
        self.assertTrue(all(p["prompt"].endswith("assistant\n<think>\n") and p["temperature"] == 0 for p in measured["thinking"]))
        self.assertEqual({p["n_predict"] for p in measured["thinking"]}, {4096})
        self.assertTrue(all(p["prompt"].endswith("</think>\n\n") for p in [*measured["random"], *measured["long"]]))
        self.assertEqual(len({p["seed"] for p in measured["random"]}), 20, "another seed for every request")
        self.assertEqual({(p["temperature"], p["top_p"], p["top_k"], p["min_p"]) for p in measured["random"]}, {(0.7, 0.8, 20, 0)})
        self.assertEqual({(p["n_predict"], p["seed"]) for p in measured["long"]}, {(1024, 42)})
        self.assertNotIn("top_p", measured["long"][0])
        for name in ("server-default+nonsense", "bench-default+long", "chat-cache-on+long"):
            self.assertEqual(self.main("run", name), 2)
            self.assertIn("unknown run", self.out.getvalue())
        self.assertEqual(self.main("quality", "server-default+random"), 2)
        self.assertIn("belongs to a run without a variation", self.out.getvalue())

    def test_one_round_of_a_variation(self):
        self.assertEqual(self.main("run", "server-default+long", "server-cpu+long", "--rerun-first"), 0, self.out.getvalue())
        self.assertEqual(self.main("compare", "server-default+long", "server-cpu+long"), 0, self.out.getvalue())
        self.assertIn("Verdict: One round, indicative only", self.out.getvalue())
        self.assertEqual({r["run"] for r in self.summary("standard")}, {"server-default+long", "server-cpu+long"})

    def test_thinking_on(self):
        self.cfg["variations"]["thinking"]["max_tokens"] = 100
        self.cfg["runs"]["server-cpu"]["env"].update(LLAMA_FAKE="muse", LLAMA_FAKE_ON="[Request 003001]")  # never stops thinking about "summary"
        names = ("server-default+thinking", "server-cpu+thinking")
        self.assertEqual(self.main("run", *names), 0, self.out.getvalue())
        for text in ("82 tokens (41 thinking + 41 answer), finished after ", "100 tokens (100 thinking + 0 answer), NOT FINISHED", " | 1 NOT FINISHED",
                     "  warning: summary measured 3001: not finished after 100 tokens, so it does not count\n"):
            self.assertIn(text, self.out.getvalue())
        self.assertRegex(self.out.getvalue(), r"finished answer [\d.]+ s \[.*\] \| thinking 41(\.0)? tokens \[41\.\.41\] \| answer 41(\.0)? tokens \[41\.\.41\]")
        rows = {(r["run"], r["test"]): r for r in self.summary("standard")}
        self.assertEqual([(rows[name, test]["answers"], rows[name, test]["unfinished"]) for name in names for test in ("summary", "type summary", "all prompts")],
                         [("1", "0"), ("4", "0"), ("20", "0"), ("0", "1"), ("3", "1"), ("19", "1")])
        self.assertEqual((rows[names[1], "summary"]["gen_tps_median"], rows[names[1], "code"]["answer_tokens_median"]), ("", "41"))
        self.assertEqual(self.main("compare", *names), 0, self.out.getvalue())
        for text in ("at most 100 tokens per answer", "  not in both, left out: summary\n", f"  {'median of 19':22}{'41 + 41':>28}{'41 + 41':>28}\n",
                     "Time to a finished answer, s: median [min..max], lower is better", ": A none | B summary\n", "MAIN FIGURE WITH THINKING OFF IS MISSING"):
            self.assertIn(text, self.out.getvalue())
        self.assertNotIn("PROMPTS WERE FINISHED", self.out.getvalue(), "19 of 20 are enough")
        self.assertEqual(self.main("run", "server-default", "server-cpu"), 0, self.out.getvalue())
        self.assertNotIn("thinking", self.out.getvalue())
        self.assertEqual(self.main("compare", *names), 0, self.out.getvalue())
        self.assertIn("\nMAIN FIGURE, thinking off: writing ", self.out.getvalue())

    def test_headline_with_thinking_on(self):
        self.minutes(0, 0)
        names = ("server-default+thinking", "server-cpu+thinking")
        with mock.patch.object(bench, "WARMUP_TOKENS", 7):
            self.assertEqual(self.main("headline", *names), 0, self.out.getvalue())
        rec = self.records()[0]
        reps, code = rec["repetitions"], rec["results"]["code"]
        self.assertEqual([r["gen_tokens"] for r in reps], [1] * 20 + [7] + [82] * 20, "longer answers do not lengthen the warm-up")
        self.assertEqual({(r["thinking_tokens"], r["answer_tokens"]) for r in reps[21:]}, {(41, 41)})
        self.assertEqual((code["thinking_tokens"]["median"], code["answer_tokens"]["median"], code["unfinished"]), (41, 41, 0))
        self.assertAlmostEqual(code["answer_s"]["median"], reps[21]["wall_ms"] / 1e3, places=2)
        self.assertEqual(self.summary("headline")[-1]["thinking_tokens_median"], "41.0")
        self.assertEqual(self.main("compare", *names, "--headline"), 0, self.out.getvalue())
        for text in ("Time to a finished answer, s", "Whole answers, reading the prompt included", "It needs finished headline runs of server-default and server-cpu "):
            self.assertIn(text, self.out.getvalue())
        # Nobody can add a run with another time to this session, not even one of another setup.
        self.cfg["variations"]["thinking"]["headline_minutes"] = 200
        self.assertEqual(self.main("headline", "server-gpu+thinking", "--session", rec["session"]), 2)
        self.assertIn("server-default+thinking was measured for 0 minutes in session", self.out.getvalue())
        self.assertIn("and server-gpu+thinking would get 200. Both sides need the same time", self.out.getvalue())

    def test_reports_name_the_makers_of_the_helper(self):
        names = ("server-default", "server-igpu-dflux")
        self.assertEqual(self.main("run", *names, "--set", "short"), 0, self.out.getvalue())
        self.assertEqual(self.out.getvalue().count("\n  helper: DFlux by SJTU-DAI-Sys, a group at Shanghai Jiao Tong University (arXiv 2611.33004)"), 1)
        self.assertEqual(self.main("compare", *names), 0, self.out.getvalue())
        self.assertIn("\nhelper of B: DFlux by SJTU-DAI-Sys, ", self.out.getvalue())


class RunModes(Lab):
    def test_a_helper_that_makes_no_guesses_fails_the_run_in_every_mode(self):
        silent = "^the draft model made no guesses in an answer of "
        for mode, more in (("standard", {"prompt_set": "short"}), ("chat", {"prompt_set": "conversation"}), ("load", {"prompt_set": "short"}),
                           ("parallel", {"prompt_set": "parallel", "parallel": 2}), ("answer", {"prompt_set": "answers"})):
            self.cfg["runs"][mode] = {**self.cfg["runs"]["server-igpu-dflash"], "name": mode, "mode": mode, **more}
            tps = 100 if mode == "parallel" else None  # see setUp()
            with self.subTest(mode=mode):
                self.ok(mode, tps=tps)
                self.fails(mode, silent, fault="no-guesses", tps=tps)
        for settings in self.cfg["runs"].values():
            settings.update(headline_warmup_minutes=0, headline_minutes=0)
        for kind, against in (("headline", None), ("quality", None), ("exam", {"name": exam.FIRST, "references": [{"run_id": "r", "exam": {"right": 40}}] * 2})):
            with self.subTest(kind=kind):
                self.fails("server-igpu-dflash", silent, fault="no-guesses", kind=kind, against=against)
        self.cfg["runs"]["ovms-gpu-dflash"]["prompt_set"] = "short"
        for kind in (None, "quality"):  # here, only the log names the guesses
            with self.subTest(engine="ovms", kind=kind):
                self.ok("ovms-gpu-dflash", kind=kind)
                self.fails("ovms-gpu-dflash", silent, fault="no-guesses", kind=kind)
        with mock.patch.object(bench, "DRAFTED_FROM", 1000):  # as if every answer were too short to tell
            self.fails("server-igpu-dflash", "^the draft model made no guesses in the whole run$", fault="no-guesses", kind="quality")
        # Without a draft model, finding nothing to repeat is normal.
        self.assertTrue([w for w in self.ok("copying-ngram-simple", fault="no-guesses")["warnings"] if "nothing was guessed" in w])

    def test_new_server_for_drafting_that_remembers(self):
        # Long answers: a quarter has 20 rounds in 0.4 s. On a busy laptop, many of them may arrive together, but 4 are enough.
        (self.dir / "long.json").write_text(json.dumps({"[Request": " ".join(f"w{i}" for i in range(160))}), encoding="utf-8")
        env = self.cfg["runs"]["copying-ngram-mod"]["env"]
        env.update(LLAMA_FAKE_ANSWERS="long.json", LLAMA_FAKE_TPS="100")
        starts, real = [], FakeServer.start
        with mock.patch.object(FakeServer, "start", lambda e: (starts.append(1), real(e))):
            rec = self.ok("copying-ngram-mod")
        measured = [r for r in rec["repetitions"] if r["phase"] == "measured"]
        self.assertEqual(([r["prompt"] for r in measured], len(starts)), (["copy-edit", "factual"] * 5, 10))
        self.assertTrue(all(r["gen_tokens"] == 1 for r in rec["repetitions"] if r["phase"] == "warmup" and r["prompt"] != "warmup-text"))
        self.assertAlmostEqual(rec["results"]["copy-edit"]["draft_acceptance"], 0.5, delta=0.05)
        self.assertEqual({r["gen_tokens"] for r in measured}, {160})
        whole = [r for r in measured if r["quarter_note"] is None]
        self.assertGreater(len(whole), 5, "a very busy laptop may spoil an answer, but not most of them")
        self.assertAlmostEqual(statistics.median(r["first_quarter_tps"] / r["gen_tps"] for r in whole), 1, delta=0.3)
        del env["LLAMA_FAKE_ANSWERS"], env["LLAMA_FAKE_TPS"]
        env["LLAMA_FAKE_ROUND"] = "10"  # a quarter of the usual 40 tokens is a single round
        rec = self.ok("copying-ngram-mod")
        self.assertIsNone(rec["results"]["copy-edit"]["first_quarter_tps"])
        self.assertEqual([w for w in rec["warnings"] if "start and end" in w],
                         ["no speed for the start and end of 10 answers: a quarter of the answer has under 4 drafting rounds"])

    def test_prefix_cache(self):
        off, on, disk = (self.ok(f"chat-cache-{x}") for x in ("off", "on", "disk"))
        turns = [f"turn-{i}" for i in range(1, 7)]
        self.assertEqual([list(r["results"]) for r in (off, on, disk)], [turns] * 3)
        self.assertEqual({tuple(r["cached_tokens"]) for r in off["results"].values()}, {(0,)})
        for rec in (on, disk):
            self.assertEqual([w for w in rec["warnings"] if "nothing was reused" in w], [])
            self.assertGreater(rec["results"]["turn-6"]["cached_tokens"][0], rec["results"]["turn-2"]["cached_tokens"][0])
        self.assertEqual([r["prompt_sha256"] for r in off["repetitions"]], [r["prompt_sha256"] for r in on["repetitions"]])
        last = disk["repetitions"][-1]
        self.assertAlmostEqual(last["ttft_ms"], last["request_ttft_ms"] + last["restore_ms"])
        self.assertEqual(len(self.summary("chat")), 18)

    def test_parallel_chats(self):
        rec = self.ok("parallel-2")
        self.assertEqual({b["slots_used"] for b in rec["batches"]}, {2})
        r = rec["results"]
        self.assertGreater(r["all chats"]["total_tps"]["median"], r["all chats"]["gen_tps"]["median"])
        self.assertEqual(set(r), {"all chats", *CONFIG["prompt_sets"]["parallel"]})
        self.assertIn("-c 8192 -np 2", " ".join(rec["command"]))
        self.assertEqual({r["chats_at_once"] for r in self.summary("parallel")}, {"2"})

    def test_loading(self):
        r = self.ok("load-cpu-none")["results"]["factual"]
        self.assertEqual((r["load_s"]["n"], r["first_answer_s"]["n"]), (5, 5))
        self.assertGreater(r["first_answer_s"]["median"], r["load_s"]["median"])

    def test_time_to_a_finished_answer(self):
        answers = [[r for r in self.ok(f"thinking-{x}")["repetitions"] if r["phase"] == "measured"] for x in ("on", "off", "512")]
        self.assertEqual([any(r.get("thinking_text") for r in reps) for reps in answers], [True, False, True])
        self.assertEqual([{r["gen_tokens"] for r in reps} for reps in answers], [{80}, {40}, {552}])
        for r in sum(answers, []):  # the engine's own time, which includes the thinking, is a part of the whole wait
            self.assertGreaterEqual(r["answer_s"] * 1e3, r["prompt_ms"] + r["gen_ms"])
        self.cfg["runs"]["thinking-on"]["max_tokens"] = 10
        self.assertIsNone(self.ok("thinking-on")["results"]["factual"]["answer_s"], "a cut-off answer has no finishing time")

    def test_llama_bench(self):
        rec = self.ok("bench-depth", tps=5000)
        self.assertEqual(list(rec["results"])[:4], ["pp512", "tg128", "pp512@d2048", "tg128@d2048"])
        self.assertEqual(len(rec["repetitions"]), 50)
        self.assertTrue(all(r["temp_start_c"] and r["t_end_s"] > r["t_start_s"] for r in rec["repetitions"]))
        self.fails("bench-cpu", "do not match its own average", fault="speed", tps=5000)
        late = self.ok("bench-cpu", fault="late", tps=400)
        self.assertEqual(late["repetitions"], [])
        self.assertIn("times and temperatures of the single repetitions are unknown", late["warnings"])


class RunOtherEngines(Lab):
    def timed_tokens(self, name):
        """Runs this setup. Returns its record, and for each answer how many tokens the harness set against the time from the first to
        the last piece of text."""
        came = self.arrivals()
        rec = self.ok(name)
        return rec, [round(r["gen_tps"] * (at[-1] - at[0]), 3) for r, at in zip(rec["repetitions"], came, strict=True) if r["phase"] == "measured"]

    def test_openvinos_own_server(self):
        rec, timed = self.timed_tokens("ovms-gpu")
        reps = rec["repetitions"][20:]
        self.assertEqual([r["prompt"] for r in reps], STANDARD)
        for r in reps:
            self.assertEqual((r["gen_tokens"], r["prompt_tokens_cached"], r["stop_reason"], r["prompt_tps"], r["gen_tps"]), (40, 0, "stop", None, r["gen_tps_client"]))
        # Its first text comes with the third of 40 tokens, so 37 are timed. If a busy laptop delays the first piece until the next ones
        # are there, those are left out, too, as with a drafting round. So the largest number counts.
        self.assertEqual(max(timed), 37)
        self.assertEqual((rec["chat_memory"], [w for w in rec["warnings"] if "timing" in w]), (["u4"], []))
        row = self.summary("standard")[-1]
        self.assertEqual((row["test"], row["engine"], row["context"], row["prompt_tps_median"]), ("all prompts", "ovms", "as needed", ""))
        self.assertAlmostEqual(float(row["gen_tps_median"]), statistics.median(r["gen_tps"] for r in reps), places=2)
        self.assertEqual([r["prompt_sha256"] for r in rec["repetitions"]], [r["prompt_sha256"] for r in self.ok("server-default")["repetitions"]],
                         "the same requests as for llama-server")
        self.fails("ovms-gpu", "prompt cache was used: 5", fault="cache")
        self.assertEqual(self.main("run", "ovms-gpu", "--set", "long"), 1)
        self.assertIn("the long chats are not built for OpenVINO's own server", self.out.getvalue())
        self.assertIn("there is no tiny model", str(self.main("run", "ovms-gpu", "--smoke")))

    def test_drafting_with_openvinos_own_server(self):
        self.cfg["runs"]["ovms-gpu-mtp-n2"]["env"]["LLAMA_FAKE_ROUND"] = "4"
        rec, timed = self.timed_tokens("ovms-gpu-mtp-n2")
        self.assertEqual({(r["draft_tokens"], r["draft_accepted"]) for r in rec["repetitions"][20:]}, {(40, 20)})
        self.assertEqual((rec["results"]["code"]["tokens_per_round"], rec["totals"]["all prompts"]["tokens_per_round"]), (2.053, 2.053))
        # The first text comes with a whole round, tokens 2 to 5, so 35 of 40 are timed. A busy laptop may join or split rounds in a few answers.
        self.assertEqual(statistics.mode(timed), 35)
        self.assertEqual(rec["draft_model"], rec["model"], "the helper is in the folder of the main model")
        log = next((self.dir / "results" / "raw").glob("*.engine.log")).read_text(encoding="utf-8")
        self.assertEqual(set(re.findall("guesses asked for: (.*)", log)), {"2"})

    def test_comparing_two_engines(self):
        run = ("run", "server-default", "ovms-gpu", "--set", "short")
        self.assertEqual(self.main(*run), 0, self.out.getvalue())
        self.assertEqual(self.main("compare", "server-default", "ovms-gpu"), 0, self.out.getvalue())
        report = self.out.getvalue()
        for text in ("DIFFERENT MODEL FILE", "changed: engine: llama-server -> ovms", "both sides are timed by the harness", "kept as: f16 -> u4",
                     "Time to the first token, ms", "identical answer text in 5 of 5"):
            self.assertIn(text, report)
        for text in ("Reading (prompt processing)", "did not get identical prompts", "different numbers of tokens"):
            self.assertNotIn(text, report)
        self.cfg["runs"]["ovms-gpu"]["env"]["LLAMA_FAKE"] = "template"  # it puts something else around the question
        time.sleep(1)  # sessions are named after the second in which they began
        self.assertEqual(self.main(*run), 0, self.out.getvalue())
        self.assertEqual(self.main("compare", "server-default", "ovms-gpu"), 0, self.out.getvalue())
        self.assertIn("different numbers of tokens for the same prompt", self.out.getvalue())
        self.cfg["runs"]["ovms-gpu"]["env"].clear()
        self.assertEqual(self.main("quality", "server-cpu", "--reference"), 0, self.out.getvalue())
        self.assertEqual(self.main("quality", "ovms-gpu"), 2)
        self.assertIn("--against RUN_ID", self.out.getvalue())
        reference = next((self.dir / "results" / "raw").glob("*_quality-reference_*.json")).stem
        self.assertEqual(self.main("quality", "ovms-gpu", "--against", reference), 0, self.out.getvalue())
        self.assertIn("quality check PASSED: 10 of 10", self.out.getvalue())

    def test_our_own_build(self):
        names = ("server-default", "server-igpu-dflash", "server-own-dflash", "server-own-dflash-n11", "server-own-dflash-n11-16")
        self.assertEqual(self.main("run", *names, "--set", "short"), 0, self.out.getvalue())
        own, off = f"own build, changed code: ggml-vulkan.dll {bench.sha256_file(FAKE)[:16]}", CONFIG["engines"]["own"]["switches"]
        self.assertEqual(self.out.getvalue().count(f"  {own}, every change switched off\n"), 2)
        records = {r["config"]["name"]: r for r in (json.loads(p.read_text(encoding="utf-8")) for p in (self.dir / "results" / "raw").glob("*.json"))}
        self.assertEqual([records[n]["own_build"] for n in names[:2]], [None, None])
        self.assertEqual(records[names[4]]["own_build"], {"dll": "ggml-vulkan.dll", "sha256": bench.sha256_file(FAKE), "active": ["GGML_VK_MMV_MAX_COLS"],
                                                          "switches": {**off, "GGML_VK_MMV_MAX_COLS": "16"}, "off": off})
        for a, b, texts in ((0, 4, (f"B is our {own}, active: GGML_VK_MMV_MAX_COLS=16", "because the two sides do not use the same DLL",
                                    "against the official one, server-igpu-dflash -> server-own-dflash: writing ",
                                    "MAIN COMPARISON: our build against server-igpu-dflash, the best setup without the change: writing ")),
                            (1, 4, ("MAIN COMPARISON: A is the best setup without the change",)),
                            (3, 4, ("the difference shows what GGML_VK_MMV_MAX_COLS contributes: same DLL",)), (2, 4, ("because other settings differ, too",)),
                            (1, 2, ("control: nothing but the build differs",))):
            self.assertEqual(self.main("compare", names[a], names[b]), 0, self.out.getvalue())
            for text in texts:
                self.assertIn(text, self.out.getvalue())
        self.ok("passes-own-16")
        self.assertEqual(self.main("run", "smoke-server-own", "--cooldown-limit", "0"), 0, self.out.getvalue())
        self.assertIn(f"  {own}, active: GGML_VK_MMV_MAX_COLS=16\n", self.out.getvalue())
        self.assertNotIn("does not confirm", self.out.getvalue())
        self.assertIn("the engine's log does not confirm GGML_VK_MMV_MAX_COLS=16, so that change was not active",
                      self.ok("smoke-server-own", fault="old-file")["warnings"], "a smoke run only warns")
        for name in ("passes-own-16", "server-own-dflash-n11-16"):  # a file without the change
            self.fails(name, "the engine's log does not confirm GGML_VK_MMV_MAX_COLS=16, so that change was not active", fault="old-file")
        self.ok("server-own-dflash", fault="old-file")
        official = self.dir / self.cfg["engines"]["llama_cpp"]["dir"] / "ggml-vulkan.dll"
        official.parent.mkdir(parents=True)
        shutil.copy(FAKE, official)
        self.fails("server-own-dflash", "is the official file, not our own build")

    def test_several_files_of_our_own(self):
        """An engine folder with two of our DLLs. One of them reads a file beside the model, which its switch names."""
        off, helper = {"GGML_VK_X": "0", "LLAMA_WORD_TABLE": "0"}, self.cfg["runs"]["server-igpu-dflash"]
        both = self.cfg["engines"]["both"] = self.stand_ins({**self.cfg["engines"]["llama_cpp"], "dir": "engines/both", "switches": off, "own_files": {
            "a.dll": "", "b.dll": "", "side/table.gguf": ""}})
        files, table = both["own_files"], self.dir / "side" / "table.gguf"
        for name, on in (("none", {}), ("x", {"GGML_VK_X": "2"}), ("all", {"GGML_VK_X": "2", "LLAMA_WORD_TABLE": "side/table.gguf"})):
            self.cfg["runs"][name] = {**helper, "name": name, "build": "both", "env": {**helper["env"], **off, **on},
                                      "to_beat": "server-igpu-dflash" if on else None}
        self.assertEqual(self.main("run", "server-igpu-dflash", "none", "x", "all", "--set", "short"), 0, self.out.getvalue())
        named = "own build, changed code: " + ", ".join(f"{name} {found[:16]}" for name, found in files.items())
        for state in ("every change switched off", "active: GGML_VK_X=2", "active: GGML_VK_X=2, LLAMA_WORD_TABLE=side/table.gguf"):
            self.assertIn(f"  {named}, {state}\n", self.out.getvalue())
        for a, b, text in (("x", "all", "the difference shows what LLAMA_WORD_TABLE contributes: same DLL"),
                           ("none", "all", "the difference shows what GGML_VK_X and LLAMA_WORD_TABLE contributes"),
                           ("server-igpu-dflash", "none", "control: nothing but the build differs"),
                           ("server-igpu-dflash", "all", "MAIN COMPARISON: A is the best setup without the change")):
            self.assertEqual(self.main("compare", a, b), 0, self.out.getvalue())
            self.assertIn(text, self.out.getvalue())
        rec = json.loads(next((self.dir / "results" / "raw").glob("*_all_*.json")).read_text(encoding="utf-8"))["own_build"]
        self.assertEqual((rec["files"], rec["dll"]), (files, "a.dll, b.dll, side/table.gguf"))
        self.fails("all", "does not confirm GGML_VK_X=2 and LLAMA_WORD_TABLE=side/table.gguf, so that change was not active", fault="old-file")
        both["proof"] = {"GGML_VK_X": ["X in use"]}  # the log names the switch, but the device has refused the program
        self.fails("x", 'does not confirm GGML_VK_X with "X in use", so that change was not active')
        self.ok("none")
        del both["proof"]
        both["own_files"] = {**files, "b.dll": "0" * 64}
        self.fails("none", "b.dll is not the file that was tested: its hash begins with")
        both["own_files"] = {name: found for name, found in files.items() if name != "side/table.gguf"}
        self.fails("all", "side/table.gguf is not in own_files of config.toml")
        both["own_files"] = files
        table.write_text("another table", encoding="utf-8")
        self.fails("none", "side/table.gguf is not the file that was tested")
        both["own_files"] = {**files, "side/table.gguf": bench.sha256_file(table)}
        self.assertNotEqual(self.ok("none")["own_build"]["sha256"], rec["sha256"], "with another table, it is another build")
        table.unlink()
        self.fails("none", "file not found: side/table.gguf")
        (self.dir / "engines" / "llama.cpp-b13683-vulkan").mkdir(parents=True)
        shutil.copy(FAKE, self.dir / "engines" / "llama.cpp-b13683-vulkan" / "b.dll")
        self.fails("none", "engines/both/b.dll is the official file, not our own build")


class RunTimeLimit(Lab):
    def stuck(self, name, on, fault="loop", **limits):
        self.cfg["runs"][name].update(limits)
        self.cfg["runs"][name]["env"].update(LLAMA_FAKE=fault, LLAMA_FAKE_ON=on)

    def records(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((self.dir / "results" / "raw").glob("*.json"))]

    def test_endless_answer_ends_the_run_but_not_the_session(self):
        self.stuck("server-cpu", "[Request 007001]", request_limit_s=3)
        self.assertEqual(self.main("run", "server-cpu", "server-default"), 1)
        self.assertIn("1 ok, 1 failed", self.out.getvalue())
        bad, good = sorted(self.records(), key=lambda r: r["status"])
        self.assertEqual((bad["config"]["name"], bad["status"], good["status"]), ("server-cpu", "failed", "ok"))
        self.assertRegex(bad["error"], r"^factual-2 measured 7001: timeout, not finished after 3 s, \d+ tokens so far$")
        *before, last = bad["repetitions"]
        self.assertEqual((last["prompt"], last["number"], last["stop_reason"]), ("factual-2", 7001, "timeout"))
        self.assertGreater(last["gen_tokens"], 40)
        self.assertTrue(last["output_text"].startswith("w0 w1 ") and last["output_text"].endswith(" again"))
        self.assertGreater(last["wall_ms"], 2900)
        self.assertLess(last["wall_ms"], 20000, "a busy laptop may need longer to end the engine")
        self.assertNotIn("gen_tps", last)
        self.assertEqual(({r["stop_reason"] for r in before[15:]}, len(before)), ({"eos"}, 26))
        self.assertEqual(bad["started_pids_left_running"], [])
        row, *rest = [r for r in self.summary("standard") if r["run"] == "server-cpu"]
        self.assertEqual((row["status"], row["gen_tps_median"], rest), ("failed", "", []))

    def test_silent_engine_keeps_what_it_wrote(self):
        self.stuck("server-cpu", "[Request 001001]", "silent", request_timeout_s=2)
        rec = self.fails("server-cpu", "^code measured 1001: timeout, no output for 2 s, 3 tokens so far$")
        self.assertEqual((rec["repetitions"][-1]["stop_reason"], rec["repetitions"][-1]["output_text"]), ("timeout", "w0 w1 w2"))

    def test_silent_engine_can_meet_the_total_limit_first(self):
        self.stuck("copying-ngram-mod", "[Request 001001]", "silent", request_limit_s=3)
        self.assertGreater(self.cfg["runs"]["copying-ngram-mod"]["request_timeout_s"], 60)
        rec = self.fails("copying-ngram-mod", r"^copy-edit measured 1001: timeout, not finished after 3 s, 3 tokens so far$")
        self.assertLess(rec["repetitions"][-1]["wall_ms"], 20000, "a blocked connection has to end at once, too")
        self.assertEqual(rec["repetitions"][-1]["output_text"], "w0 w1 w2")

    def test_one_of_several_chats_never_ends(self):
        self.stuck("parallel-2", "[Request 002001]", request_limit_s=6)  # the other three questions take 2 seconds
        rec = self.fails("parallel-2", "^factual measured 2001: timeout")
        reasons = {r["prompt"]: r["stop_reason"] for r in rec["repetitions"] if r["phase"] == "measured"}
        self.assertEqual(reasons.pop("factual"), "timeout")
        self.assertEqual(set(reasons.values()), {"eos"}, "finished chats are kept")

    def test_quality_question_that_never_ends(self):
        self.stuck("server-cpu", "HARBOUR MUSEUM", request_limit_s=3)
        self.assertEqual(self.main("quality", "server-cpu", "--reference"), 1)
        self.assertIn("10-locker-code measured 10: timeout", self.out.getvalue())
        self.assertEqual(sum(r["stop_reason"] == "eos" for r in self.records()[0]["repetitions"]), 9)


class Filling(unittest.TestCase):
    """The program that fills the RAM once. No test fills the real one: the program itself gets only 1 MiB here."""

    def fill(self, free, **outcome):
        program = mock.Mock(**(outcome or {"return_value": SimpleNamespace(returncode=0, stderr="")}))
        with mock.patch.object(winsys, "memory", return_value={"available_mib": free}), mock.patch.object(subprocess, "run", program):
            mib = bench.fill_ram()
        return mib, [call.args[0][-2:] for call in program.call_args_list]

    def test_how_much_is_filled(self):
        program = str(bench.BENCH / "fill_ram.py")
        for free, mib in ((30000.0, 14336), (20000.5, 9760), (10240.0, 0), (1000.0, 0)):
            with self.subTest(free=free):
                self.assertEqual(self.fill(free), (mib, [[program, str(mib)]] if mib else []), "10 GiB stay free for other programs")

    def test_a_fault_while_filling(self):
        for outcome, reason in (({"return_value": SimpleNamespace(returncode=1, stderr="OSError: no room\n")}, "^filling the RAM failed: OSError: no room$"),
                                ({"side_effect": subprocess.TimeoutExpired("x", 120)}, "^filling the RAM took over 2 minutes$")):
            with self.assertRaisesRegex(bench.RunError, reason):
                self.fill(30000.0, **outcome)

    def test_the_program_itself(self):
        r = subprocess.run([sys.executable, "-I", "-B", str(bench.BENCH / "fill_ram.py"), "1"], capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


class RunMemory(Lab):
    """The probe of the memory before every run whose speed counts."""

    def setUp(self):
        super().setUp()
        for run in self.cfg["runs"].values():
            run["cooldown_limit_s"] = 1e-9  # these runs wait for a cool laptop, but not for long
        for name in ("server-default", "server-cpu", "server-gpu", "server-igpu-dflash", "ovms-gpu"):
            self.cfg["runs"][name]["prompt_set"] = "short"
        self.times, self.order, self.tags, wait = [], [], [], bench.cool_down

        def fill():
            self.order.append("fill")
            return 14336

        def cool(run, **options):
            self.order.append("wait")
            return wait(run, **options)

        def passes(cfg, tag):
            self.order.append("probe")
            self.tags.append(tag)
            ms = self.times.pop(0) if self.times else 174.1
            return ms if isinstance(ms, list) else [ms, ms, ms + 9]
        patch = mock.patch.multiple(bench, fill_ram=fill, cool_down=cool, time_passes=passes)
        patch.start()
        self.addCleanup(patch.stop)

    def test_normal_memory(self):
        rec = self.ok("server-default")
        self.assertEqual(self.order, ["fill", "wait", "probe", "wait"])
        probe, = rec["probes"]
        self.assertEqual([probe[k] for k in ("filled_mib", "pass_ms", "limit_ms", "median_ms", "samples_ms")], [14336, 174.1, 176, 174.1, [174.1, 174.1, 183.1]])
        self.assertGreater(probe["free_ram_mib"], 0)
        self.assertGreaterEqual(probe["start"]["waited_s"], 0)
        self.assertEqual(rec["memory_handed_out_s"], 0.468)

    def test_slow_once(self):
        self.times = [183.5, 176.0]
        rec = self.ok("server-default")
        self.assertEqual((self.order, [p["pass_ms"] for p in rec["probes"]]), (["fill", "wait", "probe"] * 2 + ["wait"], [183.5, 176.0]))
        self.assertEqual(sum(r["phase"] == "measured" for r in rec["repetitions"]), 5)

    def test_only_a_load_whose_passes_are_all_slow_is_repeated(self):
        for passes, ms, median in (([183.0] * 28 + [174.0] * 12, 174.0, 174.0),  # slow only at first: that does no harm
                                   ([174.0] * 26 + [290.0] * 13 + [174.0], 174.0, 290.0),  # another program was busy for some seconds
                                   ([174.0] * 20 + [181.0] * 19 + [174.0], 181.0, 181.0)):  # only the last 20 count
            with self.subTest(ms=ms, median=median):
                self.times = [passes]
                probe, *more = self.ok("server-default")["probes"]
                self.assertEqual((probe["pass_ms"], probe["median_ms"], len(probe["samples_ms"]), len(more)), (ms, median, 40, int(ms > 176)))

    def test_slow_three_times(self):
        self.times = [183.5, 181.9, 176.1, 174.0]
        rec = self.fails("server-default", r"^the probe before the run was slow 3 times: 183\.5, 181\.9, 176\.1 ms per pass, normal is up to 176\. ")
        self.assertEqual((self.order, self.times), (["fill", "wait", "probe"] * 3, [174.0]))
        self.assertEqual((rec["repetitions"], rec["results"], rec["command"], rec["start"]), ([], {}, [], None), "nothing of the setup was started")
        self.assertEqual(self.tags, [f"{rec['run_id']}_probe-{n}" for n in (1, 2, 3)])
        row = self.summary("standard")[0]
        self.assertEqual((row["status"], row["gen_tps_median"]), ("failed", ""))

    def test_every_engine_starts_alike(self):
        for name, seconds, options in (("server-cpu", 0.468, {}), ("ovms-gpu", None, {}), ("bench-cpu", None, {"tps": 5000})):
            with self.subTest(name=name):
                self.order.clear()
                self.assertEqual(self.ok(name, **options)["memory_handed_out_s"], seconds)
                self.assertEqual(self.order, ["fill", "wait", "probe", "wait"])

    def passes(self, name, ms, **options):
        """A run whose passes of 4 tokens take so long, by the engine's log. Returns the record."""
        self.cfg["runs"][name]["env"]["LLAMA_FAKE_PASS_MS"] = str(ms)
        return self.run_one(name, **options)

    def test_a_run_shows_whether_it_had_slow_memory(self):
        for name, ms, normal, slower, text in (("server-default", 178.0, 175.0, 1.7, None), ("server-default", 188.1, 175.0, 7.5, "188.1 ms, normal is 175 (+7.5%)"),
                                               ("server-igpu-dflash", 179.0, 176.3, 1.5, None), ("server-igpu-dflash", 180.0, 176.3, 2.1, "180.0 ms, normal is 176.3 (+2.1%)"),
                                               ("server-gpu", 182.0, 178.9, 1.7, None), ("server-gpu", 183.0, 178.9, 2.3, "183.0 ms, normal is 178.9 (+2.3%)")):
            with self.subTest(name=name, ms=ms):  # server-gpu stands for the setups without a normal value of their own
                rec = self.passes(name, ms)
                self.assertEqual((rec["status"], rec["passes_of_4"], rec["repeated"]), ("ok", {"ms": ms, "normal_ms": normal, "slower_pct": slower}, False))
                self.assertEqual([w for w in rec["warnings"] if "memory" in w],
                                 [f"slow memory: a pass of 4 tokens took {text}, so every pass of this run was slower"] if text else [])

    def test_a_slow_run_that_is_repeated_does_not_count(self):
        self.assertEqual(self.passes("server-default", 175.0, repeat_slow=True)["status"], "ok")
        slow = self.passes("server-gpu", 190.0, repeat_slow=True)
        self.assertEqual((slow["status"], slow["repeated"], slow["stopped"]), ("failed", True, False))
        self.assertRegex(slow["error"], r"^slow memory: a pass of 4 tokens took 190\.0 ms, normal is 178\.9 \(\+6\.2%\), .*\. It is repeated once, whatever its speed was$")
        self.assertEqual((len(slow["results"]), len([r for r in slow["repetitions"] if r["phase"] == "measured"])), (1, 5), "everything stays in the record")
        good = self.passes("server-gpu", 180.0, repeat_slow=True)
        self.assertEqual((good["status"], good["warnings"]), ("ok", [w for w in good["warnings"] if "memory" not in w]))
        self.assertEqual([(r["status"], bool(r["gen_tps_median"])) for r in self.summary("standard")], [("ok", True), ("failed", False), ("ok", True)])
        self.assertEqual(self.main("compare", "server-default", "server-gpu"), 0, self.out.getvalue())
        for text in ("1 alternating round(s)", f"skipped, because the harness marked it as failed or invalid: {slow['run_id']}: slow memory: a pass of 4 tokens"):
            self.assertIn(text, self.out.getvalue())
        self.assertNotIn("by hand", self.out.getvalue())

    def test_a_session_started_by_hand_repeats_a_slow_run_once(self):
        """As the lists do it: the first run counts only with normal memory, the second one in any case."""
        times, launch = {"server-default": [175.0, 175.0, 175.0], "server-gpu": [190.0, 191.0, 192.0]}, Standin.launch

        def hook(engine, cmd):
            engine.run = {**engine.run, "env": {**engine.run["env"], "LLAMA_FAKE_PASS_MS": str(times[engine.run["name"]].pop(0))}}
            launch(engine, cmd)
        with mock.patch.object(Standin, "launch", hook):
            self.assertEqual(self.main("run", "server-default", "server-gpu", "--rerun-first"), 0, self.out.getvalue())
            self.assertIn("\n3 ok, 0 failed\n", self.out.getvalue())
            self.assertEqual([(r["run"], r["status"]) for r in self.summary("standard")], [("server-default", "ok"), ("server-gpu", "failed"),
                                                                                           ("server-gpu", "ok"), ("server-default", "ok")])
            self.assertEqual(self.main("compare", "server-default", "server-gpu"), 0, self.out.getvalue())
            for text in ("1 alternating round(s)", "slow memory: a pass of 4 tokens took 191.0 ms"):
                self.assertIn(text, self.out.getvalue())
            self.assertEqual(self.main("run", "server-gpu", "--cooldown-limit", "0"), 0, self.out.getvalue())  # only counts tokens, so it never comes again
        self.assertEqual([r["status"] for r in self.summary("standard")][4:], ["ok"])
        self.assertEqual(times, {"server-default": [175.0], "server-gpu": []})

    def test_what_has_no_passes_to_check(self):
        for name, options in (("server-cpu", {}), ("bench-cpu", {"tps": 5000}), ("ovms-gpu", {})):  # their logs name no weights on this GPU
            with self.subTest(name=name):
                self.assertIsNone(self.ok(name, repeat_slow=True, **options)["passes_of_4"])
        rec = {"kind": "headline", "status": "ok", "config": {**self.cfg["runs"]["server-default"], "name": "server-default+thinking"}, "warnings": [],
               "model_buffers_mib": {"Vulkan0": 5097.0}, "passes_of_4": None}
        with mock.patch.object(bench, "last_four", return_value=178.6):
            for change, normal in (({}, 175.0), ({"kind": "quality"}, None), ({"kind": "chat"}, None), ({"model_buffers_mib": {"Vulkan0": 900.0}}, None),
                                   ({"config": {**rec["config"], "model": "main-q6"}}, None), ({"config": {**rec["config"], "engine": "llama-bench"}}, None)):
                with self.subTest(change=change):
                    new = {**rec, "warnings": [], **change}
                    bench.check_passes(new, "", True)
                    self.assertEqual((new["passes_of_4"] or {}).get("normal_ms"), normal)
                    self.assertEqual(new["status"], "failed" if normal else "ok")
        with mock.patch.object(bench, "last_four", return_value=None):
            bench.check_passes(rec, "", True)
        self.assertEqual((rec["status"], rec["passes_of_4"]), ("ok", None))
        self.assertIn("nobody knows whether this run had slow memory", rec["warnings"][0])

    def test_what_gets_no_probe(self):
        run = self.cfg["runs"]["server-default"]
        for kind in (*bench.MODES, "headline", "quality", "exam", "ties"):
            found = [bench.needs_probe(run, kind, False), bench.needs_probe(run, kind, True), bench.needs_probe({**run, "cooldown_limit_s": 0}, kind, False)]
            self.assertEqual(found, [kind not in ("quality", "exam", "ties"), False, False], kind)
        self.assertEqual((self.ok("smoke-server-cpu")["probes"], self.order), ([], ["wait"]))

    def test_the_probe_itself(self):
        commands, launch = [], Standin.launch

        def note(engine, cmd):
            commands.append(" ".join(map(str, cmd)))
            launch(engine, cmd)
        with mock.patch.object(Standin, "launch", note):
            self.assertEqual(len(REAL_TIME_PASSES(self.cfg, "x_probe-1")), 40)
            self.assertIn("main.gguf -p 4 -n 0 -r 40 --delay 0 -o jsonl --offline -v -dev Vulkan0 -ngl 99 --progress", commands[0])
            for change, limit, reason in (({"env": {"LLAMA_FAKE": "speed"}}, 120, "llama-bench samples do not match its own average"),
                                          ({"repetitions": "x"}, 120, "engine exited with code 1: "), ({}, -1, "not finished after -1 s")):
                with self.subTest(reason=reason), mock.patch.dict(bench.PROBE, change), mock.patch.object(bench, "PROBE_LIMIT_S", limit), \
                        self.assertRaisesRegex(bench.RunError, f"^the probe before the run failed: {reason}"):
                    REAL_TIME_PASSES(self.cfg, "x_probe-2")
        self.assertEqual(list((self.dir / "work").iterdir()), [], "temporary files left behind")


class RunExam(Lab):
    NAMES = (*exam.REFERENCES, "server-igpu-dflash", "server-gpu")
    SECOND = {name: {**q, "ask": q["ask"].replace(" ", "  ", 1)} for name, q in QUESTIONS.items()}  # stands in for exam-2.toml

    def knows(self, name, *wrong, says="I do not know.", questions=QUESTIONS):
        """From now on, this setup answers every question of this exam right, except these."""
        answers = {q["ask"]: says if q["id"] in wrong else right_answer(q) for q in questions.values()}
        path = self.dir / f"{name}.answers.json"
        path.write_text(json.dumps(answers), encoding="utf-8")
        # Only the name, because records do not show the folder, and the near-tie check starts with the settings of a record.
        self.cfg["runs"][name]["env"].update(LLAMA_FAKE_ANSWERS=path.name, LLAMA_FAKE_TPS="5000")

    def records(self, pattern):
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((self.dir / "results" / "raw").glob(pattern))]

    def refused(self, reason, *names):
        self.assertEqual(self.main("exam", *names), 2, names)
        self.assertIn(reason, self.out.getvalue())

    def test_two_setups_take_the_exam(self):
        for name, wrong in zip(self.NAMES, (("planets", "discount"), ("planets", "chunks"), ("planets", "invoice", "leap-years"))):
            self.knows(name, *wrong)
        self.knows("server-gpu", "chunks", "invoice", "leap-years", says="2020 other")  # to the stand-in, "other" is always the second likeliest word
        self.cfg["runs"]["server-default"].update(start_temp_c={"TZS0": -50}, cooldown_limit_s=60)
        self.assertEqual(self.main("exam", *self.NAMES), 0, self.out.getvalue())
        total, near = len(QUESTIONS), "first difference at token 2: ',' or ' other', the two likeliest are 0.5 points apart\n"
        self.assertRegex(self.out.getvalue(), rf"  exam: {total - 2} of {total} questions right, in \d+\.\d minutes\n")
        for text in ("  planets: WRONG, the list is 'i do not know'\n", "  capitals: right, correct\n",
                     f"  exam: PASSED: 2 of {total - 2} counted questions wrong, up to 2 allowed (server-cpu has 1, plus 1). This exam catches a setup",
                     f"  exam: NOT PASSED YET: 3 of {total - 2} counted questions wrong, up to 2 allowed (server-cpu has 1, plus 1). One second exam with new",
                     f"  exam/leap-years: {near}", "1 of 3 differences were between these two words. A small distance between the two likeliest words explains a "
                     "mistake, but it never changes the verdict\n", "4 ok, 0 failed"):
            self.assertIn(text, self.out.getvalue())
        records = {r["config"]["name"]: r for r in self.records("*_exam_*.json")}
        ids = [records[name]["run_id"] for name in exam.REFERENCES]
        self.assertEqual([records[name]["exam"].get("references") for name in self.NAMES], [None, None, ids, ids])
        self.assertEqual({(r["config"]["max_tokens"], r["config"]["context"], *(r["exam"][k] for k in ("name", "questions_sha256")), len(r["repetitions"]))
                          for r in records.values()}, {(exam.MAX_TOKENS, 4096, exam.FIRST, exam.SHA256[exam.FIRST], total + 1)})
        self.assertFalse([w for w in records["server-default"]["warnings"] if "warm" in w], "nothing is timed, so it does not wait for a cool laptop")
        rows = self.summary("exam")
        self.assertEqual([(r["run"], r["exam"], r["verdict"], r["reference"]) for r in rows[::total]], [
            ("server-default", "exam", "", ""), ("server-cpu", "exam", "", ""), ("server-igpu-dflash", "exam", "PASSED", " ".join(ids)),
            ("server-gpu", "exam", "NOT PASSED YET", " ".join(ids))])
        self.assertEqual([r["test"] for r in rows if r["run"] == "server-gpu" and r["passed"] == "False"], ["invoice", "chunks", "leap-years"])
        # Every wrong answer got its near-tie check, also after a passed exam.
        self.assertEqual([(r["run"], r["other_run"], r["test"]) for r in self.summary("ties")], [
            ("server-default", "server-igpu-dflash", "exam/invoice"), ("server-default", "server-igpu-dflash", "exam/leap-years"),
            *(("server-default", "server-gpu", f"exam/{q}") for q in ("invoice", "chunks", "leap-years"))])
        self.assertEqual(self.main("run", *self.NAMES[::3], "--set", "short", "--cooldown-limit", "0"), 0, self.out.getvalue())
        self.assertEqual(self.main("compare", *self.NAMES[::3]), 0, self.out.getvalue())
        for text in (f"Exam of B: NOT PASSED YET: 3 of {total - 2} counted questions wrong", f"  exam/leap-years: the list is '2020 other' | {near}",
                     "\nNear-tie check: no result yet"):
            self.assertIn(text, self.out.getvalue())

    def test_the_near_tie_check_of_an_exam_can_be_repeated(self):
        for name, wrong in zip(self.NAMES, ((), (), ("invoice",))):
            self.knows(name, *wrong)
        with mock.patch.object(bench, "measure_ties", side_effect=bench.RunError("broken")):
            self.assertEqual(self.main("exam", *self.NAMES[:3]), 1)
        self.assertIn("exam: PASSED: 1 of 48", self.out.getvalue(), "the verdict stands")
        self.assertIn("2 ok, 1 failed", self.out.getvalue())
        name = self.NAMES[2]
        self.assertEqual(self.main("ties", "server-default", name, "--exam"), 0, self.out.getvalue())
        self.assertIn("  exam/invoice: first difference at token 1", self.out.getvalue())
        for plain, reason in (("server-default", f"{name} has no finished exam with wrong answers that still need this check"),
                              ("server-cpu", "the wrong answers of an exam can only be compared with those of server-default")):
            self.assertEqual(self.main("ties", plain, name, "--exam"), 1)
            self.assertIn(reason, self.out.getvalue())

    def test_the_second_exam_after_a_narrow_fail(self):
        with mock.patch.dict(exam.QUESTIONS):
            exam.QUESTIONS.pop(exam.SECOND, None)
            self.refused("nobody has written exam-2.toml yet", *exam.REFERENCES, "--second")
        for p in (mock.patch.dict(exam.QUESTIONS, {exam.SECOND: self.SECOND}), mock.patch.dict(exam.SHA256, {exam.SECOND: "2"})):
            p.start()
            self.addCleanup(p.stop)
        for name, wrong in zip(self.NAMES, ((), (), ("invoice",), ("invoice", "chunks"))):
            self.knows(name, *wrong)
        self.assertEqual(self.main("exam", *self.NAMES), 0, self.out.getvalue())
        self.assertIn("  exam: NOT PASSED YET: 2 of 48 counted questions wrong, up to 1 allowed", self.out.getvalue())
        self.refused("server-default and server-cpu must take the exam first: exam server-default server-cpu server-gpu --second\n", "server-gpu", "--second")
        for name, wrong in zip(self.NAMES, (("planets",), ("chunks",), (), ("leap-years",))):
            self.knows(name, *wrong, questions=self.SECOND)
        self.assertEqual(self.main("exam", *self.NAMES, "--second"), 1)
        self.assertRegex(self.out.getvalue(), r"  exam-2: 47 of 48 questions right, in \d+\.\d minutes\n")
        for text in ("3 ok, 1 failed",
                     "refused: the second exam is only for a setup whose first one ended with NOT PASSED YET. Here: PASSED",
                     "  exam-2: PASSED: 1 of 47 counted questions of the second exam wrong, up to 1 allowed (server-cpu has 1). Both exams together catch"):
            self.assertIn(text, self.out.getvalue())
        raw, last = self.dir / "results" / "raw", self.records("*_server-gpu_exam_*.json")[-1]
        found = compare.exam_of(raw, last)
        self.assertEqual((found["passed"], found["narrow"], found["run_id"], [x.split(":")[0] for x in found["wrong"]]),
                         (True, True, last["run_id"], ["exam/invoice", "exam/chunks", "exam-2/leap-years"]))
        self.assertEqual(sum("| first difference at token 1" in x for x in found["wrong"]), 3, found["wrong"])
        self.cfg["runs"]["server-gpu"]["args"] = [*self.cfg["runs"]["server-gpu"]["args"], "-fa", "off"]
        self.assertEqual(self.main("exam", "server-gpu", "--second"), 1)
        self.assertIn("Here: no finished first exam with the same flags and files", self.out.getvalue())

    def test_who_may_take_it(self):
        self.refused("server-gpu: with this model file, server-default and server-cpu must take the exam first: exam server-default server-cpu server-gpu\n",
                     "server-gpu")
        self.refused("with this model file, server-cpu must take the exam first", "server-default", "server-gpu", "server-cpu")
        self.refused("server-q3: with this model file, server-default and server-cpu must", *exam.REFERENCES, "server-q3")
        for name in ("bench-default", "chat-cache-on", "server-default+long", "ovms-gpu"):
            self.refused("the exam is for llama-server runs with mode standard and without a variation", name)
        self.assertFalse((self.dir / "results").exists(), "nothing was started")

    def test_no_exam_without_finished_references(self):
        self.cfg["runs"]["server-cpu"]["env"]["LLAMA_FAKE"] = "die"
        self.assertEqual(self.main("exam", *self.NAMES[:3]), 1)
        self.assertIn("refused: server-default and server-cpu have to finish the exam first", self.out.getvalue())
        self.assertIn("1 ok, 2 failed", self.out.getvalue())

    def test_no_exam_if_too_few_questions_count(self):
        for name in self.NAMES[:3]:
            self.knows(name, *list(QUESTIONS)[exam.MIN_COUNTED - 1:])
        self.assertEqual(self.main("exam", *self.NAMES[:3]), 1)
        self.assertIn("refused: only 19 questions count, and a verdict needs 20. The questions may still be changed", self.out.getvalue())
        self.assertIn("2 ok, 1 failed", self.out.getvalue())
        with mock.patch.dict(exam.SHA256, {exam.FIRST: "changed"}):
            self.assertEqual(self.main("exam", *exam.REFERENCES), 0, self.out.getvalue())

    def test_the_questions_stay_the_same_once_another_setup_has_answered(self):
        for name in self.NAMES[:3]:
            self.knows(name)
        self.assertEqual(self.main("exam", *exam.REFERENCES), 0, self.out.getvalue())
        with mock.patch.dict(exam.SHA256, {exam.FIRST: "changed"}):  # so far, only the references have answered
            self.refused("must take the exam first", "server-igpu-dflash")
            self.assertEqual(self.main("exam", *self.NAMES[:3]), 0, self.out.getvalue())
            self.assertIn("exam: PASSED: 0 of", self.out.getvalue())
        self.refused("the questions or the rules (exam.py, quality.py, sandbox.py) have changed since 2", *exam.REFERENCES)


class RunCommands(Lab):
    def test_quality_check(self):
        self.assertEqual(self.main("quality", "server-default"), 2)
        self.assertIn("no reference", self.out.getvalue())
        self.assertEqual(self.main("quality", "server-default", "--reference"), 2, "the reference must run on the CPU")
        self.assertEqual(self.main("quality", "server-cpu", "--reference"), 0, self.out.getvalue())
        self.assertIn("10 of 10 questions usable", self.out.getvalue())
        self.assertEqual(self.main("quality", "server-default"), 0, self.out.getvalue())
        self.assertIn("quality check PASSED: 10 of 10", self.out.getvalue())
        self.cfg["runs"]["server-split"]["env"]["LLAMA_FAKE"] = "wrong-answer"
        self.assertEqual(self.main("quality", "server-split"), 0)
        self.assertIn("quality check FAILED: 9 of 10", self.out.getvalue())
        self.assertEqual([r["passed"] for r in self.summary("quality")][-10:], ["False"] + ["True"] * 9)
        self.assertEqual(self.main("quality", "server-q3"), 2, "another model file needs its own reference, or --against")
        ref = next((self.dir / "results" / "raw").glob("*quality-reference*")).stem
        self.assertEqual(self.main("quality", "server-q3", "--against", ref), 0, self.out.getvalue())

    def test_quality_check_with_every_kind_of_drafting(self):
        kinds = {}
        for name, r in CONFIG["runs"].items():
            if bench.drafts(r) and r["model"] == "main" and r["mode"] != "chat":  # two chats with a helper: the check refuses them
                self.assertIsNone(bench.quality_problem(r, False), name)
                kinds.setdefault((r["build"], r["draft_model"], *sorted(bench.spec_types(r))), name)
        self.assertGreaterEqual(len(kinds), 11)
        self.assertEqual(self.main("quality", "server-cpu", "--reference"), 0, self.out.getvalue())
        self.assertEqual(self.main("quality", *kinds.values()), 0, self.out.getvalue())
        self.assertEqual(self.out.getvalue().count("quality check PASSED: 10 of 10"), len(kinds), self.out.getvalue())

    def test_held_out_prompts(self):
        self.assertEqual(self.main("run", "server-default", "--final"), 0, self.out.getvalue())
        self.assertEqual([r["test"] for r in self.summary("standard")][:20], [f"held-out/{p}" for p in STANDARD])
        # The text and the answers are stored, but neither shown nor written to the tables.
        shown = self.out.getvalue() + (self.dir / "results" / "summary-standard.csv").read_text(encoding="utf-8")
        for p in STANDARD:
            for line in bench.load_prompt(f"held-out/{p}", True).splitlines():
                self.assertFalse(len(line) > 20 and line[:40] in shown, p)
        self.assertNotIn("w0", shown)
        # The engine repeats every prompt in its final message. That copy is dropped.
        replies = next((self.dir / "results" / "raw").glob("*.responses.jsonl")).read_text(encoding="utf-8")
        self.assertEqual((len(replies.splitlines()), "secret copy" in replies), (40, False))
        rec = json.loads(next((self.dir / "results" / "raw").glob("*.json")).read_text(encoding="utf-8"))
        self.assertTrue(rec["final"] and rec["repetitions"][-1]["output_text"].startswith("w0 w1"))
        self.assertEqual(self.main("run", "long-default", "--final"), 2)
        self.assertIn("no held-out prompts", self.out.getvalue())

    def test_check_covers_every_model_and_build(self):
        self.assertEqual(self.main("check"), 0, self.out.getvalue())
        for name in (*self.cfg["models"], *self.cfg["engines"]):
            self.assertIn(f"ok         {name}: ", self.out.getvalue())

    def test_long_prompts(self):
        self.assertEqual(self.main("run", "long-default"), 0, self.out.getvalue())
        self.assertEqual([(r["test"], r["answers"]) for r in self.summary("standard")], [(f"long/{n}k", "5") for n in (1, 4, 8)])

    def test_alternating_rounds_and_comparison(self):
        for name, tps in (("server-default", "100"), ("server-cpu", "25")):  # slow enough for samples of clock and GPU, and far apart
            self.cfg["runs"][name]["env"]["LLAMA_FAKE_TPS"] = tps
        self.assertEqual(self.main("run", "server-default", "server-cpu", "--rounds", "3", "--rerun-first", "--set", "short",
                                   "--cooldown-limit", "1"), 0, self.out.getvalue())
        self.assertEqual([r["run"] for r in self.summary("standard")], ["server-default", "server-cpu"] * 3 + ["server-default"])
        self.assertEqual(self.main("compare", "server-default", "server-cpu"), 0)
        report = self.out.getvalue()
        for text in ("3 alternating round(s)", "changed: args:  -> -dev none", "identical answer text in 5 of 5", "Verdict: Worse (confirmed slower)"):
            self.assertIn(text, report)
        self.assertIn("GPU while busy: A 1950 MHz, slower than normal 0% of the time | B 1950 MHz", report)
        self.assertEqual(self.main("compare", "server-default", "server-gpu"), 1)

    def test_three_setups_in_two_rounds(self):
        a, b, c = names = ("server-default", "server-cpu", "server-gpu")
        self.assertEqual(self.main("run", *names, "--rounds", "2", "--rerun-first", "--set", "short", "--cooldown-limit", "1"), 0, self.out.getvalue())
        self.assertEqual([r["run"] for r in self.summary("standard")], [a, b, c, a, c, b, a])

    def test_adding_runs_to_an_earlier_session(self):
        quick = ("--set", "short", "--cooldown-limit", "1")
        with mock.patch.object(FakeServer, "start", side_effect=bench.RunError("did not start")):
            self.assertEqual(self.main("run", "server-default", "server-cpu", *quick), 1)
        session = self.summary("standard")[0]["session"]
        self.assertEqual(self.main("run", "server-default", "server-cpu", "--rerun-first", "--session", session, *quick), 0, self.out.getvalue())
        self.assertEqual({r["session"] for r in self.summary("standard")}, {session})
        self.assertEqual(self.main("compare", "server-default", "server-cpu", "--session", session), 0)
        self.assertIn("1 alternating round(s)", self.out.getvalue())
        self.assertEqual(self.out.getvalue().count(": did not start"), 2)
        self.assertEqual(self.main("run", "server-cpu", "--session", "20200101T000000Z", *quick), 2)
        self.assertIn("there is no session 20200101T000000Z", self.out.getvalue())
        self.assertEqual(self.main("run", "server-cpu", "--session", session, "--set", "five"), 2)
        self.assertIn("server-cpu had other settings in session", self.out.getvalue())
        with mock.patch.object(bench, "harness", lambda: {"bench.py": "new"}):
            self.assertEqual(self.main("run", "server-cpu", "--session", session, *quick), 2)
        self.assertIn("the harness has changed since session", self.out.getvalue())

    def test_a_killed_run_leaves_a_trace(self):
        raw = self.dir / "results" / "raw"
        self.ok("server-default")
        self.assertEqual(list(raw.glob("*.running")), [], "a finished run needs no trace")
        self.ok("server-cpu")
        with mock.patch.object(bench, "save"), mock.patch.object(bench, "remove"), contextlib.redirect_stdout(io.StringIO()):
            bench.execute(self.cfg, self.cfg["runs"]["server-cpu"], "session")  # as if it had been killed before it could save
        records, _ = compare.load(raw, ["server-default", "server-cpu"])
        self.assertEqual([(r["status"], r["stopped"]) for r in records], [("ok", False), ("ok", False), ("failed", True)])
        self.assertIn("no end was recorded", records[2]["error"])

    def test_a_run_stopped_with_ctrl_c_is_recorded(self):
        with mock.patch.dict(bench.MEASURE, standard=mock.Mock(side_effect=KeyboardInterrupt)), self.assertRaises(KeyboardInterrupt):
            self.run_one("server-default")
        saved = json.loads(next((self.dir / "results" / "raw").glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual((saved["status"], saved["error"], saved["stopped"]), ("failed", "interrupted by the user", True))
        self.assertEqual((list((self.dir / "results" / "raw").glob("*.running")), list((self.dir / "work").iterdir())), ([], []))

    def test_a_run_whose_engine_somebody_ended_counts_as_stopped(self):
        """With PowerShell's Stop-Process during an answer, or with taskkill between two. A crash looks the same at first: the connection is lost."""
        ask = bench.Recorder.ask
        for code, delay, stopped, reason in ((0xFFFFFFFF, 0.2, True, r"^the engine was ended from outside \(exit code 4294967295\)$"),
                                             (1, 0, True, r"^the engine was ended from outside \(exit code 1\)$"),
                                             (0xC0000005, 0.2, False, "^engine exited with code 3221225477: ")):
            def ended(k, prompt_id, num, *more, **options):
                if num == 2001:  # the second measured answer
                    end = threading.Timer(delay, subprocess._winapi.TerminateProcess, (int(k.engine.proc.popen._handle), code))
                    end.start()
                    if not delay:
                        end.join()
                return ask(k, prompt_id, num, *more, **options)
            self.cfg["runs"]["server-default"]["thinking"] = not delay  # then the next call is the one for the chat template
            with self.subTest(code=code), mock.patch.object(bench.Recorder, "ask", ended):
                self.assertEqual(self.fails("server-default", reason, tps=100)["stopped"], stopped)

    def test_missing_model_is_a_recorded_failure(self):
        (self.dir / "main-q6.gguf").unlink()
        self.fails("server-q6", r"model file not found: main-q6.gguf. Not downloaded yet\?")

    def test_watched_run(self):
        log, ready = self.dir / "log.csv", {"warm": False, "busy": False, "cpu_load_pct": 1.0, "thermal_c": {"A": 50}}
        command = [PYTHON, "-I", "-c", "import time; time.sleep(7); raise SystemExit(5)"]
        for start, code in ((ready, 5), ({**ready, "warm": True}, 3), ({**ready, "busy": True}, 3)):
            with mock.patch.object(bench, "cool_down", return_value=start), contextlib.redirect_stdout(io.StringIO()) as out, \
                    mock.patch.object(sys, "argv", ["watched_run.py", str(log), *command]):
                out.reconfigure = lambda **_: None
                self.assertEqual(watched_run.main(), code)
        with open(log, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(list(rows[0]), watched_run.COLUMNS)
        self.assertGreaterEqual(len(rows), 1)

    def test_clock_probe_works_with_this_version(self):
        self.cfg["runs"]["server-default"]["env"]["LLAMA_FAKE_TPS"] = "15"  # long enough for a few readings
        # Clock in percent of the base clock, how busy the cores are, exit code. 28% are 400 MHz on a fast core.
        for clock, busy, code, text in ((270.0, 90.0, 0, "verdict: not clamped"), (28.6, 90.0, 1, "verdict: CLAMPED"), (270.0, 10.0, 2, "only 10% busy")):
            reading = {"zone": {}, **{k: {f"0,{n}": v for n in range(22)} for k, v in (("clock", clock), ("busy", busy))}}
            with mock.patch.object(bench, "LlamaServer", FakeServer), contextlib.redirect_stdout(io.StringIO()) as out, \
                    mock.patch.object(clock_probe.Clocks, "read", lambda c: reading), mock.patch.object(sys, "argv", ["clock_probe.py"]):
                out.reconfigure = lambda **_: None
                self.assertEqual(clock_probe.main(), code, out.getvalue())
            for expected in ("lid open", "answer: w0 w1", text):
                self.assertIn(expected, out.getvalue())
            self.assertFalse((self.dir / bench.LOCK).exists())
        (self.dir / bench.LOCK).write_text("Other agent", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as out, mock.patch.object(sys, "argv", ["clock_probe.py"]):
            out.reconfigure = lambda **_: None
            self.assertEqual(clock_probe.main(), 2)
        self.assertIn("no reading: refused: an engine is in use: Other agent", out.getvalue())

    def test_smoke_version(self):
        self.assertEqual(self.main("run", "server-split-nohost", "--smoke", "--cooldown-limit", "0"), 0, self.out.getvalue())
        self.assertFalse((self.dir / "results" / "raw").exists(), "smoke tests stay out of the real results")
        self.assertIn("first use with this engine build", self.out.getvalue())
        self.assertIn("there is no tiny draft model of this type", str(self.main("run", "server-cpu-dflash", "--smoke")))


# ---------------------------------------------------------------- everything, side by side

class RunEngineChecks(Lab):
    """engine_checks.py: one command for the open checks with the tiny model, here with the stand-in engine."""

    def setUp(self):
        super().setUp()
        usual, quick = bench.smoke_version, {"cooldown_limit_s": 0, "headline_warmup_minutes": 0, "headline_minutes": 0.05}
        for p in (mock.patch.object(bench, "smoke_version", lambda cfg, run: {**usual(cfg, run), **quick}), mock.patch.object(engine_checks, "LIMIT_MIN", 10)):
            p.start()
            self.addCleanup(p.stop)
        for name, run in self.cfg["runs"].items():
            run["env"]["LLAMA_FAKE_TPS"] = "50" if name == "smoke-server-default" else "2000"
        self.cfg["runs"]["server-cpu"]["env"]["LLAMA_FAKE"] = "other-word"
        self.usual = bench.ENGINES, bench.engine_lock

    def check(self, *args):
        """Calls the program. Returns its exit code and what became of each check."""
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.out):
            code = engine_checks.main(list(args))
        self.assertFalse((self.dir / bench.LOCK).exists(), "the engine lock is free again")
        self.assertEqual((bench.ENGINES, bench.engine_lock), self.usual)
        self.assertEqual(list((self.dir / "results").glob("summary*")), [], "nothing among the real results")
        saved = sorted((self.dir / "results" / "smoke").glob("engine-checks-*.txt"))
        self.table = saved[-1].read_text(encoding="utf-8") if saved else ""
        return code, dict(re.findall(r"^(\w+) +(PASSED|FAILED|NOT SHOWN|NOT RUN)", self.table, re.M))

    def test_all_checks(self):
        code, found = self.check()
        self.assertEqual((code, found), (0, dict.fromkeys(engine_checks.CHECKS, "PASSED")), self.out.getvalue())
        self.assertRegex(self.table, r"\nheadline +PASSED +\d+ answers in \d+ s and \d+ answers in \d+ s, longest pause 0\.\d\d s ")
        for text in ("guesses in 5 of 5 answers, 2.053 usable tokens per round", "10 of 10 answers differ. Where they first do",
                     "20 of 20 answers hold the mark, 20 were finished", "the record says: the engine was ended from outside (exit code 4294967295)",
                     "Then: server-gpu NO VERDICT with 0 wrong, server-split NO VERDICT with 0 wrong"):
            self.assertIn(text, self.table)
        self.assertNotIn("ENDED EARLY", self.table)

    def test_what_a_failed_check_looks_like(self):
        for faults, check, status, text in (
                ({"smoke-server-draft": "no-guesses"}, "drafting", "FAILED", "failed: the draft model made no guesses in an answer of 40 tokens"),
                ({"server-default": "speed"}, "headline", "FAILED", "does not match the printed"),
                ({"server-default": "muse", "server-gpu": "muse"}, "thinking", "NOT SHOWN", "one side finished no answer within 1024 tokens. 0 of 20"),
                ({"server-cpu": ""}, "ties", "NOT SHOWN", "all 10 answers are identical, so there was nothing to explain"),
                ({"smoke-server-default": "cache"}, "stopped", "FAILED", "the record says failed, 'prompt cache was used: 5")):
            with self.subTest(check=check):
                for name, fault in faults.items():
                    self.cfg["runs"][name]["env"]["LLAMA_FAKE"] = fault
                code, found = self.check(check, "stopped") if check == "drafting" else self.check(check)
                self.assertEqual((code, found[check]), (int(status == "FAILED"), status), self.out.getvalue())
                self.assertIn(text, self.table)
                self.assertEqual(found.get("stopped") if check == "drafting" else "PASSED", "PASSED", "the others go on")

    def test_it_ends_in_time_and_when_somebody_asks(self):
        self.cfg["runs"]["smoke-server-default"]["env"]["LLAMA_FAKE_TPS"] = "2"  # an answer takes 20 seconds, and the first run over two minutes
        engines, kind = [], self.usual[0]["llama-server"]

        def launch(engine, cmd, usual=kind.launch):
            usual(engine, cmd)
            engines.append(engine)
        began = time.monotonic()
        with mock.patch.object(kind, "launch", launch):
            code, found = self.check("drafting", "ties", "--minutes", "0.15")  # on a busy laptop, the engine may need some seconds to start
            self.assertLess(time.monotonic() - began, 60)
            self.assertEqual((code, found, len(engines)), (1, {"drafting": "NOT RUN", "ties": "NOT RUN"}, 1), "no other engine starts after the end")
            self.assertIn("ENDED EARLY: the 0.15 minutes are over", self.table)
            answers = []

            def ask():
                while len(engines) < 2:
                    time.sleep(0.1)
                answers.append(engine_checks.stop())
            other = threading.Thread(target=ask)
            other.start()
            code, found = self.check("drafting")
            other.join()
        self.assertEqual((code, found, answers), (1, {"drafting": "NOT RUN"}, [0]))
        self.assertIn("ENDED EARLY: somebody asked for it", self.table)
        self.assertTrue(all(e.proc.popen.poll() is not None for e in engines))
        self.assertFalse(engine_checks.stop_file().exists())

    def test_when_nothing_starts(self):
        self.laptop["lid"] = "closed"
        self.assertEqual(self.check(), (1, {}))
        self.assertIn("refused: the lid is closed", self.out.getvalue())
        self.laptop["lid"] = "open"
        with mock.patch.object(winsys, "on_ac", return_value=False):
            self.assertEqual(self.check(), (1, {}))
        self.assertIn("refused: the charger is not connected", self.out.getvalue())
        with bench.engine_lock("somebody else"):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(engine_checks.main([]), 1)
                self.assertEqual(engine_checks.main(["stop"]), 0)
            self.assertIn("refused: an engine is in use: somebody else", out.getvalue())
            self.assertIn("nothing to stop", out.getvalue(), "it never touches the call of somebody else")
        engine_checks.stop_file().parent.mkdir(parents=True)
        engine_checks.stop_file().touch()
        self.assertEqual(self.check(), (1, {}))
        self.assertIn("STOP is left over", self.out.getvalue())
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            engine_checks.main(["nonsense"])


def side_by_side(workers=6):
    """Every test of a whole run gets a process of its own, the small tests one per group. Counts them, so that none is lost."""
    parts = {}
    for group in unittest.defaultTestLoader.loadTestsFromModule(sys.modules["__main__"]):
        for test in group:
            name = type(test).__name__
            name = f"{name}.{test._testMethodName}" if isinstance(test, Lab) else name
            parts[name] = parts.get(name, 0) + 1

    def run(name):
        r = subprocess.run([sys.executable, "-B", __file__, name], capture_output=True, text=True, encoding="utf-8", errors="replace")
        ran = re.search(r"^Ran (\d+) test", r.stderr, re.M)
        return name, r.returncode == 0 and ran is not None and int(ran[1]) == parts[name], r.stdout + r.stderr
    start, bad = time.time(), []
    with ThreadPoolExecutor(workers) as pool:
        for name, ok, text in pool.map(run, sorted(parts, key=lambda n: "." not in n)):
            if not ok:
                bad.append(name)
                print(f"FAILED {name}\n{text}", flush=True)
    print(f"{sum(parts.values())} tests in {len(parts)} parts, {time.time() - start:.0f} s: "
          + (f"FAILED in {', '.join(bad)}" if bad else "all OK"))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(unittest.main() if len(sys.argv) > 1 else side_by_side())
