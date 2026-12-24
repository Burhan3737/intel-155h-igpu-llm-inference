r"""Counts accepted guesses for one drafting method or engine build. NOT a speed test.

    python -B results\feasibility\run_config.py run NAME --work DIR     one configuration from CONFIGS
    python -B results\feasibility\run_config.py tables                  rewrite the tables in results\feasibility.md

Counts, answers and "does it load" stay valid while the laptop is slow or busy. Speeds do not, so no speed is saved. The
engine's own logs contain timings; they are invalid too. The first runs, in the morning of 2026-12-24, were made while the
CPU was held at about 0.4 GHz, and their files say so.

- Same prompts, request numbers and request settings as bench\bench.py, which is imported and never changed.
- DIR holds the raw engine log while a run is active. Creating a file named STOP in it stops the engine at once.
- One engine at a time: this script holds the engine lock, engines\IN-USE.txt, while it runs. The engine runs in a Windows
  job, so it also ends if this script dies.
"""
import argparse
import datetime as dt
import hashlib
import http.client
import json
import os
import re
import statistics
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "bench"))
import bench  # noqa: E402
import winsys  # noqa: E402

NOTICE = "Not speed results: counts only. Any time or speed in this file is invalid."
PORT = 18091
http_error = http.client.HTTPException
RAM_FLOOR_MIB = 2048
PROMPTS = [("code", 1001), ("factual", 2001), ("summary", 3001), ("creative", 4001), ("reasoning", 5001)]
# The harness's 20 tuning prompts, with the request numbers of its first round. The first five are PROMPTS.
TUNING = [(p, bench.number(i, 1)) for i, p in enumerate(bench.load_config()["prompt_sets"]["standard"], 1)]

GGUF = "models/gguf/"
MAIN = GGUF + "Qwen3.5-9B-Q4_K_M.gguf"
DFLASH = GGUF + "qwen3.5-9b-zlab-dflash-Q4_0-raw-d2t98k-Q4_0.gguf"
DFLUX = GGUF + "qwen3.5-9b-dflux-Q4_0.gguf"  # made by research\dflux_to_dflash2.py, like the next one
SPACEB = GGUF + "qwen3.5-9b-spaceb-dflash2-Q4_0.gguf"
DFLUX_SHORT = GGUF + "qwen3.5-9b-dflux-Q4_0-d2t98k.gguf"  # with the short word table of our DFlash, for timed runs
MTP = GGUF + "Qwen3.5-9B-MTP-ONLY-Q4_K_M.gguf"
EAGLE = GGUF + "Qwen3.5-9B-Eagle3-ShareGPT-Q4_K_M.gguf"
SMALL = GGUF + "Qwen3.5-0.8B-Q4_K_M.gguf"
SMOKE = "models/smoke/Qwen3-0.6B-Q4_0.gguf"
# With the default batch of 512, Windows reset the clamped GPU once while it read the 940-token summary prompt
# (gpu-reset-ub512.*). Other tests were loading the CPU at that moment, so this may not be a limit:
# "ub512-check" repeats it undisturbed. Until that was known, all runs read in blocks of 128, to be safe.
GPU = ["-dev", "Vulkan0", "-ngl", "all", "-ub", "128"]
STORED = "results/raw/20261224T074014Z_server-default_370b.json"  # the clean baseline run, same requests


def spec(kind, n, device=("-ngld", "all")):
    return [*device, "--spec-type", kind, "--spec-draft-n-max", str(n), "--spec-draft-p-min", "0"]


def config(build="vulkan", draft=None, args=(), env=None, **more):
    return {"build": build, "main": MAIN, "draft": draft, "args": list(args), "env": env or {}, "n_predict": 256,
            "prompts": PROMPTS, "stored": [], "request_limit_s": 420, "load_limit_s": 600, "smoke": False, "thinking": False,
            **more}


SHORT = {"prompts": [("factual", 2001)], "n_predict": 64, "load_limit_s": 420}
CONFIGS = {
    # Two earlier runs without drafting gave identical answers for all 30 requests, and "code" and "factual" matched
    # them again today, so four answers are taken from the stored run.
    "reference": config(args=GPU, prompts=[("summary", 3001)], stored=[p for p in PROMPTS if p[0] != "summary"]),
    # Never run: dflash-15 and dflash-3.
    "ub512-check": config(args=["-dev", "Vulkan0", "-ngl", "all"], n_predict=32,
                          prompts=[("summary", n) for n in (3001, 3002, 3003, 3004)]),
    "dflash-7": config(draft=DFLASH, args=GPU + spec("draft-dflash", 7)),
    "dflash-15": config(draft=DFLASH, args=GPU + spec("draft-dflash", 15)),
    "dflash-3": config(draft=DFLASH, args=GPU + spec("draft-dflash", 3)),
    # E042, E043 and E044 in experiments\LEDGER.md. limits.py applies the limits of the first two.
    "dflux-7": config(draft=DFLUX, args=GPU + spec("draft-dflash2", 7)),
    "dflux-7-tuning": config(draft=DFLUX, args=GPU + spec("draft-dflash2", 7), prompts=TUNING),
    "dflux-7-98k": config(draft=DFLUX_SHORT, args=GPU + spec("draft-dflash2", 7)),
    "spaceb-7": config(draft=SPACEB, args=GPU + spec("draft-dflash2", 7)),
    "spaceb-7-tuning": config(draft=SPACEB, args=GPU + spec("draft-dflash2", 7), prompts=TUNING),
    "dflash-7-thinking": config(draft=DFLASH, args=GPU + spec("draft-dflash", 7), thinking=True, n_predict=512),
    "dflux-7-98k-thinking": config(draft=DFLUX_SHORT, args=GPU + spec("draft-dflash2", 7), thinking=True, n_predict=512),
    "mtp-2": config(draft=MTP, args=GPU + spec("draft-mtp", 2)),
    "mtp-1": config(draft=MTP, args=GPU + spec("draft-mtp", 1)),
    "mtp-3": config(draft=MTP, args=GPU + spec("draft-mtp", 3)),
    "eagle3-5": config(draft=EAGLE, args=GPU + spec("draft-eagle3", 5)),
    "small-8": config(draft=SMALL, args=GPU + spec("draft-simple", 8)),
    "openvino-gpu": config("openvino", env={"GGML_OPENVINO_DEVICE": "GPU"}, **SHORT),
    "openvino-cpu": config("openvino", env={"GGML_OPENVINO_DEVICE": "CPU"}, **SHORT),
    "openvino-gpu-dflash-7": config("openvino", DFLASH, spec("draft-dflash", 7, ()), {"GGML_OPENVINO_DEVICE": "GPU"}, **SHORT),
    "openvino-cpu-dflash-7": config("openvino", DFLASH, spec("draft-dflash", 7, ()), {"GGML_OPENVINO_DEVICE": "CPU"}, **SHORT),
    "sycl": config("sycl", args=["-dev", "SYCL0", "-ngl", "all"], **SHORT),
    "smoke": config(main=SMOKE, draft=SMOKE, args=GPU + spec("draft-simple", 4), smoke=True, n_predict=64),
}


class Guard(threading.Thread):
    """Stops our own engine when RAM runs low, a time limit passes, or a STOP file appears."""

    def __init__(self, proc, work):
        super().__init__(daemon=True)
        self.proc, self.stop_file = proc, work / "STOP"
        self.reason = self.deadline = None
        self.lowest, self.clock = float("inf"), []
        self.halt = threading.Event()

    def limit(self, seconds):
        self.deadline = time.monotonic() + seconds

    def run(self):
        counters, tick = winsys.Counters(), 0
        while not self.halt.wait(0.25):
            tick += 1
            free = winsys.memory()["available_mib"]
            self.lowest = min(self.lowest, free)
            if free < RAM_FLOOR_MIB:
                self.reason = f"free RAM fell to {free:.0f} MiB, so the engine was stopped before Windows had to page"
            elif self.stop_file.exists():
                self.reason = "stopped on request"
            elif self.deadline and time.monotonic() > self.deadline:
                self.reason = "time limit reached"
            if self.reason:
                self.proc.popen.kill()
                break
            if tick % 8 == 0:
                level = counters.read().get("cpu_performance_pct")
                if level:
                    self.clock.append(level)
        counters.close()


def read(path, offset=0):
    with open(path, "rb") as f:
        f.seek(offset)
        return f.read().decode("utf-8", "replace")


def status_of(path, timeout):
    c = http_client(timeout)
    try:
        c.request("GET", path)
        r = c.getresponse()
        r.read()
        return r.status
    finally:
        c.close()


def http_client(timeout):
    return http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)


def thinking_prompt(prompt_id, number):
    """The finished prompt with thinking on. The harness, too, gets it from the model's own chat template."""
    body = {"messages": [{"role": "user", "content": bench.tagged(bench.load_prompt(prompt_id), number)}],
            "chat_template_kwargs": {"enable_thinking": True}}
    c = http_client(60)
    try:
        c.request("POST", "/apply-template", json.dumps(body), {"Content-Type": "application/json"})
        prompt = json.loads(c.getresponse().read()).get("prompt") or ""
    finally:
        c.close()
    if not prompt.endswith("<think>\n"):
        raise bench.RunError(f"thinking is not on: the prompt ends with {prompt[-40:]!r}")
    return prompt


def ask(prompt, n_predict):
    """One streamed request with the harness's settings. Returns text, token ids and the final event."""
    body = {"prompt": prompt, "n_predict": n_predict, "temperature": 0, "seed": 42, "repeat_penalty": 1.0,
            "cache_prompt": False, "stream": True}
    text, tokens, final = [], [], None
    c = http_client(3600)  # the guard enforces the real limit
    try:
        c.request("POST", "/completion", json.dumps(body), {"Content-Type": "application/json"})
        r = c.getresponse()
        if r.status != 200:
            raise bench.RunError(f"HTTP {r.status}: {r.read(400).decode('utf-8', 'replace')}")
        for raw in r:
            line = raw.strip().removeprefix(b"data:").strip()
            if not line.startswith(b"{"):
                continue
            ev = json.loads(line)
            if ev.get("error"):
                raise bench.RunError(f"engine error: {ev['error']}")
            text.append(ev.get("content") or "")
            if ev.get("stop"):
                final = ev
            else:
                tokens += ev.get("tokens") or []
    finally:
        c.close()
    if final is None:
        raise bench.RunError("the engine closed the connection without a final event")
    return "".join(text), tokens, final


ACCEPT = re.compile(r"draft acceptance = [\d.]+ \(\s*(\d+) accepted /\s*(\d+) generated\), mean len =\s*([\d.]+)")
PER_POS = re.compile(r"print_timing:.*acc per pos = \(([\d., ]*)\)")
ROUNDS = re.compile(r"statistics\s+(\S+): #calls\(b,g,a\) =\s*(\d+)\s+(\d+)\s+(\d+), #gen drafts =\s*(\d+), #acc drafts =\s*(\d+),"
                    r" #gen tokens =\s*(\d+), #acc tokens =\s*(\d+)")


def run(name, work, resume, only):
    cfg = dict(CONFIGS[name])
    if only:
        cfg["prompts"] = [p for p in cfg["prompts"] if p[0] in only.split(",")]
    clean = bench.Sanitizer()
    model = bench.load_config()["models"]["smoke" if cfg["smoke"] else "main"]
    out = work if cfg["smoke"] else OUT
    record, saved_log, raw_log = out / f"{name}.json", out / f"{name}.engine.log", work / f"{name}.raw.log"
    if resume:
        done = json.loads(record.read_text(encoding="utf-8"))["answers"]
        saved_log, raw_log = out / f"{name}.2.engine.log", work / f"{name}.2.raw.log"
    elif record.exists():
        raise SystemExit(f"{record.name} exists already; move it away first, nothing is overwritten")
    if (work / "STOP").exists():
        raise SystemExit("a STOP file is present")
    if winsys.listeners(PORT):
        raise SystemExit(f"port {PORT} is in use; nothing was started")
    folder = ROOT / "engines" / f"llama.cpp-b13683-{cfg['build']}"
    cmd = [str(folder / "llama-server.exe"), "-m", cfg["main"], *(["-md", cfg["draft"]] if cfg["draft"] else []),
           "-c", "4096", "-np", "1", "--host", "127.0.0.1", "--port", str(PORT), "--seed", "42", "--no-cache-prompt",
           "--cache-ram", "0", "--offline", "--no-ui", "-lv", "4", *cfg["args"]]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(bench.ENV_PREFIXES)} | cfg["env"]
    rec = {"notice": NOTICE, "name": name, "status": "failed", "error": None, "loaded": False,
           "started_local": f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}", "command": cmd, "env": cfg["env"],
           "free_ram_before_mib": winsys.memory()["available_mib"], "power": winsys.power()["source"], "answers": done if resume else []}

    def save():
        text = json.dumps(clean(rec), indent=1, ensure_ascii=False)
        tmp = record.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, record)
        saved_log.write_text(f"# {NOTICE}\n" + clean(read(raw_log)) if raw_log.exists() else "", encoding="utf-8",
                             newline="\n")

    log, proc, guard, t0 = open(raw_log, "wb"), None, None, time.monotonic()
    try:
        proc = winsys.Proc(cmd, log, log, env, str(ROOT))
        print(f"{name}: engine started, pid {proc.pid}", flush=True)
        guard = Guard(proc, work)
        guard.limit(cfg["load_limit_s"])
        guard.start()
        while True:
            if proc.popen.poll() is not None:
                raise bench.RunError(f"engine exited with code {proc.popen.returncode} before it was ready")
            try:
                if status_of("/health", 5) == 200:
                    break
            except (OSError, http_error):
                pass
            time.sleep(0.25)
        if not winsys.listeners(PORT) <= set(proc.pids()):
            raise bench.RunError("the port is served by another process")
        rec["loaded"] = True
        rec["model_buffers_mib"] = bench.model_buffers(read(raw_log))
        rec["modules"] = proc.modules("llama-server.exe", r"^(ggml-|openvino_intel|sycl|ur_adapter)")
        print(f"  loaded after {time.monotonic() - t0:.0f} s, {rec['model_buffers_mib']}, free RAM {guard.lowest:.0f} MiB", flush=True)
        save()
        before = 0
        for prompt_id, number in cfg["prompts"]:
            if any((a["prompt"], a["number"]) == (prompt_id, number) for a in rec["answers"]):
                continue
            offset, t1 = raw_log.stat().st_size, time.monotonic()
            guard.limit(cfg["request_limit_s"])
            prompt = thinking_prompt(prompt_id, number) if cfg["thinking"] else bench.render(model, prompt_id, number)
            text, tokens, final = ask(prompt, cfg["n_predict"])
            guard.deadline = None
            t = final["timings"]
            a = {"prompt": prompt_id, "number": number, "prompt_tokens": t["prompt_n"], "cached_tokens": t["cache_n"],
                 "written_tokens": t["predicted_n"], "stop": final.get("stop_type"), "text": text, "token_ids": tokens,
                 "text_sha256": hashlib.sha256(text.encode()).hexdigest()}
            if cfg["draft"]:
                end = time.monotonic() + 10
                while not (found := ROUNDS.findall(part := read(raw_log, offset))) and time.monotonic() < end:
                    time.sleep(0.1)
                a.update(drafted=t.get("draft_n"), accepted=t.get("draft_n_accepted"))
                if found and (acc := ACCEPT.findall(part)):
                    total = int(found[-1][4])
                    rounds, before = total - before, total
                    rates = [float(x) for x in PER_POS.findall(part)[-1].split(",")]
                    a.update(rounds=rounds, engine_mean_len=float(acc[-1][2]),
                             usable_per_round=round(1 + int(acc[-1][0]) / rounds, 3) if rounds else None,
                             accepted_at_least=[round(x * rounds) for x in rates])
            rec["answers"].append(a)
            save()
            print(f"  {prompt_id}: {time.monotonic() - t1:.0f} s, written {a['written_tokens']}, " + (
                f"drafted {a.get('drafted')}, accepted {a.get('accepted')}, rounds {a.get('rounds')}, usable per round "
                f"{a.get('usable_per_round')} (engine says {a.get('engine_mean_len')}), at least k accepted "
                f"{a.get('accepted_at_least')}" if cfg["draft"] else f"stop {a['stop']}"), flush=True)
        for prompt_id, number in cfg["stored"]:
            old = next(r for r in json.loads((ROOT / STORED).read_text(encoding="utf-8"))["repetitions"]
                       if (r["prompt"], r["number"]) == (prompt_id, number))
            c = http_client(60)
            c.request("POST", "/tokenize", json.dumps({"content": old["output_text"]}), {"Content-Type": "application/json"})
            tokens = json.loads(c.getresponse().read())["tokens"]
            c.close()
            rec["answers"].append({"prompt": prompt_id, "number": number, "source": STORED, "prompt_tokens": old["prompt_tokens"],
                                   "written_tokens": old["gen_tokens"], "stop": old["stop_reason"], "text": old["output_text"],
                                   "token_ids": tokens, "text_sha256": old["output_sha256"]})
            print(f"  {prompt_id}: stored answer, written {old['gen_tokens']}, {len(tokens)} token ids", flush=True)
        rec["status"] = "ok"
    except (bench.RunError, OSError, http_error, ValueError, KeyError, IndexError) as e:
        rec["error"] = (guard and guard.reason) or f"{type(e).__name__}: {e}"
    finally:
        if guard:
            guard.halt.set()
            guard.join(5)
            rec["lowest_free_ram_mib"] = guard.lowest
            rec["cpu_clock_pct_of_base_median"] = statistics.median(guard.clock) if guard.clock else None
        if proc:
            rec["peak_memory_mib"] = proc.peak("llama-server.exe")
            left = proc.stop()
            print(f"  engine stopped, still running: {left or 'nothing'}", flush=True)
        log.close()
        save()
    print(f"{name}: {rec['status']} {rec['error'] or ''}, {time.monotonic() - t0:.0f} s, lowest free RAM "
          f"{rec.get('lowest_free_ram_mib')} MiB", flush=True)
    return rec["status"] != "ok"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["run", "tables"])
    ap.add_argument("name", nargs="?", choices=list(CONFIGS))
    ap.add_argument("--work", type=Path)
    ap.add_argument("--prompts", help="only these, separated by commas")
    ap.add_argument("--resume", action="store_true", help="add the prompts that are missing from NAME.json")
    a = ap.parse_args()
    if a.action == "tables":
        import tables
        return tables.main()
    if not a.name or not a.work or not a.work.is_dir():
        ap.error("run needs NAME and an existing --work folder")
    try:
        with bench.engine_lock(f"counting run {a.name} (results\\feasibility)"):
            return run(a.name, a.work.resolve(), a.resume, a.prompts)
    except bench.RunError as e:
        raise SystemExit(str(e)) from None


if __name__ == "__main__":
    sys.exit(main())
