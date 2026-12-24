r"""Functional checks for rows 15 and 27: does it load, is the text coherent, how much RAM, accepted guesses. NOT a speed test.

    python -B results\openvino-prep\check.py NAME [NAME ...]   configurations from CONFIGS, one short request each
    python -B results\openvino-prep\check.py --list

One short request says nothing about speed, so none is saved. Engine logs contain timings; ignore them. The checks of
2026-12-24 before 07:35 also ran while the CPU was held at about 0.4 GHz.
- One engine at a time on this laptop: it holds engines/IN-USE.txt while it runs. The engine is in a Windows job, so it
  ends if this script ends. It is stopped below 2 GiB of free RAM, after a time limit, or as soon as a file named STOP
  appears next to this script.
- Results are never overwritten: NAME.json and NAME.engine.log must not exist yet. NAME.memory.csv: RAM over time.
"""
import argparse
import datetime as dt
import http.client
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / "bench"))
sys.path.insert(0, str(OUT))
import winsys  # noqa: E402
import memlog  # noqa: E402

http_error = http.client.HTTPException
NOTICE = "Functional check, not a speed result. Never quote a time or speed from this file."
RAM_FLOOR_MIB = 2048
LOCK = ROOT / "engines" / "IN-USE.txt"  # shared by everything that starts an engine
LAST_START_S = 14 * 60  # start no further check later than this, so that the lock is held for about 20 minutes at most
GGUF = "models/gguf/"
MAIN = GGUF + "Qwen3.5-9B-Q4_K_M.gguf"
DFLASH_FULL = GGUF + "qwen3.5-9b-zlab-dflash-Q4_0-full248k-cen-Q4_0.gguf"
MTP = GGUF + "Qwen3.5-9B-MTP-ONLY-Q4_K_M.gguf"
OV_MAIN = "models/openvino/Qwen3.5-9B-int4-ov"
OV_DFLASH = "models/openvino/Qwen3.5-9B-DFlash-int4-ov"
OV_NAME = "qwen3.5-9b"
QUESTION = (ROOT / "bench" / "prompts" / "factual.txt").read_text(encoding="utf-8").strip()
NUMBERED = f"[Request 002001]\n\n{QUESTION}"  # the harness's own first line and prompt


def llama(device, draft, kind, guesses, extra=(), **env):
    """Row 27: llama.cpp's OpenVINO build. The device comes from the environment, not from -dev."""
    args = ["-m", MAIN, "-md", draft, "--spec-type", kind, "--spec-draft-n-max", str(guesses), "--spec-draft-p-min", "0",
            "-c", "4096", "-np", "1", "--host", "127.0.0.1", "--port", "18095", "--seed", "42", "--no-cache-prompt",
            "--cache-ram", "0", "--no-mmproj", "--offline", "--no-ui", "-lv", "4", *extra]
    return {"engine": "llama", "port": 18095, "exe": "engines/llama.cpp-b13683-openvino/llama-server.exe", "args": args,
            "env": {"GGML_OPENVINO_DEVICE": device, **env}, "guesses": guesses}


def ovms(device, draft=None, guesses=None):
    """Row 15: OpenVINO's own server. Prefix caching is on by default there, so it is turned off here."""
    folder = ROOT / "engines" / "ovms-2026.5.1" / "ovms"
    args = ["--rest_port", "18096", "--rest_bind_address", "127.0.0.1", "--model_path", str(ROOT / OV_MAIN),
            "--model_name", OV_NAME, "--task", "text_generation", "--target_device", device,
            "--enable_prefix_caching", "false", "--log_level", "DEBUG"]
    if draft:
        args += ["--draft_model_path", str(ROOT / draft)]
    env = {"OPENVINO_LOG_LEVEL": "2",  # makes OpenVINO GenAI print the accepted guesses and the device's real settings
           "PYTHONHOME": str(folder / "python"), "PATH": f"{folder};{folder / 'python'};{os.environ['SystemRoot']}\\System32"}
    return {"engine": "ovms", "port": 18096, "exe": "engines/ovms-2026.5.1/ovms/ovms.exe", "args": args, "env": env,
            "guesses": guesses, "ready": ready_ovms, "ask": ask_ovms}


def ready_ovms(cfg):
    try:
        status, text = call(cfg, "GET", "/v1/config", timeout=5)
        return status == 200 and '"AVAILABLE"' in text
    except (OSError, http_error):
        return False


def ask_ovms(cfg, tokens):
    body = {"model": OV_NAME, "messages": [{"role": "user", "content": NUMBERED}], "max_tokens": tokens, "temperature": 0,
            "seed": 42, "repetition_penalty": 1.0, "chat_template_kwargs": {"enable_thinking": False}, "stream": True,
            "stream_options": {"include_usage": True}}  # streamed, as the harness does it
    if cfg["guesses"]:
        body["num_assistant_tokens"] = cfg["guesses"]
    status, text = call(cfg, "POST", "/v3/chat/completions", body)
    if status != 200:
        return {"http_status": status, "error": text[:600]}
    events = [json.loads(x[5:]) for x in text.splitlines() if x.startswith("data:") and x[5:].strip() != "[DONE]"]
    parts = [c for e in events for c in e.get("choices") or []]
    pieces = [(c.get("delta") or {}).get("content") or "" for c in parts]
    thoughts = [(c.get("delta") or {}).get("reasoning_content") or "" for c in parts]
    u = next((e["usage"] for e in reversed(events) if e.get("usage")), {})
    return {"http_status": status, "error": next((str(e["error"]) for e in events if e.get("error")), None),
            "text": "".join(pieces), "reasoning": "".join(thoughts), "stop": next((c["finish_reason"] for c in parts if c.get("finish_reason")), None),
            "prompt_tokens": u.get("prompt_tokens"), "written_tokens": u.get("completion_tokens"),
            "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"), "usage": u,
            "streamed_pieces": sum(map(bool, pieces)), "last_events": events[-2:]}


# Row 27, ways to need less RAM (reasons and predictions: results/openvino-prep.md)
LOW = ["--no-warmup", "-b", "512", "-ub", "128"]  # A: no extra copy of the main model from the warm-up, smaller buffers
ROWS = {"GGML_OPENVINO_GPU_HOST_GET_ROWS": "1"}  # A, GPU only: the word table stays in normal RAM
CACHE = {"GGML_OPENVINO_COMPILED_MODEL_CACHE_DIR": str(ROOT / "engines" / "ov-compiled-cache")}  # B

CONFIGS = {
    "27-gpu-dflash7-a": llama("GPU", DFLASH_FULL, "draft-dflash", 7, LOW, **ROWS),
    "27-gpu-dflash7-b1": llama("GPU", DFLASH_FULL, "draft-dflash", 7, LOW, **ROWS, **CACHE),
    "27-gpu-dflash7-b2": llama("GPU", DFLASH_FULL, "draft-dflash", 7, LOW, **ROWS, **CACHE, GGML_OPENVINO_COMPILED_MODEL_CACHE_ONLY="1"),
    "27-gpu-dflash7-c": llama("GPU", DFLASH_FULL, "draft-dflash", 7, [*LOW, "-devd", "none"], **ROWS),  # draft on the CPU
    "27-cpu-dflash7-a": llama("CPU", DFLASH_FULL, "draft-dflash", 7, LOW),
    "27-gpu-mtp2-a": llama("GPU", MTP, "draft-mtp", 2, LOW, **ROWS),
    "27-cpu-mtp2-a": llama("CPU", MTP, "draft-mtp", 2, LOW),
    "27-gpu-dflash7": llama("GPU", DFLASH_FULL, "draft-dflash", 7),
    "27-cpu-dflash7": llama("CPU", DFLASH_FULL, "draft-dflash", 7),
    "27-gpu-mtp2": llama("GPU", MTP, "draft-mtp", 2),
    "27-cpu-mtp2": llama("CPU", MTP, "draft-mtp", 2),
    "15-gpu-plain": ovms("GPU"),
    "15-gpu-mtp2": ovms("GPU", OV_MAIN, 2),
    "15-gpu-dflash7": ovms("GPU", OV_DFLASH, 7),
    "15-cpu-plain": ovms("CPU"),
    "15-cpu-mtp2": ovms("CPU", OV_MAIN, 2),
    "15-cpu-dflash7": ovms("CPU", OV_DFLASH, 7),
}


class Guard(threading.Thread):
    """Stops our own engine when RAM runs low, a time limit passes, or a STOP file appears."""

    def __init__(self, proc):
        super().__init__(daemon=True)
        self.proc, self.reason, self.deadline = proc, None, None
        self.lowest, self.halt = float("inf"), threading.Event()

    def limit(self, seconds):
        self.deadline = time.monotonic() + seconds

    def run(self):
        while not self.halt.wait(0.2):
            free = winsys.memory()["available_mib"]
            self.lowest = min(self.lowest, free)
            if free < RAM_FLOOR_MIB:
                self.reason = f"free RAM fell to {free:.0f} MiB, below the 2 GiB limit, so the engine was stopped"
            elif (OUT / "STOP").exists():
                self.reason = "stopped on request"
            elif self.deadline and time.monotonic() > self.deadline:
                self.reason = "time limit reached"
            if self.reason:
                self.proc.popen.kill()
                return


def call(cfg, method, path, body=None, timeout=3600):
    c = http.client.HTTPConnection("127.0.0.1", cfg["port"], timeout=timeout)
    try:
        c.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"})
        r = c.getresponse()
        return r.status, r.read().decode("utf-8", "replace")
    finally:
        c.close()


def ask_llama(cfg, tokens):
    prompt = f"<|im_start|>user\n{NUMBERED}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
    status, text = call(cfg, "POST", "/completion", {"prompt": prompt, "n_predict": tokens, "temperature": 0, "seed": 42,
                                                     "repeat_penalty": 1.0, "cache_prompt": False, "stream": False})
    if status != 200:
        return {"http_status": status, "error": text[:600]}
    d = json.loads(text)
    t = d["timings"]
    return {"http_status": status, "text": d["content"], "stop": d.get("stop_type"), "prompt_tokens": t["prompt_n"],
            "written_tokens": t["predicted_n"], "cached_tokens": t["cache_n"], "drafted": t.get("draft_n"),
            "accepted": t.get("draft_n_accepted")}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*", metavar="NAME")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--tokens", type=int, default=64)
    a = ap.parse_args()
    if set(a.names) - set(CONFIGS):
        raise SystemExit(f"unknown: {set(a.names) - set(CONFIGS)}")
    if a.list or not a.names:
        print("\n".join(CONFIGS))
        return 0
    mine, began, failed = take_lock(" ".join(a.names)), time.monotonic(), 0
    try:
        for name in a.names:
            if time.monotonic() - began > LAST_START_S:
                print(f"{name}: not started, so that others get a turn", flush=True)
                continue
            end = time.monotonic() + 60  # RAM of the previous engine is freed a little later
            while winsys.memory()["available_mib"] < 20 * 1024 and time.monotonic() < end:
                time.sleep(1)
            try:
                failed |= check(CONFIGS[name], name, a.tokens)
            except SystemExit as e:
                print(f"{name}: {e}", flush=True)
                failed = 1
        return failed
    finally:
        release_lock(mine)


def take_lock(name):
    mine = f"results/openvino-prep/check.py {name}, started {dt.datetime.now():%Y-%m-%d %H:%M:%S}, pid {os.getpid()}\n"
    try:
        with open(LOCK, "x", encoding="utf-8") as f:  # fails if the file exists, so two checks can never both take it
            f.write(mine)
    except FileExistsError:
        raise SystemExit(f"engine in use, nothing was started: {LOCK.read_text(encoding='utf-8', errors='replace').strip()}") from None
    return mine


def release_lock(mine):
    if LOCK.exists() and LOCK.read_text(encoding="utf-8", errors="replace") == mine:
        LOCK.unlink()


def check(cfg, name, tokens):
    record, log_path = OUT / f"{name}.json", OUT / f"{name}.engine.log"
    raw = OUT / f"{name}.raw.tmp"
    if record.exists() or log_path.exists():
        raise SystemExit(f"{name} was run already; nothing is overwritten")
    if (OUT / "STOP").exists():
        raise SystemExit("a STOP file is present")
    if winsys.listeners(cfg["port"]):
        raise SystemExit(f"port {cfg['port']} is in use; nothing was started")
    hide = [(str(ROOT), "<project>"), (str(ROOT).replace("\\", "/"), "<project>"), (os.path.expanduser("~"), "<home>")]

    def clean(text):
        for old, new in hide:
            text = text.replace(old, new).replace(old.replace("\\", "\\\\"), new)
        return text

    prefixes = ("LLAMA_", "GGML_", "HF_", "OMP_", "KMP_", "OPENVINO_", "OV_")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(prefixes)}
    env.update({"OPENVINO_TELEMETRY_OPTOUT": "1", **cfg["env"]})
    cmd = [str(ROOT / cfg["exe"]), *cfg["args"]]
    rec = {"notice": NOTICE, "name": name, "status": "failed", "error": None, "loaded": False,
           "started_local": f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}", "command": [cfg["exe"], *cfg["args"]],
           "env": {k: v for k, v in cfg["env"].items() if k != "PATH"},
           "free_ram_before_mib": winsys.memory()["available_mib"], "power": winsys.power()["source"]}
    image, proc, guard, mem = Path(cfg["exe"]).name.lower(), None, None, None
    log = open(raw, "wb")
    try:
        proc = winsys.Proc(cmd, log, log, env, str(ROOT))
        guard = Guard(proc)
        guard.limit(900)
        guard.start()
        mem = memlog.MemLog(proc.pid, OUT / f"{name}.memory.csv")
        mem.start()
        print(f"{name}: engine started, pid {proc.pid}, free RAM {rec['free_ram_before_mib']:.0f} MiB", flush=True)
        ready = cfg.get("ready", ready_llama)
        while not ready(cfg):
            if proc.popen.poll() is not None:
                raise RuntimeError(f"engine exited with code {proc.popen.returncode} before it was ready")
            time.sleep(0.5)
        rec.update(loaded=True, lowest_free_ram_loading_mib=guard.lowest)
        print(f"  ready, lowest free RAM so far {guard.lowest:.0f} MiB", flush=True)
        rec["loading_s_invalid_as_speed"] = round(time.monotonic() - mem.t0)
        guard.limit(900)  # the first request also compiles graphs
        rec["answer"] = cfg.get("ask", ask_llama)(cfg, tokens)
        rec["error"] = rec["answer"].get("error")
        rec["status"] = "ok" if rec["answer"]["http_status"] == 200 and not rec["error"] else "failed"
        rec["modules"] = proc.modules(image, r"^(openvino_intel|ggml-)")
        if cfg.get("after"):
            rec["after"] = cfg["after"](cfg)
    except (OSError, RuntimeError, ValueError, KeyError, http_error) as e:
        rec["error"] = (guard and guard.reason) or f"{type(e).__name__}: {e}"
    finally:
        if guard:
            guard.halt.set()
            guard.join(5)
            rec["lowest_free_ram_mib"] = guard.lowest
        if mem:
            mem.stop()
            rec["memory_at_lowest_free_ram"], rec["last_memory_row"] = mem.peak(), mem.rows[-1] if mem.rows else None
            rec["memory_log_error"] = mem.error
        if proc:
            rec["peak_memory_mib"] = proc.peak(image)
            print(f"  engine stopped, still running: {proc.stop() or 'nothing'}", flush=True)
        log.close()
        text = clean(raw.read_bytes().decode("utf-8", "replace"))
        log_path.write_text(f"# {NOTICE}\n{text}", encoding="utf-8", newline="\n")
        raw.unlink()
        if cfg["engine"] == "ovms":
            rec["draft_log_lines"] = re.findall(r"(?m)^(Generated tokens(?: by draft model)?: .*|Main model iterations: .*|"
                                                r"Accepted token rate, %: .*|Request_id: .*)$", text)
            rec["device_settings"] = sorted(set(re.findall(
                r"(?m)^\s*((?:KV_CACHE_PRECISION|INFERENCE_PRECISION_HINT|EXECUTION_DEVICES|DYNAMIC_QUANTIZATION_GROUP_SIZE|"
                r"PERFORMANCE_HINT|NUM_STREAMS|INFERENCE_NUM_THREADS|enable_prefix_caching|cache_size|dynamic_split_fuse|"
                r"max_num_batched_tokens)\s*[:=].*)$", text)))
        if cfg["engine"] == "llama":
            rec["draft_log_lines"] = re.findall(r"(draft acceptance = .*|statistics\s+\S+: #calls.*|acc per pos = .*)", text)
        rec["error_lines"] = [x[:400] for x in text.splitlines() if re.search(r"^\S+ E |exception|\berror\b", x, re.I)][:12]
        record.write_text(clean(json.dumps(rec, indent=1, ensure_ascii=False)), encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in rec.items() if k not in ("command", "notice")}, indent=1, ensure_ascii=False)[:3500])
    return 0 if rec["status"] == "ok" else 1


def ready_llama(cfg):
    try:
        return call(cfg, "GET", "/health", timeout=5)[0] == 200
    except (OSError, http_error):
        return False


if __name__ == "__main__":
    sys.exit(main())
