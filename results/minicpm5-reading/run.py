"""E151: how long MiniCPM5 needs to read a question, by the size of a pass. Diagnosis, see plan.md. Holds the engine lock."""
import json
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "bench"))
import bench

EXE = ROOT / "engines/llama.cpp-b13683-vulkan/llama-bench.exe"
MODEL = "models/gguf/MiniCPM5-15B-A2.5B-Q4_K_M.gguf"
CALLS = [("42,104", "512,16,20,24,64,8", 3), ("900", "512,16,20,64", 1)]

with bench.engine_lock("E151: reading time of MiniCPM5"), open(HERE / "runs.jsonl", "w", encoding="utf-8", newline="\n") as out:
    for prompts, passes, repeats in CALLS:
        cmd = [EXE, "-m", MODEL, "-dev", "Vulkan0", "-ngl", "99", "-p", prompts, "-n", "0", "-b", "2048", "-ub", passes, "-r", str(repeats), "-o", "jsonl"]
        env = {**os.environ, "GGML_VK_DISABLE_FUSION": "1"}
        run = subprocess.Popen([str(x) for x in cmd], cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        for line in run.stdout:
            if line.startswith("{"):
                d = json.loads(line)
                keep = {k: d[k] for k in ("build_number", "backends", "n_ubatch", "n_prompt", "avg_ns", "stddev_ns", "samples_ns", "test_time")}
                out.write(json.dumps(keep) + "\n")
                print(f"{d['n_prompt']:4} tokens, passes of {d['n_ubatch']:3}: {d['avg_ns'] / 1e9:6.2f} s  {[round(x / 1e9, 2) for x in d['samples_ns']]}", flush=True)
        print("exit", run.wait(), flush=True)
