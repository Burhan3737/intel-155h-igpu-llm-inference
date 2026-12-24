"""Checks of the harness itself. They need no llama.cpp, no model and no network: fake_engine.py stands in for the engine.

    python bench\\test_bench.py                  everything, in several processes side by side
    python bench\\test_bench.py Guard Comparing  only these groups, one test after another

Do not run them while a benchmark is running.
"""
import contextlib
import csv
import datetime as dt
import hashlib
import io
import json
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

    def test_warned(self):
        for odd, run in (({"gen_tps_client": 12.0}, {}), ({"printed_gen_tps": None}, {}), ({"gen_tokens": 5}, {}),
                         ({}, {"args": ["--spec-type", "ngram-mod"]}), ({"longest_wait_s": 9.0, "usual_wait_s": 0.5}, {})):
            self.assertEqual(len(bench.check_rep({**self.good, **odd}, {**self.run_, **run})), 1, (odd, run))
        for normal in ({"longest_wait_s": 0.9, "usual_wait_s": 0.1}, {"longest_wait_s": 4.0, "usual_wait_s": 1.0}, {"longest_wait_s": None}):
            self.assertEqual(bench.check_rep({**self.good, **normal}, self.run_), [], normal)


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
            3: [{"args"}, {"args", "n_prompt", "n_gen", "n_depth"}, {"n_prompt", "n_gen", "repetitions"}],
            5: [{"args"}, draft, {"args", "prompt_set"}], 6: [{"args"}, draft], 7: [{"args"}, {"prompt_set", "fresh_server", "request_limit_s"}], 8: [{"args"}],
            9: [{"parallel"}, mode], 13: [{"args"}, {"env"}, {"model", "track"}], 16: [{"caching"}, {"disk_cache"}, mode | {"max_tokens"}],
            17: [{"args"}], 19: [{"model", "track"}], 20: [{"args"}, draft, {"draft_model"}], 21: [{"args"}, draft], 22: [{"args"}],
            23: [{"args"}, mode | {"max_tokens"}], 24: [{"args"}, {"context"}, {"prompt_set", "context"}, {"n_prompt", "n_depth"}],
            25: [{"build", "args"}], 26: [{"args"}, {"env"}], 27: [{"build", "env"}, {"build", "env", "args"}, draft], 28: [{"args"}, draft],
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
                ('mode = "answer"\nthinking = true', "thinking and temperature")):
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

    def test_small_passes_of_t1(self):
        for name in ("t1-gpu", "t1-cpu"):
            args = " ".join(bench.bench_args(CONFIG, {**CONFIG["runs"][name], "repetitions": bench.repetitions(CONFIG, CONFIG["runs"][name])}))
            self.assertIn("-p 1,2,4,8,9,16,32,33 -n 0 -r 20 ", args)

    def test_repetitions_by_prompt_set(self):
        def of(name, **change):
            return bench.repetitions(CONFIG, {**CONFIG["runs"][name], **change})
        self.assertEqual((of("server-default"), of("server-default", prompt_set="five"), of("server-default", prompt_set="short")), (1, 2, 5))
        self.assertEqual((of("bench-default"), of("t1-gpu"), of("copying-ngram-mod"), of("long-default")), (5, 20, 5, 5))
        for r in CONFIG["runs"].values():
            prompts = len(CONFIG["prompt_sets"][r["prompt_set"]]) if r["engine"] == "llama-server" else 1
            self.assertGreaterEqual(bench.repetitions(CONFIG, r) * prompts, bench.MIN_ANSWERS, r["name"])

    def test_time_limit_never_cuts_off_a_normal_slow_answer(self):
        for r in CONFIG["runs"].values():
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
    def compare(self, records, quality_passed=None, other="b", **options):
        self.raw = self.dir / "raw"
        self.raw.mkdir(exist_ok=True)
        for r in records:
            (self.raw / f"{r['run_id']}.json").write_text(json.dumps(r), encoding="utf-8")
        if quality_passed is not None:
            check = {**record("b", 50), "run_id": "20261224T005000Z_b_quality_abcd", "quality": {"passed": quality_passed}}
            (self.raw / f"{check['run_id']}.json").write_text(json.dumps(check), encoding="utf-8")
        c = compare.compare(self.raw, "a", other, **options)
        self.report = compare.report(c)
        return c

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
        self.assertIsNone(self.compare(self.rounds(n=1, session="t")[:2])["metrics"]["gen_tps"]["drift"])
        self.assertIn("| the baseline ran only once\n", self.report)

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

    def test_runs_must_alternate(self):
        for plan, rounds in (("aabb", 1), ("aaabbb", 1), ("bababa", 2), ("ab ab ab bba", 3)):
            c = self.compare(self.session(plan))
            self.assertEqual((c["rounds"], c["metrics"]["gen_tps"]["verdict"]), (rounds, {1: "indicative", 2: "inconclusive", 3: "faster"}[rounds]), plan)
            self.assertIn("adds no round", self.report)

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

    def test_a_failed_baseline_costs_only_its_own_round(self):
        for plan, rounds, rerun in (("ab Ab ab a", 2, True), ("ab Ab ab ab a", 3, True), ("ab ab ab A", 3, False), ("ab ab ab Aa", 3, True)):
            self.assertEqual(self.compare(self.session(plan))["rounds"], rounds, plan)
            self.assertEqual("not rerun at the end" not in self.report, rerun, plan)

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
            self.assertAlmostEqual(sum(bench.model_buffers(text).values()), size, delta=0.01 * size, msg=p.name)

    def test_a_lost_gpu_is_noted(self):
        self.assertEqual(len(bench.log_facts("E ggml_vulkan: device lost on Vulkan0\nsomething else")), 1)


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


class FakeServer(Standin, bench.LlamaServer):
    pass


class FakeBench(Standin, bench.LlamaBench):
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
        self.cfg = {**raw, "defaults": {**raw["defaults"], **quick}, "engines": {k: {**v, "port": port} for k, v in raw["engines"].items()},
                    "models": {k: {**v, "path": f"{k}.gguf", "sha256": hashlib.sha256(k.encode()).hexdigest()} for k, v in raw["models"].items()},
                    "runs": {k: {**v, **quick, "env": dict(v["env"])} for k, v in CONFIG["runs"].items()}}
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
                                load_config=lambda: self.cfg, ENGINES={"llama-server": FakeServer, "llama-bench": FakeBench},
                                GpuSensors=FakeSensors, other_engines=lambda: ""),
            mock.patch.object(winsys, "laptop", lambda: {**self.laptop, "changes": list(self.laptop["changes"])}),
            mock.patch.object(winsys, "on_ac", return_value=True), mock.patch.object(winsys, "power_events", return_value=[]),
            mock.patch.object(winsys, "LOW_CLOCK_MHZ", 0)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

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
        for r in reps[20:]:
            self.assertAlmostEqual(r["idle_before_s"], 0.3, delta=0.25)
            self.assertEqual(len(r["output_token_ids"].split()), 40)
        for r in reps[15:]:
            self.assertGreater(min(r["temp_start_c"], r["temp_end_c"]), 10)
            self.assertAlmostEqual(r["gen_tps"], r["printed_gen_tps"], places=1)
        # A busy laptop may delay a single answer, so only the usual one is judged.
        self.assertAlmostEqual(statistics.median(r["first_quarter_tps"] / r["gen_tps"] for r in reps[15:]), 1, delta=0.5)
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
        for fault, reason in (("cache", "prompt cache was used: 5"), ("speed", "does not match the printed"), ("die", "request failed|exited with code 3"),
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
        t0 = time.time()
        with mock.patch.object(winsys, "on_ac", side_effect=lambda: time.time() - t0 < 6):
            self.fails("server-default", "AC power was lost", tps=50)

    def test_power_plan_reset_is_a_warning(self):
        event = {"time_utc": "x", "event": 12, "meaning": "m", "data": {"ProcessPath": r"C:\Windows\System32\Some.exe"}}
        with mock.patch.object(winsys, "power_events", return_value=[event] * 2):
            rec = self.ok("smoke-server-cpu")
        self.assertIn("the power plan was reset 2 times during the run, by Some.exe", rec["warnings"])


class RunRules(Lab):
    """When a run may start, and what ends it."""

    def lid_after(self, seconds):
        start = time.time()
        return mock.patch.object(winsys, "laptop", lambda: {**OPEN, "changes": []} if time.time() - start < seconds else {
            "lid": "closed", "user": "away", "changes": [{"time_utc": "t", "lid": "closed"}]})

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
            with self.lid_after(4):
                rec = self.fails(name, "the lid was closed during the run", tps=50)
            self.assertEqual((rec["laptop"]["lid"], rec["laptop"]["changes"]), ("open", [{"time_utc": "t", "lid": "closed"}]))
            self.assertEqual(rec["results"], {})
        self.assertEqual({r["gen_tps_median"] for r in self.summary("standard")}, {""})

    def test_held_back_chip_is_a_warning(self):
        weak = {**FakeSensors.values, "gpu_mhz": 200, "gpu_limited_by": ["burst power cap"], "package_w": 8.0}
        with mock.patch.object(FakeSensors, "values", weak):
            rec = self.ok("server-default", tps=200)
        self.assertEqual((rec["gpu"]["limited_by_pct"], rec["chip_power_w"]["median"]), ({"burst power cap": 100.0}, 8.0))
        self.assertIn("the GPU was slower than normal in 100% of the time it was busy: usually 200 instead of 1950 MHz. Limits: burst power cap 100%",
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
        self.assertEqual([re.sub(r"1\.[5-7] s", "1.5 s", w) for w in rec["warnings"] if "nothing was written" in w],
                         ["summary measured 3001: nothing was written for 1.5 s in the middle of the answer, against 0.02 s usually. "
                          "Was the engine compiling, or another program busy?"])

    def test_untested_commands_are_switched_off(self):
        for command in (["headline", "server-default"], ["ties", "server-default", "server-cpu"], ["run", "server-default+thinking"],
                        ["compare", "server-default", "server-cpu", "--headline"]):
            self.assertEqual(self.main(*command), 2)
            self.assertIn("not tested yet", self.out.getvalue())


class RunModes(Lab):
    def test_new_server_for_drafting_that_remembers(self):
        self.cfg["runs"]["copying-ngram-mod"]["env"]["LLAMA_FAKE_TPS"] = "100"
        starts, real = [], FakeServer.start
        with mock.patch.object(FakeServer, "start", lambda e: (starts.append(1), real(e))):
            rec = self.ok("copying-ngram-mod")
        measured = [r for r in rec["repetitions"] if r["phase"] == "measured"]
        self.assertEqual(([r["prompt"] for r in measured], len(starts)), (["copy-edit", "factual"] * 5, 10))
        self.assertTrue(all(r["gen_tokens"] == 1 for r in rec["repetitions"] if r["phase"] == "warmup" and r["prompt"] != "warmup-text"))
        self.assertAlmostEqual(rec["results"]["copy-edit"]["draft_acceptance"], 0.5, delta=0.05)
        for r in measured:
            self.assertIsNone(r["quarter_note"])
            self.assertAlmostEqual(r["first_quarter_tps"] / r["gen_tps"], 1, delta=0.5)
        self.cfg["runs"]["copying-ngram-mod"]["env"]["LLAMA_FAKE_ROUND"] = "10"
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
        on, off, capped = (self.ok(f"thinking-{x}") for x in ("on", "off", "512"))
        texts = [[r.get("thinking_text", "") for r in rec["repetitions"] if r["phase"] == "measured"] for rec in (on, off, capped)]
        self.assertEqual([bool(any(t)) for t in texts], [True, False, True])
        self.assertGreater(on["results"]["factual"]["answer_s"]["median"], off["results"]["factual"]["answer_s"]["median"])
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
        self.assertAlmostEqual(last["wall_ms"], 3000, delta=1500)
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
        self.stuck("parallel-2", "[Request 002001]", request_limit_s=3)
        rec = self.fails("parallel-2", "^factual measured 2001: timeout")
        reasons = {r["prompt"]: r["stop_reason"] for r in rec["repetitions"] if r["phase"] == "measured"}
        self.assertEqual(reasons.pop("factual"), "timeout")
        self.assertEqual(set(reasons.values()), {"eos"}, "finished chats are kept")

    def test_quality_question_that_never_ends(self):
        self.stuck("server-cpu", "HARBOUR MUSEUM", request_limit_s=3)
        self.assertEqual(self.main("quality", "server-cpu", "--reference"), 1)
        self.assertIn("10-locker-code measured 10: timeout", self.out.getvalue())
        self.assertEqual(sum(r["stop_reason"] == "eos" for r in self.records()[0]["repetitions"]), 9)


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
            if bench.drafts(r) and not CONFIG["models"][r["model"]].get("smoke"):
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

    def test_long_prompts(self):
        self.assertEqual(self.main("run", "long-default"), 0, self.out.getvalue())
        self.assertEqual([(r["test"], r["answers"]) for r in self.summary("standard")], [(f"long/{n}k", "5") for n in (1, 4, 8)])

    def test_alternating_rounds_and_comparison(self):
        for name, tps in (("server-default", "100"), ("server-cpu", "40")):  # slow enough for samples of clock and GPU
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
        self.assertEqual([r["status"] for r in records], ["ok", "ok", "failed"])
        self.assertIn("no end was recorded", records[2]["error"])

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
