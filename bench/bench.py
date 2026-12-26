"""LLM benchmark harness for one Windows laptop. Python 3.12+, standard library only.

    python bench\\bench.py list | check | run NAME... | headline NAME... | quality NAME... | exam NAME... | ties A B | compare A B

See README.md. Rules this file enforces:
- it refuses to run on battery, with a closed lid (except smoke tests), or while somebody else uses an engine;
- every attempt is saved, failed ones as failed, and nothing is ever overwritten;
- a run starts only when the laptop has cooled down, or is marked as started warm;
- nothing is timed while the GPU gets slow memory, see check_memory();
- a run during which Windows or the firmware held the processor at a very low clock has failed;
- it only stops processes it started itself;
- cached prompt tokens are allowed only in the caching test, and the held-out prompts only with --final. Their text and
  their answers are stored, but never shown.
"""
import argparse
import contextlib
import csv
import ctypes
import datetime as dt
import hashlib
import http.client
import itertools
import json
import math
import os
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import threading
import time
import tomllib
from collections import Counter
from pathlib import Path

import compare
import exam
import quality
import ties
import winsys
from gpu_sensors import GpuSensors

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parent
RESULTS = ROOT / "results"
WORK = BENCH / ".work"  # unsanitized engine output while a run is active; emptied afterwards
CODE = ("bench.py", "winsys.py", "quality.py", "sandbox.py", "exam.py", "exam.toml", "compare.py", "ties.py", "gpu_sensors.py", "fill_ram.py")
PLANS = ("experiments/LEDGER.md", "experiments/PLAN.md", "experiments/IDEAS.md")  # our predictions; see plans()
LOCK = "engines/IN-USE.txt"  # exists while anybody on this laptop uses an engine; see engine_lock()
LOCK_MAX_S = 2400
MIN_ANSWERS = 5  # measured answers, or llama-bench repetitions, that a run needs
MIN_ROUNDS = 4  # drafting rounds that a speed within an answer must cover, so that no single round decides it
SAME_ROUND_S = 0.005  # the pieces of one drafting round come about a millisecond apart
ENDING_S = 10  # so long an engine may need to end after its connection was lost, because it first has to free its memory
# Exit codes of a program that somebody ended: asked to quit, taskkill or the Task Manager, Python, Ctrl+C, and PowerShell's Stop-Process.
# A crash has others, such as 3 or 0xC0000005.
ENDED_BY_HAND = {0, 1, 15, 0xC000013A, 0xFFFFFFFF}
STEADY_S = 10  # the start temperature has to hold this long, because the chip cools faster than the laptop around it
HELD_OUT = "held-out"
WARMUP_TEXT = "Write the numbers from 1 to 40, separated by commas."
WARMUP_TOKENS = 256  # at most, so that runs with longer answers warm up in the same way
END_OF_THINKING = "</think>"  # with thinking on, the model writes this between its thoughts and its answer
DRAFTED_FROM = 8  # with a draft model, an answer of this many tokens must hold guesses. In the first real runs, one of only 4 did
STALL_S = 1.0  # a silence within an answer that is longer than this, and than STALL_TIMES the usual one, gets a warning
STALL_TIMES = 5
GPU_MHZ = 1950  # normal under load with an open lid: 366 of 372 readings on 2026-12-24, although Intel's library names a limit even then
SLOW_GPU = 0.9  # a reading below this share of it counts as slow. In that healthy session, under 2% of them did
LOW_POWER_W = 10  # with a closed lid, this laptop holds the whole chip at about 8 W instead of 28 W (2026-12-24)
# Some runs on the GPU were 4 to 16% slower from their first second on, probably because the free memory was broken up into small pages. Then every
# pass of 4 tokens took at least 4.4% longer (2026-12-25, research/stops.md). So before a run, the RAM is filled once, and a probe checks it.
PASS_MS = 176  # the limit for the probe, see check_memory(). Normal are 172 to 175 ms, by the measure of lowest()
PROBES = 3  # at most, then the run has failed
LAST = 20  # of its 40 passes decide. A load that is slow only in its first 25 passes or so does no harm to a long run
# So much RAM is filled once, but so much always stays free for other programs. With only 2 GiB left free, a running program was ended from outside on
# 25 December 2026 because the RAM was nearly full, so since then it is 10 GiB
FILL_MIB, LEAVE_MIB = 14336, 10240
REST_S = 10  # after the probe. With the STEADY_S that every wait takes at least, that makes 20 s
PROBE_LIMIT_S = 120  # it usually takes about 12 s
# The probe is the same for every setup: 40 passes of 4 tokens, with the flags of engines/patches/passes.py
PROBE = {"name": "probe", "n_prompt": [4], "n_gen": [], "n_depth": [], "repetitions": 40, "rep_delay_s": 0,
         "args": ["-dev", "Vulkan0", "-ngl", "99", "--progress"], "env": {}}
# The same passes in a real run: the server reads the last 4 tokens of every prompt in a pass of their own. The normal values come from rounds
# 1 and 2 of the official session. Its normal runs were within 0.6% of them, its slow ones at least 4.4% above (2026-12-25, research/stops.md).
NORMAL_MS = {"server-default": 175.0, "server-igpu-dflash": 176.3, "server-igpu-mtp45k-n3": 178.9,  # for any other setup: the highest of them
             "server-igpu-dflux-blocktime1": 176.5, "server-both-dflux-all": 153.4, "server-both-dflux-no-n10": 172.6,  # results/own-builds/plan.md
             "server-p12-dflux-all": 158.7, "server-p12-dflux-off": 177.4}  # results/confirm-own-builds/plan.md
SLOWER = 0.02  # a run whose passes took longer than normal by more than this had slow memory
ON_GPU_MIB = 4000  # with so many MiB of weights on the GPU, the 9B is there

# Flags the harness controls. Changing them through args would make the record wrong.
MANAGED = {"-m", "--model", "-hf", "-hfr", "--hf-repo", "-hff", "--hf-file", "-c", "--ctx-size", "--host",
           "--port", "-np", "--parallel", "-s", "--seed", "-n", "--n-gen", "--predict", "--n-predict", "-p",
           "--n-prompt", "-d", "--n-depth", "-r", "--repetitions", "-v", "--verbose", "-o", "--output", "--delay",
           "--no-warmup", "--cache-prompt", "--no-cache-prompt", "--cache-reuse", "-cram", "--cache-ram", "-cdisk",
           "--cache-disk", "--slot-save-path", "--context-shift", "-lv", "--verbosity",
           "--log-verbosity", "-pg", "-md", "--model-draft", "--spec-draft-model",
           # the same for OpenVINO's own server
           "--rest_port", "--rest_bind_address", "--model_path", "--model_name", "--task", "--draft_model_path",
           "--draft_source_model", "--enable_prefix_caching", "--log_level"}
ENV_PREFIXES = ("LLAMA_", "GGML_", "HF_", "OMP_", "KMP_", "OPENVINO_", "OV_")  # never inherited; a run may set them itself
BACKENDS = r"^(ggml-(cpu|vulkan|sycl|openvino)|openvino_intel_(cpu|gpu|npu)_plugin)"

MODES = ("standard", "chat", "parallel", "load", "answer")  # see README.md
FIELDS = {"engine": None, "build": "llama_cpp", "model": None, "draft_model": None, "track": None, "args": [], "env": {},
          "mode": "standard", "prompt_set": None, "caching": False, "disk_cache": False, "parallel": 1, "fresh_server": False,
          "guesses": None,  # tokens to draft per round, for OpenVINO's own server; llama-server has a flag for it
          "repetitions": None,  # None: the number for its prompt set, see repetitions()
          "thinking": False, "temperature": 0, "top_p": None, "top_k": None, "min_p": None}
OWN = {"row": None, "base": None, "note": None, "add": [],  # not inherited from the base run
       "to_beat": None}  # for a change in our own build: the best setup without it. Only a gain over that one counts
OPTIONAL = {"n_prompt", "n_gen", "n_depth", "bench_timeout_s"}


class RunError(Exception):
    """A run that must be recorded as failed."""
    stopped = False  # did somebody or something outside this program end the engine?


class AnswerTimeout(RunError):
    """One answer took too long. so_far holds what had arrived of it, in the form of a normal reply."""

    def __init__(self, message, so_far):
        super().__init__(message)
        self.so_far = so_far


# ---------------------------------------------------------------- small helpers

def stats(values):
    v = [x for x in values if x is not None]
    if not v:
        return None
    return {"n": len(v), "median": round(statistics.median(v), 3), "min": round(min(v), 3),
            "max": round(max(v), 3), "stdev": round(statistics.stdev(v), 3) if len(v) > 1 else None}


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def digest(prompt):
    """Identifies the text of a request, a prompt or a list of messages, without showing it."""
    return hashlib.sha256(json.dumps(prompt).encode()).hexdigest()


def differs(a, b, tolerance):
    return abs(a - b) > tolerance * max(abs(a), abs(b), 1e-9)


class Sanitizer:
    """Removes the project location, user profile, user name, computer name and public keys."""

    def __init__(self, root=str(ROOT), env=os.environ):
        profile = env.get("USERPROFILE", "")
        pairs = [(root, "<project>"), (profile, "<home>")]
        self.rules = []
        for text, tag in pairs:
            if text:
                # accept \, / and any number of escaped backslashes between the parts
                parts = [re.escape(p) for p in re.split(r"[\\/]+", text) if p]
                self.rules.append((re.compile(r"[\\/]+".join(parts), re.I), tag))
        names = {(env.get("COMPUTERNAME", ""), "<host>"), (env.get("USERNAME", ""), "<user>"),
                 (os.path.basename(profile), "<user>")}
        for text, tag in sorted(names, key=lambda n: -len(n[0])):
            if text:
                self.rules.append((re.compile(rf"(?<![A-Za-z0-9]){re.escape(text)}(?![A-Za-z0-9])", re.I), tag))
        self.rules.append((re.compile(r"ssh-ed25519 [A-Za-z0-9+/=]+"), "<public key>"))

    def __call__(self, x):
        if isinstance(x, str):
            for rx, tag in self.rules:
                x = rx.sub(lambda _: tag, x)
            return x
        if isinstance(x, dict):
            return {self(k): self(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [self(v) for v in x]
        return x


PRINTED = {
    "prompt": re.compile(r"prompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens.*?([\d.]+) tokens per second"),
    "gen": re.compile(r"(?<!prompt )\beval time =\s*([\d.]+) ms /\s*(\d+) tokens.*?([\d.]+) tokens per second"),
}


def printed_timings(text):
    """The last timing lines the engine printed: {"prompt": tok/s, "gen": tok/s}."""
    out = {}
    for key, rx in PRINTED.items():
        found = rx.findall(text)
        if found:
            out[key] = float(found[-1][2])
    return out


def printed_by_slot(text):
    """Every pair of timing lines the engine printed, per slot, in order: {slot: [{"prompt": tok/s, "gen": tok/s}]}."""
    out, open_ = {}, {}
    for line in text.splitlines():
        m = re.search(r"\bid\s+(\d+) \| task\s+(-?\d+) \|", line)
        found = printed_timings(line) if m else {}
        if "prompt" in found:
            open_[m[1], m[2]] = found
        elif "gen" in found:
            out.setdefault(int(m[1]), []).append({**open_.pop((m[1], m[2]), {}), **found})
    return out


def llama_metrics(ev):
    """Figures from llama-server's own final event, of /completion or of the chat endpoint.

    predicted_per_second divides by n-1 tokens, because the first token comes from the prompt pass.
    """
    t = ev["timings"]
    drafted, accepted = t.get("draft_n"), t.get("draft_n_accepted")
    stop = ev.get("stop_type") or next((c.get("finish_reason") for c in ev.get("choices") or []), None)
    return {"prompt_tokens": t["prompt_n"] + t["cache_n"], "prompt_tokens_cached": t["cache_n"],
            "prompt_ms": t["prompt_ms"], "prompt_tps": t["prompt_per_second"],
            "gen_tokens": t["predicted_n"], "gen_ms": t["predicted_ms"], "gen_tps": t["predicted_per_second"],
            "draft_tokens": drafted, "draft_accepted": accepted,
            "stop_reason": "limit" if stop == "length" else stop, "engine_timings": t}


def ovms_metrics(ev):
    """The same keys from the last event of OpenVINO's own server. It counts tokens but reports no times, see OpenVinoServer."""
    u = ev["usage"]
    unknown = ("prompt_ms", "prompt_tps", "gen_ms", "gen_tps", "draft_tokens", "draft_accepted", "stop_reason", "engine_timings")
    return {**dict.fromkeys(unknown), "prompt_tokens": u["prompt_tokens"], "gen_tokens": u["completion_tokens"],
            "prompt_tokens_cached": u["prompt_tokens_details"]["cached_tokens"]}


def quarters(arrived, tokens):
    """Writing speed in the first and in the last quarter of an answer, from the arrival times of its pieces.

    (None, None) if the engine did not send about one piece per token, or if the answer is too short."""
    part = len(arrived) // 4
    if part < 8 or differs(len(arrived), tokens, 0.03):
        return None, None
    first, last = arrived[part] - arrived[0], arrived[-1] - arrived[-1 - part]
    return (part / first, part / last) if first > 0 and last > 0 else (None, None)


def round_starts(arrived, tokens):
    """Positions of the pieces that begin a new round, which takes longer than an average token."""
    gap = max((arrived[-1] - arrived[0]) / tokens / 4, SAME_ROUND_S)
    return [i for i, t in enumerate(arrived) if i == 0 or t - arrived[i - 1] > gap]


def silences(arrived, drafted):
    """(longest, usual) time in seconds between two tokens, or two rounds with drafting. (None, None) if the answer is too
    short. A long one shows that something other than writing took place, such as compiling GPU code or waiting for the SSD."""
    waits = [b - a for a, b in zip(arrived, arrived[1:])]
    rounds = [w for w in waits if w > SAME_ROUND_S]
    if len(rounds) >= MIN_ROUNDS:
        return max(rounds), statistics.median(rounds)
    return (max(waits), SAME_ROUND_S) if len(waits) >= 32 and not drafted else (None, None)  # a very fast engine


def quarters_of_rounds(arrived, counts, tokens):
    """The same with drafting, where all accepted guesses of a round arrive at once. Returns (first, last, why not).

    arrived and counts belong together: when each piece came, and how many tokens the engine had written by then.
    Counting starts and stops only where a round ends. Anywhere else, the time of a whole round would be set against
    a part of its tokens. The last round is left out, because the end of the answer cuts it short."""
    if None in counts:
        if differs(len(arrived), tokens, 0.03):
            return None, None, "the engine did not say how many tokens each piece holds"
        counts = range(1, len(arrived) + 1)
    if tokens < 32 or len(arrived) < 2:
        return None, None, "the answer has under 32 tokens"
    begins = round_starts(arrived, tokens)
    ends = [(arrived[i], counts[after - 1]) for i, after in zip(begins, [*begins[1:], len(arrived)])][:-1]
    part, last = tokens // 4, len(ends) - 1
    a = next((i for i, (_, n) in enumerate(ends) if n - ends[0][1] >= part), None)
    b = next((i for i in range(last, -1, -1) if ends[last][1] - ends[i][1] >= part), None)
    if a is None or b is None or a > b or min(a, last - b) < MIN_ROUNDS:
        return None, None, f"a quarter of the answer has under {MIN_ROUNDS} drafting rounds"
    return *((ends[y][1] - ends[x][1]) / (ends[y][0] - ends[x][0]) for x, y in ((0, a), (b, last))), None


def token_ids(ids, tokens, stop_reason):
    """The answer as the engine's token IDs, for the near-tie check, or None if some are missing. ids: {position: ID}.

    If a character needs several tokens, the engine only sends the last of them. The token that ends the answer may be missing."""
    if list(ids) != list(range(1, len(ids) + 1)) or len(ids) < tokens - (stop_reason == "eos"):
        return None
    return " ".join(map(str, ids.values()))


def split_thinking(pieces, counts, tokens):
    """(tokens of thinking, tokens of the answer). The mark between the two counts as thinking. Without it, the answer never began.

    pieces and counts belong together: the text of each piece, and how many tokens the engine had written by then."""
    end = "".join(pieces).find(END_OF_THINKING)
    if end < 0:
        return tokens, 0
    lengths = itertools.accumulate(map(len, pieces))
    at = next(i for i, n in enumerate(lengths) if n >= end + len(END_OF_THINKING))
    thought = counts[at] or at + 1  # by the engine's count, or about one token per piece
    return thought, tokens - thought


def read_event(ev):
    """(answer text, thinking text, is it the final event) for one streamed event."""
    if "choices" in ev:
        delta = (ev["choices"][0].get("delta") or {}) if ev["choices"] else {}
        ended = "timings" in ev or bool(ev.get("usage"))  # OpenVINO's server ends with token counts instead of timings
        return delta.get("content") or "", delta.get("reasoning_content") or "", ended
    return ev.get("content") or "", "", bool(ev.get("stop"))


# ---------------------------------------------------------------- configuration

def merge_args(args, add):
    """args with each flag in add replaced or appended, so a run differs from its base only in those flags."""
    def groups(tokens):
        out = []
        for t in tokens:
            if re.match(r"--?[A-Za-z]", t):
                out.append([t])
            else:
                out[-1].append(t)
        return out
    new = {g[0]: g for g in groups(add)}
    merged = [new.pop(g[0], g) for g in groups(args)]
    return [t for g in [*merged, *new.values()] for t in g]


def spec_types(run):
    return {t for x in re.findall(r"--spec-type[ =](\S+)", " ".join(run["args"])) for t in x.split(",")}


def drafts(run):
    """True if the engine may write several tokens at once."""
    return bool(run["draft_model"] or spec_types(run) or "--spec-default" in run["args"])


def learns(run):
    """True if the engine's drafting remembers text from earlier requests. Repeating a prompt would then
    draft from its own earlier answer and look faster than it is."""
    return bool(spec_types(run) & {"ngram-mod", "ngram-cache", "ngram-map-k", "ngram-map-k4v"}) or \
        "--spec-default" in run["args"]


def config_problem(cfg, run, change=None):
    """Why this run may not be used, or None. change: the variation it has."""
    server, ovms = run["engine"] == "llama-server", run["engine"] == "ovms"
    unknown = set(run) - set(cfg["defaults"]) - set(FIELDS) - set(OWN) - OPTIONAL - {"name"}
    if unknown:
        return f"unknown field {', '.join(sorted(unknown))}"
    if run["engine"] not in ENGINES:
        return f"unknown engine {run['engine']}"
    if run["build"] not in cfg["engines"]:
        return f"unknown build {run['build']}"
    if ovms != (run["build"] == "ovms"):
        return "the engine ovms and the build ovms only go together"
    for key in ("model", "draft_model"):
        if run[key] is not None and run[key] not in cfg["models"]:
            return f"unknown {key} {run[key]}"
    if run["model"] is None:
        return "no model"
    if run["mode"] not in MODES or not server and run["mode"] != "standard":
        return f"mode {run['mode']!r} does not exist for {run['engine']}"
    if run["prompt_set"] not in cfg["prompt_sets"]:
        return f"unknown prompt_set {run['prompt_set']}"
    if (run["caching"] or run["disk_cache"]) and run["mode"] != "chat":
        return 'cached prompts are allowed only with mode = "chat"'
    if run["disk_cache"] and not run["caching"]:
        return "disk_cache needs caching = true"
    if run["parallel"] != 1 and run["mode"] != "parallel":
        return 'parallel needs mode = "parallel"'
    if run["draft_model"] and run["engine"] == "llama-bench":
        return "llama-bench cannot measure speculative decoding; use llama-server"
    if run["draft_model"] and server and not spec_types(run):
        return "a draft model without --spec-type is silently ignored by the engine"
    if (run["guesses"] is not None) != bool(ovms and run["draft_model"]):
        return "guesses is for ovms with a draft model, and needed there; llama-server has --spec-draft-n-max"
    usual, longer = dict(cfg["defaults"]), (change or {}).get("headline_minutes", 0)
    if longer > usual.get("headline_minutes", 0):  # only a variation may do that: both sides of a comparison have it
        usual["headline_minutes"] = longer
    for key in ("warmup", "rep_delay_s", "start_temp_c", "start_load_pct", "headline_warmup_minutes", "headline_minutes"):
        if run.get(key) != usual.get(key) and not cfg["models"][run["model"]].get("smoke"):
            return f"{key} has to be the same for every run, or they cannot be compared"
    if not run.get("request_limit_s", 1) > 0:
        return "request_limit_s must be above 0"
    if (run["thinking"] or run["temperature"]) and not (server and run["mode"] == "standard"):
        return 'thinking and temperature can only be set for llama-server with mode = "standard"; in mode "answer" the flags decide ' \
               "about thinking"
    if run["fresh_server"] and run["mode"] != "standard":
        return "drafting that remembers earlier requests can only be measured with mode = \"standard\""
    for a in run["args"]:
        if a == "--no-warmup" and run["build"] == "openvino":
            continue  # its own warm-up would leave a second copy of the model in RAM; warm_up() does the job
        if a.split("=")[0] in MANAGED:
            return f"{a} is set by the harness; use the config field instead"
    switches = {k for e in cfg["engines"].values() for k in e.get("switches", {})}
    for k in run["env"]:
        if not k.startswith(ENV_PREFIXES):
            return f"environment variable {k} is not allowed here"
        if k in switches and k not in cfg["engines"][run["build"]].get("switches", {}):
            return f"{k} is a switch of our own build; the build {run['build']} would ignore it"
    if run["to_beat"] is not None and run["to_beat"] not in cfg["runs"]:
        return f"to_beat names the unknown run {run['to_beat']}"
    active = [k for k, off in cfg["engines"][run["build"]].get("switches", {}).items() if run["env"].get(k, off) != off]
    if server and active and run["to_beat"] is None:
        return f"{active[0]} is on, so to_beat has to name the best setup without that change. Only a gain over that one counts"
    return None


def load_config(path=BENCH / "config.toml"):
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    for name, ids in cfg["prompt_sets"].items():
        if any(p.startswith(HELD_OUT) for p in ids):
            raise SystemExit(f"prompt set {name}: held-out prompts are used only through --final")
    raw, done = cfg["runs"], {}

    def resolve(name, seen):
        """The complete settings of a run: those of its base, with its own on top."""
        if name in done:
            return done[name]
        run, base = raw[name], raw[name].get("base")
        if base is None:
            start = {**FIELDS, **cfg["defaults"]}
        elif base not in raw or base in seen:
            raise SystemExit(f"{name}: unknown or circular base {base}")
        else:
            start = {k: v for k, v in resolve(base, {*seen, base}).items() if k not in OWN}
        merged = {**start, **OWN, **run, "env": {**start["env"], **run.get("env", {})}, "name": name}
        # Every switch of our own build is written out in every run, also while it is off.
        merged["env"] = {**cfg["engines"].get(merged["build"], {}).get("switches", {}), **merged["env"]}
        merged["args"] = merge_args(merged["args"], merged.pop("add"))
        merged["fresh_server"] = merged["fresh_server"] or learns(merged)
        problem = config_problem(cfg, merged)
        if problem:
            raise SystemExit(f"{name}: {problem}")
        done[name] = merged
        return merged

    cfg["runs"] = {name: resolve(name, {name}) for name in raw}
    return cfg


def find_run(cfg, name):
    """A configured run, or NAME+VARIATION: the same run with one change from [variations]. None if there is no such run."""
    base, plus, extra = name.partition("+")
    run, change = cfg["runs"].get(base), cfg.get("variations", {}).get(extra)
    if run is None or not plus:
        return run
    if change is None or run["engine"] != "llama-server" or run["mode"] != "standard":
        return None
    run = {**run, **change, "name": name, "base": base, "note": None}
    problem = config_problem(cfg, run, change)
    if problem:
        raise SystemExit(f"{name}: {problem}")
    return run


def repetitions(cfg, run):
    """How often a run asks each of its prompts, or repeats each llama-bench test."""
    usual = cfg["repetitions"]
    return run["repetitions"] or usual.get(run["prompt_set"] if run["engine"] != "llama-bench" else None, usual["default"])


def server_args(cfg, run):
    models = cfg["models"]
    draft = ["-md", models[run["draft_model"]]["path"]] if run["draft_model"] else []
    cache = [] if run["caching"] else ["--no-cache-prompt", "--cache-ram", 0]
    disk = ["--slot-save-path", (WORK / "slots").relative_to(ROOT).as_posix()] if run["disk_cache"] else []
    # With separate chats the engine divides the context between them.
    args = ["-m", models[run["model"]]["path"], *draft, "-c", run["context"] * run["parallel"], "-np", run["parallel"],
            "--host", "127.0.0.1", "--port", cfg["engines"][run["build"]]["port"], "--seed", run["seed"], *cache, *disk,
            "--offline", "--no-ui", "-lv", 4, *run["args"]]
    return [str(a) for a in args]


def bench_args(cfg, run):
    def several(key):
        return ",".join(map(str, run.get(key) or [0]))
    depth = ["-d", several("n_depth")] if run.get("n_depth") else []
    args = ["-m", cfg["models"][run["model"]]["path"], "-p", several("n_prompt"), "-n", several("n_gen"), *depth,
            "-r", run["repetitions"], "--delay", run["rep_delay_s"], "-o", "jsonl", "--offline", "-v", *run["args"]]
    return [str(a) for a in args]


def ovms_args(cfg, run):
    """OpenVINO's own server has no setting for the context: its memory for the chat grows as needed. The question itself carries
    the number of guesses, the seed and the limit for the answer."""
    def folder(model):
        return ROOT / cfg["models"][model]["path"]
    draft = ["--draft_model_path", folder(run["draft_model"])] if run["draft_model"] else []
    args = ["--rest_port", cfg["engines"][run["build"]]["port"], "--rest_bind_address", "127.0.0.1", "--model_path", folder(run["model"]),
            "--model_name", run["model"], "--task", "text_generation", *draft, "--enable_prefix_caching", "false", "--log_level", "INFO",
            *run["args"]]
    return [str(a) for a in args]


ARGS = {"llama-server": server_args, "llama-bench": bench_args, "ovms": ovms_args}


def untried(cfg, run):
    """Flags and variables of this run that are listed in the config as never tried with this engine build."""
    args, found = ARGS[run["engine"]](cfg, run), []
    for entry in cfg.get("untried", []):
        flag, _, value = entry.partition(" ")
        if flag in run["env"] or any(a == flag and (not value or args[i + 1:i + 2] == [value]) for i, a in enumerate(args)):
            found.append(entry)
    return found


def sha256_folder(folder):
    """One hash for all files of a folder: that of the list "sha256sum -t" prints for them, sorted by path."""
    files = sorted((p.relative_to(folder).as_posix(), p) for p in folder.rglob("*") if p.is_file())
    return hashlib.sha256("".join(f"{sha256_file(p)}  {name}\n" for name, p in files).encode()).hexdigest()


def resolve_model(cfg, name, needs_template):
    """The model file, or the folder in the case of OpenVINO's own server, once its hash is right."""
    m = dict(cfg["models"][name], name=name)
    m["file"] = ROOT / m["path"]
    folder = m["file"].is_dir()
    if not folder and not m["file"].is_file():
        raise RunError(f"model file not found: {m['path']}. Not downloaded yet? Source: {m.get('source')}")
    if needs_template and not (m.get("prompt_prefix") and m.get("prompt_suffix")):
        raise RunError(f"models.{name} needs prompt_prefix and prompt_suffix")
    m["size_bytes"] = sum(p.stat().st_size for p in (m["file"].rglob("*") if folder else [m["file"]]) if p.is_file())
    m["actual_sha256"] = (sha256_folder if folder else sha256_file)(m["file"])
    if not m.get("sha256"):
        raise RunError(f"models.{name}.sha256 is empty; the file has {m['actual_sha256']}")
    if m["sha256"].lower() != m["actual_sha256"]:
        raise RunError(f"model hash mismatch: expected {m['sha256']}, file has {m['actual_sha256']}")
    return m


# ---------------------------------------------------------------- prompts

def conversation(text):
    """A chat file: blocks starting with @system, @user or @assistant, and @cut NAME blocks. A cut holds a
    question; asked at that point of the chat, it makes one long prompt. Returns (messages, {cut: messages})."""
    parts = re.split(r"^@(system|user|assistant|cut [\w-]+)[ \t]*\n", text + "\n", flags=re.M)
    messages, cuts = [], {}
    for mark, body in zip(parts[1::2], parts[2::2]):
        if mark.startswith("cut "):
            cuts[mark[4:]] = [*messages, {"role": "user", "content": body.strip()}]
        else:
            messages.append({"role": mark, "content": body.strip()})
    return messages, cuts


def load_prompt(prompt_id, final=False):
    """The text of prompts/<id>.txt. For long/SIZE: the messages of prompts/long/chat.txt up to that cut. For exam/ID and exam-2/ID: a
    question from the file with that name."""
    if not re.fullmatch(r"[a-z0-9-]+(/[a-z0-9-]+)?", prompt_id):
        raise RunError(f"bad prompt name {prompt_id!r}")
    folder, _, name = prompt_id.rpartition("/")
    if folder == HELD_OUT and not final:
        raise RunError(f"{prompt_id} is reserved for the final confirmation and needs --final")
    if name in exam.QUESTIONS.get(folder, ()):
        return exam.QUESTIONS[folder][name]["ask"]
    path = BENCH / "prompts" / (f"{folder}/chat.txt" if folder == "long" else f"{prompt_id}.txt")
    if not path.is_file():
        raise RunError(f"prompt file not found: prompts/{prompt_id}.txt")
    text = path.read_text(encoding="utf-8").strip()
    if folder != "long":
        return text
    cuts = conversation(text)[1]
    if name not in cuts:
        raise RunError(f"prompts/long/chat.txt has no cut named {name}")
    return cuts[name]


def tagged(text, number, word="Request"):
    """The unique first line stops an engine reusing the previous prompt.

    The number depends only on repetition and prompt, so every engine sees identical text."""
    return f"[{word} {number:06d}]\n\n{text}"


def render(model, prompt_id, number, final=False):
    """The finished prompt for a single question. Those of an exam have no number in front, because each is asked only once."""
    text = load_prompt(prompt_id, final)
    if prompt_id.partition("/")[0] not in exam.QUESTIONS:
        text = tagged(text, number)
    return f"{model['prompt_prefix']}{text}{model['prompt_suffix']}"


# ---------------------------------------------------------------- engines

class Engine:
    """Base for one engine. To add another: subclass it, then register it in ENGINES.

    A server needs start(), prompt(), complete() and chat(). metrics() must return the keys of
    llama_metrics(). Check how the new engine counts cached tokens and the first token.
    """
    image = "llama-server.exe"  # the process that does the inference
    metrics = staticmethod(llama_metrics)
    held_back = 0  # tokens whose text a server keeps back until more are written
    guesses_in_log = False  # does only its log say how many guesses it made?

    def __init__(self, cfg, run, model, draft, tag):
        self.cfg, self.run, self.model, self.draft = cfg, run, model, draft
        self.conf = cfg["engines"][run["build"]]
        self.dir = ROOT / self.conf["dir"]
        self.port = self.conf["port"]
        self.log_path = WORK / f"{tag}.engine.log"
        self.out_path = WORK / f"{tag}.stdout.jsonl"
        self.proc = self.conn = self.log = self.out = None
        self.command, self.peak = [], {}
        self.started = self.ready_s = None

    def env(self):
        e = {k: v for k, v in os.environ.items() if not k.upper().startswith(ENV_PREFIXES)}
        e.update(self.run["env"])
        return e

    def exe(self, name):
        p = self.dir / name
        if not p.is_file():
            raise RunError(f"engine file not found: {self.conf['dir']}/{name}. Not downloaded yet? "
                           f"Source: {self.conf.get('source')}")
        return p

    def ask_version(self, program, start):
        """What the program itself says about its version: the lines that begin like this."""
        r = subprocess.run([str(self.exe(program)), "--version"], capture_output=True, text=True,
                           errors="replace", timeout=60, env=self.env(), cwd=ROOT, creationflags=0x08000000)
        return ", ".join(x.strip() for x in (r.stderr + r.stdout).splitlines() if x.startswith(start))

    def version(self):
        """Ask the binary itself and compare with the config."""
        line = self.ask_version("llama-server.exe", "version")
        if not re.search(rf"\bbuild {re.escape(self.conf['version'])}\b", line):
            raise RunError(f"expected llama.cpp build {self.conf['version']}, got: {line!r}")
        return line

    def own_build(self):
        """What is our own in this engine folder, or None for an official build: the changed file with its hash, and the switch of
        every change with the value it has in this run, the one that means off, and whether it is active. If several files are changed,
        config.toml lists them in own_files, with the hashes of those that were tested. A name with a / is a file beside the model, which
        a switch names. Then sha256 stands for all of them together, so any other file makes another build."""
        several, files = self.conf.get("own_files"), {}
        if not several and "own_dll" not in self.conf:
            return None
        for name, tested in (several or {self.conf["own_dll"]: None}).items():
            if "/" in name and not (ROOT / name).is_file():
                raise RunError(f"file not found: {name}, see models/MANIFEST.md")
            found = files[name] = sha256_file(ROOT / name if "/" in name else self.exe(name))
            official = ROOT / self.cfg["engines"]["llama_cpp"]["dir"] / name
            if official.is_file() and sha256_file(official) == found:  # it would ignore every switch without a word
                raise RunError(f"{self.conf['dir']}/{name} is the official file, not our own build")
            if tested not in (None, found):
                raise RunError(f"{name} is not the file that was tested: its hash begins with {found[:16]}, the one in config.toml with {tested[:16]}")
        off = self.conf.get("switches", {})
        now = {k: self.run["env"][k] for k in off}
        own = {"dll": ", ".join(files), "sha256": found, "switches": now, "off": dict(off), "active": [k for k in off if now[k] != off[k]]}
        if "proof" in self.conf:  # what else the log has to say while one of these switches is on, see confirm_switches()
            own["proof"] = {k: texts for k, texts in self.conf["proof"].items() if k in own["active"]}
        if several:
            strange = [now[k] for k in own["active"] if re.search(r"[/\\]", now[k]) and now[k] not in files]
            if strange:
                raise RunError(f"{strange[0]} is not in own_files of config.toml, so nobody knows whether it was tested")
            own.update(files=files, sha256=hashlib.sha256("".join(files.values()).encode()).hexdigest())
        return own

    def launch(self, cmd):
        self.command = [str(c) for c in cmd]
        self.log = open(self.log_path, "ab")  # append: a run may start the server several times
        self.out = open(self.out_path, "wb") if self.run["engine"] == "llama-bench" else self.log
        self.started, self.ready_s = time.perf_counter(), None
        self.proc = winsys.Proc(self.command, self.out, self.log, self.env(), str(ROOT))

    def log_text(self, offset=0):
        if not self.log_path.exists():
            return ""
        with open(self.log_path, "rb") as f:
            f.seek(offset)
            return f.read().decode("utf-8", "replace")

    def alive(self):
        """Raises an error if the engine has ended. A server that is ready never ends by itself, so its exit code tells a crash from
        somebody who ended it. That matters in the final confirmation: there, a run that was stopped by hand blocks the comparison."""
        code = self.proc.popen.poll()
        if code is None:
            return
        if self.ready_s is not None and code in ENDED_BY_HAND:
            e = RunError(f"the engine was ended from outside (exit code {code})")
            e.stopped = True
            raise e
        tail = " | ".join(self.log_text().strip().splitlines()[-5:])
        raise RunError(f"engine exited with code {code}: {tail}")

    def lost(self, e):
        """The error after a lost connection: what became of the engine, or this one if it still runs."""
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.proc.popen.wait(ENDING_S)
        self.alive()
        return RunError(f"request failed: {e!r}")

    # -- HTTP, for the two servers

    def http(self, method, path, body=None, timeout=60):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            data = json.dumps(body) if body is not None else None
            c.request(method, path, data, {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read()
        except OSError as e:
            if self.ready_s is None:  # it is still loading, and wait_ready() tries again
                raise
            raise self.lost(e) from e
        finally:
            c.close()

    def wait_ready(self, path, answer=b""):
        """Wait until the server says so, then prove that the listener is the process we started."""
        end = time.time() + self.run["load_timeout_s"]
        while True:
            self.alive()
            try:
                status, body = self.http("GET", path, timeout=5)
                if status == 200 and answer in body:
                    self.ready_s = time.perf_counter() - self.started
                    break
            except OSError:
                pass
            if time.time() > end:
                raise RunError("engine did not become ready in time")
            time.sleep(0.05)
        own, seen = set(self.proc.pids()), winsys.listeners(self.port)
        if not seen or not seen <= own:
            raise RunError(f"port {self.port} is not served by the process this harness started")

    def check_port_free(self):
        if winsys.listeners(self.port):
            raise RunError(f"port {self.port} is already in use; nothing was started or stopped")

    def give_up(self, over):
        """Called by a timer when an answer has reached its time limit. Ending the engine closes the connection, and so
        the loop that reads the answer, even if the engine is stuck without a word. The loop itself has nothing extra to
        do while it takes the times."""
        over.set()
        self.proc.kill()

    def send(self, path, payload, need_text=True, prompt=None):
        """One streamed request. Returns metrics, the text included, and the engine's final event. prompt: the finished prompt, if the
        server makes it itself. Its hash is recorded, so that compare can see whether two engines got the same one."""
        silence, limit = self.run["request_timeout_s"], self.run["request_limit_s"]
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=silence)
        first = last = final = reason = watch = r = None
        text, thinking, arrived, counts, ids = [], [], [], [], {}
        over, silent = threading.Event(), False
        try:
            c.connect()
            watch = threading.Timer(limit, self.give_up, (over,))
            watch.daemon = True
            watch.start()
            t0 = time.perf_counter()
            c.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
            r = c.getresponse()
            if r.status != 200:
                raise RunError(f"HTTP {r.status}: {r.read(500).decode('utf-8', 'replace')}")
            for raw in r:
                now = time.perf_counter()
                line = raw.strip()
                if line.startswith(b"data:"):
                    line = line[5:].strip()
                if not line.startswith(b"{"):
                    if line.startswith(b"error"):
                        raise RunError(line.decode("utf-8", "replace"))
                    continue
                ev = json.loads(line)
                if ev.get("error"):
                    raise RunError(f"engine error: {ev['error']}")
                piece, thought, ended = read_event(ev)
                for token in ev.get("tokens") or ():
                    ids[ev.get("tokens_predicted")] = token
                reason = next((x["finish_reason"] for x in ev.get("choices") or [] if x.get("finish_reason")), reason)
                if piece or thought:
                    first = first or now
                    last = now
                    arrived.append(now)
                    counts.append(ev.get("tokens_predicted"))
                    text.append(piece)
                    thinking.append(thought)
                if ended:
                    final = ev
            wall = time.perf_counter() - t0
        except (OSError, http.client.HTTPException, json.JSONDecodeError) as e:
            silent = watch is not None and isinstance(e, TimeoutError)
            if not silent and not over.is_set():
                raise self.lost(e) from e
            wall = time.perf_counter() - t0
        finally:
            if watch:
                watch.cancel()
            if r:
                r.close()  # still open if the answer was cut off
            c.close()
        out = "".join(text)
        said = {"ttft_ms": (first - t0) * 1e3 if first else None, "wall_ms": wall * 1e3,
                "prompt_sha256": digest(prompt or payload.get("prompt") or payload["messages"]),
                "output_sha256": hashlib.sha256(out.encode()).hexdigest(), "output_text": out,
                **({"thinking_text": "".join(thinking)} if any(thinking) else {})}
        if silent or over.is_set():
            n = next((x for x in reversed(counts) if x), len(arrived))  # by the engine's count, or about one per piece
            raise AnswerTimeout(f"timeout, {f'no output for {silence:g}' if silent else f'not finished after {limit:g}'} s, "
                                f"{n} tokens so far", {"stop_reason": "timeout", "gen_tokens": n, **said})
        if final is None or first is None and need_text:
            raise RunError("the engine returned no text or no final event")
        m = {**self.metrics(final), **said}
        if m["stop_reason"] is None:  # the chat endpoint may send it before its final event
            m["stop_reason"] = "limit" if reason == "length" else reason
        if m["stop_reason"] is None:
            raise RunError("the engine did not say why the answer ended")
        n = m["gen_tokens"]
        m["output_token_ids"] = token_ids(ids, n, m["stop_reason"])
        if self.run.get("thinking"):
            m["thinking_tokens"], m["answer_tokens"] = split_thinking(text, counts, n)
            m["answer_s"] = None if m["stop_reason"] == "limit" else wall  # the whole wait, from the request to the last word
        # So many tokens were written when the first text came. If a drafting round came with it, all of its pieces count.
        there = self.held_back + sum(t - first <= SAME_ROUND_S for t in arrived) if self.held_back else 1
        m["gen_tps_client"] = (n - there) / (last - first) if first and n > there and last > first else None
        if drafts(self.run):
            m["first_quarter_tps"], m["last_quarter_tps"], m["quarter_note"] = quarters_of_rounds(arrived, counts, n)
        else:
            m["first_quarter_tps"], m["last_quarter_tps"] = quarters(arrived, n)
        m["longest_wait_s"], m["usual_wait_s"] = silences(arrived, drafts(self.run))
        m["printed_prompt_tps"] = m["printed_gen_tps"] = None
        return m, final

    def add_printed(self, replies, offset):
        """Adds the speeds the engine printed in its log since offset, to compare them with what it reported.

        replies: (metrics, final event) in the order they ended. A slot serves one request at a time, so
        its n-th reply belongs to its n-th pair of timing lines."""
        end = time.time() + 5  # the lines are written just after the reply
        while True:
            printed = printed_by_slot(self.log_text(offset))
            if sum(map(len, printed.values())) >= len(replies) or time.time() > end:
                break
            time.sleep(0.05)
        for m, event in replies:
            slot = event.get("id_slot", next(iter(printed), None) if len(replies) == 1 else None)
            if printed.get(slot):
                speeds = printed[slot].pop(0)
                m["printed_prompt_tps"], m["printed_gen_tps"] = speeds.get("prompt"), speeds.get("gen")

    def stop(self):
        left = []
        if self.proc:
            self.peak = max(self.peak, self.proc.peak(self.image) or {}, key=lambda p: p.get("peak_working_set_mib", 0))
            left = self.proc.stop()
        for f in {self.log, self.out} - {None}:
            f.close()
        return left

    def restart(self):
        left = self.stop()
        if left:
            raise RunError(f"an engine process did not stop: {left}")
        self.start()


class LlamaServer(Engine):
    def start(self):
        self.check_port_free()
        if self.run["disk_cache"]:
            (WORK / "slots").mkdir(exist_ok=True)
        self.launch([self.exe("llama-server.exe"), *server_args(self.cfg, self.run)])
        self.wait_ready("/health")
        self.check_template()

    def apply_template(self, messages, thinking=False):
        status, body = self.http("POST", "/apply-template", {
            "messages": messages, "chat_template_kwargs": {"enable_thinking": thinking}})
        text = json.loads(body).get("prompt") if status == 200 else None
        if not text:
            raise RunError(f"/apply-template failed: HTTP {status}: {body[:300].decode('utf-8', 'replace')}")
        return text

    def check_template(self):
        """The configured prompt format must equal what the model's own chat template produces."""
        want = self.apply_template([{"role": "user", "content": "TEST"}])
        got = f"{self.model['prompt_prefix']}TEST{self.model['prompt_suffix']}"
        if got != want:
            raise RunError(f"prompt_prefix/prompt_suffix differ from the model's template: {got!r} vs {want!r}")

    def prompt(self, prompt_id, number, final=False):
        """The finished prompt. Long chats and thinking go through the model's own chat template."""
        long, thinking = prompt_id.startswith("long/"), self.run["thinking"]
        if not long and not thinking:
            return render(self.model, prompt_id, number, final)
        text = load_prompt(prompt_id, final)
        first, *rest = text if long else [{"role": "user", "content": text}]
        return self.apply_template([dict(first, content=tagged(first["content"], number)), *rest], thinking)

    def body(self, max_tokens, number=0):
        r = self.run
        # Random answers need another seed for every request. Otherwise repeats of a prompt draw the same random numbers
        # and come out nearly identical.
        random = {"seed": r["seed"] + number, **{k: r[k] for k in ("top_p", "top_k", "min_p") if r[k] is not None}}
        return {"n_predict": max_tokens or r["max_tokens"], "temperature": r["temperature"], "seed": r["seed"],
                "repeat_penalty": 1.0, "cache_prompt": r["caching"], "stream": True, **(random if r["temperature"] else {})}

    def complete(self, prompt, max_tokens=None, need_text=True, number=0):
        return self.send("/completion", {"prompt": prompt, **self.body(max_tokens, number)}, need_text)

    def ask_json(self, path, body):
        status, reply = self.http("POST", path, body, self.run["request_timeout_s"])
        if status != 200:
            raise RunError(f"{path} failed: HTTP {status}: {reply[:300].decode('utf-8', 'replace')}")
        return json.loads(reply)

    def tokens(self, text):
        """The token IDs of a text."""
        return self.ask_json("/tokenize", {"content": text, "add_special": False, "parse_special": False})["tokens"]

    def likeliest(self, prompt, token_ids, count):
        """The likeliest next tokens after prompt and token_ids, best first: [(token ID, text, probability)]."""
        reply = self.ask_json("/completion", {**self.body(1), "prompt": [prompt, *token_ids], "stream": False, "n_probs": count})
        return [(t["id"], t["token"], math.exp(t["logprob"])) for t in reply["completion_probabilities"][0]["top_logprobs"]]

    def chat(self, messages, max_tokens=None, need_text=True, thinking=False):
        """thinking=False turns it off for this request; None leaves it to the server's flags."""
        extra = {} if thinking is None else {"chat_template_kwargs": {"enable_thinking": thinking}}
        body = self.body(max_tokens)
        return self.send("/v1/chat/completions", {"messages": messages, "max_tokens": body.pop("n_predict"), **extra, **body},
                         need_text)

    def slot(self, action):
        """Save or restore the chat's cache on disk. Returns the milliseconds it took."""
        t0 = time.perf_counter()
        status, body = self.http("POST", f"/slots/0?action={action}", {"filename": "chat.bin"}, self.run["request_timeout_s"])
        if status != 200:
            raise RunError(f"slot {action} failed: HTTP {status}: {body[:300].decode('utf-8', 'replace')}")
        return (time.perf_counter() - t0) * 1e3


class OpenVinoServer(Engine):
    """OpenVINO's own server, for row 15: another engine with a model file of its own, which is a folder.

    It counts tokens but reports no times. So its writing speed comes from the harness's clock, and compare uses that clock for
    both sides. Only its chat endpoint can be used, and only its log says how many guesses were accepted."""
    image = "ovms.exe"
    metrics = staticmethod(ovms_metrics)
    held_back = 2  # the text of a token leaves the server when two more are written, or when a line ends
    guesses_in_log = True
    drafted = re.compile(r"Generated tokens by draft model: (\d+)\s+Accepted token rate, %: ([\d.]+)")

    def env(self):
        """The two folders are those of its own setupvars.bat. At this log level it prints accepted guesses and its real settings.
        That is the same in every run, whether it drafts or not."""
        python = self.dir / "python"
        return {**super().env(), "PYTHONHOME": str(python), "PATH": f"{self.dir};{python};{os.environ['SystemRoot']}\\System32",
                "OPENVINO_LOG_LEVEL": "2", "OPENVINO_TELEMETRY_OPTOUT": "1"}

    def version(self):
        text = self.ask_version(self.image, "OpenVINO")
        if f"OpenVINO Model Server {self.conf['version']}" not in text:
            raise RunError(f"expected OpenVINO Model Server {self.conf['version']}, got: {text!r}")
        return text

    def start(self):
        self.check_port_free()
        self.launch([self.exe(self.image), *ovms_args(self.cfg, self.run)])
        self.wait_ready("/v1/config", b'"AVAILABLE"')

    def prompt(self, prompt_id, number, final=False):
        if prompt_id.startswith("long/"):
            raise RunError("the long chats are not built for OpenVINO's own server yet")
        return render(self.model, prompt_id, number, final)

    def complete(self, prompt, max_tokens=None, need_text=True, number=0):
        """The server puts the chat format around a question by itself, so it gets the bare question. Whether the result is the
        prompt that llama.cpp gets shows in the number of prompt tokens, which compare checks."""
        m, r = self.model, self.run
        question = prompt.removeprefix(m["prompt_prefix"]).removesuffix(m["prompt_suffix"])
        guesses = {"num_assistant_tokens": r["guesses"]} if r["guesses"] else {}
        return self.send("/v3/chat/completions", {
            "model": m["name"], "messages": [{"role": "user", "content": question}], "max_tokens": max_tokens or r["max_tokens"],
            "temperature": r["temperature"], "seed": r["seed"], "repetition_penalty": 1.0,
            "chat_template_kwargs": {"enable_thinking": False}, **guesses, "stream": True, "stream_options": {"include_usage": True}},
            need_text, prompt)

    def send(self, *args):
        m, event = super().send(*args)
        m["gen_tps"] = m["gen_tps_client"]
        return m, event

    def add_printed(self, replies, offset):
        """It prints no speeds, but after every drafted answer how many guesses it made and what share was accepted."""
        end, found = time.time() + 5, []
        while drafts(self.run) and len(found) < len(replies) and time.time() < end:
            time.sleep(0.05)
            found = self.drafted.findall(self.log_text(offset))
        for (m, _), (guesses, share) in zip(replies, found[-len(replies):]):
            m["draft_tokens"], m["draft_accepted"] = int(guesses), round(int(guesses) * float(share) / 100)


class LlamaBench(Engine):
    image = "llama-bench.exe"
    ended = ()  # when the result line of each test appeared, in seconds on the sampler's clock

    def start(self):
        self.launch([self.exe("llama-bench.exe"), *bench_args(self.cfg, self.run)])

    def wait(self, sampler):
        modules, end = [], time.time() + self.run.get("bench_timeout_s", 7200)

        def note():
            lines = len(re.findall(rb"(?m)^\{.*\n", self.out_path.read_bytes()))
            self.ended = [*self.ended, *[time.perf_counter() - sampler.t0] * (lines - len(self.ended))]
        while self.proc.popen.poll() is None:
            note()
            check_laptop(sampler)
            if time.time() > end:
                raise RunError("llama-bench timed out")
            modules = sorted({*modules, *self.proc.modules(self.image, BACKENDS)})
            time.sleep(0.5)
        note()
        if self.proc.popen.returncode:
            self.alive()
        return modules

    def results(self):
        rows = [json.loads(x) for x in self.out_path.read_text("utf-8", "replace").splitlines() if x.startswith("{")]
        r = self.run
        want = (len(r.get("n_prompt") or []) + len(r.get("n_gen") or [])) * len(r.get("n_depth") or [0])
        if len(rows) != want:
            raise RunError(f"llama-bench returned {len(rows)} tests, expected {want}; do not sweep values in args")
        tests = {}
        for r in rows:
            if str(r["build_number"]) != self.conf["version"]:
                raise RunError(f"llama-bench reports build {r['build_number']}")
            is_gen = r["n_gen"] > 0
            n = r["n_gen"] if is_gen else r["n_prompt"]
            own = [n / (ns / 1e9) for ns in r["samples_ns"]]
            if len(own) != self.run["repetitions"] or differs(statistics.mean(own), r["avg_ts"], 0.005):
                raise RunError("llama-bench samples do not match its own average")
            s = stats(own)
            tests[f"{'tg' if is_gen else 'pp'}{n}" + (f"@d{r['n_depth']}" if r.get("n_depth") else "")] = {
                "prompt_tokens": 0 if is_gen else n, "gen_tokens": n if is_gen else 0,
                "prompt_tps": None if is_gen else s, "gen_tps": s if is_gen else None, "ttft_ms": None,
                "samples_tps": [round(x, 3) for x in own],
                "engine_reported": {"avg_ts": r["avg_ts"], "stddev_ts": r["stddev_ts"]}}
        return tests, rows

    def timeline(self, tests, rows, sampler):
        """Time and temperature of every repetition, correct to about a second. llama-bench only says how long
        each one took, but they run back to back and end when the result line appears. Empty if that does not fit."""
        out, before = [], 0
        for test, row, end in zip(tests, rows, self.ended):
            begin = end - sum(row["samples_ns"]) / 1e9
            if begin < before - 1:
                return []
            for i, ns in enumerate(row["samples_ns"], 1):
                out.append({"prompt": test, "phase": "measured", "number": i, "estimated": True,
                            **moment(sampler, begin, begin + ns / 1e9)})
                begin += ns / 1e9
            before = end
        return out


ENGINES = {"llama-server": LlamaServer, "llama-bench": LlamaBench, "ovms": OpenVinoServer}


# ---------------------------------------------------------------- one run

FACTS = re.compile(r"loaded \w+ backend|offloaded \d+/\d+|KV buffer size|using device|device lost|"
                   r"system_info|threadpool init|OpenVINO|SYCL|Flash Attention|load_mode|n_u?batch  |no implementations specified|draft")


def log_facts(text, limit=60):
    seen = []
    for line in text.splitlines():
        line = line.strip()[:700]
        if FACTS.search(line) and "=     0.00 MiB" not in line and line not in seen:
            seen.append(line)
    return seen[:limit]


def model_buffers(text):
    """Where the weights went, in MiB, a draft model included. The engine's "offloaded N/N layers to GPU" line also
    appears in CPU-only runs, so these buffer names are the evidence for which device was used."""
    first_start = "".join(text.split("load_model: loading model '")[:2])  # a restarted server logs all of it again
    out = {}
    for name, size in re.findall(r"load_tensors:\s+(\S+) model buffer size =\s*([\d.]+) MiB", first_start):
        out[name] = round(out.get(name, 0) + float(size), 2)  # on the CPU one model fills many small buffers
    return out


def handed_out(text):
    """How many seconds Windows took to hand out the memory for the main model at the first start, by the engine's log, or None if it does not
    say it. Only for information: right after the RAM was filled, this time says nothing about the speed (2026-12-25)."""
    stamp = r"^(\d+)\.(\d\d)\.(\d{3})\.(\d{3}) \w load_tensors: "
    found = re.search(rf"(?ms){stamp}loading model tensors.*?{stamp}offloading ", text)
    if not found:
        return None
    begin, end = (60 * int(m) + int(s) + int(ms + us) / 1e6 for m, s, ms, us in (found.groups()[:4], found.groups()[4:]))
    return round(end - begin, 3)


def lowest(values):
    """The time that only one in eight of these passes stays below. Heat and other programs make single passes longer, but slow memory makes
    all of them longer."""
    return statistics.quantiles(values, n=8, method="inclusive")[0]


def last_four(text):
    """How long a pass of 4 tokens took in this run, in ms, by the engine's log: the server reads the last 4 tokens of every prompt in a pass of
    their own, right after it has saved its state. See lowest(). The first request does not count. None if the log shows fewer than 5. The
    same calculation as in research/stops_model.py."""
    asked = []
    for line in text.splitlines():
        found = re.match(r"(\d+)\.(\d+)\.(\d{3})\.(\d{3}) .*\| task (\d+) \|", line)
        if not found:
            continue
        m, s, ms, us, task = map(int, found.groups())
        at = (60 * m + s) * 1e3 + ms + us / 1e3
        if "processing task" in line:
            asked.append({"task": task})
        elif asked and asked[-1]["task"] == task:
            if "created context checkpoint" in line:
                asked[-1]["saved"] = at
            elif "prompt eval time =" in line:  # written when the whole answer is there
                asked[-1]["end"] = at
            elif wrote := re.search(r"  eval time =\s+([\d.]+) ms", line):
                asked[-1]["wrote_ms"] = float(wrote[1])
    done = [a for a in asked if "wrote_ms" in a][1:]
    took = [a["end"] - a["saved"] - a["wrote_ms"] for a in done if "saved" in a]
    return lowest(took) if len(took) >= 5 else None


def confirm_switches(rec, log):
    """Our own build names a switch in its log when it first uses it. Without that line, the file does not contain the change or has
    refused the value, and the run would say nothing about it. The tiny model may lack the operation that a change is about. The device can
    also refuse a whole GPU program: then the log names the switch, and the usual program runs. For such a switch, proof in config.toml
    lists what else the log has to say."""
    own = rec["own_build"] or {"active": []}
    silent = [f"{k}={own['switches'][k]}" for k in own["active"]
              if not re.search(rf"\b{k}={re.escape(own['switches'][k])}\b(?! is not supported)", log)]
    silent = silent or [f'{k} with "{x}"' for k, texts in own.get("proof", {}).items() for x in texts if x not in log]
    if silent:
        text = f"the engine's log does not confirm {' and '.join(silent)}, so that change was not active"
        if rec["purpose"] == "benchmark":
            raise RunError(text)
        rec["warnings"].append(text)


def chat_memory(text):
    """In what form the engine keeps the chat (its KV cache), by its own log: f16 are 16-bit numbers, u4 are 4-bit ones. Usually one
    entry; several if the main model and the draft differ."""
    found = re.findall(r"llama_kv_cache: size = .*?K \((\w+)\)", text) or \
        re.findall(r"(?s)^Model: LLM with Paged Attention.*?KV_CACHE_PRECISION: (\w+)", text, re.M)
    return list(dict.fromkeys(found))


def conditions():
    return {"time_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "power": winsys.power(),
            "cpu_load_pct": winsys.cpu_load(3), **winsys.memory(), **_counters()}


def _counters():
    c = winsys.Counters()
    time.sleep(1)
    try:
        return c.read()
    finally:
        c.close()


def cool_down(run, lid_matters=True):
    """The start rule: waits until, for STEADY_S seconds, every thermal zone in start_temp_c is at or below its limit
    and the processor is on average less busy than start_load_pct. After cooldown_limit_s the run may start anyway.
    Returns what the record keeps about the start, so that a warm or busy start is marked and never hidden."""
    counters, t0, past = winsys.Counters(), time.monotonic(), []
    try:
        while True:
            now, zones = time.monotonic(), counters.read().get("thermal_c", {})
            if not winsys.on_ac():
                raise RunError("AC power was lost while cooling down")
            if lid_matters and winsys.laptop()["lid"] == "closed":
                raise RunError("the lid was closed while cooling down")
            cool = all(zones.get(z, 999) <= limit for z, limit in run["start_temp_c"].items())
            past = [p for p in past if p[0] >= now - STEADY_S] + [(now, cool, winsys._cpu_times())]
            load = winsys._load(past[0][2], past[-1][2])
            quiet = load is not None and load < run["start_load_pct"]
            if now - t0 >= STEADY_S and all(p[1] for p in past) and quiet or now - t0 >= run["cooldown_limit_s"]:
                break
            if now - t0 < 1:
                print(f"  waiting for a cool and quiet laptop: {degrees(zones)} now, target {degrees(run['start_temp_c'])}, "
                      f"at most {run['cooldown_limit_s'] / 60:g} minutes", flush=True)
            time.sleep(1)
    finally:
        counters.close()
    return {"time_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "thermal_c": zones,
            "target_c": run["start_temp_c"], "waited_s": round(now - t0, 1), "cpu_load_pct": load,
            "warm": not cool, "busy": not quiet}


def fill_ram():
    """Writes to most of the free RAM once and gives it back, in a program of its own, because only the end of a program frees everything at
    once. Returns how many MiB it was, 0 if other programs need what is left."""
    mib = int(min(FILL_MIB, winsys.memory()["available_mib"] - LEAVE_MIB))
    if mib <= 0:
        return 0
    try:
        r = subprocess.run([sys.executable, "-I", "-B", str(BENCH / "fill_ram.py"), str(mib)], capture_output=True, text=True, errors="replace",
                           timeout=120, creationflags=0x08000000)
    except subprocess.TimeoutExpired:
        raise RunError("filling the RAM took over 2 minutes") from None
    if r.returncode:
        raise RunError(f"filling the RAM failed: {r.stderr.strip()[-300:]}")
    return mib


def time_passes(cfg, tag):
    """The probe: how long each of 40 passes of 4 tokens through the 9B takes on the GPU, in ms. Always with the official engine, whatever the
    setup is. tag: a new name for every probe, because session.py measures from the first start of a name how long an engine runs."""
    engine = ENGINES["llama-bench"](cfg, {**find_run(cfg, "bench-default"), **PROBE}, {}, None, tag)
    try:
        engine.start()
        end = time.monotonic() + PROBE_LIMIT_S
        while engine.proc.popen.poll() is None:
            if time.monotonic() > end:
                raise RunError(f"not finished after {PROBE_LIMIT_S} s")
            time.sleep(0.2)
        if engine.proc.popen.returncode:
            engine.alive()  # raises the error, with the end of the log
        return [ns / 1e6 for ns in engine.results()[1][0]["samples_ns"]]
    except RunError as e:
        raise RunError(f"the probe before the run failed: {e}") from None
    finally:
        engine.stop()
        for path in (engine.log_path, engine.out_path):
            remove(path)


def needs_probe(run, kind, smoke):
    """Would slow memory change what this run measures? The checks of the answers measure no speed, a run that does not wait for a cool laptop
    only counts tokens, and a smoke test is never a result."""
    return not smoke and kind not in ("quality", "exam", "ties") and run["cooldown_limit_s"] > 0


def check_memory(cfg, run, rec):
    """Fills the RAM once, waits for a cool and quiet laptop, which also gives Windows the time to clear that memory, and times the probe. If
    its passes are slow, all of this happens again, at most PROBES times in total. Then the run has failed. Nothing of the setup has been
    started by then, so nobody can pick runs by their result."""
    for n in range(1, PROBES + 1):
        probe = {"filled_mib": fill_ram(), "start": cool_down(run), "free_ram_mib": winsys.memory()["available_mib"]}  # in this order
        rec["probes"].append(probe)
        samples = time_passes(cfg, f"{rec['run_id']}_probe-{n}")
        probe.update(pass_ms=round(lowest(samples[-LAST:]), 1), limit_ms=PASS_MS, median_ms=round(statistics.median(samples[-LAST:]), 1),
                     samples_ms=[round(x, 1) for x in samples])  # the median is only for information
        print(f"  probe {n}: {probe['pass_ms']:g} ms per pass, normal is up to {PASS_MS}", flush=True)
        if probe["pass_ms"] <= PASS_MS:
            time.sleep(REST_S)
            return
    slow = ", ".join(f"{p['pass_ms']:g}" for p in rec["probes"])
    raise RunError(f"the probe before the run was slow {PROBES} times: {slow} ms per pass, normal is up to {PASS_MS}. So the GPU would get slow memory")


def check_passes(rec, log, repeat_slow):
    """Did this run have slow memory? The probe before it loaded the model itself, so it cannot tell for sure. Only for timed runs with the 9B on
    the GPU: for other files and for the processor, no normal value is known. repeat_slow: such a run does not count, because it is repeated at
    once. Otherwise it counts, with a warning. Its writing speed plays no part in this."""
    run = rec["config"]
    if (rec["kind"] not in ("standard", "headline") or run["engine"] != "llama-server" or run["model"] != "main"
            or rec["model_buffers_mib"].get("Vulkan0", 0) < ON_GPU_MIB):
        return
    ms, normal = last_four(log), NORMAL_MS.get(run["name"].split("+")[0], max(NORMAL_MS.values()))
    if ms is None:
        if rec["status"] == "ok":
            rec["warnings"].append("the engine's log does not show the passes of 4 tokens, so nobody knows whether this run had slow memory")
        return
    rec["passes_of_4"] = {"ms": round(ms, 1), "normal_ms": normal, "slower_pct": round(100 * (ms / normal - 1), 1)}
    if ms > normal * (1 + SLOWER):
        why = f"slow memory: a pass of 4 tokens took {ms:.1f} ms, normal is {normal:g} ({ms / normal - 1:+.1%}), so every pass of this run was slower"
        if rec["status"] == "ok" and repeat_slow:
            rec["status"], rec["repeated"], rec["error"] = "failed", True, f"{why}. It is repeated once, whatever its speed was"
        else:
            rec["warnings"].append(why)


def degrees(zones):
    return " and ".join(f"{name} {value:g} C" for name, value in zones.items()) or "no temperature reading"


def moment(sampler, started, ended):
    """When a repetition ran. add_temperatures() fills in the rest at the end of the run."""
    ago = dt.timedelta(seconds=time.perf_counter() - sampler.t0 - started)
    return {"started_utc": (dt.datetime.now(dt.timezone.utc) - ago).isoformat(timespec="milliseconds"),
            "t_start_s": round(started, 3), "t_end_s": round(ended, 3), "temp_start_c": None, "temp_end_c": None}


def add_temperatures(reps, samples):
    """How hot the hotter thermal zone was at the start and end of each repetition, and the median of every zone meanwhile."""
    rows = [s for s in samples if winsys.hottest(s) is not None]
    for rep in reps if rows else []:
        near = [min(rows, key=lambda s: abs(s["t_s"] - rep[f"t_{key}_s"])) for key in ("start", "end")]
        rep["temp_start_c"], rep["temp_end_c"] = map(winsys.hottest, near)
        during = [s["thermal_c"] for s in rows if rep["t_start_s"] <= s["t_s"] <= rep["t_end_s"]] or [near[0]["thermal_c"]]
        rep["temps_c"] = {z: round(statistics.median(d[z] for d in during if z in d), 1) for z in during[0]}


def check_laptop(sampler):
    """Ends the run once the laptop is no longer in the state in which all runs are measured."""
    if sampler.lost_ac or not winsys.on_ac():
        raise RunError("AC power was lost during the run")
    if sampler.lid_closed or sampler.watch_lid and winsys.laptop()["lid"] == "closed":
        raise RunError("the lid was closed during the run")
    check_clock(sampler.rows)


def check_clock(samples):
    """The clock guard: refuses results measured while Windows or the firmware held the processor back."""
    seconds = winsys.low_clock_seconds(samples)
    if seconds >= winsys.LOW_CLOCK_S:
        raise RunError(f"the processor was throttled: working cores ran below {winsys.LOW_CLOCK_MHZ} MHz for {seconds:.0f} s")


def loaded_clocks(samples):
    """Median clock in MHz of each core type while it was working, or None if it never was."""
    kinds = dict.fromkeys(k for s in samples for k in s.get("clock_mhz", {}))
    values = {k: [s["clock_mhz"][k] for s in samples if k in s.get("clock_mhz", {}) and s["busy_pct"][k] >= 5] for k in kinds}
    return {k: round(statistics.median(v)) if v else None for k, v in values.items()}


def drift(series):
    """Speed over time. series: {test: [values in the order they were measured]}. Every value is divided by
    its test's median, and each round of repetitions gets the median of those."""
    rounds = zip(*([v / statistics.median(vals) for v in vals] for vals in series.values()))
    return [round(statistics.median(r), 3) for r in rounds]


def falling(scores):
    """True if speed fell steadily: at least 80% of all pairs went down, and over 5% was lost in total."""
    pairs = [(a, b) for i, a in enumerate(scores) for b in scores[i + 1:]]
    return len(scores) >= 4 and sum(b < a for a, b in pairs) >= 0.8 * len(pairs) and scores[-1] < 0.95 * scores[0]


def check_drift(rec):
    """Records how speed developed from one round of repetitions to the next, and warns if it fell steadily."""
    rec["drift"] = {}
    for metric, label in (("gen_tps", "generation"), ("prompt_tps", "prompt")):
        series = {}
        if rec["config"]["engine"] == "llama-bench":
            series = {t: r["samples_tps"] for t, r in rec["results"].items() if r[metric]}
        else:
            for r in rec["repetitions"]:
                if r["phase"] == "measured" and r.get(metric):
                    series.setdefault(r["prompt"], []).append(r[metric])
            if max(map(len, series.values()), default=0) == 1:
                # Every prompt was asked once, so follow the types instead. Only for plain writing: reading speed depends on
                # the length of the prompt, and drafting on how easy the answer is to guess.
                if metric != "gen_tps" or drafts(rec["config"]):
                    continue
                by_type = {}
                for p, v in series.items():
                    by_type.setdefault(compare.type_of(p) or p, []).extend(v)
                series = by_type
        # llama-bench finishes one test before the next, so each of its tests is a series of its own.
        parts = {t: {t: v} for t, v in series.items()} if rec["config"]["engine"] == "llama-bench" else {"all prompts": series}
        for name, part in parts.items():
            scores = drift(part) if part else []
            if scores:
                rec["drift"].setdefault(metric, {})[name] = scores
            if falling(scores):
                rec["warnings"].append(f"{label} speed fell steadily during the run ({name}: {' '.join(f'{s:.2f}' for s in scores)} "
                                       "of the median)")


def check_rep(m, run, speed=True, counted=True):
    """Reasons to reject a repetition, and lesser remarks. speed=False: only the text counts, not the timing. counted=False: a
    warm-up, in which the engine may still compile its GPU code."""
    warnings = []
    if m["prompt_tokens_cached"] and not run.get("caching"):
        raise RunError(f"prompt cache was used: {m['prompt_tokens_cached']} of {m['prompt_tokens']} tokens")
    if m["prompt_tokens"] + m["gen_tokens"] >= run["context"]:
        raise RunError("prompt and answer do not fit in the context")
    if m.get("thinking_text") and run.get("mode") != "answer":
        raise RunError("the model was thinking, although thinking is off in this test")
    if run["draft_model"] and not m["draft_tokens"] and m["gen_tokens"] >= DRAFTED_FROM:
        raise RunError(f"the draft model made no guesses in an answer of {m['gen_tokens']} tokens, so this run would only show the plain model")
    if not speed:
        return warnings
    timed = run["engine"] not in compare.OWN_CLOCK  # does the engine report times of its own?
    if not m["gen_tps"] or timed and not m["prompt_tps"]:
        raise RunError(f"no usable timing ({m['gen_tokens']} tokens generated)")
    if m["printed_gen_tps"] is None:
        warnings += ["the engine printed no timing line to cross-check"] if timed else []
    elif differs(m["gen_tps"], m["printed_gen_tps"], 0.01):
        raise RunError(f"generation speed {m['gen_tps']:.2f} does not match the printed {m['printed_gen_tps']:.2f}")
    if m["gen_tps_client"] and differs(m["gen_tps"], m["gen_tps_client"], 0.05):
        warnings.append(f"client-side speed {m['gen_tps_client']:.2f} differs from {m['gen_tps']:.2f} by over 5%")
    if not run["draft_model"] and drafts(run) and not m["draft_tokens"]:  # these only guess when text repeats itself
        warnings.append("drafting without a draft model is on, but nothing was guessed")
    if counted and (m.get("longest_wait_s") or 0) > max(STALL_S, STALL_TIMES * (m.get("usual_wait_s") or 0)):
        warnings.append(f"nothing was written for {m['longest_wait_s']:.1f} s in the middle of the answer, against "
                        f"{m['usual_wait_s']:.2f} s usually. Was the engine compiling, or another program busy?")
    if counted and run.get("thinking"):
        if m["stop_reason"] == "limit":
            warnings.append(f"not finished after {m['gen_tokens']} tokens, so it does not count")
        elif not m["answer_tokens"]:
            warnings.append(f"it ended without {END_OF_THINKING}, so all of it was counted as thinking")
    if m["gen_tokens"] < 32 and run.get("mode", "standard") in ("standard", "parallel"):
        warnings.append(f"short answer: {m['gen_tokens']} tokens")
    return warnings


SPEEDS = ("prompt_tps", "gen_tps", "ttft_ms")
QUARTERS = ("first_quarter_tps", "last_quarter_tps")
THOUGHT = ("answer_s", "thinking_tokens", "answer_tokens")  # only with thinking on, see Engine.send()


def summarize(reps, metrics=SPEEDS):
    ok = [r for r in reps if r["phase"] == "measured"]
    drafted = sum(r.get("draft_tokens") or 0 for r in ok)
    accepted = sum(r.get("draft_accepted") or 0 for r in ok)
    return {"answers": len(ok), "draft_tokens": drafted or None, "draft_accepted": accepted if drafted else None,
            "draft_acceptance": round(accepted / drafted, 4) if drafted else None, "tokens_per_round": compare.per_round(ok),
            "prompt_tokens": sorted({r["prompt_tokens"] for r in ok}),
            "gen_tokens": sorted({r["gen_tokens"] for r in ok}),
            **{m: stats([r.get(m) for r in ok]) for m in (*metrics, *QUARTERS)}}


def finished(run, reps, metrics=SPEEDS):
    """summarize() for the answers that count. With thinking on, those that reached the token limit do not, see compare.counted()."""
    if not run["thinking"]:
        return summarize(reps, metrics)
    measured = [r for r in reps if r["phase"] == "measured"]
    done = [r for r in measured if compare.counted(run, r)]
    return {**summarize(done, (*metrics, *THOUGHT)), "unfinished": len(measured) - len(done)}


def thoughts(rep):
    """For the screen: what the tokens of an answer were, and when it was finished. Nothing with thinking off."""
    if "thinking_tokens" not in rep:
        return ""
    return f" ({rep['thinking_tokens']} thinking + {rep['answer_tokens']} answer), " + (
        f"finished after {rep['answer_s']:.0f} s" if rep["answer_s"] else "NOT FINISHED")


def totals(results, metrics):
    """Medians over several prompts, in which every prompt counts once: per type, our own prompts, the public ones, and all."""
    out = {}
    for name, prompts in compare.groups(list(results)).items():
        rs = [results[p] for p in prompts]
        drafted, accepted = (sum(r[k] or 0 for r in rs) for k in ("draft_tokens", "draft_accepted"))
        usable = [r["tokens_per_round"] for r in rs if r.get("tokens_per_round")]
        out[name] = {"prompts": len(rs), "answers": sum(r["answers"] for r in rs),
                     **({"unfinished": sum(r["unfinished"] for r in rs)} if "unfinished" in rs[0] else {}),
                     "draft_tokens": drafted or None, "draft_accepted": accepted if drafted else None,
                     "draft_acceptance": round(accepted / drafted, 4) if drafted else None,
                     "tokens_per_round": round(statistics.median(usable), 3) if usable else None,
                     **{m: stats([r[m]["median"] for r in rs if r.get(m)]) for m in (*metrics, *QUARTERS)}}
    return out


def gpu_summary(samples):
    """Clock and limits of the GPU while it was busy, or None if it never was."""
    busy = [s for s in samples if (s.get("gpu_busy_pct") or 0) >= 50 and "gpu_mhz" in s]
    if not busy:
        return None

    def usual(key):
        values = [s[key] for s in busy if s.get(key) is not None]
        return round(float(statistics.median(values)), 1) if values else None  # without float: 1950 or 1950.0, depending on the number of readings
    reasons = Counter(why for s in busy for why in s.get("gpu_limited_by", []))
    return {"busy_samples": len(busy), "mhz": usual("gpu_mhz"), "allowed_mhz": usual("gpu_allowed_mhz"), "gpu_w": usual("gpu_w"),
            "slow_pct": round(100 * sum(s["gpu_mhz"] < SLOW_GPU * GPU_MHZ for s in busy) / len(busy), 1),
            "limited_by_pct": {why: round(100 * n / len(busy), 1) for why, n in reasons.most_common()}}


def chip_power(samples):
    """Watts that the whole processor chip used while the GPU or several cores had work, or None without such readings."""
    return stats([s["package_w"] for s in samples if "package_w" in s and (
        (s.get("gpu_busy_pct") or 0) >= 50 or s.get("busy_cores", 0) >= winsys.HEAVY_CORES)])


def number(i, r):
    """Request number of repetition r of prompt i. Measured repetitions count 1, 2, ...; warmups 0, -1, ..."""
    return i * 1000 + (r if r > 0 else 900 - r)


class Recorder:
    """Sends requests, keeps every reply in the record, then rejects it if something is wrong."""

    def __init__(self, engine, run, rec, finals, sampler, final):
        self.engine, self.run, self.rec, self.finals, self.sampler = engine, run, rec, finals, sampler
        self.final = final
        self.last_end = None  # when the previous request ended
        self.confirmed = False  # are the switches of our own build known to work?

    def now(self):
        return time.perf_counter() - self.sampler.t0

    def note(self, name, phase, num, started, ended, m, **more):
        """Adds one answer to the record, whatever it is worth."""
        idle = None if self.last_end is None else round(started - self.last_end, 3)  # negative with several chats at once
        self.last_end = max(ended, self.last_end or 0)
        rep = {"prompt": name, "phase": phase, "number": num, "idle_before_s": idle, **moment(self.sampler, started, ended),
               **m, **more}
        self.rec["repetitions"].append(rep)
        return rep

    def timed_out(self, e, name, phase, num, started, ended, **more):
        """Keeps the unfinished answer, and returns the error that ends the run."""
        self.note(name, phase, num, started, ended, e.so_far, **more)
        return RunError(f"{name} {phase} {num}: {e}")

    def keep(self, name, phase, num, started, ended, m, event, speed=True, **more):
        rep = self.note(name, phase, num, started, ended, m, **more)
        # The engine repeats the whole prompt here. It must not end up in files that may be published; its hash is in the record.
        self.finals.append({"prompt": name, "phase": phase, "number": num,
                            "final_event": {k: v for k, v in event.items() if k != "prompt"}})
        for w in check_rep(m, self.run, speed, phase == "measured"):
            self.rec["warnings"].append(f"{name} {phase} {num}: {w}")
        check_laptop(self.sampler)
        if phase == "measured" and self.rec.get("own_build") and not self.confirmed:  # by now, everything has been used once
            confirm_switches(self.rec, self.engine.log_text())
            self.confirmed = True
        return rep

    def one(self, name, phase, num, send, speed=True, **more):
        """One request at a time. send() must return (metrics, final event)."""
        offset, started = self.engine.log_path.stat().st_size, self.now()
        try:
            m, event = send()
        except AnswerTimeout as e:
            raise self.timed_out(e, name, phase, num, started, self.now(), **more) from e
        if speed or self.engine.guesses_in_log and m["gen_tokens"] >= DRAFTED_FROM:
            self.engine.add_printed([(m, event)], offset)
        return self.keep(name, phase, num, started, self.now(), m, event, speed, **more)

    def ask(self, prompt_id, num, phase, max_tokens=None, speed=True, **more):
        text = self.engine.prompt(prompt_id, num, self.final)
        return self.one(prompt_id, phase, num, lambda: self.engine.complete(text, max_tokens, speed, num), speed, **more)

    def ask_other(self, num, speed=True):
        """A short request that has nothing to do with the prompts."""
        m = self.engine.model
        text = f"{m['prompt_prefix']}{tagged(WARMUP_TEXT, num)}{m['prompt_suffix']}"
        return self.one("warmup-text", "warmup", num, lambda: self.engine.complete(text, 32, speed, num), speed)

    def rounds(self):
        """(repetition, phase): the warmups, then the measured ones."""
        return [(r, "measured" if r > 0 else "warmup") for r in range(1 - self.run["warmup"], self.run["repetitions"] + 1)]

    def pause(self, phase):
        if phase == "measured":
            time.sleep(self.run["rep_delay_s"])

    def restart(self):
        self.engine.restart()
        self.sampler.proc = self.engine.proc

    def reps(self, name):
        return [r for r in self.rec["repetitions"] if r["prompt"] == name]


# ---------------------------------------------------------------- what is measured, one function per mode

def warm_up(k, prompts):
    """Reads each of these prompts once, so that the engine compiles its GPU code for their lengths before anything is timed.

    Every run starts a new server and sends the same first requests. MTP drafting needs that: its very first answer after a
    start differs from all later ones (llama.cpp bug 34210)."""
    for i, prompt_id in prompts:
        k.ask(prompt_id, i * 1000 + 990, "warmup", max_tokens=1, speed=False)


def measure_standard(k):
    """Rows 1 to 8 and most others. The prompts take turns, always in the same order, and each block holds every type once.
    So a laptop that slows down as it warms up does not only hurt the types at the end of the list."""
    run = k.run
    prompts, first = list(enumerate(run["prompts"], 1)), {}
    for i, prompt_id in prompts:
        first.setdefault(compare.type_of(prompt_id) or prompt_id, (i, prompt_id))
    if not run["fresh_server"]:
        warm_up(k, [x for x in prompts if x not in first.values()])  # the others follow in full
    for r, phase in k.rounds():
        warm = phase == "warmup"
        if run["fresh_server"] and warm:
            continue  # every measured repetition has its own warmup, below
        for i, prompt_id in first.values() if warm else prompts:
            if run["fresh_server"]:
                if (i, r) != (1, 1):
                    k.restart()
                # Warm up with the same prompt but a single token, so that the answer stays unknown to the
                # engine, then with an unrelated text, for the GPU code that writes token by token.
                k.ask(prompt_id, i * 1000 + 900 + r, "warmup", max_tokens=1, speed=False)
                k.ask_other(i * 1000 + 950 + r)
            k.pause(phase)
            rep = k.ask(prompt_id, number(i, r), phase, min(run["max_tokens"], WARMUP_TOKENS) if warm else None)
            if not warm:
                drafted = f", drafts accepted {rep['draft_accepted'] / rep['draft_tokens']:.0%}" if rep["draft_tokens"] else ""
                usable = compare.per_round([rep])
                drafted += f", {usable:.2f} tokens per round" if usable else ""
                reading = f"prompt {rep['prompt_tps']:.1f}" if rep["prompt_tps"] else f"first text after {rep['ttft_ms'] / 1e3:.2f} s"
                print(f"  {r}/{run['repetitions']} {prompt_id}: {reading}, "
                      f"generation {rep['gen_tps']:.2f} tok/s, {rep['gen_tokens']} tokens{thoughts(rep)}{drafted}", flush=True)
    for _, prompt_id in prompts:
        result = k.rec["results"][prompt_id] = finished(run, k.reps(prompt_id))
        size = re.fullmatch(r"long/(\d+)k", prompt_id)
        if size and result["prompt_tokens"] and differs(result["prompt_tokens"][0], int(size[1]) * 1024, 0.15):
            k.rec["warnings"].append(f"{prompt_id} really has {result['prompt_tokens'][0]} tokens")


def measure_headline(k):
    """The speed by which a finished setup is judged: writing without pauses. After a pause every answer starts fast. A faster
    setup gets more of its text out of that start, so with pauses it looks better than it is."""
    run, prompts, start = k.run, list(enumerate(k.run["prompts"], 1)), k.now()

    def write(phase, num, minutes, answers, since):
        """Goes through the prompts in the same order, again and again, for at least this many minutes and answers."""
        reps, limit = [], min(run["max_tokens"], WARMUP_TOKENS) if phase == "warmup" else None
        for lap in itertools.count():
            for i, prompt_id in prompts:
                if k.now() - since >= 60 * minutes and len(reps) >= answers:
                    return reps
                reps.append(k.ask(prompt_id, i * 1000 + num + lap, phase, limit))
                print(f"  {phase} {(k.now() - since) / 60:4.1f} min, {prompt_id}: {reps[-1]['gen_tps']:.2f} tok/s, "
                      f"{reps[-1]['gen_tokens']} tokens{thoughts(reps[-1])}", flush=True)

    warm_up(k, prompts)
    write("warmup", 900, run["headline_warmup_minutes"], 1, start)
    reps = write("measured", 1, run["headline_minutes"], len(prompts), k.now())
    by_prompt = {p: [r for r in reps if r["prompt"] == p] for _, p in prompts}
    for p, every in by_prompt.items():
        own, writing, whole = [r for r in every if compare.counted(run, r)], None, None
        if own:
            # All tokens divided by all the time, not the average of the speeds. gen_tps x gen_ms are the tokens as the engine
            # counts them, without the first one, which comes from reading the prompt.
            writing = stats([sum(r["gen_tps"] * r["gen_ms"] for r in own) / sum(r["gen_ms"] for r in own)])
            whole = stats([1e3 * sum(r["gen_tokens"] for r in own) / sum(r["wall_ms"] for r in own)])
        k.rec["results"][p] = {**finished(run, every, ()), "gen_tps": writing, "answer_tps": whole}
    begin, end = reps[0]["t_start_s"], reps[-1]["t_end_s"]

    def minute(a, b):
        return [s for s in k.sampler.rows if a <= s["t_s"] <= b]

    def temperature(samples):
        known = [t for t in map(winsys.hottest, samples) if t is not None]
        return statistics.median(known) if known else None
    # Heat: the same prompt at the end against the beginning, for prompts that had several answers.
    changes = [own[-1]["gen_tps"] / own[0]["gen_tps"] - 1 for own in by_prompt.values() if len(own) > 1]
    k.rec["headline"] = {
        "warmup_s": round(begin - start, 1), "measured_s": round(end - begin, 1), "answers": len(reps),
        "longest_pause_s": max(r["idle_before_s"] for r in reps),
        "change_pct": round(100 * statistics.median(changes), 1) if changes else None,
        "first_minute_temp_c": temperature(minute(begin, begin + 60)), "last_minute_temp_c": temperature(minute(end - 60, end)),
        "last_minute_clock_mhz": loaded_clocks(minute(end - 60, end))}


def measure_chat(k):
    """Row 16. Every repetition is a whole conversation. The earlier answers are scripted, so that all
    settings see identical text. Reports the wait before each answer, never a speed in tokens. Every turn comes
    after the same pause, because the restarts of the disk variant would otherwise be a rest that only it gets."""
    run, engine = k.run, k.engine
    script = conversation(load_prompt(run["prompts"][0]))[0]
    ends = [i for i, m in enumerate(script) if m["role"] == "user"]
    for r, phase in k.rounds():
        num = number(1, r)
        for turn, end in enumerate(ends, 1):
            messages = [dict(m) for m in script[:end + 1]]
            messages[ends[0]]["content"] = tagged(messages[ends[0]]["content"], num, "Chat")
            more = {}
            if run["disk_cache"]:  # every turn happens after a restart; the cache comes back from disk
                if turn > 1:
                    more["save_ms"] = engine.slot("save")
                k.restart()
            k.pause(phase)
            if run["disk_cache"] and turn > 1:
                more["restore_ms"] = engine.slot("restore")
            rep = k.one(f"turn-{turn}", phase, num, lambda: engine.chat(messages), **more)
            if "restore_ms" in rep:  # the user waits for both
                rep["request_ttft_ms"], rep["ttft_ms"] = rep["ttft_ms"], rep["ttft_ms"] + rep["restore_ms"]
            if run["caching"] and turn > 1 and not rep["prompt_tokens_cached"]:
                k.rec["warnings"].append(f"turn-{turn} {phase} {num}: caching is on, but nothing was reused")
        waits = [f"{x['ttft_ms']:.0f}" for x in k.rec["repetitions"][-len(ends):]]
        print(f"  {phase} chat {r}: first token after {' '.join(waits)} ms", flush=True)
    for turn in range(1, len(ends) + 1):
        reps = k.reps(f"turn-{turn}")
        k.rec["results"][f"turn-{turn}"] = {**summarize(reps, ("ttft_ms",)), "cached_tokens": sorted(
            {x["prompt_tokens_cached"] for x in reps if x["phase"] == "measured"})}


def together(k, jobs, workers, phase, speed=True):
    """Works through jobs, a list of (name, number, prompt), with that many chats open at the same time.

    Returns the repetitions and the seconds from the first request to the last reply."""
    engine, queue, done, errors, lock = k.engine, list(jobs), [], [], threading.Lock()
    gate, offset = threading.Barrier(workers), engine.log_path.stat().st_size

    def client():
        gate.wait()
        while True:
            with lock:
                if not queue or errors:
                    return
                name, num, prompt = queue.pop(0)
            started = time.perf_counter()
            try:
                m, event = engine.complete(prompt, need_text=speed)
            except Exception as e:
                with lock:
                    errors.append((e, name, num, started, time.perf_counter()))
                return
            with lock:
                done.append((name, num, started, time.perf_counter(), m, event))

    threads = [threading.Thread(target=client, daemon=True) for _ in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        while t.is_alive():
            t.join(0.5)  # a plain join() would block Ctrl+C
    t0 = k.sampler.t0
    if errors:
        for name, num, a, b, m, _ in done:
            k.note(name, phase, num, a - t0, b - t0, m)  # unchecked, because the run has failed anyway
        late = [k.timed_out(e, name, phase, num, a - t0, b - t0) for e, name, num, a, b in errors if isinstance(e, AnswerTimeout)]
        raise (late or [e for e, *_ in errors])[0]  # a timeout also ends the engine for the other chats
    if speed or engine.guesses_in_log:
        engine.add_printed([(m, event) for *_, m, event in done], offset)
    reps = [k.keep(name, phase, num, a - t0, b - t0, m, event, speed, slot=event.get("id_slot"))
            for name, num, a, b, m, event in done]
    return reps, max(d[3] for d in done) - min(d[2] for d in done)


def measure_parallel(k):
    """Row 9. The same list of questions, with a fixed number of chats at once."""
    run, every = k.run, compare.ALL_CHATS
    k.rec["batches"] = []
    for r, phase in k.rounds():
        jobs = [(p, number(i, r), k.engine.prompt(p, number(i, r), k.final)) for i, p in enumerate(run["prompts"], 1)]
        k.pause(phase)
        reps, wall = together(k, jobs, run["parallel"], phase)
        tokens = sum(x["gen_tokens"] for x in reps)
        k.rec["batches"].append({"repetition": r, "phase": phase, "wall_s": round(wall, 3), "gen_tokens": tokens,
                                 "total_tps": tokens / wall, "slots_used": len({x["slot"] for x in reps})})
        if len({x["slot"] for x in reps}) < min(run["parallel"], len(jobs)):
            k.rec["warnings"].append(f"{phase} {r}: fewer chats than requested ran at the same time")
        print(f"  {phase} {r}: together {tokens / wall:.2f} tok/s, each chat "
              f"{statistics.median(x['gen_tps'] for x in reps):.2f} tok/s", flush=True)
    measured = [x for x in k.rec["repetitions"] if x["phase"] == "measured"]
    k.rec["results"][every] = {**summarize(measured, ("gen_tps", "ttft_ms")), "total_tps": stats(
        [b["total_tps"] for b in k.rec["batches"] if b["phase"] == "measured"])}
    for p in run["prompts"]:
        k.rec["results"][p] = summarize(k.reps(p), ("gen_tps", "ttft_ms"))


def measure_load(k):
    """Row 23. Every repetition starts a new process. The model hash was just checked, so Windows already has
    the file in memory: this is a repeated start, not the first one after a reboot."""
    prompt_id = k.run["prompts"][0]
    for r, phase in k.rounds():
        k.pause(phase)
        if r > 1 - k.run["warmup"]:
            k.restart()
        ready = k.engine.ready_s
        rep = k.ask(prompt_id, number(1, r), phase, speed=False)
        rep.update(load_s=ready, first_answer_s=ready + rep["ttft_ms"] / 1e3)
        print(f"  {phase} {r}: ready after {ready:.2f} s, first token after {rep['first_answer_s']:.2f} s", flush=True)
    k.rec["results"][prompt_id] = summarize(k.reps(prompt_id), ("load_s", "first_answer_s"))


def measure_answer(k):
    """Row 29. Time until the answer is finished, thinking included. The server's flags decide about thinking."""
    for r, phase in k.rounds():
        for i, prompt_id in enumerate(k.run["prompts"], 1):
            k.pause(phase)
            messages = [{"role": "user", "content": tagged(load_prompt(prompt_id, k.final), number(i, r))}]
            limit = 32 if phase == "warmup" else None
            rep = k.one(prompt_id, phase, number(i, r), lambda: k.engine.chat(messages, limit, thinking=None))
            rep["answer_s"] = rep["wall_ms"] / 1e3 if rep["stop_reason"] != "limit" else None
            if phase == "measured":
                if rep["answer_s"] is None:
                    k.rec["warnings"].append(f"{prompt_id} {r}: not finished after {rep['gen_tokens']} tokens, not counted")
                print(f"  {prompt_id} {r}: {rep['wall_ms'] / 1e3:.1f} s, {rep['gen_tokens']} tokens, "
                      f"{'finished' if rep['answer_s'] else 'NOT FINISHED'}", flush=True)
    for prompt_id in k.run["prompts"]:
        k.rec["results"][prompt_id] = summarize(k.reps(prompt_id), ("answer_s", "gen_tps"))


def measure_quality(k, reference):
    """The 10 questions of research/models.md. The answers are graded here and saved in full."""
    run = k.run
    k.ask_other(1, speed=False)  # a new server answers its first request differently with MTP drafting, see warm_up()
    if run["mode"] == "answer":  # thinking stays as the run's flags set it
        reps = [k.one(q, "measured", i, lambda: k.engine.chat(
            [{"role": "user", "content": load_prompt(f"quality/{q}")}], need_text=False, thinking=None), speed=False)
            for i, q in enumerate(quality.CHECKS, 1)]
    else:
        m = k.engine.model
        jobs = [(q, i, f"{m['prompt_prefix']}{load_prompt(f'quality/{q}')}{m['prompt_suffix']}")
                for i, q in enumerate(quality.CHECKS, 1)]
        reps, _ = together(k, jobs, run["parallel"], "measured", speed=False)
    answers = {rep["prompt"]: graded(k, rep, quality.grade) for rep in sorted(reps, key=lambda x: x["number"])}
    verdict = quality.judge(answers, reference) if reference else {"passed": None}
    k.rec["quality"] = {"reference": reference["run_id"] if reference else None, **verdict}


def graded(k, rep, grade):
    """Grades one answer, keeps the result in the record and shows it."""
    q = rep["prompt"]
    passed, reason = grade(q, rep["output_text"], rep["stop_reason"], WORK)
    k.rec["results"][q] = {"passed": passed, "reason": reason, "prompt_tokens": [rep["prompt_tokens"]], "gen_tokens": [rep["gen_tokens"]]}
    print(f"  {q}: {'right' if passed else 'WRONG'}, {reason}", flush=True)
    return {"passed": passed, "reason": reason, "output_text": rep["output_text"]}


def measure_exam(k, name, references, first=None):
    """The questions of the exam with this name, one after the other. For any setup but the two references, the verdict follows; see
    exam.py. first: the record of the setup's first exam, if this is the second one."""
    k.ask_other(1, speed=False)  # as in the check above
    questions, start = exam.QUESTIONS[name], k.now()
    for i, q in enumerate(questions, 1):
        text = k.engine.prompt(f"{name}/{q}", i)
        rep = k.one(q, "measured", i, lambda: k.engine.complete(text, need_text=False), speed=False)
        graded(k, rep, lambda q, *answer: exam.grade(questions[q], *answer))
    if k.run["name"] in exam.REFERENCES:
        found = {"right": sum(r["passed"] for r in k.rec["results"].values()), "asked": len(questions), "minutes": round((k.now() - start) / 60, 1)}
    else:
        found = {"references": [r["run_id"] for r in references], **exam.judge(k.rec, *references, first)}
    k.rec["exam"].update(found)


def measure_ties(k, pair):
    """The near-tie check: see ties.py. pair: the answers of two runs to the same requests, and which runs those were."""
    jobs = pair.pop("answers")
    several = len({j["prompt"] for j in jobs}) < len(jobs)
    for job in jobs:
        name = f"{job['prompt']} {job['number']}" if several else job["prompt"]
        text = k.engine.prompt(job["prompt"], job["number"], k.final)
        if digest(text) != job["prompt_sha256"]:
            raise RunError(f"{name}: the prompt has changed since the two runs")
        plain, other = job["ids"] or (k.engine.tokens(job["plain"]), k.engine.tokens(job["other"]))
        at = ties.first_difference(plain, other)
        if at is None:
            k.rec["results"][name] = {"identical": True}
            continue
        likeliest = k.engine.likeliest(text, plain[:at], ties.COUNT)
        r = k.rec["results"][name] = {"position": at + 1, **ties.judge(likeliest, *(x[at] if at < len(x) else None for x in (plain, other)))}
        print(f"  {name}: {ties.describe(r, words=not k.final)}", flush=True)  # held-out answers are never shown
    k.rec["ties"] = {**pair, "summary": ties.summary(k.rec["results"])}
    print(f"  {k.rec['ties']['summary']}" + (f". {exam.EXPLAINS}" if "exam" in pair else ""), flush=True)


MEASURE = {"standard": measure_standard, "chat": measure_chat, "parallel": measure_parallel, "load": measure_load,
           "answer": measure_answer, "headline": measure_headline}


# ---------------------------------------------------------------- one run

def hidden_settings():
    """llama.cpp also reads options from these files, if they exist."""
    return [f"%{v}%\\llama\\config.ini" for v in ("PROGRAMDATA", "APPDATA")
            if os.environ.get(v) and Path(os.environ[v], "llama", "config.ini").exists()]


def plans(smoke):
    """SHA-256 of the files with our predictions, so that anybody can check that they were written before the run. This works
    only with the version that the run saw, so results/raw/plans/ keeps every version once."""
    out = {}
    for name in PLANS:
        path = ROOT / name
        if not path.is_file():
            out[name] = None
            continue
        data = path.read_bytes()
        out[name] = hashlib.sha256(data).hexdigest()
        copy = raw_folder(False) / "plans" / f"{path.stem}-{out[name][:16]}{path.suffix}"
        if not smoke and not copy.exists():
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(data)
    return out


def lock_owner(path):
    """What the lock file says, or None if it is left over: the process that it names has ended, or it names none, is old,
    and no engine is running."""
    try:
        text, age = path.read_text(encoding="utf-8", errors="replace").strip(), time.time() - path.stat().st_mtime
    except FileNotFoundError:
        return None
    pid = re.search(r"\bpid (\d+)", text)
    if int(pid[1]) not in winsys.processes() if pid else age > LOCK_MAX_S and not other_engines():
        return None
    return text or "by somebody who left no name"


@contextlib.contextmanager
def engine_lock(task):
    """Two engines at the same time would slow each other down. So whoever starts one on this laptop first creates
    engines/IN-USE.txt, and deletes it afterwards. The harness keeps it for a whole session, breaks included."""
    path = ROOT / LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            with open(path, "x", encoding="utf-8", newline="\n") as f:
                f.write(f"{task}, started {dt.datetime.now():%Y-%m-%d %H:%M:%S}, pid {os.getpid()}. In use as long as this "
                        "process exists, however old this file is.\n")
            break
        except FileExistsError:
            owner = lock_owner(path)
            if owner:
                raise RunError(f"refused: an engine is in use: {owner}. See {LOCK}") from None
            print(f"  replacing {LOCK}, which was left over")
            remove(path)
    try:
        yield
    finally:
        remove(path)


def other_engines():
    """Engines that somebody else is running at the moment, as text."""
    return ", ".join(f"{name} (pid {pid})" for pid, (name, *_) in winsys.processes().items()
                     if re.fullmatch(r"(llama-[\w-]+|ovms)\.exe", name, re.I))


def harness():
    return {name: sha256_file(BENCH / name) for name in CODE}


def join_problem(cfg, runs, session, raw, final, kind=None):
    """Why these runs cannot be added to an earlier session, or None. kind: as in execute()."""
    records = (json.loads(p.read_text(encoding="utf-8")) for p in raw.glob("*.json") if compare.FILE.fullmatch(p.name))
    old = [r for r in records if r["session"] == session]
    if not old:
        return f"there is no session {session}"
    if any(r["harness_sha256"] != harness() for r in old):
        return f"the harness has changed since session {session}"
    if any(r["final"] != final for r in old):
        return f"session {session} used {'the usual' if final else 'the held-out'} prompts"
    for run in runs:
        now = compare.settings(Sanitizer()(dict(run, repetitions=repetitions(cfg, run))))
        if any(r["config"]["name"] == run["name"] and compare.settings(r["config"]) != now for r in old):
            return f"{run['name']} had other settings in session {session}"
        other = next((r["config"] for r in old if r["kind"] == kind == "headline" and r["config"]["headline_minutes"] != run["headline_minutes"]), None)
        if other:
            return (f"{other['name']} was measured for {other['headline_minutes']:g} minutes in session {session}, and {run['name']} would get "
                    f"{run['headline_minutes']:g}. Both sides need the same time")
    return None


def execute(cfg, run, session, kind=None, final=False, against=None, repeat_slow=False):
    """Run once and always save a record. Returns it.

    kind: None for the run's own mode, or "headline", "quality", "exam" or "ties". against: for quality the reference to judge by,
    for an exam its name and the records of its two references, for ties the answers to look into. repeat_slow: see check_passes()."""
    clean = Sanitizer()
    stamp = dt.datetime.now(dt.timezone.utc)
    suffix = f"_{kind}" if kind else ""
    kind = kind or run["mode"]
    run_id = f"{stamp:%Y%m%dT%H%M%SZ}_{run['name']}{suffix}_{secrets.token_hex(2)}"
    smoke = bool(cfg["models"][run["model"]].get("smoke"))
    if kind == "quality":
        prompts = [f"quality/{q}" for q in quality.CHECKS]
        limit = run["max_tokens"] if run["mode"] == "answer" else quality.MAX_TOKENS  # thinking uses up tokens too
        run = dict(run, context=quality.CONTEXT, max_tokens=limit)
    elif kind == "exam":
        prompts = [f"{against['name']}/{q}" for q in exam.QUESTIONS[against["name"]]]
        run = dict(run, max_tokens=exam.MAX_TOKENS)
    elif kind == "ties":
        prompts = list(dict.fromkeys(x["prompt"] for x in against["answers"]))
    else:
        prompts = [f"{HELD_OUT}/{p}" if final else p for p in cfg["prompt_sets"][run["prompt_set"]]]
    run = dict(run, prompts=prompts, repetitions=repetitions(cfg, run))
    rec = {
        "schema": 3, "order": "interleaved", "run_id": run_id, "session": session, "status": "failed", "error": None,
        "stopped": False,  # by somebody or something outside this program, before its end
        "purpose": "SMOKE TEST - not a finding" if smoke else "benchmark",
        "kind": kind, "final": final, "track": run["track"], "config": run, "untried_flags": untried(cfg, run),
        "started_utc": stamp.isoformat(timespec="seconds"),
        "harness_sha256": harness(),
        "python": sys.version.split()[0], "engine_version": None, "own_build": None, "model": None, "draft_model": None, "hardware": None,
        "start": None, "max_temp_c": None, "conditions_before": None, "probes": [], "memory_handed_out_s": None, "passes_of_4": None,
        "repeated": False, "results": {}, "repetitions": [],
        "warnings": []}
    if kind == "exam":
        rec["exam"] = {"name": against["name"], "questions_sha256": exam.SHA256[against["name"]]}
    judged = kind == "exam" and run["name"] not in exam.REFERENCES
    engine = sampler = gpu = None
    finals, interrupted = [], None
    trace = raw_folder(smoke) / f"{run_id}.running"  # stays behind only if the harness is killed or the laptop goes down
    trace.parent.mkdir(parents=True, exist_ok=True)
    trace.write_text(json.dumps(clean(dict(rec, stopped=True, error="no end was recorded: it still runs, or it was ended from outside")), indent=1), encoding="utf-8")
    print(f"[{run_id}]", flush=True)
    try:
        if not winsys.on_ac():
            raise RunError("refused: the laptop is not on AC power")
        rec["laptop"] = winsys.laptop()
        if rec["laptop"]["lid"] != "open":
            if rec["laptop"]["lid"] == "closed" and not smoke:
                raise RunError("refused: the lid is closed. This laptop then holds the whole chip at about 8 W instead of 28 W. "
                               "Open the lid and start again")
            rec["warnings"].append("the lid is closed" if rec["laptop"]["lid"] else "Windows does not say whether the lid is open")
        if other_engines():
            raise RunError(f"refused: another engine is running: {other_engines()}")
        answers = run["repetitions"] * (len(prompts) if run["engine"] != "llama-bench" else 1)
        if kind in MODES and (answers < MIN_ANSWERS or run["warmup"] < 1):
            raise RunError(f"refused: needs at least {MIN_ANSWERS} measured answers or repetitions, and 1 warmup")
        if judged and not against["references"]:
            raise RunError(f"refused: {' and '.join(exam.REFERENCES)} have to finish the exam first")
        if judged and not smoke and against["references"][0]["exam"]["right"] < exam.MIN_COUNTED:
            raise RunError(f"refused: only {against['references'][0]['exam']['right']} questions count, and a verdict needs {exam.MIN_COUNTED}. The "
                           "questions may still be changed, because only the references have answered them")
        rec["plans_sha256"] = plans(smoke)
        if None in rec["plans_sha256"].values():
            rec["warnings"].append("a file with our predictions is missing, so this run cannot show that they came first")
        if hidden_settings():
            raise RunError(f"refused: {' and '.join(hidden_settings())} may change the engine's settings")
        if run["engine"] != "llama-bench":
            for p in prompts:
                load_prompt(p, final)
        rec["hardware"] = winsys.hardware()
        model = resolve_model(cfg, run["model"], run["engine"] != "llama-bench")
        draft = None
        if run["draft_model"]:  # the MTP helper for OpenVINO's own server is in the folder of the main model
            draft = model if run["draft_model"] == run["model"] else resolve_model(cfg, run["draft_model"], False)
        for key, m in (("model", model), ("draft_model", draft)):
            if m:
                rec[key] = {"name": m["name"], "file": m["path"], "size_bytes": m["size_bytes"],
                            "sha256": m["actual_sha256"], "source": m.get("source"), "helper": m.get("helper"),
                            "prompt_prefix": m.get("prompt_prefix"), "prompt_suffix": m.get("prompt_suffix")}
        engine = ENGINES[run["engine"]](cfg, run, model, draft, run_id)
        rec["engine_version"] = engine.version()
        rec["engine_sha256"] = {engine.image: sha256_file(engine.exe(engine.image))}
        rec["own_build"] = engine.own_build()
        if judged and against["name"] == exam.SECOND:  # only now, all files of this setup are known
            against = dict(against, first=first_exam(raw_folder(smoke), clean(rec)))
        gpu = GpuSensors()  # its library takes about 65 MiB, so it has to be there before the free RAM is measured
        # Only now, because checking the model file has just heated the processor.
        timed = kind not in ("ties", "exam")  # these measure no speed, so they need not wait for a cool laptop
        if needs_probe(run, kind, smoke):
            check_memory(cfg, run, rec)
        start = rec["start"] = cool_down(run if timed else dict(run, cooldown_limit_s=0), lid_matters=not smoke)
        print(f"  starting at {degrees(start['thermal_c'])} after {start['waited_s']:.0f} s", flush=True)
        if start["warm"] and timed:
            rec["warnings"].append(f"started warm: {degrees(start['thermal_c'])}, target {degrees(start['target_c'])}, "
                                   f"waited {start['waited_s']:.0f} s")
        if start["busy"] and timed:
            load = "load unknown" if start["cpu_load_pct"] is None else f"{start['cpu_load_pct']}% busy"
            rec["warnings"].append(f"started without a quiet processor: {load}, target under {run['start_load_pct']}%")
        before = rec["conditions_before"] = conditions()
        if before["power"]["battery_saver"]:
            rec["warnings"].append("battery saver is on")
        if before["cpu_load_pct"] > 15:
            rec["warnings"].append(f"CPU was {before['cpu_load_pct']}% busy before the run")
        weights = model["size_bytes"] + (draft["size_bytes"] if draft and draft is not model else 0)
        if before["available_mib"] < weights / winsys.MIB + 1024:
            rec["warnings"].append("free RAM is below model size + 1 GiB; the run may measure the SSD")
        engine.start()
        sampler = winsys.Sampler(engine.proc, gpu=gpu, watch_lid=not smoke)
        sampler.start()
        if run["engine"] == "llama-bench":
            rec["modules"] = engine.wait(sampler)
            rec["results"], rec["engine_rows"] = engine.results()
            confirm_switches(rec, engine.log_text())
            rec["repetitions"] = engine.timeline(rec["results"], rec["engine_rows"], sampler)
            if not rec["repetitions"]:
                rec["warnings"].append("times and temperatures of the single repetitions are unknown")
        else:
            rec["load_s"] = round(engine.ready_s, 2)
            rec["modules"] = engine.proc.modules(engine.image, BACKENDS)
            k = Recorder(engine, run, rec, finals, sampler, final)
            if kind == "quality":
                measure_quality(k, against)
            elif kind == "exam":
                measure_exam(k, **against)
            elif kind == "ties":
                measure_ties(k, dict(against))
            else:
                MEASURE[kind](k)
            if run["draft_model"] and not any(r.get("draft_tokens") for r in rec["repetitions"]):  # if every answer was very short
                raise RunError("the draft model made no guesses in the whole run")
            if kind in ("standard", "headline"):
                rec["totals"] = totals(rec["results"], KIND_METRICS[kind])
        check_laptop(sampler)
        if kind in ("standard", "parallel", "answer"):
            check_drift(rec)
        notes = [r["quarter_note"] for r in rec["repetitions"] if r["phase"] == "measured" and r.get("quarter_note")]
        for why in dict.fromkeys(notes) if kind not in ("quality", "exam") else []:
            rec["warnings"].append(f"no speed for the start and end of {notes.count(why)} answers: {why}")
        rec["status"] = "ok"
    except RunError as e:
        rec["error"], rec["stopped"] = str(e), e.stopped
    except KeyboardInterrupt as e:
        rec["error"], rec["stopped"], interrupted = "interrupted by the user", True, e
    except Exception as e:  # unexpected: still a recorded failure
        rec["error"] = f"{type(e).__name__}: {e}"
    finally:
        if sampler:
            sampler.stop()
            rec["samples"], rec["sampler_errors"], rec["sampler_cost"] = sampler.rows, sampler.errors, sampler.cost
            add_temperatures(rec["repetitions"], sampler.rows)
            if sampler.errors:
                rec["warnings"].append(f"{len(sampler.errors)} samples failed: {sampler.errors[0]}")
            if not any("loaded_mhz" in s for s in sampler.rows):
                rec["warnings"].append("no clock speeds were recorded, so the clock guard could not check this run")
            rec["longest_low_clock_s"] = winsys.low_clock_seconds(sampler.rows)
            rec["longest_below_base_s"] = winsys.below_base_seconds(sampler.rows)
            if rec["longest_below_base_s"] >= winsys.LOW_CLOCK_S:
                rec["warnings"].append(f"under heavy load the processor stayed below its base clock for "
                                       f"{rec['longest_below_base_s']:.0f} s: some limit slowed it down")
            g = rec["gpu"] = gpu_summary(sampler.rows)
            if g and g["slow_pct"] > 10:
                rec["warnings"].append(f"the GPU ran below {SLOW_GPU:.0%} of its normal {GPU_MHZ} MHz in {g['slow_pct']:.0f}% of the time it was "
                                       f"busy; usual clock {g['mhz']:.0f} MHz. Limits: "
                                       + (", ".join(f"{why} {pct:.0f}%" for why, pct in g["limited_by_pct"].items()) or "none named"))
            power = rec["chip_power_w"] = chip_power(sampler.rows)
            if power and power["median"] < LOW_POWER_W:
                rec["warnings"].append(f"under load the chip got only {power['median']:.1f} W ({power['min']:.1f} to {power['max']:.1f}): "
                                       "something holds it back. Is the lid open, and the original charger connected?")
            if not any("gpu_mhz" in s for s in sampler.rows):
                rec["warnings"].append(f"no GPU readings: {gpu.problems or 'the sensors gave none in time'}")
            rec["max_temp_c"] = max((h for h in map(winsys.hottest, sampler.rows) if h is not None), default=None)
            rec["loaded_clock_mhz"] = loaded_clocks(sampler.rows)
            if min((s.get("battery_mw", 0) for s in sampler.rows), default=0) < -1000 and not sampler.lost_ac:
                rec["warnings"].append("the battery was discharging although the charger was connected")
        if "laptop" in rec:  # as it was at the start, and every change since then
            rec["laptop"]["changes"] = winsys.laptop()["changes"][len(rec["laptop"]["changes"]):]
        if gpu:
            gpu.close()
            rec["gpu_sensors"] = {"cost": gpu.cost, "problems": gpu.problems}
        if engine:
            if engine.proc:
                rec["started_pids_left_running"] = engine.stop()
                free = [s["available_mib"] for s in rec.get("samples", [])]
                before = rec["conditions_before"] or {}
                rec["memory"] = {**engine.peak, "lowest_available_ram_mib": min(free) if free else None,
                                 "available_ram_drop_mib": round(before["available_mib"] - min(free), 1)
                                 if free and before else None}
                if rec["started_pids_left_running"]:
                    rec["status"], rec["error"] = "failed", "an engine process did not stop"
            rec["command"] = engine.command
            log = engine.log_text()
            rec["engine_log_facts"], rec["model_buffers_mib"], rec["chat_memory"] = log_facts(log), model_buffers(log), chat_memory(log)
            rec["memory_handed_out_s"] = handed_out(log)
            check_passes(rec, log, repeat_slow)
        shutil.rmtree(WORK / "slots", ignore_errors=True)
        try:
            since = dt.datetime.fromisoformat(rec["start"]["time_utc"]) if rec["start"] else stamp
            rec["power_events"] = winsys.power_events(since)
            resets = [e for e in rec["power_events"] if e["event"] == 12]
            if resets:
                who = sorted({os.path.basename(e["data"].get("ProcessPath", "?")) for e in resets})
                rec["warnings"].append(f"the power plan was reset {len(resets)} times during the run, by {', '.join(who)}")
        except Exception as e:
            rec["power_events"] = {"error": repr(e)}
        try:
            rec["conditions_after"] = conditions()
        except Exception as e:
            rec["conditions_after"] = {"error": repr(e)}
        rec["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        save(rec, engine, finals, smoke, clean)
        remove(trace)
    if interrupted:
        raise interrupted
    return rec


# ---------------------------------------------------------------- the checks of finished runs

def headline_problem(run):
    """Why this run cannot be measured without pauses, or None."""
    if run["engine"] != "llama-server" or run["mode"] != "standard" or run["prompt_set"] != "standard":
        return "headline needs a llama-server run with mode standard and prompt set standard"
    if run["fresh_server"]:
        return "headline cannot measure drafting that remembers earlier requests: it would need a new server, and so a pause, " \
               "before every answer"
    return None


def final_problem(cfg, run):
    """Why this run cannot use the held-out prompts, or None."""
    missing = [p for p in cfg["prompt_sets"][run["prompt_set"]] if not (BENCH / "prompts" / HELD_OUT / f"{p}.txt").is_file()]
    if run["engine"] != "llama-server" or run["mode"] not in ("standard", "parallel") or missing:
        return f"there are no held-out prompts for {run['name']}"
    return None


def tie_job(raw, name_a, name_b, session):
    """(run, answers) for the near-tie check of two finished runs. The plain setup starts with the settings of its record."""
    records, session = compare.load(raw, [name_a, name_b], session)
    a, b = (next(r for r in records if r["status"] == "ok" and r["config"]["name"] == n) for n in (name_a, name_b))
    if a["config"]["engine"] != "llama-server" or drafts(a["config"]) or a["kind"] != "standard" or b["kind"] != "standard":
        raise compare.CompareError(f"{name_a} has to be a plain llama-server run without drafting, and both need mode standard")
    if a["config"]["temperature"] or b["config"]["temperature"] or a["model"]["sha256"] != b["model"]["sha256"]:
        raise compare.CompareError("both runs need temperature 0 and the same model file; otherwise different answers are normal")
    answers = ties.pairs(a, b)
    if not answers:
        raise compare.CompareError(f"{name_a} and {name_b} have no answer to the same request")
    return a["config"], {"other": name_b, "runs": [a["run_id"], b["run_id"]], "measured_in": session, "final": a["final"],
                         "answers": answers}


def exam_tie_job(raw, name_a, name_b):
    """The same for the wrong answers in the newest finished exam of B that nobody has looked into yet. A got all of them right."""
    if name_a != exam.GPU:
        raise compare.CompareError(f"the wrong answers of an exam can only be compared with those of {exam.GPU}")
    found = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(raw.glob(f"*_{name_b}_exam_????.json"), reverse=True)]
    b = next((r for r in found if r["status"] == "ok" and r["exam"].get("wrong") and not compare.exam_ties(raw, r)), None)
    if b is None:
        raise compare.CompareError(f"{name_b} has no finished exam with wrong answers that still need this check")
    a, name = json.loads((raw / f"{b['exam']['references'][0]}.json").read_text(encoding="utf-8")), b["exam"]["name"]
    answers = [{**x, "prompt": f"{name}/{x['prompt']}"} for x in ties.pairs(a, b) if x["prompt"] in b["exam"]["wrong"]]
    return a["config"], {"other": name_b, "runs": [a["run_id"], b["run_id"]], "measured_in": b["session"], "final": False, "exam": name,
                         "answers": answers}


def raw_folder(smoke):
    return (RESULTS / "smoke" if smoke else RESULTS) / "raw"


def quality_problem(run, as_reference):
    """Why the 10 questions cannot be asked with this run, or None."""
    if run["engine"] == "llama-bench":
        return "llama-bench writes no text; check the matching llama-server run"
    if run["mode"] == "chat":
        return "the quality check runs without caching; compare the saved answers of the two chat runs instead"
    if "+" in run["name"]:
        return "the quality check belongs to a run without a variation"
    if as_reference and (run["mode"] != "standard" or run["draft_model"] or spec_types(run)
                         or "-dev none" not in " ".join(run["args"])):
        return "the reference has to be a plain CPU run without drafting, such as server-cpu"
    return None


def exam_problem(cfg, raw, runs, which):
    """Why these runs cannot take the exam with this name one after the other, or None."""
    if which not in exam.QUESTIONS:
        return f"nobody has written {which}.toml yet. README.md says who may do that, and how"
    for i, run in enumerate(runs):
        name, model = run["name"], cfg["models"][run["model"]]
        if run["engine"] != "llama-server" or run["mode"] != "standard" or "+" in name:
            return f"{name}: the exam is for llama-server runs with mode standard and without a variation"
        if name not in exam.REFERENCES:
            asked = [r["name"] for r in runs[:i] if r["model"] == run["model"]]  # by this same command
            missing = [x for x in exam.REFERENCES if x not in asked and not exam.finished(raw, x, model["sha256"], which)]
            if missing:
                return (f"{name}: with this model file, {' and '.join(missing)} must take the exam first: exam {' '.join(exam.REFERENCES)} {name}"
                        + (" --second" if which == exam.SECOND else ""))
    older = [] if cfg["models"][runs[0]["model"]].get("smoke") else exam.answered_before_a_change(raw)
    if older:
        return (f"the questions or the rules ({', '.join(exam.RULES)}) have changed since {older[0]} answered them. After that, they must "
                "stay as they were")
    return None


def first_exam(raw, rec):
    """The first exam of the setup in this record. If it did not end as a narrow fail, there is no second one."""
    first = compare.exams_of(raw, rec).get(exam.FIRST)
    if not first or first["exam"]["verdict"] != exam.OPEN:
        raise RunError(f"refused: the second exam is only for a setup whose first one ended with {exam.OPEN}. Here: "
                       + (first["exam"]["verdict"] if first else "no finished first exam with the same flags and files"))
    return first


def find_reference(raw, model_sha256, run_id=None):
    """The newest reference for this model file, or the one with this run ID."""
    for p in sorted(raw.glob("*_quality-reference_*.json"), reverse=True):
        ref = json.loads(p.read_text(encoding="utf-8"))
        if ref["run_id"] == run_id or run_id is None and ref["model"]["sha256"] == model_sha256:
            return ref
    return None


def record_reference(cfg, run, session):
    """Asks everything twice and saves what may be used to judge other settings. Returns True if both runs worked."""
    recs = [execute(cfg, run, session, "quality") for _ in range(2)]
    if any(r["status"] != "ok" for r in recs):
        return False
    graded = []
    for r in recs:
        texts = {x["prompt"]: x["output_text"] for x in r["repetitions"]}
        graded.append({q: {**x, "output_text": texts[q]} for q, x in r["results"].items()})
    ref = quality.make_reference(*graded)
    run_id = f"{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}_{run['name']}_quality-reference_{secrets.token_hex(2)}"
    path = raw_folder(cfg["models"][run["model"]].get("smoke")) / f"{run_id}.json"
    ref = {"run_id": run_id, "kind": "quality-reference", "session": session, "purpose": recs[0]["purpose"],
           "runs": [r["run_id"] for r in recs], "config": recs[0]["config"], "model": recs[0]["model"], **ref}
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        json.dump(Sanitizer()(ref), f, indent=1, ensure_ascii=False)
    print(f"  reference {run_id}: {len(ref['counted'])} of {len(quality.CHECKS)} questions usable")
    for q, why in ref["dropped"].items():
        print(f"  dropped {q}: {why}")
    return True


# ---------------------------------------------------------------- saving

STATS = ("median", "min", "max", "stdev")
# Every kind of run measures something else, so each has its own table: results/summary-<kind>.csv.
# summary.csv belongs to the first harness version, which measured in another order, and is never touched.
KIND_METRICS = {"standard": (*SPEEDS, *THOUGHT), "headline": ("gen_tps", "answer_tps", *THOUGHT), "chat": ("ttft_ms",),
                "parallel": ("total_tps", "gen_tps", "ttft_ms"), "load": ("load_s", "first_answer_s"),
                "answer": ("answer_s", "gen_tps"), "quality": (), "exam": (), "ties": ()}
GRADED = ["passed", "reason", "check_passed", "reference"]
HEADLINE = ["warmup_s", "measured_s", "change_pct", "first_minute_temp_c", "last_minute_temp_c"]
TIES = ["identical", "position", "gap_points", "first_pct", "second_pct", "plain_rank", "other_rank", "between_these_two"]
KIND_EXTRA = {"standard": ["unfinished"], "headline": [*HEADLINE, "unfinished"], "chat": ["cached_tokens"], "parallel": ["chats_at_once"],
              "quality": GRADED, "exam": ["exam", "passed", "reason", "verdict", "reference"], "ties": ["other_run", *TIES]}
LABELS = {"prompt_tps": ("prompt", "tok/s"), "gen_tps": ("generation", "tok/s"), "ttft_ms": ("first token", "ms"),
          "answer_tps": ("whole answers", "tok/s"),
          "total_tps": ("all chats together", "tok/s"), "load_s": ("ready", "s"), "first_answer_s": ("first token", "s"),
          "answer_s": ("finished answer", "s"), "thinking_tokens": ("thinking", "tokens"), "answer_tokens": ("answer", "tokens")}


def table(kind):
    """The columns of the summary for this kind of run. A row covers one prompt, or several for a type or all prompts."""
    return [
        "run_id", "session", "status", "purpose", "kind", "track", "run", "engine", "engine_version", "model",
        "model_sha256", "draft_model", "context", "test", "prompts", "answers", "prompt_tokens", "gen_tokens",
        *KIND_EXTRA.get(kind, []), *[f"{m}_{s}" for m in KIND_METRICS[kind] for s in STATS],
        *QUARTERS, "draft_tokens", "draft_accepted", "draft_acceptance", "tzs0_c", "tzs1_c", "start_temp_c", "started_warm", "max_temp_c",
        "gpu_mhz", "gpu_slow_pct", "chip_power_w", "user", "peak_working_set_mib", "peak_commit_mib", "lowest_available_ram_mib",
        "available_ram_drop_mib", "power_source", "power_plan", "power_mode", "free_ram_before_mib", "cpu_load_before_pct", "warnings", "error"]


def summary_file(folder, kind):
    """summary-<kind>.csv, or summary-<kind>-2.csv and so on if an older version of the harness wrote other columns there."""
    for n in itertools.count(1):
        path = folder / f"summary-{kind}{f'-{n}' if n > 1 else ''}.csv"
        if not path.exists() or path.stat().st_size == 0:
            return path
        with open(path, newline="", encoding="utf-8") as f:
            if next(csv.reader(f)) == table(kind):
                return path


def summary_rows(rec):
    before, mem, start = rec["conditions_before"] or {}, rec.get("memory") or {}, rec["start"] or {}
    pw = before.get("power") or {}
    base = {"run_id": rec["run_id"], "session": rec["session"], "status": rec["status"], "purpose": rec["purpose"],
            "kind": rec["kind"], "track": rec["track"], "run": rec["config"]["name"],
            "engine": rec["config"]["engine"], "engine_version": rec["engine_version"],
            "model": (rec["model"] or {}).get("file"), "model_sha256": (rec["model"] or {}).get("sha256"),
            "draft_model": (rec["draft_model"] or {}).get("file"),
            "context": {"llama-bench": "per test", "ovms": "as needed"}.get(rec["config"]["engine"], rec["config"]["context"]),
            "power_source": pw.get("source"), "power_plan": (pw.get("plan") or {}).get("name"),
            "power_mode": (pw.get("windows_power_mode") or {}).get("name"),
            "free_ram_before_mib": before.get("available_mib"), "cpu_load_before_pct": before.get("cpu_load_pct"),
            "warnings": len(rec["warnings"]), "error": rec["error"],
            "start_temp_c": winsys.hottest(start), "started_warm": start.get("warm"), "max_temp_c": rec["max_temp_c"],
            "chip_power_w": (rec.get("chip_power_w") or {}).get("median"), "user": rec.get("laptop", {}).get("user"),
            "gpu_mhz": (rec.get("gpu") or {}).get("mhz"), "gpu_slow_pct": (rec.get("gpu") or {}).get("slow_pct"),
            **{k: (rec.get("headline") or {}).get(k) for k in HEADLINE},
            **{k: mem.get(k) for k in ("peak_working_set_mib", "peak_commit_mib", "lowest_available_ram_mib",
                                       "available_ram_drop_mib")}}
    if rec["kind"] == "parallel":
        base["chats_at_once"] = rec["config"]["parallel"]
    if rec["kind"] == "quality":
        base.update(check_passed=(rec.get("quality") or {}).get("passed"), reference=(rec.get("quality") or {}).get("reference"))
    if rec["kind"] == "exam":
        base.update(exam=rec["exam"]["name"], verdict=rec["exam"].get("verdict"), reference=" ".join(rec["exam"].get("references", [])))
    if rec["kind"] == "ties":
        base["other_run"] = (rec.get("ties") or {}).get("other")
    columns = table(rec["kind"])
    if rec["status"] != "ok":  # a failed run gets a row without speeds; partial data stays in its JSON
        return [{c: base.get(c) for c in columns}]
    rows, sets = [], compare.groups(list(rec["results"]))
    for test, r in [*rec["results"].items(), *rec.get("totals", {}).items()]:
        zones = compare.zone_temps(rec, None if test == compare.ALL_CHATS else sets.get(test, [test]))
        answers = r["answers"] if "answers" in r else next((r[m]["n"] for m in KIND_METRICS[rec["kind"]] if r.get(m)), 1)
        row = dict(base, test=test, prompts=r.get("prompts", 1), answers=answers, tzs0_c=zones.get("TZS0"), tzs1_c=zones.get("TZS1"))
        for key in ("prompt_tokens", "gen_tokens", "cached_tokens"):
            row[key] = "/".join(map(str, r[key])) if isinstance(r.get(key), list) else r.get(key)
        for key in ("unfinished", "draft_tokens", "draft_accepted", "draft_acceptance", "passed", "reason", *TIES):
            row[key] = r.get(key)
        for m in KIND_METRICS[rec["kind"]]:
            for s in STATS:
                row[f"{m}_{s}"] = (r.get(m) or {}).get(s)
        for m in QUARTERS:
            row[m] = (r.get(m) or {}).get("median")
        rows.append({c: row.get(c) for c in columns})
    return rows


def append_summary(path, rows, kind):
    new = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, table(kind))
        if new:
            w.writeheader()
        w.writerows(rows)


def remove(path, tries=20):
    """Deletes a temporary file. Another program, such as a virus scanner, may hold it for a moment, and a file left
    behind is no reason to end a session of several hours."""
    for _ in range(tries):
        try:
            return path.unlink(missing_ok=True)
        except PermissionError:
            time.sleep(0.25)
    print(f"  could not delete {path.parent.name}/{path.name}; another program has it open")


def save(rec, engine, finals, smoke, clean):
    raw = raw_folder(smoke)
    raw.mkdir(parents=True, exist_ok=True)
    run_id = rec["run_id"]
    files = {}

    def write(suffix, text):
        path = raw / f"{run_id}{suffix}"
        data = clean(text).encode("utf-8")
        with open(path, "xb") as f:  # "x" refuses to overwrite
            f.write(data)
        files[path.name] = hashlib.sha256(data).hexdigest()

    if engine and engine.log_path.exists():
        write(".engine.log", engine.log_text())
    if engine and engine.out_path.exists():
        write(".stdout.jsonl", engine.out_path.read_text("utf-8", "replace"))
    if finals:
        write(".responses.jsonl", "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in finals))
    rec["raw_files_sha256"] = files
    rec["sanitized"] = "project path, user profile, user name, computer name and public keys were replaced by tags"
    path = raw / f"{run_id}.json"
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        json.dump(clean(rec), f, indent=1, ensure_ascii=False)
    rows = [clean(r) for r in summary_rows(rec)]
    try:
        append_summary(summary_file(raw.parent, rec["kind"]), rows, rec["kind"])
    except OSError as e:  # for example open in Excel: keep the rows beside it instead of losing them
        append_summary(raw.parent / f"summary-{run_id}.csv", rows, rec["kind"])
        print(f"  could not append to the summary ({e}); wrote summary-{run_id}.csv")
    if engine:
        for p in (engine.log_path, engine.out_path):
            remove(p)
    print(f"  {rec['status'].upper()}{': ' + clean(rec['error']) if rec['error'] else ''}")
    for r in [r for r in rows if r["test"] in rec["totals"]] if rec.get("totals") else rows:  # single prompts were shown before
        parts = [f"{LABELS[m][0]} {r[m + '_median']} {LABELS[m][1]} [{r[m + '_min']}..{r[m + '_max']}]"
                 for m in KIND_METRICS[rec["kind"]] if r.get(m + "_median") is not None]
        if r.get("cached_tokens"):
            parts.append(f"{r['cached_tokens']} of {r['prompt_tokens']} prompt tokens from the cache")
        if r.get("first_quarter_tps") is not None:
            parts.append(f"first quarter {r['first_quarter_tps']}, last quarter {r['last_quarter_tps']} tok/s")
        if r.get("draft_acceptance") is not None:
            parts.append(f"drafts accepted {r['draft_acceptance']:.1%}")
        usable = {**rec["results"], **rec.get("totals", {})}.get(r["test"], {}).get("tokens_per_round")
        if usable:
            parts.append(f"{usable:.2f} tokens per round")
        if r.get("unfinished"):
            parts.append(f"{r['unfinished']} NOT FINISHED")
        if parts and r["tzs1_c"] is not None:
            parts.append(f"at TZS1 {r['tzs1_c']:g} C")
        if parts:
            print(f"  {r['test']}{f' ({r['prompts']})' if r['prompts'] > 1 else ''}: " + " | ".join(parts))
    h = rec.get("headline")
    if h:
        change = "" if h["change_pct"] is None else f", last answers {h['change_pct']:+.1f}% against the first ones to the same prompts"
        print(f"  {h['measured_s'] / 60:.1f} minutes without pauses after {h['warmup_s'] / 60:.1f} minutes of warm-up, {h['answers']} answers"
              f"{change}; {h['first_minute_temp_c']} C in the first minute, {h['last_minute_temp_c']} C in the last")
    q = rec.get("quality")
    if rec["status"] == "ok" and q and q["reference"]:
        word = {True: "PASSED", False: "FAILED", None: "NO VERDICT, too few usable questions"}[q["passed"]]
        print(f"  quality check {word}: {len(q['counted']) - len(q['failed'])} of {len(q['counted'])} counted questions right, "
              f"different wording in {len(q['different_wording'])}")
    if rec["status"] == "ok" and rec["kind"] == "exam":
        print(f"  {rec['exam']['name']}: {exam.summary(rec['exam'])}")
    if rec.get("own_build"):
        print(f"  {compare.own_text(rec)}")
    if (rec["draft_model"] or {}).get("helper"):
        print(f"  helper: {rec['draft_model']['helper']}")
    if rec.get("chat_memory"):
        print(f"  chat memory (KV cache) kept as {', '.join(rec['chat_memory'])}")
    if rec.get("memory_handed_out_s") is not None:
        print(f"  memory for the model handed out after {rec['memory_handed_out_s']:g} s")
    if rec.get("passes_of_4"):
        p = rec["passes_of_4"]
        print(f"  a pass of 4 tokens took {p['ms']:g} ms, normal is {p['normal_ms']:g} ({p['slower_pct']:+g}%)")
    if rec.get("model_buffers_mib"):
        print("  weights in: " + ", ".join(f"{k} {v:g} MiB" for k, v in rec["model_buffers_mib"].items()))
    clocks = {k: v for k, v in (rec.get("loaded_clock_mhz") or {}).items() if v}
    if clocks:
        print("  clock while working: " + ", ".join(f"{k} cores {v} MHz" for k, v in clocks.items())
              + f"; hottest {rec['max_temp_c']} C")
    if rec.get("gpu"):
        g = rec["gpu"]
        print(f"  GPU while busy: {g['mhz']:.0f} MHz, slower than normal {g['slow_pct']:.0f}% of the time")
    if rec.get("chip_power_w"):
        p = rec["chip_power_w"]
        print(f"  chip under load: {p['median']:.1f} W [{p['min']:.1f}..{p['max']:.1f}]")
    if rec.get("untried_flags"):
        print("  first use with this engine build, so check the log: " + ", ".join(rec["untried_flags"]))
    for w in rec["warnings"]:
        print(f"  warning: {clean(w)}")
    print(f"  {path.relative_to(ROOT)}", flush=True)


# ---------------------------------------------------------------- command line

def smoke_version(cfg, run):
    """The same settings with the tiny model, to see whether the engine accepts the flags."""
    if run["engine"] == "ovms":
        raise SystemExit(f"{run['name']}: there is no tiny model for OpenVINO's own server; it can only be tried for real")
    if run["draft_model"] and spec_types(run) != {"draft-simple"}:
        raise SystemExit(f"{run['name']}: there is no tiny draft model of this type; it can only be tried for real")
    limit = run["max_tokens"] if run["mode"] in ("chat", "load", "answer") else 1024 if run["thinking"] else 128
    return dict(run, model="smoke", draft_model="smoke" if run["draft_model"] else None, max_tokens=limit, rep_delay_s=0,
                cooldown_limit_s=5, headline_warmup_minutes=0.2, headline_minutes=1)


def show(cfg):
    row = object()
    for n, r in sorted(cfg["runs"].items(), key=lambda x: (x[1]["row"] is None, x[1]["row"] or 0)):
        if r["row"] != row:
            row = r["row"]
            print(f"\nRow {row}" if row is not None else "\nOther")
        off = cfg["engines"][r["build"]].get("switches", {})
        parts = [" ".join(r["args"]), *(f"{k}={v}" for k, v in r["env"].items() if off.get(k) != v)]
        if r["mode"] != "standard":
            parts.append(f"mode={r['mode']}" + (f"({r['parallel']})" if r["mode"] == "parallel" else ""))
        if r["draft_model"]:
            parts.append(f"draft={r['draft_model']}" + (f", {r['guesses']} guesses" if r["guesses"] else ""))
        missing = [x for x in (cfg["models"][r["model"]]["path"], r["draft_model"] and cfg["models"][r["draft_model"]]["path"],
                               cfg["engines"][r["build"]]["dir"]) if x and not (ROOT / x).exists()]
        print(f"  {n:26} vs {r['base'] or '-':22} {' '.join(p for p in parts if p) or '(engine defaults)'}"
              + (f"  | untried: {', '.join(untried(cfg, r))}" if untried(cfg, r) else "")
              + (f"  | NOT DOWNLOADED: {', '.join(missing)}" if missing else ""))
    print("\nVariations, for any llama-server run above with mode standard: NAME+VARIATION")
    for n, change in cfg["variations"].items():
        print(f"  {n:26} {' '.join(f'{k}={v}' for k, v in change.items())}")


def check(cfg):
    """Machine state, model hashes and engine versions, without inference. Returns the number of problems."""
    print(json.dumps(conditions(), indent=1))
    bad = 0
    for name, conf in cfg["models"].items():
        try:
            m = resolve_model(cfg, name, not conf.get("draft_only"))
            print(f"ok         {name}: {m['path']}, hash matches")
        except RunError as e:
            bad += 1
            print(f"NOT READY  {name}: {e}")
    for build in cfg["engines"]:
        run = next(r for r in cfg["runs"].values() if r["build"] == build)
        try:
            print(f"ok         {build}:", ENGINES[run["engine"]](cfg, run, {}, None, "check").version())
        except RunError as e:
            bad += 1
            print(f"NOT READY  {build}: {e}")
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description="LLM benchmark harness")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="show the configured runs, by row of the experiment table")
    sub.add_parser("check", help="show machine state, engine versions and model hashes; no inference")
    gate = argparse.ArgumentParser(add_help=False)
    gate.add_argument("--cooldown-limit", type=float, metavar="S",
                      help="longest wait for a cool and quiet laptop in seconds, instead of the config value")
    order = argparse.ArgumentParser(add_help=False)
    order.add_argument("names", nargs="+")
    order.add_argument("--rounds", type=int, default=1, help="repeat the whole list, every second time with all but the first in reverse order: A B C A C B A B C")
    order.add_argument("--rerun-first", action="store_true", help="run the first name once more at the end")
    order.add_argument("--session", metavar="ID", help="add the runs to this earlier session: to repeat a failed run, or to go on after a break")
    order.add_argument("--final", action="store_true", help="use the held-out prompts; only to confirm a finished choice")
    order.add_argument("--smoke", action="store_true", help="use the tiny model; proves that flags work, not a result")
    p = sub.add_parser("run", parents=[order, gate], help="measure one or more runs")
    p.add_argument("--set", help="use this prompt set instead of the configured one")
    sub.add_parser("headline", parents=[order, gate], help="writing speed without pauses, by which a finished setup is judged")
    p = sub.add_parser("quality", parents=[gate], help="ask the 10 quality questions and grade the answers")
    p.add_argument("names", nargs="+")
    p.add_argument("--reference", action="store_true", help="ask twice on the CPU and save the reference")
    p.add_argument("--against", metavar="RUN_ID", help="judge by this reference, for example that of another model file")
    p.add_argument("--smoke", action="store_true", help="use the tiny model")
    p = sub.add_parser("exam", help=f"the larger set of questions, to confirm a finished setup: exam {' '.join(exam.REFERENCES)} NAME")
    p.add_argument("names", nargs="+")
    p.add_argument("--second", action="store_true", help=f"the second exam, only for a setup whose first one ended with {exam.OPEN}")
    p.add_argument("--smoke", action="store_true", help="use the tiny model")
    pair = argparse.ArgumentParser(add_help=False)
    pair.add_argument("a")
    pair.add_argument("b")
    pair.add_argument("--session", help="instead of the newest session that holds both")
    pair.add_argument("--smoke", action="store_true", help="look in results/smoke")
    p = sub.add_parser("ties", parents=[pair], help="was the plain setup A nearly undecided where the answers of B first differ?")
    p.add_argument("--exam", action="store_true", help=f"look into the wrong answers in the exam of B, with {exam.GPU} as A. Only needed if "
                                                       "this check failed after the exam, where it runs by itself")
    p = sub.add_parser("compare", parents=[pair], help="compare two runs measured in alternating rounds; A is the baseline")
    p.add_argument("--headline", action="store_true", help="compare headline runs instead of normal ones")
    a = ap.parse_args(argv)
    cfg = load_config()

    if a.cmd == "list":
        show(cfg)
        return 0
    if a.cmd == "check":  # reads some 40 GB, which would disturb a benchmark
        try:
            with engine_lock("bench.py check"):
                return min(check(cfg), 1)
        except RunError as e:
            print(e)
            return 1

    names = [a.a, a.b] if a.cmd in ("compare", "ties") else a.names
    runs = [find_run(cfg, n) for n in names]
    for n, r in zip(names, runs):
        if r is None:
            ap.error(f"unknown run {n!r}; see 'list'")
    kind, jobs = None if a.cmd == "run" else a.cmd, None
    if a.cmd in ("compare", "ties"):
        raw = raw_folder(a.smoke or cfg["models"][runs[0]["model"]].get("smoke"))
        try:
            if a.cmd == "compare":
                print(compare.report(compare.compare(raw, a.a, a.b, a.session, a.headline)))
                return 0
            jobs = [exam_tie_job(raw, a.a, a.b) if a.exam else tie_job(raw, a.a, a.b, a.session)]
        except compare.CompareError as e:
            print(e)
            return 1

    if a.cmd in ("run", "headline"):
        runs = [smoke_version(cfg, r) if a.smoke else r for r in runs]
        if getattr(a, "set", None):
            if a.set not in cfg["prompt_sets"]:
                ap.error(f"unknown prompt set {a.set!r}")
            runs = [dict(r, prompt_set=a.set) for r in runs]
        for r in runs:
            problem = headline_problem(r) if kind else None
            if problem:
                ap.error(f"{r['name']}: {problem}")
            if a.final and final_problem(cfg, r):
                ap.error(f"--final: {final_problem(cfg, r)}")
        problem = a.session and join_problem(cfg, runs, a.session, raw_folder(cfg["models"][runs[0]["model"]].get("smoke")), a.final, kind)
        if problem:
            ap.error(f"--session: {problem}")
        jobs = [(r, None) for r in compare.in_turns(runs, a.rounds, int(a.rerun_first))]
    if a.cmd == "quality":
        runs, jobs = [smoke_version(cfg, r) if a.smoke else r for r in runs], []
        for r in runs:
            problem = quality_problem(r, a.reference)
            if problem:
                ap.error(f"{r['name']}: {problem}")
            m = cfg["models"][r["model"]]
            jobs.append((r, None if a.reference else find_reference(raw_folder(m.get("smoke")), m["sha256"], a.against)))
            if not a.reference and not jobs[-1][1]:
                ap.error(f"{r['name']}: no reference for {m['path']}. First run: quality <a CPU run of this model> --reference. "
                         "Or judge by the reference of another model file: --against RUN_ID")
    if a.cmd == "exam":
        runs, which = [smoke_version(cfg, r) if a.smoke else r for r in runs], exam.SECOND if a.second else exam.FIRST
        problem = exam_problem(cfg, raw_folder(cfg["models"][runs[0]["model"]].get("smoke")), runs, which)
        if problem:
            ap.error(problem)
        jobs = [(r, None) for r in runs]
    limit = getattr(a, "cooldown_limit", None)
    if limit is not None:
        jobs = [(dict(r, cooldown_limit_s=limit), against) for r, against in jobs]

    WORK.mkdir(exist_ok=True)
    # Ask Windows not to sleep while this process works. Ends with the process; no setting is changed.
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    session, failed = f"{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}", 0
    if a.cmd in ("run", "headline") and a.session:
        session = a.session
    try:
        with engine_lock(f"bench.py {a.cmd} {' '.join(names)}"):
            for run, against in jobs:
                if getattr(a, "reference", False):
                    ok = record_reference(cfg, run, session)
                else:
                    if a.cmd == "exam":  # only now, because this command may just have asked the references
                        m = cfg["models"][run["model"]]
                        raw = raw_folder(m.get("smoke"))
                        against = {"name": which, "references": exam.references(raw, m["sha256"], which)}
                    final = against["final"] if a.cmd == "ties" else getattr(a, "final", False)
                    rec = execute(cfg, run, session, kind, final, against, repeat_slow=needs_probe(run, kind, a.smoke))
                    if rec["repeated"]:  # slow memory. The second run counts in any case, see experiments/RULES.md
                        rec = execute(cfg, run, session, kind, final, against)
                    ok = rec["status"] == "ok"
                    if ok and a.cmd == "exam" and rec["exam"].get("wrong"):  # the verdict stands; this looks for the reasons
                        plain, against = exam_tie_job(raw, exam.GPU, run["name"])
                        ok = execute(cfg, plain, session, "ties", against=against)["status"] == "ok"
                failed += not ok
    except RunError as e:  # only the lock; everything that goes wrong in a run is in its record
        print(e)
        return 1
    print(f"{len(jobs) - failed} ok, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
