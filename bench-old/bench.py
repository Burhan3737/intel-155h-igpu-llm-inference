"""LLM benchmark harness for one Windows laptop. Python 3.11+, standard library only.

    python bench\\bench.py list | check | run NAME... | sustain NAME

See README.md. Rules this file enforces:
- it refuses to run on battery;
- every attempt is saved, failed ones as failed, and nothing is ever overwritten;
- it only stops processes it started itself.
"""
import argparse
import csv
import ctypes
import datetime as dt
import hashlib
import http.client
import json
import os
import re
import secrets
import statistics
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import winsys

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "bench"
WORK = BENCH / ".work"  # unsanitized engine output while a run is active; emptied afterwards
MIN_REPS = 5
SUSTAINED_PROMPT = "factual"

# Flags the harness controls. Changing them through args would make the record wrong.
MANAGED = {"-m", "--model", "-hf", "-hfr", "--hf-repo", "-hff", "--hf-file", "-c", "--ctx-size", "--host",
           "--port", "-np", "--parallel", "-s", "--seed", "-n", "--n-gen", "--predict", "--n-predict", "-p",
           "--n-prompt", "-r", "--repetitions", "-v", "--verbose", "-o", "--output", "--delay", "--no-warmup", "--cache-prompt",
           "--no-cache-prompt", "--cache-reuse", "-cram", "--cache-ram", "-lv", "--verbosity",
           "--log-verbosity", "-pg", "-md", "--model-draft", "--spec-draft-model"}
ENV_PREFIXES = ("LLAMA_", "GGML_", "HF_", "OMP_", "KMP_")  # never inherited; a run may set them itself


class RunError(Exception):
    """A run that must be recorded as failed."""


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


def llama_metrics(ev):
    """Figures from llama-server's own final event.

    predicted_per_second divides by n-1 tokens, because the first token comes from the prompt pass.
    """
    t = ev["timings"]
    drafted, accepted = t.get("draft_n"), t.get("draft_n_accepted")
    return {"prompt_tokens": t["prompt_n"] + t["cache_n"], "prompt_tokens_cached": t["cache_n"],
            "prompt_ms": t["prompt_ms"], "prompt_tps": t["prompt_per_second"],
            "gen_tokens": t["predicted_n"], "gen_ms": t["predicted_ms"], "gen_tps": t["predicted_per_second"],
            "draft_tokens": drafted, "draft_accepted": accepted,
            "stop_reason": ev.get("stop_type"), "engine_timings": t}


# ---------------------------------------------------------------- configuration

def load_config(path=BENCH / "config.toml"):
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    for name, run in cfg["runs"].items():
        merged = {**cfg["defaults"], "args": [], "env": {}, "draft_model": None, "track": None, **run, "name": name}
        if merged["engine"] not in ENGINES:
            raise SystemExit(f"{name}: unknown engine {merged['engine']}")
        for key in ("model", "draft_model"):
            if merged[key] is not None and merged[key] not in cfg["models"]:
                raise SystemExit(f"{name}: unknown {key} {merged[key]}")
        if merged["draft_model"] and merged["engine"] == "llama-bench":
            raise SystemExit(f"{name}: llama-bench cannot measure speculative decoding; use llama-server")
        for a in merged["args"]:
            if a.split("=")[0] in MANAGED:
                raise SystemExit(f"{name}: {a} is set by the harness; use the config field instead")
        for k in merged["env"]:
            if not k.startswith(ENV_PREFIXES):
                raise SystemExit(f"{name}: environment variable {k} is not allowed here")
        cfg["runs"][name] = merged
    return cfg


def resolve_model(cfg, name, needs_template):
    m = dict(cfg["models"][name], name=name)
    m["file"] = ROOT / m["path"]
    if not m["file"].is_file():
        raise RunError(f"model file not found: {m['path']}")
    if needs_template and not (m.get("prompt_prefix") and m.get("prompt_suffix")):
        raise RunError(f"models.{name} needs prompt_prefix and prompt_suffix")
    m["size_bytes"] = m["file"].stat().st_size
    m["actual_sha256"] = sha256_file(m["file"])
    if not m.get("sha256"):
        raise RunError(f"models.{name}.sha256 is empty; the file has {m['actual_sha256']}")
    if m["sha256"].lower() != m["actual_sha256"]:
        raise RunError(f"model hash mismatch: expected {m['sha256']}, file has {m['actual_sha256']}")
    return m


def render(model, prompt_id, number):
    """The finished prompt. The unique first line stops an engine reusing the previous prompt.

    The number depends only on repetition and prompt, so every engine sees identical text.
    """
    text = (BENCH / "prompts" / f"{prompt_id}.txt").read_text(encoding="utf-8").strip()
    return f"{model['prompt_prefix']}[Request {number:06d}]\n\n{text}{model['prompt_suffix']}"


# ---------------------------------------------------------------- engines

class Engine:
    """Base for one engine. To add another: subclass it, then register it in ENGINES.

    A server needs start(), body(prompt), metrics(final_event) and endpoint. metrics() must return the
    keys of llama_metrics(). Check how the new engine counts cached tokens and the first token.
    """
    image = "llama-server.exe"  # the process that does the inference

    conf_key = "llama_cpp"      # section under [engines] in config.toml

    def __init__(self, cfg, run, model, draft, tag):
        self.run, self.model, self.draft = run, model, draft
        self.conf = cfg["engines"][self.conf_key]
        self.dir = ROOT / self.conf["dir"]
        self.port = self.conf["port"]
        self.log_path = WORK / f"{tag}.engine.log"
        self.out_path = WORK / f"{tag}.stdout.jsonl"
        self.proc = self.conn = self.log = self.out = None
        self.command = []

    def env(self):
        e = {k: v for k, v in os.environ.items() if not k.upper().startswith(ENV_PREFIXES)}
        e.update(self.run["env"])
        return e

    def exe(self, name):
        p = self.dir / name
        if not p.is_file():
            raise RunError(f"engine file missing: {self.conf['dir']}/{name}")
        return p

    def version(self):
        """Ask the binary itself and compare with the config."""
        r = subprocess.run([str(self.exe("llama-server.exe")), "--version"], capture_output=True, text=True,
                           errors="replace", timeout=60, env=self.env(), cwd=ROOT, creationflags=0x08000000)
        line = next((x.strip() for x in (r.stderr + r.stdout).splitlines() if x.startswith("version")), "")
        if not re.search(rf"\bbuild {re.escape(self.conf['version'])}\b", line):
            raise RunError(f"expected llama.cpp build {self.conf['version']}, got: {line!r}")
        return line

    def launch(self, cmd):
        self.command = [str(c) for c in cmd]
        self.log = open(self.log_path, "wb")
        self.out = open(self.out_path, "wb") if self.run["engine"] == "llama-bench" else self.log
        self.proc = winsys.Proc(self.command, self.out, self.log, self.env(), str(ROOT))

    def log_text(self, offset=0):
        if not self.log_path.exists():
            return ""
        with open(self.log_path, "rb") as f:
            f.seek(offset)
            return f.read().decode("utf-8", "replace")

    def alive(self):
        if self.proc.popen.poll() is not None:
            tail = " | ".join(self.log_text().strip().splitlines()[-5:])
            raise RunError(f"engine exited with code {self.proc.popen.returncode}: {tail}")

    # -- HTTP, for the two servers

    def http(self, method, path, body=None, timeout=60):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            data = json.dumps(body) if body is not None else None
            c.request(method, path, data, {"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def wait_ready(self, path):
        """Wait for the server, then prove that the listener is the process we started."""
        end = time.time() + self.run["load_timeout_s"]
        while True:
            self.alive()
            try:
                status, body = self.http("GET", path, timeout=5)
                if status == 200:
                    break
            except OSError:
                pass
            if time.time() > end:
                raise RunError("engine did not become ready in time")
            time.sleep(0.25)
        own, seen = set(self.proc.pids()), winsys.listeners(self.port)
        if not seen or not seen <= own:
            raise RunError(f"port {self.port} is not served by the process this harness started")

    def check_port_free(self):
        if winsys.listeners(self.port):
            raise RunError(f"port {self.port} is already in use; nothing was started or stopped")

    def generate(self, prompt):
        """One streamed request. Returns metrics, text and the engine's final event."""
        offset = self.log_path.stat().st_size
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=self.run["request_timeout_s"])
        first = last = final = None
        text = []
        try:
            c.connect()
            t0 = time.perf_counter()
            c.request("POST", self.endpoint, json.dumps(self.body(prompt)), {"Content-Type": "application/json"})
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
                piece = ev.get("content") or ""
                if piece:
                    first = first or now
                    last = now
                    text.append(piece)
                if ev.get("stop"):
                    final = ev
            wall = time.perf_counter() - t0
        except (OSError, http.client.HTTPException, json.JSONDecodeError) as e:
            self.alive()
            raise RunError(f"request failed: {e!r}") from e
        finally:
            c.close()
        if final is None or first is None:
            raise RunError("the engine returned no text or no final event")
        m = self.metrics(final)
        m["ttft_ms"] = (first - t0) * 1e3
        m["wall_ms"] = wall * 1e3
        n = m["gen_tokens"]
        m["gen_tps_client"] = (n - 1) / (last - first) if n > 1 and last > first else None
        # The engine writes its own timing lines just after the reply; wait for them briefly.
        end = time.time() + 5
        while True:
            printed = printed_timings(self.log_text(offset))
            if len(printed) == 2 or time.time() > end:
                break
            time.sleep(0.05)
        m["printed_prompt_tps"], m["printed_gen_tps"] = printed.get("prompt"), printed.get("gen")
        out = "".join(text)
        m["output_sha256"] = hashlib.sha256(out.encode()).hexdigest()
        m["output_text"] = out
        return m, final

    def stop(self):
        left = self.proc.stop() if self.proc else []
        for f in {self.log, self.out} - {None}:
            f.close()
        return left


class LlamaServer(Engine):
    endpoint = "/completion"
    metrics = staticmethod(llama_metrics)

    def start(self):
        self.check_port_free()
        draft = ["-md", self.draft["path"]] if self.draft else []
        self.launch([self.exe("llama-server.exe"), "-m", self.model["path"], *draft, "-c", self.run["context"],
                     "-np", 1, "--host", "127.0.0.1", "--port", self.port, "--seed", self.run["seed"],
                     "--no-cache-prompt", "--cache-ram", 0, "--offline", "--no-ui", "-lv", 4,
                     *self.run["args"]])
        self.wait_ready("/health")
        self.check_template()

    def check_template(self):
        """The configured prompt format must equal what the model's own chat template produces."""
        status, body = self.http("POST", "/apply-template", {
            "messages": [{"role": "user", "content": "TEST"}], "chat_template_kwargs": {"enable_thinking": False}})
        want = json.loads(body).get("prompt") if status == 200 else f"HTTP {status}"
        got = f"{self.model['prompt_prefix']}TEST{self.model['prompt_suffix']}"
        if got != want:
            raise RunError(f"prompt_prefix/prompt_suffix differ from the model's template: {got!r} vs {want!r}")

    def body(self, prompt):
        return {"prompt": prompt, "n_predict": self.run["max_tokens"], "temperature": 0, "seed": self.run["seed"],
                "repeat_penalty": 1.0, "cache_prompt": False, "stream": True}


class LlamaBench(Engine):
    image = "llama-bench.exe"

    def start(self):
        r = self.run
        self.launch([self.exe("llama-bench.exe"), "-m", self.model["path"],
                     "-p", ",".join(map(str, r["n_prompt"])), "-n", ",".join(map(str, r["n_gen"])),
                     "-r", r["repetitions"], "--delay", r["rep_delay_s"], "-o", "jsonl", "--offline", "-v", *r["args"]])

    def wait(self, sampler):
        modules, end = [], time.time() + self.run.get("bench_timeout_s", 7200)
        while self.proc.popen.poll() is None:
            if sampler.lost_ac:
                raise RunError("AC power was lost during the run")
            if time.time() > end:
                raise RunError("llama-bench timed out")
            modules = sorted({*modules, *self.proc.modules(self.image, r"^ggml-(cpu|vulkan|sycl)")})
            time.sleep(0.5)
        if self.proc.popen.returncode:
            self.alive()
        return modules

    def results(self):
        rows = [json.loads(x) for x in self.out_path.read_text("utf-8", "replace").splitlines() if x.startswith("{")]
        want = len(self.run["n_prompt"]) + len(self.run["n_gen"])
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


ENGINES = {"llama-server": LlamaServer, "llama-bench": LlamaBench}


# ---------------------------------------------------------------- one run

FACTS = re.compile(r"loaded \w+ backend|offloaded \d+/\d+|model buffer size|KV buffer size|using device|"
                   r"system_info|threadpool init|Flash Attention|load_mode|n_u?batch  |no implementations specified|draft")


def log_facts(text, limit=60):
    seen = []
    for line in text.splitlines():
        line = line.strip()[:700]
        if FACTS.search(line) and "=     0.00 MiB" not in line and line not in seen:
            seen.append(line)
    return seen[:limit]


def model_buffers(text):
    """Where the weights went, in MiB. The engine's "offloaded N/N layers to GPU" line also appears in
    CPU-only runs, so these buffer names are the evidence for which device was used."""
    out = {}
    for name, size in re.findall(r"load_tensors:\s+(\S+) model buffer size =\s*([\d.]+) MiB", text):
        out[name] = round(max(out.get(name, 0), float(size)), 2)
    return out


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


def check_rep(m, run):
    """Reasons to reject a repetition, and lesser remarks."""
    warnings = []
    if m["prompt_tokens_cached"]:
        raise RunError(f"prompt cache was used: {m['prompt_tokens_cached']} of {m['prompt_tokens']} tokens")
    if not m["gen_tps"] or not m["prompt_tps"]:
        raise RunError(f"no usable timing ({m['gen_tokens']} tokens generated)")
    if m["prompt_tokens"] + m["gen_tokens"] > run["context"]:
        raise RunError("prompt and answer do not fit in the context")
    if m["printed_gen_tps"] is None:
        warnings.append("the engine printed no timing line to cross-check")
    elif differs(m["gen_tps"], m["printed_gen_tps"], 0.01):
        raise RunError(f"generation speed {m['gen_tps']:.2f} does not match the printed {m['printed_gen_tps']:.2f}")
    if m["gen_tps_client"] and differs(m["gen_tps"], m["gen_tps_client"], 0.05):
        warnings.append(f"client-side speed {m['gen_tps_client']:.2f} differs from {m['gen_tps']:.2f} by over 5%")
    if (run["draft_model"] or "--spec-type" in run["args"]) and not m["draft_tokens"]:
        warnings.append("speculative decoding was requested, but the server reported no drafted tokens")
    if m["gen_tokens"] < 32:
        warnings.append(f"short answer: {m['gen_tokens']} tokens")
    return warnings


def summarize(reps):
    ok = [r for r in reps if r["phase"] == "measured"]
    drafted = sum(r["draft_tokens"] or 0 for r in ok)
    accepted = sum(r["draft_accepted"] or 0 for r in ok)
    return {"draft_tokens": drafted or None, "draft_accepted": accepted if drafted else None,
            "draft_acceptance": round(accepted / drafted, 4) if drafted else None,
            "prompt_tokens": sorted({r["prompt_tokens"] for r in ok}),
            "gen_tokens": sorted({r["gen_tokens"] for r in ok}),
            "prompt_tps": stats([r["prompt_tps"] for r in ok]), "gen_tps": stats([r["gen_tps"] for r in ok]),
            "ttft_ms": stats([r["ttft_ms"] for r in ok])}


def measure_server(engine, run, rec, finals, sampler, minutes):
    def one(prompt_id, number, phase):
        started = time.perf_counter() - sampler.t0
        m, final = engine.generate(render(engine.model, prompt_id, number))
        if sampler.lost_ac or not winsys.on_ac():
            raise RunError("AC power was lost during the run")
        rep = {"prompt": prompt_id, "phase": phase, "number": number, "t_start_s": round(started, 2),
               "t_end_s": round(time.perf_counter() - sampler.t0, 2), **m}
        rec["repetitions"].append(rep)
        finals.append({"prompt": prompt_id, "phase": phase, "number": number, "final_event": final})
        for w in check_rep(m, run):
            rec["warnings"].append(f"{prompt_id} {phase} {number}: {w}")
        return rep

    rec["modules"] = engine.proc.modules(engine.image, r"^ggml-(cpu|vulkan|sycl)")
    if minutes:
        one(SUSTAINED_PROMPT, 0, "warmup")
        reps, t0, number = [], time.perf_counter(), 1
        while time.perf_counter() - t0 < minutes * 60:
            reps.append(one(SUSTAINED_PROMPT, number, "measured"))
            number += 1
        begin, finish = reps[0]["t_start_s"], reps[-1]["t_end_s"]
        first = [r["gen_tps"] for r in reps if r["t_start_s"] < begin + 60]
        last = [r["gen_tps"] for r in reps if r["t_end_s"] > finish - 60]
        a, b = statistics.median(first), statistics.median(last)
        rec["results"] = {f"sustained-{SUSTAINED_PROMPT}": summarize(reps)}
        rec["sustained"] = {"minutes_requested": minutes, "seconds_measured": round(finish - begin, 1),
                            "first_minute_gen_tps": round(a, 3), "last_minute_gen_tps": round(b, 3),
                            "change_pct": round(100 * (b / a - 1), 1), "requests": len(reps)}
        return
    for i, prompt_id in enumerate(run["prompts"], 1):
        # Every prompt has its own warmup: the GPU compiles code for new prompt sizes on first use.
        for r in range(run["warmup"]):
            one(prompt_id, i * 1000 + 900 + r, "warmup")
        for r in range(1, run["repetitions"] + 1):
            time.sleep(run["rep_delay_s"])
            rep = one(prompt_id, i * 1000 + r, "measured")
            print(f"  {prompt_id} {r}/{run['repetitions']}: prompt {rep['prompt_tps']:.1f}, "
                  f"generation {rep['gen_tps']:.2f} tok/s, {rep['gen_tokens']} tokens", flush=True)
        rec["results"][prompt_id] = summarize([x for x in rec["repetitions"] if x["prompt"] == prompt_id])


def execute(cfg, run, session, minutes=None):
    """Run once and always save a record. Returns it."""
    clean = Sanitizer()
    stamp = dt.datetime.now(dt.timezone.utc)
    run_id = f"{stamp:%Y%m%dT%H%M%SZ}_{run['name']}{'_sustained' if minutes else ''}_{secrets.token_hex(2)}"
    smoke = bool(cfg["models"][run["model"]].get("smoke"))
    run = dict(run, prompts=[SUSTAINED_PROMPT] if minutes else cfg["prompt_sets"][run["prompt_set"]])
    rec = {
        "schema": 1, "run_id": run_id, "session": session, "status": "failed", "error": None,
        "purpose": "SMOKE TEST - not a finding" if smoke else "benchmark",
        "kind": "sustained" if minutes else "standard", "track": run["track"], "config": run,
        "started_utc": stamp.isoformat(timespec="seconds"), "harness_sha256": {
            p.name: sha256_file(p) for p in (BENCH / "bench.py", BENCH / "winsys.py")},
        "python": sys.version.split()[0], "engine_version": None, "model": None, "draft_model": None, "hardware": None,
        "conditions_before": None, "results": {}, "repetitions": [], "warnings": []}
    engine = sampler = None
    finals, interrupted = [], None
    print(f"[{run_id}]", flush=True)
    try:
        if not winsys.on_ac():
            raise RunError("refused: the laptop is not on AC power")
        if run["repetitions"] < MIN_REPS or run["warmup"] < 1:
            raise RunError(f"refused: needs at least {MIN_REPS} repetitions and 1 warmup")
        rec["hardware"] = winsys.hardware()
        model = resolve_model(cfg, run["model"], run["engine"] != "llama-bench")
        draft = resolve_model(cfg, run["draft_model"], False) if run["draft_model"] else None
        for key, m in (("model", model), ("draft_model", draft)):
            if m:
                rec[key] = {"name": m["name"], "file": m["path"], "size_bytes": m["size_bytes"],
                            "sha256": m["actual_sha256"], "source": m.get("source"),
                            "prompt_prefix": m.get("prompt_prefix"), "prompt_suffix": m.get("prompt_suffix")}
        engine = ENGINES[run["engine"]](cfg, run, model, draft, run_id)
        rec["engine_version"] = engine.version()
        before = rec["conditions_before"] = conditions()
        if before["power"]["battery_saver"]:
            rec["warnings"].append("battery saver is on")
        if before["cpu_load_pct"] > 15:
            rec["warnings"].append(f"CPU was {before['cpu_load_pct']}% busy before the run")
        weights = model["size_bytes"] + (draft["size_bytes"] if draft else 0)
        if before["available_mib"] < weights / winsys.MIB + 1024:
            rec["warnings"].append("free RAM is below model size + 1 GiB; the run may measure the SSD")
        load_start = time.perf_counter()
        engine.start()
        sampler = winsys.Sampler(engine.proc)
        sampler.start()
        if run["engine"] == "llama-bench":
            rec["modules"] = engine.wait(sampler)
            rec["results"], rec["engine_rows"] = engine.results()
        else:
            rec["load_s"] = round(time.perf_counter() - load_start, 2)
            measure_server(engine, run, rec, finals, sampler, minutes)
        if sampler.lost_ac:
            raise RunError("AC power was lost during the run")
        rec["status"] = "ok"
    except RunError as e:
        rec["error"] = str(e)
    except KeyboardInterrupt as e:
        rec["error"], interrupted = "interrupted by the user", e
    except Exception as e:  # unexpected: still a recorded failure
        rec["error"] = f"{type(e).__name__}: {e}"
    finally:
        if sampler:
            sampler.stop()
            rec["samples"], rec["sampler_errors"] = sampler.rows, sampler.errors
        if engine:
            if engine.proc:
                peak = engine.proc.peak(engine.image) or {}
                free = [s["available_mib"] for s in rec.get("samples", [])]
                before = rec["conditions_before"] or {}
                rec["memory"] = {**peak, "lowest_available_ram_mib": min(free) if free else None,
                                 "available_ram_drop_mib": round(before["available_mib"] - min(free), 1)
                                 if free and before else None}
                rec["started_pids_left_running"] = engine.stop()
                if rec["started_pids_left_running"]:
                    rec["status"], rec["error"] = "failed", "an engine process did not stop"
            rec["command"] = engine.command
            log = engine.log_text()
            rec["engine_log_facts"], rec["model_buffers_mib"] = log_facts(log), model_buffers(log)
        try:
            rec["conditions_after"] = conditions()
        except Exception as e:
            rec["conditions_after"] = {"error": repr(e)}
        rec["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        save(rec, engine, finals, smoke, clean)
    if interrupted:
        raise interrupted
    return rec


# ---------------------------------------------------------------- saving

COLUMNS = ["run_id", "session", "status", "purpose", "kind", "track", "run", "engine", "engine_version", "model",
           "model_sha256", "draft_model", "context", "test", "repetitions", "prompt_tokens", "gen_tokens",
           *[f"{m}_{s}" for m in ("prompt_tps", "gen_tps", "ttft_ms") for s in ("median", "min", "max", "stdev")],
           "draft_tokens", "draft_accepted", "draft_acceptance",
           "peak_working_set_mib", "peak_commit_mib", "lowest_available_ram_mib", "available_ram_drop_mib",
           "sustained_first_minute_gen_tps", "sustained_last_minute_gen_tps", "power_source", "power_plan",
           "power_mode", "free_ram_before_mib", "cpu_load_before_pct", "warnings", "error"]


def summary_rows(rec):
    before, mem, sus = rec["conditions_before"] or {}, rec.get("memory") or {}, rec.get("sustained") or {}
    pw = before.get("power") or {}
    base = {"run_id": rec["run_id"], "session": rec["session"], "status": rec["status"], "purpose": rec["purpose"],
            "kind": rec["kind"], "track": rec["track"], "run": rec["config"]["name"],
            "engine": rec["config"]["engine"], "engine_version": rec["engine_version"],
            "model": (rec["model"] or {}).get("file"), "model_sha256": (rec["model"] or {}).get("sha256"),
            "draft_model": (rec["draft_model"] or {}).get("file"),
            "context": rec["config"]["context"] if rec["config"]["engine"] != "llama-bench" else "per test",
            "power_source": pw.get("source"), "power_plan": (pw.get("plan") or {}).get("name"),
            "power_mode": (pw.get("windows_power_mode") or {}).get("name"),
            "free_ram_before_mib": before.get("available_mib"), "cpu_load_before_pct": before.get("cpu_load_pct"),
            "warnings": len(rec["warnings"]), "error": rec["error"],
            "sustained_first_minute_gen_tps": sus.get("first_minute_gen_tps"),
            "sustained_last_minute_gen_tps": sus.get("last_minute_gen_tps"),
            **{k: mem.get(k) for k in ("peak_working_set_mib", "peak_commit_mib", "lowest_available_ram_mib",
                                       "available_ram_drop_mib")}}
    if rec["status"] != "ok":  # a failed run gets a row without speeds; partial data stays in its JSON
        return [base]
    rows = []
    for test, r in rec["results"].items():
        row = dict(base, test=test, repetitions=(r["gen_tps"] or r["prompt_tps"])["n"])
        for k in ("prompt_tokens", "gen_tokens"):
            row[k] = "/".join(map(str, r[k])) if isinstance(r[k], list) else r[k]
        for k in ("draft_tokens", "draft_accepted", "draft_acceptance"):
            row[k] = r.get(k)
        for m in ("prompt_tps", "gen_tps", "ttft_ms"):
            for s in ("median", "min", "max", "stdev"):
                row[f"{m}_{s}"] = (r[m] or {}).get(s)
        rows.append(row)
    return rows


def append_summary(path, rows):
    new = not path.exists() or path.stat().st_size == 0
    if not new:
        with open(path, newline="", encoding="utf-8") as f:
            if next(csv.reader(f)) != COLUMNS:
                raise OSError("summary.csv has different columns")
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS)
        if new:
            w.writeheader()
        w.writerows(rows)


def save(rec, engine, finals, smoke, clean):
    base = ROOT / "results" / "smoke" if smoke else ROOT / "results"
    raw = base / "raw"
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
        append_summary(base / "summary.csv", rows)
    except OSError as e:  # for example open in Excel: keep the row beside it instead of losing it
        append_summary(base / f"summary-{run_id}.csv", rows)
        print(f"  could not append to summary.csv ({e}); wrote summary-{run_id}.csv")
    if engine:
        for p in (engine.log_path, engine.out_path):
            p.unlink(missing_ok=True)
    print(f"  {rec['status'].upper()}{': ' + clean(rec['error']) if rec['error'] else ''}")
    for r in rows:
        if r.get("test"):
            parts = [f"{label} {r[k + '_median']} {unit} [{r[k + '_min']}..{r[k + '_max']}]" for label, k, unit in (
                ("prompt", "prompt_tps", "tok/s"), ("generation", "gen_tps", "tok/s"),
                ("first token", "ttft_ms", "ms")) if r[k + "_median"] is not None]
            if r["draft_acceptance"] is not None:
                parts.append(f"drafts accepted {r['draft_acceptance']:.1%}")
            print(f"  {r['test']}: " + " | ".join(parts))
    if rec.get("model_buffers_mib"):
        print("  weights in: " + ", ".join(f"{k} {v:g} MiB" for k, v in rec["model_buffers_mib"].items()))
    for w in rec["warnings"]:
        print(f"  warning: {clean(w)}")
    print(f"  {path.relative_to(ROOT)}", flush=True)


# ---------------------------------------------------------------- command line

def main():
    ap = argparse.ArgumentParser(description="LLM benchmark harness")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="show the configured runs")
    sub.add_parser("check", help="show machine state, engine versions and model hashes; no inference")
    p = sub.add_parser("run", help="measure one or more runs")
    p.add_argument("names", nargs="+")
    p.add_argument("--rounds", type=int, default=1, help="repeat the whole list, in the order A B A B")
    p.add_argument("--cooldown", type=float, help="seconds between runs, instead of the config value")
    p = sub.add_parser("sustain", help="continuous load for several minutes, to expose throttling")
    p.add_argument("name")
    p.add_argument("--minutes", type=float)
    a = ap.parse_args()
    cfg = load_config()

    if a.cmd == "list":
        for n, r in cfg["runs"].items():
            print(f"{n:20} {r['engine']:12} model={r['model']} draft={r['draft_model'] or '-'} "
                  f"track={r['track'] or '-'} {' '.join(r['args'])} {r['env'] or ''}")
        return 0
    if a.cmd == "check":
        print(json.dumps(conditions(), indent=1))
        bad = 0
        run = next(r for r in cfg["runs"].values() if r["engine"] == "llama-server")
        for name, conf in cfg["models"].items():
            try:
                m = resolve_model(cfg, name, not conf.get("draft_only"))
                print(f"ok         {name}: {m['path']}, hash matches")
            except RunError as e:
                bad = 1
                print(f"NOT READY  {name}: {e}")
        try:
            print("ok         llama.cpp", LlamaServer(cfg, run, {}, None, "check").version())
        except RunError as e:
            bad = 1
            print(f"NOT READY  llama.cpp: {e}")
        return bad

    names = a.names if a.cmd == "run" else [a.name]
    for n in names:
        if n not in cfg["runs"]:
            ap.error(f"unknown run {n!r}; see 'list'")
    minutes = None
    if a.cmd == "sustain":
        minutes = a.minutes or cfg["runs"][a.name]["sustained_minutes"]
        if cfg["runs"][a.name]["engine"] == "llama-bench":
            ap.error("sustain needs a llama-server run")
        if minutes < 1:
            ap.error("--minutes must be at least 1")
    WORK.mkdir(exist_ok=True)
    # Ask Windows not to sleep while this process works. Ends with the process; no setting is changed.
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    session = f"{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}"
    failed = 0
    queue = names * (a.rounds if a.cmd == "run" else 1)
    for i, name in enumerate(queue):
        run = cfg["runs"][name]
        if i:
            pause = a.cooldown if a.cooldown is not None else run["cooldown_s"]
            print(f"cooldown {pause:g} s", flush=True)
            time.sleep(pause)
        failed += execute(cfg, run, session, minutes)["status"] != "ok"
    print(f"{len(queue) - failed} ok, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
